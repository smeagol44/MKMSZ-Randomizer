"""Test the native Pause resume stack correction on the exact Wind v17 composition."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from struct import pack_into, unpack_from

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from mkmszr.checksum import calculate_crc_6102

V17_SHA256 = "b292443c3ca1fe8a5585c4603e677ae645f1968807ecd29dcf413c7aa334e25e"
STACK_SETUP_ROM = 0x0003D1D4
STOCK_SETUP = (0x0C019904, 0xAFB00018, 0x24422000, 0xAFA20010)
TEST_STACK_TOP = 0x24421000  # addiu v0, v0, 0x1000


def build(rom: bytes) -> bytes:
    """Fit the temporary stack for the captured Wind route inside the native arena."""
    if hashlib.sha256(rom).hexdigest() != V17_SHA256:
        raise ValueError("This proof requires the exact Cyber Smoke composition v17 ROM")
    if unpack_from(">4I", rom, STACK_SETUP_ROM) != STOCK_SETUP:
        raise ValueError("Unexpected temporary stack setup")
    patched = bytearray(rom)
    pack_into(">I", patched, STACK_SETUP_ROM + 8, TEST_STACK_TOP)
    pack_into(">II", patched, 0x10, *calculate_crc_6102(patched))
    return bytes(patched)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v17", type=Path)
    parser.add_argument("--output", "-o", type=Path, required=True)
    args = parser.parse_args()
    rom = build(args.v17.read_bytes())
    with args.output.open("xb") as output:
        output.write(rom)
    print(f"SHA-256 {hashlib.sha256(rom).hexdigest()}")
    print(f"CRC1/CRC2 {rom[0x10:0x14].hex().upper()} / {rom[0x14:0x18].hex().upper()}")


if __name__ == "__main__":
    main()
