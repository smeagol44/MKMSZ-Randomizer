"""Cyber Smoke’s optional ambient presentation, separate from SMRE moves."""
from __future__ import annotations

from . import (
    effects,
    host,
    lower_projectile,
    lower_special,
    mkt_effects,
)
from .mips import Assembler

SCHEDULER_SITE = 0x800131A4
SCHEDULER = 0x80028610
LIVE_PUFF_LIMIT = 3
# A new burst only once no puff of the last one is alive (2026-11-30): each puff takes a texture
# slot from the stock top-down storage, which a release only raises when it frees the lowest
# slot, so overlapping puffs walked storage down until it ran out (minimap proof B readout fell to
# 1 KiB while idle). With a gap every burst gives all its storage back. Same code size as before
# (no room in the fighter file for a slot pool). False: as accepted before.
PUFF_GAP = True
BURST_CHILDREN = 2
STAGE_EVENT_STATE = 0x802ECE18
ACTIVE_STAGE = 2  # native Pause and Inventory entry both use this stage event state

# Four bursts over 18 gameplay updates. Positions in sprite pixels centred on
# MKMSZ's body anchor, with the range of MKT's paired ambient children.
BURSTS = (
    (4, (-13, -22), (11, 13)),
    (5, (16, -15), (-5, 22)),
    (4, (-18, 4), (6, -28)),
    (5, (14, 19), (-7, -9)),
)


def emit(a: Assembler, *, legacy_pause_gate: bool = False, lower_px: int = 0, call_scheduler: bool = True) -> None:
    """Call the native scheduler, then admit a new burst if the stage can host it."""
    a.label("ambient_tick")
    a.addiu("sp", "sp", -0x28)
    a.sw("ra", 0x24, "sp")
    for i, register in enumerate(("s0", "s1", "s2", "s3", "s4")):
        a.sw(register, 0x10 + 4 * i, "sp")
    if call_scheduler:
        a.jal(SCHEDULER)
    a.li("t0", lower_projectile.GAME_STATE)
    if legacy_pause_gate:
        a.lh("t0", 0, "t0")
        a.li("t1", 1)
        a.bne("t0", "t1", "ambient_done")
    else:
        # Ordinary entry sets this halfword to 0; Start resume sets it to 1.
        a.lhu("t1", 0, "t0")
        a.slti("t1", "t1", 2)
        a.beqz("t1", "ambient_done")
        a.lhu("t1", STAGE_EVENT_STATE - lower_projectile.GAME_STATE, "t0")
        a.li("t0", ACTIVE_STAGE)
        a.bne("t1", "t0", "ambient_done")
    a.li("t0", host.PLAYER_CTRL)
    a.lw("a0", 0, "t0")
    a.beqz("a0", "ambient_done")
    a.lhu("t0", lower_projectile.CTRL_HEALTH, "a0")
    a.beqz("t0", "ambient_done")
    a.lhu("t0", lower_special.CTRL_STEALTH, "a0")
    a.andi("t0", "t0", lower_special.STEALTH_BIT)
    a.bnez("t0", "ambient_done")
    a.lw("s0", host.CTRL_ACTOR, "a0")
    a.beqz("s0", "ambient_done")
    a.li("t0", lower_projectile.PLAYER_ACTOR)
    a.lw("t0", 0, "t0")
    a.bne("s0", "t0", "ambient_done")
    a.lhu("t0", 0x78, "s0")
    a.li("t1", lower_projectile.PLAYER_TYPE)
    a.bne("t0", "t1", "ambient_done")
    a.li("t0", effects.FILE87_BASE_PTR)
    a.lw("t0", 0, "t0")
    a.beqz("t0", "ambient_done")
    a.lw("t1", host.ACTOR_FILE_BASE, "s0")
    a.bne("t0", "t1", "ambient_done")
    a.la("t0", "ambient_cadence")
    a.lw("t1", 0, "t0")
    a.beqz("t1", "ambient_burst")
    a.addiu("t1", "t1", -1)
    a.sw("t1", 0, "t0")
    a.beq("zero", "zero", "ambient_done")

    a.label("ambient_burst")
    a.lw("t1", 4, "t0")
    a.la("s4", "ambient_placements")
    a.sll("t2", "t1", 3)
    a.sll("t3", "t1", 2)
    a.addu("t2", "t2", "t3")
    a.addu("s4", "s4", "t2")
    a.lw("t2", 0, "s4")
    a.addiu("t1", "t1", 1)
    a.andi("t1", "t1", len(BURSTS) - 1)
    a.sw("t2", 0, "t0")
    a.sw("t1", 4, "t0")

    # Scan every active process before admitting either child. The same identity
    # covers pending construction, visible animation and texture release.
    a.li("s1", lower_projectile.CONTROLLER_LIST)
    a.la("s2", "ambient_descriptor")
    a.li("s3", BURST_CHILDREN if PUFF_GAP else LIVE_PUFF_LIMIT)
    a.li("t0", lower_projectile.CONTROLLER_CAPACITY)
    a.lw("t1", 0, "s1")
    a.move("t2", "zero")
    a.label("ambient_scan")
    a.beqz("t1", "ambient_admit")
    a.beqz("t0", "ambient_done")
    a.bne("t1", "a0", "ambient_check_puff")
    a.li("t2", 1)
    a.label("ambient_check_puff")
    a.lhu("t3", 0x6D8, "t1")
    a.li("t4", effects.EFFECT_PROCESS_ID)
    a.bne("t3", "t4", "ambient_next")
    a.lw("t3", effects.FX_DESCRIPTOR, "t1")
    a.bne("t3", "s2", "ambient_next")
    a.addiu("s3", "s3", -BURST_CHILDREN if PUFF_GAP else -1)  # gap: any live puff refuses the burst
    a.beqz("s3", "ambient_done")
    a.label("ambient_next")
    a.lw("t1", 0, "t1")
    a.addiu("t0", "t0", -1)
    a.beq("zero", "zero", "ambient_scan")

    a.label("ambient_admit")
    a.beqz("t2", "ambient_done")  # Inventory can replace the gameplay list.
    # The scheduler leaves CURRENT_CTRL null. Native process creation inserts
    # after CURRENT_CTRL, so use its list sentinel until both attempts finish.
    a.lui("t0", host.hi(host.CURRENT_CTRL))
    a.sw("s1", host.lo(host.CURRENT_CTRL), "t0")
    for index in (1, 2):
        if index == 2:
            a.addiu("s3", "s3", -1)
            a.beqz("s3", "ambient_restore")
        a.move("a0", "s0")
        a.move("a1", "s2")
        a.lw("a2", 4 * index, "s4")
        a.li("a3", effects.FRONT_SUBLAYER)
        a.jal_label("ambient_spawn_xy")
    a.label("ambient_restore")
    a.lui("t0", host.hi(host.CURRENT_CTRL))
    a.sw("zero", host.lo(host.CURRENT_CTRL), "t0")
    a.label("ambient_done")
    for i, register in enumerate(("s0", "s1", "s2", "s3", "s4")):
        a.lw(register, 0x10 + 4 * i, "sp")
    a.lw("ra", 0x24, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x28)

    a.label("ambient_cadence")
    a.raw(0)
    a.raw(0)
    a.label("ambient_placements")
    for interval, *pair in BURSTS:
        a.raw(interval - 1)
        for dx, dy in pair:
            a.raw((((dy + lower_px) * host.UNITS_PER_TEXEL) << 16) | ((dx * host.UNITS_PER_TEXEL) & 0xFFFF))


