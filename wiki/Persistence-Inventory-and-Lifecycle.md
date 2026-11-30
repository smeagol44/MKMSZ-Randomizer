# Persistence, inventory, and lifecycle

## Bridge dinosaur reward Inventory crash — root cause and repair (2026-11-30)

**Static-confirmed from four owner save states** (Mupen64Plus `0x00010900`, Smoke composition v20, ROM MD5 `54A562FCAFB7B57F92AE43EAFAFBCA66`): the dinosaur dying, after opening the Inventory and changing pages, after collecting its drop, and after pressing Inventory (hung).

- **The fault.** In the last state the main game thread (id 2, priority 10, `0x800B46F8`) is stopped with the fault flag: TLB load miss (cause `0x8`), PC `0x8001D9F0` (palette colour conversion), bad address `0x36A96305`. Call chain from its stack: Inventory open `0x800735E0` → rich renderer `0x80074270` → HUD module (`0x801B2D74`, `0x801B2974`) → native text draw (`0x8007402C`, `0x80073DC0`) → palette bind `0x8001C594` → convert. The text descriptor's palette pointer was read from the HUD data block.
- **The cause.** The HUD's read-only data (`0x1200` bytes from ROM `0x01814000`) is lazily DMA-loaded into one native arena allocation, its pointer cached at `0xA01B2DE0`. After the Inventory use (state 2) the block was at `0x802718A0` and matched the ROM data (4,595/4,608 bytes; the rest are the HUD's own runtime writes). After collecting the drop (state 3) the same pointer was cached but only 59 bytes matched: the arena had been freed back below the block (`0x80066478` frees to a mark, `0x80066390` resets) and refilled, with the cursor (`0x80282B40`) back above the block's end. `ensure` (`0x800742D8`) only checked `cursor >= block + 0x1200`, the invariant gap noted on 2026-10-08, so it handed out the overwritten data.
- **The repair (`inventory_hud._ensure_data_code`).** The allocator writes a footer at each block's end holding the previous cursor (`0x8006643C`: `[sign, previous]` at the new cursor), and later allocations start past it. `ensure` now keeps the block only if the cursor is at or above its end **and** that footer still names `block - 8`; otherwise it allocates and DMA-loads afresh. The routine is rewritten compactly (128 bytes, from 140) in the same retired region, so the resolver still fits after it. On the states: state 2 passes (footer `0x80271898`); states 3 and 4 reload (footer `0x32BBF01E`).
- **Residual (Hypothesis).** A reused block passes only if its new owner never writes the old footer word (an untouched buffer spanning it) or writes the same value there. The palette bind caches by source address; a reload at the same address re-binds identical colours.
- **Proof:** `MKMSZR_cyber-smoke-hud-reload_composition_proof_v24.z64` (`--fighter cyber-smoke --seed SMOKE-COMPOSITION-1 --edition-name SMOKE --debug-all-keys`), SHA-256 `443a961d753f81f6e31126a4de2e42b42ee51e5e0b2f5c513fdbcc86bef20842`. **Runtime-confirmed bounded (owner, 2026-11-30: "v24 works")** on a fresh run through the fight; the v20 save states hold v20's code in RAM. The Temple Scorpion and Kia/Fortress reports below may share this cause (Pending).

## Encounter-transition Inventory crash reports — 2026-10-28 (pending)

The maintainer reported Inventory crashes immediately after Bridge dinosaur boss reward collection and after Temple Scorpion defeat before the exit door was ready; the older Kia/Fortress post-fight transition was similar. No crash trace establishes a shared cause. The earlier Kia pre-open/asset-preload v01 test avoided the hang only on its exercised route; the separate TEST LAB `0x1200` HUD allocation correction is not a demonstrated fix for these later cases. Reproduction and root cause are deferred by owner choice (2026-11-06). Do not confuse the independent Water scripted checkpoint correction with an Inventory crash repair.

## Debug starting keys — 2026-10-27

