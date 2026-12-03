"""
Global constants: window layout, gameplay tuning values, profession
tables, difficulty profiles and the colour palette.

Every number in the rulebook lives here, so balance changes only touch
this file.
"""

from __future__ import annotations

import os
from typing import Tuple


# ---------------------------------------------------------------------------
# Window layout
# ---------------------------------------------------------------------------
WINDOW_WIDTH: int = 1280
WINDOW_HEIGHT: int = 760
ARENA_WIDTH: int = 930
SIDEBAR_X: int = 930
SIDEBAR_WIDTH: int = WINDOW_WIDTH - SIDEBAR_X  # 350 px
ARENA_HEIGHT: int = 555
HUD_Y: int = ARENA_HEIGHT
HUD_HEIGHT: int = WINDOW_HEIGHT - ARENA_HEIGHT  # 205 px
GROUND_Y: int = 515
FPS: int = 60

# ---------------------------------------------------------------------------
# Tree climbing
# ---------------------------------------------------------------------------
TREE_MIN_Y: float = 165.0  # top of the trunk (height bonus +3)
TREE_MAX_Y: float = 435.0  # bottom of the trunk (height bonus 0)
CLIMB_STEP: float = 30.0
MAX_HEIGHT_BONUS: int = 3
MAX_CLIMB_STEPS_PER_TURN: int = 2  # up and down both count; team total in 3v3
CLIMB_UP_STAMINA: int = 5  # climbing down is free
TREE_Y_NOTCHES: Tuple[float, ...] = tuple(
    TREE_MIN_Y + i * CLIMB_STEP
    for i in range(int(round((TREE_MAX_Y - TREE_MIN_Y) / CLIMB_STEP)) + 1)
)

# ---------------------------------------------------------------------------
# Aiming & projectile physics
# ---------------------------------------------------------------------------
MIN_ANGLE: int = 15
MAX_ANGLE: int = 75
MIN_POWER: int = 35
MAX_POWER: int = 100
START_ANGLE: int = 45
START_POWER: int = 67
GRAVITY: float = 520.0
MAX_LAUNCH_SPEED: float = 780.0
DIRECT_HIT_RADIUS: float = 38.0
SPLASH_HIT_RADIUS: float = 95.0
PREVIEW_EXTRA_TIME: float = 0.2  # preview line runs until apex + 0.2 s

# Stamina spread applied to a Special throw at release:
#   angle  +/- (2 + 10 x (1 - S/100)) degrees
#   power  x (1 +/- (2 + 12 x (1 - S/100)) %)
SPREAD_ANGLE_BASE: float = 2.0
SPREAD_ANGLE_SCALE: float = 10.0
SPREAD_POWER_BASE: float = 2.0
SPREAD_POWER_SCALE: float = 12.0

# ---------------------------------------------------------------------------
# Combat
# ---------------------------------------------------------------------------
MAX_HP: int = 100
DAMAGE_ROLL_RANGE: Tuple[int, int] = (-5, 10)  # R in every damage formula

EPX_PER_LEVEL: int = 100
LEVEL_UP_ATK_BONUS: int = 2
LEVEL_UP_DEF_BONUS: int = 1

MAX_SHIELDS_PER_TEAM: int = 3
SHIELD_DAMAGE_DIVISOR: int = 2  # shielded hit = damage // 2

LOW_HP_CRIT_THRESHOLD: int = 30  # attacker HP <= 30 ...
LOW_HP_CRIT_CHANCE: float = 0.25  # ... has a 25% chance ...
LOW_HP_CRIT_MULTIPLIER: float = 1.5  # ... to deal x1.5 damage

# Stamina
MAX_STAMINA: int = 100
PLAYER_START_STAMINA: int = 70  # offsets the player's first-move advantage
AI_START_STAMINA: int = 100
STAMINA_REGEN_PER_TURN: int = 15  # every own turn start except the first
DEFEND_STAMINA_BONUS: int = 15

# Side effects from Special attacks
BLEED_DAMAGE_PER_TURN: int = 2
BLEED_TURNS: int = 3
STUN_TURNS: int = 1

# ---------------------------------------------------------------------------
# Professions
# ---------------------------------------------------------------------------
PROFESSIONS: Tuple[str, ...] = ("TrashCan", "Coconut", "Durian")

PROFESSION_LABELS: dict[str, str] = {
    "TrashCan": "Trash Can Monkey",
    "Coconut": "Coconut Monkey",
    "Durian": "Durian Monkey",
}

PROFESSION_RANGES: dict[str, dict[str, Tuple[int, int]]] = {
    "TrashCan": {"atk": (8, 12), "def": (6, 10)},
    "Coconut": {"atk": (10, 14), "def": (4, 8)},
    "Durian": {"atk": (11, 15), "def": (2, 6)},  # was 12-16, tuned 2026-12-02
}

