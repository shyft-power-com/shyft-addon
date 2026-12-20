from sync_service import SyncService, convert_to_expected_unit, compute_wallbox_max_kw, is_demo_sensor, get_demo_value, feed_in_limit_kw, heating_rod_active, heating_rod_power_kw, dhw_max_temp_c, mapped_entity_id, resolve_dhw_activated, static_sensor_state, static_sensor_number, is_static_number_value, STATIC_NUMBER_SENSOR_KEYS, STATIC_SENSOR_ON, STATIC_SENSOR_OFF
from homeassistant_adapter import HomeAssistantAdapter, EntityState
from shyft_adapter import ShyftAdapter, is_network_error
from constants import DEV_ACCESS_KEY_PREFIX
from live_entity_watcher import LiveEntityWatcher
import problem_registry
import power_sensors
import assistant
import pv_forecast
import effective_price
import base_case
import ev_tiers
import energy_archive
import base_load
import fossil_comparison
import grid_fees
import quarter_plan

import os
from flask import Flask, send_from_directory, jsonify, request, Response
import json
import math
import decimal
import re
import shutil
import time
import csv
import io
import functools
import contextlib
import community_suggestions
import tempfile
import threading
import requests
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo
from apscheduler.schedulers.background import BackgroundScheduler
import logging
import sys


def load_addon_version():
    "Reads the version straight from config.yaml so there's a single source of truth (previously a separate version.py could drift out of sync)"
    try:
        with open("config.yaml", "r", encoding="utf-8") as f:
            match = re.search(r'^version:\s*"([^"]+)"', f.read(), re.MULTILINE)
            if match:
                return match.group(1)
    except Exception:
        pass
    return "0.0.0.0"


def addon_version_number(version_text):
    """Add-on-Version als ZAHL fuer den Mindestversions-Check in Bubble (update_site_addon: addon_version): jeder der bis zu vier
    Versionsteile bekommt drei Stellen (je Teil < 1000), z.B. "0.0.45.285" -> 45285, "0.1.2.3" -> 1002003. Waechst mit jedem
    Release, auch bei einem Wechsel der Minor-/Patch-Stelle, und laesst sich in Bubble als einfache Zahl vergleichen. 0 bei nicht
    lesbarer Version."""
    parts = [int(p) for p in re.findall(r"\d+", str(version_text or ""))[:4]]
    if not parts:
        return 0
    parts += [0] * (4 - len(parts))
    number = 0
    for part in parts:
        number = number * 1000 + min(part, 999)
    return number


def load_build_branch():
    """Git-Branch, von dem dieses Image gebaut wurde (siehe BUILD_BRANCH, vom CI-Workflow unmittelbar
    vor dem Docker-Build geschrieben - kein dauerhafter Unterschied zwischen main und test, damit sich
    beide Branches weiterhin konfliktfrei mergen lassen). Fehlt die Datei (lokaler Build ohne CI, z.B.
    ein Supervisor-Lokalbau), gilt das NICHT als 'test' - der "TESTUMGEBUNG"-Hinweis bleibt dann aus,
    sicherer Default fuer alles ausser einem echten test-Branch-Build."""
    try:
        with open("BUILD_BRANCH", "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def _log_timestamp_prefix():
    """Datum/Uhrzeit-Praefix fuer jede Zeile des Add-on-Protokolls: in der von Home Assistant konfigurierten Zeitzone, sobald
    sie bekannt ist (siehe get_ha_timezone - bewusst nur der Cache, kein HA-Aufruf: der koennte selbst loggen), davor UTC (mit
    Kennzeichnung "UTC")."""
    now = datetime.now(timezone.utc)
    try:
        tz = _ha_timezone_cache["tz"]
    except NameError:  # sehr frueh beim Start, Cache noch nicht definiert
        tz = None
    if tz is not None:
        return now.astimezone(tz).strftime("%Y-%m-%d %H:%M:%S ")
    return now.strftime("%Y-%m-%d %H:%M:%S UTC ")


class _TimestampedStream:
    """Setzt jeder Ausgabezeile (print UND logging) Datum und Uhrzeit voran - im Add-on-Protokoll von Home Assistant stand
    sonst bei den meisten Zeilen keine Uhrzeit. Gibt sonst alles unveraendert an den echten Stream weiter."""

    def __init__(self, stream):
        self._stream = stream
        self._at_line_start = True
        self._lock = threading.Lock()

    def write(self, text):
        # click.echo (Flask-Startbanner) schreibt BYTES in den Stream, sobald er ihn fuer einen Binaerstream haelt (write(b"")
        # klappt) - ohne diese Umwandlung brach das Add-on beim Start mit einem TypeError ab.
        if isinstance(text, (bytes, bytearray)):
            text = bytes(text).decode("utf-8", "replace")
        if not text:
            return 0
        with self._lock:
            out = []
            for part in text.splitlines(keepends=True):
                if self._at_line_start and part.strip():
                    out.append(_log_timestamp_prefix())
                out.append(part)
                self._at_line_start = part.endswith("\n")
            self._stream.write("".join(out))
        return len(text)

    def flush(self):
        self._stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)


_throttled_print_last = {}


def _print_throttled(key, message, min_interval_seconds=1800):
    """Schreibt eine wiederkehrende Meldung (z.B. ein dauerhaft nicht verfuegbarer Sensor, der bei jedem Lauf dieselbe Zeile
    erzeugt) hoechstens alle min_interval_seconds - sonst fuellt sie das Log, ohne etwas Neues zu sagen."""
    now = time.time()
    if now - _throttled_print_last.get(key, 0.0) < min_interval_seconds:
        return
    _throttled_print_last[key] = now
    print(message)


sys.stdout = _TimestampedStream(sys.stdout)
sys.stderr = _TimestampedStream(sys.stderr)
logging.basicConfig(stream=sys.stdout, level=logging.INFO)
# Zugriffslog von Flask/werkzeug (je eine Zeile pro Dashboard-/Chart-Abruf des Frontends) enthaelt keine Fehler- oder Aktionsinformation
# und fuellt das Log - Fehler (WARNING+) bleiben erhalten.
logging.getLogger("werkzeug").setLevel(logging.WARNING)
app = Flask(__name__, static_folder="www", static_url_path="")

VERSION = load_addon_version()
ADDON_VERSION_NUMBER = addon_version_number(VERSION)
# update_site_addon antwortet mit 400, wenn addon_version unter der von shyft-power gesetzten Mindestversion liegt.
ADDON_VERSION_PROBLEM_ID = "addon_version_unsupported"
ADDON_VERSION_UNSUPPORTED_MESSAGE = "Optimierung fehlgeschlagen. Aktualisiere deine Shyft-App, deine Version wird nicht mehr unterstützt."
# update_site_addon antwortet mit 401, wenn der shyft_access_key ungueltig/abgelaufen ist - ohne Hinweis bliebe das Dashboard einfach leer.
ACCESS_KEY_PROBLEM_ID = "access_key_invalid"
# Kein Log-Versand als Weg: er nutzt denselben (abgelehnten) Schluessel und wuerde ebenfalls scheitern - daher nur die E-Mail.
ACCESS_KEY_PROBLEM_MESSAGE = "Probleme mit deinem shyft_access_key. Bitte wende dich an den shyft-Service: info@shyft-power.com."
BUILD_BRANCH = load_build_branch()
SHYFT_ACCESS_KEY = "not_set_yet"
DETAILED_LOGGING = False
OPTIONS_PATH = "/data/options.json"
CONFIG_PATH = "/data/config.json"
DASHBOARD_CACHE_PATH = "/data/dashboard_cache.json"
# Die je Kalendertag aufgezeichnete PV-Prognose fuer den Prognose-vs-Ist-Vergleich (siehe
# _maybe_freeze_pv_forecast_snapshot / /dashboard/pv-forecast-vs-actual). Anders als der Name
# "freeze" nahelegt (historisch: frueher wirklich nur einmal pro Tag geschrieben) wird hier NICHT
# der gesamte Tag beim ersten Sync eingefroren, sondern nur die bereits VERGANGENEN Stunden - fuer
# noch bevorstehende Stunden traegt jeder weitere Sync (alle paar Stunden, siehe
# sync_dashboard_chart_data) die inzwischen aktuellere Prognose nach. Sobald eine Stunde vergangen
# ist, bleibt ihr zuletzt aufgezeichneter Wert unveraendert - das ist dann "die letzte Prognose vor
# Eintritt der Stunde", der eigentliche Vergleichswert fuer die Prognosequalitaet.
PV_FORECAST_SNAPSHOT_PATH = "/data/pv_forecast_snapshot.json"
# Experimentelles Gegenstueck zu PV_FORECAST_SNAPSHOT_PATH fuer "Ladestand Heimspeicher": haelt je
# bereits vergangener Stunde des heutigen Tages fest, was der zu diesem Zeitpunkt JUENGSTE
# Optimierungslauf fuer sie geplant hatte (siehe _maybe_freeze_battery_soc_forecast_snapshot). Dient
# NICHT der normalen Prognose-Anzeige (siehe readBatterySocForecastVsActual-Docstring: dafuer bewusst
# kein Snapshot noetig), sondern nur dem Sichtbarmachen, wie stark sich der Batterie-Plan im
# Tagesverlauf durch Neuplanungen aendert (Nutzer-Vermutung: viele Spruenge, anders als bei PV).
BATTERY_SOC_FORECAST_SNAPSHOT_PATH = "/data/battery_soc_forecast_snapshot.json"
# "Zusammengesetzte" Optimierer-Prognose fuer die Prognose-vs-Ist-Charts (Nutzer-Vorgabe): je Stunde der
# Wert aus dem JUENGSTEN Optimierungslauf, der vor Beginn dieser Stunde lief (siehe
# _record_stitched_forecast_run). Haelt je Stunde heute (ab 0 Uhr lokal) die Spalten aus
# STITCHED_FORECAST_COLUMNS.
STITCHED_FORECAST_PATH = "/data/forecast_stitched.json"
STITCHED_FORECAST_COLUMNS = ("SOC_B", "T_i", "T_HW", "SOC_EV", "T_i_Target")
CAR_PRESENCE_LOG_PATH = "/data/car_presence_log.json"
CAR_PRESENCE_LOG_MAX_DAYS = 180
# "Fahrt planen"-Feature (Dashboard, siehe planCarTrip): einmalige, vom Nutzer angekuendigte
# Zusatzfahrten, die compute_car_presence_forecast fuer ihr Abwesenheitsfenster ueberschreiben.
# Getrennt vom gelernten CAR_PRESENCE_LOG_PATH, damit eine geplante (nicht tatsaechlich geloggte)
# Fahrt die Historie/das Lernmodell nicht verfaelscht.
PLANNED_CAR_TRIPS_PATH = "/data/planned_car_trips.json"
# Ab so vielen historischen FAHRTAGEN gilt die EV-Verbrauchsprognose als belastbar (consumption_basis
# "ok" -> Dashboard entfernt Hinweis + ~-Markierung). Darunter: "learning" (1..2 Fahrtage) bzw.
# "default" (0). NICHT mehr die Mindest-Sample-Zahl je (Wochentag, Stunde)-Bucket - dort genuegt
# jetzt eine einzige Beobachtung (siehe compute_car_presence_forecast).
CAR_PRESENCE_MIN_SAMPLES = 3
# Fallback-Prior fuer transition_rate(), wenn fuer (Wochentag, Stunde, aktueller Zustand) noch nicht
# genug Beobachtungen vorliegen (siehe CAR_PRESENCE_MIN_SAMPLES) - siehe Nutzer-Vorgabe: ohne
# abweichende starke Historie soll der Zustand einfach als bestehen bleibend angenommen werden
# ("eingesteckt jetzt" -> sehr wahrscheinlich auch naechste Stunde noch eingesteckt, und umgekehrt),
# statt (wie zuvor) auf die reine Randverteilung marginal_rate() zurueckzufallen - die ignoriert den
# aktuellen Zustand komplett und liess die Prognose z.B. trotz gerade laufender Ladung ueberraschend
# schnell auf "abwesend" kippen.
CAR_PRESENCE_PERSISTENCE_FALLBACK = 0.9
# Feste Sicherheits-Heuristik (siehe away_return_ceiling): eine normale Tages-Abwesenheit bleibt
# unangetastet (GRACE_HOURS), danach halbiert sich die zulässige Rückkehrwahrscheinlichkeit je
# weitere HALF_LIFE_HOURS - unabhängig davon, ob die gelernte Tabelle für so eine lange
# Abwesenheit überhaupt schon Beobachtungen hat (z.B. beim allerersten Urlaub).
CAR_PRESENCE_AWAY_GRACE_HOURS = 8
CAR_PRESENCE_AWAY_HALF_LIFE_HOURS = 24
CAR_PRESENCE_AWAY_CEILING_FLOOR = 0.02
# Begrenzter Einfluss des Akkustands auf die Einsteck-Wahrscheinlichkeit: bei leerem Akku maximal
# +15% relativ zur gelernten Rate - bewusst schwach, da eine niedrige Reichweite unterwegs genauso
# gut "fährt zum Schnelllader" bedeuten kann wie "fährt bald nach Hause".
CAR_PRESENCE_SOC_INFLUENCE = 0.15
# Feste Grenze (nicht gelernt) zwischen "steht nur" (Vampire Drain) und "fährt" - ein SOC-
# Rückgang pro Stunde unterhalb dieser Schwelle zählt als Standzeit, darüber als Fahrt. Der
# tatsächliche kWh-Verbrauchswert unterscheidet sich dadurch NICHT (ein kleiner Fahrt-Verbrauch
# sieht rechnerisch genauso aus wie Vampire Drain) - die Schwelle dient nur der Einfärbung.
CAR_VAMPIRE_DRAIN_THRESHOLD_PCT_PER_HOUR = 1.0
# Ein SOC-Delta wird nur einer einzelnen Stunde zugerechnet, wenn der vorherige Log-Eintrag nicht
# allzu lange zurückliegt - sonst würde z.B. ein mehrtägiger Addon-Ausfall faelschlich als ein
# einzelner Mega-Verbrauch in einer Stunde verbucht und würde die gelernten Durchschnittswerte
# verzerren.
CAR_PRESENCE_MAX_GAP_HOURS_FOR_DELTA = 2
PV_SURPLUS_ACTIONS_PATH = "/data/pv_surplus_actions.json"
PV_SURPLUS_ACTIONS_MAX_DAYS = 14
# Aktionen, die das Addon selbst aus dem Optimierungslauf berechnet (siehe
# recompute_actions_from_optimizer_run) - ersetzt den frueheren Bubble-Rundweg (input.csv -> Bubble
# -> Optimizer -> output.csv -> Bubble -> return_actions_to_addon): Bubble wird fuer Aktionen weder
# gelesen noch beschrieben, alles lebt nur noch lokal im Addon.
COMPUTED_ACTIONS_PATH = "/data/computed_actions.json"
# Startschwelle (Netzeinspeisung, kW - negativ = Einspeisung): strenger ohne Heimspeicher, da dort
# kein Puffer existiert, der einen kurzen Regel-Fehlschuss abfedern würde.
PV_SURPLUS_START_THRESHOLD_KW = -0.3
PV_SURPLUS_START_THRESHOLD_NO_BATTERY_KW = -1.5
# Laufende Erhöhen/Senken-Schwelle - bewusst näher an 0 als die Startschwelle (Hysterese), da wir
# hier "wird noch/nicht mehr eingespeist" unterscheiden, nicht "lohnt sich ein Start".
PV_SURPLUS_REGULATION_THRESHOLD_KW = -0.2
PV_SURPLUS_INCREASE_OVERSHOOT = 1.1
PV_SURPLUS_NO_BATTERY_INCREASE_SCALE = 0.9
PV_SURPLUS_DECREASE_RATIO = 0.05
PV_SURPLUS_NO_BATTERY_DECREASE_RATIO = 0.10
PV_SURPLUS_NO_BATTERY_MIN_DECREASE_KW = 0.3
PV_SURPLUS_BATTERY_STOP_SOC = 95
# Mindestabstand zwischen dem Ende einer Fallback-Session und dem Start der naechsten - ohne diese
# Sperre konnte eine Session, die z.B. wegen kurzzeitig gefallenem Heimspeicher-SOC beendet wurde,
# schon Sekunden spaeter durch den naechsten live-getriggerten Tick (siehe
# PV_SURPLUS_LIVE_UPDATE_THRESHOLD_KW) wieder neu gestartet werden, sobald ein einzelner
# Sensorwert kurz zurueckschwankt - das fuehrte zu mehreren Start/Stopp-Wechseln derselben Aktion
# innerhalb einer einzigen Minute. Echte, dauerhafte Zustandswechsel werden dadurch nicht
# verhindert, nur das Nachschwingen einzelner Messwerte in unmittelbarer Naehe einer Schwelle.
PV_SURPLUS_RESTART_COOLDOWN_MS = 5 * 60 * 1000
# Mindestabstand zwischen zwei automatischen Ziel-Anpassungen EINER laufenden Session - die
# Regelschleife wurde urspruenglich fuer den 5-Minuten-Cron ausgelegt, reagiert inzwischen aber
# zusaetzlich sofort auf jede Netz-Sensor-Aenderung (siehe PV_SURPLUS_LIVE_UPDATE_THRESHOLD_KW).
# Die Wallbox/das Auto braucht nach einer Zielaenderung selbst einige Sekunden bis Minuten, um die
# tatsaechlich bezogene Leistung anzuheben - bis dahin zeigt der Netz-Sensor weiterhin (faelschlich)
# denselben Ueberschuss wie vor der Anhebung. Ohne diese Sperre summierte sich das: jeder
# Live-Tick sah denselben, noch nicht abgebauten Ueberschuss und addierte erneut PV_SURPLUS_INCREASE_OVERSHOOT
# obendrauf, wodurch das Ziel innerhalb weniger Minuten bis zur Wallbox-Obergrenze hochschnellte,
# obwohl real gar keine so grosse PV-Spitze vorlag. Ergaenzend dazu (siehe unten,
# last_regulation_grid_kw) wird zusaetzlich verlangt, dass sich der Netz-Sensor seit der letzten
# Anpassung ueberhaupt spuerbar veraendert hat - reine Zeit ohne echte neue Messung rechtfertigt
# fuer sich genommen noch keinen weiteren Schritt.
PV_SURPLUS_REGULATION_MIN_INTERVAL_MS = 2 * 60 * 1000
# Batterie-Vorzeichen ist nicht herstellerunabhaengig standardisiert (siehe
# detect_battery_flow_sign_convention) - 7 Tage Historie reichen normalerweise fuer mehrere klare
# Lade-/Entladewechsel; unter BATTERY_SIGN_MIN_SAMPLES eindeutigen Stunden gilt die Erkennung als
# nicht belastbar (lieber "noch unbekannt" als eine Zufalls-Mehrheit aus 1-2 Stunden).
BATTERY_SIGN_DETECTION_DAYS = 7
BATTERY_SIGN_MIN_SAMPLES = 6
def _read_supervisor_token():
    """SUPERVISOR_TOKEN zuerst aus der Umgebung, sonst aus der s6-overlay-contenv-Datei - neuere
    Home-Assistant-Basis-Images exportieren die Supervisor-Variablen nicht mehr in die Umgebung des
    Startbefehls (run.sh laeuft ohne `with-contenv`), dann steht der Token nur noch als Datei da.
    Ohne diesen Fallback liefen alle HA-Core-API-Aufrufe mit 'Bearer None' auf 401."""
    v = os.getenv("SUPERVISOR_TOKEN")
    if v:
        return v
    try:
        with open("/run/s6/container_environment/SUPERVISOR_TOKEN", "r") as f:
            return f.read().strip() or None
    except OSError:
        return None


SUPERVISOR_TOKEN = _read_supervisor_token()
HASSIO_URI_RUNNING_ON_HAOS = "http://supervisor/core"
HASSIO_URI_RUNNING_REMOTE = "http://homeassistant.local:8123"
HEATING_TARGET_TEMP_SCRIPT_ID = "shyft_heizung_soll_temperatur"

def mask_secret(secret):
    if not secret or len(secret) < 10:
        return "not set"
    return f"{secret[:6]}***{secret[-4:]}"


def _safe_float(value, default=0.0):
    """Wie float(value), aber NaN/Infinity werden wie eine fehlende/ungueltige Zahl behandelt
    (Rueckgabe von default) statt sie durchzureichen. Der Optimierer kann fuer nicht konfigurierte
    Geraete/Groessen Artefaktwerte wie "NaN" oder "Inf" in output_csv schreiben (beobachtet z.B. bei
    SOC_EV ohne konfiguriertes Auto) - ein einzelner solcher Wert wuerde sonst, einmal in eine
    JSON-Antwort eingebettet (z.B. /dashboard/chart-data), die GESAMTE Antwort clientseitig
    unparsbar machen (Browser-JSON lehnt NaN/Infinity strikt ab, anders als Pythons json-Modul, das
    sie anstandslos - aber nicht standardkonform - ausgibt) - dann schlaegt nicht nur diese eine
    Kennzahl fehl, sondern das ganze Dashboard zeigt 'Diagrammdaten konnten nicht geladen werden'."""
    if value is None or value == "":
        return default
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(result) or math.isinf(result):
        return default
    return result


def extract_shyft_user_id(access_key):
    "The shyft_access_key is formatted as '<prefix>|<user_id>|<secret>'; the actions endpoint needs that user_id as a separate parameter"
    parts = (access_key or "").split("|")
    return parts[1] if len(parts) == 3 else ""


homeassistant_adapter = HomeAssistantAdapter(
    homeassistant_uri=HASSIO_URI_RUNNING_ON_HAOS,
    supervisor_token=SUPERVISOR_TOKEN)
shyft_adapter = ShyftAdapter()
sync_service = SyncService(homeassistant_adapter, shyft_adapter)
# lambda statt der Funktion direkt, da _read_current_config erst weiter unten in dieser Datei
# definiert wird - zum Zeitpunkt dieses Aufrufs zaehlt nur, dass der Name bis zum ersten
# tatsaechlichen Aufruf (beim ersten (Re-)Connect, lange nach dem Modul-Import) existiert.
live_entity_watcher = LiveEntityWatcher(homeassistant_adapter, lambda: _read_current_config())

# ============================================================================
# "Lokale Zeit" fuer Log-Zeitstempel, Tarif-Zeitfenster (HT/NT, §14a) und Tagesgrenzen (Verbrauchs-
# /Anwesenheitsprognose, Haushaltsstrom-Ersparnis) - NICHT ueber datetime.now()/.astimezone() ohne
# Argument, die verlassen sich auf die Systemzeitzone DES CONTAINERS. Die ist bei Home-Assistant-
# Add-ons nicht garantiert auf die tatsaechliche Nutzer-Zeitzone gesetzt (haeufig UTC) - das fuehrte
# real zu einer 2h-Verschiebung (UTC vs. CEST), sichtbar z.B. an Log-Zeitstempeln, die VOR dem
# eigentlichen (aus einer echten Unix-Epoche korrekt umgerechneten) Aktions-Startzeitpunkt zu liegen
# schienen (Nutzer-Beobachtung). Stattdessen wird die von Home Assistant selbst konfigurierte
# Zeitzone abgefragt (GET /api/config, Feld "time_zone") und 1x pro Prozesslaufzeit gecacht - die
# aendert sich praktisch nie, ein Neustart des Addons wuerde einen etwaigen Wechsel ohnehin aufholen.
_ha_timezone_cache = {"tz": None, "failed_at": 0}
# Bei einem Fehlschlag (z.B. HA-Verbindung beim Addon-Start noch nicht bereit) erst nach dieser
# Wartezeit erneut versuchen, statt bei JEDEM get_ha_timezone()-Aufruf einen neuen (bis zu 10s
# blockierenden) Request abzusetzen.
HA_TIMEZONE_RETRY_SECONDS = 300


def get_ha_timezone():
    "Von Home Assistant konfigurierte Zeitzone (siehe Modulkommentar oben) - Fallback UTC, falls die Abfrage fehlschlaegt oder noch nicht lange genug her ist (HA_TIMEZONE_RETRY_SECONDS)."
    if _ha_timezone_cache["tz"] is not None:
        return _ha_timezone_cache["tz"]
    if time.time() - _ha_timezone_cache["failed_at"] < HA_TIMEZONE_RETRY_SECONDS:
        return timezone.utc
    try:
        config = homeassistant_adapter.get_from_homeassistant("/api/config", timeout=10)
        tz_name = (config or {}).get("time_zone")
        _ha_timezone_cache["tz"] = ZoneInfo(tz_name) if tz_name else timezone.utc
        return _ha_timezone_cache["tz"]
    except Exception as e:
        print("[Shyft] Zeitzone konnte nicht von Home Assistant abgefragt werden, verwende UTC:", repr(e))
        _ha_timezone_cache["failed_at"] = time.time()
        return timezone.utc


def _local_now():
    "datetime.now() in der echten (von Home Assistant konfigurierten) lokalen Zeitzone - siehe Modulkommentar oben."
    return datetime.now(get_ha_timezone())


@app.after_request
def add_no_cache_headers(response):
    "Prevents the browser from serving a stale app.js/index.html after an addon update"
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


# Serve the static HTML, with the app.js cache-busting query param filled in
@app.route("/")
def index():
    with open(os.path.join("www", "index.html"), "r", encoding="utf-8") as file:
        html = file.read()
    html = html.replace("{{VERSION}}", VERSION)
    return Response(html, mimetype="text/html")

# Delivers data to bubble
@app.route("/trigger", methods=["POST"])
def triggerEndpoint():
    return sync_site_data()


# "notset" ist config.yaml's eigener Default fuer shyft_access_key (siehe options:) - kein
# gesonderter Demo-Account/-Key noetig, "kein echter Key hinterlegt" IST der Demo-Zustand.
UNSET_SHYFT_ACCESS_KEY = "notset"


def is_demo_mode():
    """True, solange kein echter shyft_access_key hinterlegt ist - das Addon ruft in diesem Zustand
    niemals Bubble auf (weder Sync, Fehlerreports noch Aktionen/Dashboard-Daten), siehe
    sync_site_data/sync_pv_history/sync_dashboard_chart_data. Die "echten" Sensorwerte fuer ein
    einzelnes Demo-Geraet (siehe DEMO_CAPABLE_SECTIONS) sind davon unabhaengig - die laufen ueber
    is_demo_sensor/get_demo_value in sync_service.py, auch nachdem ein echter Account existiert."""
    return not SHYFT_ACCESS_KEY or SHYFT_ACCESS_KEY == UNSET_SHYFT_ACCESS_KEY


def _has_received_optimization():
    "True, sobald mindestens ein echter Optimierungslauf von shyft-power empfangen wurde (Dashboard-Cache mit optimizer_run_id; die Demo-Daten haben keine)."
    if is_demo_mode():
        return False
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            return bool(json.load(f).get("optimizer_run_id"))
    except Exception:
        return False


@app.route("/power-sensor-signs", methods=["GET"])
def powerSensorSignsEndpoint():
    """Effektives Vorzeichen je Sensor der Wechselrichter-Felder Netz/Batterie, die MEHRERE Sensoren enthalten (siehe power_sensors):
    {feld: {entity_id: {"sign": 1|-1, "source": "manual"|"name"|"detected"|"default"}}}. Grundlage der Anzeige 'Automatisch: Entladen (-)'
    samt Umschalter im Frontend. Felder mit nur einem Sensor fehlen (dort gilt der Rohwert)."""
    config = _read_current_config()
    result = {}
    for key in power_sensors.SIGNED_POWER_KEYS:
        if not _is_multi_power_field(config, key):
            continue
        per_entity = {}
        for entity_id in power_sensors.field_entity_ids(config.get("sensorMappings"), key):
            try:
                friendly_name = homeassistant_adapter.load_entity_state(entity_id).friendly_name
            except Exception:
                friendly_name = None
            per_entity[entity_id] = {
                "sign": power_sensors.resolve_sign(config, key, entity_id, friendly_name),
                "source": power_sensors.sign_source(config, key, entity_id, friendly_name),
            }
        result[key] = per_entity
    return jsonify(result)


@app.route("/account-status", methods=["GET"])
def accountStatusEndpoint():
    """Tells the frontend whether the addon is still in demo mode (no real shyft_access_key
    hinterlegt, siehe is_demo_mode) - und ob dieser Schluessel ein test_-Praefix traegt (siehe
    DEV_ACCESS_KEY_PREFIX/shyft_adapter.development_mode). Letzteres steuert aktuell nur die
    Sichtbarkeit des Analyse-Tabs (siehe app.js) - eine bewusst einfache, nicht-live Moeglichkeit,
    das Feature vorab auf einer eigenen Test-HA-Instanz zu pruefen, waehrend die Datenerfassung
    selbst (energy_archive) unabhaengig davon fuer alle Nutzer laeuft.
    isTestBuild (BUILD_BRANCH == "test", siehe load_build_branch) treibt zusaetzlich den schraegen
    "TESTUMGEBUNG"-Hinweis im Dashboard - komplett unabhaengig von isTestEnvironment: eins sagt, von
    welchem Git-Branch dieses Add-on gebaut wurde, das andere, ob es gerade gegen die Test- oder die
    Live-Umgebung von shyft-power spricht. Beide Kombinationen sind moeglich und sollen es auch
    bleiben (z.B. ein main-Build testweise mit einem test_-Schluessel)."""
    return jsonify({"isDemo": is_demo_mode(), "isTestEnvironment": shyft_adapter.development_mode,
                    "isTestBuild": BUILD_BRANCH == "test", "version": VERSION,
                    "hasOptimization": _has_received_optimization()})


ADDON_UPDATE_STATUS_CACHE_SECONDS = 300
_addon_update_status_cache = {"at": 0.0, "value": {"show": False}}


def compute_addon_update_status(info_data):
    """Update-Hinweis fuers Dashboard aus der Supervisor-Antwort /addons/self/info (data-Teil): nur wenn ein Update
    verfuegbar ist UND Auto-Update ausdruecklich AUS ist (auto_update is False) - bei aktivem Auto-Update, fehlendem
    Feld oder unklarer Antwort gibt es bewusst keinen Hinweis."""
    info_data = info_data or {}
    show = info_data.get("update_available") is True and info_data.get("auto_update") is False
    return {
        "show": show,
        "installed": info_data.get("version"),
        "latest": info_data.get("version_latest"),
        "slug": info_data.get("slug"),
    }


@app.route("/addon-update-status", methods=["GET"])
def addonUpdateStatusEndpoint():
    "Zeigt das Dashboard einen 'neue Version verfuegbar'-Hinweis? Siehe compute_addon_update_status; auch im Demo-Modus. Kurz gecacht (der Supervisor selbst aktualisiert seine Repository-Infos nur alle paar Stunden)."
    now = time.time()
    if now - _addon_update_status_cache["at"] < ADDON_UPDATE_STATUS_CACHE_SECONDS:
        return jsonify(_addon_update_status_cache["value"])
    try:
        info = homeassistant_adapter.get_from_supervisor("/addons/self/info")
        value = compute_addon_update_status((info or {}).get("data"))
    except Exception as e:
        print("[Shyft] Update-Status des Add-ons nicht abrufbar:", repr(e))
        value = {"show": False}
    _addon_update_status_cache["at"] = now
    _addon_update_status_cache["value"] = value
    return jsonify(value)


@app.route("/assistant/status", methods=["GET"])
def assistantStatusEndpoint():
    """Hilfe-Assistent (KI-Chat): ist in Home Assistant eine KI (ai_task-Entitaet, z.B. Google Gemini)
    eingerichtet? Das Frontend waehlt danach den Platzhaltertext. supportAvailable: der Log-Versand an den shyft-Service
    (Support-Formular) wird nur angeboten, wenn ein echter shyft-power-Account existiert (nicht im Demomodus)."""
    support_available = not is_demo_mode()
    try:
        states = homeassistant_adapter.get_from_homeassistant("/api/states", timeout=15)
        return jsonify({"enabled": True, "aiAvailable": assistant.find_ai_task_entity(states) is not None,
                        "supportAvailable": support_available})
    except Exception as e:
        print("[Shyft] Hilfe-Assistent: Status konnte nicht ermittelt werden:", repr(e))
        return jsonify({"enabled": True, "aiAvailable": False, "supportAvailable": support_available})


def _assistant_log_excerpt():
    """Fehler-/Warnzeilen der letzten Add-on-Log-Zeilen fuer den Hilfe-Assistenten (siehe
    assistant.extract_error_lines) - Zugangsdaten (Supervisor-Token, shyft_access_key samt Teilen)
    werden vorher geschwaerzt. None, wenn das Log nicht abrufbar ist (die KI erfaehrt das im Prompt);
    ein Fehler hier darf die Anfrage nie scheitern lassen."""
    try:
        log_text = homeassistant_adapter.get_addon_log_text(assistant.MAX_LOG_SOURCE_LINES)
        secrets = [homeassistant_adapter._token(), shyft_adapter.bubble_token, globals().get("SHYFT_ACCESS_KEY")]
        return assistant.extract_error_lines(log_text, secrets)
    except Exception as e:
        print("[Shyft] Hilfe-Assistent: Add-on-Log konnte nicht gelesen werden:", repr(e))
        return None


@app.route("/assistant/ask", methods=["POST"])
def assistantAskEndpoint():
    """Beantwortet eine Nutzerfrage ueber Home Assistants ai_task.generate_data. Body: {question,
    history: [{question, answer}], uiHelp}. Der Prompt enthaelt Wissensbasis, Konfiguration, aktive
    Probleme und Sensorwerte (siehe assistant.build_prompt) - der Nutzer wird im Frontend darauf hingewiesen."""
    body = request.get_json(force=True, silent=True) or {}
    question = (body.get("question") or "").strip()
    if not question:
        return jsonify({"status": "error", "message": "Bitte gib eine Frage ein."}), 400
    try:
        states = homeassistant_adapter.get_from_homeassistant("/api/states", timeout=15)
        ai_entity = assistant.find_ai_task_entity(states)
        if ai_entity is None:
            return jsonify({"status": "error", "message": "In Home Assistant ist keine KI eingerichtet."}), 400
        prompt = assistant.build_prompt(
            question, body.get("history"), body.get("uiHelp"), _read_current_config(),
            problem_registry.active_problems(), states, _assistant_log_excerpt(),
            support_offered=bool(body.get("supportOffered")))
        response = homeassistant_adapter.call_service_with_response(
            "ai_task", "generate_data",
            {"task_name": "shyft_hilfe", "instructions": prompt, "entity_id": ai_entity})
        answer = assistant.extract_answer(response)
        if answer is None:
            return jsonify({"status": "error", "message": "Die KI hat keine Antwort geliefert."}), 502
        return jsonify({"status": "success", "answer": answer})
    except Exception as e:
        print("[Shyft] Hilfe-Assistent: Anfrage fehlgeschlagen:", repr(e))
        return jsonify({"status": "error", "message": f"Die Anfrage an die KI ist fehlgeschlagen: {e}"}), 502


# --- Hilfe-Assistent: Support-Anfrage (Log an shyft-power) ---------------------------------------
# Ablauf (siehe www/assistant.js): Der Klick auf "Logging starten" im Support-Formular (/assistant/support/send, mit
# Pflicht-Beschreibung) schaltet fuer SUPPORT_LOGGING_MINUTES Minuten das ausfuehrliche Logging ein (unabhaengig von der
# Add-on-Option detailed_logging, danach wieder auf deren Wert), damit der Nutzer das Problem nachstellen kann, und
# stellt die Anfrage ein: nach Ablauf des Logging-Fensters holt der Server das Log der letzten SUPPORT_LOG_MINUTES
# Minuten, schwaerzt Zugangsdaten und sendet es (Struktur siehe assistant.build_support_payload) an den Bubble-Workflow
# ha_addon_error_logging. Der Fortschritt steht unter /assistant/support/status. Alles nur im Speicher: ein
# Add-on-Neustart bricht einen wartenden Versand ab.
SUPPORT_LOGGING_MINUTES = 5
SUPPORT_SEND_DELAY_AFTER_WINDOW_SECONDS = 3  # letzte Logzeilen noch beim Supervisor ankommen lassen
SUPPORT_MIN_SECONDS_BETWEEN_SENDS = 60
_support_lock = threading.Lock()
_support_logging_until = 0.0
_support_job = {"state": "idle", "message": "", "sendAt": None, "finishedAt": 0.0}


def _set_runtime_detailed_logging(enabled):
    shyft_adapter.detailed_logging = enabled
    homeassistant_adapter.detailed_logging = enabled


def _end_support_logging_window(expected_until):
    "Timer-Ziel: schaltet das ausfuehrliche Logging wieder auf den Wert der Add-on-Option zurueck - nur, wenn das Fenster nicht inzwischen neu gestartet wurde."
    global _support_logging_until
    with _support_lock:
        if _support_logging_until != expected_until:
            return
        _set_runtime_detailed_logging(DETAILED_LOGGING)
        _support_logging_until = 0.0
    print("[Shyft] Support-Anfrage: temporäres ausführliches Logging beendet.")


def _start_support_logging_window(now):
    "Startet ein frisches Logging-Fenster ab jetzt (ein laufendes wird ersetzt). Aufruf nur mit _support_lock."
    global _support_logging_until
    _support_logging_until = now + SUPPORT_LOGGING_MINUTES * 60
    _set_runtime_detailed_logging(True)
    timer = threading.Timer(SUPPORT_LOGGING_MINUTES * 60, _end_support_logging_window, args=(_support_logging_until,))
    timer.daemon = True
    timer.start()
    print(f"[Shyft] Support-Anfrage: ausführliches Logging für {SUPPORT_LOGGING_MINUTES} Minuten aktiviert.")


def _support_set_job(**fields):
    with _support_lock:
        _support_job.update(fields)


def _support_send_worker(summary, email):
    _support_set_job(state="sending", message="Das Log wird gesendet ...", sendAt=None)
    try:
        log_text = homeassistant_adapter.get_addon_log_text(assistant.SUPPORT_LOG_SOURCE_LINES, timeout=60)
        secrets = [homeassistant_adapter._token(), shyft_adapter.bubble_token, globals().get("SHYFT_ACCESS_KEY")]
        recent_log, info = assistant.select_recent_log(log_text, secrets=secrets)
        user_id = extract_shyft_user_id(shyft_adapter.bubble_token)
        payload = assistant.build_support_payload(user_id, summary, email, VERSION, recent_log)
        shyft_adapter.send_support_request(payload)
        print(f"[Shyft] Support-Anfrage gesendet ({info['lines']} Logzeilen, {len(recent_log.encode('utf-8'))} Bytes, {info['dropped']} ausgelassen).")
        _support_set_job(state="done", message="Gesendet. Danke - das Shyft-Team schaut sich das an.", finishedAt=time.time())
    except Exception as e:
        print("[Shyft] Support-Anfrage fehlgeschlagen:", repr(e))
        _support_set_job(state="error", message=f"Das Senden ist fehlgeschlagen: {e}", finishedAt=time.time())


@app.route("/assistant/support/send", methods=["POST"])
def assistantSupportSend():
    """Startet das Logging-Fenster und stellt die Support-Anfrage ein. Body: {summary, email?}. Gesendet wird immer
    nach Ablauf des Fensters (SUPPORT_LOGGING_MINUTES Minuten). Antwort: {status, state=waiting, sendAtMs, loggingUntilMs}."""
    body = request.get_json(force=True, silent=True) or {}
    summary, email, error = assistant.normalize_support_input(body.get("summary"), body.get("email"))
    if error:
        return jsonify({"status": "error", "message": error}), 400
    if is_demo_mode() or not extract_shyft_user_id(shyft_adapter.bubble_token):
        return jsonify({"status": "error", "message": "Ohne shyft-power-Konto (Demomodus) kann keine Anfrage gesendet werden. Schreibe uns bitte an info@shyft-power.com."}), 400
    with _support_lock:
        now = time.time()
        if _support_job["state"] in ("waiting", "sending"):
            return jsonify({"status": "error", "message": "Es läuft bereits eine Anfrage."}), 409
        if _support_job["state"] == "done" and now - _support_job["finishedAt"] < SUPPORT_MIN_SECONDS_BETWEEN_SENDS:
            return jsonify({"status": "error", "message": "Die Anfrage wurde gerade erst gesendet."}), 429
        _start_support_logging_window(now)
        delay = SUPPORT_LOGGING_MINUTES * 60 + SUPPORT_SEND_DELAY_AFTER_WINDOW_SECONDS
        send_at = now + delay
        _support_job.update({"state": "waiting", "message": "Wird nach Ablauf des Logging-Zeitraums gesendet.", "sendAt": send_at})
        until = _support_logging_until
    timer = threading.Timer(delay, _support_send_worker, args=(summary, email))
    timer.daemon = True
    timer.start()
    return jsonify({"status": "success", "state": "waiting", "sendAtMs": int(send_at * 1000),
                    "loggingUntilMs": int(until * 1000)})


@app.route("/assistant/support/status", methods=["GET"])
def assistantSupportStatus():
    "Stand der Support-Anfrage: {state: idle|waiting|sending|done|error, message, sendAtMs, loggingUntilMs}."
    with _support_lock:
        job = dict(_support_job)
        until = _support_logging_until
    return jsonify({"state": job["state"], "message": job["message"],
                    "sendAtMs": int(job["sendAt"] * 1000) if job["sendAt"] else None,
                    "loggingUntilMs": int(until * 1000) if until > time.time() else None})


@app.route("/analysis/summary", methods=["GET"])
def readAnalysisSummary():
    "Aggregierte Verbrauchs-/Kosten-/Ersparnis-Werte plus PV-Prognose vs. Ist (pv_*-Felder, siehe _pv_accuracy_entry) fuer den Analyse-Tab, siehe energy_archive.query_summary. Query-Parameter: granularity (hourly/daily/weekly/monthly/yearly, Default daily), optional from/to (siehe energy_archive.hour_key-Format)."
    granularity = request.args.get("granularity", "daily")
    try:
        record_pv_forecast_accuracy()  # gerade abgeschlossene PV-Stunden sofort mitnehmen, nicht erst beim naechsten Stunden-Job
    except Exception as e:
        print("[Shyft] Analyse: PV-Prognose-Aufzeichnung fehlgeschlagen:", repr(e))
    try:
        rows = energy_archive.query_summary(granularity, request.args.get("from"), request.args.get("to"))
        pv_by_period = energy_archive.query_pv_summary(granularity, request.args.get("from"), request.args.get("to"))
        fossil_by_period = energy_archive.query_fossil_savings_summary(granularity, request.args.get("from"), request.args.get("to"))
        for row in rows:
            row["fossil_savings_eur"] = fossil_by_period.get(row["period"])
            pv = pv_by_period.get(row["period"])
            row.update(_pv_accuracy_entry(pv["forecast_kwh"], pv["actual_kwh"]) if pv else
                       {"pv_forecast_kwh": None, "pv_actual_kwh": None, "pv_error_kwh": None, "pv_error_pct": None})
        return jsonify({"status": "success", "granularity": granularity, "rows": rows})
    except Exception as e:
        print("[Shyft] Analyse: Zusammenfassung konnte nicht geladen werden:", repr(e))
        return jsonify({"status": "error", "message": str(e)})


# Fossil-Vergleich: Preise (E10/Gas) kommen aus dem Shyft-Admin-Objekt (Bubble: E10 woechentlich, Gas monatlich, siehe fossil_prices_get), das
# Addon holt sie hoechstens einmal pro Woche (beim Start sofort); schlaegt der Abruf fehl, wird nach FOSSIL_PRICES_RETRY_SECONDS erneut versucht.
FOSSIL_PRICES_CACHE_SECONDS = 7 * 24 * 3600
FOSSIL_PRICES_RETRY_SECONDS = 3600
_fossil_prices_cache = {"at": 0.0, "ok": False, "data": None}
_fossil_lock = threading.Lock()


def _fossil_prices():
    "Zuletzt bekannte Preise (bei Abruffehler bleibt der alte Stand erhalten), None ohne jeden Stand oder im Demomodus (kein Zugangsschluessel)."
    if is_demo_mode():
        return None
    with _fossil_lock:
        max_age = FOSSIL_PRICES_CACHE_SECONDS if _fossil_prices_cache["ok"] else FOSSIL_PRICES_RETRY_SECONDS
        if time.time() - _fossil_prices_cache["at"] >= max_age:
            _fossil_prices_cache["at"] = time.time()
            try:
                parsed = fossil_comparison.parse_fossil_prices_response(shyft_adapter.get_fossil_prices())
                if parsed:
                    _fossil_prices_cache["data"] = parsed
                    _fossil_prices_cache["ok"] = True
            except Exception as e:
                print("[Shyft] Fossil-Vergleich: Preise konnten nicht geladen werden:", repr(e))
        return _fossil_prices_cache["data"]


def _device_energy_of_row(row, next_row, t_out, heating_rod=False):
    """(elektr. Waermepumpe kWh, thermische Waerme kWh, Auto kWh) einer Optimierer-Stunde (kW ueber eine Stunde = kWh). COP wie im Julia-Modell
    (run_SHEMS.jl): Heizen = die exportierte Spalte 'COP' dieser Stunde; Warmwasser = 5,5 - (mittlere Speichertemperatur T_HW[h]/T_HW[h+1] -
    Aussentemperatur) / 20, mindestens 0,5; Heizstab (Warmwasser) COP 1."""
    hp_fh = max(0.0, _safe_float(row.get("HP_FH")))
    hp_hw = max(0.0, _safe_float(row.get("HP_HW")))
    if row.get("COP") not in (None, ""):
        cop_fh = max(fossil_comparison.COP_MIN, _safe_float(row.get("COP")))
    else:
        cop_fh = fossil_comparison.hp_cop(fossil_comparison.FLOOR_HEATING_FLOW_TEMP_C, t_out)
    if heating_rod:
        cop_hw = 1.0
    else:
        t_hw = _safe_float(row.get("T_HW")) or fossil_comparison.DHW_DEFAULT_TANK_TEMP_C
        t_hw_next = _safe_float(next_row.get("T_HW")) if next_row is not None and next_row.get("T_HW") not in (None, "") else t_hw
        cop_hw = fossil_comparison.hp_cop((t_hw + t_hw_next) / 2.0, t_out)
    return hp_fh + hp_hw, hp_fh * cop_fh + hp_hw * cop_hw, max(0.0, _safe_float(row.get("EV_sum")))


def _compute_fossil_summary(output_rows, temperature, plan_idx, past_usage_kwh, avg_price_eur_kwh, config):
    """Ersparnis vs. fossiler Haushalt fuer vergangene Stunden (nur Verbrauch bekannt: past_usage_kwh) plus die Plan-Stunden plan_idx
    (Indizes in output_rows). Plan-Stunden: Waermepumpe/Auto direkt aus dem Optimierer-Ergebnis. Vergangene Stunden: der Optimierer-Anteil
    von Waermepumpe/Auto am Gesamtverbrauch (X_sum, ueber den GANZEN Lauf) wird als Quote auf den gemessenen Ist-Verbrauch angewendet.
    None ohne Preise/Verbrauch (Kachel bleibt dann ausgeblendet)."""
    if is_demo_mode():
        return fossil_comparison.demo_result()
    prices = _fossil_prices()
    if not prices or avg_price_eur_kwh is None:
        return None
    rod = heating_rod_active(config)
    totals = [(_safe_float(r.get("X_sum")),) + _device_energy_of_row(r, output_rows[i + 1] if i + 1 < len(output_rows) else None,
                                                                     temperature[i] if i < len(temperature) else 10.0, rod)
              for i, r in enumerate(output_rows)]
    x_all = sum(t[0] for t in totals)
    hp_all, heat_all, ev_all = sum(t[1] for t in totals), sum(t[2] for t in totals), sum(t[3] for t in totals)
    hp_el = heat = ev = 0.0
    if x_all > EINSATZPLAN_ZERO_THRESHOLD and past_usage_kwh:
        hp_el = hp_all / x_all * past_usage_kwh
        heat = (heat_all / x_all) * past_usage_kwh
        ev = ev_all / x_all * past_usage_kwh
    for i in plan_idx:
        t = totals[i]
        hp_el, heat, ev = hp_el + t[1], heat + t[2], ev + t[3]
    kwh_per_100 = float(config.get("carConsumptionKwhPer100km") or EV_DEFAULT_KWH_PER_100KM)
    result = fossil_comparison.compute_fossil_savings(hp_el, heat, ev, avg_price_eur_kwh, prices["e10_eur_per_l"], prices["gas_ct_per_kwh"], kwh_per_100)
    if result is not None:
        result.update({"e10_eur_per_l": prices["e10_eur_per_l"], "gas_ct_per_kwh": prices["gas_ct_per_kwh"],
                       "avg_power_price_eur_kwh": round(avg_price_eur_kwh, 4),
                       "prices_updated": {"e10": prices["e10_updated"], "gas": prices["gas_updated"]}})
    return result


@app.route("/analysis/day-actions", methods=["GET"])
def readAnalysisDayActions():
    "Kompakte Liste erfolgreich ausgefuehrter Aktionen fuer einen Kalendertag (Detail-Aufklapp im Analyse-Tab), siehe energy_archive.query_day_actions. Pflicht-Query-Parameter: date=YYYY-MM-DD."
    date_str = request.args.get("date", "")
    try:
        return jsonify({"status": "success", "actions": energy_archive.query_day_actions(date_str)})
    except ValueError:
        return jsonify({"status": "error", "message": "Ungültiges Datum, erwartet wird YYYY-MM-DD."})
    except Exception as e:
        print("[Shyft] Analyse: Tages-Aktionen konnten nicht geladen werden:", repr(e))
        return jsonify({"status": "error", "message": str(e)})



# Unter dieser Prognose (kWh je Zeitraum, bei Stunden gleich kW) ist eine Abweichung nicht aussagekraeftig (Daemmerung,
# Nacht: 0,01 kW Prognose gegen 0,05 kW Ist waeren +400 %) - dort zeigt der Analyse-Tab statt der Abweichung ein "-".
PV_ACCURACY_MIN_FORECAST_FOR_DEVIATION_KWH = 0.5


def _pv_accuracy_entry(forecast_kwh, actual_kwh):
    """PV-Prognose vs. Ist je Zeitraum fuer die Analyse-Tabelle. Abweichung = Ist - Prognose (positiv: mehr erzeugt als
    vorhergesagt), in % bezogen auf die Prognose; die Summe addiert die stuendlichen Abweichungen MIT Vorzeichen (zu viel
    und zu wenig gleichen sich aus), ist also zugleich Ist-Summe minus Prognose-Summe. Unter
    PV_ACCURACY_MIN_FORECAST_FOR_DEVIATION_KWH Prognose gibt es keine Abweichung (None)."""
    entry = {"pv_forecast_kwh": round(forecast_kwh, 3), "pv_actual_kwh": round(actual_kwh, 3), "pv_error_kwh": None, "pv_error_pct": None}
    if forecast_kwh >= PV_ACCURACY_MIN_FORECAST_FOR_DEVIATION_KWH:
        error_kwh = actual_kwh - forecast_kwh
        entry["pv_error_kwh"] = round(error_kwh, 3)
        entry["pv_error_pct"] = round(error_kwh / forecast_kwh * 100, 1)
    return entry


def _persist_shyft_access_key(new_access_key):
    """Writes shyft_access_key into this addon's own Supervisor-managed options
    (POST /addons/self/options) so it survives restarts and shows correctly in HA's Configuration
    tab for this addon - the addon can't just write /data/options.json itself and expect it to
    stick, Supervisor owns that file and would overwrite it again from its own state. Also updates
    the in-memory value right away (SHYFT_ACCESS_KEY, shyft_adapter.set_access_key) so a restart
    isn't needed before the new key takes effect.

    Ein einmal hinterlegter echter Schluessel darf niemals vom Addon selbst wieder geloescht/
    ueberschrieben werden - dies ist die EINZIGE Stelle im gesamten Code, die shyft_access_key
    schreibt (siehe maybe_create_real_account, ihr einziger Aufrufer), deshalb hier defensiv
    verhindern, dass sie je mit einem leeren/Platzhalter-Wert aufgerufen wird."""
    if not new_access_key or new_access_key == UNSET_SHYFT_ACCESS_KEY:
        print("[Shyft] _persist_shyft_access_key mit leerem/Platzhalter-Wert aufgerufen - ignoriert, ein bestehender Schluessel wird nie geloescht.")
        return
    global SHYFT_ACCESS_KEY
    # Supervisor ERSETZT bei POST /addons/self/options den kompletten "options"-Wert, statt ihn
    # zu mergen - fehlt hier ein in config.yaml als Pflichtfeld deklariertes Feld (detailed_logging),
    # lehnt Supervisor den ganzen Aufruf mit "Missing option 'detailed_logging'" ab und der neue
    # Zugangsschluessel geht verloren (live beobachtet: Konto wurde in Bubble angelegt, Schluessel
    # blieb aber auf "notset"). Deshalb immer alle aktuell bekannten Optionen mitschicken.
    homeassistant_adapter.post_to_supervisor("/addons/self/options", {"options": {"shyft_access_key": new_access_key, "detailed_logging": DETAILED_LOGGING}})
    SHYFT_ACCESS_KEY = new_access_key
    shyft_adapter.set_access_key(new_access_key)



# Sections, die (statt einer echten HA-Integration) ein synthetisches "Demo"-Geraet anbieten - siehe
# DEMO_INTEGRATION_ID, buildIntegrationPicker/INTEGRATION_SECTIONS in www/app.js, DEMO_SECTION_SENSORS
# in sync_service.py. "Sonstiger Verbraucher" und "Raumtemperatur" bewusst nicht dabei (Letztere hat
# schon ihren eigenen Auto-Simulations-Fallback ohne Sensor).
DEMO_CAPABLE_SECTIONS = ["wechselrichter", "batterie", "heizstab", "waermepumpe", "auto", "wallbox"]
DEMO_INTEGRATION_ID = "demo"


def _is_real_device(mapping):
    "True wenn mapping (ein integrationMappings[section]-Wert) auf eine echte HA-Integration zeigt - also nicht leer und nicht nur der synthetische Demo-Eintrag."
    return bool(mapping) and mapping != [DEMO_INTEGRATION_ID]


# Mindestabstand zwischen zwei create_user_addon-Versuchen. Jeder Aufruf legt in Bubble sofort einen
# neuen User an - auch wenn das Add-on die Antwort danach nicht verwerten kann. Ohne Sperre erzeugte ein
# Fehler in der Antwort (31.10.2026: kein Token in der Live-Antwort) bei jedem Speichern einen weiteren
# Account (48 in 30 Minuten).
ACCOUNT_CREATION_RETRY_SECONDS = 5 * 60
_account_creation_lock = threading.Lock()


def _extract_account_token(result):
    """Zugangstoken aus der create_user_addon-Antwort. Bubble verschachtelt die Werte unter "response";
    der Schluessel heisst je nach Workflow-Stand "token" oder "access_key". Fallback auf die oberste Ebene."""
    payload = result.get("response") if isinstance(result.get("response"), dict) else result
    for source in (payload, result):
        for key in ("token", "access_key"):
            value = source.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def maybe_create_real_account(ready_key):
    """Legt einmalig einen echten shyft-power-Account an (create_user_addon), sobald im Demomodus ein
    STEUERBARES echtes Geraet erfolgreich getestet wurde. Aufgerufen aus _record_action_test_result
    nach einem bestandenen Test (ready_key, siehe _READY_KEY_TO_LABEL_SECTION). Reine Sensor-Geraete
    (Wechselrichter/PV) und Demo-Geraete loesen nichts aus. Bubble erzeugt E-Mail/Passwort selbst.

    create_user_addon darf im Lebenszyklus des Addons nur EINMAL erfolgreich aufgerufen werden: jeder
    Aufruf legt einen neuen Bubble-User an. Deshalb
      - der dauerhafte Merker shyftAccountCreated in der addon-eigenen Config (bleibt auch dann, wenn der
        Supervisor-Wert shyft_access_key verloren geht),
      - hoechstens ein Versuch pro ACCOUNT_CREATION_RETRY_SECONDS (shyftAccountCreateAttemptAt wird VOR
        dem Aufruf geschrieben - auch ein abgebrochener Versuch zaehlt),
      - ein Lock gegen zwei gleichzeitige Tests."""
    if not is_demo_mode():
        return
    label_section = _READY_KEY_TO_LABEL_SECTION.get(ready_key)
    if not label_section:
        return
    with _account_creation_lock:
        config = _read_current_config()
        if config.get("shyftAccountCreated"):
            return
        if not _is_real_device(config.get("integrationMappings", {}).get(label_section[1], [])):
            return
        last_attempt = config.get("shyftAccountCreateAttemptAt") or 0
        if time.time() - last_attempt < ACCOUNT_CREATION_RETRY_SECONDS:
            print("[Shyft] Konto-Erstellung kuerzlich versucht - naechster Versuch fruehestens in "
                  f"{int((ACCOUNT_CREATION_RETRY_SECONDS - (time.time() - last_attempt)) / 60) + 1} Min.")
            return
        config["shyftAccountCreateAttemptAt"] = time.time()
        _write_current_config(config)

        # Vom test-Branch gebautes Add-on (siehe BUILD_BRANCH): Konto in der Bubble-Testversion anlegen und den
        # Schluessel mit DEV_ACCESS_KEY_PREFIX ("test_") speichern (siehe ShyftAdapter.set_access_key).
        use_test_environment = BUILD_BRANCH == "test"
        print(f"[Shyft] Erstes steuerbares Geraet erfolgreich getestet ({label_section[0]}) - lege shyft-power-Konto an.")
        try:
            result = shyft_adapter.create_user(test_environment=use_test_environment)
        except Exception as e:
            print("[Shyft] Automatische Konto-Erstellung fehlgeschlagen:", repr(e))
            return
        new_access_key = _extract_account_token(result if isinstance(result, dict) else {})
        if not new_access_key:
            print("[Shyft] create_user_addon lieferte keinen Token - Add-on bleibt im Demomodus:", result)
            return
        if use_test_environment and not new_access_key.startswith(DEV_ACCESS_KEY_PREFIX):
            new_access_key = DEV_ACCESS_KEY_PREFIX + new_access_key
        try:
            _persist_shyft_access_key(new_access_key)
            config = _read_current_config()
            config["shyftAccountCreated"] = True
            _write_current_config(config)
            print("[Shyft] Echter Account automatisch angelegt, Zugangstoken uebernommen.")
        except Exception as e:
            print("[Shyft] Zugangstoken nach automatischer Konto-Erstellung konnte nicht gespeichert werden:", repr(e))
            return
    try:
        # Erster echter Wetter-Abruf genau in dem Moment, in dem der Demomodus verlassen wird - nicht
        # erst auf den naechsten 3h-Cron-Tick warten (siehe fetch_weather_forecast_periodically):
        # der baldige erste echte update_site_addon-Sync braucht fuer sein "PV Prediction"/
        # "Temperature"-Feld (siehe pv_forecast.compute_site_weather_fields) bereits einen gefuellten
        # Wetter-Cache, sonst ginge er mit veralteten/leeren Werten raus.
        fetch_weather_forecast()
    except Exception as e:
        print("[Shyft] Erster Wetter-Abruf nach Verlassen des Demomodus fehlgeschlagen:", repr(e))
    # Erste echte Uebertragung an shyft-power sofort, nicht erst beim naechsten stuendlichen Lauf -
    # damit das Dashboard nach dem Verlassen des Demomodus gleich echte Optimierungsdaten bekommt.
    threading.Thread(target=sync_site_data, daemon=True).start()

# Zeitpunkt (UTC) des letzten update_site_addon-Sends - fuer die "Neue Optimierung laeuft..."-Anzeige
# im Dashboard (siehe _optimizer_result_pending / readDashboardChartData). Nur In-Memory: nach einem
# Addon-Neustart ist eine evtl. laufende Optimierung ohnehin nicht mehr sinnvoll anzeigbar.
_last_site_data_submit = {"at": None}


# ============================================================================
# Stromtarif -> stuendlicher Einkaufspreis (EUR/kWh) fuer die optimizer-input.csv. Vier Modi
# (electricityTariffMode, siehe Konfigurationsseite "Strom"):
#   - "fixed":            ein fester Arbeitspreis (electricityFixedCent) fuer jede Stunde
#   - "ht_nt":            Hoch-/Niedertarif - electricityHtCent in den electricityHtWindows-
#                         Zeitfenstern (Wochentag + Stundenfenster, LOKALE Zeit), sonst electricityNtCent
#   - "fixed_variable":   Fester Preis + Modul 3 - electricityFixedCent gilt im Standardtarif, in den HT-/NT-Zeitfenstern
#                         (wie bei "dynamic_variable") kommt die Differenz der Netzentgelte dazu:
#                         electricityModul3HtCent bzw. ...NtCent minus electricityModul3StandardCent
#   - "dynamic":          EPEX-Day-Ahead-Boersenpreis (Energy-Charts-API, brutto) + fester Aufschlag
#                         (electricityDynamicSurchargeCent) - deckt Netzentgelt/Abgaben/Steuer/Marge
#                         zusammen als ein Wert ab ("Dynamischer Tarif + fixe Netzentgelte")
#   - "dynamic_variable": §14a-Modul-3 ("Dynamischer Tarif + variable Netzentgelte") - EPEX-
#                         Boersenpreis + zeitvariables Netzentgelt (deckt ebenfalls Abgaben/Steuer/
#                         Marge mit ab): in den per electricityNetzentgeltQuarters gewaehlten
#                         Kalenderquartalen (1=Jan-Mrz, 2=Apr-Jun, 3=Jul-Sep, 4=Okt-Dez, LOKALE Zeit)
#                         gilt in den electricityNetzentgeltWindows-Zeitfenstern mit tariff "ht"
#                         (fehlt tariff: aeltere Eintraege, gelten als "ht") electricityNetzentgeltHtCent,
#                         in denen mit tariff "nt" electricityNetzentgeltNtCent, in allen uebrigen
#                         Stunden (und ausserhalb der gewaehlten Quartale durchgehend)
#                         electricityNetzentgeltStandardCent; ueberlappen sich HT- und NT-Fenster, gewinnt HT
# Ergebnis geht als NEUES Feld "p_buy_addon" (";"-joined) in liveValues - der bestehende
# staticConfig-Wert "Electricity Price Buy" bleibt unangetastet, bis der Server umgestellt ist.
# ============================================================================

# Boersenpreise: Energy-Charts (Fraunhofer ISE, Daten der Bundesnetzagentur | SMARD.de, CC BY 4.0) liefern den EPEX-Day-Ahead-Preis seit der
# Umstellung des Marktes in VIERTELSTUNDEN-Aufloesung (netto, EUR/MWh). Der Optimierer rechnet weiter stuendlich: der Stundenpreis ist der
# Durchschnitt der vier Viertelstundenpreise (_quarters_to_hourly). Die Quelle wird im Dashboard unten genannt (SPOT_PRICE_SOURCE_TEXT).
ENERGY_CHARTS_URL = "https://api.energy-charts.info/price"
ENERGY_CHARTS_BIDDING_ZONE = "DE-LU"
SPOT_PRICE_SOURCE_TEXT = "Börsenpreise: Energy-Charts (Fraunhofer ISE), Datenquelle Bundesnetzagentur | SMARD.de, CC BY 4.0"
SPOT_CACHE_PATH = "/data/energy_charts_cache.json"
SPOT_CACHE_TTL_SECONDS = 1800  # halbstuendlich frisch holen reicht (Day-Ahead aendert sich nur 1x/Tag)
QUARTER_MS = 15 * 60 * 1000
# Wie viele Kalendertage rueckwaerts nach einem echten Boersenpreis fuer dieselbe Uhrzeit gesucht
# wird, wenn eine Stunde jenseits des veroeffentlichten Fensters liegt (siehe compute_price_buy_array,
# Modi "dynamic"/"dynamic_variable"). Deckt den vollen 72h-Standardhorizont (optimizer_period=48 + 24)
# ab, selbst wenn der naechste Tag noch nicht veroeffentlicht ist.
PRICE_FALLBACK_MAX_DAYS_BACK = 8
# Die Boerse liefert den Marktpreis netto (EUR/MWh) - dieselbe 19%-Aufschlagsrechnung, mit der
# _fetch_spot_quarters daraus einen Brutto-Preis (EUR/kWh) macht, braucht electricity_price_preview
# umgekehrt (Brutto -> Netto), um beide Werte in der Pruefzeile anzuzeigen (siehe Nutzer-Vorgabe:
# andere Anbieter wie Tibber zeigen ihren "Spotpreis" netto, ein reiner Brutto-Vergleich fuehrte
# sonst zu einer scheinbar viel zu grossen, unerklaerten Differenz).
SPOT_VAT_FACTOR = 1.19


def _parse_energy_charts_prices(body):
    """{quarter_start_epoch_ms: EUR/kWh brutto} aus der JSON-Antwort von Energy-Charts (unix_seconds + price in EUR/MWh netto).
    Luecken (price null) werden ausgelassen."""
    prices = {}
    seconds, values = (body or {}).get("unix_seconds") or [], (body or {}).get("price") or []
    for ts, value in zip(seconds, values):
        if value is None:
            continue
        try:
            prices[int(ts) * 1000] = round(float(value) / 1000.0 * SPOT_VAT_FACTOR, 5)
        except (TypeError, ValueError):
            continue
    return prices


def _request_energy_charts(start_date, end_date):
    """Ruft Energy-Charts fuer den Datumsbereich (date, lokale Tage Europe/Berlin laut API) ab und gibt {quarter_start_epoch_ms: EUR/kWh brutto}
    zurueck. Wirft bei Netz-/HTTP-Fehlern."""
    resp = requests.get(ENERGY_CHARTS_URL, params={"bzn": ENERGY_CHARTS_BIDDING_ZONE, "start": start_date.isoformat(), "end": end_date.isoformat()}, timeout=25)
    resp.raise_for_status()
    return _parse_energy_charts_prices(resp.json())


def _quarters_to_hourly(quarters):
    """{hour_start_epoch_ms: Mittelwert} aus {quarter_start_epoch_ms: Preis} - nur Stunden, fuer die alle vier Viertelstunden vorliegen
    (der Stundenpreis ist der Durchschnitt der 15-Minuten-Preise)."""
    by_hour = {}
    for ts, price in quarters.items():
        by_hour.setdefault(ts - ts % 3600000, {})[ts] = price
    return {hour: round(sum(q.values()) / 4.0, 5) for hour, q in by_hour.items() if len(q) == 4}


def _fetch_spot_quarters(force_refresh=False):
    """{quarter_start_epoch_ms: EUR/kWh} (brutto) des aktuell veroeffentlichten Fensters (gestern bis zum letzten veroeffentlichten Tag, ab ~13 Uhr
    inkl. morgen) von Energy-Charts. Mit Datei-Cache (SPOT_CACHE_TTL_SECONDS), damit der stuendliche sync_site_data die API nicht bei jedem Lauf
    trifft - force_refresh=True umgeht den Cache und fragt in jedem Fall neu (siehe day_ahead_prices_newly_available). Bei einem Abruffehler
    werden die letzten echten (schon etwas aelteren) Daten weiterverwendet, sonst {} - der Aufrufer meldet dann "Strompreis fehlt"."""
    try:
        with open(SPOT_CACHE_PATH, "r") as f:
            cached = json.load(f)
    except Exception:
        cached = None
    if not force_refresh and cached and time.time() - cached.get("fetched_at", 0) < SPOT_CACHE_TTL_SECONDS and cached.get("prices"):
        return {int(k): v for k, v in cached["prices"].items()}
    try:
        today = _local_now().date()
        prices = _request_energy_charts(today - timedelta(days=1), today + timedelta(days=3))
    except Exception as e:
        print("[Shyft] Boersenpreise (Energy-Charts) konnten nicht geladen werden:", repr(e))
        if cached and cached.get("prices"):
            return {int(k): v for k, v in cached["prices"].items()}
        return {}
    if prices:
        try:
            with open(SPOT_CACHE_PATH, "w") as f:
                json.dump({"fetched_at": time.time(), "prices": {str(k): v for k, v in prices.items()}}, f)
        except Exception as e:
            print("[Shyft] Boersenpreis-Cache konnte nicht geschrieben werden:", repr(e))
    return prices


def _fetch_spot_prices(force_refresh=False):
    "{hour_start_epoch_ms: EUR/kWh brutto}: Durchschnitt der Viertelstundenpreise je vollstaendiger Stunde (siehe _fetch_spot_quarters/_quarters_to_hourly). {} bei Fehler/leer."
    return _quarters_to_hourly(_fetch_spot_quarters(force_refresh))


BUBBLE_PRICE_PREDICTION_CACHE_PATH = "/data/bubble_price_prediction_cache.json"
# Bubble aktualisiert seine Strompreisprognose zweimal taeglich (05:59 und 17:59, Europe/Berlin); das Add-on holt sie kurz danach
# (refresh_bubble_price_prediction, siehe Scheduler unten) und nutzt zwischendurch den Cache. Der TTL ist deshalb laenger als der Abstand der
# beiden Laeufe (12 h): er greift nur als Sicherheitsnetz (Neustart ohne Cache, verpasster Abruf), nicht mehr als Takt.
BUBBLE_PRICE_PREDICTION_CACHE_TTL_SECONDS = 14 * 3600
BUBBLE_PRICE_PREDICTION_REFRESH_TIMEZONE = "Europe/Berlin"
BUBBLE_PRICE_PREDICTION_REFRESH_TIMES = ((6, 5), (18, 5))  # (Stunde, Minute): einige Minuten nach Bubbles Laeufen um 05:59 / 17:59


def _parse_energyforecast_body(api_body):
    """({hour_start_epoch_ms: EUR/kWh netto}, epoch_ms der letzten Stunde mit price_origin "market") aus dem rohen JSON der energyforecast.de-Antwort
    (Feld api_body am Bubble-Objekt Electr. Price Prediction: Liste mit start (ISO mit Offset), price, price_origin "market" = echter Day-ahead-Preis,
    "forecast" = Prognose). ({}, None) bei fehlendem oder unlesbarem JSON."""
    if not api_body:
        return {}, None
    try:
        rows = json.loads(api_body) if isinstance(api_body, str) else api_body
        prices = {}
        last_market_ms = None
        for row in rows:
            hour = datetime.fromisoformat(row["start"]).astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
            ts_ms = int(hour.timestamp() * 1000)
            prices[ts_ms] = float(row["price"])
            if row.get("price_origin") == "market" and (last_market_ms is None or ts_ms > last_market_ms):
                last_market_ms = ts_ms
        return prices, last_market_ms
    except (TypeError, ValueError, KeyError, AttributeError) as e:
        print("[Shyft] Bubble-Strompreisprognose: api_body nicht lesbar, nutze Datetime Array/Price (text):", repr(e))
        return {}, None


def _request_bubble_price_prediction():
    """Ruft Bubbles Strompreisprognose ab (provide_input_output_csv) und gibt ({hour_start_epoch_ms: EUR/kWh netto}, epoch_ms der letzten Stunde mit
    echtem Marktpreis oder None) zurueck (({}, None) ohne Zugangstoken/Nutzer). Bevorzugt das rohe energyforecast-JSON (api_body, enthaelt price_origin), sonst
    Datetime Array + Price (text) ohne Marktgrenze. Wirft bei Fehlern."""
    if is_demo_mode():
        return {}, None  # Demo-Modus: nie Bubble aufrufen (Dashboard nutzt dann die Live-Energy-Charts-Preise)
    user_id = extract_shyft_user_id(shyft_adapter.bubble_token)
    if not user_id:
        return {}, None
    result = shyft_adapter.get_input_output_csv(user_id)
    prediction = (result.get("response") or {}).get("price_prediction") or {}
    api_body = next((v for k, v in prediction.items() if k.lower() == "api_body"), None)
    prices, last_market_ms = _parse_energyforecast_body(api_body)
    if prices:
        return prices, last_market_ms
    datetimes_ms = prediction.get("Datetime Array") or []
    price_text = prediction.get("Price (text)") or ""
    price_values = [float(p.replace(",", ".")) for p in price_text.split(";") if p != ""]
    prices = {}
    for ts_ms, price in zip(datetimes_ms, price_values):
        hour = datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
        prices[int(hour.timestamp() * 1000)] = price
    return prices, None


def _write_bubble_price_prediction_cache(prices, last_market_ms=None):
    try:
        with open(BUBBLE_PRICE_PREDICTION_CACHE_PATH, "w") as f:
            json.dump({"fetched_at": time.time(), "prices": {str(k): v for k, v in prices.items()}, "last_market_ms": last_market_ms}, f)
    except Exception as e:
        print("[Shyft] Bubble-Preisprognose-Cache konnte nicht geschrieben werden:", repr(e))


def refresh_bubble_price_prediction():
    """Holt Bubbles Strompreisprognose unabhaengig vom Cache neu und schreibt sie in den Cache (zweimal taeglich kurz nach Bubbles Laeufen, siehe
    BUBBLE_PRICE_PREDICTION_REFRESH_TIMES). Keine Wiederholungen: ist die Prognose unveraendert oder schlaegt der Abruf fehl, faellt der Lauf aus
    (es gilt der letzte Stand) und der naechste Abruf folgt zur naechsten festen Zeit, 12 Stunden spaeter. True, wenn sich Werte geaendert haben."""
    if is_demo_mode():
        return False  # Demo-Modus: kein Bubble-Aufruf
    try:
        with open(BUBBLE_PRICE_PREDICTION_CACHE_PATH, "r") as f:
            old_prices = (json.load(f).get("prices") or {})
    except Exception:
        old_prices = {}
    try:
        prices, last_market_ms = _request_bubble_price_prediction()
    except Exception as e:
        print(f"[Shyft] Bubble-Strompreisprognose: Abruf fehlgeschlagen ({e!r}) - es gilt der letzte bekannte Stand, naechster Abruf zur naechsten festen Zeit.")
        return False
    if not prices:
        print("[Shyft] Bubble-Strompreisprognose: keine Prognose erhalten - es gilt der letzte bekannte Stand, naechster Abruf zur naechsten festen Zeit.")
        return False
    new_prices = {str(k): v for k, v in prices.items()}
    changed = sum(1 for k, v in new_prices.items() if old_prices.get(k) != v)
    first = datetime.fromtimestamp(min(prices) / 1000, tz=timezone.utc).isoformat()
    last = datetime.fromtimestamp(max(prices) / 1000, tz=timezone.utc).isoformat()
    _write_bubble_price_prediction_cache(prices, last_market_ms)
    market_info = (f", echte Marktpreise bis {datetime.fromtimestamp(last_market_ms / 1000, tz=timezone.utc).isoformat()}" if last_market_ms
                   else ", ohne price_origin (kein api_body)")
    if changed == 0:
        print(f"[Shyft] Bubble-Strompreisprognose unveraendert ({len(prices)} Stunden, {first} bis {last}{market_info}) - Bubble evtl. noch nicht fertig; naechster Abruf zur naechsten festen Zeit.")
        return False
    print(f"[Shyft] Bubble-Strompreisprognose aktualisiert: {len(prices)} Stunden ({first} bis {last}{market_info}), {changed} Werte gegenueber dem letzten Stand geaendert.")
    return True


def refresh_bubble_price_prediction_periodically():
    with app.app_context():
        try:
            refresh_bubble_price_prediction()
        except Exception as e:
            print("[Shyft] Bubble-Strompreisprognose-Abruf fehlgeschlagen:", repr(e))


def _fetch_bubble_price_prediction():
    """{hour_start_epoch_ms: EUR/kWh netto} aus Bubbles eigener Strompreisprognose (Antwortfeld
    "price_prediction" von provide_input_output_csv - "Datetime Array" (Unix-ms, stuendlich) +
    "Price (text)", komma-dezimal ';'-getrennt, reiner Boersenpreis netto). Deckt laut Test einen
    mehrtaegigen Horizont ab (~4-5 Tage), im Gegensatz zu der Boerse eigenem Fenster (i.d.R. nur
    heute+morgen) - dient compute_price_buy_array als besserer Fallback fuer Stunden, die (noch)
    nicht im echten Energy-Charts-Fenster liegen, statt ein aelteres Tagesprofil wiederzuverwenden.

    Gleiches Datei-Cache-Muster wie _fetch_spot_prices (return {} bei Fehler/leer, faellt bei
    einem fehlgeschlagenen Abruf auf den letzten Cache-Stand zurueck) - sonst wuerde jeder
    sync_site_data-Lauf einen vollen provide_input_output_csv-Request (inkl. Optimizer-CSV) ausloesen,
    nur um den Preis-Teil der Antwort zu nutzen. Neu geholt wird zweimal taeglich kurz nach Bubbles Aktualisierung
    (refresh_bubble_price_prediction); hier nur, wenn noch gar kein (oder ein sehr alter) Cache existiert."""
    try:
        with open(BUBBLE_PRICE_PREDICTION_CACHE_PATH, "r") as f:
            cached = json.load(f)
    except Exception:
        cached = None
    if cached and time.time() - cached.get("fetched_at", 0) < BUBBLE_PRICE_PREDICTION_CACHE_TTL_SECONDS and cached.get("prices"):
        return {int(k): v for k, v in cached["prices"].items()}
    try:
        prices, last_market_ms = _request_bubble_price_prediction()
    except Exception as e:
        print("[Shyft] Bubble-Strompreisprognose konnte nicht geladen werden:", repr(e))
        if cached and cached.get("prices"):
            return {int(k): v for k, v in cached["prices"].items()}
        return {}
    if prices:
        _write_bubble_price_prediction_cache(prices, last_market_ms)
    return prices


def _bubble_last_market_hour():
    "Letzte Stunde (UTC), in der Bubbles gecachte Prognose noch den echten Marktpreis enthaelt (price_origin \"market\"), None ohne api_body im Cache."
    try:
        with open(BUBBLE_PRICE_PREDICTION_CACHE_PATH, "r") as f:
            ts_ms = json.load(f).get("last_market_ms")
        return datetime.fromtimestamp(int(ts_ms) / 1000, tz=timezone.utc) if ts_ms else None
    except Exception:
        return None


# Fehler der Prognose halten erfahrungsgemaess ueber Stunden bis Tage an (gleiches Vorzeichen, z.B. Prognose am Tageswechsel zu niedrig -> auch in den
# Folgestunden zu niedrig). Deshalb wird die Differenz am Ende der echten Day-ahead-Preise auf die Prognose der Folgestunden aufgeschlagen und bleibt ueber
# den ganzen Prognosezeitraum konstant (BUBBLE_BIAS_MELT_PER_HOUR_EUR = 0; Auswertung von 668 gespeicherten Bubble-Laeufen: schon 0,1 ct/h Abschmelzen liess
# nach 2-3 Tagen wieder 2-4 ct Niveaufehler uebrig, ohne Abschmelzen ist der mittlere Fehler ~0). Zwei Faelle, je nachdem, wo die echten Preise enden:
# - Bubbles Reihe enthaelt dort selbst noch echte Preise (price_origin "market", Bubble-Lauf nach der Veroeffentlichung gegen 13 Uhr): die Prognose beginnt
#   in der Stunde danach und ist nicht an den letzten echten Preis angebunden. Aufschlag = letzter echter Preis minus Prognose der ersten Folgestunde minus
#   BUBBLE_MIDNIGHT_STEP_EUR (der uebliche Preisrueckgang um Mitternacht gehoert nicht zum Niveaufehler), der Preis laeuft also ohne Sprung weiter.
# - Energy-Charts ist weiter als Bubbles echte Preise (oder Bubble liefert kein price_origin): Aufschlag = letzter Energy-Charts-Preis minus Bubble-Prognose fuer genau
#   diese Stunde (der Prognosefehler).
BUBBLE_BIAS_MELT_PER_HOUR_EUR = 0.0  # Abschmelzen der Differenz je Stunde (EUR/kWh netto); 0 = Differenz bleibt ueber den ganzen Zeitraum bestehen
# Mittlerer Preisrueckgang von 23 auf 0 Uhr (echte Preise, 660 Tage: im Mittel 0,49 ct, Median 0,37 ct; seit August 2026 0,88 ct, Winter 25/26 0,26 ct, netto).
BUBBLE_MIDNIGHT_STEP_EUR = 0.005
_last_logged_bubble_bias = None


def _bubble_bias(by_hour, bubble_by_hour):
    """(letzte Stunde mit echtem Preis, Differenz zum Preis dahinter, beides netto in EUR/kWh) - None, wenn es keinen echten Preis oder keine passende
    Prognose gibt. Siehe oben fuer die beiden Faelle."""
    global _last_logged_bubble_bias
    market_end = _bubble_last_market_hour()
    if market_end is not None and (not by_hour or market_end >= max(by_hour)):
        last = market_end
        compare_hour = last + timedelta(hours=1)
        compare_label = "erste Prognosestunde"
        actual_net = by_hour[last] / SPOT_VAT_FACTOR if last in by_hour else bubble_by_hour.get(last)
        if actual_net is not None:
            actual_net -= BUBBLE_MIDNIGHT_STEP_EUR  # Vergleichswert ohne den ueblichen Rueckgang ueber Mitternacht
    elif by_hour:
        last = max(by_hour)
        compare_hour = last
        compare_label = "Prognose fuer diese Stunde"
        actual_net = by_hour[last] / SPOT_VAT_FACTOR
    else:
        return None
    forecast_net = bubble_by_hour.get(compare_hour)
    if forecast_net is None or actual_net is None:
        return None
    delta = actual_net - forecast_net
    marker = (last, round(delta, 5))
    if marker != _last_logged_bubble_bias:
        _last_logged_bubble_bias = marker
        step_text = f" (nach Abzug des ueblichen Mitternachtsrueckgangs von {BUBBLE_MIDNIGHT_STEP_EUR * 100:.1f} ct)" if compare_hour > last else ""
        melt_text = (f"schmilzt um {BUBBLE_BIAS_MELT_PER_HOUR_EUR * 100:.2f} ct/h ab (nach etwa {int(abs(delta) / BUBBLE_BIAS_MELT_PER_HOUR_EUR)} Stunden weg)"
                     if BUBBLE_BIAS_MELT_PER_HOUR_EUR > 0 else "bleibt ueber den ganzen Prognosezeitraum unveraendert")
        print(f"[Shyft] Prognose-Korrektur: letzter echter Day-ahead-Preis {last.isoformat()} netto {actual_net:.4f}{step_text}, Bubble-{compare_label} {forecast_net:.4f} -> "
              f"Differenz {delta:+.4f} EUR/kWh, wird auf die Prognose danach aufgeschlagen und {melt_text}.")
    return last, delta


def _bubble_bias_offset(h, bias):
    "Aufschlag (EUR/kWh netto) auf die Bubble-Prognose der Stunde h: die Differenz am Ende der echten Preise, je Stunde danach um BUBBLE_BIAS_MELT_PER_HOUR_EUR kleiner (nie ueber 0 hinaus; bei 0 bleibt sie unveraendert)."
    if not bias:
        return 0.0
    last, delta = bias
    steps = (h - last) / timedelta(hours=1)
    if steps < 1:
        return 0.0
    remaining = abs(delta) - BUBBLE_BIAS_MELT_PER_HOUR_EUR * steps
    return math.copysign(remaining, delta) if remaining > 0 else 0.0


# Sicherheitsaufschlag auf den Einkaufspreis der PROGNOSE (brutto, EUR/kWh), wachsend mit dem Vorlauf ab der letzten Stunde mit echtem Preis: die Prognose ist
# trotz Niveauausgleich (_bubble_bias) am Anfang unsicher und liegt in den billigsten Stunden meist zu niedrig. Folge ohne Aufschlag: der Optimierer wartet
# auf scheinbar billige Prognosestunden, die beim Naeherkommen teurer werden, und verschiebt Ladungen immer weiter. Stuetzpunkte (Vorlauf in Stunden,
# Aufschlag): 1 ct am Anfang (erste zwei Stunden), 1,5 ct bei 4 h, 2 ct bei 15 h, 3 ct ab 24 h; dazwischen linear. Nur Einkauf, nicht die Einspeiseverguetung.
FORECAST_MARKUP_POINTS = ((0, 0.010), (4, 0.015), (15, 0.020), (24, 0.030))


def _forecast_markup_gross(h, seam):
    "Aufschlag (EUR/kWh brutto) fuer die Prognosestunde h; seam = letzte Stunde mit echtem Preis. Ausserhalb der Prognose (h <= seam, kein seam) 0."
    if seam is None:
        return 0.0
    lead = (h - seam) / timedelta(hours=1)
    if lead <= 0:
        return 0.0
    points = FORECAST_MARKUP_POINTS
    if lead >= points[-1][0]:
        return points[-1][1]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if lead <= x1:
            return y0 + (y1 - y0) * (lead - x0) / (x1 - x0)
    return points[-1][1]


def _resolve_fallback_price(h, by_hour, bubble_by_hour, bias=None, markup=False):
    """Brutto-Preis (EUR/kWh) fuer eine Stunde jenseits des echten Energy-Charts-Fensters: zuerst Bubbles
    eigene Strompreisprognose (_fetch_bubble_price_prediction, netto -> brutto konvertiert - deckt
    i.d.R. den gesamten Optimierungszeitraum ab; mit Niveaukorrektur um den Fehler am Ende der
    echten Preise, siehe _bubble_bias), sonst als letzter Rueckfall ein echter
    Energy-Charts-Preis derselben Uhrzeit bis zu PRICE_FALLBACK_MAX_DAYS_BACK Tage zurueck. None, wenn
    beides fehlschlaegt - der Aufrufer faellt dann selbst auf den zuletzt aufgeloesten Wert zurueck.
    markup=True (Einkaufspreis): zusaetzlich der mit dem Vorlauf wachsende Sicherheitsaufschlag (FORECAST_MARKUP_POINTS)."""
    bubble_price = bubble_by_hour.get(h)
    if bubble_price is not None:
        price = (bubble_price + _bubble_bias_offset(h, bias)) * SPOT_VAT_FACTOR
        if markup:
            seam = bias[0] if bias else (max(by_hour) if by_hour else None)
            price += _forecast_markup_gross(h, seam)
        return round(price, 5)
    for days_back in range(1, PRICE_FALLBACK_MAX_DAYS_BACK + 1):
        price = by_hour.get(h - timedelta(days=days_back))
        if price is not None:
            return price
    return None


def _netzentgelt_window_tariff(local_dt, windows):
    """'ht' / 'nt' / None (kein Fenster) fuer eine Stunde im Modul-3-Fensterlisting: je Fenster
    {weekday, from, to, tariff}. tariff fehlt (aeltere Konfiguration) = 'ht'. Ueberlappen sich ein HT- und ein
    NT-Fenster, gewinnt HT."""
    ht_windows = [w for w in windows or [] if (w or {}).get("tariff", "ht") != "nt"]
    nt_windows = [w for w in windows or [] if (w or {}).get("tariff", "ht") == "nt"]
    if _hour_in_ht_windows(local_dt, ht_windows):
        return "ht"
    if _hour_in_ht_windows(local_dt, nt_windows):
        return "nt"
    return None


def _netzentgelt_tariff_for_hour(local_dt, windows, quarters):
    "'ht' / 'nt' / 'standard' fuer eine Stunde (lokale Zeit) im Modul-3-Tarif: nur in den gewaehlten Kalenderquartalen gelten die Hoch-/Niedertarif-Fenster, sonst (und ausserhalb aller Fenster) der Standardtarif."
    quarter = (local_dt.month - 1) // 3 + 1
    if quarter in quarters:
        return _netzentgelt_window_tariff(local_dt, windows) or "standard"
    return "standard"


def _window_minutes(window):
    "(von, bis) eines Zeitfensters in Minuten seit Mitternacht. Neben from/to (volle Stunden, 'to' bis 24) gibt es die optionalen Felder fromMinute/toMinute (0/15/30/45, Standard 0) - aeltere Konfigurationen ohne sie gelten unveraendert."
    a = int(window["from"]) * 60 + int(window.get("fromMinute") or 0)
    b = int(window["to"]) * 60 + int(window.get("toMinute") or 0)
    return a, b


def _hour_in_ht_windows(local_dt, windows):
    """True, wenn local_dt (lokale Zeit, Stunde UND Minute) in einem der Zeitfenster liegt. Fenster: {weekday 0=Mo, from 0-23, to 1-24, optional fromMinute/toMinute};
    to<=from = ueber Mitternacht. Fuer eine Viertelstunde wird deren Beginn geprueft - die Fenster sind viertelstundengenau, damit ist das exakt."""
    wd, minute_of_day = local_dt.weekday(), local_dt.hour * 60 + local_dt.minute
    for w in windows or []:
        try:
            if int(w["weekday"]) != wd:
                continue
            a, b = _window_minutes(w)
        except (KeyError, TypeError, ValueError):
            continue
        if b > a:
            if a <= minute_of_day < b:
                return True
        else:  # Wrap ueber Mitternacht, z.B. 22 -> 6
            if minute_of_day >= a or minute_of_day < b:
                return True
    return False


def _hour_floor_utc(dt):
    return dt.replace(minute=0, second=0, microsecond=0)


def _spot_by_hour_and_quarter():
    """(by_hour, by_quarter, bubble_by_hour): echte Boersenpreise je Stunde (UTC, Mittel der vier Viertelstunden) und je Viertelstunde (UTC datetime) sowie
    Bubbles Prognose je Stunde (netto) - die Grundlage fuer Einkaufs- und Verkaufspreis. by_hour/by_quarter leer, wenn keine Boersenpreise vorliegen."""
    quarters = _fetch_spot_quarters()
    by_quarter = {datetime.fromtimestamp(ts / 1000, tz=timezone.utc): price for ts, price in quarters.items()}
    by_hour = {datetime.fromtimestamp(ts / 1000, tz=timezone.utc): price for ts, price in _quarters_to_hourly(quarters).items()}
    bubble_by_hour = {}
    for ts_ms, price in _fetch_bubble_price_prediction().items():
        bubble_by_hour[datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)] = price
    return by_hour, by_quarter, bubble_by_hour


def _average_quarters_to_hours(quarter_values):
    "Stundenwerte (Durchschnitt je vier aufeinanderfolgende Viertelstunden) aus einer Viertelstunden-Liste; None bleibt None."
    if quarter_values is None:
        return None
    return [round(sum(quarter_values[i:i + 4]) / 4.0, 5) for i in range(0, len(quarter_values) - len(quarter_values) % 4, 4)]


def compute_price_buy_quarters(config, base_time_utc, hours):
    """Einkaufspreis (EUR/kWh) je VIERTELSTUNDE ab base_time_utc (volle Stunde) fuer 'hours' Stunden (also 4*hours Werte) - je nach electricityTariffMode.
    None, wenn der gewaehlte Modus nicht ausreichend konfiguriert ist (dann sendet sync_site_data kein p_buy_addon und der Server nutzt weiter seinen
    eigenen Preis). Fenster (HT/NT, Modul 3) gelten viertelstundengenau, Boersenpreise kommen in 15-Minuten-Aufloesung; jenseits des veroeffentlichten
    Fensters gilt Bubbles Stundenprognose gleichmaessig fuer alle vier Viertelstunden."""
    mode = config.get("electricityTariffMode") or "fixed"
    base = _hour_floor_utc(base_time_utc)
    quarter_starts = [base + timedelta(minutes=15 * i) for i in range(hours * 4)]

    def _cent(key):
        v = config.get(key)
        try:
            return float(v) / 100.0 if v is not None and v != "" else None
        except (TypeError, ValueError):
            return None

    if mode == "fixed":
        p = _cent("electricityFixedCent")
        return [p] * (hours * 4) if p is not None else None

    if mode == "ht_nt":
        ht, nt = _cent("electricityHtCent"), _cent("electricityNtCent")
        if ht is None or nt is None:
            return None
        windows = config.get("electricityHtWindows") or []
        tz = get_ha_timezone()
        return [ht if _hour_in_ht_windows(q.astimezone(tz), windows) else nt for q in quarter_starts]

    if mode == "fixed_variable":
        fixed = _cent("electricityFixedCent")
        ht, nt = _cent("electricityModul3HtCent"), _cent("electricityModul3NtCent")
        standard = _cent("electricityModul3StandardCent")
        if None in (fixed, ht, nt, standard):
            return None
        windows = config.get("electricityNetzentgeltWindows") or []
        quarters = set(config.get("electricityNetzentgeltQuarters") or [])
        tz = get_ha_timezone()
        prices = {"ht": round(fixed + ht - standard, 5), "nt": round(fixed + nt - standard, 5)}
        return [prices.get(_netzentgelt_tariff_for_hour(q.astimezone(tz), windows, quarters), fixed) for q in quarter_starts]

    if mode == "dynamic":
        surcharge = _cent("electricityDynamicSurchargeCent")
        if surcharge is None:
            return None
        by_hour, by_quarter, bubble_by_hour = _spot_by_hour_and_quarter()
        if not by_quarter:
            return None
        # Fehlende Randstunden (jenseits des veroeffentlichten Fensters): zuerst Bubbles
        # eigene, mehrtaegige Strompreisprognose verwenden (siehe _resolve_fallback_price) - eine
        # echte, tagesspezifische Prognose statt eines wiederverwendeten aelteren Tagesprofils. Nur
        # wenn die ebenfalls fehlt, auf den letzten Tag mit echten Boersendaten zurueckfallen (bis
        # zu PRICE_FALLBACK_MAX_DAYS_BACK Tage), zuletzt auf den vorherigen Wert.
        bias = _bubble_bias(by_hour, bubble_by_hour)
        out = []
        for q in quarter_starts:
            price = by_quarter.get(q)
            if price is None:
                price = _resolve_fallback_price(_hour_floor_utc(q), by_hour, bubble_by_hour, bias, markup=True)
            if price is None:
                price = out[-1] - surcharge if out else 0.0
            out.append(round(price + surcharge, 5))
        return out

    if mode == "dynamic_variable":
        ht, nt = _cent("electricityNetzentgeltHtCent"), _cent("electricityNetzentgeltNtCent")
        standard = _cent("electricityNetzentgeltStandardCent")
        if ht is None or nt is None or standard is None:
            return None
        windows = config.get("electricityNetzentgeltWindows") or []
        quarters = set(config.get("electricityNetzentgeltQuarters") or [])
        by_hour, by_quarter, bubble_by_hour = _spot_by_hour_and_quarter()
        if not by_quarter:
            return None
        bias = _bubble_bias(by_hour, bubble_by_hour)
        tz = get_ha_timezone()
        out = []
        prev_raw_price = None
        for q in quarter_starts:
            raw_price = by_quarter.get(q)
            if raw_price is None:
                # Siehe "dynamic"-Zweig oben: erst Bubbles eigene mehrtaegige Preisprognose, dann ein
                # echter Boersenpreis eines frueheren Tages, zuletzt der vorherige Wert (Notnagel -
                # erzeugte ohne den Bubble-Fallback einen eingefrorenen Preisverlauf, siehe
                # CHANGELOG 0.0.45.88).
                raw_price = _resolve_fallback_price(_hour_floor_utc(q), by_hour, bubble_by_hour, bias, markup=True)
            if raw_price is None:
                raw_price = prev_raw_price if prev_raw_price is not None else 0.0
            tariff = _netzentgelt_tariff_for_hour(q.astimezone(tz), windows, quarters)
            netzentgelt = ht if tariff == "ht" else (nt if tariff == "nt" else standard)
            out.append(round(raw_price + netzentgelt, 5))
            prev_raw_price = raw_price
        return out

    return None


def compute_price_buy_array(config, base_time_utc, hours):
    """Stuendlicher Einkaufspreis (EUR/kWh) ab base_time_utc fuer 'hours' Stunden - der Durchschnitt der vier Viertelstundenpreise (siehe
    compute_price_buy_quarters). Das ist, was der Optimierer bekommt (p_buy_addon). None, wenn der Tarif nicht ausreichend konfiguriert ist."""
    return _average_quarters_to_hours(compute_price_buy_quarters(config, base_time_utc, hours))


# Einspeisung: entweder fester Verguetungssatz (electricitySellCent, bisheriges Verhalten - auch fuer Bestandskunden ohne electricitySellMode) oder
# Direktvermarktung (Boersenpreis minus Kostenabzug des Direktvermarkters, stuendlich wechselnd) oder "Keine Einspeisung" (kein Wechselrichter
# oder Nulleinspeisung - der Optimierer bekommt dann p_sell = 0).
ELECTRICITY_SELL_MODE_FEED_IN = "feed_in_tariff"
ELECTRICITY_SELL_MODE_DIRECT_MARKETING = "direct_marketing"
ELECTRICITY_SELL_MODE_NONE = "none"


def electricity_sell_mode(config):
    "'direct_marketing', 'none' oder 'feed_in_tariff' - ohne (oder mit unbekanntem) electricitySellMode gilt der feste Verguetungssatz wie bisher."
    mode = config.get("electricitySellMode")
    if mode in (ELECTRICITY_SELL_MODE_DIRECT_MARKETING, ELECTRICITY_SELL_MODE_NONE):
        return mode
    return ELECTRICITY_SELL_MODE_FEED_IN


def _direct_marketing_cost_eur(config):
    "Kostenabzug pro kWh der Direktvermarktung in EUR (Feld in Cent), None wenn nicht eingetragen."
    value = config.get("electricityDirectMarketingCostCent")
    try:
        return float(value) / 100.0 if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def compute_price_sell_quarters(config, base_time_utc, hours):
    """Einspeisepreis (EUR/kWh) je VIERTELSTUNDE ab base_time_utc (volle Stunde) fuer 'hours' Stunden (4*hours Werte) bei Direktvermarktung: Boersenpreis
    (netto, EPEX Day-Ahead - ohne Mehrwertsteuer, so wird er ausgezahlt) minus Kostenabzug des Direktvermarkters. Die Boersenpreise kommen wie beim
    dynamischen Stromtarif aus Energy-Charts (veroeffentlichtes Fenster) und danach aus Bubbles Preisprognose samt abschmelzender Fehlerkorrektur
    (siehe _resolve_fallback_price) - der Preis kann also negativ werden. None, wenn nicht Direktvermarktung gewaehlt ist, der Kostenabzug fehlt oder
    keine Boersenpreise vorliegen."""
    if electricity_sell_mode(config) != ELECTRICITY_SELL_MODE_DIRECT_MARKETING:
        return None
    cost = _direct_marketing_cost_eur(config)
    if cost is None:
        return None
    by_hour, by_quarter, bubble_by_hour = _spot_by_hour_and_quarter()
    if not by_quarter:
        return None
    bias = _bubble_bias(by_hour, bubble_by_hour)
    base = _hour_floor_utc(base_time_utc)
    out = []
    prev_gross = None
    for i in range(hours * 4):
        q = base + timedelta(minutes=15 * i)
        gross = by_quarter.get(q)
        if gross is None:
            gross = _resolve_fallback_price(_hour_floor_utc(q), by_hour, bubble_by_hour, bias)
        if gross is None:
            gross = prev_gross if prev_gross is not None else 0.0
        out.append(round(gross / SPOT_VAT_FACTOR - cost, 5))
        prev_gross = gross
    return out


def compute_price_sell_array(config, base_time_utc, hours):
    "Stuendlicher Einspeisepreis (EUR/kWh) bei Direktvermarktung - der Durchschnitt der vier Viertelstundenpreise (siehe compute_price_sell_quarters); None, wenn nicht berechenbar."
    return _average_quarters_to_hours(compute_price_sell_quarters(config, base_time_utc, hours))


def describe_missing_sell_price(config):
    "Klartext, warum bei Direktvermarktung kein Einspeisepreis berechnet werden konnte."
    if _direct_marketing_cost_eur(config) is None:
        return "Der Kostenabzug der Direktvermarktung ist nicht eingetragen. Trage ihn auf der Konfigurationsseite unter „Strom“ ein."
    return "Der Einspeisepreis (Direktvermarktung) fehlt: die Börsenpreise konnten nicht von Energy-Charts geladen werden. Das Add-on versucht es mit dem nächsten Sync erneut."


@app.route("/electricity/price-preview", methods=["GET"])
def electricity_price_preview():
    """Pruefzeile im dynamischen Stromtarif: der Gesamt-Einkaufspreis (Boersen-Brutto + fixer
    Anteil) fuer die AKTUELLE Stunde bzw. die aktuelle Viertelstunde - nur der eine gerade
    gueltige Wert, keine Liste. Der fixe Anteil kommt per ?surcharge_ct= (waehrend der Nutzer noch
    tippt, also vor dem Speichern), sonst aus der gespeicherten Config. Antwort immer HTTP 200;
    {"ok": false, "reason": ...} wenn nichts berechenbar ist."""
    surcharge_ct = request.args.get("surcharge_ct", type=float)
    if surcharge_ct is None:
        try:
            v = _read_current_config().get("electricityDynamicSurchargeCent")
            surcharge_ct = float(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            surcharge_ct = None
    if surcharge_ct is None:
        return jsonify({"ok": False, "reason": "no_surcharge"})

    spot = _fetch_spot_quarters()  # {quarter_start_epoch_ms: EUR/kWh brutto}
    if not spot:
        return jsonify({"ok": False, "reason": "no_spot"})

    now = datetime.now(timezone.utc)
    quarter_start_ms = int(now.timestamp() * 1000) // QUARTER_MS * QUARTER_MS
    spot_eur = spot.get(quarter_start_ms)
    if spot_eur is None:  # aktuelle Viertelstunde nicht abgedeckt -> letzten bekannten Wert davor nehmen
        past = [ts for ts in spot if ts <= quarter_start_ms]
        spot_eur = spot[max(past)] if past else spot[min(spot)]

    spot_ct = round(spot_eur * 100.0, 2)
    spot_ct_netto = round(spot_ct / SPOT_VAT_FACTOR, 2)
    total_ct = round(spot_ct + surcharge_ct, 2)
    now_local = now.astimezone(get_ha_timezone())
    quarter_local = datetime.fromtimestamp(quarter_start_ms / 1000, tz=timezone.utc).astimezone(get_ha_timezone())

    # "hour" heisst aus Kompatibilitaetsgruenden weiter so, ist aber die laufende VIERTELSTUNDE (Boersenpreise kommen in 15-Minuten-Aufloesung).
    return jsonify({
        "ok": True,
        "surcharge_ct": round(surcharge_ct, 2),
        "spot_ct": spot_ct,
        "spot_ct_netto": spot_ct_netto,
        "generated_at": now_local.isoformat(),
        "hour": {"start": quarter_local.isoformat(), "total_ct": total_ct},
    })


def _contiguous_slot_blocks(slots, tariff):
    "Zusammenhaengende Zeitfolgen (= Zeitfenster) einer Tarifstufe aus slots=[(utc, local, tariff)] als Liste von [(utc, local), ...] in zeitlicher Reihenfolge."
    blocks, run = [], []
    for slot_utc, slot_local, slot_tariff in slots:
        if slot_tariff == tariff:
            run.append((slot_utc, slot_local))
        elif run:
            blocks.append(run)
            run = []
    if run:
        blocks.append(run)
    return blocks


def _pick_preview_slot(blocks, current_slot_utc):
    """Waehlt die Viertelstunde fuer die Preis-Pruefzeile einer Tarifstufe (blocks aus _contiguous_slot_blocks, nicht leer): die laufende
    Viertelstunde, wenn sie in einem Fenster dieser Stufe liegt, sonst die erste des naechsten spaeteren Fensters, sonst die letzte des zuletzt
    zurueckliegenden. Die Fenster sind viertelstundengenau, daher sind auch Randviertelstunden eindeutig."""
    for block in blocks:
        for slot in block:
            if slot[0] == current_slot_utc:
                return slot
    for block in blocks:
        if block[0][0] > current_slot_utc:
            return block[0]
    return blocks[-1][-1]


def _grid_fee_year():
    return datetime.now(get_ha_timezone()).year


@app.route("/electricity/grid-operators", methods=["GET"])
def electricity_grid_operators():
    "Netzbetreiber mit Modul-3-Daten fuer das laufende Jahr (siehe grid_fees)."
    year = _grid_fee_year()
    try:
        return jsonify({"ok": True, "year": year, "operators": grid_fees.operators(year)})
    except grid_fees.Failed as error:
        return jsonify({"ok": False, "error": str(error)})


@app.route("/electricity/grid-operators/<operator_id>", methods=["GET"])
def electricity_grid_operator_fees(operator_id):
    "Netzentgelte und Zeitfenster eines Netzbetreibers. Speichert nichts - das Frontend uebernimmt die Werte."
    try:
        return jsonify({"ok": True, **grid_fees.fees_for(operator_id, _grid_fee_year())})
    except grid_fees.Failed as error:
        return jsonify({"ok": False, "error": str(error)})


@app.route("/electricity/variable-tariff-preview", methods=["POST"])
def electricity_variable_tariff_preview():
    """Pruefzeile je Tarifstufe im Modus "Dynamischer Tarif + variable Netzentgelte" (Modul 3): zeigt fuer
    Niedertarif, Hochtarif und Standardtarif den Gesamtpreis (fixe Preisbestandteile + Boersen-Brutto) EINER
    passenden VIERTELSTUNDE von heute - die laufende, wenn sie in einem Zeitfenster dieser Tarifstufe liegt,
    sonst die des naechsten spaeteren, sonst des zuletzt zurueckliegenden Fensters (siehe _pick_preview_slot). Eingaben kommen im Body (noch nicht
    gespeichert, waehrend der Nutzer tippt): nt_ct/ht_ct/standard_ct (je optional), windows, quarters. Antwort immer HTTP 200; je Tarifstufe
    ein "status": ok | no_window (heute keine Viertelstunde in dieser Stufe) | quarter_inactive (HT/NT: aktuelles Quartal nicht
    gewaehlt) | no_spot (kein Boersenpreis fuer diese Viertelstunde). start/end (Minuten seit Mitternacht, lokal) beschreiben die Viertelstunde;
    start_hour/end_hour bleiben fuer aeltere Frontends erhalten."""
    body = request.get_json(silent=True) or {}

    def _ct(key):
        try:
            value = body.get(key)
            return float(value) if value is not None and value != "" else None
        except (TypeError, ValueError):
            return None

    windows = body.get("windows") or []
    quarters = set()
    for q in body.get("quarters") or []:
        try:
            quarters.add(int(q))
        except (TypeError, ValueError):
            continue
    fixed_ct = {"nt": _ct("nt_ct"), "ht": _ct("ht_ct"), "standard": _ct("standard_ct")}

    spot = _fetch_spot_quarters()  # {quarter_start_epoch_ms: EUR/kWh brutto}
    if not spot:
        return jsonify({"ok": False, "reason": "no_spot"})

    tz = get_ha_timezone()
    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(tz)
    today = now_local.date()
    current_slot_utc = datetime.fromtimestamp(int(now_utc.timestamp() * 1000) // QUARTER_MS * QUARTER_MS / 1000, tz=timezone.utc)

    # Alle Viertelstunden des heutigen Kalendertags (lokal) - 92/100 an Zeitumstellungstagen.
    slots = []
    slot_utc = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    while True:
        slot_local = slot_utc.astimezone(tz)
        if slot_local.date() != today:
            break
        slots.append((slot_utc, slot_local, _netzentgelt_tariff_for_hour(slot_local, windows, quarters)))
        slot_utc += timedelta(minutes=15)

    quarter_active_today = ((today.month - 1) // 3 + 1) in quarters
    result = {}
    for tariff in ("nt", "ht", "standard"):
        blocks = _contiguous_slot_blocks(slots, tariff)
        if not blocks:
            result[tariff] = {"status": "quarter_inactive" if tariff != "standard" and not quarter_active_today else "no_window"}
            continue
        slot_start_utc, slot_start_local = _pick_preview_slot(blocks, current_slot_utc)
        relation = "current" if slot_start_utc == current_slot_utc else ("next" if slot_start_utc > current_slot_utc else "past")
        spot_eur = spot.get(int(slot_start_utc.timestamp() * 1000))
        if spot_eur is None:
            result[tariff] = {"status": "no_spot"}
            continue
        spot_ct = round(spot_eur * 100.0, 2)
        fixed = fixed_ct[tariff]
        start_min = slot_start_local.hour * 60 + slot_start_local.minute
        result[tariff] = {
            "status": "ok",
            "relation": relation,
            "start": start_min,
            "end": start_min + 15,
            "start_hour": slot_start_local.hour,
            "end_hour": slot_start_local.hour + 1,
            "spot_ct": spot_ct,
            "spot_ct_netto": round(spot_ct / SPOT_VAT_FACTOR, 2),  # Boerse ohne Mehrwertsteuer (andere Apps, z.B. Tibber, zeigen den Spotpreis netto)
            "fixed_ct": fixed,
            "total_ct": round(spot_ct + fixed, 2) if fixed is not None else None,
        }
    return jsonify({"ok": True, "tariffs": result})


def _optimizer_result_pending(cached_creation_date_ms):
    "True, solange nach dem letzten Send noch auf ein frisches Optimierungsergebnis gewartet wird (innerhalb des Nachfrage-Fensters und der Cache noch aelter als der Absendezeitpunkt)."
    submitted = _last_site_data_submit["at"]
    if submitted is None:
        return False
    if datetime.now(timezone.utc) - submitted > timedelta(minutes=OPTIMIZER_WAIT_POLL_DELAYS_MINUTES[-1] + 3):
        return False  # Nachfrage-Fenster abgelaufen - es kommt nichts mehr
    if cached_creation_date_ms and datetime.fromtimestamp(cached_creation_date_ms / 1000, tz=timezone.utc) >= submitted:
        return False  # das gecachte Ergebnis ist bereits neuer als der letzte Send
    return True


PRICE_HEALTH_PROBLEM_ID = "price_missing"


def describe_missing_buy_price(config):
    "Klartext, warum compute_price_buy_array keinen Einkaufspreis liefern konnte - je nach electricityTariffMode."
    mode = config.get("electricityTariffMode") or "fixed"
    where = "auf der Konfigurationsseite unter „Strom“"
    if mode == "fixed":
        return f"Der Strompreis fehlt: beim Tarif „Fester Preis“ ist kein Arbeitspreis eingetragen. Trage ihn {where} ein."
    if mode == "ht_nt":
        return f"Der Strompreis fehlt: beim Tarif „Hoch-/Niedertarif“ fehlt der Hoch- oder der Niedertarif-Preis. Trage beide {where} ein."
    if mode == "fixed_variable":
        return f"Der Strompreis fehlt: beim Tarif „Fixer Tarif + variable Netzentgelte“ fehlt der Arbeitspreis oder eines der Netzentgelte (HT, NT oder Standard). Trage sie {where} ein."
    if mode == "dynamic":
        if config.get("electricityDynamicSurchargeCent") in (None, ""):
            return f"Der Strompreis fehlt: beim dynamischen Tarif ist kein Aufschlag eingetragen. Trage ihn {where} ein."
        return "Der Strompreis fehlt: die Börsenpreise konnten nicht von Energy-Charts geladen werden. Das Add-on versucht es mit dem nächsten Sync erneut."
    if mode == "dynamic_variable":
        if any(config.get(k) in (None, "") for k in ("electricityNetzentgeltHtCent", "electricityNetzentgeltNtCent", "electricityNetzentgeltStandardCent")):
            return f"Der Strompreis fehlt: beim dynamischen Tarif mit variablen Netzentgelten fehlt mindestens ein Netzentgelt (HT, NT oder Standard). Trage sie {where} ein."
        return "Der Strompreis fehlt: die Börsenpreise konnten nicht von Energy-Charts geladen werden. Das Add-on versucht es mit dem nächsten Sync erneut."
    return f"Der Strompreis fehlt: der Tarifmodus „{mode}“ ist unbekannt. Wähle {where} einen Tarif."


def _update_price_health(missing_required):
    "Pflegt das Problem 'price_missing' (Strompreis/Einspeisevergütung unvollständig) - solange es aktiv ist, wird keine Optimierung angestoßen (siehe sync_site_data)."
    if missing_required:
        problem_registry.register(
            PRICE_HEALTH_PROBLEM_ID,
            "Es wird keine Optimierung gestartet. " + " ".join(missing_required),
        )
    else:
        problem_registry.clear(PRICE_HEALTH_PROBLEM_ID)


def sync_site_data(optimizer_period_override=None, _wait_attempt=1):
    """Hourly addon->Bubble sync (also the manual 'Verbindung testen' trigger): builds the
    consolidated staticConfig+liveValues+EV-forecast JSON and sends it via update_site_addon -
    replaces the old per-sensor addon_sensor_data workflow. optimizer_period_override/_wait_attempt
    are only used internally, for the reduced-period retry after an optimizer timeout (see
    _handle_optimizer_timeout) - a normal caller never passes these."""
    if is_demo_mode():
        # Kein echter Account -> gar nicht erst versuchen, Bubble zu erreichen (waere ohnehin nur
        # ein 401/Fehler mit dem "notset"-Platzhalter-Token).
        return json.dumps({"status": "skipped", "message": "Demo-Modus - noch kein echter shyft-power-Account hinterlegt."})
    config = _read_current_config()
    optimizer_period = optimizer_period_override if optimizer_period_override is not None else int(config.get("optimizationPeriodsSite") or 48)
    static_config = sync_service.collect_static_config(optimizer_periods_override=optimizer_period_override)
    live_values = sync_service.collect_live_values()
    ev_fields = build_ev_optimizer_fields(config, optimizer_period=optimizer_period)
    if ev_fields:
        live_values["ev_usage_h"] = ev_fields["ev_usage_h"]
        live_values["d_ev_kwh"] = ev_fields["d_ev_kwh"]
        live_values["baseTime"] = ev_fields["baseTime"]
    hw_fields = build_hot_water_optimizer_fields(config, optimizer_period=optimizer_period)
    if hw_fields:
        live_values["hw_usage_h"] = hw_fields["hw_usage_h"]
        live_values["hotwaterkwh"] = hw_fields["hotwaterkwh"]
        live_values["baseTime"] = hw_fields["baseTime"]
    # Stuendlicher Einkaufspreis aus dem Stromtarif (siehe compute_price_buy_array) - NEUES Feld
    # p_buy_addon, damit der Server es getrennt vom bisherigen "Electricity Price Buy" uebernehmen
    # kann. optimizer_period + 24 wie beim Wetter, damit der Horizont ab der aktuellen Stunde voll ist.
    missing_required = []
    try:
        price_base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        price_arr = compute_price_buy_array(config, price_base, optimizer_period + 24)
        if price_arr:
            # Zeitpraeferenz (siehe ev_tiers.EV_TIME_PREFERENCE_EUR_PER_H): nur an den Optimierer, nicht in Preis-Chart/Anzeige - bei Festpreis
            # und HT/NT mit Wallbox, damit das Laden nicht ans Fensterende geschoben wird.
            if ev_tiers.time_preference_applies(config, _is_ev_wallbox_configured(config)):
                price_arr, ramp_start = ev_tiers.apply_time_preference(price_arr)
                print(f"[Shyft] Zeitpraeferenz: +{ev_tiers.EV_TIME_PREFERENCE_EUR_PER_H * 100:.2f} ct je Stunde ab Stunde {ramp_start} "
                      f"(letzter Preis {price_arr[-1] * 100:.2f} ct)")
            live_values["p_buy_addon"] = ";".join(f"{v:.5f}" for v in price_arr)
            live_values.setdefault("baseTime", price_base.isoformat())
        else:
            missing_required.append(describe_missing_buy_price(config))
        # Einspeiseverguetung als Skalar (EUR/kWh) - ebenfalls neues Feld, damit der Server vom
        # bisherigen "Electricity Price Sell"-Dropdown darauf umstellen kann.
        sell_cent = config.get("electricitySellCent")
        if electricity_sell_mode(config) == ELECTRICITY_SELL_MODE_NONE:
            # Keine Einspeisung (kein Wechselrichter/Nulleinspeisung): Einspeisepreis 0 fuer den Optimierer - flach und als Array
            # (gleiche Stunden wie p_buy_addon), damit auch ein Server, der p_sell_array_addon bevorzugt, 0 nimmt.
            live_values["p_sell_addon"] = 0.0
            live_values["p_sell_array_addon"] = ";".join("0.00000" for _ in range(optimizer_period + 24))
            live_values.setdefault("baseTime", price_base.isoformat())
        elif electricity_sell_mode(config) == ELECTRICITY_SELL_MODE_DIRECT_MARKETING:
            # Direktvermarktung: stuendlicher Einspeisepreis (Boersenpreis minus Kostenabzug) als Array fuer den Server (p_sell_array_addon, gleiche
            # Stunden wie p_buy_addon). p_sell_addon bleibt als flacher Rueckfall (Mittelwert) - fuer einen Server ohne Array-Unterstuetzung.
            sell_arr = compute_price_sell_array(config, price_base, optimizer_period + 24)
            if sell_arr:
                live_values["p_sell_array_addon"] = ";".join(f"{v:.5f}" for v in sell_arr)
                live_values["p_sell_addon"] = round(sum(sell_arr) / len(sell_arr), 5)
                live_values.setdefault("baseTime", price_base.isoformat())
            elif _pv_sensor_configured(config):
                missing_required.append(describe_missing_sell_price(config))
        elif sell_cent not in (None, ""):
            live_values["p_sell_addon"] = round(float(sell_cent) / 100.0, 5)
        elif _pv_sensor_configured(config):
            # Ohne PV-Anlage gibt es nichts einzuspeisen - dort ist ein leerer Wert (= 0) in Ordnung.
            missing_required.append(
                "Die Einspeisevergütung ist nicht eingetragen. Trage sie auf der Konfigurationsseite "
                "unter „Strom“ ein."
            )
    except Exception as e:
        print("[Shyft] p_buy_addon/p_sell_addon konnte nicht berechnet werden:", repr(e))
        missing_required.append(f"Der Strompreis konnte nicht berechnet werden ({type(e).__name__}: {e}).")
    _update_price_health(missing_required)
    # Stuendliche Grundlast (electkwh): NACH allen anderen Reihen, damit sie auf derselben
    # "baseTime" aufsetzt, die der Server am Ende sieht (EV/Warmwasser/Preis setzen sie teils selbst).
    try:
        if "baseTime" in live_values:
            base_utc = datetime.fromisoformat(live_values["baseTime"])
        else:
            base_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
            live_values["baseTime"] = base_utc.isoformat()
        live_values["electkwh"] = ";".join(f"{v:.3f}" for v in compute_base_load_array(base_utc, optimizer_period + 24))
    except Exception as e:
        print("[Shyft] Grundlast (electkwh) konnte nicht berechnet werden:", repr(e))
    wb_p_min = compute_wb_p_min()
    if wb_p_min is not None:
        live_values["WB - p_min"] = wb_p_min
    # Laderegel: Endwert-Stufen des Autos (ev_tier_p1..p6 in EUR/kWh, ev_tier_soc1..soc5 als Anteil der Batterie). WB - p_min bleibt als
    # Rueckfall fuer aeltere Server mit.
    try:
        if (config.get("electricityTariffMode") or "fixed") in SPOT_HISTORY_TARIFF_MODES:
            update_spot_price_history()
        ev_tier_values = compute_ev_tiers(config)
        if ev_tier_values:
            for i, value in enumerate(ev_tier_values["p"], start=1):
                live_values[f"ev_tier_p{i}"] = value
            for i, value in enumerate(ev_tier_values["soc"], start=1):
                live_values[f"ev_tier_soc{i}"] = value
    except Exception as e:
        print("[Shyft] Laderegel-Stufen konnten nicht berechnet werden:", repr(e))
    try:
        live_values["HP - Temp Indoor T_i_0"] = compute_ti0_field(config)
    except Exception as e:
        print("[Shyft] T_i_0-Feld konnte nicht berechnet werden:", repr(e))
    payload = json.dumps({"staticConfig": static_config, "liveValues": live_values})
    try:
        _update_input_csv_health(config, live_values)
    except Exception as e:
        print("[Shyft] Problem-Registry-Abgleich (input.csv) fehlgeschlagen:", repr(e))
    weather_fields = None
    try:
        # optimizer_period + 24: ein Lauf startet an der aktuellen Stunde (baseTime), nicht um
        # Mitternacht - mit nur optimizer_period Stunden ab heute 0:00 fehlt dem Optimizer sonst
        # das letzte Stueck seines Horizonts (er haelt dann den letzten Wert konstant). 24 h Puffer
        # decken jede Tageszeit ab. Der open-meteo-Cache reicht dafuer (siehe OPEN_METEO_FORECAST_DAYS).
        weather_fields = pv_forecast.compute_site_weather_fields(optimizer_period + 24, _pv_sensor_configured(config), log_anomalies=True)
    except Exception as e:
        print("[Shyft] Wetter-/PV-Prognosefelder konnten nicht gebaut werden:", repr(e))
    # "Einspeisung drosseln" aktiv, aber ohne Einspeiseleistung: ein Lauf ohne die gewollte Grenze waere irrefuehrend - nichts senden
    # (die Meldung erscheint als Konfigurations-Warnung am Feld, siehe _feed_in_limit_warning).
    blocking = list(missing_required)
    lpp_missing = describe_missing_feed_in_limit(config)
    if lpp_missing:
        blocking.append(lpp_missing)
    if blocking:
        # Pflichtfeld fehlt: update_site_addon legt die Site in Bubbles toBeOptimized-Queue - ein Lauf
        # ohne Preise rechnet mit 0 EUR/kWh und liefert Unsinn, also gar nicht erst senden.
        print("[Shyft] Optimierung nicht angestoßen, Pflichtangaben fehlen:", " | ".join(blocking))
        return json.dumps({"status": "skipped", "message": "Pflichtangaben fehlen: " + " ".join(blocking)})
    # Diagnose (siehe pv_forecast.record_sync/diagnose_input): festhalten, was an den Server geht, damit der zurueckkommende Optimierer-Input verglichen werden kann
    try:
        pv_forecast.record_sync(optimizer_period + 24, weather_fields)
    except Exception as e:
        print("[Shyft] PV-Sync-Protokoll fehlgeschlagen:", repr(e))
    submitted_at = datetime.now(timezone.utc)
    result = shyft_adapter.send_site_data(payload, weather_fields, addon_version=ADDON_VERSION_NUMBER)
    try:
        external_status = json.loads(result).get("external_status")
    except (TypeError, ValueError):
        external_status = None
    _record_optimizer_send_diag(submitted_at, optimizer_period, _wait_attempt, result)
    if external_status == 400:
        # Bubble lehnt diese Add-on-Version ab (zu alt): es laeuft keine Optimierung - nicht auf ein Ergebnis warten, sondern dem
        # Nutzer die Meldung zeigen (Problem-Karte im Dashboard).
        print(f"[Shyft] update_site_addon abgelehnt (HTTP 400): Add-on-Version {ADDON_VERSION_NUMBER} wird nicht mehr unterstuetzt.")
        problem_registry.register(ADDON_VERSION_PROBLEM_ID, ADDON_VERSION_UNSUPPORTED_MESSAGE)
        return result
    if external_status == 401:
        # Zugangsschluessel ungueltig/abgelaufen: es laeuft keine Optimierung - nicht auf ein Ergebnis warten, sondern den Nutzer auf den
        # shyft-Service (E-Mail) verweisen (Problem-Karte + Dashboard-Hinweis).
        print("[Shyft] update_site_addon abgelehnt (HTTP 401): shyft_access_key ungueltig oder abgelaufen.")
        problem_registry.register(ACCESS_KEY_PROBLEM_ID, ACCESS_KEY_PROBLEM_MESSAGE)
        return result
    if _handle_optimizer_send_failure(result, optimizer_period, _wait_attempt):
        return result  # Senden gescheitert: es laeuft keine Optimierung, also nicht 10 Minuten auf ein Ergebnis warten
    if external_status is not None and external_status < 300:
        problem_registry.clear(ADDON_VERSION_PROBLEM_ID)
        problem_registry.clear(ACCESS_KEY_PROBLEM_ID)
    _last_site_data_submit["at"] = submitted_at
    _record_price_horizon_used(config)
    _optimizer_diag["poll_network_only"] = None
    try:
        schedule_optimizer_result_wait(submitted_at, optimizer_period, attempt=_wait_attempt)
    except Exception as e:
        print("[Shyft] Warten auf Optimierungsergebnis konnte nicht eingeplant werden:", repr(e))
    return result

def sync_pv_history():
    "Step01 pv history addon"
    if is_demo_mode():
        return
    return sync_service.sync_pv_history()

@app.route("/config", methods=["GET"])
def readConfig():
    # Ueber _read_current_config (statt frueher direktem Rohdatei-Read) - damit eine beschaedigte
    # config.json (siehe _read_current_config-Docstring) auch hier automatisch repariert statt roh
    # samt Muell-Restbytes an den Client durchgereicht wird (der haette daran ebenfalls seinen
    # eigenen JSON.parse verschluckt).
    config = _read_current_config()
    # "Sonstiger Verbraucher" ist seit 0.0.45.173 eine Mehrfachauswahl (Liste): einen frueher gespeicherten
    # Einzelwert dem Frontend als Ein-Element-Liste anbieten, damit die Auswahl dort erhalten bleibt. Die Datei
    # selbst wird erst beim naechsten Speichern umgestellt.
    sensor_mappings = config.get("sensorMappings")
    if isinstance(sensor_mappings, dict) and SONSTIGER_VERBRAUCHER_ENTITIES_KEY not in sensor_mappings:
        legacy = sensor_mappings.get(SONSTIGER_VERBRAUCHER_LEGACY_ENTITY_KEY)
        if legacy:
            sensor_mappings[SONSTIGER_VERBRAUCHER_ENTITIES_KEY] = [legacy]
    return jsonify(config)


@app.route("/sensorids", methods=["GET"])
def readSensorIds():
    response = homeassistant_adapter.get_from_homeassistant("/api/states")
    return mapToResponse(response)


ENTITY_HISTORY_SIGNALS_DAYS = 3
ENTITY_HISTORY_SIGNALS_MAX_ENTITIES = 20  # Kandidatenkreis ist bereits auf ein Geraet eingeschraenkt


def _intermittent_on_signal(events, window_days, window_end):
    """Formsignal fuer Ein/Aus-Entitaeten (z.B. eine Warmwasser-Boost-Steckdose/Relais): meistens aus,
    nur einige Male am Tag (hoechstens) fuer einige Minuten bis 1-2 Stunden an - genau das vom Nutzer
    beschriebene typische Warmwasserbereitungs-Muster, im Unterschied zu einer dauerhaft an/aus
    stehenden Entitaet oder einer, die staendig (z.B. minuetlich) durchschaltet. None, wenn zu wenig
    auswertbare Zustandswechsel vorliegen. window_end schliesst als synthetischer Endpunkt die letzte
    Phase ab - sonst waere z.B. eine Entitaet, die die gesamte Fensterdauer ununterbrochen "on" war
    (kein einziger Wechsel in der Historie), gar nicht auswertbar (nur EIN Datenpunkt, keine Dauer)."""
    relevant = [(t, s.strip().lower()) for t, s in events if s.strip().lower() in ("on", "off")]
    if not relevant:
        return None
    if relevant[-1][0] < window_end:
        relevant = relevant + [(window_end, relevant[-1][1])]
    if len(relevant) < 2:
        return None
    on_seconds, total_seconds, on_durations_hours = 0.0, 0.0, []
    for (t0, s0), (t1, _) in zip(relevant, relevant[1:]):
        duration = (t1 - t0).total_seconds()
        total_seconds += duration
        if s0 == "on":
            on_seconds += duration
            on_durations_hours.append(duration / 3600.0)
    if total_seconds <= 0:
        return None
    on_fraction = on_seconds / total_seconds
    on_count_per_day = len(on_durations_hours) / max(window_days, 1)
    durations_in_range = bool(on_durations_hours) and all(1 / 60 <= h <= 2.5 for h in on_durations_hours)
    is_intermittent_on_like = on_fraction <= 0.3 and 0 < on_count_per_day <= 6 and durations_in_range
    is_always_on = on_fraction >= 0.98
    return {"isIntermittentOnLike": is_intermittent_on_like, "isAlwaysOn": is_always_on}


@app.route("/entity-history-signals", methods=["GET"])
def entity_history_signals():
    """Fuer die 'Passende Sensoren'-Sortierung im Wechselrichter-Sensor-Dropdown und den
    Warmwasserbereitungs-Entitaets-Vorschlag (siehe scoreSensorEntityForField/populateSensorDatalist
    bzw. scoreDhwSwitchCandidate in app.js): liefert je angefragter Entity ein paar aus der juengsten
    Historie abgeleitete Formsignale - fuer numerische Sensoren negativ jemals? Tag/Nacht-Muster wie
    PV-Erzeugung? Fuer Ein/Aus-Entitaeten meistens aus, nur kurz und selten an (siehe
    _intermittent_on_signal)? Damit laesst sich z.B. bei einer Wechselrichter-Integration mit mehreren
    gleich generisch benannten Leistungssensoren (PV/Last/Netz/Batterie) automatisch die richtige
    Zuordnung vorschlagen, oder bei der Warmwasserbereitung die passende Boost-Schaltentitaet.
    ?entity_ids=<kommagetrennt>. Best-effort pro Entity (ein Historie-Fehler bei einer Entity darf
    die anderen nicht verhindern) - liefert fuer nicht auswertbare Entities einfach keinen Eintrag,
    der Aufrufer faellt dann auf die rein namens-/attributbasierte Sortierung zurueck."""
    entity_ids = [e for e in request.args.get("entity_ids", "").split(",") if e]
    if not entity_ids or len(entity_ids) > ENTITY_HISTORY_SIGNALS_MAX_ENTITIES:
        return jsonify({})
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=ENTITY_HISTORY_SIGNALS_DAYS)
    result = {}
    for entity_id in entity_ids:
        try:
            events = homeassistant_adapter.load_entity_history_raw(entity_id, start, end)
        except Exception as e:
            print("[Shyft] entity-history-signals fehlgeschlagen fuer", entity_id, ":", repr(e))
            continue
        signal = {}
        values = []
        for last_changed, state in events:
            try:
                values.append((last_changed, float(state)))
            except (TypeError, ValueError):
                continue
        if values:
            has_negative = any(v < -0.01 for _, v in values)
            has_positive = any(v > 0.01 for _, v in values)
            # Solar-artig: nie negativ, nachts (0-5 Uhr lokal) ueberwiegend ~0, mittags (11-15 Uhr
            # lokal) an mindestens einem Tag klar > 0 - genau das vom Nutzer beschriebene PV-Muster.
            night_values = [v for t, v in values if 0 <= t.astimezone(get_ha_timezone()).hour < 5]
            midday_values = [v for t, v in values if 11 <= t.astimezone(get_ha_timezone()).hour < 15]
            night_mostly_zero = bool(night_values) and (sum(1 for v in night_values if abs(v) < 0.05) / len(night_values)) >= 0.8
            midday_ever_positive = any(v > 0.05 for v in midday_values)
            is_solar_like = (not has_negative) and night_mostly_zero and midday_ever_positive
            signal.update({"hasNegative": has_negative, "hasPositive": has_positive, "isSolarLike": is_solar_like})
        on_off_signal = _intermittent_on_signal(events, ENTITY_HISTORY_SIGNALS_DAYS, end)
        if on_off_signal:
            signal.update(on_off_signal)
        if signal:
            result[entity_id] = signal
    return jsonify(result)


@app.route("/integrations", methods=["GET"])
def readIntegrations():
    return jsonify(homeassistant_adapter.get_integrations_and_entities())


@app.route("/notification-targets", methods=["GET"])
def readNotificationTargets():
    "Lists paired phones (Home Assistant Mobile App integration) as notification targets"
    try:
        return jsonify(homeassistant_adapter.get_mobile_app_notify_targets())
    except Exception as e:
        print("Failed to load notification targets:", repr(e))
        return jsonify([])


def _own_panel_path():
    "Panel-Pfad dieses Add-ons in der HA-Seitenleiste (der Supervisor registriert das Ingress-Panel unter dem Add-on-Slug)."
    return ((homeassistant_adapter.get_from_supervisor("/addons/self/info") or {}).get("data") or {}).get("slug")


@app.route("/open-on-start", methods=["GET"])
def readOpenOnStart():
    "Ist dieses Add-on das system-weite Standard-Panel von Home Assistant (oeffnet es sich also direkt beim Oeffnen von HA)?"
    try:
        panel = _own_panel_path()
        return jsonify({"status": "success", "enabled": bool(panel) and homeassistant_adapter.get_default_panel() == panel})
    except Exception as e:
        print("[Shyft] Standard-Panel nicht lesbar:", repr(e))
        return jsonify({"status": "error", "message": str(e)})


@app.route("/open-on-start", methods=["PUT"])
def writeOpenOnStart():
    "Setzt dieses Add-on als system-weites Standard-Panel von Home Assistant bzw. entfernt es wieder (nur wenn es selbst das Standard-Panel ist). Body: {\"enabled\": bool}."
    enabled = bool((request.get_json(silent=True) or {}).get("enabled"))
    try:
        panel = _own_panel_path()
        if not panel:
            raise Exception("Panel-Pfad des Add-ons nicht ermittelbar")
        if enabled:
            homeassistant_adapter.set_default_panel(panel)
        else:
            homeassistant_adapter.set_default_panel(None, only_if_current=panel)
        return jsonify({"status": "success", "enabled": enabled})
    except Exception as e:
        print("[Shyft] Standard-Panel nicht setzbar:", repr(e))
        return jsonify({"status": "error", "message": str(e)})


# Der lokale Aktions-Store (COMPUTED_ACTIONS_PATH) wird bewusst NICHT beschnitten - Aktionen bleiben
# ueber Jahre erhalten, um sie spaeter auswerten zu koennen. Nur die Gerätesteuerung-Anzeige zeigt
# ein begrenztes Fenster, damit die Liste nicht endlos waechst.
SHYFT_ACTIONS_DISPLAY_MAX_DAYS = 3
# Seit recompute_actions_from_optimizer_run Aktionen ueber den GESAMTEN Optimierungszeitraum
# berechnet/speichert (frueher nur zehn Stunden, siehe dessen Kommentar), begrenzt sich die
# Gerätesteuerung-TAB-Anzeige selbst wieder auf die naechsten zehn Stunden (Nutzer-Vorgabe) - Charts
# (z.B. Ladestand Auto) lesen den vollen Store weiterhin direkt, ohne dieses Limit.
GERAETESTEUERUNG_DISPLAY_HOUR_WINDOW = 10


# Illustrative Aktionsliste fuer den Demo-Modus - in demo laeuft recompute_actions_from_optimizer_run
# nicht, der Gerätesteuerung-Tab waere sonst leer. Rein zur Anzeige: nichts davon wird ausgefuehrt
# oder persistiert, die _id-/"Optimizer Run"-Werte sind fest "demo_...".
def _demo_shyft_actions():
    now = datetime.now(timezone.utc)
    hour0 = now.replace(minute=0, second=0, microsecond=0)

    def ms(hours_from_hour0):
        return int((hour0 + timedelta(hours=hours_from_hour0)).timestamp() * 1000)

    # (Action Name, id-Praefix, Start-Offset h, Dauer h, Status, Subtitle, Target, costsbase, costsopt, Log)
    # costsbase=None -> Batterieschonung-Aktion (nur Savings-Pill, kein Preispaar, siehe
    # _battery_preservation_value); sonst gilt ueberall Savings = costsbase - costsopt.
    specs = [
        ("Batterie-Entladen verschieben", "batterie_entladen_verschieben", -9, 4, "beendet",
         "Entladen in günstigere Abendstunden verschoben (Netzpreis nachts 9,8 C/kWh)", 0.0, None, None, None),
        ("Auto laden", "auto_laden", -6, 2, "beendet",
         "Laden mit 6,9 kW (von 41 % auf 78 %) | Preis: 18,3 C/kWh", 6.9, 2.75, 0.77, None),
        ("Warmwasser", "warmwasser", -3, 1, "beendet",
         "Warmwassertank auf 52 °C erwärmt (von 45 °C) | Preis: 17,1 C/kWh", 52.0, 0.98, 0.35, None),
        ("Heizung Soll-Temperatur", "heizung_soll", 0, 1, "aktiv",
         "Vorlauf-Soll 34,0 °C (Heizkurve -1) | günstige Stunde, leicht vorheizen", 34.0, 0.34, 0.13,
         f"{now.strftime('%H:%M Uhr')}: gestartet, Vorlauf-Soll auf 34,0 °C gesetzt"),
        ("Batterie-Laden verschieben (PV-Überschuss)", "batterie_laden_verschieben", 1, 2, "geplant",
         "Batterieladung in die PV-Mittagsspitze verschieben", 0.0, None, None, None),
        ("Auto laden", "auto_laden", 3, 3, "geplant",
         "PV-Überschussladen", 4.1, 0.0, 0.0, None),
        ("Verbraucher an", "verbraucher_an", 6, 2, "geplant",
         "Gerät für 2 h einschalten | Preis: 9,1 C/kWh (unter Schwelle)", 0.75, 0.31, 0.17, None),
    ]
    exec_by_status = {"beendet": "yes, finished", "aktiv": "yes, started", "geplant": "yes, planned"}
    actions = []
    for name, prefix, off, dur, status, subtitle, target, costsbase, costsopt, log in specs:
        savings = None
        if costsbase is not None and costsopt is not None:
            savings = costsbase - costsopt
        elif name in (BATTERY_DISCHARGE_SHIFT_ACTION_NAME, BATTERY_CHARGE_SHIFT_ACTION_NAME):
            savings = _battery_preservation_value(72.0, 10.0)  # plausibler Demo-Wert
        action = {
            "_id": f"demo_{prefix}_{ms(off)}",
            "Action Name": name,
            "Action Trigger Type": "Optimizer",
            "Status": status,
            "Execution Status": exec_by_status[status],
            "Subtitle": subtitle,
            "Target Value": target,
            "Savings": savings,
            "costsbase": costsbase,
            "costsopt": costsopt,
            "Date Start": int(now.timestamp() * 1000) if status == "aktiv" else ms(off),
            "Date End": ms(off + dur),
            "Optimizer Run": "demo",
        }
        if log:
            action["Log"] = log
        actions.append(action)
    return actions


HOUSEHOLD_SAVINGS_ACTION_NAME = "Ersparnis Haushaltsstrom / Batterie"
HOUSEHOLD_SAVINGS_ACTION_ID_PREFIX = "ersparnis_haushaltsstrom"
HOUSEHOLD_SAVINGS_TOOLTIP = ("Diese Aktion fasst die Ersparnisse aus den Shyft-Aktionen zusammen, "
                             "die den Verbrauchern nicht direkt zugeordnet werden können "
                             "(Batterieaktionen, Ersparnisse beim Haushaltsstrom).")


def _household_savings_action():
    """Deckt die Luecke, die entsteht, weil die Grundlast (Spalte 'electkwh' in input.csv) selbst
    keiner Aktion zugeordnet ist: waehrend Auto laden/Warmwasser/Heizung/Verbraucher an ihre
    Ersparnis ueber _action_energy_savings anteilig an X_sum bekommen, wuerde der Grundlast-Anteil
    sonst nirgends auftauchen (Nutzer-Vorschlag). Zeigt dafuer einmal pro lokalem Kalendertag eine
    Dummy-Aktion, die nichts steuert.

    Wird NICHT persistiert/reconciled wie die uebrigen Aktionstypen, sondern bei jedem Aufruf von
    readShyftActions frisch aus dem aktuellen DASHBOARD_CACHE_PATH-Stand berechnet - es gibt kein
    Geraet, dessen Zustand ueber einen Optimierungslauf hinweg "fortgesetzt" werden muesste.

    share = Summe(electkwh) ueber denselben GESAMTEN Optimierungszeitraum wie X_sum_total (siehe
    recompute_actions_from_optimizer_run) / X_sum_total; daily_fraction skaliert den auf den
    gesamten (typischerweise >24h) Zeitraum bezogenen Ersparnis-Anteil auf einen einzelnen Tag
    herunter (24 / horizon_hours, gekappt bei 1.0 fuer einen kuerzeren Optimierungslauf).

    None, wenn noch kein Cache vorhanden ist oder eine der Eingaben fehlt (z.B. Base-Case-Zahl noch
    nicht gerechnet) - readShyftActions zeigt dann einfach keine solche Karte."""
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        return None
    input_csv = cache.get("input_csv")
    output_csv = cache.get("output_csv")
    net_profit_base = cache.get("netProfitBase48HoursSum")
    if not input_csv or not output_csv or net_profit_base is None:
        return None
    try:
        input_rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
        output_rows = list(csv.DictReader(io.StringIO(output_csv)))
    except Exception:
        return None
    horizon_hours = len(output_rows)
    if horizon_hours <= 0:
        return None
    net_profit_opt = sum(_safe_float(r.get("profits_net_opt")) for r in output_rows)
    x_sum_total = sum(_safe_float(r.get("X_sum")) for r in output_rows)
    if not x_sum_total:
        return None
    household_kwh = sum(_safe_float(r.get("electkwh")) for r in input_rows[:horizon_hours])
    share = household_kwh / x_sum_total
    daily_fraction = min(1.0, 24 / horizon_hours)
    costsbase = share * net_profit_base * daily_fraction
    costsopt = share * net_profit_opt * daily_fraction
    midnight_local = _local_now().replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "_id": f"{HOUSEHOLD_SAVINGS_ACTION_ID_PREFIX}_{midnight_local.date().isoformat()}",
        "Action Name": HOUSEHOLD_SAVINGS_ACTION_NAME,
        "Action Trigger Type": "Optimizer",
        "Status": "aktiv",
        "Subtitle": "Rechnerische Ersparnis",
        "Tooltip": HOUSEHOLD_SAVINGS_TOOLTIP,
        # Deckt den ganzen lokalen Kalendertag ab - das Frontend zeigt dafuer bewusst "24:00"/"00:00"
        # statt der tatsaechlichen (identischen Uhrzeit-)Werte (siehe buildShyftActionCard).
        "Date Start": int(midnight_local.timestamp() * 1000),
        "Date End": int((midnight_local + timedelta(days=1)).timestamp() * 1000),
        "Savings": costsbase - costsopt,
        "costsbase": costsbase,
        "costsopt": costsopt,
    }


def _record_household_savings_snapshot():
    "Haelt die tagesaktuelle 'Ersparnis Haushaltsstrom'-Momentaufnahme in energy_archive fest (siehe dort) - aufgerufen bei jedem frischen Optimierungslauf (siehe _write_dashboard_cache). Der letzte Aufruf vor Mitternacht haelt so automatisch den finalen Tageswert fest, ohne eigene Tageswechsel-Erkennung noetig zu haben - Grundlage fuer die Gerätesteuerung-Historie (_historical_household_savings_actions) und den Analyse-Tab (query_day_actions)."
    action = _household_savings_action()
    if action is None:
        return
    date_str = datetime.fromtimestamp(action["Date Start"] / 1000, tz=timezone.utc).astimezone().date().isoformat()
    try:
        energy_archive.record_household_savings_snapshot(date_str, action["costsbase"], action["costsopt"], action["Savings"])
    except Exception as e:
        print("[Shyft] Ersparnis Haushaltsstrom: Tages-Snapshot konnte nicht gespeichert werden:", repr(e))


def _historical_household_savings_actions():
    """Archivierte 'Ersparnis Haushaltsstrom'-Tage (siehe _record_household_savings_snapshot) als
    Aktions-Dicts fuer die Gerätesteuerung-Historie (Nutzer-Vorgabe: die Karte soll nach Tagesende
    nicht mehr verschwinden) - deckt das gesamte readShyftActions-Anzeigefenster
    (SHYFT_ACTIONS_DISPLAY_MAX_DAYS) ab. Der heutige Tag kommt bewusst NICHT von hier (der bleibt
    live ueber _household_savings_action, direkt aus dem aktuellen Cache-Stand statt einer
    moeglicherweise schon veralteten Momentaufnahme)."""
    today_str = _local_now().date().isoformat()
    cutoff_date = (_local_now() - timedelta(days=SHYFT_ACTIONS_DISPLAY_MAX_DAYS)).date().isoformat()
    result = []
    for row in energy_archive.query_household_savings_since(cutoff_date):
        if row["date"] >= today_str:
            continue
        day_start_local = datetime.strptime(row["date"], "%Y-%m-%d").astimezone()
        result.append({
            "_id": f"{HOUSEHOLD_SAVINGS_ACTION_ID_PREFIX}_{row['date']}",
            "Action Name": HOUSEHOLD_SAVINGS_ACTION_NAME,
            "Action Trigger Type": "Optimizer",
            "Status": "beendet",
            "Subtitle": "Rechnerische Ersparnis",
            "Tooltip": HOUSEHOLD_SAVINGS_TOOLTIP,
            "Date Start": int(day_start_local.timestamp() * 1000),
            "Date End": int((day_start_local + timedelta(days=1)).timestamp() * 1000),
            "Savings": row["savings_eur"],
            "costsbase": row["costsbase_eur"],
            "costsopt": row["costsopt_eur"],
        })
    return result


@app.route("/shyft/actions", methods=["GET"])
def readShyftActions():
    """Liefert die Aktionsliste fuer die Gerätesteuerung-Tab-Anzeige (die tatsaechliche Ausfuehrung
    gegen die Geraete passiert separat in process_shyft_actions): die vom Addon selbst berechneten
    Aktionen (siehe COMPUTED_ACTIONS_PATH/recompute_actions_from_optimizer_run - kein Bubble-Call
    mehr, siehe CHANGELOG), gemergt mit der addon-eigenen PV-Überschussladen-Rückfalllogik (siehe
    run_pv_surplus_charging_tick), der heutigen (live berechneten) Haushaltsstrom-Ersparnis-Dummy-
    Aktion (siehe _household_savings_action) und deren archivierten Vortagen (siehe
    _historical_household_savings_actions/energy_archive.household_savings_daily), damit alle
    nahtlos in einer Liste erscheinen.
    Fuer die Anzeige auf die letzten SHYFT_ACTIONS_DISPLAY_MAX_DAYS Tage (plus alle noch
    laufenden/geplanten, aber hoechstens GERAETESTEUERUNG_DISPLAY_HOUR_WINDOW Stunden im Voraus -
    der Store selbst berechnet/haelt seit Nutzer-Vorgabe den gesamten Optimierungszeitraum, die
    Anzeige in diesem Tab soll aber uebersichtlich bleiben) begrenzt - der Store selbst bleibt
    vollstaendig erhalten."""
    if is_demo_mode():
        return jsonify({"status": "success",
                        "response": {"actions": _demo_shyft_actions(), "display_max_days": SHYFT_ACTIONS_DISPLAY_MAX_DAYS}})
    config = _read_current_config()
    all_actions = (_read_computed_actions() + [_pv_surplus_session_to_action(s, config) for s in _read_pv_surplus_actions()]
                   + [_ev_reserve_session_to_action(s, config) for s in _read_ev_reserve_actions()])
    household_action = _household_savings_action()
    if household_action:
        all_actions.append(household_action)
    all_actions.extend(_historical_household_savings_actions())
    now_ms = time.time() * 1000
    cutoff_ms = now_ms - SHYFT_ACTIONS_DISPLAY_MAX_DAYS * 86400000
    forward_cutoff_ms = now_ms + GERAETESTEUERUNG_DISPLAY_HOUR_WINDOW * 3600000
    visible = [a for a in all_actions
               if (a.get("Date End") is None or a.get("Date End") >= cutoff_ms)
               and (a.get("Date Start") is None or a.get("Date Start") <= forward_cutoff_ms)]
    for a in visible:
        # Auch schon gespeicherte Aktionen (vor Einfuehrung von "Had Error"): ein Fehler-Eintrag im Log genuegt.
        if not a.get("Had Error") and re.search(r"Fehler beim (Starten|Beenden)", a.get("Log") or ""):
            a["Had Error"] = True
    return jsonify({"status": "success",
                    "response": {"actions": visible, "display_max_days": SHYFT_ACTIONS_DISPLAY_MAX_DAYS}})


@app.route("/dashboard/chart-data", methods=["GET"])
def readDashboardChartData():
    """Builds the Dashboard tab's three charts (Strompreis, Außentemperatur, PV-Leistung) from the
    locally cached optimizer input_csv (see sync_dashboard_chart_data, refreshed hourly - the
    chart data itself only changes about that often, so there's no need for a live shyft-power
    call on every page load) - one row per hour, starting at creation_date rounded down to the
    start of its hour."""
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        if problem_registry.is_active(ACCESS_KEY_PROBLEM_ID):
            return jsonify({"status": "error", "message": ACCESS_KEY_PROBLEM_MESSAGE})
        return jsonify({"status": "error", "message": "Noch keine Dashboard-Daten von shyft-power vorhanden - die nächste stündliche Aktualisierung steht noch aus."})

    input_csv = cache.get("input_csv")
    output_csv = cache.get("output_csv")
    creation_date_ms = cache.get("creation_date")
    if not input_csv or creation_date_ms is None:
        return jsonify({"status": "error", "message": "input_csv oder creation_date fehlt im Dashboard-Cache."})

    start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)

    try:
        rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
        labels = []
        pv_generation = []
        p_buy = []
        temperature = []
        for i, row in enumerate(rows):
            labels.append((start + timedelta(hours=i)).isoformat())
            pv_generation.append(_safe_float(row.get("PV_generation")))
            p_buy.append(_safe_float(row.get("p_buy")))
            temperature.append(_safe_float(row.get("Temperature")))
    except Exception as e:
        return jsonify({"status": "error", "message": f"input_csv konnte nicht gelesen werden: {e}"})

    # output_csv isn't necessarily the same length as input_csv (the optimizer's own horizon can
    # be shorter) - it's assumed to start at the same creation_date regardless, just with fewer rows
    output_labels, t_i_target, t_i, t_hw, soc_b, soc_ev = [], [], [], [], [], []
    opt_cost, opt_usage, opt_grid_import = [], [], []
    output_rows = []
    if output_csv:
        try:
            output_rows = list(csv.DictReader(io.StringIO(output_csv)))
            for i, row in enumerate(output_rows):
                output_labels.append((start + timedelta(hours=i)).isoformat())
                t_i_target.append(_safe_float(row.get("T_i_Target")))
                # T_i: die vom Optimierer SIMULIERTE tatsaechliche Innentemperatur (nicht der Sollwert
                # T_i_Target und kein Live-Sensorwert) - zweite Kurve im Raumtemperatur-Chart
                # (Nutzer-Vorgabe), eigene rechte Skala, damit ein Chart beide Werte zeigt.
                t_i.append(_safe_float(row.get("T_i")))
                t_hw.append(_safe_float(row.get("T_HW")))
                soc_b.append(_safe_float(row.get("SOC_B")))
                soc_ev.append(_safe_float(row.get("SOC_EV")))
                # Beta-Vergleich "mit Shyft" vs. Base Case (siehe base_case.compute_base_case):
                # Kosten je Stunde = profits_net_opt; Verbrauch = Geraetelast (X_sum), ohne
                # Batterieladung, gleiche Definition wie PowerUsageBaseList.
                opt_cost.append(_safe_float(row.get("profits_net_opt")))
                opt_usage.append(_safe_float(row.get("X_sum")))
                # Netzsaldo (GR_sum: positiv = Bezug, negativ = Einspeisung) - Netz-Linie "Strombezug/Einspeisung" im Strompreis-Chart
                opt_grid_import.append(_safe_float(row.get("GR_sum")))
        except Exception as e:
            print("[Shyft] output_csv konnte nicht gelesen werden:", repr(e))
            output_rows = []

    # Base-Case-Reihen (aus dem Dashboard-Cache, dort von _write_dashboard_cache abgelegt) - an den
    # input_csv-Zeilen ausgerichtet, also wie pv_generation zu slicen. netProfitBaseList hat die
    # Endwert-Korrektur bereits in der letzten Stunde (siehe base_case.py).
    base_cost = cache.get("netProfitBaseList") or []
    base_usage = cache.get("PowerUsageBaseList") or []
    # Physikalische Zustands-Traces des Base Case (siehe base_case.py) - direkt vergleichbar mit
    # t_i/t_hw/soc_b/soc_ev oben (gleiche Definition/Einheit, nur aus der Nicht-Shyft-Simulation).
    base_t_i = cache.get("T_iBaseList") or []
    base_t_hw = cache.get("T_HWBaseList") or []
    base_soc_b = cache.get("SOC_BBaseList") or []
    base_soc_ev = cache.get("SOC_EVBaseList") or []
    # Endwert-Korrektur-Aufschluesselung (Debug): Base Case (aus dem Cache) vs. dieselben Terme fuer den
    # Optimierer-Endzustand - zeigt, ob beide Seiten mit demselben Restwert-Massstab bewertet werden.
    base_end_value = cache.get("endValue")
    opt_end_value = _opt_end_value_terms(rows, output_rows)

    # Legenden-Summen fuer die Beta-Vergleichscharts: gesamt + heute/morgen (lokale Addon-Zeitzone),
    # ueber den GESAMTEN Optimierungszeitraum (vor dem "ab jetzt"-Slicing weiter unten).
    cost_summary = {"opt": _series_day_split(opt_cost, start), "base": _series_day_split(base_cost, start)}
    usage_summary = {"opt": _series_day_split(opt_usage, start), "base": _series_day_split(base_usage, start)}

    einsatzplan = _compute_einsatzplan_summary(output_rows, pv_generation, creation_date_ms, start, temperature)
    if isinstance(einsatzplan, dict):
        # Wann der Plan zuletzt als "passt noch" bestaetigt wurde (Optimierung uebersprungen) - das Dashboard faerbt "Berechnet um ..." danach.
        einsatzplan["validated_at"] = _plan_validated_at_ms(creation_date_ms)
        # Demomodus: der Plan stammt aus den statischen Beispiel-Dateien (siehe _load_demo_dashboard_data), nicht aus einer Berechnung -
        # das Dashboard kennzeichnet die Karte deshalb als "Demo-Zahlen" statt "Berechnet um ...".
        einsatzplan["is_demo"] = is_demo_mode()

    # Die Charts sollen mit der aktuellen Stunde beginnen, nicht mit der Stunde des letzten
    # Cache-Schreibens (siehe Nutzer-Beobachtung: um 8:56 Uhr zeigten die Charts noch 7:00 als
    # ersten Wert, weil seit 7 Uhr keine neue Optimierung/kein neuer Cache-Schreibvorgang mehr
    # stattgefunden hatte). "start" ist immer die Stunde des Cache-Standes - vergangene, bereits
    # abgeschlossene Stunden davor werden hier abgeschnitten, unabhaengig davon, ob zwischenzeitlich
    # ein frischer Optimierungslauf ankam. labels/output_labels teilen sich denselben Anker "start"
    # und denselben stuendlichen Schritt, daher gilt derselbe Versatz fuer beide Arrays (Python-
    # Slicing klemmt von selbst auf die jeweilige Array-Laenge, kein Sonderfall noetig fuer den Fall,
    # dass output_csv kuerzer ist als input_csv). einsatzplan/optimizer_running bleiben bewusst auf
    # den UNGEKUERZTEN Daten berechnet - _compute_einsatzplan_summary filtert "Heute" ohnehin schon
    # selbst auf noch nicht vergangene Stunden.
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    skip = max(0, int((now_hour - start).total_seconds() // 3600))
    labels, pv_generation, p_buy, temperature = labels[skip:], pv_generation[skip:], p_buy[skip:], temperature[skip:]
    output_labels, t_i_target, t_i, t_hw, soc_b, soc_ev = (
        output_labels[skip:], t_i_target[skip:], t_i[skip:], t_hw[skip:], soc_b[skip:], soc_ev[skip:])
    base_cost, base_usage = base_cost[skip:], base_usage[skip:]
    base_t_i, base_t_hw, base_soc_b, base_soc_ev = base_t_i[skip:], base_t_hw[skip:], base_soc_b[skip:], base_soc_ev[skip:]
    opt_cost, opt_usage, opt_grid_import = opt_cost[skip:], opt_usage[skip:], opt_grid_import[skip:]

    # Ist-Werte fuer die Stromkosten-/Stromverbrauch-Vergleichscharts (Nutzer-Vorgabe): fuer heute
    # bereits abgelaufene Stunden eine einzelne durchgezogene "Ist"-Linie statt der beiden
    # Prognose-Linien (opt/base ergeben fuer die Vergangenheit keinen Sinn mehr). Quelle ist das
    # Energie-Archiv (energy_archive.finalize_hour/_household_usage_kwh) statt "Verbrauch x
    # Strompreis" direkt aus der Sensor-Historie zu bilden - das Archiv verrechnet den tatsaechlichen
    # Netzbezug/die Einspeisung bereits zeitgewichtet mit dem damaligen Strompreis UND beruecksichtigt
    # den PV-Eigenverbrauchsanteil (dieselbe Methodik wie costsbase/costsopt), eine reine
    # Verbrauch-mal-Preis-Rechnung wuerde das ignorieren. comparison_labels/actual_*/opt_*/base_* sind
    # bewusst eigene Felder (nicht 'labels'/'output_labels' wiederverwendet) - andere Charts lesen
    # diese unveraendert "ab jetzt", nur die Vergleichscharts brauchen die Mitternacht-Verankerung.
    midnight_utc = _hour_floor(_local_now().replace(hour=0)).astimezone(timezone.utc)
    history_hour_count = max(0, int((now_hour - midnight_utc).total_seconds() // 3600))
    history_hours = [midnight_utc + timedelta(hours=i) for i in range(history_hour_count)]
    archive_by_hour = {}
    if history_hours:
        backfill_missing_actual_hours()  # Luecken der heutigen Ist-Linie schliessen (gedrosselt, siehe dort)
        try:
            archive_rows = energy_archive.query_summary(
                "hourly", energy_archive.hour_key(midnight_utc), energy_archive.hour_key(now_hour))
            archive_by_hour = {r["period"]: r for r in archive_rows}
        except Exception as e:
            print("[Shyft] Ist-Verbrauch/-Kosten (Vergleichscharts) konnten nicht geladen werden:", repr(e))
    actual_cost = [(archive_by_hour.get(energy_archive.hour_key(h)) or {}).get("actual_cost_eur") for h in history_hours] + [None] * len(opt_cost)
    actual_usage = [(archive_by_hour.get(energy_archive.hour_key(h)) or {}).get("actual_usage_kwh") for h in history_hours] + [None] * len(opt_usage)
    comparison_labels = [h.isoformat() for h in history_hours] + output_labels
    comparison_opt_cost = [None] * history_hour_count + opt_cost
    comparison_opt_usage = [None] * history_hour_count + opt_usage
    comparison_opt_grid_import = [None] * history_hour_count + opt_grid_import
    comparison_base_cost = [None] * history_hour_count + base_cost
    comparison_base_usage = [None] * history_hour_count + base_usage

    return jsonify({
        "status": "success",
        "labels": labels,
        "pv_generation": pv_generation,
        "p_buy": p_buy,
        "temperature": temperature,
        "output_labels": output_labels,
        "t_i_target": t_i_target,
        "t_i": t_i,
        "t_hw": t_hw,
        "soc_b": soc_b,
        "soc_ev": soc_ev,
        "base_cost": base_cost,
        "base_usage": base_usage,
        "base_t_i": base_t_i,
        "base_t_hw": base_t_hw,
        "base_soc_b": base_soc_b,
        "base_soc_ev": base_soc_ev,
        "base_end_value": base_end_value,
        "opt_end_value": opt_end_value,
        "opt_cost": opt_cost,
        "opt_usage": opt_usage,
        "cost_summary": cost_summary,
        "usage_summary": usage_summary,
        "comparison_labels": comparison_labels,
        "comparison_opt_cost": comparison_opt_cost,
        "comparison_opt_usage": comparison_opt_usage,
        "comparison_opt_grid_import": comparison_opt_grid_import,
        "comparison_base_cost": comparison_base_cost,
        "comparison_base_usage": comparison_base_usage,
        "actual_cost": actual_cost,
        "actual_usage": actual_usage,
        "einsatzplan": einsatzplan,
        "optimizer_running": _optimizer_result_pending(creation_date_ms),
    })


# Unterhalb dieser Schwelle gilt eine Summe als "praktisch null" (Rundungsrauschen aus dem
# Optimierer) - Division dagegen wird als nicht sinnvoll behandelt (Frontend zeigt dann "-").
EINSATZPLAN_ZERO_THRESHOLD = 1e-6


def _local_day_offset(hour_start_utc):
    "0 = heute, 1 = morgen, 2+/negativ = ausserhalb - in der lokalen Zeitzone des Addons (dieselbe, in der auch Home Assistant laeuft)."
    today_local = _local_now().date()
    hour_local_date = hour_start_utc.astimezone(get_ha_timezone()).date()
    return (hour_local_date - today_local).days


def _opt_ev_end_kwh(input_csv, output_csv):
    """Ladestand des E-Autos (kWh) nach der letzten Stunde im Optimierer-Plan - Ziel fuer den Base Case (siehe
    base_case.compute_base_case, ev_end_target_kwh): beide Szenarien muessen am Ende denselben Ladestand haben, sonst
    stehen die Netzkosten eines Optimierers, der das Auto fuer p_min auffuellt, gegen einen Base Case, der es leer
    zuruecklaesst. None, wenn nicht berechenbar (kein Output, kein Auto)."""
    if not input_csv or not output_csv:
        return None
    try:
        input_rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
        output_rows = list(csv.DictReader(io.StringIO(output_csv)))
        terms = _opt_end_value_terms(input_rows, output_rows)
        end_kwh = (terms or {}).get("soc_ev_kwh_end")
        return end_kwh if end_kwh is not None and end_kwh > 0 else None
    except Exception as e:
        print("[Shyft] Optimierer-Endstand des E-Autos nicht berechenbar:", repr(e))
        return None


def _opt_end_value_terms(input_rows, output_rows):
    """Debug-Gegenstueck zu base_case "endValue": Endzustaende des OPTIMIERERS nach der letzten Stunde
    samt der Endbedingungen aus run_SHEMS.jl. Der Julia-Output enthaelt nur die Zustaende zu Beginn jeder
    Stunde (SOC_x[1:h_end]); der Endzustand wird ueber dieselben Bilanzgleichungen nachgerechnet
    (Batterie :177, EV :232). Raumtemperatur nur als Naeherung (T_i der letzten Stunde). Der Base Case
    erfuellt dieselben Endbedingungen (Batterie >= 0,9*Start, Warmwasser >= Start, EV-Norm), siehe
    base_case.py - dieser Block dient dem direkten Vergleich der beiden Endzustaende. Aendert weder opt_cost
    noch die Ersparnis-Berechnung. None, wenn nicht berechenbar."""
    if not input_rows or not output_rows:
        return None
    try:
        p0 = input_rows[0]
        last = output_rows[-1]
        n = len(output_rows)
        b_max = _safe_float(p0.get("b_soc_max_kWh"))
        b_start = min(b_max, _safe_float(p0.get("SOC_b_0_percent")) / 100.0 * b_max)
        b_min = _safe_float(p0.get("b_soc_min")) / 100.0 * b_max
        charge_in = sum(_safe_float(last.get(k)) for k in ("PV_B", "GR_B", "CO_B"))
        charge_out = sum(_safe_float(last.get(k)) for k in ("B_DE", "B_HP", "B_OD", "B_EV"))
        b_end = ((1 - base_case.B_LOSS) * _safe_float(last.get("SOC_B")) / 100.0 * b_max
                 + base_case.B_ETA * charge_in - charge_out / base_case.B_ETA)
        ev_size = _safe_float(p0.get("ev_b_size"))
        ev_start = _safe_float(p0.get("ev_soc_0")) * ev_size
        d_ev_last = _safe_float(input_rows[n - 1].get("d_ev_kwh")) if n - 1 < len(input_rows) else 0.0
        plugged = _safe_float(last.get("ev_plugged"))
        ev_end = (_safe_float(last.get("SOC_EV")) * ev_size * (1 - base_case.EV_LOSS)
                  + base_case.EV_ETA * _safe_float(last.get("EV_sum")) * plugged
                  - base_case.EV_FIXED_LOSS_KWH * plugged - d_ev_last)
        return {
            "soc_b_kwh_start": round(b_start, 4), "soc_b_kwh_target": round(max(0.9 * b_start, b_min), 4),
            "soc_b_kwh_end": round(b_end, 4),
            "soc_ev_kwh_start": round(ev_start, 4), "soc_ev_kwh_end": round(ev_end, 4),
            "t_i_start": round(_safe_float(p0.get("T_i_0")), 3), "t_i_end_approx": round(_safe_float(last.get("T_i")), 3),
            "t_hw_start": round(_safe_float(p0.get("T_hw_0")), 3), "t_hw_last_hour_start": round(_safe_float(last.get("T_HW")), 3),
        }
    except Exception as e:
        print("[Shyft] Optimierer-Endzustand nicht berechenbar:", repr(e))
        return None


def _series_day_split(values, start):
    """Summe gesamt / heute / morgen einer stuendlichen Reihe ab 'start' (Stunde i -> start + i h),
    in der lokalen Addon-Zeitzone. 'total' deckt den gesamten Zeitraum ab (auch Stunden jenseits
    von morgen), heute/morgen nur die jeweiligen Kalendertage - wie bei der PV-Prognose-Zusammen-
    fassung im Chart."""
    total = today = tomorrow = 0.0
    for i, v in enumerate(values):
        fv = _safe_float(v)
        total += fv
        off = _local_day_offset(start + timedelta(hours=i))
        if off == 0:
            today += fv
        elif off == 1:
            tomorrow += fv
    return {"total": round(total, 4), "today": round(today, 4), "tomorrow": round(tomorrow, 4)}


def _plan_hour_energy(row, pv_value):
    """Eine Plan-Stunde (output_csv-Zeile) als Energie-/Geldfluesse fuer _compute_einsatzplan_kpis. Fehlen die PV-Fluss-Spalten
    (aeltere Laeufe), gilt als PV-Nutzung die Prognose pv_value, davon wird der nicht im Haus verbrauchte Teil als eingespeist gezaehlt."""
    usage = _safe_float(row.get("X_sum"))
    purchased = max(0.0, _safe_float(row.get("GR_sum")))
    if row.get("PV_sum_44") not in (None, "") and row.get("PV_GR") not in (None, ""):
        pv_used = _safe_float(row.get("PV_sum_44"))
        pv_fed = max(0.0, _safe_float(row.get("PV_GR")))
    else:
        pv_used = pv_value
        pv_fed = pv_used - max(0.0, min(usage - purchased, pv_used))
    return {"usage": usage, "purchased": purchased, "cost": _safe_float(row.get("costs_opt")),
            "revenue": _safe_float(row.get("profits_opt")), "pv_used": pv_used, "pv_fed": pv_fed}


def _compute_einsatzplan_kpis(hours):
    """Kennzahlen fuer eine Liste von Stunden (siehe _plan_hour_energy / _actual_hour_flows: je Stunde usage, purchased, cost, revenue,
    pv_used, pv_fed; cost/revenue/pv_fed duerfen None sein, wenn nicht ermittelbar) - Basis der Heute/Morgen-Kacheln in
    _compute_einsatzplan_summary. Plan-Stunden stammen aus output_csv (X_sum/GR_sum/costs_opt/profits_opt sind Pro-Stunde-Spalten, siehe
    OptimizerOutputHeader.java), vergangene Stunden aus den gemessenen Ist-Werten.

    GR_sum ist laut Optimierer (run_SHEMS.jl: "net load / feed in from / to the grid") ein NETTO-
    Wert und wird in Stunden mit Netzeinspeisung negativ. Fuer ø Netzstrom UND Autarkie wird jede
    Stunde mit Einspeisung (negativer GR_sum) auf 0 gesetzt, d.h. Einspeisung wird gar nicht
    beruecksichtigt und nicht gegen Bezug gegengerechnet (Nutzer-Vorgabe):
      - Kosten (EUR) = Summe(Netzbezug * Strompreis) - Summe(Einspeisung * Verkaufspreis); negativ = Ertrag. Plan: costs_opt - profits_opt
        je Stunde, Ist: gemessener Bezug/gemessene Einspeisung mal Preis der Stunde.
      - Stromverbrauch (kWh) = Summe(Verbrauch)
      - o Netzstrom (Cent/kWh): NUR tatsaechlich eingekaufter (positiver) Netzstrom zaehlt -
        eingespeister Strom wird fuer diese Kennzahl ignoriert (nicht gegengerechnet), pro Stunde
        bei 0 gekappt. "-" wenn gar keine Energie eingekauft wurde (z.B. 100% Autarkie).
      - Autarkie (%) = (Summe(Verbrauch) - Summe(eingekaufter Netzenergie)) / Summe(Verbrauch) * 100 -
        eingekaufte Netzenergie pro Stunde bei 0 gekappt (Einspeisung ignoriert). Dadurch
        von Natur aus zwischen 0% und 100%: kein Deckel noetig, aber Netzladen des Hausspeichers
        kann die Kennzahl bis auf 0% druecken (dessen Bezug steckt in GR_sum, nicht in X_sum).
      - Eigenverbrauch (%) = (1 - Summe(PV -> Netz) / Summe(PV-Nutzung)) * 100 - die uebliche Eigenverbrauchsquote:
        der Anteil der tatsaechlich genutzten PV-Erzeugung, der NICHT ins Netz eingespeist wird (Plan: PV_GR bzw.
        PV_sum_44 = alle PV-Fluesse: Haus, Batterie, Waermepumpe, Zusatzgeraet, Auto, Netz; Ist: Einspeisung gedeckelt auf die
        PV-Erzeugung der Stunde). PV, die in die Batterie geladen wird, zaehlt damit sofort als Eigenverbrauch.
      - Stromertrag (EUR) = Summe(Einspeiseerloes) - der Verguetungserloes aus Netzeinspeisung, im Plan direkt
        vom Optimierer berechnet (profits_opt), im Ist Einspeisung mal Einspeisepreis der Stunde."""
    if not hours:
        return {"kosten_eur": None, "stromverbrauch_kwh": None, "netzstrom_preis_cent": None, "autarkie_pct": None,
                "eigenverbrauch_pct": None, "stromertrag_eur": None}

    x_sum = sum(h["usage"] for h in hours)
    gr_purchased_sum = sum(h["purchased"] for h in hours)
    priced = [h for h in hours if h["cost"] is not None]
    priced_purchased_sum = sum(h["purchased"] for h in priced)
    costs_sum = sum(h["cost"] for h in priced)
    profits_sum = sum(h["revenue"] for h in hours if h["revenue"] is not None)
    with_pv = [h for h in hours if h["pv_fed"] is not None]

    netzstrom_preis_cent = None
    if priced_purchased_sum > EINSATZPLAN_ZERO_THRESHOLD:
        netzstrom_preis_cent = round(costs_sum / priced_purchased_sum * 100, 1)

    autarkie_pct = None
    if x_sum > EINSATZPLAN_ZERO_THRESHOLD:
        autarkie_pct = round(max(0.0, (x_sum - gr_purchased_sum) / x_sum * 100))

    # Anders als bei Netzstrom-Preis/Autarkie ist "keine PV-Erzeugung" hier kein undefinierter Fall,
    # sondern eindeutig 0% Eigenverbrauch (von nichts kann nichts selbst verbraucht worden sein) -
    # deshalb 0 statt None/"-".
    eigenverbrauch_pct = 0
    pv_used_sum = sum(h["pv_used"] for h in with_pv)
    if pv_used_sum > EINSATZPLAN_ZERO_THRESHOLD:
        pv_fed_in_sum = sum(h["pv_fed"] for h in with_pv)
        eigenverbrauch_pct = round(max(0.0, min(100.0, (1 - pv_fed_in_sum / pv_used_sum) * 100)))

    # Kosten = Netzbezug mal Strompreis MINUS Einspeiseerloes (negativ = Ertrag). Stunden ohne ermittelbaren Preis zaehlen nicht mit;
    # ohne eine einzige bepreiste Stunde gibt es keine Kennzahl.
    # Archivierte Ist-Stunden bringen ihre viertelstundengenau abgerechneten Netto-Kosten mit ("net_cost").
    net_hours = [h["net_cost"] if h.get("net_cost") is not None else h["cost"] - (h["revenue"] or 0.0)
                 for h in hours if h.get("net_cost") is not None or h["cost"] is not None]
    # HINWEIS (Gaskosten): costs_opt (Plan) enthaelt bei Anlagen mit BHKW/Gas (Spalten CO_*) vermutlich auch die Gaskosten, die Ist-Kosten aus den Sensordaten
    # nicht. Fuer Anlagen ohne BHKW irrelevant; sollte der Unterschied relevant werden, den Plan hier auf Netzbezug * p_buy - Einspeiseerloes beschraenken.
    kosten_eur = round(sum(net_hours), 2) if net_hours else None

    return {
        "kosten_eur": kosten_eur,
        "stromverbrauch_kwh": round(x_sum, 1),
        "netzstrom_preis_cent": netzstrom_preis_cent,
        "autarkie_pct": autarkie_pct,
        "eigenverbrauch_pct": eigenverbrauch_pct,
        "stromertrag_eur": round(profits_sum, 2),
    }


# Gemessene Energie vergangener Stunden (nie wieder veraenderlich, sobald die Stunde um ist) - je hour_key (Abrufzeit, Ergebnis); ein
# Ergebnis None (Sensordaten fehlen) wird nach EINSATZPLAN_ACTUAL_RETRY_SECONDS erneut versucht.
_einsatzplan_actual_cache = {}
EINSATZPLAN_ACTUAL_RETRY_SECONDS = 600


def _actual_hour_energy(hour_start_utc, archive_by_hour, pv_by_hour):
    """Gemessene Energie einer abgeschlossenen Stunde: Verbrauch, Netzbezug/-einspeisung und PV-Erzeugung (alles kWh). Quelle ist das
    Energie-Archiv (siehe finalize_completed_hour_periodically/record_pv_forecast_accuracy); fehlt dort etwas (Stunde nie archiviert),
    wird es aus der Home-Assistant-Historie berechnet. None, wenn Verbrauch oder Netzbezug/-einspeisung nicht ermittelbar sind."""
    key = energy_archive.hour_key(hour_start_utc)
    cached = _einsatzplan_actual_cache.get(key)
    if cached is not None and (cached[1] is not None or time.time() - cached[0] < EINSATZPLAN_ACTUAL_RETRY_SECONDS):
        return cached[1]
    row = archive_by_hour.get(key) or {}
    usage, imp, exp = row.get("actual_usage_kwh"), row.get("actual_import_kwh"), row.get("actual_export_kwh")
    pv = (pv_by_hour.get(key) or {}).get("actual_kw")
    end = hour_start_utc + timedelta(hours=1)
    if usage is None:
        usage = _household_usage_kwh(hour_start_utc, end)
    if imp is None or exp is None:
        imp, exp = _grid_import_export_kwh(hour_start_utc, end)
    if pv is None:
        pv = _sensor_history_kwh("photovoltaic_powerflow_pv", hour_start_utc, end)[0]
    result = None
    if usage is not None and imp is not None and exp is not None:
        result = {"usage": usage, "import": imp, "export": exp, "pv": pv}
    _einsatzplan_actual_cache[key] = (time.time(), result)
    return result


def _price_sell_quarters(config, base_utc, hours):
    "Einspeisepreis (EUR/kWh) je VIERTELSTUNDE (4*hours Werte) ab base_utc gemaess Einspeise-Modus der Konfiguration; None, wenn nicht ermittelbar."
    mode = electricity_sell_mode(config)
    if mode == ELECTRICITY_SELL_MODE_NONE:
        return [0.0] * (hours * 4)
    if mode == ELECTRICITY_SELL_MODE_DIRECT_MARKETING:
        return compute_price_sell_quarters(config, base_utc, hours)
    try:
        sell_cent = config.get("electricitySellCent")
        return [float(sell_cent) / 100.0] * (hours * 4) if sell_cent not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _price_sell_hourly(config, base_utc, hours):
    "Einspeisepreis (EUR/kWh) je Stunde ab base_utc gemaess Einspeise-Modus der Konfiguration (siehe sync_site_data; Durchschnitt der Viertelstundenpreise); None, wenn nicht ermittelbar."
    return _average_quarters_to_hours(_price_sell_quarters(config, base_utc, hours))


def _local_day_hours(day_offset):
    "Anzahl Stunden des lokalen Kalendertags (heute + day_offset) - 24, an Zeitumstellungen 23 bzw. 25."
    tz = get_ha_timezone()
    day = _local_now().date() + timedelta(days=day_offset)
    next_day = day + timedelta(days=1)
    day_start = datetime(day.year, day.month, day.day, tzinfo=tz)
    day_end = datetime(next_day.year, next_day.month, next_day.day, tzinfo=tz)
    return round((day_end.astimezone(timezone.utc) - day_start.astimezone(timezone.utc)).total_seconds() / 3600)


def _actual_hour_flows(hours_utc, midnight_utc, config):
    """Ist-Stunden fuer _compute_einsatzplan_kpis: {hour_start_utc: {usage, purchased, cost, revenue, pv_used, pv_fed}}. cost/revenue aus
    Netzbezug/-einspeisung mal Strom-/Einspeisepreis der Stunde (None, wenn der Preis fehlt); Stunden ohne ermittelbare Messwerte fehlen."""
    if not hours_utc or is_demo_mode():
        return {}
    first_key, end_key = energy_archive.hour_key(hours_utc[0]), energy_archive.hour_key(hours_utc[-1] + timedelta(hours=1))
    archive_by_hour, pv_by_hour = {}, {}
    try:
        archive_by_hour = {r["period"]: r for r in energy_archive.query_summary("hourly", first_key, end_key)}
        pv_by_hour = {r["hour_start_utc"]: r for r in energy_archive.query_pv_hours(first_key)}
    except Exception as e:
        print("[Shyft] Einsatzplan: Energie-Archiv konnte nicht gelesen werden:", repr(e))
    count = int((hours_utc[-1] - midnight_utc).total_seconds() // 3600) + 1
    try:
        buy = compute_price_buy_array(config, midnight_utc, count)
        sell = _price_sell_hourly(config, midnight_utc, count)
    except Exception as e:
        print("[Shyft] Einsatzplan: Preise vergangener Stunden nicht ermittelbar:", repr(e))
        buy = sell = None
    result = {}
    for hour in hours_utc:
        energy = _actual_hour_energy(hour, archive_by_hour, pv_by_hour)
        if energy is None:
            continue
        idx = int((hour - midnight_utc).total_seconds() // 3600)
        buy_price = buy[idx] if buy and idx < len(buy) else None
        sell_price = sell[idx] if sell and idx < len(sell) else None
        pv = energy["pv"]
        result[hour] = {
            "usage": energy["usage"], "purchased": energy["import"],
            "cost": None if buy_price is None else energy["import"] * buy_price,
            "revenue": None if sell_price is None else energy["export"] * sell_price,
            "pv_used": pv or 0.0, "pv_fed": None if pv is None else min(energy["export"], pv),
            # Netto-Ist-Kosten der Stunde aus dem Archiv: viertelstundengenau abgerechnet (siehe _effective_hour_prices) - genauer als Stundenenergie * Stundenpreis
            "net_cost": (archive_by_hour.get(energy_archive.hour_key(hour)) or {}).get("actual_cost_eur"),
        }
    return result


def _compute_einsatzplan_summary(output_rows, pv_generation, creation_date_ms, start, temperature=None):
    """Fasst Ist und Plan zur "Einsatzplan"-Karte im Dashboard-Tab zusammen: Kennzahlen (siehe _compute_einsatzplan_kpis) fuer "heute" und
    "morgen" (jeweils die vollen 24 Stunden der lokalen Zeitzone). "Heute" besteht aus den Ist-Werten der bereits abgeschlossenen Stunden
    (siehe _actual_hour_flows) und ab der laufenden Stunde aus dem Plan des letzten Optimierungslaufs (output_csv); "morgen" komplett aus dem
    Plan und fehlt (None), wenn der Plan nicht den ganzen Tag abdeckt. Deckt der Plan den heutigen Tag nicht bis zum Ende ab, reicht "heute"
    nur bis zum Planende - "heute_bis_hour" ist dann die (lokale) Stunde, bis zu der gerechnet wurde (sonst None). Gibt None zurueck (Karte
    bleibt im Frontend verborgen), wenn der Plan keine Stunde ab jetzt enthaelt.

    Der Lauf beginnt an der Stunde seiner Erstellung; ist er schon ein paar Stunden alt, sind die ersten Zeilen laengst Vergangenheit. Als
    Plan zaehlen deshalb nur die Stunden ab der aktuellen Stunde (inkl. der laufenden); "hours" ist genau diese verbleibende Stundenzahl.
    Fuer eine vergangene Stunde ohne ermittelbare Messwerte springt der damalige Plan-Wert ein (soweit der Lauf so weit zurueckreicht)."""
    now_hour = _hour_floor(datetime.now(timezone.utc))
    elapsed = max(0, int((now_hour - start).total_seconds() // 3600))
    plan_rows = output_rows[elapsed:]
    hours = len(plan_rows)
    if hours == 0:
        return None
    plan_start = start + timedelta(hours=elapsed)

    midnight_utc = _hour_floor(_local_now().replace(hour=0)).astimezone(timezone.utc)
    past_hours_utc = [midnight_utc + timedelta(hours=i) for i in range(max(0, int((now_hour - midnight_utc).total_seconds() // 3600)))]
    actual = _actual_hour_flows(past_hours_utc, midnight_utc, _read_current_config())

    heute, morgen = [], []
    for hour in past_hours_utc:
        if hour in actual:
            heute.append(actual[hour])
            continue
        idx = int((hour - start).total_seconds() // 3600)
        if 0 <= idx < len(output_rows):
            heute.append(_plan_hour_energy(output_rows[idx], pv_generation[idx] if idx < len(pv_generation) else 0.0))
    heute_plan_hours = 0
    last_heute_hour = None
    past_flows = list(heute)  # vergangene Stunden von heute (Ist, sonst Plan-Ersatz) - Basis der Fossil-Quote
    plan_flows_all, plan_idx_all, plan_idx_today, plan_idx_tomorrow = [], [], [], []
    for i, row in enumerate(plan_rows):
        hour = plan_start + timedelta(hours=i)
        offset = _local_day_offset(hour)
        pv_index = elapsed + i
        flows = _plan_hour_energy(row, pv_generation[pv_index] if pv_index < len(pv_generation) else 0.0)
        plan_flows_all.append(flows)
        plan_idx_all.append(pv_index)
        if offset == 0:
            plan_idx_today.append(pv_index)
        elif offset == 1:
            plan_idx_tomorrow.append(pv_index)
        if offset == 0:
            heute.append(flows)
            heute_plan_hours += 1
            last_heute_hour = hour
        elif offset == 1:
            morgen.append(flows)

    heute_bis_hour = None
    if heute_plan_hours < _local_day_hours(0) - len(past_hours_utc) and last_heute_hour is not None:
        heute_bis_hour = (last_heute_hour + timedelta(hours=1)).astimezone(get_ha_timezone()).hour
    fossil = None
    try:
        config = _read_current_config()
        temps = temperature or []
        past_usage = sum(h["usage"] for h in past_flows)
        today_flows = past_flows + [f for f, idx in zip(plan_flows_all, plan_idx_all) if idx in plan_idx_today]
        morgen_flows = [f for f, idx in zip(plan_flows_all, plan_idx_all) if idx in plan_idx_tomorrow]

        def fossil_for(flows, idx_list, usage):
            cent = _compute_einsatzplan_kpis(flows)["netzstrom_preis_cent"]
            return _compute_fossil_summary(output_rows, temps, idx_list, usage, None if cent is None else cent / 100.0, config)
        fossil_heute = fossil_for(today_flows, plan_idx_today, past_usage)
        if fossil_heute is not None:
            fossil_morgen = fossil_for(morgen_flows, plan_idx_tomorrow, 0.0) if len(morgen) >= _local_day_hours(1) else None
            if fossil_heute.get("demo"):
                fossil_morgen = dict(fossil_heute, savings_eur=4.87)
            fossil = {"heute": fossil_heute, "morgen": fossil_morgen}
            if not fossil_heute.get("demo"):
                # Analyse-Tab: Tageswert (vergangene Stunden + restlicher Plan von HEUTE), siehe energy_archive.record_fossil_savings_snapshot
                energy_archive.record_fossil_savings_snapshot(_local_now().date().isoformat(), fossil_heute["savings_eur"])
    except Exception as e:
        print("[Shyft] Fossil-Vergleich fehlgeschlagen:", repr(e))
    return {
        "creation_date": creation_date_ms,
        "hours": hours,
        "heute": _compute_einsatzplan_kpis(heute),
        "heute_bis_hour": heute_bis_hour,
        "morgen": _compute_einsatzplan_kpis(morgen) if len(morgen) >= _local_day_hours(1) else None,
        "fossil": fossil,
    }


def _hour_floor(dt):
    return dt.replace(minute=0, second=0, microsecond=0)


def _read_future_pv_forecast_by_hour():
    "Die normale, stuendlich ueberschriebene Prognose (siehe DASHBOARD_CACHE_PATH) als {Stunde (lokal): kW} - liefert i.d.R. ab 'jetzt' vorwaerts."
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        return {}
    input_csv = cache.get("input_csv")
    creation_date_ms = cache.get("creation_date")
    if not input_csv or creation_date_ms is None:
        return {}
    start_utc = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    try:
        rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
    except Exception:
        return {}
    result = {}
    for i, row in enumerate(rows):
        hour_local = _hour_floor((start_utc + timedelta(hours=i)).astimezone(get_ha_timezone()))
        result[hour_local] = _safe_float(row.get("PV_generation"))
    return result


@app.route("/diagnostics/pv-forecast", methods=["GET"])
def readPvForecastDiagnostics():
    """Diagnose der PV-Prognose: die zuletzt an den Server gesendeten Listen (PV, Temperatur, Einstrahlung, m2-Profil, Stand des Wetter-Caches) und die Ergebnisse
    des Vergleichs mit dem jeweils zurueckgekommenen Optimierer-Input (siehe pv_forecast.record_sync/diagnose_input). ?syncs=N / ?diagnoses=N begrenzen die Anzahl
    (Standard 3 bzw. 10, neueste zuletzt)."""
    syncs = request.args.get("syncs", default=3, type=int)
    diagnoses = request.args.get("diagnoses", default=10, type=int)
    return jsonify({
        "status": "success",
        "syncs": pv_forecast.read_jsonl(pv_forecast.PV_SYNC_LOG_PATH, limit=syncs) if syncs > 0 else [],
        "diagnoses": pv_forecast.read_jsonl(pv_forecast.PV_DIAGNOSE_LOG_PATH, limit=diagnoses) if diagnoses > 0 else [],
    })


@app.route("/dashboard/pv-forecast-vs-actual", methods=["GET"])
def readPvForecastVsActual():
    """Eine gemeinsame stundenweise Zeitachse ab 0 Uhr (lokale Zeit) fuer den Prognose-vs-Ist-
    Vergleich im PV-Leistung-Chart: 'forecast' kombiniert den fuer HEUTE aufgezeichneten Prognose-
    Snapshot (siehe _maybe_freeze_pv_forecast_snapshot - vergangene Stunden darin sind eingefroren
    auf die letzte Prognose vor ihrem Eintritt, noch bevorstehende Stunden bekommen bei jedem Sync
    die aktuellste Prognose nachgetragen) mit der normalen, laufend aktualisierten Prognose (fuer
    alles ab morgen); fehlt eine fruehe Stunde von heute darin (Snapshot deckt sie noch nicht ab,
    z.B. nach einem Neustart), wird sie aus dem aktuellen Wetter-Cache rekonstruiert (siehe
    pv_forecast.compute_site_weather_fields - open-meteo liefert bei jedem Abruf auch rueckwirkende
    Tage, der Cache deckt fruehe Stunden von heute also i.d.R. schon ab, auch wenn der Snapshot es
    (noch) nicht tut). 'actual' sind die stundenweise gemittelten tatsaechlichen Messwerte fuer
    JEDE BEREITS VOLLSTAENDIG VERGANGENE Stunde von heute (keine Ist-Werte fuer die Zukunft UND
    keiner fuer die gerade laufende Stunde - deren Mittel wuerde aus nur 1-2 der ueblichen ~4
    Viertelstunden-Messpunkte bestehen und waere gegen die Voll-Stunden-Prognose nicht vergleichbar,
    ausserdem besonders anfaellig fuer einzelne Ausreisser des PV-Sensors). Fehlende Werte je Stunde
    sind null, nicht ausgelassen - hält beide Reihen synchron zur selben labels-Achse, wie es das
    Frontend zum Zeichnen zweier Linien braucht."""
    config = _read_current_config()
    entity_id = config.get("sensorMappings", {}).get("photovoltaic_powerflow_pv", "")

    today_local = date.today().isoformat()
    snapshot = _read_pv_forecast_snapshot()
    today_forecast_by_hour = {}
    if snapshot and snapshot.get("date") == today_local:
        for label, value in zip(snapshot.get("labels", []), snapshot.get("pv_generation", [])):
            try:
                today_forecast_by_hour[_hour_floor(datetime.fromisoformat(label).astimezone(get_ha_timezone()))] = value
            except ValueError:
                continue

    future_forecast_by_hour = _read_future_pv_forecast_by_hour()

    actual_by_hour = {}
    if entity_id:
        now_local = _local_now()
        midnight_local = _hour_floor(now_local.replace(hour=0))
        # Die gerade laufende Stunde bekommt bewusst NIE einen "Ist"-Wert (weder aus Messpunkten
        # noch aus dem Nacht-Fallback unten) - siehe Docstring: ihr Mittel waere aus zu wenigen
        # Messpunkten gebildet und mit der Voll-Stunden-Prognose nicht vergleichbar.
        current_hour_key = _hour_floor(now_local)
        try:
            events = homeassistant_adapter.load_power_history(entity_id, midnight_local, now_local)
            sums, counts = {}, {}
            for event in events:
                try:
                    value = float(event.state)
                except (ValueError, TypeError):
                    continue  # z.B. "unknown"/"unavailable" - diesen Messpunkt auslassen
                hour_local = _hour_floor(event.last_changed.astimezone(get_ha_timezone()))
                sums[hour_local] = sums.get(hour_local, 0) + value
                counts[hour_local] = counts.get(hour_local, 0) + 1
            actual_by_hour = {hour: sums[hour] / counts[hour] for hour in sums if hour < current_hour_key}
        except Exception as e:
            print("[Shyft] PV-Ist-Werte konnten nicht geladen werden:", repr(e))

        # Nachts liefert der PV-Sensor oft ueberhaupt keine neuen Events (der Wechselrichter meldet
        # sich schlafend gar nicht mehr, statt weiter "0" zu senden) - ohne Fallback bliebe die
        # Ist-Kurve dann bis zum ersten Morgen-Event komplett leer, statt (korrekt) bei 0 zu stehen.
        # WICHTIG: hier NICHT den letzten bekannten (evtl. noch positiven) Wert vorwaerts fortfuehren
        # (siehe _forward_fill_hourly - das waere fuer einen Zustand wie Wallbox-Status/SOC richtig,
        # der sich zwischen Events tatsaechlich nicht aendert, fuer eine Leistungsmessung aber Unsinn:
        # "keine neuen Events mehr" heisst hier "Anlage produziert nichts mehr", nicht "Leistung
        # eingefroren bei ihrem letzten Wert"). Jede bereits VOLLSTAENDIG vergangene Stunde ohne
        # echten Messwert wird deshalb direkt auf 0 gesetzt statt auf den letzten bekannten Zustand -
        # die laufende Stunde (hour_cursor < current_hour_key stoppt davor) bleibt aussen vor.
        hour_cursor = midnight_local
        while hour_cursor < current_hour_key:
            hour_key = _hour_floor(hour_cursor)
            actual_by_hour.setdefault(hour_key, 0.0)
            hour_cursor += timedelta(hours=1)

    midnight_local = _hour_floor(_local_now().replace(hour=0))
    candidate_hours = set(today_forecast_by_hour) | set(future_forecast_by_hour) | set(actual_by_hour)
    all_hours = {h for h in candidate_hours if h >= midnight_local}
    if not all_hours:
        return jsonify({"status": "success", "labels": [], "forecast": [], "actual": []})

    hour_count = int((max(all_hours) - midnight_local).total_seconds() // 3600) + 1
    labels, forecast, actual = [], [], []
    for i in range(hour_count):
        hour = midnight_local + timedelta(hours=i)
        labels.append(hour.isoformat())
        forecast.append(today_forecast_by_hour.get(hour, future_forecast_by_hour.get(hour)))
        actual.append(actual_by_hour.get(hour))

    # Fruehe Stunden vor dem allerersten Sync des Tages auffuellen (siehe
    # _maybe_freeze_pv_forecast_snapshot: bekommt der Snapshot sein erstes input_csv erst nach 0 Uhr,
    # z.B. nach einem Neustart, gibt es fuer die Stunden davor dort technisch nie eine echte Prognose
    # - ein Fetch kann nicht rueckwirkend fuer eine schon vergangene Stunde geliefert werden).
    # Anders als bei input_csv gilt das aber NICHT fuer die Wetterdaten selbst: open-meteo liefert
    # bei jedem Abruf auch OPEN_METEO_PAST_DAYS Tage rueckwirkend (siehe fetch_weather), der aktuelle
    # WEATHER_CACHE_PATH deckt also auch fruehe Stunden von heute bereits ab. compute_site_weather_
    # fields rechnet daraus dieselbe kW-Prognose wie sonst (gleiche Kalibrierung/Formel) - echte,
    # tageszeitabhaengige Werte statt eines konstanten Rueckwaerts-Auffuellens.
    if any(v is None for v in forecast):
        try:
            reconstructed = pv_forecast.compute_site_weather_fields(hour_count, pv_sensor_configured=bool(entity_id))
            reconstructed_pv = [float(v) for v in reconstructed["pvPrediction"].split(",")]
            for i, v in enumerate(forecast):
                if v is None and i < len(reconstructed_pv):
                    forecast[i] = reconstructed_pv[i]
        except Exception as e:
            print("[Shyft] PV-Prognose (rueckwirkend aus Wetterdaten) konnte nicht rekonstruiert werden:", repr(e))

    # Ist-Leistung fortlaufend (5-Minuten-Schritte, kW) zusaetzlich zu den Stundenmittelwerten in 'actual'
    actual_fine = _household_usage_fine_points(config, sensor_key="photovoltaic_powerflow_pv") if entity_id else []
    return jsonify({"status": "success", "labels": labels, "forecast": forecast, "actual": actual,
                    "actualFine": actual_fine, "binMinutes": USAGE_FINE_BIN_MINUTES})


_stitched_forecast_lock = threading.Lock()


def _read_stitched_forecast():
    try:
        with open(STITCHED_FORECAST_PATH, "r") as f:
            data = json.load(f)
        return data if isinstance(data.get("hours"), dict) else {"hours": {}}
    except Exception:
        return {"hours": {}}


def _record_stitched_forecast_run(output_csv, creation_date_ms):
    """Schreibt die Prognose eines neuen Optimierungslaufs in STITCHED_FORECAST_PATH: Zeile 0 des Laufs
    (seine Startstunde, basiert auf Ist-Werten) ist KEINE Prognose und wird nicht geschrieben; die Zeilen
    1.. ueberschreiben ihre Stunden (neuer Lauf = neueste Prognose fuer alles ab der Folgestunde). Aeltere
    Stunden bleiben dadurch auf dem Wert des letzten Laufs vor ihrem Beginn stehen - z.B. Lauf 8:33 setzt
    9:00 ff.; kommt um 9:10 ein Lauf, werden 10:00 ff. neu geschrieben und 9:00 bleibt aus dem 8:33-Lauf.
    Aufgerufen aus _write_dashboard_cache. Behaelt nur Stunden ab heute 0 Uhr (lokal)."""
    if not output_csv or creation_date_ms is None:
        return
    try:
        rows = list(csv.DictReader(io.StringIO(output_csv)))
    except Exception as e:
        print("[Shyft] Prognose-Zusammensetzung: output_csv konnte nicht gelesen werden:", repr(e))
        return
    with _stitched_forecast_lock:
        data = _read_stitched_forecast()
        if data.get("latestRunMs") is not None and creation_date_ms < data["latestRunMs"]:
            return  # aelterer Lauf als der schon eingearbeitete - nicht rueckwirkend ueberschreiben
        hours = data["hours"]
        start_utc = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
        for i, row in enumerate(rows):
            if i == 0:
                continue
            hours[(start_utc + timedelta(hours=i)).isoformat()] = {
                c: (_safe_float(row.get(c)) if row.get(c) not in (None, "") else None) for c in STITCHED_FORECAST_COLUMNS}
        midnight_utc = _hour_floor(_local_now().replace(hour=0)).astimezone(timezone.utc)
        hours = {k: v for k, v in hours.items() if datetime.fromisoformat(k) >= midnight_utc}
        _write_stitched_forecast(creation_date_ms, hours)


def _write_stitched_forecast(latest_run_ms, hours):
    "Atomares Schreiben von STITCHED_FORECAST_PATH - nur unter _stitched_forecast_lock aufrufen."
    try:
        tmp_path = STITCHED_FORECAST_PATH + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump({"latestRunMs": latest_run_ms, "hours": hours}, f)
        os.replace(tmp_path, STITCHED_FORECAST_PATH)
    except Exception as e:
        print("[Shyft] Prognose-Zusammensetzung konnte nicht gespeichert werden:", repr(e))


def _read_future_output_column_by_hour(column, scale=1.0, include_first=False):
    """Prognose einer output_csv-Spalte (SOC_B, T_i, T_HW, SOC_EV, ...) als {Stunde (lokal): Wert} fuer die
    '<Kachel>: Prognose vs. Ist'-Karten - zusammengesetzt (Nutzer-Vorgabe): je Stunde der Wert aus dem
    juengsten Optimierungslauf, der vor Beginn dieser Stunde lief (siehe _record_stitched_forecast_run),
    ueberlagert vom aktuell gecachten Lauf fuer alle Stunden NACH seiner Startstunde (Zeile 0 des Laufs
    basiert auf Ist-Werten und zaehlt nicht als Prognose). scale multipliziert den Rohwert (z.B. 100 fuer
    SOC_EV, das im CSV als 0..1-Anteil steht, nicht als %). include_first=True nimmt auch Zeile 0 (laufende Stunde)
    des aktuell gecachten Laufs mit - nur sinnvoll fuer PLAN-Werte (z.B. T_i_Target), nicht fuer simulierte Zustaende."""
    tz = get_ha_timezone()
    result = {}

    def put(hour_local, value):
        result[hour_local] = value * scale if value is not None else None

    for iso, values in _read_stitched_forecast()["hours"].items():
        if column in values:
            try:
                put(_hour_floor(datetime.fromisoformat(iso).astimezone(tz)), values[column])
            except ValueError:
                continue
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
        output_csv = cache.get("output_csv")
        creation_date_ms = cache.get("creation_date")
        if output_csv and creation_date_ms is not None:
            start_utc = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
            for i, row in enumerate(csv.DictReader(io.StringIO(output_csv))):
                if i == 0 and not include_first:
                    continue
                if row.get(column) in (None, ""):
                    continue  # Spalte fehlt/leer im Lauf (z.B. keine Heizung): kein Wert statt einer erfundenen 0
                put(_hour_floor((start_utc + timedelta(hours=i)).astimezone(tz)), _safe_float(row.get(column)))
    except Exception:
        pass
    return result


def _read_future_battery_soc_forecast_by_hour():
    return _read_future_output_column_by_hour("SOC_B")


def _hourly_state_actual(entity_id, midnight_local, current_hour_local, scale=1.0):
    """Reale Sensorhistorie eines Zustandssensors (Raumtemperatur, Warmwasser-Tank, Auto-SOC) als
    {Stunde (lokal): Wert}, per Forward-Filling (siehe _forward_fill_hourly) inklusive der laufenden
    Stunde - wie bei Ladestand Heimspeicher ist das hier immer ein ZUSTAND, kein Leistungswert, die
    laufende Stunde bekommt deshalb bewusst schon einen Wert (der zuletzt bekannte Stand). scale
    multipliziert den Rohwert (z.B. falls ein Sensor einen 0..1-Anteil statt Prozent liefert)."""
    if not entity_id:
        return {}
    hours = []
    cursor = midnight_local
    while cursor <= current_hour_local:
        hours.append(cursor)
        cursor += timedelta(hours=1)
    result = {}
    try:
        events = homeassistant_adapter.load_entity_history_raw(entity_id, midnight_local, current_hour_local + timedelta(hours=1))
        for hour_dt, state in _forward_fill_hourly(events, hours).items():
            try:
                result[hour_dt] = float(state) * scale
            except (TypeError, ValueError):
                continue
    except Exception as e:
        print(f"[Shyft] Ist-Werte fuer {entity_id} konnten nicht geladen werden:", repr(e))
    return result


FINE_ACTUAL_BIN_MINUTES = 5
FINE_ACTUAL_CACHE_SECONDS = 60
_state_fine_cache = {}
# Die vom Optimierer SIMULIERTE Innentemperatur T_i ist die (traege) Gebaeudetemperatur - die gemessene Raumluft schwankt deutlich staerker
# um den Sollwert. Fuer den Vergleich im Raumtemperatur-Chart wird nur die simulierte Prognose umgerechnet (die gemessene Temperatur
# bleibt unveraendert): Soll + Faktor * (T_i - Soll). Soll ist die gewuenschte Raumtemperatur (hpHeatingTargetTempMin = T_i_min im Optimierer,
# T_i liegt dort nie darunter, die Differenz ist also nie negativ) - NICHT die Heizkurven-Solltemperatur T_i_Target, die bis zu 4 K
# darunter bzw. 5 K darueber liegen kann.
INDOOR_TEMP_SIM_CORRECTION_FACTOR = 10
INDOOR_TEMP_MIN_DEFAULT_C = 21.0


def _bin_mean_points(parsed, start, end, bin_minutes):
    """parsed: chronologisch [(datetime, Wert)] (Zustandsaenderungen eines Sensors). Liefert [[Schritt-Beginn (ISO, UTC), zeitgewichteter
    Mittelwert des Schritts], ...] von start bis end in bin_minutes-Minuten-Schritten (Treppenfunktion: ein Zustand gilt bis zum naechsten
    Ereignis). Schritte ohne bekannten Zustand (vor dem ersten Ereignis) fehlen."""
    points = []
    if not parsed:
        return points
    bin_delta = timedelta(minutes=bin_minutes)
    bin_start = start
    idx = 0
    while bin_start < end:
        bin_end = min(bin_start + bin_delta, end)
        while idx + 1 < len(parsed) and parsed[idx + 1][0] <= bin_start:
            idx += 1
        weighted = covered = 0.0
        j = idx
        while j < len(parsed) and parsed[j][0] < bin_end:
            seg_start = max(parsed[j][0], bin_start)
            seg_end = min(parsed[j + 1][0] if j + 1 < len(parsed) else bin_end, bin_end)
            seconds = (seg_end - seg_start).total_seconds()
            if seconds > 0:
                weighted += parsed[j][1] * seconds
                covered += seconds
            j += 1
        if covered > 0:
            points.append([bin_start.isoformat(), round(weighted / covered, 3)])
        bin_start += bin_delta
    return points


def _state_fine_points(entity_id, scale=1.0):
    """Ist-Verlauf eines Zustandssensors (Ladestand, Temperatur, Solltemperatur) von heute 0 Uhr (lokal) bis jetzt in
    FINE_ACTUAL_BIN_MINUTES-Minuten-Schritten statt stuendlich (siehe _hourly_state_actual) - die Charts zeichnen reale Werte
    fortlaufend. Kurz zwischengespeichert (der Dashboard-Refresh fragt alle 30 s). Leer ohne Sensor/Historie."""
    if not entity_id:
        return []
    now = datetime.now(timezone.utc)
    midnight_utc = _hour_floor(_local_now().replace(hour=0)).astimezone(timezone.utc)
    key = (entity_id, scale, midnight_utc.isoformat())
    cached = _state_fine_cache.get(key)
    if cached and time.time() - cached[0] < FINE_ACTUAL_CACHE_SECONDS:
        return cached[1]
    points = []
    try:
        events = homeassistant_adapter.load_entity_history_raw(entity_id, midnight_utc, now)
        parsed = []
        for t, state in events:
            try:
                parsed.append((t.astimezone(timezone.utc), float(state) * scale))
            except (TypeError, ValueError):
                continue  # "unknown"/"unavailable"
        points = _bin_mean_points(parsed, midnight_utc, now, FINE_ACTUAL_BIN_MINUTES)
    except Exception as e:
        print(f"[Shyft] Ist-Verlauf (feine Aufloesung) fuer {entity_id} konnte nicht geladen werden:", repr(e))
    for old_key in [k for k in _state_fine_cache if k[2] != key[2]]:
        del _state_fine_cache[old_key]  # Eintraege von gestern verwerfen
    _state_fine_cache[key] = (time.time(), points)
    return points


def _forecast_vs_actual_payload(forecast_by_hour, actual_by_hour, midnight_local, current_hour_local, action_names=None, forecast_from_hour=None):
    """Gemeinsamer Response-Aufbau fuer die '<Kachel>: Prognose vs. Ist'-Endpunkte (siehe
    readBatterySocForecastVsActual, die die einzige mit zusaetzlichem plannedHistory bleibt und
    deshalb nicht hierueber laeuft): gemeinsame Stundenachse ab 0 Uhr lokal. 'forecast' ist die
    durchgehende, zusammengesetzte Prognose (siehe _read_future_output_column_by_hour) - auch fuer
    vergangene und die laufende Stunde (Wert des letzten Optimierungslaufs vor der Stunde), gezeichnet
    gestrichelt neben der durchgezogenen 'actual'-Linie; forecast_from_hour schneidet optional alles davor
    ab (nur fuer Reihen ohne Optimierungslauf-Historie, z.B. Sonstiger Verbraucher). action_names (optional): Aktions-Indikator (siehe _action_hours_for)
    unter demselben Schluessel wie bei Ladestand Heimspeicher ('actionHours')."""
    candidate_hours = set(forecast_by_hour) | set(actual_by_hour)
    all_hours = {h for h in candidate_hours if h >= midnight_local}
    if not all_hours:
        payload = {"status": "success", "labels": [], "forecast": [], "actual": []}
        if action_names is not None:
            payload["actionHours"] = []
        return payload
    hour_count = int((max(all_hours) - midnight_local).total_seconds() // 3600) + 1
    labels, forecast, actual = [], [], []
    for i in range(hour_count):
        hour = midnight_local + timedelta(hours=i)
        labels.append(hour.isoformat())
        forecast.append(forecast_by_hour.get(hour) if forecast_from_hour is None or hour >= forecast_from_hour else None)
        actual.append(actual_by_hour.get(hour))
    payload = {"status": "success", "labels": labels, "forecast": forecast, "actual": actual}
    if action_names is not None:
        payload["actionHours"] = _action_hours_for(action_names, midnight_local, hour_count)
    return payload


@app.route("/dashboard/raumtemperatur-forecast-vs-actual", methods=["GET"])
def readRaumtemperaturForecastVsActual():
    """Daten fuer den Raumtemperatur-Chart, beide Kurven ab 0 Uhr heute (Historie des Tages + Prognose):
    'Innenraum' (Zweitkurve, Nutzer-Vorgabe): 'actual' aus der echten Sensorhistorie (heatpump_temp_indoor_measured)
    statt der vom Optimierer nur SIMULIERTEN Innentemperatur (T_i aus output_csv) - die bleibt als 'forecast' fuer die
    Zukunft. 'Heizung-Soll' (Hauptkurve): 'targetActual' aus der Historie der Solltemperatur-Entitaet
    (heatpump_heating_target_temp_normal), 'targetForecast' = der Plan T_i_Target des Optimierers - wie bei den anderen
    Charts auch fuer vergangene Stunden (der zu ihrem Beginn juengste Planungsstand, siehe STITCHED_FORECAST_COLUMNS;
    erst ab Stunden, die nach Einfuehrung dieser Spalte geplant wurden)."""
    config = _read_current_config()
    sensor_mappings = config.get("sensorMappings", {})
    entity_id = sensor_mappings.get("heatpump_temp_indoor_measured", "")
    target_entity_id = sensor_mappings.get("heatpump_heating_target_temp_normal", "")
    midnight_local = _hour_floor(_local_now().replace(hour=0))
    current_hour_local = _hour_floor(_local_now())
    forecast_by_hour = _read_future_output_column_by_hour("T_i")
    actual_by_hour = _hourly_state_actual(entity_id, midnight_local, current_hour_local)
    target_actual_by_hour = _hourly_state_actual(target_entity_id, midnight_local, current_hour_local)
    target_forecast_by_hour = _read_future_output_column_by_hour("T_i_Target", include_first=True)
    # Simulierte Innentemperatur (T_i = traege Gebaeudetemperatur) auf die Raumluft hochrechnen (nur die Prognose, nicht die Messung):
    # Soll + INDOOR_TEMP_SIM_CORRECTION_FACTOR * (T_i - Soll) mit Soll = gewuenschte Raumtemperatur (mindestens), siehe oben.
    try:
        comfort_min = float(config.get("hpHeatingTargetTempMin") or INDOOR_TEMP_MIN_DEFAULT_C)
    except (TypeError, ValueError):
        comfort_min = INDOOR_TEMP_MIN_DEFAULT_C
    for hour, simulated in list(forecast_by_hour.items()):
        if simulated is not None:
            forecast_by_hour[hour] = comfort_min + INDOOR_TEMP_SIM_CORRECTION_FACTOR * (simulated - comfort_min)
    payload = _forecast_vs_actual_payload(forecast_by_hour, actual_by_hour, midnight_local, current_hour_local, action_names=HEIZUNG_ACTION_NAMES)
    hours = [midnight_local + timedelta(hours=i) for i in range(len(payload["labels"]))]
    payload["targetActual"] = [target_actual_by_hour.get(h) for h in hours]
    payload["targetForecast"] = [target_forecast_by_hour.get(h) for h in hours]
    payload["actualFine"] = _state_fine_points(entity_id)
    payload["targetActualFine"] = _state_fine_points(target_entity_id)
    payload["binMinutes"] = FINE_ACTUAL_BIN_MINUTES
    # Live-Werte fuer den Hinweis unter dem Chart (Raum kaelter als Soll, siehe Frontend buildChartHint).
    payload["liveIndoorTempC"] = _read_mapped_numeric(config, "heatpump_temp_indoor_measured")
    payload["liveTargetTempC"] = _read_mapped_numeric(config, "heatpump_heating_target_temp_normal")
    return jsonify(payload)


@app.route("/dashboard/warmwasser-forecast-vs-actual", methods=["GET"])
def readWarmwasserForecastVsActual():
    """Wie readRaumtemperaturForecastVsActual, aber fuer Warmwasser: 'actual' aus der echten
    Tanktemperatur-Historie (heatpump_dhw_tank_temp), 'forecast' aus T_HW (output_csv)."""
    config = _read_current_config()
    entity_id = config.get("sensorMappings", {}).get("heatpump_dhw_tank_temp", "")
    midnight_local = _hour_floor(_local_now().replace(hour=0))
    current_hour_local = _hour_floor(_local_now())
    forecast_by_hour = _read_future_output_column_by_hour("T_HW")
    demo = _demo_profile_sensor(config, "heatpump_dhw_tank_temp")  # Demo-Geraet: Ist aus dem Demo-Profil
    actual_by_hour = _demo_hourly_actual("heatpump_dhw_tank_temp", midnight_local, current_hour_local) if demo else _hourly_state_actual(entity_id, midnight_local, current_hour_local)
    payload = _forecast_vs_actual_payload(forecast_by_hour, actual_by_hour, midnight_local, current_hour_local, action_names=DHW_ACTION_NAMES)
    payload["actualFine"] = _demo_fine_points("heatpump_dhw_tank_temp") if demo else _state_fine_points(entity_id)
    payload["binMinutes"] = FINE_ACTUAL_BIN_MINUTES
    # Live-Tanktemperatur + vom Optimierer angesetzte Untergrenze (hw_soc_min) fuer den Hinweis unter dem Chart: liegt der Tank darunter,
    # startet die Prognose bei der Untergrenze statt beim Ist-Wert (siehe Frontend buildChartHint).
    payload["liveTankTempC"] = None if demo else _read_mapped_numeric(config, "heatpump_dhw_tank_temp")
    payload["hwSocMinC"] = config.get("hwSocMinC")
    return jsonify(payload)


@app.route("/dashboard/ladestand-auto-forecast-vs-actual", methods=["GET"])
def readLadestandAutoForecastVsActual():
    """Wie readRaumtemperaturForecastVsActual, aber fuer Ladestand Auto: 'actual' aus der echten
    EV-SOC-Historie (electronicvehicle_state_of_charge, Sensor liefert bereits Prozent), 'forecast'
    aus SOC_EV (output_csv, dort als 0..1-Anteil - x100 fuer Prozent, wie beim bisherigen Chart per
    valueScale)."""
    config = _read_current_config()
    entity_id = config.get("sensorMappings", {}).get("electronicvehicle_state_of_charge", "")
    midnight_local = _hour_floor(_local_now().replace(hour=0))
    current_hour_local = _hour_floor(_local_now())
    forecast_by_hour = _read_future_output_column_by_hour("SOC_EV", scale=100.0)
    demo = _demo_profile_sensor(config, "electronicvehicle_state_of_charge")  # Demo-Geraet: Ist aus dem Demo-Profil
    actual_by_hour = _demo_hourly_actual("electronicvehicle_state_of_charge", midnight_local, current_hour_local) if demo else _hourly_state_actual(entity_id, midnight_local, current_hour_local)
    payload = _forecast_vs_actual_payload(forecast_by_hour, actual_by_hour, midnight_local, current_hour_local, action_names=CAR_CHARGE_ACTION_NAMES)
    payload["actualFine"] = _demo_fine_points("electronicvehicle_state_of_charge") if demo else _state_fine_points(entity_id)
    payload["binMinutes"] = FINE_ACTUAL_BIN_MINUTES
    return jsonify(payload)


SONSTIGER_VERBRAUCHER_FORECAST_HOURS = 48


@app.route("/dashboard/sonstiges-geraet-forecast-vs-actual", methods=["GET"])
def readSonstigesGeraetForecastVsActual():
    """Neuer Ein/Aus-Stufenchart fuer 'Sonstiger Verbraucher' (Nutzer-Vorgabe, bisher nur ein Icon im
    Energiefluss-Widget): 'actual' aus der echten Schalter-Historie ALLER zugeordneten Entities (100 =
    alle an, sonst 0 - dieselbe "alle an zaehlt als an"-Regel wie bei der Live-Statusanzeige, siehe
    _sonstiger_verbraucher_status). 'forecast' kommt NICHT aus einer output_csv-Spalte (die Aktion ist
    ein/aus, keine kontinuierliche Groesse), sondern aus den geplanten/ausgefuehrten 'Verbraucher an'-
    Aktionsfenstern (siehe _action_hours_for): 100 fuer eine abgedeckte Stunde, sonst 0. Leer (kein
    Status 'success' mit Daten), wenn kein 'Sonstiger Verbraucher' zugeordnet ist - die Kachel soll
    dann im Dashboard gar nicht erst auftauchen."""
    config = _read_current_config()
    # Massgeblich ist die Geraete-Zuordnung (integrationMappings), NICHT die Sensor-Zuordnung
    # (sensorMappings) - wird das Geraet aus der Kachel wieder entfernt, bleibt die Sensor-Zuordnung
    # bestehen (dasselbe Muster wie bei _action_not_ready_warnings: "Geraet der Kachel wieder
    # entfernt: die Sensor-/Aktions-Zuordnungen bleiben dabei stehen"). Ohne diese Pruefung haette ein
    # laengst entferntes Geraet den Chart faelschlich weiter angezeigt (Nutzer-Beobachtung).
    if not (config.get("integrationMappings", {}) or {}).get("sonstiger_verbraucher"):
        # Kein "Sonstiger Verbraucher" eingerichtet -> Kachel soll im Dashboard gar nicht erst
        # auftauchen (Nutzer-Vorgabe), statt eine leere 0%-Linie zu zeigen.
        return jsonify({"status": "success", "labels": [], "forecast": [], "actual": [], "actionHours": []})
    entity_ids = _sonstiger_verbraucher_entity_ids(config)
    midnight_local = _hour_floor(_local_now().replace(hour=0))
    current_hour_local = _hour_floor(_local_now())

    actual_by_hour = {}
    if entity_ids:
        per_entity = [_hourly_switch_on_by_hour(eid, midnight_local, current_hour_local) for eid in entity_ids]
        hour = midnight_local
        while hour <= current_hour_local:
            known = [h.get(hour) for h in per_entity if hour in h]
            if known:
                actual_by_hour[hour] = 100.0 if all(known) else 0.0
            hour += timedelta(hours=1)

    action_hours = _action_hours_for(CONSUMER_ACTION_NAMES, midnight_local, SONSTIGER_VERBRAUCHER_FORECAST_HOURS)
    # Nur "active" zaehlt als eingeschaltet - ein "deactivated" (Aktionstyp per Toggle aus) wird vom
    # Optimierer zwar weiter eingeplant, aber nie wirklich geschaltet (siehe _action_hours_for).
    forecast_by_hour = {midnight_local + timedelta(hours=i): (100.0 if category == "active" else 0.0) for i, category in enumerate(action_hours)}
    return jsonify(_forecast_vs_actual_payload(forecast_by_hour, actual_by_hour, midnight_local, current_hour_local, action_names=CONSUMER_ACTION_NAMES, forecast_from_hour=current_hour_local))


def _hourly_switch_on_by_hour(entity_id, midnight_local, current_hour_local):
    "Wie _hourly_state_actual, aber fuer einen an/aus-Schalter: {Stunde (lokal): True/False}, per Forward-Filling aus dem rohen HA-Zustand ('on'/'off')."
    if not entity_id:
        return {}
    hours = []
    cursor = midnight_local
    while cursor <= current_hour_local:
        hours.append(cursor)
        cursor += timedelta(hours=1)
    result = {}
    try:
        events = homeassistant_adapter.load_entity_history_raw(entity_id, midnight_local, current_hour_local + timedelta(hours=1))
        for hour_dt, state in _forward_fill_hourly(events, hours).items():
            if state in ("on", "off"):
                result[hour_dt] = state == "on"
    except Exception as e:
        print(f"[Shyft] Ist-Werte fuer {entity_id} konnten nicht geladen werden:", repr(e))
    return result


# Horizont fuer /dashboard/aussentemperatur und /dashboard/strompreis: heutiger Tag (bis zu 24h ab
# Mitternacht) + derselbe ~48h-Vorschau-Puffer wie beim normalen Optimierungszeitraum (siehe
# OPEN_METEO_FORECAST_DAYS/optimizer_period+24 in sync_site_data) - reicht grosszuegig fuer beide Tage.
MIDNIGHT_ANCHORED_CHART_HOURS = 72


@app.route("/dashboard/aussentemperatur", methods=["GET"])
def readAussentemperatur():
    """Aussentemperatur-Chart ab 0 Uhr heute (Nutzer-Vorgabe: Historie + Prognose statt nur je 'ab
    jetzt' wie /dashboard/chart-data liefert, das fuer den gecachten Optimierungslauf anchort statt
    an Mitternacht). open-meteo liefert fuer 'temperature' ohnehin echte Vergangenheit UND Prognose in
    EINER durchgehenden Reihe (siehe pv_forecast.py) - hier nur neu, ab Mitternacht statt 'jetzt',
    angefragt. Das Frontend trennt Historisch/Prognose selbst anhand der aktuellen Uhrzeit."""
    midnight_local = _hour_floor(_local_now().replace(hour=0))
    try:
        fields = pv_forecast.compute_site_weather_fields(MIDNIGHT_ANCHORED_CHART_HOURS, pv_sensor_configured=False)
        temperatures = [float(v) if v != "" else None for v in fields["temperature"].split(",")]
    except Exception as e:
        print("[Shyft] Aussentemperatur (ab Mitternacht) konnte nicht berechnet werden:", repr(e))
        return jsonify({"status": "success", "labels": [], "temperature": []})
    labels = [(midnight_local + timedelta(hours=i)).isoformat() for i in range(len(temperatures))]
    return jsonify({"status": "success", "labels": labels, "temperature": temperatures})


@app.route("/dashboard/strompreis", methods=["GET"])
def readStrompreis():
    """Strompreis-Chart ab 0 Uhr heute (wie /dashboard/aussentemperatur, gleicher Grund).
    compute_price_buy_array deckt dabei auch bereits vergangene Stunden des heutigen Tages korrekt mit
    echten Energy-Charts-Marktpreisen ab (nicht nur Zukunft). 'knownHours' (siehe Nutzer-Vorgabe): wie viele
    Stunden ab labels[0] bereits von Energy-Charts veroeffentlichte, also BEKANNTE (nicht vorhergesagte)
    Preise sind - diese sollen im Chart durchgezogen bleiben, auch wenn sie in der Zukunft liegen; erst
    danach beginnt die gestrichelte eigene Prognose. Nur ein zusammenhaengender Praefix zaehlt (bricht
    an der ersten Luecke ab) - Energy-Charts veroeffentlicht ein durchgehendes Fenster, keine einzelnen
    Stunden verstreut in der Zukunft."""
    config = _read_current_config()
    midnight_local = _hour_floor(_local_now().replace(hour=0))
    midnight_utc = midnight_local.astimezone(timezone.utc)
    quarter_prices = compute_price_buy_quarters(config, midnight_utc, MIDNIGHT_ANCHORED_CHART_HOURS) or []
    prices = _average_quarters_to_hours(quarter_prices) or []
    labels = [(midnight_local + timedelta(hours=i)).isoformat() for i in range(len(prices))]
    quarter_labels = [(midnight_utc + timedelta(minutes=15 * i)).astimezone(get_ha_timezone()).isoformat() for i in range(len(quarter_prices))]
    try:
        spot_quarters = _fetch_spot_quarters()
    except Exception:
        spot_quarters = {}
    known_quarters = 0
    for label in quarter_labels:
        if int(datetime.fromisoformat(label).timestamp() * 1000) not in spot_quarters:
            break
        known_quarters += 1
    mode = config.get("electricityTariffMode") or "fixed"
    uses_spot = mode in DYNAMIC_TARIFF_MODES or electricity_sell_mode(config) == ELECTRICITY_SELL_MODE_DIRECT_MARKETING
    return jsonify({"status": "success", "labels": labels, "p_buy": prices, "knownHours": known_quarters // 4,
                    "quarterLabels": quarter_labels, "p_buy_quarters": quarter_prices, "knownQuarters": known_quarters,
                    "source": SPOT_PRICE_SOURCE_TEXT if uses_spot else None})


@app.route("/dashboard/battery-soc-forecast-vs-actual", methods=["GET"])
def readBatterySocForecastVsActual():
    """Wie readPvForecastVsActual, aber fuer 'Ladestand Heimspeicher' - bewusst OHNE eingefrorenen
    Prognose-Snapshot (Nutzer-Vorgabe: der SOC-Ladestand hat keine sich im Tagesverlauf systematisch
    aendernde Prognose wie eine Wetterprognose, die einfache Variante reicht hier). 'forecast' ist
    SOC_B des zuletzt gecachten Optimierungslaufs (siehe _read_future_battery_soc_forecast_by_hour),
    abgeschnitten auf Stunden ab der ECHTEN aktuellen Stunde - der gecachte Lauf ist an seine EIGENE
    Erstellzeit verankert und kann bei einem veralteten Cache bereits vergangene Stunden enthalten;
    ohne dieses Abschneiden taucht so eine Stunde gleichzeitig in 'forecast' und 'plannedHistory' auf.
    'actual' ist per Forward-Filling (siehe _forward_fill_hourly) aus der echten Sensorhistorie des
    zugeordneten battery_state_of_charge-Sensors rekonstruiert - anders als bei PV (eine Leistung,
    deren Momentanwert fuer die laufende Stunde nicht repraesentativ waere) ist SOC ein Zustand, die
    laufende Stunde bekommt hier deshalb bewusst schon einen Ist-Wert (der zuletzt bekannte Stand).
    'plannedHistory' ist EXPERIMENTELL (Nutzer-Anfrage): fuer bereits vergangene Stunden von heute,
    was der zu ihrer Zeit juengste Optimierungslauf fuer sie geplant hatte (siehe
    _maybe_freeze_battery_soc_forecast_snapshot) - macht sichtbar, wie stark sich der Batterie-Plan
    im Tagesverlauf durch Neuplanungen noch aendert. Bleibt leer, bis der erste Sync nach Einfuehrung
    dieses Felds gelaufen ist - fruehere Stunden wurden nie aufgezeichnet."""
    config = _read_current_config()
    entity_id = config.get("sensorMappings", {}).get("battery_state_of_charge", "")

    midnight_local = _hour_floor(_local_now().replace(hour=0))
    current_hour_local = _hour_floor(_local_now())

    forecast_by_hour = _read_future_battery_soc_forecast_by_hour()

    today_local = date.today().isoformat()
    snapshot = _read_battery_soc_forecast_snapshot()
    planned_history_by_hour = {}
    if snapshot and snapshot.get("date") == today_local:
        for label, value in zip(snapshot.get("labels", []), snapshot.get("soc", [])):
            try:
                planned_history_by_hour[_hour_floor(datetime.fromisoformat(label).astimezone(get_ha_timezone()))] = value
            except ValueError:
                continue

    actual_by_hour = {}
    demo = _demo_profile_sensor(config, "battery_state_of_charge")  # Demo-Geraet: Ist aus dem Demo-Profil
    if demo:
        actual_by_hour = _demo_hourly_actual("battery_state_of_charge", midnight_local, current_hour_local)
    elif entity_id:
        hours = []
        cursor = midnight_local
        while cursor <= current_hour_local:
            hours.append(cursor)
            cursor += timedelta(hours=1)
        try:
            events = homeassistant_adapter.load_entity_history_raw(entity_id, midnight_local, current_hour_local + timedelta(hours=1))
            for hour_dt, state in _forward_fill_hourly(events, hours).items():
                try:
                    actual_by_hour[hour_dt] = float(state)
                except (TypeError, ValueError):
                    continue
        except Exception as e:
            print("[Shyft] Ladestand-Heimspeicher-Ist-Werte konnten nicht geladen werden:", repr(e))

    candidate_hours = set(forecast_by_hour) | set(actual_by_hour) | set(planned_history_by_hour)
    all_hours = {h for h in candidate_hours if h >= midnight_local}
    if not all_hours:
        return jsonify({"status": "success", "labels": [], "forecast": [], "actual": [], "plannedHistory": []})

    hour_count = int((max(all_hours) - midnight_local).total_seconds() // 3600) + 1
    labels, forecast, actual, planned_history = [], [], [], []
    for i in range(hour_count):
        hour = midnight_local + timedelta(hours=i)
        labels.append(hour.isoformat())
        # forecast_by_hour ist die zusammengesetzte Prognose (siehe _read_future_output_column_by_hour): je Stunde
        # der Wert des juengsten Optimierungslaufs vor dieser Stunde - auch fuer vergangene/laufende Stunden.
        forecast.append(forecast_by_hour.get(hour))
        actual.append(actual_by_hour.get(hour))
        # Altbestand: Stunden von heute vor Einfuehrung der zusammengesetzten Prognose haben dort keinen Wert -
        # dann der eingefrorene Planungsstand aus dem Snapshot (nur wenn 'forecast' leer ist, sonst doppelt).
        planned_history.append(planned_history_by_hour.get(hour) if hour < current_hour_local and forecast[-1] is None else None)

    # Aktions-Indikator (siehe _battery_action_hours) - dieselbe Stundenachse wie labels/forecast/actual.
    action_hours = _battery_action_hours(midnight_local, hour_count)

    return jsonify({"status": "success", "labels": labels, "forecast": forecast, "actual": actual,
                     "plannedHistory": planned_history, "actionHours": action_hours,
                     "actualFine": _demo_fine_points("battery_state_of_charge") if demo else _state_fine_points(entity_id),
                     "binMinutes": FINE_ACTUAL_BIN_MINUTES})


def get_wallbox_connection_status_options():
    """Distinct state values known for the mapped "Wallbox: Auto verbunden?" sensor, from three
    sources: (1) HA's own recent history (however much the recorder happens to retain), (2) the
    entity's current live state, so there's always at least one value even right after a HA
    restart with a freshly purged recorder, and (3) if the entity declares its possible values in
    advance (device_class "enum" plus an "options" attribute - not every Wallbox-Integration
    bothers), those too - this can surface a value that simply hasn't occurred yet, so it gets
    classified before it ever causes a silent gap."""
    entity_id = _read_current_config().get("sensorMappings", {}).get("wallbox_plugged", "")
    if not entity_id:
        return []
    values = set()
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=10)
        for element in homeassistant_adapter.load_entity_history(entity_id, start, end):
            if _is_real_entity_state(element.state):
                values.add(element.state)
    except Exception as e:
        print("[Shyft] Wallbox-Status-Historie konnte nicht geladen werden:", repr(e))
    try:
        current_state = homeassistant_adapter.get_from_homeassistant(f"/api/states/{entity_id}")
        state_value = current_state.get("state")
        if _is_real_entity_state(state_value):
            values.add(state_value)
        for option in (current_state.get("attributes") or {}).get("options") or []:
            values.add(option)
    except Exception as e:
        print("[Shyft] Aktueller Wallbox-Status konnte nicht geladen werden:", repr(e))
    return sorted(values)


def _is_real_entity_state(state_value):
    "Excludes not just the exact HA placeholder states but also glitchy variants (e.g. a transient 'unknown 0' seen from an Easee integration reload) - anything starting with 'unknown' is a placeholder, not a real classifiable status value."
    return bool(state_value) and state_value != "unavailable" and not state_value.startswith("unknown")


@app.route("/wallbox-connection-status-options", methods=["GET"])
def wallboxConnectionStatusOptions():
    return jsonify(get_wallbox_connection_status_options())


def get_battery_mode_options():
    """Distinct Rohwerte der gemappten Batterie-Modus-Entitaet ("Batterie: Steuerungsmodus"), fuer
    die Modus-Dropdowns bei "Batterie netzladen" (Modus 'Netzladen') und "Batterie-Aktion beenden"
    (Modus zurueckstellen auf 'Eigenverbrauchsmaximierung') - dieselbe Quellenkombination wie bei
    get_wallbox_connection_status_options: Historie + aktueller Live-Wert + deklarierte
    "options"-Attribute (bei select-Entitaeten der Regelfall)."""
    entity_id = _read_current_config().get("sensorMappings", {}).get("battery_storage_command_mode", "")
    if not entity_id:
        return []
    values = set()
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=10)
        for element in homeassistant_adapter.load_entity_history(entity_id, start, end):
            if _is_real_entity_state(element.state):
                values.add(element.state)
    except Exception as e:
        print("[Shyft] Batterie-Modus-Historie konnte nicht geladen werden:", repr(e))
    try:
        current_state = homeassistant_adapter.get_from_homeassistant(f"/api/states/{entity_id}")
        state_value = current_state.get("state")
        if _is_real_entity_state(state_value):
            values.add(state_value)
        for option in (current_state.get("attributes") or {}).get("options") or []:
            values.add(option)
    except Exception as e:
        print("[Shyft] Aktueller Batterie-Modus konnte nicht geladen werden:", repr(e))
    return sorted(values)


@app.route("/battery-mode-options", methods=["GET"])
def batteryModeOptions():
    return jsonify(get_battery_mode_options())


# Sammelstelle fuer Konfigurations-Warnhinweise, die oben auf der Konfigurationsseite angezeigt
# werden (siehe readConfigWarnings) - bewusst als Liste kleiner, unabhaengiger Pruefungen gebaut,
# damit sich das zukuenftig zu einer groesseren Sammlung an "muss behoben werden, bevor Shyft
# funktioniert"-Hinweisen ausbauen laesst, ohne die Struktur zu aendern.
def _wallbox_status_mapping_warning(config):
    "Jeder aus Integration/Historie bekannte Statuswert, der noch keiner Ladebereitschaft zugeordnet ist - nicht nur der gerade aktuelle: is_car_ready_to_charge() liefert fuer JEDEN unzugeordneten Wert still False, das blockiert z.B. die PV-Ueberschussladen-Rueckfalllogik ohne jede Fehlermeldung, sobald dieser Wert mal auftritt."
    entity_id = config.get("sensorMappings", {}).get("wallbox_plugged", "")
    if not entity_id:
        return None
    try:
        options = get_wallbox_connection_status_options()
    except Exception as e:
        print("[Shyft] Konfigurations-Warnhinweise: Wallbox-Status-Optionen konnten nicht geladen werden:", repr(e))
        return None
    mapping = config.get("wallboxConnectionStatusMapping", {})
    unmapped = [value for value in options if value not in mapping]
    if not unmapped:
        return None
    return {
        "key": "wallbox_status_unmapped",
        "message": f"Wallbox-Status-Zuordnung unvollständig: {', '.join(unmapped)} noch nicht zugeordnet - betrifft Anwesenheitsprognose und automatische Ladesteuerung (z.B. PV-Überschussladen).",
    }


# ready_key (siehe _action_ready_key / config['actionTestFailed']) -> (Klartext-Label,
# Geraetekachel-sectionKey fuer den "zu den Einstellungen"-Link, vgl. ACTION_FAILED_SLUG_TO_SECTION
# in www/app.js).
_READY_KEY_TO_LABEL_SECTION = {
    "hot_water": ("Warmwasser", "waermepumpe"),
    "heating_rod": ("Heizstab", "heizstab"),
    "heating_target_temp": ("Heizung Soll-Temperatur", "waermepumpe"),
    "car_charge_start": ("Auto laden", "wallbox"),
    "consumer_on_off": ("Verbraucher an/aus", "sonstiger_verbraucher"),
    "battery_charge_shift_pv_surplus": ("Batterie-Laden verschieben (PV-Überschuss)", "batterie"),
    "battery_discharge_shift": ("Batterie-Entladen verschieben", "batterie"),
    "battery_grid_charge": ("Batterie netzladen", "batterie"),
    # Gemeinsame Beenden-Steuerung der drei Batterie-Aktionen: ohne funktionierende Rueckstellung bliebe die Batterie nach einer Aktion im falschen Modus.
    "battery_action_stop": ("Batterie-Aktion beenden", "batterie"),
}


# ready_key -> Schluessel in config['actionTypeEnabled'] (nur der Verbraucher weicht ab, siehe ACTION_TYPE_TOGGLE_KEYS in www/app.js)
_READY_KEY_TO_TOGGLE_KEY = {"consumer_on_off": "consumer_on", "heating_rod": "hot_water"}


def _action_not_ready_warnings(config):
    """Je vollstaendig eingerichtetem Aktionstyp, der aktuell NICHT als erfolgreich getestet gilt
    (egal ob noch nie getestet oder der letzte Test fehlgeschlagen ist - dieselbe Bedingung wie in
    _action_type_ready, die auch die reale Ausfuehrung blockiert): eine Warnung mit sectionKey.
    Dadurch zeigt die Geraete-Navigation ein Fehler-"!" statt des gruenen Hakens und der Zaehler im
    Problem-Banner stimmt. Vorher wurde nur ein EXPLIZIT fehlgeschlagener Test gemeldet (ueber
    config['actionTestFailed']) - ein noch nie getesteter, aber vollstaendig konfigurierter
    Aktionstyp fiel komplett durch, obwohl die Bereitschaftspruefung ihn genauso blockierte
    (Nutzer-Feedback: die "Alle Systeme laufen"-Karte stimmte nicht, es waren noch Tests ausstehend)."""
    out = []
    passed = config.get("actionTestPassed", {}) or {}
    integration_mappings = config.get("integrationMappings", {}) or {}
    rod_active = heating_rod_active(config)
    for ready_key, (label, section_key) in _READY_KEY_TO_LABEL_SECTION.items():
        # Waermepumpe und Heizstab schliessen sich aus: nur das jeweils aktive Geraet muss getestet sein.
        if rod_active and ready_key in ("hot_water", "heating_target_temp"):
            continue
        if not rod_active and ready_key == "heating_rod":
            continue
        # Geraet der Kachel wieder entfernt: die Sensor-/Aktions-Zuordnungen bleiben dabei stehen (und lassen
        # den Aktionstyp "vollstaendig eingerichtet" wirken), es gibt aber nichts mehr zu testen (Nutzer-Feedback:
        # "Verbraucher nicht getestet", obwohl der Verbraucher schon wieder geloescht war).
        if not integration_mappings.get(section_key):
            continue
        # Steuerung per Toggle deaktiviert (Aktion wird nur simuliert): keine Warnung, auch wenn sie noch nicht getestet ist.
        if (config.get("actionTypeEnabled", {}) or {}).get(_READY_KEY_TO_TOGGLE_KEY.get(ready_key, ready_key), True) is False:
            continue
        state = _action_type_config_state(config, ready_key)
        if not all(state["flags"].values()):
            continue  # noch nicht vollstaendig eingerichtet - dafuer gibt es die Pflichtfeld-Warnung
        if passed.get(ready_key) == _action_type_fingerprint(config, ready_key):
            continue  # aktuell erfolgreich getestet
        out.append({
            "key": f"action_test_failed:{ready_key}",
            "sectionKey": section_key,
            "label": label,
            "message": f"„{label}“: Noch nicht erfolgreich getestet – bitte in der Konfiguration testen.",
        })
    return out


def _read_entity_max_temperature(entity_id):
    """Hoechste Solltemperatur, die die Entitaet selbst annimmt: 'max' bei number-Entitaeten, 'max_temp'
    bei climate-/water_heater-Entitaeten (dort heisst das Attribut anders). None, wenn nicht lesbar oder
    nicht numerisch - dann gibt es nichts zu vergleichen."""
    try:
        attributes = homeassistant_adapter.get_from_homeassistant(f"/api/states/{entity_id}").get("attributes", {}) or {}
    except Exception:
        return None
    key = "max" if entity_id.split(".")[0] == "number" else "max_temp"
    try:
        return float(attributes[key])
    except (KeyError, TypeError, ValueError):
        return None


def _max_supply_temp_above_entity_max_warning(config):
    """Die Konfiguration "Temperatur Obergrenze" liegt ueber dem Maximum, das die zugeordnete Warmwasser-
    Solltemperatur-Entitaet selbst annimmt: der Optimierer plant dann Zieltemperaturen, die die Waermepumpe
    ablehnt (Home Assistant antwortet mit einem Fehler) - die "Warmwasser"-Aktion schlaegt fehl. Nur die
    Warmwasser-Entitaet wird verglichen; die Heizungs-Solltemperatur ist eine Raumtemperatur und hat mit der
    Vorlauftemperatur nichts zu tun (ein Vergleich waere immer ein Fehlalarm)."""
    if not _is_heatpump_configured(config):
        return None
    entity_id = _dhw_target_temp_entity(config)
    if not entity_id:
        return None
    configured = float(config.get("hpMaxSupplyTempC") or HP_MAX_SUPPLY_TEMP_DEFAULT_C)
    entity_max = _read_entity_max_temperature(entity_id)
    if entity_max is None or configured <= entity_max:
        return None
    return {
        "key": "hp_max_supply_temp_above_entity_max",
        "sectionKey": "waermepumpe",
        "fieldId": "hp_max_supply_temp",
        "fieldHint": f"Die Warmwasser-Solltemperatur-Entität {entity_id} nimmt höchstens {entity_max:g} °C an.",
        "message": (f"Temperatur Obergrenze ({configured:g} °C) liegt über dem Maximum der Warmwasser-Solltemperatur-Entität "
                    f"({entity_max:g} °C, {entity_id}) - Solltemperaturen darüber lehnt die Wärmepumpe ab, die Aktion „Warmwasser“ "
                    f"schlägt dann fehl. Bitte den Wert auf höchstens {entity_max:g} °C senken."),
    }


def describe_missing_feed_in_limit(config):
    "Klartext, wenn 'Einspeisung drosseln' aktiviert, die Einspeiseleistung aber nicht (gueltig) eingetragen ist - dann wird keine Optimierung gestartet (siehe sync_site_data); sonst None."
    if config.get("feedInLimitEnabled") and feed_in_limit_kw(config) is None:
        return ("„Einspeisung drosseln“ ist aktiviert, aber die Einspeiseleistung (kW) fehlt. Trage sie auf der Konfigurationsseite unter "
                "„Wechselrichter“ ein oder deaktiviere die Drosselung.")
    return None


def _feed_in_limit_warning(config):
    "Pflichtfeld-Warnung (roter Rahmen am Feld + Meldung): 'Einspeisung drosseln' ist an, aber die Einspeiseleistung fehlt."
    message = describe_missing_feed_in_limit(config)
    if not message:
        return None
    return {
        "key": "feed_in_limit_missing",
        "sectionKey": "wechselrichter",
        "fieldId": "feed_in_limit_kw",
        "fieldHint": "Bitte die maximale Einspeiseleistung in kW eintragen oder die Funktion deaktivieren.",
        "message": message + " Solange sie fehlt, wird keine Optimierung gestartet.",
    }


def compute_config_warnings():
    config = _read_current_config()
    checks = [_wallbox_status_mapping_warning, _max_supply_temp_above_entity_max_warning, _feed_in_limit_warning]
    warnings = []
    for check in checks:
        warning = check(config)
        if warning:
            warnings.append(warning)
    warnings.extend(_action_not_ready_warnings(config))
    return warnings


@app.route("/config/warnings", methods=["GET"])
def readConfigWarnings():
    return jsonify({"warnings": compute_config_warnings()})


# Sensoren, deren Live-Wert in die an shyft-power gesendeten Optimierungsdaten (letztlich die
# input.csv des Optimizers) einfliesst - Schluessel wie in sync_service.LIST_OF_SENSORS, Wert ist
# die deutsche Klartext-Bezeichnung fuer die Fehlerkarte. Nur fuer diese Sensoren meldet
# _read_mapped_entity_state ein "unavailable" als Problem; rein optionale Sensoren duerfen
# unauffaellig fehlen (z.B. "Aktuelle Leistung Waermepumpe": nur Anzeige im Energiefluss-Widget, kein
# Optimierer-Eingang).
HEALTH_MONITORED_SENSOR_KEYS = {
    "photovoltaic_powerflow_pv": "PV: Aktuelle Leistung",
    "photovoltaic_powerflow_load": "Haushalt: Aktuelle Leistung",
    "photovoltaic_powerflow_grid": "Netz: Aktuelle Leistung",
    "photovoltaic_powerflow_battery": "Batterie: Aktuelle Leistung",
    "battery_state_of_charge": "Ladestand Heimspeicher",
    "heatpump_temp_indoor_measured": "Innenraumtemperatur (gemessen)",
    "electronicvehicle_state_of_charge": "Auto - Ladestand",
    "wallbox_current_charging_power": "Wallbox - Ladestrom",
}

# Ohne mindestens einen dieser Live-Werte (Bubble-Feldnamen, siehe sync_service.LIST_OF_SENSORS)
# kann shyft-power keine sinnvolle Optimierung fuer die Anlage rechnen.
INPUT_CSV_CORE_BUBBLE_NAMES = {
    "PV - PowerFlow Grid",
    "PV - PowerFlow Load",
    "PV - PowerFlow PV",
}


def _note_sensor_health(sensor_key, entity_id, ok):
    "Meldet bzw. loescht in der Problem-Registry ein 'sensor_unavailable:<entity_id>'-Problem - nur fuer die fuer die input.csv benoetigten Sensoren (siehe HEALTH_MONITORED_SENSOR_KEYS)."
    label = HEALTH_MONITORED_SENSOR_KEYS.get(sensor_key)
    if not label or not entity_id:
        return
    problem_id = f"sensor_unavailable:{entity_id}"
    if ok:
        problem_registry.clear(problem_id)
    else:
        problem_registry.register(
            problem_id,
            f"Der Sensor für \"{label}\" ({entity_id}) liefert aktuell keinen Wert (unavailable). "
            f"Solange er fehlt, rechnet shyft-power für dieses Gerät mit unvollständigen Daten.",
        )


def _update_input_csv_health(config, live_values):
    "Pflegt das Sammelproblem 'input_csv_missing_data' - nur relevant, sobald ueberhaupt ein Wechselrichter zugeordnet ist (vorher ist die fehlende Zuordnung erwartetes Setup, kein Problem)."
    if not config.get("integrationMappings", {}).get("wechselrichter"):
        problem_registry.clear("input_csv_missing_data")
        return
    if any(name in live_values for name in INPUT_CSV_CORE_BUBBLE_NAMES):
        problem_registry.clear("input_csv_missing_data")
        return
    problem_registry.register(
        "input_csv_missing_data",
        "Es fehlen aktuell die grundlegenden Stromfluss-Werte (PV, Haushalt, Netz), die shyft-power "
        "zur Optimierung braucht. Prüfe die Sensor-Zuordnung für den Wechselrichter auf der "
        "Konfigurationsseite.",
    )


INPUT_CSV_HEALTH_PROBLEM_ID = "input_csv_missing_data"


def refresh_input_csv_health():
    """Wertet das Sammelproblem 'input_csv_missing_data' sofort neu aus (gleiche Pruefung wie im stuendlichen
    sync_site_data, siehe _update_input_csv_health) - sonst bliebe die Meldung nach einer korrigierten
    Sensor-Zuordnung bis zum naechsten vollen Sync (:55) stehen, obwohl alle Sensoren laengst lesbar sind."""
    if is_demo_mode():
        return
    try:
        _update_input_csv_health(_read_current_config(), sync_service.collect_live_values())
    except Exception as e:
        print("[Shyft] Neubewertung 'input_csv_missing_data' fehlgeschlagen:", repr(e))


def refresh_input_csv_health_if_problem_active():
    "Alle paar Minuten (siehe Scheduler): raeumt eine bereits behobene 'input_csv_missing_data'-Meldung von selbst ab; ohne aktives Problem passiert nichts (keine unnoetigen HA-Abfragen)."
    if problem_registry.is_active(INPUT_CSV_HEALTH_PROBLEM_ID):
        refresh_input_csv_health()


@app.route("/system-health", methods=["GET"])
def readSystemHealth():
    "Aktuelle Liste laufender, nutzer-relevanter Probleme fuer die Statuskarte oben auf der Konfigurationsseite (siehe problem_registry und renderSystemHealth im Frontend)."
    grid_fees.refresh_problem(_read_current_config(), _grid_fee_year())
    problems = problem_registry.active_problems()
    visible = problems[:problem_registry.MAX_VISIBLE_PROBLEMS]
    return jsonify({
        "ok": len(problems) == 0,
        "problemCount": len(problems),
        "problems": [
            {"id": p["id"], "message": p["message"], "lastSeen": p.get("lastSeen")}
            for p in visible
        ],
    })


def classify_wallbox_connection_state(state_value, config=None):
    "True = Auto kann laden (physisch eingesteckt), False = Auto kann nicht laden (abwesend), None = vom Nutzer noch nicht zugeordnet"
    config = config or _read_current_config()
    return config.get("wallboxConnectionStatusMapping", {}).get(state_value)


CAR_HOME_STATES = {"zuhause": True, "home": True, "abwesend": False, "not_home": False, "away": False}


def classify_car_home_state(state_value):
    """True = Auto ist zu Hause ("Zuhause"/"home"), False = Auto ist nicht zu Hause ("Abwesend"/"not_home"/"away"), None = unbekannt (unknown/unavailable/anderer Wert).
    Gross-/Kleinschreibung egal. Zustand des optionalen Sensors "Auto - Zuhause?" (electronicvehicle_home), der nur intern im Add-on benutzt wird."""
    return CAR_HOME_STATES.get(str(state_value or "").strip().lower())


def read_car_home_state(config):
    "Aktueller Zustand des optionalen Sensors 'Auto - Zuhause?' (True/False), None wenn nicht zugeordnet oder nicht lesbar/unbekannt - dann gilt das Verhalten wie ohne Sensor."
    entity_id = (config.get("sensorMappings") or {}).get("electronicvehicle_home", "")
    if not entity_id or isinstance(entity_id, list):
        return None
    try:
        return classify_car_home_state(homeassistant_adapter.load_entity_state(entity_id).state)
    except Exception:
        return None


_car_presence_log_lock = threading.Lock()


def sync_car_presence_log():
    "Serialisiert _sync_car_presence_log_impl-Aufrufe - jetzt sowohl vom stuendlichen Cron-Job als auch live vom Websocket-Handler bei jeder Wallbox-Statusaenderung aufgerufen, siehe live_entity_watcher.py."
    with _car_presence_log_lock:
        _sync_car_presence_log_impl()


def _classify_away_state_and_consumption(prev_entry, hour_dt, current_soc, battery_capacity_kwh):
    """Leitet aus dem SOC-Verlauf ab, ob eine abwesende Stunde "steht" oder "fährt" war, und
    den dabei verbrauchten Strom (kWh) - dieselbe Zahl unabhängig von der Einfärbung (siehe
    CAR_VAMPIRE_DRAIN_THRESHOLD_PCT_PER_HOUR). Ein SOC-ANSTIEG während der Abwesenheit ist eine
    Fremdladung (Schnelllader o.ä., nicht die eigene Wallbox) - wird komplett ausgeklammert statt
    als "kein/negativer Verbrauch" gezählt, damit weder die Fahrleistungs-Statistik noch die
    Zustands-Klassifikation dadurch verfälscht wird. Gibt (state, consumption_kwh) zurück, beides
    None, wenn sich aus den Daten nichts Belastbares ableiten lässt."""
    if current_soc is None or prev_entry is None:
        return None, None
    prev_soc = prev_entry.get("soc")
    if prev_soc is None:
        return None, None
    try:
        prev_hour_dt = datetime.fromisoformat(prev_entry["hour"])
    except Exception:
        return None, None
    gap_hours = (hour_dt - prev_hour_dt).total_seconds() / 3600
    if gap_hours <= 0 or gap_hours > CAR_PRESENCE_MAX_GAP_HOURS_FOR_DELTA:
        return None, None

    delta_pct = current_soc - prev_soc
    if delta_pct > 0:
        return None, None  # Fremdladung waehrend der Abwesenheit - ausklammern

    drop_pct = -delta_pct
    state = "fährt" if drop_pct >= CAR_VAMPIRE_DRAIN_THRESHOLD_PCT_PER_HOUR else "steht"
    consumption_kwh = round(drop_pct / 100 * battery_capacity_kwh, 3) if battery_capacity_kwh else None
    return state, consumption_kwh


# HA's Recorder haelt standardmaessig nur 10 Tage Rohhistorie vor, manche Installationen (wie
# diese hier, geprueft: mind. 30 Tage) laenger - eine laengere Anfrage schadet nicht, HA liefert
# einfach zurueck, was tatsaechlich noch vorhanden ist.
CAR_PRESENCE_BACKFILL_DAYS = 30


def _forward_fill_hourly(events, hours):
    "events: chronologisch sortierte (last_changed, state)-Paare (siehe load_entity_history_raw). Liefert {hour_dt: state}, uebersprungen fuer Stunden, zu denen noch kein state bekannt war (kein Raten vor dem ersten beobachteten Wert)."
    result = {}
    idx = 0
    current_state = None
    have_state = False
    for hour_dt in hours:
        while idx < len(events) and events[idx][0] <= hour_dt:
            current_state = events[idx][1]
            have_state = True
            idx += 1
        if have_state:
            result[hour_dt] = current_state
    return result


def backfill_car_presence_log():
    """Rekonstruiert CAR_PRESENCE_LOG_PATH rueckwirkend aus HA's Sensor-Historie (load_entity_history_raw),
    statt auf organisches Wachstum ueber Wochen zu warten - wird von writeConfig getriggert, sobald
    der Nutzer eine neue/geaenderte wallboxConnectionStatusMapping speichert. Idempotent: kann bei
    jeder Aenderung der Zuordnung gefahrlos erneut laufen (self-healing, wie sync_all_auto_managed_scripts),
    ueberschreibt dabei aber nur den rueckwirkend abgedeckten Zeitraum, nicht bereits live/per Cron
    geloggte neuere Stunden - dieselbe Klassifikationslogik wie _sync_car_presence_log_impl
    (classify_wallbox_connection_state, _classify_away_state_and_consumption), nur rueckwirkend
    stundenweise per Forward-Filling statt live pro Cron-Tick angewendet."""
    config = _read_current_config()
    mapping = config.get("wallboxConnectionStatusMapping", {})
    if not mapping:
        return
    entity_id = config.get("sensorMappings", {}).get("wallbox_plugged", "")
    if not entity_id:
        return

    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = now_hour - timedelta(days=CAR_PRESENCE_BACKFILL_DAYS)
    hours = [start + timedelta(hours=i) for i in range(int((now_hour - start).total_seconds() // 3600))]

    try:
        wallbox_events = homeassistant_adapter.load_entity_history_raw(entity_id, start, now_hour)
    except Exception as e:
        print("[Shyft] Anwesenheits-Backfill: Wallbox-Historie konnte nicht geladen werden:", repr(e))
        return
    wallbox_by_hour = _forward_fill_hourly(wallbox_events, hours)

    soc_entity_id = config.get("sensorMappings", {}).get("electronicvehicle_state_of_charge", "")
    soc_by_hour = {}
    if soc_entity_id:
        try:
            soc_events = homeassistant_adapter.load_entity_history_raw(soc_entity_id, start, now_hour)
            for hour_dt, soc_state in _forward_fill_hourly(soc_events, hours).items():
                try:
                    soc_by_hour[hour_dt] = float(soc_state)
                except (TypeError, ValueError):
                    pass
        except Exception as e:
            print("[Shyft] Anwesenheits-Backfill: SOC-Historie konnte nicht geladen werden:", repr(e))

    battery_capacity_kwh = config.get("carBatteryCapacityKwh")

    prev_entry = None
    new_entries = []
    for hour_dt in hours:
        state_value = wallbox_by_hour.get(hour_dt)
        if state_value is None:
            continue
        connected = mapping.get(state_value)
        if connected is None:
            continue  # noch nicht zugeordneter Statuswert - ueberspringen statt raten, wie beim Live-Sync
        current_soc = soc_by_hour.get(hour_dt)
        entry = {"hour": hour_dt.isoformat(), "connected": connected, "soc": current_soc}
        if not connected:
            state, consumption_kwh = _classify_away_state_and_consumption(prev_entry, hour_dt, current_soc, battery_capacity_kwh)
            if state is not None:
                entry["state"] = state
            if consumption_kwh is not None:
                entry["consumption_kwh"] = consumption_kwh
        new_entries.append(entry)
        prev_entry = entry

    with _car_presence_log_lock:
        try:
            with open(CAR_PRESENCE_LOG_PATH, "r") as f:
                log = json.load(f)
        except Exception:
            log = []
        # der Backfill ist fuer den abgedeckten Zeitraum autoritativ - vorhandene, ggf. noch mit
        # einer unvollstaendigen Zuordnung geloggte Eintraege darin werden ersetzt
        start_iso = start.isoformat()
        now_hour_iso = now_hour.isoformat()
        log = [e for e in log if not (start_iso <= e.get("hour", "") < now_hour_iso)]
        log.extend(new_entries)
        cutoff = (datetime.now(timezone.utc) - timedelta(days=CAR_PRESENCE_LOG_MAX_DAYS)).isoformat()
        log = [e for e in log if e.get("hour", "") >= cutoff]
        log.sort(key=lambda e: e["hour"])

        try:
            with open(CAR_PRESENCE_LOG_PATH, "w") as f:
                json.dump(log, f)
        except Exception as e:
            print("[Shyft] Anwesenheits-Backfill konnte nicht gespeichert werden:", repr(e))
            return

    print(f"[Shyft] Anwesenheits-Backfill: {len(new_entries)} von {len(hours)} moeglichen Stunden aus der Historie rekonstruiert.")


def _sync_car_presence_log_impl():
    """Hourly snapshot of the classified Wallbox-Verbindungsstatus (siehe
    classify_wallbox_connection_state) - die Grundlage der Anwesenheitsprognose. Ein noch nicht
    zugeordneter Statuswert wird übersprungen statt geraten, damit die Historie nicht mit falschen
    Labels verunreinigt wird. Solange nicht eingesteckt, wird zusätzlich der Autobatterie-SOC
    mitgeloggt (siehe _classify_away_state_and_consumption) - Grundlage für die Fahrverhalten-/
    Verbrauchsprognose. Der SOC wird IMMER mitgeloggt (auch eingesteckt, siehe unten der Vollständigkeit
    halber - Ladevorgänge selbst fließen nicht in die Verbrauchsschätzung ein, siehe oben), damit
    für jede Stunde ein Vorwert für die Delta-Berechnung existiert. Vampire Drain kann übrigens
    auch bei eingestecktem, aber gerade nicht ladendem Stecker auftreten - das ändert nichts an der
    Klassifikation "eingesteckt", nur die Konsequenz "kein State/kein Verbrauch wird dafür berechnet"."""
    config = _read_current_config()
    entity_id = config.get("sensorMappings", {}).get("wallbox_plugged", "")
    if not entity_id:
        return
    try:
        current = homeassistant_adapter.load_entity_state(entity_id)
    except Exception as e:
        print("[Shyft] Anwesenheits-Log: Wallbox-Status konnte nicht gelesen werden:", repr(e))
        return

    connected = classify_wallbox_connection_state(current.state, config)
    if connected is None:
        return

    hour_dt = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    hour_iso = hour_dt.isoformat()
    try:
        with open(CAR_PRESENCE_LOG_PATH, "r") as f:
            log = json.load(f)
    except Exception:
        log = []

    prev_entry = max((e for e in log if e.get("hour", "") < hour_iso), key=lambda e: e["hour"], default=None)

    soc_entity_id = config.get("sensorMappings", {}).get("electronicvehicle_state_of_charge", "")
    current_soc = None
    if soc_entity_id:
        try:
            current_soc = homeassistant_adapter.read_entity_numeric_value(soc_entity_id)
        except Exception:
            current_soc = None

    entry = {"hour": hour_iso, "connected": connected, "soc": current_soc}
    if not connected:
        battery_capacity_kwh = config.get("carBatteryCapacityKwh")
        state, consumption_kwh = _classify_away_state_and_consumption(prev_entry, hour_dt, current_soc, battery_capacity_kwh)
        if state is not None:
            entry["state"] = state
        if consumption_kwh is not None:
            entry["consumption_kwh"] = consumption_kwh

    log = [e for e in log if e.get("hour") != hour_iso]
    log.append(entry)
    cutoff = (datetime.now(timezone.utc) - timedelta(days=CAR_PRESENCE_LOG_MAX_DAYS)).isoformat()
    log = [e for e in log if e.get("hour", "") >= cutoff]
    log.sort(key=lambda e: e["hour"])

    try:
        with open(CAR_PRESENCE_LOG_PATH, "w") as f:
            json.dump(log, f)
    except Exception as e:
        print("[Shyft] Anwesenheits-Log konnte nicht gespeichert werden:", repr(e))


def away_return_ceiling(hours_away):
    """Feste Sicherheits-Heuristik, unabhängig von der gelernten Tabelle: innerhalb einer normalen
    Tages-Abwesenheit (bis CAR_PRESENCE_AWAY_GRACE_HOURS) keine Einschränkung, danach halbiert
    sich die zulässige Rückkehrwahrscheinlichkeit je weitere CAR_PRESENCE_AWAY_HALF_LIFE_HOURS -
    greift auch dann, wenn die Tabelle mangels Beobachtung (z.B. beim allerersten Urlaub)
    fälschlich eine hohe Rückkehrwahrscheinlichkeit vorschlagen würde."""
    if hours_away <= CAR_PRESENCE_AWAY_GRACE_HOURS:
        return 1.0
    decayed = 0.5 ** ((hours_away - CAR_PRESENCE_AWAY_GRACE_HOURS) / CAR_PRESENCE_AWAY_HALF_LIFE_HOURS)
    return max(CAR_PRESENCE_AWAY_CEILING_FLOOR, decayed)


def car_soc_connect_factor(soc_percent):
    "Je leerer der Akku, desto eher wird eingesteckt - bewusst nur ein begrenzter Faktor (siehe CAR_PRESENCE_SOC_INFLUENCE)."
    soc_percent = max(0.0, min(100.0, soc_percent))
    return 1 + CAR_PRESENCE_SOC_INFLUENCE * (1 - soc_percent / 100)


def compute_hours_away(by_hour, current_connected, now_hour):
    "Anzahl zusammenhängender Stunden (rückwärts ab jetzt), die das Auto als abwesend geloggt ist - stoppt bei der ersten geloggten Anwesenheit oder einer Lücke im Log (die könnte eine unbeobachtete Rückkehr verbergen)."
    if current_connected is not False:
        return 0
    hours = 1
    cursor = now_hour - timedelta(hours=1)
    while by_hour.get(cursor) is False:
        hours += 1
        cursor -= timedelta(hours=1)
    return hours


# Recency-Gewichtung fuer alle aus dem Anwesenheits-Log gelernten Groessen: eine Beobachtung, die
# CAR_PRESENCE_RECENCY_HALF_LIFE_DAYS alt ist, zaehlt halb so viel wie eine von jetzt (danach
# exponentiell weiter abnehmend). Aeltere Fahrgewohnheiten (Jahreszeit, Jobwechsel, ...) verlieren
# so von selbst an Gewicht, ohne hart abgeschnitten zu werden.
CAR_PRESENCE_RECENCY_HALF_LIFE_DAYS = 30

# Cold-Start-Fahrprofil, solange ueberhaupt kein eigener Fahrtag vorliegt (n_driving_days == 0 - z.B.
# Auto gerade erst eingerichtet, oder Akkukapazitaet fehlt, ohne die sich SOC-Rueckgaenge nicht in
# kWh umrechnen lassen). Tagesfahrleistung fix EV_DEFAULT_DAILY_KM (seit 0.0.45.354 keine
# Konfigurationsfrage mehr - der Wert zaehlt nur, bis backfill_car_presence_log aus der HA-Historie
# des Akkustands den ersten echten Fahrtag rekonstruiert hat; ein evtl. noch gespeichertes
# carAvgDailyDistanceKm aelterer Versionen wird ignoriert), km->kWh ueber carConsumptionKwhPer100km (Config, sonst
# EV_DEFAULT_KWH_PER_100KM). Verteilung: an Werktagen je zur Haelfte auf 7-8 und 17-18 Uhr, am
# Wochenende gleichmaessig auf 15-18 Uhr. Sobald echte Fahrtage vorliegen, wird dieses Profil nicht
# mehr genutzt - dann zaehlt der recency-gewichtete historische Tagesdurchschnitt je Wochentag
# (siehe e_day_for_weekday).
CAR_DRIVING_FRACTION_DEFAULT = 0.15
EV_DEFAULT_DAILY_KM = 50
EV_DEFAULT_KWH_PER_100KM = 18
EV_DEFAULT_WEEKDAY_BLOCK_HOURS = [7, 17]
EV_DEFAULT_WEEKEND_BLOCK_HOURS = [15, 16, 17]

# "Fahrt planen" (Dashboard-Button unter "Ladestand Auto"): wie lange das Auto laut Nutzer-Vorgabe
# fuer eine zusaetzliche Fahrt gegebener Distanz abwesend ist - grobe Staffelung statt einer echten
# Reisezeit-Schaetzung (die haette Ziel/Route/Ladepausen als Unbekannte).
def _planned_trip_duration_hours(km):
    if km <= 50:
        return 3
    if km <= 200:
        return 10
    return 24


def _read_planned_car_trips():
    "Liest die geplanten Zusatzfahrten und entfernt dabei bereits abgelaufene (Abwesenheitsfenster vorbei) - kein separater Cleanup-Job noetig."
    try:
        with open(PLANNED_CAR_TRIPS_PATH, "r") as f:
            trips = json.load(f)
    except Exception:
        trips = []
    now_ms = time.time() * 1000
    active = [t for t in trips if isinstance(t, dict) and (t.get("windowEndMs") or 0) > now_ms]
    if len(active) != len(trips):
        _write_planned_car_trips(active)
    return active


def _write_planned_car_trips(trips):
    try:
        with open(PLANNED_CAR_TRIPS_PATH, "w") as f:
            json.dump(trips, f)
    except Exception as e:
        print("[Shyft] Geplante Fahrten konnten nicht gespeichert werden:", repr(e))


def _apply_planned_car_trips(probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, start, current_connected):
    """Ueberschreibt (ERSETZT, addiert nicht) die Anwesenheits-/Verbrauchsprognose fuer das
    Abwesenheitsfenster jeder aktiven geplanten Zusatzfahrt (siehe planCarTrip): das Auto gilt dort
    als vollstaendig abwesend/fahrend, der gesamte Fahrt-kWh-Betrag gleichmaessig auf die
    Fensterstunden verteilt. Aendert die uebergebenen Listen in-place; Stunden ausserhalb des
    aktuellen Horizonts (start..start+len) werden ignoriert.

    Die feste Dauer (3/10/24h, siehe _planned_trip_duration_hours) passt sich NICHT dynamisch an -
    sie laeuft schlicht ab. Ueberholt wird sie stattdessen von der Realitaet: meldet der Live-
    Wallbox-Sensor fuer die AKTUELLE Stunde "eingesteckt", waehrend eine geplante Fahrt laut ihrem
    Fenster noch laufen sollte (Nutzer ist frueher zurueck als angenommen), wird diese Fahrt SOFORT
    verworfen (nicht nur die aktuelle Stunde uebersprungen) - ab dann zaehlt wieder die gelernte
    Prognose statt einer ueberholten Annahme. Persistiert die Streichung in PLANNED_CAR_TRIPS_PATH,
    damit sie nicht bei jedem Aufruf erneut geprueft/verworfen werden muss."""
    trips = _read_planned_car_trips()
    remaining = []
    changed = False
    for trip in trips:
        dep_ms = trip.get("departureMs")
        duration_h = int(trip.get("durationHours") or 0)
        kwh_total = _safe_float(trip.get("kwh"))
        if dep_ms is None or duration_h <= 0 or kwh_total <= 0:
            changed = True
            continue
        departure = datetime.fromtimestamp(dep_ms / 1000, tz=timezone.utc)
        dep_i = int(round((departure - start).total_seconds() / 3600))
        if current_connected and dep_i <= 0 < dep_i + duration_h:
            changed = True  # Auto ist laut Live-Sensor jetzt eingesteckt - Fahrt vorzeitig beendet
            continue
        idxs = [i for i in range(dep_i, dep_i + duration_h) if 0 <= i < len(consumption_kwh_forecast)]
        if not idxs:
            continue
        remaining.append(trip)
        kwh_each = kwh_total / duration_h
        for i in idxs:
            probabilities[i] = 0.0
            standing_probabilities[i] = 0.0
            driving_probabilities[i] = 1.0
            consumption_kwh_forecast[i] = kwh_each
    if changed:
        _write_planned_car_trips(remaining)


# "Verbrauch löschen" (Muelleimer-Icon in der Verbrauchsprognose, Dashboard): der Nutzer weiss es
# fuer eine einzelne Stunde besser als die gelernte Prognose (z.B. eine faelschlich vorhergesagte
# Fahrt). Anders als PLANNED_CAR_TRIPS_PATH (fuegt eine ZUSAETZLICHE Fahrt hinzu) wird hier eine
# Stunde auf "abwesend, aber keine Fahrt" (steht, 0 kWh) festgenagelt, bis sie in der Vergangenheit
# liegt - siehe deleteConsumptionForecast.
CAR_PRESENCE_MANUAL_ABSENCE_PATH = "/data/car_presence_manual_absence.json"


def _read_manual_absence_hours():
    "Liste der per Muelleimer-Icon geloeschten Stunden (Unix-ms, volle Stunde) - bereits vergangene werden beim Lesen automatisch entfernt, kein separater Cleanup-Job noetig (gleiches Muster wie _read_planned_car_trips)."
    try:
        with open(CAR_PRESENCE_MANUAL_ABSENCE_PATH, "r") as f:
            hours_ms = json.load(f)
    except Exception:
        hours_ms = []
    now_ms = time.time() * 1000
    active = [h for h in hours_ms if isinstance(h, (int, float)) and h + 3600000 > now_ms]
    if len(active) != len(hours_ms):
        _write_manual_absence_hours(active)
    return active


def _write_manual_absence_hours(hours_ms):
    try:
        with open(CAR_PRESENCE_MANUAL_ABSENCE_PATH, "w") as f:
            json.dump(hours_ms, f)
    except Exception as e:
        print("[Shyft] Manuelle Abwesenheits-Korrekturen konnten nicht gespeichert werden:", repr(e))


def _apply_manual_absence_overrides(probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, start):
    "Erzwingt fuer jede per Muelleimer-Icon geloeschte Stunde den Zustand 'steht' mit 0 kWh Verbrauch - NACH _apply_planned_car_trips aufgerufen, damit eine manuelle Korrektur immer Vorrang vor einer geplanten Zusatzfahrt hat."
    manual_hours = set(int(h) for h in _read_manual_absence_hours())
    if not manual_hours:
        return
    for i in range(len(consumption_kwh_forecast)):
        hour_ms = int((start + timedelta(hours=i)).timestamp() * 1000)
        if hour_ms in manual_hours:
            probabilities[i] = 0.0
            standing_probabilities[i] = 1.0
            driving_probabilities[i] = 0.0
            consumption_kwh_forecast[i] = 0.0


def _recency_weight(sample_dt, now):
    "Exponentieller Abfall nach Alter - siehe CAR_PRESENCE_RECENCY_HALF_LIFE_DAYS."
    age_days = max(0.0, (now - sample_dt).total_seconds() / 86400.0)
    return 0.5 ** (age_days / CAR_PRESENCE_RECENCY_HALF_LIFE_DAYS)


def _recency_weighted_mean(samples, now):
    "samples: Liste von (datetime, zahl). Recency-gewichteter Mittelwert, oder None wenn leer. Bei genau einer Beobachtung ist diese die alleinige Grundlage (das Gewicht kuerzt sich weg)."
    total_w = 0.0
    acc = 0.0
    for ts, value in samples:
        w = _recency_weight(ts, now)
        total_w += w
        acc += w * value
    return (acc / total_w) if total_w > 0 else None


def compute_car_presence_forecast(hours=48, buffer_hours=0, return_meta=False):
    """hours-ahead (default 48h) stuendliche Anwesenheits- und EV-Verbrauchsprognose aus
    CAR_PRESENCE_LOG_PATH, in zwei getrennten Stufen. buffer_hours: wie viele der letzten
    Horizontstunden nur Puffer sind (siehe build_ev_optimizer_fields) und deshalb NICHT als
    Notnagel-Ziel taugen - die "letzte Stunde im Optimierungszeitraum" ist dann hours-1-buffer_hours.

    1. Anwesenheit: time-inhomogene Markov-Kette (Wochentag, Stunde, aktueller Zustand), forward-
       simuliert ab dem live beobachteten Zustand. Alle gelernten Raten sind recency-gewichtet
       (siehe _recency_weight); schon EINE Beobachtung fuer einen (Wochentag, Stunde)-Bucket
       genuegt, um sie statt des groben Fallbacks zu nutzen - der Fallback greift nur bei GAR
       keiner Beobachtung.
    2. EV-Verbrauch: NICHT als P(fahren)*Ø-Verbrauch pro Stunde verschmiert. Stattdessen wird je
       Kalendertag eine Tagesfahrleistung E_day bestimmt - recency-gewichteter historischer
       Tagesdurchschnitt (kWh) JE WOCHENTAG (Mo..So einzeln, siehe e_day_for_weekday), inkl.
       fahrtloser Tage als 0 - und VOLLSTAENDIG auf die Stunden verteilt, deren prognostizierter
       Zustand "fährt" ist
       (groesster der drei exklusiven Zustaende eingesteckt/steht/fährt), gewichtet nach
       P(fährt). eingesteckt/steht-Stunden bekommen immer 0. Damit gilt per Konstruktion:
       Summe(consumption_kwh_forecast ueber den Tag) == E_day (fuer VOLLE Tage mit Fahrstunde), und ein
       Wert > 0 steht genau in den Fahrstunden. ev_usage_h (siehe build_ev_optimizer_fields) ist eine Obermenge davon - es
       umfasst zusaetzlich "steht"-Stunden (abwesend, aber nicht fahrend), da das Auto auch dann
       nicht an der Wallbox laden kann. Sieht das
       Modell fuer einen Tag keine Fahrstunde, wandert dessen E_day auf die letzte Stunde des
       Optimierungszeitraums (Notnagel). Ohne jeden Fahrtag greift ein festes Default-Profil
       (EV_DEFAULT_*).

    Rueckgabe zusaetzlich consumption_basis: "default" (kein Fahrtag -> Default-Profil), "learning"
    (1..CAR_PRESENCE_MIN_SAMPLES-1 Fahrtage) oder "ok" (>= CAR_PRESENCE_MIN_SAMPLES Fahrtage) -
    steuert Hinweistext und ~-Markierung im Dashboard.

    return_meta=True haengt der Rueckgabe ein dict an: {"simulatedHours": [Indizes der Stunden, deren Verbrauch der
    "Notnagel" (siehe oben) simuliert hat], "atHomeUnplugged": True, wenn das Auto laut Sensor "Auto - Zuhause?" zu Hause, aber nicht
    eingesteckt ist (Stunde 0 zaehlt dann als "zu Hause")} - fuer die Kennzeichnung in "Prognose im Detail".
    """
    try:
        with open(CAR_PRESENCE_LOG_PATH, "r") as f:
            log = json.load(f)
    except Exception:
        log = []

    entries = []
    for item in log:
        try:
            entries.append((datetime.fromisoformat(item["hour"]), bool(item["connected"]), item))
        except Exception:
            continue
    entries.sort(key=lambda e: e[0])
    by_hour = {ts: connected for ts, connected, _ in entries}
    now = datetime.now(timezone.utc)

    transitions_by_state = {}    # (weekday, hour, from_connected) -> [(ts, 1.0 wenn Folgestunde eingesteckt)]
    marginal = {}               # (weekday, hour) -> [(ts, 1.0 wenn eingesteckt)]
    overall = []                # roh/ungewichtet - nur fuer den Stationaer-Prior im transition-Fallback
    away_driving_by_bucket = {}  # (weekday, hour) -> [(ts, 1.0 wenn "fährt", 0.0 wenn "steht")]
    daily_total_kwh = {}         # lokales Kalenderdatum -> Summe kWh "fährt" (0.0 fuer Tage ohne Fahrt)

    for ts, connected, item in entries:
        overall.append(1.0 if connected else 0.0)
        marginal.setdefault((ts.weekday(), ts.hour), []).append((ts, 1.0 if connected else 0.0))
        next_ts = ts + timedelta(hours=1)
        if next_ts in by_hour:
            transitions_by_state.setdefault((ts.weekday(), ts.hour, connected), []).append(
                (ts, 1.0 if by_hour[next_ts] else 0.0))

        local_date = ts.astimezone(get_ha_timezone()).date()
        daily_total_kwh.setdefault(local_date, 0.0)

        away_state = item.get("state")
        # "unterwegs" war der Name des Fahr-Zustands vor der Umbenennung in "fährt" - bereits
        # geloggte Eintraege (CAR_PRESENCE_LOG_PATH) behalten den alten Wert dauerhaft, daher hier
        # als Synonym mitbehandeln, sonst wuerde die Lernbasis beim Update schlagartig einen Teil
        # ihrer Historie verlieren.
        is_driving_state = away_state in ("fährt", "unterwegs")
        if not connected and (away_state == "steht" or is_driving_state):
            away_driving_by_bucket.setdefault((ts.weekday(), ts.hour), []).append(
                (ts, 1.0 if is_driving_state else 0.0))
            consumption_kwh = item.get("consumption_kwh")
            if is_driving_state and consumption_kwh is not None:
                daily_total_kwh[local_date] += consumption_kwh

    overall_rate = (sum(overall) / len(overall)) if overall else 0.5

    # E_day: recency-gewichteter Tagesdurchschnitt (kWh, inkl. der 0-Tage) - JE WOCHENTAG einzeln
    # (Mo..So), damit ein dominanter Fahrtag (z.B. immer Donnerstag Langstrecke) nicht mit den
    # ruhigen Tagen verwaschen wird. Rueckfallkette pro Wochentag: eigene Beobachtungen (>=1 Tag) ->
    # sonst die Gruppe {Werktag bzw. Wochenende} -> sonst alle Tage -> sonst das Default-Profil.
    daily_totals_by_weekday = {wd: [] for wd in range(7)}
    for local_date, total in daily_total_kwh.items():
        day_dt = datetime(local_date.year, local_date.month, local_date.day, 12, tzinfo=timezone.utc)
        daily_totals_by_weekday[local_date.weekday()].append((day_dt, total))
    n_driving_days = sum(1 for v in daily_total_kwh.values() if v > 0)
    coldstart = n_driving_days == 0

    config = _read_current_config()
    default_km = EV_DEFAULT_DAILY_KM
    default_kwh_per_100 = config.get("carConsumptionKwhPer100km") or EV_DEFAULT_KWH_PER_100KM
    default_e_day = max(0.0, float(default_km) * float(default_kwh_per_100) / 100.0)

    if coldstart:
        consumption_basis = "default"
    elif n_driving_days < CAR_PRESENCE_MIN_SAMPLES:
        consumption_basis = "learning"
    else:
        consumption_basis = "ok"

    def e_day_for_weekday(wd):
        if coldstart:
            return default_e_day
        own = daily_totals_by_weekday.get(wd, [])
        m = _recency_weighted_mean(own, now)
        if m is not None:
            return m
        group_wds = range(5, 7) if wd >= 5 else range(5)
        group_samples = [s for g in group_wds for s in daily_totals_by_weekday.get(g, [])]
        m = _recency_weighted_mean(group_samples, now)
        if m is not None:
            return m
        m = _recency_weighted_mean([s for lst in daily_totals_by_weekday.values() for s in lst], now)
        return m if m is not None else default_e_day

    def marginal_rate(weekday, hour):
        m = _recency_weighted_mean(marginal.get((weekday, hour), []), now)
        return (m, False) if m is not None else (overall_rate, True)

    def transition_rate(weekday, hour, from_connected):
        m = _recency_weighted_mean(transitions_by_state.get((weekday, hour, from_connected), []), now)
        if m is not None:
            return m, False
        # Stationaer-Prior (unveraendert): p_hh/p_ah so gewaehlt, dass die stationaere Verteilung der
        # Markov-Kette exakt overall_rate ergibt - kurzfristig starke Persistenz ("Zustand bleibt"),
        # langfristig Rueckkehr zur historischen Einsteck-Quote statt zu einem willkuerlichen 50/50.
        p_hh = max(CAR_PRESENCE_PERSISTENCE_FALLBACK, overall_rate)
        p_ah = 1.0 if overall_rate >= 1.0 else overall_rate * (1 - p_hh) / (1 - overall_rate)
        return min(1.0, p_hh if from_connected else p_ah), True

    def driving_fraction(weekday, hour):
        m = _recency_weighted_mean(away_driving_by_bucket.get((weekday, hour), []), now)
        return m if m is not None else CAR_DRIVING_FRACTION_DEFAULT

    sensor_mappings = config.get("sensorMappings", {})

    entity_id = sensor_mappings.get("wallbox_plugged", "")
    current_connected = None
    if entity_id:
        try:
            current_state = homeassistant_adapter.load_entity_state(entity_id)
            current_connected = classify_wallbox_connection_state(current_state.state, config)
        except Exception as e:
            print("[Shyft] Anwesenheitsprognose: aktueller Wallbox-Status konnte nicht gelesen werden:", repr(e))

    soc_entity_id = sensor_mappings.get("electronicvehicle_state_of_charge", "")
    soc_factor = 1.0
    if soc_entity_id:
        try:
            soc_factor = car_soc_connect_factor(homeassistant_adapter.read_entity_numeric_value(soc_entity_id))
        except Exception as e:
            _print_throttled("anwesenheit_akkustand", "[Shyft] Anwesenheitsprognose: Akkustand konnte nicht gelesen werden: " + repr(e))

    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    labels = [(start + timedelta(hours=i)).isoformat() for i in range(hours)]
    # Zustand "zu Hause": Auto ist da, aber nicht eingesteckt (Sensor "Auto - Zuhause?"). Die laufende Stunde zaehlt als
    # abwesend (Zeit zum Einstecken), ab der Folgestunde als "kann laden" - die Prognose startet dann so, als waere es eingesteckt.
    at_home_unplugged = current_connected is False and read_car_home_state(config) is True
    hours_away_now = 0 if at_home_unplugged else compute_hours_away(by_hour, current_connected, start)

    probabilities = []
    if current_connected is None:
        p, _ = marginal_rate(start.weekday(), start.hour)
    else:
        p = 1.0 if current_connected else 0.0
    probabilities.append(p)
    if at_home_unplugged:
        p = 1.0  # Ausgangspunkt der Markov-Kette fuer die Folgestunden; probabilities[0] bleibt 0.0
    for i in range(1, hours):
        source_ts = start + timedelta(hours=i - 1)
        p_home_given_home, _ = transition_rate(source_ts.weekday(), source_ts.hour, True)
        p_home_given_away, _ = transition_rate(source_ts.weekday(), source_ts.hour, False)
        p_home_given_away *= soc_factor
        if hours_away_now > 0:
            p_home_given_away = min(p_home_given_away, away_return_ceiling(hours_away_now + i))
        p_home_given_away = min(1.0, p_home_given_away)
        p = p * p_home_given_home + (1 - p) * p_home_given_away
        probabilities.append(p)

    p_away_list = [1.0 - p for p in probabilities]

    # Drei EXKLUSIVE Zustaende je Stunde: eingesteckt / steht / fährt. eingesteckt = P(connected),
    # der Rest wird ueber den historischen Fahranteil dieses (Wochentag, Stunde)-Buckets in steht vs.
    # fährt aufgeteilt. Der prognostizierte Zustand einer Stunde ist der groesste der drei -
    # dieselbe Klassifikation, die auch der Chart-Balken und die Verbrauchsliste zeigen. Verbrauch
    # wird NUR auf Stunden mit prognostiziertem Zustand "fährt" verteilt (siehe unten): ein
    # eingestecktes oder stehendes Auto kann definitionsgemaess keinen Fahrstrom verbrauchen.
    standing_probabilities = []
    driving_probabilities = []
    for i in range(hours):
        ts_i = start + timedelta(hours=i)
        frac_driving = driving_fraction(ts_i.weekday(), ts_i.hour)
        driving_probabilities.append(p_away_list[i] * frac_driving)
        standing_probabilities.append(p_away_list[i] * (1.0 - frac_driving))

    def _is_predicted_driving(i):
        "True, wenn der wahrscheinlichste der drei Zustaende 'fährt' ist (Gleichstand mit eingesteckt zaehlt als fährt, damit E_day nicht verloren geht)."
        return driving_probabilities[i] > standing_probabilities[i] and driving_probabilities[i] >= probabilities[i]

    # E_day je Kalendertag VOLLSTAENDIG auf dessen als "fährt" prognostizierte Stunden verteilen
    # (bzw. im Cold-Start auf die festen Default-Bloecke der Gruppe - die SIND die simulierte Fahrt).
    consumption_kwh_forecast = [0.0] * hours
    simulated_hours = set()
    day_indices = {}
    for i in range(hours):
        day_indices.setdefault((start + timedelta(hours=i)).astimezone(get_ha_timezone()).date(), []).append(i)

    for local_date, idxs in day_indices.items():
        e_day = e_day_for_weekday(local_date.weekday())
        if e_day <= 0:
            continue
        scale = 1.0
        if coldstart:
            block_hours = EV_DEFAULT_WEEKEND_BLOCK_HOURS if local_date.weekday() >= 5 else EV_DEFAULT_WEEKDAY_BLOCK_HOURS
            target_idxs = [i for i in idxs if (start + timedelta(hours=i)).astimezone(get_ha_timezone()).hour in block_hours]
            weights = [1.0] * len(target_idxs)
        else:
            target_idxs = [i for i in idxs if _is_predicted_driving(i)]
            weights = [driving_probabilities[i] for i in target_idxs]
        if not target_idxs:
            # Kein prognostizierter Abwesenheitsblock fuer diesen Tag: E_day trotzdem im Plan
            # halten, aber auf die letzte Stunde des Optimierungszeitraums schieben (Nutzer-Vorgabe)
            # - dort verzerrt ein erfundener Verbrauch die Optimierung am wenigsten (maximaler
            # Vorlauf, und die Stunde wird laengst durch frische Daten ersetzt, bevor sie eintritt),
            # statt eine plausibel aussehende naheliegende Stunde zu treffen. Mehrere solche Tage
            # summieren sich dort auf (deshalb +=).
            # Ein nur ANGESCHNITTENER Tag (heute, wenn schon Stunden vorbei sind, bzw. der letzte Tag am Rand des
            # Zeitraums, z.B. nur 0-4 Uhr) bekommt dabei nur den anteiligen Tagesverbrauch (Stunden im Zeitraum / 24) -
            # sonst landete z.B. ein kompletter Sonntags-Durchschnitt wegen 4 Stunden im Zeitraum in EINER Stunde.
            target_idxs = [max(0, hours - 1 - buffer_hours)]
            weights = [1.0]
            scale = min(1.0, len(idxs) / 24.0)
            simulated_hours.add(target_idxs[0])
        wsum = sum(weights) or 1.0
        for i, w in zip(target_idxs, weights):
            consumption_kwh_forecast[i] += e_day * scale * w / wsum

    # Geplante Zusatzfahrten (siehe planCarTrip) ERSETZEN die gelernte Prognose fuer ihr
    # Abwesenheitsfenster - danach erst low_data_basis/Rueckgabe, damit ev_usage_h/d_ev_kwh
    # (build_ev_optimizer_fields liest dieselbe Funktion) sie automatisch mitbekommen.
    # current_connected: falls das Auto laut Live-Sensor JETZT eingesteckt ist, obwohl eine Fahrt
    # noch laufen sollte, wird die Realitaet bevorzugt (siehe _apply_planned_car_trips).
    _apply_planned_car_trips(probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, start, current_connected)
    _apply_manual_absence_overrides(probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, start)

    low_data_basis = [consumption_basis != "ok"] * hours

    result = (labels, probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, low_data_basis, consumption_basis)
    if return_meta:
        return result + ({"simulatedHours": sorted(i for i in simulated_hours if consumption_kwh_forecast[i] > 0),
                          "atHomeUnplugged": at_home_unplugged},)
    return result


def build_ev_optimizer_fields(config, optimizer_period=48):
    """Builds the ev_usage_h/d_ev_kwh fields shyft's Java optimizer expects (see
    ExternalOptimizerInput.evUsageH/dEvKwh and EVDemandList in the shyft repo), sourced from our
    own compute_car_presence_forecast() instead of a Bubble TimeScheduleEntity.

    Returns {} if no EV/wallbox integration is configured (matches configured("auto") in
    compute_energy_flow_data) - Julia's isempty(ev_usage_h) check then correctly excludes the EV
    from optimization, same as before.

    Otherwise returns:
      - "ev_usage_h": compact ";"-joined list of 1-based hour indices where the car is predicted
        to be AWAY from the wallbox - both "fährt" (driving, d_ev_kwh > 0) AND "steht" (away but
        not driving, e.g. parked at work, d_ev_kwh stays 0 for these) count as away here. Nur
        "eingesteckt" (predicted the most likely of the three exclusive states) bleibt draussen.
        Ohne die "steht"-Stunden mit einzuschliessen saehe der Optimierer eine solche Stunde wie
        eine ganz normale Zuhause-Stunde und koennte faelschlich eine Ladung einplanen, obwohl das
        Auto gar nicht an der Wallbox ist (siehe CHANGELOG). Frueher (vor diesem Fix) war
        ev_usage_h exakt "die Stunden mit d_ev_kwh > 0", 1:1 EVDemandList.getValue(lineNumber) im
        urspruenglichen shyft ("the lines with demandInKwh > 0") - jetzt eine echte Obermenge davon.
      - "d_ev_kwh": ";"-joined per-hour expected consumption (kWh), one value per hour, exactly 0
        outside predicted trips; the per-day sum equals E_day. 1:1 dieselben Werte wie
        consumptionKwh im Dashboard (/dashboard/car-presence-forecast).
      - "baseTime": ISO timestamp of the first hour (hour 1), so Java can re-align if processing
        slips into the next full hour before this reaches the optimizer.

    optimizer_period is the site's (variable) optimization horizon in hours (see "Optimization
    Periods Site" in staticConfig, default 48). We compute one extra hour (optimizer_period + 1)
    as a buffer for that same clock-drift reason.

    If d_ev_kwh is all zero within optimizer_period (e.g. history shows a car that never drives),
    Julia would treat this as "no EV" (isempty(ev_usage_h)) and disable charging entirely even
    though a car IS configured - see the isempty(ev_usage_h) bypass in run_SHEMS.jl. To avoid that
    false negative, we force in the single most-likely-away hour (within optimizer_period) then.
    """
    has_ev = bool(config.get("integrationMappings", {}).get("auto"))
    if not has_ev:
        return {}

    hours = optimizer_period + 1
    labels, probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, _, _ = \
        compute_car_presence_forecast(hours=hours, buffer_hours=1)

    # "Away" = die vorhergesagt wahrscheinlichste der drei exklusiven Zustaende ist NICHT
    # "eingesteckt" - deckt sowohl "faehrt" (consumption_kwh_forecast > 0) als auch "steht" ab
    # (siehe Docstring oben).
    usage_hours_zero_based = [
        i for i in range(hours)
        if consumption_kwh_forecast[i] > 0
        or not (probabilities[i] >= standing_probabilities[i] and probabilities[i] >= driving_probabilities[i])
    ]

    # Fallback only looks within optimizer_period (not the buffer hour) - see docstring.
    if not any(i < optimizer_period for i in usage_hours_zero_based):
        away_probabilities = [1 - p for p in probabilities]
        most_likely_away = max(range(optimizer_period), key=lambda i: away_probabilities[i])
        usage_hours_zero_based.append(most_likely_away)
        usage_hours_zero_based.sort()

    ev_usage_h = ";".join(str(i + 1) for i in usage_hours_zero_based)
    d_ev_kwh = ";".join(f"{v:.3f}" for v in consumption_kwh_forecast)

    return {
        "ev_usage_h": ev_usage_h,
        "d_ev_kwh": d_ev_kwh,
        "baseTime": labels[0],
    }


# Bewusst noch kein eigenes Konfigurationsfeld ("Warmwasserbedarf pro Tag") - erstmal ein fixer
# Default, gleichmaessig auf die Tagesstunden verteilt statt eines echten Verbrauchsprofils. Ein
# Eingabefeld dafuer ist ein moeglicher naechster Schritt, aber bewusst noch nicht Teil hiervon.
HOT_WATER_DEFAULT_KWH_PER_DAY = 10.0
HOT_WATER_START_HOUR = 6   # inklusive
HOT_WATER_END_HOUR = 22    # exklusiv - Verbrauch faellt also auf die Stunden 6:00 bis 21:59


def build_hot_water_optimizer_fields(config, optimizer_period=48):
    """Baut hw_usage_h/hotwaterkwh fuer shyfts Optimierer, im selben Format wie ev_usage_h/d_ev_kwh
    (siehe build_ev_optimizer_fields) - 1-basierte, ";"-getrennte Stunden-Indizes ab der aktuellen
    (auf die volle Stunde abgerundeten) Stunde als "Stunde 1":
      - "hw_usage_h": kompakte Liste der Stunden-Indizes, in denen ueberhaupt Warmwasser verbraucht
        wird (also z.B. bei einer um 4 Uhr erzeugten JSON "3;4;5;...;18" fuer 6 bis 21 Uhr - Stunde
        1 = 4-5 Uhr, Stunde 3 = 6-7 Uhr, die erste mit Verbrauch).
      - "hotwaterkwh": dichter Stunden-Array (ein Wert je Stunde, auch 0) mit dem erwarteten
        Warmwasserverbrauch (kWh) - HOT_WATER_DEFAULT_KWH_PER_DAY gleichmaessig verteilt auf die
        Stunden zwischen HOT_WATER_START_HOUR und HOT_WATER_END_HOUR, sonst 0.
      - "baseTime": wie bei ev_usage_h, ISO-Zeitstempel der Stunde 1.

    Reines Default-Verhalten (keine Forecast-/Sensordaten-Abhaengigkeit) - im Gegensatz zu
    build_ev_optimizer_fields braucht es deshalb auch keinen Fallback fuer "nichts ueberschreitet
    die Schwelle", jede Stunde zwischen Start/Ende hat immer denselben festen Wert.

    Gibt {} zurueck, wenn keine Waermepumpe konfiguriert ist (mirrors build_ev_optimizer_fields's
    "kein Auto" -> {}-Verhalten).
    """
    if not _is_hot_water_device_configured(config):
        return {}

    hours = optimizer_period + 1
    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    labels = [(start + timedelta(hours=i)).isoformat() for i in range(hours)]

    active_hour_count = HOT_WATER_END_HOUR - HOT_WATER_START_HOUR
    kwh_per_active_hour = HOT_WATER_DEFAULT_KWH_PER_DAY / active_hour_count
    # "Warmwassermodus aktiviert?" = aus: kein Warmwasserbedarf an den Optimierer (alle Stunden 0, keine Verbrauchsstunden) - dann plant er kein Warmwasser,
    # ohne dass am Optimierer etwas geaendert werden muss. Der Wert ist optional (nicht zugeordnet = an), bei "unknown" gilt der letzte bekannte Zustand.
    dhw_activated = resolve_dhw_activated(config, homeassistant_adapter)

    usage_hours_zero_based = []
    hotwaterkwh_values = []
    for i in range(hours):
        hour_of_day = (start + timedelta(hours=i)).hour
        if dhw_activated and HOT_WATER_START_HOUR <= hour_of_day < HOT_WATER_END_HOUR:
            usage_hours_zero_based.append(i)
            hotwaterkwh_values.append(kwh_per_active_hour)
        else:
            hotwaterkwh_values.append(0.0)

    hw_usage_h = ";".join(str(i + 1) for i in usage_hours_zero_based)
    hotwaterkwh = ";".join(f"{v:.3f}" for v in hotwaterkwh_values)

    return {
        "hw_usage_h": hw_usage_h,
        "hotwaterkwh": hotwaterkwh,
        "baseTime": labels[0],
    }


@app.route("/dashboard/car-presence-forecast", methods=["GET"])
def carPresenceForecast():
    config = _read_current_config()
    try:
        optimizer_period = int(config.get("optimizationPeriodsSite") or 48)
    except (TypeError, ValueError):
        optimizer_period = 48
    # Exakt dieselbe Berechnung wie fuer die an den Optimierer gehenden Felder (build_ev_optimizer_fields: Zeitraum + 1
    # Pufferstunde) - die Anzeige zeigt dann genau das, was der Optimierer bekommt, auch die vom "Notnagel" simulierte
    # Fahrt am Ende des Zeitraums. Die Pufferstunde selbst wird nicht mit angezeigt.
    (labels, probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, low_data_basis,
     consumption_basis, meta) = compute_car_presence_forecast(hours=optimizer_period + 1, buffer_hours=1, return_meta=True)
    labels, probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, low_data_basis = (
        series[:optimizer_period] for series in (labels, probabilities, standing_probabilities, driving_probabilities, consumption_kwh_forecast, low_data_basis))
    simulated = set(meta.get("simulatedHours", []))

    def _state(i):
        c, s, d = probabilities[i], standing_probabilities[i], driving_probabilities[i]
        if d >= c and d >= s:
            return "fährt"
        return "eingesteckt" if c >= s else "steht"

    # Stunde 0 mit Zustand "zu Hause": Auto da, aber nicht eingesteckt (zaehlt fuer den Optimierer als abwesend, siehe compute_car_presence_forecast).
    at_home = [False] * len(labels)
    if meta.get("atHomeUnplugged") and at_home and probabilities[0] == 0.0 and consumption_kwh_forecast[0] == 0.0:
        at_home[0] = True

    # Die an den Optimierer gehenden Felder (build_ev_optimizer_fields) MIT ausgeben, damit die
    # Prognose 1:1 gegen die tatsaechliche input.csv geprueft werden kann.
    optimizer_input = {}
    try:
        optimizer_input = build_ev_optimizer_fields(config, optimizer_period=optimizer_period)
    except Exception as e:
        print("[Shyft] car-presence-forecast: build_ev_optimizer_fields fehlgeschlagen:", repr(e))

    return jsonify({
        "status": "success",
        "labels": labels,
        "probabilities": [round(p, 3) for p in probabilities],
        "standingProbabilities": [round(p, 3) for p in standing_probabilities],
        "drivingProbabilities": [round(p, 3) for p in driving_probabilities],
        "state": ["zu Hause" if at_home[i] else _state(i) for i in range(len(labels))],
        "atHome": at_home,
        "consumptionKwh": [round(v, 3) for v in consumption_kwh_forecast],
        "simulatedHours": [i in simulated for i in range(len(labels))],
        "consumptionBasis": consumption_basis,
        "lowDataBasis": low_data_basis,
        "dEvKwh": optimizer_input.get("d_ev_kwh"),
        "evUsageH": optimizer_input.get("ev_usage_h"),
    })


@app.route("/dashboard/plan-trip", methods=["POST"])
def planCarTrip():
    """'Fahrt planen'-Button (Dashboard, unter 'Ladestand Auto'): legt eine einmalige geplante
    Zusatzfahrt an (siehe _apply_planned_car_trips/compute_car_presence_forecast - ERSETZT die
    gelernte Prognose fuer ihr Abwesenheitsfenster, statt sie zu addieren) und stoesst danach sofort
    denselben Sync wie der 'Optimierung anstoßen'-Button an (/trigger), damit der naechste Ladeplan
    die Fahrt beruecksichtigt."""
    data = request.get_json(force=True, silent=True) or {}
    departure_iso = data.get("departureIso")
    km = _safe_float(data.get("km"))
    if not departure_iso or km <= 0:
        return jsonify({"status": "error", "message": "Bitte Abfahrtszeit und Kilometer angeben."}), 400
    try:
        departure = datetime.fromisoformat(departure_iso)
        if departure.tzinfo is None:
            departure = departure.replace(tzinfo=timezone.utc)
    except Exception:
        return jsonify({"status": "error", "message": "Ungültige Abfahrtszeit."}), 400
    if departure < datetime.now(timezone.utc) - timedelta(minutes=5):
        return jsonify({"status": "error", "message": "Die Abfahrtszeit liegt in der Vergangenheit."}), 400

    config = _read_current_config()
    kwh_per_100 = config.get("carConsumptionKwhPer100km") or EV_DEFAULT_KWH_PER_100KM
    duration_hours = _planned_trip_duration_hours(km)
    kwh = round(km * float(kwh_per_100) / 100.0, 3)
    window_end = departure + timedelta(hours=duration_hours)

    trips = _read_planned_car_trips()
    trips.append({
        "id": f"trip_{int(time.time() * 1000)}",
        "departureMs": int(departure.timestamp() * 1000),
        "durationHours": duration_hours,
        "km": km,
        "kwh": kwh,
        "windowEndMs": int(window_end.timestamp() * 1000),
    })
    _write_planned_car_trips(trips)

    return sync_site_data()


@app.route("/dashboard/delete-consumption-forecast", methods=["POST"])
def deleteConsumptionForecast():
    """Muelleimer-Icon in der Verbrauchsprognose (Dashboard, unter 'Ladestand Auto'): nagelt die
    angegebene Stunde dauerhaft auf 'abwesend, keine Fahrt' fest (siehe
    _apply_manual_absence_overrides). Stoesst ANDERS als planCarTrip absichtlich KEINE sofortige
    Neu-Optimierung an - das Frontend sammelt mehrere kurz hintereinander geloeschte Stunden erst
    per 10s-Debounce und stoesst danach einmal /trigger an, statt bei jedem Klick einen eigenen
    Optimierungslauf zu verursachen."""
    data = request.get_json(force=True, silent=True) or {}
    try:
        hour_ms = int(data.get("hourMs"))
    except (TypeError, ValueError):
        return jsonify({"status": "error", "message": "hourMs fehlt oder ist ungültig."}), 400
    hours = _read_manual_absence_hours()
    if hour_ms not in hours:
        hours.append(hour_ms)
        _write_manual_absence_hours(hours)
    return jsonify({"status": "success"})


def mapToResponse(response):
    result = []
    for item in response:
        attributes = item.get("attributes", {})
        unitOfMeasurement = attributes.get("unit_of_measurement", "")
        stateAndUnit = item["state"] + " " + unitOfMeasurement if unitOfMeasurement else item["state"]
        friendly_name = attributes.get("friendly_name", "")
        # Anzeigeformat "Anzeigename (entity_id, Wert Einheit)"; ohne (abweichenden) Anzeigenamen
        # "entity_id (Wert Einheit)" - siehe extractEntityId in www/app.js, das beide Formen zurueckparst.
        if friendly_name and friendly_name != item["entity_id"]:
            label = f'{friendly_name} ({item["entity_id"]}, {stateAndUnit})'
        else:
            label = f'{item["entity_id"]} ({stateAndUnit})'
        result.append({
            "entity_id": item["entity_id"],
            "label": label,
            "friendly_name": friendly_name,
            "device_class": attributes.get("device_class", ""),
            "state": item["state"],
            "unit": unitOfMeasurement,
        })
    return jsonify(result)


def build_number_script_config(entity_id, control):
    "Builds a script that sets entity_id to a target_value passed in at call time - mirrors blueprints/heizung_soll_temperatur.yaml"
    domain = entity_id.split(".")[0]
    if domain == "number":
        action = {
            "action": "number.set_value",
            "target": {"entity_id": entity_id},
            "data": {"value": "{{ target_value }}"}
        }
    elif domain == "climate":
        action = {
            "action": "climate.set_temperature",
            "target": {"entity_id": entity_id},
            "data": {"temperature": "{{ target_value }}"}
        }
    else:
        return None

    return {
        "alias": control["script_alias"],
        "fields": {
            "target_value": {
                "name": control["field_label"],
                "description": control["field_description"],
                "selector": {"number": {"min": control["min"], "max": control["max"], "step": control["step"]}}
            }
        },
        "sequence": [action]
    }


def _not_writable_entity_message(entity_id):
    "Klartext, warum aus entity_id kein Steuer-Skript entsteht (nur number.* und climate.* lassen sich beschreiben)."
    domain = entity_id.split(".")[0]
    kind = "ein reiner Sensor (nur lesbar)" if domain == "sensor" else f"eine {domain}-Entität"
    return (f"„{entity_id}“ ist {kind} und kann nicht beschrieben werden. Für „Direkt steuern“ bitte eine number.- oder "
            f"climate.-Entität zuordnen (bei Viessmann/ViCare meist die Solltemperatur-Einstellung des Heizkreises) "
            f"oder die Steuerung über eine eigene Home-Assistant-Automation wählen.")


SCRIPT_OWNER_PREFIX = "shyft-addon-owner="
_own_script_slug_cache = None


def _own_script_slug():
    "Slug dieses Add-ons (Supervisor /addons/self/info), 1x gecacht; None, wenn nicht lesbar."
    global _own_script_slug_cache
    if _own_script_slug_cache is None:
        try:
            _own_script_slug_cache = _own_panel_path() or None
        except Exception as e:
            print("[Shyft] Eigener Add-on-Slug nicht lesbar:", repr(e))
    return _own_script_slug_cache


def _script_owner(script_config):
    "Slug des Add-ons, das dieses Hilfsskript angelegt hat (steht in der description), sonst None (Skript ohne Markierung, z.B. aelteres Add-on)."
    description = (script_config or {}).get("description") or ""
    if SCRIPT_OWNER_PREFIX not in description:
        return None
    return description.split(SCRIPT_OWNER_PREFIX, 1)[1].split()[0].strip(".,;)") or None


def sync_number_script(control_key, entity_id, startup=False, previous_entity_id=""):
    """Creates/updates or removes an auto-managed control's script so it always targets the currently mapped entity. Returns the resulting actorMappings value.
    Loeschen ist bewusst vorsichtig, weil sich mehrere shyft-Add-ons in einer HA-Instanz dieselben Skript-Namen teilen
    koennen: Beim Start (startup=True) wird nie geloescht, und bei leerer Zuordnung nur ein Skript, das dieses Add-on
    selbst angelegt hat (Markierung in der description) - bzw. ein unmarkiertes aelteres, wenn hier vorher eine Entitaet
    zugeordnet war (previous_entity_id). Ein Skript eines anderen Add-ons bleibt unangetastet."""
    control = AUTO_MANAGED_CONTROLS[control_key]
    script_id = control["script_id"]
    own_slug = _own_script_slug()
    if not entity_id:
        if startup:
            return ""
        existing = homeassistant_adapter.get_script_config(script_id)
        if existing is None:
            return ""
        owner = _script_owner(existing)
        if owner and owner != own_slug:
            print(f"[Shyft] script.{script_id} gehoert dem Add-on '{owner}', wird nicht geloescht.")
            return ""
        if not owner and not previous_entity_id:
            print(f"[Shyft] script.{script_id} ohne Markierung und hier nie zugeordnet, wird nicht geloescht.")
            return ""
        homeassistant_adapter.delete_script_config(script_id)
        homeassistant_adapter.call_service("script", "reload")
        return ""

    config = build_number_script_config(entity_id, control)
    if config is None:
        raise Exception(_not_writable_entity_message(entity_id))
    if own_slug:
        config["description"] = f"Von shyft-power automatisch verwaltet, bitte nicht ändern. {SCRIPT_OWNER_PREFIX}{own_slug}"

    homeassistant_adapter.put_script_config(script_id, config)
    # writing the config alone doesn't make HA (re-)register the script entity - it needs an explicit reload
    homeassistant_adapter.call_service("script", "reload")
    return f"script.{script_id}"


def sync_all_auto_managed_scripts():
    "Re-creates every number-type auto-managed script against its currently mapped entity - run at startup so a HA restart or a manually deleted script self-heals without needing a config save."
    config = _read_current_config()
    sensor_mappings = config.get("sensorMappings", {})
    for control_key, control in AUTO_MANAGED_CONTROLS.items():
        if control["type"] != "number" or control_key in AUTOMATION_ONLY_CONTROL_KEYS:
            continue
        try:
            sync_number_script(control_key, sensor_mappings.get(control["sensor_field"], ""), startup=True)
        except Exception as e:
            print(f"[Shyft] Startup-Sync fuer '{control_key}' fehlgeschlagen:", repr(e))


def _script_failure_reason(script_id, error):
    """Lesbare Ursache fuer einen fehlgeschlagenen Aufruf des Auto-Skripts script_id: die echte Fehlermeldung aus dem
    Home-Assistant-Log (die REST-Antwort ist nur ein generisches "500 ... Server got itself in trouble"), sonst der
    urspruengliche Fehlertext. Ein GATEWAY_OFFLINE der Viessmann-Cloud bekommt einen erklaerenden Zusatz."""
    reason = None
    try:
        reason = homeassistant_adapter.latest_script_error(script_id)
    except Exception as e:
        print(f"[Shyft] Fehlerursache von script.{script_id} nicht aus dem HA-Log lesbar:", repr(e))
    if not reason:
        # Ablehnungen (z.B. Wert ausserhalb des Bereichs) stehen nicht im System-Log, nur im Trace des Skripts
        try:
            reason = homeassistant_adapter.latest_script_trace_error(script_id)
        except Exception as e:
            print(f"[Shyft] Fehlerursache von script.{script_id} nicht aus dem HA-Trace lesbar:", repr(e))
    if not reason:
        if "failed: 400" in str(error):
            # HA antwortet mit 400, wenn der Dienst script.<id> gar nicht existiert - das Skript wird beim Speichern der
            # Zuordnung angelegt (sync_number_script) und fehlt, wenn dabei ein Fehler auftrat.
            return (f"Das Hilfsskript script.{script_id} existiert in Home Assistant nicht. Es wird beim Speichern der "
                    f"Entitäts-Zuordnung angelegt – das geht nur für number.- und climate.-Entitäten, nicht für Sensoren. "
                    f"Bitte die Zuordnung prüfen und neu speichern")
        reason = str(error)
        print(f"[Shyft] script.{script_id} fehlgeschlagen, Ursache in Home Assistant nicht auffindbar: {reason}")
        return reason
    print(f"[Shyft] script.{script_id} fehlgeschlagen: {reason} (Antwort: {error})")
    try:  # auch im Home-Assistant-Log (Einstellungen > System > Protokolle) sichtbar machen
        homeassistant_adapter.call_service("system_log", "write", {"logger": "shyft", "level": "error", "message": f"script.{script_id} fehlgeschlagen: {reason}"})
    except Exception as e:
        print(f"[Shyft] Eintrag ins HA-Log fehlgeschlagen:", repr(e))
    text = f"Home Assistant meldet: {reason}"
    if "GATEWAY_OFFLINE" in reason:
        text += " (die Cloud des Herstellers erreicht das Gateway der Wärmepumpe nicht - Internetverbindung/Gateway der Wärmepumpe prüfen)"
    return text


# "Sonstiger Verbraucher" kann mehrere Schalt-Entities umfassen (Mehrfachauswahl, siehe buildMultiSensorField in
# app.js): die Steuerung schaltet dann ALLE zusammen. Der Schluessel haelt eine Liste; bis 0.0.45.172 hielt
# sonstiger_verbraucher_switch_entity genau eine Entity als String - solche Configs bleiben lesbar.
SONSTIGER_VERBRAUCHER_ENTITIES_KEY = "sonstiger_verbraucher_switch_entities"
SONSTIGER_VERBRAUCHER_LEGACY_ENTITY_KEY = "sonstiger_verbraucher_switch_entity"


def _sonstiger_verbraucher_entity_ids(config):
    "Alle zugeordneten Schalt-Entities des 'Sonstiger Verbraucher' als Liste (leer, wenn keine zugeordnet ist) - liest die neue Listen-Zuordnung, ersatzweise den alten Einzelwert."
    sensor_mappings = config.get("sensorMappings") or {}
    value = sensor_mappings.get(SONSTIGER_VERBRAUCHER_ENTITIES_KEY)
    if value is None:
        value = sensor_mappings.get(SONSTIGER_VERBRAUCHER_LEGACY_ENTITY_KEY)
    if isinstance(value, list):
        return [v for v in value if v]
    return [value] if value else []


def _control_entity_ids(control, config):
    "Zugeordnete Entity-IDs einer AUTO_MANAGED_CONTROLS-Steuerung als Liste: 'switch'-Steuerungen (aktuell nur 'consumer_on_off') koennen mehrere haben, 'number'-Steuerungen hoechstens eine."
    if control["type"] == "switch":
        return _sonstiger_verbraucher_entity_ids(config)
    entity_id = (config.get("sensorMappings") or {}).get(control["sensor_field"], "")
    return [entity_id] if entity_id else []


def _load_entity_state_or_none(entity_id):
    "Live-Zustand einer Entity direkt per ID (statt ueber einen sensorMappings-Schluessel wie _read_mapped_entity_state) - None bei unavailable/unknown/nicht lesbar."
    if not entity_id:
        return None
    try:
        state = homeassistant_adapter.load_entity_state(entity_id)
    except Exception:
        return None
    if state.state in (None, "unknown", "unavailable", ""):
        return None
    return state


def _sonstiger_verbraucher_status(config):
    """Live-Status aller 'Sonstiger Verbraucher'-Entities in einem Rutsch: 'on' ist True, wenn ALLE lesbaren
    Entities an sind (ein Teil-An zaehlt als 'nicht an' - die Steuerung schaltet immer alle zusammen, ein
    Teil-An ist also eine Abweichung, siehe check_device_status_deviation), None wenn keine lesbar ist.
    'updatedAt' ist der AELTESTE last_updated aller Entities (Staleness-Anzeige im Energiefluss-Widget: der
    am laengsten nicht aktualisierte Wert bestimmt, ob der Block als veraltet gilt)."""
    on_values = []
    oldest_updated = None
    for entity_id in _sonstiger_verbraucher_entity_ids(config):
        state = _load_entity_state_or_none(entity_id)
        if state is None:
            continue
        on_values.append(state.state.lower() == "on")
        if state.last_updated is not None and (oldest_updated is None or state.last_updated < oldest_updated):
            oldest_updated = state.last_updated
    return {
        "on": all(on_values) if on_values else None,
        "updatedAt": oldest_updated.isoformat() if oldest_updated else None,
    }


def _round_half_up(value):
    "Kaufmaennisch auf eine ganze Zahl runden (x,5 -> weg von 0, z.B. 20,5 -> 21, 22,5 -> 23). Pythons round() rundet x,5 dagegen auf die gerade Zahl (22,5 -> 22)."
    return int(decimal.Decimal(str(float(value))).quantize(decimal.Decimal("1"), rounding=decimal.ROUND_HALF_UP))


def _round_target_for_device(control, target_value):
    "Rundet den Zielwert kaufmaennisch ganzzahlig, wenn die Steuerung nur ganze Werte an das Geraet senden darf (round_to_integer)."
    if control.get("round_to_integer") and target_value is not None:
        return _round_half_up(target_value)
    return target_value


def execute_auto_managed_action(control_key, phase, target_value):
    """Executes the concrete Start/Ende-Verhalten for an AUTO_MANAGED_CONTROLS Aktionstyp - either
    "direct" (the addon writes the mapped entity itself, the original/default behavior) or
    "ha_automation" (the addon triggers the user's own automation instead - see controlVariant in
    the config and trigger_ha_automation). Returns a non-error clamp-note string (see
    _clamp_to_entity_range) if the target value had to be limited to the entity's own min/max, or
    None otherwise - the caller appends this to the action's Log without treating it as a failure."""
    config = _read_current_config()
    control = AUTO_MANAGED_CONTROLS[control_key]
    variant = resolve_control_variant(control_key, config)
    target_value = _round_target_for_device(control, target_value)

    if variant == "ha_automation":
        actor_mappings = config.get("actorMappings", {})
        if control["type"] == "number":
            if phase != "start":
                return None  # no Ende-Verhalten defined yet for direct-value controls either
            trigger_ha_automation(actor_mappings.get(control_key), "start", target_value)
        elif control["type"] == "switch":
            # two independent automations (not one automation + a "phase" variable like elsewhere)
            # since the user asked for that shape specifically for "Sonstiger Verbraucher"
            actor_key = "consumer_on" if phase == "start" else "consumer_off"
            trigger_ha_automation(actor_mappings.get(actor_key), phase, target_value)
        return None

    entity_ids = _control_entity_ids(control, config)
    if not entity_ids:
        raise Exception(f"Keine Entity für '{control_key}' zugeordnet")

    if control["type"] == "number":
        entity_id = entity_ids[0]
        if phase != "start":
            return None  # no Ende-Verhalten defined yet for direct-value controls - a later step may add one
        if target_value is None:
            raise Exception("Aktion enthält keinen Zielwert (Target Value)")
        target_value, clamp_note = _clamp_to_entity_range(entity_id, target_value)
        try:
            homeassistant_adapter.call_service("script", control["script_id"], {"target_value": target_value})
        except Exception as e:
            raise Exception(f"{_script_failure_reason(control['script_id'], e)} (Zielwert {target_value} für {entity_id})")
        return clamp_note
    elif control["type"] == "switch":
        service = "turn_on" if phase == "start" else "turn_off"
        # homeassistant.turn_on/turn_off nehmen eine Liste von Entities - alle zugeordneten Verbraucher zusammen.
        homeassistant_adapter.call_service("homeassistant", service, {"entity_id": entity_ids})
    return None


def _clamp_to_entity_range(entity_id, target_value):
    """Begrenzt target_value auf das von der Ziel-Entity selbst ueber ihre 'min'/'max'-Attribute
    gemeldete Wertebereich (z.B. der vom Hersteller/der Integration vorgegebene Regelbereich eines
    Waermepumpen-Reglers) - ohne das waere ein zu hoher/niedriger Optimierer-Zielwert ein
    Endlos-Fehlschlag (HA lehnt den Schreibversuch ab), obwohl das angebundene Geraet selbst
    einwandfrei funktioniert. Liefert keine Entity 'min'/'max' (z.B. weil nicht unterstuetzt oder
    nicht lesbar), bleibt target_value unveraendert - der bisherige Fehlerpfad (HA lehnt ab, Aktion
    wird als fehlgeschlagen markiert) greift dann weiterhin. Rueckgabe: (ggf. geklemmter Wert,
    Hinweistext fuers Aktions-Log falls tatsaechlich geklemmt wurde, sonst None - dieser Fall gilt
    NICHT als Fehler, da das Geraet damit trotzdem erfolgreich angesteuert wird)."""
    try:
        entity_min, entity_max = homeassistant_adapter.get_number_min_max(entity_id)
    except Exception:
        entity_min, entity_max = None, None
    if entity_min is None or entity_max is None:
        return target_value, None
    clamped_value = min(max(target_value, entity_min), entity_max)
    if clamped_value == target_value:
        return target_value, None
    note = (
        f"Zielwert wurde durch das Gerät eingeschränkt (angefordert: {target_value:g}, "
        f"gesetzt: {clamped_value:g}) - überprüfe die Min-Max-Grenzen in der Konfiguration "
        f"deiner Wärmepumpe."
    )
    return clamped_value, note


# Assumptions behind the kW -> Phasen/Ampere conversion for "Auto laden" (not yet configurable):
# 230V per phase (standard German residential connection), a 16A single-phase ceiling before
# switching to 3-phase, and the IEC 61851 6A EV charging minimum. shyft-power's own wallbox power
# constraints (e.g. max charging power) aren't transmitted to the addon yet - a later step.
CHARGING_PHASE_VOLTAGE = 230
CHARGING_MIN_AMPS = 6
CHARGING_SINGLE_PHASE_MAX_AMPS = 16


def compute_charging_phases_and_amps(target_kw):
    "Converts shyft-power's kW Target Value for 'Auto laden' into a phase count + Ampere for the wallbox. Always rounds up so the result never falls below the 6A EV charging minimum."
    if target_kw is None:
        raise Exception("Aktion enthält keinen Zielwert (Target Value)")
    single_phase_amps = math.ceil(target_kw * 1000 / CHARGING_PHASE_VOLTAGE)
    if single_phase_amps <= CHARGING_SINGLE_PHASE_MAX_AMPS:
        return 1, max(CHARGING_MIN_AMPS, single_phase_amps)
    three_phase_amps = math.ceil(target_kw * 1000 / (3 * CHARGING_PHASE_VOLTAGE))
    return 3, max(CHARGING_MIN_AMPS, three_phase_amps)


def get_integration_device_id(integration_key):
    "Best-effort device id of the currently selected integration's own device (e.g. 'wallbox', 'waermepumpe') - mirrors getIntegrationDevices() in app.js, used server-side as a fallback when a stored device_id is missing."
    config = _read_current_config()
    selected_ids = config.get("integrationMappings", {}).get(integration_key, [])
    if not selected_ids:
        return None
    try:
        device_map = homeassistant_adapter.get_integrations_and_entities().get("deviceMap", {})
    except Exception as e:
        print(f"[Shyft] Konnte Geraet fuer '{integration_key}' nicht ermitteln:", repr(e))
        return None
    for entry_id in selected_ids:
        devices = device_map.get(entry_id) or []
        if devices:
            return devices[0]["id"]
    return None


class RecipeCallError(Exception):
    "Raised when a configured 'Auto laden' service call itself fails, carrying what was actually sent (service + data) so log_error_to_shyft can report it precisely."
    def __init__(self, message, service, data):
        super().__init__(message)
        self.service = service
        self.data = data


def classify_error(message):
    "Best-effort categorization of an exception message into a fixed set of error_type values for log_error_to_shyft, based on the wording the addon's own exceptions consistently use."
    lower = (message or "").lower()
    if "konfiguriert" in lower or "zugeordnet" in lower or "ausgewählt" in lower:
        return "not_configured"
    if "nicht lesbar" in lower or "liefert keinen" in lower:
        return "unreadable_value"
    if "failed:" in lower or "service" in lower:
        return "service_call_failed"
    return "unexpected_error"


def log_error_to_shyft(context, error_type, error_message, service_called=None, data_sent=None):
    """Best-effort error report to shyft-power, sent whenever a Test-Button click in the addon
    returns an error - lets shyft-power's team see integration failures across users without
    needing addon log access. Never raises: a failed report shouldn't break the actual test
    response the user is waiting on. Im Demo-Modus nie (kein Bubble-Aufruf ohne echten Account).
    """
    if is_demo_mode():
        return False
    user_id = extract_shyft_user_id(shyft_adapter.bubble_token)
    if not user_id:
        return False
    meta = f"addon_version={VERSION}; context={context}; service_called={service_called or ''}; timestamp={datetime.now(timezone.utc).isoformat()}"
    payload = {
        "user": user_id,
        "meta": meta,
        "error_type": error_type,
        "error_message": error_message,
    }
    if data_sent is not None:
        payload["data_sent"] = data_sent
    try:
        response = shyft_adapter.send_error_log(payload)
    except Exception as e:
        print("[Shyft] Fehlerreport an shyft-power fehlgeschlagen:", repr(e))
        return False
    # Rueckgabe: kam der Bericht bei shyft-power an? (_call_workflow wirft bei HTTP-Fehlern nicht, sondern liefert external_status)
    try:
        status = json.loads(response).get("external_status")
    except (TypeError, ValueError, AttributeError):
        return False
    return status is not None and status < 300


# ============================================================================
# Live-Testprotokoll fuer die "Testen"-Buttons der Konfigurationsseite: Beim Klick oeffnet das Frontend ein Popup
# (openTestPopup in www/app.js), das Zeile fuer Zeile zeigt, was der Test gerade tut (Schritt, Wartezeit, aktueller
# Zustand der Entitaet, Ergebnis) und per "Abbrechen" beendet werden kann. Das Frontend schickt dazu bei jedem
# Test-Request den Header X-Shyft-Test-Id; der Test schreibt seine Zeilen ueber test_log() in die gleichnamige
# Sitzung, das Popup holt sie per GET /actions/test-log/<id>. Ausserhalb eines Tests (echte Aktionen) sind
# test_log/test_sleep wirkungslos bzw. ein normales time.sleep - die geteilten Schreib-/Verifikationsfunktionen
# koennen sie deshalb ohne Verhaltensaenderung nutzen. Abbrechen setzt nur ein Flag: der Test bricht beim naechsten
# test_sleep()/test_check_cancel() ab (_TestCancelled), raeumt dabei aber IMMER auf (Sollwert/Limits zuruecksetzen,
# siehe _test_uninterruptible - dort wird nicht mehr abgebrochen).
# ============================================================================
class _TestCancelled(BaseException):
    "Der Nutzer hat den laufenden Test abgebrochen (BaseException, damit ein breites 'except Exception' im Test sie nicht verschluckt)."


class _TestSession:
    def __init__(self, session_id):
        self.id = session_id
        self.lines = []
        self.cancelled = False
        self.created_at = time.time()
        self._holds = 0
        self._lock = threading.Lock()

    def log(self, text, level="info"):
        with self._lock:
            self.lines.append({"t": _local_now().strftime("%H:%M:%S"), "level": level, "text": str(text)})

    def hold(self):
        with self._lock:
            self._holds += 1

    def release(self):
        with self._lock:
            self._holds = max(0, self._holds - 1)

    def snapshot(self, since):
        with self._lock:
            return {"lines": self.lines[since:], "next": len(self.lines), "busy": self._holds > 0, "cancelled": self.cancelled}


_test_sessions = {}
_test_sessions_lock = threading.Lock()
_test_ctx = threading.local()
_TEST_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,64}$")
_TEST_SESSION_MAX_AGE_SECONDS = 3600


def _get_test_session(session_id, create=False):
    if not session_id or not _TEST_SESSION_ID_RE.match(session_id):
        return None
    with _test_sessions_lock:
        now = time.time()
        for old_id in [k for k, v in _test_sessions.items() if now - v.created_at > _TEST_SESSION_MAX_AGE_SECONDS]:
            del _test_sessions[old_id]
        session = _test_sessions.get(session_id)
        if session is None and create:
            session = _test_sessions[session_id] = _TestSession(session_id)
        return session


def _current_test_session():
    return getattr(_test_ctx, "session", None)


def test_log(text, level="info"):
    "Eine Zeile ins Test-Popup (level: info|ok|warn|error|wait). Ausserhalb eines Tests wirkungslos."
    session = _current_test_session()
    if session is not None:
        session.log(text, level)


def test_check_cancel():
    session = _current_test_session()
    if session is not None and session.cancelled and not getattr(_test_ctx, "uninterruptible", 0):
        raise _TestCancelled()


def test_sleep(seconds):
    "time.sleep, das im Test-Kontext auf einen Abbruch durch den Nutzer reagiert (alle 0,25 s)."
    if _current_test_session() is None:
        time.sleep(seconds)
        return
    end = time.time() + seconds
    while True:
        test_check_cancel()
        remaining = end - time.time()
        if remaining <= 0:
            return
        time.sleep(min(0.25, remaining))


def _test_pause(seconds, reason):
    test_log(f"Warte {seconds} s ({reason}) …", "wait")
    test_sleep(seconds)


@contextlib.contextmanager
def _test_uninterruptible():
    "Aufraeumschritte (Sollwert/Limits zuruecksetzen) duerfen auch nach einem Abbruch nicht mehr abgebrochen werden."
    _test_ctx.uninterruptible = getattr(_test_ctx, "uninterruptible", 0) + 1
    try:
        yield
    finally:
        _test_ctx.uninterruptible -= 1


@contextlib.contextmanager
def _test_session_bound(session):
    "Bindet eine Test-Sitzung an den aktuellen Thread (Hintergrund-Threads eines Tests, z.B. Heizungs-Test/Zuruecksetzen)."
    previous = getattr(_test_ctx, "session", None)
    _test_ctx.session = session
    try:
        yield
    finally:
        _test_ctx.session = previous


class _TestStateLog:
    "Protokolliert gelesene Zustaende, ohne jede Abfrage zu wiederholen: nur bei Aenderung oder alle 15 s."

    def __init__(self, label, target=None):
        self.label = label
        self.target = target
        self.last = object()
        self.last_at = 0

    def __call__(self, state):
        if _current_test_session() is None:
            return
        now = time.time()
        if state != self.last or now - self.last_at >= 15:
            suffix = "" if self.target is None else f" (Ziel: {self.target})"
            test_log(f"{self.label}: {state}{suffix} – warte …", "wait")
            self.last, self.last_at = state, now


def _with_test_session(fn):
    "Decorator fuer die /actions/**/test-Handler: bindet die vom Frontend per Header X-Shyft-Test-Id benannte Test-Sitzung an den Request und faengt einen Nutzer-Abbruch ab."
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        session = _get_test_session(request.headers.get("X-Shyft-Test-Id"), create=True)
        if session is None:
            return fn(*args, **kwargs)
        session.hold()
        try:
            with _test_session_bound(session):
                try:
                    return fn(*args, **kwargs)
                except _TestCancelled:
                    session.log("Test abgebrochen.", "warn")
                    return jsonify({"success": False, "cancelled": True, "message": "Test abgebrochen"})
        finally:
            session.release()
    return wrapper


@app.route("/actions/test-log/<session_id>", methods=["GET"])
def readTestLog(session_id):
    "Neue Protokollzeilen einer Test-Sitzung ab Index 'since' (Test-Popup, siehe openTestPopup in app.js)."
    session = _get_test_session(session_id)
    if session is None:
        return jsonify({"lines": [], "next": 0, "busy": False, "cancelled": False, "known": False})
    try:
        since = max(0, int(request.args.get("since", "0")))
    except ValueError:
        since = 0
    result = session.snapshot(since)
    result["known"] = True
    return jsonify(result)


@app.route("/actions/test-log/<session_id>/cancel", methods=["POST"])
def cancelTest(session_id):
    "Bricht den laufenden Test ab (Flag - der Test reagiert beim naechsten Warte-/Pruefschritt und raeumt dabei auf)."
    session = _get_test_session(session_id)
    if session is None:
        return jsonify({"success": False, "message": "unbekannte Test-Sitzung"}), 404
    if not session.cancelled:
        session.cancelled = True
        session.log("Abbruch angefordert – der Test wird beendet und räumt dabei auf …", "warn")
    return jsonify({"success": True})


def call_recipe_stage(stage, branch_key=None, extra_data=None, integration_key="wallbox"):
    """Calls one configured recipe stage's Home Assistant service (e.g. an "Auto laden" stage, or
    the single-stage "Warmwasserbereitung aktivieren" recipe) with its shared fields (the same for
    every call, e.g. device_id) plus whichever branch-specific fields apply for branch_key (e.g.
    phaseCount's "1"/"3", or control's "start"/"stop") - see buildBranchedStageFields in app.js for
    how these are configured. A field only needs a branch split at all if it has a fixed set of
    choices (a Home Assistant "select" selector) that differs by branch, e.g. easee.action_command's
    action_command being "start" vs "stop"; static fields like device_id are the same in
    sharedFields regardless of branch. extra_data overrides on top of that - used by the amperage
    stage to inject the freshly computed Ampere value into each of its configured amountFields,
    since a service can have more than one number field (e.g. Easee's set_charger_dynamic_limit
    also has a time_to_live) and only some of them mean "current". integration_key picks which
    integration's device to fall back to for an empty device_id (see integration_key below).
    """
    stage = stage or {}
    if "branches" in stage:
        # Format "Befehl je Zweig" (0.0.45.303): jeder Zweig hat seinen eigenen Befehl samt Feldern
        stage = (stage.get("branches") or {}).get(branch_key) or {}
        branch_key = None
    service = stage.get("service", "")
    if not service or "." not in service:
        raise Exception("Kein Befehl (Service) konfiguriert")
    domain, service_name = service.split(".", 1)

    data = dict((stage.get("sharedFields") or {}))
    data.update((stage.get("branchFields") or {}).get(branch_key, {}))
    if extra_data:
        data.update(extra_data)

    # safety net: the frontend fills device_id in from the selected integration's own device at
    # save time, but a config saved before that existed (or before a device was detectable) can
    # still have it empty - re-derive it fresh here rather than depending on a re-triggered save
    if not data.get("device_id"):
        fallback_device_id = get_integration_device_id(integration_key)
        if fallback_device_id:
            data["device_id"] = fallback_device_id

    print(f"[Shyft] Rufe {domain}.{service_name} auf mit Daten {data}")
    test_log(f"Rufe {domain}.{service_name} auf (Daten: {data}) …")
    try:
        homeassistant_adapter.call_service(domain, service_name, data)
        test_log(f"{domain}.{service_name}: von Home Assistant angenommen.", "ok")
    except Exception as e:
        # Home Assistant's own response usually has no more detail than this for a 500 (the real
        # traceback - e.g. from a bug in the integration's own service handler - only shows up in
        # Home Assistant Core's own log, not in the REST response) - logging what we actually sent
        # at least lets you cross-reference the two.
        print(f"[Shyft] {domain}.{service_name} fehlgeschlagen: {e!r}")
        test_log(f"{domain}.{service_name} fehlgeschlagen: {e}", "error")
        raise RecipeCallError(str(e), service, data) from e


# Gives the wallbox time to actually process one step before the next follows - without this,
# e.g. "Ladevorgang starten" can race ahead of the phase switch on some wallboxes (observed in a
# real test where the phase switch was silently dropped when the calls came in back-to-back).
CHARGING_STAGE_DELAY_SECONDS = 10


def needs_stop_before_phase_change(target_kw):
    """A wallbox can only change its phase count while it isn't actively charging - starting a new
    charge whose phase count differs from whatever's currently running needs a stop-wait-restart
    first, or the phase switch silently fails to apply. Compares the phase count the CURRENTLY
    reported charging power falls into (via the "Wallbox - Ladestrom" sensor, sensorMappings key
    wallbox_current_charging_power) against the new target's, using the same 1-vs-3-phase
    threshold as compute_charging_phases_and_amps, so the two stay in sync by construction rather
    than duplicating the ~4kW cutoff as a separate magic number. If that sensor isn't configured or
    its value isn't a number, defaults to True (safer to always stop first than to risk a phase
    switch mid-charge) - matching what happens anyway when there's genuinely nothing charging yet:
    a "stop" call on an idle wallbox is a harmless no-op.
    """
    config = _read_current_config()
    entity_id = config.get("sensorMappings", {}).get("wallbox_current_charging_power", "")
    if not entity_id:
        return True
    try:
        current_kw = homeassistant_adapter.read_entity_numeric_value(entity_id)
    except Exception:
        return True
    current_phases, _ = compute_charging_phases_and_amps(current_kw)
    new_phases, _ = compute_charging_phases_and_amps(target_kw)
    return current_phases != new_phases


def trigger_ha_automation(automation_entity_id, phase, target):
    """Triggers the user's own automation with target/phase as template variables ({{ target }},
    {{ phase }}) instead of the addon driving individual services itself - lets the user implement
    arbitrary logic Home Assistant-side. Confirmed via Home Assistant's own source that
    automation.trigger's "variables" field does populate custom keys like this correctly (the one
    known bug is specific to the reserved "trigger" variable, not custom ones like these)."""
    if not automation_entity_id:
        raise Exception("Keine Automation ausgewählt")
    homeassistant_adapter.call_service("automation", "trigger", {
        "entity_id": automation_entity_id,
        "variables": {"target": target, "phase": phase},
    })


def trigger_ha_automation_recipe(recipe, phase, target_kw):
    "Runs a car-charge-style recipe's 'HA-Automation' variant - see trigger_ha_automation."
    trigger_ha_automation(recipe.get("haAutomationEntityId"), phase, target_kw)


def is_car_unplugged(config):
    "True nur, wenn die Wallbox sicher 'nicht eingesteckt' meldet (Status lesbar und als 'kann nicht laden' zugeordnet). Ohne zugeordneten/lesbaren Sensor oder bei unzugeordnetem Status: False (nicht blockieren)."
    entity_id = config.get("sensorMappings", {}).get("wallbox_plugged", "")
    if not entity_id:
        return False
    try:
        state = homeassistant_adapter.load_entity_state(entity_id)
        return classify_wallbox_connection_state(state.state, config) is False
    except Exception:
        return False


def execute_car_charge_start(target_kw):
    config = _read_current_config()
    # Ein nicht eingestecktes Auto kann nicht laden - kein Startbefehl (gilt fuer jeden Aufrufer: Optimierer-Aktion,
    # PV-Ueberschussladen, Wiederholungen der Ladekontrolle).
    if is_car_unplugged(config):
        raise Exception("Auto ist nicht eingesteckt – Laden wird nicht gestartet")
    # Gilt fuer JEDEN Aufrufer (die lokale PV-Ueberschussladen-Rueckfalllogik UND shyft-powers
    # eigene "Auto laden"-Cloud-Aktionen, siehe handle_shyft_action_start) - beide koennen einen zu
    # hohen Zielwert anfordern, und die Wallbox soll so oder so nie mehr bekommen, als sie selbst
    # zulaesst (siehe compute_wallbox_max_kw).
    if target_kw is not None:
        target_kw = min(target_kw, compute_wallbox_max_kw(config))
    recipe = config.get("carChargeRecipe", {})
    recipe_type = recipe.get("type")

    if recipe_type == "ha_automation":
        trigger_ha_automation_recipe(recipe, "start", target_kw)
        return
    if recipe_type != "three_stage":
        raise Exception("Kein Lade-Rezept konfiguriert")

    if needs_stop_before_phase_change(target_kw):
        call_recipe_stage(recipe.get("control", {}), branch_key="stop")
        time.sleep(CHARGING_STAGE_DELAY_SECONDS)

    phases, amps = compute_charging_phases_and_amps(target_kw)
    call_recipe_stage(recipe.get("phaseCount", {}), branch_key=str(phases))
    time.sleep(CHARGING_STAGE_DELAY_SECONDS)

    amperage_stage = recipe.get("amperage", {})
    amount_fields = amperage_stage.get("amountFields") or []
    if not amount_fields:
        raise Exception("Kein Feld für die Amperezahl konfiguriert")
    call_recipe_stage(amperage_stage, extra_data={f: amps for f in amount_fields})
    time.sleep(CHARGING_STAGE_DELAY_SECONDS)

    call_recipe_stage(recipe.get("control", {}), branch_key="start")


def execute_car_charge_adjust_power(target_kw):
    """Aendert die Ladeleistung einer LAUFENDEN Ladung ohne Stopp und ohne Phasenwechsel (Aufrufer stellt sicher, dass die Phasenzahl gleich bleibt,
    siehe _ev_same_phase_power_change): beim Drei-Schritt-Rezept nur die Stromstaerke, bei einer eigenen Automation derselbe "start"-Aufruf mit dem neuen Zielwert."""
    config = _read_current_config()
    if is_car_unplugged(config):
        raise Exception("Auto ist nicht eingesteckt")
    target_kw = min(target_kw, compute_wallbox_max_kw(config))
    recipe = config.get("carChargeRecipe", {})
    if recipe.get("type") == "ha_automation":
        trigger_ha_automation_recipe(recipe, "start", target_kw)
        return
    if recipe.get("type") != "three_stage":
        raise Exception("Kein Lade-Rezept konfiguriert")
    _, amps = compute_charging_phases_and_amps(target_kw)
    amperage_stage = recipe.get("amperage", {})
    amount_fields = amperage_stage.get("amountFields") or []
    if not amount_fields:
        raise Exception("Kein Feld für die Amperezahl konfiguriert")
    call_recipe_stage(amperage_stage, extra_data={f: amps for f in amount_fields})


def execute_car_charge_stop(target_kw=None):
    config = _read_current_config()
    recipe = config.get("carChargeRecipe", {})
    if recipe.get("type") == "ha_automation":
        trigger_ha_automation_recipe(recipe, "stop", target_kw)
        return
    call_recipe_stage(recipe.get("control", {}), branch_key="stop")


# PV-Überschussladen-Rückfalllogik: shyft-power schickt eigene "Auto laden"-Aktionen mit
# Subtitle "PV-Überschussladen", basierend auf seiner PV-Prognose - die kann daneben liegen. Diese
# Rückfalllogik beobachtet den tatsächlichen Netz-Sensor direkt und greift unabhängig davon ein,
# ob shyft-power selbst gerade eine "Auto laden"-Aktion laufen hat (siehe run_pv_surplus_charging_tick).
PV_SURPLUS_MIN_KW = CHARGING_MIN_AMPS * CHARGING_PHASE_VOLTAGE / 1000  # 6A/1-phasig als Untergrenze

# compute_wallbox_max_kw lebt jetzt in sync_service.py (siehe Import oben) - collect_static_config
# braucht dieselbe Berechnung fuers addon_sensor_data_JSON ("WB - Max Charging Power"), ohne dass
# sync_service.py dafuer aus app.py importieren muesste (Zirkelimport, app.py importiert bereits
# aus sync_service.py).


# "einspeise" im entity_id ODER im HA-Anzeigenamen (friendly_name) markiert eine reine
# Einspeiseleistungs-Entitaet (z.B. Tibber Pulse, der Netzbezug und Einspeisung als zwei getrennte,
# jeweils POSITIV gemeldete Sensoren liefert statt eines einzigen vorzeichenbehafteten) - deren Wert
# wird automatisch negiert, damit die gemeinsame Konvention eingehalten wird (negativ = Einspeisung,
# siehe read_grid_power_kw). Nutzer-Vorgabe: automatische Erkennung statt eines manuellen Schalters.
def _is_feed_in_sensor_name(entity_id, friendly_name):
    haystack = f"{entity_id or ''} {friendly_name or ''}".lower()
    return "einspeise" in haystack


def _is_multi_power_field(config, sensor_key):
    "True, wenn das Wechselrichter-Feld sensor_key mehrere Sensoren enthaelt (und nicht im Demo-Modus ist), siehe power_sensors."
    return power_sensors.is_multi(config, sensor_key) and not is_demo_sensor(config, sensor_key)


def _power_field_live(config, sensor_key):
    "(kW, last_updated) eines Mehrfach-Sensor-Feldes (Haushalt/Netz/Batterie) als vorzeichenrichtige Summe - (None, None), wenn kein Sensor lesbar ist."
    return power_sensors.read_live(
        config, sensor_key,
        load_state=homeassistant_adapter.load_entity_state,
        to_kw=lambda state: convert_to_expected_unit(sensor_key, state.state, state.unit)[0],
        on_health=lambda entity_id, ok: _note_sensor_health(sensor_key, entity_id, ok))


def _grid_power_entity_ids(config):
    """Alle fuer die aktuelle Netzleistung konfigurierten Entitaeten: der (optionale) Wechselrichter-
    Sensor 'photovoltaic_powerflow_grid' UND/ODER die (optionalen, mehreren) 'Strom'-Kachel-Sensoren
    unter 'electricity_grid_power_sensors' (siehe buildMultiSensorField in app.js) - z.B. fuer einen
    Tibber Pulse mit getrennten Bezug-/Einspeise-Sensoren. Duplikate werden entfernt (eine Entitaet
    in beiden Feldern soll nicht doppelt gelesen werden), Reihenfolge sonst beliebig."""
    sensor_mappings = config.get("sensorMappings", {})
    ids = []
    single = sensor_mappings.get("photovoltaic_powerflow_grid")
    if single:
        ids.append(single)
    ids.extend(e for e in (sensor_mappings.get("electricity_grid_power_sensors") or []) if e)
    return list(dict.fromkeys(ids))


def read_grid_power_kw(config):
    "Nur der Wert aus _read_grid_power_kw_with_timestamp - siehe dort."
    return _read_grid_power_kw_with_timestamp(config)[0]


# Zwei Netz-Sensoren gelten als "gleichzeitig aktuell", wenn ihre letzten Aktualisierungen hoechstens
# so weit auseinanderliegen (siehe _read_grid_power_kw_with_timestamp) - deutlich mehr als die
# Meldeabstaende eines Smart-Meter-Sensors (Sekunden), aber kuerzer als der eines traegen
# Wechselrichter-Sensors (Minuten), dessen Wert neben einem Live-Sensor nichts mehr zaehlen soll.
GRID_SENSORS_CONCURRENT_WINDOW_SECONDS = 60


def _read_grid_power_kw_with_timestamp(config):
    """(kW, last_updated-datetime) der aktuellen Netzeinspeisung/-bezug (negativ = Einspeisung) - liest ALLE dafuer
    konfigurierten Entitaeten (siehe _grid_power_entity_ids). Eine als Einspeiseleistung erkannte
    Entitaet (siehe _is_feed_in_sensor_name) wird automatisch negiert. None, wenn kein Sensor
    zugeordnet oder keiner lesbar ist.

    Bei mehreren Sensoren (z.B. Tibber Pulse mit getrennten Bezug-/Einspeise-Sensoren, die BEIDE
    laufend melden) taugt "der zuletzt aktualisierte gewinnt" nicht. Stattdessen: nur Sensoren, deren
    letzte Aktualisierung hoechstens GRID_SENSORS_CONCURRENT_WINDOW_SECONDS hinter der des
    aktuellsten liegt (also der gemeinsame aktuelle Zeitraum - ein traeger Wechselrichter-Sensor
    faellt hier raus), und daraus der BETRAGSMAESSIG groesste Wert. Es kann nur entweder bezogen
    oder eingespeist werden; der jeweils andere Sensor zeigt statt 0 mitunter einen kleinen Wert
    (Stromstaerkeschwankungen). Ein Sensor ohne Zeitstempel zaehlt immer als aktuell.

    Gilt bisher NUR fuer diese Live-Lesung (auch fuers Energiefluss-Widget und den Live-Websocket-
    Trigger, siehe _on_grid_power_live_update) - die Energie-Archiv-Funktion
    (_grid_import_export_kwh) nutzt fuer die kWh-Historie weiterhin ausschliesslich den
    Wechselrichter-Sensor. Ein echter Merge mehrerer HISTORIEN (statt nur "welcher Live-Wert ist
    groesser") waere dafuer deutlich aufwendiger - laut Nutzer-Entscheidung erstmal zurueckgestellt,
    ggf. spaeter nachziehen."""
    readings = []  # (value, updated)
    field_ids = set()
    if _is_multi_power_field(config, "photovoltaic_powerflow_grid"):
        # Mehrere Sensoren im Wechselrichter-Feld (z.B. SENEC mit getrenntem Bezug/Einspeisung): zusammen EIN Messwert
        # (vorzeichenrichtige Summe, siehe power_sensors) - er tritt gegen die 'Strom'-Kachel-Sensoren an wie bisher der Einzelsensor.
        field_ids = set(power_sensors.field_entity_ids(config.get("sensorMappings"), "photovoltaic_powerflow_grid"))
        group_value, group_updated = _power_field_live(config, "photovoltaic_powerflow_grid")
        if group_value is not None:
            readings.append((group_value, group_updated))
    for entity_id in _grid_power_entity_ids(config):
        if entity_id in field_ids:
            continue
        try:
            state = homeassistant_adapter.load_entity_state(entity_id)
            value, _ = convert_to_expected_unit("photovoltaic_powerflow_grid", state.state, state.unit)
            value = float(value)
        except Exception:
            continue
        if _is_feed_in_sensor_name(entity_id, state.friendly_name):
            value = -value
        readings.append((value, state.last_updated))
    if not readings:
        return None, None
    known = [u for _, u in readings if u is not None]
    if known:
        cutoff = max(known) - timedelta(seconds=GRID_SENSORS_CONCURRENT_WINDOW_SECONDS)
        readings = [(v, u) for v, u in readings if u is None or u >= cutoff]
    return max(readings, key=lambda r: abs(r[0]))


def read_pv_power_kw(config):
    "Aktuell am Wechselrichter gemessene PV-Erzeugung in kW - None, wenn kein Sensor zugeordnet oder nicht lesbar. Deckelt PV-Ueberschussladen (Fallback) auf das, was PHYSIKALISCH ueberhaupt an Leistung zur Verfuegung steht: die Ladeleistung kann nie hoeher sein als die aktuell erzeugte PV-Leistung, unabhaengig davon, was die additive Erhoehungslogik anhand des Netz-Sensors sonst berechnen wuerde."
    return _read_mapped_numeric(config, "photovoltaic_powerflow_pv")


def _pv_surplus_target_ceiling_kw(config):
    "Obergrenze fuer die PV-Ueberschussladen-Zielleistung: die Wallbox selbst kann nie mehr abnehmen als compute_wallbox_max_kw, UND die Ladeleistung kann - unabhaengig von einem evtl. vorhandenen Heimspeicher - physikalisch nie hoeher sein als die aktuell am Wechselrichter gemessene PV-Leistung (falls ein PV-Sensor zugeordnet ist). Ohne PV-Sensor bleibt nur die Wallbox-Grenze wirksam."
    ceiling = compute_wallbox_max_kw(config)
    pv_kw = read_pv_power_kw(config)
    if pv_kw is not None:
        ceiling = min(ceiling, pv_kw)
    return ceiling


def read_home_battery_soc(config):
    "Aktueller Heimspeicher-SOC in %, oder None, wenn kein Sensor zugeordnet, unavailable/unknown, oder nicht lesbar - das ist gleichzeitig das Signal 'kein Heimspeicher im System' fuer den Fallback ohne Batterie."
    entity_id = config.get("sensorMappings", {}).get("battery_state_of_charge", "")
    if not entity_id:
        return None
    try:
        state = homeassistant_adapter.load_entity_state(entity_id)
        if state.state in (None, "unknown", "unavailable", ""):
            return None
        value, _ = convert_to_expected_unit("battery_state_of_charge", state.state, state.unit)
        return float(value)
    except Exception:
        return None


def is_car_ready_to_charge(config):
    "True, wenn der aktuelle Wallbox-Verbindungsstatus als 'Auto kann laden' klassifiziert ist (siehe classify_wallbox_connection_state - dieselbe Zuordnung wie fuer die Anwesenheitsprognose)."
    entity_id = config.get("sensorMappings", {}).get("wallbox_plugged", "")
    if not entity_id:
        return False
    try:
        state = homeassistant_adapter.load_entity_state(entity_id)
        return classify_wallbox_connection_state(state.state, config) is True
    except Exception:
        return False


def _read_mapped_entity_state(config, sensor_key):
    """Shared Lookup: rohes EntityState (state/unit/last_updated) fuer einen sensorMappings-Eintrag
    - None, wenn nicht zugeordnet/unavailable/nicht lesbar. Basis fuer _read_mapped_numeric/
    _read_mapped_raw_state und (fuers Energiefluss-Widget) die *_ts-Varianten, die zusaetzlich den
    Zeitstempel brauchen. Ist die zugehoerige Section gerade im Demo-Modus (siehe is_demo_sensor in
    sync_service.py), wird HA gar nicht erst gefragt - stattdessen ein synthetisches EntityState aus
    get_demo_value gebaut (last_updated = jetzt, damit es nie als "veraltet" markiert wird)."""
    if is_demo_sensor(config, sensor_key):
        # Im Demo-Modus kommen Ladestand/Tanktemperatur aus dem Demo-Profil (passend zum Ist-Verlauf im Chart)
        state, unit = _demo_live_state(sensor_key) if _demo_profile_sensor(config, sensor_key) else (None, None)
        if state is None:
            state, unit = get_demo_value(sensor_key)
        if state is None:
            return None
        return EntityState(state, unit or "", datetime.now(timezone.utc))
    static_state = static_sensor_state(config, sensor_key)
    if static_state is not None:
        return EntityState(static_state, "", datetime.now(timezone.utc))
    static_number = static_sensor_number(config, sensor_key)
    if static_number is not None:
        return EntityState(f"{static_number:g}", "°C", datetime.now(timezone.utc))
    entity_id = mapped_entity_id(config, sensor_key)
    if not entity_id:
        return None
    try:
        state = homeassistant_adapter.load_entity_state(entity_id)
        if state.state in (None, "unknown", "unavailable", ""):
            _note_sensor_health(sensor_key, entity_id, ok=False)
            return None
        _note_sensor_health(sensor_key, entity_id, ok=True)
        return state
    except Exception:
        _note_sensor_health(sensor_key, entity_id, ok=False)
        return None


def _read_mapped_numeric(config, sensor_key):
    "Generischer Live-Zahlenwert fuer einen beliebigen sensorMappings-Eintrag, konvertiert in die erwartete Einheit (siehe convert_to_expected_unit) - None, wenn nicht zugeordnet/unavailable/nicht lesbar. Fuer das Energiefluss-Widget (siehe compute_energy_flow_data), das viele verschiedene Sensoren auf dieselbe Art liest."
    state = _read_mapped_entity_state(config, sensor_key)
    if state is None:
        return None
    try:
        value, _ = convert_to_expected_unit(sensor_key, state.state, state.unit)
        return float(value)
    except Exception:
        return None


def _read_mapped_raw_state(config, sensor_key):
    "Wie _read_mapped_numeric, aber der rohe (unkonvertierte) Zustandswert als String - fuer Modus-/An-Aus-Sensoren ohne numerische Einheit."
    state = _read_mapped_entity_state(config, sensor_key)
    return state.state if state is not None else None


def _read_mapped_last_updated_iso(config, sensor_key):
    "ISO-Zeitstempel (last_updated), zu dem HA den zugeordneten Sensor zuletzt aktualisiert hat - None, wenn nicht zugeordnet/nicht lesbar/kein Zeitstempel geliefert. Fuers Energiefluss-Widget (Staleness-Anzeige, siehe compute_energy_flow_data)."
    state = _read_mapped_entity_state(config, sensor_key)
    if state is None or state.last_updated is None:
        return None
    return state.last_updated.isoformat()


INDOOR_TEMP_STALE_SECONDS = 3600


def _heating_buffer_delta(config):
    "Numerischer Puffer-Faktor aus dem 'name__zahl'-Wert von hpHeatingBuffer (z.B. 'mittel__0.2' -> 0.2)."
    raw = config.get("hpHeatingBuffer") or "mittel__0.2"
    try:
        return float(str(raw).split("__", 1)[1])
    except (IndexError, ValueError):
        return 0.2


def _last_output_csv_ti_raw_equivalent(t_min):
    """Fallback-Quelle fuer T_i_0: die vom letzten Optimierungslauf fuer die aktuelle Stunde
    prognostizierte Innentemperatur (output.csv-Spalte 'T_i'). Diese Spalte liegt bereits im
    komprimierten Raum (Abweichung von t_min durch 10 geteilt, durch die Julia-Constraints auf
    [t_min, t_min+Puffer] begrenzt) - hier auf den Sensor-Rohwert zurueckgerechnet, damit die
    Pipeline in compute_ti0_field einheitlich greift. None, wenn keine brauchbare output.csv."""
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        return None
    output_csv = cache.get("output_csv")
    creation_date_ms = cache.get("creation_date")
    if not output_csv or creation_date_ms is None:
        return None
    start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    idx = int((now_hour - start).total_seconds() // 3600)
    if idx < 0:
        return None
    try:
        rows = list(csv.DictReader(io.StringIO(output_csv)))
    except Exception:
        return None
    if idx >= len(rows):
        return None
    ti = _safe_float(rows[idx].get("T_i"), default=None)
    if ti is None:
        return None
    return t_min + (ti - t_min) * 10.0


def _reconcile_orphaned_sensor_problems():
    """Self-Heal beim Addon-Start: gibt 'sensor_unavailable:<entity_id>'/'sensor_stale:<entity_id>'-
    Probleme frei, deren entity_id in KEINEM aktuellen sensorMappings-Wert mehr vorkommt. Der
    Abgleich in writeConfig (siehe old_health_entity_ids) faengt das nur ab, wenn die Aenderung IN
    DEM Moment des Speicherns erkannt wird - ein Sensor-Tausch, der schon VOR diesem Fix (bzw. vor
    einem Addon-Neustart waehrend eine solche Meldung schon offen war) passierte, bliebe sonst
    dauerhaft haengen (kein automatisches Verfallsdatum, siehe problem_registry). Live beobachtet:
    nach einem Sensor-Tausch blieb "hat sich seit X Stunden nicht aktualisiert" fuer den ALTEN
    Sensor stehen, obwohl er in keinem Feld mehr zugeordnet war."""
    config = _read_current_config()
    # .values() kann fuer 'electricity_grid_power_sensors' eine LISTE statt eines einzelnen
    # entity_id-Strings enthalten (siehe _grid_power_entity_ids) - ein blosses set(...) darueber
    # wuerde mit "unhashable type: list" abstuerzen, deshalb hier explizit abflachen.
    # Nur Entities ueberwachter Felder zaehlen: fuer ein (inzwischen) nicht mehr ueberwachtes Feld - z.B.
    # "Aktuelle Leistung Waermepumpe", seit 0.0.45.180 optional - bleibt ein frueher gemeldetes Problem sonst
    # ewig stehen, weil _note_sensor_health es nicht mehr loescht. Die Netz-Mehrfachauswahl gehoert dazu.
    current_entity_ids = set()
    for key, value in (config.get("sensorMappings") or {}).items():
        base_key = key[:-len(power_sensors.ADDITIONAL_SUFFIX)] if key.endswith(power_sensors.ADDITIONAL_SUFFIX) else key
        if base_key not in HEALTH_MONITORED_SENSOR_KEYS and key != "electricity_grid_power_sensors":
            continue
        if isinstance(value, list):
            current_entity_ids.update(v for v in value if v)
        elif value:
            current_entity_ids.add(value)
    for problem in problem_registry.active_problems():
        problem_id = problem.get("id", "")
        for prefix in ("sensor_unavailable:", "sensor_stale:"):
            if problem_id.startswith(prefix):
                entity_id = problem_id[len(prefix):]
                if entity_id and entity_id not in current_entity_ids:
                    problem_registry.clear(problem_id)
                break


def _note_indoor_temp_staleness(entity_id, age_seconds):
    """Registriert/loescht das Problem 'sensor_stale:<entity_id>' fuer den Innentemperatur-Sensor
    auf der Fehler-/Statuskarte. age_seconds=None -> HA liefert keinen Zeitstempel bzw. der Sensor
    ist gar nicht zugeordnet/unavailable (letzteres deckt bereits 'sensor_unavailable:' ab) ->
    hier nichts melden, nur ein evtl. offenes Stale-Problem freigeben."""
    if not entity_id:
        return
    problem_id = f"sensor_stale:{entity_id}"
    if age_seconds is not None and age_seconds > INDOOR_TEMP_STALE_SECONDS:
        hours = age_seconds / 3600.0
        seit = f"{hours:.0f} Stunden" if hours >= 2 else f"{age_seconds / 60:.0f} Minuten"
        problem_registry.register(
            problem_id,
            f"Der Sensor für \"Innenraumtemperatur (gemessen)\" ({entity_id}) hat sich seit "
            f"{seit} nicht aktualisiert. Solange rechnet shyft-power mit der Prognose des letzten "
            f"Laufs bzw. der gewünschten Mindest-Raumtemperatur statt mit dem Messwert - prüfe "
            f"den Sensor bzw. die zugehörige Integration.",
        )
    else:
        problem_registry.clear(problem_id)


def compute_ti0_field(config):
    """Fertiger T_i_0-Wert fuer den Optimierer, addon-seitig berechnet und als liveValue
    'HP - Temp Indoor T_i_0' in die Site-JSON geschrieben (der Server bevorzugt dieses Feld vor
    dem Rohwert 'HP - Temp Indoor measured'). Die Abweichung der gemessenen Innentemperatur von
    der konfigurierten Untergrenze wird durch 10 gedaempft und auf [t_min, t_min+Puffer] geklemmt
    - so bleibt das in Julia auf T_i[1] fixierte T_i_0 sicher innerhalb des Bandes; ein Rohwert
    an/ueber der Puffer-Obergrenze macht das Modell sonst infeasible -> NaN im Output.
    Rueckfall auf die Prognose des letzten Laufs, wenn der Sensor fehlt/nicht zugeordnet/aelter
    als 1 h ist (dann auch ein Fehlerhinweis auf der Konfigurationsseite), und auf t_min selbst,
    wenn es keine brauchbare vorherige output.csv gibt."""
    try:
        t_min = float(config.get("hpHeatingTargetTempMin") or 21)
    except (TypeError, ValueError):
        t_min = 21.0
    ceiling = t_min + _heating_buffer_delta(config)

    raw = None
    age = None
    state = _read_mapped_entity_state(config, "heatpump_temp_indoor_measured")
    if state is not None and state.last_updated is not None:
        age = (datetime.now(timezone.utc) - state.last_updated).total_seconds()
        if 0 <= age <= INDOOR_TEMP_STALE_SECONDS:
            try:
                value, _ = convert_to_expected_unit("heatpump_temp_indoor_measured", state.state, state.unit)
                raw = float(value)
            except Exception:
                raw = None
    _note_indoor_temp_staleness(config.get("sensorMappings", {}).get("heatpump_temp_indoor_measured", ""), age)

    if raw is None:
        raw = _last_output_csv_ti_raw_equivalent(t_min)

    if raw is None:
        ti0 = t_min
    else:
        compressed = t_min + (raw - t_min) / 10.0
        ti0 = min(max(compressed, t_min), ceiling)
    return round(ti0, 3)


def _read_mapped_bool_on(config, sensor_key, anything_but_off=False):
    """Interpretiert einen zugeordneten binary_sensor/switch als An/Aus - None, wenn nicht
    zugeordnet/nicht lesbar. Default: HA's uebliche 'on'/'off'-Zustaende (raw == 'on').
    anything_but_off=True: jeder Zustand ausser 'off' zaehlt als an - fuer Sensoren, die statt eines
    reinen on/off-Schalters Betriebsmodi wie 'auto'/'heat'/'eco' liefern (z.B. Waermepumpe an/aus,
    siehe Nutzer-Feedback: 'auto' sollte dort als 'an' gelten)."""
    raw = _read_mapped_raw_state(config, sensor_key)
    if raw is None:
        return None
    entity_id = mapped_entity_id(config, sensor_key)
    if entity_id.split(".")[0] in HEATING_ROD_VALUE_DOMAINS:
        # Value-Entitaet (z.B. Heizstab-"Leistungsvorgabe"): an = Wert groesser 0
        try:
            return float(raw) > 0
        except ValueError:
            return None
    if anything_but_off:
        return raw.lower() != "off"
    return raw.lower() == "on"


def _detect_flow_sign_for_entity(flow_entity_id, soc_entity_id):
    """+1 (positiver Rohwert des Sensors flow_entity_id = Laden), -1 (positiver Rohwert = Entladen) oder None (zu wenig/keine
    eindeutige Datenbasis). Vergleicht stundenweise den SOC-Verlauf (steigt/faellt) mit dem Rohwert in derselben Stunde, ueber
    BATTERY_SIGN_DETECTION_DAYS Tage Historie - per load_entity_history_raw + _forward_fill_hourly, denselben Bausteinen wie
    der Anwesenheits-Backfill (siehe backfill_car_presence_log)."""
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = now_hour - timedelta(days=BATTERY_SIGN_DETECTION_DAYS)
    hours = [start + timedelta(hours=i) for i in range(int((now_hour - start).total_seconds() // 3600))]

    try:
        flow_events = homeassistant_adapter.load_entity_history_raw(flow_entity_id, start, now_hour)
        soc_events = homeassistant_adapter.load_entity_history_raw(soc_entity_id, start, now_hour)
    except Exception as e:
        print("[Shyft] Batterie-Vorzeichen-Erkennung: Historie konnte nicht geladen werden:", repr(e))
        return None

    flow_by_hour = _forward_fill_hourly(flow_events, hours)
    soc_by_hour = {}
    for hour_dt, soc_state in _forward_fill_hourly(soc_events, hours).items():
        try:
            soc_by_hour[hour_dt] = float(soc_state)
        except (TypeError, ValueError):
            pass
    return power_sensors.vote_sign_from_soc(flow_by_hour, soc_by_hour, hours, BATTERY_SIGN_MIN_SAMPLES)


def detect_battery_flow_sign_convention():
    """Bestimmt empirisch, ob am rohen photovoltaic_powerflow_battery-Sensor ein negativer oder
    positiver Wert das Laden des Heimspeichers bedeutet - das ist (anders als beim Netz-Sensor)
    nicht herstellerunabhaengig standardisiert. Gibt "raw_positive_is_charging",
    "raw_negative_is_charging" oder None (zu wenig/keine eindeutige Datenbasis) zurueck - schreibt
    NICHT selbst in die Config, das macht maybe_detect_battery_flow_sign_convention."""
    config = _read_current_config()
    flow_entity_id = config.get("sensorMappings", {}).get("photovoltaic_powerflow_battery", "")
    soc_entity_id = config.get("sensorMappings", {}).get("battery_state_of_charge", "")
    if not flow_entity_id or not soc_entity_id:
        return None
    sign = _detect_flow_sign_for_entity(flow_entity_id, soc_entity_id)
    if sign is None:
        return None
    return "raw_positive_is_charging" if sign > 0 else "raw_negative_is_charging"


def maybe_detect_power_sensor_signs():
    """Mehrere Batterie-Sensoren im Feld (z.B. SENEC: Laden und Entladen getrennt): ermittelt fuer jeden Sensor, dessen Richtung weder manuell
    festgelegt noch aus dem Namen ersichtlich ist, das Vorzeichen aus dem SOC-Verlauf und legt es in config['powerSensorSignDetected'] ab
    (siehe power_sensors). Bereits erkannte Sensoren werden nicht erneut ausgewertet; Eintraege entfernter Sensoren verfallen. Mit nur einem
    Sensor im Feld gilt weiterhin die bisherige Konvention-Erkennung (maybe_detect_battery_flow_sign_convention)."""
    config = _read_current_config()
    previous = config.get("powerSensorSignDetected") or {}
    if not _is_multi_power_field(config, "photovoltaic_powerflow_battery"):
        if previous:
            config["powerSensorSignDetected"] = {}
            _write_current_config(config)
        return
    entity_ids = power_sensors.field_entity_ids(config.get("sensorMappings"), "photovoltaic_powerflow_battery")
    detected = {entity_id: sign for entity_id, sign in previous.items() if entity_id in entity_ids}
    soc_entity_id = (config.get("sensorMappings") or {}).get("battery_state_of_charge", "")
    manual = config.get("powerSensorSigns") or {}
    if soc_entity_id:
        for entity_id in entity_ids:
            if entity_id in detected or manual.get(entity_id) in (power_sensors.SIGN_PLUS, power_sensors.SIGN_MINUS):
                continue
            try:
                friendly_name = homeassistant_adapter.load_entity_state(entity_id).friendly_name
            except Exception:
                friendly_name = None
            if power_sensors.name_hint("photovoltaic_powerflow_battery", entity_id, friendly_name) is not None:
                continue  # der Name entscheidet bereits
            sign = _detect_flow_sign_for_entity(entity_id, soc_entity_id)
            if sign is not None:
                detected[entity_id] = sign
                print(f"[Shyft] Batterie-Sensor {entity_id}: Vorzeichen aus dem SOC-Verlauf erkannt ({'positiv = Laden' if sign > 0 else 'positiv = Entladen'}).")
    if detected != previous:
        config = _read_current_config()  # frisch lesen, falls sich die Config zwischenzeitlich geaendert hat
        config["powerSensorSignDetected"] = detected
        _write_current_config(config)


def maybe_detect_battery_flow_sign_convention():
    "Versucht detect_battery_flow_sign_convention, aber nur wenn noch kein Ergebnis vorliegt und kein manueller Override gesetzt ist - re-triggerbar (Config-Save, Addon-Start, taeglicher Cron), bis genug Datenbasis vorhanden ist."
    maybe_detect_power_sensor_signs()
    config = _read_current_config()
    if _is_multi_power_field(config, "photovoltaic_powerflow_battery"):
        return  # je Sensor korrigiert (siehe power_sensors), die einzelne Konvention entfaellt
    if config.get("batteryFlowSignOverride") is not None:
        return
    if config.get("batteryFlowSignConvention") is not None:
        return
    convention = detect_battery_flow_sign_convention()
    if convention is None:
        return
    config = _read_current_config()  # frisch lesen, falls sich die Config zwischenzeitlich geaendert hat
    config["batteryFlowSignConvention"] = convention
    _write_current_config(config)
    print(f"[Shyft] Batterie-Vorzeichen erkannt: {convention}")


def _normalized_battery_kw(config, raw_kw):
    "Wendet die erkannte/uebersteuerte Vorzeichen-Konvention an, damit compute_energy_flow_data immer 'positiv = laedt, negativ = entlaedt' liefert, unabhaengig vom rohen Sensor-Vorzeichen."
    if raw_kw is None:
        return None
    override = config.get("batteryFlowSignOverride")
    if override is True:
        return -raw_kw
    if override is False:
        return raw_kw
    convention = config.get("batteryFlowSignConvention")
    if convention == "raw_negative_is_charging":
        return -raw_kw
    return raw_kw  # Default/"raw_positive_is_charging": roh uebernehmen, solange nichts erkannt/uebersteuert wurde


PRICE_HIGH_THRESHOLD_CENT = 40
PRICE_LOW_THRESHOLD_CENT = 25


def _current_gross_buy_price_eur(config):
    """Brutto-Einkaufspreis der aktuellen Viertelstunde (EUR/kWh) - exakt der Wert, den der Strompreis-Chart (readStrompreis) fuer diese Viertelstunde zeigt: Boersenpreis inkl. Aufschlag/Netzentgelt bzw. fester/HT-NT-Tarif aus der Konfiguration (siehe compute_price_buy_array). None, wenn der Tarif nicht (ausreichend) konfiguriert ist oder keine Preise vorliegen."""
    midnight_utc = _hour_floor(_local_now().replace(hour=0)).astimezone(timezone.utc)
    now_utc = datetime.now(timezone.utc)
    prices = compute_price_buy_quarters(config, midnight_utc, MIDNIGHT_ANCHORED_CHART_HOURS) or []
    index = int((now_utc - midnight_utc).total_seconds() // 900)
    if index < 0 or index >= len(prices):
        return None
    return prices[index]


def _price_level(price_cent):
    "Einstufung des Strompreises - Grenzen wie im Strompreis-Chart (colorBands in www/app.js: ab Schwelle teuer, bis Schwelle guenstig - jeweils inklusive)."
    if price_cent >= PRICE_HIGH_THRESHOLD_CENT:
        return "hoch"
    if price_cent <= PRICE_LOW_THRESHOLD_CENT:
        return "niedrig"
    return "mittel"


def _read_current_price_info(config=None):
    """Aktueller Strompreis (Cent/kWh) + Einstufung fuers Energiefluss-Widget. Bevorzugt der Brutto-Preis aus der Tarif-Konfiguration (wie im
    Strompreis-Chart, inkl. Aufschlaegen/Netzentgelten - siehe _current_gross_buy_price_eur); nur wenn der nicht verfuegbar ist (Tarif nicht
    konfiguriert, keine Preise), der Preis aus dem stuendlich gecachten dashboard_cache.json (siehe sync_dashboard_chart_data), dort ohne
    zusaetzlichen shyft-Call. None, wenn auch dort nichts vorliegt oder die aktuelle Stunde nicht abgedeckt ist."""
    try:
        gross_eur = _current_gross_buy_price_eur(config if config is not None else _read_current_config())
        if gross_eur is not None:
            price_cent = round(float(gross_eur) * 100, 1)
            return {"cent": price_cent, "level": _price_level(price_cent)}
    except Exception as e:
        print("[Shyft] Brutto-Strompreis fuers Energiefluss-Widget nicht berechenbar, nehme den Cache-Preis:", repr(e))
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        return None
    input_csv = cache.get("input_csv")
    creation_date_ms = cache.get("creation_date")
    if not input_csv or creation_date_ms is None:
        return None
    start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    index = int((now_hour - start).total_seconds() // 3600)
    try:
        rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
    except Exception:
        return None
    if index < 0 or index >= len(rows):
        return None
    try:
        price_cent = round(_safe_float(rows[index].get("p_buy")) * 100, 1)
    except (TypeError, ValueError):
        return None
    return {"cent": price_cent, "level": _price_level(price_cent)}


# Sicherheitsmarge auf den guenstigsten noch bevorstehenden Strompreis - siehe compute_wb_p_min.
WB_P_MIN_MARGIN_EUR = 0.03
# Ab dieser Summe (kWh PRO TAG) aus PV_GR + PV_EV gilt der Optimierungszeitraum der letzten output.csv als PV-Ueberschuss-Fall und p_min wird
# auf Basis von p_sell statt p_buy gerechnet. PV_GR (PV -> Netz) und PV_EV (PV -> Auto) sind beide >= 0 und beschreiben die ueber den
# Sofortbedarf hinaus verfuegbare PV-Energie. Die Schwelle wird auf den tatsaechlichen Optimierungszeitraum hochgerechnet (kWh/Tag / 24 je Stunde
# mal Anzahl Stunden des Laufs, z.B. 5 kWh/Tag -> 10 kWh bei 48 h), siehe _wb_p_min_basis.
WB_P_MIN_PSELL_SWITCH_KWH_PER_DAY = 5.0


def _wb_p_min_basis():
    """(Preisspalte, PV-Ueberschuss-Summe in kWh oder None, Schwelle in kWh oder None, Anzahl Stunden des Laufs oder None): 'p_buy' (Normalfall)
    oder 'p_sell', je nach der letzten output.csv im Dashboard-Cache: uebersteigt die Summe aus PV_GR + PV_EV ueber alle Stunden des Laufs die
    Schwelle WB_P_MIN_PSELL_SWITCH_KWH_PER_DAY / 24 * Stunden (deutlich PV-Ueberschuss vorhanden), wird 'p_sell' gewaehlt. 'p_buy' als Rueckfall
    (Summe/Schwelle None), wenn keine output.csv vorliegt oder sie nicht lesbar ist."""
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
        output_csv = cache.get("output_csv")
        if not output_csv:
            return "p_buy", None, None, None
        out_rows = list(csv.DictReader(io.StringIO(output_csv)))
        pv_surplus = sum(_safe_float(r.get("PV_GR")) + _safe_float(r.get("PV_EV")) for r in out_rows)
        threshold = WB_P_MIN_PSELL_SWITCH_KWH_PER_DAY / 24 * len(out_rows)
        return ("p_sell" if pv_surplus > threshold else "p_buy"), pv_surplus, threshold, len(out_rows)
    except Exception:
        return "p_buy", None, None, None


def _wb_p_min_price_column():
    "'p_buy' oder 'p_sell' - siehe _wb_p_min_basis."
    return _wb_p_min_basis()[0]


def compute_wb_p_min():
    """WB - p_min (EUR/kWh): der niedrigste ab jetzt (inklusive der aktuellen Stunde) noch
    bevorstehende Strompreis plus WB_P_MIN_MARGIN_EUR Sicherheitsmarge, aus der zuletzt
    gecachten input.csv. Vergangene Stunden werden bewusst ausgeschlossen - der Optimierer soll
    die Wallbox nie unterhalb dessen laden lassen, was ohnehin der guenstigste noch kommende
    Preis waere. Basispreis ist normalerweise p_buy; hat der letzte Optimierungslauf ueber den
    ganzen Zeitraum PV_GR + PV_EV > WB_P_MIN_PSELL_SWITCH_KWH_PER_DAY (je Tag, auf den Zeitraum hochgerechnet) ergeben (PV-Ueberschuss-Fall),
    wird stattdessen p_sell verwendet (siehe _wb_p_min_price_column). None, wenn noch kein Cache
    vorhanden oder keine bevorstehende Stunde darin abgedeckt ist."""
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        return None
    input_csv = cache.get("input_csv")
    creation_date_ms = cache.get("creation_date")
    if not input_csv or creation_date_ms is None:
        return None
    start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    current_index = int((now_hour - start).total_seconds() // 3600)
    try:
        rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
    except Exception:
        return None
    price_column, pv_surplus_kwh, switch_threshold_kwh, run_hours = _wb_p_min_basis()
    upcoming_prices = []
    for i, row in enumerate(rows):
        if i < current_index:
            continue  # Stunden vor "jetzt" ausschliessen
        try:
            upcoming_prices.append(_safe_float(row.get(price_column)))
        except (TypeError, ValueError):
            continue
    if not upcoming_prices:
        return None
    p_min = round(min(upcoming_prices) + WB_P_MIN_MARGIN_EUR, 4)
    # Diagnose-Log: der Wert ist der Endwert des Stroms im Auto im Optimierer (Laden lohnt sich nur in Stunden mit p_buy < p_min) und haengt
    # davon ab, ob der LETZTE Plan einen PV-Ueberschuss ueber der Schwelle hatte (dann p_sell-Basis) - kann also von Lauf zu Lauf wechseln.
    surplus_text = f"{pv_surplus_kwh:.1f} kWh" if pv_surplus_kwh is not None else "unbekannt (keine output.csv)"
    p_buy_prices = []
    for i, row in enumerate(rows):
        if i >= current_index:
            try:
                p_buy_prices.append(_safe_float(row.get("p_buy")))
            except (TypeError, ValueError):
                pass
    cheapest_p_buy = f"{min(p_buy_prices):.4f}" if p_buy_prices else "?"
    threshold_text = (f"{switch_threshold_kwh:.1f} kWh = {WB_P_MIN_PSELL_SWITCH_KWH_PER_DAY} kWh/Tag x {run_hours} h"
                      if switch_threshold_kwh is not None else "-")
    print(f"[Shyft] WB p_min={p_min} EUR/kWh: Basis {price_column} (PV_GR+PV_EV des letzten Plans {surplus_text}, Schwelle {threshold_text}), "
          f"niedrigster kommender {price_column} {min(upcoming_prices):.4f} + Marge {WB_P_MIN_MARGIN_EUR}; niedrigster kommender p_buy {cheapest_p_buy}; "
          f"Cache-Lauf {start.isoformat()}")
    return p_min


# ---- Laderegel: Endwert-Stufen des E-Autos (siehe ev_tiers.py) ----------------------------------------------------------------------------
# Preis-Historie fuer die Quantile: Boersenpreis (brutto, ohne Netzentgelt/Aufschlag) je Stunde. Gespeichert wird der Boersenpreis statt
# des fertigen Einkaufspreises, damit eine spaetere Tarif-Aenderung (Netzentgelt, Aufschlag) rueckwirkend gilt.
SPOT_HISTORY_PATH = "/data/spot_price_history_quarters.json"  # Viertelstunden-Historie (die frueheren Stunden-Dateien spot_price_history.json bleiben ungenutzt liegen)
SPOT_HISTORY_DAYS = 35
SPOT_HISTORY_KEEP_DAYS = 42
SPOT_HISTORY_BACKFILL_CHUNK_DAYS = 7
SPOT_HISTORY_BACKFILL_RETRY_SECONDS = 3600
SPOT_HISTORY_TARIFF_MODES = ("dynamic", "dynamic_variable")
_spot_history_lock = threading.Lock()


def _load_spot_history():
    "({quarter_start_epoch_ms: EUR/kWh brutto}, meta) - leer, wenn die Datei fehlt oder unlesbar ist."
    try:
        with open(SPOT_HISTORY_PATH, "r") as f:
            data = json.load(f)
        return {int(k): float(v) for k, v in (data.get("prices") or {}).items()}, data.get("meta") or {}
    except Exception:
        return {}, {}


def _save_spot_history(prices, meta):
    tmp_path = SPOT_HISTORY_PATH + ".tmp"
    try:
        with open(tmp_path, "w") as f:
            json.dump({"prices": {str(k): v for k, v in sorted(prices.items())}, "meta": meta}, f)
        os.replace(tmp_path, SPOT_HISTORY_PATH)
    except Exception as e:
        print("[Shyft] Preis-Historie konnte nicht gespeichert werden:", repr(e))


def update_spot_price_history():
    """Haelt die Boersenpreis-Historie (Viertelstunden) der letzten SPOT_HISTORY_DAYS Tage aktuell: uebernimmt die bereits vergangenen
    Viertelstunden aus dem Fenster des stuendlichen Syncs und fuellt Luecken (erster Start, laengere Pause) in Wochen-Abschnitten bei
    Energy-Charts nach - hoechstens einmal je SPOT_HISTORY_BACKFILL_RETRY_SECONDS, damit ein Ausfall der API den Sync nicht ausbremst."""
    with _spot_history_lock:
        prices, meta = _load_spot_history()
        now_ms = int(time.time() * 1000)
        quarter_ms = now_ms - now_ms % QUARTER_MS
        day_ms = 24 * 3600 * 1000
        for ts, price in _fetch_spot_quarters().items():
            if ts < quarter_ms:
                prices[ts] = price
        window_start = quarter_ms - SPOT_HISTORY_DAYS * day_ms
        have = sum(1 for ts in prices if window_start <= ts < quarter_ms)
        if have < 0.95 * SPOT_HISTORY_DAYS * 96 and time.time() - meta.get("last_backfill_attempt", 0) > SPOT_HISTORY_BACKFILL_RETRY_SECONDS:
            meta["last_backfill_attempt"] = time.time()
            first_day = datetime.fromtimestamp(window_start / 1000, tz=timezone.utc).astimezone(get_ha_timezone()).date()
            last_day = _local_now().date()
            day = first_day
            while day <= last_day:
                chunk_end = min(day + timedelta(days=SPOT_HISTORY_BACKFILL_CHUNK_DAYS - 1), last_day)
                try:
                    for ts, price in _request_energy_charts(day, chunk_end).items():
                        if ts < quarter_ms:
                            prices[ts] = price
                except Exception as e:
                    print("[Shyft] Preis-Historie: Nachfuellen bei Energy-Charts fehlgeschlagen:", repr(e))
                    break
                day = chunk_end + timedelta(days=1)
        cutoff = quarter_ms - SPOT_HISTORY_KEEP_DAYS * day_ms
        prices = {ts: v for ts, v in prices.items() if ts >= cutoff}
        _save_spot_history(prices, meta)


def _dynamic_tariff_adder(config):
    "Funktion (Stunden-Start UTC) -> Aufschlag in EUR/kWh auf den Brutto-Boersenpreis im dynamischen Tarif; None fuer andere Tarife oder unvollstaendige Eingaben (wie compute_price_buy_array)."
    mode = config.get("electricityTariffMode") or "fixed"

    def _cent(key):
        v = config.get(key)
        try:
            return float(v) / 100.0 if v is not None and v != "" else None
        except (TypeError, ValueError):
            return None

    if mode == "dynamic":
        surcharge = _cent("electricityDynamicSurchargeCent")
        return (lambda hour_utc: surcharge) if surcharge is not None else None
    if mode == "dynamic_variable":
        ht, nt = _cent("electricityNetzentgeltHtCent"), _cent("electricityNetzentgeltNtCent")
        standard = _cent("electricityNetzentgeltStandardCent")
        if ht is None or nt is None or standard is None:
            return None
        windows = config.get("electricityNetzentgeltWindows") or []
        quarters = set(config.get("electricityNetzentgeltQuarters") or [])

        def adder(hour_utc):
            tariff = _netzentgelt_tariff_for_hour(hour_utc.astimezone(get_ha_timezone()), windows, quarters)
            return ht if tariff == "ht" else (nt if tariff == "nt" else standard)
        return adder
    return None


def spot_history_buy_prices(config):
    "Einkaufspreise (brutto, EUR/kWh) je Stunde der letzten SPOT_HISTORY_DAYS Tage mit dem heutigen Tarif (Stundenpreis = Durchschnitt der vier Viertelstunden); None ohne dynamischen Tarif."
    adder = _dynamic_tariff_adder(config)
    if adder is None:
        return None
    quarters, _ = _load_spot_history()
    hour_ms = int(time.time() // 3600) * 3600 * 1000
    out = []
    for ts in range(hour_ms - SPOT_HISTORY_DAYS * 24 * 3600 * 1000, hour_ms, 3600 * 1000):
        slots = [quarters.get(ts + k * QUARTER_MS) for k in range(4)]
        if None in slots:
            continue
        out.append(sum(raw + adder(datetime.fromtimestamp((ts + k * QUARTER_MS) / 1000, tz=timezone.utc)) for k, raw in enumerate(slots)) / 4.0)
    return out


def _cache_upcoming_prices(price_column):
    "Noch bevorstehende Stunden (ab jetzt, inklusive der aktuellen) der Spalte price_column aus der zuletzt gecachten input.csv; [] ohne Cache."
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
        input_csv, creation_date_ms = cache.get("input_csv"), cache.get("creation_date")
        if not input_csv or creation_date_ms is None:
            return []
        start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
        now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        current_index = int((now_hour - start).total_seconds() // 3600)
        rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
        return [_safe_float(row.get(price_column)) for i, row in enumerate(rows) if i >= current_index and row.get(price_column) not in (None, "")]
    except Exception:
        return []


def compute_ev_tiers(config):
    """Endwert-Stufen des E-Autos fuer den Optimierer (siehe ev_tiers.build_tiers), abhaengig von der Laderegel des Nutzers. None, wenn noch
    keine bevorstehenden Preise bekannt sind (dann sendet der Sync nur WB - p_min)."""
    rule = ev_tiers.charge_rule(config)
    price_column = _wb_p_min_basis()[0]
    pv_mode = price_column == "p_sell"
    upcoming_buy = _cache_upcoming_prices("p_buy")
    sell_ref = None
    if pv_mode:
        upcoming_sell = _cache_upcoming_prices("p_sell")
        sell_ref = min(upcoming_sell) if upcoming_sell else None
    history = spot_history_buy_prices(config)
    tiers = ev_tiers.build_tiers(rule, history, upcoming_buy, pv_mode, sell_ref)
    if tiers is None:
        return None
    values = ", ".join(f"{k} {v * 100:.1f} ct" for k, v in tiers["values"].items())
    print(f"[Shyft] Laderegel '{rule}': {tiers['basis']} ({values}); Stufen {tiers['p']} bis Ladestand {tiers['soc']}")
    return tiers


def ev_pv_surplus_soc_cap(config):
    "Ladestand (%), bis zu dem mit PV-Ueberschuss geladen wird - aus der Laderegel (ersetzt die fruehere Einstellung 'Limit PV-Ueberschussladen')."
    return float(ev_tiers.pv_surplus_soc_cap_percent(config))


def _migrate_ev_charge_rule():
    """Einmal-Migration: der fruehere 'Mindestladestand' (evSocNormal) wird auf die neue Laderegel abgebildet (ev_tiers.
    charge_rule_from_legacy_soc_normal); das fruehere 'Limit PV-Ueberschussladen' (evSocMaxPvSurplus) entfaellt, die Grenze ergibt sich nun
    aus der Laderegel."""
    config = _read_current_config()
    if config.get("evChargeRule") in ev_tiers.EV_CHARGE_RULES:
        return
    if config.get("evSocNormal") is None and config.get("evSocMaxPvSurplus") is None:
        return  # nie angefasst - der Standard greift ohnehin (ev_tiers.charge_rule)
    config["evChargeRule"] = ev_tiers.charge_rule(config)
    _write_current_config(config)
    print("[Shyft] Laderegel aus Mindestladestand", config.get("evSocNormal"), "uebernommen:", config["evChargeRule"])


def compute_energy_flow_data():
    """Aggregiert alle Live-Werte fuers Energiefluss-Widget auf dem Dashboard (siehe
    buildEnergyFlowWidget im Frontend) in einem Response - jedes Geraet nur, wenn es ueberhaupt als
    Integration ausgewaehlt ist (integrationMappings), damit das Frontend nicht konfigurierte
    Geraete gar nicht erst zeichnet."""
    config = _read_current_config()
    integration_mappings = config.get("integrationMappings", {})

    def configured(section_key):
        return bool(integration_mappings.get(section_key))

    result = {}

    # last_updated-Zeitstempel je Rohsensor (ISO, oder None wenn nicht zugeordnet/nicht lesbar) -
    # das Frontend zeigt sie nur an, wenn der Wert aelter als ein Schwellwert ist (1min fuer die
    # Wechselrichter-Fluesse Grid/Household/Battery/PV, 10min fuer die uebrigen HA-Sensorwerte
    # z.B. Waermepumpe/Auto - siehe buildEnergyFlowLabel/formatKwWithTimestamp im Frontend). Werte,
    # die NICHT direkt aus HA kommen (z.B. der Strompreis aus _read_current_price_info, der aus dem
    # shyft-Cache stammt), bekommen bewusst keinen Zeitstempel.
    pv_configured = configured("wechselrichter")
    price_info = _read_current_price_info(config) if pv_configured else None
    # Netzleistung: wie im Rest des Addons (read_grid_power_kw) der zuletzt aktualisierte Wert aus
    # Wechselrichter-Sensor UND den 'Strom'-Kachel-Sensoren (z.B. Tibber Pulse, sekundenaktuell) -
    # nicht mehr nur der Wechselrichter-Sensor, der bei manchen Geraeten nur alle paar Minuten/Stunden
    # meldet (Anzeige blieb dann bei einem veralteten Wert samt "(HH:MM)"-Zeitstempel stehen).
    grid_kw, grid_updated_at = None, None
    if pv_configured:
        if is_demo_sensor(config, "photovoltaic_powerflow_grid"):
            grid_kw = _read_mapped_numeric(config, "photovoltaic_powerflow_grid")
            grid_updated_at = _read_mapped_last_updated_iso(config, "photovoltaic_powerflow_grid")
        else:
            grid_kw, grid_dt = _read_grid_power_kw_with_timestamp(config)
            grid_updated_at = grid_dt.isoformat() if grid_dt is not None else None
    result["grid"] = {
        "configured": pv_configured,
        "kw": grid_kw,
        "updatedAt": grid_updated_at,
        "priceCent": price_info["cent"] if price_info else None,
        "priceLevel": price_info["level"] if price_info else None,
    }
    result["pv"] = {
        "configured": pv_configured,
        "kw": _read_mapped_numeric(config, "photovoltaic_powerflow_pv") if pv_configured else None,
        "updatedAt": _read_mapped_last_updated_iso(config, "photovoltaic_powerflow_pv") if pv_configured else None,
    }
    if pv_configured and _is_multi_power_field(config, "photovoltaic_powerflow_load"):
        load_kw, load_dt = _power_field_live(config, "photovoltaic_powerflow_load")
        load_updated_at = load_dt.isoformat() if load_dt is not None else None
    else:
        load_kw = _read_mapped_numeric(config, "photovoltaic_powerflow_load") if pv_configured else None
        load_updated_at = _read_mapped_last_updated_iso(config, "photovoltaic_powerflow_load") if pv_configured else None
    wallbox_kw = _read_mapped_numeric(config, "wallbox_current_charging_power")
    # Mit aktivem Heizstab ist die Waermepumpe deaktiviert - ihr (evtl. noch zugeordneter) Leistungssensor zaehlt nicht mehr mit.
    heatpump_kw = None if heating_rod_active(config) else _read_mapped_numeric(config, "heatpump_current_power_elect")
    heatpump_kw_updated_at = _read_mapped_last_updated_iso(config, "heatpump_current_power_elect")
    residual_kw = load_kw
    if load_kw is not None and (wallbox_kw is not None or heatpump_kw is not None):
        residual_kw = max(0.0, load_kw - (wallbox_kw or 0.0) - (heatpump_kw or 0.0))
    result["household"] = {
        "configured": pv_configured,
        "kw": load_kw,
        "residualKw": residual_kw,
        # Der Haushaltsstrom-Wert kommt direkt vom Haus-Verbrauchssensor (photovoltaic_powerflow_load)
        # - dessen Zeitstempel gilt, auch wenn residualKw rechnerisch noch Wallbox/Waermepumpe abzieht.
        "updatedAt": load_updated_at,
    }

    battery_configured = configured("batterie")
    if battery_configured and pv_configured and _is_multi_power_field(config, "photovoltaic_powerflow_battery"):
        # Mehrere Sensoren: das Vorzeichen je Sensor ist schon korrigiert (positiv = laedt), die einzelne Konvention entfaellt.
        battery_kw, battery_dt = _power_field_live(config, "photovoltaic_powerflow_battery")
        battery_updated_at = battery_dt.isoformat() if battery_dt is not None else None
    elif battery_configured and pv_configured:
        battery_kw = _normalized_battery_kw(config, _read_mapped_numeric(config, "photovoltaic_powerflow_battery"))
        battery_updated_at = _read_mapped_last_updated_iso(config, "photovoltaic_powerflow_battery")
    else:
        battery_kw, battery_updated_at = None, None
    result["battery"] = {
        "configured": battery_configured,
        "soc": _read_mapped_numeric(config, "battery_state_of_charge") if battery_configured else None,
        "mode": _read_mapped_raw_state(config, "battery_storage_command_mode") if battery_configured else None,
        "kw": battery_kw,
        "updatedAt": battery_updated_at,
    }

    # Heizstab statt Waermepumpe (siehe heating_rod_active): das Dashboard zeigt dann an derselben Stelle den Heizstab ("isRod") mit
    # Warmwassertank-Temperatur und Heizstab-Status; "heatingOn" steht fest auf False (Heizung deaktiviert, siehe Chart "Raumtemperatur").
    rod_active = heating_rod_active(config)
    if rod_active:
        rod_on = _read_mapped_bool_on(config, "heatpump_dhw_on_off")
        if rod_on is None:
            rod_on = _read_mapped_bool_on(config, HEATING_ROD_SWITCH_SENSOR_FIELD)
        result["heatpump"] = {
            "configured": True,
            "isRod": True,
            "on": rod_on,
            "heatingOn": False,
            "supplyTempC": None,
            "dhwTankTempC": _read_mapped_numeric(config, "heatpump_dhw_tank_temp"),
            "targetTempC": None,
            "kw": heating_rod_power_kw(config),
            "updatedAt": _read_mapped_last_updated_iso(config, "heatpump_dhw_on_off"),
        }
    else:
        heatpump_configured = configured("waermepumpe")
        result["heatpump"] = {
            "configured": heatpump_configured,
            "isRod": False,
            "on": _read_mapped_bool_on(config, "heatpump_on_off", anything_but_off=True) if heatpump_configured else None,
            "heatingOn": _read_mapped_bool_on(config, "heatpump_heating_activated", anything_but_off=True) if heatpump_configured else None,
            # "Warmwassermodus aktiviert?" (gleiche Logik wie beim Optimierer: nicht zugeordnet = an, bei unknown der letzte bekannte Zustand) - bei False wird der
            # Warmwasser-Chart ausgeblendet (kein Bedarf an den Optimierer, die Prognose waere bedeutungslos).
            "dhwActivated": resolve_dhw_activated(config, homeassistant_adapter) if heatpump_configured else None,
            "supplyTempC": _read_mapped_numeric(config, "heatpump_supply_temp_hp") if heatpump_configured else None,
            "dhwTankTempC": _read_mapped_numeric(config, "heatpump_dhw_tank_temp") if heatpump_configured else None,
            "targetTempC": _read_mapped_numeric(config, "heatpump_heating_target_temp_normal") if heatpump_configured else None,
            "kw": heatpump_kw if heatpump_configured else None,
            # Ein einzelner Zeitstempel fuer die ganze Waermepumpen-Kachel (statt je Einzelwert) reicht -
            # das Frontend zeigt hier ohnehin primaer den kW-Wert mit Zeitstempel an.
            "updatedAt": heatpump_kw_updated_at if heatpump_configured else None,
        }

    raumtemperatur_configured = configured("raumtemperatur")
    result["indoorTemp"] = {
        "configured": raumtemperatur_configured,
        "tempC": _read_mapped_numeric(config, "heatpump_temp_indoor_measured") if raumtemperatur_configured else None,
        "updatedAt": _read_mapped_last_updated_iso(config, "heatpump_temp_indoor_measured") if raumtemperatur_configured else None,
    }

    car_configured = configured("auto")
    wallbox_configured = configured("wallbox")
    car_state = None
    if wallbox_configured:
        connected = is_car_ready_to_charge(config)
        if not connected:
            # Nicht eingesteckt: "home" statt "away", wenn der optionale Sensor "Auto - Zuhause?"
            # (electronicvehicle_home) "Zuhause" meldet - das Dashboard zeigt dann "zu Hause" statt
            # "abwesend". Ohne Sensor bzw. bei unbekanntem Zustand bleibt es bei "away".
            car_state = "home" if read_car_home_state(config) is True else "away"
        elif wallbox_kw and wallbox_kw > 0:
            car_state = "charging"
        else:
            car_state = "connected"
    battery_capacity_kwh = config.get("carBatteryCapacityKwh")
    consumption_kwh_per_100km = config.get("carConsumptionKwhPer100km")
    car_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge") if car_configured else None
    car_soc_updated_at = _read_mapped_last_updated_iso(config, "electronicvehicle_state_of_charge") if car_configured else None
    range_km = None
    if car_soc is not None and battery_capacity_kwh and consumption_kwh_per_100km:
        try:
            range_km = round(battery_capacity_kwh * car_soc / consumption_kwh_per_100km)
        except (TypeError, ZeroDivisionError):
            range_km = None
    result["car"] = {
        "configured": car_configured,
        "soc": car_soc,
        "rangeKm": range_km,
        "wallboxConfigured": wallbox_configured,
        "state": car_state,
        "chargingKw": wallbox_kw if car_state == "charging" else None,
        # SOC- und Lade-kW-Zeitstempel koennen auseinanderlaufen (unterschiedliche Sensoren) - das
        # Frontend zeigt bei "lädt" den Lade-kW-Zeitstempel, sonst den SOC-Zeitstempel (siehe
        # buildCarFlowValue im Frontend).
        "updatedAt": car_soc_updated_at,
        "chargingKwUpdatedAt": _read_mapped_last_updated_iso(config, "wallbox_current_charging_power") if car_state == "charging" else None,
    }

    sonstiger_verbraucher_configured = configured("sonstiger_verbraucher")
    sonstiger_verbraucher_status = _sonstiger_verbraucher_status(config) if sonstiger_verbraucher_configured else {"on": None, "updatedAt": None}
    result["sonstigerVerbraucher"] = {
        "configured": sonstiger_verbraucher_configured,
        "on": sonstiger_verbraucher_status["on"],
        "updatedAt": sonstiger_verbraucher_status["updatedAt"],
    }

    return result


@app.route("/dashboard/energy-flow", methods=["GET"])
def dashboardEnergyFlow():
    return jsonify(compute_energy_flow_data())


def _read_pv_surplus_actions():
    try:
        with open(PV_SURPLUS_ACTIONS_PATH, "r") as f:
            return json.load(f)
    except Exception:
        return []


def _write_pv_surplus_actions(actions):
    cutoff_ms = (datetime.now() - timedelta(days=PV_SURPLUS_ACTIONS_MAX_DAYS)).timestamp() * 1000
    pruned = [a for a in actions if a.get("active") or (a.get("end_ms") or 0) >= cutoff_ms]
    try:
        with open(PV_SURPLUS_ACTIONS_PATH, "w") as f:
            json.dump(pruned, f)
    except Exception as e:
        print("[Shyft] PV-Überschussladen: Aktionsliste konnte nicht gespeichert werden:", repr(e))


def _find_active_pv_surplus_session(actions):
    return next((a for a in actions if a.get("active")), None)


def _next_full_hour_ms(now_ms):
    "Millisekunden-Timestamp der naechsten vollen Stunde nach now_ms - die geplante Endzeit einer neu eroeffneten bzw. verlaengerten PV-Ueberschussladen-Session (siehe planned_end_ms)."
    now = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc)
    next_hour = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    return next_hour.timestamp() * 1000


def _append_pv_surplus_log(session, target_kw, note=None):
    "Vermerkt Ladeleistung und Uhrzeit im Log-Feld der Aktion, wie shyft-power es fuer seine eigenen Aktionen auch tut."
    timestamp = _local_now().strftime("%H:%M Uhr")
    line = f"{timestamp}: {target_kw:.1f} kW"
    if note:
        line += f" ({note})"
    session.setdefault("log", []).append(line)
    session["log"] = session["log"][-100:]


def _hour_start_ms(ms):
    "Beginn der UTC-Stunde, in der ms liegt (Millisekunden) - dieselbe Stundenteilung wie in der input.csv."
    return int(ms // 3600000) * 3600000


def _pv_surplus_session_energy_by_hour(session):
    """{hour_start_ms: kWh} - Flaeche unter der stufenweisen Ladeleistung ueber die Zeit (siehe
    'power_history'-Stuetzstellen, angelegt bei Session-Start und bei jeder erfolgreichen
    Regelungs-Aktualisierung, siehe _run_pv_surplus_charging_tick_impl), an den UTC-Stundengrenzen
    aufgeteilt: eine ueber mehrere Stunden verlaengerte Session (siehe
    _try_extend_pv_surplus_session) wird je Stunde mit deren eigenem Preis bewertet. Leer, wenn (noch)
    keine Stuetzstellen vorliegen (z.B. sehr alte, vor dieser Funktion angelegte Sessions)."""
    history = session.get("power_history") or []
    if not history:
        return {}
    end_ms = session.get("end_ms") if not session.get("active") else None
    if end_ms is None:
        end_ms = int(time.time() * 1000)
    by_hour = {}
    for i, point in enumerate(history):
        seg_start = point.get("at_ms")
        seg_end = history[i + 1].get("at_ms") if i + 1 < len(history) else end_ms
        if seg_start is None or seg_end is None or seg_end <= seg_start:
            continue
        kw = point.get("kw") or 0
        t = seg_start
        while t < seg_end:
            hour_ms = _hour_start_ms(t)
            chunk_end = min(seg_end, hour_ms + 3600000)
            by_hour[hour_ms] = by_hour.get(hour_ms, 0.0) + kw * (chunk_end - t) / 3600000.0
            t = chunk_end
    return by_hour


def _pv_surplus_session_energy_kwh(session):
    "Die insgesamt ueber diese Fallback-Session geladene Energiemenge (Summe von _pv_surplus_session_energy_by_hour) - 0.0, wenn (noch) keine Stuetzstellen vorliegen."
    return float(sum(_pv_surplus_session_energy_by_hour(session).values()))


def _capture_pv_surplus_hour_prices(session, hour_start_ms):
    """Haelt p_buy/p_sell der Stunde hour_start_ms in der Session fest ('hour_prices', Schluessel =
    Stundenbeginn in ms als String), solange der Dashboard-Cache diese Stunde noch enthaelt - der
    Cache enthaelt nur den JEWEILS LETZTEN Optimierungslauf (ab dessen Startstunde); eine schon
    vergangene Stunde laesst sich nach dem naechsten Lauf nicht mehr nachschlagen. Deshalb wird der
    Preis einer Stunde bei ihrem Beginn festgehalten (Session-Start bzw. Verlaengerung), nicht erst bei
    Session-Ende. Kein-Op, wenn schon vorhanden oder nicht ermittelbar."""
    prices = session.setdefault("hour_prices", {})
    key = str(int(hour_start_ms))
    if key in prices:
        return
    hour_start_utc = datetime.fromtimestamp(hour_start_ms / 1000, tz=timezone.utc)
    p_buy = _input_csv_value_for_hour(hour_start_utc, "p_buy")
    p_sell = _input_csv_value_for_hour(hour_start_utc, "p_sell")
    if p_buy is not None and p_sell is not None:
        prices[key] = {"p_buy": p_buy, "p_sell": p_sell}


def _input_csv_value_for_hour(hour_start_utc, column):
    "Wert einer input.csv-Spalte (z.B. 'p_buy'/'p_sell') fuer die Stunde hour_start_utc, aus dem aktuell gecachten Optimierungslauf (DASHBOARD_CACHE_PATH) - Preisquelle fuer _pv_surplus_session_value (Bezugspreis UND Einspeiseverguetung)."
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        return None
    input_csv = cache.get("input_csv")
    creation_date_ms = cache.get("creation_date")
    if not input_csv or creation_date_ms is None:
        return None
    start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    index = int((hour_start_utc - start).total_seconds() // 3600)
    try:
        rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
    except Exception:
        return None
    if index < 0 or index >= len(rows):
        return None
    return _safe_float(rows[index].get(column))


def _pv_surplus_session_value(session, config):
    """Ersparnis der PV-Ueberschussladen-Fallback-Session (eigene, vom Optimierer unabhaengige
    Regelschleife, siehe _run_pv_surplus_charging_tick_impl - kommt im Optimierer-Modell gar nicht
    vor, deshalb bewusst NICHT ueber die Verbrauchsanteils-Formel/X_sum gerechnet). Nutzer-Vorgabe:
    tatsaechlich geladene Energiemenge mal (Preis_EVStrom - Einspeiseverguetung_PVStrom), je UTC-Stunde
    mit deren eigenem Preis bewertet und aufsummiert (eine Session kann ueber mehrere Stunden laufen,
    siehe _try_extend_pv_surplus_session):
      CostsBase = sum(energy_kwh_h * p_buy_h)   (p_buy: voller Bezugspreis inkl. Netzentgelte/Abgaben,
                  nicht der reine Boersenpreis)
      CostsOpt  = sum(energy_kwh_h * p_sell_h)  (Einspeiseverguetung)
      Savings   = CostsBase - CostsOpt
    Die Preise stammen aus session['hour_prices'] (bei Stundenbeginn festgehalten, siehe
    _capture_pv_surplus_hour_prices), sonst aus dem aktuellen Dashboard-Cache.
    Fruehrer wurde CostsBase stattdessen aus der letzten regulaeren 'Auto laden'-Aktion abgeleitet
    (CostsBase/Energy(electr) dieser Aktion) - jetzt immer einheitlich ueber p_buy, einfacher und
    unabhaengig davon, ob/wann zuletzt eine reguläre Ladeaktion lief (Nutzer-Vorgabe).
    (None, None, None), wenn keine Energie geladen wurde oder ein Preis nicht ermittelbar ist (z.B.
    noch kein Dashboard-Cache vorhanden)."""
    energy_by_hour = _pv_surplus_session_energy_by_hour(session)
    energy_kwh = sum(energy_by_hour.values())
    if not energy_kwh:
        return None, None, None
    start_ms = session.get("start_ms")
    if start_ms is None:
        return None, None, None
    stored_prices = session.get("hour_prices") or {}
    costsbase = 0.0
    costsopt = 0.0
    for hour_ms, hour_energy in sorted(energy_by_hour.items()):
        prices = stored_prices.get(str(hour_ms))
        if prices:
            ev_price, feed_in = prices.get("p_buy"), prices.get("p_sell")
        else:
            hour_start_utc = datetime.fromtimestamp(hour_ms / 1000, tz=timezone.utc)
            ev_price = _input_csv_value_for_hour(hour_start_utc, "p_buy")
            feed_in = _input_csv_value_for_hour(hour_start_utc, "p_sell")
        if ev_price is None or feed_in is None:
            return None, None, None
        costsbase += hour_energy * ev_price
        costsopt += hour_energy * feed_in
    # Diagnose-Log (Nutzer-Vorgabe): energy_kwh/ev_price/feed_in sollten strukturell nie negativ
    # sein (power_history-Leistungswerte sind immer auf PV_SURPLUS_MIN_KW nach unten gekappt) - ein
    # negatives costsbase/costsopt ist also unerwartet. Bisher liessen sich weder die Rohwerte noch
    # die konkrete Stunde im Nachhinein rekonstruieren, sobald der Dashboard-Cache ueberschrieben
    # war (Nutzer-Beobachtung: costsbase/costsopt widersprachen sich, Ursache nicht mehr nachweisbar).
    if costsbase < 0 or costsopt < 0:
        print(f"[Shyft] PV-Überschussladen-Bewertung unerwartet negativ - energy_kwh={energy_kwh!r}, "
              f"energy_by_hour={energy_by_hour!r}, hour_prices={stored_prices!r}, "
              f"costsbase={costsbase!r}, costsopt={costsopt!r}, "
              f"session_start_ms={start_ms!r}, power_history={session.get('power_history')!r}")
    return costsbase - costsopt, costsbase, costsopt


def _pv_surplus_session_to_action(session, config):
    "Formt eine Fallback-Ladesession in dieselbe Form wie shyft-powers eigene Aktionen, damit sie in der Aktionsliste (Gerätesteuerung-Tab) nahtlos mit auftaucht (siehe readShyftActions). 'Savings'/'costsbase'/'costsopt' kommen bewusst NICHT aus der Verbrauchsanteils-Formel, sondern aus _pv_surplus_session_value (siehe dort)."
    target_kw = session.get("target_kw", 0)
    is_active = bool(session.get("active"))
    savings, costsbase, costsopt = _pv_surplus_session_value(session, config)
    return {
        "Action Name": "Auto laden",
        "Status": "aktiv" if is_active else "beendet",
        "Execution Status": "yes, started",
        "Target Value": target_kw,
        "Energy (electr)": _pv_surplus_session_energy_kwh(session),
        "Subtitle": f"PV-Überschussladen ({_pv_surplus_session_energy_kwh(session):.1f} kWh)",
        "Date Start": session.get("start_ms"),
        "Date End": session.get("end_ms") if not is_active else session.get("planned_end_ms"),
        "Savings": savings,
        "costsbase": costsbase,
        "costsopt": costsopt,
        "Log": "\n".join(session.get("log", [])),
        "Had Error": bool(session.get("had_error")),
    }


def _can_extend_pv_surplus_session(session, config):
    """Darf die Session zur vollen Stunde in die naechste Stunde verlaengert werden? Ja, wenn
    dieselben Bedingungen erfuellt sind, unter denen nach einem Stopp sofort eine neue Session
    eroeffnet wuerde (siehe else-Zweig in _run_pv_surplus_charging_tick_impl): Auto ladebereit,
    Heimspeicher-SOC ueber PV_SURPLUS_BATTERY_STOP_SOC, Auto-Ladestand unter dem Limit und weiterhin
    PV-Ueberschuss. Der Ueberschuss wird OHNE die eigene Last der Session beurteilt: waehrend die
    Wallbox laedt, ist der Netz-Sensor ausgeregelt (~0 kW) und zeigt keinen Ueberschuss - erst
    Netz-Leistung minus Wallbox-Leistung (Wallbox-Sensor, sonst das Ziel der Session) ist der Wert, den
    ein Neustart nach einem Stopp sehen wuerde. Nur so bleibt die Stundenverlaengerung gleichwertig zu
    'Stopp + sofortiger Neustart', ohne die Wallbox tatsaechlich zu unterbrechen. Ohne Netz-Messwert
    keine Verlaengerung (wie beim Neustart)."""
    if not is_car_ready_to_charge(config):
        return False
    battery_soc = read_home_battery_soc(config)
    has_battery = battery_soc is not None
    if has_battery and battery_soc <= PV_SURPLUS_BATTERY_STOP_SOC:
        return False
    ev_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge")
    max_ev_soc = ev_pv_surplus_soc_cap(config)
    if ev_soc is not None and max_ev_soc is not None and ev_soc >= float(max_ev_soc):
        return False
    grid_kw = read_grid_power_kw(config)
    if grid_kw is None:
        return False
    car_kw = _read_mapped_numeric(config, "wallbox_current_charging_power")
    if car_kw is None:
        car_kw = session.get("target_kw") or 0
    grid_without_car_kw = grid_kw - max(0.0, car_kw)
    threshold = PV_SURPLUS_START_THRESHOLD_KW if has_battery else PV_SURPLUS_START_THRESHOLD_NO_BATTERY_KW
    return grid_without_car_kw <= threshold


def _try_extend_pv_surplus_session(session, actions, config, now_ms):
    """Verlaengert die abgelaufene Session um die naechste volle Stunde (statt Stopp + Neustart: eine
    Karte, keine Wallbox-Unterbrechung, keine doppelten Benachrichtigungen), falls
    _can_extend_pv_surplus_session zutrifft. True bei Verlaengerung. Haelt dabei die Preise der neuen
    Stunde fest (siehe _capture_pv_surplus_hour_prices) - auch versaeumte Zwischenstunden, falls
    ausnahmsweise mehr als eine Stunde seit der letzten Verlaengerung vergangen ist."""
    if not _can_extend_pv_surplus_session(session, config):
        return False
    start_hour_ms = _hour_start_ms(session.get("start_ms") or now_ms)
    for hour_ms in range(start_hour_ms, _hour_start_ms(now_ms) + 1, 3600000):
        _capture_pv_surplus_hour_prices(session, hour_ms)
    session["planned_end_ms"] = _next_full_hour_ms(now_ms)
    _append_pv_surplus_log(session, session.get("target_kw", 0), note="Stunde verlängert")
    _write_pv_surplus_actions(actions)
    return True


def stop_pv_surplus_charging(actions, session, config, reason=None):
    try:
        execute_car_charge_stop(session.get("target_kw"))
        _append_pv_surplus_log(session, session.get("target_kw", 0), note=reason or "beendet")
    except Exception as e:
        _append_pv_surplus_log(session, session.get("target_kw", 0), note=f"Stop fehlgeschlagen: {e}")
        print("[Shyft] PV-Überschussladen: Stop fehlgeschlagen:", repr(e))
    session["active"] = False
    session["end_ms"] = int(time.time() * 1000)
    session["stop_reason"] = reason
    _write_pv_surplus_actions(actions)
    ended_action = _pv_surplus_session_to_action(session, config)
    try:
        energy_archive.archive_completed_action(ended_action)
    except Exception as e:
        print("[Shyft] Energie-Archiv: PV-Überschussladen-Aktion konnte nicht archiviert werden:", repr(e))
    notify_action_event(config, ended_action, "beendet")


_pv_surplus_lock = threading.Lock()


def run_pv_surplus_charging_tick():
    """Serialisiert _run_pv_surplus_charging_tick_impl-Aufrufe - der Tick kann jetzt sowohl vom
    5-Minuten-Cron-Job als auch live vom Websocket-Handler bei einer Netz- oder
    Wallbox-Statusaenderung ausgeloest werden (siehe live_entity_watcher.py); ohne diese Sperre
    koennten zwei gleichzeitige Ticks dieselbe Sessions-Datei inkonsistent lesen/schreiben oder
    versehentlich zwei aktive Ladesessions gleichzeitig anlegen."""
    with _pv_surplus_lock:
        _run_pv_surplus_charging_tick_impl()


def _run_pv_surplus_charging_tick_impl():
    """Regelkreis fuer die PV-Überschussladen-Rückfalllogik, alle 5 Minuten aufgerufen (siehe
    Scheduler) sowie live bei relevanten Sensoraenderungen. Reagiert direkt auf den Netz-Sensor
    statt auf shyft-powers PV-Prognose, und läuft unabhängig davon, ob shyft-power selbst gerade
    eine "Auto laden"-Aktion laufen hat (siehe Kommentar oben) - die "Auto laden"-Logik wandert
    perspektivisch ohnehin vollständig ins Addon."""
    config = _read_current_config()

    # Unabhaengig von der Fallback-Session unten: eine laufende Optimierer-PV-Ueberschuss-Aktion
    # (anderer Store, siehe _recheck_active_pv_surplus_optimizer_action) bekommt hier denselben
    # 5-Minuten-/Live-Sensor-Trigger fuer ihre Nachkorrektur mit. Try/except haelt einen Fehler hier
    # von der (bewusst komplett unabhaengigen) Fallback-Logik unten fern.
    try:
        _recheck_active_pv_surplus_optimizer_action(config)
    except Exception as e:
        print("[Shyft] PV-Überschussladen (laufende Optimierer-Aktion): Nachkorrektur-Tick fehlgeschlagen:", repr(e))

    actions = _read_pv_surplus_actions()
    session = _find_active_pv_surplus_session(actions)

    toggle_enabled = config.get("actionTypeEnabled", {}).get("car_charge_start", True)
    if not toggle_enabled:
        if session:
            stop_pv_surplus_charging(actions, session, config, reason="Auto laden deaktiviert")
        return

    # Jede Session ist auf die volle Stunde befristet (planned_end_ms, siehe Session-Eroeffnung
    # unten) - laeuft diese Frist ab, wird die Session bei fortbestehendem PV-Ueberschuss um eine
    # weitere Stunde verlaengert (_try_extend_pv_surplus_session, ohne Wallbox-Unterbrechung), sonst
    # explizit beendet statt implizit weiterzulaufen (mit Heimspeicher wuerde die Regelung sonst auch
    # ohne Ueberschuss endlos auf Minimalleistung weiterladen). Der naechste Tick eroeffnet bei Bedarf
    # eine GENUIN NEUE Session (siehe unten, "else"-Zweig) - eine beendete Session wird nie wieder
    # aktiv genommen, sondern bleibt als beendeter Eintrag stehen.
    now_ms = time.time() * 1000
    if session and session.get("planned_end_ms") is not None and now_ms >= session["planned_end_ms"]:
        if not _try_extend_pv_surplus_session(session, actions, config, now_ms):
            stop_pv_surplus_charging(actions, session, config, reason="Stunde abgelaufen")
            return

    car_ready = is_car_ready_to_charge(config)
    battery_soc = read_home_battery_soc(config)
    has_battery = battery_soc is not None
    grid_kw = read_grid_power_kw(config)

    if session:
        if not car_ready:
            stop_pv_surplus_charging(actions, session, config, reason="Auto nicht mehr ladebereit")
            return
        if has_battery and battery_soc <= PV_SURPLUS_BATTERY_STOP_SOC:
            stop_pv_surplus_charging(actions, session, config, reason=f"Heimspeicher-SOC auf {battery_soc:.0f}% gefallen")
            return
        ev_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge")
        max_ev_soc = ev_pv_surplus_soc_cap(config)
        if ev_soc is not None and max_ev_soc is not None and ev_soc >= float(max_ev_soc):
            stop_pv_surplus_charging(
                actions, session, config,
                reason=f"Auto-Ladestand {ev_soc:.0f}% ≥ PV-Grenze der Laderegel ({float(max_ev_soc):.0f}%)")
            return
        if grid_kw is None:
            return  # kein aktueller Messwert - Zielwert unveraendert bis zum naechsten Tick

        last_regulation_ms = session.get("last_regulation_ms", session.get("start_ms"))
        if last_regulation_ms is not None and now_ms - last_regulation_ms < PV_SURPLUS_REGULATION_MIN_INTERVAL_MS:
            return  # Wallbox/Auto erst Zeit geben, dem zuletzt gesetzten Ziel zu folgen (siehe PV_SURPLUS_REGULATION_MIN_INTERVAL_MS)

        target_kw = session.get("target_kw", PV_SURPLUS_MIN_KW)
        if grid_kw <= PV_SURPLUS_REGULATION_THRESHOLD_KW:
            # Selbst nach Ablauf der obigen Frist: ohne eine tatsaechlich neue Netz-Messung seit dem
            # letzten Erhoehungsschritt ist "weiter draufaddieren" nur eine Wiederholung derselben
            # (moeglicherweise noch veralteten) Messung, waehrend Wallbox/Auto die vorherige Erhoehung
            # noch gar nicht umgesetzt haben - genau das fuehrte zur Eskalation bis zum Anschlag.
            # PV_SURPLUS_LIVE_UPDATE_THRESHOLD_KW ist dieselbe Schwelle, ab der der Live-Trigger eine
            # Aenderung ueberhaupt erst als real genug einstuft. Gilt bewusst nur fuer den additiven
            # Erhoehungs-Zweig - der Absenk-Zweig unten ist durch den Prozentsatz + die feste Untergrenze
            # bereits selbstbegrenzend und darf/soll auch bei unveraendertem (weiterhin niedrigem)
            # Messwert schrittweise weiter absinken.
            last_regulation_grid_kw = session.get("last_regulation_grid_kw")
            if last_regulation_grid_kw is not None and abs(grid_kw - last_regulation_grid_kw) < PV_SURPLUS_LIVE_UPDATE_THRESHOLD_KW:
                return
            increase = abs(grid_kw) * PV_SURPLUS_INCREASE_OVERSHOOT
            if not has_battery:
                increase *= PV_SURPLUS_NO_BATTERY_INCREASE_SCALE
            new_target = target_kw + increase
        else:
            if not has_battery and target_kw <= PV_SURPLUS_MIN_KW + 1e-6:
                stop_pv_surplus_charging(actions, session, config, reason="keine Einspeisung mehr, Minimum erreicht")
                return
            if has_battery:
                new_target = target_kw * (1 - PV_SURPLUS_DECREASE_RATIO)
            else:
                decrease = max(target_kw * PV_SURPLUS_NO_BATTERY_DECREASE_RATIO, PV_SURPLUS_NO_BATTERY_MIN_DECREASE_KW)
                new_target = target_kw - decrease
        # obere Grenze aus den Wallbox-Eckdaten (siehe compute_wallbox_max_kw) UND der aktuell am
        # Wechselrichter gemessenen PV-Leistung (siehe _pv_surplus_target_ceiling_kw) - ohne dieses
        # Cap kann der additive Zweig oben (grid_kw <= Schwelle: "immer draufaddieren, solange
        # eingespeist wird") unbegrenzt weiter wachsen, weit ueber das hinaus, was die Wallbox
        # ueberhaupt zulaesst bzw. was PV ueberhaupt hergibt.
        new_target = max(PV_SURPLUS_MIN_KW, min(_pv_surplus_target_ceiling_kw(config), new_target))

        session["has_battery"] = has_battery
        try:
            execute_car_charge_start(new_target)
        except Exception as e:
            # target_kw bewusst NICHT aktualisieren: ein fehlgeschlagener Call hat die Wallbox nicht
            # veraendert, der naechste Tick soll also wieder vom zuletzt tatsaechlich angewendeten
            # Wert aus rechnen statt auf dem verworfenen (und damit weiter aufaddieren, ohne dass
            # jemals wieder ein gueltiger Wert zustande kommt).
            _append_pv_surplus_log(session, new_target, note=f"Fehler: {e}")
            print("[Shyft] PV-Überschussladen: Update fehlgeschlagen:", repr(e))
            _write_pv_surplus_actions(actions)
            return
        _append_pv_surplus_log(session, new_target)
        session["target_kw"] = new_target
        session["last_regulation_ms"] = int(now_ms)
        session["last_regulation_grid_kw"] = grid_kw
        # Fuer die nachtraegliche Ersparnis-Berechnung der Session (siehe _pv_surplus_session_energy_kwh):
        # jeder tatsaechlich angewendete Leistungswechsel als Stuetzstelle, NICHT bei einem
        # fehlgeschlagenen Versuch (der aendert die Wallbox ja nicht wirklich).
        session.setdefault("power_history", []).append({"at_ms": int(now_ms), "kw": new_target})
        _write_pv_surplus_actions(actions)
    else:
        if grid_kw is None or not car_ready:
            return
        # Solange der Heimspeicher noch nicht voll ist, soll ein PV-Ueberschuss zuerst dorthin
        # fliessen statt ans Auto - dieselbe Bedingung, die eine laufende Session oben beendet
        # (PV_SURPLUS_BATTERY_STOP_SOC), muss daher auch einen Neustart verhindern. Ohne diesen
        # Check konnte eine gerade wegen niedrigem SOC beendete Session Sekunden spaeter sofort
        # wieder neu eroeffnet werden, sobald der Netz-Sensor kurz erneut Einspeisung meldete.
        if has_battery and battery_soc <= PV_SURPLUS_BATTERY_STOP_SOC:
            return
        start_ev_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge")
        start_max_ev_soc = ev_pv_surplus_soc_cap(config)
        if start_ev_soc is not None and start_max_ev_soc is not None and start_ev_soc >= float(start_max_ev_soc):
            return
        # Der Ablauf der geplanten Stunde ist ein regulaerer, gewollter Uebergang (siehe oben,
        # "Stunde abgelaufen") - die naechste Stunde soll bei fortbestehendem Ueberschuss sofort
        # nahtlos weiterlaufen, nicht erst nach der Cooldown-Frist. Die Sperre gilt nur fuer
        # Sessions, die aus einem anderen (potenziell schwankenden) Grund beendet wurden.
        last_session = actions[-1] if actions else None
        last_end_ms = last_session.get("end_ms") if last_session else None
        if (last_session and last_session.get("stop_reason") != "Stunde abgelaufen"
                and last_end_ms is not None and now_ms - last_end_ms < PV_SURPLUS_RESTART_COOLDOWN_MS):
            return
        start_threshold = PV_SURPLUS_START_THRESHOLD_KW if has_battery else PV_SURPLUS_START_THRESHOLD_NO_BATTERY_KW
        if grid_kw > start_threshold:
            return

        target_kw = max(PV_SURPLUS_MIN_KW, min(_pv_surplus_target_ceiling_kw(config), abs(grid_kw)))
        try:
            execute_car_charge_start(target_kw)
        except Exception as e:
            print("[Shyft] PV-Überschussladen: Start fehlgeschlagen:", repr(e))
            return

        # Verhindert, dass eine bereits aktive Optimierer-"Auto laden"-Aktion (anderer Store,
        # COMPUTED_ACTIONS_PATH) und diese neue Fallback-Session gleichzeitig als "aktiv" auftauchen
        # (siehe readShyftActions, das beide Stores zusammenfuehrt) - die Wallbox laedt in beiden
        # Faellen bereits, die obige execute_car_charge_start-Anweisung bestaetigt nur den (ggf.
        # geaenderten) Zielwert erneut. Die Optimierer-Aktion wird nur in der Buchfuehrung beendet,
        # NICHT ueber handle_shyft_action_end/execute_car_charge_stop - das wuerde die Wallbox
        # unnoetig unterbrechen.
        active_optimizer_action = _active_optimizer_ev_charge_action()
        if active_optimizer_action:
            _convert_ev_charge_action_to_pv_surplus_fallback(active_optimizer_action, config)

        new_session = {"active": True, "target_kw": target_kw, "has_battery": has_battery,
                        "start_ms": int(now_ms), "planned_end_ms": _next_full_hour_ms(now_ms), "log": [],
                        "last_regulation_grid_kw": grid_kw,
                        "power_history": [{"at_ms": int(now_ms), "kw": target_kw}]}
        _append_pv_surplus_log(new_session, target_kw)
        _capture_pv_surplus_hour_prices(new_session, _hour_start_ms(now_ms))
        actions.append(new_session)
        _write_pv_surplus_actions(actions)
        notify_action_event(config, _pv_surplus_session_to_action(new_session, config), "gestartet")


# ---- Sofortladen bis zur Reserve (siehe ev_tiers.EV_RESERVE_START_SOC / EV_RESERVE_STOP_SOC) -------------------------------------
# Der Optimierer kennt die 10-%-Reserve nur als Endbedingung bzw. Endwert-Stufe und darf das Laden dafuer in die guenstigsten Stunden
# des Planungsfensters schieben. Steht ein eingestecktes Auto unter 10 %, laedt das Add-on deshalb selbst sofort mit voller Leistung
# bis 12 % - unabhaengig vom Plan. Laeuft gerade eine Optimierer-"Auto laden"-Aktion oder eine PV-Ueberschuss-Session, steuern die
# die Wallbox; endet sie vor 12 %, startet das Sofortladen wieder. Die Sessions erscheinen als "Auto laden" mit eigenem Untertitel.
EV_RESERVE_ACTIONS_PATH = "/data/ev_reserve_actions.json"


def _read_ev_reserve_actions():
    try:
        with open(EV_RESERVE_ACTIONS_PATH, "r") as f:
            return json.load(f)
    except Exception:
        return []


def _write_ev_reserve_actions(actions):
    cutoff_ms = (datetime.now() - timedelta(days=PV_SURPLUS_ACTIONS_MAX_DAYS)).timestamp() * 1000
    pruned = [a for a in actions if a.get("active") or (a.get("end_ms") or 0) >= cutoff_ms]
    try:
        with open(EV_RESERVE_ACTIONS_PATH, "w") as f:
            json.dump(pruned, f)
    except Exception as e:
        print("[Shyft] Sofortladen: Aktionsliste konnte nicht gespeichert werden:", repr(e))


def _ev_reserve_session_to_action(session, config):
    "Sofortladen-Session als 'Auto laden'-Aktion fuer die Aktionsliste (wie _pv_surplus_session_to_action); keine Ersparnis - es ist Pflichtladen."
    is_active = bool(session.get("active"))
    energy_kwh = _pv_surplus_session_energy_kwh(session)
    start_soc = ev_tiers.EV_RESERVE_START_SOC
    stop_soc = ev_tiers.EV_RESERVE_STOP_SOC
    return {
        "Action Name": EV_CHARGE_ACTION_NAME,
        "Status": "aktiv" if is_active else "beendet",
        "Execution Status": "yes, started",
        "Target Value": session.get("target_kw", 0),
        "Energy (electr)": energy_kwh,
        "Subtitle": f"Sofortladen: Ladestand unter {start_soc:.0f} %, lädt bis {stop_soc:.0f} % ({energy_kwh:.1f} kWh)",
        "Date Start": session.get("start_ms"),
        "Date End": session.get("end_ms") if not is_active else None,
        "Savings": None,
        "costsbase": None,
        "costsopt": None,
        "Log": "\n".join(session.get("log", [])),
        "Had Error": bool(session.get("had_error")),
    }


def _end_ev_reserve_session(sessions, session, config, reason, send_stop):
    if send_stop:
        try:
            execute_car_charge_stop(session.get("target_kw"))
        except Exception as e:
            session["had_error"] = True
            _append_pv_surplus_log(session, session.get("target_kw", 0), note=f"Stop fehlgeschlagen: {e}")
            print("[Shyft] Sofortladen: Stop fehlgeschlagen:", repr(e))
    now_ms = int(time.time() * 1000)
    if session.get("power_history") and session["power_history"][-1].get("kw"):
        session["power_history"].append({"at_ms": now_ms, "kw": 0})
    _append_pv_surplus_log(session, 0, note=reason)
    session["active"] = False
    session["end_ms"] = now_ms
    session["stop_reason"] = reason
    _write_ev_reserve_actions(sessions)
    ended_action = _ev_reserve_session_to_action(session, config)
    try:
        energy_archive.archive_completed_action(ended_action)
    except Exception as e:
        print("[Shyft] Energie-Archiv: Sofortladen-Aktion konnte nicht archiviert werden:", repr(e))
    notify_action_event(config, ended_action, "beendet")


def _run_ev_reserve_charging_locked(config):
    sessions = _read_ev_reserve_actions()
    session = next((a for a in sessions if a.get("active")), None)
    now_ms = int(time.time() * 1000)
    other_active = bool(_active_optimizer_ev_charge_action() or _find_active_pv_surplus_session(_read_pv_surplus_actions())
                        or next((a for a in _read_computed_actions() if a.get("Action Name") == EV_CHARGE_ACTION_NAME
                                 and (a.get("Status") or "").lower() == "aktiv" and a.get("Execution Status") == "yes, started"
                                 and not a.get("_convertedToPvSurplusFallback")), None))
    ev_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge")
    live_kw = _read_mapped_numeric(config, "wallbox_current_charging_power")
    decision = ev_tiers.reserve_charge_decision(session is not None, is_car_ready_to_charge(config), ev_soc, other_active,
                                                live_kw, now_ms, session.get("last_command_ms") if session else None)
    if decision is None:
        return
    if decision in ("start", "restart"):
        target_kw = compute_wallbox_max_kw(config)
        try:
            execute_car_charge_start(target_kw)
            error = None
        except Exception as e:
            error = e
            print("[Shyft] Sofortladen: Start fehlgeschlagen:", repr(e))
        if decision == "start":
            if error is not None:
                return  # naechste Minute erneut versuchen, keine Karte fuer einen nie gestarteten Ladevorgang
            session = {"active": True, "kind": "reserve", "target_kw": target_kw, "start_ms": now_ms, "log": [],
                       "start_soc": ev_soc, "last_command_ms": now_ms,
                       "power_history": [{"at_ms": now_ms, "kw": target_kw}]}
            _append_pv_surplus_log(session, target_kw, note=f"Start bei {ev_soc:.0f} %")
            sessions.append(session)
            _write_ev_reserve_actions(sessions)
            print(f"[Shyft] Sofortladen: Ladestand {ev_soc:.0f} % unter {ev_tiers.EV_RESERVE_START_SOC:.0f} % - lade bis {ev_tiers.EV_RESERVE_STOP_SOC:.0f} %")
            notify_action_event(config, _ev_reserve_session_to_action(session, config), "gestartet")
            return
        session["last_command_ms"] = now_ms
        if error is not None:
            _append_pv_surplus_log(session, target_kw, note=f"Neustart fehlgeschlagen: {error}")
        else:
            _append_pv_surplus_log(session, target_kw, note="Wallbox lud nicht - erneut gestartet")
        _write_ev_reserve_actions(sessions)
        return
    if decision == "stop":
        _end_ev_reserve_session(sessions, session, config, f"{ev_tiers.EV_RESERVE_STOP_SOC:.0f} % erreicht", send_stop=True)
    elif decision == "end":
        reason = "Auto nicht mehr ladebereit" if not is_car_ready_to_charge(config) else "andere Ladung läuft weiter"
        _end_ev_reserve_session(sessions, session, config, reason, send_stop=False)


def run_ev_reserve_charging():
    "Minuetlicher Job: Sofortladen bis zur Reserve. Laeuft nicht parallel zum Aktions-Poll oder PV-Ueberschuss-Tick (sonst naechste Minute)."
    if is_demo_mode():
        return
    config = _read_current_config()
    if not (_is_ev_wallbox_configured(config) and is_action_type_enabled(config, EV_CHARGE_ACTION_NAME)):
        return
    if not (config.get("sensorMappings", {}) or {}).get("electronicvehicle_state_of_charge"):
        return  # ohne Ladestand-Sensor keine Reserve-Erkennung
    if not _action_processing_lock.acquire(blocking=False):
        return
    try:
        if not _pv_surplus_lock.acquire(blocking=False):
            return
        try:
            _run_ev_reserve_charging_locked(config)
        finally:
            _pv_surplus_lock.release()
    finally:
        _action_processing_lock.release()


def run_ev_reserve_charging_periodically():
    with app.app_context():
        try:
            run_ev_reserve_charging()
        except Exception as e:
            print("[Shyft] Sofortladen fehlgeschlagen:", repr(e))


# number.set_value setzt nur einen Zahlenwert und aktiviert keine Warmwasserbereitung - die Solltemperatur kommt
# dynamisch aus dem Target Value der Aktion (siehe _start_dhw_target_temp_boost). Als "Befehl" der
# Warmwasserbereitung gilt er deshalb nicht (auch nicht aus einer aelteren Config).
HOT_WATER_FORBIDDEN_SERVICES = {"number.set_value"}


def execute_hot_water_activate():
    """"Warmwasserbereitung" is a single fixed action (e.g. a Wärmepumpe-integration's "one-time
    DHW charge" service) rather than a multi-stage recipe like "Auto laden" - there's no computed
    value and no branch to pick, and (unlike a wallbox) nothing to explicitly turn back off again,
    so this itself has no matching stop/end action (the Solltemperatur-Boost below does, see
    _end_dhw_target_temp_restore)."""
    config = _read_current_config()
    recipe = config.get("hotWaterRecipe", {})
    if recipe.get("type") == "ha_automation":
        trigger_ha_automation(recipe.get("haAutomationEntityId"), "start", None)
        return
    if recipe.get("service") in HOT_WATER_FORBIDDEN_SERVICES:
        raise Exception(f"'{recipe.get('service')}' ist kein Befehl zum Aktivieren der Warmwasserbereitung - bitte in der Konfiguration einen anderen Befehl wählen.")
    call_recipe_stage(recipe, integration_key="waermepumpe")


# ============================================================================
# Warmwasser: Solltemperatur-Boost - ergaenzt execute_hot_water_activate um einen echten Zielwert.
# compute_dhw_actions berechnet laengst einen Target Value (die vom Optimierer prognostizierte
# Warmwassertemperatur), der bisher nirgends an ein Geraet weitergegeben wurde - execute_hot_water_
# activate loest nur den fixen "einmalig aufheizen"-Befehl aus, ohne Zieltemperatur. Waehrend
# "Warmwasser" laeuft, wird die hier zugeordnete Solltemperatur-Entitaet der Waermepumpe deshalb
# zusaetzlich auf den Target Value gesetzt (siehe handle_shyft_action_start) und beim Beenden der
# Aktion wieder auf den Wert zurueckgesetzt, der dort unmittelbar vor dem Boost stand (siehe
# handle_shyft_action_end). Der Snapshot wird direkt auf der Aktion gespeichert
# (_dhwTargetTempRestoreValue) - die wird ueber _update_computed_action ohnehin schon persistiert,
# ueberlebt also einen Addon-Neustart zwischen Start und Ende. Anders als bei AUTO_MANAGED_CONTROLS
# gibt es hier keine "HA-Automation"-Variante - die Entitaet wird immer direkt geschrieben,
# unabhaengig davon, ob hotWaterRecipe.type "direct" oder "ha_automation" ist (die Aktivierung
# selbst bleibt davon unberuehrt). Optional: ist keine Entitaet zugeordnet, passiert einfach nichts
# (kein Fehler) - execute_hot_water_activate funktioniert unveraendert auch ohne diesen Boost.
# ============================================================================

DHW_TARGET_TEMP_SENSOR_FIELD = "heatpump_dhw_target_temp"
DHW_TARGET_TEMP_RETRY_DELAY_SECONDS = 10
DHW_TARGET_TEMP_RETRY_TIMEOUT_SECONDS = 60
DHW_TARGET_TEMP_TEST_TIMEOUT_SECONDS = 20
DHW_TARGET_TEMP_TEST_BOOST_C = 5


def _dhw_target_temp_entity(config):
    value = (config.get("sensorMappings", {}) or {}).get(DHW_TARGET_TEMP_SENSOR_FIELD, "")
    return "" if is_static_number_value(value) else value  # feste Zahl (nur Heizstab) ist keine Entitaet


# ============================================================================
# hw_soc_min: die Warmwasser-Solltemperatur-Entitaet ist gleichzeitig Eingabe (Untergrenze, unter
# die der Optimierer nie gehen soll) UND Steuerungsgroesse (waehrend "Warmwasser" laeuft, wird sie
# ueber diese Untergrenze hinaus angehoben, siehe _start_dhw_target_temp_boost). Statt dafuer ein
# eigenes Konfigurationsfeld abzufragen, wird die Untergrenze automatisch aus der juengsten
# Sensor-Historie abgeleitet (Minimum der letzten HW_SOC_MIN_HISTORY_HOURS Stunden) - in aller Regel
# genau der Wert, auf den die Entitaet zurueckfaellt, wenn gerade keine "Warmwasser"-Aktion laeuft.
#
# Sicherheitsnetz gegen ein "Hochschaukeln": ein einzelner fehlgeschlagener Rueckstell-Versuch am
# Ende einer Aktion (siehe _end_dhw_target_temp_restore) hinterlaesst die Entitaet dauerhaft auf dem
# angehobenen Wert - wuerde man dann OHNE weitere Pruefung einfach das Minimum der letzten Stunden
# uebernehmen, koennte dieser bereits erhoehte Wert selbst zur neuen "Untergrenze" werden, und mit
# jedem weiteren betroffenen Zyklus faelschlich immer weiter steigen. Ein fehlgeschlagenes
# Zuruecksetzen wird bereits jetzt als "action_failed:warmwasser"-Problem gemeldet (siehe
# handle_shyft_action_end/_note_action_outcome) und bleibt (bewusst ohne automatisches
# Verfallsdatum, siehe problem_registry) so lange aktiv, bis ein SPAETERES Zuruecksetzen wieder
# erfolgreich war - genau dieses Signal reicht als Sicherheitsbedingung: solange es aktiv ist, wird
# der zuletzt zwischengespeicherte Wert unveraendert weiterverwendet statt ein neues (potenziell
# durch den haengengebliebenen Boost verfaelschtes) Minimum zu uebernehmen.
# ============================================================================

HW_SOC_MIN_HISTORY_HOURS = 12


def compute_hw_soc_min(config):
    """Minimum der Warmwasser-Solltemperatur-Historie der letzten HW_SOC_MIN_HISTORY_HOURS Stunden -
    None, wenn keine Entitaet zugeordnet ist. Uebernimmt eine frische Berechnung nur, wenn seit dem
    letzten Zuruecksetzen einer "Warmwasser"-Aktion kein Fehlschlag aktiv gemeldet ist (siehe
    Modul-Kommentar oben) UND tatsaechlich verwertbare Messwerte in der Historie liegen - sonst wird
    der zuletzt zwischengespeicherte Wert (falls vorhanden) unveraendert zurueckgegeben, damit ein
    einzelner luecken-/fehlerhafter Durchlauf keinen bereits bekannten guten Wert verwirft.
    Mit fester Zahl statt Entitaet (nur Heizstab, siehe static_sensor_number) ist diese Zahl die Untergrenze."""
    static_number = static_sensor_number(config, DHW_TARGET_TEMP_SENSOR_FIELD)
    if static_number is not None:
        return static_number
    entity_id = _dhw_target_temp_entity(config)
    if not entity_id:
        return None
    cached_value = config.get("hwSocMinC")
    if problem_registry.is_active("action_failed:warmwasser"):
        return cached_value
    try:
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=HW_SOC_MIN_HISTORY_HOURS)
        events = homeassistant_adapter.load_entity_history_raw(entity_id, start, end)
    except Exception as e:
        print("[Shyft] hw_soc_min: Historie konnte nicht gelesen werden:", repr(e))
        return cached_value
    values = []
    for _last_changed, state in events:
        try:
            values.append(float(state))
        except (TypeError, ValueError):
            continue
    if not values:
        return cached_value
    return min(values)


def maybe_compute_hw_soc_min():
    "Wie maybe_detect_battery_flow_sign_convention - einmal beim Addon-Start UND taeglich per Cron (siehe Scheduler), damit hw_soc_min nicht auf einem veralteten Stand haengen bleibt, aber auch nicht bei jedem Tick unnoetig neu berechnet wird."
    config = _read_current_config()
    hw_soc_min = compute_hw_soc_min(config)
    if hw_soc_min != config.get("hwSocMinC"):
        config["hwSocMinC"] = hw_soc_min
        _write_current_config(config)


def _write_and_verify_dhw_target_temp(entity_id, target_value, retry_timeout_seconds, detail=None):
    """Schreibt target_value auf die Warmwasser-Solltemperatur-Entitaet (number.set_value oder
    climate.set_temperature, je nach Domain) und prueft per Live-Status, ob sie ihn wirklich
    uebernommen hat - mit Retry alle DHW_TARGET_TEMP_RETRY_DELAY_SECONDS, bis zu
    retry_timeout_seconds. True bei Erfolg, False wenn nach Ablauf der Frist immer noch keine
    Uebereinstimmung besteht (oder die Entitaet weder number- noch climate-Domain hat).
    detail (optional, dict): bekommt bei False unter "reason" einen Klartext, WARUM es nicht
    geklappt hat (letzte Fehlermeldung von Home Assistant bzw. letzter gelesener Zustand) - bisher
    stand das nur im Add-on-Log, nicht in der Nutzer-Fehlermeldung."""
    domain = entity_id.split(".")[0]
    if domain == "number":
        service, data_key = "set_value", "value"
    elif domain == "climate":
        service, data_key = "set_temperature", "temperature"
    else:
        print(f"[Shyft] Warmwasser-Solltemperatur: '{entity_id}' ist weder number- noch climate-Entity.")
        if detail is not None:
            detail["reason"] = f"'{entity_id}' ist weder eine number- noch eine climate-Entität"
        return False
    deadline = time.time() + retry_timeout_seconds
    attempt = 0
    last_error = None
    last_state = None
    state_log = _TestStateLog(f"Zustand von {entity_id}", target_value)
    while True:
        attempt += 1
        test_log(f"Schreibe {target_value} auf {entity_id} (Versuch {attempt}) …")
        try:
            homeassistant_adapter.call_service(domain, service, {"entity_id": entity_id, data_key: target_value})
            last_error = None
        except Exception as e:
            test_log(f"Home Assistant meldet beim Schreiben einen Fehler: {e}", "error")
            last_error = str(e)
            print(f"[Shyft] Warmwasser-Solltemperatur: {domain}.{service} auf '{entity_id}' fehlgeschlagen (Versuch {attempt}):", repr(e))
        try:
            current_state = homeassistant_adapter.load_entity_state(entity_id)
            last_state = current_state.state
            state_log(current_state.state)
            if abs(float(current_state.state) - float(target_value)) < 1e-6:
                test_log(f"{entity_id} hat den Wert {target_value} übernommen.", "ok")
                return True
        except Exception as e:
            print(f"[Shyft] Warmwasser-Solltemperatur: Status von '{entity_id}' nicht lesbar (Versuch {attempt}):", repr(e))
        if time.time() >= deadline:
            if detail is not None:
                detail["reason"] = _dhw_write_failure_reason(entity_id, last_error, last_state)
            test_log(f"Wert nicht übernommen: {_dhw_write_failure_reason(entity_id, last_error, last_state)}", "error")
            return False
        test_sleep(DHW_TARGET_TEMP_RETRY_DELAY_SECONDS)


def _dhw_write_failure_reason(entity_id, last_error, last_state):
    "Klartext fuer die Nutzer-Fehlermeldung, warum die Warmwasser-Solltemperatur nicht uebernommen wurde (Prioritaet: nicht verfuegbar > Fehler von Home Assistant > Entitaet steht unveraendert)."
    if last_state in BATTERY_UNAVAILABLE_STATES:
        return f"Die Entität {entity_id} ist in Home Assistant nicht verfügbar ({last_state}) - bitte die Verbindung der Integration zur Wärmepumpe prüfen"
    if last_error:
        return f"Home Assistant meldet beim Schreiben auf {entity_id}: {last_error}"
    if last_state is not None:
        return f"Die Entität {entity_id} hat den Wert nicht übernommen und steht weiterhin auf {last_state}"
    return f"Der Zustand von {entity_id} war nicht lesbar"


def _start_dhw_target_temp_boost(action, config):
    """Setzt die Warmwasser-Solltemperatur-Entitaet (falls zugeordnet) auf den Target Value der
    Aktion und merkt sich deren vorherigen Live-Wert auf der Aktion selbst fuer die Rueckstellung
    beim Beenden (siehe _end_dhw_target_temp_restore). Kein-Op (kein Fehler), wenn keine Entitaet
    zugeordnet ist oder die Aktion keinen Target Value hat - raised nur, wenn eine Entitaet
    zugeordnet ist, das Schreiben/Verifizieren aber tatsaechlich fehlschlaegt."""
    entity_id = _dhw_target_temp_entity(config)
    if not entity_id:
        return
    target_value = action.get("Target Value")
    if target_value is None:
        return
    # Die Waermepumpen-Solltemperatur-Entitaet nimmt nur ganze Grad an (z.B. step=1) - der vom
    # Optimierer berechnete Target Value ist aber ein Fliesskommawert (z.B. 45.87 °C). Ungerundet
    # lehnt die Entitaet den Schreibversuch ab, was nach Ablauf der Verifikations-Frist als
    # Fehlschlag gemeldet wurde (Nutzer-Feedback).
    target_value = round(target_value)
    previous_value = _read_mapped_numeric(config, DHW_TARGET_TEMP_SENSOR_FIELD)
    detail = {}
    if not _write_and_verify_dhw_target_temp(entity_id, target_value, DHW_TARGET_TEMP_RETRY_TIMEOUT_SECONDS, detail):
        raise Exception(f"Solltemperatur konnte nicht auf {target_value} °C gesetzt werden ({detail.get('reason', 'Ursache unbekannt')})")
    action["_dhwTargetTempRestoreValue"] = previous_value


def _end_dhw_target_temp_restore(action, config):
    """Gegenstueck zu _start_dhw_target_temp_boost - setzt die Solltemperatur-Entitaet zurueck.
    Bevorzugt hw_soc_min (die gepflegte, aus der Historie abgeleitete Untergrenze - siehe
    compute_hw_soc_min): das ist der eigentlich gewuenschte Ruhewert, unabhaengig davon, ob der beim
    Start dieser SPEZIELLEN Aktion gemerkte Live-Wert selbst schon (durch eine vorherige, fehlge-
    schlagene Rueckstellung) verfaelscht war - genau das verhindert ein schleichendes Hochschaukeln
    ueber mehrere Zyklen hinweg. Faellt nur auf den Start-Snapshot (_dhwTargetTempRestoreValue)
    zurueck, wenn hw_soc_min noch nicht verfuegbar ist (z.B. direkt nach der Ersteinrichtung, bevor
    genug Historie vorliegt). Kein-Op, wenn keine Entitaet zugeordnet ist oder beides fehlt."""
    entity_id = _dhw_target_temp_entity(config)
    if not entity_id:
        return
    hw_soc_min = config.get("hwSocMinC")
    restore_value = hw_soc_min if hw_soc_min is not None else action.get("_dhwTargetTempRestoreValue")
    if restore_value is None:
        return
    restore_value = round(restore_value)  # siehe Rundungs-Kommentar in _start_dhw_target_temp_boost
    detail = {}
    if not _write_and_verify_dhw_target_temp(entity_id, restore_value, DHW_TARGET_TEMP_RETRY_TIMEOUT_SECONDS, detail):
        raise Exception(f"Solltemperatur konnte nicht auf {restore_value} °C zurückgesetzt werden ({detail.get('reason', 'Ursache unbekannt')})")


# ============================================================================
# Heizstab (Kachel "Heizstab", siehe heating_rod_active in sync_service.py): ersetzt die Waermepumpe bei der Warmwasserbereitung.
# Eine "Warmwasser"-Aktion schaltet statt der Waermepumpen-Aktivierung die in der Kachel hinterlegte An-/Aus-Entitaet ein
# (Annahme vorerst: der Heizstab laeuft dann mit voller Leistung, keine Modulation) und beim Ende der Aktion wieder aus.
# ============================================================================
HEATING_ROD_SWITCH_SENSOR_FIELD = "heating_rod_switch"
HEATING_ROD_RETRY_DELAY_SECONDS = 10
HEATING_ROD_RETRY_TIMEOUT_SECONDS = 60
HEATING_ROD_TEST_TIMEOUT_SECONDS = 20
HEATING_ROD_TEST_STATUS_TIMEOUT_SECONDS = 60
HEATING_ROD_TEST_STATUS_POLL_SECONDS = 3


def _heating_rod_entity(config):
    return (config.get("sensorMappings", {}) or {}).get(HEATING_ROD_SWITCH_SENSOR_FIELD, "") or ""


HEATING_ROD_VALUE_DOMAINS = ("number", "input_number")


def _heating_rod_value_for_entity(entity_id, config):
    """Zielwert fuer "Heizstab an" bei einer Value-Entitaet (z.B. askoheat "Leistungsvorgabe"): die max. Leistung des Heizstabs
    in der Einheit der Entitaet (kW -> kW, W bzw. ohne Einheit -> W). None, wenn keine Leistung hinterlegt ist."""
    kw = heating_rod_power_kw(config)
    if not kw:
        return None
    try:
        unit = str(homeassistant_adapter.load_entity_state(entity_id).unit or "").strip().lower()
    except Exception:
        unit = ""
    value = kw if unit == "kw" else kw * 1000.0
    return round(value, 3)


def _set_heating_rod_value_and_verify(entity_id, on, config, retry_timeout_seconds, detail=None):
    "Wie _set_heating_rod_and_verify, aber fuer eine number-/input_number-Entitaet: an = max. Leistung des Heizstabs, aus = 0."
    target = _heating_rod_value_for_entity(entity_id, config) if on else 0
    if target is None:
        if detail is not None:
            detail["reason"] = "Keine „Heizstab, max. Leistung“ hinterlegt - sie wird als Wert an die Entität übergeben"
        test_log(detail["reason"] if detail is not None else "Keine max. Leistung hinterlegt", "error")
        return False
    domain = entity_id.split(".")[0]
    deadline = time.time() + retry_timeout_seconds
    attempt = 0
    last_error = None
    last_state = None
    state_log = _TestStateLog(f"Zustand von {entity_id}", target)
    while True:
        attempt += 1
        test_log(f"Schreibe {target} auf {entity_id} (Versuch {attempt}) …")
        try:
            homeassistant_adapter.call_service(domain, "set_value", {"entity_id": entity_id, "value": target})
            last_error = None
        except Exception as e:
            test_log(f"Home Assistant meldet beim Schreiben einen Fehler: {e}", "error")
            last_error = str(e)
            print(f"[Shyft] Heizstab: {domain}.set_value auf '{entity_id}' fehlgeschlagen (Versuch {attempt}):", repr(e))
        try:
            last_state = homeassistant_adapter.load_entity_state(entity_id).state
            state_log(last_state)
            if abs(float(last_state) - float(target)) < 1e-6:
                test_log(f"{entity_id} hat den Wert {target} übernommen.", "ok")
                return True
        except Exception as e:
            print(f"[Shyft] Heizstab: Status von '{entity_id}' nicht lesbar (Versuch {attempt}):", repr(e))
        if time.time() >= deadline:
            reason = _dhw_write_failure_reason(entity_id, last_error, last_state)
            if detail is not None:
                detail["reason"] = reason
            test_log(f"Wert nicht übernommen: {reason}", "error")
            return False
        test_sleep(HEATING_ROD_RETRY_DELAY_SECONDS)


def _set_heating_rod_and_verify(entity_id, on, retry_timeout_seconds, detail=None, config=None):
    """Schaltet die Heizstab-Entitaet an/aus (homeassistant.turn_on/turn_off, funktioniert fuer switch/input_boolean/...)
    und prueft per Live-Status, ob sie den Zustand uebernommen hat - Retry alle HEATING_ROD_RETRY_DELAY_SECONDS bis
    retry_timeout_seconds. Ist die Entitaet eine number-/input_number-Entitaet (Value-Sensor, z.B. askoheat "Leistungsvorgabe"),
    wird stattdessen die max. Leistung (an) bzw. 0 (aus) geschrieben. True bei Erfolg; sonst False und detail['reason'] mit einem Klartext."""
    if entity_id.split(".")[0] in HEATING_ROD_VALUE_DOMAINS:
        return _set_heating_rod_value_and_verify(entity_id, on, config if config is not None else _read_current_config(),
                                                 retry_timeout_seconds, detail)
    service = "turn_on" if on else "turn_off"
    expected = "on" if on else "off"
    word = "eingeschaltet" if on else "ausgeschaltet"
    deadline = time.time() + retry_timeout_seconds
    attempt = 0
    last_error = None
    last_state = None
    state_log = _TestStateLog(f"Zustand von {entity_id}", expected)
    while True:
        attempt += 1
        test_log(f"Schalte {entity_id} {'ein' if on else 'aus'} (Versuch {attempt}) …")
        try:
            homeassistant_adapter.call_service("homeassistant", service, {"entity_id": entity_id})
            last_error = None
        except Exception as e:
            test_log(f"Home Assistant meldet beim Schalten einen Fehler: {e}", "error")
            last_error = str(e)
            print(f"[Shyft] Heizstab: homeassistant.{service} auf '{entity_id}' fehlgeschlagen (Versuch {attempt}):", repr(e))
        try:
            last_state = homeassistant_adapter.load_entity_state(entity_id).state
            state_log(last_state)
            if str(last_state).lower() == expected:
                test_log(f"{entity_id} ist {word}.", "ok")
                return True
        except Exception as e:
            print(f"[Shyft] Heizstab: Status von '{entity_id}' nicht lesbar (Versuch {attempt}):", repr(e))
        if time.time() >= deadline:
            if last_state in BATTERY_UNAVAILABLE_STATES:
                reason = f"Die Entität {entity_id} ist in Home Assistant nicht verfügbar ({last_state})"
            elif last_error:
                reason = f"Home Assistant meldet beim Schalten von {entity_id}: {last_error}"
            elif last_state is not None:
                reason = f"Die Entität {entity_id} steht weiterhin auf {last_state}"
            else:
                reason = f"Der Zustand von {entity_id} war nicht lesbar"
            if detail is not None:
                detail["reason"] = reason
            test_log(f"Zustand nicht übernommen: {reason}", "error")
            return False
        test_sleep(HEATING_ROD_RETRY_DELAY_SECONDS)


def execute_heating_rod(on, config, retry_timeout_seconds=HEATING_ROD_RETRY_TIMEOUT_SECONDS):
    "Schaltet den Heizstab fuer eine echte 'Warmwasser'-Aktion (Start = ein, Ende = aus); wirft eine Exception mit Klartext bei einem Fehlschlag."
    entity_id = _heating_rod_entity(config)
    if not entity_id:
        raise Exception("Keine Entität zum Ein-/Ausschalten des Heizstabs zugeordnet")
    detail = {}
    if not _set_heating_rod_and_verify(entity_id, on, retry_timeout_seconds, detail, config):
        raise Exception(f"Der Heizstab konnte nicht {'eingeschaltet' if on else 'ausgeschaltet'} werden ({detail.get('reason', 'Ursache unbekannt')})")


DHW_ACTIVATION_TEST_POLL_INTERVAL_SECONDS = 5
# Cloud-Integrationen wie ViCare pollen nur alle paar Minuten - nach dem Aktivieren-Button stand
# "Einmalige Ladung" erst ~2 min spaeter auf An, laenger als die frueheren 90s. Deshalb laengeres
# Fenster UND alle DHW_ACTIVATION_TEST_REFRESH_INTERVAL_SECONDS ein homeassistant.update_entity auf
# den Status-Sensor, damit die Integration aktiv nachfragt statt auf ihren naechsten Poll zu warten.
DHW_ACTIVATION_TEST_POLL_TIMEOUT_SECONDS = 180
DHW_ACTIVATION_TEST_REFRESH_INTERVAL_SECONDS = 30


# --- Aktions-Bereitschaft (vollstaendig eingerichtet + zuletzt erfolgreich getestet) -----------
# Hier oben, weil die /actions/**/test-Handler weiter unten @_records_action_test als Decorator
# nutzen (wird zur Modul-Ladezeit ausgewertet). Die Funktions-Ruempfe referenzieren spaeter
# definierte Namen (resolve_control_variant, ACTION_NAME_TO_CONTROL_KEY, ...) - das ist ok, sie
# laufen erst zur Aufrufzeit.
BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS = {
    "battery_charge_shift_pv_surplus": "battery_charge_limit_current_pv_surplus",
    "battery_discharge_shift": "battery_discharge_limit_current",
    "battery_grid_charge": "battery_charge_limit_current",
}


def _migrate_battery_pv_surplus_charge_limit():
    """Self-Heal/Einmal-Migration: battery_charge_limit_current_pv_surplus ist ein NEUER, von
    battery_charge_limit_current (Netzladen) unabhaengiger sensorMappings-Schluessel (Nutzer-Vorgabe:
    manche Wechselrichter trennen die Ladeleistungsbegrenzung fuer Netzladen und PV-Ueberschuss-
    Verschiebung - vorher musste es dieselbe Entitaet sein). Bestehende Installationen, die bisher
    eine Entitaet fuer beide genutzt haben, sollen dadurch nicht ploetzlich als "nicht vollstaendig
    eingerichtet" gelten - einmalig (der neue Schluessel fehlt dann noch komplett im gespeicherten
    sensorMappings-Dict, anders als ein bewusst leer gelassenes/geleertes Feld) auf den Netzladen-Wert
    vorbelegen. Setzt der Nutzer die beiden Entitaeten danach bewusst unterschiedlich, bleibt das so."""
    config = _read_current_config()
    sensor_mappings = config.get("sensorMappings", {}) or {}
    if "battery_charge_limit_current_pv_surplus" in sensor_mappings:
        return
    netzladen_entity = sensor_mappings.get("battery_charge_limit_current")
    if not netzladen_entity:
        return
    sensor_mappings["battery_charge_limit_current_pv_surplus"] = netzladen_entity
    config["sensorMappings"] = sensor_mappings
    _write_current_config(config)
    print("[Shyft] PV-Ueberschuss-Ladeleistungslimit einmalig von Netzladen-Entitaet uebernommen:", netzladen_entity)


def _action_ready_key(action_name, config=None):
    "Schluessel eines Aktionstyps in config['actionTestPassed'] / _action_type_config_state - oder None, wenn der Typ nicht gegated wird. Mit aktivem Heizstab wird aus 'Warmwasser' der eigene Schluessel 'heating_rod' (eigener Test, eigenes Ergebnis - Waermepumpe und Heizstab behalten ihr Testergebnis beim saisonalen Wechsel)."
    if action_name in ACTION_NAME_TO_CONTROL_KEY:
        return ACTION_NAME_TO_CONTROL_KEY[action_name]  # heating_target_temp, consumer_on_off
    key = ACTION_NAME_TO_ACTOR_KEY.get(action_name)     # car_charge_start, hot_water, battery_*
    if key == "hot_water" and config is not None and heating_rod_active(config):
        return "heating_rod"
    return key if key not in ("pv_feed_in_limit", "consumption_limit_14a") else None


def _branch_stage_complete(stage, branch_keys):
    "Stufe mit Zweigen vollstaendig? Jeder Zweig braucht einen Befehl (aelteres Format: der eine Befehl der Stufe) - Gegenstueck zu isBranchStageComplete in app.js."
    stage = stage or {}
    if "branches" in stage:
        return all(((stage["branches"] or {}).get(key) or {}).get("service") for key in branch_keys)
    return bool(stage.get("service"))


def _action_type_config_state(config, ready_key):
    """Die fuer diesen Aktionstyp ausfuehrungsrelevante Konfig-Teilmenge (portiert aus
    isSectionComplete in www/app.js). {'flags': {..bools..}, 'fp': {..alles inkl. Varianten..}} -
    'flags' entscheidet 'vollstaendig eingerichtet?', 'fp' geht in den Test-Fingerprint (ein
    Varianten-/Recipe-Wechsel invalidiert damit ein zuvor gesetztes actionTestPassed)."""
    im = config.get("integrationMappings", {}) or {}
    sm = config.get("sensorMappings", {}) or {}
    am = config.get("actorMappings", {}) or {}
    cv = config.get("controlVariant", {}) or {}
    if ready_key == "car_charge_start":
        recipe = config.get("carChargeRecipe", {}) or {}
        amp = recipe.get("amperage", {}) or {}
        if recipe.get("type") == "ha_automation":
            recipe_ok = bool(recipe.get("haAutomationEntityId"))
        else:
            recipe_ok = bool(recipe.get("type") == "three_stage" and _branch_stage_complete(recipe.get("phaseCount"), ("1", "3"))
                             and amp.get("service") and (amp.get("amountFields") or [])
                             and _branch_stage_complete(recipe.get("control"), ("start", "stop")))
        return {"flags": {"auto": bool(im.get("auto")), "wallbox": bool(im.get("wallbox")), "recipe": recipe_ok},
                "fp": {"auto": bool(im.get("auto")), "wallbox": bool(im.get("wallbox")),
                       "recipe": recipe_ok, "recipeType": recipe.get("type")}}
    if ready_key == "heating_rod":
        switch_entity = sm.get(HEATING_ROD_SWITCH_SENSOR_FIELD) or ""
        return {"flags": {"heizstab": bool(im.get("heizstab")), "switchEntity": bool(switch_entity)},
                "fp": {"heizstab": bool(im.get("heizstab")), "switchEntity": switch_entity}}
    if ready_key == "hot_water":
        recipe = config.get("hotWaterRecipe", {}) or {}
        recipe_ok = bool(recipe.get("haAutomationEntityId")) if recipe.get("type") == "ha_automation" else (
            bool(recipe.get("service")) and recipe.get("service") not in HOT_WATER_FORBIDDEN_SERVICES)
        entity_ok = bool(_dhw_target_temp_entity(config))
        return {"flags": {"waermepumpe": bool(im.get("waermepumpe")), "recipe": recipe_ok, "dhwTargetEntity": entity_ok},
                "fp": {"waermepumpe": bool(im.get("waermepumpe")), "recipe": recipe_ok,
                       "recipeType": recipe.get("type"), "dhwTargetEntity": entity_ok}}
    if ready_key == "heating_target_temp":
        variant = resolve_control_variant("heating_target_temp", config)
        entity_ok = bool(am.get("heating_target_temp")) if variant == "ha_automation" else bool(sm.get("heatpump_heating_target_temp_normal"))
        return {"flags": {"entity": entity_ok}, "fp": {"variant": variant, "entity": entity_ok}}
    if ready_key == "consumer_on_off":
        variant = resolve_control_variant("consumer_on_off", config)
        consumer_entity_ids = _sonstiger_verbraucher_entity_ids(config)
        entity_ok = (bool(am.get("consumer_on")) and bool(am.get("consumer_off"))) if variant == "ha_automation" else bool(consumer_entity_ids)
        # Die Entity-Liste geht in den Fingerprint: kommt ein Verbraucher hinzu, muss neu getestet werden.
        return {"flags": {"entity": entity_ok}, "fp": {"variant": variant, "entity": entity_ok,
                                                       "entities": sorted(consumer_entity_ids) if variant != "ha_automation" else []}}
    if ready_key in BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS:
        variant = cv.get(ready_key, "ha_automation")
        entity_ok = bool(am.get(ready_key)) if variant == "ha_automation" else bool(sm.get(BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS[ready_key]))
        return {"flags": {"entity": entity_ok}, "fp": {"variant": variant, "entity": entity_ok}}
    if ready_key == "battery_action_stop":
        variant = _battery_control_variant(config, ready_key)
        # Direkt: setzt die Entitaeten der drei Batterie-Aktionen zurueck - ohne deren Einrichtung gibt es nichts zu testen (wie in
        # isBatteryDirectActionConfigured in app.js; per Toggle deaktivierte Aktionen zaehlen nicht als Voraussetzung).
        enabled = config.get("actionTypeEnabled", {}) or {}

        def _other_configured(key):
            if enabled.get(key, True) is False:
                return True
            if _battery_control_variant(config, key) == "ha_automation":
                return bool(am.get(key))
            return bool(sm.get(BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS[key]))

        if variant == "ha_automation":
            entity_ok = bool(am.get(ready_key))
        else:
            entity_ok = all(_other_configured(key) for key in BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS)
        return {"flags": {"entity": entity_ok},
                "fp": {"variant": variant, "entity": entity_ok, "mode": config.get("batteryModeSelfConsumptionValue") or ""}}
    return {"flags": {}, "fp": {}}


def _action_type_fingerprint(config, ready_key):
    return json.dumps(_action_type_config_state(config, ready_key)["fp"], sort_keys=True, ensure_ascii=False)


def _action_type_ready(config, action_name):
    """(ok, reason) - ok=True nur, wenn der Aktionstyp vollstaendig eingerichtet UND zuletzt
    erfolgreich getestet ist (config['actionTestPassed'][key] == aktueller Fingerprint). Nicht
    gegatete Typen (ready_key None) gelten immer als ok."""
    ready_key = _action_ready_key(action_name, config)
    if not ready_key:
        return True, ""
    if not all(_action_type_config_state(config, ready_key)["flags"].values()):
        return False, f"„{action_name}“ ist noch nicht vollständig eingerichtet – bitte in der Konfiguration prüfen."
    if config.get("actionTestPassed", {}).get(ready_key) != _action_type_fingerprint(config, ready_key):
        return False, f"„{action_name}“ wurde noch nicht erfolgreich getestet – bitte in der Konfiguration testen."
    return True, ""


def _record_action_test_result(ready_key, ok):
    """Nach einem /actions/**/test-Aufruf: setzt bzw. loescht config['actionTestPassed'][ready_key]
    (Bereitschafts-Gating) und fuehrt parallel config['actionTestFailed'][ready_key] mit dem
    Fingerprint des fehlgeschlagenen Tests - Grundlage fuer das Fehler-"!" an der Geraetekachel in
    der Navigation (siehe _action_not_ready_warnings). Ein spaeterer Konfig-Wechsel invalidiert den
    Eintrag automatisch ueber den Fingerprint-Vergleich, ein erfolgreicher Test loescht ihn."""
    if not ready_key:
        return
    try:
        cfg = _read_current_config()
        passed = cfg.setdefault("actionTestPassed", {})
        failed = cfg.setdefault("actionTestFailed", {})
        config_changed_since_last_pass = False
        if ok:
            new_fingerprint = _action_type_fingerprint(cfg, ready_key)
            config_changed_since_last_pass = passed.get(ready_key) != new_fingerprint
            passed[ready_key] = new_fingerprint
            failed.pop(ready_key, None)
        else:
            passed.pop(ready_key, None)
            failed[ready_key] = _action_type_fingerprint(cfg, ready_key)
        # Zeitpunkt + Ergebnis des letzten Tests (Anzeige "Erfolgreich getestet am ..." neben dem Testen-Button, siehe
        # /actions/test-results); der Fingerprint haelt die Anzeige nur so lange gueltig, wie sich die Steuerung nicht aendert.
        cfg.setdefault("actionTestTimes", {})[ready_key] = {
            "at": _local_now().isoformat(timespec="seconds"), "ok": bool(ok), "fp": _action_type_fingerprint(cfg, ready_key)}
        _write_current_config(cfg)
        if ok:
            _clear_not_ready_problem(ready_key)
            # Erstes erfolgreich getestetes steuerbares Geraet beendet den Demomodus (Konto anlegen).
            # Im Hintergrund, damit die Testantwort nicht auf Bubble wartet.
            # Gemeldet wird nach jedem bestandenen Test; was dieses Add-on schon gemeldet hat, filtert report_community_suggestions
            # anhand der Liste der gemeldeten Zuordnungen heraus (nicht an der Konfigurationsaenderung seit dem letzten Test festgemacht:
            # ein schon frueher bestandener Test haette sonst nie gemeldet).
            threading.Thread(target=_create_account_after_test, args=(ready_key, True), daemon=True).start()
    except Exception as e:
        print("[Shyft] actionTestPassed konnte nicht aktualisiert werden:", repr(e))


def _create_account_after_test(ready_key, report_suggestions=False):
    try:
        maybe_create_real_account(ready_key)
    except Exception as e:
        print("[Shyft] Automatische Konto-Erstellung fehlgeschlagen:", repr(e))
    if report_suggestions:
        # Erst nach der Konto-Erstellung: der Upload braucht den Zugangstoken (im Demomodus ohne Token entfaellt er).
        report_community_suggestions(ready_key)


def _section_fully_tested(config, section_key):
    "True, wenn alle vollstaendig eingerichteten Aktionstypen dieser Geraetekachel ihren Test mit der aktuellen Konfiguration bestanden haben."
    passed = config.get("actionTestPassed", {}) or {}
    keys = [key for key, (_, section) in _READY_KEY_TO_LABEL_SECTION.items() if section == section_key]
    configured = [key for key in keys if all(_action_type_config_state(config, key)["flags"].values())]
    return bool(configured) and all(passed.get(key) == _action_type_fingerprint(config, key) for key in configured)


def report_community_suggestions(ready_key):
    """Meldet die Konfiguration eines gerade erfolgreich getesteten Aktionstyps anonym an shyft-power
    (siehe community_suggestions.py): die fuer die Aktion noetigen Entitaeten/Rezepte, und mit dem letzten bestandenen
    Test der Kachel zusaetzlich deren uebrige Sensoren. Best effort - Fehler werden nur geloggt, nie gemeldet."""
    try:
        if is_demo_mode() or not extract_shyft_user_id(shyft_adapter.bubble_token):
            return
        label_section = _READY_KEY_TO_LABEL_SECTION.get(ready_key)
        if not label_section:
            return
        section_key = label_section[1]
        config = _read_current_config()
        entry_ids = (config.get("integrationMappings") or {}).get(section_key) or []
        if not _is_real_device(entry_ids):
            return
        data = homeassistant_adapter.get_integrations_and_entities()
        domain = next((i.get("domain") for i in data["integrations"] if i["id"] == entry_ids[0]), "")
        if not domain:
            return
        remaining = section_key if _section_fully_tested(config, section_key) else None
        items = community_suggestions.build_report_items(
            config, ready_key, data.get("entityInfo") or {}, include_remaining_sensors_for=remaining,
            allowed_entity_ids=set((data.get("entityMap") or {}).get(entry_ids[0], [])))
        reported = _load_community_reported()
        sent = 0
        for slot, steps_json in items:
            if reported.get(f"{domain}|{slot}") == steps_json:
                continue   # schon gemeldet (von einem frueheren Test oder dem Sensor-Job unten)
            shyft_adapter.report_suggestion(slot, domain, steps_json)
            reported[f"{domain}|{slot}"] = steps_json
            _save_community_reported(reported)
            sent += 1
        print(f"[Shyft] {sent} neue(r) Community-Vorschlag/-Vorschlaege fuer {domain} gemeldet ({ready_key}, {len(items) - sent} schon gemeldet).")
    except Exception as e:
        print("[Shyft] Community-Vorschlaege konnten nicht gemeldet werden:", repr(e))


# Bereits gemeldete Zuordnungen ("<domain>|<slot>" -> steps_json): jede Zuordnung geht je Add-on nur einmal (bzw. nach einer Aenderung erneut)
# an shyft-power, sonst zaehlte ein einzelner Nutzer den Zaehler "used" bei jedem Lauf hoch.
COMMUNITY_REPORTED_PATH = "/data/community_reported.json"


def _load_community_reported():
    try:
        with open(COMMUNITY_REPORTED_PATH, "r") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_community_reported(reported):
    try:
        with open(COMMUNITY_REPORTED_PATH, "w") as f:
            json.dump(reported, f)
    except Exception as e:
        print("[Shyft] Gemeldete Community-Vorschlaege konnten nicht gespeichert werden:", repr(e))


def report_plausible_sensor_suggestions():
    """Meldet Sensor-Zuordnungen, die gerade einen plausiblen Wert liefern (siehe community_suggestions.plausible_sensor_value), anonym an
    shyft-power - gedacht fuer Kacheln ohne Aktionstest (Wechselrichter, Netzsensor, ...), deren Zuordnungen sonst nie gemeldet wuerden.
    Je Zuordnung nur einmal (siehe COMMUNITY_REPORTED_PATH). Best effort - Fehler werden nur geloggt."""
    try:
        if is_demo_mode() or not extract_shyft_user_id(shyft_adapter.bubble_token):
            return
        config = _read_current_config()
        mappings = config.get("integrationMappings") or {}
        sections = [key for key in community_suggestions.SECTION_SENSOR_PREFIXES if _is_real_device(mappings.get(key) or [])]
        if not sections:
            return
        data = homeassistant_adapter.get_integrations_and_entities()
        info = data.get("entityInfo") or {}
        states = {}
        for state in homeassistant_adapter.get_from_homeassistant("/api/states", timeout=30) or []:
            states[state.get("entity_id")] = {"state": state.get("state"), "unit": (state.get("attributes") or {}).get("unit_of_measurement")}
        reported = _load_community_reported()
        sent = 0
        for section_key in sections:
            entry_id = mappings[section_key][0]
            domain = next((i.get("domain") for i in data["integrations"] if i["id"] == entry_id), "")
            if not domain:
                continue
            allowed = set((data.get("entityMap") or {}).get(entry_id, []))
            for slot, steps_json in community_suggestions.build_sensor_items(config, section_key, info, allowed, states):
                key = f"{domain}|{slot}"
                if reported.get(key) == steps_json:
                    continue
                shyft_adapter.report_suggestion(slot, domain, steps_json)
                reported[key] = steps_json
                _save_community_reported(reported)
                sent += 1
        if sent:
            print(f"[Shyft] {sent} Sensor-Zuordnung(en) mit plausiblem Wert als Community-Vorschlag gemeldet.")
    except Exception as e:
        print("[Shyft] Sensor-Vorschlaege konnten nicht gemeldet werden:", repr(e))


@app.route("/suggestions/<section_key>", methods=["GET"])
def readCommunitySuggestions(section_key):
    """Community-Vorschlaege fuer die in der Kachel section_key gewaehlte Integration, gefiltert auf Entitaeten, die der Nutzer hat:
    {slot: [{value, used}, ...]} (je Slot die haeufigsten drei). Query ?entry=<config_entry_id> waehlt die Integration (sonst die gespeicherte).
    Fehler/keine Treffer -> {} (Vorschlaege sind nie noetig)."""
    try:
        data = homeassistant_adapter.get_integrations_and_entities()
        entry_id = request.args.get("entry") or next(iter((_read_current_config().get("integrationMappings") or {}).get(section_key) or []), "")
        domain = next((i.get("domain") for i in data["integrations"] if i["id"] == entry_id), "")
        if not domain or entry_id == DEMO_INTEGRATION_ID:
            return jsonify({})
        index = community_suggestions.build_ref_index(data.get("entityInfo") or {})
        devices = (data.get("deviceMap") or {}).get(entry_id) or []
        rows = community_suggestions.parse_rows(shyft_adapter.get_suggestions(domain))
        result = community_suggestions.resolve_suggestions(rows, index, device_id=devices[0]["id"] if devices else None)
        print(f"[Shyft] Community-Vorschlaege fuer {domain} ({section_key}): {len(rows)} Eintraege aus shyft-power, {len(result)} davon fuer diese Entitaeten passend.")
        return jsonify(result)
    except Exception as e:
        print("[Shyft] Community-Vorschlaege konnten nicht geladen werden:", repr(e))
        return jsonify({})


def _clear_not_ready_problem(ready_key):
    """Gibt eine durch den Bereitschafts-Gate ausgeloeste 'action_failed:<label>'-Problemmeldung
    (siehe handle_shyft_action_start: 'wurde noch nicht erfolgreich getestet') sofort frei, statt auf
    den naechsten - moeglicherweise erst in einer Stunde stattfindenden - Ausfuehrungsversuch zu
    warten. Der bestandene Test beweist bereits, dass die Steuerung jetzt funktioniert; ein echter
    Geraetefehler (ueber _note_action_outcome registriert) hat eine andere Problem-ID und bleibt
    davon unberuehrt."""
    label_section = _READY_KEY_TO_LABEL_SECTION.get(ready_key)
    if label_section:
        # Ein fehlgeschlagener Heizstab-Start wird unter dem Aktionsnamen "Warmwasser" gemeldet (siehe handle_shyft_action_start).
        problem_registry.clear(_action_problem_id(DHW_ACTION_NAME if ready_key == "heating_rod" else label_section[0]))


def _records_action_test(ready_key=None, record_success=True):
    """Decorator fuer die /actions/**/test-Handler: liest 'success' aus der JSON-Antwort und
    aktualisiert darueber config['actionTestPassed']. ready_key=None -> das (einzige) URL-Argument
    des Handlers ist der Schluessel (testAutoManagedControl/testBatteryDirectControl; Flask uebergibt
    Routen-Parameter als kwargs). record_success=False: nur Fehlschlaege werden festgehalten, ein Erfolg
    aendert nichts (fuer Hilfsschritte wie "Laden beenden", die einen zuvor fehlgeschlagenen Start-Test
    sonst faelschlich wieder als bestanden markieren wuerden)."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            resp = fn(*args, **kwargs)
            key = ready_key if ready_key is not None else (args[0] if args else next(iter(kwargs.values()), None))
            try:
                body = resp[0] if isinstance(resp, tuple) else resp
                payload = body.get_json(silent=True) or {}
                ok = bool(payload.get("success"))
                if payload.get("cancelled"):
                    return resp  # vom Nutzer abgebrochen: weder bestanden noch fehlgeschlagen - nichts festhalten
            except Exception:
                ok = False
            if ok and not record_success:
                return resp
            _record_action_test_result(key, ok)
            return resp
        return wrapper
    return deco


ACTION_FAILURE_LOG_FIRST_DELAY_SECONDS = 120
ACTION_FAILURE_LOG_REPEAT_INTERVAL_SECONDS = 15 * 60
_ATTEMPT_SUCCESS_WORDS = {"Starten": "Start", "Beenden": "Ende"}


def _begin_attempt(action, verb):
    "Beginn der Ausfuehrungsversuche fuer Start ('Starten') bzw. Ende ('Beenden') einer Aktion - Zeitanker fuer das verzoegerte Fehler-Log in _fail_action. Bleibt ueber Wiederholungen hinweg stehen, bis es klappt."
    if action.get("_attemptVerb") != verb:
        action["_attemptVerb"] = verb
        action["_attemptsSince"] = int(time.time() * 1000)
        action.pop("_lastErrorLogAt", None)


def _note_attempt_success(action, verb):
    "Erfolg: Zeitanker zuruecksetzen; stand wegen eines anhaltenden Fehlers schon ein Fehler-Eintrag im Log, folgt ein kurzer Abschluss ('Start jetzt gelungen.') - sonst bewusst kein Eintrag."
    logged = action.get("_lastErrorLogAt") is not None
    for key in ("_attemptsSince", "_attemptVerb", "_lastErrorLogAt"):
        action.pop(key, None)
    if logged:
        _append_action_log(action, f"{_ATTEMPT_SUCCESS_WORDS.get(verb, verb)} jetzt gelungen.")


def _fail_action(action, config, exec_status, msg, prev_exec, verb):
    """Markiert eine Aktion als fehlgeschlagen: Execution Status + Error Message setzen, Grund ans
    'Log' anhaengen (rendert aufklappbar wie beim PV-Ueberschussladen), persistieren. Benachrichtigt
    nur, wenn sich der Execution Status dadurch aendert (kein Spam bei Retry jedes Polls)."""
    action["Execution Status"] = exec_status
    action["Error Message"] = msg
    # Bleibt dauerhaft gesetzt, auch wenn ein spaeterer Versuch noch klappt (z.B. Beenden beim naechsten Poll):
    # die Anzeige zeigt die Aktion dann als "Fehler" (rot) statt als normal "beendet".
    action["Had Error"] = True
    # Zeitpunkt des ERSTEN Fehlers dieses Versuchs (bis zum naechsten Erfolg) - Grundlage der schnellen
    # Wiederholungen der Batterie-Aktionen (siehe retry_failed_battery_actions) und fuer das Unterdruecken
    # wiederholter Push-Benachrichtigungen/Log-Zeilen bei jedem weiteren Versuch.
    action.setdefault("Error First At", int(time.time() * 1000))
    # Log-Eintrag nur, wenn der Fehler nach ACTION_FAILURE_LOG_FIRST_DELAY_SECONDS (seit Beginn der Versuche, siehe
    # _begin_attempt) noch besteht: ein Start/Ende, das innerhalb dieser Zeit (auch durch Wiederholungen) gelingt,
    # hinterlaesst keinen Eintrag. Danach hoechstens alle ACTION_FAILURE_LOG_REPEAT_INTERVAL_SECONDS ein weiterer.
    now_ms = int(time.time() * 1000)
    since = action.setdefault("_attemptsSince", now_ms)
    last_log = action.get("_lastErrorLogAt")
    if last_log is None:
        due = now_ms - since >= ACTION_FAILURE_LOG_FIRST_DELAY_SECONDS * 1000
    else:
        due = now_ms - last_log >= ACTION_FAILURE_LOG_REPEAT_INTERVAL_SECONDS * 1000
    if due:
        reason = (msg or "unbekannt").strip().rstrip(".") + "."
        _append_action_log(action, f"Fehler beim {verb}. Grund: {reason}")
        action["_lastErrorLogAt"] = now_ms
    _update_computed_action(action)
    if prev_exec != exec_status:
        notify_action_event(config, action, f"Fehler beim {verb}", is_error=True)


@app.route("/actions/heating_rod/test", methods=["POST"])
@_records_action_test("heating_rod")
@_with_test_session
def testHeatingRod():
    """Test der Heizstab-Steuerung: schaltet die zugeordnete An-/Aus-Entitaet ein (wie eine echte 'Warmwasser'-Aktion), wartet
    darauf, dass "Heizstab aktiviert" auf An springt, und schaltet den Heizstab danach wieder aus (bzw. auf den Zustand
    vor dem Test). Erfolg nur, wenn Einschalten, Statuswechsel und Ausschalten geklappt haben."""
    config = _read_current_config()
    entity_id = _heating_rod_entity(config)
    if not entity_id:
        return jsonify({"success": False, "message": "Keine Entität zum Ein-/Ausschalten des Heizstabs zugeordnet"}), 400

    test_log(f"Heizstab-Schalter: {entity_id}")
    try:
        original_state = str(homeassistant_adapter.load_entity_state(entity_id).state).lower()
    except Exception as e:
        test_log(f"Der aktuelle Zustand ist nicht lesbar: {e}", "error")
        return jsonify({"success": False, "message": "Aktueller Zustand des Heizstab-Schalters nicht lesbar"}), 500
    test_log(f"Aktueller Zustand: {original_state}")

    cancelled = False
    switch_on_ok = False
    status_confirmed = False
    detail = {}
    status_entity_id = config.get("sensorMappings", {}).get("heatpump_dhw_on_off", "")
    try:
        test_log("Schritt 1/3: Heizstab einschalten …")
        switch_on_ok = _set_heating_rod_and_verify(entity_id, True, HEATING_ROD_TEST_TIMEOUT_SECONDS, detail, config)
        if switch_on_ok:
            if not status_entity_id:
                status_confirmed = True
                test_log("Kein Sensor „Heizstab aktiviert“ zugeordnet - der Statuswechsel wird nicht geprüft.", "warn")
            else:
                test_log(f"Schritt 2/3: Warte bis zu {HEATING_ROD_TEST_STATUS_TIMEOUT_SECONDS} s darauf, dass „Heizstab aktiviert“ ({status_entity_id}) auf An springt …", "wait")
                state_log = _TestStateLog("Heizstab aktiviert")
                deadline = time.time() + HEATING_ROD_TEST_STATUS_TIMEOUT_SECONDS
                while True:
                    status_state = _read_mapped_bool_on(config, "heatpump_dhw_on_off")
                    state_log({True: "An", False: "Aus"}.get(status_state, "unbekannt"))
                    if status_state is True:
                        status_confirmed = True
                        test_log("Der Heizstab ist aktiviert.", "ok")
                        break
                    if time.time() >= deadline:
                        test_log("„Heizstab aktiviert“ ist innerhalb der Frist nicht auf An gesprungen.", "error")
                        break
                    test_sleep(HEATING_ROD_TEST_STATUS_POLL_SECONDS)
    except _TestCancelled:
        cancelled = True
        test_log("Abbruch angefordert – schalte den Heizstab wieder aus …", "warn")

    revert_ok = True
    with _test_uninterruptible():
        try:
            was_on = original_state == "on" or (entity_id.split(".")[0] in HEATING_ROD_VALUE_DOMAINS and float(original_state) > 0)
        except ValueError:
            was_on = False
        if was_on:
            test_log("Schritt 3/3: Der Heizstab war vor dem Test an – lasse ihn an.")
        else:
            test_log("Schritt 3/3: Schalte den Heizstab wieder aus …")
            revert_ok = _set_heating_rod_and_verify(entity_id, False, HEATING_ROD_RETRY_TIMEOUT_SECONDS, config=config)
            if not revert_ok:
                test_log("Der Heizstab konnte nicht wieder ausgeschaltet werden – bitte in Home Assistant prüfen.", "error")

    if cancelled:
        return jsonify({"success": False, "cancelled": True,
                        "message": "Test abgebrochen" + ("" if revert_ok else " - Heizstab konnte nicht ausgeschaltet werden")})
    if switch_on_ok and status_confirmed and revert_ok:
        _note_action_outcome(DHW_ACTION_NAME, "getestet", None)
        return jsonify({"success": True})
    if not switch_on_ok:
        message = f"Heizstab konnte nicht eingeschaltet werden ({detail.get('reason', 'Ursache unbekannt')})"
    elif not status_confirmed:
        message = "\"Heizstab aktiviert\" ist nicht auf An gesprungen"
    else:
        message = "Heizstab konnte nach dem Test nicht ausgeschaltet werden"
    return jsonify({"success": False, "message": message}), 500


@app.route("/actions/hot_water_target_temp/test", methods=["POST"])
@_records_action_test("hot_water")
@_with_test_session
def testHotWaterTargetTemp():
    """Ein einziger Test fuer die komplette Warmwasserbereitung (ersetzt die frueher getrennten
    "Test: Warmwasserbereitung"/"Test: Solltemperatur"-Buttons): erhoeht den aktuell gelesenen
    Sollwert testweise um DHW_TARGET_TEMP_TEST_BOOST_C, loest dieselbe Aktivierung wie eine echte
    Aktion aus (execute_hot_water_activate) und prueft per Live-Status, ob "Warmwasser gerade
    erwärmt? An/Aus" (heatpump_dhw_on_off) daraufhin tatsaechlich auf An springt - bis zu
    DHW_ACTIVATION_TEST_POLL_TIMEOUT_SECONDS lang, mit periodischem update_entity. Setzt die Solltemperatur DANACH synchron auf den
    urspruenglichen Wert zurueck (kein spaeterer Hintergrund-Job mehr noetig, da der Testklick ohnehin
    schon auf das Umspringen wartet). Gilt nur als voller Erfolg, wenn Setzen, Aktivierung, das
    Umspringen auf An UND das Zuruecksetzen alle geklappt haben."""
    config = _read_current_config()
    entity_id = _dhw_target_temp_entity(config)
    if not entity_id:
        return jsonify({"success": False, "message": "Keine Entität für die Solltemperatur zugeordnet"}), 400

    test_log(f"Solltemperatur-Entität: {entity_id}")
    original_value = _read_mapped_numeric(config, DHW_TARGET_TEMP_SENSOR_FIELD)
    if original_value is None:
        test_log("Der aktuelle Sollwert ist nicht lesbar.", "error")
        return jsonify({"success": False, "message": "Aktueller Sollwert nicht lesbar"}), 500
    test_log(f"Aktueller Sollwert: {original_value} °C")

    boosted_value = original_value + DHW_TARGET_TEMP_TEST_BOOST_C
    cancelled = False
    activate_attempted = False
    activate_error = None
    heating_confirmed = False
    try:
        test_log(f"Schritt 1/3: Sollwert testweise auf {boosted_value} °C erhöhen …")
        write_detail = {}
        write_ok = _write_and_verify_dhw_target_temp(entity_id, boosted_value, DHW_TARGET_TEMP_TEST_TIMEOUT_SECONDS, write_detail)
        if not write_ok:
            return jsonify({"success": False, "message": f"Solltemperatur konnte nicht gesetzt/verifiziert werden ({write_detail.get('reason', 'Ursache unbekannt')})",
                             "originalValue": original_value, "boostedValue": boosted_value}), 500

        test_log("Schritt 2/3: Löse die Warmwasserbereitung aus …")
        activate_attempted = True
        try:
            execute_hot_water_activate()
            test_log("Warmwasserbereitung ausgelöst.", "ok")
        except Exception as e:
            activate_error = str(e)
            test_log(f"Auslösen fehlgeschlagen: {e}", "error")

        if activate_error is None:
            status_entity_id = config.get("sensorMappings", {}).get("heatpump_dhw_on_off", "")
            can_force_refresh = bool(status_entity_id) and not is_demo_sensor(config, "heatpump_dhw_on_off")
            test_log(f"Schritt 3/3: Warte bis zu {DHW_ACTIVATION_TEST_POLL_TIMEOUT_SECONDS} s darauf, dass „Warmwasser gerade erwärmt?“ ({status_entity_id or 'kein Sensor zugeordnet'}) auf An springt …", "wait")
            state_log = _TestStateLog("Warmwasser gerade erwärmt?")
            deadline = time.time() + DHW_ACTIVATION_TEST_POLL_TIMEOUT_SECONDS
            next_refresh = time.time() + DHW_ACTIVATION_TEST_REFRESH_INTERVAL_SECONDS
            while True:
                heating_state = _read_mapped_bool_on(config, "heatpump_dhw_on_off")
                state_log({True: "An", False: "Aus"}.get(heating_state, "unbekannt"))
                if heating_state is True:
                    heating_confirmed = True
                    test_log("Die Wärmepumpe erwärmt jetzt Warmwasser.", "ok")
                    break
                if time.time() >= deadline:
                    test_log("„Warmwasser gerade erwärmt?“ ist innerhalb der Frist nicht auf An gesprungen.", "error")
                    break
                if can_force_refresh and time.time() >= next_refresh:
                    next_refresh = time.time() + DHW_ACTIVATION_TEST_REFRESH_INTERVAL_SECONDS
                    test_log(f"Frage den Status bei der Integration aktiv an (update_entity {status_entity_id}) …")
                    try:
                        homeassistant_adapter.call_service("homeassistant", "update_entity", {"entity_id": status_entity_id})
                    except Exception as e:
                        print(f"[Shyft] update_entity für {status_entity_id} fehlgeschlagen: {e}")
                        test_log(f"update_entity fehlgeschlagen: {e}", "warn")
                test_sleep(DHW_ACTIVATION_TEST_POLL_INTERVAL_SECONDS)
    except _TestCancelled:
        cancelled = True
        test_log("Abbruch angefordert – setze die Solltemperatur auf den ursprünglichen Wert zurück …", "warn")

    with _test_uninterruptible():
        test_log(f"Setze die Solltemperatur zurück auf {original_value} °C …")
        revert_ok = _write_and_verify_dhw_target_temp(entity_id, original_value, DHW_TARGET_TEMP_RETRY_TIMEOUT_SECONDS)
        if revert_ok:
            test_log("Solltemperatur zurückgesetzt.", "ok")
        else:
            test_log("Die Solltemperatur konnte nicht zurückgesetzt werden – bitte in der Wärmepumpen-App prüfen.", "error")

    activated = activate_attempted and activate_error is None
    if cancelled:
        message = "Test abgebrochen" + ("" if revert_ok else " - Solltemperatur konnte nicht zurückgesetzt werden")
        return jsonify({"success": False, "cancelled": True, "message": message, "activated": activated,
                        "originalValue": original_value, "boostedValue": boosted_value})

    if activate_error is None and heating_confirmed and revert_ok:
        _note_action_outcome(DHW_ACTION_NAME, "getestet", None)
        return jsonify({"success": True, "activated": True, "originalValue": original_value, "boostedValue": boosted_value})

    if activate_error is not None:
        message = f"Warmwasserbereitung fehlgeschlagen: {activate_error}"
    elif not heating_confirmed:
        message = "\"Warmwasser gerade erwärmt?\" ist nicht auf An gesprungen"
    else:
        message = "Solltemperatur konnte nach dem Test nicht zurückgesetzt werden"
    if not revert_ok and (activate_error is not None or not heating_confirmed):
        message += " - Solltemperatur konnte außerdem nicht zurückgesetzt werden"
    # activated: die Aktivierung wurde ausgeloest (auch wenn der Status nicht rechtzeitig umsprang) -
    # das Frontend weist dann darauf hin, dass der Test die Warmwasserbereitung nicht wieder beendet.
    return jsonify({"success": False, "message": message, "activated": activated,
                    "originalValue": original_value, "boostedValue": boosted_value}), 500


def extract_select_options(field_info):
    """Reads the fixed choices out of a service field's selector, if it has a 'select' selector -
    the same schema Home Assistant's own Developer Tools -> Actions editor uses to render a
    dropdown instead of a free-text box. Options can be given as bare strings or {value, label}
    dicts; if the integration provides no inline label (translation_key-based selectors don't),
    we fall back to a humanized version of the value so there's still something readable to show.
    """
    options = ((field_info.get("selector") or {}).get("select") or {}).get("options") or []
    result = []
    for option in options:
        if isinstance(option, dict):
            value = option.get("value")
            label = option.get("label") or str(value).replace("_", " ").strip().capitalize()
        else:
            value = option
            label = str(option).replace("_", " ").strip().capitalize()
        result.append({"value": value, "label": label})
    return result


@app.route("/services", methods=["GET"])
def readServices():
    "Flat list of all Home Assistant services with their declared fields (incl. selector-based dropdown options where available) - used to build the 'Auto laden' Befehl-Auswahl (see buildCarChargeControl in app.js)"
    try:
        services_response = homeassistant_adapter.get_from_homeassistant("/api/services")
    except Exception as e:
        print("Failed to load services:", repr(e))
        return jsonify([])

    result = []
    for domain_entry in services_response:
        domain = domain_entry.get("domain")
        for service_name, service_info in (domain_entry.get("services") or {}).items():
            fields = []
            for field_name, field_info in (service_info.get("fields") or {}).items():
                # a "device" selector (or the common device_id naming, for integrations whose
                # schema doesn't declare one) means this field wants a device registry id - that
                # can be auto-filled from the already-selected Wallbox integration's own device(s)
                # instead of asking the user to type an id they have no way to look up themselves
                is_device_field = bool((field_info.get("selector") or {}).get("device")) or field_name == "device_id"
                # a "number" selector has no fixed choices to pick from. Its declared
                # unit_of_measurement (if any) is what lets the "Amperezahl setzen" stage tell
                # apart the field that actually means "current" from an unrelated one a service
                # might also have (e.g. Easee's set_charger_dynamic_limit also has a time_to_live,
                # in minutes, not amps) - see amountUnit/amountFields in app.js.
                number_selector = (field_info.get("selector") or {}).get("number") or {}
                is_number_field = bool(number_selector)
                # Sonderfall number.set_value: HA deklariert dessen "value"-Feld nur als generischen
                # "text"-Selektor (kein fixes min/max/step in der Dienstbeschreibung moeglich, das
                # haengt ja von der jeweiligen Zahlen-Entitaet ab) - obwohl es genau das Zahlenfeld
                # ist, das die "Amperezahl setzen"-Stufe automatisch befuellen soll (siehe Tooltip in
                # buildBranchedStageFields/app.js: "meist eine number-Entitaet ... mit set_value").
                # Ohne diesen Sonderfall bliebe das Feld sichtbar UND unbefuellt - fuer die meisten
                # Nutzer, da dies der von uns selbst empfohlene Standardweg ist.
                if domain == "number" and service_name == "set_value" and field_name == "value":
                    is_number_field = True
                fields.append({
                    "name": field_name,
                    "label": field_info.get("name") or field_name,
                    "options": extract_select_options(field_info),
                    "isDevice": is_device_field,
                    "isNumber": is_number_field,
                    "unit": number_selector.get("unit_of_measurement", ""),
                })

            # Generic Home Assistant services (e.g. number.set_value) declare their entity as a
            # "target" selector rather than a "field" - it never shows up in the loop above, so
            # without this a service like that would offer no way at all to pick which entity to
            # act on. Synthesize the same "entity_id" field custom integrations often declare
            # explicitly, unless the service already has one.
            if service_info.get("target", {}).get("entity") and not any(f["name"] == "entity_id" for f in fields):
                fields.insert(0, {
                    "name": "entity_id",
                    "label": "Entity",
                    "options": [],
                    "isDevice": False,
                    "isNumber": False,
                    "isEntity": True,
                })
            result.append({
                "service": f"{domain}.{service_name}",
                "label": service_info.get("name") or f"{domain}.{service_name}",
                "fields": fields,
            })
    result.sort(key=lambda s: s["service"])
    return jsonify(result)


@app.route("/entity-select-options", methods=["GET"])
def readEntitySelectOptions():
    "Optionen einer select-Entitaet (Attribut 'options') - fuer das Dropdown 'Option' bei select.select_option in der Auto-laden-Konfiguration (siehe wireSelectEntityOptions in app.js). Leere Liste bei Fehler/keiner Select-Entitaet."
    entity_id = (request.args.get("entity_id") or "").strip()
    if not re.match(r"^select\.[a-z0-9_]+$", entity_id):
        return jsonify([])
    try:
        state = homeassistant_adapter.get_from_homeassistant(f"/api/states/{entity_id}")
        options = (state.get("attributes") or {}).get("options") or []
        return jsonify([str(option) for option in options])
    except Exception as e:
        print(f"[Shyft] Optionen von {entity_id} nicht lesbar:", repr(e))
        return jsonify([])


# Der Lade-Test prueft nach dem Start-Befehl, ob die Wallbox wirklich laedt: der Befehl kann von Home Assistant
# fehlerfrei angenommen und trotzdem von Wallbox/Integration ignoriert werden (Auto nicht eingesteckt/ladebereit,
# Freigabe ausstehend, Lastmanagement ...) - Nutzer-Meldung: Ampere geaendert, Laden nicht gestartet, Test trotzdem
# als erfolgreich angezeigt. Grundlage ist der zugeordnete Sensor "Wallbox: Ladestrom" (wallbox_current_charging_power).
CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS = 60
CAR_CHARGE_TEST_VERIFY_INTERVAL_SECONDS = 5
CAR_CHARGE_TEST_MIN_CHARGING_KW = 0.3


def _verify_car_charging_started(config):
    """Wartet bis CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS darauf, dass die Wallbox-Ladeleistung ueber
    CAR_CHARGE_TEST_MIN_CHARGING_KW steigt. Rueckgabe (status, letzter kW-Wert): 'charging' (laedt), 'not_charging'
    (Sensor lesbar, aber keine Ladeleistung) oder 'unverifiable' (kein Sensor zugeordnet bzw. nie lesbar - dann
    bleibt es bei der bisherigen Bewertung ohne Pruefung)."""
    if not (config.get("sensorMappings") or {}).get("wallbox_current_charging_power"):
        test_log("Kein Sensor „Wallbox: Ladestrom“ zugeordnet – ob die Wallbox lädt, kann nicht geprüft werden.", "warn")
        return "unverifiable", None
    test_log(f"Prüfe bis zu {CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS} s, ob die Wallbox wirklich lädt (Ladeleistung ≥ {CAR_CHARGE_TEST_MIN_CHARGING_KW} kW) …", "wait")
    state_log = _TestStateLog("Wallbox-Ladeleistung")
    deadline = time.time() + CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS
    last_kw = None
    while True:
        kw = _read_mapped_numeric(config, "wallbox_current_charging_power")
        if kw is not None:
            last_kw = kw
            state_log(f"{kw} kW")
            if kw >= CAR_CHARGE_TEST_MIN_CHARGING_KW:
                test_log(f"Die Wallbox lädt mit {kw} kW.", "ok")
                return "charging", kw
        else:
            state_log("nicht lesbar")
        if time.time() >= deadline:
            break
        test_sleep(CAR_CHARGE_TEST_VERIFY_INTERVAL_SECONDS)
    test_log("Die Wallbox lädt nicht." if last_kw is not None else "Die Ladeleistung war nie lesbar.", "error")
    return ("not_charging" if last_kw is not None else "unverifiable"), last_kw


# Nach dem Stopp-Befehl pruefen wir umgekehrt, ob die Ladeleistung wirklich faellt: ein Befehl kann fehlerfrei angenommen und von der
# Wallbox trotzdem ignoriert werden (z.B. go-e: "frc"-Wert "Neutral" statt "Nicht laden" laesst die Wallbox einfach weiterladen).
CAR_CHARGE_TEST_STOPPED_BELOW_KW = 0.5


def _verify_car_charging_stopped(config):
    """Wartet bis CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS darauf, dass die Wallbox-Ladeleistung unter CAR_CHARGE_TEST_STOPPED_BELOW_KW faellt.
    Rueckgabe (status, letzter kW-Wert): 'stopped', 'still_charging' (Sensor lesbar, Leistung bleibt hoch) oder 'unverifiable'
    (kein Sensor zugeordnet bzw. nie lesbar - dann bleibt es bei der Bewertung ohne Pruefung)."""
    if not (config.get("sensorMappings") or {}).get("wallbox_current_charging_power"):
        test_log("Kein Sensor „Wallbox: Ladestrom“ zugeordnet – ob das Laden beendet wurde, kann nicht geprüft werden.", "warn")
        return "unverifiable", None
    test_log(f"Prüfe bis zu {CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS} s, ob das Laden wirklich beendet wurde (Ladeleistung < {CAR_CHARGE_TEST_STOPPED_BELOW_KW} kW) …", "wait")
    state_log = _TestStateLog("Wallbox-Ladeleistung")
    deadline = time.time() + CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS
    last_kw = None
    while True:
        kw = _read_mapped_numeric(config, "wallbox_current_charging_power")
        if kw is not None:
            last_kw = kw
            state_log(f"{kw} kW")
            if kw < CAR_CHARGE_TEST_STOPPED_BELOW_KW:
                test_log(f"Das Laden wurde beendet (Ladeleistung {kw} kW).", "ok")
                return "stopped", kw
        else:
            state_log("nicht lesbar")
        if time.time() >= deadline:
            break
        test_sleep(CAR_CHARGE_TEST_VERIFY_INTERVAL_SECONDS)
    if last_kw is None:
        test_log("Die Ladeleistung war nie lesbar.", "error")
        return "unverifiable", None
    test_log(f"Die Wallbox lädt weiter (Ladeleistung {last_kw} kW).", "error")
    return "still_charging", last_kw


def _car_charge_stop_verification_response(config):
    """Antwort des Stopp-Tests nach gesendetem Stopp-Befehl: Erfolg nur, wenn die Ladeleistung nachweislich faellt (oder nicht pruefbar ist).
    Ein Abbruch durch den Nutzer waehrend der Pruefung zaehlt nicht als Fehler (verified=False)."""
    try:
        status, kw = _verify_car_charging_stopped(config)
    except _TestCancelled:
        test_log("Prüfung abgebrochen – bitte in der Wallbox-App kontrollieren, ob das Laden beendet ist.", "warn")
        return jsonify({"success": True, "verified": False})
    if status == "still_charging":
        kw_text = f"{kw:.1f}".replace(".", ",")
        return jsonify({"success": False, "commandsSent": True, "verified": False,
                        "message": (f"Home Assistant hat den Stopp-Befehl angenommen, die Wallbox lädt aber weiter (Ladeleistung {kw_text} kW "
                                    f"nach {CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS} s). Bitte das Laden in der Wallbox-App beenden und den Befehl "
                                    f"„Ladevorgang beenden“ prüfen (bei manchen Wallboxen heißt der Wert „Neutral“ nicht „Nicht laden“).")}), 500
    body = {"success": True, "verified": status == "stopped"}
    if kw is not None:
        body["chargingKw"] = kw
    return jsonify(body)


def _car_charge_verification_response(config, extra=None):
    """Antwort des Start-Tests nach abgesendeten Befehlen: Erfolg nur, wenn die Wallbox nachweislich laedt (oder nicht
    pruefbar ist). 'commandsSent' sagt dem Frontend, dass in jedem Fall noch "Laden beenden" folgen muss."""
    status, kw = _verify_car_charging_started(config)
    if status == "not_charging":
        kw_text = f"{kw:.1f}".replace(".", ",")
        return jsonify({"success": False, "commandsSent": True, "verified": False,
                        "message": (f"Home Assistant hat die Befehle angenommen, die Wallbox lädt aber nicht (Ladeleistung {kw_text} kW "
                                    f"nach {CAR_CHARGE_TEST_VERIFY_TIMEOUT_SECONDS} s). Ist das Auto eingesteckt und ladebereit "
                                    f"(keine Freigabe/RFID ausstehend)?")}), 500
    body = {"success": True, "verified": status == "charging"}
    if kw is not None:
        body["chargingKw"] = kw
    body.update(extra or {})
    return jsonify(body)


@app.route("/actions/car_charge_start/test", methods=["POST"])
@_records_action_test("car_charge_start")
@_with_test_session
def testCarChargeStart():
    try:
        return _test_car_charge_start()
    except _TestCancelled:
        test_log("Test abgebrochen – das Laden wird anschließend beendet.", "warn")
        # commandsSent: es koennen schon Befehle raus sein - das Frontend schickt dann in jedem Fall noch "Laden beenden".
        return jsonify({"success": False, "cancelled": True, "commandsSent": True, "message": "Test abgebrochen"})


def _test_car_charge_start():
    "Runs the exact same kW -> Phasen/Ampere pipeline as a real shyft-power action (see execute_car_charge_start), so this test is a faithful dry run rather than a simplified stand-in."
    config = _read_current_config()
    recipe = config.get("carChargeRecipe", {})
    recipe_type = recipe.get("type")
    if recipe_type not in ("three_stage", "ha_automation"):
        test_log("Keine Variante ausgewählt.", "error")
        return jsonify({"success": False, "message": "Keine Variante ausgewählt"}), 400

    body = request.get_json(force=True, silent=True) or {}
    target_kw = body.get("targetKw")
    test_log(f"Ziel-Ladeleistung: {str(target_kw).replace('.', ',')} kW")

    if recipe_type == "ha_automation":
        try:
            test_log(f"Löse die Automation {recipe.get('haAutomationEntityId')} aus (Phase: start) …")
            trigger_ha_automation_recipe(recipe, "start", target_kw)
            test_log("Automation ausgelöst – was sie danach tut, kann Shyft nur über die Ladeleistung prüfen.", "ok")
        except Exception as e:
            test_log(f"Auslösen fehlgeschlagen: {e}", "error")
            log_error_to_shyft("car_charge_start_test", classify_error(str(e)), str(e))
            return jsonify({"success": False, "message": str(e)}), 500
        return _car_charge_verification_response(config)

    try:
        if needs_stop_before_phase_change(target_kw):
            test_log("Die Wallbox lädt evtl. mit einer anderen Phasenzahl – beende zuerst das Laden …")
            call_recipe_stage(recipe.get("control", {}), branch_key="stop")
            _test_pause(CHARGING_STAGE_DELAY_SECONDS, "die Wallbox soll den Stopp verarbeiten")

        phase_count, amps = compute_charging_phases_and_amps(target_kw)
        test_log(f"Berechnet: {phase_count} Phase(n), {amps} A")
        test_log("Schritt 1/3: Phasenanzahl setzen …")
        call_recipe_stage(recipe.get("phaseCount", {}), branch_key=str(phase_count))
        _test_pause(CHARGING_STAGE_DELAY_SECONDS, "die Wallbox soll den Phasenwechsel verarbeiten")

        amperage_stage = recipe.get("amperage", {})
        amount_fields = amperage_stage.get("amountFields") or []
        if not amount_fields:
            raise Exception("Kein Feld für die Amperezahl konfiguriert")
        test_log("Schritt 2/3: Stromstärke setzen …")
        call_recipe_stage(amperage_stage, extra_data={f: amps for f in amount_fields})
        _test_pause(CHARGING_STAGE_DELAY_SECONDS, "die Wallbox soll die Stromstärke verarbeiten")

        test_log("Schritt 3/3: Laden starten …")
        call_recipe_stage(recipe.get("control", {}), branch_key="start")
        return _car_charge_verification_response(config, {"phaseCount": phase_count, "amps": amps})
    except RecipeCallError as e:
        log_error_to_shyft("car_charge_start_test", "service_call_failed", str(e), service_called=e.service, data_sent=e.data)
        return jsonify({"success": False, "message": str(e)}), 500
    except Exception as e:
        test_log(f"Fehler: {e}", "error")
        log_error_to_shyft("car_charge_start_test", classify_error(str(e)), str(e))
        return jsonify({"success": False, "message": str(e)}), 500


@app.route("/actions/car_charge_stop/test", methods=["POST"])
@_records_action_test("car_charge_start", record_success=False)
@_with_test_session
def testCarChargeStop():
    config = _read_current_config()
    recipe = config.get("carChargeRecipe", {})
    test_log("Beende das Laden …")
    try:
        if recipe.get("type") == "ha_automation":
            trigger_ha_automation_recipe(recipe, "stop", None)
            test_log("Automation (Phase: stop) ausgelöst.", "ok")
        else:
            call_recipe_stage(recipe.get("control", {}), branch_key="stop")
            test_log("Stopp-Befehl gesendet.", "ok")
    except RecipeCallError as e:
        log_error_to_shyft("car_charge_stop_test", "service_call_failed", str(e), service_called=e.service, data_sent=e.data)
        return jsonify({"success": False, "message": str(e)}), 500
    except Exception as e:
        test_log(f"Fehler: {e}", "error")
        log_error_to_shyft("car_charge_stop_test", classify_error(str(e)), str(e))
        return jsonify({"success": False, "message": str(e)}), 500
    # Der Befehl wurde angenommen - jetzt pruefen, ob die Wallbox wirklich aufgehoert hat zu laden
    return _car_charge_stop_verification_response(config)


_ENTITY_ID_IN_DISPLAY_LABEL = re.compile(r"\(([a-z0-9_]+\.[a-z0-9_]+),")
_VALID_ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


def _entity_id_from_display_value(value):
    """Entity-ID aus dem Text eines Eingabefelds. Das Frontend zeigt "Anzeigename (entity_id, Wert Einheit)"
    (siehe /sensorids) bzw. aelter "entity_id (Wert Einheit)" / "entity_id: Wert Einheit". Eine entity_id
    enthaelt weder ":" noch Leerzeichen - beim aelteren Format reicht daher der Text bis dahin. Im neuen Format
    steht sie in der Klammer (der Anzeigename davor kann Leerzeichen enthalten und darf nie als entity_id
    genommen werden - sonst wuerde aus "E3 Vitocal 16 ..." ein Mapping "E3")."""
    match = _ENTITY_ID_IN_DISPLAY_LABEL.search(value)
    if match:
        return match.group(1)
    return re.split(r"[:\s]", value, maxsplit=1)[0]


def _keep_valid_entity_ids(incoming, existing, keys=("sensorMappings", "actorMappings")):
    """Sicherheitsnetz: liefert das Frontend fuer ein Mapping einen Wert, der keine entity_id sein kann
    (kein "domain.objekt"), der bisher gespeicherte Wert aber eine gueltige war, bleibt der alte Wert stehen -
    statt ein funktionierendes Mapping still zu ueberschreiben. Leere Werte (Nutzer hat das Feld geleert) und
    Listen (Mehrfachauswahl) sind ausgenommen."""
    for key in keys:
        new_map, old_map = incoming.get(key), existing.get(key) or {}
        if not isinstance(new_map, dict):
            continue
        for inner_key, new_value in list(new_map.items()):
            old_value = old_map.get(inner_key)
            if new_value in (STATIC_SENSOR_ON, STATIC_SENSOR_OFF):
                continue  # feste An/Aus-Auswahl (siehe static_sensor_state), keine entity_id
            if inner_key in STATIC_NUMBER_SENSOR_KEYS and is_static_number_value(new_value):
                continue  # feste Zahl statt Entitaet (siehe static_sensor_number)
            if (isinstance(new_value, str) and new_value and not _VALID_ENTITY_ID.match(new_value)
                    and isinstance(old_value, str) and _VALID_ENTITY_ID.match(old_value)):
                print(f"[Shyft] Mapping '{key}.{inner_key}': ungueltiger Wert {new_value!r} ignoriert, behalte {old_value!r}.")
                new_map[inner_key] = old_value


@app.route("/config", methods=["PUT"])
def writeConfig():
    with _CONFIG_PUT_LOCK:
        return _write_config_locked()


def _write_config_locked():
    content = request.get_data(as_text=True)
    incoming = json.loads(content)

    # iterate over key/value pairs. integrationMappings holds lists (multi-select), the rest hold plain strings.
    for key, value in incoming.items():
        if not isinstance(value, dict):
            continue
        for inner_key, inner_value in value.items():
            if isinstance(inner_value, str):
                value[inner_key] = _entity_id_from_display_value(inner_value)

    # merge onto the existing config instead of replacing it outright, so backend-managed
    # fields the frontend doesn't know about (startedShyftActionIds, endedShyftActionIds) survive
    data = _read_current_config()
    config_before_put = json.loads(json.dumps(data))
    _keep_valid_entity_ids(incoming, data)
    old_action_type_enabled = data.get("actionTypeEnabled", {})
    old_wallbox_mapping = data.get("wallboxConnectionStatusMapping", {})
    old_health_entity_ids = {
        key: data.get("sensorMappings", {}).get(key, "")
        for key in HEALTH_MONITORED_SENSOR_KEYS
    }
    old_field_entity_ids = {
        key: set(power_sensors.field_entity_ids(data.get("sensorMappings"), key)) for key in power_sensors.MULTI_POWER_KEYS
    }
    old_battery_sensors = (
        data.get("sensorMappings", {}).get("battery_state_of_charge"),
        data.get("sensorMappings", {}).get("photovoltaic_powerflow_battery"),
    )
    old_pv_sensor = data.get("sensorMappings", {}).get("photovoltaic_powerflow_pv", "")
    data.update(incoming)
    # Heizstab aktiv -> die Waermepumpe ist deaktiviert; ein Demo-Geraet daran liesse sich dann nicht mehr loeschen, also gleich entfernen.
    if heating_rod_active(data) and (data.get("integrationMappings") or {}).get("waermepumpe") == [DEMO_INTEGRATION_ID]:
        data["integrationMappings"]["waermepumpe"] = []

    script_sync_errors = {}
    for control_key, control in AUTO_MANAGED_CONTROLS.items():
        if control["type"] != "number":
            continue
        # automationOnly controls (see AUTOMATION_ONLY_CONTROL_KEYS) have no sensor_field/script to
        # sync - their actorMappings entry holds the user's HA-automation entity id instead, set
        # directly by the frontend, and must NOT be overwritten with the (empty) script_entity_id here.
        if control_key in AUTOMATION_ONLY_CONTROL_KEYS:
            continue
        entity_id = data.get("sensorMappings", {}).get(control["sensor_field"], "")
        try:
            previous_entity_id = config_before_put.get("sensorMappings", {}).get(control["sensor_field"], "")
            script_entity_id = sync_number_script(control_key, entity_id, previous_entity_id=previous_entity_id)
            if "actorMappings" in data:
                data["actorMappings"][control["actor_key"]] = script_entity_id
        except Exception as e:
            print(f"Failed to sync {control_key} script:", repr(e))
            script_sync_errors[control_key] = str(e)

    if "actionTypeEnabled" in incoming:
        try:
            apply_action_type_toggle_changes(old_action_type_enabled, data.get("actionTypeEnabled", {}), data)
        except Exception as e:
            print("[Shyft] Sofort-Abgleich nach Toggle-Aenderung fehlgeschlagen:", repr(e))

    _write_current_config(data)

    if data != config_before_put and not is_demo_mode():
        schedule_optimization_after_config_change()

    # Ein neu zugeordneter/entfernter Sensor macht ein evtl. noch offenes "sensor_unavailable"- bzw.
    # "sensor_stale"-Problem fuer die alte Entity gegenstandslos - aktiv freigeben, statt auf ein
    # Timeout zu warten (das es bewusst nicht gibt, siehe problem_registry). Live beobachtet: nach
    # dem Tausch des Innenraumtemperatur-Sensors blieb die "hat sich seit X Stunden nicht
    # aktualisiert"-Meldung fuer den ALTEN Sensor stehen, weil nur sensor_unavailable freigegeben
    # wurde, nicht sensor_stale (beide sind ebenso wie hier pro Entity-ID registriert).
    for key, old_entity_id in old_health_entity_ids.items():
        new_entity_id = data.get("sensorMappings", {}).get(key, "")
        if old_entity_id and old_entity_id != new_entity_id:
            problem_registry.clear(f"sensor_unavailable:{old_entity_id}")
            problem_registry.clear(f"sensor_stale:{old_entity_id}")

    for key, old_ids in old_field_entity_ids.items():
        for removed in old_ids - set(power_sensors.field_entity_ids(data.get("sensorMappings"), key)):
            problem_registry.clear(f"sensor_unavailable:{removed}")
            problem_registry.clear(f"sensor_stale:{removed}")

    new_wallbox_mapping = data.get("wallboxConnectionStatusMapping", {})
    if new_wallbox_mapping and new_wallbox_mapping != old_wallbox_mapping:
        try:
            backfill_car_presence_log()
        except Exception as e:
            print("[Shyft] Anwesenheits-Backfill fehlgeschlagen:", repr(e))

    # Erstmals ein PV-Leistungssensor zugeordnet -> m2-Aequivalent-Profil der PV-Prognose einmalig
    # aus 7 Tagen Historie kalibrieren (siehe pv_forecast / calibrate_pv_forecast).
    new_pv_sensor = data.get("sensorMappings", {}).get("photovoltaic_powerflow_pv", "")
    if new_pv_sensor and not old_pv_sensor:
        try:
            calibrate_pv_forecast(from_default=True)
        except Exception as e:
            print("[Shyft] Erstkalibrierung der PV-Prognose fehlgeschlagen:", repr(e))

    new_battery_sensors = (
        data.get("sensorMappings", {}).get("battery_state_of_charge"),
        data.get("sensorMappings", {}).get("photovoltaic_powerflow_battery"),
    )
    if new_battery_sensors != old_battery_sensors:
        # die Zuordnung hat sich geaendert - eine evtl. bereits erkannte Konvention galt fuer den
        # alten Sensor und ist jetzt nicht mehr belastbar, ausser bei einem manuellen Override
        data["batteryFlowSignConvention"] = None
        _write_current_config(data)
    if all(new_battery_sensors):
        try:
            maybe_detect_battery_flow_sign_convention()
        except Exception as e:
            print("[Shyft] Batterie-Vorzeichen-Erkennung fehlgeschlagen:", repr(e))

    # Speichern der Zuordnung kann das Problem beheben (oder ausloesen) - nicht bis zum naechsten stuendlichen
    # Sync warten. Im Hintergrund, die Neubewertung liest alle Sensoren aus Home Assistant.
    threading.Thread(target=refresh_input_csv_health, daemon=True).start()

    response_data = dict(data)
    response_data["scriptSyncErrors"] = script_sync_errors
    return jsonify(response_data)


@app.route("/actions/test-status", methods=["GET"])
def actionTestStatusOverview():
    """Je gegatetem Aktionstyp (siehe _READY_KEY_TO_LABEL_SECTION), ob der letzte Test in der
    aktuellen Konfiguration noch als erfolgreich gilt (config['actionTestPassed'][ready_key] ==
    aktueller Fingerprint) - Grundlage fuer den dauerhaften gruenen Haken bei den Testen-Zeilen der
    Konfigurationsseite. Bleibt bestehen, bis sich etwas an der Steuerung/Zuordnung dieses
    Aktionstyps aendert (der Fingerprint-Vergleich invalidiert das automatisch, siehe
    _action_type_fingerprint)."""
    config = _read_current_config()
    passed = config.get("actionTestPassed", {}) or {}
    return jsonify({
        ready_key: passed.get(ready_key) == _action_type_fingerprint(config, ready_key)
        for ready_key in _READY_KEY_TO_LABEL_SECTION
    })


@app.route("/actions/test-results", methods=["GET"])
def actionTestResultsOverview():
    """Je Aktionstyp das Ergebnis und der Zeitpunkt des letzten Tests ({ok, at, label}) - Grundlage fuer die Zeile
    "Erfolgreich getestet am ..." / "Test fehlgeschlagen (...)" neben den Testen-Buttons. Ein Eintrag gilt nur, solange sich
    die Steuerung/Zuordnung dieses Aktionstyps seit dem Test nicht geaendert hat (Fingerprint, siehe _action_type_fingerprint)."""
    config = _read_current_config()
    results = {}
    for ready_key, entry in (config.get("actionTestTimes", {}) or {}).items():
        try:
            if entry.get("fp") != _action_type_fingerprint(config, ready_key):
                continue
            tested_at = datetime.fromisoformat(entry["at"])
        except Exception:
            continue
        results[ready_key] = {"ok": bool(entry.get("ok")), "at": entry["at"], "label": tested_at.strftime("%d.%m.%Y, %H:%M Uhr")}
    return jsonify(results)


@app.route("/actions/<control_key>/status", methods=["GET"])
def statusAutoManagedControl(control_key):
    control = AUTO_MANAGED_CONTROLS.get(control_key)
    if not control:
        return jsonify({"error": "unbekannte Steuerung"}), 404

    config = _read_current_config()
    variant = resolve_control_variant(control_key, config)

    if variant == "ha_automation":
        # No sensor/entity to poll a value from - the addon only ever fires the user's
        # own automation, so "configured" just checks the automation field(s) are set.
        actor_mappings = config.get("actorMappings", {})
        if control["type"] == "number":
            configured = bool(actor_mappings.get(control_key))
        else:  # switch
            configured = bool(actor_mappings.get("consumer_on")) and bool(actor_mappings.get("consumer_off"))
        return jsonify({"configured": configured})

    entity_ids = _control_entity_ids(control, config)
    if not entity_ids:
        return jsonify({"configured": False})

    if control["type"] == "number":
        entity_id = entity_ids[0]
        script_entity_id = f"script.{control['script_id']}"
        script_state = homeassistant_adapter.get_from_homeassistant(f"/api/states/{script_entity_id}")
        if not isinstance(script_state, dict) or "state" not in script_state:
            return jsonify({
                "configured": True,
                "entity_id": entity_id,
                "value": None,
                "error": f"{script_entity_id} wurde noch nicht angelegt. Speichere die Entity erneut oder prüfe die Addon-Logs."
            })
        try:
            value = homeassistant_adapter.read_entity_numeric_value(entity_id)
            return jsonify({"configured": True, "entity_id": entity_id, "value": value})
        except Exception as e:
            return jsonify({"configured": True, "entity_id": entity_id, "value": None, "error": str(e)})
    else:  # switch - je zugeordneter Entity ein Eintrag (mehrere Verbraucher moeglich)
        entities = []
        for entity_id in entity_ids:
            try:
                state = homeassistant_adapter.get_from_homeassistant(f"/api/states/{entity_id}")
                if not isinstance(state, dict) or "state" not in state:
                    raise Exception(f"{entity_id} liefert keinen Status")
                entities.append({"entity_id": entity_id, "value": state["state"], "error": None})
            except Exception as e:
                entities.append({"entity_id": entity_id, "value": None, "error": str(e)})
        return jsonify({"configured": True, "entities": entities})


# "Heizung Soll-Temperatur" schreibt (anders als Batterie/Warmwasser) ueber ein HA-Skript statt
# direkt eine number/climate-Entitaet (siehe execute_auto_managed_action) - das Skript ist
# fire-and-forget und kann je nach Waermepumpen-Cloud-Anbindung (z.B. Viessmann/ViCare) deutlich
# laenger brauchen, bis der Zielwert tatsaechlich ankommt (Nutzer-Nachfrage: eine echte Aktion wurde
# vom Addon als erfolgreich geloggt, obwohl die Waermepumpe den Wert real erst ~18 Minuten spaeter
# uebernahm). Ein manueller Testklick kann nicht so lange warten - deshalb hier ein bewusst
# grosszuegiges, aber begrenztes Poll-Fenster statt der frueheren komplett unverifizierten
# fire-and-forget-Variante (die faelschlich immer "Erfolg" meldete), und IMMER ein Rueckstell-
# Versuch danach, egal ob die Erhoehung bestaetigt werden konnte.
HEATING_TARGET_TEMP_TEST_STEP_C = 1
HEATING_TARGET_TEMP_TEST_POLL_INTERVAL_SECONDS = 10
# Cloud-Waermepumpen (z.B. Viessmann) uebernehmen einen geschriebenen Wert erst beim naechsten
# Cloud-Abgleich in Home Assistant: gemessen ~90 s fuers Erhoehen, ~195 s fuers Zuruecksetzen.
HEATING_TARGET_TEMP_TEST_POLL_TIMEOUT_SECONDS = 300
HEATING_TARGET_TEMP_TEST_REVERT_TIMEOUT_SECONDS = 300


def _write_and_verify_auto_managed_number(control_key, entity_id, target_value, poll_timeout_seconds,
                                           poll_interval_seconds=HEATING_TARGET_TEMP_TEST_POLL_INTERVAL_SECONDS):
    """Ruft das fuer control_key hinterlegte HA-Skript mit target_value auf und prueft per Live-Status (Poll), ob der
    zugeordnete Sensor ihn wirklich uebernommen hat. Rueckgabe (status, detail): "confirmed" bei Erfolg innerhalb der
    Frist, "timeout" wenn der Wert nicht rechtzeitig uebernommen wurde, "call_failed" wenn schon der Skriptaufruf
    selbst fehlschlug (detail = Ursache aus dem HA-Log) - dann wurde nichts an das Geraet gesendet."""
    control = AUTO_MANAGED_CONTROLS[control_key]
    target_value = _round_target_for_device(control, target_value)
    test_log(f"Rufe script.{control['script_id']} mit Zielwert {target_value} auf …")
    try:
        homeassistant_adapter.call_service("script", control["script_id"], {"target_value": target_value})
    except Exception as e:
        print(f"[Shyft] '{control_key}': Skript-Aufruf fehlgeschlagen:", repr(e))
        reason = _script_failure_reason(control["script_id"], e)
        test_log(f"Skript-Aufruf fehlgeschlagen: {reason}", "error")
        return "call_failed", reason
    test_log(f"Skript aufgerufen. Warte bis zu {int(poll_timeout_seconds)} s darauf, dass {entity_id} den Wert {target_value} übernimmt "
             f"(Cloud-Wärmepumpen brauchen dafür oft 1–3 Minuten) …", "wait")
    state_log = _TestStateLog(f"Wert von {entity_id}", target_value)
    deadline = time.time() + poll_timeout_seconds
    while True:
        try:
            current = homeassistant_adapter.read_entity_numeric_value(entity_id)
            state_log(current)
            if current is not None and abs(current - target_value) < 1e-6:
                test_log(f"{entity_id} hat den Wert {target_value} übernommen.", "ok")
                return "confirmed", None
        except Exception as e:
            print(f"[Shyft] '{control_key}': Status von '{entity_id}' nicht lesbar:", repr(e))
            state_log("nicht lesbar")
        if time.time() >= deadline:
            test_log(f"Wert nicht innerhalb von {int(poll_timeout_seconds)} s übernommen.", "warn")
            return "timeout", None
        test_sleep(poll_interval_seconds)


# Der Heizungs-Test dauert wegen der Cloud-Latenz der Waermepumpe mehrere Minuten (Erhoehen + Bestaetigen +
# Zuruecksetzen + Bestaetigen). Als EINE HTTP-Anfrage brach das an Proxys mit Zeitlimit (Cloudflare-Tunnel ~100 s,
# Nabu Casa) ab: das Frontend zeigte "Fehler beim Testen", obwohl der Test im Hintergrund erfolgreich durchlief.
# Deshalb startet der POST den Test nur (Hintergrund-Thread) und das Frontend fragt den Fortschritt per GET ab.
_heating_test_lock = threading.Lock()
_heating_test_job = {"state": "idle", "progress": "", "result": None, "startedAt": None, "sessionId": None}


def _set_heating_test_progress(text):
    with _heating_test_lock:
        _heating_test_job["progress"] = text


def _run_heating_target_temp_test(control_key, entity_id, original_value, boosted_value):
    """Der eigentliche (langsame) Test: erhoeht den Sollwert um HEATING_TARGET_TEMP_TEST_STEP_C, wartet auf die
    Bestaetigung durch den zugeordneten Sensor und setzt DANACH immer den urspruenglichen Wert zurueck (auch nach einem
    Abbruch durch den Nutzer). Rueckgabe: (success, Ergebnis-dict fuers Frontend)."""
    test_log(f"Entität: {entity_id}, aktueller Wert: {original_value} °C")
    test_log(f"Schritt 1/2: Erhöhe den Sollwert testweise auf {boosted_value} °C …")
    _set_heating_test_progress(f"Erhöhung auf {boosted_value}°C gesendet, warte auf Bestätigung der Wärmepumpe …")
    cancelled = False
    try:
        boost_status, boost_detail = _write_and_verify_auto_managed_number(
            control_key, entity_id, boosted_value, HEATING_TARGET_TEMP_TEST_POLL_TIMEOUT_SECONDS)
    except _TestCancelled:
        cancelled = True
        boost_status, boost_detail = "cancelled", None
        test_log("Abbruch angefordert – der ursprüngliche Wert wird wiederhergestellt …", "warn")
    if boost_status == "call_failed":
        # Der Befehl kam gar nicht erst beim Geraet an - es gibt nichts zurueckzusetzen (und das Warten aufs
        # Bestaetigen bzw. der Rueckstell-Versuch waeren sinnlos).
        return False, {"success": False, "message": f"Die Wärmepumpe konnte nicht angesteuert werden: {boost_detail}. Es wurde nichts geändert.",
                       "originalValue": original_value, "boostedValue": boosted_value}
    confirmed = boost_status == "confirmed"
    test_log(f"Schritt 2/2: Setze den Sollwert zurück auf {original_value} °C …")
    _set_heating_test_progress(f"Zurücksetzen auf {original_value}°C, warte auf Bestätigung der Wärmepumpe …")
    with _test_uninterruptible():
        revert_status, revert_detail = _write_and_verify_auto_managed_number(
            control_key, entity_id, original_value, HEATING_TARGET_TEMP_TEST_REVERT_TIMEOUT_SECONDS)
    revert_ok = revert_status == "confirmed"

    if cancelled:
        message = "Test abgebrochen - " + (f"der Sollwert wurde wieder auf {original_value}°C gesetzt" if revert_ok
                                           else f"das Zurücksetzen auf {original_value}°C wurde nicht bestätigt, bitte in der Wärmepumpen-App prüfen")
        return False, {"success": False, "cancelled": True, "message": message, "originalValue": original_value, "boostedValue": boosted_value}

    if confirmed and revert_ok:
        return True, {"success": True, "originalValue": original_value, "boostedValue": boosted_value}

    if not confirmed:
        message = f"Erhöhung auf {boosted_value}°C nicht innerhalb von {HEATING_TARGET_TEMP_TEST_POLL_TIMEOUT_SECONDS}s bestätigt - die Wärmepumpe kann trotzdem noch verzögert reagieren"
    else:
        message = "Zurücksetzen auf den ursprünglichen Wert nicht bestätigt"
    if not revert_ok:
        if revert_status == "call_failed":
            message += f" - das Zurücksetzen auf {original_value}°C ist fehlgeschlagen ({revert_detail})"
        message += " - bitte in der Wärmepumpen-App prüfen, ob wieder der ursprüngliche Wert eingestellt ist"
    return False, {"success": False, "message": message, "originalValue": original_value, "boostedValue": boosted_value}


def _heating_test_worker(control_key, entity_id, original_value, boosted_value, session=None):
    try:
        with _test_session_bound(session):
            try:
                success, result = _run_heating_target_temp_test(control_key, entity_id, original_value, boosted_value)
            except Exception as e:
                print("[Shyft] Heizungs-Test fehlgeschlagen:", repr(e))
                test_log(f"Der Test ist unerwartet fehlgeschlagen: {e}", "error")
                success, result = False, {"success": False, "message": f"Der Test ist unerwartet fehlgeschlagen: {e}",
                                          "originalValue": original_value, "boostedValue": boosted_value}
            except _TestCancelled:
                success, result = False, {"success": False, "cancelled": True, "message": "Test abgebrochen"}
    finally:
        if session is not None:
            session.release()
    if not result.get("cancelled"):
        _record_action_test_result("heating_target_temp", success)
    with _heating_test_lock:
        _heating_test_job["result"] = result
        _heating_test_job["state"] = "done"


@app.route("/actions/heating_target_temp/test", methods=["POST"])
@_with_test_session
def testHeatingTargetTempBoost():
    """Startet den Test fuer 'Heizung Soll-Temperatur' im Hintergrund (Ablauf siehe _run_heating_target_temp_test) und
    antwortet sofort mit {"running": true}; den Fortschritt/das Ergebnis liefert /actions/heating_target_temp/test/status
    (die Einzelschritte zusaetzlich das Test-Popup ueber /actions/test-log).
    Vorab-Pruefungen (Variante, Entity, aktueller Wert) schlagen weiterhin direkt mit 4xx/5xx fehl."""
    control_key = "heating_target_temp"
    control = AUTO_MANAGED_CONTROLS[control_key]
    config = _read_current_config()
    if resolve_control_variant(control_key, config) != "direct":
        # Variante "Per Home-Assistant-Automation": die Automation wird mit der Standard-Temperatur ausgeloest
        # (was sie danach tut, kann Shyft nicht pruefen - wie bei den anderen Automations-Tests).
        automation_entity_id = (config.get("actorMappings", {}) or {}).get(control_key)
        if not automation_entity_id:
            test_log("Keine Automation ausgewählt.", "error")
            return jsonify({"success": False, "message": "Keine Automation ausgewählt"}), 400
        target = _heizung_default_temp(config)
        try:
            test_log(f"Löse die Automation {automation_entity_id} aus (Zielwert {target}) …")
            trigger_ha_automation(automation_entity_id, "start", target)
            test_log("Automation ausgelöst – was sie danach tut, kann Shyft nicht prüfen.", "ok")
            _clear_control_action_problems(control_key)
            _record_action_test_result(control_key, True)
            return jsonify({"success": True, "value": target, "confirmed": False})
        except Exception as e:
            test_log(f"Auslösen fehlgeschlagen: {e}", "error")
            log_error_to_shyft(f"{control_key}_test", classify_error(str(e)), str(e),
                                service_called="automation.trigger", data_sent={"target": target})
            _record_action_test_result(control_key, False)
            return jsonify({"success": False, "message": str(e)}), 500
    entity_id = config.get("sensorMappings", {}).get(control["sensor_field"], "")
    if not entity_id:
        test_log("Keine Entität zugeordnet.", "error")
        return jsonify({"success": False, "message": "Keine Entity zugeordnet"}), 400
    if entity_id.split(".")[0] not in ("number", "climate"):
        message = _not_writable_entity_message(entity_id)
        test_log(message, "error")
        _record_action_test_result(control_key, False)
        return jsonify({"success": False, "message": message}), 400

    original_value = _read_mapped_numeric(config, control["sensor_field"])
    if original_value is None:
        test_log("Der aktuelle Wert ist nicht lesbar.", "error")
        _record_action_test_result(control_key, False)
        return jsonify({"success": False, "message": "Aktueller Wert nicht lesbar"}), 500

    boosted_value = _round_target_for_device(AUTO_MANAGED_CONTROLS[control_key], original_value + HEATING_TARGET_TEMP_TEST_STEP_C)
    session = _current_test_session()
    with _heating_test_lock:
        if _heating_test_job["state"] == "running":
            return jsonify({"running": True, "progress": _heating_test_job["progress"], "sessionId": _heating_test_job.get("sessionId")}), 202
        _heating_test_job.update({"state": "running", "progress": "Test startet …", "result": None, "startedAt": time.time(),
                                  "sessionId": session.id if session is not None else None})
    if session is not None:
        session.hold()  # bleibt "busy", bis der Hintergrund-Thread fertig ist (siehe _heating_test_worker)
    threading.Thread(target=_heating_test_worker, args=(control_key, entity_id, original_value, boosted_value, session), daemon=True).start()
    return jsonify({"running": True}), 202


@app.route("/actions/heating_target_temp/test/status", methods=["GET"])
def statusHeatingTargetTempTest():
    "Fortschritt bzw. Ergebnis des im Hintergrund laufenden Heizungs-Tests: {state: idle|running|done, progress, result}."
    with _heating_test_lock:
        return jsonify({"state": _heating_test_job["state"], "progress": _heating_test_job["progress"], "sessionId": _heating_test_job.get("sessionId"),
                        "result": _heating_test_job["result"] if _heating_test_job["state"] == "done" else None})


def _test_watch_switch_states(entity_ids, expected, timeout_seconds=12, interval_seconds=3):
    "Beobachtet nach einem Schaltbefehl kurz, ob alle Entitaeten den erwarteten Zustand melden - nur fuers Protokoll im Test-Popup, das Testergebnis haengt nicht davon ab (Cloud-Geraete melden oft verzoegert)."
    deadline = time.time() + timeout_seconds
    loggers = {entity_id: _TestStateLog(f"Zustand von {entity_id}", expected) for entity_id in entity_ids}
    while True:
        pending = []
        for entity_id in entity_ids:
            try:
                state = homeassistant_adapter.load_entity_state(entity_id).state
            except Exception as e:
                state = f"nicht lesbar ({e})"
            loggers[entity_id](state)
            if state != expected:
                pending.append(entity_id)
        if not pending:
            test_log("Alle Entitäten haben den Zustand übernommen.", "ok")
            return
        if time.time() >= deadline:
            test_log(f"Noch nicht übernommen: {', '.join(pending)} – manche Geräte melden den Zustand verzögert; der Befehl wurde gesendet.", "warn")
            return
        test_sleep(interval_seconds)


def _clear_control_action_problems(control_key):
    "Ein erfolgreicher Test einer Entitaets-/Automations-Steuerung gibt ein zuvor gemeldetes 'action_failed:<Aktion>'-Problem wieder frei - sonst blieb z.B. das rote '!' neben 'Sonstiger Verbraucher' trotz bestandenem Test stehen (wie bei Warmwasser/Batterie ueber _note_action_outcome)."
    for label, key in ACTION_NAME_TO_CONTROL_KEY.items():
        if key == control_key:
            _note_action_outcome(label, "getestet", None)


@app.route("/actions/<control_key>/test", methods=["POST"])
@_records_action_test()
@_with_test_session
def testAutoManagedControl(control_key):
    control = AUTO_MANAGED_CONTROLS.get(control_key)
    if not control:
        return jsonify({"success": False, "message": "unbekannte Steuerung"}), 404

    config = _read_current_config()
    variant = resolve_control_variant(control_key, config)
    body = request.get_json(force=True, silent=True) or {}

    if variant == "ha_automation":
        actor_mappings = config.get("actorMappings", {})
        if control["type"] == "number":
            delta = body.get("delta", 0)
            automation_entity_id = actor_mappings.get(control_key)
            try:
                test_log(f"Löse die Automation {automation_entity_id} aus (Zielwert {delta}) …")
                trigger_ha_automation(automation_entity_id, "start", delta)
                test_log("Automation ausgelöst – was sie danach tut, kann Shyft nicht prüfen.", "ok")
                _clear_control_action_problems(control_key)
                return jsonify({"success": True, "value": delta, "confirmed": False})
            except Exception as e:
                test_log(f"Auslösen fehlgeschlagen: {e}", "error")
                log_error_to_shyft(f"{control_key}_test", classify_error(str(e)), str(e),
                                    service_called="automation.trigger", data_sent={"target": delta})
                return jsonify({"success": False, "message": str(e)}), 500
        else:  # switch - single button, alternates start/stop each click (frontend tracks phase)
            phase = body.get("phase", "start")
            automation_entity_id = actor_mappings.get("consumer_on" if phase == "start" else "consumer_off")
            try:
                test_log(f"Löse die Automation {automation_entity_id} aus (Phase: {phase}) …")
                trigger_ha_automation(automation_entity_id, phase, None)
                test_log("Automation ausgelöst – was sie danach tut, kann Shyft nicht prüfen.", "ok")
                _clear_control_action_problems(control_key)
                return jsonify({"success": True, "value": phase, "confirmed": False})
            except Exception as e:
                test_log(f"Auslösen fehlgeschlagen: {e}", "error")
                log_error_to_shyft(f"{control_key}_test", classify_error(str(e)), str(e),
                                    service_called="automation.trigger", data_sent={"phase": phase})
                return jsonify({"success": False, "message": str(e)}), 500

    entity_ids = _control_entity_ids(control, config)
    if not entity_ids:
        test_log("Keine Entität zugeordnet.", "error")
        return jsonify({"success": False, "message": "Keine Entity zugeordnet"}), 400

    if control["type"] == "number":
        entity_id = entity_ids[0]
        delta = body.get("delta", 0)
        try:
            current_value = homeassistant_adapter.read_entity_numeric_value(entity_id)
            new_value = _round_target_for_device(control, current_value + delta)
            test_log(f"Entität {entity_id}: aktueller Wert {current_value}, Zielwert {new_value}")
            test_log(f"Rufe script.{control['script_id']} mit Zielwert {new_value} auf …")
            homeassistant_adapter.call_service("script", control["script_id"], {"target_value": new_value})
            test_log("Skript aufgerufen. Geräte, die nur über die Hersteller-Cloud erreichbar sind, übernehmen den Wert oft erst nach Minuten.", "ok")
            # Cloud-connected devices (e.g. a heat pump reachable only via the manufacturer's
            # cloud API) can take much longer than a second or two to actually report the new
            # value back, so we return the optimistic value immediately instead of blocking
            # here and risking showing the stale one. The frontend re-checks shortly after.
            _clear_control_action_problems(control_key)
            return jsonify({"success": True, "value": new_value, "confirmed": False})
        except Exception as e:
            test_log(f"Fehlgeschlagen: {e}", "error")
            log_error_to_shyft(f"{control_key}_test", classify_error(str(e)), str(e),
                                service_called=f"script.{control['script_id']}", data_sent={"target_value": delta})
            return jsonify({"success": False, "message": str(e)}), 500
    else:  # switch - single button, alternates start/stop each click (frontend tracks phase)
        phase = body.get("phase", "start")
        turn_on = phase == "start"
        try:
            # alle zugeordneten Verbraucher gemeinsam schalten (der Status je Geraet kommt danach aus /status)
            test_log(f"Schalte {len(entity_ids)} Entität(en) {'ein' if turn_on else 'aus'}: {', '.join(entity_ids)} …")
            homeassistant_adapter.call_service("homeassistant", "turn_on" if turn_on else "turn_off", {"entity_id": entity_ids})
            test_log("Befehl an Home Assistant gesendet.", "ok")
            _test_watch_switch_states(entity_ids, "on" if turn_on else "off")
            _clear_control_action_problems(control_key)
            return jsonify({"success": True, "value": "on" if turn_on else "off", "confirmed": False})
        except Exception as e:
            test_log(f"Fehlgeschlagen: {e}", "error")
            log_error_to_shyft(f"{control_key}_test", classify_error(str(e)), str(e),
                                service_called="homeassistant.turn_on" if turn_on else "homeassistant.turn_off",
                                data_sent={"entity_id": entity_ids})
            return jsonify({"success": False, "message": str(e)}), 500


def _read_current_config():
    with open(CONFIG_PATH, "r") as file:
        content = file.read()
    try:
        return json.loads(content)
    except json.JSONDecodeError as e:
        # Vor dem atomaren Schreiben unten (siehe _write_current_config) konnte ein ueberlappender
        # Schreibzugriff (z.B. ein Auto-Save-Request, der waehrend eines Addon-Neustarts durch
        # auto_update lief) die Datei mit Restbytes einer laengeren vorherigen Version verunreinigt
        # zuruecklassen - "Extra data" ab der Stelle, wo der neue (kuerzere) Inhalt endet. Beobachtet:
        # das legte NICHT nur die Konfiguration, sondern jeden Endpunkt lahm, der _read_current_config
        # aufruft (Dashboard, Anwesenheitsprognose, Config-Warnungen, ...). Bestmoegliche Rettung: das
        # erste vollstaendige JSON-Objekt am Dateianfang uebernehmen (das ist der eigentliche, nur zu
        # lang gewordene Inhalt) statt alles mit einem 500er lahmzulegen, und die Datei damit gleich
        # reparieren (atomar neu schreiben), statt bei jedem Aufruf erneut zu stolpern.
        print(f"[Shyft] config.json beschädigt ({e}) - versuche Wiederherstellung des führenden JSON-Objekts.")
        try:
            recovered, _ = json.JSONDecoder().raw_decode(content)
        except json.JSONDecodeError:
            raise e
        _write_current_config(recovered)
        print("[Shyft] config.json wiederhergestellt und neu geschrieben.")
        return recovered


_CONFIG_FILE_LOCK = threading.RLock()
# Serialisiert PUT /config: lesen-zusammenfuehren-schreiben darf nicht ueberlappen, sonst ueberschreibt eine langsamere, aeltere
# Speicherung die neuere (verlorene Eingaben).
_CONFIG_PUT_LOCK = threading.RLock()


def _write_current_config(data):
    "Atomares Schreiben (temp-Datei im selben Verzeichnis + os.replace) - verhindert, dass ein ueberlappender oder unterbrochener Schreibzugriff die Datei mit Restbytes eines laengeren vorherigen Inhalts beschädigt zurücklässt (siehe _read_current_config)."
    # Eigene temp-Datei je Schreibvorgang: mit einem festen Namen (config.json.tmp) kamen sich mehrere gleichzeitige Speicherungen in
    # die Quere (Auto-Save feuert beim Oeffnen/Fokussieren mehrfach kurz hintereinander) - der eine os.replace verschob die Datei,
    # der andere scheiterte mit FileNotFoundError (HTTP 500, der Wert wurde nicht gespeichert) bzw. ein Leser sah eine leere config.json.
    with _CONFIG_FILE_LOCK:
        fd, tmp_path = tempfile.mkstemp(prefix="config.json.", suffix=".tmp", dir=os.path.dirname(CONFIG_PATH) or ".")
        try:
            with os.fdopen(fd, "w") as file:
                file.write(json.dumps(data))
            os.replace(tmp_path, CONFIG_PATH)
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise


# Which actorMappings keys represent a distinct Aktionstyp shyft-power schedules, and the exact
# "Action Name" string shyft-power uses for it in the action queue (confirmed identical/stable).
# Keys left out on purpose: battery_action_stop and car_charge_stop are shared "stop" actors for
# an already-toggled type (battery_grid_charge/battery_discharge_shift, car_charge_start) and
# don't need their own toggle; consumer_off is the same kind of paired stop actor for consumer_on.
ACTION_TYPE_TOGGLE_KEYS = {
    "pv_feed_in_limit": "PV: Einspeisung begrenzen",
    "consumption_limit_14a": "Verbrauch begrenzen (§14a)",
    "battery_charge_shift_pv_surplus": "Batterie-Laden verschieben (PV-Überschuss)",
    "battery_discharge_shift": "Batterie-Entladen verschieben",
    "battery_grid_charge": "Batterie netzladen",
    "hot_water": "Warmwasser",
    "heating_target_temp": "Heizung Soll-Temperatur",
    "car_charge_start": "Auto laden",
    "consumer_on": "Verbraucher an",
}
ACTION_NAME_TO_ACTOR_KEY = {name: key for key, name in ACTION_TYPE_TOGGLE_KEYS.items()}

# These three battery Aktionstypen have no direct-entity-control alternative (see
# AUTO_MANAGED_CONTROLS) - they're always "trigger the user's own automation", using whatever's
# mapped under their own actorMappings key (see actorHelpInformation in app.js). All three share
# the same stop automation (actorMappings["battery_action_stop"]) rather than each having their own.
BATTERY_SHIFT_ACTOR_KEYS = {"battery_charge_shift_pv_surplus", "battery_discharge_shift", "battery_grid_charge"}

# ============================================================================
# "Direkte Entitaets-Steuerung" fuer die Batterie-Aktionstypen (Alternative zur HA-Automation, siehe
# controlVariant/battery_*-Keys) - schreibt/verifiziert/wiederholt nach demselben Muster wie die
# bestehenden Home-Assistant-Automationen des Nutzers (siehe z.B. "Batterie netzladen (Shyft)"),
# die per MCP inspiziert wurden: Wert schreiben, alle BATTERY_RETRY_DELAY_SECONDS pruefen, ob die
# Entitaet ihn tatsaechlich uebernommen hat (der Wechselrichter - SolarEdge, per Modbus - ist manchmal
# kurzzeitig nicht erreichbar oder verarbeitet Befehle verzoegert), bis zu BATTERY_RETRY_TIMEOUT_SECONDS
# lang (2 Minuten, Nutzer-Vorgabe - die eigenen Automationen selbst geben deutlich spaeter auf).
# Schlaegt danach immer noch mindestens ein Wert fehl, wird eine Push-Benachrichtigung geschickt.
# Repliziert NUR dieses Schreiben+Verifizieren+Benachrichtigen - die zusaetzliche, separate
# "SolarEdge Discharge Guard"-Ueberwachungsautomation (die den Entladelimit-Wert dauerhaft alle 2
# Minuten erneut durchsetzt, unabhaengig von einer Shyft-Aktion) wird bewusst NICHT nachgebaut - das
# waere ein eigener, groesserer Schritt (persistente HA-Helper-Entitaeten verwalten).
# ============================================================================

# Wiederholabstand zwischen zwei SCHREIBzugriffen waechst linear: BATTERY_RETRY_DELAY_SECONDS, dann das
# Doppelte, Dreifache, ... (siehe _write_and_verify_battery_entity). Dazwischen wird alle
# BATTERY_VERIFY_POLL_SECONDS nur der Zustand gelesen (kein Geraetezugriff).
BATTERY_RETRY_DELAY_SECONDS = 10
BATTERY_VERIFY_POLL_SECONDS = 5
BATTERY_RETRY_TIMEOUT_SECONDS = 120
# Steht eine zu schreibende Entitaet in Home Assistant auf "unavailable"/"unknown" (z.B. Integration/
# Modbus-Verbindung zum Wechselrichter weg), bringt ein 2-Minuten-Wiederholen nichts - das haelt nur den
# Job-Thread belegt. Eine kurze Gnadenfrist bleibt (siehe Modulkommentar oben: Wechselrichter sind
# manchmal nur kurzzeitig nicht erreichbar), danach wird die Entitaet nicht mehr beschrieben und dem
# Nutzer ausdruecklich als "nicht verfuegbar" gemeldet. Die Frist gilt GEMEINSAM fuer alle Entitaeten
# einer Aktion (beginnt bei der ersten nicht verfuegbaren), nicht je Entitaet.
BATTERY_UNAVAILABLE_STATES = ("unavailable", "unknown")
# Anzeigename der "Command Timeout"-Entitaet (Watchdog-Wert, siehe BATTERY_COMMAND_TIMEOUT_SECONDS) in Fehlermeldungen - ein blosses "Timeout"
# las sich wie eine Fehlerursache ("Zeitueberschreitung"), gemeint ist aber die Entitaet, die nicht gesetzt werden konnte.
BATTERY_TIMEOUT_LABEL = "Command-Timeout (Watchdog)"
BATTERY_UNAVAILABLE_GRACE_SECONDS = 30
# Watchdog-Wert (Sekunden) fuer die "Command Timeout"-Entitaet: fuer beide Aktionstypen 10 h (Nutzer-Vorgabe).
# Frueher 1 h beim Netzladen - lief eine Netzlade-Aktion ueber den Stundenwechsel weiter (ohne neuen Befehl),
# fiel der Wechselrichter nach genau einer Stunde auf den Standardmodus zurueck (01.11.2026, 04:00:49).
# Wird nur bei "Batterie netzladen" und "Batterie-Entladen verschieben" aufgefrischt (siehe deren
# Referenz-Automationen), und auch dort nur, wenn ueberhaupt eine Timeout-Entitaet zugeordnet ist -
# kein Pflichtfeld, manche Wechselrichter-Integrationen haben keine (das Konfig-Feld dafuer ist
# ausgeblendet, ein bestehendes Mapping bleibt aber erhalten und wird weiter genutzt).
BATTERY_COMMAND_TIMEOUT_SECONDS = {
    "battery_grid_charge": 36000,      # 10 h
    "battery_discharge_shift": 36000,  # 10 h
}


def _battery_value_matches(current_state, target_value):
    "Zahlenvergleich mit Toleranz fuer Number-Entitaeten, sonst String-Vergleich (fuer die Modus-Entitaet)."
    try:
        return abs(float(current_state) - float(target_value)) < 1e-6
    except (TypeError, ValueError):
        return str(current_state) == str(target_value)


def _battery_write_failure_reason(entity_id, target_value, detail, unit=""):
    "Kurzer, fuer Endkunden verstaendlicher Satz, WARUM eine Batterie-Entitaet den Wert nicht uebernommen hat (aus dem detail-dict von _write_and_verify_battery_entity)."
    if not entity_id:
        return "Es ist keine Entität zugeordnet."
    last_state, last_error = detail.get("last_state"), detail.get("last_error")
    if last_state in BATTERY_UNAVAILABLE_STATES:
        return f"Die Entität {entity_id} ist in Home Assistant nicht verfügbar."
    if last_error and detail.get("last_write_failed"):
        return f"Home Assistant meldet „{last_error}“ für die Entität {entity_id}."
    if last_state is not None:
        return f"Die Entität {entity_id} übernimmt den Wert nicht (steht weiterhin auf {last_state})."
    return f"Der Zustand der Entität {entity_id} ist nicht lesbar."


def _write_and_verify_battery_entity(entity_id, domain, service, data_key, target_value, retry_timeout_seconds=BATTERY_RETRY_TIMEOUT_SECONDS, detail=None):
    """Schreibt target_value auf entity_id und prueft per Live-Status, ob die Entitaet ihn wirklich
    uebernommen hat - mit Retry alle BATTERY_RETRY_DELAY_SECONDS, bis zu retry_timeout_seconds (Default
    BATTERY_RETRY_TIMEOUT_SECONDS fuer echte Aktionen; der manuelle "Testen"-Button in der
    Konfiguration nutzt eine kuerzere Frist, siehe testBatteryDirectControl, damit der Klick nicht bis
    zu zwei Minuten blockiert). True bei Erfolg, False wenn nach Ablauf der Frist immer noch keine
    Uebereinstimmung besteht (oder keine Entitaet zugeordnet ist). detail (optional, dict): bekommt die
    Versuchsdaten (attempts, seconds, last_error, last_write_failed, last_state) fuer die Fehlermeldung
    (siehe _battery_write_failure_reason)."""
    if detail is None:
        detail = {}
    if not entity_id:
        test_log("Keine Entität zugeordnet.", "error")
        return False
    started_at = time.time()
    deadline = started_at + retry_timeout_seconds
    attempt = 0
    state_log = _TestStateLog(f"Zustand von {entity_id}", target_value)
    while True:
        attempt += 1
        test_log(f"Schreibe {target_value} auf {entity_id} (Versuch {attempt}) …")
        detail["attempts"] = attempt
        try:
            homeassistant_adapter.call_service(domain, service, {"entity_id": entity_id, data_key: target_value})
            detail["last_write_failed"] = False
        except Exception as e:
            print(f"[Shyft] Batterie-Steuerung: {domain}.{service} auf '{entity_id}' fehlgeschlagen (Versuch {attempt}):", repr(e))
            test_log(f"Home Assistant meldet beim Schreiben einen Fehler: {e}", "error")
            detail["last_error"] = str(e)
            detail["last_write_failed"] = True
        # Schreibzugriffe werden immer seltener wiederholt (Nutzer-Vorgabe: sofort, dann nach 10 s, dann
        # nach weiteren 20 s, 30 s, ...) - ein langsamer oder fragiler Wechselrichter (z.B. Modbus mit
        # wenigen Verbindungen) soll nicht mit Schreibbefehlen ueberrollt werden. Dazwischen wird nur der
        # Zustand gelesen (reiner Home-Assistant-Zugriff, kein Geraetezugriff), damit eine verzoegert
        # uebernommene Aenderung trotzdem sofort als Erfolg erkannt wird.
        next_write_at = min(time.time() + attempt * BATTERY_RETRY_DELAY_SECONDS, deadline)
        poll_seconds = min(BATTERY_VERIFY_POLL_SECONDS, BATTERY_RETRY_DELAY_SECONDS)
        while True:
            try:
                current_state = homeassistant_adapter.load_entity_state(entity_id)
                detail["last_state"] = current_state.state
                state_log(current_state.state)
                if _battery_value_matches(current_state.state, target_value):
                    test_log(f"{entity_id} hat den Wert {target_value} übernommen.", "ok")
                    return True
            except Exception as e:
                print(f"[Shyft] Batterie-Steuerung: Status von '{entity_id}' nicht lesbar (Versuch {attempt}):", repr(e))
                state_log("nicht lesbar")
            now = time.time()
            if now >= deadline:
                detail["seconds"] = int(now - started_at)
                test_log(f"{entity_id} hat den Wert {target_value} innerhalb von {int(retry_timeout_seconds)} s nicht übernommen.", "error")
                return False
            if now >= next_write_at:
                break
            test_sleep(min(poll_seconds, next_write_at - now))


def _battery_unavailable_hint(unavailable_labels):
    "Klartext-Hinweis (ohne Schlusspunkt, den setzt der Aufrufer) fuer Fehlermeldungen/Push, wenn Entitaeten in Home Assistant nicht verfuegbar waren ('' ohne solche)."
    if not unavailable_labels:
        return ""
    noun = "Die Entität" if len(unavailable_labels) == 1 else "Die Entitäten"
    verb = "ist" if len(unavailable_labels) == 1 else "sind"
    return (f"{noun} {', '.join(unavailable_labels)} {verb} in Home Assistant nicht verfügbar (unavailable) - "
            f"bitte die Verbindung der Integration zum Wechselrichter prüfen")


def _clamp_to_number_range(entity_id, value):
    """Begrenzt value auf das min/max der number-Entitaet (Home Assistant lehnt Werte ausserhalb mit
    einem 500er ab - z.B. 8800 W auf eine Entladeleistung mit max. 5000 W, siehe Nutzer-Log: das
    Zuruecksetzen schlug dort dauerhaft fehl und liess ein Ladelimit auf 100 W haengen). Ohne lesbaren
    Bereich bleibt value unveraendert."""
    try:
        low, high = homeassistant_adapter.get_number_min_max(entity_id)
    except Exception:
        return value
    if high is not None and value > high:
        value = high
    if low is not None and value < low:
        value = low
    return value


def _read_mapped_number_max_kw(config, sensor_key):
    "Das 'max'-Attribut der zugeordneten number-Entitaet in kW (siehe convert_to_expected_unit) - None, wenn nicht zugeordnet/nicht lesbar. Grundlage fuer den erwarteten 'kein Limit'-Ruhewert in check_device_status_deviation."
    entity_id = (config.get("sensorMappings", {}) or {}).get(sensor_key, "")
    if not entity_id:
        return None
    try:
        unit = homeassistant_adapter.load_entity_state(entity_id).unit
        _low, high = homeassistant_adapter.get_number_min_max(entity_id)
        return None if high is None else float(convert_to_expected_unit(sensor_key, high, unit)[0])
    except Exception:
        return None


def _rest_limit_kw(config, sensor_key, max_charge_kw):
    "Erwarteter 'kein Limit'-Ruhewert (kW) einer Lade-/Entladeleistungs-Entitaet: batteryMaxChargeKw, hoechstens aber das max. der Entitaet selbst (siehe _clamp_to_number_range - dorthin wird beim Zuruecksetzen tatsaechlich geschrieben)."
    entity_max = _read_mapped_number_max_kw(config, sensor_key)
    return max_charge_kw if entity_max is None else min(max_charge_kw, entity_max)


def _notify_battery_control_failure(action_key, phase, failed_fields, config, unavailable_labels=()):
    label = ACTION_TYPE_TOGGLE_KEYS.get(action_key, action_key)
    message = (f"Batterie-Steuerung für \"{label}\" ({phase}): {', '.join(failed_fields)} konnte(n) "
               f"nicht gesetzt werden.")
    hint = _battery_unavailable_hint(unavailable_labels)
    if hint:
        message += " " + hint + "."
    else:
        message = message[:-1] + f" (auch nach {BATTERY_RETRY_TIMEOUT_SECONDS // 60} Minuten Wiederholen)."
    try:
        target = config.get("notificationTargets", {}).get("phone", "")
        if target:
            homeassistant_adapter.send_notification(target, message)
    except Exception as e:
        print("[Shyft] Batterie-Fehler-Benachrichtigung fehlgeschlagen:", repr(e))
    print("[Shyft]", message)


def _battery_retry_kwargs(action):
    """Zusatzargumente fuer execute_battery_direct, wenn eine Aktion nach einem Fehler erneut versucht wird (siehe
    retry_failed_battery_actions): dann KEIN weiterer Push je Versuch (der erste Fehlschlag hat schon einen geschickt)
    und keine Gnadenfrist fuer nicht verfuegbare Entitaeten - der naechste Versuch folgt ohnehin in
    BATTERY_ACTION_RETRY_INTERVAL_SECONDS."""
    retrying = bool(action.get("Error First At"))
    return {"notify_on_failure": not retrying, "unavailable_grace_seconds": 0 if retrying else None,
            "normalize_others": bool(action.get("_supersedes"))}


# Laufende/zuletzt beendete Schreibvorgaenge von execute_battery_direct - der Entladen-verschieben-Watchdog
# (siehe check_battery_discharge_shift_watchdog) greift waehrend und kurz nach einem eigenen Schreibvorgang nicht
# ein: beim Beenden/Abloesen steht die Entladeleistung schon wieder auf dem Ruhewert, waehrend die Aktion im
# Store noch "aktiv" ist - das waere sonst eine scheinbare Abweichung.
_battery_write_activity = {"busy": 0, "last_end": 0.0}
_battery_write_activity_lock = threading.Lock()


def execute_battery_direct(*args, **kwargs):
    "Siehe _execute_battery_direct_unguarded - zusaetzlich wird die Schreibaktivitaet fuer den Watchdog vermerkt."
    with _battery_write_activity_lock:
        _battery_write_activity["busy"] += 1
    try:
        return _execute_battery_direct_unguarded(*args, **kwargs)
    finally:
        with _battery_write_activity_lock:
            _battery_write_activity["busy"] -= 1
            _battery_write_activity["last_end"] = time.time()


def _execute_battery_direct_unguarded(action_key, phase, target_kw, config, retry_timeout_seconds=BATTERY_RETRY_TIMEOUT_SECONDS, notify_on_failure=True, unavailable_grace_seconds=None, normalize_others=False):
    """Fuehrt die 'direkte Entitaets-Steuerung'-Variante eines Batterie-Aktionstyps aus (siehe
    Modulkommentar oben). target_kw ist der Target Value der Aktion (kW) - fuer "Batterie netzladen"
    der Ladezielwert, fuer "Batterie-Laden verschieben" der (kleine) Begrenzungswert, sonst
    ungenutzt. Raised, wenn nach den Retries noch mindestens ein Wert falsch steht (fuer
    _note_action_outcome/die Problem-Registry) - hat aber vorher schon die Push-Benachrichtigung
    verschickt (falls notify_on_failure). retry_timeout_seconds/notify_on_failure werden vom
    manuellen "Testen"-Button (testBatteryDirectControl) auf eine kuerzere Frist bzw. False gesetzt -
    ein Testklick soll weder bis zu zwei Minuten blockieren noch bei einem misslungenen Testversuch
    eine echte Push-Benachrichtigung ausloesen."""
    sensor_mappings = config.get("sensorMappings", {})
    mode_entity = sensor_mappings.get("battery_storage_command_mode")
    # Netzladen und PV-Ueberschuss-Verschiebung begrenzen die Ladeleistung ueber zwei UNABHAENGIGE
    # Entitaeten (Nutzer-Vorgabe: manche Wechselrichter trennen das) - charge_limit_entity ist die
    # "Netzladen"-Entitaet, pv_surplus_charge_limit_entity die eigene fuer PV-Ueberschuss.
    charge_limit_entity = sensor_mappings.get("battery_charge_limit_current")
    pv_surplus_charge_limit_entity = sensor_mappings.get("battery_charge_limit_current_pv_surplus")
    discharge_limit_entity = sensor_mappings.get("battery_discharge_limit_current")
    timeout_entity = sensor_mappings.get("battery_command_timeout")
    netzladen_mode_value = config.get("batteryModeNetzladenValue")
    self_consumption_mode_value = config.get("batteryModeSelfConsumptionValue")
    max_charge_watts = round((config.get("batteryMaxChargeKw") or 0) * 1000) or None

    failed = []
    failed_reasons = {}  # Anzeigename -> Klartext-Grund (siehe _battery_write_failure_reason)
    # Gemeinsames Zeitfenster fuer alle Schreibvorgaenge dieser Aktion (statt je Entitaet das volle
    # Fenster - bei vier Entitaeten sonst bis zum Vierfachen). Mindestens ein Wiederholungsabstand
    # bleibt jedem Schreibvorgang, damit spaetere Entitaeten trotzdem einen echten Versuch bekommen.
    deadline = time.time() + retry_timeout_seconds

    def remaining_seconds():
        return max(deadline - time.time(), BATTERY_RETRY_DELAY_SECONDS)

    # Entitaeten, die in Home Assistant auf "unavailable"/"unknown" standen und es auch nach der
    # Gnadenfrist noch waren (Anzeigetext "Friendly Name (entity_id)") - werden nicht beschrieben, sondern
    # dem Nutzer ausdruecklich als nicht verfuegbar gemeldet (siehe Fehlertext unten).
    unavailable_labels = []
    unavailable_ids = set()
    grace = {"deadline": None}
    grace_seconds = BATTERY_UNAVAILABLE_GRACE_SECONDS if unavailable_grace_seconds is None else unavailable_grace_seconds

    def unavailable_state(entity_id):
        "'unavailable'/'unknown', wenn die Entitaet gerade so steht; sonst (auch bei nicht lesbar) None - dann entscheidet der normale Schreib-/Verifikationsweg."
        try:
            state = homeassistant_adapter.load_entity_state(entity_id)
        except Exception:
            return None, ""
        return (state.state if state.state in BATTERY_UNAVAILABLE_STATES else None), getattr(state, "friendly_name", "")

    def is_available(entity_id):
        "True, wenn die Entitaet beschreibbar erscheint - ggf. nach kurzer, gemeinsamer Gnadenfrist. False, wenn sie dauerhaft nicht verfuegbar ist (wird dann gemerkt, nicht mehr beschrieben)."
        if not entity_id:
            return True  # nicht zugeordnet - das meldet der Schreibweg selbst als fehlgeschlagen
        if entity_id in unavailable_ids:
            return False
        state, friendly_name = unavailable_state(entity_id)
        if state is None:
            return True
        if grace["deadline"] is None:
            grace["deadline"] = time.time() + grace_seconds
        test_log(f"{entity_id} ist in Home Assistant {state} – warte bis zu {grace_seconds} s darauf, dass sie wieder verfügbar wird …", "warn")
        while time.time() < grace["deadline"]:
            test_sleep(min(BATTERY_RETRY_DELAY_SECONDS, max(grace["deadline"] - time.time(), 0)))
            state, friendly_name = unavailable_state(entity_id)
            if state is None:
                test_log(f"{entity_id} ist wieder verfügbar.", "ok")
                return True
        unavailable_ids.add(entity_id)
        unavailable_labels.append(f"{friendly_name} ({entity_id})" if friendly_name else entity_id)
        print(f"[Shyft] Batterie-Steuerung: '{entity_id}' ist {state} - wird nicht beschrieben.")
        test_log(f"{entity_id} ist weiterhin {state} – wird nicht beschrieben.", "error")
        return False

    def note_unavailable_after_failure(entity_id):
        """Eine Entitaet kann waehrend der Wiederholversuche ausfallen (Integration verliert die Verbindung) -
        die Pruefung vorab sah sie dann noch als verfuegbar. Nach einem gescheiterten Schreibvorgang deshalb
        noch einmal schauen, damit die Fehlermeldung ALLE nicht verfuegbaren Entitaeten nennt (nicht nur die
        spaeter geprueften)."""
        if entity_id in unavailable_ids:
            return
        state, friendly_name = unavailable_state(entity_id)
        if state is not None:
            unavailable_ids.add(entity_id)
            unavailable_labels.append(f"{friendly_name} ({entity_id})" if friendly_name else entity_id)
            print(f"[Shyft] Batterie-Steuerung: '{entity_id}' ist nach dem Schreibversuch {state}.")

    def write_number(entity_id, watts, label):
        test_log(f"{label}: setze auf {watts} W …")
        if not is_available(entity_id):
            failed.append(label)
            failed_reasons[label] = None if entity_id else "Es ist keine Entität zugeordnet."  # nicht verfuegbar: siehe _battery_unavailable_hint
            test_log(f"{label}: Entität nicht verfügbar – übersprungen.", "error")
            return
        # Auf den Wertebereich der Entitaet begrenzen: "kein Limit" (batteryMaxChargeKw, z.B. 8,8 kW) liegt
        # bei manchen Wechselrichtern ueber dem max. der Lade-/Entladeleistungs-Entitaet (z.B. 5000 W).
        clamped = _clamp_to_number_range(entity_id, watts)
        if clamped != watts:
            test_log(f"{label}: Wert auf den Bereich der Entität begrenzt ({watts} → {clamped} W).")
        watts = clamped
        detail = {}
        if not _write_and_verify_battery_entity(entity_id, "number", "set_value", "value", watts, remaining_seconds(), detail):
            failed.append(label)
            failed_reasons[label] = _battery_write_failure_reason(entity_id, watts, detail, " W")
            test_log(f"{label}: fehlgeschlagen.", "error")
            note_unavailable_after_failure(entity_id)
            if entity_id in unavailable_ids:
                failed_reasons[label] = None  # wird als "nicht verfuegbar" gemeldet (siehe _battery_unavailable_hint)
        else:
            test_log(f"{label}: gesetzt ({watts} W).", "ok")

    def write_mode(mode_value, label):
        if not mode_value:
            return  # kein Modus-Wert konfiguriert - ueberspringen statt grundlos zu scheitern
        test_log(f"{label}: setze auf „{mode_value}“ …")
        if not is_available(mode_entity):
            failed.append(label)
            failed_reasons[label] = None if mode_entity else "Es ist keine Entität zugeordnet."
            test_log(f"{label}: Entität nicht verfügbar – übersprungen.", "error")
            return
        detail = {}
        if not _write_and_verify_battery_entity(mode_entity, "select", "select_option", "option", mode_value, remaining_seconds(), detail):
            failed.append(label)
            failed_reasons[label] = _battery_write_failure_reason(mode_entity, f"„{mode_value}“", detail)
            test_log(f"{label}: fehlgeschlagen.", "error")
            note_unavailable_after_failure(mode_entity)
            if mode_entity in unavailable_ids:
                failed_reasons[label] = None
        else:
            test_log(f"{label}: gesetzt („{mode_value}“).", "ok")

    def write_rest_if_needed(entity_id, label):
        """Nur bei Abloesung (normalize_others): eine Entitaet, die nicht zur NEUEN Aktion gehoert, aber noch den Wert der
        abgeloesten haelt (z.B. Entladelimit 0 W vom Entladen-Verschieben), wieder auf den Ruhewert setzen - weil die alte
        Aktion nicht beendet wurde. Nur schreiben, wenn der aktuelle Wert abweicht; ohne eingetragenen Ruhewert nichts."""
        if not entity_id or not max_charge_watts:
            return
        target = _clamp_to_number_range(entity_id, max_charge_watts)
        try:
            if abs(float(homeassistant_adapter.load_entity_state(entity_id).state) - target) < 1:
                return
        except (TypeError, ValueError):
            pass  # nicht numerisch/nicht lesbar -> sicherheitshalber schreiben
        except Exception:
            pass
        write_number(entity_id, max_charge_watts, label)

    if action_key == "battery_grid_charge":
        if normalize_others:
            write_rest_if_needed(discharge_limit_entity, "Entladeleistung")
            write_rest_if_needed(pv_surplus_charge_limit_entity, "Limit Ladeleistung (PV-Überschuss)")
        if timeout_entity:
            write_number(timeout_entity, BATTERY_COMMAND_TIMEOUT_SECONDS["battery_grid_charge"], BATTERY_TIMEOUT_LABEL)
        write_number(charge_limit_entity, round((target_kw or 0) * 1000), "Limit Ladeleistung")
        write_mode(netzladen_mode_value, "Modus")
    elif action_key == "battery_discharge_shift":
        if normalize_others:
            write_mode(self_consumption_mode_value, "Modus")
            write_rest_if_needed(charge_limit_entity, "Limit Ladeleistung (Netzladen)")
            write_rest_if_needed(pv_surplus_charge_limit_entity, "Limit Ladeleistung (PV-Überschuss)")
        if timeout_entity:
            write_number(timeout_entity, BATTERY_COMMAND_TIMEOUT_SECONDS["battery_discharge_shift"], BATTERY_TIMEOUT_LABEL)
        write_number(discharge_limit_entity, 0, "Entladeleistung")
    elif action_key == "battery_charge_shift_pv_surplus":
        if normalize_others:
            write_rest_if_needed(discharge_limit_entity, "Entladeleistung")
            write_rest_if_needed(charge_limit_entity, "Limit Ladeleistung (Netzladen)")
        write_mode(self_consumption_mode_value, "Modus")
        write_number(pv_surplus_charge_limit_entity, round((target_kw or 0) * 1000), "Limit Ladeleistung (PV-Überschuss)")
    elif action_key == "battery_action_stop":
        write_mode(self_consumption_mode_value, "Modus")
        # Kein eigenes "maximale Entladeleistung"-Konfigurationsfeld vorhanden - nutzt denselben
        # Wert wie die Ladeleistungs-Grenze als bestmoegliche Annaeherung an "kein Limit mehr".
        # Beide Ladeleistungslimit-Entitaeten zuruecksetzen (Netzladen UND PV-Ueberschuss, siehe
        # oben) - unabhaengig davon, welche der beiden Aktionen tatsaechlich aktiv war.
        if max_charge_watts:
            write_number(discharge_limit_entity, max_charge_watts, "Entladeleistung")
            write_number(charge_limit_entity, max_charge_watts, "Limit Ladeleistung (Netzladen)")
            write_number(pv_surplus_charge_limit_entity, max_charge_watts, "Limit Ladeleistung (PV-Überschuss)")

    if failed:
        if notify_on_failure:
            _notify_battery_control_failure(action_key, phase, failed, config, unavailable_labels)
        # Kurze Klartext-Saetze (je Entitaet einer; gleiche zusammengefasst, hoechstens 2) - die Meldung wird dem Endkunden im Log der
        # Aktion gezeigt ("Fehler beim Starten. Grund: ..."), siehe _fail_action.
        sentences = []
        for label in failed:
            sentence = failed_reasons.get(label)
            if sentence and sentence not in sentences:
                sentences.append(sentence)
        shown = sentences[:2] + ([f"Außerdem {len(sentences) - 2} weitere Fehler."] if len(sentences) > 2 else [])
        hint = _battery_unavailable_hint(unavailable_labels)
        if hint:
            shown.append(hint + ".")
        if not shown:
            shown = ["Die Werte wurden nicht übernommen."]
        final_message = " ".join(shown)
        raise Exception(final_message[:-1] if final_message.endswith(".") else final_message)


def _battery_control_variant(config, action_key):
    return "direct" if config.get("controlVariant", {}).get(action_key) == "direct" else "ha_automation"


# ============================================================================
# Manueller "Testen"-Button je Batterie-Aktionstyp (Konfigurationsseite, "direkte Entitaets-
# Steuerung"-Variante) - ruft dieselbe execute_battery_direct-Logik auf wie eine echte Aktion, nur
# mit kuerzerer Verifikations-Frist und ohne Push-Benachrichtigung bei Fehlschlag (siehe deren
# retry_timeout_seconds/notify_on_failure-Parameter). Ein erfolgreicher Test gibt ein zuvor
# gemeldetes "Aktion konnte nicht ... werden"-Problem wieder frei (siehe _note_action_outcome) -
# ohne diesen Button blieb so ein Problem sonst bestehen, bis der Aktionstyp naechste zufaellig
# durch den Optimierer wieder ausgeloest UND dabei erfolgreich war (siehe Nutzer-Nachfrage).
# ============================================================================

# Home-Assistant-Entitaeten mancher Wechselrichter (Cloud-/Modbus-Abgleich) uebernehmen Schreibbefehle erst
# nach ~60 s - 20 s reichten im Test nie fuer eine Bestaetigung. Gilt als GEMEINSAMES Zeitfenster fuer alle
# Entitaeten einer Aktion (siehe execute_battery_direct), damit der Klick unter dem Proxy-Limit (~100 s) bleibt.
BATTERY_DIRECT_TEST_TIMEOUT_SECONDS = 90
# Kleiner, ungefaehrlicher Testwert (kW) fuer die beiden Aktionstypen mit einem echten Zielwert -
# kein reales Ladeziel, nur um die Schreib-/Verifikationskette tatsaechlich durchzuspielen.
BATTERY_DIRECT_TEST_TARGET_KW = 0.5

# Je Aktionstyp die Entitaeten, die execute_battery_direct fuer ihn tatsaechlich schreibt (siehe
# dort) - Grundlage fuer BATTERY_DIRECT_TEST_FIELDS (Anzeige) UND fuer den Vor-Test-Snapshot, den
# _revert_battery_test_after_delay 5s nach einem Testklick zurueckschreibt (siehe testBatteryDirectControl).
BATTERY_DIRECT_WRITTEN_SENSOR_KEYS = {
    "battery_grid_charge": [
        ("battery_command_timeout", "Timeout"),
        ("battery_charge_limit_current", "Ladeleistung"),
        ("battery_storage_command_mode", "Modus"),
    ],
    "battery_discharge_shift": [
        ("battery_command_timeout", "Timeout"),
        ("battery_discharge_limit_current", "Entladeleistung"),
    ],
    "battery_charge_shift_pv_surplus": [
        ("battery_storage_command_mode", "Modus"),
        ("battery_charge_limit_current_pv_surplus", "Limit Ladeleistung (PV-Überschuss)"),
    ],
    "battery_action_stop": [
        ("battery_storage_command_mode", "Modus"),
        ("battery_discharge_limit_current", "Entladeleistung"),
        ("battery_charge_limit_current", "Limit Ladeleistung (Netzladen)"),
        ("battery_charge_limit_current_pv_surplus", "Limit Ladeleistung (PV-Überschuss)"),
    ],
}

# Fuer die kompakte Live-Werte-Anzeige neben dem Testen-Button (buildBatteryControlBlock in app.js)
# ohne "Timeout" (die zugehoerige "Command Timeout"-Entitaet hat kein Konfigurationsfeld mehr, siehe
# BATTERY_COMMAND_TIMEOUT_SECONDS-Kommentar - fuer praktisch jeden Nutzer dauerhaft "-", reine
# Verwirrung) und ohne "Modus" (Nutzer-Feedback: in dieser Zeile nicht hilfreich).
BATTERY_DIRECT_TEST_FIELDS = {
    action_key: [(sensor_key, label) for sensor_key, label in fields
                 if sensor_key not in ("battery_command_timeout", "battery_storage_command_mode")]
    for action_key, fields in BATTERY_DIRECT_WRITTEN_SENSOR_KEYS.items()
}
# Ausnahme "Batterie netzladen": hier zusaetzlich zum Ladeleistungslimit auch den Modus anzeigen -
# der Modus stellt tatsaechlich um (Nutzer-Feedback), waehrend die Limit-Entitaet bei manchen
# Wechselrichter-Integrationen unzuverlaessig ist (siehe z.B. den 500er von solaredge_modbus_multi
# beim Schreiben von battery_charge_limit_current).
BATTERY_DIRECT_TEST_FIELDS["battery_grid_charge"] = [
    (sensor_key, label) for sensor_key, label in BATTERY_DIRECT_WRITTEN_SENSOR_KEYS["battery_grid_charge"]
    if sensor_key != "battery_command_timeout"
]


def _battery_direct_field_values(config, action_key):
    "Aktuelle Live-Werte der fuer diesen Batterie-Aktionstyp relevanten Entitaeten - siehe BATTERY_DIRECT_TEST_FIELDS."
    result = []
    for sensor_key, label in BATTERY_DIRECT_TEST_FIELDS.get(action_key, []):
        entity_id = (config.get("sensorMappings", {}) or {}).get(sensor_key)
        is_mode = sensor_key == "battery_storage_command_mode"
        if not entity_id:
            result.append({"label": label, "value": None, "unit": "" if is_mode else "kW"})
            continue
        if is_mode:
            value = _read_mapped_raw_state(config, sensor_key)
        else:
            value = _read_mapped_numeric(config, sensor_key)
        result.append({"label": label, "value": value, "unit": "" if is_mode else "kW"})
    return result


def _battery_test_problem_labels(action_key):
    "Welche 'Aktion konnte nicht ... werden'-Problem-Labels ein erfolgreicher Test dieses Aktionstyps freigeben soll. battery_action_stop wird von allen drei Batterie-Verschiebe-Aktionstypen gemeinsam beim Beenden genutzt (siehe handle_shyft_action_end) - ein fehlgeschlagener Stop wird also unter DEREN Namen gemeldet, nicht unter einem eigenen; ein erfolgreicher Stop-Test gibt deshalb alle drei frei."
    if action_key == "battery_action_stop":
        return [ACTION_TYPE_TOGGLE_KEYS[key] for key in BATTERY_SHIFT_ACTOR_KEYS]
    return [ACTION_TYPE_TOGGLE_KEYS[action_key]]


# Ein Testklick soll die Batterie-Steuerung nicht dauerhaft veraendern - BATTERY_TEST_REVERT_DELAY_SECONDS
# nach dem Test werden alle dabei potenziell beschriebenen Entitaeten auf ihren Ausgangswert (vor dem
# Test) zurueckgestellt. Nutzer-Feedback: vorher blieb z.B. das Ladeleistungslimit beim eingestellten
# Testwert (BATTERY_DIRECT_TEST_TARGET_KW) stehen.
BATTERY_TEST_REVERT_DELAY_SECONDS = 5
# Wie lange (und in welchem Abstand) das Test-Popup nach dem Zuruecksetzen auf die gemeldeten Ausgangswerte wartet.
BATTERY_TEST_REVERT_CHECK_TIMEOUT_SECONDS = 30
BATTERY_TEST_REVERT_CHECK_INTERVAL_SECONDS = 3


def _capture_battery_pre_test_state(config, action_key):
    """Liest, VOR dem eigentlichen Testschreiben aufgerufen, den aktuellen Rohzustand jeder Entitaet,
    die execute_battery_direct fuer diesen Aktionstyp potenziell beschreibt (siehe
    BATTERY_DIRECT_WRITTEN_SENSOR_KEYS) - Ergebnis wird an _revert_battery_test_after_delay
    weitergereicht. Nicht zugeordnete oder gerade nicht lesbare Entitaeten werden übersprungen (kein
    Revert noetig/moeglich, wie ueberall sonst im Code best-effort)."""
    sensor_mappings = config.get("sensorMappings", {}) or {}
    result = []
    for sensor_key, _label in BATTERY_DIRECT_WRITTEN_SENSOR_KEYS.get(action_key, []):
        entity_id = sensor_mappings.get(sensor_key)
        if not entity_id:
            continue
        try:
            original_value = homeassistant_adapter.load_entity_state(entity_id).state
        except Exception as e:
            print(f"[Shyft] Batterie-Test: Ausgangswert von '{entity_id}' nicht lesbar, kein Rueckstellen moeglich:", repr(e))
            continue
        test_log(f"Ausgangswert von {entity_id}: {original_value}")
        if sensor_key == "battery_storage_command_mode":
            result.append((entity_id, "select", "select_option", "option", original_value))
        else:
            try:
                original_value = round(float(original_value))
            except (TypeError, ValueError):
                continue  # z.B. "unavailable" - kein sinnvoller Zahlenwert zum Zurueckstellen
            result.append((entity_id, "number", "set_value", "value", original_value))
    return result


def _revert_battery_test_after_delay(pre_test_state):
    "Schreibt den von _capture_battery_pre_test_state gelesenen Ausgangszustand nach BATTERY_TEST_REVERT_DELAY_SECONDS zurueck - einmaliger Best-Effort-Schreibversuch (kein Retry: ein Testklick soll nicht minutenlang nachwirken). Laeuft ein Test-Popup, bleibt die Sitzung bis dahin offen und zeigt das Zuruecksetzen samt Kontrolle der Zustaende."
    if not pre_test_state:
        return
    session = _current_test_session()
    if session is not None:
        session.hold()
    test_log(f"Die Entitäten werden in {BATTERY_TEST_REVERT_DELAY_SECONDS} s auf ihre Ausgangswerte zurückgesetzt.", "wait")

    def revert():
        try:
            with _test_session_bound(session), _test_uninterruptible():
                test_log("Setze die Entitäten auf ihre Ausgangswerte zurück …")
                for entity_id, domain, service, data_key, original_value in pre_test_state:
                    test_log(f"Setze {entity_id} auf {original_value} …")
                    try:
                        homeassistant_adapter.call_service(domain, service, {"entity_id": entity_id, data_key: original_value})
                    except Exception as e:
                        print(f"[Shyft] Batterie-Test: Ruecksetzen von '{entity_id}' auf Ausgangswert fehlgeschlagen:", repr(e))
                        test_log(f"Zurücksetzen von {entity_id} fehlgeschlagen: {e}", "error")
                if session is not None:
                    # Manche Integrationen melden einen geschriebenen Wert erst nach einigen Sekunden zurueck: bis zu
                    # BATTERY_TEST_REVERT_CHECK_TIMEOUT_SECONDS lang alle paar Sekunden nachsehen, jede Entitaet beim ersten Treffer
                    # melden und zum Schluss klar sagen, ob alles wieder auf dem Ausgangswert steht.
                    pending = list(pre_test_state)
                    last_state = {}
                    deadline = time.time() + BATTERY_TEST_REVERT_CHECK_TIMEOUT_SECONDS
                    test_sleep(BATTERY_TEST_REVERT_CHECK_INTERVAL_SECONDS)
                    while pending:
                        still_pending = []
                        for item in pending:
                            entity_id, _domain, _service, _data_key, original_value = item
                            try:
                                state = homeassistant_adapter.load_entity_state(entity_id).state
                            except Exception as e:
                                last_state[entity_id] = None
                                print(f"[Shyft] Batterie-Test: Zustand von '{entity_id}' nicht lesbar:", repr(e))
                                still_pending.append(item)
                                continue
                            last_state[entity_id] = state
                            if _battery_value_matches(state, original_value):
                                test_log(f"{entity_id} steht wieder auf {state}.", "ok")
                            else:
                                still_pending.append(item)
                        pending = still_pending
                        if not pending or time.time() >= deadline:
                            break
                        test_sleep(BATTERY_TEST_REVERT_CHECK_INTERVAL_SECONDS)
                    if not pending:
                        test_log("Alle Werte stehen wieder auf ihren Ausgangswerten.", "ok")
                    else:
                        for entity_id, _domain, _service, _data_key, original_value in pending:
                            state = last_state.get(entity_id)
                            shown = "keinen lesbaren Zustand" if state is None else state
                            test_log(f"{entity_id} meldet noch {shown} (Ausgangswert: {original_value}) – manche Integrationen melden einen geschriebenen Wert erst verzögert zurück.", "warn")
        finally:
            if session is not None:
                session.release()

    timer = threading.Timer(BATTERY_TEST_REVERT_DELAY_SECONDS, revert)
    timer.daemon = True
    timer.start()


@app.route("/actions/battery/<action_key>/status", methods=["GET"])
def batteryDirectControlStatus(action_key):
    if action_key not in BATTERY_DIRECT_TEST_FIELDS:
        return jsonify({"error": "unbekannte Steuerung"}), 404
    config = _read_current_config()
    return jsonify({"values": _battery_direct_field_values(config, action_key)})


BATTERY_AUTOMATION_TEST_WAIT_SECONDS = 15
BATTERY_AUTOMATION_TEST_POLL_SECONDS = 0.5


def _test_battery_automation(action_key, config):
    """Test der Variante 'Per Home-Assistant-Automation' einer Batterie-Aktion. Was die Automation danach am Geraet tut,
    kann Shyft nicht wissen - geprueft wird: (1) die Automation existiert und ist aktiv, (2) sie wurde durch den Aufruf
    wirklich ausgefuehrt (last_triggered aendert sich), (3) soweit der Trace lesbar ist: sie lief ohne Fehler und hat
    target/phase erhalten. Wirft bei einem Fehlschlag eine Exception mit Klartext, sonst Rueckgabe (Meldung, partial):
    partial=True = bedingt erfolgreich (ausgefuehrt, aber die Uebergabe von target/phase liess sich nicht pruefen)."""
    automation_entity_id = (config.get("actorMappings", {}) or {}).get(action_key)
    if not automation_entity_id:
        raise Exception("Keine Automation ausgewählt")
    is_stop = action_key == "battery_action_stop"
    phase = "stop" if is_stop else "start"
    target = None if is_stop else BATTERY_DIRECT_TEST_TARGET_KW

    info = homeassistant_adapter.get_automation_run_info(automation_entity_id)
    test_log(f"Automation {automation_entity_id} gefunden (Zustand: {info['state']}).")
    if info["state"] == "unavailable":
        raise Exception(f"Die Automation {automation_entity_id} ist in Home Assistant nicht verfügbar.")
    if info["state"] == "off":
        raise Exception(f"Die Automation {automation_entity_id} ist ausgeschaltet – bitte in Home Assistant einschalten.")

    before = info["last_triggered"]
    started_iso = datetime.now(timezone.utc).isoformat()
    test_log(f"Löse die Automation aus (phase = {phase}, target = {target}) …")
    trigger_ha_automation(automation_entity_id, phase, target)

    deadline = time.time() + BATTERY_AUTOMATION_TEST_WAIT_SECONDS
    ran = False
    while True:
        if homeassistant_adapter.get_automation_run_info(automation_entity_id)["last_triggered"] != before:
            ran = True
            break
        if time.time() >= deadline:
            break
        test_sleep(BATTERY_AUTOMATION_TEST_POLL_SECONDS)
    if not ran:
        raise Exception(f"Die Automation {automation_entity_id} wurde nicht ausgeführt (Home Assistant meldet keinen neuen Lauf) – "
                        "läuft sie gerade noch (Modus „single“) oder ist sie blockiert?")
    test_log("Die Automation wurde von Home Assistant ausgeführt.", "ok")

    # Ablaufverlauf ("Trace"): best effort - nicht jede HA-Konfiguration speichert ihn. Fehlt er oder lassen sich die
    # uebergebenen Werte nicht darin finden, gilt der Test nur als "bedingt erfolgreich" (partial=True, orange im Popup).
    try:
        trace = homeassistant_adapter.latest_automation_trace_variables(info["config_id"], started_iso)
    except Exception as e:
        print(f"[Shyft] Trace der Automation {automation_entity_id} nicht lesbar:", repr(e))
        trace = {"found": False, "error": None, "variables": {}}
    sent = f"die Phase „{phase}“" + (f" und die Zielleistung {target} kW" if target is not None else "")
    not_checkable = (f"Ob die Automation {sent} wirklich erhalten hat, konnte Shyft nicht prüfen. "
                     "Bitte in Home Assistant unter Einstellungen → Automationen & Szenen → deine Automation → Traces nachsehen, "
                     "ob sie gelaufen ist und das Richtige getan hat.")
    if not trace["found"]:
        test_log("Home Assistant hat zu diesem Lauf keinen Ablaufverlauf (Trace) gespeichert. Darin protokolliert Home Assistant, "
                 "was bei einem Automationslauf passiert ist und welche Werte sie bekommen hat.", "warn")
        return not_checkable, True
    if trace["error"]:
        raise Exception(f"Die Automation ist gelaufen, hat aber mit einem Fehler abgebrochen: {trace['error']}")
    variables = trace["variables"]
    if "phase" not in variables and "target" not in variables:
        test_log("Im Ablaufverlauf (Trace) dieser Automation hat Shyft die übergebenen Werte nicht gefunden. "
                 "Der Trace protokolliert, was bei einem Automationslauf passiert ist und welche Werte sie bekommen hat.", "warn")
        return not_checkable, True
    if variables.get("phase") != phase:
        raise Exception(f"Die Automation hat die Phase {variables.get('phase')!r} erhalten, erwartet war {phase!r}.")
    if target is not None:
        try:
            received_target = float(variables.get("target"))
        except (TypeError, ValueError):
            received_target = None
        if received_target is None or abs(received_target - target) > 1e-9:
            raise Exception(f"Die Automation hat die Zielleistung {variables.get('target')!r} erhalten, erwartet waren {target} kW.")
    test_log(f"Die Automation hat {sent} erhalten.", "ok")
    return f"Die Automation ist gelaufen und hat {sent} erhalten", False


@app.route("/actions/battery/<action_key>/test", methods=["POST"])
@_records_action_test()
@_with_test_session
def testBatteryDirectControl(action_key):
    if action_key not in BATTERY_DIRECT_TEST_FIELDS:
        return jsonify({"success": False, "message": "unbekannte Steuerung"}), 404
    config = _read_current_config()
    title = ACTION_TYPE_TOGGLE_KEYS.get(action_key, "Batterie-Aktion beenden")
    # Wie die Konfigurationsseite (app.js: Standard "direct", solange nichts gewaehlt ist) - nicht _battery_control_variant,
    # dessen Standard "ha_automation" ist: sonst wuerde der Button einer sichtbar auf "direkt" stehenden Steuerung die Automation testen.
    if (config.get("controlVariant", {}) or {}).get(action_key) == "ha_automation":
        test_log(f"Teste „{title}“ (Variante Home-Assistant-Automation) – was die Automation danach tut, kann Shyft nicht prüfen.")
        try:
            message, partial = _test_battery_automation(action_key, config)
            for label in _battery_test_problem_labels(action_key):
                _note_action_outcome(label, "getestet", None)
            test_log(message + ".", "warn" if partial else "ok")
            return jsonify({"success": True, "partial": partial, "message": message})
        except _TestCancelled:
            test_log("Test abgebrochen.", "warn")
            return jsonify({"success": False, "cancelled": True, "message": "Test abgebrochen"})
        except Exception as e:
            print(f"[Shyft] Batterie-Automations-Test '{action_key}' fehlgeschlagen (Version {VERSION}):", repr(e))
            test_log(f"Test fehlgeschlagen: {e}", "error")
            return jsonify({"success": False, "message": str(e)}), 500
    test_log(f"Teste „{title}“ (direkte Entitäts-Steuerung) – dieselbe Logik wie bei einer echten Aktion, ohne Push-Benachrichtigung.")
    pre_test_state = _capture_battery_pre_test_state(config, action_key)
    try:
        if action_key in ("battery_grid_charge", "battery_charge_shift_pv_surplus"):
            test_log(f"Testwert für das Ladelimit: {BATTERY_DIRECT_TEST_TARGET_KW} kW")
        execute_battery_direct(action_key, "getestet", BATTERY_DIRECT_TEST_TARGET_KW, config,
                                retry_timeout_seconds=BATTERY_DIRECT_TEST_TIMEOUT_SECONDS, notify_on_failure=False)
        for label in _battery_test_problem_labels(action_key):
            _note_action_outcome(label, "getestet", None)
        test_log("Alle Werte wurden von den Entitäten übernommen.", "ok")
        return jsonify({"success": True, "values": _battery_direct_field_values(config, action_key)})
    except _TestCancelled:
        test_log("Test abgebrochen.", "warn")
        return jsonify({"success": False, "cancelled": True, "message": "Test abgebrochen", "values": _battery_direct_field_values(config, action_key)})
    except Exception as e:
        print(f"[Shyft] Batterie-Test '{action_key}' fehlgeschlagen (Version {VERSION}):", repr(e))
        test_log(f"Test fehlgeschlagen: {e}", "error")
        return jsonify({"success": False, "message": str(e), "values": _battery_direct_field_values(config, action_key)}), 500
    finally:
        _revert_battery_test_after_delay(pre_test_state)


# Notification types the user can toggle in the "Benachrichtigungen" config section - extend this
# dict as new types are added, the frontend renders one toggle row per entry. Rein dokumentarisch -
# das Frontend (www/app.js, NOTIFICATION_TYPES) haelt seine eigene Kopie, beide muessen synchron
# gehalten werden. "action_start_end" und "action_start_end_errors_only" schliessen sich in der UI
# gegenseitig aus (siehe NOTIFICATION_TYPE_EXCLUSIVE_PAIRS in app.js) - siehe notify_action_event
# fuer die Backend-Seite dieser Unterscheidung.
NOTIFICATION_TYPES = {
    "action_start_end": "Aktionen starten / beenden (alle)",
    "action_start_end_errors_only": "Aktionen starten / beenden (nur bei Fehlern)",
    "device_status_deviation": "Geräteverhalten abweichend von Shyft-Steuerung",
    "charge_announcement": "Geplante Ladevorgänge ankündigen",
}

# Aktionstypen the addon controls directly (writes the mapped entity itself), no user-side
# automation needed - mirrors AUTO_MANAGED_CONTROLS in www/app.js. "number" controls go through
# an auto-managed script (like a Home Assistant blueprint, but generated and kept in sync by the
# addon); "switch" controls are turned on/off directly, no script involved.
AUTO_MANAGED_CONTROLS = {
    "heating_target_temp": {
        "type": "number",
        "sensor_field": "heatpump_heating_target_temp_normal",
        "actor_key": "heating_target_temp",
        "script_id": HEATING_TARGET_TEMP_SCRIPT_ID,
        "script_alias": "Shyft: Heizung Soll-Temperatur",
        "field_label": "Zieltemperatur",
        "field_description": "Die von Shyft berechnete Soll-Temperatur in °C.",
        "min": 0, "max": 100, "step": 0.1,
        # An das Geraet geht nur ein ganzzahliger Sollwert (nicht jede Integration nimmt Nachkommastellen an);
        # die Optimierung selbst arbeitet weiter mit der konfigurierten Solltemperatur inkl. Nachkommastelle.
        "round_to_integer": True,
    },
    "pv_feed_in_limit": {
        "type": "number",
        "sensor_field": "photovoltaic_feed_in_limit_entity",
        "actor_key": "pv_feed_in_limit",
        "script_id": "shyft_pv_feed_in_limit",
        "script_alias": "Shyft: PV-Einspeisung begrenzen",
        "field_label": "Einspeiselimit",
        "field_description": "Das von Shyft berechnete Einspeiselimit.",
        "min": 0, "max": 100000, "step": 1,
    },
    "consumption_limit_14a": {
        "type": "number",
        "sensor_field": "photovoltaic_consumption_limit_entity",
        "actor_key": "consumption_limit_14a",
        "script_id": "shyft_consumption_limit_14a",
        "script_alias": "Shyft: Verbrauch begrenzen (§14a)",
        "field_label": "Verbrauchslimit",
        "field_description": "Das von Shyft berechnete Verbrauchslimit gemäß §14a EnWG.",
        "min": 0, "max": 100000, "step": 1,
    },
    "consumer_on_off": {
        "type": "switch",
        "sensor_field": SONSTIGER_VERBRAUCHER_ENTITIES_KEY,
        "actor_keys": ["consumer_on", "consumer_off"],
    },
}

# These two have no direct-entity-control alternative (mirrors automationOnly in
# AUTO_MANAGED_CONTROLS in www/app.js, which also removed their sensorField/config UI) - always
# resolves to "ha_automation" below regardless of what's stored under controlVariant, so a stale
# "direct" value from before this change (or simply never having been set) can't make
# execute_auto_managed_action try to use the now-nonexistent sensor_field entity.
AUTOMATION_ONLY_CONTROL_KEYS = {"pv_feed_in_limit", "consumption_limit_14a"}


def resolve_control_variant(control_key, config):
    "Single place that decides 'direct' vs 'ha_automation' for an AUTO_MANAGED_CONTROLS entry - see AUTOMATION_ONLY_CONTROL_KEYS."
    if control_key in AUTOMATION_ONLY_CONTROL_KEYS:
        return "ha_automation"
    return config.get("controlVariant", {}).get(control_key, "direct")

# Reverse lookup from shyft-power's "Action Name" to the auto-managed control that handles it,
# derived from ACTION_TYPE_TOGGLE_KEYS so the Action Name string lives in exactly one place.
# consumer_off is intentionally absent from ACTION_TYPE_TOGGLE_KEYS (see there), so it's covered
# implicitly: "Verbraucher an" is the single Action Name shyft-power uses for the whole lifecycle
# of that Aktionstyp, start and end alike (see process_shyft_actions).
def _build_action_name_to_control_key():
    result = {}
    for control_key, control in AUTO_MANAGED_CONTROLS.items():
        for actor_key in control.get("actor_keys") or [control.get("actor_key")]:
            action_name = ACTION_TYPE_TOGGLE_KEYS.get(actor_key)
            if action_name:
                result[action_name] = control_key
    return result


ACTION_NAME_TO_CONTROL_KEY = _build_action_name_to_control_key()


def is_action_type_enabled(config, action_name):
    "Addon-side replacement for shyft-power's own '(deaktiviert)' status suffix - the per-Aktionstyp toggle decides, not shyft-power."
    actor_key = ACTION_NAME_TO_ACTOR_KEY.get(action_name)
    if actor_key is None:
        return True
    return config.get("actionTypeEnabled", {}).get(actor_key, True)


def notify_action_event(config, action, verb, is_error=False):
    """Sends an optional push notification (e.g. 'gestartet'/'beendet'/'Fehler beim ...') if the
    user configured a phone target. Two mutually exclusive (UI-enforced) toggles decide whether
    it's actually sent: "action_start_end" ('alle', default an - jedes Start/Ende, Fehler
    eingeschlossen) und "action_start_end_errors_only" ('nur bei Fehlern', default aus - nur
    Fehlschlaege). is_error=True nur fuer echte Fehlschlaege setzen (siehe _fail_action)."""
    notifications_enabled = config.get("notificationsEnabled", {})
    send_all = notifications_enabled.get("action_start_end", True)
    send_errors_only = notifications_enabled.get("action_start_end_errors_only", False)
    if not (send_all or (is_error and send_errors_only)):
        return
    target = config.get("notificationTargets", {}).get("phone", "")
    if not target:
        return
    label = action.get("Action Name", "?")
    try:
        homeassistant_adapter.send_notification(target, f"Shyft-Aktion {verb}: {label}")
    except Exception as e:
        print(f"[Shyft] Benachrichtigung fehlgeschlagen: {e!r}")


# ============================================================================
# Geplante Ladevorgaenge ankuendigen (Benachrichtigungs-Toggle "charge_announcement", Standard aus):
#   - Um 6 und 18 Uhr (lokal, siehe announce_planned_charges_periodically) sowie sofort beim Wechsel des optionalen
#     Sensors "Auto - Zuhause?" auf "Zuhause" (siehe _on_car_home_live_update) eine Nachricht, wenn in den naechsten
#     CHARGE_ANNOUNCEMENT_HORIZON_HOURS Stunden eine "Auto laden"-Aktion geplant ist, das Auto NICHT eingesteckt ist und
#     (falls der Sensor zugeordnet ist) nicht abwesend ist. Jede Ladung wird nur EINMAL angekuendigt, keine Erinnerung.
#   - Aendert sich eine angekuendigte, noch nicht gestartete Ladung (verschoben/abgesagt), geht nach dem naechsten
#     Optimierungslauf eine Update-Nachricht raus (siehe update_charge_announcements).
# ============================================================================

CHARGE_ANNOUNCEMENT_PATH = "/data/charge_announcements.json"
CHARGE_ANNOUNCEMENT_HORIZON_HOURS = 12
CHARGE_ANNOUNCEMENT_HOURS_LOCAL = (6, 18)
# Verschiebung erst ab dieser Abweichung des Startzeitpunkts melden (Rundungs-/Lauf-Rauschen ignorieren).
CHARGE_ANNOUNCEMENT_MOVE_TOLERANCE_MS = 30 * 60 * 1000
# Nach einer Ankunft zu Hause wird die Neu-Optimierung abgewartet: neue Ladungen, die erst dann im Plan stehen, werden noch angekuendigt.
CHARGE_ANNOUNCEMENT_ARRIVAL_WINDOW_SECONDS = 2 * 3600
_charge_announcement_lock = threading.RLock()
_charge_announcement_arrival = {"until": 0.0}


def _read_announced_charges():
    "Bereits angekuendigte Ladevorgaenge: [{startMs, endMs, kwh}]"
    try:
        with open(CHARGE_ANNOUNCEMENT_PATH, "r") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _write_announced_charges(blocks):
    try:
        with open(CHARGE_ANNOUNCEMENT_PATH, "w") as f:
            json.dump(blocks, f)
    except Exception as e:
        print("[Shyft] Ladevorgang-Ankuendigungen konnten nicht gespeichert werden:", repr(e))


def _charge_blocks(statuses):
    """Zusammenhaengende 'Auto laden'-Aktionen (Stunde fuer Stunde geplant bzw. verlaengert) als Bloecke
    [{startMs, endMs, kwh, savings}], nach Start sortiert. Nur Aktionen mit einem der Status in statuses, die nicht per Steuerungs-Schalter
    deaktiviert sind ("no, deactivated"). savings ist None, wenn keine der Aktionen eine Ersparnis hat."""
    actions = [
        a for a in _read_computed_actions()
        if a.get("Action Name") == EV_CHARGE_ACTION_NAME
        and (a.get("Status") or "").lower() in statuses
        and a.get("Date Start") is not None and a.get("Date End") is not None
        and a.get("Execution Status") != "no, deactivated"
    ]
    actions.sort(key=lambda a: a["Date Start"])
    blocks = []
    for a in actions:
        savings = a.get("Savings")
        if blocks and a["Date Start"] <= blocks[-1]["endMs"]:
            block = blocks[-1]
            block["endMs"] = max(block["endMs"], a["Date End"])
            block["kwh"] += _safe_float(a.get("Energy (electr)"))
            if savings is not None:
                block["savings"] = (block["savings"] or 0.0) + _safe_float(savings)
        else:
            blocks.append({"startMs": a["Date Start"], "endMs": a["Date End"], "kwh": _safe_float(a.get("Energy (electr)")),
                           "savings": None if savings is None else _safe_float(savings)})
    return blocks


def _blocks_overlap(a, b):
    return a["startMs"] <= b["endMs"] and a["endMs"] >= b["startMs"]


def _send_phone_notification(config, message):
    "True, wenn die Nachricht verschickt wurde; False ohne Zielgeraet oder bei Fehler (der Aufrufer wiederholt es dann beim naechsten Anlass)."
    target = (config.get("notificationTargets") or {}).get("phone", "")
    if not target:
        return False
    try:
        homeassistant_adapter.send_notification(target, message)
        return True
    except Exception as e:
        print("[Shyft] Benachrichtigung fehlgeschlagen:", repr(e))
        return False


def _format_local_time(ms):
    return datetime.fromtimestamp(ms / 1000, get_ha_timezone()).strftime("%H:%M")


def _format_decimal(value, digits):
    return f"{value:.{digits}f}".replace(".", ",")


def _charge_announcement_enabled(config):
    return bool((config.get("notificationsEnabled") or {}).get("charge_announcement", False))


def announce_planned_charges(config=None, reason="geplant"):
    """Schickt die Ankuendigung 'Verbinde dein Fahrzeug, geplante Ladung: ...' fuer alle in den naechsten
    CHARGE_ANNOUNCEMENT_HORIZON_HOURS geplanten, noch nicht angekuendigten Ladevorgaenge - aber nur, wenn das Auto sicher NICHT eingesteckt ist
    und nicht abwesend ist (Sensor 'Auto - Zuhause?'; ohne Sensor/bei unbekanntem Zustand wird nicht gebremst). True, wenn eine Nachricht rausging."""
    with _charge_announcement_lock:
        config = config or _read_current_config()
        if not _charge_announcement_enabled(config) or is_demo_mode():
            return False
        # Nur ein sicher als "nicht eingesteckt" erkannter Wallbox-Zustand zaehlt (unbekannt/nicht zugeordnet: nichts senden).
        wallbox_entity = (config.get("sensorMappings") or {}).get("wallbox_plugged", "")
        if not wallbox_entity:
            return False
        try:
            plugged = classify_wallbox_connection_state(homeassistant_adapter.load_entity_state(wallbox_entity).state, config)
        except Exception:
            return False
        if plugged is not False:
            return False
        if read_car_home_state(config) is False:
            return False  # Auto ist unterwegs - die Nachricht kommt, sobald es nach Hause kommt (siehe _on_car_home_live_update)

        now_ms = time.time() * 1000
        horizon_ms = now_ms + CHARGE_ANNOUNCEMENT_HORIZON_HOURS * 3600 * 1000
        announced = [a for a in _read_announced_charges() if a.get("endMs", 0) > now_ms]
        new_blocks = [
            b for b in _charge_blocks(("geplant",))
            if now_ms < b["startMs"] <= horizon_ms and not any(_blocks_overlap(b, a) for a in announced)
        ]
        if not new_blocks:
            return False

        kwh = sum(b["kwh"] for b in new_blocks)
        savings_values = [b["savings"] for b in new_blocks if b["savings"] is not None]
        savings = sum(savings_values) if savings_values else None
        message = f"Verbinde dein Fahrzeug, geplante Ladung: {_format_decimal(kwh, 1)} kWh um {_format_local_time(new_blocks[0]['startMs'])} Uhr."
        if savings is not None and savings > 0:
            message += f" Ersparnis: {_format_decimal(savings, 2)} €"
        if not _send_phone_notification(config, message):
            return False
        _write_announced_charges(announced + [{"startMs": b["startMs"], "endMs": b["endMs"], "kwh": b["kwh"]} for b in new_blocks])
        print(f"[Shyft] Ladevorgang angekuendigt ({reason}): {message}")
        return True


def update_charge_announcements(config=None):
    """Gleicht die angekuendigten, noch nicht gestarteten Ladevorgaenge mit dem aktuellen Plan ab (nach jedem Optimierungslauf) und schickt
    'Ladevorgang auf HH:MM Uhr verschoben' bzw. 'Ladevorgang abgesagt'. Verschwindet eine Ladung, gilt sie als verschoben, wenn eine noch nicht
    angekuendigte Ladung vergleichbarer Menge (mind. die halbe kWh) im Abstand von hoechstens CHARGE_ANNOUNCEMENT_HORIZON_HOURS dazu geplant ist,
    sonst als abgesagt. Gestartete Ladungen bleiben unveraendert bis zu ihrem Ende. Danach, falls das Auto gerade zu Hause angekommen ist,
    noch einmal die Ankuendigung neu geplanter Ladungen."""
    with _charge_announcement_lock:
        config = config or _read_current_config()
        if is_demo_mode():
            return
        if not _charge_announcement_enabled(config):
            if _read_announced_charges():
                _write_announced_charges([])
            return
        now_ms = time.time() * 1000
        announced = [a for a in _read_announced_charges() if a.get("endMs", 0) > now_ms]
        current = _charge_blocks(("geplant", "aktiv"))
        claimed = set()
        result = []
        pending = []

        for a in announced:
            if a["startMs"] <= now_ms:
                result.append(a)  # laeuft bereits - keine Updates mehr
                continue
            match_index = next((i for i, b in enumerate(current) if i not in claimed and _blocks_overlap(a, b)), None)
            if match_index is None:
                pending.append(a)
                continue
            claimed.add(match_index)
            match = current[match_index]
            if abs(match["startMs"] - a["startMs"]) >= CHARGE_ANNOUNCEMENT_MOVE_TOLERANCE_MS:
                message = f"Ladevorgang auf {_format_local_time(match['startMs'])} Uhr verschoben"
                if not _send_phone_notification(config, message):
                    result.append(a)  # beim naechsten Lauf erneut versuchen
                    continue
                print("[Shyft] Ladevorgang-Update:", message)
            result.append({"startMs": match["startMs"], "endMs": match["endMs"], "kwh": match["kwh"]})

        for a in pending:
            candidates = [
                (abs(b["startMs"] - a["startMs"]), i) for i, b in enumerate(current)
                if i not in claimed and b["startMs"] > now_ms
                and abs(b["startMs"] - a["startMs"]) <= CHARGE_ANNOUNCEMENT_HORIZON_HOURS * 3600 * 1000
                and b["kwh"] >= 0.5 * a.get("kwh", 0)
                and not any(_blocks_overlap(b, other) for other in announced if other is not a)
            ]
            if candidates:
                _, i = min(candidates)
                claimed.add(i)
                b = current[i]
                message = f"Ladevorgang auf {_format_local_time(b['startMs'])} Uhr verschoben"
                replacement = {"startMs": b["startMs"], "endMs": b["endMs"], "kwh": b["kwh"]}
            else:
                message = "Ladevorgang abgesagt"
                replacement = None
            if not _send_phone_notification(config, message):
                result.append(a)  # beim naechsten Lauf erneut versuchen
                continue
            print("[Shyft] Ladevorgang-Update:", message)
            if replacement:
                result.append(replacement)

        _write_announced_charges(result)

        if time.time() < _charge_announcement_arrival["until"]:
            announce_planned_charges(config, reason="Ankunft")


def announce_planned_charges_periodically():
    "Stuendlicher Job (Minute 0): schickt die Ankuendigung nur zu den Uhrzeiten CHARGE_ANNOUNCEMENT_HOURS_LOCAL der (von Home Assistant konfigurierten) lokalen Zeit."
    if _local_now().hour not in CHARGE_ANNOUNCEMENT_HOURS_LOCAL:
        return
    try:
        announce_planned_charges(reason="Uhrzeit")
    except Exception as e:
        print("[Shyft] Ladevorgang-Ankuendigung fehlgeschlagen:", repr(e))


# ============================================================================
# Geraeteverhalten abweichend von Shyft-Steuerung: vergleicht bei jedem 15-Minuten-Poll (siehe
# process_shyft_actions) die tatsaechlichen Home-Assistant-Werte gegen das, was Shyft gerade
# befiehlt (eine aktive Aktion) bzw. befehlen wuerde, wenn KEINE Aktion des jeweiligen Typs laeuft
# (Ruhezustand) - deckt beide Faelle ab:
#   1. Eine Aktion IST aktiv, aber das Geraet zeigt nicht den befohlenen Wert (z.B. Wallbox laedt
#      trotz "Auto laden" nicht).
#   2. KEINE Aktion ist aktiv, aber das Geraet steht trotzdem in einem Zustand, den nur eine Aktion
#      haette setzen duerfen (z.B. Entladeleistung auf 0, obwohl "Batterie-Entladen verschieben"
#      nicht laeuft - der urspruengliche Nutzer-Bugreport fuer dieses Feature).
# Nur fuer "direct"-gesteuerte Aktionstypen moeglich - bei der "ha_automation"-Variante schreibt eine
# externe Automation die Entitaet, das Addon kennt deren Zielwert nicht und kann nichts vergleichen.
# Jeder gepruefte Wert bekommt eine eigene, stabile problem_registry-ID (dashboard-sichtbar,
# unabhaengig von den Benachrichtigungs-Einstellungen - wie bei Aktionsfehlern); eine Push-
# Benachrichtigung geht nur beim UEBERGANG "kein Problem" -> "Problem" raus, nicht bei jedem
# erneuten Poll waehrend die Abweichung bestehen bleibt.
# ============================================================================

# Wie lange eine Aktion schon aktiv sein bzw. eine vorherige Aktion schon beendet sein muss, bevor
# ihr Zielwert/Ruhezustand ueberhaupt verglichen wird - frisch gestartete/beendete Aktionen werden
# zwar schon beim Start/Ende write-verifiziert (siehe _write_and_verify_battery_entity), aber nicht
# jeder Aktionstyp hat diese Absicherung (z.B. Wallbox-Ladeleistung baut sich erst ueber mehrere
# Minuten auf) - ohne Karenzzeit koennte der allererste Poll nach Start/Ende faelschlich anschlagen.
DEVICE_DEVIATION_GRACE_MINUTES = 20
BATTERY_DEVIATION_TOLERANCE_KW = 0.15
HEATING_TARGET_TEMP_DEVIATION_TOLERANCE_C = 1.0
DHW_TARGET_TEMP_DEVIATION_TOLERANCE_C = 4.0


def _device_deviation_problem_id(key):
    return f"device_deviation:{key}"


def _notify_device_deviation(key, message, config):
    "Registriert ein Geraeteverhalten-Abweichungs-Problem (Dashboard-Problemliste, immer, unabhaengig von Benachrichtigungs-Einstellungen) - schickt zusaetzlich eine Push-Benachrichtigung, aber nur beim Uebergang von 'kein Problem' zu 'Problem' (kein Spam bei jedem 15-Minuten-Poll, solange die Abweichung bestehen bleibt)."
    problem_id = _device_deviation_problem_id(key)
    was_active = problem_registry.is_active(problem_id)
    problem_registry.register(problem_id, message)
    if was_active:
        return
    if not config.get("notificationsEnabled", {}).get("device_status_deviation", True):
        return
    target = config.get("notificationTargets", {}).get("phone", "")
    if not target:
        return
    try:
        homeassistant_adapter.send_notification(target, message)
    except Exception as e:
        print("[Shyft] Benachrichtigung (Geraeteverhalten abweichend) fehlgeschlagen:", repr(e))


def _clear_device_deviation(key):
    problem_registry.clear(_device_deviation_problem_id(key))


def _active_computed_action(computed_actions, action_name):
    "Die aktuell 'aktiv' laufende Aktion mit diesem Action Name, sonst None (es kann nie mehr als eine gleichzeitig aktiv geben)."
    for a in computed_actions:
        if a.get("Action Name") == action_name and (a.get("Status") or "").lower() == "aktiv":
            return a
    return None


def _most_recent_action_end_ms(computed_actions, action_names):
    "Das juengste 'Date End' unter allen (jeden Status) Aktionen mit einem dieser Action Names - Anker fuer die Ruhezustand-Karenzzeit, damit der Ruhezustand-Vergleich nicht direkt nach einem Ende anschlaegt, waehrend der Reset noch propagiert."
    ends = [a.get("Date End") for a in computed_actions if a.get("Action Name") in action_names and a.get("Date End") is not None]
    return max(ends) if ends else None


def _check_numeric_deviation(key, expected, live, tolerance, message, config):
    "Gemeinsame Vergleichslogik fuer alle numerischen Geraeteverhalten-Checks - expected/live None (nicht ermittelbar) loescht nur, ohne ein neues Problem anzulegen."
    if expected is None or live is None:
        _clear_device_deviation(key)
        return
    if abs(live - expected) > tolerance:
        _notify_device_deviation(key, message, config)
    else:
        _clear_device_deviation(key)


def _check_raw_state_deviation(key, expected, live, message, config):
    if expected is None or live is None:
        _clear_device_deviation(key)
        return
    if live != expected:
        _notify_device_deviation(key, message, config)
    else:
        _clear_device_deviation(key)


def check_device_status_deviation(config):
    """Vergleicht bei jedem 15-Minuten-Poll (siehe process_shyft_actions) die tatsaechlichen
    Home-Assistant-Werte gegen das, was Shyft gerade befiehlt bzw. befehlen wuerde, wenn keine
    Aktion laeuft - siehe Modul-Kommentar oben fuer die Details. Deckt ab: Batterie (Ladeleistungs-
    limit, Entladeleistungslimit, Modus - je "direct"-gesteuert), Sonstiger Verbraucher (Schalter,
    "direct"), Heizung Soll-Temperatur (nur waehrend aktiv, "direct"), Warmwasser-Solltemperatur-
    Boost (nur waehrend "Warmwasser" aktiv, sofern eine Solltemperatur-Entitaet zugeordnet ist) und
    Auto laden (nur waehrend aktiv: fliesst ueberhaupt Ladestrom, unabhaengig vom exakten Zielwert -
    die PV-Ueberschuss-Korrektur macht einen exakten Soll/Ist-Vergleich sonst unzuverlaessig)."""
    now_ms = time.time() * 1000
    grace_ms = DEVICE_DEVIATION_GRACE_MINUTES * 60000
    computed_actions = _read_computed_actions()
    integration_mappings = config.get("integrationMappings", {}) or {}

    def configured(section_key):
        return bool(integration_mappings.get(section_key))

    def past_grace(action):
        start = action.get("Date Start")
        return start is not None and (now_ms - start) >= grace_ms

    # Ruhezustand-Erwartung ("Shyft erwartet off/Eigenverbrauch/...") gibt es erst, wenn shyft-power das Geraet ueberhaupt schon
    # gesteuert haben kann - ohne je empfangene Optimierung existieren keine Aktionen, und "keine Aktion aktiv" waere sonst
    # faelschlich "soll aus", obwohl nie etwas befohlen wurde (z.B. der Verbraucher laeuft von Hand).
    optimization_received = _has_received_optimization()

    def baseline_ok(action_names):
        "True, wenn KEINE dieser Aktionsarten gerade aktiv ist UND keine von ihnen innerhalb der Karenzzeit geendet hat - und shyft schon mindestens eine Optimierung empfangen hat."
        if not optimization_received:
            return False
        if any(_active_computed_action(computed_actions, name) is not None for name in action_names):
            return False
        recent_end = _most_recent_action_end_ms(computed_actions, action_names)
        return recent_end is None or (now_ms - recent_end) >= grace_ms

    # --- Batterie: Ladeleistungslimit, Entladeleistungslimit, Modus (nur "direct"-gesteuert) ---
    if configured("batterie"):
        grid_charge = _active_computed_action(computed_actions, BATTERY_GRID_CHARGE_ACTION_NAME)
        charge_shift = _active_computed_action(computed_actions, BATTERY_CHARGE_SHIFT_ACTION_NAME)
        discharge_shift = _active_computed_action(computed_actions, BATTERY_DISCHARGE_SHIFT_ACTION_NAME)
        # Nur Aktionstypen mit eingeschaltetem Toggle werden ueberwacht: bei einem ausgeschalteten wird
        # nie etwas ans Geraet geschrieben (Execution Status "no, deactivated"), eine Abweichung vom
        # Plan-Zielwert waere dort der Normalfall, kein Fehler.
        grid_charge_direct = (_battery_control_variant(config, "battery_grid_charge") == "direct"
                              and is_action_type_enabled(config, BATTERY_GRID_CHARGE_ACTION_NAME))
        charge_shift_direct = (_battery_control_variant(config, "battery_charge_shift_pv_surplus") == "direct"
                               and is_action_type_enabled(config, BATTERY_CHARGE_SHIFT_ACTION_NAME))
        discharge_shift_direct = (_battery_control_variant(config, "battery_discharge_shift") == "direct"
                                  and is_action_type_enabled(config, BATTERY_DISCHARGE_SHIFT_ACTION_NAME))
        max_charge_kw = config.get("batteryMaxChargeKw")
        try:
            max_charge_kw = float(max_charge_kw) if max_charge_kw not in (None, "") else None
        except (TypeError, ValueError):
            max_charge_kw = None

        # Ladeleistungslimit (Netzladen): von "Batterie netzladen" auf deren Target Value gesetzt,
        # sonst (Ruhezustand) auf batteryMaxChargeKw. Eigene, unabhaengige Entitaet seit der
        # Trennung von der PV-Ueberschuss-Begrenzung (Nutzer-Vorgabe: manche Wechselrichter haben
        # dafuer zwei getrennte Steuerungen) - der Ruhezustand-Vergleich braucht deshalb nur noch
        # Rueckschluesse aus "Batterie netzladen" selbst, nicht mehr zusaetzlich aus der (jetzt
        # komplett getrennten) PV-Ueberschuss-Verschiebung.
        # Haben Netzladen und PV-Ueberschuss-Begrenzung dieselbe Entitaet (z.B. SolarEdge: nur EIN "Storage Charge Limit"), schreiben beide
        # Aktionen dorthin - dann gibt es nur EINEN erwarteten Wert, abhaengig davon, welche der beiden gerade laeuft (siehe unten). Zwei getrennte
        # Pruefungen widersprachen sich sonst zwangslaeufig: waehrend "Batterie netzladen" 1,2 kW setzt, erwartete die PV-Ueberschuss-Pruefung
        # (keine solche Aktion aktiv) den Ruhewert 5 kW -> dauerhafte Fehlmeldung "Limit ist bei 1,2 kW, erwartet 5 kW".
        sensor_mappings = config.get("sensorMappings", {}) or {}
        charge_entity = sensor_mappings.get("battery_charge_limit_current")
        shared_charge_limit = bool(charge_entity) and charge_entity == sensor_mappings.get("battery_charge_limit_current_pv_surplus")
        expected_charge_kw = None
        if shared_charge_limit:
            writers = [a for a, direct in ((grid_charge, grid_charge_direct), (charge_shift, charge_shift_direct)) if a is not None and direct]
            if len(writers) == 1:
                if past_grace(writers[0]):
                    expected_charge_kw = writers[0].get("Target Value")
            elif (not writers and (grid_charge_direct or charge_shift_direct) and max_charge_kw is not None
                  and baseline_ok((BATTERY_GRID_CHARGE_ACTION_NAME, BATTERY_CHARGE_SHIFT_ACTION_NAME))):
                expected_charge_kw = _rest_limit_kw(config, "battery_charge_limit_current", max_charge_kw)
            # (zwei gleichzeitig aktive Schreiber: welcher zuletzt gewonnen hat, ist offen - kein Vergleich)
        elif grid_charge is not None and grid_charge_direct:
            if past_grace(grid_charge):
                expected_charge_kw = grid_charge.get("Target Value")
        elif grid_charge_direct and max_charge_kw is not None and baseline_ok((BATTERY_GRID_CHARGE_ACTION_NAME,)):
            expected_charge_kw = _rest_limit_kw(config, "battery_charge_limit_current", max_charge_kw)
        live_charge_kw = _read_mapped_numeric(config, "battery_charge_limit_current")
        _check_numeric_deviation(
            "battery_charge_limit", expected_charge_kw, live_charge_kw,
            BATTERY_DEVIATION_TOLERANCE_KW,
            f"Batterie-Ladeleistungslimit (Netzladen) weicht ab: Shyft erwartet {expected_charge_kw} kW, gemessen werden {live_charge_kw} kW.",
            config,
        )

        # Ladeleistungslimit (PV-Ueberschuss): von "Batterie-Laden verschieben (PV-Ueberschuss)" auf
        # deren (kleinen) Target Value gesetzt, sonst (Ruhezustand) auf batteryMaxChargeKw - eigene
        # Entitaet, siehe oben.
        expected_pv_surplus_charge_kw = None
        if shared_charge_limit:
            _clear_device_deviation("battery_charge_limit_pv_surplus")  # gleiche Entitaet - mit der Netzladen-Pruefung oben abgedeckt
        else:
            if charge_shift is not None and charge_shift_direct:
                if past_grace(charge_shift):
                    expected_pv_surplus_charge_kw = charge_shift.get("Target Value")
            elif charge_shift_direct and max_charge_kw is not None and baseline_ok((BATTERY_CHARGE_SHIFT_ACTION_NAME,)):
                expected_pv_surplus_charge_kw = _rest_limit_kw(config, "battery_charge_limit_current_pv_surplus", max_charge_kw)
            live_pv_surplus_charge_kw = _read_mapped_numeric(config, "battery_charge_limit_current_pv_surplus")
            _check_numeric_deviation(
                "battery_charge_limit_pv_surplus", expected_pv_surplus_charge_kw, live_pv_surplus_charge_kw,
                BATTERY_DEVIATION_TOLERANCE_KW,
                f"Batterie-Ladeleistungslimit (PV-Überschuss) weicht ab: Shyft erwartet {expected_pv_surplus_charge_kw} kW, gemessen werden {live_pv_surplus_charge_kw} kW.",
                config,
            )

        # Entladeleistungslimit: von "Batterie-Entladen verschieben" auf 0 gesetzt, sonst
        # (Ruhezustand) auf batteryMaxChargeKw.
        expected_discharge_kw = None
        if discharge_shift is not None and discharge_shift_direct:
            if past_grace(discharge_shift):
                expected_discharge_kw = 0.0
        elif discharge_shift_direct and max_charge_kw is not None and baseline_ok((BATTERY_DISCHARGE_SHIFT_ACTION_NAME,)):
            expected_discharge_kw = _rest_limit_kw(config, "battery_discharge_limit_current", max_charge_kw)
        live_discharge_kw = _read_mapped_numeric(config, "battery_discharge_limit_current")
        _check_numeric_deviation(
            "battery_discharge_limit", expected_discharge_kw, live_discharge_kw,
            BATTERY_DEVIATION_TOLERANCE_KW,
            f"Batterie-Entladeleistungslimit weicht ab: Shyft erwartet {expected_discharge_kw} kW, gemessen werden {live_discharge_kw} kW.",
            config,
        )

        # Modus: "Netzladen" waehrend "Batterie netzladen" aktiv, "Eigenverbrauch" waehrend
        # "Batterie-Laden verschieben (PV-Ueberschuss)" aktiv ODER im Ruhezustand (auch
        # "Batterie-Aktion beenden" setzt denselben Eigenverbrauchs-Modus, siehe execute_battery_direct
        # - deckungsgleich mit dem Ruhezustand, daher keine eigene Fallunterscheidung dafuer noetig).
        netzladen_mode = config.get("batteryModeNetzladenValue")
        self_consumption_mode = config.get("batteryModeSelfConsumptionValue")
        expected_mode = None
        if grid_charge is not None and grid_charge_direct and netzladen_mode:
            if past_grace(grid_charge):
                expected_mode = netzladen_mode
        elif charge_shift is not None and charge_shift_direct and self_consumption_mode:
            if past_grace(charge_shift):
                expected_mode = self_consumption_mode
        elif grid_charge_direct and self_consumption_mode and baseline_ok(
                (BATTERY_GRID_CHARGE_ACTION_NAME, BATTERY_CHARGE_SHIFT_ACTION_NAME, BATTERY_DISCHARGE_SHIFT_ACTION_NAME)):
            expected_mode = self_consumption_mode
        live_mode = _read_mapped_raw_state(config, "battery_storage_command_mode")
        _check_raw_state_deviation(
            "battery_mode", expected_mode, live_mode,
            f"Batterie-Modus weicht ab: Shyft erwartet '{expected_mode}', gemessen wird '{live_mode}'.",
            config,
        )
    else:
        for key in ("battery_charge_limit", "battery_charge_limit_pv_surplus", "battery_discharge_limit", "battery_mode"):
            _clear_device_deviation(key)

    # --- Sonstiger Verbraucher: Schalter an/aus (nur "direct"-gesteuert) ---
    if configured("sonstiger_verbraucher") and resolve_control_variant("consumer_on_off", config) == "direct"             and is_action_type_enabled(config, OD_ACTION_NAME):
        od_action = _active_computed_action(computed_actions, OD_ACTION_NAME)
        expected_switch_state = None
        if od_action is not None:
            if past_grace(od_action):
                expected_switch_state = "on"
        elif baseline_ok((OD_ACTION_NAME,)):
            expected_switch_state = "off"
        # Alle Verbraucher zusammen: "on" nur, wenn ALLE an sind (siehe _sonstiger_verbraucher_status).
        live_on = _sonstiger_verbraucher_status(config)["on"]
        live_switch_state = None if live_on is None else ("on" if live_on else "off")
        _check_raw_state_deviation(
            "sonstiger_verbraucher", expected_switch_state, live_switch_state,
            f"'Sonstiger Verbraucher' weicht ab: Shyft erwartet '{expected_switch_state}', gemessen wird '{live_switch_state}'.",
            config,
        )
    else:
        _clear_device_deviation("sonstiger_verbraucher")

    # --- Heizung Soll-Temperatur: nur waehrend aktiv (kein sinnvoller Ruhezustand-Wert bekannt) ---
    if configured("waermepumpe") and not heating_rod_active(config) and resolve_control_variant("heating_target_temp", config) == "direct"             and is_action_type_enabled(config, HEIZUNG_ACTION_NAME):
        heizung_action = _active_computed_action(computed_actions, HEIZUNG_ACTION_NAME)
        expected_temp = heizung_action.get("Target Value") if heizung_action is not None and past_grace(heizung_action) else None
        live_heizung_temp = _read_mapped_numeric(config, "heatpump_heating_target_temp_normal")
        _check_numeric_deviation(
            "heizung_soll_temp", expected_temp, live_heizung_temp,
            HEATING_TARGET_TEMP_DEVIATION_TOLERANCE_C,
            f"Heizungs-Solltemperatur weicht ab: Shyft erwartet {expected_temp} °C, gemessen werden {live_heizung_temp} °C.",
            config,
        )
    else:
        _clear_device_deviation("heizung_soll_temp")

    # --- Warmwasser-Solltemperatur-Boost: nur waehrend "Warmwasser" aktiv, nur wenn eine
    # Solltemperatur-Entitaet zugeordnet ist (siehe _start_dhw_target_temp_boost) ---
    if configured("waermepumpe") and not heating_rod_active(config) and _dhw_target_temp_entity(config) and is_action_type_enabled(config, DHW_ACTION_NAME):
        dhw_action = _active_computed_action(computed_actions, DHW_ACTION_NAME)
        expected_dhw_temp = dhw_action.get("Target Value") if dhw_action is not None and past_grace(dhw_action) else None
        live_dhw_temp = _read_mapped_numeric(config, DHW_TARGET_TEMP_SENSOR_FIELD)
        # Push/Problemtext in ganzen Grad (statt 3+ Nachkommastellen); gemeldet wird erst ab > 4 °C Abweichung.
        dhw_message = ""
        if expected_dhw_temp is not None and live_dhw_temp is not None:
            dhw_message = f"Warmwasser-Solltemperatur weicht ab: Shyft erwartet {round(expected_dhw_temp)} °C, gemessen werden {round(live_dhw_temp)} °C."
        _check_numeric_deviation(
            "warmwasser_soll_temp", expected_dhw_temp, live_dhw_temp,
            DHW_TARGET_TEMP_DEVIATION_TOLERANCE_C,
            dhw_message,
            config,
        )
    else:
        _clear_device_deviation("warmwasser_soll_temp")

    # --- Auto laden: nur waehrend aktiv - fliesst ueberhaupt Ladestrom? Kein exakter Soll/Ist-
    # Vergleich (die PV-Ueberschuss-Korrektur passt den tatsaechlichen Zielwert erst beim Start an,
    # siehe _apply_ev_pv_surplus_start_correction - ein Vergleich gegen den urspruenglichen
    # Optimierungswert waere dadurch unzuverlaessig). ---
    if configured("auto") and configured("wallbox") and is_action_type_enabled(config, EV_CHARGE_ACTION_NAME):
        ev_action = _active_computed_action(computed_actions, EV_CHARGE_ACTION_NAME)
        if ev_action is not None and past_grace(ev_action):
            live_charging_kw = _read_mapped_numeric(config, "wallbox_current_charging_power")
            if live_charging_kw is not None and live_charging_kw <= EV_SUM_TRIGGER_KW:
                _notify_device_deviation(
                    "auto_laden",
                    f"'Auto laden' ist aktiv, aber die Wallbox meldet nur {live_charging_kw:.1f} kW Ladeleistung.",
                    config,
                )
            elif live_charging_kw is not None:
                _clear_device_deviation("auto_laden")
        else:
            _clear_device_deviation("auto_laden")
    else:
        _clear_device_deviation("auto_laden")


def _action_problem_id(label):
    "Stabile Problem-Registry-ID aus einem Action-Name, z.B. 'Auto laden' -> 'action_failed:auto_laden'."
    slug = re.sub(r"[^a-z0-9]+", "_", (label or "unbekannt").lower()).strip("_") or "unbekannt"
    return f"action_failed:{slug}"


def _note_action_outcome(label, phase, error=None):
    "Meldet bzw. loescht in der Problem-Registry ein 'action_failed:<label>'-Problem: error=None gibt es frei, sonst wird die Geraete-Fehlermeldung als Klartext-Problem hinterlegt. phase ist 'gestartet' oder 'beendet'."
    problem_id = _action_problem_id(label)
    if error is None:
        problem_registry.clear(problem_id)
    else:
        problem_registry.register(
            problem_id,
            f"Die Aktion \"{label}\" konnte nicht {phase} werden: {error}. shyft-power hat die "
            f"Aktion angefordert, aber vom Gerät kam eine Fehlermeldung.",
        )


def handle_shyft_action_start(action, actions_enabled, config):
    "For direct-entity-control Aktionstypen (see AUTO_MANAGED_CONTROLS) this really executes; everything else is still a placeholder pending a later step."
    label = action.get("Action Name", "?")
    prev_exec = action.get("Execution Status")
    target = action.get("Target Value")
    control_key = ACTION_NAME_TO_CONTROL_KEY.get(label)

    if not actions_enabled:
        print(f"[Shyft] Start faellig fuer '{label}' (Ziel: {target}) - Aktionstyp ist deaktiviert, nur simuliert.")
        _note_action_outcome(label, "gestartet")  # deaktiviert = kein Ausfuehrungsfehler, evtl. alten Eintrag freigeben
        action["Execution Status"] = "no, deactivated"
        action.pop("Error Message", None)
        # An der Aktion sichtbar machen, warum am Geraet nichts passiert (sonst nur im Add-on-Log)
        _append_action_log(action, "Steuerung deaktiviert - nur simuliert, kein Befehl ans Gerät gesendet.")
        _update_computed_action(action)
        notify_action_event(config, action, "gestartet (nur simuliert)")
        return
    # Auto beim Startzeitpunkt nicht eingesteckt: die Ladeaktion ist sinnlos und wird kommentarlos geloescht
    # (kein Fehler, keine Benachrichtigung). "_discard" sorgt dafuer, dass der Stundenwechsel sie nicht zurueckschreibt.
    if label == "Auto laden" and is_car_unplugged(config):
        print(f"[Shyft] '{label}' beim Start verworfen: Auto ist nicht eingesteckt.")
        action["_discard"] = True
        _write_computed_actions([a for a in _read_computed_actions() if a.get("_id") != action.get("_id")])
        return
    _begin_attempt(action, "Starten")

    # Ein Geraet, das noch nicht vollstaendig eingerichtet ODER nicht zuletzt erfolgreich getestet
    # ist, wird gar nicht erst ausgefuehrt - der garantierte Fehlschlag wird dem Nutzer stattdessen
    # in der Fehlerkarte / im Problem-Banner mit "zu den Einstellungen"-Link gezeigt.
    ready, reason = _action_type_ready(config, label)
    if not ready:
        print(f"[Shyft] Start fuer '{label}' blockiert: {reason}")
        problem_registry.register(_action_problem_id(label), reason)
        _fail_action(action, config, "no, error", reason, prev_exec, "Starten")
        return

    start_error = None
    if label == "Auto laden":
        try:
            target = _apply_ev_pv_surplus_start_correction(action, config)
            now_ms = time.time() * 1000
            quarter_kw = _ev_quarter_kw(action, now_ms)
            if quarter_kw is None:
                execute_car_charge_start(target)
            else:
                # Viertelstunden-Plan (siehe _attach_ev_quarter_plan): gestartet wird mit der Leistung der laufenden Viertelstunde; ist die pausiert,
                # beginnt das Laden erst mit der naechsten aktiven Viertelstunde (apply_ev_quarter_plans im 15-Minuten-Poll).
                hour_ms = int(now_ms) // 3600000 * 3600000
                action["_qp"] = {"on": quarter_kw > 0, "kw": max(quarter_kw, 0.0), "logged_hour": hour_ms}
                _append_action_log(action, f"Viertelstunden-Plan (preisoptimiert): {_quarter_plan_text(action['Quarter Plan'], hour_ms)}")
                if quarter_kw > 0:
                    target = quarter_kw
                    execute_car_charge_start(target)
            print(f"[Shyft] Start ausgefuehrt fuer '{label}' (Ziel: {target} kW).")
            _note_action_outcome(label, "gestartet")
        except Exception as e:
            print(f"[Shyft] Start fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "gestartet", e)
            start_error = str(e)
    elif label == "Warmwasser":
        # Solltemperatur-Boost und Aktivierung sind unabhaengig voneinander - beide werden immer
        # versucht, auch wenn der jeweils andere fehlschlaegt (siehe _start_dhw_target_temp_boost),
        # aber jeder Fehlschlag zaehlt fuer die gemeldete Aktion als Ganzes.
        errors = []
        if heating_rod_active(config):
            # Heizstab statt Waermepumpe: kein Solltemperatur-Boost/Wärmepumpen-Befehl, sondern den Heizstab einschalten.
            try:
                execute_heating_rod(True, config)
            except Exception as e:
                errors.append(str(e))
        else:
            try:
                _start_dhw_target_temp_boost(action, config)
            except Exception as e:
                errors.append(str(e))
            try:
                execute_hot_water_activate()
            except Exception as e:
                errors.append(str(e))
        if errors:
            start_error = "; ".join(errors)
            print(f"[Shyft] Start fuer '{label}' fehlgeschlagen: {start_error}")
            _note_action_outcome(label, "gestartet", Exception(start_error))
        else:
            print(f"[Shyft] Start ausgefuehrt fuer '{label}'.")
            _note_action_outcome(label, "gestartet")
    elif ACTION_NAME_TO_ACTOR_KEY.get(label) in BATTERY_SHIFT_ACTOR_KEYS:
        actor_key = ACTION_NAME_TO_ACTOR_KEY[label]
        try:
            if _battery_control_variant(config, actor_key) == "direct":
                execute_battery_direct(actor_key, "gestartet", target, config, **_battery_retry_kwargs(action))
            else:
                automation_entity_id = config.get("actorMappings", {}).get(actor_key)
                trigger_ha_automation(automation_entity_id, "start", target)
            print(f"[Shyft] Start ausgefuehrt fuer '{label}' (Ziel: {target}).")
            _note_action_outcome(label, "gestartet")
        except Exception as e:
            print(f"[Shyft] Start fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "gestartet", e)
            start_error = str(e)
    elif control_key:
        try:
            clamp_note = execute_auto_managed_action(control_key, "start", target)
            print(f"[Shyft] Start ausgefuehrt fuer '{label}' (Ziel: {target}).")
            _note_action_outcome(label, "gestartet")
            if clamp_note:
                note = f"{_local_now().strftime('%H:%M Uhr')}: {clamp_note}"
                action["Log"] = (action.get("Log") + "\n" + note) if action.get("Log") else note
        except Exception as e:
            print(f"[Shyft] Start fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "gestartet", e)
            start_error = str(e)
    else:
        print(f"[Shyft] Start faellig fuer '{label}' (Ziel: {target}) - Ausfuehrung pro Aktion noch nicht implementiert.")

    if start_error is not None:
        _fail_action(action, config, "no, error", start_error, prev_exec, "Starten")
        return

    _note_attempt_success(action, "Starten")
    action["Execution Status"] = "yes, started"
    action.pop("Error Message", None)
    action.pop("Error First At", None)
    action.pop("_supersedes", None)
    _update_computed_action(action)

    notify_action_event(config, action, "gestartet")


def handle_shyft_action_end(action, actions_enabled, config):
    "For direct-entity-control Aktionstypen (see AUTO_MANAGED_CONTROLS) this really executes; everything else is still a placeholder pending a later step."
    label = action.get("Action Name", "?")
    prev_exec = action.get("Execution Status")
    # only the "ha_automation" car-charge variant makes use of this - the addon-driven 3-stage
    # stop doesn't need a target, but the user's own automation might want to know it
    target = action.get("Target Value")
    control_key = ACTION_NAME_TO_CONTROL_KEY.get(label)

    if not actions_enabled:
        print(f"[Shyft] Ende faellig fuer '{label}' - nicht wirklich gestartet, nur simuliert.")
        _note_action_outcome(label, "beendet")  # kein Ausfuehrungsfehler, evtl. alten Eintrag freigeben
        notify_action_event(config, action, "beendet (nur simuliert)")
        return
    _begin_attempt(action, "Beenden")

    end_error = None
    if label == "Auto laden":
        try:
            execute_car_charge_stop(target)
            print(f"[Shyft] Ende ausgefuehrt fuer '{label}'.")
            _note_action_outcome(label, "beendet")
        except Exception as e:
            print(f"[Shyft] Ende fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "beendet", e)
            end_error = str(e)
    elif label == HEIZUNG_ACTION_NAME:
        try:
            _end_heizung_restore_default(action, config)
            print(f"[Shyft] Ende ausgefuehrt fuer '{label}'.")
            _note_action_outcome(label, "beendet")
        except Exception as e:
            print(f"[Shyft] Ende fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "beendet", e)
            end_error = str(e)
    elif label == "Warmwasser":
        try:
            if heating_rod_active(config):
                execute_heating_rod(False, config)
            else:
                _end_dhw_target_temp_restore(action, config)
            print(f"[Shyft] Ende ausgefuehrt fuer '{label}'.")
            _note_action_outcome(label, "beendet")
        except Exception as e:
            print(f"[Shyft] Ende fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "beendet", e)
            end_error = str(e)
    elif ACTION_NAME_TO_ACTOR_KEY.get(label) in BATTERY_SHIFT_ACTOR_KEYS:
        try:
            # shared across all three battery Aktionstypen - see BATTERY_SHIFT_ACTOR_KEYS - and no
            # target value, unlike the start: "stop the current battery action" has nothing to aim for
            if _battery_control_variant(config, "battery_action_stop") == "direct":
                execute_battery_direct("battery_action_stop", "beendet", None, config, **_battery_retry_kwargs(action))
            else:
                automation_entity_id = config.get("actorMappings", {}).get("battery_action_stop")
                trigger_ha_automation(automation_entity_id, "stop", None)
            print(f"[Shyft] Ende ausgefuehrt fuer '{label}'.")
            _note_action_outcome(label, "beendet")
        except Exception as e:
            print(f"[Shyft] Ende fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "beendet", e)
            end_error = str(e)
    elif control_key:
        try:
            execute_auto_managed_action(control_key, "end", None)
            print(f"[Shyft] Ende ausgefuehrt fuer '{label}'.")
            _note_action_outcome(label, "beendet")
        except Exception as e:
            print(f"[Shyft] Ende fuer '{label}' fehlgeschlagen: {e!r}")
            _note_action_outcome(label, "beendet", e)
            end_error = str(e)
    else:
        print(f"[Shyft] Ende faellig fuer '{label}' - Ausfuehrung pro Aktion noch nicht implementiert.")

    if end_error is not None:
        _fail_action(action, config, "yes, not finished", end_error, prev_exec, "Beenden")
        return

    _note_attempt_success(action, "Beenden")
    action["Execution Status"] = "yes, finished"
    action.pop("Error Message", None)
    action.pop("Error First At", None)
    _update_computed_action(action)
    notify_action_event(config, action, "beendet")


# ============================================================================
# Addon-seitige Aktionsberechnung aus dem Optimierungslauf: ersetzt den frueheren Weg ueber Bubble
# (input.csv -> Bubble -> Optimizer -> output.csv -> Bubble -> return_actions_to_addon) komplett -
# die Aktionen werden direkt aus output_csv berechnet und nur noch lokal gespeichert
# (COMPUTED_ACTIONS_PATH), Bubble wird dafuer weder gelesen noch beschrieben.
#
# Bisher implementiert: "Auto laden", "Warmwasser", "Heizung Soll-Temperatur", "Verbraucher an".
# Weitere Aktionstypen (Zweitheizung, Batterie) folgen demselben Muster in spaeteren Schritten.
#
# Reichweite: der GESAMTE Optimierungszeitraum (0 = die gerade laufende Stunde, per output_csv-
# Zeilenindex) jedes frischen Optimierungslaufs - urspruenglich auf die ersten zehn Stunden begrenzt
# (reine Datensparsamkeit, ohne echten Grund), auf Nutzer-Vorgabe aber aufgehoben: die Berechnung/
# Speicherung deckt jetzt den ganzen Lauf ab, nur die Gerätesteuerung-TAB-Anzeige bleibt auf
# GERAETESTEUERUNG_DISPLAY_HOUR_WINDOW begrenzt (siehe readShyftActions). Stunde 0 wird bei jedem
# neuen Lauf abgeglichen (Zielwert aktualisiert statt neu angelegt, siehe _reconcile_computed_actions)
# - alle folgenden Stunden werden komplett verworfen und aus dem aktuellen Lauf neu aufgebaut, sie
# sind ja noch nicht gestartet. Der allgemeine "zur vollen Stunde beenden/starten/verlaengern"-
# Mechanismus (unabhaengig vom Aktionstyp) ist ein spaeterer, separater Schritt.
# ============================================================================

EV_CHARGE_ACTION_NAME = "Auto laden"
EV_CHARGE_ID_PREFIX = "auto_laden"
EV_SUM_TRIGGER_KW = 0.3
# PV-Ueberschuss liegt vor, wenn kaum Netzeinspeisung stattfindet (PV_GR), die Batterie nicht
# nennenswert zum Laden beitraegt (B_EV) UND kaum Netzstrom direkt ans Auto geht (GR_EV) - der
# Ladestrom kommt dann ueberwiegend direkt von der PV. GR_EV ist die eigentlich entscheidende
# Bedingung (siehe Nutzer-Vorgabe vom 2026-09-04: PV_GR<1.0 UND B_EV<0.3 koennen beide zutreffen,
# obwohl der Ladestrom tatsaechlich ueberwiegend aus dem Netz kommt - z.B. wenn kaum PV da ist
# [PV_GR niedrig, weil nichts einzuspeisen ist] UND parallel eine "Batterie nicht entladen"-Aktion
# laeuft [B_EV niedrig aus einem ganz anderen Grund]. GR_EV prueft das direkt statt indirekt ueber
# Ausschluss, macht die B_EV/PV_GR-Bedingungen aber nicht ueberfluessig: sie schliessen zusaetzlich
# aus, dass eine PV-Ueberschuss-Stunde in Wahrheit von Batterie-Entladung getragen wird.
EV_PV_SURPLUS_PV_GR_MAX_KW = 1.0
EV_PV_SURPLUS_B_EV_MAX_KW = 0.3
EV_PV_SURPLUS_GR_EV_MAX_KW = 0.3


COMPUTED_ACTIONS_BACKUP_PATH = COMPUTED_ACTIONS_PATH + ".bak"
# Scheduler-Jobs und Flask-Requests lesen/schreiben den Store aus verschiedenen Threads.
_computed_actions_file_lock = threading.RLock()


def _load_actions_file(path):
    "Liste aus einer Aktionsdatei - wirft bei fehlender/defekter Datei oder wenn der Inhalt keine Liste ist."
    with open(path, "r") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("Aktionsdatei enthaelt keine Liste")
    return data


def _read_computed_actions():
    """Fehlende Datei = leerer Store (Erstinstallation). Eine DEFEKTE Datei gilt dagegen NICHT als leerer
    Store: sonst schreibt der naechste Abgleich/Stundenwechsel die leere Liste zurueck und die gesamte
    Historie ist weg (so passiert nach einem Neustart waehrend eines Schreibvorgangs). Stattdessen wird auf
    die letzte gute Kopie (.bak, siehe _write_computed_actions) zurueckgegriffen."""
    with _computed_actions_file_lock:
        try:
            return _load_actions_file(COMPUTED_ACTIONS_PATH)
        except FileNotFoundError:
            return []
        except Exception as e:
            print("[Shyft] Aktions-Store nicht lesbar, versuche Sicherungskopie:", repr(e))
        try:
            actions = _load_actions_file(COMPUTED_ACTIONS_BACKUP_PATH)
            print(f"[Shyft] Aktions-Store aus Sicherungskopie wiederhergestellt ({len(actions)} Aktionen).")
            return actions
        except Exception as e:
            print("[Shyft] Auch die Sicherungskopie des Aktions-Stores ist nicht lesbar:", repr(e))
            return []


def _write_computed_actions(actions):
    """Atomar: erst in eine temporaere Datei schreiben, dann per os.replace austauschen - ein Abbruch
    (Neustart/Update) mitten im Schreiben laesst die alte Datei unversehrt. Die jeweils vorherige, noch
    lesbare Fassung bleibt als .bak erhalten."""
    if not isinstance(actions, list):
        print("[Shyft] Berechnete Aktionen nicht gespeichert: keine Liste:", type(actions).__name__)
        return
    tmp_path = COMPUTED_ACTIONS_PATH + ".tmp"
    with _computed_actions_file_lock:
        try:
            with open(tmp_path, "w") as f:
                json.dump(actions, f)
                f.flush()
                os.fsync(f.fileno())
            try:
                _load_actions_file(COMPUTED_ACTIONS_PATH)
                shutil.copyfile(COMPUTED_ACTIONS_PATH, COMPUTED_ACTIONS_BACKUP_PATH)
            except Exception:
                pass  # keine (lesbare) vorherige Fassung - die vorhandene .bak nicht ueberschreiben
            os.replace(tmp_path, COMPUTED_ACTIONS_PATH)
        except Exception as e:
            print("[Shyft] Berechnete Aktionen konnten nicht gespeichert werden:", repr(e))


def _update_computed_action(updated_action):
    "Ueberschreibt eine einzelne Aktion im lokalen Store anhand ihrer '_id' - fuer punktuelle In-Place-Korrekturen wie die PV-Ueberschuss-Zielwert-Aktualisierung im Startmoment (siehe _apply_ev_pv_surplus_start_correction). Kein-Op, wenn die Aktion (z.B. inzwischen entfernt) nicht mehr im Store steht."
    actions = _read_computed_actions()
    action_id = updated_action.get("_id")
    for i, a in enumerate(actions):
        if a.get("_id") == action_id:
            actions[i] = updated_action
            _write_computed_actions(actions)
            return


def _is_ev_wallbox_configured(config):
    "Voraussetzung fuer jede 'Auto laden'-Berechnung: sowohl ein Auto- als auch ein Wallbox-Geraet muessen hinterlegt sein (auch das jeweilige Demo-Geraet zaehlt)."
    mappings = config.get("integrationMappings", {})
    return bool(mappings.get("auto")) and bool(mappings.get("wallbox"))


def _hourly_average_price(output_row, input_row):
    "Durchschnittspreis (EUR/kWh, wie p_buy/p_sell) der Gesamt-Stromkosten dieser Stunde: Netzstromanteil (GR_sum) zu p_buy, PV-Eigenverbrauchsanteil (X_sum - GR_sum) zu p_sell (Opportunitaetskosten - was man sich durch Nicht-Einspeisen entgehen laesst)."
    x_sum = _safe_float(output_row.get("X_sum"))
    if x_sum <= 0:
        return 0.0
    gr_sum = _safe_float(output_row.get("GR_sum"))
    p_buy = _safe_float((input_row or {}).get("p_buy"))
    p_sell = _safe_float((input_row or {}).get("p_sell"))
    pv_used = max(0.0, x_sum - gr_sum)
    return (gr_sum * p_buy + pv_used * p_sell) / x_sum


def _hour_fraction_ms(date_start_ms, date_end_ms):
    "Anteil einer vollen Stunde, den [Date Start, Date End) tatsaechlich abdeckt - 1.0 fuer eine volle Stunde, kleiner bei verspaetetem Start (Stunde 0: Date Start = jetzt statt Stundenbeginn). Fehlende/unplausible Werte gelten als volle Stunde."
    if not date_start_ms or not date_end_ms or date_end_ms <= date_start_ms:
        return 1.0
    return (date_end_ms - date_start_ms) / 3600000.0


def _action_energy_savings(energy_kwh, net_profit_base, net_profit_opt, x_sum_total):
    """CostsBase/CostsOpt/Savings einer Aktion nach der Verbrauchsanteils-Formel (Nutzer-Vorgabe):
    (Energy der Aktion / X_sum ueber den GESAMTEN Optimierungszeitraum) * netProfitBase/
    Opt48HoursSum. X_sum (run_SHEMS.jl) umfasst nur echte Verbrauchs-Flows (Grundlast, Waermepumpe,
    Sonstiger Verbraucher, Auto) - KEINE Batterieladung, die ist separat (siehe compute_battery_*_
    actions/_battery_preservation_value). Liefert (None, None, None), wenn eine Eingabe fehlt (z.B.
    Base-Case-Zahl noch nicht im Dashboard-Cache) - Aufrufer behaelt dann "Savings": None wie bisher."""
    if net_profit_base is None or net_profit_opt is None or not x_sum_total or x_sum_total <= 0:
        return None, None, None
    share = energy_kwh / x_sum_total
    costsbase = share * net_profit_base
    costsopt = share * net_profit_opt
    return costsbase - costsopt, costsbase, costsopt


# Faktor fuer die "Batterieschonung"-Bewertung von "Laden verschieben"/"Entladen verschieben" -
# beides reine Halte-den-Ladestand-Aktionen ohne eigenen Verbrauch (Energy (electr) immer 0),
# kommen im X_sum-Modell oben also nicht vor. Bewusst eigene, vom Base/Opt-Modell unabhaengige
# Kennzahl (Nutzer-Vorgabe): (SOC - 100) * Kapazitaet(kWh) * Faktor - je weiter der Ladestand von
# 100% entfernt ist, desto hoeher der Wert der Schonung.
BATTERY_PRESERVATION_FACTOR = -0.00005


def _battery_preservation_value(soc_pct, battery_capacity_kwh):
    if not battery_capacity_kwh:
        return None
    return (soc_pct - 100.0) * battery_capacity_kwh * BATTERY_PRESERVATION_FACTOR


def _is_ev_pv_surplus(output_row):
    pv_gr = _safe_float(output_row.get("PV_GR"))
    b_ev = _safe_float(output_row.get("B_EV"))
    gr_ev = _safe_float(output_row.get("GR_EV"))
    return pv_gr < EV_PV_SURPLUS_PV_GR_MAX_KW and b_ev < EV_PV_SURPLUS_B_EV_MAX_KW and gr_ev < EV_PV_SURPLUS_GR_EV_MAX_KW


# ============================================================================
# Viertelstunden-Steuerung INNERHALB einer vom Optimierer berechneten Stunde (siehe quarter_plan.py): der Optimierer rechnet weiter stuendlich, die
# Aktionen verteilen ihre Energie bzw. ihren Start auf die guenstigsten Viertelstunden. Die Energie je Stunde bleibt exakt wie geplant; der Gewinn gegenueber dem Stundenmittelpreis fliesst in die Ersparnis der
# Aktion ein (kein eigenes Feld) und steht im Log. Immer aktiv (kein Schalter).
# ============================================================================

# Aktionstypen mit Viertelstunden-Steuerung
QUARTER_CONTROL_ACTION_NAMES = {"Auto laden", "Warmwasser", "Heizung Soll-Temperatur"}
# Hoechstens so viele Wechsel "laedt"/"pausiert" je Stunde (schont Wallbox und Auto)
EV_QUARTER_MAX_SWITCHES = 2
# Grund der Ladekontroll-Pause in einer pausierten Viertelstunde des Plans (wird nicht extra ins Aktions-Log geschrieben)
QUARTER_PAUSE_REASON = "Viertelstunde pausiert (Viertelstunden-Plan)"
# Ab diesem Preissprung (EUR/kWh) zwischen zwei Viertelstunden innerhalb einer Stunde teilt die Heizung die Stunde auf (siehe compute_heizung_actions)
HEIZUNG_PRICE_JUMP_EUR = 0.04
# Warmwasser: um hoechstens so viele Viertelstunden (15/30 Minuten) wird der Start verschoben - nie auf die letzte Viertelstunde
DHW_MAX_START_SHIFT_QUARTERS = 2
# Warmwasser: Verschiebung nur, wenn der Durchschnittspreis des Vorgangs dadurch um mindestens so viel sinkt (EUR/kWh) - sonst bleibt es bei der vollen Stunde
DHW_MIN_SHIFT_GAIN_EUR = 0.002
# Warmwasser: ueberwiegend mit PV-Strom betriebene Stunden werden nicht verschoben (PV-Eigenverbrauch geht vor dem Boersenpreis)
DHW_SHIFT_MAX_PV_SHARE = 0.3


def is_quarter_control_enabled(config, action_name):
    "True, wenn fuer diesen Aktionstyp die Viertelstunden-Steuerung vorgesehen ist (immer aktiv, nicht abschaltbar)."
    return action_name in QUARTER_CONTROL_ACTION_NAMES


def _action_quarter_prices(config, start, hours):
    "Einkaufspreise (EUR/kWh) je Viertelstunde ab start (volle Stunde) fuer 'hours' Stunden (4*hours Werte) fuer die Viertelstunden-Planung; None, wenn nicht verfuegbar."
    try:
        prices = compute_price_buy_quarters(config, start, hours)
    except Exception as e:
        print("[Shyft] Viertelstundenpreise fuer die Aktionsplanung nicht verfuegbar:", repr(e))
        return None
    return prices if prices and len(prices) >= 4 * hours else None


def _hour_quarter_fractions(hour_start_ms, date_start_ms):
    "Anteil jeder der vier Viertelstunden einer Stunde, der ab date_start_ms noch bevorsteht (1.0 = ganz, 0.0 = schon vorbei, dazwischen die angebrochene)."
    fractions = []
    for q in range(4):
        quarter_start = hour_start_ms + q * QUARTER_MS
        quarter_end = quarter_start + QUARTER_MS
        if date_start_ms <= quarter_start:
            fractions.append(1.0)
        elif date_start_ms >= quarter_end:
            fractions.append(0.0)
        else:
            fractions.append((quarter_end - date_start_ms) / QUARTER_MS)
    return fractions


def _fmt_kw(value):
    return f"{value:.1f}".replace(".", ",")


def _fmt_eur(value):
    return f"{value:.2f}".replace(".", ",")


def _clock_text(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone(get_ha_timezone()).strftime("%H:%M")


def _quarter_plan_text(plan, hour_ms):
    "Eine Stunde des Viertelstunden-Plans fuer das Aktions-Log: '07:00 11,0 kW | 07:15 pausiert | ...'."
    parts = []
    for q in range(4):
        key = str(hour_ms + q * QUARTER_MS)
        if key not in plan:
            continue
        kw = plan[key]
        parts.append(f"{_clock_text(hour_ms + q * QUARTER_MS)} " + (f"{_fmt_kw(kw)} kW" if kw > 0 else "pausiert"))
    return " | ".join(parts)


def _ev_quarter_limits(config, hourly_kw):
    """(max_kw, min_kw) fuer die Viertelstunden-Verteilung einer 'Auto laden'-Stunde: bleibt in der Phasenklasse des Stundenwerts (1-phasig bis 16 A, sonst
    3-phasig) - so gibt es innerhalb der Stunde keinen Phasenwechsel (der braeuchte Stopp und Neustart). None, wenn die Wallbox-Grenzen nicht passen."""
    wallbox_max = compute_wallbox_max_kw(config)
    single_max = CHARGING_SINGLE_PHASE_MAX_AMPS * CHARGING_PHASE_VOLTAGE / 1000
    if hourly_kw <= single_max + 1e-9:
        max_kw, min_kw = min(single_max, wallbox_max), CHARGING_MIN_AMPS * CHARGING_PHASE_VOLTAGE / 1000
    else:
        max_kw, min_kw = wallbox_max, CHARGING_MIN_AMPS * 3 * CHARGING_PHASE_VOLTAGE / 1000
    return (max_kw, min_kw) if max_kw >= min_kw else None


def _attach_ev_quarter_plan(action, config, hour_prices, hour_start_ms, hourly_kw):
    """Legt fuer eine Optimierer-'Auto laden'-Stunde den Viertelstunden-Plan an (action['Quarter Plan'] = {Viertelstunden-Beginn in ms: kW}): die Energie der
    Stunde geht zuerst in die guenstigsten Viertelstunden, nur der Rest in teurere. Der Gewinn gegenueber gleichmaessiger Ladung kommt in die Ersparnis. Ohne
    brauchbare Verteilung (z.B. zu wenig Energie fuer das Wallbox-Minimum) bleibt die Aktion unveraendert."""
    limits = _ev_quarter_limits(config, hourly_kw)
    if limits is None or hour_prices is None or len(hour_prices) != 4:
        return
    fractions = _hour_quarter_fractions(hour_start_ms, action["Date Start"])
    powers, overflow = quarter_plan.allocate_quarters(action.get("Energy (electr)") or 0.0, hour_prices, limits[0], limits[1], fractions, EV_QUARTER_MAX_SWITCHES)
    if powers is None or overflow > 1e-6:
        return  # nicht sinnvoll aufteilbar bzw. passt nicht in die Stunde - dann bleibt es beim gleichmaessigen Stundenwert
    saving = quarter_plan.flat_plan_cost(powers, hour_prices, fractions) - quarter_plan.plan_energy_cost(powers, hour_prices, fractions)
    if saving < 1e-6 and len([p for p in powers if p > 0]) == len([f for f in fractions if f > 0]):
        return  # alle Viertelstunden laufen ohnehin gleich - nichts zu planen
    action["Quarter Plan"] = {str(hour_start_ms + q * QUARTER_MS): powers[q] for q in range(4) if fractions[q] > 0}
    action["_qpSavingEur"] = round(saving, 4)
    if saving > 0:
        action["Savings"] = (action.get("Savings") or 0.0) + saving
        if action.get("costsopt") is not None:
            action["costsopt"] = action["costsopt"] - saving


def _flat_quarter_plan(action):
    "Gleichmaessiger Viertelstunden-Plan einer Aktion ohne eigenen Plan (Zielwert in jeder Viertelstunde ihres Zeitfensters) - zum Zusammenfuehren beim Verlaengern."
    start, end, target = action.get("Date Start"), action.get("Date End"), action.get("Target Value")
    if start is None or end is None or target is None:
        return {}
    first = int(start) // QUARTER_MS * QUARTER_MS
    return {str(ms): float(target) for ms in range(first, int(end), QUARTER_MS) if ms + QUARTER_MS > start}


def _merge_quarter_plans(old_plan, new_plan, now_ms):
    "Laufende Stunde nach neuem Optimierungslauf: bis einschliesslich der aktuellen Viertelstunde gilt der bisherige Plan, danach der neue."
    current_quarter = int(now_ms) // QUARTER_MS * QUARTER_MS
    merged = {k: v for k, v in (old_plan or {}).items() if int(k) <= current_quarter}
    merged.update({k: v for k, v in (new_plan or {}).items() if int(k) > current_quarter})
    return merged or None


def _ev_quarter_kw(action, now_ms):
    "Geplante Leistung (kW) der laufenden Viertelstunde einer 'Auto laden'-Aktion mit Viertelstunden-Plan; None ohne Plan bzw. ohne Eintrag fuer diese Viertelstunde."
    plan = action.get("Quarter Plan")
    if not plan:
        return None
    value = plan.get(str(int(now_ms) // QUARTER_MS * QUARTER_MS))
    return None if value is None else float(value)


def _ev_phases(kw):
    return compute_charging_phases_and_amps(kw)[0]


def _apply_ev_quarter_plan(action, now_ms, config):
    """Stellt die Wallbox einer laufenden 'Auto laden'-Aktion auf die Leistung der aktuellen Viertelstunde laut Plan: pausiert (Stopp), setzt fort (Start) oder
    aendert die Leistung (ohne Stopp, solange die Phasenzahl gleich bleibt). Idempotent - handelt nur bei Abweichung vom zuletzt gesetzten Zustand
    (action['_qp']), darf also oefter je Viertelstunde laufen. Jede Aenderung steht im Log der Aktion. True, wenn die Aktion geaendert wurde."""
    state = action.get("_qp")
    plan = action.get("Quarter Plan")
    kw = _ev_quarter_kw(action, now_ms)
    if kw is None:
        if state and state.get("on") is False:
            # Plan entfaellt (z.B. neuer Lauf ohne Plan), die Wallbox steht aber noch: mit dem Zielwert fortsetzen
            kw = float(action.get("Target Value") or 0.0)
            if kw <= 0:
                return False
        else:
            return False
    state = action.setdefault("_qp", {"on": True, "kw": action.get("Target Value")})
    was_on, old_kw = state.get("on", True), state.get("kw")
    quarter_text = _clock_text(int(now_ms) // QUARTER_MS * QUARTER_MS)
    changed = False
    hour_ms = int(now_ms) // 3600000 * 3600000
    if plan and state.get("logged_hour") != hour_ms:
        text = _quarter_plan_text(plan, hour_ms)
        state["logged_hour"] = hour_ms
        if text:
            _append_action_log(action, f"Viertelstunden-Plan (preisoptimiert): {text}")
            changed = True
    try:
        if kw <= 0:
            if was_on:
                execute_car_charge_stop()
                state.update({"on": False, "kw": 0.0})
                changed = True
        elif not was_on:
            execute_car_charge_start(kw)
            state.update({"on": True, "kw": kw})
            changed = True
        elif old_kw is None or abs(old_kw - kw) > 0.05:
            if old_kw is not None and old_kw > 0 and _ev_phases(old_kw) == _ev_phases(kw):
                execute_car_charge_adjust_power(kw)
            else:
                execute_car_charge_start(kw)  # Phasenwechsel: stoppt/startet selbst (siehe needs_stop_before_phase_change)
            state["kw"] = kw
            changed = True
    except Exception as e:
        print(f"[Shyft] Auto laden: Viertelstunden-Umstellung auf {kw} kW fehlgeschlagen: {e!r}")
        _append_action_log(action, f"Viertelstunde {quarter_text}: Umstellen auf {_fmt_kw(kw)} kW fehlgeschlagen - {e}")
        changed = True
    if state.get("on") and kw > 0:
        action["_evCheck"] = action.get("_evCheck") or {}
        action["_evCheck"]["grace_until_ms"] = max(action["_evCheck"].get("grace_until_ms") or 0, now_ms + EV_CHARGE_RETRY_GRACE_SECONDS * 1000)
    return changed


def apply_ev_quarter_plans(config, now_ms=None):
    "Wendet die Viertelstunden-Plaene aller laufenden, wirklich gestarteten 'Auto laden'-Aktionen an (Aufruf im 15-Minuten-Poll, siehe process_shyft_actions)."
    if not is_action_type_enabled(config, EV_CHARGE_ACTION_NAME):
        return
    now_ms = now_ms if now_ms is not None else time.time() * 1000
    for action in _read_computed_actions():
        if action.get("Action Name") != EV_CHARGE_ACTION_NAME or action.get("_convertedToPvSurplusFallback"):
            continue
        if (action.get("Status") or "").lower() != "aktiv" or action.get("Execution Status") != "yes, started":
            continue
        if not action.get("Quarter Plan") and not (action.get("_qp") or {}).get("on") is False:
            continue
        try:
            if _apply_ev_quarter_plan(action, now_ms, config):
                _update_computed_action(action)
        except Exception as e:
            print("[Shyft] Auto laden: Viertelstunden-Plan konnte nicht angewendet werden:", repr(e))


def _ev_charge_action_id(hour_start):
    return f"{EV_CHARGE_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"


def compute_ev_charge_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base=None, net_profit_opt=None, x_sum_total=None):
    """Berechnet fuer die Stunden 0..EV_CHARGE_HOUR_WINDOW-1 des aktuellsten Optimierungslaufs, ob
    eine "Auto laden"-Aktion existieren soll, und liefert die vollstaendigen Aktionsfelder dafuer.
    net_profit_base/net_profit_opt/x_sum_total: siehe _action_energy_savings - vom Aufrufer einmal
    pro Optimierungslauf berechnet, hier nur durchgereicht.

    Rueckgabe: {hour_index: action_dict} - nur fuer Stunden, in denen eine Aktion existieren SOLL;
    eine fehlende Stunde bedeutet "keine Aktion" (siehe _reconcile_computed_actions fuers Aufraeumen
    einer eventuell zuvor dort vorhandenen Aktion).

    Stunde 0 = die gerade laufende Stunde (output_csv-Zeile 0): Date Start = jetzt (nicht der
    Stundenbeginn, der laege in der Vergangenheit), Status = aktiv, und zusaetzliche PV-Ueberschuss-
    Sonderbehandlung (siehe unten) auf Basis der AKTUELL gemessenen PV-Leistung - ergibt nur fuer die
    laufende Stunde Sinn, da es fuer zukuenftige Stunden keinen Live-Messwert gibt."""
    result = {}
    if not _is_ev_wallbox_configured(config):
        return result

    row_count = len(output_rows)

    # Praesenzprognose fuer die "geplant"-Stunden (i > 0) - zusaetzliche Absicherung NEBEN dem Fix
    # in build_ev_optimizer_fields (ev_usage_h schliesst jetzt auch "steht"-Stunden mit ein, nicht
    # nur "faehrt"): der Optimierer bekommt die korrekte Praesenz zum SENDEZEITPUNKT (stuendlicher
    # sync_site_data-Sync), aber ein einmal berechneter "geplant"-Aktionseintrag bleibt bis zum
    # NAECHSTEN Optimierungslauf bestehen - das kann bis zu einer Stunde dauern. Diese Pruefung hier
    # nutzt eine bei JEDEM Optimierungslauf FRISCH berechnete Prognose und reagiert damit schneller
    # auf zwischenzeitliche Aenderungen (z.B. eine neue Live-Beobachtung), ohne auf den naechsten
    # vollen Optimierer-Zyklus warten zu muessen. Fuer Stunde 0 bleibt der LIVE-Wallbox-Status
    # (is_car_ready_to_charge) massgeblich - der ist fuer "jetzt" verlaesslicher als eine
    # Wahrscheinlichkeit; per ISO-Label statt Index gemappt, falls start (Optimierungslauf-
    # Erstellzeit) und "jetzt" nicht exakt dieselbe volle Stunde sind.
    presence_connected_by_hour = {}
    if row_count > 1:
        try:
            labels, probabilities, standing_probabilities, driving_probabilities, _, _, _ = \
                compute_car_presence_forecast(hours=row_count)
            for idx, label in enumerate(labels):
                presence_connected_by_hour[label] = (
                    probabilities[idx] >= standing_probabilities[idx]
                    and probabilities[idx] >= driving_probabilities[idx]
                )
        except Exception as e:
            print("[Shyft] Praesenzprognose fuer 'Auto laden' (geplante Stunden) konnte nicht berechnet werden:", repr(e))

    quarter_prices = _action_quarter_prices(config, start, row_count) if is_quarter_control_enabled(config, EV_CHARGE_ACTION_NAME) else None

    for i in range(row_count):
        output_row = output_rows[i]
        input_row = input_rows[i] if i < len(input_rows) else {}
        is_current_hour = (i == 0)

        ev_sum = _safe_float(output_row.get("EV_sum"))
        if ev_sum <= EV_SUM_TRIGGER_KW:
            continue

        pv_surplus = _is_ev_pv_surplus(output_row)
        # SOC_EV ist ein Bruch (0..1), genau wie der Input SOC_ev_0 (siehe sync_service.
        # collect_live_values) - anders als SOC_B (Batterie), das schon 0..100-skaliert ist (siehe
        # readDashboardChartData/buildLineChart's valueScale:100 fuer "Ladestand Auto", das genau
        # deshalb noetig ist). Ohne diese Umrechnung verglich die PV-Ueberschuss-Kappung weiter unten
        # faelschlich einen Bruch (z.B. 0.5) gegen die in Prozent eingegebene Nutzer-Grenze
        # (evSocMaxPvSurplus, 60-95) - die griff dadurch nie - und die Subtitle zeigte einen viel zu
        # niedrigen Ladestand an (z.B. "1 %" statt korrekt "51 %").
        soc_now = _safe_float(output_row.get("SOC_EV")) * 100

        if is_current_hour and pv_surplus:
            max_soc_pct = ev_pv_surplus_soc_cap(config)
            if max_soc_pct is not None and soc_now >= float(max_soc_pct):
                continue  # Ausnahme: Ziel-Ladestand (PV-Ueberschuss) fuer die laufende Stunde schon erreicht
            # soc_now oben ist der (evtl. veraltete) SOC_EV aus der letzten output.csv - zusaetzlich
            # gegen den LIVE-Ladestand pruefen, sonst startet die Aktion trotz erreichter Grenze neu.
            live_ev_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge")
            if max_soc_pct is not None and live_ev_soc is not None and live_ev_soc >= float(max_soc_pct):
                continue
            # Kein PV-Ueberschuss anlegen, wenn der Heimspeicher schon entladen wird (analog zum
            # Stopp in _recheck_active_pv_surplus_optimizer_action / der Fallback-Session).
            home_battery_soc = read_home_battery_soc(config)
            if home_battery_soc is not None and home_battery_soc <= PV_SURPLUS_BATTERY_STOP_SOC:
                continue

        if is_current_hour and not is_car_ready_to_charge(config):
            continue  # Grundvoraussetzung fuer eine (neu oder weiterhin) laufende Aktion in der aktuellen Stunde

        if not is_current_hour:
            hour_label = (start + timedelta(hours=i)).isoformat()
            # Default True (nicht blockieren), falls die Prognose fuer dieses Label fehlt/fehlschlug -
            # die neue Praesenzpruefung soll eine zusaetzliche Absicherung sein, kein neuer Blocker
            # bei fehlenden Daten.
            if not presence_connected_by_hour.get(hour_label, True):
                continue  # Auto fuer diese Stunde nicht als eingesteckt prognostiziert - keine Ladeaktion planen

        hour_start = start + timedelta(hours=i)
        # Der Zielwert bleibt hier bewusst der unkorrigierte Optimierungswert (EV_sum) - die
        # PV-Ueberschuss-Korrektur anhand der dann aktuell gemessenen PV-Leistung passiert erst im
        # tatsaechlichen Startmoment (siehe _apply_ev_pv_surplus_start_correction in
        # handle_shyft_action_start), nicht schon hier bei der Berechnung. Zwischen Berechnung und
        # tatsaechlichem Start (naechster process_shyft_actions-Poll) koennen mehrere Minuten
        # liegen, in denen sich die PV-Leistung schon geaendert haben kann.
        # Auf die maximale Wallbox-Leistung (Phasen x Stromstaerke aus der Konfiguration) begrenzt -
        # der Optimierer liefert gelegentlich unplausible Werte (beobachtet: 100000 kW bei stark
        # negativem Strompreis, zusammen mit SOC_EV weit ueber 100 %).
        ev_sum = min(ev_sum, compute_wallbox_max_kw(config))
        target_value = round(ev_sum, 1)

        if pv_surplus:
            subtitle = "PV-Überschussladen"
        else:
            avg_price = _hourly_average_price(output_row, input_row)
            next_row = output_rows[i + 1] if i + 1 < len(output_rows) else output_row
            soc_next_raw = next_row.get("SOC_EV")
            soc_next = min(100.0, float(soc_next_raw) * 100) if soc_next_raw else soc_now
            subtitle = (f"Laden mit {ev_sum:.1f} kW (von {round(soc_now)} % "
                        f"auf {round(soc_next)} %) | Preis: {avg_price * 100:.1f} C/kWh")

        date_start_ms = int(datetime.now(timezone.utc).timestamp() * 1000) if is_current_hour else int(hour_start.timestamp() * 1000)
        date_end_ms = int((hour_start + timedelta(hours=1)).timestamp() * 1000)
        # Energy (electr) ist die tatsaechlich in [Date Start, Date End) geladene Menge (kWh) - bei
        # Stunde 0 (Date Start = jetzt statt Stundenbeginn) anteilig kleiner als die volle
        # Stunden-Rate EV_sum (Nutzer-Vorgabe: "zeitanteilig rechnen").
        energy = ev_sum * _hour_fraction_ms(date_start_ms, date_end_ms)
        savings, costsbase, costsopt = _action_energy_savings(energy, net_profit_base, net_profit_opt, x_sum_total)
        action = {
            "_id": _ev_charge_action_id(hour_start),
            "Action Name": EV_CHARGE_ACTION_NAME,
            "Action Trigger Type": "Optimizer",
            "Energy (electr)": energy,
            "Start Value": soc_now,
            "Status": "aktiv" if is_current_hour else "geplant",
            "Subtitle": subtitle,
            "Target Value": target_value,
            "Savings": savings,
            "costsbase": costsbase,
            "costsopt": costsopt,
            "Date Start": date_start_ms,
            "Date End": date_end_ms,
            "Optimizer Run": optimizer_run_id,
            "Execution Status": "yes, planned" if is_action_type_enabled(config, EV_CHARGE_ACTION_NAME) else "no, deactivated",
        }
        if not pv_surplus and quarter_prices is not None:
            _attach_ev_quarter_plan(action, config, quarter_prices[4 * i:4 * i + 4], int(hour_start.timestamp() * 1000), ev_sum)
        if pv_surplus:
            # PV Surplus/PV Sum Forecast: fuer die Zielwert-Korrektur im tatsaechlichen Startmoment
            # (siehe _apply_ev_pv_surplus_start_correction).
            action["PV Surplus"] = True
            action["PV Sum Forecast"] = _safe_float(output_row.get("PV_sum_44"))
            # Kein Log-Eintrag (und damit kein "Log anzeigen" im Frontend, siehe action['Log']-Check
            # in app.js) fuer eine erst geplante, noch nicht gestartete Stunde - ein Log soll erst
            # entstehen, sobald die Aktion tatsaechlich aktiv/gestartet ist. Fuer die gerade laufende
            # Stunde (is_current_hour) ist das hier bereits der Fall.
            if is_current_hour:
                timestamp = _local_now().strftime("%H:%M Uhr")
                action["Log"] = f"{timestamp}: gestartet mit {target_value:.1f} kW (PV-Überschuss, Korrektur folgt beim Start)"
        result[i] = action

    return result


def _apply_ev_pv_surplus_start_correction(action, config, context="bei Start"):
    """Korrigiert den bei der Berechnung gespeicherten, unkorrigierten Zielwert einer PV-Ueberschuss-
    'Auto laden'-Aktion (EV_sum aus der Optimierung, siehe compute_ev_charge_actions) anhand der
    JETZT gemessenen PV-Leistung, statt den ggf. schon veralteten Optimierungswert unveraendert zu
    uebernehmen: EV_sum plus die Haelfte der Differenz zwischen jetzt gemessener PV-Leistung und der
    PV-Prognose des Optimierungslaufs ("PV Sum Forecast"), gedeckelt auf 6A/1-phasig bis zur
    maximalen Wallbox-Leistung. Aendert 'action' in-place und persistiert die Korrektur sofort im
    Store (siehe _update_computed_action). Nicht-PV-Ueberschuss-Aktionen bleiben unveraendert; ohne
    aktuellen PV-Messwert bleibt ebenfalls der urspruengliche Zielwert bestehen.

    Nur im tatsaechlichen Startmoment aufgerufen (siehe handle_shyft_action_start, context=
    "bei Start", Default) - liefert den Ausgangs-Zielwert. Die laufende Nachregelung uebernimmt ab
    dem naechsten PV-Ueberschuss-Tick die Fallback-Session (siehe
    _recheck_active_pv_surplus_optimizer_action, das die Aktion dorthin uebergibt)."""
    if not action.get("PV Surplus"):
        return action.get("Target Value")
    live_pv_kw = _read_mapped_numeric(config, "photovoltaic_powerflow_pv")
    if live_pv_kw is None:
        return action.get("Target Value")
    # Target Value (nicht "Energy (electr)"): das ist seit der Savings-Berechnung die zeitanteilige
    # kWh-Menge, hier wird aber die volle Stunden-Rate (kW) fuer die Boost-Rechnung gebraucht.
    ev_sum = action.get("Target Value") or 0
    pv_sum_forecast = action.get("PV Sum Forecast") or 0
    boosted = ev_sum + (live_pv_kw - pv_sum_forecast) / 2
    corrected = round(max(PV_SURPLUS_MIN_KW, min(compute_wallbox_max_kw(config), boosted)), 1)
    if corrected != action.get("Target Value"):
        timestamp = _local_now().strftime("%H:%M Uhr")
        note = f"{timestamp}: Zielwert {context} auf {corrected:.1f} kW korrigiert (PV-Überschuss, aktuell gemessen)"
        action["Log"] = (action.get("Log") + "\n" + note) if action.get("Log") else note
        action["Target Value"] = corrected
        _update_computed_action(action)
    return corrected


def _recheck_active_pv_surplus_optimizer_action(config):
    """Uebergibt eine laufende Optimierer-PV-Ueberschuss-'Auto laden'-Aktion (Status "aktiv",
    wirklich gestartet) an die Fallback-Session, sobald keine solche Session laeuft. Ab dann regelt
    sie derselbe grid-basierte Regelkreis wie eine originaere Fallback-Session
    (_run_pv_surplus_charging_tick_impl, if-session-Zweig: Mindestintervall zwischen Korrekturen,
    additiver Anstieg nur bei echter neuer Netz-Messung = Anti-Eskalation, multiplikatives Absenken
    bei Netzbezug, Deckel aus Wallbox-Eckdaten UND aktueller PV-Leistung) inkl. aller Stopp-Waechter
    (Auto nicht mehr ladebereit, Heimspeicher-SOC <= PV_SURPLUS_BATTERY_STOP_SOC, Stunde abgelaufen,
    Auto-Ladestand >= evSocMaxPvSurplus).

    Frueher lief hier stattdessen eine einmalige Korrektur ueber die PV-Prognose des
    Optimierungslaufs (_apply_ev_pv_surplus_start_correction, Kontext "laufend") - ohne
    Mindestintervall, ohne Anti-Eskalation, ohne Netz-Rueckkopplung und ohne Stopp-Bedingung. Die
    Korrektur beim tatsaechlichen Start (handle_shyft_action_start) bleibt unveraendert und liefert
    den Ausgangs-Zielwert, von dem die Fallback-Regelung dann weiterarbeitet.

    Die Wallbox laeuft bei der Uebergabe unterbrechungsfrei weiter - die Optimierer-Aktion wird nur
    in der Buchfuehrung beendet (_convert_ev_charge_action_to_pv_surplus_fallback)."""
    actions = _read_pv_surplus_actions()
    action = next((a for a in _read_computed_actions()
                    if a.get("Action Name") == EV_CHARGE_ACTION_NAME and (a.get("Status") or "").lower() == "aktiv"
                    and a.get("PV Surplus") and a.get("Execution Status") == "yes, started"), None)
    if not action:
        return

    # Optimierer-Aktion immer nur in der Buchfuehrung beenden (Wallbox laeuft weiter), damit nie
    # zwei "aktiv"-EV-Ladeaktionen nebeneinander stehen. Eine neue Fallback-Session nur eroeffnen,
    # wenn nicht ohnehin schon eine laeuft - die regelt dann einfach die weiterlaufende Wallbox mit.
    _convert_ev_charge_action_to_pv_surplus_fallback(action, config)
    if _find_active_pv_surplus_session(actions):
        return
    now_ms = time.time() * 1000
    target_kw = round(max(PV_SURPLUS_MIN_KW,
                          min(compute_wallbox_max_kw(config), action.get("Target Value") or PV_SURPLUS_MIN_KW)), 1)
    session = {"active": True, "target_kw": target_kw, "has_battery": read_home_battery_soc(config) is not None,
               "start_ms": int(now_ms), "planned_end_ms": _next_full_hour_ms(now_ms), "log": []}
    _append_pv_surplus_log(session, target_kw, note="von Optimierer-Aktion übernommen")
    _capture_pv_surplus_hour_prices(session, _hour_start_ms(now_ms))
    actions.append(session)
    _write_pv_surplus_actions(actions)


# ============================================================================
# Ladekontrolle "Auto laden": prueft waehrend einer laufenden Aktion (Optimierer-Aktion UND PV-Ueberschuss-
# Fallback-Session) jede Minute, ob die Wallbox TATSAECHLICH laedt - gemessene Ladeleistung > 0 und innerhalb von
# +-EV_CHARGE_CHECK_TOLERANCE_KW des Sollwerts. Der Befehl kann von Home Assistant fehlerfrei angenommen und trotzdem von
# Wallbox/Integration ignoriert werden (Auto nicht eingesteckt/freigegeben, Lastmanagement ...), ohne dass das
# Add-on es merkt.
#  - Abweichungen ("Wallbox laedt nicht" / "Ladeleistung weicht ab") werden im Log der Aktion vermerkt (nur beim
#    Wechsel, entprellt ueber EV_CHARGE_CHECK_DEBOUNCE_SAMPLES Messungen - kein Eintrag je Minute).
#  - Laedt die Wallbox nicht, wird der Startbefehl alle EV_CHARGE_RETRY_INTERVAL_SECONDS erneut gesendet (max.
#    EV_CHARGE_RETRY_MAX Mal).
#  - Wurde ueber die Aktion (Stunde) ueberwiegend NICHT geladen (mehr als die Haelfte der geplanten Zeit ohne
#    Ladeleistung), bekommt sie "Had Error" (rot umrandet, nach Ende als "Fehler" gelabelt) und eine Push-Meldung.
# Nicht gezaehlt wird: die Anlaufzeit nach Start/Wiederholung (EV_CHARGE_CHECK_GRACE_SECONDS), Zeiten ohne
# ladebereites Auto und ein voll geladenes Auto (kein Fehler des Add-ons). Eine Ladeleistung ausserhalb der Toleranz
# (aber > 0) wird protokolliert, zaehlt aber nicht als "nicht geladen".
# ============================================================================
EV_CHARGE_CHECK_INTERVAL_SECONDS = 60
EV_CHARGE_CHECK_GRACE_SECONDS = 180
EV_CHARGE_RETRY_GRACE_SECONDS = 120
EV_CHARGE_CHECK_NOT_CHARGING_KW = 0.1
EV_CHARGE_CHECK_TOLERANCE_KW = 2.0
EV_CHARGE_CHECK_DEBOUNCE_SAMPLES = 2
EV_CHARGE_CHECK_MAX_SAMPLE_GAP_SECONDS = 120
EV_CHARGE_CHECK_DEV_LOG_MIN_INTERVAL_SECONDS = 600
EV_CHARGE_CHECK_MIN_OBSERVED_SECONDS = 120
EV_CHARGE_CHECK_EV_FULL_SOC = 99
# Ab diesem Ladestand des Autos wird NUR noch geprueft, ob ueberhaupt geladen wird (> 0), nicht mehr die Abweichung vom Sollwert:
# darueber drosselt das Auto die Ladeleistung selbst (Ladekurve), eine niedrigere Leistung als vorgegeben ist dann normal.
EV_CHARGE_CHECK_DEVIATION_MAX_SOC = 90
EV_CHARGE_RETRY_INTERVAL_SECONDS = 180
EV_CHARGE_RETRY_MAX = 10


def _ev_check_kw(value):
    return f"{value:.1f}".replace(".", ",")


def _ev_check_classify(live_kw, target_kw, check_deviation=True):
    "'off' (laedt nicht), 'ok' (laedt wie vorgegeben) oder 'dev' (laedt, aber ausserhalb der Toleranz um den Sollwert - nur wenn check_deviation, siehe EV_CHARGE_CHECK_DEVIATION_MAX_SOC)."
    if live_kw <= EV_CHARGE_CHECK_NOT_CHARGING_KW:
        return "off"
    if not check_deviation or target_kw is None or abs(live_kw - target_kw) <= EV_CHARGE_CHECK_TOLERANCE_KW:
        return "ok"
    return "dev"


def ev_charge_check_step(state, target_kw, live_kw, paused_reason, now_ms, window_start_ms, window_end_ms, check_deviation=True, wallbox_status=None):
    """Ein Prueftakt fuer eine laufende 'Auto laden'-Aktion; aendert 'state' (der Zaehlerstand der Aktion, wird vom
    Aufrufer mit der Aktion gespeichert) und liefert {"messages": [Logzeilen ohne Uhrzeit], "retry": bool,
    "error": Fehlertext oder None}. paused_reason (Text oder None): keine Pruefung, solange z.B. das Auto nicht
    ladebereit/voll ist. window_start_ms/window_end_ms: geplantes Zeitfenster der Aktion (Grundlage fuer 'ueberwiegend
    nicht geladen'). wallbox_status (optional): roher Wallbox-Verbindungsstatus (z.B. 'awaiting_authorization') - wird nur an die
    Logzeilen 'Wallbox laedt nicht' und 'Wiederholung' angehaengt, damit man sieht, was die Wallbox gerade meldet."""
    result = {"messages": [], "retry": False, "error": None}
    if state.get("first_seen_ms") is None:
        state["first_seen_ms"] = now_ms
        state["grace_until_ms"] = now_ms + EV_CHARGE_CHECK_GRACE_SECONDS * 1000
    last_ms = state.get("last_ms")
    dt = 0.0 if last_ms is None else max(0.0, min((now_ms - last_ms) / 1000.0, EV_CHARGE_CHECK_MAX_SAMPLE_GAP_SECONDS))
    state["last_ms"] = now_ms

    if paused_reason:
        if state.get("paused") != paused_reason:
            state["paused"] = paused_reason
            result["messages"].append(f"{paused_reason} - Ladekontrolle pausiert")
        state["pending"], state["pending_n"] = None, 0
        return result
    if state.get("paused"):
        state["paused"] = None
        state["grace_until_ms"] = max(state.get("grace_until_ms") or 0, now_ms + EV_CHARGE_RETRY_GRACE_SECONDS * 1000)
        result["messages"].append("Ladekontrolle läuft wieder")
        return result
    if live_kw is None or now_ms < (state.get("grace_until_ms") or 0):
        return result

    sample = _ev_check_classify(live_kw, target_kw, check_deviation)
    key = {"ok": "ok_s", "dev": "dev_s", "off": "off_s"}[sample]
    state[key] = state.get(key, 0.0) + dt

    if sample == state.get("pending"):
        state["pending_n"] = state.get("pending_n", 0) + 1
    else:
        state["pending"], state["pending_n"] = sample, 1
    if state["pending_n"] >= EV_CHARGE_CHECK_DEBOUNCE_SAMPLES and sample != state.get("committed"):
        state["committed"] = sample
        announced = state.get("announced", "ok")
        target_text = "" if target_kw is None else f", Soll {_ev_check_kw(target_kw)} kW"
        status_text = f", Wallbox-Status: {wallbox_status}" if wallbox_status else ""
        if sample == "off" and announced != "off":
            state["announced"] = "off"
            result["messages"].append(f"Wallbox lädt nicht (gemessen {_ev_check_kw(live_kw)} kW{target_text}{status_text})")
        elif sample == "dev":
            if now_ms - state.get("dev_log_ms", 0) >= EV_CHARGE_CHECK_DEV_LOG_MIN_INTERVAL_SECONDS * 1000 and announced != "dev":
                state["dev_log_ms"] = now_ms
                state["announced"] = "dev"
                result["messages"].append(f"Ladeleistung weicht ab (gemessen {_ev_check_kw(live_kw)} kW{target_text}, erlaubt ±{_ev_check_kw(EV_CHARGE_CHECK_TOLERANCE_KW)} kW)")
        elif sample == "ok" and announced != "ok":
            state["announced"] = "ok"
            result["messages"].append(
                f"Wallbox lädt wieder ({_ev_check_kw(live_kw)} kW)" if announced == "off" else f"Ladeleistung wieder wie vorgegeben ({_ev_check_kw(live_kw)} kW)")

    # Wiederholung des Startbefehls, solange die Wallbox (entprellt) nicht laedt
    if sample == "off" and state.get("committed") == "off" and target_kw is not None:
        retries = state.get("retries", 0)
        last_retry_ms = state.get("last_retry_ms")
        if retries >= EV_CHARGE_RETRY_MAX:
            if not state.get("retries_exhausted"):
                state["retries_exhausted"] = True
                result["messages"].append(f"Keine weiteren Wiederholungen (max. {EV_CHARGE_RETRY_MAX})")
        elif last_retry_ms is None or now_ms - last_retry_ms >= EV_CHARGE_RETRY_INTERVAL_SECONDS * 1000:
            state["retries"] = retries + 1
            state["last_retry_ms"] = now_ms
            state["grace_until_ms"] = now_ms + EV_CHARGE_RETRY_GRACE_SECONDS * 1000
            result["retry"] = True
            status_text = f", Wallbox-Status: {wallbox_status}" if wallbox_status else ""
            result["messages"].append(f"Wiederholung {retries + 1}/{EV_CHARGE_RETRY_MAX}: Startbefehl wird erneut gesendet (Soll {_ev_check_kw(target_kw)} kW{status_text})")

    # Ueberwiegend nicht geladen? Schon vor Ende sicher, sobald die Zeit ohne Ladeleistung mehr als die Haelfte des
    # geplanten Zeitfensters ausmacht.
    if not state.get("error") and window_start_ms is not None and window_end_ms is not None:
        planned_s = max(1.0, (window_end_ms - window_start_ms) / 1000.0)
        if state.get("off_s", 0.0) > 0.5 * planned_s:
            state["error"] = True
            result["error"] = (f"Wallbox hat überwiegend nicht geladen ({round(state['off_s'] / 60)} von {round(planned_s / 60)} min "
                               f"ohne Ladeleistung)")
    return result


def ev_charge_check_finalize(state):
    "Abschluss nach dem Ende der Aktion (einmalig): Fehlertext, wenn ueber die beobachtete Zeit ueberwiegend nicht geladen wurde (und das nicht schon waehrend des Laufs festgestellt wurde), sonst None."
    if state.get("final"):
        return None
    state["final"] = True
    observed = state.get("ok_s", 0.0) + state.get("dev_s", 0.0) + state.get("off_s", 0.0)
    if state.get("error") or observed < EV_CHARGE_CHECK_MIN_OBSERVED_SECONDS:
        return None
    if state.get("off_s", 0.0) > 0.5 * observed:
        state["error"] = True
        return f"Wallbox hat überwiegend nicht geladen ({round(state['off_s'] / 60)} von {round(observed / 60)} min ohne Ladeleistung)"
    return None


def _ev_check_paused_reason(config):
    "Grund, warum die Ladekontrolle gerade nicht pruefen soll (kein Fehler des Add-ons), sonst None."
    if not is_car_ready_to_charge(config):
        return "Auto nicht ladebereit"
    ev_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge")
    if ev_soc is not None and ev_soc >= EV_CHARGE_CHECK_EV_FULL_SOC:
        return f"Auto ist voll geladen ({ev_soc:.0f} %)"
    return None


def _append_action_log(action, text):
    note = f"{_local_now().strftime('%H:%M Uhr')}: {text}"
    action["Log"] = (action.get("Log") + "\n" + note) if action.get("Log") else note


def _ev_check_computed_action(action, config, live_kw, paused_reason, now_ms, check_deviation=True):
    "Prueftakt fuer eine laufende Optimierer-'Auto laden'-Aktion; speichert die Aktion bei Aenderungen."
    state = action.setdefault("_evCheck", {})
    target_kw = action.get("Target Value")
    quarter_kw = _ev_quarter_kw(action, now_ms)
    if quarter_kw is not None:
        # Viertelstunden-Plan: Soll ist die Leistung der laufenden Viertelstunde; in einer pausierten Viertelstunde wird nicht auf Laden geprueft
        if quarter_kw <= 0:
            paused_reason = paused_reason or QUARTER_PAUSE_REASON
        else:
            target_kw = quarter_kw
    was_quarter_paused = state.get("paused") == QUARTER_PAUSE_REASON
    result = ev_charge_check_step(state, target_kw, live_kw, paused_reason, now_ms, action.get("Date Start"), action.get("Date End"), check_deviation, _read_mapped_raw_state(config, "wallbox_plugged"))
    for message in result["messages"]:
        # Die planmaessige Pause einer Viertelstunde steht schon im Viertelstunden-Plan - kein Extra-Logeintrag fuer Pause/Fortsetzen der Ladekontrolle
        if paused_reason == QUARTER_PAUSE_REASON and message.startswith(QUARTER_PAUSE_REASON):
            continue
        if was_quarter_paused and not paused_reason and message == "Ladekontrolle läuft wieder":
            continue
        _append_action_log(action, message)
    if result["retry"]:
        try:
            execute_car_charge_start(target_kw)
        except Exception as e:
            print(f"[Shyft] Ladekontrolle: Wiederholung des Startbefehls fehlgeschlagen: {e!r}")
            _append_action_log(action, f"Wiederholung fehlgeschlagen: {e}")
    if result["error"]:
        action["Had Error"] = True
        _append_action_log(action, f"Fehler - {result['error']}")
        notify_action_event(config, action, "Fehler (Wallbox lädt überwiegend nicht)", is_error=True)
    _update_computed_action(action)


def _ev_check_pv_session(session, config, live_kw, paused_reason, now_ms, check_deviation=True):
    "Prueftakt fuer eine aktive PV-Ueberschuss-Fallback-Session; der Aufrufer speichert die Sessions."
    state = session.setdefault("ev_check", {})
    target_kw = session.get("target_kw")
    result = ev_charge_check_step(state, target_kw, live_kw, paused_reason, now_ms, session.get("start_ms"), session.get("planned_end_ms"), check_deviation, _read_mapped_raw_state(config, "wallbox_plugged"))
    for message in result["messages"]:
        _append_pv_surplus_log(session, target_kw or 0, note=message)
    if result["retry"]:
        try:
            execute_car_charge_start(target_kw)
        except Exception as e:
            print(f"[Shyft] Ladekontrolle: Wiederholung des Startbefehls fehlgeschlagen: {e!r}")
            _append_pv_surplus_log(session, target_kw or 0, note=f"Wiederholung fehlgeschlagen: {e}")
    if result["error"]:
        session["had_error"] = True
        _append_pv_surplus_log(session, target_kw or 0, note=f"Fehler - {result['error']}")
        notify_action_event(config, _pv_surplus_session_to_action(session, config), "Fehler (Wallbox lädt überwiegend nicht)", is_error=True)


def _monitor_ev_charging_locked(config):
    now_ms = time.time() * 1000
    live_kw = _read_mapped_numeric(config, "wallbox_current_charging_power")
    paused_reason = _ev_check_paused_reason(config)
    ev_soc = _read_mapped_numeric(config, "electronicvehicle_state_of_charge")
    check_deviation = ev_soc is None or ev_soc < EV_CHARGE_CHECK_DEVIATION_MAX_SOC  # ohne Ladestand-Sensor wie bisher immer pruefen

    for action in _read_computed_actions():
        if action.get("Action Name") != EV_CHARGE_ACTION_NAME:
            continue
        is_running = ((action.get("Status") or "").lower() == "aktiv" and action.get("Execution Status") == "yes, started"
                      and not action.get("_convertedToPvSurplusFallback"))
        if is_running:
            if live_kw is not None or paused_reason:
                _ev_check_computed_action(action, config, live_kw, paused_reason, now_ms, check_deviation)
        elif "_evCheck" in action and not action["_evCheck"].get("final"):
            error = ev_charge_check_finalize(action["_evCheck"])
            if error:
                action["Had Error"] = True
                _append_action_log(action, f"Fehler - {error}")
                notify_action_event(config, action, "Fehler (Wallbox lädt überwiegend nicht)", is_error=True)
            _update_computed_action(action)

    sessions = _read_pv_surplus_actions()
    changed = False
    for session in sessions:
        if session.get("active"):
            if live_kw is not None or paused_reason:
                _ev_check_pv_session(session, config, live_kw, paused_reason, now_ms, check_deviation)
                changed = True
        elif "ev_check" in session and not session["ev_check"].get("final"):
            error = ev_charge_check_finalize(session["ev_check"])
            if error:
                session["had_error"] = True
                _append_pv_surplus_log(session, session.get("target_kw") or 0, note=f"Fehler - {error}")
                notify_action_event(config, _pv_surplus_session_to_action(session, config), "Fehler (Wallbox lädt überwiegend nicht)", is_error=True)
            changed = True
    if changed:
        _write_pv_surplus_actions(sessions)


def monitor_ev_charging():
    "Minuetlicher Job (siehe Modulkommentar oben): Ladekontrolle fuer 'Auto laden'. Laeuft nur, wenn weder der Aktions-Poll noch der PV-Ueberschuss-Tick gerade arbeiten (sonst naechste Minute)."
    if is_demo_mode():
        return
    config = _read_current_config()
    if not (_is_ev_wallbox_configured(config) and is_action_type_enabled(config, EV_CHARGE_ACTION_NAME)):
        return
    if not (config.get("sensorMappings", {}) or {}).get("wallbox_current_charging_power"):
        return  # ohne Ladeleistungs-Sensor laesst sich nichts pruefen
    if not _action_processing_lock.acquire(blocking=False):
        return
    try:
        if not _pv_surplus_lock.acquire(blocking=False):
            return
        try:
            _monitor_ev_charging_locked(config)
        finally:
            _pv_surplus_lock.release()
    finally:
        _action_processing_lock.release()


def monitor_ev_charging_periodically():
    with app.app_context():
        try:
            monitor_ev_charging()
        except Exception as e:
            print("[Shyft] Ladekontrolle fehlgeschlagen:", repr(e))


def _active_optimizer_ev_charge_action():
    """Die aktuell aktive, wirklich gestartete Optimierer-'Auto laden'-Aktion (COMPUTED_ACTIONS_PATH),
    falls vorhanden - AUSSER sie ist selbst schon als PV-Ueberschuss markiert (PV Surplus=True): die
    uebergibt _recheck_active_pv_surplus_optimizer_action separat an die Fallback-Session. Grundlage
    fuer die Uebernahme in _run_pv_surplus_charging_tick_impl (else-Zweig), damit nie zwei 'Auto
    laden'-Aktionen (eine Optimierer-, eine Fallback-Session) gleichzeitig als aktiv auftauchen."""
    return next((a for a in _read_computed_actions()
                 if a.get("Action Name") == EV_CHARGE_ACTION_NAME and (a.get("Status") or "").lower() == "aktiv"
                 and a.get("Execution Status") == "yes, started" and not a.get("PV Surplus")), None)


def _convert_ev_charge_action_to_pv_surplus_fallback(action, config):
    """Beendet eine Optimierer-'Auto laden'-Aktion NUR in der Buchfuehrung (Status -> 'beendet'),
    OHNE die Wallbox anzufassen (kein execute_car_charge_stop) - die laedt ja bereits und soll das
    unterbrechungsfrei weiter tun, jetzt aber von der PV-Ueberschussladen-Fallback-Session verwaltet.
    Verhindert, dass beide gleichzeitig als 'aktiv' auftauchen (siehe readShyftActions, das beide
    Stores zusammenfuehrt, und _run_pv_surplus_charging_tick_impl).

    Zwei unabhaengige Nachbearbeitungs-Pfade koennten diese Aktion sonst trotzdem noch (ein zweites
    Mal) beenden und dabei die Wallbox stoppen: _reconcile_computed_actions (prueft dafuer das Flag
    _convertedToPvSurplusFallback unten) UND process_shyft_actions, dessen Ende-Trigger laut eigenem
    Docstring bewusst "regardless of Status" ist und nur ueber die persistierte endedShyftActionIds-
    Liste ausgeschlossen werden kann - deshalb wird die Aktion hier zusaetzlich sofort in diese Liste
    eingetragen, genau wie ein "echtes" Beenden es auch taete."""
    action["Status"] = "beendet"
    action["_convertedToPvSurplusFallback"] = True
    timestamp = _local_now().strftime("%H:%M Uhr")
    note = f"{timestamp}: in PV-Überschussladen (Fallback) umgewandelt - Wallbox lädt unverändert weiter"
    action["Log"] = (action.get("Log") + "\n" + note) if action.get("Log") else note
    _update_computed_action(action)

    action_id = action.get("_id")
    if action_id:
        ended_ids = set(config.get("endedShyftActionIds", []))
        if action_id not in ended_ids:
            ended_ids.add(action_id)
            config["endedShyftActionIds"] = sorted(ended_ids)
            _write_current_config(config)


# ============================================================================
# Warmwasser (DHW) - zweiter Aktionstyp nach demselben Muster wie "Auto laden": Berechnung aus
# output_csv, Reconciliation ueber die generische _reconcile_computed_actions. Die Aktivierung
# selbst (execute_hot_water_activate) bleibt ein "single-action" Aktionstyp ohne eigenes
# Ende-Verhalten - ein Ende-Verhalten gibt es aber fuer den separaten Solltemperatur-Boost (siehe
# _start_dhw_target_temp_boost/_end_dhw_target_temp_restore weiter oben). Kein Live-Anschluss-Check
# wie bei "Auto laden" und keine PV-Ueberschuss-Sonderbehandlung.
# ============================================================================

DHW_ACTION_NAME = "Warmwasser"
DHW_ID_PREFIX = "warmwasser"
HP_HW_TRIGGER_KW = 0.2
# Default wie im Konfigurationsfeld "Temperatur Obergrenze (°C)" (hpMaxSupplyTempC, www/app.js).
HP_MAX_SUPPLY_TEMP_DEFAULT_C = 55


def _is_heatpump_configured(config):
    "Waermepumpe eingerichtet UND aktiv - mit aktivem Heizstab (siehe heating_rod_active) ist sie deaktiviert."
    return bool(config.get("integrationMappings", {}).get("waermepumpe")) and not heating_rod_active(config)


def _is_hot_water_device_configured(config):
    "Es gibt ein aktives Geraet fuer die Warmwasserbereitung: die Waermepumpe oder (ersatzweise) der Heizstab."
    return _is_heatpump_configured(config) or heating_rod_active(config)


def _dhw_action_id(hour_start):
    return f"{DHW_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"


def compute_dhw_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base=None, net_profit_opt=None, x_sum_total=None):
    """Berechnet fuer alle Stunden des aktuellsten Optimierungslaufs, ob eine
    "Warmwasser"-Aktion existieren soll (HP_HW >= HP_HW_TRIGGER_KW) - analog zu
    compute_ev_charge_actions, siehe dort fuer die generelle Struktur (Stunde 0 = die gerade
    laufende Stunde: Date Start = jetzt, Status = aktiv, sonst geplant mit Stundenbeginn) UND fuer
    net_profit_base/net_profit_opt/x_sum_total (siehe _action_energy_savings)."""
    result = {}
    if not _is_hot_water_device_configured(config):
        return result
    row_count = len(output_rows)
    for i in range(row_count):
        output_row = output_rows[i]
        is_current_hour = (i == 0)

        hp_hw = _safe_float(output_row.get("HP_HW"))
        if hp_hw < HP_HW_TRIGGER_KW:
            continue

        hour_start = start + timedelta(hours=i)
        t_hw = _safe_float(output_row.get("T_HW"))
        next_row = output_rows[i + 1] if i + 1 < len(output_rows) else output_row
        target_t_hw = float(next_row.get("T_HW") or t_hw)
        # Nie ueber die Temperatur-Obergrenze des aktiven Geraets (Heizstab bzw. Waermepumpe) hinaus.
        target_t_hw = min(target_t_hw, dhw_max_temp_c(config))

        date_start_ms = int(datetime.now(timezone.utc).timestamp() * 1000) if is_current_hour else int(hour_start.timestamp() * 1000)
        date_end_ms = int((hour_start + timedelta(hours=1)).timestamp() * 1000)
        energy = hp_hw * _hour_fraction_ms(date_start_ms, date_end_ms)
        savings, costsbase, costsopt = _action_energy_savings(energy, net_profit_base, net_profit_opt, x_sum_total)

        action = {
            "_id": _dhw_action_id(hour_start),
            "Action Name": DHW_ACTION_NAME,
            "Action Trigger Type": "Optimizer",
            "Energy (electr)": energy,
            "Start Value": t_hw,
            "Status": "aktiv" if is_current_hour else "geplant",
            "Target Value": target_t_hw,
            "Savings": savings,
            "costsbase": costsbase,
            "costsopt": costsopt,
            "Date Start": date_start_ms,
            "Date End": date_end_ms,
            "Optimizer Run": optimizer_run_id,
            "Execution Status": "yes, planned" if is_action_type_enabled(config, DHW_ACTION_NAME) else "no, deactivated",
            "Subtitle": f"Von {round(t_hw)} °C auf {round(target_t_hw)} °C erwärmen ({energy:.1f} kWh elektr.)",
        }
        result[i] = action

    _apply_dhw_start_shift(config, result, output_rows, start)
    return result


def _dhw_pv_share(output_row):
    "Anteil des Waermepumpenstroms dieser Stunde, der direkt aus PV kommt (0..1) - ueberwiegend PV-betriebene Stunden werden nicht verschoben."
    hp_total = _safe_float(output_row.get("HP_FH")) + _safe_float(output_row.get("HP_HW"))
    return _safe_float(output_row.get("PV_HP")) / hp_total if hp_total > 0 else 0.0


def _apply_dhw_start_shift(config, result, output_rows, start):
    """Warmwasser laeuft typischerweise bis zu 60 Minuten und hat kein genaues Ende. Faellt der Preis in den ersten 15/30 Minuten staerker, als er in der Stunde
    danach steigt, wird der Start (bei mehreren Stunden hintereinander: der des ganzen Vorgangs) um 15 bzw. 30 Minuten verschoben - sonst startet er zur vollen
    Stunde (siehe quarter_plan.best_start_shift). Das Ende verschiebt sich mit (der Vorgang behaelt seine Dauer; eine Ueberschneidung mit der Folgestunde ist
    unkritisch). Nie auf die letzte Viertelstunde, die laufende Stunde startet sofort. Der Preisgewinn fliesst in die Ersparnis der ersten Aktion ein."""
    if not result or not is_quarter_control_enabled(config, DHW_ACTION_NAME):
        return
    prices = _action_quarter_prices(config, start, len(output_rows) + 1)
    if prices is None:
        return
    runs = []
    for i in sorted(result):
        if runs and runs[-1][-1] == i - 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    for run in runs:
        if run[0] == 0:
            continue
        if any(_dhw_pv_share(output_rows[i]) > DHW_SHIFT_MAX_PV_SHARE for i in run):
            continue
        run_quarters = 4 * len(run)
        window = prices[4 * run[0]:4 * run[0] + run_quarters + DHW_MAX_START_SHIFT_QUARTERS]
        shift, nominal, shifted = quarter_plan.best_start_shift(window, run_quarters, DHW_MAX_START_SHIFT_QUARTERS, DHW_MIN_SHIFT_GAIN_EUR)
        if shift <= 0:
            continue
        first, last = result[run[0]], result[run[-1]]
        original_start = first["Date Start"]
        first["Date Start"] += shift * QUARTER_MS
        last["Date End"] += shift * QUARTER_MS
        saving = sum(result[i].get("Energy (electr)") or 0.0 for i in run) * (nominal - shifted)
        if saving > 0:
            first["Savings"] = (first.get("Savings") or 0.0) + saving
            if first.get("costsopt") is not None:
                first["costsopt"] = first["costsopt"] - saving
            first["_qpSavingEur"] = round(saving, 4)
        first["Subtitle"] = f"{first.get('Subtitle', '')} | Start {_clock_text(first['Date Start'])} statt {_clock_text(original_start)} (günstigere Viertelstunden)"


# ============================================================================
# Heizung (Raumtemperatur-Sollwert) - dritter Aktionstyp nach demselben Muster wie "Warmwasser":
# Start/Ende sind bereits generisch abgedeckt, da "Heizung Soll-Temperatur" ein normaler
# AUTO_MANAGED_CONTROLS-Eintrag ist (siehe ACTION_NAME_TO_CONTROL_KEY/execute_auto_managed_action in
# handle_shyft_action_start/end) - keine Sonderbehandlung wie bei "Auto laden"/"Warmwasser" noetig.
# ============================================================================

HEIZUNG_ACTION_NAME = "Heizung Soll-Temperatur"
HEIZUNG_ID_PREFIX = "heizung_soll"
# Plausibler Bereich fuer den Heizungs-Sollwert (°C) - der Optimierer-Wert T_i_Target wird darauf begrenzt.
# Untergrenze wie im Optimierer (run_SHEMS.jl): T_i_min - 4, mit T_i_min = "Gewuenschte Raumtemperatur
# (mindestens)" (hpHeatingTargetTempMin, Default wie im Konfigurationsfeld in www/app.js).
HEIZUNG_T_I_MIN_DEFAULT_C = 21
HEIZUNG_TARGET_MIN_OFFSET_C = 4
HEIZUNG_TARGET_MAX_C = 25


def _heizung_default_temp(config):
    """Standard-Temperatur der Heizung (°C, ganze Grad): die gewuenschte Raumtemperatur (hpHeatingTargetTempMin, darf
    eine Nachkommastelle haben) kaufmaennisch gerundet - das ist der Sollwert, der am Geraet ankommt. Darauf wird nach
    einer Heizungs-Aktion zurueckgestellt, Aktionen mit genau diesem Sollwert gibt es nicht."""
    return _round_half_up(_safe_float(config.get("hpHeatingTargetTempMin"), HEIZUNG_T_I_MIN_DEFAULT_C))


def _end_heizung_restore_default(action, config):
    """Ende einer Heizungs-Aktion: Sollwert zurueck auf die Standard-Temperatur (_heizung_default_temp) -
    ausser die unmittelbar folgende Stunde hat eine geplante, aktivierte Heizungs-Aktion (anderer Sollwert,
    gleiche wuerden schon als Verlaengerung zusammengefasst): die setzt ihren Wert direkt danach selbst,
    ein Zwischenschritt ueber die Standard-Temperatur waere nur ein unnoetiger Sollwert-Sprung."""
    end_ms = action.get("Date End")
    if end_ms is not None:
        for other in _read_computed_actions():
            if (other.get("Action Name") == HEIZUNG_ACTION_NAME and other.get("_id") != action.get("_id")
                    and other.get("Date Start") is not None and abs(other["Date Start"] - end_ms) < 60000
                    and (other.get("Status") or "").lower().startswith("geplant")
                    and other.get("Execution Status") == "yes, planned"):
                return
    execute_auto_managed_action("heating_target_temp", "start", _heizung_default_temp(config))


def _heizung_action_id(hour_start):
    return f"{HEIZUNG_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"


def compute_heizung_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base=None, net_profit_opt=None, x_sum_total=None):
    """Berechnet fuer alle Stunden des aktuellsten Optimierungslaufs, ob
    eine "Heizung Soll-Temperatur"-Aktion existieren soll - analog zu compute_dhw_actions. Trigger:
    T_i_Target (auf 0 Stellen gerundet, auf den plausiblen Bereich begrenzt) weicht von der Standard-
    Temperatur ab (= "Gewuenschte Raumtemperatur (mindestens)", hpHeatingTargetTempMin, siehe
    _heizung_default_temp). Will der Optimierer die Standard-Temperatur einstellen, wird KEINE Aktion
    erzeugt (Nutzer-Vorgabe): eine vorherige Aktion mit anderem Sollwert stellt bei ihrem Ende selbst auf
    die Standard-Temperatur zurueck (siehe _end_heizung_restore_default).
    Steht "heatpump_heating_activated" explizit auf Aus, werden gar keine Heizungs-Aktionen erzeugt
    (Warmwasser/compute_dhw_actions ist davon unberuehrt) - nicht zugeordnet/nicht lesbar (None)
    blockiert nichts, um bestehende Installationen ohne diesen Sensor nicht stillzulegen. Wie bei
    "heatpump_on_off" (siehe compute_energy_flow_data) zaehlt jeder Zustand ausser 'off' als an -
    Sensoren liefern hier oft Betriebsmodi wie 'auto'/'heat'/'eco' statt eines reinen Schalters."""
    result = {}
    if not _is_heatpump_configured(config):
        return result
    if _read_mapped_bool_on(config, "heatpump_heating_activated", anything_but_off=True) is False:
        return result

    t_i_min = _safe_float(config.get("hpHeatingTargetTempMin"), HEIZUNG_T_I_MIN_DEFAULT_C)
    target_min = round(t_i_min - HEIZUNG_TARGET_MIN_OFFSET_C, 1)
    default_temp = _heizung_default_temp(config)

    row_count = len(output_rows)
    # Ganze Grad, kaufmaennisch gerundet (wie der Wert, der am Geraet ankommt): so bleibt es bei wenigen, ruhigen
    # Sollwert-Stufen, und die Aktion zeigt genau den Sollwert, der gesendet wird. Faellt der gerundete Wert auf die
    # (ebenfalls gerundete) Standard-Temperatur, gibt es keine Aktion.
    targets = [_round_half_up(max(target_min, min(HEIZUNG_TARGET_MAX_C, _safe_float(r.get("T_i_Target"))))) for r in output_rows]
    quarter_prices = _action_quarter_prices(config, start, row_count) if is_quarter_control_enabled(config, HEIZUNG_ACTION_NAME) else None
    prev_end = None  # Sollwert, mit dem die Vorstunde endete (fuer Spruenge um :15/:30, siehe _heizung_segments)
    for i in range(row_count):
        output_row = output_rows[i]
        is_current_hour = (i == 0)
        hour_start = start + timedelta(hours=i)
        hour_ms = int(hour_start.timestamp() * 1000)
        t_i = _safe_float(output_row.get("T_i"))
        hp_fh = _safe_float(output_row.get("HP_FH"))

        segments = _heizung_segments(i, targets, quarter_prices, prev_end)
        prev_end = segments[-1][2]
        for q_from, q_to, target_value in segments:
            if target_value == default_temp:
                continue  # Standard-Temperatur: keine Aktion noetig (siehe Docstring)
            date_start_ms = int(datetime.now(timezone.utc).timestamp() * 1000) if (is_current_hour and q_from == 0) else hour_ms + q_from * QUARTER_MS
            date_end_ms = hour_ms + q_to * QUARTER_MS
            # Energie anteilig: ganze Stunde, ab Start der laufenden Stunde zeitanteilig, geteilte Stunde je nach Dauer des Abschnitts
            energy = hp_fh * ((q_to - q_from) / 4.0 if (q_from, q_to) != (0, 4) else _hour_fraction_ms(date_start_ms, date_end_ms))
            savings, costsbase, costsopt = _action_energy_savings(energy, net_profit_base, net_profit_opt, x_sum_total)
            action_id = _heizung_action_id(hour_start) if q_from == 0 else f"{HEIZUNG_ID_PREFIX}_{hour_ms + q_from * QUARTER_MS}"
            subtitle = f"Soll: {format(target_value, 'g').replace('.', ',')} °C ({energy:.1f} kWh elektr.)"
            if (q_from, q_to) != (0, 4):
                subtitle += f" | {_clock_text(hour_ms + q_from * QUARTER_MS)}-{_clock_text(hour_ms + q_to * QUARTER_MS)} Uhr (Preissprung innerhalb der Stunde)"
            action = {
                "_id": action_id,
                "Action Name": HEIZUNG_ACTION_NAME,
                "Action Trigger Type": "Optimizer",
                "Energy (electr)": energy,
                "Start Value": t_i,
                "Status": "aktiv" if (is_current_hour and q_from == 0) else "geplant",
                "Target Value": target_value,
                "Savings": savings,
                "costsbase": costsbase,
                "costsopt": costsopt,
                "Date Start": date_start_ms,
                "Date End": date_end_ms,
                "Optimizer Run": optimizer_run_id,
                "Execution Status": "yes, planned" if is_action_type_enabled(config, HEIZUNG_ACTION_NAME) else "no, deactivated",
                "Subtitle": subtitle,
            }
            result[i if q_from == 0 else (i, q_from)] = action

    return result


def _heizung_segments(i, targets, quarter_prices, prev_end=None):
    """Abschnitte [(von_viertelstunde, bis_viertelstunde, Sollwert)] der Stunde i fuer "Heizung Soll-Temperatur". Normal ein Abschnitt mit dem Sollwert der Stunde.
    Springt der Preis INNERHALB der Stunde um mehr als HEIZUNG_PRICE_JUMP_EUR zwischen zwei Viertelstunden (typisch bei variablen Netzentgelten, Modul 3), ist der
    Stundenwert des Optimierers ein Mittelwert beider Preisniveaus. Die Stunde wird am Sprung geteilt, je nach Lage des Sprungs:
    - Sprung um :15 oder :30 (frueh in der Stunde): davor gilt der Sollwert, mit dem die Vorstunde ENDETE (prev_end - bei einer ungeteilten Vorstunde deren Wert,
      bei einer Vorstunde mit Sprung um :45 der Wert ihres zweiten Abschnitts), danach der Sollwert der Stunde selbst.
    - Sprung um :45 (spaet in der Stunde): davor gilt der Sollwert der Stunde selbst, danach der der Folgestunde.
    prev_end wird von compute_heizung_actions von vorne nach hinten mitgefuehrt (kein Zirkelbezug); ohne Angabe gilt der Sollwert der Vorstunde. Dadurch kommt
    jeder Optimierer-Wert nur in seiner Reihenfolge vor: ein Verlauf, der beim Optimierer monoton ist, bleibt es auch mit den Viertelstunden-Abschnitten.
    Die laufende Stunde (i = 0) wird nicht geteilt."""
    own = targets[i]
    if i == 0 or quarter_prices is None or len(quarter_prices) < 4 * (i + 1):
        return [(0, 4, own)]
    jump_quarter, _ = quarter_plan.largest_price_step(quarter_prices[4 * i:4 * i + 4], HEIZUNG_PRICE_JUMP_EUR)
    if jump_quarter is None:
        return [(0, 4, own)]
    if jump_quarter >= 3:
        before = own
        after = targets[i + 1] if i + 1 < len(targets) else own
    else:
        before = prev_end if prev_end is not None else targets[i - 1]
        after = own
    if before == after:
        return [(0, 4, before)]
    return [(0, jump_quarter, before), (jump_quarter, 4, after)]


# ============================================================================
# Sonstiger Verbraucher (Other Device) - vierter Aktionstyp nach demselben Muster. Schlanker als
# die anderen drei: kein Target Value/Start Value, da "Verbraucher an" ein reiner Ein/Aus-Schalter
# ist (kein Zielwert zu verfolgen) - Savings/costsbase/costsopt bekommt er trotzdem, nach derselben
# Verbrauchsanteils-Formel wie Auto laden/Warmwasser/Heizung (siehe _action_energy_savings). Start/
# Ende sind bereits generisch abgedeckt (AUTO_MANAGED_CONTROLS-Eintrag "consumer_on_off", switch-Typ - siehe
# ACTION_NAME_TO_CONTROL_KEY/execute_auto_managed_action in handle_shyft_action_start/end).
# ============================================================================

OD_ACTION_NAME = "Verbraucher an"
OD_ID_PREFIX = "verbraucher_an"
OD_POWER_MIN_KW = 0.1
# Der Optimierer kann bei manchen Laeufen Artefakte mit sehr grossen OD_Power-Werten ausgeben, die
# nicht triggern sollen (siehe Nutzer-Vorgabe) - alles ab hier gilt als Artefakt, nicht als echter Bedarf.
OD_POWER_MAX_KW = 99


def _is_other_device_configured(config):
    return bool(config.get("integrationMappings", {}).get("sonstiger_verbraucher"))


def _od_action_id(hour_start):
    return f"{OD_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"


def compute_od_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base=None, net_profit_opt=None, x_sum_total=None):
    """Berechnet fuer alle Stunden des aktuellsten Optimierungslaufs, ob eine
    "Verbraucher an"-Aktion existieren soll - analog zu compute_dhw_actions/compute_heizung_actions,
    aber ohne Zielwert (reiner Ein/Aus-Schalter). Trigger: OD_Power liegt strikt zwischen
    OD_POWER_MIN_KW und OD_POWER_MAX_KW (ausserhalb dieses Bereichs entweder kein nennenswerter
    Bedarf oder ein Optimierer-Artefakt, siehe OD_POWER_MAX_KW)."""
    result = {}
    if not _is_other_device_configured(config):
        return result

    row_count = len(output_rows)
    for i in range(row_count):
        output_row = output_rows[i]
        is_current_hour = (i == 0)

        od_power = _safe_float(output_row.get("OD_Power"))
        if not (OD_POWER_MIN_KW < od_power < OD_POWER_MAX_KW):
            continue

        hour_start = start + timedelta(hours=i)
        date_start_ms = int(datetime.now(timezone.utc).timestamp() * 1000) if is_current_hour else int(hour_start.timestamp() * 1000)
        date_end_ms = int((hour_start + timedelta(hours=1)).timestamp() * 1000)
        energy = od_power * _hour_fraction_ms(date_start_ms, date_end_ms)
        savings, costsbase, costsopt = _action_energy_savings(energy, net_profit_base, net_profit_opt, x_sum_total)
        action = {
            "_id": _od_action_id(hour_start),
            "Action Name": OD_ACTION_NAME,
            "Action Trigger Type": "Optimizer",
            "Energy (electr)": energy,
            "Status": "aktiv" if is_current_hour else "geplant",
            "Subtitle": f"{od_power:.1f} kW",
            "Savings": savings,
            "costsbase": costsbase,
            "costsopt": costsopt,
            "Date Start": date_start_ms,
            "Date End": date_end_ms,
            "Optimizer Run": optimizer_run_id,
            "Execution Status": "yes, planned" if is_action_type_enabled(config, OD_ACTION_NAME) else "no, deactivated",
        }
        result[i] = action

    return result


# ============================================================================
# Batterie - fuenfter, sechster, siebter Aktionstyp. "Batterie netzladen" zuerst; "Batterie-Laden
# verschieben" und "Batterie-Entladen verschieben" folgen (siehe BATTERY_DISCHARGE_SHIFT_*-
# Platzhalter unten, schon reserviert fuer den Vorrang-Check). Alle drei sind reine
# HA-Automation-Aktionstypen (kein AUTO_MANAGED_CONTROLS-Direktzugriff, siehe
# BATTERY_SHIFT_ACTOR_KEYS) und teilen sich denselben "Beenden"-Automation-Actor
# (actorMappings.battery_action_stop, siehe handle_shyft_action_end).
# ============================================================================

BATTERY_GRID_CHARGE_ACTION_NAME = "Batterie netzladen"
BATTERY_GRID_CHARGE_ID_PREFIX = "batterie_netzladen"
BATTERY_GRID_CHARGE_TRIGGER_KW = 0.2
# Wieviel vom PV-Batterie-Fluss (PV_B) zusaetzlich zum reinen Netz-Batterie-Fluss (GR_B) in den
# Zielwert einfliesst - Vorgabe des Nutzers, keine physikalische Herleitung.
BATTERY_GRID_CHARGE_PV_WEIGHT = 0.6
# In Stunden mit vorhergesagtem Sonnenschein (PV_sum_44 > 0) wird auf diesen SOC gedeckelt, damit
# noch Puffer fuer unvorhergesehenen PV-Strom bleibt: liegt der AKTUELLE SOC_B schon darueber,
# entfaellt die Aktion fuer diese Stunde komplett; sonst wird der Zielwert so weit reduziert, dass
# die Ladung genau bei diesem SOC endet (ueber die konfigurierte Batteriekapazitaet umgerechnet).
BATTERY_SUNSHINE_SOC_CAP_PCT = 95

# "Batterie-Entladen verschieben" hat Vorrang vor "Batterie netzladen" (siehe
# compute_battery_grid_charge_actions) - Name/ID-Prefix sind hier schon reserviert, auch wenn die
# zugehoerige compute_battery_discharge_shift_actions erst in einem spaeteren Schritt folgt; bis
# dahin liefert _discharge_shift_reserved_for_hour immer False (leerer Store fuer diesen Namen).
BATTERY_DISCHARGE_SHIFT_ACTION_NAME = "Batterie-Entladen verschieben"
BATTERY_DISCHARGE_SHIFT_ID_PREFIX = "batterie_entladen_verschieben"


def _is_battery_configured(config):
    return bool(config.get("integrationMappings", {}).get("batterie"))


def _battery_grid_charge_action_id(hour_start):
    return f"{BATTERY_GRID_CHARGE_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"


def _discharge_shift_reserved_for_hour(hour_start):
    "True, wenn fuer diese Stunde schon eine geplante oder aktive 'Batterie-Entladen verschieben'-Aktion existiert - die hat Vorrang vor 'Batterie netzladen'."
    action_id = f"{BATTERY_DISCHARGE_SHIFT_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"
    for a in _read_computed_actions():
        if a.get("_id") == action_id and (a.get("Status") or "").lower() in ("aktiv", "geplant"):
            return True
    return False


def compute_battery_grid_charge_actions(config, output_rows, input_rows, start, optimizer_run_id):
    """Berechnet fuer alle Stunden des aktuellsten Optimierungslaufs, ob
    eine "Batterie netzladen"-Aktion existieren soll. Trigger: GR_B > BATTERY_GRID_CHARGE_TRIGGER_KW.
    Keine Aktion, wenn fuer dieselbe Stunde schon "Batterie-Entladen verschieben" reserviert ist
    (siehe _discharge_shift_reserved_for_hour) - das hat Vorrang. In Stunden mit vorhergesagtem
    Sonnenschein greift zusaetzlich die 95%-Deckelung (siehe BATTERY_SUNSHINE_SOC_CAP_PCT).
    Unabhaengig davon wird der Zielwert immer auf den in der Konfiguration eingetragenen Wert "Max. Lade/Entladeleistung"
    (batteryMaxChargeKw) gedeckelt. Bewusst KEIN Wert aus Home Assistant: "battery_charge_limit_current" beschreibt Shyft
    selbst, als Deckel gelesen druckte der zuletzt geschriebene Wert alle folgenden Zielwerte (Nutzer-Vorgabe)."""
    result = {}
    if not _is_battery_configured(config):
        return result

    battery_capacity_kwh = config.get("batteryCapacityKwh")

    row_count = len(output_rows)
    for i in range(row_count):
        output_row = output_rows[i]
        is_current_hour = (i == 0)

        gr_b = _safe_float(output_row.get("GR_B"))
        if gr_b <= BATTERY_GRID_CHARGE_TRIGGER_KW:
            continue

        hour_start = start + timedelta(hours=i)
        if _discharge_shift_reserved_for_hour(hour_start):
            continue

        pv_b = _safe_float(output_row.get("PV_B"))
        energy = gr_b + BATTERY_GRID_CHARGE_PV_WEIGHT * pv_b
        energy_before_caps = energy  # nur fuer den Diagnose-Log unten
        soc_now = _safe_float(output_row.get("SOC_B"))

        pv_sum_forecast = _safe_float(output_row.get("PV_sum_44"))
        sunshine_cap_kw = None
        if pv_sum_forecast > 0:
            if soc_now >= BATTERY_SUNSHINE_SOC_CAP_PCT:
                continue  # Ausnahme: SOC ist bei Sonnenschein bereits am 95%-Deckel, keine Aktion
            if battery_capacity_kwh:
                max_kwh_this_hour = (BATTERY_SUNSHINE_SOC_CAP_PCT - soc_now) / 100 * battery_capacity_kwh
                sunshine_cap_kw = max(0.0, max_kwh_this_hour)
                energy = min(energy, sunshine_cap_kw)

        # Zusaetzlich immer auf die konfigurierte "Max. Lade/Entladeleistung" gedeckelt (der Optimierer nimmt intern pauschal
        # 50% der Kapazitaet als Leistungsgrenze an, was von der echten Geraetegrenze abweichen kann).
        static_max_charge_kw = config.get("batteryMaxChargeKw")
        if static_max_charge_kw:
            energy = min(energy, max(0.0, static_max_charge_kw))

        next_row = output_rows[i + 1] if i + 1 < len(output_rows) else None
        soc_next = _safe_float(next_row.get("SOC_B")) if next_row is not None else soc_now
        target_value = round(energy, 1)
        # Greift ein Deckel, ist der geplante Ziel-Ladestand nicht erreichbar - den angezeigten Wert passend herunterrechnen.
        soc_shown = soc_next
        if energy < energy_before_caps and battery_capacity_kwh:
            soc_shown = min(soc_next, soc_now + energy / battery_capacity_kwh * 100)

        # Diagnose-Log (nur laufende und naechste Stunde, sonst zu viele Zeilen je Lauf): woraus sich der Zielwert zusammensetzt - Netzanteil
        # (GR_B), PV-Anteil (PV_B), welche Deckel greifen - und was der Plan fuer die Stunde insgesamt an Ladestand-Aenderung vorsieht (die
        # Zielleistung ist ein Limit fuer die GESAMTE Ladeleistung, siehe Nutzer-Frage "Netzladen mit 1,2 kW trotz 2,6 kW PV-Prognose").
        if i <= 1:
            planned_kwh = (soc_next - soc_now) / 100 * battery_capacity_kwh if battery_capacity_kwh else None
            planned_text = f"{planned_kwh:.2f}" if planned_kwh is not None else "?"
            sunshine_text = f"{sunshine_cap_kw:.2f}" if sunshine_cap_kw is not None else "kein Deckel"
            print(f"[Shyft] Netzladen-Zielwert {hour_start.isoformat()} (Stunde {i}): GR_B={gr_b:.2f} kW, PV_B={pv_b:.2f} kW, "
                  f"GR_B+{BATTERY_GRID_CHARGE_PV_WEIGHT}*PV_B={energy_before_caps:.2f} kW, Sonnen-Deckel 95 %={sunshine_text}, "
                  f"Max-Ladeleistung={static_max_charge_kw!r} -> Ziel {target_value:.1f} kW; "
                  f"SOC_B {soc_now:.1f} -> {soc_next:.1f} % (geplante Ladung insgesamt {planned_text} kWh), "
                  f"PV_sum_44={pv_sum_forecast:.2f}, Optimierungslauf {optimizer_run_id!r}")

        action = {
            "_id": _battery_grid_charge_action_id(hour_start),
            "Action Name": BATTERY_GRID_CHARGE_ACTION_NAME,
            "Action Trigger Type": "Optimizer",
            "Energy (electr)": energy,
            "Start Value": soc_now,
            "Status": "aktiv" if is_current_hour else "geplant",
            "Subtitle": f"Laden mit {target_value:.1f} kW, von {round(soc_now)} % auf {round(soc_shown)} %",
            "Target Value": target_value,
            "Date Start": int(datetime.now(timezone.utc).timestamp() * 1000) if is_current_hour else int(hour_start.timestamp() * 1000),
            "Date End": int((hour_start + timedelta(hours=1)).timestamp() * 1000),
            "Optimizer Run": optimizer_run_id,
            "Execution Status": "yes, planned" if is_action_type_enabled(config, BATTERY_GRID_CHARGE_ACTION_NAME) else "no, deactivated",
        }
        result[i] = action

    return result


# "Batterie-Entladen verschieben" - sechster Aktionstyp. Reine "Halte-den-Ladestand"-Aktion (Energy/
# Target Value immer 0) - verhindert, dass die Batterie diese Stunde entladen wird, damit der
# gespeicherte Strom fuer eine spaeter guenstigere/teurere Stunde aufgehoben wird.
BATTERY_DISCHARGE_SHIFT_TRIGGER_KW = 0.2  # fuer die CO_B/GR_B < ...-Bedingung (nicht dieselbe Schwelle wie beim Netzladen-Vorrang-Check, nur zufaellig derselbe Wert laut Nutzer-Vorgabe)
BATTERY_DISCHARGE_SHIFT_MIN_SOC_PCT = 15
BATTERY_DISCHARGE_SHIFT_MAX_SOC_DROP_PCT = 0.5
BATTERY_DISCHARGE_SHIFT_MIN_COSTS_OPT = 0.1


def _battery_discharge_shift_action_id(hour_start):
    return f"{BATTERY_DISCHARGE_SHIFT_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"


def _has_dynamic_tariff(input_rows):
    "True, wenn p_buy ueber die gesamte input_csv nicht durchgehend gleich ist (dynamischer Stromtarif) - Voraussetzung fuer 'Batterie-Entladen verschieben', da sich das Verschieben bei einem Festpreistarif nicht lohnt. Gilt fuer den gesamten Lauf, nicht pro Stunde."
    prices = {round(_safe_float(row.get("p_buy")), 6) for row in input_rows}
    return len(prices) > 1


def compute_battery_discharge_shift_actions(config, output_rows, input_rows, start, optimizer_run_id):
    """Berechnet fuer alle Stunden des aktuellsten Optimierungslaufs, ob
    eine "Batterie-Entladen verschieben"-Aktion existieren soll. Trigger (alle Bedingungen UND-
    verknuepft):
      - (CO_B < 0,2 ODER GR_B < 0,2) UND GR_sum > 0
      - dynamischer Stromtarif im gesamten Lauf (siehe _has_dynamic_tariff)
      - SOC_B > 15% (darunter lohnt sich das Verschieben nicht mehr)
      - SOC_B (diese Stunde) minus SOC_B (naechste Stunde) <= 0,5 Prozentpunkte (bis zu 0,5
        Prozentpunkte Entladung gelten noch als "verschoben")
      - costs_opt > 0,1
    "Batterie netzladen" hat Vorrang: greift dessen Ausloese-Bedingung (GR_B > 0,2) fuer dieselbe
    Stunde, wird hier keine Aktion erzeugt (die umgekehrte Pruefung sitzt in
    compute_battery_grid_charge_actions/_discharge_shift_reserved_for_hour).

    "Savings" kommt NICHT aus der Verbrauchsanteils-Formel (Energy (electr) ist immer 0, die Aktion
    verbraucht selbst nichts) - stattdessen dieselbe "Batterieschonung"-Kennzahl wie "Laden
    verschieben" (siehe _battery_preservation_value), bewusst ausserhalb des Base/Opt-Modells."""
    result = {}
    if not _is_battery_configured(config):
        return result
    if not _has_dynamic_tariff(input_rows):
        return result

    battery_capacity_kwh = config.get("batteryCapacityKwh")
    row_count = len(output_rows)
    for i in range(row_count):
        output_row = output_rows[i]
        is_current_hour = (i == 0)

        gr_b = _safe_float(output_row.get("GR_B"))
        if gr_b > BATTERY_GRID_CHARGE_TRIGGER_KW:
            continue  # "Batterie netzladen" hat fuer diese Stunde Vorrang

        co_b = _safe_float(output_row.get("CO_B"))
        if not (co_b < BATTERY_DISCHARGE_SHIFT_TRIGGER_KW or gr_b < BATTERY_DISCHARGE_SHIFT_TRIGGER_KW):
            continue

        gr_sum = _safe_float(output_row.get("GR_sum"))
        if gr_sum <= 0:
            continue

        soc_now = _safe_float(output_row.get("SOC_B"))
        if soc_now <= BATTERY_DISCHARGE_SHIFT_MIN_SOC_PCT:
            continue

        next_row = output_rows[i + 1] if i + 1 < len(output_rows) else None
        soc_next = _safe_float(next_row.get("SOC_B")) if next_row is not None else soc_now
        if soc_now - soc_next > BATTERY_DISCHARGE_SHIFT_MAX_SOC_DROP_PCT:
            continue

        costs_opt = _safe_float(output_row.get("costs_opt"))
        if costs_opt <= BATTERY_DISCHARGE_SHIFT_MIN_COSTS_OPT:
            continue

        hour_start = start + timedelta(hours=i)
        action = {
            "_id": _battery_discharge_shift_action_id(hour_start),
            "Action Name": BATTERY_DISCHARGE_SHIFT_ACTION_NAME,
            "Action Trigger Type": "Optimizer",
            "Energy (electr)": 0,
            "Start Value": soc_now,
            "Status": "aktiv" if is_current_hour else "geplant",
            "Subtitle": f"Ladestand bei {round(soc_now)} %",
            "Target Value": 0,
            "Savings": _battery_preservation_value(soc_now, battery_capacity_kwh),
            "Date Start": int(datetime.now(timezone.utc).timestamp() * 1000) if is_current_hour else int(hour_start.timestamp() * 1000),
            "Date End": int((hour_start + timedelta(hours=1)).timestamp() * 1000),
            "Optimizer Run": optimizer_run_id,
            "Execution Status": "yes, planned" if is_action_type_enabled(config, BATTERY_DISCHARGE_SHIFT_ACTION_NAME) else "no, deactivated",
        }
        result[i] = action

    return result


# Aufschub des tatsaechlichen Starts von "Batterie-Entladen verschieben" bei (fast) vollem Speicher
# UND weiterhin PV-Ueberschuss (Nutzer-Feedback): der Optimierer plant die Aktion zurecht (dynamischer
# Tarif, siehe compute_battery_discharge_shift_actions), aber solange der Speicher schon bei ~100%
# steht und die PV weiter einspeist, gibt es nichts zu "verschieben" - waehrend die Aktion trotzdem
# schon laeuft, koennen kleine Verbrauchsschwankungen weder aus dem (vollen) Speicher gedeckt noch
# unvorhergesehener PV-Ueberschuss dort zwischengespeichert werden. Der tatsaechliche Geraete-Start
# wird deshalb aufgeschoben, bis der SOC wieder unter BATTERY_DISCHARGE_SHIFT_HOLD_SOC_PCT faellt.
BATTERY_DISCHARGE_SHIFT_HOLD_PV_KW = 0.2
BATTERY_DISCHARGE_SHIFT_HOLD_SOC_PCT = 98


def _battery_discharge_shift_should_defer(config):
    "True, solange PV-Leistung > BATTERY_DISCHARGE_SHIFT_HOLD_PV_KW UND Speicher-SOC > BATTERY_DISCHARGE_SHIFT_HOLD_SOC_PCT gemessen werden (siehe _apply_battery_discharge_shift_hold). False, wenn einer der beiden Sensoren nicht zugeordnet/lesbar ist - ohne verlaessliche Messwerte lieber normal starten als grundlos aufschieben."
    pv_kw = read_pv_power_kw(config)
    soc = read_home_battery_soc(config)
    if pv_kw is None or soc is None:
        return False
    return pv_kw > BATTERY_DISCHARGE_SHIFT_HOLD_PV_KW and soc > BATTERY_DISCHARGE_SHIFT_HOLD_SOC_PCT


def _apply_battery_discharge_shift_hold(action, config, now_ms, enabled, already_started):
    """Verzoegert den tatsaechlichen Start von "Batterie-Entladen verschieben", solange
    _battery_discharge_shift_should_defer zutrifft: die Aktion bleibt dafuer "geplant" mit leerem
    "Date Start" (aber unveraendertem, korrektem "Date End"), statt wie sonst sofort "aktiv" zu
    werden - erst wenn der SOC wieder unter die Schwelle faellt, wird sie wie gewohnt gestartet
    (Status "aktiv", "Date Start" = jetzt, handle_shyft_action_start). Ein Log-Eintrag markiert
    sowohl den Aufschub als auch den spaeteren tatsaechlichen Start.

    Wird sowohl aus process_shyft_actions (alle 15 Minuten) als auch live bei jeder Aenderung des
    SOC-Sensors aufgerufen (siehe live_entity_watcher.py/_on_battery_soc_live_update), damit der
    tatsaechliche Start zeitnah passiert statt bis zu 15 Minuten zu verzoegern.

    Nur relevant, wenn die Aktion fuer die laufende Stunde ohnehin schon "aktiv" waere oder bereits
    aufgeschoben ist (per "_dischargeShiftHeld"-Marker) - eine erst kuenftig geplante Stunde bleibt
    unangetastet, das entscheidet weiterhin der normale Start-Pfad, sobald ihre Stunde beginnt.
    already_started (action_id bereits in startedShyftActionIds) verhindert, dass eine schon WIRKLICH
    laufende Aktion nachtraeglich als "aufgeschoben" umetikettiert wird, nur weil der Speicher
    zwischenzeitlich wieder volllaeuft - das Geraet steuert in dem Fall bereits, ein Zurueckfallen auf
    "geplant" waere irrefuehrend und wuerde spaeter einen zweiten, ueberfluessigen Start ausloesen.

    Gibt True zurueck, wenn die Aktion in diesem Aufruf wirklich gestartet wurde (inkl. Aufruf von
    handle_shyft_action_start) - der Aufrufer soll sie dann wie eine normal gestartete Aktion
    behandeln (insbesondere in startedShyftActionIds eintragen), damit der generische Start-Pfad
    sie nicht ein zweites Mal anfasst."""
    held = bool(action.get("_dischargeShiftHeld"))
    status = (action.get("Status") or "").lower()
    is_active = status.startswith("aktiv")
    if not is_active and not held:
        return False
    if already_started and not held:
        return False

    date_end = action.get("Date End")
    if held and date_end is not None and date_end <= now_ms:
        # Zeitfenster abgelaufen, ohne dass der Speicher je unter die Schwelle gefallen waere - sonst
        # bliebe die Aktion als "geplant"-Karte mit laengst vergangenem Enddatum haengen (der normale
        # Ende-Pfad in process_shyft_actions setzt "Status" nicht zurueck, wenn er auf eine nie
        # wirklich gestartete Aktion trifft, siehe handle_shyft_action_end "nur simuliert"-Zweig).
        action["_dischargeShiftHeld"] = False
        action["Status"] = "beendet"
        timestamp = _local_now().strftime("%H:%M Uhr")
        note = f"{timestamp}: Zeitfenster abgelaufen, ohne dass sich der Speicher entladen musste"
        action["Log"] = (action.get("Log") + "\n" + note) if action.get("Log") else note
        _update_computed_action(action)
        return False

    if _battery_discharge_shift_should_defer(config):
        if not held:
            action["_dischargeShiftHeld"] = True
            action["Status"] = "geplant"
            action["Date Start"] = None
            soc = read_home_battery_soc(config)
            soc_text = f"{soc:.0f} %" if soc is not None else "unbekanntem Ladestand"
            timestamp = _local_now().strftime("%H:%M Uhr")
            note = f"{timestamp}: Start aufgeschoben - Speicher bei {soc_text}, PV-Überschuss vorhanden"
            action["Log"] = (action.get("Log") + "\n" + note) if action.get("Log") else note
            _update_computed_action(action)
        return False

    if held:
        action["_dischargeShiftHeld"] = False
        action["Status"] = "aktiv"
        action["Date Start"] = int(now_ms)
        timestamp = _local_now().strftime("%H:%M Uhr")
        note = f"{timestamp}: gestartet - Speicher unter {BATTERY_DISCHARGE_SHIFT_HOLD_SOC_PCT} % gefallen"
        action["Log"] = (action.get("Log") + "\n" + note) if action.get("Log") else note
        handle_shyft_action_start(action, enabled, config)
        return True

    return False


def _recheck_battery_discharge_shift_hold():
    "Sofortige (live-getriggerte) Pruefung aller gerade aufgeschobenen oder faelligen 'Batterie-Entladen verschieben'-Aktionen (siehe _apply_battery_discharge_shift_hold) - wird bei jeder SOC-Sensoraenderung aufgerufen (siehe live_entity_watcher.py), damit ein wirklicher Start nicht bis zum naechsten 15-Minuten-Poll von process_shyft_actions wartet."
    config = _read_current_config()
    actions = _read_computed_actions()
    now_ms = time.time() * 1000
    started_ids = set(config.get("startedShyftActionIds", []))
    changed = False
    for action in actions:
        if action.get("Action Name") != BATTERY_DISCHARGE_SHIFT_ACTION_NAME:
            continue
        action_id = action.get("_id")
        if not (bool(action.get("_dischargeShiftHeld")) or (action.get("Status") or "").lower().startswith("aktiv")):
            continue
        enabled = is_action_type_enabled(config, BATTERY_DISCHARGE_SHIFT_ACTION_NAME)
        already_started = bool(action_id) and action_id in started_ids
        if _apply_battery_discharge_shift_hold(action, config, now_ms, enabled, already_started) and action_id:
            started_ids.add(action_id)
            changed = True
    if changed:
        config["startedShyftActionIds"] = sorted(started_ids)
        _write_current_config(config)


# "Batterie-Laden verschieben (PV-Ueberschuss)" - siebter und letzter Batterie-Aktionstyp. Reine
# "Halte-den-Ladestand"-Aktion wie "Batterie-Entladen verschieben" (Energy immer 0), verhindert
# aber das GEZIELTE Laden aus PV-Ueberschuss (statt das Entladen) - lohnt sich nicht, wenn ohnehin
# genug PV exportiert wird und der Ladestand komfortabel hoch bleibt.
BATTERY_CHARGE_SHIFT_ACTION_NAME = "Batterie-Laden verschieben (PV-Überschuss)"
BATTERY_CHARGE_SHIFT_ID_PREFIX = "batterie_laden_verschieben"
BATTERY_CHARGE_SHIFT_LOOKAHEAD_HOURS = 12
BATTERY_CHARGE_SHIFT_MIN_SOC_PCT = 25
BATTERY_CHARGE_SHIFT_MIN_PV_SURPLUS_KWH = 5
# Kein "echter" Zielwert (die Aktion bedeutet ja "nicht laden") - fester, vom Nutzer vorgegebener
# Wert statt 0, vermutlich als von 0 unterscheidbares Signal fuer die Automation.
BATTERY_CHARGE_SHIFT_TARGET_VALUE = 0.1


def _battery_charge_shift_action_id(hour_start):
    return f"{BATTERY_CHARGE_SHIFT_ID_PREFIX}_{int(hour_start.timestamp() * 1000)}"


def compute_battery_charge_shift_actions(config, output_rows, input_rows, start, optimizer_run_id):
    """Berechnet fuer alle Stunden des aktuellsten Optimierungslaufs, ob
    eine "Batterie-Laden verschieben (PV-Ueberschuss)"-Aktion existieren soll. Trigger, betrachtet
    ueber ein 12-Stunden-Fenster ab dieser Stunde (diese eingeschlossen, siehe
    BATTERY_CHARGE_SHIFT_LOOKAHEAD_HOURS):
      - SOC_B bleibt in JEDER der 12 Stunden > 25%
      - Summe von PV_GR ueber dieselben 12 Stunden > 5 (kWh)
    Reicht output_csv fuer diese Stunde nicht mehr fuer die vollen 12 Stunden Vorschau, wird sie
    (und jede spaetere) uebersprungen - ohne vollstaendige Vorschau ist "SOC bleibt durchgehend
    ueber 25%" nicht zusicherbar.

    "Savings" ist die "Batterieschonung"-Kennzahl (siehe _battery_preservation_value), nicht die
    Verbrauchsanteils-Formel - die PV-Einspeiseverguetung ist fix, ueber reine Optimierung laesst
    sich hier nichts sparen (Nutzer-Vorgabe); der Wert dieser Aktion liegt allein darin, die
    Batterie zu schonen."""
    result = {}
    if not _is_battery_configured(config):
        return result

    battery_capacity_kwh = config.get("batteryCapacityKwh")
    row_count = len(output_rows)
    for i in range(row_count):
        window_end = i + BATTERY_CHARGE_SHIFT_LOOKAHEAD_HOURS
        if window_end > len(output_rows):
            break  # keine vollstaendige 12h-Vorschau mehr - gilt auch fuer alle folgenden Stunden

        window_rows = output_rows[i:window_end]
        soc_values = [_safe_float(r.get("SOC_B")) for r in window_rows]
        if not all(soc > BATTERY_CHARGE_SHIFT_MIN_SOC_PCT for soc in soc_values):
            continue

        pv_gr_sum = sum(_safe_float(r.get("PV_GR")) for r in window_rows)
        if pv_gr_sum <= BATTERY_CHARGE_SHIFT_MIN_PV_SURPLUS_KWH:
            continue

        is_current_hour = (i == 0)
        hour_start = start + timedelta(hours=i)
        soc_now = soc_values[0]

        action = {
            "_id": _battery_charge_shift_action_id(hour_start),
            "Action Name": BATTERY_CHARGE_SHIFT_ACTION_NAME,
            "Action Trigger Type": "Optimizer",
            "Energy (electr)": 0,
            "Start Value": soc_now,
            "Status": "aktiv" if is_current_hour else "geplant",
            "Subtitle": "Batterie nicht laden",
            "Target Value": BATTERY_CHARGE_SHIFT_TARGET_VALUE,
            "Date Start": int(datetime.now(timezone.utc).timestamp() * 1000) if is_current_hour else int(hour_start.timestamp() * 1000),
            "Date End": int((hour_start + timedelta(hours=1)).timestamp() * 1000),
            "Optimizer Run": optimizer_run_id,
            "Execution Status": "yes, planned" if is_action_type_enabled(config, BATTERY_CHARGE_SHIFT_ACTION_NAME) else "no, deactivated",
            "Savings": _battery_preservation_value(soc_now, battery_capacity_kwh),
        }
        result[i] = action

    return result


# Aktions-Indikator in den Dashboard-Charts (Nutzer-Vorgabe): fuer jede Stunde, egal ob Vergangenheit
# oder Zukunft, zaehlt EINE der Aktionstypen einer Kachel als "Aktion" - welcher davon genau, spielt
# fuer die Anzeige keine Rolle (Ladestand Heimspeicher ist die Ausnahme, siehe
# BATTERY_ACTION_CATEGORY_BY_NAME/_battery_action_hours weiter unten). Fuer Raumtemperatur/Warmwasser/
# Ladestand Auto/Sonstiges Geraet, siehe _action_hours_for.
HEIZUNG_ACTION_NAMES = {HEIZUNG_ACTION_NAME}
DHW_ACTION_NAMES = {DHW_ACTION_NAME}
CAR_CHARGE_ACTION_NAMES = {"Auto laden"}
CONSUMER_ACTION_NAMES = {OD_ACTION_NAME}


def _action_hours_for(action_names, midnight_local, hour_count):
    """Je Stunde ab midnight_local (hour_count Stunden, lokale Zeitzone): "active", wenn eine Aktion
    mit Action Name in action_names sie abdeckt - fuer bereits vergangene/laufende Stunden nur, wenn
    die Aktion TATSAECHLICH ausgefuehrt wurde/wird (Execution Status "yes, started" waehrend sie
    laeuft, "yes, finished" nach normalem Ende oder "yes, not finished" nach einem fehlgeschlagenen
    Beenden-Versuch - dieselbe Bedingung wie "was_really_started" beim Ablauf einer Aktion; NICHT nur
    Status "aktiv", das traegt eine Aktion der laufenden Stunde schon vor dem eigentlichen Ausfuehren,
    siehe compute_battery_charge_shift_actions), fuer kommende Stunden aus dem, was der letzte
    Optimierungslauf plant (Status "geplant"). "deactivated" (Nutzer-Feedback), wenn der Aktionstyp
    per Toggle aus ist (Execution Status "no, deactivated", siehe is_action_type_enabled in
    compute_dhw_actions/compute_od_actions/...) - der Optimierer plant dann trotzdem weiter damit
    (z.B. eine Warmwasser-Aufheizung im T_HW-Prognoseverlauf), das Geraet wird aber nie wirklich
    angesteuert; sonst None. Liest den vollstaendigen, nie beschnittenen lokalen Store
    (_read_computed_actions) - der haelt auch laengst beendete Aktionen weiterhin vor."""
    hours = [midnight_local + timedelta(hours=i) for i in range(hour_count)]
    covered = [None] * hour_count
    try:
        actions = _read_computed_actions()
    except Exception as e:
        print("[Shyft] Aktions-Indikator: Store konnte nicht gelesen werden:", repr(e))
        return covered
    for action in actions:
        if action.get("Action Name") not in action_names:
            continue
        execution_status = action.get("Execution Status")
        deactivated = execution_status == "no, deactivated"
        really_ran_or_running = execution_status in ("yes, started", "yes, not finished", "yes, finished")
        planned = (action.get("Status") or "").lower() == "geplant"
        if not (really_ran_or_running or planned or deactivated):
            continue
        start_ms, end_ms = action.get("Date Start"), action.get("Date End")
        if start_ms is None:
            continue
        start_dt = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).astimezone(get_ha_timezone())
        end_dt = (datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).astimezone(get_ha_timezone())
                  if end_ms is not None else start_dt + timedelta(hours=1))
        for i, hour in enumerate(hours):
            if start_dt < hour + timedelta(hours=1) and end_dt > hour:
                covered[i] = "deactivated" if deactivated else "active"
    return covered



# Ladestand Heimspeicher ist (Nutzer-Vorgabe) der einzige Aktions-Indikator mit mehreren Hintergrund-
# farben statt einer einzigen: "charging" (nur Netzladen - aktiv geladen) gruen, "passive" (sowohl
# Entladen verschieben als auch Laden verschieben - beides heisst "gerade NICHT aktiv ge-/entladen",
# Nutzer-Korrektur: "Laden verschieben bedeutet, dass man nicht laedt") grau. Siehe
# buildBatterySocForecastActualChart/BATTERY_ACTION_COLORS fuer die Farben selbst.
BATTERY_ACTION_CATEGORY_BY_NAME = {
    BATTERY_GRID_CHARGE_ACTION_NAME: "charging",
    BATTERY_CHARGE_SHIFT_ACTION_NAME: "passive",
    BATTERY_DISCHARGE_SHIFT_ACTION_NAME: "passive",
}


def _battery_action_hours(midnight_local, hour_count):
    """Wie _action_hours_for, aber statt "active"/"deactivated" je Stunde deren Aktions-KATEGORIE
    (siehe BATTERY_ACTION_CATEGORY_BY_NAME: "charging"/"passive") oder None - der Ladestand-
    Heimspeicher-Chart zeigt je Kategorie eine eigene Hintergrundfarbe, anders als die uebrigen
    (einfarbigen) Aktions-Indikatoren. "deactivated" (Nutzer-Feedback) ueberschreibt charging/passive,
    wenn der Aktionstyp per Toggle aus ist (Execution Status "no, deactivated") - siehe
    _action_hours_for-Docstring fuer die Begruendung."""
    hours = [midnight_local + timedelta(hours=i) for i in range(hour_count)]
    covered = [None] * hour_count
    try:
        actions = _read_computed_actions()
    except Exception as e:
        print("[Shyft] Batterie-Aktions-Indikator: Store konnte nicht gelesen werden:", repr(e))
        return covered
    for action in actions:
        category = BATTERY_ACTION_CATEGORY_BY_NAME.get(action.get("Action Name"))
        if category is None:
            continue
        execution_status = action.get("Execution Status")
        deactivated = execution_status == "no, deactivated"
        really_ran_or_running = execution_status in ("yes, started", "yes, not finished", "yes, finished")
        planned = (action.get("Status") or "").lower() == "geplant"
        if not (really_ran_or_running or planned or deactivated):
            continue
        start_ms, end_ms = action.get("Date Start"), action.get("Date End")
        if start_ms is None:
            continue
        start_dt = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).astimezone(get_ha_timezone())
        end_dt = (datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).astimezone(get_ha_timezone())
                  if end_ms is not None else start_dt + timedelta(hours=1))
        for i, hour in enumerate(hours):
            if start_dt < hour + timedelta(hours=1) and end_dt > hour:
                covered[i] = "deactivated" if deactivated else category
    return covered


# Einheit fuer die "neuer Zielwert"-Log-Zeile in _reconcile_computed_actions - je nach Aktionstyp
# ist "Target Value" eine Leistung (kW) oder eine Temperatur (°C, Warmwasser/Heizung), siehe die
# jeweiligen compute_*_actions-Funktionen. Alles nicht Gelistete gilt als kW (Default).
TARGET_VALUE_UNIT_BY_ACTION_NAME = {
    HEIZUNG_ACTION_NAME: "°C",
    DHW_ACTION_NAME: "°C",
}


def _retire_running_action(action, now_ms, was_really_started, status="beendet", taken_ids=()):
    """Behaelt eine laufende (aktive) Aktion in der Geraetesteuerung, wenn ein neuer Optimierungslauf sie vorzeitig beendet oder durch eine andere
    (z.B. mit anderem Zielwert) abloest, statt sie aus dem Store zu loeschen: Enddatum = jetzt, Status "beendet" bzw. "abgelöst" und eine eigene
    "_id" - die urspruengliche haengt am Stundenbeginn und gehoert danach einer evtl. neu geplanten Aktion derselben Stunde. Wirklich gelaufene
    Aktionen kommen zusaetzlich in die Auswertung (wie beim normalen Ende zum Stundenwechsel). Gibt die neue _id zurueck
    (taken_ids: bereits vergebene IDs, damit sie sicher eindeutig bleibt)."""
    action["Date End"] = min(action.get("Date End") or int(now_ms), int(now_ms))
    action["Status"] = status
    new_id = base_id = f"{action.get('_id')}_ended{int(now_ms)}"
    counter = 1
    while new_id in taken_ids:
        counter += 1
        new_id = f"{base_id}_{counter}"
    action["_id"] = new_id
    if was_really_started:
        try:
            energy_archive.archive_completed_action(action)
        except Exception as e:
            print("[Shyft] Energie-Archiv: Aktion konnte nicht archiviert werden:", repr(e))
    return action["_id"]


def _reconcile_computed_actions(config, action_name, id_prefix, computed_by_hour, start, hour_window, replace_running=False, deferred_ends=None, late=None):
    """Ersetzt alle vorhandenen Aktionen vom Typ action_name im lokalen Store, deren Stundenfenster
    zum aktuellen Lauf gehoert (Stunden 0..hour_window-1 ab start), durch die frisch berechneten
    (computed_by_hour, siehe compute_ev_charge_actions) - mit Sonderbehandlung fuer die laufende
    Stunde (Index 0):
      - existiert dort schon eine Aktion UND soll laut computed_by_hour weiterhin eine existieren:
        Standardmaessig (replace_running=False) nur Target Value + Log aktualisieren (wenn sich der
        Zielwert geaendert hat), alle anderen Felder bleiben wie beim ersten Anlegen (Subtitle,
        Start Value, Energy, costsopt, Date Start/End, Optimizer Run, "_id") - die laufende Aktion
        wird nicht beendet und neu angelegt. Mit replace_running=True (z.B. "Batterie netzladen",
        auf Nutzerwunsch) wird die laufende Aktion stattdessen bei jedem neuen Optimierungslauf
        wirklich beendet und durch die neu berechnete abgeloest (gleiche "_id", da an denselben
        Stundenbeginn gebunden - die ID wird dafuer aus startedShyftActionIds entfernt, damit
        process_shyft_actions den Ersatz nicht faelschlich schon als "gestartet" behandelt und
        dessen eigenen Start-Aufruf uebergeht, siehe process_shyft_actions' Docstring zu
        "abgeloesten" Aktionen). Die abgeloeste Aktion bleibt mit Enddatum jetzt, Status "abgelöst"
        und eigener "_id" in der Geraetesteuerung erhalten (siehe _retire_running_action).
      - existiert dort schon eine laufende Aktion, soll laut computed_by_hour aber keine mehr existieren
        (Bedingung nicht mehr gegeben): sofort beenden (handle_shyft_action_end), nicht bis zum
        naechsten process_shyft_actions-Poll warten - und als "beendet" mit tatsaechlichem Ende in der
        Geraetesteuerung behalten statt zu loeschen. Eine nur geplante, nie gestartete Aktion faellt dagegen weg.
      - late (Default: jetzt in den letzten NEAR_HOUR_BOUNDARY_MINUTES der Stunde, siehe _is_near_hour_boundary):
        es wird KEINE neue Aktion fuer die laufende Stunde angelegt, und eine laufende wird nicht mehr durch eine
        neu berechnete ersetzt (replace_running) - Beenden und Zielwert-Anpassung bleiben moeglich.
    Stunden 1..hour_window-1: immer vollstaendig ersetzt - sie sind noch nicht gestartet (Status
    "geplant"), koennen also gefahrlos verworfen und aus dem aktuellen Lauf neu aufgebaut werden.
    Aktionen ausserhalb dieses Stundenfensters (z.B. eine gerade zu Ende gegangene Stunde) bleiben
    unangetastet - der Stundenwechsel selbst gehoert zum spaeteren, allgemeinen Start/Ende/
    Verlaengern-Mechanismus."""
    if late is None:
        late = _is_near_hour_boundary(start)
    now_ms = int(time.time() * 1000)
    all_actions = _read_computed_actions()
    run_ids = {f"{id_prefix}_{int((start + timedelta(hours=i)).timestamp() * 1000)}" for i in range(hour_window)}
    # Aufgeteilte Stunden (siehe _heizung_segments): die Folgeabschnitte tragen die Viertelstunden-Beginn-ID. Die der kommenden Stunden werden wie die
    # Stunden-IDs vollstaendig ersetzt; die der laufenden Stunde bleiben bis zu ihrem eigenen Ende bestehen (sie gehoeren zu einem schon laufenden Plan).
    for i in range(1, hour_window):
        for q in range(1, 4):
            run_ids.add(f"{id_prefix}_{int((start + timedelta(hours=i)).timestamp() * 1000) + q * QUARTER_MS}")

    kept = [a for a in all_actions if not (a.get("Action Name") == action_name and a.get("_id") in run_ids)]
    existing_in_window = {a.get("_id"): a for a in all_actions if a.get("Action Name") == action_name and a.get("_id") in run_ids}

    hour0_id = f"{id_prefix}_{int(start.timestamp() * 1000)}"
    hour0_existing = existing_in_window.get(hour0_id)
    started_ids = set(config.get("startedShyftActionIds", []))
    ended_ids = set(config.get("endedShyftActionIds", []))
    ids_before = (set(started_ids), set(ended_ids))

    if 0 in computed_by_hour:
        if hour0_existing and replace_running:
            if late:
                kept.append(hour0_existing)  # spaet: keine neue Aktion, die laufende bleibt bis zum Stundenwechsel unveraendert
            else:
                was_really_started = hour0_existing.get("Execution Status") == "yes, started"
                keep_old = (hour0_existing.get("Status") or "").lower().startswith("aktiv")
                replacement = computed_by_hour[0]
                old_status = "beendet"
                if was_really_started and is_action_type_enabled(config, action_name):
                    # Die neu berechnete Aktion loest die laufende AB: kein Beenden (das wuerde Modus/Limits zuruecksetzen, um
                    # sie sofort wieder zu setzen), der Start der neuen Aktion ueberschreibt die Werte direkt.
                    # Kein Log-Eintrag: ein reibungsloses Abloesen ist der Normalfall, der Status "abgelöst" der alten Aktion zeigt es schon.
                    replacement["_supersedes"] = action_name
                    hour0_existing["Execution Status"] = "yes, finished"
                    old_status = SUPERSEDED_STATUS
                else:
                    try:
                        handle_shyft_action_end(hour0_existing, was_really_started, config)
                    except Exception as e:
                        print(f"[Shyft] Abloesen (Beenden) von '{action_name}' fehlgeschlagen:", repr(e))
                old_id = hour0_existing.get("_id")
                if keep_old:
                    retired_id = _retire_running_action(hour0_existing, now_ms, was_really_started, old_status, {a.get("_id") for a in all_actions})
                    kept.append(hour0_existing)
                    if hour0_existing.get("Execution Status") != "yes, not finished":
                        ended_ids.add(retired_id)
                started_ids.discard(old_id)
                kept.append(replacement)
        elif hour0_existing:
            new_target = computed_by_hour[0]["Target Value"]
            if hour0_existing.get("Quarter Plan") or computed_by_hour[0].get("Quarter Plan"):
                # Viertelstunden-Plan der laufenden Stunde: bis zur aktuellen Viertelstunde gilt der bisherige, danach der neue (siehe _merge_quarter_plans)
                merged_plan = _merge_quarter_plans(hour0_existing.get("Quarter Plan"), computed_by_hour[0].get("Quarter Plan"), now_ms)
                if merged_plan:
                    hour0_existing["Quarter Plan"] = merged_plan
                else:
                    hour0_existing.pop("Quarter Plan", None)
            if hour0_existing.get("Target Value") != new_target:
                timestamp = _local_now().strftime("%H:%M Uhr")
                unit = TARGET_VALUE_UNIT_BY_ACTION_NAME.get(action_name, "kW")
                note = f"{timestamp}: neuer Zielwert {new_target:.1f} {unit}"
                hour0_existing["Log"] = (hour0_existing.get("Log") + "\n" + note) if hour0_existing.get("Log") else note
                hour0_existing["Target Value"] = new_target
            kept.append(hour0_existing)
        elif not late:
            kept.append(computed_by_hour[0])
        # sonst (spaet, keine laufende Aktion): keine neue Aktion fuer die laufende Stunde
    elif hour0_existing and hour0_existing.get("_convertedToPvSurplusFallback"):
        # Bereits an die PV-Ueberschussladen-Fallback-Session uebergeben (siehe
        # _convert_ev_charge_action_to_pv_surplus_fallback) - wird hier NICHT nochmal beendet, das
        # wuerde execute_car_charge_stop auf eine Wallbox loslassen, die die Fallback-Session gerade
        # aktiv steuert. Bleibt als (bereits beendeter) historischer Eintrag im Store erhalten.
        kept.append(hour0_existing)
    elif hour0_existing:
        # War wirklich aktiv (Execution Status "yes, started"), nicht nur der aktuelle Toggle-Zustand:
        # der Aktionstyp koennte zwischen Start und jetzt deaktiviert worden sein, ohne dass die
        # tatsaechlich laufende Steuerung das mitbekommen haette - dann muss trotzdem echt beendet werden.
        was_really_started = hour0_existing.get("Execution Status") == "yes, started"
        keep_record = (hour0_existing.get("Status") or "").lower().startswith("aktiv")
        old_id = hour0_existing.get("_id")
        end_failed = False
        if deferred_ends is not None and action_name in BATTERY_ACTION_NAMES:
            # Erst nach allen Batterie-Abgleichen entscheiden: startet im selben Lauf eine andere Batterie-Aktion, loest sie
            # diese ab (kein Beenden), sonst wird wirklich beendet (siehe _resolve_deferred_battery_ends).
            deferred_ends.append((hour0_existing, was_really_started))
        else:
            try:
                handle_shyft_action_end(hour0_existing, was_really_started, config)
            except Exception as e:
                print(f"[Shyft] Sofortiges Beenden von '{action_name}' fehlgeschlagen:", repr(e))
            end_failed = hour0_existing.get("Execution Status") == "yes, not finished"
        if keep_record:
            # Eine einmal angezeigte laufende Aktion bleibt erhalten (Enddatum = jetzt, eigene _id), siehe _retire_running_action.
            retired_id = _retire_running_action(hour0_existing, now_ms, was_really_started, taken_ids={a.get("_id") for a in all_actions})
            kept.append(hour0_existing)
            if not end_failed:
                ended_ids.add(retired_id)
        # Die ID haengt am Stundenbeginn: legt ein spaeterer Lauf in derselben Stunde die Aktion neu an
        # (Bedingung wieder erfuellt), muss process_shyft_actions sie als frische Aktion starten UND
        # beenden - sonst gilt sie wegen der alten IDs als "schon gestartet"/"schon beendet", steht
        # auf "aktiv", steuert aber nichts (wie beim replace_running-Zweig oben).
        started_ids.discard(old_id)
        ended_ids.discard(old_id)

    for i in range(1, hour_window):
        if i in computed_by_hour:
            kept.append(computed_by_hour[i])
    for key, extra_action in computed_by_hour.items():
        if isinstance(key, tuple) and key[0] >= 1:  # Folgeabschnitt einer aufgeteilten Stunde
            kept.append(extra_action)

    _write_computed_actions(kept)
    if (started_ids, ended_ids) != ids_before:
        config["startedShyftActionIds"] = sorted(started_ids)
        config["endedShyftActionIds"] = sorted(ended_ids)
        _write_current_config(config)



# Ab dieser Restzeit der Stunde ("spaet", ab Minute :55) erzeugt ein neuer Optimierungslauf KEINE neue Aktion fuer die laufende Stunde mehr -
# ein Geraet fuer 1-5 Minuten anzusteuern ist selten sinnvoll, und ein Plan, der erst jetzt eintrifft, kann sich bis zum Stundenwechsel noch
# aendern (beobachtet als "Batterie netzladen", die um 13:59 startete und um 14:00 wieder endete). Bestehende laufende Aktionen werden dagegen
# weiter behandelt: beenden (Plan will sie nicht mehr), Zielwert anpassen bzw. (am Stundenwechsel) verlaengern - siehe _reconcile_computed_actions.
NEAR_HOUR_BOUNDARY_MINUTES = 5


def _is_near_hour_boundary(start):
    "True, wenn jetzt (UTC) schon in den letzten NEAR_HOUR_BOUNDARY_MINUTES Minuten der Stunde liegt, die bei start beginnt."
    return datetime.now(timezone.utc) >= start + timedelta(hours=1) - timedelta(minutes=NEAR_HOUR_BOUNDARY_MINUTES)


def _skip_elapsed_hours(start, input_rows, output_rows):
    """Kommt ein Optimierungslauf erst nach Ablauf seiner Startstunde an (z.B. um 12:55 erstellt,
    Ergebnis erst um 13:03 abgeholt oder beim Dashboard-Sync nachgeholt), waere Stunde 0 (12:00-13:00)
    schon vorbei - die compute_*_actions-Funktionen legten fuer sie trotzdem eine "aktive" Aktion mit
    Date Start = jetzt (13:03) und Date End = 13:00 an (beobachtet als "Batterie-Laden verschieben
    13:00 - 13:00, aktiv"). Aus abgelaufenen Stunden werden deshalb keine Aktionen mehr erzeugt: ihre
    Zeilen fallen weg, start rueckt auf die laufende Stunde. Jede verbleibende Zeile behaelt dabei
    ihre eigene Uhrzeit (Zeile fuer 13:00 bleibt 13:00) - es wird nichts zeitlich verschoben, die
    laufende Stunde ist nur wieder Index 0 (Status "aktiv", Sonderbehandlung in
    _reconcile_computed_actions)."""
    current_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    elapsed = int((current_hour - start).total_seconds() // 3600)
    if elapsed <= 0:
        return start, input_rows, output_rows
    return start + timedelta(hours=elapsed), input_rows[elapsed:], output_rows[elapsed:]


def _drop_empty_window_actions(result):
    "Absicherung: keine Aktion, deren Zeitfenster leer oder negativ ist (Date End <= Date Start)."
    for i in [i for i, a in result.items()
              if a.get("Date Start") is not None and a.get("Date End") is not None and a["Date End"] <= a["Date Start"]]:
        print(f"[Shyft] Aktion '{result[i].get('Action Name')}' mit leerem Zeitfenster verworfen (Date Start={result[i]['Date Start']}, Date End={result[i]['Date End']}).")
        del result[i]
    return result


# Ab dieser Differenz (EUR, Optimierer-Gesamtkosten minus Base-Case-Gesamtkosten) gilt der Plan als
# "teurer als der Base Case" und wird protokolliert (siehe _log_plan_costlier_than_base).
PLAN_COSTLIER_THAN_BASE_LOG_THRESHOLD_EUR = 0.005


def _log_plan_costlier_than_base(base, input_rows, output_rows, net_profit_base, net_profit_opt, x_sum_total, optimizer_run_id, start):
    """Diagnose-Log (Nutzer-Auftrag: Fehler finden, nicht ausblenden): strukturell sollte der Plan des
    Optimierers nie teurer sein als der Base Case (siehe base_case.py) - dann waere die Ersparnis
    jeder Aktion (Verbrauchsanteil x (Base - Opt), siehe _action_energy_savings) negativ. Tritt es
    trotzdem auf, wird hier einmalig pro Optimierungslauf alles festgehalten, was zur Ursachensuche
    noetig ist: beide Gesamtsummen, die Stundenreihen beider Seiten (zeigt, ob die Differenz aus der
    letzten Stunde/Endwert-Korrektur oder aus dem gesamten Verlauf kommt), die Endzustands-
    Aufschluesselung beider Seiten und die Startzustaende."""
    if net_profit_base is None or net_profit_opt is None:
        return
    diff = net_profit_opt - net_profit_base
    if diff <= PLAN_COSTLIER_THAN_BASE_LOG_THRESHOLD_EUR:
        return
    try:
        base_list = (base or {}).get("netProfitBaseList") or []
        opt_list = [_safe_float(r.get("profits_net_opt")) for r in output_rows]
        def _fmt(values):
            return "[" + ", ".join(f"{v:.3f}" for v in values) + "]"
        p0 = input_rows[0] if input_rows else {}
        print(f"[Shyft] Optimierer-Plan teurer als Base Case - optimizer_run={optimizer_run_id!r}, "
              f"start_utc={start.isoformat()}, base48={net_profit_base:.4f}, opt48={net_profit_opt:.4f}, "
              f"diff(opt-base)={diff:.4f}, x_sum_total={x_sum_total!r}, "
              f"stunden(base/opt)={len(base_list)}/{len(opt_list)}, "
              f"letzte_stunde(base/opt)={(base_list[-1] if base_list else None)!r}/{(opt_list[-1] if opt_list else None)!r}, "
              f"summe_ohne_letzte_stunde(base/opt)={sum(base_list[:-1]):.4f}/{sum(opt_list[:-1]):.4f}, "
              f"startzustand(SOC_b_0%={p0.get('SOC_b_0_percent')!r}, T_i_0={p0.get('T_i_0')!r}, "
              f"T_hw_0={p0.get('T_hw_0')!r}, ev_soc_0={p0.get('ev_soc_0')!r}), "
              f"base_endValue={(base or {}).get('endValue')!r}, "
              f"opt_endValue={_opt_end_value_terms(input_rows, output_rows)!r}, "
              f"base_cost_je_stunde={_fmt(base_list)}, opt_cost_je_stunde={_fmt(opt_list)}")
    except Exception as e:
        print("[Shyft] Diagnose-Log 'Plan teurer als Base Case' fehlgeschlagen:", repr(e))


def log_cached_plan_diagnostic():
    """Beim Add-on-Start: wertet den zuletzt gecachten Optimierungslauf noch einmal fuer den Diagnose-Log aus. Die
    eigentliche Diagnose (_log_plan_costlier_than_base) laeuft sonst nur, wenn ein FRISCHER Lauf eintrifft - ein Neustart
    (z.B. Update) leert aber das Container-Log, und bleibt danach ein neuer Lauf aus, stuende die Diagnose zum
    angezeigten Lauf nirgends mehr. Immer eine kurze Zusammenfassungszeile (base/opt/Differenz), damit erkennbar ist,
    dass die Auswertung lief - ist der Plan teurer als der Base Case, folgt zusaetzlich die ausfuehrliche Zeile."""
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
        input_csv, output_csv, creation_date_ms = cache.get("input_csv"), cache.get("output_csv"), cache.get("creation_date")
        if not input_csv or not output_csv or creation_date_ms is None:
            print("[Shyft] Plan-vs-Base-Diagnose: kein vollstaendiger gecachter Lauf vorhanden.")
            return
        start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
        input_rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
        output_rows = list(csv.DictReader(io.StringIO(output_csv)))
        net_profit_base = cache.get("netProfitBase48HoursSum")
        net_profit_opt = sum(_safe_float(r.get("profits_net_opt")) for r in output_rows) if output_rows else None
        x_sum_total = sum(_safe_float(r.get("X_sum")) for r in output_rows) if output_rows else None
        if net_profit_base is None or net_profit_opt is None:
            print(f"[Shyft] Plan-vs-Base-Diagnose (gecachter Lauf {start.isoformat()}): Base-Case- oder Optimierer-Summe fehlt (base={net_profit_base!r}, opt={net_profit_opt!r}).")
            return
        print(f"[Shyft] Plan-vs-Base-Diagnose (gecachter Lauf {start.isoformat()}, optimizer_run={cache.get('optimizer_run_id')!r}): "
              f"base48={net_profit_base:.4f}, opt48={net_profit_opt:.4f}, diff(opt-base)={net_profit_opt - net_profit_base:.4f}")
        _log_plan_costlier_than_base(cache, input_rows, output_rows, net_profit_base, net_profit_opt, x_sum_total,
                                     cache.get("optimizer_run_id"), start)
    except Exception as e:
        print("[Shyft] Plan-vs-Base-Diagnose beim Start fehlgeschlagen:", repr(e))


def _resolve_deferred_battery_ends(deferred, config):
    """Entfallene laufende Batterie-Aktionen (der neue Lauf plant fuer die laufende Stunde keine mehr): startet im selben Lauf
    eine andere Batterie-Aktion, loest sie die entfallene ab (kein Beenden - der Start stellt Modus/Limits direkt um), sonst
    wird die entfallene wirklich beendet."""
    if not deferred:
        return
    now_ms = time.time() * 1000
    started_ids = set(_read_current_config().get("startedShyftActionIds", []))
    successor = next((a for a in _read_computed_actions()
                      if a.get("Action Name") in BATTERY_ACTION_NAMES
                      and (a.get("Status") or "").lower().startswith("aktiv")
                      and a.get("Date Start") is not None and a["Date Start"] <= now_ms
                      and a.get("_id") not in started_ids
                      and is_action_type_enabled(config, a.get("Action Name"))), None)
    for old, was_really_started in deferred:
        if successor is not None and was_really_started:
            successor["_supersedes"] = old.get("Action Name")
            _update_computed_action(successor)
            old["Status"] = SUPERSEDED_STATUS  # die entfallene Aktion bleibt (siehe _retire_running_action) als "abgelöst" in der Liste
            old["Execution Status"] = "yes, finished"
            _update_computed_action(old)
            continue
        try:
            handle_shyft_action_end(old, was_really_started, config)
        except Exception as e:
            print(f"[Shyft] Sofortiges Beenden von '{old.get('Action Name')}' fehlgeschlagen:", repr(e))


def recompute_actions_from_optimizer_run(input_csv, output_csv, creation_date_ms, optimizer_run_id, base=None):
    """Wird bei jedem frischen Optimierungslauf aufgerufen (siehe _write_dashboard_cache) - berechnet und reconciled alle addon-seitigen Aktionstypen neu: 'Auto laden', 'Warmwasser', 'Heizung Soll-Temperatur', 'Verbraucher an', 'Batterie-Entladen verschieben', 'Batterie netzladen' und 'Batterie-Laden verschieben (PV-Ueberschuss)' - alle sieben bisher geplanten Aktionstypen sind damit umgesetzt.

    base: Rueckgabe von base_case.compute_base_case(input_csv) (siehe _write_dashboard_cache), liefert
    netProfitBase48HoursSum fuer die Verbrauchsanteils-Formel (_action_energy_savings) der vier
    Verbrauchs-Aktionstypen (Auto laden/Warmwasser/Heizung/Verbraucher an). Das Optimierer-Pendant
    (net_profit_opt) und x_sum_total werden hier direkt aus derselben output_csv aufsummiert, auf
    demselben GESAMTEN Optimierungszeitraum wie netProfitBase48HoursSum - nur dann gilt strukturell
    Base-Case-Kosten >= Optimierer-Kosten (siehe base_case.py)."""
    if is_demo_mode():
        return
    try:
        config = _read_current_config()
        start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
        input_rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";")) if input_csv else []
        output_rows = list(csv.DictReader(io.StringIO(output_csv))) if output_csv else []
        net_profit_base = (base or {}).get("netProfitBase48HoursSum")
        net_profit_opt = sum(_safe_float(r.get("profits_net_opt")) for r in output_rows) if output_rows else None
        x_sum_total = sum(_safe_float(r.get("X_sum")) for r in output_rows) if output_rows else None
        _log_plan_costlier_than_base(base, input_rows, output_rows, net_profit_base, net_profit_opt, x_sum_total, optimizer_run_id, start)
        # Bereits abgelaufene Stunden des Laufs verwerfen (siehe _skip_elapsed_hours) - net_profit_*/x_sum_total
        # oben bleiben bewusst ueber den GESAMTEN Lauf summiert (Vergleichsbasis zu netProfitBase48HoursSum).
        start, input_rows, output_rows = _skip_elapsed_hours(start, input_rows, output_rows)
        if not output_rows:
            print(f"[Shyft] Optimierungslauf {optimizer_run_id!r} enthaelt keine noch nicht abgelaufene Stunde mehr - keine Aktionen berechnet.")
            return
        # Alle Aktionstypen decken jetzt den GESAMTEN (noch nicht abgelaufenen) Optimierungszeitraum
        # ab, nicht mehr nur die ersten zehn Stunden (Nutzer-Vorgabe: die fruehere Zehn-Stunden-
        # Grenze war reine, unbegruendete Datensparsamkeit) - die Gerätesteuerung-TAB-Anzeige
        # begrenzt sich selbst wieder auf GERAETESTEUERUNG_DISPLAY_HOUR_WINDOW (siehe readShyftActions),
        # Charts lesen weiterhin den vollen Store.
        full_hour_window = len(output_rows)
        ev_actions = _drop_empty_window_actions(compute_ev_charge_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base, net_profit_opt, x_sum_total))
        _reconcile_computed_actions(config, EV_CHARGE_ACTION_NAME, EV_CHARGE_ID_PREFIX, ev_actions, start, hour_window=full_hour_window)
        dhw_actions = _drop_empty_window_actions(compute_dhw_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base, net_profit_opt, x_sum_total))
        _reconcile_computed_actions(config, DHW_ACTION_NAME, DHW_ID_PREFIX, dhw_actions, start, hour_window=full_hour_window)
        heizung_actions = _drop_empty_window_actions(compute_heizung_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base, net_profit_opt, x_sum_total))
        _reconcile_computed_actions(config, HEIZUNG_ACTION_NAME, HEIZUNG_ID_PREFIX, heizung_actions, start, hour_window=full_hour_window)
        od_actions = _drop_empty_window_actions(compute_od_actions(config, output_rows, input_rows, start, optimizer_run_id, net_profit_base, net_profit_opt, x_sum_total))
        _reconcile_computed_actions(config, OD_ACTION_NAME, OD_ID_PREFIX, od_actions, start, hour_window=full_hour_window)
        # VOR "Batterie netzladen" berechnen+reconcilen: dessen Vorrang-Check
        # (_discharge_shift_reserved_for_hour) liest den Store und braucht deshalb den frischen
        # Stand aus DIESEM Lauf, nicht den von der letzten Optimierung. Die umgekehrte Pruefung
        # (compute_battery_discharge_shift_actions gibt "Batterie netzladen" Vorrang) rechnet GR_B
        # direkt aus output_csv nach, ist also unabhaengig von der Reihenfolge hier korrekt.
        deferred_battery_ends = []
        battery_discharge_shift_actions = _drop_empty_window_actions(compute_battery_discharge_shift_actions(config, output_rows, input_rows, start, optimizer_run_id))
        _reconcile_computed_actions(config, BATTERY_DISCHARGE_SHIFT_ACTION_NAME, BATTERY_DISCHARGE_SHIFT_ID_PREFIX, battery_discharge_shift_actions, start, hour_window=full_hour_window, deferred_ends=deferred_battery_ends)
        battery_grid_charge_actions = _drop_empty_window_actions(compute_battery_grid_charge_actions(config, output_rows, input_rows, start, optimizer_run_id))
        _reconcile_computed_actions(config, BATTERY_GRID_CHARGE_ACTION_NAME, BATTERY_GRID_CHARGE_ID_PREFIX, battery_grid_charge_actions, start, hour_window=full_hour_window, replace_running=True, deferred_ends=deferred_battery_ends)
        battery_charge_shift_actions = _drop_empty_window_actions(compute_battery_charge_shift_actions(config, output_rows, input_rows, start, optimizer_run_id))
        _reconcile_computed_actions(config, BATTERY_CHARGE_SHIFT_ACTION_NAME, BATTERY_CHARGE_SHIFT_ID_PREFIX, battery_charge_shift_actions, start, hour_window=full_hour_window, deferred_ends=deferred_battery_ends)
        _resolve_deferred_battery_ends(deferred_battery_ends, config)
    except Exception as e:
        print("[Shyft] Aktionsberechnung aus Optimierungslauf fehlgeschlagen:", repr(e))
        return
    # Beendet der neue Lauf eine laufende Aktion (z.B. "Batterie netzladen" wird abgeloest) und legt deren Ersatz an,
    # soll der Ersatz SOFORT starten - nicht erst beim naechsten Viertelstunden-Poll (bis zu 15 Minuten ohne Steuerung,
    # Limits/Modus waeren in der Zwischenzeit zurueckgesetzt).
    try:
        process_shyft_actions(blocking=False)
    except Exception as e:
        print("[Shyft] Sofortstart nach Optimierungslauf fehlgeschlagen:", repr(e))
    try:
        update_charge_announcements()
    except Exception as e:
        print("[Shyft] Ladevorgang-Ankuendigung: Aktualisierung nach Optimierungslauf fehlgeschlagen:", repr(e))


def _find_next_hour_action(group, current):
    "Die 'geplante' Aktion desselben Aktionstyps fuer die unmittelbar folgende Stunde (Date Start == Date End der aktuellen Aktion) - Basis fuer die Verlaengerungs-Erkennung in run_hourly_action_transition."
    date_end = current.get("Date End")
    if date_end is None:
        return None
    return next((a for a in group if a.get("Date Start") == date_end and (a.get("Status") or "").lower() == "geplant"), None)


def _extend_into_next_hour(group, current):
    """Verlaengerung statt Beenden+Neustart: hat die Aktion der unmittelbar folgenden Stunde (siehe _find_next_hour_action) denselben Target
    Value wie die ablaufende current, wird current um deren Zeitfenster verlaengert (Energie, Kosten und Ersparnis summiert) und die Folgeaktion
    zurueckgegeben (der Aufrufer entfernt sie aus dem Store) - kein erneutes Triggern eines Geraets, das ohnehin schon mit demselben Zielwert
    laeuft. Ohne passende Folgeaktion None (current bleibt unveraendert). Gemeinsam genutzt vom Stundenwechsel (run_hourly_action_transition) und
    vom 15-Minuten-Poll (process_shyft_actions): beide laufen um :00 gleichzeitig - ohne dieselbe Verlaengerung im Poll beendete er (und stoppte
    damit z.B. die Wallbox) eine Aktion, die der Stundenwechsel Sekunden spaeter noch verlaengert haette."""
    next_action = _find_next_hour_action(group, current)
    if next_action is None:
        return None
    power_change = None
    if next_action.get("Target Value") != current.get("Target Value"):
        # "Auto laden": bleibt die Phasenzahl gleich, wird verlaengert und nur die Leistung angepasst - Beenden+Neustart zur vollen
        # Stunde waere nur fuer einen Phasenwechsel noetig (siehe needs_stop_before_phase_change).
        if not _ev_same_phase_power_change(current, next_action):
            return None
        power_change = (current.get("Target Value"), next_action.get("Target Value"))
    current["Date End"] = next_action.get("Date End")
    current["Energy (electr)"] = (current.get("Energy (electr)") or 0) + (next_action.get("Energy (electr)") or 0)
    # costsopt/costsbase nur summieren, wenn mindestens eine der beiden Stunden sie tatsaechlich gesetzt hatte - sonst wuerden hier faelschlich
    # "0 + 0"-Werte fuer Aktionstypen entstehen, die (siehe _battery_preservation_value) bewusst GAR KEIN Kosten-Paar fuehren, nur "Savings". Das
    # Frontend zeigte dann fuer diese Aktionen widerspruechlich "0,00 € / Ersparnis X € / 0,00 €" an (Nutzer-Meldung), obwohl die Ersparnis in
    # Wahrheit aus einer ganz anderen, unabhaengigen Kennzahl stammt.
    if current.get("costsopt") is not None or next_action.get("costsopt") is not None:
        current["costsopt"] = (current.get("costsopt") or 0) + (next_action.get("costsopt") or 0)
    if current.get("costsbase") is not None or next_action.get("costsbase") is not None:
        current["costsbase"] = (current.get("costsbase") or 0) + (next_action.get("costsbase") or 0)
    current["Savings"] = (current.get("Savings") or 0) + (next_action.get("Savings") or 0)
    if current.get("Quarter Plan") or next_action.get("Quarter Plan"):
        # Viertelstunden-Plaene beider Stunden zusammenfuehren (eine Stunde ohne Plan zaehlt als gleichmaessig mit ihrem Zielwert)
        merged = dict(current.get("Quarter Plan") or _flat_quarter_plan(current))
        merged.update(next_action.get("Quarter Plan") or _flat_quarter_plan(next_action))
        current["Quarter Plan"] = merged
        current["_qpSavingEur"] = (current.get("_qpSavingEur") or 0.0) + (next_action.get("_qpSavingEur") or 0.0)
    if power_change is not None:
        _apply_ev_power_change(current, *power_change)
    return next_action


def _ev_same_phase_power_change(current, next_action):
    """True, wenn zwei aufeinanderfolgende Optimierer-'Auto laden'-Aktionen unterschiedliche Leistung, aber dieselbe Phasenzahl haben
    (gleiche 1-/3-phasig-Schwelle wie compute_charging_phases_and_amps/needs_stop_before_phase_change). PV-Ueberschuss-Aktionen sind
    ausgenommen: ihre Leistung regelt die PV-Ueberschuss-Logik, nicht der Zielwert der Aktion."""
    if current.get("Action Name") != EV_CHARGE_ACTION_NAME or next_action.get("Action Name") != EV_CHARGE_ACTION_NAME:
        return False
    if current.get("PV Surplus") or next_action.get("PV Surplus"):
        return False
    old_kw, new_kw = current.get("Target Value"), next_action.get("Target Value")
    if not isinstance(old_kw, (int, float)) or not isinstance(new_kw, (int, float)) or old_kw <= 0 or new_kw <= 0:
        return False
    return compute_charging_phases_and_amps(old_kw)[0] == compute_charging_phases_and_amps(new_kw)[0]


def _apply_ev_power_change(action, old_kw, new_kw):
    """Stellt die laufende Wallbox bei einer ueber die Stundengrenze verlaengerten 'Auto laden'-Aktion auf die neue Leistung (ohne Stopp, Phasenzahl
    unveraendert) und vermerkt die Aenderung im Log der Aktion. Ist die Aktion nicht wirklich gestartet (z.B. Steuerung deaktiviert), bleibt es bei
    Zielwert und Log-Eintrag. Schlaegt das Umstellen fehl, wiederholt die Ladekontrolle den Befehl mit dem neuen Zielwert."""
    action["Target Value"] = new_kw
    if action.get("Quarter Plan"):
        return  # die Leistung je Viertelstunde stellt apply_ev_quarter_plans (15-Minuten-Poll) und schreibt sie ins Log
    note = f"Leistung von {_ev_check_kw(old_kw)} auf {_ev_check_kw(new_kw)} kW geändert (Phasenzahl unverändert, Ladevorgang läuft weiter)"
    if action.get("Execution Status") == "yes, started":
        try:
            execute_car_charge_adjust_power(new_kw)
        except Exception as e:
            print(f"[Shyft] Auto laden: Leistungsanpassung auf {new_kw} kW fehlgeschlagen: {e!r}")
            note += f" - Umstellen fehlgeschlagen: {e}"
        # Ladekontrolle: kurze Einschwingzeit, damit der Leistungssprung nicht als Abweichung zaehlt
        state = action.get("_evCheck")
        if isinstance(state, dict):
            state["grace_until_ms"] = time.time() * 1000 + EV_CHARGE_RETRY_GRACE_SECONDS * 1000
            state["pending"], state["pending_n"] = None, 0
    _append_action_log(action, note)


# "Abgeloest" statt "beendet": Wird eine Aktion durch eine andere ihrer Familie abgeloest, die im selben Moment startet
# (Batterie: Netzladen / Entladen verschieben / Laden verschieben untereinander; Heizung: neue Solltemperatur), wird die
# alte NICHT beendet - Beenden wuerde Modus/Limits bzw. die Solltemperatur auf den Ruhewert zuruecksetzen, nur damit der
# Start der neuen sie sofort wieder umstellt. Die alte Aktion bekommt den Status "abgelöst", die neue startet einfach.
SUPERSESSION_FAMILIES = (
    {BATTERY_GRID_CHARGE_ACTION_NAME, BATTERY_DISCHARGE_SHIFT_ACTION_NAME, BATTERY_CHARGE_SHIFT_ACTION_NAME},
    {HEIZUNG_ACTION_NAME},
)
SUPERSEDED_STATUS = "abgelöst"
# Die ablösende Aktion muss so nah am Ende der alten beginnen (Stundenwechsel bzw. verspaeteter Poll).
SUPERSESSION_START_TOLERANCE_MS = 5 * 60 * 1000


def _supersession_family(action_name):
    return next((family for family in SUPERSESSION_FAMILIES if action_name in family), None)


def _find_superseding(action, actions, now_ms, config):
    """Die Aktion derselben Familie, die genau jetzt anstelle von action uebernimmt (aktiv oder faellig geplant, Start
    innerhalb SUPERSESSION_START_TOLERANCE_MS um das Ende von action, Aktionstyp wirklich eingeschaltet) - sonst None,
    dann wird action regulaer beendet."""
    family = _supersession_family(action.get("Action Name"))
    date_end = action.get("Date End")
    if family is None or date_end is None:
        return None
    for other in actions:
        if other is action or other.get("_id") == action.get("_id") or other.get("Action Name") not in family:
            continue
        start = other.get("Date Start")
        status = (other.get("Status") or "").lower()
        if start is None or start > now_ms + 1000 or abs(start - date_end) > SUPERSESSION_START_TOLERANCE_MS:
            continue
        if not (status.startswith("aktiv") or status == "geplant"):
            continue
        if not is_action_type_enabled(config, other.get("Action Name")):
            continue  # wuerde nur simuliert - das Geraet bliebe sonst im Zustand der alten Aktion
        return other
    return None


def _mark_superseded(action, other):
    """Markiert action als durch other abgeloest (kein Beenden am Geraet). other bekommt den Hinweis, wen sie abloest -
    der Start stellt dann auch die Entitaeten der abgeloesten Aktion auf Ruhewert (siehe execute_battery_direct)."""
    action["Status"] = SUPERSEDED_STATUS
    if action.get("Execution Status") == "yes, started":
        action["Execution Status"] = "yes, finished"
    # Kein Log-Eintrag (siehe _reconcile_computed_actions): der Status "abgeloest" genuegt. Fehler beim Abloesen werden
    # weiterhin beim Start der neuen Aktion protokolliert.
    other["_supersedes"] = action.get("Action Name")


# Stundenwechsel, 15-Minuten-Poll, Wiederholungen fehlgeschlagener Batterie-Aktionen und der Sofortstart nach einem neuen
# Optimierungslauf lesen/schreiben dieselben Aktions-/Konfigurationsdaten und steuern dasselbe Geraet - sie laufen daher
# nacheinander, nie gleichzeitig (sonst koennten z.B. zwei Threads dieselbe Aktion doppelt starten).
_action_processing_lock = threading.RLock()


def run_hourly_action_transition():
    with _action_processing_lock:
        _run_hourly_action_transition_unlocked()


def _run_hourly_action_transition_unlocked():
    """Allgemeiner, aktionstyp-uebergreifender Stundenwechsel-Mechanismus (siehe Scheduler-Cron,
    minute=0) - gilt fuer jeden "Action Name" im lokalen Store (COMPUTED_ACTIONS_PATH), nicht nur
    "Auto laden":
      - Eine abgelaufene aktive Aktion (Date End erreicht) wird beendet: Status = "beendet" plus die
        tatsaechliche Steuerung (handle_shyft_action_end, z.B. der "Laden beenden"-Workflow).
      - Eine faellige geplante Aktion (Date Start erreicht) wird gestartet: Status = "aktiv" plus die
        tatsaechliche Steuerung (handle_shyft_action_start).
      - Verlaengerung statt Beenden+Neustart: hat die Aktion der unmittelbar folgenden Stunde
        denselben Target Value wie die gerade ablaufende, wird sie geloescht, ihre costsopt zur
        laufenden Aktion addiert und deren Date End um eine Stunde verlaengert - kein erneutes
        Triggern eines Geraets, das ohnehin schon mit demselben Zielwert laeuft.

    Feuert handle_shyft_action_start/end direkt (nicht ueber process_shyft_actions) - pflegt deshalb
    dieselben startedShyftActionIds/endedShyftActionIds wie process_shyft_actions (siehe dort), damit
    dessen naechster Poll (alle 15 Minuten, kann auf denselben Tick fallen) dieselbe Aktion nicht ein
    zweites Mal feuert."""
    if is_demo_mode():
        return
    config = _read_current_config()
    actions = _read_computed_actions()
    now_ms = time.time() * 1000
    started_ids = set(config.get("startedShyftActionIds", []))
    ended_ids = set(config.get("endedShyftActionIds", []))

    by_name = {}
    for a in actions:
        by_name.setdefault(a.get("Action Name"), []).append(a)

    to_remove_ids = set()
    changed = False
    # Alle Enden laufen VOR allen Starts - ueber alle Aktionstypen hinweg, nicht je Typ nacheinander. Sonst
    # haengt es an der (zufaelligen) Reihenfolge im Speicher, ob das Beenden der alten Batterie-Aktion NACH dem
    # Start der neuen laeuft und dessen Limits/Modus wieder ueberschreibt ("Aktion beenden" setzt die Limits
    # zurueck) - beobachtet am Stundenwechsel (z.B. Netzladen-Limit direkt nach dem Start wieder auf Maximum).
    pending_starts = []  # (name, enabled, action)

    for name, group in by_name.items():
        enabled = is_action_type_enabled(config, name)

        expiring = [a for a in group
                    if (a.get("Status") or "").lower().startswith("aktiv")
                    and a.get("Date End") is not None and a["Date End"] <= now_ms]
        for current in expiring:
            next_action = _extend_into_next_hour(group, current)
            if next_action is not None:
                to_remove_ids.add(next_action.get("_id"))
                changed = True
                continue
            action_id = current.get("_id")
            superseding = _find_superseding(current, actions, now_ms, config) if action_id and action_id not in ended_ids else None
            if superseding is not None:
                was_really_started = current.get("Execution Status") == "yes, started"
                _mark_superseded(current, superseding)
                ended_ids.add(action_id)
                if was_really_started:
                    try:
                        energy_archive.archive_completed_action(current)
                    except Exception as e:
                        print("[Shyft] Energie-Archiv: Aktion konnte nicht archiviert werden:", repr(e))
                changed = True
                continue
            if action_id and action_id not in ended_ids:
                # wie bei _reconcile_computed_actions: der Toggle zum jetzigen Zeitpunkt ist nicht
                # massgeblich, sondern ob die Aktion beim Start wirklich ausgefuehrt wurde
                was_really_started = current.get("Execution Status") == "yes, started"
                try:
                    handle_shyft_action_end(current, was_really_started, config)
                except Exception as e:
                    print(f"[Shyft] Stundenwechsel: Beenden von '{name}' fehlgeschlagen:", repr(e))
                # "yes, not finished": Beenden schlug fehl -> nicht vormerken, der Poll/die Wiederholung versucht es erneut
                if current.get("Execution Status") != "yes, not finished":
                    ended_ids.add(action_id)
                if was_really_started:
                    try:
                        energy_archive.archive_completed_action(current)
                    except Exception as e:
                        print("[Shyft] Energie-Archiv: Aktion konnte nicht archiviert werden:", repr(e))
            current["Status"] = "beendet"
            changed = True

        due = [a for a in group
               if (a.get("Status") or "").lower() == "geplant"
               and a.get("Date Start") is not None and a["Date Start"] <= now_ms
               and a.get("_id") not in to_remove_ids]
        for action in due:
            action["Status"] = "aktiv"
            pending_starts.append((name, enabled, action))
            changed = True

    for name, enabled, action in pending_starts:
        action_id = action.get("_id")
        if action_id and action_id not in started_ids:
            try:
                handle_shyft_action_start(action, enabled, config)
            except Exception as e:
                print(f"[Shyft] Stundenwechsel: Start von '{name}' fehlgeschlagen:", repr(e))
            # "no, error": Start schlug fehl -> nicht vormerken, der Poll/die Wiederholung versucht es erneut
            if action.get("Execution Status") != "no, error":
                started_ids.add(action_id)

    if changed:
        result_actions = [a for a in actions if a.get("_id") not in to_remove_ids and not a.get("_discard")]
        _write_computed_actions(result_actions)
        config["startedShyftActionIds"] = sorted(started_ids)
        config["endedShyftActionIds"] = sorted(ended_ids)
        _write_current_config(config)


def process_shyft_actions(blocking=True):
    """blocking=False (Wiederholungen/Sofortstart): ueberspringt den Lauf, wenn gerade Stundenwechsel/Poll laufen."""
    if not _action_processing_lock.acquire(blocking=blocking):
        return
    try:
        _process_shyft_actions_unlocked()
    finally:
        _action_processing_lock.release()


def _process_shyft_actions_unlocked():
    """Checks the addon's own locally computed action list (COMPUTED_ACTIONS_PATH, see
    recompute_actions_from_optimizer_run - no Bubble call anymore) and fires start/end hooks based
    on timing, independent of what's currently recorded as Status (see
    handle_shyft_action_start/end).

    Start: Status is "aktiv" and Date Start has passed - fired exactly once per action id,
    tracked via a persisted set of already-started ids. This also covers extended actions for
    free: an extension keeps the same id and only pushes Date End further out, so it's already
    in the set and won't fire again. A superseded ("abgeloest") action gets a new id,
    which correctly fires its own start.

    End: Date End has passed, regardless of Status - fired exactly once per action id, tracked
    via a persisted set of already-ended ids so it survives addon restarts and doesn't require
    re-checking the store.

    Whether a fire is "real" or "simulated only" is decided per Aktionstyp via the addon's own
    actionTypeEnabled toggle (see is_action_type_enabled).
    """
    if is_demo_mode():
        return
    config = _read_current_config()
    started_ids = set(config.get("startedShyftActionIds", []))
    ended_ids = set(config.get("endedShyftActionIds", []))

    actions = _read_computed_actions()
    now_ms = time.time() * 1000
    seen_ids = set()

    # Zwei Durchlaeufe: zuerst alle Enden, dann alle Starts (siehe run_hourly_action_transition - sonst kann das
    # Beenden einer alten Batterie-Aktion den Start der neuen im selben Poll wieder ueberschreiben).
    absorbed_ids = set()  # in eine Vorgaengeraktion verlaengerte Folgeaktionen (siehe _extend_into_next_hour), nicht mehr zu verarbeiten
    for action in list(actions):
        action_id = action.get("_id")
        if action_id in absorbed_ids:
            continue
        if action_id:
            seen_ids.add(action_id)

        date_end = action.get("Date End")
        end_passed = date_end is not None and date_end <= now_ms
        if end_passed and action_id and action_id not in ended_ids and (action.get("Status") or "").lower().startswith("aktiv"):
            # Wie im Stundenwechsel (siehe _extend_into_next_hour): geht die Aktion mit demselben Zielwert in der Folgestunde weiter, wird sie
            # verlaengert statt beendet - sonst haengt es an der Reihenfolge der beiden um :00 gleichzeitig laufenden Jobs, ob die Wallbox
            # kurz nach dem Stundenwechsel gestoppt wird und die (danach doch noch verlaengerte) Aktion nie wieder startet.
            same_type = [a for a in actions if a.get("Action Name") == action.get("Action Name")]
            absorbed = _extend_into_next_hour(same_type, action)
            if absorbed is not None:
                _update_computed_action(action)
                _write_computed_actions([a for a in _read_computed_actions() if a.get("_id") != absorbed.get("_id")])
                if absorbed in actions:
                    actions.remove(absorbed)
                absorbed_ids.add(absorbed.get("_id"))
                continue
        if end_passed and action_id and action_id not in ended_ids:
            superseding = _find_superseding(action, actions, now_ms, config)
            if superseding is not None:
                _mark_superseded(action, superseding)
                _update_computed_action(action)
                _update_computed_action(superseding)  # Hinweis "_supersedes" festhalten, bevor deren Start folgt
                ended_ids.add(action_id)
                continue
            # der aktuelle Toggle-Zustand ist hier nicht massgeblich (koennte sich seit dem Start
            # geaendert haben) - entscheidend ist, ob die Aktion beim Start wirklich ausgefuehrt wurde
            was_really_started = action.get("Execution Status") in ("yes, started", "yes, not finished", "yes, finished")
            handle_shyft_action_end(action, was_really_started, config)
            # "yes, not finished": Ende schlug fehl -> nicht als beendet vormerken, naechster Poll erneut.
            if action.get("Execution Status") != "yes, not finished":
                ended_ids.add(action_id)

    for action in actions:
        action_id = action.get("_id")
        enabled = is_action_type_enabled(config, action.get("Action Name"))

        # Kann Status/Date Start umbiegen (Aufschub bei vollem Speicher + PV-Ueberschuss, siehe
        # _apply_battery_discharge_shift_hold) - deshalb VOR dem generischen Start-Pfad unten lesen.
        if action.get("Action Name") == BATTERY_DISCHARGE_SHIFT_ACTION_NAME:
            already_started = bool(action_id) and action_id in started_ids
            if _apply_battery_discharge_shift_hold(action, config, now_ms, enabled, already_started) and action_id:
                started_ids.add(action_id)  # schon gestartet - generischer Pfad unten soll das nicht wiederholen

        status = (action.get("Status") or "").lower()
        is_active = status.startswith("aktiv")
        date_start = action.get("Date Start")
        date_end = action.get("Date End")

        end_passed = date_end is not None and date_end <= now_ms
        if is_active and date_start is not None and date_start <= now_ms and not end_passed and action_id and action_id not in started_ids:
            handle_shyft_action_start(action, enabled, config)
            # "no, error" (nicht bereit / Geraet meldete Fehler): NICHT als gestartet vormerken -
            # der naechste Poll versucht es erneut, bis der Nutzer das Geraet fixt.
            if action.get("Execution Status") != "no, error":
                started_ids.add(action_id)

    # Viertelstunden-Plaene laufender "Auto laden"-Aktionen anwenden (Pause/Fortsetzen/Leistung je Viertelstunde, siehe apply_ev_quarter_plans) - nach den
    # Starts (handle_shyft_action_start speichert die Aktion selbst, apply_ev_quarter_plans liest den Store frisch).
    try:
        apply_ev_quarter_plans(config, now_ms)
    except Exception as e:
        print("[Shyft] Viertelstunden-Plaene konnten nicht angewendet werden:", repr(e))

    # Laufende Aktionen mit dem Steuerungs-Schalter abgleichen (Start/Stopp nachholen bzw. fehlgeschlagene
    # Nachhol-Versuche wiederholen, siehe reconcile_running_actions_with_toggles).
    config["startedShyftActionIds"] = sorted(started_ids)
    config["endedShyftActionIds"] = sorted(ended_ids)
    try:
        reconcile_running_actions_with_toggles(config)
    except Exception as e:
        print("[Shyft] Abgleich laufender Aktionen mit den Steuerungs-Schaltern fehlgeschlagen:", repr(e))
    started_ids = set(config.get("startedShyftActionIds", []))
    ended_ids = set(config.get("endedShyftActionIds", []))

    # only keep ids that could still turn up in a future poll, so these don't grow forever
    config["startedShyftActionIds"] = sorted(started_ids & seen_ids)
    config["endedShyftActionIds"] = sorted(ended_ids & seen_ids)
    _write_current_config(config)

    # Einmal pro Poll statt pro Aktion - deckt AUCH den Ruhezustand ab (keine Aktion aktiv, siehe
    # Modul-Kommentar bei check_device_status_deviation), nicht nur laufende Aktionen. Nutzt die
    # frischen Start/Ende-Uebergaenge von oben (frisch _read_computed_actions()).
    try:
        check_device_status_deviation(config)
    except Exception as e:
        print("[Shyft] check_device_status_deviation fehlgeschlagen:", repr(e))


def apply_action_type_toggle_changes(old_map, new_map, config):
    """Called from writeConfig when the actionTypeEnabled toggles changed. A currently running
    action of an affected Aktionstyp must be stopped/started right away instead of waiting for
    the next scheduled poll (up to 15 min later) - see reconcile_running_actions_with_toggles.
    """
    changed_keys = [k for k in new_map if new_map.get(k, True) != old_map.get(k, True)]
    changed_names = {ACTION_TYPE_TOGGLE_KEYS[k] for k in changed_keys if k in ACTION_TYPE_TOGGLE_KEYS}
    if changed_names:
        reconcile_running_actions_with_toggles(config, changed_names, toggled_now=True)


# Execution Status, bei denen der Startbefehl am Geraet angekommen ist und noch kein erfolgreicher Stopp folgte
# ("yes, not finished" = ein Stoppbefehl schlug fehl, das Geraet laeuft also vermutlich noch).
_DEVICE_RUNNING_EXEC_STATUSES = ("yes, started", "yes, not finished")


def reconcile_running_actions_with_toggles(config, action_names=None, toggled_now=False):
    """Gleicht LAUFENDE Aktionen mit dem Steuerungs-Schalter ihres Aktionstyps ab (beide Richtungen):
    - Schalter an, Aktion lief bisher nur simuliert (oder wurde per Schalter gestoppt): Startbefehl nachtraeglich senden.
    - Schalter aus, Startbefehl war am Geraet angekommen: Stoppbefehl senden.
    Entscheidend ist der Execution Status (was am Geraet wirklich passiert ist), NICHT startedShyftActionIds - eine
    deaktiviert gestartete Aktion steht dort schon drin (nur simuliert), sonst wuerde sie beim Aktivieren nie gestartet.
    Laeuft sofort nach dem Umlegen (toggled_now=True, aus writeConfig) und bei jedem Poll fuer alle Aktionstypen
    (siehe process_shyft_actions) - so wird ein fehlgeschlagener Start/Stopp spaetestens beim naechsten Poll wiederholt.
    Jeder Schritt landet im Log der Aktion. Schreibt die Id-Listen in config; persistieren muss der Aufrufer."""
    actions = _read_computed_actions()
    now_ms = time.time() * 1000
    started_ids = set(config.get("startedShyftActionIds", []))
    ended_ids = set(config.get("endedShyftActionIds", []))

    for action in actions:
        action_name = action.get("Action Name")
        if action_name not in ACTION_NAME_TO_ACTOR_KEY:
            continue
        if action_names is not None and action_name not in action_names:
            continue
        action_id = action.get("_id")
        status = (action.get("Status") or "").lower()
        date_start = action.get("Date Start")
        date_end = action.get("Date End")
        # nur gerade laufende Aktionen - eine kuenftige uebernimmt den Schalter beim normalen Start im Poll
        if not (action_id and status.startswith("aktiv") and date_start is not None and date_start <= now_ms):
            continue
        if date_end is not None and date_end <= now_ms:
            continue
        # noch nie im Poll gestartet (z.B. Fehlerwiederholung "no, error" laeuft): das erledigt der normale Startpfad
        if action_id not in started_ids:
            continue

        exec_status = action.get("Execution Status")
        device_running = exec_status in _DEVICE_RUNNING_EXEC_STATUSES
        enabled = is_action_type_enabled(config, action_name)

        if enabled and not device_running:
            # "no, deactivated" = lief bisher nur simuliert; "no, error" = nachtraeglicher Start schlug fehl (Wiederholung).
            # "yes, finished" nur direkt nach dem Umlegen bzw. bei offenem Nachhol-Start - im Poll koennte das auch ein
            # regulaer vorzeitig beendeter Lauf sein (z.B. Auto voll), der nicht neu gestartet werden darf.
            if exec_status == "yes, finished" and not (toggled_now or action.get("_toggleStartPending")):
                continue
            if exec_status not in ("no, deactivated", "no, error", "yes, finished"):
                continue
            if exec_status != "no, error":  # Wiederholungen nicht jedes Mal erneut ins Log schreiben
                _append_action_log(action, "Steuerung aktiviert - Startbefehl wird nachträglich ans Gerät gesendet.")
            ended_ids.discard(action_id)
            handle_shyft_action_start(action, True, config)
            if action.get("Execution Status") == "no, error":
                if exec_status != "no, error":
                    _append_action_log(action, "Nachträglicher Start fehlgeschlagen - neuer Versuch beim nächsten Poll.")
                action["_toggleStartPending"] = True
            else:
                if exec_status == "no, error":
                    _append_action_log(action, "Nachträglicher Start jetzt gelungen.")
                action.pop("_toggleStartPending", None)
            _update_computed_action(action)
        elif enabled and device_running and exec_status == "yes, not finished" and toggled_now:
            # Stopp nach dem Deaktivieren war fehlgeschlagen, jetzt wieder aktiviert: das Geraet laeuft noch - einfach weiterlaufen lassen.
            action["Execution Status"] = "yes, started"
            action.pop("Error Message", None)
            ended_ids.discard(action_id)
            _append_action_log(action, "Steuerung wieder aktiviert - Aktion läuft am Gerät weiter.")
            _update_computed_action(action)
        elif not enabled and device_running:
            if exec_status == "yes, started":  # Wiederholungen nicht jedes Mal erneut ins Log schreiben
                _append_action_log(action, "Steuerung deaktiviert - Stoppbefehl wird ans Gerät gesendet.")
            handle_shyft_action_end(action, True, config)
            if action.get("Execution Status") == "yes, not finished":
                ended_ids.discard(action_id)
                if exec_status == "yes, started":
                    _append_action_log(action, "Stoppbefehl nach dem Deaktivieren fehlgeschlagen - neuer Versuch beim nächsten Poll.")
            else:
                ended_ids.add(action_id)
                _append_action_log(action, "Am Gerät gestoppt, die restliche Zeit wird nur simuliert.")
            _update_computed_action(action)
        elif not enabled and toggled_now and exec_status == "no, error":
            # Start schlug fehl und wird nicht mehr gebraucht: kein Fehler mehr, nur noch simuliert
            action["Execution Status"] = "no, deactivated"
            action.pop("Error Message", None)
            action.pop("_toggleStartPending", None)
            _append_action_log(action, "Steuerung deaktiviert - Aktion wird nur noch simuliert.")
            _update_computed_action(action)

    config["startedShyftActionIds"] = sorted(started_ids)
    config["endedShyftActionIds"] = sorted(ended_ids)


def _read_pv_forecast_snapshot():
    try:
        with open(PV_FORECAST_SNAPSHOT_PATH, "r") as f:
            return json.load(f)
    except Exception:
        return None


def _maybe_freeze_pv_forecast_snapshot(input_csv, creation_date_ms):
    """Aktualisiert PV_FORECAST_SNAPSHOT_PATH fuer den heutigen (lokalen) Kalendertag - anders als
    der Name (historisch) nahelegt, NICHT nur einmal taeglich: fuer bereits VERGANGENE Stunden wird
    der zuletzt aufgezeichnete Wert beibehalten (das war "die letzte Prognose vor Eintritt der
    Stunde" und soll sich nicht mehr aendern), fuer noch bevorstehende (oder gerade laufende)
    Stunden wird dagegen bei jedem Aufruf die aktuelle Prognose aus dem JUST gefetchten input_csv
    uebernommen - sync_dashboard_chart_data() ruft das alle paar Stunden mit neuen Daten auf, jede
    noch nicht eingetretene Stunde bekommt so schrittweise eine aktuellere Prognose nachgetragen,
    bis sie selbst vergangen ist und einfriert. Nimmt aus input_csv nur die Zeilen, die tatsaechlich
    auf "heute" fallen - deckt die Prognose den bisherigen Tagesverlauf (noch) nicht ab (z.B. weil
    creation_date schon nach 0 Uhr liegt), bleiben diese fruehen Stunden einfach leer statt geraten.

    Nutzt die Systemzeitzone des Containers fuer den Tagesbezug (bei einer normalen Home-Assistant-
    OS/Supervised-Installation identisch zur in HA konfigurierten Zeitzone)."""
    today_local = date.today().isoformat()
    existing = _read_pv_forecast_snapshot()
    existing_by_label = {}
    if existing and existing.get("date") == today_local:
        existing_by_label = dict(zip(existing.get("labels", []), existing.get("pv_generation", [])))

    now_hour_local = _local_now().replace(minute=0, second=0, microsecond=0)
    start_utc = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    try:
        rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
    except Exception as e:
        print("[Shyft] PV-Prognose-Snapshot: input_csv konnte nicht gelesen werden:", repr(e))
        return

    # Start bei existing_by_label (nicht bei einer leeren Reihe): jeder Lauf deckt nur noch ab seiner
    # eigenen Erstellzeit vorwaerts ab (siehe Docstring), ein spaeterer Lauf enthaelt also i.d.R.
    # KEINE Zeile mehr fuer laengst vergangene fruehe Tagesstunden. Ohne dieses Vorbelegen wuerden
    # solche schon eingefrorenen Stunden bei jedem weiteren Sync aus dem Snapshot herausfallen, statt
    # (wie beabsichtigt) dauerhaft erhalten zu bleiben - sie kommen in `rows` schlicht nie wieder vor.
    merged = dict(existing_by_label)
    # Diagnose (siehe pv_forecast.log_anomaly): was kam im input_csv an? Ein Wert > 3 kW, der mehr als doppelt so hoch ist wie die Vorstunde, und/oder
    # ein Sprung gegenueber dem bisher fuer dieselbe Stunde gespeicherten Wert (anderer Lauf) wird mit allen Details geloggt.
    try:
        pv_values = [_safe_float(r.get("PV_generation")) for r in rows]
        logged_anomalies = 0
        for i, value in enumerate(pv_values):
            row_dt_utc = start_utc + timedelta(hours=i)
            if row_dt_utc.astimezone(get_ha_timezone()) < now_hour_local or logged_anomalies >= pv_forecast.PV_ANOMALY_MAX_ENTRIES_PER_CALL:
                continue
            label = row_dt_utc.isoformat()
            previous_value = pv_values[i - 1] if i > 0 else None
            stored_value = existing_by_label.get(label)
            spike = pv_forecast.is_pv_spike(value, previous_value)
            run_jump = stored_value is not None and value > pv_forecast.PV_ANOMALY_MIN_KW and value > pv_forecast.PV_ANOMALY_RATIO * stored_value
            if spike or run_jump:
                pv_forecast.log_anomaly("input_csv", {
                    "hour": label, "kw": round(value, 3), "row_index": i, "prev_row_kw": previous_value, "stored_value_same_hour": stored_value,
                    "spike_vs_prev_hour": spike, "jump_vs_stored": run_jump, "run_creation_ms": creation_date_ms,
                    "next_row_kw": pv_values[i + 1] if i + 1 < len(pv_values) else None})
                logged_anomalies += 1
    except Exception as e:
        print("[Shyft] PV-Prognose-Diagnose (input_csv) fehlgeschlagen:", repr(e))
    for i, row in enumerate(rows):
        row_dt_utc = start_utc + timedelta(hours=i)
        row_dt_local = row_dt_utc.astimezone(get_ha_timezone())
        if row_dt_local.date().isoformat() != today_local:
            continue
        label = row_dt_utc.isoformat()
        if row_dt_local < now_hour_local and label in merged:
            continue  # bereits vergangen UND schon aufgezeichnet - eingefroren lassen, nicht ueberschreiben
        merged[label] = _safe_float(row.get("PV_generation"))
    if not merged:
        return  # Prognose deckt "heute" (noch) gar nicht ab - naechster Sync versucht es erneut

    labels = sorted(merged, key=datetime.fromisoformat)
    pv_generation = [merged[label] for label in labels]
    try:
        with open(PV_FORECAST_SNAPSHOT_PATH, "w") as f:
            json.dump({"date": today_local, "labels": labels, "pv_generation": pv_generation}, f)
    except Exception as e:
        print("[Shyft] PV-Prognose-Snapshot konnte nicht gespeichert werden:", repr(e))


def _read_battery_soc_forecast_snapshot():
    try:
        with open(BATTERY_SOC_FORECAST_SNAPSHOT_PATH, "r") as f:
            return json.load(f)
    except Exception:
        return None


def _maybe_freeze_battery_soc_forecast_snapshot(output_csv, creation_date_ms):
    """Experimentelles Gegenstueck zu _maybe_freeze_pv_forecast_snapshot fuer SOC_B (statt
    PV_generation, aus output_csv statt input_csv - selbe Stunden-Konvention wie
    _read_future_battery_soc_forecast_by_hour: Zeile i = creation_date_ms + i Stunden, kein eigener
    Zeitstempel je Zeile). Vergangene Stunden von heute bleiben auf dem Wert eingefroren, den der
    zu ihrer Zeit juengste Optimierungslauf fuer sie vorhergesagt hatte; noch bevorstehende Stunden
    bekommen bei jedem Sync die aktuellste Prognose nachgetragen. Rein diagnostisch (siehe
    BATTERY_SOC_FORECAST_SNAPSHOT_PATH) - beeinflusst die normale Prognose-Anzeige nicht."""
    if not output_csv:
        return
    today_local = date.today().isoformat()
    existing = _read_battery_soc_forecast_snapshot()
    existing_by_label = {}
    if existing and existing.get("date") == today_local:
        existing_by_label = dict(zip(existing.get("labels", []), existing.get("soc", [])))

    now_hour_local = _local_now().replace(minute=0, second=0, microsecond=0)
    start_utc = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    try:
        rows = list(csv.DictReader(io.StringIO(output_csv)))
    except Exception as e:
        print("[Shyft] Ladestand-Heimspeicher-Planungs-Snapshot: output_csv konnte nicht gelesen werden:", repr(e))
        return

    # Siehe _maybe_freeze_pv_forecast_snapshot: erst existing_by_label vorbelegen, sonst faellt eine
    # laengst vergangene fruehe Stunde aus dem Snapshot heraus, sobald ein spaeterer Lauf (der nur
    # noch ab seiner eigenen Erstellzeit vorwaerts rechnet) keine Zeile mehr fuer sie liefert.
    merged = dict(existing_by_label)
    for i, row in enumerate(rows):
        row_dt_utc = start_utc + timedelta(hours=i)
        row_dt_local = row_dt_utc.astimezone(get_ha_timezone())
        if row_dt_local.date().isoformat() != today_local:
            continue
        label = row_dt_utc.isoformat()
        if row_dt_local < now_hour_local and label in merged:
            continue  # vergangene, bereits aufgezeichnete Stunde - eingefroren lassen
        merged[label] = _safe_float(row.get("SOC_B"))
    if not merged:
        return  # Lauf deckt "heute" (noch) gar nicht ab - naechster Sync versucht es erneut

    labels = sorted(merged, key=datetime.fromisoformat)
    soc = [merged[label] for label in labels]
    try:
        with open(BATTERY_SOC_FORECAST_SNAPSHOT_PATH, "w") as f:
            json.dump({"date": today_local, "labels": labels, "soc": soc}, f)
    except Exception as e:
        print("[Shyft] Ladestand-Heimspeicher-Planungs-Snapshot konnte nicht gespeichert werden:", repr(e))


# Statische, mit dem Addon ausgelieferte Beispieldaten fuers Dashboard im Demo-Modus (siehe
# _load_demo_dashboard_data) - kein Bubble-Call noetig, solange kein echter Account existiert.
DEMO_INPUT_CSV_PATH = "demo_data/demo_input.csv"
DEMO_OUTPUT_CSV_PATH = "demo_data/demo_output.csv"

# Fixer Anteil (Netzentgelt/Abgaben/Steuer/Lieferantenmarge, brutto) fuer die LIVE-Strompreiskurve
# im Demo-Modus - es gibt keinen echten Config-Default dafuer (siehe defaultShyftConfig.json), also
# hier ein realistischer Richtwert, damit die Demo-Charts zur aktuellen Boersenlage passen.
DEMO_DYNAMIC_SURCHARGE_CENT = 22


def _overlay_live_demo_series(input_csv, start_utc):
    """Ueberschreibt im statischen Demo-input_csv die Spalten Temperature / PV_generation / p_buy
    mit LIVE-Werten (open-meteo-Wetter + Default-m2-PV-Prognose + Energy-Charts-Boersenpreis + fixer
    Anteil), damit die Dashboard-Charts im Demo-Modus zur aktuellen Jahreszeit / Boersenlage passen
    statt eine statische Sommerkurve zu zeigen. Bewusst inkonsistent zum restlichen (statischen)
    Demo-Datensatz - Nutzerwunsch. Best effort: schlaegt eine Quelle fehl, bleibt die jeweilige
    Spalte auf ihren statischen Demo-Werten."""
    try:
        reader = csv.DictReader(io.StringIO(input_csv), delimiter=";")
        rows = list(reader)
        fieldnames = reader.fieldnames
    except Exception as e:
        print("[Shyft] Demo-Charts: input_csv nicht parsebar, nutze statische Werte:", repr(e))
        return input_csv
    if not rows or not fieldnames:
        return input_csv
    n = len(rows)

    # Wetter/PV: compute_site_weather_fields indiziert ab lokaler Mitternacht heute - auf die
    # start_utc-Zeile (= Zeile 0 der Charts) ausrichten.
    temps, pv_kw = [], []
    try:
        midnight_local = _local_now().replace(hour=0, minute=0, second=0, microsecond=0)
        offset_h = max(0, round((start_utc.timestamp() - midnight_local.timestamp()) / 3600))
        wf = pv_forecast.compute_site_weather_fields(offset_h + n, pv_sensor_configured=True)
        temps = wf["temperature"].split(",")[offset_h:offset_h + n]
        pv_kw = wf["pvPrediction"].split(",")[offset_h:offset_h + n]
    except Exception as e:
        print("[Shyft] Demo-Charts: Live-Wetter/PV nicht verfuegbar, nutze statische Werte:", repr(e))
    weather_ok = bool(temps) and any(t not in ("", "0", "0.0") for t in temps)

    # Boersenpreis (EUR/kWh) + fixer Anteil, stundengenau ab start_utc.
    try:
        price_arr = compute_price_buy_array(
            {"electricityTariffMode": "dynamic", "electricityDynamicSurchargeCent": DEMO_DYNAMIC_SURCHARGE_CENT},
            start_utc, n)
    except Exception as e:
        print("[Shyft] Demo-Charts: Live-Strompreis nicht verfuegbar, nutze statische Werte:", repr(e))
        price_arr = None

    if not weather_ok and not price_arr:
        return input_csv

    for i, row in enumerate(rows):
        if weather_ok:
            if i < len(temps):
                row["Temperature"] = temps[i]
            if i < len(pv_kw):
                row["PV_generation"] = pv_kw[i]
        if price_arr and i < len(price_arr):
            row["p_buy"] = f"{price_arr[i]:.5f}"

    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(fieldnames), delimiter=";", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


# ----------------------------------------------------------------------------
# Demo-Profil (Nutzer-Vorgabe: im Demo-Modus keine Luecken in den Prognose-vs-Ist-Charts): der
# statische Demo-Lauf (DEMO_OUTPUT_CSV_PATH, 48 Stunden) ist fest ab 0 Uhr lokal HEUTE verankert -
# Zeile i = Stunde i ab Mitternacht. Frueher wurde er bei jedem Sync "ab jetzt" neu verankert; die
# vergangenen Stunden kamen dann nur aus frueheren Syncs (zusammengesetzte Prognose), und lief das
# Addon ein paar Stunden nicht (Update/Neustart), blieb dort eine Luecke. Zudem haben Demo-Geraete
# keine HA-Historie, es gab also gar keine Ist-Linie. Jetzt wird beides synthetisch aus demselben
# Profil erzeugt: die Prognose fuer vergangene Stunden (_backfill_demo_stitched_forecast) und die
# Ist-Werte der Demo-Geraete (_demo_hourly_actual/_demo_fine_points) - deterministisch, damit Ist,
# Prognose und Live-Wert im Energiefluss zusammenpassen. Alles lokal, kein Bubble-Aufruf.
# Ueber Zeile 47 hinaus (spaet am Abend reicht der 48h-Horizont sonst nicht) wiederholt sich der
# zweite Tag des Datensatzes (Zeilen 24..47).
# ----------------------------------------------------------------------------
DEMO_PROFILE_DAY_HOURS = 24
# sensor_key -> (output_csv-Spalte, Faktor): Demo-Sensoren, deren Ist-Verlauf aus dem Profil kommt.
DEMO_PROFILE_SENSOR_COLUMNS = {
    "battery_state_of_charge": ("SOC_B", 1.0),
    "heatpump_dhw_tank_temp": ("T_HW", 1.0),
    "electronicvehicle_state_of_charge": ("SOC_EV", 100.0),
}
# Startzustands-Spalten im input_csv, die zur jeweiligen Startstunde des verschobenen Laufs passen muessen
# (input-Spalte -> output-Spalte), sonst rechnet der Base Case von einem anderen Zustand aus.
DEMO_INPUT_INITIAL_STATE_COLUMNS = {"SOC_b_0_percent": "SOC_B", "T_hw_0": "T_HW", "ev_soc_0": "SOC_EV", "T_i_0": "T_i"}
_demo_csv_cache = {}


def _read_demo_csv(path):
    "Inhalt einer mitgelieferten Demo-CSV (im Speicher gehalten, die Dateien aendern sich zur Laufzeit nie). Wirft FileNotFoundError."
    if path not in _demo_csv_cache:
        with open(path, "r", encoding="utf-8") as f:
            _demo_csv_cache[path] = f.read()
    return _demo_csv_cache[path]


def _demo_profile_rows():
    "Zeilen des Demo-output_csv als Liste von Dicts ([] ohne Demo-Datei)."
    try:
        return list(csv.DictReader(io.StringIO(_read_demo_csv(DEMO_OUTPUT_CSV_PATH))))
    except Exception:
        return []


def _demo_profile_index(hour_offset, row_count):
    "Profilzeile fuer Stunde hour_offset ab 0 Uhr heute - ab row_count wiederholt sich der zweite Tag (siehe oben)."
    hour_offset = max(0, hour_offset)
    if hour_offset < row_count or row_count <= DEMO_PROFILE_DAY_HOURS:
        return min(hour_offset, row_count - 1)
    return DEMO_PROFILE_DAY_HOURS + (hour_offset - DEMO_PROFILE_DAY_HOURS) % (row_count - DEMO_PROFILE_DAY_HOURS)


def _demo_midnight_local():
    return _hour_floor(_local_now().replace(hour=0))


def _demo_hours_since_midnight(dt):
    "Ganze Stunden von 0 Uhr lokal heute bis dt (aware) - echte Stunden, auch an Tagen mit Zeitumstellung."
    return int((dt - _demo_midnight_local()).total_seconds() // 3600)


def _demo_profile_value(column, dt, rows=None):
    "Wert der Profilspalte column zum Zeitpunkt dt (aware), linear zwischen den Stundenwerten interpoliert - None ohne Profil/Spalte."
    rows = rows if rows is not None else _demo_profile_rows()
    if not rows or column not in rows[0]:
        return None
    hours = max(0.0, (dt - _demo_midnight_local()).total_seconds() / 3600)
    i = int(hours)
    v0 = _safe_float(rows[_demo_profile_index(i, len(rows))].get(column))
    v1 = _safe_float(rows[_demo_profile_index(i + 1, len(rows))].get(column))
    return v0 + (hours - i) * (v1 - v0)


def _demo_profile_sensor(config, sensor_key):
    "True, wenn der Ist-Verlauf/Live-Wert von sensor_key aus dem Demo-Profil kommt: Addon im Demo-Modus UND die Section nutzt das Demo-Geraet."
    return sensor_key in DEMO_PROFILE_SENSOR_COLUMNS and is_demo_mode() and is_demo_sensor(config, sensor_key)


def _demo_hourly_actual(sensor_key, midnight_local, current_hour_local):
    "Pendant zu _hourly_state_actual fuer ein Demo-Geraet: {Stunde (lokal): Profilwert zu Stundenbeginn} von 0 Uhr bis zur laufenden Stunde."
    column, scale = DEMO_PROFILE_SENSOR_COLUMNS[sensor_key]
    rows = _demo_profile_rows()
    result = {}
    hour = midnight_local
    while hour <= current_hour_local:
        value = _demo_profile_value(column, hour, rows)
        if value is not None:
            result[hour] = round(value * scale, 3)
        hour += timedelta(hours=1)
    return result


def _demo_fine_points(sensor_key):
    "Pendant zu _state_fine_points fuer ein Demo-Geraet: [[Schritt-Beginn (ISO, UTC), Wert]] in FINE_ACTUAL_BIN_MINUTES-Schritten von 0 Uhr bis jetzt."
    column, scale = DEMO_PROFILE_SENSOR_COLUMNS[sensor_key]
    rows = _demo_profile_rows()
    now = datetime.now(timezone.utc)
    cursor = _demo_midnight_local().astimezone(timezone.utc)
    points = []
    while cursor < now:
        value = _demo_profile_value(column, cursor, rows)
        if value is not None:
            points.append([cursor.isoformat(), round(value * scale, 3)])
        cursor += timedelta(minutes=FINE_ACTUAL_BIN_MINUTES)
    return points


def _demo_live_state(sensor_key):
    "(state, unit) des Demo-Geraets JETZT aus dem Profil - passend zum Ist-Verlauf im Chart. (None, None) ohne Profil."
    column, scale = DEMO_PROFILE_SENSOR_COLUMNS[sensor_key]
    value = _demo_profile_value(column, datetime.now(timezone.utc))
    if value is None:
        return None, None
    return f"{value * scale:.1f}", ("°C" if column == "T_HW" else "%")


def _shift_demo_run(input_csv, output_csv, hour_offset):
    """Verschiebt den statischen Demo-Lauf so, dass Zeile 0 die Profilstunde hour_offset (Stunden seit 0 Uhr heute,
    = laufende Stunde) ist - gleiche Laenge wie der Originallauf, ueber das Datensatzende hinaus wiederholt sich Tag 2.
    Die Startzustands-Spalten im input_csv (DEMO_INPUT_INITIAL_STATE_COLUMNS) bekommen den Profilwert der Startstunde."""
    out_reader = csv.DictReader(io.StringIO(output_csv))
    out_rows = list(out_reader)
    in_reader = csv.DictReader(io.StringIO(input_csv), delimiter=";")
    in_rows = list(in_reader)
    if not out_rows or not in_rows:
        return input_csv, output_csv
    indices = [_demo_profile_index(hour_offset + k, len(out_rows)) for k in range(len(out_rows))]
    new_out = [out_rows[i] for i in indices]
    start_row = new_out[0]
    new_in = []
    for k in range(len(in_rows)):
        row = dict(in_rows[min(_demo_profile_index(hour_offset + k, len(out_rows)), len(in_rows) - 1)])
        for in_col, out_col in DEMO_INPUT_INITIAL_STATE_COLUMNS.items():
            if in_col in row and start_row.get(out_col) not in (None, ""):
                row[in_col] = start_row[out_col]
        new_in.append(row)
    in_buf = io.StringIO()
    in_writer = csv.DictWriter(in_buf, fieldnames=list(in_reader.fieldnames), delimiter=";", lineterminator="\n")
    in_writer.writeheader()
    in_writer.writerows(new_in)
    out_buf = io.StringIO()
    out_writer = csv.DictWriter(out_buf, fieldnames=list(out_reader.fieldnames), lineterminator="\n")
    out_writer.writeheader()
    out_writer.writerows(new_out)
    return in_buf.getvalue(), out_buf.getvalue()


def _backfill_demo_stitched_forecast():
    """Demo-Modus: schreibt die zusammengesetzte Prognose (STITCHED_FORECAST_PATH) fuer alle Stunden von 0 Uhr bis
    zur laufenden Stunde aus dem Demo-Profil - dadurch hat die Prognose-Linie auch fuer Stunden, in denen das Addon
    nicht lief, einen Wert (keine Luecke), und alte, noch "ab jetzt" verankerte Demo-Werte werden ersetzt. Die
    Stunden danach schreibt ohnehin _record_stitched_forecast_run aus dem gecachten (verschobenen) Demo-Lauf."""
    rows = _demo_profile_rows()
    if not rows:
        return
    midnight_local = _demo_midnight_local()
    current_hour_local = _hour_floor(_local_now())
    with _stitched_forecast_lock:
        data = _read_stitched_forecast()
        hours = data["hours"]
        hour = midnight_local
        while hour <= current_hour_local:
            row = rows[_demo_profile_index(_demo_hours_since_midnight(hour), len(rows))]
            hours[hour.astimezone(timezone.utc).isoformat()] = {
                c: (_safe_float(row.get(c)) if row.get(c) not in (None, "") else None) for c in STITCHED_FORECAST_COLUMNS}
            hour += timedelta(hours=1)
        _write_stitched_forecast(data.get("latestRunMs"), hours)


def _load_demo_dashboard_data():
    """Demo-Pendant zu einer echten shyft-power-Antwort (input_csv/output_csv/creation_date) - aus
    zwei statischen CSV-Dateien (DEMO_INPUT_CSV_PATH/DEMO_OUTPUT_CSV_PATH), damit Dashboard-Charts
    auch im Demo-Modus etwas zeigen. creation_date ist die aktuelle volle Stunde, der Lauf wird dazu
    passend verschoben (siehe Demo-Profil oben: fest ab 0 Uhr heute verankert). Temperatur/PV/Strompreis
    werden zusaetzlich live ueberlagert (siehe _overlay_live_demo_series). None, wenn die Demo-Dateien
    (noch) nicht vorhanden sind."""
    try:
        input_csv = _read_demo_csv(DEMO_INPUT_CSV_PATH)
        output_csv = _read_demo_csv(DEMO_OUTPUT_CSV_PATH)
    except FileNotFoundError:
        return None
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    input_csv, output_csv = _shift_demo_run(input_csv, output_csv, _demo_hours_since_midnight(now_hour))
    # Ohne (aktuellen) Wetter-Cache erst einmal live holen, damit schon der erste Demo-Render zur
    # Jahreszeit passt - best effort, blockiert den Sync nicht bei Netzproblemen.
    try:
        age = pv_forecast.weather_cache_age_hours()
        if age is None or age > 6:
            fetch_weather_forecast()
    except Exception as e:
        print("[Shyft] Demo-Charts: Wetter-Abruf fehlgeschlagen:", repr(e))
    input_csv = _overlay_live_demo_series(input_csv, now_hour)
    return {"input_csv": input_csv, "output_csv": output_csv, "creation_date": int(now_hour.timestamp() * 1000)}


def _record_energy_archive_plan_contribution(input_csv, output_csv, creation_date_ms, base):
    """Uebernimmt Zeile 0 von input_csv/output_csv (die GERADE LAUFENDE Stunde) in
    energy_archive.record_plan_contribution - siehe dortige Modul-Docstring fuer die zeitanteilige
    Mittelung ueber mehrere Optimierungslaeufe je Stunde (Nutzer-Vorgabe). No-op im Demo-Modus
    (dessen Zahlen sind synthetisch, wuerden das Archiv verfaelschen) oder ohne input_csv/output_csv."""
    if is_demo_mode() or not input_csv or not output_csv:
        return
    try:
        input_rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
        output_rows = list(csv.DictReader(io.StringIO(output_csv)))
        if not output_rows:
            return
        input_row0 = input_rows[0] if input_rows else {}
        output_row0 = output_rows[0]
        hour_start = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
        planned_usage = _safe_float(output_row0.get("X_sum"))  # ohne Batterieladung: vergleichbar mit dem Ist-Verbrauch des Haushalts
        planned_cost = _safe_float(output_row0.get("profits_net_opt"))
        base_usage_list = (base or {}).get("PowerUsageBaseList") or []
        base_cost_list = (base or {}).get("netProfitBaseList") or []
        base_usage = base_usage_list[0] if base_usage_list else None
        base_cost = base_cost_list[0] if base_cost_list else None
        price_buy = _safe_float(input_row0.get("p_buy"), None)
        price_sell = _safe_float(input_row0.get("p_sell"), None)
        energy_archive.record_plan_contribution(
            energy_archive.hour_key(hour_start), planned_usage, planned_cost, base_usage, base_cost, price_buy, price_sell)
    except Exception as e:
        print("[Shyft] Energie-Archiv: Plan-Beitrag konnte nicht aufgezeichnet werden:", repr(e))


def _history_kw_series(config, sensor_key, start, end):
    """Historie eines kW-Sensorfelds als [(Zeit, kW|None)] (None = "unknown"/"unavailable"), Werte in kW umgerechnet. Stehen im Feld
    mehrere Sensoren (Haushalt/Netz/Batterie, siehe power_sensors), sind die Historien vorzeichenrichtig zu EINER zusammengefuehrt.
    None ohne zugeordneten Sensor, Ausnahme bei Ladefehler."""
    return power_sensors.history_kw(
        config, sensor_key, start, end,
        load_history=homeassistant_adapter.load_entity_history_raw,
        load_state=homeassistant_adapter.load_entity_state,
        to_kw=lambda state, unit: convert_to_expected_unit(sensor_key, state, unit)[0])


def _sensor_history_kwh(sensor_key, start, end, config=None):
    """Positive/negative Anteile (kWh) eines kW-Sensors im Intervall [start, end) aus dessen
    HA-Historie (sensorMappings-Eintrag sensor_key). Treppenfunktions-Integration statt
    linearer Trapez-Naeherung - ein HA-Sensorzustand gilt konstant bis zum naechsten Ereignis (siehe
    load_entity_history_raw), das entspricht der tatsaechlichen Sensor-Semantik besser als eine
    Interpolation zwischen Messpunkten. Positive Leistung = Bezug, negative = Einspeisung (wie
    GR_sum im Optimierer). (None, None) ohne zugeordneten Sensor oder ohne Historie."""
    config = config or _read_current_config()
    try:
        raw = _history_kw_series(config, sensor_key, start, end)
    except Exception as e:
        print(f"[Shyft] Energie-Archiv: Historie von '{sensor_key}' konnte nicht geladen werden:", repr(e))
        return None, None
    if not raw:
        return None, None
    import_kwh = export_kwh = 0.0
    for i, (last_changed, kw) in enumerate(raw):
        if kw is None:
            continue  # "unknown"/"unavailable" etc.
        segment_start = max(last_changed, start)
        segment_end = min(raw[i + 1][0] if i + 1 < len(raw) else end, end)
        hours = max(0.0, (segment_end - segment_start).total_seconds()) / 3600.0
        if hours <= 0:
            continue
        if kw >= 0:
            import_kwh += kw * hours
        else:
            export_kwh += -kw * hours
    return import_kwh, export_kwh


def _sensor_history_slots_kwh(sensor_key, start, end, slot_minutes=15, config=None):
    """Wie _sensor_history_kwh, aber aufgeteilt in aufeinanderfolgende Zeitfenster von slot_minutes Minuten ab start: Liste von (Bezug_kWh, Einspeisung_kWh)
    je Fenster (mit EINEM Historie-Abruf). Grundlage der viertelstundengenauen Ist-Kosten (dynamische Tarife werden viertelstuendlich abgerechnet).
    None ohne zugeordneten Sensor oder ohne Historie."""
    config = config or _read_current_config()
    try:
        raw = _history_kw_series(config, sensor_key, start, end)
    except Exception as e:
        print(f"[Shyft] Energie-Archiv: Historie von '{sensor_key}' konnte nicht geladen werden:", repr(e))
        return None
    if not raw:
        return None
    slot = timedelta(minutes=slot_minutes)
    count = int(round((end - start) / slot))
    slots = [[0.0, 0.0] for _ in range(count)]
    for i, (last_changed, kw) in enumerate(raw):
        if kw is None:
            continue  # "unknown"/"unavailable" etc.
        seg_start = max(last_changed, start)
        seg_end = min(raw[i + 1][0] if i + 1 < len(raw) else end, end)
        for k in range(count):
            slot_start, slot_end = start + k * slot, start + (k + 1) * slot
            overlap = (min(seg_end, slot_end) - max(seg_start, slot_start)).total_seconds()
            if overlap <= 0:
                continue
            if kw >= 0:
                slots[k][0] += kw * overlap / 3600.0
            else:
                slots[k][1] += -kw * overlap / 3600.0
    return [tuple(x) for x in slots]


def _grid_import_export_slots_kwh(start, end, config=None):
    "Netzbezug/-einspeisung je Viertelstunde im Intervall [start, end) aus dem Netz-Sensor, siehe _sensor_history_slots_kwh; None ohne Sensor/Historie."
    return _sensor_history_slots_kwh("photovoltaic_powerflow_grid", start, end, 15, config)


def _grid_import_export_kwh(start, end, config=None):
    "Netzbezug/-einspeisung (kWh) im Intervall [start, end) aus dem Netz-Sensor (photovoltaic_powerflow_grid), siehe _sensor_history_kwh - Grundlage der KOSTEN im Energie-Archiv."
    return _sensor_history_kwh("photovoltaic_powerflow_grid", start, end, config)


def _household_usage_kwh(start, end, config=None):
    "Ist-Verbrauch des Haushalts (kWh) im Intervall [start, end) aus dem Sensor 'Haushalt: Aktuelle Leistung' (photovoltaic_powerflow_load) - vergleichbar mit geplant/Basisfall im Analyse-Tab. None ohne zugeordneten Sensor oder ohne Historie."
    usage_kwh, _ = _sensor_history_kwh("photovoltaic_powerflow_load", start, end, config)
    return usage_kwh


USAGE_FINE_BIN_MINUTES = 5
USAGE_FINE_CACHE_SECONDS = 60
_usage_fine_cache = {}


def _household_usage_fine_points(config=None, sensor_key="photovoltaic_powerflow_load", import_only=False):
    """Ist-Verbrauch des Haushalts von heute 0 Uhr (lokal) bis jetzt in USAGE_FINE_BIN_MINUTES-Minuten-
    Schritten, aus der HA-Historie des Sensors 'Haushalt: Aktuelle Leistung' (photovoltaic_powerflow_load).
    Je Schritt der zeitgewichtete Mittelwert der Leistung (Treppenfunktion wie in _sensor_history_kwh) -
    in kW, was zugleich "kWh pro Stunde" ist und damit auf derselben Achse liegt wie die stuendlichen
    kWh-Werte der Verbrauchs-Charts. sensor_key/import_only: mit 'photovoltaic_powerflow_grid' und import_only=True
    der NETZBEZUG (nur positive Leistung, Einspeisung zaehlt als 0); ohne import_only (grid) der Netzsaldo mit Vorzeichen. Liste von [Schritt-Beginn (ISO, UTC), kW]; leer ohne Sensor/Historie.
    Kurz zwischengespeichert, da der Dashboard-Refresh alle 30 s fragt."""
    now = datetime.now(timezone.utc)
    midnight_utc = _hour_floor(_local_now().replace(hour=0)).astimezone(timezone.utc)
    key = (midnight_utc.isoformat(), sensor_key, import_only)
    cached = _usage_fine_cache.get(key)
    if cached and time.time() - cached[0] < USAGE_FINE_CACHE_SECONDS:
        return cached[1]
    points = []
    try:
        raw = _history_raw_converted_kw(sensor_key, midnight_utc, now, config or _read_current_config())
    except Exception as e:
        print("[Shyft] Ist-Verbrauch (feine Auflösung) konnte nicht geladen werden:", repr(e))
        raw = None
    if raw:
        parsed = []
        for t, state in raw:
            try:
                parsed.append((t, max(0.0, float(state)) if import_only else float(state)))
            except (TypeError, ValueError):
                continue  # "unknown"/"unavailable"
        bin_delta = timedelta(minutes=USAGE_FINE_BIN_MINUTES)
        bin_start = midnight_utc
        idx = 0
        while bin_start < now and parsed:
            bin_end = min(bin_start + bin_delta, now)
            # Zustand, der zu Beginn des Schritts galt: letztes Ereignis <= bin_start
            while idx + 1 < len(parsed) and parsed[idx + 1][0] <= bin_start:
                idx += 1
            weighted = covered = 0.0
            j = idx
            while j < len(parsed) and parsed[j][0] < bin_end:
                seg_start = max(parsed[j][0], bin_start)
                seg_end = min(parsed[j + 1][0] if j + 1 < len(parsed) else bin_end, bin_end)
                seconds = (seg_end - seg_start).total_seconds()
                if seconds > 0:
                    weighted += parsed[j][1] * seconds
                    covered += seconds
                j += 1
            if covered > 0:
                points.append([bin_start.isoformat(), round(weighted / covered, 3)])
            bin_start += bin_delta
    for old_key in [k for k in _usage_fine_cache if k[0] != key[0]]:
        del _usage_fine_cache[old_key]  # Eintraege von gestern verwerfen
    _usage_fine_cache[key] = (time.time(), points)
    return points


@app.route("/dashboard/usage-fine", methods=["GET"])
def readUsageFine():
    "Ist-Stromverbrauch heute in 5-Minuten-Schritten (kW), siehe _household_usage_fine_points - fuer 'Dein Stromverbrauch'. Mit ?source=grid stattdessen der NETZSALDO mit Vorzeichen (Bezug positiv, Einspeisung negativ - Netz-Linie im Strompreis-Chart)."
    sensor_key = "photovoltaic_powerflow_grid" if request.args.get("source") == "grid" else "photovoltaic_powerflow_load"
    # Demomodus: ohne gespeicherten Schluessel gibt es keine Optimierung, aber der Wechselrichter-Sensor kann ein ECHTER sein - dann
    # liefert seine HA-Historie echte Ist-Werte. Nur wenn das Feld selbst auf dem Demo-Geraet steht (keine Historie), bleibt die Liste leer.
    if is_demo_mode() and is_demo_sensor(_read_current_config(), sensor_key):
        return jsonify({"status": "success", "binMinutes": USAGE_FINE_BIN_MINUTES, "points": []})
    if sensor_key == "photovoltaic_powerflow_grid":
        points = _household_usage_fine_points(sensor_key=sensor_key)  # Netzsaldo mit Vorzeichen: Bezug positiv, Einspeisung negativ
    else:
        points = _household_usage_fine_points()
    return jsonify({"status": "success", "binMinutes": USAGE_FINE_BIN_MINUTES, "points": points})


HOUSEHOLD_USAGE_BACKFILL_DAYS = 9 # etwa so weit reicht die HA-Historie (Recorder-Standard 10 Tage)
HOUSEHOLD_USAGE_BACKFILL_BATCH = 72


def backfill_household_usage_periodically():
    """Rechnet den Ist-Verbrauch bereits archivierter Stunden (frueher Netto-Netzbezug, siehe
    energy_archive.hours_needing_usage_backfill) nachtraeglich aus dem Haushalt-Sensor neu - je Lauf
    hoechstens HOUSEHOLD_USAGE_BACKFILL_BATCH Stunden, neueste zuerst, bis nichts mehr uebrig ist."""
    if is_demo_mode():
        return
    try:
        since = datetime.now(timezone.utc) - timedelta(days=HOUSEHOLD_USAGE_BACKFILL_DAYS)
        config = _read_current_config()
        for key in energy_archive.hours_needing_usage_backfill(energy_archive.hour_key(since), HOUSEHOLD_USAGE_BACKFILL_BATCH):
            hour_start = datetime.strptime(key, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
            usage = _household_usage_kwh(hour_start, hour_start + timedelta(hours=1), config)
            if usage is not None:
                energy_archive.set_actual_usage(key, usage)
    except Exception as e:
        print("[Shyft] Energie-Archiv: Nachberechnung des Ist-Verbrauchs fehlgeschlagen:", repr(e))


def _history_raw_converted_kw(sensor_key, start, end, config):
    "Rohe HA-Historie (last_changed, state) eines kW-Sensors (sensorMappings-Eintrag sensor_key), Werte bereits in kW umgerechnet. None ohne zugeordneten Sensor, Ausnahme bei Ladefehler."
    return _history_kw_series(config, sensor_key, start, end)


def update_base_load_periodically():
    """Cron-Job (stündlich): wertet die seit dem letzten Lauf abgeschlossenen Stunden aus der
    Haushalts-Sensor-Historie aus (siehe base_load.py) - nur Stunden ohne laufende Wallbox, Wärmepumpe
    oder 'Sonstiger Verbraucher' zählen als Grundlast-Messung. Nicht zugeordnete Geräte gelten als aus."""
    if is_demo_mode():
        return
    try:
        now = datetime.now(timezone.utc)
        config = _read_current_config()
        start = base_load.first_hour(now)
        end = now.replace(minute=0, second=0, microsecond=0)
        if start >= end:
            return
        load_raw = _history_raw_converted_kw("photovoltaic_powerflow_load", start, end, config)
        if not load_raw:
            return  # Haushalts-Sensor fehlt/leer - nichts zu messen, nächster Lauf versucht es erneut
        power_raws = []
        for key in ("wallbox_current_charging_power", "heatpump_current_power_elect"):
            raw = _history_raw_converted_kw(key, start, end, config)
            if raw is not None:
                power_raws.append(raw)
        switch_raws = [homeassistant_adapter.load_entity_history_raw(entity_id, start, end)
                       for entity_id in _sonstiger_verbraucher_entity_ids(config)]
        stored = base_load.update_from_history(now, get_ha_timezone(), load_raw, power_raws, switch_raws)
        print(f"[Shyft] Grundlast: {stored} gültige Stunde(n) aus {start.isoformat()} .. {end.isoformat()} übernommen.")
    except Exception as e:
        print("[Shyft] Grundlast: Auswertung der Historie fehlgeschlagen:", repr(e))


def compute_base_load_array(base_utc, hours):
    "Stündliche Grundlast (kWh je Stunde) ab base_utc für die 'hours' Stunden, siehe base_load.hourly_kwh_array - Werktag/Wochenende-Mittelwert, ersatzweise Gesamtmittelwert bzw. 0,5 kW."
    return base_load.hourly_kwh_array(base_utc, hours, get_ha_timezone())


def finalize_completed_hour_periodically():
    "Cron-Job (siehe Scheduler, wenige Minuten nach jedem Stundenwechsel): schliesst die GERADE ABGELAUFENE Stunde im Energie-Archiv ab - Ist-Verbrauch/-Einspeisung aus der Grid-Sensor-Historie (siehe _grid_import_export_kwh), verrechnet mit dem zuletzt bekannten Strompreis dieser Stunde (siehe energy_archive.finalize_hour)."
    if is_demo_mode():
        return
    hour_end = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    hour_start = hour_end - timedelta(hours=1)
    try:
        import_kwh, export_kwh = _grid_import_export_kwh(hour_start, hour_end)
        usage_kwh = _household_usage_kwh(hour_start, hour_end)
        price_buy, price_sell = _effective_hour_prices(_read_current_config(), hour_start, _grid_import_export_slots_kwh(hour_start, hour_end))
        energy_archive.finalize_hour(energy_archive.hour_key(hour_start), hour_end, import_kwh, export_kwh, usage_kwh, price_buy, price_sell)
    except Exception as e:
        print("[Shyft] Energie-Archiv: Stundenabschluss fehlgeschlagen:", repr(e))
    backfill_missing_actual_hours(force=True)
    try:
        record_pv_forecast_accuracy()
    except Exception as e:
        print("[Shyft] PV-Prognose-Aufzeichnung fehlgeschlagen:", repr(e))


# Ist-Kosten nachholen: der Stundenabschluss (finalize_completed_hour_periodically) laeuft nur um :03 fuer die GERADE abgelaufene Stunde und
# braucht einen aufgezeichneten Optimierungslauf dieser Stunde - nach einem Neustart/Ausfall blieb die Stunde sonst fuer immer leer und die
# Ist-Linie im Kosten-Chart hatte Luecken. Ist-Kosten sind aber nur historischer Preis x historischer Verbrauch (Netz-Sensor) und lassen sich
# jederzeit nachrechnen: fehlende Stunden der letzten ACTUAL_COST_BACKFILL_HOURS werden hier nachgetragen (siehe backfill_missing_actual_hours).
ACTUAL_COST_BACKFILL_HOURS = 72
ACTUAL_COST_BACKFILL_MIN_INTERVAL_SECONDS = 600
_actual_cost_backfill_lock = threading.Lock()
_actual_cost_backfill_last_run = 0.0


def _historic_quarter_prices(config, hour_start):
    """(Einkaufspreise, Einspeisepreise) in EUR/kWh je Viertelstunde (je 4 Werte) fuer eine bereits vergangene Stunde, ohne den damaligen Optimierungslauf: dynamische
    Tarife aus der Boersenpreis-Historie (plus heutigem Tarif-Aufschlag, siehe spot_history_buy_prices), sonst aus der Tarif-Konfiguration. (None, None),
    wenn der Einkaufspreis nicht ermittelbar ist."""
    buy = None
    adder = _dynamic_tariff_adder(config)
    if adder is not None:
        spot, _ = _load_spot_history()
        start_ms = int(hour_start.timestamp() * 1000)
        raws = [spot.get(start_ms + k * QUARTER_MS) for k in range(4)]
        if None not in raws:
            buy = [raw + adder(hour_start + timedelta(minutes=15 * k)) for k, raw in enumerate(raws)]
    if buy is None:
        try:
            buy = compute_price_buy_quarters(config, hour_start, 1)
        except Exception as e:
            print("[Shyft] Ist-Kosten: Einkaufspreis nicht ermittelbar:", repr(e))
    if buy is None:
        return None, None
    try:
        sell = _price_sell_quarters(config, hour_start, 1) or [0.0] * 4
    except Exception:
        sell = [0.0] * 4
    return buy, sell


def _historic_prices_for_hour(config, hour_start):
    "(Einkaufspreis, Einspeisepreis) in EUR/kWh fuer eine vergangene Stunde als Durchschnitt der Viertelstundenpreise (siehe _historic_quarter_prices); (None, None), wenn nicht ermittelbar."
    buy, sell = _historic_quarter_prices(config, hour_start)
    if buy is None:
        return None, None
    return sum(buy) / 4.0, sum(sell) / 4.0


def _quarter_weighted_price(prices, flows):
    """Mit der jeweiligen Energie gewichteter Durchschnittspreis einer Stunde: prices = 4 Viertelstundenpreise, flows = 4 kWh-Werte (Bezug bzw. Einspeisung).
    Ohne Energie (alles 0) der einfache Durchschnitt - der Wert ist dann ohne Wirkung auf die Kosten. Damit rechnet das Archiv (Kosten = kWh * Preis je Stunde)
    exakt wie eine viertelstuendliche Abrechnung."""
    total = sum(flows)
    if total <= 1e-9:
        return sum(prices) / len(prices)
    return sum(p * f for p, f in zip(prices, flows)) / total


def _effective_hour_prices(config, hour_start, grid_slots):
    """(Einkaufspreis, Einspeisepreis) einer abgelaufenen Stunde fuer die Ist-Kosten im Archiv: Preise je Viertelstunde, gewichtet mit dem in dieser
    Viertelstunde tatsaechlich bezogenen bzw. eingespeisten Strom (grid_slots aus _grid_import_export_slots_kwh). (None, None) ohne Preise oder ohne
    Viertelstunden-Messwerte - der Aufrufer rechnet dann wie bisher mit dem Stundenpreis."""
    if not grid_slots or len(grid_slots) != 4:
        return None, None
    buy, sell = _historic_quarter_prices(config, hour_start)
    if buy is None:
        return None, None
    return (_quarter_weighted_price(buy, [s[0] for s in grid_slots]),
            _quarter_weighted_price(sell, [s[1] for s in grid_slots]))


def backfill_missing_actual_hours(force=False):
    """Trägt fuer alle abgelaufenen Stunden der letzten ACTUAL_COST_BACKFILL_HOURS, die im Energie-Archiv fehlen, Ist-Verbrauch und Ist-Kosten nach
    (Netz-/Haushalts-Sensor-Historie x Preis der Stunde). Gibt es zur Stunde noch einen offenen Plan-Eintrag, wird er regulaer abgeschlossen
    (mit geplant/Basisfall), sonst nur die Ist-Werte archiviert. Stunden ohne Netz-Sensor/-Historie oder ohne ermittelbaren Preis bleiben leer.
    Hoechstens alle ACTUAL_COST_BACKFILL_MIN_INTERVAL_SECONDS (die HA-Historie-Abfragen sind nicht billig) - force=True ueberspringt das.
    Gibt die Zahl nachgetragener Stunden zurueck."""
    global _actual_cost_backfill_last_run
    if is_demo_mode():
        return 0
    if not _actual_cost_backfill_lock.acquire(blocking=False):
        return 0
    try:
        if not force and time.time() - _actual_cost_backfill_last_run < ACTUAL_COST_BACKFILL_MIN_INTERVAL_SECONDS:
            return 0
        _actual_cost_backfill_last_run = time.time()
        now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        first_hour = now_hour - timedelta(hours=ACTUAL_COST_BACKFILL_HOURS)
        existing = energy_archive.existing_hour_keys(energy_archive.hour_key(first_hour), energy_archive.hour_key(now_hour))
        config = _read_current_config()
        written = 0
        # neueste zuerst: die sichtbare heutige Linie wird zuerst gefuellt
        for i in range(1, ACTUAL_COST_BACKFILL_HOURS + 1):
            hour_start = now_hour - timedelta(hours=i)
            key = energy_archive.hour_key(hour_start)
            if key in existing:
                continue
            hour_end = hour_start + timedelta(hours=1)
            import_kwh, export_kwh = _grid_import_export_kwh(hour_start, hour_end, config)
            if import_kwh is None and export_kwh is None:
                continue  # keine Netz-Sensor-Historie - nichts zu berechnen
            usage_kwh = _household_usage_kwh(hour_start, hour_end, config)
            eff_buy, eff_sell = _effective_hour_prices(config, hour_start, _grid_import_export_slots_kwh(hour_start, hour_end, config))
            if energy_archive.finalize_hour(key, hour_end, import_kwh, export_kwh, usage_kwh, eff_buy, eff_sell):
                written += 1
                continue
            price_buy, price_sell = (eff_buy, eff_sell) if eff_buy is not None else _historic_prices_for_hour(config, hour_start)
            if price_buy is None:
                continue
            if energy_archive.record_actual_only_hour(key, import_kwh, export_kwh, usage_kwh, price_buy, price_sell):
                written += 1
        if written:
            print(f"[Shyft] Energie-Archiv: {written} fehlende Stunde(n) mit Ist-Verbrauch/-Kosten nachgetragen.")
        return written
    except Exception as e:
        print("[Shyft] Energie-Archiv: Nachtragen fehlender Ist-Stunden fehlgeschlagen:", repr(e))
        return 0
    finally:
        _actual_cost_backfill_lock.release()


# PV-Prognose vs. Ist (Analyse-Tab): der stuendliche Job holt die letzten PV_ACCURACY_LOOKBACK_HOURS nach (deckt Neustarts
# und verpasste Laeufe ab), einmal nach dem Start werden PV_ACCURACY_BACKFILL_DAYS Tage aus dem PV-Sync-Protokoll nachgetragen.
PV_ACCURACY_LOOKBACK_HOURS = 48
PV_ACCURACY_BACKFILL_DAYS = 10


def _pv_forecast_by_hour_key():
    """hour_key (UTC, siehe energy_archive.hour_key) -> (Prognose in kW, Quelle) fuer jede Stunde, fuer die eine Prognose
    bekannt ist - jeweils die LETZTE vor bzw. waehrend der Stunde (wie im Tages-Snapshot, siehe
    _maybe_freeze_pv_forecast_snapshot). Quelle 1: PV-Sync-Protokoll (pv_forecast.PV_SYNC_LOG_PATH, die gesendeten Listen
    der letzten Syncs, reicht einige Tage zurueck); Quelle 2 und vorrangig: der Tages-Snapshot - unabhaengig von seinem
    Datum, damit auch die letzte Stunde des Vortags nach Mitternacht (Snapshot noch nicht gewechselt) noch gefunden wird."""
    result = {}
    for entry in pv_forecast.read_jsonl(pv_forecast.PV_SYNC_LOG_PATH):  # aelteste zuerst - spaetere ueberschreiben
        start_ms, sent = entry.get("start_ms"), entry.get("sent_at")
        if start_ms is None or not sent:
            continue
        try:
            sent_hour = _hour_floor(datetime.fromisoformat(sent).astimezone(timezone.utc))
        except ValueError:
            continue
        start = _hour_floor(datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc))
        for i, value in enumerate(entry.get("pv") or []):
            hour = start + timedelta(hours=i)
            if hour >= sent_hour and value is not None:
                result[energy_archive.hour_key(hour)] = (float(value), "sync_log")
    snapshot = _read_pv_forecast_snapshot() or {}
    for label, value in zip(snapshot.get("labels", []), snapshot.get("pv_generation", [])):
        if value is None:
            continue
        try:
            result[energy_archive.hour_key(datetime.fromisoformat(label))] = (float(value), "snapshot")
        except (ValueError, TypeError):
            continue
    return result


def record_pv_forecast_accuracy(lookback_hours=PV_ACCURACY_LOOKBACK_HOURS):
    """Speichert fuer jede abgeschlossene Stunde der letzten lookback_hours, die noch fehlt, Prognose und Ist der PV-Erzeugung
    (energy_archive.record_pv_hour). Ist = Mittel der zeitgewichteten 20-Minuten-Werte des PV-Sensors in dieser Stunde, wie im
    Dashboard-Chart (siehe readPvForecastVsActual); eine Stunde ohne Messwerte nach dem ersten Messwert im Zeitraum zaehlt
    als 0 (schlafender Wechselrichter meldet nachts nichts). Stunden ohne bekannte Prognose oder vor dem ersten Messwert
    (z.B. aelter als die Home-Assistant-Historie) werden nicht gespeichert. Gibt die Zahl gespeicherter Stunden zurueck."""
    if is_demo_mode():
        return 0
    entity_id = _read_current_config().get("sensorMappings", {}).get("photovoltaic_powerflow_pv", "")
    if not entity_id:
        return 0
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = now_hour - timedelta(hours=lookback_hours)
    done = energy_archive.pv_hours_recorded(energy_archive.hour_key(start))
    forecasts = _pv_forecast_by_hour_key()
    todo = [h for h in (start + timedelta(hours=i) for i in range(lookback_hours))
            if energy_archive.hour_key(h) not in done and energy_archive.hour_key(h) in forecasts]
    if not todo:
        return 0
    sums, counts, first_hour = {}, {}, None
    for event in homeassistant_adapter.load_power_history(entity_id, todo[0], now_hour):
        try:
            value = float(event.state)
        except (ValueError, TypeError):
            continue
        hour = _hour_floor(event.last_changed.astimezone(timezone.utc))
        sums[hour] = sums.get(hour, 0.0) + value
        counts[hour] = counts.get(hour, 0) + 1
        first_hour = hour if first_hour is None or hour < first_hour else first_hour
    if first_hour is None:
        return 0
    recorded = 0
    for hour in todo:
        if hour < first_hour or hour >= now_hour:
            continue
        actual = sums[hour] / counts[hour] if hour in counts else 0.0
        forecast, source = forecasts[energy_archive.hour_key(hour)]
        energy_archive.record_pv_hour(energy_archive.hour_key(hour), round(forecast, 4), round(max(0.0, actual), 4), source)
        recorded += 1
    return recorded


def backfill_pv_forecast_accuracy():
    "Einmalig kurz nach dem Start: die letzten PV_ACCURACY_BACKFILL_DAYS Tage nachtragen, soweit Prognose (Sync-Protokoll) und Ist (HA-Historie) noch vorliegen."
    try:
        recorded = record_pv_forecast_accuracy(PV_ACCURACY_BACKFILL_DAYS * 24)
        if recorded:
            print(f"[Shyft] PV-Prognose vs. Ist: {recorded} Stunden nachgetragen.")
    except Exception as e:
        print("[Shyft] PV-Prognose vs. Ist: Nachtragen fehlgeschlagen:", repr(e))


BASE_CASE_RUNNING_STATE_PATH = "/data/base_case_running_state.json"


def _round_down_to_hour_ms(creation_date_ms):
    return int(datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0).timestamp() * 1000)


def _read_base_case_state_overrides(creation_date_ms):
    """Liefert die zuletzt fortgeschriebene Basisfall-Zustands-Trajektorie (siehe
    base_case.compute_base_case/state_overrides) als Override fuer den Lauf mit creation_date_ms -
    aber NUR, wenn sie luecklos an die unmittelbar VORHERGEHENDE Stunde anschliesst. Bei einer
    Luecke (Neustart, uebersprungener Sync, erste Berechnung ueberhaupt) bewusst KEIN Override -
    der Aufrufer faellt dann auf input_csv zurueck (Nutzer-Vorgabe: 'Fallback bei Initialisierung
    oder Ausfall der Kette'), statt eine veraltete Trajektorie stillschweigend fortzuschreiben."""
    try:
        with open(BASE_CASE_RUNNING_STATE_PATH, "r") as f:
            stored = json.load(f)
        if stored.get("hour_start_ms") != _round_down_to_hour_ms(creation_date_ms) - 3600000:
            return None
        return stored.get("nextState")
    except Exception:
        return None


def _write_base_case_state(creation_date_ms, next_state):
    if not next_state:
        return
    try:
        with open(BASE_CASE_RUNNING_STATE_PATH, "w") as f:
            json.dump({"hour_start_ms": _round_down_to_hour_ms(creation_date_ms), "nextState": next_state}, f)
    except Exception as e:
        print("[Shyft] Basisfall-Zustand konnte nicht gespeichert werden:", repr(e))


def _write_dashboard_cache(input_csv, output_csv, creation_date_ms, optimizer_run_id=None):
    "Shared cache-write (DASHBOARD_CACHE_PATH) - used by sync_dashboard_chart_data's hourly refresh and by _check_optimizer_result's post-/trigger wait, so both end up feeding the Dashboard-tab charts the same way. Also the single choke point that triggers the addon-side action recomputation (see recompute_actions_from_optimizer_run) whenever a fresh optimizer run arrives."
    payload = {"input_csv": input_csv, "output_csv": output_csv, "creation_date": creation_date_ms, "optimizer_run_id": optimizer_run_id}
    # Base Case ("was ohne Shyft-Optimierung passiert waere") aus demselben input_csv - Grundlage
    # fuer die spaetere Ersparnis-Berechnung je Aktion (siehe base_case.compute_base_case).
    # state_overrides fuehrt die EIGENE Basisfall-Trajektorie fort (Auto-SOC, Raumtemperatur,
    # Warmwasser-Tank, Batterie) statt jede Stunde vom echten/optimierten Zustand zu "erben" -
    # siehe base_case.compute_base_case-Docstring fuer die Begruendung (Nutzer-Beobachtung).
    state_overrides = _read_base_case_state_overrides(creation_date_ms) if input_csv else None
    ev_comfort_soc = ev_tiers.EV_CHARGE_RULES[ev_tiers.charge_rule(_read_current_config())][1]
    base = base_case.compute_base_case(input_csv, state_overrides, _opt_ev_end_kwh(input_csv, output_csv), ev_comfort_soc) if input_csv else None
    if base:
        payload.update(base)
        _write_base_case_state(creation_date_ms, base.get("nextState"))
    try:
        # Atomares Schreiben (temp-Datei + os.replace, wie _write_current_config) - ohne das konnte eine
        # GET /dashboard/chart-data genau waehrend eines Schreibvorgangs (stuendlicher Sync, Trigger-Wartepoll)
        # die Datei nur teilweise geschrieben lesen: json.load schlug dann mit einem Parse-Fehler fehl, die
        # Seite zeigte kurz "Diagrammdaten konnten nicht geladen werden", bis der naechste 30s-Refresh wieder
        # eine vollstaendige Datei antraf (Nutzer-Beobachtung: regelmaessige kurze Aussetzer).
        tmp_path = DASHBOARD_CACHE_PATH + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump(payload, f)
        os.replace(tmp_path, DASHBOARD_CACHE_PATH)
    except Exception as e:
        print("[Shyft] Dashboard-Chart-Daten konnten nicht zwischengespeichert werden:", repr(e))
    _maybe_freeze_pv_forecast_snapshot(input_csv, creation_date_ms)
    try:
        pv_forecast.diagnose_input(input_csv, creation_date_ms, get_ha_timezone())
    except Exception as e:
        print("[Shyft] PV-Diagnose fehlgeschlagen:", repr(e))
    _maybe_freeze_battery_soc_forecast_snapshot(output_csv, creation_date_ms)
    _record_stitched_forecast_run(output_csv, creation_date_ms)
    recompute_actions_from_optimizer_run(input_csv, output_csv, creation_date_ms, optimizer_run_id, base)
    _record_energy_archive_plan_contribution(input_csv, output_csv, creation_date_ms, base)
    _record_household_savings_snapshot()
    try:
        push_effective_price_sensor()
    except Exception as e:
        print("[Shyft] Strompreis-Sensor: Push nach neuem Optimierungslauf fehlgeschlagen:", repr(e))


# Kaltstart-Fallback fuer _fetch_newest_optimizer_run, wenn noch gar kein Lauf gecacht ist - danach
# zaehlt immer der creation_date des zuletzt gecachten Laufs.
DASHBOARD_SYNC_FALLBACK_LOOKBACK_HOURS = 3


def _optimizer_run_creation_ms(optimizer_run):
    """Erstellzeitpunkt (Unix-ms) eines optimizer_run aus der provide_input_output_csv-Antwort.
    Bubble liefert ihn als natives Feld 'Created Date'; aeltere/andere Serialisierungen benannten
    ihn 'creation_date'. Beide Namen werden akzeptiert, damit ein Umbenennen bubble-seitig den
    Dashboard-Sync nicht wieder stumm ausbremst (Symptom: 'input_csv oder creation_date fehlt',
    obwohl input_csv/output_csv voll befuellt sind)."""
    return optimizer_run.get("creation_date") or optimizer_run.get("Created Date")


def _cached_dashboard_creation_ms():
    "creation_date (Unix-ms) des zuletzt gecachten Optimierungslaufs, None ohne (lesbaren) Cache."
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            return int(json.load(f).get("creation_date") or 0) or None
    except Exception:
        return None


# Wie viele Laeufe ein einzelner Dashboard-Sync hoechstens nacheinander nachholt (siehe
# _fetch_newest_optimizer_run) - reicht fuer einen Tag Rueckstand, verhindert aber eine Endlosschleife.
DASHBOARD_SYNC_MAX_CATCHUP_FETCHES = 12


def _fetch_newest_optimizer_run(user_id, cached_ms):
    """Holt den NEUESTEN Optimierungslauf, der juenger ist als der gecachte (cached_ms, None = kein
    Cache -> knappe Rueckschau). Fragt dazu STRIKT nach Laeufen neuer als cached_ms (+1 ms) und wiederholt
    das, solange ein noch neuerer Lauf zurueckkommt. Das ist unabhaengig davon, ob provide_input_output_csv
    bei "creation_date >= since" den neuesten oder den aeltesten Treffer liefert: Mit dem alten
    since=cached_ms (>=) lieferte ein "aeltester Treffer" immer wieder den bereits gecachten Lauf selbst -
    das Dashboard blieb stehen (Symptom: stundenlang der Lauf von 07:00, obwohl Bubble laengst neuere hatte).
    Gibt den optimizer_run zurueck oder None, wenn es nichts Neueres gibt."""
    newest, newest_ms = None, cached_ms
    for _ in range(DASHBOARD_SYNC_MAX_CATCHUP_FETCHES):
        if newest_ms is not None:
            since_ms = int(newest_ms) + 1
        else:
            since_ms = int((datetime.now(timezone.utc) - timedelta(hours=DASHBOARD_SYNC_FALLBACK_LOOKBACK_HOURS)).timestamp() * 1000)
        result = shyft_adapter.get_input_output_csv(user_id, since_ms=since_ms)
        run = ((result or {}).get("response") or {}).get("optimizer_run") or {}
        if not run:
            break  # nichts (Neueres) vorhanden
        run_ms = _optimizer_run_creation_ms(run)
        if not run.get("input_csv") or run_ms is None:
            print("[Shyft] Dashboard-Chart-Daten: input_csv oder creation_date fehlt in der Antwort von shyft-power.")
            break
        run_ms = int(run_ms)
        if newest_ms is not None and run_ms <= newest_ms:
            break  # nicht neuer als das, was wir schon haben - Schleife beenden
        if not run.get("output_csv") or not str(run.get("output_csv")).strip():
            # Optimizer fuer diesen Lauf noch nicht fertig (oder in seinen eigenen Timeout gelaufen,
            # siehe _check_optimizer_result) - output_csv bleibt dann leer, obwohl input_csv schon da
            # ist. Diesen Lauf NICHT als "newest" uebernehmen (sonst schriebe sync_dashboard_chart_data
            # eine leere output_csv in den Cache und die davon abhaengigen Charts - Raumtemperatur,
            # Warmwasser, Ladestand Heimspeicher/Auto - zeigten "Keine Daten verfügbar", obwohl zuvor
            # ein vollstaendiger Lauf gecacht war). newest_ms trotzdem auf run_ms vorruecken, damit die
            # naechste Catch-up-Runde nicht in einer Schleife auf demselben Lauf haengenbleibt.
            print(f"[Shyft] Dashboard-Chart-Daten: Optimierungslauf {run.get('_id')!r} (creation_date={run_ms}) hat noch keine output_csv - übersprungen.")
            newest_ms = run_ms
            continue
        newest, newest_ms = run, run_ms
    return newest


def sync_dashboard_chart_data():
    "Refreshes the cached optimizer input_csv/output_csv/creation_date (see DASHBOARD_CACHE_PATH) from shyft-power - runs hourly (see scheduler), alongside the action queue poll, since the underlying data itself only changes about that often."
    if is_demo_mode():
        demo_data = _load_demo_dashboard_data()
        if demo_data is None:
            return
        _write_dashboard_cache(demo_data["input_csv"], demo_data["output_csv"], demo_data["creation_date"])
        _backfill_demo_stitched_forecast()
        return
    user_id = extract_shyft_user_id(shyft_adapter.bubble_token)
    if not user_id:
        return
    # provide_input_output_csv liefert das ganze "Optimizer Run"-Bubble-Objekt unter "optimizer_run"
    optimizer_run = _fetch_newest_optimizer_run(user_id, _cached_dashboard_creation_ms())
    if optimizer_run is None:
        return
    _write_dashboard_cache(optimizer_run.get("input_csv"), optimizer_run.get("output_csv"),
                           int(_optimizer_run_creation_ms(optimizer_run)), optimizer_run.get("_id"))


# ============================================================================
# Wetter-/PV-Erzeugungsprognose (siehe pv_forecast.py) - ersetzt die frueher bubble-seitige
# "PV Prediction". open-meteo wird alle 3h geholt; die m2-Kalibrierung laeuft taeglich 22:00 lokal
# (und einmalig bei Erstkonfiguration des PV-Sensors). Die Prognosefelder haengen bei jedem
# sync_site_data an der update_site_addon-Payload.
# ============================================================================

WEATHER_FETCH_INTERVAL_HOURS = 3


def _home_coordinates():
    "(latitude, longitude) der Home-Assistant-Installation aus /api/config, oder (None, None)."
    try:
        cfg = homeassistant_adapter.get_from_homeassistant("/api/config")
        return cfg.get("latitude"), cfg.get("longitude")
    except Exception as e:
        print("[Shyft] Koordinaten konnten nicht aus /api/config gelesen werden:", repr(e))
        return None, None


def _pv_sensor_configured(config=None):
    config = config or _read_current_config()
    return bool(config.get("sensorMappings", {}).get("photovoltaic_powerflow_pv"))


def fetch_weather_forecast():
    "Holt die open-meteo-Prognose in den Cache (siehe pv_forecast.fetch_weather) und aktualisiert direkt danach den gepushten PV-Prognose-Sensor (siehe push_pv_forecast_sensor), damit dieser nie laenger als noetig auf veralteten Wetterdaten basiert."
    lat, lon = _home_coordinates()
    pv_forecast.fetch_weather(lat, lon)
    try:
        push_pv_forecast_sensor()
    except Exception as e:
        print("[Shyft] PV-Prognose-Sensor: Push nach frischem Wetter-Abruf fehlgeschlagen:", repr(e))


# Home-Assistant-Entity-Id fuer die per REST-API gepushte PV-Prognose (siehe
# homeassistant_adapter.set_entity_state) - macht die Prognose als eigenstaendige Entitaet nutzbar,
# unabhaengig vom shyft-power-Cloud-Dashboard (z.B. fuer eigene Automationen/Lovelace-Karten). Damit
# koennen Nutzer das Addon auch ausschliesslich fuer die PV-Prognose einsetzen, ohne den Rest der
# Geraetesteuerung/Optimierung zu konfigurieren - vorausgesetzt, ein PV-Erzeugungssensor ist
# zugeordnet (siehe _pv_sensor_configured), sonst waere die Prognose ohnehin nur Nullen (siehe
# pv_forecast.compute_site_weather_fields).
PV_FORECAST_SENSOR_ENTITY_ID = "sensor.shyft_pv_prognose"


def push_pv_forecast_sensor():
    """Veroeffentlicht die PV-Prognose als Home-Assistant-Sensor-Entitaet per REST-API-Push. State =
    die fuer die JETZT laufende Stunde prognostizierte Leistung (kW); das 'forecast'-Attribut traegt
    alle 48 Stunden ab heute 0 Uhr (dieselbe Datengrundlage wie das Dashboard-Wetter-Widget, siehe
    pv_forecast.dashboard_weather), fuer eigene Diagramme/Automationen. No-op ohne zugeordneten
    PV-Erzeugungssensor. Aufgerufen stuendlich (Cron), zusaetzlich sofort nach jedem frischen
    Wetter-Abruf (fetch_weather_forecast) und einmalig beim Addon-Start."""
    config = _read_current_config()
    if not _pv_sensor_configured(config):
        return
    try:
        weather = pv_forecast.dashboard_weather(pv_sensor_configured=True)
    except Exception as e:
        print("[Shyft] PV-Prognose-Sensor: Berechnung fehlgeschlagen:", repr(e))
        return

    datetimes_ms = weather.get("datetimes") or []
    pv_prediction = weather.get("pvPrediction") or []
    current_hour_local = _local_now().replace(minute=0, second=0, microsecond=0)
    current_hour_ms = int(current_hour_local.timestamp() * 1000)
    try:
        current_index = datetimes_ms.index(current_hour_ms)
        current_kw = pv_prediction[current_index]
    except (ValueError, IndexError):
        current_kw = pv_prediction[0] if pv_prediction else 0.0

    forecast = [
        {"datetime": datetime.fromtimestamp(ms / 1000, tz=timezone.utc).astimezone(get_ha_timezone()).isoformat(), "kw": round(kw, 3)}
        for ms, kw in zip(datetimes_ms, pv_prediction)
    ]

    try:
        homeassistant_adapter.set_entity_state(
            PV_FORECAST_SENSOR_ENTITY_ID,
            round(current_kw, 3),
            attributes={
                "unit_of_measurement": "kW",
                "device_class": "power",
                "state_class": "measurement",
                "friendly_name": "PV-Prognose (shyft-power)",
                "icon": "mdi:solar-power-variant",
                "forecast": forecast,
            },
        )
    except Exception as e:
        print("[Shyft] PV-Prognose-Sensor: Push nach Home Assistant fehlgeschlagen:", repr(e))


# Home-Assistant-Entity-Id fuer den effektiven Strompreis aus der Optimierung (siehe effective_price.py) - gewichtet aus
# Netzstrom (p_buy), PV-Strom (entgangene Einspeiseverguetung) und Batteriestrom (Ladepreis inkl. Verlusten) statt reinem Boersenpreis, z.B. fuer eigene Automationen ("Spuelmaschine in die
# guenstigste Stunde schieben"). Struktur wie sensor.shyft_pv_prognose: State = laufende Stunde, 'forecast' = alle
# Plan-Stunden ab jetzt.
EFFECTIVE_PRICE_SENSOR_ENTITY_ID = "sensor.shyft_strompreis"


def push_effective_price_sensor():
    """Veroeffentlicht den effektiven Strompreis je Plan-Stunde des zuletzt gecachten Optimierungslaufs als
    Home-Assistant-Sensor (REST-Push). State = Preis der JETZT laufenden Stunde (EUR/kWh); 'forecast' traegt alle
    Plan-Stunden ab der laufenden Stunde mit 'price' (effektiv), 'grid_price' (Netzpreis p_buy) und 'battery_price'
    (Preis einer kWh aus der Batterie). Aufgerufen nach
    jedem frischen Optimierungslauf (_write_dashboard_cache), stuendlich (Cron) und beim Addon-Start. No-op im
    Demomodus (Demo-Preise wuerden echte Automationen steuern) und ohne gecachten Lauf."""
    if is_demo_mode():
        return
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
    except Exception:
        return
    creation_date_ms = cache.get("creation_date")
    if creation_date_ms is None:
        return
    try:
        hours = effective_price.compute_hourly_prices(cache.get("input_csv"), cache.get("output_csv"))
    except Exception as e:
        print("[Shyft] Strompreis-Sensor: Berechnung fehlgeschlagen:", repr(e))
        return

    tz = get_ha_timezone()
    start_utc = datetime.fromtimestamp(creation_date_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    current_hour_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    forecast = []
    for i, h in enumerate(hours):
        hour_utc = start_utc + timedelta(hours=i)
        if hour_utc < current_hour_utc:
            continue
        forecast.append({"datetime": hour_utc.astimezone(tz).isoformat(), "price": h["price"], "grid_price": h["grid_price"],
                         "battery_price": h["battery_price"]})
    if not forecast:
        return  # Plan liegt komplett in der Vergangenheit - keinen veralteten Wert als aktuell melden

    try:
        homeassistant_adapter.set_entity_state(
            EFFECTIVE_PRICE_SENSOR_ENTITY_ID,
            forecast[0]["price"],
            attributes={
                "unit_of_measurement": "EUR/kWh",
                "state_class": "measurement",
                "friendly_name": "Strompreis effektiv (shyft-power)",
                "icon": "mdi:cash-clock",
                "grid_price": forecast[0]["grid_price"],
                "battery_price": forecast[0]["battery_price"],
                "plan_created": start_utc.astimezone(tz).isoformat(),
                "forecast": forecast,
            },
        )
    except Exception as e:
        print("[Shyft] Strompreis-Sensor: Push nach Home Assistant fehlgeschlagen:", repr(e))


def _pv_power_history_pairs(pv_entity_id, days):
    "Liste (aware_datetime, kW) der PV-Leistungs-Historie der letzten `days` Tage, in die von pv_forecast erwartete Einheit (kW) konvertiert. kW=None fuer nicht-numerische Zustaende (unavailable ...) - beendet in pv_forecast._hourly_measured_kw die Gueltigkeit des vorherigen Messwerts, statt ihn ueber den Ausfall hinweg weiterzuzaehlen."
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    try:
        unit = homeassistant_adapter.load_entity_state(pv_entity_id).unit
    except Exception:
        unit = ""
    pairs = []
    try:
        for last_changed, state in homeassistant_adapter.load_entity_history_raw(pv_entity_id, start, end):
            try:
                value, _ = convert_to_expected_unit("photovoltaic_powerflow_pv", state, unit)
                pairs.append((last_changed, float(value)))
            except (TypeError, ValueError):
                pairs.append((last_changed, None))  # "unknown"/"unavailable" etc.
    except Exception as e:
        print("[Shyft] PV-Leistungs-Historie konnte nicht geladen werden:", repr(e))
    return pairs


def calibrate_pv_forecast(from_default=False):
    """Kalibriert das m2-Aequivalent-Profil neu. Ohne from_default: taeglicher 22:00-Lauf mit den
    Messwerten des laufenden Tages. Mit from_default: Erstkalibrierung ueber pv_forecast.CALIBRATION_SETUP_DAYS
    Tage, ausgehend vom Startprofil - getriggert, sobald erstmals ein PV-Sensor zugeordnet wird."""
    config = _read_current_config()
    pv_entity_id = config.get("sensorMappings", {}).get("photovoltaic_powerflow_pv", "")
    if not pv_entity_id:
        return
    # Frisches Wetter, damit die zurueckliegenden Stunden (open-meteo aktualisiert die juengste
    # Vergangenheit) moeglichst genau sind.
    fetch_weather_forecast()
    days = pv_forecast.CALIBRATION_SETUP_DAYS if from_default else 1
    pairs = _pv_power_history_pairs(pv_entity_id, days)
    if not pairs:
        print("[Shyft] PV-Kalibrierung: keine Historie, uebersprungen.")
        return
    pv_forecast.calibrate(pairs, days=days, from_default=from_default)


@app.route("/dashboard/weather", methods=["GET"])
def readDashboardWeather():
    "Wetter-/PV-Prognose fuers Dashboard (Icons + Prognosekurve, siehe pv_forecast.dashboard_weather)."
    try:
        return jsonify({"status": "success", **pv_forecast.dashboard_weather(_pv_sensor_configured())})
    except Exception as e:
        print("[Shyft] Dashboard-Wetter konnte nicht gebaut werden:", repr(e))
        return jsonify({"status": "error", "message": str(e)})


# ============================================================================
# Warten auf ein frisches Optimierungsergebnis nach /trigger bzw. dem stuendlichen Sync (siehe
# sync_site_data): der Timer startet, sobald die JSON an die Site geschickt wurde, und fragt
# provide_input_output_csv (mit since=Absendezeitpunkt) zu festen Zeitpunkten danach nach - nicht
# blind auf gut Glueck, sondern bis Bubble ein Ergebnis liefert, das neuer als der eigene
# Absendezeitpunkt ist (see_input_output_csv gibt sonst einen leeren "optimizer_run" zurueck).
# ============================================================================

OPTIMIZER_WAIT_POLL_DELAYS_MINUTES = [1, 2, 4.5, 7, 10]
# Wie oft mit reduzierter Periode neu getriggert wird, wenn der Optimizer selbst in seinen eigenen
# 600s-Timeout laeuft (output_csv dann leer, siehe _handle_optimizer_timeout) - danach wird
# aufgegeben und ein Fehler gemeldet, statt endlos weiter zu versuchen.
MAX_OPTIMIZER_TIMEOUT_RETRIES = 2
OPTIMIZER_PERIOD_REDUCTION_ON_TIMEOUT = 2
# Die geplanten Nachfrage-Jobs leben nur im Prozessspeicher (BackgroundScheduler ohne persistenten
# Jobstore) - ein Addon-Neustart waehrend des Wartefensters (z.B. durch ein Update, auto_update ist
# an) loescht sie ersatzlos, das Optimierungsergebnis wuerde dann nie abgeholt. Deshalb zusaetzlich
# als kleine Datei gemerkt und beim naechsten Start wieder aufgegriffen, siehe
# resume_pending_optimizer_wait_if_any.
PENDING_OPTIMIZER_WAIT_PATH = "/data/pending_optimizer_wait.json"
# Aelter als das laengste Poll-Delay (10 Min.) plus Puffer fuer die Neustart-/Reschedule-Zeit selbst
# - danach lohnt sich ein Wiederaufgreifen nicht mehr, der naechste stuendliche Sync kommt ohnehin
# bald von selbst.
PENDING_OPTIMIZER_WAIT_MAX_AGE_MINUTES = 20


def _write_pending_optimizer_wait(submitted_at, optimizer_period, attempt):
    try:
        with open(PENDING_OPTIMIZER_WAIT_PATH, "w") as f:
            json.dump({"submitted_at": submitted_at.isoformat(), "optimizer_period": optimizer_period, "attempt": attempt}, f)
    except Exception as e:
        print("[Shyft] Warten-Merker (pending_optimizer_wait) konnte nicht geschrieben werden:", repr(e))


def _clear_pending_optimizer_wait():
    try:
        os.remove(PENDING_OPTIMIZER_WAIT_PATH)
    except FileNotFoundError:
        pass
    except Exception as e:
        print("[Shyft] Warten-Merker (pending_optimizer_wait) konnte nicht geloescht werden:", repr(e))


def resume_pending_optimizer_wait_if_any():
    """Beim Addon-Start (siehe __main__): ein durch einen Neustart mitten im Wartefenster
    verlorener Satz Nachfrage-Jobs (siehe PENDING_OPTIMIZER_WAIT_PATH) wird hier neu eingeplant -
    laengst faellige Zeitpunkte feuern dank des grosszuegigen misfire_grace_time in
    schedule_optimizer_result_wait praktisch sofort."""
    try:
        with open(PENDING_OPTIMIZER_WAIT_PATH, "r") as f:
            pending = json.load(f)
    except FileNotFoundError:
        return
    except Exception as e:
        print("[Shyft] Warten-Merker (pending_optimizer_wait) konnte nicht gelesen werden:", repr(e))
        return
    try:
        submitted_at = datetime.fromisoformat(pending["submitted_at"])
        age_minutes = (datetime.now(timezone.utc) - submitted_at).total_seconds() / 60
        if age_minutes > PENDING_OPTIMIZER_WAIT_MAX_AGE_MINUTES:
            print(f"[Shyft] Verwaister Warten-Merker ist {age_minutes:.0f} Min. alt - wird verworfen, naechster stuendlicher Sync uebernimmt.")
            _clear_pending_optimizer_wait()
            return
        print(f"[Shyft] Setze auf einen Addon-Neustart verlorenes Warten auf ein Optimierungsergebnis fort (Alter: {age_minutes:.1f} Min.).")
        schedule_optimizer_result_wait(submitted_at, pending["optimizer_period"], attempt=pending["attempt"])
    except Exception as e:
        print("[Shyft] Fortsetzen des Wartens auf ein Optimierungsergebnis fehlgeschlagen:", repr(e))


def schedule_optimizer_result_wait(submitted_at, optimizer_period, attempt=1):
    """Plant die Nachfragen zu den OPTIMIZER_WAIT_POLL_DELAYS_MINUTES-Zeitpunkten nach dem bei
    submitted_at (UTC) abgesendeten Optimierungslauf. Der erste nicht-leere Treffer gewinnt und
    bricht die uebrigen fuer DIESEN Versuch noch ausstehenden Nachfragen ab (siehe
    _check_optimizer_result). Kommt output_csv leer zurueck (Optimizer-Timeout), wird bis zu
    MAX_OPTIMIZER_TIMEOUT_RETRIES mal mit reduzierter Optimizer-Periode neu getriggert (siehe
    _handle_optimizer_timeout); bleibt nach der letzten Nachfrage des letzten Versuchs alles leer,
    meldet _handle_optimizer_wait_exhausted einen Fehler an shyft-power.
    Merkt sich den Wartezustand zusaetzlich in PENDING_OPTIMIZER_WAIT_PATH, damit ein
    Addon-Neustart waehrend des Wartefensters die geplanten Nachfragen nicht ersatzlos verliert
    (siehe resume_pending_optimizer_wait_if_any)."""
    _write_pending_optimizer_wait(submitted_at, optimizer_period, attempt)
    sibling_job_ids = []
    for index, delay_minutes in enumerate(OPTIMIZER_WAIT_POLL_DELAYS_MINUTES):
        is_last = index == len(OPTIMIZER_WAIT_POLL_DELAYS_MINUTES) - 1
        job_id = f"optimizer_wait_{submitted_at.timestamp()}_{attempt}_{index}"
        sibling_job_ids.append(job_id)
        scheduler.add_job(
            _check_optimizer_result_job,
            "date",
            run_date=submitted_at + timedelta(minutes=delay_minutes),
            id=job_id,
            args=[submitted_at, optimizer_period, attempt, is_last, sibling_job_ids],
            # grosszuegig statt der urspruenglichen 120s: ein Addon-Neustart kann diesen Job um
            # mehrere Minuten verspaeten (siehe resume_pending_optimizer_wait_if_any) - ein zu
            # kurzes Fenster wuerde ihn dann als "misfired" verwerfen statt ihn nachzuholen.
            misfire_grace_time=OPTIMIZER_WAIT_POLL_DELAYS_MINUTES[-1] * 60,
            replace_existing=True,
        )


def _check_optimizer_result_job(submitted_at, optimizer_period, attempt, is_last, sibling_job_ids):
    with app.app_context():
        _check_optimizer_result(submitted_at, optimizer_period, attempt, is_last, sibling_job_ids)


def _cancel_remaining_optimizer_wait_jobs(job_ids):
    for job_id in job_ids:
        try:
            scheduler.remove_job(job_id)
        except Exception:
            pass  # schon gefeuert oder schon entfernt - egal


def _check_optimizer_result(submitted_at, optimizer_period, attempt, is_last, sibling_job_ids):
    "Eine einzelne geplante Nachfrage (siehe schedule_optimizer_result_wait)."
    if is_demo_mode():
        return
    user_id = extract_shyft_user_id(shyft_adapter.bubble_token)
    if not user_id:
        return
    try:
        result = shyft_adapter.get_input_output_csv(user_id, since=submitted_at)
    except Exception as e:
        print("[Shyft] Nachfrage nach Optimierungsergebnis fehlgeschlagen:", repr(e))
        _record_optimizer_poll_diag(f"Fehler: {type(e).__name__}: {e}", network=is_network_error(e))
        if is_last:
            _handle_optimizer_wait_exhausted(submitted_at, optimizer_period, attempt)
        return

    response_data = (result or {}).get("response") or {}
    optimizer_run = response_data.get("optimizer_run") or {}
    if not optimizer_run:
        # get_input_output_csv wirft nicht, sondern liefert bei Fehlern {"status": "error", "message": ...} - das ist hier sonst nicht von "noch nichts da" zu unterscheiden
        if (result or {}).get("status") == "error":
            _record_optimizer_poll_diag(f"Fehler: {(result or {}).get('message')}", network=bool((result or {}).get("network_error")))
        else:
            _record_optimizer_poll_diag("Antwort ohne Optimierungslauf")
        if is_last:
            _handle_optimizer_wait_exhausted(submitted_at, optimizer_period, attempt)
        return  # noch nicht fertig - naechste geplante Nachfrage abwarten

    # Ergebnis da - die uebrigen fuer DIESEN Versuch noch ausstehenden Nachfragen sind ueberfluessig
    _cancel_remaining_optimizer_wait_jobs(sibling_job_ids)
    # ein evtl. anschliessender Retry (siehe _handle_optimizer_timeout) schreibt den Merker sofort
    # wieder frisch - hier loeschen deckt trotzdem alle Faelle ab, die KEINEN Retry ausloesen
    # (Erfolg, endgueltiger Timeout-Abbruch, fehlende input_csv/creation_date).
    _clear_pending_optimizer_wait()

    output_csv = optimizer_run.get("output_csv")
    input_csv = optimizer_run.get("input_csv")
    creation_date_ms = _optimizer_run_creation_ms(optimizer_run)

    output_empty = not output_csv or not str(output_csv).strip()
    if _optimizer_run_indicates_timeout(optimizer_run) or output_empty:
        # Optimizer ist in seinen eigenen 600s-Timeout gelaufen - erkennbar am "Infos"-Feld
        # (details enthaelt OPTIMIZER_TIMEOUT_DETAIL_MARKER); output_csv bleibt dann ausserdem
        # leer, obwohl optimizer_run selbst schon vorhanden ist. Die leere-output_csv-Pruefung
        # bleibt als Fallback, falls "Infos" mal nicht gesetzt ist.
        _handle_optimizer_timeout(submitted_at, optimizer_period, attempt)
        return

    # Ein verwertbares Ergebnis ist da: ein frueher gemeldetes "Optimierung liefert kein Ergebnis" ist damit erledigt.
    problem_registry.clear(OPTIMIZER_PROBLEM_ID)
    if not input_csv or creation_date_ms is None:
        return
    _write_dashboard_cache(input_csv, output_csv, creation_date_ms, optimizer_run.get("_id"))


# Bubble schreibt diesen Text ins "Infos"-Feld des Optimizer Run, wenn der Optimizer nach 600s in
# seinen eigenen Timeout laeuft (siehe Nutzer-Beispiel: {"details": "Timeout during optimizer call
# happened. Optimizing took more than 600 seconds."}). "Infos" kann je nach Bubble-Serialisierung
# als dict oder als roher JSON-String ankommen - deshalb wird hier einfach nach dem Marker-Text
# innerhalb der Stringdarstellung gesucht, statt das Feld strikt zu parsen.
OPTIMIZER_TIMEOUT_DETAIL_MARKER = "Timeout during optimizer call happened. Optimizing took more than 600 seconds."


def _optimizer_run_indicates_timeout(optimizer_run):
    infos = optimizer_run.get("Infos")
    if not infos:
        return False
    return OPTIMIZER_TIMEOUT_DETAIL_MARKER in str(infos)


# ----------------------------------------------------------------------------
# Diagnose, wenn kein Optimierungsergebnis kommt: Der Fehlerbericht an shyft-power (error_message) bekommt eine kurze, feste
# Zusammenfassung angehaengt - HTTP-Status/Antwortauszug des Sendens (update_site_addon), Ergebnis der letzten Nachfrage und der
# Zeitpunkt der letzten erfolgreichen Optimierung. Bewusst KEIN Add-on-Log und keine Konfiguration: keine Geraete, Entity-IDs,
# Sensorwerte oder Preise, Zugangsdaten werden geschwaerzt. Alles nur im Speicher (nach einem Neustart beginnt sie leer).
# Dem Nutzer zeigt das Add-on dazu eine Problem-Karte (siehe OPTIMIZER_PROBLEM_MESSAGE) mit Verweis auf die Support-Funktion.
# ----------------------------------------------------------------------------
OPTIMIZER_PROBLEM_ID = "optimizer_no_result"
OPTIMIZER_PROBLEM_MESSAGE = "Die Optimierung hat kein Ergebnis geliefert, der Einsatzplan wird deshalb nicht aktualisiert."
OPTIMIZER_SEND_PROBLEM_MESSAGE = "Die Daten konnten nicht an shyft-power übergeben werden, der Einsatzplan wird deshalb nicht aktualisiert."
OPTIMIZER_PROBLEM_REPORT_SENT = " Ein Fehlerbericht wurde automatisch an shyft-power gesendet."
OPTIMIZER_PROBLEM_SUPPORT_HINT = " Besteht das Problem weiter, öffne den Hilfe-Assistenten (Symbol unten rechts) und sende uns über „Log senden“ dein Log."
OPTIMIZER_DIAG_TEXT_CHARS = 200
OPTIMIZER_DIAG_MAX_SENDS = 3
# poll_network_only: None = noch keine Nachfrage seit dem Senden, True = alle bisherigen scheiterten nur am Netzwerk des Nutzers
_optimizer_diag = {"sends": [], "poll": None, "poll_network_only": None}


def _optimizer_diag_clean(text, limit=OPTIMIZER_DIAG_TEXT_CHARS):
    "Einzeilig, gekappt, Zugangsdaten geschwaerzt."
    secrets = [shyft_adapter.bubble_token, globals().get("SHYFT_ACCESS_KEY")]
    return assistant.redact_secrets(" ".join(str(text if text is not None else "").split()), secrets)[:limit]


def _record_optimizer_send_diag(submitted_at, optimizer_period, attempt, result):
    "Haelt Status/Antwortauszug des letzten update_site_addon-Sendens fest (result = Rueckgabe von send_site_data). Wirft nie."
    try:
        try:
            data = json.loads(result)
        except (TypeError, ValueError):
            data = {}
        entry = {"at": submitted_at.strftime("%Y-%m-%d %H:%M:%S UTC"), "attempt": attempt, "period": optimizer_period}
        if data.get("external_status") is not None:
            entry["http"] = data["external_status"]
            entry["body"] = _optimizer_diag_clean(data.get("external_body"))
        else:
            entry["error"] = _optimizer_diag_clean(data.get("message") or "keine lesbare Antwort")
        sends = _optimizer_diag["sends"]
        sends.append(entry)
        del sends[:-OPTIMIZER_DIAG_MAX_SENDS]
    except Exception as e:
        print("[Shyft] Optimizer-Diagnose (Senden) konnte nicht festgehalten werden:", repr(e))


def _record_optimizer_poll_diag(outcome, network=False):
    try:
        previous = _optimizer_diag.get("poll_network_only")
        _optimizer_diag["poll_network_only"] = network if previous is None else (previous and network)
        _optimizer_diag["poll"] = {"at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"), "outcome": _optimizer_diag_clean(outcome)}
    except Exception as e:
        print("[Shyft] Optimizer-Diagnose (Nachfrage) konnte nicht festgehalten werden:", repr(e))


def _optimizer_last_success_text():
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            creation_ms = json.load(f).get("creation_date")
        return datetime.fromtimestamp(creation_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return "unbekannt"


def _optimizer_diagnostics_text():
    "Die kurze Diagnose fuer den Fehlerbericht (siehe Block-Kommentar oben)."
    parts = []
    for entry in _optimizer_diag["sends"]:
        label = f"Senden Versuch {entry['attempt']} ({entry['at']}, optimizer_period={entry['period']})"
        if "http" in entry:
            parts.append(f"{label}: HTTP {entry['http']}" + (f", Antwort: {entry['body']}" if entry.get("body") else ""))
        else:
            parts.append(f"{label}: Fehler: {entry['error']}")
    if not parts:
        parts.append("Senden: seit dem Start nicht erfasst")
    poll = _optimizer_diag["poll"]
    parts.append(f"Letzte Nachfrage ({poll['at']}): {poll['outcome']}" if poll else "Letzte Nachfrage: nicht erfasst")
    parts.append(f"Letzte erfolgreiche Optimierung: {_optimizer_last_success_text()}")
    return "Diagnose: " + " | ".join(parts)


def _report_optimizer_failure(error_type, message, problem_message=OPTIMIZER_PROBLEM_MESSAGE):
    "Fehlerbericht (mit Diagnose) an shyft-power und Problem-Karte fuer den Nutzer. Wirft nie."
    try:
        sent = log_error_to_shyft("optimizer_wait", error_type, f"{message}\n{_optimizer_diagnostics_text()}")
    except Exception as e:
        print("[Shyft] Optimizer-Fehlerbericht konnte nicht gebaut werden:", repr(e))
        sent = False
    problem_registry.register(
        OPTIMIZER_PROBLEM_ID,
        problem_message + (OPTIMIZER_PROBLEM_REPORT_SENT if sent else "") + OPTIMIZER_PROBLEM_SUPPORT_HINT)


def _optimizer_send_failure(result):
    """Wie ist das Senden an update_site_addon ausgegangen? None = angenommen (2xx), "network" = keine Antwort von shyft-power, weil das
    Netzwerk des Nutzers scheiterte (DNS, Verbindung, Zeitueberschreitung), "backend" = Bubble lehnte ab (anderer Status) oder ein
    unerwarteter Fehler im Add-on. Die Status 400/401 behandelt sync_site_data vorher mit eigener Karte."""
    try:
        data = json.loads(result)
    except (TypeError, ValueError):
        return "backend"
    status = data.get("external_status")
    if status is not None:
        return None if status < 300 else "backend"
    return "network" if data.get("network_error") else "backend"


def _handle_optimizer_send_failure(result, optimizer_period, attempt):
    """True, wenn das Senden scheiterte (dann laeuft keine Optimierung - nicht auf ein Ergebnis warten). Netzwerkfehler des Nutzers werden
    nur protokolliert (kein Fehlerbericht: weder Add-on noch Backend sind schuld, der naechste stuendliche Lauf sendet erneut); alles
    andere geht sofort mit Diagnose an shyft-power und erscheint als Problem-Karte."""
    failure = _optimizer_send_failure(result)
    if failure is None:
        return False
    if failure == "network":
        print("[Shyft] update_site_addon: keine Verbindung zu shyft-power (Netzwerk) - kein Warten auf ein Ergebnis, kein Fehlerbericht; der nächste stündliche Lauf sendet erneut.")
        return True
    _report_optimizer_failure(
        "optimizer_send_failed",
        f"update_site_addon wurde nicht angenommen (Versuch {attempt}, optimizer_period={optimizer_period}).",
        OPTIMIZER_SEND_PROBLEM_MESSAGE)
    return True


def _handle_optimizer_timeout(submitted_at, optimizer_period, attempt):
    "Optimizer-Timeout (output_csv leer) - triggert mit reduzierter Periode neu, bis zu MAX_OPTIMIZER_TIMEOUT_RETRIES mal, danach Fehlermeldung statt endlos weiterzuversuchen."
    if attempt > MAX_OPTIMIZER_TIMEOUT_RETRIES:
        _report_optimizer_failure(
            "optimizer_timeout_exhausted",
            f"Optimizer lief auch nach {attempt} Versuchen (zuletzt mit optimizer_period={optimizer_period}) in den eigenen Timeout, output_csv blieb leer.",
        )
        return
    new_period = max(1, optimizer_period - OPTIMIZER_PERIOD_REDUCTION_ON_TIMEOUT)
    print(f"[Shyft] Optimizer-Timeout (Versuch {attempt}) - neuer Versuch mit optimizer_period={new_period}.")
    sync_site_data(optimizer_period_override=new_period, _wait_attempt=attempt + 1)


def _handle_optimizer_wait_exhausted(submitted_at, optimizer_period, attempt):
    "Nach der letzten geplanten Nachfrage (siehe OPTIMIZER_WAIT_POLL_DELAYS_MINUTES) kam kein Ergebnis - Fehler an shyft-power melden."
    _clear_pending_optimizer_wait()
    if _optimizer_diag.get("poll_network_only"):
        print("[Shyft] Kein Optimierungsergebnis, aber alle Nachfragen scheiterten am Netzwerk - kein Fehlerbericht (kein Fehler von Add-on oder shyft-Backend).")
        return
    _report_optimizer_failure(
        "optimizer_no_result",
        f"Nach {OPTIMIZER_WAIT_POLL_DELAYS_MINUTES[-1]} Minuten kein Optimierungsergebnis erhalten (Versuch {attempt}, optimizer_period={optimizer_period}).",
    )


# ============================================================================
# Optimierung nur bei Bedarf: der stuendliche Lauf (Cron, Minute 55) fordert KEINE neue Optimierung an, solange der letzte Plan noch zur
# Wirklichkeit passt. Verglichen wird der aktuelle Messwert mit dem geplanten Wert zum jetzigen Zeitpunkt (zwischen zwei Plan-Stunden
# linear interpoliert) - nur Geraete, die es gibt und deren Sensor einen Wert liefert:
#   Batterie-Ladestand +-10 %-Punkte, Warmwasser-Temperatur +-5 Grad, Auto-Ladestand +-5 %-Punkte, Innenraumtemperatur +-0,2 Grad.
# Spaetestens nach OPTIMIZATION_SKIP_MAX_AGE_HOURS wird trotzdem neu optimiert (Horizont nicht zu stark einschraenken). Andere Ausloeser
# (Verbindung testen, Auto eingesteckt, Fahrt geplant, ...) rufen sync_site_data direkt auf und sind davon nicht betroffen.
# Hat der Plan "noch gepasst", wird das gespeichert (OPTIMIZATION_CHECK_PATH) - das Dashboard zeigt "Berechnet um ..." dann gruen
# (siehe buildEinsatzplanCard), statt wegen des Alters auf gelb/rot zu gehen.
# ============================================================================
OPTIMIZATION_SKIP_MAX_AGE_HOURS = 4
# Der Cron-Job laeuft stuendlich: ein Plan, der beim naechsten Lauf ueber dem Hoechstalter laege, wird schon jetzt erneuert (sonst
# kaeme die neue Optimierung bis zu eine Stunde NACH den 4 Stunden).
OPTIMIZATION_SKIP_AGE_MARGIN_MINUTES = 10
OPTIMIZATION_UNANSWERED_REQUEST_GRACE_MINUTES = 15
OPTIMIZATION_SKIP_BATTERY_SOC_TOLERANCE_PCT = 10
OPTIMIZATION_SKIP_DHW_TEMP_TOLERANCE_C = 5
OPTIMIZATION_SKIP_EV_SOC_TOLERANCE_PCT = 5
OPTIMIZATION_SKIP_INDOOR_TEMP_TOLERANCE_C = 0.2
OPTIMIZATION_CHECK_PATH = "/data/optimization_check.json"


def _read_cached_plan():
    "(creation_ms, output_rows) des gecachten Optimierungslaufs - (None, []) ohne lesbaren Cache."
    try:
        with open(DASHBOARD_CACHE_PATH, "r") as f:
            cache = json.load(f)
        creation_ms = cache.get("creation_date")
        output_csv = cache.get("output_csv")
        if creation_ms is None or not output_csv:
            return None, []
        return int(creation_ms), list(csv.DictReader(io.StringIO(output_csv)))
    except Exception:
        return None, []


def _plan_value_at(rows, creation_ms, column, now_utc):
    "Geplanter Wert einer output_csv-Spalte zum Zeitpunkt now_utc (Zeile i = Stunde i ab Beginn der Erstellungsstunde, dazwischen linear interpoliert), None wenn nicht vorhanden."
    start = datetime.fromtimestamp(creation_ms / 1000, tz=timezone.utc).replace(minute=0, second=0, microsecond=0)
    elapsed_hours = (now_utc - start).total_seconds() / 3600.0
    index = int(elapsed_hours // 1)
    if index < 0 or index >= len(rows):
        return None
    try:
        first = float(rows[index].get(column))
    except (TypeError, ValueError):
        return None
    if index + 1 < len(rows):
        try:
            second = float(rows[index + 1].get(column))
            return first + (second - first) * (elapsed_hours - index)
        except (TypeError, ValueError):
            pass
    return first


def evaluate_optimization_plan_fit(config, now_utc=None):
    """Passt der letzte Optimierungsplan noch? -> {"fits": bool, "reason": Klartext, "creation_ms": int|None}. fits=True nur, wenn der Plan
    juenger als das Hoechstalter ist, keine Anfrage unbeantwortet blieb, mindestens ein Messwert vergleichbar ist und KEINER ausserhalb
    seiner Toleranz liegt (siehe Modulkommentar oben)."""
    now_utc = now_utc or datetime.now(timezone.utc)
    creation_ms, rows = _read_cached_plan()
    if creation_ms is None or not rows:
        return {"fits": False, "reason": "noch kein gespeicherter Optimierungsplan", "creation_ms": None}
    created = datetime.fromtimestamp(creation_ms / 1000, tz=timezone.utc)
    age_minutes = (now_utc - created).total_seconds() / 60.0
    max_minutes = OPTIMIZATION_SKIP_MAX_AGE_HOURS * 60 - OPTIMIZATION_SKIP_AGE_MARGIN_MINUTES
    if age_minutes >= max_minutes:
        return {"fits": False, "reason": f"der Plan ist {age_minutes / 60:.1f} Stunden alt (Höchstalter {OPTIMIZATION_SKIP_MAX_AGE_HOURS} Stunden)", "creation_ms": creation_ms}
    submitted = _last_site_data_submit["at"]
    if submitted is not None and submitted > created + timedelta(minutes=OPTIMIZATION_UNANSWERED_REQUEST_GRACE_MINUTES):
        return {"fits": False, "reason": "die letzte Anfrage hat noch kein Ergebnis geliefert", "creation_ms": creation_ms}

    comparisons = []  # (Bezeichnung, aktuell, geplant, Toleranz, Einheit)

    def live_and_plan(sensor_key, column, scale=1.0):
        if not (config.get("sensorMappings", {}) or {}).get(sensor_key) or is_demo_sensor(config, sensor_key):
            return None, None
        live = _read_mapped_numeric(config, sensor_key)
        plan = _plan_value_at(rows, creation_ms, column, now_utc)
        return live, (plan * scale if plan is not None else None)

    integration_mappings = config.get("integrationMappings", {}) or {}
    if integration_mappings.get("batterie"):
        live, plan = live_and_plan("battery_state_of_charge", "SOC_B")
        comparisons.append(("Batterie-Ladestand", live, plan, OPTIMIZATION_SKIP_BATTERY_SOC_TOLERANCE_PCT, "%"))
    if _is_hot_water_device_configured(config):
        live, plan = live_and_plan("heatpump_dhw_tank_temp", "T_HW")
        comparisons.append(("Warmwassertemperatur", live, plan, OPTIMIZATION_SKIP_DHW_TEMP_TOLERANCE_C, "°C"))
    if integration_mappings.get("auto"):
        live, plan = live_and_plan("electronicvehicle_state_of_charge", "SOC_EV", 100.0)
        comparisons.append(("Auto-Ladestand", live, plan, OPTIMIZATION_SKIP_EV_SOC_TOLERANCE_PCT, "%"))
    if _is_heatpump_configured(config):
        state = _read_mapped_entity_state(config, "heatpump_temp_indoor_measured")
        fresh = state is not None and state.last_updated is not None and 0 <= (now_utc - state.last_updated).total_seconds() <= INDOOR_TEMP_STALE_SECONDS
        live, plan = live_and_plan("heatpump_temp_indoor_measured", "T_i") if fresh else (None, None)
        if plan is not None:
            # Wie im Chart "Raumtemperatur": die simulierte Innentemperatur wird auf die gemessene Raumluft hochgerechnet (siehe
            # INDOOR_TEMP_SIM_CORRECTION_FACTOR), erst dann ist sie mit dem Messwert vergleichbar.
            try:
                comfort_min = float(config.get("hpHeatingTargetTempMin") or INDOOR_TEMP_MIN_DEFAULT_C)
            except (TypeError, ValueError):
                comfort_min = INDOOR_TEMP_MIN_DEFAULT_C
            plan = comfort_min + INDOOR_TEMP_SIM_CORRECTION_FACTOR * (plan - comfort_min)
        comparisons.append(("Innenraumtemperatur", live, plan, OPTIMIZATION_SKIP_INDOOR_TEMP_TOLERANCE_C, "°C"))

    comparable = [c for c in comparisons if c[1] is not None and c[2] is not None]
    if not comparable:
        return {"fits": False, "reason": "kein Messwert ist mit dem Plan vergleichbar", "creation_ms": creation_ms}
    for label, live, plan, tolerance, unit in comparable:
        if abs(live - plan) > tolerance:
            return {"fits": False, "creation_ms": creation_ms,
                    "reason": f"{label} weicht ab ({live:.1f} {unit} gemessen, {plan:.1f} {unit} geplant, erlaubt ±{tolerance:g})"}
    summary = ", ".join(f"{label} {live:.1f} {unit} (Plan {plan:.1f})" for label, live, plan, _tol, unit in comparable)
    return {"fits": True, "creation_ms": creation_ms, "reason": f"der Plan passt noch: {summary}"}


def _write_optimization_check(creation_ms, now_utc, reason):
    try:
        tmp_path = OPTIMIZATION_CHECK_PATH + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump({"checkedAtMs": int(now_utc.timestamp() * 1000), "runCreationMs": creation_ms, "reason": reason}, f)
        os.replace(tmp_path, OPTIMIZATION_CHECK_PATH)
    except Exception as e:
        print("[Shyft] Plan-Pruefung konnte nicht gespeichert werden:", repr(e))


def _plan_validated_at_ms(creation_ms):
    "Zeitpunkt (Unix-ms), zu dem der Plan des Laufs creation_ms zuletzt als 'passt noch' bestaetigt wurde (die Optimierung wurde deshalb uebersprungen) - None, wenn nie bzw. fuer einen aelteren Lauf."
    try:
        with open(OPTIMIZATION_CHECK_PATH, "r") as f:
            stored = json.load(f)
        if stored.get("runCreationMs") == creation_ms:
            return int(stored.get("checkedAtMs") or 0) or None
    except Exception:
        pass
    return None


def skip_hourly_optimization_if_plan_fits():
    "True, wenn der stuendliche Lauf keine neue Optimierung anfordern soll, weil der letzte Plan noch passt (siehe Modulkommentar oben); bei jedem Zweifel/Fehler False (dann wird normal optimiert)."
    if is_demo_mode():
        return False
    try:
        config = _read_current_config()
        if config.get("optimizationSkipEnabled", True) is False:
            return False
        now_utc = datetime.now(timezone.utc)
        result = evaluate_optimization_plan_fit(config, now_utc)
    except Exception as e:
        print("[Shyft] Plan-Pruefung fehlgeschlagen, optimiere normal:", repr(e))
        return False
    if not result["fits"]:
        print(f"[Shyft] Neue Optimierung wird angefordert: {result['reason']}.")
        return False
    _write_optimization_check(result["creation_ms"], now_utc, result["reason"])
    print(f"[Shyft] Optimierung übersprungen: {result['reason']}.")
    return True


# ============================================================================
# Ausnahme: neue Day-ahead-Preise. Bei den dynamischen Tarifen (Energy-Charts) kommen die Preise des Folgetags am fruehen Nachmittag. Die
# stuendlichen Laeufe um 13:55, 14:55 und 15:55 (also rund um 14, 15 und 16 Uhr) fragen Energy-Charts in jedem Fall neu ab (ohne Cache), sofern der
# letzte Optimierungslauf noch keine Preise des Folgetags kannte. Gibt es neue, wird sofort neu optimiert - auch wenn der Plan sonst noch
# passen wuerde (siehe skip_hourly_optimization_if_plan_fits).
# ============================================================================
DAY_AHEAD_CHECK_WINDOW_START = (13, 30)
DAY_AHEAD_CHECK_WINDOW_END = (16, 30)
OPTIMIZATION_PRICE_STATE_PATH = "/data/optimization_price_state.json"
DYNAMIC_TARIFF_MODES = ("dynamic", "dynamic_variable")


def _record_price_horizon_used(config):
    "Merkt sich, bis zu welcher Stunde echte Energy-Charts-Preise im zuletzt gesendeten Optimierungslauf lagen (nur bei dynamischen Tarifen) - Grundlage fuer day_ahead_prices_newly_available."
    if (config.get("electricityTariffMode") or "fixed") not in DYNAMIC_TARIFF_MODES:
        return
    try:
        prices = _fetch_spot_quarters()
        if not prices:
            return
        tmp_path = OPTIMIZATION_PRICE_STATE_PATH + ".tmp"
        with open(tmp_path, "w") as f:
            json.dump({"awattarMaxMs": max(prices)}, f)
        os.replace(tmp_path, OPTIMIZATION_PRICE_STATE_PATH)
    except Exception as e:
        print("[Shyft] Preis-Stand der Optimierung konnte nicht gespeichert werden:", repr(e))


def day_ahead_prices_newly_available(config, now_local=None):
    """True, wenn die Boerse jetzt Preise des Folgetags liefert, die der letzte Optimierungslauf noch nicht kannte. Nur bei dynamischen Tarifen und nur
    im Zeitfenster DAY_AHEAD_CHECK_WINDOW_START..END (lokale Zeit); dort werden die Boersenpreise in jedem Fall neu abgefragt (kein Cache). Bei jedem Fehler False."""
    if (config.get("electricityTariffMode") or "fixed") not in DYNAMIC_TARIFF_MODES:
        return False
    now_local = now_local or _local_now()
    clock = (now_local.hour, now_local.minute)
    if not (DAY_AHEAD_CHECK_WINDOW_START <= clock < DAY_AHEAD_CHECK_WINDOW_END):
        return False
    try:
        tomorrow_start = (now_local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        prices = _fetch_spot_quarters(force_refresh=True)
        if not prices:
            print("[Shyft] Day-ahead-Abfrage: Energy-Charts liefert keine Preise.")
            return False
        newest = max(prices)
        try:
            with open(OPTIMIZATION_PRICE_STATE_PATH, "r") as f:
                used = int(json.load(f).get("awattarMaxMs") or 0)
        except Exception:
            used = 0
        if newest >= int(tomorrow_start.timestamp() * 1000) and newest > used:
            print(f"[Shyft] Neue Day-ahead-Preise von Energy-Charts (bis {datetime.fromtimestamp(newest / 1000, tz=timezone.utc).isoformat()}).")
            return True
        print("[Shyft] Day-ahead-Abfrage: noch keine neuen Preise für den Folgetag.")
    except Exception as e:
        print("[Shyft] Day-ahead-Abfrage fehlgeschlagen:", repr(e))
    return False


def sync_sensors_periodically():
    with app.app_context():
        if not is_demo_mode():
            try:
                new_prices = day_ahead_prices_newly_available(_read_current_config())
            except Exception as e:
                print("[Shyft] Day-ahead-Prüfung fehlgeschlagen:", repr(e))
                new_prices = False
            if new_prices:
                sync_site_data()
                return
        if skip_hourly_optimization_if_plan_fits():
            return
        sync_site_data()

# Nach einer Aenderung der Konfiguration wird 3 Minuten gewartet (weitere Aenderungen setzen die Frist zurueck), dann einmal
# neu optimiert - unabhaengig davon, ob der letzte Plan noch passen wuerde (skip_hourly_optimization_if_plan_fits).
CONFIG_CHANGE_REOPTIMIZE_DELAY_SECONDS = 3 * 60
_config_reoptimize_timer = None
_config_reoptimize_lock = threading.Lock()


def _run_config_change_reoptimization():
    global _config_reoptimize_timer
    with _config_reoptimize_lock:
        _config_reoptimize_timer = None
    with app.app_context():
        try:
            print("[Shyft] Konfiguration wurde geändert - stosse Neu-Optimierung an.")
            sync_site_data()
        except Exception as e:
            print("[Shyft] Neu-Optimierung nach Konfigurationsänderung fehlgeschlagen:", repr(e))


def schedule_optimization_after_config_change():
    "Plant (bzw. verschiebt) die Neu-Optimierung CONFIG_CHANGE_REOPTIMIZE_DELAY_SECONDS nach der letzten Konfigurationsänderung."
    global _config_reoptimize_timer
    with _config_reoptimize_lock:
        if _config_reoptimize_timer is not None:
            _config_reoptimize_timer.cancel()
        _config_reoptimize_timer = threading.Timer(CONFIG_CHANGE_REOPTIMIZE_DELAY_SECONDS, _run_config_change_reoptimization)
        _config_reoptimize_timer.daemon = True
        _config_reoptimize_timer.start()


def sync_pv_history_periodically():
    with app.app_context():
        sync_pv_history()

def process_shyft_actions_periodically():
    with app.app_context():
        process_shyft_actions()


# Eine Batterie-Aktion, deren Start/Ende fehlschlug (z.B. Integration zum Wechselrichter kurz "unavailable"), wird in den
# ersten BATTERY_ACTION_RETRY_WINDOW_SECONDS nach dem ersten Fehler alle BATTERY_ACTION_RETRY_INTERVAL_SECONDS erneut
# versucht - danach nur noch im normalen 15-Minuten-Poll (der bis zum Ende der Aktion ebenfalls weiter versucht).
BATTERY_ACTION_RETRY_INTERVAL_SECONDS = 30
BATTERY_ACTION_RETRY_WINDOW_SECONDS = 15 * 60
BATTERY_ACTION_NAMES = (BATTERY_GRID_CHARGE_ACTION_NAME, BATTERY_DISCHARGE_SHIFT_ACTION_NAME, BATTERY_CHARGE_SHIFT_ACTION_NAME)


def _battery_retry_due(actions, now_ms):
    "True, wenn mindestens eine Batterie-Aktion in einem Fehlerzustand (Start bzw. Ende fehlgeschlagen) ist, dessen erster Fehler hoechstens BATTERY_ACTION_RETRY_WINDOW_SECONDS zurueckliegt."
    for action in actions:
        if action.get("Action Name") not in BATTERY_ACTION_NAMES:
            continue
        if action.get("Execution Status") not in ("no, error", "yes, not finished"):
            continue
        first_error = action.get("Error First At")
        if first_error is not None and now_ms - first_error <= BATTERY_ACTION_RETRY_WINDOW_SECONDS * 1000:
            return True
    return False


def retry_failed_battery_actions():
    "Stoesst process_shyft_actions an, solange eine Batterie-Aktion im Wiederholungsfenster steht (siehe BATTERY_ACTION_RETRY_*): process_shyft_actions versucht fehlgeschlagene Starts/Enden ohnehin immer wieder (sie sind nicht als erledigt vorgemerkt)."
    if is_demo_mode():
        return
    if _battery_retry_due(_read_computed_actions(), time.time() * 1000):
        process_shyft_actions(blocking=False)


def retry_failed_battery_actions_periodically():
    with app.app_context():
        retry_failed_battery_actions()


# ============================================================================
# Watchdog fuer "Batterie-Entladen verschieben" (Nutzer-Vorgabe, nach 01.11.2026 05:16: der Wechselrichter setzte
# Entladeleistung und Command-Timeout von sich aus zurueck, die Batterie entlud sich trotz laufender Aktion, ohne
# Eintrag im Log). Waehrend die Aktion am Geraet laeuft, wird die Entladeleistung ueberwacht - sofort per Live-
# Watcher (Zustandsaenderung der Entitaet, mit kurzer Bestaetigungs-Wartezeit) und zusaetzlich alle
# BATTERY_WATCHDOG_INTERVAL_SECONDS. Weicht sie von 0 W ab, werden die Startbefehle der Aktion erneut gesendet
# (inkl. Command-Timeout) und ein Eintrag im Log der Aktion gesetzt. Gelingt das, gilt die Aktion weiterhin als
# erfolgreich; misslingt es, wird sie als fehlerhaft markiert. Push-Benachrichtigung ueber notify_action_event
# (is_error=True, also wenn "Aktionen starten / beenden" - alle oder nur bei Fehlern - eingeschaltet ist).
# ============================================================================
BATTERY_WATCHDOG_INTERVAL_SECONDS = 60
BATTERY_WATCHDOG_CONFIRM_SECONDS = 20       # Live-Watcher: so lange warten, ob die Abweichung bestehen bleibt
BATTERY_WATCHDOG_START_GRACE_SECONDS = 60   # nach dem Start der Aktion
BATTERY_WATCHDOG_END_MARGIN_SECONDS = 90    # vor dem geplanten Ende (Stundenwechsel setzt den Ruhewert)
BATTERY_WATCHDOG_QUIET_SECONDS = 90         # nach einem eigenen Schreibvorgang (Beenden/Abloesen/Start)
BATTERY_WATCHDOG_MIN_REPEAT_SECONDS = 300   # hoechstens so oft je Aktion erneut senden
_battery_watchdog_lock = threading.Lock()


def _battery_watchdog_target_action(config, now_ms):
    "Die laufende 'Batterie-Entladen verschieben'-Aktion, die der Watchdog gerade ueberwachen darf - sonst None."
    if _battery_control_variant(config, "battery_discharge_shift") != "direct":
        return None
    if not is_action_type_enabled(config, BATTERY_DISCHARGE_SHIFT_ACTION_NAME):
        return None
    action = _active_computed_action(_read_computed_actions(), BATTERY_DISCHARGE_SHIFT_ACTION_NAME)
    if action is None or action.get("Execution Status") != "yes, started" or action.get("_dischargeShiftHeld"):
        return None
    start, end = action.get("Date Start"), action.get("Date End")
    if start is not None and now_ms - start < BATTERY_WATCHDOG_START_GRACE_SECONDS * 1000:
        return None
    if end is not None and end - now_ms < BATTERY_WATCHDOG_END_MARGIN_SECONDS * 1000:
        return None
    last = action.get("_watchdogLastAt")
    if last is not None and now_ms - last < BATTERY_WATCHDOG_MIN_REPEAT_SECONDS * 1000:
        return None
    return action


def check_battery_discharge_shift_watchdog():
    """Prueft einmal, ob die laufende 'Batterie-Entladen verschieben'-Aktion am Geraet noch wirkt (Entladeleistung
    0 W), und sendet die Startbefehle sonst erneut (siehe Modulkommentar oben). Gibt True zurueck, wenn eine
    Abweichung erkannt und behandelt wurde."""
    if is_demo_mode():
        return False
    if not _battery_watchdog_lock.acquire(blocking=False):
        return False  # laeuft schon (Live-Watcher und Intervall gleichzeitig)
    try:
        with _battery_write_activity_lock:
            busy = _battery_write_activity["busy"]
            last_write = _battery_write_activity["last_end"]
        if busy or time.time() - last_write < BATTERY_WATCHDOG_QUIET_SECONDS:
            return False
        config = _read_current_config()
        now_ms = int(time.time() * 1000)
        action = _battery_watchdog_target_action(config, now_ms)
        if action is None:
            return False
        live_kw = _read_mapped_numeric(config, "battery_discharge_limit_current")
        if live_kw is None or abs(live_kw) <= BATTERY_DEVIATION_TOLERANCE_KW:
            return False

        live_w = round(live_kw * 1000)
        print(f"[Shyft] Watchdog 'Batterie-Entladen verschieben': Entladeleistung steht auf {live_w} W statt 0 W - "
              f"Befehle werden erneut gesendet (Aktion {action.get('_id')}).")
        action["_watchdogLastAt"] = now_ms
        _update_computed_action(action)

        error = None
        try:
            execute_battery_direct("battery_discharge_shift", "Watchdog", 0, config, notify_on_failure=False)
        except Exception as e:
            error = str(e) or repr(e)

        # Frisch lesen: waehrend der (bis zu 2 Minuten langen) Wiederholversuche kann ein Poll die Aktion geaendert haben.
        fresh = next((a for a in _read_computed_actions() if a.get("_id") == action.get("_id")), None) or action
        fresh["_watchdogLastAt"] = now_ms
        if error is None:
            _append_action_log(fresh, f"Watchdog: Entladeleistung stand auf {live_w} W statt 0 W – Befehle erneut gesendet, "
                                      f"Wert wieder übernommen.")
            verb = "Abweichung erkannt, Befehle erneut gesendet"
        else:
            reason = error.strip().rstrip(".") + "."
            _append_action_log(fresh, f"Watchdog: Entladeleistung stand auf {live_w} W statt 0 W – erneutes Senden "
                                      f"fehlgeschlagen. Grund: {reason}")
            fresh["Had Error"] = True
            verb = "Abweichung erkannt, erneutes Senden fehlgeschlagen"
        _update_computed_action(fresh)
        notify_action_event(config, fresh, verb, is_error=True)
        return True
    finally:
        _battery_watchdog_lock.release()


def check_battery_discharge_shift_watchdog_periodically():
    with app.app_context():
        try:
            check_battery_discharge_shift_watchdog()
        except Exception as e:
            print("[Shyft] Watchdog 'Batterie-Entladen verschieben' fehlgeschlagen:", repr(e))


def _on_battery_discharge_limit_live_update(entity_id, old_state, new_state):
    "Reagiert auf eine Aenderung der Entladeleistungs-Entitaet: nach BATTERY_WATCHDOG_CONFIRM_SECONDS pruefen (eigener Thread, der Live-Watcher wird nicht blockiert)."
    def delayed():
        time.sleep(BATTERY_WATCHDOG_CONFIRM_SECONDS)
        check_battery_discharge_shift_watchdog_periodically()
    threading.Thread(target=delayed, daemon=True, name="battery-discharge-watchdog").start()

def run_hourly_action_transition_periodically():
    with app.app_context():
        run_hourly_action_transition()

def sync_dashboard_chart_data_periodically():
    with app.app_context():
        sync_dashboard_chart_data()

def sync_car_presence_log_periodically():
    with app.app_context():
        sync_car_presence_log()

def run_pv_surplus_charging_tick_periodically():
    with app.app_context():
        run_pv_surplus_charging_tick()

def maybe_detect_battery_flow_sign_convention_periodically():
    with app.app_context():
        maybe_detect_battery_flow_sign_convention()

def maybe_compute_hw_soc_min_periodically():
    with app.app_context():
        maybe_compute_hw_soc_min()

def fetch_weather_forecast_periodically():
    with app.app_context():
        fetch_weather_forecast()

def push_pv_forecast_sensor_periodically():
    with app.app_context():
        push_pv_forecast_sensor()

def push_effective_price_sensor_periodically():
    with app.app_context():
        push_effective_price_sensor()

def calibrate_pv_forecast_periodically():
    with app.app_context():
        calibrate_pv_forecast()


# Live-Reaktion via Websocket (siehe live_entity_watcher.py) - ergaenzt, ersetzt aber nicht die
# obigen Cron-Jobs (sync_car_presence_log_periodically, run_pv_surplus_charging_tick_periodically),
# die als Sicherheitsnetz weiterlaufen, falls die Websocket-Verbindung mal laenger steht.
PV_SURPLUS_LIVE_UPDATE_THRESHOLD_KW = 0.1
_last_live_grid_kw = {"value": None}


def _on_grid_power_live_update(entity_id, old_state, new_state):
    """Reagiert auf jede Aenderung EINES der konfigurierten Netz-Sensoren (Wechselrichter UND/ODER
    'Strom'-Kachel, siehe _grid_power_entity_ids/read_grid_power_kw), sobald sich der daraus
    ermittelte Wert um mindestens PV_SURPLUS_LIVE_UPDATE_THRESHOLD_KW vom letzten verarbeiteten Wert
    unterscheidet - fuer Sensoren, die alle paar Sekunden aktualisieren, statt auf den naechsten
    5-Minuten-Tick zu warten. Liest bewusst NICHT direkt aus dem uebergebenen new_state (das waere
    nur EIN Sensor) - stattdessen immer read_grid_power_kw() neu, damit bei mehreren konfigurierten
    Quellen konsistent der aktuellste Wert ueber alle verwendet wird, unabhaengig davon, welcher
    einzelne Sensor gerade den Trigger ausgeloest hat."""
    with app.app_context():
        config = _read_current_config()
        new_kw = read_grid_power_kw(config)
        if new_kw is None:
            return
        last_kw = _last_live_grid_kw["value"]
        _last_live_grid_kw["value"] = new_kw
        if last_kw is not None and abs(new_kw - last_kw) < PV_SURPLUS_LIVE_UPDATE_THRESHOLD_KW:
            return
        try:
            run_pv_surplus_charging_tick()
        except Exception as e:
            print("[Shyft] Live-getriggerter PV-Ueberschuss-Tick fehlgeschlagen:", repr(e))


def _on_wallbox_state_live_update(entity_id, old_state, new_state):
    "Reagiert sofort auf einen geaenderten Wallbox-Verbindungsstatus: loggt ihn fuer die Anwesenheitsprognose (die aktuelle Stunde spiegelt beim naechsten Abruf ohnehin den Live-Status, aber ein sofortiger Log-Eintrag verbessert die Verweildauer-Genauigkeit fuer die Sicherheitsheuristik), wertet die PV-Ueberschuss-Regelung neu aus (z.B. sofortiger Stopp statt bis zu 5 Minuten Verzoegerung, wenn das Auto gerade abgesteckt wurde) und stoesst bei JEDEM Wechsel von 'kann laden' auf 'kann nicht laden' oder umgekehrt (siehe classify_wallbox_connection_state) eine volle Neu-Optimierung an (derselbe Sync wie der 'Optimierung anstoßen'-Button, siehe sync_site_data) - der Optimierer bekommt so sofort den neuen Auto-Status samt aktualisierter Anwesenheitsprognose, statt bis zu einer Stunde auf den naechsten stuendlichen Sync zu warten."
    with app.app_context():
        try:
            sync_car_presence_log()
        except Exception as e:
            print("[Shyft] Live-getriggertes Anwesenheits-Log fehlgeschlagen:", repr(e))
        try:
            run_pv_surplus_charging_tick()
        except Exception as e:
            print("[Shyft] Live-getriggerter PV-Ueberschuss-Tick (Wallbox-Aenderung) fehlgeschlagen:", repr(e))
        try:
            config = _read_current_config()
            was_chargeable = classify_wallbox_connection_state((old_state or {}).get("state"), config)
            is_chargeable = classify_wallbox_connection_state((new_state or {}).get("state"), config)
            if is_chargeable is True and was_chargeable is not True:
                print("[Shyft] Wallbox: 'Auto kann jetzt laden' - stosse Neu-Optimierung an.")
                sync_site_data()
            elif is_chargeable is False and was_chargeable is not False:
                print("[Shyft] Wallbox: 'Auto kann nicht mehr laden' - stosse Neu-Optimierung an.")
                sync_site_data()
        except Exception as e:
            print("[Shyft] Live-getriggerte Neu-Optimierung (Wallbox-Statuswechsel) fehlgeschlagen:", repr(e))


def _on_battery_soc_live_update(entity_id, old_state, new_state):
    "Reagiert sofort auf eine Aenderung des Heimspeicher-SOC-Sensors: prueft, ob eine aufgeschobene 'Batterie-Entladen verschieben'-Aktion jetzt (Speicher unter BATTERY_DISCHARGE_SHIFT_HOLD_SOC_PCT gefallen) wirklich gestartet werden soll, statt bis zum naechsten 15-Minuten-Poll von process_shyft_actions zu warten (siehe _apply_battery_discharge_shift_hold)."
    with app.app_context():
        try:
            _recheck_battery_discharge_shift_hold()
        except Exception as e:
            print("[Shyft] Live-getriggerte Pruefung 'Batterie-Entladen verschieben' fehlgeschlagen:", repr(e))


live_entity_watcher.register("photovoltaic_powerflow_grid", _on_grid_power_live_update)
live_entity_watcher.register("electricity_grid_power_sensors", _on_grid_power_live_update)
live_entity_watcher.register("photovoltaic_powerflow_grid" + power_sensors.ADDITIONAL_SUFFIX, _on_grid_power_live_update)
def _on_car_home_live_update(entity_id, old_state, new_state):
    """Reagiert sofort auf einen Wechsel des optionalen Sensors "Auto - Zuhause?": kommt das Auto nach Hause (-> "Zuhause") und ist nicht
    eingesteckt, geht SOFORT (ohne Wartezeit - lieber zu frueh als zu spaet) die Ankuendigung geplanter Ladevorgaenge raus, die bisher wegen
    "Auto abwesend" unterdrueckt wurde. Da sich die Prognose mit dem Zustand "zu Hause" aendert (siehe compute_car_presence_forecast), folgt bei
    nicht eingestecktem Auto eine Neu-Optimierung; neu dadurch geplante Ladungen werden danach noch angekuendigt (siehe update_charge_announcements)."""
    with app.app_context():
        was_home = classify_car_home_state((old_state or {}).get("state"))
        is_home = classify_car_home_state((new_state or {}).get("state"))
        if is_home is None or is_home == was_home:
            return
        try:
            config = _read_current_config()
            if is_home:
                _charge_announcement_arrival["until"] = time.time() + CHARGE_ANNOUNCEMENT_ARRIVAL_WINDOW_SECONDS
                announce_planned_charges(config, reason="Ankunft")
            wallbox_entity = (config.get("sensorMappings") or {}).get("wallbox_plugged", "")
            plugged = None
            if wallbox_entity:
                plugged = classify_wallbox_connection_state(homeassistant_adapter.load_entity_state(wallbox_entity).state, config)
            if plugged is not True:
                print(f"[Shyft] Auto: '{'Zuhause' if is_home else 'Abwesend'}' - stosse Neu-Optimierung an.")
                sync_site_data()
        except Exception as e:
            print("[Shyft] Live-getriggerte Behandlung des Sensors 'Auto - Zuhause?' fehlgeschlagen:", repr(e))


live_entity_watcher.register("wallbox_plugged", _on_wallbox_state_live_update)
live_entity_watcher.register("electronicvehicle_home", _on_car_home_live_update)
live_entity_watcher.register("battery_state_of_charge", _on_battery_soc_live_update)
live_entity_watcher.register("battery_discharge_limit_current", _on_battery_discharge_limit_live_update)


scheduler = BackgroundScheduler()
scheduler.add_job(sync_sensors_periodically, 'cron', minute="55")
scheduler.add_job(sync_pv_history_periodically, 'cron', hour="21", minute="0")
# same tick as process_shyft_actions_periodically's on-the-hour run, but only hourly - the
# Dashboard tab's chart data doesn't change more often than that
scheduler.add_job(sync_dashboard_chart_data_periodically, 'cron', minute="0")
# Der Optimierer braucht laenger als die Minuten zwischen Absenden (:55) und Stundenwechsel - ein Lauf
# ist oft erst um :05 (oder spaeter) fertig und wird vom Warte-Poll (siehe OPTIMIZER_WAIT_POLL_DELAYS_MINUTES)
# knapp verpasst. Ohne diese Nachholer kaeme er erst zum naechsten vollen Stundenwechsel im Dashboard an.
scheduler.add_job(sync_dashboard_chart_data_periodically, 'cron', minute="5,10,15,20,30")
# einmal kurz nach dem Start nachholen, was waehrend eines Neustarts/Updates verpasst wurde
scheduler.add_job(sync_dashboard_chart_data_periodically, 'date', run_date=datetime.now(timezone.utc) + timedelta(seconds=75))
# on the hour and every 15 min after - actions can be created mid-hour for the current hour
# and start immediately, so a coarser schedule would miss those until the next hour
scheduler.add_job(process_shyft_actions_periodically, 'cron', minute="0,15,30,45")
# Ankuendigung geplanter Ladevorgaenge: stuendlich pruefen, gesendet wird nur um 6 und 18 Uhr lokaler Zeit (siehe announce_planned_charges_periodically)
scheduler.add_job(announce_planned_charges_periodically, 'cron', minute="0")
# Allgemeiner Beenden/Starten/Verlaengern-Mechanismus, siehe run_hourly_action_transition - zur vollen Stunde UND alle 15 Minuten: Aktionen mit
# verschobenem Start/Ende (Warmwasser) und geteilte Heizungs-Stunden (Preissprung innerhalb der Stunde) beginnen/enden zu Viertelstunden
scheduler.add_job(run_hourly_action_transition_periodically, 'cron', minute="0,15,30,45")
scheduler.add_job(retry_failed_battery_actions_periodically, 'interval', seconds=BATTERY_ACTION_RETRY_INTERVAL_SECONDS, max_instances=1, coalesce=True)
scheduler.add_job(check_battery_discharge_shift_watchdog_periodically, 'interval', seconds=BATTERY_WATCHDOG_INTERVAL_SECONDS, max_instances=1, coalesce=True)
scheduler.add_job(monitor_ev_charging_periodically, 'interval', seconds=EV_CHARGE_CHECK_INTERVAL_SECONDS, max_instances=1, coalesce=True)
scheduler.add_job(run_ev_reserve_charging_periodically, 'interval', seconds=EV_CHARGE_CHECK_INTERVAL_SECONDS, max_instances=1, coalesce=True)
# Energie-Archiv (Analyse-Tab): 3 Minuten nach der Stunde, damit der frische Optimierungslauf von
# sync_dashboard_chart_data_periodically (Minute 0) den letzten Plan-Beitrag der GERADE
# abgelaufenen Stunde schon abgegeben hat, bevor sie hier abgeschlossen wird (siehe
# finalize_completed_hour_periodically/energy_archive.finalize_hour).
scheduler.add_job(finalize_completed_hour_periodically, 'cron', minute="3")
scheduler.add_job(backfill_pv_forecast_accuracy, "date", run_date=datetime.now(timezone.utc) + timedelta(seconds=150))
scheduler.add_job(refresh_input_csv_health_if_problem_active, 'interval', minutes=5)
scheduler.add_job(update_base_load_periodically, 'cron', minute="7", next_run_time=datetime.now(timezone.utc) + timedelta(seconds=120))
scheduler.add_job(backfill_household_usage_periodically, 'interval', minutes=30, next_run_time=datetime.now(timezone.utc) + timedelta(seconds=90))
# Sensor-Zuordnungen mit plausiblem Wert als Community-Vorschlag melden (Kacheln ohne Aktionstest, siehe report_plausible_sensor_suggestions) -
# kurz nach dem Start und danach alle 6 Stunden; schon gemeldete Zuordnungen werden uebersprungen, der Lauf kostet dann nur einen HA-Abruf.
scheduler.add_job(report_plausible_sensor_suggestions, 'cron', hour="*/6", minute="25", max_instances=1, coalesce=True,
                  next_run_time=datetime.now(timezone.utc) + timedelta(seconds=240))
# on the hour, alongside the other hourly syncs - one snapshot per hour is exactly the
# resolution the Anwesenheitsprognose needs (see compute_car_presence_forecast)
scheduler.add_job(sync_car_presence_log_periodically, 'cron', minute="0")
# PV-Überschussladen-Regelkreis - alle 5 Minuten, siehe run_pv_surplus_charging_tick
scheduler.add_job(run_pv_surplus_charging_tick_periodically, 'interval', minutes=5)
# einmal taeglich erneut versuchen, solange noch keine Batterie-Vorzeichen-Konvention erkannt
# wurde (siehe maybe_detect_battery_flow_sign_convention) - z.B. weil bei der Ersteinrichtung noch
# nicht genug Lade-/Entladewechsel in der Historie vorlagen
scheduler.add_job(maybe_detect_battery_flow_sign_convention_periodically, 'cron', hour="3", minute="30")
# hw_soc_min taeglich neu aus der juengsten Solltemperatur-Historie ableiten (siehe
# compute_hw_soc_min) - haelt sich an echte, langsam driftende Nutzer-Anpassungen, ohne bei jedem
# Tick neu zu rechnen; das Sicherheits-Gate darin verhindert ein Uebernehmen waehrend eine
# fehlgeschlagene Rueckstellung noch als aktives Problem gemeldet ist.
scheduler.add_job(maybe_compute_hw_soc_min_periodically, 'cron', hour="3", minute="45")
# open-meteo-Wetterprognose alle 3h holen (Minute 2, kurz nach den ueblichen Modell-Publikationen);
# die m2-Kalibrierung der PV-Prognose laeuft taeglich um 22:00 lokal (siehe pv_forecast.py)
scheduler.add_job(fetch_weather_forecast_periodically, 'cron', hour="*/3", minute="2")
scheduler.add_job(calibrate_pv_forecast_periodically, 'cron', hour="22", minute="0")
# haelt den gepushten PV-Prognose-Sensor (siehe push_pv_forecast_sensor) auch zwischen den
# 3-stuendlichen Wetter-Abrufen stundenaktuell - der State soll immer die JETZT laufende Stunde
# zeigen, nicht bis zu 3h alt sein.
scheduler.add_job(push_pv_forecast_sensor_periodically, 'cron', minute="0")
# Strompreis-Sensor (siehe push_effective_price_sensor) zum Stundenwechsel auf die neue laufende Stunde weiterschieben -
# frische Optimierungslaeufe pushen zusaetzlich direkt aus _write_dashboard_cache.
scheduler.add_job(push_effective_price_sensor_periodically, 'cron', minute="0", second="5")
# Bubbles Strompreisprognose wird dort um 05:59 und 17:59 (Europe/Berlin) aktualisiert - das Add-on holt sie einige Minuten danach (ohne Wiederholung:
# ist sie unveraendert, faellt der Lauf aus), damit es zweimal taeglich den aktuellsten Stand hat (siehe refresh_bubble_price_prediction).
for _refresh_hour, _refresh_minute in BUBBLE_PRICE_PREDICTION_REFRESH_TIMES:
    scheduler.add_job(refresh_bubble_price_prediction_periodically, 'cron', hour=_refresh_hour, minute=_refresh_minute,
                      timezone=BUBBLE_PRICE_PREDICTION_REFRESH_TIMEZONE)
scheduler.start()


if __name__ == "__main__":
    try:
        get_ha_timezone()  # Zeitzone frueh laden, damit auch die Startzeilen in lokaler Zeit stehen
    except Exception:
        pass
    print(f"[Shyft] Add-on-Version {VERSION}")
    try:
        with open(OPTIONS_PATH, "r") as f:
            options = json.load(f)
            SHYFT_ACCESS_KEY = options.get("shyft_access_key", SHYFT_ACCESS_KEY)
            DETAILED_LOGGING = options.get("detailed_logging", DETAILED_LOGGING)
        if not os.path.exists(CONFIG_PATH):
            print("File does not exists")
            shutil.copy("www/defaultShyftConfig.json", CONFIG_PATH)
        else:
            print("File does already exists. nothing was copied")  ##

    except Exception as e:
        print("Failed to load config from options.json:", e)

    # set_access_key statt bubble_token/development_mode einzeln zu setzen: die Umgebung (Prod/Test)
    # ergibt sich allein aus einem evtl. DEV_ACCESS_KEY_PREFIX-Praefix im Schluessel selbst (siehe
    # constants.py) - es gibt bewusst keine eigene development_mode-Konfigurationsoption mehr, die
    # jeder Nutzer in der Addon-Konfiguration haette umschalten koennen.
    shyft_adapter.set_access_key(SHYFT_ACCESS_KEY)
    shyft_adapter.detailed_logging = DETAILED_LOGGING;

    homeassistant_adapter.detailed_logging = DETAILED_LOGGING
    print("TOKEN FOR HAOS_API", mask_secret(SUPERVISOR_TOKEN))
    print("Loaded SHYFT_ACCESS_KEY:", mask_secret(SHYFT_ACCESS_KEY), "- Testumgebung" if shyft_adapter.development_mode else "- Produktivumgebung")
    print("Detailed logging:", DETAILED_LOGGING)

    try:
        sync_all_auto_managed_scripts()
    except Exception as e:
        print("Failed to sync auto-managed scripts at startup:", repr(e))

    try:
        sync_dashboard_chart_data()
    except Exception as e:
        print("Failed to sync dashboard chart data at startup:", repr(e))

    try:
        push_effective_price_sensor()
    except Exception as e:
        print("Failed to push effective price sensor at startup:", repr(e))

    log_cached_plan_diagnostic()

    try:
        resume_pending_optimizer_wait_if_any()
    except Exception as e:
        print("Failed to resume pending optimizer wait at startup:", repr(e))

    try:
        sync_car_presence_log()
    except Exception as e:
        print("Failed to sync car presence log at startup:", repr(e))

    try:
        run_pv_surplus_charging_tick()
    except Exception as e:
        print("Failed to run PV-Überschussladen tick at startup:", repr(e))

    try:
        maybe_detect_battery_flow_sign_convention()
    except Exception as e:
        print("Failed to detect battery flow sign convention at startup:", repr(e))

    try:
        maybe_compute_hw_soc_min()
    except Exception as e:
        print("Failed to compute hw_soc_min at startup:", repr(e))

    try:
        # damit das Dashboard sofort eine Wetterprognose zeigen kann, auch bevor der erste
        # 3h-Cron-Lauf greift (siehe pv_forecast.py)
        fetch_weather_forecast()
    except Exception as e:
        print("Failed to fetch weather forecast at startup:", repr(e))

    try:
        # Self-Heal: PV-Sensor zugeordnet, aber noch keine m2-Kalibrierung vorhanden (z.B. weil der
        # Sensor schon vor Einfuehrung der PV-Prognose konfiguriert war, oder die Datei verloren
        # ging) -> einmalig aus der Historie kalibrieren, statt bis 22:00 zu warten.
        if _pv_sensor_configured() and not pv_forecast.is_calibrated():
            print("[Shyft] Keine PV-Kalibrierung vorhanden - einmalige Erstkalibrierung aus der Historie.")
            calibrate_pv_forecast(from_default=True)
    except Exception as e:
        print("Failed to run initial PV forecast calibration at startup:", repr(e))

    try:
        # Self-Heal fuer Addon-Neustarts (z.B. durch ein Update - auto_update ist an, ein Neustart
        # kann also jederzeit mitten in einer laufenden Stunde passieren): process_shyft_actions/
        # run_hourly_action_transition liefen bisher nur ueber ihren Cron (alle 15 Min. bzw. zur
        # vollen Stunde, siehe scheduler.add_job oben) - eine Aktion, deren "Date End" waehrend der
        # Downtime verstrichen ist, bliebe bis zu 15 bzw. 60 Minuten lang faelschlich "aktiv"
        # stehen (Geraet liefe unnoetig weiter). Einmal sofort ausfuehren schliesst das direkt beim
        # Hochfahren - beide Funktionen sind bereits idempotent/restart-sicher (persistierte
        # startedShyftActionIds/endedShyftActionIds), ein zusaetzlicher Aufruf hier ist also
        # gefahrlos, auch wenn der naechste Cron-Tick kurz danach ohnehin dasselbe pruefen wuerde.
        process_shyft_actions()
        run_hourly_action_transition()
    except Exception as e:
        print("Failed to reconcile shyft actions at startup:", repr(e))

    try:
        _reconcile_orphaned_sensor_problems()
    except Exception as e:
        print("Failed to reconcile orphaned sensor problems at startup:", repr(e))

    try:
        _migrate_battery_pv_surplus_charge_limit()
    except Exception as e:
        print("Failed to migrate battery pv-surplus charge limit at startup:", repr(e))

    try:
        _migrate_ev_charge_rule()
    except Exception as e:
        print("Failed to migrate ev charge rule at startup:", repr(e))

    live_entity_watcher.start()

    app.run(host="0.0.0.0", port=8080)
