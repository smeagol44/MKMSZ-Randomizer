"""Read MKT's direct Block-press air-throw path for SMRE."""

from __future__ import annotations

from dataclasses import dataclass
from struct import unpack_from

from . import decompile, reading
from .mkt_fighter import MktRom

BLOCK_PRESS = 2
TRANSFER = 0x8004FDDC
AIR_DISPATCH = 0x8003FF30
AIR_THROW_TABLE = 0x800A7E60
CAPTURE = 0x800427D8
OPPONENT_ANIMATION = 0x8006D8D0
SELECT_ANIMATION = 0x8000F910
SOLO_PHASE = 0x80042668
PAIRED_PHASE = (0x8000DC24, 0x80075774)
RELEASE = 0x80042580
LAND_AND_BOUNCE = 0x80041998
LANDING_POSE_AND_SOUND = 0x80041948
DAMAGE_OPPONENT = 0x8006D824
JUMP = 0x8006EC50
SLEEP = 0x8005A88C


@dataclass(frozen=True)
class AirThrow:
    handler: int
    body: int
    # Height is relative to MKT's stage bottom, not a universal distance above the floor.
    caster_height_min: int
    reach_x_exclusive: int
    reach_y_exclusive: int
    victim_height_min: int
    caster_animation: tuple[int, int]
    victim_animation: tuple[int, int]
    solo_animation: tuple[int, ...]  # (table, slot, donor rate), or empty
    paired_rate: int
    wait_before_pair: int
    wait_after_release: int
    release: int
    damage: int
    victim_motion: tuple[tuple[int, int, int], ...]  # ordered signed 16.16 x, y, gravity
    caster_drop: tuple[int, int, int]
    impact_motion: tuple[int, int] | None = None  # terminal paired displacement in donor 16.16 pixels/tick


def _one(routine: reading.Reading, targets: tuple[int, ...]) -> reading.Call:
    matches = [call for call in routine.calls if call.target in targets]
    if len(matches) != 1:
        raise ValueError(f"air throw 0x{routine.entry:08X}: expected one call in {targets!r}")
    return matches[0]


def _constants(args: tuple[int | None, ...]) -> tuple[int, ...]:
    if any(arg is None for arg in args):
        raise ValueError("air throw has an unresolved routine argument")
    return tuple(arg for arg in args if arg is not None)


def _motion(call: reading.Call) -> tuple[int, int, int]:
    x, y, gravity = _constants(call.args[1:4])

    def signed(v: int) -> int:
        return (v ^ 0x80000000) - 0x80000000

    return signed(x), signed(y), signed(gravity)


def _impact_motion(rom: MktRom, fighter: int, table: int, slot: int, rate: int) -> tuple[int, int]:
    """Read the ending velocity implied by a stock paired victim's position script."""
    heap = rom.heap_bytes(fighter)
    root = (rom.table0(fighter) if table == 0 else rom.table1(fighter))[slot]
    offsets: list[tuple[int, int]] = []
    for at in range(root, min(root + 64 * 12, len(heap) - 3), 12):
        (token,) = unpack_from(">I", heap, at)
        if token == 0:
            break
        if token != 0x0A or at + 12 > len(heap):
            raise ValueError("unrecognized paired impact placement")
        _, dx, dy, frame = unpack_from(">IhhI", heap, at)
        if not 0x20 <= frame < len(heap):
            raise ValueError("unrecognized paired impact frame")
        # Token 0x0A uses signed coordinates, truncated after multiplication.
        offsets.append((int(dx * 80 / 100), int(dy * 85 / 100)))
    else:
        raise ValueError("paired impact placement has no terminator")
    if len(offsets) < 2:
        raise ValueError("paired impact needs two position samples")
    (old_x, old_y), (last_x, last_y) = offsets[-2:]
    # MKMSZ's jump takes positive away from the player; donor positions are
    # relative to the player but oriented by the victim's facing.
    dx = last_x - old_x if last_x >= 0 else old_x - last_x
    dy = last_y - old_y
    if dy <= 0 or rate <= 0:
        raise ValueError("paired impact does not move toward the ground")
    return dx * 0x10000 // rate, dy * 0x10000 // rate


