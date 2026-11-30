"""Mana sparks as permanent Ice-recharge upgrades (owner request, 2026-11-30).

Stock (Static-confirmed, clean USA Rev. 0): the gameplay bar process loops at
``0x8005C398..0x8005D9B0`` and sleeps 2 ticks per pass (``0x8005D9A8``). Its countdown at
``sp+0x24`` is decremented every pass; when it goes negative (``0x8005C3A4``) the Ice meter
(controller ``+0x656``) gains 1, capped at ``0xA6`` (``0x8005C3B4..0x8005C3D4``), and the
countdown restarts at 3 (``addiu t1,zero,3`` in the delay slot at ``0x8005C3CC``, stored at
``0x8005C3D8``). A restart value ``r`` gives one point every ``r + 2`` passes: stock 5 passes
(10 ticks). The Mana pickup (``0x80038A58``) only sets the meter to ``0xA6``; it still does.

This patch replaces the store at ``0x8005C3D8`` with a call to a small module in the shared
file-``0x1A`` gap ``[0x801B0990,0x801B0A60)`` (between the key-stage table and lifecycle v06).
The module counts the collected locations that hold Mana in this seed (their MKSV collected
bits, so the level survives stage changes, deaths and continues with no new state) and stores
the restart value for that count. The original delay-slot instruction (``lui v0,0x800A`` at
``0x8005C3DC``) runs before the call, so the module keeps ``v0``; it uses ``t0``/``t1`` (dead
there) and saves ``t2``.
"""

from __future__ import annotations

from ..errors import PatchError
from ..mips import Emitter, addiu, addu, andi, jal, jr, lbu, lui, lw, split_address, srl, sw
from ..resource_materialization import GlobalMaterializationPlan
from ..rom import RomImage
from .base import PatchContext
from .inventory_boxes import KEY_STAGE_TABLE_ALLOC_SIZE, KEY_STAGE_TABLE_K0
from .native_payload import kseg1_alias
from .pickup_persistence import STAGE_DESCRIPTORS
from .run_lifecycle import LIFECYCLE_MODULE_K0
from .runtime_v2 import STATE_FLAGS_OFFSET, STATE_UNCACHED_BASE
from .temple_special_check import (
    EXPANSION_FILE_ENTRY_ROM,
    EXPANSION_FILE_RDRAM,
    EXPANSION_FILE_ROM,
    TEMPLE_SPECIAL_CHECK_STATE_MASK,
)

NOP = 0
MANA_KEY = "mana"

HOOK_ROM = 0x0005CFD8  # VA 0x8005C3D8: sw t1,0x24(sp), the countdown restart store
HOOK_VA = 0x8005C3D8
STOCK_HOOK = 0xAFA90024  # sw t1,0x24(sp)
STOCK_DELAY = 0x3C02800A  # 0x8005C3DC lui v0,0x800A (the call's delay slot)
STOCK_RESTART_ROM = 0x0005CFCC  # 0x8005C3CC addiu t1,zero,3
STOCK_RESTART = 0x24090003

# Restart value per collected Mana spark: one point every r + 2 passes (2 ticks each).
# Owner ladder (v02): 10 (stock), 8, 6, 4 ticks per point.
RESTART_BY_LEVEL = (3, 2, 1, 0)

MODULE_K0 = KEY_STAGE_TABLE_K0 + KEY_STAGE_TABLE_ALLOC_SIZE  # 0x801B0990
MODULE_ALLOC_SIZE = 0x80
MODULE_ROM = EXPANSION_FILE_ROM + (MODULE_K0 - EXPANSION_FILE_RDRAM)

if MODULE_K0 + MODULE_ALLOC_SIZE > LIFECYCLE_MODULE_K0:
    raise AssertionError("Mana upgrade module overlaps lifecycle v06")

_TEMPLE_SPECIAL = (STATE_FLAGS_OFFSET, TEMPLE_SPECIAL_CHECK_STATE_MASK.bit_length() - 1)


