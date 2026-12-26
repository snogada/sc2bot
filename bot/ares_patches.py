"""Runtime workarounds for known upstream bugs in ares-sc2 2.36.0.

Kept inside bot/ so external/ (excluded from submission) remains untouched.
"""

from __future__ import annotations

from typing import Optional

from ares.consts import (
    BURROWED_ALIAS,
    DETECTORS,
    ManagerName,
    ManagerRequestType,
)
from ares.managers.unit_memory_manager import UnitMemoryManager
from sc2.position import Point2
from sc2.units import Units

_PATCHED = False


def apply_ares_patches() -> None:
    """Apply safe monkey-patches for ares-sc2 2.36.0 bugs."""
    global _PATCHED
    if _PATCHED:
        return
    _PATCHED = True

    async def _safe_unit_memory_update(self: UnitMemoryManager, iteration: int) -> None:
        """Fix ares-sc2 2.36.0 typo: `self.ai.all_own_units(detectors)` when `detectors is None`."""
        memory_tags_to_remove: list[int] = []
        detectors: Optional[Units] = None
        removed_unit_tags: set[int] = self.manager_mediator.manager_request(
            ManagerName.UNIT_CACHE_MANAGER, ManagerRequestType.GET_REMOVED_UNITS
        ).tags
        for unit_tag in self._memory_units_by_tag:
            if unit_tag in removed_unit_tags:
                memory_tags_to_remove.append(unit_tag)
                continue
            if self.is_unit_visible(unit_tag):
                continue

            snap = self.get_latest_snapshot(unit_tag)
            points: list[Point2] = [
                Point2((int(snap.position.x), int(snap.position.y))),
                Point2((int(snap.position.x + 1), int(snap.position.y))),
                Point2((int(snap.position.x), int(snap.position.y + 1))),
                Point2((int(snap.position.x + 1), int(snap.position.y + 1))),
            ]

            visible = True
            for point in points:
                if not self.ai.is_visible(point):
                    visible = False
                    break

            if self.check_expiration(snap):
                self.clear_unit_cache(memory_tags_to_remove, unit_tag)
            elif visible:
                if (
                    snap.type_id in BURROWED_ALIAS or snap.is_burrowed
                ) and unit_tag not in self._tags_destroyed:
                    if detectors is None:
                        detectors = self.ai.all_own_units(DETECTORS)
                    if detectors.closer_than(11, snap.position):
                        self.clear_unit_cache(memory_tags_to_remove, unit_tag)
                    else:
                        snap._proto.is_burrowed = True
                else:
                    self.clear_unit_cache(memory_tags_to_remove, unit_tag)

        for tag in memory_tags_to_remove:
            self._memory_units_by_tag.pop(tag)

        memory_units = self.ghost_units
        self.ai.enemy_units = self.ai.enemy_units + memory_units
        self.ai.all_enemy_units = self.ai.all_enemy_units + memory_units

        self.all_own = self.ai.all_own_units
        self.all_enemies = self.ai.all_enemy_units
        self.enemy_ground, self.enemy_fliers = self.ai.split_ground_fliers(
            self.all_enemies
        )
        self.generate_kd_trees()

    UnitMemoryManager.update = _safe_unit_memory_update  # type: ignore[method-assign]
