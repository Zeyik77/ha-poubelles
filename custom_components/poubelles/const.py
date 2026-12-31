"""Constantes de l'intégration Poubelles."""

from homeassistant.const import Platform

DOMAIN = "poubelles"
VERSION = "1.0.0"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.CALENDAR, Platform.SENSOR, Platform.SWITCH]

CARD_FILE = "poubelles-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"

CONF_NOTIFY = "notify"
CONF_EVE = "eve"  # rappel la veille ; à partir de cette heure le bac est « à sortir »
CONF_REMINDER = "reminder"  # relance la veille
CONF_CRITICAL = "critical"  # alerte la veille, qui sonne même en silencieux
CONF_MORNING = "morning"  # rappel le jour même
CONF_END = "end"  # heure à laquelle la collecte du jour est considérée comme passée
CONF_BACK = "back"  # rappel pour rentrer le bac
SECTION_MORE = "more"

# Textes : modèles Home Assistant, vides pour garder ceux d'origine
CONF_TITLE = "title_notif"  # la veille et le matin
CONF_TITLE_REMINDER = "title_reminder"
CONF_TITLE_CRITICAL = "title_critical"
CONF_TEXT_EVE = "text_eve"
CONF_TEXT_REMINDER = "text_reminder"
CONF_TEXT_CRITICAL = "text_critical"
CONF_TEXT_MORNING = "text_morning"
TEXTS = [
    CONF_TITLE, CONF_TITLE_REMINDER, CONF_TITLE_CRITICAL, CONF_TEXT_EVE, CONF_TEXT_REMINDER, CONF_TEXT_CRITICAL,
    CONF_TEXT_MORNING,
]
CONF_ICON = "notif_icon"
CONF_COLOR_MODE = "notif_color_mode"
CONF_COLOR = "notif_color"
COLOR_MODES = ["bac", "perso", "aucune"]

DEFAULTS = {
    CONF_NOTIFY: [],
    CONF_EVE: "19:00:00",
    CONF_CRITICAL: "22:00:00",
    CONF_END: "12:00:00",
    CONF_ICON: "mdi:delete-empty",
    CONF_COLOR_MODE: "bac",
}

EVENT_REMINDER = f"{DOMAIN}_rappel"
ACTION_DONE = "POUBELLES_FAIT"
ACTION_USUAL = "POUBELLES_HABITUEL"
ACTION_SNOOZE = "POUBELLES_RAPPEL"
SNOOZE_MINUTES = 30
CRITICAL_MINUTES = 30  # au-delà de ce retard (redémarrage), l'alerte critique n'est plus envoyée
HOLIDAY_DAYS = 4  # la date d'une collecte un jour férié est demandée tant de jours avant
