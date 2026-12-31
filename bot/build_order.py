"""Pure burnysc2 Terran Reaper Fast Expand (1-1-1) -> Bio + Tank (MMM+Tank) build order."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

if TYPE_CHECKING:
    from sc2.bot_ai import BotAI

# Target Bio + Tank army composition (proportions sum to 1.0)
ARMY_COMPOSITION: dict[UnitTypeId, float] = {
    UnitTypeId.MEDIVAC: 0.14,
    UnitTypeId.SIEGETANK: 0.22,
    UnitTypeId.MARAUDER: 0.22,
    UnitTypeId.MARINE: 0.42,
}

BIO_UPGRADES: tuple[UpgradeId, ...] = (
    UpgradeId.STIMPACK,
    UpgradeId.SHIELDWALL,
    UpgradeId.PUNISHERGRENADES,
)

EBAY_UPGRADES: tuple[UpgradeId, ...] = (
    UpgradeId.TERRANINFANTRYWEAPONSLEVEL1,
    UpgradeId.TERRANINFANTRYARMORSLEVEL1,
    UpgradeId.TERRANINFANTRYWEAPONSLEVEL2,
    UpgradeId.TERRANINFANTRYARMORSLEVEL2,
)

MAX_WORKERS: int = 60
TARGET_BARRACKS_2BASE: int = 3
TARGET_BARRACKS_3BASE: int = 5
TARGET_BARRACKS_TECHLABS: int = 2
ADDON_BUILDINGS: set[UnitTypeId] = {
    UnitTypeId.BARRACKS,
    UnitTypeId.FACTORY,
    UnitTypeId.STARPORT,
}


class TerranBuildOrder:
    """Runs the classic Reaper Fast Expand (14/16/16/19/20) into MMM+Tank."""

    def __init__(self, ai: "BotAI") -> None:
        self.ai = ai
        self.reaper_queued: bool = False
        self.opening_phase_logged: set[str] = set()

    async def execute(self) -> None:
        self._manage_depots()
        self._call_down_mules()
        await self._manage_upgrades()

        # Reserve structures that still need an addon so production leaves them idle.
        reserved_for_addon: set[int] = self._build_addons()

        if await self._run_rfe_opening(reserved_for_addon):
            return

        await self._run_midgame_macro(reserved_for_addon)

    # ------------------------------------------------------------------
    # Counting & placement helpers (pure burnysc2)
    # ------------------------------------------------------------------
    def _pending_worker_builds(self, unit_type: UnitTypeId) -> int:
        ai = self.ai
        ability = ai.game_data.units[unit_type.value].creation_ability.exact_id
        return sum(
            1
            for w in ai.workers
            if any(o.ability.exact_id == ability for o in w.orders)
        )

    def _count(self, unit_type: UnitTypeId) -> int:
        return self.ai.structures(unit_type).amount + self._pending_worker_builds(
            unit_type
        )

    def _depot_count(self) -> int:
        ai = self.ai
        return (
            ai.structures(UnitTypeId.SUPPLYDEPOT).amount
            + ai.structures(UnitTypeId.SUPPLYDEPOTLOWERED).amount
            + self._pending_worker_builds(UnitTypeId.SUPPLYDEPOT)
        )

    def _townhall_count(self) -> int:
        ai = self.ai
        return ai.townhalls.amount + self._pending_worker_builds(
            UnitTypeId.COMMANDCENTER
        )

    def _can_afford_soon(self, unit_type: UnitTypeId, mineral_margin: int = 0) -> bool:
        cost = self.ai.calculate_cost(unit_type)
        return (
            self.ai.minerals >= max(0, cost.minerals - mineral_margin)
            and self.ai.vespene >= cost.vespene
        )

    def _log_once(self, tag: str, message: str) -> None:
        if tag not in self.opening_phase_logged:
            self.opening_phase_logged.add(tag)
            print(f"[BUILD {self.ai.time_formatted}] {message}", flush=True)

    async def _find_addon_spot(
        self, structure_type: UnitTypeId, near: Point2
    ) -> Optional[Point2]:
        ai = self.ai
        for offset_dist in (3, 6, 9, 12):
            seed = near.towards(ai.game_info.map_center, offset_dist)
            pos = await ai.find_placement(
                structure_type, near=seed, max_distance=10, placement_step=1
            )
            if pos is None:
                continue
            addon_pos = pos.offset((2.5, -0.5))
            if await ai.can_place_single(UnitTypeId.SUPPLYDEPOT, addon_pos):
                return pos
        return await ai.find_placement(
            structure_type, near=near, max_distance=20, placement_step=2
        )

    async def _build_structure(
        self, structure_type: UnitTypeId, max_pending: int = 1
    ) -> bool:
        ai = self.ai
        if self._pending_worker_builds(structure_type) >= max_pending:
            return False
        if not ai.workers:
            return False

        near = ai.start_location.towards(ai.game_info.map_center, 6.0)
        pos: Optional[Point2]
        if structure_type in ADDON_BUILDINGS:
            pos = await self._find_addon_spot(structure_type, near)
        else:
            pos = await ai.find_placement(
                structure_type, near=near, max_distance=18, placement_step=2
            )

        if pos is None:
            return False

        worker = ai.select_build_worker(pos)
        if worker is None:
            return False
        worker.build(structure_type, pos)
        return True

    async def _build_gas(self, target_gas: int) -> bool:
        ai = self.ai
        if self._count(UnitTypeId.REFINERY) >= target_gas:
            return False
        if self._pending_worker_builds(UnitTypeId.REFINERY) >= 1:
            return False
        if ai.minerals < 75:
            return False

        existing = ai.gas_buildings
        for th in ai.townhalls:
            if th.build_progress < 0.9:
                continue
            geysers = ai.vespene_geyser.closer_than(10.0, th)
            for geyser in geysers:
                if existing.closer_than(1.0, geyser):
                    continue
                worker = ai.select_build_worker(geyser.position)
                if worker is not None:
                    worker.build_gas(geyser)
                    return True
        return False

    async def _auto_supply(self) -> bool:
        ai = self.ai
        if ai.supply_cap >= 200:
            return False
        pending = (
            ai.structures(UnitTypeId.SUPPLYDEPOT).not_ready.amount
            + self._pending_worker_builds(UnitTypeId.SUPPLYDEPOT)
        )
        production_count = (
            ai.structures(UnitTypeId.BARRACKS).ready.amount
            + ai.structures(UnitTypeId.FACTORY).ready.amount
            + ai.structures(UnitTypeId.STARPORT).ready.amount
        )
        threshold = 4 if ai.supply_used < 40 else min(16, 5 + production_count * 2)
        max_pending = 1 if ai.supply_used < 60 else 2
        if ai.supply_left <= threshold and pending < max_pending:
            if ai.can_afford(UnitTypeId.SUPPLYDEPOT):
                return await self._build_structure(
                    UnitTypeId.SUPPLYDEPOT, max_pending=max_pending
                )
        return False

    def _build_workers(self, target_count: int) -> bool:
        ai = self.ai
        if ai.supply_workers + ai.already_pending(UnitTypeId.SCV) >= target_count:
            return False
        if not ai.can_afford(UnitTypeId.SCV):
            return False
        for th in ai.townhalls.ready.idle:
            th.train(UnitTypeId.SCV)
            return True
        return False

    # ------------------------------------------------------------------
    # Opening: 14 Depot -> 16 Rax -> 16 Gas -> 19 OC+Reaper -> 20 Expand
    #          -> 21 Depot -> 22 Reactor -> 24 Factory+Gas -> Starport
    # ------------------------------------------------------------------
    async def _run_rfe_opening(self, reserved_for_addon: set[int]) -> bool:
        ai = self.ai
        supply = ai.supply_used
        depots = self._depot_count()
        rax = self._count(UnitTypeId.BARRACKS)
        gas = self._count(UnitTypeId.REFINERY)
        townhalls = self._townhall_count()
        factories = self._count(UnitTypeId.FACTORY)
        starports = self._count(UnitTypeId.STARPORT)

        if townhalls >= 2 and factories >= 1 and starports >= 1 and self.reaper_queued:
            self._log_once("opening_done", "RFE 1-1-1 opening complete -> MMM+Tank")
            return False

        # Hold SCV queue on main CC when Barracks is nearly ready so 19 OC starts cleanly.
        rax_list = ai.structures(UnitTypeId.BARRACKS)
        rax_almost_done = bool(rax_list) and any(
            r.build_progress >= 0.82 for r in rax_list
        )
        has_oc_or_morphing = ai.structures(
            UnitTypeId.ORBITALCOMMAND
        ).amount > 0 or any(th.is_transforming for th in ai.townhalls)
        hold_for_oc = rax_almost_done and not has_oc_or_morphing
        hold_for_depot = depots == 0 and supply >= 14 and ai.minerals < 100

        if not hold_for_oc and not hold_for_depot:
            self._build_workers(24)

        # 14 Supply Depot
        if depots == 0 and supply >= 14:
            if self._can_afford_soon(UnitTypeId.SUPPLYDEPOT, mineral_margin=20):
                if await self._build_structure(UnitTypeId.SUPPLYDEPOT):
                    self._log_once("depot1", "14 Supply Depot")
            return True

        # 16 Barracks
        if depots >= 1 and rax == 0:
            if supply >= 15 and ai.can_afford(UnitTypeId.BARRACKS):
                if await self._build_structure(UnitTypeId.BARRACKS):
                    self._log_once("rax1", "16 Barracks")
            return True

        # 16 Refinery (#1)
        if rax >= 1 and gas == 0:
            if await self._build_gas(1):
                self._log_once("gas1", "16 Refinery")
            return True

        # When Barracks completes: Orbital Command + Reaper #1
        ready_rax = ai.structures(UnitTypeId.BARRACKS).ready
        if ready_rax:
            if not has_oc_or_morphing:
                idle_ccs = ai.townhalls.of_type(UnitTypeId.COMMANDCENTER).ready.idle
                if idle_ccs and ai.can_afford(UnitTypeId.ORBITALCOMMAND):
                    idle_ccs.first(AbilityId.UPGRADETOORBITAL_ORBITALCOMMAND)
                    self._log_once("oc1", "19 Orbital Command")
                if not self.reaper_queued:
                    self._try_train_first_reaper(ready_rax)
                return True

            if not self.reaper_queued:
                if self._try_train_first_reaper(ready_rax):
                    return True

        # 20 Natural Expansion (Fast Expand)
        if townhalls < 2:
            if hold_for_oc:
                return True
            if ai.can_afford(UnitTypeId.COMMANDCENTER):
                self._log_once("nat_cc", "20 Natural Command Center")
                await ai.expand_now()
            return True

        # 21 Supply Depot #2
        if depots < 2:
            if ai.can_afford(UnitTypeId.SUPPLYDEPOT):
                if await self._build_structure(UnitTypeId.SUPPLYDEPOT):
                    self._log_once("depot2", "21 Supply Depot")
            return True

        await self._auto_supply()

        # 24 Factory + Gas #2
        if factories == 0:
            if ai.can_afford(UnitTypeId.FACTORY):
                if await self._build_structure(UnitTypeId.FACTORY):
                    self._log_once("fac1", "24 Factory")
            if gas < 2 and await self._build_gas(2):
                self._log_once("gas2", "Refinery #2")
            return True

        if gas < 2:
            await self._build_gas(2)

        # Starport once Factory completes
        if ai.structures(UnitTypeId.FACTORY).ready and starports == 0:
            if ai.can_afford(UnitTypeId.STARPORT):
                if await self._build_structure(UnitTypeId.STARPORT):
                    self._log_once("sp1", "Starport")
            return True

        # Train Marines while waiting for Factory/Starport to finish.
        if ready_rax and ai.minerals >= 100:
            self._train_from_structures(
                ready_rax,
                UnitTypeId.MARINE,
                reserved_for_addon,
                ai.structures(UnitTypeId.BARRACKSREACTOR).tags,
            )
        return True

    def _try_train_first_reaper(self, ready_rax: Units) -> bool:
        ai = self.ai
        if self.reaper_queued:
            return False
        if ai.units(UnitTypeId.REAPER).amount > 0 or ai.already_pending(
            UnitTypeId.REAPER
        ):
            self.reaper_queued = True
            return False
        idle = ready_rax.idle
        if idle and ai.can_afford(UnitTypeId.REAPER):
            idle.first.train(UnitTypeId.REAPER)
            self.reaper_queued = True
            self._log_once("reaper1", "19 Reaper")
            return True
        return False

    # ------------------------------------------------------------------
    # Mid/late game MMM+Tank macro
    # ------------------------------------------------------------------
    async def _run_midgame_macro(self, reserved_for_addon: set[int]) -> None:
        ai = self.ai
        num_th = self._townhall_count()
        target_workers = min(MAX_WORKERS, max(24, num_th * 22))
        target_rax = TARGET_BARRACKS_3BASE if num_th >= 3 else TARGET_BARRACKS_2BASE
        if num_th >= 3:
            target_gas = min(6, num_th * 2)
        else:
            target_gas = 4 if ai.vespene < 250 else 3
        target_factories = 2 if (ai.vespene >= 300 or num_th >= 3) else 1

        await self._auto_supply()

        # Upgrade any idle ready Command Center to Orbital Command.
        for cc in ai.townhalls.of_type(UnitTypeId.COMMANDCENTER).ready.idle:
            if not cc.is_transforming and ai.can_afford(UnitTypeId.ORBITALCOMMAND):
                cc(AbilityId.UPGRADETOORBITAL_ORBITALCOMMAND)
                break

        self._build_workers(target_workers)

        under_attack = bool(
            ai.townhalls
            and ai.enemy_units.filter(
                lambda e: not e.is_cloaked
                and any(e.distance_to(th) <= 22.0 for th in ai.townhalls)
            )
        )

        if not under_attack:
            await self._build_gas(target_gas)

            # Expand to 3rd base proactively once 2-base production is rolling.
            if num_th < 3 and ai.supply_used >= 48 and ai.can_afford(
                UnitTypeId.COMMANDCENTER
            ):
                self._log_once("third_cc", "3rd Command Center")
                await ai.expand_now()
                return

            # Add a 2nd Factory (TechLab) when banking gas so surplus gas becomes Siege Tanks.
            if self._count(UnitTypeId.FACTORY) < target_factories and ai.can_afford(
                UnitTypeId.FACTORY
            ):
                if await self._build_structure(UnitTypeId.FACTORY):
                    self._log_once("fac2", "2nd Factory (gas sink -> Siege Tanks)")

        # Scale Barracks up to 3 (2-base) -> 5 (3-base).
        if self._count(UnitTypeId.BARRACKS) < target_rax and ai.can_afford(
            UnitTypeId.BARRACKS
        ):
            await self._build_structure(UnitTypeId.BARRACKS)

        # Engineering Bay for +1/+1 infantry upgrades.
        if (
            self._count(UnitTypeId.BARRACKS) >= 2
            and self._count(UnitTypeId.ENGINEERINGBAY) == 0
            and ai.can_afford(UnitTypeId.ENGINEERINGBAY)
        ):
            await self._build_structure(UnitTypeId.ENGINEERINGBAY)

        # Armory after +1 weapons starts so +2/+2 unlocks cleanly.
        if (
            ai.already_pending_upgrade(UpgradeId.TERRANINFANTRYWEAPONSLEVEL1) > 0
            and self._count(UnitTypeId.ARMORY) == 0
            and ai.can_afford(UnitTypeId.ARMORY)
        ):
            await self._build_structure(UnitTypeId.ARMORY)

        # Continuous MMM+Tank production.
        self._produce_army(reserved_for_addon)

        # Spend excess minerals on extra Barracks if banking heavily.
        if ai.minerals >= 550 and self._count(UnitTypeId.BARRACKS) < 7:
            await self._build_structure(UnitTypeId.BARRACKS, max_pending=2)

    def _produce_army(self, reserved_for_addon: set[int]) -> None:
        ai = self.ai
        reactor_tags = (
            ai.structures(UnitTypeId.BARRACKSREACTOR).tags
            | ai.structures(UnitTypeId.STARPORTREACTOR).tags
        )
        rax_techlab_tags = ai.structures(UnitTypeId.BARRACKSTECHLAB).tags
        fac_techlab_tags = ai.structures(UnitTypeId.FACTORYTECHLAB).tags

        ready_sp = ai.structures(UnitTypeId.STARPORT).ready
        ready_fac = ai.structures(UnitTypeId.FACTORY).ready
        ready_rax = ai.structures(UnitTypeId.BARRACKS).ready

        counts = {
            UnitTypeId.MEDIVAC: ai.units(UnitTypeId.MEDIVAC).amount
            + int(ai.already_pending(UnitTypeId.MEDIVAC)),
            UnitTypeId.SIEGETANK: ai.units(UnitTypeId.SIEGETANK).amount
            + ai.units(UnitTypeId.SIEGETANKSIEGED).amount
            + int(ai.already_pending(UnitTypeId.SIEGETANK)),
            UnitTypeId.MARAUDER: ai.units(UnitTypeId.MARAUDER).amount
            + int(ai.already_pending(UnitTypeId.MARAUDER)),
            UnitTypeId.MARINE: ai.units(UnitTypeId.MARINE).amount
            + int(ai.already_pending(UnitTypeId.MARINE)),
        }
        total = max(1, sum(counts.values()))

        # Train highest-deficit unit from each available production facility type.
        # 1) Starport -> Medivac
        if ready_sp and ai.can_afford(UnitTypeId.MEDIVAC):
            if counts[UnitTypeId.MEDIVAC] / total < ARMY_COMPOSITION[UnitTypeId.MEDIVAC] or counts[UnitTypeId.MEDIVAC] < 2:
                self._train_from_structures(
                    ready_sp, UnitTypeId.MEDIVAC, reserved_for_addon, reactor_tags
                )

        # 2) Factory (TechLab) -> Siege Tank
        fac_with_lab = ready_fac.filter(lambda f: f.add_on_tag in fac_techlab_tags)
        if fac_with_lab and ai.can_afford(UnitTypeId.SIEGETANK):
            if counts[UnitTypeId.SIEGETANK] / total < ARMY_COMPOSITION[UnitTypeId.SIEGETANK] or counts[UnitTypeId.SIEGETANK] < 2:
                self._train_from_structures(
                    fac_with_lab, UnitTypeId.SIEGETANK, reserved_for_addon, set()
                )

        # 3) Barracks (TechLab) -> Marauder
        rax_with_lab = ready_rax.filter(lambda r: r.add_on_tag in rax_techlab_tags)
        if rax_with_lab and ai.can_afford(UnitTypeId.MARAUDER):
            if counts[UnitTypeId.MARAUDER] / total < ARMY_COMPOSITION[UnitTypeId.MARAUDER]:
                self._train_from_structures(
                    rax_with_lab, UnitTypeId.MARAUDER, reserved_for_addon, set()
                )

        # 4) Any available Barracks -> Marine
        if ready_rax and ai.can_afford(UnitTypeId.MARINE):
            self._train_from_structures(
                ready_rax, UnitTypeId.MARINE, reserved_for_addon, reactor_tags
            )

    def _train_from_structures(
        self,
        structures: Units,
        unit_type: UnitTypeId,
        reserved_for_addon: set[int],
        reactor_tags: set[int],
    ) -> bool:
        ai = self.ai
        trained = False
        for s in structures:
            if s.tag in reserved_for_addon or s.is_flying:
                continue
            max_queue = 2 if s.add_on_tag in reactor_tags else 1
            while len(s.orders) < max_queue and ai.can_afford(unit_type):
                s.train(unit_type)
                trained = True
                break
        return trained

    # ------------------------------------------------------------------
    # Addons: 1st Rax Reactor, next 2 Rax TechLab, rest Reactor
    #         Factory TechLab (Tanks), Starport Reactor (Medivacs)
    # ------------------------------------------------------------------
    def _build_addons(self) -> set[int]:
        ai = self.ai
        reserved: set[int] = set()

        if self.reaper_queued:
            rax_list: Units = ai.structures(UnitTypeId.BARRACKS).ready
            rax_reactors = ai.structures(UnitTypeId.BARRACKSREACTOR).amount
            rax_techlabs = ai.structures(UnitTypeId.BARRACKSTECHLAB).amount
            for rax in rax_list:
                if rax.has_add_on or rax.is_flying:
                    continue
                reserved.add(rax.tag)
                if not rax.is_idle:
                    continue
                want_reactor = (
                    rax_reactors == 0 or rax_techlabs >= TARGET_BARRACKS_TECHLABS
                )
                if want_reactor:
                    if ai.can_afford(UnitTypeId.BARRACKSREACTOR):
                        rax.build(UnitTypeId.BARRACKSREACTOR)
                        rax_reactors += 1
                else:
                    if ai.can_afford(UnitTypeId.BARRACKSTECHLAB):
                        rax.build(UnitTypeId.BARRACKSTECHLAB)
                        rax_techlabs += 1

        for fac in ai.structures(UnitTypeId.FACTORY).ready:
            if fac.has_add_on or fac.is_flying:
                continue
            reserved.add(fac.tag)
            if fac.is_idle and ai.can_afford(UnitTypeId.FACTORYTECHLAB):
                fac.build(UnitTypeId.FACTORYTECHLAB)

        for sp in ai.structures(UnitTypeId.STARPORT).ready:
            if sp.has_add_on or sp.is_flying:
                continue
            reserved.add(sp.tag)
            if sp.is_idle and ai.can_afford(UnitTypeId.STARPORTREACTOR):
                sp.build(UnitTypeId.STARPORTREACTOR)

        return reserved

    # ------------------------------------------------------------------
    # Upgrades: Stimpack -> Combat Shield -> Concussive Shells, +1/+1/+2/+2
    # ------------------------------------------------------------------
    async def _manage_upgrades(self) -> None:
        ai = self.ai
        for lab in ai.structures(UnitTypeId.BARRACKSTECHLAB).ready.idle:
            for upg in BIO_UPGRADES:
                if ai.already_pending_upgrade(upg) == 0:
                    if ai.can_afford(upg):
                        lab.research(upg)
                        self._log_once(f"upg_{upg.name}", f"Researching {upg.name}")
                    break

        for ebay in ai.structures(UnitTypeId.ENGINEERINGBAY).ready.idle:
            abilities = await ai.get_available_abilities(ebay)
            for upg in EBAY_UPGRADES:
                if ai.already_pending_upgrade(upg) == 0 and ai.can_afford(upg):
                    if self._ebay_ability(upg) in abilities:
                        ebay.research(upg)
                        self._log_once(f"upg_{upg.name}", f"Researching {upg.name}")
                        break

    @staticmethod
    def _ebay_ability(upg: UpgradeId) -> AbilityId:
        return {
            UpgradeId.TERRANINFANTRYWEAPONSLEVEL1: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYWEAPONSLEVEL1,
            UpgradeId.TERRANINFANTRYARMORSLEVEL1: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYARMORLEVEL1,
            UpgradeId.TERRANINFANTRYWEAPONSLEVEL2: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYWEAPONSLEVEL2,
            UpgradeId.TERRANINFANTRYARMORSLEVEL2: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYARMORLEVEL2,
        }[upg]

    # ------------------------------------------------------------------
    # Orbital Command MULEs & Supply Depot raising/lowering
    # ------------------------------------------------------------------
    def _call_down_mules(self) -> None:
        ai = self.ai
        if not ai.mineral_field:
            return
        for oc in ai.structures(UnitTypeId.ORBITALCOMMAND).ready:
            if oc.energy >= 50:
                near_minerals = ai.mineral_field.closer_than(10.0, oc.position)
                target_mf: Unit = (
                    max(near_minerals, key=lambda mf: mf.mineral_contents)
                    if near_minerals
                    else ai.mineral_field.closest_to(oc.position)
                )
                oc(AbilityId.CALLDOWNMULE_CALLDOWNMULE, target_mf)

    def _manage_depots(self) -> None:
        ai = self.ai
        enemy_ground = ai.enemy_units.filter(lambda u: not u.is_flying)
        for depot in ai.structures(UnitTypeId.SUPPLYDEPOT).ready:
            if not enemy_ground.closer_than(8.0, depot.position):
                depot(AbilityId.MORPH_SUPPLYDEPOT_LOWER)
        for depot in ai.structures(UnitTypeId.SUPPLYDEPOTLOWERED).ready:
            if enemy_ground.closer_than(8.0, depot.position):
                if not ai.units.filter(
                    lambda u: not u.is_flying and u.distance_to(depot) < 1.3
                ):
                    depot(AbilityId.MORPH_SUPPLYDEPOT_RAISE)
