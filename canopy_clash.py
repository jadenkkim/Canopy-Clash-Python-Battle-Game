#!/usr/bin/env python3
"""
Canopy Clash: Tree-Climbing Monkey Battle
=========================================
CS5001 Turn-Based Battle Game Project

A standalone 2D turn-based tactical artillery & RPG battle game built with
Python and Pygame. Combines CS5001 turn-based RPG mechanics (Warrior/Tanker
professions, ATK/DEF stat formulas, EXP & multi-rank promotion, battle logging,
and 1v1 / 3v3 team elimination) with vertical tree-climbing elevation bonuses,
parabolic trajectory aiming (angle & power), throwable items, procedural retro
audio, and single-round Canopy Shields.
"""

from __future__ import annotations

import datetime
import io
import math
import os
import random
import struct
import sys
import wave
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Tuple

import pygame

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

# Hold-to-adjust for the angle keys (Q/E)
AIM_HOLD_DELAY: float = 0.30     # seconds held before auto-repeat starts
AIM_HOLD_INTERVAL: float = 0.05  # seconds between repeated steps while held

# Wind (re-rolled at the start of every round)
# Directions are where the wind blows TOWARD. Unit vectors use screen-x for East
# (+1 = toward the AI side) and "up" for North. Only the East/West component
# pushes on projectiles, since every throw travels horizontally across the arena.
WIND_MAX_STRENGTH: int = 10
WIND_ACCEL_PER_LEVEL: float = 18.0  # horizontal px/s^2 per strength level
_DIAG: float = math.sqrt(0.5)
WIND_DIRECTIONS: dict[str, Tuple[float, float]] = {
    "N": (0.0, 1.0),
    "NE": (_DIAG, _DIAG),
    "E": (1.0, 0.0),
    "SE": (_DIAG, -_DIAG),
    "S": (0.0, -1.0),
    "SW": (-_DIAG, -_DIAG),
    "W": (-1.0, 0.0),
    "NW": (-_DIAG, _DIAG),
}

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
        "wind_compensation": 0.0,
    },
    "Medium": {
        "angle_spread": 2.4,
        "power_spread": 3.0,
        "weapon_weights": (20, 25, 30, 25),
        "max_climb_steps": 1,
        "smart_climb_prob": 0.82,
        "wind_compensation": 0.6,
    },
    "Hard": {
        "angle_spread": 0.6,
        "power_spread": 0.9,
        "weapon_weights": (8, 12, 35, 45),
        "max_climb_steps": 2,
        "smart_climb_prob": 1.00,
        "wind_compensation": 1.0,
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

DEFAULT_LOG_FILENAME: str = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "battle_event_log.txt"
)


# ---------------------------------------------------------------------------
# Wind
# ---------------------------------------------------------------------------
@dataclass
class Wind:
    """
    Round wind: a compass direction (where it blows TOWARD) and a 0-10 strength.

    `horizontal_accel` is the signed screen-x acceleration (px/s^2) applied to every
    projectile in flight: positive pushes toward the AI side (East = tailwind for the
    player), negative pushes back toward the player side (West = headwind for the player).
    """

    direction: str = "E"
    strength: int = 0

    @property
    def is_calm(self) -> bool:
        return self.strength <= 0

    @property
    def vector(self) -> Tuple[float, float]:
        """Unit (east, north) vector of the wind direction."""
        return WIND_DIRECTIONS.get(self.direction, (0.0, 0.0))

    @property
    def horizontal_accel(self) -> float:
        if self.is_calm:
            return 0.0
        return self.vector[0] * self.strength * WIND_ACCEL_PER_LEVEL

    def tailwind_for(self, direction_x: int) -> float:
        """Acceleration along a throw's travel direction (+ helps, - hinders)."""
        return self.horizontal_accel * float(direction_x)

    def describe(self) -> str:
        if self.is_calm:
            return "Calm (no wind)"
        effect = self.tailwind_for(1)
        if effect > 0.01:
            note = "tailwind for your throws"
        elif effect < -0.01:
            note = "headwind for your throws"
        else:
            note = "crosswind, no push on throws"
        return f"{self.direction} {self.strength} ({note})"


def roll_random_wind(rng: Optional[random.Random] = None) -> Wind:
    """Pick a random compass direction (8 points) and strength 0..WIND_MAX_STRENGTH."""
    r = rng if rng is not None else random
    return Wind(
        direction=r.choice(list(WIND_DIRECTIONS.keys())),
        strength=r.randint(0, WIND_MAX_STRENGTH),
    )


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


def solve_ballistic_aim(
    start_x: float,
    start_y: float,
    target_x: float,
    target_y: float,
    preferred_angle: Optional[float] = None,
    tailwind_accel: float = 0.0,
) -> Tuple[int, int]:
    """
    Compute (angle_deg, power_pct) within allowed bounds to arc a projectile
    from (start_x, start_y) onto (target_x, target_y).

    `tailwind_accel` is the wind's horizontal acceleration along the throw's travel
    direction (px/s^2; positive = tailwind, negative = headwind). With constant
    horizontal wind `a` and gravity `g`, hitting (dx, dy) at angle θ requires flight time
        t^2 = 2 (dx·sinθ + dy·cosθ) / (g·cosθ + a·sinθ)
    and launch speed v = (½·g·t^2 − dy) / (sinθ·t). With a = 0 this reduces to the
    classic no-wind solution.
    """
    dx = abs(target_x - start_x)
    dy = target_y - start_y  # positive when target is lower on screen

    best_pair: Tuple[int, int] = (45, 68)
    best_err: float = float("inf")

    candidate_angles = (
        [int(round(preferred_angle))]
        if preferred_angle is not None
        else list(range(38, 68, 2)) + list(range(25, 75, 3))
    )

    for ang in candidate_angles:
        ang_clamped = max(MIN_ANGLE, min(MAX_ANGLE, ang))
        rad = math.radians(ang_clamped)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        denom = 2.0 * cos_a * cos_a * (dy + dx * math.tan(rad))
        if denom <= 10.0:
            continue
        accel_term = GRAVITY * cos_a + tailwind_accel * sin_a
        if accel_term <= 1.0:
            continue
        t_sq = 2.0 * (dx * sin_a + dy * cos_a) / accel_term
        if t_sq <= 1e-6:
            continue
        t_flight = math.sqrt(t_sq)
        speed = (0.5 * GRAVITY * t_sq - dy) / (sin_a * t_flight)
        if speed <= 0.0:
            continue
        power_raw = (speed / MAX_LAUNCH_SPEED) * 100.0
        if MIN_POWER <= power_raw <= MAX_POWER:
            return ang_clamped, int(round(power_raw))
        clamped_p = max(MIN_POWER, min(MAX_POWER, int(round(power_raw))))
        err = abs(power_raw - clamped_p)
        if err < best_err:
            best_err = err
            best_pair = (ang_clamped, clamped_p)

    # Fallback sweep across all angles if preferred_angle was out of power range
    if preferred_angle is not None:
        return solve_ballistic_aim(
            start_x, start_y, target_x, target_y, None, tailwind_accel
        )

    return best_pair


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
    tailwind_accel: float = 0.0,
) -> Tuple[str, float, float]:
    """
    Select throwable weapon and compute difficulty-scaled `(weapon, angle_deg, power_pct)`.
    Hard aims tightly with heavy throwables; Medium is balanced; Easy has wide variance.
    The AI reads the wind by difficulty: Hard compensates fully, Medium partially,
    and Easy ignores it entirely.
    """
    if difficulty not in DIFFICULTY_PROFILES:
        difficulty = "Medium"
    r = rng if rng is not None else random
    profile = DIFFICULTY_PROFILES[difficulty]

    weights = list(profile["weapon_weights"])  # type: ignore[arg-type]
    weapon = r.choices(population=list(ATTACK_TYPES), weights=weights, k=1)[0]

    wind_read = float(profile.get("wind_compensation", 0.0))  # type: ignore[arg-type]
    exact_angle, exact_power = solve_ballistic_aim(
        start_x,
        start_y,
        target_x,
        target_y,
        tailwind_accel=tailwind_accel * wind_read,
    )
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


# ---------------------------------------------------------------------------
# Core OOP Domain Classes
# ---------------------------------------------------------------------------
class EventLogger:
    """
    Writes timestamped [YYYY-MM-DD HH:MM:SS] battle events simultaneously to
    an in-memory list (rendered on the scrollable sidebar) and a local plain-text
    file (`battle_event_log.txt`).
    """

    def __init__(self, filepath: str = DEFAULT_LOG_FILENAME, reset_file: bool = False) -> None:
        self.filepath: str = filepath
        self.entries: List[Tuple[str, str]] = []  # (formatted_line, category)
        self.scroll_offset: int = 0
        if reset_file:
            try:
                with open(self.filepath, "w", encoding="utf-8") as fh:
                    fh.write("")
            except OSError:
                pass

    def log(self, message: str, category: str = "info") -> str:
        """Format message with timestamp, store for UI sidebar, and append to disk."""
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        formatted = f"[{timestamp}] {message}"
        self.entries.append((formatted, category))
        # Auto-pin to newest message when scrolled to bottom
        self.scroll_offset = 0
        try:
            parent = os.path.dirname(os.path.abspath(self.filepath))
            if parent:
                os.makedirs(parent, exist_ok=True)
            with open(self.filepath, "a", encoding="utf-8") as fh:
                fh.write(formatted + "\n")
        except OSError:
            pass
        return formatted

    def clear_sidebar(self) -> None:
        """Clear on-screen entries when starting a new match while keeping disk log."""
        self.entries.clear()
        self.scroll_offset = 0


class SoundManager:
    """
    Generates procedural retro sound effects in memory using `wave`, `struct`,
    and `math` so zero external `.wav` assets are required.
    """

    SOUND_NAMES: Tuple[str, ...] = (
        "throw",
        "hit",
        "shield",
        "climb",
        "promote",
        "win",
        "lose",
    )

    def __init__(self, muted: bool = False) -> None:
        self.muted: bool = muted
        self.available: bool = False
        self.wav_bytes: dict[str, bytes] = {}
        self.sounds: dict[str, pygame.mixer.Sound] = {}
        self._build_all_waveforms()
        self._init_mixer_sounds()

    def _synthesize_wav(
        self, duration: float, sample_fn: Callable[[float, float], float], sample_rate: int = 22050
    ) -> bytes:
        """Synthesize 16-bit mono PCM WAV bytes in memory."""
        n_samples = max(1, int(duration * sample_rate))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            frames = bytearray()
            for i in range(n_samples):
                t = i / sample_rate
                progress = i / n_samples
                val = max(-1.0, min(1.0, sample_fn(t, progress)))
                frames.extend(struct.pack("<h", int(val * 26000)))
            wav_file.writeframes(bytes(frames))
        return buf.getvalue()

    def _build_all_waveforms(self) -> None:
        """Generate all required procedural retro sound buffers."""
        # 1. Throw: rising breezy whoosh-chirp
        self.wav_bytes["throw"] = self._synthesize_wav(
            0.15,
            lambda t, p: (1.0 - p)
            * 0.55
            * math.sin(2.0 * math.pi * (240.0 + 360.0 * p) * t),
        )
        # 2. Hit: punchy low impact + deterministic crunch harmonics
        self.wav_bytes["hit"] = self._synthesize_wav(
            0.17,
            lambda t, p: (1.0 - p) ** 1.4
            * 0.75
            * (
                0.65 * math.sin(2.0 * math.pi * (185.0 - 120.0 * p) * t)
                + 0.35 * math.sin(2.0 * math.pi * 613.0 * t * (1.0 + 0.4 * math.sin(97.0 * t)))
            ),
        )
        # 3. Shield: crystalline cyan harmonic shimmer
        self.wav_bytes["shield"] = self._synthesize_wav(
            0.25,
            lambda t, p: math.sin(math.pi * p)
            * 0.55
            * (
                0.5 * math.sin(2.0 * math.pi * (520.0 + 260.0 * p) * t)
                + 0.5 * math.sin(2.0 * math.pi * (780.0 + 390.0 * p) * t)
            ),
        )
        # 4. Climb: quick wooden bark tap
        self.wav_bytes["climb"] = self._synthesize_wav(
            0.08,
            lambda t, p: (1.0 - p)
            * 0.45
            * math.sin(2.0 * math.pi * (310.0 if p < 0.5 else 430.0) * t),
        )
        # 5. Promote: ascending 4-note retro fanfare (C5-E5-G5-C6)
        notes_promote = (523.25, 659.25, 783.99, 1046.50)
        self.wav_bytes["promote"] = self._synthesize_wav(
            0.36,
            lambda t, p: 0.55
            * (1.0 - 0.3 * p)
            * math.sin(
                2.0 * math.pi * notes_promote[min(3, int(p * 4))] * t
            ),
        )
        # 6. Win: upbeat 5-note victory melody
        notes_win = (523.25, 659.25, 783.99, 987.77, 1046.50)
        self.wav_bytes["win"] = self._synthesize_wav(
            0.55,
            lambda t, p: 0.60
            * (1.0 - 0.25 * p)
            * math.sin(2.0 * math.pi * notes_win[min(4, int(p * 5))] * t),
        )
        # 7. Lose: descending 4-note defeat cadence
        notes_lose = (392.00, 369.99, 349.23, 293.66)
        self.wav_bytes["lose"] = self._synthesize_wav(
            0.55,
            lambda t, p: 0.55
            * (1.0 - 0.35 * p)
            * math.sin(2.0 * math.pi * notes_lose[min(3, int(p * 4))] * t),
        )

    def _init_mixer_sounds(self) -> None:
        """Load synthesized WAV bytes into pygame.mixer if audio hardware exists."""
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            for name, raw in self.wav_bytes.items():
                self.sounds[name] = pygame.mixer.Sound(file=io.BytesIO(raw))
            self.available = True
        except pygame.error:
            self.available = False

    def toggle_mute(self) -> bool:
        """Flip mute state and return the new muted boolean."""
        self.muted = not self.muted
        return self.muted

    def play(self, name: str) -> None:
        """Play a named procedural sound effect unless muted or unavailable."""
        if self.muted or not self.available:
            return
        snd = self.sounds.get(name)
        if snd is not None:
            try:
                snd.play()
            except pygame.error:
                pass


