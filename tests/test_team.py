"""Unit tests for Team shields, the per-turn climb budget, turn start and eliminations."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from canopy_clash import (  # noqa: E402
    MAX_SHIELDS_PER_TEAM,
    TREE_MAX_Y,
    EventLogger,
    Team,
    create_monkey,
)


def test_shield_halves_next_hit_and_gives_stamina(tmp_path: Path) -> None:
    """Defend: next hit halved (floor), shield consumed, +15 stamina, Iron Skin not stacked."""
    logger = EventLogger(filepath=str(tmp_path / "shield.log"), reset_file=True)
    tank = create_monkey("Kong", "TrashCan", atk=10, defense=8)
    tank.stamina = 50
    team = Team("Player Squad", [tank])

    assert team.shields_remaining == MAX_SHIELDS_PER_TEAM == 3
    assert team.activate_shield(tank, logger=logger) is True
    assert team.shields_remaining == 2 and tank.shield_active is True
    assert tank.stamina == 65

    # Already shielded -> cannot stack
    assert team.activate_shield(tank, logger=logger) is False
    assert team.shields_remaining == 2

    # 25 // 2 = 12 (no extra x0.8 armor on top of the shield)
    assert tank.take_damage(25) == 12
    assert tank.hp == 88 and tank.shield_active is False
    # Next hit is unshielded -> Iron Skin applies
    assert tank.take_damage(25) == 20


def test_shield_rules_expiry_limit_and_stun(tmp_path: Path) -> None:
    logger = EventLogger(filepath=str(tmp_path / "expire.log"), reset_file=True)
    u1 = create_monkey("Kong", "Durian")
    outsider = create_monkey("Stranger", "Durian")
    team = Team("Players", [u1])
    assert team.activate_shield(outsider, logger=logger) is False

    u1.stunned = True
    assert team.activate_shield(u1, logger=logger) is False  # stunned: no Defend
    u1.stunned = False

    for expected_left in (2, 1, 0):
        assert team.activate_shield(u1, logger=logger) is True
        assert team.shields_remaining == expected_left
        team.expire_shields(logger=logger)
        assert u1.shield_active is False
    assert team.activate_shield(u1, logger=logger) is False


def test_climb_budget_two_steps_per_team_turn() -> None:
    """Max 2 climb steps per turn (team total), 5 stamina per step up, down free."""
    durian = create_monkey("D", "Durian", tree_y=TREE_MAX_Y)
    coco = create_monkey("C", "Coconut", tree_y=TREE_MAX_Y)
    durian.stamina = coco.stamina = 70
    team = Team("Squad", [durian, coco])

    assert team.try_climb(durian, -1) is True
    assert durian.stamina == 65 and team.climbs_left == 1
    assert team.try_climb(coco, -1) is True  # shared budget, Coconut pays nothing
    assert coco.stamina == 70 and team.climbs_left == 0
    assert team.try_climb(durian, -1) is False
    assert team.try_climb(durian, 1) is False  # going down counts too

    team.begin_turn()  # the team's first turn: budget resets, no stamina regen
    assert team.climbs_left == 2
    assert team.try_climb(durian, 1) is True and durian.stamina == 65  # down is free

    durian.stamina = 4
    assert team.try_climb(durian, -1) is False  # cannot afford 5
    durian.stunned = True
    assert team.try_climb(durian, 1) is False  # stunned: no climbing


def test_team_begin_turn_first_turn_and_shield_expiry() -> None:
    a = create_monkey("A", "TrashCan")
    b = create_monkey("B", "Durian")
    a.stamina = b.stamina = 70
    team = Team("Squad", [a, b])
    a.shield_active = True

    team.begin_turn()  # first turn: no stamina regen
    assert team.turns_taken == 1
    assert a.stamina == 70 and b.stamina == 70
    assert a.shield_active is False
    assert b.fury == 1

    team.begin_turn()
    assert a.stamina == 85 and b.stamina == 85


def test_team_remove_defeated_and_living_queries(tmp_path: Path) -> None:
    log_path = tmp_path / "elim.log"
    logger = EventLogger(filepath=str(log_path), reset_file=True)
    m1 = create_monkey("Alpha", "Durian")
    m2 = create_monkey("Bravo", "Coconut")
    m3 = create_monkey("Charlie", "TrashCan")
    squad = Team("Trio", [m1, m2, m3])
    assert len(squad.living_units()) == 3

    m1.take_damage(100)
    assert squad.remove_defeated(logger=logger) == [m1]
    assert squad.units == [m2, m3] and squad.has_living_units()

    m2.take_damage(120)
    m3.take_damage(150)  # Iron Skin: 120 actual >= 100 HP
    assert len(squad.remove_defeated(logger=logger)) == 2
    assert squad.units == [] and not squad.has_living_units()
    text = log_path.read_text(encoding="utf-8")
    assert "Alpha" in text and "DEFEATED!" in text
