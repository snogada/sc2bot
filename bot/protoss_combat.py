"""Pure burnysc2 Protoss attack state machine and Chargelot/Immortal/Stalker micro."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

if TYPE_CHECKING:
    from sc2.bot_ai import BotAI

ARMY_TYPES: set[UnitTypeId] = {
    UnitTypeId.ZEALOT,
    UnitTypeId.STALKER,
    UnitTypeId.IMMORTAL,
}

DEFEND_RADIUS: float = 24.0


def _dist_sq(a: Point2, b: Point2) -> float:
    dx = a.x - b.x
    dy = a.y - b.y
    return dx * dx + dy * dy


def _closest(pos: Point2, units: list[Unit]) -> Unit:
    return min(units, key=lambda u: _dist_sq(pos, u.position))


class ProtossCombat:
    """Coordinates Protoss base defense, timing pushes, kiting, and Stalker Blink."""

    def __init__(self, ai: "BotAI") -> None:
        self.ai = ai
        self.attacking: bool = False
        self._checked_targets: set[Point2] = set()

    async def execute(self) -> None:
        ai = self.ai
        army: Units = ai.units.of_type(ARMY_TYPES)
        if not army:
            self.attacking = False
            return

        army_supply: float = sum(ai.calculate_supply_cost(u.type_id) for u in army)
        threats: Units = self._get_base_threats()

        # Priority 1: Defend threatened bases.
        if threats:
            defend_target: Point2 = threats.closest_to(ai.start_location).position
            await self._command_army(army, defend_target, defending=True)
            self._follow_with_observers(defend_target)
            return

        # Priority 2: Attack timing state machine.
        charge_ready: bool = ai.already_pending_upgrade(UpgradeId.CHARGE) >= 1.0
        immortal_count: int = army.of_type({UnitTypeId.IMMORTAL}).amount
        if not self.attacking:
            if (
                ((charge_ready or immortal_count >= 2) and army_supply >= 22)
                or army_supply >= 34
                or (ai.time >= 390.0 and army_supply >= 16)
            ):
                self.attacking = True
                print(
                    f"[PROTOSS ATTACK {ai.time_formatted}] Push started! "
                    f"army_supply={army_supply:.0f} immortals={immortal_count} charge={charge_ready}",
                    flush=True,
                )
        elif army_supply < 10:
            self.attacking = False
            print(
                f"[PROTOSS RALLY {ai.time_formatted}] Regrouping (army_supply={army_supply:.0f})",
                flush=True,
            )

        if self.attacking:
            target = self._get_attack_target(army)
            await self._command_army(army, target, defending=False)
            self._follow_with_observers(target)
        else:
            rally = self._get_rally_point()
            await self._command_army(army, rally, defending=False)
            self._follow_with_observers(rally)

    def _follow_with_observers(self, target: Point2) -> None:
        for obs in self.ai.units(UnitTypeId.OBSERVER):
            if _dist_sq(obs.position, target) > 6.0 * 6.0:
                obs.move(target)

    def _get_base_threats(self) -> Units:
        ai = self.ai
        if not ai.townhalls or not ai.enemy_units:
            return Units([], ai)
        r_sq = DEFEND_RADIUS * DEFEND_RADIUS
        return ai.enemy_units.filter(
            lambda e: not e.is_cloaked
            and any(_dist_sq(e.position, th.position) <= r_sq for th in ai.townhalls)
        )

    def _get_rally_point(self) -> Point2:
        ai = self.ai
        if ai.townhalls.amount >= 2:
            natural = ai.townhalls.furthest_to(ai.start_location)
            return natural.position.towards(ai.game_info.map_center, 7.0)
        return ai.main_base_ramp.top_center.towards(ai.start_location, 2.0)

    def _get_attack_target(self, army: Units) -> Point2:
        ai = self.ai
        army_center: Point2 = army.center

        if ai.enemy_structures:
            return ai.enemy_structures.closest_to(army_center).position
        if ai.enemy_units:
            return ai.enemy_units.closest_to(army_center).position

        enemy_start = ai.enemy_start_locations[0]
        if enemy_start not in self._checked_targets:
            if army.closer_than(10.0, enemy_start):
                self._checked_targets.add(enemy_start)
            else:
                return enemy_start

        unexplored = [
            loc
            for loc in ai.expansion_locations_list
            if loc not in self._checked_targets
        ]
        if unexplored:
            next_loc = min(unexplored, key=lambda p: _dist_sq(army_center, p))
            if army.closer_than(10.0, next_loc):
                self._checked_targets.add(next_loc)
            else:
                return next_loc

        self._checked_targets.clear()
        return enemy_start

    def _kite_away(self, unit: Unit, threat: Point2, distance: float = 3.0) -> Point2:
        pos = unit.position.towards(threat, -distance)
        rect = self.ai.game_info.playable_area
        return Point2(
            (
                min(max(pos.x, rect.x + 1.0), rect.right - 1.0),
                min(max(pos.y, rect.y + 1.0), rect.top - 1.0),
            )
        )

    async def _command_army(self, army: Units, target: Point2, defending: bool) -> None:
        ai = self.ai
        enemy_all: list[Unit] = list(ai.enemy_units)
        blink_ready: bool = ai.already_pending_upgrade(UpgradeId.BLINKTECH) >= 1.0

        for unit in army:
            nearby = [
                e for e in enemy_all if _dist_sq(unit.position, e.position) <= 10.0 * 10.0
            ]
            if nearby:
                closest = _closest(unit.position, nearby)
                if unit.type_id == UnitTypeId.STALKER:
                    if unit.health_percentage < 0.45 and blink_ready:
                        abilities = await ai.get_available_abilities(unit)
                        if AbilityId.EFFECT_BLINK_STALKER in abilities:
                            blink_pos = self._kite_away(unit, closest.position, distance=7.0)
                            unit(AbilityId.EFFECT_BLINK_STALKER, blink_pos)
                            continue
                    if unit.health_percentage < 0.50 and unit.weapon_cooldown > 0:
                        unit.move(self._kite_away(unit, closest.position, distance=2.5))
                        continue
                elif (
                    unit.type_id == UnitTypeId.IMMORTAL
                    and unit.shield_percentage < 0.1
                    and unit.health_percentage < 0.45
                    and unit.weapon_cooldown > 0
                ):
                    unit.move(self._kite_away(unit, closest.position, distance=2.5))
                    continue

                unit.attack(closest)
            elif unit.is_idle or defending or self.attacking:
                if _dist_sq(unit.position, target) > 6.0 * 6.0:
                    unit.attack(target)
