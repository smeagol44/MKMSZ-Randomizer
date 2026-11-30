"""Mana sparks as permanent Ice-recharge upgrades (owner request, 2026-11-30).

Stock (Static-confirmed, clean USA Rev. 0): the gameplay bar process loops at
``0x8005C398..0x8005D9B0`` and sleeps 2 ticks per pass (``0x8005D9A8``). Its countdown at
``sp+0x24`` is decremented every pass; when it goes negative (``0x8005C3A4``) the Ice meter
(controller ``+0x656``) gains 1, capped at ``0xA6`` (``0x8005C3B4..0x8005C3D4``), and the
countdown restarts at 3 (``addiu t1,zero,3`` in the delay slot at ``0x8005C3CC``, stored at
``0x8005C3D8``). A restart value ``r`` gives one point every ``r + 2`` passes: stock 5 passes
(10 ticks). The Mana pickup (``0x80038A58``) only sets the meter to ``0xA6``; it still does.

Three pieces, all in the shared raw-loaded file ``0x1A``:

* **counter** (the retired rainbow-wrapper slot ``[0x801B0880,0x801B08D8)``): the number of
  collected locations that hold Mana in this seed, from their MKSV collected bits (so the level
  survives stage changes, deaths and continues with no new state). Leaf; returns ``v0``, uses
  ``t0``/``t1``.
* **recharge** (the gap ``[0x801B0990,0x801B0A60)`` after the key-stage table): replaces the
  store at ``0x8005C3D8``; stores ``3 - sparks`` (the owner's v02 ladder: 10, 8, 6, 4 ticks a
  point). The original delay slot (``lui v0,0x800A`` at ``0x8005C3DC``) runs before the call, so
  it restores that ``v0`` on return.
* **marks** (same gap): replaces the quad set-up call ``jal 0x8001EAE4`` at ``0x8005CEF4``, in
  the block whose earlier set-up call carries the BOX indicator (``0x8005CDCC``). It makes the
  call, then draws one light-blue 5x5 "+" per spark with the native glyph routine
  ``0x80073CEC``, from the font's ``'`` (1x2), ``-`` (2x1) and ``.`` (1x1) glyphs. Font glyphs
  carry a drop shadow in colour 15; the marks use their own palette with colour 15 transparent
  (v02 used stock Ice Blue ``0x800B1E68`` with the ``I``/``-`` glyphs, and the shadows cut the
  cross: owner screenshot). Colour 1 is Ice Blue's ``0xFF74``.

The palette needs only colour 0 (``+0x04``), 1 (``+0x06``) and 15 (``+0x22``): the routine loads
256 entries from ``+0x04`` but the glyphs use those three. It sits in the counter's slot, grown by
the 8 unowned ``FF`` padding bytes before the Temple module to ``[0x801B0880,0x801B08E0)``, and is
passed by its uncached alias (file ``0x1A`` is raw-loaded without cache maintenance).
"""

from __future__ import annotations

