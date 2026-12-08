"""Cryo Overdrive, every imported fighter's passive power (owner, 2026-12-08)."""

from __future__ import annotations

import os

import pytest

from mkmszr.fighter_import import cryo_overdrive as cryo
from mkmszr.fighter_import.mips import Assembler

CLEAN, MKT = os.environ.get("MKMSZR_CLEAN_ROM"), os.environ.get("MKMSZR_MKT_ROM")
needs_roms = pytest.mark.skipif(not (CLEAN and MKT), reason="needs MKMSZR_CLEAN_ROM and MKMSZR_MKT_ROM")
BASE = 0xA01B0000


def _emit(shared: bytes | None = None) -> tuple[bytes, dict[str, int]]:
    a = Assembler(BASE, cached_calls=True)
    cryo.emit(a, shared)
    return a.link(), a.labels


def _words(blob: bytes, off: int, n: int) -> list[int]:
    return [int.from_bytes(blob[off + 4 * k : off + 4 * k + 4], "big") for k in range(n)]


def test_record_is_the_runtime_confirmed_v04_command() -> None:
    blob, labels = _emit()
    t = labels["cryo_table"] - BASE
    assert _words(blob, t, 11) == [0x000C000C, 0, labels["cryo_cond"], 0, 0x003C0009, 0x00090000,
                                   0, 0x00000008, 0x00080000, 0, 0]  # fmt: skip
    assert blob[t + cryo.RECORD : t + cryo.RECORD + 2] == b"\0\0"  # the table ends


def test_shared_record_follows_and_is_checked() -> None:
    record = bytes.fromhex("000c000c") + bytes(range(4, cryo.RECORD))
    blob, labels = _emit(record)
    t = labels["cryo_table"] - BASE
    assert blob[t + cryo.RECORD : t + 2 * cryo.RECORD] == record
    assert blob[t + 2 * cryo.RECORD : t + 2 * cryo.RECORD + 2] == b"\0\0"
    with pytest.raises(cryo.CryoError):
        _emit(bytes.fromhex("00100010") + bytes(cryo.RECORD - 4))


def test_pulse_never_returns_to_neutral() -> None:
    tab = cryo.pulse_table()
    assert len(tab) == 4 * cryo.PULSE_LEN
    colours = [tab[i : i + 3] for i in range(0, len(tab), 4)]
    assert all(c[2] > c[0] and c[2] >= 0xC8 for c in colours)  # blue dominant, never vanilla 0x80 grey
    assert colours[0] == bytes(cryo.PULSE_KEYS[0])


def test_hit_seam_keeps_registers_and_frame() -> None:
    blob, labels = _emit()
    hit = labels["cryo_hit"] - BASE
    code = _words(blob, hit, (len(blob) - hit) // 4)
    assert code[0] == cryo.HIT_STOCK and code[1] == cryo.HIT_NEXT  # the stock reaction byte first
    written = {(w >> 16) & 0x1F for w in code if w >> 26 in (0x08, 0x09, 0x0D, 0x0F, 0x23)}  # rt of addi/addiu/ori/lui/lw
    assert written <= {2, 24, 25}  # v0, t8, t9
    assert 0xA7A00036 in code  # sh zero, 0x36(sp): the core's damage halfword
    assert all(w >> 26 != 3 for w in code)  # no calls


def _rom(size: int = 0x100000) -> tuple[bytearray, bytes]:
    clean = bytearray(size)
    site, slot = cryo.HIT_SITE - cryo.VA_TO_ROM, cryo.RUN_PRESS_SLOT - cryo.VA_TO_ROM
    clean[site : site + 8] = cryo.HIT_STOCK.to_bytes(4, "big") + cryo.HIT_NEXT.to_bytes(4, "big")
    clean[slot : slot + 4] = cryo.STOCK_RUN_PRESS.to_bytes(4, "big")
    return bytearray(clean), bytes(clean)


def test_install_writes_both_guarded_sites() -> None:
    rom, clean = _rom()
    labels = {"cryo_hit": 0xA01B0394, "cryo_run": 0xA01B00B4}
    cryo.install(rom, clean, labels)
    site = cryo.HIT_SITE - cryo.VA_TO_ROM
    assert int.from_bytes(rom[site : site + 4], "big") == 0x0C000000 | ((0xA01B0394 >> 2) & 0x03FFFFFF)
    slot = cryo.RUN_PRESS_SLOT - cryo.VA_TO_ROM
    assert int.from_bytes(rom[slot : slot + 4], "big") == 0xA01B00B4
    with pytest.raises(cryo.CryoError):
        cryo.install(rom, clean, labels)  # no longer stock


def test_production_gate_replays_the_stock_reaction_byte() -> None:
    a = Assembler(0xA01B3100, cached_calls=True)
    a.label("slot")
    a.raw(0)
    a.label("gate")
    cryo.emit_hit_gate(a, "slot")
    blob = a.link()
    words = _words(blob, 4, len(blob) // 4 - 1)
    assert words[-3:] == [cryo.HIT_STOCK, 0x03E00008, cryo.HIT_NEXT]


@needs_roms
@pytest.mark.parametrize("name", ["reptile", "cyber-smoke", "rayden", "sektor"])
def test_every_imported_fighter_has_it(name: str) -> None:
    from pathlib import Path

    from mkmszr.fighter_import import fighter_build as fb

    clean, mkt = Path(CLEAN).read_bytes(), Path(MKT).read_bytes()  # type: ignore[arg-type]
    made = fb.full_build(clean, mkt, name)
    site = cryo.HIT_SITE - cryo.VA_TO_ROM
    jal = int.from_bytes(made.rom[site : site + 4], "big")
    assert jal >> 26 == 3
    hit = ((jal & 0x03FFFFFF) << 2) - (made.link_va & 0x0FFFFFFF)
    assert made.payload[hit : hit + 8] == bytes.fromhex("9562000800021202")
    slot = cryo.RUN_PRESS_SLOT - cryo.VA_TO_ROM
    run = int.from_bytes(made.rom[slot : slot + 4], "big") - made.link_va
    assert 0 < run < len(made.payload) <= fb.PAYLOAD_LIMIT
    prod = fb.production(clean, mkt, name)
    assert hex(site) in prod.manifest["jal_sites"]
