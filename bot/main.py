"""Pure burnysc2 (MIT) multi-race SC2 bot (Terran / Zerg / Protoss / Random)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import yaml
from sc2.bot_ai import BotAI
from sc2.data import Race

from bot.build_order import TerranBuildOrder
from bot.combat import TerranCombat
from bot.protoss_build_order import ProtossBuildOrder
from bot.protoss_combat import ProtossCombat
from bot.zerg_build_order import ZergBuildOrder
from bot.zerg_combat import ZergCombat

BuildOrderT = Union[TerranBuildOrder, ZergBuildOrder, ProtossBuildOrder]
CombatT = Union[TerranCombat, ZergCombat, ProtossCombat]

DEFAULT_CONFIG: dict[str, Any] = {
    "GameStep": 2,
}


def _load_config() -> dict[str, Any]:
    config = dict(DEFAULT_CONFIG)
    cfg_path = Path("config.yml")
    if cfg_path.is_file():
        loaded = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            config.update(loaded)
    return config


class TerranBot(BotAI):
    """Multi-race bot supporting Terran, Zerg, Protoss, and Random (pure burnysc2).

    Kept named `TerranBot` for backwards compatibility with existing runners/scripts.
    """

    def __init__(self) -> None:
        super().__init__()
        self.config: dict[str, Any] = _load_config()
        self.build_order: Optional[BuildOrderT] = None
        self.combat: Optional[CombatT] = None

    async def on_start(self) -> None:
        self.client.game_step = int(self.config.get("GameStep", 2))
        if self.race == Race.Terran:
            self.build_order = TerranBuildOrder(self)
            self.combat = TerranCombat(self)
        elif self.race == Race.Zerg:
            self.build_order = ZergBuildOrder(self)
            self.combat = ZergCombat(self)
        elif self.race == Race.Protoss:
            self.build_order = ProtossBuildOrder(self)
            self.combat = ProtossCombat(self)
        else:
            raise ValueError(f"Unsupported resolved race: {self.race}")
        print(f"[START] Resolved race: {self.race.name} ({type(self.build_order).__name__})", flush=True)

    async def on_step(self, iteration: int) -> None:
        await self.distribute_workers()
        if self.build_order is not None:
            await self.build_order.execute()
        if self.combat is not None:
            await self.combat.execute()


MultiRaceBot = TerranBot
