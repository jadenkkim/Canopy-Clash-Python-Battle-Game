"""Unit tests for the Monkey classes: stats, climbing, height, passives, turn start, effects, EPX."""

from __future__ import annotations

import os
import random
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from canopy_clash import (  # noqa: E402
    CLIMB_STEP,
    MAX_HP,
    PROFESSION_CLASSES,
    PROFESSIONS,
    TREE_MAX_Y,
    TREE_MIN_Y,
    CoconutMonkey,
    DurianMonkey,
    EventLogger,
    MonkeyUnit,
    TrashCanMonkey,
    create_monkey,
    roll_profession_stats,
)

RANGES = {
    "TrashCan": ((8, 12), (6, 10)),
    "Coconut": ((10, 14), (4, 8)),
    "Durian": ((11, 15), (2, 6)),
}


def test_profession_stat_ranges_and_class_hierarchy() -> None:
    """Each profession rolls ATK/DEF inside its range; create_monkey returns the subclass."""
    assert PROFESSIONS == ("TrashCan", "Coconut", "Durian")
    rng = random.Random(5001)
    for prof, ((alo, ahi), (dlo, dhi)) in RANGES.items():
        seen_atk, seen_def = set(), set()
        for _ in range(400):
            atk, df = roll_profession_stats(prof, rng=rng)
            assert alo <= atk <= ahi and dlo <= df <= dhi
            seen_atk.add(atk)
            seen_def.add(df)
        assert seen_atk == set(range(alo, ahi + 1))  # inclusive on both ends
        assert seen_def == set(range(dlo, dhi + 1))

    for prof, cls in PROFESSION_CLASSES.items():
        monkey = create_monkey("Kong", prof)
        assert isinstance(monkey, cls) and isinstance(monkey, MonkeyUnit)
        assert monkey.profession == prof
        assert monkey.hp == monkey.max_hp == MAX_HP == 100
        assert monkey.epx == 0 and monkey.level == 1
    assert isinstance(create_monkey("a", "TrashCan"), TrashCanMonkey)
    assert isinstance(create_monkey("b", "Coconut"), CoconutMonkey)
    assert isinstance(create_monkey("c", "Durian"), DurianMonkey)


def test_profession_attack_numbers() -> None:
    """Standard bonus/cost and Special base/cost/cooldown/effect per profession."""
    t, c, d = (create_monkey(p, p) for p in PROFESSIONS)
    assert (t.standard_name, t.standard_bonus, t.standard_cost) == ("Bottle Cap", 1, 8)
    assert (c.standard_name, c.standard_bonus, c.standard_cost) == ("Coconut Shell", 2, 10)
    assert (d.standard_name, d.standard_bonus, d.standard_cost) == ("Durian Branch", 0, 12)
    assert (t.special_item, t.special_base, t.special_cost, t.special_cooldown_turns) == (
        "Trash Can", 12, 15, 2,
    )
    assert (c.special_item, c.special_base, c.special_cost, c.special_cooldown_turns) == (
        "Coconut", 12, 20, 1,
    )
    assert (d.special_item, d.special_base, d.special_cost, d.special_cooldown_turns) == (
        "Durian", 18, 30, 2,
    )
    assert (t.special_effect, c.special_effect, d.special_effect) == ("Stun", "Slide", "Bleed")


def test_invalid_profession_and_abstract_base_class() -> None:
    with pytest.raises(ValueError):
        roll_profession_stats("Mage")
    with pytest.raises(ValueError):
        create_monkey("BadRole", "Warrior")
    with pytest.raises(TypeError):
        MonkeyUnit("NoProfession")


def test_tree_climbing_boundaries_and_dead_unit_guard() -> None:
    """climb() respects the trunk bounds and does nothing for a defeated unit."""
    monkey = create_monkey("Climber", "Durian", tree_y=TREE_MAX_Y)
    assert monkey.climb(0) is False
    assert monkey.climb(1) is False
    steps = 0
    while monkey.climb(-1):
        steps += 1
    assert steps == int(round((TREE_MAX_Y - TREE_MIN_Y) / CLIMB_STEP)) == 9
    assert monkey.tree_y == TREE_MIN_Y
    monkey.hp = 0
    assert monkey.climb(1) is False


def test_height_bonus_table() -> None:
    """Height bonus = round(3 x (435 - y) / 270): 0,0 | 1,1,1 | 2,2,2 | 3,3 from bottom to top."""
    monkey = create_monkey("Scout", "TrashCan")
    expected = [0, 0, 1, 1, 1, 2, 2, 2, 3, 3]
    for notch, bonus in enumerate(expected):
        monkey.tree_y = TREE_MAX_Y - notch * CLIMB_STEP
        assert monkey.height_bonus() == bonus


