"""Headless Pygame GUI tests for Setup editing, HUD buttons, keyboard shortcuts, and locks."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402
from canopy_clash import (  # noqa: E402
    ARENA_WIDTH,
    CanopyClashGame,
    MAX_ANGLE,
    MAX_POWER,
    MIN_ANGLE,
    MIN_POWER,
)


def _click(app: CanopyClashGame, pos: tuple[int, int]) -> bool:
    event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": pos})
    return app.handle_event(event)


def _key(app: CanopyClashGame, key: int, unicode_ch: str = "") -> bool:
    event = pygame.event.Event(pygame.KEYDOWN, {"key": key, "unicode": unicode_ch})
    return app.handle_event(event)


def test_setup_screen_name_editing_professions_mode_and_difficulty(
    game_app: CanopyClashGame,
) -> None:
    """Verify Setup screen clicks and typing for mode, difficulty, names, and professions."""
    game_app.draw()

    # Toggle 3v3 mode via mouse click
    _click(game_app, game_app.btn_mode_3v3.rect.center)
    assert game_app.mode == "3v3"

    # Click Hard difficulty button, then press 'D' while unfocused to cycle to Easy
    _click(game_app, game_app.difficulty_buttons["Hard"].rect.center)
    assert game_app.difficulty == "Hard"
    _key(game_app, pygame.K_d, "d")
    assert game_app.difficulty == "Easy"

    # Click Monkey #1 name input box, clear default "Kong", type "Donkey" (including 'd' & 'm'!)
    card_w, gap = 268, 22
    start_x = (ARENA_WIDTH - (3 * card_w + 2 * gap)) // 2
    name_box_0_center = (start_x + 18 + (card_w - 36) // 2, 355 + 18)
    _click(game_app, name_box_0_center)
    assert game_app.active_name_slot == 0

    for _ in range(10):
        _key(game_app, pygame.K_BACKSPACE)
    for ch in "Donkey":
        _key(game_app, getattr(pygame, f"K_{ch.lower()}"), ch)
    assert game_app.setup_slots[0].name == "Donkey"
    # Difficulty stayed "Easy" even though 'D' was typed into the focused name box!
    assert game_app.difficulty == "Easy"

    # Click Tanker button on card #1
    half_w = (card_w - 44) // 2
    tanker_btn_center = (start_x + 26 + half_w + half_w // 2, 425 + 21)
    _click(game_app, tanker_btn_center)
    assert game_app.setup_slots[0].profession == "Tanker"
    assert game_app.active_name_slot is None

    # Click START CANOPY CLASH!
    _click(game_app, game_app.btn_start_battle.rect.center)
    assert game_app.state == "PLAYER_TURN"
    assert game_app.player_team.units[0].name == "Donkey"
    assert game_app.player_team.units[0].profession == "Tanker"


def test_battle_hud_controls_shortcuts_and_outside_turn_lockout(
    game_app: CanopyClashGame,
) -> None:
    """Verify climbing, angle/power bounds, ally/target cycling, mute, scroll, and button locks."""
    game_app.mode = "3v3"
    game_app.start_match()
    game_app.update(0.016)
    game_app.draw()

    unit = game_app.active_player_unit()
    assert unit is not None
    y0 = unit.tree_y

    # Climb Up via HUD button and Climb Down via 'S' key
    _click(game_app, game_app.btn_climb_up.rect.center)
    assert unit.tree_y < y0
    _key(game_app, pygame.K_s)
    assert unit.tree_y == y0

    # Angle & Power controls + clamping
    _click(game_app, game_app.btn_angle_inc.rect.center)
    assert game_app.aim_angle == 47
    _key(game_app, pygame.K_q)
    assert game_app.aim_angle == 45
    game_app.aim_angle = MAX_ANGLE
    _key(game_app, pygame.K_e)
    assert game_app.aim_angle == MAX_ANGLE
    game_app.aim_angle = MIN_ANGLE
    _key(game_app, pygame.K_q)
    assert game_app.aim_angle == MIN_ANGLE

    _click(game_app, game_app.btn_power_inc.rect.center)
    assert game_app.aim_power == 69
    _key(game_app, pygame.K_LEFT)
    assert game_app.aim_power == 67
    game_app.aim_power = MAX_POWER
    _key(game_app, pygame.K_RIGHT)
    assert game_app.aim_power == MAX_POWER
    game_app.aim_power = MIN_POWER
    _key(game_app, pygame.K_LEFT)
    assert game_app.aim_power == MIN_POWER

    # Cycle allies & targets via buttons and direct monkey clicks
    _click(game_app, game_app.btn_next_ally.rect.center)
    assert game_app.selected_player_idx == 1
    _click(game_app, game_app.btn_next_target.rect.center)
    assert game_app.selected_target_idx == 1

    enemy_2 = game_app.ai_team.units[2]
    _click(game_app, (int(enemy_2.tree_x), int(enemy_2.tree_y)))
    assert game_app.selected_target_idx == 2

    # Mute toggle via 'M' and HUD button
    initial_mute = game_app.sound.muted
    _key(game_app, pygame.K_m)
    assert game_app.sound.muted is (not initial_mute)
    _click(game_app, game_app.btn_mute.rect.center)
    assert game_app.sound.muted is initial_mute

    # Log scroll wheel & sidebar buttons
    for i in range(18):
        game_app.logger.log(f"Extra log entry {i}")
    wheel_up = pygame.event.Event(pygame.MOUSEWHEEL, {"x": 0, "y": 2})
    game_app.handle_event(wheel_up)
    assert game_app.logger.scroll_offset > 0
    _click(game_app, game_app.btn_log_down.rect.center)

    # Fire Coconut via HUD button -> state becomes PROJECTILE & player buttons disable
    _click(game_app, game_app.attack_buttons["Coconut"].rect.center)
    assert game_app.state == "PROJECTILE"
    game_app.update(0.016)
    for btn in game_app.attack_buttons.values():
        assert btn.enabled is False
    assert game_app.btn_shield.enabled is False
    assert game_app.btn_climb_up.enabled is False
    assert game_app.btn_angle_inc.enabled is False

    # Return to Setup via top-right Setup button, then verify QUIT returns False
    _click(game_app, game_app.btn_menu.rect.center)
    assert game_app.state == "SETUP"
    assert game_app.handle_event(pygame.event.Event(pygame.QUIT)) is False
