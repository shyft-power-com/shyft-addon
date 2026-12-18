from homeassistant_adapter import HomeAssistantAdapter
from shyft_adapter import ShyftAdapter
from constants import CONFIG_PATH
import power_sensors

import json
import math
import re
from datetime import datetime, timedelta

LIST_OF_SENSORS = {
    "photovoltaic_powerflow_pv": "PV - PowerFlow PV",
    "photovoltaic_powerflow_load": "PV - PowerFlow Load",
    "photovoltaic_powerflow_grid": "PV - PowerFlow Grid",
    "photovoltaic_powerflow_battery": "PV - PowerFlow Battery",
    "battery_storage_command_mode": "B - Storage Command Mode",
    "battery_state_of_charge": "B - SOC",
    "battery_charge_limit_current": "B - Charge Limit (current)",
    "battery_discharge_limit_current": "B - Discharge Limit (current)",
    "heatpump_dhw_tank_temp": "HP - DHW Tank Temp",
    "heatpump_dhw_target_temp": "HP - DHW Target Temp",
    "heatpump_dhw_activated": "HP - DHW Activated",
    "heatpump_dhw_on_off": "HP - DHW on/off",
    "heatpump_heating_target_temp_normal": "HP - Heating Target Temp (normal)",
    "heatpump_heating_activated": "HP - Heating Activated",
    "heatpump_current_power_elect": "HP - Current Power (elect)",
    "heatpump_supply_temp_hp": "HP - Supply Temp HP",
    "heatpump_on_off": "HP - On/Off",
    "heatpump_temp_indoor_measured": "HP - Temp Indoor measured",
    "electronicvehicle_state_of_charge": "EV - SOC",
    "wallbox_current_charging_power": "WB - Current Charging Power",
    "wallbox_plugged": "WB - Plugged"
}

# The unit shyft-power expects for each sensor (see the "(in kW)" etc. hints in each sensor's
# tooltip in www/app.js's helpinformation) - sensors without a numeric unit (modes, on/off) are
# intentionally absent here and pass through unconverted.
EXPECTED_UNITS = {
    "photovoltaic_powerflow_pv": "kW",
    "photovoltaic_powerflow_load": "kW",
    "photovoltaic_powerflow_grid": "kW",
    "photovoltaic_powerflow_battery": "kW",
    "battery_state_of_charge": "%",
    "battery_charge_limit_current": "kW",
    "battery_charge_limit_current_pv_surplus": "kW",
    "battery_discharge_limit_current": "kW",
    "heatpump_dhw_tank_temp": "°C",
    "heatpump_dhw_target_temp": "°C",
    "heatpump_heating_target_temp_normal": "°C",
    "heatpump_current_power_elect": "kW",
    "heatpump_supply_temp_hp": "°C",
    "heatpump_temp_indoor_measured": "°C",
    "electronicvehicle_state_of_charge": "%",
    "wallbox_current_charging_power": "kW",
}

# Known (from_unit, to_unit) conversions - extend as new mismatches turn up.
UNIT_CONVERSIONS = {
    ("W", "kW"): lambda value: value / 1000,
    ("Wh", "kWh"): lambda value: value / 1000,
}


EV_SOC_SENSOR_KEY = "electronicvehicle_state_of_charge"
# Zuletzt gueltiger Auto-Ladestand: das Auto meldet im Schlaf/ohne Verbindung oft "unavailable" - dann gilt dieser Wert weiter statt 0 %.
EV_SOC_LAST_VALUE_PATH = "/data/ev_soc_last_value.json"


def _as_finite_number(value):
    "Der Wert als endliche Zahl, sonst None (Text wie 'unavailable', None, NaN, inf)."
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _read_last_ev_soc():
    try:
        with open(EV_SOC_LAST_VALUE_PATH, "r") as f:
            data = json.load(f)
        if _as_finite_number(data.get("state")) is None:
            return None
        return {"state": data["state"], "unit": data.get("unit", "")}
    except Exception:
        return None


def _write_last_ev_soc(state, unit):
    try:
        if _read_last_ev_soc() == {"state": state, "unit": unit}:
            return
        with open(EV_SOC_LAST_VALUE_PATH, "w") as f:
            json.dump({"state": state, "unit": unit}, f)
    except Exception as e:
        print("[Shyft] Letzter Auto-Ladestand konnte nicht gespeichert werden:", repr(e))


def convert_to_expected_unit(key, state, unit):
    "Converts state to the unit shyft-power expects for this sensor (EXPECTED_UNITS), if Home Assistant reports a different, known-convertible unit. Passes through unchanged otherwise."
    expected_unit = EXPECTED_UNITS.get(key)
    if not expected_unit or not unit or unit == expected_unit:
        return state, unit
    convert = UNIT_CONVERSIONS.get((unit, expected_unit))
    if not convert:
        return state, unit
    try:
        return convert(float(state)), expected_unit
    except (TypeError, ValueError):
        return state, unit

