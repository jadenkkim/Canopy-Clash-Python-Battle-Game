"""
Pure combat-rule helpers: AI naming, profession stat rolls, aim accuracy,
stamina spread, damage, low-HP critical hits and EPX formulas.
No Pygame state is touched here.
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Optional, Tuple

from canopy.config import (
    ATTACK_KINDS,
    DAMAGE_ROLL_RANGE,
    DIRECT_HIT_RADIUS,
    LOW_HP_CRIT_CHANCE,
    LOW_HP_CRIT_MULTIPLIER,
    LOW_HP_CRIT_THRESHOLD,
    MAX_ANGLE,
    MAX_POWER,
    MAX_STAMINA,
    MIN_ANGLE,
    MIN_POWER,
    PROFESSION_RANGES,
    SPLASH_HIT_RADIUS,
    SPREAD_ANGLE_BASE,
    SPREAD_ANGLE_SCALE,
    SPREAD_POWER_BASE,
    SPREAD_POWER_SCALE,
)

if TYPE_CHECKING:  # type hints only: canopy.units imports this module at runtime
    from canopy.units import MonkeyUnit


def round_half_up(value: float) -> int:
    """Round to the nearest integer with .5 going up (the rulebook's rounding)."""
    return int(math.floor(value + 0.5))


def generate_ai_name(existing_names: Optional[set[str]] = None) -> str:
    """Generate a unique AI unit name formatted strictly as 'AI' + two digits."""
    used = existing_names or set()
    for _ in range(200):
        candidate = f"AI{random.randint(0, 99):02d}"
        if candidate not in used:
            return candidate
    return f"AI{random.randint(0, 99):02d}"


def roll_profession_stats(
    profession: str, rng: Optional[random.Random] = None
) -> Tuple[int, int]:
    """Return random (atk, defense) integers inside the profession's ranges (inclusive)."""
    if profession not in PROFESSION_RANGES:
        raise ValueError(f"Unknown profession: {profession}")
    r = rng if rng is not None else random
    atk_lo, atk_hi = PROFESSION_RANGES[profession]["atk"]
    def_lo, def_hi = PROFESSION_RANGES[profession]["def"]
    return r.randint(atk_lo, atk_hi), r.randint(def_lo, def_hi)


def compute_aim_accuracy(closest_distance: float) -> float:
    """
    Map projectile closest-approach distance (px) to an accuracy multiplier.

    - Direct hit (<= 38 px): 1.0
    - Graze (38..95 px): 0.90 -> 0.45, linear in distance
    - Miss (> 95 px): 0.0
    """
    if closest_distance <= DIRECT_HIT_RADIUS:
        return 1.0
    if closest_distance <= SPLASH_HIT_RADIUS:
        ratio = (SPLASH_HIT_RADIUS - closest_distance) / (
            SPLASH_HIT_RADIUS - DIRECT_HIT_RADIUS
        )
        return round(0.45 + 0.45 * ratio, 3)
    return 0.0


def stamina_spread(stamina: float) -> Tuple[float, float]:
    """
    Return the maximum (angle_deg, power_pct) deviation of a Special throw.

    angle +/- (2 + 10 x (1 - S/100)) degrees and power x (1 +/- (2 + 12 x (1 - S/100)) %),
    so full stamina gives +/-2 deg / +/-2 % and empty stamina +/-12 deg / +/-14 %.
    """
    s = max(0.0, min(float(MAX_STAMINA), float(stamina))) / MAX_STAMINA
    tired = 1.0 - s
    return (
        SPREAD_ANGLE_BASE + SPREAD_ANGLE_SCALE * tired,
        SPREAD_POWER_BASE + SPREAD_POWER_SCALE * tired,
    )


def apply_stamina_spread(
    angle_deg: float,
    power_pct: float,
    stamina: float,
    rng: Optional[random.Random] = None,
) -> Tuple[float, float]:
    """Randomly deviate a throw (uniform inside the stamina spread), clamped to the aim bounds."""
    r = rng if rng is not None else random
    ang_dev, pwr_dev = stamina_spread(stamina)
    angle = angle_deg + r.uniform(-ang_dev, ang_dev)
    power = power_pct * (1.0 + r.uniform(-pwr_dev, pwr_dev) / 100.0)
    return (
        max(float(MIN_ANGLE), min(float(MAX_ANGLE), angle)),
        max(float(MIN_POWER), min(float(MAX_POWER), power)),
    )


def roll_damage_variance(rng: Optional[random.Random] = None) -> int:
    """Return R, the random integer (-5..+10) added to every attack."""
    r = rng if rng is not None else random
    lo, hi = DAMAGE_ROLL_RANGE
    return r.randint(lo, hi)


def calculate_raw_damage(
    attacker: "MonkeyUnit",
    target: "MonkeyUnit",
    attack_kind: str,
    aim_accuracy: float = 1.0,
    rng: Optional[random.Random] = None,
) -> int:
    """
    Calculate damage before crits, shields and armor (always >= 0).

    - Standard: max(0, ATK - DEF + R + H + B)                 (always hits)
    - Special:  max(0, round((Base + ATK - DEF + R + H) x Acc))

    ATK includes level-ups and Durian fury; H is the height bonus plus the
    Coconut passive; B is the profession's Standard bonus; Base is the
    profession's throwable base damage.
    """
    if attack_kind not in ATTACK_KINDS:
        raise ValueError(f"Unknown attack kind: {attack_kind}")

    if attack_kind == "Special" and aim_accuracy <= 0.0:
        return 0

    roll = roll_damage_variance(rng)
    offset = attacker.effective_atk - target.defense + roll + attacker.attack_height_bonus()

    if attack_kind == "Standard":
        return max(0, int(offset + attacker.standard_bonus))

    return max(0, round_half_up((attacker.special_base + offset) * aim_accuracy))


def apply_low_hp_crit(
    attacker_hp: int, damage: int, rng: Optional[random.Random] = None
) -> Tuple[int, bool]:
    """
    Low-HP critical hit: an attacker with HP <= 30 dealing damage > 0 has a 25%
    chance to multiply it by 1.5 (rounded). Returns (damage, is_crit).
    """
    if damage <= 0 or attacker_hp > LOW_HP_CRIT_THRESHOLD:
        return damage, False
    r = rng if rng is not None else random
    if r.random() < LOW_HP_CRIT_CHANCE:
        return round_half_up(damage * LOW_HP_CRIT_MULTIPLIER), True
    return damage, False


def calculate_target_epx(target_def: int, actual_damage: int) -> int:
    """
    Calculate the EPX a surviving defender earns from being attacked.

    - damage > 10: DEF x 1.2
    - damage 1..10: DEF
    - damage 0 (miss, zero damage): DEF x 1.5
    """
    if actual_damage > 10:
        return round_half_up(target_def * 1.20)
    if actual_damage <= 0:
        return round_half_up(target_def * 1.50)
    return int(target_def)
