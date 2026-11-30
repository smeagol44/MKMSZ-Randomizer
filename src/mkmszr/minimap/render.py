"""Build-time stage maps for the minimap, rendered from the clean ROM's stage geometry.

Port of the runtime-confirmed minimap proofs v06/v07/v09/v10 (``Experimental/MinimapProofs``;
Wiki ``Data-Structures-and-Encodings``, "Minimap"). Owner-accepted styles (2026-11-30):

* **rooms** (Temple, Water, Earth, Fortress): each walkable area one shape with a 1-pixel light
  blue outline; rooms navy, shafts dark green; floors end their area except floating platforms;
  2-pixel walls drawn as 1 pixel; unreachable pockets, slits and specks filled as wall;
* **open** (Wind, Prison, Fire, Bridge): floors as 1-pixel lines, blocks at least 600 tall as
  solid wall, and a gap over 30 units between floors at about the same height keeps an empty pixel;
* Fortress: each elevator's whole path one shaft column, the three boss doors orange, the boss
  crystals in the middle of their rooms;
* Earth: the hidden room (under the ground-floor holes) drawn under its hole.

Scale: map pixel = (world - origin) * 7 >> 10 (2x zoom). Each stage's map is stored run-length
encoded per row (one byte per run: ``(length - 1) << 4 | colour``) with a row offset table.
"""

from __future__ import annotations

import bisect
import itertools
import math
import struct
from dataclasses import dataclass

from ..data import pickups as pickup_data
from ..data.addresses import FILE_TABLE_ENTRY_SIZE, FILE_TABLE_ROM
from ..patches import palette as pal
from ..resource_materialization import decompress_resource_package

# ---- palette indices -------------------------------------------------------------------
CLEAR, ROOM, SHAFT, LINE, ROPE, ITEM, KEY, PLAYER, ENEMY, BORDER, DOOR = range(11)
COLOURS = {
    ROOM: (30, 26, 80),
    SHAFT: (20, 70, 50),
    LINE: (150, 195, 240),
    ROPE: (200, 150, 90),
    ITEM: (255, 215, 60),
    KEY: (120, 255, 140),
    PLAYER: (255, 255, 255),
    ENEMY: (235, 70, 60),
    BORDER: (196, 150, 60),
    DOOR: (255, 140, 40),
}

# ---- scale and rules ---------------------------------------------------------------------
MUL, SHIFT = 7, 10
MARGIN = 2  # pixels around the stage
K = 4  # hi-res samples per map pixel
CAP = REACH = 900  # room height above a floor; wall search distance for shafts
ROPE_REACH = 150  # a shaft point within this many units of a rope is reachable
STUMP_HEIGHT = 900
OPEN_WALL = 600  # open style: blocks at least this tall are drawn as wall
OPEN_GAP = 30  # open style: a gap wider than this between floors keeps an empty pixel

ROOMS, OPEN = "rooms", "open"


@dataclass(frozen=True)
class StageMap:
    name: str
    stage: int  # native stage id (``0x8009A910``)
    geometry_file: int
    style: str


STAGES = (
    StageMap("Temple", 0, 0x65, ROOMS),
    StageMap("Wind", 1, 0x7F, OPEN),
    StageMap("Water", 2, 0x74, ROOMS),
    StageMap("Earth", 3, 0x35, ROOMS),
    StageMap("Prison", 4, 0x4E, OPEN),
    StageMap("Fire", 5, 0x3A, OPEN),
    StageMap("Bridge", 8, 0x2C, OPEN),
    StageMap("Fortress", 9, 0x48, ROOMS),
)

# Earth's hidden room: geometry, ropes and pickups inside (x0, y0, x1, y1) are drawn moved by
# (dx, dy), under the holes that drop Sub-Zero into it; the payload moves live positions the same.
RELOCATE: dict[int, tuple[int, int, int, int, int, int]] = {0x35: (-9700, -700, -6100, 200, 6200, 1500)}
NO_REGION = (1, 0, 0, 0, 0, 0)  # an empty region never matches

