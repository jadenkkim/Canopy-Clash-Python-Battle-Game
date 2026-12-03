"""
Global constants: window layout, gameplay tuning values, difficulty
profiles and the colour palette.
"""

from __future__ import annotations

import os
from typing import Tuple


# ---------------------------------------------------------------------------
# Global Constants & Configuration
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

# Tree-climbing bounds & step
TREE_MIN_Y: float = 165.0
TREE_MAX_Y: float = 435.0
CLIMB_STEP: float = 30.0
MAX_HEIGHT_BONUS: int = 3

AI_CANOPY_TREE_SLOTS: Tuple[float, ...] = (
    560.0,
    620.0,
    680.0,
    740.0,
    800.0,
    860.0,
)
TREE_Y_NOTCHES: Tuple[float, ...] = tuple(
    TREE_MIN_Y + i * CLIMB_STEP
    for i in range(int(round((TREE_MAX_Y - TREE_MIN_Y) / CLIMB_STEP)) + 1)
)

# Role-specific passive & combat constants
WARRIOR_TURN_ATK_GAIN: int = 1
WARRIOR_HEAVY_BONUS: dict[str, int] = {
    "Coconut": 2,
    "Durian": 4,
}
TANKER_REGEN_THRESHOLD_HP: int = 60
TANKER_TURN_HEAL: int = 4
TANKER_DAMAGE_MULTIPLIER: float = 0.80

# Trajectory aiming bounds & physics
MIN_ANGLE: int = 15
MAX_ANGLE: int = 75
MIN_POWER: int = 35
MAX_POWER: int = 100
GRAVITY: float = 520.0
MAX_LAUNCH_SPEED: float = 780.0
DIRECT_HIT_RADIUS: float = 38.0
SPLASH_HIT_RADIUS: float = 95.0

# Combat & item constants
MAX_HP: int = 100
EXP_PER_RANK: int = 100
PROMOTE_ATK_BONUS: int = 2
PROMOTE_DEF_BONUS: int = 1
MAX_SHIELDS_PER_TEAM: int = 3

PROFESSION_RANGES: dict[str, dict[str, Tuple[int, int]]] = {
    "Warrior": {"atk": (5, 20), "def": (1, 10)},
    "Tanker": {"atk": (1, 10), "def": (5, 15)},
}

THROWABLE_BASE_DAMAGE: dict[str, int] = {
    "Standard": 0,
    "Trash Can": 20,
    "Coconut": 30,
    "Durian": 40,
}

ATTACK_TYPES: Tuple[str, ...] = ("Standard", "Trash Can", "Coconut", "Durian")
DIFFICULTY_LEVELS: Tuple[str, ...] = ("Easy", "Medium", "Hard")

DIFFICULTY_PROFILES: dict[str, dict[str, object]] = {
    "Easy": {
        "angle_spread": 7.0,
        "power_spread": 9.0,
        "weapon_weights": (45, 25, 20, 10),
        "max_climb_steps": 1,
        "smart_climb_prob": 0.40,
    },
    "Medium": {
        "angle_spread": 2.4,
        "power_spread": 3.0,
        "weapon_weights": (20, 25, 30, 25),
        "max_climb_steps": 1,
        "smart_climb_prob": 0.82,
    },
    "Hard": {
        "angle_spread": 0.6,
        "power_spread": 0.9,
        "weapon_weights": (8, 12, 35, 45),
        "max_climb_steps": 2,
        "smart_climb_prob": 1.00,
    },
}

# Color Palette
COL_BG_DARK = (16, 26, 24)
COL_PANEL_BG = (22, 35, 32)
COL_PANEL_CARD = (30, 47, 43)
COL_PANEL_BORDER = (64, 98, 86)
COL_SIDEBAR_BG = (18, 28, 27)
COL_GOLD = (250, 204, 21)
COL_AMBER = (245, 158, 11)
COL_EMERALD = (34, 197, 94)
COL_CYAN_SHIELD = (56, 226, 255)
COL_WARRIOR_RED = (230, 57, 70)
COL_TANKER_BLUE = (59, 130, 246)
COL_TEXT_LIGHT = (241, 245, 249)
COL_TEXT_MUTED = (148, 163, 184)
COL_DISABLED_BG = (42, 52, 50)
COL_DISABLED_TEXT = (100, 114, 110)

# The battle log is written to the repository root (one level above canopy/).
_REPO_ROOT: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_LOG_FILENAME: str = os.path.join(_REPO_ROOT, "battle_event_log.txt")
