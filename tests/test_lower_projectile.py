"""Backend v1: the generic projectile lowering (Fighter recompiler plan, milestone 2)."""

from __future__ import annotations

import hashlib
import importlib.util
import os
from pathlib import Path

import pytest

from mkmszr.fighter_import import components
from mkmszr.fighter_import import lower_projectile as lp
from mkmszr.fighter_import.body_build import Donor
from mkmszr.fighter_import.mips import Assembler

CLEAN, MKT = os.environ.get("MKMSZR_CLEAN_ROM"), os.environ.get("MKMSZR_MKT_ROM")
needs_mkt = pytest.mark.skipif(not MKT, reason="needs MKMSZR_MKT_ROM")
needs_roms = pytest.mark.skipif(
    not (CLEAN and MKT), reason="needs MKMSZR_CLEAN_ROM and MKMSZR_MKT_ROM"
)
PROOFS = Path(__file__).resolve().parents[1] / "Experimental" / "FighterRecompilerProofs"
# Runtime-confirmed bounded (owner, 2026-11-11): generic projectile proof v06.
V06_SHA256 = "49799d3a34fe510cbc86172cca5bf6679aa91318c6eef3ca3daaca736996c340"


def _forceball() -> dict:  # type: ignore[type-arg]
    moves, _ = components.load_programs("reptile")
    (m,) = [m for m in moves if m.name == "forceball_fast"]
    return next(s for s in m.steps if s["op"] == "projectile")


def test_strike_record_from_the_move_program() -> None:
    record = lp.strike_record(_forceball()["strike"], 0x2B)
    assert record.hex() == "0063002c002f003d" + "2b05" + "1202" + "00010000"


def test_knockback_arc_conversion() -> None:
    # MKT (0x2CCCC toward, -0x6CCCC, 0x5199) through the standard-jump calibration
    assert lp.arc("knockback_arc") == (-0x3B73B, -0x90623, 0x5A3C)


def test_process_emits_and_links() -> None:
    art = lp.ArtLayout(0x459E0, 0x0D, 0x12, 21, 100, 88)
    p = lp.Lowered(art, 0x77776, -60, -72, bytes(16), (0,) * 4, 335, 3, 336)
    a = Assembler(0xA01AF420)
    lp.emit_spawn(a)
    lp.emit_process(a, p)
    from mkmszr.fighter_import import host

    host.emit_sound_player(a)
    lp.emit_data(a, p, 0xA01AF420)
    code = a.link()
    assert a.labels["record"] % 16 == 0 and len(code) < 0x800


@needs_mkt
def test_donor_parts_of_the_forceball() -> None:
    donor = Donor(Path(MKT).read_bytes(), 19)  # type: ignore[arg-type]
    step = _forceball()
    flight = lp.donor_part(donor, step["art"])
    assert (
        flight.frames == (0x3078, 0x308C, 0x30A0, 0x308C)
        and flight.loops
        and flight.palette is None
    )
    impact = lp.donor_part(donor, step["impact"]["anim"])
    assert impact.frames[0] == 0x30B4 and len(impact.frames) == 7 and not impact.loops
    assert impact.palette == 0x800BEBD0  # bound by token 13


@needs_roms
def test_backend_reproduces_the_runtime_confirmed_proof(monkeypatch: pytest.MonkeyPatch) -> None:
    # v06 predates the knockback reaction's victim morphs (composition v03); without them the
    # backend still reproduces it byte for byte.
    spec_v06 = {k: v for k, v in lp.REACTION_LOWERING["knockback_arc"].items() if k != "morph"}
    monkeypatch.setitem(lp.REACTION_LOWERING, "knockback_arc", spec_v06)
    spec = importlib.util.spec_from_file_location(
        "v07", PROOFS / "MKMSZR_build_generic-projectile_proof_v07.py"
    )
    assert spec and spec.loader
    v07 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v07)
    rom, _ = v07.build(Path(CLEAN).read_bytes(), Path(MKT).read_bytes())  # type: ignore[arg-type]
    assert hashlib.sha256(rom).hexdigest() == V06_SHA256


