"""Cryo Overdrive proof v03 (v02 with an all-blue pulse: owner, 2026-12-08, v02 read vanilla -> blue -> vanilla) (owner request 2026-12-08): Reptile, randomizer off, minimap on,
max XP, plus a new power.

Command: hold Block, Forward, Forward, Run. Needs a full Ice meter (controller +0x656 = 0xA6) and
drains it to 0. For 7 seconds (420 VIs of the audio frame counter 0x800A7F60) every hit the
player lands, normals and specials alike, installs the freeze reaction 0x80055800 (strike
reaction 0x2C, as Ice Blast) instead of its own and deals 0 damage. The player pulses through
cyan, blue and white. Frozen Shinnok opens the amulet window (wiki research 2026-12-07).

Disposable proof: the base ROM is the production "Randomizer off" build; every edit below is
guarded against that build's bytes.

* collision seam 0x8002DF28 (ROM 0x2EB28) ``jal 0x8002E078`` -> trampoline in the loader-stub cave;
* Run press callback, player slot 0x800A0434 (ROM 0xA1034): stock empty 0x8003C7E8 -> trampoline;
* loader stub (ROM 0x9AD84): + XP 20000 at each arena setup (max XP, all powers);
* module in the fighter payload's free tail (file 0x1B, ROM 0xF13400 -> KSEG1 0xA01B2820),
  reached only after its magic word is present (the payload is loaded at arena setup).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from mkmszr.config import RandomizerConfig  # noqa: E402
from mkmszr.fighter_import.mips import Assembler  # noqa: E402
from mkmszr.patcher import patch_bytes  # noqa: E402
from mkmszr.rom import RomImage  # noqa: E402

VA_TO_ROM = 0x7FFFF400
# stock / host
HELD = 0x800BF2EE
PARSER = 0x8004A0E0
CTL = 0x802C1AC0
VI_COUNTER = 0x800A7F60
FREEZE = 0x80055800
REACT_INSTALL = 0x8002E078
SPAWN = 0x8002830C
SLEEP = 0x80028794
EXIT = 0x80028564
SND_PAN = 0x80064FA4
SND = 0x80064C18
CUR_XP = 0x8011200C
# sites
COLL_SITE_ROM, COLL_STOCK = 0x2EB28, 0x0C00B81E
RUN_SLOT_ROM, RUN_STOCK = 0xA1034, 0x8003C7E8
STUB_ROM, STUB_VA, STUB_CAVE = 0x9AD84, 0x8009A184, 0x19C
TRAMP_OFF = 0x80
PAYLOAD_ROM, PAYLOAD_VA, PAYLOAD_LIMIT = 0xF10000, 0xA01AF420, 0x4000
MODULE_OFF = 0x3400
MODULE_ROM, MODULE_VA = PAYLOAD_ROM + MODULE_OFF, PAYLOAD_VA + MODULE_OFF
# tuning
DURATION_VI = 7 * 60
ICE_FULL = 0xA6
SOUND = 0x3B  # mana pickup
PROC_CLASS = 0x6D
MAX_XP = 20000
RUN_BLOCK = 0x000C


def hi(v: int) -> int:
    return ((v + 0x8000) >> 16) & 0xFFFF


def lo(v: int) -> int:
    return ((v & 0xFFFF) ^ 0x8000) - 0x8000


PULSE_KEYS = (  # vertex colour bytes (0x80 = neutral); red stays low so no key reads as vanilla
    (0x10, 0x28, 0x90),  # dark blue
    (0x20, 0x50, 0xFF),  # blue
    (0x18, 0xA0, 0xFF),  # cyan
    (0x40, 0xD0, 0xFF),  # light cyan
    (0x30, 0x80, 0xE0),  # sky blue
    (0x08, 0x58, 0x88),  # dark cyan
)
PULSE_STEPS = 6  # ticks between keys


def pulse_table() -> bytes:
    """Linear cycle through PULSE_KEYS, PULSE_STEPS ticks each, looping."""
    out = bytearray()
    n = len(PULSE_KEYS)
    for k in range(n):
        a, b = PULSE_KEYS[k], PULSE_KEYS[(k + 1) % n]
        for t in range(PULSE_STEPS):
            out += bytes(round(a[c] + (b[c] - a[c]) * t / PULSE_STEPS) for c in range(3)) + b"\0"
    return bytes(out)


PULSE_LEN = len(PULSE_KEYS) * PULSE_STEPS


def module(magic: int) -> tuple[bytes, dict[str, int]]:
    a = Assembler(MODULE_VA, cached_calls=True)
    a.label("magic"); a.raw(magic)
    a.label("end_vi"); a.raw(0)
    a.label("phase"); a.raw(0)
    a.label("pad"); a.raw(0)
    # one-record command table: Block+Run mask, F,F (right 9,9 / left 8,8), window 0x3C
    a.label("table")
    rec = (RUN_BLOCK.to_bytes(2, "big") * 2 + bytes(4) + b"COND" + bytes(4) + (0x3C).to_bytes(2, "big")
           + bytes.fromhex("00090009" + "0000" * 4) + bytes.fromhex("00080008" + "0000" * 5))
    assert len(rec) == 0x2C
    rec += bytes(4)  # sentinel
    for i in range(0, len(rec), 4):
        word = int.from_bytes(rec[i:i + 4], "big")
        if rec[i:i + 4] == b"COND":
            a.word_label("cond")
        else:
            a.raw(word)
    a.label("colors")
    tab = pulse_table()
    for i in range(0, len(tab), 4):
        a.raw(int.from_bytes(tab[i:i + 4], "big"))

    # ---- Run press (player): Block+Run held -> parse the private table, else stock (jr ra)
    a.label("run_cb")
    a.li("t0", HELD)
    a.lhu("t1", 0, "t0")
    a.andi("t1", "t1", RUN_BLOCK)
    a.addiu("t0", "zero", RUN_BLOCK)
    a.bne("t1", "t0", "run_done")
    a.la("a0", "table")
    a.j(PARSER)
    a.label("run_done")
    a.jr_ra(); a.nop()

    # ---- condition: activate, always refuse (0x4000) so the parser ends with no transfer
    a.label("cond")
    a.addiu("sp", "sp", -0x20)
    a.sw("ra", 0x18, "sp")
    a.la("t2", "end_vi")
    a.lw("t3", 0, "t2")
    a.li("t4", VI_COUNTER)
    a.lw("t4", 0, "t4")
    a.subu("t3", "t3", "t4")
    a.bgez("t3", "cond_out")  # still active (or exactly now): refuse
    a.li("t5", CTL)
    a.lw("t5", 0, "t5")
    a.beqz("t5", "cond_out")
    a.lhu("t6", 0x656, "t5")
    a.slti("t6", "t6", ICE_FULL)
    a.bnez("t6", "cond_out")  # meter not full
    a.sh("zero", 0x656, "t5")  # drain all Ice
    a.addiu("t4", "t4", DURATION_VI)
    a.sw("t4", 0, "t2")
    a.la("t2", "phase")
    a.sw("zero", 0, "t2")
    a.addiu("a0", "zero", PROC_CLASS)
    a.la("a1", "pulse")
    a.jal(SPAWN)
    a.jal(SND_PAN)
    a.sll("v0", "v0", 24)
    a.sra("a2", "v0", 24)
    a.addiu("a0", "zero", SOUND)
    a.move("a1", "zero")
    a.jal(SND)
    a.label("cond_out")
    a.lw("ra", 0x18, "sp")
    a.addiu("sp", "sp", 0x20)
    a.jr_ra()
    a.addiu("v0", "zero", 0x4000)

    # ---- pulse process: tint the player each tick until the time is up, then restore
    a.label("pulse")
    a.label("pulse_loop")
    a.la("t2", "end_vi")
    a.lw("t3", 0, "t2")
    a.li("t4", VI_COUNTER)
    a.lw("t4", 0, "t4")
    a.subu("t3", "t3", "t4")
    a.blez("t3", "pulse_end")
    a.li("t5", CTL)
    a.lw("t5", 0, "t5")
    a.beqz("t5", "pulse_exit")
    a.lw("t5", 0x6E0, "t5")  # player actor
    a.beqz("t5", "pulse_exit")
    a.lhu("t6", 0x8C, "t5")
    a.andi("t6", "t6", 0xEFFF)  # lighting off: the vertex colours below apply
    a.sh("t6", 0x8C, "t5")
    a.la("t2", "phase")
    a.lw("t3", 0, "t2")
    a.sll("t7", "t3", 2)
    a.la("t8", "colors")
    a.addu("t8", "t8", "t7")
    a.lb("t0", 0, "t8"); a.andi("t0", "t0", 0xFF)
    a.lb("t1", 1, "t8"); a.andi("t1", "t1", 0xFF)
    a.lb("t7", 2, "t8"); a.andi("t7", "t7", 0xFF)
    for v in range(4):
        a.sb("t0", 0xA0 + v, "t5")
        a.sb("t1", 0xA4 + v, "t5")
        a.sb("t7", 0xA8 + v, "t5")
    a.addiu("t3", "t3", 1)
    a.slti("t6", "t3", PULSE_LEN)
    a.bnez("t6", "phase_ok")
    a.move("t3", "zero")
    a.label("phase_ok")
    a.sw("t3", 0, "t2")
    a.addiu("a0", "zero", 1)
    a.jal(SLEEP)
    a.j_label("pulse_loop")
    a.label("pulse_end")
    a.li("t5", CTL)
    a.lw("t5", 0, "t5")
    a.beqz("t5", "pulse_exit")
    a.lw("t5", 0x6E0, "t5")
    a.beqz("t5", "pulse_exit")
    a.lhu("t6", 0x8C, "t5")
    a.ori("t6", "t6", 0x1000)  # lighting back on
    a.sh("t6", 0x8C, "t5")
    a.addiu("t0", "zero", 0x80)
    for v in range(12):
        a.sb("t0", 0xA0 + v, "t5")
    a.label("pulse_exit")
    a.jal(EXIT)
    a.j_label("pulse_exit")

    # ---- collision seam: while active, any hit on a victim other than the player freezes, 0 damage
    a.label("coll")
    a.la("t8", "end_vi")
    a.lw("t8", 0, "t8")
    a.li("t9", VI_COUNTER)
    a.lw("t9", 0, "t9")
    a.subu("t8", "t8", "t9")
    a.blez("t8", "coll_stock")
    a.li("t9", CTL)
    a.lw("t9", 0, "t9")
    a.beq("a1", "t9", "coll_stock")
    a.li("a0", FREEZE)
    a.sh("zero", 0x36, "sp")  # the caller's damage halfword (0x8002DE44), passed to 0x8002E1FC
    a.label("coll_stock")
    a.j(REACT_INSTALL)
    blob = a.link()
    return blob, dict(a.labels)


def trampolines(magic: int, labels: dict[str, int]) -> tuple[bytes, int, int]:
    base = STUB_VA + TRAMP_OFF
    a = Assembler(base, cached_calls=False)
    for name, stock in (("coll", REACT_INSTALL), ("run_cb", None)):
        a.label(name + "_t")
        a.lui("t9", hi(MODULE_VA)); a.lw("t9", lo(MODULE_VA), "t9")
        a.lui("t8", magic >> 16); a.ori("t8", "t8", magic & 0xFFFF)
        a.bne("t9", "t8", name + "_stock")
        a.lui("t9", hi(labels[name])); a.addiu("t9", "t9", lo(labels[name]))
        a.jr("t9"); a.nop()
        a.label(name + "_stock")
        if stock is None:
            a.jr_ra(); a.nop()
        else:
            a.j(stock)
    blob = a.link()
    return blob, a.labels["coll_t"], a.labels["run_cb_t"]


def build(clean: bytes, mkt: bytes) -> tuple[bytes, dict]:
    # As the web app builds "Randomizer off": the title reads "<FIGHTER> EDITION" (web/app.js FIGHTER_TITLES)
    cfg = RandomizerConfig(seed="cryo-overdrive-v01", fighter="reptile", edition_name="REPTILE",
                           randomizer=False, minimap=True)
    base = patch_bytes(clean, cfg, fighter_donor=mkt)
    rom = bytearray(base.data)
    magic = int.from_bytes(hashlib.sha256(b"MKMSZR cryo overdrive v01").digest()[:4], "big")
    blob, labels = module(magic)

    def guard(off: int, old: bytes) -> None:
        if bytes(rom[off:off + len(old)]) != old:
            raise SystemExit(f"guard failed at ROM 0x{off:X}: {bytes(rom[off:off+len(old)]).hex()} != {old.hex()}")

    # module in the payload's free tail
    payload_end = max(i for i in range(PAYLOAD_LIMIT) if rom[PAYLOAD_ROM + i] != 0xFF) + 1
    if payload_end > MODULE_OFF or MODULE_OFF + len(blob) > PAYLOAD_LIMIT:
        raise SystemExit(f"payload tail: payload ends 0x{payload_end:X}, module 0x{len(blob):X}")
    guard(MODULE_ROM, b"\xff" * len(blob))
    rom[MODULE_ROM:MODULE_ROM + len(blob)] = blob

    # loader stub: + max XP before its epilogue
    tail = bytes.fromhex("8fbf001027bd001803e0000800000000")
    cave = bytes(rom[STUB_ROM:STUB_ROM + STUB_CAVE])
    stub_len = cave.find(tail) + len(tail)
    old_stub = cave[:stub_len]
    if stub_len != 0x44 or any(cave[stub_len:]):
        raise SystemExit("loader stub is not the expected production stub (no load gates)")
    xp = bytes.fromhex(f"3c01{hi(CUR_XP):04x}" f"2408{MAX_XP:04x}" f"ac28{CUR_XP & 0xFFFF:04x}")
    new_stub = old_stub[:-len(tail)] + xp + tail
    guard(STUB_ROM + stub_len, bytes(len(new_stub) - stub_len))
    rom[STUB_ROM:STUB_ROM + len(new_stub)] = new_stub

    tblob, coll_t, run_t = trampolines(magic, labels)
    if len(new_stub) > TRAMP_OFF or TRAMP_OFF + len(tblob) > STUB_CAVE:
        raise SystemExit("stub cave overflow")
    guard(STUB_ROM + TRAMP_OFF, bytes(len(tblob)))
    rom[STUB_ROM + TRAMP_OFF:STUB_ROM + TRAMP_OFF + len(tblob)] = tblob

    guard(COLL_SITE_ROM, COLL_STOCK.to_bytes(4, "big"))
    rom[COLL_SITE_ROM:COLL_SITE_ROM + 4] = (0x0C000000 | ((coll_t >> 2) & 0x03FFFFFF)).to_bytes(4, "big")
    guard(RUN_SLOT_ROM, RUN_STOCK.to_bytes(4, "big"))
    rom[RUN_SLOT_ROM:RUN_SLOT_ROM + 4] = run_t.to_bytes(4, "big")

    img = RomImage.from_bytes(bytes(rom), require_clean=False)
    crc1, crc2 = img.update_header_crc()
    out = img.to_bytes()
    return out, {"crc": (crc1, crc2), "module": len(blob), "labels": labels, "magic": magic,
                 "coll_t": coll_t, "run_t": run_t, "base_sha": base.output_sha256}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("clean"); ap.add_argument("mkt"); ap.add_argument("output")
    args = ap.parse_args()
    out, info = build(Path(args.clean).read_bytes(), Path(args.mkt).read_bytes())
    Path(args.output).write_bytes(out)
    print(f"module 0x{info['module']:X} bytes at 0x{MODULE_VA:08X}; trampolines 0x{info['coll_t']:08X} / 0x{info['run_t']:08X}")
    print(f"CRC1/CRC2 {info['crc'][0]:08X} / {info['crc'][1]:08X}")
    print("SHA-256", hashlib.sha256(out).hexdigest())


if __name__ == "__main__":
    main()