# ============================================================================
# Demo-Geraete: synthetische Sensorwerte fuer die Sections, die auf der Konfigurationsseite ein
# Demo-Geraet anbieten (integrationMappings[section] == ["demo"], siehe DEMO_INTEGRATION_ID/
# DEMO_CAPABLE_SECTIONS in app.py, buildIntegrationPicker in www/app.js) - damit Dashboard,
# Energiefluss-Widget und die an shyft-power gesendeten Live-Werte schon vor der ersten echten
# Geraete-Konfiguration etwas Plausibles zeigen, statt leer zu bleiben. "Sonstiger Verbraucher" und
# "Raumtemperatur" haben bewusst kein Demo-Geraet (Letztere hat schon einen eigenen
# Auto-Simulations-Fallback ohne Sensor).
# ============================================================================

DEMO_SECTION_SENSORS = {
    "wechselrichter": ["photovoltaic_powerflow_pv", "photovoltaic_powerflow_load", "photovoltaic_powerflow_grid", "photovoltaic_powerflow_battery"],
    "batterie": ["battery_storage_command_mode", "battery_state_of_charge", "battery_charge_limit_current", "battery_discharge_limit_current"],
    "waermepumpe": ["heatpump_dhw_tank_temp", "heatpump_dhw_target_temp", "heatpump_dhw_activated", "heatpump_dhw_on_off", "heatpump_heating_target_temp_normal", "heatpump_heating_activated", "heatpump_current_power_elect", "heatpump_on_off", "heatpump_supply_temp_hp"],
    "auto": ["electronicvehicle_state_of_charge"],
    "wallbox": ["wallbox_current_charging_power", "wallbox_plugged"],
}

SENSOR_KEY_TO_DEMO_SECTION = {
    sensor_key: section_key
    for section_key, sensor_keys in DEMO_SECTION_SENSORS.items()
    for sensor_key in sensor_keys
}


def is_demo_section(config, section_key):
    'True, wenn integrationMappings[section_key] auf das synthetische Demo-Geraet zeigt (["demo"], siehe DEMO_INTEGRATION_ID in app.py).'
    return config.get("integrationMappings", {}).get(section_key) == ["demo"]


def is_demo_sensor(config, sensor_key):
    "True, wenn sensor_key zu einer Section gehoert, die gerade im Demo-Modus ist."
    section_key = SENSOR_KEY_TO_DEMO_SECTION.get(sensor_key)
    return section_key is not None and is_demo_section(config, section_key)


def _demo_pv_kw(hour_of_day):
    "Grobe Tageslichtkurve statt eines fixen Werts, damit die PV-Leistung im Demo-Modus wenigstens ansatzweise plausibel wirkt: 0 vor 6/nach 20 Uhr, Sinus-Buckel mit Spitze ~3.5 kW um die Mittagszeit."
    if hour_of_day < 6 or hour_of_day > 20:
        return 0.0
    return max(0.0, 3.5 * math.sin((hour_of_day - 6) / 14 * math.pi))


def get_demo_value(sensor_key):
    """Liefert (state, unit) fuer einen Demo-Sensorwert, im selben Format wie ein echter HA-Sensor
    (state als String) - PV/Netz folgen grob der Tageszeit, der Rest sind plausible, weitgehend
    statische Werte. Unit None fuer Werte ohne numerische Einheit (Modi, on/off)."""
    now = datetime.now()
    hour_of_day = now.hour + now.minute / 60
    pv_kw = _demo_pv_kw(hour_of_day)
    demo_household_load_kw = 0.6

    if sensor_key == "photovoltaic_powerflow_pv":
        return f"{pv_kw:.2f}", "kW"
    if sensor_key == "photovoltaic_powerflow_load":
        return f"{demo_household_load_kw:.2f}", "kW"
    if sensor_key == "photovoltaic_powerflow_grid":
        # negativ = Einspeisung (PV-Ueberschuss), positiv = Bezug - wie bei einem echten Netz-Sensor
        return f"{demo_household_load_kw - pv_kw:.2f}", "kW"
    if sensor_key == "photovoltaic_powerflow_battery":
        return "0.00", "kW"
    if sensor_key == "battery_storage_command_mode":
        return "Maximize Self Consumption", None
    if sensor_key == "battery_state_of_charge":
        return "65", "%"
    if sensor_key == "battery_charge_limit_current":
        return "5.0", "kW"
    if sensor_key == "battery_discharge_limit_current":
        return "5.0", "kW"
    if sensor_key == "heatpump_dhw_tank_temp":
        return "52.0", "°C"
    if sensor_key == "heatpump_dhw_target_temp":
        return "48.0", "°C"
    if sensor_key == "heatpump_dhw_activated":
        return "on", None
    if sensor_key == "heatpump_dhw_on_off":
        return "off", None
    if sensor_key == "heatpump_heating_target_temp_normal":
        return "21", "°C"
    if sensor_key == "heatpump_heating_activated":
        return "on", None
    if sensor_key == "heatpump_current_power_elect":
        return "0.9", "kW"
    if sensor_key == "heatpump_on_off":
        return "on", None
    if sensor_key == "heatpump_supply_temp_hp":
        return "35.0", "°C"
    if sensor_key == "electronicvehicle_state_of_charge":
        return "60", "%"
    if sensor_key == "wallbox_current_charging_power":
        return "0.0", "kW"
    if sensor_key == "wallbox_plugged":
        return "disconnected", None
    return None, None


