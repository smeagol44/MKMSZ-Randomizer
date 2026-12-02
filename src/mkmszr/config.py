"""User-facing patch configuration."""

from dataclasses import dataclass, field
from typing import Literal

DifficultyMode = Literal["very_easy", "easy", "medium", "hard", "very_hard"]
GlobalCompletionMode = Literal["all_85", "game_beatable"]
CompletionMode = Literal["all_checks", "beatable"]
Fighter = Literal["sub-zero", "sektor", "reptile", "rayden", "cyber-smoke"]
FIGHTERS = ("sub-zero", "sektor", "reptile", "rayden", "cyber-smoke")
# Imported fighters with an outfit recolour (fighter_import.outfit); the others keep their own
# colours, so their outfit option must stay vanilla.
OUTFIT_FIGHTERS = ("sub-zero", "sektor", "reptile", "rayden", "cyber-smoke")


@dataclass(frozen=True)
class OutfitConfig:
    mode: str = "vanilla"
    hue_degrees: float | None = None
    rgb: tuple[int, int, int] | None = None


@dataclass(frozen=True)
class GameSettingsConfig:
    turn_lock: bool = False
    attack_modern: bool = False
    specials_modern: bool = False
    jump_button: bool = False
    run_auto: bool = False

    def __post_init__(self) -> None:
        if self.jump_button and not (self.attack_modern and self.specials_modern):
            raise ValueError(
                "JUMP: BUTTON requires ATTACK: MODERN and SPECIALS: MODERN"
            )


@dataclass(frozen=True)
class RandomizerConfig:
    seed: str | None = None
    outfit: OutfitConfig = field(default_factory=OutfitConfig)
    edition_name: str = "SUB-ZERO"
    game_settings: GameSettingsConfig = field(default_factory=GameSettingsConfig)
    shuffle_power_progression: bool = False
    enemy_randomization: bool = False
    powers_as_pickups: bool = True
    global_completion_mode: GlobalCompletionMode = "all_85"
    required_powers_mode: Literal["vanilla", "custom", "seed"] = "vanilla"
    custom_required_powers: int | None = None
    completion_mode: CompletionMode = "all_checks"
    difficulty: DifficultyMode = "very_hard"
    lives: int = 5
    continues: int = 3
    persist_hp: bool = True
    debug_all_keys: bool = False
    # Debug (owner, 2026-12-01): every power unlocked from the start, XP at the 20,000 ceiling.
    debug_all_powers: bool = False
    audio_fifo_fix: bool = True
    fighter: Fighter = "sub-zero"
    # False: "Turn off randomizer" (owner, 2026-11-27): a vanilla game with the imported fighter
    # and his outfit, the audio fix, the logo bypass and the title branding; every randomizer
    # setting is ignored. Only with an imported fighter.
    randomizer: bool = True
    # The minimap (owner, 2026-11-30): a 48x48 map of the stage around the player, top right;
    # available with the randomizer on or off.
    minimap: bool = False

    def __post_init__(self) -> None:
        if self.fighter not in FIGHTERS:
            raise ValueError(f"fighter must be one of {', '.join(FIGHTERS)}")
        if type(self.randomizer) is not bool:
            raise ValueError("randomizer must be a boolean")
        if type(self.minimap) is not bool:
            raise ValueError("minimap must be a boolean")
        if not self.randomizer and self.fighter == "sub-zero":
            raise ValueError("turning the randomizer off needs an imported fighter")
        if self.fighter != "sub-zero" and self.game_settings.specials_modern:
            raise ValueError("an imported fighter requires SPECIALS: CLASSIC")
        if self.fighter not in OUTFIT_FIGHTERS and self.outfit.mode.lower() != "vanilla":
            raise ValueError(f"{self.fighter} has no outfit recolour; use the vanilla outfit")
        if self.difficulty not in ("very_easy", "easy", "medium", "hard", "very_hard"):
            raise ValueError("difficulty must be very_easy, easy, medium, hard, or very_hard")
        if type(self.lives) is not int or not 1 <= self.lives <= 10:
            raise ValueError("lives must be an integer from 1 to 10")
        if type(self.continues) is not int or not 0 <= self.continues <= 5:
            raise ValueError("continues must be an integer from 0 to 5")
        if type(self.persist_hp) is not bool:
            raise ValueError("persist_hp must be a boolean")
        if type(self.debug_all_keys) is not bool:
            raise ValueError("debug_all_keys must be a boolean")
        if type(self.debug_all_powers) is not bool:
            raise ValueError("debug_all_powers must be a boolean")
        if type(self.audio_fifo_fix) is not bool:
            raise ValueError("audio_fifo_fix must be a boolean")
        if self.global_completion_mode not in ("all_85", "game_beatable"):
            raise ValueError("global completion mode must be all_85 or game_beatable")
        if self.required_powers_mode not in ("vanilla", "custom", "seed"):
            raise ValueError("required powers mode must be vanilla, custom, or seed")
        if self.completion_mode not in ("all_checks", "beatable"):
            raise ValueError("completion mode must be all_checks or beatable")
        if self.required_powers_mode == "custom":
            value = self.custom_required_powers
            if type(value) is not int or not 0 <= value <= 9:
                raise ValueError("custom required powers must be an integer from 0 to 9")
        elif self.custom_required_powers is not None:
            raise ValueError("custom required powers is only valid in custom mode")
