"""Capteurs : quoi faire, prochaine collecte."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import BinsConfigEntry
from .const import DOMAIN
from .entity import BinEntity, HubEntity, add_for_each_bin
from .manager import STAGES, BinsManager


async def async_setup_entry(
    hass: HomeAssistant, entry: BinsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    manager = entry.runtime_data
    async_add_entities([StageSensor(manager), NextSensor(manager)])
    add_for_each_bin(entry, async_add_entities, BinNextSensor)


class StageSensor(HubEntity, SensorEntity):
    """Ce qu'il y a à faire ; porte aussi toutes les données lues par la carte."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STAGES
    _unrecorded_attributes = frozenset({MATCH_ALL})

    def __init__(self, manager: BinsManager) -> None:
        super().__init__(manager, "stage", "sensor.poubelles_a_faire")

    @property
    def native_value(self) -> str:
        return self.manager.stage

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = self.manager
        return {
            "integration": DOMAIN,
            "names": [m.bins[i]["name"] for i in m.focus],
            "focus": m.focus,
            "bins": m.card_bins(),
            "upcoming": m.upcoming,
            "last": m.last,
            "eve": m.option("eve")[:5],
            "critical": bool(m.option("critical")),
            "phones": len(m.option("notify")),
        }


class NextSensor(HubEntity, SensorEntity):
    """Date de la prochaine collecte, tous bacs confondus."""

    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, manager: BinsManager) -> None:
        super().__init__(manager, "next", "sensor.poubelles_prochaine_collecte")

    @property
    def native_value(self) -> date | None:
        return min((s["date"] for s in self.manager.status.values() if s["date"]), default=None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        day = self.native_value
        return {"bacs": [self.manager.bins[i]["name"] for i, s in self.manager.status.items() if day and s["date"] == day]}


class BinNextSensor(BinEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, manager: BinsManager, bin_id: str) -> None:
        super().__init__(manager, bin_id, "bin_next", f"sensor.poubelles_{bin_id}_prochaine_collecte")

    @property
    def native_value(self) -> date | None:
        return self.status["date"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"jours": self.status["days"], "etat": self.status["stage"]}
