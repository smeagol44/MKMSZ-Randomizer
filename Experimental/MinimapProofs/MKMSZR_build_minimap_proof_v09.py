"""Minimap proof v09 (owner on v08, 2026-11-30): each elevator's whole path as one shaft.
Disposable; every main stage as in v07/v08.

Owner (photoshopped v08 screenshot): draw the elevator's whole path as one shaft-coloured column,
across the rooms and the floor it passes through. Rule: the columns whose pixel centres lie on the
platform (about 2 pixels), from the platform's floor row down to the row above the floor below,
are shaft whatever was drawn there.

---- v08 notes ----
Minimap proof v08 (owner on v07, 2026-11-30): Fortress elevators, boss doors and crystals.
Disposable; every main stage as in v07.

Owner screenshots (Fortress, v07): the three boss doors and an elevator. Matching the screenshots'
maps against the render puts Sub-Zero at (1683, -1401) by Kia's door, (6949, -2717) by Jataaka's,
(16019, -4034) by Sareena's and (5340, -84) on an elevator.

* Elevators. Each is a floor piece about 300 wide whose platform is a block at most 24 tall
  directly under it (Fortress has twelve, one per elevator stop, each over walls reaching the
  floor 1344 below). Nothing marked that column, so the shaft rules left it empty, and the gap
  between the walls (about 230 units, 1.6 pixels) does not survive sampling anyway. Rule: on the
  finished map, the platform's column from just under it down to the next floor below is shaft
  wherever it is not room (the platform's floor line and the rooms stay).
* Boss rooms. They are in the Fortress geometry: behind the three table D volumes that start in
  state 0 (doors; ops 0x80/0x80/0x40): Kia left of x 1115 on level -1344, Jataaka left of x 6459
  on level -2688, Sareena right of x 16460 on level -4032. The stock crystal records hold x 0 (a
  placeholder: the crystals are probably dropped by the boss), so v07 drew Jataaka's and Sareena's
  outside the map. Their marks now sit in the middle of their rooms (inference from the
  screenshots, not traced).
* Doors. The three boss doors are drawn as orange 1-pixel lines, the height of the room.

Usage::

    python3 MKMSZR_build_minimap_proof_v09.py CLEAN.z64 -o MKMSZR_minimap_all-stages_proof_v09.z64
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("minimap_v07", HERE / "MKMSZR_build_minimap_proof_v07.py")
assert _spec and _spec.loader
v07 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v07)
v06 = v07.v06

FORTRESS = 9
DOOR = 10  # palette index
DOOR_COLOUR = (255, 140, 40)
PLATFORM_MAX_HEIGHT = 24
PLATFORM_FIT = 30  # the platform block's ends within this of the floor piece's
BOSS_DOORS = (  # (door x, floor y, room side: -1 left of the door, +1 right)
    (1115, -1344, -1),  # Kia (table D 18)
    (6459, -2688, -1),  # Jataaka (table D 19)
    (16460, -4032, 1),  # Sareena (table D 20)
)
CRYSTALS = {  # progression token -> x in the middle of its boss room (y stays the record's)
    "crystal-kia": (-1670 + 1115) // 2,
    "crystal-jataaka": (4720 + 6459) // 2,
    "crystal-sareena": (16460 + 18386) // 2,
}

_stock_pickups = v07.stage_pickups


def stage_pickups(rom: bytes, stage: int) -> list[tuple[int, int, int]]:
    items = _stock_pickups(rom, stage)
    if stage != FORTRESS:
        return items
    spec = next(v for v in vars(v07.pickup_data).values() if isinstance(v, v07.pickup_data.StagePickupSpec) and v.stage_id == stage)
    out = []
    for (x, y, c), rec in zip(items, spec.records, strict=True):
        out.append((CRYSTALS.get(rec.progression_token, x), y, c))
    return out


def elevators(segs, blocks) -> list[tuple[int, int, int, int]]:
    """(x0, x1, platform y, next floor below) for each elevator platform."""

    out = []
    for x0, y0, x1, y1 in blocks:
        if y1 - y0 > PLATFORM_MAX_HEIGHT:
            continue
        if not any(abs(s[0] - x0) <= PLATFORM_FIT and abs(s[2] - x1) <= PLATFORM_FIT and abs(s[1] - y1) <= 4 for s in segs):
            continue
        mid = (x0 + x1) / 2
        below = [s[1] for s in segs if s[0] <= mid <= s[2] and s[1] > y1 + 30]
        if below:
            out.append((x0, x1, y1, min(below)))
    return out


v07.stage_pickups = stage_pickups
_stock_rooms_map = v07.rooms_map


def rooms_map(rom: bytes, fid: int, items):
    image, ox, oy, w, h = _stock_rooms_map(rom, fid, items)
    if fid != 0x48:
        return image, ox, oy, w, h
    img = bytearray(image)
    tx = lambda wx: (wx - ox) * v06.MUL / (1 << v06.SHIFT)
    ty = lambda wy: (wy - oy) * v06.MUL / (1 << v06.SHIFT)
    segs, blocks = v06.geometry(rom)
    for x0, x1, top, bottom in elevators(segs, blocks):  # too narrow to survive sampling: paint it
        first, last = math.ceil(tx(x0) - 0.5), math.floor(tx(x1) - 0.5)
        for row in range(round(ty(top)), round(ty(bottom))):  # v09: the whole path, over anything
            for col in range(first, max(first, last) + 1):
                img[row * w + col] = v07.SHAFT
    for x, floor, _side in BOSS_DOORS:
        col = int(tx(x))
        for row in range(round(ty(floor - v06.CAP)), round(ty(floor))):
            if img[row * w + col] in (v07.ROOM, v07.SHAFT):
                img[row * w + col] = DOOR
    return bytes(img), ox, oy, w, h


v07.rooms_map = rooms_map
v06.COLOURS[DOOR] = DOOR_COLOUR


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
    print("TEST", "Fortress: each elevator's whole path is one green column")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
