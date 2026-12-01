"""Fighter descriptions: one data file per imported fighter (Fighter recompiler plan).

A description is JSON in ``src/mkmszr/fighters/<id>.json``: data only, no code. Format 1
covers the body (milestone 1); later milestones add moves, presentation and progression
as new keys. Integers that are offsets or slot numbers may be written as hex strings
(``"0x4A"``). :func:`load` parses and validates; :func:`validate` raises
:class:`DescriptionError` listing every problem found.

Body fields:

* ``donor``: ``fighter_id`` (MKT table index, 0..31) and ``name`` (the MKT name-table entry,
  checked against the donor ROM by :func:`check_donor`).
* ``air_throw_floor_px`` (optional): host floor datum used to lower the donor Block-event
  air throw. Its two animation scripts and release are read by the air-throw backend.
* ``air_throw_power`` (optional): the power slot (``lower_special.GATES``) whose tier the air
  throw needs, as a special in that slot would (Cyber Smoke: ``ice_clone``, owner 2026-11-30);
  without it the air throw is innate.
* ``ambient_smoke_offset_px`` (optional): placement adjustment for the bounded smoke puff
  effect, which is independent of SMRE.
* ``effect_slot_pool`` (optional, false): the fighter's effects reuse a per-stage pool of
  texture slots (``effects.emit_slot_pool``). For effects that overlap without a gap (Sektor's
  missile trail), which otherwise walk the stock top-down texture storage down.
* ``body.slots``: host primary slots imported by the generic rule "host slot *i* takes MKT
  table 0 index *i*" (Wiki ``Fighter-Recompiler-Inventory``).
* ``body.slot_sources`` (optional, computed layout only): host slot -> ``"table0:0xNN"`` or
  ``"table1:0xNN"``, the donor script a body slot takes instead of table 0 index *i*. Used
  where the donor keeps a host slot's meaning elsewhere, e.g. Reptile's combo animation (host
  primary 0x10) is his MKT table-1 slot 0, the animation his combo records select.
* ``body.phase_slots`` (optional): host primary slot -> mode, for slots that keep the host
  script (tokens, phase ends, timing) and take the frames of MKT table 0 index *i*. ``phases``:
  phase by phase, scaled by position. ``shift:N`` (signed integer): the donor frames of every
  phase but the last (its retract) in order over all the host's frame positions, moved N
  places earlier (N < 0: later, the stance pose first); the retract fills what is left. Used
  for the throw (0x23) to line the donor's grab up with the host's (Sektor proof v55 is two
  places late; Reptile's, owner-tested, one place early). ``scale``: the donor frames of every
  phase but the last scaled over the host positions of every phase but the last, the retract
  over the last host phase (a donor throw much longer than the host's: Sektor's). ``phases:N``:
  only the first *N* donor phases, phase by phase; later host phases hold the last played frame
  and end on the stance (the phases MKT's throw routine plays: Cyber Smoke ``phases:2``). A donor
  helper object (MKT token 11: Sektor's arm) is flattened onto the owner's frames.
* ``body.secondary_slots`` (optional): host secondary slot -> ``"table0:0xNN"`` or
  ``"table1:0xNN"``: the host script is kept and takes that donor script's frames phase by
  phase, scaled by position. Used where the donor has the animation a host-only state plays,
  e.g. the MKT ninjas' slide (Reptile table-1 slot 2) for host secondary 2 (Slide, Super Slide),
  instead of the generic ``slide`` recipe.
* ``body.script_sounds`` (optional, computed layout only): host primary slot -> donor fighter
  sound index (MKT ``ft_sound``). The slot's script starts with host callback 2 on the spare
  descriptor ``voices.SCRIPT_SOUND_DESCRIPTOR``, which plays that donor sound: Rayden's getup
  and sweep getup start with his teleport-appear sound 7 (MKT ``0x80053AE8``). One donor sound
  per fighter (one spare descriptor).
* ``body.secondary_scripts`` (optional): empty host secondary slot -> ``"table1:0xNN:P"``
  (or ``table0``): a new script with the frames of the donor script's first P phases (tokens
  dropped), for animations a host-only special plays (Reptile's forceball and acid throws).
  A ``:loop`` suffix ends it in the donor script's own loop (host token 1 to the same frame)
  instead of a phase end: an animation a rate stepper plays on its own (Rayden's bounce flip,
  animated by the stock jump). A ``:reverse`` suffix makes it the same frames backwards, from
  the last but one (MKT ``ani_backward`` from the frame the forward script ended on: Sektor's
  chest closing after a missile); a move's ``animate`` step with ``reverse`` plays it.
  Keys 0x40-0x7F get no table-1 entry (the host has only four empty ones); the build reports
  their file offsets and the special sets the animation cursor by offset.
* ``body.run``: the MKT slot with the Run poses (``0x4A`` for every MKT fighter) and the host
  Run rate.
* ``body.colour``: colour depth and method. ``explicit`` gives the 32→16 index map and the
  32-entry palette (BGR555 words, hex); ``auto`` derives them from the donor palette (the
  reduction is milestone 1 work).
* ``body.compact_type5`` (optional): align frames to share more Type-5 patterns in the
  randomizer composition. A transparent border is paired with an equal anchor adjustment.
* ``body.pattern_merge`` (optional, 1..255): near-lossless Type-5 recompression. A pattern
  used by fewer frames is replaced by one that differs in one pixel, whose colours are at most
  this RGB distance apart; transparency never changes (``body_build.merge_patterns``; Cyber
  Smoke: 60, one ramp step, owner 2026-11-29).
* ``body.common_animations``: the generic recipes in ``common_moves`` to apply.
* ``body.layout`` (optional): explicit layout choices that replace the computed layout,
  used to keep an accepted fighter byte-identical (Sektor). ``slots`` gives, per body slot,
  ``mode`` (``inplace``: the host script's place, ``capacity`` words; ``relocated``: at
  ``place`` inside a ``dead_regions`` span; ``packed``: placed by the frame packer), the
  donor word count ``n`` or explicit ``words``, and ``hybrid`` (non-frame words stay stock).
  ``inherited_groups``/``run_groups`` split the body and Run frames into entropy groups;
  ``frame_edits`` sets host script words (file offset) to donor frames.
* ``commands`` (optional): move program name -> the Sub-Zero power whose command record the
  move's MKT command takes over (its action, condition and transfer selector; ``null``: no
  action yet). A power with no record (``commands.COMMANDLESS_POWERS``, e.g. Ice Shatter) may be
  taken only by a move with its own special. ``remove_commands``: Sub-Zero command records
  dropped although no move takes them (``fighter_import.commands``; milestone 4 step 2).
* ``icons`` (optional): the Power Ups icon recipe, one entry per power slot
  (``fighter_import.fighter_icons``; milestone 4 step 4), or ``"sektor"``: Sektor's accepted
  hand-composed set (``power_icons``, R4b), kept when his description replaced the legacy build.
* ``tiers`` (optional): a kept Sub-Zero power -> the power slot whose threshold it takes
  (``fighter_build.TIER_SITES``; Sektor: ``super_slide`` on ``freeze_on_contact``, owner
  2026-11-09). The edit is recomputed from the randomized ROM (after any power-order shuffle).
* ``help`` (optional): the Power Ups help text per power slot (``fighter_import.fighter_help``).
* ``specials`` (optional): move name -> lowering tuning for ``fighter_import.fighter_build``
  (owner calibrations such as offsets, facing, recovery, the per-move projectile limit,
  stealth drain, effects, `trigger: run_with_block` for a private Run press command (with
  `gate`: the power slot whose tier it needs instead of its command slot's; the command slot then
  only stages the record, e.g. Cyber Smoke's Invisibility in Air Ice Blast's slot, owner 2026-11-30), `face` (turn at the start), `skip` (step kinds left out), `air_control` (steer the closing drop),
  `air_start` (the move may start in the air: MKT's command has no ground check; a sink falls to the
  floor first: Sektor's teleport uppercut), recovery
  `sleep_ticks`, hit window `strike_ticks` in donor ticks, `turn_back` (its `face` steps turn
  back instead: the reversed lightning), the
  torpedo carry's grab point `carry`: `dx_px`, `dy_px`; `projectile`: `impact_toward_px`,
  the impact moved that many pixels toward the attacker; `render_dy_px` moves the flight
  sprite down without changing its collision placement; `strike_in_flight`, a homing
  projectile hits what it touches while it flies: Sektor's homing missile, owner 2026-11-27;
  MKT checks its strike only when it explodes), in the
  order the moves are built.
* ``smre`` (optional): move name -> the MKT command record its program is generated from by the
  Special Move Recompile Engine (``generate.Generator.program``: the command block from the
  record, the steps from its action). The build uses the generated program; the stored one in
  ``fighters/moves/<fighter>.json`` is then a reference the tests compare it with. Moves not
  listed use their stored program (Rayden's Shocker until a grab rule exists).
* ``costs`` (optional): move name -> Ice cost, where it differs from the replaced Sub-Zero
  power's (``lower_special.COSTS``); owner decisions, e.g. Reptile's halved forceballs.
* ``legacy``: frozen Sektor-era modules this fighter still uses (plan rule 4).
"""

