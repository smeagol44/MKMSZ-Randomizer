"""Minimap proof v11 = production proof A (owner, 2026-11-30): the minimap in a full randomizer
build. Disposable.

The full production randomizer (the CLI's pipeline with the MKT donor: Toasty and the Temple
intro audio) for a seed, plus the v10 minimap, integrated the way production would be (Wiki
``Data-Structures-and-Encodings``, "Minimap production integration"). Nothing of the fighter
proofs' harness: no debug stage select, no file-0x1B payload, no key grant.

* **Reserved RAM.** The texture-storage top ``0x80400000`` exists only in two instructions: the
  slot release ``0x8001C438/3C`` and the slot-table reset ``0x8001CA48/4C`` (``lui 0x8040;
  addiu 0``). Both ``addiu`` become ``-RES``, so the allocator never hands out
  ``[0x80400000 - RES, 0x80400000)``. The minimap lives there at a fixed address and is only
  accessed through KSEG1 (no cached access, so no cache maintenance is needed): magic word, state,
  stage table, palette, code, and a buffer for the current stage's map record.
* **Resident part.** 21 words in the BOX indicator region's spare bytes (``0x800AEE34``, ROM
  ``0xAFA34``; zeros owned by the randomizer after style B; orphaned legal text in a "Randomizer
  off" build, since boot branding repoints all 13 legal strings). It makes the displaced
  ``jal 0x8001EAE4``, copies the code blob from ROM (``0x80001530``) when the magic word is
  missing, and calls the code.
* **Hook.** ``0x8005CBC4`` (ROM ``0x5D7C4``): a quad set-up call that runs on every drawn pass of
  the bar process and has no production owner.
* **Each pass.** On a stage change the stage's map record is copied in from ROM. The two 48x24
  tiles are checked (record ``+0x08`` 48, ``+0x0A`` 24, ``+0x0E`` set, backing unchanged) and
  allocated again if not, so slot resets and bulk releases (death, stage entry) are handled
  without the v04 stubs. Pickups: the plan's keys and crystals green, the rest yellow; a pickup
  whose live record (``0x802ECE30`` + its offset in the stage overlay) has ``+0x2C`` set is not
  drawn.
* **Readout (proof only).** Under the map: the smallest free texture storage seen in this stage,
  in KiB (top ``0x800BF2FC`` minus floor ``0x801AE478``).

Usage::

    python3 MKMSZR_build_minimap_proof_v11.py CLEAN.z64 MKT.z64 -o OUT.z64 [--seed S] [--fighter F]
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mkmszr.checksum import calculate_crc_6102
from mkmszr.config import RandomizerConfig
from mkmszr.data import pickups as pickup_data
from mkmszr.fighter_import.mips import Assembler

_spec = importlib.util.spec_from_file_location("minimap_v10", HERE / "MKMSZR_build_minimap_proof_v10.py")
assert _spec and _spec.loader
v10 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v10)
v07 = v10.v07
v06, v02 = v07.v06, v07.v02

# ---- sites -------------------------------------------------------------------
RELEASE_TOP_ROM = 0x1D03C  # 0x8001C43C addiu t0, t0, 0 (after lui t0, 0x8040)
RESET_TOP_ROM = 0x1D64C  # 0x8001CA4C addiu v0, v0, 0 (after lui v0, 0x8040)
HOOK_ROM = 0x5D7C4  # 0x8005CBC4 jal 0x8001EAE4
RESIDENT_ROM, RESIDENT_VA, RESIDENT_ROOM = 0xAFA34, 0x800AEE34, 0x58
QUAD_SETUP, ALLOC, RELEASE, ROM_COPY = 0x8001EAE4, 0x8001C2B4, 0x8001C424, 0x80001530
TEXT_DRAW, WHITE_FONT = 0x80073E74, 0x800B1E20
SLOT_RECORDS, SLOT_BACKING = 0x802E83F0, 0x800ED940
STORAGE_TOP, STORAGE_FLOOR = 0x800BF2FC, 0x801AE478
OVERLAY_BASE = 0x802ECE30
PACK_ROM = 0x01F00000  # generated-output tail, 64 KiB aligned (lui only); must be 0xFF
MAGIC = 0x4D4D0000  # "MM" (lui only)
TOP = 0x80400000

# ---- reserved block layout (offsets from its base) ----------------------------
STATE_OFF = 0x10  # +0 allocated, +4 loaded stage + 1, +8/+C ids, +18/+1C backings, +20 record,
# +24 smallest free storage, +28 text (8 bytes)
TABLE_OFF = 0x40  # 10 x (ROM offset, size)
PALETTE_OFF = 0x90
CODE_OFF = 0xC0
ITEM_SIZE = 16  # x, y (words), colour, pad (halfwords), live record VA

ROOM, SHAFT, LINE, ROPE, ITEM, KEY, PLAYER, ENEMY, BORDER = (
    v07.ROOM, v07.SHAFT, v07.LINE, v07.ROPE, v07.ITEM, v07.KEY, v07.PLAYER, v07.ENEMY, v07.BORDER
)  # fmt: skip
WIN, CX, CY = v07.WIN, v07.CX, v07.CY
TILE_W, TILE_H, TILES = v07.TILE_W, v07.TILE_H, v07.TILES
MUL, SHIFT = v07.MUL, v07.SHIFT
SCREEN_X, SCREEN_Y = v06.SCREEN_X, v06.SCREEN_Y


# ---------------------------------------------------------------- stage records
def overlay_start(rom: bytes, rom_base: int) -> int:
    from mkmszr.data.addresses import FILE_TABLE_ENTRY_SIZE, FILE_TABLE_ROM

    for fid in range(0x9B, 0xA3):  # the stage overlays (raw, loaded at 0x802ECE30)
        s, e, flag = struct.unpack_from(">III", rom, FILE_TABLE_ROM + fid * FILE_TABLE_ENTRY_SIZE)
        if s <= rom_base < e and flag == 0:
            return s
    raise ValueError(f"no stage overlay holds record 0x{rom_base:X}")


def stage_items(rom: bytes, stage: int, fid: int, keys_at: set[int]) -> list[tuple[int, int, int, int]]:
    """(x, y, colour, live record VA) per ordinary pickup, at the map's positions (v08 crystals,
    v10 Earth room)."""

    spec = next(v for v in vars(pickup_data).values() if isinstance(v, pickup_data.StagePickupSpec) and v.stage_id == stage)
    out = []
    for i, ((x, y, _c), rec) in enumerate(zip(v07.stage_pickups(rom, stage), spec.records, strict=True)):
        x, y = v07.relocated(fid, x, y)
        live = OVERLAY_BASE + rec.rom_base - overlay_start(rom, rec.rom_base)
        out.append((x, y, KEY if i in keys_at else ITEM, live))
    return out


def record(clean: bytes, name: str, stage: int, fid: int, style: str, items) -> tuple[bytes, bytes]:
    """v07's record (v10 rules) with the item list replaced by :func:`stage_items` entries."""

    rec, image = v07.stage_record(clean, name, stage, fid, style, ())
    ox, oy, w, h, _items_at, table_at, _keys_at = struct.unpack_from(">iiHHHHH", rec, 0)
    region = rec[0x14:0x2C]
    offsets = struct.unpack_from(f">{h}H", rec, table_at)
    runs = rec[offsets[0] : max(offsets) + 64]
    rows = [rec[o : (offsets[i + 1] if i + 1 < h else len(rec))] for i, o in enumerate(offsets)]
    del runs
    blob = b"".join(struct.pack(">iihhI", x, y, c, 0, va) for x, y, c, va in items) + bytes(ITEM_SIZE)
    head = 0x2C
    new_items = head
    new_table = new_items + len(blob)
    runs_at = new_table + 2 * h
    out_offsets, out_runs = [], bytearray()
    for r in rows:
        out_offsets.append(runs_at + len(out_runs))
        out_runs += r
    out = bytearray(struct.pack(">iiHHHHH", ox, oy, w, h, new_items, new_table, 0)).ljust(0x14, b"\0") + region
    out += blob + b"".join(struct.pack(">H", o) for o in out_offsets) + out_runs
    while len(out) & 7:
        out.append(0)
    # the decoded map must be unchanged
    got = bytearray()
    for i in range(h):
        row, p = bytearray(), out_offsets[i]
        while len(row) < w:
            b = out[p]
            row += bytes([b & 15]) * ((b >> 4) + 1)
            p += 1
        got += row
    assert bytes(got) == image
    return bytes(out), image


