from __future__ import annotations

import pytest

from mkmszr.errors import PatchError
from mkmszr.patches import mana_upgrade as mu
from mkmszr.resource_materialization import GlobalMaterializationPlan, MaterializationAssignment

STATE = 0xA01AF7D0
CALLER_SP = 0x800FE000


def _plan(assignments, temple=None) -> GlobalMaterializationPlan:
    return GlobalMaterializationPlan(
        assignments=tuple(MaterializationAssignment(*a) for a in assignments),
        placements=(),
        temple_special_item_key=temple,
    )


def _restart(locations, words: dict[int, int]) -> int:
    """Run the module as the bar process calls it; returns the countdown it stores."""

    from mips_eval import Machine

    m = Machine(mu.build_module(locations), mu.MODULE_K0)
    for offset, value in words.items():
        m.store(STATE + offset, value)
    m.store(CALLER_SP + 0x24, 0xDEAD)
    m.regs[29], m.regs[31], m.regs[2], m.regs[12] = CALLER_SP, 0x8005C3E0, 0x800A0000, 0x1234
    m.regs[10] = 0x5555  # t2, saved and restored
    stop = m.run(mu.MODULE_K0)
    assert (stop.kind, stop.target) == ("return", 0x8005C3E0)
    assert m.regs[29] == CALLER_SP and m.regs[2] == 0x800A0000 and m.regs[10] == 0x5555
    value = m.load(CALLER_SP + 0x24)
    return value - (1 << 32) if value & 0x80000000 else value


def test_mana_locations_map_to_their_collected_bits() -> None:
    plan = _plan([(0, 0, "mana"), (0, 1, "herbs"), (9, 6, "mana"), (5, 3, "mana")])
    # Temple +0x24, Fortress +0x3C, Fire +0x20 (pickup_persistence.STAGE_DESCRIPTORS).
    assert mu.mana_locations(plan) == ((0x20, 3), (0x24, 0), (0x3C, 6))
    assert mu.mana_locations(_plan([], temple="mana")) == ((0x10, 0),)


def test_more_mana_than_the_ladder_is_refused() -> None:
    with pytest.raises(PatchError):
        mu.mana_locations(_plan([(0, i, "mana") for i in range(4)]))


def test_each_collected_spark_shortens_the_countdown() -> None:
    locations = ((0x24, 0), (0x24, 1), (0x3C, 6))
    assert _restart(locations, {}) == 3  # stock: a point every 5 passes
    assert _restart(locations, {0x24: 0b10}) == 2  # 8 ticks
    assert _restart(locations, {0x24: 0b11}) == 1  # 6 ticks
    assert _restart(locations, {0x24: 0b11, 0x3C: 1 << 6}) == 0  # 4 ticks
    assert _restart(locations, {0x24: ~0b11 & 0xFFFFFFFF, 0x3C: ~(1 << 6) & 0xFFFFFFFF}) == 3


def test_no_mana_in_the_pool_keeps_stock_recharge() -> None:
    assert _restart((), {0x24: 0xFFFFFFFF}) == 3


def test_module_fits_its_slice_below_lifecycle() -> None:
    code = mu.build_module(((0x24, 0), (0x24, 1), (0x3C, 6)))
    assert len(code) == mu.MODULE_ALLOC_SIZE
    assert mu.MODULE_K0 == 0x801B0990 and mu.MODULE_ROM == 0x00F69170
    assert mu.MODULE_K0 + mu.MODULE_ALLOC_SIZE <= 0x801B0A60
    assert code[-4:] == bytes(r + 1 for r in mu.RESTART_BY_LEVEL)
