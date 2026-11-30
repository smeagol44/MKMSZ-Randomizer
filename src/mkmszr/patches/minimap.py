"""The minimap (owner, 2026-11-30): a 48x48 map of the stage around the player, top right, just
under the health bars. Optional (``RandomizerConfig.minimap``), in the randomizer and in the
"Randomizer off" build. Runtime-confirmed as production proofs A (randomizer, v11) and B
(randomizer off, v12/v13); Wiki ``Data-Structures-and-Encodings``, "Minimap".

Guarded edits (Wiki ``Address-and-Patch-Site-Registry``):

* texture-storage top ``0x80400000`` lowered by the reservation in its only two uses, the slot
  release ``0x8001C438/3C`` and the slot-table reset ``0x8001CA48/4C``; the block
  ``[0x80400000 - RES, 0x80400000)`` then belongs to the minimap (KSEG1 access only);
* the bar process's quad set-up call at ``0x8005CBC4`` (ROM ``0x5D7C4``) calls the resident part;
* the resident part, 22 words at ``0x800AEE34`` (ROM ``0xAFA34``): the BOX indicator region's
  spare zeros in a randomizer build, orphaned legal text in a "Randomizer off" build (boot
  branding repoints all 13 legal strings);
* the code and the eight stage records in ROM: ``0x01F00000`` (randomizer, generated 32 MiB
  output) or ``0x00FE0000`` (randomizer off, 16 MiB); both must be all ``0xFF``.

It composes last: nothing upstream may own any of these bytes.
"""

from __future__ import annotations

import hashlib
import struct

from ..data import pickups as pickup_data
from ..data.addresses import FILE_TABLE_ENTRY_SIZE, FILE_TABLE_ROM
from ..errors import PatchError
from ..minimap import code, render
from ..rom import RomImage
from .base import PatchContext

RELEASE_TOP_ROM = 0x1D038  # 0x8001C438 lui t0, 0x8040; addiu t0, t0, 0
RESET_TOP_ROM = 0x1D648  # 0x8001CA48 lui v0, 0x8040; addiu v0, v0, 0
HOOK_ROM = 0x5D7C4  # 0x8005CBC4 jal 0x8001EAE4
RESIDENT_ROM = 0xAFA34  # 0x800AEE34
RANDOMIZER_PACK_ROM = 0x01F00000
OFF_PACK_ROM = 0x00FE0000
PACK_LIMIT = 0x10000
OVERLAY_BASE = 0x802ECE30  # the stage overlays (raw files 0x9B..0xA2) load here
STAGE_OVERLAYS = range(0x9B, 0xA3)


def overlay_start(rom: bytes, rom_base: int) -> int:
    for fid in STAGE_OVERLAYS:
        s, e, flag = struct.unpack_from(">III", rom, FILE_TABLE_ROM + fid * FILE_TABLE_ENTRY_SIZE)
        if s <= rom_base < e and flag == 0:
            return s
    raise PatchError(f"no stage overlay holds pickup record 0x{rom_base:X}")


def stock_keys() -> dict[int, set[int]]:
    """Stage -> indices of its ordinary pickups that hold a key or crystal (stock placement)."""

    return {s.stage_id: {i for i, r in enumerate(s.records) if r.progression_token} for s in pickup_data.STAGE_PICKUPS}


def plan_keys(plan) -> dict[int, set[int]]:
    """Stage -> destination indices the global plan puts a key or crystal in."""

    tokens = {r.progression_token for s in pickup_data.STAGE_PICKUPS for r in s.records if r.progression_token}
    out: dict[int, set[int]] = {}
    for a in plan.assignments:
        if a.item_key in tokens:
            out.setdefault(a.stage_id, set()).add(a.destination_index)
    return out


def stage_items(clean: bytes, stage: render.StageMap, keys_at: set[int]) -> list[tuple[int, int, int, int]]:
    """(x, y, colour, live record VA) per ordinary pickup."""

    spec = render.stage_spec(stage.stage)
    out = []
    for i, ((x, y), rec) in enumerate(zip(render.stage_pickups(clean, stage), spec.records, strict=True)):
        live = OVERLAY_BASE + rec.rom_base - overlay_start(clean, rec.rom_base)
        out.append((x, y, render.KEY if i in keys_at else render.ITEM, live))
    return out


