"""The first Scorpion's palette for an imported fighter (owner report, 2026-11-30)."""

from __future__ import annotations

import colorsys
import os
from pathlib import Path

import pytest

from mkmszr.fighter_import import body_build as bb
from mkmszr.fighter_import import scorpion_palette as sp
from mkmszr.patches import palette as pal

CLEAN = os.environ.get("MKMSZR_CLEAN_ROM")
needs_rom = pytest.mark.skipif(not CLEAN, reason="needs MKMSZR_CLEAN_ROM")


def _word(data: bytes | bytearray, offset: int, index: int) -> int:
    return int.from_bytes(data[offset + 2 * index : offset + 2 * index + 2], "big")


@needs_rom
def test_scorpion_gets_the_fighters_colours_with_gold_clothing() -> None:
    clean = Path(CLEAN).read_bytes()[bb.FILE87_ROM : bb.FILE87_ROM + bb.FILE87_SIZE]
    file87 = bytearray(clean)
    colours = [pal.encode_bgr555(0, 0, 0, 0), pal.encode_bgr555(4, 20, 8, 0),  # a green
               pal.encode_bgr555(10, 10, 10, 0)]  # a grey  # fmt: skip
    for i, word in enumerate(colours):
        file87[bb.PALETTE_OFF + 2 * i : bb.PALETTE_OFF + 2 * i + 2] = word.to_bytes(2, "big")
    assert sp.clothing_entries(file87, None)[:1] == (1,)  # the green, not the grey
    entries = sp.apply(file87, clean, {"entries": [1]})
    assert entries == (1,)
    assert _word(file87, sp.ALT_PALETTE_OFF, 2) == colours[2]  # not clothing: unchanged
    red, green, blue, _ = pal.decode_bgr555(_word(file87, sp.ALT_PALETTE_OFF, 1))
    hue, saturation, value = colorsys.rgb_to_hsv(red / 31, green / 31, blue / 31)
    assert 15 <= hue * 360 <= 55 and saturation > 0.5  # Scorpion's gold/orange
    assert abs(value - 20 / 31) < 0.05  # the fighter's brightness
    # the rest of the alternate palette (Sub-Zero's clothing in Scorpion's gold) is stock
    assert file87[sp.ALT_PALETTE_OFF + 32 :] == clean[sp.ALT_PALETTE_OFF + 32 :]
