"""Box indicator, style B (owner, 2026-11-30): ``BOX 1 2 3 4`` with the active box lit.

Composes after :class:`BoxIndicatorPatch` (Runtime-confirmed ``BOX n OF 4``), whose wrapper in
the stock string region ``0x800AEE24`` is called from the bar process at ``0x8005CDCC``. That
region (``0x74`` bytes) is too small for the new drawing, so it becomes a trampoline to a routine
in the Runtime V2 payload's unused tail ``[0x801AF700,0x801AF7D0)`` (``0xD0`` bytes; the payload
is ``0x3B0`` bytes, so the tail is part of every payload DMA). The routine runs from KSEG1, as
the payload's code does and as the retired rainbow helper did from this same tail; it reaches
stock routines through ``t9``.

Drawing, at the indicator's old place (x 230, y 210):

* ``BOX`` with the native text routine ``0x80073E74`` in the white list font ``0x800B1E20``
  (as before; it advances each glyph by its width + 2: B 5, O 7, X 6, so it ends at x 254);
* the digits ``1``..``4`` (texture IDs ``0x3EC..0x3EF``) at x 258 + 8n with the glyph routine
  ``0x80073CEC``: grey (stock palette ``0x800B1D5C``) or, for the active box (byte
  ``0x800A60EB``, 0..3, which the old wrapper read), Ice Blue ``0x800B1E68``.
"""

from __future__ import annotations

from ..data.addresses import PROVEN_PAYLOAD_ROM
from ..errors import PatchError
from ..mips import Emitter, addiu, jalr, jr, lbu, lui, lw, sll, split_address, sw
from ..rom import RomImage
from .base import PatchContext
from .box_indicator import (
    BOX_HOOK_CALL,
    BOX_REGION,
    BOX_REGION_ROM,
    BOX_WRAPPER_VA,
    HUD_HOOK_ROM,
)
from .native_payload import kseg1_alias
from .runtime_v2 import CODE_CACHED_BASE, CODE_SIZE
from .toasty_constants import CALL_TRAMP_ROM

NOP = 0

ROUTINE_OFFSET = 0x2E0  # the Runtime V2 payload's optional tail (rainbow's, retired)
ROUTINE_K1 = kseg1_alias(CODE_CACHED_BASE + ROUTINE_OFFSET)  # 0xA01AF700
ROUTINE_ROM = PROVEN_PAYLOAD_ROM + ROUTINE_OFFSET
ROUTINE_SIZE = CODE_SIZE - ROUTINE_OFFSET  # 0xD0

QUAD_SETUP_VA = 0x8001EAE4  # the displaced stock call at 0x8005CDCC
TEXT_DRAW_VA = 0x80073E74
GLYPH_DRAW_VA = 0x80073CEC
ACTIVE_BOX_VA = 0x800A60EB  # 0..3
WHITE_FONT = 0x800B1E20
GREY_PALETTE = 0x800B1D5C  # stock 16-colour descriptor: colour 1 grey
BLUE_PALETTE = 0x800B1E68  # stock Ice Blue (the Mana marks' and Power Upgrade herbs' colour)
DIGIT_ONE = 0x3EC
BOX_X, BOX_Y = 230, 210
DIGITS_X, DIGIT_STEP = 258, 8


def _call(address: int) -> list[int]:
    high, low = split_address(address)
    return [lui("t9", high), addiu("t9", "t9", low), jalr("t9")]


def build_trampoline() -> bytes:
    """At 0x800AEE24 (KSEG0, called with ra = the bar process): jump to the KSEG1 routine."""

    high, low = split_address(ROUTINE_K1)
    code = Emitter()
    code.emit(lui("t9", high), addiu("t9", "t9", low), jr("t9"), NOP)
    return code.finish()


def build_routine() -> bytes:
    page = 0x800B0000
    if not all(page - 0x8000 <= a < page + 0x8000 for a in (WHITE_FONT, GREY_PALETTE, BLUE_PALETTE)):
        raise AssertionError("box digits: the stock data must be reachable from 0x800B0000")
    box_text = ROUTINE_K1 + ROUTINE_SIZE - 4
    text_high, text_low = split_address(box_text)
    e = Emitter()
    e.emit(
        addiu("sp", "sp", -0x20),
        sw("ra", 0x1C, "sp"),
        sw("s0", 0x18, "sp"),
        *_call(QUAD_SETUP_VA),  # a0 as the caller set it
        NOP,
        lui("t0", page >> 16),
        addiu("t1", "t0", WHITE_FONT - page),
        sw("t1", 0x10, "sp"),  # the text routine's font; its low bits read as glyph flags 0
        lui("a0", text_high),
        addiu("a0", "a0", text_low),
        addiu("a1", "zero", BOX_X),
        addiu("a2", "zero", BOX_Y),
        *_call(TEXT_DRAW_VA),
        addiu("a3", "zero", 2),
        sw("zero", 0x10, "sp"),  # the glyph routine's fifth argument
        addiu("s0", "zero", 3),
    )
    e.label("digit")
    active_high, active_low = split_address(ACTIVE_BOX_VA)
    e.emit(lui("t0", active_high), lbu("t0", active_low, "t0"), lui("a0", page >> 16))
    e.bne("t0", "s0", "grey")
    e.emit(addiu("a0", "a0", GREY_PALETTE - page))
    e.emit(addiu("a0", "a0", BLUE_PALETTE - GREY_PALETTE))
    e.label("grey")
    e.emit(
        addiu("a1", "s0", DIGIT_ONE),
        sll("a2", "s0", 3),
        addiu("a2", "a2", DIGITS_X),
        *_call(GLYPH_DRAW_VA),
        addiu("a3", "zero", BOX_Y),
    )
    e.bne("s0", "zero", "digit")
    e.emit(addiu("s0", "s0", -1))
    e.emit(lw("ra", 0x1C, "sp"), lw("s0", 0x18, "sp"), jr("ra"), addiu("sp", "sp", 0x20))
    code = e.finish()
    if DIGIT_STEP != 8:
        raise AssertionError("the digit x is sll 3")
    if len(code) > ROUTINE_SIZE - 4:
        raise PatchError(f"box digits routine is 0x{len(code):X} bytes, over its 0x{ROUTINE_SIZE - 4:X}")
    return code + bytes(ROUTINE_SIZE - 4 - len(code)) + b"BOX\x00"


class BoxDigitsPatch:
    """Redraw the gameplay box indicator as ``BOX 1 2 3 4`` with the active box lit."""

    name = "box-digits"

    def apply(self, rom: RomImage, context: PatchContext) -> tuple[str, ...]:
        del context
        # The v1 wrapper and its text; the region's last 0x0C bytes are Toasty's call trampoline
        # when Toasty is composed (it guards the whole v1 region, so this patch runs after it).
        owned = CALL_TRAMP_ROM - BOX_REGION_ROM
        rom.expect_u32(HUD_HOOK_ROM, BOX_HOOK_CALL)
        rom.expect_bytes(BOX_REGION_ROM, BOX_REGION[:owned])
        rom.expect_bytes(ROUTINE_ROM, bytes(ROUTINE_SIZE))
        trampoline = build_trampoline()
        rom.write_bytes(BOX_REGION_ROM, trampoline + bytes(owned - len(trampoline)))
        rom.write_bytes(ROUTINE_ROM, build_routine())
        return (
            (
                f"box indicator BOX 1 2 3 4: trampoline 0x{BOX_WRAPPER_VA:08X} -> routine "
                f"0x{ROUTINE_K1:08X} (Runtime V2 tail, ROM 0x{ROUTINE_ROM:08X}); active digit Ice Blue"
            ),
        )
