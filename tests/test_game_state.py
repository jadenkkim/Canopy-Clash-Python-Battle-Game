"""Unit tests for 1v1/3v3 initialization, state transitions, logging, victory, and rematch."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402
from canopy_clash import CanopyClashGame, EventLogger, FloatingText, SoundManager  # noqa: E402


def test_1v1_and_3v3_match_initialization(game_app: CanopyClashGame) -> None:
    """Verify 1v1 and 3v3 team initialization, positions, AI naming, and round reset."""
    assert game_app.state == "SETUP"
    assert game_app.mode == "1v1"

    game_app.start_match()
    assert game_app.state == "PLAYER_TURN"
    assert game_app.round_number == 1
    assert len(game_app.player_team.units) == 1
    assert len(game_app.ai_team.units) == 1
    assert re.match(r"^AI\d{2}$", game_app.ai_team.units[0].name)

    game_app.mode = "3v3"
    game_app.start_match()
    assert game_app.state == "PLAYER_TURN"
    assert len(game_app.player_team.units) == 3
    assert len(game_app.ai_team.units) == 3
    ai_names = [u.name for u in game_app.ai_team.units]
    assert len(set(ai_names)) == 3
    for nm in ai_names:
        assert re.match(r"^AI\d{2}$", nm)


def test_full_turn_cycle_state_transitions(game_app: CanopyClashGame) -> None:
    """Verify SETUP -> PLAYER_TURN -> PROJECTILE -> AI_THINK -> PROJECTILE -> PLAYER_TURN."""
    game_app.start_match()
    assert game_app.state == "PLAYER_TURN"

    # Player fires -> PROJECTILE
    game_app.player_fire_attack("Standard")
    assert game_app.state == "PROJECTILE"
    assert game_app.active_projectile is not None

    # Step until player projectile resolves -> AI_THINK
    for _ in range(220):
        game_app.update(1.0 / 60.0)
        if game_app.state != "PROJECTILE":
            break
    assert game_app.state == "AI_THINK"

    # Advance AI think timer -> AI attacks (PROJECTILE) or shields (PLAYER_TURN)
    game_app.ai_team.shields_remaining = 0
    game_app.update(1.0)
    assert game_app.state == "PROJECTILE"

    # Step until AI projectile resolves -> Round 2 PLAYER_TURN
    for _ in range(240):
        game_app.update(1.0 / 60.0)
        if game_app.state == "PLAYER_TURN":
            break
    assert game_app.state == "PLAYER_TURN"
    assert game_app.round_number == 2


def test_player_victory_ai_defeat_and_rematch_or_menu(game_app: CanopyClashGame) -> None:
    """Verify immediate victory/defeat transitions, Quick Rematch, and Return-to-Setup."""
    game_app.start_match()
    enemy = game_app.ai_team.units[0]
    enemy.hp = 1
    enemy.defense = 1

    # Direct hit eliminates enemy -> immediate GAME_OVER (Player Wins)
    game_app.player_fire_attack("Durian")
    assert game_app.active_projectile is not None
    game_app.active_projectile.x = enemy.tree_x
    game_app.active_projectile.y = enemy.tree_y
    game_app.update(1.0 / 60.0)

    assert game_app.state == "GAME_OVER"
    assert game_app.winner_is_player is True
    assert "VICTORY" in game_app.winner_text
    game_app.draw()

    # Quick Rematch button resets into a fresh Round 1 match
    rematch_click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": game_app.btn_rematch.rect.center}
    )
    game_app.handle_event(rematch_click)
    assert game_app.state == "PLAYER_TURN"
    assert game_app.round_number == 1
    assert len(game_app.ai_team.units) == 1

    # Simulate AI victory (Player defeated)
    game_app.player_team.units[0].hp = 0
    assert game_app._check_victory_condition() is True
    assert game_app.state == "GAME_OVER"
    assert game_app.winner_is_player is False
    assert "DEFEAT" in game_app.winner_text
    game_app.draw()

    # Setup Screen button on Game Over modal returns to SETUP
    setup_click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": game_app.btn_play_again.rect.center}
    )
    game_app.handle_event(setup_click)
    assert game_app.state == "SETUP"


def test_battle_event_logger_sound_and_floating_text(tmp_path: Path) -> None:
    """Verify timestamped EventLogger persistence, SoundManager waveforms, and FloatingText."""
    log_file = tmp_path / "events.txt"
    logger = EventLogger(filepath=str(log_file), reset_file=True)
    line = logger.log("Kong hurled Spiky Durian!", category="attack")

    ts_re = re.compile(r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] Kong hurled Spiky Durian!$")
    assert ts_re.match(line)
    assert len(logger.entries) == 1

    logger.clear_sidebar()
    assert len(logger.entries) == 0
    disk_lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(disk_lines) == 1
    assert ts_re.match(disk_lines[0])

    snd = SoundManager(muted=False)
    for name in SoundManager.SOUND_NAMES:
        assert name in snd.wav_bytes
        assert len(snd.wav_bytes[name]) > 200
    assert snd.toggle_mute() is True
    assert snd.toggle_mute() is False

    popup = FloatingText("-42 HP", 400.0, 280.0, (255, 80, 80), lifetime=0.4)
    assert popup.is_alive is True
    popup.update(0.5)
    assert popup.is_alive is False