FORTRESS_FILE = 0x48
PLATFORM_MAX_HEIGHT = 24
PLATFORM_FIT = 30  # the platform block's ends within this of the floor piece's
BOSS_DOORS = (  # (door x, floor y): table D 18/19/20, state 0
    (1115, -1344),  # Kia
    (6459, -2688),  # Jataaka
    (16460, -4032),  # Sareena
)
CRYSTALS = {  # progression token -> x in the middle of its boss room (the stock records hold 0)
    "crystal-kia": (-1670 + 1115) // 2,
    "crystal-jataaka": (4720 + 6459) // 2,
    "crystal-sareena": (16460 + 18386) // 2,
}

Segment = tuple[int, int, int, int]
Block = tuple[int, int, int, int]
Rope = tuple[int, int, int, bool]


def relocated(fid: int, x: int, y: int) -> tuple[int, int]:
    r = RELOCATE.get(fid)
    if r and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
        return x + r[4], y + r[5]
    return x, y


# ---------------------------------------------------------------- stage data
def tables(rom: bytes, fid: int) -> tuple[bytes, dict[str, tuple[int, int, int]]]:
    s, e, _flag = struct.unpack_from(">III", rom, FILE_TABLE_ROM + fid * FILE_TABLE_ENTRY_SIZE)
    g = decompress_resource_package(rom[s:e])
    if g[:4] != b"\x00\x11\x22\x33":
        raise ValueError(f"file 0x{fid:X} is not a stage geometry file")
    p, out = 4, {}
    for name, stride in (("A", 0x3C), ("F", 0xB8), ("C", 0xB8), ("D", 0x3C), ("E", 0x18)):
        n = struct.unpack_from(">I", g, p)[0]
        out[name] = (p + 4, n, stride)
        p += 4 + n * stride
    return g, out


def geometry(rom: bytes, fid: int) -> tuple[list[Segment], list[Block], list[Rope]]:
    """Floor pieces (ax, ay, bx, by; ax <= bx), solid blocks (x0, y0, x1, y1) and ropes (x, top y,
    length, active at load), with the stage's relocated region moved."""

    g, t = tables(rom, fid)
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
    o, n, st = t["C"]
    ropes = []
    for i in range(n):
        b = o + i * st
        x, y, _z, cnt = struct.unpack_from(">iiii", g, b)
        active = struct.unpack_from(">h", g, b + 0x12)[0] != 0
        length = struct.unpack_from(">h", g, b + 0x38 + 8 * (cnt - 1) + 2)[0]
        ropes.append((x, y, length, active))
    if fid in RELOCATE:  # a piece moves only when both its ends are in the region
        segs = [_moved(fid, s) for s in segs]
        blocks = [_moved(fid, b) for b in blocks]
        ropes = [(*relocated(fid, x, y), length, active) for x, y, length, active in ropes]
    return segs, blocks, ropes


