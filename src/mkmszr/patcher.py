"""High-level patch orchestration shared by CLI and future frontends."""

from dataclasses import dataclass
from pathlib import Path

from .config import RandomizerConfig
from .donors import validate_mkt_n64_rev2
from .errors import PatchError
from .global_generation import (
    GlobalRunPlan,
    build_completion_policy,
    build_global_run_plan,
    materialization_plan_from_run,
)
from .patches import (
    PICKUP_PERSISTENCE_PAYLOAD,
    ArenaReservationPatch,
    AudioFifoReservePatch,
    BootBrandingPatch,
    BootLogoBypassPatch,
    BoxIndicatorPatch,
    EarnedXPPersistencePatch,
    EnemyRandomizationPatch,
    FourBoxInventoryPatch,
    GameSettingsTurnPatch,
    GlobalItemMaterializationPatch,
    InventoryHudPatch,
    InventoryLegendPatch,
    InventoryMenuSwitchPatch,
    KeyStageTablePatch,
    NativePayloadPatch,
    NativePayloadSpec,
    PickupPersistencePatch,
    PickupRandomizationPatch,
    PowerOrderPatch,
    ProgressionPickupPresentationPatch,
    RunLifecyclePatch,
    SafeStageSelectorPatch,
    SafeStageSelectSkipAutoSavePatch,
    SubZeroPalettePatch,
    TempleIntroAudioAssets,
    TempleIntroAudioPatch,
    TempleSpecialCheckPatch,
    TitleBrandingPatch,
    ToastyAssets,
    ToastyProductionCompositionPatch,
    WaterScriptedCheckpointPatch,
    XPProgressionPatch,
)
from .patches.base import PatchContext, PatchPipeline, PatchResult
from .patches.box_digits import BoxDigitsPatch
from .patches.controls_production import ControlsProductionPatch
from .patches.fighter_swap import FighterSwapPatch
from .patches.inventory_boxes import (
    COMBOS_ASSIST_STATE_MASK,
    JUMP_BUTTON_STATE_MASK,
    RUN_AUTO_STATE_MASK,
    SPECIALS_MODERN_STATE_MASK,
    TURN_LOCK_STATE_MASK,
)
from .patches.mana_upgrade import ManaUpgradePatch
from .patches.minimap import MinimapPatch, plan_keys, stock_keys
from .patches.required_powers import (
    RequiredPowersPatch,
    resolve_required_powers,
)
from .patches.toasty_codegen import pack_toasty_module
from .patches.xp_progression import XP_THRESHOLDS
from .resource_materialization import (
    GLOBAL_OUTPUT_SIZE,
    GlobalMaterializationPlan,
    production_global_resource_placements,
)
from .rom import RomImage


@dataclass(frozen=True)
class BuildResult:
    data: bytes
    crc1: int
    crc2: int
    output_sha256: str
    changed_spans: tuple[tuple[int, int], ...]
    patches: tuple[PatchResult, ...]
    required_powers_count: int | None
    required_powers_xp: int
    global_attempt_index: int | None
    global_completion_mode: str | None


GLOBAL_MAX_ATTEMPTS = 10_000


def _pickup_mode_required_count(required_count: int | None, required_xp: int) -> int:
    """Convert the Fortress XP gate into the minimum pickup-tier count."""

    if required_count is not None:
        return required_count
    for count, threshold in enumerate(XP_THRESHOLDS, start=1):
        if threshold >= required_xp:
            return count
    raise PatchError(
        f"Fortress XP requirement {required_xp} exceeds the ninth Power Upgrade"
    )


def _build_production_global_plan(
    config: RandomizerConfig,
    *,
    required_count: int | None,
    required_xp: int,
) -> tuple[GlobalMaterializationPlan, GlobalRunPlan]:
    if not config.seed:
        raise PatchError("global item generation requires a non-empty seed")

    if config.powers_as_pickups:
        solver_required_powers = _pickup_mode_required_count(
            required_count,
            required_xp,
        )
    else:
        # Stock-XP mode has no Power Upgrade items in the 85-reward pool.
        # Zero here means required shuffled upgrades, not the Fortress XP gate.
        # OFF retains vanilla earned XP without additional solver accounting.
        # RequiredPowersPatch independently preserves or sets the selected gate.
        solver_required_powers = 0

    policy = build_completion_policy(
        config.global_completion_mode,
        solver_required_powers,
    )
    run = build_global_run_plan(
        config.seed,
        powers_as_pickups=config.powers_as_pickups,
        policy=policy,
        max_attempts=GLOBAL_MAX_ATTEMPTS,
    )
    plan = materialization_plan_from_run(
        run,
        production_global_resource_placements(),
    )
    return plan, run


