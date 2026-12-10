# Player actions and special moves

> **Scope:** This page owns the **MKMSZ host-side action/control ABI**: special-action descriptor and installer semantics, scheduler/context transfer, player movement/animation/strike primitives, callback lifetime and cleanup rules, and durable host-side findings from the Reverse Elbow proof line.
>
> Donor choreography, donor move phases, MKT strike/reaction meanings, no-repel semantics, combo translation, and reusable donor -> MKMSZ mappings are canonical in [MKT adapter primitives](MKT-Adapter-Primitives). The old URL is retained only as a historical supersession stub at [Foreign moves and Reptile](Foreign-Moves-and-Reptile).

## Low Kick descriptor and special-action path

```text
semantic Low Kick 0x80014C60
-> event-4 handler 0x8003C94C
-> descriptor parser 0x8004A0E0
-> matcher 0x80049E60
-> transfer dispatcher 0x80049D14
-> installer 0x80032CD4
```

The Low Kick table is RAM `0x800B0F68` / ROM `0xB1B68`. **Corrected 2026-09-26 clean-ROM reconciliation:** it contains one active `0x2C`-byte record, followed by the zero `u16` sentinel at `0x800B0F94`. RAM `0x800B0F98` begins the separate High Kick table; it is not a second Low Kick record. The older two-record interpretation is superseded. Any added descriptor still requires separately owned/relocated storage rather than extending through the sentinel into the HK table.

| Offset | Type | MKMSZ host meaning |
|---:|---|---|
| `+0x00/+0x02` | two `u16` | Legal semantic-button masks |
| `+0x04` | `u32` | Transfer selector; stock implemented values 0 and 1 |
| `+0x08` | pointer | Optional no-argument condition |
| `+0x0C` | pointer | No-argument action/process callback |
| `+0x10` | `u16` | Input-history window |
| `+0x12..+0x1C` | six `u16` | Facing-right tokens, zero-terminated |
| `+0x1E..+0x2A` | seven `u16` | Facing-left tokens, zero-terminated |

Direction tokens are `8=Left` and `9=Right`. The Reverse Elbow proof used the semantic command **Back -> Forward + Low Kick**: facing right `8,9,0`, facing left `9,8,0`, with window `0x10`. The donor reason for that command and the donor move choreography belong to [MKT adapter primitives](MKT-Adapter-Primitives).

## Horizontal locomotion and facing

**Static-confirmed.** The main player process at `0x80028F3C` owns normal directional locomotion. Controller `+0x638` points directly to the remapping-aware semantic input word `0x800BF2EE`. In its normal horizontal state, Right (`0x2000`) and Left (`0x8000`) are copied to controller `+0x68C` as the active direction.

The same input classification derives controller `+0x704` from actor facing bit `+0x8C & 0x10`:

- Right stores the facing bit directly;
- Left stores the facing bit XOR `0x10`.

The result is direction-independent: `+0x704 == 0` means the requested horizontal direction matches current facing, while nonzero means it opposes current facing.

At `0x800293B0`, stock branches on this marker:

```text
+0x704 == 0
    -> 0x8002EAFC run check
    -> 0x80030178 forward locomotion setup
    -> selector 1 / primary slot 0x01 walk_forward

+0x704 != 0
    -> 0x80030208 backward locomotion setup
    -> selector 2 / primary slot 0x02 walk_backward
```

Both setup helpers preserve fighter-specific speed tables and stock movement state. `0x80030178` writes the forward parameters and returns `1`; `0x80030208` writes the backward parameters and returns `2`. The selected value is shadowed in controller `+0x680` before `0x8002FE54` installs the corresponding animation.

The stock facing-flip primitive is `0x8003188C(actor)`. It toggles only actor `+0x8C bit 0x10` and then calls the normal frame/setup path `0x8001BDA0` with actor `+0x74`. Future control work should use this primitive rather than writing the facing bit directly.

### Turn / facing-lock design seam

Semantic Turn/Combine is bit `0x0001`. The player controller is wired to the remapping-aware semantic input word `0x800BF2EE` through controller `+0x638` during player construction. Inventory code at `0x8007764C` separately reads that same semantic word and masks `0x0001` for Combine, so a modern-control implementation must **not** globally clear or remap Turn; inventory Combine behavior must remain context-local and stock.

The stock gameplay turn-action routine at `0x8003D86C` selects primary animation slot `0x03`, the canonical `turn` animation, and runs the native turn-action sequence. Because the routine operates through the current controller rather than being intrinsically player-only, a control-assist proof should suppress the standalone turn only when current controller `+0x638 == 0x800BF2EE`; this preserves non-player/native users while making held Turn available as the player-facing modifier.

The accepted control-assist direction is gameplay-local:

```text
requested direction matches facing
    -> vanilla forward path

requested direction opposes facing
    + Turn held
        -> vanilla backward path
    + Turn not held
        -> stock facing flip
        -> stock forward/run path
```

This preserves the native backward-walk implementation as an intentional **Facing Lock / Backpedal** modifier instead of recreating it. The ordinary stock turn-action state is distinct from inventory handling and must be suppressed or bypassed for this mode so holding Turn can function as a modifier rather than immediately consuming the press as a standalone turn.

While a walk is already active, stock polls `controller+0x68C & semantic_input`. Releasing/changing the active direction exits through the normal stop/cleanup path and the next locomotion entry recomputes direction/facing. A first proof may therefore tolerate a one-tick re-entry on reversal, but release of Turn during an already-active backward walk needs an explicit check if the desired modifier semantics are to switch immediately back to auto-facing without requiring a direction repress.

### Smallest proof contract

A bounded proof can stay almost entirely inside stock locomotion semantics:

```text
after stock computes controller +0x704:
    if +0x704 == 0:
        leave stock forward path unchanged
    else if Turn/Combine bit 0x0001 is held:
        leave stock backward path unchanged
    else if nearest opponent has +0x6BC & 0x0200:
        leave stock forced-facing behavior unchanged
    else:
        0x8003188C(player_actor)
        controller +0x704 = 0
        resume stock forward/run selection
```

The same proof must player-gate the standalone `0x8003D86C` turn action so a held Turn press does not itself consume control before horizontal locomotion sees it. Inventory Combine is outside that gameplay action path and remains vanilla. Earth boss behavior is an explicit manual test item because the generic `0x0200` policy is not statically universal.

### Stock forced-facing exception

Shared host routines use opponent-controller `+0x6BC bit 0x0200` as a gate for automatic `0x80031EF0` face-opponent behavior. The stock fighter-characteristics table sets this bit for several special/boss fighter types, including the documented Wind `0x08`, Water `0x0B`, Fire `0x0C`, and Fortress `0x1B/0x1D` encounters. This is a **face-policy flag**, not a proven universal "boss bit"; other special types also carry it.

Earth type `0x19` is a separate unresolved exception. Its stock characteristics-table word is zero, and the Earth custom boss constructor at overlay VA `0x802EDF50` (Earth overlay file `0x9C`) bypasses the generic fighter-characteristics initialization: it manually installs type `0x19` at actor `+0x78`. A direct audit of the Earth overlay finds neither a `+0x6BC` write nor a direct call to `0x80031EF0` in that boss constructor/overlay. Therefore `+0x6BC & 0x0200` is **not yet proven to detect the Earth boss**, and it must not be documented or implemented as a universal boss bit.

For the first modern-facing proof, the safe static rule is: defer completely to stock when the nearest opponent carries `+0x6BC & 0x0200`; test Earth separately. If Earth runtime behavior still auto-faces as expected, capture that route and trace its distinct mechanism before production integration instead of hard-coding a stage ID.

### Direction-facing proof v01/v02

The first expansion-loaded control proof uses a proof-only file-`0x1A` module in the 15 KiB expansion pool and enters freshly loaded code only through uncached KSEG1 trampolines.

- **v01 — Rejected / failed.** Pressing the first opposite horizontal direction immediately hard-hung. The proof used current-controller global `0x802FCE20`, repeating the already-rejected unsigned-low-immediate interpretation. The actual address is `0x802ECE20`: `lui 0x802F` paired with signed low immediate `0xCE20` subtracts `0x31E0`.
- **v02 — Runtime-confirmed on the tested route.** Changing only that global to `0x802ECE20` made the control behavior work as intended: opposite horizontal input flips Sub-Zero and proceeds through stock forward locomotion; holding Turn preserves vanilla backward walking / facing lock. The user reported the corrected behavior worked perfectly and matched the requested control model.

The proof line continued through v10/v06 and has now been promoted into the shared browser/CLI patch core. **Runtime-confirmed production composition:** `TURN: TOGGLE` preserves vanilla controls; `TURN: LOCK` uses the accepted v10 world-direction/facing-lock model, while v06 makes the fragile release/action-install hooks leaf-only and temporarily defers to stock semantics when the bounded controller-list scan finds opponent `+0x6BC & 0x0200`. The full production build passed both former Temple hang regressions and the first Scorpion forced-facing route. Earth type `0x19` remains Pending and is not generalized from Scorpion.

## ATTACK: MODERN semantic input translation

**Accepted control contract / proof status.** The accepted user-facing setting is `ATTACK: CLASSIC / MODERN`. The current production frontend/code still names the same durable `0x0400` state bit `COMBOS=ASSIST` / `COMBOS_ASSIST_STATE_MASK`; that historical name remains current until production integration. The v04 common proof is **Runtime-confirmed on the tested control routes** and is the accepted ATTACK: MODERN gameplay baseline. No state-layout migration is required to integrate it.

ATTACK: MODERN is an input-translation layer over stock combat, not a replacement combat engine. The accepted priority is:

| Context | ATTACK: MODERN result | Stock authority preserved |
|---|---|---|
| Blocking + Attack | Low Punch; Block is cancelled directly into the stock LP state | Close LP still reaches the normal grab/throw route |
| Straight jump or somersault + Down + Attack | Air kick semantic | Stock airborne attack states, timing and presentation |
| Straight jump or somersault + Attack | Air punch semantic | Stock airborne attack state |
| Normal grounded control, currently moving backward + Run + Attack | Roundhouse semantic | Stock HK/roundhouse action |
| Normal grounded control, currently moving backward + Attack | Sweep semantic | Stock LK/sweep action |
| Active stock combo | Each Attack press satisfies the stock combo parser's current expected button while the parser retains its own timing, chaining, reaction data and conditions | Final Back requirement remains a real stock condition |
| Otherwise | High Punch | Stock neutral HP path |

### Live backward predicate

