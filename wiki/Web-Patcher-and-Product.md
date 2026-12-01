# Web patcher and product behavior

## Shared core

The browser frontend and developer CLI are configuration shells around `src/mkmszr/patcher.py`. The same `RandomizerConfig`, ROM validation, patch modules, output CRC update, deterministic seed behavior, and byte guards apply in both environments.

The shared patch core installs the accepted native GAME SETTINGS frontend with five in-game preferences — `TURN`, `ATTACK`, `SPECIALS`, `JUMP`, and `RUN` — plus `EXIT`. These are **in-game** preferences, not browser/CLI build options. Their accepted gameplay and durable-state meanings are owned by [Native HUD and UI](Native-HUD-and-UI) and [Player actions and special moves](Player-Actions-and-Special-Moves): `ATTACK: CLASSIC/MODERN` replaces the historical `COMBOS: CLASSIC/ASSIST`, and `RUN: HOLD/AUTO` is available. `JUMP: BUTTON` is editable only when ATTACK and SPECIALS are both MODERN; it returns to DPAD when either prerequisite is disabled.

The browser build compiles the Python package to a wheel and serves it with the static `web/` application. The user supplies the ROM locally; the repository and deployed site do not contain copyrighted ROM data.

The browser runs Pyodide inside a dedicated Web Worker so the page remains responsive while the CPU-heavy patch pipeline executes. Selecting the MKMSZ target immediately sends the file to that worker for the same Python `RomImage.from_bytes(..., require_clean=True)` validation used by the shared core; the worker keeps the validated canonical source image in memory. Patching then starts from a fresh copy of that already-validated image, avoiding a second clean-ROM SHA-256/byte-order pass in the browser while leaving the CLI validation path unchanged. The optional MKT Rev. 2 donor is likewise validated and cached on selection.

## Inputs and output guarantees

The web patcher is organized around an explicit **patch target**, not a list of every research or donor image the project may someday use.

Current supported web target:

- **Nintendo 64** — clean MKMSZ USA Rev. 0 is the patch target. Standard `.z64` (big-endian), `.v64` (byte-swapped), and `.n64` (little-endian 32-bit-word) serializations are accepted. Detection uses the first four ROM bytes rather than the filename extension; input is normalized to canonical big-endian `.z64` before the existing clean-ROM SHA-256 and patch guards run. Generated output remains canonical `.z64`.
- **MKT N64 donor** — Mortal Kombat Trilogy (USA) Rev. 2 big-endian `.z64` is optional. When supplied, it is read locally as a donor source for supported donor-backed features; the donor itself is never patched.
- **PlayStation** — listed as planned in ROM requirements. There is no PS1 file picker until a PS1 patch pipeline exists; future labels use **ISO**, not ROM.

The default web workflow requires only the MKMSZ N64 target. The MKT N64 donor is presented as an optional second file and should remain optional unless a future user-selected feature explicitly requires it. Additional donors should appear only when an enabled feature genuinely needs them.

- Clean USA Rev. 0 big-endian `.z64` target only.
- A new output is produced; the CLI refuses in-place patching and existing-output overwrite.
- Browser target/donor validation begins immediately on file selection and displays the validated SHA-256 before patching can start. Both file controls support click/browse and drag/drop presentation; validated MKT donors explicitly show that donor-backed Toasty visual/audio and seeded Temple intro audio are enabled.
- The browser shows Game files, Fighter & title, Seed & modes, Randomizer Features, Run Settings, Default Game Settings, and Debug options in a three-column desktop layout. All settings groups are visible by default, with optional disclosures for explanations and conditional inputs for custom outfit color and Fortress power counts. On narrow screens the panels stack. Default Game Settings show the currently selected native control values, including `TOGGLE` for Turn when Turn Lock is disabled.
- The header's ice shards drift at different speeds, with small splinters rising behind them. With reduced motion enabled, the header is static.
- A live Build Summary reflects seed, outfit, randomizer features, run settings, and initial GAME SETTINGS before patching; the seed field also exposes Randomize and Copy actions.
- During a browser build, an indeterminate progress bar stays animated on the main thread while an 80-message MKMSZR/Mortal Kombat/gaming flavor deck is shuffled and consumed without repeats; messages advance every 3.6 seconds, and only after all 80 are used is the deck reshuffled. These messages are presentation only; failures still surface the actual Python/worker diagnostic text and stack trace.
- Successful builds present a dedicated completion card with seed copy, primary ROM-save action, return-to-settings action, and collapsible technical SHA/CRC details. The blue and cyan layout uses compact rows and visible on/off labels.
- Seed is trimmed; absent seed becomes a random 64-bit hex value.
- CLI output reports applied modules, notes, CRC1/CRC2, and SHA-256. The browser completion panel intentionally stays product-facing and reports only target, seed, SHA-256, and CRC1/CRC2 rather than enumerating internal patch modules or discovery-oriented features.
- Pickup layout, progression-reward selection, optional power-order shuffle, boot phrase, and seeded palette use independent deterministic domains.

