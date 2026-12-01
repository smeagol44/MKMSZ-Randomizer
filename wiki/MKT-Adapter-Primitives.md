# MKT adapter primitives

> **Scope:** This page owns reusable **donor -> MKMSZ semantic translation** for MKT-derived fighter actions and combo behavior. It explains what donor operations mean and how those meanings map onto established MKMSZ host primitives.
>
> It does **not** own the MKMSZ host action ABI; that remains canonical in [Player actions and special moves](Player-Actions-and-Special-Moves). Fighter image/codec/palette/storage conversion remains canonical in [MKT fighter asset translation](MKT-Fighter-Asset-Translation). Version-by-version Sektor history is canonical in [Sektor takeover proof history](Sektor-Takeover-Proof-History).

## Current conclusion

The accepted MKT -> MKMSZ direction is a **source-level compatibility adapter**, not direct relocation of MKT retail instructions and not behavioral imitation.

The reusable unit is a donor semantic such as yield, movement, facing, animation selection/advance, strike/reaction, temporary no-repel, combo-graph traversal, control transfer, or cleanup. Preserve donor phase ordering, loop counts, movement intent, animation choice, hit/block/timeout branches, strike geometry/damage, and victim-reaction meaning where current evidence supports them. Translate engine-facing operations onto MKMSZ-native helpers and layouts.

Current evidence supports the architecture, but not every category has a complete generic adapter function. Generic no-repel handling, generic victim-reaction translation, donor animation-control-token translation, and a production-ready donor action runner remain incomplete.