# Bubble's EvBatterySize Option Set only has these discrete steps (see EvBatterySize.java in the
# shyft repo) - carBatteryCapacityKwh is a free-form number, so it gets snapped to the nearest one.
EV_BATTERY_SIZE_OPTIONS_KWH = [10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100]


def snap_to_nearest_ev_battery_option(capacity_kwh):
    "Rounds a raw EV battery capacity (kWh) to the nearest Bubble EvBatterySize option text (e.g. 62 -> '60 kWh')."
    nearest = min(EV_BATTERY_SIZE_OPTIONS_KWH, key=lambda v: abs(v - float(capacity_kwh)))
    return f"{nearest} kWh"


# Lebt hier (statt in app.py, wo es urspruenglich stand) statt umgekehrt zu importieren, damit
# collect_static_config es fuers addon_sensor_data_JSON ("WB - Max Charging Power") mitschicken
# kann, ohne einen Zirkelimport zu app.py zu erzeugen (app.py importiert bereits aus sync_service.py,
# nicht umgekehrt) - app.py importiert diese Funktion jetzt von hier fuer die
# PV-Ueberschussladen-Rueckfalllogik (siehe compute_wallbox_max_kw-Aufrufe dort).
CHARGING_PHASE_VOLTAGE = 230
WALLBOX_MAX_PHASES_DEFAULT = 3
WALLBOX_MAX_CURRENT_AMPS_DEFAULT = 16


HEATING_ROD_SECTION_KEY = "heizstab"


def heating_rod_active(config):
    """Heizstab-Betrieb: die Kachel "Heizstab" hat ein Geraet UND der Schalter "Heizstab steuern" (heatingRodControl) steht auf an.
    Dann uebernimmt der Heizstab die Warmwasserbereitung und die Waermepumpe ist deaktiviert (ihre hinterlegten Werte bleiben
    erhalten). Der Schalter erlaubt den saisonalen Wechsel zurueck zur Waermepumpe, ohne etwas neu einzugeben. Ohne gespeicherten
    Schalter (Altbestand) gilt der fruehere Schluessel heatingRodEnabled, Standard an."""
    if not (config.get("integrationMappings", {}) or {}).get(HEATING_ROD_SECTION_KEY):
        return False
    control = config.get("heatingRodControl")
    if isinstance(control, bool):
        return control
    return config.get("heatingRodEnabled", True) is not False


HEATING_ROD_SWITCH_SENSOR_KEY = "heating_rod_switch"

# Feste "An"/"Aus"-Auswahl statt einer Home-Assistant-Entitaet (Dropdown-Eintraege ganz oben bei "Warmwasserbereitung aktiviert" und
# "Heizung aktiviert"): fuer Nutzer, die den passenden Sensor nicht haben oder nicht finden. Gespeichert als Wert in sensorMappings
# (ohne ":"/"."/Leerzeichen, damit weder _entity_id_from_display_value noch _VALID_ENTITY_ID ihn anfassen).
STATIC_SENSOR_ON = "static_on"
STATIC_SENSOR_OFF = "static_off"


def static_sensor_state(config, sensor_key):
    "'on'/'off', wenn fuer sensor_key eine feste An/Aus-Auswahl hinterlegt ist, sonst None."
    value = ((config.get("sensorMappings", {}) or {}).get(sensor_key) or "")
    if value == STATIC_SENSOR_ON:
        return "on"
    if value == STATIC_SENSOR_OFF:
        return "off"
    return None


# Feste Zahl statt einer Home-Assistant-Entitaet (nur Heizstab): die Warmwasser-Solltemperatur wird durch keine Heizstab-Aktion gesteuert,
# sie darf daher als feste Zahl (20-90 °C) in sensorMappings stehen, z.B. "60" oder "60.5" (keine entity_id: kein Buchstabe, kein Domain-Praefix).
STATIC_NUMBER_SENSOR_KEYS = ("heatpump_dhw_target_temp",)
STATIC_TEMP_MIN_C = 20.0
STATIC_TEMP_MAX_C = 90.0
_STATIC_NUMBER_RE = re.compile(r"^\d+(?:\.\d+)?$")


def is_static_number_value(value):
    "True, wenn der gespeicherte Mapping-Wert eine feste Zahl ('60', '55.5') statt einer entity_id ist."
    return isinstance(value, str) and bool(_STATIC_NUMBER_RE.match(value.strip()))