## Current configuration surface

| Option | Behavior |
|---|---|
| Seed | Drives global pickup layouts, boot phrase, seeded palette, and donor-backed Temple intro audio through isolated namespaces |
| Outfit `vanilla` | Leaves source clothing TLUT and the accepted icy-blue title palette unchanged |
| Presets / red / green | Applies fixed hue behavior |
| `rainbow` | Runtime-confirmed 64-phase clothing hue cycle; fixed five-hue title word/edition treatment (the title itself does not animate) |
| `seeded` | Deterministic seed-derived clothing color; **browser default** |
| `hue` | Requires explicit degrees |
| `rgb` | Requires `RRGGBB` or `#RRGGBB` |
| Title character | Temporary freeform uppercase name, default `SUB-ZERO`, max 12 characters; in the browser it follows the chosen fighter (`SEKTOR` for Sektor, `REPTILE` for Reptile) unless the user typed their own name, and stays editable; patcher appends ` EDITION` and rasterizes it into the typeset CI8 title. Its 16-color palette follows every non-vanilla outfit color option, including the same seed-derived hue for `seeded`; `rainbow` uses a fixed multicolor title. See [Presentation and branding](Presentation-and-Branding). |
| Fighter | Default **Sub-Zero**. **Sektor** and **Reptile** are imported from the MKT donor (`RandomizerConfig.fighter`, CLI `--fighter sektor` / `--fighter reptile` with `--mkt-rom`); picked in the "Swap character" window, enabled only with a validated donor. An imported fighter locks Specials Modern off. The outfit option recolours the chosen fighter's clothing: Sub-Zero's blues, Sektor's reds, Reptile's greens (his description's `outfit`: body palette entries 10–14, own colour green, so `green` is no change and `red` swaps red and green). A future fighter without a recolour locks the outfit to Vanilla (`OUTFIT_FIGHTERS`), restoring the user's choice when another fighter is chosen. See [Fighter swap](#fighter-swap-swap-character-window). |
| Shuffle Power Progression | **Browser default on**. When enabled, deterministically shuffles the nine native Power Up slots while preserving the single Ice Shatter prerequisite rule; Slide and Super Slide are independent. The shared configuration still permits disabling it. |
| Powers as pickups | ON uses nine shuffled upgrade rewards; OFF uses earned combat XP. Stage-specific XP limits are disabled in either mode; the common native maximum is 20000. |
| Debug options → Start with all stage keys | Default **off**. Adds all 21 stage keys/crystals across boxes 1..3 alongside normal supplies, including on fresh-run reset. Existing stage masking applies; Map is excluded. The live build summary explicitly labels enabled debug builds. CLI: `--debug-all-keys`. Runtime-confirmed bounded in proof v01; maintainer approved PR #174 merge. |
| Debug options → Start with all powers unlocked | Default **off** (owner request, 2026-12-01). Every stage entry sets XP to the 20,000 ceiling, so every power is available; with Powers as pickups the reward count is set to nine, so Power Upgrade pickups give nothing. Randomizer builds only (locked with "Turn off randomizer"). CLI: `--debug-all-powers`. Runtime-confirmed bounded in both progression modes (owner, 2026-12-01; [XP and progression](XP-and-Progression#debug-start-with-all-powers-unlocked--2026-12-01)). |
| Difficulty | Build-time run setting: Very Easy / Easy / Medium / Hard / Very Hard. Default **Very Hard**. The lifecycle patch restores the selected value on fresh-run/reset boundaries. |
| Lives | Total starting lives, integer **1..10**. Default **5**. Game Over/new-run reset uses the same configured value. |
| Continues | Starting continues, integer **0..5**. Default **3**. Game Over/new-run reset uses the same configured value. |
| Required powers for Fortress | Browser default **Seed**; user-selectable `Seed`, `Vanilla`, or `Custom`. Seed chooses a deterministic 0..9 requirement from its independent namespace. |
| Persistent HP | Default **on**. On: damaged HP survives living stage exit/re-entry. Off: living re-entry receives full HP; ordinary death/Continue always receive full replacement HP in either mode. |
| Seed completion rule | **All 85 available** (default) or **Game beatable** in the shared global item path. All 85 requires every shuffled check reachable; Game beatable requires all 21 progression credentials plus the selected shuffled-upgrade count when pickup mode is ON. OFF retains stock XP with its independent Fortress gate. Generated output is 32 MiB; supported clean input remains 16 MiB. |

Core features such as selector, persistence, pickup shuffle, pickup-driven XP progression, four-box inventory, **direct Left/Right box navigation while Inventory is open**, indicator, branding, and flow bypasses are always installed. Progression adds exactly nine deterministic generated-Herbs rewards and uses the runtime-confirmed Diagnostic B stage-restore behavior. Global item pooling is part of the current shared product path and is not a separate user toggle. Enemy Randomization **does** have a user-facing option, documented below; its browser default is OFF (user decision, 2026-11-10; earlier ON), matching the CLI/shared-build default, and it remains selectable and the full release validation gate is still open.

The shared patch core includes donor-backed production features without embedding donor game data in the repository or deployed site. When the optional MKT USA Rev. 2 N64 donor is supplied, the browser derives the currently supported donor assets locally and passes them into the shared patch core. This enables both production Toasty and the seeded Temple-intro audio replacement. Temple audio uses its own deterministic namespace, replaces exactly one of the two intro audio positions, and materializes only the selected donor sample. The developer CLI exposes the same optional path through `--mkt-rom`; without a donor, both donor-backed paths are skipped and the normal MKMSZR build remains valid.

## Fighter swap ("Swap character" window)

User design (2026-11-10): the Fighter field shows the current fighter and a **Swap character** button, enabled only once the MKT donor validates. The button opens a modal window with MKT's Character Select screen: the background and portrait grid decoded in the worker from the user's donor (`donors/mkt_select_screen.py`; nothing from MKT is stored in the repository or the site), every portrait in grayscale except the fighters the importer supports (Sektor; Reptile from 2026-11-13), and MKT's selection box (a 2-pixel green frame the size of a portrait cell) that follows the mouse from cell to cell. Clicking a supported fighter selects it; arrow keys and Enter do the same; "Use Sub-Zero (default)" reverts. Changing or clearing the donor resets the fighter to Sub-Zero.

The render matches the game's own frame (a user save state at MKT's select screen) pixel for pixel except the live overlays the window leaves out (MKT's box and P1 marker, the fighter preview and text) and the hardware dither on the two hidden cells; the decoding is documented in [MKT fighter asset translation](MKT-Fighter-Asset-Translation#mkt-select-screen-assets). **Correction (2026-11-10):** the first deployed window shifted every name by one and offered Sindel's portrait as Sektor (user report); the selected fighter and the built ROM were still Sektor. Fixed by reading the name table from `0x800A6000`, with a guard that an importable id must carry its fighter's name. Implementation/CI-confirmed (headless Chromium: hover, selection, keyboard, Escape and a full Sektor build).

## Enemy Randomization option

The shared product configuration exposes **Enemy Randomization** as a seeded option in both browser and CLI. The browser defaults this option **OFF** (user decision, 2026-11-10: experimental until it is re-implemented; it defaulted ON before), like the shared configuration/CLI; it remains user-selectable.

- Browser: `Randomizer Features -> Enemy Randomization`, default **ON**.
- CLI: `--enemy-randomization`.
- Both surfaces set the same `RandomizerConfig.enemy_randomization` field and therefore use the same shared patch pipeline.
- Enabling the option invokes the guarded `EnemyRandomizationPatch`, which consumes the deterministic 104-record planner/materializer and remains fail-closed to registered materializable profiles.
- Bosses and the five gated/special encounters remain excluded/fixed.
- The normal build seed drives enemy planning through the isolated `MKMSZR:ENEMIES:RESOURCE-PLANNER:V1` domain.
- Disabling the option leaves enemy-randomization patching absent from the shared pipeline.

The underlying planner/materializer has bounded Runtime-confirmed representative all-stage evidence. The new product composition still requires repository CI plus one normal browser/CLI production-build runtime gate with the option enabled.

## Build-time profile (2026-11-06)

**Implementation-confirmed on native CPython 3.13; Pyodide not measured.** A full production build took 50–65 s. One profiled build spent 44.6 s of 58.7 s in `_changed_spans` (21 calls), because `PatchPipeline` snapshots and compares the whole 32 MiB image after every patch (`patches/base.py`, `rom.py`). A vectorised comparison in a scratch test produced identical outputs and brought builds to about 10–20 s. `decompress_resource_package` took about 11 s over 21 calls, with some packages decompressed more than once. Optimisation Pending.

**Resolved (2026-11-06) — Implementation-confirmed.** `_changed_spans` now skips equal 4 KiB blocks with one C-level comparison and scans only differing blocks byte by byte; `decompress_resource_package` caches results (pure function of its input bytes). No new dependency. Measured on native CPython 3.13 with the clean ROM: a full donor-backed composition (rainbow, enemy randomization, power shuffle, debug keys, all GAME SETTINGS) went from 58.5 s to 5.3 s, and a pickups-OFF no-donor build from 44.6 s to 3.2 s. Output ROMs, total changed spans, and every per-patch span/note report were identical to the previous code for both configurations; a unit test pins the block comparison to the byte-wise reference. Browser (Pyodide) timing not measured.

## Vanilla audio fix option (2026-11-06)

The production pipeline applies `AudioFifoReservePatch` by default (`RandomizerConfig.audio_fifo_fix = True`). **Debug options → Disable vanilla audio fix** in the browser, or `--no-audio-fifo-fix` in the CLI, keeps the stock audio reserve for comparison. With the fix on, a build from the same seed and settings is byte-identical to the Runtime-tested proof v01; with it off, byte-identical to the previous production output. See [Audio system](Sounds-and-Music).

## CLI and browser parity (2026-11-06)

**Implementation-confirmed.** The CLI cannot set the initial TURN / ATTACK / SPECIALS / JUMP / RUN settings, and two defaults differ: outfit (CLI `vanilla`, browser "Random from seed") and Required powers (CLI `vanilla`, browser `seed`). A browser build therefore cannot always be reproduced from the CLI. Pending.

## Deployment

`.github/workflows/pages.yml` runs on `main`, first compiles `src/mkmszr` with Python's `compileall`, then builds the wheel, copies the static frontend to `_site`, substitutes the run number into the displayed version, and deploys GitHub Pages. The compile gate was added after a 2026-09-22 title-branding packaging regression in which a malformed source header containing literal `\\n` escapes was packaged into a syntactically invalid wheel; Pyodide then failed before patching. A follow-up browser failure showed that reusing the same wheel URL could still serve the stale malformed package from cache even after the source was fixed. Pages now rewrites the wheel to a unique PEP 440 dev version per deployment (for example `mkmszr-0.1.0.dev371-py3-none-any.whl`) and cache-busts `app.js` with the same run number. The app passes that deployment query string to `patch-worker.js`, so the worker cannot remain stale across Pages releases. The deployment artifact was manually inspected and `mkmszr.patcher` imported successfully from the unique wheel. `.github/workflows/wiki.yml` independently mirrors `wiki/` to the GitHub Wiki.

This separation matters: product deployment does not package research artifacts, ROMs, proof patches, or emulator state.


## 1.0 release boundary

This is a **non-exhaustive product-facing summary**. The canonical complete 1.0 requirements, acceptance criteria, blockers/non-blockers, dependency order, and final release gates are owned by [1.0 requirements and roadmap](1.0-Requirements-and-Roadmap).

PR #137 integrates the 85-check global item path and configurable fixed-point completion rule into the normal browser/CLI build. The maintainer approved promotion after bounded global-v2 gameplay; exhaustive runtime coverage is not claimed. Run lifecycle remains integrated, with the Very Hard / 9 / 5 / HP-ON v06 baseline Runtime-confirmed and other configurations pending representative sampling. The native Inventory randomizer HUD is now integrated, and the PR #148 native-font-safe status wording is Runtime-confirmed in a ROM generated from the deployed webapp. Remaining 1.0 work is the representative full-seed production-composition validation and any defects that route exposes. See the Roadmap for release requirements.
