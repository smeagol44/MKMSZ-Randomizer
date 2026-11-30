"""The effects' texture-slot pool (fighter_import.effects.emit_slot_pool), executed."""

from __future__ import annotations

from mips_eval import Machine

from mkmszr.fighter_import import effects
from mkmszr.fighter_import.mips import Assembler

BASE = 0xA01B4000
SP = 0x80500000


class World:
    """The pool helpers with the stock acquire/release stubbed as the game's allocator behaves."""

    def __init__(self) -> None:
        a = Assembler(BASE, cached_calls=True)
        effects.emit_slot_pool(a, entries=3)
        self.labels = dict(a.labels)
        self.m = Machine(a.link(), BASE)
        self.next_id = 0x210
        self.acquired: list[int] = []
        self.released: list[int] = []

    def h(self, address: int, value: int) -> None:
        word = self.m.load(address & ~3)
        shift = 16 if (address & 2) == 0 else 0
        self.m.store(address & ~3, (word & ~(0xFFFF << shift)) | ((value & 0xFFFF) << shift))

    def stock_acquire(self) -> int:
        slot = self.next_id
        self.next_id += 1
        self.h(effects.F_SLOT_RECORDS + slot * 16 + 0xE, 1)
        self.m.store(effects.F_SLOT_BACKING + slot * 4, 0x80340000 + slot * 0x400)
        self.acquired.append(slot)
        return slot

    def acquire(self, w: int, h: int) -> int:
        m = self.m
        m.regs[29], m.regs[31], m.regs[4], m.regs[5] = SP, 0x80001000, w, h
        stop = m.run(self.labels["fx_pool_acquire"])
        if stop.kind == "call":
            assert stop.target == effects.F_SLOT_ACQUIRE and (m.regs[4], m.regs[5]) == (w, h)
            m.regs[2] = self.stock_acquire()
            stop = m.run(stop.resume)
        assert (stop.kind, stop.target) == ("return", 0x80001000) and m.regs[29] == SP
        return m.regs[2]

    def release(self, slot: int) -> None:
        m = self.m
        m.regs[31], m.regs[4] = 0x80001000, slot
        stop = m.run(self.labels["fx_pool_release"])
        if stop.target == effects.F_SLOT_RELEASE:  # an unpooled slot: tail call (jr t9) to the stock release
            assert stop.kind in ("jump", "return") and m.regs[4] == slot
            self.released.append(slot)
        else:
            assert (stop.kind, stop.target) == ("return", 0x80001000)


def test_a_released_effect_slot_is_reused_without_new_storage() -> None:
    w = World()
    first = w.acquire(32, 32)
    w.release(first)
    assert w.released == []  # kept: the slot stays allocated
    assert w.acquire(32, 32) == first
    assert w.acquired == [first]


def test_live_slots_are_not_shared_and_sizes_are_kept_apart() -> None:
    w = World()
    one, two = w.acquire(32, 32), w.acquire(32, 32)
    small = w.acquire(16, 16)
    assert len({one, two, small}) == 3 and w.acquired == [one, two, small]
    w.release(two)
    assert w.acquire(16, 16) not in (two,)  # a free slot of another size is not handed out


def test_a_stale_entry_after_a_slot_reset_takes_a_new_slot() -> None:
    w = World()
    first = w.acquire(32, 32)
    w.release(first)
    w.h(effects.F_SLOT_RECORDS + first * 16 + 0xE, 0)  # the stage's slot reset
    again = w.acquire(32, 32)
    assert again != first and w.acquired == [first, again]
    w.release(again)
    assert w.acquire(32, 32) == again  # the stale entry now holds the new slot


def test_a_full_pool_falls_back_to_plain_slots() -> None:
    w = World()
    held = [w.acquire(32, 32) for _ in range(3)]
    extra = w.acquire(32, 32)  # no free entry: an unpooled slot
    w.release(extra)
    assert w.released == [extra]
    w.release(held[0])
    assert w.released == [extra]
