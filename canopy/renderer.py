"""
Rendering mixin for CanopyClashGame: every draw()/_draw_*() method that
paints the jungle arena, units, HUD, sidebar, setup screen and game-over modal.
"""

from __future__ import annotations

import math
from typing import List, Tuple

import pygame

from canopy.config import (
    ARENA_HEIGHT,
    ARENA_WIDTH,
    CLIMB_STEP,
    COL_AMBER,
    COL_BG_DARK,
    COL_CYAN_SHIELD,
    COL_EMERALD,
    COL_GOLD,
    COL_PANEL_BG,
    COL_PANEL_BORDER,
    COL_PANEL_CARD,
    COL_RED,
    COL_SIDEBAR_BG,
    COL_STAMINA,
    COL_TEXT_LIGHT,
    COL_TEXT_MUTED,
    EPX_PER_LEVEL,
    GROUND_Y,
    HUD_HEIGHT,
    HUD_Y,
    MAX_ANGLE,
    MAX_CLIMB_STEPS_PER_TURN,
    MAX_POWER,
    MAX_SHIELDS_PER_TEAM,
    MAX_STAMINA,
    MIN_ANGLE,
    MIN_POWER,
    PROFESSION_COLORS,
    PROFESSION_LABELS,
    PROFESSION_PASSIVE_NOTES,
    PROFESSION_RANGES,
    SIDEBAR_WIDTH,
    SIDEBAR_X,
    SPECIAL_ATTACKS,
    STANDARD_ATTACKS,
    TREE_MAX_Y,
    TREE_MIN_Y,
    WINDOW_HEIGHT,
)
from canopy.rules import stamina_spread
from canopy.ui import (
    SETUP_CARD_HEIGHT,
    SETUP_CARD_WIDTH,
    SETUP_CARD_Y,
    UIButton,
    setup_card_rects,
    setup_card_x,
)
from canopy.units import MonkeyUnit, create_monkey
from canopy.physics import Projectile


