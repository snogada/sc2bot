"""Pure burnysc2 Zerg Hatch First (16/18/17) -> Roach / Ravager / Hydralisk build order."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2
from sc2.unit import Unit

if TYPE_CHECKING:
    from sc2.bot_ai import BotAI

MAX_WORKERS: int = 62
TARGET_ROACHES_BEFORE_HYDRA: int = 6
MAX_QUEENS_PER_BASE: int = 1
MAX_RAVAGERS: int = 4

EVO_UPGRADES: tuple[UpgradeId, ...] = (
    UpgradeId.ZERGMISSILEWEAPONSLEVEL1,
    UpgradeId.ZERGGROUNDARMORSLEVEL1,
    UpgradeId.ZERGMISSILEWEAPONSLEVEL2,
    UpgradeId.ZERGGROUNDARMORSLEVEL2,
)

HYDRA_UPGRADES: tuple[UpgradeId, ...] = (
    UpgradeId.EVOLVEGROOVEDSPINES,
    UpgradeId.EVOLVEMUSCULARAUGMENTS,
)


class ZergBuildOrder:
    """Runs the classic Hatch First (16 Hatch / 18 Gas / 17 Pool) -> Roach/Ravager/Hydra."""

    def __init__(self, ai: "BotAI") -> None:
        self.ai = ai
        self.opening_phase_logged: set[str] = set()

    async def execute(self) -> None:
        self._inject_larva()
        await self._manage_upgrades()

        if await self._run_hatch_first_opening():
            return

        await self._run_midgame_macro()

    # ------------------------------------------------------------------
    # Helpers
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

    def _townhall_count(self) -> int:
        return self.ai.townhalls.amount + self._pending_worker_builds(
            UnitTypeId.HATCHERY
        )

    def _log_once(self, tag: str, message: str) -> None:
        if tag not in self.opening_phase_logged:
            self.opening_phase_logged.add(tag)
            print(f"[ZERG {self.ai.time_formatted}] {message}", flush=True)

    async def _build_structure(self, structure_type: UnitTypeId) -> bool:
        ai = self.ai
        if self._pending_worker_builds(structure_type) >= 1 or not ai.workers:
            return False
        near = ai.start_location.towards(ai.game_info.map_center, 5.0)
        pos: Optional[Point2] = await ai.find_placement(
            structure_type, near=near, max_distance=16, placement_step=2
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
        if self._count(UnitTypeId.EXTRACTOR) >= target_gas:
            return False
        if self._pending_worker_builds(UnitTypeId.EXTRACTOR) >= 1:
            return False
        if ai.minerals < 25:
            return False

        existing = ai.gas_buildings
        for th in ai.townhalls:
            if th.build_progress < 0.9:
                continue
            for geyser in ai.vespene_geyser.closer_than(10.0, th):
                if existing.closer_than(1.0, geyser):
                    continue
                worker = ai.select_build_worker(geyser.position)
                if worker is not None:
                    worker.build_gas(geyser)
                    return True
        return False

    def _auto_overlord(self) -> bool:
        ai = self.ai
        if ai.supply_cap >= 200:
            return False
        pending = int(ai.already_pending(UnitTypeId.OVERLORD))
        threshold = 2 if ai.supply_used < 24 else 4 if ai.supply_used < 48 else 8
        max_pending = 1 if ai.supply_used < 48 else 2
        if ai.supply_left <= threshold and pending < max_pending:
            if ai.larva and ai.can_afford(UnitTypeId.OVERLORD):
                ai.train(UnitTypeId.OVERLORD)
                return True
        return False

    def _train_queens(self, target_count: int) -> None:
        ai = self.ai
        if not ai.structures(UnitTypeId.SPAWNINGPOOL).ready:
            return
        total_queens = ai.units(UnitTypeId.QUEEN).amount + int(
            ai.already_pending(UnitTypeId.QUEEN)
        )
        if total_queens >= target_count:
            return
        for th in ai.townhalls.ready.idle:
            if ai.can_afford(UnitTypeId.QUEEN):
                th.train(UnitTypeId.QUEEN)
                self._log_once("queen1", "Queen started")
                return

    def _inject_larva(self) -> None:
        ai = self.ai
        ready_ths = ai.townhalls.ready
        if not ready_ths:
            return
        for queen in ai.units(UnitTypeId.QUEEN).idle:
            if queen.energy < 25:
                continue
            th = ready_ths.closest_to(queen.position)
            queen(AbilityId.EFFECT_INJECTLARVA, th)

    def _has_threats_near_base(self) -> bool:
        ai = self.ai
        if not ai.townhalls or not ai.enemy_units:
            return False
        return bool(
            ai.enemy_units.filter(
                lambda e: not e.is_cloaked
                and any(e.distance_to(th) <= 22.0 for th in ai.townhalls)
            )
        )

    # ------------------------------------------------------------------
    # Opening: 13 Overlord -> 16 Hatch -> 18 Gas -> 17 Pool -> Queens/Lings
    # ------------------------------------------------------------------
    async def _run_hatch_first_opening(self) -> bool:
        ai = self.ai
        supply = ai.supply_used
        townhalls = self._townhall_count()
        extractors = self._count(UnitTypeId.EXTRACTOR)
        pools = self._count(UnitTypeId.SPAWNINGPOOL)
        warrens = self._count(UnitTypeId.ROACHWARREN)

        if townhalls >= 2 and extractors >= 1 and pools >= 1 and warrens >= 1:
            self._log_once("opening_done", "Hatch First complete -> Roach/Ravager/Hydra")
            return False

        # 13 Overlord
        if supply >= 13 and ai.supply_cap <= 14 and ai.already_pending(UnitTypeId.OVERLORD) == 0:
            if ai.larva and ai.can_afford(UnitTypeId.OVERLORD):
                ai.train(UnitTypeId.OVERLORD)
                self._log_once("ov1", "13 Overlord")
            return True

        self._auto_overlord()

        # 16 Natural Hatchery
        if townhalls < 2:
            if supply >= 16 and ai.can_afford(UnitTypeId.HATCHERY):
                self._log_once("nat_hatch", "16 Natural Hatchery")
                await ai.expand_now()
            elif supply < 16 and ai.larva and ai.can_afford(UnitTypeId.DRONE):
                ai.train(UnitTypeId.DRONE)
            return True

        # 18 Extractor (#1)
        if extractors == 0:
            if supply >= 17 and await self._build_gas(1):
                self._log_once("gas1", "18 Extractor")
            elif ai.larva and ai.can_afford(UnitTypeId.DRONE) and ai.supply_workers < 19:
                ai.train(UnitTypeId.DRONE)
            return True

        # 17 Spawning Pool
        if pools == 0:
            if ai.can_afford(UnitTypeId.SPAWNINGPOOL):
                if await self._build_structure(UnitTypeId.SPAWNINGPOOL):
                    self._log_once("pool1", "17 Spawning Pool")
            return True

        # Once Pool finishes: Queens + 4 Zerglings + Roach Warren
        if ai.structures(UnitTypeId.SPAWNINGPOOL).ready:
            self._train_queens(min(2, ai.townhalls.ready.amount))

            lings = ai.units(UnitTypeId.ZERGLING).amount + int(
                ai.already_pending(UnitTypeId.ZERGLING)
            )
            if lings < 4 and ai.larva and ai.can_afford(UnitTypeId.ZERGLING):
                ai.train(UnitTypeId.ZERGLING)

            if warrens == 0 and supply >= 26 and ai.can_afford(UnitTypeId.ROACHWARREN):
                if await self._build_structure(UnitTypeId.ROACHWARREN):
                    self._log_once("rw1", "Roach Warren")
                return True

        # Keep droning through opening.
        if (
            ai.supply_workers + int(ai.already_pending(UnitTypeId.DRONE)) < 28
            and ai.larva
            and ai.can_afford(UnitTypeId.DRONE)
        ):
            ai.train(UnitTypeId.DRONE)
        return True

    # ------------------------------------------------------------------
    # Mid/late game: 3-base economy, Lair, Hydra Den, Evo, Roach/Ravager/Hydra
    # ------------------------------------------------------------------
    async def _run_midgame_macro(self) -> None:
        ai = self.ai
        num_th = self._townhall_count()
        under_attack = self._has_threats_near_base()

        self._auto_overlord()
        self._train_queens(min(4, max(2, num_th * MAX_QUEENS_PER_BASE + 1)))

        # Gas scaling
        target_gas = 3 if num_th < 3 else min(6, num_th * 2)
        if not under_attack and ai.minerals >= 25:
            await self._build_gas(target_gas)

        # 3rd Hatchery once 2-base economy rolls
        if not under_attack and num_th < 3 and ai.supply_used >= 44 and ai.can_afford(
            UnitTypeId.HATCHERY
        ):
            self._log_once("hatch3", "3rd Hatchery")
            await ai.expand_now()
            return

        # Lair
        has_lair = (
            ai.structures(UnitTypeId.LAIR).amount > 0
            or ai.structures(UnitTypeId.HIVE).amount > 0
            or any(th.is_transforming for th in ai.townhalls)
        )
        if not has_lair and ai.structures(UnitTypeId.SPAWNINGPOOL).ready:
            if ai.can_afford(UnitTypeId.LAIR):
                idle_h = ai.townhalls.of_type(UnitTypeId.HATCHERY).ready.idle
                if idle_h:
                    idle_h.first(AbilityId.UPGRADETOLAIR_LAIR)
                    self._log_once("lair", "Lair")

        # Hydralisk Den once Lair is ready
        if (
            ai.structures(UnitTypeId.LAIR).ready
            or ai.structures(UnitTypeId.HIVE).ready
        ):
            if self._count(UnitTypeId.HYDRALISKDEN) == 0 and ai.can_afford(
                UnitTypeId.HYDRALISKDEN
            ):
                if await self._build_structure(UnitTypeId.HYDRALISKDEN):
                    self._log_once("hydra_den", "Hydralisk Den")

        # Evolution Chamber for +1/+1 -> +2/+2
        if (
            not under_attack
            and self._count(UnitTypeId.EVOLUTIONCHAMBER) == 0
            and ai.supply_used >= 50
            and ai.can_afford(UnitTypeId.EVOLUTIONCHAMBER)
        ):
            if await self._build_structure(UnitTypeId.EVOLUTIONCHAMBER):
                self._log_once("evo1", "Evolution Chamber")

        # Extra macro hatch if banking heavily on minerals
        if not under_attack and ai.minerals >= 650 and num_th < 4:
            if await self._build_structure(UnitTypeId.HATCHERY):
                self._log_once("macro_hatch", "Macro Hatchery")

        # Morph a few Roaches into Ravagers for Corrosive Bile.
        ravagers = ai.units(UnitTypeId.RAVAGER).amount + int(
            ai.already_pending(UnitTypeId.RAVAGER)
        )
        roaches = ai.units(UnitTypeId.ROACH)
        if (
            ravagers < MAX_RAVAGERS
            and roaches.amount >= 5
            and ai.can_afford(UnitTypeId.RAVAGER)
        ):
            roaches.first(AbilityId.MORPHTORAVAGER_RAVAGER)

        # Larva priority: Drones when safe & below target, else Hydra/Roach/Ling.
        target_workers = min(MAX_WORKERS, max(28, num_th * 20))
        current_workers = ai.supply_workers + int(ai.already_pending(UnitTypeId.DRONE))
        if (
            not under_attack
            and current_workers < target_workers
            and ai.larva
            and ai.can_afford(UnitTypeId.DRONE)
            and (ai.units(UnitTypeId.ROACH).amount >= 4 or current_workers < 32)
        ):
            ai.train(UnitTypeId.DRONE)

        self._produce_army()

    def _produce_army(self) -> None:
        ai = self.ai
        if not ai.larva:
            return

        has_hydra_den = bool(ai.structures(UnitTypeId.HYDRALISKDEN).ready)
        has_warren = bool(ai.structures(UnitTypeId.ROACHWARREN).ready)
        roaches = ai.units(UnitTypeId.ROACH).amount + int(
            ai.already_pending(UnitTypeId.ROACH)
        )
        hydras = ai.units(UnitTypeId.HYDRALISK).amount + int(
            ai.already_pending(UnitTypeId.HYDRALISK)
        )

        # Mix roughly 50% Roach / 50% Hydra once Hydra Den is ready.
        for _ in range(min(3, ai.larva.amount)):
            if has_hydra_den and hydras <= roaches and ai.can_afford(UnitTypeId.HYDRALISK):
                ai.train(UnitTypeId.HYDRALISK)
                hydras += 1
            elif has_warren and ai.can_afford(UnitTypeId.ROACH):
                ai.train(UnitTypeId.ROACH)
                roaches += 1
            elif (
                ai.structures(UnitTypeId.SPAWNINGPOOL).ready
                and ai.minerals >= 200
                and ai.can_afford(UnitTypeId.ZERGLING)
            ):
                ai.train(UnitTypeId.ZERGLING)
            else:
                break

    # ------------------------------------------------------------------
    # Upgrades: Ling Speed, Roach Speed, Hydra Range/Speed, +1/+1/+2/+2
    # ------------------------------------------------------------------
    async def _manage_upgrades(self) -> None:
        ai = self.ai

        for pool in ai.structures(UnitTypeId.SPAWNINGPOOL).ready.idle:
            if (
                ai.already_pending_upgrade(UpgradeId.ZERGLINGMOVEMENTSPEED) == 0
                and ai.can_afford(UpgradeId.ZERGLINGMOVEMENTSPEED)
            ):
                pool.research(UpgradeId.ZERGLINGMOVEMENTSPEED)
                self._log_once("upg_ling_speed", "Researching ZERGLINGMOVEMENTSPEED")

        for warren in ai.structures(UnitTypeId.ROACHWARREN).ready.idle:
            if (
                ai.already_pending_upgrade(UpgradeId.GLIALRECONSTITUTION) == 0
                and ai.can_afford(UpgradeId.GLIALRECONSTITUTION)
            ):
                abilities = await ai.get_available_abilities(warren)
                ab = ai.game_data.upgrades[
                    UpgradeId.GLIALRECONSTITUTION.value
                ].research_ability.exact_id
                if ab in abilities:
                    warren.research(UpgradeId.GLIALRECONSTITUTION)
                    self._log_once("upg_roach_speed", "Researching GLIALRECONSTITUTION")

        for den in ai.structures(UnitTypeId.HYDRALISKDEN).ready.idle:
            abilities = await ai.get_available_abilities(den)
            for upg in HYDRA_UPGRADES:
                if ai.already_pending_upgrade(upg) == 0 and ai.can_afford(upg):
                    ab = ai.game_data.upgrades[upg.value].research_ability.exact_id
                    if ab in abilities:
                        den.research(upg)
                        self._log_once(f"upg_{upg.name}", f"Researching {upg.name}")
                        break

        for evo in ai.structures(UnitTypeId.EVOLUTIONCHAMBER).ready.idle:
            abilities = await ai.get_available_abilities(evo)
            for upg in EVO_UPGRADES:
                if ai.already_pending_upgrade(upg) == 0 and ai.can_afford(upg):
                    ab = ai.game_data.upgrades[upg.value].research_ability.exact_id
                    if ab in abilities:
                        evo.research(upg)
                        self._log_once(f"upg_{upg.name}", f"Researching {upg.name}")
                        break
