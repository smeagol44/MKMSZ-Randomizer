"""Cryo Overdrive: the imported fighters' passive freeze power (owner, 2026-12-08).

Every imported (non-Sub-Zero) fighter always has it; it is not a Power Up, a pickup or a tier.
Hold Block, Forward, Forward, Run with a full Ice meter (player controller ``+0x656 = 0xA6``):
the meter drains to 0 and for 7 seconds of running game time every hit the player lands,
normals and specials alike, takes strike reaction ``0x2C`` (``0x800A1190[0x2C] = 0x80055800``,
the freeze Ice Blast uses) and deals 0 damage. The player pulses through saturated blues. A
frozen Shinnok opens the amulet window (``0x800490CC``), so imported fighters can finish the
game without Ice Blast (Wiki ``Player-Actions-and-Special-Moves``, "Cryo Overdrive").

Runtime-confirmed as proofs v01-v04 (Reptile, Smoke, Rayden; randomizer off; hit seam
``0x8002DF28``). Production moves the seam one step earlier so it composes with Toasty, which
owns ``0x8002DF28``:

* **hit seam** ``0x8002DF10`` (ROM ``0x2EB10``) ``lhu v0, 8(t3)`` (the strike record's
  reaction halfword) -> ``jal`` :func:`emit`'s ``cryo_hit``, which returns the reaction byte
  (the stock ``srl`` in the delay slot is harmless); while active and the victim (``fp``) is
  not the player it returns ``0x2C`` and zeroes the core's damage halfword ``sp+0x36``
  (``0x8002DE44``, passed to ``0x8002E1FC``). Uses ``v0``, ``t8``, ``t9`` only;
* **command**: the player's Run press callback (``0x800A0434``) gets a private table whose
  first record is ``0x000C`` (Block + Run), tokens F,F; a fighter whose own command uses
  Block + Run (Smoke's Invisibility, :func:`commands.run_with_block_record`) has its record
  second in the same table. The record's condition does the work and always refuses
  (``0x4000``: the parser ends, no transfer);
* **timer**: a pulse process (class ``0x6D``, ``0x8002830C``) adds the VI delta of the audio
  frame counter ``0x800A7F60`` per tick; a gap of 16+ VIs (Pause) counts 0. The power is on
  only while time is left and the last tick is under 16 VIs old, so a killed process cannot
  leave it on. The state words live in the payload (reset by every payload load).
"""

from __future__ import annotations

from .mips import Assembler

ENABLED = True  # tests turn it off to reproduce builds pinned before 2026-12-08

HELD = 0x800BF2EE
PARSER = 0x8004A0E0
CTL = 0x802C1AC0
VI_COUNTER = 0x800A7F60
SPAWN = 0x8002830C
SLEEP = 0x80028794
EXIT = 0x80028564
SND_PAN = 0x80064FA4
SND = 0x80064C18
FREEZE_REACTION = 0x2C
VA_TO_ROM = 0x7FFFF400

HIT_SITE = 0x8002DF10
HIT_STOCK = 0x95620008  # lhu v0, 8(t3)
HIT_NEXT = 0x00021202  # srl v0, v0, 8 (stays, in the jal's delay slot)
RUN_PRESS_SLOT = 0x800A0434
STOCK_RUN_PRESS = 0x8003C7E8

DURATION_VI = 7 * 60
STALE_VI = 16
ICE_FULL = 0xA6
SOUND = 0x3B  # the mana pickup's
PROC_CLASS = 0x6D
RUN_BLOCK = 0x000C
RECORD = 0x2C

PULSE_KEYS = (  # actor vertex colours (+0xA0 R, +0xA4 G, +0xA8 B; 0x80 neutral), owner-accepted v04
    (0x00, 0x40, 0xE0),
    (0x00, 0x80, 0xF0),
    (0x00, 0xB0, 0xE0),
    (0x00, 0x70, 0xC8),
    (0x10, 0x48, 0xF0),
    (0x00, 0x98, 0xD0),
)
PULSE_STEPS = 5
PULSE_LEN = len(PULSE_KEYS) * PULSE_STEPS


class CryoError(ValueError):
    pass


def pulse_table() -> bytes:
    out = bytearray()
    n = len(PULSE_KEYS)
    for k in range(n):
        a, b = PULSE_KEYS[k], PULSE_KEYS[(k + 1) % n]
        for t in range(PULSE_STEPS):
            out += bytes(round(a[c] + (b[c] - a[c]) * t / PULSE_STEPS) for c in range(3)) + b"\0"
    return bytes(out)


