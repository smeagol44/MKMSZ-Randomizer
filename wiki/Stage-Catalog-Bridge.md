# Bridge stage catalog

> **Scope:** Stage-local catalog for Bridge, compact selector `6` / native stage ID `8`. Shared record grammar, resource notation, evidence labels, and safety rules are owned by [Stage catalogs](Stage-Catalogs). Global materializer/conversion mechanics and proof chronology remain owned by [Global item materialization and solvability](Global-Item-Materialization-and-Solvability).

## Stage identity and evidence

- **Static-confirmed:** all 10 ordinary pickup records, all 25 stock outer slots, and the recognized resource records below are decoded from the clean USA N64 ROM.
- **Runtime-confirmed:** the complete Bridge resource file was byte-matched against captured runtime memory at `0x80243000`.
- **Runtime-confirmed:** representative Bridge ordinary-pickup collection/persistence is established, but all 10 Bridge records have not been individually exhausted one by one in runtime testing.
- Bridge's three icon pickups call stage-qualified overlay VA `0x802EF178`; this address is Bridge-overlay evidence and must not be treated as a globally resident callback identity.
- **Static-confirmed:** Bridge's Health-urn resource family uses external IDs `0x28F..0x292`; matching Health-urn payloads for this family were found in the cross-stage conversion work. The generalized external-to-embedded method and proof chronology remain with the global materialization owner.

## File mapping

| Property | Value |
|---|---:|
| Stage ID | `8` |
| Global resource file ID | `0x27` |
| File-table entry ROM | `0x000A51E4` |
| Resource ROM range | `0x00296140..0x0029A46F` |
| File size | `0x4330` (17200 bytes) |
| File-table flag | `0` |
| Verified runtime base | `0x80243000` |
| Outer slots | `25` |
| Outer-table end | `0x64` |
| First descriptor | `0x64` |
| Empty logical slots | `4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20` |
| Unknown/nonstandard slots | `none` |
| Pickup records | `10` |

## Ordinary pickup records

| # | Decoded identity | ROM base | RDRAM base | X | Y | Z | +0C | +10 type | +14 parameter | +18 callback | +1C | +20 | +24 slot | +28 presentation | +2C collected | Token | Requires |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 1 | Bridge Omega | `0x000BFFD8` | — | `0x00090DDD` | `0x0009A700` | `0x00000000` | `0x00000004` | `0x00000000` | `0x00008000` | `0x802EF178` | `0x00000020` | `0x00000020` | `0` | `0x800B1D18` | `0x00000000` | `bridge-omega` | — |
| 2 | Bridge Rings | `0x000C0008` | — | `0x00154A79` | `0x00002400` | `0x00000000` | `0x00000004` | `0x00000000` | `0x00008001` | `0x802EF178` | `0x00000020` | `0x00000020` | `1` | `0x800B1D18` | `0x00000000` | `bridge-rings` | — |
| 3 | Bridge Arrow | `0x000C0038` | — | `0x002D6D54` | `0x0003E200` | `0x00000000` | `0x00000004` | `0x00000000` | `0x00008002` | `0x802EF178` | `0x00000020` | `0x00000020` | `2` | `0x800B1D18` | `0x00000000` | `bridge-arrow` | — |
| 4 | Health urn | `0x000C0068` | — | `0x002D6D54` | `0x00002D00` | `0x00000000` | `0x00000004` | `0x00000006` | `0x00008000` | `0x800389EC` | `0x00000020` | `0x00000020` | `24` | `0x800B1D38` | `0x00000000` | — | — |
| 5 | Potion | `0x000C0098` | — | `0x000DE7DD` | `0x00002400` | `0x00000000` | `0x00000004` | `0x0000000B` | `0x00000000` | `0x800388FC` | `0x00000020` | `0x00000020` | `23` | `0x800B1BAC` | `0x00000000` | — | — |
| 6 | Herbs | `0x000C00C8` | — | `0x001107AB` | `0x00002400` | `0x00000000` | `0x00000004` | `0x00000001` | `0x00000000` | `0x800389BC` | `0x00000020` | `0x00000020` | `21` | `0x800B1D38` | `0x00000000` | — | — |
| 7 | Extra-life urn | `0x000C00F8` | — | `0x0019F556` | `0x00015B00` | `0x00000000` | `0x00000004` | `0x00000002` | `0x00000000` | `0x80038A1C` | `0x00000020` | `0x00000020` | `22` | `0x800B1D38` | `0x00000000` | — | — |
| 8 | Health urn | `0x000C0128` | — | `0x002335A7` | `0xFFFE3700` | `0x00000000` | `0x00000004` | `0x00000006` | `0x00000000` | `0x800389EC` | `0x00000020` | `0x00000020` | `24` | `0x800B1D38` | `0x00000000` | — | — |
| 9 | Health urn | `0x000C0158` | — | `0x00243C9F` | `0xFFFE3700` | `0x00000000` | `0x00000004` | `0x00000006` | `0x00000000` | `0x800389EC` | `0x00000020` | `0x00000020` | `24` | `0x800B1D38` | `0x00000000` | — | — |
| 10 | Health urn | `0x000C0188` | — | `0x0025C713` | `0xFFFE3700` | `0x00000000` | `0x00000004` | `0x00000006` | `0x00000000` | `0x800389EC` | `0x00000020` | `0x00000020` | `24` | `0x800B1D38` | `0x00000000` | — | — |

