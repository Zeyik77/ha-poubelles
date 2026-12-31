"""Essai dans un vrai Home Assistant : installer l'intégration, s'en servir, l'enlever.

Lancé chaque semaine par GitHub avec la dernière version publiée. Ne dépend que de l'interface
publique de Home Assistant, pas de ses outils de test internes.
"""
import json
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

DOMAIN = "poubelles"
PORT = 8129
ACTIONS = [
    ("mark_out", {"bin": "marron"}),
    ("undo_out", {"bin": "marron"}),
    ("add_bin", {"name": "Poubelle verte", "color": "#43a047", "weekdays": [2], "interval": 2}),
    ("update_bin", {"bin": "verte", "name": "Végétaux"}),
    ("add_date", {"bin": "verte", "date": "2099-01-05"}),
    ("delete_bin", {"bin": "verte"}),
]
BASE = f"http://127.0.0.1:{PORT}"
ROOT = Path(__file__).parents[1]
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
token = None


def api(method, path, data=None, form=False):
    body, headers = None, {}
    if data is not None:
        body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(BASE + path, body, headers, method=method)
    try:
        with opener.open(request, timeout=60) as answer:
            raw = answer.read()
            return json.loads(raw) if "json" in answer.headers.get("Content-Type", "") else raw
    except urllib.error.HTTPError as err:
        raise SystemExit(f"ÉCHEC {method} {path} : {err.code} {err.read().decode()[:500]}") from err


def wait(what, check, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            if value := check():
                return value
        except (OSError, SystemExit):
            pass
        time.sleep(1)
    raise SystemExit(f"ÉCHEC : {what} après {seconds} s")


def defaults(schema):
    """Remplit un formulaire avec les valeurs qu'il propose."""
    data = {}
    for field in schema:
        if field.get("type") == "expandable":
            data[field["name"]] = defaults(field["schema"])
        elif "default" in field:
            data[field["name"]] = field["default"]
        elif (value := (field.get("description") or {}).get("suggested_value")) is not None:
            data[field["name"]] = value
    return data


def scenario(process):
    global token

    def started():
        if process.poll() is not None:
            raise RuntimeError("Home Assistant s'est arrêté au démarrage")
        return api("GET", "/api/onboarding")

    wait("Home Assistant ne démarre pas", started, 420)
    client = BASE + "/"
    user = api("POST", "/api/onboarding/users", {
        "client_id": client, "name": "Essai", "username": "essai", "password": secrets.token_hex(12), "language": "fr",
    })
    token = api("POST", "/auth/token", {
        "grant_type": "authorization_code", "code": user["auth_code"], "client_id": client,
    }, form=True)["access_token"]
    wait("démarrage incomplet", lambda: api("GET", "/api/config")["state"] == "RUNNING", 180)
    print("Home Assistant", api("GET", "/api/config")["version"])

    flow = api("POST", "/api/config/config_entries/flow", {"handler": DOMAIN})
    assert flow["type"] == "form", flow
    done = api("POST", f"/api/config/config_entries/flow/{flow['flow_id']}", defaults(flow["data_schema"]))
    assert done["type"] == "create_entry", done

    def entry():
        return next(e for e in api("GET", "/api/config/config_entries/entry") if e["domain"] == DOMAIN)

    wait("intégration non chargée", lambda: entry()["state"] == "loaded", 60)
    print("Installée et chargée")

    def main():
        return next((s for s in api("GET", "/api/states") if s["attributes"].get("integration") == DOMAIN), None)

    print("Capteur de la carte :", wait("capteur de la carte absent", main, 30)["entity_id"])
    for action, data in ACTIONS:
        api("POST", f"/api/services/{DOMAIN}/{action}", data)
        assert main()["state"] not in ("unavailable", "unknown"), action
        print("Action", action)
    options = api("POST", "/api/config/config_entries/options/flow", {"handler": entry()["entry_id"]})
    assert options["type"] in ("form", "menu"), options
    card = next((ROOT / "custom_components" / DOMAIN / "frontend").glob("*.js"))
    assert api("GET", f"/{DOMAIN}/{card.name}") == card.read_bytes(), "carte non servie"
    print("Options et carte")
    api("POST", f"/api/config/config_entries/entry/{entry()['entry_id']}/reload", {})
    wait("rechargement", lambda: entry()["state"] == "loaded" and main(), 60)
    api("DELETE", f"/api/config/config_entries/entry/{entry()['entry_id']}")
    assert main() is None, "entités restantes"
    print("Rechargée puis supprimée")


def check_log(log):
    """Erreurs de l'intégration, et fonctions que Home Assistant annonce vouloir supprimer."""
    entries = re.split(r"\n(?=\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", re.sub(r"\x1b\[[0-9;]*m", "", log))
    ours = [e for e in entries if DOMAIN in e]
    bad = [e for e in ours if " ERROR " in e or " CRITICAL " in e]
    old = [e for e in ours if re.search(r"deprecat|stop working|will be removed|custom integration '", e, re.I)]
    for title, found in (("ERREUR", bad), ("BIENTÔT SUPPRIMÉ", old)):
        for text in found:
            print(f"--- {title}\n{text[:2500]}")
    if bad or old:
        raise SystemExit("ÉCHEC : voir les messages ci-dessus")
    print("Aucune erreur, rien de bientôt supprimé")


def run():
    config = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "custom_components", config / "custom_components")
    (config / "configuration.yaml").write_text(
        "homeassistant:\n  name: Essai\n  language: fr\n  country: FR\n  time_zone: Europe/Paris\n"
        "  unit_system: metric\n"
        f"http:\n  server_port: {PORT}\napi:\nconfig:\nfrontend:\nlovelace:\nlogger:\n  default: warning\n"
    )
    out = config / "sortie.txt"
    with out.open("w") as stream:
        process = subprocess.Popen(
            [sys.executable, "-m", "homeassistant", "-c", str(config), *sys.argv[1:]],
            stdout=stream, stderr=subprocess.STDOUT,
        )
        try:
            scenario(process)
        except BaseException:
            print("--- Fin du journal de Home Assistant\n" + out.read_text()[-4000:])
            raise
        finally:
            process.terminate()
            try:
                process.wait(90)
            except subprocess.TimeoutExpired:
                process.kill()
    check_log(out.read_text())


if __name__ == "__main__":
    run()