from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

FORMAT = 1
COMMON_ANIMATIONS = ("slide", "death", "long_fall", "pickup", "grabbed")
LEGACY_MODULES = (
    "sektor-teleport",
    "sektor-rockets",
    "sektor-throw-arm",
    "sektor-combos",
    "sektor-tiers",
    "sektor-presentation",
)
HOST_PRIMARY_SLOTS = range(0x41)
MKT_SLOTS = range(0x5A)  # MKT table 0 (90 entries)
DONOR_GAMES = ("MKT-N64-USA-Rev2",)


class DescriptionError(ValueError):
    pass


@dataclass(frozen=True)
class Colour:
    depth: int
    method: str
    index_map: tuple[int, ...] | None
    palette: bytes | None


@dataclass(frozen=True)
class SlotLayout:
    mode: str
    n: int | None
    words: tuple[int, ...] | None
    place: int | None
    capacity: int | None
    hybrid: bool


@dataclass(frozen=True)
class Layout:
    slots: dict[int, SlotLayout]
    dead_regions: tuple[tuple[int, int], ...]
    inherited_groups: int
    run_groups: int
    run_frames: tuple[int, ...] | None
    frame_edits: dict[int, int]


@dataclass(frozen=True)
class Body:
    slots: tuple[int, ...]
    run_slot: int
    run_rate: int
    colour: Colour
    common_animations: tuple[str, ...]
    layout: Layout | None = None
    sources: dict[int, tuple[int, int]] = field(default_factory=dict)  # host slot -> (table, index)
    phase_slots: dict[int, str] = field(default_factory=dict)  # host slot -> "phases" | "phases:N" | "scale" | "shift:N"
    secondary_slots: dict[int, tuple[int, int]] = field(default_factory=dict)  # host S slot -> (table, index)
    secondary_scripts: dict[int, tuple[int, int, int]] = field(default_factory=dict)  # -> (table, index, phases)
    script_sounds: dict[int, int] = field(default_factory=dict)  # host primary slot -> donor ft_sound index
    loop_scripts: frozenset[int] = frozenset()  # secondary_scripts keys that end in the donor's loop
    reverse_scripts: frozenset[int] = frozenset()  # secondary_scripts keys played backwards
    branch_scripts: frozenset[int] = frozenset()  # resolve fighter-ID branches in these scripts
    compact_type5: bool = False
    pattern_merge: int = 0  # max RGB distance of a one-pixel pattern merge (0: off)