## Pickup-to-resource usage

| ROM base | Callback | Parameter | Slot | Presentation |
|---:|---:|---:|---:|---:|
| `0x000BFFD8` | `0x802EF178` | `0x00008000` | 0 | `0x800B1D18` |
| `0x000C0008` | `0x802EF178` | `0x00008001` | 1 | `0x800B1D18` |
| `0x000C0038` | `0x802EF178` | `0x00008002` | 2 | `0x800B1D18` |
| `0x000C0068` | `0x800389EC` | `0x00008000` | 24 | `0x800B1D38` |
| `0x000C0098` | `0x800388FC` | `0x00000000` | 23 | `0x800B1BAC` |
| `0x000C00C8` | `0x800389BC` | `0x00000000` | 21 | `0x800B1D38` |
| `0x000C00F8` | `0x80038A1C` | `0x00000000` | 22 | `0x800B1D38` |
| `0x000C0128` | `0x800389EC` | `0x00000000` | 24 | `0x800B1D38` |
| `0x000C0158` | `0x800389EC` | `0x00000000` | 24 | `0x800B1D38` |
| `0x000C0188` | `0x800389EC` | `0x00000000` | 24 | `0x800B1D38` |

## Outer resource slots

| Slot | Name | Outer offset | Format | Frames | Pickup users |
|---:|---|---:|---|---:|---:|
| 0 | Fortress icon, omega | `0x64` | embedded-data-bundle | 8 | 1 |
| 1 | Fortress icon, rings | `0x8C` | embedded-data-bundle | 8 | 1 |
| 2 | Fortress icon, arrow | `0xB4` | embedded-data-bundle | 8 | 1 |
| 3 | Non-pickup/unknown resource | `0xDC` | zero-terminated-record-list | 14 | 0 |
| 4 | Unused logical slot | `0` | empty | — | 0 |
| 5 | Unused logical slot | `0` | empty | — | 0 |
| 6 | Unused logical slot | `0` | empty | — | 0 |
| 7 | Unused logical slot | `0` | empty | — | 0 |
| 8 | Unused logical slot | `0` | empty | — | 0 |
| 9 | Unused logical slot | `0` | empty | — | 0 |
| 10 | Unused logical slot | `0` | empty | — | 0 |
| 11 | Unused logical slot | `0` | empty | — | 0 |
| 12 | Unused logical slot | `0` | empty | — | 0 |
| 13 | Unused logical slot | `0` | empty | — | 0 |
| 14 | Unused logical slot | `0` | empty | — | 0 |
| 15 | Unused logical slot | `0` | empty | — | 0 |
| 16 | Unused logical slot | `0` | empty | — | 0 |
| 17 | Unused logical slot | `0` | empty | — | 0 |
| 18 | Unused logical slot | `0` | empty | — | 0 |
| 19 | Unused logical slot | `0` | empty | — | 0 |
| 20 | Unused logical slot | `0` | empty | — | 0 |
| 21 | Herbs | `0x118` | embedded-data-bundle | 8 | 1 |
| 22 | Extra-life urn | `0x140` | embedded-data-bundle | 8 | 1 |
| 23 | Potion | `0x57C` | external-resource-id-bundle | 8 | 1 |
| 24 | Health urn | `0x514` | external-resource-id-bundle | 4 | 4 |