class RenderMixin:
    """Drawing methods mixed into CanopyClashGame.

    These methods read attributes created in ``CanopyClashGame.__init__``
    (``self.screen``, fonts, teams, buttons, ...), so this class is not
    meant to be instantiated on its own.
    """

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
        """
        Special-throw aim preview during `PLAYER_TURN`: a golden dashed arc up
        to the apex + 0.2 s, plus two faint edge arcs for the largest deviation
        the throw can get (from the stamina left after paying for it).
        """
        if self.state != "PLAYER_TURN":
            return
        attacker = self.active_player_unit()
        if attacker is None:
            return
        launch_x = attacker.tree_x + 22.0
        launch_y = attacker.tree_y - 8.0

        ang_dev, pwr_dev = stamina_spread(attacker.special_release_stamina())
        edges = (
            (self.aim_angle - ang_dev, self.aim_power * (1.0 - pwr_dev / 100.0)),
            (self.aim_angle + ang_dev, self.aim_power * (1.0 + pwr_dev / 100.0)),
        )
        overlay = pygame.Surface((ARENA_WIDTH, ARENA_HEIGHT), pygame.SRCALPHA)
        for edge_angle, edge_power in edges:
            pts = Projectile.sample_preview_arc(
                launch_x, launch_y, edge_angle, edge_power, direction_x=1
            )
            if len(pts) >= 2:
                pygame.draw.lines(overlay, (255, 236, 160, 70), False, pts, 2)
        self.screen.blit(overlay, (0, 0))

        pts = Projectile.sample_preview_arc(
            launch_x, launch_y, self.aim_angle, self.aim_power, direction_x=1, step_dt=0.025
        )
        for idx in range(0, len(pts) - 1, 2):  # every other segment -> dashed line
            pygame.draw.line(self.screen, (255, 214, 46), pts[idx], pts[idx + 1], 3)
        if pts:
            pygame.draw.circle(self.screen, (255, 250, 200), (int(pts[-1][0]), int(pts[-1][1])), 3)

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
        show_hud: bool = True,
    ) -> None:
        """Render an illustrated monkey, profession headband, shield dome, stat bars and status icons."""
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
        for ex in (-12, 12):
            pygame.draw.circle(self.screen, fur_dark, (cx + int(ex * scale), head_y), int(6 * scale))
            pygame.draw.circle(self.screen, skin_tan, (cx + int(ex * scale), head_y), int(3 * scale))
        pygame.draw.circle(self.screen, fur_mid, (cx, head_y), int(13 * scale))

        # Face muzzle & eyes
        pygame.draw.ellipse(
            self.screen,
            skin_tan,
            (cx - int(9 * scale), head_y - int(2 * scale), int(18 * scale), int(13 * scale)),
        )
        eye_x1 = cx + facing * int(2 * scale) - int(3 * scale)
        eye_x2 = cx + facing * int(2 * scale) + int(4 * scale)
        pygame.draw.circle(self.screen, (24, 18, 14), (eye_x1, head_y - 2), 2)
        pygame.draw.circle(self.screen, (24, 18, 14), (eye_x2, head_y - 2), 2)
        pygame.draw.arc(
            self.screen, (72, 42, 28), (cx - 4, head_y + 2, 8, 5), math.pi, 2 * math.pi, 2
        )

        # Profession-coloured headband with trailing ribbons
        band_col = PROFESSION_COLORS.get(unit.profession, COL_TEXT_LIGHT)
        pygame.draw.rect(
            self.screen,
            band_col,
            (cx - int(13 * scale), head_y - int(11 * scale), int(26 * scale), int(5 * scale)),
            border_radius=2,
        )
        rx = cx - facing * int(13 * scale)
        ry = head_y - int(9 * scale)
        flutter = int(3 * math.sin(self.anim_time * 6.0 + cx))
        pygame.draw.line(self.screen, band_col, (rx, ry), (rx - facing * 10, ry - 4 + flutter), 3)
        pygame.draw.line(self.screen, band_col, (rx, ry), (rx - facing * 9, ry + 4 + flutter), 3)

        # Translucent cyan shield dome
        if unit.shield_active:
            dome_r = 36
            dome_surf = pygame.Surface((dome_r * 2 + 8, dome_r * 2 + 8), pygame.SRCALPHA)
            shimmer = int(20 * math.sin(self.anim_time * 6.0))
            pygame.draw.circle(
                dome_surf, (56, 226, 255, 68 + shimmer), (dome_r + 4, dome_r + 4), dome_r
            )
            pygame.draw.circle(
                dome_surf, (165, 248, 255, 215), (dome_r + 4, dome_r + 4), dome_r, 3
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

        if not show_hud:
            return

        # Overhead unit HUD: level, name, HP bar, EPX strip, stamina strip
        hud_w = 88
        hud_x = cx - hud_w // 2
        hud_y = cy - 60

        plate = pygame.Surface((hud_w + 6, 36), pygame.SRCALPHA)
        pygame.draw.rect(plate, (12, 20, 18, 190), (0, 0, hud_w + 6, 36), border_radius=5)
        self.screen.blit(plate, (hud_x - 3, hud_y - 2))

        prof_tag = {"TrashCan": "T", "Coconut": "C", "Durian": "D"}.get(unit.profession, "?")
        lbl = self.font_tiny.render(f"Lv{unit.level} {unit.name[:7]} [{prof_tag}]", True, band_col)
        self.screen.blit(lbl, (cx - lbl.get_width() // 2, hud_y - 1))

        hp_ratio = max(0.0, min(1.0, unit.hp / max(1, unit.max_hp)))
        hp_col = (
            COL_EMERALD if hp_ratio > 0.5 else (COL_AMBER if hp_ratio > 0.25 else COL_RED)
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

        bars = (
            (unit.epx / EPX_PER_LEVEL, COL_GOLD, hud_y + 23),
            (unit.stamina / MAX_STAMINA, COL_STAMINA, hud_y + 28),
        )
        for ratio, colour, bar_y in bars:
            ratio = max(0.0, min(1.0, ratio))
            pygame.draw.rect(self.screen, (32, 30, 48), (hud_x, bar_y, hud_w, 3), border_radius=1)
            if ratio > 0:
                pygame.draw.rect(
                    self.screen, colour, (hud_x, bar_y, max(2, int(hud_w * ratio)), 3), border_radius=1
                )

        # Status icons with turns left, stacked beside the plate
        icon_x = hud_x + hud_w + 6
        for idx, (effect, turns) in enumerate(unit.status_effects()):
            self._draw_status_icon(effect, turns, icon_x, hud_y + idx * 15)

    def _draw_status_icon(self, effect: str, turns: int, x: int, y: int) -> None:
        """Draw one status icon (blood drop / stars / slide arrow) and its turns left."""
        if effect == "Bleed":
            colour = (239, 68, 68)
            pygame.draw.circle(self.screen, colour, (x + 5, y + 8), 4)
            pygame.draw.polygon(self.screen, colour, [(x + 1, y + 7), (x + 9, y + 7), (x + 5, y)])
        elif effect == "Stun":
            colour = (253, 224, 71)
            star = []
            for i in range(10):
                r = 6 if i % 2 == 0 else 2.5
                a = -math.pi / 2 + i * math.pi / 5 + self.anim_time * 2.0
                star.append((x + 5 + r * math.cos(a), y + 6 + r * math.sin(a)))
            pygame.draw.polygon(self.screen, colour, star)
        else:  # Slide
            colour = (217, 140, 72)
            pygame.draw.line(self.screen, colour, (x + 5, y), (x + 5, y + 8), 3)
            pygame.draw.polygon(self.screen, colour, [(x, y + 7), (x + 10, y + 7), (x + 5, y + 12)])
        num = self.font_tiny.render(str(turns), True, colour)
        self.screen.blit(num, (x + 12, y))

    def _draw_top_arena_banner(self, mouse_pos: Tuple[int, int]) -> None:
        """Render top turn status banner and clickable AI Difficulty HUD selector."""
        banner_rect = pygame.Rect(16, 10, 742, 38)
        banner_surf = pygame.Surface((banner_rect.width, banner_rect.height), pygame.SRCALPHA)
        pygame.draw.rect(
            banner_surf, (14, 24, 22, 208), (0, 0, banner_rect.width, banner_rect.height), border_radius=8
        )
        self.screen.blit(banner_surf, banner_rect.topleft)

        if self.state == "PLAYER_TURN":
            unit = self.active_player_unit()
            if unit is not None:
                status = (
                    f"ROUND {self.round_number} • YOUR TURN — {unit.name} ({unit.label})  |  "
                    f"STA {unit.stamina}  |  Height +{unit.attack_height_bonus()}  |  "
                    f"Climbs left {self.player_team.climbs_left}"
                )
                if unit.stunned:
                    status += "  |  STUNNED"
            else:
                status = f"ROUND {self.round_number} • YOUR TURN"
            border_c = COL_EMERALD
        elif self.state == "PROJECTILE":
            status = f"ROUND {self.round_number} • PROJECTILE IN FLIGHT — Controls Locked"
            border_c = COL_AMBER
        elif self.state == "AI_THINK":
            status = f"ROUND {self.round_number} • {self.difficulty.upper()} AI THINKING..."
            border_c = COL_RED
        else:
            status = self.winner_text
            border_c = COL_GOLD

        pygame.draw.rect(self.screen, border_c, banner_rect, 2, border_radius=8)
        font = self.font_body
        txt = font.render(status, True, COL_TEXT_LIGHT)
        if txt.get_width() > banner_rect.width - 16:
            txt = self.font_small.render(status, True, COL_TEXT_LIGHT)
        self.screen.blit(
            txt,
            (
                banner_rect.centerx - txt.get_width() // 2,
                banner_rect.centery - txt.get_height() // 2,
            ),
        )
        self.btn_hud_difficulty.draw(self.screen, self.font_small, None, mouse_pos)

    def _draw_bottom_hud(self, mouse_pos: Tuple[int, int]) -> None:
        """Render the 3-card player HUD: climb & unit, Special aim, and actions."""
        pygame.draw.rect(self.screen, COL_PANEL_BG, (0, HUD_Y, ARENA_WIDTH, HUD_HEIGHT))
        pygame.draw.line(self.screen, COL_PANEL_BORDER, (0, HUD_Y), (ARENA_WIDTH, HUD_Y), 2)

        c1 = pygame.Rect(12, HUD_Y + 10, 240, HUD_HEIGHT - 20)
        c2 = pygame.Rect(262, HUD_Y + 10, 276, HUD_HEIGHT - 20)
        c3 = pygame.Rect(548, HUD_Y + 10, 370, HUD_HEIGHT - 20)
        for card in (c1, c2, c3):
            pygame.draw.rect(self.screen, COL_PANEL_CARD, card, border_radius=9)
            pygame.draw.rect(self.screen, COL_PANEL_BORDER, card, 1, border_radius=9)

        unit = self.active_player_unit()
        target = self.selected_ai_target()

        # --- Card 1: climbing & active monkey ---
        t1 = self.font_body.render(
            f"1. CLIMB ({self.player_team.climbs_left}/{MAX_CLIMB_STEPS_PER_TURN} left) & UNIT",
            True,
            COL_GOLD,
        )
        self.screen.blit(t1, (c1.x + 12, c1.y + 6))
        if unit is not None:
            stat_line = (
                f"{unit.name[:8]} Lv{unit.level} • ATK {unit.effective_atk} "
                f"DEF {unit.defense} • EPX {unit.epx}"
            )
            s_surf = self.font_tiny.render(stat_line, True, COL_TEXT_LIGHT)
            self.screen.blit(s_surf, (c1.x + 12, c1.y + 30))

            elev_pct = (TREE_MAX_Y - unit.tree_y) / max(1.0, TREE_MAX_Y - TREE_MIN_Y)
            passive = unit.passive_height_bonus()
            height_txt = f"Height Bonus +{unit.height_bonus()}" + (
                f" (+{passive} High Ground)" if passive else ""
            )
            bars = (
                (HUD_Y + 106, elev_pct, COL_EMERALD, height_txt),
                (HUD_Y + 128, unit.stamina / MAX_STAMINA, COL_STAMINA, f"Stamina {unit.stamina}/{MAX_STAMINA}"),
            )
            for bar_y, ratio, colour, text in bars:
                pygame.draw.rect(self.screen, (18, 28, 26), (24, bar_y, 216, 16), border_radius=4)
                pygame.draw.rect(
                    self.screen,
                    colour,
                    (24, bar_y, max(6, int(216 * max(0.0, min(1.0, ratio)))), 16),
                    border_radius=4,
                )
                label = self.font_tiny.render(text, True, COL_TEXT_LIGHT)
                self.screen.blit(label, (132 - label.get_width() // 2, bar_y + 1))

        for btn in (self.btn_climb_up, self.btn_climb_down, self.btn_next_ally, self.btn_next_target):
            btn.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)

        # --- Card 2: Special aim ---
        t2 = self.font_body.render("2. AIM YOUR SPECIAL", True, COL_GOLD)
        self.screen.blit(t2, (c2.x + 12, c2.y + 6))
        if unit is not None and target is not None:
            hint = self.font_small.render(
                f"Target: {target.name} (HP {target.hp} | DEF {target.defense})",
                True,
                COL_TEXT_MUTED,
            )
            self.screen.blit(hint, (c2.x + 12, c2.y + 28))

        ang_lbl = self.font_small.render(f"Angle: {self.aim_angle} deg (15-75)", True, COL_TEXT_LIGHT)
        self.screen.blit(ang_lbl, (324, HUD_Y + 54))
        ang_ratio = (self.aim_angle - MIN_ANGLE) / (MAX_ANGLE - MIN_ANGLE)
        pygame.draw.rect(self.screen, (18, 28, 26), (324, HUD_Y + 78, 152, 16), border_radius=4)
        pygame.draw.rect(
            self.screen, COL_GOLD, (324, HUD_Y + 78, max(6, int(152 * ang_ratio)), 16), border_radius=4
        )

        pwr_lbl = self.font_small.render(f"Power: {self.aim_power}% (35-100%)", True, COL_TEXT_LIGHT)
        self.screen.blit(pwr_lbl, (324, HUD_Y + 116))
        pwr_ratio = (self.aim_power - MIN_POWER) / (MAX_POWER - MIN_POWER)
        pygame.draw.rect(self.screen, (18, 28, 26), (324, HUD_Y + 140, 152, 16), border_radius=4)
        pygame.draw.rect(
            self.screen, COL_AMBER, (324, HUD_Y + 140, max(6, int(152 * pwr_ratio)), 16), border_radius=4
        )

        if unit is not None:
            ang_dev, pwr_dev = stamina_spread(unit.special_release_stamina())
            tip = f"Spread +/-{ang_dev:.1f} deg, +/-{pwr_dev:.1f}% • Shift: 5x"
        else:
            tip = "Shift: 5x step • Space: repeat last attack"
        tip_lbl = self.font_tiny.render(tip, True, COL_TEXT_MUTED)
        self.screen.blit(tip_lbl, (c2.centerx - tip_lbl.get_width() // 2, HUD_Y + 174))

        for btn in (self.btn_angle_dec, self.btn_angle_inc, self.btn_power_dec, self.btn_power_inc):
            btn.draw(self.screen, self.font_small, None, mouse_pos)

        # --- Card 3: actions ---
        t3 = self.font_body.render("3. ACTION (ends your turn)", True, COL_GOLD)
        self.screen.blit(t3, (c3.x + 14, c3.y + 6))
        for btn in self.action_buttons.values():
            btn.draw(self.screen, self.font_small, self.font_tiny, mouse_pos)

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
                "Shields: 3 per team • Level up every 100 EPX", True, COL_CYAN_SHIELD
            )
            self.screen.blit(s1, (summary_rect.x + 10, summary_rect.y + 10))
            self.screen.blit(s2, (summary_rect.x + 10, summary_rect.y + 31))
            self.screen.blit(s3, (summary_rect.x + 10, summary_rect.y + 49))
        else:
            p_alive = len(self.player_team.living_units())
            a_alive = len(self.ai_team.living_units())
            s1 = self.font_small.render(
                f"Player Alive: {p_alive}  |  Shields: {self.player_team.shields_remaining}/{MAX_SHIELDS_PER_TEAM}",
                True,
                COL_EMERALD,
            )
            s2 = self.font_small.render(
                f"AI ({self.difficulty}): {a_alive}  |  Shields: {self.ai_team.shields_remaining}/{MAX_SHIELDS_PER_TEAM}",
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

        title = self.font_title.render("CANOPY CLASH: TREE-CLIMBING MONKEY BATTLE", True, COL_GOLD)
        sub = self.font_body.render(
            "CS5001 Turn-Based Battle Game — Configure Mode, Monkey Names & Professions",
            True,
            COL_TEXT_LIGHT,
        )
        self.screen.blit(title, (ARENA_WIDTH // 2 - title.get_width() // 2, 34))
        self.screen.blit(sub, (ARENA_WIDTH // 2 - sub.get_width() // 2, 76))

        # Mode & AI difficulty toggle row
        m_lbl = self.font_tiny.render("BATTLE MODE:", True, COL_TEXT_MUTED)
        d_lbl = self.font_tiny.render("AI DIFFICULTY (or press 'D'):", True, COL_TEXT_MUTED)
        self.screen.blit(m_lbl, (56, 101))
        self.screen.blit(d_lbl, (456, 101))
        pygame.draw.line(self.screen, COL_PANEL_BORDER, (432, 106), (432, 164), 1)

        self.btn_mode_1v1.selected = self.mode == "1v1"
        self.btn_mode_3v3.selected = self.mode == "3v3"
        self.btn_mode_1v1.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)
        self.btn_mode_3v3.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)
        for diff_level, diff_btn in self.difficulty_buttons.items():
            diff_btn.selected = self.difficulty == diff_level
            diff_btn.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)

        # One customisation card per player monkey
        count = 1 if self.mode == "1v1" else 3
        for i in range(count):
            slot = self.setup_slots[i]
            cx = setup_card_x(i, count, ARENA_WIDTH)
            card_rect = pygame.Rect(cx, SETUP_CARD_Y, SETUP_CARD_WIDTH, SETUP_CARD_HEIGHT)
            pygame.draw.rect(self.screen, COL_PANEL_CARD, card_rect, border_radius=12)
            border_c = COL_GOLD if self.active_name_slot == i else COL_PANEL_BORDER
            pygame.draw.rect(self.screen, border_c, card_rect, 2, border_radius=12)

            hdr = self.font_body.render(f"PLAYER MONKEY #{i + 1}", True, COL_GOLD)
            self.screen.blit(hdr, (card_rect.centerx - hdr.get_width() // 2, SETUP_CARD_Y + 14))

            # Mini monkey preview with the profession headband
            pygame.draw.rect(
                self.screen,
                (88, 54, 32),
                (card_rect.centerx - 9, SETUP_CARD_Y + 52, 18, 86),
                border_radius=4,
            )
            preview = create_monkey(
                slot.name or f"Monkey{i + 1}",
                slot.profession,
                tree_x=card_rect.centerx,
                tree_y=SETUP_CARD_Y + 102,
            )
            self._draw_single_monkey(preview, False, False, show_hud=False)
            prof_title = self.font_small.render(
                PROFESSION_LABELS[slot.profession], True, PROFESSION_COLORS[slot.profession]
            )
            self.screen.blit(
                prof_title, (card_rect.centerx - prof_title.get_width() // 2, SETUP_CARD_Y + 128)
            )

            # Name input box
            name_rect, prof_rects = setup_card_rects(i, count, ARENA_WIDTH)
            n_lbl = self.font_tiny.render("Custom Name (click & type):", True, COL_TEXT_MUTED)
            self.screen.blit(n_lbl, (cx + 18, 336))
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

            # Profession buttons (Trash Can / Coconut / Durian)
            p_lbl = self.font_tiny.render("Select Profession:", True, COL_TEXT_MUTED)
            self.screen.blit(p_lbl, (cx + 18, 405))
            for prof, rect in prof_rects.items():
                atk_lo, atk_hi = PROFESSION_RANGES[prof]["atk"]
                def_lo, def_hi = PROFESSION_RANGES[prof]["def"]
                base = PROFESSION_COLORS[prof]
                UIButton(
                    rect,
                    {"TrashCan": "Trash Can", "Coconut": "Coconut", "Durian": "Durian"}[prof],
                    f"A{atk_lo}-{atk_hi} D{def_lo}-{def_hi}",
                    bg_color=(base[0] // 3, base[1] // 3, base[2] // 3),
                    hover_color=(base[0] // 2, base[1] // 2, base[2] // 2),
                    selected=(slot.profession == prof),
                ).draw(self.screen, self.font_small, self.font_tiny, mouse_pos)

            special = SPECIAL_ATTACKS[slot.profession]
            notes = (
                PROFESSION_PASSIVE_NOTES[slot.profession],
                f"Special: {special['item']} ({special['effect']}) • "
                f"Std: {STANDARD_ATTACKS[slot.profession]['name']}",
            )
            for row, note in enumerate(notes):
                surf = self.font_tiny.render(note, True, COL_TEXT_MUTED)
                self.screen.blit(surf, (card_rect.centerx - surf.get_width() // 2, 480 + row * 16))

        # Rules banner
        info_rect = pygame.Rect(28, 542, ARENA_WIDTH - 56, 88)
        pygame.draw.rect(self.screen, (20, 34, 31), info_rect, border_radius=9)
        pygame.draw.rect(self.screen, COL_PANEL_BORDER, info_rect, 1, border_radius=9)
        lines = [
            "* One action per turn: [1] Standard (auto-aim, always hits) | [2] Special (aim it, cooldown,"
            " side effect) | [3] Defend (halve next hit).",
            "* Stamina: +15 each turn. Climb up 5/step, max 2 steps per turn. Lower stamina = wider"
            " Special spread. You start at 70, the AI at 100.",
            "* EPX & Level: attacker EPX = damage; target EPX = DEF (x1.2 if >10, x1.5 if 0)."
            " 100 EPX -> Level up: +2 ATK, +1 DEF.",
        ]
        for idx, line in enumerate(lines):
            ls = self.font_tiny.render(line, True, COL_TEXT_LIGHT)
            if ls.get_width() > info_rect.width - 20:
                ls = pygame.transform.smoothscale(
                    ls, (info_rect.width - 20, ls.get_height())
                )
            self.screen.blit(ls, (info_rect.x + 10, info_rect.y + 13 + idx * 23))

        self.btn_start_battle.draw(self.screen, self.font_h2, self.font_small, mouse_pos)

    def _draw_game_over_modal(self, mouse_pos: Tuple[int, int]) -> None:
        """Render the Victory / Defeat modal with the match statistics."""
        shade = pygame.Surface((ARENA_WIDTH, ARENA_HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(shade, (8, 14, 13, 178), (0, 0, ARENA_WIDTH, ARENA_HEIGHT))
        self.screen.blit(shade, (0, 0))

        modal = pygame.Rect(175, 70, 580, 430)
        pygame.draw.rect(self.screen, COL_PANEL_CARD, modal, border_radius=14)
        accent = COL_GOLD if self.winner_is_player else COL_RED
        pygame.draw.rect(self.screen, accent, modal, 3, border_radius=14)

        headline = "VICTORY!" if self.winner_is_player else "DEFEAT!"
        h_surf = self.font_title.render(headline, True, accent)
        self.screen.blit(h_surf, (modal.centerx - h_surf.get_width() // 2, modal.y + 18))
        sub = self.font_body.render(self.winner_text, True, COL_TEXT_LIGHT)
        self.screen.blit(sub, (modal.centerx - sub.get_width() // 2, modal.y + 62))
        r_surf = self.font_regular.render(
            f"{self.round_number} Round{'s' if self.round_number != 1 else ''} • "
            f"Mode: {self.mode.upper()} • AI: {self.difficulty}",
            True,
            COL_TEXT_MUTED,
        )
        self.screen.blit(r_surf, (modal.centerx - r_surf.get_width() // 2, modal.y + 88))

        # Statistics table: label | Player | AI
        p_stats, a_stats = self.match_stats["player"], self.match_stats["ai"]
        rows = [
            ("Total damage", str(p_stats["damage"]), str(a_stats["damage"])),
            (
                "Special hit rate",
                self._format_hit_rate(p_stats),
                self._format_hit_rate(a_stats),
            ),
            (
                "Direct / graze / miss",
                f"{p_stats['direct']} / {p_stats['graze']} / {p_stats['miss']}",
                f"{a_stats['direct']} / {a_stats['graze']} / {a_stats['miss']}",
            ),
            ("Max single hit", str(p_stats["max_hit"]), str(a_stats["max_hit"])),
            ("Critical hits", str(p_stats["crits"]), str(a_stats["crits"])),
        ]
        col_x = (modal.x + 40, modal.x + 300, modal.x + 450)
        table_y = modal.y + 120
        for x, text, colour in (
            (col_x[1], "PLAYER", COL_EMERALD),
            (col_x[2], "AI", (252, 129, 129)),
        ):
            hdr = self.font_small.render(text, True, colour)
            self.screen.blit(hdr, (x, table_y))
        pygame.draw.line(
            self.screen, COL_PANEL_BORDER, (modal.x + 30, table_y + 20), (modal.right - 30, table_y + 20)
        )
        for idx, (label, p_val, a_val) in enumerate(rows):
            y = table_y + 28 + idx * 24
            for x, text, colour in (
                (col_x[0], label, COL_TEXT_MUTED),
                (col_x[1], p_val, COL_TEXT_LIGHT),
                (col_x[2], a_val, COL_TEXT_LIGHT),
            ):
                self.screen.blit(self.font_regular.render(text, True, colour), (x, y))

        survivors = (
            self.player_team.living_units() if self.winner_is_player else self.ai_team.living_units()
        )
        surv_names = ", ".join(f"{u.name} (Lv{u.level}, {u.hp} HP)" for u in survivors)
        s_surf = self.font_small.render(f"Survivors: {surv_names or 'None'}", True, COL_EMERALD)
        self.screen.blit(s_surf, (modal.centerx - s_surf.get_width() // 2, modal.y + 278))
        log_note = self.font_tiny.render(
            "Full timestamped battle history saved to battle_event_log.txt", True, COL_TEXT_MUTED
        )
        self.screen.blit(log_note, (modal.centerx - log_note.get_width() // 2, modal.y + 304))

        self.btn_play_again.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)
        self.btn_rematch.draw(self.screen, self.font_body, self.font_tiny, mouse_pos)

    @staticmethod
    def _format_hit_rate(stats: dict) -> str:
        """Share of Special throws that hit (direct or graze), e.g. '67% (4/6)'."""
        thrown = stats["direct"] + stats["graze"] + stats["miss"]
        if thrown == 0:
            return "— (0 thrown)"
        hits = stats["direct"] + stats["graze"]
        return f"{round(100 * hits / thrown)}% ({hits}/{thrown})"