def _moved(fid: int, piece: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    ax, ay, bx, by = piece
    (ax2, ay2), (bx2, by2) = relocated(fid, ax, ay), relocated(fid, bx, by)
    return (ax2, ay2, bx2, by2) if (ax2 - ax, ay2 - ay) == (bx2 - bx, by2 - by) else piece


def stage_spec(stage: int) -> pickup_data.StagePickupSpec:
    return next(s for s in pickup_data.STAGE_PICKUPS if s.stage_id == stage)


def stage_pickups(rom: bytes, stage: StageMap) -> list[tuple[int, int]]:
    """Each ordinary pickup's map position (world units): stock position, Fortress crystals in
    their boss rooms, Earth's hidden room moved."""

    out = []
    for r in stage_spec(stage.stage).records:
        x, y = struct.unpack_from(">ii", rom, r.rom_base)
        x, y = CRYSTALS.get(r.progression_token or "", x >> 8), y >> 8
        out.append(relocated(stage.geometry_file, x, y))
    return out


def frame(segs: list[Segment]) -> tuple[int, int, int, int]:
    """World origin of map pixel (0, 0) and the map size."""

    xs = [s[0] for s in segs] + [s[2] for s in segs]
    ys = [s[1] for s in segs]
    pad = MARGIN * (1 << SHIFT) // MUL
    ox, oy = min(xs) - pad, min(ys) - CAP - pad
    w = ((max(xs) - ox) * MUL >> SHIFT) + MARGIN + 2
    h = ((max(ys) - oy) * MUL >> SHIFT) + MARGIN + 2
    return ox, oy, w, h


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


def _sample(segs, blocks, ropes, ox: int, oy: int, w: int, h: int) -> tuple[Mask, Mask, Mask]:
    """Hi-res solid / room / shaft masks."""

    stumps = {
        b
        for b in blocks
        if b[3] - b[1] <= STUMP_HEIGHT and any(s[0] <= b[0] + 1 and s[2] >= b[2] - 1 and abs(s[1] - b[3]) <= 16 for s in segs)
    }
    hanging = [(x, y, y + length) for x, y, length, _active in ropes]
    hanging_active = [(x, y, y + length) for x, y, length, active in ropes if active]
    n = w * K
    step = (1 << SHIFT) / (MUL * K)
    wxs = [ox + (i + 0.5) * step for i in range(n)]
    wys = [oy + (j + 0.5) * step for j in range(h * K)]
    col_floor, col_block = [], []
    for wx in wxs:
        fl = []
        for ax, ay, bx, by in segs:
            if ax <= wx <= bx:
                fl.append(ay if bx == ax else ay + (by - ay) * (wx - ax) / max(bx - ax, 1e-9))
        col_floor.append(sorted(fl))
        col_block.append([(b[1], b[3], b in stumps) for b in blocks if b[0] <= wx <= b[2]])
    solid, room, shaft = (Mask(n, h * K) for _ in range(3))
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
    for rx, ry, rb in hanging_active:  # a rope's own column is always open
        for i, wx in enumerate(wxs):
            if abs(wx - rx) > ROPE_REACH:
                continue
            for j, wy in enumerate(wys):
                if ry <= wy <= rb and not solid.get(i, j) and not room.get(i, j):
                    shaft.set(i, j)
    return solid, room, shaft


def _down(m: Mask, thr: int, w: int, h: int) -> tuple[Mask, list[list[int]]]:
    out, counts = Mask(w, h), []
    for y in range(h):
        row = []
        for x in range(w):
            c = sum((m.rows[y * K + k] >> (x * K) & (1 << K) - 1).bit_count() for k in range(K))
            row.append(c)
            if c >= thr:
                out.set(x, y)
        counts.append(row)
    return out, counts


def _neighbours(m: Mask) -> list[list[int]]:
    return [[m.get(x + 1, y) + m.get(x - 1, y) + m.get(x, y + 1) + m.get(x, y - 1) for x in range(m.w)] for y in range(m.h)]


def rooms_map(segs, blocks, ropes, items, ox: int, oy: int, w: int, h: int) -> bytes:
    """The rooms-style colour-index map (``items``: pickup positions, kept open)."""

    solid, room, shaft = _sample(segs, blocks, ropes, ox, oy, w, h)
    fixed = (room | shaft).close(0, 5, solid).close(2, 2, solid)
    roomc = room.close(2, 2, solid) & fixed
    shaftf = fixed & ~roomc
    walk, all_counts = _down(fixed, 8, w, h)
    walk = walk & ~_down(solid, 6, w, h)[0]
    _, shaft_counts = _down(shaftf, 1, w, h)
    tone = Mask(w, h)
    for y in range(h):
        for x in range(w):
            if walk.get(x, y) and shaft_counts[y][x] * 2 > all_counts[y][x]:
                tone.set(x, y)
    # tidy: drop specks, fill pin-holes, drop isolated pixels
    walk = walk.without_specks(3)
    walk = ~(~walk).without_specks(3)
    nb = _neighbours(walk)
    for y in range(h):
        for x in range(w):
            if walk.get(x, y) and nb[y][x] == 0:
                walk.set(x, y, False)
    # every floor ends its area, except a floating platform (open at both ends, space below)
    tx = lambda wx: (wx - ox) * MUL / (1 << SHIFT)
    ty = lambda wy: (wy - oy) * MUL / (1 << SHIFT)
    cut, plat = walk.new(list(walk.rows)), Mask(w, h)
    for ax, ay, bx, _by in segs:
        r = round(ty(ay))
        xa, xb = math.ceil(tx(ax) - 0.5), math.floor(tx(bx) - 0.5)
        if xb < xa:
            xa = xb = int(tx((ax + bx) / 2))
        if not 0 <= r < h or xb < 0 or xa >= w:
            continue
        xa, xb = max(xa, 0), min(xb, w - 1)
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
        hz = ~walk & walk.shift(-1, 0) & ~walk.shift(1, 0) & walk.shift(2, 0)
        tone = tone | (hz & tone.shift(-1, 0))
        walk = walk | hz
    line = walk.dilate(1, 1) & ~walk
    # pockets nothing reaches, 1-pixel slits and specks between walls become wall
    marks = {(int(tx(x)), int(ty(y)) - 1) for x, y in items}
    fill = Mask(w, h)
    edge = lambda comp: any(x in (0, w - 1) or y in (0, h - 1) for x, y in comp)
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
    img = bytearray(w * h)
    for y in range(h):
        for x in range(w):
            c = CLEAR
            if walk.get(x, y):
                c = SHAFT if tone.get(x, y) else ROOM
            if line.get(x, y) or plat.get(x, y) or fill.get(x, y):
                c = LINE
            img[y * w + x] = c
    return bytes(img)


def fortress_extras(img: bytearray, segs, blocks, ox: int, oy: int, w: int) -> None:
    """Elevator paths as shaft columns and the boss doors as orange lines."""

    tx = lambda wx: (wx - ox) * MUL / (1 << SHIFT)
    ty = lambda wy: (wy - oy) * MUL / (1 << SHIFT)
    for x0, x1, top, bottom in elevators(segs, blocks):
        first, last = math.ceil(tx(x0) - 0.5), math.floor(tx(x1) - 0.5)
        for row in range(round(ty(top)), round(ty(bottom))):
            for col in range(first, max(first, last) + 1):
                img[row * w + col] = SHAFT
    for x, floor in BOSS_DOORS:
        col = int(tx(x))
        for row in range(round(ty(floor - CAP)), round(ty(floor))):
            if img[row * w + col] in (ROOM, SHAFT):
                img[row * w + col] = DOOR


def elevators(segs, blocks) -> list[tuple[int, int, int, int]]:
    """(x0, x1, platform y, next floor below) for each elevator platform: a floor piece whose
    platform is a block at most 24 tall directly under it."""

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


def open_map(segs, blocks, ox: int, oy: int, w: int, h: int) -> bytes:
    """The open-style colour-index map."""

    img = bytearray(w * h)
    tx = lambda wx: (wx - ox) * MUL / (1 << SHIFT)
    ty = lambda wy: (wy - oy) * MUL / (1 << SHIFT)

    def put(x: int, y: int) -> None:
        if 0 <= x < w and 0 <= y < h:
            img[y * w + x] = LINE

    for x0, y0, x1, y1 in blocks:
        if y1 - y0 >= OPEN_WALL:
            for x in range(int(tx(x0)), int(tx(x1)) + 1):
                for y in range(int(ty(y0)), int(ty(y1)) + 1):
                    put(x, y)
    spans = []
    for ax, ay, bx, by in segs:  # a pixel is on a floor when its centre is
        p0, p1 = max(0, math.ceil(tx(ax) - 0.5)), int(tx(bx) - 0.5)
        if p1 < p0:
            p0 = p1 = int(tx((ax + bx) / 2))
        spans.append([p0, p1, ax, ay, bx, by])
    for a in spans:  # a real gap to a neighbour at about the same height keeps an empty pixel
        for b in spans:
            if a is b or (abs(ty(a[3]) - ty(b[3])) >= 2 and abs(ty(a[5]) - ty(b[3])) >= 2):
                continue
            if b[2] - a[4] > OPEN_GAP and b[0] <= a[1] + 1 and a[1] > a[0]:
                a[1] = max(b[0] - 2, a[0])
    for p0, p1, ax, ay, bx, by in spans:
        for x in range(p0, p1 + 1):
            wx = ox + (x + 0.5) * (1 << SHIFT) / MUL
            fy = ay if bx == ax else ay + (by - ay) * min(max((wx - ax) / (bx - ax), 0), 1)
            put(x, int(ty(fy)))
    return bytes(img)


@dataclass(frozen=True)
class RenderedMap:
    stage: StageMap
    image: bytes  # w * h colour indices
    ox: int
    oy: int
    w: int
    h: int


def render(rom: bytes, stage: StageMap) -> RenderedMap:
    segs, blocks, ropes = geometry(rom, stage.geometry_file)
    ox, oy, w, h = frame(segs)
    if stage.style == ROOMS:
        image = rooms_map(segs, blocks, ropes, stage_pickups(rom, stage), ox, oy, w, h)
        if stage.geometry_file == FORTRESS_FILE:
            img = bytearray(image)
            fortress_extras(img, segs, blocks, ox, oy, w)
            image = bytes(img)
    else:
        image = open_map(segs, blocks, ox, oy, w, h)
    return RenderedMap(stage, image, ox, oy, w, h)


# ---------------------------------------------------------------- records
def rle_rows(image: bytes, w: int, h: int) -> list[bytes]:
    rows = []
    for y in range(h):
        row, out, i = image[y * w : (y + 1) * w], bytearray(), 0
        while i < w:
            j = i
            while j < w and row[j] == row[i] and j - i < 16:
                j += 1
            out.append((j - i - 1) << 4 | row[i])
            i = j
        rows.append(bytes(out))
    return rows


def decode_record(rec: bytes) -> bytes:
    """The colour-index image a record encodes (what the payload decodes)."""

    _ox, _oy, w, h, _items, table = struct.unpack_from(">iiHHHH", rec, 0)
    out = bytearray()
    for y in range(h):
        p = struct.unpack_from(">H", rec, table + 2 * y)[0]
        row = bytearray()
        while len(row) < w:
            row += bytes([rec[p] & 15]) * ((rec[p] >> 4) + 1)
            p += 1
        if len(row) != w:
            raise ValueError("a run crosses the row end")
        out += row
    return bytes(out)


ITEM_SIZE = 16  # x, y (words), colour, pad (halfwords), live record VA
HEADER_SIZE = 0x2C


def record(m: RenderedMap, items: list[tuple[int, int, int, int]]) -> bytes:
    """+0 ox, +4 oy, +8 w, +0xA h, +0xC items, +0xE row table, +0x14 region (x0, y0, x1, y1, dx,
    dy); items (x, y, colour, 0, live record VA) end with a zero entry; then row offsets and runs.
    """

    rows = rle_rows(m.image, m.w, m.h)
    blob = b"".join(struct.pack(">iihhI", x, y, c, 0, va) for x, y, c, va in items) + bytes(ITEM_SIZE)
    table_at = HEADER_SIZE + len(blob)
    runs_at = table_at + 2 * m.h
    offsets, runs = [], bytearray()
    for r in rows:
        offsets.append(runs_at + len(runs))
        runs += r
    runs += bytes(-(2 * m.h + len(runs)) % 4)  # the proofs' record padding (byte-identical)
    if runs_at + len(runs) >= 0x10000:
        raise ValueError(f"{m.stage.name}: map record too large")
    out = bytearray(struct.pack(">iiHHHHH", m.ox, m.oy, m.w, m.h, HEADER_SIZE, table_at, 0)).ljust(0x14, b"\0")
    out += struct.pack(">6i", *RELOCATE.get(m.stage.geometry_file, NO_REGION))
    out += blob + b"".join(struct.pack(">H", o) for o in offsets) + runs
    out += bytes(-len(out) % 8)
    if decode_record(bytes(out)) != m.image:
        raise AssertionError(f"{m.stage.name}: record does not decode to its map")
    return bytes(out)


def palette_descriptor() -> bytes:
    words = [0] * 16
    for index, (r, g, b) in COLOURS.items():
        words[index] = pal.encode_bgr555(r * 31 // 255, g * 31 // 255, b * 31 // 255, 0x8000)
    return struct.pack(">I", 16) + b"".join(w.to_bytes(2, "big") for w in words)
