"""Unit tests for Standard Attack, Throwable items, accuracy bands, and defender EXP."""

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
    DIRECT_HIT_RADIUS,
    MonkeyUnit,
    SPLASH_HIT_RADIUS,
    THROWABLE_BASE_DAMAGE,
    TREE_MAX_Y,
    TREE_MIN_Y,
    calculate_raw_damage,
    calculate_target_exp,
    compute_aim_accuracy,
)


def test_standard_attack_damage_formula_and_clamping() -> None:
    """Verify Standard Attack formula ATK - DEF + random(-5, 10) + height + role, clamped >= 0."""
    attacker = MonkeyUnit("A", "Tanker", tree_y=TREE_MAX_Y, atk=14, defense=8)
    target = MonkeyUnit("B", "Warrior", tree_y=TREE_MAX_Y, atk=10, defense=9)

    rng_check = random.Random(12345)
    expected_roll = rng_check.randint(-5, 10)

    rng_actual = random.Random(12345)
    dmg = calculate_raw_damage(attacker, target, "Standard", aim_accuracy=1.0, rng=rng_actual)
    assert dmg == max(0, 14 - 9 + expected_roll)

    # Zero damage when aim_accuracy <= 0
    assert calculate_raw_damage(attacker, target, "Standard", aim_accuracy=0.0) == 0

    # Clamped to 0 when target DEF far exceeds attacker ATK
    weak = MonkeyUnit("Weak", "Tanker", tree_y=TREE_MAX_Y, atk=1, defense=5)
    wall = MonkeyUnit("Wall", "Tanker", tree_y=TREE_MAX_Y, atk=5, defense=50)
    for seed in range(30):
        assert calculate_raw_damage(weak, wall, "Standard", 1.0, rng=random.Random(seed)) == 0


def test_throwable_item_damage_calculations() -> None:
    """Verify Trash Can (20), Coconut (30), and Durian (40) base and modified damages."""
    assert THROWABLE_BASE_DAMAGE == {
        "Standard": 0,
        "Trash Can": 20,
        "Coconut": 30,
        "Durian": 40,
    }

    # Neutral ATK == DEF, ground level (height_bonus=0), Tanker attacker (role_bonus=0)
    atk_u = MonkeyUnit("Thrower", "Tanker", tree_y=TREE_MAX_Y, atk=10, defense=10)
    def_u = MonkeyUnit("Receiver", "Warrior", tree_y=TREE_MAX_Y, atk=10, defense=10)
    assert calculate_raw_damage(atk_u, def_u, "Trash Can", aim_accuracy=1.0) == 20
    assert calculate_raw_damage(atk_u, def_u, "Coconut", aim_accuracy=1.0) == 30
    assert calculate_raw_damage(atk_u, def_u, "Durian", aim_accuracy=1.0) == 40

    # Warrior at peak height (+3 height bonus, +4 Durian heavy bonus, +2 high-altitude bonus)
    warrior_peak = MonkeyUnit("Sniper", "Warrior", tree_y=TREE_MIN_Y, atk=16, defense=6)
    # base=40, stat_offset=(16-10)=6, height=3, role=(4+2)=6 -> 55 on direct hit
    assert calculate_raw_damage(warrior_peak, def_u, "Durian", aim_accuracy=1.0) == 55
    # Grazing 0.50 accuracy scales proportionally
    assert calculate_raw_damage(warrior_peak, def_u, "Durian", aim_accuracy=0.5) == round(55 * 0.5)
    # Miss (0.0 accuracy) deals 0 damage
    assert calculate_raw_damage(warrior_peak, def_u, "Durian", aim_accuracy=0.0) == 0

    with pytest.raises(ValueError):
        calculate_raw_damage(atk_u, def_u, "Banana Peel")


def test_direct_graze_and_miss_accuracy_tiers() -> None:
    """Verify compute_aim_accuracy for direct hits, splash grazes, and misses."""
    assert compute_aim_accuracy(0.0) == 1.0
    assert compute_aim_accuracy(DIRECT_HIT_RADIUS) == 1.0

    mid_dist = (DIRECT_HIT_RADIUS + SPLASH_HIT_RADIUS) / 2.0
    mid_acc = compute_aim_accuracy(mid_dist)
    assert 0.45 < mid_acc < 0.90

    edge_acc = compute_aim_accuracy(SPLASH_HIT_RADIUS)
    assert edge_acc == pytest.approx(0.45, abs=1e-3)

    assert compute_aim_accuracy(SPLASH_HIT_RADIUS + 0.1) == 0.0
    assert compute_aim_accuracy(250.0) == 0.0


def test_defender_target_exp_bonuses() -> None:
    """Verify Target EXP base DEF, +20% for damage > 10, and +50% for damage <= 0."""
    # 1 <= damage <= 10 -> exact DEF
    assert calculate_target_exp(target_def=10, actual_damage=1) == 10
    assert calculate_target_exp(target_def=10, actual_damage=10) == 10

    # damage > 10 -> +20% bonus
    assert calculate_target_exp(target_def=10, actual_damage=11) == 12
    assert calculate_target_exp(target_def=15, actual_damage=30) == 18

    # damage <= 0 (including shield block) -> +50% bonus
    assert calculate_target_exp(target_def=10, actual_damage=0) == 15
    assert calculate_target_exp(target_def=12, actual_damage=0) == 18
