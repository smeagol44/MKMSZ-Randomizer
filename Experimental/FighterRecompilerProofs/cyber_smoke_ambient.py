"""Install the ambient smoke component into the original proof's fixed arena."""

from mkmszr.fighter_import import body_build, effects, fighter_build
from mkmszr.fighter_import.cyber_smoke_ambient import (
    LIVE_PUFF_LIMIT,
    SCHEDULER_SITE,
    art_from_donor,
    emit,
    emit_puffs,
)
from mkmszr.fighter_import.mips import Assembler


def install(
    rom: bytearray, clean: bytes, mkt: bytes, payload_end: int, *, legacy_pause_gate: bool = False,
    lower_px: int = 0,
) -> dict[str, int]:
    art, ticks = art_from_donor(mkt)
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
    emit_puffs(a, art, placed, ticks)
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
