"""Installation et options."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector as sel

from .const import (
    COLOR_MODES, CONF_BACK, CONF_COLOR, CONF_COLOR_MODE, CONF_CRITICAL, CONF_END, CONF_EVE, CONF_ICON, CONF_MORNING, CONF_NOTIFY,
    CONF_REMINDER, DEFAULTS, DOMAIN, SECTION_MORE, TEXTS,
)


def _phones(hass: HomeAssistant) -> sel.SelectSelector:
    hidden = {"notify", "send_message", "persistent_notification"}
    targets = sorted(f"notify.{s}" for s in hass.services.async_services_for_domain("notify") if s not in hidden)
    return sel.SelectSelector(
        sel.SelectSelectorConfig(options=targets, multiple=True, custom_value=True, mode=sel.SelectSelectorMode.DROPDOWN)
    )


def _options(hass: HomeAssistant, current: dict[str, Any]) -> dict[Any, Any]:
    values = {**DEFAULTS, **current}

    def optional(key: str) -> vol.Optional:
        return vol.Optional(key, description={"suggested_value": current.get(key) or None})

    return {
        vol.Optional(CONF_NOTIFY, default=values[CONF_NOTIFY]): _phones(hass),
        vol.Required(CONF_EVE, default=values[CONF_EVE]): sel.TimeSelector(),
        vol.Required(SECTION_MORE): section(vol.Schema({
            optional(CONF_REMINDER): sel.TimeSelector(),
            vol.Optional(CONF_CRITICAL, description={"suggested_value": values[CONF_CRITICAL] or None}): sel.TimeSelector(),
            optional(CONF_MORNING): sel.TimeSelector(),
            optional(CONF_BACK): sel.TimeSelector(),
            vol.Required(CONF_END, default=values[CONF_END]): sel.TimeSelector(),
        }), {"collapsed": True}),
    }


def _texts(current: dict[str, Any]) -> dict[Any, Any]:
    values = {**DEFAULTS, **current}
    schema: dict[Any, Any] = {
        vol.Optional(key, description={"suggested_value": current.get(key) or None}): sel.TemplateSelector() for key in TEXTS
    }
    schema[vol.Optional(CONF_ICON, description={"suggested_value": values[CONF_ICON]})] = sel.IconSelector()
    schema[vol.Required(CONF_COLOR_MODE, default=values[CONF_COLOR_MODE])] = sel.SelectSelector(
        sel.SelectSelectorConfig(options=COLOR_MODES, translation_key=CONF_COLOR_MODE)
    )
    schema[vol.Optional(CONF_COLOR, description={"suggested_value": current.get(CONF_COLOR) or None})] = (
        sel.ColorRGBSelector()
    )
    return schema


def _flat(user_input: dict[str, Any]) -> dict[str, Any]:
    """Sort les champs de la section repliable."""
    more = user_input.pop(SECTION_MORE, {})
    return {**user_input, **more}


class BinsConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="Poubelles", data={}, options={CONF_CRITICAL: "", **_flat(user_input)})
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(_options(self.hass, {CONF_REMINDER: "21:30:00"}))
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BinsOptionsFlow()


class BinsOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["reminders", "texts"])

    def _step(self, step: str, schema: dict[Any, Any], user_input: dict[str, Any] | None) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id=step, data_schema=vol.Schema(schema),
                description_placeholders={"vars": "{{ poubelles }}, {{ date }}, {{ jour }}, {{ liste }}, {{ raison }}"},
            )
        # Un champ vidé n'est pas renvoyé par le formulaire : "" évite de reprendre l'ancienne valeur.
        fields = [*schema, CONF_REMINDER, CONF_CRITICAL, CONF_MORNING, CONF_BACK] if SECTION_MORE in schema else schema
        cleared = {str(key): "" for key in fields if key != SECTION_MORE}
        return self.async_create_entry(data={**self.config_entry.options, **cleared, **_flat(user_input)})

    async def async_step_reminders(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._step("reminders", _options(self.hass, dict(self.config_entry.options)), user_input)

    async def async_step_texts(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._step("texts", _texts(dict(self.config_entry.options)), user_input)
