# Data structures and encodings

> **Scope:** This page is the canonical owner for stable, version-independent record layouts, structure grammar, target codecs, and encoding constraints. Donor-fighter descriptors, palette conversion, Sektor encoder benchmarks, supplemental donor history, and fighter-resource packing belong to [MKT fighter asset translation](MKT-Fighter-Asset-Translation).

## Ordinary pickup record (`0x30` bytes)

| Offset | Size | Meaning | Randomized? |
|---:|---:|---|---|
| `+0x00` | 4 | X position | No |
| `+0x04` | 4 | Y position | No |
| `+0x08` | 4 | Z position | No |
| `+0x0C` | 4 | Location metadata | No |
| `+0x10` | 4 | Type/behavior | Yes |
| `+0x14` | 4 | Callback parameter/flags. Low 15 bits are passed to the callback; bit `0x8000` is a destination-record activation gate consumed by the pickup manager and masked before callback dispatch. | Yes |
| `+0x18` | 4 | Native award callback | Yes |
| `+0x1C` | 4 | Collision extent A | Yes |
| `+0x20` | 4 | Collision extent B | Yes |
| `+0x24` | 4 | Stage-local resource selector | Yes |
| `+0x28` | 4 | Presentation descriptor | Yes |
| `+0x2C` | 4 | Collected flag | No; persisted separately |

The production identity is the contiguous 28-byte slice `+0x10..+0x2B`. Copying only callback/type is insufficient for correct art and behavior. There are exactly 84 ordinary records: Temple 4, Wind 6, Water 9, Earth 20, Prison 10, Fire 16, Bridge 10, Fortress 9.

**Bit-15 ownership (Static-confirmed, 2026-10-01):** pickup-manager setup reads raw `+0x14 & 0x8000` before actor activation, while callback dispatch at `0x800393BC..0x800393D0` masks the parameter with `0x7FFF`. Bridge stage scripts later clear this bit on dynamically activated Omega/Rings/Arrow/Health records, and Fortress boss reward activation uses the same record-level mechanism. Therefore bit 15 belongs to the **physical destination record**, not to the logical reward callback. A cross-stage materializer must preserve the destination's stock bit-15 state independently of the assigned reward.

## Persistence state V2 (`0x50` bytes)

Production V2 lives at `0x801AF7D0..0x801AF81F`.

| Offset | Meaning |
|---:|---|
| `+0x00` | Magic `MKSV` = `0x4D4B5356` |
| `+0x04` | Version `2` |
| `+0x08` | Total size `0x50` |
| `+0x0C` | Header size `0x20` |
| `+0x10` | Flags; bit `0x0001` = Temple scripted special check collected |
| `+0x14..+0x1F` | Lifecycle-v06 HP/reason/current-resource snapshots (specific fields/validation owned by the Persistence and Lifecycle page); no longer unused reserved storage |
| `+0x20` | Fire ordinary-pickup bitset |
| `+0x24` | Temple |
| `+0x28` | Wind |
| `+0x2C` | Water |
| `+0x30` | Earth |
| `+0x34` | Prison |
| `+0x38` | Bridge |
| `+0x3C` | Fortress |
| `+0x40` | Progression rewards acquired, 0..9 |
| `+0x44` | Persistent progression XP |
| `+0x48` | Rainbow phase word; used only by the `rainbow` outfit mode |
| `+0x4C` | Reserved persistent-state word with temporary GAME SETTINGS editor use at `0x801AF81C` while editing; not free storage |

**Correction (2026-11-30, Static-confirmed from code):** the stage-word rows above previously listed Temple at `+0x20` through Fire at `+0x34`. The production layout is the descriptor table `pickup_persistence.STAGE_DESCRIPTORS` (permanent cave `0x8009A2C0`, indexed by native stage ID): Fire `+0x20`, Temple `+0x24`, Wind `+0x28`, Water `+0x2C`, Earth `+0x30`, Prison `+0x34`, Bridge `+0x38`, Fortress `+0x3C`. The Inventory HUD's stage rows use the same offsets. Each bit is the catalog record index.

Fire's 19 manager ordinals translate to catalog bits as:

```text
[2, 5, 4, FF, FF, FF, 9, 14, 0, 1, 8, 11, 12, 3, 7, 6, 10, 13, 15]
```

`FF` ordinals `3`, `4`, and `5` are special type-4 records and intentionally excluded. Progression count/XP and the Temple scripted-check header flag are separate from these 84 ordinary-pickup persistence bits.

## Four-box inventory layout

| Address | Words | Meaning |
|---:|---:|---|
| `0x800A600C` | 10 | Live stock inventory window |
| `0x800A6048` | 10 | Box 1 backing |
| `0x800A6070` | 10 | Box 2 backing |
| `0x800A6098` | 10 | Box 3 backing |
| `0x800A60C0` | 10 | Box 4 backing |
| `0x800A60E8` | 1 | Active index bits `0..1`, input latch bit `0x0100`, and five durable GAME SETTINGS flags: `0x0200` TURN=LOCK, `0x0400` ATTACK=MODERN, `0x0800` SPECIALS=MODERN, `0x1000` JUMP=BUTTON, `0x2000` RUN=AUTO. Current accepted five-setting frontend replaces the old COMBOS label; see Persistence/Inventory lifecycle for prerequisite behavior. |
| `0x800A60EC` | 1 | `MKBX` magic |

Empty stock slots use `0xFFFFFFFF`. Foreign-stage keys appear in the live window as item `0x08` only; the true item remains in backing storage.

## Key-to-stage mapping

| IDs | Origin stage |
|---|---|
| `0x0D` | Temple Map |
| `0x0E..0x10` | Wind |
| `0x11..0x13` | Earth |
| `0x14..0x16` | Water |
| `0x17..0x19` | Fire |
| `0x1A..0x1C` | Prison |
| `0x1D..0x1F` | Bridge |
| `0x20..0x22` | Fortress crystals |
| `0x23` | Shinnok Amulet; special pickup path |
| `0x24` | Tablet; rejected as a safe mask because it is consumable |

## Player locomotion controller/actor fields

**Static-confirmed for the normal player locomotion path.** These offsets are fields in reusable engine structures, so meanings below are lifecycle-qualified rather than universal labels for every process.

| Structure / offset | Locomotion meaning |
|---|---|
| controller `+0x638` | Pointer to semantic input; player construction stores `0x800BF2EE` here |
| controller `+0x68C` | Active horizontal semantic direction: `0x8000` Left or `0x2000` Right |
| controller `+0x680` | During normal walk setup, shadows the temporary `1`/`2` locomotion selector before `+0x6E4` becomes the animation cursor |
| fighter process `+0x6B2` | Signed halfword action/physics-in-progress state. Ordinary enemy `0x80071B20` zero-fills `+0x638..+0x6D7` before actor construction; `0x800321D0` clears it at entry, increments it before each sleep/animation iteration, then clears it at exit. `0x80032580`, `0x80033BB4`, `0x800341AC`, and other shared callbacks can set it to `1` for bounded loops. `0x8002B690` maps nonzero to `0x8000`, zero to `0x4000`; reaction transfer `0x8002E078/0x80032CD4` leaves this halfword intact. Its value is process-owned, not actor `+0x98` animation-root data. Ordinary slots `0x71..0x74` normalize to process classes `2..5`; the normal collision scan selects classes `2..4` as victims. A Slide reaction `0x2D` reaches `0x800321D0` on such a victim and creates a nonzero interval, although a later reaction-`0` overlap remains unproved. |
| controller `+0x6BC` bit `0x0200` | Shared fighter face-policy flag used by several host routines to conditionally face a nearest opponent; **not a universal boss bit** |
| controller `+0x6E0` | Current actor pointer |
| controller `+0x6E4` | Animation cursor; temporarily receives the forward/back selector immediately before animation selection |
| controller `+0x6FC` | Normal locomotion mode written as `1` by forward setup and `2` by backward setup |
| controller `+0x704` | In normal horizontal entry, direction-vs-facing mismatch: `0` means forward-compatible, `0x10` means requested direction opposes facing |
| actor `+0x78` | Fighter type |
| actor `+0x8C` bit `0x10` | Horizontal facing bit; clear corresponds to right-facing and set to left-facing in the normal locomotion classifier |

The ordinary player classifier at `0x80029200..0x800292C8` derives `+0x704` without searching for a target: Right stores the actor facing bit directly, while Left stores it XOR `0x10`. This makes the field a ready-made world-direction/facing mismatch signal for control-assist work.

