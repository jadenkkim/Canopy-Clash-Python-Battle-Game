"""Unit tests for AI naming, weighted actions, selection, climbing, and difficulty aim error."""

from __future__ import annotations

import os
import random
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
import canopy.game  # noqa: E402
from canopy_clash import (  # noqa: E402
    DIFFICULTY_LEVELS,
    TREE_MAX_Y,
    TREE_MIN_Y,
    CanopyClashGame,
    choose_ai_action,
    compute_ai_shot_parameters,
    compute_smart_climb_direction,
    create_monkey,
    generate_ai_name,
    select_ai_attacker,
    select_ai_target,
    select_shield_unit,
    solve_ballistic_aim,
)


def test_ai_name_generation_format() -> None:
    used: set[str] = set()
    for _ in range(50):
        name = generate_ai_name(used)
        assert re.match(r"^AI\d{2}$", name)
        assert name not in used
        used.add(name)


def test_weighted_action_choice_by_hp_and_availability() -> None:
    """HP >= 50%: 60/25/15; HP < 50%: 40/15/45; unavailable actions are dropped."""
    rng = random.Random(2026)
    all_actions = {"Standard", "Special", "Defend"}
    n = 6000
    healthy = Counter(choose_ai_action(0.8, all_actions, rng) for _ in range(n))
    hurt = Counter(choose_ai_action(0.3, all_actions, rng) for _ in range(n))
    for counts, expected in (
        (healthy, {"Standard": 0.60, "Special": 0.25, "Defend": 0.15}),
        (hurt, {"Standard": 0.40, "Special": 0.15, "Defend": 0.45}),
    ):
        for action, share in expected.items():
            assert abs(counts[action] / n - share) < 0.03

    # Special on cooldown -> renormalised 60:15 between Standard and Defend
    no_special = Counter(choose_ai_action(0.8, {"Standard", "Defend"}, rng) for _ in range(n))
    assert no_special["Special"] == 0
    assert abs(no_special["Standard"] / n - 0.80) < 0.03
    assert choose_ai_action(0.2, {"Standard"}, rng) == "Standard"
    assert choose_ai_action(0.2, set(), rng) == "Standard"


def test_ai_unit_and_target_selection() -> None:
    a = create_monkey("AI01", "TrashCan", is_player=False, atk=9)
    b = create_monkey("AI02", "Durian", is_player=False, atk=14)
    c = create_monkey("AI03", "Coconut", is_player=False, atk=12)
    c.fury = 0
    assert select_ai_attacker([a, b, c]) is b
    a.hp, b.hp, c.hp = 40, 30, 70
    assert select_shield_unit([a, b, c]) is b
    b.shield_active = True
    assert select_shield_unit([a, b, c]) is a  # lowest HP that can still defend
    a.stunned = True
    assert select_shield_unit([a, b, c]) is c

    p1 = create_monkey("P1", "Durian", defense=5)
    p2 = create_monkey("P2", "TrashCan", defense=9)
    p3 = create_monkey("P3", "Coconut", defense=4)
    p1.hp, p2.hp, p3.hp = 50, 28, 28
    assert select_ai_target([p1, p2, p3]) is p3  # tie on HP -> lower DEF


def test_difficulty_aim_error_ordering() -> None:
    sx, sy, tx, ty = 703.0, 307.0, 205.0, 315.0
    exact_ang, exact_pwr = solve_ballistic_aim(sx, sy, tx, ty)
    rng = random.Random(2026)
    mean_errors = {}
    for diff in DIFFICULTY_LEVELS:
        total = 0.0
        for _ in range(400):
            ang, pwr = compute_ai_shot_parameters(sx, sy, tx, ty, difficulty=diff, rng=rng)
            total += abs(ang - exact_ang) + abs(pwr - exact_pwr)
            if diff == "Hard":
                assert abs(ang - exact_ang) <= 0.61 and abs(pwr - exact_pwr) <= 0.91
        mean_errors[diff] = total / 400
    assert mean_errors["Hard"] < mean_errors["Medium"] < mean_errors["Easy"]


