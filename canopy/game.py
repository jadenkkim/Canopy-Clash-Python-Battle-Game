"""
CanopyClashGame: the main Pygame state machine (match setup, turn flow,
combat resolution, per-frame update and the main loop).

Drawing lives in canopy.renderer.RenderMixin and input handling in
canopy.input_handler.InputMixin; both are mixed into CanopyClashGame.
"""

from __future__ import annotations

import math
import random
from typing import List, Optional, Tuple

import pygame

from canopy.config import (
    AI_CANOPY_TREE_SLOTS,
    ARENA_WIDTH,
    CLIMB_STEP,
    COL_CYAN_SHIELD,
    COL_EMERALD,
    COL_GOLD,
    COL_TEXT_MUTED,
    COL_WARRIOR_RED,
    DEFAULT_LOG_FILENAME,
    DIFFICULTY_LEVELS,
    DIFFICULTY_PROFILES,
    EXP_PER_RANK,
    FPS,
    GROUND_Y,
    HUD_Y,
    MAX_SHIELDS_PER_TEAM,
    SIDEBAR_X,
    SPLASH_HIT_RADIUS,
    TREE_MAX_Y,
    TREE_MIN_Y,
    TREE_Y_NOTCHES,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from canopy.rules import (
    calculate_raw_damage,
    calculate_target_exp,
    compute_aim_accuracy,
    generate_ai_name,
)
from canopy.services import EventLogger, SoundManager
from canopy.ui import FloatingText, SetupSlot, UIButton
from canopy.units import MonkeyUnit, Team
from canopy.physics import Projectile, solve_ballistic_aim
from canopy.ai import compute_ai_shot_parameters, compute_smart_climb_direction
from canopy.input_handler import InputMixin
from canopy.renderer import RenderMixin


class CanopyClashGame(RenderMixin, InputMixin):
    """
    Main Pygame state machine controller managing `SETUP`, `PLAYER_TURN`,
    `PROJECTILE`, `AI_THINK`, and `GAME_OVER`.

    Drawing methods come from ``RenderMixin`` (canopy/renderer.py) and
    event handlers from ``InputMixin`` (canopy/input_handler.py).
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
        self.last_weapon: str = "Coconut"
        self.round_number: int = 1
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
            pygame.Rect(766, 10, 148, 38),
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

        self.apply_team_turn_start_effects(self.player_team)
        self.state = "PLAYER_TURN"
        self._clamp_unit_selections()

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
                launch_x, launch_y, use_angle, use_power, 1, num_dots=32, step_dt=0.06
            )
            min_d = min(
                (math.hypot(px - target.tree_x, py - target.tree_y) for px, py in preview_pts),
                default=999.0,
            )
            if min_d > SPLASH_HIT_RADIUS:
                use_angle, use_power = solve_ballistic_aim(
                    launch_x, launch_y, target.tree_x, target.tree_y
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
    # Frame Update Loop
    # -----------------------------------------------------------------------
    def update(self, dt: float) -> None:
        """Advance animations, projectile physics, and AI turn timers."""
        self.anim_time += dt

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