def mana_locations(plan: GlobalMaterializationPlan) -> tuple[tuple[int, int], ...]:
    """(MKSV state offset, bit) of every location that holds Mana in this plan."""

    found = []
    for item in plan.assignments:
        if item.item_key != MANA_KEY:
            continue
        offset = STAGE_DESCRIPTORS[item.stage_id][1]
        if not offset or item.destination_index >= 32:
            raise PatchError(f"Mana at stage {item.stage_id} has no persistent collected bit")
        found.append((offset, item.destination_index))
    if plan.temple_special_item_key == MANA_KEY:
        found.append(_TEMPLE_SPECIAL)
    if len(found) >= len(RESTART_BY_LEVEL):
        raise PatchError(f"{len(found)} Mana locations exceed the {len(RESTART_BY_LEVEL) - 1}-step ladder")
    return tuple(sorted(found))


def build_module(locations: tuple[tuple[int, int], ...]) -> bytes:
    """Count collected Mana locations; store that level's restart value at the caller's sp+0x24."""

    table_k1 = kseg1_alias(MODULE_K0 + MODULE_ALLOC_SIZE - 4)
    table_high, table_low = split_address(table_k1)
    state_high, _ = split_address(STATE_UNCACHED_BASE)
    e = Emitter()
    e.emit(addiu("sp", "sp", -8), sw("t2", 0, "sp"), lui("t0", state_high), addiu("t1", "zero", 0))
    for offset, bit in locations:
        word = (STATE_UNCACHED_BASE + offset - (state_high << 16)) & 0xFFFF
        e.emit(lw("t2", word, "t0"))
        if bit:
            e.emit(srl("t2", "t2", bit))
        e.emit(andi("t2", "t2", 1), addu("t1", "t1", "t2"))
    e.emit(
        lui("t0", table_high),
        addu("t0", "t0", "t1"),
        lbu("t1", table_low, "t0"),
        addiu("t1", "t1", -1),  # the table holds restart + 1
        sw("t1", 0x24 + 8, "sp"),
        lw("t2", 0, "sp"),
        jr("ra"),
        addiu("sp", "sp", 8),
    )
    code = e.finish()
    table = bytes(r + 1 for r in RESTART_BY_LEVEL)
    if len(code) > MODULE_ALLOC_SIZE - 4:
        raise PatchError(f"Mana upgrade module is 0x{len(code):X} bytes, over its slice")
    return code + b"\xff" * (MODULE_ALLOC_SIZE - 4 - len(code)) + table


class ManaUpgradePatch:
    """Each collected Mana spark permanently speeds up Ice recharge."""

    name = "mana-upgrade"

    def __init__(self, plan: GlobalMaterializationPlan) -> None:
        self.locations = mana_locations(plan)

    def apply(self, rom: RomImage, context: PatchContext) -> tuple[str, ...]:
        del context
        start = rom.read_u32(EXPANSION_FILE_ENTRY_ROM)
        end = rom.read_u32(EXPANSION_FILE_ENTRY_ROM + 4)
        module_end = MODULE_ROM + MODULE_ALLOC_SIZE
        if start != EXPANSION_FILE_ROM or end < module_end:
            raise PatchError(
                f"Mana upgrade requires shared file 0x1A at 0x{EXPANSION_FILE_ROM:08X} covering "
                f"0x{module_end:08X}; entry is 0x{start:08X}..0x{end:08X}"
            )
        rom.expect_bytes(MODULE_ROM, b"\xff" * MODULE_ALLOC_SIZE)
        rom.expect_u32(STOCK_RESTART_ROM, STOCK_RESTART)
        rom.expect_u32(HOOK_ROM, STOCK_HOOK)
        rom.expect_u32(HOOK_ROM + 4, STOCK_DELAY)
        rom.write_bytes(MODULE_ROM, build_module(self.locations))
        rom.write_u32(HOOK_ROM, jal(MODULE_K0))
        where = ", ".join(f"+0x{offset:02X} bit {bit}" for offset, bit in self.locations) or "none"
        return (
            (
                f"Mana recharge upgrade: module 0x{MODULE_K0:08X} (ROM 0x{MODULE_ROM:08X}, "
                f"0x{MODULE_ALLOC_SIZE:X} bytes); hook 0x{HOOK_VA:08X}; Mana locations {where}; "
                f"restart by level {RESTART_BY_LEVEL}"
            ),
        )
