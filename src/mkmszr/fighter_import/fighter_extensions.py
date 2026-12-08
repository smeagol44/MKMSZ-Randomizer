"""Compose the native input and ambient hooks (optional ones, and every imported fighter's Cryo
Overdrive) into a relocatable fighter payload."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from . import (
    air_throw,
    body_build,
    commands,
    cryo_overdrive,
    cyber_smoke_ambient,
    effects,
    lower_air_throw,
    lower_special,
)
from . import lower_projectile as lp
from .mips import Assembler

if TYPE_CHECKING:
    from .description import FighterDescription
    from .fighter_build import Built

def request_scripts(
    mkt: bytes, fighter: FighterDescription,
) -> tuple[FighterDescription, air_throw.AirThrow | None, tuple[int, ...]]:
    if fighter.air_throw_floor_px is None:
        return fighter, None, ()
    move = air_throw.read(mkt, fighter.donor_fighter_id)
    if move is None:
        raise ValueError(f"{fighter.id}: no donor air throw")
    fighter, slots = lower_air_throw.request_scripts(fighter, move)
    return fighter, move, slots


def link(
    clean: bytes, mkt: bytes, fighter: FighterDescription, built: Built,
    move: air_throw.AirThrow | None, slots: tuple[int, ...], *, fixed_gates: bool = True,
) -> Built:
    """Extend a regular linker pass, keeping every new entry visible to relocation.

    ``fixed_gates``: production reaches the ambient tick through the fixed loader's scheduler
    gate, which runs the native scheduler first; without it (the raw-loaded 16 MiB link,
    randomizer off) the tick calls the scheduler itself, as the move proofs v10-v14 did."""
    from .fighter_build import PAYLOAD_LIMIT, SCRATCH_ROM, VA_TO_ROM, _guarded

    run_moves = [name for name, spec in fighter.specials.items() if spec.get("trigger") == "run_with_block"]
    if len(run_moves) > 1:
        raise ValueError("Only one Run-with-Block command fits the current host event")
    rom = bytearray(built.rom)
    limit = SCRATCH_ROM + PAYLOAD_LIMIT
    end = SCRATCH_ROM + len(built.payload)
    # Cryo Overdrive: every imported fighter's passive power (owner, 2026-12-08). It owns the Run
    # press table; a fighter's own Block + Run command (Smoke's Invisibility) is its second record.
    shared_record = None
    if run_moves and cryo_overdrive.ENABLED:
        shared_record = commands.run_with_block_record(
            rom, clean, built.payload, built.link_va, built.selectors[run_moves[0]],
        )
    elif run_moves:  # the pre-Cryo composition: the fighter's own Run press table
        end = commands.install_run_with_block(
            rom, clean, built.payload, SCRATCH_ROM, limit, built.link_va, built.selectors[run_moves[0]],
        )
    offset = (end - SCRATCH_ROM + 15) & ~15
    start = SCRATCH_ROM + offset
    entry = built.link_va + offset
    a = Assembler(entry, cached_calls=True)
    file87 = bytearray(built.file87)
    if fighter.ambient_smoke_offset_px is not None:
        art, ticks = cyber_smoke_ambient.art_from_donor(mkt)
        art = replace(art, compressed=True)
        # The body tail's free span first (the product budget is the stock file size,
        # 2026-11-29), else appended as before.
        from .fighter_build import _free_from

        placed = effects.layout(art, _free_from(file87, built.report["chain_start"]))
        if placed.end <= body_build.TYPE_END and set(file87[placed.offset : placed.end]) == {0xFF}:
            file87[placed.offset : placed.end] = placed.data
        else:
            placed = effects.layout(art, body_build.align4(len(file87)))
            if placed.end >= body_build.SAFE_END:
                raise ValueError("Ambient effect exceeds the tested fighter art budget")
            file87 += bytes(placed.offset - len(file87)) + placed.data
        cyber_smoke_ambient.emit(a, lower_px=fighter.ambient_smoke_offset_px, call_scheduler=not fixed_gates)
        cyber_smoke_ambient.emit_puffs(a, art, placed, ticks)
        site = cyber_smoke_ambient.SCHEDULER_SITE - VA_TO_ROM
        _guarded(rom, site + 4, 0, 0)
        _guarded(rom, site, 0x0C00A184, 0x0C000000 | ((a.labels["ambient_tick"] >> 2) & 0x03FFFFFF))
    if move is not None:
        assert fighter.air_throw_floor_px is not None
        gate = lower_special.GATES[fighter.air_throw_power] if fighter.air_throw_power else None
        lower_air_throw.emit(a, clean, built, move, slots, floor_datum_px=fighter.air_throw_floor_px, gate_va=gate)
        site = lower_air_throw.BLOCK_PRESS_SLOT - VA_TO_ROM
        _guarded(rom, site, lower_air_throw.STOCK_BLOCK_PRESS, a.labels["air_block_press"])
    if cryo_overdrive.ENABLED:
        cryo_overdrive.emit(a, shared_record)
    blob = a.link()
    if cryo_overdrive.ENABLED:
        cryo_overdrive.install(rom, clean, a.labels)
    if blob:
        end = start + len(blob)
        if end > limit or rom[start:end] != clean[start:end]:
            raise ValueError("Fighter extension exceeds or overlaps the payload")
        rom[start:end] = blob
    return replace(built, rom=bytes(rom), payload=bytes(rom[SCRATCH_ROM:end]), file87=bytes(file87))


def emit_tether_gate(a: Assembler, slot: str) -> None:
    """Replay the stock mask when no tether needs the paused draw override."""
    a.andi("v0", "v0", lp.TETHER_RENDER)
    a.beqz("v0", "tether_gate_stock")
    a.la("t9", slot)
    a.lw("t9", 0, "t9")
    a.beqz("t9", "tether_gate_stock")
    a.jr("t9")
    a.nop()
    a.label("tether_gate_stock")
    a.jr_ra()
    a.nop()
