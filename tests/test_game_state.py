"""Integration tests: match setup, turn flow, damage resolution, effects, victory and logging."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402
import pytest  # noqa: E402
import canopy.game  # noqa: E402
from canopy_clash import (  # noqa: E402
    PROFESSIONS,
    TREE_MAX_Y,
    CanopyClashGame,
    EventLogger,
    FloatingText,
    SoundManager,
    create_monkey,
)


def _fly_until_resolved(app: CanopyClashGame, max_frames: int = 400) -> None:
    for _ in range(max_frames):
        app.update(1.0 / 60.0)
        if app.state != "PROJECTILE":
            return
    raise AssertionError("projectile never resolved")


def _hit_now(app: CanopyClashGame, target) -> None:
    """Teleport the active projectile onto `target` so the next update is a direct hit."""
    app.active_projectile.x = target.tree_x
    app.active_projectile.y = target.tree_y
    app.update(1.0 / 60.0)


def test_1v1_and_3v3_match_initialization(game_app: CanopyClashGame) -> None:
    """Teams, AI names/professions, starting stamina (player 70, AI 100) and round reset."""
    assert game_app.state == "SETUP" and game_app.mode == "1v1"
    game_app.start_match()
    assert game_app.state == "PLAYER_TURN" and game_app.round_number == 1
    assert len(game_app.player_team.units) == len(game_app.ai_team.units) == 1
    player, ai = game_app.player_team.units[0], game_app.ai_team.units[0]
    assert re.match(r"^AI\d{2}$", ai.name)
    assert ai.profession in PROFESSIONS
    assert player.stamina == 70 and ai.stamina == 100  # no regen on turn 1
    assert (player.tree_x, player.tree_y, ai.tree_x) == (205.0, 315.0, 725.0)

    game_app.mode = "3v3"
    game_app.start_match()
    assert len(game_app.player_team.units) == len(game_app.ai_team.units) == 3
    assert [u.profession for u in game_app.player_team.units] == ["TrashCan", "Coconut", "Durian"]
    assert len({u.name for u in game_app.ai_team.units}) == 3
    assert [u.tree_y for u in game_app.ai_team.units] == [245.0, 325.0, 405.0]


def test_full_turn_cycle_state_transitions(
    game_app: CanopyClashGame, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PLAYER_TURN -> PROJECTILE -> AI_THINK -> PROJECTILE -> PLAYER_TURN (round 2)."""
    game_app.start_match()
    player = game_app.player_team.units[0]
    assert game_app.player_fire_attack("Standard") is True
    assert game_app.state == "PROJECTILE"
    assert player.stamina == 70 - player.standard_cost
    _fly_until_resolved(game_app)
    assert game_app.state == "AI_THINK"

    monkeypatch.setattr(canopy.game, "choose_ai_action", lambda *a, **k: "Standard")
    game_app.update(1.0)
    assert game_app.state == "PROJECTILE"
    _fly_until_resolved(game_app)
    assert game_app.state == "PLAYER_TURN"
    assert game_app.round_number == 2
    assert player.stamina == min(100, 70 - player.standard_cost + 15)


def test_standard_always_hits_its_target(game_app: CanopyClashGame) -> None:
    """A Standard throw lands on the selected target even with silly sliders."""
    game_app.mode = "3v3"
    game_app.start_match()
    game_app.selected_target_idx = 2
    target = game_app.ai_team.units[2]
    game_app.aim_angle, game_app.aim_power = 15, 35
    hp_before = {id(u): u.hp for u in game_app.ai_team.units}
    game_app.player_fire_attack("Standard")
    _fly_until_resolved(game_app)
    others = [u for u in game_app.ai_team.units if u is not target]
    assert all(u.hp == hp_before[id(u)] for u in others)
    assert sum(game_app.match_stats["player"][k] for k in ("direct", "graze", "miss")) == 0


def test_shield_halves_and_blocks_side_effect(
    game_app: CanopyClashGame, monkeypatch: pytest.MonkeyPatch
) -> None:
    game_app.start_match()
    game_app.player_team.units[0] = attacker = create_monkey(
        "Kong", "Durian", tree_x=205.0, tree_y=315.0, atk=16, defense=4
    )
    attacker.stamina = 100
    enemy = game_app.ai_team.units[0]
    enemy.shield_active = True
    monkeypatch.setattr(canopy.game, "calculate_raw_damage", lambda *a, **k: 21)

    game_app.player_fire_attack("Special")
    _hit_now(game_app, enemy)
    assert enemy.hp == 100 - 10  # 21 // 2
    assert enemy.shield_active is False
    assert enemy.bleed_turns == 0  # shielded: no bleed
    assert game_app.state == "AI_THINK"


def test_unshielded_special_applies_effect_and_complete_miss_keeps_shield(
    game_app: CanopyClashGame, monkeypatch: pytest.MonkeyPatch
) -> None:
    game_app.start_match()
    game_app.player_team.units[0] = attacker = create_monkey(
        "Kong", "Coconut", tree_x=205.0, tree_y=315.0
    )
    enemy = game_app.ai_team.units[0]
    enemy.tree_y = 195.0
    monkeypatch.setattr(canopy.game, "calculate_raw_damage", lambda *a, **k: 15)

    game_app.player_fire_attack("Special")
    _hit_now(game_app, enemy)
    assert enemy.tree_y == TREE_MAX_Y  # Coconut slide
    assert game_app.match_stats["player"]["direct"] == 1
    assert game_app.match_stats["player"]["damage"] == 100 - enemy.hp

    # Back on the player's turn: a throw that ends far away misses and keeps the shield
    game_app.state = "PLAYER_TURN"
    attacker.special_cooldown = 0
    attacker.stamina = 100
    enemy.shield_active = True
    hp_before = enemy.hp
    # Stop before the AI's turn start, where an unused shield fades anyway
    monkeypatch.setattr(game_app, "_begin_ai_turn", lambda: None)
    game_app.player_fire_attack("Special")
    game_app.active_projectile.min_distances = {}
    game_app.active_projectile.active = False
    game_app.active_projectile.update = lambda *a, **k: None
    game_app.update(1.0 / 60.0)
    assert enemy.hp == hp_before and enemy.shield_active is True
    assert game_app.match_stats["player"]["miss"] == 1


