"""Optional ambient presentation for the disposable Cyber Smoke proof."""
from __future__ import annotations

from mkmszr.fighter_import import (
    body_build,
    effects,
    fighter_build,
    host,
    lower_projectile,
    lower_special,
    mkt_effects,
)
from mkmszr.fighter_import.mips import Assembler

SCHEDULER_SITE = 0x800131A4
SCHEDULER = 0x80028610
LIVE_PUFF_LIMIT = 3
STAGE_EVENT_STATE = 0x802ECE18
ACTIVE_STAGE = 2  # native Pause and Inventory entry both use this stage event state

# Four bursts over 18 gameplay updates. Positions in sprite pixels centred on
# MKMSZ's body anchor, with the range of MKT's paired ambient children.
BURSTS = (
    (4, (-13, -22), (11, 13)),
    (5, (16, -15), (-5, 22)),
    (4, (-18, 4), (6, -28)),
    (5, (14, 19), (-7, -9)),
)


def emit(a: Assembler, *, legacy_pause_gate: bool = False, lower_px: int = 0) -> None:
    """Call the native scheduler, then admit a new burst if the stage can host it."""
    a.label("ambient_tick")
    a.addiu("sp", "sp", -0x28)
    a.sw("ra", 0x24, "sp")
    for i, register in enumerate(("s0", "s1", "s2", "s3", "s4")):
        a.sw(register, 0x10 + 4 * i, "sp")
    a.jal(SCHEDULER)
    a.li("t0", lower_projectile.GAME_STATE)
    if legacy_pause_gate:
        a.lh("t0", 0, "t0")
        a.li("t1", 1)
        a.bne("t0", "t1", "ambient_done")
    else:
        # Ordinary entry sets this halfword to 0; Start resume sets it to 1.
        a.lhu("t1", 0, "t0")
        a.slti("t1", "t1", 2)
        a.beqz("t1", "ambient_done")
        a.lhu("t1", STAGE_EVENT_STATE - lower_projectile.GAME_STATE, "t0")
        a.li("t0", ACTIVE_STAGE)
        a.bne("t1", "t0", "ambient_done")
    a.li("t0", host.PLAYER_CTRL)
    a.lw("a0", 0, "t0")
    a.beqz("a0", "ambient_done")
    a.lhu("t0", lower_projectile.CTRL_HEALTH, "a0")
    a.beqz("t0", "ambient_done")
    a.lhu("t0", lower_special.CTRL_STEALTH, "a0")
    a.andi("t0", "t0", lower_special.STEALTH_BIT)
    a.bnez("t0", "ambient_done")
    a.lw("s0", host.CTRL_ACTOR, "a0")
    a.beqz("s0", "ambient_done")
    a.li("t0", lower_projectile.PLAYER_ACTOR)
    a.lw("t0", 0, "t0")
    a.bne("s0", "t0", "ambient_done")
    a.lhu("t0", 0x78, "s0")
    a.li("t1", lower_projectile.PLAYER_TYPE)
    a.bne("t0", "t1", "ambient_done")
    a.li("t0", effects.FILE87_BASE_PTR)
    a.lw("t0", 0, "t0")
    a.beqz("t0", "ambient_done")
    a.lw("t1", host.ACTOR_FILE_BASE, "s0")
    a.bne("t0", "t1", "ambient_done")
    a.la("t0", "ambient_cadence")
    a.lw("t1", 0, "t0")
    a.beqz("t1", "ambient_burst")
    a.addiu("t1", "t1", -1)
    a.sw("t1", 0, "t0")
    a.beq("zero", "zero", "ambient_done")

    a.label("ambient_burst")
    a.lw("t1", 4, "t0")
    a.la("s4", "ambient_placements")
    a.sll("t2", "t1", 3)
    a.sll("t3", "t1", 2)
    a.addu("t2", "t2", "t3")
    a.addu("s4", "s4", "t2")
    a.lw("t2", 0, "s4")
    a.addiu("t1", "t1", 1)
    a.andi("t1", "t1", len(BURSTS) - 1)
    a.sw("t2", 0, "t0")
    a.sw("t1", 4, "t0")

    # Scan every active process before admitting either child. The same identity
    # covers pending construction, visible animation and texture release.
    a.li("s1", lower_projectile.CONTROLLER_LIST)
    a.la("s2", "ambient_descriptor")
    a.li("s3", LIVE_PUFF_LIMIT)
    a.li("t0", lower_projectile.CONTROLLER_CAPACITY)
    a.lw("t1", 0, "s1")
    a.move("t2", "zero")
    a.label("ambient_scan")
    a.beqz("t1", "ambient_admit")
    a.beqz("t0", "ambient_done")
    a.bne("t1", "a0", "ambient_check_puff")
    a.li("t2", 1)
    a.label("ambient_check_puff")
    a.lhu("t3", 0x6D8, "t1")
    a.li("t4", effects.EFFECT_PROCESS_ID)
    a.bne("t3", "t4", "ambient_next")
    a.lw("t3", effects.FX_DESCRIPTOR, "t1")
    a.bne("t3", "s2", "ambient_next")
    a.addiu("s3", "s3", -1)
    a.beqz("s3", "ambient_done")
    a.label("ambient_next")
    a.lw("t1", 0, "t1")
    a.addiu("t0", "t0", -1)
    a.beq("zero", "zero", "ambient_scan")

    a.label("ambient_admit")
    a.beqz("t2", "ambient_done")  # Inventory can replace the gameplay list.
    # The scheduler leaves CURRENT_CTRL null. Native process creation inserts
    # after CURRENT_CTRL, so use its list sentinel until both attempts finish.
    a.lui("t0", host.hi(host.CURRENT_CTRL))
    a.sw("s1", host.lo(host.CURRENT_CTRL), "t0")
    for index in (1, 2):
        if index == 2:
            a.addiu("s3", "s3", -1)
            a.beqz("s3", "ambient_restore")
        a.move("a0", "s0")
        a.move("a1", "s2")
        a.lw("a2", 4 * index, "s4")
        a.li("a3", effects.FRONT_SUBLAYER)
        a.jal_label("ambient_spawn_xy")
    a.label("ambient_restore")
    a.lui("t0", host.hi(host.CURRENT_CTRL))
    a.sw("zero", host.lo(host.CURRENT_CTRL), "t0")
    a.label("ambient_done")
    for i, register in enumerate(("s0", "s1", "s2", "s3", "s4")):
        a.lw(register, 0x10 + 4 * i, "sp")
    a.lw("ra", 0x24, "sp")
    a.jr_ra()
    a.addiu("sp", "sp", 0x28)

    a.label("ambient_cadence")
    a.raw(0)
    a.raw(0)
    a.label("ambient_placements")
    for interval, *pair in BURSTS:
        a.raw(interval - 1)
        for dx, dy in pair:
            a.raw((((dy + lower_px) * host.UNITS_PER_TEXEL) << 16) | ((dx * host.UNITS_PER_TEXEL) & 0xFFFF))