def art_from_donor(mkt: bytes) -> tuple[effects.EffectArt, int]:
    """MKT's body smoke and rocket smoke use the same ring descriptors."""
    source = mkt_effects.read(mkt, 4, 3)
    dictionary = mkt_effects.SHARED_DICTIONARY - 0x80000000
    art = mkt_effects.art(mkt, source, [mkt[dictionary:dictionary + 0x100]])
    return art, (source.ticks_per_frame + 1) // 2


def emit_puffs(a: Assembler, art: effects.EffectArt, placed: effects.EffectLayout, ticks: int) -> None:
    effects.emit_spawn(a, "ambient_spawn", "ambient_puff")
    effects.emit_process(a, "ambient_puff", render_position=True, drift=(0x7000, -0x20000))
    effects.emit_descriptor(a, "ambient_descriptor", placed, art, ticks, mkt_effects.TRAIL_RESERVE)


def emit_scheduler_gate(a: Assembler, slot: str, file_offset: int) -> None:
    """Run the original scheduler before testing the lifetime of the relocated puff code."""
    a.addiu("sp", "sp", -0x18)
    a.sw("ra", 0x14, "sp")
    a.jal(SCHEDULER)
    a.lw("ra", 0x14, "sp")
    a.addiu("sp", "sp", 0x18)
    a.li("t0", lower_projectile.GAME_STATE)
    a.lhu("t1", 0, "t0")
    a.slti("t1", "t1", 2)
    a.beqz("t1", "ambient_gate_done")
    a.lhu("t1", STAGE_EVENT_STATE - lower_projectile.GAME_STATE, "t0")
    a.addiu("t1", "t1", -ACTIVE_STAGE)
    a.bnez("t1", "ambient_gate_done")
    a.li("t0", lower_projectile.PLAYER_ACTOR)
    a.lw("t0", 0, "t0")
    a.beqz("t0", "ambient_gate_done")
    a.lw("t0", host.ACTOR_FILE_BASE, "t0")
    a.li("t1", file_offset + 0x20000000)
    a.addu("t0", "t0", "t1")
    a.la("t9", slot)
    a.lw("t9", 0, "t9")
    a.bne("t0", "t9", "ambient_gate_done")
    a.jr("t9")
    a.nop()
    a.label("ambient_gate_done")
    a.jr_ra()
    a.nop()
