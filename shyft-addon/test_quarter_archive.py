"""Ist-Kosten viertelstundengenau: Netzbezug je Viertelstunde, mengengewichtete Preise, Archiv (siehe app._effective_hour_prices / energy_archive.finalize_hour)."""
from datetime import datetime, timedelta, timezone

import pytest

import app
import energy_archive

HOUR = datetime(2026, 6, 2, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def ha(monkeypatch, tmp_path):
    monkeypatch.setattr(energy_archive, "DB_PATH", str(tmp_path / "archive.db"))
    state = {"raw": []}

    class FakeUnit:
        unit = "kW"

    class FakeHA:
        def load_entity_state(self, entity_id):
            return FakeUnit()

        def load_entity_history_raw(self, entity_id, start, end):
            return state["raw"]

    monkeypatch.setattr(app, "homeassistant_adapter", FakeHA())
    monkeypatch.setattr(app, "convert_to_expected_unit", lambda key, value, unit: (value, unit))
    return state


CONFIG = {"sensorMappings": {"photovoltaic_powerflow_grid": "sensor.grid"}}


def test_slots_split_the_hour_into_quarters(ha):
    # 4 kW Bezug in den ersten 30 Minuten, dann 2 kW Einspeisung
    ha["raw"] = [(HOUR, "4"), (HOUR + timedelta(minutes=30), "-2")]
    slots = app._sensor_history_slots_kwh("photovoltaic_powerflow_grid", HOUR, HOUR + timedelta(hours=1), 15, CONFIG)
    assert slots == [(1.0, 0.0), (1.0, 0.0), (0.0, 0.5), (0.0, 0.5)]
    assert sum(s[0] for s in slots) == pytest.approx(app._sensor_history_kwh("photovoltaic_powerflow_grid", HOUR, HOUR + timedelta(hours=1), CONFIG)[0])


def test_slots_none_without_history_or_sensor(ha):
    assert app._sensor_history_slots_kwh("photovoltaic_powerflow_grid", HOUR, HOUR + timedelta(hours=1), 15, CONFIG) is None
    assert app._sensor_history_slots_kwh("photovoltaic_powerflow_grid", HOUR, HOUR + timedelta(hours=1), 15, {"sensorMappings": {}}) is None


def test_weighted_price_follows_the_energy():
    assert app._quarter_weighted_price([0.10, 0.10, 0.50, 0.50], [1.0, 1.0, 0.0, 0.0]) == pytest.approx(0.10)
    assert app._quarter_weighted_price([0.10, 0.10, 0.50, 0.50], [0.0, 0.0, 1.0, 1.0]) == pytest.approx(0.50)
    assert app._quarter_weighted_price([0.10, 0.20, 0.30, 0.40], [0.0] * 4) == pytest.approx(0.25)


def test_effective_prices_use_quarter_prices_weighted_by_flows(monkeypatch):
    monkeypatch.setattr(app, "_historic_quarter_prices", lambda config, hour: ([0.10, 0.20, 0.30, 0.40], [0.05, 0.05, 0.02, 0.02]))
    slots = [(2.0, 0.0), (0.0, 0.0), (0.0, 1.0), (2.0, 0.0)]
    buy, sell = app._effective_hour_prices({}, HOUR, slots)
    assert buy == pytest.approx((2 * 0.10 + 2 * 0.40) / 4)
    assert sell == pytest.approx(0.02)


def test_effective_prices_none_without_slots_or_prices(monkeypatch):
    assert app._effective_hour_prices({}, HOUR, None) == (None, None)
    monkeypatch.setattr(app, "_historic_quarter_prices", lambda config, hour: (None, None))
    assert app._effective_hour_prices({}, HOUR, [(1, 0)] * 4) == (None, None)


def test_finalize_hour_uses_the_given_effective_prices(ha):
    key = energy_archive.hour_key(HOUR)
    energy_archive.record_plan_contribution(key, 1.0, 1.0, 1.0, 2.0, price_buy=0.30, price_sell=0.08, at=HOUR)
    assert energy_archive.finalize_hour(key, HOUR + timedelta(hours=1), 4.0, 1.0, 3.0, 0.20, 0.05)
    row = energy_archive.query_summary("hourly", key, energy_archive.hour_key(HOUR + timedelta(hours=1)))[0]
    assert row["actual_cost_eur"] == pytest.approx(4.0 * 0.20 - 1.0 * 0.05)


def test_finalize_hour_without_prices_keeps_the_plan_price(ha):
    key = energy_archive.hour_key(HOUR)
    energy_archive.record_plan_contribution(key, 1.0, 1.0, 1.0, 2.0, price_buy=0.30, price_sell=0.08, at=HOUR)
    assert energy_archive.finalize_hour(key, HOUR + timedelta(hours=1), 4.0, 1.0, 3.0)
    row = energy_archive.query_summary("hourly", key, energy_archive.hour_key(HOUR + timedelta(hours=1)))[0]
    assert row["actual_cost_eur"] == pytest.approx(4.0 * 0.30 - 1.0 * 0.08)


def test_historic_quarter_prices_from_spot_history_plus_surcharge(monkeypatch):
    start_ms = int(HOUR.timestamp() * 1000)
    history = {start_ms + k * app.QUARTER_MS: 0.10 * (k + 1) for k in range(4)}
    monkeypatch.setattr(app, "_load_spot_history", lambda: (history, {}))
    config = {"electricityTariffMode": "dynamic", "electricityDynamicSurchargeCent": 5, "electricitySellCent": 8}
    buy, sell = app._historic_quarter_prices(config, HOUR)
    assert buy == [pytest.approx(0.10 * (k + 1) + 0.05) for k in range(4)]
    assert sell == [0.08] * 4
    assert app._historic_prices_for_hour(config, HOUR)[0] == pytest.approx(0.25 + 0.05)
