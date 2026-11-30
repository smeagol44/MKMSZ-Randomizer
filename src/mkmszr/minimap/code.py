"""The minimap's MIPS: the reserved-block code and the 22-word resident part.

Port of runtime-confirmed production proofs A/B (``MKMSZR_build_minimap_proof_v11/v12``; Wiki
``Data-Structures-and-Encodings``, "Minimap production integration"), without the proofs'
free-storage readout. Each drawn pass of the bar process:

1. the resident part (``0x800AEE34``) makes the displaced ``jal 0x8001EAE4``, copies the code from
   ROM into the reserved block at the top of RAM when the block's first word is not this build's
   magic word, and calls the code;
2. the code copies the current stage's map record in from ROM on a stage change, checks its two
   48x24 texture tiles are still its own (allocating them again if not), decodes the 48x48 window
   around the player, draws active ropes, uncollected pickups (keys green), enemies, the player
   and the gold border, and shows the tiles.

The block is only accessed through KSEG1 (no cache maintenance).
"""

from __future__ import annotations

from ..fighter_import.mips import Assembler
from . import render

# ---- stock addresses -------------------------------------------------------------------------
QUAD_SETUP = 0x8001EAE4  # the bar process's quad set-up (the hooked call)
ALLOC, RELEASE = 0x8001C2B4, 0x8001C424  # texture slot (w, h) -> id or -1; release id
ROM_COPY = 0x80001530  # (rom, dest, size, 2): synchronous, game thread
GLYPH_DRAW = 0x80073CEC  # (palette descriptor, texture id, x, y; 0x10(sp) = 0)
SLOT_RECORDS, SLOT_BACKING = 0x802E83F0, 0x800ED940  # 16 / 4 bytes per texture id
CURRENT_STAGE = 0x8009A910
PLAYER_ACTOR = 0x802E73DC
PROCESS_LIST = 0x80111EAC
ROPE_TABLE_PTR, ROPE_COUNT = 0x80111FF0, 0x80291C04
ROPE_STATE, ROPE_STRIDE = 0x80111530, 0xB8  # + i * 0xB8; +0x12 = active halfword
TOP = 0x80400000  # the top of 4 MiB RDRAM (the texture storage top)
RESIDENT_VA, RESIDENT_ROOM = 0x800AEE34, 0x58

# ---- window ----------------------------------------------------------------------------------
TILE_W, TILE_H, TILES = 48, 24, 2
WIN = 48
CX, CY = 24, 28  # the player's feet in the window
SCREEN_X, SCREEN_Y = 320 - WIN - 12, 28  # owner (2026-11-30): just under the health bars

# ---- reserved block layout (offsets from its base) -------------------------------------------
STATE_OFF = 0x10  # +0 allocated, +4 loaded stage + 1, +8/+C ids, +18/+1C backings, +20 record
TABLE_OFF = 0x40  # 10 x (ROM offset, size)
PALETTE_OFF = 0x90
CODE_OFF = 0xC0
STAGE_SLOTS = 10


