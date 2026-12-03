"""
Combatant domain model.

``MonkeyUnit`` is the base class for one fighter; the three professions are
subclasses that override the profession numbers, ``special_attack()`` (the
throwable's side effect) and their passive hooks:

    TrashCanMonkey  Iron Skin   unshielded hits x0.8        special: Stun
    CoconutMonkey   High Ground +1/+2 damage at height 2/3,  special: Slide
                                climbing costs no stamina
    DurianMonkey    Fury        +1 ATK each own turn (max +5) special: Bleed

``Team`` is a squad that owns the shared shields and the per-turn climb budget.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple, Type

from canopy.config import (
    BLEED_DAMAGE_PER_TURN,
    BLEED_TURNS,
    CLIMB_STEP,
    CLIMB_UP_STAMINA,
    COCONUT_HEIGHT_PASSIVE,
    DEFEND_STAMINA_BONUS,
    DURIAN_FURY_MAX,
    DURIAN_FURY_PER_TURN,
    EPX_PER_LEVEL,
    LEVEL_UP_ATK_BONUS,
    LEVEL_UP_DEF_BONUS,
    MAX_CLIMB_STEPS_PER_TURN,
    MAX_HEIGHT_BONUS,
    MAX_HP,
    MAX_SHIELDS_PER_TEAM,
    MAX_STAMINA,
    PROFESSION_LABELS,
    PROFESSIONS,
    SHIELD_DAMAGE_DIVISOR,
    SPECIAL_ATTACKS,
    STAMINA_REGEN_PER_TURN,
    STANDARD_ATTACKS,
    STUN_TURNS,
    TRASHCAN_ARMOR_MULTIPLIER,
    TREE_MAX_Y,
    TREE_MIN_Y,
)
from canopy.rules import generate_ai_name, roll_profession_stats, round_half_up
from canopy.services import EventLogger, SoundManager


class MonkeyUnit:
    """
    Base class for a tree-climbing monkey. Create one with ``create_monkey()``
    or one of the profession subclasses; the base class has no profession.
    """

    PROFESSION: str = ""

    def __init__(
        self,
        name: str,
        is_player: bool = True,
        tree_x: float = 200.0,
        tree_y: float = 315.0,
        atk: Optional[int] = None,
        defense: Optional[int] = None,
        rng: Optional[random.Random] = None,
    ) -> None:
        if self.PROFESSION not in PROFESSIONS:
            raise TypeError(
                "MonkeyUnit has no profession; use create_monkey() or a profession subclass."
            )

        rolled_atk, rolled_def = roll_profession_stats(self.PROFESSION, rng)
        self.name: str = name.strip() or ("Kong" if is_player else generate_ai_name())
        self.is_player: bool = is_player
        self.max_hp: int = MAX_HP
        self.hp: int = MAX_HP
        self.atk: int = rolled_atk if atk is None else int(atk)
        self.defense: int = rolled_def if defense is None else int(defense)
        self.epx: int = 0
        self.level: int = 1
        self.tree_x: float = float(tree_x)
        self.tree_y: float = max(TREE_MIN_Y, min(TREE_MAX_Y, float(tree_y)))

        self.stamina: int = MAX_STAMINA
        self.fury: int = 0  # Durian passive ATK bonus (0..5)
        # Own turn starts until the Special is ready again; each turn start subtracts 1
        # and the Special can be thrown once it reaches 0.
        self.special_cooldown: int = 0
        self.shield_active: bool = False

        # Status effects
        self.stun_turns: int = 0  # pending stun: the next own turn is Standard-only
        self.stunned: bool = False  # True during the own turn the stun applies to
        self.bleed_turns: int = 0  # bleed ticks left (2 HP at each own turn start)
        self.slide_marker: bool = False  # shows the slide arrow until the next own turn ends

        self.hit_flash_timer: float = 0.0

    # ------------------------------------------------------------------
    # Profession data
    # ------------------------------------------------------------------
    @property
    def profession(self) -> str:
        return self.PROFESSION

    @property
    def label(self) -> str:
        return PROFESSION_LABELS[self.PROFESSION]

    @property
    def standard_name(self) -> str:
        return str(STANDARD_ATTACKS[self.PROFESSION]["name"])

    @property
    def standard_bonus(self) -> int:
        return int(STANDARD_ATTACKS[self.PROFESSION]["bonus"])  # type: ignore[call-overload]

    @property
    def standard_cost(self) -> int:
        return int(STANDARD_ATTACKS[self.PROFESSION]["stamina"])  # type: ignore[call-overload]

    @property
    def special_item(self) -> str:
        return str(SPECIAL_ATTACKS[self.PROFESSION]["item"])

    @property
    def special_base(self) -> int:
        return int(SPECIAL_ATTACKS[self.PROFESSION]["base"])  # type: ignore[call-overload]

    @property
    def special_cost(self) -> int:
        return int(SPECIAL_ATTACKS[self.PROFESSION]["stamina"])  # type: ignore[call-overload]

    @property
    def special_cooldown_turns(self) -> int:
        """Own turns the Special stays locked after a throw (2 = every 3rd turn)."""
        return int(SPECIAL_ATTACKS[self.PROFESSION]["cooldown"])  # type: ignore[call-overload]

    @property
    def special_effect(self) -> str:
        return str(SPECIAL_ATTACKS[self.PROFESSION]["effect"])

    # ------------------------------------------------------------------
    # State queries
    # ------------------------------------------------------------------
    @property
    def is_alive(self) -> bool:
        """Return True while the unit has strictly positive HP."""
        return self.hp > 0

    @property
    def effective_atk(self) -> int:
        """ATK used in damage formulas (includes level-ups and Durian fury)."""
        return self.atk + self.fury

    def height_bonus(self) -> int:
        """Height bonus 0..3: round(3 x (435 - y) / 270)."""
        span = max(1.0, TREE_MAX_Y - TREE_MIN_Y)
        normalized = max(0.0, min(1.0, (TREE_MAX_Y - self.tree_y) / span))
        return round_half_up(MAX_HEIGHT_BONUS * normalized)

    def attack_height_bonus(self) -> int:
        """H in the damage formula: height bonus plus any profession height passive."""
        return self.height_bonus() + self.passive_height_bonus()

    def special_release_stamina(self) -> int:
        """Stamina left at release after paying for the Special; it sets the spread."""
        return max(0, self.stamina - self.special_cost)

    def can_use_special(self) -> bool:
        return (
            self.is_alive
            and not self.stunned
            and self.special_cooldown == 0
            and self.stamina >= self.special_cost
        )

    def can_defend(self) -> bool:
        return self.is_alive and not self.stunned and not self.shield_active

    def can_climb(self, direction: int) -> bool:
        """True if this unit may move one notch (`-1` up, `+1` down) right now."""
        if direction == 0 or not self.is_alive or self.stunned:
            return False
        new_y = self.tree_y + (-CLIMB_STEP if direction < 0 else CLIMB_STEP)
        if new_y < TREE_MIN_Y - 0.5 or new_y > TREE_MAX_Y + 0.5:
            return False
        return self.stamina >= self.climb_cost(direction)

    def status_effects(self) -> List[Tuple[str, int]]:
        """Active status icons as (effect, turns left): Bleed, Stun, Slide."""
        effects: List[Tuple[str, int]] = []
        if self.bleed_turns > 0:
            effects.append(("Bleed", self.bleed_turns))
        if self.stunned or self.stun_turns > 0:
            effects.append(("Stun", max(1, self.stun_turns)))
        if self.slide_marker:
            effects.append(("Slide", 1))
        return effects

    # ------------------------------------------------------------------
    # Passive hooks (overridden by the profession subclasses)
    # ------------------------------------------------------------------
    def passive_height_bonus(self) -> int:
        """Extra damage from height (Coconut passive)."""
        return 0

    def climb_cost(self, direction: int) -> int:
        """Stamina to move one notch: 5 up, free down (Coconut climbs free)."""
        return CLIMB_UP_STAMINA if direction < 0 else 0

    def modify_incoming_damage(self, damage: int) -> int:
        """Unshielded incoming damage after the profession passive (Trash Can armor)."""
        return damage

    def turn_start_passive(self, logger: Optional[EventLogger] = None) -> int:
        """Start-of-turn passive; returns the ATK gained (Durian fury)."""
        return 0

    def special_attack(self, target: "MonkeyUnit") -> str:
        """Apply this monkey's throwable side effect to `target`; return a log line."""
        raise NotImplementedError

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def climb(self, direction: int) -> bool:
        """
        Move one notch along the trunk (`direction < 0` up, `> 0` down) with no
        rule checks. Returns True if the elevation changed.
        """
        if direction == 0 or not self.is_alive:
            return False
        step = -CLIMB_STEP if direction < 0 else CLIMB_STEP
        new_y = max(TREE_MIN_Y, min(TREE_MAX_Y, self.tree_y + step))
        if abs(new_y - self.tree_y) < 1e-4:
            return False
        self.tree_y = new_y
        return True

    def spend_stamina(self, amount: int) -> None:
        self.stamina = max(0, self.stamina - max(0, int(amount)))

    def gain_stamina(self, amount: int) -> int:
        """Add stamina up to 100; returns the amount actually gained."""
        before = self.stamina
        self.stamina = min(MAX_STAMINA, self.stamina + max(0, int(amount)))
        return self.stamina - before

    def use_standard(self) -> str:
        """Pay the Standard attack's stamina (always allowed) and return its name."""
        self.spend_stamina(self.standard_cost)
        return self.standard_name

    def use_special(self) -> str:
        """Pay the Special's stamina, start its cooldown and return the throwable name."""
        if not self.can_use_special():
            raise RuntimeError(f"{self.name} cannot use {self.special_item} right now.")
        self.spend_stamina(self.special_cost)
        # +1 because the very next turn start already subtracts one: with 2 locked
        # turns the value goes 3 -> 2 (locked) -> 1 (locked) -> 0 (ready).
        self.special_cooldown = self.special_cooldown_turns + 1
        return self.special_item

    def take_damage(self, raw_damage: int) -> int:
        """
        Apply one hit and return the HP actually lost.

        - A shield halves the damage (floor) and is consumed; armor is skipped.
        - Otherwise the profession passive applies (Trash Can x0.8, min 1).
        """
        damage = max(0, int(raw_damage))
        if self.shield_active:
            self.shield_active = False
            damage //= SHIELD_DAMAGE_DIVISOR
        else:
            damage = self.modify_incoming_damage(damage)
        self.hp = max(0, self.hp - damage)
        if damage > 0:
            self.hit_flash_timer = 0.38
        return damage

    def begin_turn(
        self, first_turn: bool = False, logger: Optional[EventLogger] = None
    ) -> Dict[str, int]:
        """
        Start-of-own-turn sequence (after the team's shields expire):
        stamina +15 (not on the first turn) -> cooldown -1 -> bleed tick ->
        fury +1 -> stun check. Returns what changed.
        """
        report = {"stamina": 0, "bleed": 0, "fury": 0, "stunned": 0}
        if not self.is_alive:
            return report

        if not first_turn:
            report["stamina"] = self.gain_stamina(STAMINA_REGEN_PER_TURN)
        if self.special_cooldown > 0:
            self.special_cooldown -= 1

        if self.bleed_turns > 0:
            self.bleed_turns -= 1
            lost = min(self.hp, BLEED_DAMAGE_PER_TURN)
            self.hp -= lost
            report["bleed"] = lost
            if lost > 0:
                self.hit_flash_timer = 0.38
            if logger is not None:
                logger.log(
                    f"{self.name} bleeds for {lost} HP (HP: {self.hp}/{self.max_hp}, "
                    f"{self.bleed_turns} bleed turn{'s' if self.bleed_turns != 1 else ''} left).",
                    category="attack",
                )
            if not self.is_alive:
                return report

        report["fury"] = self.turn_start_passive(logger)

        self.stunned = self.stun_turns > 0
        if self.stunned:
            self.stun_turns -= 1
            report["stunned"] = 1
            if logger is not None:
                logger.log(
                    f"{self.name} is stunned: Standard attack only this turn.",
                    category="info",
                )
        return report

    def end_turn(self) -> None:
        """Clear the effects that only last through this unit's own turn."""
        self.stunned = False
        self.slide_marker = False

    def gain_epx(
        self,
        amount: int,
        logger: Optional[EventLogger] = None,
        sound: Optional[SoundManager] = None,
    ) -> int:
        """
        Add EPX; every 100 EPX gives Level +1, ATK +2, DEF +1 (leftover EPX carries
        over, several levels at once are possible). Returns the levels gained.
        """
        gained = max(0, int(amount))
        if gained <= 0:
            return 0

        self.epx += gained
        levels = 0
        while self.epx >= EPX_PER_LEVEL:
            self.epx -= EPX_PER_LEVEL
            self.level += 1
            self.atk += LEVEL_UP_ATK_BONUS
            self.defense += LEVEL_UP_DEF_BONUS
            levels += 1
            if logger is not None:
                logger.log(
                    f"LEVEL UP! {self.name} ({self.label}) reached Level {self.level}! "
                    f"(ATK {self.atk}, DEF {self.defense})",
                    category="promote",
                )
        if levels > 0 and sound is not None:
            sound.play("promote")
        return levels