def static_sensor_number(config, sensor_key):
    """Feste Zahl (float) fuer sensor_key, wenn dort statt einer Entitaet eine Zahl zwischen 20 und 90 hinterlegt ist UND der Heizstab aktiv
    ist (die Waermepumpe nutzt das Feld als echte, beschreibbare Entitaet), sonst None. Zahlen ausserhalb von 20-90 zaehlen als nicht gesetzt."""
    if sensor_key not in STATIC_NUMBER_SENSOR_KEYS or not heating_rod_active(config):
        return None
    value = (config.get("sensorMappings", {}) or {}).get(sensor_key)
    if not is_static_number_value(value):
        return None
    number = float(value)
    return number if STATIC_TEMP_MIN_C <= number <= STATIC_TEMP_MAX_C else None

# Letzter bekannter An/Aus-Zustand von "Warmwassermodus aktiviert?" (heatpump_dhw_activated) - bei "unknown"/"unavailable" gilt dieser Wert
# weiter, nicht automatisch "aus" (siehe resolve_dhw_activated).
DHW_ACTIVATED_LAST_STATE_PATH = "/data/dhw_activated_last_state.json"


def _read_last_dhw_activated():
    "Zuletzt gesehener Zustand (True/False), None wenn noch nie einer gesehen wurde."
    try:
        with open(DHW_ACTIVATED_LAST_STATE_PATH, "r") as f:
            value = json.load(f).get("activated")
        return value if isinstance(value, bool) else None
    except Exception:
        return None


def _write_last_dhw_activated(value):
    try:
        if _read_last_dhw_activated() == value:
            return
        with open(DHW_ACTIVATED_LAST_STATE_PATH, "w") as f:
            json.dump({"activated": value}, f)
    except Exception as e:
        print("[Shyft] Letzter Warmwassermodus-Zustand konnte nicht gespeichert werden:", repr(e))


def resolve_dhw_activated(config, homeassistant_adapter):
    """Ist die Warmwasserbereitung an der Waermepumpe aktiviert? Der Sensor "Warmwassermodus aktiviert?" (heatpump_dhw_activated) ist optional:
    nicht zugeordnet (oder noch nie ein Zustand gesehen) = True. "on" = True, "off" = False (jeweils als letzter bekannter Zustand gemerkt);
    "unknown"/"unavailable"/nicht lesbar = der zuletzt gesehene Zustand, nicht automatisch "aus". Mit aktivem Heizstab (uebernimmt das Warmwasser) und
    im Demo-Modus immer True."""
    if heating_rod_active(config) or is_demo_sensor(config, "heatpump_dhw_activated"):
        return True
    static_state = static_sensor_state(config, "heatpump_dhw_activated")
    if static_state is not None:
        return static_state == "on"
    entity_id = mapped_entity_id(config, "heatpump_dhw_activated")
    if not entity_id:
        return True
    try:
        state = str(homeassistant_adapter.load_entity_state(entity_id).state).strip().lower()
    except Exception:
        state = ""
    if state == "on":
        _write_last_dhw_activated(True)
        return True
    if state == "off":
        _write_last_dhw_activated(False)
        return False
    last = _read_last_dhw_activated()
    return True if last is None else last


def mapped_entity_id(config, sensor_key):
    """Zugeordnete Home-Assistant-Entitaet eines Sensors (leer, wenn nicht zugeordnet). Im Heizstab-Betrieb liefert "heatpump_dhw_on_off"
    ("Heizstab aktiviert") den Schalter aus der Steuerung "Heizstab ein-/ausschalten": das ist dieselbe Entitaet, die Kachel hat dafuer
    kein eigenes Sensorfeld mehr (und eine Zuordnung der Waermepumpe unter demselben Schluessel wird dann nicht benutzt)."""
    mappings = config.get("sensorMappings", {}) or {}
    if sensor_key == "heatpump_dhw_on_off" and heating_rod_active(config):
        switch_entity = mappings.get(HEATING_ROD_SWITCH_SENSOR_KEY)
        if switch_entity:
            return switch_entity
    value = mappings.get(sensor_key, "")
    if sensor_key in STATIC_NUMBER_SENSOR_KEYS and is_static_number_value(value):
        return ""  # feste Zahl, keine Entitaet (siehe static_sensor_number)
    return value


HEATING_ROD_MAX_POWER_KW_DEFAULT = 4.0
HEATING_ROD_MAX_POWER_KW_LIMIT = 30.0
HEATING_ROD_MAX_TEMP_DEFAULT_C = 95
HP_MAX_SUPPLY_TEMP_DEFAULT_C = 55
# Aeltere shyft-Server kennen fuer "HP - Max. Power" nur diese Stufen (elektrische kW -> Optionstext).
_LEGACY_HP_POWER_LABELS = {2: "klein (4 kW)", 3: "mittel (6 kW)", 4: "groß (8 kW)", 6: "sehr groß (12 kW)"}