def _active(a: Assembler, off: str) -> None:
    """Branch to ``off`` unless time is left and the pulse ticked under STALE_VI VIs ago (t8, t9)."""
    a.la("t8", "cryo_left")
    a.lw("t8", 0, "t8")
    a.blez("t8", off)
    a.la("t8", "cryo_beat")
    a.lw("t8", 0, "t8")
    a.li("t9", VI_COUNTER)
    a.lw("t9", 0, "t9")
    a.subu("t9", "t9", "t8")
    a.slti("t9", "t9", STALE_VI)
    a.beqz("t9", off)


def emit(a: Assembler, shared_record: bytes | None = None) -> None:
    """Emit the power into a payload assembler. ``shared_record``: a fighter's own Block + Run
    record (from the same link, so its payload words relocate with it), kept after Cryo's."""

    if shared_record is not None and (len(shared_record) != RECORD or shared_record[:4] != b"\0\x0c\0\x0c"):
        raise CryoError("unexpected shared Block + Run record")
    a.label("cryo_left"); a.raw(0)
    a.label("cryo_beat"); a.raw(0)
    a.label("cryo_phase"); a.raw(0)
    a.label("cryo_table")
    # mask x2, selector, condition, action (never transferred), window 0x3C, right F,F; left F,F
    a.raw(RUN_BLOCK << 16 | RUN_BLOCK)
    a.raw(0)
    a.word_label("cryo_cond")
    for w in (0, 0x003C0009, 0x00090000, 0, 0x00000008, 0x00080000, 0, 0):
        a.raw(w)
    if shared_record is not None:
        for i in range(0, RECORD, 4):
            a.raw(int.from_bytes(shared_record[i : i + 4], "big"))
    a.raw(0)  # sentinel
    a.label("cryo_colors")
    tab = pulse_table()
    for i in range(0, len(tab), 4):
        a.raw(int.from_bytes(tab[i : i + 4], "big"))

    # Run press (player): Block + Run held -> parse the private table; else the stock empty callback
    a.label("cryo_run")
    a.li("t0", HELD)
    a.lhu("t1", 0, "t0")
    a.andi("t1", "t1", RUN_BLOCK)
    a.addiu("t0", "zero", RUN_BLOCK)
    a.bne("t1", "t0", "cryo_run_done")
    a.la("a0", "cryo_table")
    a.j(PARSER)
    a.label("cryo_run_done")
    a.jr_ra()
    a.nop()

    # Condition: activate when idle and the meter is full; always refuse
    a.label("cryo_cond")
    a.addiu("sp", "sp", -0x20)
    a.sw("ra", 0x18, "sp")
    _active(a, "cryo_try")
    a.j_label("cryo_cond_out")
    a.label("cryo_try")
    a.li("t5", CTL)
    a.lw("t5", 0, "t5")
    a.beqz("t5", "cryo_cond_out")
    a.lhu("t6", 0x656, "t5")
    a.slti("t6", "t6", ICE_FULL)
    a.bnez("t6", "cryo_cond_out")
    a.sh("zero", 0x656, "t5")
    a.addiu("t4", "zero", DURATION_VI)
    a.la("t2", "cryo_left")
    a.sw("t4", 0, "t2")
    a.li("t4", VI_COUNTER)
    a.lw("t4", 0, "t4")
    a.la("t2", "cryo_beat")
    a.sw("t4", 0, "t2")
    a.la("t2", "cryo_phase")
    a.sw("zero", 0, "t2")
    a.addiu("a0", "zero", PROC_CLASS)
    a.la("a1", "cryo_pulse")
    a.jal(SPAWN)
    a.jal(SND_PAN)
    a.sll("v0", "v0", 24)
    a.sra("a2", "v0", 24)
    a.addiu("a0", "zero", SOUND)
    a.move("a1", "zero")
    a.jal(SND)
    a.label("cryo_cond_out")
    a.lw("ra", 0x18, "sp")
    a.addiu("sp", "sp", 0x20)
    a.jr_ra()
    a.addiu("v0", "zero", 0x4000)

    # Pulse process: count running time, tint the player, restore at the end
    a.label("cryo_pulse")
    a.li("t4", VI_COUNTER)
    a.lw("t4", 0, "t4")
    a.la("t2", "cryo_beat")
    a.lw("t3", 0, "t2")
    a.sw("t4", 0, "t2")
    a.subu("t3", "t4", "t3")
    a.slti("t6", "t3", STALE_VI)
    a.bnez("t6", "cryo_delta_ok")
    a.move("t3", "zero")
    a.label("cryo_delta_ok")
    a.bgez("t3", "cryo_delta_pos")
    a.move("t3", "zero")
    a.label("cryo_delta_pos")
    a.la("t2", "cryo_left")
    a.lw("t6", 0, "t2")
    a.subu("t6", "t6", "t3")
    a.sw("t6", 0, "t2")
    a.blez("t6", "cryo_end")
    a.li("t5", CTL)
    a.lw("t5", 0, "t5")
    a.beqz("t5", "cryo_exit")
    a.lw("t5", 0x6E0, "t5")
    a.beqz("t5", "cryo_exit")
    a.lhu("t6", 0x8C, "t5")
    a.andi("t6", "t6", 0xEFFF)  # lighting off: the vertex colours apply
    a.sh("t6", 0x8C, "t5")
    a.la("t2", "cryo_phase")
    a.lw("t3", 0, "t2")
    a.sll("t7", "t3", 2)
    a.la("t8", "cryo_colors")
    a.addu("t8", "t8", "t7")
    a.lb("t0", 0, "t8")
    a.andi("t0", "t0", 0xFF)
    a.lb("t1", 1, "t8")
    a.andi("t1", "t1", 0xFF)
    a.lb("t7", 2, "t8")
    a.andi("t7", "t7", 0xFF)
    for v in range(4):
        a.sb("t0", 0xA0 + v, "t5")
        a.sb("t1", 0xA4 + v, "t5")
        a.sb("t7", 0xA8 + v, "t5")
    a.addiu("t3", "t3", 1)
    a.slti("t6", "t3", PULSE_LEN)
    a.bnez("t6", "cryo_phase_ok")
    a.move("t3", "zero")
    a.label("cryo_phase_ok")
    a.sw("t3", 0, "t2")
    a.addiu("a0", "zero", 1)
    a.jal(SLEEP)
    a.j_label("cryo_pulse")
    a.label("cryo_end")
    a.la("t2", "cryo_left")
    a.sw("zero", 0, "t2")
    a.li("t5", CTL)
    a.lw("t5", 0, "t5")
    a.beqz("t5", "cryo_exit")
    a.lw("t5", 0x6E0, "t5")
    a.beqz("t5", "cryo_exit")
    a.lhu("t6", 0x8C, "t5")
    a.ori("t6", "t6", 0x1000)  # lighting back on
    a.sh("t6", 0x8C, "t5")
    a.li("t0", 0x80808080)  # neutral vertex colours
    for v in range(3):
        a.sw("t0", 0xA0 + 4 * v, "t5")
    a.label("cryo_exit")
    a.jal(EXIT)
    a.j_label("cryo_exit")

    # Hit seam (in the strike core, its frame): v0 = the reaction byte, or the freeze
    a.label("cryo_hit")
    a.lhu("v0", 8, "t3")
    a.srl("v0", "v0", 8)
    _active(a, "cryo_hit_out")
    a.li("t9", CTL)
    a.lw("t9", 0, "t9")
    a.beq("fp", "t9", "cryo_hit_out")
    a.addiu("v0", "zero", FREEZE_REACTION)
    a.sh("zero", 0x36, "sp")
    a.label("cryo_hit_out")
    a.jr_ra()
    a.nop()


