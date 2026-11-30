"""Minimap proof v07 (owner, 2026-11-30): every main stage. Disposable.

Owner choices from rendered sheets (scratchpad ``minimap_all_stages_*``, ``minimap_open_style_v2``):

* rooms style (v06's rules) for Temple, Water, Earth and Fortress;
* open style for Wind, Fire, Prison and Bridge ("option 2 with gaps"): floors as 1-pixel lines,
  blocks at least 600 tall as solid wall, and a real gap (over 30 units) between two floors at
  about the same height keeps at least one empty pixel (a pixel is on a floor when its centre is);
* boss rooms, elevators and Earth's traps are not drawn (owner: later / dropped).

How it is built: each stage's map (2x zoom, 7/1024 pixel per world unit) is rasterised at build
time and stored run-length encoded per row (one byte per run: ``(length - 1) << 4 | colour``,
length 1..16) with a row offset table; all eight fit in the 16 KiB payload together with the code.
Each pass the payload decodes only the window's 48 rows. Ropes (live table C, active only, drawn
where the map is not wall), the stage's stock pickups (static positions; keys green), live
enemies, Sub-Zero, the gold border, the slot-reset stubs (v04) and the draw path are v06's.

Testing aid (owner: all powers and keys): XP 9999 from the harness; at each stage load the payload
puts the stage's three key items in empty live inventory slots unless already held or the key's
bit in ``0x802C0D54`` is set (no empty slot: the last slot not holding a key item ``0x0D..0x22``) (Wind 0x0E/0x0F/0x10 bits 1/4/2, Water 0x14..0x16 1/2/4, Earth
0x11..0x13 1/2/4, Prison 0x1A..0x1C 1/2/4, Fortress 0x20..0x22 8/0x10/0x20; Fire 0x17..0x19 and
Bridge 0x1D..0x1F have no known bit, so only "not held" is checked).

Usage::

    python3 MKMSZR_build_minimap_proof_v07.py CLEAN.z64 -o MKMSZR_minimap_all-stages_proof_v07.z64
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mkmszr.checksum import calculate_crc_6102
from mkmszr.data import pickups as pickup_data
from mkmszr.fighter_import.mips import Assembler

_spec = importlib.util.spec_from_file_location("minimap_v06", HERE / "MKMSZR_build_minimap_proof_v06.py")
assert _spec and _spec.loader
v06 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v06)
v02, v01 = v06.v02, v06.v01

ROOMS, OPEN = "rooms", "open"
STAGES = (  # (name, native stage, geometry file, style, keys: (item, bit))
    ("Temple", 0, 0x65, ROOMS, ()),
    ("Wind", 1, 0x7F, OPEN, ((0x0E, 1), (0x0F, 4), (0x10, 2))),
    ("Water", 2, 0x74, ROOMS, ((0x14, 1), (0x15, 2), (0x16, 4))),
    ("Earth", 3, 0x35, ROOMS, ((0x11, 1), (0x12, 2), (0x13, 4))),
    ("Prison", 4, 0x4E, OPEN, ((0x1A, 1), (0x1B, 2), (0x1C, 4))),
    ("Fire", 5, 0x3A, OPEN, ((0x17, 0), (0x18, 0), (0x19, 0))),
    ("Bridge", 8, 0x2C, OPEN, ((0x1D, 0), (0x1E, 0), (0x1F, 0))),
    ("Fortress", 9, 0x48, ROOMS, ((0x20, 8), (0x21, 0x10), (0x22, 0x20))),
)
STAGE_SLOTS = 10
OPEN_WALL = 600  # open style: blocks at least this tall are drawn as wall
OPEN_GAP = 30  # open style: a gap wider than this between floors keeps an empty pixel
INVENTORY_SLOTS = 10
EMPTY_ITEM = 0xFFFFFFFF

CLEAR, ROOM, SHAFT, LINE, ROPE, ITEM, KEY, PLAYER, ENEMY, BORDER = range(10)

# Later proofs (v10+): a stage region drawn elsewhere on the map, {geometry file: (x0, y0, x1, y1,
# dx, dy)}. With REGIONS off (v07..v09) records and payload are exactly v07's.
REGIONS = False
RELOCATE: dict[int, tuple[int, int, int, int, int, int]] = {}


def relocated(fid: int, x: int, y: int) -> tuple[int, int]:
    r = RELOCATE.get(fid)
    if r and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
        return x + r[4], y + r[5]
    return x, y
WIN, CX, CY = v06.WIN, v06.CX, v06.CY
TILE_W, TILE_H, TILES = v06.TILE_W, v06.TILE_H, v06.TILES
MUL, SHIFT = v06.MUL, v06.SHIFT


# ---------------------------------------------------------------- per-stage maps
def stage_pickups(rom: bytes, stage: int) -> list[tuple[int, int, int]]:
    spec = next(v for v in vars(pickup_data).values() if isinstance(v, pickup_data.StagePickupSpec) and v.stage_id == stage)
    out = []
    for r in spec.records:
        x, y = struct.unpack_from(">ii", rom, r.rom_base)
        out.append((x >> 8, y >> 8, KEY if r.progression_token else ITEM))
    return out


def frame(segs) -> tuple[int, int, int, int]:
    """Origin and size: v06's margins and the room height above the highest floor."""

    xs = [s[0] for s in segs] + [s[2] for s in segs]
    ys = [s[1] for s in segs]
    pad = v06.MARGIN * (1 << SHIFT) // MUL
    ox, oy = min(xs) - pad, min(ys) - v06.CAP - pad
    w = ((max(xs) - ox) * MUL >> SHIFT) + v06.MARGIN + 2
    h = ((max(ys) - oy) * MUL >> SHIFT) + v06.MARGIN + 2
    return ox, oy, w, h


