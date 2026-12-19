"""Mehrere Sensoren je Leistungsfeld (SENEC: Bezug/Einspeisung und Laden/Entladen getrennt), siehe power_sensors.py."""
from datetime import datetime, timedelta, timezone

import pytest

import app
import power_sensors as ps

T0 = datetime(2026, 6, 2, 10, 0, tzinfo=timezone.utc)
GRID, BATT, LOAD = ps.KEY_GRID, ps.KEY_BATTERY, ps.KEY_LOAD


def cfg(key, primary, extra=(), **more):
    mappings = {key: primary}
    if extra:
        mappings[ps.additional_key(key)] = list(extra)
    return {"sensorMappings": mappings, **more}


def test_field_entity_ids_primary_plus_additional_without_duplicates():
    mappings = {GRID: "sensor.a", GRID + "_additional": ["sensor.b", "sensor.a", "", "sensor.b"]}
    assert ps.field_entity_ids(mappings, GRID) == ["sensor.a", "sensor.b"]
    assert ps.field_entity_ids({GRID + "_additional": ["sensor.b"]}, GRID) == ["sensor.b"]
    # nur die drei Mehrfach-Felder kennen weitere Sensoren
    assert ps.field_entity_ids({"photovoltaic_powerflow_pv": "sensor.pv", "photovoltaic_powerflow_pv_additional": ["x.y"]}, "photovoltaic_powerflow_pv") == ["sensor.pv"]


def test_name_hints_senec_german():
    assert ps.name_hint(BATT, "sensor.senec_webapi_accuimport_now", "Aktuelle Akku Entladung") == -1
    assert ps.name_hint(BATT, "sensor.senec_webapi_accuexport_now", "Aktuelle Akku Beladung") == 1
    assert ps.name_hint(GRID, "sensor.senec_webapi_gridimport_now", "Aktueller Netzbezug") == 1
    assert ps.name_hint(GRID, "sensor.senec_webapi_gridexport_now", "Aktuelle Netzeinspeisung") == -1
    assert ps.name_hint(BATT, "sensor.battery_power", "Battery discharge power") == -1
    assert ps.name_hint(BATT, "sensor.x", "Irgendwas") is None
    assert ps.name_hint(LOAD, "sensor.x", "Einspeisung") is None


def test_resolve_sign_order_manual_then_name_then_detected_then_default():
    base = {"powerSensorSignDetected": {"sensor.d": -1}}
    assert ps.resolve_sign(base, BATT, "sensor.d", None) == -1                       # erkannt
    assert ps.resolve_sign(base, BATT, "sensor.z", None) == 1                        # Standard
    assert ps.resolve_sign(base, BATT, "sensor.d", "Akku Beladung") == 1             # Name schlaegt Erkennung
    manual = {"powerSensorSigns": {"sensor.d": "plus"}, "powerSensorSignDetected": {"sensor.d": -1}}
    assert ps.resolve_sign(manual, BATT, "sensor.d", "Akku Entladung") == 1          # manuell schlaegt alles
    assert ps.resolve_sign({"powerSensorSigns": {"sensor.d": "minus"}}, GRID, "sensor.d", None) == -1
    assert ps.resolve_sign({"powerSensorSigns": {"sensor.d": "minus"}}, LOAD, "sensor.d", None) == 1  # Haushalt hat kein Vorzeichen


def test_single_sensor_keeps_raw_value_no_sign_logic():
    config = cfg(GRID, "sensor.einspeisung_nur", powerSensorSigns={"sensor.einspeisung_nur": "minus"})
    assert not ps.is_multi(config, GRID)
    assert ps.sensor_entries(config, GRID, lambda e: "Netzeinspeisung") == [("sensor.einspeisung_nur", 1)]


class State:
    def __init__(self, state, unit="kW", updated=None, name=None):
        self.state, self.unit, self.last_updated, self.friendly_name = state, unit, updated, name