def emit(base_k1: int, rec_k0: int, records: dict[int, tuple[int, int]], magic: int) -> tuple[bytes, dict[str, int]]:
    """The reserved block from +0 to the end of the code; ``records``: stage -> (ROM, size)."""

    a = Assembler(base_k1, cached_calls=True)
    rec_k1 = rec_k0 | 0x20000000
    a.raw(magic)
    while a.pc() - base_k1 < STATE_OFF:
        a.raw(0)
    a.label("state")
    while a.pc() - base_k1 < TABLE_OFF:
        a.raw(0)
    for stage in range(STAGE_SLOTS):
        rom, size = records.get(stage, (0, 0))
        a.raw(rom)
        a.raw(size)
    while a.pc() - base_k1 < PALETTE_OFF:
        a.raw(0)
    a.label("palette")
    words = render.palette_descriptor()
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
    a.li("t0", CURRENT_STAGE)
    a.lw("s0", 0, "t0")
    a.li("t1", STAGE_SLOTS)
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
    # ---- window origin ----
    a.li("t0", PLAYER_ACTOR)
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
    # ---- copy the window, decoding the runs ----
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
    a.slti("t0", "t0", render.LINE)
    a.beqz("t0", "rope_px")
    a.li("t0", render.ROPE)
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
    a.addiu("s0", "s0", render.ITEM_SIZE)
    a.beq("zero", "zero", "item")
    a.label("items_done")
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
    a.sra("a1", "s1", 8)
    a.jal_label("xform")
    a.sll("s1", "a1", 8)
    a.jal_label("to_px")
    a.move("s2", "v0")
    a.sra("a0", "s1", 8)
    a.jal_label("to_py")
    a.addiu("s3", "v0", -2)
    a.li("s4", render.ENEMY)
    a.jal_label("dot2")
    a.beq("zero", "zero", "enemy")
    a.label("enemies_done")
    # ---- the player, border ----
    a.li("s4", render.PLAYER)
    a.li("s2", CX)
    a.li("s3", CY - 3)
    a.jal_label("dot2")
    a.li("s3", CY - 2)
    a.jal_label("dot2")
    a.li("s4", render.BORDER)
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
    a.jal(GLYPH_DRAW)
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
    a.li("t8", render.MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", render.SHIFT)
    a.jr_ra()
    a.subu("v0", "v0", "s5")
    a.label("to_py")
    a.lw("t8", 0x20, "s7")
    a.lw("t8", 4, "t8")
    a.subu("v0", "a0", "t8")
    a.li("t8", render.MUL)
    a.mult("v0", "t8")
    a.mflo("v0")
    a.sra("v0", "v0", render.SHIFT)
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
    a.label("addr")  # v0 = texel address of window pixel (a0, a1), or 0 outside; t0..t5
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
    return a.link(), dict(a.labels)


def _i(op: int, rs: int, rt: int, imm: int) -> int:
    return (op << 26) | (rs << 21) | (rt << 16) | (imm & 0xFFFF)


def jal_word(target: int) -> int:
    return 0x0C000000 | (target & 0x0FFFFFFF) >> 2


def resident(res: int, blob_size: int, entry_k1: int, pack_rom: int, magic: int) -> bytes:
    """22 words at ``0x800AEE34``: the displaced call, a one-time copy of the blob, the call."""

    sp, ra, t0, t1, t2, t9, a0, a1, a2, a3, zero = 29, 31, 8, 9, 10, 25, 4, 5, 6, 7, 0
    if pack_rom & 0xFFFF or not 0 < blob_size < 0x8000 or not 0 < res < 0x8000:
        raise ValueError("pack ROM must be 64 KiB aligned; blob and reservation under 32 KiB")
    lo = (entry_k1 - 0xA0400000) & 0xFFFF
    if entry_k1 != (0xA0400000 + ((lo ^ 0x8000) - 0x8000)) & 0xFFFFFFFF:
        raise ValueError("entry out of reach of the block")
    words = [
        _i(0x09, sp, sp, -0x18),  # addiu sp, sp, -0x18
        _i(0x2B, sp, ra, 0x14),  # sw ra, 0x14(sp)
        jal_word(QUAD_SETUP),  # jal 0x8001EAE4 (a0 as the caller set it)
        0,
        _i(0x0F, zero, t0, 0xA040),  # lui t0, 0xA040
        _i(0x23, t0, t1, -res),  # lw t1, -RES(t0): the block's first word
        _i(0x0F, zero, t2, magic >> 16),  # lui t2, magic hi
        _i(0x0D, t2, t2, magic),  # ori t2, t2, magic lo
        0,  # beq t1, t2, run (filled below)
        _i(0x0F, zero, a1, 0x8040),  # (delay) lui a1, 0x8040
        _i(0x0F, zero, a0, pack_rom >> 16),  # lui a0, pack
        _i(0x09, a1, a1, -res),  # addiu a1, a1, -RES
        _i(0x0D, zero, a2, blob_size),  # ori a2, zero, size
        jal_word(ROM_COPY),  # jal 0x80001530
        _i(0x09, zero, a3, 2),  # (delay) addiu a3, zero, 2
        _i(0x0F, zero, t9, 0xA040),  # run: lui t9, 0xA040
        _i(0x09, t9, t9, lo),  # addiu t9, t9, entry
        (t9 << 21) | (ra << 11) | 0x09,  # jalr t9
        0,
        _i(0x23, sp, ra, 0x14),  # lw ra, 0x14(sp)
        (ra << 21) | 0x08,  # jr ra
        _i(0x09, sp, sp, 0x18),  # (delay) addiu sp, sp, 0x18
    ]
    words[8] = _i(0x04, t1, t2, 15 - 9)  # beq t1, t2, run (word 15)
    out = b"".join(w.to_bytes(4, "big") for w in words)
    if len(out) > RESIDENT_ROOM:
        raise ValueError("resident part does not fit")
    return out


def addiu_word(rt: int, imm: int) -> int:
    return (0x09 << 26) | (rt << 21) | (rt << 16) | (imm & 0xFFFF)