**Runtime-confirmed bounded; promotion approved (2026-10-27).** The maintainer reported proof v01 good and requested PR #174 merge; evidence is limited to that manual proof, not an exhaustive matrix. Optional `debug_all_keys` starts each fresh run with the normal Herbs/Herbs/Potion plus one copy of each of the 21 stage credentials `0x0E..0x22`, including the three Fortress crystals. Temple Map `0x0D` remains excluded. Slots 0..2 hold supplies, 3..23 hold credentials in item-ID order, and 24..39 are empty; this uses boxes 1..3 and leaves box 4 empty. Existing stage masking, filtered saves and native key-use rules apply. The pre-stage LIVE initializer masks occupied debug key slots as SEALED so an early title/default-loader save cannot erase box-1 keys before the first stage reconstruction.

Final Game Over restores that same debug starter set by replacing only the existing 64-byte inventory-fill block at lifecycle-module offset `+0x500` (ROM `0xF69740..0xF6977F`, KSEG0 `0x801B0F60..0x801B0F9F`, final file-`0x1A` transport copy at ROM `0x1817740..0x181777F`, executed through the existing uncached lifecycle entry). The bounded loop writes exactly the 40 backing words, then restores the three supplies. The module size, hooks, terminal-context guards, run-progress/XP clear, settings preservation and following stage-masked LIVE reconstruction remain unchanged. Debug OFF retains the original reset bytes exactly. No new allocation, callback or hook is introduced. A bounded emitted-instruction test checks both normal/debug reset contents, branch delay slots, termination and store bounds; this is not runtime confirmation.

The debug option adds inventory credentials only. It does not mark checks collected, award powers, execute key callbacks, change checkpoint state or alter deterministic global generation/solver acceptance.

**Rich Inventory lifecycle/audio attribution (2026-10-08): separate findings preserved.** The open-wrapper stale-HUD ownership counterexample remains statically verified, but neither paired Fortress state shows a stale HUD/audio victim. Both have the same resident HUD and protecting Fortress anchor. Recurrent AI rejection is now observed; it does not assign that independent lifetime defect as its cause. A future lifetime repair must invalidate ownership at discard before flag writes and account for palette/render consumers. [Upstream report and preserved counterexample](Production-Rich-Inventory-Music-Static-Investigation).

**Inventory display-cache lifetime audit (2026-10-08): Static-confirmed invariant gap; audio attribution Pending.** Draft PR #156's open wrapper clears display-validity words through any nonzero HUD pointer before ownership validation. The existing ensure predicate (`cursor >= P+0x1200`) cannot distinguish a surviving allocation from rewind/refill reuse. The captured Fortress preload allocation actually survives below its resident anchor, so this state does not establish that stale writes caused accelerated music. A later repair must invalidate discarded ownership and account for pointer-keyed palette identities; another numerical range check is insufficient. See [exact path and counterexample](Production-Rich-Inventory-Music-Static-Investigation).

**Inventory-HUD TEST LAB closure (2026-10-05):** exact v16 enters TEST LAB but immediately hangs on Inventory, before v18/v19 isolated pickup additions. Static review identified the independent v14 first-load HUD size bug; **v20 Runtime-confirms its one-word correction removes the hang on the bounded TEST LAB route.** The pickup-manager parent-field preservation and Fire resource composition were not required causes. See [TEST LAB Inventory diagnosis](Test-Lab-Inventory-Hang-Static-Diagnosis).

## Ordinary-pickup persistence

The native game reconstructs stage pickup records, so a per-location runtime bitset is the production authority for randomizer collection state. Production state V2 lives at `0x801AF7D0..0x801AF81F`, begins with `MKSV`, and assigns one 32-bit word to each main stage. The exact header and word layout are in [Data structures and encodings](Data-Structures-and-Encodings).

Capture hooks the collected-flag store at `0x80039418`; `a1` is the record and `s2` is manager ordinal. Restore hooks `0x80038ACC` before the manager's first `+0x2C` read and walks the current record array using the effective context pointer at `0x802ECE20`, count `+0x6F4`, and base `+0x6F8`.

For seven stages, manager ordinal equals catalog bit. Fire has 19 manager entries for 16 ordinary records, so production uses this explicit translation:

```text
[2, 5, 4, FF, FF, FF, 9, 14, 0, 1, 8, 11, 12, 3, 7, 6, 10, 13, 15]
```

