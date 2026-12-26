"""Terran AresBot running Reaper Fast Expand (1-1-1) -> MMM+Tank."""

from typing import Optional

from ares import AresBot
from ares.behaviors.macro import Mining

from bot.build_order import TerranBuildOrder
from bot.combat import TerranCombat


class TerranBot(AresBot):
    """Terran bot using the classic Reaper Fast Expand into MMM+Tank."""

    def __init__(self, game_step_override: Optional[int] = None) -> None:
        super().__init__(game_step_override=game_step_override)
        self.build_order: Optional[TerranBuildOrder] = None
        self.combat: Optional[TerranCombat] = None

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
