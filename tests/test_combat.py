"""Unit tests for damage formulas, accuracy, stamina spread, low-HP crits and defender EPX."""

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
    MAX_ANGLE,
    MAX_POWER,
    MIN_ANGLE,
    MIN_POWER,
    SPLASH_HIT_RADIUS,
    THROWABLE_BASE_DAMAGE,
    TREE_MAX_Y,
    TREE_MIN_Y,
    apply_low_hp_crit,
    apply_stamina_spread,
    calculate_raw_damage,
    calculate_target_epx,
    compute_aim_accuracy,
    create_monkey,
    round_half_up,
    stamina_spread,
)


def _roll(seed: int) -> int:
    return random.Random(seed).randint(-5, 10)


def test_standard_attack_formula_with_profession_bonus() -> None:
    """Standard = max(0, ATK - DEF + R + H + B); B is +1 / +2 / +0 by profession."""
    target = create_monkey("Target", "Durian", tree_y=TREE_MAX_Y, atk=12, defense=5)
    for prof, bonus in (("TrashCan", 1), ("Coconut", 2), ("Durian", 0)):
        attacker = create_monkey("A", prof, tree_y=TREE_MAX_Y, atk=12, defense=5)
        dmg = calculate_raw_damage(attacker, target, "Standard", rng=random.Random(7))
        assert dmg == max(0, 12 - 5 + _roll(7) + 0 + bonus)

    # Clamped to 0 when DEF dwarfs ATK
    weak = create_monkey("Weak", "TrashCan", tree_y=TREE_MAX_Y, atk=1, defense=5)
    wall = create_monkey("Wall", "TrashCan", tree_y=TREE_MAX_Y, atk=5, defense=50)
    for seed in range(30):
        assert calculate_raw_damage(weak, wall, "Standard", rng=random.Random(seed)) == 0

    with pytest.raises(ValueError):
        calculate_raw_damage(weak, wall, "Banana Peel")


def test_special_attack_formula_base_accuracy_and_miss() -> None:
    """Special = max(0, round((Base + ATK - DEF + R + H) x Acc)); a miss deals 0."""
    assert THROWABLE_BASE_DAMAGE == {"Trash Can": 12, "Coconut": 12, "Durian": 18}

    target = create_monkey("T", "TrashCan", tree_y=TREE_MAX_Y, atk=10, defense=10)
    for prof, base in (("TrashCan", 12), ("Coconut", 12), ("Durian", 18)):
        attacker = create_monkey("A", prof, tree_y=TREE_MAX_Y, atk=10, defense=10)
        full = calculate_raw_damage(attacker, target, "Special", 1.0, rng=random.Random(3))
        assert full == max(0, base + _roll(3))
        graze = calculate_raw_damage(attacker, target, "Special", 0.5, rng=random.Random(3))
        assert graze == max(0, round_half_up((base + _roll(3)) * 0.5))
        assert calculate_raw_damage(attacker, target, "Special", 0.0) == 0


def test_height_coconut_passive_and_durian_fury_enter_the_formula() -> None:
    """H includes the Coconut High Ground passive; ATK includes Durian fury and levels."""
    target = create_monkey("T", "TrashCan", tree_y=TREE_MAX_Y, atk=10, defense=10)

    coconut = create_monkey("C", "Coconut", tree_y=TREE_MIN_Y, atk=10, defense=5)
    assert coconut.height_bonus() == 3
    assert coconut.attack_height_bonus() == 5  # +3 height, +2 High Ground
    dmg = calculate_raw_damage(coconut, target, "Standard", rng=random.Random(1))
    assert dmg == max(0, 10 - 10 + _roll(1) + 5 + 2)

    durian = create_monkey("D", "Durian", tree_y=TREE_MAX_Y, atk=12, defense=4)
    durian.fury = 5
    assert durian.effective_atk == 17
    dmg = calculate_raw_damage(durian, target, "Special", 1.0, rng=random.Random(2))
    assert dmg == max(0, 18 + 17 - 10 + _roll(2))


def test_low_hp_critical_hit() -> None:
    """Attacker HP <= 30 and damage > 0 -> 25% chance of x1.5 (rounded half up)."""
    class FixedRng:
        def __init__(self, value: float) -> None:
            self.value = value

        def random(self) -> float:
            return self.value

    assert apply_low_hp_crit(30, 9, FixedRng(0.10)) == (14, True)  # 13.5 -> 14
    assert apply_low_hp_crit(30, 9, FixedRng(0.30)) == (9, False)
    assert apply_low_hp_crit(31, 9, FixedRng(0.0)) == (9, False)  # HP too high
    assert apply_low_hp_crit(10, 0, FixedRng(0.0)) == (0, False)  # no damage, no crit

    crits = sum(apply_low_hp_crit(20, 10, random.Random(s))[1] for s in range(4000))
    assert 0.21 < crits / 4000 < 0.29


def test_direct_graze_and_miss_accuracy_tiers() -> None:
    """compute_aim_accuracy: 1.0 direct, 0.90 -> 0.45 graze, 0.0 miss."""
    assert compute_aim_accuracy(0.0) == 1.0
    assert compute_aim_accuracy(DIRECT_HIT_RADIUS) == 1.0
    mid_acc = compute_aim_accuracy((DIRECT_HIT_RADIUS + SPLASH_HIT_RADIUS) / 2.0)
    assert 0.45 < mid_acc < 0.90
    assert compute_aim_accuracy(SPLASH_HIT_RADIUS) == pytest.approx(0.45, abs=1e-3)
    assert compute_aim_accuracy(SPLASH_HIT_RADIUS + 0.1) == 0.0
    assert compute_aim_accuracy(250.0) == 0.0


def test_stamina_spread_size_and_application() -> None:
    """Spread: angle +/-(2 + 10(1-S/100)) deg, power +/-(2 + 12(1-S/100)) %."""
    assert stamina_spread(100) == pytest.approx((2.0, 2.0))
    assert stamina_spread(50) == pytest.approx((7.0, 8.0))
    assert stamina_spread(0) == pytest.approx((12.0, 14.0))
    assert stamina_spread(250) == pytest.approx((2.0, 2.0))  # clamped

    rng = random.Random(9)
    for _ in range(500):
        ang, pwr = apply_stamina_spread(45, 60, 50, rng)
        assert 45 - 7.0 <= ang <= 45 + 7.0
        assert 60 * 0.92 - 1e-9 <= pwr <= 60 * 1.08 + 1e-9
    # Results never leave the aiming bounds
    for _ in range(300):
        ang, pwr = apply_stamina_spread(MAX_ANGLE, MAX_POWER, 0, rng)
        assert MIN_ANGLE <= ang <= MAX_ANGLE and MIN_POWER <= pwr <= MAX_POWER


def test_round_half_up_and_defender_epx() -> None:
    """Rulebook rounding (.5 up) and defender EPX = DEF x1.2 / x1 / x1.5."""
    assert round_half_up(4.5) == 5
    assert round_half_up(2.5) == 3
    assert round_half_up(5.6) == 6
    assert round_half_up(5.4) == 5

    assert calculate_target_epx(target_def=10, actual_damage=1) == 10
    assert calculate_target_epx(target_def=10, actual_damage=10) == 10
    assert calculate_target_epx(target_def=10, actual_damage=11) == 12
    assert calculate_target_epx(target_def=15, actual_damage=30) == 18
    assert calculate_target_epx(target_def=10, actual_damage=0) == 15
    assert calculate_target_epx(target_def=3, actual_damage=0) == 5  # 4.5 rounds up