## Recognized bundle/list records

| Slot | Frame | Record | Storage | Resource/data value | Inferred end | Dimensions words |
|---:|---:|---:|---|---:|---:|---|
| 0 | 0 | `0x334` | embedded-data | `0x29A0` | `0x2A38` | `0x00120012` / `0x00080008` |
| 0 | 1 | `0x348` | embedded-data | `0x2A38` | `0x2AF0` | `0x00120012` / `0x00080008` |
| 0 | 2 | `0x35C` | embedded-data | `0x2AF0` | `0x2BC4` | `0x00100012` / `0x00070008` |
| 0 | 3 | `0x370` | embedded-data | `0x2BC4` | `0x2C7C` | `0x000E0012` / `0x00060008` |
| 0 | 4 | `0x384` | embedded-data | `0x2C7C` | `0x2D0C` | `0x000E0012` / `0x00060008` |
| 0 | 5 | `0x398` | embedded-data | `0x2D0C` | `0x2DB8` | `0x000E0012` / `0x00060008` |
| 0 | 6 | `0x3AC` | embedded-data | `0x2DB8` | `0x2E7C` | `0x00100012` / `0x00070008` |
| 0 | 7 | `0x3C0` | embedded-data | `0x2E7C` | `0x2F40` | `0x00120012` / `0x00080008` |
| 1 | 0 | `0x3D4` | embedded-data | `0x2F40` | `0x2FE4` | `0x0012000E` / `0x00080007` |
| 1 | 1 | `0x3E8` | embedded-data | `0x2FE4` | `0x30D4` | `0x0015000E` / `0x000A0007` |
| 1 | 2 | `0x3FC` | embedded-data | `0x30D4` | `0x31F4` | `0x0018000E` / `0x000B0007` |
| 1 | 3 | `0x410` | embedded-data | `0x31F4` | `0x32F8` | `0x0015000E` / `0x00090007` |
| 1 | 4 | `0x424` | embedded-data | `0x32F8` | `0x33C0` | `0x0012000E` / `0x00080007` |
| 1 | 5 | `0x438` | embedded-data | `0x33C0` | `0x34D0` | `0x0016000E` / `0x000B0007` |
| 1 | 6 | `0x44C` | embedded-data | `0x34D0` | `0x35EC` | `0x0018000E` / `0x000B0007` |
| 1 | 7 | `0x460` | embedded-data | `0x35EC` | `0x36DC` | `0x0015000E` / `0x00090007` |
| 2 | 0 | `0x474` | embedded-data | `0x36DC` | `0x3724` | `0x00040013` / `0x0001000A` |
| 2 | 1 | `0x488` | embedded-data | `0x3724` | `0x37AC` | `0x00080013` / `0x0003000A` |
| 2 | 2 | `0x49C` | embedded-data | `0x37AC` | `0x3874` | `0x000D0013` / `0x0006000A` |
| 2 | 3 | `0x4B0` | embedded-data | `0x3874` | `0x3954` | `0x00100013` / `0x0007000A` |
| 2 | 4 | `0x4C4` | embedded-data | `0x3954` | `0x3A24` | `0x00120012` / `0x0008000A` |
| 2 | 5 | `0x4D8` | embedded-data | `0x3A24` | `0x3AFC` | `0x00100013` / `0x0007000A` |
| 2 | 6 | `0x4EC` | embedded-data | `0x3AFC` | `0x3BBC` | `0x000D0013` / `0x0005000A` |
| 2 | 7 | `0x500` | embedded-data | `0x3BBC` | `0x3C50` | `0x00080013` / `0x0003000A` |
| 3 | 0 | `0x208` | embedded-data | `0x644` | `0x96C` | `0x00280024` / `0x00160016` |
| 3 | 1 | `0x208` | embedded-data | `0x644` | `0x96C` | `0x00280024` / `0x00160016` |
| 3 | 2 | `0x21C` | embedded-data | `0x96C` | `0xD70` | `0x002E0028` / `0x001A0019` |
| 3 | 3 | `0x21C` | embedded-data | `0x96C` | `0xD70` | `0x002E0028` / `0x001A0019` |
| 3 | 4 | `0x230` | embedded-data | `0xD70` | `0x1248` | `0x00320031` / `0x001C001B` |
| 3 | 5 | `0x230` | embedded-data | `0xD70` | `0x1248` | `0x00320031` / `0x001C001B` |
| 3 | 6 | `0x244` | embedded-data | `0x1248` | `0x1740` | `0x00330036` / `0x001D001E` |
| 3 | 7 | `0x244` | embedded-data | `0x1248` | `0x1740` | `0x00330036` / `0x001D001E` |
| 3 | 8 | `0x258` | embedded-data | `0x1740` | `0x1BC0` | `0x00370039` / `0x00210021` |
| 3 | 9 | `0x258` | embedded-data | `0x1740` | `0x1BC0` | `0x00370039` / `0x00210021` |
| 3 | 10 | `0x26C` | embedded-data | `0x1BC0` | `0x1F4C` | `0x003A0039` / `0x00230023` |
| 3 | 11 | `0x26C` | embedded-data | `0x1BC0` | `0x1F4C` | `0x003A0039` / `0x00230023` |
| 3 | 12 | `0x280` | embedded-data | `0x1F4C` | `0x2158` | `0x00380039` / `0x00220026` |
| 3 | 13 | `0x280` | embedded-data | `0x1F4C` | `0x2158` | `0x00380039` / `0x00220026` |
| 21 | 0 | `0x294` | embedded-data | `0x2158` | `0x223C` | `0x00110017` / `0x0008000F` |
| 21 | 1 | `0x2A8` | embedded-data | `0x223C` | `0x233C` | `0x00110017` / `0x0008000F` |
| 21 | 2 | `0x2BC` | embedded-data | `0x233C` | `0x244C` | `0x00100017` / `0x0007000F` |
| 21 | 3 | `0x2D0` | embedded-data | `0x244C` | `0x2564` | `0x00100017` / `0x0008000F` |
| 21 | 4 | `0x2E4` | embedded-data | `0x2564` | `0x2688` | `0x00110017` / `0x0008000F` |
| 21 | 5 | `0x2F8` | embedded-data | `0x2688` | `0x27A8` | `0x00100017` / `0x0007000F` |
| 21 | 6 | `0x30C` | embedded-data | `0x27A8` | `0x28B4` | `0x00100017` / `0x0008000F` |
| 21 | 7 | `0x320` | embedded-data | `0x28B4` | `0x29A0` | `0x00100017` / `0x0008000F` |
| 22 | 0 | `0x168` | embedded-data | `0x3C50` | `0x3D38` | `0x00110018` / `0x0008000D` |
| 22 | 1 | `0x17C` | embedded-data | `0x3D38` | `0x3E18` | `0x00110018` / `0x0008000D` |
| 22 | 2 | `0x190` | embedded-data | `0x3E18` | `0x3EEC` | `0x00100018` / `0x0007000D` |
| 22 | 3 | `0x1A4` | embedded-data | `0x3EEC` | `0x3FB0` | `0x00100018` / `0x0007000D` |
| 22 | 4 | `0x1B8` | embedded-data | `0x3FB0` | `0x4060` | `0x000F0018` / `0x0007000D` |
| 22 | 5 | `0x1CC` | embedded-data | `0x4060` | `0x4108` | `0x000F0018` / `0x0008000D` |
| 22 | 6 | `0x1E0` | embedded-data | `0x4108` | `0x41CC` | `0x00100018` / `0x0008000D` |
| 22 | 7 | `0x1F4` | embedded-data | `0x41CC` | `0x4330` | `0x00110018` / `0x0008000D` |
| 23 | 0 | `0x5A4` | external-resource-id | `0x27F` | `` | `0x00110017` / `0x0008000F` |
| 23 | 1 | `0x5B8` | external-resource-id | `0x280` | `` | `0x00110017` / `0x0008000F` |
| 23 | 2 | `0x5CC` | external-resource-id | `0x281` | `` | `0x00100017` / `0x0007000F` |
| 23 | 3 | `0x5E0` | external-resource-id | `0x282` | `` | `0x000F0017` / `0x0007000F` |
| 23 | 4 | `0x5F4` | external-resource-id | `0x283` | `` | `0x000F0017` / `0x0007000F` |
| 23 | 5 | `0x608` | external-resource-id | `0x284` | `` | `0x000F0017` / `0x0007000F` |
| 23 | 6 | `0x61C` | external-resource-id | `0x285` | `` | `0x00100017` / `0x0008000F` |
| 23 | 7 | `0x630` | external-resource-id | `0x286` | `` | `0x00100017` / `0x0008000F` |
| 24 | 0 | `0x52C` | external-resource-id | `0x28F` | `` | `0x00110011` / `0x00070009` |
| 24 | 1 | `0x540` | external-resource-id | `0x290` | `` | `0x00100011` / `0x00060009` |
| 24 | 2 | `0x554` | external-resource-id | `0x291` | `` | `0x000F0011` / `0x00060009` |
| 24 | 3 | `0x568` | external-resource-id | `0x292` | `` | `0x00100011` / `0x00070009` |