## Stock floor regions

**Static-confirmed** (traced through `0x80024BA8` → `0x80025ED4`). A read-only probe that models these records is Runtime-confirmed bounded in Sektor composition proofs v03/v04 ([proof history](Sektor-Takeover-Proof-History#production-composition-sektor-builds-v50v53-composition-proofs-v01v04)).

The floors a fighter stands on are polylines held in a per-stage table:

| Item | Location / format |
|---|---|
| Count | word `0x80290998` |
| Records | pointer `*0x800C2568`, stride `0xB8` |
| Enabled | byte `0x801AE580[i]` per record |
| Base x / y / z | record words `+0x00` / `+0x04` / `+0x08` (world units) |
| Point count | record word `+0x0C` |
| Points | from `+0x10`, stride 8: `dx`, `dy` signed halfwords relative to the base |
| Flags | record word `+0x94`: `0x300` = shaping modes (not modelled by the probe); `0x800` = ledge region |

- **Match.** A record applies to an actor when `|z − base z| <= 0x80` and its x lies between the first and the last point. The floor there is `base y + dy` of the first point whose x exceeds the actor's x. y grows downward.
- **Effect.** The stock writes `floor << 8` to actor y `+0x30` and controller `+0x6B4`.
- **Controller `+0x6B4` values.** `0x7FBC00` means no floor below (written by `0x80024BA8` when nothing matched). `0x7D0000` is written while the fighter rises or is attached; an airborne target can still hold it a frame after crossing its floor.
- **Airborne crossing.** When controller `+0x6B2` or actor `+0x10` is non-zero, `0x80025ED4` lands the fighter by crossing, using the previous y `+0x3C`. A fighter already below the floor does not land.
- **Ledge branch.** For a falling fighter whose head passes a flag-`0x800` region's level, the ledge branch snaps the actor to the nearest region end (x and y), sets its floor, clears `+0x6B2`, plays sound `0x13` and installs `0x80025E48` through `0x80032CD4`. That routine requests player state 1 (controller `+0x6DC = 1`) and restarts the process at its live dispatch `0x80028F3C`. State 1 being the ledge hang is a strong inference (consistent with the observed hang), not traced.
- **Ropes, not moving platforms (correction 2026-11-30, Static-confirmed).** `0x800258FC` is the rope grab check: it reads a table C rope record (active `+0x12`, top y `+0x04`, point count `+0x0C`, point dy `+0x3A`) against the actor's position. Attach objects are a separate scan (`0x80026D40`).

## Stage geometry file (minimap investigation, 2026-11-30)

**Static-confirmed layout and loader; table semantics as labelled.** Owner request: is a real-time minimap feasible? The floor regions above come from a per-stage geometry file. The stage loader loads it (Temple: file `0x65`, loaded by `0x8000E438..0x8000E450`), and the parser at `0x80002C54..0x80002D68` installs it. The file is an LZW package (flag 1) that starts with magic `0x00112233`, followed by five counted tables and a final word:

| # | Record | Pointer → | Count → | Meaning |
|---:|---:|---|---|---|
| A | `0x3C` | `0x802E729C` | `0x802C0D58` | **Solid blocks** (Static-confirmed, `0x80025498` from the floor scan): centre x `+0x00`, bottom y `+0x04`, centre z `+0x08`, width `+0x0C` (x and z use ±width/2), height `+0x10` upward; enable bytes `0x800C2458[i]`; flag `+0x18 & 0x8000` selects a variant. An actor inside is pushed back using its previous position. Walls, pillars and steps. |
| F | `0xB8` | `0x800C2568` | `0x80290998` | **Floors** (see Stock floor regions). Correction: each point is 8 bytes, `dx`, `dy` and a further word, not 4. |
| C | `0xB8` | `0x80111FF0` | `0x80291C04` | **Ropes** (Static-confirmed, 2026-11-30; corrects the earlier lift hypothesis). Top x `+0x00`, top y `+0x04`, z `+0x08`, point count `+0x0C`, halfwords `+0x10`/`+0x12` (`+0x12` = active), flags `+0x14` (`0x8000`: tied to solid block `+0x1C`), eight words `+0x18..+0x37`, points from `+0x38` as (dx, dy, dz, w) halfwords; the rope hangs from the top down to the last point's dy. Set-up `0x800366B4` copies each record's `+0x10..+0x37` into a live state at `0x80111530 + i*0xB8` (`+0x12` forced to 1 when non-zero) and starts one rope process `0x80036964` per record (process id `0x180 + i`); the process sleeps while the state's `+0x12` is 0. Water (8 ropes, two points each, 705–4771 units): seven start active, the eighth (top (−479, 11666)) starts inactive, so an event turns it on (which event is Pending). Temple's one rope has eight points and starts inactive, consistent with it appearing after the Map check. Also read by the floor scan (`0x80024C7C`). |
| D | `0x3C` | `0x801114F4` | `0x802E8228` | Boxes read outside the floor scan (`0x80036110`, `0x8003AE24..`, `0x80063DE4`, `0x80065C3C`). Meaning **Pending** (trigger or camera regions are candidates). |
| E | `0x18` | `0x802E7DA4` | `0x802E7238` | Small boxes; `0x80024F74` picks the record on the actor's level (nearest y), then the nearest by x. Meaning **Pending** (per-level markers). |

Final word → `0x801AE6F0`; `0x802C0FA8` receives the address after it.

**Files.** Each main or boss stage's geometry file sits right after its image bank: `0x2C`, `0x35`, `0x3A`, `0x41`, `0x48`, `0x4E`, `0x65` (Temple), `0x6F`, `0x74`, `0x7A`, `0x7F`, `0x86`. Stage mapping (Static-confirmed 2026-11-30 by stock pickup positions: every stage's pickups lie on its own file's floors, e.g. 9/9 Water, 19/20 Earth, 15/16 Fire; and by the loads at each stage entry): Temple `0x65`, Wind `0x7F`, Water `0x74`, Earth `0x35`, Prison `0x4E`, Fire `0x3A`, Bridge `0x2C`, Fortress `0x48`. `0x41`, `0x6F`, `0x7A` and `0x86` hold one floor each (x −2048…2048 for the first three): boss arenas. The Fortress crystals (Kia, Jataaka, Sareena) are at x 0 on three levels, the centre of such an arena, so the boss rooms use their own coordinates. Table D in Fortress holds 600x600 volumes with ops `0x40`/`0x80` at the corridor ends (door candidates, Pending); in Earth, tall op `0x10`/`0x20` volumes follow the rope shafts. All decode with the same parser. Floor and block z is 0, or within ±10, everywhere except file `0x7F` (13 depths from −677 to 3532; the stage with walkways).

**Temple (file `0x65`, `0x1A40` bytes): A 26, F 10, C 1, D 33, E 47.** Floors lie on three levels, y −3104 (upper room), 0 (ground) and 1923 (lower hall), x −8376..3812. Two tall solid blocks (A6, A7, about 2,700 high) flank the central vertical run C0, which looks like the shaft between the levels. The four Herbs (fixed8 positions `>> 8`) sit 50 units below a floor each, so items and geometry share coordinates. A side-view render matches a two-floor hall with an upper room. That shape is an inference, not yet compared with the stage by the owner.

**Minimap feasibility.** Floors and solid blocks are clean polylines and boxes in world units. A build-time extractor can turn them into a compact per-stage line list (Temple about 70 segments). Still open: runtime line drawing (quad primitive or a pre-rendered texture), memory, clipping around the player, the C/D/E semantics, doors (scripted per stage), and Wind's depth layers.

**Minimap proof v01 (2026-11-30): Runtime-confirmed bounded (owner screenshot: the map draws in Temple and follows Sub-Zero; "In-cre-di-ble").** So `0x80073CEC` does show a CPU-written dynamic CI8 slot in the gameplay HUD, with a payload palette. Owner liked the zoomed mock-up (style B, "zoom in a bit more"). Builder `Experimental/MinimapProofs/MKMSZR_build_minimap_proof_v01.py`: clean ROM plus the fighter proofs' v6 harness (debug stage select, max EXP, 16 KiB file-`0x1B` payload at `0xA01AF420`, reloaded at each arena reset).
- **Drawing.** Four CI8 dynamic texture slots of 48x28 (`0x8001C2B4`; record `+0x08` = 48) make a 96x56 canvas, each tile within TMEM's 2 KB. Each bar-process pass, the CPU clears them through the uncached backing, draws pre-baked spans (Temple's floors and block outlines) and dots (static Herbs, live enemies of process class 2..4 from list `0x80111EAC`, Sub-Zero at the centre), then shows the tiles with `0x80073CEC` and an 8-colour palette in the payload. Zoom 1/64 pixel per world unit; Temple (stage 0) only.
- **Hook.** `0x8005CDCC` (`jal 0x8001EAE4`, the BOX indicator's site, stock in a clean ROM) → KSEG0 trampoline `0x8009A200` → KSEG1 payload, which makes the displaced call first.
- **Check.** The payload from the built ROM, run in the repo's MIPS evaluator with the stock routines stubbed, draws the expected canvas for the ground floor, the upper room and the lower hall, returns cleanly, and asks for the four tiles at (212, 10), (260, 10), (212, 38), (260, 38). Not tested: that `0x80073CEC` shows a dynamic slot (Toasty drew its dynamic slots through cloned HUD nodes instead), the palette's appearance, and the cost per frame.
- **Proof** `MKMSZR_minimap_temple_proof_v01.z64`, SHA-256 `aabddab9b2fd3f8a1d5709441a0b82703264fa2351e173970559cb25badca7a7`.

**Minimap proof v02 (2026-11-30): Runtime-confirmed bounded (owner: "looks really good"; preferred v01's zoom).** Owner on v01: make it square and a few pixels shorter, drop the black background (or make it transparent), zoom in a little. Builder `MKMSZR_build_minimap_proof_v02.py`: a 48x48 canvas of two stacked 48x24 CI8 tiles at (260, 10); the background is colour 0 (transparent; the gold border stays; N64 palettes have only 1-bit alpha, so a partly see-through panel is not available); zoom 9/512 pixel per world unit (1/56.9, v01 1/64) by a multiply. Simulated in the MIPS evaluator. Proof `MKMSZR_minimap_temple_proof_v02.z64`, SHA-256 `25f5df7ae078757f040e55b973987a56be4e944ddf1421884e743326c1beb5de`.

**Minimap proof v03 (2026-11-30): Runtime-confirmed bounded, with two faults fixed in v04 (owner: the border is missing; after dying, the upper half of the map was corrupted).** Water, in the style the owner chose from mock-ups (guide-map look): each area Sub-Zero can move in is one shape with a 1-pixel light-blue outline; rooms dark navy, shafts dark green; ropes light brown; 2x zoom (7/1024 pixel per world unit) in a 48x48 window that scrolls with Sub-Zero; no frame. Builder `MKMSZR_build_minimap_proof_v03.py`.
- **Pre-rendered map.** The builder rasterises file `0x74` once into a 92x92 map, one colour index per pixel, stored in the payload (payload `0x2988` bytes). Rules (from the mock-ups): sample 4x4 per pixel; a point is *room* when a floor lies at most 900 below it with no block between, or *shaft* when a block lies within 900 on both sides at that height; close vertically (5) then square (2), never into blocks; a pixel is open when at least 8 of its 16 samples are, and not when 6 are solid; drop specks and pin-holes; every floor ends its area unless open at both ends with space below (a floating platform, drawn as a line); a 2-pixel gap between areas becomes 1 pixel (the area below or right grows, so floors stay put); closed pockets of 6 pixels or less, 1-pixel slits and enclosed specks of 4 pixels or less become wall; the outline is the ring just outside the open area.
- **Each pass.** Copies the 48x48 window around Sub-Zero from the map into v02's two tiles, four pixels per word; draws the active ropes live from table C (pixels change only where the map is room or shaft); then Water's stock pickups (static stock positions; keys green), live enemies (red) and Sub-Zero (white). Hook, trampoline, transport and draw path are v02's; native stage 2 only.
- **Check.** The payload from the builder, run in the MIPS evaluator with the stock routines stubbed, reproduces the mock-up's window at Sub-Zero (−3900, 7155), leaves the inactive rope out, draws an enemy, returns cleanly and asks for the tiles at (260, 10) and (260, 34). Not tested: the cost per frame in the game, the colours on screen.
- **Proof** `MKMSZR_minimap_water_proof_v03.z64`, SHA-256 `7852b7c6ad6a17a9e51bcf470fe019a4f08da7c881f12c25255c868b17200c62`, CRC1/CRC2 `0x96B1E357 / 0x30E787DF`. Doors are not drawn yet.

**Minimap proof v04 (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Builder `MKMSZR_build_minimap_proof_v04.py`.
- **Border.** v02's gold border is drawn again, around the 48x48 window, after everything else.
- **Corruption after a death (cause, static).** The restart after a death enters the stage again, and stage entry frees every dynamic texture slot (bulk release `0x8001C8D0`) or resets the slot table and the storage top to `0x80400000` (`0x8001C98C`). The payload (file `0x1B`) is not reloaded then, so v01–v03 kept their old slot ids and wrote into storage that now belonged to other images. Storage is handed out from the top down and the upper tile was allocated first, so it was the first to be reused. Any HUD image kept across stage loads has the same exposure.
- **Fix.** Two 4-word stubs in the zero padding after v02's trampoline (`0x8009A210`, `0x8009A220`; ROM `0x9AE10`, `0x9AE20`) clear a validity word `0x8009A230` and jump on to the routine whose call they replace: `jal 0x8001C424` at `0x8001C904` (ROM `0x1D504`) and `jal 0x8001CA38` at `0x8001C994` (ROM `0x1D594`). Each pass, a cleared word makes the payload allocate its two tiles again and set the word. Simulated: a pass after the word is cleared allocates new slots and draws into them; the stubs disassemble as intended.
- **Proof** `MKMSZR_minimap_water_proof_v04.z64`, SHA-256 `b9af8c2ea38a5d7c301bc54a16150df72a14ee02b95496d324715d50625ab4c8`, CRC1/CRC2 `0xB706FEDD / 0x6AC48D43`. Test: Water, die, respawn; the map should stay intact.

**Minimap proof v05 (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Builder `MKMSZR_build_minimap_proof_v05.py`. Owner on v04: a low corridor showed as a tall shaft (screenshot), and a lower-right room that may not exist.
- **No ceilings in the data.** The geometry has floors and solid blocks only. At the screenshot's spot (x ≈ −4640) the corridor floor is y 9353 and the next floor up is 7114, with side walls (x −4964…−4726 and −4112…−3988, y 7115…9030) and nothing between them, so the shaft rule filled about 2,240 units the game draws as a low corridor.
- **Rule: shafts only where Sub-Zero can get in.** A shaft point also needs no floor directly above it in its column (open above, so it can be dropped into), or a rope within 150 units. 190 of the map's 8,464 pixels change; the roped shafts and the drop shafts stay.
- **Rule: low blocks on a floor.** A block at most 900 tall whose bottom sits on a floor under its whole width no longer hides the space above it from that floor. In Water: two 512-high blocks in the lower corridor (floor y 10514, x −174…16 and 479…669), four 138-high bumps on floor 9472, and five others. The corridor is now one room with two half-height dividers. Whether that lower corridor exists as drawn is **Pending the owner** (owner: "I don't think it even exists in the game").
- **Testing aid.** In Water each pass puts the three Water keys (items `0x14`–`0x16`) in live inventory slots 7–9 (`0x800A600C`) until each key's bit (1, 2, 4) is set in `0x802C0D54`. All powers come from the harness (XP 9999, raised caps).
- **Check.** The payload's map equals the reviewed render byte for byte. Simulated: the keys appear in slots 7–9, a used key is not put back, and the reset handling is as in v04.
- **Proof** `MKMSZR_minimap_water_proof_v05.z64`, SHA-256 `e2a9401a601770b0dc45a9691e089f2ebf99a7621747337811ca025f945cfae2`, CRC1/CRC2 `0xB706FEDD / 0x6AC48D43` (the same as v04: the checksum covers only the first 1 MiB and only the payload changed).

**Minimap proof v06 (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Builder `MKMSZR_build_minimap_proof_v06.py`. Owner on v05 (two screenshots): on a rope, the map showed Sub-Zero inside a wall. Matching the screenshots' maps against the render puts him on the ropes at x −1883 (y ≈ 10244) and x −5189 (y ≈ 7027). Both ropes hang through a gap about 3 pixels wide between two corridor floors (y 10442, x −2110…−1667; y 7114, x −5396…−4964). A point in the gap above floor level has no floor within 900 below it and no wall on both sides, so it was neither room nor shaft, and the pocket rules filled it as wall.
- **Rule: a rope's column is open.** Every non-solid point within 150 units of an *active* rope, between its top and its bottom, is shaft unless it is room (59 pixels change). Inactive ropes are left out, so their shafts do not show before they come down.
- **Check.** The payload's map equals the reviewed render byte for byte; key grant and reset handling simulate as in v05.
- **Proof** `MKMSZR_minimap_water_proof_v06.z64`, SHA-256 `c1f1b656fa088b0678cb3cbee6799caa593ce6ecde54d6ea8d1d0224472f0afe`, CRC1/CRC2 `0xB706FEDD / 0x6AC48D43`.

**Minimap proof v07 (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Every main stage. Builder `MKMSZR_build_minimap_proof_v07.py`. The owner chose the styles from rendered sheets of all eight stages:
- **Rooms style** (v06's rules) for Temple, Water, Earth and Fortress.
- **Open style** for Wind, Fire, Prison and Bridge ("option 2 with gaps"): floors as 1-pixel lines, blocks at least 600 tall as solid wall. A pixel is on a floor when its centre is, and a gap over 30 units between two floors at about the same height keeps at least one empty pixel. Without that, Wind's platforms about 100 units apart (under one pixel) merged into one line.
- **Not drawn yet:** the Fortress boss rooms (separate arenas) and elevators (owner: later); Earth's traps (owner: dropped).
- **Storage.** Each stage map is stored per row, run-length encoded: one byte per run, `(length − 1) << 4 | colour`, with lengths 1–16. A record also holds the origin, the size, a row offset table, the stage's stock pickups (word coordinates, since Wind and Fire exceed 32767) and its key list. The eight records take 0.7–1.6 KB each; the payload is `0x2F68` bytes. A ten-entry table indexed by native stage picks the record. Each pass decodes only the window's 48 rows.
- **Ropes** are drawn over anything but wall and marks, so the open-style stages show them too.
- **Testing aid.** At each stage load the payload puts the stage's three key items into empty live inventory slots, unless one is already held or its bit in `0x802C0D54` is set:
  - Wind `0x0E`/`0x0F`/`0x10`: bits 1/4/2.
  - Water `0x14`–`0x16`: bits 1/2/4.
  - Earth `0x11`–`0x13`: bits 1/2/4.
  - Prison `0x1A`–`0x1C`: bits 1/2/4.
  - Fortress `0x20`–`0x22`: bits 8/0x10/0x20.
  - Fire `0x17`–`0x19` and Bridge `0x1D`–`0x1F`: no known bit, so only "not held" is checked.
  - With no empty slot, the key goes into the last slot not holding a key item.
- **Check.** In the MIPS evaluator, for each stage at five positions, the payload's 48x48 output equals a Python reference built from the decoded map, the live ropes, the pickups, Sub-Zero and the border. The keys are granted as described, and a stage without a record (native 7) draws nothing.
- **Proof** `MKMSZR_minimap_all-stages_proof_v07.z64`, SHA-256 `1d3e93841ea192de56362e073806ef9df00f061bcd5ddbe84525189e684707ec`, CRC1/CRC2 `0xB706FEDD / 0x6AC48D43`.

**Minimap proof v08 (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Builder `MKMSZR_build_minimap_proof_v08.py` (v07 plus Fortress additions). The owner sent v07 screenshots of the three boss doors and an elevator. Matching their maps against the render puts Sub-Zero at:
- (1683, −1401) by Kia's door;
- (6949, −2717) by Jataaka's;
- (16019, −4034) by Sareena's;
- (5340, −84) on an elevator.

What the data shows:
- **Elevators (Static-confirmed shape; motion not traced).** Each is a floor piece about 300 wide on a block 18 tall directly under it (no other stage has the pattern). Fortress has twelve, at levels −1344 (2), −2688 (3), −4032 (4) and −5402 (3), each over walls reaching the floor 1344 below. In the screenshot the platform stood on the ground floor, below its data position at −1344, so the data probably gives the upper stop. On the map, the platform's column from just under it down to the floor below is drawn as shaft wherever it is not room. The gap is about 230 units, 1.6 pixels, too narrow for the sampler.
- **Boss rooms.** They are part of the Fortress geometry, behind the three table D volumes that start in state 0. These are the doors:

  | Boss | Volume | Door x | Level | Room side | Op |
  |---|---|---|---|---|---|
  | Kia | 18 | 1115 | −1344 | left | `0x80` |
  | Jataaka | 19 | 6459 | −2688 | left | `0x80` |
  | Sareena | 20 | 16460 | −4032 | right | `0x40` |

- **Crystals.** The stock crystal records hold x 0, probably a placeholder because the boss drops the crystal, so v07 drew two of them outside the map. Their marks now sit in the middle of their rooms (inference). The doors are drawn as orange 1-pixel lines, the height of the room (palette index 10).
- **Check.** The payload's output equals the Python reference in every stage at five positions each; the key grant is as in v07.
- **Proof** `MKMSZR_minimap_all-stages_proof_v08.z64`, SHA-256 `c88cdb017b0686399734e1d823efea46b2e2a3711660d3dc5b4af6a712e57d2c`, CRC1/CRC2 `0xB706FEDD / 0x6AC48D43`.

**Minimap proof v09 (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Builder `MKMSZR_build_minimap_proof_v09.py`. The owner sent a photoshopped v08 screenshot asking for each elevator's whole path as one shaft-coloured column. Rule: the columns whose pixel centres lie on the platform (about 2 pixels) are shaft from the platform's floor row down to the row above the floor below, over whatever was drawn there. The payload's output still equals the Python reference in every stage. Proof `MKMSZR_minimap_all-stages_proof_v09.z64`, SHA-256 `1d40db62ce1ec4e2c3f4931368853aefe764d53ffde060da67114d03608be3dc`, CRC1/CRC2 `0xB706FEDD / 0x6AC48D43`.

**Minimap proof v10 (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Builder `MKMSZR_build_minimap_proof_v10.py`. Owner (two Earth screenshots): the map showed an area left of the stage start that cannot be reached from there. It is the room you fall into through a hole near (−1205, 0) on the ground floor; that position comes from matching the second screenshot's map, where the rope shaft at x 769 sits 14 pixels right of Sub-Zero.
- **Data.** The geometry has no hole there and stores that room at x −9618…−6178, y 0, the same height as the start. So the hole is at another depth and the fall moves Sub-Zero to the room (inference; the mechanism is not traced). The room holds stock pickups 4, 5, 6, 11, 12 and 14: Formula, two extra-life urns and three Herbs.
- **Region relocation.** This is an option in v07's code, `REGIONS`/`RELOCATE`; v07–v09 still build byte-identical. Everything of Earth's inside x −9700…−6100, y −700…200 is drawn moved by (+6200, +1500): under the hole, with its floor 1500 below the ground floor, clear of the solid column at x 348…604. Each pass the payload (`xform`) moves Sub-Zero's, the enemies' and the ropes' positions the same way while they are inside the region, so the window follows him into the moved room. Each record header gains the region at +0x14 (x0, y0, x1, y1, dx, dy); the other stages carry an empty region.
- **Check.** The payload's output equals the Python reference in every stage, including four Earth spots inside and outside the region.
- **Proof** `MKMSZR_minimap_all-stages_proof_v10.z64`, SHA-256 `186308a9ee5fe55b6ed014ac9a19bb2fd6367e84387f396b1750a7dff370c460`.

**Minimap production integration, step 1 (2026-11-30): Static-confirmed facts; plan Pending.** The owner wants the minimap in the randomizer and in "Randomizer off", as a Minimap on/off setting next to "Randomizer off" in the web app. Keys show in green and collected pickups disappear; the Expansion Pak route is discarded (owner). The proofs used the fighter harness's 16 KiB file-`0x1B` payload, which in real builds belongs to Runtime V2 (randomizer) or to the imported fighter (randomizer off).
- **Loading from ROM.** `0x80001530(rom, destination, size, 2)` is the synchronous raw copy under the file loader (see Function-Registry). The minimap can load its code and the current stage's map straight from a ROM address.
- **Working memory.** Per stage, a dynamic texture slot (allocator `0x8001C2B4`, the same pool as the map's two 48x24 tiles; storage `0x8034B000..0x80400000`) holds the code (about 2.5 KB) and the stage record (0.7–1.7 KB), copied in and run from KSEG1. No arena growth: the production arena has little headroom (Memory map; Cyber Smoke budget).
- **Slot ownership without the v04 stubs.** A fresh allocation writes record `+0x08` = the width rounded up to 32, and a reset clears `+0x00`/`+0x0E`. So a slot whose `+0x08` holds a value no allocation writes (a magic for the code slot; 48 with height 24 for the tiles), with `+0x0E` non-zero, is still the minimap's. The v04 stubs sat in bootstrap padding that production owns.
- **Hook.** Production owns the BOX (`0x8005CDCC`) and marks (`0x8005CEF4`) sites, and both sit in a block skipped when `s2` is 0. `0x8005CBC4` (ROM `0x5D7C4`) runs on every drawn pass and is unowned: the candidate for both builds.
- **Resident part.** It needs a few dozen instructions: find or allocate the code slot, copy the code, call it.
  - **Randomizer:** the 16 KiB pool tail after the fighters' fixed loaders at `0x801B30F0` is only `0x50` bytes in a Cyber Smoke build. Measured ends: Sektor `0x801B3380`, Reptile `0x801B3334`, Rayden `0x801B3350`, Cyber Smoke `0x801B33D0`. The BOX indicator's own region (`0x800AEE24`, ROM `0xAFA24`; main segment, always resident) holds only style B's 4-word trampoline and then `0x58` zero bytes the randomizer owns. Together these give about `0xA8` bytes.
  - **Randomizer off:** the region holds stock legal text instead, but the payload transport's 16 KiB ends after every fighter's payload (largest Rayden `0x3EAC`, so the last `0x154` bytes are unused).
- **Collected pickups.** Each stage overlay (raw files `0x9B`..`0xA2`) loads at `0x802ECE30`, and its pickup manager points controller `+0x6F8` at the overlay's own record array, for example Water `0x802F2984` with `+0x6F4` = 9 (`0x802ED494`), Earth `0x802F5524`, Temple `0x802F188C`. Record VA = `0x802ECE30` + (record ROM − overlay start). Word `+0x2C` is the live collected flag in both builds: the stock commit and the randomizer's persistence restore both write it.
- **Next:** proof A, the full randomizer with a real seed plus the minimap on this design, including an on-screen readout of the minimum free texture storage per stage; then proof B on "Randomizer off".

**Minimap proof v11 = production proof A (2026-11-30): Runtime-confirmed bounded (owner screenshots, one seed).** The map works in the full randomizer build. The smallest free texture storage the owner could produce was 56 KiB in Fortress, by a boss door with the boss bar shown, and 183 KiB in a stage with a fight; every other stage stayed at or above 200 KiB. So the reserved 4.25 KiB plus the two 1.5 KiB tiles leave a clear margin. Peak usage across every route is not proven. Found: the map, at (260, 10), covers the right end of the opponent's health bar. Builder `MKMSZR_build_minimap_proof_v11.py`. It runs the production randomizer in-process with the MKT donor: seed `MINIMAP-A1`, defaults, Sub-Zero. The base is byte-identical to the CLI's output, SHA-256 `bb5a94a15243d139c917c2fc9bb4648da95c886a508d1d615d984607f50f8398`. On top it adds the v10 minimap, integrated as production would be (no harness, no debug stage select, no key grant). Owner decisions: keys and crystals green, collected pickups hidden.
- **Reserved RAM instead of a texture slot for the code.** The texture-storage top `0x80400000` appears in only two code instructions: release `0x8001C438/3C` and reset `0x8001CA48/4C`, as `lui 0x8040; addiu 0`. The other `lui …0x8040` words in the ROM sit in data file `0x1C`. Both `addiu` become `−0x1100` (ROM `0x1D03C` `25080000`→`2508EF00`, `0x1D64C` `24420000`→`2442EF00`), so the allocator never hands out `[0x803FEF00,0x80400000)`. That 4.25 KiB holds magic `0x4D4D0000`, state, a ten-stage table of (ROM, size), the palette, the code (`0xA80`) and a buffer for the current stage's record (largest `0x660`). It is accessed only through KSEG1, and nothing else accesses it, so no cache maintenance is needed.
- **Resident part.** 21 words at `0x800AEE34` (ROM `0xAFA34`): the spare zeros of the BOX region after style B; in a "Randomizer off" build, legal text that boot branding has orphaned. They make the displaced `jal 0x8001EAE4`, copy the code blob (ROM `0x01F00000`) with `0x80001530` when the magic word is missing, and call the code. Hook: `0x8005CBC4` (ROM `0x5D7C4`) `0C007AB9`→`0C02BB8D`.
- **Each pass.** On a stage change, the stage's record is copied in (records in ROM after the blob). The two tiles are checked (record `+0x08` 48, `+0x0A` 24, `+0x0E` set, backing unchanged) and both allocated again if not; if the second allocation fails, the first is released. Pickups whose live record (`0x802ECE30` + offset in the stage overlay) has `+0x2C` set are skipped. Keys follow the seed's plan (the items that are progression tokens). Proof readout: under the map, the smallest free texture storage seen in this stage, in KiB (`0x800BF2FC` − `0x801AE478`).
- **Check.** The MIPS evaluator runs the resident words and the copied blob together:
  - The first pass copies the blob, then Water's record; the next pass copies and allocates nothing.
  - A collected pickup disappears.
  - Clearing a tile's `+0x0E` makes both tiles allocate again.
  - In all eight stages the window equals the Python reference.
  - Not tested: the cost per frame in the game, and the real texture headroom (the readout's job).
- **Known limits.** The magic word does not identify the build: after a soft reset into a different ROM, the old blob would run. Production must put a build identifier in the magic.
- **Proof** `MKMSZR_minimap_full-seed_proof_v11.z64`, SHA-256 `ba5b6ecbb4ff0b1d9f0ebe89e13647878c7b4ebd2e6fbe17c7630a4465cf8ea1`, CRC1/CRC2 `0xDAC7CF13 / 0xF005EB4B`.

**Minimap proof v12 = production proof B (2026-11-30): Implementation/static-simulation confirmed; runtime Pending the owner.** Builder `MKMSZR_build_minimap_proof_v12.py`, reusing v11's code.
- **Base.** The CLI's "Randomizer off" build with Cyber Smoke: seed `MINIMAP-B1` (it only seeds the boot screen), 16 MiB, SHA-256 `6e4c892683b864639ab0773142031a5cc0a1e8c27d938bf9e4ecf29356702078`, byte-identical to the CLI's output.
- **Minimap.** Integrated as in proof A. Position: the owner chose, after proof A, to move the map 18 pixels down, to y 28, just under the health bars (the tiles draw at (260, 28) and (260, 52), the readout at y 78).
- **Build differences only.** The stock key and crystal records are green. The resident words replace orphaned legal text at `0x800AEE34`, guarded against the clean bytes; this build also composes boot branding, which repoints all 13 legal strings. The pack sits in the free 64 KiB block at ROM `0xFE0000`.
- **Check.** As v11 in the MIPS evaluator: the windows of all eight stages equal the reference; the reset handling and the readout behave the same.
- **Proof** `MKMSZR_minimap_randomizer-off_proof_v12.z64`, SHA-256 `bb02fb6b6ad6edcc66d2fe5e4192efd3038320d21f048d18bfa54524cc7db1f6`, CRC1/CRC2 `0xEF99E68C / 0x0BAEF997`.
- **Runtime result (owner):** the readout fell steadily to 1 KiB in Temple with no input. The cause is Cyber Smoke's ambient puffs, not the minimap ([Fighter recompiler status](Fighter-Recompiler-Status#cyber-smoke-ambient-puffs-exhaust-texture-storage-2026-11-30)). The v12 builder now builds with the effects as they were (`effects_as_built`), so the recorded hash still reproduces.

**Minimap proof v13 (2026-11-30): Runtime-confirmed bounded (owner: "Numbers are steady").** v12's build on the effects fix (Cyber Smoke's puff gap, Sektor's slot pool), to watch the readout stay level. Builder `MKMSZR_build_minimap_proof_v13.py --fighter cyber-smoke|sektor`. Suggested checks: Cyber Smoke idle, Sektor firing missiles repeatedly; the owner reported the readout steady and did not itemize stages or routes.
- `MKMSZR_minimap_randomizer-off-cyber-smoke_proof_v13.z64`, SHA-256 `98a4b6a0bfbe5fc28299a8fa5414c0f9a274c391161e97af8fb3ffb7dbdcc1b9` (base `056c823d...`).
- `MKMSZR_minimap_randomizer-off-sektor_proof_v13.z64`, SHA-256 `c732271f1343abf33662bb2e15c9396fddef8c758970cf2af43f7e3dfbcd39c7` (base `e2906cfd...`).

**Minimap production option (2026-11-30): Runtime-confirmed bounded (owner, 2026-12-01, on both test ROMs below: "They look good"; stages and routes not itemized).** `RandomizerConfig.minimap` (default off), CLI `--minimap`, web toggle "Minimap" beside "Turn off randomizer", available with the randomizer on or off (owner decisions after proof A). Modules: `minimap/render.py` (the maps), `minimap/code.py` (the MIPS), `patches/minimap.py` (`MinimapPatch`, composed last in both pipelines).
- **Maps rendered at build time** from the clean ROM's geometry (under a second for all eight stages), so no map data is stored in the repository. The port reproduces proof v12's eight stock-key records byte for byte (`tests/test_minimap.py` pins their SHA-256). Keys and crystals follow the seed's plan (randomizer) or the stock records (randomizer off).
- **Code as proofs A/B,** without the free-storage readout; the source differs from v11's only there and in the magic word. The reservation shrinks to `0x1000` (`[0x803FF000,0x80400000)`; code `0x9A0`, records after it).
- **Build identifier.** The block's first word is the first four bytes of the SHA-256 of the ROM pack, so a soft reset into another build copies the code again. The resident part loads it with `lui`+`ori` (22 words, filling the `0x58`-byte room).
- **ROM pack:** `0x01F00000` in the 32 MiB randomizer output, `0x00FE0000` in the 16 MiB randomizer-off image; `0x3050` bytes of a `0x10000` capacity that must be all `0xFF`. Guards: both `lui 0x8040; addiu 0` pairs, the hook `0C007AB9`, the resident room (zeros in a randomizer build, clean legal text with randomizer off).
- **Neighbour overflow (2026-12-01).** The block sits directly above the first texture slot, so a texture written past that slot lands in the block. The rope companion did exactly that for every imported fighter: the block was copied in again on each rope step and its tiles leaked until texture storage ran out ([rope companion](Fighter-Recompiler-Status#rope-companion-overflows-its-texture-slot-2026-12-01)). Fixed in the fighter builder; the minimap is unchanged.
- **Checks:** every fighter in both modes builds; with the option on, only the guarded sites, the pack and the CRC change (`tests/test_minimap.py`). Test ROMs: `MKMSZR_minimap_randomizer-sektor_build_v01.z64` (CLI, `--fighter sektor --seed MINIMAP-P1 --minimap`, SHA-256 `c3bbaa53bfe4b33ceb57f7eeb54ae5b1c4932ef3de1e667f1d94905205a0ff82`) and `MKMSZR_minimap_randomizer-off-cyber-smoke_build_v01.z64` (`--fighter cyber-smoke --no-randomizer --minimap`, seed `2EEA16660144C009`, SHA-256 `a99c7e73a0c3d243611c609e42b66ec4b5e03631c94ef395cb55b94eea135b39`).

## Stage scene file and camera-cell tree (2026-12-11)

**Static-confirmed layout as used by the renderer; unnamed fields are not interpreted.** Each stage's 3D scenery is one scene file (magic `0xAABBCCDD`): Temple `0x61`, Earth `0x31`, Water `0x70`, Wind `0x7B`, Prison `0x4A`, Fire `0x36`, Fortress `0x44`, Bridge `0x28` (LZW, flag 1). Parser `0x80002588` (`a0` scene, `a1` geometry file, `a2` object table `0x80111FF8`, `a3` vertex-array pointer table `0x800BF28C`, stack arg vertex-count table `0x802C1B60`) dedups each object's face corners into a 6-byte-per-vertex array (`0x8000353C`) and stores the tree pointer at `0x802E6E40`.

- **Header:** `+0x04` object count, `+0x08` face count; objects start at `+0x18`.
- **Object (`0x48` bytes):** `+0x00` face count; `+0x04` face pointer, or the index of another object whose mesh it reuses (`-1` = own mesh); `+0x08` per-face extra pointer; `+0x18` 3x3 `int16` rotation (`0x1000` = 1.0); `+0x2C/+0x30/+0x34` translation; `+0x38` flags halfword (`0x100` routes to the alternate face emitter `0x8001B1CC`); `+0x3A` animation count (objects with a positive count animate through `+0x3C`).
- **Face (36 bytes):** four corners of `x, y, z` (`s16`) plus 2 bytes, then 4 bytes.
- **Spatial tree** (after the faces and the 16-byte extra records): word depth `D`, bounding box `x0, y0, x1, y1` at `+0x08..+0x14`, then `2^D` leaf words at `+0x18` (low 24 bits = offset of a halfword list, high 8 bits = count) and the `s16` object-index lists. The renderer descends from the camera position (`-[0x802C0F6C]`, `-[0x802C0F70]`), splitting x on even levels and y on odd levels, and draws only that one leaf's list. Depths: Bridge 8, other stages 10..12.
- **Renderer:** `0x80019C24` sets each listed object's matrix, checks gate word `0x8009A924` at `0x8001A144` (non-zero skips the object), transforms its vertices with `0x8001A3B0` (focal float `0x802C1A08`, from `0x8009A8E8` = `0x100`; `z` clamped to at least 1), then emits faces with `0x8001ACF4` (backface test; face rejected when all corners are past x `±160` or y `±120`; `0x58`-byte render nodes in 1024 depth buckets at `0x802D0E40`, capped at 999 nodes). Workload per stage: [Bridge scenery workload](Stage-Catalog-Bridge#scenery-workload-and-the-start-slowdown-2026-12-11).

## Permanent image package

**Static-confirmed** (loader `0x80002DC8`; checked byte-for-byte against a gameplay save state for file `0x5D`). Stage and common image banks (global files such as `0x5D` common, `0x5E` title, `0x5F` and the per-stage banks; flag `1` in the file table) are LZW packages (see [ROM overlay and resource map](ROM-Overlay-and-Resource-Map)). They decode to:

| Offset | Content |
|---|---|
| `+0x0` | record count |
| `+0x4` | spare word |
| `+0x8` | records, back to back |

Each record is a 12-byte header and its pixels:

| Header offset | Content |
|---|---|
| `+0x0` | flags word; bit 31 = CI4 (half stride) |
| `+0x4` | width word; stride = low byte, `0` = 256 |
| `+0x6` | height |
| `+0x8` | texture ID |
| `+0xA` | spare |

The pixels follow the header (`stride × height` bytes, padded to even). The loader installs each record as a fixed texture slot with that ID (`0x8001C058` / `0x8001C1FC` → `0x8001BF70`). Clean file `0x5D` decodes to 168 records (`0x10988` bytes). The Power Ups icons are records 90–99. The production inventory HUD appends sprite `0x46C`.

## Power Ups help records

**Static-confirmed** (2026-11-10).
- **Records.** A help record is a zero-terminated list of string pointers; the word `1` separates its groups: title, then command, then description. The nine stock records fill `[0x800A6B30,0x800A6CA0)`.
- **Strings.** Their strings (4-aligned, zero-terminated, uppercase, digits, `, . -` and space, at most 18 characters a line) fill `[0x800AE5D8,0x800AE914)`.
- **Table.** The table at `0x800A6CA0` (ROM `0xA78A0`) names one record per slot. The power-order shuffle permutes it, and `0x80074318` reads it.
- **Shared string.** The button-name table at `0x800AEBB8` also points at `"LOW PUNCH"` (`0x800AE604`).

## Ordinary-enemy stream

Streams are big-endian 32-bit words, terminated by `0x0000FFFF`, and dispatched for opcodes `0..9` by table `0x800AD7A0`. Common spawn opcodes `0`, `1`, and `9` occupy `0x1C` bytes:

| Offset | Meaning |
|---:|---|
| `+0x00` | Opcode |
| `+0x04` | Raw X; stored as `-(value << 8)` at process `+0x714` |
| `+0x08` | Raw Y; stored as `-(value << 8)` at process `+0x718` |
| `+0x0C` | Raw Z; stored as `value << 8` at process `+0x6F4` |
| `+0x10` | Low 16-bit fighter type; process `+0x6FC` |
| `+0x14` | Low 16-bit remaining/spawn quota |
| `+0x18` | Low signed 16-bit activation/proximity mode |

Opcode `6` is `0x20` bytes: a mask at `+0x04` is tested against `0x802C1140`, then the same six fields occupy `+0x08..+0x1C`. The stream record ordinal indexes eight-byte state at `0x801AE720 + ordinal*8`. Opcodes `3`, `4`, `7`, and `8` set concurrency/count, cooldown, auxiliary `+0x704`, and flag `+0x6F8`; opcode `5` exits. Complete gameplay names for opcodes `1`, `2`, and `9` remain unresolved.

## Auxiliary trigger record (`0x3C` bytes)

The stage overlay scans these at `0x801114F4`, count `0x802E8228`. Center/edge coordinates are at `+0x00/+0x04/+0x08`, extents at `+0x0C/+0x10`, state at `+0x14`, flags/opcode at `+0x18`, and subtype arguments from `+0x1C`. They are activation/script volumes, not the primary ordinary-enemy list.

## Native UI render node (`0x58` bytes)

The node is 22 words. Four vertex X/Y pairs occur at `+0x08/+0x0A`, `+0x18/+0x1A`, `+0x28/+0x2A`, and `+0x38/+0x3A`; per-vertex RGBA words are at `+0x14`, `+0x24`, `+0x34`, and `+0x44`. Allocation is `0x8002018C` and submission is `0x8001EAE4`.

## BGR555 palettes

N64 source colors are 16-bit BGR555 values with a preserved high control/alpha bit. Sub-Zero's 64-color source TLUT begins at ROM `0x78E16C`; clothing entries are indices `0x21..0x3F`. Those indices define the mapped clothing-transform range; other palettes require independent mappings.

## Native image dispatch

**Static-confirmed.** MKMSZ image decoder `0x8000322C` selects the compression type from header byte `+3` (the low byte of the big-endian header word), masked with `0x3F`.

- Type `0` is raw and returns `src + 4`; a type-0 wrapper therefore requires the low header byte to remain zero.
- Fighter type `5` uses exact header `0x05000000` and dispatches through `0x80003314 -> 0x80065E00`.
- Type `5` is distinct from ordinary embedded-image type `4`.

**Static-confirmed (2026-11-09).** The jump table at `0x800A9FB8` gives the other types:
- type `2` (`0x8000339C`): run-length coding. The 24-bit little-endian size in header bytes `0..2` includes the header. A control byte `n >= 0` copies `n + 1` literal bytes; `n < 0` repeats the next byte `1 − n` times.
- type `4` (`0x80003428`): the 1024-byte ring at `0x802E7E20` is **not** cleared between images, and output byte `k` lands at ring index `(1 + k) & 0x3FF`. A self-contained encoding therefore only references bytes of the same image (distance at most 1024) and never uses ring index 0, which is the end token. `fighter_import.effects.encode_type4` follows this rule, and its output decodes identically from any stale ring (Implementation/CI-confirmed; Runtime-confirmed in Sektor rocket proofs v39–v41).
- types `1` and `3` return the output buffer without decoding.

Decoded output goes to a per-frame scratch cursor `0x800EEB8C`, which is reset each frame from `*0x80112014` (`0x802C1C00` in the gameplay setters, a buffer up to `0x802D0E34`) and advanced 4-aligned after each decode. Raw type 0 needs no scratch. The render pass `0x800185B8` writes the decoded pointer back into the actor's own frame record (`+0x7C`), not into the resource.

Donor-specific source codecs and conversion pipelines are documented in [MKT fighter asset translation](MKT-Fighter-Asset-Translation).

## Native fighter image type 5

**Static-confirmed; generated fighter use is Runtime-confirmed on bounded Sektor proof routes.** Stock Sub-Zero fighter frames in global file ID `0x87` predominantly use native image type `5`.

The type-5 wrapper is:

| Offset | Meaning |
|---:|---|
| `+0x00` | Exact header `0x05000000` |
| `+0x04` | Signed image-relative pointer to the type-5 model/dictionary table |
| `+0x08` | Packed decode dimensions, high 16 bits height / low 16 bits width |
| `+0x0C` | Compressed bitstream |

The Type-5 switch arm at `0x80003314` (inside the decoder dispatch function, not a separate function entry) resolves the table pointer and calls `0x80065E00`. The output arena reservation is `align4(width) * align2(height)`. A fighter's visible descriptor dimensions may remain unpadded while the type-5 backing buffer uses decoder-aligned dimensions.

The table begins with `u16 rows_per_block` and `u16 model_count`, followed by 104-byte model entries. Stock Sub-Zero's main table at file-`0x87` offset `+0x14AC` begins `0002 0004`: two rows per block and four models. A model contains:

- a pattern-table relative offset;
- bits per pixel;
- 13 normal-code extra-bit counts;
- three zero-run extra-bit counts;
- 13 pattern-index bases;
- three zero-run bases.

The decoder consumes the stream MSB-first. The first 6 bits select the model. Each output unit is a `rows_per_block x 4` pixel block; stock fighter data uses two rows, so ordinary blocks are `2x4` pixels. A 4-bit symbol below 13 selects a normal pattern-index class. Symbols `13..15` encode transparent-block runs. Generated streams use the zero-run relation `zero_base + extra + 1` blocks. Pattern entries store the block's palette indices packed at the selected model's bit depth.

### Stable generation and packing constraints

- Multiple model records may point to the same physical pattern table while retaining independent normal-class widths/bases and transparent-run classes. The model selector, not physical dictionary duplication, defines the entropy model.
- Generated fighter shapes must begin on a 4-byte boundary. Unaligned generated shape records are known unsafe.
- MKMSZR generated-fighter encoders currently require every normal-pattern class width to satisfy `normal_bits >= 1`. Zero-bit normal classes are not established as native-decoder-safe; the guarded requirement is intentionally stronger than the software decoder alone requires.
- For lossless generated assets, the build independently decodes every emitted stream and requires exact equality with the selected aligned indexed-pixel target buffer before writing the proof ROM.
- Decode dimensions, visible fighter dimensions, and source-row storage pitch are separate concepts and must not be conflated.

Sektor-specific encoder benchmarks, donor conversion history, palette binding, proof-version storage results, and whole-resource packing policy are owned by [MKT fighter asset translation](MKT-Fighter-Asset-Translation).

## Fighter animation script grammar

**Static-confirmed (clean ROM disassembly, 2026-11-07).** Fighter animation scripts are interpreted by `0x800304C0`. The current controller is global `0x802ECE20`, its script cursor is controller `+0x6E4`, and the interpreted actor's resource base is actor `+0x98`. Fighter file `0x87` begins with primary table 0 (65 words at `+0x000`) and secondary table 1 at `+0x104`; selector `0x8002FE54` performs no bounds check, so table-0 index `0x41+n` aliases table-1 index `n`.

Scripts are big-endian 32-bit words. Each `0x800304C0` call consumes control words until it shows one frame or reaches a terminator:

- **`0`** — end of the current phase; returns `0x4002`. A terminator is **not necessarily the end of the physical script**. Host action code may keep advancing past it into later phases. For example, the stock Ice script at `+0xDA0` places token `0x0B` after a `0` terminator, and the Ice action consumes it with a later advance. Any rewrite must preserve the number and order of phases that the host action code consumes.
- **`1..16`** — control tokens, below.
- **any value above 16** — a frame-record offset relative to actor `+0x98`, bound through `0x8001BDA0`; returns `0x4001`.

| Token | Operand words | MKMSZ semantics |
|---:|---:|---|
| `1` | 1 | Jump: cursor = actor `+0x98` + operand; continue |
| `2` | 0 | Horizontal flip: `0x8003188C` toggles actor `+0x8C bit 0x10` and refreshes the frame |
| `3` | 1 | X offset: signed low halfword × 80/100 → `0x80031208(actor, x, 0)` |
| `4` | 1 | XY offset: signed high halfword × 80/100, signed low halfword × 85/100 → `0x80031208` |
| `5` | 1 | Show frame at base + operand through `0x8001BDA0`; returns `0x8001` (distinct from `0x4001`; consumer meaning Pending) |
| `6` | 1 (+ callback-owned) | Callback: index into the 9-entry pointer table at `0x8009F95C` (index `0` is a no-op). Callbacks 1 and 2 consume one additional word |
| `7` | 1 | Operand skipped (no effect) |
| `8` | 2 | Type-conditional jump: if operand 1 == actor `+0x78` (fighter type), cursor = base + operand 2; otherwise both are skipped |
| `9` | 0 | Vertical flip: `0x800318B8` toggles actor `+0x8C bit 0x20` and refreshes the frame |
| `10` | 1 | Partner-relative placement: sets actor `+0xF0=1`; X (high halfword × 80/100, mirrored when facing bit `0x10` is set) and Y (low halfword × 85/100) are placed relative to the actor at controller `+0x63C` |
| `11` | 1 | Secondary resource actor: `0x80030974` constructs a resource-backed actor from the operand entry (`0x80034510`), binds the **fixed Ice palette record `0x800B1A24`** through `0x8001C528`, stores it at controller `+0x714/+0x648`, copies owner position/facing/flags and inserts it through `0x80024650` |
| `12` | 0 | Helper step: make controller `+0x648` current at `+0x714`, align it to the owner through `0x80031394`, recursively run `0x800304C0` on it, restore `+0x6E0`; continue |
| `13` | 0 | No-op |
| `14` | 0 | As token 12, but returns `0x4001` (counts as the shown frame) |
| `15` | 1 | Operand skipped (no effect) |
| `16` | 2 | Companion double frame: ensures companion actor controller `+0x650` (created through `0x800245A4` when absent), copies owner colour/flags, binds the companion frame (operand 1) and the owner frame (operand 2); returns `0x4001` |

On entry, `0x800304C0` clears actor `+0xF0`. For the player actor, any first word other than token `16` hides an existing companion by setting companion `+0x64 bit 0x20`, unless global `0x8009F744` is set.

The callback table at `0x8009F95C`:

| Index | Function | Semantics |
|---:|---:|---|
| `1` | `0x80028BF4` | Consumes one word; its low halfword becomes animation period `+0x6A6` and countdown `+0x6A8` |
| `2` | `0x80028C18` | Consumes one word: gameplay SFX descriptor index for `0x80064C18`, with pan `0x7F` when facing bit `0x10` is clear, otherwise `0` |
| `3` / `4` | `0x800288E0` / `0x800288FC` | Set / clear actor `+0x64 bit 0x2000` |
| `5` / `6` | `0x8002891C` / `0x80028938` | Set / clear actor `+0x64 bit 0x20` |
| `7` | `0x80028958` | Actor `+0x2C -= 0x19000`; for actor type `0x0B` it then wraps the value by `±0x32000` into `[0x5D00, 0x333CB]` |
| `8` | `0x800289FC` | Spawns a class-`0x100` process at `0x80028A24` that builds a resource actor with a randomly chosen variant; identity Pending |
| `9` | `0x800289E0` | Set actor `+0x64 bit 0x100` |

Stock Sub-Zero file `0x87` uses only tokens `1, 2, 3, 5, 6, 10, 11, 16` and callback `1` in its script region `+0x1B0..+0xFF8`. The region decodes linearly with no undecodable words, and re-encoding it reproduces the file byte for byte (`src/mkmszr/fighter_import`). The region ends with code-referenced pointer words at `+0xFC4..+0xFD8` rather than scripts; for example, `+0xFD0` holds `+0xD90`, the rocket/Ice loop loaded by the projectile child. The MKT donor comparison of this grammar is owned by [MKT adapter primitives](MKT-Adapter-Primitives#animation-script-grammar-translation).

## Frame descriptor and the preceding word

**Static-confirmed (2026-11-09); the hazard is Runtime-confirmed (Sektor rocket proofs v35–v39).** A frame word in a script (any value above 16) is the offset of a **shape**: a zero-terminated list of descriptor offsets (one-part shapes are `{descriptor, 0}`). `0x8001BDA0(actor, shape pointer)` binds the first descriptor. A descriptor is three words relative to actor `+0x98`:

| Offset | Meaning |
|---:|---|
| `+0x0` | image offset (a typed image, see [Native image dispatch](#native-image-dispatch)) |
| `+0x4` | width (high halfword), height (low halfword) |
| `+0x8` | anchor x (high halfword), anchor y (low halfword) |

`0x8001BDA0` copies the image pointer and dimensions into the actor's frame record `+0x7C` and computes the anchors from the facing bits `+0x8C & 0x30`. With actor `+0x8C bit 0x40` set, it then reads **the word just before the descriptor**:
- **zero:** the frame uses the actor's texture slot `+0x9C`, and `+0xFA` is incremented, which requests a decode and upload by the render pass;
- **non-zero:** that word is used as the texture slot instead, with no decode request, and the slot record at `0x802E83F0 + word * 0x10` gets `+0x08 = align4(width)` and `+0x0A = height`.

Every stock descriptor checked is preceded by zero (the Ice and rocket entries, `+0x34A58` / `+0x4E6E4`). Generated data must keep that zero word: placing a descriptor straight after other data turns that data into a slot index. Sektor proof v35 put descriptors straight after type-4 images, and an image ending in token bytes `0x86000000` made the bind store into TLB-mapped space, a delayed hang.

## Dynamic gameplay texture-slot record

**Static-confirmed for the fields below.** Dynamic texture IDs `0x200..0x2FF` index 16-byte records at `0x802E83F0 + id*0x10`; backing pointers are stored separately at `0x800ED940[id]`.

| Offset | Meaning | Evidence |
|---:|---|---|
| `+0x00` | format/flags word used by `0x8001F7A8` to choose texture-load path. A fresh allocation writes `(*0x8009A5F0 << 5) | 0x80`. Bits `0x60` select the render mode: `0x8009F6F4[i]` (`0x404240` for all four) and alpha `0x8009F704[i]` = `0x80, 0xC0, 0x40, 0x20`. Bits `0x180 == 0x80` select the byte-copy upload (`0x800202CC`); any other value selects a nibble-swapping copy of `width/2` bytes per row | Static-confirmed |
| `+0x04` | backing-capacity width used by `0x8001C2B4` reuse-fit checks | Static-confirmed |
| `+0x06` | backing-capacity height used by reuse-fit checks | Static-confirmed |
| `+0x08` | current DRAM source-image width; consumed by `0x8001F7A8` when emitting RDP `SetTextureImage` | Static-confirmed |
| `+0x0A` | image/allocation height field; exact downstream ownership beyond allocator bookkeeping is not yet fully cataloged | Static-confirmed field write; semantics bounded |
| `+0x0C` | storage kind. A positive value marks reusable storage: the reuse path returns an inactive record only if `+0x0C > 0` and it fits. Zero marks stack storage: fresh allocation takes an inactive record with `+0x0C == 0` and does not set it | Static-confirmed (allocator and release paths) |
| `+0x0E` | active flag; `1` means active | Static-confirmed |

For a new dynamic allocation, `0x8001C2B4` rounds requested width up to 32 before allocating backing storage and initially writes that aligned width to both `+0x04` and `+0x08`. Its reuse path can return an inactive record whose `+0x04/+0x06` capacity is sufficient **without updating `+0x08`**. Stock image-building callers therefore rewrite `record+0x08` after allocation with the source image's actual DRAM row width. Toasty v23-v37 omitted that caller-owned initialization; see [Toasty visual research](Toasty-Visual-Research).

Fresh storage is taken top-down: `0x800BF2FC` holds the lowest live storage address (reset to `0x80400000` by stage setup `0x8001CA38`). A fresh allocation fails with `-1` if it would go below the texture bump pointer `0x801AE478`, but the bump side `0x8001BF70` has no bounds check against it. Release `0x8001C424` clears `+0x0E`. For stack storage (`+0x0C == 0`) that is the current lowest, it raises `0x800BF2FC` to the lowest remaining active stack storage above it, or to `0x80400000`. Freed storage elsewhere is reclaimed only when everything below it is released. The render pass `0x800185B8` sets `+0x08 = align4(width)` and `+0x0A = height` for each uploaded frame, so a slot must be sized for its largest frame.

**Overflow hazard (Runtime-confirmed through the Sektor composition v05 Toasty corruption).** Nothing limits an upload to the slot's capacity. A frame larger than the slot overwrites the storage allocated just before it, which sits at higher addresses because storage is handed out top-down. Every frame drawn through a slot, including a companion's, must fit that slot's `+0x04/+0x06` capacity ([R4 history](Sektor-Takeover-Proof-History#r4-gameplay-and-the-rope-companion-sektor-builds-v54v58-composition-proofs-v05v09)).