def rooms_map(rom: bytes, fid: int, items) -> tuple[bytes, int, int, int, int]:
    v06.GEOMETRY_FILE = fid
    segs, _blocks = v06.geometry(rom)
    _ox, _oy, w, h = frame(segs)
    v06.MAP_W, v06.MAP_H = w, h
    v06.pickups = lambda _rom: items
    image, ox, oy = v06.raster(rom)
    return image, ox, oy, w, h


def open_map(rom: bytes, fid: int) -> tuple[bytes, int, int, int, int]:
    v06.GEOMETRY_FILE = fid
    segs, blocks = v06.geometry(rom)
    ox, oy, w, h = frame(segs)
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
    return bytes(img), ox, oy, w, h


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


def decode_rows(rows: list[bytes], w: int) -> bytes:
    out = bytearray()
    for r in rows:
        row = bytearray()
        for b in r:
            row += bytes([b & 15]) * ((b >> 4) + 1)
        assert len(row) == w
        out += row
    return bytes(out)


def stage_record(rom: bytes, name: str, stage: int, fid: int, style: str, keys) -> tuple[bytes, bytes]:
    """+0 ox, +4 oy, +8 w, +0xA h, +0xC items, +0xE row table, +0x10 keys (offsets from the record)."""

    items = stage_pickups(rom, stage)
    stock_geometry, stock_ropes = v06.geometry, v06.ropes
    if fid in RELOCATE:
        items = [(*relocated(fid, x, y), c) for x, y, c in items]

        def moved_geometry(r: bytes):
            segs, blocks = stock_geometry(r)
            out_segs = []
            for ax, ay, bx, by in segs:
                (ax2, ay2), (bx2, by2) = relocated(fid, ax, ay), relocated(fid, bx, by)
                out_segs.append((ax2, ay2, bx2, by2) if (ax2 - ax, ay2 - ay) == (bx2 - bx, by2 - by) else (ax, ay, bx, by))
            out_blocks = []
            for x0, y0, x1, y1 in blocks:
                (x0b, y0b), (x1b, y1b) = relocated(fid, x0, y0), relocated(fid, x1, y1)
                out_blocks.append((x0b, y0b, x1b, y1b) if (x0b - x0, y0b - y0) == (x1b - x1, y1b - y1) else (x0, y0, x1, y1))
            return out_segs, out_blocks

        def moved_ropes(r: bytes):
            return [(*relocated(fid, x, y), length, active) for x, y, length, active in stock_ropes(r)]

        v06.geometry, v06.ropes = moved_geometry, moved_ropes
    try:
        image, ox, oy, w, h = rooms_map(rom, fid, items) if style == ROOMS else open_map(rom, fid)
    finally:
        v06.geometry, v06.ropes = stock_geometry, stock_ropes
    rows = rle_rows(image, w, h)
    assert decode_rows(rows, w) == image
    item_blob = b"".join(struct.pack(">iihh", x, y, c, 0) for x, y, c in items) + struct.pack(">iihh", 0, 0, 0, 0)
    key_blob = b"".join(struct.pack(">HH", item, bit) for item, bit in keys) + struct.pack(">HH", 0, 0)
    head = 0x2C if REGIONS else 0x14
    items_at = head
    keys_at = (items_at + len(item_blob) + 3) & ~3
    table_at = keys_at + len(key_blob)
    runs_at = table_at + 2 * h
    offsets, runs = [], bytearray()
    for r in rows:
        offsets.append(runs_at + len(runs))
        runs += r
    assert runs_at + len(runs) < 0x10000
    rec = bytearray(struct.pack(">iiHHHHH", ox, oy, w, h, items_at, table_at, keys_at)).ljust(0x14, b"\0")
    if REGIONS:  # +0x14 x0, y0, x1, y1, dx, dy (an empty region never matches)
        rec += struct.pack(">6i", *RELOCATE.get(fid, (1, 0, 0, 0, 0, 0)))
    rec += item_blob
    rec = rec.ljust(keys_at, b"\0") + key_blob
    rec += b"".join(struct.pack(">H", o) for o in offsets) + runs
    while len(rec) & 3:
        rec.append(0)
    return bytes(rec), image


