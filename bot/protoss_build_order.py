"""Pure burnysc2 Protoss Gate Expand (14/16/17/20/20) -> Chargelot / Immortal / Stalker."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.ids.upgrade_id import UpgradeId
from sc2.position import Point2

if TYPE_CHECKING:
    from sc2.bot_ai import BotAI

MAX_WORKERS: int = 60
TARGET_GATES_2BASE: int = 4
TARGET_GATES_3BASE: int = 7

TWILIGHT_UPGRADES: tuple[UpgradeId, ...] = (
    UpgradeId.CHARGE,
    UpgradeId.BLINKTECH,
)

FORGE_UPGRADES: tuple[UpgradeId, ...] = (
    UpgradeId.PROTOSSGROUNDWEAPONSLEVEL1,
    UpgradeId.PROTOSSGROUNDARMORSLEVEL1,
    UpgradeId.PROTOSSGROUNDWEAPONSLEVEL2,
    UpgradeId.PROTOSSGROUNDARMORSLEVEL2,
)


class ProtossBuildOrder:
    """Runs the classic Gate Expand (14 Pylon / 16 Gate / 17 Gas / 20 Nexus / 20 Core)."""

    def __init__(self, ai: "BotAI") -> None:
        self.ai = ai
        self.opening_phase_logged: set[str] = set()

    async def execute(self) -> None:
        self._chrono_boost()
        await self._manage_upgrades()

        if await self._run_gate_expand_opening():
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

    def _gate_count(self) -> int:
        ai = self.ai
        return (
            ai.structures(UnitTypeId.GATEWAY).amount
            + ai.structures(UnitTypeId.WARPGATE).amount
            + self._pending_worker_builds(UnitTypeId.GATEWAY)
        )

    def _townhall_count(self) -> int:
        return self.ai.townhalls.amount + self._pending_worker_builds(UnitTypeId.NEXUS)

    def _log_once(self, tag: str, message: str) -> None:
        if tag not in self.opening_phase_logged:
            self.opening_phase_logged.add(tag)
            print(f"[PROTOSS {self.ai.time_formatted}] {message}", flush=True)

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

    async def _build_structure(
        self, structure_type: UnitTypeId, near: Optional[Point2] = None
    ) -> bool:
        ai = self.ai
        if self._pending_worker_builds(structure_type) >= 1 or not ai.workers:
            return False

        if structure_type == UnitTypeId.PYLON:
            target_near = near or ai.start_location.towards(ai.game_info.map_center, 5.0)
            pos = await ai.find_placement(
                structure_type, near=target_near, max_distance=16, placement_step=2
            )
        else:
            pylons = ai.structures(UnitTypeId.PYLON).ready
            if not pylons:
                return False
            anchor = near or pylons.closest_to(ai.game_info.map_center).position
            pos = await ai.find_placement(
                structure_type, near=anchor, max_distance=12, placement_step=2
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
        if self._count(UnitTypeId.ASSIMILATOR) >= target_gas:
            return False
        if self._pending_worker_builds(UnitTypeId.ASSIMILATOR) >= 1:
            return False
        if ai.minerals < 75:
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

    async def _auto_pylon(self) -> bool:
        ai = self.ai
        if ai.supply_cap >= 200:
            return False
        pending = (
            ai.structures(UnitTypeId.PYLON).not_ready.amount
            + self._pending_worker_builds(UnitTypeId.PYLON)
        )
        production_count = (
            self._gate_count() + ai.structures(UnitTypeId.ROBOTICSFACILITY).ready.amount
        )
        threshold = 4 if ai.supply_used < 40 else min(16, 4 + production_count * 2)
        max_pending = 1 if ai.supply_used < 60 else 2
        if ai.supply_left <= threshold and pending < max_pending:
            if ai.can_afford(UnitTypeId.PYLON):
                near = None
                if ai.townhalls.amount >= 2:
                    natural = ai.townhalls.furthest_to(ai.start_location)
                    near = natural.position.towards(ai.game_info.map_center, 5.0)
                return await self._build_structure(UnitTypeId.PYLON, near=near)
        return False

    def _build_workers(self, target_count: int) -> None:
        ai = self.ai
        if ai.supply_workers + int(ai.already_pending(UnitTypeId.PROBE)) >= target_count:
            return
        if not ai.can_afford(UnitTypeId.PROBE):
            return
        for nexus in ai.townhalls.ready.idle:
            nexus.train(UnitTypeId.PROBE)
            return

    def _chrono_boost(self) -> None:
        ai = self.ai
        nexuses = ai.townhalls.ready.filter(lambda n: n.energy >= 50)
        if not nexuses:
            return

        # Prioritize busy tech/research buildings, then Robo/Gates, then Probe production.
        targets = (
            ai.structures(UnitTypeId.CYBERNETICSCORE).ready.filter(lambda s: not s.is_idle)
            + ai.structures(UnitTypeId.TWILIGHTCOUNCIL).ready.filter(lambda s: not s.is_idle)
            + ai.structures(UnitTypeId.FORGE).ready.filter(lambda s: not s.is_idle)
            + ai.structures(UnitTypeId.ROBOTICSFACILITY).ready.filter(lambda s: not s.is_idle)
            + ai.structures(UnitTypeId.GATEWAY).ready.filter(lambda s: not s.is_idle)
            + ai.townhalls.ready.filter(lambda n: not n.is_idle)
        )
        if not targets:
            return

        target = targets.first
        nexus = nexuses.first
        nexus(AbilityId.EFFECT_CHRONOBOOSTENERGYCOST, target)

    # ------------------------------------------------------------------
    # Opening: 14 Pylon -> 16 Gate -> 17 Gas -> 20 Nexus -> 20 Cyber Core
    # ------------------------------------------------------------------
    async def _run_gate_expand_opening(self) -> bool:
        ai = self.ai
        supply = ai.supply_used
        pylons = self._count(UnitTypeId.PYLON)
        gates = self._gate_count()
        gas = self._count(UnitTypeId.ASSIMILATOR)
        townhalls = self._townhall_count()
        cores = self._count(UnitTypeId.CYBERNETICSCORE)

        if townhalls >= 2 and cores >= 1 and gas >= 2 and pylons >= 2:
            self._log_once("opening_done", "Gate Expand complete -> Chargelot/Immortal/Stalker")
            return False

        self._build_workers(24)

        # 14 Pylon
        if pylons == 0 and supply >= 14:
            if ai.can_afford(UnitTypeId.PYLON):
                if await self._build_structure(UnitTypeId.PYLON):
                    self._log_once("pylon1", "14 Pylon")
            return True

        # 16 Gateway
        if pylons >= 1 and gates == 0:
            if ai.structures(UnitTypeId.PYLON).ready and ai.can_afford(UnitTypeId.GATEWAY):
                if await self._build_structure(UnitTypeId.GATEWAY):
                    self._log_once("gate1", "16 Gateway")
            return True

        # 17 Assimilator (#1)
        if gates >= 1 and gas == 0:
            if await self._build_gas(1):
                self._log_once("gas1", "17 Assimilator")
            return True

        # 20 Natural Nexus
        if townhalls < 2:
            if ai.can_afford(UnitTypeId.NEXUS):
                self._log_once("nat_nexus", "20 Natural Nexus")
                await ai.expand_now()
            return True

        # 20 Cybernetics Core
        if cores == 0:
            if ai.structures(UnitTypeId.GATEWAY).ready and ai.can_afford(
                UnitTypeId.CYBERNETICSCORE
            ):
                if await self._build_structure(UnitTypeId.CYBERNETICSCORE):
                    self._log_once("core1", "20 Cybernetics Core")
            return True

        # 21 Assimilator #2 + 22 Pylon
        if gas < 2 and await self._build_gas(2):
            self._log_once("gas2", "21 Assimilator #2")
        await self._auto_pylon()
        if pylons < 2 and ai.can_afford(UnitTypeId.PYLON):
            if await self._build_structure(UnitTypeId.PYLON):
                self._log_once("pylon2", "22 Pylon")

        # Start first Stalker when Core finishes.
        if ai.structures(UnitTypeId.CYBERNETICSCORE).ready:
            await self._produce_army()
        return True

    # ------------------------------------------------------------------
    # Mid/late game: 3-base economy, Robo, Twilight, Forge, Warp-in CIA
    # ------------------------------------------------------------------
    async def _run_midgame_macro(self) -> None:
        ai = self.ai
        num_th = self._townhall_count()
        under_attack = self._has_threats_near_base()

        await self._auto_pylon()
        target_workers = min(MAX_WORKERS, max(24, num_th * 22))
        self._build_workers(target_workers)

        target_gas = 3 if num_th < 3 else min(6, num_th * 2)
        target_gates = TARGET_GATES_3BASE if num_th >= 3 else TARGET_GATES_2BASE

        if not under_attack:
            await self._build_gas(target_gas)

            # 3rd Nexus once 2-base economy is established.
            if num_th < 3 and ai.supply_used >= 50 and ai.can_afford(UnitTypeId.NEXUS):
                self._log_once("nexus3", "3rd Nexus")
                await ai.expand_now()
                return

        # Robotics Facility for Immortals & Observer.
        if (
            ai.structures(UnitTypeId.CYBERNETICSCORE).ready
            and self._count(UnitTypeId.ROBOTICSFACILITY) == 0
            and ai.can_afford(UnitTypeId.ROBOTICSFACILITY)
        ):
            if await self._build_structure(UnitTypeId.ROBOTICSFACILITY):
                self._log_once("robo1", "Robotics Facility")

        # Twilight Council for Charge & Blink.
        if (
            ai.structures(UnitTypeId.CYBERNETICSCORE).ready
            and self._count(UnitTypeId.TWILIGHTCOUNCIL) == 0
            and ai.supply_used >= 40
            and ai.can_afford(UnitTypeId.TWILIGHTCOUNCIL)
        ):
            if await self._build_structure(UnitTypeId.TWILIGHTCOUNCIL):
                self._log_once("twilight", "Twilight Council")

        # Forge for +1/+1 -> +2/+2.
        if (
            not under_attack
            and self._count(UnitTypeId.FORGE) == 0
            and ai.supply_used >= 46
            and ai.can_afford(UnitTypeId.FORGE)
        ):
            if await self._build_structure(UnitTypeId.FORGE):
                self._log_once("forge1", "Forge")

        # Scale Gateways up to 4 (2-base) -> 7 (3-base).
        if self._gate_count() < target_gates and ai.can_afford(UnitTypeId.GATEWAY):
            await self._build_structure(UnitTypeId.GATEWAY)

        # Extra Gateways when banking minerals heavily.
        if ai.minerals >= 600 and self._gate_count() < 10 and ai.can_afford(
            UnitTypeId.GATEWAY
        ):
            await self._build_structure(UnitTypeId.GATEWAY)

        # Morph idle ready Gateways into Warp Gates once Warp Gate research finishes.
        if ai.already_pending_upgrade(UpgradeId.WARPGATERESEARCH) >= 1.0:
            for gate in ai.structures(UnitTypeId.GATEWAY).ready.idle:
                gate(AbilityId.MORPH_WARPGATE)

        await self._produce_army()

    async def _produce_army(self) -> None:
        ai = self.ai

        # 1) Robotics Facility: 1 Observer (optional) + continuous Immortals.
        obs_count = ai.units(UnitTypeId.OBSERVER).amount + int(
            ai.already_pending(UnitTypeId.OBSERVER)
        )
        for robo in ai.structures(UnitTypeId.ROBOTICSFACILITY).ready.idle:
            if obs_count == 0 and ai.can_afford(UnitTypeId.OBSERVER):
                robo.train(UnitTypeId.OBSERVER)
                obs_count += 1
            elif ai.can_afford(UnitTypeId.IMMORTAL):
                robo.train(UnitTypeId.IMMORTAL)

        # 2) Compute desired Zealot / Stalker mix (slightly Zealot-heavy once Charge is done).
        stalkers = ai.units(UnitTypeId.STALKER).amount + int(
            ai.already_pending(UnitTypeId.STALKER)
        )
        zealots = ai.units(UnitTypeId.ZEALOT).amount + int(
            ai.already_pending(UnitTypeId.ZEALOT)
        )
        charge_done = ai.already_pending_upgrade(UpgradeId.CHARGE) >= 1.0
        has_core = bool(ai.structures(UnitTypeId.CYBERNETICSCORE).ready)

        # Regular Gateways (before Warp Gate finishes)
        for gate in ai.structures(UnitTypeId.GATEWAY).ready.idle:
            if (
                has_core
                and (not charge_done or stalkers < 6 or stalkers * 1.2 < zealots)
                and ai.can_afford(UnitTypeId.STALKER)
            ):
                gate.train(UnitTypeId.STALKER)
                stalkers += 1
            elif ai.can_afford(UnitTypeId.ZEALOT):
                gate.train(UnitTypeId.ZEALOT)
                zealots += 1

        # Warp Gates
        pylons = ai.structures(UnitTypeId.PYLON).ready
        warpgates = ai.structures(UnitTypeId.WARPGATE).ready
        if pylons and warpgates:
            anchor = pylons.closest_to(ai.game_info.map_center).position
            for wg in warpgates:
                abilities = await ai.get_available_abilities(wg)
                want_stalker = has_core and (
                    not charge_done or stalkers < 6 or stalkers * 1.2 < zealots
                )
                if (
                    want_stalker
                    and AbilityId.WARPGATETRAIN_STALKER in abilities
                    and ai.can_afford(UnitTypeId.STALKER)
                ):
                    pos = await ai.find_placement(
                        AbilityId.WARPGATETRAIN_STALKER,
                        anchor.random_on_distance(3.0),
                        placement_step=1,
                    )
                    if pos is not None:
                        wg.warp_in(UnitTypeId.STALKER, pos)
                        stalkers += 1
                elif (
                    AbilityId.WARPGATETRAIN_ZEALOT in abilities
                    and ai.can_afford(UnitTypeId.ZEALOT)
                ):
                    pos = await ai.find_placement(
                        AbilityId.WARPGATETRAIN_ZEALOT,
                        anchor.random_on_distance(3.0),
                        placement_step=1,
                    )
                    if pos is not None:
                        wg.warp_in(UnitTypeId.ZEALOT, pos)
                        zealots += 1

    # ------------------------------------------------------------------
    # Upgrades: Warp Gate -> Charge -> Blink, Forge +1/+1 -> +2/+2
    # ------------------------------------------------------------------
    async def _manage_upgrades(self) -> None:
        ai = self.ai

        for core in ai.structures(UnitTypeId.CYBERNETICSCORE).ready.idle:
            if (
                ai.already_pending_upgrade(UpgradeId.WARPGATERESEARCH) == 0
                and ai.can_afford(UpgradeId.WARPGATERESEARCH)
            ):
                core.research(UpgradeId.WARPGATERESEARCH)
                self._log_once("upg_wg", "Researching WARPGATERESEARCH")

        for tw in ai.structures(UnitTypeId.TWILIGHTCOUNCIL).ready.idle:
            abilities = await ai.get_available_abilities(tw)
            for upg in TWILIGHT_UPGRADES:
                if ai.already_pending_upgrade(upg) == 0:
                    if ai.can_afford(upg):
                        ab = ai.game_data.upgrades[upg.value].research_ability.exact_id
                        if ab in abilities:
                            tw.research(upg)
                            self._log_once(f"upg_{upg.name}", f"Researching {upg.name}")
                    break

        for forge in ai.structures(UnitTypeId.FORGE).ready.idle:
            abilities = await ai.get_available_abilities(forge)
            for upg in FORGE_UPGRADES:
                if ai.already_pending_upgrade(upg) == 0 and ai.can_afford(upg):
                    ab = ai.game_data.upgrades[upg.value].research_ability.exact_id
                    if ab in abilities:
                        forge.research(upg)
                        self._log_once(f"upg_{upg.name}", f"Researching {upg.name}")
                        break
