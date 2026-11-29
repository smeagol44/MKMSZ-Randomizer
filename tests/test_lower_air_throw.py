from __future__ import annotations

from types import SimpleNamespace

import pytest
from mips_eval import Machine

from mkmszr.fighter_import import host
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
