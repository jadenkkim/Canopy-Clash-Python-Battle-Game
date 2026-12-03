"""
Combatant domain model: MonkeyUnit (a single fighter) and Team (a squad
that owns shields and tracks living units).
"""

from __future__ import annotations

from typing import List, Optional

from canopy.config import (
    CLIMB_STEP,
    EXP_PER_RANK,
    MAX_HEIGHT_BONUS,
    MAX_HP,
    MAX_SHIELDS_PER_TEAM,
    PROFESSION_RANGES,
    PROMOTE_ATK_BONUS,
    PROMOTE_DEF_BONUS,
    TANKER_DAMAGE_MULTIPLIER,
    TANKER_REGEN_THRESHOLD_HP,
    TANKER_TURN_HEAL,
    TREE_MAX_Y,
    TREE_MIN_Y,
    WARRIOR_HEAVY_BONUS,
    WARRIOR_TURN_ATK_GAIN,
)
from canopy.rules import generate_ai_name, roll_profession_stats
from canopy.services import EventLogger, SoundManager


class MonkeyUnit:
    """
    Combatant unit representing a tree-climbing monkey warrior or tanker.
    """

    def __init__(
        self,
        name: str,
        profession: str = "Warrior",
        is_player: bool = True,
        tree_x: float = 200.0,
        tree_y: float = 315.0,
        atk: Optional[int] = None,
        defense: Optional[int] = None,
    ) -> None:
        if profession not in PROFESSION_RANGES:
            raise ValueError(f"Invalid profession '{profession}'. Expected Warrior or Tanker.")

        rolled_atk, rolled_def = roll_profession_stats(profession)
        self.name: str = name.strip() or ("Kong" if is_player else generate_ai_name())
        self.profession: str = profession
        self.is_player: bool = is_player
        self.max_hp: int = MAX_HP
        self.hp: int = MAX_HP
        self.atk: int = rolled_atk if atk is None else int(atk)
        self.defense: int = rolled_def if defense is None else int(defense)
        self.exp: int = 0
        self.rank: int = 1
        self.tree_x: float = float(tree_x)
        self.tree_y: float = max(TREE_MIN_Y, min(TREE_MAX_Y, float(tree_y)))
        self.shield_active: bool = False
        self.hit_flash_timer: float = 0.0

    @property
    def is_alive(self) -> bool:
        """Return True while unit has strictly positive HP."""
        return self.hp > 0

    def height_bonus(self) -> int:
        """
        Calculate elevation damage bonus (0 to +3) based on vertical trunk height.
        Higher canopy position (smaller `tree_y`) grants up to +3 bonus damage.
        """
        span = max(1.0, TREE_MAX_Y - TREE_MIN_Y)
        normalized = (TREE_MAX_Y - self.tree_y) / span
        normalized = max(0.0, min(1.0, normalized))
        return int(round(MAX_HEIGHT_BONUS * normalized))

    def climb(self, direction: int) -> bool:
        """
        Climb along the tree trunk (`direction < 0` = Up, `direction > 0` = Down).
        Returns True if the monkey's elevation changed.
        """
        if direction == 0 or not self.is_alive:
            return False
        step = -CLIMB_STEP if direction < 0 else CLIMB_STEP
        new_y = max(TREE_MIN_Y, min(TREE_MAX_Y, self.tree_y + step))
        if abs(new_y - self.tree_y) < 1e-4:
            return False
        self.tree_y = new_y
        return True

    def role_turn_start_effect(self, logger: Optional[EventLogger] = None) -> int:
        """
        Execute profession-specific start-of-turn passive effect:
        - Warrior: Gains +1 ATK per turn.
        - Tanker: Recovers +4 HP when current HP < 60.
        Returns the positive stat/HP delta applied (0 if none).
        """
        if not self.is_alive:
            return 0

        if self.profession == "Warrior":
            self.atk += WARRIOR_TURN_ATK_GAIN
            if logger is not None:
                logger.log(
                    f"{self.name} [Warrior Fury] gained +{WARRIOR_TURN_ATK_GAIN} ATK "
                    f"at turn start (ATK: {self.atk}).",
                    category="info",
                )
            return WARRIOR_TURN_ATK_GAIN

        if self.profession == "Tanker" and self.hp < TANKER_REGEN_THRESHOLD_HP:
            healed = min(self.max_hp, self.hp + TANKER_TURN_HEAL) - self.hp
            if healed > 0:
                self.hp += healed
                if logger is not None:
                    logger.log(
                        f"{self.name} [Tanker Regen] recovered +{healed} HP "
                        f"at turn start (HP: {self.hp}/{self.max_hp}).",
                        category="info",
                    )
                return healed

        return 0

    def role_attack_bonus(self, attack_type: str) -> int:
        """
        Compute profession-specific offensive bonus damage:
        - Warrior: Extra damage on heavy throws (Coconut +2, Durian +4) and
          high-altitude shots (+1 at height_bonus 2, +2 at height_bonus 3).
        - Tanker: 0 offensive bonus.
        """
        if self.profession != "Warrior":
            return 0
        heavy = WARRIOR_HEAVY_BONUS.get(attack_type, 0)
        high_altitude = max(0, self.height_bonus() - 1)
        return heavy + high_altitude

    def role_incoming_damage_modifier(self, raw_damage: int) -> int:
        """
        Compute profession-specific incoming hit damage after mitigation:
        - Tanker: Reduces incoming hit damage by 20% (minimum 1 when damage > 0).
        - Warrior: Takes 100% of clamped damage.
        """
        clamped = max(0, int(raw_damage))
        if clamped <= 0:
            return 0
        if self.profession == "Tanker":
            return max(1, int(round(clamped * TANKER_DAMAGE_MULTIPLIER)))
        return clamped

    def take_damage(self, raw_damage: int) -> int:
        """
        Apply incoming damage to the monkey alongside Canopy Shield and role armor rules.

        - Clamps negative raw_damage to 0.
        - If `shield_active` is True, absorbs the hit completely (0 damage taken)
          and consumes `shield_active`.
        - Otherwise applies `role_incoming_damage_modifier` (Tanker -20% reduction, min 1).
        - Returns actual HP damage dealt.
        """
        clamped = max(0, int(raw_damage))
        if self.shield_active:
            self.shield_active = False
            return 0

        actual = self.role_incoming_damage_modifier(clamped)
        self.hp = max(0, self.hp - actual)
        if actual > 0:
            self.hit_flash_timer = 0.38
        return actual

    def gain_exp(
        self,
        amount: int,
        logger: Optional[EventLogger] = None,
        sound: Optional[SoundManager] = None,
    ) -> int:
        """
        Grant EXP and process multi-level promotions using a `while exp >= 100:` loop.
        Each promotion subtracts 100 EXP, increments rank, and boosts ATK +2, DEF +1.
        Returns the number of ranks gained.
        """
        gained = max(0, int(amount))
        if gained <= 0:
            return 0

        self.exp += gained
        promotions = 0
        while self.exp >= EXP_PER_RANK:
            self.exp -= EXP_PER_RANK
            self.rank += 1
            self.atk += PROMOTE_ATK_BONUS
            self.defense += PROMOTE_DEF_BONUS
            promotions += 1
            if logger is not None:
                logger.log(
                    f"PROMOTION! {self.name} ({self.profession}) advanced to Rank {self.rank}! "
                    f"(ATK {self.atk}, DEF {self.defense})",
                    category="promote",
                )
        if promotions > 0 and sound is not None:
            sound.play("promote")
        return promotions