def build_pipeline(
    config: RandomizerConfig,
    *,
    toasty_assets: ToastyAssets | None = None,
    temple_intro_audio_assets: TempleIntroAudioAssets | None = None,
    toasty_probability_per_thousand: int = 80,
    materialization_plan: GlobalMaterializationPlan | None = None,
    fighter_donor: bytes | None = None,
) -> PatchPipeline:
    settings_state = 0
    if config.game_settings.turn_lock:
        settings_state |= TURN_LOCK_STATE_MASK
    if config.game_settings.attack_modern:
        settings_state |= COMBOS_ASSIST_STATE_MASK
    if config.game_settings.specials_modern:
        settings_state |= SPECIALS_MODERN_STATE_MASK
    if config.game_settings.jump_button:
        settings_state |= JUMP_BUTTON_STATE_MASK
    if config.game_settings.run_auto:
        settings_state |= RUN_AUTO_STATE_MASK

    patches = [
        SafeStageSelectorPatch(),
        ArenaReservationPatch(),
        NativePayloadPatch(NativePayloadSpec(payload=PICKUP_PERSISTENCE_PAYLOAD)),
        PickupPersistencePatch(),
    ]
    if materialization_plan is None:
        patches.append(PickupRandomizationPatch())
    patches.append(FourBoxInventoryPatch(
        initial_settings_state=settings_state, debug_all_keys=config.debug_all_keys,
    ))
    if config.powers_as_pickups:
        # Only pickup mode replaces the four-box resume tail. The other mode
        # keeps stock XP stores and ordinary Herbs callbacks. Both remove
        # stage-specific XP limits.
        patches.append(
            XPProgressionPatch(
                global_mode=materialization_plan is not None,
                debug_all_powers=config.debug_all_powers,
            )
        )
    patches.extend(
        [
            GameSettingsTurnPatch(),
            SafeStageSelectSkipAutoSavePatch(),
            BoxIndicatorPatch(),
            BootBrandingPatch(config.edition_name),
            BootLogoBypassPatch(),
            WaterScriptedCheckpointPatch(),
            TitleBrandingPatch(config.edition_name, config.outfit),
        ]
    )
    if config.audio_fifo_fix:
        # Vanilla audio bug fix: one guarded boot-code immediate, independent
        # of every other owner. Disable only for debugging/comparison.
        patches.append(AudioFifoReservePatch())
    outfit_mode = config.outfit.mode.lower()
    if outfit_mode == "rainbow":
        # Removed from production on 2026-11-09 (user decision): its file-0x87 load
        # wrapper conflicts with an imported fighter file. The module stays in
        # patches/rainbow_palette.py for a later re-add; it is no longer composed.
        raise PatchError("the rainbow outfit is not available in this build")
    if outfit_mode != "vanilla":
        patches.append(
            SubZeroPalettePatch(
                outfit_mode,
                hue_degrees=config.outfit.hue_degrees,
                rgb=config.outfit.rgb,
            )
        )
    if toasty_assets is not None:
        patches.append(
            ToastyProductionCompositionPatch(
                toasty_assets,
                probability_per_thousand=toasty_probability_per_thousand,
            )
        )
    if temple_intro_audio_assets is not None:
        patches.append(TempleIntroAudioPatch(temple_intro_audio_assets))
    patches.append(
        ControlsProductionPatch(
            toasty_size=(
                len(pack_toasty_module(toasty_assets, toasty_probability_per_thousand).data)
                if toasty_assets is not None else None
            ),
        )
    )
    # The scripted Temple check uses the production file-0x1A expansion
    # transport and composes after ControlsProductionPatch. Its validated
    # location/progression/persistence behavior remains separate from the 84
    # ordinary pickup records.
    patches.append(TempleSpecialCheckPatch())
    if materialization_plan is not None:
        patches.append(GlobalItemMaterializationPatch(materialization_plan))
    # Runtime-confirmed lifecycle v06 owns the remaining shared file-0x1A gap
    # after Temple/materializer composition and before Toasty. Apply it here so
    # allocation guards see the final upstream helper ownership.
    patches.append(
        RunLifecyclePatch(
            difficulty=config.difficulty,
            lives=config.lives,
            continues=config.continues,
            persist_hp=config.persist_hp,
            debug_all_keys=config.debug_all_keys,
        )
    )
    # The key-to-stage table is a late shared file-0x1A owner: Toasty requires
    # this span untouched when it composes, and the Inventory menu-switch
    # patch later copies the final file-0x1A image.
    patches.append(KeyStageTablePatch())
    if materialization_plan is not None:
        # Mana sparks speed up Ice recharge: a late file-0x1A owner in the gap after the
        # key-stage table, before the Inventory menu-switch patch copies file 0x1A.
        patches.append(ManaUpgradePatch(materialization_plan))
    # BOX 1 2 3 4 (owner, 2026-11-30): after Toasty, which guards the v1 box region and keeps its
    # call trampoline in that region's last 0x0C bytes.
    patches.append(BoxDigitsPatch())
    if not config.powers_as_pickups:
        # Stock XP remains authoritative while playing. Mirror it into the
        # existing MKSV +0x44 slot at lifecycle boundaries and reuse the
        # Diagnostic-B stage-entry restore so earned powers survive re-entry.
        patches.append(EarnedXPPersistencePatch(debug_all_powers=config.debug_all_powers))
    if config.powers_as_pickups:
        # Presentation is installed late so its shared file-0x1A allocation
        # composes with optional Toasty and all earlier runtime owners.
        patches.append(
            ProgressionPickupPresentationPatch(
                global_mode=materialization_plan is not None
            )
        )
    # Controls production deliberately verifies the stock Slide/Super Slide
    # gates before installing helpers that call those recognizers. Apply the
    # optional order remap afterwards so both safety guards and shuffled tiers
    # remain authoritative.
    if config.shuffle_power_progression:
        patches.append(PowerOrderPatch())
    if config.required_powers_mode != "vanilla":
        patches.append(
            RequiredPowersPatch(
                config.required_powers_mode, config.custom_required_powers
            )
        )
    if materialization_plan is not None:
        # The native randomizer HUD owns the fixed materializer->Toasty tail
        # and generated-output portrait/data slots. Apply it after progression
        # presentation and Required Powers so its guards see final upstream
        # file-0x1A ownership and its display matches the selected gate.
        patches.append(
            InventoryHudPatch(
                config.required_powers_mode,
                config.custom_required_powers,
            )
        )
        patches.append(InventoryMenuSwitchPatch())
        patches.append(InventoryLegendPatch())
    if config.enemy_randomization:
        patches.append(EnemyRandomizationPatch())
    if config.fighter != "sub-zero":
        # The imported fighter composes last: its guards require every word it
        # transplants, its output tail and the file-0x1A pool tail to be free of
        # all upstream owners (Runtime-confirmed composition proof v13).
        if fighter_donor is None:
            raise PatchError(f"fighter {config.fighter} requires the MKT donor ROM")
        validate_mkt_n64_rev2(fighter_donor)
        patches.append(FighterSwapPatch(config.fighter, fighter_donor, config.outfit))
    if config.minimap:
        # The minimap composes after everything: its guards require the texture-storage top,
        # the bar-process hook, the BOX region's spare zeros and its ROM pack to be unowned.
        if materialization_plan is None:
            raise PatchError("the minimap needs the global item plan (its key colours)")
        patches.append(MinimapPatch(plan_keys(materialization_plan), randomizer=True))
    return PatchPipeline(patches)


