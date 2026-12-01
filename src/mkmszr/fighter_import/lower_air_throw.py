"""Native paired air-throw lowering for the disposable fighter proof."""
from __future__ import annotations

from dataclasses import dataclass, replace
from struct import unpack_from

from ..data.addresses import FILE_TABLE_ENTRY_SIZE, FILE_TABLE_ROM
from . import air_throw, body_build, effects, fighter_build, host, lower_special, physics
from . import lower_projectile as lp
from .description import FighterDescription
from .host import hi, lo
from .mips import Assembler

BLOCK_PRESS_SLOT = 0x800A059C
STOCK_BLOCK_PRESS = 0x8003C984
F_INPUT_TRANSFER = 0x80049D14
INPUT_OWNER = 0x68C
F_JUMP = 0x800321D0
F_FLIP = 0x8003188C
F_DAMAGE = 0x8002E1FC
F_GRAB_XP = 0x8002E104
F_GROUND_IMPACT = 0x800546E8
F_MONK_MORPH = 0x800572C4
MONK_BASE_FILE = 0x801AE46C
HOLD_ACTION = 0x504  # native held action: suppresses floor checks and ordinary damage
FALL_ACTION = 0x30A
RECOIL_ROOT = 0x1E
PAIRED_VICTIM_SLOT = 0x26
NO_FLOOR = 0x7FBC00

# Common-code fighter types with a directly usable stock slot 0x26; their file
# identities are in Enemy-Randomization, "Constructor resource bundles".
VICTIM_FILES = {
    0x00: 0x88, 0x01: 0x89, 0x02: 0x89, 0x03: 0x8B, 0x09: 0x25,
    0x0D: 0x1F, 0x0E: 0x22, 0x14: 0x8E, 0x1A: 0x8C,
}


@dataclass(frozen=True)
class Phase:
    script: int
    waits: tuple[int, ...]


def request_scripts(
    fighter: FighterDescription, move: air_throw.AirThrow, *, follow_branches: bool = True
) -> tuple[FighterDescription, tuple[int, ...]]:
    """Request the donor's solo and paired poses from the existing body importer."""
    scripts = dict(fighter.body.secondary_scripts)
    keys = []
    roots = [move.solo_animation[:2], move.caster_animation] if move.solo_animation else [move.caster_animation]
    for table, slot in roots:
        key = next((i for i in range(body_build.VIRTUAL_SCRIPT, 0x80) if i not in scripts), None)
        if key is None:
            raise ValueError("No virtual body slot for the air grab")
        scripts[key] = (table, slot, 1)
        keys.append(key)
    branches = fighter.body.branch_scripts
    if follow_branches:
        branches |= frozenset(keys)
    return replace(fighter, body=replace(fighter.body, secondary_scripts=scripts, branch_scripts=branches)), tuple(keys)


def _ticks(donor_ticks: int) -> int:
    return (donor_ticks * physics.HOST_HZ + physics.DONOR_HZ - 1) // physics.DONOR_HZ


def _phase(file: bytes, script: int, words: int, rate: int) -> Phase:
    frames = words - 1
    if frames < 1 or file[script + 4 * frames:script + 4 * words] != bytes(4):
        raise ValueError("Expected one finite air-grab body phase")
    waits = tuple(_ticks((n + 1) * rate) - _ticks(n * rate) for n in range(frames))
    return Phase(script, waits)


def _victim_roots(clean: bytes) -> tuple[int, ...]:
    roots = [0] * (max(VICTIM_FILES) + 1)
    for actor_type, file_id in VICTIM_FILES.items():
        at = FILE_TABLE_ROM + file_id * FILE_TABLE_ENTRY_SIZE
        start, end, compression = unpack_from(">III", clean, at)
        data = clean[start:end]
        root = body_build.be32(data, 4 * PAIRED_VICTIM_SLOT)
        if compression or not 0 < root <= len(data) - 64:
            raise ValueError(f"Unexpected slot 0x26 in fighter file {file_id:#x}")
        terms = unpack_from(">16I", data, root)
        if terms[15] or any(terms[i] != 0xA or not 0x104 <= terms[i + 2] < len(data)
                            for i in range(0, 15, 3)):
            raise ValueError(f"Expected five paired grab frames in fighter file {file_id:#x}")
        roots[actor_type] = root
    return tuple(roots)


