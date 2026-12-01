"""The minimap (owner, 2026-11-30): records, code, guarded composition, options and web wiring.

ROM-backed tests need ``MKMSZR_CLEAN_ROM`` (MKMSZ USA Rev. 0) and ``MKMSZR_MKT_ROM`` (MKT USA
Rev. 2).
"""

from __future__ import annotations

import hashlib
import os
import struct
from pathlib import Path

import pytest

from mkmszr.cli import _build_parser
from mkmszr.config import RandomizerConfig
from mkmszr.errors import PatchError
from mkmszr.minimap import code, render
from mkmszr.patches import minimap
from mkmszr.rom import RomImage

CLEAN = os.environ.get("MKMSZR_CLEAN_ROM")
DONOR = os.environ.get("MKMSZR_MKT_ROM")
needs_clean = pytest.mark.skipif(not CLEAN, reason="needs MKMSZR_CLEAN_ROM")
needs_roms = pytest.mark.skipif(not (CLEAN and DONOR), reason="needs MKMSZR_CLEAN_ROM and MKMSZR_MKT_ROM")

# Stock-key records, byte-identical to runtime-confirmed proof v12 (randomizer off).
STOCK_RECORD_SHA256 = {
    "Temple": "dc29204570d628ca6c3ccd8d1df4be1518dc1000eee9f7dd0047fb55af2fbd06",
    "Wind": "21a63e07671a0c617b3f47f9e3446a094c1c00da637d4ca50497b11e5cab0acc",
    "Water": "4a303d338e45488847ba84638397a69984278fdc8d1ff068be1748e3d6654dd6",
    "Earth": "59ac9c90188d1b291761d61242d72aaadd7ab5426cb18c35d2876a94fba25700",
    "Prison": "aa1e89b7787791d97374900fc168244d33923c5f2ef009a703fef0978497fa24",
    "Fire": "997a6e56089b83f7148f47ebffb01135a6491a306aa4ce3d91666dca231b74c5",
    "Bridge": "31799adad88774a8ca293d97a7017dc583b826940ffe2adbad8586a02100107c",
    "Fortress": "244af61b5bdaaf02c8161e274a5ba01849ed55c095666117b9412567278eeeca",
}


def _clean() -> bytes:
    return RomImage.load(Path(CLEAN)).original


# ---------------------------------------------------------------- pure
def test_rle_round_trip_and_run_limit() -> None:
    w, h = 40, 3
    image = bytes([render.ROOM] * 37 + [render.LINE] * 3) + bytes(range(11)) * 3 + bytes(7) + bytes([render.SHAFT] * 40)
    rows = render.rle_rows(image, w, h)
    assert all(b >> 4 <= 15 for r in rows for b in r)  # runs of 1..16
    m = render.RenderedMap(render.STAGES[0], image, 0, 0, w, h)
    rec = render.record(m, [(10, 20, render.KEY, 0x802ECE30)])
    assert render.decode_record(rec) == image
    assert len(rec) % 8 == 0
    _ox, _oy, rw, rh, items, _table, _ = struct.unpack_from(">iiHHHHH", rec, 0)
    assert (rw, rh, items) == (w, h, render.HEADER_SIZE)
    assert struct.unpack_from(">iihhI", rec, items) == (10, 20, render.KEY, 0, 0x802ECE30)
    assert rec[items + 16 : items + 32] == bytes(16)  # the list ends with a zero entry
    assert struct.unpack_from(">6i", rec, 0x14) == render.NO_REGION


def test_earth_region_is_recorded_and_moves_points() -> None:
    earth = next(s for s in render.STAGES if s.name == "Earth")
    assert render.relocated(earth.geometry_file, -9000, 0) == (-2800, 1500)
    assert render.relocated(earth.geometry_file, 0, 0) == (0, 0)
    assert render.relocated(0x65, -9000, 0) == (-9000, 0)


def test_palette_has_the_accepted_colours() -> None:
    words = render.palette_descriptor()
    assert struct.unpack_from(">I", words, 0)[0] == 16
    assert len(words) == 4 + 32
    assert words[4:6] == bytes(2)  # colour 0 is transparent


