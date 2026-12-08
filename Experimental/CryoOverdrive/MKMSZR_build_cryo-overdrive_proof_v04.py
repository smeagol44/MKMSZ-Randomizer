"""Cryo Overdrive proof v04 (owner requests 2026-12-08): an imported fighter, randomizer off,
minimap on, max XP, plus a new power. Reptile, Cyber Smoke and Rayden.

Command: hold Block, Forward, Forward, Run. Needs a full Ice meter (controller +0x656 = 0xA6) and
drains it to 0. For 7 seconds of running game time every hit the player lands, normals and
specials alike, installs the freeze reaction 0x80055800 (strike reaction 0x2C, as Ice Blast)
instead of its own and deals 0 damage. The player pulses through saturated blues and cyans.
Frozen Shinnok opens the amulet window (research 2026-12-07).

History: v01 (Reptile; edition left at SUB-ZERO), v02 (REPTILE EDITION, as the web app), v03
(all-blue pulse; owner: still too bright/dark, and Pause did not stop the timer). v04:
* mid-brightness saturated pulse (red 0, no dark or near-white key);
* timer counts VIs only while the pulse process runs: each tick adds the VI delta since its last
  tick, and a gap of 16+ VIs (Pause, or the process gone) counts as 0. The power is active only
  while time is left AND the last tick is under 16 VIs old (a killed process cannot leave it on);
* shares Block+Run with a fighter whose own command already uses it (Cyber Smoke's Invisibility):
  one private table holds the Cryo record first, then a copy of the fighter's record;
* a payload whose free tail is too small (Rayden) gets the file-0x1B window and the arena
  prefix raised from 0x4000 to 0x4800 bytes (three arena immediates + the file-table end).

Edits on the production "Randomizer off" build, each guarded:
* collision seam 0x8002DF28 (ROM 0x2EB28) ``jal 0x8002E078`` -> trampoline in the loader-stub cave;
* Run press callback, player slot 0x800A0434 (ROM 0xA1034) -> trampoline;
* loader stub (ROM 0x9AD84): + XP 20000 at each arena setup (max XP, all powers);
* module in the fighter payload's free tail (file 0x1B), reached only once its magic word is
  present (the payload is loaded at arena setup).
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from mkmszr.config import RandomizerConfig  # noqa: E402
from mkmszr.fighter_import.mips import Assembler  # noqa: E402
from mkmszr.patcher import patch_bytes  # noqa: E402
from mkmszr.rom import RomImage  # noqa: E402

VERSION = 4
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
FILE_TABLE = 0x000A5010
# sites
COLL_SITE_ROM, COLL_STOCK = 0x2EB28, 0x0C00B81E
RUN_SLOT_ROM, RUN_STOCK = 0xA1034, 0x8003C7E8
STUB_ROM, STUB_VA, STUB_CAVE = 0x9AD84, 0x8009A184, 0x19C
ARENA_SITES = (0x66F64, 0x66FE8, STUB_ROM + 8)  # addiu v0, v0, lo(arena start)
PAYLOAD_ROM, PAYLOAD_VA = 0xF10000, 0xA01AF420
LIMIT, BIG_LIMIT = 0x4000, 0x4800
# tuning
DURATION_VI = 7 * 60
STALE_VI = 16
ICE_FULL = 0xA6
SOUND = 0x3B  # mana pickup
PROC_CLASS = 0x6D
MAX_XP = 20000
RUN_BLOCK = 0x000C
TITLES = {"reptile": "REPTILE", "cyber-smoke": "SMOKE", "rayden": "RAYDEN"}

PULSE_KEYS = (  # vertex colour bytes (0x80 = neutral): red 0, mid brightness, always clearly blue
    (0x00, 0x40, 0xE0),  # blue
    (0x00, 0x80, 0xF0),  # azure
    (0x00, 0xB0, 0xE0),  # cyan
    (0x00, 0x70, 0xC8),  # steel blue
    (0x10, 0x48, 0xF0),  # royal blue
    (0x00, 0x98, 0xD0),  # teal-cyan
)
PULSE_STEPS = 5  # ticks between keys
PULSE_LEN = len(PULSE_KEYS) * PULSE_STEPS


def hi(v: int) -> int:
    return ((v + 0x8000) >> 16) & 0xFFFF


def lo(v: int) -> int:
    return ((v & 0xFFFF) ^ 0x8000) - 0x8000


def pulse_table() -> bytes:
    out = bytearray()
    n = len(PULSE_KEYS)
    for k in range(n):
        a, b = PULSE_KEYS[k], PULSE_KEYS[(k + 1) % n]
        for t in range(PULSE_STEPS):
            out += bytes(round(a[c] + (b[c] - a[c]) * t / PULSE_STEPS) for c in range(3)) + b"\0"
    return bytes(out)


def cryo_record() -> bytes:
    rec = (RUN_BLOCK.to_bytes(2, "big") * 2 + bytes(4) + b"COND" + bytes(4) + (0x3C).to_bytes(2, "big")
           + bytes.fromhex("00090009" + "0000" * 4) + bytes.fromhex("00080008" + "0000" * 5))
    assert len(rec) == 0x2C
    return rec


def active_test(a: Assembler, tag: str, off_label: str) -> None:
    """Branch to ``off_label`` unless time is left and the pulse ticked within STALE_VI VIs.
    Uses t8, t9."""
    a.la("t8", "left")
    a.lw("t8", 0, "t8")
    a.blez("t8", off_label)
    a.la("t8", "beat")
    a.lw("t8", 0, "t8")
    a.li("t9", VI_COUNTER)
    a.lw("t9", 0, "t9")
    a.subu("t9", "t9", "t8")
    a.slti("t9", "t9", STALE_VI)  # (also true for a negative delta: never)
    a.beqz("t9", off_label)


def module(base: int, magic: int, shared: bytes | None) -> tuple[bytes, dict[str, int]]:
    a = Assembler(base, cached_calls=True)
    a.label("magic"); a.raw(magic)
    a.label("left"); a.raw(0)
    a.label("beat"); a.raw(0)
    a.label("phase"); a.raw(0)
    a.label("table")
    recs = cryo_record() + (shared or b"") + bytes(4)
    for i in range(0, len(recs), 4):
        if recs[i:i + 4] == b"COND":
            a.word_label("cond")
        else:
            a.raw(int.from_bytes(recs[i:i + 4], "big"))
    a.label("colors")
    tab = pulse_table()
    for i in range(0, len(tab), 4):
        a.raw(int.from_bytes(tab[i:i + 4], "big"))

    # ---- Run press (player): Block+Run held -> parse the private table, else nothing (stock jr ra)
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
    active_test(a, "c", "cond_try")
    a.j_label("cond_out")  # already active
    a.label("cond_try")
    a.li("t5", CTL)
    a.lw("t5", 0, "t5")
    a.beqz("t5", "cond_out")
    a.lhu("t6", 0x656, "t5")
    a.slti("t6", "t6", ICE_FULL)
    a.bnez("t6", "cond_out")  # meter not full
    a.sh("zero", 0x656, "t5")  # drain all Ice
    a.addiu("t4", "zero", DURATION_VI)
    a.la("t2", "left"); a.sw("t4", 0, "t2")
    a.li("t4", VI_COUNTER); a.lw("t4", 0, "t4")
    a.la("t2", "beat"); a.sw("t4", 0, "t2")
    a.la("t2", "phase"); a.sw("zero", 0, "t2")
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

    # ---- pulse process: count running time, tint the player each tick, restore at the end
    a.label("pulse")
    a.label("pulse_loop")
    a.li("t4", VI_COUNTER); a.lw("t4", 0, "t4")
    a.la("t2", "beat"); a.lw("t3", 0, "t2")
    a.sw("t4", 0, "t2")  # beat = now
    a.subu("t3", "t4", "t3")  # delta since the last tick
    a.slti("t6", "t3", STALE_VI)
    a.bnez("t6", "delta_ok")
    a.move("t3", "zero")  # a Pause (or a long stall): not counted
    a.label("delta_ok")
    a.bgez("t3", "delta_pos")
    a.move("t3", "zero")
    a.label("delta_pos")
    a.la("t2", "left"); a.lw("t6", 0, "t2")
    a.subu("t6", "t6", "t3")
    a.sw("t6", 0, "t2")
    a.blez("t6", "pulse_end")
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
    a.la("t2", "left"); a.sw("zero", 0, "t2")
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
    active_test(a, "h", "coll_stock")
    a.li("t9", CTL)
    a.lw("t9", 0, "t9")
    a.beq("a1", "t9", "coll_stock")
    a.li("a0", FREEZE)
    a.sh("zero", 0x36, "sp")  # the caller's damage halfword (0x8002DE44), passed to 0x8002E1FC
    a.label("coll_stock")
    a.j(REACT_INSTALL)
    blob = a.link()
    return blob, dict(a.labels)


def trampolines(base: int, module_va: int, magic: int, labels: dict[str, int]) -> tuple[bytes, int, int]:
    a = Assembler(base, cached_calls=False)
    for name, stock in (("coll", REACT_INSTALL), ("run_cb", None)):
        a.label(name + "_t")
        a.lui("t9", hi(module_va)); a.lw("t9", lo(module_va), "t9")
        a.lui("t8", magic >> 16); a.ori("t8", "t8", magic & 0xFFFF)
        a.bne("t9", "t8", name + "_stock")
        a.lui("t9", hi(labels[name])); a.addiu("t9", "t9", lo(labels[name]))
        a.jr("t9"); a.nop()
        a.label(name + "_stock")
        if stock is None:
            a.jr_ra(); a.nop()
        else:
            a.j(stock)
    return a.link(), a.labels["coll_t"], a.labels["run_cb_t"]


def u32(b, off: int) -> int:
    return struct.unpack_from(">I", b, off)[0]


def build(clean: bytes, mkt: bytes, fighter: str) -> tuple[bytes, dict]:
    cfg = RandomizerConfig(seed="cryo-overdrive-v01", fighter=fighter, edition_name=TITLES[fighter],
                           randomizer=False, minimap=True)
    base = patch_bytes(clean, cfg, fighter_donor=mkt)
    rom = bytearray(base.data)
    magic = int.from_bytes(hashlib.sha256(f"MKMSZR cryo overdrive v{VERSION:02d}".encode()).digest()[:4], "big")
    notes = []

    def guard(off: int, old: bytes) -> None:
        if bytes(rom[off:off + len(old)]) != old:
            raise SystemExit(f"guard failed at ROM 0x{off:X}: {bytes(rom[off:off+len(old)]).hex()} != {old.hex()}")

    # Run press: stock, or a fighter's own Block+Run table to share
    run_word = u32(rom, RUN_SLOT_ROM)
    shared = None
    if run_word != RUN_STOCK:
        cb = PAYLOAD_ROM + (run_word - PAYLOAD_VA)
        code = rom[cb:cb + 0x24]
        if code[:4] != bytes.fromhex("3c08800b") or u32(code, 0x1C) >> 16 != 0x3C04 or u32(code, 0x20) >> 16 != 0x3484:
            raise SystemExit(f"unexpected Run callback at 0x{run_word:08X}")
        table_va = ((u32(code, 0x1C) & 0xFFFF) << 16) | (u32(code, 0x20) & 0xFFFF)
        t = PAYLOAD_ROM + (table_va - PAYLOAD_VA)
        shared = bytes(rom[t:t + 0x2C])
        if shared[:4] != bytes.fromhex("000c000c") or rom[t + 0x2C:t + 0x2E] != b"\0\0":
            raise SystemExit("unexpected shared Run table")
        notes.append(f"Block+Run shared with the fighter's command (table 0x{table_va:08X})")

    payload_end = max(i for i in range(LIMIT) if rom[PAYLOAD_ROM + i] != 0xFF) + 1
    module_off = (payload_end + 0x3F) & ~0x3F
    size, _ = module(PAYLOAD_VA + module_off, magic, shared)
    size = len(size)
    limit = LIMIT
    if module_off + size > LIMIT:
        limit = BIG_LIMIT
        if module_off + size > limit:
            raise SystemExit("module does not fit even the raised payload window")
        old_lo = (PAYLOAD_VA + LIMIT) & 0xFFFF
        new_lo = (PAYLOAD_VA + limit) & 0xFFFF
        for site in ARENA_SITES:
            guard(site, bytes.fromhex(f"2442{old_lo:04x}"))
            rom[site:site + 4] = bytes.fromhex(f"2442{new_lo:04x}")
        entry = FILE_TABLE + 0x1B * 12
        guard(entry, (PAYLOAD_ROM).to_bytes(4, "big") + (PAYLOAD_ROM + LIMIT).to_bytes(4, "big"))
        rom[entry + 4:entry + 8] = (PAYLOAD_ROM + limit).to_bytes(4, "big")
        guard(PAYLOAD_ROM + LIMIT, b"\xff" * (limit - LIMIT))
        notes.append(f"payload window and arena prefix raised 0x{LIMIT:X} -> 0x{limit:X}")
    module_va = PAYLOAD_VA + module_off
    blob, labels = module(module_va, magic, shared)
    guard(PAYLOAD_ROM + module_off, b"\xff" * len(blob))
    rom[PAYLOAD_ROM + module_off:PAYLOAD_ROM + module_off + len(blob)] = blob

    # loader stub: + max XP before its epilogue (any load-gate code after the stub stays)
    tail = bytes.fromhex("8fbf001027bd001803e0000800000000")
    cave = bytes(rom[STUB_ROM:STUB_ROM + STUB_CAVE])
    stub_len = cave.find(tail) + len(tail)
    if stub_len < len(tail) or stub_len > 0x50:
        raise SystemExit("loader stub is not the expected production stub")
    xp = bytes.fromhex(f"3c01{hi(CUR_XP):04x}" f"2408{MAX_XP:04x}" f"ac28{CUR_XP & 0xFFFF:04x}")
    new_stub = cave[:stub_len - len(tail)] + xp + tail
    if len(new_stub) > 0x60:  # load gates start at 0x60 (fighter_only.GATES_ROM)
        raise SystemExit("max-XP stub overflows into the load gates")
    guard(STUB_ROM + stub_len, bytes(len(new_stub) - stub_len))
    rom[STUB_ROM:STUB_ROM + len(new_stub)] = new_stub

    cave = bytes(rom[STUB_ROM:STUB_ROM + STUB_CAVE])
    tramp_off = (max(i for i in range(STUB_CAVE) if cave[i]) + 4 + 0xF) & ~0xF
    tramp_off = max(tramp_off, 0x80)
    tblob, coll_t, run_t = trampolines(STUB_VA + tramp_off, module_va, magic, labels)
    if tramp_off + len(tblob) > STUB_CAVE:
        raise SystemExit("stub cave overflow")
    guard(STUB_ROM + tramp_off, bytes(len(tblob)))
    rom[STUB_ROM + tramp_off:STUB_ROM + tramp_off + len(tblob)] = tblob

    guard(COLL_SITE_ROM, COLL_STOCK.to_bytes(4, "big"))
    rom[COLL_SITE_ROM:COLL_SITE_ROM + 4] = (0x0C000000 | ((coll_t >> 2) & 0x03FFFFFF)).to_bytes(4, "big")
    guard(RUN_SLOT_ROM, run_word.to_bytes(4, "big"))
    rom[RUN_SLOT_ROM:RUN_SLOT_ROM + 4] = run_t.to_bytes(4, "big")

    img = RomImage.from_bytes(bytes(rom), require_clean=False)
    crc1, crc2 = img.update_header_crc()
    out = img.to_bytes()
    return out, {"crc": (crc1, crc2), "module": len(blob), "module_va": module_va, "labels": labels,
                 "coll_t": coll_t, "run_t": run_t, "notes": notes}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("clean"); ap.add_argument("mkt"); ap.add_argument("output")
    ap.add_argument("--fighter", choices=sorted(TITLES), default="reptile")
    args = ap.parse_args()
    out, info = build(Path(args.clean).read_bytes(), Path(args.mkt).read_bytes(), args.fighter)
    Path(args.output).write_bytes(out)
    print(f"{args.fighter}: module 0x{info['module']:X} bytes at 0x{info['module_va']:08X}; "
          f"trampolines 0x{info['coll_t']:08X} / 0x{info['run_t']:08X}")
    for n in info["notes"]:
        print(" ", n)
    print(f"CRC1/CRC2 {info['crc'][0]:08X} / {info['crc'][1]:08X}")
    print("SHA-256", hashlib.sha256(out).hexdigest())


if __name__ == "__main__":
    main()