def _load_word(a: Assembler, reg: str, address: int) -> None:
    a.lui(reg, host.hi(address))
    a.lw(reg, host.lo(address), reg)


def _current(a: Assembler, reg: str) -> None:
    a.lui("t0", host.hi(host.CURRENT_CTRL))
    a.sw(reg, host.lo(host.CURRENT_CTRL), "t0")


def _clearance(a: Assembler, ctrl: str, obj: str, minimum: int, no: str) -> None:
    a.lhu("t0", host.CTRL_AIRBORNE, ctrl)
    a.beqz("t0", no)
    a.lhu("t0", 0x6B0, ctrl)  # attached to a rope or other object
    a.bnez("t0", no)
    a.lw("t0", host.ACTOR_PATH, obj)
    a.bnez("t0", no)  # first proof uses free horizontal movement
    a.lw("t0", host.CTRL_GROUND, ctrl)
    a.li("t1", NO_FLOOR)
    a.slt("t1", "t0", "t1")
    a.beqz("t1", no)
    a.lw("t1", host.ACTOR_Y, obj)
    a.subu("t0", "t0", "t1")
    a.li("t1", minimum * host.UNITS_PER_TEXEL << 8)
    a.slt("t0", "t0", "t1")
    a.bnez("t0", no)


def _emit_picker(a: Assembler, move: air_throw.AirThrow, roots: tuple[int, ...], floor_datum_px: int) -> None:
    """Select a single enemy from the native floor-checked process classes."""
    a.label("air_pick")
    a.addiu("sp", "sp", -0x30)
    a.sw("ra", 0x2C, "sp")
    for i, reg in enumerate(("s0", "s1", "s2", "s3", "s4")):
        a.sw(reg, 0x10 + 4 * i, "sp")
    a.move("s0", "a0")
    a.move("s2", "zero")
    a.lhu("t0", lp.CTRL_HEALTH, "s0")
    a.beqz("t0", "air_pick_done")
    a.lhu("t0", host.CTRL_STATE_FLAGS, "s0")
    a.andi("t0", "t0", 0x1C)  # native airborne transfer busy mask
    a.bnez("t0", "air_pick_done")
    a.lui("t0", host.hi(host.SPECIAL_LOCK))
    a.lhu("t0", host.lo(host.SPECIAL_LOCK), "t0")
    a.bnez("t0", "air_pick_done")
    a.lw("s1", host.CTRL_ACTOR, "s0")
    a.beqz("s1", "air_pick_done")
    _clearance(a, "s0", "s1", max(1, move.caster_height_min - floor_datum_px), "air_pick_done")
    a.li("s3", move.reach_x_exclusive * host.UNITS_PER_TEXEL << 8)
    a.li("s4", 2)
    a.label("air_pick_loop")
    a.move("a0", "s4")
    a.li("a1", 0xFFFF)
    a.jal(lp.F_FIND_CLASS)
    a.beqz("v0", "air_pick_next")
    a.lhu("t0", lp.CTRL_HEALTH, "v0")
    a.beqz("t0", "air_pick_next")
    a.lhu("t0", host.CTRL_STATE_FLAGS, "v0")
    a.andi("t0", "t0", 0x18)  # allow ordinary air hit reactions (bit 0x04)
    a.bnez("t0", "air_pick_next")
    a.lhu("t0", host.CTRL_ACTION_ID, "v0")
    a.li("t1", HOLD_ACTION)
    a.beq("t0", "t1", "air_pick_next")
    a.lw("t3", host.CTRL_ACTOR, "v0")
    a.beqz("t3", "air_pick_next")
    _clearance(a, "v0", "t3", max(1, move.victim_height_min - floor_datum_px), "air_pick_next")
    a.lw("t0", host.ACTOR_Z, "s1")
    a.lw("t1", host.ACTOR_Z, "t3")
    a.subu("t0", "t0", "t1")
    lp._abs(a, "t0", "t0", "t1")
    a.slti("t0", "t0", 0x2000)
    a.beqz("t0", "air_pick_next")
    a.lhu("t0", 0x78, "t3")
    a.slti("t1", "t0", len(roots))
    a.beqz("t1", "air_pick_next")
    a.sll("t1", "t0", 2)
    a.la("t2", "air_victim_roots")
    a.addu("t1", "t1", "t2")
    a.lw("t2", 0, "t1")
    a.beqz("t2", "air_pick_next")
    a.lw("t1", host.ACTOR_FILE_BASE, "t3")
    a.li("t4", 2)
    a.bne("t0", "t4", "air_pick_asset")
    _load_word(a, "t1", MONK_BASE_FILE)
    _load_word(a, "t4", effects.PROCESS_FREE_LIST)  # native MONK3 morph drops its detached staff
    a.beqz("t4", "air_pick_next")
    a.label("air_pick_asset")
    a.beqz("t1", "air_pick_next")
    a.lw("t0", 4 * PAIRED_VICTIM_SLOT, "t1")
    a.bne("t0", "t2", "air_pick_next")
    for field, bound in ((host.ACTOR_Y, move.reach_y_exclusive * host.UNITS_PER_TEXEL << 8),
                         (host.ACTOR_X, None)):
        a.lw("t0", field, "s1")
        a.lw("t1", field, "t3")
        a.subu("t0", "t0", "t1")
        lp._abs(a, "t0", "t0", "t1")
        if bound is not None:
            a.li("t2", bound)
        else:
            a.move("t2", "s3")
        a.slt("t1", "t0", "t2")
        a.beqz("t1", "air_pick_next")
    a.move("s3", "t0")
    a.move("s2", "v0")
    a.label("air_pick_next")
    a.addiu("s4", "s4", 1)
    a.slti("t0", "s4", 4)
    a.bnez("t0", "air_pick_loop")
    a.label("air_pick_done")
    a.move("v0", "s2")
    for i, reg in enumerate(("s0", "s1", "s2", "s3", "s4")):
        a.lw(reg, 0x10 + 4 * i, "sp")
    a.lw("ra", 0x2C, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x30)


