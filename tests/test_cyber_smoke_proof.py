from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest
from mips_eval import Machine

from mkmszr.fighter_import import cyber_smoke_ambient as ambient
from mkmszr.fighter_import import effects, host, lower_projectile, sound
from mkmszr.fighter_import.mips import REG, Assembler

PROOFS = Path(__file__).resolve().parents[1] / "Experimental" / "FighterRecompilerProofs"
CLEAN = os.environ.get("MKMSZR_CLEAN_ROM")
MKT = os.environ.get("MKMSZR_MKT_ROM")


def _module(name: str):
    spec = importlib.util.spec_from_file_location(name, PROOFS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("gap", "live", "state", "stage_event", "stealth", "active_player", "expected"),
    [
        # PUFF_GAP (2026-11-30): a burst of two only once no puff is alive
        (True, 0, 0, 2, False, True, 2), (True, 1, 0, 2, False, True, 0),
        (True, 2, 0, 2, False, True, 0), (True, 3, 0, 2, False, True, 0),
        # the earlier rule (up to three live puffs, topped up), kept for its pinned build
        (False, 0, 0, 2, False, True, 2), (False, 1, 0, 2, False, True, 2),
        (False, 2, 0, 2, False, True, 1), (False, 3, 0, 2, False, True, 0),
        (True, 0, 1, 2, False, True, 2), (True, 0, 2, 2, False, True, 0),
        (True, 0, 3, 2, False, True, 0), (True, 0, 0, 7, False, True, 0),
        (True, 0, 0, 2, True, True, 0), (True, 0, 0, 2, False, False, 0),
    ],
)
def test_ambient_puff_admission(
    monkeypatch: pytest.MonkeyPatch,
    gap: bool, live: int, state: int, stage_event: int, stealth: bool, active_player: bool, expected: int
) -> None:
    monkeypatch.setattr(ambient, "PUFF_GAP", gap)
    base = 0xA0100000
    a = Assembler(base, cached_calls=True)
    ambient.emit(a)
    a.label("ambient_spawn_xy")
    a.j(effects.F_PROCESS_CREATE)  # stub: count each admission and return to scheduler wrapper
    a.label("ambient_descriptor")
    a.raw(0)
    m = Machine(a.link(), base)
    actor, player, source_file = 0x80200000, 0x80201000, 0x80300000
    sentinel = lower_projectile.CONTROLLER_LIST
    m.store(lower_projectile.GAME_STATE, state << 16)
    m.store(ambient.STAGE_EVENT_STATE, stage_event << 16)
    m.store(host.PLAYER_CTRL, player)
    m.store(lower_projectile.PLAYER_ACTOR, actor)
    m.store(player + host.CTRL_ACTOR, actor)
    m.store(player + lower_projectile.CTRL_HEALTH, 100 << 16)
    m.store(player + 0x6BC, 0x10000000 if stealth else 0)
    m.store(actor + 0x78, lower_projectile.PLAYER_TYPE << 16)
    m.store(actor + host.ACTOR_FILE_BASE, source_file)
    m.store(effects.FILE87_BASE_PTR, source_file)
    tail = sentinel
    for index in range(live + 1):
        puff = 0x80210000 + index * 0x720
        m.store(tail, puff)
        m.store(puff + 0x6D8, effects.EFFECT_PROCESS_ID << 16)
        m.store(puff + effects.FX_DESCRIPTOR, a.labels["ambient_descriptor"] if index < live else 1)
        tail = puff
    m.store(tail, player if active_player else 0)
    m.regs[REG["ra"]], m.regs[REG["sp"]] = 0x800131AC, 0x80205000
    stop = m.run(base)
    assert stop.target == ambient.SCHEDULER
    stop = m.run(stop.resume)
    for _ in range(expected):
        assert stop.target == effects.F_PROCESS_CREATE
        assert m.load(host.CURRENT_CTRL) == sentinel
        assert m.regs[REG["a0"]] == actor
        stop = m.run(m.regs[REG["ra"]])
    assert (stop.kind, stop.target) == ("return", 0x800131AC)
    assert m.load(host.CURRENT_CTRL) == 0


@pytest.mark.parametrize(("state", "event", "live_file", "relocated", "jumps"), [
    (0, 2, 0x80300000, 0xA034C180, True),
    (1, 2, 0x80300000, 0xA034C180, True),
    (3, 2, 0x80300000, 0xA034C180, False),
    (0, 7, 0x80300000, 0xA034C180, False),
    (0, 2, 0x80301000, 0xA034C180, False),
    (0, 2, 0x80300000, 0, False),
])
def test_fixed_puff_gate_runs_scheduler_and_checks_current_file(state, event, live_file, relocated, jumps):
    base = 0xA01B30F0
    a = Assembler(base, cached_calls=True)
    ambient.emit_scheduler_gate(a, "slot", 0x4C180)
    a.label("slot")
    a.raw(relocated)
    m = Machine(a.link(), base)
    m.store(lower_projectile.GAME_STATE, state << 16)
    m.store(ambient.STAGE_EVENT_STATE, event << 16)
    actor = 0x80200000
    m.store(lower_projectile.PLAYER_ACTOR, actor)
    m.store(actor + host.ACTOR_FILE_BASE, live_file)
    m.regs[REG["ra"]], m.regs[REG["sp"]] = 0x800131AC, 0x80205000
    stop = m.run(base)
    assert stop.target == ambient.SCHEDULER
    # A scheduler iteration can change the stage event or arena before the gate runs.
    stop = m.run(stop.resume)
    assert stop.target == (relocated if jumps else 0x800131AC)


@pytest.mark.skipif(not (CLEAN and MKT), reason="needs host and donor ROMs")
def test_proof_hosts_all_three_donor_spear_cues() -> None:
    builder = _module("MKMSZR_build_cyber-smoke_proof_v01")
    clean, mkt = Path(CLEAN).read_bytes(), Path(MKT).read_bytes()
    rom, built = builder.build(clean, mkt, 10)
    bank = sound.MktSoundBank(mkt)
    reel = built.report["reel_sounds"]["spear"]
    events = (reel["reel_0"], reel["reel_1"], built.chains["fighter sound 2"])
    chains = {chain.event: chain for chain in built.report["chains_used"]}
    for i, event in enumerate(events):
        donor = bank.event(bank.fighter_event(14, i))
        chain = chains[event]
        track = sound.host_track_rom(clean, event)
        subpatch = sound.MSZ_SUBPATCHES + 20 * chain.subpatch
        wave = sound.MSZ_WAVES + 24 * chain.wave
        book = sound.MSZ_BOOKS + 264 * chain.wave
        sample = sound.MSZ_TBL + int.from_bytes(rom[wave:wave + 4], "big")
        assert donor.event == 0xFD + i
        assert rom[track + 4:track + 32] == donor.track[4:]
        assert rom[subpatch:subpatch + 20] == donor.subpatch[:10] + chain.wave.to_bytes(2, "big") + donor.subpatch[12:]
        assert rom[wave + 4:wave + 24] == donor.wave[4:]
        assert rom[book:book + 264] == donor.book
        assert rom[sample:sample + len(donor.sample)] == donor.sample