@pytest.mark.skipif(not os.environ.get("MKMSZR_MKT_ROM"), reason="needs MKMSZR_MKT_ROM")
def test_reptile_forceball_helper() -> None:
    from mkmszr.fighter_import.body_build import Donor

    donor = Donor(Path(os.environ["MKMSZR_MKT_ROM"]).read_bytes(), 19)
    helper = lp.donor_helper(donor, {"table": 1, "slot": 5})
    # Token 11 creates it from 0x2FD4 with the second body pose; tokens 12 step it.
    assert helper == lp.Helper((0x2FD4, 0x3000, 0x3028, 0x3050), 1)
    assert lp.donor_helper(donor, {"table": 1, "slot": 2}) is None  # the slide has none


def test_phase_end_pace_matches_the_host() -> None:
    # 0x80031070: an odd rate of 2 or more sleeps rate - 1 between frames.
    assert [lp.phase_end_ticks(r) for r in (1, 2, 3, 4, 5)] == [1, 2, 2, 4, 4]


def test_acid_stagger_push_is_scaled_from_the_rocket() -> None:
    # MKT acid 0x26666 against MKT rocket 0x33333, whose host stumble push 0x56666 was accepted.
    assert lp.stumble_push("acid_stagger") == 0x40CCC
    assert lp.REACTION_LOWERING["acid_stagger"]["kind"] == "stumble"


@pytest.mark.skipif(not os.environ.get("MKMSZR_CLEAN_ROM"), reason="needs MKMSZR_CLEAN_ROM")
def test_acid_stagger_lift() -> None:
    from mkmszr.fighter_import.mipsdis import decode

    clean = Path(os.environ["MKMSZR_CLEAN_ROM"]).read_bytes()
    dst = 0xA01B0000
    code = lp.lift_stumble(clean, "acid_stagger", dst)
    word = lambda i: int.from_bytes(code[4 * i : 4 * i + 4], "big")
    assert word(38) == 0  # the trap's 8-tick hit pause is gone
    assert (word(46), word(48)) == (0x3C020004, 0x34420CCC)  # +0x40CCC
    assert (word(49), word(50)) == (0x3C02FFFB, 0x3442F334)  # -0x40CCC
    assert decode(word(17), dst + 4 * 17).text == f"j 0x{dst + 4 * 33:X}"  # internal jump moved


@pytest.mark.skipif(not os.environ.get("MKMSZR_MKT_ROM"), reason="needs MKMSZR_MKT_ROM")
def test_virtual_art_entries() -> None:
    mkt = Path(os.environ["MKMSZR_MKT_ROM"]).read_bytes()
    moves, _ = components.load_programs("reptile")
    acid = next(s for s in next(m for m in moves if m.name == "acid_spit").steps if s["op"] == "projectile")
    file87 = bytearray(b"\xff" * 0x40000)
    art = lp.place_art(file87, mkt, 19, acid, None, 0x40000, at=0x20000)
    assert art.virtual and art.impact_slot is not None
    for index, at in ((art.flight_slot, art.flight_at), (art.impact_slot, art.impact_at)):
        assert int.from_bytes(file87[0x104 + 4 * index : 0x108 + 4 * index], "big") == at


def test_process_alive_word_and_unmirrored_impact() -> None:
    import dataclasses

    from mkmszr.fighter_import import host
    from mkmszr.fighter_import.mipsdis import decode

    art = lp.ArtLayout(0x459E0, 0x0D, 0x12, 21, 100, 88)
    p = lp.Lowered(art, 0x77776, -60, -72, bytes(16), (0,) * 4, None, 3, None,
                   impact_at_opponent=True)  # fmt: skip
    texts = {}
    for flip in (True, False):
        a = Assembler(0xA01AF420)
        lp.emit_spawn(a)
        lp.emit_process(a, dataclasses.replace(p, impact_flip=flip), alive="alive")
        host.emit_sound_player(a)
        lp.emit_data(a, p, 0xA01AF420)
        a.label("alive")
        a.raw(0)
        code = a.link()
        texts[flip] = [decode(int.from_bytes(code[i : i + 4], "big"), 0xA01AF420 + i).text
                       for i in range(0, len(code), 4)]  # fmt: skip
    assert any(t.startswith("xor t1, t1, t2") for t in texts[True])
    assert not any(t.startswith("xor t1, t1, t2") for t in texts[False])
    sets = [t for t in texts[False] if t.startswith("sw t1, 0(t0)")]
    clears = [t for t in texts[False] if t.startswith("sw zero, 0(t0)")]
    assert sets and clears  # set while alive, cleared before the process exits