# ---------------------------------------------------------------- code
def emit(base_k1: int, rec_k0: int, records: dict[int, tuple[int, int]]) -> tuple[bytes, dict[str, int]]:
    """The reserved block from +0 to the end of the code; ``records``: stage -> (ROM, size)."""

    a = Assembler(base_k1, cached_calls=True)
    rec_k1 = rec_k0 | 0x20000000
    a.raw(MAGIC)
    while a.pc() - base_k1 < STATE_OFF:
        a.raw(0)
    a.label("state")
    while a.pc() - base_k1 < TABLE_OFF:
        a.raw(0)
    for stage in range(10):
        rom, size = records.get(stage, (0, 0))
        a.raw(rom)
        a.raw(size)
    while a.pc() - base_k1 < PALETTE_OFF:
        a.raw(0)
    a.label("palette")
    words = v06.palette_descriptor()
    for i in range(0, len(words), 4):
        a.raw(int.from_bytes(words[i : i + 4], "big"))
    while a.pc() - base_k1 < CODE_OFF:
        a.raw(0)

    saved = ("s0", "s1", "s2", "s3", "s4", "s5", "s6", "s7")
    a.label("entry")
    a.addiu("sp", "sp", -0x48)
    a.sw("ra", 0x44, "sp")
    for i, r in enumerate(saved):
        a.sw(r, 0x24 + 4 * i, "sp")
    a.la("s7", "state")
    # ---- this stage's map record (copied in on a stage change) ----
    a.li("t0", v02.CURRENT_STAGE)
    a.lw("s0", 0, "t0")
    a.li("t1", 10)
    a.sltu("t1", "s0", "t1")
    a.beqz("t1", "out")
    a.sll("t1", "s0", 3)
    a.la("t2", "stages")
    a.addu("s1", "t2", "t1")  # s1 = (ROM, size)
    a.lw("t2", 4, "s1")
    a.beqz("t2", "out")
    a.lw("t3", 4, "s7")
    a.addiu("s0", "s0", 1)
    a.beq("t3", "s0", "record_ready")
    a.lw("a0", 0, "s1")
    a.li("a1", rec_k0)
    a.lw("a2", 4, "s1")
    a.li("a3", 2)
    a.jal(ROM_COPY)
    a.sw("s0", 4, "s7")
    a.li("t0", rec_k1)
    a.sw("t0", 0x20, "s7")
    a.li("t0", 0x7FFFFFFF)
    a.sw("t0", 0x24, "s7")
    a.label("record_ready")
    # ---- the tiles: still ours? else allocate both again ----
    a.lw("t0", 0, "s7")
    a.li("t1", 1)
    a.bne("t0", "t1", "allocate")
    for i in range(TILES):
        a.lw("t0", 8 + 4 * i, "s7")  # id
        a.sll("t1", "t0", 4)
        a.li("t2", SLOT_RECORDS)
        a.addu("t1", "t1", "t2")
        a.lhu("t2", 8, "t1")
        a.li("t3", TILE_W)
        a.bne("t2", "t3", "allocate")
        a.lhu("t2", 0xA, "t1")
        a.li("t3", TILE_H)
        a.bne("t2", "t3", "allocate")
        a.lh("t2", 0xE, "t1")
        a.beqz("t2", "allocate")
        a.sll("t1", "t0", 2)
        a.li("t2", SLOT_BACKING)
        a.addu("t1", "t1", "t2")
        a.lw("t1", 0, "t1")
        a.lui("t2", 0x2000)
        a.or_("t1", "t1", "t2")
        a.lw("t2", 0x18 + 4 * i, "s7")
        a.bne("t1", "t2", "allocate")
    a.beq("zero", "zero", "tiles_ready")
    a.label("allocate")
    a.sw("zero", 0, "s7")
    a.move("s2", "zero")
    a.label("alloc")
    a.li("a0", TILE_W)
    a.li("a1", TILE_H)
    a.jal(ALLOC)
    a.bltz("v0", "alloc_failed")
    a.sll("t0", "s2", 2)
    a.addu("t0", "s7", "t0")
    a.sw("v0", 8, "t0")
    a.sll("t1", "v0", 4)
    a.li("t2", SLOT_RECORDS)
    a.addu("t1", "t1", "t2")
    a.li("t3", TILE_W)
    a.sh("t3", 8, "t1")
    a.sll("t1", "v0", 2)
    a.li("t2", SLOT_BACKING)
    a.addu("t1", "t1", "t2")
    a.lw("t1", 0, "t1")
    a.lui("t2", 0x2000)
    a.or_("t1", "t1", "t2")
    a.sw("t1", 0x18, "t0")
    a.addiu("s2", "s2", 1)
    a.slti("t0", "s2", TILES)
    a.bnez("t0", "alloc")
    a.li("t0", 1)
    a.sw("t0", 0, "s7")
    a.beq("zero", "zero", "tiles_ready")
    a.label("alloc_failed")
    a.beqz("s2", "out")  # the first failed: nothing to give back
    a.lw("a0", 8, "s7")  # the second failed: release the first
    a.jal(RELEASE)
    a.beq("zero", "zero", "out")
    a.label("tiles_ready")
    # ---- the smallest free texture storage seen in this stage (proof readout) ----
    a.li("t0", STORAGE_TOP)
    a.lw("t0", 0, "t0")
    a.li("t1", STORAGE_FLOOR)
    a.lw("t1", 0, "t1")
    a.subu("t0", "t0", "t1")
    a.lw("t1", 0x24, "s7")
    a.slt("t2", "t0", "t1")
    a.beqz("t2", "kept")
    a.sw("t0", 0x24, "s7")
    a.label("kept")
    # ---- window origin ----
    a.li("t0", v02.PLAYER_ACTOR)
    a.lw("t0", 0, "t0")
    a.beqz("t0", "out")
    a.lw("a0", 0x2C, "t0")
    a.lw("s1", 0x30, "t0")
    a.move("s5", "zero")
    a.move("s6", "zero")
    a.sra("a0", "a0", 8)
    a.sra("a1", "s1", 8)
    a.jal_label("xform")
    a.sll("s1", "a1", 8)
    a.jal_label("to_px")
    a.addiu("s5", "v0", -CX)
    a.sra("a0", "s1", 8)
    a.jal_label("to_py")
    a.addiu("s6", "v0", -CY)
    # ---- copy the window, decoding the runs (v07) ----
    a.move("s0", "zero")
    a.label("row")
    a.slti("t0", "s0", TILE_H)
    a.li("t1", 1)
    a.subu("t0", "t1", "t0")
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
    a.addu("s2", "s2", "t1")
    a.lw("t8", 0x20, "s7")
    a.lhu("a2", 8, "t8")
    a.lhu("t4", 0xA, "t8")
    a.addu("t3", "s6", "s0")
    a.sltu("s4", "t3", "t4")
    a.beqz("s4", "row_ready")
    a.lhu("t4", 0xE, "t8")
    a.addu("t4", "t8", "t4")
    a.sll("t3", "t3", 1)
    a.addu("t4", "t4", "t3")
    a.lhu("t4", 0, "t4")
    a.addu("s3", "t8", "t4")
    a.label("row_ready")
    a.move("a0", "zero")
    a.move("a1", "zero")
    a.move("s1", "zero")
    a.label("quad")
    a.move("t9", "zero")
    for k in range(4):
        a.addu("t5", "s5", "s1")
        a.addiu("s1", "s1", 1)
        a.sltu("t6", "t5", "a2")
        a.and_("t6", "t6", "s4")
        a.move("t7", "zero")
        a.beqz("t6", f"pixel{k}")
        a.label(f"seek{k}")
        a.slt("t6", "t5", "a0")
        a.bnez("t6", f"have{k}")
        a.lb("t6", 0, "s3")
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
    # ---- ropes (live table C, active ones) ----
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
    a.lw("a1", 4, "s3")
    a.jal_label("xform")
    a.move("s2", "a1")
    a.jal_label("to_px")
    a.move("s1", "v0")
    a.lw("t0", 0xC, "s3")
    a.addiu("t0", "t0", -1)
    a.sll("t0", "t0", 3)
    a.addu("t0", "s3", "t0")
    a.lh("s4", 0x3A, "t0")
    a.move("a0", "s2")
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
    a.slti("t0", "t0", LINE)
    a.beqz("t0", "rope_px")
    a.li("t0", ROPE)
    a.sb("t0", 0, "v0")
    a.beq("zero", "zero", "rope_px")
    a.label("ropes_done")
    # ---- pickups not yet collected ----
    a.lw("t8", 0x20, "s7")
    a.lhu("s0", 0xC, "t8")
    a.addu("s0", "t8", "s0")
    a.label("item")
    a.lh("s4", 8, "s0")
    a.beqz("s4", "items_done")
    a.lw("t0", 12, "s0")  # the live record
    a.lw("t0", 0x2C, "t0")
    a.bnez("t0", "item_next")  # collected
    a.lw("a0", 0, "s0")
    a.jal_label("to_px")
    a.move("s2", "v0")
    a.lw("a0", 4, "s0")
    a.jal_label("to_py")
    a.addiu("s3", "v0", -2)
    a.jal_label("dot2")
    a.label("item_next")
    a.addiu("s0", "s0", ITEM_SIZE)
    a.beq("zero", "zero", "item")
    a.label("items_done")
    # ---- enemies ----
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
    a.li("a2", SCREEN_X)
    a.li("t2", TILE_H)
    a.mult("s0", "t2")
    a.mflo("a3")
    a.addiu("a3", "a3", SCREEN_Y)
    a.jal(v02.GLYPH_DRAW)
    a.addiu("s0", "s0", 1)
    a.slti("t0", "s0", TILES)
    a.bnez("t0", "show")
    # ---- readout: smallest free storage in KiB, three digits ----
    a.lw("t0", 0x24, "s7")
    a.sra("t0", "t0", 10)
    a.bgez("t0", "readout_positive")
    a.move("t0", "zero")
    a.label("readout_positive")
    a.li("t1", 999)
    a.slt("t2", "t1", "t0")
    a.beqz("t2", "readout_clamped")
    a.move("t0", "t1")
    a.label("readout_clamped")
    for k, div in enumerate((100, 10, 1)):
        a.li("t1", div)
        a.div("t0", "t1")
        a.mflo("t2")
        a.mfhi("t0")
        a.addiu("t2", "t2", ord("0"))
        a.sb("t2", 0x28 + k, "s7")
    a.li("t2", ord("K"))
    a.sb("t2", 0x2B, "s7")
    a.sb("zero", 0x2C, "s7")
    a.li("t0", WHITE_FONT)
    a.sw("t0", 0x10, "sp")
    a.addiu("a0", "s7", 0x28)
    a.li("a1", SCREEN_X + 8)
    a.li("a2", SCREEN_Y + WIN + 2)
    a.li("a3", 2)
    a.jal(TEXT_DRAW)
    a.label("out")
    for i, r in enumerate(saved):
        a.lw(r, 0x24 + 4 * i, "sp")
    a.lw("ra", 0x44, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x48)

    # ---- helpers (v07/v10) ----
    a.label("to_px")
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
    a.label("addr")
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
    a.label("xform")  # (a0, a1) world -> moved inside the record's region; t8/t9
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
    a.labels["stages"] = base_k1 + TABLE_OFF
    while a.pc() & 7:
        a.nop()
    code = a.link()
    return code, dict(a.labels)