def test_special_cooldown_and_stamina_gate(game_app: CanopyClashGame) -> None:
    game_app.start_match()
    player = game_app.player_team.units[0]  # Trash Can Monkey, every 3rd turn
    assert game_app.player_fire_attack("Special") is True
    assert player.special_cooldown == 3
    _fly_until_resolved(game_app)
    game_app.state = "PLAYER_TURN"
    assert game_app.player_fire_attack("Special") is False  # still cooling down
    player.special_cooldown = 0
    player.stamina = player.special_cost - 1
    assert game_app.player_fire_attack("Special") is False  # not enough stamina
    assert game_app.state == "PLAYER_TURN"


@pytest.mark.parametrize(
    "profession, locked_turns", [("TrashCan", 2), ("Coconut", 1), ("Durian", 2)]
)
def test_special_cooldown_through_real_turns(
    game_app: CanopyClashGame,
    monkeypatch: pytest.MonkeyPatch,
    profession: str,
    locked_turns: int,
) -> None:
    """After a Special, the next `locked_turns` own turns are locked; the one after is free."""
    monkeypatch.setattr(canopy.game, "choose_ai_action", lambda *a, **k: "Standard")
    game_app.setup_slots[0].profession = profession
    game_app.start_match()
    player = game_app.player_team.units[0]
    assert game_app.player_fire_attack("Special") is True

    usable = []
    for _ in range(locked_turns + 1):
        _fly_until_resolved(game_app)  # player's throw lands -> AI_THINK
        game_app.update(1.0)  # AI throws a Standard
        _fly_until_resolved(game_app)  # back to PLAYER_TURN, turn start ran
        assert game_app.state == "PLAYER_TURN"
        game_app.update(0.016)
        usable.append(game_app.action_buttons["Special"].enabled)
        assert usable[-1] == player.can_use_special()
        if not usable[-1]:
            assert game_app.player_fire_attack("Special") is False
            assert game_app.player_fire_attack("Standard") is True
    assert usable == [False] * locked_turns + [True]


def test_bleed_at_turn_start_can_end_the_match(game_app: CanopyClashGame) -> None:
    game_app.start_match()
    player = game_app.player_team.units[0]
    player.hp = 2
    player.bleed_turns = 2
    game_app._begin_player_turn()
    assert game_app.state == "GAME_OVER"
    assert game_app.winner_is_player is False
    assert game_app.match_stats["ai"]["damage"] == 2


def test_player_victory_ai_defeat_and_rematch_or_menu(game_app: CanopyClashGame) -> None:
    game_app.start_match()
    enemy = game_app.ai_team.units[0]
    enemy.hp = 1
    game_app.player_fire_attack("Standard")
    _hit_now(game_app, enemy)
    if game_app.state != "GAME_OVER":  # a 0-damage roll is possible; finish it off
        enemy.hp = 0
        game_app._check_victory_condition()
    assert game_app.state == "GAME_OVER"
    assert game_app.winner_is_player is True and "VICTORY" in game_app.winner_text
    game_app.update(0.016)
    game_app.draw()

    rematch_click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": game_app.btn_rematch.rect.center}
    )
    game_app.handle_event(rematch_click)
    assert game_app.state == "PLAYER_TURN" and game_app.round_number == 1
    assert game_app.match_stats["player"]["damage"] == 0

    game_app.player_team.units[0].hp = 0
    assert game_app._check_victory_condition() is True
    assert game_app.winner_is_player is False and "DEFEAT" in game_app.winner_text
    game_app.update(0.016)
    game_app.draw()

    setup_click = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": game_app.btn_play_again.rect.center}
    )
    game_app.handle_event(setup_click)
    assert game_app.state == "SETUP"


def test_battle_event_logger_sound_and_floating_text(tmp_path: Path) -> None:
    log_file = tmp_path / "events.txt"
    logger = EventLogger(filepath=str(log_file), reset_file=True)
    line = logger.log("Kong hurled a Durian!", category="attack")
    ts_re = re.compile(r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\] Kong hurled a Durian!$")
    assert ts_re.match(line)
    assert len(logger.entries) == 1
    logger.clear_sidebar()
    assert len(logger.entries) == 0
    disk_lines = log_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(disk_lines) == 1 and ts_re.match(disk_lines[0])

    snd = SoundManager(muted=False)
    for name in SoundManager.SOUND_NAMES:
        assert name in snd.wav_bytes and len(snd.wav_bytes[name]) > 200
    assert snd.toggle_mute() is True
    assert snd.toggle_mute() is False

    popup = FloatingText("CRITICAL!", 400.0, 280.0, (255, 80, 80), lifetime=0.4)
    assert popup.is_alive is True
    popup.update(0.5)
    assert popup.is_alive is False
