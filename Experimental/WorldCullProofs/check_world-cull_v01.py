"""Static check of world-cull proof v01: runs the built payload in the repo's MIPS evaluator
against real stage scenery and compares every verdict with the stock projection.

For random camera poses in each main stage, every object in the camera cell's list is put
through the payload with a synthetic renderer state (matrix and translation at 0x801114F8,
focal 256 at 0x802C1A08, the real vertex arrays). Whenever the payload skips an object, each
of its vertices, projected exactly as 0x8001A3B0 does (float32, depth clamped to 1), must lie
past one screen edge as the face test 0x8001ACF4 rejects it. Reports how much vertex/face
work is skipped. Needs the clean ROM and a built proof ROM.

    python3 check_world-cull_v01.py CLEAN.z64 PROOF.z64
"""

from __future__ import annotations

import math
import random
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from mips_eval import Machine

from mkmszr.resource_materialization import decompress_resource_package

FILE_TABLE = 0xA5010
SCENES = {"Temple": 0x61, "Earth": 0x31, "Water": 0x70, "Wind": 0x7B, "Prison": 0x4A,
          "Fire": 0x36, "Bridge": 0x28, "Fortress": 0x44}  # fmt: skip
PAYLOAD_VA, PAYLOAD_ROM, PAYLOAD_LIMIT = 0x801AF420, 0xF10000, 0x1C00
F32 = struct.Struct(">f")


def f32(v: float) -> float:
    return F32.unpack(F32.pack(v))[0]


def fbits(v: float) -> int:
    return struct.unpack(">I", F32.pack(v))[0]


def load_file(rom: bytes, fid: int) -> bytes:
    s, e, flag = struct.unpack_from(">III", rom, FILE_TABLE + 12 * fid)
    return decompress_resource_package(rom[s:e]) if flag == 1 else rom[s:e]


def scene(rom: bytes, fid: int):  # type: ignore[no-untyped-def]
    """Objects (record offset, face count, link, matrix, translation, +0x38, +0x3A), per-object
    vertex lists as 0x8000353C builds them, and the camera-cell lists of the spatial tree."""

    d = load_file(rom, fid)
    n, nfaces = struct.unpack_from(">II", d, 4)
    objs = []
    tot3a = 0
    for i in range(n):
        o = 0x18 + i * 0x48
        nf, link = struct.unpack_from(">ii", d, o)
        c3a = struct.unpack_from(">h", d, o + 0x3A)[0]
        tot3a += max(c3a, 0)
        objs.append({"off": o, "nf": nf, "link": link, "m": struct.unpack_from(">9h", d, o + 0x18),
                         "t": struct.unpack_from(">3i", d, o + 0x2C), "f38": struct.unpack_from(">H", d, o + 0x38)[0],
                         "c3a": c3a, "f40": struct.unpack_from(">i", d, o + 0x40)[0]})  # fmt: skip
    rec = 18 if struct.unpack_from(">I", d, 0)[0] == 0xAABBCCDE else 32
    faces = 0x18 + n * 0x48 + tot3a * rec
    extra = sum(o["nf"] for o in objs if o["f40"] == 0)
    tree = faces + nfaces * 36 + extra * 16
    acc = 0
    for o in objs:
        if o["nf"] and o["link"] == -1:
            o["fp"] = faces + 36 * acc
            acc += o["nf"]
    verts: dict[int, list[tuple[int, int, int]]] = {}
    for i, o in enumerate(objs):
        if o["nf"] and o["link"] == -1:
            vs: list[tuple[int, int, int]] = []
            for f in range(o["nf"]):
                for k in range(4):
                    v = struct.unpack_from(">3h", d, o["fp"] + 36 * f + 8 * k)
                    if v not in vs:
                        vs.append(v)
            verts[i] = vs
    for i, o in enumerate(objs):
        if o["nf"] and o["link"] != -1:
            verts[i] = verts[o["link"]]
    depth = struct.unpack_from(">I", d, tree)[0]
    box = struct.unpack_from(">4i", d, tree + 8)
    leaves, base = [], tree + 0x18
    lists = base + (4 << depth)
    for leaf in range(1 << depth):
        w = struct.unpack_from(">I", d, base + 4 * leaf)[0]
        leaves.append([struct.unpack_from(">h", d, lists + 2 * ((w & 0xFFFFFF) + k))[0] for k in range(w >> 24)])
    return objs, verts, depth, box, leaves


def leaf_of(depth: int, box, x: float, y: float) -> int:  # type: ignore[no-untyped-def]
    x0, y0, x1, y1 = box
    leaf, bit = 0, 1 << (depth - 1)
    for level in range(depth):
        if level & 1 == 0:
            mid = x0 + ((x1 - x0) >> 1)
            if mid < x:
                leaf, x0 = leaf + bit, mid
            else:
                x1 = mid
        else:
            mid = y0 + ((y1 - y0) >> 1)
            if mid < y:
                leaf, y0 = leaf + bit, mid
            else:
                y1 = mid
        bit >>= 1
    return leaf