def _emit_press(a: Assembler, gate_va: int | None = None) -> None:
    a.label("air_block_press")
    a.addiu("sp", "sp", -0x18)
    a.sw("ra", 0x14, "sp")
    _load_word(a, "t0", host.CURRENT_CTRL)
    a.lw("a0", INPUT_OWNER, "t0")
    a.beqz("a0", "air_stock_block")
    _load_word(a, "t0", host.PLAYER_CTRL)
    a.bne("a0", "t0", "air_stock_block")
    if gate_va is not None:  # a power (description air_throw_power): its slot's tier, as a special
        a.lui("a0", hi(lower_special.CURRENT_XP))
        a.lw("a0", lo(lower_special.CURRENT_XP), "a0")
        a.jal(lower_special.F_TIER)
        a.lui("t0", hi(gate_va + 2))
        a.lh("t0", lo(gate_va + 2), "t0")  # the slot's threshold N (slti v0, v0, N)
        a.slt("t1", "v0", "t0")
        a.bnez("t1", "air_stock_block")
        # The evaluator takes XP in a0 and leaves it spent (0): reload the player's controller
        # for air_pick (owner save state 2026-12-01: air_pick(0) read 0x654 and the game thread
        # stopped on every Block press once the tier was reached).
        _load_word(a, "t0", host.CURRENT_CTRL)
        a.lw("a0", INPUT_OWNER, "t0")
    a.jal_label("air_pick")
    a.beqz("v0", "air_stock_block")
    a.li("a0", 1)
    a.la("a1", "air_caster")
    a.lw("ra", 0x14, "sp")
    a.addiu("sp", "sp", 0x18)
    a.j(F_INPUT_TRANSFER)
    a.label("air_stock_block")
    a.lw("ra", 0x14, "sp")
    a.addiu("sp", "sp", 0x18)
    a.j(STOCK_BLOCK_PRESS)