def test_impact_keeps_the_projectile_height() -> None:
    from mkmszr.fighter_import import host
    from mkmszr.fighter_import.mipsdis import decode

    art = lp.ArtLayout(0x459E0, 0x0D, 0x12, 21, 100, 88)
    stores = {}
    for keep in (False, True):
        p = lp.Lowered(art, 0x77776, -60, -72, bytes(16), (0,) * 4, None, 3, None,
                       impact_at_opponent=True, impact_keep_y=keep)  # fmt: skip
        a = Assembler(0xA01AF420)
        lp.emit_spawn(a)
        lp.emit_process(a, p)
        host.emit_sound_player(a)
        lp.emit_data(a, p, 0xA01AF420)
        code = a.link()
        text = [decode(int.from_bytes(code[i : i + 4], "big"), 0).text for i in range(0, len(code), 4)]
        stores[keep] = sum(t == f"sw t1, {host.ACTOR_Y}(s1)" for t in text)
    assert stores[False] == stores[True] + 1  # only the opponent's y copy goes


@needs_mkt
def test_acid_box_is_centred_on_the_drawn_spit() -> None:
    mkt = Path(os.environ["MKMSZR_MKT_ROM"]).read_bytes()
    moves, _ = components.load_programs("reptile")
    acid = next(s for s in next(m for m in moves if m.name == "acid_spit").steps if s["op"] == "projectile")
    donor = Donor(mkt, 19)
    top, bottom = lp.drawn_band(donor, acid["art"])
    assert (round(top), round(bottom)) == (92, 97)  # flight rows -25..-21 px
    out = lp.centre_on_art(donor, acid)
    assert out["strike"]["box"] == [193, 88, 64, 12]  # MKT's 27 moved by +61
    assert [c["box"][1] for c in out["checks"]] == [84, 84]
    assert acid["strike"]["box"][1] == 27  # the move program is unchanged