def test_read_live_sums_signed_values_and_takes_newest_timestamp():
    config = cfg(GRID, "sensor.bezug", ["sensor.einspeisung"])
    states = {
        "sensor.bezug": State("0.0", updated=T0, name="Netzbezug"),
        "sensor.einspeisung": State("1.5", updated=T0 + timedelta(seconds=5), name="Netzeinspeisung"),
    }
    value, updated = ps.read_live(config, GRID, states.__getitem__, lambda s: s.state)
    assert value == pytest.approx(-1.5)
    assert updated == T0 + timedelta(seconds=5)


def test_read_live_skips_unavailable_and_reports_health():
    config = cfg(BATT, "sensor.akku_zufluss", ["sensor.entladen"])
    states = {"sensor.akku_zufluss": State("unavailable", name="Akku Beladung"), "sensor.entladen": State("0.8", name="Akku Entladung")}
    health = {}
    value, _ = ps.read_live(config, BATT, states.__getitem__, lambda s: s.state, on_health=lambda e, ok: health.__setitem__(e, ok))
    assert value == pytest.approx(-0.8)
    assert health == {"sensor.akku_zufluss": False, "sensor.entladen": True}
    assert ps.read_live(config, BATT, lambda e: (_ for _ in ()).throw(KeyError(e)), lambda s: s.state) == (None, None)


def test_merge_histories_sums_step_functions_with_signs():
    a = [(T0, 2.0), (T0 + timedelta(minutes=30), 0.0)]                      # Bezug: 2 kW, dann 0
    b = [(T0, 0.0), (T0 + timedelta(minutes=30), 1.0), (T0 + timedelta(minutes=45), None)]  # Einspeisung: ab :30 1 kW, ab :45 unbekannt
    merged = ps.merge_histories([(1, a), (-1, b)])
    assert merged == [(T0, 2.0), (T0 + timedelta(minutes=30), -1.0), (T0 + timedelta(minutes=45), 0.0)]


def test_merge_single_series_applies_sign_only():
    assert ps.merge_histories([(-1, [(T0, 2.0), (T0 + timedelta(minutes=5), None)])]) == [(T0, -2.0), (T0 + timedelta(minutes=5), None)]


def test_vote_sign_from_soc():
    hours = [T0 + timedelta(hours=i) for i in range(10)]
    soc_up = {h: 50 + i * 2 for i, h in enumerate(hours)}
    soc_down = {h: 90 - i * 2 for i, h in enumerate(hours)}
    flow = {h: "1.0" for h in hours}
    assert ps.vote_sign_from_soc(flow, soc_up, hours, 6) == 1      # positiv waehrend SOC steigt: Lade-Sensor
    assert ps.vote_sign_from_soc(flow, soc_down, hours, 6) == -1   # positiv waehrend SOC faellt: Entlade-Sensor
    assert ps.vote_sign_from_soc({}, soc_up, hours, 6) is None


# --- App-Ebene: Historie ueber mehrere Sensoren ----------------------------------------------------

@pytest.fixture
def ha(monkeypatch):
    histories = {}
    names = {}

    class FakeHA:
        def load_entity_state(self, entity_id):
            return State("0", "kW", None, names.get(entity_id))

        def load_entity_history_raw(self, entity_id, start, end):
            return histories[entity_id]

    monkeypatch.setattr(app, "homeassistant_adapter", FakeHA())
    monkeypatch.setattr(app, "convert_to_expected_unit", lambda key, value, unit: (value, unit))
    return histories, names


def test_grid_history_combines_import_and_export_sensor(ha):
    histories, names = ha
    names.update({"sensor.bezug": "Netzbezug", "sensor.export": "Netzeinspeisung"})
    histories["sensor.bezug"] = [(T0, "2"), (T0 + timedelta(minutes=30), "0")]
    histories["sensor.export"] = [(T0, "0"), (T0 + timedelta(minutes=30), "1")]
    config = cfg(GRID, "sensor.bezug", ["sensor.export"])
    imp, exp = app._sensor_history_kwh(GRID, T0, T0 + timedelta(hours=1), config)
    assert imp == pytest.approx(1.0)   # 2 kW * 0,5 h
    assert exp == pytest.approx(0.5)   # 1 kW * 0,5 h
    slots = app._sensor_history_slots_kwh(GRID, T0, T0 + timedelta(hours=1), 15, config)
    assert slots == [(0.5, 0.0), (0.5, 0.0), (0.0, 0.25), (0.0, 0.25)]