def install(
    rom: bytearray, clean: bytes, mkt: bytes, payload_end: int, *, legacy_pause_gate: bool = False,
    lower_px: int = 0,
) -> dict[str, int]:
    # MKT's body smoke and rocket smoke use the same five ring descriptors.
    source = mkt_effects.read(mkt, 4, 3)
    dictionary = mkt_effects.SHARED_DICTIONARY - 0x80000000
    art = mkt_effects.art(mkt, source, [mkt[dictionary:dictionary + 0x100]])
    table = body_build.FILE_TABLE_87
    start, limit = fighter_build.TAIL
    file_end = body_build.be32(rom, table + 4)
    if body_build.be32(rom, table) != start or not start < file_end < limit:
        raise ValueError("Ambient smoke requires the relocated fighter file")
    art_offset = (file_end - start + 3) & ~3
    placed = effects.layout(art, art_offset)
    if placed.end >= body_build.SAFE_END or start + placed.end > limit:
        raise ValueError("Ambient smoke exceeds the fighter-file budget")
    if any(byte != 0xFF for byte in rom[file_end:start + placed.end]):
        raise ValueError("Ambient smoke art overlaps occupied ROM")

    offset = (payload_end - fighter_build.SCRATCH_ROM + 15) & ~15
    at = fighter_build.SCRATCH_ROM + offset
    entry = fighter_build.LINK_VA + offset
    a = Assembler(entry, cached_calls=True)
    # The native jal reaches the cached alias of these four read-only words.
    # Run the actual hook and all its mutable data through KSEG1.
    a.la("t9", "ambient_tick")
    a.jr("t9")
    a.nop()
    emit(a, legacy_pause_gate=legacy_pause_gate, lower_px=lower_px)
    effects.emit_spawn(a, "ambient_spawn", "ambient_puff")
    effects.emit_process(a, "ambient_puff", render_position=True, drift=(0x7000, -0x20000))
    effects.emit_descriptor(a, "ambient_descriptor", placed, art, (source.ticks_per_frame + 1) // 2,
                            mkt_effects.TRAIL_RESERVE)
    blob = a.link()
    end = at + len(blob)
    if end > fighter_build.SCRATCH_ROM + fighter_build.PAYLOAD_LIMIT or rom[at:end] != clean[at:end]:
        raise ValueError("Ambient smoke hook exceeds or overlaps the proof payload")
    site = SCHEDULER_SITE - fighter_build.VA_TO_ROM
    if rom[site:site + 8] != bytes.fromhex("0c00a18400000000"):
        raise ValueError("Gameplay scheduler call does not match stock")
    rom[site:site + 4] = (0x0C000000 | ((entry >> 2) & 0x03FFFFFF)).to_bytes(4, "big")
    rom[at:end] = blob
    rom[start + art_offset:start + placed.end] = placed.data
    rom[table + 4:table + 8] = (start + placed.end).to_bytes(4, "big")
    return {"cap": LIVE_PUFF_LIMIT, "file_end": placed.end, "art_size": len(placed.data),
            "entry": entry, "code_end": end}
