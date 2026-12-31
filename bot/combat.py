"""Pure burnysc2 attack state machine and MMM+Tank unit micro."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sc2.ids.ability_id import AbilityId
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

if TYPE_CHECKING:
    from sc2.bot_ai import BotAI

BIO_TYPES: set[UnitTypeId] = {UnitTypeId.MARINE, UnitTypeId.MARAUDER}
TANK_TYPES: set[UnitTypeId] = {UnitTypeId.SIEGETANK, UnitTypeId.SIEGETANKSIEGED}
ARMY_TYPES: set[UnitTypeId] = BIO_TYPES | TANK_TYPES | {UnitTypeId.MEDIVAC}

DEFEND_RADIUS: float = 24.0
STIM_HEALTH_THRESHOLD: float = 0.55


def _dist_sq(a: Point2, b: Point2) -> float:
    dx = a.x - b.x
    dy = a.y - b.y
    return dx * dx + dy * dy


def _closest(pos: Point2, units: list[Unit]) -> Unit:
    return min(units, key=lambda u: _dist_sq(pos, u.position))


class TerranCombat:
    """Coordinates Reaper harass, rally/defend/attack state, and MMM+Tank micro."""

    def __init__(self, ai: "BotAI") -> None:
        self.ai = ai
        self.attacking: bool = False
        self._checked_targets: set[Point2] = set()

    async def execute(self) -> None:
        ai = self.ai
        await self._control_reapers()

        army: Units = ai.units.of_type(ARMY_TYPES)
        if not army:
            self.attacking = False
            return

        army_supply: float = sum(ai.calculate_supply_cost(u.type_id) for u in army)
        threats: Units = self._get_base_threats()

        # Priority 1: Defend own bases whenever enemies threaten a townhall.
        if threats:
            defend_target: Point2 = threats.closest_to(ai.start_location).position
            self._command_army(army, defend_target, defending=True)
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
            self._command_army(army, target, defending=False)
        else:
            rally = self._get_rally_point()
            self._command_army(army, rally, defending=False)

    # ------------------------------------------------------------------
    # Targets & threats
    # ------------------------------------------------------------------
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

    def _kite_away(self, unit: Unit, threat: Point2, distance: float = 3.0) -> None:
        pos = unit.position.towards(threat, -distance)
        rect = self.ai.game_info.playable_area
        clamped = Point2(
            (
                min(max(pos.x, rect.x + 1.0), rect.right - 1.0),
                min(max(pos.y, rect.y + 1.0), rect.top - 1.0),
            )
        )
        unit.move(clamped)

    # ------------------------------------------------------------------
    # Reaper early harass & scout
    # ------------------------------------------------------------------
    async def _control_reapers(self) -> None:
        ai = self.ai
        reapers: Units = ai.units(UnitTypeId.REAPER)
        if not reapers:
            return

        enemy_ground: list[Unit] = [
            e for e in ai.enemy_units if not e.is_flying and e.is_visible
        ]
        for reaper in reapers:
            if reaper.health_percentage < 0.55:
                reaper.move(ai.start_location)
                continue

            close_ground = [
                e
                for e in enemy_ground
                if _dist_sq(reaper.position, e.position) <= 10.0 * 10.0
            ]
            if close_ground:
                target = _closest(reaper.position, close_ground)
                if _dist_sq(reaper.position, target.position) <= 5.0 * 5.0:
                    abilities = await ai.get_available_abilities(reaper)
                    if AbilityId.KD8CHARGE_KD8CHARGE in abilities:
                        reaper(AbilityId.KD8CHARGE_KD8CHARGE, target.position)
                        continue
                if reaper.weapon_cooldown == 0:
                    reaper.attack(target)
                else:
                    self._kite_away(reaper, target.position, distance=3.5)
            else:
                reaper.attack(ai.enemy_start_locations[0])

    # ------------------------------------------------------------------
    # Main army micro: Bio (Stim + kite), Siege Tanks, Medivacs
    # ------------------------------------------------------------------
    def _command_army(self, army: Units, target: Point2, defending: bool) -> None:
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
                if _dist_sq(unit.position, e.position) <= 9.0 * 9.0
            ]
            if nearby:
                self._try_stim(unit)
                closest = _closest(unit.position, nearby)
                need_kite = unit.health_percentage < 0.60 or (
                    not closest.is_flying
                    and _dist_sq(unit.position, closest.position) <= 4.0 * 4.0
                )
                if need_kite and unit.weapon_cooldown > 0:
                    self._kite_away(unit, closest.position, distance=2.5)
                else:
                    unit.attack(closest)
            elif unit.is_idle or defending or self.attacking:
                if _dist_sq(unit.position, target) > 6.0 * 6.0:
                    unit.attack(target)

        # Siege Tank micro (ground-only targets so tanks never siege for air units)
        for tank in tanks:
            close_ground = [
                e
                for e in enemy_ground
                if _dist_sq(tank.position, e.position) <= 13.0 * 13.0
            ]
            close_structures = [
                s
                for s in ai.enemy_structures
                if _dist_sq(tank.position, s.position) <= 12.5 * 12.5
            ]
            siege_targets = close_ground + close_structures
            too_close = any(
                _dist_sq(tank.position, e.position) < 6.5 * 6.5 for e in close_ground
            )

            if tank.type_id == UnitTypeId.SIEGETANK:
                if siege_targets and not too_close:
                    tank(AbilityId.SIEGEMODE_SIEGEMODE)
                elif _dist_sq(tank.position, target) > 8.0 * 8.0:
                    tank.attack(target)
            else:
                # Sieged: unsiege if no targets remain in range (unless holding defense).
                if not siege_targets and not (
                    defending and _dist_sq(tank.position, target) <= 12.0 * 12.0
                ):
                    tank(AbilityId.UNSIEGE_UNSIEGE)

        # Medivac micro
        follow_target: Point2 = bio.center if bio else target
        for medivac in medivacs:
            if medivac.health_percentage < 0.35:
                medivac.move(ai.start_location)
                continue
            if medivac.is_using_ability(AbilityId.MEDIVACHEAL_HEAL):
                continue
            hurt_bio = [
                b
                for b in bio_list
                if b.health_percentage < 1.0
                and _dist_sq(medivac.position, b.position) <= 14.0 * 14.0
            ]
            if hurt_bio:
                medivac(AbilityId.MEDIVACHEAL_HEAL, _closest(medivac.position, hurt_bio))
            elif _dist_sq(medivac.position, follow_target) > 4.0 * 4.0:
                medivac.move(follow_target)

    def _try_stim(self, unit: Unit) -> None:
        ai = self.ai
        if unit.health_percentage < STIM_HEALTH_THRESHOLD:
            return
        if ai.already_pending_upgrade(UpgradeId.STIMPACK) < 1.0:
            return
        if unit.type_id == UnitTypeId.MARINE:
            if not unit.has_buff(BuffId.STIMPACK):
                unit(AbilityId.EFFECT_STIM_MARINE)
        elif unit.type_id == UnitTypeId.MARAUDER:
            if not unit.has_buff(BuffId.STIMPACKMARAUDER):
                unit(AbilityId.EFFECT_STIM_MARAUDER)
