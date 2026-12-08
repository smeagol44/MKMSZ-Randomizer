"""Randomizer off: a vanilla game with an imported fighter (owner request, 2026-11-27).

The ROM the fighter recompiler proofs test, without their debug harness: the fighter's build
(:func:`fighter_import.fighter_build.build`, a 16 MiB image) and its payload transport, plus the
description's Power Ups help text, icons and outfit. Nothing of the randomizer is composed (the
pipeline adds only the logo bypass, the audio fix and the title branding).

Payload transport: the specials proofs' (Sektor SMRE proofs v01-v15, Rayden specials proofs,
Runtime-confirmed bounded): the arena prefix is reserved past the payload, the stock arena setup
(``0x80066FE0``) jumps to a stub at ``0x8009A184`` (ROM ``0x9AD84``) that loads the payload (file
``0x1B``, ROM ``SCRATCH_ROM``) to ``0x801AF420``. Left out of the proof harness: the debug stage
select and boot skip and the max-EXP write. The eight main-stage XP caps take the common
ceiling (owner, 2026-11-29: no XP cap per stage), as the randomizer's XP progression sets them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import OutfitConfig
from ..data.addresses import XP_CAP_TABLE_ROM, XP_CAP_VALUE, XP_MAIN_STAGE_CAPS
from ..errors import PatchError
from ..fighter_import import outfit
from ..rom import RomImage
from .base import PatchContext

CLEAN_SIZE = 0x01000000
FILE_TABLE, FILE_1B = 0x000A5010, 0x1B
ARENA_PREFIX_ROM = 0x66F64  # addiu v0, v0, 0xF420: the arena's first free byte
ARENA_HOOK_ROM = 0x66FE0
STUB_ROM = 0x9AD84  # the proofs' loader stub: 0x19C zero bytes in the clean ROM (main segment)
STUB_VA = 0x8009A184
STUB_CAVE = 0x19C
GATES_ROM, GATES_VA = STUB_ROM + 0x60, STUB_VA + 0x60  # load gates after the stub
SCHEDULER_VA = 0x80028610
JAL, J = 0x0C000000, 0x08000000


def _hi_lo(va: int) -> tuple[int, int]:
    return ((va + 0x8000) >> 16) & 0xFFFF, va & 0xFFFF


def transport_edits(link_va: int, payload_limit: int, scratch_rom: int,
                    loaded_flag_va: int | None = None) -> dict[int, tuple[bytes, bytes]]:  # fmt: skip
    """ROM offset -> (clean bytes, new bytes) of the payload transport. ``loaded_flag_va``: a
    word the stub sets to 1 once the payload is loaded (for the load gates)."""

    arena = f"{(link_va + payload_limit) & 0xFFFF:04x}"
    jump = 0x08000000 | ((STUB_VA >> 2) & 0x03FFFFFF)
    flag = ""
    if loaded_flag_va is not None:  # lui at, hi; addiu t0, zero, 1; sw t0, lo(at)
        hi, lo = _hi_lo(loaded_flag_va)
        flag = f"3c01{hi:04x}" "24080001" f"ac28{lo:04x}"
    stub = (
        "27bdffe8" "3c02801b" "2442" + arena +  # sp -= 0x18; v0 = the arena past the payload
        "afbf0010" "3c04800f" "ac82ecd0"  # save ra; the stock arena pointer
        "0c0198e4" "00000000"  # the stock arena setup
        "2404001b" "3c05801b" "24a5f420"  # a0 = file 0x1B, a1 = 0x801AF420
        "0c019759" "00000000"  # load it
        + flag +
        "8fbf0010" "27bd0018" "03e00008" "00000000"
    )
    return {
        ARENA_PREFIX_ROM: (bytes.fromhex("2442f420"), bytes.fromhex("2442" + arena)),
        ARENA_HOOK_ROM: (bytes.fromhex("27bdffe83c02801b2442f420"),
                         f"{jump:08x}000000002442{arena}"),
        STUB_ROM: (bytes(max(0x50, len(stub) // 2)), bytes.fromhex(stub)),
        FILE_TABLE + FILE_1B * 12: (bytes(8), (scratch_rom.to_bytes(4, "big")
                                              + (scratch_rom + payload_limit).to_bytes(4, "big"))),
    }  # fmt: skip


def load_gates(image: bytearray, clean: bytes) -> int | None:
    """Gate the fighter's payload hooks that run outside gameplay (from boot on, before the first
    arena setup loads the payload): the ambient scheduler call (Cyber Smoke's puffs), the
    rope draw mask (his tether) and Cryo Overdrive's hit seam (every imported fighter). Each site's ``jal`` into the payload is redirected to a gate in
    the stub cave that enters the payload once the stub's loaded flag is set, else does what
    the stock code did. Production has the fixed loader's gates instead. Returns the flag's VA,
    or ``None`` when the fighter hooks neither site."""

    from ..fighter_import import cryo_overdrive, cyber_smoke_ambient
    from ..fighter_import import lower_projectile as lp

    stock_paths = {  # site -> the stock code the gate replays when the payload is absent
        cyber_smoke_ambient.SCHEDULER_SITE: (J | ((SCHEDULER_VA >> 2) & 0x03FFFFFF), 0),  # j scheduler
        lp.TETHER_DRAW_SITE: (0x03E00008, 0x30420000 | lp.TETHER_RENDER),  # jr ra; andi v0, v0, 0x40
        # Cryo Overdrive's hit seam: lhu v0, 8(t3) (in the beqz delay slot); jr ra; srl v0, v0, 8
        cryo_overdrive.HIT_SITE: (0x03E00008, cryo_overdrive.HIT_NEXT, cryo_overdrive.HIT_STOCK),
    }
    hooked = []
    for site in stock_paths:
        off = site - 0x7FFFF400
        word = int.from_bytes(image[off : off + 4], "big")
        if word != int.from_bytes(clean[off : off + 4], "big"):
            if word >> 26 != 3:
                raise PatchError(f"0x{site:08X}: expected a jal into the payload")
            hooked.append((site, ((word & 0x03FFFFFF) << 2) | 0x80000000))
    if not hooked:
        return None
    flag_va = GATES_VA + 32 * len(hooked)
    hi, lo = _hi_lo(flag_va)
    words: list[int] = []
    for k, (site, target) in enumerate(hooked):
        first, second, *delay = stock_paths[site]
        words += [0x3C190000 | hi, 0x8F390000 | lo,  # lui t9, hi; lw t9, lo(t9): loaded?
                  0x13200003, delay[0] if delay else 0,  # beqz t9, stock; (delay slot, both paths)
                  J | ((target >> 2) & 0x03FFFFFF), 0,  # j payload (ra: the site's)
                  first, second]  # fmt: skip
        gate = GATES_VA + 32 * k
        off = site - 0x7FFFF400
        image[off : off + 4] = (JAL | ((gate >> 2) & 0x03FFFFFF)).to_bytes(4, "big")
    blob = b"".join(w.to_bytes(4, "big") for w in words + [0])  # then the flag word (0)
    if GATES_ROM + len(blob) > STUB_ROM + STUB_CAVE or any(image[GATES_ROM : GATES_ROM + len(blob)]):
        raise PatchError("load gates do not fit the stub cave")
    image[GATES_ROM : GATES_ROM + len(blob)] = blob
    return flag_va


@dataclass(frozen=True)
class FighterOnlyPatch:
    """The imported ``fighter`` (from ``mkt``, MKT USA Rev. 2) on an otherwise vanilla ROM."""

    fighter: str
    mkt: bytes
    outfit: OutfitConfig = field(default_factory=OutfitConfig)
    name: str = "fighter-only"

    def apply(self, rom: RomImage, context: PatchContext) -> tuple[str, ...]:
        from ..fighter_import import (
            body_build,
            description,
            fighter_build,
            fighter_help,
            fighter_icons,
        )

        if len(rom.data) != CLEAN_SIZE:
            raise PatchError("the fighter-only build needs the 16 MiB ROM")
        clean = rom._original
        # As production links him (extensions included: Cyber Smoke's air throw, puffs and rope)
        made = fighter_build.full_build(clean, self.mkt, self.fighter)
        if made.report.get("extended_effects") or len(made.file87) != body_build.FILE87_SIZE:
            raise PatchError(f"fighter {self.fighter}: his file 0x87 does not fit its stock place "
                             "(randomizer off has no generated-output tail)")  # fmt: skip
        image = bytearray(made.rom[:CLEAN_SIZE])
        image[body_build.FILE87_ROM : body_build.FILE87_ROM + body_build.FILE87_SIZE] = made.file87
        loaded_flag = load_gates(image, clean)
        data = rom.data
        moved = 0
        for base in range(0, CLEAN_SIZE, 0x1000):
            if image[base : base + 0x1000] == clean[base : base + 0x1000]:
                continue
            for off in range(base, base + 0x1000, 4):
                if off in (0x10, 0x14) or image[off : off + 4] == clean[off : off + 4]:
                    continue
                rom.expect_bytes(off, clean[off : off + 4])
                data[off : off + 4] = image[off : off + 4]
                moved += 1
        for off, (old, new) in transport_edits(
            made.link_va & ~0x20000000, fighter_build.PAYLOAD_LIMIT, fighter_build.SCRATCH_ROM, loaded_flag
        ).items():
            rom.expect_bytes(off, old)
            rom.write_bytes(off, new if isinstance(new, bytes) else bytes.fromhex(new))

        # No XP cap per stage (owner, 2026-11-29): the eight main-stage caps take the common
        # ceiling, as the randomizer's XP progression does
        for stage_id, expected in XP_MAIN_STAGE_CAPS.items():
            rom.expect_u16(XP_CAP_TABLE_ROM + stage_id * 2, expected)
            rom.write_u16(XP_CAP_TABLE_ROM + stage_id * 2, XP_CAP_VALUE)

        d = description.load(self.fighter)
        for off, blob in fighter_help.edits(bytes(data), clean, d.help).items():
            if off != fighter_help.power_help.HELP_TABLE_ROM:
                rom.expect_bytes(off, clean[off : off + len(blob)])
            rom.write_bytes(off, blob)
        icon_span = fighter_icons.apply(data, self.mkt, d.donor_fighter_id, d.icons)
        mode = self.outfit.mode.lower()
        if mode != "vanilla":
            if not d.outfit:
                raise PatchError(f"fighter {self.fighter} has no outfit recolour; use the vanilla outfit")
            entry = FILE_TABLE + 0x87 * 12
            start, end = (int.from_bytes(data[entry + k : entry + k + 4], "big") for k in (0, 4))
            data[start:end] = outfit.recolor(
                data[start:end], mode, entries=d.outfit["entries"], own=d.outfit["own"],
                hue=self.outfit.hue_degrees, rgb=self.outfit.rgb, seed=context.seed,
            )  # fmt: skip
        return (
            f"fighter: {self.fighter} on a vanilla game (randomizer off)",
            f"{moved} fighter words; payload file 0x1B at ROM 0x{fighter_build.SCRATCH_ROM:X}",
            f"8 main-stage XP caps set to the common {XP_CAP_VALUE} ceiling",
            f"Power Ups icons: file 0x5D 0x{icon_span[0]:X}-0x{icon_span[1]:X}",
        )
