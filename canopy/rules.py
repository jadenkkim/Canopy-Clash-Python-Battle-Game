"""
Pure combat-rule helpers: AI naming, profession stat rolls, aim accuracy,
damage and EXP formulas. No Pygame state is touched here.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Optional, Tuple

from canopy.config import (
    DIRECT_HIT_RADIUS,
    PROFESSION_RANGES,
    SPLASH_HIT_RADIUS,
    THROWABLE_BASE_DAMAGE,
)

if TYPE_CHECKING:  # type hints only: canopy.units imports this module at runtime
    from canopy.units import MonkeyUnit


# ---------------------------------------------------------------------------
# Combat Calculation & Helper Functions
# ---------------------------------------------------------------------------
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
    """Return randomized (atk, defense) within CS5001 bounds for the profession."""
    if profession not in PROFESSION_RANGES:
        raise ValueError(f"Unknown profession: {profession}")
    r = rng if rng is not None else random
    atk_lo, atk_hi = PROFESSION_RANGES[profession]["atk"]
    def_lo, def_hi = PROFESSION_RANGES[profession]["def"]
    return r.randint(atk_lo, atk_hi), r.randint(def_lo, def_hi)


def compute_aim_accuracy(closest_distance: float) -> float:
    """
    Map projectile closest-approach distance (px) to an accuracy multiplier.

    - Direct Hit (<= DIRECT_HIT_RADIUS): 1.0
    - Canopy Graze / Splash (DIRECT_HIT_RADIUS..SPLASH_HIT_RADIUS): 0.45..0.90
    - Wide Miss (> SPLASH_HIT_RADIUS): 0.0
    """
    if closest_distance <= DIRECT_HIT_RADIUS:
        return 1.0
    if closest_distance <= SPLASH_HIT_RADIUS:
        ratio = (SPLASH_HIT_RADIUS - closest_distance) / (
            SPLASH_HIT_RADIUS - DIRECT_HIT_RADIUS
        )
        return round(0.45 + 0.45 * ratio, 3)
    return 0.0


def calculate_raw_damage(
    attacker: "MonkeyUnit",
    target: "MonkeyUnit",
    attack_type: str,
    aim_accuracy: float = 1.0,
    rng: Optional[random.Random] = None,
    apply_role_bonus: bool = True,
) -> int:
    """
    Calculate pre-shield combat damage (>= 0) according to attack type.

    - Standard Attack:
        max(0, Attacker.ATK - Target.DEF + random(-5, 10) + height_bonus + role_attack_bonus)
    - Throwable Items (Trash Can=20, Coconut=30, Durian=40):
        Base damage modified by stat offset (ATK - DEF), height bonus,
        Warrior role_attack_bonus, and trajectory aim accuracy, clamped to >= 0.
    """
    if attack_type not in THROWABLE_BASE_DAMAGE:
        raise ValueError(f"Unknown attack type: {attack_type}")

    r = rng if rng is not None else random
    h_bonus = attacker.height_bonus()
    role_bonus = attacker.role_attack_bonus(attack_type) if apply_role_bonus else 0

    if attack_type == "Standard":
        if aim_accuracy <= 0.0:
            return 0
        rand_val = r.randint(-5, 10)
        raw = attacker.atk - target.defense + rand_val + h_bonus + role_bonus
        return max(0, int(raw))

    if aim_accuracy <= 0.0:
        return 0

    base = THROWABLE_BASE_DAMAGE[attack_type]
    stat_offset = attacker.atk - target.defense
    modified = (base + stat_offset + h_bonus + role_bonus) * aim_accuracy
    return max(0, int(round(modified)))


def calculate_target_exp(target_def: int, actual_damage: int) -> int:
    """
    Calculate defender EXP earned from surviving or blocking an attack.

    - Base EXP = Target.DEF
    - +20% bonus if actual_damage > 10
    - +50% bonus if actual_damage <= 0 (including shield blocks)
    """
    if actual_damage > 10:
        return int(round(target_def * 1.20))
    if actual_damage <= 0:
        return int(round(target_def * 1.50))
    return int(target_def)
