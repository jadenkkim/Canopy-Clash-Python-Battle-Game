"""Unit tests for MonkeyUnit stats, climbing, elevation bonuses, role passives, and promotions."""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from canopy_clash import (  # noqa: E402
    CLIMB_STEP,
    EventLogger,
    MAX_HP,
    MonkeyUnit,
    TREE_MAX_Y,
    TREE_MIN_Y,
    roll_profession_stats,
)


def test_warrior_and_tanker_stat_generation_bounds() -> None:
    """Verify Warrior (ATK 5-20, DEF 1-10) and Tanker (ATK 1-10, DEF 5-15) stat bounds."""
    rng = random.Random(5001)
    for _ in range(200):
        w_atk, w_def = roll_profession_stats("Warrior", rng=rng)
        assert 5 <= w_atk <= 20
        assert 1 <= w_def <= 10

        t_atk, t_def = roll_profession_stats("Tanker", rng=rng)
        assert 1 <= t_atk <= 10
        assert 5 <= t_def <= 15

    warrior = MonkeyUnit("Kong", profession="Warrior", is_player=True)
    assert warrior.hp == MAX_HP == 100
    assert warrior.max_hp == 100
    assert warrior.exp == 0
    assert warrior.rank == 1
    assert warrior.is_alive is True
    assert 5 <= warrior.atk <= 20
    assert 1 <= warrior.defense <= 10

    tanker = MonkeyUnit("Bananzo", profession="Tanker", is_player=True)
    assert 1 <= tanker.atk <= 10
    assert 5 <= tanker.defense <= 15


def test_invalid_profession_raises_value_error() -> None:
    """Verify invalid profession names are rejected cleanly."""
    with pytest.raises(ValueError):
        roll_profession_stats("Mage")
    with pytest.raises(ValueError):
        MonkeyUnit("BadRole", profession="Assassin")


def test_tree_climbing_boundaries_and_dead_unit_guard() -> None:
    """Verify climb() respects [TREE_MIN_Y, TREE_MAX_Y], zero direction, and alive state."""
    monkey = MonkeyUnit("Climber", "Warrior", tree_y=TREE_MAX_Y)
    assert monkey.climb(0) is False
    assert monkey.climb(1) is False
    assert monkey.tree_y == TREE_MAX_Y

    steps = 0
    while monkey.climb(-1):
        steps += 1
    assert steps == int(round((TREE_MAX_Y - TREE_MIN_Y) / CLIMB_STEP))
    assert monkey.tree_y == TREE_MIN_Y
    assert monkey.climb(-1) is False

    # Defeated units cannot climb
    monkey.hp = 0
    assert monkey.is_alive is False
    assert monkey.climb(1) is False


def test_elevation_height_damage_bonuses() -> None:
    """Verify height_bonus() scales monotonically from 0 at TREE_MAX_Y to +3 at TREE_MIN_Y."""
    monkey = MonkeyUnit("Scout", "Warrior", tree_y=TREE_MAX_Y)
    assert monkey.height_bonus() == 0

    monkey.tree_y = (TREE_MIN_Y + TREE_MAX_Y) / 2.0
    assert monkey.height_bonus() in (1, 2)

    monkey.tree_y = TREE_MIN_Y
    assert monkey.height_bonus() == 3


def test_warrior_turn_start_and_attack_bonuses(tmp_path: Path) -> None:
    """Verify Warrior +1 ATK/turn and heavy/high-altitude attack bonuses."""
    logger = EventLogger(filepath=str(tmp_path / "warrior.log"), reset_file=True)
    warrior = MonkeyUnit("Wukong", "Warrior", tree_y=TREE_MAX_Y, atk=12, defense=6)

    assert warrior.role_turn_start_effect(logger) == 1
    assert warrior.atk == 13
    assert warrior.role_turn_start_effect(logger) == 1
    assert warrior.atk == 14

    # At bottom of tree (height_bonus == 0): heavy throw bonus only
    assert warrior.role_attack_bonus("Standard") == 0
    assert warrior.role_attack_bonus("Trash Can") == 0
    assert warrior.role_attack_bonus("Coconut") == 2
    assert warrior.role_attack_bonus("Durian") == 4

    # At canopy peak (height_bonus == 3): +2 extra high-altitude bonus
    warrior.tree_y = TREE_MIN_Y
    assert warrior.role_attack_bonus("Standard") == 2
    assert warrior.role_attack_bonus("Coconut") == 4
    assert warrior.role_attack_bonus("Durian") == 6


def test_tanker_turn_start_healing_and_damage_reduction(tmp_path: Path) -> None:
    """Verify Tanker +4 HP regen when HP < 60 and 20% incoming damage reduction (min 1)."""
    logger = EventLogger(filepath=str(tmp_path / "tanker.log"), reset_file=True)
    tanker = MonkeyUnit("Bastion", "Tanker", tree_y=TREE_MAX_Y, atk=6, defense=12)

    assert tanker.role_attack_bonus("Durian") == 0

    # No healing at or above 60 HP
    tanker.hp = 60
    assert tanker.role_turn_start_effect(logger) == 0
    assert tanker.hp == 60

    # +4 HP recovery below 60 HP
    tanker.hp = 48
    assert tanker.role_turn_start_effect(logger) == 4
    assert tanker.hp == 52

    # 20% incoming damage reduction with minimum 1 when raw_damage > 0
    assert tanker.role_incoming_damage_modifier(-15) == 0
    assert tanker.role_incoming_damage_modifier(0) == 0
    assert tanker.role_incoming_damage_modifier(1) == 1
    assert tanker.role_incoming_damage_modifier(25) == 20
    assert tanker.role_incoming_damage_modifier(50) == 40

    dealt = tanker.take_damage(25)
    assert dealt == 20
    assert tanker.hp == 32
    assert tanker.hit_flash_timer > 0.0


def test_exp_accumulation_and_multi_rank_promotions(tmp_path: Path) -> None:
    """Verify multi-level while exp >= 100 promotion loop (+2 ATK, +1 DEF per rank)."""
    log_file = tmp_path / "promo.log"
    logger = EventLogger(filepath=str(log_file), reset_file=True)
    hero = MonkeyUnit("Champ", "Warrior", atk=15, defense=7)

    assert hero.gain_exp(0, logger) == 0
    assert hero.gain_exp(45, logger) == 0
    assert hero.rank == 1
    assert hero.exp == 45

    # Gain 280 EXP -> total 325 EXP -> 3 promotions (Rank 1 -> 4), 25 EXP remaining
    ranks = hero.gain_exp(280, logger)
    assert ranks == 3
    assert hero.rank == 4
    assert hero.exp == 25
    assert hero.atk == 15 + 3 * 2
    assert hero.defense == 7 + 3 * 1

    log_content = log_file.read_text(encoding="utf-8")
    assert "Rank 2" in log_content
    assert "Rank 3" in log_content
    assert "Rank 4" in log_content
