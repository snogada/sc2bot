"""Pure burnysc2 (MIT) Terran bot running Reaper Fast Expand (1-1-1) -> MMM+Tank."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import yaml
from sc2.bot_ai import BotAI

from bot.build_order import TerranBuildOrder
from bot.combat import TerranCombat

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
    """Terran bot using the classic Reaper Fast Expand into MMM+Tank (pure burnysc2)."""

    def __init__(self) -> None:
        super().__init__()
        self.config: dict[str, Any] = _load_config()
        self.build_order: Optional[TerranBuildOrder] = None
        self.combat: Optional[TerranCombat] = None

    async def on_start(self) -> None:
        self.client.game_step = int(self.config.get("GameStep", 2))
        self.build_order = TerranBuildOrder(self)
        self.combat = TerranCombat(self)

    async def on_step(self, iteration: int) -> None:
        await self.distribute_workers()
        if self.build_order is not None:
            await self.build_order.execute()
        if self.combat is not None:
            await self.combat.execute()
