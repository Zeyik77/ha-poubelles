"""État des bacs et rappels."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_track_point_in_time, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util

from . import schedule
from .const import (
    ACTION_DONE, ACTION_SNOOZE, ACTION_USUAL, CONF_BACK, CONF_COLOR, CONF_COLOR_MODE, CONF_CRITICAL, CONF_END, CONF_EVE, CONF_MORNING, CONF_NOTIFY,
    CONF_ICON, CONF_REMINDER, CONF_TEXT_CRITICAL, CONF_TEXT_EVE, CONF_TEXT_MORNING, CONF_TEXT_REMINDER, CONF_TITLE, CONF_TITLE_CRITICAL, CONF_TITLE_REMINDER,
    CRITICAL_MINUTES,
    DEFAULTS, DOMAIN, EVENT_REMINDER, HOLIDAY_DAYS, SNOOZE_MINUTES,
)

_LOGGER = logging.getLogger(__name__)

# Du plus au moins urgent : la carte met en avant le premier état présent.
STAGES = ["sortir", "rentrer", "dehors", "attente", "aucune"]


def _join(names: list[str]) -> str:
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} et {names[-1]}"


class BinsManager:
    """Source unique de vérité, partagée par les entités, les actions et la carte."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.bins: dict[str, dict[str, Any]] = {}
        self.out: dict[str, dict[str, str]] = {}  # bac -> {date de collecte, heure de sortie}
        self.closed: dict[str, str] = {}  # bac -> dernier jour dont les collectes sont archivées
        self.last: dict[str, dict[str, Any]] = {}  # bac -> dernière collecte passée
        self.notified: dict[str, str] = {}  # rappel envoyé -> date de collecte
        self.status: dict[str, dict[str, Any]] = {}
        self.upcoming: list[dict[str, Any]] = []
        self._listeners: list[Callable[[], None]] = []
        self._new_bin: list[Callable[[str], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._snooze: CALLBACK_TYPE | None = None

    # --- cycle de vie -------------------------------------------------------------------------------------------

    async def async_load(self) -> None:
        if data := await self.store.async_load():
            self.bins = {key: {**schedule.NEW_BIN, **item} for key, item in data["bins"].items()}
            self.out = data["out"]
            self.closed = data["closed"]
            # Anciennes données : toutes les collectes étaient gardées, la plus récente en tête.
            self.last = data.get("last") or {j["bin"]: j for j in reversed(data.get("journal", [])) if "planned" in j}
            self.notified = data["notified"]
        else:
            for item in schedule.STARTERS:
                self._insert(item)
            self.store.async_delay_save(self._data, 1)
        self._compute()

    def _insert(self, item: dict[str, Any]) -> str:
        base = bin_id = schedule.slug(item["name"])
        n = 2
        while bin_id in self.bins:
            bin_id, n = f"{base}_{n}", n + 1
        self.bins[bin_id] = {**schedule.NEW_BIN, "moves": {}, "extra": [], **item}
        now = dt_util.now()
        self.closed[bin_id] = (now.date() - timedelta(0 if self._passed(now) else 1)).isoformat()
        return bin_id

    @callback
    def async_start(self) -> None:
        self._unsubs += [
            async_track_time_change(self.hass, self._tick, second=0),
            self.hass.bus.async_listen("mobile_app_notification_action", self._on_action),
        ]
        self._remind()

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self._stop_snooze()

    def _stop_snooze(self) -> None:
        if self._snooze:
            self._snooze()
            self._snooze = None

    @callback
    def async_listen(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_on_new_bin(self, listener: Callable[[str], None]) -> CALLBACK_TYPE:
        self._new_bin.append(listener)
        return lambda: self._new_bin.remove(listener)

    def data(self) -> dict[str, Any]:
        return self._data()

    def _data(self) -> dict[str, Any]:
        return {
            "bins": self.bins, "out": self.out, "closed": self.closed, "last": self.last,
            "notified": self.notified,
        }

    def option(self, key: str) -> Any:
        """Un réglage vidé vaut "" et ne reprend pas la valeur d'origine, sauf pour les heures obligatoires."""
        value = self.entry.options.get(key)
        return DEFAULTS.get(key) if value is None else value

    def _at(self, key: str, day: date) -> datetime | None:
        """Heure réglée, ce jour-là ; None si le réglage est vide."""
        if not (raw := self.option(key)) or not (clock := dt_util.parse_time(raw)):
            return None
        return datetime.combine(day, clock, dt_util.get_default_time_zone())

    def _passed(self, now: datetime) -> bool:
        return now >= (self._at(CONF_END, now.date()) or datetime.combine(now.date(), time(12), now.tzinfo))

    # --- calcul de l'état ---------------------------------------------------------------------------------------

    @callback
    def _tick(self, _: datetime) -> None:
        before = (self.status, self.upcoming)
        self._compute()
        if before != (self.status, self.upcoming):
            self._refresh()
        self._remind()

    @callback
    def _refresh(self) -> None:
        for listener in list(self._listeners):
            listener()

    @callback
    def _changed(self) -> None:
        self._compute()
        self.store.async_delay_save(self._data, 1)
        self._refresh()

    def _compute(self) -> None:
        now = dt_util.now()
        self._archive(now)
        self.status = {key: self._status(key, item, now) for key, item in self.bins.items()}
        today = now.date()
        self.upcoming = sorted(
            (
                {**o, "date": o["date"].isoformat(), "planned": o["planned"].isoformat(), "bin": key,
                 "reason": self.reason(o)}
                for key, item in self.bins.items()
                for o in schedule.occurrences(item, self._from(key), today + timedelta(42))
            ),
            key=lambda o: (o["date"], o["bin"]),
        )[:16]

    def _from(self, key: str) -> date:
        """Premier jour dont la collecte n'est pas passée."""
        return date.fromisoformat(self.closed[key]) + timedelta(1)

    def _archive(self, now: datetime) -> None:
        """Retient la dernière collecte passée de chaque bac, y compris pendant un arrêt de Home Assistant."""
        last = now.date() - timedelta(0 if self._passed(now) else 1)
        changed = False
        for key, item in self.bins.items():
            start = self._from(key)
            if start > last:
                continue
            for o in schedule.collections(item, max(start, last - timedelta(60)), last):
                iso = o["date"].isoformat()
                out = self.out.get(key)
                out_at = out["at"] if out and out["date"] == iso else None
                self.last[key] = {
                    "date": iso, "planned": o["planned"].isoformat(), "out_at": out_at, "back_at": None,
                }
                if out_at:
                    del self.out[key]
            self.closed[key] = last.isoformat()
            changed = True
        if changed:
            limit = (last - timedelta(3)).isoformat()
            self.notified = {k: d for k, d in self.notified.items() if d >= limit}
            for item in self.bins.values():
                item["moves"] = {d: to for d, to in item["moves"].items() if max(d, to or d) >= limit}
                item["extra"] = [d for d in item["extra"] if d >= limit]
            self.store.async_delay_save(self._data, 1)

    def _to_bring_back(self, key: str) -> dict[str, Any] | None:
        """Dernière collecte où le bac a été sorti, si l'on suit la rentrée et qu'il est encore dehors."""
        if not self.option(CONF_BACK):
            return None
        last = self.last.get(key)
        return last if last and last["out_at"] and not last["back_at"] else None

    def _status(self, key: str, item: dict[str, Any], now: datetime) -> dict[str, Any]:
        found = schedule.next_collection(item, self._from(key))
        day = found["date"] if found else None
        out = self.out.get(key)
        if out and (not day or out["date"] != day.isoformat()):
            del self.out[key]  # collecte déplacée ou annulée depuis
            out = None
        eve = self._at(CONF_EVE, day - timedelta(1)) if day else None
        if out:
            stage = "dehors"
        elif eve and now >= eve:
            stage = "sortir"
        elif self._to_bring_back(key):
            stage = "rentrer"
        else:
            stage = "attente" if day else "aucune"
        previous = schedule.previous_collection(item, day) if day else None
        return {
            "date": day, "days": (day - now.date()).days if day else None, "stage": stage,
            "out_at": out["at"] if out else None, "reason": self.reason(found) if found else "",
            "previous": previous,
        }

    @staticmethod
    def reason(o: dict[str, Any]) -> str:
        """Pourquoi la date n'est pas celle d'habitude."""
        planned = schedule.long_date(o["planned"])
        match o["why"]:
            case "a_confirmer":
                return f"Le {planned} est férié : date à confirmer"
            case "ferie":
                return f"{'Avancée' if o['date'] < o['planned'] else 'Reportée'} : le {planned} est férié"
            case "deplacee":
                if o["date"] == o["planned"]:
                    return "Maintenue à la date habituelle"
                return f"Déplacée, prévue le {planned}"
            case "ajoutee":
                return "Ajoutée à la main"
            case "annulee":
                return "Annulée"
        return ""

    @property
    def stage(self) -> str:
        present = {s["stage"] for s in self.status.values()}
        return next((s for s in STAGES if s in present), "aucune")

    @property
    def focus(self) -> list[str]:
        """Bacs mis en avant par la carte."""
        stage = self.stage
        keys = [k for k, s in self.status.items() if s["stage"] == stage]
        if stage not in ("attente", "dehors"):
            return keys
        first = min(self.status[k]["date"] for k in keys)
        return [k for k in keys if self.status[k]["date"] == first]

    def card_bins(self) -> list[dict[str, Any]]:
        def iso(value: date | None) -> str | None:
            return value.isoformat() if value else None

        return [
            {"id": key, **{k: v for k, v in item.items() if k not in ("moves", "extra")}, **self.status[key],
             "date": iso(self.status[key]["date"]), "previous": iso(self.status[key]["previous"])}
            for key, item in self.bins.items()
        ]

    # --- actions ------------------------------------------------------------------------------------------------

    def _bin(self, key: str) -> dict[str, Any]:
        if key not in self.bins:
            raise ServiceValidationError(f"Bac inconnu : {key}")
        return self.bins[key]

    def _device(self, key: str) -> dr.DeviceEntry | None:
        wanted = (DOMAIN, f"{self.entry.entry_id}_{key}")
        devices = dr.async_entries_for_config_entry(dr.async_get(self.hass), self.entry.entry_id)
        return next((d for d in devices if wanted in d.identifiers), None)

    def _check_rhythm(self, item: dict[str, Any]) -> None:
        if item["interval"] > 1 and not item["anchor"]:
            today = dt_util.now().date()
            weekly = schedule.next_collection({**item, "interval": 1}, today)
            item["anchor"] = (weekly["planned"] if weekly else today).isoformat()

    @callback
    def add_bin(self, changes: dict[str, Any]) -> None:
        item = {**schedule.NEW_BIN, **changes}
        self._check_rhythm(item)
        key = self._insert(item)
        self._compute()
        for listener in list(self._new_bin):
            listener(key)
        self._changed()

    @callback
    def update_bin(self, key: str, changes: dict[str, Any]) -> None:
        item = self._bin(key)
        item.update(changes)
        self._check_rhythm(item)
        if "name" in changes:
            if device := self._device(key):
                dr.async_get(self.hass).async_update_device(device.id, name=changes["name"])
        self._changed()

    @callback
    def delete_bin(self, key: str) -> None:
        self._bin(key)
        del self.bins[key]
        self.out.pop(key, None)
        self.closed.pop(key, None)
        self.last.pop(key, None)
        self._changed()
        if device := self._device(key):
            dr.async_get(self.hass).async_remove_device(device.id)  # retire aussi ses entités

    @callback
    def mark_out(self, keys: list[str] | None = None) -> None:
        """Bacs sortis ; sans précision, ceux qui sont à sortir."""
        if keys is None and not (keys := [k for k, s in self.status.items() if s["stage"] == "sortir"]):
            raise ServiceValidationError("Aucun bac à sortir")
        for key in keys:
            self._bin(key)
            if not (day := self.status[key]["date"]):
                raise ServiceValidationError(f"{self.bins[key]['name']} : aucune collecte prévue")
            if key not in self.out:
                self.out[key] = {"date": day.isoformat(), "at": dt_util.now().isoformat(timespec="seconds")}
                if entry := self._to_bring_back(key):
                    entry["back_at"] = self.out[key]["at"]  # ressorti, donc rentré entre-temps
        self._changed()
        self._clear()

    @callback
    def undo_out(self, key: str) -> None:
        self._bin(key)
        self.out.pop(key, None)
        self._changed()

    @callback
    def mark_back(self, keys: list[str] | None = None) -> None:
        """Bacs rentrés ; sans précision, tous ceux qui sont dehors après leur collecte."""
        for key in [k for k in self.bins if self._to_bring_back(k)] if keys is None else keys:
            self._bin(key)
            if entry := self._to_bring_back(key):
                entry["back_at"] = dt_util.now().isoformat(timespec="seconds")
        self._changed()
        self._clear()

    @callback
    def done(self) -> None:
        if self.stage == "rentrer":
            self.mark_back()
        else:
            self.mark_out()

    @callback
    def move_date(self, key: str, planned: date, to: date | None) -> None:
        """Déplace une collecte, ou l'annule si to est None."""
        item = self._bin(key)
        iso = planned.isoformat()
        past = self.last.get(key)
        if past and past["planned"] != iso:
            past = None
        if past and not to:
            raise ServiceValidationError("Cette date est déjà passée")
        if to and to < self._from(key):
            raise ServiceValidationError("Cette date est déjà passée")
        if iso in item["extra"]:
            item["extra"].remove(iso)
            if to:
                item["extra"] = sorted({*item["extra"], to.isoformat()})
        elif not any(o["planned"] == planned for o in schedule.occurrences(item, planned - timedelta(400), planned + timedelta(400))):
            raise ServiceValidationError(f"Aucune collecte prévue le {schedule.long_date(planned)}")
        else:
            item["moves"][iso] = to.isoformat() if to else None
        if past and to:
            # Le camion n'est pas passé : cette collecte est à venir, et le bac sorti le reste.
            del self.last[key]
            found = schedule.next_collection(item, self._from(key))
            if past["out_at"] and not past["back_at"] and found and found["date"] == to:
                self.out[key] = {"date": to.isoformat(), "at": past["out_at"]}
        self._changed()
        self._notify({"message": "clear_notification", "data": {"tag": f"{DOMAIN}_ferie"}}, phones_only=True)

    @callback
    def restore_date(self, key: str, planned: date) -> None:
        """Remet la date habituelle."""
        self._bin(key)["moves"].pop(planned.isoformat(), None)
        self._changed()

    @callback
    def add_date(self, key: str, day: date) -> None:
        item = self._bin(key)
        if day < self._from(key):
            raise ServiceValidationError("Cette date est déjà passée")
        item["extra"] = sorted({*item["extra"], day.isoformat()})
        self._changed()

    # --- rappels ------------------------------------------------------------------------------------------------

    def _due(self, key: str, now: datetime) -> str | None:
        """Dernier rappel échu et pas encore envoyé pour ce bac."""
        status = self.status[key]
        if status["stage"] == "sortir":
            day = status["date"]
            planned = [
                (CONF_EVE, day - timedelta(1)), (CONF_REMINDER, day - timedelta(1)), (CONF_MORNING, day),
            ]
            critical = self._at(CONF_CRITICAL, day - timedelta(1))
            if critical and now <= critical + timedelta(minutes=CRITICAL_MINUTES):
                planned.append((CONF_CRITICAL, day - timedelta(1)))
        elif status["stage"] == "rentrer" and (entry := self._to_bring_back(key)):
            day = date.fromisoformat(entry["date"])
            if now.date() > day + timedelta(1):
                return None
            planned = [(CONF_BACK, day)]
        else:
            return None
        echus = sorted((at, kind) for kind, on in planned if (at := self._at(kind, on)) and at <= now)
        fresh = [kind for _, kind in echus if f"{key}|{kind}|{day}" not in self.notified]
        for kind in fresh:
            self.notified[f"{key}|{kind}|{day}"] = day.isoformat()
        if fresh:
            self.store.async_delay_save(self._data, 1)
        return echus[-1][1] if echus and echus[-1][1] in fresh else None

    @callback
    def _remind(self) -> None:
        now = dt_util.now()
        groups: dict[str, list[str]] = {}
        for key, item in self.bins.items():
            if (kind := self._due(key, now)) and item["notify"]:
                groups.setdefault(kind, []).append(key)
        for kind, keys in groups.items():
            self._announce(kind, keys)
        self._ask_holidays(now)

    def _ask_holidays(self, now: datetime) -> None:
        """Quelques jours avant un férié, demande quand passe la collecte."""
        for o in self.upcoming:
            key, planned = o["bin"], date.fromisoformat(o["planned"])
            mark = f"{key}|ferie|{planned}"
            if o["why"] != "a_confirmer" or mark in self.notified or not self.bins[key]["notify"]:
                continue
            asked_at = self._at(CONF_EVE, planned - timedelta(HOLIDAY_DAYS))
            if not asked_at or now < asked_at:
                continue
            self.notified[mark] = o["planned"]
            self.store.async_delay_save(self._data, 1)
            name = self.bins[key]["name"]
            title = f"📅 {name} : quand passe la collecte ?"
            message = f"Le {schedule.long_date(planned)} est férié. Choisis la date sur la carte Poubelles."
            self.hass.bus.async_fire(EVENT_REMINDER, {
                "kind": "holiday", "bins": [key], "names": [name], "title": title, "message": message,
            })
            self._notify({"title": title, "message": message, "data": {
                "tag": f"{DOMAIN}_ferie", **self._look(key, "mdi:calendar-question"),
                "actions": [{"action": f"{ACTION_USUAL}|{key}:{planned}", "title": "Comme d'habitude"}],
            }})

    @callback
    def _announce(self, kind: str, keys: list[str]) -> None:
        names = [self.bins[k]["name"] for k in keys]
        if kind == CONF_BACK:
            pairs = [f"{k}:{self._to_bring_back(k)['date']}" for k in keys]  # type: ignore[index]
            title, message, icon = f"🏠 {_join(names)} à rentrer", "La collecte est passée.", "mdi:home-import-outline"
        else:
            pairs = self._pairs(keys)
            icon = None
            title, message = self._wording(kind, keys)
        self.hass.bus.async_fire(EVENT_REMINDER, {
            "kind": kind, "bins": keys, "names": names, "title": title, "message": message,
        })
        rest = f"{kind}|{','.join(pairs)}"
        self._notify({"title": title, "message": message, "data": {
            "tag": DOMAIN, **self._urgency(kind == CONF_CRITICAL), **self._look(keys[0], icon), "actions": self._buttons(rest),
        }})

    @staticmethod
    def _urgency(critical: bool) -> dict[str, Any]:
        """Critique : sonne à plein volume, même en silencieux ou en mode Concentration."""
        data: dict[str, Any] = {"ttl": 0, "priority": "high"}
        if critical:
            return {
                **data, "channel": "alarm_stream",  # Android
                "push": {"interruption-level": "critical", "sound": {"name": "default", "critical": 1, "volume": 1.0}},
            }
        return {**data, "push": {"interruption-level": "time-sensitive"}}

    def _pairs(self, keys: list[str]) -> list[str]:
        return [f"{k}:{self.status[k]['date']}" for k in keys]

    @staticmethod
    def _buttons(rest: str) -> list[dict[str, str]]:
        return [
            {"action": f"{ACTION_DONE}|{rest}", "title": "C'est fait"},
            {"action": f"{ACTION_SNOOZE}|{rest}", "title": f"Rappel {SNOOZE_MINUTES} min"},
        ]

    def _look(self, key: str, icon: str | None = None) -> dict[str, str]:
        """Icône et couleur choisies ; `icon` remplace celle d'origine, pas un choix de l'utilisateur."""
        look = {}
        chosen = self.option(CONF_ICON)
        if icon and chosen == DEFAULTS[CONF_ICON]:
            chosen = icon
        if chosen:
            look["notification_icon"] = chosen
        mode = self.option(CONF_COLOR_MODE)
        if mode == "bac":
            look["color"] = self.bins[key]["color"]
        elif mode == "perso" and (rgb := self.option(CONF_COLOR)):
            look["color"] = "#{:02x}{:02x}{:02x}".format(*(int(c) for c in rgb))
        return look

    def _wording(self, kind: str, keys: list[str]) -> tuple[str, str]:
        """Titre et texte d'un rappel de sortie, personnalisés ou d'origine."""
        names = [self.bins[k]["name"] for k in keys]
        first = self.status[keys[0]]
        day = schedule.long_date(first["date"])
        near = {0: "aujourd'hui, ", 1: "demain, "}.get(first["days"], "")
        reasons = list(dict.fromkeys(self.status[k]["reason"] for k in keys if self.status[k]["reason"]))
        variables = {
            "poubelles": _join(names), "liste": names, "date": day, "jour": first["date"].isoformat(),
            "raison": ". ".join(reasons),
        }
        title_key, original = {
            CONF_REMINDER: (CONF_TITLE_REMINDER, f"⏰ {_join(names)} à sortir"),
            CONF_CRITICAL: (CONF_TITLE_CRITICAL, f"🚨 {_join(names)} toujours pas dehors !"),
        }.get(kind, (CONF_TITLE, f"🗑️ {_join(names)} à sortir"))
        title = self._custom(title_key, variables)
        text = {CONF_REMINDER: CONF_TEXT_REMINDER, CONF_CRITICAL: CONF_TEXT_CRITICAL, CONF_MORNING: CONF_TEXT_MORNING}.get(kind, CONF_TEXT_EVE)
        message = self._custom(text, variables)
        return (
            title or original,
            message or "\n".join([f"Collecte {near}{day}.", *(f"{r}." for r in reasons)]),
        )

    def _custom(self, key: str, variables: dict[str, Any]) -> str:
        """Modèle rendu ; "" s'il est vide ou en erreur, pour que le rappel parte quand même."""
        if not (raw := str(self.option(key) or "").strip()):
            return ""
        try:
            return str(Template(raw, self.hass).async_render(variables, parse_result=False)).strip()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Texte de notification « %s » invalide, texte d'origine envoyé : %s", key, err)
            return ""

    async def async_test(self, critical: bool = False) -> None:
        """Envoie le rappel ou l'alerte critique du prochain bac, sans effet sur les bacs."""
        targets = [t.removeprefix("notify.") for t in self.option(CONF_NOTIFY)]
        if not targets:
            raise ServiceValidationError("Aucun téléphone choisi dans les réglages de l'intégration")
        if missing := [t for t in targets if not self.hass.services.has_service("notify", t)]:
            raise ServiceValidationError(f"Téléphone introuvable : {', '.join(missing)}")
        dated = [k for k, s in self.status.items() if s["date"]]
        if not dated:
            raise ServiceValidationError("Aucune collecte prévue : choisis d'abord les jours d'un bac")
        key = min(dated, key=lambda k: self.status[k]["date"])
        title, message = self._wording(CONF_CRITICAL if critical else CONF_EVE, [key])
        payload = {"title": title, "message": f"{message}\n(Ceci est un test.)", "data": {
            "tag": f"{DOMAIN}_test", **self._urgency(critical), **self._look(key),
            "actions": [{"action": "POUBELLES_TEST", "title": b["title"]} for b in self._buttons("")],
        }}
        for target in targets:
            await self.hass.services.async_call("notify", target, payload, blocking=True)

    def _notify(self, payload: dict[str, Any], phones_only: bool = False) -> None:
        for target in self.option(CONF_NOTIFY):
            service = target.removeprefix("notify.")
            if phones_only and not service.startswith("mobile_app_"):
                continue
            if self.hass.services.has_service("notify", service):
                self.hass.async_create_task(self._async_notify(service, payload))
            else:
                _LOGGER.warning("Service notify.%s introuvable, rappel non envoyé", service)

    async def _async_notify(self, service: str, payload: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call("notify", service, payload, blocking=True)
        except Exception:  # noqa: BLE001 - un téléphone injoignable ne doit pas bloquer les autres
            _LOGGER.exception("Échec du rappel via notify.%s", service)

    def _clear(self) -> None:
        """Plus rien à faire : retire la notification des téléphones."""
        if self.stage not in ("sortir", "rentrer"):
            self._stop_snooze()
            self._notify({"message": "clear_notification", "data": {"tag": DOMAIN}}, phones_only=True)

    def _still_due(self, kind: str, pairs: str) -> list[str]:
        """Bacs d'une notification toujours concernés : elle peut dater de la semaine passée."""
        keys = []
        for pair in filter(None, pairs.split(",")):
            key, _, day = pair.partition(":")
            if key not in self.bins:
                continue
            if kind == CONF_BACK:
                entry = self._to_bring_back(key)
                current = entry and entry["date"]
            else:
                current = None if key in self.out else str(self.status[key]["date"])
            if current == day:
                keys.append(key)
        return keys

    @callback
    def _on_action(self, event: Event) -> None:
        action, _, rest = str(event.data.get("action", "")).partition("|")
        if action == ACTION_USUAL:
            key, _, day = rest.partition(":")
            if any(o["bin"] == key and o["planned"] == day and o["why"] == "a_confirmer" for o in self.upcoming):
                self.move_date(key, date.fromisoformat(day), date.fromisoformat(day))
            return
        if action not in (ACTION_DONE, ACTION_SNOOZE):
            return
        kind, _, pairs = rest.partition("|")
        if not (keys := self._still_due(kind, pairs)):
            return
        if action == ACTION_DONE:
            (self.mark_back if kind == CONF_BACK else self.mark_out)(keys)
            return
        self._stop_snooze()

        @callback
        def _again(_: datetime) -> None:
            self._snooze = None
            if keys := self._still_due(kind, pairs):
                self._announce(kind, keys)

        self._snooze = async_track_point_in_time(
            self.hass, _again, dt_util.utcnow() + timedelta(minutes=SNOOZE_MINUTES)
        )
