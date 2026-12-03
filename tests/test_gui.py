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
    MAX_ANGLE,
    MAX_POWER,
    MIN_ANGLE,
    MIN_POWER,
    CanopyClashGame,
    setup_card_rects,
)


def _click(app: CanopyClashGame, pos: tuple[int, int]) -> bool:
    return app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": pos}))


def _key(app: CanopyClashGame, key: int, unicode_ch: str = "") -> bool:
    return app.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": key, "unicode": unicode_ch}))


def test_setup_screen_name_editing_professions_mode_and_difficulty(
    game_app: CanopyClashGame,
) -> None:
    game_app.draw()
    _click(game_app, game_app.btn_mode_3v3.rect.center)
    assert game_app.mode == "3v3"

    _click(game_app, game_app.difficulty_buttons["Hard"].rect.center)
    assert game_app.difficulty == "Hard"
    _key(game_app, pygame.K_d, "d")
    assert game_app.difficulty == "Easy"

    name_rect, prof_rects = setup_card_rects(0, 3, ARENA_WIDTH)
    _click(game_app, name_rect.center)
    assert game_app.active_name_slot == 0
    for _ in range(10):
        _key(game_app, pygame.K_BACKSPACE)
    for ch in "Donkey":
        _key(game_app, getattr(pygame, f"K_{ch.lower()}"), ch)
    assert game_app.setup_slots[0].name == "Donkey"
    assert game_app.difficulty == "Easy"  # 'd' typed into the name box did not cycle

    # Name length is capped at 12 characters
    for ch in "abcdefghij":
        _key(game_app, getattr(pygame, f"K_{ch}"), ch)
    assert len(game_app.setup_slots[0].name) == 12

    _click(game_app, prof_rects["Durian"].center)
    assert game_app.setup_slots[0].profession == "Durian"
    assert game_app.active_name_slot is None
    _, prof_rects_2 = setup_card_rects(2, 3, ARENA_WIDTH)
    _click(game_app, prof_rects_2["Coconut"].center)
    assert game_app.setup_slots[2].profession == "Coconut"
    game_app.draw()

    _click(game_app, game_app.btn_start_battle.rect.center)
    assert game_app.state == "PLAYER_TURN"
    assert game_app.player_team.units[0].name == "Donkeyabcdef"
    assert game_app.player_team.units[0].profession == "Durian"
    assert game_app.player_team.units[2].profession == "Coconut"


def test_battle_hud_controls_shortcuts_and_outside_turn_lockout(
    game_app: CanopyClashGame,
) -> None:
    game_app.mode = "3v3"
    game_app.start_match()
    game_app.update(0.016)
    game_app.draw()

    unit = game_app.active_player_unit()  # Trash Can Monkey at y=245
    y0, sta0 = unit.tree_y, unit.stamina

    # Climb up costs 5 stamina, down is free, and only 2 steps per turn
    _click(game_app, game_app.btn_climb_up.rect.center)
    assert unit.tree_y == y0 - 30 and unit.stamina == sta0 - 5
    _key(game_app, pygame.K_s)
    assert unit.tree_y == y0 and unit.stamina == sta0 - 5
    _key(game_app, pygame.K_w)
    assert unit.tree_y == y0  # budget used up
    game_app.update(0.016)
    assert game_app.btn_climb_up.enabled is False and game_app.btn_climb_down.enabled is False

    # Angle & power: +/-1 per press, clamped
    _click(game_app, game_app.btn_angle_inc.rect.center)
    assert game_app.aim_angle == 46
    _key(game_app, pygame.K_q)
    assert game_app.aim_angle == 45
    game_app.aim_angle = MAX_ANGLE
    _key(game_app, pygame.K_e)
    assert game_app.aim_angle == MAX_ANGLE
    game_app.aim_angle = MIN_ANGLE
    _key(game_app, pygame.K_q)
    assert game_app.aim_angle == MIN_ANGLE

    _click(game_app, game_app.btn_power_inc.rect.center)
    assert game_app.aim_power == 68
    _key(game_app, pygame.K_LEFT)
    assert game_app.aim_power == 67
    game_app.aim_power = MAX_POWER
    _key(game_app, pygame.K_RIGHT)
    assert game_app.aim_power == MAX_POWER
    game_app.aim_power = MIN_POWER
    _key(game_app, pygame.K_LEFT)
    assert game_app.aim_power == MIN_POWER

    # Ally / target cycling via buttons and direct monkey clicks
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

    # Log scroll
    for i in range(18):
        game_app.logger.log(f"Extra log entry {i}")
    game_app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, {"x": 0, "y": 2}))
    assert game_app.logger.scroll_offset > 0
    _click(game_app, game_app.btn_log_down.rect.center)

    # Key 2 throws the active monkey's Special -> PROJECTILE, every action locks
    game_app.update(0.016)
    assert game_app.action_buttons["Special"].enabled is True
    _key(game_app, pygame.K_2)
    assert game_app.state == "PROJECTILE"
    assert game_app.active_projectile.item_type == "Coconut"  # ally #2 is the Coconut Monkey
    game_app.update(0.016)
    for btn in game_app.action_buttons.values():
        assert btn.enabled is False
    assert game_app.btn_climb_up.enabled is False
    assert game_app.btn_angle_inc.enabled is False
    game_app.draw()

    _click(game_app, game_app.btn_menu.rect.center)
    assert game_app.state == "SETUP"
    assert game_app.handle_event(pygame.event.Event(pygame.QUIT)) is False


def test_action_buttons_reflect_cooldown_stun_and_shields(game_app: CanopyClashGame) -> None:
    game_app.start_match()
    unit = game_app.player_team.units[0]
    game_app.update(0.016)
    std, spc, dfd = (game_app.action_buttons[k] for k in ("Standard", "Special", "Defend"))
    assert std.label == "[1] Standard: Bottle Cap"
    assert spc.label == "[2] Special: Trash Can"
    assert std.enabled and spc.enabled and dfd.enabled

    unit.special_cooldown = 2
    game_app.update(0.016)
    assert spc.enabled is False and "ready in 2 turns" in spc.sublabel

    unit.special_cooldown = 0
    unit.stunned = True
    game_app.update(0.016)
    assert std.enabled is True
    assert spc.enabled is False and dfd.enabled is False
    game_app.draw()

    unit.stunned = False
    game_app.player_team.shields_remaining = 0
    game_app.update(0.016)
    assert dfd.enabled is False and "No shields" in dfd.sublabel

    # Key 3 = Defend (with shields back) ends the turn
    game_app.player_team.shields_remaining = 3
    _key(game_app, pygame.K_3)
    assert unit.shield_active is True
    assert game_app.state == "AI_THINK"
