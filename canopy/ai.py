"""
Enemy AI decision helpers: smart tree-climb direction and shot parameter
(angle, power, weapon) selection per difficulty.
"""

from __future__ import annotations

import random
from typing import Optional, Tuple

from canopy.config import (
    ATTACK_TYPES,
    CLIMB_STEP,
    DIFFICULTY_PROFILES,
    MAX_ANGLE,
    MAX_HEIGHT_BONUS,
    MAX_POWER,
    MIN_ANGLE,
    MIN_POWER,
    TREE_MAX_Y,
    TREE_MIN_Y,
)
from canopy.units import MonkeyUnit
from canopy.physics import solve_ballistic_aim


def compute_smart_climb_direction(
    attacker: "MonkeyUnit",
    target: "MonkeyUnit",
    difficulty: str = "Medium",
    rng: Optional[random.Random] = None,
) -> int:
    """
    Determine tactical trunk climb direction (`-1` = Up, `+1` = Down, `0` = Hold)
    based on target altitude, height-advantage bonus, unit HP, and AI difficulty.
    """
    if difficulty not in DIFFICULTY_PROFILES:
        difficulty = "Medium"
    r = rng if rng is not None else random
    smart_prob = float(DIFFICULTY_PROFILES[difficulty]["smart_climb_prob"])  # type: ignore[arg-type]

    # Easy / Medium occasional non-optimal wander
    if r.random() > smart_prob:
        return r.choice((-1, 0, 1))

    # 1. Low-HP evasive descent/reposition when cornered high or matched to target's line of fire
    if attacker.hp <= 45 and attacker.tree_y <= TREE_MIN_Y + CLIMB_STEP:
        return 1
    if attacker.hp <= 35 and abs(attacker.tree_y - target.tree_y) <= 24.0:
        if attacker.tree_y < TREE_MAX_Y - CLIMB_STEP and attacker.height_bonus() >= 2:
            return 1
        if attacker.tree_y > TREE_MIN_Y + 1.0:
            return -1

    # 2. Climb up when below target altitude or lacking height-advantage damage bonus
    if attacker.tree_y > target.tree_y + 10.0 and attacker.tree_y > TREE_MIN_Y + 1.0:
        return -1

    desired_bonus = MAX_HEIGHT_BONUS if difficulty == "Hard" else 2
    if attacker.height_bonus() < desired_bonus and attacker.tree_y > TREE_MIN_Y + 1.0:
        return -1

    # 3. Descend slightly if target is far below near the jungle floor and AI is moderately hurt
    if (target.tree_y - attacker.tree_y) > 195.0 and attacker.hp < 65:
        if attacker.tree_y < TREE_MAX_Y - CLIMB_STEP:
            return 1

    return 0


def compute_ai_shot_parameters(
    start_x: float,
    start_y: float,
    target_x: float,
    target_y: float,
    difficulty: str = "Medium",
    rng: Optional[random.Random] = None,
) -> Tuple[str, float, float]:
    """
    Select throwable weapon and compute difficulty-scaled `(weapon, angle_deg, power_pct)`.
    Hard aims tightly with heavy throwables; Medium is balanced; Easy has wide variance.
    """
    if difficulty not in DIFFICULTY_PROFILES:
        difficulty = "Medium"
    r = rng if rng is not None else random
    profile = DIFFICULTY_PROFILES[difficulty]

    weights = list(profile["weapon_weights"])  # type: ignore[arg-type]
    weapon = r.choices(population=list(ATTACK_TYPES), weights=weights, k=1)[0]

    exact_angle, exact_power = solve_ballistic_aim(start_x, start_y, target_x, target_y)
    ang_spread = float(profile["angle_spread"])  # type: ignore[arg-type]
    pwr_spread = float(profile["power_spread"])  # type: ignore[arg-type]

    varied_angle = max(
        float(MIN_ANGLE),
        min(
            float(MAX_ANGLE),
            round(exact_angle + r.uniform(-ang_spread, ang_spread), 1),
        ),
    )
    varied_power = max(
        float(MIN_POWER),
        min(
            float(MAX_POWER),
            round(exact_power + r.uniform(-pwr_spread, pwr_spread), 1),
        ),
    )
    return weapon, varied_angle, varied_power