The three `FF` entries are special type-4 records and never enter the ordinary bitset.

Runtime testing collected and restored at least one ordinary pickup in every main stage, multiple Fire items, and completed Temple coverage. That does not equal 84 individual tests.

Progression state is separate: V2 state `+0x40` stores the number of progression rewards acquired and `+0x44` stores persistent XP. Diagnostic B runtime-confirmed XP 258 and two unlocked moves surviving Temple -> Wind and title-menu -> Fire.

**Powers-as-pickups OFF correction (2026-10-06): Runtime-confirmed bounded.** OFF mode retains stock XP acquisition while playing, but the previous pipeline did not populate/restore the persistent `+0x44` word because the pickup-progression patch was absent. The fix reuses lifecycle v06 rather than creating a new lifecycle authority: its first five teardown/reconstruction hooks snapshot native current XP before entering their existing v06 helper, and the pickup-manager stage-init resume restores `+0x44` before the established four-box load/mask reconstruction. Constructor and final Game Over reset remain unchanged; final reset already clears both MKSV progression state and native XP. The maintainer manually validated focused proof v01 (SHA-256 `05c579ad5473a3f357b4cae45b660dbcbdd5b5aa66389eff3395a8e47bf8a550`) and reported the requested earned-XP/power persistence route worked.


At the pickup-manager stage-init boundary, the progression restore helper writes only persistent XP before continuing into the established four-box reconstruction. It does not call the native tier evaluator. Calling that evaluator at this boundary is rejected because it caused the pre-gameplay hang in the first production attempt.

Game Over/new-game reset behavior is Runtime-confirmed in lifecycle v06 on the accepted bounded route: classified final Game Over clears MKMSZR run state and inventory/progression authority while preserving all five GAME SETTINGS preferences; the next run returns to Very Hard, nine total lives, five continues, full HP, and starter inventory.

## Four-box inventory

The game continues to see its stock ten-word live array at `0x800A600C`. Four backing arrays are authoritative:

| Box | Range |
|---:|---:|
| 1 | `0x800A6048..0x800A606F` |
| 2 | `0x800A6070..0x800A6097` |
| 3 | `0x800A6098..0x800A60BF` |
| 4 | `0x800A60C0..0x800A60E7` |

State at `0x800A60E8` stores active index bits `0..1`, gameplay input latch `0x100`, and durable GAME SETTINGS bits: `0x0200` TURN=LOCK, `0x0400` ATTACK=MODERN, `0x0800` SPECIALS=MODERN, `0x1000` JUMP=BUTTON, and `0x2000` RUN=AUTO. Both gameplay and in-Inventory switching replace only bits `0..1` and preserve all other owned state bits. JUMP=BUTTON is only user-editable while ATTACK and SPECIALS are MODERN; disabling either prerequisite clears the JUMP button bit back to DPAD. Magic `MKBX` at `0x800A60EC` distinguishes initialized backing data. The design deliberately has no auto-spill. General game inventory behavior still receives only the active backing box through the ten-word LIVE window; the explicit exception is the Fire/Bridge native **all-three credential ownership test**, whose four-box correction searches the contiguous 40-word authoritative backing region while preserving the stock physical use-site gate and completion action.

**Fire/Bridge gate proof closure (2026-10-06): Runtime-confirmed bounded.** v03 composes the actual production four-box switch/mask routines and `BOX n OF 4`, keeps each stage's three credentials split across separate authoritative boxes, and uses the exact native use-zone trigger records for proof-only placement (Fire `0x802EE6CC` subtype `1`; Bridge `0x802ED888` subtype `9`). The maintainer manually switched boxes and validated both stages with paired controls: the positive build succeeds when all three credentials exist across the 40-slot backing inventory, while the otherwise-matched negative build fails when the third credential is absent. Positive SHA-256 `9952a2ceb4d3e64888bb1f2662560a703f15db0613fd07043906a8ca6539be25`; negative SHA-256 `f6521862d51ab2899184e41277e56e11c0d2f43630b732ff5e7996218236d812`. The proof bypasses only the unchanged native physical use-site gate so the bounded runtime claim is the cross-box ownership scan, not a revalidation of trigger gating.

