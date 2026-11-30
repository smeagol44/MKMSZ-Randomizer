"""The first Scorpion's palette for an imported fighter (owner report, 2026-11-30).

The first visible ``SCORPION`` (fighter type ``0x12``, Temple) is not his own character: the game
draws him with the player's fighter file ``0x87`` and an alternate palette record right after the
player's (file ``+0x458CC``, colours ``+0x458D0``), Sub-Zero's clothing entries ``0x21..0x3F``
turned from blue to Scorpion's gold. An imported fighter draws with entries ``0..15`` of his own
palette (``body_build.PALETTE_OFF``), and those entries of the alternate palette still held stock
Sub-Zero's greys and skin, so Scorpion showed in scrambled colours (Sektor's frozen build fixed
it by hand: proof v60, Runtime-confirmed; the generic build did not).

:func:`apply` writes the fighter's own 16 colours into the alternate palette with his clothing
entries turned to Scorpion's colours. Hue and saturation come from stock Scorpion: the stock
Sub-Zero clothing entry of the nearest brightness gives its Scorpion counterpart's, so light
shades are gold and dark ones orange, as on the real Scorpion (a fighter's own saturation left
Reptile's greens khaki); the brightness stays the fighter's. Clothing entries: the description's
``outfit.entries`` (Sektor, Reptile, Rayden), else every coloured entry (saturation at least
``AUTO_SATURATION``: Cyber Smoke's purples, not his greys).
"""

from __future__ import annotations

import colorsys

from ..patches import palette as pal
from .body_build import PALETTE_OFF

ALT_PALETTE_OFF = 0x458D0  # file 0x87: the type-0x12 palette's colours (record +0x458CC)
STOCK_CLOTHING = range(0x21, 0x40)  # Sub-Zero's blue entries, Scorpion's gold in the alternate
BODY_ENTRIES = 16
AUTO_SATURATION = 0.15  # Smoke's lightest purple (entry 1) is 0.23; his greys are 0


def _hsv(word: int) -> tuple[float, float, float]:
    red, green, blue, _high = pal.decode_bgr555(word)
    return colorsys.rgb_to_hsv(red / 31.0, green / 31.0, blue / 31.0)


def _word(data: bytes | bytearray, offset: int, index: int) -> int:
    return int.from_bytes(data[offset + 2 * index : offset + 2 * index + 2], "big")


def clothing_entries(file87: bytes | bytearray, outfit: dict | None) -> tuple[int, ...]:
    if outfit and outfit.get("entries"):
        return tuple(int(e, 0) if isinstance(e, str) else int(e) for e in outfit["entries"])
    return tuple(i for i in range(1, BODY_ENTRIES) if _hsv(_word(file87, PALETTE_OFF, i))[1] >= AUTO_SATURATION)


def apply(file87: bytearray, clean_file: bytes, outfit: dict | None) -> tuple[int, ...]:
    """Write the alternate palette's body entries in place; returns the clothing entries."""

    ramp = [(_hsv(_word(clean_file, PALETTE_OFF, i))[2], *_hsv(_word(clean_file, ALT_PALETTE_OFF, i))[:2])
            for i in STOCK_CLOTHING]  # (Sub-Zero brightness, Scorpion hue, Scorpion saturation)  # fmt: skip
    entries = clothing_entries(file87, outfit)
    for i in range(BODY_ENTRIES):
        word = _word(file87, PALETTE_OFF, i)
        if i in entries:
            value = _hsv(word)[2]
            _v, hue, saturation = min(ramp, key=lambda r: (abs(r[0] - value), r[1], r[2]))
            rgb = colorsys.hsv_to_rgb(hue, saturation, value)
            channels = [max(0, min(31, round(c * 31.0))) for c in rgb]
            word = pal.encode_bgr555(*channels, word & 0x8000)
        file87[ALT_PALETTE_OFF + 2 * i : ALT_PALETTE_OFF + 2 * i + 2] = word.to_bytes(2, "big")
    return entries