def patch_rom(
    rom: RomImage,
    config: RandomizerConfig,
    *,
    toasty_assets: ToastyAssets | None = None,
    temple_intro_audio_assets: TempleIntroAudioAssets | None = None,
    toasty_probability_per_thousand: int = 80,
    materialization_plan: GlobalMaterializationPlan | None = None,
    fighter_donor: bytes | None = None,
) -> BuildResult:
    """Patch an already-validated ROM image without re-hashing its source."""
    if not config.randomizer:
        return _patch_fighter_only(rom, config, fighter_donor)
    required_count, required_xp = resolve_required_powers(
        config.required_powers_mode, config.custom_required_powers, config.seed
    )

    global_run: GlobalRunPlan | None = None
    effective_plan = materialization_plan
    if effective_plan is None:
        effective_plan, global_run = _build_production_global_plan(
            config,
            required_count=required_count,
            required_xp=required_xp,
        )
        rom.expand_output(GLOBAL_OUTPUT_SIZE)
    elif any(
        placement.rom_end_exclusive > len(rom.data)
        for placement in effective_plan.placements
    ):
        rom.expand_output(
            max(placement.rom_end_exclusive for placement in effective_plan.placements)
        )

    results = build_pipeline(
        config,
        toasty_assets=toasty_assets,
        temple_intro_audio_assets=temple_intro_audio_assets,
        toasty_probability_per_thousand=toasty_probability_per_thousand,
        materialization_plan=effective_plan,
        fighter_donor=fighter_donor,
    ).apply(rom, PatchContext(seed=config.seed))
    crc1, crc2 = rom.update_header_crc()
    return BuildResult(
        data=rom.to_bytes(),
        crc1=crc1,
        crc2=crc2,
        output_sha256=rom.output_sha256,
        changed_spans=rom.changed_spans(),
        patches=results,
        required_powers_count=required_count,
        required_powers_xp=required_xp,
        global_attempt_index=(
            global_run.candidate.attempt_index if global_run is not None else None
        ),
        global_completion_mode=(
            config.global_completion_mode if global_run is not None else None
        ),
    )


