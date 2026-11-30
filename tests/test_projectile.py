"""Unit tests for parabolic projectile physics, hit detection, and trajectory preview."""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402
import pytest  # noqa: E402
from canopy_clash import (  # noqa: E402
    ARENA_WIDTH,
    DIRECT_HIT_RADIUS,
    GRAVITY,
    GROUND_Y,
    MAX_LAUNCH_SPEED,
    MonkeyUnit,
    Projectile,
    solve_ballistic_aim,
)


def test_projectile_velocity_gravity_and_trail() -> None:
    """Verify initial velocity decomposition, downward gravity, spin, and trail length cap."""
    attacker = MonkeyUnit("Kong", "Warrior", is_player=True, tree_x=205.0, tree_y=315.0)
    target = MonkeyUnit("AI01", "Tanker", is_player=False, tree_x=725.0, tree_y=315.0)

    proj = Projectile(
        x=227.0,
        y=307.0,
        angle_deg=45.0,
        power_pct=70.0,
        direction_x=1,
        item_type="Durian",
        attacker=attacker,
        intended_target=target,
    )
    expected_speed = 0.70 * MAX_LAUNCH_SPEED
    assert proj.vx == pytest.approx(expected_speed * math.cos(math.radians(45.0)), rel=1e-4)
    assert proj.vy == pytest.approx(-expected_speed * math.sin(math.radians(45.0)), rel=1e-4)

    initial_vy = proj.vy
    proj.update(0.10, [])
    assert proj.x > 227.0
    assert proj.vy == pytest.approx(initial_vy + GRAVITY * 0.10, rel=1e-3)
    assert proj.spin_angle > 0.0

    # Advance many steps against no enemies until ground impact; trail stays <= 28 points
    for _ in range(80):
        if not proj.active:
            break
        proj.update(0.04, [])
        assert len(proj.trail) <= 28
    assert proj.active is False
    assert proj.y >= GROUND_Y or proj.x > ARENA_WIDTH


def test_projectile_direct_hit_and_ballistic_solver() -> None:
    """Verify solve_ballistic_aim produces a trajectory that scores a direct hit on target."""
    attacker = MonkeyUnit("Kong", "Warrior", is_player=True, tree_x=205.0, tree_y=315.0)
    target = MonkeyUnit("AI55", "Warrior", is_player=False, tree_x=725.0, tree_y=285.0)

    launch_x, launch_y = attacker.tree_x + 22.0, attacker.tree_y - 8.0
    angle, power = solve_ballistic_aim(launch_x, launch_y, target.tree_x, target.tree_y)
    assert 15 <= angle <= 75
    assert 35 <= power <= 100

    proj = Projectile(
        x=launch_x,
        y=launch_y,
        angle_deg=angle,
        power_pct=power,
        direction_x=1,
        item_type="Coconut",
        attacker=attacker,
        intended_target=target,
    )

    for _ in range(180):
        if not proj.active:
            break
        proj.update(1.0 / 60.0, [target])

    assert proj.active is False
    assert proj.direct_hit_unit is target
    assert math.hypot(proj.x - target.tree_x, proj.y - target.tree_y) <= DIRECT_HIT_RADIUS


def test_trajectory_preview_points_and_projectile_rendering() -> None:
    """Verify sample_preview_points stays in arena bounds and all 4 item types draw cleanly."""
    pts = Projectile.sample_preview_points(
        start_x=227.0,
        start_y=307.0,
        angle_deg=50.0,
        power_pct=68.0,
        direction_x=1,
        num_dots=24,
        step_dt=0.065,
    )
    assert len(pts) > 5
    for px, py in pts:
        assert 12 <= px <= ARENA_WIDTH - 12
        assert py <= GROUND_Y

    pygame.init()
    surf = pygame.Surface((930, 555))
    a = MonkeyUnit("Kong", "Warrior")
    b = MonkeyUnit("AI99", "Tanker", is_player=False)
    for item in ("Standard", "Trash Can", "Coconut", "Durian"):
        p = Projectile(300.0, 260.0, 45.0, 65.0, 1, item, a, b)
        p.update(0.05, [])
        p.draw(surf)
    pygame.quit()