@pytest.mark.skipif(not CLEAN, reason="needs MKMSZR_CLEAN_ROM")
def test_knockback_reaction_morphs_the_victim_first() -> None:
    # Composition v02 crash: host reaction 0x25 plays shared root 0x1E without the stock
    # morphs, so a Temple MONK3 (type 2, sparse file) read an unfilled root and crashed.
    clean = Path(CLEAN).read_bytes()  # type: ignore[arg-type]
    words = lp.lifted_reaction(clean, "knockback_arc")
    stock = [int.from_bytes(clean[0x58814 + 4 * i : 0x58818 + 4 * i], "big") for i in range(0x110 // 4)]
    assert words[:2] == stock[:2]
    assert words[2:12] == [0x3C02802F, 0x8C42CE20, 0x8C4406E0, 0x0C015CB1, 0,
                           0x3C02802F, 0x8C42CE20, 0x8C4406E0, 0x0C015D1E, 0]  # fmt: skip
    assert len(words) == len(stock) + 10
    # the same sequence as the stock launch reaction 0x0C (0x80052898)
    launch = clean[0x534E4 : 0x534E4 + 20]
    assert launch.hex() == "3c02802f8c42ce208c4406e00c015cb100000000"


def test_host_kind_reaction_uses_the_stock_entry() -> None:
    # Rayden's lightning stand-in: the stock roundhouse launch, no payload reaction code.
    assert lp.host_reaction("launch") == 0x0C
    assert lp.host_reaction("knockback_arc") is None


@pytest.mark.parametrize(
    "state, facing, flags, tracked, current_owner, drawn_world_x, expected",
    [
        (3, 0, 0x40, True, True, 100, 50),
        (3, 0x10, 0x40, True, True, -100, 50),
        (3, 0, 0x40, True, True, -100, 0),
        (3, 0, 0x40, True, True, 700, 250),
        (1, 0, 0x40, True, True, 100, 90),
        (3, 0, 0x40, False, True, 100, 90),
        (3, 0, 0x40, True, False, 100, 90),
        (3, 0, 0x0, True, True, 100, 90),
    ],
)
def test_tether_draw_clip_uses_frozen_endpoints_only_for_the_paused_tether(
    state: int, facing: int, flags: int, tracked: bool, current_owner: bool,
    drawn_world_x: int, expected: int,
) -> None:
    from mips_eval import Machine

    from mkmszr.fighter_import import host
    from mkmszr.fighter_import.mips import REG

    base = 0xA0100000
    a = Assembler(base)
    lp.emit_tether_draw_clip(a, ("g0_",))
    for label in ("g0_draw_actor", "g0_owner"):
        a.label(label)
        a.raw(0)
    m = Machine(a.link(), base)
    tip, owner, ctrl = 0x80200000, 0x80201000, 0x80202000
    m.store(lp.GAME_STATE, state << 16)
    m.store(host.PLAYER_CTRL, ctrl)
    m.store(ctrl + host.CTRL_ACTOR, owner if current_owner else owner + 0x200)
    m.store(a.labels["g0_owner"], owner)
    m.store(a.labels["g0_draw_actor"], tip if tracked else 0)
    m.store(tip + lp.ACTOR_FLAGS, facing << 16)
    m.store(tip + 0x6C, 250)  # sprite width at +0x6E
    m.store(tip + 0x70, lp.PROJECTILE_CLASS)  # actor class at +0x72
    m.store(tip + lp.TETHER_LENGTH, (90 << 16) | 0x1122)
    m.store(owner + 0x38, 2000 << 8)
    m.store(tip + 0x38, (2000 + drawn_world_x) << 8)
    m.store(owner + host.ACTOR_X, 2000 << 8)
    m.store(tip + host.ACTOR_X, 2180 << 8)
    m.regs[REG["s1"]], m.regs[REG["v0"]] = tip, flags | 1
    m.regs[REG["ra"]] = lp.TETHER_DRAW_SITE + 8

    stop = m.run(a.labels[lp.TETHER_DRAW_LABEL] & ~lp.KSEG1_TO_KSEG0)
    assert (stop.kind, stop.target) == ("return", lp.TETHER_DRAW_SITE + 8)
    assert m.regs[REG["v0"]] == flags
    assert m.load(tip + lp.TETHER_LENGTH) == (expected << 16) | 0x1122


def test_tether_reaction_holds_while_the_rope_is_tensioned() -> None:
    from mips_eval import Machine

    from mkmszr.fighter_import import host
    from mkmszr.fighter_import.mips import REG

    base = 0xA0100000
    owner_ctrl, owner, victim_ctrl, victim = 0x80200000, 0x80201000, 0x80202000, 0x80203000
    stack = 0x80204000
    a = Assembler(base, cached_calls=True)
    lp.emit_tether_reaction(a, "shot_", lp.Tether(250, 0x88888, 52, 32, tension_ticks=15))
    m = Machine(a.link(), base)
    m.store(host.PLAYER_CTRL, owner_ctrl)
    m.store(host.CURRENT_CTRL, victim_ctrl)
    m.store(owner_ctrl + host.CTRL_ACTOR, owner)
    m.store(victim_ctrl + host.CTRL_ACTOR, victim)
    m.store(owner_ctrl + lp.CTRL_HEALTH, 100 << 16)
    m.store(victim + host.ACTOR_X, 200 << 8)
    m.store(a.labels["shot_owner"], owner)
    m.store(a.labels["shot_victim"], victim_ctrl)
    m.store(stack + lp.TETHER_PREV_GAP, 0x7FFFFFFF)
    m.regs[REG["sp"]] = stack
    for remaining in (15, 1, 0):
        m.store(a.labels["shot_tension"], remaining)
        stop = m.run(a.labels["shot_reaction_pull"])
        assert stop.kind == "call"
        assert stop.target == (lp.F_SLEEP if remaining else host.F_WALL_DISTANCE)
        assert m.load(victim + host.ACTOR_XVEL) == 0
        if remaining == 0:
            m.store(stack + 0x10, 100)
            assert m.run(stop.resume).target == 0x8002B1EC
            assert m.regs[REG["a1"]] == (-0x88888 & 0xFFFFFFFF)


@pytest.mark.parametrize("victim,tension", [(0, 0), (0x80202000, 1), (0x80202000, 0)])
def test_caster_shows_reel_pose_once_after_tension(victim: int, tension: int) -> None:
    from mips_eval import Machine

    from mkmszr.fighter_import import host
    from mkmszr.fighter_import.mips import REG

    base = 0xA0100000
    caster_ctrl, caster, child, file_base = 0x80200000, 0x80201000, 0x80203000, 0x80204000
    a = Assembler(base, cached_calls=True)
    lp.emit_tether_wait(a, "shot_pending", "cast", reel=("shot_", 0x100))
    for state in ("pending", "victim", "tension"):
        a.label("shot_" + state)
        a.raw(0)
    m = Machine(a.link(), base)
    m.store(lp.CONTROLLER_LIST, child)
    m.store(child + 0x6D8, lp.PROJECTILE_CLASS << 16)
    m.store(host.CURRENT_CTRL, caster_ctrl)
    m.store(caster_ctrl + host.CTRL_ACTOR, caster)
    m.store(caster + host.ACTOR_FILE_BASE, file_base)
    m.store(a.labels["shot_pending"], child)
    m.store(a.labels["shot_victim"], victim)
    m.store(a.labels["shot_tension"], tension)

    stop = m.run(base)
    if victim and tension == 0:
        assert stop.target == host.F_ANIM_ADVANCE
        assert m.load(caster_ctrl + host.CTRL_SCRIPT_CURSOR) == file_base + 0x100
        assert m.regs[REG["a0"]] == caster
        stop = m.run(stop.resume)
    else:
        assert m.load(caster_ctrl + host.CTRL_SCRIPT_CURSOR) == 0
    assert stop.target == lp.F_SLEEP
    assert m.run(stop.resume).target == lp.F_SLEEP


def test_homing_hunt_and_direction_match_the_legacy_model() -> None:
    """The generic homing flight's steering and direction code (SMRE's constants, Sektor proof
    v14) against the runtime-confirmed legacy model (actions.robo_tracker: rocket_hunt and
    point_rocket, proofs v42-v46), run on the MIPS evaluator over many positions and speeds."""

    import random

    from mips_eval import Machine

    from mkmszr.fighter_import import lower_projectile as lp
    from mkmszr.fighter_import.actions import robo_tracker as trk
    from mkmszr.fighter_import.mips import REG, Assembler

    h = lp.Homing(((8, 0), (16, 0x8800)), trk.AIM_Y, trk.DETONATE_PX, trk.STEER, trk.HUNT_SPEED, 4,
                  0x80, trk.START_SPEED, 3, ())  # fmt: skip
    a = Assembler(0xA0100000)
    lp._emit_hunt(a, h, "hunt")
    lp._emit_direction(a, "dir")
    code = a.link()
    rnd = random.Random(14)
    ctrl, target, rocket, sp = 0x80200000, 0x80201000, 0x80202000, 0x80203000
    for _ in range(300):
        vx, vy = rnd.randint(-0x60000, 0x60000), rnd.randint(-0x60000, 0x60000)
        rx, ry = rnd.randint(-40000, 40000) << 8, rnd.randint(-8000, 8000) << 8
        tx, ty = rx + (rnd.randint(-600, 600) << 8), ry + (rnd.randint(-300, 300) << 8)
        sum_x, sum_y = vx + rnd.randint(-0x40000, 0x40000), vy + rnd.randint(-0x40000, 0x40000)
        m = Machine(code, 0xA0100000)
        m.store(ctrl + 0x6E0, target)
        for base, x, y in ((target, tx, ty), (rocket, rx, ry)):
            m.store(base + 0x2C, x)
            m.store(base + 0x30, y)
        m.store(sp + lp.SUM_X_SP, sum_x)
        m.store(sp + lp.SUM_Y_SP, sum_y)
        m.regs[REG["s1"]], m.regs[REG["s7"]], m.regs[REG["sp"]] = rocket, ctrl, sp
        m.regs[REG["s2"]], m.regs[REG["s3"]] = vx & 0xFFFFFFFF, vy & 0xFFFFFFFF
        m.regs[REG["ra"]] = 0x80000010
        stop = m.run(a.labels["hunt"])
        assert stop.kind == "return"
        dx = ((tx - rx) >> 9) - ((sum_x - vx) >> 16)
        dy = ((ty - ry) >> 9) - ((sum_y - vy) >> 16) + trk.AIM_Y
        s32 = lambda v: v - (1 << 32) if v & 0x80000000 else v
        if trk.near(dx, dy):
            assert m.regs[REG["v0"]] == 1
        else:
            assert m.regs[REG["v0"]] == 0
            assert (s32(m.regs[REG["s2"]]), s32(m.regs[REG["s3"]])) == trk.hunt(vx, vy, dx, dy)
        m.regs[REG["a0"]], m.regs[REG["a1"]] = vx & 0xFFFFFFFF, vy & 0xFFFFFFFF
        m.regs[REG["ra"]] = 0x80000010
        assert m.run(a.labels["dir"]).kind == "return"
        assert m.regs[REG["v0"]] == trk.direction(vx, vy)


@needs_mkt
def test_tether_render_offset_changes_only_the_rope_anchors() -> None:
    from mkmszr.fighter_import import generate

    mkt = Path(MKT).read_bytes()
    program, result, _ = generate.Generator(mkt, 14).program("spear", 0x800ABFB8)
    assert not result.unknown
    step = next(s for s in program["steps"] if s["op"] == "projectile")

    original = bytearray()
    lowered = bytearray()
    art = lp.place_art(original, mkt, 14, step, None, 0x10000)
    moved = lp.place_art(lowered, mkt, 14, step, None, 0x10000, render_dy_px=10)
    assert art == moved

    def word_at(at: int) -> int:
        return int.from_bytes(original[at:at + 4], "big")

    shapes = {word_at(art.flight_at), *(word_at(art.tension_at + 4 * i) for i in range(art.tension_ticks))}
    for shape in shapes:
        anchor_y = word_at(shape) + 10
        before = int.from_bytes(original[anchor_y:anchor_y + 2], "big", signed=True)
        assert lowered[anchor_y:anchor_y + 2] == (before - 10).to_bytes(2, "big", signed=True)
        lowered[anchor_y:anchor_y + 2] = original[anchor_y:anchor_y + 2]
    assert lowered == original


@needs_mkt
@pytest.mark.parametrize(("fighter", "record", "first_world_x"), [
    (14, 0x800ABFB8, 14),
    (18, 0x800AC640, 24),
    (22, 0x800AC640, 24),
])
def test_tether_launch_starts_at_its_first_visible_sample(
    fighter: int, record: int, first_world_x: int
) -> None:
    from mkmszr.fighter_import import generate

    mkt = Path(MKT).read_bytes()
    program, result, _ = generate.Generator(mkt, fighter).program("spear", record)
    assert not result.unknown
    step = next(s for s in program["steps"] if s["op"] == "projectile")
    art = lp.ArtLayout(0x1000, 3, None, 0, 250, 16)
    events = {"reel_0": 437, "reel_1": 453}
    lowered = lp.lower(step, art, events, 0x23, b"")

    assert lowered.dx == first_world_x
    assert lowered.dy == step["offset"][1] * lp.UNITS_PER_PX
    assert lowered.record == lp.strike_record(step["strike"], 0x23)
    assert lowered.tether.reel_events == (437, 453)
    assert lowered.tether.reel_sound_ticks == 2


@needs_mkt
@pytest.mark.parametrize("fighter,record,width", [(14, 0x800ABFB8, 250), (18, 0x800AC640, 226), (22, 0x800AC640, 226)])
def test_tether_lifts_taut_art_and_its_vibration(fighter: int, record: int, width: int) -> None:
    from mkmszr.fighter_import import generate

    mkt = Path(MKT).read_bytes()
    program, result, _ = generate.Generator(mkt, fighter).program("spear", record)
    assert not result.unknown
    step = next(s for s in program["steps"] if s["op"] == "projectile")
    assert step["tether"]["reel_sound"] == {"after_ticks": 3, "sound": {"fighter": 0, "random": 2}}
    spec = step["tether"]["tension"]
    assert spec["reel_pose"] == {"table": 1, "slot": 9, "part": 2, "offset": 1}
    assert lp.tension_poses(spec) == (0, *((-2, 0) * 6), 0, 0)
    file = bytearray()
    art = lp.place_art(file, mkt, fighter, step, None, 0x10000, render_dy_px=13)
    assert (art.tension_width, art.tension_ticks) == (width, 15)

    def word(at: int) -> int:
        return int.from_bytes(file[at:at+4], "big")

    poses = [word(art.tension_at + 4 * i) for i in range(art.tension_ticks)]
    neutral, raised = word(poses[0]), word(poses[1])
    assert poses == [poses[0], *([poses[1], poses[0]] * 6), poses[0], poses[0]]
    assert word(neutral + 4) >> 16 == width
    y = lambda desc: int.from_bytes(file[desc+10:desc+12], "big", signed=True)
    assert y(raised) - y(neutral) == 2
    assert word(art.tension_at + 4 * len(poses)) == 1
    assert word(art.tension_at + 4 * (len(poses) + 1)) == art.tension_at + 4 * (len(poses) - 1)
