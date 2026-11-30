"""Minimap proof v06 (owner on v05, 2026-11-30): rope columns are open. Disposable; Water only.

Owner screenshots: climbing the ropes at x -1883 and x -5189, the map showed Sub-Zero inside a
wall. Both ropes hang through a gap about 3 pixels wide between two corridor floors (y 10442,
x -2110..-1667; y 7114, x -5396..-4964). Above the gap there is no floor within 900 and no wall on
both sides, so the point was neither room nor shaft, and the pocket rules filled it as wall.
Rule: every non-solid point within 150 units of an active rope, between its top and its
bottom, is shaft (unless it is room).

---- v05 notes ----
Minimap proof v05 (owner on v04, 2026-11-30): two map rules, and the Water keys for testing.
Disposable; Water only.

* Shafts only where Sub-Zero can get in. The geometry has no ceilings, so v03/v04 filled the
  whole space between two side walls up to the next floor (owner screenshot: a low corridor
  drawn as a tall shaft). A shaft point now also needs no floor directly above it in its column
  (open above, so you can drop in), or a rope within 150 units.
* A low block standing on a floor (at most 900 tall, its bottom within 16 of a floor under its
  whole width) no longer hides the space above it from that floor; it fills only its own height.
* Testing aid (owner): in Water each pass puts the three Water keys (items ``0x14``, ``0x15``,
  ``0x16``) in live inventory slots 7, 8 and 9 (``0x800A600C`` + 4 * slot) until the key's
  acquired/used bit (1, 2, 4) is set in ``0x802C0D54``. All powers come from the harness's
  XP 9999 with raised caps, as in v01-v04.

---- v04 notes ----
Minimap proof v04 (owner on v03, 2026-11-30): the gold border back; after a death the upper
half of the map was corrupted. Disposable; Water only.

Cause: stage entry, including the restart after a death, frees every dynamic texture slot
(bulk free ``0x8001C8D0``) or resets the slot table and the texture storage top to
``0x80400000`` (``0x8001C98C`` -> ``0x8001CA38``). The payload is not reloaded then, so it kept
its old slot ids and wrote into storage now handed to other images; the first tile sits at the
top of the storage, so it is reused first. Fix: two 4-word stubs (``0x8009A210``, ``0x8009A220``)
in the zero padding after v02's trampoline clear a validity word (``0x8009A230``) and continue
to the routine they displace: the bulk free's call ``jal 0x8001C424`` at ``0x8001C904`` and the
reset's ``jal 0x8001CA38`` at ``0x8001C994``. Each pass, a cleared word makes the payload
allocate its two tiles again (and sets the word).

---- v03 notes ----
Minimap proof v03 (owner, 2026-11-30): Water, the guide-map style. Disposable.

The owner chose the style from rendered mock-ups (scratchpad ``minimap_water_*``):
each area Sub-Zero can move in is one shape with a 1-pixel light-blue outline, rooms dark
navy, shafts dark green, every area ends at its floor, 2-pixel walls drawn as 1 pixel,
small closed pockets and 1-pixel slits filled as wall, ropes as light-brown 1-pixel lines.
2x zoom (7/1024 pixel per world unit) in a 48x48 window that scrolls with Sub-Zero; no frame.

How it is built:

* the builder rasterises Water's collision data (file 0x74) once into a 92x92 map, one byte
  per pixel (colour index), stored in the payload. The rules are the mock-ups' (hi-res 4x
  sampling, vertical then square closing, majority downsample, floor cuts, thinning, pockets);
* each bar-process pass the payload copies the 48x48 window around Sub-Zero into two
  stacked 48x24 CI8 texture slots (v02's slot set-up and draw path, unchanged);
* ropes are drawn live from the stage's own rope table (table C, ``*0x80111FF0``,
  count ``0x80291C04``; 0xB8-byte records: top x +0, top y +4, point count +0xC, points
  from +0x38 as (dx, dy, dz, w) halfwords; the length is the last point's dy). A rope is
  drawn only while its live state ``0x80111530 + i*0xB8 + 0x12`` is non-zero: the rope
  process ``0x80036964`` waits on that halfword, and Water's eighth rope starts at 0;
  rope pixels only replace room/shaft pixels, so walls stay whole;
* Water's stock pickups (yellow; keys green; static stock positions, collected or not),
  enemies (red, live: process list classes 2..4) and Sub-Zero (white, the window's anchor).

Hook, trampoline and transport are v02's (fighter proofs' v6 harness: debug stage select,
max EXP, payload file 0x1B at ``0xA01AF420``). The map draws only in native stage 2 (Water).

Usage::

    python3 MKMSZR_build_minimap_proof_v06.py CLEAN.z64 -o MKMSZR_minimap_water_proof_v06.z64
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import importlib.util
import itertools
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mkmszr.checksum import calculate_crc_6102
from mkmszr.data.addresses import FILE_TABLE_ENTRY_SIZE, FILE_TABLE_ROM
from mkmszr.fighter_import.mips import Assembler
from mkmszr.patches import palette as pal
from mkmszr.resource_materialization import decompress_resource_package

LIVE_INVENTORY = 0x800A600C  # ten item words
KEY_BITS = 0x802C0D54
WATER_KEYS_GRANT = ((0x14, 1, 7), (0x15, 2, 8), (0x16, 4, 9))  # (item, acquired bit, live slot)
ROPE_REACH = 150  # a shaft point within this many units of a rope is reachable
STUMP_HEIGHT = 900

VALID_WORD = 0x8009A230  # 1 = the payload's slots are still its own
STUBS = (  # (ROM, VA, call site ROM, stock jal target)
    (0x0009AE10, 0x8009A210, 0x0001D504, 0x8001C424),  # bulk free 0x8001C8D0's loop call at 0x8001C904
    (0x0009AE20, 0x8009A220, 0x0001D594, 0x8001CA38),  # slot reset 0x8001C98C's call at 0x8001C994
)

_spec = importlib.util.spec_from_file_location("minimap_v02", HERE / "MKMSZR_build_minimap_proof_v02.py")
assert _spec and _spec.loader
v02 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v02)
v01 = v02.v01

WATER = 2
GEOMETRY_FILE = 0x74
ROPE_TABLE_PTR = 0x80111FF0
ROPE_COUNT = 0x80291C04
ROPE_STATE = 0x80111530  # + i * 0xB8; +0x12 = active halfword
ROPE_STRIDE = 0xB8
WATER_PICKUPS_ROM = tuple(0x000BAB14 + 0x30 * i for i in range(9))  # data/pickups.py WATER
WATER_KEYS = 3  # the last three records

MUL, SHIFT = 7, 10  # map pixel = (world - origin) * 7 >> 10  (2x the whole-stage mock-up scale)
MAP_W = MAP_H = 92
MARGIN = 2  # pixels around the stage
K = 4  # hi-res samples per map pixel
CAP, REACH = 900, 900  # room height above a floor; wall search distance for shafts

TILE_W, TILE_H, TILES = 48, 24, 2
WIN = 48
CX, CY = 24, 28  # Sub-Zero's feet in the window
SCREEN_X, SCREEN_Y = 320 - WIN - 12, 10

CLEAR, ROOM, SHAFT, LINE, ROPE, ITEM, KEY, PLAYER, ENEMY, BORDER = range(10)
COLOURS = {
    ROOM: (30, 26, 80),
    SHAFT: (20, 70, 50),
    LINE: (150, 195, 240),
    ROPE: (200, 150, 90),
    ITEM: (255, 215, 60),
    KEY: (120, 255, 140),
    PLAYER: (255, 255, 255),
    ENEMY: (235, 70, 60),
    BORDER: (196, 150, 60),  # v02's gold
}


# ---------------------------------------------------------------- stage data
def tables(rom: bytes) -> tuple[bytes, dict[str, tuple[int, int, int]]]:
    s, t, _flag = struct.unpack_from(">III", rom, FILE_TABLE_ROM + GEOMETRY_FILE * FILE_TABLE_ENTRY_SIZE)
    g = decompress_resource_package(rom[s:t])
    assert g[:4] == b"\x00\x11\x22\x33"
    p, out = 4, {}
    for name, stride in (("A", 0x3C), ("F", 0xB8), ("C", 0xB8), ("D", 0x3C), ("E", 0x18)):
        n = struct.unpack_from(">I", g, p)[0]
        out[name] = (p + 4, n, stride)
        p += 4 + n * stride
    return g, out


def geometry(rom: bytes) -> tuple[list, list]:
    """Floor pieces (ax, ay, bx, by; ax <= bx) and solid blocks (x0, y0, x1, y1)."""

    g, t = tables(rom)
    o, n, st = t["F"]
    segs = []
    for i in range(n):
        b = o + i * st
        x, y, _z, cnt = struct.unpack_from(">iiii", g, b)
        pts = [(x + struct.unpack_from(">h", g, b + 16 + 8 * j)[0], y + struct.unpack_from(">h", g, b + 18 + 8 * j)[0]) for j in range(cnt)]
        for (ax, ay), (bx, by) in itertools.pairwise(pts):
            if ax > bx:
                (ax, ay), (bx, by) = (bx, by), (ax, ay)
            segs.append((ax, ay, bx, by))
    o, n, st = t["A"]
    blocks = []
    for i in range(n):
        x, y, _z, w, h = struct.unpack_from(">iiiii", g, o + i * st)
        blocks.append((x - w // 2, y - h, x + w // 2, y))
    return segs, blocks


def ropes(rom: bytes) -> list[tuple[int, int, int, bool]]:
    """(x, top y, length, active at load) per table C record (what the payload reads live)."""

    g, t = tables(rom)
    o, n, st = t["C"]
    out = []
    for i in range(n):
        b = o + i * st
        x, y, _z, cnt = struct.unpack_from(">iiii", g, b)
        active = struct.unpack_from(">h", g, b + 0x12)[0] != 0
        length = struct.unpack_from(">h", g, b + 0x38 + 8 * (cnt - 1) + 2)[0]
        out.append((x, y, length, active))
    return out


def pickups(rom: bytes) -> list[tuple[int, int, int]]:
    out = []
    for i, base in enumerate(WATER_PICKUPS_ROM):
        x, y = struct.unpack_from(">ii", rom, base)
        out.append((x >> 8, y >> 8, KEY if i >= len(WATER_PICKUPS_ROM) - WATER_KEYS else ITEM))
    return out


def origin(segs) -> tuple[int, int]:
    xs = [s[0] for s in segs] + [s[2] for s in segs]
    ys = [s[1] for s in segs]
    pad = MARGIN * (1 << SHIFT) // MUL
    ox, oy = min(xs) - pad, min(ys) - CAP - pad
    assert (max(xs) - ox) * MUL >> SHIFT < MAP_W - 1 and (max(ys) - oy) * MUL >> SHIFT < MAP_H - 1
    return ox, oy


# ---------------------------------------------------------------- raster (bitset rows)
class Mask:
    """A width x height boolean image; each row is an int bitset (bit x = column x)."""

    def __init__(self, w: int, h: int, rows: list[int] | None = None) -> None:
        self.w, self.h, self.full = w, h, (1 << w) - 1
        self.rows = rows if rows is not None else [0] * h

    def get(self, x: int, y: int) -> bool:
        return 0 <= x < self.w and 0 <= y < self.h and bool(self.rows[y] >> x & 1)

    def set(self, x: int, y: int, v: bool = True) -> None:
        if v:
            self.rows[y] |= 1 << x
        else:
            self.rows[y] &= ~(1 << x)

    def new(self, rows: list[int]) -> Mask:
        return Mask(self.w, self.h, rows)

    def __and__(self, o: Mask) -> Mask:
        return self.new([a & b for a, b in zip(self.rows, o.rows, strict=True)])

    def __or__(self, o: Mask) -> Mask:
        return self.new([a | b for a, b in zip(self.rows, o.rows, strict=True)])

    def __invert__(self) -> Mask:
        return self.new([~a & self.full for a in self.rows])

    def shift(self, dx: int, dy: int) -> Mask:
        """out[y][x] = self[y - dy][x - dx]; outside is False."""

        rows = []
        for y in range(self.h):
            sy = y - dy
            r = self.rows[sy] if 0 <= sy < self.h else 0
            rows.append((r << dx if dx >= 0 else r >> -dx) & self.full)
        return self.new(rows)

    def dilate(self, rx: int, ry: int) -> Mask:
        smear = []
        for r in self.rows:
            o = r
            for d in range(1, rx + 1):
                o |= r << d | r >> d
            smear.append(o & self.full)
        rows = []
        for y in range(self.h):
            o = 0
            for sy in range(max(0, y - ry), min(self.h, y + ry + 1)):
                o |= smear[sy]
            rows.append(o)
        return self.new(rows)

    def close(self, rx: int, ry: int, solid: Mask) -> Mask:
        return ~(~self.dilate(rx, ry)).dilate(rx, ry) & ~solid

    def count(self) -> int:
        return sum(r.bit_count() for r in self.rows)

    def components(self) -> list[list[tuple[int, int]]]:
        seen, out = set(), []
        for y in range(self.h):
            for x in range(self.w):
                if self.get(x, y) and (x, y) not in seen:
                    stack, comp = [(x, y)], []
                    seen.add((x, y))
                    while stack:
                        cx, cy = stack.pop()
                        comp.append((cx, cy))
                        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                            if self.get(nx, ny) and (nx, ny) not in seen:
                                seen.add((nx, ny))
                                stack.append((nx, ny))
                    out.append(comp)
        return out

    def without_specks(self, minsize: int) -> Mask:
        m = self.new(list(self.rows))
        for comp in self.components():
            if len(comp) < minsize:
                for x, y in comp:
                    m.set(x, y, False)
        return m


def sample(segs, blocks, ox: int, oy: int, rope_list=()) -> tuple[Mask, Mask, Mask]:
    """Hi-res solid / room / shaft masks (the mock-ups' rules, plus v05's two)."""

    stumps = {
        b
        for b in blocks
        if b[3] - b[1] <= STUMP_HEIGHT and any(s[0] <= b[0] + 1 and s[2] >= b[2] - 1 and abs(s[1] - b[3]) <= 16 for s in segs)
    }
    hanging = [(x, y, y + length) for x, y, length, _active in rope_list]
    hanging_active = [(x, y, y + length) for x, y, length, active in rope_list if active]

    n = MAP_W * K
    step = (1 << SHIFT) / (MUL * K)
    wxs = [ox + (i + 0.5) * step for i in range(n)]
    wys = [oy + (j + 0.5) * step for j in range(MAP_H * K)]
    col_floor, col_block = [], []
    for wx in wxs:
        fl = []
        for ax, ay, bx, by in segs:
            if ax <= wx <= bx:
                fl.append(ay if bx == ax else ay + (by - ay) * (wx - ax) / max(bx - ax, 1e-9))
        col_floor.append(sorted(fl))
        col_block.append([(b[1], b[3], b in stumps) for b in blocks if b[0] <= wx <= b[2]])
    solid, room, shaft = (Mask(n, MAP_H * K) for _ in range(3))
    for j, wy in enumerate(wys):
        row_block = [(x0, x1) for x0, y0, x1, y1 in blocks if y0 <= wy <= y1]
        for i, wx in enumerate(wxs):
            if any(y0 <= wy <= y1 for y0, y1, _s in col_block[i]):
                solid.set(i, j)
                continue
            fl = col_floor[i]
            k = bisect.bisect_left(fl, wy - 1)
            if k == len(fl):
                continue
            best = fl[k]
            if any(not (y1 < wy or y0 > best) for y0, y1, stump in col_block[i] if not stump):
                continue
            if best - wy <= CAP:
                room.set(i, j)
            elif any(wx - REACH <= x1 <= wx for _x0, x1 in row_block) and any(wx <= x0 <= wx + REACH for x0, _x1 in row_block):
                reachable = k == 0 or any(abs(wx - rx) <= ROPE_REACH and ry <= wy <= rb for rx, ry, rb in hanging)
                if reachable:  # open above (no floor over it), or on a rope
                    shaft.set(i, j)
    for rx, ry, rb in hanging_active:  # v06: a rope's own column is always open
        for i, wx in enumerate(wxs):
            if abs(wx - rx) > ROPE_REACH:
                continue
            for j, wy in enumerate(wys):
                if ry <= wy <= rb and not solid.get(i, j) and not room.get(i, j):
                    shaft.set(i, j)
    return solid, room, shaft


def down(m: Mask, thr: int) -> tuple[Mask, list[list[int]]]:
    out, counts = Mask(MAP_W, MAP_H), []
    for y in range(MAP_H):
        row = []
        for x in range(MAP_W):
            c = sum((m.rows[y * K + k] >> (x * K) & (1 << K) - 1).bit_count() for k in range(K))
            row.append(c)
            if c >= thr:
                out.set(x, y)
        counts.append(row)
    return out, counts


def neighbours(m: Mask) -> list[list[int]]:
    return [[m.get(x + 1, y) + m.get(x - 1, y) + m.get(x, y + 1) + m.get(x, y - 1) for x in range(m.w)] for y in range(m.h)]


def raster(rom: bytes) -> tuple[bytes, int, int]:
    """The 92x92 colour-index map, and the world origin of map pixel (0, 0)."""

    segs, blocks = geometry(rom)
    ox, oy = origin(segs)
    solid, room, shaft = sample(segs, blocks, ox, oy, ropes(rom))
    fixed = (room | shaft).close(0, 5, solid).close(2, 2, solid)
    roomc = room.close(2, 2, solid) & fixed
    shaftf = fixed & ~roomc
    walk, all_counts = down(fixed, 8)
    walk = walk & ~down(solid, 6)[0]
    _, shaft_counts = down(shaftf, 1)
    tone = Mask(MAP_W, MAP_H)
    for y in range(MAP_H):
        for x in range(MAP_W):
            if walk.get(x, y) and shaft_counts[y][x] * 2 > all_counts[y][x]:
                tone.set(x, y)
    # tidy: drop specks, fill pin-holes, drop isolated pixels
    walk = walk.without_specks(3)
    walk = ~(~walk).without_specks(3)
    nb = neighbours(walk)
    for y in range(MAP_H):
        for x in range(MAP_W):
            if walk.get(x, y) and nb[y][x] == 0:
                walk.set(x, y, False)
    # every floor ends its area, except a floating platform (open at both ends, space below)
    tx = lambda wx: (wx - ox) * MUL / (1 << SHIFT)
    ty = lambda wy: (wy - oy) * MUL / (1 << SHIFT)
    cut, plat = walk.new(list(walk.rows)), Mask(MAP_W, MAP_H)
    for ax, ay, bx, _by in segs:
        r = round(ty(ay))
        xa, xb = math.ceil(tx(ax) - 0.5), math.floor(tx(bx) - 0.5)
        if xb < xa:
            xa = xb = int(tx((ax + bx) / 2))
        if not 0 <= r < MAP_H or xb < 0 or xa >= MAP_W:
            continue
        xa, xb = max(xa, 0), min(xb, MAP_W - 1)
        open_l = r > 0 and walk.get(xa - 1, r) and walk.get(xa - 1, r - 1)
        open_r = r > 0 and walk.get(xb + 1, r) and walk.get(xb + 1, r - 1)
        below = any(walk.get(x, r + 1) for x in range(xa, xb + 1))
        for x in range(xa, xb + 1):
            if open_l and open_r and below:
                plat.set(x, r)
            else:
                cut.set(x, r, False)
    walk = cut
    tone = tone & walk
    # 2-pixel walls become 1 pixel: the area below / to the right grows into the gap
    for _ in range(2):
        v = ~walk & walk.shift(0, -1) & ~walk.shift(0, 1) & walk.shift(0, 2)
        tone = tone | (v & tone.shift(0, -1))
        walk = walk | v
        h = ~walk & walk.shift(-1, 0) & ~walk.shift(1, 0) & walk.shift(2, 0)
        tone = tone | (h & tone.shift(-1, 0))
        walk = walk | h
    line = walk.dilate(1, 1) & ~walk
    # pockets nothing reaches, 1-pixel slits and specks between walls become wall
    marks = {(int(tx(x)), int(ty(y)) - 1) for x, y, _c in pickups(rom)}
    fill = Mask(MAP_W, MAP_H)
    edge = lambda comp: any(x in (0, MAP_W - 1) or y in (0, MAP_H - 1) for x, y in comp)
    for comp in walk.components():
        if len(comp) <= 6 and not edge(comp) and not marks.intersection(comp):
            for x, y in comp:
                fill.set(x, y)
    bg = ~walk & ~line
    for _ in range(2):
        wall = line | fill
        slit = bg & ((wall.shift(1, 0) & wall.shift(-1, 0)) | (wall.shift(0, 1) & wall.shift(0, -1)))
        fill = fill | slit
        bg = bg & ~slit
    for comp in bg.components():
        if len(comp) <= 4 and not edge(comp):
            for x, y in comp:
                fill.set(x, y)
    img = bytearray(MAP_W * MAP_H)
    for y in range(MAP_H):
        for x in range(MAP_W):
            c = CLEAR
            if walk.get(x, y):
                c = SHAFT if tone.get(x, y) else ROOM
            if line.get(x, y) or plat.get(x, y) or fill.get(x, y):
                c = LINE
            img[y * MAP_W + x] = c
    return bytes(img), ox, oy


# ---------------------------------------------------------------- payload
def palette_descriptor() -> bytes:
    words = [0] * 16
    for index, (r, g, b) in COLOURS.items():
        words[index] = pal.encode_bgr555(r * 31 // 255, g * 31 // 255, b * 31 // 255, 0x8000)
    return struct.pack(">I", 16) + b"".join(w.to_bytes(2, "big") for w in words)


def emit(image: bytes, ox: int, oy: int, items: list[tuple[int, int, int]]) -> tuple[bytes, dict[str, int]]:
    a = Assembler(v02.PAYLOAD_K1, cached_calls=True)
    saved = ("s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7")
    a.label("entry")
    a.addiu("sp", "sp", -0x48)
    a.sw("ra", 0x44, "sp")
    for i, r in enumerate(saved):
        a.sw(r, 0x24 + 4 * i, "sp")
    a.jal(v02.QUAD_SETUP)  # the displaced stock call; a0 as the caller set it
    a.li("t0", v02.CURRENT_STAGE)
    a.lw("t0", 0, "t0")
    a.li("t1", WATER)
    a.bne("t0", "t1", "out")
    # ---- testing aid: the three Water keys until each is acquired/used ----
    a.li("t2", KEY_BITS)
    a.lw("t3", 0, "t2")
    for item, bit, slot in WATER_KEYS_GRANT:
        a.andi("t4", "t3", bit)
        a.bnez("t4", f"key_done_{item:x}")
        a.li("t5", LIVE_INVENTORY + 4 * slot)
        a.li("t6", item)
        a.sw("t6", 0, "t5")
        a.label(f"key_done_{item:x}")
    a.la("s7", "state")
    a.li("t1", VALID_WORD)
    a.lw("t0", 0, "t1")
    a.bnez("t0", "slots_valid")
    a.li("t0", 1)
    a.sw("t0", 0, "t1")
    a.sw("zero", 0, "s7")  # the game freed or reset the slots: allocate again
    a.label("slots_valid")
    a.lw("t0", 0, "s7")
    a.bnez("t0", "allocated")
    # ---- allocate the two tiles (once per payload load = per stage load) ----
    a.move("s0", "zero")
    a.label("alloc")
    a.li("a0", TILE_W)
    a.li("a1", TILE_H)
    a.jal(v02.ALLOC)
    a.bltz("v0", "alloc_failed")
    a.sll("t0", "s0", 2)
    a.addu("t0", "s7", "t0")
    a.sw("v0", 8, "t0")  # ids at state+8
    a.sll("t1", "v0", 4)
    a.li("t2", v02.SLOT_RECORDS)
    a.addu("t1", "t1", "t2")
    a.li("t3", TILE_W)
    a.sh("t3", 8, "t1")  # the source row width
    a.sll("t1", "v0", 2)
    a.li("t2", v02.SLOT_BACKING)
    a.addu("t1", "t1", "t2")
    a.lw("t1", 0, "t1")
    a.lui("t2", 0x2000)
    a.or_("t1", "t1", "t2")  # uncached alias
    a.sw("t1", 0x18, "t0")  # backings at state+0x18
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", TILES)
    a.bnez("t0", "alloc")
    a.li("t0", 1)
    a.sw("t0", 0, "s7")
    a.beq("zero", "zero", "allocated")
    a.label("alloc_failed")
    a.li("t0", 2)
    a.sw("t0", 0, "s7")
    a.label("allocated")
    a.lw("t0", 0, "s7")
    a.li("t1", 1)
    a.bne("t0", "t1", "out")
    # ---- window origin: s5 = left, s6 = top (map pixels) ----
    a.li("t0", v02.PLAYER_ACTOR)
    a.lw("t0", 0, "t0")
    a.beqz("t0", "out")
    a.lw("a0", 0x2C, "t0")
    a.lw("s1", 0x30, "t0")
    a.move("s5", "zero")
    a.move("s6", "zero")
    a.sra("a0", "a0", 8)
    a.jal_label("to_px")  # with s5 = 0: the map column
    a.addiu("s5", "v0", -CX)
    a.sra("a0", "s1", 8)
    a.jal_label("to_py")
    a.addiu("s6", "v0", -CY)
    # ---- copy the window: row s0, column s1; four pixels per word ----
    a.move("s0", "zero")
    a.label("row")
    a.slti("t0", "s0", TILE_H)
    a.li("t1", 1)
    a.subu("t0", "t1", "t0")  # tile
    a.sll("t1", "t0", 2)
    a.addu("t1", "s7", "t1")
    a.lw("s2", 0x18, "t1")  # backing
    a.li("t1", TILE_H)
    a.mult("t0", "t1")
    a.mflo("t1")
    a.subu("t1", "s0", "t1")  # local row
    a.li("t2", TILE_W)
    a.mult("t1", "t2")
    a.mflo("t1")
    a.addu("s2", "s2", "t1")  # destination row
    a.addu("t3", "s6", "s0")  # map row
    a.li("t4", MAP_H)
    a.sltu("s4", "t3", "t4")  # 1 = the map row exists
    a.li("t4", MAP_W)
    a.mult("t3", "t4")
    a.mflo("t3")
    a.la("s3", "map")
    a.addu("s3", "s3", "t3")  # map row start (used only when s4)
    a.move("s1", "zero")
    a.label("quad")
    a.move("t9", "zero")
    for k in range(4):
        a.addu("t5", "s5", "s1")  # map column
        a.addiu("s1", "s1", 1)
        a.li("t4", MAP_W)
        a.sltu("t6", "t5", "t4")
        a.and_("t6", "t6", "s4")
        a.move("t7", "zero")
        a.beqz("t6", f"blank{k}")
        a.addu("t8", "s3", "t5")
        a.lb("t7", 0, "t8")
        a.label(f"blank{k}")
        a.sll("t9", "t9", 8)
        a.or_("t9", "t9", "t7")
    a.sw("t9", 0, "s2")
    a.addiu("s2", "s2", 4)
    a.slti("t0", "s1", WIN)
    a.bnez("t0", "quad")
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", WIN)
    a.bnez("t0", "row")
    # ---- ropes (live table C, active ones only) ----
    a.move("s0", "zero")
    a.label("rope")
    a.li("t0", ROPE_COUNT)
    a.lw("t0", 0, "t0")
    a.slt("t0", "s0", "t0")
    a.beqz("t0", "ropes_done")
    a.li("t1", ROPE_STRIDE)
    a.mult("s0", "t1")
    a.mflo("t1")
    a.addiu("s0", "s0", 1)
    a.li("t2", ROPE_STATE)
    a.addu("t2", "t2", "t1")
    a.lh("t2", 0x12, "t2")
    a.beqz("t2", "rope")
    a.li("t2", ROPE_TABLE_PTR)
    a.lw("t2", 0, "t2")
    a.addu("s3", "t2", "t1")  # the record
    a.lw("a0", 0, "s3")
    a.jal_label("to_px")
    a.move("s1", "v0")  # column
    a.lw("t0", 0xC, "s3")
    a.addiu("t0", "t0", -1)
    a.sll("t0", "t0", 3)
    a.addu("t0", "s3", "t0")
    a.lh("s4", 0x3A, "t0")  # length (last point's dy)
    a.lw("a0", 4, "s3")
    a.addu("s4", "s4", "a0")  # bottom y
    a.jal_label("to_py")
    a.move("s2", "v0")  # first row
    a.move("a0", "s4")
    a.jal_label("to_py")
    a.move("s4", "v0")  # end row (exclusive)
    a.label("rope_px")
    a.slt("t0", "s2", "s4")
    a.beqz("t0", "rope")
    a.move("a0", "s1")
    a.move("a1", "s2")
    a.jal_label("addr")
    a.addiu("s2", "s2", 1)
    a.beqz("v0", "rope_px")
    a.lb("t0", 0, "v0")
    a.addiu("t0", "t0", -ROOM)
    a.bltz("t0", "rope_px")
    a.slti("t0", "t0", SHAFT - ROOM + 1)
    a.beqz("t0", "rope_px")
    a.li("t0", ROPE)
    a.sb("t0", 0, "v0")
    a.beq("zero", "zero", "rope_px")
    a.label("ropes_done")
    # ---- pickups (static stock positions) ----
    a.la("s0", "items")
    a.label("item")
    a.lh("a0", 0, "s0")
    a.lh("s4", 4, "s0")  # colour; 0 ends the list
    a.beqz("s4", "items_done")
    a.jal_label("to_px")
    a.move("s2", "v0")
    a.lh("a0", 2, "s0")
    a.jal_label("to_py")
    a.addiu("s3", "v0", -2)
    a.jal_label("dot2")
    a.addiu("s0", "s0", 6)
    a.beq("zero", "zero", "item")
    a.label("items_done")
    # ---- enemies: processes of class 2..4 ----
    a.li("s0", v02.PROCESS_LIST)
    a.label("enemy")
    a.lw("s0", 0, "s0")
    a.beqz("s0", "enemies_done")
    a.lhu("t0", 0x6D8, "s0")
    a.addiu("t0", "t0", -2)
    a.bltz("t0", "enemy")
    a.slti("t0", "t0", 3)
    a.beqz("t0", "enemy")
    a.lw("t1", 0x6E0, "s0")
    a.beqz("t1", "enemy")
    a.lw("a0", 0x2C, "t1")
    a.sra("a0", "a0", 8)
    a.lw("s1", 0x30, "t1")
    a.jal_label("to_px")
    a.move("s2", "v0")
    a.sra("a0", "s1", 8)
    a.jal_label("to_py")
    a.addiu("s3", "v0", -2)
    a.li("s4", ENEMY)
    a.jal_label("dot2")
    a.beq("zero", "zero", "enemy")
    a.label("enemies_done")
    # ---- Sub-Zero: 2x3 above his feet ----
    a.li("s4", PLAYER)
    a.li("s2", CX)
    a.li("s3", CY - 3)
    a.jal_label("dot2")
    a.li("s3", CY - 2)
    a.jal_label("dot2")
    # ---- border ----
    a.li("s4", BORDER)
    a.move("s2", "zero")
    a.label("border")
    for x, y in (("s2", "zero"), ("s2", WIN - 1), ("zero", "s2"), (WIN - 1, "s2")):
        for reg, v in (("a0", x), ("a1", y)):
            if isinstance(v, int):
                a.li(reg, v)
            else:
                a.move(reg, v)
        a.jal_label("plot")
    a.addiu("s2", "s2", 1)
    a.slti("t0", "s2", WIN)
    a.bnez("t0", "border")
    # ---- show the tiles ----
    a.sw("zero", 0x10, "sp")
    a.move("s0", "zero")
    a.label("show")
    a.la("a0", "palette")
    a.sll("t0", "s0", 2)
    a.addu("t0", "s7", "t0")
    a.lw("a1", 8, "t0")
    a.li("a2", SCREEN_X)
    a.li("t2", TILE_H)
    a.mult("s0", "t2")
    a.mflo("a3")
    a.addiu("a3", "a3", SCREEN_Y)
    a.jal(v02.GLYPH_DRAW)
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", TILES)
    a.bnez("t0", "show")
    a.label("out")
    for i, r in enumerate(saved):
        a.lw(r, 0x24 + 4 * i, "sp")
    a.lw("ra", 0x44, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x48)

    # ---- helpers (leaf unless noted; s5/s6 = window origin, s7 = state) ----
    a.label("to_px")  # v0 = ((a0 - ox) * MUL >> SHIFT) - left
    a.li("t8", ox)
    a.subu("v0", "a0", "t8")
    a.li("t8", MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", SHIFT)
    a.jr_ra()
    a.subu("v0", "v0", "s5")
    a.label("to_py")
    a.li("t8", oy)
    a.subu("v0", "a0", "t8")
    a.li("t8", MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", SHIFT)
    a.jr_ra()
    a.subu("v0", "v0", "s6")
    a.label("dot2")  # 2x2 of colour s4 at (s2, s3); keeps s2/s3; uses t6/t7 (calls plot)
    a.move("t7", "ra")
    for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        a.addiu("a0", "s2", dx)
        a.addiu("a1", "s3", dy)
        a.jal_label("plot")
    a.jr("t7")
    a.nop()
    a.label("plot")  # colour s4 at window pixel (a0, a1); clipped (calls addr)
    a.move("t6", "ra")
    a.jal_label("addr")
    a.beqz("v0", "plot_out")
    a.sb("s4", 0, "v0")
    a.label("plot_out")
    a.jr("t6")
    a.nop()
    a.label("addr")  # v0 = texel address of window pixel (a0, a1), or 0 outside; uses t0..t5
    a.move("v0", "zero")
    a.li("t0", WIN)
    a.sltu("t1", "a0", "t0")  # unsigned: a negative pixel is out too
    a.beqz("t1", "addr_out")
    a.sltu("t1", "a1", "t0")
    a.beqz("t1", "addr_out")
    a.li("t2", 1)
    a.slti("t3", "a1", TILE_H)
    a.subu("t3", "t2", "t3")  # 1 = bottom tile
    a.sll("t4", "t3", 2)
    a.addu("t4", "s7", "t4")
    a.lw("t4", 0x18, "t4")
    a.li("t5", TILE_H)
    a.mult("t3", "t5")
    a.mflo("t5")
    a.subu("t5", "a1", "t5")
    a.li("t2", TILE_W)
    a.mult("t5", "t2")
    a.mflo("t5")
    a.addu("t4", "t4", "t5")
    a.addu("v0", "t4", "a0")
    a.label("addr_out")
    a.jr_ra()
    a.nop()

    # ---- data ----
    while a.pc() & 7:
        a.nop()
    a.label("palette")
    words = palette_descriptor()
    for i in range(0, len(words), 4):
        a.raw(int.from_bytes(words[i : i + 4], "big"))
    for _ in range(128):  # the palette routine reads 256 colours from +4
        a.raw(0)
    a.label("state")  # +0 allocated (0 no, 1 yes, 2 failed), +8 ids[2..], +0x18 backings[2..]
    for _ in range(10):
        a.raw(0)
    a.label("items")
    blob = b"".join(struct.pack(">hhh", x, y, c) for x, y, c in items) + struct.pack(">hhh", 0, 0, 0)
    blob = blob.ljust((len(blob) + 3) & ~3, b"\0")
    for i in range(0, len(blob), 4):
        a.raw(int.from_bytes(blob[i : i + 4], "big"))
    a.label("map")
    for i in range(0, len(image), 4):
        a.raw(int.from_bytes(image[i : i + 4].ljust(4, b"\0"), "big"))
    code = a.link()
    return code, dict(a.labels)


def jal(target: int) -> int:
    return 0x0C000000 | (target & 0x0FFFFFFF) >> 2


def stub(target: int) -> bytes:
    """Clear the validity word, then continue to the displaced routine (a0..a3 untouched)."""

    hi_, lo_ = (VALID_WORD + 0x8000) >> 16 & 0xFFFF, VALID_WORD & 0xFFFF
    words = [0x3C010000 | hi_, 0xAC200000 | lo_, 0x08000000 | (target & 0x0FFFFFFF) >> 2, 0]  # lui at; sw zero; j; nop
    return b"".join(w.to_bytes(4, "big") for w in words)


def build(clean: bytes) -> tuple[bytes, dict[str, int]]:
    assert hashlib.sha256(clean).hexdigest() == v01.CLEAN_SHA256, "not the clean MKMSZ USA Rev. 0 ROM"
    rom = bytearray(clean)
    v01.proof_base(rom)
    v02.harness(rom)
    image, ox, oy = raster(clean)
    payload, labels = emit(image, ox, oy, pickups(clean))
    assert len(payload) <= v02.PAYLOAD_LIMIT, hex(len(payload))
    assert set(rom[v02.PAYLOAD_ROM : v02.PAYLOAD_ROM + v02.PAYLOAD_LIMIT]) == {0xFF}
    rom[v02.PAYLOAD_ROM : v02.PAYLOAD_ROM + v02.PAYLOAD_LIMIT] = payload + bytes(v02.PAYLOAD_LIMIT - len(payload))
    assert set(rom[v02.TRAMP_ROM : v02.TRAMP_ROM + 16]) == {0}
    rom[v02.TRAMP_ROM : v02.TRAMP_ROM + 16] = v02.trampoline(labels["entry"])
    assert set(rom[0x9AE10:0x9AE34]) == {0}  # zero padding after the trampoline (clean ROM)
    for stub_rom, _va, site, target in STUBS:
        rom[stub_rom : stub_rom + 16] = stub(target)
    for _rom, va, site, target in STUBS:
        v01.guarded(rom, site, f"{jal(target):08x}", f"{jal(va):08x}")
    v01.guarded(rom, v02.HOOK_ROM, f"{v02.STOCK_HOOK:08x}", f"{0x0C000000 | (v02.TRAMP_VA & 0x0FFFFFFF) >> 2:08x}")
    crc1, crc2 = calculate_crc_6102(rom)
    v01.put32(rom, 0x10, crc1)
    v01.put32(rom, 0x14, crc2)
    return bytes(rom), {"payload_len": len(payload), "ox": ox, "oy": oy, **labels}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clean", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    args = parser.parse_args()
    rom, info = build(args.clean.read_bytes())
    args.output.write_bytes(rom)
    print("OUT", args.output)
    print("SHA256", hashlib.sha256(rom).hexdigest())
    print("PAYLOAD", hex(info["payload_len"]))
    print("TEST", "stage select -> Water: a 48x48 guide-style minimap top right that scrolls with Sub-Zero; "
          "on the ropes at x -1883 and -5189 Sub-Zero is in a green shaft, not a wall; Water keys held")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