@dataclass(frozen=True)
class FighterDescription:
    id: str
    display_name: str
    title: str
    donor_fighter_id: int
    donor_name: str
    body: Body
    legacy: tuple[str, ...]
    commands: dict[str, str | None] = field(default_factory=dict)
    icons: dict | str = field(default_factory=dict)  # Power Ups icon recipe (fighter_icons) or "sektor"
    help: dict = field(default_factory=dict)  # Power Ups help text (fighter_help)
    costs: dict[str, int] = field(default_factory=dict)  # move -> Ice cost (else the replaced power's)
    specials: dict = field(default_factory=dict)  # move -> lowering tuning (fighter_build), in build order
    outfit: dict = field(default_factory=dict)  # outfit recolour: {entries (body palette), own colour}
    remove_commands: tuple[str, ...] = ()
    smre: dict = field(default_factory=dict)  # move -> MKT command record VA (programs from SMRE)
    tiers: dict = field(default_factory=dict)  # kept power -> the power slot whose threshold it takes
    air_throw_floor_px: int | None = None
    air_throw_power: str | None = None
    ambient_smoke_offset_px: int | None = None
    effect_slot_pool: bool = False


def _int(value: Any, where: str, errors: list[str]) -> int | None:
    if isinstance(value, bool):
        errors.append(f"{where}: expected an integer")
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value, 0)
        except ValueError:
            pass
    errors.append(f"{where}: expected an integer or hex string, got {value!r}")
    return None


def _get(d: dict, key: str, kind: type, where: str, errors: list[str]) -> Any:
    if not isinstance(d, dict) or key not in d:
        errors.append(f"{where}.{key}: missing")
        return None
    value = d[key]
    if not isinstance(value, kind):
        errors.append(f"{where}.{key}: expected {kind.__name__}")
        return None
    return value