def test_household_fine_points_unaffected_for_single_sensor(ha):
    histories, _ = ha
    histories["sensor.load"] = [(T0, "0.5"), (T0 + timedelta(minutes=30), "unknown")]
    raw = app._history_raw_converted_kw(LOAD, T0, T0 + timedelta(hours=1), {"sensorMappings": {LOAD: "sensor.load"}})
    assert raw == [(T0, 0.5), (T0 + timedelta(minutes=30), None)]
    assert app._history_raw_converted_kw(LOAD, T0, T0 + timedelta(hours=1), {"sensorMappings": {}}) is None


def test_sign_endpoint_and_live_grid_reading(monkeypatch):
    states = {
        "sensor.bezug": State("0.0", "kW", T0, "Aktueller Netzbezug"),
        "sensor.einsp": State("2.0", "kW", T0, "Aktuelle Netzeinspeisung"),
        "sensor.entladen": State("1.0", "kW", T0, "Aktuelle Akku Entladung"),
        "sensor.akku_zufluss": State("0.0", "kW", T0, "Zufluss"),
    }

    class FakeHA:
        def load_entity_state(self, entity_id):
            return states[entity_id]

    config = {
        "sensorMappings": {
            GRID: "sensor.bezug", GRID + "_additional": ["sensor.einsp"],
            BATT: "sensor.entladen", BATT + "_additional": ["sensor.akku_zufluss"],
        },
        "powerSensorSignDetected": {"sensor.akku_zufluss": 1},
        "powerSensorSigns": {"sensor.bezug": "plus"},
    }
    monkeypatch.setattr(app, "homeassistant_adapter", FakeHA())
    monkeypatch.setattr(app, "_read_current_config", lambda: config)
    monkeypatch.setattr(app, "convert_to_expected_unit", lambda key, value, unit: (value, unit))

    # Netz: 0 (Bezug) + -2 (Einspeisung) = -2 kW
    value, updated = app._read_grid_power_kw_with_timestamp(config)
    assert value == pytest.approx(-2.0) and updated == T0
    # Batterie: -1 (Entladung, per Name) + 0 = -1 kW
    assert app._power_field_live(config, BATT)[0] == pytest.approx(-1.0)

    response = app.app.test_client().get("/power-sensor-signs")
    data = response.get_json()
    assert data[GRID]["sensor.bezug"] == {"sign": 1, "source": "manual"}
    assert data[GRID]["sensor.einsp"] == {"sign": -1, "source": "name"}
    assert data[BATT]["sensor.entladen"] == {"sign": -1, "source": "name"}
    assert data[BATT]["sensor.akku_zufluss"] == {"sign": 1, "source": "detected"}


def test_usage_fine_in_demo_mode_uses_real_inverter_sensor(monkeypatch):
    "Demomodus (kein Schluessel): ist das Netz-Feld ein ECHTER Sensor, liefert /dashboard/usage-fine seine Historie; steht es auf dem Demo-Geraet, bleibt die Liste leer."
    monkeypatch.setattr(app, "is_demo_mode", lambda: True)
    calls = []
    monkeypatch.setattr(app, "_household_usage_fine_points", lambda config=None, sensor_key="x", import_only=False: calls.append(sensor_key) or [["2026-12-19T10:00:00+00:00", 1.5]])

    real = {"integrationMappings": {"wechselrichter": ["real_inverter"]}, "sensorMappings": {GRID: "sensor.netz"}}
    monkeypatch.setattr(app, "_read_current_config", lambda: real)
    data = app.app.test_client().get("/dashboard/usage-fine?source=grid").get_json()
    assert data["points"] == [["2026-12-19T10:00:00+00:00", 1.5]] and calls == [GRID]

    demo = {"integrationMappings": {"wechselrichter": ["demo"]}}
    monkeypatch.setattr(app, "_read_current_config", lambda: demo)
    data = app.app.test_client().get("/dashboard/usage-fine?source=grid").get_json()
    assert data["points"] == [] and calls == [GRID]