PROFESSION_PASSIVE_NOTES: dict[str, str] = {
    "TrashCan": "Iron Skin: unshielded hits x0.8 (min 1)",
    "Coconut": "High Ground: +1/+2 DMG high up, free climbs",
    "Durian": "Fury: +1 ATK every turn (max +5)",
}

# Passives
TRASHCAN_ARMOR_MULTIPLIER: float = 0.80  # unshielded hits x0.8 (min 1)
COCONUT_HEIGHT_PASSIVE: dict[int, int] = {2: 1, 3: 2}  # extra damage by height bonus
DURIAN_FURY_PER_TURN: int = 1
DURIAN_FURY_MAX: int = 5

# Standard attack (auto-aim, always hits): name, damage bonus, stamina cost
STANDARD_ATTACKS: dict[str, dict[str, object]] = {
    "TrashCan": {"name": "Bottle Cap", "bonus": 1, "stamina": 8},
    "Coconut": {"name": "Coconut Shell", "bonus": 2, "stamina": 10},
    "Durian": {"name": "Durian Branch", "bonus": 0, "stamina": 12},
}

# Special attack (manual aim, stamina spread): throwable, base damage,
# stamina cost, cooldown (own turns locked after use) and side effect.
SPECIAL_ATTACKS: dict[str, dict[str, object]] = {
    "TrashCan": {"item": "Trash Can", "base": 12, "stamina": 15, "cooldown": 2, "effect": "Stun"},
    "Coconut": {"item": "Coconut", "base": 12, "stamina": 20, "cooldown": 1, "effect": "Slide"},  # base was 10
    "Durian": {"item": "Durian", "base": 18, "stamina": 30, "cooldown": 2, "effect": "Bleed"},
}

THROWABLE_BASE_DAMAGE: dict[str, int] = {
    str(spec["item"]): int(spec["base"]) for spec in SPECIAL_ATTACKS.values()  # type: ignore[call-overload]
}

ATTACK_KINDS: Tuple[str, ...] = ("Standard", "Special")
PLAYER_ACTIONS: Tuple[str, ...] = ("Standard", "Special", "Defend")

# ---------------------------------------------------------------------------
# AI
# ---------------------------------------------------------------------------
AI_THINK_SECONDS: float = 0.72
AI_HURT_HP_RATIO: float = 0.5
AI_ACTION_WEIGHTS: dict[str, dict[str, int]] = {
    "healthy": {"Standard": 60, "Special": 25, "Defend": 15},  # HP >= 50%
    "hurt": {"Standard": 40, "Special": 15, "Defend": 45},  # HP < 50%
}

DIFFICULTY_LEVELS: Tuple[str, ...] = ("Easy", "Medium", "Hard")

DIFFICULTY_PROFILES: dict[str, dict[str, float]] = {
    "Easy": {
        "angle_spread": 7.0,
        "power_spread": 9.0,
        "max_climb_steps": 1,
        "smart_climb_prob": 0.40,
    },
    "Medium": {
        "angle_spread": 2.4,
        "power_spread": 3.0,
        "max_climb_steps": 1,
        "smart_climb_prob": 0.82,
    },
    "Hard": {
        "angle_spread": 0.6,
        "power_spread": 0.9,
        "max_climb_steps": 2,
        "smart_climb_prob": 1.00,
    },
}

# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
COL_BG_DARK = (16, 26, 24)
COL_PANEL_BG = (22, 35, 32)
COL_PANEL_CARD = (30, 47, 43)
COL_PANEL_BORDER = (64, 98, 86)
COL_SIDEBAR_BG = (18, 28, 27)
COL_GOLD = (250, 204, 21)
COL_AMBER = (245, 158, 11)
COL_EMERALD = (34, 197, 94)
COL_CYAN_SHIELD = (56, 226, 255)
COL_RED = (230, 57, 70)
COL_STAMINA = (96, 165, 250)
COL_TEXT_LIGHT = (241, 245, 249)
COL_TEXT_MUTED = (148, 163, 184)
COL_DISABLED_BG = (42, 52, 50)
COL_DISABLED_TEXT = (100, 114, 110)

PROFESSION_COLORS: dict[str, Tuple[int, int, int]] = {
    "TrashCan": (148, 163, 184),  # steel grey
    "Coconut": (217, 140, 72),  # coconut brown
    "Durian": (190, 214, 60),  # durian green
}

# The battle log is written to the repository root (one level above canopy/).
_REPO_ROOT: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_LOG_FILENAME: str = os.path.join(_REPO_ROOT, "battle_event_log.txt")
