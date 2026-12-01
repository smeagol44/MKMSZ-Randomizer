"""Minimap proof v13 (2026-11-30): proof B again, with the effects fix. Disposable.

Proof B's readout (v12, Cyber Smoke, "Randomizer off") fell to 1 KiB while the owner stood idle:
Cyber Smoke's ambient puffs, each a generic effect with its own texture slot, overlapped without
a gap, and the stock release only gives storage back when it frees the lowest slot, so storage
walked down until it ran out (Wiki ``Fighter-Recompiler-Status``). The fix, in the product code:

* Cyber Smoke: a new puff burst only once no puff of the last one is alive
  (``cyber_smoke_ambient.PUFF_GAP``; two words of his payload change; no room for a pool);
* Sektor: his effects (the missile trail) reuse a per-stage pool of texture slots
  (``effects.emit_slot_pool``, description ``effect_slot_pool``).

This proof is v12's build (the minimap with the readout, under the health bars) on that code, for
either fighter, so the owner can watch the readout stay level: Smoke standing idle, Sektor firing
missiles.

Usage::

    python3 MKMSZR_build_minimap_proof_v13.py CLEAN.z64 MKT.z64 -o OUT.z64 [--fighter cyber-smoke|sektor]
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("minimap_v12", HERE / "MKMSZR_build_minimap_proof_v12.py")
assert _spec and _spec.loader
v12 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v12)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("clean", type=Path)
    parser.add_argument("mkt", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--fighter", default="cyber-smoke")
    args = parser.parse_args()
    rom, info = v12.build(args.clean.read_bytes(), args.mkt.read_bytes(), args.fighter, effects_as_built=False)
    args.output.write_bytes(rom)
    print("OUT", args.output)
    print("BASE SHA256", info["base_sha256"])
    print("SHA256", hashlib.sha256(rom).hexdigest())
    print("CRC1/CRC2 {:08X} / {:08X}".format(*info["crc"]))
    print("TEST", "Randomizer off: the number under the map stays level (Smoke idle; Sektor firing missiles)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
