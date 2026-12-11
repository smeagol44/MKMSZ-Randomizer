"""World-scenery culling proof v01 (Bridge lag, owner report 2026-12-11). Disposable.

Bridge lags in the clean game, worst just after the first grunt and on the platform below.
Static cause (Wiki ``Stage-Catalog-Bridge#scenery-workload-and-the-start-slowdown-2026-12-11``):
the stage scenery is a 3D model (file ``0x28``) drawn by ``0x80019C24``. For the camera's
cell of a spatial tree it walks a precomputed object list and, for **every** listed object,
transforms all its vertices on the CPU in single-precision float with a divide per vertex
(``0x8001A3B0``), then tests every face against the screen (``0x8001ACF4``). There is no
per-object off-screen test. Bridge's tree is coarse (256 cells, 2125 world units wide), and
its start cells list the most geometry of any stage (up to 112 objects, 4411 vertices,
3201 faces; other stages' worst cells hold about 1700-3000 vertices).

This proof adds the missing per-object test. Before an object instance is transformed, the
payload bounds the object by a sphere around its local origin (radius = farthest vertex,
computed once per object and cached) and tests the sphere, through the instance's own
camera-space matrix, against the four screen-edge planes the face test uses (+-160 x,
+-120 y at the current focal length, 4 px margin). Only an object that lies wholly in front
of the camera (z >= 1 everywhere, so the stock depth clamp never applies) and wholly past one
screen edge is skipped; every face of such an object would be rejected by the stock face test
anyway, so nothing visible should change. Skipped: the two special mesh actors
(``*0x802C1900``, ``*0x802C19C8``), objects with flag ``+0x38 & 0x100`` (other emitter) and
animated objects (``+0x3A > 0``).

* hook: ``0x8001A144`` (``lui v0,0x800A; lw v0,-0x56DC(v0)``, the stock draw gate read)
  becomes ``jal`` payload + ``nop``; the payload reads the gate first and returns it when set,
  then returns 1 to skip the instance or 0 to draw it (stock ``bnez v0`` at ``0x8001A14C``);
* transport: file ``0x1B`` (``0x1C00`` bytes: code, then an uncached radius table) loaded
  to ``0x801AF420`` at every arena hard reset (``0x800663E0`` -> stub ``0x8009A184``); arena
  floor ``0x801AF420`` -> ``0x801B1020`` (7 KiB, inside the 16 KiB envelope production
  already reserves). Code runs cached (byte-identical on every load); the table and its
  header are used only through the KSEG1 alias, and the header (vertex-array and count table
  pointers) clears the table when the scene changes;
* convenience: the debug stage select on the title's A route and the boot skip of the
  earlier proofs (``proof_base``); no EXP change.

``--control`` builds the same ROM with the cull disabled (the payload returns the stock gate
only), so the owner can compare like for like.

Usage::

    python3 MKMSZR_build_world-cull_proof_v01.py CLEAN.z64 -o MKMSZR_world-cull_all-stages_proof_v01.z64
    python3 MKMSZR_build_world-cull_proof_v01.py CLEAN.z64 --control -o MKMSZR_world-cull-off_all-stages_proof_v01.z64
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
from mkmszr.fighter_import.mips import REG, Assembler

_spec = importlib.util.spec_from_file_location(
    "projectile_v01", ROOT / "Experimental/FighterRecompilerProofs/MKMSZR_build_generic-projectile_proof_v01.py"
)
assert _spec and _spec.loader
_v01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_v01)

CLEAN_SHA256 = "9c18254abf6722b95aa782fcd310bd95f6bcf147da66beb77ce32ca90673ffc6"
VA_TO_ROM = 0x7FFFF400

PAYLOAD_VA = 0x801AF420  # KSEG0: code executes cached
KSEG1 = 0x20000000
PAYLOAD_ROM = 0x00F10000
PAYLOAD_LIMIT = 0x1C00
CODE_LIMIT = 0x7F0
HEADER_OFF = 0x7F0  # vertex-array table pointer, count table pointer
TABLE_OFF = 0x800
TABLE_N = (PAYLOAD_LIMIT - TABLE_OFF) // 4  # 1280 objects (largest stock scene: Water, 1160)
NEW_FLOOR = PAYLOAD_VA + PAYLOAD_LIMIT  # 0x801B1020

HOOK_VA = 0x8001A144
STOCK_HOOK = "3c02800a8c42a924"  # lui v0,0x800A ; lw v0,-0x56DC(v0)
STUB_VA = 0x8009A184
STUB_ROM = STUB_VA - VA_TO_ROM  # 0x9AD84
HARD_RESET_ROM = 0x800663E0 - VA_TO_ROM
ARENA_INIT_ROM = 0x80066364 - VA_TO_ROM
FILE_1B_ENTRY_ROM = 0x000A5010 + 0x1B * 12

DRAW_GATE = 0x8009A924
SPECIAL_ACTOR_A = 0x802C1900
SPECIAL_ACTOR_B = 0x802C19C8
VERTEX_TABLE = 0x800BF28C  # -> per-object vertex arrays (3 x s16 per vertex)
COUNT_TABLE = 0x802C1B60  # -> per-object vertex counts
MATRIX = 0x801114F8  # 3x3 float rows, then translation (camera space), as 0x8001A3B0 reads
FOCAL = 0x802C1A08  # float, as 0x8001A3B0 reads
HALF_W = 160.0 + 4.0  # stock face test: reject when min x >= 161 or max x < -160
HALF_H = 120.0 + 4.0  # reject when min y >= 121 or max y < -120


# ---- FPU encodings (single precision, even registers only: the game runs FR=0) ----
def _cop1(fmt: int, ft: int, fs: int, fd: int, fn: int) -> int:
    return (0x11 << 26) | (fmt << 21) | (ft << 16) | (fs << 11) | (fd << 6) | fn


def lwc1(a: Assembler, ft: int, off: int, base: str) -> None:
    a.raw((0x31 << 26) | (REG[base] << 21) | (ft << 16) | (off & 0xFFFF))


def sdc1(a: Assembler, ft: int, off: int, base: str) -> None:
    a.raw((0x3D << 26) | (REG[base] << 21) | (ft << 16) | (off & 0xFFFF))


def ldc1(a: Assembler, ft: int, off: int, base: str) -> None:
    a.raw((0x35 << 26) | (REG[base] << 21) | (ft << 16) | (off & 0xFFFF))


def mtc1(a: Assembler, rt: str, fs: int) -> None:
    a.raw(_cop1(0x04, REG[rt], fs, 0, 0))
    a.nop()


def mfc1(a: Assembler, rt: str, fs: int) -> None:
    a.raw(_cop1(0x00, REG[rt], fs, 0, 0))
    a.nop()


def fop(a: Assembler, fn: int, fd: int, fs: int, ft: int = 0) -> None:
    a.raw(_cop1(0x10, ft, fs, fd, fn))


ADD, SUB, MUL, DIV, SQRT = 0x00, 0x01, 0x02, 0x03, 0x04


def cvt_s_w(a: Assembler, fd: int, fs: int) -> None:
    a.raw(_cop1(0x14, 0, fs, fd, 0x20))


def c_lt(a: Assembler, fs: int, ft: int) -> None:
    a.raw(_cop1(0x10, ft, fs, 0, 0x3C))
    a.nop()


def bc1t(a: Assembler, name: str) -> None:
    a.fixups.append((len(a.code), "b", name))
    a.raw((0x11 << 26) | (0x08 << 21) | (1 << 16))
    a.nop()


def bgtz(a: Assembler, rs: str, name: str) -> None:
    a.fixups.append((len(a.code), "b", name))
    a.raw((0x07 << 26) | (REG[rs] << 21))
    a.nop()


def float_bits(v: float) -> int:
    return struct.unpack(">I", struct.pack(">f", v))[0]


def emit(control: bool) -> tuple[bytes, dict[str, int]]:
    a = Assembler(PAYLOAD_VA)
    a.label("entry")
    a.li("t0", DRAW_GATE)
    a.lw("v0", 0, "t0")
    a.bnez("v0", "ret")  # stock: gate set -> skip, as before
    if control:
        a.label("ret")
        a.jr_ra()
        a.nop()
        return a.link(), dict(a.labels)

    # ---- objects this proof leaves alone ----
    a.li("t0", SPECIAL_ACTOR_A)
    a.lw("t1", 0, "t0")
    a.beq("s3", "t1", "keep_fast")
    a.lw("t1", SPECIAL_ACTOR_B - SPECIAL_ACTOR_A, "t0")
    a.beq("s3", "t1", "keep_fast")
    a.lhu("t1", 0x38, "s1")
    a.andi("t1", "t1", 0x100)
    a.bnez("t1", "keep_fast")
    a.lh("t1", 0x3A, "s1")
    bgtz(a, "t1", "keep_fast")
    a.lh("t2", 0, "s5")  # object index
    a.bltz("t2", "keep_fast")
    a.slti("t3", "t2", TABLE_N)
    a.beqz("t3", "keep_fast")

    # ---- cache validity: the scene's vertex-array and count tables ----
    a.li("t4", VERTEX_TABLE)
    a.lw("t4", 0, "t4")
    a.li("t5", COUNT_TABLE)
    a.lw("t5", 0, "t5")
    a.li("t6", PAYLOAD_VA + HEADER_OFF + KSEG1)
    a.lw("t7", 0, "t6")
    a.bne("t7", "t4", "reset")
    a.lw("t7", 4, "t6")
    a.beq("t7", "t5", "valid")
    a.label("reset")
    a.sw("t4", 0, "t6")
    a.sw("t5", 4, "t6")
    a.li("t7", PAYLOAD_VA + TABLE_OFF + KSEG1)
    a.li("t8", TABLE_N)
    a.label("clear")
    a.sw("zero", 0, "t7")
    a.addiu("t8", "t8", -1)
    a.addiu("t7", "t7", 4)
    bgtz(a, "t8", "clear")
    a.label("valid")
    a.sll("t3", "t2", 2)
    a.li("t7", PAYLOAD_VA + TABLE_OFF + KSEG1)
    a.addu("t7", "t7", "t3")
    a.lw("t8", 0, "t7")  # cached radius (float bits), 0 = not yet computed
    a.bnez("t8", "have")

    # ---- radius: farthest vertex from the object's local origin (once per object) ----
    a.addu("t9", "t4", "t3")
    a.lw("t9", 0, "t9")  # vertex array
    a.addu("a0", "t5", "t3")
    a.lw("a0", 0, "a0")  # vertex count
    a.move("a1", "zero")  # max squared length (unsigned)
    a.blez("a0", "radius_done")
    a.label("vloop")
    a.lh("a2", 0, "t9")
    a.mult("a2", "a2")
    a.mflo("a3")
    a.lh("a2", 2, "t9")
    a.nop()
    a.nop()
    a.mult("a2", "a2")
    a.mflo("v1")
    a.addu("a3", "a3", "v1")
    a.lh("a2", 4, "t9")
    a.nop()
    a.mult("a2", "a2")
    a.mflo("v1")
    a.addu("a3", "a3", "v1")
    a.sltu("v1", "a1", "a3")
    a.beqz("v1", "vnext")
    a.move("a1", "a3")
    a.label("vnext")
    a.addiu("t9", "t9", 6)
    a.addiu("a0", "a0", -1)
    bgtz(a, "a0", "vloop")
    a.label("radius_done")
    a.srl("a1", "a1", 2)  # /4 keeps it below 2^31 for cvt.s.w; sqrt doubled below
    mtc1(a, "a1", 0)
    cvt_s_w(a, 0, 0)
    fop(a, SQRT, 0, 0)
    fop(a, ADD, 0, 0, 0)
    a.li("at", float_bits(2.0))
    mtc1(a, "at", 2)
    fop(a, ADD, 0, 0, 2)  # +2 units for rounding
    mfc1(a, "t8", 0)
    a.sw("t8", 0, "t7")

    # ---- the test, in camera space ----
    a.label("have")
    a.addiu("sp", "sp", -0x38)
    for i, f in enumerate((20, 22, 24, 26, 28, 30)):
        sdc1(a, f, 0x08 + 8 * i, "sp")
    mtc1(a, "t8", 18)  # r
    a.li("t0", MATRIX)
    for i in range(9):  # rows: f0 f2 f4 / f6 f8 f10 / f12 f14 f16
        lwc1(a, 2 * i, 4 * i, "t0")
    for i, f in enumerate((20, 22, 24)):  # translation
        lwc1(a, f, 0x24 + 4 * i, "t0")
    # whole sphere at z >= 1: Tz - r*|row2| >= 1
    fop(a, MUL, 26, 12, 12)
    fop(a, MUL, 28, 14, 14)
    fop(a, ADD, 26, 26, 28)
    fop(a, MUL, 28, 16, 16)
    fop(a, ADD, 26, 26, 28)
    fop(a, SQRT, 26, 26)
    fop(a, MUL, 26, 26, 18)
    fop(a, SUB, 26, 24, 26)  # zmin
    a.li("at", float_bits(1.0))
    mtc1(a, "at", 28)
    c_lt(a, 26, 28)
    bc1t(a, "keep")

    def plane(row: tuple[int, int, int], t: int, sign: int, half: float, name: str) -> None:
        """Cull if every point p of the sphere has p[row] - sign*k*z beyond the edge:
        sign=+1: x - k z > 0 (past the right/bottom edge); sign=-1: x + k z < 0."""

        a.li("at", float_bits(half))
        mtc1(a, "at", 30)
        a.li("t0", FOCAL)
        lwc1(a, 28, 0, "t0")
        fop(a, DIV, 30, 30, 28)  # k = half / focal
        op = SUB if sign > 0 else ADD
        # n = row -/+ k*row2 ; s = |n|^2  (f26 temp, f28 sum)
        mtc1(a, "zero", 28)
        for comp, r2 in zip(row, (12, 14, 16), strict=True):
            fop(a, MUL, 26, 30, r2)
            fop(a, op, 26, comp, 26)
            fop(a, MUL, 26, 26, 26)
            fop(a, ADD, 28, 28, 26)
        fop(a, SQRT, 28, 28)
        fop(a, MUL, 28, 28, 18)  # r*|n|
        fop(a, MUL, 26, 30, 24)
        fop(a, op, 26, t, 26)  # d = T -/+ k*Tz
        if sign > 0:
            fop(a, SUB, 26, 26, 28)  # d - r|n| > 0 -> cull
            mtc1(a, "zero", 28)
            c_lt(a, 28, 26)
        else:
            fop(a, ADD, 26, 26, 28)  # d + r|n| < 0 -> cull
            mtc1(a, "zero", 28)
            c_lt(a, 26, 28)
        bc1t(a, "cull")

    plane((0, 2, 4), 20, +1, HALF_W, "right")
    plane((0, 2, 4), 20, -1, HALF_W, "left")
    plane((6, 8, 10), 22, +1, HALF_H, "below")
    plane((6, 8, 10), 22, -1, HALF_H, "above")

    a.label("keep")
    a.move("v0", "zero")
    a.label("restore")
    for i, f in enumerate((20, 22, 24, 26, 28, 30)):
        ldc1(a, f, 0x08 + 8 * i, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x38)
    a.label("cull")
    a.beq("zero", "zero", "restore")  # delay slot patched to li v0,1 after linking
    a.label("keep_fast")
    a.move("v0", "zero")
    a.label("ret")
    a.jr_ra()
    a.nop()
    code = bytearray(a.link())
    # cull: 'beq zero,zero,restore' delay slot <- addiu v0, zero, 1
    idx = (a.labels["cull"] - PAYLOAD_VA) // 4
    assert struct.unpack_from(">I", code, 4 * idx + 4)[0] == 0
    struct.pack_into(">I", code, 4 * idx + 4, 0x24020001)
    return bytes(code), dict(a.labels)


def cache_loop(a: Assembler, op: int, name: str) -> None:
    a.li("t0", PAYLOAD_VA)
    a.li("t1", PAYLOAD_VA + PAYLOAD_LIMIT)
    a.label(name)
    a.raw((0x2F << 26) | (REG["t0"] << 21) | (op << 16))  # cache op, 0(t0)
    a.addiu("t0", "t0", 16)
    a.sltu("t2", "t0", "t1")
    a.bnez("t2", name)


def stub() -> bytes:
    """Arena hard reset (stock 0x800663E0) with the payload load; no EXP change."""

    a = Assembler(STUB_VA)
    a.addiu("sp", "sp", -0x18)
    a.li("v0", NEW_FLOOR)
    a.sw("ra", 0x10, "sp")
    a.li("at", 0x800EECD0)
    a.sw("v0", 0, "at")
    a.jal(0x80066390)  # arena_cursor_reset
    # the region was arena memory before the first load: drop any data-cache lines for it so
    # no stale dirty line is written back over the DMA'd bytes (Hit_Invalidate_D)
    cache_loop(a, 0x11, "dinv")
    a.li("a0", 0x1B)
    a.li("a1", PAYLOAD_VA)
    a.jal(0x80065D64)  # raw_file_load
    cache_loop(a, 0x10, "iinv")  # and no stale instruction lines (Hit_Invalidate_I)
    a.lw("ra", 0x10, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x18)
    return a.link()


def guarded(rom: bytearray, off: int, old: bytes, new: bytes) -> None:
    assert bytes(rom[off : off + len(old)]) == old, hex(off)
    rom[off : off + len(new)] = new


def build(clean: bytes, control: bool) -> tuple[bytes, dict[str, int]]:
    assert hashlib.sha256(clean).hexdigest() == CLEAN_SHA256, "not the clean MKMSZ USA Rev. 0 ROM"
    rom = bytearray(clean)
    _v01.proof_base(rom)  # debug stage select + boot skip

    payload, labels = emit(control)
    assert len(payload) <= CODE_LIMIT, hex(len(payload))
    assert set(rom[PAYLOAD_ROM : PAYLOAD_ROM + PAYLOAD_LIMIT]) == {0xFF}
    rom[PAYLOAD_ROM : PAYLOAD_ROM + PAYLOAD_LIMIT] = payload + bytes(PAYLOAD_LIMIT - len(payload))
    guarded(rom, FILE_1B_ENTRY_ROM, bytes(12), struct.pack(">III", PAYLOAD_ROM, PAYLOAD_ROM + PAYLOAD_LIMIT, 0))

    st = stub()
    assert len(st) <= 0x19C  # clean zero padding [0x9AD84,0x9AF20); production uses 0x9AE00+, proof only
    guarded(rom, STUB_ROM, bytes(len(st)), st)
    guarded(rom, HARD_RESET_ROM, bytes.fromhex("27bdffe83c02801b"),
            struct.pack(">II", 0x08000000 | ((STUB_VA >> 2) & 0x03FFFFFF), 0))  # fmt: skip
    guarded(rom, ARENA_INIT_ROM - 4, bytes.fromhex("3c02801b2442f420"),
            struct.pack(">II", 0x3C020000 | (NEW_FLOOR >> 16), 0x24420000 | (NEW_FLOOR & 0xFFFF)))  # fmt: skip

    hook = struct.pack(">II", 0x0C000000 | ((PAYLOAD_VA >> 2) & 0x03FFFFFF), 0)
    guarded(rom, HOOK_VA - VA_TO_ROM, bytes.fromhex(STOCK_HOOK), hook)

    crc1, crc2 = calculate_crc_6102(rom)
    struct.pack_into(">II", rom, 0x10, crc1, crc2)
    return bytes(rom), {"payload_len": len(payload), **labels}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clean", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--control", action="store_true", help="same ROM, culling disabled")
    args = parser.parse_args()
    rom, info = build(args.clean.read_bytes(), args.control)
    args.output.write_bytes(rom)
    print("OUT", args.output)
    print("SHA256", hashlib.sha256(rom).hexdigest())
    print("CRC", " / ".join(f"{struct.unpack_from('>I', rom, o)[0]:08X}" for o in (0x10, 0x14)))
    print("PAYLOAD", hex(info["payload_len"]), "bytes", "(control)" if args.control else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
