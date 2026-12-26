"""Minimal Terran AresBot starter."""

from typing import Optional

from ares import AresBot
from ares.behaviors.combat.individual import AMove
from ares.behaviors.macro import (
    AutoSupply,
    BuildStructure,
    BuildWorkers,
    ExpansionController,
    MacroPlan,
    Mining,
    SpawnController,
)
from sc2.ids.unit_typeid import UnitTypeId
from sc2.position import Point2
from sc2.units import Units


class TerranBot(AresBot):
    """Basic Terran macro + marine push bot built on ares-sc2."""

    def __init__(self, game_step_override: Optional[int] = None) -> None:
        super().__init__(game_step_override=game_step_override)
        self.army_comp: dict[UnitTypeId, dict[str, float | int]] = {
            UnitTypeId.MARINE: {"proportion": 1.0, "priority": 0},
        }
        self._attack_threshold: int = 8
        self._defend_radius: float = 22.0

    async def on_start(self) -> None:
        await super().on_start()

    async def on_step(self, iteration: int) -> None:
        await super().on_step(iteration)

        self.register_behavior(Mining())
        self._run_macro()
        self._control_army()

    def _run_macro(self) -> None:
        macro_plan: MacroPlan = MacroPlan()
        macro_plan.add(AutoSupply(base_location=self.start_location))
        macro_plan.add(BuildWorkers(to_count=24))
        macro_plan.add(
            BuildStructure(
                base_location=self.start_location,
                structure_id=UnitTypeId.BARRACKS,
                to_count=3,
            )
        )
        macro_plan.add(
            SpawnController(army_composition_dict=self.army_comp)
        )
        macro_plan.add(ExpansionController(to_count=2))
        self.register_behavior(macro_plan)

    def _control_army(self) -> None:
        marines: Units = self.units(UnitTypeId.MARINE)
        if not marines:
            return

        # 1) Defend own bases if enemies are nearby.
        threats: Units = self.enemy_units.filter(
            lambda u: any(
                u.distance_to(th) < self._defend_radius for th in self.townhalls
            )
        )
        if threats:
            target_unit = threats.closest_to(self.start_location)
            for marine in marines:
                self.register_behavior(AMove(unit=marine, target=target_unit))
            return

        # 2) Attack once enough marines are gathered.
        if len(marines) >= self._attack_threshold:
            target: Point2 = self._get_attack_target()
            for marine in marines:
                if marine.is_idle:
                    self.register_behavior(AMove(unit=marine, target=target))
            return

        # 3) Rally near the main ramp before pushing out.
        rally: Point2 = self.main_base_ramp.top_center
        for marine in marines.idle:
            if marine.distance_to(rally) > 6.0:
                marine.move(rally)

    def _get_attack_target(self) -> Point2:
        if self.enemy_structures:
            return self.enemy_structures.closest_to(self.start_location).position
        if self.enemy_units:
            return self.enemy_units.closest_to(self.start_location).position
        return self.enemy_start_locations[0]