## Bridge-specific notes, constraints, and stage-local evidence

- **Checkpoint/progression static closure (2026-09-29):** Bridge pickup callback `0x802EF178` is award-only: on the pickup path it inserts inventory ID `parameter + 0x1D` and plays pickup sound, with no direct `0x80062D60` request and no `0x802C18F8` write. Native use-time completion is separate at `0x80071FE8`, shared by IDs `0x1D..0x1F`; when the stage gate is active and all three Bridge icons are owned, it commits `0x802C0D54 = 7` and calls `0x8007EF30`. Stock tests ownership only in LIVE; the four-box correction preserves the stage gate/completion action but scans the contiguous 40-word authoritative backing inventory so the three icons may reside in different boxes. **Runtime-confirmed bounded in v03:** with the real production box-switch path active, the maintainer manually verified the three Bridge icons across separate boxes; the positive control completed the Bridge use action and the matched negative control with one icon absent did not. v03 used trigger-dispatch subtype `9` only for proof placement and bypassed the unchanged physical use-site gate, so the confirmed claim is the corrected 40-slot ownership test. No Bridge checkpoint-suppression patch is indicated by current static evidence.
- Stock Bridge has **17 empty logical outer slots**, selectors `4..20`, in the 25-word table. This is **Static-confirmed selector-table capacity only**; it is not evidence of 17 free physical payload regions, unused RDRAM, or production-safe allocation space.
- Slots `21` and `22` are embedded Herbs and Extra-life-urn bundles. Slot `23` is Potion using external IDs `0x27F..0x286`; slot `24` is Health urn using external IDs `0x28F..0x292`.
- **Matching external-family evidence — Static-confirmed:** Bridge contains Health-urn payloads matching the same `0x28F..0x292` family used by Water and Fire. The preserved extracted raw payload lengths are `340, 272, 272, 272` bytes; the conversion/round-trip interpretation and runtime proof belong to [Global item materialization and solvability](Global-Item-Materialization-and-Solvability), not this stage page.
- No Bridge-specific runtime cross-stage materialization proof is established by that payload match. It is static source/resource evidence only.
- **Bit-15 activation-gate closure (2026-10-01, Static-confirmed):** the raw `0x8000` bit on Omega, Rings, Arrow, and the first Health urn is destination-record activation state. Pickup-manager setup consumes raw `+0x14 & 0x8000` before callback dispatch, while the callback receives only `+0x14 & 0x7FFF`. Bridge stage scripts later clear bit 15 on these exact records and dynamically rewrite their X coordinate to the live event position. Therefore this bit must stay attached to the physical destination record when rewards are randomized; it must not travel with the logical reward.
- **Bridge selector/checkpoint census (2026-10-01, Static-confirmed):** raw Bridge overlay file `0x9B` (ROM `[0xBAF60,0xC0330)`, runtime base `0x802ECE30`) directly writes selectors `3/5/7/9/10` plus one initialization-time `selector += 1`. Scene-trigger dispatcher `0x802ED888` owns the `3/5/7/9` branches; selector `10` belongs to a later Bridge scripted route that also requests `0x80062D60`. Permanent stage-8 routine `0x8006D69C` supplies interleaved selector/checkpoint states `4/6/8` and advances the dynamic pickup gates. No ordinary Bridge pickup callback is one of these selector writers.
- **Bridge dynamic ordinary locations (2026-10-01, Static-confirmed):** permanent stage-8 transitions pair selector `4` with Rings activation, selector `6` with the gated Health urn, and selector `8` with Arrow activation; each branch clears that destination record's bit 15 and copies the current event/player X into the record X field. The selector-10 Bridge script similarly clears Omega's bit 15 and rewrites Omega X. These are stage-owned location activation effects, not logical reward semantics.
- **Accepted Bridge destination contract (2026-10-01):** Bridge's ten-step selector/checkpoint ladder remains entirely native stage/script ownership; **no ordinary Bridge pickup requires a checkpoint wrapper**. Logical Omega/Rings/Arrow remain checkpoint-free and completion remains separately owned by `0x80071FE8`. Randomization must preserve the stock destination bit-15 activation gate on Bridge records 1-4 (Omega, Rings, Arrow, first Health urn), while leaving destination position/collected state attached to the record. The other six ordinary Bridge records have no identified destination gate/checkpoint side effect.
- Occupied slot `3` is a 14-record zero-terminated list with no user among the ten ordinary pickup records. It remains protected from reuse until non-pickup actor/script references are resolved.
- Current Bridge-specific open points are therefore bounded: slot `3` reuse remains unproven, and the static matching-payload result does not establish Bridge as a runtime-validated foreign-item destination. The ordinary pickup checkpoint/activation ownership needed by the global materializer is statically closed.

