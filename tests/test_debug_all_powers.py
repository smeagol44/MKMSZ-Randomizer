"""Debug option "Start with all powers unlocked" (owner, 2026-12-01).

Every stage entry sets persistent and current XP to the 20,000 ceiling (and, in pickup mode, the
reward count to nine), then enters the four-box reload exactly as the normal restore does.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from mips_eval import Machine

from mkmszr.cli import _build_parser
from mkmszr.config import RandomizerConfig
from mkmszr.data.addresses import CURRENT_XP_VA, XP_CAP_VALUE
from mkmszr.patcher import build_pipeline
from mkmszr.patches import xp_progression as xp
from mkmszr.patches.inventory_boxes import LOAD_MASK_WRAPPER_UNCACHED_VA
from mkmszr.patches.runtime_v2 import STATE_UNCACHED_BASE

CLEAN = os.environ.get("MKMSZR_CLEAN_ROM")
COUNT_VA = STATE_UNCACHED_BASE + xp.PROGRESSION_COUNT_OFFSET
XP_VA = STATE_UNCACHED_BASE + xp.PROGRESSION_XP_OFFSET
RESUME = 0x80001234  # the resume patch's return address (ra on entry)


def _run_restore(code: bytes) -> tuple[Machine, object]:
    base = xp.PROGRESSION_EXTENSION_UNCACHED_VA + xp.PROGRESSION_RESTORE_OFFSET
    m = Machine(code, base)
    m.store(XP_VA, 834)  # a saved run at tier 3
    m.store(COUNT_VA, 3)
    m.regs[31], m.regs[29] = RESUME, 0x80300000
    return m, m.run(base)


@pytest.mark.parametrize("set_count", [True, False])
def test_debug_restore_sets_the_ceiling_then_enters_the_reload(set_count: bool) -> None:
    m, stop = _run_restore(xp._build_debug_restore(set_count=set_count))
    assert (stop.kind, stop.target) in {("jump", LOAD_MASK_WRAPPER_UNCACHED_VA), ("return", LOAD_MASK_WRAPPER_UNCACHED_VA)}
    assert m.regs[31] == RESUME and m.regs[29] == 0x80300000  # tail jump: the wrapper returns to the resume patch
    assert m.load(XP_VA) == m.load(CURRENT_XP_VA) == XP_CAP_VALUE == xp.DEBUG_MAX_XP
    assert m.load(COUNT_VA) == (xp.PROGRESSION_REWARD_COUNT if set_count else 3)
    assert XP_CAP_VALUE >= xp.XP_THRESHOLDS[-1]  # every tier


def test_normal_restore_loads_the_saved_xp() -> None:
    m, stop = _run_restore(xp._build_restore())
    assert (stop.kind, stop.target) == ("call", LOAD_MASK_WRAPPER_UNCACHED_VA)
    assert m.load(CURRENT_XP_VA) == 834 and m.load(COUNT_VA) == 3


def test_extensions_change_only_with_the_option() -> None:
    assert xp.build_progression_extension()[0] == xp.PROGRESSION_EXTENSION
    assert xp.build_earned_xp_extension()[0] == xp.EARNED_XP_EXTENSION
    debug, _table, restore = xp.build_progression_extension(True)
    assert debug[:restore] == xp.PROGRESSION_EXTENSION[:restore]  # callback and table unchanged
    assert restore == xp.PROGRESSION_RESTORE_OFFSET
    assert len(xp._build_debug_restore(set_count=True)) <= len(xp._build_restore())
    earned = xp.build_earned_xp_extension(True)
    assert earned[3] == xp.EARNED_XP_RESTORE_OFFSET
    assert earned[0][: earned[3]] == xp.EARNED_XP_EXTENSION[: earned[3]]


def test_option_reaches_both_xp_owners() -> None:
    assert RandomizerConfig().debug_all_powers is False
    with pytest.raises(ValueError):
        RandomizerConfig(debug_all_powers=1)  # type: ignore[arg-type]
    for pickups, cls in ((True, xp.XPProgressionPatch), (False, xp.EarnedXPPersistencePatch)):
        for enabled in (False, True):
            config = RandomizerConfig(seed="DEBUG-POWERS", debug_all_powers=enabled, powers_as_pickups=pickups)
            owners = [p for p in build_pipeline(config).patches if isinstance(p, cls)]
            assert len(owners) == 1 and owners[0].debug_all_powers is enabled
    assert _build_parser().parse_args(["in.z64", "out.z64", "--debug-all-powers"]).debug_all_powers is True


def test_debug_all_powers_is_wired() -> None:
    html = Path("web/index.html").read_text(encoding="utf-8")
    app = Path("web/app.js").read_text(encoding="utf-8")
    worker = Path("web/patch-worker.js").read_text(encoding="utf-8")
    debug = html[html.index('id="debugHeading"') : html.index('id="buildHeading"')]
    assert '<input id="debugAllPowers" type="checkbox" aria-describedby="powersHint">' in debug
    assert "Start with all powers unlocked" in debug and 'id="powersHint"' in debug
    assert 'const debugAllPowers = document.querySelector("#debugAllPowers");' in app
    assert "debugAllPowers: debugAllPowers.checked" in app
    assert 'debugAllPowers.addEventListener("change", updateSummaries)' in app
    assert 'pyodide.globals.set("web_debug_all_powers", Boolean(config.debugAllPowers));' in worker
    assert "debug_all_powers=bool(web_debug_all_powers)," in worker


@pytest.mark.skipif(not CLEAN, reason="needs MKMSZR_CLEAN_ROM")
@pytest.mark.parametrize("pickups", [True, False])
def test_build_writes_the_debug_restore(pickups: bool) -> None:
    from mkmszr.patcher import patch_bytes

    clean = Path(CLEAN).read_bytes()
    built = {
        enabled: patch_bytes(clean, RandomizerConfig(seed="DEBUG-POWERS", debug_all_powers=enabled,
                                                     powers_as_pickups=pickups)).data
        for enabled in (False, True)
    }  # fmt: skip
    offset = xp.PROGRESSION_RESTORE_OFFSET if pickups else xp.EARNED_XP_RESTORE_OFFSET
    at = xp.PROGRESSION_EXTENSION_ROM + offset
    code = xp._build_debug_restore(set_count=pickups)
    assert built[True][at : at + len(code)] == code
    assert built[False][at : at + len(code)] != code
    diff = [i for i in range(len(built[True])) if built[True][i] != built[False][i]]
    assert all(at <= i < at + 0x30 or 0x10 <= i < 0x18 for i in diff)  # only the restore and the CRC