## Switching input

Outside the inventory menu, hold **Block + Use + Right/Left** to advance or reverse the active box. The hook reads normalized semantic action state at `0x800BF2EE`, so control remapping is respected. A latch prevents repeated switching while the chord remains held.

**Inside Inventory, Items mode now uses Left/Right directly to cycle the four authoritative boxes with modulo-four wraparound. Runtime-confirmed bounded in production-composition v03 (2026-10-06).** The switch is synchronous while the native Inventory process stays alive: commit the current LIVE window through filtered save `0x8007AD4C`, replace only active-index bits 0..1, reconstruct LIVE through the existing stage-masked load wrapper `0xA0099B14`, cancel pending Combine, clear the selected-item countdown, reset physical/visible selection, choose the first occupied slot when present, and suppress further native item actions on the switching frame. Empty boxes remain in Items mode and are still navigable. Power Ups mode retains stock Left/Right strip navigation. The stock empty-item rejection at `0x80073B48` is removed while its preceding positive-Power-count check remains, allowing `R` to enter/return from Power Ups even when the active Items box is empty.

The native HUD displays `BOX n OF 4` at `(230,210)`. It reads the existing state byte and introduces no new lifecycle state. The in-Inventory path likewise adds no persistent cursor or box state beyond the existing active-box bits.

## Stage-local key masking

Keys should be usable only in their origin stage. When backing data is copied to live inventory, foreign-stage IDs `0x0D..0x22` are represented by stock item ID `0x08`, displayed as **SEALED**; the backing word remains unchanged. **Presentation correction (2026-11-06, maintainer):** with the production native Inventory HUD, item text and portrait resolve the authoritative backing identity, so a masked foreign key looks like the real item in the UI; masking is observable only as an inert USE. The `SEALED` stock-name replacement still exists underneath. Production changes stock item `0x08`'s item-use dispatch from consuming stub `0x80071F58` to inert return-zero stub `0x80071F50`, making the placeholder safe. The Tablet (`0x24`) was rejected because its use path is consumable.

The stage mapping is Temple Map `0x0D`; Wind `0x0E..0x10`; Earth `0x11..0x13`; Water `0x14..0x16`; Fire `0x17..0x19`; Prison `0x1A..0x1C`; Bridge `0x1D..0x1F`; Fortress `0x20..0x22`.

### Stock password screen overwrote the key-to-stage table — fixed by relocation (2026-11-06)

**Defect Static-confirmed and reproduced at runtime; relocation fix Runtime-confirmed bounded (proof v01, 2026-11-06).** The stock password screen `0x8007550C` is not patched by production. For input `NXCVSZ` (compare chain `0x80075D80..0x80075DC8`) it stores word `5` into the ten words `0x800A6008` down to `0x800A5FE4` (loop at VA `0x80075DD4` / ROM `0x769D4`) and plays descriptor `0x142`. In stock this filled the default-inventory template. Production previously reused exactly that span as the key-to-stage table, which then read `00 00 00 05` repeated: every stage's own keys were masked (inert) in their own stage (Fire kept only `0x18` usable), until reset. The generated layout itself was unaffected.

Reachability: the password screen is entry 3 of the five-entry Options dispatcher `0x800762C4` (jump table `0x800AEAB8`); entry 4 is the GAME SETTINGS editor `0x800766BC` that production extends. The legacy Lua randomizer used this screen for seed entry (buffer `0x800AE940`). Stage passwords in the same handler write current stage `0x8009A910` and current XP `0x8011200C` directly (for example `THWMSB` → Wind / XP 50, `ZVRKDM` → Water / XP 260); their interaction with production XP restore is Pending. Removing or repurposing the password menu is parked as a later product decision; the stage passwords remain available as-is.

**Fix:** the table now lives in an MKMSZR-owned `0x20`-byte slice of shared file `0x1A` (`rdram/rom.production.key_stage_table`: KSEG0 `0x801B0970`, ROM `0x00F69150`), between the Temple special-check module and lifecycle v06. The mask routine `0x8007AD00` reads it through the uncached alias `0xA01B0970`, because file `0x1A` is raw-loaded without cache maintenance; routine size is unchanged. `KeyStageTablePatch` writes it as a late shared-file owner (after lifecycle v06, before the Inventory menu-switch copy), guarded that file `0x1A` covers the slice and that the slice is untouched. The obsolete template is left stock, so the password's write is now harmless.