class MonkeyUnit:
    """
    Combatant unit representing a tree-climbing monkey warrior or tanker.
    """

    def __init__(
        self,
        name: str,
        profession: str = "Warrior",
        is_player: bool = True,
        tree_x: float = 200.0,
        tree_y: float = 315.0,
        atk: Optional[int] = None,
        defense: Optional[int] = None,
    ) -> None:
        if profession not in PROFESSION_RANGES:
            raise ValueError(f"Invalid profession '{profession}'. Expected Warrior or Tanker.")

        rolled_atk, rolled_def = roll_profession_stats(profession)
        self.name: str = name.strip() or ("Kong" if is_player else generate_ai_name())
        self.profession: str = profession
        self.is_player: bool = is_player
        self.max_hp: int = MAX_HP
        self.hp: int = MAX_HP
        self.atk: int = rolled_atk if atk is None else int(atk)
        self.defense: int = rolled_def if defense is None else int(defense)
        self.exp: int = 0
        self.rank: int = 1
        self.tree_x: float = float(tree_x)
        self.tree_y: float = max(TREE_MIN_Y, min(TREE_MAX_Y, float(tree_y)))
        self.shield_active: bool = False
        self.hit_flash_timer: float = 0.0

    @property
    def is_alive(self) -> bool:
        """Return True while unit has strictly positive HP."""
        return self.hp > 0

    def height_bonus(self) -> int:
        """
        Calculate elevation damage bonus (0 to +3) based on vertical trunk height.
        Higher canopy position (smaller `tree_y`) grants up to +3 bonus damage.
        """
        span = max(1.0, TREE_MAX_Y - TREE_MIN_Y)
        normalized = (TREE_MAX_Y - self.tree_y) / span
        normalized = max(0.0, min(1.0, normalized))
        return int(round(MAX_HEIGHT_BONUS * normalized))

    def climb(self, direction: int) -> bool:
        """
        Climb along the tree trunk (`direction < 0` = Up, `direction > 0` = Down).
        Returns True if the monkey's elevation changed.
        """
        if direction == 0 or not self.is_alive:
            return False
        step = -CLIMB_STEP if direction < 0 else CLIMB_STEP
        new_y = max(TREE_MIN_Y, min(TREE_MAX_Y, self.tree_y + step))
        if abs(new_y - self.tree_y) < 1e-4:
            return False
        self.tree_y = new_y
        return True

    def role_turn_start_effect(self, logger: Optional[EventLogger] = None) -> int:
        """
        Execute profession-specific start-of-turn passive effect:
        - Warrior: Gains +1 ATK per turn.
        - Tanker: Recovers +4 HP when current HP < 60.
        Returns the positive stat/HP delta applied (0 if none).
        """
        if not self.is_alive:
            return 0

        if self.profession == "Warrior":
            self.atk += WARRIOR_TURN_ATK_GAIN
            if logger is not None:
                logger.log(
                    f"{self.name} [Warrior Fury] gained +{WARRIOR_TURN_ATK_GAIN} ATK "
                    f"at turn start (ATK: {self.atk}).",
                    category="info",
                )
            return WARRIOR_TURN_ATK_GAIN

        if self.profession == "Tanker" and self.hp < TANKER_REGEN_THRESHOLD_HP:
            healed = min(self.max_hp, self.hp + TANKER_TURN_HEAL) - self.hp
            if healed > 0:
                self.hp += healed
                if logger is not None:
                    logger.log(
                        f"{self.name} [Tanker Regen] recovered +{healed} HP "
                        f"at turn start (HP: {self.hp}/{self.max_hp}).",
                        category="info",
                    )
                return healed

        return 0

    def role_attack_bonus(self, attack_type: str) -> int:
        """
        Compute profession-specific offensive bonus damage:
        - Warrior: Extra damage on heavy throws (Coconut +2, Durian +4) and
          high-altitude shots (+1 at height_bonus 2, +2 at height_bonus 3).
        - Tanker: 0 offensive bonus.
        """
        if self.profession != "Warrior":
            return 0
        heavy = WARRIOR_HEAVY_BONUS.get(attack_type, 0)
        high_altitude = max(0, self.height_bonus() - 1)
        return heavy + high_altitude

    def role_incoming_damage_modifier(self, raw_damage: int) -> int:
        """
        Compute profession-specific incoming hit damage after mitigation:
        - Tanker: Reduces incoming hit damage by 20% (minimum 1 when damage > 0).
        - Warrior: Takes 100% of clamped damage.
        """
        clamped = max(0, int(raw_damage))
        if clamped <= 0:
            return 0
        if self.profession == "Tanker":
            return max(1, int(round(clamped * TANKER_DAMAGE_MULTIPLIER)))
        return clamped

    def take_damage(self, raw_damage: int) -> int:
        """
        Apply incoming damage to the monkey alongside Canopy Shield and role armor rules.

        - Clamps negative raw_damage to 0.
        - If `shield_active` is True, absorbs the hit completely (0 damage taken)
          and consumes `shield_active`.
        - Otherwise applies `role_incoming_damage_modifier` (Tanker -20% reduction, min 1).
        - Returns actual HP damage dealt.
        """
        clamped = max(0, int(raw_damage))
        if self.shield_active:
            self.shield_active = False
            return 0

        actual = self.role_incoming_damage_modifier(clamped)
        self.hp = max(0, self.hp - actual)
        if actual > 0:
            self.hit_flash_timer = 0.38
        return actual

    def gain_exp(
        self,
        amount: int,
        logger: Optional[EventLogger] = None,
        sound: Optional[SoundManager] = None,
    ) -> int:
        """
        Grant EXP and process multi-level promotions using a `while exp >= 100:` loop.
        Each promotion subtracts 100 EXP, increments rank, and boosts ATK +2, DEF +1.
        Returns the number of ranks gained.
        """
        gained = max(0, int(amount))
        if gained <= 0:
            return 0

        self.exp += gained
        promotions = 0
        while self.exp >= EXP_PER_RANK:
            self.exp -= EXP_PER_RANK
            self.rank += 1
            self.atk += PROMOTE_ATK_BONUS
            self.defense += PROMOTE_DEF_BONUS
            promotions += 1
            if logger is not None:
                logger.log(
                    f"PROMOTION! {self.name} ({self.profession}) advanced to Rank {self.rank}! "
                    f"(ATK {self.atk}, DEF {self.defense})",
                    category="promote",
                )
        if promotions > 0 and sound is not None:
            sound.play("promote")
        return promotions


class Team:
    """
    Manages a squad of `MonkeyUnit` combatants and shared Canopy Shield charges.
    """

    def __init__(
        self,
        name: str,
        units: Optional[List[MonkeyUnit]] = None,
        is_player: bool = True,
        shields_remaining: int = MAX_SHIELDS_PER_TEAM,
    ) -> None:
        self.name: str = name
        self.is_player: bool = is_player
        self.units: List[MonkeyUnit] = list(units) if units is not None else []
        self.shields_remaining: int = shields_remaining

    def living_units(self) -> List[MonkeyUnit]:
        """Return all currently living units (`HP > 0`)."""
        return [u for u in self.units if u.is_alive]

    def has_living_units(self) -> bool:
        """Return True if at least one unit in the team is still alive."""
        return any(u.is_alive for u in self.units)

    def activate_shield(
        self,
        unit: MonkeyUnit,
        logger: Optional[EventLogger] = None,
        sound: Optional[SoundManager] = None,
    ) -> bool:
        """
        Activate a 1-round Canopy Shield on `unit` if team shields remain (> 0).
        """
        if (
            self.shields_remaining <= 0
            or unit not in self.units
            or not unit.is_alive
            or unit.shield_active
        ):
            return False

        self.shields_remaining -= 1
        unit.shield_active = True
        if sound is not None:
            sound.play("shield")
        if logger is not None:
            logger.log(
                f"{self.name}: {unit.name} activated Canopy Shield! "
                f"({self.shields_remaining}/{MAX_SHIELDS_PER_TEAM} team shields left)",
                category="shield",
            )
        return True

    def expire_shields(self, logger: Optional[EventLogger] = None) -> None:
        """Expire any unconsumed 1-round Canopy Shields at the start of this team's next turn."""
        for unit in self.units:
            if unit.shield_active:
                unit.shield_active = False
                if logger is not None:
                    logger.log(
                        f"{unit.name}'s 1-round Canopy Shield faded.",
                        category="info",
                    )

    def remove_defeated(self, logger: Optional[EventLogger] = None) -> List[MonkeyUnit]:
        """
        Remove and return all units with `HP <= 0` from `self.units`, logging eliminations.
        """
        defeated = [u for u in self.units if u.hp <= 0]
        if defeated:
            self.units = [u for u in self.units if u.hp > 0]
            for fallen in defeated:
                if logger is not None:
                    logger.log(
                        f"DEFEATED! {fallen.name} ({fallen.profession}) fell from the canopy "
                        f"and was eliminated!",
                        category="defeat",
                    )
        return defeated