def emit_hit_gate(a: Assembler, slot: str) -> None:
    """Production trampoline for the hit seam: the payload's ``cryo_hit`` once the fixed loader
    filled ``slot``, else the stock reaction byte (``lhu v0, 8(t3); srl v0, v0, 8``)."""
    a.la("t9", slot)
    a.lw("t9", 0, "t9")
    a.beqz("t9", "cryo_gate_stock")
    a.jr("t9")
    a.nop()
    a.label("cryo_gate_stock")
    a.lhu("v0", 8, "t3")
    a.jr_ra()
    a.srl("v0", "v0", 8)


def _u32(rom, off: int) -> int:
    return int.from_bytes(rom[off : off + 4], "big")


def install(rom: bytearray, clean: bytes, labels: dict[str, int]) -> None:
    """The two stock edits: the hit seam ``jal`` and the Run press slot."""

    site = HIT_SITE - VA_TO_ROM
    if _u32(rom, site) != HIT_STOCK or _u32(clean, site) != HIT_STOCK or _u32(rom, site + 4) != HIT_NEXT:
        raise CryoError("hit seam 0x8002DF10 is not stock")
    rom[site : site + 4] = (0x0C000000 | ((labels["cryo_hit"] >> 2) & 0x03FFFFFF)).to_bytes(4, "big")
    slot = RUN_PRESS_SLOT - VA_TO_ROM
    if _u32(rom, slot) != STOCK_RUN_PRESS or _u32(clean, slot) != STOCK_RUN_PRESS:
        raise CryoError("Run press callback is not stock")
    rom[slot : slot + 4] = labels["cryo_run"].to_bytes(4, "big")
