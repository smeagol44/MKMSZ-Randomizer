"""Isolate the ambient scheduler hook on the exact Cyber Smoke v16 composition."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path
from struct import pack_into, unpack_from

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from mkmszr.checksum import calculate_crc_6102

V16_SHA256 = "d4dff835cef231c4af13dec9aaebfa6534afa8a9b17607e1e984925b93d298d4"
SCHEDULER_CALL_ROM = 0x00013DA4
V16_CALL = (0x0C06CCB5, 0x00000000)
STOCK_CALL = 0x0C00A184


def build(rom: bytes) -> bytes:
    """Restore the original scheduler call with v16's full fighter allocation still present."""
    if hashlib.sha256(rom).hexdigest() != V16_SHA256:
        raise ValueError("This proof requires the exact Cyber Smoke composition v16 ROM")
    if unpack_from(">II", rom, SCHEDULER_CALL_ROM) != V16_CALL:
        raise ValueError("Unexpected v16 scheduler call or delay slot")
    patched = bytearray(rom)
    pack_into(">I", patched, SCHEDULER_CALL_ROM, STOCK_CALL)
    pack_into(">II", patched, 0x10, *calculate_crc_6102(patched))
    return bytes(patched)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v16", type=Path)
    parser.add_argument("--output", "-o", type=Path, required=True)
    args = parser.parse_args()
    rom = build(args.v16.read_bytes())
    with args.output.open("xb") as output:
        output.write(rom)
    print(f"SHA-256 {hashlib.sha256(rom).hexdigest()}")
    print(f"CRC1/CRC2 {rom[0x10:0x14].hex().upper()} / {rom[0x14:0x18].hex().upper()}")


if __name__ == "__main__":
    main()