Controller `+0x6FC` is **not** a live "currently walking backward" flag. Stock writes locomotion mode `1` or `2` during forward/backward setup and the value can remain after returning to idle. ATTACK v03 therefore leaked the last walk direction into later attacks: after a backward walk, idle Attack produced kicks; after a forward walk, it produced punches.

v04 instead requires all of the following at the event-0 seam:

- active player input map `0x8009F9E8` (normal grounded control);
- a horizontal semantic direction is currently held: `Left|Right = 0xA000`;
- controller `+0x704 != 0`, the stock current direction-vs-facing mismatch;
- Run bit `0x0004` selects Roundhouse; otherwise Sweep.

This makes the predicate about **current backward locomotion intent**, not historical locomotion setup. It is independent of `TURN: TOGGLE / LOCK`.

### Airborne translation

The event-0 wrapper recognizes both stock airborne control maps:

- straight-air map `0x8009FA00`;
- somersault map `0x8009F9A0`.

With Down `0x4000` held, Attack translates to semantic event 3 and stock chooses the airborne kick path. Without Down, event 0 remains the stock airborne punch. v02 Runtime-confirmed the somersault correction and v04 preserves it.

### Stock combo-parser translation

The accepted combo implementation does **not** synthesize a hard-coded combo or force animation states. The stock parser at `0x8004D764` remains authoritative.

At `0x8004D7A8`, stock stores the current expected semantic event into controller `+0x71C`. The v04 proof hook at VA `0x8004D7AC` / ROM `0x0004E3AC` changes only the history source while ATTACK: MODERN is active:

- CLASSIC replays stock `sll v0,v0,3` and reads the expected event's history;
- MODERN uses event-0 / Attack history for that combo record;
- the displaced actor load is replayed;
- the parser's record chaining, windows, misses/expiry, strike/reaction data and condition callbacks remain stock-owned.

The accepted Sub-Zero sequence is therefore **Attack x5, then Back+Attack**. Back is not synthesized: the final stock Back condition still has to be physically satisfied.

### Proof chronology v01-v04

- **v01 — Rejected / unsafe composition.** Artifact `MKMSZR_attack-modern_common-proof_v01.z64`, SHA-256 `665afc2e60373ad20f009c474089ec28eae61b39d3698c8f9619fbcca6aa65ba`, CRC1/CRC2 `CA215655 / A8146A72`. Neutral HP, Block+Attack LP/grab, and ordinary airborne punch were observed; Down+Attack worked only in straight jump; Sweep, Roundhouse and combo failed. Music later accelerated, matching an earlier class of unsafe frontend/runtime corruption symptoms. The exact audio corruption writer was not isolated. The bespoke standalone bootstrap/composition is rejected and was not carried forward.
- **v02 — Partial Runtime-confirmed / superseded.** SHA-256 `b36bc02366040cd1b44b780fa5753ece0f10046dbb8629518f824dc130fcea08`, CRC1/CRC2 `5A438C7E / AA682D64`. Rebuilt on the production Runtime-V2/file-`0x1A` lifecycle; music remained normal and somersault Down+Attack was fixed. Sweep, Roundhouse and combo still failed because the helper loaded the address `0x802C1AC0` but omitted the dereference needed to obtain the actual player controller.
- **v03 — Partial Runtime-confirmed / superseded.** Artifact `MKMSZR_attack-modern_common-proof_v03.z64`, SHA-256 `794ded0efcc1907d6899e25c5c01f81ddfbcb585d6deeb5a092342370f352ffd`, CRC1/CRC2 `5A438C7E / AA682D64`. Adding the missing pointer dereference made Sweep and Roundhouse work, but exposed the sticky-`+0x6FC` error: attacks after a completed backward walk kept producing kicks, and the combo still did not work.
- **v04 — Runtime-confirmed accepted gameplay proof.** Artifact `MKMSZR_attack-modern_common-proof_v04.z64`, SHA-256 `914905a6d880c0533fbfc7fce3223d1f248c1f1aaefc437f6b2997b8ed343abc`, CRC1/CRC2 `A8B1BCB0 / C6D26323`. v04 replaces the sticky locomotion test with the live normal-map + held-horizontal + `+0x704` predicate and moves combo assist into the stock parser. The user reported the complete behavior works perfectly: neutral HP, Block+Attack LP/grab, straight-air and somersault attacks, Sweep, Roundhouse, no stale last-direction behavior, and the full Attack x5 -> Back+Attack stock combo. Music remained normal. Runtime confirmation is bounded to the exercised routes; it is not exhaustive stage/enemy coverage.

### v04 proof layout and production boundary

v04 extends the existing shared proof file `0x1A` only through ROM `0x00F685B0` / runtime `0x801AFDD0`, still below the established Toasty runtime base `0x801B0000`. Its high-ROM helper layout is proof evidence, not production ownership:

- event helper: ROM `0x00F68410` / runtime `0x801AFC30`;
- inherited Block helper: ROM `0x00F68510` / runtime `0x801AFD30`;
- combo helper: ROM `0x00F68578` / runtime `0x801AFD98`;
- combo trampoline: ROM `0x0009AEC0` / VA `0x8009A2C0`.

The combo trampoline is inside the production bootstrap-composite ownership range. Its success in the disposable proof **does not make that address reusable production space**.

### Full-composition check v01 (2026-09-26)

**Runtime-confirmed, bounded disposable composition.** From main `70ac6ba6bf661e6fcbbf4417dffbf2b4881e1f20`, `build_attack_modern_production_check_v01.py` built `MKMSZR_attack-modern_full-composition-check_v01.z64` using the clean USA Rev. 0 ROM (SHA-256 `9c18254abf6722b95aa782fcd310bd95f6bcf147da66beb77ce32ca90673ffc6`), MKT USA Rev. 2 donor (SHA-256 `30efdbe266dda8b8b12652a8d0a71b3b4bfec88bdf11ed12c219f5c4e1eaf7bb`), and seed `ATTACKMODERN01`. Output SHA-256 is `797ed2cae81bbe99f9b2a0edd49f535945ece4f4026e12a5208c578871d1105a`; CRC1/CRC2 are `4DCE4172 / 5EE0A00D`. The user reported **“Everything working as expected”** after the requested manual check. That is confirmation of this artifact, not separately itemized observations for every suggested control, stage, or Toasty trigger; the assistant did not run an emulator.

The builder reuses the exact v04 event, Block, and combo helper bytes (each hash-checked against the accepted v04 proof) after the `0x404`-byte production TURN prefix in shared file `0x1A`. The low file extends through ROM `0x00F68600` / cached runtime `0x801AFE20`; optional Toasty still begins at ROM `0x00F687E0` / runtime `0x801B0000`. The event helper occupies `0x801AFC30..0x801AFD2F`, Block `0x801AFD30..0x801AFD97`, combo `0x801AFDA0..0x801AFDD3`, and the capture/event dispatcher `0x801AFDE0..0x801AFE1F`. An ordinary no-donor composition was also built and statically checked against the same low file contents; its runtime is untested.

This check **does not use** v04's conflicting `0x9AEC0` trampoline. It reroutes the already-owned pickup-capture trampoline at ROM `[0x9AE18,0x9AE28)` through a KSEG1 capture/event dispatcher that preserves the original capture caller's `t0` and return address; the event-0 JAL shares that entry. Two guarded, proof-specific frontend tails route Block and combo to their KSEG1 helpers: ROM `[0x77688,0x77694)` and `[0x775D0,0x775DC)` respectively. Their hooks preload the high target word in the delay slot. The disposable frontend says `ATTACK: CLASSIC / MODERN` while reusing durable bit `0x0400` and the existing JUMP dependency. The builder guarded all three stock hook pairs, the production capture stub, shared file/table ownership, both frontend tails, and the label/value pointer; an independent rebuild was byte-identical and the changed-byte audit was bounded to those edits plus header CRC. These guards validate this artifact; they are not yet normal browser/CLI source tests.

### Production integration plan

The production integration must preserve v04 semantics exactly; it is not an opportunity to redesign ATTACK: MODERN.

1. **Frontend/state:** reuse durable bit `0x0400`; rename the user-facing row from `COMBOS: CLASSIC / ASSIST` to `ATTACK: CLASSIC / MODERN`. JUMP remains enabled/editable only when **ATTACK=MODERN AND SPECIALS=MODERN**. An internal constant rename may follow as cleanup, but changing the bit or persistence semantics is unnecessary.
2. **Shared expansion composition:** append the ATTACK event, Block and combo helpers after the existing production TURN module through the normal `ExpansionPoolAllocator` / shared file-`0x1A` composition. Do not copy v04's literal proof offsets. The resulting low module must remain below Toasty `0x801B0000`, and optional Toasty must still start at its established aligned base.
3. **Guarded hook seams:** compose the accepted event-0 dispatcher hook, Block-to-LP seam, and combo-parser hook with exact expected-byte guards. CLASSIC paths must replay stock semantics byte-for-byte. The v04 combo-parser seam is ROM `0x0004E3AC` / VA `0x8004D7AC`; the Block seam remains VA `0x80029C48`; the event-0 dispatcher seam remains VA `0x80014B38`.
4. **Production trampoline capacity:** do not promote v04's `0x9AEC0` proof trampoline. The current bootstrap composite owns that region. Either compose additional KSEG0 trampoline capacity inside an explicitly owned/refactored production region with CI bounds, or establish another production-safe entry mechanism. No zero/padding assumption is sufficient.
5. **Implementation/CI gate:** add exact hook guards, helper/classic-fallback tests, state-bit/UI tests, deterministic module packing, expansion-pool bounds, shared file-`0x1A` end checks, and explicit no-overlap assertions against Toasty. Build both ordinary and Toasty-enabled compositions statically.
6. **Disposable production-composition proof:** the Toasty-enabled check v01 has a positive user runtime report, and the ordinary no-donor composition has passed static checks. The report does not itemize each suggested manual route; retain that limit when citing it. Carry the accepted composition into the patch core with guarded tests before calling it production.

The v04 semantics and check-v01 composition are accepted **runtime proof baselines**. The complete ATTACK: MODERN behavior is now in the shared browser/CLI patch core; the later v02 controls/CI4 composition is the bounded full-product runtime baseline.

## SPECIALS: MODERN + JUMP: BUTTON control-suite proof line (2026-09-26)

### Stock-special reconciliation

A fresh clean-ROM trace reconciled the stock special parser before implementing MODERN recognition. The descriptor parser at `0x8004A0E0` advances records by exactly `0x2C`; matcher `0x80049E60`, transfer dispatcher `0x80049D14`, and callback installer `0x80032CD4` remain the stock authority. The relevant stock commands are:

| Ability | Stock command / route | Native condition/action facts |
|---|---|---|
| Ice Blast | Down -> Forward + LP | LP record at `0x800B0F38`; condition `0x8004A304`; callback `0x80049C34`; normal Ice root `0x8004AB84`; tier >=1; cost `0x20` |
| Slide | Back + Block + LP + LK | Direct recognizer `0x8003C9F8`, not a descriptor record; callback `0x8003CFAC` -> action index `0x10` -> `0x80059FF0`; tier >=2; no Ice-resource cost observed in the traced root |
| Directional Ice — Up | Down -> Forward + HK | HK table at `0x800B0F98`; condition `0x8004A434`; callback `0x80049C84`, Ice mode 1; tier >=3; cost `0x20` |
| Directional Ice — Down | Down -> Back + LK | sole LK record at `0x800B0F68`; condition `0x8004A4A4`; callback `0x80049CB0`, Ice mode 2; tier >=3; cost `0x60` |
| Air Ice Blast | Down -> Forward + LP while airborne | same LP callback `0x80049C34`, selector 2 -> root `0x8004B1D0`; tier >=4; cost `0x20` |
| Ice Clone | Down -> Back + LP | LP record at `0x800B0F0C`; condition `0x8004A22C`; callback `0x8003CF8C` -> action index 4 -> `0x80059750`; tier >=5; cost `0x60` |
| Ice Shatter | contextual after two Ice Blasts | Not a standalone special descriptor; qualifying stock attack/reaction paths gate it at tier >=6. MODERN must preserve this contextual behavior rather than assign a Special-button command. |
| Super Slide | Back + Block + LP + HP | Direct recognizer `0x8003CAF4`; callback `0x8005A5C0`; tier >=7; cost `0x60` |
| Freeze on Contact | Down -> Forward -> Forward + HP | HP record at `0x800B1080`; condition `0x8005A9AC`; action `0x8005A7B4`; tier >=8; cost `0x80` |
| Polar Blast | Forward -> Back -> Back + HP | HP record at `0x800B1054`; condition `0x8004A684`; action/root `0x8004BD28`; tier >=9; cost `0xA6` |
| Spine Rip | Forward -> Down -> Forward + HP | HP record at `0x800B1028`; condition `0x8004A514`; callback `0x80049BE8`; fatality/context checks rather than progression-tier gating |

Table loads (Static-confirmed 2026-11-11): each button event handler loads its table with one `lui a0`/`addiu a0` pair. HP `0x800B1028` (three records) is loaded at `0x8003C88C`/`0x8003C890`, LP `0x800B0F0C` (two) at `0x8003C9D8`, LK `0x800B0F68` (one) at `0x8003C95C`, and HK `0x800B0F98` (one) at `0x8003C850`. A condition that returns `0x4000` ends the scan (`process_exit`); any other result accepts the record.

This reconciliation supersedes the earlier claim that `0x800B0F68` contained two LK records and also corrects the earlier misidentification of the first HP record as Ice Shatter: that record is Spine Rip. Native progression evaluator `0x80074FBC` returns tiers 0..9; the established thresholds remain 85, 258, 834, 1410, 2323, 3315, 4503, 5911, and 7354 XP.

### Accepted SPECIALS: MODERN mapping

The physical button normally mapped to LP is the **Special Button**. SPECIALS: CLASSIC leaves vanilla recognition intact. SPECIALS: MODERN bypasses the old directional/chord recognizers for the ordinary special family and uses the following direct mapping while preserving native condition checks, costs, callbacks, scheduler/action ownership, and contextual Ice Shatter behavior:

| Context | MODERN input | Result |
|---|---|---|
| Ground | Special | Ice Blast |
| Ground or air | Back + Special | Ice Clone |
| Ground | Forward + Special | Slide |
| Ground | Block + Forward + Special | Directional Ice — Up |
| Ground | Block + Back + Special | Directional Ice — Down |
| Ground | Action + Special | Freeze on Contact |
| Ground | Run + Forward + Special | Super Slide |
| Ground | Block + Special | Polar Blast |
| Air | Special | Air Ice Blast |
| Fatality context | Block + Run + Special | Spine Rip, only when the native fatality condition accepts |

Forward/Back are facing-relative. The proof explicitly gives airborne Back+Special priority over bare airborne Special so Clone wins instead of Air Ice Blast. The old Up+Special / Down+Special candidates are rejected as ergonomic mappings because their useful window was only the few frames before stock jump/crouch took ownership.

In SPECIALS: MODERN, the Special/LP button itself no longer performs ordinary LP. **Block + Attack is the sole accepted LP macro.** The temporary Run + Forward + Attack -> LP route was removed from both ATTACK and SPECIALS paths after runtime review and must not return. ATTACK: MODERN also suppresses ordinary raw LP/LK/HK gameplay attacks while leaving semantic history available where stock systems need it.

### Block startup cancellation and JUMP: BUTTON

Stock Block startup at `0x80032810` plays its animation synchronously; polling only the later Block loop cannot cancel the wind-up. The earlier v05/v06 helper attempted an equivalent bounded startup loop, but post-v09 reconciliation showed its `controller+0x6DC == 0x000B` gate was dead on the real player path because the main dispatcher clears `+0x6DC` at `0x80028F94` before the normal Block call. **v10 is the Runtime-confirmed correction:** it identifies the exact normal-player caller `0x80029C28 -> 0x80032810` by return address `0x80029C30`, retains the actual-player and MODERN-control gates, reproduces stock startup cadence with per-tick polling, and enters the same proven LP route at `0x8002A0B4`. The user confirmed the Block transition can now be cancelled correctly.

JUMP: BUTTON uses **both LK and HK as Jump**. The accepted v05 behavior is runtime-confirmed from standing, forward movement, backward movement, and Run; ordinary D-pad Up no longer initiates those locomotion jumps while BUTTON mode is active. The moving/running route is tied to the native diagonal-jump classifier rather than only the standing Up branch.

Proof v06 extends the accepted behavior to the ledge-hanging state `0x030F`: LK or HK invokes the exact native Up action used by the hanging loop. Existing contextual D-pad Up behavior in that ledge state is intentionally left stock. The same v06 state gate allows **Block + Forward + Special -> Directional Ice Up** while hanging, using the normal facing-relative Forward classification and the stock Directional-Ice-Up condition/cost/action route.

### Control proof chronology and accepted baseline

- **SPECIALS v01 — partial Runtime-confirmed / superseded.** `MKMSZR_specials-modern_common-proof_v01.z64`, SHA-256 `a29f31545fca6279aee2b5a21c762fd562074eb73ce365c57233f8256f3f9109`. Core callbacks worked, but Up/Down inputs raced jump/crouch, Air Clone lost priority to Air Ice, and Attack+Special was not a usable LP macro.
- **SPECIALS v02 — partial Runtime-confirmed / superseded.** SHA-256 `bc54bc84aada41a83f44f4150a2ae66615087e1d119e2b4b8548055711bd118b`. Revised chords and Air Clone worked, but facing-relative Forward/Back was wrong because the proof read the 16-bit fighter-facing field with a 32-bit `lw`.
- **SPECIALS v03 — Runtime-confirmed / superseded by later control composition.** `MKMSZR_specials-modern_common-proof_v03.z64`, SHA-256 `5511a708945b1c5188176f9afd431d76a2df17241c337ab50ec68a4e118c59fd`. Correct `lhu` facing read fixed both facings; Run+Forward+Attack -> LP was removed, leaving Block+Attack as the sole LP macro.
- **Controls v04 — partial Runtime-confirmed / superseded.** `MKMSZR_controls-modern_final-proof_v04.z64`, SHA-256 `e14efaf99f8ff3a3d8638cd21f9e96ea6464b9b6bc65e59eaef152ad68a895e7`. Standing BUTTON jump worked, but moving/running jump and Block-startup cancellation were incomplete.
- **Controls v05 — Runtime-confirmed / superseded.** `MKMSZR_controls-modern_final-proof_v05.z64`, SHA-256 `e4dd8f5caaa9b5d3289fcd3cfcc906aa02827f35b4370357a361588c1aea788f`, CRC1/CRC2 `BF447A12 / 517A0FBC`. BUTTON jump behavior was confirmed, but the later v09 retest exposed that the intended Block-startup cancellation gate had never owned the actual player startup path.
- **Controls v06 — Runtime-confirmed / superseded by v10.** `MKMSZR_controls-modern_ledge-extension-proof_v06.z64`, SHA-256 `7ea9cf1d606e303fe04a67bc40e76940a90a3ff6232a8f301a8a35eab809c411`, CRC1/CRC2 `8C209838 / 1D5CDE46`. Adds ledge-button Jump and ledge Directional Ice Up; all non-Block-startup ATTACK/SPECIALS/JUMP behavior remains inherited by v10.
- **Controls v09 — Runtime-confirmed frontend baseline.** `MKMSZR_controls-run-frontend_common-proof_v09.z64`, SHA-256 `430c16973e247da5d8fd56b4ec9410c160642eed653a59cbd106efed80fa12dd`, CRC1/CRC2 `DAE24212 / 236EC8FA`. The clean one-line `TURN / ATTACK / SPECIALS / JUMP / RUN / EXIT` frontend, six cursor positions, edits, persistence and existing gameplay were manually validated; RUN gameplay was intentionally absent.
- **Controls v10 — Runtime-confirmed accepted complete proof baseline.** `MKMSZR_controls-run-gameplay_common-proof_v10.z64`, SHA-256 `7081c1f9c4629fd88eab78d3c04d72342960ed404d7494421aa8b1f14ba8b325`, CRC1/CRC2 `A9978A81 / CF350A67`. Adds corrected Block-startup cancellation and the final RUN:HOLD/AUTO runtime path on top of v09. The user reported: **“It works perfectly!”** This supersedes v06 as the accepted complete control-suite proof baseline.

The SPECIALS/JUMP research builders temporarily forced current XP to **20,000** while SPECIALS: MODERN was active so all native power tiers were immediately testable. That is strictly a proof-only diagnostic convenience and is absent from the browser/CLI product. Production uses the player's real progression state and native tier checks.