def resident(res: int, blob_size: int, entry_k1: int) -> bytes:
    """21 words at ``0x800AEE34``: the displaced call, a one-time copy of the blob, the call."""

    def i(op, rs, rt, imm):
        return (op << 26) | (rs << 21) | (rt << 16) | (imm & 0xFFFF)

    sp, ra, t0, t1, t2, t9, a0, a1, a2, a3, zero = 29, 31, 8, 9, 10, 25, 4, 5, 6, 7, 0
    assert PACK_ROM & 0xFFFF == 0 and MAGIC & 0xFFFF == 0 and blob_size < 0x8000
    lo = (entry_k1 - 0xA0400000) & 0xFFFF
    words = [
        i(0x09, sp, sp, -0x18),  # addiu sp, sp, -0x18
        i(0x2B, sp, ra, 0x14),  # sw ra, 0x14(sp)
        0x0C000000 | (QUAD_SETUP & 0x0FFFFFFF) >> 2,  # jal 0x8001EAE4 (a0 as the caller set it)
        0,
        i(0x0F, zero, t0, 0xA040),  # lui t0, 0xA040
        i(0x23, t0, t1, -res),  # lw t1, -RES(t0): the magic word
        i(0x0F, zero, t2, MAGIC >> 16),  # lui t2, MAGIC
        0,  # beq t1, t2, run (filled below)
        i(0x0F, zero, a1, 0x8040),  # (delay) lui a1, 0x8040
        i(0x0F, zero, a0, PACK_ROM >> 16),  # lui a0, PACK
        i(0x09, a1, a1, -res),  # addiu a1, a1, -RES
        i(0x0D, zero, a2, blob_size),  # ori a2, zero, size
        0x0C000000 | (ROM_COPY & 0x0FFFFFFF) >> 2,  # jal 0x80001530
        i(0x09, zero, a3, 2),  # (delay) addiu a3, zero, 2
        i(0x0F, zero, t9, 0xA040),  # run: lui t9, 0xA040
        i(0x09, t9, t9, lo),  # addiu t9, t9, entry
        (t9 << 21) | (ra << 11) | 0x09,  # jalr t9
        0,
        i(0x23, sp, ra, 0x14),  # lw ra, 0x14(sp)
        (ra << 21) | 0x08,  # jr ra
        i(0x09, sp, sp, 0x18),  # (delay) addiu sp, sp, 0x18
    ]
    words[7] = i(0x04, t1, t2, 14 - 8)  # beq t1, t2, +6 -> word 14
    assert entry_k1 == ((0xA0400000 + ((lo ^ 0x8000) - 0x8000)) & 0xFFFFFFFF)
    out = b"".join(w.to_bytes(4, "big") for w in words)
    assert len(out) <= RESIDENT_ROOM
    return out


