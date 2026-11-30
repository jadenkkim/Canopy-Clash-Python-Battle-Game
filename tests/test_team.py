"""Unit tests for Team shield management, expiration, and unit elimination."""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from canopy_clash import EventLogger, MAX_SHIELDS_PER_TEAM, MonkeyUnit, Team  # noqa: E402


def test_shield_activation_and_hit_consumption(tmp_path: Path) -> None:
    """Verify Canopy Shield activates, blocks incoming damage (0 HP lost), and consumes itself."""
    logger = EventLogger(filepath=str(tmp_path / "shield.log"), reset_file=True)
    u1 = MonkeyUnit("Kong", "Warrior", atk=14, defense=6)
    team = Team("Player Squad", [u1])

    assert team.shields_remaining == MAX_SHIELDS_PER_TEAM == 3
    assert team.activate_shield(u1, logger=logger) is True
    assert team.shields_remaining == 2
    assert u1.shield_active is True

    # Cannot double-activate on an already shielded unit
    assert team.activate_shield(u1, logger=logger) is False
    assert team.shields_remaining == 2

    # Next incoming hit is completely absorbed (0 damage taken)
    assert u1.take_damage(65) == 0
    assert u1.hp == 100
    assert u1.shield_active is False


def test_shield_one_round_expiration_and_three_charge_limit(tmp_path: Path) -> None:
    """Verify unhit shields expire at next turn start and teams cannot exceed 3 total uses."""
    logger = EventLogger(filepath=str(tmp_path / "expire.log"), reset_file=True)
    u1 = MonkeyUnit("Kong", "Warrior")
    outsider = MonkeyUnit("Stranger", "Warrior")
    team = Team("Players", [u1])

    # Non-member unit cannot consume team shields
    assert team.activate_shield(outsider, logger=logger) is False

    # Use all 3 charges via 1-round expirations
    for expected_left in (2, 1, 0):
        assert team.activate_shield(u1, logger=logger) is True
        assert team.shields_remaining == expected_left
        assert u1.shield_active is True
        team.expire_shields(logger=logger)
        assert u1.shield_active is False

    # 4th charge attempt must fail
    assert team.activate_shield(u1, logger=logger) is False
    assert u1.shield_active is False


def test_team_remove_defeated_and_living_queries(tmp_path: Path) -> None:
    """Verify defeated units (HP <= 0) are removed immediately and team life status updates."""
    log_path = tmp_path / "elim.log"
    logger = EventLogger(filepath=str(log_path), reset_file=True)
    m1 = MonkeyUnit("Alpha", "Warrior")
    m2 = MonkeyUnit("Bravo", "Warrior")
    m3 = MonkeyUnit("Charlie", "Tanker")
    squad = Team("Trio", [m1, m2, m3])

    assert len(squad.living_units()) == 3
    assert squad.has_living_units() is True

    m1.take_damage(100)
    removed = squad.remove_defeated(logger=logger)
    assert removed == [m1]
    assert squad.units == [m2, m3]
    assert squad.has_living_units() is True

    m2.take_damage(120)
    m3.take_damage(150)  # Tanker -20%: 120 actual >= 100 HP
    removed_rest = squad.remove_defeated(logger=logger)
    assert len(removed_rest) == 2
    assert squad.units == []
    assert squad.has_living_units() is False

    text = log_path.read_text(encoding="utf-8")
    assert "Alpha" in text and "DEFEATED!" in text