**Runtime-confirmed progression regression (2026-09-26):** the first 16-KiB/CI4 full-product candidate removed the XP-force helper, exposing that MODERN Slide and Super Slide still bypassed their stock progression recognizers and called their action callbacks directly. Static reconciliation confirms these are the only two MODERN progression-sensitive routes that did not already use native condition functions. The corrected v02 production composition routes Slide through stock direct recognizer `0x8003C9F8` (native tier >=2 plus contextual gates) and Super Slide through `0x8003CAF4` (native tier >=7, resource >=`0x60`, plus contextual gates). The user reported the corrected replacement v02 full-product ROM **“Works perfectly!”** It is Runtime-confirmed for the tested progression routes. The accepted seed `CONTROLSV10CI4` / MKT Rev. 2 donor build, SHA-256 `b12ed90201ab754aac542b7b89458735b5a756f480fffca89c129c0ed3173147`, remains the Runtime-confirmed baseline. Current builds intentionally differ only in the approved Toasty four-word TLUT purple polish.

## Ice Blast -> Pickup cancel — post-1.0 Runtime-confirmed proof

A bounded 2026-10-02 Wind proof Runtime-confirms the requested **normal ground Ice Blast -> Pickup** cancel. The proof does not invent a pickup animation or bypass spatial/input checks. Instead, it broadens the ordinary pickup manager's action-eligibility gate at ROM `0x00039AF8` / VA `0x80038EF8`: stock pickup state `0x303` remains accepted, and normal Ice is additionally accepted only when controller `+0x6F0 == 0x8004AB84` and native Ice mode `0x80111F98 == 0`. This excludes Directional Ice modes 1/2; Air Ice uses a different action root.

Only after the stock Pickup input/proximity/facing gates have passed does the proof hook ROM `0x00039BA4` / VA `0x80038FA4`, recheck normal Ice, and clear special-action lock `0x800BF308`. Stock pickup-manager code then performs the ordinary pickup transition and award path. The user reported the proof worked perfectly on the tested Wind route. This is intentionally **4Fun / Post-1.0**, not a 1.0 control requirement and not yet a production allocation/composition.

Reproducer: `tools/build_iceblast_pickup_cancel_proof.py`. Exact artifact identity, placement-probe context, and evidence limits are in [Pickup placement and Ice-Blast cancel proofs](Pickup-Placement-and-Action-Cancel-Proofs).

## RUN: HOLD / AUTO — Runtime-confirmed proof semantics

The accepted behavior is now Runtime-confirmed in control-suite v10:

- **HOLD:** vanilla Run behavior.
- **AUTO:** ordinary horizontal locomotion defaults to Run; holding the configured/remapped physical Run button acts as a temporary Walk modifier.
- Pressing Run during an already-active AUTO run transitions to Walk without requiring a stop; releasing Run while movement continues returns to Run.
- The real semantic Run bit remains available for Run-based attack/special chords.
- Vanilla full-analog auto-run synthesis remains intact.
- Durable proof state uses bit `0x2000` in `0x800A60E8`; the five-setting frontend persists it across menu exit/re-entry and box switching.

**v07 — Rejected / failed.** `MKMSZR_controls-run-auto_common-proof_v07.z64`, SHA-256 `a476315ddb64250855f65f7b500597d04f094e448a42942c10af55684d1c67a9`. It over-compressed the menu, overwrote ATTACK gameplay tails including Block, globally inverted merged semantic Run, failed live Run->Walk, and broke analog auto-run.

**v08 — Rejected / failed.** `MKMSZR_controls-run-auto_common-proof_v08.z64`, SHA-256 `1967cbe4902d2b10ddca461714edb8e1fbe229fd61f9f55bf6bfe516d7ecfd4e`. Block ownership was repaired, but GAME SETTINGS entry hard-hung because the draw helper reused caller-saved `t0` after `0x8001CA88` clobbered it. Its active-run hook at `0x800296E8` was also rejected because it could bypass the accepted running-jump classifier.

**v09 — Runtime-confirmed frontend.** The corrected frontend rebuilds volatile bases after renderer calls, preserves the ATTACK tails, keeps type-2 cursor indices to `0..3`, and maps RUN/EXIT through existing type-0 coordinates. The user confirmed the new menu works and looks correct. RUN state toggling/persistence was confirmed while locomotion intentionally remained stock.

**v10 — Runtime-confirmed gameplay.** The final runtime design leaves stock predicate `0x8002EAFC` byte-for-byte intact. At `0x80015B4C`, after remapping but before the later analog-generated Run merge, it snapshots semantic Run bit `0x0004` as the configured physical/remapped Run-button state. The four stock locomotion Run-predicate call sites are wrapped locally: HOLD returns the stock predicate result; AUTO for the actual player returns Run when the physical button is released and Walk when it is held. Active AUTO Run->Walk is interposed at the post-classifier back-edge `0x80029778` / ROM `0x0002A378`, after `0x800296E8 -> 0x8002B1F8`, preserving running JUMP:BUTTON priority. Walk re-entry uses `0x800293A8`, whose accepted TURN decision path reconstructs the needed direction classification.

The v10 standalone no-Toasty proof originally overlapped the earlier CI8 Toasty base. The accepted v02 composition repacks Toasty to CI4 at `0x801B1000`, keeps the controls below `0x801B0880`, and preserves the 16 KiB arena reservation. The normal shared builder now emits that confirmed composition.


## Host action primitives

| Address | Correct MKMSZ meaning |
|---:|---|
| `0x8002B1EC` | Player velocity helper; writes player actor `+0x14` and `+0x58` |
| `0x8002B1C0` | Stop/clear linear motion |
| `0x80031D00` | Find nearest opponent controller |
| `0x80031EF0` | Face opponent |
| `0x8002FE54` | Select animation `(table,index)` |
| `0x800304C0` | Advance animation |
| `0x8004CF3C` | Fighter strike dispatch |
| `0x8002BA04` | Collision/damage/reaction core |
| `0x80028794` | Process sleep |
| `0x800328FC` | Exit action / restore control |
| `0x8004AA4C` | Scheduler context-transfer shim using table `0x800A1050` |
| `0x8004AB84` | Complete ice-projectile action root |
| `0x80030974` | Animation token-`0x0B` secondary-resource actor handler |
| `0x80031208` | Facing-aware actor-relative XY adjustment |
| `0x8004CBC4` | Projectile child-process bridge; binds staged secondary actor into a new child controller/process |
| `0x8004CC50` | Generic projectile flight/collision loop |
| `0x8004CE6C` | Projectile strike-record resolver |
| `0x800BF308` | Special-action lock; native action roots set it |

`0x8004B82C` is the ice-projectile flight callback. `0x8004CC14` is projectile setup that writes a projectile actor's `+0x14` and initializes projectile animation timing through `0x80031724`. Neither is the player propulsion helper. The older recommendation to use `0x8004CC14` for player movement is **Rejected / failed**.

### Projectile secondary-actor staging

The stock Zap/Ice path uses two controller fields that alias the same secondary actor at the projectile handoff but serve different lifecycle roles:

- animation token `0x0B -> 0x80030974 -> 0x80034510` creates a resource-backed actor and temporarily installs it at current controller `+0x6E0`;
- `0x80030974` stores that actor at `+0x714`, restores the owner to `+0x6E0`, then copies `+0x714 -> +0x648`;
- stock straight-Ice placement at `0x8004AFF8` passes `+0x648` to `0x80031208`;
- the same action later uses `+0x714` as the temporary current actor for animation;
- `0x8004CBC4` gives parent `+0x714` to child controller `+0x6E0`, tags the actor `0x700`, and clears parent `+0x648`.

Therefore `+0x648` is the stable secondary-actor working/staging pointer in this setup, while `+0x714` is the active/transfer pointer and may be temporarily repurposed before being restored. The v71 postmortem statically rejects the hypothesis that the stock `0x80031208` call positions a different helper actor from the one handed to the projectile child.

### Projectile flight callback and velocity seam

The complete v75 host transaction has three independent actors/process lifetimes. The parent `0x8004AB84` saves owner `+0x6E4/+0x714`, temporarily sets `+0x714` to the **value loaded from** `0x80291C10` (file-`0x87` resource base), `+0x6E4` to offset `0xF88`, and `+0x718` to `6`, and starts class-`0x100` companion and tint processes. `0x8002830C` copies this helper context to its child. Helper `0x80060A3C` uses script `resource+0xFA0` to construct a **new primary and mirror actor**; it allocates texture slot `0x200..0x2FF` and the stock Ice palette, inserts both actors, advances the primary through `0x800304C0`, and copies its body to the mirror with mirror `+0xFA=0`. It removes both through `0x80024B00`, sleeps two ticks, releases the texture through `0x8001C424`, and exits. Its traced cleanup does **not** release the acquired palette handle. `0x8004AB0C` calls the blue screen tint and exits without creating an actor. The parent restores its saved `+0x714` during its sleep. These helper actors are not the subsequently created projectile.

The initial slot-`0x24` runner stops at file-`0x87 +0xDB4` **before** the projectile token. Following the companion sleep, parent advance `0x8004AEDC` consumes token `+0xDB8` and operand `+0xDBC`, creating the projectile through `0x80030974 -> 0x80034510 -> 0x800281A0/0x80028128`. The token sets `+0x714=+0x648` to the new actor, gives it owner `+0x98`, render record `+0x7C`, fixed texture slot `+0x9C=0x24`, stock Ice palette selector `+0x9E`, owner position and flags, and inserts it at `0x80030AC8`. The parent places `+0x648` with native `0x80031208(+5,+38)`. **On the ordinary straight branch (`0x80111F98=0`), `0x8004B020` invokes `0x8004B584` and `0x8004B028` jumps over the proof wrapper at `0x8004B040`: the wrapper does not bind the normal v75 rocket.** `0x8004B584` temporarily makes `+0x714` current at `+0x6E0` and runs stock `0x800304C0` at `0x8004B5A0`, consuming the next Ice entry `+0xDC4`; then it restores the owner, checks strike, and normally hands `+0x714` to class-`0x700` child through `0x8004CBC4` (which clears parent `+0x648`). Other mode/contact branches have separate behavior.

The straight child `0x8004B82C` reads `file-0x87 +0xFD0 = +0xD90`, sets `+0x6E4` to the **rocket-loop cursor**, calls `0x8004CC14` once to set facing velocity and the `0x80031724` rate (`+0x6A6=3`, `+0x6A8=1`), and v75's later wrapper sets initial velocity `0x46666` and child callback `+0x70C`. The generic `0x8004CC50` loop sleeps one tick; `0x8003174C` first consumes the countdown and then calls `0x800304C0` on `+0xD90`, binding the genuine rocket **after the earlier Ice frame has been published**. The callback changes velocity, not image or palette. This is the observed late, well-formed v75 rocket's actual path. The parent wrapper at `0x8009A210` is reachable from the nonzero-mode branch, so results from the normal straight shot cannot validate its palette store or frame transaction.

