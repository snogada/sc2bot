"""Pure burnysc2 (MIT) multi-race SC2 bot (Terran / Zerg / Protoss / Random)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import yaml
from sc2.bot_ai import BotAI
from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.position import Point2
from sc2.unit import UnitOrder

from bot.build_order import TerranBuildOrder
from bot.combat import TerranCombat
from bot.protoss_build_order import ProtossBuildOrder
from bot.protoss_combat import ProtossCombat
from bot.zerg_build_order import ZergBuildOrder
from bot.zerg_combat import ZergCombat


# Extra ability IDs observed from SC2 RequestData absent from burnysc2 6.5.0 AbilityId.
# Tuple format: (link_name, button_name, friendly_name, remaps_to_ability_id)
_EXTRA_ABILITIES: dict[int, tuple[str, str, str, int]] = {
    4113: ("ShieldBatteryRechargeEx5", "ShieldBatteryRecharge", "Effect ShieldBatteryRecharge", 0),
    4114: ("ShieldBatteryRechargeEx5", "Stop", "ShieldBatteryRechargeEx5_1", 3659),
    4115: ("MorphBuildingGatewayWarpGateFree", "UpgradeToWarpGate", "Morph UpgradeToWarpGate", 0),
    4116: ("MorphBuildingGatewayWarpGateFree", "Cancel", "Morph Cancel", 3659),
    4117: ("MorphBuildingGatewayWarpGateFree", "", "MorphBuildingGatewayWarpGateFree_2", 0),
    4121: ("ObserverMorphtoObserverSiege", "", "ObserverMorphtoObserverSiege_2", 0),
    4122: ("OverseerMorphtoOverseerSiegeMode", "", "OverseerMorphtoOverseerSiegeMode_2", 0),
    4123: ("OverseerSiegeModeMorphtoOverseer", "", "OverseerSiegeModeMorphtoOverseer_2", 0),
    4124: ("MorphToBaneling", "Baneling", "Morph Baneling", 0),
    4125: ("MorphToBaneling", "Cancel", "Morph Cancel", 3659),
    4126: ("MorphToBaneling", "", "MorphToBaneling_2", 0),
    4127: ("MothershipCloak", "OracleCloakField", "Effect OracleCloakField", 0),
    4128: ("MothershipCloak", "", "MothershipCloak_1", 3659),
    4129: ("EnergyRecharge", "EnergyRecharge", "Effect EnergyRecharge", 0),
    4130: ("EnergyRecharge", "", "EnergyRecharge_1", 3659),
    4131: ("SalvageEffect", "Salvage", "Effect Salvage", 0),
    4132: ("SalvageEffect", "", "SalvageEffect_1", 3659),
    4133: ("SalvageSensorTowerRefund", "Salvage", "Effect Salvage", 0),
    4134: ("SalvageSensorTowerRefund", "", "SalvageSensorTowerRefund_1", 3659),
    4135: ("WorkerStopIdleAbilityVespene", "Gather", "Effect Gather", 0),
    4136: ("WorkerStopIdleAbilityVespene", "", "WorkerStopIdleAbilityVespene_1", 3659),
}


class _ExtraAbility:
    """Fallback AbilityData for SC2 patch ability IDs absent from burnysc2 6.5.0."""

    def __init__(self, raw_id: int) -> None:
        self.raw_id = raw_id
        info = _EXTRA_ABILITIES.get(raw_id)
        if info is not None:
            self._link_name, self._button_name, self._friendly_name, self._remap = info
        else:
            fallback = f"UnknownAbility_{raw_id}"
            self._link_name = fallback
            self._button_name = fallback
            self._friendly_name = fallback
            self._remap = 0

    @property
    def id(self) -> AbilityId:
        if self._remap:
            try:
                return AbilityId(self._remap)
            except ValueError:
                pass
        return AbilityId.NULL_NULL

    @property
    def exact_id(self) -> AbilityId:
        return AbilityId.NULL_NULL

    @property
    def link_name(self) -> str:
        return self._link_name

    @property
    def button_name(self) -> str:
        return self._button_name

    @property
    def friendly_name(self) -> str:
        return self._friendly_name

    @property
    def is_free_morph(self) -> bool:
        return False

    def __repr__(self) -> str:
        return f"AbilityData(name={self._button_name or self._link_name})"


_ORIG_ORDER_FROM_PROTO = UnitOrder.from_proto


@classmethod  # type: ignore[misc]
def _safe_order_from_proto(cls: Any, proto: Any, bot_object: BotAI) -> UnitOrder:
    ability = bot_object.game_data.abilities.get(proto.ability_id)
    if ability is not None:
        return _ORIG_ORDER_FROM_PROTO.__func__(cls, proto, bot_object)
    target: Optional[Union[int, Point2]] = proto.target_unit_tag
    if proto.HasField("target_world_space_pos"):
        target = Point2.from_proto(proto.target_world_space_pos)
    elif proto.HasField("target_unit_tag"):
        target = proto.target_unit_tag
    return cls(
        ability=_ExtraAbility(proto.ability_id),
        target=target,
        progress=proto.progress,
    )


UnitOrder.from_proto = _safe_order_from_proto  # type: ignore[method-assign]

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
