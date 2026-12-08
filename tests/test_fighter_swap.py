"""Fighter swap (``--fighter sektor``): configuration, CLI, classification tables and guards.

Synthetic tests always run. The ROM-backed acceptance tests run when the clean ROMs are
supplied through ``MKMSZR_CLEAN_ROM`` (MKMSZ USA Rev. 0) and ``MKMSZR_MKT_ROM`` (MKT USA
Rev. 2); CI has no ROMs, so they are skipped there.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from mkmszr.cli import _build_parser, main
from mkmszr.config import GameSettingsConfig, OutfitConfig, RandomizerConfig
from mkmszr.errors import PatchError, RomValidationError
from mkmszr.patcher import build_pipeline
from mkmszr.patches import fighter_swap as fs
from mkmszr.patches.base import PatchContext
from mkmszr.rom import RomImage

# Sektor build v62 (v61 + combo knockback finishers at 10 damage, owner 2026-11-11; differs from
# v61 ad2ceb4b... only in ROM 0xB1A3A and the CRCs) linked for the production pool tail
# (fighter_import.sektor_build). v60 was 28e034af...; composition proof v13 (v60) e1f83b25...
SEKTOR_BUILD_SHA256 = "e35df9c55330ff6d2ce2d19fab7c357c421e3b0884f3a4a7826ca62df95240c4"
# --fighter sektor --seed SEKTOR-PROD-1 --debug-all-keys (composition v13's config). Since SMRE step 3
# (2026-11-27) Sektor is built from his description (fighters/sektor.json: SMRE proofs v01-v15 with the
# product's slots, costs, Super Slide tier, help, icons and outfit). The legacy build v62's output
# was 0c739f81... (v61: 7fe0ed36...).
# Since 2026-11-29 the host enters the knockdown at his own lying frame (the pit fall's pose on
# the ground, common_moves.knockdown_entries); before: 36d00d33...
# Since 2026-11-30 the first Scorpion's palette (type 0x12) takes the fighter's colours; before: cd620a98...
# Since 2026-11-30 the Inventory HUD reloads its data when its arena block was reused; before: f79e2655...
# 2026-11-30: every randomizer build carries the Mana recharge upgrade (before: b96ad250...)
# 2026-11-30: the Mana marks by the Ice bar, then BOX 1 2 3 4, then shadowless 5x5 marks
# (before: b8cabc6b..., cd46348a..., 751a2d3d...)
# 2026-11-30: Sektor's effects reuse a per-stage texture-slot pool (description effect_slot_pool;
# his missile trail walked texture storage down). Before: SEKTOR_CLI_UNPOOLED_SHA256.
# 2026-12-01: the rope companion draws a transparent 8x8 frame (body_build.ROPE_COMPANION; the
# full-body frame overflowed its 32x64 slot); before: 0b8b9803...
# 2026-12-08: Cryo Overdrive for every imported fighter (before: ebd5ae90...)
SEKTOR_CLI_SHA256 = "45ea03194b479d3ea0063832cf03cd3fe10bf368dba224d02259ebfe0019e4b2"
SEKTOR_CLI_UNPOOLED_SHA256 = "35d0003f98b02414217371696285529157800c364a4d613a8bed2d6e6e94e4e9"


def test_config_accepts_the_fighters_and_requires_classic_specials() -> None:
    assert RandomizerConfig().fighter == "sub-zero"
    assert RandomizerConfig(fighter="sektor").fighter == "sektor"
    assert RandomizerConfig(fighter="reptile").fighter == "reptile"
    assert RandomizerConfig(fighter="cyber-smoke").fighter == "cyber-smoke"
    assert RandomizerConfig(fighter="reptile", outfit=OutfitConfig(mode="red")).fighter == "reptile"
    assert RandomizerConfig(fighter="rayden", outfit=OutfitConfig(mode="green")).fighter == "rayden"
    assert RandomizerConfig(fighter="sektor", outfit=OutfitConfig(mode="red")).fighter == "sektor"
    assert RandomizerConfig(fighter="cyber-smoke", outfit=OutfitConfig(mode="red")).fighter == "cyber-smoke"
    with pytest.raises(ValueError):
        RandomizerConfig(fighter="scorpion")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="CLASSIC"):
        RandomizerConfig(fighter="sektor", game_settings=GameSettingsConfig(specials_modern=True))
    modern_ok = RandomizerConfig(game_settings=GameSettingsConfig(specials_modern=True))
    assert modern_ok.fighter == "sub-zero"


def test_cli_fighter_option() -> None:
    parser = _build_parser()
    assert parser.parse_args(["in.z64", "out.z64"]).fighter == "sub-zero"
    assert parser.parse_args(["in.z64", "out.z64", "--fighter", "sektor"]).fighter == "sektor"
    assert parser.parse_args(["in.z64", "out.z64", "--fighter", "reptile"]).fighter == "reptile"
    assert parser.parse_args(["in.z64", "out.z64", "--fighter", "rayden"]).fighter == "rayden"
    assert parser.parse_args(["in.z64", "out.z64", "--fighter", "cyber-smoke"]).fighter == "cyber-smoke"
    with pytest.raises(SystemExit):
        parser.parse_args(["in.z64", "out.z64", "--fighter", "kano"])
    with pytest.raises(SystemExit):
        main(["in.z64", "out.z64", "--fighter", "sektor"])  # no --mkt-rom


def test_pipeline_needs_a_valid_donor_and_puts_the_swap_last() -> None:
    config = RandomizerConfig(seed="X", fighter="sektor")
    with pytest.raises(PatchError, match="donor"):
        build_pipeline(config)
    with pytest.raises(RomValidationError):
        build_pipeline(config, fighter_donor=bytes(16))
    assert all(p.name != "fighter-swap" for p in build_pipeline(RandomizerConfig(seed="X")).patches)


def test_every_importable_fighter_is_described() -> None:
    """Since SMRE step 3 (2026-11-27) Sektor is built from his description as Reptile and Rayden;
    the legacy transplant lists are gone."""

    assert set(fs.DESCRIBED) == set(fs.FIGHTERS) - {"sub-zero"}
    assert fs.TAIL[1] <= fs.OUTPUT_SIZE and fs.TAIL[0] >= fs.CLEAN_SIZE


def test_changed_words_scan() -> None:
    a = bytes(0x3000)
    b = bytearray(a)
    for off in (0, 0x1FFC, 0x2004):
        b[off + 1] = 1
    assert list(fs._changed_words(a, bytes(b), len(a))) == [0, 0x1FFC, 0x2004]


def test_swap_rejects_unknown_fighters_and_short_output() -> None:
    rom = RomImage(bytearray(16), bytes(16))
    with pytest.raises(PatchError, match="cannot be imported"):
        fs.FighterSwapPatch("kano", b"").apply(rom, PatchContext())
    with pytest.raises(PatchError, match="32 MiB"):
        fs.FighterSwapPatch("sektor", b"").apply(rom, PatchContext())


# ---------------------------------------------------------------- ROM-backed

CLEAN = os.environ.get("MKMSZR_CLEAN_ROM")
DONOR = os.environ.get("MKMSZR_MKT_ROM")
needs_roms = pytest.mark.skipif(not (CLEAN and DONOR), reason="needs MKMSZR_CLEAN_ROM and MKMSZR_MKT_ROM")


@needs_roms
def test_sektor_build_matches_the_proof_line(monkeypatch: pytest.MonkeyPatch) -> None:
    from mkmszr.fighter_import import body_build
    from mkmszr.fighter_import.sektor_build import build

    monkeypatch.setattr(body_build, "ROPE_COMPANION", False)  # the legacy line places its own

    made = build(Path(CLEAN).read_bytes(), Path(DONOR).read_bytes(), fixed_va=fs.FIXED_VA)
    assert hashlib.sha256(made["rom"]).hexdigest() == SEKTOR_BUILD_SHA256
    assert made["manifest"]["fixed_va"] == fs.FIXED_VA


@needs_roms
def test_cli_sektor_build_is_pinned(tmp_path: Path) -> None:
    out = tmp_path / "sektor.z64"
    assert main(["--mkt-rom", DONOR, "--seed", "SEKTOR-PROD-1", "--debug-all-keys",
                 "--fighter", "sektor", CLEAN, str(out)]) == 0  # fmt: skip
    assert hashlib.sha256(out.read_bytes()).hexdigest() == SEKTOR_CLI_SHA256


@needs_roms
def test_without_the_slot_pool_the_sektor_build_is_the_earlier_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mkmszr.fighter_import import body_build, effects

    monkeypatch.setattr(effects, "SLOT_POOL", False)
    monkeypatch.setattr(body_build, "ROPE_COMPANION", False)  # the pin predates it
    _no_cryo(monkeypatch)  # and Cryo Overdrive
    out = tmp_path / "sektor.z64"
    assert main(["--mkt-rom", DONOR, "--seed", "SEKTOR-PROD-1", "--debug-all-keys",
                 "--fighter", "sektor", CLEAN, str(out)]) == 0  # fmt: skip
    assert hashlib.sha256(out.read_bytes()).hexdigest() == SEKTOR_CLI_UNPOOLED_SHA256


# Reptile through the product option: the CLI output equals the owner-validated composition
# proof v03 byte for byte (Runtime-confirmed bounded, owner 2026-11-13: the forceball no longer
# hangs on the Temple monk).
# Since Reptile specials proof v23 (owner, 2026-11-26: "Acid spit works now"): the same with Acid
# Spit's splash on the enemy hit, MKT's flip and mirrored art (composition v03 was 31c22f52...).
# Since SMRE step 1 (owner, 2026-11-27): the forceballs no longer turn at the start, pure MKT
# (with the turn: 96fbf32a...).
# Since 2026-11-30 the first Scorpion's palette (type 0x12) takes the fighter's colours; before: 1296f815...
# Since 2026-11-30 the Inventory HUD reloads its data when its arena block was reused; before: c12abc5c...
# 2026-11-30: Mana recharge upgrade; Invisibility cancels on recast and pauses Ice recharge
# (before: e8cfdd7d...)
# 2026-11-30: the Mana marks by the Ice bar, then BOX 1 2 3 4, then shadowless 5x5 marks
# (before: b128905e..., 14c4aad7..., 690cc83f...)
# 2026-12-01: the rope companion draws a transparent 8x8 frame (before: 897c8e7b...)
# 2026-12-08: Cryo Overdrive for every imported fighter; without it, REPTILE_CLI_NO_CRYO_SHA256
REPTILE_CLI_SHA256 = "25147002dfdfaeed37604cf9bebdb2be4a24017774b117260c87188829ba3783"
REPTILE_CLI_NO_CRYO_SHA256 = "a4aecc87d145b5103ffc4168ed4ac1318df825248616296db0c7f5dbaf55828a"


def _no_cryo(monkeypatch: pytest.MonkeyPatch) -> None:
    """The builds pinned before Cryo Overdrive (2026-12-08): without it, and with Smoke's earlier
    pattern merge (60; 65 since, to fit it) and payload window (0x4000)."""
    import dataclasses

    from mkmszr.fighter_import import cryo_overdrive
    from mkmszr.fighter_import import description as fd
    from mkmszr.fighter_import import fighter_build as fb

    load = fd.load

    def earlier(name: str) -> fd.FighterDescription:
        d = load(name)
        if name != "cyber-smoke":
            return d
        return dataclasses.replace(d, body=dataclasses.replace(d.body, pattern_merge=60))

    monkeypatch.setattr(cryo_overdrive, "ENABLED", False)
    monkeypatch.setattr(fd, "load", earlier)
    monkeypatch.setattr(fb, "PAYLOAD_LIMIT", 0x4000)


@needs_roms
def test_cli_reptile_build_is_the_validated_composition(tmp_path: Path) -> None:
    out = tmp_path / "reptile.z64"
    assert main(["--mkt-rom", DONOR, "--seed", "REPTILE-PROD-1", "--fighter", "reptile",
                 CLEAN, str(out)]) == 0  # fmt: skip
    assert hashlib.sha256(out.read_bytes()).hexdigest() == REPTILE_CLI_SHA256


@needs_roms
def test_without_cryo_overdrive_the_reptile_build_is_the_earlier_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _no_cryo(monkeypatch)
    out = tmp_path / "reptile.z64"
    assert main(["--mkt-rom", DONOR, "--seed", "REPTILE-PROD-1", "--fighter", "reptile",
                 CLEAN, str(out)]) == 0  # fmt: skip
    assert hashlib.sha256(out.read_bytes()).hexdigest() == REPTILE_CLI_NO_CRYO_SHA256


@needs_roms
def test_cli_reptile_outfit_recolours_only_his_greens(tmp_path: Path) -> None:
    from mkmszr.fighter_import.outfit import PALETTE_OFFSET

    def fighter_file(outfit: str) -> bytes:
        out = tmp_path / f"reptile-{outfit}.z64"
        assert main(["--mkt-rom", DONOR, "--seed", "REPTILE-PROD-1", "--fighter", "reptile",
                     "--outfit", outfit, CLEAN, str(out)]) == 0  # fmt: skip
        rom = out.read_bytes()
        entry = 0x000A5010 + 0x87 * 12
        start, end = (int.from_bytes(rom[entry + k : entry + k + 4], "big") for k in (0, 4))
        return rom[start:end]

    vanilla, purple = fighter_file("vanilla"), fighter_file("purple")
    changed = {(i - PALETTE_OFFSET) // 2 for i in range(len(vanilla)) if vanilla[i] != purple[i]}
    assert changed == {10, 11, 12, 13, 14}  # his greens; skin, greys and black stay


@needs_roms
def test_smoke_outfit_recolours_sektors_pixels(tmp_path: Path) -> None:
    """Owner, 2026-12-02: Cyber Smoke's outfit covers what Sektor's does (they share sprites):
    his blue plating ramp, entries 1..7; his greys and black stay. Red is an absolute hue on his
    own blue (as Rayden's)."""

    from mkmszr.fighter_import.outfit import PALETTE_OFFSET
    from mkmszr.patcher import patch_bytes
    from mkmszr.patches import palette as pal

    def fighter_file(mode: str) -> bytes:
        config = RandomizerConfig(seed="SMOKE-OUTFIT-1", fighter="cyber-smoke", randomizer=False,
                                  outfit=OutfitConfig(mode=mode))  # fmt: skip
        rom = patch_bytes(Path(CLEAN).read_bytes(), config, fighter_donor=Path(DONOR).read_bytes()).data
        entry = 0x000A5010 + 0x87 * 12
        start, end = (int.from_bytes(rom[entry + k : entry + k + 4], "big") for k in (0, 4))
        return rom[start:end]

    vanilla, red = fighter_file("vanilla"), fighter_file("red")
    changed = {(i - PALETTE_OFFSET) // 2 for i in range(len(vanilla)) if vanilla[i] != red[i]}
    assert changed == set(range(1, 8))
    for index in changed:
        word = int.from_bytes(red[PALETTE_OFFSET + 2 * index : PALETTE_OFFSET + 2 * index + 2], "big")
        r, g, b, _high = pal.decode_bgr555(word)
        assert r >= g and r >= b  # red now


# Rayden through the product option (milestone 6): his file 0x87 and samples in the enlarged
# generated-output tail [0x01820000, 0x01880000). His payload blob was appended past the stock
# size (0x499C4) until his pattern merge brought the file to the product budget (2026-11-29).
@needs_roms
def test_cli_rayden_build_places_his_blob_and_samples(tmp_path: Path) -> None:
    from mkmszr.fighter_import import body_build
    from mkmszr.fighter_import.outfit import PALETTE_OFFSET
    from mkmszr.patches.fighter_swap import TAIL

    def build(outfit: str) -> bytes:
        out = tmp_path / f"rayden-{outfit}.z64"
        assert main(["--mkt-rom", DONOR, "--seed", "RAYDEN-PROD-1", "--fighter", "rayden",
                     "--outfit", outfit, CLEAN, str(out)]) == 0  # fmt: skip
        return out.read_bytes()

    rom = build("vanilla")
    entry = 0x000A5010 + 0x87 * 12
    start, end = (int.from_bytes(rom[entry + k : entry + k + 4], "big") for k in (0, 4))
    # since his pattern merge (body.pattern_merge 25, owner 2026-11-29) the blob fits the body
    # tail and the file is within the product budget, the stock size
    assert start == TAIL[0] and end - start <= body_build.PRODUCT_END
    assert set(rom[TAIL[1] : TAIL[1] + 0x1000]) == {0xFF}
    vanilla, red = rom[start:end], build("red")[start:end]
    changed = {(i - PALETTE_OFFSET) // 2 for i in range(len(vanilla)) if vanilla[i] != red[i]}
    assert changed == {2, 3, 4}  # his blue tunic only


def test_randomizer_off_needs_an_imported_fighter() -> None:
    with pytest.raises(ValueError, match="imported fighter"):
        RandomizerConfig(randomizer=False)
    assert not RandomizerConfig(fighter="sektor", randomizer=False).randomizer
    with pytest.raises(SystemExit):
        main(["in.z64", "out.z64", "--no-randomizer"])


@needs_roms
def test_cli_randomizer_off_is_a_vanilla_game_with_the_fighter(tmp_path: Path) -> None:
    """--no-randomizer (owner, 2026-11-27): the 16 MiB fighter build and its payload transport
    (the fighter proofs' file 0x1B raw load, without their stage select, max EXP or EXP caps),
    the logo bypass, the audio fix and the title branding; no randomizer owner."""

    from mkmszr.fighter_import import fighter_build as fb
    from mkmszr.patches import fighter_only

    out = tmp_path / "sektor-vanilla.z64"
    assert main(["--mkt-rom", DONOR, "--fighter", "sektor", "--no-randomizer", CLEAN, str(out)]) == 0
    rom, clean = out.read_bytes(), Path(CLEAN).read_bytes()
    assert len(rom) == fighter_only.CLEAN_SIZE
    flag = fighter_only.GATES_VA + 32  # one load gate: Cryo Overdrive's hit seam (2026-12-08)
    for off, (_, new) in fighter_only.transport_edits(fb.LINK_VA & ~0x20000000, fb.PAYLOAD_LIMIT,
                                                      fb.SCRATCH_ROM, flag).items():  # fmt: skip
        new = new if isinstance(new, bytes) else bytes.fromhex(new)
        assert rom[off : off + len(new)] == new
    # the proof harness's debug stage select is not there (its boot skip site 0x7A3F4 is the
    # logo bypass's, which this build keeps)
    for off in (0xE028, 0x15CD0):
        assert rom[off : off + 4] == clean[off : off + 4]
    # no XP cap per stage (owner, 2026-11-29): every main-stage cap is the common ceiling
    from mkmszr.data.addresses import XP_CAP_TABLE_ROM, XP_CAP_VALUE, XP_MAIN_STAGE_CAPS

    for stage_id in XP_MAIN_STAGE_CAPS:
        at = XP_CAP_TABLE_ROM + 2 * stage_id
        assert int.from_bytes(rom[at : at + 2], "big") == XP_CAP_VALUE
    # nothing past the clean image (no randomizer expansion), no shared file 0x1A
    entry_1a = 0x000A5010 + 0x1A * 12
    assert rom[entry_1a : entry_1a + 8] == clean[entry_1a : entry_1a + 8]


@needs_roms
def test_cyber_smoke_cli_composition(tmp_path: Path) -> None:
    """Composition proofs v20/v21 (2026-11-29): the near-lossless pattern merge (body.pattern_merge
    60, owner) and the puffs in the body tail bring his file 0x87 to the stock size, the product
    budget (v16 was 0x4E444, d4dff835...); v21 adds his full throw."""

    from mkmszr.fighter_import import body_build, power_help
    from mkmszr.patches.power_order import POWER_NAMES

    output = tmp_path / "smoke.z64"
    assert main([
        CLEAN, str(output), "--mkt-rom", DONOR, "--seed", "SMOKE-COMPOSITION-1",
        "--edition-name", "SMOKE", "--fighter", "cyber-smoke", "--debug-all-keys",
    ]) == 0
    rom = output.read_bytes()
    # v22 (2026-11-29): his MKT throw as MKT plays it (grab and throw phases, the last throw frame
    # held, then stance; phase_slots "phases:2"); v21 8e880ade..., v20 e624b3da...
    # 2026-11-30: the first Scorpion's palette takes his colours (before: fbd023b1...)
    # 2026-11-30: Air Grab is a power (Ice Clone's slot), Invisibility takes Air Ice Blast's,
    # redone icons (owner); before: 443a961d... (the Inventory HUD reload)
    # 2026-11-30: Mana recharge upgrade; Invisibility cancels on recast and pauses Ice recharge
    # (before: a7bba06c...); then the Mana marks by the Ice bar (before: 8a65212f...), BOX 1 2 3 4
    # (before: baef0e26...), shadowless 5x5 marks (before: 330d2e5f...)
    # 2026-11-30: a new puff burst only once no puff is alive (cyber_smoke_ambient.PUFF_GAP; idle
    # puffs walked texture storage down to nothing); before: SMOKE_CLI_NO_GAP_SHA256
    # 2026-12-01: the rope companion draws a transparent 8x8 frame (before: 96ee6934...); the Air
    # Grab gate reloads the controller after the tier check (before: 2f89085d...)
    # 2026-12-08: Cryo Overdrive, Invisibility its Run table's second record, pattern merge 65
    # (owner, to fit it; before: 608f43ae...)
    assert hashlib.sha256(rom).hexdigest() == "3f42cf4a8a1319e67d74847cc5e55436617ad9c6a3078c6740655e26ec711773"
    start = fs._be32(rom, body_build.FILE_TABLE_87)
    end = fs._be32(rom, body_build.FILE_TABLE_87 + 4)
    assert end - start <= body_build.PRODUCT_END
    help_text = dict(zip(POWER_NAMES, power_help.read_help(rom), strict=True))
    assert help_text["ice-blast"][0] == ("SPEAR",)
    assert help_text["directional-ice"][0] == ("TELEPORT UPPERCUT",)
    assert help_text["air-ice-blast"][0] == ("INVISIBILITY",)
    assert help_text["ice-clone"][0] == ("AIR GRAB",)


@needs_roms
def test_product_refuses_a_fighter_file_over_its_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """The stage arena is unchecked: production() refuses a fighter file over the product
    budget (the stock size; 2026-11-29)."""

    from mkmszr.fighter_import import body_build
    from mkmszr.fighter_import import fighter_build as fb

    monkeypatch.setattr(body_build, "PRODUCT_END", body_build.FILE87_SIZE - 4)
    with pytest.raises(fb.BuildError, match="exceeds the product budget"):
        fb.production(Path(CLEAN).read_bytes(), Path(DONOR).read_bytes(), "reptile")

@needs_roms
def test_cli_randomizer_off_with_cyber_smoke(tmp_path: Path) -> None:
    """Randomizer off links him as production does (fighter_build.full_build, 2026-11-29): his
    file 0x87 stays in its stock place and the extension hooks (ambient puffs, rope draw, air
    throw Block press) reach the raw-loaded payload. The two hooks that run from boot (the
    scheduler call and the rope draw mask) go through load gates in the stub cave: the payload
    only once the stub has loaded it (owner report: v01 did not boot)."""

    from mkmszr.fighter_import import (
        body_build,
        cryo_overdrive,
        cyber_smoke_ambient,
        lower_air_throw,
    )
    from mkmszr.fighter_import import fighter_build as fb
    from mkmszr.fighter_import import lower_projectile as lp

    out = tmp_path / "smoke-vanilla.z64"
    assert main(["--mkt-rom", DONOR, "--fighter", "cyber-smoke", "--no-randomizer", CLEAN, str(out)]) == 0
    rom, clean = out.read_bytes(), Path(CLEAN).read_bytes()
    entry = body_build.FILE_TABLE_87
    assert len(rom) == 0x01000000 and rom[entry : entry + 8] == clean[entry : entry + 8]
    payload = range(fb.LINK_VA & ~0x20000000, (fb.LINK_VA & ~0x20000000) + fb.PAYLOAD_LIMIT)
    from mkmszr.patches import fighter_only as fo

    def u32(va: int) -> int:
        return int.from_bytes(rom[va - fb.VA_TO_ROM : va - fb.VA_TO_ROM + 4], "big")

    flag = fo.GATES_VA + 96
    assert u32(flag) == 0  # set at run time by the stub after the load
    stub = [u32(fo.STUB_VA + 4 * k) for k in range(21)]
    assert stub[13:16] == [0x3C01800A, 0x24080001, 0xAC28A244]  # loaded flag = 1, after the load
    stock = {cyber_smoke_ambient.SCHEDULER_SITE: [0x0800A184, 0, 0],  # j scheduler
             lp.TETHER_DRAW_SITE: [0x03E00008, 0x30420040, 0],  # jr ra; andi v0, v0, 0x40
             cryo_overdrive.HIT_SITE: [0x03E00008, 0x00021202, 0x95620008]}  # lhu; jr ra; srl (2026-12-08)
    for k, site in enumerate(stock):
        gate = fo.GATES_VA + 32 * k
        assert u32(site) == 0x0C000000 | ((gate >> 2) & 0x03FFFFFF)  # jal gate
        words = [u32(gate + 4 * i) for i in range(8)]
        assert words[:4] == [0x3C19800A, 0x8F39A244, 0x13200003, stock[site].pop()]  # loaded?
        assert words[4] >> 26 == 2 and (((words[4] & 0x03FFFFFF) << 2) | 0x80000000) in payload
        assert words[6:] == stock[site]
    at = lower_air_throw.BLOCK_PRESS_SLOT - fb.VA_TO_ROM
    assert int.from_bytes(rom[at : at + 4], "big") & ~0x20000000 in payload


# 2026-12-01: with the Air Grab gate fix (before: 5c9474da...)
SMOKE_CLI_NO_GAP_SHA256 = "59865abe76e18b06d3be292373ffb868610761ff26ee1483a2b5485f72716aca"


@needs_roms
def test_without_the_puff_gap_the_smoke_build_is_the_earlier_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mkmszr.fighter_import import body_build, cyber_smoke_ambient

    monkeypatch.setattr(cyber_smoke_ambient, "PUFF_GAP", False)
    monkeypatch.setattr(body_build, "ROPE_COMPANION", False)  # the pin predates it
    _no_cryo(monkeypatch)  # and Cryo Overdrive
    output = tmp_path / "smoke.z64"
    assert main([
        CLEAN, str(output), "--mkt-rom", DONOR, "--seed", "SMOKE-COMPOSITION-1",
        "--edition-name", "SMOKE", "--fighter", "cyber-smoke", "--debug-all-keys",
    ]) == 0
    assert hashlib.sha256(output.read_bytes()).hexdigest() == SMOKE_CLI_NO_GAP_SHA256