def heating_rod_power_kw(config):
    """Maximale elektrische Leistung des Heizstabs in kW (freie Eingabe 0 bis 30 kW, Schluessel heatingRodMaxPowerKw). Aeltere
    Konfigurationen hatten die Stufen-Auswahl heatingRodMaxPower (z.B. 'klein (4 kW)') - dann zaehlt deren Zahl. None, wenn nichts lesbar ist."""
    value = config.get("heatingRodMaxPowerKw")
    if value is None or value == "":
        match = re.search(r"\((\d+(?:[.,]\d+)?)\s*kW\)", str(config.get("heatingRodMaxPower") or ""))
        value = match.group(1).replace(",", ".") if match else None
    try:
        kw = float(value)
    except (TypeError, ValueError):
        return None
    return min(max(kw, 0.0), HEATING_ROD_MAX_POWER_KW_LIMIT)


def hp_max_power_electric_kw(config):
    """Maximale ELEKTRISCHE Leistung des aktiven Warmwasser-/Heizgeraets in kW - geht 1:1 als "hp_max_power_kw" an shyft-power (der Server
    rechnet nichts mehr um): Heizstab = eingegebene Leistung (COP 1), Waermepumpe = die Haelfte der thermischen Nennleistung aus der
    Auswahl "Max. thermische Leistung" (z.B. 'klein (4 kW)' -> 2 kW). None, wenn nichts lesbar ist."""
    if heating_rod_active(config):
        return heating_rod_power_kw(config)
    match = re.search(r"\((\d+(?:[.,]\d+)?)\s*kW\)", str(config.get("hpMaxPower") or ""))
    return float(match.group(1).replace(",", ".")) / 2 if match else None


def legacy_hp_power_label(kw):
    "Naechstliegende alte Leistungsstufe (Optionstext) fuer 'HP - Max. Power' - nur fuer shyft-Server, die die freie Heizstab-Leistung noch nicht kennen."
    return _LEGACY_HP_POWER_LABELS[min(_LEGACY_HP_POWER_LABELS, key=lambda electric_kw: abs(electric_kw - kw))]


def dhw_max_temp_c(config):
    "Temperatur-Obergrenze fuer die Warmwasserbereitung (°C) des gerade aktiven Geraets: Heizstab (Standard 95) bzw. Waermepumpe (Standard 55)."
    if heating_rod_active(config):
        return float(config.get("heatingRodMaxTempC") or HEATING_ROD_MAX_TEMP_DEFAULT_C)
    return float(config.get("hpMaxSupplyTempC") or HP_MAX_SUPPLY_TEMP_DEFAULT_C)


def feed_in_limit_kw(config):
    """Maximale Einspeiseleistung (kW) fuer "Einspeisung drosseln" (Solarspitzengesetz, §9 EEG) - der Server-Eingang "LPP"
    (staticConfig, kW, optional). Nur bei aktiviertem Toggle (feedInLimitEnabled) UND gueltigem Wert (Zahl >= 0), sonst None -
    dann wird nichts gesendet."""
    if not config.get("feedInLimitEnabled"):
        return None
    value = config.get("feedInLimitKw")
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        kw = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(kw) or math.isinf(kw) or kw < 0:
        return None
    return round(kw, 3)


def compute_wallbox_max_kw(config):
    """Maximale Ladeleistung der Wallbox (kW), aus den vom Nutzer hinterlegten Wallbox-Eckdaten
    ("Max. Anzahl an Phasen", "Max. Stromstärke (pro Phase)"). Doppelt verwendet: (1) als Obergrenze
    fuer jeden an die Wallbox gesendeten Ziel-kW-Wert in der PV-Ueberschussladen-Rueckfalllogik
    (siehe _run_pv_surplus_charging_tick_impl in app.py) - ohne dieses Cap kann die additive Logik
    dort unbegrenzt weiter aufaddieren und Werte weit jenseits dessen anfordern, was die Wallbox
    ueberhaupt zulaesst (beobachtet: ein Regelkreis, der bis 180A/41kW hochlief und von Easee
    durchgehend mit 400 Bad Request abgelehnt wurde, da das Stromkreislimit dort bei 40A lag); (2)
    als "WB - Max Charging Power" im addon_sensor_data_JSON (siehe collect_static_config), das
    shyft-power serverseitig als ev_charge_rate fuer die Optimierung verwendet."""
    phases = config.get("wallboxMaxPhases") or WALLBOX_MAX_PHASES_DEFAULT
    amps = config.get("wallboxMaxCurrentAmps") or WALLBOX_MAX_CURRENT_AMPS_DEFAULT
    return phases * amps * CHARGING_PHASE_VOLTAGE / 1000


# does the mapping between homeassistant and shyft/ bubble
# Sensoren, bei denen jeder Zustand ausser "off" als "an" gilt (siehe app._read_mapped_bool_on/anything_but_off):
# eine zugeordnete Heizungs-Entitaet (z.B. climate.*) meldet Betriebsmodi wie "auto"/"heat" statt "on".
ANYTHING_BUT_OFF_SENSOR_KEYS = ("heatpump_heating_activated", "heatpump_on_off")


