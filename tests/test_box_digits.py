"""Box indicator style B (owner, 2026-11-30), executed with the repo's MIPS evaluator."""

from __future__ import annotations

from mips_eval import Machine

from mkmszr.patches import box_digits as bd

SP = 0x800FE000
RETURN = 0x8005CDD4  # after the hook at 0x8005CDCC


def _run(active: int) -> list[tuple[int, int, int, int, int]]:
    m = Machine(bd.build_routine(), bd.ROUTINE_K1)
    word = bd.ACTIVE_BOX_VA & ~3
    m.store(word, active << (8 * (3 - (bd.ACTIVE_BOX_VA & 3))))
    m.regs[29], m.regs[31], m.regs[4], m.regs[16] = SP, RETURN, 0, 0x5150
    calls = []
    stop = m.run(bd.ROUTINE_K1)
    while stop.kind == "call":
        calls.append((stop.target, m.regs[4], m.regs[5], m.regs[6], m.regs[7]))
        if stop.target != bd.QUAD_SETUP_VA:
            calls[-1] = (*calls[-1][:1], *calls[-1][1:], m.load(m.regs[29] + 0x10))[:5]
        stop = m.run(stop.resume)
    assert (stop.kind, stop.target) == ("return", RETURN)
    assert m.regs[29] == SP and m.regs[16] == 0x5150
    return calls


def test_box_then_four_digits_with_the_active_one_lit() -> None:
    text = bd.ROUTINE_K1 + bd.ROUTINE_SIZE - 4
    for active in range(4):
        calls = _run(active)
        assert calls[0][:2] == (bd.QUAD_SETUP_VA, 0)  # the displaced stock call, a0 untouched
        assert calls[1] == (bd.TEXT_DRAW_VA, text, bd.BOX_X, bd.BOX_Y, 2)
        digits = calls[2:]
        assert [c[0] for c in digits] == [bd.GLYPH_DRAW_VA] * 4
        drawn = {c[2] - bd.DIGIT_ONE: (c[1], c[3], c[4]) for c in digits}
        for n in range(4):
            palette = bd.BLUE_PALETTE if n == active else bd.GREY_PALETTE
            assert drawn[n] == (palette, bd.DIGITS_X + 8 * n, bd.BOX_Y)


def test_routine_fits_the_runtime_v2_tail_and_ends_with_its_text() -> None:
    routine = bd.build_routine()
    assert len(routine) == bd.ROUTINE_SIZE == 0xD0
    assert routine.endswith(b"BOX\x00")
    assert (bd.ROUTINE_K1, bd.ROUTINE_ROM) == (0xA01AF700, 0x00F102E0)
    assert len(bd.build_trampoline()) == 16