class Team:
    """
    Manages a squad of `MonkeyUnit` combatants and shared Canopy Shield charges.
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

    def living_units(self) -> List[MonkeyUnit]:
        """Return all currently living units (`HP > 0`)."""
        return [u for u in self.units if u.is_alive]

    def has_living_units(self) -> bool:
        """Return True if at least one unit in the team is still alive."""
        return any(u.is_alive for u in self.units)

    def activate_shield(
        self,
        unit: MonkeyUnit,
        logger: Optional[EventLogger] = None,
        sound: Optional[SoundManager] = None,
    ) -> bool:
        """
        Activate a 1-round Canopy Shield on `unit` if team shields remain (> 0).
        """
        if (
            self.shields_remaining <= 0
            or unit not in self.units
            or not unit.is_alive
            or unit.shield_active
        ):
            return False

        self.shields_remaining -= 1
        unit.shield_active = True
        if sound is not None:
            sound.play("shield")
        if logger is not None:
            logger.log(
                f"{self.name}: {unit.name} activated Canopy Shield! "
                f"({self.shields_remaining}/{MAX_SHIELDS_PER_TEAM} team shields left)",
                category="shield",
            )
        return True

    def expire_shields(self, logger: Optional[EventLogger] = None) -> None:
        """Expire any unconsumed 1-round Canopy Shields at the start of this team's next turn."""
        for unit in self.units:
            if unit.shield_active:
                unit.shield_active = False
                if logger is not None:
                    logger.log(
                        f"{unit.name}'s 1-round Canopy Shield faded.",
                        category="info",
                    )

    def remove_defeated(self, logger: Optional[EventLogger] = None) -> List[MonkeyUnit]:
        """
        Remove and return all units with `HP <= 0` from `self.units`, logging eliminations.
        """
        defeated = [u for u in self.units if u.hp <= 0]
        if defeated:
            self.units = [u for u in self.units if u.hp > 0]
            for fallen in defeated:
                if logger is not None:
                    logger.log(
                        f"DEFEATED! {fallen.name} ({fallen.profession}) fell from the canopy "
                        f"and was eliminated!",
                        category="defeat",
                    )
        return defeated
