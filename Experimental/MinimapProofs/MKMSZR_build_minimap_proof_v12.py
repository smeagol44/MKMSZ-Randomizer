"""Minimap proof v12 = production proof B (owner, 2026-11-30): the minimap with "Randomizer off".
Disposable.

The CLI's "Randomizer off" build (``--no-randomizer``, an imported fighter on a vanilla game; the
16 MiB image) plus the minimap exactly as proof A (v11) integrates it, and the position the owner
chose after proof A: the map moves 18 pixels down to y 28, just under the health bars (it covered
the right end of the opponent's bar).

Differences from proof A, all of the build rather than the minimap:

* the pickups are the stock ones, so the stock key and crystal records are green;
* the resident part goes over orphaned stock legal text at ``0x800AEE34`` (boot branding, which
  this build also composes, repoints all 13 legal strings to its own region); the guard expects
  the clean bytes instead of the randomizer's zeros;
* the code and records go in a free 64 KiB block of the 16 MiB image (``0xFE0000``; all ``FF``).

Usage::

    python3 MKMSZR_build_minimap_proof_v12.py CLEAN.z64 MKT.z64 -o OUT.z64 [--fighter F]
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mkmszr.checksum import calculate_crc_6102
from mkmszr.config import RandomizerConfig
from mkmszr.data import pickups as pickup_data

_spec = importlib.util.spec_from_file_location("minimap_v11", HERE / "MKMSZR_build_minimap_proof_v11.py")
assert _spec and _spec.loader
v11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v11)
v07 = v11.v07

SCREEN_Y = 28  # owner: just under the health bars
PACK_ROM = 0x00FE0000


def off_rom(clean: bytes, mkt: bytes, fighter: str) -> bytes:
    from mkmszr.patcher import patch_bytes

    config = RandomizerConfig(seed="MINIMAP-B1", fighter=fighter, randomizer=False)
    return patch_bytes(clean, config, fighter_donor=mkt).data


def stock_keys() -> dict[int, set[int]]:
    out: dict[int, set[int]] = {}
    for spec in (v for v in vars(pickup_data).values() if isinstance(v, pickup_data.StagePickupSpec)):
        out[spec.stage_id] = {i for i, r in enumerate(spec.records) if r.progression_token}
    return out


def build(clean: bytes, mkt: bytes, fighter: str = "cyber-smoke", *, effects_as_built: bool = True) -> tuple[bytes, dict]:
    """``effects_as_built``: the fighter's effects as v12 was built (before the puff gap and the
    slot pool, 2026-11-30), so the recorded hash reproduces; v13 passes False."""

    from mkmszr.fighter_import import cyber_smoke_ambient, effects

    v11.SCREEN_Y = SCREEN_Y
    v11.PACK_ROM = PACK_ROM
    saved = cyber_smoke_ambient.PUFF_GAP, effects.SLOT_POOL
    if effects_as_built:
        cyber_smoke_ambient.PUFF_GAP, effects.SLOT_POOL = False, False
    try:
        base = off_rom(clean, mkt, fighter)
    finally:
        cyber_smoke_ambient.PUFF_GAP, effects.SLOT_POOL = saved
    rom = bytearray(base)
    keys = stock_keys()
    records, images = {}, {}
    for name, stage, fid, style, _keys in v07.STAGES:
        items = v11.stage_items(clean, stage, fid, keys.get(stage, set()))
        records[stage], images[name] = v11.record(clean, name, stage, fid, style, items)
    largest = max(len(r) for r in records.values())
    code, _ = v11.emit(0xA03F0000, 0x803F8000, {s: (0, len(r)) for s, r in records.items()})
    rec_off = (len(code) + 0xF) & ~0xF
    res = (rec_off + largest + 0xFF) & ~0xFF
    base_k0 = v11.TOP - res
    rec_roms, pack_records = {}, bytearray()
    at = PACK_ROM + ((rec_off + 7) & ~7)
    for stage, r in records.items():
        rec_roms[stage] = (at + len(pack_records), len(r))
        pack_records += r
    code, labels = v11.emit(base_k0 | 0x20000000, base_k0 + rec_off, rec_roms)
    assert len(code) <= rec_off
    pack = code.ljust((rec_off + 7) & ~7, b"\0") + pack_records
    assert set(rom[PACK_ROM : PACK_ROM + len(pack)]) == {0xFF}, "pack ROM not free"
    rom[PACK_ROM : PACK_ROM + len(pack)] = pack

    def guarded(off: int, old: bytes, new: bytes) -> None:
        assert bytes(rom[off : off + len(old)]) == old, (hex(off), rom[off : off + len(old)].hex())
        rom[off : off + len(new)] = new

    guarded(v11.RELEASE_TOP_ROM, bytes.fromhex("25080000"), v11.addiu_word(8, -res).to_bytes(4, "big"))
    guarded(v11.RESET_TOP_ROM, bytes.fromhex("24420000"), v11.addiu_word(2, -res).to_bytes(4, "big"))
    guarded(v11.HOOK_ROM, bytes.fromhex("0c007ab9"), (0x0C000000 | (v11.RESIDENT_VA & 0x0FFFFFFF) >> 2).to_bytes(4, "big"))
    stub = v11.resident(res, len(code), labels["entry"])
    guarded(v11.RESIDENT_ROM, clean[v11.RESIDENT_ROM : v11.RESIDENT_ROM + len(stub)], stub)  # orphaned legal text
    crc1, crc2 = calculate_crc_6102(rom)
    rom[0x10:0x14] = crc1.to_bytes(4, "big")
    rom[0x14:0x18] = crc2.to_bytes(4, "big")
    info = {
        "base_sha256": hashlib.sha256(base).hexdigest(),
        "res": res,
        "code": len(code),
        "largest": largest,
        "records": records,
        "images": images,
        "labels": labels,
        "base_k0": base_k0,
        "stub": stub,
        "keys": keys,
        "crc": (crc1, crc2),
    }
    return bytes(rom), info


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clean", type=Path)
    parser.add_argument("mkt", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--fighter", default="cyber-smoke")
    args = parser.parse_args()
    rom, info = build(args.clean.read_bytes(), args.mkt.read_bytes(), args.fighter)
    args.output.write_bytes(rom)
    print("OUT", args.output)
    print("BASE SHA256", info["base_sha256"])
    print("SHA256", hashlib.sha256(rom).hexdigest())
    print("CRC1/CRC2 {:08X} / {:08X}".format(*info["crc"]))
    print(f"RESERVED 0x{info['res']:X} at 0x{info['base_k0']:08X}; code 0x{info['code']:X}; largest record 0x{info['largest']:X}")
    print("TEST", "Randomizer off: the minimap in every stage, just under the health bars; stock keys green; "
          "collected pickups vanish; the number under the map is the smallest free texture storage (KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