## Scenery workload and the start slowdown (2026-12-11)

Owner report (2026-12-11): Bridge slows down even in the vanilla game, worst just past the first grunt and on the lower platform under the start. The earlier compact-grunt negative control (`MKMSZR_pris-grunt-ci4_bridge-proof_v01.z64`, see [Enemy randomization](Enemy-Randomization)) already showed that grunt resources are not the cause.

- **Static-confirmed renderer path.** Stage scenery is a 3D scene file (Bridge file `0x28`; scene format in [Data structures and encodings](Data-Structures-and-Encodings#stage-scene-file-and-camera-cell-tree-2026-12-11)). Each frame, world-mesh renderer `0x80019C24` picks the one camera cell of the scene's spatial tree and, for **every object listed in that cell**, transforms all of the object's vertices on the CPU (`0x8001A3B0`: float matrix multiply plus a `div.s` per vertex) and then walks all its faces (`0x8001ACF4`: backface and screen-edge test per face). There is no per-object off-screen test before this work; faces are only rejected one by one after every vertex has been projected.
- **Static-confirmed Bridge is the worst stage for this.** Bridge's tree has depth 8 (256 cells of about `2125 x 466` units) where the other stages use depth 10..12, so its cells are large and list many objects far off-screen (the camera sees roughly ±600 units). Worst-cell work per stage (objects / vertices / faces): Bridge `112 / 4411 / 3201`; Wind `3010` vertices; Earth `2135`; Fortress `2078`; Fire `1998`; Temple `1950`; Prison `1709`; Water `1693`. The hottest Bridge cells are x `443..2568` across y `-640..1691` (`2945..4411` vertices), i.e. exactly the deck past the first grunts (spawns at x `-1304`, `-430`, `1144`) and the platform below; a second hotspot is x `6818..11068` (about `3600` vertices).
- **Hypothesis / strong inference:** the slowdown is the CPU cost of transforming and testing these off-screen objects, pushing the ~30 Hz main loop (`0x80014280` waits for two retraces) past its budget. Not measured on hardware; RDP fill cost could also contribute.
- **Proof v01 (Runtime-confirmed bounded, owner 2026-12-11, Bridge start past the first grunt: "It's amazing. It's super smooth now"; other stages not reported):** `Experimental/WorldCullProofs/MKMSZR_build_world-cull_proof_v01.py` hooks the stock gate read at `0x8001A144` and skips whole objects whose bounding sphere is outside the same screen edges `0x8001ACF4` uses (sphere radius computed once per object from its vertex array; special mesh actors, flag `+0x38 & 0x100` objects and animated objects are always drawn the stock way). Static check `check_world-cull_v01.py` runs the payload in the MIPS evaluator against the real scenes of all eight stages: **0 objects skipped that stock would have drawn**; skipped work at Bridge start deck `51.5%` and below platform `62.6%` (Bridge whole stage `48.9%`, other stages `1.7..28.7%`). Outputs and the matched control are recorded in [Runtime validation status](Runtime-Validation-Status).
- **Save-state readout (2026-12-11, owner's Mupen64Plus saves; RDRAM read statically):** both saves sit in leaf `9` (camera x `2756` control, `2678` proof; y `65`; camera offset z `645`) with 56 listed objects. Control: 56 objects, `2737` vertices / `2081` faces transformed; projected box `2451 x 5518` px (the height comes from object `564`, about `9900` units below the camera). Proof: 29 objects drawn, 27 skipped, `1498` vertices / `1155` faces (about 45% less); projected box `2297 x 400` px (kept objects such as the deck still extend past the screen edges, and their off-screen faces are rejected one by one as in stock). Skip verdicts were recomputed from the payload's radius cache in the proof save, whose 56 values all match the builder's formula. In the main path the scene objects use only their own matrix plus the camera offset `0x802C0F6C..0x802C0F74` (no camera rotation; `0x800710F0` / `0x80071088`). The scene file sits at `0x801FD398` in these saves; `0x802E6E40` held a later special-mesh tree, not Bridge's (`0x80228FBC`).
- The proof cannot remove the stock work of objects that really are on screen, so it reduces but may not remove the slowdown. Production would need a reallocated stub and payload home (see [Memory and allocation map](Memory-and-Allocation-Map)).

## Related owners

- [Stage catalogs](Stage-Catalogs) — shared schema, notation, safety rules, catalog lineage, and eight-stage index.
- [Data structures and encodings](Data-Structures-and-Encodings) — ordinary `0x30`-byte record grammar.
- [Resource and overlay system](ROM-Overlay-and-Resource-Map) — global file-table, loader, overlay, and selector/resource grammar.
- [Memory and allocation map](Memory-and-Allocation-Map) — literal ROM/RDRAM ownership, lifecycle, and proof/production allocation boundaries.
- [Address and patch-site registry](Address-and-Patch-Site-Registry) — exact guarded ROM edit sites.
- [Pickups and stage-local randomization](Pickups-and-Item-Randomization) — current production ordinary-pickup behavior and modeled stage dependencies.
- [Global item materialization and solvability](Global-Item-Materialization-and-Solvability) — external-resource interpretation/conversion, extension-selector/materializer mechanics, planner/deduplication, solver rules, and proof chronology.
- [Persistence, inventory, and lifecycle](Persistence-Inventory-and-Lifecycle) — collected-state persistence and stage-transition lifecycle.