def test_ai_smart_climbing_decisions() -> None:
    rng = random.Random(77)
    target_high = create_monkey("Player", "Durian", tree_x=205.0, tree_y=210.0)
    ai_below = create_monkey("AI11", "Durian", is_player=False, tree_x=740.0, tree_y=405.0)
    assert compute_smart_climb_direction(ai_below, target_high, "Hard", rng=rng) == -1

    ai_wounded_top = create_monkey("AI22", "Durian", is_player=False, tree_y=TREE_MIN_Y)
    ai_wounded_top.hp = 32
    assert compute_smart_climb_direction(ai_wounded_top, target_high, "Hard", rng=rng) == 1

    ai_healthy_top = create_monkey("AI33", "Durian", is_player=False, tree_y=TREE_MIN_Y)
    assert compute_smart_climb_direction(ai_healthy_top, target_high, "Hard", rng=rng) == 0


def _force_action(monkeypatch: pytest.MonkeyPatch, action: str) -> None:
    monkeypatch.setattr(canopy.game, "choose_ai_action", lambda *args, **kwargs: action)


def test_ai_defend_goes_to_lowest_hp_unit(
    game_app: CanopyClashGame, monkeypatch: pytest.MonkeyPatch
) -> None:
    game_app.mode = "3v3"
    game_app.start_match()
    ai = game_app.ai_team.units
    ai[0].hp, ai[1].hp, ai[2].hp = 80, 35, 60
    stamina_before = ai[1].stamina = 50
    _force_action(monkeypatch, "Defend")
    assert game_app.execute_ai_decision() == "defend"
    assert ai[1].shield_active is True
    assert ai[1].stamina == stamina_before + 15
    assert game_app.ai_team.shields_remaining == 2


def test_ai_attack_selection_climbing_and_no_tree_jumping(
    game_app: CanopyClashGame, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Highest-ATK AI attacks the lowest-HP player, stays in its own tree, climbs <= 2 steps."""
    game_app.mode = "3v3"
    game_app.set_difficulty("Hard")
    game_app.start_match()
    players = game_app.player_team.units
    players[0].hp, players[1].hp, players[2].hp = 90, 28, 75
    ai = game_app.ai_team.units
    ai[0].atk, ai[1].atk, ai[2].atk = 10, 24, 12
    for u in ai:
        u.tree_y = TREE_MAX_Y
    before = {id(u): (u.tree_x, u.tree_y) for u in ai}

    _force_action(monkeypatch, "Special")
    assert game_app.execute_ai_decision() == "special"
    proj = game_app.active_projectile
    assert proj is not None and proj.attack_kind == "Special"
    assert proj.attacker is ai[1] and proj.intended_target is players[1]
    assert ai[1].special_cooldown == ai[1].special_cooldown_turns + 1

    for u in ai:
        old_x, old_y = before[id(u)]
        assert u.tree_x == old_x  # no more tree teleporting
        assert old_y - u.tree_y <= 2 * 30.0 + 1e-6
    assert game_app.ai_team.climbs_left >= 0


def test_stunned_ai_can_only_use_standard(
    game_app: CanopyClashGame, monkeypatch: pytest.MonkeyPatch
) -> None:
    game_app.start_match()
    ai = game_app.ai_team.units[0]
    ai.stunned = True
    y_before = ai.tree_y
    seen = []
    monkeypatch.setattr(
        canopy.game,
        "choose_ai_action",
        lambda hp_ratio, available, rng=None: seen.append(set(available)) or "Standard",
    )
    assert game_app.execute_ai_decision() == "attack"
    assert seen == [{"Standard"}]
    assert ai.tree_y == y_before  # stunned: no climbing
    assert game_app.active_projectile.attack_kind == "Standard"
