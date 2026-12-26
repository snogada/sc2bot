"""Attack state machine and unit-specific micro using ares-sc2 CombatManeuver."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from ares.behaviors.combat import CombatManeuver
from ares.behaviors.combat.individual import (
    AMove,
    KeepUnitSafe,
    MedivacHeal,
    SiegeTankDecision,
    StutterUnitBack,
)
from cython_extensions import cy_closest_to, cy_distance_to_squared
from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

if TYPE_CHECKING:
    from ares import AresBot

BIO_TYPES: set[UnitTypeId] = {UnitTypeId.MARINE, UnitTypeId.MARAUDER}
TANK_TYPES: set[UnitTypeId] = {UnitTypeId.SIEGETANK, UnitTypeId.SIEGETANKSIEGED}
ARMY_TYPES: set[UnitTypeId] = BIO_TYPES | TANK_TYPES | {UnitTypeId.MEDIVAC}

DEFEND_RADIUS: float = 24.0
STIM_HEALTH_THRESHOLD: float = 0.55


class TerranCombat:
    """Coordinates Reaper harass, rally/defend/attack state, and MMM+Tank micro."""

    def __init__(self, ai: "AresBot") -> None:
        self.ai = ai
        self.attacking: bool = False
        self._checked_targets: set[Point2] = set()

    async def execute(self) -> None:
        ai = self.ai
        ground_grid: np.ndarray = ai.mediator.get_ground_grid
        air_grid: np.ndarray = ai.mediator.get_air_grid

        await self._control_reapers(ground_grid)

        army: Units = ai.units.of_type(ARMY_TYPES)
        if not army:
            self.attacking = False
            return

        army_supply: float = sum(ai.calculate_supply_cost(u.type_id) for u in army)
        threats: Units = self._get_base_threats()

        # Priority 1: Defend own bases whenever enemies threaten a townhall.
        if threats:
            defend_target: Point2 = threats.closest_to(ai.start_location).position
            self._command_army(army, defend_target, ground_grid, air_grid, defending=True)
            return

        # Priority 2: Attack timing state machine tuned for Hard+ AI.
        stim_ready: bool = ai.already_pending_upgrade(UpgradeId.STIMPACK) >= 1.0
        tank_count: int = army.of_type(TANK_TYPES).amount
        if not self.attacking:
            if (
                (stim_ready and army_supply >= 20 and tank_count >= 1)
                or army_supply >= 36
                or (ai.time >= 420.0 and army_supply >= 20)
            ):
                self.attacking = True
                print(
                    f"[ATTACK {ai.time_formatted}] Push started! "
                    f"army_supply={army_supply:.0f} tanks={tank_count} stim={stim_ready}",
                    flush=True,
                )
        elif army_supply < 10:
            self.attacking = False
            print(
                f"[RALLY {ai.time_formatted}] Regrouping (army_supply={army_supply:.0f})",
                flush=True,
            )

        if self.attacking:
            target = self._get_attack_target(army)
            self._command_army(army, target, ground_grid, air_grid, defending=False)
        else:
            rally = self._get_rally_point()
            self._command_army(army, rally, ground_grid, air_grid, defending=False)

    # ------------------------------------------------------------------
    # Targets & threats
    # ------------------------------------------------------------------
    def _get_base_threats(self) -> Units:
        ai = self.ai
        if not ai.townhalls or not ai.enemy_units:
            return Units([], ai)
        return ai.enemy_units.filter(
            lambda e: not e.is_cloaked
            and any(
                cy_distance_to_squared(e.position, th.position) <= DEFEND_RADIUS**2
                for th in ai.townhalls
            )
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

        # If main base was cleared, sweep remaining expansion locations.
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
            next_loc = cy_closest_to(army_center, unexplored)
            if army.closer_than(10.0, next_loc):
                self._checked_targets.add(next_loc)
            else:
                return next_loc

        self._checked_targets.clear()
        return enemy_start

    # ------------------------------------------------------------------
    # Reaper early harass & scout
    # ------------------------------------------------------------------
    async def _control_reapers(self, ground_grid: np.ndarray) -> None:
        ai = self.ai
        reapers: Units = ai.units(UnitTypeId.REAPER)
        if not reapers:
            return

        enemy_ground: list[Unit] = [
            e for e in ai.enemy_units if not e.is_flying and e.is_visible
        ]
        for reaper in reapers:
            maneuver = CombatManeuver()
            if reaper.health_percentage < 0.55:
                maneuver.add(KeepUnitSafe(unit=reaper, grid=ground_grid))
                ai.register_behavior(maneuver)
                continue

            close_ground = [
                e
                for e in enemy_ground
                if cy_distance_to_squared(reaper.position, e.position) <= 10.0**2
            ]
            if close_ground:
                target = cy_closest_to(reaper.position, close_ground)
                if cy_distance_to_squared(reaper.position, target.position) <= 5.0**2:
                    abilities = await ai.get_available_abilities(reaper)
                    if AbilityId.KD8CHARGE_KD8CHARGE in abilities:
                        reaper(AbilityId.KD8CHARGE_KD8CHARGE, target.position)
                        continue
                maneuver.add(
                    StutterUnitBack(unit=reaper, target=target, grid=ground_grid)
                )
            else:
                maneuver.add(AMove(unit=reaper, target=ai.enemy_start_locations[0]))

            ai.register_behavior(maneuver)

    # ------------------------------------------------------------------
    # Main army micro: Bio (Stim + kite), Siege Tanks, Medivacs
    # ------------------------------------------------------------------
    def _command_army(
        self,
        army: Units,
        target: Point2,
        ground_grid: np.ndarray,
        air_grid: np.ndarray,
        defending: bool,
    ) -> None:
        ai = self.ai
        bio: Units = army.of_type(BIO_TYPES)
        tanks: Units = army.of_type(TANK_TYPES)
        medivacs: Units = army.of_type({UnitTypeId.MEDIVAC})
        enemy_ground: list[Unit] = [e for e in ai.enemy_units if not e.is_flying]
        enemy_all: list[Unit] = list(ai.enemy_units)
        bio_list: list[Unit] = list(bio)

        # Bio micro
        for unit in bio:
            nearby = [
                e
                for e in enemy_all
                if cy_distance_to_squared(unit.position, e.position) <= 9.0**2
            ]
            if nearby:
                self._try_stim(unit)
                closest = cy_closest_to(unit.position, nearby)
                maneuver = CombatManeuver()
                # Kite back if hurt or fighting close-range melee units.
                if unit.health_percentage < 0.60 or (
                    not closest.is_flying
                    and cy_distance_to_squared(unit.position, closest.position)
                    <= 4.0**2
                ):
                    maneuver.add(
                        StutterUnitBack(
                            unit=unit, target=closest, grid=ground_grid
                        )
                    )
                else:
                    maneuver.add(AMove(unit=unit, target=closest))
                ai.register_behavior(maneuver)
            elif unit.is_idle or defending or self.attacking:
                if cy_distance_to_squared(unit.position, target) > 6.0**2:
                    ai.register_behavior(AMove(unit=unit, target=target))

        # Siege Tank micro (pass ground-only enemies to avoid sieging for air units)
        for tank in tanks:
            close_ground = [
                e
                for e in enemy_ground
                if cy_distance_to_squared(tank.position, e.position) <= 13.0**2
            ]
            close_structures = [
                s
                for s in ai.enemy_structures
                if cy_distance_to_squared(tank.position, s.position) <= 12.5**2
            ]
            siege_targets = close_ground + close_structures
            maneuver = CombatManeuver()
            maneuver.add(
                SiegeTankDecision(
                    unit=tank,
                    close_enemy=siege_targets,
                    target=target,
                    stay_sieged_near_target=defending,
                )
            )
            if tank.type_id == UnitTypeId.SIEGETANK:
                if cy_distance_to_squared(tank.position, target) > 8.0**2:
                    maneuver.add(AMove(unit=tank, target=target))
            ai.register_behavior(maneuver)

        # Medivac micro
        follow_target: Point2 = bio.center if bio else target
        for medivac in medivacs:
            close_bio = [
                b
                for b in bio_list
                if cy_distance_to_squared(medivac.position, b.position) <= 14.0**2
            ]
            if MedivacHeal(
                unit=medivac,
                close_allied=close_bio,
                grid=air_grid,
                keep_safe=True,
            ).execute(ai, ai.config, ai.mediator):
                continue
            if cy_distance_to_squared(medivac.position, follow_target) > 4.0**2:
                medivac.move(follow_target)

    def _try_stim(self, unit: Unit) -> None:
        ai = self.ai
        if unit.health_percentage < STIM_HEALTH_THRESHOLD:
            return
        if unit.type_id == UnitTypeId.MARINE:
            if (
                ai.already_pending_upgrade(UpgradeId.STIMPACK) >= 1.0
                and not unit.has_buff(BuffId.STIMPACK)
            ):
                unit(AbilityId.EFFECT_STIM_MARINE)
        elif unit.type_id == UnitTypeId.MARAUDER:
            if (
                ai.already_pending_upgrade(UpgradeId.STIMPACK) >= 1.0
                and not unit.has_buff(BuffId.STIMPACKMARAUDER)
            ):
                unit(AbilityId.EFFECT_STIM_MARAUDER)
