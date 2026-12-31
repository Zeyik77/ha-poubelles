"""Dates de collecte. Fonctions pures, sans dépendance à Home Assistant."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta
from typing import Any

MARGIN = 10  # une collecte peut être déplacée par un férié au-delà des bornes

KINDS = ["ordures", "tri", "verre", "vegetaux", "papier"]
HOLIDAYS = ["choisir", "non", "veille_3", "lendemain_3", "veille", "lendemain"]
DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS = [
    "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
    "décembre",
]

NEW_BIN: dict[str, Any] = {
    "name": "Poubelle",
    "color": "#78828c",
    "kind": "ordures",
    "weekdays": [],  # 0 = lundi
    "interval": 1,  # toutes les N semaines
    "anchor": None,  # une date de collecte connue, pour caler les semaines
    "months": [],  # vide : toute l'année
    "holidays": "choisir",
    "notify": True,
    "moves": {},  # date prévue -> nouvelle date, ou None si annulée
    "extra": [],
}
STARTERS = [
    {"name": "Poubelle marron", "color": "#8d6e63", "kind": "ordures", "weekdays": [4]},
    {"name": "Poubelle jaune", "color": "#f5c518", "kind": "tri", "weekdays": [1]},
]


def slug(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return re.sub(r"^(poubelles?|bacs?)_(?=.)", "", text) or "bac"


def long_date(day: date) -> str:
    return f"{DAYS[day.weekday()]} {'1er' if day.day == 1 else day.day} {MONTHS[day.month - 1]}"


def easter(year: int) -> date:
    """Dimanche de Pâques (Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (b - (b + 8) // 25 + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def public_holidays(year: int, main_only: bool) -> set[date]:
    main = {date(year, 1, 1), date(year, 5, 1), date(year, 12, 25)}
    if main_only:
        return main
    paques = easter(year)
    return main | {
        paques + timedelta(1), paques + timedelta(39), paques + timedelta(50), date(year, 5, 8), date(year, 7, 14),
        date(year, 8, 15), date(year, 11, 1), date(year, 11, 11),
    }


def _shift(day: date, rule: str) -> date:
    if rule in ("choisir", "non"):
        return day
    step = timedelta(-1 if rule.startswith("veille") else 1)
    while day in public_holidays(day.year, rule.endswith("_3")):
        day += step
    return day


def _planned(item: dict[str, Any], day: date) -> bool:
    """Le jour correspond-il au rythme habituel ?"""
    if day.weekday() not in item["weekdays"] or (item["months"] and day.month not in item["months"]):
        return False
    if item["interval"] == 1 or not item["anchor"]:
        return True
    anchor = date.fromisoformat(item["anchor"])
    monday = anchor - timedelta(anchor.weekday())
    return ((day - timedelta(day.weekday())) - monday).days // 7 % item["interval"] == 0


def occurrences(item: dict[str, Any], start: date, end: date) -> list[dict[str, Any]]:
    """Collectes de start à end inclus, annulées comprises.

    `planned` est la date habituelle, `why` dit pourquoi `date` en diffère.
    """
    found: dict[date, dict[str, Any]] = {}
    cancelled = []

    def add(day: date, planned: date, why: str | None) -> None:
        if start <= day <= end and day not in found:
            found[day] = {"date": day, "planned": planned, "why": why}

    # Une date déplacée à la main peut venir de très loin : on part d'elle, pas de la fenêtre.
    for planned_iso, target in item["moves"].items():
        planned = date.fromisoformat(planned_iso)
        if not _planned(item, planned):
            continue
        if target:
            add(date.fromisoformat(target), planned, "deplacee")
        elif start <= planned <= end:
            cancelled.append({"date": planned, "planned": planned, "why": "annulee"})
    for iso in item["extra"]:
        add(date.fromisoformat(iso), date.fromisoformat(iso), "ajoutee")
    day = start - timedelta(MARGIN)
    while day <= end + timedelta(MARGIN):
        if _planned(item, day) and day.isoformat() not in item["moves"]:
            real = _shift(day, item["holidays"])
            why = None if real == day else "ferie"
            if item["holidays"] == "choisir" and day in public_holidays(day.year, main_only=False):
                why = "a_confirmer"  # date habituelle tant que l'utilisateur n'a rien choisi
            add(real, day, why)
        day += timedelta(1)
    return sorted([*found.values(), *cancelled], key=lambda o: o["date"])


def collections(item: dict[str, Any], start: date, end: date) -> list[dict[str, Any]]:
    return [o for o in occurrences(item, start, end) if o["why"] != "annulee"]


def next_collection(item: dict[str, Any], start: date) -> dict[str, Any] | None:
    """Première collecte à partir de start ; cherche jusqu'à 13 mois pour les bacs saisonniers."""
    for days in (35, 400):
        if found := collections(item, start, start + timedelta(days)):
            return found[0]
    return None


def previous_collection(item: dict[str, Any], before: date) -> date | None:
    found = collections(item, before - timedelta(35), before - timedelta(1))
    return found[-1]["date"] if found else None