def _geometry(handler: reading.Reading, transfer: reading.Call) -> tuple[int, int, int, int]:
    """Recognize the two stage-bottom checks around the two absolute-axis comparisons."""
    code = [ins for ins in handler.insns if ins.pc < transfer.pc]
    checks = [i for i, ins in enumerate(code) if ins.op == "slti" and ins.rt == 1]
    if len(checks) == 4:
        first, x, y, last = checks
        limits = [code[i].imm for i in checks]
        branches = [code[i + 1] for i in checks]
        x_loads = [ins.imm for ins in code[first:x] if ins.op == "lh"]
        y_loads = [ins.imm for ins in code[x:y] if ins.op == "lh"]
        # Both axes load actor coordinates and normalize the signed difference via bgez.
        axis_blocks = (code[first:x], code[x:y])
        if (
            all(b.op in ("beq", "bne", "beql", "bnel") and b.rs == 1 and b.rt == 0 for b in branches)
            and branches[0].op == "bne"
            and branches[-1].op in ("beq", "beql")
            and x_loads == [0x14, 0x14]
            and y_loads in ([0x18], [0x18, 0x18])  # a handler may keep caster y from its height check
            and all(any(ins.op == "bgez" for ins in block) for block in axis_blocks)
            and all(code[i - 1].op == "subu" and code[i - 1].rd == code[i].rs for i in (first, last))
            and 0x802576CE in handler.globals
            and all(0 < limit < 0x100 for limit in limits)
        ):
            caster, dx, dy, victim = limits
            return caster, dx, dy, victim
    raise ValueError(f"air throw 0x{handler.entry:08X}: unrecognized Block geometry")


def read(mkt: bytes, fighter: int) -> AirThrow:
    """Lift the shared air-throw ABI from its event table, dispatcher and callbacks."""
    rom = MktRom(mkt)
    handler = next((h for h in rom.handlers(fighter) if h.grid == "press" and h.event == BLOCK_PRESS), None)
    if handler is None:
        raise ValueError(f"MKT fighter {fighter} has no Block press handler")
    entry = reading.read(mkt, handler.address)
    transfer = _one(entry, (TRANSFER,))
    dispatch = reading.read(mkt, AIR_DISPATCH).insns
    if transfer.args[:2] != (1, AIR_DISPATCH) or not any(
        ins.op == "lw" and ins.imm == (AIR_THROW_TABLE & 0xFFFF) for ins in dispatch
    ):
        raise ValueError(f"air throw 0x{entry.entry:08X}: no shared airborne transfer")
    caster_min, dx, dy, victim_min = _geometry(entry, transfer)
    body = reading.read(mkt, rom.u32(AIR_THROW_TABLE + 4 * fighter))
    capture = _one(body, (CAPTURE,))
    args = _constants(capture.args[1:3])
    setup = decompile.decompile(mkt, CAPTURE, (0, *args))
    animations = {
        stmt.target: _constants(tuple(arg.const() for arg in stmt.args[:2]))
        for stmt in setup
        if stmt.kind == "call" and stmt.target in (SELECT_ANIMATION, OPPONENT_ANIMATION)
    }
    if animations.keys() != {SELECT_ANIMATION, OPPONENT_ANIMATION}:
        raise ValueError(f"air throw 0x{body.entry:08X}: capture animations unresolved")
    caster_table, caster_slot = animations[SELECT_ANIMATION]
    victim_table, victim_slot = animations[OPPONENT_ANIMATION]
    solo = next((call for call in body.calls if call.target == SOLO_PHASE), None)
    solo_animation = ()
    if solo is not None:
        intro = reading.read(mkt, SOLO_PHASE)
        solo_animation = _constants(_one(intro, (SELECT_ANIMATION,)).args[:2] + solo.args[:1])
    pair = _one(body, PAIRED_PHASE)
    (paired_rate,) = _constants(pair.args[:1])
    release_call = _one(body, (RELEASE,))
    (release,) = _constants(release_call.args[:1])
    release_body = reading.read(mkt, release)
    bounce = [call for call in release_body.calls if call.target == LAND_AND_BOUNCE]
    impact_motion = None
    if len(bounce) == 1 and len(release_body.calls) == 1:
        (damage,) = _constants(bounce[0].args[:1])
        motion_body = reading.read(mkt, LAND_AND_BOUNCE)
        _one(motion_body, (DAMAGE_OPPONENT,))
        _one(motion_body, (LANDING_POSE_AND_SOUND,))
        impact_motion = _impact_motion(rom, fighter, victim_table, victim_slot, paired_rate)
    else:
        (damage,) = _constants(_one(release_body, (DAMAGE_OPPONENT,)).args[:1])
        motion_body = release_body
    motions = tuple(_motion(call) for call in motion_body.calls if call.target == JUMP)
    if not motions:
        raise ValueError(f"air throw 0x{release:08X}: no victim motion")
    attacker_motion = body
    if not any(call.target == JUMP for call in body.calls):
        tail = body.calls[-1].target
        if not reading.MKT.is_code(tail):
            raise ValueError(f"air throw 0x{body.entry:08X}: caster drop unresolved")
        assert tail is not None
        attacker_motion = reading.read(mkt, tail)
    drop = _motion(_one(attacker_motion, (JUMP,)))
    before = sum(_constants(call.args[:1])[0] for call in body.calls if call.target == SLEEP and call.pc < pair.pc)
    after = sum(_constants(call.args[:1])[0] for call in body.calls if call.target == SLEEP and call.pc > release_call.pc)
    return AirThrow(
        entry.entry, body.entry, caster_min, dx, dy, victim_min, (caster_table, caster_slot),
        (victim_table, victim_slot), solo_animation, paired_rate, before, after,
        release, damage, motions, drop, impact_motion,
    )