def _patch_fighter_only(rom: RomImage, config: RandomizerConfig, fighter_donor: bytes | None) -> BuildResult:
    """Randomizer off: the imported fighter on a vanilla game, with the audio fix, the logo
    bypass and the title branding (``patches.fighter_only``)."""

    from .patches.fighter_only import FighterOnlyPatch

    if fighter_donor is None:
        raise PatchError(f"fighter {config.fighter} requires the MKT donor ROM")
    validate_mkt_n64_rev2(fighter_donor)
    patches = [
        FighterOnlyPatch(config.fighter, fighter_donor, config.outfit),
        BootBrandingPatch(config.edition_name, wordmark="charswapd"),
        BootLogoBypassPatch(),
        TitleBrandingPatch(config.edition_name, config.outfit, art="charswapd"),
    ]
    if config.audio_fifo_fix:
        patches.append(AudioFifoReservePatch())
    if config.minimap:
        patches.append(MinimapPatch(stock_keys(), randomizer=False))
    results = PatchPipeline(patches).apply(rom, PatchContext(seed=config.seed))
    crc1, crc2 = rom.update_header_crc()
    _, stock_xp = resolve_required_powers("vanilla", None, config.seed)  # the stock Fortress gate
    return BuildResult(
        data=rom.to_bytes(), crc1=crc1, crc2=crc2, output_sha256=rom.output_sha256,
        changed_spans=rom.changed_spans(), patches=results, required_powers_count=None,
        required_powers_xp=stock_xp, global_attempt_index=None, global_completion_mode=None,
    )  # fmt: skip


def patch_bytes(
    source: bytes,
    config: RandomizerConfig,
    *,
    toasty_assets: ToastyAssets | None = None,
    temple_intro_audio_assets: TempleIntroAudioAssets | None = None,
    toasty_probability_per_thousand: int = 80,
    materialization_plan: GlobalMaterializationPlan | None = None,
    fighter_donor: bytes | None = None,
) -> BuildResult:
    rom = RomImage.from_bytes(source, require_clean=True)
    return patch_rom(
        rom,
        config,
        toasty_assets=toasty_assets,
        temple_intro_audio_assets=temple_intro_audio_assets,
        toasty_probability_per_thousand=toasty_probability_per_thousand,
        materialization_plan=materialization_plan,
        fighter_donor=fighter_donor,
    )


def patch_file(
    source: Path,
    output: Path,
    config: RandomizerConfig,
    *,
    toasty_assets: ToastyAssets | None = None,
    temple_intro_audio_assets: TempleIntroAudioAssets | None = None,
    toasty_probability_per_thousand: int = 80,
    materialization_plan: GlobalMaterializationPlan | None = None,
    fighter_donor: bytes | None = None,
) -> BuildResult:
    if source.resolve() == output.resolve():
        raise ValueError("output must be a separate file; the clean ROM is never modified in place")
    if output.exists():
        raise FileExistsError(f"refusing to overwrite existing output: {output}")
    result = patch_bytes(
        source.read_bytes(),
        config,
        toasty_assets=toasty_assets,
        temple_intro_audio_assets=temple_intro_audio_assets,
        toasty_probability_per_thousand=toasty_probability_per_thousand,
        materialization_plan=materialization_plan,
        fighter_donor=fighter_donor,
    )
    output.write_bytes(result.data)
    if output.read_bytes() != result.data:
        raise OSError("output re-read verification failed")
    return result