`0x8001BDA0` stores actor `+0x74` (entry), constructs `+0x7C`'s image pointer, dimensions, facing and anchors from `+0x98`, and with `+0x8C bit 0x40` set increments `+0xFA` to request a texture decode. It refreshes `+0x68/+0x80/+0x6A/+0x6C/+0x6E/+0x70` from texture slot `+0x9C` and palette selector `+0x9E`. Constructor `0x800281A0` calls it before the token has finalized slot/selector/owner flags, so its first call is not a complete ready-to-render transaction. `0x800185B8` later consumes `+0xFA`, decodes record `+0x7C` with `0x8000322C`, and queues slot-`0x24` upload through `0x8001D6EC`; the frame scheduler drains the queue with `0x8001D7F0`. `0x80024650` links the actor into the active **movement and render** list sorted by `+0x5C/+0x30`; it neither builds the record nor uploads pixels. Both the Ice entry `+0x34A58` and rocket entry `+0x4E6E4` have a zero preceding descriptor word. On the `+0x8C bit 0x40` path, a same-entry bind and a changed-entry bind with that zero word both increment `+0xFA` and use `+0x9C`; the earlier claim that same-shape binding skips a necessary rocket rebuild is false for these entries.

In v83 the raw pre-insertion `0x8001BDA0` changes actor `+0x74` but leaves controller `+0x6E4` on the Ice script, so `0x8004B5A0` replaces that early bind with Ice. v84 redirects `+0x6E4` to `+0xD90` and advances the rocket before insertion, but also forces selector zero. v88 repeats the early rocket descriptor/cursor advance while preserving the correct dynamic ROCKET_P selector and still shows one frame of corrupted Sektor-like texture. Therefore descriptor/cursor state alone is not enough to guarantee first-published pixel data. The render path makes the distinction explicit: `0x8001BDA0/0x800304C0` marks actor `+0xFA` dirty, while the active pass at `0x800185B8` later decodes `+0x7C`, queues the texture-slot upload through `0x8001D6EC`, and only the separate queue drain commits it. v89 **Runtime-confirms** pre-publication texture-slot readiness as the missing seam: native synchronous `0x8001BF70` prepares finalized slot `+0x9C` before stock list insertion, `0x8001BDA0` refreshes the actor fields, and the user observes immediate correct rocket presentation with no one-frame corrupted Sektor. This establishes that actor descriptor/palette correctness is insufficient until the slot's pixel data is resident before publication.

Palette selection is a distinct resource transaction: token `0x80030974` calls `0x8001C528(0x800B1A24,0x100,0)` and stores the returned **handle minus `0x80`** at actor `+0x9E`. The player type-4 constructor instead acquires its source via `0x800B13D0[type]`: v75 file-`0x87 +0x4584C` (table entry `+0x45848`) contains the resident Sektor colors, but its runtime selector is dynamically allocated, ordinarily in `0xC0..0x1BF`. Selector **zero** maps to handle `0x80`; it does not mean “the owner's Sektor palette.” `0x8001BDA0` resolves active `+0x80` through `0x80290A02 + selector*8`; render upload uses `0x802E73E0 + selector*4`. Matching `+0x80` to selector zero alone preserves the wrong palette source. `0x8001C64C` releases an explicitly owned palette handle when called; neither the traced companion cleanup nor the normal projectile `0x8004CDF8` calls it. The exact contents of slot zero in the runtime captures, and an end-to-end per-shot palette release, are unverified.

**Static-confirmed cleanup split:** `0x8004CC50` calls `0x8004CDF8` for offscreen/lifetime exit; this removes the projectile actor and terminates the child process. On normal loop return, the Ice child switches scheduler callback to `0x8004BB64`. Separately, the parent finishes seven postlaunch animation advances and six sleeps, calls `0x8004B524` to clear `0x800BF308`, then `0x800328FC`. The companion helper removes its own pair of actors; tint process exits on its own. New donor actions must model each termination path explicitly. The full donor/host map and evidence limits are in [MKT adapter primitives](MKT-Adapter-Primitives).

`0x80031394` is **not a proven safe drop-in `match_ani_points`** at this seam. Besides copying owner position, its child `+0x64` branch can flip facing through `0x8003188C`; its other branch dereferences child render record `+0x7C` and uses anchor offsets. v78 called it on the staged Ice actor before the genuine rocket first descriptor and hard-hung. The exact failing precondition or register state is unresolved, so a generic origin adapter must first establish the actor/descriptor state it requires.

**Static-confirmed.** The generic projectile flight loop at `0x8004CC50` provides a reusable per-tick callback seam:

```text
loop entry:
    child +0x680 = child +0x70C

each flight iteration:
    sleep 1
    target animation/update work
    offscreen/lifetime checks
    if child +0x680 != 0:
        call child +0x680
    resolve strike record
    run projectile strike/contact path
```

For the stock Ice/Sektor proof actor, horizontal projectile velocity is actor `+0x14`. `0x8004CC14(actor, magnitude, rate)` is the one-time facing-aware setup helper used by the stock path and also initializes animation timing through `0x80031724`. The flight loop itself does not rewrite actor `+0x14` between callback invocations. A translated per-tick acceleration callback can therefore mutate only actor `+0x14` while preserving the stock lifecycle and animation-rate state.

This distinction explains the v71 failure mode: repeatedly calling `0x8004CC14` from the tick callback also reinitialized animation timing every tick. Direct per-tick `+0x14` mutation is the narrower target operation for the current acceleration proof.

### Projectile local-position units

`0x80031208` consumes signed local whole-coordinate offsets. On the normal freshly-created projectile path (`actor +0xDC == 0`), it mirrors local X for actor flip, rotates vector `(x,y,0)` through the actor-local orientation, and adds the resulting integer components to actor world position `+0x2C/+0x30/+0x34` after `<< 8`. Target actor positions are therefore 8-fractional-bit fixed-point while this helper's placement arguments are whole local units. Its matrix normalization is unity; there is no additional target scale factor.

For the current Sektor straight-missile case, the donor's already-N64-scaled retail displacement is definitively semantic `X=+5, Y=+38`: MKT source `multi_adjust_xy` applies its second argument to `oxpos` and third to `oypos`, and retail `make_rocket` passes `a1=5,a2=38` to the same operation. The X/Y-swap hypothesis is therefore **Rejected / failed**.

Those values map directly to the target helper's **offset arguments** `(+5,+38)`, with facing remaining the helper's responsibility. However, complete visible spawn equivalence also depends on the projectile's position **before** that adjustment. MKT performs `setup_proj_obj -> get_proj_obj_m -> match_ani_points(owner, projectile)` before applying the offset, while the current target proof inherits stock Ice secondary-actor creation/alignment. Equivalence of those pre-adjust base origins is **Pending** and is the next relevant placement seam; v72 proves stable mirrored offset application, not full donor-equivalent origin setup.

### Projectile velocity integration

**Static-confirmed.** `0x80017F80` is the actor update/integration loop used by the gameplay main loop. For a normal projectile with actor `+0xDC == 0`, it reads local velocity fields `+0x14/+0x18`, arithmetic-shifts them by 8, rotates the resulting local vector through actor orientation, and adds three times the transformed integer components into fixed8 world position `+0x2C/+0x30/+0x34`.

Therefore, at neutral orientation:

```text
delta_world_x_per_actor_update =
    3 * (actor_xvel >> 8) / 256
```

in world-coordinate units. The low eight velocity bits do not contribute to that update.

The gameplay loop invokes the actor integrator at `0x80014258` and gates the next iteration on the retrace/tick counter at `0x802FCD44`; the resulting ordinary rendering/movement cadence is approximately 30 Hz. This is distinct from MKT's 16.16 `oxpos += oxvel` motion at nominal 60 Hz. The donor-to-target projectile adapter must therefore translate both **numeric velocity units** and **update cadence**, not merely copy MKT `oxvel.pos` values into target actor `+0x14`.

The exact Sektor resampling policy is owned by [MKT adapter primitives](MKT-Adapter-Primitives). v73 Runtime-confirms that direct per-tick writes to `+0x14` are stable, but its raw donor constants are not the final calibrated translation.

The current process/controller pointer is at effective address `0x802ECE20`, not `0x802FCE20`.

Function-level semantics are indexed in [Function registry](Function-Registry); this page owns how the helpers compose into the host action lifecycle.

## Projectile actor/process host ABI

The v63-v70 Sektor missile work and follow-up static trace expose a target-native projectile split that should be reused by donor adapters rather than treating Ice Blast as one monolithic move.

**Static-confirmed target composition:**

```text
animation token 0x0B
-> 0x80030974
-> 0x80034510
-> 0x800281A0 -> 0x80028128   ; resource-backed secondary actor
-> stage actor in controller +0x714/+0x648
-> 0x80024650                  ; insert actor

0x80031208(actor, dx, dy)      ; facing-aware relative placement

0x8004CBC4(callback)
-> 0x8002830C(class 0x700, callback)
-> copy parent/opponent context
-> child +0x6E0 = parent staged actor +0x714
-> tag/clear staging state
```

This establishes distinct host primitives for **resource actor creation**, **relative placement**, and **child projectile process creation**. The exact function meanings remain indexed in [Function registry](Function-Registry); donor-side semantics and the reusable adapter vocabulary remain in [MKT adapter primitives](MKT-Adapter-Primitives).

The projectile collision/strike path is likewise separate from Ice freeze presentation: `0x8004CC50` drives the generic projectile loop, `0x8004CE6C` resolves a fighter-local strike record from the supplied selector, and `0x8004CF3C -> 0x8002BA04` reaches the normal target strike/collision core. A donor strike index is still **not** portable numerically.

### Resolved player animation cursor

The current controller/process animation cursor is `+0x6E4`. v69 is **Runtime-confirmed** for one narrow use: after the stock special helper completes, temporarily redirecting `+0x6E4` to the imported chest script, advancing once through `0x800304C0`, and restoring the cursor displays the genuine chest-open frame on the player without hanging.

That runtime result proves the host cursor/update mechanism only. It does not make a one-frame post-helper injection the final donor-animation runner.


## Installer, scheduler, and context-transfer semantics

`0x80032CD4` installs a top-level special-action callback. In the observed installed context, the callback begins with `$ra` equal to the callback entry. A normal `jr ra` therefore re-enters the callback instead of returning to an ordinary caller.

`0x8004AA4C` is not a generic action initializer. It transfers scheduler context according to selector table `0x800A1050`. Stock selectors `0..2` are defined. The stable Reverse Elbow v6 proof used a deliberately added selector-3 bridge as a **proof-specific controlled extension**; that does not make selector 3 a stock ABI entry or a production allocation.

