"""Agenda des collectes."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import BinsConfigEntry, schedule
from .entity import HubEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: BinsConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([BinsCalendar(entry.runtime_data, "collections", "calendar.poubelles_collectes")])


class BinsCalendar(HubEntity, CalendarEntity):
    def _events(self, start: date, end: date) -> list[CalendarEvent]:
        return sorted(
            (
                CalendarEvent(
                    start=o["date"], end=o["date"] + timedelta(1), summary=f"🗑️ {item['name']}",
                    description=self.manager.reason(o),
                )
                for item in self.manager.bins.values()
                for o in schedule.collections(item, start, end)
            ),
            key=lambda e: e.start,
        )

    @property
    def event(self) -> CalendarEvent | None:
        today = dt_util.now().date()
        return next(iter(self._events(today, today + timedelta(35))), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        last = dt_util.as_local(end_date) - timedelta(microseconds=1)
        return self._events(dt_util.as_local(start_date).date(), last.date())