def normalize_mode_to_on_off(sensor_key, value):
    """An shyft-power gehen fuer diese Sensoren nur "on"/"off": ein Betriebsmodus ("auto", "heat", ...) wird zu
    "on", "off" bleibt "off". Werte wie "on"/"unavailable"/"unknown" und alle anderen Sensoren bleiben unveraendert."""
    if sensor_key not in ANYTHING_BUT_OFF_SENSOR_KEYS or not isinstance(value, str):
        return value
    if value.strip().lower() in ("on", "off", "unavailable", "unknown", ""):
        return value
    return "on"


class SyncService:

    def __init__(self,
                 homeassistant_adapter: HomeAssistantAdapter,
                 shyft_adapter: ShyftAdapter,
                 config_path: str = CONFIG_PATH):
        self.homeassistant_adapter = homeassistant_adapter
        self.shyft_adapter = shyft_adapter
        self.config_path = config_path

    def sync_pv_history(self):
        config = self._load_config()
        pv_entity_id = config["sensorMappings"]["photovoltaic_powerflow_pv"]
        calculated_dates = self._calculate_dates(datetime.now())
        end_timestamp: datetime.datetime = calculated_dates["end_timestamp"]
        start_timestamp: datetime.datetime = calculated_dates["start_timestamp"]

        pv_history = self.homeassistant_adapter.load_power_history(pv_entity_id, start_timestamp, end_timestamp)
        return self.shyft_adapter.send_pv_history(pv_history)

    def collect_static_config(self, optimizer_periods_override=None):
        """Builds {Bubble field name: value} from the addon's own config fields (see www/app.js's
        buildHpXyzField/buildBatteryXyz/buildElectricityXyz/... for where each is entered) - the
        staticConfig half of the addon_sensor_data_JSON payload. optimizer_periods_override
        overrides the persisted "Optimization Periods Site" value (without touching the config file
        itself) - used for the reduced-period retry after an optimizer timeout, see
        _handle_optimizer_timeout in app.py."""
        data = self._load_config()
        static_config = {}

        def add(bubble_name, config_key):
            value = data.get(config_key)
            if value is not None and value != "":
                static_config[bubble_name] = value

        add("HP - Type", "hpType")
        add("HP - Building Size", "hpBuildingSize")
        add("HP - Energy Efficiency Building", "hpEnergyEfficiency")
        add("HP - DHW Tank Size", "hpDhwTankSize")
        add("HP - Max. Power", "hpMaxPower")
        add("HP - Max Supply Temp", "hpMaxSupplyTempC")
        add("HP - Heating Target Temp (min)", "hpHeatingTargetTempMin")
        # Zehntelgrad: auf eine Nachkommastelle runden (kein Float-Rauschen wie 21.200000000000003 in der Optimierer-Eingabe)
        try:
            if "HP - Heating Target Temp (min)" in static_config:
                static_config["HP - Heating Target Temp (min)"] = round(float(static_config["HP - Heating Target Temp (min)"]), 1)
        except (TypeError, ValueError):
            pass
        add("HP - Heating Buffer", "hpHeatingBuffer")
        add("HP - Heating Curve, level", "hpHeatingCurveLevel")
        add("HP - Heating Curve, slope", "hpHeatingCurveSlope")
        add("B - Capacity", "batteryCapacityKwh")
        add("B - SOC min", "batterySocMinPercent")
        # Untergrenze der Warmwasser-Solltemperatur, automatisch aus der juengsten Sensor-Historie
        # abgeleitet statt per eigenem Konfigurationsfeld abgefragt (siehe compute_hw_soc_min in
        # app.py) - fehlt (kein add()), solange noch kein Wert berechnet werden konnte (z.B. keine
        # Entitaet zugeordnet oder noch keine Historie vorhanden).
        add("hw_soc_min", "hwSocMinC")
        # Harte Reserve des Autos fest 10 % (frueher die Einstellung 'Mindestladestand'); wie weit darueber geladen wird, steuert die Laderegel
        # ueber die Endwert-Stufen (ev_tier_*, siehe ev_tiers.py) - der Server liest die Reserve weiter aus diesem Feld.
        static_config["EV - SOC Normal"] = "10 %"
        add("CO - Price Gas", "coPriceGas")
        # "Sonstiger Verbraucher": Preisschwelle (Cent/kWh) -> Optimierer-Spalte OD_running_hours
        # (Julia teilt selbst durch 100), Dauerleistung (kW) -> otherDevice_P. add() laesst leere
        # Felder weg, d.h. ohne beide Werte nimmt das Geraet nicht an der Optimierung teil.
        add("OD - Price Threshold", "odPriceThresholdCent")
        add("OD - Power", "odPowerKw")
        if optimizer_periods_override is not None:
            static_config["Optimization Periods Site"] = optimizer_periods_override
        else:
            add("Optimization Periods Site", "optimizationPeriodsSite")
        add("Electricity Price Buy", "electricityPriceBuy")
        add("Electricity Price Sell", "electricityPriceSell")

        # EV - Battery Size (kWh) is asked as a plain number (carBatteryCapacityKwh, also used
        # locally for the range display) rather than a second redundant dropdown - snapped here to
        # the nearest Bubble EvBatterySize option text.
        ev_capacity = data.get("carBatteryCapacityKwh")
        if ev_capacity:
            static_config["EV - Battery Size (kWh)"] = snap_to_nearest_ev_battery_option(ev_capacity)

        # Nur wenn ueberhaupt eine Wallbox ausgewaehlt ist - wallboxMaxPhases/wallboxMaxCurrentAmps
        # haben sonst trotzdem einen (dann bedeutungslosen) Default-Wert.
        if data.get("integrationMappings", {}).get("wallbox"):
            static_config["WB - Max Charging Power"] = round(compute_wallbox_max_kw(data), 3)

        # "Einspeisung drosseln" (Solarspitzengesetz): maximal bezahlte PV-Einspeiseleistung in kW -> Server-Eingang "LPP"
        # (siehe RunTimeService/AddonSensorData im shyft-Server). Ohne aktivierten Toggle bzw. ohne gueltigen Wert wird nichts gesendet.
        lpp = feed_in_limit_kw(data)
        if lpp is not None:
            static_config["LPP"] = lpp

        # Heizstab statt Waermepumpe (siehe heating_rod_active): "heating_rod" yes/no fuer den Optimierer (geaenderter Wirkungsgrad),
        # und die Heizstab-Leistung ("Heizstab max. Leistung", gleiche Optionen wie die Waermepumpe) geht als "HP - Max. Power" raus.
        rod_active = heating_rod_active(data)
        static_config["heating_rod"] = "yes" if rod_active else "no"
        if rod_active:
            # Fuer aeltere Server (kennen nur die Stufen-Texte) bekommt "HP - Max. Power" die naechstliegende alte Stufe.
            # Die Temperatur-Obergrenze des Heizstabs ersetzt "HP - Max Supply Temp".
            rod_power_kw = heating_rod_power_kw(data)
            if rod_power_kw is not None:
                static_config["HP - Max. Power"] = legacy_hp_power_label(rod_power_kw)
            static_config["HP - Max Supply Temp"] = dhw_max_temp_c(data)
        # Elektrische Leistung in kW, vom Server 1:1 fuer die Optimierung genutzt (Heizstab und Waermepumpe, siehe hp_max_power_electric_kw).
        electric_kw = hp_max_power_electric_kw(data)
        if electric_kw is not None:
            static_config["hp_max_power_kw"] = electric_kw

        return static_config

    def collect_live_values(self):
        "Builds {Bubble field name: value} for every sensor with a currently readable value - the liveValues half of the addon_sensor_data_JSON payload sent via update_site_addon (replaces the old sync_all_sensors/addon_sensor_data sensor_list workflow)."
        live_values = {}
        data = self._load_config()
        for key, bubble_name in LIST_OF_SENSORS.items():
            entry = self._load_sensor_value(key, bubble_name, data)
            if entry == "":
                continue
            value = entry["state"]
            # Der Julia-Optimierer erwartet den EV-Ladestand als Bruch 0..1: dort wird ev_soc_0 als
            # SOC_ev_0 * ev_b_size zu kWh verrechnet, ohne eigenes /100. Ob und wie umgerechnet
            # wird, entscheidet die von Home Assistant gemeldete Einheit: meldet der Sensor "%",
            # teilen wir durch 100; liefert er den Wert bereits als Bruch (keine oder eine andere
            # Einheit), bleibt er unangetastet. Der Hausspeicher-Ladestand "B - SOC" bleibt bewusst
            # Prozent - dessen Server-Spalte heisst SOC_b_0_percent und wird erst im Optimierer
            # durch 100 geteilt.
            if key == "electronicvehicle_state_of_charge" and entry.get("unit") in ("%", "percent"):
                try:
                    value = round(float(value) / 100, 4)
                except (TypeError, ValueError):
                    pass
            value = normalize_mode_to_on_off(key, value)
            live_values[entry["sensor"]] = value
        # "heatpump_heating_activated" ist bewusst kein Pflichtfeld (siehe REQUIRED_FIELD_OPTIONAL_SENSOR_KEYS
        # in app.js) - fehlt die Zuordnung, wird "HP - Heating Activated" oben uebersprungen (entry == "").
        # shyft's RunTimeService.calculateHeatingActivated faellt dann serverseitig auf FALSE zurueck
        # (kein Legacy-Sensor gefunden), nicht auf "an" - ohne diesen Fallback wuerde eine bestehende
        # Installation ohne diesen (neuen, optionalen) Sensor also faelschlich als "Heizung aus"
        # ankommen. Explizit "on" nachtragen, wenn der Key fehlt.
        if LIST_OF_SENSORS["heatpump_heating_activated"] not in live_values:
            live_values[LIST_OF_SENSORS["heatpump_heating_activated"]] = "on"
        # Mit aktivem Heizstab ist die Waermepumpen-Heizung deaktiviert: "Heizung aktiviert?" geht immer als "off" an shyft-power.
        if heating_rod_active(data):
            live_values[LIST_OF_SENSORS["heatpump_heating_activated"]] = "off"
        # "Warmwassermodus aktiviert?" ist optional (Standard: an) und kennt nur an/aus - ein "unknown"/"unavailable" gilt als der zuletzt
        # gesehene Zustand (siehe resolve_dhw_activated). Immer explizit "on"/"off" senden, sobald ein Geraet fuer Warmwasser eingerichtet ist -
        # fehlt der Wert, faellt der Server auf "aus" zurueck.
        integration_mappings = data.get("integrationMappings", {}) or {}
        if integration_mappings.get("waermepumpe") or integration_mappings.get(HEATING_ROD_SECTION_KEY):
            live_values[LIST_OF_SENSORS["heatpump_dhw_activated"]] = "on" if resolve_dhw_activated(data, self.homeassistant_adapter) else "off"
        return live_values

    def _load_sensor_value(self, key, bubbleSensorIdentifier, data):
        if is_demo_sensor(data, key):
            state, unit = get_demo_value(key)
            if state is None:
                return ""
            return {
                "entity_id": None,
                "state": state,
                "unit": unit,
                "sensor": bubbleSensorIdentifier
            }
        if key in power_sensors.MULTI_POWER_KEYS and power_sensors.is_multi(data, key):
            # Mehrere Sensoren im Feld (z.B. SENEC: Bezug/Einspeisung bzw. Laden/Entladen getrennt): vorzeichenrichtige Summe,
            # Konvention Netz + = Bezug, Batterie + = laedt (siehe power_sensors).
            try:
                kw, _ = power_sensors.read_live(
                    data, key, self.homeassistant_adapter.load_entity_state,
                    lambda entity_state: convert_to_expected_unit(key, entity_state.state, entity_state.unit)[0])
            except Exception:
                return ""
            if kw is None or _as_finite_number(kw) is None:
                return ""
            return {
                "entity_id": (data.get("sensorMappings") or {}).get(key),
                "state": f"{kw:.4f}",
                "unit": EXPECTED_UNITS.get(key),
                "sensor": bubbleSensorIdentifier
            }
        static_state = static_sensor_state(data, key)
        if static_state is not None:
            return {"entity_id": None, "state": static_state, "unit": None, "sensor": bubbleSensorIdentifier}
        static_number = static_sensor_number(data, key)
        if static_number is not None:
            return {"entity_id": None, "state": f"{static_number:g}", "unit": EXPECTED_UNITS.get(key), "sensor": bubbleSensorIdentifier}
        if key in STATIC_NUMBER_SENSOR_KEYS and is_static_number_value((data.get("sensorMappings") or {}).get(key)):
            return ""  # feste Zahl, aber ausserhalb 20-90 oder kein Heizstab: nicht als Entitaet behandeln
        # .get statt []: fehlt der Schluessel in sensorMappings ganz (z.B. Nutzer ohne Waermepumpe, dessen Konfiguration ihn nie angelegt hat),
        # ist der Sensor einfach nicht zugeordnet - ein KeyError hier braeche sonst die ganze Uebertragung an shyft-power ab.
        sensorId = mapped_entity_id(data, key) or (data.get("sensorMappings") or {}).get(key)
        if not sensorId:
            return ""
        try:
            sensorValue = self.homeassistant_adapter.load_entity_state(sensorId)
            state, unit = convert_to_expected_unit(key, sensorValue.state, sensorValue.unit)
            if key in EXPECTED_UNITS:
                # Numerische Sensoren: an den Optimierer geht NIE Text ("unknown"/"unavailable"/...), sonst wertet der Server ihn als 0.
                if _as_finite_number(state) is None:
                    last = _read_last_ev_soc() if key == EV_SOC_SENSOR_KEY else None
                    if last is None:
                        return ""
                    state, unit = last["state"], last["unit"]
                elif key == EV_SOC_SENSOR_KEY:
                    _write_last_ev_soc(state, unit)
            return {
                "entity_id": sensorId,
                "state": state,
                "unit": unit,
                "sensor": bubbleSensorIdentifier
            }
        except:
            return ""

    def _load_config(self):
        with open(self.config_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def _calculate_dates(self, now):
        end_timestamp: datetime.datetime = now
        start_timestamp: datetime.datetime = datetime(end_timestamp.year, end_timestamp.month, end_timestamp.day, 4)
        if (end_timestamp.hour <= 4):
            day_before_endtimestamp : datetime.datetime = end_timestamp - timedelta(days=1)
            start_timestamp = datetime(day_before_endtimestamp.year, day_before_endtimestamp.month, day_before_endtimestamp.day, 4)
        return {"end_timestamp": end_timestamp, "start_timestamp": start_timestamp}
