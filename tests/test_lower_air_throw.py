from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from mips_eval import Machine

from mkmszr.fighter_import import air_throw, body_build, host
from mkmszr.fighter_import import lower_air_throw as grab
from mkmszr.fighter_import import lower_projectile as projectile
from mkmszr.fighter_import.mips import REG, Assembler


@pytest.mark.parametrize(("condition", "expected"), [
    ("valid", 2), ("grounded_caster", None), ("grounded_victim", None),
    ("dead", None), ("too_far", None), ("missing_floor", None),
    ("mismatched_asset", None), ("closer_second", 3),
])
def test_air_grab_picks_one_live_airborne_enemy(condition: str, expected: int | None) -> None:
    move = SimpleNamespace(caster_height_min=136, victim_height_min=156, reach_x_exclusive=71,
                           reach_y_exclusive=75)
    base = 0xA0100000
    a = Assembler(base, cached_calls=True)
    grab._emit_picker(a, move, (0, 0x5A4), 112)
    a.label("air_victim_roots")
    a.raw(0)
    a.raw(0x5A4)
    m = Machine(a.link(), base)
    caster, obj = 0x80200000, 0x80200800
    file = 0x80300000

    def place(ctrl: int, actor: int, x: int, air: bool = True, health: int = 100) -> None:
        m.store(ctrl + host.CTRL_ACTOR, actor)
        m.store(ctrl + projectile.CTRL_HEALTH, health << 16)
        m.store(ctrl + 0x6B0, int(air))
        m.store(actor + host.ACTOR_X, x << 8)
        m.store(actor + host.ACTOR_Y, -120 << 8)
        m.store(actor + 0x78, 1 << 16)
        m.store(actor + host.ACTOR_FILE_BASE, file)

    place(caster, obj, 0, condition != "grounded_caster")
    targets = {2: 0x80201000, 3: 0x80202000}
    place(targets[2], 0x80201800, 142 if condition == "too_far" else 80,
          condition != "grounded_victim", 0 if condition == "dead" else 100)
    if condition == "closer_second":
        place(targets[3], 0x80202800, 70)
    else:
        targets[3] = 0
    if condition == "missing_floor":
        m.store(targets[2] + host.CTRL_GROUND, grab.NO_FLOOR)
    m.store(file + 4 * grab.PAIRED_VICTIM_SLOT, 0x5A0 if condition == "mismatched_asset" else 0x5A4)
    m.regs[REG["sp"]], m.regs[REG["ra"]], m.regs[REG["a0"]] = 0x80209000, 0x80000000, caster
    stop = m.run(base)
    while stop.kind == "call":
        assert stop.target == projectile.F_FIND_CLASS
        m.regs[REG["v0"]] = targets[m.regs[REG["a0"]]]
        stop = m.run(stop.resume)
    assert stop.kind == "return"
    assert m.regs[REG["v0"]] == (targets[expected] if expected else 0)


def test_air_grab_phase_preserves_donor_elapsed_time() -> None:
    root = bytes.fromhex("00001000") * 6 + bytes(4)
    phase = grab._phase(root, 0, 7, 3)
    assert phase.waits == (2, 1, 2, 1, 2, 1)


@pytest.mark.skipif(not os.environ.get("MKMSZR_MKT_ROM"), reason="needs MKT ROM")
def test_air_grab_opening_takes_the_fighter_branch_and_lands_with_a_thud() -> None:
    mkt = Path(os.environ["MKMSZR_MKT_ROM"]).read_bytes()
    move = air_throw.read(mkt, 14)
    donor = body_build.Donor(mkt, 14)
    _, index, rate = move.solo_animation
    root = donor.table0[index]
    poses = body_build.donor_frames_by_phase(donor, root, set(donor.table0), 1, follow_fighter_branches=True)
    assert poses == [[0x24E4, 0x24F8]]
    assert body_build.donor_frames_by_phase(donor, root, set(donor.table0), 1) == [
        [0x17A8, 0x22EC, 0x22EC, 0x22EC],
    ]
    base = 0xA0100000
    a = Assembler(base, cached_calls=True)
    a.label("air_pick")
    a.jr_ra()
    a.nop()
    grab._emit_actions(a, move, (grab.Phase(0x100, (grab._ticks(rate),) * 2),))
    linked = a.link()
    for release in (True, False):
        m = Machine(linked, base)
        ctrl, actor = 0x80200000, 0x80201000
        m.store(host.CURRENT_CTRL, ctrl)
        m.store(ctrl + host.CTRL_ACTOR, actor)
        m.regs[REG["sp"]] = 0x80209000
        stop = m.run(a.labels["air_victim_release" if release else "air_victim_hold"])
        assert stop.target == grab.F_JUMP
        speed = (m.regs[REG["a1"]], m.regs[REG["a2"]])
        assert speed == ((0x471C6, 0x115555) if release else (0, 0))
        stop = m.run(stop.resume)
        if release:
            for expected in (grab.F_GROUND_IMPACT, grab.F_GRAB_XP, grab.F_DAMAGE, grab.F_JUMP):
                assert stop.target == expected
                stop = m.run(stop.resume)
        assert stop.target == host.F_EXIT


PICK_ARG = 0x80310000


@pytest.mark.parametrize(("tier", "grabs"), [(4, False), (5, True), (9, True)])
def test_air_grab_as_a_power_needs_its_slot_tier(tier: int, grabs: bool) -> None:
    """``air_throw_power`` (Cyber Smoke: ice_clone, owner 2026-11-30): below that slot's tier the
    press falls to the stock Block; at or above it, the grab is picked with the player's
    controller (owner save state 2026-12-01: the evaluator leaves a0 at 0, and air_pick(0) read
    address 0x654 and stopped the game thread on every Block press)."""

    from mkmszr.fighter_import import lower_special

    gate = lower_special.GATES["ice_clone"]
    base = 0xA0100000
    a = Assembler(base, cached_calls=True)
    grab._emit_press(a, gate)
    a.label("air_pick")  # stub: records its argument; a target was found
    a.li("t0", PICK_ARG)
    a.sw("a0", 0, "t0")
    a.li("v0", 1)
    a.jr("ra")
    a.nop()
    a.label("air_caster")
    a.raw(0)
    m = Machine(a.link(), base)
    ctrl = 0x80200000
    m.store(host.CURRENT_CTRL, ctrl)
    m.store(host.PLAYER_CTRL, ctrl)
    m.store(ctrl + grab.INPUT_OWNER, ctrl)
    m.store(gate, 0x28420005)  # slti v0, v0, 5 (Ice Clone's stock tier)
    m.regs[REG["sp"]], m.regs[REG["ra"]] = 0x800FE000, 0x80001000
    stop = m.run(base)
    assert stop.kind == "call" and stop.target == lower_special.F_TIER
    m.regs[REG["v0"]] = tier
    m.regs[REG["a0"]] = 0  # the evaluator spends its XP argument
    stop = m.run(stop.resume)
    expected = grab.F_INPUT_TRANSFER if grabs else grab.STOCK_BLOCK_PRESS
    assert stop.kind in ("jump", "return") and stop.target & 0x1FFFFFFF == expected & 0x1FFFFFFF  # j, or jr t9
    assert m.load(PICK_ARG) == (ctrl if grabs else 0)  # air_pick ran with the controller
