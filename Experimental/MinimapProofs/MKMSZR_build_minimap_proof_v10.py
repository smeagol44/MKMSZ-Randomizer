"""Minimap proof v10 (owner on v09, 2026-11-30): Earth's hidden room drawn under its hole.
Disposable; every main stage as in v09.

Owner (two Earth screenshots): the map showed an area left of the stage start that cannot be
reached from there; it is the room you fall into through a hole near (-1205, 0) on the ground
floor (matched from the second screenshot's map: the rope shaft at x 769 sits 14 pixels right of
Sub-Zero). The geometry has no hole there and stores that room at x -9618..-6178, y 0, the same
height as the start, so the hole is at another depth and the fall moves Sub-Zero to that room.

Region relocation (v07's ``REGIONS``/``RELOCATE``): everything of Earth's geometry, ropes and
pickups inside x -9700..-6100, y -700..200 is drawn moved by (+6200, +1500): under the hole, its
floor 1500 below the ground floor, clear of the solid column at x 348..604. Each pass the payload
moves Sub-Zero's, the enemies' and the ropes' positions the same way when they are inside the
region (``xform``), so the window follows him into the moved room. Record headers grow by the
region (+0x14: x0, y0, x1, y1, dx, dy; an empty region for the other stages).

Usage::

    python3 MKMSZR_build_minimap_proof_v10.py CLEAN.z64 -o MKMSZR_minimap_all-stages_proof_v10.z64
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("minimap_v09", HERE / "MKMSZR_build_minimap_proof_v09.py")
assert _spec and _spec.loader
v09 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v09)
v07 = v09.v07

EARTH_GEOMETRY = 0x35
EARTH_HIDDEN_ROOM = (-9700, -700, -6100, 200, 6200, 1500)  # x0, y0, x1, y1, dx, dy

v07.REGIONS = True
v07.RELOCATE[EARTH_GEOMETRY] = EARTH_HIDDEN_ROOM


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clean", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    rom, info = v07.build(args.clean.read_bytes())
    args.output.write_bytes(rom)
    print("OUT", args.output)
    print("SHA256", hashlib.sha256(rom).hexdigest())
    print("PAYLOAD", hex(info["payload_len"]))
    print("TEST", "Earth: the room under the hole is drawn below the ground floor; the map follows you in")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
