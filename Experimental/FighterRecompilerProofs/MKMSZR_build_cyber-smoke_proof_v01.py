"""Build the disposable Cyber Smoke proof from clean MKMSZ USA Rev. 0 and MKT USA Rev. 2."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
sys.path.insert(0, str(HERE))

import cyber_smoke_ambient

from mkmszr.checksum import calculate_crc_6102
from mkmszr.fighter_import import air_throw, commands, description, fighter_build, lower_air_throw

SPEC = importlib.util.spec_from_file_location(
    "proof_harness", HERE / "MKMSZR_build_rayden-specials_proof_v31.py"
)
assert SPEC and SPEC.loader
proof_harness = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(proof_harness)


def install_run_invisibility(rom: bytearray, clean: bytes, built: fighter_build.Built) -> int:
    return commands.install_run_with_block(
        rom, clean, built.payload, fighter_build.SCRATCH_ROM,
        fighter_build.SCRATCH_ROM + fighter_build.PAYLOAD_LIMIT, built.link_va, built.selectors["invisibility"],
    )


def build(
    clean: bytes, mkt: bytes, version: int = 1
) -> tuple[bytes, fighter_build.Built]:
    if hashlib.sha256(clean).hexdigest() != proof_harness.v01.CLEAN_SHA256:
        raise ValueError("Expected the clean MKMSZ USA Rev. 0 ROM")
    fighter = description.load("cyber-smoke")
    # The move proofs v01-v14 predate the product pattern merge (2026-11-29): build as accepted.
    fighter = replace(fighter, body=replace(fighter.body, pattern_merge=0))
    if version not in (1, 6, 7, 8, 9, 10, 11, 12, 13, 14):
        raise ValueError("Unknown Cyber Smoke proof version")
    specials, smre, host_commands = dict(fighter.specials), dict(fighter.smre), dict(fighter.commands)
    removed = fighter.remove_commands
    if version == 1:
        del specials["spear"], smre["spear"], host_commands["spear"]
        removed = (*removed, "ice_blast")
    else:
        specials["spear"] = {**specials["spear"], "projectile": {
            "render_dy_px": 16 if version >= 9 else 13,
            "legacy_tether_contact": version < 8, "legacy_tether_reel_pose": version < 9,
            "legacy_tether_audio": version < 10,
        }}
    invisibility = dict(specials["invisibility"])
    if version < 7:
        invisibility.pop("effects")
        invisibility["skip"] = ["effect"]
    specials["invisibility"] = invisibility
    fighter = replace(fighter, specials=specials, smre=smre, commands=host_commands, remove_commands=removed)
    grab = air_throw.read(mkt, fighter.donor_fighter_id) if version >= 7 else None
    grab_slots: tuple[int, ...] = ()
    if version >= 13 and grab is not None:
        fighter, grab_slots = lower_air_throw.request_scripts(fighter, grab, follow_branches=version >= 14)
    built = fighter_build.build(
        clean, mkt, "cyber-smoke", description=fighter, allow_extended_effects=version >= 7,
    )
    if version >= 6 and built.report["smre"]["spear"]["unknown"]:
        raise ValueError(f"SMRE did not resolve the tether: {built.report['smre']['spear']['unknown']}")
    if grab is not None:
        built.report["air_throw_donor"] = grab
    rom = bytearray(built.rom)
    private_end = install_run_invisibility(rom, clean, built)
    proof_harness.v01.proof_base(rom)
    proof_harness.harness(rom)
    if version >= 10:
        built.report["ambient_smoke"] = cyber_smoke_ambient.install(
            rom, clean, mkt, private_end, legacy_pause_gate=version == 10,
            lower_px=52 if version >= 12 else 0,
        )
    if grab_slots and grab is not None:
        built.report["air_grab"] = lower_air_throw.install(
            rom, clean, built, grab, grab_slots, built.report["ambient_smoke"]["code_end"],
            floor_datum_px=112, legacy_release=version < 14,
        )
    crc1, crc2 = calculate_crc_6102(rom)
    proof_harness.v01.put32(rom, 0x10, crc1)
    proof_harness.v01.put32(rom, 0x14, crc2)
    return bytes(rom), built


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clean", type=Path)
    parser.add_argument("mkt", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--version", type=int, choices=(1, 6, 7, 8, 9, 10, 11, 12, 13, 14), default=1)
    args = parser.parse_args()
    if args.output.resolve() in {args.clean.resolve(), args.mkt.resolve()}:
        parser.error("Choose a separate output path")
    rom, built = build(args.clean.read_bytes(), args.mkt.read_bytes(), args.version)
    with args.output.open("xb") as file:
        file.write(rom)
    print("SHA-256", hashlib.sha256(rom).hexdigest())
    print("Generic payload", hex(len(built.payload)), "selectors", built.selectors)
    if args.version >= 6:
        print("Spear input: Back, Back + Low Punch. Ground only.")
    if args.version >= 13:
        print("Air grab input: press Block while both fighters are airborne and close.")
    print("Invisibility input: hold Block, Up, Up, press Run. Ground only.")
    for name, value in built.report.items():
        if name not in {"body", "commands", "payload_end"}:
            print(name, value)


if __name__ == "__main__":
    main()
