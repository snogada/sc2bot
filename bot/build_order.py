"""Textbook Terran Reaper Fast Expand (1-1-1) -> Bio + Tank (MMM+Tank) build order."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ares.behaviors.macro import (
    AutoSupply,
    BuildStructure,
    BuildWorkers,
    ExpansionController,
    GasBuildingController,
    MacroPlan,
    SpawnController,
    UpgradeCCs,
)
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.unit import Unit
from sc2.units import Units

if TYPE_CHECKING:
    from ares import AresBot

# Target Bio + Tank army composition (proportions sum to 1.0)
ARMY_COMPOSITION: dict[UnitTypeId, dict[str, float | int]] = {
    UnitTypeId.MEDIVAC: {"proportion": 0.14, "priority": 0},
    UnitTypeId.SIEGETANK: {"proportion": 0.22, "priority": 1},
    UnitTypeId.MARAUDER: {"proportion": 0.22, "priority": 2},
    UnitTypeId.MARINE: {"proportion": 0.42, "priority": 3},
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


class TerranBuildOrder:
    """Runs the classic Reaper Fast Expand (14/16/16/19/20) into MMM+Tank."""

    def __init__(self, ai: "AresBot") -> None:
        self.ai = ai
        self.reaper_queued: bool = False
        self.opening_phase_logged: set[str] = set()

    async def execute(self) -> None:
        ai = self.ai
        self._manage_depots()
        self._call_down_mules()
        await self._manage_upgrades()

        # Always keep track of structures that still need an addon attached so
        # SpawnController leaves them idle long enough to build it.
        reserved_for_addon: set[int] = self._build_addons()

        # Use explicit opening sequence first so timings stay crisp.
        if self._run_rfe_opening(reserved_for_addon):
            return

        # Transition smoothly into mid/late-game MMM+Tank macro.
        self._run_midgame_macro(reserved_for_addon)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _count(self, unit_type: UnitTypeId) -> int:
        ai = self.ai
        return (
            ai.structures(unit_type).amount
            + ai.not_started_but_in_building_tracker(unit_type)
        )

    def _can_afford_soon(self, unit_type: UnitTypeId, mineral_margin: int = 0) -> bool:
        cost = self.ai.calculate_cost(unit_type)
        return (
            self.ai.minerals >= max(0, cost.minerals - mineral_margin)
            and self.ai.vespene >= cost.vespene
        )

    def _ready_depots_count(self) -> int:
        return (
            self.ai.structures(UnitTypeId.SUPPLYDEPOT).amount
            + self.ai.structures(UnitTypeId.SUPPLYDEPOTLOWERED).amount
            + self.ai.not_started_but_in_building_tracker(UnitTypeId.SUPPLYDEPOT)
        )

    def _log_once(self, tag: str, message: str) -> None:
        if tag not in self.opening_phase_logged:
            self.opening_phase_logged.add(tag)
            print(f"[BUILD {self.ai.time_formatted}] {message}", flush=True)

    # ------------------------------------------------------------------
    # Opening: 14 Depot -> 16 Rax -> 16 Gas -> 19 OC+Reaper -> 20 Expand
    #          -> 21 Depot -> 22 Reactor -> 24 Factory+Gas -> Starport
    # ------------------------------------------------------------------
    def _run_rfe_opening(self, reserved_for_addon: set[int]) -> bool:
        ai = self.ai
        supply = ai.supply_used
        depots = self._ready_depots_count()
        rax = self._count(UnitTypeId.BARRACKS)
        gas = self._count(UnitTypeId.REFINERY)
        townhalls = (
            ai.townhalls.amount
            + ai.not_started_but_in_building_tracker(UnitTypeId.COMMANDCENTER)
        )
        factories = self._count(UnitTypeId.FACTORY)
        starports = self._count(UnitTypeId.STARPORT)

        # Exit opening once 1-1-1 + natural CC are all started.
        if townhalls >= 2 and factories >= 1 and starports >= 1 and self.reaper_queued:
            self._log_once("opening_done", "RFE 1-1-1 opening complete -> MMM+Tank")
            return False

        # Always keep making SCVs during the opening up to natural saturation,
        # but stop queuing on the main CC when Barracks is almost done so 19 OC starts cleanly.
        rax_list = ai.structures(UnitTypeId.BARRACKS)
        rax_almost_done = bool(rax_list) and any(r.build_progress >= 0.82 for r in rax_list)
        has_oc_or_morphing = ai.structures(
            UnitTypeId.ORBITALCOMMAND
        ).amount > 0 or any(th.is_transforming for th in ai.townhalls)
        hold_for_oc = rax_almost_done and not has_oc_or_morphing
        hold_for_depot = depots == 0 and supply >= 14 and ai.minerals < 100

        if ai.supply_workers < 24:
            if ai.can_afford(UnitTypeId.SCV) and ai.townhalls.ready.idle:
                if not hold_for_oc and not hold_for_depot:
                    ai.register_behavior(BuildWorkers(to_count=24))

        # 14 Supply Depot
        if depots == 0 and supply >= 14:
            if self._can_afford_soon(UnitTypeId.SUPPLYDEPOT, mineral_margin=20):
                self._log_once("depot1", "14 Supply Depot")
                ai.register_behavior(
                    BuildStructure(ai.start_location, UnitTypeId.SUPPLYDEPOT)
                )
            return True

        # 16 Barracks
        if depots >= 1 and rax == 0:
            if supply >= 15 and self._can_afford_soon(
                UnitTypeId.BARRACKS, mineral_margin=25
            ):
                self._log_once("rax1", "16 Barracks")
                ai.register_behavior(
                    BuildStructure(
                        ai.start_location,
                        UnitTypeId.BARRACKS,
                        tech_progress_check=0.0,
                    )
                )
            return True

        # 16 Refinery (#1)
        if rax >= 1 and gas == 0:
            if self._can_afford_soon(UnitTypeId.REFINERY, mineral_margin=15):
                self._log_once("gas1", "16 Refinery")
                ai.register_behavior(GasBuildingController(to_count=1))
            return True

        # When Barracks completes: Orbital Command + Reaper #1
        ready_rax = ai.structures(UnitTypeId.BARRACKS).ready
        if ready_rax:
            has_oc_or_morphing = ai.structures(
                UnitTypeId.ORBITALCOMMAND
            ).amount > 0 or any(
                th.is_transforming for th in ai.townhalls
            )
            if not has_oc_or_morphing:
                idle_ccs = ai.townhalls.of_type(UnitTypeId.COMMANDCENTER).ready.idle
                if idle_ccs and ai.can_afford(UnitTypeId.ORBITALCOMMAND):
                    idle_ccs.first(AbilityId.UPGRADETOORBITAL_ORBITALCOMMAND)
                    self._log_once("oc1", "19 Orbital Command")
                # Also start Reaper immediately if we have gas for it.
                if not self.reaper_queued:
                    self._try_train_first_reaper(ready_rax)
                return True

            if not self.reaper_queued:
                if self._try_train_first_reaper(ready_rax):
                    return True

        # 20 Natural Expansion (Fast Expand — wait briefly if 19 OC is ready to start)
        if townhalls < 2:
            if hold_for_oc:
                return True
            if ai.can_afford(UnitTypeId.COMMANDCENTER):
                self._log_once("nat_cc", "20 Natural Command Center")
                ai.register_behavior(ExpansionController(to_count=2))
            return True

        # 21 Supply Depot #2
        if depots < 2:
            if self._can_afford_soon(UnitTypeId.SUPPLYDEPOT, mineral_margin=20):
                self._log_once("depot2", "21 Supply Depot")
                ai.register_behavior(
                    BuildStructure(ai.start_location, UnitTypeId.SUPPLYDEPOT)
                )
            return True

        # Keep supply unblocked for the rest of the opening.
        ai.register_behavior(AutoSupply(base_location=ai.start_location))

        # 24 Factory + Gas #2
        if factories == 0:
            if self._can_afford_soon(UnitTypeId.FACTORY, mineral_margin=20):
                self._log_once("fac1", "24 Factory")
                ai.register_behavior(
                    BuildStructure(ai.start_location, UnitTypeId.FACTORY)
                )
            if gas < 2 and ai.minerals >= 75:
                self._log_once("gas2", "Refinery #2")
                ai.register_behavior(GasBuildingController(to_count=2))
            return True

        if gas < 2 and ai.minerals >= 75:
            ai.register_behavior(GasBuildingController(to_count=2))

        # Starport once Factory completes
        if ai.structures(UnitTypeId.FACTORY).ready and starports == 0:
            if self._can_afford_soon(UnitTypeId.STARPORT, mineral_margin=20):
                self._log_once("sp1", "Starport")
                ai.register_behavior(
                    BuildStructure(ai.start_location, UnitTypeId.STARPORT)
                )
            return True

        # While waiting on Factory/Starport to finish, keep making Marines.
        if ready_rax and ai.minerals >= 100:
            ai.register_behavior(
                SpawnController(
                    army_composition_dict={
                        UnitTypeId.MARINE: {"proportion": 1.0, "priority": 0}
                    },
                    ignored_build_from_tags=reserved_for_addon,
                )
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
    def _run_midgame_macro(self, reserved_for_addon: set[int]) -> None:
        ai = self.ai
        num_th = (
            ai.townhalls.amount
            + ai.not_started_but_in_building_tracker(UnitTypeId.COMMANDCENTER)
        )
        target_workers = min(MAX_WORKERS, max(24, num_th * 22))
        target_rax = (
            TARGET_BARRACKS_3BASE if num_th >= 3 else TARGET_BARRACKS_2BASE
        )
        # Keep 2-base gas at 3 until 3rd CC starts (or gas runs low) to avoid banking 500+ gas.
        if num_th >= 3:
            target_gas = min(6, num_th * 2)
        else:
            target_gas = 4 if ai.vespene < 250 else 3
        target_factories = 2 if (ai.vespene >= 300 or num_th >= 3) else 1

        macro = MacroPlan()
        macro.add(AutoSupply(base_location=ai.start_location))
        macro.add(UpgradeCCs(to=UnitTypeId.ORBITALCOMMAND, prioritize=False))
        macro.add(BuildWorkers(to_count=target_workers))

        under_attack = bool(
            ai.townhalls
            and ai.enemy_units.filter(
                lambda e: not e.is_cloaked
                and any(e.distance_to(th) <= 22.0 for th in ai.townhalls)
            )
        )

        # Keep gas balanced with base count and current bank.
        if not under_attack and self._count(UnitTypeId.REFINERY) < target_gas and ai.minerals >= 75:
            macro.add(GasBuildingController(to_count=target_gas))

        # Expand to 3rd base proactively once 2-base production is rolling (pause if under attack).
        if not under_attack and num_th < 3 and ai.supply_used >= 48 and ai.minerals >= 400:
            self._log_once("third_cc", "3rd Command Center")
            macro.add(ExpansionController(to_count=3))

        # Add a 2nd Factory (TechLab) when banking gas so surplus gas becomes Siege Tanks.
        if (
            not under_attack
            and self._count(UnitTypeId.FACTORY) < target_factories
            and ai.can_afford(UnitTypeId.FACTORY)
        ):
            self._log_once("fac2", "2nd Factory (gas sink -> Siege Tanks)")
            macro.add(
                BuildStructure(
                    base_location=ai.start_location,
                    structure_id=UnitTypeId.FACTORY,
                    to_count=target_factories,
                )
            )

        # Scale Barracks up to 3 (2-base) -> 5 (3-base).
        if self._count(UnitTypeId.BARRACKS) < target_rax and ai.minerals >= 150:
            macro.add(
                BuildStructure(
                    base_location=ai.start_location,
                    structure_id=UnitTypeId.BARRACKS,
                    to_count=target_rax,
                )
            )

        # Engineering Bay after 2 Barracks for +1/+1 infantry upgrades.
        if (
            self._count(UnitTypeId.BARRACKS) >= 2
            and self._count(UnitTypeId.ENGINEERINGBAY) == 0
            and ai.minerals >= 125
        ):
            macro.add(
                BuildStructure(
                    base_location=ai.start_location,
                    structure_id=UnitTypeId.ENGINEERINGBAY,
                    to_count=1,
                )
            )

        # Armory after +1/+1 starts so +2/+2 unlocks cleanly.
        ebay_done = ai.already_pending_upgrade(
            UpgradeId.TERRANINFANTRYWEAPONSLEVEL1
        ) > 0
        if (
            ebay_done
            and self._count(UnitTypeId.ARMORY) == 0
            and ai.minerals >= 150
            and ai.vespene >= 100
        ):
            macro.add(
                BuildStructure(
                    base_location=ai.start_location,
                    structure_id=UnitTypeId.ARMORY,
                    to_count=1,
                )
            )

        # Continuous MMM+Tank production.
        macro.add(
            SpawnController(
                army_composition_dict=ARMY_COMPOSITION,
                ignored_build_from_tags=reserved_for_addon,
            )
        )

        # Spend excess minerals on extra Barracks if banking heavily.
        if ai.minerals >= 550 and self._count(UnitTypeId.BARRACKS) < 7:
            macro.add(
                BuildStructure(
                    base_location=ai.start_location,
                    structure_id=UnitTypeId.BARRACKS,
                    to_count=7,
                    max_on_route=2,
                )
            )

        ai.register_behavior(macro)

    # ------------------------------------------------------------------
    # Addons: 1st Rax Reactor, next 2 Rax TechLab, rest Reactor
    #         Factory TechLab (Tanks), Starport Reactor (Medivacs)
    # ------------------------------------------------------------------
    def _build_addons(self) -> set[int]:
        ai = self.ai
        reserved: set[int] = set()

        # Barracks addons (only after Reaper is queued so we don't block 19 Reaper)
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
                # First addon is Reactor (for fast Marines), next two are TechLabs
                # (for Stim/Combat Shield/Concussive + Marauders), then Reactors.
                want_reactor = rax_reactors == 0 or rax_techlabs >= TARGET_BARRACKS_TECHLABS
                if want_reactor:
                    if ai.can_afford(UnitTypeId.BARRACKSREACTOR):
                        rax.build(UnitTypeId.BARRACKSREACTOR)
                        rax_reactors += 1
                else:
                    if ai.can_afford(UnitTypeId.BARRACKSTECHLAB):
                        rax.build(UnitTypeId.BARRACKSTECHLAB)
                        rax_techlabs += 1

        # Factory -> TechLab for Siege Tanks
        for fac in ai.structures(UnitTypeId.FACTORY).ready:
            if fac.has_add_on or fac.is_flying:
                continue
            reserved.add(fac.tag)
            if fac.is_idle and ai.can_afford(UnitTypeId.FACTORYTECHLAB):
                fac.build(UnitTypeId.FACTORYTECHLAB)

        # Starport -> Reactor for double Medivacs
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
                    research_ability = self._ebay_ability(upg)
                    if research_ability in abilities:
                        ebay.research(upg)
                        self._log_once(f"upg_{upg.name}", f"Researching {upg.name}")
                        break

    @staticmethod
    def _ebay_ability(upg: UpgradeId) -> AbilityId:
        mapping = {
            UpgradeId.TERRANINFANTRYWEAPONSLEVEL1: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYWEAPONSLEVEL1,
            UpgradeId.TERRANINFANTRYARMORSLEVEL1: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYARMORLEVEL1,
            UpgradeId.TERRANINFANTRYWEAPONSLEVEL2: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYWEAPONSLEVEL2,
            UpgradeId.TERRANINFANTRYARMORSLEVEL2: AbilityId.ENGINEERINGBAYRESEARCH_TERRANINFANTRYARMORLEVEL2,
        }
        return mapping[upg]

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