**Shared lineage (Static-confirmed 2026-11-07).** The fighter animation-script grammar and the special-move command record are the same in both games: token numbers, terminators, return codes, coordinate scaling and the `0x2C`-byte command layout all match. The animation-control-token translator therefore reduces to the short rule list in [Animation script grammar translation](#animation-script-grammar-translation); [Special-move command translation](#special-move-command-translation) covers commands. Neither translator is implemented yet.

## Evidence boundary

Current donor findings are tied primarily to:

- **MKT USA Rev. 2 N64**, SHA-256 `30efdbe266dda8b8b12652a8d0a71b3b4bfec88bdf11ed12c219f5c4e1eaf7bb`;
- **MKMSZ USA Rev. 0 N64**, SHA-256 `9c18254abf6722b95aa782fcd310bd95f6bcf147da66beb77ce32ca90673ffc6`.

The public MKT source lineage is useful for symbolic intent; retail-binary findings establish the concrete donor routines/data below. PS1 MKT and preserved Midway source assets are supplemental donor evidence only. Their addresses and binary layouts do not transfer to MKMSZ N64 without explicit translation.

Runtime confirmation is bounded to the tested route. A working Sektor or Reverse Elbow proof does not establish a universal adapter for arbitrary MKT actions.

## Translation model

The compatibility layer separates three concerns:

1. **Donor intent** — the donor control-flow phase, movement/animation request, strike record, reaction meaning, or combo edge.
2. **Semantic adapter** — a narrow operation such as sleep, face opponent, set horizontal velocity, select/advance animation, strike, no-repel, or exit action.
3. **MKMSZ host ABI** — the actual target helper, controller/actor field, scheduler transfer, action lock, and cleanup contract.

Only layer 2 belongs here. Layer 3 is canonical in [Player actions and special moves](Player-Actions-and-Special-Moves) and [Function registry](Function-Registry).

Numeric equality is not semantic compatibility. A donor function address, process-field offset, strike index, reaction selector, animation callback token, or heap pointer must not be transplanted merely because the target has a similar-looking number or record.

## Reverse Elbow donor command and historical proof selection

Reverse Elbow was chosen as the first bounded foreign-move probe because it was genuinely absent from MKMSZ while avoiding the additional projectile/effect dependencies of Acid Spit, Force Ball, Invisibility, and similar specials. Slide was not a useful first donor proof because MKMSZ already has a native Slide. This is historical proof-selection rationale, not a current product requirement.

Source-lineage material identifies the Reptile Low Kick special descriptor as ground-only, with no extra-condition callback, an input-history window of `0x10`, and mirrored direction tokens. Its semantic command is therefore **Back -> Forward + Low Kick**. The symbolic recognition/dispatch chain is:

```text
Reptile Low Kick close handler
-> secret-move search
-> facing-aware history match
-> restricted transfer
-> do_reptile_dash
-> body-propell action PROP_REP_DASH
```

| Donor symbol | Value | Meaning |
|---|---:|---|
| `PROP_REP_DASH` | `0x17` | Body-propell action selector |
| `ACT_REPTILE_DASH` | `0x216` | Fighter action/state |
| `ANIM_REP_DASH` | `0x0B` in animation table 2 | Return animation |

The donor choreography is a bounded phase machine:

```text
set Reptile dash action
-> use ordinary run animation
-> accelerate toward opponent
-> first strike/contact 0x15
-> continue through the victim under temporary no-repel
-> stop / brief pause
-> face opponent
-> select ANIM_REP_DASH
-> accelerate back
-> return strike/contact 0x16
-> stop
-> recover / exit
```

Source lineage also shows the male-ninja family sharing generic movement/reaction machinery, strike tables, and animation heaps while retaining character-specific IDs and close/special handlers. That supported selective semantic adaptation rather than copying an entire donor binary. Exact retail closure, strike records, no-repel state, and frame provenance are documented below and in [MKT fighter asset translation](MKT-Fighter-Asset-Translation).

## Retail provenance / exact reference addresses

These coordinates are preserved as **retail MKT USA Rev. 2 donor provenance** for the semantic conclusions on this page. They are not MKMSZ addresses and must not be transplanted numerically into the target engine.

### Reverse Elbow closure

```text
do_reptile_dash          0x8004F2C0
-> do_body_propell       0x80045050, selector 0x17
-> prop_do_reptile_dash  0x800467D0
-> reptile_dash_hit      0x80046910
```

| Donor item | Retail address |
|---|---:|
| propell table | `0x800A80D0` |
| slot `0x17` | `0x800A812C -> 0x800467D0` |
| `init_special` | `0x80050420` |
| `get_char_ani` | `0x8000F910` |
| `do_next_a9_frame` | `0x8000D408` |
| `mframew` | `0x8000DB98` |
| `towards_x_vel` | `0x8006EC00` |
| `process_sleep` | `0x8005A88C` |
| `sans_repell_3` | `0x8006C7FC` |
| `strike_check_a0` | `0x8003E620` |
| `stop_me` | `0x8003DB54` |
| `face_opponent` | `0x8006D1CC` |
| `reaction_exit` | `0x8004C13C` |
| `context_jump` | `0x80080A84` |

### Pass-through / no-repel provenance

- signed halfword `f_norepell`: `0x802475E4`;
- central fighter-repel process: `0x80070A08`.

The semantic remains the three-tick repulsion-suppression countdown described below; these coordinates preserve where that conclusion came from.

### Strike / reaction provenance

- Reptile `nj_strikes` table: `0x800B0208`;
- strike `0x15` record: `0x800B041C`;
- strike `0x16` record: `0x800B042C`;
- reaction `0x74` handler `r_reptile_dash`: `0x800546A0`;
- reaction `0x24` handler `r_jax_dash`: `0x80055838`.

The exact record bytes and semantic translation rules remain in [Strike and reaction translation](#strike-and-reaction-translation).

### Cross-engine ABI field map

The field offsets below are the exact retail/target references that motivated the compatibility boundary. Numeric offsets are **engine-local**, not portable ABI.

| Engine / structure | Offset | Meaning |
|---|---:|---|
| MKT PROCESS | `+0x418` | `pa8` |
| MKT PROCESS | `+0x41C` | animation cursor |
| MKT PROCESS | `+0x3F6` | action |
| MKT OBJECT | `+0x0C` | X velocity |
| MKT OBJECT | `+0x14` | X position |
| MKT OBJECT | `+0x58` | heap |
| MKT OBJECT | `+0x5C` | dictionary |
| MKMSZ controller | `+0x6E0` | actor |
| MKMSZ controller | `+0x6E4` | animation cursor |
| MKMSZ actor | `+0x98` | resource base |
| MKMSZ actor | `+0x74` | shape |
| MKMSZ actor | `+0x7C` | render record |

## Scheduler, yield, and control transfer

### Donor semantics

The Reverse Elbow retail closure uses:

- `process_sleep` for bounded yields;
- `context_jump` / action transfer to leave the current donor process path;
- a body-propell action selector to enter the move-specific action root.

The move is a bounded phase machine: outward scan, contact continuation, pause, facing change, return animation/hit scan, recovery, exit.

### MKMSZ translation

MKMSZ has established host-side equivalents for process sleep, special-action callback installation, scheduler context transfer through the native selector bridge, native action lock, and native exit/control restoration. Exact helper addresses and host contracts remain owned by [Player actions and special moves](Player-Actions-and-Special-Moves).

A critical target lifecycle rule is already established: a top-level callback installed through the MKMSZ special-action path **must not simply return normally**. A normal return can re-enter the callback because of the installed return context. The successful Reverse Elbow lifecycle instead uses bounded execution plus scheduler/native cleanup.

**Coverage:** **Partial adapter.** Host primitives exist and the v6 Reverse Elbow lifecycle is Runtime-confirmed stable, but no generic production adapter yet accepts an arbitrary donor action graph and performs all entry/yield/exit composition.

## Movement

Reverse Elbow uses donor helpers equivalent to move toward the opponent, stop movement, and face the opponent. Its outward and return phases are repeated bounded movement loops, not a teleport or one fixed-position write.

MKMSZ has established native primitives for player horizontal velocity, stop/clear motion, finding the nearest opponent, and facing the opponent. Their exact ABI remains in [Player actions and special moves](Player-Actions-and-Special-Moves).

The old proof-only forced-X crossover is **not** donor behavior. That shortcut attempted to force the attacker across the victim instead of composing normal motion with temporary repulsion suppression.

**Coverage:** **Primitive coverage exists; generic calibration is incomplete.** A general donor velocity conversion layer still needs explicit per-engine unit/facing validation rather than assuming donor constants are directly writable target values.

## Animation selection and advance

The Reverse Elbow closure uses donor operations equivalent to selecting a character animation, advancing animation frames, and playing a bounded sequence. The return animation is:

```text
SCCOMBO10
SCCOMBO11
SCCOMBO12
0
SCCOMBO11
SCCOMBO10
0
```

The animation/frame **concept** transfers, but donor heap-relative pointers and encoded image streams do not.

MKMSZ has established native helpers for animation selection and advance. Imported visual resources must first be translated into MKMSZ-compatible assets; descriptor dimensions, pointer bases, codecs, palettes, row pitch, Type-5 generation, and storage belong to [MKT fighter asset translation](MKT-Fighter-Asset-Translation).

Animation-script control words are also engine semantics. The Sektor Sweep proof is a useful boundary: donor visual frames transferred, while the proof deliberately preserved MKMSZ-native Sweep control words rather than copying a donor callback token numerically.

**Coverage:** **Frame/animation primitives covered; generic script-token translator missing.** Plain visual frame sequences are well-supported. Donor callback/control tokens require explicit semantic mapping.

### Ordinary Run cadence translation

**Static-confirmed for retail MKT USA Rev. 2 Sektor and clean MKMSZ USA Rev. 0.** Animation frame identity and animation time are separate donor semantics.

Retail Sektor primary slot `0x4A` points to robot heap `+0x1444` and contains:

`RBRUN1, RBRUN3, RBRUN5, [control 6,8], RBRUN7, RBRUN9, RBRUN11, [jump 1,+0x1444], 0`

The six visual entries are heap offsets `+0x2708,+0x271C,+0x2730,+0x2744,+0x2758,+0x276C`. Control `6,8` is the animation callback/footstep event; the interpreter handles it as control flow rather than a timed visual pose. `1,+0x1444` loops to the Run root.

Ordinary donor Run setup at `0x8003F4E0` selects slot `0x4A`, reads fighter ID from actor `+0x38`, indexes the byte table at `0x800A7E08`, and passes that value to rate initializer `0x8000E13C`. Retail name-table order and the retained fighter-ID lineage identify Sektor as index `7`; table byte `[7]` is `6`. Donor `0x8000E13C` stores the period at process `+0x3F2` and primes countdown `+0x3F4` to 1. The ordinary Run loop sleeps one tick with `0x8005A88C(1)` and calls rate advance `0x8000E184` once per iteration; the latter decrements `+0x3F4`, reloads `+0x3F2` at zero, and advances the animation. At the donor's nominal 60-Hz cadence, steady-state Sektor Run dwell is therefore `6/60 = 100 ms` per genuine pose.

MKMSZ ordinary Run setup `0x8002EB38` selects primary slot `0x2B` and calls target rate initializer `0x80031724(2)`. Target `0x80031724` stores period at controller `+0x6A6` and primes countdown `+0x6A8` to 1. The active Run loop at `0x800296E0..0x80029778` sleeps one process tick through `0x80028794(1)` and calls `0x8003174C` once per loop; `0x8003174C` decrements `+0x6A8`, reloads `+0x6A6` at zero, and only then advances the script. The MKMSZ process scheduler `0x80028610` is reached once per gameplay main-loop iteration, and the same main loop waits for two increments of `0x802FCD44` before the next iteration, establishing the ordinary ~30-Hz gameplay cadence already used by the movement/projectile adapter.

Therefore the time-domain translation for this Run is:

`6 donor ticks / 60 Hz = 3 target ticks / 30 Hz = 100 ms per pose`

The generic adapter must translate animation **rate/cadence** as well as frame sequence. For this exact Sektor Run, the target-equivalent setting is native Run rate **3** with the six donor poses repeated in order. Duplicating each pose at stock target rate 2 produces ~133.3 ms/pose; using each once at stock rate 2 produces ~66.7 ms/pose. Both are expected mismatches and match the reported slow/fast observations.

## Animation script grammar translation

**Static-confirmed for retail MKT USA Rev. 2 and clean MKMSZ USA Rev. 0 (2026-11-07).** Donor interpreter `do_next_a9_frame` `0x8000D408` and target interpreter `0x800304C0` share one grammar lineage:

- the same token numbers `1..15` and the same `0` phase terminator;
- the same return codes: `0x4001` frame shown, `0x4002` phase end, `0x8001` token 5;
- base-relative jumps and frame offsets;
- the same 80/100 (X) and 85/100 (Y) scaling of script offsets;
- the same two-table slot layout. Donor `get_char_ani` `0x8000F910` uses table 0 at heap `+0x000` and table 1 at heap `+0x168`; the target places table 1 at `+0x104`.

MKT dispatches tokens `1..15` through `0x800F8C10`; MKMSZ dispatches `1..16` through `0x800AD450`. The exact target grammar is owned by [Data structures and encodings](Data-Structures-and-Encodings#fighter-animation-script-grammar).

Interpreter field correspondence. These offsets are engine-local, not a portable ABI:

| MKT | MKMSZ | Meaning |
|---|---|---|
| object `+0x58` | actor `+0x98` | script/frame base |
| object `+0x50` bits `0x10/0x20` | actor `+0x8C` bits `0x10/0x20` | horizontal / vertical flip |
| object `+0x34` | actor `+0x74` | current frame entry |
| object `+0x38` | actor `+0x78` | fighter ID / fighter type compared by token 8 |
| process `+0x41C` | controller `+0x6E4` | script cursor |
| process `+0x3C4` / `+0x440` | controller `+0x648` / `+0x714` | helper object used by tokens 11, 12 and 14 |
| `0x8000D2A4` / `0x8000DD3C` / `0x8000DD94` | `0x8001BDA0` / `0x80031208` / `0x80031394` | frame bind / facing-aware offset (2D donor, track-aware target) / align helper to owner |

| Token | MKT | MKMSZ | Translation rule |
|---:|---|---|---|
| `0,1,2,3,4,5,9,12,14`, frames | end, jump, H-flip, X offset, XY offset, frame without wait, V-flip, helper step, helper step as frame | same semantics | **Identity**; relocate jump operands and frame offsets |
| `6` | callback index into the 44-entry table `0x800A3530` (entries 30–32 null) | callback index into the 9-entry table `0x8009F95C`; target callbacks 1 and 2 consume an extra word | **Per-callback semantic map.** Never copy a donor index numerically |
| `7` | sound `0x800054A8(id)` | operand skipped | Length-compatible: a copy is silent. An audible translation is target callback 2 plus an SFX index, which changes length |
| `8` | jump if fighter ID == operand | jump if fighter type == operand | Different ID spaces; **fold at import time** for the known donor fighter |
| `10` | position relative to the process `+0x3BC` object (opponent) | position relative to the controller `+0x63C` actor, X mirrored, track-aware | Victim/throw-side only; translate together with the grab/throw adapter |
| `11` | create helper object from a frame (`0x8006DA14`) and register it as `+0x3C4` | create helper actor, but bind the **fixed Ice palette `0x800B1A24`** | **Translation required.** The helper must take the imported fighter's palette; the v81–v89 missile line worked around exactly this binding. In a body phase slot (Sektor's throw arm) the generic builder flattens the helper onto the owner's frames instead, in its own palette mapped to body colours (SMRE step 3, [status](Fighter-Recompiler-Status)) |
| `13` | bind the next frame record's palette (`0x8006D5DC`); no operand | no-op; no operand | Length-compatible drop under the 16-colour policy |
| `15` | sound pair `0x800057C0/0x80005760` | operand skipped | as token 7 |
| `16` | — | companion double frame | Host-only |

**Donor callbacks that matter for import:**

- `1` `0x800052CC`: random sound from a two-entry group plus `0x80004FE4`.
- `6` `0x8006C7FC` `sans_repell_3`: the no-repel semantic is also reachable from scripts.
- `8` `0x8000518C`: random one of four sounds from group table `0x800A1A3C`; the Run footstep.
- `14`: process `+0x3CC=1`.
- `16`: `0x8000F9B0` plus rate 9.
- `17`: loop counter that skips or rewinds three words.
- `18` / `19`: retarget the helper-step object to the opponent (`+0x3BC`) or own helper (`+0x3C4`).
- `23`: counter, then `get_char_ani` jump.

Callbacks 17 and 23 change the cursor, and callback 22 reads the following frame, so a static walker must model them.

**Corpus census (linear sweep).** The fighter-ID-indexed heap table `0x800A247C` (start/end pairs) and dictionary table `0x800A257C` (directly after it; corrected 2026-11-07 from an off-by-one `0x800A2578`, cross-checked against the male-ninja dictionary `0x6B8550` and the robot dictionary `0x906A90` used by the preserved builders) list 19 unique heaps for IDs 0–31. Token totals across them: `1:374, 2:96, 3:224, 4:305, 5:47, 6:159, 7:5, 8:22, 9:16, 10:2634, 11:59, 12:116, 13:9, 14:187, 15:8`. Every heap decodes completely except 43 words in the shared male-ninja heap `0x6298A0`; that block is probably embedded non-script data (Pending). Token 10 is concentrated in victim/reaction slots.

**Robot heap** (ROM `0x8881C0..0x8E79B0`; IDs 7 Sektor, 8 Cyrax, 14 Smoke):

- Run P4A uses callback 8 (footstep).
- Sweep P14 uses callback 1.
- Throw P23 uses callbacks 18/19, tokens 11/12/14, and token-8 branches on IDs 8 and 14 (Cyrax/Smoke-only, never taken for Sektor).
- Dizzy P25 uses callbacks 14/16/17; no current import requirement.
- Token 10 appears only in slots `0x26..0x48`.

No other callback is reachable from Sektor's attacker-side scripts.

**Importer rules derived from this:**

1. **Assembler, not in-place patching.** Callback and sound translation can change operand length, so emitted scripts need label-based jump relocation.
2. **Preserve the host phase layout.** MKMSZ action code advances scripts by phase count. A donor script can be translated directly only where its phase structure matches the target slot's host consumer; otherwise fit the donor frames and timing into the host's phases. The Runtime-confirmed Sektor compositions (v54–v62, Run v05, missile v89) keep the stock Sub-Zero control structure: identical non-loop token and callback counts, substituted frame references, five redirected slot roots, and looping scripts cut to donor length with a new loop jump. Run (v04/v05) is the directly translated case: the donor Run sequence with callback `6,8` dropped and the loop jump retained. See [Sektor takeover proof history](Sektor-Takeover-Proof-History#build-kit-reproduction-and-takeover-change-map-2026-11-07).
3. **Fold token 8** for the imported fighter ID.
4. **Map or drop donor sound and palette operations** explicitly.

**Coverage:** Static-confirmed rules. **Step 0 tooling is Implementation/CI-confirmed (2026-11-07):** `src/mkmszr/fighter_import` provides the shared grammar (both dialects), a phase-aware decoder, a label-relocating assembler and verifier, a byte-exact MKMSZ file-`0x87` model, the MKT donor reader (heaps, dictionaries, slot tables, frame records, command catalogue including robot inline handlers) and rule-based fragment translation. Its ROM-backed tests reproduce:

- stock file `0x87` byte for byte;
- Sektor's four special commands;
- the Runtime-confirmed v05 live Run script from the donor Run fragment.

The frame map for the Run test is taken from v05. No ROM is patched by this tooling, and asset generation and host phase fitting are not yet automated.

## Strike and reaction translation

MKT strike numbers are donor-table indices, **not MKMSZ strike IDs**.

For Reptile Reverse Elbow:

| Donor index | Exact donor record | Semantic role |
|---:|---|---|
| `0x15` | `002b 0009 0022 006e 7400 0000 0001 0000` | First contact: box `(43,9,34,110)`, reaction `0x74`, zero damage |
| `0x16` | `0044 000b 0027 003c 2400 0d03 0001 0000` | Return hit: box `(68,11,39,60)`, reaction `0x24`, damage 13 / block 3 |

The donor reaction meanings are semantic, not portable numbers:

- reaction `0x74` is a Reptile-specific grounded victim hold; airborne victims are rejected and grounded victims are held for roughly 20 ticks before normal exit;
- reaction `0x24` is a generic damaging launch/flight/landing reaction.

A real adapter therefore translates **geometry, damage/block behavior, flags, and victim-reaction meaning**. It must not reuse donor indices `0x15`, `0x16`, `0x74`, or `0x24` as if MKMSZ shared those numeric meanings.

MKMSZ has native strike dispatch and collision/damage/reaction machinery; its exact ABI remains in [Player actions and special moves](Player-Actions-and-Special-Moves).

**Coverage:** **Partial adapter.** Target strike dispatch exists and bounded Sektor combo work confirms that reaction translation can fix otherwise catastrophic behavior. A general donor-reaction -> MKMSZ-reaction map remains missing.

## No-repel semantic

MKT's `sans_repell_3` does **not** teleport the attacker.

Retail evidence shows that it sets signed halfword `f_norepell` to `3`. The central fighter-separation process decrements the value once per separation tick. While it remains nonzero, normal super-close forced velocities and per-player anti-overlap corrections are skipped.

Minimum donor semantic:

```text
no_repel_ticks = 3

each native separation tick:
    if no_repel_ticks != 0:
        no_repel_ticks--
        bypass fighter-repulsion corrections
```

Reverse Elbow refreshes this state during its outward/contact continuation so ordinary motion can carry the attacker through the opponent.

**Coverage:** **Donor semantic Static-confirmed; target generic shim Pending.** The narrowest MKMSZ fighter-separation hook for an equivalent three-tick gate has not yet been established.

## Combo-record translation

The Sektor v61/v62 proof establishes a reusable rule beyond Reverse Elbow strike translation.

At the tested scope, MKT and MKMSZ share a compatible **normal-combo record grammar** closely enough to transfer record structure/layout, option chaining, button IDs, direction requirements, timing, and attacker animation selectors whose semantics are already mapped.

The high byte of the combo strike/reaction field is still a **game-local semantic selector**.

### v61 failure lesson

v61 copied donor selector `0x02` directly for long-combo knockback finishers. The attacker graph and animations ran and the uppercut-style branch worked, but the long branch caused catastrophic world/background rendering corruption.

This is **Rejected / failed** evidence against raw selector-number transplantation.

### v62 correction

v62 changed only the three affected reaction-selector bytes from `0x02` to the MKMSZ-native/proven selector `0x04`, preserving the button graph, attacker animation selectors, pointers, and input requirements. The tested combo route then became Runtime-confirmed.

The already-working `0x0504` uppercut entry remained unchanged. That is a positive **bounded coincidence**, not evidence that all selector values are cross-game compatible.

### Rayden's graph (2026-11-13, Static-confirmed)

- **Shared tails.** A next pointer may name the middle of an option list (Rayden's `HK` strings share a tail). The host parser reads a list from any record to its last, so the tail stays inside its list.
- **Combo into a special.** A record's next field may be a routine instead of a list or a small recovery wait: Rayden's option `0x800AEFF8` ends in `0x8004F3C0` (his torpedo, `do_body_propell(0x1E)`). The host graph cannot call actions; `fighter_import.combos` leaves such options out and lists them (`Graph.dropped`).
- **Button index** is the input-event order of both games: 0 HP, 1 LP, 2 block, 3 HK, 4 LK (host handler blocks at `0x800A0478 + 0x78·i`; MKT grid events 0, 1, 3, 4). Rayden's kick strings use index 4.
- **Selector 9** is reaction `0x17`, damage 7 in both strike tables (identity, Pending at runtime).

### Overflow (SMRE step 3, 2026-11-27; Implementation/CI-confirmed, runtime Pending)

A graph larger than the host's six records keeps its option lists in order. A list that does not fit whole follows the command stubs in the fighter's payload (`combos.lower(overflow_va=...)`), and its host pointer is relocated as a stock reference. Sektor's seventh record is his last list (`0x800AF478`); v62 put his kick root `0x800AF508` there instead. Either way, one list goes in the payload.

### Compatibility rule

For every donor combo edge:

1. preserve the portable record/control structure where verified;
2. identify the donor reaction meaning;
3. choose an MKMSZ-native reaction with the intended gameplay meaning;
4. validate the translated selector in a bounded proof.

Numeric equality alone is insufficient.

### Record grammar and the generic component (2026-11-11)

**Static-confirmed** from the MKMSZ parser `0x8004D764`, driver `0x8004D4C8` and animation selector `0x8004D9A8`, and the MKT driver (strike lookup at `0x8005D17C`). The two games share one 16-byte record:

| Offset | Meaning |
|---|---|
| `+0` | flags: `0x80` marks the last option of an option list |
| `+1` | input window (ticks) |
| `+2` (u16) | hit animation: high byte = slot (`0x80 \| n` = secondary/table-1 slot `n`), low byte = phase |
| `+4` | animation rate (ticks per frame) |
| `+5` | button index (low nibble): 0 HP, 1 LP, 3 HK |
| `+6` (u16) | recovery animation, same encoding |
| `+8` | strike selector: index into the combo strike table (MKMSZ `0x800B0D48`, MKT `0x800B1C4C`) |
| `+9` | extra condition (index into `0x800A1170`): 1 away, 4 down |
| `+12` (u32) | next option list, or a small value (recovery wait, end of string) |

MKT keeps each fighter's two roots in `0x800A8EB0` (punch, entered from HP) and `0x800A8F28` (kick, entered from HK). MKMSZ's player graph is ROM `0xB1CB0` (six stock records), with roots at ROM `0xA1C70` and `0xA1CE8`. The two strike tables give the same reaction number for the same index; only the box and some damages differ. The unsafe host reaction is `0x12`, reached through indices 2 and 18.

`fighter_import.combos` implements the rule generically:

- records, option lists, windows, rates, buttons and conditions are copied, and pointers are relocated;
- table-0 animations keep their slot;
- a table-1 animation becomes host primary `0x10`, which the description fills from that donor slot (`body.slot_sources`);
- strike selectors `0x02` and `0x12` become `0x04`; `0x00`, `0x01` and `0x05` stay.

It reproduces Sektor's runtime-accepted v62 records byte for byte (`tests/test_combos.py`; Static/Implementation-confirmed). Reptile (Pending, inputs proof v01): `HP, HP, D+LP`, `HP, HP, HK, B+HK` and `HK, HK, B+HK`. His combo animation is MKT table-1 slot 0, and his roundhouse finisher (selector `0x12`, damage 10) becomes knockback `0x04`. Owner decision (2026-11-11): that knockback does 10 damage, MKT's value, instead of the stock 7. The record `0x800B0E30` (ROM `0xB1A30`, damage byte `+10`) is read only by the combo driver. This applies to Sektor too (build v62). Runtime-confirmed (bounded) by the owner on both fighters.

## Special-move command translation

**Static-confirmed (2026-11-07).** The MKT special-move command record has exactly the `0x2C`-byte layout of the MKMSZ descriptor in [Player actions and special moves](Player-Actions-and-Special-Moves#low-kick-descriptor-and-special-action-path). That layout is: two `u16` button masks, `u32` transfer selector, condition pointer, action pointer, `u16` input window, six facing-right and seven facing-left `u16` tokens, and a zero `u16` table sentinel.

Direction tokens are stored **newest first**: `9`/`8` are Right/Left (forward/back when facing right) and `7` is Down. Reptile record `0x800ACA5C` has mask `0x40`, right tokens `9,8`, and action `do_reptile_dash`; that decodes to the documented Back→Forward + Low Kick command. MKMSZ's Low Kick table `0x800B0F68` also uses mask `0x40`, and its High Kick table `0x800B0F98` uses `0x20`.

**Donor dispatch:**

- The fighter ID at object `+0x38` indexes two event grids: `0x800A8780` (10 events × 32 fighters, used when the caller's `a2==1`) and `0x800A8AB8` (6 events).
- Grid entries are small wrappers. Most call the declarative parser `0x8004BEB0(table)`, which covers 108 tables, 205 records and 84 distinct actions.
- Special-move IDs dispatch through `0x80076F70(id)` → the 56-entry table `0x800AB140` via `context_jump` `0x80080A84`.
- **Refusal differs (Static-confirmed, 2026-11-11).** MKT's parser `0x8004BEB0` accepts on a condition result of `0x8000` and otherwise tries the next record. MKMSZ's `0x8004A0E0` ends the scan on `0x4000` (`process_exit`) and otherwise accepts. MKT puts a two-button command in each of its buttons' tables and checks the held buttons in its condition (Reptile's forceballs, mask `0x90`, ahead of Acid Spit in the HP table). The mask check alone (`0x8003CCF8`: no pressed button outside the mask) lets either button through. `fighter_import.commands` therefore gives such a command a stub condition. With all buttons held (`0x800BF2EE & 0xFC`, record-mask bits) it tail-calls the host condition; otherwise it hands the rest of the table to the parser from the next record.
- **Generic lowering (milestone 4 step 2, Pending).** `fighter_import.commands` builds the host button tables:
  - the donor commands come first, in donor order, each calling the Sub-Zero power the description names (its action, condition and transfer selector);
  - host records whose power no command takes stay after them, unless removed;
  - a table that grows moves to owned storage, and its `lui`/`addiu` load pair is repointed. HP is loaded at `0x8003C88C`, LP at `0x8003C9D8`, LK at `0x8003C95C`, HK at `0x8003C850`.
- Selectors seen in MKT are `0,1,2,3,4,6,7`. Selectors `2,3,4,6,7` appear in records shared by almost every fighter (versus-mode finishers and similar). MKMSZ stock implements only `0` and `1`.

**Robot handlers are imperative.** The robots use per-fighter handlers built on the inline sequence checker `0x8004BFD4(mask, mask, table)`. It takes compact `0x1A`-byte tables (`u16` window, six right, six left) plus custom predicates. Sektor (ID 7):

| Grid event / mask | Sequence (oldest→newest, facing right) | Predicate | Action |
|---|---|---|---|
| 1 / `0x80` | F, F | no live process `0x705` (`0x805` for player 2), via `0x8005A614` | special 9 → `0x8007BF84` `do_robo_zap` → `rzap3 0x8007C068(rocket1_proc 0x8007C100, 0)` |
| 1 / `0x80` | B, B, F | same | special 51 → `0x8007BFC8` → `rzap3(0x8007C100, 1)` |
| 0 / `0x10` | F, D, B | fewer than three live `0x704` projectile processes | special 10 → `0x8007BF38` → `rzap3(0x8007C25C, 0)` (homing process) |
| 4 / `0x40` (LK) | F, F | opponent action `+0x3F6 != 0x616` and `+0x408 < 2` | `0x8004FDDC(1, 0x8004F0C0)` → `do_body_propell(8)` → propell table entry `0x80048368` |

Only mask `0x40` is cross-checked; the `0x80`/`0x10` button names (LP/HP by lineage) are **Hypothesis**. Sektor's other grid entries hold only the shared selector-`2/3/4/6/7` records. The teleport uses the same body-propell machinery as Reverse Elbow (selector `0x17` → `0x800467D0`), so the Reverse Elbow host lifecycle is the natural adapter for it.

**Translation rule:** lower both donor declarative records and imperative robot handlers into MKMSZ descriptor records. Express handler predicates as small native condition functions (descriptor `+0x08`) and point actions at adapter-owned entries. Exclude versus-only selectors unless a requirement adds them. **Coverage:** Static-confirmed format and Sektor inventory. The teleport (`F,F + LK`) is implemented and Runtime-confirmed bounded in teleport proof v08 as a hand-written descriptor: selector 1 plus a native condition function that rejects the move when no target is in range ([Sektor teleport uppercut translation](#sektor-teleport-uppercut-translation)). The rockets and the generic lowering remain Pending.

## Cleanup and action lifecycle

Donor actions assume donor process/object layouts and cleanup conventions. MKMSZ uses different controller/actor fields, scheduler state, action lock, and native control restoration.

Reusable target-side lessons from the Reverse Elbow proof line are:

- install the special action through the native target action path;
- set/preserve the native special-action lock as required;
- keep movement/contact loops bounded;
- do not let an installed top-level callback fall through to an ordinary return;
- leave through scheduler/native cleanup rather than ad-hoc state writes;
- treat interruption/contact paths as lifecycle branches, not merely animation changes.

The failed v3 self-reentry and incomplete v5 lifecycle remain in [Player actions and special moves](Player-Actions-and-Special-Moves). This page keeps only their reusable adapter lesson.

**Coverage:** **Known target lifecycle primitives; generic action runner Pending.**

## Sektor teleport uppercut translation

**Donor routine Static-confirmed (clean MKT Rev. 2); the translation is Runtime-confirmed bounded in teleport proof v08** ([proof history](Sektor-Takeover-Proof-History#teleport-uppercut-proof-line-v01v08-2026-11-07)). `F,F + LK` reaches `do_body_propell(8)` → propell entry `0x80048368`. The process is `*(0x8014C31C)` and the object is `+0x418`. Donor Y grows downward, and object `+0x08/+0x0C/+0x10/+0x14/+0x18` are gravity / x-velocity / y-velocity / x / y (16.16). This is confirmed by the object integrator at `0x8000152C`.

| Donor phase | Exact donor behaviour | MKMSZ translation (v08) |
|---|---|---|
| Start | Action `+0x3F6 = 0x208`; `get_char_ani(0, 0xD)` pose | Native special begin `0x80049F90` (busy input map), lock `0x800BF308`, action ID `0x603`; first SINK pose |
| Sink | Velocity `+0x5F333` and gravity `+0x9599`. It sleeps one tick per step until the object y reaches the line at `0x802576CE`, which is strong inference for the screen-bottom line. | Descriptor-only aliases of resident frames with `anchor_y − d`, sampled from the donor curve. The image leaves the screen without a floor clip. An airborne start first falls on the same donor curve and continues from that index. |
| Reposition | `0x8006D9E8` → `0x8000DD94(opponent, self)` copies x/y and sets the facing equal to the opponent's. `0x8000DD3C` then adds `dx = (opp xvel × 16 >> 16) − 12` px along that facing, which is behind the target with a 16-tick velocity lead. `0x8006D1CC` turns to face the opponent. | Copy the target's position (`+0xE0/+0x2C/+0x30/+0x34`), step forward `min(40, wall room − 4)` world units past it with `0x80031208`, then face it with `0x80031EF0`. A cornered target is nudged to 16 units. The velocity lead is omitted. |
| Rise to surface | Y snaps to the bottom line; velocity `−0x7A666` and gravity `−0x5199` (accelerating upward); `get_char_ani(1, 3)` at rate 5. Each tick within `0x29` px of the ground line calls the strike check `0x8004859C`. | EMERGE aliases ending on the first rise frame; DROP rate 3 (≈ donor 5 @ 60 Hz) |
| Flight | Gravity `0xF000`, or `0xB000` after a hit. The flight callback `+0x438 = 0x80048564` calls the strike check while y-velocity < 0. Flight runs through the stock jump routine `0x8006EC50` (animation `0xD`); exit is via `0x8004C13C`. | The adapter integrates the arc itself, starting from the donor velocity anchored at the surface and calibrated jump-to-jump (×0.9). It strikes while rising, holds the last uppercut frame while falling, and lands on its own ground reference. |
| Strike | `0x8004859C`: action `0x622`, fighter strike through `0x8003E620`; a hit sets `+0x3CC = 1` | Stack (KSEG0) record with the stock MKMSZ uppercut reaction `0x08`, aux and trailer, a custom box, and damage `0x18` / chip 3 (1.5× of the earlier `0x10/2`, user request) |

Calibration rule: velocities and accelerations are scaled by the ratio of the two engines' **standard jumps**: donor `0x8006EC50(−0x88000, 0x6CCC)`, host `0x800321D0(−0xB47AE, 0x7851)`. This replaced an assumed pixel-unit ratio, which v01 shows was wrong.

**Donor sounds (Static-confirmed; teleport sound Runtime-confirmed in v09).** The teleport scripts contain no sound tokens. The routine plays two sounds of its own:
- At the start, `ft_sound(7)` (`0x80005760`): the per-fighter table `0x800A1ED4[fighter]` gives Sektor's table `0x800A1D88`, and entry 7 is event `0x104`. That resolves to patch 141 → subpatch 176 → waveform 159, a 0.90 s sample at ROM `0xB423D4`, length `0xBE2`.
- At landing, inside `0x80076E48`: `triple_sound(0x18)` (`0x800054A8`, table `0x800A1AA8`) gives `0x8092`. That is event `0x92` with position-based pan, resolving to patch 63 → subpatch 109 → waveform 75.

Neither the strike check `0x8004859C` nor its callees play an attacker sound; hit and impact audio belongs to the victim reaction. The proof imports only the teleport sound, through an [isolated MKMSZ host chain](Sounds-and-Music#isolated-sound-host-chains-2026-11-07). The landing thud was dropped at the user's request because the stock landing sound already plays.

**Coverage:** this specific move is translated and runtime-accepted. It is a hand-written adapter, not output of a generic action runner (gap 1 below).


## Sektor straight-missile translation

The v63-v70 line establishes why Sektor's straight missile should be treated as the first **generic projectile-adapter validation case**, not as an Ice-Blast recreation. Full proof chronology and artifact identities remain in [Sektor takeover proof history](Sektor-Takeover-Proof-History); donor asset/codec/storage details remain in [MKT fighter asset translation](MKT-Fighter-Asset-Translation).

### Donor `do_robo_zap`

Source-lineage `do_robo_zap` performs this setup choreography:

```text
zap_init_special_act(act_robo_zap)
rocket1_proc -> child program
robo_open_chest_fast
setup_proj_obj
projectile z-order = behind owner
adjust_xy(7,45) relative to Sektor/facing
create_proj_proc(rocket1_proc)
i_am_a_sitting_duck
sleep 0x20
robo_close_chest
```

Semantic translation:

| Donor operation | Meaning | MKMSZ-side adapter status |
|---|---|---|
| `zap_init_special_act` | establish grounded special-action ownership, face opponent, disable ordinary control/blocking, mark special state | **Partial adapter:** target lifecycle/lock/cleanup primitives are established, but no generic donor special-entry wrapper exists |
| `robo_open_chest_fast` | play donor chest-open firing presentation; frame count depends on opponent reaction state | **Partial:** player animation cursor/control is established; generic timed donor animation playback and opponent-state query remain to be wrapped |
| `setup_proj_obj` | create a projectile/resource actor before the child process exists | **Target primitive identified; generic wrapper Pending** |
| set `ozval = 0` | projectile presentation layer behind owner | **Translation required**; donor z/layer semantics are engine-local |
| `adjust_xy(7,45)` | owner-relative, facing-aware chest placement | **Target primitive identified; coordinate calibration Pending** |
| `create_proj_proc(rocket1_proc)` | create child process and bind projectile actor plus owner/opponent context | **Target primitive identified; generic wrapper Pending** |
| `i_am_a_sitting_duck` | attacker enters projectile recovery/locked state | **Partial:** target action lock/recovery exists; semantic wrapper Pending |
| `sleep 0x20` | hold/recovery interval | **Covered primitive** |
| `robo_close_chest` | reverse/close presentation then leave the action | **Partial:** animation/cleanup primitives exist; generic reverse/recovery composition Pending |

The source-lineage donor values `(7,45)` are **donor-space data**. Retail MKT USA Rev. 2 N64 applies its platform scaling before the shipped straight-rocket path: the corresponding retail placement is `(+5,+38)`. The same source-vs-retail distinction applies to flight constants: source-lineage `0x40000/0x70000` initial speed and `0xE0000` cap become retail N64 `0x33333/0x59999` and `0xB3333`. Preserve the donor semantics and the provenance of each numeric space; do not substitute ad-hoc target pixel shifts. v70's hardcoded target-space spawn correction is therefore rejected as an adapter strategy even though it was useful as a diagnostic.

### Donor `rocket1_proc`

The straight-rocket child process is semantically:

```text
bind projectile PID/ownership
play robot projectile sound
select robot rocket animation family
find animation part 4   ; horizontal/flat rocket
initial speed = 0x70000 if opponent reacting else 0x40000
animation rate = 3
smoke counter = 0
strike semantic = donor 0x12
projectile_flight_call(rocket1_flight_call)
rocket_explode_fx
```

The per-tick `rocket1_flight_call`:
- emits smoke on the donor cadence;
- increases horizontal speed by **1/16 of current speed per tick**;
- caps magnitude at `0x0E0000`;
- reapplies projectile velocity through the donor facing-aware velocity helper;
- returns to the generic projectile-flight loop.

This means acceleration, cap, animation-part selection, smoke cadence, strike meaning, and explosion are donor program/data semantics. The adapter should preserve them and translate only the engine-facing operations.

### Target projectile actor/process primitives

**Static-confirmed.** The clean MKMSZ Ice/Zap path separates projectile actor creation from projectile process creation, which is structurally compatible with the donor split.

Target resource-actor creation:
- primary Zap animation slot `0x24` contains control token `0x0B`;
- token `0x0B` dispatches to `0x80030974`;
- that path calls `0x80034510`, which consumes the following resource entry and reaches the established resource-backed actor constructor `0x800281A0 -> 0x80028128`;
- the constructor temporarily installs the new actor in current controller/process `+0x6E0`;
- `0x80030974` captures that new actor at `+0x714`, restores the owner actor to `+0x6E0`, then copies `+0x714 -> +0x648`; at completion of the token handler, `+0x648 == +0x714 == secondary actor`;
- `0x80024650` inserts that secondary actor into the active actor list.

The two staging fields have different lifetimes despite aliasing the same actor at the projectile handoff. `+0x648` is the stable secondary-actor working/staging pointer used by the stock Zap setup path. `+0x714` is an active/transfer pointer that can be temporarily repurposed. The straight-Ice action saves `+0x714`, overwrites it while creating helper context, then restores it before projectile placement; `+0x648` remains the secondary actor throughout. The generic helper at `0x800302D4` independently reinforces this relationship by copying `+0x648 -> +0x714`.

Target relative placement:
- `0x80031208(actor, x_adjust, y_adjust)` applies facing-aware actor-relative displacement by negating the X adjustment when the actor is horizontally flipped;
- in the stock straight-Ice setup, call site `0x8004AFF8 -> 0x8004B000` passes parent `+0x648` as the actor;
- the same path subsequently uses parent `+0x714` as the temporary current actor for projectile animation, confirming that placement and animation target the same staged secondary actor.

#### Exact `0x80031208` coordinate contract

**Static-confirmed.** For a freshly created token-`0x0B` projectile, `0x800245A4` zero-initializes the complete `0x118`-byte actor and the creation path does not set actor `+0xDC` before placement, so the normal `+0xDC == 0` branch of `0x80031208` is the projectile path.

Its effective contract on that path is:

```text
input:
    actor
    signed local x offset
    signed local y offset

if actor horizontal-flip bit 0x10:
    local_x = -local_x

local = { local_x, local_y, 0 }
world_delta = actor-local rotation * local

actor +0x2C += world_delta.x << 8
actor +0x30 += world_delta.y << 8
actor +0x34 += world_delta.z << 8
```

The input offsets are effectively signed 16-bit whole-coordinate values. The helper rebuilds a pure rotation transform from actor orientation `+0xAC/+0xAE/+0xB0`; it explicitly zeroes the transform translation terms before converting the matrix to floats. The fixed rotation matrix uses `0x1000 == 1.0`, and the conversion path multiplies by `1/4096`, so there is **no hidden positional scale factor** in this helper. Numerous target routines read actor `+0x2C/+0x30` with arithmetic `>> 8` before pixel-scale distance tests; `0x80031208` performs the inverse `<< 8` when adding its transformed integer offsets. The target position fields are therefore 8-fractional-bit fixed-point, while the placement arguments are whole local position units.

The horizontal mirror is already part of the helper. A translator must pass the donor signed X semantic and must **not** pre-negate it for facing.

For Sektor's straight rocket, MKT source lineage defines:

```c
adjust_xy_a5(projectile, SCX(7), SCY(45));
```

with N64 donor factors `SCF_X=80` and `SCF_Y=85`. Integer conversion therefore produces the shipped donor-local values:

```text
SCX(7)  = 5
SCY(45) = 38
```

MKT `multi_adjust_xy` mirrors X internally and adds Y directly. A follow-up source+retail trace explicitly rejects an X/Y-swap hypothesis:

- `adjust_xy_a5(_obj,_x,_y)` is a macro for `multi_adjust_xy(_obj,_x,_y)`;
- `multi_adjust_xy(OBJECT *obj, short xadj, short yadj)` adds/subtracts **argument 2** to `obj->oxpos.u.intpos` according to `M_FLIPH`, and adds **argument 3** directly to `obj->oypos.u.intpos`;
- in MKT USA Rev. 2 retail, `make_rocket` loads `a1=5`, `a2=38` before calling retail `multi_adjust_xy` at `0x8000DD3C`;
- retail `0x8000DD3C` sign-extends `a1/a2`, applies `a1` to the object's X-position halfword and `a2` to its Y-position halfword.

Therefore the donor pair really is semantic **X=+5, Y=+38**; it is not `(+38,+5)`.

The corresponding MKMSZ **offset operation** is:

```text
0x80031208(projectile, +5, +38)
```

or, at the adapter level, `place_relative(projectile, 5, 38)`. Do **not** pass source-space `(7,45)`, do not swap the axes, and do not apply the MKT 80%/85% scale a second time. On a neutral target orientation the helper contributes exactly `(+5 << 8, +38 << 8, 0)`; on rotated MKMSZ stage geometry it rotates the same local displacement into world XYZ.

**Important base-origin qualification:** this proves the argument order and offset units, not that the complete donor and target projectile-creation paths establish the same pre-offset origin. MKT `setup_proj_obj -> get_proj_obj_m` calls `match_ani_points(owner, projectile)` **before** `adjust_xy_a5(+5,+38)`. Thus donor spawn semantics are:

```text
projectile = create_projectile()
match_projectile_animation_origin_to_owner()
adjust_projectile_origin(+5,+38)
```

The current MKMSZ proof piggybacks on the stock Ice secondary-actor creation/alignment before applying `0x80031208(+5,+38)`. Equivalence of that **pre-adjust base alignment** to MKT `match_ani_points` has not yet been proven. This is now the primary static explanation to investigate for the remaining visible chest-origin mismatch; changing the proven `(+5,+38)` argument order is not supported.

The imported `ROCKETD1` descriptor itself preserves donor geometry `39x9` and donor anchor `(+26,+3)` in the proof builder, so a simple lost/swapped rocket descriptor anchor is also not currently supported. v72 remains Runtime-confirmed for stable mirrored placement, but it does not by itself prove full donor-equivalent visible spawn alignment.

Target projectile-process creation:
- `0x8004CBC4(callback)` allocates a child controller/process through `0x8002830C` with class/tag `0x700`;
- it copies relevant parent/opponent context;
- it binds child actor `+0x6E0` to the parent's staged secondary actor at `+0x714`;
- it tags that actor with `0x700` and clears parent `+0x648`; it does not clear parent `+0x714`.

**Static-confirmed correction after v71:** the `+0x648` actor passed to `0x80031208` and the `+0x714` actor promoted by `0x8004CBC4` are the same projectile/secondary actor on the stock straight-Ice path. The earlier hypothesis that the v71 placement edit accidentally moved a different Ice helper actor is rejected.

The reusable target vocabulary is therefore:

```text
actor = create_resource_actor(resource_entry)
place_relative(actor, owner, donor_x, donor_y)
process = start_projectile_process(actor, translated_program)
```

This is the intended basis for Sektor missile, Acid Spit, spear/net-style projectiles, and similar donor moves. It is **not** a claim that all such moves are already compatible; strike semantics, effects, palette binding, interruption, cleanup, and donor callback behavior remain translation-specific.

### Projectile velocity integration and cadence

**Static-confirmed target integration; cadence externally corroborated.** The normal MKMSZ actor-motion path is not numerically equivalent to MKT's object velocity integration.

MKT uses a 16.16 `POS` type and the object-display/update loop performs:

```text
oxpos.pos += oxvel.pos
oypos.pos += oyvel.pos
```

once per nominal 60 Hz game/display loop. Thus donor `oxvel.pos = 0x10000` represents one donor local position unit per donor tick.

For a normal freshly-created MKMSZ projectile (`actor +0xDC == 0`), the actor update loop at `0x80017F80` does the following for local X velocity `actor +0x14`:

```text
local_x = actor->xvel >> 8
local_y = actor->yvel >> 8
world_v = rotate_by_actor_orientation(local_x, local_y, 0)

actor->world_x_fixed8 += 3 * world_v.x
actor->world_y_fixed8 += 3 * world_v.y
actor->world_z_fixed8 += 3 * world_v.z
```

The `x3` is literal in the clean ROM: each transformed component is shifted left by 8 and then combined as `(value >> 7) + (value >> 8)`, i.e. `2*component + component`. Position fields `+0x2C/+0x30/+0x34` are 8-fractional-bit world coordinates. The low eight bits of the velocity field are therefore discarded before integration.

The main loop calls `0x80017F80` once at `0x80014258` and later waits at `0x80014280` until counter `0x802FCD44 >= 2`; `0x80015950` increments that counter. This is consistent with the game's observed 30 Hz rendering/movement cadence. Independent frame-step/TAS observations likewise report MKMSZ rendering and ordinary movement at 30 fps while some button/input paths are 60 fps. MKT's N64 game loop is nominally 60 Hz.

If one additionally assumes **one donor local position unit equals one MKMSZ world unit**, the integrator/cadence math gives the conditional field conversion:

```text
target_velocity = donor_velocity * 2 / 3
```

because two donor 60 Hz motion integrations must equal one target 30 Hz integration whose numeric velocity contributes `3x` per target update. v72 proved that direct `(+5,+38)` placement is stable and plausibly located, but it did **not** prove universal 1:1 donor-local-to-target-world scale.

For the straight rocket's steady-state constants this gives:

| Donor retail value | Constant-speed target equivalent |
|---:|---:|
| normal start `0x33333` | `0x22222` |
| reacting start `0x59999` | approximately `0x3BBBB` |
| cap `0xB3333` | `0x77777` |

These direct `2/3` values are correct for **constant velocity**, but an accelerating donor program requires temporal resampling as well. Donor `rocket1_flight_call` applies `v += v >> 4` once per 60 Hz donor tick; the v73 target callback applies it only once per approximately 30 Hz target tick. That halves the exponential-update cadence. At the same time, v73 writes the unconverted donor numeric values into MKMSZ, making the instantaneous target field about 1.5x the constant-speed equivalent. This combination explains why v73 can visibly accelerate yet still feel unlike MKT.

A faithful 60 Hz donor-to-30 Hz target translator should preserve donor-space velocity state and fold **two donor motion intervals** into each target motion interval. For donor magnitudes `d0,d1,...`, where `step(d)=min(d+(d>>4), donor_cap)`, the first target interval should represent donor displacement `d0+d1` and therefore use approximately:

```text
host_v0 = (d0 + d1) / 3
retain donor state = d1
```

Each later target callback should advance two donor substeps:

```text
d2 = step(retained)
d3 = step(d2)
host_v = (d2 + d3) / 3
retain donor state = d3
```

At the donor cap this converges to host `0x77777`. For the normal straight-rocket launch, `d0=0x33333`, `d1=0x36666`, so the first pair-averaged host field is `0x23333`, not simply `0x22222`.

This pairwise resampler is a **Static-derived temporal adapter policy**. v74 Runtime-confirms that the folded cadence path is stable and comparative 60-fps video supports its timing: MKT advances every captured frame, v74 usually every two, while both reach late-speed plateau in roughly 0.3-0.35 s. However, v74 also demonstrates that the 1:1 spatial-unit assumption is incomplete: its late normalized visible speed is only about half the donor's on the tested route. The adapter therefore needs a separate donor-local -> target-world spatial scale in addition to the 60->30 Hz temporal resampler.

### v69-v75 runtime boundary

- **v69 Runtime-confirmed:** current controller/process `+0x6E4` can be temporarily redirected after the stock helper and advanced once through `0x800304C0` to display the genuine chest-open frame on the player without hanging.
- **v70 Partially Runtime-confirmed:** the genuine horizontal rocket frame reaches the live projectile and travels, but stock Ice helper clones/tint remain, spawn placement is wrong, and the observed flight does not reproduce donor acceleration.
- **v71 Rejected / failed:** a combined placement/movement revision hard-hangs 1-3 frames after input; later tracing isolates a semantic misuse of `0x8004CC14`.
- **v72 Runtime-confirmed placement proof:** direct local `(+5,+38)` placement spawns near Sektor and mirrors correctly in both facings while leaving the inherited constant-speed flight and Ice tint unchanged.
- **v73 Runtime-confirmed acceleration behavior / calibration Pending:** a child callback that mutates only projectile actor `+0x14` produces visible stable acceleration with no hang. The proof uses donor-retail `0x33333` start, `v += v >> 4`, and `0xB3333` cap, but exact cross-engine velocity-unit equivalence remains unproven.
- **v74 Runtime-confirmed cadence-resampler stability / spatial calibration Pending:** folded two-donor-substep timing remains stable. Comparative donor/target video measures MKT late flight at about 2.13 screen-widths/s versus about 1.08 for v74; the target magnitude is under-scaled by roughly 2x on this tested route even though ramp timing is similar.

- **v75 Runtime-confirmed bounded magnitude calibration:** host velocity start `0x46666` and cap `0xEEEEE` preserve the folded cadence and double only magnitude relative to v74. User reported that it feels good and did not hang. This does not establish a universal scale.

The durable lesson is not “tune the Ice projectile until it looks like Sektor.” The accepted direction is to compose the target primitives above under donor `do_robo_zap/rocket1_proc` semantics.


## Primitive coverage table

### Straight missile: end-to-end static reconciliation (2026-09-24)

**Evidence:** clean MKT Rev. 2 and MKMSZ Rev. 0, exact Runtime-confirmed v75 (`e77b334f…`), and v80–v85 builders, with v80–v84 observations supplied by the user. The exact normal-flight host lifecycle is owned by [Player actions and special moves](Player-Actions-and-Special-Moves); versioned results by [Sektor takeover proof history](Sektor-Takeover-Proof-History). Donor addresses in the table are retail VAs.

| Donor operation / ownership | Exact donor evidence | MKMSZ/v75 primitive and boundary |
|---|---|---|
| `do_proj_robo_zap -> rzap3` entry | `0x8007BF84` enters `0x8007C068` with child `0x8007C100` and mode 0. `0x8007C068` calls `0x8007CE70` (special/open), `0x8007C00C` (create/place), `0x8007F860` (recovery), sleeps `0x20`, then `0x8007CECC` and `0x8004C13C` (close/exit). It can create/place a second projectile on its reaction branch after a ten-tick sleep. | Ice action `0x8004AB84` acquires special lock `0x800BF308=1`, selects native animation with `0x80030E98`, sleeps, then advances the owner at `0x8004AEDC` and `0x8004B0F4..0x8004B194`; `0x8004B524` clears lock and calls `0x800328FC` to restore control. v75's `0x8009A1A0` displays **one** genuine chest frame and restores `+0x6E4` immediately; stock Ice animation then continues. Open/hold/close and reacting-opponent branch are **untranslated**. |
| Create projectile and first descriptor | `make_rocket` `0x8007C00C` calls `0x8007F7EC`/`0x8007F014` to create the projectile object; `rocket1_proc` `0x8007C100` selects robot animation `0x43`, part 4 via `0x8000D1F4`, then sets the projectile visual/animation before flight. | Native token `0x0B -> 0x80030974 -> 0x80034510 -> 0x800281A0/0x80028128` constructs/stages the resource actor, then performs a **separate palette/resource bind** through `0x8001C528` before `0x80024650` inserts it. Primary slot `0x24` roots at file-`0x87 +0xDA0`; the live constructor token is `+0xDB8` with operand `+0xDBC`. v75 uses Ice entry `+0x34A58`; v80 changed only this operand to genuine rocket entry `+0x4E6E4` and ran without a material visible improvement. On the ordinary straight branch the parent wrapper is bypassed. The parent advances the next Ice descriptor through `0x8004B584`, and the child `0x8004B82C` later loads `file-0x87 +0xFD0 = +0xD90`, the genuine rocket loop. This parent Ice advance followed by child rocket advance is the actual v75 first-frame transition. |
| Position and image origin | Donor creation calls `match_ani_points(owner, projectile)` inside `0x8007F7EC`, then `0x8000DD3C(projectile,+5,+38)` at `0x8007C048`; it also sets projectile `ozval=0` at `0x8007C040`. The imported first horizontal descriptor is `39x9`, anchor `(+26,+3)`. | Token `0x0B` copies owner positions and facing to the staged actor (`0x80030A0C..0x80030A54`); stock Ice additionally writes actor-local geometry `+0x4C/+0x50/+0x54` before `0x80031208` at `0x8004B000`. v75 changes only the local displacement to `(+5,+38)`, Runtime-confirmed to spawn/mirror stably. Donor matched-image origin, target actor origin, descriptor anchor, and target `+0x4C/+0x50` are **four distinct quantities**. v77's `ownerY+3` did not fix visible placement. v78's direct `0x80031394` composition hard-hung: that helper copies world position but also reads child render record `+0x7C` and can invoke `0x8003188C` when child flags/facing demand it. Its safe preconditions at this seam are unresolved. Target z/layer mapping remains unresolved. |
| Palette | Donor `0x8007F75C` binds a projectile-local palette via `0x80001730` with `0x80156A70` (rocket palette source); explosion also uses its own effect resource. | After `0x80034510` returns the new actor, `0x80030974` calls `0x8001C528(0x800B1A24,0x100,0)` and stores `(return - 0x80)` to new actor `+0x9E` **before actor insertion**. This fixed stock record is independent of the constructor resource operand, explaining why v80's descriptor-only change could leave the first visible projectile Ice-blue. On nonzero-mode branches the parent wrapper also stores selector zero; it is bypassed on the ordinary straight shot. The player's resident Sektor source is dynamically allocated through the type-4 fighter source table; selector zero denotes fixed handle `0x80`, not that source. v86 changes only this source ownership and Runtime-confirms a materially more coherent rocket, but not donor-faithful presentation: the existing imported rocket pixels were already quantized into grayscale Sektor TLUT entries. This separates **palette ownership** from **palette content/index translation**. v81 keeps the stock allocation/refcount call but, as a **disposable diagnostic**, forces the token-`0x0B` pre-insertion selector store to `0` while also using the live `+0xDB8/+0xDBC` rocket constructor operand. **Runtime-confirmed partial result:** the one-frame blue Sektor-like projectile fallback disappears, showing first presentation changes; however, the travelling rocket becomes visibly sparse/corrupted. Selector zero names a different palette source, and the exact slot-zero runtime TLUT contents are unobserved. Frame-by-frame review shows the projectile remains a compact horizontal 39x9-class silhouette but only sparse bright pixels survive, consistent with an incorrect palette source; exact pixel attribution still needs a runtime slot/readback. This store override is intentionally broader than the eventual generic adapter and is not a production implementation. |
| Blue helper actors and screen tint | The MKT rocket routine has no Ice companion-actor pair or blue screen tint in this chain. | Ice parent saves original `+0x714/+0x6E4`, installs temporary global actor/script state (`+0x714=*0x80291C10`, `+0x6E4=0xF88`, `+0x718=6`), snapshots owner coordinates into globals, then starts **two separate class `0x100` processes** at `0x8004AE68/84`. `0x80060A3C` allocates a palette/texture, constructs a resource-backed companion actor, inserts **both newly constructed companion actors** into the render list, updates the pair from its own script through `0x80060D14`, removes both and releases the texture at `0x80060E20..44` (no palette release occurs in the traced helper cleanup), then exits. This accounts for the two blue Sektor-like companions. `0x8004AB0C` calls `0x80044964` for blue screen tint and `0x80028564` for process exit; it creates no actor. The blue first projectile frame is a **third, separately owned** image (the Ice descriptor above). These are Ice-only semantics, but helper teardown and parent staging cannot be removed by NOPing creation. |
| Child ownership | Donor `0x8007F014` creates a projectile process with owner/opponent context and object at process `+0x418`; `make_rocket` later calls `0x8007F014` with child `0x8007C100`. | `0x8004CBC4(callback)` calls `0x8002830C` with class `0x700`, copies `+0x63C/+0x640`, binds **parent `+0x714`** to child `+0x6E0`, sets actor tag `+0x72=0x700`, clears parent `+0x648`, and **does not clear `+0x714`**. Parent temporarily switches `+0x6E0` to the secondary for its first frame and restores the owner before handoff. Generic adapter must capture the correct staged actor and preserve this transfer/cleanup, with its own callback and strike selector. |
| Flight and sound | `rocket1_proc` `0x8007C100` plays projectile sound (`0x80005760(3)`), sets animation part 4/rate 3, chooses retail reacting/normal starts `0x59999/0x33333`, sets strike `0x12`, and enters `0x8007F2C8` with callback `0x8007C1E0`. Callback uses `0x8007C7C8` for smoke cadence, advances velocity by `v>>4`, caps at `0xB3333` and calls facing-aware `0x8007F27C`. | v75 inherits Ice SFX. Its child passes `0x13` to generic `0x8004CC50`, installs child `+0x70C` callback which the loop latches into `+0x680`, and mutates only actor `+0x14` per ~30 Hz tick. Its two-donor-tick recurrence and bounded 2x magnitude are Runtime-confirmed **for the tested route**, not universal unit conversion. Initial `0x8004CC14` is setup (also resets animation rate), never a per-tick velocity setter. Generic SFX mapping and reacting-start branch remain missing. |
| Smoke/effects | Donor generic flight `0x8007F2C8` invokes `0x8007C1E0` each iteration; that callback calls `0x8007C7C8`, which toggles process `+0x3D4` and creates an effect on alternate calls. | Ice `0x8004CC50` performs sleep, animation/update, offscreen checks and contact; it does **not** supply rocket smoke. Need an adapter-owned counter and resource-backed effect/spawn/expiry contract. Do not treat the two Ice companions as donor smoke. |
| Collision, damage and reaction | `0x8007F2C8` calls donor `0x8003E620` with a fighter/selector-local strike record; contact returns `0x8000` and enters `0x8007F440` for impact handling, while offscreen and miss take their own exit branches. Donor selector `0x12` and its victim reaction must be decoded by meaning. | Child `0x8004CC50` resolves fighter-type-local selector `0x13` through `0x8004CE6C`, calls `0x8004CF3C -> 0x8002BA04`, and continues only on target status `0x4000`. Fighter type 4 selector `0x13` points to `0x800AF634` (ROM `0xB0234`): stock reaction `0x2C` freeze, block `0x05`, damage `0/0`. v75 therefore still freezes on contact. v79 alters several fields at once; its `0x04`, `20/2` values are **candidates**, not established equivalence to donor rocket damage/reaction. |
| Explosion, cleanup, control | After `0x8007F2C8` returns, `rocket1_proc` calls `0x8007C9F0`, which starts an effect process and transfers impact coordinates; `0x8007F75C` has object resource/palette related calls whose exact release roles still require tracing. Donor parent closes chest and exits independently of projectile flight. | Ice generic `0x8004CDF8` removes actor via `0x80028408/0x80024B00` and terminates child with `0x80028564` on offscreen/lifetime paths; child post-flight return in `0x8004B9CC..0x8004BA38` transfers its scheduler callback to `0x8004BB64`. The parent restores owner `+0x6E0`, executes recovery, clears lock via `0x8004B524`, and calls native exit. There is **no donor-equivalent rocket explosion** in v75. Child, companion pair, tint process and parent have distinct owners/exit paths. |

**Hang attribution boundary.** The helper at `0x80060A3C` is an allocating actor/texture process with a script-driven cleanup, not a harmless visual call. Removing its spawn changes actor-list entries and release ownership while parent state is still arranged for that process. v65/v66 also changed the player animation runner, projectile setup, placement and helper composition; v67 restored only one helper; they cannot isolate a single hang cause. v78 alone proves `0x80031394` is unsafe **in that shim at that lifecycle seam**, not which precondition or clobber caused its hang. v79 changed chest cursor/length, sleep times, palette, tint, and strike together; its hard hang cannot isolate any one of them. The v79 eight repeated chest frames face one initial wrapper advance, one prelaunch advance, and seven postlaunch advances: the last reads the terminator; `0x800304C0` returns native completion `0x4002` on zero and the parent does not inspect that result. This is a bounded static finding, **not** a demonstrated hang cause. Keep the v75 bytes immutable while tracing or testing each boundary.

**Reconciled adapter contract (v80–v89).** Keep the layering `MKT move semantics → generic donor→MKMSZ adapter primitives → MKMSZ host ABI`. `create_projectile` acquires its own frame resource, texture slot, source palette handle and selector; `bind_frame` runs after actor context is initialized and establishes descriptor/render state; `prepare_texture_slot` ensures the finalized frame pixels are actually resident before first actor publication when the host would otherwise defer upload; `place_local` uses the confirmed `(+5,+38)` translation without assuming `0x80031394` is safe; `handoff_child` preserves `+0x714 -> +0x6E0` and parent `+0x648` clearing; `flight_tick` preserves the v75 cadence/velocity and separately translates strike, effect, audio and cleanup semantics. Actor-list insertion is part of update and render eligibility, not a substitute for frame binding or resource acquisition.

The parent straight branch (`0x80111F98=0`) calls `0x8004B584` and jumps past `0x8004B040`, so the much-cited v75 parent wrapper is **not** the transition proven by the normal flight capture. The parent `0x8004B5A0` advances an Ice entry after token insertion; the child `0x8004B82C` loads `+0xD90`, and the generic flight timer later advances it to the rocket. The actor `+0x74` same-entry comparison in `0x8001BDA0` is not a skipped rebuild here: both relevant descriptor preceding words are zero, so both changed and repeated binds on the initialized `+0x8C bit 0x40` path increment dirty `+0xFA`. `0x800185B8` consumes that request and queues a texture-slot upload; `0x80024650` only links into the active motion/render list.

This ordering and palette ownership explain the controls together. v80 changes the constructor entry but retains the stock Ice palette and later stock Ice frame. v83's raw early rocket bind is overwritten by the parent's stock frame advance before flight. v81/v82 and v84 force selector zero: v82 additionally synchronizes `+0x80` to the same wrong selector, explaining its unchanged image. v84's full early cursor transaction changes controller `+0x6E4` to `+0xD90`, so the parent advance reads a rocket entry rather than the stock Ice entry; its zero selector is an independent wrong-source change; same-shape poisoning is not supported by the code. The exact per-pixel cause of the captured sparse image requires reading the actual slot-zero TLUT and render job at runtime; no such capture exists. v85's deferred insertion is statically unsound for the ordinary straight route because the only proposed reinsertion is in the **bypassed** parent wrapper. Its global token suppression leaves the projectile off the motion/render list, and normal cleanup `0x80024B00` cannot return an unlisted actor to the free list. v85 is built but never runtime-tested and should not be advanced as a proof.

The v86–v89 sequence now resolves the first-visible rocket contract. v86 proves projectile-local dynamic palette ownership; v87 proves the exact retail ROCKETD1/ROCKET_P asset pair; v88 proves that early descriptor/cursor state alone still leaves one frame of stale slot pixels; v89 Runtime-confirms that synchronously preparing the finalized projectile texture slot before actor publication removes that frame while retaining correct colors and v75 flight. Production work must now replace the one-shot proof allocation/storage recipe with owned, bounded texture/palette lifetime and balanced release. Do not return to selector-zero or cosmetic first-frame tuning.

**Resolved constructor operand (Static-confirmed; v80 Runtime-observed negative presentation result):** exact v75 fighter file `0x87` primary animation slot `0x24` points to `+0xDA0`. Its first token `0x0B` is at `+0xDB8` and its consumed operand is `+0xDBC = +0x34A58`; `+0x34A58 -> +0x34A60` is the Ice-derived entry. Imported rocket `+0x4E6E4 -> +0x4E6EC` uses the same outer-entry/descriptor grammar. The later `0x0B,+0x34A58` pairs at `+0xE00/+0xE04`, `+0xE50/+0xE54`, and `+0xEAC/+0xEB0` are separate later stream sites and were not changed by the latest v80 proof. Latest v80 changed only relocated ROM `0xF40DBC: 00034A58 -> 0004E6E4`; it remained visibly Ice-derived, which led to the pre-insertion palette bind above.

| Donor primitive / semantic | Donor evidence | MKMSZ semantic target | Coverage | Canonical detail |
|---|---|---|---|---|
| process sleep / bounded yield | `process_sleep` | Native process sleep | **Covered primitive** | [Player actions and special moves](Player-Actions-and-Special-Moves) |
| action/context transfer | body-propell action + `context_jump` | Special-action installer + scheduler selector bridge | **Partial adapter** | [Player actions and special moves](Player-Actions-and-Special-Moves) |
| action lock | donor action ownership | Native special-action lock | **Covered primitive** | [Player actions and special moves](Player-Actions-and-Special-Moves) |
| move toward opponent | `towards_x_vel` | Native player horizontal velocity | **Covered primitive; calibration needed** | Player Actions |
| stop movement | `stop_me` | Native stop/clear motion | **Covered primitive** | Player Actions |
| face opponent | `face_opponent` | Native find/face-opponent helpers | **Covered primitive** | Player Actions |
| select animation | `get_char_ani` | Native animation selection | **Covered primitive** | Player Actions |
| advance animation | `do_next_a9_frame` / playback | Native animation advance | **Covered primitive** | Player Actions |
| donor frame/texture resource | donor heap-relative descriptors/codecs | Rebuilt MKMSZ descriptors + native storage | **Covered asset path for proven formats** | [MKT fighter asset translation](MKT-Fighter-Asset-Translation) |
| projectile resource actor creation | `setup_proj_obj` / donor projectile object | resource-backed secondary actor path via token `0x0B`, `0x80030974 -> 0x80034510 -> 0x800281A0/0x80028128` | **Target primitive identified; wrapper Pending** | This page + Function Registry |
| owner-relative placement | `adjust_xy_a5` | facing-aware actor displacement `0x80031208` | **Runtime-confirmed at Sektor v72 scope** | This page + Function Registry |
| projectile child process | `create_proj_proc` | `0x8004CBC4 -> 0x8002830C` child controller/process binding | **Target primitive identified; wrapper Pending** | This page + Function Registry |
| projectile flight callback | `projectile_flight_call(callback)` | MKMSZ projectile loop `0x8004CC50`: child `+0x70C` is latched into `+0x680` and invoked once per flight iteration before strike resolution | **Runtime-confirmed callback/cadence and bounded magnitude through v75; universal spatial scale Pending** | This page + Player Actions |
| projectile per-tick state | donor `p_store*` fields | adapter-owned child-process scratch/state | **Missing generic ABI** | This page |
| projectile effect | `rocket_smoke`, `rocket_explode_fx` | target-native effect/SFX semantics | **Missing generic effect translation** | This page |
| animation callback/control token | donor script callback semantics | Shared grammar; per-token/per-callback rules in [Animation script grammar translation](#animation-script-grammar-translation) | **Rules Static-confirmed; translator implementation Pending** | This page + Data Structures |
| special-move command record | donor `0x2C` records / robot inline handlers | MKMSZ descriptor (identical layout) + native condition | **Format Static-confirmed; lowering Pending** | This page + Player Actions |
| strike check | donor strike index + record | Native strike dispatch with translated semantics | **Partial adapter** | This page + Player Actions |
| victim reaction | donor selector/function | MKMSZ-native semantically equivalent reaction | **Missing generic map** | This page |
| no-repel | `sans_repell_3` / three-tick countdown | Narrow target separation bypass | **Missing generic shim** | This page |
| normal combo record | donor combo graph | MKMSZ normal-combo graph | **Runtime-confirmed at v62 scope** | This page + Sektor mapping |
| combo reaction-selector high byte | donor game-local selector | MKMSZ selector chosen by meaning | **Translation required** | This page |
| normal action exit | donor action/reaction exit | Native exit/control restore | **Covered primitive; composition partial** | Player Actions |

“Covered primitive” means an appropriate target mechanism is established. It does **not** mean arbitrary donor code can call it without an adapter or that the complete donor move is production-integrated.

## Importer direction: donor special-move recipes (2026-11-07)

**Analysis (Static-confirmed donor facts; plan Pending).** The project goal is an **MKT → MKMSZ fighter importer**, with Sektor as the test case, not a hand-built Sektor. In those terms, here is where things stand:

| Layer | Generic now | Sektor-specific now |
|---|---|---|
| Script grammar, donor reader, translation rules | Step 0 tooling (`src/mkmszr/fighter_import/`) | — |
| Body (frames, slot mapping, 16-colour Type-5) | 16-colour policy | Takeover builders hand-curate which donor frames go where (`RUN_RELS`, `KNEE_LATE_MAP`, …) |
| Commands | Record format and lowering rule documented | Teleport descriptor written by hand |
| Special actions | Host primitives documented | Teleport adapter is move-specific MIPS |
| Voice | Rule driven by MKT's voice-group table ([Audio system](Sounds-and-Music#imported-fighter-voice-rule-2026-11-07)) | — |
| Combos | Record-compatibility rule (this page) | v62 records copied by hand |

**Key observation.** MKT specials are native code, not data, so they cannot be run on MKMSZ. But each one is a short composition of a small, shared set of engine primitives. Sektor's straight rocket from the arcade lineage (`MKZAP.ASM`) shows this; the retail N64 numbers are those already recorded above:

```text
do_robo_zap:   zap_init_special_act -> robo_open_chest_fast (ochar_sound 0x0B; anim table 2 slot 0; 2 or 4 ticks/frame)
               -> setup_proj_obj -> ozval 0 -> adjust_xy(7,45) [retail (+5,+38)] -> create_proj_proc(rocket1_proc)
               -> i_am_a_sitting_duck -> sleep 0x20 -> robo_close_chest (same anim backwards)
rocket1_proc:  ochar_sound 3 (robo fast rocket) -> anim 0x37 part 4 (flat rocket)
               -> set_proj_vel(0x40000, or 0x70000 if the opponent is reacting; retail 0x33333/0x59999), anirate 3
               -> projectile_flight_call(rocket1_flight_call, strike 0x12) -> rocket_explode_fx
rocket1_flight_call: rocket_smoke (create_fx 4 every other tick) -> vel += vel>>4, cap 0xE0000 (retail 0xB3333)
rocket_explode_fx:   ochar_sound 0x0A (metal ball BOOM) -> create_fx 5 (shared explosion) at rocket x/y -> delete
```

**Proposed importer architecture.**
1. **Primitive library.** Implement each donor engine primitive once as MKMSZ-native code: special entry, face, play a donor animation (forward, backward, by part), sleep, velocity/gravity with jump-calibrated units, projectile create/place/flight/flight-callback/strike/delete, `ochar_sound` via isolated host chains, `create_fx` via an effect map, the sitting-duck lock, and exit. The teleport adapter already contains half of these as ad-hoc code.
2. **Recipes.** Express each donor special as a recipe: a list of primitive calls with donor parameters, plus small donor callbacks written in the same vocabulary. Recipes are extracted from the retail code (jal targets plus immediates, as the Step 0 reader already does for command handlers), checked against the arcade source, and compiled by the builder.
3. **Asset closure.** The body importer includes every donor animation a recipe references: the chest (table 2 slot 0), the rocket (`0x37` part 4), and later the homing rocket and others. Projectile art keeps its own palette (`ROCKET_P`), following the v87/v89 texture-slot lessons.
4. **Translation tables.** Three engine-local maps, each validated in a bounded proof:
   - donor strike semantic → MKMSZ reaction (rocket strike `0x12` still needs its donor meaning);
   - donor `create_fx(n)` → MKMSZ effect;
   - donor `ochar_sound(n)` → per-fighter sound host.
5. **Command lowering and tiers.** Lower donor command handlers to MKMSZ descriptors. Sektor's specials fill power tiers 1–4 (user decision, 2026-11-07); with Shuffle Power Progression enabled, they follow the shuffled order.

**Effects (superseded 2026-11-08: the user decided to port MKT's own explosion, not substitute one; see "R2 done" below).** `create_fx(4)` (smoke puff) and `create_fx(5)` (explosion) are shared MK effects, not robot art. For `fx 5` the user suggested the PRIS GRUNT3 (`0x16`) launcher explosion. That art is already MKMSZ 4-bpp Type-5 with an exact 16-colour palette (file `0x90` secondary model, palette `+0x1C49C`), so it needs no format conversion. But file `0x90` is a Prison-paged resource, so using it everywhere means carrying its frames in the imported fighter's resources, as the rocket is carried. Still to trace (Pending): which `0x90` frames are the impact explosion rather than the projectile in flight, and how the stock grunt spawns it.

**R1 done (2026-11-07, Implementation/CI-confirmed).** The primitive library exists in `src/mkmszr/fighter_import/`:
- `mips.py`: assembler;
- `host.py`: MKMSZ host ABI primitives (action entry, controller/lock/action ID, uncancellable special begin, animation cursor/rate, sleep, find target, strike, sound player, exit with the v6 fallback);
- `physics.py`: jump-calibrated units and `retime`;
- `actions/robo_teleport.py`: the teleport as a composition of these primitives, with donor constants as named fields.

Builder v19 calls the package. Its payload and its whole ROM are **byte-identical** to the Runtime-confirmed v18, so behaviour is unchanged by construction. `tests/test_fighter_import_actions.py` pins the payload hash without needing a ROM.

**R2 analysis notes (2026-11-07, Static; arcade MK3 REV13 lineage):**
- **Strike.** The rocket's strike `0x12` reaches `proj_strike_check` → `strike_check_a0` as offset `0x12` into the **attacker's own strike table**, so its reaction meaning has to be read from the robot strike table (Pending). The combo `stk_*` codes (`MKCOMBO.ASM`: `stk_0` hit in face, `stk_1` stumble, `stk_2` knocked on back, `stk_4` nailed, `stk_5` uppercutted, …) are a separate namespace.
- **Sounds.** Launch `ochar_sound 3` ("robo fast rocket"), chest `0x0B`, boom `0x0A`. All three are entries in Sektor's MKT fighter table at the same indices, as was verified for the teleport.
- **Effects.** `rocket_smoke` is `create_fx(4)` every other tick; the explosion is `create_fx(5)` at the rocket's x/y.
- **Still open (at the time).** The Prison GRUNT3 explosion frames and their spawn path, and which v63–v89 seams to reuse. Both were overtaken by R2 (below).

**Increments (each is a bounded proof).**
- **R1.** Refactor the teleport adapter onto the primitive library with no behaviour change.
- **R2.** The straight rocket as the first recipe: chest open/close, projectile with `ROCKET_P`, donor acceleration and cap at the v75 calibration, translated strike, launch/chest/boom sounds, and the `fx 5` explosion. Smoke comes later. It replaces the tier-1 Ice Blast LP record (`F,F + LP`, one live rocket at a time, as the donor's predicate does).
- **R3.** The heat-seeking rocket (`rocket2_proc`, `F,D,B + HP`), reusing the same library (the smoke moved into R2). **Done** (v42–v46, with the Double Missile).
- **R4.** Tier gating and the full command-table swap.

The v63–v89 line remains the evidence base for the projectile seams (texture-slot preupload, palette source, placement and velocity calibration). It hooked the stock Ice action; the importer instead owns its action, as the teleport does.

**R2 done (2026-11-09; Runtime-confirmed bounded in Sektor proofs v30–v41, marked done by the user with details pending).** The straight rocket is a recipe on the library: `actions/robo_zap.py`, plus `lifter.py`, `projectile.py`, `sound.py` and `effects.py` ([proof history](Sektor-Takeover-Proof-History#straight-rocket-r2-v30v41-and-the-throw-sounds), [host findings](Player-Actions-and-Special-Moves#straight-rocket-host-findings-2026-11-09)). It re-hosts stock Ice Blast by lifting rather than owning a new action; each behaviour change is a declared, stock-checked word patch. Donor facts it rests on (MKT USA Rev. 2 N64 unless noted):

| Fact | Value |
|---|---|
| Effect dispatcher | `create_fx` `0x8002A820`, table `0x800A5590`: 4 = `rocket_puff` `0x8002E448`, 5 = `dave_explode` `0x8002EA38`. `rocket_smoke` `0x8007C7C8` toggles process `+0x3D4` and calls `create_fx(4)` on every other flight iteration |
| Puff | Image descriptors `0x800CC840, 0x850, 0x85C, 0x868, 0x874` (`{image, h<<16\|w, anchor x, anchor y}`, palette `0x800BC638` with 16 colours, given in the first only), codec 16; sizes 16×18 … 34×40. Animation list `0x800CC7E0` via `framew 4` (`0x8000E59C`: one frame per call, sleep 4 between, one final sleep 4), then deleted. Placement entry 3 of `0x800A5BB8` = (5, 0), then x − `0x18`: 19 px behind the rocket's anchor; z 0; stationary |
| Explosion | Animation list `0x800CC7F8`: eight one-part frames, then 0 (a reverse run follows the 0 and is not played); `mframew 4`, then deleted. Created from `0x800CCA88` at the rocket's position (process `+0x440/+0x444`), z `0x51`; palette `0x800BC6E4` with 32 colours. Frames 1–2 codec 15 (60×51, 74×66), 3–6 codec 14, 7–8 codec 19 |
| Codecs | Header `>> 24 & 0x3F`, table `0x800F96C8`. Codec 15: 3-bit RLE. Codecs 14/19: `0x80082594`; codec 19 has a fill index at `+4` (codec 14: fill 0). A byte with bit 7 set is dictionary pair `(c & 0x7F) * 2`; otherwise `k = c >> 5`: 0 one pixel `v`, 1 two pixels, 2 `v + 3` fills, 3 `v` repeated by the next byte. Decoded with Sektor's dictionary (ROM `0x906A90`, `DICT_TABLE`), all frames give in-range indices; the global dictionary does not (static scoring) |
| Reaction | Reaction table `0x800A8AE0`: `r_rocket` `0x80057B08` → `zap_stumble` `0x80057BEC` (push `0x33333`, animation `0x20`) → `0x80057F94`. A strong stumble back; airborne victims are knocked down (user check in MKT) |
| Throw (`robo1_slam`, Sektor = fighter 7) | `body_slam_init` → grab voice (voice group 3; Sektor's voice group 5 → event `0x67`) and `ochar_sound 0` (arm OUT), grab animation, `ochar_sound 1` (arm THROW), throw, transfer to the thrown reaction, `ochar_sound 2` (arm IN) while the arm retracts (arcade `MKSLAM.ASM`) |
| Robot ochar sounds | `0x800A1ED4[7]`: 0 `0xFD` arm OUT, 1 `0xFE` arm THROW, 2 `0xFF` arm IN, 3 `0x100` fast rocket, `0x0A` `0x107` boom, `0x0B` `0x108` chest open (arcade `st_robo1` order) |

Open donor question: **process tick rate.** MKT's scheduler `0x8005A758` runs once per main-loop pass (`0x8001401C`), and its sleeps `0x8005A88C` count passes; this page has treated a pass as a 60 Hz tick. With that mapping the puffs should match MKT, but the user observed MKT's puffs growing about twice as slowly at the same spacing (proof v35–v41). The pass rate needs a frame-count measurement (Pending). Rayden's Shocker (2026-11-27, owner comparison, bounded): its 96-tick hold, played as 48 host ticks, matches MKT's length in real time, consistent with 60 Hz passes for that move. It also governs the chest timing (closing reported early in v27) and the rocket speed check.

**R3 done (2026-11-09; Runtime-confirmed bounded in Sektor proofs v42–v46, Sektor marked complete by the user).** The heat-seeking rocket and the Double Missile are recipes on the same library (`actions/robo_tracker.py`; the double launch in `actions/robo_zap.py`; [proof history](Sektor-Takeover-Proof-History#heat-seeking-rocket-r3-command-fixes-and-the-double-missile-v42v46)). Donor facts (MKT USA Rev. 2 N64):

| Fact | Value |
|---|---|
| `do_robo_zap2` | `0x8007BF38`: special init, `ochar_sound 0x0C` (target sound), then `rzap3 0x8007C068(rocket2_proc 0x8007C25C, 0)` |
| `rocket2_proc` | `ochar_sound 4` (cruise), timeout `0x80` ticks, speed `0x4CCCC` at anirate 3, strike `0x12`, crosshair object (robot secondary animation 5, heap descriptor `0x2C64`, codec 15, palette `0x800BC3D0`) at the opponent + (−12, +27) px, in front |
| Phase table `0x800AB220` | 8 ticks straight, 16 ticks climbing (`vy −= 0x8800`), then `rocket_hunt` `0x8007C4AC` |
| `rocket_hunt` | Aim at the opponent + `0x36` px down; explode within 6 px (rough distance `0x8006C9C0`, `max + min/2`); unit vector × `0x33333`; `v = v + u − v/16`; renormalise to 5 px/tick. The strike is checked only at the explosion |
| `point_rocket` `0x8007CA34` | Eight direction animations (robot heap `0x1300`, two-frame parts `0x14` apart): 3.5 ratios, +4 when moving down, flipped by the x sign |
| Smoke placement | Per direction (0,20), (−6,13), (−12,6), (5,0), (0,−20), (−6,−13), (−12,−6), (5,0) px, then x − `0x18` |
| `rzap3` mode 1 (special 51, `B,B,F`) | Create a rocket, sleep `0x0A`, create a second, recovery `0x8007F860`, sleep `0x30` (mode 0: `0x20`), close the chest |
| Predicates | Straight (both commands): no live process `0x705`; homing: fewer than three live `0x704` processes |

Host translation choices (user-approved): `F,D,B + HP` replaces Freeze on Contact, `B,B,F + LP` replaces Ice Clone, `F,F + LP` replaces the stock `D,F + LP`; the homing target is the nearest living enemy in the teleport's range (MKMSZ has several opponents, MKT one), and the move is refused without one. Tier gating and the rest of the command table remain R4.

## Common animations for host-only states (2026-11-10)

**Runtime-confirmed bounded with Sektor** (user design; [history](Sektor-Takeover-Proof-History#r4-presentation-and-common-animations-sektor-builds-v59v60-composition-proofs-v10v13)). MKT fighters share their basic animation set, which has the same table-0 indices for every fighter. The importer maps that set onto the MKMSZ player slots of the same meaning (stance, duck, duck turn, duck low kick, knockdown, jump, …).

Player states with no MKT counterpart are built from that already-mapped set, so they work for any imported fighter (`fighter_import.common_moves`):

| Host state | Built from |
|---|---|
| Slide / Super Slide (secondary 2) | duck frame 1, duck-turn frame 1, then the duck low kick's extended pose: the last frame of its first phase, before the frames back to the crouch (owner, 2026-12-01; until then frame 3, which is that pose only for a three-frame kick: Rayden's extends in four, Sektor's and Cyber Smoke's in three, so only Rayden changes; Reptile has his own slide) |
| Death (primary `0x2A`) | the knockdown's fall-back and landing phases, lying frame held |
| Falling to death (secondary 8) | the last fall-back frame, held |
| Pit fall, pose on the ground (host code, not a slot) | the knockdown's lying frame: the host enters the knockdown at fixed offsets, which each imported build points at the same role in its own script (below) |

The recipes rewrite only the frame words of the host script, keeping its tokens, operands, callback words, phase ends and loop jumps, so the host's timing and cursor positions stay stock.

**Knockdown entries (2026-11-29, Static-confirmed; runtime Pending the owner).** Five host paths re-select the knockdown (`0x8002FE54(0, 0x1E)`) and move the script cursor (player `+0x6E4`) by a constant before the frame step `0x800304C0`. The constants assume Sub-Zero's layout: six fall-back frames, the phase end, then the lying frame that secondary 9 points at (`+0x1C`).

| `addiu v0,v0,N` at | Stock `N` | Path | Role |
|---|---|---|---|
| `0x8003636C` | `0x04` | pit-fall entry | fall-back frame 2 |
| `0x8004F188` | `0x0C` | (not traced) | fall-back frame 4 |
| `0x80036310` | `0x10` | pit-fall entry from state `0x308` | fall-back frame 5 |
| `0x80036644` | `0x1C` | pit fall, after the landing splash, then state `0x502` | lying frame |
| `0x800699DC` | `0x1C` | the same pose before state `0x509` | lying frame |

The pit fall (`0x80036300..0x800366AC`) plays secondary 8 until the floor, keeps that pose through the splash, then shows the lying frame through `0x80036644`. On a shorter imported knockdown the `+0x1C` cursor fell on a phase end; the frame step keeps the current image on a zero word (`0x8003054C`), so the fighter lay on the ground in the falling pose (owner report, Sektor SMRE). The 2026-11-29 attempt to hold the lying frame in secondary 8 fixed the ground pose but broke the fall (Rejected, owner).

`common_moves.knockdown_entries` (applied by `fighter_build.build`) reads each stock constant's role in the clean file `0x87`, then writes the offset of the same role in the imported script: the lying frame, or the same fall-back frame (the last when it has fewer). Sub-Zero's layout needs no edit (Reptile: none). Sektor: both `+0x1C` → `+0x18`. Rayden: `+0x10` → `+0x0C`, both `+0x1C` → `+0x14`.

## Known missing generic adapter functions

1. **Donor action-phase runner** — express donor phase ordering, sleeps, branch-on-contact, timeout, facing changes, and guaranteed native cleanup without rewriting scheduler glue per move.
2. **Projectile actor/process wrapper** — expose the now-identified target actor creation, relative placement, child-process binding, owner/opponent context, and cleanup as a reusable adapter API instead of replaying Ice choreography.
3. **Projectile callback/state ABI** — callback dispatch itself is now identified: `0x8004CC50` latches child `+0x70C -> +0x680` at entry and calls `+0x680` once per flight iteration after sleep/animation/offscreen checks and before strike resolution. Generic adapter-owned scratch/state beyond that dispatch contract remains Pending.
4. **Velocity/facing conversion policy** — target integrator semantics and 60 Hz -> 30 Hz temporal resampling are established; v74 comparative runtime evidence showed a separate donor-local -> target-world spatial scale was required. v75 Runtime-confirms a bounded 2x host-magnitude calibration on its tested route; universality is Pending.
5. **Projectile effect/palette translation** — bind projectile-local palette semantics and map donor smoke/explosion/SFX effects without inheriting Ice presentation. *Partly covered (2026-11-09):* `fighter_import.effects` turns donor effect animations into native effect processes, and `projectile.py` binds donor palettes (Runtime-confirmed for Sektor's rocket); a donor `create_fx` index → effect map is still per recipe.
6. **No-repel gate** — implement the donor three-tick countdown at a narrow MKMSZ separation hook, without forced crossover or teleport behavior.
7. **Strike/reaction translator** — map donor geometry/damage/flags/reaction meaning to MKMSZ-native strike and victim-reaction primitives.
8. **Animation-control-token translator** — map donor animation callbacks/control tokens; visual-frame import alone is insufficient for scripts containing engine callbacks. The rules are now Static-confirmed ([Animation script grammar translation](#animation-script-grammar-translation)); a label-relocating assembler that preserves host phase layout remains to be built.
9. **Generic combo semantic mapper** — preserve proven normal-combo structure while resolving every game-local strike/reaction selector semantically and validating it.

These are design gaps, not permission to invent target semantics. Each becomes covered only when the MKMSZ-side behavior is established and validated at the appropriate scope.

## Rejected and superseded adapter approaches

The following failures remain reusable architectural evidence:

- **Behavioral imitation as the end goal:** superseded by faithful donor control/data preservation with narrow target translation.
- **Direct retail-instruction relocation:** rejected as a general strategy because process/object layouts, scheduler ABI, globals, table semantics, heaps, and resource formats differ.
- **Forced-X crossover:** rejected as a substitute for donor pass-through; donor behavior is ordinary motion plus temporary repulsion suppression.
- **Raw numeric strike/reaction reuse:** rejected; donor strike IDs and reaction selectors are table-local semantics.
- **Normal return from an installed MKMSZ special-action callback:** rejected by the v3 self-reentry failure.
- **Projectile setup used as player propulsion:** superseded by the corrected native player-velocity helper.
- **Omitting native lifecycle state such as the special-action lock:** rejected by the unstable early proof path.
- **Blind copying of donor animation callback/control words:** rejected by the ABI boundary; keep target-native control words until donor token meaning is explicitly translated.
- **v70 Ice-path tuning as the final missile implementation:** superseded. Hardcoded target-space spawn shifts and a grafted acceleration callback did not reproduce donor placement/flight and left Ice helper/palette behavior visible. Preserve donor `do_robo_zap/rocket1_proc` semantics over generic target projectile primitives instead.

Detailed v1-v8 Reverse Elbow history remains canonical in [Player actions and special moves](Player-Actions-and-Special-Moves). The old behavioral-recreation page remains historical until its own retirement task.

## Pending validation

The smallest useful next adapter research is to:

- turn the identified MKMSZ projectile actor/process primitives into a minimal generic `create_projectile / place_relative / start_projectile` adapter contract;
- validate that contract with Sektor's donor `do_robo_zap -> rocket1_proc` ordering before adding explosion/damage polish;
- preserve v75's Runtime-confirmed bounded cadence/magnitude as the current flight control while establishing a reusable spatial-unit policy;
- map projectile-local palette/effect/strike semantics without inheriting Ice behavior;
- locate the narrowest MKMSZ fighter-separation hook for the donor no-repel countdown;
- establish one exact donor victim-reaction translation without bypassing MKMSZ interruption/cleanup;
- keep every proof allocation separate from production-owned space.

These are post-1.0 research items unless the current roadmap changes.

## Related pages

- [MKT compatibility overview](MKT-to-MKMSZ-Compatibility-Layer) — accepted strategy, compatibility contract, and routing.
- [Player actions and special moves](Player-Actions-and-Special-Moves) — canonical MKMSZ host action/scheduler/control ABI and Reverse Elbow host proof history.
- [MKT fighter asset translation](MKT-Fighter-Asset-Translation) — donor fighter descriptors, codecs, palettes, Type-5 generation, and resource packing.
- [Sub-Zero to Sektor animation mapping](Sub-Zero-to-Sektor-Animation-Mapping) — slot mapping and current Sektor coverage.
- [Sektor takeover proof history](Sektor-Takeover-Proof-History) — versioned vNN chronology, proof identities, runtime results, supersession, and proof-specific allocations.
- [Function registry](Function-Registry) — canonical target function meanings.
- [Memory and allocation map](Memory-and-Allocation-Map) — production/proof ownership boundaries; successful proof caves are not reusable allocations.
