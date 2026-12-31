"""Un bac est-il à sortir maintenant ?"""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import BinsConfigEntry
from .entity import BinEntity, HubEntity, add_for_each_bin
from .manager import BinsManager


async def async_setup_entry(
    hass: HomeAssistant, entry: BinsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([AnyDue(entry.runtime_data, "due", "binary_sensor.poubelles_a_sortir")])
    add_for_each_bin(entry, async_add_entities, BinDue)


class AnyDue(HubEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool:
        return any(s["stage"] == "sortir" for s in self.manager.status.values())


class BinDue(BinEntity, BinarySensorEntity):
    def __init__(self, manager: BinsManager, bin_id: str) -> None:
        super().__init__(manager, bin_id, "bin_due", f"binary_sensor.poubelles_{bin_id}_a_sortir")

    @property
    def is_on(self) -> bool:
        return self.status["stage"] == "sortir"
