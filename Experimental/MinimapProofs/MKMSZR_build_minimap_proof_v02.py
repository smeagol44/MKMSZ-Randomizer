"""Minimap proof v02 (owner on v01: "In-cre-di-ble"; asked for a square, a few pixels shorter;
no black background; a little more zoom). Disposable; Temple only.

v02: a 48x48 canvas of two stacked 48x24 CI8 tiles; the background is colour 0 (transparent; the
gold border stays); zoom 9/512 pixel per world unit (1/56.9, v01 1/64), by a multiply.

---- v01 notes ----
Minimap proof v01 (owner request, 2026-11-30). Disposable; Temple only.

A zoomed side-view minimap in the top-right corner, drawn from Temple's real collision data
(file 0x65, Wiki ``Data-Structures-and-Encodings#stage-geometry-file-minimap-investigation-2026-11-30``):
floors (light blue), solid blocks (grey outlines), the four Herbs (yellow, static positions),
enemies (red, live from the process list: class 2..4, actor ``+0x2C/+0x30``) and Sub-Zero
(white, always in the centre). Clean ROM, no randomizer.

How it draws (the parts under test):

* four CI8 dynamic texture slots of 48x28 (``0x8001C2B4``; record ``+0x08`` = 48, as Toasty's
  stock-image callers set it) form a 96x56 canvas; each slot fits TMEM's 2 KB;
* every bar-process pass the CPU clears the canvas through the slots' uncached backing and draws
  pre-baked spans and dots into it, then shows the four tiles with the glyph routine
  ``0x80073CEC`` (the marks' path, Runtime-confirmed in the gameplay HUD) and its own 8-colour
  palette;
* hook: the bar process's quad set-up call ``jal 0x8001EAE4`` at ``0x8005CDCC`` (the BOX
  indicator's site; stock in a clean ROM) -> a KSEG0 trampoline at ``0x8009A200`` -> the KSEG1
  payload, which makes the displaced call first;
* transport: the fighter proofs' v6 harness (debug stage select, boot skip, max EXP, file 0x1B
  payload at ``0xA01AF420`` reloaded at each arena reset, so the slots are allocated again on
  each stage load).

Zoom: 1/64 pixel per world unit. The map draws only in stage 0 (Temple).

Usage::

    python3 MKMSZR_build_minimap_proof_v02.py CLEAN.z64 -o MKMSZR_minimap_temple_proof_v02.z64
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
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

_spec = importlib.util.spec_from_file_location(
    "projectile_v01", ROOT / "Experimental/FighterRecompilerProofs/MKMSZR_build_generic-projectile_proof_v01.py"
)
assert _spec and _spec.loader
v01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v01)

PAYLOAD_K1 = 0xA01AF420
PAYLOAD_ROM = 0x00F10000
PAYLOAD_LIMIT = 0x4000
ARENA_LO = f"{(0x801AF420 + PAYLOAD_LIMIT) & 0xFFFF:04x}"

HOOK_ROM = 0x0005D9CC  # 0x8005CDCC: jal 0x8001EAE4 (a0 = 0)
STOCK_HOOK = 0x0C007AB9
TRAMP_ROM = 0x0009AE00
TRAMP_VA = 0x8009A200

QUAD_SETUP = 0x8001EAE4
ALLOC = 0x8001C2B4  # (width, height) -> texture id or -1
GLYPH_DRAW = 0x80073CEC  # (palette descriptor, texture id, x, y; 0x10(sp) = 0)
SLOT_RECORDS = 0x802E83F0  # 16 bytes per id
SLOT_BACKING = 0x800ED940  # 4 bytes per id
PLAYER_ACTOR = 0x802E73DC
PROCESS_LIST = 0x80111EAC
CURRENT_STAGE = 0x8009A910
TEMPLE = 0
GEOMETRY_FILE = 0x65

TILE_W, TILE_H = 48, 24
TILES = 2  # stacked
MAP_W, MAP_H = TILE_W, TILES * TILE_H
CX, CY = MAP_W // 2, 28  # Sub-Zero's pixel
ZOOM_MUL, ZOOM_SHIFT = 9, 9  # pixel = world * 9 / 512
SCREEN_X, SCREEN_Y = 320 - MAP_W - 12, 10

PANEL, FLOOR, WALL, PLAYER, ITEM, ENEMY, BORDER = 0, 2, 3, 4, 5, 6, 7  # v02: background transparent
COLOURS = {  # (r, g, b) 0..255; colour 0 transparent
    FLOOR: (170, 225, 255),
    WALL: (120, 120, 135),
    PLAYER: (255, 255, 255),
    ITEM: (255, 215, 60),
    ENEMY: (235, 70, 60),
    BORDER: (196, 150, 60),
}
KIND_H, KIND_V, KIND_DOT = 0, 1, 2
HERBS = ((-3674, 50), (0, 50), (2557, 1973), (-3457, 1973))  # Temple's stock Herbs (fixed8 >> 8)


def geometry(rom: bytes) -> tuple[list, list]:
    """Temple's floors (point lists) and solid blocks (x0, y0, x1, y1) from file 0x65."""

    s, t, _flag = struct.unpack_from(">III", rom, FILE_TABLE_ROM + GEOMETRY_FILE * FILE_TABLE_ENTRY_SIZE)
    g = decompress_resource_package(rom[s:t])
    assert g[:4] == b"\x00\x11\x22\x33"
    p, tables = 4, {}
    for name, stride in (("A", 0x3C), ("F", 0xB8), ("C", 0xB8), ("D", 0x3C), ("E", 0x18)):
        n = struct.unpack_from(">I", g, p)[0]
        tables[name] = (p + 4, n, stride)
        p += 4 + n * stride
    o, n, st = tables["F"]
    floors = []
    for i in range(n):
        b = o + i * st
        x, y, _z, cnt = struct.unpack_from(">iiii", g, b)
        floors.append([(x + struct.unpack_from(">h", g, b + 16 + 8 * j)[0], y + struct.unpack_from(">h", g, b + 18 + 8 * j)[0]) for j in range(cnt)])
    o, n, st = tables["A"]
    blocks = []
    for i in range(n):
        x, y, _z, w, h = struct.unpack_from(">iiiii", g, o + i * st)
        blocks.append((x - w // 2, y - h, x + w // 2, y))
    return floors, blocks


def primitives(rom: bytes) -> bytes:
    """8-byte records: colour << 8 | kind, then three signed halfwords (world units).
    H: x0, x1, y. V: x, y0, y1. DOT: x, y, 0."""

    floors, blocks = geometry(rom)
    out = []
    for x0, y0, x1, y1 in blocks:
        out += [(WALL, KIND_H, x0, x1, y0), (WALL, KIND_H, x0, x1, y1), (WALL, KIND_V, x0, y0, y1), (WALL, KIND_V, x1, y0, y1)]
    for pts in floors:
        for (ax, ay), (bx, by) in itertools.pairwise(pts):
            if ax > bx:
                (ax, ay), (bx, by) = (bx, by), (ax, ay)
            steps = max(1, abs(by - ay) // 64)
            for k in range(steps):  # a sloped piece as short level runs
                xa = ax + (bx - ax) * k // steps
                xb = ax + (bx - ax) * (k + 1) // steps
                out.append((FLOOR, KIND_H, xa, xb, ay + (by - ay) * k // steps))
    for x, y in HERBS:
        out.append((ITEM, KIND_DOT, x, y, 0))
    return b"".join(struct.pack(">Hhhh", c << 8 | k, a, b, d) for c, k, a, b, d in out) + struct.pack(">Hhhh", 0xFFFF, 0, 0, 0)


def palette_descriptor() -> bytes:
    words = [0] * 16
    for index, (r, g, b) in COLOURS.items():
        words[index] = pal.encode_bgr555(r * 31 // 255, g * 31 // 255, b * 31 // 255, 0x8000)
    return struct.pack(">I", 16) + b"".join(w.to_bytes(2, "big") for w in words)


def emit(prims: bytes) -> tuple[bytes, dict[str, int]]:
    a = Assembler(PAYLOAD_K1, cached_calls=True)
    # ---- entry (from the trampoline; ra = the bar process) ----
    a.label("entry")
    a.addiu("sp", "sp", -0x48)
    a.sw("ra", 0x44, "sp")
    for i, r in enumerate(("s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7")):
        a.sw(r, 0x24 + 4 * i, "sp")
    a.jal(QUAD_SETUP)  # the displaced stock call; a0 as the caller set it
    a.li("t0", CURRENT_STAGE)
    a.lw("t0", 0, "t0")
    a.li("t1", TEMPLE)
    a.bne("t0", "t1", "out")
    a.la("s7", "state")
    a.lw("t0", 0, "s7")
    a.bnez("t0", "allocated")
    # ---- allocate the four tiles (once per payload load = per stage load) ----
    a.move("s0", "zero")
    a.label("alloc")
    a.li("a0", TILE_W)
    a.li("a1", TILE_H)
    a.jal(ALLOC)
    a.bltz("v0", "alloc_failed")
    a.sll("t0", "s0", 2)
    a.addu("t0", "s7", "t0")
    a.sw("v0", 8, "t0")  # ids at state+8
    a.sll("t1", "v0", 4)
    a.li("t2", SLOT_RECORDS)
    a.addu("t1", "t1", "t2")
    a.li("t3", TILE_W)
    a.sh("t3", 8, "t1")  # the source row width (the allocator rounds its capacity up to 32)
    a.sll("t1", "v0", 2)
    a.li("t2", SLOT_BACKING)
    a.addu("t1", "t1", "t2")
    a.lw("t1", 0, "t1")
    a.lui("t2", 0x2000)
    a.or_("t1", "t1", "t2")  # uncached alias: the RDP reads what the CPU writes
    a.sw("t1", 0x18, "t0")  # backings at state+0x18
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", TILES)
    a.bnez("t0", "alloc")
    a.li("t0", 1)
    a.sw("t0", 0, "s7")
    a.beq("zero", "zero", "allocated")
    a.label("alloc_failed")
    a.li("t0", 2)  # stop trying this stage
    a.sw("t0", 0, "s7")
    a.label("allocated")
    a.lw("t0", 0, "s7")
    a.li("t1", 1)
    a.bne("t0", "t1", "out")
    # ---- camera = Sub-Zero (fixed8 world position) ----
    a.li("t0", PLAYER_ACTOR)
    a.lw("t0", 0, "t0")
    a.beqz("t0", "out")
    a.lw("s5", 0x2C, "t0")
    a.sra("s5", "s5", 8)
    a.lw("s6", 0x30, "t0")
    a.sra("s6", "s6", 8)
    # ---- clear: panel colour, border ----
    a.move("s0", "zero")
    a.label("clear_tile")
    a.sll("t0", "s0", 2)
    a.addu("t0", "s7", "t0")
    a.lw("t1", 0x18, "t0")
    a.li("t2", TILE_W * TILE_H // 4)
    a.li("t3", PANEL * 0x01010101)
    a.label("clear_word")
    a.sw("t3", 0, "t1")
    a.addiu("t2", "t2", -1)
    a.addiu("t1", "t1", 4)
    a.bnez("t2", "clear_word")  # (the Assembler gives every branch a nop delay slot)
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", TILES)
    a.bnez("t0", "clear_tile")
    # ---- primitives ----
    a.la("s0", "prims")
    a.label("prim")
    a.lhu("s1", 0, "s0")
    a.li("t0", 0xFFFF)
    a.beq("s1", "t0", "prims_done")
    a.lh("a0", 2, "s0")
    a.lh("a1", 4, "s0")
    a.lh("a2", 6, "s0")
    a.srl("s4", "s1", 8)  # colour
    a.andi("s1", "s1", 0xFF)  # kind
    a.li("t0", KIND_H)
    a.beq("s1", "t0", "do_h")
    a.li("t0", KIND_V)
    a.beq("s1", "t0", "do_v")
    # DOT: 2x2 above the point
    a.jal_label("to_px")  # a0 = world x -> pixel
    a.move("s2", "v0")
    a.move("a0", "a1")
    a.jal_label("to_py")
    a.addiu("s3", "v0", -2)
    a.jal_label("dot2")
    a.beq("zero", "zero", "next_prim")
    a.label("do_h")  # x0 = a0, x1 = a1, y = a2
    a.move("s1", "a1")
    a.jal_label("to_px")
    a.move("s2", "v0")  # px0
    a.move("a0", "s1")
    a.jal_label("to_px")
    a.move("s1", "v0")  # px1
    a.move("a0", "a2")
    a.jal_label("to_py")
    a.move("s3", "v0")  # py
    a.label("h_loop")
    a.slt("t0", "s1", "s2")
    a.bnez("t0", "next_prim")
    a.move("a0", "s2")
    a.move("a1", "s3")
    a.jal_label("plot")
    a.addiu("s2", "s2", 1)
    a.beq("zero", "zero", "h_loop")
    a.label("do_v")  # x = a0, y0 = a1, y1 = a2
    a.jal_label("to_px")
    a.move("s2", "v0")  # px
    a.move("a0", "a1")
    a.jal_label("to_py")
    a.move("s3", "v0")  # py0
    a.move("a0", "a2")
    a.jal_label("to_py")
    a.move("s1", "v0")  # py1
    a.label("v_loop")
    a.slt("t0", "s1", "s3")
    a.bnez("t0", "next_prim")
    a.move("a0", "s2")
    a.move("a1", "s3")
    a.jal_label("plot")
    a.addiu("s3", "s3", 1)
    a.beq("zero", "zero", "v_loop")
    a.label("next_prim")
    a.addiu("s0", "s0", 8)
    a.beq("zero", "zero", "prim")
    a.label("prims_done")
    # ---- enemies: processes of class 2..4 ----
    a.li("s0", PROCESS_LIST)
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
    # ---- Sub-Zero, border ----
    a.li("s4", PLAYER)
    a.li("s2", CX)
    a.li("s3", CY - 3)
    a.jal_label("dot2")
    a.li("s3", CY - 2)
    a.jal_label("dot2")
    a.li("s4", BORDER)
    a.move("s2", "zero")
    a.label("border_h")
    a.move("a0", "s2")
    a.move("a1", "zero")
    a.jal_label("plot")
    a.move("a0", "s2")
    a.li("a1", MAP_H - 1)
    a.jal_label("plot")
    a.addiu("s2", "s2", 1)
    a.slti("t0", "s2", MAP_W)
    a.bnez("t0", "border_h")
    a.move("s3", "zero")
    a.label("border_v")
    a.move("a0", "zero")
    a.move("a1", "s3")
    a.jal_label("plot")
    a.li("a0", MAP_W - 1)
    a.move("a1", "s3")
    a.jal_label("plot")
    a.addiu("s3", "s3", 1)
    a.slti("t0", "s3", MAP_H)
    a.bnez("t0", "border_v")
    # ---- show the four tiles ----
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
    a.jal(GLYPH_DRAW)
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", TILES)
    a.bnez("t0", "show")
    a.label("out")
    for i, r in enumerate(("s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7")):
        a.lw(r, 0x24 + 4 * i, "sp")
    a.lw("ra", 0x44, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x48)

    # ---- helpers (leaf; s5/s6 = camera, s7 = state) ----
    a.label("to_px")  # v0 = (((a0 - camera x) * MUL) >> SHIFT) + CX
    a.subu("v0", "a0", "s5")
    a.li("t8", ZOOM_MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", ZOOM_SHIFT)
    a.jr_ra()
    a.addiu("v0", "v0", CX)
    a.label("to_py")
    a.subu("v0", "a0", "s6")
    a.li("t8", ZOOM_MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", ZOOM_SHIFT)
    a.jr_ra()
    a.addiu("v0", "v0", CY)
    a.label("dot2")  # 2x2 of colour s4 at (s2, s3); keeps s2/s3; uses t6/t7
    a.move("t7", "ra")
    for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        a.addiu("a0", "s2", dx)
        a.addiu("a1", "s3", dy)
        a.jal_label("plot")
    a.jr("t7")
    a.nop()
    a.label("plot")  # colour s4 at pixel (a0, a1); clipped; uses t0..t5
    a.li("t0", MAP_W)
    a.sltu("t0", "a0", "t0")  # unsigned: a negative pixel is out too
    a.beqz("t0", "plot_out")
    a.li("t0", MAP_H)
    a.sltu("t0", "a1", "t0")
    a.beqz("t0", "plot_out")
    a.li("t2", 1)
    a.slti("t3", "a1", TILE_H)
    a.subu("t3", "t2", "t3")  # 1 = bottom tile
    a.sll("t4", "t3", 2)
    a.addu("t4", "s7", "t4")
    a.lw("t4", 0x18, "t4")  # backing
    a.move("t0", "a0")  # local x
    a.li("t5", TILE_H)
    a.mult("t3", "t5")
    a.mflo("t5")
    a.subu("t5", "a1", "t5")  # local y
    a.sll("t2", "t5", 5)
    a.sll("t5", "t5", 4)
    a.addu("t5", "t2", "t5")  # y * 48
    a.addu("t4", "t4", "t5")
    a.addu("t4", "t4", "t0")
    a.sb("s4", 0, "t4")
    a.label("plot_out")
    a.jr_ra()
    a.nop()

    # ---- data ----
    while a.pc() & 7:
        a.nop()
    a.label("palette")
    pal_words = palette_descriptor()
    for i in range(0, len(pal_words), 4):
        a.raw(int.from_bytes(pal_words[i : i + 4], "big"))
    for _ in range(128):  # the palette routine reads 256 colours from +4: keep it inside the payload
        a.raw(0)
    a.label("state")  # +0 allocated (0 no, 1 yes, 2 failed), +8 ids[4], +0x18 backings[4]
    for _ in range(10):
        a.raw(0)
    a.label("prims")
    for i in range(0, len(prims), 4):
        a.raw(int.from_bytes(prims[i : i + 4].ljust(4, b"\0"), "big"))
    code = a.link()
    return code, dict(a.labels)


def trampoline(entry: int) -> bytes:
    hi_, lo_ = (entry + 0x8000) >> 16 & 0xFFFF, entry & 0xFFFF
    words = [0x3C190000 | hi_, 0x27390000 | lo_, 0x03200008, 0]  # lui t9; addiu t9; jr t9; nop
    return b"".join(w.to_bytes(4, "big") for w in words)


def harness(rom: bytearray) -> None:
    """The fighter proofs' v6 harness with a 16 KiB payload arena (rayden-specials v31's)."""

    v01.guarded(rom, 0x66F64, "2442f420", "2442" + ARENA_LO)
    v01.guarded(rom, 0x66FE0, "27bdffe83c02801b2442f420", "0802686100000000" + "2442" + ARENA_LO)
    v01.guarded(rom, 0x9AD84, "00" * 0x50, (
        "27bdffe83c02801b2442" + ARENA_LO + "afbf00103c04800fac82ecd00c0198e400000000"
        "2404001b3c05801b24a5f4200c01975900000000"
        "3c0880113409270fa509200e8fbf001027bd001803e0000800000000"
    ).ljust(0xA0, "0"))  # fmt: skip
    v01.guarded(rom, 0xA5154, "00" * 8, f"{PAYLOAD_ROM:08x}{PAYLOAD_ROM + PAYLOAD_LIMIT:08x}")
    for off, old in ((0xA6FFC, "0104036b"), (0xA7000, "09470591"), (0xA7004, "11ad0d16"), (0xA700C, "1ccf4e20")):
        v01.guarded(rom, off, old, "270f270f")


def build(clean: bytes) -> tuple[bytes, dict[str, int]]:
    assert hashlib.sha256(clean).hexdigest() == v01.CLEAN_SHA256, "not the clean MKMSZ USA Rev. 0 ROM"
    rom = bytearray(clean)
    v01.proof_base(rom)
    harness(rom)
    payload, labels = emit(primitives(clean))
    assert len(payload) <= PAYLOAD_LIMIT, hex(len(payload))
    assert set(rom[PAYLOAD_ROM : PAYLOAD_ROM + PAYLOAD_LIMIT]) == {0xFF}
    rom[PAYLOAD_ROM : PAYLOAD_ROM + PAYLOAD_LIMIT] = payload + bytes(PAYLOAD_LIMIT - len(payload))
    assert set(rom[TRAMP_ROM : TRAMP_ROM + 16]) == {0}
    rom[TRAMP_ROM : TRAMP_ROM + 16] = trampoline(labels["entry"])
    v01.guarded(rom, HOOK_ROM, f"{STOCK_HOOK:08x}", f"{0x0C000000 | (TRAMP_VA & 0x0FFFFFFF) >> 2:08x}")
    crc1, crc2 = calculate_crc_6102(rom)
    v01.put32(rom, 0x10, crc1)
    v01.put32(rom, 0x14, crc2)
    return bytes(rom), {"payload_len": len(payload), **labels}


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
    print("TEST", "stage select -> Temple: a 48x48 minimap top right with a transparent background, "
          "a bit closer than v01")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
