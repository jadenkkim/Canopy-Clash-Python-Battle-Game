#!/usr/bin/env python3
"""
Canopy Clash: Tree-Climbing Monkey Battle
=========================================
CS5001 Turn-Based Battle Game Project

A standalone 2D turn-based tactical artillery & RPG battle game built with
Python and Pygame. Combines CS5001 turn-based RPG mechanics (three monkey
professions with random ATK/DEF, Attack / Special / Defend actions, EPX &
multi-level ups, battle logging, and 1v1 / 3v3 team elimination) with
tree-climbing height bonuses, stamina, parabolic aiming (angle & power) with a
stamina spread, status effects (stun, slide, bleed), procedural retro audio and
damage-halving Canopy Shields.

This file is the game's entry point and a backward-compatible facade: the
implementation lives in the ``canopy`` package, and every public name is
re-exported here so ``python canopy_clash.py`` and
``from canopy_clash import ...`` (used by the tests) keep working.

Package layout (lower modules never import higher ones):

    canopy/config.py         constants, tuning values, colours
    canopy/services.py       EventLogger, SoundManager
    canopy/rules.py          damage / EPX / spread / stat formulas
    canopy/units.py          MonkeyUnit + 3 profession subclasses, Team
    canopy/ui.py             FloatingText, UIButton, SetupSlot
    canopy/physics.py        solve_ballistic_aim, Projectile
    canopy/ai.py             enemy AI action, climb & shot decisions
    canopy/renderer.py       RenderMixin (all drawing)
    canopy/input_handler.py  InputMixin (keyboard & mouse)
    canopy/game.py           CanopyClashGame state machine
"""

from __future__ import annotations

from canopy.config import *  # noqa: F401,F403  (re-export all constants)
from canopy.rules import (  # noqa: F401
    apply_low_hp_crit,
    apply_stamina_spread,
    calculate_raw_damage,
    calculate_target_epx,
    compute_aim_accuracy,
    generate_ai_name,
    roll_damage_variance,
    roll_profession_stats,
    round_half_up,
    stamina_spread,
)
from canopy.services import EventLogger, SoundManager  # noqa: F401
from canopy.ui import FloatingText, SetupSlot, UIButton, setup_card_rects  # noqa: F401
from canopy.units import (  # noqa: F401
    PROFESSION_CLASSES,
    CoconutMonkey,
    DurianMonkey,
    MonkeyUnit,
    Team,
    TrashCanMonkey,
    create_monkey,
)
from canopy.physics import Projectile, launch_velocity, solve_ballistic_aim  # noqa: F401
from canopy.ai import (  # noqa: F401
    choose_ai_action,
    compute_ai_shot_parameters,
    compute_smart_climb_direction,
    select_ai_attacker,
    select_ai_target,
    select_shield_unit,
)
from canopy.game import CanopyClashGame  # noqa: F401


def main() -> None:
    """Launch Canopy Clash: Tree-Climbing Monkey Battle."""
    game = CanopyClashGame()
    game.run()


if __name__ == "__main__":
    main()
