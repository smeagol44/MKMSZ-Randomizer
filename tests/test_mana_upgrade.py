from __future__ import annotations

import pytest

from mkmszr.errors import PatchError
from mkmszr.patches import mana_upgrade as mu
from mkmszr.resource_materialization import GlobalMaterializationPlan, MaterializationAssignment

STATE = 0xA01AF7D0
CALLER_SP = 0x800FE000
LOCATIONS = ((0x24, 0), (0x24, 1), (0x3C, 6))


def _plan(assignments, temple=None) -> GlobalMaterializationPlan:
    return GlobalMaterializationPlan(
        assignments=tuple(MaterializationAssignment(*a) for a in assignments),
        placements=(),
        temple_special_item_key=temple,
    )


def _machine(words: dict[int, int], locations=LOCATIONS):
    from mips_eval import Machine

    module, marks = mu.build_module()
    m = Machine(module, mu.MODULE_K0)
    counter = Machine(mu.build_counter(locations), mu.COUNT_K0, mem=m.mem, regs=m.regs)
    for offset, value in words.items():
        m.store(STATE + offset, value)
    return m, counter, marks


def _call_counter(m, counter, stop):
    assert (stop.kind, stop.target) == ("call", mu.COUNT_K0)
    back = counter.run(mu.COUNT_K0)
    assert (back.kind, back.target) == ("return", stop.resume)
    return m.run(stop.resume)


def _restart(words: dict[int, int], locations=LOCATIONS) -> int:
    """Run the recharge entry as the bar process calls it; returns the countdown it stores."""

    m, counter, _ = _machine(words, locations)
    m.store(CALLER_SP + 0x24, 0xDEAD)
    m.regs[29], m.regs[31], m.regs[2] = CALLER_SP, 0x8005C3E0, 0x800A0000
    stop = _call_counter(m, counter, m.run(mu.MODULE_K0))
    assert (stop.kind, stop.target) == ("return", 0x8005C3E0)
    assert m.regs[29] == CALLER_SP and m.regs[2] == 0x800A0000  # the stock delay slot's v0
    value = m.load(CALLER_SP + 0x24)
    return value - (1 << 32) if value & 0x80000000 else value


def _marks(words: dict[int, int]) -> list[tuple[int, int, int, int]]:
    """Run the marks entry; returns the glyphs drawn (palette, id, x, y)."""

    m, counter, marks = _machine(words)
    m.regs[29], m.regs[31], m.regs[4] = CALLER_SP, 0x8005CEFC, 0
    m.regs[16], m.regs[17] = 0x1111, 0x2222  # s0/s1, preserved
    drawn = []
    stop = m.run(marks)
    assert (stop.kind, stop.target) == ("call", mu.QUAD_SETUP_VA)  # the displaced call first
    assert m.regs[4] == 0
    stop = _call_counter(m, counter, m.run(stop.resume))
    while stop.kind == "jump":  # the glyph helper's tail call
        assert stop.target == mu.GLYPH_DRAW_VA
        assert m.load(m.regs[29] + 0x10) == 0
        drawn.append((m.regs[4], m.regs[5], m.regs[6], m.regs[7]))
        stop = m.run(m.regs[31])
    assert (stop.kind, stop.target) == ("return", 0x8005CEFC)
    assert m.regs[29] == CALLER_SP and (m.regs[16], m.regs[17]) == (0x1111, 0x2222)
    return drawn


def test_mana_locations_map_to_their_collected_bits() -> None:
    plan = _plan([(0, 0, "mana"), (0, 1, "herbs"), (9, 6, "mana"), (5, 3, "mana")])
    # Temple +0x24, Fortress +0x3C, Fire +0x20 (pickup_persistence.STAGE_DESCRIPTORS).
    assert mu.mana_locations(plan) == ((0x20, 3), (0x24, 0), (0x3C, 6))
    assert mu.mana_locations(_plan([], temple="mana")) == ((0x10, 0),)


def test_more_mana_than_the_ladder_is_refused() -> None:
    with pytest.raises(PatchError):
        mu.mana_locations(_plan([(0, i, "mana") for i in range(4)]))


def test_each_collected_spark_shortens_the_countdown() -> None:
    assert _restart({}) == 3  # stock: a point every 5 passes (10 ticks)
    assert _restart({0x24: 0b10}) == 2  # 8 ticks
    assert _restart({0x24: 0b11}) == 1  # 6 ticks
    assert _restart({0x24: 0b11, 0x3C: 1 << 6}) == 0  # 4 ticks
    assert _restart({0x24: ~0b11 & 0xFFFFFFFF, 0x3C: ~(1 << 6) & 0xFFFFFFFF}) == 3


def test_no_mana_in_the_pool_keeps_stock_recharge() -> None:
    assert _restart({0x24: 0xFFFFFFFF}, locations=()) == 3


def _pixels(glyphs) -> set[tuple[int, int]]:
    """Body pixels of the drawn glyphs (shadows are transparent in the marks' palette)."""

    body = {mu.GLYPH_TICK: ((0, 0), (0, 1)), mu.GLYPH_MINUS: ((0, 0), (1, 0)), mu.GLYPH_DOT: ((0, 0),)}
    return {(x + dx, y + dy) for _p, glyph, x, y in glyphs for dx, dy in body[glyph]}


def test_one_blue_plus_per_spark_next_to_the_bar() -> None:
    assert _marks({}) == []
    x, y = mu.MARKS_X, mu.MARKS_Y
    one = _marks({0x24: 0b01})
    assert {g[0] for g in one} == {mu.MARK_PALETTE_K1}
    cross = {(x, y + i) for i in range(5)} | {(x + i, y + 2) for i in range(-2, 3)}
    assert _pixels(one) == cross  # a 5x5 "+" centred on (x, y + 2)
    three = _marks({0x24: 0b11, 0x3C: 1 << 6})
    assert _pixels(three) == {(px + k * mu.MARK_STEP, py) for k in range(3) for px, py in cross}


def test_marks_palette_has_transparent_shadow() -> None:
    slot = mu.build_counter(LOCATIONS)
    at = mu.MARK_PALETTE_K0 - mu.COUNT_K0
    colour = lambda i: int.from_bytes(slot[at + 4 + 2 * i : at + 6 + 2 * i], "big")
    assert (colour(0), colour(1), colour(15)) == (0, mu.ICE_BLUE, 0)


def test_modules_fit_their_slices() -> None:
    module, marks = mu.build_module()
    assert len(module) == mu.MODULE_ALLOC_SIZE == 0xD0
    assert mu.MODULE_K0 == 0x801B0990 and mu.MODULE_ROM == 0x00F69170
    assert mu.MODULE_K0 + mu.MODULE_ALLOC_SIZE == 0x801B0A60  # lifecycle v06
    assert mu.MODULE_K0 < marks < mu.MODULE_K0 + mu.MODULE_ALLOC_SIZE
    assert len(mu.build_counter(LOCATIONS)) == mu.COUNT_ALLOC_SIZE == 0x60
    assert (mu.COUNT_K0, mu.COUNT_ROM) == (0x801B0880, 0x00F69060)
    assert mu.COUNT_K0 + mu.COUNT_ALLOC_SIZE == 0x801B08E0  # the Temple special-check module