A native special action also needs the target action-lock/cleanup conventions. The successful host-side proof set `0x800BF308`, kept its loops bounded, and exited through native scheduler/control restoration.

## Callback lifetime and cleanup rules

These are durable host-side safety constraints:

- an installed top-level action callback must not simply return normally;
- every movement/contact wait loop must be bounded;
- action exit must transfer through the native scheduler/cleanup path or an equivalently proven target-native path;
- the native special-action lock must be established/preserved where the action path requires it;
- interruption/contact branches are lifecycle paths and must reach cleanup, not just switch animation;
- one observed state byte is not enough to prove an action is still active after interruption.

These rules come from both successful and failed bounded proofs and are applicable to later donor-adapter work regardless of the specific move choreography.

## Durable Reverse Elbow host-side findings

The Reverse Elbow experiments are useful here only for what they established about MKMSZ's host action system.

| Finding | Evidence / implication |
|---|---|
| Early movement interpretation used projectile setup as propulsion | **Rejected / failed.** `0x8004CC14` is projectile setup; `0x8002B1EC` is the player velocity helper. |
| Experimental victim callback could hard-hang on contact | **Rejected / failed.** Victim/contact work must not be added before its callback/lifetime semantics are understood. |
| v3 hung immediately with or without an enemy | **Rejected / failed.** Later analysis explains this as installed-callback `jr ra` self-reentry. |
| v5 omitted native special lock `0x800BF308` | **Rejected / failed** as a complete lifecycle model; omission is a strong host-side hang risk. |
| v6 used selector-3 bridge + lock + player velocity + bounded loops + native restore | **Runtime-confirmed** stable lifecycle baseline; repeatable without whole-game hang on the tested route. |
| v7 added strike `0x14` and a Y-distance gate | The Y gate behaved as intended against a jumping enemy; no abnormal jumping-enemy contact was observed on that bounded test. |
| v8 attempted velocity `0xD0000`, locomotion index `controller+0x6E6`, per-tick reapply, forced-X crossover `+0x3800`, and expanded diagnostics | **Not confirmed as an improvement.** Runtime testing still showed slow movement/no pass-through; attacks could cancel forward motion while the displayed `L 1` state stayed unchanged; expanded HUD diagnostics were absent. These parameters are preserved as failed-proof reproduction data, not accepted movement values. |

The durable conclusion is the **v6 lifecycle model**, not the v8 movement behavior. Direct player-velocity measurement remains the clean way to separate movement calibration from pass-through, victim-hold, and strike behavior.

The old forced-X crossover attempt is not a reusable host primitive and is not accepted donor behavior. Donor-side pass-through/no-repel semantics are documented in [MKT adapter primitives](MKT-Adapter-Primitives).

## Teleport-uppercut host findings (2026-11-07)

