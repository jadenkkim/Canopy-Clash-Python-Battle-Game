#!/usr/bin/env python3
"""
Canopy Clash: Tree-Climbing Monkey Battle
=========================================
CS5001 Turn-Based Battle Game Project

A standalone 2D turn-based tactical artillery & RPG battle game built with
Python and Pygame. Combines CS5001 turn-based RPG mechanics (Warrior/Tanker
professions, ATK/DEF stat formulas, EXP & multi-rank promotion, battle logging,
and 1v1 / 3v3 team elimination) with vertical tree-climbing elevation bonuses,
parabolic trajectory aiming (angle & power), throwable items, procedural retro
audio, and single-round Canopy Shields.

This file is the game's entry point and a backward-compatible facade: the
implementation lives in the ``canopy`` package, and every public name is
re-exported here so ``python canopy_clash.py`` and
``from canopy_clash import ...`` (used by the tests) keep working.

Package layout (lower modules never import higher ones):

    canopy/config.py         constants, tuning values, colours
    canopy/services.py       EventLogger, SoundManager
    canopy/rules.py          damage / EXP / stat formulas
    canopy/units.py          MonkeyUnit, Team
    canopy/ui.py             FloatingText, UIButton, SetupSlot
    canopy/physics.py        solve_ballistic_aim, Projectile
    canopy/ai.py             enemy AI climb & shot decisions
    canopy/renderer.py       RenderMixin (all drawing)
    canopy/input_handler.py  InputMixin (keyboard & mouse)
    canopy/game.py           CanopyClashGame state machine
"""

from __future__ import annotations

from canopy.config import *  # noqa: F401,F403  (re-export all constants)
from canopy.rules import (  # noqa: F401
    calculate_raw_damage,
    calculate_target_exp,
    compute_aim_accuracy,
    generate_ai_name,
    roll_profession_stats,
)
from canopy.services import EventLogger, SoundManager  # noqa: F401
from canopy.ui import FloatingText, SetupSlot, UIButton  # noqa: F401
from canopy.units import MonkeyUnit, Team  # noqa: F401
from canopy.physics import Projectile, solve_ballistic_aim  # noqa: F401
from canopy.ai import (  # noqa: F401
    compute_ai_shot_parameters,
    compute_smart_climb_direction,
)
from canopy.game import CanopyClashGame  # noqa: F401


def main() -> None:
    """Launch Canopy Clash: Tree-Climbing Monkey Battle."""
    game = CanopyClashGame()
    game.run()


if __name__ == "__main__":
    main()