def test_resident_part_decodes() -> None:
    magic, res, size, entry, pack = 0x12345678, 0x1000, 0x9A0, 0xA03FF0C0, 0x01F00000
    words = struct.unpack(">22I", code.resident(res, size, entry, pack, magic))
    assert words[2] == code.jal_word(code.QUAD_SETUP)  # the displaced call first
    assert words[5] == (0x23 << 26) | (8 << 21) | (9 << 16) | (-res & 0xFFFF)  # lw t1, -RES(t0)
    assert words[6] & 0xFFFF == magic >> 16 and words[7] & 0xFFFF == magic & 0xFFFF
    assert words[8] >> 26 == 0x04 and 9 + (words[8] & 0xFFFF) == 15  # beq -> run
    assert words[10] & 0xFFFF == pack >> 16 and words[12] & 0xFFFF == size
    assert words[13] == code.jal_word(code.ROM_COPY)
    lo = words[16] & 0xFFFF
    assert (0xA0400000 + ((lo ^ 0x8000) - 0x8000)) & 0xFFFFFFFF == entry
    assert words[17] == (25 << 21) | (31 << 11) | 0x09  # jalr t9
    with pytest.raises(ValueError):
        code.resident(res, size, entry, pack + 0x100, magic)  # pack not 64 KiB aligned


def test_code_layout() -> None:
    blob, labels = code.emit(0xA03FF000, 0x803FF9A0, {0: (0x01F009A0, 0x300)}, 0xCAFEF00D)
    assert struct.unpack_from(">I", blob, 0)[0] == 0xCAFEF00D
    assert labels["entry"] == 0xA03FF000 + code.CODE_OFF
    assert struct.unpack_from(">II", blob, code.TABLE_OFF) == (0x01F009A0, 0x300)
    assert blob[code.PALETTE_OFF : code.PALETTE_OFF + 36] == render.palette_descriptor()
    assert len(blob) % 8 == 0


def test_config_and_cli_option() -> None:
    assert RandomizerConfig().minimap is False
    assert RandomizerConfig(minimap=True).minimap is True
    with pytest.raises(ValueError):
        RandomizerConfig(minimap=1)  # type: ignore[arg-type]
    assert _build_parser().parse_args(["in.z64", "out.z64", "--minimap"]).minimap is True
    assert _build_parser().parse_args(["in.z64", "out.z64"]).minimap is False


def test_minimap_toggle_is_wired() -> None:
    """Next to "Turn off randomizer" (owner, 2026-11-30), always available."""

    html = Path("web/index.html").read_text(encoding="utf-8")
    app = Path("web/app.js").read_text(encoding="utf-8")
    worker = Path("web/patch-worker.js").read_text(encoding="utf-8")
    row = html[html.index('class="toggle-grid randomizer-off-row"') : html.index('id="randomizerFeaturesGroup"')]
    assert 'id="randomizerOff"' in row and '<input id="minimap" type="checkbox">' in row
    assert 'const minimap = document.querySelector("#minimap");' in app
    assert "minimap: minimap.checked" in app
    assert "minimap.disabled" not in app
    assert 'pyodide.globals.set("web_minimap", Boolean(config.minimap));' in worker
    assert "minimap=bool(web_minimap)," in worker


# ---------------------------------------------------------------- ROM-backed
@needs_clean
def test_stock_records_match_the_runtime_confirmed_proof() -> None:
    clean = _clean()
    keys = minimap.stock_keys()
    for stage in render.STAGES:
        m = render.render(clean, stage)
        rec = render.record(m, minimap.stage_items(clean, stage, keys.get(stage.stage, set())))
        assert hashlib.sha256(rec).hexdigest() == STOCK_RECORD_SHA256[stage.name], stage.name


@needs_clean
def test_items_point_at_live_overlay_records() -> None:
    clean = _clean()
    for stage in render.STAGES:
        spec = render.stage_spec(stage.stage)
        items = minimap.stage_items(clean, stage, set())
        assert len(items) == len(spec.records)
        for (_x, _y, colour, live), rec in zip(items, spec.records, strict=True):
            assert colour == render.ITEM
            assert live == minimap.OVERLAY_BASE + rec.rom_base - minimap.overlay_start(clean, rec.rom_base)
            assert 0x802ECE30 <= live < 0x80300000


