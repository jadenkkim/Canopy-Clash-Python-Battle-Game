"""Unit tests for parabolic projectile physics, hit detection, and the aim preview arc."""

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
    PREVIEW_EXTRA_TIME,
    Projectile,
    create_monkey,
    launch_velocity,
    solve_ballistic_aim,
)


def test_projectile_velocity_gravity_and_trail() -> None:
    """Initial velocity decomposition, downward gravity, spin, and trail length cap."""
    attacker = create_monkey("Kong", "Durian", is_player=True, tree_x=205.0, tree_y=315.0)
    target = create_monkey("AI01", "TrashCan", is_player=False, tree_x=725.0, tree_y=315.0)
    proj = Projectile(227.0, 307.0, 45.0, 70.0, 1, "Durian", attacker, target)
    expected_speed = 0.70 * MAX_LAUNCH_SPEED
    assert proj.vx == pytest.approx(expected_speed * math.cos(math.radians(45.0)), rel=1e-4)
    assert proj.vy == pytest.approx(-expected_speed * math.sin(math.radians(45.0)), rel=1e-4)
    assert proj.attack_kind == "Special"

    initial_vy = proj.vy
    proj.update(0.10, [])
    assert proj.x > 227.0
    assert proj.vy == pytest.approx(initial_vy + GRAVITY * 0.10, rel=1e-3)
    assert proj.spin_angle > 0.0

    for _ in range(80):
        if not proj.active:
            break
        proj.update(0.04, [])
        assert len(proj.trail) <= 28
    assert proj.active is False
    assert proj.y >= GROUND_Y or proj.x > ARENA_WIDTH


def test_projectile_direct_hit_and_ballistic_solver() -> None:
    """solve_ballistic_aim produces a trajectory that scores a direct hit on the target."""
    attacker = create_monkey("Kong", "Coconut", is_player=True, tree_x=205.0, tree_y=315.0)
    target = create_monkey("AI55", "Durian", is_player=False, tree_x=725.0, tree_y=285.0)
    launch_x, launch_y = attacker.tree_x + 22.0, attacker.tree_y - 8.0
    angle, power = solve_ballistic_aim(launch_x, launch_y, target.tree_x, target.tree_y)
    assert 15 <= angle <= 75 and 35 <= power <= 100

    proj = Projectile(
        launch_x, launch_y, angle, power, 1, "Coconut Shell", attacker, target, attack_kind="Standard"
    )
    for _ in range(180):
        if not proj.active:
            break
        proj.update(1.0 / 60.0, [target])
    assert proj.direct_hit_unit is target
    assert math.hypot(proj.x - target.tree_x, proj.y - target.tree_y) <= DIRECT_HIT_RADIUS


def test_preview_arc_stops_at_apex_plus_extra_time() -> None:
    """The preview line runs from the launch point to the apex + 0.2 s."""
    vx, vy = launch_velocity(50.0, 68.0, 1)
    t_end = -vy / GRAVITY + PREVIEW_EXTRA_TIME
    pts = Projectile.sample_preview_arc(227.0, 307.0, 50.0, 68.0, 1)
    assert pts[0] == (227.0, 307.0)
    end_x, end_y = pts[-1]
    assert end_x == pytest.approx(227.0 + vx * t_end, abs=1e-6)
    assert end_y == pytest.approx(307.0 + vy * t_end + 0.5 * GRAVITY * t_end**2, abs=1e-6)
    apex_y = min(y for _, y in pts)
    assert end_y > apex_y  # it continues a little past the top of the arc

    dots = Projectile.sample_preview_points(227.0, 307.0, 50.0, 68.0, 1, num_dots=24)
    assert len(dots) > 5
    for px, py in dots:
        assert 12 <= px <= ARENA_WIDTH - 12 and py <= GROUND_Y


def test_every_throwable_draws() -> None:
    """All Standard and Special throwables render without errors."""
    pygame.init()
    surf = pygame.Surface((930, 555))
    a = create_monkey("Kong", "Durian")
    b = create_monkey("AI99", "TrashCan", is_player=False)
    for item in ("Bottle Cap", "Coconut Shell", "Durian Branch", "Trash Can", "Coconut", "Durian"):
        p = Projectile(300.0, 260.0, 45.0, 65.0, 1, item, a, b)
        p.update(0.05, [])
        p.draw(surf)
    pygame.quit()