class TrashCanMonkey(MonkeyUnit):
    """Tank: Iron Skin armor; the Trash Can stuns."""

    PROFESSION = "TrashCan"

    def modify_incoming_damage(self, damage: int) -> int:
        if damage <= 0:
            return 0
        return max(1, round_half_up(damage * TRASHCAN_ARMOR_MULTIPLIER))

    def special_attack(self, target: MonkeyUnit) -> str:
        target.stun_turns = STUN_TURNS
        return f"{target.name} is STUNNED: Standard attack only on their next turn."


class CoconutMonkey(MonkeyUnit):
    """Climber: High Ground damage and free climbing; the Coconut knocks targets down."""

    PROFESSION = "Coconut"

    def passive_height_bonus(self) -> int:
        return COCONUT_HEIGHT_PASSIVE.get(self.height_bonus(), 0)

    def climb_cost(self, direction: int) -> int:
        return 0

    def special_attack(self, target: MonkeyUnit) -> str:
        target.tree_y = TREE_MAX_Y
        target.slide_marker = True
        return f"{target.name} SLID to the bottom of the tree (height bonus 0)."


class DurianMonkey(MonkeyUnit):
    """Bruiser: Fury grows ATK each turn; the Durian makes targets bleed."""

    PROFESSION = "Durian"

    def turn_start_passive(self, logger: Optional[EventLogger] = None) -> int:
        gain = max(0, min(DURIAN_FURY_PER_TURN, DURIAN_FURY_MAX - self.fury))
        if gain > 0:
            self.fury += gain
            if logger is not None:
                logger.log(
                    f"{self.name} [Fury] +{gain} ATK (fury +{self.fury}/{DURIAN_FURY_MAX}, "
                    f"ATK {self.effective_atk}).",
                    category="info",
                )
        return gain

    def special_attack(self, target: MonkeyUnit) -> str:
        target.bleed_turns = BLEED_TURNS
        return (
            f"{target.name} is BLEEDING: -{BLEED_DAMAGE_PER_TURN} HP at the start of "
            f"each of their next {BLEED_TURNS} turns."
        )


