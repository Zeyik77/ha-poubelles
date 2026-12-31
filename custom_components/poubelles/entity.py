"""Bases communes des entités."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, VERSION
from .manager import BinsManager


class _Base(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    manager: BinsManager

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.manager.async_listen(self._updated))

    @callback
    def _updated(self) -> None:
        self.async_write_ha_state()


class HubEntity(_Base):
    """Entité de l'ensemble des bacs."""

    def __init__(self, manager: BinsManager, key: str, entity_id: str) -> None:
        self.manager = manager
        self.entity_id = entity_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, manager.entry.entry_id)}, name="Poubelles",
            entry_type=DeviceEntryType.SERVICE, sw_version=VERSION,
        )


class BinEntity(_Base):
    """Entité d'un bac ; disparaît avec lui."""

    def __init__(self, manager: BinsManager, bin_id: str, key: str, entity_id: str) -> None:
        self.manager = manager
        self.bin_id = bin_id
        self.entity_id = entity_id
        self._attr_translation_key = key
        self._attr_unique_id = f"{manager.entry.entry_id}_{bin_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{manager.entry.entry_id}_{bin_id}")}, name=manager.bins[bin_id]["name"],
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def status(self) -> dict[str, Any]:
        return self.manager.status[self.bin_id]

    @callback
    def _updated(self) -> None:
        if self.bin_id in self.manager.status:
            self.async_write_ha_state()


@callback
def add_for_each_bin(
    entry: ConfigEntry[BinsManager], async_add_entities: AddConfigEntryEntitiesCallback,
    make: Callable[[BinsManager, str], Entity],
) -> None:
    """Crée l'entité des bacs présents, puis de ceux ajoutés depuis la carte."""
    manager = entry.runtime_data
    async_add_entities([make(manager, bin_id) for bin_id in manager.bins])
    entry.async_on_unload(manager.async_on_new_bin(lambda bin_id: async_add_entities([make(manager, bin_id)])))