def rot(yaw: float, pitch: float) -> list[list[float]]:
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    ry = [[cy, 0, -sy], [0, 1, 0], [sy, 0, cy]]
    rx = [[1, 0, 0], [0, cp, -sp], [0, sp, cp]]
    return [[sum(rx[i][k] * ry[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def stock_offscreen(m, t, vs) -> bool:  # type: ignore[no-untyped-def]
    """0x8001A3B0 + the 0x8001ACF4 screen test for a face made of all the object's vertices."""

    sxs, sys_ = [], []
    for x, y, z in vs:
        X = f32(f32(f32(f32(m[0] * x) + f32(m[1] * y)) + f32(m[2] * z)) + t[0])
        Y = f32(f32(f32(f32(m[3] * x) + f32(m[4] * y)) + f32(m[5] * z)) + t[1])
        Z = f32(f32(f32(f32(m[6] * x) + f32(m[7] * y)) + f32(m[8] * z)) + t[2])
        Z = max(1.0, Z)
        q = f32(256.0 / Z)
        sxs.append(math.trunc(f32(X * q)))
        sys_.append(math.trunc(f32(Y * q)))
    return min(sxs) >= 161 or max(sxs) < -160 or min(sys_) >= 121 or max(sys_) < -120


def main() -> int:
    """Random poses over every stage, then Bridge's reported spots (the start just past the
    first grunt, x 443..2568, and the platform below), camera 645 units back as Bridge sets."""

    clean = Path(sys.argv[1]).read_bytes()
    proof = Path(sys.argv[2]).read_bytes()
    code = proof[PAYLOAD_ROM : PAYLOAD_ROM + PAYLOAD_LIMIT]
    rng = random.Random(20261211)
    total_bad = 0
    runs = [(name, fid, None) for name, fid in SCENES.items()]
    runs += [("Bridge start (deck)", 0x28, (443, 2568, -174, 292)), ("Bridge start (below)", 0x28, (443, 2568, 292, 1225))]
    for name, fid, spot in runs:
        objs, verts, depth, box, leaves = scene(clean, fid)
        mach = Machine(code, PAYLOAD_VA)
        mem = mach.store
        VT, CT, OBJ, LIST = 0x80300000, 0x80304000, 0x80308000, 0x8030C000
        mem(0x800BF28C, VT)
        mem(0x802C1B60, CT)
        mem(0x802C1900, 0x80111111)
        mem(0x802C19C8, 0x80122222)
        mem(0x8009A924, 0)
        mem(0x802C1A08, fbits(256.0))
        addr = 0x80400000
        for i, vs in verts.items():
            mem(VT + 4 * i, addr)
            mem(CT + 4 * i, len(vs))
            for j, (x, y, z) in enumerate(vs):
                w = struct.pack(">3h", x, y, z)
                for k in range(6):  # byte-exact layout in word memory
                    a = addr + 6 * j + k
                    old = mach.load(a).to_bytes(4, "big")
                    b = bytearray(old)
                    b[a & 3] = w[k]
                    mem(a, int.from_bytes(b, "big"))
            addr += (6 * len(vs) + 7) & ~7
        work = skipped = calls = culls = bad = 0
        for _ in range(300):
            if spot:
                cx, cy, cz = rng.uniform(spot[0], spot[1]), rng.uniform(spot[2], spot[3]), -645.0
            else:
                cx, cy, cz = rng.uniform(box[0], box[2]), rng.uniform(box[1], box[3]), -rng.uniform(400, 1100)
            yaw, pitch = rng.uniform(-0.35, 0.35), rng.uniform(-0.25, 0.25)
            r = rot(yaw, pitch)
            for idx in leaves[leaf_of(depth, box, cx, cy)]:
                o = objs[idx]
                if not o["nf"]:
                    continue
                mo = [[o["m"][3 * i + j] / 4096 for j in range(3)] for i in range(3)]
                m = [f32(sum(r[i][k] * mo[k][j] for k in range(3))) for i in range(3) for j in range(3)]
                tw = [o["t"][0] - cx, o["t"][1] - cy, o["t"][2] - cz]
                t = [f32(sum(r[i][k] * tw[k] for k in range(3))) for i in range(3)]
                for k, v in enumerate(m + t):
                    mem(0x801114F8 + 4 * k, fbits(v))
                rec = OBJ
                mem(rec + 0x38, (o["f38"] << 16) | (o["c3a"] & 0xFFFF))
                mem(LIST, (idx & 0xFFFF) << 16)
                mach.regs[:] = [0] * 32
                mach.regs[17], mach.regs[19], mach.regs[21] = rec, 0x80333333, LIST  # s1 s3 s5
                mach.regs[29], mach.regs[31] = 0x80200000, 0x8001A14C
                stop = mach.run(PAYLOAD_VA, limit=200000)
                assert stop.kind == "return" and stop.target == 0x8001A14C, stop
                v0 = mach.regs[2]
                cost = len(verts[idx]) + o["nf"]
                work += cost
                calls += 1
                if v0:
                    culls += 1
                    skipped += cost
                    if not stock_offscreen(m, t, verts[idx]):
                        bad += 1
        total_bad += bad
        print(f"{name:22s} objects tested {calls:6d}  skipped {culls:6d}  work skipped {100 * skipped / max(work, 1):5.1f}%  WRONG {bad}")
    print("RESULT", "PASS" if total_bad == 0 else f"FAIL ({total_bad} skipped objects had an on-screen vertex)")
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
