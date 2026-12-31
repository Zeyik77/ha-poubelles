"""Poubelles : dates de collecte, rappels, bacs sortis et rentrés."""

from __future__ import annotations

import inspect
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from . import schedule
from .const import DOMAIN, PLATFORMS
from .frontend import async_remove_card, async_setup_card
from .manager import BinsManager

type BinsConfigEntry = ConfigEntry[BinsManager]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

_BIN = {vol.Required("bin"): cv.string}
_ONE_OR_MORE = {vol.Optional("bin"): vol.All(cv.ensure_list, [cv.string])}
_NAME = vol.All(cv.string, vol.Strip, vol.Length(min=1, max=40))


def _integers(low: int, high: int) -> vol.All:
    return vol.All(cv.ensure_list, [vol.All(vol.Coerce(int), vol.Range(min=low, max=high))], lambda v: sorted(set(v)))


_SETTINGS = {
    vol.Optional("color"): cv.matches_regex(r"^#[0-9a-fA-F]{6}$"),
    vol.Optional("kind"): vol.In(schedule.KINDS),
    vol.Optional("weekdays"): _integers(0, 6),
    vol.Optional("interval"): vol.All(vol.Coerce(int), vol.Range(min=1, max=4)),
    vol.Optional("anchor"): vol.All(cv.date, lambda d: d.isoformat()),
    vol.Optional("months"): _integers(1, 12),
    vol.Optional("holidays"): vol.In(schedule.HOLIDAYS),
    vol.Optional("notify"): cv.boolean,
}


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Déclare les actions."""

    def manager() -> BinsManager:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise ServiceValidationError("L'intégration Poubelles n'est pas chargée")
        return entries[0].runtime_data

    def register(name: str, schema: dict[Any, Any], run: Any) -> None:
        async def handler(call: ServiceCall) -> None:
            if inspect.isawaitable(result := run(manager(), dict(call.data))):
                await result

        hass.services.async_register(DOMAIN, name, handler, vol.Schema(schema))

    register("mark_out", _ONE_OR_MORE, lambda m, d: m.mark_out(d.get("bin")))
    register("mark_back", _ONE_OR_MORE, lambda m, d: m.mark_back(d.get("bin")))
    register("undo_out", _BIN, lambda m, d: m.undo_out(d["bin"]))
    register("add_bin", {vol.Required("name"): _NAME, **_SETTINGS}, lambda m, d: m.add_bin(d))
    register("update_bin", {**_BIN, vol.Optional("name"): _NAME, **_SETTINGS}, lambda m, d: m.update_bin(d.pop("bin"), d))
    register("delete_bin", _BIN, lambda m, d: m.delete_bin(d["bin"]))
    register("move_date", {**_BIN, vol.Required("date"): cv.date, vol.Required("to"): cv.date},
             lambda m, d: m.move_date(d["bin"], d["date"], d["to"]))
    register("cancel_date", {**_BIN, vol.Required("date"): cv.date}, lambda m, d: m.move_date(d["bin"], d["date"], None))
    register("restore_date", {**_BIN, vol.Required("date"): cv.date}, lambda m, d: m.restore_date(d["bin"], d["date"]))
    register("add_date", {**_BIN, vol.Required("date"): cv.date}, lambda m, d: m.add_date(d["bin"], d["date"]))
    register("test_notification", {vol.Optional("critical", default=False): cv.boolean},
             lambda m, d: m.async_test(d["critical"]))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BinsConfigEntry) -> bool:
    manager = BinsManager(hass, entry)
    await manager.async_load()
    entry.runtime_data = manager
    await async_setup_card(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    manager.async_start()
    entry.async_on_unload(manager.async_stop)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: BinsConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: BinsConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.store.async_save(entry.runtime_data.data())
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: BinsConfigEntry) -> None:
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
    await async_remove_card(hass)
