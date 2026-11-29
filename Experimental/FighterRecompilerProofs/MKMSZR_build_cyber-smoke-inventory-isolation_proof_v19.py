"""Isolate the rich Inventory renderer on the exact Cyber Smoke v18 proof."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from struct import pack_into, unpack_from

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from mkmszr.checksum import calculate_crc_6102
from mkmszr.mips import jal
from mkmszr.patches import inventory_hud as hud

V18_SHA256 = "745c9df5d28b65d6f86d300c87c6e0e1ddb9bffeb8fa7ed1e58ab8ffce24a2ea"
RICH_HUD_CALL = jal(hud.SHARED_TRAMP_VA)
PAPER_TRAMPOLINE = bytes.fromhex("3C19A01B")
RESTORE_WORDS = (
    (hud.ROW_HOOK_ROM, RICH_HUD_CALL, hud.EXPECTED_ROW_HOOK),
    (hud.PREVIEW_HOOK_ROM, RICH_HUD_CALL, hud.EXPECTED_PREVIEW_HOOK),
    (hud.SECOND_LABEL_DRAW_ROM, 0, hud.EXPECTED_SECOND_TEXT_DRAW),
    (hud.SECOND_VALUE_DRAW_ROM, RICH_HUD_CALL, hud.EXPECTED_SECOND_TEXT_DRAW),
)


def build(rom: bytes) -> bytes:
    """Disconnect the rich draws and their only paths into the lazy HUD allocator."""
    if hashlib.sha256(rom).hexdigest() != V18_SHA256:
        raise ValueError("This proof requires the exact Cyber Smoke composition v18 ROM")
    patched = bytearray(rom)
    for offset, expected, original in RESTORE_WORDS:
        if unpack_from(">I", rom, offset)[0] != expected:
            raise ValueError(f"Unexpected Inventory draw instruction at 0x{offset:X}")
        pack_into(">I", patched, offset, original)
    start = hud.RETIRED_START_ROM
    if rom[start : start + len(PAPER_TRAMPOLINE)] != PAPER_TRAMPOLINE:
        raise ValueError("Unexpected rich Inventory paper trampoline")
    # The stock paper caller targets the entry of this span in both builds.
    patched[start : hud.RETIRED_END_ROM] = hud.EXPECTED_RETIRED_REGION
    pack_into(">II", patched, 0x10, *calculate_crc_6102(patched))
    return bytes(patched)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v18", type=Path)
    parser.add_argument("--output", "-o", type=Path, required=True)
    args = parser.parse_args()
    rom = build(args.v18.read_bytes())
    with args.output.open("xb") as output:
        output.write(rom)
    print(f"SHA-256 {hashlib.sha256(rom).hexdigest()}")
    print(f"CRC1/CRC2 {rom[0x10:0x14].hex().upper()} / {rom[0x14:0x18].hex().upper()}")


if __name__ == "__main__":
    main()
