"""Sert la carte et la déclare dans les ressources du tableau de bord."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.start import async_at_started

from .const import CARD_FILE, CARD_URL, DOMAIN, VERSION

_LOGGER = logging.getLogger(__name__)
_SERVED = f"{DOMAIN}_card_served"
_CARD = Path(__file__).parent / "frontend" / CARD_FILE


def _resources(hass: HomeAssistant) -> Any | None:
    """Collection des ressources si elle est modifiable (tableaux de bord en mode stockage)."""
    lovelace = hass.data.get("lovelace")
    mode = getattr(lovelace, "resource_mode", getattr(lovelace, "mode", None))
    return getattr(lovelace, "resources", None) if mode == "storage" else None


def _ours(resources: Any) -> list[dict[str, Any]]:
    return [i for i in resources.async_items() if i.get("url", "").split("?")[0] == CARD_URL]


async def async_setup_card(hass: HomeAssistant) -> None:
    if not hass.data.get(_SERVED):
        await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(_CARD), True)])
        hass.data[_SERVED] = True
    async_at_started(hass, _async_register)


async def _async_register(hass: HomeAssistant) -> None:
    # L'empreinte change avec le fichier : le navigateur ne garde jamais une ancienne carte.
    content = await hass.async_add_executor_job(_CARD.read_bytes)
    url = f"{CARD_URL}?v={VERSION}-{hashlib.sha256(content).hexdigest()[:8]}"
    if (resources := _resources(hass)) is not None:
        try:
            await resources.async_get_info()  # force le chargement
            if not (existing := _ours(resources)):
                await resources.async_create_item({"res_type": "module", "url": url})
            elif existing[0]["url"] != url:
                await resources.async_update_item(existing[0]["id"], {"res_type": "module", "url": url})
            return
        except Exception:  # noqa: BLE001 - la carte ne doit jamais bloquer l'intégration
            _LOGGER.exception("Impossible de déclarer la carte dans les ressources")
    if "frontend" in hass.config.components:
        from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415

        add_extra_js_url(hass, url)


async def async_remove_card(hass: HomeAssistant) -> None:
    if (resources := _resources(hass)) is not None:
        await resources.async_get_info()
        for item in _ours(resources):
            await resources.async_delete_item(item["id"])
