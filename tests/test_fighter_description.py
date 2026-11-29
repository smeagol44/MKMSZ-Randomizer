"""Fighter descriptions (Fighter recompiler plan, milestone 1): format, validator, packaging.

Synthetic tests always run; ROM-backed checks run when ``MKMSZR_MKT_ROM`` is set.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

from mkmszr.fighter_import import description as fd


def _raw(fighter: str) -> dict:
    return json.loads(Path(f"src/mkmszr/fighters/{fighter}.json").read_text(encoding="utf-8"))


def test_packaged_descriptions_load() -> None:
    assert fd.available() == ["cyber-smoke", "rayden", "reptile", "sektor", "sektor-legacy"]
    smoke = fd.load("cyber-smoke")
    assert (smoke.donor_fighter_id, smoke.donor_name, smoke.title) == (14, "SMOKE", "SMOKE")
    assert smoke.commands["spear"] == "ice_blast"
    rayden = fd.load("rayden")  # milestone 6: body, inputs, the five specials
    assert (rayden.donor_fighter_id, rayden.title, rayden.commands) == (24, "RAYDEN", {"lightning": "ice_blast", "reversed_lightning": "ice_blast_air",
                                                                         "teleport": "directional_ice_up", "torpedo": "ice_clone",
                                                                             "shocker": "ice_shatter"})
    legacy, reptile = fd.load("sektor-legacy"), fd.load("reptile")  # the frozen legacy Sektor
    assert (legacy.donor_fighter_id, legacy.donor_name, legacy.title) == (7, "SEKTOR", "SEKTOR")
    assert (reptile.donor_fighter_id, reptile.donor_name, reptile.legacy) == (19, "REPTILE", ())
    sektor = fd.load("sektor")  # SMRE step 3: Sektor on the generic build, no legacy (product since 2026-11-27)
    assert (sektor.donor_fighter_id, sektor.legacy, sektor.body.layout) == (7, (), None)
    assert sektor.body.phase_slots == {0x23: "scale"} and sektor.body.colour == legacy.body.colour
    assert sektor.commands == {"straight_rocket": "ice_blast", "teleport_uppercut": "directional_ice_down",
                               "homing_rocket": "ice_blast_air", "double_rocket": "ice_shatter"}
    assert sektor.costs == {"double_rocket": 0x30, "homing_rocket": 0x40} and sektor.icons == "sektor"
    assert sektor.tiers == {"super_slide": "freeze_on_contact"}  # the product's (owner, 2026-11-09)
    assert sektor.body.run_slot == reptile.body.run_slot == 0x4A


def test_sektor_layout_covers_every_body_slot() -> None:
    body = fd.load("sektor-legacy").body
    assert body.layout is not None and set(body.layout.slots) == set(body.slots)
    modes = {s: sl.mode for s, sl in body.layout.slots.items()}
    assert {s for s, m in modes.items() if m == "relocated"} == {0x09, 0x12, 0x1A, 0x1B, 0x20}
    assert [s for s, m in modes.items() if m == "packed"] == [0x11]
    assert {s for s, sl in body.layout.slots.items() if sl.hybrid} == {0x0E, 0x0F, 0x14}
    assert fd.load("reptile").body.layout is None  # computed layout (milestone 1, PR 3)


def test_layout_rejects_bad_places_and_overlaps() -> None:
    data = copy.deepcopy(_raw("sektor-legacy"))
    data["body"]["layout"]["slots"]["0x09"]["place"] = "0x100"
    with pytest.raises(fd.DescriptionError, match="dead region"):
        fd.validate(data)
    data = copy.deepcopy(_raw("sektor-legacy"))
    data["body"]["layout"]["slots"]["0x1B"]["place"] = data["body"]["layout"]["slots"]["0x09"]["place"]
    with pytest.raises(fd.DescriptionError, match="overlap"):
        fd.validate(data)
    data = copy.deepcopy(_raw("sektor-legacy"))
    del data["body"]["layout"]["slots"]["0x00"]
    with pytest.raises(fd.DescriptionError, match="missing 0x00"):
        fd.validate(data)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.pop("donor"), "donor"),
        (lambda d: d.update(id="Sektor"), "id"),
        (lambda d: d.update(title="SEKTOR-THE-ROBOT"), "title"),
        (lambda d: d["donor"].update(fighter_id=40), "fighter_id"),
        (lambda d: d["body"]["slots"].append("0x00"), "duplicate"),
        (lambda d: d["body"]["slots"].append("zz"), "hex"),
        (lambda d: d["body"]["run"].update(host_rate=0), "host_rate"),
        (lambda d: d["body"]["colour"].update(index_map_32_to_16=[1] * 32), "transparent"),
        (lambda d: d["body"]["colour"].update(palette_bgr555="00"), "palette_bgr555"),
        (lambda d: d["body"]["colour"].update(method="guess"), "method"),
        (lambda d: d["body"]["common_animations"].append("fly"), "fly"),
        (lambda d: d["legacy"].append("reptile-acid"), "legacy"),
        (lambda d: d.update(moves=[]), "unknown keys"),
        (lambda d: d["body"].update(slot_sources={"0x10": "table1:0x00"}), "slot_sources"),
        (lambda d: d["body"].update(phase_slots={"0x00": "phases"}), "phase_slots"),
        (lambda d: d["body"].update(phase_slots={"0x23": "late"}), "shift:N"),
        (lambda d: d["body"].update(secondary_slots={"0x02": "table1:0x02"}), "slide"),
        (lambda d: d["body"].update(secondary_slots={"0x40": "table1:0x02"}), "secondary slot"),
        (lambda d: d.update(outfit={"entries": ["0x10"], "own": "red"}), "outfit"),
        (lambda d: d["body"].update(script_sounds={"0x50": 7}), "script_sounds"),
        (lambda d: d.update(outfit={"entries": ["0x03"], "own": "purple"}), "outfit"),
    ],
)
def test_validator_rejects(change, message) -> None:
    data = copy.deepcopy(_raw("sektor-legacy"))
    change(data)
    with pytest.raises(fd.DescriptionError, match=message):
        fd.validate(data)


def test_validator_reports_every_problem_at_once() -> None:
    data = copy.deepcopy(_raw("sektor"))
    data["title"] = ""
    data["body"]["run"]["host_rate"] = 99
    with pytest.raises(fd.DescriptionError) as err:
        fd.validate(data)
    assert "title" in str(err.value) and "host_rate" in str(err.value)


MKT = os.environ.get("MKMSZR_MKT_ROM")


@pytest.mark.skipif(not MKT, reason="needs MKMSZR_MKT_ROM")
def test_donors_and_the_same_index_slot_rule() -> None:
    from mkmszr.fighter_import.mkt_fighter import MktRom

    mkt = Path(MKT).read_bytes()
    reader = MktRom(mkt)
    for fighter in fd.available():
        description = fd.load(fighter)
        fd.check_donor(description, mkt)
        table0 = reader.table0(description.donor_fighter_id)
        assert all(table0[slot] for slot in description.body.slots), fighter  # a donor script per slot
        assert table0[description.body.run_slot]
    wrong = fd.validate({**_raw("sektor"), "donor": {**_raw("sektor")["donor"], "fighter_id": 6}})
    with pytest.raises(fd.DescriptionError, match="SINDEL"):
        fd.check_donor(wrong, mkt)


def test_reptile_sources_and_phase_slots() -> None:
    reptile = fd.load("reptile")
    assert reptile.body.secondary_slots == {0x02: (1, 0x02)} and "slide" not in reptile.body.common_animations
    assert reptile.body.sources == {0x10: (1, 0x00)} and reptile.body.phase_slots == {0x23: "shift:+1"}
    data = copy.deepcopy(_raw("reptile"))
    data["body"]["slot_sources"] = {"0x10": "table2:0x00"}
    with pytest.raises(fd.DescriptionError, match="table0"):
        fd.validate(data)


def test_reptile_outfit_is_his_greens() -> None:
    d = fd.load("reptile")
    assert d.outfit == {"entries": (10, 11, 12, 13, 14), "own": "green"}
    assert fd.load("sektor-legacy").outfit == {}  # the legacy build's red entries: fighter_import.outfit
    assert fd.load("sektor").outfit == {"entries": (3, 5, 7, 9, 11, 13, 14), "own": "red"}  # the same


def test_rayden_script_sounds() -> None:
    d = fd.load("rayden")
    assert d.body.script_sounds == {0x21: 7, 0x22: 7} and d.body.phase_slots == {0x23: "shift:+1"}
    raw = copy.deepcopy(_raw("rayden"))
    raw["body"]["script_sounds"] = {"0x21": 7, "0x22": 8}
    with pytest.raises(fd.DescriptionError, match="one donor sound"):
        fd.validate(raw)