def _valid_pair(a: Assembler, otherwise: str) -> None:
    a.move("a0", "s4")
    a.li("a1", 0xFFFF)
    a.jal(lp.F_FIND_CLASS)
    a.bne("v0", "s2", otherwise)
    a.lw("t0", host.CTRL_ACTOR, "s2")
    a.bne("t0", "s3", otherwise)
    a.lhu("t0", host.CTRL_ACTION_ID, "s2")
    a.li("t1", HOLD_ACTION)
    a.bne("t0", "t1", otherwise)
    a.lhu("t0", lp.CTRL_HEALTH, "s2")
    a.beqz("t0", otherwise)


def _paired_velocity(donor_velocity: int) -> int:
    return donor_velocity * host.UNITS_PER_TEXEL * physics.DONOR_HZ // (
        physics.HOST_HZ * physics.HOST_INTEGRATION_FACTOR
    )


def _jump(a: Assembler, x: int, y: int, gravity: int, *, recoil: bool = False, paired_impact: bool = False) -> None:
    a.sw("zero", 0x70C, "s0")  # disable native per-jump callback
    a.move("a0", "s1")
    velocity = _paired_velocity if paired_impact else physics.convert_velocity
    a.li("a1", velocity(x))
    a.li("a2", velocity(y))
    a.li("a3", physics.convert_acceleration(gravity))
    a.li("t0", 5 if recoil else 0xFFF)
    a.sw("t0", 0x10, "sp")
    a.li("t0", RECOIL_ROOT if recoil else -1)
    a.sw("t0", 0x14, "sp")
    a.jal(F_JUMP)


def _wait(a: Assembler, label: str) -> None:
    """Wait s7 gameplay passes even when the scheduler accounts for multiple retraces."""
    a.beqz("s7", label + "_done")
    a.label(label)
    host.sleep_tick(a)
    a.addiu("s7", "s7", -1)
    a.bnez("s7", label)
    a.label(label + "_done")


