"""A donor fighter's MKT special commands on the MKMSZ player's button tables (reusable component).

Both games keep special commands as ``0x2C``-byte records in one table per button event (Wiki
``MKT-Adapter-Primitives`` "Special-move command translation"; ``Player-Actions-and-Special-
Moves``): two ``u16`` button masks, ``u32`` transfer selector, condition, action, ``u16``
window, six facing-right and seven facing-left direction tokens (newest first; 6 up, 7 down,
8 left, 9 right), zero ``u16`` sentinel after the last record. Masks: ``0x80`` LP, ``0x40`` LK,
``0x20`` HK, ``0x10`` HP. A record's mask lets any of its buttons through; MKT puts a
two-button command (Reptile's forceballs, ``0x90``) in each of its buttons' tables and checks
the second button in its condition.

Static-confirmed differences handled here:

* **Refusal.** MKT's parser ``0x8004BEB0`` tries the next record when a condition refuses; the
  MKMSZ parser ``0x8004A0E0`` ends the scan (``0x4000`` -> ``process_exit``). A command whose
  donor condition checks held buttons gets a stub condition: buttons held -> the host
  condition it calls; else it hands the rest of the table to the parser (the MKT order works).
* **Room.** The host tables are LP ``0x800B0F0C`` (2 records), LK ``0x800B0F68`` (1), HK
  ``0x800B0F98`` (1), HP ``0x800B1028`` (3), each loaded by one ``lui``/``addiu`` pair. A
  table that grows moves to caller-owned storage and its load pair is repointed.

Milestone 4 step 2: each donor command calls the action, condition and transfer selector of
the Sub-Zero power it replaces (the fighter description's ``commands``); host records whose
power no command uses stay, after the donor ones, unless the description removes them.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import host
from .mips import Assembler

RECORD = 0x2C
HELD_BUTTONS = 0x800BF2EE  # player's held buttons (``0x8003CD50``: & 0xFC, record-mask bits)
PARSER = 0x8004A0E0
BUTTONS = {"LP": 0x80, "LK": 0x40, "HK": 0x20, "HP": 0x10}
VA_TO_ROM = 0x7FFFF400


@dataclass(frozen=True)
class HostTable:
    button: str
    va: int
    capacity: int
    load: tuple[int, int]  # VAs of the lui / addiu (a0) that load the table


HOST_TABLES = (
    HostTable("HP", 0x800B1028, 3, (0x8003C88C, 0x8003C890)),
    HostTable("LP", 0x800B0F0C, 2, (0x8003C9D8, 0x8003C9DC)),
    HostTable("LK", 0x800B0F68, 1, (0x8003C95C, 0x8003C960)),
    HostTable("HK", 0x800B0F98, 1, (0x8003C850, 0x8003C854)),
)
# Stick commands (no button; Rayden's torpedo B,B,F): the host raises input events 6 Up, 7 Down,
# 8 Left, 9 Right (semantic bits 0x1000/0x4000/0x8000/0x2000, handler table 0x8009AB38..). Each
# event has a per-actor-type record of 30 callbacks (press table 0x800A09C4); the dispatcher
# 0x800157E0 calls the player's (type 4, +0x10) unless frozen, special-locked or dead. Events
# 7-9 have no callback for any type, so the player's Left/Right callbacks run a stick table
# through the parser, as the stock (unreferenced) F,F / B,B tables 0x800B0FC8 / 0x800B0FF8
# would. Records carry direction-bit masks: the mask check 0x8003CCF8 refuses a record while a
# button outside it is held, and a zero mask would end the table.
STICK_EVENT_RECORDS = (0x800A07E4, 0x800A085C)  # events 8 Left, 9 Right (press table)
# Events 6 Up and 7 Down (press table 0x800A09C4 - 0x78 per event before Left): the player's Up
# callback is an empty jr ra (0x8003C7F0), Down's is empty. A stick command that ends with Up or
# Down (Rayden's teleport, D,U) hooks that event too.
UPDOWN_EVENT_RECORDS = {6: 0x800A06F4, 7: 0x800A076C}
EMPTY_CALLBACK = 0x8003C7F0  # jr ra; nop
PLAYER_TYPE_SLOT = 4 * 4  # actor type 4 (player) in a 30-callback record
STICK_MASK = 0xA000  # Left | Right: no button bits
STICK_MASK_UPDOWN = 0x5000  # Up | Down (MKT token 6 / 7 newest)

# Sub-Zero's command records (Wiki Player-Actions-and-Special-Moves, stock reconciliation).
HOST_POWERS = {
    "spine_rip": 0x800B1028,
    "polar_blast": 0x800B1054,
    "freeze_on_contact": 0x800B1080,
    "ice_clone": 0x800B0F0C,
    "ice_blast": 0x800B0F38,  # also Air Ice Blast (airborne branch of its condition)
    "directional_ice_down": 0x800B0F68,
    "directional_ice_up": 0x800B0F98,
}
# Sub-Zero powers with no command record (Ice Shatter is contextual, after two Ice Blasts). A
# move may take one only with its own special (``lower(overrides=...)``): its record is new.
# Air Ice Blast is Ice Blast's airborne branch (its own tier gate, no record of its own): Rayden's
# reversed lightning takes its slot (Amendment 1) with a new record.
COMMANDLESS_POWERS = ("ice_shatter", "ice_blast_air")


class CommandError(ValueError):
    pass


def _u16(b: bytes, o: int) -> int:
    return int.from_bytes(b[o : o + 2], "big")


def _u32(b: bytes, o: int) -> int:
    return int.from_bytes(b[o : o + 4], "big")


def record_at(image: bytes, va: int, delta: int) -> bytes:
    return bytes(image[va - delta : va - delta + RECORD])


def _tokens(data: bytes, at: int, count: int) -> list[int]:
    values = [int.from_bytes(data[at + 2 * k : at + 2 * k + 2], "big") for k in range(count)]
    return values[: values.index(0)] if 0 in values else values


def donor_record(mkt: bytes, va: int, command: dict) -> bytes:
    """The donor command as a 0x2C-byte record. A declarative MKT record is read as it is; an
    inline matcher's compact table (Sektor's handlers, SMRE ``inline_command``: u16 window, six
    facing-right then six facing-left tokens) becomes a record with the program's buttons as its
    masks and no selector, condition or action (the host power's are used). Which one the
    address holds is told by the program's tokens and window."""

    rec = record_at(mkt, va, 0x80000000)
    tokens, window = [int(t) for t in command.get("tokens", [])], command.get("window")
    if _tokens(rec, 0x12, 6) == tokens and int.from_bytes(rec[0x10:0x12], "big") == window:
        return rec
    o = va - 0x80000000
    if _tokens(mkt, o + 2, 6) == tokens and int.from_bytes(mkt[o : o + 2], "big") == window:
        raw = command.get("buttons", "")
        mask = int(raw, 16) if raw and raw != "stick" else 0
        left = mkt[o + 14 : o + 26]
        return (mask.to_bytes(2, "big") * 2 + bytes(12) + mkt[o : o + 2] + mkt[o + 2 : o + 14]
                + left + bytes(2))  # fmt: skip
    raise CommandError(f"MKT 0x{va:08X} is neither a command record nor a compact table of tokens {tokens}")


@dataclass(frozen=True)
class Command:
    name: str
    donor_va: int
    record: bytes  # the donor record (MKT)
    calls: str | None  # host power whose action it calls; None: no action yet
    held: int  # buttons the donor condition requires held (0: none)
    buttons: int = 0  # the move program's buttons (the MKT event's); 0: the record's masks
    stick: bool = False  # a stick-only command (program buttons "stick")
    release: bool = False  # on the button's release (MKT release grid; Rayden's Shocker)


@dataclass(frozen=True)
class Lowered:
    tables: dict[str, list[bytes]]  # button -> records (host)
    moved: dict[str, int]  # button -> new table VA (outside the stock table)
    stubs: bytes  # code at the stub base
    report: list[str]
    stick_checker: int | None = None  # VA of the stick-table checker (event records 8 and 9)
    stick_events: tuple[int, ...] = ()  # Up / Down events a stick command ends with (6, 7)
    release_checker: int | None = None  # VA of the HP release checker (release event 0)
    press_wrapper: int | None = None  # VA of the HP press wrapper (press event 0: hold counter)


def stick_event(cmd: Command) -> int:
    """The direction event that completes a stick command: its newest token (facing right)."""

    return _u16(cmd.record, 0x12)


def _host_record(clean: bytes, cmd: Command, cond: int, override: tuple[int, int, int] | None) -> bytes:
    if override is None:
        stock = record_at(clean, HOST_POWERS[cmd.calls], VA_TO_ROM)  # type: ignore[index]
        selector, action = _u32(stock, 4), _u32(stock, 12)
    else:
        selector, action = override[0], override[2]
    rec = bytearray(cmd.record)
    if cmd.stick:  # the mask of the event that ends it (the newest token)
        mask = STICK_MASK_UPDOWN if stick_event(cmd) in UPDOWN_EVENT_RECORDS else STICK_MASK
        rec[0:4] = mask.to_bytes(2, "big") * 2
    elif cmd.buttons:  # the MKT event's button (Rayden's lightning record has masks 0xFC)
        rec[0:4] = cmd.buttons.to_bytes(2, "big") * 2
    rec[4:16] = selector.to_bytes(4, "big") + cond.to_bytes(4, "big") + action.to_bytes(4, "big")
    return bytes(rec)


def lower(clean: bytes, commands: list[Command], remove: set[str], storage: int,
          stub_base: int, overrides: dict[str, tuple[int, int, int]] | None = None,
          hold_word: int | None = None) -> Lowered:  # fmt: skip
    """Host tables for ``commands``. ``storage``: VA (KSEG1) where grown tables go, in order;
    ``stub_base``: VA (KSEG1) of the condition stubs, linked after the tables are placed.
    ``overrides``: command name -> (transfer selector, condition, action) of the move's own
    special (milestone 4 step 3) instead of the replaced power's."""

    overrides = overrides or {}
    unwired = [c.name for c in commands if c.calls is None]
    used = {c.calls for c in commands if c.calls}
    for name in used | remove:
        if name not in HOST_POWERS and name not in COMMANDLESS_POWERS:
            raise CommandError(f"unknown host power {name!r}")
    for cmd in commands:
        if cmd.calls in COMMANDLESS_POWERS and cmd.name not in overrides:
            raise CommandError(f"{cmd.name}: {cmd.calls} has no command record; the move needs its own special")
    kept = {p for p in HOST_POWERS if p not in used and p not in remove}
    tables: dict[str, list[tuple[str, Command | None, int]]] = {}
    for table in HOST_TABLES:
        mask = BUTTONS[table.button]
        rows: list[tuple[str, Command | None, int]] = []
        for cmd in sorted((c for c in commands if c.calls and not c.stick and not c.release),
                          key=lambda c: c.donor_va):  # fmt: skip
            if (cmd.buttons or _u16(cmd.record, 0) | _u16(cmd.record, 2)) & mask:
                rows.append(("donor", cmd, 0))
        for name, va in HOST_POWERS.items():
            if name in kept and table.va <= va < table.va + RECORD * table.capacity:
                rows.append(("host", None, va))
        tables[table.button] = rows
    # Place the tables, then emit the stubs (they need each record's successor).
    moved: dict[str, int] = {}
    cursor = storage
    place: dict[str, int] = {}
    for table in HOST_TABLES:
        n = len(tables[table.button])
        if n > table.capacity:
            moved[table.button] = cursor
            place[table.button] = cursor
            cursor += RECORD * n + 4
        else:
            place[table.button] = table.va
    stick = [c for c in sorted(commands, key=lambda c: c.donor_va) if c.stick and c.calls]
    if stick:
        moved["STICK"] = place["STICK"] = cursor
        cursor += RECORD * len(stick) + 4
    release = [c for c in sorted(commands, key=lambda c: c.donor_va) if c.release and c.calls]
    if release:
        if hold_word is None:
            raise CommandError("a release command needs the hold-count word")
        moved["RELEASE"] = place["RELEASE"] = cursor
        cursor += RECORD * len(release) + 4
    a = Assembler(stub_base, cached_calls=True)
    out: dict[str, list[bytes]] = {}
    report: list[str] = []
    for table in HOST_TABLES:
        recs = []
        for k, (kind, cmd, va) in enumerate(tables[table.button]):
            if kind == "host":
                recs.append(record_at(clean, va, VA_TO_ROM))
                report.append(f"{table.button}: keep {_name(va)}")
                continue
            assert cmd is not None and cmd.calls is not None
            override = overrides.get(cmd.name)
            if override is not None:
                stock_cond = override[1]
            else:
                stock_cond = _u32(record_at(clean, HOST_POWERS[cmd.calls], VA_TO_ROM), 8)
            cond = stock_cond
            if cmd.held:
                label = f"held_{table.button}_{k}"
                cond = a.pc()
                _emit_held(a, label, cmd.held, stock_cond, place[table.button] + RECORD * (k + 1))
            recs.append(_host_record(clean, cmd, cond, override))
            target = f"own special (slot of {cmd.calls})" if override else cmd.calls
            report.append(f"{table.button}: {cmd.name} -> {target}" + (" (held check)" if cmd.held else ""))
        out[table.button] = recs
    checker = None
    if stick:
        recs = []
        for cmd in stick:
            override = overrides.get(cmd.name)
            stock_cond = override[1] if override else _u32(record_at(clean, HOST_POWERS[cmd.calls], VA_TO_ROM), 8)  # type: ignore[index]
            recs.append(_host_record(clean, cmd, stock_cond, override))
            target = f"own special (slot of {cmd.calls})" if override else cmd.calls
            report.append(f"STICK: {cmd.name} -> {target}")
        out["STICK"] = recs
        checker = a.pc()  # the Left/Right event callback: the parser on the stick table
        a.addiu("sp", "sp", -0x18)
        a.sw("ra", 0x10, "sp")
        table = place["STICK"]
        a.lui("a0", ((table + 0x8000) >> 16) & 0xFFFF)
        a.addiu("a0", "a0", ((table & 0xFFFF) ^ 0x8000) - 0x8000)
        a.jal(PARSER)
        a.nop()
        a.lw("ra", 0x10, "sp")
        a.jr("ra")
        a.addiu("sp", "sp", 0x18)
    release_checker = press_wrapper = None
    if release:
        recs = []
        for cmd in release:
            override = overrides.get(cmd.name)
            if override is None:
                raise CommandError(f"{cmd.name}: a release command needs its own special")
            recs.append(_host_record(clean, cmd, override[1], override))
            report.append(f"HP release: {cmd.name} -> own special (slot of {cmd.calls})")
        out["RELEASE"] = recs
        release_checker = a.pc()  # the HP release event: the parser on the release table
        a.addiu("sp", "sp", -0x18)
        a.sw("ra", 0x10, "sp")
        rtable = place["RELEASE"]
        a.lui("a0", ((rtable + 0x8000) >> 16) & 0xFFFF)
        a.addiu("a0", "a0", ((rtable & 0xFFFF) ^ 0x8000) - 0x8000)
        a.jal(PARSER)
        a.nop()
        a.lw("ra", 0x10, "sp")
        a.jr("ra")
        a.addiu("sp", "sp", 0x18)
        press_wrapper = _emit_hold_counter(a, hold_word)
    if unwired:
        report.append("no action yet: " + ", ".join(unwired))
    events = tuple(sorted({stick_event(c) for c in stick} & set(UPDOWN_EVENT_RECORDS)))
    return Lowered(out, moved, a.link(), report, checker, events, release_checker, press_wrapper)


# High Punch hold timing (Rayden's Shocker, MKT ``ticks_since`` on the HP press stamp 0x80257738):
# the press callback is wrapped; it stamps the clock (``host.VI_CLOCK``, 60 Hz, as MKT's ticks) in
# the hold word, then runs the stock press. The command's condition compares the stamp's age at
# the release. Specials proofs v25-v29 counted the hold in a process guarded by a running flag;
# a stock process kill while HP was held left the flag set until the next stage load (the
# Shocker then never came out, owner 2026-11-27). A stamp needs no process.
HP_PRESS_RECORD, HP_RELEASE_RECORD = 0x800A049C, 0x800A0A6C  # events 0 (High Punch)
HP_PRESS_STOCK = 0x8003C870  # the stock HP press callback (the HP table through the parser)


def _emit_hold_counter(a: Assembler, stamp: int) -> int:
    """Emit the press wrapper (returned VA): the clock stamp, then the stock press (a0-a3 kept)."""

    wrapper = a.pc()
    host.emit_stamp_now(a, stamp)
    a.j(HP_PRESS_STOCK)
    a.nop()
    return wrapper


def _name(va: int) -> str:
    return next(n for n, v in HOST_POWERS.items() if v == va)


def _emit_held(a: Assembler, label: str, mask: int, stock_cond: int, next_record: int) -> None:
    """Condition stub: every button of ``mask`` held -> ``stock_cond`` (tail call, ``ra``
    unchanged); else the parser scans on from ``next_record`` (it never returns)."""

    a.lui("t0", ((HELD_BUTTONS + 0x8000) >> 16) & 0xFFFF)
    a.lhu("t0", ((HELD_BUTTONS & 0xFFFF) ^ 0x8000) - 0x8000, "t0")
    a.andi("t0", "t0", mask)
    a.addiu("t1", "zero", mask)
    a.bne("t0", "t1", label + "_next")
    if stock_cond:
        a.j(stock_cond)
    else:
        a.jr("ra")
        a.addiu("v0", "zero", 0)
    a.label(label + "_next")
    a.lui("a0", ((next_record + 0x8000) >> 16) & 0xFFFF)
    a.addiu("a0", "a0", ((next_record & 0xFFFF) ^ 0x8000) - 0x8000)
    a.j(PARSER)


def install(rom: bytearray, clean: bytes, low: Lowered, storage_rom: int, storage_va: int,
            indirect: dict[str, int] | None = None) -> None:  # fmt: skip
    """Write the tables: in place (guarded, sentinel after the last record) or at
    ``storage_rom`` (mirroring ``storage_va``) with the table's load pair repointed.

    ``indirect`` (button -> VA of a pointer word): the load pair reads the table's address from
    that word instead (``lui a0, hi; lw a0, lo(a0)``), for a table that moves at run time (a
    relocated payload; the word is refreshed by its loader)."""

    for table in HOST_TABLES:
        recs = low.tables[table.button]
        span = RECORD * table.capacity + 2
        stock_rom = table.va - VA_TO_ROM
        if bytes(rom[stock_rom : stock_rom + span]) != clean[stock_rom : stock_rom + span]:
            raise CommandError(f"{table.button} table is not stock")
        data = b"".join(recs) + b"\0\0\0\0"
        if table.button in low.moved:
            va = low.moved[table.button]
            off = storage_rom + (va - storage_va)
            rom[off : off + len(data)] = data
            lui, addiu = (x - VA_TO_ROM for x in table.load)
            old_lui, old_addiu = _u32(rom, lui), _u32(rom, addiu)
            if (old_lui & 0xFFFF) != ((table.va + 0x8000) >> 16) or (old_addiu & 0xFFFF) != (table.va & 0xFFFF):
                raise CommandError(f"{table.button} table load is not stock")
            if indirect and table.button in indirect:
                slot = indirect[table.button]
                if old_addiu >> 16 != 0x2484:  # addiu a0, a0, lo
                    raise CommandError(f"{table.button} table load is not addiu a0, a0")
                rom[lui : lui + 4] = ((old_lui & 0xFFFF0000) | ((slot + 0x8000) >> 16 & 0xFFFF)).to_bytes(4, "big")
                rom[addiu : addiu + 4] = (0x8C840000 | (slot & 0xFFFF)).to_bytes(4, "big")  # lw a0, lo(a0)
                continue
            rom[lui : lui + 4] = ((old_lui & 0xFFFF0000) | ((va + 0x8000) >> 16 & 0xFFFF)).to_bytes(4, "big")
            rom[addiu : addiu + 4] = ((old_addiu & 0xFFFF0000) | (va & 0xFFFF)).to_bytes(4, "big")
        else:
            rom[stock_rom : stock_rom + len(data) - 2] = data[:-2]
    if "STICK" in low.tables:
        data = b"".join(low.tables["STICK"]) + b"\0\0\0\0"
        off = storage_rom + (low.moved["STICK"] - storage_va)
        rom[off : off + len(data)] = data
        for record in STICK_EVENT_RECORDS:
            slot = record + PLAYER_TYPE_SLOT - VA_TO_ROM
            if _u32(rom, slot) != 0 or _u32(clean, slot) != 0:
                raise CommandError(f"event record 0x{record:08X}: the player's callback is not free")
            rom[slot : slot + 4] = (low.stick_checker or 0).to_bytes(4, "big")
        for event in low.stick_events:  # (see below for the HP release hooks)
            slot = UPDOWN_EVENT_RECORDS[event] + PLAYER_TYPE_SLOT - VA_TO_ROM
            if _u32(rom, slot) not in (0, EMPTY_CALLBACK) or _u32(clean, slot) not in (0, EMPTY_CALLBACK):
                raise CommandError(f"event {event}: the player's callback is not free")
            rom[slot : slot + 4] = (low.stick_checker or 0).to_bytes(4, "big")
    if "RELEASE" in low.tables:
        data = b"".join(low.tables["RELEASE"]) + b"\0\0\0\0"
        off = storage_rom + (low.moved["RELEASE"] - storage_va)
        rom[off : off + len(data)] = data
        for record, stock, hook in ((HP_RELEASE_RECORD, 0, low.release_checker),
                                    (HP_PRESS_RECORD, HP_PRESS_STOCK, low.press_wrapper)):  # fmt: skip
            slot = record + PLAYER_TYPE_SLOT - VA_TO_ROM
            if _u32(rom, slot) != stock or _u32(clean, slot) != stock:
                raise CommandError(f"event record 0x{record:08X}: the player's callback is not stock")
            rom[slot : slot + 4] = (hook or 0).to_bytes(4, "big")


RUN_PRESS_CALLBACK = 0x800A0434
STOCK_RUN_PRESS = 0x8003C7E8
RUN_BLOCK_MASK = 0x000C


def run_with_block_record(
    rom: bytearray, clean: bytes, payload: bytes, link_va: int, selector: int,
) -> bytes:
    """Take the staged HP command back out of the stock table (which gets Polar Blast's record
    again) and return it as a Block + Run record for a private Run press table."""
    hp_table = HOST_POWERS["spine_rip"] - VA_TO_ROM
    record = bytearray(rom[hp_table:hp_table + RECORD])
    polar_blast = record_at(clean, HOST_POWERS["polar_blast"], VA_TO_ROM)
    action = int.from_bytes(record[12:16], "big")
    action_offset = action - link_va
    if (
        record[:4] != bytes.fromhex("00100010")
        or record[4:8] != bytes(4)  # ground-only transfer mode
        or not 0 <= action_offset <= len(payload) - 16
        or int.from_bytes(payload[action_offset + 12:action_offset + 16], "big")
        != (0x24040000 | selector)
        or rom[hp_table + RECORD:hp_table + 2 * RECORD] != polar_blast
        or rom[hp_table + 2 * RECORD:hp_table + 2 * RECORD + 2] != bytes(2)
    ):
        raise CommandError("Unexpected Run command staging record")
    record[:4] = RUN_BLOCK_MASK.to_bytes(2, "big") * 2
    rom[hp_table:hp_table + RECORD] = polar_blast
    rom[hp_table + RECORD:hp_table + RECORD + 2] = bytes(2)
    return bytes(record)


def install_run_with_block(
    rom: bytearray, clean: bytes, payload: bytes, start: int, limit: int, link_va: int, selector: int,
) -> int:
    """Move the staged HP command to a private table reached from Run press only (the Cyber
    Smoke proofs; production shares the table with Cryo Overdrive, :mod:`cryo_overdrive`)."""
    slot = RUN_PRESS_CALLBACK - VA_TO_ROM
    if _u32(rom, slot) != STOCK_RUN_PRESS or _u32(clean, slot) != STOCK_RUN_PRESS:
        raise CommandError("Unexpected Run press callback")
    table = run_with_block_record(rom, clean, payload, link_va, selector) + bytes(4)

    offset = (len(payload) + 15) & ~15
    rom_offset = start + offset
    table_va = link_va + offset
    code = Assembler(table_va + len(table), cached_calls=True)
    code.li("t0", HELD_BUTTONS)
    code.lhu("t1", 0, "t0")
    code.andi("t1", "t1", RUN_BLOCK_MASK)
    code.addiu("t0", "zero", RUN_BLOCK_MASK)
    code.bne("t1", "t0", "done")
    code.li("a0", table_va)
    code.j(PARSER)
    code.label("done")
    code.jr("ra")
    code.nop()
    blob = table + code.link()
    end = rom_offset + len(blob)
    if end > limit:
        raise CommandError("Run command table would exceed the fighter payload capacity")
    if rom[rom_offset:end] != clean[rom_offset:end]:
        raise CommandError("Run command table overlaps the built payload")

    rom[slot:slot + 4] = (table_va + len(table)).to_bytes(4, "big")
    rom[rom_offset:end] = blob
    return end


def donor_commands(mkt: bytes, moves: list, spec: dict[str, str | None]) -> list[Command]:
    """Commands from the move programs (``command.src`` = the donor record) and the
    description's move -> host power map."""

    out = []
    for move in moves:
        if move.name not in spec:
            continue
        src = move.command.get("src", "")
        if not src.startswith("MKT 0x"):
            raise CommandError(f"{move.name}: command has no donor record")
        va = int(src[4:], 16)
        held = 0
        for cond in move.command.get("conditions", []):
            if cond.get("kind") == "buttons_held":
                held |= int(cond["mask"], 16)
        raw = move.command.get("buttons", "")
        stick = raw == "stick"
        buttons = int(raw, 16) if raw and not stick else 0
        release = bool(move.command.get("release"))
        if release and buttons != BUTTONS["HP"]:
            raise CommandError(f"{move.name}: only High Punch release commands are lowered")
        out.append(Command(move.name, va, donor_record(mkt, va, move.command), spec[move.name], held, buttons,
                           stick, release))  # fmt: skip
    missing = set(spec) - {c.name for c in out}
    if missing:
        raise CommandError(f"no move program for {', '.join(sorted(missing))}")
    return out
