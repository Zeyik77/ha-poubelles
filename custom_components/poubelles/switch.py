"""Bac sorti pour la prochaine collecte."""

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import BinsConfigEntry
from .entity import BinEntity, add_for_each_bin
from .manager import BinsManager


async def async_setup_entry(
    hass: HomeAssistant, entry: BinsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    add_for_each_bin(entry, async_add_entities, BinOut)


class BinOut(BinEntity, SwitchEntity):
    def __init__(self, manager: BinsManager, bin_id: str) -> None:
        super().__init__(manager, bin_id, "bin_out", f"switch.poubelles_{bin_id}_sortie")

    @property
    def is_on(self) -> bool:
        return self.status["out_at"] is not None

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.manager.mark_out([self.bin_id])

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.manager.undo_out(self.bin_id)