def _emit_actions(
    a: Assembler, move: air_throw.AirThrow, phases: tuple[Phase, ...], *, legacy_release: bool = False
) -> None:
    a.label("air_caster")
    a.addiu("sp", "sp", -0x28)
    host.load_controller(a)
    a.move("a0", "s0")
    a.jal_label("air_pick")
    a.beqz("v0", "air_caster_fall")
    a.move("s2", "v0")
    a.lw("s3", host.CTRL_ACTOR, "s2")
    a.lhu("s4", 0x6D8, "s2")
    a.lhu("t0", 0x78, "s3")
    a.li("t1", 2)
    a.bne("t0", "t1", "air_pair_setup")
    _current(a, "s2")
    a.move("a0", "s3")
    a.jal(F_MONK_MORPH)
    _current(a, "s0")
    a.label("air_pair_setup")
    a.sw("s2", host.CTRL_OPPONENT, "s0")
    a.sw("s3", 0x63C, "s0")
    a.sw("s0", host.CTRL_OPPONENT, "s2")
    a.sw("s1", 0x63C, "s2")
    a.lw("s7", host.ACTOR_X, "s1")
    a.lw("t0", host.ACTOR_X, "s3")
    a.slt("s7", "t0", "s7")
    a.sll("s7", "s7", 4)
    for actor, tag in (("s1", "caster"), ("s3", "victim")):
        a.lhu("t0", lp.ACTOR_FLAGS, actor)
        a.andi("t0", "t0", lp.FACING_BIT)
        a.beq("t0", "s7", f"air_{tag}_faced")
        a.move("a0", actor)
        a.jal(F_FLIP)
        a.label(f"air_{tag}_faced")
        a.li("t0", lp.FACING_BIT)
        a.xor("s7", "s7", "t0")
    a.move("a0", "s1")
    a.li("a1", host.BUSY_INPUT_MAP)
    a.jal(host.F_INPUT_MAP)
    host.set_special_lock(a)
    for ctrl, actor, busy_flag in (("s0", "s1", 0x10), ("s2", "s3", 0x04)):
        host.stop(a, actor)
        a.lhu("t0", host.CTRL_STATE_FLAGS, ctrl)
        a.ori("t0", "t0", busy_flag)
        a.sh("t0", host.CTRL_STATE_FLAGS, ctrl)
        a.li("t0", HOLD_ACTION)
        a.sh("t0", host.CTRL_ACTION_ID, ctrl)
    a.lw("t0", 0x64, "s3")
    a.ori("t0", "t0", 0x100)  # as native grounded hold marks the victim
    a.sw("t0", 0x64, "s3")
    a.move("a0", "s2")
    a.la("a1", "air_victim_hold")
    a.jal(host.F_INSTALL)
    a.lw("t0", host.ACTOR_FILE_BASE, "s3")
    a.lw("t1", 4 * PAIRED_VICTIM_SLOT, "t0")
    a.addu("t1", "t1", "t0")
    a.sw("t1", host.CTRL_SCRIPT_CURSOR, "s2")
    a.jal_label("air_victim_step")

    for index, phase in enumerate(phases):
        tag = f"air_phase_{index}"
        paired = index == len(phases) - 1
        if paired and move.wait_before_pair:
            a.li("s7", _ticks(move.wait_before_pair))
            _wait(a, "air_wait_before_pair")
        host.set_cursor(a, phase.script)
        a.la("s5", tag + "_times")
        a.li("s6", len(phase.waits))
        a.label(tag)
        _valid_pair(a, "air_caster_fall")
        host.advance_animation(a)
        if paired:
            a.jal_label("air_victim_step")
        a.lw("s7", 0, "s5")
        _wait(a, tag + "_wait")
        a.addiu("s5", "s5", 4)
        a.addiu("s6", "s6", -1)
        a.bnez("s6", tag)

    _valid_pair(a, "air_caster_fall")
    a.move("a0", "s2")
    a.la("a1", "air_victim_release")
    a.jal(host.F_INSTALL)
    if move.wait_after_release:
        a.li("s7", _ticks(move.wait_after_release))
        _wait(a, "air_wait_after_release")
    a.label("air_caster_fall")
    host.set_action_id(a, FALL_ACTION)
    _jump(a, *move.caster_drop)
    host.exit_action(a, "air_caster_exit")

    a.label("air_victim_step")
    a.lw("t1", host.CTRL_SCRIPT_CURSOR, "s2")
    a.lw("t1", 0, "t1")
    a.beqz("t1", "air_victim_step_done")
    a.addiu("sp", "sp", -0x18)
    a.sw("ra", 0x14, "sp")
    _current(a, "s2")
    a.move("a0", "s3")
    a.jal(host.F_ANIM_ADVANCE)
    _current(a, "s0")
    a.lw("ra", 0x14, "sp")
    a.addiu("sp", "sp", 0x18)
    a.label("air_victim_step_done")
    a.jr_ra()
    a.nop()

    a.label("air_victim_hold")
    a.addiu("sp", "sp", -0x28)
    host.load_controller(a)
    a.lw("s3", host.CTRL_OPPONENT, "s0")
    budget = sum(sum(p.waits) for p in phases) + _ticks(move.wait_before_pair) + 8
    a.li("s4", budget)
    a.label("air_victim_wait")
    _load_word(a, "t1", host.PLAYER_CTRL)
    a.beqz("t1", "air_victim_abort")
    a.bne("t1", "s3", "air_victim_abort")
    a.lw("t0", host.CTRL_OPPONENT, "s3")
    a.bne("t0", "s0", "air_victim_abort")
    a.lw("t0", host.CTRL_ACTOR, "s3")
    a.lw("t1", 0x63C, "s0")
    a.bne("t0", "t1", "air_victim_abort")
    a.lhu("t0", host.CTRL_ACTION_ID, "s3")
    a.li("t1", HOLD_ACTION)
    a.bne("t0", "t1", "air_victim_abort")
    host.sleep_tick(a)
    a.addiu("s4", "s4", -1)
    a.bnez("s4", "air_victim_wait")
    a.label("air_victim_abort")
    a.move("s2", "zero")
    a.beq("zero", "zero", "air_victim_fall")
    a.label("air_victim_release")
    a.addiu("sp", "sp", -0x28)
    host.load_controller(a)
    a.li("s2", 1)

    a.label("air_victim_fall")
    a.sw("zero", host.ACTOR_NO_GROUND_STICK, "s1")
    a.lw("t0", 0x64, "s1")
    a.li("t1", ~0x100)
    a.and_("t0", "t0", "t1")
    a.sw("t0", 0x64, "s1")
    host.set_action_id(a, FALL_ACTION)
    bounce = move.victim_motion[0]
    if not legacy_release and move.impact_motion is not None:
        # The donor snaps to the floor. Carry its final paired displacement
        # into the host's floor-checked jump so the slam travels to contact.
        a.beqz("s2", "air_victim_abort_drop")
        _jump(a, *move.impact_motion, bounce[2], paired_impact=True)
        a.j_label("air_victim_landed")
        a.label("air_victim_abort_drop")
    _jump(a, 0, 0, bounce[2])
    a.beqz("s2", "air_victim_exit")
    if not legacy_release and move.impact_motion is not None:
        a.label("air_victim_landed")
        a.jal(F_GROUND_IMPACT)
    a.move("a0", "s0")
    a.li("a1", 12)  # stock successful grounded grab award
    a.jal(F_GRAB_XP)
    a.li("t0", move.damage)
    a.sh("t0", 0x18, "sp")
    a.move("a0", "s0")
    a.addiu("a1", "sp", 0x18)
    a.jal(F_DAMAGE)
    for motion in move.victim_motion:
        _jump(a, *motion, recoil=True)
    a.label("air_victim_exit")
    a.move("a0", "s1")
    a.jal(host.F_EXIT)
    a.label("air_victim_exit_wait")
    host.sleep_tick(a)
    a.beq("zero", "zero", "air_victim_exit_wait")

    for i, phase in enumerate(phases):
        a.label(f"air_phase_{i}_times")
        for ticks in phase.waits:
            a.raw(ticks)