**Runtime evidence (maintainer, 2026-11-06):** Inputs: clean USA Rev. 0 (SHA-256 `9c18254abf6722b95aa782fcd310bd95f6bcf147da66beb77ce32ca90673ffc6`) + MKT Rev. 2 donor; seed `KEYTABLE01`, **Start with all stage keys** ON, other settings default. Control `MKMSZR_key-table-relocation_all-stages_control_v01.z64` (`main` `0ea956d`, SHA-256 `114199cce511ca3a95a07c92f43b982c9b0fc841218928c79c12a3f3e57a1904`); proof `MKMSZR_key-table-relocation_all-stages_proof_v01.z64` (commit `f2db524`, SHA-256 `0882414e1e040ea8943f6472a54947f4d6b5d0118aca48e383baa16d15558ac7`). Route: Options → Password `NXCVSZ` → Safe Stage Select → Wind, advanced to the tornado section, then used the Wind keys there ("Wind1" keys in the maintainer's report). Control: no effect. Proof: the tornado was summoned. Scope: Wind route only; other stages share the same table but were not individually runtime-tested.

### Foreign-key acquisition masking boundary — Runtime-confirmed closure (2026-09-30)

Fire -> Wind Circle v01 confirmed the existing reconstruction behavior but exposed an immediate-acquisition gap: directly after the foreign Circle was awarded in Fire, LIVE still showed real item ID `0x0E` until the next box/stage reconstruction. The authoritative backing identity itself was already correct.

Disposable v02 added one bounded ordinary-pickup post-callback composition: filtered LIVE -> active backing save, followed immediately by active backing -> stage-masked LIVE reconstruction. Runtime validation confirmed that the newly acquired Wind Circle appears as inert **SEALED** (stock item `0x08`) **immediately** in Fire, without requiring a box switch or stage transition. Entering Wind restores the real Circle, and normal Wind use succeeds while retaining the key.

This Runtime-confirms the tested foreign-key masking round trip across both acquisition and reconstruction boundaries. Production integration still requires the normal guarded code/allocation path; the proof hook itself is not silently promoted to product ownership.

Native key items are **not consumed by normal use**. They remain in inventory after use; any cleanup/removal associated with completing a stage is a separate lifecycle boundary and is not part of ordinary key-use semantics.

## Lifecycle hooks

- The stock sanitizer at `0x8007AD00` is replaced by a fixed-size mask-copy routine rather than deleting special IDs.
- The stock default loader at `0x8007AD4C` is replaced by the filtered **LIVE -> active backing save** wrapper. LIVE reconstruction is `0x80099B14 -> 0x8007AD00`, with the ten-word LIVE store at `0x8007AD34`. Keep this inventory ownership unchanged; see the [static lifecycle closure](Lifecycle-Static-Closure-v05).
- Transition wrappers commit non-placeholder live items back to the active backing box; SEALED/stock-Glass placeholder slots are skipped so hidden true keys survive.
- Saves serialize the filtered live view through the established game path; loads rebuild live state from authoritative backing data and current-stage masking.
- Title-menu START was the destructive live-window boundary in stock behavior and is explicitly intercepted.

Normal save logic is preserved. Only selector-triggered immediate stage-entry save is suppressed, as documented in [Stage flow and selector](Stage-Flow-and-Selector).

### Lifecycle event code carried in `k1` — fixed by transport v07 (2026-11-06)

**Mechanism Static-confirmed; transport v07 fix Runtime-confirmed bounded (proof v01, 2026-11-06); no earlier failure was ever attributed to it.** Hooks 1–4 (ROM `0x36178`, `0x36934`, `0x36B38`, `0x36BC0`) enter the v06 module through `lui k0 / ori k0 / jr k0` and set the event code with `addiu k1,zero,N` in the delay slot. The reason entry (module `+0x1B0`, entered at KSEG1 `0xA01B0C10`) tests `k1` at `+0x1C0/+0x1CC`, calls `0x801B0AB0` (which calls native `0x8007AD4C` and other code), then tests `k1` again at `+0x22C..+0x244` to select the continuation. A value matching none of 1–3 falls through to the event-4 (stage completion, `0x80035FD0`) continuation.

The game's libultra-pattern exception handler overwrites both registers: `0x80095DEC` is `mfc0 k1, Status`, and the return path sets `k0 = 0xA430000C` and loads `k1` with an RCP interrupt-mask halfword before `eret` at `0x8009670C`. Neither is restored. An interrupt between the `k1` assignment and the second test can therefore send a death or reconstruction event to the stage-completion continuation. With Powers as pickups OFF, the earned-XP save wrappers add instructions to this window. Each `lui k0 / ori k0 / jr k0` transfer is also exposed at its two internal instruction boundaries.

Checked safe in the same review: the four replayed prologues and continuation addresses match stock exactly, and the four hooked functions read only `a0`, which the helper saves on the stack. A scan of every changed byte of a full production build found no other production `k0`/`k1` use. **Fix — lifecycle transport v07:** a transport-only change applied as guarded edits on top of the v06 bytes (same `0x594`-byte module, all internal offsets unchanged; 29 words differ). All seven hooks and seven module exits jump through `t9` instead of `k0`; `t9`, `t8` and `at` are saved and restored by the handler (`0x80095DE8` save; `0x800965E4`, `0x80096640`, `0x80096644` restore), and stock code never reads `t9` at these hook/continuation sites. The four reason hooks set the reason in `t8` (`addiu t8,zero,N`). The reason entry spills `t8` to its own stack frame in the existing delay slot at `+0x1C4`, reloads it at `+0x224` after the native call, and releases the frame in the first dispatch delay slot at `+0x230`. The pickups-OFF earned-XP save wrappers also jump through `t9`. Lifecycle behavior itself is unchanged.

**Runtime evidence (maintainer, 2026-11-06):** Proof `MKMSZR_lifecycle-transport_all-stages_proof_v01.z64` (commit `280428c`, SHA-256 `3f7e251fe5838c2597f7ef5d2fc751e6f852e80900fcf0a567f07054bdf7248d`), built from clean USA Rev. 0 + MKT Rev. 2 donor, seed `LIFECYCLE01`, pickups ON, other settings default. Route: Safe Stage Select → stage → ordinary death with lives remaining, which exercises the edited reason hook, the `t8` spill/reload, the edited exit and the respawn constructor hook. Reported working perfectly. Scope: that route on the pickups-ON build; the other events share the same edited code shape but were not individually re-tested.


## Progression lifecycle evidence

**Runtime-confirmed on seed `BCBDBF`:**

- progression acquisition established native move tiers at XP 85 and 258;
- a normal Temple -> Wind transition preserved XP 258 and both unlocked moves;
- quitting to the title menu and directly entering Fire also preserved XP 258 and both moves.

This shows that, on the tested routes, the move-tier state established at acquisition survives without re-running the tier evaluator during stage initialization.


## HP / lives / continues lifecycle implications

The canonical 1.0 requirement and acceptance criteria are owned by [1.0 requirements and roadmap](1.0-Requirements-and-Roadmap). This section records only the lifecycle evidence and implementation implications needed to satisfy that requirement.

The legacy Lua is only a clue here, not a solution. It writes startup configuration values once:

- difficulty RDRAM offset `0x0A5FA9` = `0x04` (Very Hard);
- lives RDRAM offset `0x0A5FAB` = `0x06`;
- continues RDRAM offset `0x0A5FAD` = `0x04`.

It also names `0x0F1057` as a life-related address, but does not use it for stage-transition preservation. There is no Lua logic that carries current HP, current lives, or current continues between stages.

The focused 2026-10-01 [static lifecycle closure](Lifecycle-Static-Closure-v05) established the death/Continue/constructor/terminal chains used by v05/v06. The user then Runtime-confirmed v05 for lives/continues/XP/powers/inventory/death/Continue/final-reset behavior; HP alone was still overwritten to 166 by the later stock constructor store at VA `0x8002EE44`. v06 NOPs only that redundant second full-HP store, and the user reported the complete lifecycle worked perfectly, including damaged-HP persistence across Pause -> Quit -> re-entry.

| Lifecycle proof | Evidence / disposition |
|---|---|
| v01 | **Rejected.** Supposed reset at ROM `0x364EC` cleared run state on stage entry. Never reuse that reset composition. |
| v02 | Inventory survived Pause -> Quit; XP/powers, HP and lives did not. Partial evidence only. |
| v03 | **Rejected.** Bad stage-entry composition hung at Mission Objective. |
| v04 | **Rejected / unsafe composition** because music sometimes sped up. **XP/powers persistence across Pause -> Quit is Runtime-confirmed in v04**, but does not accept its composition. |
| v04 lives floor | Static inspection shows its repeated restore writes saved lives after the stock death decrement, undoing it. The roughly ×7 / eight-total floor is a proof bug, not stock minimum-life behavior. |
| v04 HP | Restore runs after player construction; constructor has already selected/stored HP. Carrier priming at that late boundary does not restore the current player. Corrected constructor-local restoration remains runtime Pending. |
| v04 death inventory | Exact late writer is backing -> LIVE mask copy. No death-time LIVE commit is present. Stale backing explains lost uncommitted items; actual all-four-box overwrite is not runtime-established. |
| v05 | **Runtime-confirmed except HP.** Lives/continues decremented and persisted correctly, XP/powers and all inventory behavior remained correct, ordinary death used full replacement HP, and final Game Over reset run progress/defaults correctly. Living HP restoration was overwritten later by stock `0x8002EE44: sh v0,0x654(a1)`. |
| v06 | **Runtime-confirmed accepted lifecycle baseline.** Same v05 composition plus NOP at ROM `0x2FA44` / VA `0x8002EE44`. Damaged HP now persists across living exit/re-entry while fresh run/death/Continue still get full HP from the earlier stock constructor branch. User: “worked perfectly, like a charm.” |

Production lifecycle v06 preserves production XP restoration byte-for-byte, commits inventory before death teardown, and uses a one-shot living re-entry token in the player constructor. Ordinary death/Continue invalidates damaged-HP eligibility and leaves stock resource mutation intact. The final reset is guarded at ROM `0x367B4` by zero current lives, nonpositive signed continues and a real-run terminal context, with demo protection latched before its indicators are cleared. The shared patch now parameterizes difficulty, configured lives and continues in the same validated helper: defaults are Very Hard / 5 / 3, ranges are lives 1..10 and continues 0..5. HP persistence defaults ON; OFF intentionally retains stock `0x8002EE44` so living re-entry returns to full HP. All five user GAME SETTINGS preference bits (`0x3E00`) survive either policy. The exact Very Hard / 9 / 5 / HP-ON v06 artifact remains the Runtime-confirmed reference case.


## Temple scripted-check lifecycle

The canonical 1.0 policy is resolved in [1.0 requirements and roadmap](1.0-Requirements-and-Roadmap): logical Map item `0x0D` is excluded from the randomizer pool, while the scripted Temple Map location remains a special check.

v01 Runtime-confirmed that replacing only the scripted location's inventory award with Herbs leaves the Temple elevator/platform progression intact. v02 then closes the special-check lifecycle: collection sets **MKSV header flags bit `0x0001`**; on title -> Temple re-entry the helper sees that bit, reconstructs the stock Temple-local collected word at `0x8026E9A4 = 0x00000100`, and resumes the stock post-award loop at `0x802EEE94` without respawning or re-awarding the check. The user confirmed the check remained absent, elevator/rope progression remained correct, and Temple -> Wind completed normally.

This state is intentionally independent of the 84 ordinary manager-backed persistence bits. No cross-stage logical-Map retention or Temple -> Wind Map-removal workaround exists in 1.0 because Map `0x0D` is not a randomized logical item.

Lifecycle v06 now owns the accepted Game Over/new-run reset and clears the Temple special-check persistence bit together with the rest of run-scoped MKMSZR state.