PROFESSION_CLASSES: Dict[str, Type[MonkeyUnit]] = {
    "TrashCan": TrashCanMonkey,
    "Coconut": CoconutMonkey,
    "Durian": DurianMonkey,
}


def create_monkey(name: str, profession: str, **kwargs: object) -> MonkeyUnit:
    """Factory: build the subclass for `profession` ('TrashCan', 'Coconut', 'Durian')."""
    if profession not in PROFESSION_CLASSES:
        raise ValueError(
            f"Invalid profession '{profession}'. Expected one of {', '.join(PROFESSIONS)}."
        )
    return PROFESSION_CLASSES[profession](name, **kwargs)  # type: ignore[arg-type]


class Team:
    """
    A squad of monkeys sharing 3 shields per match and a 2-step climb budget
    per turn.
    """

    def __init__(
        self,
        name: str,
        units: Optional[List[MonkeyUnit]] = None,
        is_player: bool = True,
        shields_remaining: int = MAX_SHIELDS_PER_TEAM,
    ) -> None:
        self.name: str = name
        self.is_player: bool = is_player
        self.units: List[MonkeyUnit] = list(units) if units is not None else []
        self.shields_remaining: int = shields_remaining
        self.climb_steps_used: int = 0
        self.turns_taken: int = 0

    def living_units(self) -> List[MonkeyUnit]:
        """Return all currently living units (HP > 0)."""
        return [u for u in self.units if u.is_alive]

    def has_living_units(self) -> bool:
        return any(u.is_alive for u in self.units)

    @property
    def climbs_left(self) -> int:
        return max(0, MAX_CLIMB_STEPS_PER_TURN - self.climb_steps_used)

    def can_climb(self, unit: MonkeyUnit, direction: int) -> bool:
        return unit in self.units and self.climbs_left > 0 and unit.can_climb(direction)

    def try_climb(self, unit: MonkeyUnit, direction: int) -> bool:
        """Move `unit` one notch if the team budget and its stamina allow; pay the cost."""
        if not self.can_climb(unit, direction):
            return False
        cost = unit.climb_cost(direction)
        if not unit.climb(direction):
            return False
        unit.spend_stamina(cost)
        self.climb_steps_used += 1
        return True

    def activate_shield(
        self,
        unit: MonkeyUnit,
        logger: Optional[EventLogger] = None,
        sound: Optional[SoundManager] = None,
    ) -> bool:
        """
        Defend: put a shield on `unit` (halves its next hit) and give it +15
        stamina. Fails with no shields left, a shielded or stunned unit, or a
        unit from another team.
        """
        if self.shields_remaining <= 0 or unit not in self.units or not unit.can_defend():
            return False

        self.shields_remaining -= 1
        unit.shield_active = True
        gained = unit.gain_stamina(DEFEND_STAMINA_BONUS)
        if sound is not None:
            sound.play("shield")
        if logger is not None:
            logger.log(
                f"{self.name}: {unit.name} raised a Canopy Shield (next hit halved, "
                f"+{gained} stamina). {self.shields_remaining}/{MAX_SHIELDS_PER_TEAM} shields left.",
                category="shield",
            )
        return True

    def expire_shields(self, logger: Optional[EventLogger] = None) -> None:
        """Remove unused shields at the start of this team's next turn."""
        for unit in self.units:
            if unit.shield_active:
                unit.shield_active = False
                if logger is not None:
                    logger.log(f"{unit.name}'s Canopy Shield faded.", category="info")

    def begin_turn(
        self, logger: Optional[EventLogger] = None
    ) -> List[Tuple[MonkeyUnit, Dict[str, int]]]:
        """
        Team turn start: shields expire, the climb budget resets, then every
        living unit runs ``begin_turn``. Returns each unit's report.
        """
        self.expire_shields(logger)
        self.climb_steps_used = 0
        first_turn = self.turns_taken == 0
        self.turns_taken += 1
        return [(u, u.begin_turn(first_turn, logger)) for u in self.living_units()]

    def end_turn(self) -> None:
        for unit in self.units:
            unit.end_turn()

    def remove_defeated(self, logger: Optional[EventLogger] = None) -> List[MonkeyUnit]:
        """Remove and return every unit with HP <= 0, logging each elimination."""
        defeated = [u for u in self.units if u.hp <= 0]
        if defeated:
            self.units = [u for u in self.units if u.hp > 0]
            for fallen in defeated:
                if logger is not None:
                    logger.log(
                        f"DEFEATED! {fallen.name} ({fallen.label}) fell from the canopy "
                        f"and was eliminated!",
                        category="defeat",
                    )
        return defeated