These host facts came out of the Sektor teleport proof line, v01–v08 ([proof history](Sektor-Takeover-Proof-History#teleport-uppercut-proof-line-v01v08-2026-11-07)). Each is labelled. "Runtime-confirmed" means the user observed it on bounded routes with the named proof.

| Finding | Evidence |
|---|---|
| **Uncancellable special.** `0x80049F90` (native special begin) stops the actor and faces the opponent. It sets actor `+0x64 \|= 4` and ctrl `+0x6BE \|= 0x10`, and swaps the player input map `0x802E7DFC` to the busy map `0x8009F988` via `0x8002B05C`. The normal map `0x8009F9E8` comes back through the exit chain. Setting only the lock `0x800BF308` leaves the move cancellable by every button and special. | Static-confirmed; **Runtime-confirmed** in v06 (v05 negative control). |
| **Descriptor selector and condition.** Selector 0 refuses an airborne start (ctrl `+0x6B2` or `+0x6B0` set); selector 1 refuses only when `+0x6BE & 0x1C`. A condition function returns `0x8000` (accept) or `0x4000` (reject); the parser `0x8004A0E0` stops on `0x4000`. A condition that rejects up front prevents the "airborne start with no target falls as if hit" failure. | Static-confirmed; Runtime-confirmed in v05/v06. |
| **Strike record pointer must be KSEG0.** `0x8002BADC` refuses records whose top nibble is not `8` (check at `0x8002BB24`), so a KSEG1 payload record never hits. A copy on the stack works. | Static-confirmed; Runtime-confirmed in v02. |
| **Strike record fields.** The record is 16 bytes: box `x, y, w, h`, then `+0x08` reaction (high byte) and aux. `+0x0A` holds damage (high byte) and chip damage (low byte, block path `0x8002DD5C`), and `+0x0E/+0x0F` is a trailer. Player attacks pick records through `0x8002E978` with the per-type table `0x800AF340`. Stock uppercut: animation slot `0x0B`, selector 8, record `0030 FFEE 002A 003B 0802 2409 0001 0E02`, reaction `0x08` → victim routine `0x800507D0` (reaction table `0x800A1190`, block table `0x800A1290`). Reactions `0x04` and `0x05` are sweep and crouch-punch. | Static-confirmed; reaction `0x08` Runtime-confirmed as an uppercut in v04+. |
| **Airborne counter keeps a custom air action alive.** The per-tick controller check `0x80024BA8` installs the stock fall routine `0x80025230`, replacing the running callback, when no floor region (`0x80025ED4`) or attach object matches and the ctrl `+0x6B0` word (attach flag + airborne counter `+0x6B2`) is zero. The stock jump increments `+0x6B2` every air tick (`0x80032308`). A custom air arc must do the same and clear it on landing and before `0x800328FC`, because `0x8002B690` makes the exit play the airborne fall `0x80053D28` while it is set. | Static-confirmed; **Runtime-confirmed** in v07 (v03–v06 negative controls). |
| **Corner pushback.** Uppercut flight callback `0x80052E88` → `0x80052700(1)`: if the victim is within `0x82` (`0x104` for type `0xB`) of a wall in the knock direction (`0x80052788` → `0x80034C8C`) and victim `+0x6CC ≥ 1`, it installs `0x80052EA8` on the attacker (victim `+0x640`). That routine is a backward hop-fall when airborne and a slide when grounded. Placing the attacker on the wall side of the victim avoids it. | Static-confirmed; trigger Runtime-observed in v07, avoidance Runtime-confirmed in v08. |
| **Walls.** These are boxes at `*(0x802E729C)`: count `0x802C0D58`, stride `0x3C`, active byte `0x800C2458[i]`, with x/y/z centre and size fields. `0x80034C8C(actor, &left, &right)` returns the distance from the actor's x to the nearest wall edge on each side, in whole world units (default 100000). Wall collision `0x80025498` tests the actor's **centre point** only. | Static-confirmed. |
| **Relative placement units.** `0x80031208(actor, dx, dy)` takes whole world units and negates `dx` when the actor is flipped (`+0x8C & 0x10`). A path actor's (`+0xDC ≠ 0`) offset becomes a path-parameter step; otherwise it is rotated by yaw and added as `<<8`. `0x8003188C` toggles facing. | Static-confirmed; used Runtime-confirmed in v08. |
| **Integrator and gravity.** Engine physics `0x80024F3C` adds `grav << 1` to velocity (or `>> 1` with `+0x8C & 0x800`) unless the actor is attached. The integrator `0x80018080` adds `(v >> 8) + (v >> 7)`, snaps to the ground, and applies a zero-gravity ground stick unless `+0xF0` is set. Animation advance `0x800304C0` clears `+0xF0` on entry. An adapter that adds gravity in its own loop doubles it. | Static-confirmed; Runtime-confirmed in v02/v06. |
| **Visibility.** Hiding through actor `+0x64` bit `0x20` left Sektor invisible in Wind (v01). Sink/emerge instead use descriptor-only aliases plus a transparent frame. Actors flagged `+0x8C & 0x2000` copy the player every frame but are **not** the drop shadow; hiding them had no visible effect. The drop-shadow renderer is still unlocated. | Runtime-observed v01/v05; shadow: Pending. |
| **Camera width.** On ordinary stages the camera depth (`0x802C1BB4`) is `0x200` and F (`0x8009A8E8`) is `0x100`, so the visible ground width is 640 world units. The off-screen test is `0x80035260`, with projection `0x80024754`. | Static-confirmed. |

## Straight rocket host findings (2026-11-09)

These come from the Sektor rocket proofs v20–v41 ([proof history](Sektor-Takeover-Proof-History#straight-rocket-r2-v30v41-and-the-throw-sounds)). "Runtime-confirmed" means user-observed on bounded routes with the named proof.

| Finding | Evidence |
|---|---|
| **Re-hosting by lifting.** A stock routine copied into the payload with its internal `j`/`jal` retargeted (`fighter_import.lifter`), each behaviour change a declared word patch checked against the stock word, leaves the stock routine untouched for every other user. The rocket is the lifted Ice callback `0x80049C34`, root `0x8004AB84..0x8004B1D0` (transfer selector 4), straight helper `0x8004B584..0x8004B71C` and hit child `0x8004BB64..0x8004BD28`. | Runtime-confirmed v20–v41. |
| **Process creation.** `0x8002830C(id, entry)` takes a controller from the free list `0x80111DC8` (64 controllers of `0x720` bytes; returns 0 when none is left; stock callers do not check), links it **after the current process** (so it runs later in the same scheduler pass), and copies the parent's `+0x6E0`, `+0x6E4` and `+0x6F4..+0x718`. It returns the new controller, so the caller can overwrite those fields before the child first runs. The entry starts with `sp = controller + 0x628`; the context switch `0x8007CAF8` saves `ra`, `sp`, `fp`, `gp` and `s0..s7`. | Static-confirmed; Runtime-confirmed v35–v41 (effect processes). |
| **Objects.** `0x800245A4` takes an object from the free list `0x802D0E34` (79 objects of `0x118` bytes) and zeroes it. | Static-confirmed. |
| **Reaction table entry `0x23`.** In the reaction table `0x800A1190`, entry `0x23` is stock `0x8004E0C0`, an endless one-tick sleep that no strike table uses, so it can carry an imported reaction. The Fire spiked-rod trap stumble `0x80051280` (hit voice, preamble `0x80053028` with airborne handler `0x800533C8`, an 8-tick hit pause at `0x80051318`, push `±0x56666`, stumble phase slot `0x20` at 6 ticks/frame, exit) matches MKT's rocket stumble; a lifted copy without the pause runs fine from KSEG1. | Static-confirmed; Runtime-confirmed v34 (with pause) and v35–v41 (without). |
| **Strike pointer per selector.** Player (type 4) projectile records come from `0x800AF484[selector]` through `0x8004CE6C`. Repointing selector `0x13` to a payload record (through its KSEG0 alias) changes only the straight projectile; its stock record `0x800AF634` is shared with type 2. | Runtime-confirmed v31. |
| **Ice visuals are separate processes.** The root at launch and the hit child at contact each start a helper pair (`0x80060A3C`: a resource actor plus its mirror, the blue "ghosts") and a blue tint (`0x8004AB0C` / `0x8004AB48`) through `0x8002830C`. Each start may be removed; the root's tint start must be replaced rather than skipped, because three stores through its result (`0x8004AEBC..C4`) would otherwise land in the player's controller. | Runtime-confirmed v35 (hit) and v40 (launch). |

## Effect actors (2026-11-09)

**Static-confirmed model; Runtime-confirmed in Sektor rocket proofs v39–v41 (smoke puffs and explosion).** A stationary animated effect is its own class-`0x100` process, modelled on the stock Ice helper `0x80060A3C` without its mirror actor (`fighter_import.effects`):

1. take a texture slot `0x8001C2B4(w, h)` sized for the largest frame (`-1`: exit; see [texture-slot record](Data-Structures-and-Encodings#dynamic-gameplay-texture-slot-record));
2. bind the palette `0x8001C528(file base + record + 4, 0x100, 0)`, cached by address and reference-counted, never released (as the stock helper). The bind copies colours from the pointer it is given (`0x8001C6D0`), so it must point **past** the record's count word, as the pickup manager's `+0x28 + 4` and the rocket's palette do. v35–v42 passed the record start, which shifted every effect colour by two entries (corrected in v43);
3. construct the actor `0x800281A0(script pointer, 0, file base, 1)`. Set `+0x9C` slot, `+0x9E` palette − `0x80`, position `+0x2C/+0x30/+0x34` and rotation `+0xAC/+0xAE/+0xB0`; set priority `+0x5C` and sub-layer `+0xEC` (`0xFFFF` = in front, as the stock helper; source `+0xEC + 1` = behind). Also `+0x64 = 0x2002`, `+0xD8 = 0x6C`, controller `+0x6B4 = 0xE000`, all as the stock helper. An optional local offset goes through `0x80031208` on the new actor (its rotation is the source's). Set `+0x8C = 0x40` last, so each bind requests a decode;
4. insert it in `0x80111C98` (`0x80024650`), then each frame `0x800304C0` and sleep N until the script word is `0`;
5. remove it (`0x80024B00`), sleep 2, release the slot (`0x8001C424`), exit (`0x80028564`).

The spawner (`effects.emit_spawn`) writes position, rotation, layer and the descriptor into the new controller (`+0x6F4..+0x70C`) right after `0x8002830C` returns, so nothing is read from the source later, and refuses while either free list holds fewer than the effect's reserve. The frame data must follow the [preceding-word rule](Data-Structures-and-Encodings#frame-descriptor-and-the-preceding-word).

Open: a fresh slot's render mode comes from `0x8009A5F0` at allocation time (reset to 0 every frame; the stock helper sets 1 first), so effects currently draw with alpha `0x80`. One process per puff is costly against the 64-controller pool.

## Heat-seeking rocket and Double Missile host findings (2026-11-09)

From Sektor proofs v42–v46 ([proof history](Sektor-Takeover-Proof-History#heat-seeking-rocket-r3-command-fixes-and-the-double-missile-v42v46)).

| Finding | Evidence |
|---|---|
| **One projectile at a time is stock.** The Ice root `0x8004AB84` starts with `0x80028510(0x700, 0xFFFF)` and exits through `0x800328FC` while a class-`0x700` process (a live projectile child) exists. Every command routed through the lifted root inherits it. | Static-confirmed; consistent with v46 runtime use. |
| **Enemy scan.** `0x80028510(class, mask)` returns the first process other than the current one with `+0x6D8 & mask == class`. Ordinary enemies are classes 2–4 (spawn slots `0x71..0x73`); health is `+0x654` (zero once dead, as the strike's victim scan checks). `0x80031D00` (nearest opponent) only scans classes 2 and 3 and does not check health. | Static-confirmed; Runtime-confirmed as the homing target picker (v45). |
| **Last-opponent link goes stale.** Controller `+0x640` (copied to projectile children by `0x8004CBC4`) still names an enemy after it dies, while its body falls. Do not use it to choose a live target. | Runtime-observed (v44 video). |
| **Special-record conditions can be wrapped.** A record's condition (`+0x08`) may be a payload routine that calls the stock condition with the arguments unchanged, then adds a check and returns `0x8000` / `0x4000`; a refusal lets the button do its normal attack. | Runtime-confirmed (teleport v08, homing rocket v45). |
| **Second projectile from one launch.** Jumping back into the lifted Ice root at its mode-0 offset setup (`0x8004AD40`) after the flight child is created (`0x8004B0E8`), with the parent's script cursor rewound to the creation token, creates a second, independent projectile through the whole stock creation path. The offset globals `0x80111DB8`/`0x802E7E08` must be re-initialised (the staging overwrites them), which `0x8004AD40` does. | Runtime-confirmed (v46). |
| **Projectile exit from a callback.** `0x8004CDF8(actor)` (the flight loop's own exit) may be called from the loop's per-tick callback to end the projectile; it does not return. | Implementation/CI-confirmed (v43–v46); its runtime path is the rare proximity miss. |

Sektor proof special table (proof-only): LP `0xB1B0C` `B,B,F + LP` Double Missile (was Ice Clone), LP `0xB1B38` `F,F + LP` straight rocket (was `D,F + LP` Ice Blast), LK `0xB1B68` `F,F + LK` teleport (was down Ice), HP `0xB1C80` `F,D,B + HP` heat-seeking rocket (was Freeze on Contact). From Sektor builder v54 (R4), the records' conditions are `tier_straight` (straight), `tier_double` and `tier_homing` (homing, followed by the target picker); the teleport keeps the stock LK condition. The HK table is empty, so Directional Ice up is gone ([R4](Sektor-Takeover-Proof-History#r4-gameplay-and-the-rope-companion-sektor-builds-v54v58-composition-proofs-v05v09)).

| Finding | Evidence |
|---|---|
| **Read a slot's tier from its gate.** The power-order shuffle rewrites only the immediate of each `slti v0,v0,N` tier gate, so a payload condition can compare the evaluator's tier with the halfword at gate + 2 at run time. | Implementation/CI-confirmed (model sweep); Runtime-confirmed bounded in Sektor composition v05/v08. |
| **Keep the rope companion.** Stage overlay code assumes the token-16 companion exists while the player hangs from a rope (Earth `0x802F05F4` writes through controller `+0x650` unchecked). An imported fighter must keep token 16 and give the companion a frame that fits the small slot at controller `+0x6E8`. | Runtime-confirmed: v06/v07 hang, v08 fix. |


## Throw and teleport additions (2026-11-09)

| Finding | Evidence |
|---|---|
| **Player throw `0x8005BC8C`.** At the grab it plays player voice category 11 (`0x80064B00(0x0B, ...)` at `0x8005BCD4`; category 11's other callers `0x8003D048` and `0x80040654` are grab paths too). It resolves the enemy's primary slot `0x26` and selects attacker slot `0x23`. It clears caster then victim animation attachments (`0x80034578` at `0x8005BD58` and `0x8005BDC8`), restores the attacker and prepares the victim wait through `0x8005BB84` (`0x8005BDF8`). The caller drives paired poses via `0x800318E4`. The existing throw-sound hooks run at the voice, victim attachment cleanup and hold setup. See [air throws](Fighter-Recompiler-Components#air-throws). | Static-confirmed; sound hook sites Runtime-confirmed v41. |
| **Target floor can be unusable.** The floor check `0x80024BA8` stores `+0x6B4 = 0x7FBC00` ("no floor below") when it finds no floor region, e.g. while a fighter flies high. Placement code that reads another fighter's `+0x6B4` must reject that value. The teleport falls back to Sektor's own floor, then to the target's height. | Static-confirmed; Runtime-confirmed v40. |
| **Place on a real floor, not on another fighter's height.** A falling fighter can be read in the frame it has passed below its floor, before its own landing snap, while its `+0x6B4` still holds the airborne `0x7D0000`. An actor placed at that height is below the floor; `0x80024BA8` then finds no floor and installs the walk-off fall. The teleport probes the stock floor regions ([format](Data-Structures-and-Encodings#stock-floor-regions)) at the reappear spot and snaps onto the floor nearest the placement height (within `0x40` units). | Static-confirmed; reproduced from save states; fix Runtime-confirmed in Sektor composition v04 ([history](Sektor-Takeover-Proof-History#production-composition-sektor-builds-v50v53-composition-proofs-v01v04)). |

## Cryo Overdrive: imported fighters' passive freeze power (2026-12-08)

**Owner decision (2026-12-08):** every imported (non-Sub-Zero) fighter always has Cryo Overdrive. It is not a Power Up, not a pickup when "Powers as pickups" is on, and has no XP tier. Sub-Zero builds do not get it. Code: `fighter_import/cryo_overdrive.py`, composed by `fighter_extensions.link` into every fighter payload (randomizer on and off).

**Behaviour (proofs v01–v04, Runtime-confirmed bounded by the owner: Reptile, Smoke, Rayden, randomizer off).**

- **Command:** hold Block, then Forward, Forward, Run, with a full Ice meter (player controller `+0x656 = 0xA6`). The meter drains to 0 and the mana pickup sound (`0x3B`) plays.
- **Duration:** 7 seconds of running game time (420 VIs). Pause does not count.
- **Effect:** every hit the player lands, normals and specials alike, deals 0 damage and takes strike reaction `0x2C`. That is the freeze reaction that Ice Blast uses (`0x800A1190[0x2C] = 0x80055800`). Hits on the player are unchanged.
- **Look:** the player pulses through saturated blues (six keys, five steps each) and never returns to the neutral colours until the power ends. Then lighting and the neutral vertex colours (`0x80`) come back.
- **Why it matters:** a frozen Shinnok runs the amulet window. The window check `0x800490CC` runs only inside the freeze reaction `0x80055800`, for type `0x1D`. It lasts 120–160 ticks (`0x800A103C`) and needs `|dx| < 0x6E00`, input bit `0x0002` and the player grounded. Polar Blast (`0x8004C618`) and Freeze on Contact (`0x80059EE8`) skip types `0x1D`/`0x0C`. With Cryo Overdrive, an imported fighter without Ice Blast can take the amulet. Static-confirmed; the Shinnok route itself is runtime Pending.

**Mechanism (production).**

- **Hit seam `0x8002DF10`** (ROM `0x2EB10`), in the strike core `0x8002BADC`. Stock is `lhu v0, 8(t3)`, which reads the strike record's reaction halfword, followed by `srl v0, v0, 8`. It becomes a `jal` to the payload's `cryo_hit`, which recomputes the reaction byte. While the power is active and the victim (`fp`) is not the player, `cryo_hit` returns `0x2C` instead and zeroes the core's damage halfword `sp+0x36` (set at `0x8002DE44`). It uses only `v0`, `t8` and `t9`.
  - This is one step before the proofs' seam at `0x8002DF28`, so it composes with Toasty, which owns that `jal`.
  - The seam is gated. Randomizer off uses a stub-cave load gate. Randomizer on uses a fixed-loader trampoline whose stock path replays `lhu`/`srl` until the fighter file has been relocated.
- **Run press slot `0x800A0434`:** a private parser table (`0x8004A0E0`) whose first record is mask `0x000C` (Block + Run), window `0x3C`, tokens F,F. Its condition does the work and always returns `0x4000`, so nothing transfers.
  - Smoke's Invisibility is also a Block + Run command. It becomes the table's second record (`commands.run_with_block_record`), replacing his own table.
- **Timer:** a process (class `0x6D`) adds each tick's VI delta from the audio frame counter `0x800A7F60`. A gap of 16 VIs or more (Pause) adds 0.
  - The power is on only while time is left and the last tick is under 16 VIs old, so a killed process cannot leave it on.
  - The state lives in the payload and resets on every payload load.

Integrated in production: Implementation/CI-confirmed. Runtime Pending for the new seam and its randomizer-on composition. The production proof ROMs `cryo-passive` v01 were never tested; on 2026-12-10 the owner declared them obsolete, because later work was built on top of them. The Shinnok amulet research that led here is closed.

### Earth flying monks, 8 seconds and free specials (proofs v01–v02, 2026-12-09)

**Owner request (2026-12-09):** while Cryo Overdrive is on, any player hit (projectile or normal) kills Earth's flying monks; the power lasts 8 s (was 7); every special costs 0 Ice. **Owner rule (2026-12-10):** keep the vanilla window. Monks die only while appearing or disappearing; Cryo only lets any player hit count in that window. Do not make the game easier.

**Why only Ice Blast worked (Static-confirmed, from the owner's Mupen64Plus save state and the clean ROM).**

- **The monk** is the Earth overlay actor built by `0x802EDF50` (file `0x9C`, ROM `0xD8B90` → VA `0x802ECE30`; VA − ROM = `0x802142A0`), the routine already registered as the Earth custom boss constructor. It installs actor type `0x19` at `+0x78`, controller `+0x6AA` (always "blocking") and health `+0x654 = 0xA6`. Live monk processes have classes `0x50..0x52`.
- **Strike core gate.** When the strike core `0x8002BADC` finds no ordinary victim, on Earth (`0x8009A910 == 3`) it looks up a monk of class `0x50 + idx` only if the strike record equals the player's Ice Blast record (`0x800AF340[actor +0x78] + 0x4C`; compare at `0x8002CBE8`). The blocked path `0x8002DD6C` then takes 1 from the monk's health, with no reaction and no damage.
- **In flight** the flight tick `0x802ED7A4` sees health ≠ `0xA6`, spawns the deflect process `0x802ED364` and resets the health, so the monk is immune.
- **Appearing / disappearing.** The loops at `0x802EE934`, `0x802EE988` and `0x802EEB4C` check the same health word and call the monk death `0x802EDCB8(table, a1, pal1, pal2)`, which never returns (scream `0xCC`, sparkles, XP `0x19`, kill count `0x802F5E38`). So in stock, only an Ice Blast that lands while a monk appears or disappears kills it.

**Proofs** (binary patches on the owner's randomizer-off Reptile ROM, seed `7F253F92861E5A67`, SHA-256 `bb07c825…43078`; builders in the project files `cryo-overdrive/`, not in the repository):

- **Monk gate:** `0x8002CBE4` (`lw v0,0x4C(v0)`) becomes a `jal` to a stub-cave gate at `0x8009A208` (8 words, free in that exact build). While Cryo is active it makes the comparison match any strike record. The `bne` moves down one word.
- **Duration:** the payload's timer constant `0x1A4` → `0x1E0` (480 VIs).
- **Free specials:** each pulse tick pins the Ice meter (`+0x656`) at `0xA6` and counts ticks. At the end the meter gets the stock recharge it would have earned (ticks / 10, max `0xA6`; Mana upgrades not modelled). New code sits in file `0x1B`'s unused tail at `0xA01B2BA0`.
- **v01** also hooked the flight tick at Earth `0x802ED7C8` to call the death with `a1 = 0` while Cryo was active. `MKMSZR_cryo-overdrive_reptile-monks-8s-free-specials_build_v01.z64`, SHA-256 `424a2267…`, CRC `2113D143`/`D01B344F`. The owner ran it: it worked, but the in-flight kill is **Rejected** (owner rule above).
- **v02** = v01 without the flight hook; the Earth overlay is untouched. `…_build_v02.z64`, SHA-256 `2ed7e98f…`, CRC `2E122143`/`89652A53`. **Runtime Pending.**

Not in production yet: `fighter_import/cryo_overdrive.py` still has 7 s, no monk gate and no free specials. Known limit: if the stage changes while the power is on, the meter may stay full.

## Hitlag and cancel engine (Ryu/Wolverine proofs; vanilla Sub-Zero port, 2026-12-08)

**Source.** The owner's Ryu and Wolverine proofs (built outside this repository) add hitlag plus normal-to-normal and normal-to-special cancels. None of that code is in the repositories. In the Ryu v40 ROM (`MKMSZR_ryu-randomizer-off-max-xp_all-stages_proof_v40.z64`, SHA-256 `9e070f79…`) it is a self-contained engine inside fighter file `0x87` (ROM `0x01820000`) at `+0x360E0`: a `0x40D4`-byte code block linked at `0xA01AF420`, with its relocation list after it. The engine is block `[0x2B10,0x40D4)`, marker `HCANV037`; everything before `0x2B10` is Ryu's specials and tables. Static-confirmed.

| Engine entry (block offset) | Host hook | Stock word |
|---|---|---|
| hit wrapper `0x2B10` | strike core `0x8002BADC` calls at `0x8002BA58`, `0x8002BA84` | `0C00AEB7` |
| post-hit `0x2BF4` | `0x8002BAC4` | `8FBF0018` |
| input gate `0x37B0` | `0x800157F8` (+ `0x800157FC` nop) | `1440001C 24020502` |
| matcher wrapper `0x38D8` | `0x8004A128` (`jal 0x80049E60`) | `0C012798` |
| dispatcher wrapper `0x3A6C` | `0x8004A198` (`jal 0x80049D14`) | `0C012745` |

Ryu and Wolverine also remove the close-range normal branches at `0x80029E38`, `0x8002A48C` and `0x8002A4CC`, so close-range normals are off. Ryu-only parts: strike records at block `0x2840/0x2850/0x2860`, a callback at `0x1704`, and the HP special table read through Ryu's fixed-loader word `0xA01B30F0`.

**Vanilla Sub-Zero port (proof v01, 2026-12-08).** Builder `hitlag-cancel/build_subzero_hitlag_cancel.py` (project files): the engine relocated to `0x801AF420` as file `0x1B` at ROM `0xF10000` through the randomizer-off transport (`patches/fighter_only.transport_edits`). Each hook goes through a stub-cave gate that runs stock code until the payload is loaded. The four Ryu-record references are neutralised and the HP table read uses stock `0x800B1028`. Harness: max EXP and XP cap 20000. `MKMSZR_subzero-hitlag-cancel_vanilla-max-xp_proof_v01.z64`, SHA-256 `54d872c7…74e39`, CRC `DF6CD74E`/`DA0986C3`. **Runtime Pending.**

**Open (owner reports on Ryu):** normal-to-special cancels do not work; air attacks clip into the ground; motions with a held direction are dropped. The same code is in the Sub-Zero port, so the same issues are expected there. The latest Ryu (v401) and Wolverine (v151) test ROMs came from the owner's other builder, which has no builder script here.

## Current host-side boundaries

Established:

- descriptor parsing/matching and special-action installation path;
- bounded scheduler sleep/context transfer primitives;
- player velocity/stop/facing helpers;
- animation select/advance helpers and the resolved controller animation cursor at `+0x6E4`;
- resource-backed secondary-actor construction, facing-aware relative actor placement, and projectile child-process binding;
- generic projectile collision/strike resolution path;
- strike dispatch and collision/reaction entry points;
- native action lock and exit/control restoration;
- callback self-reentry hazard and bounded cleanup requirement.

- one complete imported special (Sektor teleport uppercut, proof v08): uncancellable begin, airborne-start descriptor, custom air arc with the airborne counter, stock uppercut strike, wall-aware placement ([findings](#teleport-uppercut-host-findings-2026-11-07)).
- a re-hosted projectile special (Sektor straight rocket, proofs v20–v41): lifted Ice routines, donor art/flight/sounds/strike, an imported reaction, native effect processes ([rocket](#straight-rocket-host-findings-2026-11-09), [effects](#effect-actors-2026-11-09)).

Not established here:

- a production-ready generic donor action runner;
- generic donor velocity-unit conversion;
- a generic no-repel shim;
- arbitrary donor victim-reaction translation;
- donor animation control-token translation;
- a production-ready generic wrapper that composes the identified projectile actor/process primitives with donor callback/state/effect semantics.

Those translation-layer gaps are tracked in [MKT adapter primitives](MKT-Adapter-Primitives).

## Related pages

- [MKT adapter primitives](MKT-Adapter-Primitives) — canonical donor choreography and donor -> MKMSZ semantic translation.
- [MKT to MKMSZ compatibility layer](MKT-to-MKMSZ-Compatibility-Layer) — accepted genuine-port strategy and compatibility contract.
- [Foreign moves and Reptile](Foreign-Moves-and-Reptile) — historical supersession stub for the retired behavioral-recreation page.
- [Function registry](Function-Registry) — flat canonical function semantics.
- [Address and patch-site registry](Address-and-Patch-Site-Registry) — exact guarded patch sites.
- [Memory and allocation map](Memory-and-Allocation-Map) — literal ownership/allocation and proof-vs-production boundaries.