class Projectile:
    """
    Simulates 2D parabolic projectile physics (`x`, `y`, `vx`, `vy`, gravity,
    spin angle, motion trail) for Standard, Trash Can, Coconut, and Durian throws.
    """

    def __init__(
        self,
        x: float,
        y: float,
        angle_deg: float,
        power_pct: float,
        direction_x: int,
        item_type: str,
        attacker: MonkeyUnit,
        intended_target: MonkeyUnit,
        gravity: float = GRAVITY,
        wind_accel: float = 0.0,
    ) -> None:
        self.x: float = float(x)
        self.y: float = float(y)
        speed = (max(MIN_POWER, min(MAX_POWER, power_pct)) / 100.0) * MAX_LAUNCH_SPEED
        rad = math.radians(max(MIN_ANGLE, min(MAX_ANGLE, angle_deg)))
        self.vx: float = float(direction_x) * speed * math.cos(rad)
        self.vy: float = -speed * math.sin(rad)
        self.gravity: float = gravity
        # Signed screen-x wind acceleration (+ pushes right/East, - pushes left/West)
        self.wind_accel: float = float(wind_accel)
        self.spin_angle: float = 0.0
        self.spin_speed: float = float(direction_x) * (
            460.0 if item_type == "Durian" else 340.0
        )
        self.item_type: str = item_type
        self.attacker: MonkeyUnit = attacker
        self.intended_target: MonkeyUnit = intended_target
        self.trail: List[Tuple[float, float]] = [(self.x, self.y)]
        self.active: bool = True
        self.direct_hit_unit: Optional[MonkeyUnit] = None
        self.min_distances: dict[int, Tuple[MonkeyUnit, float]] = {}
        self._trail_accum: float = 0.0

    def update(self, dt: float, enemy_units: List[MonkeyUnit]) -> None:
        """Advance projectile kinematics using sub-steps for accurate hit detection."""
        if not self.active:
            return

        substeps = 4
        sub_dt = dt / substeps
        for _ in range(substeps):
            self.x += self.vx * sub_dt
            self.y += self.vy * sub_dt
            self.vy += self.gravity * sub_dt
            self.vx += self.wind_accel * sub_dt
            self.spin_angle = (self.spin_angle + self.spin_speed * sub_dt) % 360.0

            self._trail_accum += sub_dt
            if self._trail_accum >= 0.018:
                self._trail_accum = 0.0
                self.trail.append((self.x, self.y))
                if len(self.trail) > 28:
                    self.trail.pop(0)

            for unit in enemy_units:
                if not unit.is_alive:
                    continue
                dist = math.hypot(self.x - unit.tree_x, self.y - unit.tree_y)
                uid = id(unit)
                if uid not in self.min_distances or dist < self.min_distances[uid][1]:
                    self.min_distances[uid] = (unit, dist)
                if dist <= DIRECT_HIT_RADIUS:
                    self.direct_hit_unit = unit
                    self.active = False
                    return

            if self.y >= GROUND_Y or self.x < -20 or self.x > ARENA_WIDTH + 20:
                self.active = False
                return

    @staticmethod
    def sample_preview_points(
        start_x: float,
        start_y: float,
        angle_deg: float,
        power_pct: float,
        direction_x: int,
        num_dots: int = 24,
        step_dt: float = 0.065,
        wind_accel: float = 0.0,
    ) -> List[Tuple[float, float]]:
        """
        Generate `(x, y)` coordinates for the live golden dotted parabolic aim preview.

        The on-screen preview deliberately passes no wind, so the player has to judge
        the wind themselves; `wind_accel` exists for internal hit checks.
        """
        speed = (max(MIN_POWER, min(MAX_POWER, power_pct)) / 100.0) * MAX_LAUNCH_SPEED
        rad = math.radians(max(MIN_ANGLE, min(MAX_ANGLE, angle_deg)))
        vx = float(direction_x) * speed * math.cos(rad)
        vy = -speed * math.sin(rad)

        points: List[Tuple[float, float]] = []
        px, py = start_x, start_y
        for i in range(1, num_dots + 1):
            t = i * step_dt
            x = px + vx * t + 0.5 * wind_accel * t * t
            y = py + vy * t + 0.5 * GRAVITY * t * t
            if x < 12 or x > ARENA_WIDTH - 12 or y > GROUND_Y:
                break
            points.append((x, y))
        return points

    def draw(self, surface: pygame.Surface) -> None:
        """Render motion trail and spinning illustrated projectile."""
        # Draw fading motion trail
        total = max(1, len(self.trail))
        for idx, (tx, ty) in enumerate(self.trail):
            alpha = int(175 * ((idx + 1) / total))
            radius = max(2, int(6 * ((idx + 1) / total)))
            trail_surf = pygame.Surface((radius * 2 + 2, radius * 2 + 2), pygame.SRCALPHA)
            trail_col = (
                (190, 235, 110, alpha)
                if self.item_type == "Durian"
                else (255, 220, 120, alpha)
            )
            pygame.draw.circle(trail_surf, trail_col, (radius + 1, radius + 1), radius)
            surface.blit(trail_surf, (int(tx) - radius - 1, int(ty) - radius - 1))

        cx, cy = int(self.x), int(self.y)
        rad = math.radians(self.spin_angle)

        if self.item_type == "Standard":
            # Spinning jungle stone / acorn
            pygame.draw.circle(surface, (120, 92, 62), (cx, cy), 9)
            pygame.draw.circle(surface, (186, 148, 98), (cx - 2, cy - 2), 5)
            pygame.draw.circle(surface, (52, 38, 24), (cx, cy), 9, 2)

        elif self.item_type == "Trash Can":
            # Rotating metallic trash can
            can_surf = pygame.Surface((36, 36), pygame.SRCALPHA)
            pygame.draw.rect(can_surf, (156, 163, 175), (9, 8, 18, 22), border_radius=3)
            pygame.draw.rect(can_surf, (209, 213, 219), (7, 5, 22, 5), border_radius=2)
            pygame.draw.rect(can_surf, (75, 85, 99), (9, 8, 18, 22), 2, border_radius=3)
            for rx in (13, 18, 23):
                pygame.draw.line(can_surf, (107, 114, 128), (rx, 11), (rx, 27), 2)
            rotated = pygame.transform.rotate(can_surf, -self.spin_angle)
            surface.blit(
                rotated,
                (cx - rotated.get_width() // 2, cy - rotated.get_height() // 2),
            )

        elif self.item_type == "Coconut":
            # Tropical coconut with rotating fibrous spots
            pygame.draw.circle(surface, (101, 62, 33), (cx, cy), 13)
            pygame.draw.circle(surface, (138, 88, 48), (cx - 3, cy - 3), 9)
            pygame.draw.circle(surface, (58, 34, 18), (cx, cy), 13, 2)
            for offset in (0.0, 0.9, 1.8):
                ex = cx + int(5.5 * math.cos(rad + offset))
                ey = cy + int(5.5 * math.sin(rad + offset))
                pygame.draw.circle(surface, (46, 26, 14), (ex, ey), 2)

        elif self.item_type == "Durian":
            # Spiky golden-olive Durian with 12 spinning spikes
            num_spikes = 12
            outer_r = 19.0
            inner_r = 12.0
            pts: List[Tuple[float, float]] = []
            for i in range(num_spikes * 2):
                a = rad + (i * math.pi / num_spikes)
                r = outer_r if i % 2 == 0 else inner_r
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
            pygame.draw.polygon(surface, (154, 178, 46), pts)
            pygame.draw.polygon(surface, (82, 98, 20), pts, 2)
            pygame.draw.circle(surface, (212, 224, 92), (cx, cy), 8)


@dataclass
class FloatingText:
    """Animated combat popup (`-HP`, `+EXP`, `SHIELD BLOCKED!`, `PROMOTION!`)."""

    text: str
    x: float
    y: float
    color: Tuple[int, int, int]
    lifetime: float = 1.35
    elapsed: float = 0.0
    vy: float = -42.0

    @property
    def is_alive(self) -> bool:
        return self.elapsed < self.lifetime

    def update(self, dt: float) -> None:
        self.elapsed += dt
        self.y += self.vy * dt
        self.vy *= 0.985

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        if not self.is_alive:
            return
        alpha = max(0, min(255, int(255 * (1.0 - (self.elapsed / self.lifetime) ** 1.6))))
        txt_surf = font.render(self.text, True, self.color)
        shadow_surf = font.render(self.text, True, (10, 14, 12))
        txt_surf.set_alpha(alpha)
        shadow_surf.set_alpha(alpha)
        draw_x = int(self.x - txt_surf.get_width() // 2)
        draw_y = int(self.y - txt_surf.get_height() // 2)
        surface.blit(shadow_surf, (draw_x + 2, draw_y + 2))
        surface.blit(txt_surf, (draw_x, draw_y))


# ---------------------------------------------------------------------------
# Lightweight UI Button Helper
# ---------------------------------------------------------------------------
@dataclass
class UIButton:
    """Clickable rectangular button with hover, active, and disabled states."""

    rect: pygame.Rect
    label: str
    sublabel: str = ""
    bg_color: Tuple[int, int, int] = (40, 68, 58)
    hover_color: Tuple[int, int, int] = (54, 92, 78)
    border_color: Tuple[int, int, int] = (92, 148, 126)
    text_color: Tuple[int, int, int] = COL_TEXT_LIGHT
    enabled: bool = True
    selected: bool = False

    def contains(self, pos: Tuple[int, int]) -> bool:
        return self.enabled and self.rect.collidepoint(pos)

    def draw(
        self,
        surface: pygame.Surface,
        font_main: pygame.font.Font,
        font_sub: Optional[pygame.font.Font],
        mouse_pos: Tuple[int, int],
    ) -> None:
        if not self.enabled:
            bg = COL_DISABLED_BG
            border = (62, 74, 72)
            fg = COL_DISABLED_TEXT
        else:
            hovered = self.rect.collidepoint(mouse_pos)
            bg = self.hover_color if hovered else self.bg_color
            border = COL_GOLD if self.selected else (COL_TEXT_LIGHT if hovered else self.border_color)
            fg = self.text_color

        pygame.draw.rect(surface, bg, self.rect, border_radius=7)
        pygame.draw.rect(surface, border, self.rect, 2 if self.selected else 1, border_radius=7)

        main_surf = font_main.render(self.label, True, fg)
        if self.sublabel and font_sub is not None:
            sub_fg = COL_DISABLED_TEXT if not self.enabled else COL_TEXT_MUTED
            sub_surf = font_sub.render(self.sublabel, True, sub_fg)
            total_h = main_surf.get_height() + sub_surf.get_height() + 2
            top_y = self.rect.centery - total_h // 2
            surface.blit(main_surf, (self.rect.centerx - main_surf.get_width() // 2, top_y))
            surface.blit(
                sub_surf,
                (
                    self.rect.centerx - sub_surf.get_width() // 2,
                    top_y + main_surf.get_height() + 2,
                ),
            )
        else:
            surface.blit(
                main_surf,
                (
                    self.rect.centerx - main_surf.get_width() // 2,
                    self.rect.centery - main_surf.get_height() // 2,
                ),
            )


# ---------------------------------------------------------------------------
# Main Game Controller State Machine
# ---------------------------------------------------------------------------
@dataclass
class SetupSlot:
    """Editable player unit slot on the Setup screen."""

    name: str
    profession: str = "Warrior"


class CanopyClashGame:
    """
    Main Pygame state machine controller managing `SETUP`, `PLAYER_TURN`,
    `PROJECTILE`, `AI_THINK`, and `GAME_OVER`.
    """

    VALID_STATES: Tuple[str, ...] = (
        "SETUP",
        "PLAYER_TURN",
        "PROJECTILE",
        "AI_THINK",
        "GAME_OVER",
    )

    def __init__(self, headless: bool = False, log_path: str = DEFAULT_LOG_FILENAME) -> None:
        pygame.init()
        pygame.font.init()

        self.headless: bool = headless
        flags = pygame.HIDDEN if headless else 0
        self.screen: pygame.Surface = pygame.display.set_mode(
            (WINDOW_WIDTH, WINDOW_HEIGHT), flags
        )
        pygame.display.set_caption(
            "Canopy Clash: Tree-Climbing Monkey Battle — CS5001 Project"
        )
        self.clock: pygame.time.Clock = pygame.time.Clock()

        # Fonts
        self.font_title = pygame.font.SysFont("avenirnext,trebuchetms,arial", 32, bold=True)
        self.font_h2 = pygame.font.SysFont("avenirnext,trebuchetms,arial", 21, bold=True)
        self.font_body = pygame.font.SysFont("avenirnext,trebuchetms,arial", 15, bold=True)
        self.font_regular = pygame.font.SysFont("avenirnext,trebuchetms,arial", 14)
        self.font_small = pygame.font.SysFont("avenirnext,trebuchetms,arial", 12, bold=True)
        self.font_tiny = pygame.font.SysFont("menlo,consolas,monospace", 11)
        self.font_popup = pygame.font.SysFont("avenirnext,trebuchetms,arial", 17, bold=True)

        # Subsystems
        self.sound: SoundManager = SoundManager(muted=headless)
        self.logger: EventLogger = EventLogger(filepath=log_path)

        # Game state
        self.state: str = "SETUP"
        self.mode: str = "1v1"  # "1v1" or "3v3"
        self.difficulty: str = "Medium"  # "Easy", "Medium", or "Hard"
        self.setup_slots: List[SetupSlot] = [
            SetupSlot("Kong", "Warrior"),
            SetupSlot("Bananzo", "Tanker"),
            SetupSlot("Mango", "Warrior"),
        ]
        self.active_name_slot: Optional[int] = None
        self.anim_time: float = 0.0

        # Match data
        self.player_team: Team = Team("Player Canopy")
        self.ai_team: Team = Team("AI Syndicate", is_player=False)
        self.player_tree_xs: List[float] = []
        self.ai_tree_xs: List[float] = []
        self.last_rendered_tree_xs: List[int] = []
        self.selected_player_idx: int = 0
        self.selected_target_idx: int = 0
        self.aim_angle: int = 45
        self.aim_power: int = 67
        self.angle_hold_dir: int = 0      # -1 = Q held, +1 = E held, 0 = none
        self.angle_hold_timer: float = 0.0
        self.last_weapon: str = "Coconut"
        self.round_number: int = 1
        self.wind: Wind = Wind()
        self.ai_think_timer: float = 0.0
        self.active_projectile: Optional[Projectile] = None
        self.floating_texts: List[FloatingText] = []
        self.winner_text: str = ""
        self.winner_is_player: bool = True

        # Precomputed decorative canopy stars / sun motes
        rng_bg = random.Random(5001)
        self.canopy_motes: List[Tuple[float, float, float, float]] = [
            (
                rng_bg.uniform(20, ARENA_WIDTH - 20),
                rng_bg.uniform(50, GROUND_Y - 30),
                rng_bg.uniform(1.5, 3.5),
                rng_bg.uniform(0.0, 6.28),
            )
            for _ in range(34)
        ]

        # Build persistent HUD / sidebar buttons
        self._init_ui_buttons()
        self.logger.log("Welcome to Canopy Clash! Configure your squad to begin.", "system")

    def _init_ui_buttons(self) -> None:
        """Create clickable Rects and UIButton controls for HUD, Sidebar, and Setup."""
        # Top-right sidebar buttons
        self.btn_mute = UIButton(
            pygame.Rect(SIDEBAR_X + 188, 12, 82, 32),
            "Audio: ON",
            bg_color=(36, 60, 54),
        )
        self.btn_menu = UIButton(
            pygame.Rect(SIDEBAR_X + 276, 12, 62, 32),
            "Setup",
            bg_color=(52, 58, 72),
        )
        self.btn_log_up = UIButton(
            pygame.Rect(SIDEBAR_X + 14, WINDOW_HEIGHT - 34, 154, 24),
            "^ Older Events",
        )
        self.btn_log_down = UIButton(
            pygame.Rect(SIDEBAR_X + 182, WINDOW_HEIGHT - 34, 154, 24),
            "v Newer Events",
        )

        # Player Turn HUD Buttons (Card 1: Climbing & Squad)
        self.btn_climb_up = UIButton(
            pygame.Rect(24, HUD_Y + 62, 104, 40),
            "Climb Up",
            "W / Up Key",
        )
        self.btn_climb_down = UIButton(
            pygame.Rect(136, HUD_Y + 62, 104, 40),
            "Climb Down",
            "S / Down Key",
        )
        self.btn_next_ally = UIButton(
            pygame.Rect(24, HUD_Y + 152, 104, 34),
            "Next Ally",
            "Tab Key",
        )
        self.btn_next_target = UIButton(
            pygame.Rect(136, HUD_Y + 152, 104, 34),
            "Next Target",
            "Click / T",
        )

        # Card 2: Trajectory Angle & Power
        self.btn_angle_dec = UIButton(pygame.Rect(274, HUD_Y + 72, 44, 32), "- [Q]")
        self.btn_angle_inc = UIButton(pygame.Rect(482, HUD_Y + 72, 44, 32), "+ [E]")
        self.btn_power_dec = UIButton(pygame.Rect(274, HUD_Y + 134, 44, 32), "- [<]")
        self.btn_power_inc = UIButton(pygame.Rect(482, HUD_Y + 134, 44, 32), "+ [>]")

        # Card 3: Attack Throwables & Canopy Shield
        self.attack_buttons: dict[str, UIButton] = {
            "Standard": UIButton(
                pygame.Rect(562, HUD_Y + 42, 168, 46),
                "[1] Standard",
                "ATK vs DEF + Height",
                bg_color=(44, 72, 62),
                hover_color=(60, 98, 84),
            ),
            "Trash Can": UIButton(
                pygame.Rect(738, HUD_Y + 42, 168, 46),
                "[2] Trash Can",
                "Base 20 DMG • Aimed",
                bg_color=(56, 68, 82),
                hover_color=(76, 92, 110),
            ),
            "Coconut": UIButton(
                pygame.Rect(562, HUD_Y + 95, 168, 46),
                "[3] Coconut",
                "Base 30 DMG • Aimed",
                bg_color=(88, 60, 38),
                hover_color=(114, 78, 50),
            ),
            "Durian": UIButton(
                pygame.Rect(738, HUD_Y + 95, 168, 46),
                "[4] Spiky Durian",
                "Base 40 DMG • Aimed",
                bg_color=(84, 96, 32),
                hover_color=(110, 126, 44),
            ),
        }
        self.btn_shield = UIButton(
            pygame.Rect(562, HUD_Y + 148, 344, 42),
            "[5] Activate Canopy Shield (3 Left)",
            "Blocks Next Hit (0 DMG) • Lasts 1 Round",
            bg_color=(24, 78, 96),
            hover_color=(34, 108, 132),
            border_color=COL_CYAN_SHIELD,
        )

        # Setup Screen Buttons (Mode + Difficulty Row)
        self.btn_mode_1v1 = UIButton(
            pygame.Rect(56, 118, 172, 44),
            "1v1 Duel Mode",
            "Default Classic Duel",
        )
        self.btn_mode_3v3 = UIButton(
            pygame.Rect(238, 118, 172, 44),
            "3v3 Squad Mode",
            "Full Canopy Tactical",
        )
        self.difficulty_buttons: dict[str, UIButton] = {
            "Easy": UIButton(
                pygame.Rect(456, 118, 132, 44),
                "Easy",
                "Wide AI Aim",
                bg_color=(30, 74, 52),
                hover_color=(42, 98, 68),
            ),
            "Medium": UIButton(
                pygame.Rect(598, 118, 132, 44),
                "Medium",
                "Balanced AI",
                bg_color=(78, 66, 28),
                hover_color=(104, 88, 38),
            ),
            "Hard": UIButton(
                pygame.Rect(740, 118, 132, 44),
                "Hard",
                "Sniper AI",
                bg_color=(92, 32, 38),
                hover_color=(122, 44, 52),
            ),
        }
        # Top Battle HUD Difficulty Toggle Button
        self.btn_hud_difficulty = UIButton(
            pygame.Rect(690, 10, 148, 38),
            "AI: Medium [D]",
            bg_color=(58, 52, 26),
            hover_color=(82, 72, 36),
        )
        self.btn_start_battle = UIButton(
            pygame.Rect(305, 650, 320, 56),
            "START CANOPY CLASH!",
            "Launch Turn-Based Battle",
            bg_color=(28, 124, 68),
            hover_color=(38, 158, 86),
            border_color=COL_GOLD,
        )

        # Game Over Modal Buttons
        self.btn_play_again = UIButton(
            pygame.Rect(275, 385, 180, 48),
            "Setup Screen",
            "Customize Squad",
            bg_color=(42, 76, 68),
        )
        self.btn_rematch = UIButton(
            pygame.Rect(475, 385, 180, 48),
            "Quick Rematch",
            "Same Squad Config",
            bg_color=(28, 118, 66),
            border_color=COL_GOLD,
        )

    # -----------------------------------------------------------------------
    # Match Initialization & Turn Helpers
    # -----------------------------------------------------------------------
    def set_difficulty(self, level: str) -> None:
        """Set AI difficulty ('Easy', 'Medium', or 'Hard') and log to battle_event_log.txt."""
        if level not in DIFFICULTY_LEVELS:
            raise ValueError(f"Invalid difficulty '{level}'. Expected {DIFFICULTY_LEVELS}.")
        if self.difficulty != level:
            self.difficulty = level
            self.logger.log(f"AI Difficulty changed to {self.difficulty}.", "system")

    def cycle_difficulty(self) -> str:
        """Cycle AI difficulty Easy -> Medium -> Hard -> Easy and log the change."""
        idx = DIFFICULTY_LEVELS.index(self.difficulty)
        next_level = DIFFICULTY_LEVELS[(idx + 1) % len(DIFFICULTY_LEVELS)]
        self.set_difficulty(next_level)
        return self.difficulty

    def start_match(self) -> None:
        """Create Player and AI teams according to current Setup screen selections."""
        count = 1 if self.mode == "1v1" else 3
        if count == 1:
            p_xs = [205.0]
            a_xs = [725.0]
            init_ys = [315.0]
        else:
            p_xs = [115.0, 215.0, 315.0]
            a_xs = [615.0, 715.0, 815.0]
            init_ys = [245.0, 325.0, 405.0]

        self.player_tree_xs = list(p_xs)
        self.ai_tree_xs = list(a_xs)

        player_units: List[MonkeyUnit] = []
        for i in range(count):
            slot = self.setup_slots[i]
            clean_name = slot.name.strip() or f"Monkey{i + 1}"
            unit = MonkeyUnit(
                name=clean_name,
                profession=slot.profession,
                is_player=True,
                tree_x=p_xs[i],
                tree_y=init_ys[i],
            )
            player_units.append(unit)

        ai_units: List[MonkeyUnit] = []
        used_ai_names: set[str] = set()
        for i in range(count):
            ai_name = generate_ai_name(used_ai_names)
            used_ai_names.add(ai_name)
            ai_prof = random.choice(["Warrior", "Tanker"])
            unit = MonkeyUnit(
                name=ai_name,
                profession=ai_prof,
                is_player=False,
                tree_x=a_xs[i],
                tree_y=init_ys[i],
            )
            ai_units.append(unit)

        self.player_team = Team("Player Squad", player_units, is_player=True)
        self.ai_team = Team("AI Squad", ai_units, is_player=False)
        self.selected_player_idx = 0
        self.selected_target_idx = 0
        self.round_number = 1
        self.aim_angle = 45
        self.aim_power = 67
        self.last_weapon = "Coconut"
        self.active_projectile = None
        self.floating_texts.clear()
        self.winner_text = ""

        self.logger.clear_sidebar()
        self.logger.log(
            f"=== NEW {self.mode.upper()} CANOPY CLASH STARTED (Difficulty: {self.difficulty}) ===",
            "system",
        )
        for u in self.player_team.units:
            self.logger.log(
                f"Player Unit: {u.name} [{u.profession}] HP:{u.hp} ATK:{u.atk} DEF:{u.defense}",
                "info",
            )
        for u in self.ai_team.units:
            self.logger.log(
                f"AI Opponent: {u.name} [{u.profession}] HP:{u.hp} ATK:{u.atk} DEF:{u.defense}",
                "info",
            )

        self.roll_round_wind()
        self.apply_team_turn_start_effects(self.player_team)
        self.state = "PLAYER_TURN"
        self._clamp_unit_selections()

    def roll_round_wind(self) -> Wind:
        """Re-roll the wind for the new round (shared by both teams' throws this round)."""
        self.wind = roll_random_wind()
        self.logger.log(
            f"R{self.round_number} Wind: {self.wind.describe()}", "info"
        )
        return self.wind

    def apply_team_turn_start_effects(self, team: Team) -> None:
        """Trigger Warrior (+1 ATK) and Tanker (+4 HP if HP < 60) turn-start passives."""
        for unit in team.living_units():
            delta = unit.role_turn_start_effect(self.logger)
            if delta > 0:
                if unit.profession == "Warrior":
                    self.add_popup(
                        f"+{delta} ATK",
                        unit.tree_x,
                        unit.tree_y - 74,
                        (255, 165, 92),
                    )
                elif unit.profession == "Tanker":
                    self.add_popup(
                        f"+{delta} HP",
                        unit.tree_x,
                        unit.tree_y - 74,
                        COL_EMERALD,
                    )

    def relocate_ai_units(
        self,
        ai_team: Optional[Team] = None,
        rng: Optional[random.Random] = None,
    ) -> List[Tuple[MonkeyUnit, Tuple[float, float], Tuple[float, float]]]:
        """
        Randomly relocate every living AI unit to a new right-side canopy tree (`tree_x`)
        and a new trunk elevation (`tree_y`), syncing `ai_tree_xs` and logging to disk.
        """
        a_team = ai_team if ai_team is not None else self.ai_team
        r = rng if rng is not None else random
        living = a_team.living_units()
        if not living:
            return []

        # Choose distinct right-side canopy slots so every unit moves to a new tree_x
        chosen_xs: List[float] = []
        slots_pool = list(AI_CANOPY_TREE_SLOTS)
        for _ in range(60):
            candidate = r.sample(slots_pool, k=min(len(living), len(slots_pool)))
            if all(abs(nx - u.tree_x) > 1.0 for nx, u in zip(candidate, living)):
                chosen_xs = candidate
                break

        if not chosen_xs:
            used_xs: set[float] = set()
            for u in living:
                valid_xs = [
                    sx
                    for sx in slots_pool
                    if abs(sx - u.tree_x) > 1.0 and sx not in used_xs
                ]
                if not valid_xs:
                    valid_xs = [sx for sx in slots_pool if abs(sx - u.tree_x) > 1.0]
                nx = r.choice(valid_xs) if valid_xs else u.tree_x
                used_xs.add(nx)
                chosen_xs.append(nx)

        moves: List[Tuple[MonkeyUnit, Tuple[float, float], Tuple[float, float]]] = []
        for u, new_x in zip(living, chosen_xs):
            old_x, old_y = u.tree_x, u.tree_y
            valid_ys = [ny for ny in TREE_Y_NOTCHES if abs(ny - old_y) > 1.0]
            new_y = r.choice(valid_ys) if valid_ys else old_y
            u.tree_x = float(new_x)
            u.tree_y = float(new_y)
            moves.append((u, (old_x, old_y), (u.tree_x, u.tree_y)))
            self.logger.log(
                f"{u.name} leaped to canopy tree x={int(u.tree_x)}, y={int(u.tree_y)} "
                f"(from x={int(old_x)}, y={int(old_y)}).",
                "info",
            )
            self.add_popup("TREE LEAP!", u.tree_x, u.tree_y - 74, (190, 242, 100))

        if a_team is self.ai_team:
            self.ai_tree_xs = [u.tree_x for u in living]
        self.sound.play("climb")
        return moves

    def _clamp_unit_selections(self) -> None:
        """Keep active player and target unit indices valid after eliminations."""
        if self.player_team.units:
            self.selected_player_idx %= len(self.player_team.units)
        else:
            self.selected_player_idx = 0

        if self.ai_team.units:
            self.selected_target_idx %= len(self.ai_team.units)
        else:
            self.selected_target_idx = 0

    def active_player_unit(self) -> Optional[MonkeyUnit]:
        if not self.player_team.units:
            return None
        self._clamp_unit_selections()
        return self.player_team.units[self.selected_player_idx]

    def selected_ai_target(self) -> Optional[MonkeyUnit]:
        if not self.ai_team.units:
            return None
        self._clamp_unit_selections()
        return self.ai_team.units[self.selected_target_idx]

    def add_popup(
        self, text: str, x: float, y: float, color: Tuple[int, int, int]
    ) -> None:
        """Spawn a rising floating text indicator, staggering stacked popups vertically."""
        nearby = sum(
            1
            for ft in self.floating_texts
            if abs(ft.x - x) < 55 and abs(ft.y - y) < 28
        )
        self.floating_texts.append(
            FloatingText(text=text, x=x, y=y - nearby * 22.0, color=color)
        )

    # -----------------------------------------------------------------------
    # Combat Action Execution & Resolution
    # -----------------------------------------------------------------------
    def player_fire_attack(self, attack_type: str) -> None:
        """Launch a projectile from the active player monkey during `PLAYER_TURN`."""
        if self.state != "PLAYER_TURN":
            return
        attacker = self.active_player_unit()
        target = self.selected_ai_target()
        if attacker is None or target is None:
            return

        self.last_weapon = attack_type
        launch_x = attacker.tree_x + 22.0
        launch_y = attacker.tree_y - 8.0

        # Standard Attack guarantees reliable CS5001 RPG connection if sliders aren't aimed at target yet
        use_angle = self.aim_angle
        use_power = self.aim_power
        if attack_type == "Standard":
            preview_pts = Projectile.sample_preview_points(
                launch_x,
                launch_y,
                use_angle,
                use_power,
                1,
                num_dots=32,
                step_dt=0.06,
                wind_accel=self.wind.horizontal_accel,
            )
            min_d = min(
                (math.hypot(px - target.tree_x, py - target.tree_y) for px, py in preview_pts),
                default=999.0,
            )
            if min_d > SPLASH_HIT_RADIUS:
                use_angle, use_power = solve_ballistic_aim(
                    launch_x,
                    launch_y,
                    target.tree_x,
                    target.tree_y,
                    tailwind_accel=self.wind.tailwind_for(1),
                )

        self.sound.play("throw")
        self.logger.log(
            f"R{self.round_number}: {attacker.name} throws {attack_type} at {target.name} "
            f"(Angle {use_angle}°, Power {use_power}%, Height +{attacker.height_bonus()})!",
            "attack",
        )
        self.active_projectile = Projectile(
            x=launch_x,
            y=launch_y,
            angle_deg=use_angle,
            power_pct=use_power,
            direction_x=1,
            item_type=attack_type,
            attacker=attacker,
            intended_target=target,
            wind_accel=self.wind.horizontal_accel,
        )
        self.state = "PROJECTILE"

    def player_use_shield(self) -> None:
        """Activate single-round Canopy Shield on the active player unit and end turn."""
        if self.state != "PLAYER_TURN":
            return
        attacker = self.active_player_unit()
        if attacker is None:
            return
        if self.player_team.activate_shield(attacker, self.logger, self.sound):
            self.add_popup(
                "CANOPY SHIELD!",
                attacker.tree_x,
                attacker.tree_y - 74,
                COL_CYAN_SHIELD,
            )
            self._begin_ai_turn()

    def _begin_ai_turn(self) -> None:
        """Transition to AI_THINK and expire any leftover 1-round shields from AI's prior turn."""
        if self._check_victory_condition():
            return
        self.ai_team.expire_shields(self.logger)
        self.state = "AI_THINK"
        self.ai_think_timer = 0.72

    def _begin_player_turn(self) -> None:
        """Advance round counter, expire prior 1-round player shields, and enable player input."""
        if self._check_victory_condition():
            return
        self.round_number += 1
        self.roll_round_wind()
        self.player_team.expire_shields(self.logger)
        self.apply_team_turn_start_effects(self.player_team)
        self._clamp_unit_selections()
        self.state = "PLAYER_TURN"

    def execute_ai_decision(
        self,
        ai_team: Optional[Team] = None,
        player_team: Optional[Team] = None,
    ) -> str:
        """
        Execute AI opponent turn logic:
        1. Trigger AI role turn-start effects and randomly relocate AI units to new canopy
           trees (`tree_x` and `tree_y`) on every single turn against the player.
        2. Prioritize Canopy Shield (up to 3/game) if any AI unit has HP < 50 and has no shield.
        3. Otherwise select strongest AI attacker, apply smart trunk climb refinement,
           target lowest-HP player unit, and fire with difficulty-scaled aiming & item weights.
        Returns `"shield"` or `"attack"`.
        """
        a_team = ai_team if ai_team is not None else self.ai_team
        p_team = player_team if player_team is not None else self.player_team

        living_ai = a_team.living_units()
        living_players = p_team.living_units()
        if not living_ai or not living_players:
            return "none"

        # Apply Warrior/Tanker turn-start effects & relocate every living AI unit to a new tree
        prev_ys = {id(u): u.tree_y for u in living_ai}
        self.apply_team_turn_start_effects(a_team)
        self.relocate_ai_units(a_team)

        # 1. Prioritize Canopy Shield when an AI unit has HP < 50 and shields remain
        vulnerable = [
            u for u in living_ai if u.hp < 50 and not u.shield_active
        ]
        if vulnerable and a_team.shields_remaining > 0:
            shield_unit = min(vulnerable, key=lambda u: u.hp)
            if a_team.activate_shield(shield_unit, self.logger, self.sound):
                self.add_popup(
                    "CANOPY SHIELD!",
                    shield_unit.tree_x,
                    shield_unit.tree_y - 74,
                    COL_CYAN_SHIELD,
                )
                return "shield"

        # 2. Select strongest available AI attacker (highest ATK, tie-break highest HP)
        attacker = max(living_ai, key=lambda u: (u.atk, u.hp))

        # Target player's lowest-HP living unit
        target = min(living_players, key=lambda u: (u.hp, u.defense))

        # 3. Smart AI auto-climb refinement while preserving guaranteed new tree_y != prev_y
        profile = DIFFICULTY_PROFILES.get(self.difficulty, DIFFICULTY_PROFILES["Medium"])
        max_steps = int(profile["max_climb_steps"])  # type: ignore[arg-type]
        climbed_steps = 0
        last_dir = 0
        orig_y = prev_ys.get(id(attacker), -999.0)
        for _ in range(max_steps):
            climb_dir = compute_smart_climb_direction(
                attacker, target, difficulty=self.difficulty
            )
            if climb_dir == 0:
                break
            step_delta = -CLIMB_STEP if climb_dir < 0 else CLIMB_STEP
            cand_y = max(TREE_MIN_Y, min(TREE_MAX_Y, attacker.tree_y + step_delta))
            if abs(cand_y - orig_y) < 1.0:
                break
            if attacker.climb(climb_dir):
                climbed_steps += 1
                last_dir = climb_dir
            else:
                break

        if climbed_steps > 0:
            self.sound.play("climb")
            dir_word = "higher up" if last_dir < 0 else "lower down"
            self.logger.log(
                f"{attacker.name} [{self.difficulty} AI] climbed {dir_word} ({climbed_steps} step"
                f"{'s' if climbed_steps > 1 else ''}, +{attacker.height_bonus()} height bonus).",
                "info",
            )

        # 4. Difficulty-scaled weapon choice & aiming spread
        launch_x = attacker.tree_x - 22.0
        launch_y = attacker.tree_y - 8.0
        weapon, varied_angle, varied_power = compute_ai_shot_parameters(
            launch_x,
            launch_y,
            target.tree_x,
            target.tree_y,
            difficulty=self.difficulty,
            tailwind_accel=self.wind.tailwind_for(-1),
        )

        self.sound.play("throw")
        self.logger.log(
            f"R{self.round_number}: {attacker.name} [{self.difficulty}] hurls {weapon} at {target.name} "
            f"(Angle {varied_angle:.1f} deg, Power {varied_power:.1f}%, Height +{attacker.height_bonus()})!",
            "attack",
        )
        self.active_projectile = Projectile(
            x=launch_x,
            y=launch_y,
            angle_deg=varied_angle,
            power_pct=varied_power,
            direction_x=-1,
            item_type=weapon,
            attacker=attacker,
            intended_target=target,
            wind_accel=self.wind.horizontal_accel,
        )
        return "attack"

    def _resolve_projectile_impact(self, proj: Projectile) -> None:
        """Resolve damage, shield block, EXP awards, multi-promotions, and eliminations."""
        attacker = proj.attacker
        defender_team = self.ai_team if attacker.is_player else self.player_team

        # Determine hit target and trajectory accuracy
        if proj.direct_hit_unit is not None:
            target = proj.direct_hit_unit
            accuracy = 1.0
        elif proj.min_distances:
            # Closest enemy unit to projectile flight path
            target, min_dist = min(
                proj.min_distances.values(), key=lambda pair: pair[1]
            )
            accuracy = compute_aim_accuracy(min_dist)
        else:
            target = proj.intended_target
            accuracy = 0.0

        # Standard Attack guarantees standard CS5001 stat clash even on wide scatter
        if proj.item_type == "Standard" and accuracy <= 0.0:
            target = proj.intended_target
            accuracy = 1.0

        was_shielded = target.shield_active
        raw_damage = calculate_raw_damage(
            attacker=attacker,
            target=target,
            attack_type=proj.item_type,
            aim_accuracy=accuracy,
        )

        if accuracy <= 0.0 and proj.item_type != "Standard":
            # Wide miss in foliage (raw_damage == 0; do not consume target's shield on a complete miss)
            actual_damage = 0
            self.logger.log(
                f"MISS! {attacker.name}'s {proj.item_type} missed {target.name} in the canopy (0 DMG).",
                "info",
            )
            self.add_popup("MISSED!", target.tree_x, target.tree_y - 72, COL_TEXT_MUTED)
        else:
            actual_damage = target.take_damage(raw_damage)
            if was_shielded:
                self.sound.play("shield")
                self.logger.log(
                    f"SHIELD BLOCKED! {target.name}'s Canopy Shield absorbed "
                    f"{attacker.name}'s {proj.item_type} (0 DMG taken)!",
                    "shield",
                )
                self.add_popup(
                    "SHIELD BLOCKED!",
                    target.tree_x,
                    target.tree_y - 76,
                    COL_CYAN_SHIELD,
                )
            else:
                self.sound.play("hit")
                hit_tag = (
                    "DIRECT HIT"
                    if accuracy >= 1.0
                    else f"GRAZE ({int(accuracy * 100)}%)"
                )
                armor_note = (
                    " [Tanker -20%]"
                    if (target.profession == "Tanker" and raw_damage > actual_damage)
                    else ""
                )
                self.logger.log(
                    f"{hit_tag}! {attacker.name}'s {proj.item_type} dealt {actual_damage} DMG"
                    f"{armor_note} to {target.name} (HP: {target.hp}/{target.max_hp}).",
                    "attack",
                )
                dmg_col = (255, 92, 92) if actual_damage > 0 else COL_TEXT_MUTED
                self.add_popup(
                    f"-{actual_damage} HP",
                    target.tree_x,
                    target.tree_y - 74,
                    dmg_col,
                )

        # Attacker EXP & multi-rank promotion
        if actual_damage > 0 and attacker.is_alive:
            old_rank = attacker.rank
            ranks = attacker.gain_exp(actual_damage, self.logger, self.sound)
            self.logger.log(
                f"{attacker.name} gained +{actual_damage} EXP (EXP: {attacker.exp}/{EXP_PER_RANK}).",
                "info",
            )
            self.add_popup(
                f"+{actual_damage} EXP",
                attacker.tree_x,
                attacker.tree_y - 74,
                COL_GOLD,
            )
            if ranks > 0:
                self.add_popup(
                    f"PROMOTION! R{old_rank}->R{attacker.rank}!",
                    attacker.tree_x,
                    attacker.tree_y - 96,
                    (255, 232, 96),
                )

        # Target EXP & multi-rank promotion (if still alive)
        if target.is_alive:
            def_exp = calculate_target_exp(target.defense, actual_damage)
            bonus_label = (
                " (+20%)"
                if actual_damage > 10
                else (" (+50%)" if actual_damage <= 0 else "")
            )
            old_t_rank = target.rank
            t_ranks = target.gain_exp(def_exp, self.logger, self.sound)
            self.logger.log(
                f"{target.name} gained +{def_exp} DEF EXP{bonus_label} "
                f"(EXP: {target.exp}/{EXP_PER_RANK}).",
                "info",
            )
            self.add_popup(
                f"+{def_exp} EXP{bonus_label}",
                target.tree_x,
                target.tree_y - 96,
                (167, 243, 208),
            )
            if t_ranks > 0:
                self.add_popup(
                    f"PROMOTION! R{old_t_rank}->R{target.rank}!",
                    target.tree_x,
                    target.tree_y - 118,
                    (255, 232, 96),
                )

        # Immediate defeat removal & victory check
        self.player_team.remove_defeated(self.logger)
        defender_team.remove_defeated(self.logger)
        self._clamp_unit_selections()

        if self._check_victory_condition():
            return

        if attacker.is_player:
            self._begin_ai_turn()
        else:
            self._begin_player_turn()

    def _check_victory_condition(self) -> bool:
        """Immediately declare winner as soon as one team has zero living units."""
        self.player_team.remove_defeated(self.logger)
        self.ai_team.remove_defeated(self.logger)

        if not self.ai_team.has_living_units():
            self.state = "GAME_OVER"
            self.winner_is_player = True
            self.winner_text = "VICTORY! PLAYER SQUAD RULES THE CANOPY!"
            self.sound.play("win")
            self.logger.log(
                f"=== MATCH OVER (Round {self.round_number}): PLAYER TEAM WINS! ===",
                "victory",
            )
            return True

        if not self.player_team.has_living_units():
            self.state = "GAME_OVER"
            self.winner_is_player = False
            self.winner_text = "DEFEAT! AI SYNDICATE CLAIMED THE TREETOPS!"
            self.sound.play("lose")
            self.logger.log(
                f"=== MATCH OVER (Round {self.round_number}): AI TEAM WINS! ===",
                "defeat",
            )
            return True

        return False

    # -----------------------------------------------------------------------
    # Input Event Handling
    # -----------------------------------------------------------------------
    def handle_event(self, event: pygame.event.Event) -> bool:
        """Process Pygame input events. Returns False if window close requested."""
        if event.type == pygame.QUIT:
            return False

        if event.type == pygame.MOUSEWHEEL:
            # Scroll battle event log sidebar
            max_scroll = max(0, len(self.logger.entries) - 10)
            self.logger.scroll_offset = max(
                0, min(max_scroll, self.logger.scroll_offset + event.y * 2)
            )

        if event.type == pygame.KEYDOWN:
            # Global mute shortcut (disabled while typing into a focused setup name box)
            typing_name = self.state == "SETUP" and self.active_name_slot is not None
            if event.key == pygame.K_m and not typing_name:
                self.sound.toggle_mute()
                return True
            if event.key == pygame.K_d and not typing_name:
                self.cycle_difficulty()
                return True

            if self.state == "SETUP":
                self._handle_setup_keydown(event)
            elif self.state == "PLAYER_TURN":
                self._handle_player_turn_keydown(event)
            elif self.state == "GAME_OVER":
                if event.key == pygame.K_RETURN:
                    self.start_match()

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            # Global sidebar & top HUD buttons
            if self.btn_mute.contains(pos):
                self.sound.toggle_mute()
                return True
            if self.state != "SETUP" and self.btn_hud_difficulty.contains(pos):
                self.cycle_difficulty()
                return True
            if self.btn_menu.contains(pos) and self.state != "SETUP":
                self.state = "SETUP"
                self.active_name_slot = None
                self.active_projectile = None
                self.logger.log("Returned to Setup Screen.", "system")
                return True
            if self.btn_log_up.contains(pos):
                max_scroll = max(0, len(self.logger.entries) - 10)
                self.logger.scroll_offset = min(max_scroll, self.logger.scroll_offset + 3)
                return True
            if self.btn_log_down.contains(pos):
                self.logger.scroll_offset = max(0, self.logger.scroll_offset - 3)
                return True

            if self.state == "SETUP":
                self._handle_setup_click(pos)
            elif self.state == "PLAYER_TURN":
                self._handle_player_turn_click(pos)
            elif self.state == "GAME_OVER":
                if self.btn_play_again.contains(pos):
                    self.state = "SETUP"
                    self.active_name_slot = None
                elif self.btn_rematch.contains(pos):
                    self.start_match()

        return True

    def _handle_setup_keydown(self, event: pygame.event.Event) -> None:
        count = 1 if self.mode == "1v1" else 3
        if event.key == pygame.K_ESCAPE:
            self.active_name_slot = None
            return
        if event.key == pygame.K_TAB:
            if self.active_name_slot is None:
                self.active_name_slot = 0
            else:
                self.active_name_slot = (self.active_name_slot + 1) % count
            return
        if event.key == pygame.K_RETURN:
            self.start_match()
            return

        if self.active_name_slot is None:
            return

        self.active_name_slot %= count
        slot = self.setup_slots[self.active_name_slot]
        if event.key == pygame.K_BACKSPACE:
            slot.name = slot.name[:-1]
        else:
            ch = event.unicode
            if ch and ch.isprintable() and len(slot.name) < 12:
                slot.name += ch

    def _handle_setup_click(self, pos: Tuple[int, int]) -> None:
        if self.btn_mode_1v1.contains(pos):
            self.mode = "1v1"
            self.active_name_slot = None
            return
        if self.btn_mode_3v3.contains(pos):
            self.mode = "3v3"
            self.active_name_slot = None
            return
        for diff_level, diff_btn in self.difficulty_buttons.items():
            if diff_btn.contains(pos):
                self.set_difficulty(diff_level)
                self.active_name_slot = None
                return
        if self.btn_start_battle.contains(pos):
            self.start_match()
            return

        count = 1 if self.mode == "1v1" else 3
        card_w = 268
        gap = 22
        total_w = count * card_w + (count - 1) * gap
        start_x = (ARENA_WIDTH - total_w) // 2

        for i in range(count):
            cx = start_x + i * (card_w + gap)
            name_rect = pygame.Rect(cx + 18, 355, card_w - 36, 36)
            war_rect = pygame.Rect(cx + 18, 425, (card_w - 44) // 2, 42)
            tank_rect = pygame.Rect(
                cx + 26 + (card_w - 44) // 2, 425, (card_w - 44) // 2, 42
            )
            if name_rect.collidepoint(pos):
                self.active_name_slot = i
                return
            if war_rect.collidepoint(pos):
                self.setup_slots[i].profession = "Warrior"
                self.active_name_slot = None
                return
            if tank_rect.collidepoint(pos):
                self.setup_slots[i].profession = "Tanker"
                self.active_name_slot = None
                return

        self.active_name_slot = None

    def _aim_step_size(self) -> int:
        """Return the aim step: 5 with Shift held, otherwise 2."""
        return 5 if (pygame.key.get_mods() & pygame.KMOD_SHIFT) else 2

    def adjust_angle(self, direction: int) -> bool:
        """Nudge the throw angle by one step (-1 = lower, +1 = higher). Returns True if it changed."""
        old = self.aim_angle
        self.aim_angle = max(
            MIN_ANGLE, min(MAX_ANGLE, self.aim_angle + direction * self._aim_step_size())
        )
        return self.aim_angle != old

    def _update_angle_hold(self, dt: float) -> None:
        """
        Continuous angle adjustment while Q or E is held down.
        The KEYDOWN handler applies the first step immediately; after AIM_HOLD_DELAY
        this repeats one step every AIM_HOLD_INTERVAL until the key is released.
        """
        held_dir = 0
        if self.state == "PLAYER_TURN":
            keys = pygame.key.get_pressed()
            held_dir = int(keys[pygame.K_e]) - int(keys[pygame.K_q])  # both held = cancel

        if held_dir == 0:
            self.angle_hold_dir = 0
            self.angle_hold_timer = 0.0
            return

        if held_dir != self.angle_hold_dir:  # new hold started (or direction switched)
            self.angle_hold_dir = held_dir
            self.angle_hold_timer = AIM_HOLD_DELAY
            return

        self.angle_hold_timer -= dt
        while self.angle_hold_timer <= 0.0:
            self.adjust_angle(held_dir)
            self.angle_hold_timer += AIM_HOLD_INTERVAL

    def _handle_player_turn_keydown(self, event: pygame.event.Event) -> None:
        unit = self.active_player_unit()
        if unit is None:
            return
        mods = pygame.key.get_mods()
        step = 5 if (mods & pygame.KMOD_SHIFT) else 2

        if event.key in (pygame.K_w, pygame.K_UP):
            if unit.climb(-1):
                self.sound.play("climb")
        elif event.key in (pygame.K_s, pygame.K_DOWN):
            if unit.climb(1):
                self.sound.play("climb")
        elif event.key == pygame.K_q:
            self.adjust_angle(-1)
        elif event.key == pygame.K_e:
            self.adjust_angle(1)
        elif event.key == pygame.K_LEFT:
            self.aim_power = max(MIN_POWER, self.aim_power - step)
        elif event.key == pygame.K_RIGHT:
            self.aim_power = min(MAX_POWER, self.aim_power + step)
        elif event.key == pygame.K_TAB:
            if len(self.player_team.units) > 1:
                self.selected_player_idx = (self.selected_player_idx + 1) % len(
                    self.player_team.units
                )
        elif event.key == pygame.K_t:
            if len(self.ai_team.units) > 1:
                self.selected_target_idx = (self.selected_target_idx + 1) % len(
                    self.ai_team.units
                )
        elif event.key == pygame.K_1:
            self.player_fire_attack("Standard")
        elif event.key == pygame.K_2:
            self.player_fire_attack("Trash Can")
        elif event.key == pygame.K_3:
            self.player_fire_attack("Coconut")
        elif event.key == pygame.K_4:
            self.player_fire_attack("Durian")
        elif event.key == pygame.K_5:
            self.player_use_shield()
        elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
            self.player_fire_attack(self.last_weapon)

    def _handle_player_turn_click(self, pos: Tuple[int, int]) -> None:
        unit = self.active_player_unit()
        if unit is None:
            return

        # Clicking directly on player monkeys or enemy monkeys in the arena
        if pos[0] < ARENA_WIDTH and pos[1] < ARENA_HEIGHT:
            for idx, p_unit in enumerate(self.player_team.units):
                if math.hypot(pos[0] - p_unit.tree_x, pos[1] - p_unit.tree_y) <= 42:
                    self.selected_player_idx = idx
                    return
            for idx, a_unit in enumerate(self.ai_team.units):
                if math.hypot(pos[0] - a_unit.tree_x, pos[1] - a_unit.tree_y) <= 42:
                    self.selected_target_idx = idx
                    return

        mods = pygame.key.get_mods()
        step = 5 if (mods & pygame.KMOD_SHIFT) else 2

        if self.btn_climb_up.contains(pos):
            if unit.climb(-1):
                self.sound.play("climb")
        elif self.btn_climb_down.contains(pos):
            if unit.climb(1):
                self.sound.play("climb")
        elif self.btn_next_ally.contains(pos) and len(self.player_team.units) > 1:
            self.selected_player_idx = (self.selected_player_idx + 1) % len(
                self.player_team.units
            )
        elif self.btn_next_target.contains(pos) and len(self.ai_team.units) > 1:
            self.selected_target_idx = (self.selected_target_idx + 1) % len(
                self.ai_team.units
            )
        elif self.btn_angle_dec.contains(pos):
            self.aim_angle = max(MIN_ANGLE, self.aim_angle - step)
        elif self.btn_angle_inc.contains(pos):
            self.aim_angle = min(MAX_ANGLE, self.aim_angle + step)
        elif self.btn_power_dec.contains(pos):
            self.aim_power = max(MIN_POWER, self.aim_power - step)
        elif self.btn_power_inc.contains(pos):
            self.aim_power = min(MAX_POWER, self.aim_power + step)
        elif self.btn_shield.contains(pos):
            self.player_use_shield()
        else:
            for atk_name, btn in self.attack_buttons.items():
                if btn.contains(pos):
                    self.player_fire_attack(atk_name)
                    return

    # -----------------------------------------------------------------------
    # Frame Update Loop
    # -----------------------------------------------------------------------
    def update(self, dt: float) -> None:
        """Advance animations, projectile physics, and AI turn timers."""
        self.anim_time += dt
        self._update_angle_hold(dt)

        # Update unit hit flash timers
        for u in self.player_team.units + self.ai_team.units:
            if u.hit_flash_timer > 0.0:
                u.hit_flash_timer = max(0.0, u.hit_flash_timer - dt)

        # Update floating combat popups
        for ft in self.floating_texts:
            ft.update(dt)
        self.floating_texts = [ft for ft in self.floating_texts if ft.is_alive]

        # Sync dynamic button states (Strictly disable all player action buttons outside PLAYER_TURN)
        is_p_turn = self.state == "PLAYER_TURN"
        unit = self.active_player_unit()
        self.btn_climb_up.enabled = is_p_turn and (
            unit is not None and unit.tree_y > TREE_MIN_Y + 0.5
        )
        self.btn_climb_down.enabled = is_p_turn and (
            unit is not None and unit.tree_y < TREE_MAX_Y - 0.5
        )
        self.btn_next_ally.enabled = is_p_turn and len(self.player_team.units) > 1
        self.btn_next_target.enabled = is_p_turn and len(self.ai_team.units) > 1
        self.btn_angle_dec.enabled = is_p_turn
        self.btn_angle_inc.enabled = is_p_turn
        self.btn_power_dec.enabled = is_p_turn
        self.btn_power_inc.enabled = is_p_turn

        for atk_name, btn in self.attack_buttons.items():
            btn.enabled = is_p_turn
            btn.selected = is_p_turn and (self.last_weapon == atk_name)

        shields_left = self.player_team.shields_remaining
        self.btn_shield.label = f"[5] Activate Canopy Shield ({shields_left}/{MAX_SHIELDS_PER_TEAM} Left)"
        self.btn_shield.enabled = (
            is_p_turn
            and shields_left > 0
            and unit is not None
            and not unit.shield_active
        )
        self.btn_mute.label = "Audio: OFF" if self.sound.muted else "Audio: ON"

        # Sync Top Battle HUD Difficulty button label & color theme
        diff_themes = {
            "Easy": ((28, 72, 50), (40, 96, 66), COL_EMERALD),
            "Medium": ((74, 62, 26), (98, 82, 34), COL_GOLD),
            "Hard": ((88, 30, 36), (118, 42, 50), COL_WARRIOR_RED),
        }
        dbg, dhov, dbdr = diff_themes.get(self.difficulty, diff_themes["Medium"])
        self.btn_hud_difficulty.label = f"AI: {self.difficulty} [D]"
        self.btn_hud_difficulty.bg_color = dbg
        self.btn_hud_difficulty.hover_color = dhov
        self.btn_hud_difficulty.border_color = dbdr

        # State-specific progression
        if self.state == "PROJECTILE" and self.active_projectile is not None:
            enemy_units = (
                self.ai_team.units
                if self.active_projectile.attacker.is_player
                else self.player_team.units
            )
            self.active_projectile.update(dt, enemy_units)
            if not self.active_projectile.active:
                finished_proj = self.active_projectile
                self.active_projectile = None
                self._resolve_projectile_impact(finished_proj)

        elif self.state == "AI_THINK":
            self.ai_think_timer -= dt
            if self.ai_think_timer <= 0.0:
                decision = self.execute_ai_decision()
                if decision == "attack":
                    self.state = "PROJECTILE"
                else:
                    self._begin_player_turn()

    # -----------------------------------------------------------------------
    # Rendering Methods
    # -----------------------------------------------------------------------
    def draw(self) -> None:
        """Render the complete 1280x760 frame."""
        mouse_pos = pygame.mouse.get_pos()
        self.screen.fill(COL_BG_DARK)

        if self.state == "SETUP":
            self._draw_jungle_backdrop(preview_mode=True)
            self._draw_setup_screen(mouse_pos)
        else:
            self._draw_jungle_backdrop(preview_mode=False)
            self._draw_aim_preview()
            self._draw_units()
            if self.active_projectile is not None:
                self.active_projectile.draw(self.screen)
            for ft in self.floating_texts:
                ft.draw(self.screen, self.font_popup)
            self._draw_top_arena_banner(mouse_pos)
            self._draw_bottom_hud(mouse_pos)
            if self.state == "GAME_OVER":
                self._draw_game_over_modal(mouse_pos)

        self._draw_sidebar(mouse_pos)
        pygame.display.flip()

    def _draw_jungle_backdrop(self, preview_mode: bool = False) -> None:
        """Render sky gradient, sunbeams, distant canopy silhouettes, vines, and trees."""
        arena_h = WINDOW_HEIGHT if preview_mode else ARENA_HEIGHT

        # Sky gradient
        for band in range(0, arena_h, 4):
            t = band / max(1, arena_h)
            r = int(20 + 38 * (1.0 - t) + 12 * t)
            g = int(78 - 30 * t)
            b = int(74 - 38 * t)
            pygame.draw.rect(self.screen, (r, g, b), (0, band, ARENA_WIDTH, 4))

        # Subtle diagonal sunbeams
        beam_surf = pygame.Surface((ARENA_WIDTH, arena_h), pygame.SRCALPHA)
        for bx in (90, 340, 620):
            pts = [
                (bx, 0),
                (bx + 95, 0),
                (bx + 240, arena_h),
                (bx + 115, arena_h),
            ]
            pygame.draw.polygon(beam_surf, (255, 244, 180, 14), pts)
        self.screen.blit(beam_surf, (0, 0))

        # Distant rainforest hills & canopy silhouettes
        for layer_idx, (base_y, col, amp) in enumerate(
            [
                (arena_h - 135, (18, 52, 42), 26),
                (arena_h - 90, (22, 66, 48), 20),
                (arena_h - 52, (28, 82, 54), 14),
            ]
        ):
            poly = [(0, arena_h)]
            for x in range(0, ARENA_WIDTH + 40, 40):
                y = base_y + int(amp * math.sin(0.014 * x + layer_idx * 1.7))
                poly.append((x, y))
            poly.append((ARENA_WIDTH, arena_h))
            pygame.draw.polygon(self.screen, col, poly)

        # Swaying hanging jungle vines
        for vx in (70, 290, 465, 650, 865):
            vine_len = 95 + (vx % 55)
            sway = 7.0 * math.sin(self.anim_time * 1.6 + vx * 0.03)
            prev = (vx, 0)
            for seg in range(1, 6):
                frac = seg / 5.0
                nx = int(vx + sway * frac * frac)
                ny = int(vine_len * frac)
                pygame.draw.line(self.screen, (42, 108, 62), prev, (nx, ny), 3)
                if seg % 2 == 1:
                    pygame.draw.ellipse(
                        self.screen, (62, 148, 78), (nx - 6, ny - 3, 12, 6)
                    )
                prev = (nx, ny)

        # Floating sunlit pollen motes
        for mx, my, mr, phase in self.canopy_motes:
            if my < arena_h - 35:
                dy = 5.0 * math.sin(self.anim_time * 1.4 + phase)
                pygame.draw.circle(
                    self.screen, (238, 248, 175), (int(mx), int(my + dy)), int(mr)
                )

        if preview_mode:
            return

        # Draw each combat tree trunk dynamically at current player & AI tree_x positions
        p_xs = (
            [u.tree_x for u in self.player_team.living_units()]
            if self.player_team.living_units()
            else list(self.player_tree_xs)
        )
        a_xs = [u.tree_x for u in self.ai_team.living_units()]
        self.ai_tree_xs = list(a_xs)
        rendered_xs: List[int] = []
        for tx in p_xs + a_xs:
            itx = int(round(tx))
            if itx not in rendered_xs:
                rendered_xs.append(itx)
                self._draw_single_tree(itx)
        self.last_rendered_tree_xs = rendered_xs

        # Lush jungle moss ground strip
        pygame.draw.rect(
            self.screen,
            (28, 72, 42),
            (0, GROUND_Y, ARENA_WIDTH, ARENA_HEIGHT - GROUND_Y),
        )
        pygame.draw.line(
            self.screen, (74, 158, 86), (0, GROUND_Y), (ARENA_WIDTH, GROUND_Y), 3
        )

    def _draw_single_tree(self, tx: int) -> None:
        """Render a detailed climbable rainforest tree centered at `tx`."""
        trunk_w = 24
        top_y = 115
        # Trunk body + bark highlight + shadow
        pygame.draw.rect(
            self.screen,
            (92, 58, 34),
            (tx - trunk_w // 2, top_y, trunk_w, GROUND_Y - top_y + 6),
        )
        pygame.draw.rect(
            self.screen,
            (122, 80, 48),
            (tx - trunk_w // 2 + 3, top_y, 6, GROUND_Y - top_y),
        )
        pygame.draw.rect(
            self.screen,
            (64, 38, 22),
            (tx + trunk_w // 2 - 5, top_y, 5, GROUND_Y - top_y),
        )

        # Bark grain & climb elevation notches
        for by in range(int(TREE_MIN_Y), int(TREE_MAX_Y) + 1, int(CLIMB_STEP)):
            pygame.draw.line(
                self.screen, (68, 42, 24), (tx - 8, by), (tx + 8, by), 2
            )

        # Side branches with leaf clusters
        for idx, branch_y in enumerate((190, 285, 380)):
            side = -1 if (idx + tx) % 2 == 0 else 1
            bx_end = tx + side * 34
            pygame.draw.line(
                self.screen,
                (86, 54, 30),
                (tx, branch_y),
                (bx_end, branch_y - 12),
                5,
            )
            pygame.draw.circle(self.screen, (36, 112, 56), (bx_end, branch_y - 16), 15)
            pygame.draw.circle(
                self.screen, (54, 146, 72), (bx_end - 3, branch_y - 19), 10
            )

        # Upper leafy tree crown
        crown_blobs = [
            (tx - 28, top_y + 4, 28, (30, 102, 52)),
            (tx + 28, top_y + 6, 26, (30, 102, 52)),
            (tx, top_y - 10, 34, (40, 126, 62)),
            (tx - 12, top_y - 14, 22, (58, 156, 78)),
            (tx + 14, top_y - 8, 20, (58, 156, 78)),
        ]
        for cx, cy, cr, ccol in crown_blobs:
            pygame.draw.circle(self.screen, ccol, (cx, cy), cr)

    def _draw_aim_preview(self) -> None:
        """Render the live golden dotted parabolic trajectory preview during `PLAYER_TURN`."""
        if self.state != "PLAYER_TURN":
            return
        attacker = self.active_player_unit()
        if attacker is None:
            return
        launch_x = attacker.tree_x + 22.0
        launch_y = attacker.tree_y - 8.0
        pts = Projectile.sample_preview_points(
            launch_x,
            launch_y,
            self.aim_angle,
            self.aim_power,
            direction_x=1,
            num_dots=22,
            step_dt=0.065,
        )
        total = max(1, len(pts))
        for idx, (px, py) in enumerate(pts):
            fade = 1.0 - 0.62 * (idx / total)
            alpha = int(235 * fade)
            r = 4 if idx % 2 == 0 else 3
            dot_surf = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
            pygame.draw.circle(dot_surf, (255, 214, 46, alpha), (r + 2, r + 2), r)
            pygame.draw.circle(dot_surf, (255, 250, 200, alpha), (r + 2, r + 2), max(1, r - 2))
            self.screen.blit(dot_surf, (int(px) - r - 2, int(py) - r - 2))

    def _draw_units(self) -> None:
        """Render all living Player and AI monkeys with selection rings, shields, and HUD bars."""
        active_p = self.active_player_unit()
        target_a = self.selected_ai_target()

        for unit in self.player_team.units:
            self._draw_single_monkey(
                unit,
                is_active_attacker=(self.state == "PLAYER_TURN" and unit is active_p),
                is_selected_target=False,
            )
        for unit in self.ai_team.units:
            self._draw_single_monkey(
                unit,
                is_active_attacker=False,
                is_selected_target=(self.state == "PLAYER_TURN" and unit is target_a),
            )

    def _draw_single_monkey(
        self,
        unit: MonkeyUnit,
        is_active_attacker: bool,
        is_selected_target: bool,
        scale: float = 1.0,
    ) -> None:
        """Render an illustrated tree-climbing monkey, headband, shield dome, and stat bars."""
        cx = int(unit.tree_x)
        cy = int(unit.tree_y + 2.0 * math.sin(self.anim_time * 3.2 + unit.tree_x))
        facing = 1 if unit.is_player else -1

        # Active player selection halo
        if is_active_attacker:
            pulse = int(3 * math.sin(self.anim_time * 5.5))
            pygame.draw.circle(self.screen, COL_GOLD, (cx, cy), 33 + pulse, 2)

        # Target reticle on selected AI enemy
        if is_selected_target:
            pulse = int(3 * math.cos(self.anim_time * 5.5))
            rr = 33 + pulse
            pygame.draw.circle(self.screen, (248, 113, 113), (cx, cy), rr, 2)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                pygame.draw.line(
                    self.screen,
                    (248, 113, 113),
                    (cx + dx * (rr - 5), cy + dy * (rr - 5)),
                    (cx + dx * (rr + 5), cy + dy * (rr + 5)),
                    2,
                )

        fur_dark = (235, 195, 195) if unit.hit_flash_timer > 0 else (118, 72, 42)
        fur_mid = (255, 225, 225) if unit.hit_flash_timer > 0 else (150, 96, 56)
        skin_tan = (255, 240, 235) if unit.hit_flash_timer > 0 else (228, 186, 142)

        # Curled monkey tail
        tail_sway = 4.0 * math.sin(self.anim_time * 3.8 + cx)
        t_pts = [
            (cx - facing * 8, cy + 12),
            (cx - facing * 22, cy + 18 + int(tail_sway)),
            (cx - facing * 28, cy + 5 + int(tail_sway)),
            (cx - facing * 21, cy - 2 + int(tail_sway)),
        ]
        pygame.draw.lines(self.screen, fur_dark, False, t_pts, max(2, int(4 * scale)))

        # Legs & arms gripping tree
        pygame.draw.circle(self.screen, fur_dark, (cx - facing * 6, cy + 14), int(7 * scale))
        pygame.draw.circle(self.screen, fur_dark, (cx + facing * 10, cy + 4), int(6 * scale))

        # Torso & belly
        pygame.draw.ellipse(
            self.screen,
            fur_mid,
            (cx - int(12 * scale), cy - int(4 * scale), int(24 * scale), int(24 * scale)),
        )
        pygame.draw.ellipse(
            self.screen,
            skin_tan,
            (cx - int(7 * scale), cy + int(1 * scale), int(14 * scale), int(15 * scale)),
        )

        # Ears & head
        head_y = cy - int(12 * scale)
        pygame.draw.circle(
            self.screen, fur_dark, (cx - int(12 * scale), head_y), int(6 * scale)
        )
        pygame.draw.circle(
            self.screen, skin_tan, (cx - int(12 * scale), head_y), int(3 * scale)
        )
        pygame.draw.circle(
            self.screen, fur_dark, (cx + int(12 * scale), head_y), int(6 * scale)
        )
        pygame.draw.circle(
            self.screen, skin_tan, (cx + int(12 * scale), head_y), int(3 * scale)
        )
        pygame.draw.circle(self.screen, fur_mid, (cx, head_y), int(13 * scale))

        # Face muzzle & eyes
        pygame.draw.ellipse(
            self.screen,
            skin_tan,
            (
                cx - int(9 * scale),
                head_y - int(2 * scale),
                int(18 * scale),
                int(13 * scale),
            ),
        )
        eye_x1 = cx + facing * int(2 * scale) - int(3 * scale)
        eye_x2 = cx + facing * int(2 * scale) + int(4 * scale)
        pygame.draw.circle(self.screen, (24, 18, 14), (eye_x1, head_y - 2), 2)
        pygame.draw.circle(self.screen, (24, 18, 14), (eye_x2, head_y - 2), 2)
        pygame.draw.arc(
            self.screen,
            (72, 42, 28),
            (cx - 4, head_y + 2, 8, 5),
            math.pi,
            2 * math.pi,
            2,
        )

        # Profession-colored headband (Red = Warrior, Blue = Tanker)
        band_col = (
            COL_WARRIOR_RED if unit.profession == "Warrior" else COL_TANKER_BLUE
        )
        pygame.draw.rect(
            self.screen,
            band_col,
            (cx - int(13 * scale), head_y - int(11 * scale), int(26 * scale), int(5 * scale)),
            border_radius=2,
        )
        # Trailing headband ribbons
        rx = cx - facing * int(13 * scale)
        ry = head_y - int(9 * scale)
        flutter = int(3 * math.sin(self.anim_time * 6.0 + cx))
        pygame.draw.line(
            self.screen, band_col, (rx, ry), (rx - facing * 10, ry - 4 + flutter), 3
        )
        pygame.draw.line(
            self.screen, band_col, (rx, ry), (rx - facing * 9, ry + 4 + flutter), 3
        )

        # Translucent Cyan Canopy Shield Dome
        if unit.shield_active:
            dome_r = 36
            dome_surf = pygame.Surface((dome_r * 2 + 8, dome_r * 2 + 8), pygame.SRCALPHA)
            shimmer = int(20 * math.sin(self.anim_time * 6.0))
            pygame.draw.circle(
                dome_surf,
                (56, 226, 255, 68 + shimmer),
                (dome_r + 4, dome_r + 4),
                dome_r,
            )
            pygame.draw.circle(
                dome_surf,
                (165, 248, 255, 215),
                (dome_r + 4, dome_r + 4),
                dome_r,
                3,
            )
            pygame.draw.arc(
                dome_surf,
                (255, 255, 255, 190),
                (12, 10, dome_r * 2 - 16, dome_r * 2 - 16),
                0.5,
                2.4,
                2,
            )
            self.screen.blit(dome_surf, (cx - dome_r - 4, cy - dome_r - 4))

        # Overhead Unit HUD (Rank badge, Name, HP bar, EXP bar)
        hud_w = 88
        hud_x = cx - hud_w // 2
        hud_y = cy - 58

        # Dark translucent backing plate
        plate = pygame.Surface((hud_w + 6, 32), pygame.SRCALPHA)
        pygame.draw.rect(plate, (12, 20, 18, 190), (0, 0, hud_w + 6, 32), border_radius=5)
        self.screen.blit(plate, (hud_x - 3, hud_y - 2))

        # Rank pill + Name
        prof_tag = "W" if unit.profession == "Warrior" else "T"
        tag_col = (255, 130, 138) if unit.profession == "Warrior" else (130, 186, 255)
        lbl = self.font_tiny.render(f"R{unit.rank} {unit.name[:8]} [{prof_tag}]", True, tag_col)
        self.screen.blit(lbl, (cx - lbl.get_width() // 2, hud_y - 1))

        # HP Bar
        hp_ratio = max(0.0, min(1.0, unit.hp / max(1, unit.max_hp)))
        hp_col = (
            COL_EMERALD
            if hp_ratio > 0.5
            else (COL_AMBER if hp_ratio > 0.25 else COL_WARRIOR_RED)
        )
        pygame.draw.rect(self.screen, (40, 48, 46), (hud_x, hud_y + 13, hud_w, 8), border_radius=3)
        if hp_ratio > 0:
            pygame.draw.rect(
                self.screen,
                hp_col,
                (hud_x, hud_y + 13, max(3, int(hud_w * hp_ratio)), 8),
                border_radius=3,
            )
        hp_txt = self.font_tiny.render(f"{unit.hp}", True, COL_TEXT_LIGHT)
        self.screen.blit(hp_txt, (cx - hp_txt.get_width() // 2, hud_y + 11))

        # EXP Progress Strip
        exp_ratio = max(0.0, min(1.0, unit.exp / EXP_PER_RANK))
        pygame.draw.rect(self.screen, (32, 30, 48), (hud_x, hud_y + 23, hud_w, 4), border_radius=2)
        if exp_ratio > 0:
            pygame.draw.rect(
                self.screen,
                COL_GOLD,
                (hud_x, hud_y + 23, max(2, int(hud_w * exp_ratio)), 4),
                border_radius=2,
            )

    def _draw_top_arena_banner(self, mouse_pos: Tuple[int, int]) -> None:
        """Render top turn status banner and clickable AI Difficulty HUD selector."""
        banner_rect = pygame.Rect(16, 10, 666, 38)
        banner_surf = pygame.Surface((banner_rect.width, banner_rect.height), pygame.SRCALPHA)
        pygame.draw.rect(
            banner_surf, (14, 24, 22, 208), (0, 0, banner_rect.width, banner_rect.height), border_radius=8
        )
        self.screen.blit(banner_surf, banner_rect.topleft)

        if self.state == "PLAYER_TURN":
            unit = self.active_player_unit()
            uname = f"{unit.name} ({unit.profession})" if unit else "Player"
            h_bonus = unit.height_bonus() if unit else 0
            status = f"ROUND {self.round_number} • PLAYER TURN — {uname}  |  Height: +{h_bonus} DMG"
            border_c = COL_EMERALD
        elif self.state == "PROJECTILE":
            status = f"ROUND {self.round_number} • PROJECTILE IN FLIGHT — Controls Locked"
            border_c = COL_AMBER
        elif self.state == "AI_THINK":
            status = f"ROUND {self.round_number} • {self.difficulty.upper()} AI CALCULATING..."
            border_c = COL_WARRIOR_RED
        else:
            status = self.winner_text
            border_c = COL_GOLD

        pygame.draw.rect(self.screen, border_c, banner_rect, 2, border_radius=8)
        txt = self.font_body.render(status, True, COL_TEXT_LIGHT)
        self.screen.blit(
            txt,
            (
                banner_rect.centerx - txt.get_width() // 2,
                banner_rect.centery - txt.get_height() // 2,
            ),
        )
        self.btn_hud_difficulty.draw(self.screen, self.font_small, None, mouse_pos)
        self._draw_wind_compass()

    def _draw_wind_compass(self) -> None:
        """Render the mini wind compass in the arena's top-right corner."""
        panel = pygame.Rect(846, 10, 68, 84)
        panel_surf = pygame.Surface(panel.size, pygame.SRCALPHA)
        pygame.draw.rect(
            panel_surf, (14, 24, 22, 208), (0, 0, panel.width, panel.height), border_radius=8
        )
        self.screen.blit(panel_surf, panel.topleft)

        wind = self.wind
        effect = wind.tailwind_for(1)
        if wind.is_calm or abs(effect) < 0.01:
            accent = COL_TEXT_MUTED  # calm or pure N/S crosswind: no push
        elif effect > 0:
            accent = COL_EMERALD  # tailwind: player's throws carry farther
        else:
            accent = COL_WARRIOR_RED  # headwind: player's throws fall short
        pygame.draw.rect(self.screen, accent, panel, 2, border_radius=8)

        # Compass dial
        cx, cy, radius = panel.centerx, panel.y + 32, 23
        pygame.draw.circle(self.screen, (24, 40, 36), (cx, cy), radius)
        pygame.draw.circle(self.screen, COL_PANEL_BORDER, (cx, cy), radius, 1)
        for i in (1, 3, 5, 7):  # diagonal ticks; cardinals get letters
            a = math.radians(i * 45)
            inner = radius - 4
            pygame.draw.line(
                self.screen,
                COL_PANEL_BORDER,
                (cx + inner * math.sin(a), cy - inner * math.cos(a)),
                (cx + radius * math.sin(a), cy - radius * math.cos(a)),
                1,
            )
        for label, (lx, ly) in (("N", (0, -1)), ("E", (1, 0)), ("S", (0, 1)), ("W", (-1, 0))):
            col = COL_GOLD if label == "N" else COL_TEXT_MUTED
            glyph = self.font_tiny.render(label, True, col)
            gx = cx + lx * (radius - 7) - glyph.get_width() // 2
            gy = cy + ly * (radius - 7) - glyph.get_height() // 2
            self.screen.blit(glyph, (gx, gy))

        # Arrow pointing where the wind blows toward (length scales with strength)
        if wind.is_calm:
            pygame.draw.circle(self.screen, COL_TEXT_MUTED, (cx, cy), 3)
        else:
            ex, ny = wind.vector
            wobble = math.radians(4.0 * math.sin(self.anim_time * 2.6))
            dir_x = ex * math.cos(wobble) - ny * math.sin(wobble)
            dir_y = -(ex * math.sin(wobble) + ny * math.cos(wobble))  # screen y is down
            length = 8.0 + 11.0 * (wind.strength / WIND_MAX_STRENGTH)
            tip = (cx + dir_x * length, cy + dir_y * length)
            tail = (cx - dir_x * length * 0.6, cy - dir_y * length * 0.6)
            pygame.draw.line(self.screen, accent, tail, tip, 3)
            perp_x, perp_y = -dir_y, dir_x
            head = [
                (tip[0] + dir_x * 4, tip[1] + dir_y * 4),
                (tip[0] - dir_x * 4 + perp_x * 5, tip[1] - dir_y * 4 + perp_y * 5),
                (tip[0] - dir_x * 4 - perp_x * 5, tip[1] - dir_y * 4 - perp_y * 5),
            ]
            pygame.draw.polygon(self.screen, accent, head)
            pygame.draw.circle(self.screen, COL_TEXT_LIGHT, (cx, cy), 2)

        # Readout: direction + strength
        readout = "CALM" if wind.is_calm else f"{wind.direction} {wind.strength}"
        txt = self.font_small.render(readout, True, accent)
        self.screen.blit(txt, (cx - txt.get_width() // 2, panel.bottom - txt.get_height() - 5))

    def _draw_bottom_hud(self, mouse_pos: Tuple[int, int]) -> None:
        """Render the 3-card tactical player HUD deck along the bottom of the arena."""
        pygame.draw.rect(
            self.screen, COL_PANEL_BG, (0, HUD_Y, ARENA_WIDTH, HUD_HEIGHT)
        )
        pygame.draw.line(
            self.screen, COL_PANEL_BORDER, (0, HUD_Y), (ARENA_WIDTH, HUD_Y), 2
        )

        # Card frames
        c1 = pygame.Rect(12, HUD_Y + 10, 240, HUD_HEIGHT - 20)
        c2 = pygame.Rect(262, HUD_Y + 10, 276, HUD_HEIGHT - 20)
        c3 = pygame.Rect(548, HUD_Y + 10, 370, HUD_HEIGHT - 20)
        for card in (c1, c2, c3):
            pygame.draw.rect(self.screen, COL_PANEL_CARD, card, border_radius=9)
            pygame.draw.rect(self.screen, COL_PANEL_BORDER, card, 1, border_radius=9)

        unit = self.active_player_unit()
        target = self.selected_ai_target()

        # --- Card 1: Tree Climbing & Active Monkey Stats ---
        t1 = self.font_body.render("1. TREE ELEVATION & UNIT", True, COL_GOLD)
        self.screen.blit(t1, (c1.x + 12, c1.y + 8))
        if unit is not None:
            stat_line = (
                f"{unit.name[:8]} R{unit.rank} • A:{unit.atk} D:{unit.defense} • "
                f"EXP:{unit.exp}/100"
            )
            s_surf = self.font_tiny.render(stat_line, True, COL_TEXT_LIGHT)
            self.screen.blit(s_surf, (c1.x + 12, c1.y + 33))

            # Elevation Bonus Bar
            hb = unit.height_bonus()
            elev_pct = (TREE_MAX_Y - unit.tree_y) / max(1.0, TREE_MAX_Y - TREE_MIN_Y)
            pygame.draw.rect(
                self.screen, (18, 28, 26), (24, HUD_Y + 112, 216, 16), border_radius=4
            )
            pygame.draw.rect(
                self.screen,
                COL_EMERALD,
                (24, HUD_Y + 112, max(6, int(216 * elev_pct)), 16),
                border_radius=4,
            )
            eb_txt = self.font_tiny.render(
                f"Canopy Height Bonus: +{hb} DMG", True, COL_TEXT_LIGHT
            )
            self.screen.blit(eb_txt, (132 - eb_txt.get_width() // 2, HUD_Y + 113))

        self.btn_climb_up.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)
        self.btn_climb_down.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)
        self.btn_next_ally.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)
        self.btn_next_target.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)

        # --- Card 2: Parabolic Trajectory Controls ---
        t2 = self.font_body.render("2. TRAJECTORY AIMING", True, COL_GOLD)
        self.screen.blit(t2, (c2.x + 12, c2.y + 8))
        if unit is not None and target is not None:
            dist_px = int(abs(target.tree_x - unit.tree_x))
            hint = self.font_small.render(
                f"Target: {target.name} (HP {target.hp} | DEF {target.defense}) • {dist_px}m",
                True,
                COL_TEXT_MUTED,
            )
            self.screen.blit(hint, (c2.x + 12, c2.y + 30))

        # Angle bar & readout
        ang_lbl = self.font_small.render(
            f"Angle: {self.aim_angle} deg (15-75)", True, COL_TEXT_LIGHT
        )
        self.screen.blit(ang_lbl, (324, HUD_Y + 54))
        ang_ratio = (self.aim_angle - MIN_ANGLE) / (MAX_ANGLE - MIN_ANGLE)
        pygame.draw.rect(
            self.screen, (18, 28, 26), (324, HUD_Y + 78, 152, 16), border_radius=4
        )
        pygame.draw.rect(
            self.screen,
            COL_GOLD,
            (324, HUD_Y + 78, max(6, int(152 * ang_ratio)), 16),
            border_radius=4,
        )

        # Power bar & readout
        pwr_lbl = self.font_small.render(
            f"Power: {self.aim_power}% (35-100%)", True, COL_TEXT_LIGHT
        )
        self.screen.blit(pwr_lbl, (324, HUD_Y + 116))
        pwr_ratio = (self.aim_power - MIN_POWER) / (MAX_POWER - MIN_POWER)
        pygame.draw.rect(
            self.screen, (18, 28, 26), (324, HUD_Y + 140, 152, 16), border_radius=4
        )
        pygame.draw.rect(
            self.screen,
            COL_AMBER,
            (324, HUD_Y + 140, max(6, int(152 * pwr_ratio)), 16),
            border_radius=4,
        )

        tip_lbl = self.font_tiny.render(
            "Hold Q/E | Shift: +-5 | Space: Throw", True, COL_TEXT_MUTED
        )
        self.screen.blit(tip_lbl, (c2.centerx - tip_lbl.get_width() // 2, HUD_Y + 174))

        self.btn_angle_dec.draw(self.screen, self.font_small, None, mouse_pos)
        self.btn_angle_inc.draw(self.screen, self.font_small, None, mouse_pos)
        self.btn_power_dec.draw(self.screen, self.font_small, None, mouse_pos)
        self.btn_power_inc.draw(self.screen, self.font_small, None, mouse_pos)

        # --- Card 3: Throwables & Canopy Shield ---
        t3 = self.font_body.render("3. THROWABLE ITEMS & SHIELD", True, COL_GOLD)
        self.screen.blit(t3, (c3.x + 14, c3.y + 8))
        for btn in self.attack_buttons.values():
            btn.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)
        self.btn_shield.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)

    def _draw_sidebar(self, mouse_pos: Tuple[int, int]) -> None:
        """Render the right-hand scrollable Battle Event Log sidebar."""
        pygame.draw.rect(
            self.screen, COL_SIDEBAR_BG, (SIDEBAR_X, 0, SIDEBAR_WIDTH, WINDOW_HEIGHT)
        )
        pygame.draw.line(
            self.screen, COL_PANEL_BORDER, (SIDEBAR_X, 0), (SIDEBAR_X, WINDOW_HEIGHT), 2
        )

        # Header
        hdr = self.font_body.render("BATTLE EVENT LOG", True, COL_GOLD)
        self.screen.blit(hdr, (SIDEBAR_X + 14, 18))
        self.btn_mute.draw(self.screen, self.font_tiny, None, mouse_pos)
        if self.state != "SETUP":
            self.btn_menu.draw(self.screen, self.font_tiny, None, mouse_pos)

        # Match summary box
        summary_rect = pygame.Rect(SIDEBAR_X + 12, 54, SIDEBAR_WIDTH - 24, 72)
        pygame.draw.rect(self.screen, COL_PANEL_CARD, summary_rect, border_radius=7)
        pygame.draw.rect(self.screen, COL_PANEL_BORDER, summary_rect, 1, border_radius=7)

        if self.state == "SETUP":
            s1 = self.font_small.render(
                f"Mode: {self.mode.upper()}  |  AI Difficulty: {self.difficulty} [D]",
                True,
                COL_TEXT_LIGHT,
            )
            s2 = self.font_tiny.render(
                "Logs also saved to battle_event_log.txt", True, COL_TEXT_MUTED
            )
            s3 = self.font_tiny.render(
                "Shields: 3 per team • Rank up every 100 EXP", True, COL_CYAN_SHIELD
            )
            self.screen.blit(s1, (summary_rect.x + 10, summary_rect.y + 10))
            self.screen.blit(s2, (summary_rect.x + 10, summary_rect.y + 31))
            self.screen.blit(s3, (summary_rect.x + 10, summary_rect.y + 49))
        else:
            p_alive = len(self.player_team.living_units())
            a_alive = len(self.ai_team.living_units())
            s1 = self.font_small.render(
                f"Player Alive: {p_alive}  |  Shields: {self.player_team.shields_remaining}/3",
                True,
                COL_EMERALD,
            )
            s2 = self.font_small.render(
                f"AI ({self.difficulty}): {a_alive}  |  Shields: {self.ai_team.shields_remaining}/3",
                True,
                (252, 129, 129),
            )
            s3 = self.font_tiny.render(
                "Saved to battle_event_log.txt (Scroll)", True, COL_TEXT_MUTED
            )
            self.screen.blit(s1, (summary_rect.x + 10, summary_rect.y + 8))
            self.screen.blit(s2, (summary_rect.x + 10, summary_rect.y + 29))
            self.screen.blit(s3, (summary_rect.x + 10, summary_rect.y + 51))

        # Log viewport
        log_rect = pygame.Rect(
            SIDEBAR_X + 12, 134, SIDEBAR_WIDTH - 24, WINDOW_HEIGHT - 176
        )
        pygame.draw.rect(self.screen, (12, 20, 19), log_rect, border_radius=7)
        pygame.draw.rect(self.screen, (48, 72, 66), log_rect, 1, border_radius=7)

        cat_colors = {
            "attack": (253, 224, 140),
            "shield": COL_CYAN_SHIELD,
            "promote": (192, 255, 130),
            "defeat": (252, 129, 129),
            "victory": COL_GOLD,
            "system": (165, 180, 252),
            "info": (203, 213, 225),
        }

        # Word-wrap entries to fit log_rect width
        wrapped_blocks: List[Tuple[List[str], Tuple[int, int, int]]] = []
        max_chars = 42
        end_idx = len(self.logger.entries) - self.logger.scroll_offset
        visible_slice = self.logger.entries[max(0, end_idx - 28) : max(0, end_idx)]

        total_content_h = 0
        for text, cat in visible_slice:
            col = cat_colors.get(cat, COL_TEXT_LIGHT)
            words = text.split(" ")
            lines: List[str] = []
            cur = ""
            for w in words:
                candidate = f"{cur} {w}".strip()
                if len(candidate) <= max_chars:
                    cur = candidate
                else:
                    if cur:
                        lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
            wrapped_blocks.append((lines, col))
            total_content_h += len(lines) * 15 + 5

        # Render top-down when content fits, or bottom-pinned when overflowing
        old_clip = self.screen.get_clip()
        inner_rect = log_rect.inflate(-8, -8)
        self.screen.set_clip(inner_rect)
        if total_content_h <= inner_rect.height:
            cursor_y = inner_rect.top + 2
            for lines, col in wrapped_blocks:
                block_h = len(lines) * 15 + 5
                for idx, ln in enumerate(lines):
                    surf = self.font_tiny.render(ln, True, col)
                    self.screen.blit(surf, (log_rect.x + 8, cursor_y + idx * 15))
                pygame.draw.line(
                    self.screen,
                    (26, 40, 38),
                    (log_rect.x + 6, cursor_y + block_h - 2),
                    (log_rect.right - 6, cursor_y + block_h - 2),
                    1,
                )
                cursor_y += block_h
        else:
            cursor_y = inner_rect.bottom - 2
            for lines, col in reversed(wrapped_blocks):
                block_h = len(lines) * 15 + 5
                cursor_y -= block_h
                for idx, ln in enumerate(lines):
                    surf = self.font_tiny.render(ln, True, col)
                    self.screen.blit(surf, (log_rect.x + 8, cursor_y + idx * 15))
                pygame.draw.line(
                    self.screen,
                    (26, 40, 38),
                    (log_rect.x + 6, cursor_y + block_h - 2),
                    (log_rect.right - 6, cursor_y + block_h - 2),
                    1,
                )
                if cursor_y < inner_rect.top - block_h:
                    break
        self.screen.set_clip(old_clip)

        self.btn_log_up.draw(self.screen, self.font_tiny, None, mouse_pos)
        self.btn_log_down.draw(self.screen, self.font_tiny, None, mouse_pos)

    def _draw_setup_screen(self, mouse_pos: Tuple[int, int]) -> None:
        """Render the interactive 1v1 / 3v3 Squad Setup screen."""
        overlay = pygame.Surface((ARENA_WIDTH, WINDOW_HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(overlay, (10, 20, 18, 175), (0, 0, ARENA_WIDTH, WINDOW_HEIGHT))
        self.screen.blit(overlay, (0, 0))

        title = self.font_title.render(
            "CANOPY CLASH: TREE-CLIMBING MONKEY BATTLE", True, COL_GOLD
        )
        sub = self.font_body.render(
            "CS5001 Turn-Based Battle Game — Configure Mode, Monkey Names & Professions",
            True,
            COL_TEXT_LIGHT,
        )
        self.screen.blit(title, (ARENA_WIDTH // 2 - title.get_width() // 2, 34))
        self.screen.blit(sub, (ARENA_WIDTH // 2 - sub.get_width() // 2, 76))

        # Mode & AI Difficulty toggle row
        m_lbl = self.font_tiny.render("BATTLE MODE:", True, COL_TEXT_MUTED)
        d_lbl = self.font_tiny.render("AI DIFFICULTY (or press 'D'):", True, COL_TEXT_MUTED)
        self.screen.blit(m_lbl, (56, 101))
        self.screen.blit(d_lbl, (456, 101))
        pygame.draw.line(
            self.screen, COL_PANEL_BORDER, (432, 106), (432, 164), 1
        )

        self.btn_mode_1v1.selected = self.mode == "1v1"
        self.btn_mode_3v3.selected = self.mode == "3v3"
        self.btn_mode_1v1.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)
        self.btn_mode_3v3.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)

        for diff_level, diff_btn in self.difficulty_buttons.items():
            diff_btn.selected = self.difficulty == diff_level
            diff_btn.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)

        # Render 1 or 3 player customization cards
        count = 1 if self.mode == "1v1" else 3
        card_w = 268
        card_h = 335
        gap = 22
        total_w = count * card_w + (count - 1) * gap
        start_x = (ARENA_WIDTH - total_w) // 2
        card_y = 185

        for i in range(count):
            slot = self.setup_slots[i]
            cx = start_x + i * (card_w + gap)
            card_rect = pygame.Rect(cx, card_y, card_w, card_h)
            pygame.draw.rect(self.screen, COL_PANEL_CARD, card_rect, border_radius=12)
            border_c = COL_GOLD if self.active_name_slot == i else COL_PANEL_BORDER
            pygame.draw.rect(self.screen, border_c, card_rect, 2, border_radius=12)

            hdr = self.font_body.render(f"PLAYER MONKEY #{i + 1}", True, COL_GOLD)
            self.screen.blit(hdr, (card_rect.centerx - hdr.get_width() // 2, card_y + 14))

            # Mini monkey preview with Red/Blue headband
            preview_unit = MonkeyUnit(
                name=slot.name or f"Monkey{i + 1}",
                profession=slot.profession,
                is_player=True,
                tree_x=card_rect.centerx,
                tree_y=card_y + 102,
            )
            pygame.draw.rect(
                self.screen,
                (88, 54, 32),
                (card_rect.centerx - 9, card_y + 52, 18, 86),
                border_radius=4,
            )
            self._draw_single_monkey(preview_unit, False, False)

            # Name Input Box
            n_lbl = self.font_tiny.render("Custom Name (click & type):", True, COL_TEXT_MUTED)
            self.screen.blit(n_lbl, (cx + 18, 336))
            name_rect = pygame.Rect(cx + 18, 355, card_w - 36, 36)
            focused = self.active_name_slot == i
            pygame.draw.rect(self.screen, (16, 26, 24), name_rect, border_radius=6)
            pygame.draw.rect(
                self.screen,
                COL_GOLD if focused else COL_PANEL_BORDER,
                name_rect,
                2 if focused else 1,
                border_radius=6,
            )
            cursor = "|" if (focused and int(self.anim_time * 2.5) % 2 == 0) else ""
            ntxt = self.font_body.render(slot.name + cursor, True, COL_TEXT_LIGHT)
            self.screen.blit(ntxt, (name_rect.x + 10, name_rect.y + 8))

            # Profession buttons
            p_lbl = self.font_tiny.render("Select Profession:", True, COL_TEXT_MUTED)
            self.screen.blit(p_lbl, (cx + 18, 405))
            half_w = (card_w - 44) // 2
            war_btn = UIButton(
                pygame.Rect(cx + 18, 425, half_w, 42),
                "Warrior",
                "A:5-20 D:1-10",
                bg_color=(96, 32, 38),
                hover_color=(126, 44, 52),
                selected=(slot.profession == "Warrior"),
            )
            tank_btn = UIButton(
                pygame.Rect(cx + 26 + half_w, 425, half_w, 42),
                "Tanker",
                "A:1-10 D:5-15",
                bg_color=(30, 58, 108),
                hover_color=(42, 78, 142),
                selected=(slot.profession == "Tanker"),
            )
            war_btn.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)
            tank_btn.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)

            band_note = (
                "Red: +1 ATK/turn + Heavy/High Bonus"
                if slot.profession == "Warrior"
                else "Blue: +4 HP (<60) & -20% Hit DMG"
            )
            bn_surf = self.font_tiny.render(band_note, True, COL_TEXT_MUTED)
            self.screen.blit(
                bn_surf, (card_rect.centerx - bn_surf.get_width() // 2, 482)
            )

        # Rules & AI info banner
        info_rect = pygame.Rect(28, 542, ARENA_WIDTH - 56, 88)
        pygame.draw.rect(self.screen, (20, 34, 31), info_rect, border_radius=9)
        pygame.draw.rect(self.screen, COL_PANEL_BORDER, info_rect, 1, border_radius=9)
        lines = [
            "* AI Squad: Relocates to a new canopy tree (x & y) every turn! Toggle Easy / Medium / Hard ('D').",
            "* Roles: Warrior (+1 ATK/turn, Coconut/Durian/High bonus) | Tanker (+4 HP if <60 HP, -20% hit DMG).",
            "* EXP & Rank: Attacker EXP=DMG; Target EXP=DEF (+20% if DMG>10, +50% if DMG<=0). 100 EXP -> +2 ATK, +1 DEF.",
        ]
        for idx, line in enumerate(lines):
            ls = self.font_tiny.render(line, True, COL_TEXT_LIGHT)
            self.screen.blit(ls, (info_rect.x + 14, info_rect.y + 13 + idx * 23))

        self.btn_start_battle.draw(
            self.screen, self.font_h2, self.font_small, mouse_pos
        )

    def _draw_game_over_modal(self, mouse_pos: Tuple[int, int]) -> None:
        """Render the Victory / Defeat modal overlay."""
        shade = pygame.Surface((ARENA_WIDTH, ARENA_HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(shade, (8, 14, 13, 178), (0, 0, ARENA_WIDTH, ARENA_HEIGHT))
        self.screen.blit(shade, (0, 0))

        modal = pygame.Rect(195, 165, 540, 295)
        pygame.draw.rect(self.screen, COL_PANEL_CARD, modal, border_radius=14)
        accent = COL_GOLD if self.winner_is_player else COL_WARRIOR_RED
        pygame.draw.rect(self.screen, accent, modal, 3, border_radius=14)

        headline = "VICTORY!" if self.winner_is_player else "DEFEAT!"
        h_surf = self.font_title.render(headline, True, accent)
        self.screen.blit(h_surf, (modal.centerx - h_surf.get_width() // 2, modal.y + 26))

        sub = self.font_body.render(self.winner_text, True, COL_TEXT_LIGHT)
        self.screen.blit(sub, (modal.centerx - sub.get_width() // 2, modal.y + 74))

        survivors = (
            self.player_team.living_units()
            if self.winner_is_player
            else self.ai_team.living_units()
        )
        surv_names = ", ".join(f"{u.name} (R{u.rank}, {u.hp} HP)" for u in survivors)
        r_surf = self.font_regular.render(
            f"Completed in {self.round_number} Rounds • Mode: {self.mode.upper()}",
            True,
            COL_TEXT_MUTED,
        )
        s_surf = self.font_small.render(
            f"Survivors: {surv_names or 'None'}", True, COL_EMERALD
        )
        self.screen.blit(r_surf, (modal.centerx - r_surf.get_width() // 2, modal.y + 116))
        self.screen.blit(s_surf, (modal.centerx - s_surf.get_width() // 2, modal.y + 148))

        log_note = self.font_tiny.render(
            "Full timestamped battle history saved to battle_event_log.txt",
            True,
            COL_TEXT_MUTED,
        )
        self.screen.blit(
            log_note, (modal.centerx - log_note.get_width() // 2, modal.y + 184)
        )

        self.btn_play_again.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)
        self.btn_rematch.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)

    # -----------------------------------------------------------------------
    # Main Loop Entry Point
    # -----------------------------------------------------------------------
    def run(self, max_frames: Optional[int] = None) -> None:
        """Run the main Pygame 60-FPS game loop."""
        frames = 0
        running = True
        while running:
            dt = min(0.05, self.clock.tick(FPS) / 1000.0)
            for event in pygame.event.get():
                if not self.handle_event(event):
                    running = False
                    break
            if not running:
                break
            self.update(dt)
            self.draw()
            frames += 1
            if max_frames is not None and frames >= max_frames:
                break
        pygame.quit()


def main() -> None:
    """Launch Canopy Clash: Tree-Climbing Monkey Battle."""
    game = CanopyClashGame()
    game.run()


if __name__ == "__main__":
    main()
