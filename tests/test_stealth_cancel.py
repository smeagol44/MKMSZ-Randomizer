"""Invisibility (Reptile, Cyber Smoke): recasting cancels it for free, and Ice does not recharge
while it lasts (owner, 2026-11-30). Executed with the repo's MIPS evaluator."""

from __future__ import annotations

from mips_eval import Machine

from mkmszr.fighter_import import host
from mkmszr.fighter_import import lower_special as ls
from mkmszr.fighter_import.mips import Assembler

BASE = 0x80400000
CTRL = 0x80300000  # the player controller
SP = 0x800FE000


def _gate() -> tuple[bytes, int]:
    a = Assembler(BASE)
    ls.emit_gate_condition(a, "cond", ls.GATES["freeze_on_contact"], 0x40,
                           cancel_if=(ls.CTRL_STEALTH, ls.STEALTH_BIT, "undo"))  # fmt: skip
    a.label("undo")  # stand-in for the stealth undo: mark that it ran
    a.lui("t0", 0x8031)
    a.li("t1", 1)
    a.sw("t1", 0, "t0")
    a.jr_ra()
    a.nop()
    return a.link(), a.labels["cond"]


def _machine(code: bytes, stealth: bool) -> Machine:
    m = Machine(code, BASE)
    m.store(ls.PLAYER_CTRL, CTRL)
    m.store(CTRL + (ls.CTRL_STEALTH & ~3), (ls.STEALTH_BIT << 16) if stealth else 0)
    m.regs[29], m.regs[31] = SP, 0x80001000
    return m


def test_recast_while_invisible_ends_it_and_is_refused() -> None:
    code, entry = _gate()
    m = _machine(code, stealth=True)
    stop = m.run(entry)
    assert (stop.kind, stop.target) == ("return", 0x80001000)
    assert m.regs[2] == 0x4000  # refused: no cast, no Ice paid
    assert m.load(0x80310000) == 1  # the undo ran
    assert m.regs[29] == SP


def test_cast_while_visible_goes_on_to_the_usual_checks() -> None:
    code, entry = _gate()
    m = _machine(code, stealth=False)
    _set_ice(m, 0x80)
    stop = m.run(entry)
    assert m.load(0x80310000) == 0  # no undo
    assert stop.kind == "call"  # past the Ice check, on to the projectile/tier checks

    m = _machine(code, stealth=False)  # no Ice: refused as before, without the undo
    stop = m.run(entry)
    assert (stop.kind, m.regs[2], m.load(0x80310000)) == ("return", 0x4000, 0)


def _timer() -> tuple[Machine, int]:
    a = Assembler(BASE)
    ls.emit_stealth_timer(a, "st", period=6, drain=1)
    m = Machine(a.link(), BASE)
    controller = 0x80320000  # the process's own controller (host.CURRENT_CTRL)
    m.store(host.CURRENT_CTRL, controller)
    m.store(controller + ls.CTRL_ARG, 7)  # generation
    m.store(a.labels["st_gen"], 7)
    m.store(ls.PLAYER_CTRL, CTRL)
    m.regs[29] = SP
    return m, a.labels["st"]


def _ice(m: Machine) -> int:
    word = m.load(CTRL + (ls.CTRL_ICE & ~3))
    return word & 0xFFFF if ls.CTRL_ICE & 2 else word >> 16


def _set_ice(m: Machine, value: int) -> None:
    address = CTRL + (ls.CTRL_ICE & ~3)
    word = m.load(address)
    if ls.CTRL_ICE & 2:
        word = (word & 0xFFFF0000) | value
    else:
        word = (word & 0xFFFF) | (value << 16)
    m.store(address, word)


def _set_stealth(m: Machine) -> None:
    address = CTRL + (ls.CTRL_STEALTH & ~3)
    m.store(address, m.load(address) | ((ls.STEALTH_BIT << 16) if not ls.CTRL_STEALTH & 2 else ls.STEALTH_BIT))


def _sleep_until(m: Machine, stop):
    assert (stop.kind, stop.target) == ("call", ls.F_SLEEP)
    return stop


def test_ice_gained_while_invisible_is_dropped_but_spending_counts() -> None:
    m, entry = _timer()
    _set_stealth(m)
    _set_ice(m, 100)  # after the cast
    stop = _sleep_until(m, m.run(entry))
    _set_ice(m, 101)  # one recharge point during the wait
    stop = _sleep_until(m, m.run(stop.resume))
    assert _ice(m) == 99  # paid from 100, not 101
    _set_ice(m, 90)  # something spent 9 more
    stop = _sleep_until(m, m.run(stop.resume))
    assert _ice(m) == 89
    _set_ice(m, ls.ICE_FULL)  # a Mana spark refills to full: kept
    stop = _sleep_until(m, m.run(stop.resume))
    assert _ice(m) == ls.ICE_FULL - 1
