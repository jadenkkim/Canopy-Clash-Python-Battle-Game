"""Unit tests for AI difficulty scaling, smart climbing, targeting, and tree relocation."""

from __future__ import annotations

import os
import random
import re
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from canopy_clash import (  # noqa: E402
    AI_CANOPY_TREE_SLOTS,
    CanopyClashGame,
    DIFFICULTY_LEVELS,
    MonkeyUnit,
    TREE_MIN_Y,
    compute_ai_shot_parameters,
    compute_smart_climb_direction,
    generate_ai_name,
    solve_ballistic_aim,
)


def test_ai_name_generation_format() -> None:
    """Verify AI names strictly follow 'AI##' two-digit format without collisions."""
    used: set[str] = set()
    for _ in range(50):
        name = generate_ai_name(used)
        assert re.match(r"^AI\d{2}$", name)
        assert name not in used
        used.add(name)


def test_ai_difficulty_configuration_and_aim_spread(game_app: CanopyClashGame) -> None:
    """Verify Easy/Medium/Hard difficulty settings, aim spread ordering, and weapon weights."""
    assert DIFFICULTY_LEVELS == ("Easy", "Medium", "Hard")
    assert game_app.difficulty == "Medium"

    game_app.set_difficulty("Hard")
    assert game_app.difficulty == "Hard"
    assert game_app.cycle_difficulty() == "Easy"
    assert game_app.cycle_difficulty() == "Medium"

    with pytest.raises(ValueError):
        game_app.set_difficulty("Impossible")

    sx, sy, tx, ty = 718.0, 307.0, 205.0, 315.0
    exact_ang, exact_pwr = solve_ballistic_aim(sx, sy, tx, ty)
    rng = random.Random(2026)

    mean_errors: dict[str, float] = {}
    heavy_counts: dict[str, int] = {}
    trials = 400

    for diff in DIFFICULTY_LEVELS:
        err_sum = 0.0
        heavies = 0
        for _ in range(trials):
            weapon, ang, pwr = compute_ai_shot_parameters(
                sx, sy, tx, ty, difficulty=diff, rng=rng
            )
            err_sum += abs(ang - exact_ang) + abs(pwr - exact_pwr)
            if weapon in ("Coconut", "Durian"):
                heavies += 1
            if diff == "Hard":
                assert abs(ang - exact_ang) <= 0.61
                assert abs(pwr - exact_pwr) <= 0.91
        mean_errors[diff] = err_sum / trials
        heavy_counts[diff] = heavies

    assert mean_errors["Hard"] < mean_errors["Medium"] < mean_errors["Easy"]
    assert heavy_counts["Hard"] > heavy_counts["Easy"]


def test_ai_smart_climbing_decisions() -> None:
    """Verify AI climbs up when below target and descends evasively when wounded at top."""
    rng = random.Random(77)
    target_high = MonkeyUnit("Player", "Warrior", is_player=True, tree_x=205.0, tree_y=210.0)

    ai_below = MonkeyUnit("AI11", "Warrior", is_player=False, tree_x=740.0, tree_y=405.0)
    assert compute_smart_climb_direction(ai_below, target_high, "Hard", rng=rng) == -1

    ai_wounded_top = MonkeyUnit(
        "AI22", "Warrior", is_player=False, tree_x=740.0, tree_y=TREE_MIN_Y
    )
    ai_wounded_top.hp = 32
    assert compute_smart_climb_direction(ai_wounded_top, target_high, "Hard", rng=rng) == 1

    ai_healthy_top = MonkeyUnit(
        "AI33", "Warrior", is_player=False, tree_x=740.0, tree_y=TREE_MIN_Y
    )
    assert compute_smart_climb_direction(ai_healthy_top, target_high, "Hard", rng=rng) == 0


def test_ai_targeting_shield_priority_and_tree_relocation(game_app: CanopyClashGame) -> None:
    """Verify AI prioritizes shield <50 HP, targets lowest-HP player, and relocates every turn."""
    game_app.mode = "3v3"
    game_app.set_difficulty("Hard")
    game_app.start_match()

    # Configure distinct player HPs so lowest-HP targeting is deterministic
    game_app.player_team.units[0].hp = 90
    game_app.player_team.units[1].hp = 28  # lowest HP player unit
    game_app.player_team.units[2].hp = 75

    # Configure strongest AI attacker
    game_app.ai_team.units[0].atk = 10
    game_app.ai_team.units[1].atk = 24  # strongest AI unit
    game_app.ai_team.units[2].atk = 12

    # Turn 1: Set an AI unit's HP < 50 -> AI prioritizes Canopy Shield AND relocates all AI trees
    game_app.ai_team.units[2].hp = 40
    before_t1 = {id(u): (u.tree_x, u.tree_y) for u in game_app.ai_team.living_units()}
    action_t1 = game_app.execute_ai_decision()
    assert action_t1 == "shield"
    assert game_app.ai_team.units[2].shield_active is True
    assert game_app.ai_team.shields_remaining == 2

    for u in game_app.ai_team.living_units():
        old_x, old_y = before_t1[id(u)]
        assert u.tree_x in AI_CANOPY_TREE_SLOTS
        assert u.tree_x != old_x
        assert u.tree_y != old_y

    # Turn 2: Restore AI HP >= 50 -> strongest AI attacks lowest-HP player unit & relocates again
    game_app.ai_team.units[2].hp = 85
    before_t2 = {id(u): (u.tree_x, u.tree_y) for u in game_app.ai_team.living_units()}
    action_t2 = game_app.execute_ai_decision()
    assert action_t2 == "attack"
    assert game_app.active_projectile is not None
    assert game_app.active_projectile.attacker is game_app.ai_team.units[1]
    assert game_app.active_projectile.intended_target is game_app.player_team.units[1]

    game_app.draw()
    xs = [u.tree_x for u in game_app.ai_team.living_units()]
    assert len(xs) == len(set(xs))
    for u in game_app.ai_team.living_units():
        old_x, old_y = before_t2[id(u)]
        assert u.tree_x != old_x
        assert u.tree_y != old_y
        assert int(round(u.tree_x)) in game_app.last_rendered_tree_xs