from ..errors import PatchError
from ..mips import Emitter, addiu, addu, andi, jal, jr, jump, lui, lw, split_address, srl, subu, sw
from ..resource_materialization import GlobalMaterializationPlan
from ..rom import RomImage
from .base import PatchContext
from .inventory_boxes import KEY_STAGE_TABLE_ALLOC_SIZE, KEY_STAGE_TABLE_K0
from .pickup_persistence import STAGE_DESCRIPTORS
from .run_lifecycle import LIFECYCLE_MODULE_K0
from .runtime_v2 import STATE_FLAGS_OFFSET, STATE_UNCACHED_BASE
from .temple_special_check import (
    EXPANSION_FILE_ENTRY_ROM,
    EXPANSION_FILE_RDRAM,
    EXPANSION_FILE_ROM,
    TEMPLE_MODULE_CACHED_BASE,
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

MARKS_HOOK_ROM = 0x0005DAF4  # VA 0x8005CEF4: jal 0x8001EAE4 (quad set-up), a0 = 0
MARKS_HOOK_VA = 0x8005CEF4
QUAD_SETUP_VA = 0x8001EAE4
STOCK_MARKS_HOOK = 0x0C007AB9  # jal 0x8001EAE4

# Restart value per collected Mana spark: one point every r + 2 passes (2 ticks each).
# Owner ladder (v02): 10 (stock), 8, 6, 4 ticks per point, i.e. restart = 3 - sparks.
RESTART_BY_LEVEL = (3, 2, 1, 0)
RESTART_BASE = RESTART_BY_LEVEL[0]
if RESTART_BY_LEVEL != tuple(RESTART_BASE - n for n in range(len(RESTART_BY_LEVEL))):
    raise AssertionError("the recharge code computes restart = base - sparks")

# The marks: a "+" per spark, left to right (screen coordinates, as the BOX indicator's 230/210).
GLYPH_DRAW_VA = 0x80073CEC  # (palette descriptor, texture id, x, y; 0x10(sp) = 0)
ICE_BLUE_PALETTE = 0x800B1E68  # stock 16-colour descriptor: colour 1 light blue, 15 navy
ICE_BLUE = 0xFF74  # its colour 1
GLYPH_MINUS = 0x401  # "11f": 2 px and its shadow, 1 row
GLYPH_TICK = 0x403  # "'": "1f" over 2 rows
GLYPH_DOT = 0x3F7  # ".": "1f", 1 row
# A 5x5 cross centred on (x, y + 2): (glyph, dx, dy).
MARK_GLYPHS = (
    (GLYPH_TICK, 0, 0),
    (GLYPH_TICK, 0, 3),
    (GLYPH_MINUS, -2, 2),
    (GLYPH_DOT, 0, 2),
    (GLYPH_MINUS, 1, 2),
)
MARKS_X = 101  # owner screenshot: the Ice bar's frame ends near x 96 and centres near y 30
MARKS_Y = 28  # the cross's centre row on y 30
MARK_STEP = 7

COUNT_K0 = 0x801B0880  # the retired rainbow-wrapper slot (rainbow is no longer composed)
COUNT_ALLOC_SIZE = 0x60  # the retired rainbow slot (0x58) and the 8 FF bytes before the Temple module
COUNT_CODE_LIMIT = 0x40
MARK_PALETTE_K0 = COUNT_K0 + COUNT_CODE_LIMIT - 4  # descriptor: colours from +0x04
MARK_PALETTE_K1 = MARK_PALETTE_K0 | 0x20000000
COUNT_ROM = EXPANSION_FILE_ROM + (COUNT_K0 - EXPANSION_FILE_RDRAM)
MODULE_K0 = KEY_STAGE_TABLE_K0 + KEY_STAGE_TABLE_ALLOC_SIZE  # 0x801B0990
MODULE_ALLOC_SIZE = LIFECYCLE_MODULE_K0 - MODULE_K0  # 0xD0: the whole gap
MODULE_ROM = EXPANSION_FILE_ROM + (MODULE_K0 - EXPANSION_FILE_RDRAM)

if COUNT_K0 + COUNT_ALLOC_SIZE > TEMPLE_MODULE_CACHED_BASE:
    raise AssertionError("Mana counter overlaps the Temple special-check module")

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


def build_counter(locations: tuple[tuple[int, int], ...]) -> bytes:
    """``v0`` = collected Mana sparks (leaf; uses t0/t1)."""

    state_high, _ = split_address(STATE_UNCACHED_BASE)
    e = Emitter()
    e.emit(lui("t0", state_high), addiu("v0", "zero", 0))
    for offset, bit in locations:
        e.emit(lw("t1", (STATE_UNCACHED_BASE + offset - (state_high << 16)) & 0xFFFF, "t0"))
        if bit:
            e.emit(srl("t1", "t1", bit))
        e.emit(andi("t1", "t1", 1), addu("v0", "v0", "t1"))
    e.emit(jr("ra"), NOP)
    code = e.finish()
    if len(code) > COUNT_CODE_LIMIT:
        raise PatchError(f"Mana counter is 0x{len(code):X} bytes, over its 0x{COUNT_CODE_LIMIT:X}")
    palette = bytearray(COUNT_ALLOC_SIZE - COUNT_CODE_LIMIT)  # colours 0..14 from +0x04; 15 at +0x22
    palette[2:4] = ICE_BLUE.to_bytes(2, "big")  # colour 1 (colour 0 and 15 stay transparent)
    if MARK_PALETTE_K0 + 0x24 > COUNT_K0 + COUNT_ALLOC_SIZE:
        raise AssertionError("the marks palette's colour 15 must lie in the slot")
    return code + b"\xff" * (COUNT_CODE_LIMIT - len(code)) + bytes(palette)


def _recharge() -> list[int]:
    """At 0x8005C3D8: the caller's countdown (its sp+0x24) = 3 - sparks; v0 back to 0x800A0000."""

    return [
        addiu("sp", "sp", -8),
        sw("ra", 0, "sp"),
        jal(COUNT_K0),
        NOP,
        addiu("t1", "zero", RESTART_BASE),
        subu("t1", "t1", "v0"),
        sw("t1", 0x24 + 8, "sp"),
        lw("ra", 0, "sp"),
        lui("v0", 0x800A),  # the stock delay slot's value
        jr("ra"),
        addiu("sp", "sp", 8),
    ]


def _module_body(glyph_k0: int) -> Emitter:
    """The recharge entry, then the marks entry (calls the glyph helper at ``glyph_k0``)."""

    e = Emitter()
    e.emit(*_recharge())
    e.emit(
        addiu("sp", "sp", -0x28),
        sw("ra", 0x24, "sp"),
        sw("s0", 0x20, "sp"),
        sw("s1", 0x1C, "sp"),
        jal(QUAD_SETUP_VA),  # the displaced stock call (a0 as the caller set it)
        sw("zero", 0x10, "sp"),  # the glyph routine's fifth argument (above the callee's homes)
        jal(COUNT_K0),
        addiu("s1", "zero", MARKS_X),
    )
    e.beq("v0", "zero", "done")
    e.emit(addu("s0", "v0", "zero"))
    e.label("loop")
    for glyph, dx, dy in MARK_GLYPHS:
        e.emit(
            addiu("a1", "zero", glyph),
            addiu("a2", "s1", dx),
            jal(glyph_k0),
            addiu("a3", "zero", MARKS_Y + dy),
        )
    e.emit(addiu("s0", "s0", -1))
    e.bne("s0", "zero", "loop")
    e.emit(addiu("s1", "s1", MARK_STEP))
    e.label("done")
    e.emit(
        lw("ra", 0x24, "sp"),
        lw("s0", 0x20, "sp"),
        lw("s1", 0x1C, "sp"),
        jr("ra"),
        addiu("sp", "sp", 0x28),
    )
    return e


def build_module() -> tuple[bytes, int]:
    """The recharge entry (at MODULE_K0) and the marks entry; returns (code, marks entry)."""

    marks_k0 = MODULE_K0 + 4 * len(_recharge())
    glyph_k0 = MODULE_K0 + len(_module_body(MODULE_K0).finish())
    e = _module_body(glyph_k0)
    high, low = split_address(MARK_PALETTE_K1)
    e.emit(lui("a0", high), jump(GLYPH_DRAW_VA), addiu("a0", "a0", low))  # tail call
    code = e.finish()
    if len(code) > MODULE_ALLOC_SIZE:
        raise PatchError(f"Mana module is 0x{len(code):X} bytes, over its slice")
    return code + b"\xff" * (MODULE_ALLOC_SIZE - len(code)), marks_k0


class ManaUpgradePatch:
    """Each collected Mana spark permanently speeds up Ice recharge, shown as a "+" by the bar."""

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
        rom.expect_bytes(COUNT_ROM, b"\xff" * COUNT_ALLOC_SIZE)
        rom.expect_bytes(MODULE_ROM, b"\xff" * MODULE_ALLOC_SIZE)
        rom.expect_u32(STOCK_RESTART_ROM, STOCK_RESTART)
        rom.expect_u32(HOOK_ROM, STOCK_HOOK)
        rom.expect_u32(HOOK_ROM + 4, STOCK_DELAY)
        rom.expect_u32(MARKS_HOOK_ROM, STOCK_MARKS_HOOK)
        module, marks_k0 = build_module()
        rom.write_bytes(COUNT_ROM, build_counter(self.locations))
        rom.write_bytes(MODULE_ROM, module)
        rom.write_u32(HOOK_ROM, jal(MODULE_K0))
        rom.write_u32(MARKS_HOOK_ROM, jal(marks_k0))
        where = ", ".join(f"+0x{offset:02X} bit {bit}" for offset, bit in self.locations) or "none"
        return (
            (
                f"Mana recharge upgrade: counter 0x{COUNT_K0:08X}, recharge 0x{MODULE_K0:08X} "
                f"(hook 0x{HOOK_VA:08X}), marks 0x{marks_k0:08X} (hook 0x{MARKS_HOOK_VA:08X}); "
                f"Mana locations {where}; restart by level {RESTART_BY_LEVEL}"
            ),
        )