def build_pack(clean: bytes, keys: dict[int, set[int]], pack_rom: int) -> dict:
    """The ROM pack (code + records), the reservation size and the resident part."""

    records = {s.stage: render.record(render.render(clean, s), stage_items(clean, s, keys.get(s.stage, set()))) for s in render.STAGES}
    largest = max(len(r) for r in records.values())
    sized, _ = code.emit(0xA03F0000, 0x803F8000, {s: (0, len(r)) for s, r in records.items()}, 0)
    rec_off = (len(sized) + 0xF) & ~0xF
    res = (rec_off + largest + 0xFF) & ~0xFF
    base_k0 = code.TOP - res
    at = pack_rom + ((rec_off + 7) & ~7)
    rec_roms, pack_records = {}, bytearray()
    for stage, r in records.items():
        rec_roms[stage] = (at + len(pack_records), len(r))
        pack_records += r
    blob, labels = code.emit(base_k0 | 0x20000000, base_k0 + rec_off, rec_roms, 0)
    if len(blob) > rec_off:
        raise PatchError("minimap code grew between layout passes")
    # the magic word identifies this build's blob, so a reset into another build copies it again
    pack = blob.ljust((rec_off + 7) & ~7, b"\0") + pack_records
    magic = int.from_bytes(hashlib.sha256(pack).digest()[:4], "big") or 1
    if magic == 0xFFFFFFFF:
        magic = 0xFFFFFFFE
    blob, labels = code.emit(base_k0 | 0x20000000, base_k0 + rec_off, rec_roms, magic)
    pack = blob.ljust((rec_off + 7) & ~7, b"\0") + pack_records
    if len(pack) > PACK_LIMIT:
        raise PatchError(f"minimap pack 0x{len(pack):X} exceeds 0x{PACK_LIMIT:X}")
    return {
        "pack": pack,
        "res": res,
        "base_k0": base_k0,
        "blob_size": len(blob),
        "entry": labels["entry"],
        "magic": magic,
        "records": records,
        "resident": code.resident(res, len(blob), labels["entry"], pack_rom, magic),
    }


class MinimapPatch:
    name = "minimap"

    def __init__(self, keys: dict[int, set[int]], *, randomizer: bool) -> None:
        self.keys = keys
        self.randomizer = randomizer
        self.pack_rom = RANDOMIZER_PACK_ROM if randomizer else OFF_PACK_ROM

    def apply(self, rom: RomImage, context: PatchContext) -> tuple[str, ...]:
        clean = rom.original
        made = build_pack(clean, self.keys, self.pack_rom)
        pack, res = made["pack"], made["res"]
        if self.pack_rom + PACK_LIMIT > len(rom.data):
            raise PatchError(f"minimap ROM pack 0x{self.pack_rom:X} is outside the output image")
        if set(rom.data[self.pack_rom : self.pack_rom + PACK_LIMIT]) != {0xFF}:
            raise PatchError(f"minimap ROM pack [0x{self.pack_rom:X}, +0x{PACK_LIMIT:X}) is not free")
        rom.expect_bytes(RELEASE_TOP_ROM, bytes.fromhex("3c08804025080000"))
        rom.expect_bytes(RESET_TOP_ROM, bytes.fromhex("3c02804024420000"))
        rom.expect_u32(HOOK_ROM, code.jal_word(code.QUAD_SETUP))
        stub = made["resident"]
        expected = bytes(len(stub)) if self.randomizer else clean[RESIDENT_ROM : RESIDENT_ROM + len(stub)]
        rom.expect_bytes(RESIDENT_ROM, expected)
        rom.write_bytes(self.pack_rom, pack)
        rom.write_u32(RELEASE_TOP_ROM + 4, code.addiu_word(8, -res))
        rom.write_u32(RESET_TOP_ROM + 4, code.addiu_word(2, -res))
        rom.write_u32(HOOK_ROM, code.jal_word(code.RESIDENT_VA))
        rom.write_bytes(RESIDENT_ROM, stub)
        return (
            f"reserved [0x{made['base_k0']:08X}, 0x{code.TOP:08X}) (0x{res:X} bytes)",
            f"pack ROM [0x{self.pack_rom:08X}, 0x{self.pack_rom + len(pack):08X}); code 0x{made['blob_size']:X}; magic 0x{made['magic']:08X}",
        )