@needs_clean
def test_pack_layout_fits_and_identifies_itself() -> None:
    clean = _clean()
    made = minimap.build_pack(clean, minimap.stock_keys(), minimap.OFF_PACK_ROM)
    assert len(made["pack"]) <= minimap.PACK_LIMIT
    assert made["res"] <= 0x1100 and made["base_k0"] == code.TOP - made["res"]
    assert struct.unpack_from(">I", made["pack"], 0)[0] == made["magic"]
    table = struct.unpack_from(">20I", made["pack"], code.TABLE_OFF)
    for stage in render.STAGES:
        rom_at, size = table[2 * stage.stage : 2 * stage.stage + 2]
        assert made["pack"][rom_at - minimap.OFF_PACK_ROM : rom_at - minimap.OFF_PACK_ROM + size] == made["records"][stage.stage]
        assert rom_at % 8 == 0 and size % 8 == 0
    assert table[12:16] == (0, 0, 0, 0)  # stages 6 and 7: no map
    green = minimap.build_pack(clean, {2: {0}}, minimap.OFF_PACK_ROM)
    assert green["magic"] != made["magic"]  # another blob, another magic word


def _patched(*, fighter: str, randomizer: bool, minimap_on: bool) -> bytes:
    from mkmszr.patcher import patch_bytes

    mkt = Path(DONOR).read_bytes()
    config = RandomizerConfig(seed="MINIMAP-T1", fighter=fighter, randomizer=randomizer, minimap=minimap_on)
    return patch_bytes(Path(CLEAN).read_bytes(), config, fighter_donor=mkt if fighter != "sub-zero" else None).data


def _changes(before: bytes, after: bytes) -> list[tuple[int, int]]:
    spans, i = [], 0
    assert len(before) == len(after)
    while i < len(before):
        if before[i] != after[i]:
            j = i
            while j < len(before) and before[j] != after[j]:
                j += 1
            spans.append((i, j))
            i = j
        else:
            i += 1
    return spans


def _assert_only_minimap_sites(before: bytes, after: bytes, pack_rom: int) -> None:
    allowed = [
        (0x10, 0x18),  # CRC1/CRC2
        (minimap.RELEASE_TOP_ROM + 4, minimap.RELEASE_TOP_ROM + 8),
        (minimap.RESET_TOP_ROM + 4, minimap.RESET_TOP_ROM + 8),
        (minimap.HOOK_ROM, minimap.HOOK_ROM + 4),
        (minimap.RESIDENT_ROM, minimap.RESIDENT_ROM + code.RESIDENT_ROOM),
        (pack_rom, pack_rom + minimap.PACK_LIMIT),
    ]
    for s, e in _changes(before, after):
        assert any(a <= s and e <= b for a, b in allowed), (hex(s), hex(e))
    assert after[minimap.HOOK_ROM : minimap.HOOK_ROM + 4] == code.jal_word(code.RESIDENT_VA).to_bytes(4, "big")


@needs_roms
def test_randomizer_off_build_changes_only_the_minimap_sites() -> None:
    before = _patched(fighter="cyber-smoke", randomizer=False, minimap_on=False)
    after = _patched(fighter="cyber-smoke", randomizer=False, minimap_on=True)
    _assert_only_minimap_sites(before, after, minimap.OFF_PACK_ROM)
    assert len(after) == 16 * 1024 * 1024


@needs_roms
def test_randomizer_build_changes_only_the_minimap_sites() -> None:
    before = _patched(fighter="sub-zero", randomizer=True, minimap_on=False)
    after = _patched(fighter="sub-zero", randomizer=True, minimap_on=True)
    _assert_only_minimap_sites(before, after, minimap.RANDOMIZER_PACK_ROM)


@needs_clean
def test_guards_refuse_an_owned_site() -> None:
    from mkmszr.patches.base import PatchContext

    rom = RomImage.load(Path(CLEAN))
    rom.expand_output(32 * 1024 * 1024)
    with pytest.raises(PatchError, match="guard failed"):  # the resident room is legal text, not zeros
        minimap.MinimapPatch(minimap.stock_keys(), randomizer=True).apply(rom, PatchContext())
    rom = RomImage.load(Path(CLEAN))
    rom.write_bytes(minimap.OFF_PACK_ROM + 0x100, b"\0")
    with pytest.raises(PatchError, match="not free"):
        minimap.MinimapPatch(minimap.stock_keys(), randomizer=False).apply(rom, PatchContext())
    rom = RomImage.load(Path(CLEAN))
    minimap.MinimapPatch(minimap.stock_keys(), randomizer=False).apply(rom, PatchContext())
    with pytest.raises(PatchError):  # applied twice: its own sites are owned now
        minimap.MinimapPatch(minimap.stock_keys(), randomizer=False).apply(rom, PatchContext())