def addiu_word(rt: int, imm: int) -> int:
    return (0x09 << 26) | (rt << 21) | (rt << 16) | (imm & 0xFFFF)


# ---------------------------------------------------------------- build
def production_rom(clean: bytes, mkt: bytes, seed: str, fighter: str) -> tuple[bytes, object]:
    from mkmszr.donors import extract_temple_intro_audio_assets, extract_toasty_assets
    from mkmszr.patcher import _build_production_global_plan, patch_bytes, resolve_required_powers

    config = RandomizerConfig(seed=seed, fighter=fighter)
    count, xp = resolve_required_powers(config.required_powers_mode, config.custom_required_powers, seed)
    plan, _run = _build_production_global_plan(config, required_count=count, required_xp=xp)
    result = patch_bytes(
        clean,
        config,
        toasty_assets=extract_toasty_assets(mkt),
        temple_intro_audio_assets=extract_temple_intro_audio_assets(mkt),
        fighter_donor=mkt if fighter != "sub-zero" else None,
    )
    return result.data, plan


def key_destinations(plan) -> dict[int, set[int]]:
    tokens = {r.progression_token for v in vars(pickup_data).values() if isinstance(v, pickup_data.StagePickupSpec) for r in v.records if r.progression_token}
    out: dict[int, set[int]] = {}
    for a in plan.assignments:
        if a.item_key in tokens:
            out.setdefault(a.stage_id, set()).add(a.destination_index)
    return out