def validate(data: Any) -> FighterDescription:
    """Check ``data`` (a parsed description) and return it typed; raise listing all errors."""

    errors: list[str] = []
    if not isinstance(data, dict):
        raise DescriptionError("description must be a JSON object")
    if data.get("format") != FORMAT:
        errors.append(f"format: expected {FORMAT}")
    fid = _get(data, "id", str, "", errors)
    if fid is not None and not (fid.isascii() and fid.replace("-", "").isalnum() and fid == fid.lower()):
        errors.append("id: lowercase letters, digits and '-' only")
    display = _get(data, "display_name", str, "", errors)
    title = _get(data, "title", str, "", errors)
    if title is not None and not (0 < len(title) <= 12 and title == title.upper()):
        errors.append("title: 1..12 uppercase characters")
    donor = _get(data, "donor", dict, "", errors) or {}
    if donor.get("game") not in DONOR_GAMES:
        errors.append(f"donor.game: one of {DONOR_GAMES}")
    donor_id = _int(donor.get("fighter_id"), "donor.fighter_id", errors)
    if donor_id is not None and not 0 <= donor_id < 32:
        errors.append("donor.fighter_id: 0..31")
    donor_name = _get(donor, "name", str, "donor", errors)

    body_d = _get(data, "body", dict, "", errors) or {}
    slots: list[int] = []
    for k, s in enumerate(_get(body_d, "slots", list, "body", errors) or []):
        v = _int(s, f"body.slots[{k}]", errors)
        if v is None:
            continue
        if v not in HOST_PRIMARY_SLOTS:
            errors.append(f"body.slots[{k}]: host primary slot 0x00..0x40")
        if v in slots:
            errors.append(f"body.slots[{k}]: duplicate 0x{v:02X}")
        slots.append(v)
    run_d = _get(body_d, "run", dict, "body", errors) or {}
    run_slot = _int(run_d.get("mkt_slot"), "body.run.mkt_slot", errors)
    if run_slot is not None and run_slot not in MKT_SLOTS:
        errors.append("body.run.mkt_slot: MKT table 0 slot 0x00..0x59")
    run_rate = _int(run_d.get("host_rate"), "body.run.host_rate", errors)
    if run_rate is not None and not 1 <= run_rate <= 8:
        errors.append("body.run.host_rate: 1..8")

    compact_type5 = body_d.get("compact_type5", False)
    if type(compact_type5) is not bool:
        errors.append("body.compact_type5: expected a boolean")
    pattern_merge = body_d.get("pattern_merge", 0)
    if type(pattern_merge) is not int or not 0 <= pattern_merge <= 255:
        errors.append("body.pattern_merge: expected an integer 0..255")
    colour_d = _get(body_d, "colour", dict, "body", errors) or {}
    depth = _int(colour_d.get("depth"), "body.colour.depth", errors)
    index_map = palette = None
    method = colour_d.get("method")
    if depth not in (16, 32, None):
        errors.append("body.colour.depth: 16 or 32")
    if method not in ("explicit", "auto"):
        errors.append("body.colour.method: explicit or auto")
    if method == "explicit" and depth == 16:
        raw_map = colour_d.get("index_map_32_to_16")
        if not (isinstance(raw_map, list) and len(raw_map) == 32 and all(isinstance(x, int) and 0 <= x < 16 for x in raw_map)):
            errors.append("body.colour.index_map_32_to_16: 32 integers 0..15")
        elif raw_map[0] != 0:
            errors.append("body.colour.index_map_32_to_16: index 0 (transparent) must map to 0")
        else:
            index_map = tuple(raw_map)
        raw_pal = colour_d.get("palette_bgr555")
        try:
            palette = bytes.fromhex(raw_pal) if isinstance(raw_pal, str) else None
        except ValueError:
            palette = None
        if palette is None or len(palette) != 64:
            errors.append("body.colour.palette_bgr555: 32 BGR555 words as 128 hex digits")
            palette = None

    layout = _layout(body_d.get("layout"), slots, errors) if "layout" in body_d else None
    sources: dict[int, tuple[int, int]] = {}
    raw_sources = body_d.get("slot_sources", {}) if isinstance(body_d, dict) else {}
    if not isinstance(raw_sources, dict):
        errors.append("body.slot_sources: expected an object")
        raw_sources = {}
    for key, value in raw_sources.items():
        slot = _int(key, f"body.slot_sources key {key!r}", errors)
        table, _, index = str(value).partition(":")
        idx = _int(index, f"body.slot_sources[{key}]", errors) if index else None
        if slot is not None and slot not in slots:
            errors.append(f"body.slot_sources[{key}]: not in body.slots")
        if table not in ("table0", "table1") or idx is None or not 0 <= idx < 0x80:
            errors.append(f"body.slot_sources[{key}]: expected 'table0:0xNN' or 'table1:0xNN'")
        elif slot is not None:
            sources[slot] = (int(table[-1]), idx)
    phase_slots: dict[int, str] = {}
    raw_phase = body_d.get("phase_slots", {}) if isinstance(body_d, dict) else {}
    if not isinstance(raw_phase, dict):
        errors.append("body.phase_slots: expected an object (slot -> 'phases', 'scale' or 'shift:N')")
        raw_phase = {}
    for key, mode in raw_phase.items():
        slot = _int(key, f"body.phase_slots key {key!r}", errors)
        if slot is not None and (slot in slots or not 0 <= slot <= 0x40):
            errors.append(f"body.phase_slots[{key}]: 0x{slot:02X} is a body slot or out of range")
        elif not (mode in ("phases", "scale") or (isinstance(mode, str) and re.fullmatch(r"shift:[+-]?\d{1,2}|phases:[1-9]", mode))):
            errors.append(f"body.phase_slots[{key}]: mode 'phases', 'phases:N', 'scale' or 'shift:N'")
        elif slot is not None:
            phase_slots[slot] = mode
    secondary: dict[int, tuple[int, int]] = {}
    raw_sec = body_d.get("secondary_slots", {}) if isinstance(body_d, dict) else {}
    if not isinstance(raw_sec, dict):
        errors.append("body.secondary_slots: expected an object")
        raw_sec = {}
    for key, value in raw_sec.items():
        slot = _int(key, f"body.secondary_slots key {key!r}", errors)
        table, _, index = str(value).partition(":")
        idx = _int(index, f"body.secondary_slots[{key}]", errors) if index else None
        if slot is not None and not 0 <= slot < 0x2B:
            errors.append(f"body.secondary_slots[{key}]: host secondary slot 0x00..0x2A")
        elif table not in ("table0", "table1") or idx is None or not 0 <= idx < 0x80:
            errors.append(f"body.secondary_slots[{key}]: expected 'table0:0xNN' or 'table1:0xNN'")
        elif slot is not None:
            secondary[slot] = (int(table[-1]), idx)
    new_scripts: dict[int, tuple[int, int, int]] = {}
    loop_scripts: set[int] = set()
    reverse_scripts: set[int] = set()
    raw_new = body_d.get("secondary_scripts", {}) if isinstance(body_d, dict) else {}
    for key, value in (raw_new if isinstance(raw_new, dict) else {}).items():
        slot = _int(key, f"body.secondary_scripts key {key!r}", errors)
        m = re.fullmatch(r"table([01]):(0x[0-9A-Fa-f]{1,2}):([1-9])(:loop|:reverse)?", str(value))
        if slot is None or not (0 <= slot < 0x2B or 0x40 <= slot < 0x80) or slot in secondary or not m:
            errors.append(f"body.secondary_scripts[{key}]: empty host secondary slot (or 0x40-0x7F, "
                          "no table entry) -> 'table1:0xNN:P'")  # fmt: skip
        else:
            new_scripts[slot] = (int(m.group(1)), int(m.group(2), 16), int(m.group(3)))
            if m.group(4) == ":loop":
                loop_scripts.add(slot)
            elif m.group(4) == ":reverse":
                reverse_scripts.add(slot)
    if not isinstance(raw_new, dict):
        errors.append("body.secondary_scripts: expected an object")
    script_sounds: dict[int, int] = {}
    raw_snd = body_d.get("script_sounds", {}) if isinstance(body_d, dict) else {}
    for key, value in (raw_snd if isinstance(raw_snd, dict) else {}).items():
        slot = _int(key, f"body.script_sounds key {key!r}", errors)
        index = _int(value, f"body.script_sounds[{key}]", errors)
        if slot is not None and slot not in slots:
            errors.append(f"body.script_sounds[{key}]: not one of body.slots")
        elif index is not None and not 0 <= index < 0x40:
            errors.append(f"body.script_sounds[{key}]: donor fighter sound index 0..0x3F")
        elif slot is not None and index is not None:
            script_sounds[slot] = index
    if not isinstance(raw_snd, dict):
        errors.append("body.script_sounds: expected an object")
    elif len(set(script_sounds.values())) > 1:
        errors.append("body.script_sounds: one donor sound for every slot (one spare descriptor)")
    if script_sounds and "layout" in body_d:
        errors.append("body.script_sounds: only with the computed layout")
    if sources and "layout" in body_d:
        errors.append("body.slot_sources: only with the computed layout")
    anims = _get(body_d, "common_animations", list, "body", errors) or []
    for a in anims:
        if a not in COMMON_ANIMATIONS:
            errors.append(f"body.common_animations: unknown {a!r} (known: {', '.join(COMMON_ANIMATIONS)})")
    if "slide" in anims and 0x02 in secondary:
        errors.append("body.secondary_slots: secondary 0x02 replaces the generic 'slide' recipe; drop one")
    legacy = data.get("legacy", [])
    if not isinstance(legacy, list) or any(x not in LEGACY_MODULES for x in legacy):
        errors.append(f"legacy: a list of {', '.join(LEGACY_MODULES)}")
        legacy = []
    from .commands import COMMANDLESS_POWERS, HOST_POWERS

    takeable = (*HOST_POWERS, *COMMANDLESS_POWERS)
    commands = data.get("commands", {})
    if not isinstance(commands, dict) or any(
        not isinstance(k, str) or (v is not None and v not in takeable) for k, v in commands.items()
    ):
        errors.append(f"commands: move name -> one of {', '.join(takeable)} or null")
        commands = {}
    remove = data.get("remove_commands", [])
    if not isinstance(remove, list) or any(r not in HOST_POWERS for r in remove):
        errors.append(f"remove_commands: a list of {', '.join(HOST_POWERS)}")
        remove = []
    called = [v for v in commands.values() if v]
    if len(called) != len(set(called)) or set(called) & set(remove):
        errors.append("commands: each host power is taken by one move and not removed")
    icons = data.get("icons", {})
    if icons == "sektor":
        pass  # Sektor's accepted hand-composed set (power_icons)
    elif icons:
        from ..patches.power_order import POWER_NAMES

        recipes = icons.get("slots") if isinstance(icons, dict) else None
        if not isinstance(recipes, dict) or set(recipes) != set(POWER_NAMES) or "palette" not in icons:
            errors.append(f"icons: {{palette, slots: one recipe per power ({', '.join(POWER_NAMES)})}}")
        else:
            for name, spec in recipes.items():
                if spec in ("stock", "empty"):
                    continue
                if not isinstance(spec, dict) or not isinstance(spec.get("layers"), list) or len(spec.get("crop", [])) != 3:
                    errors.append(f"icons.slots.{name}: 'stock', 'empty' or {{layers, crop: [x0, y0, size]}}")
    from .fighter_build import TIER_SITES
    from .lower_special import GATES

    tiers = data.get("tiers", {})
    if not isinstance(tiers, dict) or any(k not in TIER_SITES or v not in GATES for k, v in tiers.items()):
        errors.append(f"tiers: kept power ({', '.join(TIER_SITES)}) -> power slot ({', '.join(GATES)})")
        tiers = {}
    raw_costs = data.get("costs", {})
    costs: dict[str, int] = {}
    if not isinstance(raw_costs, dict):
        errors.append("costs: move name -> Ice cost")
    else:
        for move, value in raw_costs.items():
            cost = _int(value, f"costs.{move}", errors)
            if move not in commands:
                errors.append(f"costs.{move}: not a move with a command")
            elif cost is not None and not 0 <= cost <= 0xA6:
                errors.append(f"costs.{move}: 0..0xA6 (a full Ice meter)")
            elif cost is not None:
                costs[move] = cost
    smre: dict[str, int] = {}
    raw_smre = data.get("smre", {})
    if not isinstance(raw_smre, dict):
        errors.append("smre: move name -> MKT command record address")
    else:
        for move, value in raw_smre.items():
            va = _int(value, f"smre.{move}", errors)
            if move not in commands:
                errors.append(f"smre.{move}: not a move with a command")
            elif va is not None and not 0x80000000 <= va < 0x80400000:
                errors.append(f"smre.{move}: an MKT RAM address (0x80000000..0x803FFFFF)")
            elif va is not None:
                smre[move] = va
    specials = data.get("specials", {})
    if not isinstance(specials, dict) or any(m not in commands or not isinstance(v, dict) for m, v in specials.items()):
        errors.append("specials: move name (with a command) -> its lowering tuning")
        specials = {}
    for move, tuning in specials.items():
        if "trigger" in tuning and tuning["trigger"] != "run_with_block":
            errors.append(f"specials.{move}.trigger: expected run_with_block")
        if "gate" in tuning:
            from .lower_special import GATES

            if tuning["gate"] not in GATES or tuning.get("trigger") != "run_with_block":
                errors.append(f"specials.{move}.gate: one of {', '.join(GATES)}, with trigger run_with_block")
    help_text = data.get("help", {})
    if help_text:
        from ..patches.power_order import POWER_NAMES
        from .power_help import CHARSET, MAX_LINE

        if not isinstance(help_text, dict) or set(help_text) != set(POWER_NAMES):
            errors.append(f"help: one entry per power ({', '.join(POWER_NAMES)})")
        else:
            for name, spec in help_text.items():
                if spec in ("stock", "empty"):
                    continue
                lines = [line for group in spec for line in group] if isinstance(spec, list) else [None]
                if not lines or any(not isinstance(t, str) or len(t) > MAX_LINE or not set(t) <= CHARSET for t in lines):
                    errors.append(f"help.{name}: 'stock', 'empty' or groups of uppercase lines (<= {MAX_LINE})")
    raw_outfit = data.get("outfit", {})
    outfit: dict = {}
    if raw_outfit:
        entries = raw_outfit.get("entries") if isinstance(raw_outfit, dict) else None
        own = raw_outfit.get("own") if isinstance(raw_outfit, dict) else None
        values = [_int(e, "outfit.entries", errors) for e in entries] if isinstance(entries, list) else []
        if not values or any(v is None or not 1 <= v <= 15 for v in values) or own not in ("red", "green", "blue"):
            errors.append("outfit: {entries: body palette indices 1..15, own: 'red', 'green' or 'blue'}")
        else:
            outfit = {"entries": tuple(values), "own": own}  # type: ignore[misc]
    air_throw_floor_px = data.get("air_throw_floor_px")
    if air_throw_floor_px is not None and (type(air_throw_floor_px) is not int or not 0 <= air_throw_floor_px <= 255):
        errors.append("air_throw_floor_px: expected an integer in 0..255")
    air_throw_power = data.get("air_throw_power")
    if air_throw_power is not None:
        from .lower_special import GATES

        if air_throw_power not in GATES or air_throw_floor_px is None:
            errors.append(f"air_throw_power: one of {', '.join(GATES)}, with air_throw_floor_px")
    ambient_smoke_offset_px = data.get("ambient_smoke_offset_px")
    if ambient_smoke_offset_px is not None and (
        type(ambient_smoke_offset_px) is not int or not -255 <= ambient_smoke_offset_px <= 255
    ):
        errors.append("ambient_smoke_offset_px: expected an integer in -255..255")
    effect_slot_pool = data.get("effect_slot_pool", False)
    if type(effect_slot_pool) is not bool:
        errors.append("effect_slot_pool: expected true or false")
    unknown = set(data) - {"format", "id", "display_name", "title", "donor", "body", "legacy", "notes",
                           "commands", "remove_commands", "icons", "help", "costs", "specials", "smre", "tiers",
                           "outfit", "air_throw_floor_px", "air_throw_power", "ambient_smoke_offset_px", "effect_slot_pool"}  # fmt: skip
    if unknown:
        errors.append(f"unknown keys: {', '.join(sorted(unknown))}")
    if errors:
        raise DescriptionError("; ".join(errors))
    return FighterDescription(
        id=fid, display_name=display, title=title, donor_fighter_id=donor_id, donor_name=donor_name,
        body=Body(tuple(slots), run_slot, run_rate, Colour(depth, method, index_map, palette), tuple(anims), layout, sources, phase_slots, secondary, new_scripts, script_sounds,
                  frozenset(loop_scripts), frozenset(reverse_scripts), compact_type5=compact_type5,
                  pattern_merge=pattern_merge),
        legacy=tuple(legacy), commands=dict(commands), remove_commands=tuple(remove), smre=smre,
        icons=icons, help=help_text, costs=costs, specials=specials, outfit=outfit, tiers=dict(tiers),
        air_throw_floor_px=air_throw_floor_px, air_throw_power=air_throw_power,
        ambient_smoke_offset_px=ambient_smoke_offset_px, effect_slot_pool=effect_slot_pool,
    )  # fmt: skip


