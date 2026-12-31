"""Valide d'un coup ce qu'il y a à faire : sortir ou rentrer."""

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import BinsConfigEntry
from .entity import HubEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: BinsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([
        DoneButton(entry.runtime_data, "done", "button.poubelles_c_est_fait"),
        TestButton(entry.runtime_data, "test", "button.poubelles_tester_la_notification"),
    ])


class DoneButton(HubEntity, ButtonEntity):
    @property
    def available(self) -> bool:
        return self.manager.stage in ("sortir", "rentrer")

    async def async_press(self) -> None:
        self.manager.done()


class TestButton(HubEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    async def async_press(self) -> None:
        await self.manager.async_test()
