"""
Input mixin for CanopyClashGame: routes keyboard and mouse events to the
right handler for the current game state.
"""

from __future__ import annotations

import math
from typing import Tuple

import pygame

from canopy.config import (
    ARENA_HEIGHT,
    ARENA_WIDTH,
    MAX_ANGLE,
    MAX_POWER,
    MIN_ANGLE,
    MIN_POWER,
)
from canopy.ui import setup_card_rects


class InputMixin:
    """Keyboard/mouse event handlers mixed into CanopyClashGame.

    These methods read and change state owned by ``CanopyClashGame``
    (``self.state``, selections, buttons, ...), so this class is not
    meant to be instantiated on its own.
    """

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
        for i in range(count):
            name_rect, prof_rects = setup_card_rects(i, count, ARENA_WIDTH)
            if name_rect.collidepoint(pos):
                self.active_name_slot = i
                return
            for prof, rect in prof_rects.items():
                if rect.collidepoint(pos):
                    self.setup_slots[i].profession = prof
                    self.active_name_slot = None
                    return

        self.active_name_slot = None

    def _handle_player_turn_keydown(self, event: pygame.event.Event) -> None:
        unit = self.active_player_unit()
        if unit is None:
            return
        step = self._aim_step()

        if event.key in (pygame.K_w, pygame.K_UP):
            self.player_climb(-1)
        elif event.key in (pygame.K_s, pygame.K_DOWN):
            self.player_climb(1)
        elif event.key == pygame.K_q:
            self.aim_angle = max(MIN_ANGLE, self.aim_angle - step)
        elif event.key == pygame.K_e:
            self.aim_angle = min(MAX_ANGLE, self.aim_angle + step)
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
            self.player_fire_attack("Special")
        elif event.key == pygame.K_3:
            self.player_use_shield()
        elif event.key in (pygame.K_SPACE, pygame.K_RETURN):
            self.player_fire_attack(self.last_action)

    @staticmethod
    def _aim_step() -> int:
        """Angle/power step: 1, or 5 while Shift is held."""
        return 5 if (pygame.key.get_mods() & pygame.KMOD_SHIFT) else 1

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

        step = self._aim_step()

        if self.btn_climb_up.contains(pos):
            self.player_climb(-1)
        elif self.btn_climb_down.contains(pos):
            self.player_climb(1)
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
        elif self.action_buttons["Defend"].contains(pos):
            self.player_use_shield()
        elif self.action_buttons["Standard"].contains(pos):
            self.player_fire_attack("Standard")
        elif self.action_buttons["Special"].contains(pos):
            self.player_fire_attack("Special")