def _layout(raw: Any, slots: list[int], errors: list[str]) -> Layout | None:
    if not isinstance(raw, dict):
        errors.append("body.layout: expected an object")
        return None
    where = "body.layout"
    regions = []
    for k, pair in enumerate(raw.get("dead_regions", [])):
        lo = _int(pair[0] if isinstance(pair, list) and len(pair) == 2 else None, f"{where}.dead_regions[{k}]", errors)
        hi = _int(pair[1] if isinstance(pair, list) and len(pair) == 2 else None, f"{where}.dead_regions[{k}]", errors)
        if lo is not None and hi is not None:
            if not lo < hi:
                errors.append(f"{where}.dead_regions[{k}]: start must be below end")
            regions.append((lo, hi))
    slot_layouts: dict[int, SlotLayout] = {}
    raw_slots = raw.get("slots", {})
    if not isinstance(raw_slots, dict):
        errors.append(f"{where}.slots: expected an object")
        raw_slots = {}
    for key, entry in raw_slots.items():
        slot = _int(key, f"{where}.slots key {key!r}", errors)
        w = f"{where}.slots[{key}]"
        if slot is None or not isinstance(entry, dict):
            errors.append(f"{w}: expected an object keyed by a body slot")
            continue
        if slot not in slots:
            errors.append(f"{w}: not in body.slots")
        mode = entry.get("mode")
        if mode not in ("inplace", "relocated", "packed"):
            errors.append(f"{w}.mode: inplace, relocated or packed")
        words = entry.get("words")
        if words is not None:
            words = tuple(v for v in (_int(x, f"{w}.words", errors) for x in words) if v is not None)
        n = _int(entry["n"], f"{w}.n", errors) if "n" in entry else None
        if (n is None) == (words is None):
            errors.append(f"{w}: exactly one of n or words")
        place = _int(entry["place"], f"{w}.place", errors) if "place" in entry else None
        capacity = _int(entry["capacity"], f"{w}.capacity", errors) if "capacity" in entry else None
        length = len(words) if words is not None else (n or 0)
        if mode == "inplace" and (capacity is None or capacity < length):
            errors.append(f"{w}.capacity: required for inplace and at least the script length")
        if mode == "relocated":
            if place is None:
                errors.append(f"{w}.place: required for relocated")
            elif not any(lo <= place and place + 4 * length <= hi for lo, hi in regions):
                errors.append(f"{w}.place: the script must lie inside one dead region")
        slot_layouts[slot] = SlotLayout(mode, n, words, place, capacity, bool(entry.get("hybrid", False)))
    missing = [s for s in slots if s not in slot_layouts]
    if missing:
        errors.append(f"{where}.slots: missing {', '.join(f'0x{s:02X}' for s in missing)}")
    placed = sorted((sl.place, sl.place + 4 * (len(sl.words) if sl.words else sl.n or 0))
                    for sl in slot_layouts.values() if sl.mode == "relocated" and sl.place is not None)  # fmt: skip
    if any(a[1] > b[0] for a, b in itertools.pairwise(placed)):
        errors.append(f"{where}.slots: relocated scripts overlap")
    groups = {k: _int(raw.get(k), f"{where}.{k}", errors) for k in ("inherited_groups", "run_groups")}
    run_frames = raw.get("run_frames")
    if run_frames is not None:
        run_frames = tuple(v for v in (_int(x, f"{where}.run_frames", errors) for x in run_frames) if v is not None)
    edits = {}
    for pos, rel in (raw.get("frame_edits") or {}).items():
        a, b = _int(pos, f"{where}.frame_edits", errors), _int(rel, f"{where}.frame_edits", errors)
        if a is not None and b is not None:
            edits[a] = b
    return Layout(slot_layouts, tuple(regions), groups["inherited_groups"] or 0, groups["run_groups"] or 0,
                  run_frames, edits)  # fmt: skip


def load(fighter_id: str) -> FighterDescription:
    """The packaged description ``mkmszr/fighters/<fighter_id>.json``."""

    text = resources.files("mkmszr.fighters").joinpath(f"{fighter_id}.json").read_text(encoding="utf-8")
    description = validate(json.loads(text))
    if description.id != fighter_id:
        raise DescriptionError(f"{fighter_id}.json declares id {description.id!r}")
    return description


def available() -> list[str]:
    """Ids of every packaged description."""

    root = resources.files("mkmszr.fighters")
    return sorted(p.name[:-5] for p in root.iterdir() if p.name.endswith(".json"))


def check_donor(description: FighterDescription, mkt: bytes) -> None:
    """The donor name-table entry for the declared fighter id must be the declared name."""

    from .mkt_fighter import MktRom

    name = MktRom(mkt).name(description.donor_fighter_id)
    if name != description.donor_name:
        raise DescriptionError(
            f"donor fighter {description.donor_fighter_id} is {name!r}, not {description.donor_name!r}"
        )