def build(clean: bytes, mkt: bytes, seed: str, fighter: str = "sub-zero") -> tuple[bytes, dict]:
    base, plan = production_rom(clean, mkt, seed, fighter)
    rom = bytearray(base)
    keys = key_destinations(plan)
    records, images = {}, {}
    for name, stage, fid, style, _keys in v07.STAGES:
        items = stage_items(clean, stage, fid, keys.get(stage, set()))
        records[stage], images[name] = record(clean, name, stage, fid, style, items)
    largest = max(len(r) for r in records.values())

    # layout: pass 1 with a provisional base for the code size, pass 2 at the final base
    code, _ = emit(0xA03F0000, 0x803F8000, {s: (0, len(r)) for s, r in records.items()})
    rec_off = (len(code) + 0xF) & ~0xF
    res = (rec_off + largest + 0xFF) & ~0xFF
    base_k0 = TOP - res
    pack, rec_roms = bytearray(), {}
    pack_records = bytearray()
    at = PACK_ROM + ((rec_off + 7) & ~7)
    for stage, r in records.items():
        rec_roms[stage] = (at + len(pack_records), len(r))
        pack_records += r
    code, labels = emit(base_k0 | 0x20000000, base_k0 + rec_off, rec_roms)
    assert len(code) <= rec_off
    pack = code.ljust((rec_off + 7) & ~7, b"\0") + pack_records
    assert set(rom[PACK_ROM : PACK_ROM + len(pack)]) == {0xFF}, "pack ROM not free"
    rom[PACK_ROM : PACK_ROM + len(pack)] = pack

    def guarded(off: int, old: bytes, new: bytes) -> None:
        assert bytes(rom[off : off + len(old)]) == old, (hex(off), rom[off : off + len(old)].hex())
        rom[off : off + len(new)] = new

    guarded(RELEASE_TOP_ROM, bytes.fromhex("25080000"), addiu_word(8, -res).to_bytes(4, "big"))
    guarded(RESET_TOP_ROM, bytes.fromhex("24420000"), addiu_word(2, -res).to_bytes(4, "big"))
    guarded(HOOK_ROM, bytes.fromhex("0c007ab9"), (0x0C000000 | (RESIDENT_VA & 0x0FFFFFFF) >> 2).to_bytes(4, "big"))
    stub = resident(res, len(code), labels["entry"])
    guarded(RESIDENT_ROM, bytes(len(stub)), stub)
    crc1, crc2 = calculate_crc_6102(rom)
    rom[0x10:0x14] = crc1.to_bytes(4, "big")
    rom[0x14:0x18] = crc2.to_bytes(4, "big")
    info = {
        "base_sha256": hashlib.sha256(base).hexdigest(),
        "res": res,
        "code": len(code),
        "rec_off": rec_off,
        "largest": largest,
        "records": records,
        "images": images,
        "labels": labels,
        "rec_roms": rec_roms,
        "base_k0": base_k0,
        "stub": stub,
        "keys": keys,
        "crc": (crc1, crc2),
    }
    return bytes(rom), info


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clean", type=Path)
    parser.add_argument("mkt", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--seed", default="MINIMAP-A1")
    parser.add_argument("--fighter", default="sub-zero")
    args = parser.parse_args()
    rom, info = build(args.clean.read_bytes(), args.mkt.read_bytes(), args.seed, args.fighter)
    args.output.write_bytes(rom)
    print("OUT", args.output)
    print("BASE SHA256", info["base_sha256"])
    print("SHA256", hashlib.sha256(rom).hexdigest())
    print("CRC1/CRC2 {:08X} / {:08X}".format(*info["crc"]))
    print(f"RESERVED 0x{info['res']:X} at 0x{info['base_k0']:08X}; code 0x{info['code']:X}; largest record 0x{info['largest']:X}")
    print("TEST", "any stage: the minimap top right; collected pickups vanish; keys green; the number under the map is "
          "the smallest free texture storage in this stage (KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
