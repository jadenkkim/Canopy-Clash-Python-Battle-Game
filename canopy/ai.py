"""
Enemy AI decisions: weighted action choice, unit/target selection, tactical
tree climbing and difficulty-scaled aiming.

The AI follows the same rules as the player; it only decides what to do.
"""

from __future__ import annotations

import random
from typing import Iterable, List, Optional, Tuple

from canopy.config import (
    AI_ACTION_WEIGHTS,
    AI_HURT_HP_RATIO,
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


def _profile(difficulty: str) -> dict[str, float]:
    return DIFFICULTY_PROFILES.get(difficulty, DIFFICULTY_PROFILES["Medium"])


def choose_ai_action(
    hp_ratio: float,
    available: Iterable[str],
    rng: Optional[random.Random] = None,
) -> str:
    """
    Weighted random choice between 'Standard', 'Special' and 'Defend'.

    HP >= 50%: 60 / 25 / 15; HP < 50%: 40 / 15 / 45. Unavailable actions are
    dropped and the remaining weights renormalised. Standard is the fallback.
    """
    r = rng if rng is not None else random
    table = AI_ACTION_WEIGHTS["hurt" if hp_ratio < AI_HURT_HP_RATIO else "healthy"]
    allowed = set(available)
    options = [(action, weight) for action, weight in table.items() if action in allowed]
    if not options:
        return "Standard"
    actions, weights = zip(*options)
    return r.choices(list(actions), weights=list(weights), k=1)[0]


def select_ai_attacker(living_ai: List[MonkeyUnit]) -> MonkeyUnit:
    """The AI attacks with its highest-ATK monkey (tie: more HP)."""
    return max(living_ai, key=lambda u: (u.effective_atk, u.hp))


def select_ai_target(living_players: List[MonkeyUnit]) -> MonkeyUnit:
    """The AI targets the lowest-HP player monkey (tie: lower DEF)."""
    return min(living_players, key=lambda u: (u.hp, u.defense))


def select_shield_unit(living_ai: List[MonkeyUnit]) -> Optional[MonkeyUnit]:
    """The shield goes to the lowest-HP AI monkey that can still defend."""
    candidates = [u for u in living_ai if u.can_defend()]
    return min(candidates, key=lambda u: u.hp) if candidates else None


def compute_smart_climb_direction(
    attacker: MonkeyUnit,
    target: MonkeyUnit,
    difficulty: str = "Medium",
    rng: Optional[random.Random] = None,
) -> int:
    """
    Pick a climb direction (`-1` up, `+1` down, `0` stay) from the target's
    height, the AI's own height bonus and HP. Easy/Medium sometimes wander
    randomly instead of following the strategy.
    """
    r = rng if rng is not None else random
    smart_prob = float(_profile(difficulty)["smart_climb_prob"])

    if r.random() > smart_prob:
        return r.choice((-1, 0, 1))

    # 1. Low HP: get off the very top, or out of the target's firing line
    if attacker.hp <= 45 and attacker.tree_y <= TREE_MIN_Y + CLIMB_STEP:
        return 1
    if attacker.hp <= 35 and abs(attacker.tree_y - target.tree_y) <= 24.0:
        if attacker.tree_y < TREE_MAX_Y - CLIMB_STEP and attacker.height_bonus() >= 2:
            return 1
        if attacker.tree_y > TREE_MIN_Y + 1.0:
            return -1

    # 2. Climb when below the target or short of the wanted height bonus
    if attacker.tree_y > target.tree_y + 10.0 and attacker.tree_y > TREE_MIN_Y + 1.0:
        return -1
    desired_bonus = MAX_HEIGHT_BONUS if difficulty == "Hard" else 2
    if attacker.height_bonus() < desired_bonus and attacker.tree_y > TREE_MIN_Y + 1.0:
        return -1

    # 3. Drop a little when hurt and the target sits far below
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
) -> Tuple[float, float]:
    """
    Perfect (angle, power) for the target plus the difficulty's aim error
    (Easy +/-7 deg / +/-9 %, Medium +/-2.4 / +/-3, Hard +/-0.6 / +/-0.9).
    The stamina spread is applied later, exactly as for the player.
    """
    r = rng if rng is not None else random
    profile = _profile(difficulty)
    exact_angle, exact_power = solve_ballistic_aim(start_x, start_y, target_x, target_y)
    ang_err = float(profile["angle_spread"])
    pwr_err = float(profile["power_spread"])

    angle = max(
        float(MIN_ANGLE),
        min(float(MAX_ANGLE), round(exact_angle + r.uniform(-ang_err, ang_err), 1)),
    )
    power = max(
        float(MIN_POWER),
        min(float(MAX_POWER), round(exact_power + r.uniform(-pwr_err, pwr_err), 1)),
    )
    return angle, power
