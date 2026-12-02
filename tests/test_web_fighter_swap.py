"""The web "Swap character" window is wired to the fighter option and the worker."""

from pathlib import Path


def test_fighter_swap_is_wired() -> None:
    html = Path("web/index.html").read_text(encoding="utf-8")
    app = Path("web/app.js").read_text(encoding="utf-8")
    worker = Path("web/patch-worker.js").read_text(encoding="utf-8")

    for control_id in ("swapFighterButton", "fighterName", "fighterDialog", "fighterCanvas"):
        assert f'id="{control_id}"' in html
        assert f'querySelector("#{control_id}")' in app
    # Disabled until a validated MKT donor exists.
    assert 'id="swapFighterButton" class="secondary-action compact-action" type="button" disabled' in html
    assert 'donorValidation.state === "valid"' in app
    # The chosen fighter reaches RandomizerConfig and the donor bytes reach patch_rom.
    assert "fighter: selectedFighter" in app
    assert "fighter=str(web_fighter)" in worker
    assert "fighter_donor=_mkt_bytes if _config.fighter != 'sub-zero' else None" in worker
    # The select screen is decoded from the user's donor in the worker.
    assert '"select-screen"' in app and '"select-screen"' in worker
    assert "from mkmszr.donors.mkt_select_screen import render" in worker
    # The title character follows the fighter unless the user typed their own.
    assert 'const FIGHTER_TITLES = { "sub-zero": "SUB-ZERO", sektor: "SEKTOR", reptile: "REPTILE", rayden: "RAYDEN", "cyber-smoke": "SMOKE" };' in app
    # Every fighter has an outfit recolour (Cyber Smoke since 2026-12-02).
    assert 'const OUTFIT_FIGHTERS = ["sub-zero", "sektor", "reptile", "rayden", "cyber-smoke"];' in app
    assert '"cyber-smoke": "Cyber Smoke"' in app
    assert "outfitMode.disabled = outfitLocked" in app
    # Imported fighters lock SPECIALS to CLASSIC.
    assert "specialsModern.disabled = imported" in app


def test_randomizer_off_is_wired() -> None:
    """"Turn off randomizer" (owner, 2026-11-27): after the seed and before the feature groups. It is
    enabled only with a swapped character, locks those groups, and reaches
    RandomizerConfig(randomizer=False)."""

    html = Path("web/index.html").read_text(encoding="utf-8")
    app = Path("web/app.js").read_text(encoding="utf-8")
    worker = Path("web/patch-worker.js").read_text(encoding="utf-8")
    assert '<input id="randomizerOff" type="checkbox" disabled aria-describedby=' in html
    assert html.index('id="seedField"') < html.index('id="randomizerOff"') < html.index('id="randomizerFeaturesGroup"')
    assert "randomizerOff.disabled = !imported || isBuilding;" in app
    for group in ("#randomizerFeaturesGroup", "#runSettingsGroup", "#gameSettingsGroup", "#debugOptionsGroup"):
        assert f'"{group}"' in app
    assert "randomizerOff: randomizerOff.checked" in app
    assert "randomizer=not bool(web_randomizer_off)," in worker
    # the title character and seed are locked while it is on (owner, 2026-11-30), the title
    # being the fighter's "<NAME> EDITION"
    assert "if (off) editionName.value = FIGHTER_TITLES[selectedFighter];" in app
    assert "for (const control of [editionName, seed, randomSeedButton]) lock(control);" in app
    assert "if (!editionValue || randomizerOff.checked) editionValue = FIGHTER_TITLES[selectedFighter];" in app