def emit(
    a: Assembler, clean: bytes, built: fighter_build.Built, move: air_throw.AirThrow,
    slots: tuple[int, ...], *, floor_datum_px: int, legacy_release: bool = False,
    gate_va: int | None = None,
) -> None:
    """Lower the paired action once the translated body scripts have file offsets.
    ``gate_va``: the stock tier gate the press needs (an air throw that is a power)."""
    scripts = built.report["body_scripts"]
    rates = (move.solo_animation[2], move.paired_rate) if move.solo_animation else (move.paired_rate,)
    phases = tuple(_phase(built.file87, *scripts[slot], rate) for slot, rate in zip(slots, rates, strict=True))
    roots = _victim_roots(clean)
    _emit_press(a, gate_va)
    _emit_picker(a, move, roots, floor_datum_px)
    _emit_actions(a, move, phases, legacy_release=legacy_release)
    a.label("air_victim_roots")
    for root in roots:
        a.raw(root)


def install(
    rom: bytearray, clean: bytes, built: fighter_build.Built, move: air_throw.AirThrow,
    slots: tuple[int, ...], payload_end: int, *, floor_datum_px: int, legacy_release: bool = False,
) -> dict[str, int]:
    """Install on the prototype Block press slot after linking the shared donor-driven action."""
    offset = (payload_end - fighter_build.SCRATCH_ROM + 15) & ~15
    at = fighter_build.SCRATCH_ROM + offset
    entry = built.link_va + offset
    a = Assembler(entry, cached_calls=True)
    emit(a, clean, built, move, slots, floor_datum_px=floor_datum_px, legacy_release=legacy_release)
    blob = a.link()
    end = at + len(blob)
    if end > fighter_build.SCRATCH_ROM + fighter_build.PAYLOAD_LIMIT or rom[at:end] != clean[at:end]:
        raise ValueError("Air-grab lowering exceeds or overlaps the proof payload")
    site = BLOCK_PRESS_SLOT - fighter_build.VA_TO_ROM
    stock = STOCK_BLOCK_PRESS.to_bytes(4, "big")
    if rom[site:site + 4] != clean[site:site + 4] or clean[site:site + 4] != stock:
        raise ValueError("Unexpected Block press callback")
    rom[site:site + 4] = entry.to_bytes(4, "big")
    rom[at:end] = blob
    return {"entry": entry, "rom_start": at, "rom_end": end}
