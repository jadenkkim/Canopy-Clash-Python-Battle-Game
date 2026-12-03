"""
CanopyClashGame: the main Pygame state machine (match setup, turn flow,
combat resolution, per-frame update and the main loop).

Drawing lives in canopy.renderer.RenderMixin and input handling in
canopy.input_handler.InputMixin; both are mixed into CanopyClashGame.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple

import pygame

from canopy.config import (
    AI_START_STAMINA,
    AI_THINK_SECONDS,
    ARENA_WIDTH,
    COL_CYAN_SHIELD,
    COL_EMERALD,
    COL_GOLD,
    COL_RED,
    COL_TEXT_MUTED,
    DEFAULT_LOG_FILENAME,
    DIFFICULTY_LEVELS,
    DIFFICULTY_PROFILES,
    EPX_PER_LEVEL,
    FPS,
    GROUND_Y,
    HUD_Y,
    MAX_SHIELDS_PER_TEAM,
    PLAYER_START_STAMINA,
    PROFESSIONS,
    SIDEBAR_X,
    START_ANGLE,
    START_POWER,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from canopy.rules import (
    apply_low_hp_crit,
    apply_stamina_spread,
    calculate_raw_damage,
    calculate_target_epx,
    compute_aim_accuracy,
    generate_ai_name,
)
from canopy.services import EventLogger, SoundManager
from canopy.ui import FloatingText, SetupSlot, UIButton
from canopy.units import MonkeyUnit, Team, create_monkey
from canopy.physics import Projectile, solve_ballistic_aim
from canopy.ai import (
    choose_ai_action,
    compute_ai_shot_parameters,
    compute_smart_climb_direction,
    select_ai_attacker,
    select_ai_target,
    select_shield_unit,
)
from canopy.input_handler import InputMixin
from canopy.renderer import RenderMixin


def new_side_stats() -> Dict[str, int]:
    """Per-side match statistics shown on the end screen."""
    return {
        "damage": 0,  # total HP removed from the other side (attacks + bleed)
        "direct": 0,  # Special throws that hit directly
        "graze": 0,  # Special throws that grazed
        "miss": 0,  # Special throws that missed
        "max_hit": 0,  # biggest single attack
        "crits": 0,  # low-HP critical hits
    }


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
            SetupSlot("Kong", "TrashCan"),
            SetupSlot("Bananzo", "Coconut"),
            SetupSlot("Mango", "Durian"),
        ]
        self.active_name_slot: Optional[int] = None
        self.anim_time: float = 0.0

        # Match data
        self.player_team: Team = Team("Player Squad")
        self.ai_team: Team = Team("AI Squad", is_player=False)
        self.player_tree_xs: List[float] = []
        self.ai_tree_xs: List[float] = []
        self.last_rendered_tree_xs: List[int] = []
        self.selected_player_idx: int = 0
        self.selected_target_idx: int = 0
        self.aim_angle: int = START_ANGLE
        self.aim_power: int = START_POWER
        self.last_action: str = "Standard"
        self.round_number: int = 1
        self.ai_think_timer: float = 0.0
        self.active_projectile: Optional[Projectile] = None
        self.floating_texts: List[FloatingText] = []
        self.winner_text: str = ""
        self.winner_is_player: bool = True
        self.match_stats: Dict[str, Dict[str, int]] = {
            "player": new_side_stats(),
            "ai": new_side_stats(),
        }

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

        # Card 1: climbing & squad
        self.btn_climb_up = UIButton(
            pygame.Rect(24, HUD_Y + 58, 104, 40),
            "Climb Up",
            "W / Up Key",
        )
        self.btn_climb_down = UIButton(
            pygame.Rect(136, HUD_Y + 58, 104, 40),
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

        # Card 2: angle & power for the Special throw
        self.btn_angle_dec = UIButton(pygame.Rect(274, HUD_Y + 72, 44, 32), "- [Q]")
        self.btn_angle_inc = UIButton(pygame.Rect(482, HUD_Y + 72, 44, 32), "+ [E]")
        self.btn_power_dec = UIButton(pygame.Rect(274, HUD_Y + 134, 44, 32), "- [<]")
        self.btn_power_inc = UIButton(pygame.Rect(482, HUD_Y + 134, 44, 32), "+ [>]")

        # Card 3: the three actions (labels are refreshed every frame in update())
        self.action_buttons: Dict[str, UIButton] = {
            "Standard": UIButton(
                pygame.Rect(562, HUD_Y + 40, 344, 46),
                "[1] Standard",
                bg_color=(44, 72, 62),
                hover_color=(60, 98, 84),
            ),
            "Special": UIButton(
                pygame.Rect(562, HUD_Y + 92, 344, 46),
                "[2] Special",
                bg_color=(84, 66, 30),
                hover_color=(112, 88, 40),
            ),
            "Defend": UIButton(
                pygame.Rect(562, HUD_Y + 144, 344, 46),
                "[3] Defend",
                bg_color=(24, 78, 96),
                hover_color=(34, 108, 132),
                border_color=COL_CYAN_SHIELD,
            ),
        }

        # Setup screen: mode + difficulty row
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
        self.difficulty_buttons: Dict[str, UIButton] = {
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
        # Top battle HUD difficulty toggle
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

        # Game-over modal buttons
        self.btn_play_again = UIButton(
            pygame.Rect(275, 432, 180, 48),
            "Setup Screen",
            "Customize Squad",
            bg_color=(42, 76, 68),
        )
        self.btn_rematch = UIButton(
            pygame.Rect(475, 432, 180, 48),
            "Quick Rematch",
            "Same Squad Config",
            bg_color=(28, 118, 66),
            border_color=COL_GOLD,
        )

    # -----------------------------------------------------------------------
    # Match setup & selection helpers
    # -----------------------------------------------------------------------
    def set_difficulty(self, level: str) -> None:
        """Set AI difficulty ('Easy', 'Medium', or 'Hard') and log the change."""
        if level not in DIFFICULTY_LEVELS:
            raise ValueError(f"Invalid difficulty '{level}'. Expected {DIFFICULTY_LEVELS}.")
        if self.difficulty != level:
            self.difficulty = level
            self.logger.log(f"AI Difficulty changed to {self.difficulty}.", "system")

    def cycle_difficulty(self) -> str:
        """Cycle AI difficulty Easy -> Medium -> Hard -> Easy and log the change."""
        idx = DIFFICULTY_LEVELS.index(self.difficulty)
        self.set_difficulty(DIFFICULTY_LEVELS[(idx + 1) % len(DIFFICULTY_LEVELS)])
        return self.difficulty

    def start_match(self) -> None:
        """Create the Player and AI teams from the Setup screen and start turn 1."""
        count = 1 if self.mode == "1v1" else 3
        if count == 1:
            p_xs, a_xs, init_ys = [205.0], [725.0], [315.0]
        else:
            p_xs = [115.0, 215.0, 315.0]
            a_xs = [615.0, 715.0, 815.0]
            init_ys = [245.0, 325.0, 405.0]
        self.player_tree_xs = list(p_xs)
        self.ai_tree_xs = list(a_xs)

        player_units: List[MonkeyUnit] = []
        for i in range(count):
            slot = self.setup_slots[i]
            unit = create_monkey(
                slot.name.strip() or f"Monkey{i + 1}",
                slot.profession,
                is_player=True,
                tree_x=p_xs[i],
                tree_y=init_ys[i],
            )
            unit.stamina = PLAYER_START_STAMINA
            player_units.append(unit)

        ai_units: List[MonkeyUnit] = []
        used_ai_names: set[str] = set()
        for i in range(count):
            ai_name = generate_ai_name(used_ai_names)
            used_ai_names.add(ai_name)
            unit = create_monkey(
                ai_name,
                random.choice(PROFESSIONS),
                is_player=False,
                tree_x=a_xs[i],
                tree_y=init_ys[i],
            )
            unit.stamina = AI_START_STAMINA
            ai_units.append(unit)

        self.player_team = Team("Player Squad", player_units, is_player=True)
        self.ai_team = Team("AI Squad", ai_units, is_player=False)
        self.selected_player_idx = 0
        self.selected_target_idx = 0
        self.round_number = 1
        self.aim_angle = START_ANGLE
        self.aim_power = START_POWER
        self.last_action = "Standard"
        self.active_projectile = None
        self.floating_texts.clear()
        self.winner_text = ""
        self.match_stats = {"player": new_side_stats(), "ai": new_side_stats()}

        self.logger.clear_sidebar()
        self.logger.log(
            f"=== NEW {self.mode.upper()} CANOPY CLASH STARTED (Difficulty: {self.difficulty}) ===",
            "system",
        )
        for side, team in (("Player Unit", self.player_team), ("AI Opponent", self.ai_team)):
            for u in team.units:
                self.logger.log(
                    f"{side}: {u.name} [{u.label}] HP:{u.hp} ATK:{u.atk} DEF:{u.defense} "
                    f"STA:{u.stamina}",
                    "info",
                )

        self._start_team_turn(self.player_team)
        self.state = "PLAYER_TURN"
        self._clamp_unit_selections()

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

    def _side_key(self, unit: MonkeyUnit) -> str:
        return "player" if unit.is_player else "ai"

    # -----------------------------------------------------------------------
    # Turn flow
    # -----------------------------------------------------------------------
    def _start_team_turn(self, team: Team) -> bool:
        """
        Run the team's turn start (shields expire, stamina +15, cooldown -1,
        bleed, fury, stun) and show the results. Returns False if bleeding
        ended the match.
        """
        for unit, report in team.begin_turn(self.logger):
            pop_y = unit.tree_y - 74
            if report["bleed"] > 0:
                self.match_stats["ai" if unit.is_player else "player"]["damage"] += report["bleed"]
                self.add_popup(f"-{report['bleed']} BLEED", unit.tree_x, pop_y, COL_RED)
            if report["fury"] > 0:
                self.add_popup(f"+{report['fury']} ATK", unit.tree_x, pop_y, (255, 165, 92))
            if report["stunned"]:
                self.add_popup("STUNNED!", unit.tree_x, pop_y, (253, 224, 71))
        self._clamp_unit_selections()
        return not self._check_victory_condition()

    def _begin_ai_turn(self) -> None:
        """End the player's turn and start the AI's (turn-start effects, then think)."""
        self.player_team.end_turn()
        if self._check_victory_condition():
            return
        if not self._start_team_turn(self.ai_team):
            return
        self.state = "AI_THINK"
        self.ai_think_timer = AI_THINK_SECONDS

    def _begin_player_turn(self) -> None:
        """End the AI's turn, advance the round and start the player's turn."""
        self.ai_team.end_turn()
        if self._check_victory_condition():
            return
        self.round_number += 1
        if not self._start_team_turn(self.player_team):
            return
        self.state = "PLAYER_TURN"

    # -----------------------------------------------------------------------
    # Player actions
    # -----------------------------------------------------------------------
    def player_climb(self, direction: int) -> bool:
        """Free action: climb the active monkey one notch (-1 up, +1 down) if allowed."""
        if self.state != "PLAYER_TURN":
            return False
        unit = self.active_player_unit()
        if unit is None or not self.player_team.try_climb(unit, direction):
            return False
        self.sound.play("climb")
        return True

    def player_fire_attack(self, attack_kind: str) -> bool:
        """Throw a 'Standard' or 'Special' attack from the active monkey. Ends the turn."""
        if self.state != "PLAYER_TURN":
            return False
        attacker = self.active_player_unit()
        target = self.selected_ai_target()
        if attacker is None or target is None:
            return False
        if attack_kind == "Special" and not attacker.can_use_special():
            return False
        self.last_action = attack_kind
        self._launch_attack(attacker, target, attack_kind, self.aim_angle, self.aim_power)
        return True

    def player_use_shield(self) -> bool:
        """Defend: shield the active monkey (next hit halved, +15 stamina). Ends the turn."""
        if self.state != "PLAYER_TURN":
            return False
        unit = self.active_player_unit()
        if unit is None or not self.player_team.activate_shield(unit, self.logger, self.sound):
            return False
        self.add_popup("SHIELD UP!", unit.tree_x, unit.tree_y - 74, COL_CYAN_SHIELD)
        self._begin_ai_turn()
        return True

    def _launch_attack(
        self,
        attacker: MonkeyUnit,
        target: MonkeyUnit,
        attack_kind: str,
        aim_angle: float,
        aim_power: float,
    ) -> None:
        """
        Pay the attack's cost and launch its projectile.

        Standard: auto-aimed at the target, no spread. Special: the given
        angle/power plus the stamina spread, using the stamina left at release
        (after paying for the throw).
        """
        direction = 1 if attacker.is_player else -1
        launch_x = attacker.tree_x + 22.0 * direction
        launch_y = attacker.tree_y - 8.0

        if attack_kind == "Standard":
            item = attacker.use_standard()
            angle, power = solve_ballistic_aim(launch_x, launch_y, target.tree_x, target.tree_y)
            self.logger.log(
                f"R{self.round_number}: {attacker.name} throws {item} (Standard) at "
                f"{target.name} — auto-aim (Height +{attacker.attack_height_bonus()}).",
                "attack",
            )
        else:
            item = attacker.use_special()
            stamina_at_release = attacker.stamina
            angle, power = apply_stamina_spread(aim_angle, aim_power, stamina_at_release)
            self.logger.log(
                f"R{self.round_number}: {attacker.name} hurls {item} (Special) at {target.name}: "
                f"aimed {aim_angle:.0f} deg/{aim_power:.0f}%, released {angle:.1f} deg/"
                f"{power:.1f}% (stamina {stamina_at_release}).",
                "attack",
            )

        self.sound.play("throw")
        self.active_projectile = Projectile(
            x=launch_x,
            y=launch_y,
            angle_deg=angle,
            power_pct=power,
            direction_x=direction,
            item_type=item,
            attacker=attacker,
            intended_target=target,
            attack_kind=attack_kind,
        )
        self.state = "PROJECTILE"

    # -----------------------------------------------------------------------
    # AI turn
    # -----------------------------------------------------------------------
    def execute_ai_decision(
        self,
        ai_team: Optional[Team] = None,
        player_team: Optional[Team] = None,
    ) -> str:
        """
        Run the AI's action for this turn (turn-start effects already applied):

        1. Weighted random action from the lowest AI HP (60/25/15 or 40/15/45),
           dropping actions that are not available.
        2. Defend shields the lowest-HP AI monkey that can still defend.
        3. Otherwise the highest-ATK AI monkey climbs (by difficulty, within the
           2-step limit and its stamina) and attacks the lowest-HP player.

        Returns "defend", "attack" (Standard), "special" or "none".
        """
        a_team = ai_team if ai_team is not None else self.ai_team
        p_team = player_team if player_team is not None else self.player_team
        living_ai = a_team.living_units()
        living_players = p_team.living_units()
        if not living_ai or not living_players:
            return "none"

        weakest = min(living_ai, key=lambda u: u.hp)
        attacker = select_ai_attacker(living_ai)
        target = select_ai_target(living_players)
        shield_unit = select_shield_unit(living_ai)

        available = {"Standard"}
        if attacker.can_use_special():
            available.add("Special")
        if a_team.shields_remaining > 0 and shield_unit is not None:
            available.add("Defend")
        action = choose_ai_action(weakest.hp / weakest.max_hp, available)

        if action == "Defend" and shield_unit is not None:
            if a_team.activate_shield(shield_unit, self.logger, self.sound):
                self.add_popup(
                    "SHIELD UP!", shield_unit.tree_x, shield_unit.tree_y - 74, COL_CYAN_SHIELD
                )
                return "defend"
            action = "Standard"

        reserve = attacker.special_cost if action == "Special" else attacker.standard_cost
        self._ai_climb(a_team, attacker, target, reserve)

        angle, power = 45.0, 67.0
        if action == "Special":
            direction = 1 if attacker.is_player else -1
            angle, power = compute_ai_shot_parameters(
                attacker.tree_x + 22.0 * direction,
                attacker.tree_y - 8.0,
                target.tree_x,
                target.tree_y,
                difficulty=self.difficulty,
            )
        self._launch_attack(attacker, target, action, angle, power)
        return "special" if action == "Special" else "attack"

    def _ai_climb(
        self, team: Team, attacker: MonkeyUnit, target: MonkeyUnit, reserve: int
    ) -> int:
        """Climb the AI attacker by difficulty without spending stamina below `reserve`."""
        profile = DIFFICULTY_PROFILES.get(self.difficulty, DIFFICULTY_PROFILES["Medium"])
        max_steps = int(profile["max_climb_steps"])
        moved = 0
        last_dir = 0
        for _ in range(max_steps):
            direction = compute_smart_climb_direction(attacker, target, self.difficulty)
            if direction == 0 or (last_dir and direction != last_dir):
                break
            if attacker.stamina - attacker.climb_cost(direction) < reserve:
                break
            if not team.try_climb(attacker, direction):
                break
            moved += 1
            last_dir = direction

        if moved:
            self.sound.play("climb")
            self.logger.log(
                f"{attacker.name} [{self.difficulty} AI] climbed "
                f"{'up' if last_dir < 0 else 'down'} {moved} step{'s' if moved > 1 else ''} "
                f"(height +{attacker.height_bonus()}, stamina {attacker.stamina}).",
                "info",
            )
        return moved

    # -----------------------------------------------------------------------
    # Combat resolution
    # -----------------------------------------------------------------------
    def _resolve_projectile_impact(self, proj: Projectile) -> None:
        """
        Resolve a landed throw in rulebook order: raw damage -> low-HP crit ->
        shield (halve) or armor -> HP & EPX -> side effect -> eliminations.
        """
        attacker = proj.attacker
        defender_team = self.ai_team if attacker.is_player else self.player_team
        stats = self.match_stats[self._side_key(attacker)]
        is_special = proj.attack_kind == "Special"

        # Who was hit, and how accurately
        if not is_special:
            target, accuracy = proj.intended_target, 1.0
        elif proj.direct_hit_unit is not None:
            target, accuracy = proj.direct_hit_unit, 1.0
        elif proj.min_distances:
            target, min_dist = min(proj.min_distances.values(), key=lambda pair: pair[1])
            accuracy = compute_aim_accuracy(min_dist)
        else:
            target, accuracy = proj.intended_target, 0.0

        if is_special:
            if accuracy >= 1.0:
                stats["direct"] += 1
            elif accuracy > 0.0:
                stats["graze"] += 1
            else:
                stats["miss"] += 1

        actual_damage = 0
        pop_x, pop_y = target.tree_x, target.tree_y - 74
        if is_special and accuracy <= 0.0:
            # Complete miss: no damage, the target's shield is not used up
            self.logger.log(
                f"MISS! {attacker.name}'s {proj.item_type} missed {target.name} (0 DMG).",
                "info",
            )
            self.add_popup("MISSED!", pop_x, pop_y, COL_TEXT_MUTED)
        else:
            raw = calculate_raw_damage(attacker, target, proj.attack_kind, accuracy)
            raw, is_crit = apply_low_hp_crit(attacker.hp, raw)
            was_shielded = target.shield_active
            actual_damage = target.take_damage(raw)

            stats["damage"] += actual_damage
            stats["max_hit"] = max(stats["max_hit"], actual_damage)
            hit_tag = (
                "DIRECT HIT" if accuracy >= 1.0 else f"GRAZE ({int(accuracy * 100)}%)"
            )
            if not is_special:
                hit_tag = "HIT"
            if is_crit:
                stats["crits"] += 1
                self.add_popup("CRITICAL!", pop_x, pop_y - 22, COL_GOLD)
                hit_tag = f"CRITICAL {hit_tag}"

            if was_shielded:
                self.sound.play("shield")
                self.logger.log(
                    f"{hit_tag}! {target.name}'s shield halved {attacker.name}'s "
                    f"{proj.item_type}: {raw} -> {actual_damage} DMG (HP: {target.hp}/{target.max_hp}).",
                    "shield",
                )
                self.add_popup(f"SHIELD -{actual_damage}", pop_x, pop_y, COL_CYAN_SHIELD)
            else:
                self.sound.play("hit")
                armor_note = " [Iron Skin x0.8]" if raw > actual_damage else ""
                self.logger.log(
                    f"{hit_tag}! {attacker.name}'s {proj.item_type} dealt {actual_damage} DMG"
                    f"{armor_note} to {target.name} (HP: {target.hp}/{target.max_hp}).",
                    "attack",
                )
                dmg_col = (255, 92, 92) if actual_damage > 0 else COL_TEXT_MUTED
                self.add_popup(f"-{actual_damage} HP", pop_x, pop_y, dmg_col)

                # Side effect: Special, damage > 0, not shielded
                if is_special and actual_damage > 0 and target.is_alive:
                    self.logger.log(attacker.special_attack(target), "attack")
                    self.add_popup(
                        f"{attacker.special_effect.upper()}!", pop_x, pop_y - 44, (253, 224, 71)
                    )

        self._award_epx(attacker, target, actual_damage)

        # Eliminations & victory check
        self.player_team.remove_defeated(self.logger)
        defender_team.remove_defeated(self.logger)
        self._clamp_unit_selections()
        if self._check_victory_condition():
            return

        if attacker.is_player:
            self._begin_ai_turn()
        else:
            self._begin_player_turn()

    def _award_epx(self, attacker: MonkeyUnit, target: MonkeyUnit, actual_damage: int) -> None:
        """Attacker EPX = damage dealt; surviving target EPX = DEF (x1.2 / x1 / x1.5)."""
        if actual_damage > 0 and attacker.is_alive:
            old_level = attacker.level
            levels = attacker.gain_epx(actual_damage, self.logger, self.sound)
            self.logger.log(
                f"{attacker.name} gained +{actual_damage} EPX (EPX: {attacker.epx}/{EPX_PER_LEVEL}).",
                "info",
            )
            self.add_popup(
                f"+{actual_damage} EPX", attacker.tree_x, attacker.tree_y - 74, COL_GOLD
            )
            if levels > 0:
                self.add_popup(
                    f"LEVEL UP! Lv{old_level}->Lv{attacker.level}",
                    attacker.tree_x,
                    attacker.tree_y - 96,
                    (255, 232, 96),
                )

        if target.is_alive:
            def_epx = calculate_target_epx(target.defense, actual_damage)
            bonus_label = (
                " (x1.2)" if actual_damage > 10 else (" (x1.5)" if actual_damage <= 0 else "")
            )
            old_level = target.level
            levels = target.gain_epx(def_epx, self.logger, self.sound)
            self.logger.log(
                f"{target.name} gained +{def_epx} EPX{bonus_label} for taking the hit "
                f"(EPX: {target.epx}/{EPX_PER_LEVEL}).",
                "info",
            )
            self.add_popup(
                f"+{def_epx} EPX", target.tree_x, target.tree_y - 96, (167, 243, 208)
            )
            if levels > 0:
                self.add_popup(
                    f"LEVEL UP! Lv{old_level}->Lv{target.level}",
                    target.tree_x,
                    target.tree_y - 118,
                    (255, 232, 96),
                )

    def _check_victory_condition(self) -> bool:
        """Declare the winner as soon as one team has no living units."""
        self.player_team.remove_defeated(self.logger)
        self.ai_team.remove_defeated(self.logger)

        if self.ai_team.has_living_units() and self.player_team.has_living_units():
            return False

        self.state = "GAME_OVER"
        self.winner_is_player = not self.ai_team.has_living_units()
        if self.winner_is_player:
            self.winner_text = "VICTORY! PLAYER SQUAD RULES THE CANOPY!"
            self.sound.play("win")
            self.logger.log(
                f"=== MATCH OVER (Round {self.round_number}): PLAYER TEAM WINS! ===", "victory"
            )
        else:
            self.winner_text = "DEFEAT! THE AI SQUAD CLAIMED THE TREETOPS!"
            self.sound.play("lose")
            self.logger.log(
                f"=== MATCH OVER (Round {self.round_number}): AI TEAM WINS! ===", "defeat"
            )
        for side in ("player", "ai"):
            s = self.match_stats[side]
            self.logger.log(
                f"{side.upper()} stats: damage {s['damage']}, Special direct/graze/miss "
                f"{s['direct']}/{s['graze']}/{s['miss']}, max hit {s['max_hit']}, crits {s['crits']}.",
                "system",
            )
        return True

    # -----------------------------------------------------------------------
    # Frame update
    # -----------------------------------------------------------------------
    def _sync_buttons(self) -> None:
        """Refresh HUD button labels and enabled/disabled states for the active monkey."""
        is_p_turn = self.state == "PLAYER_TURN"
        unit = self.active_player_unit()
        team = self.player_team

        self.btn_climb_up.enabled = is_p_turn and unit is not None and team.can_climb(unit, -1)
        self.btn_climb_down.enabled = is_p_turn and unit is not None and team.can_climb(unit, 1)
        up_cost = unit.climb_cost(-1) if unit is not None else 0
        self.btn_climb_up.sublabel = f"W/Up • {up_cost} STA" if up_cost else "W/Up • free"
        self.btn_climb_down.sublabel = "S/Down • free"
        self.btn_next_ally.enabled = is_p_turn and len(team.units) > 1
        self.btn_next_target.enabled = is_p_turn and len(self.ai_team.units) > 1
        for btn in (self.btn_angle_dec, self.btn_angle_inc, self.btn_power_dec, self.btn_power_inc):
            btn.enabled = is_p_turn

        std_btn = self.action_buttons["Standard"]
        spc_btn = self.action_buttons["Special"]
        def_btn = self.action_buttons["Defend"]
        shields_left = team.shields_remaining
        def_btn.label = f"[3] Defend ({shields_left}/{MAX_SHIELDS_PER_TEAM} shields)"

        if unit is None:
            std_btn.label, std_btn.sublabel = "[1] Standard", "Auto-aim, always hits"
            spc_btn.label, spc_btn.sublabel = "[2] Special", "Aimed throw with a side effect"
            def_btn.sublabel = "Halve next hit & block its effect"
            for btn in self.action_buttons.values():
                btn.enabled = False
                btn.selected = False
            return

        std_btn.label = f"[1] Standard: {unit.standard_name}"
        std_btn.sublabel = (
            f"Auto-aim, always hits • +{unit.standard_bonus} DMG • {unit.standard_cost} STA"
        )
        std_btn.enabled = is_p_turn

        spc_btn.label = f"[2] Special: {unit.special_item}"
        if unit.stunned:
            spc_btn.sublabel = "Stunned: Standard attack only"
        elif unit.special_cooldown > 0:
            turns = unit.special_cooldown
            spc_btn.sublabel = f"Cooldown: ready in {turns} turn{'s' if turns > 1 else ''}"
        elif unit.stamina < unit.special_cost:
            spc_btn.sublabel = f"Needs {unit.special_cost} STA (have {unit.stamina})"
        else:
            spc_btn.sublabel = (
                f"Base {unit.special_base} • {unit.special_cost} STA • {unit.special_effect} • aimed"
            )
        spc_btn.enabled = is_p_turn and unit.can_use_special()

        if unit.stunned:
            def_btn.sublabel = "Stunned: cannot defend"
        elif unit.shield_active:
            def_btn.sublabel = "Shield already up"
        elif shields_left <= 0:
            def_btn.sublabel = "No shields left"
        else:
            def_btn.sublabel = "Halve next hit & block its effect • +15 STA"
        def_btn.enabled = is_p_turn and shields_left > 0 and unit.can_defend()

        std_btn.selected = is_p_turn and self.last_action == "Standard"
        spc_btn.selected = is_p_turn and self.last_action == "Special" and spc_btn.enabled

    def update(self, dt: float) -> None:
        """Advance animations, projectile physics, and AI turn timers."""
        self.anim_time += dt

        for u in self.player_team.units + self.ai_team.units:
            if u.hit_flash_timer > 0.0:
                u.hit_flash_timer = max(0.0, u.hit_flash_timer - dt)

        for ft in self.floating_texts:
            ft.update(dt)
        self.floating_texts = [ft for ft in self.floating_texts if ft.is_alive]

        self._sync_buttons()
        self.btn_mute.label = "Audio: OFF" if self.sound.muted else "Audio: ON"

        diff_themes = {
            "Easy": ((28, 72, 50), (40, 96, 66), COL_EMERALD),
            "Medium": ((74, 62, 26), (98, 82, 34), COL_GOLD),
            "Hard": ((88, 30, 36), (118, 42, 50), COL_RED),
        }
        dbg, dhov, dbdr = diff_themes.get(self.difficulty, diff_themes["Medium"])
        self.btn_hud_difficulty.label = f"AI: {self.difficulty} [D]"
        self.btn_hud_difficulty.bg_color = dbg
        self.btn_hud_difficulty.hover_color = dhov
        self.btn_hud_difficulty.border_color = dbdr

        if self.state == "PROJECTILE" and self.active_projectile is not None:
            proj = self.active_projectile
            if proj.attack_kind == "Standard":
                enemy_units = [proj.intended_target]  # auto-aim never hits anyone else
            else:
                enemy_units = self.ai_team.units if proj.attacker.is_player else self.player_team.units
            proj.update(dt, enemy_units)
            if not proj.active:
                self.active_projectile = None
                self._resolve_projectile_impact(proj)

        elif self.state == "AI_THINK":
            self.ai_think_timer -= dt
            if self.ai_think_timer <= 0.0:
                decision = self.execute_ai_decision()
                if decision not in ("attack", "special"):
                    self._begin_player_turn()

    # -----------------------------------------------------------------------
    # Main loop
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
