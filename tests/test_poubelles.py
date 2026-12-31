"""Tests dans un vrai cœur Home Assistant."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
import json
from unittest.mock import patch
from pathlib import Path

import pytest
import yaml
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry, async_capture_events, async_fire_time_changed, async_mock_service,
)

from custom_components.poubelles import schedule
from custom_components.poubelles.const import CARD_FILE, VERSION

D = "poubelles"
S = "sensor.poubelles_a_faire"
TZ = ZoneInfo("Europe/Paris")
OPTIONS = {"critical": "", "notify": ["notify.mobile_app_tel"], "eve": "19:00:00", "reminder": "21:30:00", "end": "12:00:00"}


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    yield


@pytest.fixture
async def paris(hass, freezer):
    hass.config.language = "fr"
    await hass.config.async_set_time_zone("Europe/Paris")
    freezer.move_to(datetime(2026, 12, 29, 15, 31, tzinfo=TZ))  # un mardi, collecte du jaune passée


async def setup(hass, auto=True, **options):
    e = MockConfigEntry(domain=D, title="Poubelles", options={**OPTIONS, **options})
    e.add_to_hass(hass)
    rule = "veille_3" if auto else "choisir"
    with patch.object(schedule, "STARTERS", [{**s, "holidays": rule} for s in schedule.STARTERS]):
        assert await hass.config_entries.async_setup(e.entry_id)
        await hass.async_block_till_done()
    return e


async def go(hass, freezer, *when):
    t = datetime(*when, tzinfo=TZ)
    freezer.move_to(t)
    async_fire_time_changed(hass, t)
    await hass.async_block_till_done()


async def call(hass, name, /, **data):
    await hass.services.async_call(D, name, data, blocking=True)
    await hass.async_block_till_done()


def b(**k):
    return {**schedule.NEW_BIN, "moves": {}, "extra": [], **k}


def days(item, start, end):
    return [o["date"].isoformat() for o in schedule.collections(item, date.fromisoformat(start), date.fromisoformat(end))]


def test_schedule():
    marron = b(weekdays=[4], holidays="veille_3")
    assert days(marron, "2026-12-29", "2027-01-10") == ["2026-12-31", "2027-01-08"]
    assert days({**marron, "holidays": "non"}, "2026-12-29", "2027-01-03") == ["2027-01-01"]
    assert days({**marron, "holidays": "lendemain"}, "2026-12-29", "2027-01-03") == ["2027-01-02"]
    # le férié hors fenêtre se décale dedans, et réciproquement
    assert days(marron, "2026-12-31", "2026-12-31") == ["2026-12-31"]
    assert days(marron, "2027-01-01", "2027-01-01") == []
    # 14 juillet 2027 : mercredi
    assert days(b(weekdays=[2]), "2027-07-12", "2027-07-16") == ["2027-07-14"]
    assert days(b(weekdays=[2], holidays="veille"), "2027-07-12", "2027-07-16") == ["2027-07-13"]
    assert schedule.easter(2027) == date(2027, 3, 28) and schedule.easter(2026) == date(2026, 4, 5)
    quinze = b(weekdays=[1], interval=2, anchor="2026-12-29", holidays="non")
    assert days(quinze, "2026-12-29", "2027-01-31") == ["2026-12-29", "2027-01-12", "2027-01-26"]
    assert days(quinze, "2026-12-01", "2026-12-28") == ["2026-12-01", "2026-12-15"]
    vert = b(weekdays=[0], months=[4, 5])
    assert schedule.next_collection(vert, date(2026, 6, 1))["date"] == date(2027, 4, 5)
    assert schedule.next_collection(b(), date(2026, 6, 1)) is None
    deplace = b(weekdays=[1], moves={"2027-01-05": "2027-02-20", "2027-01-12": None})
    assert days(deplace, "2027-01-04", "2027-01-20") == ["2027-01-19"]
    assert "2027-02-20" in days(deplace, "2027-02-18", "2027-02-21")


@pytest.mark.parametrize(("name", "slug"), [("Poubelle jaune", "jaune"), ("Bac à verre", "a_verre"), ("Poubelle", "poubelle"), ("🗑️", "bac")])
def test_slug(name, slug):
    assert schedule.slug(name) == slug


async def test_flow(hass, paris):
    r = await hass.config_entries.flow.async_init(D, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"more": {"reminder": "21:30:00"}})
    assert r["type"] == "create_entry" and r["options"]["reminder"] == "21:30:00" and "more" not in r["options"] and r["options"]["critical"] == ""
    await hass.async_block_till_done()
    assert set(r["result"].runtime_data.bins) == {"marron", "jaune"}
    o = await hass.config_entries.options.async_init(r["result"].entry_id)
    assert o["type"] == "menu"
    o = await hass.config_entries.options.async_configure(o["flow_id"], {"next_step_id": "reminders"})
    o = await hass.config_entries.options.async_configure(o["flow_id"], {"notify": ["notify.x"], "more": {"back": "18:00:00"}})
    await hass.async_block_till_done()
    assert r["result"].runtime_data.option("back") == "18:00:00" and not r["result"].runtime_data.option("reminder")
    for step, sent in (("texts", {"text_eve": "Coucou", "notif_color_mode": "perso", "notif_color": [1, 2, 255]}), ("texts", {})):
        o = await hass.config_entries.options.async_init(r["result"].entry_id)
        o = await hass.config_entries.options.async_configure(o["flow_id"], {"next_step_id": step})
        assert o["type"] == "form"
        o = await hass.config_entries.options.async_configure(o["flow_id"], sent)
        assert o["type"] == "create_entry"
        await hass.async_block_till_done()
        m = r["result"].runtime_data
        assert (m.option("text_eve") or None) == (sent.get("text_eve"))
    assert m.option("back") == "18:00:00" and m.option("notif_icon") == ""


async def test_cycle(hass, freezer, paris):
    notify = async_mock_service(hass, "notify", "mobile_app_tel")
    events = async_capture_events(hass, "poubelles_rappel")
    e = await setup(hass, back="18:00:00")
    m = e.runtime_data
    st = hass.states.get(S)
    assert st.state == "attente" and st.attributes["focus"] == ["marron"]
    assert hass.states.get("sensor.poubelles_marron_prochaine_collecte").state == "2026-12-31"
    assert hass.states.get("sensor.poubelles_prochaine_collecte").attributes["bacs"] == ["Poubelle marron"]
    assert hass.states.get("button.poubelles_c_est_fait").state == "unavailable"
    await go(hass, freezer, 2026, 12, 30, 18, 59)
    assert not notify
    await go(hass, freezer, 2026, 12, 30, 19, 0)
    assert hass.states.get(S).state == "sortir" and hass.states.get("binary_sensor.poubelles_marron_a_sortir").state == "on"
    assert hass.states.get("binary_sensor.poubelles_a_sortir").state == "on"
    assert len(notify) == 1 and notify[0].data["title"] == "🗑️ Poubelle marron à sortir"
    assert notify[0].data["message"] == "Collecte demain, jeudi 31 décembre.\nAvancée : le vendredi 1er janvier est férié."
    done, snooze = (a["action"] for a in notify[0].data["data"]["actions"])
    await go(hass, freezer, 2026, 12, 30, 19, 1)
    assert len(notify) == 1
    hass.bus.async_fire("mobile_app_notification_action", {"action": snooze})
    await hass.async_block_till_done()
    await go(hass, freezer, 2026, 12, 30, 19, 32)
    assert len(notify) == 2
    await go(hass, freezer, 2026, 12, 30, 21, 30)
    assert len(notify) == 3 and notify[2].data["title"].startswith("⏰")
    hass.bus.async_fire("mobile_app_notification_action", {"action": done})
    await hass.async_block_till_done()
    assert hass.states.get(S).state == "dehors" and hass.states.get("switch.poubelles_marron_sortie").state == "on"
    assert notify[-1].data["message"] == "clear_notification"
    # la collecte passe
    await go(hass, freezer, 2026, 12, 31, 12, 0)
    assert hass.states.get(S).state == "rentrer" and m.last["marron"]["out_at"]
    n = len(notify)
    await go(hass, freezer, 2026, 12, 31, 18, 0)
    assert len(notify) == n + 1 and notify[-1].data["title"] == "🏠 Poubelle marron à rentrer"
    # l'ancien bouton ne valide pas la collecte suivante
    hass.bus.async_fire("mobile_app_notification_action", {"action": done})
    await hass.async_block_till_done()
    assert hass.states.get("switch.poubelles_marron_sortie").state == "off"
    await hass.services.async_call("button", "press", {"entity_id": "button.poubelles_c_est_fait"}, blocking=True)
    assert hass.states.get(S).state == "attente" and m.last["marron"]["back_at"]
    assert m.status["marron"]["date"] == date(2027, 1, 8)
    assert [x.data["kind"] for x in events] == ["eve", "eve", "reminder", "back"]


async def test_downtime(hass, freezer, paris):
    """Arrêt de dix jours : les collectes passées sont rattrapées, un seul rappel part au retour."""
    notify = async_mock_service(hass, "notify", "mobile_app_tel")
    e = await setup(hass)
    await hass.config_entries.async_unload(e.entry_id)
    freezer.move_to(datetime(2027, 1, 7, 22, 0, tzinfo=TZ))
    await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done()
    m = e.runtime_data
    assert {k: (j["date"], j["out_at"]) for k, j in m.last.items()} == {"jaune": ("2027-01-05", None), "marron": ("2026-12-31", None)}
    assert len(notify) == 1 and notify[0].data["title"].startswith("⏰ Poubelle marron")
    await call(hass, "delete_bin", bin="jaune")
    assert "jaune" not in m.last


async def test_dates_from_card(hass, freezer, paris):
    e = await setup(hass)
    m = e.runtime_data
    await call(hass, "mark_out", bin="marron")
    await call(hass, "move_date", bin="marron", date="2027-01-01", to="2027-01-02")
    assert m.status["marron"]["date"] == date(2027, 1, 2) and m.status["marron"]["out_at"] is None
    assert m.status["marron"]["reason"] == "Déplacée, prévue le vendredi 1er janvier"
    await call(hass, "restore_date", bin="marron", date="2027-01-01")
    assert m.status["marron"]["date"] == date(2026, 12, 31)
    await call(hass, "cancel_date", bin="marron", date="2027-01-01")
    assert m.status["marron"]["date"] == date(2027, 1, 8)
    assert any(o["why"] == "annulee" for o in m.upcoming)
    await call(hass, "add_date", bin="marron", date="2027-01-04")
    assert m.status["marron"]["date"] == date(2027, 1, 4)
    await call(hass, "cancel_date", bin="marron", date="2027-01-04")
    assert m.status["marron"]["date"] == date(2027, 1, 8)
    for bad in ({"date": "2027-01-03", "to": "2027-01-06"}, {"date": "2027-01-08", "to": "2026-12-01"}):
        with pytest.raises(ServiceValidationError):
            await call(hass, "move_date", bin="marron", **bad)
    ev = await hass.services.async_call("calendar", "get_events", {
        "entity_id": "calendar.poubelles_collectes", "start_date_time": "2027-01-04 00:00:00", "end_date_time": "2027-01-09 00:00:00",
    }, blocking=True, return_response=True)
    assert [x["start"] for x in ev["calendar.poubelles_collectes"]["events"]] == ["2027-01-05", "2027-01-08"]


async def test_bins_from_card(hass, freezer, paris):
    e = await setup(hass)
    m = e.runtime_data
    await call(hass, "add_bin", name="Poubelle verte", color="#43a047", kind="vegetaux", weekdays=[2], interval=2)
    assert m.bins["verte"]["anchor"] == "2026-12-30"
    assert hass.states.get("sensor.poubelles_verte_prochaine_collecte").state == "2026-12-30"
    assert hass.states.get("switch.poubelles_verte_sortie") is not None
    await call(hass, "update_bin", bin="verte", name="Végétaux", weekdays=[])
    assert hass.states.get("sensor.poubelles_verte_prochaine_collecte").state == "unknown"
    assert hass.states.get("sensor.poubelles_verte_prochaine_collecte").name.startswith("Végétaux")
    with pytest.raises(ServiceValidationError):
        await call(hass, "mark_out", bin="verte")
    await call(hass, "delete_bin", bin="verte")
    assert hass.states.get("sensor.poubelles_verte_prochaine_collecte") is None
    for key in ("marron", "jaune"):
        await call(hass, "delete_bin", bin=key)
    assert hass.states.get(S).state == "aucune" and m.focus == []
    assert await hass.config_entries.async_reload(e.entry_id)
    await hass.async_block_till_done()
    assert e.runtime_data.bins == {}


async def test_card_resource(hass, paris):
    assert await async_setup_component(hass, "lovelace", {})
    e = await setup(hass)
    res = hass.data["lovelace"].resources
    assert [i["url"].rsplit("-", 1)[0] for i in res.async_items()] == [f"/{D}/{CARD_FILE}?v={VERSION}"]
    await hass.config_entries.async_remove(e.entry_id)
    assert res.async_items() == []


def test_files():
    root = Path(__file__).parents[1]
    c = root / "custom_components" / D
    assert json.loads((c / "manifest.json").read_text())["version"] == VERSION
    assert f'VERSION = "{VERSION}"' in (c / "frontend" / CARD_FILE).read_text()
    assert f"## {VERSION}" in (root / "CHANGELOG.md").read_text()
    fr, en = (json.loads((c / "translations" / f"{x}.json").read_text()) for x in ("fr", "en"))
    services = yaml.safe_load((c / "services.yaml").read_text())

    def keys(x):
        return {k: keys(v) for k, v in x.items()} if isinstance(x, dict) else None
    assert keys(fr) == keys(en)
    assert {k: set((v or {}).get("fields", {})) for k, v in services.items()} == {k: set(v["fields"]) for k, v in fr["services"].items()}


async def test_holiday_choice(hass, freezer, paris):
    """Rien n'est avancé d'office : la date est demandée, puis choisie."""
    notify = async_mock_service(hass, "notify", "mobile_app_tel")
    freezer.move_to(datetime(2026, 12, 21, 10, 0, tzinfo=TZ))
    m = (await setup(hass, auto=False)).runtime_data
    assert m.status["marron"]["date"] == date(2026, 12, 25) and not notify
    assert [o["planned"] for o in m.upcoming if o["why"] == "a_confirmer"] == ["2026-12-25", "2027-01-01"]
    await go(hass, freezer, 2026, 12, 21, 19, 0)
    asked = [n for n in notify if "quand passe" in n.data.get("title", "")]
    assert len(asked) == 1 and "vendredi 25 décembre est férié" in asked[0].data["message"]
    await call(hass, "move_date", bin="marron", date="2026-12-25", to="2026-12-28")
    assert m.status["marron"]["date"] == date(2026, 12, 28)
    await go(hass, freezer, 2026, 12, 27, 19, 0)
    assert m.status["marron"]["stage"] == "sortir"
    await go(hass, freezer, 2026, 12, 28, 19, 0)
    asked = [n for n in notify if "quand passe" in n.data.get("title", "")]
    assert len(asked) == 2
    hass.bus.async_fire("mobile_app_notification_action", {"action": asked[1].data["data"]["actions"][0]["action"]})
    await hass.async_block_till_done()
    assert m.status["marron"]["date"] == date(2027, 1, 1) and m.status["marron"]["reason"] == "Maintenue à la date habituelle"


async def test_truck_did_not_come(hass, freezer, paris):
    freezer.move_to(datetime(2026, 12, 24, 20, 0, tzinfo=TZ))
    m = (await setup(hass, auto=False)).runtime_data
    await call(hass, "mark_out", bin="marron")
    await go(hass, freezer, 2026, 12, 25, 13, 0)
    assert m.last["marron"]["planned"] == "2026-12-25"
    await call(hass, "move_date", bin="marron", date="2026-12-25", to="2026-12-28")
    assert "marron" not in m.last and m.status["marron"]["stage"] == "dehors" and m.status["marron"]["date"] == date(2026, 12, 28)
    await go(hass, freezer, 2026, 12, 28, 12, 0)
    assert m.last["marron"]["date"] == "2026-12-28" and m.last["marron"]["out_at"].startswith("2026-12-24")
    assert m.status["marron"]["date"] == date(2027, 1, 1)


async def test_custom_wording(hass, freezer, paris):
    notify = async_mock_service(hass, "notify", "mobile_app_tel")
    await setup(hass, title_notif="🏠 {{ poubelles }}", text_eve="{{ date }} {{ jour }} {{ liste | count }} {{ raison }}",
                title_reminder="{{ pas_fini", notif_icon="", notif_color_mode="aucune")
    await call(hass, "test_notification")
    assert notify[0].data["title"] == "🏠 Poubelle marron" and notify[0].data["message"].endswith("(Ceci est un test.)")
    hass.bus.async_fire("mobile_app_notification_action", {"action": notify[0].data["data"]["actions"][0]["action"]})
    await hass.async_block_till_done()
    assert hass.states.get("switch.poubelles_marron_sortie").state == "off"
    await go(hass, freezer, 2026, 12, 30, 19, 0)
    assert notify[1].data["message"] == "jeudi 31 décembre 2026-12-31 1 Avancée : le vendredi 1er janvier est férié"
    assert "notification_icon" not in notify[1].data["data"] and "color" not in notify[1].data["data"]
    await go(hass, freezer, 2026, 12, 30, 21, 30)
    assert notify[2].data["title"] == "⏰ Poubelle marron à sortir"
    await hass.services.async_call("button", "press", {"entity_id": "button.poubelles_tester_la_notification"}, blocking=True)
    assert len(notify) == 4


async def test_notification_errors(hass, paris):
    await setup(hass)
    with pytest.raises(ServiceValidationError, match="introuvable"):
        await call(hass, "test_notification")


async def test_upgrade_from_journal(hass, paris, hass_storage):
    """Les anciennes données, avec journal, sont relues."""
    e = await setup(hass)
    m = e.runtime_data
    old = {**m.data(), "journal": [
        {"id": "b", "bin": "marron", "date": "2026-12-28", "planned": "2026-12-25", "out_at": None, "back_at": None},
        {"id": "a", "bin": "marron", "date": "2026-12-18", "planned": "2026-12-18", "out_at": None, "back_at": None},
    ]}
    del old["last"]
    await hass.config_entries.async_unload(e.entry_id)
    await m.store.async_save(old)
    assert await hass.config_entries.async_setup(e.entry_id)
    assert e.runtime_data.last["marron"]["date"] == "2026-12-28"


async def test_critical(hass, freezer, paris):
    notify = async_mock_service(hass, "notify", "mobile_app_tel")
    e = await setup(hass)
    # Réglage absent, donc 22h.
    options = {k: v for k, v in e.options.items() if k != "critical"}
    hass.config_entries.async_update_entry(e, options=options)
    await hass.async_block_till_done()
    for at in ((19, 0), (21, 30), (22, 0), (22, 1)):
        await go(hass, freezer, 2026, 12, 30, *at)
    assert [n.data["data"]["push"]["interruption-level"] for n in notify] == ["time-sensitive", "time-sensitive", "critical"]
    alert = notify[-1].data
    assert alert["title"] == "🚨 Poubelle marron toujours pas dehors !"
    assert alert["data"]["push"]["sound"] == {"name": "default", "critical": 1, "volume": 1.0}
    hass.bus.async_fire("mobile_app_notification_action", {"action": alert["data"]["actions"][0]["action"]})
    await hass.async_block_till_done()
    assert hass.states.get("switch.poubelles_marron_sortie").state == "on"
    # Bac déjà sorti : rien. Essai à la demande : critique.
    await go(hass, freezer, 2027, 1, 4, 19, 0)
    await call(hass, "mark_out", bin="jaune")
    n = len(notify)
    await go(hass, freezer, 2027, 1, 4, 22, 0)
    assert len(notify) == n
    await call(hass, "test_notification", critical=True)
    assert notify[-1].data["data"]["push"]["interruption-level"] == "critical"


async def test_critical_not_sent_late(hass, freezer, paris):
    """Redémarrage à 3h du matin : un rappel normal, pas de sirène."""
    notify = async_mock_service(hass, "notify", "mobile_app_tel")
    freezer.move_to(datetime(2026, 12, 31, 3, 0, tzinfo=TZ))
    await setup(hass, critical="22:00:00")
    assert [n.data["data"]["push"]["interruption-level"] for n in notify] == ["time-sensitive"]
