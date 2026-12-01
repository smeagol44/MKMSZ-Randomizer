"""Rope attachment: the companion actor's 32x64 texture slot only ever receives a transparent 8x8
frame (user save state 2026-12-01: Rayden's full-body frame overflowed the slot into the
minimap's reserved block on a rope).

ROM-backed tests need ``MKMSZR_CLEAN_ROM`` and ``MKMSZR_MKT_ROM``.
"""

from __future__ import annotations

import os
import struct
from pathlib import Path

import pytest

from mkmszr.config import RandomizerConfig
from mkmszr.data.addresses import FILE_TABLE_ENTRY_SIZE, FILE_TABLE_ROM
from mkmszr.fighter_import import attachment
from mkmszr.fighter_import.body_build import TYPE_END, transparent_rope_companion

CLEAN = os.environ.get("MKMSZR_CLEAN_ROM")
DONOR = os.environ.get("MKMSZR_MKT_ROM")
needs_roms = pytest.mark.skipif(not (CLEAN and DONOR), reason="needs MKMSZR_CLEAN_ROM and MKMSZR_MKT_ROM")
COMPANION_SLOT_BYTES = 0x20 * 0x40  # 0x8001C2B4(0x20, 0x40) at 0x8002ED54


def _file_with_pairs(owner: int = 0x1000) -> bytearray:
    data = bytearray(b"\xff" * TYPE_END)
    for off in attachment.ATTACHMENT_PAIRS:
        data[off : off + 12] = struct.pack(">3I", attachment.TOKEN_COMPANION, owner, owner)
    return data


def test_pairs_point_at_a_transparent_frame_in_the_free_tail() -> None:
    data, owned, log = _file_with_pairs(), set(), []
    at = 0x40000
    end = transparent_rope_companion(data, at, owned, log)
    blob, shape = attachment.companion_frame(at)
    assert data[at : at + len(blob)] == blob and end == at + len(blob)
    for off in attachment.ATTACHMENT_PAIRS:
        assert struct.unpack_from(">3I", data, off) == (attachment.TOKEN_COMPANION, shape, 0x1000)
        assert off + 4 in owned
    assert log


def test_occupied_tail_or_missing_pair_is_refused() -> None:
    data = _file_with_pairs()
    data[0x40010] = 0
    with pytest.raises(ValueError, match="no free room"):
        transparent_rope_companion(data, 0x40000, set(), [])
    data = _file_with_pairs()
    data[attachment.ATTACHMENT_PAIRS[3] + 3] = 2
    with pytest.raises(ValueError, match="no rope companion pair"):
        transparent_rope_companion(data, 0x40000, set(), [])


@needs_roms
@pytest.mark.parametrize("fighter", ["sektor", "reptile", "rayden", "cyber-smoke"])
def test_product_fighters_bind_only_the_transparent_companion(fighter: str) -> None:
    from mkmszr.patcher import patch_bytes

    config = RandomizerConfig(seed="ROPE-1", fighter=fighter, randomizer=False)
    rom = patch_bytes(Path(CLEAN).read_bytes(), config, fighter_donor=Path(DONOR).read_bytes()).data
    base = struct.unpack_from(">I", rom, FILE_TABLE_ROM + 0x87 * FILE_TABLE_ENTRY_SIZE)[0]
    for off in attachment.ATTACHMENT_PAIRS:
        token, companion, owner = struct.unpack_from(">3I", rom, base + off)
        assert token == attachment.TOKEN_COMPANION and companion != owner
        descriptor = struct.unpack_from(">I", rom, base + companion)[0]
        image, size = struct.unpack_from(">II", rom, base + descriptor)
        w, h = size >> 16, size & 0xFFFF
        assert (w, h) == attachment.COMPANION_SIZE and w * h <= COMPANION_SLOT_BYTES
        assert set(rom[base + image + 4 : base + image + 4 + w * h]) == {0}  # transparent