# ---------------------------------------------------------------- payload
def emit(records: dict[int, bytes]) -> tuple[bytes, dict[str, int]]:
    a = Assembler(v02.PAYLOAD_K1, cached_calls=True)
    saved = ("s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7")
    a.label("entry")
    a.addiu("sp", "sp", -0x48)
    a.sw("ra", 0x44, "sp")
    for i, r in enumerate(saved):
        a.sw(r, 0x24 + 4 * i, "sp")
    a.jal(v02.QUAD_SETUP)  # the displaced stock call
    # ---- this stage's record (none: no map) ----
    a.li("t0", v02.CURRENT_STAGE)
    a.lw("t0", 0, "t0")
    a.li("t1", STAGE_SLOTS)
    a.sltu("t1", "t0", "t1")
    a.beqz("t1", "out")
    a.sll("t0", "t0", 2)
    a.la("t1", "stages")
    a.addu("t1", "t1", "t0")
    a.lw("t2", 0, "t1")
    a.beqz("t2", "out")
    a.la("s7", "state")
    a.sw("t2", 0x20, "s7")  # state+0x20 = the record
    # ---- slots still ours? (v04) ----
    a.li("t1", v06.VALID_WORD)
    a.lw("t0", 0, "t1")
    a.bnez("t0", "slots_valid")
    a.li("t0", 1)
    a.sw("t0", 0, "t1")
    a.sw("zero", 0, "s7")
    a.label("slots_valid")
    a.lw("t0", 0, "s7")
    a.bnez("t0", "allocated")
    # ---- stage load: allocate the tiles, grant the keys ----
    a.move("s0", "zero")
    a.label("alloc")
    a.li("a0", TILE_W)
    a.li("a1", TILE_H)
    a.jal(v02.ALLOC)
    a.bltz("v0", "alloc_failed")
    a.sll("t0", "s0", 2)
    a.addu("t0", "s7", "t0")
    a.sw("v0", 8, "t0")
    a.sll("t1", "v0", 4)
    a.li("t2", v02.SLOT_RECORDS)
    a.addu("t1", "t1", "t2")
    a.li("t3", TILE_W)
    a.sh("t3", 8, "t1")
    a.sll("t1", "v0", 2)
    a.li("t2", v02.SLOT_BACKING)
    a.addu("t1", "t1", "t2")
    a.lw("t1", 0, "t1")
    a.lui("t2", 0x2000)
    a.or_("t1", "t1", "t2")
    a.sw("t1", 0x18, "t0")
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", TILES)
    a.bnez("t0", "alloc")
    a.li("t0", 1)
    a.sw("t0", 0, "s7")
    a.jal_label("grant_keys")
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
    if REGIONS:
        a.sra("a1", "s1", 8)
        a.jal_label("xform")
        a.sll("s1", "a1", 8)
    a.jal_label("to_px")
    a.addiu("s5", "v0", -CX)
    a.sra("a0", "s1", 8)
    a.jal_label("to_py")
    a.addiu("s6", "v0", -CY)
    # ---- copy the window, decoding the map's runs: row s0, column s1 ----
    a.move("s0", "zero")
    a.label("row")
    a.slti("t0", "s0", TILE_H)
    a.li("t1", 1)
    a.subu("t0", "t1", "t0")  # tile
    a.sll("t1", "t0", 2)
    a.addu("t1", "s7", "t1")
    a.lw("s2", 0x18, "t1")
    a.li("t1", TILE_H)
    a.mult("t0", "t1")
    a.mflo("t1")
    a.subu("t1", "s0", "t1")
    a.li("t2", TILE_W)
    a.mult("t1", "t2")
    a.mflo("t1")
    a.addu("s2", "s2", "t1")  # destination row
    a.lw("t8", 0x20, "s7")  # record
    a.lhu("a2", 8, "t8")  # map width
    a.lhu("t4", 0xA, "t8")  # map height
    a.addu("t3", "s6", "s0")  # map row
    a.sltu("s4", "t3", "t4")  # 1 = the row exists
    a.beqz("s4", "row_ready")
    a.lhu("t4", 0xE, "t8")  # row table
    a.addu("t4", "t8", "t4")
    a.sll("t3", "t3", 1)
    a.addu("t4", "t4", "t3")
    a.lhu("t4", 0, "t4")
    a.addu("s3", "t8", "t4")  # this row's runs
    a.label("row_ready")
    a.move("a0", "zero")  # end of the current run
    a.move("a1", "zero")  # its colour
    a.move("s1", "zero")
    a.label("quad")
    a.move("t9", "zero")
    for k in range(4):
        a.addu("t5", "s5", "s1")  # map column
        a.addiu("s1", "s1", 1)
        a.sltu("t6", "t5", "a2")
        a.and_("t6", "t6", "s4")
        a.move("t7", "zero")
        a.beqz("t6", f"pixel{k}")
        a.label(f"seek{k}")
        a.slt("t6", "t5", "a0")
        a.bnez("t6", f"have{k}")
        a.lb("t6", 0, "s3")  # next run
        a.addiu("s3", "s3", 1)
        a.andi("t6", "t6", 0xFF)
        a.andi("a1", "t6", 0xF)
        a.srl("t6", "t6", 4)
        a.addiu("t6", "t6", 1)
        a.addu("a0", "a0", "t6")
        a.beq("zero", "zero", f"seek{k}")
        a.label(f"have{k}")
        a.move("t7", "a1")
        a.label(f"pixel{k}")
        a.sll("t9", "t9", 8)
        a.or_("t9", "t9", "t7")
    a.sw("t9", 0, "s2")
    a.addiu("s2", "s2", 4)
    a.slti("t0", "s1", WIN)
    a.bnez("t0", "quad")
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", WIN)
    a.bnez("t0", "row")
    # ---- ropes: live table C, active ones, over anything but wall and marks ----
    a.move("s0", "zero")
    a.label("rope")
    a.li("t0", v06.ROPE_COUNT)
    a.lw("t0", 0, "t0")
    a.slt("t0", "s0", "t0")
    a.beqz("t0", "ropes_done")
    a.li("t1", v06.ROPE_STRIDE)
    a.mult("s0", "t1")
    a.mflo("t1")
    a.addiu("s0", "s0", 1)
    a.li("t2", v06.ROPE_STATE)
    a.addu("t2", "t2", "t1")
    a.lh("t2", 0x12, "t2")
    a.beqz("t2", "rope")
    a.li("t2", v06.ROPE_TABLE_PTR)
    a.lw("t2", 0, "t2")
    a.addu("s3", "t2", "t1")
    a.lw("a0", 0, "s3")
    if REGIONS:
        a.lw("a1", 4, "s3")
        a.jal_label("xform")
        a.move("s2", "a1")  # top y, moved
    a.jal_label("to_px")
    a.move("s1", "v0")
    a.lw("t0", 0xC, "s3")
    a.addiu("t0", "t0", -1)
    a.sll("t0", "t0", 3)
    a.addu("t0", "s3", "t0")
    a.lh("s4", 0x3A, "t0")
    if REGIONS:
        a.move("a0", "s2")
    else:
        a.lw("a0", 4, "s3")
    a.addu("s4", "s4", "a0")
    a.jal_label("to_py")
    a.move("s2", "v0")
    a.move("a0", "s4")
    a.jal_label("to_py")
    a.move("s4", "v0")
    a.label("rope_px")
    a.slt("t0", "s2", "s4")
    a.beqz("t0", "rope")
    a.move("a0", "s1")
    a.move("a1", "s2")
    a.jal_label("addr")
    a.addiu("s2", "s2", 1)
    a.beqz("v0", "rope_px")
    a.lb("t0", 0, "v0")
    a.slti("t0", "t0", LINE)  # clear, room or shaft
    a.beqz("t0", "rope_px")
    a.li("t0", ROPE)
    a.sb("t0", 0, "v0")
    a.beq("zero", "zero", "rope_px")
    a.label("ropes_done")
    # ---- the stage's pickups (static stock positions) ----
    a.lw("t8", 0x20, "s7")
    a.lhu("s0", 0xC, "t8")
    a.addu("s0", "t8", "s0")
    a.label("item")
    a.lw("a0", 0, "s0")
    a.lh("s4", 8, "s0")  # colour; 0 ends
    a.beqz("s4", "items_done")
    a.jal_label("to_px")
    a.move("s2", "v0")
    a.lw("a0", 4, "s0")
    a.jal_label("to_py")
    a.addiu("s3", "v0", -2)
    a.jal_label("dot2")
    a.addiu("s0", "s0", 12)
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
    if REGIONS:
        a.sra("a1", "s1", 8)
        a.jal_label("xform")
        a.sll("s1", "a1", 8)
    a.jal_label("to_px")
    a.move("s2", "v0")
    a.sra("a0", "s1", 8)
    a.jal_label("to_py")
    a.addiu("s3", "v0", -2)
    a.li("s4", ENEMY)
    a.jal_label("dot2")
    a.beq("zero", "zero", "enemy")
    a.label("enemies_done")
    # ---- Sub-Zero, border ----
    a.li("s4", PLAYER)
    a.li("s2", CX)
    a.li("s3", CY - 3)
    a.jal_label("dot2")
    a.li("s3", CY - 2)
    a.jal_label("dot2")
    a.li("s4", BORDER)
    a.move("s2", "zero")
    a.label("border")
    for x, y in (("s2", "zero"), ("s2", WIN - 1), ("zero", "s2"), (WIN - 1, "s2")):
        for reg, val in (("a0", x), ("a1", y)):
            if isinstance(val, int):
                a.li(reg, val)
            else:
                a.move(reg, val)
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
    a.li("a2", v06.SCREEN_X)
    a.li("t2", TILE_H)
    a.mult("s0", "t2")
    a.mflo("a3")
    a.addiu("a3", "a3", v06.SCREEN_Y)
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

    # ---- helpers (s5/s6 = window origin, s7 = state) ----
    a.label("to_px")  # v0 = ((a0 - ox) * MUL >> SHIFT) - left
    a.lw("t8", 0x20, "s7")
    a.lw("t8", 0, "t8")
    a.subu("v0", "a0", "t8")
    a.li("t8", MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", SHIFT)
    a.jr_ra()
    a.subu("v0", "v0", "s5")
    a.label("to_py")
    a.lw("t8", 0x20, "s7")
    a.lw("t8", 4, "t8")
    a.subu("v0", "a0", "t8")
    a.li("t8", MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", SHIFT)
    a.jr_ra()
    a.subu("v0", "v0", "s6")
    a.label("dot2")
    a.move("t7", "ra")
    for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        a.addiu("a0", "s2", dx)
        a.addiu("a1", "s3", dy)
        a.jal_label("plot")
    a.jr("t7")
    a.nop()
    a.label("plot")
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
    a.sltu("t1", "a0", "t0")
    a.beqz("t1", "addr_out")
    a.sltu("t1", "a1", "t0")
    a.beqz("t1", "addr_out")
    a.li("t2", 1)
    a.slti("t3", "a1", TILE_H)
    a.subu("t3", "t2", "t3")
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
    if REGIONS:
        a.label("xform")  # leaf: (a0, a1) world -> moved when inside the record's region; t8/t9
        a.lw("t8", 0x20, "s7")
        a.lw("t9", 0x14, "t8")
        a.slt("t9", "a0", "t9")
        a.bnez("t9", "xform_out")
        a.lw("t9", 0x1C, "t8")
        a.slt("t9", "t9", "a0")
        a.bnez("t9", "xform_out")
        a.lw("t9", 0x18, "t8")
        a.slt("t9", "a1", "t9")
        a.bnez("t9", "xform_out")
        a.lw("t9", 0x20, "t8")
        a.slt("t9", "t9", "a1")
        a.bnez("t9", "xform_out")
        a.lw("t9", 0x24, "t8")
        a.addu("a0", "a0", "t9")
        a.lw("t9", 0x28, "t8")
        a.addu("a1", "a1", "t9")
        a.label("xform_out")
        a.jr_ra()
        a.nop()
    a.label("grant_keys")  # leaf; the record's (item, bit) list into empty live slots
    a.lw("t8", 0x20, "s7")
    a.lhu("t0", 0x10, "t8")
    a.addu("t0", "t8", "t0")
    a.li("t1", v06.KEY_BITS)
    a.lw("t1", 0, "t1")
    a.label("key")
    a.lhu("t2", 0, "t0")  # item; 0 ends
    a.beqz("t2", "keys_done")
    a.lhu("t3", 2, "t0")  # bit (0: none known)
    a.addiu("t0", "t0", 4)
    a.and_("t3", "t3", "t1")
    a.bnez("t3", "key")  # already acquired / used
    a.li("t4", v06.LIVE_INVENTORY)
    a.li("t5", INVENTORY_SLOTS)
    a.move("t6", "zero")  # first empty slot
    a.move("a3", "zero")  # fallback: the last slot not holding a key item (0x0D..0x22)
    a.label("scan")
    a.lw("t7", 0, "t4")
    a.beq("t7", "t2", "key")  # already held
    a.addiu("t9", "t7", -0x0D)
    a.bltz("t9", "not_key_item")
    a.slti("t9", "t9", 0x22 - 0x0D + 1)
    a.bnez("t9", "empty_test")
    a.label("not_key_item")
    a.move("a3", "t4")
    a.label("empty_test")
    a.addiu("t9", "t7", 1)  # 0 when the slot is empty (0xFFFFFFFF)
    a.bnez("t9", "scan_next")
    a.bnez("t6", "scan_next")
    a.move("t6", "t4")
    a.label("scan_next")
    a.addiu("t4", "t4", 4)
    a.addiu("t5", "t5", -1)
    a.bnez("t5", "scan")
    a.bnez("t6", "put_key")
    a.move("t6", "a3")  # no empty slot (an uninitialised inventory): overwrite the fallback
    a.beqz("t6", "key")
    a.label("put_key")
    a.sw("t2", 0, "t6")
    a.beq("zero", "zero", "key")
    a.label("keys_done")
    a.jr_ra()
    a.nop()

    # ---- data ----
    while a.pc() & 7:
        a.nop()
    a.label("palette")
    words = v06.palette_descriptor()
    for i in range(0, len(words), 4):
        a.raw(int.from_bytes(words[i : i + 4], "big"))
    for _ in range(128):
        a.raw(0)
    a.label("state")  # +0 allocated, +8 ids, +0x18 backings, +0x20 the stage record
    for _ in range(10):
        a.raw(0)
    a.label("stages")
    for stage in range(STAGE_SLOTS):
        if stage in records:
            a.word_label(f"stage{stage}")
        else:
            a.raw(0)
    for stage, rec in records.items():
        a.label(f"stage{stage}")
        for i in range(0, len(rec), 4):
            a.raw(int.from_bytes(rec[i : i + 4], "big"))
    code = a.link()
    return code, dict(a.labels)


def build(clean: bytes) -> tuple[bytes, dict]:
    assert hashlib.sha256(clean).hexdigest() == v01.CLEAN_SHA256, "not the clean MKMSZ USA Rev. 0 ROM"
    rom = bytearray(clean)
    v01.proof_base(rom)
    v02.harness(rom)
    records, maps = {}, {}
    for name, stage, fid, style, keys in STAGES:
        records[stage], maps[name] = stage_record(clean, name, stage, fid, style, keys)
    payload, labels = emit(records)
    assert len(payload) <= v02.PAYLOAD_LIMIT, hex(len(payload))
    assert set(rom[v02.PAYLOAD_ROM : v02.PAYLOAD_ROM + v02.PAYLOAD_LIMIT]) == {0xFF}
    rom[v02.PAYLOAD_ROM : v02.PAYLOAD_ROM + v02.PAYLOAD_LIMIT] = payload + bytes(v02.PAYLOAD_LIMIT - len(payload))
    assert set(rom[v02.TRAMP_ROM : v02.TRAMP_ROM + 16]) == {0}
    rom[v02.TRAMP_ROM : v02.TRAMP_ROM + 16] = v02.trampoline(labels["entry"])
    assert set(rom[0x9AE10:0x9AE34]) == {0}
    for stub_rom, va, site, target in v06.STUBS:
        rom[stub_rom : stub_rom + 16] = v06.stub(target)
        v01.guarded(rom, site, f"{v06.jal(target):08x}", f"{v06.jal(va):08x}")
    v01.guarded(rom, v02.HOOK_ROM, f"{v02.STOCK_HOOK:08x}", f"{v06.jal(v02.TRAMP_VA):08x}")
    crc1, crc2 = calculate_crc_6102(rom)
    v01.put32(rom, 0x10, crc1)
    v01.put32(rom, 0x14, crc2)
    return bytes(rom), {"payload_len": len(payload), "labels": labels, "maps": maps, "records": records}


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
    for name, stage, *_ in STAGES:
        print(f"  {name:9} record {len(info['records'][stage]):5} bytes")
    print("TEST", "stage select -> any main stage: its minimap top right; the stage's keys in the inventory")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
