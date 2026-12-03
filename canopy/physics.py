"""
Projectile physics: the analytical ballistic aim solver and the in-flight
Projectile entity (integration, hit detection, drawing).
"""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

import pygame

from canopy.config import (
    ARENA_WIDTH,
    DIRECT_HIT_RADIUS,
    GRAVITY,
    GROUND_Y,
    MAX_ANGLE,
    MAX_LAUNCH_SPEED,
    MAX_POWER,
    MIN_ANGLE,
    MIN_POWER,
    PREVIEW_EXTRA_TIME,
)
from canopy.units import MonkeyUnit


def solve_ballistic_aim(
    start_x: float,
    start_y: float,
    target_x: float,
    target_y: float,
    preferred_angle: Optional[float] = None,
) -> Tuple[int, int]:
    """
    Compute (angle_deg, power_pct) within allowed bounds to arc a projectile
    from (start_x, start_y) onto (target_x, target_y).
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
        denom = 2.0 * cos_a * cos_a * (dy + dx * math.tan(rad))
        if denom <= 10.0:
            continue
        speed = math.sqrt((GRAVITY * dx * dx) / denom)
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
        return solve_ballistic_aim(start_x, start_y, target_x, target_y, None)

    return best_pair


def launch_velocity(angle_deg: float, power_pct: float, direction_x: int) -> Tuple[float, float]:
    """Initial (vx, vy) for a throw: speed = power% x 780 px/s, angle clamped to 15-75 deg."""
    speed = (max(MIN_POWER, min(MAX_POWER, power_pct)) / 100.0) * MAX_LAUNCH_SPEED
    rad = math.radians(max(MIN_ANGLE, min(MAX_ANGLE, angle_deg)))
    return float(direction_x) * speed * math.cos(rad), -speed * math.sin(rad)


class Projectile:
    """
    Simulates 2D parabolic projectile physics (`x`, `y`, `vx`, `vy`, gravity,
    spin angle, motion trail) for every Standard and Special throwable.

    `attack_kind` is "Standard" (auto-aimed, always hits its intended target)
    or "Special" (manually aimed, accuracy from the closest approach).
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
        attack_kind: str = "Special",
    ) -> None:
        self.x: float = float(x)
        self.y: float = float(y)
        self.vx, self.vy = launch_velocity(angle_deg, power_pct, direction_x)
        self.gravity: float = gravity
        self.attack_kind: str = attack_kind
        self.angle_deg: float = float(angle_deg)
        self.power_pct: float = float(power_pct)
        self.spin_angle: float = 0.0
        self.spin_speed: float = float(direction_x) * (
            460.0 if item_type in ("Durian", "Durian Branch") else 340.0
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
    ) -> List[Tuple[float, float]]:
        """Generate evenly timed `(x, y)` points along a throw's path (stops at the arena edge)."""
        vx, vy = launch_velocity(angle_deg, power_pct, direction_x)

        points: List[Tuple[float, float]] = []
        px, py = start_x, start_y
        for i in range(1, num_dots + 1):
            t = i * step_dt
            x = px + vx * t
            y = py + vy * t + 0.5 * GRAVITY * t * t
            if x < 12 or x > ARENA_WIDTH - 12 or y > GROUND_Y:
                break
            points.append((x, y))
        return points

    @staticmethod
    def sample_preview_arc(
        start_x: float,
        start_y: float,
        angle_deg: float,
        power_pct: float,
        direction_x: int,
        extra_time: float = PREVIEW_EXTRA_TIME,
        step_dt: float = 0.04,
    ) -> List[Tuple[float, float]]:
        """
        Points for the aim preview: from the launch point until the apex plus
        `extra_time` seconds (0.2 s), so the line shows the shape of the throw
        without revealing exactly where it lands.
        """
        vx, vy = launch_velocity(angle_deg, power_pct, direction_x)
        t_end = max(0.0, -vy / GRAVITY) + extra_time
        points: List[Tuple[float, float]] = [(start_x, start_y)]
        steps = max(1, int(math.ceil(t_end / step_dt)))
        for i in range(1, steps + 1):
            t = min(t_end, i * step_dt)
            x = start_x + vx * t
            y = start_y + vy * t + 0.5 * GRAVITY * t * t
            if x < 0 or x > ARENA_WIDTH or y > GROUND_Y:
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
                if self.item_type in ("Durian", "Durian Branch")
                else (255, 220, 120, alpha)
            )
            pygame.draw.circle(trail_surf, trail_col, (radius + 1, radius + 1), radius)
            surface.blit(trail_surf, (int(tx) - radius - 1, int(ty) - radius - 1))

        cx, cy = int(self.x), int(self.y)
        rad = math.radians(self.spin_angle)

        if self.item_type == "Bottle Cap":
            # Crimped metal bottle cap
            pygame.draw.circle(surface, (203, 213, 225), (cx, cy), 8)
            pygame.draw.circle(surface, (100, 116, 139), (cx, cy), 8, 2)
            for i in range(8):
                a = rad + i * math.pi / 4
                pygame.draw.circle(
                    surface,
                    (148, 163, 184),
                    (cx + int(8 * math.cos(a)), cy + int(8 * math.sin(a))),
                    2,
                )

        elif self.item_type == "Coconut Shell":
            # Half coconut shell, rotating
            pts_shell = [
                (cx + 10 * math.cos(rad + math.pi * i / 8), cy + 10 * math.sin(rad + math.pi * i / 8))
                for i in range(9)
            ]
            pygame.draw.polygon(surface, (101, 62, 33), pts_shell)
            pygame.draw.polygon(surface, (238, 232, 213), pts_shell, 2)

        elif self.item_type == "Durian Branch":
            # Thorny green branch
            ex, ey = 12 * math.cos(rad), 12 * math.sin(rad)
            pygame.draw.line(surface, (86, 112, 34), (cx - ex, cy - ey), (cx + ex, cy + ey), 4)
            for f in (-0.5, 0.0, 0.5):
                bx, by = cx + ex * f, cy + ey * f
                pygame.draw.line(
                    surface, (154, 178, 46), (bx, by), (bx - ey * 0.4, by + ex * 0.4), 2
                )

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
