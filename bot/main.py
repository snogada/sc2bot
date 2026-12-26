"""Terran AresBot running Reaper Fast Expand (1-1-1) -> MMM+Tank."""

from typing import Optional

from ares import AresBot
from ares.behaviors.macro import Mining
from ares.consts import ID, TARGET
from cython_extensions import cy_distance_to_squared
from sc2.ids.unit_typeid import UnitTypeId

from bot.ares_patches import apply_ares_patches
from bot.build_order import TerranBuildOrder
from bot.combat import TerranCombat

apply_ares_patches()


class TerranBot(AresBot):
    """Terran bot using the classic Reaper Fast Expand into MMM+Tank."""

    def __init__(self, game_step_override: Optional[int] = None) -> None:
        super().__init__(game_step_override=game_step_override)
        self.build_order: Optional[TerranBuildOrder] = None
        self.combat: Optional[TerranCombat] = None

    def not_started_but_in_building_tracker(self, structure_type: UnitTypeId) -> int:
        """Safe override guarding against None targets in ares-sc2's building tracker."""
        num_in_tracker: int = 0
        building_tracker: dict = self.mediator.get_building_tracker_dict
        for info in building_tracker.values():
            if info.get(ID) != structure_type:
                continue
            target = info.get(TARGET)
            if target is None:
                continue
            if not self.structures.filter(
                lambda s: cy_distance_to_squared(s.position, target.position) < 1.0
            ):
                num_in_tracker += 1
        return num_in_tracker

    async def on_start(self) -> None:
        await super().on_start()
        self.build_order = TerranBuildOrder(self)
        self.combat = TerranCombat(self)

    async def on_step(self, iteration: int) -> None:
        await super().on_step(iteration)

        self.register_behavior(Mining())
        if self.build_order is not None:
            await self.build_order.execute()
        if self.combat is not None:
            await self.combat.execute()