def test_trashcan_iron_skin_and_coconut_climbing() -> None:
    """Trash Can takes x0.8 (min 1) when unshielded; Coconut climbs for free."""
    tank = create_monkey("Tank", "TrashCan", atk=10, defense=8)
    assert tank.modify_incoming_damage(0) == 0
    assert tank.modify_incoming_damage(1) == 1
    assert tank.modify_incoming_damage(7) == 6  # 5.6 -> 6
    assert tank.modify_incoming_damage(25) == 20
    assert tank.take_damage(25) == 20 and tank.hp == 80
    assert tank.hit_flash_timer > 0.0

    coco = create_monkey("Coco", "Coconut", tree_y=TREE_MAX_Y)
    durian = create_monkey("Duri", "Durian", tree_y=TREE_MAX_Y)
    assert coco.climb_cost(-1) == 0 and coco.climb_cost(1) == 0
    assert durian.climb_cost(-1) == 5 and durian.climb_cost(1) == 0
    assert coco.passive_height_bonus() == 0
    coco.tree_y = TREE_MAX_Y - 5 * CLIMB_STEP  # height bonus 2
    assert coco.passive_height_bonus() == 1
    coco.tree_y = TREE_MIN_Y  # height bonus 3
    assert coco.passive_height_bonus() == 2


def test_durian_fury_caps_at_plus_five(tmp_path: Path) -> None:
    logger = EventLogger(filepath=str(tmp_path / "fury.log"), reset_file=True)
    durian = create_monkey("Wukong", "Durian", atk=12, defense=4)
    gains = [durian.turn_start_passive(logger) for _ in range(8)]
    assert gains == [1, 1, 1, 1, 1, 0, 0, 0]
    assert durian.fury == 5 and durian.atk == 12 and durian.effective_atk == 17
    assert create_monkey("t", "TrashCan").turn_start_passive() == 0


def test_turn_start_sequence_stamina_cooldown_bleed_fury_stun() -> None:
    """begin_turn: stamina +15 (not on turn 1) -> cooldown -1 -> bleed -> fury -> stun."""
    durian = create_monkey("D", "Durian")
    durian.stamina = 70
    report = durian.begin_turn(first_turn=True)
    assert durian.stamina == 70 and report["stamina"] == 0
    assert report["fury"] == 1

    durian.stamina = 95
    durian.special_cooldown = 2
    durian.bleed_turns = 3
    durian.stun_turns = 1
    report = durian.begin_turn()
    assert report == {"stamina": 5, "bleed": 2, "fury": 1, "stunned": 1}
    assert durian.stamina == 100 and durian.special_cooldown == 1
    assert durian.hp == 98 and durian.bleed_turns == 2
    assert durian.stunned is True and durian.stun_turns == 0
    durian.end_turn()
    assert durian.stunned is False

    # Bleed can kill; a dead unit gets no fury
    durian.hp = 2
    report = durian.begin_turn()
    assert durian.hp == 0 and not durian.is_alive
    assert report["bleed"] == 2 and report["fury"] == 0


def test_special_side_effects_stun_slide_bleed() -> None:
    target = create_monkey("Target", "Durian", tree_y=TREE_MIN_Y)
    create_monkey("T", "TrashCan").special_attack(target)
    assert target.stun_turns == 1
    assert ("Stun", 1) in target.status_effects()

    create_monkey("C", "Coconut").special_attack(target)
    assert target.tree_y == TREE_MAX_Y and target.height_bonus() == 0
    assert target.slide_marker is True

    durian = create_monkey("D", "Durian")
    durian.special_attack(target)
    assert target.bleed_turns == 3
    target.begin_turn()
    assert target.bleed_turns == 2
    durian.special_attack(target)  # re-hit refreshes to 3, no stacking
    assert target.bleed_turns == 3
    assert ("Bleed", 3) in target.status_effects()


def test_special_availability_cooldown_and_stamina() -> None:
    """Trash Can is usable every 3rd own turn, Coconut every 2nd; stamina and stun gate it."""
    tank = create_monkey("T", "TrashCan")
    tank.stamina = 100
    assert tank.use_special() == "Trash Can"
    assert tank.stamina == 85 and tank.special_cooldown == 3
    usable = []
    for _ in range(4):
        tank.begin_turn()
        usable.append(tank.can_use_special())
    assert usable == [False, False, True, True]  # 2 locked turns, then ready

    coco = create_monkey("C", "Coconut")
    coco.use_special()
    usable = []
    for _ in range(3):
        coco.begin_turn()
        usable.append(coco.can_use_special())
    assert usable == [False, True, True]  # 1 locked turn, then ready

    coco.stamina = 19
    assert coco.can_use_special() is False
    coco.stamina = 20
    coco.stunned = True
    assert coco.can_use_special() is False and coco.can_defend() is False
    with pytest.raises(RuntimeError):
        coco.use_special()

    # Standard is always allowed and never drives stamina below 0
    durian = create_monkey("D", "Durian")
    durian.stamina = 5
    assert durian.use_standard() == "Durian Branch"
    assert durian.stamina == 0


def test_epx_accumulation_and_multi_level_ups(tmp_path: Path) -> None:
    """EPX >= 100 -> Level +1, EPX -100 (carry over), ATK +2, DEF +1; several at once."""
    log_file = tmp_path / "level.log"
    logger = EventLogger(filepath=str(log_file), reset_file=True)
    hero = create_monkey("Champ", "Durian", atk=15, defense=5)
    assert hero.gain_epx(0, logger) == 0
    assert hero.gain_epx(45, logger) == 0
    assert hero.level == 1 and hero.epx == 45
    assert hero.gain_epx(280, logger) == 3
    assert hero.level == 4 and hero.epx == 25
    assert hero.atk == 15 + 3 * 2 and hero.defense == 5 + 3 * 1
    text = log_file.read_text(encoding="utf-8")
    assert "Level 2" in text and "Level 3" in text and "Level 4" in text
