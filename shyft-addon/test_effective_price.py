"""Effektiver Strompreis aus dem Optimierungsergebnis (siehe effective_price.py / push_effective_price_sensor in app.py)."""
import json
import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import app
import effective_price

TZ = ZoneInfo("Europe/Berlin")
HERE = os.path.dirname(__file__)

OUT_COLS = ["costs_opt", "X_sum", "SOC_B", "PV_DE", "B_DE", "GR_DE", "CO_DE", "PV_EV", "B_EV", "GR_EV",
            "PV_B", "GR_B", "CO_B", "CO_GR"]
ETA = effective_price.DEFAULT_ETA


def _csvs(prices, rows, capacity=10.0, soc0=0.0):
    "prices: Liste (p_buy, p_sell) je Stunde; rows: Dicts mit output_csv-Spalten."
    inp = "p_buy;p_sell;b_soc_max_kWh;SOC_b_0_percent\n" + "\n".join(f"{b};{s};{capacity};{soc0}" for b, s in prices)
    out = ",".join(OUT_COLS) + "\n" + "\n".join(",".join(str(r.get(c, "")) for c in OUT_COLS) for r in rows)
    return inp, out


def _prices(*args, **kw):
    return [p["price"] for p in effective_price.compute_hourly_prices(*_csvs(*args, **kw))]


def test_pv_kostet_die_entgangene_einspeiseverguetung():
    # 1 kWh PV (Einspeisung 8 ct) + 1 kWh Netz (40 ct) -> 24 ct
    assert _prices([(0.40, 0.08)], [{"PV_DE": 1, "GR_DE": 1, "X_sum": 2}]) == [0.24]


def test_ohne_einspeiseverguetung_ist_pv_kostenlos():
    assert _prices([(0.40, 0.0)], [{"PV_DE": 1, "GR_DE": 1, "X_sum": 2}]) == [0.2]


def test_netzladen_zaehlt_nicht_als_verbrauch_und_entladen_traegt_ladepreis_plus_verluste():
    # Stunde 0: 2 kWh Netz zu 30 ct in die (leere) Batterie, Haus 1 kWh Netz -> Hauspreis 30 ct.
    # Stunde 1: Haus 1 kWh aus der Batterie -> 30 ct / ETA^2 (Lade- und Entladeverlust).
    prices = _prices([(0.30, 0.0), (0.50, 0.0)], [
        {"GR_B": 2, "GR_DE": 1, "X_sum": 1, "SOC_B": 0},
        {"B_DE": 1, "X_sum": 1, "SOC_B": 2 * ETA / 10 * 100},
    ])
    assert prices[0] == 0.3
    assert prices[1] == pytest.approx(0.30 / ETA ** 2, abs=1e-4)


def test_batteriepreis_ist_gleitender_mittelwert_aus_pv_und_netzladung():
    # 1 kWh PV (Einspeisung 10 ct) + 1 kWh Netz (40 ct) in die leere Batterie -> Inhalt 25 ct je geladener kWh
    res = effective_price.compute_hourly_prices(*_csvs([(0.40, 0.10), (0.60, 0.10)], [
        {"PV_B": 1, "GR_B": 1, "PV_DE": 0.5, "X_sum": 0.5},
        {"B_EV": 1, "X_sum": 1},
    ]))
    assert res[1]["price"] == pytest.approx(0.25 / ETA ** 2, abs=1e-4)
    assert res[1]["battery_price"] == res[1]["price"]


def test_anfangsinhalt_bekommt_mittleren_ladepreis_des_plans():
    # Batterie startet halb voll, im Plan wird spaeter nur zu 20 ct geladen -> Anfangsinhalt kostet 20 ct je geladener kWh
    res = effective_price.compute_hourly_prices(*_csvs([(0.50, 0.0), (0.20, 0.0)], [
        {"B_DE": 1, "X_sum": 1, "SOC_B": 50},
        {"GR_B": 2, "GR_DE": 1, "X_sum": 1},
    ]))
    assert res[0]["price"] == pytest.approx(0.20 / ETA ** 2, abs=1e-4)
    assert res[1]["price"] == 0.2


def test_bhkw_strom_traegt_die_gaskosten():
    # costs_opt = 1 kWh Netz * 40 ct + 0,30 EUR Gas; BHKW erzeugt 2 kWh (1 Haus, 1 Netz) -> 15 ct/kWh BHKW-Strom
    assert _prices([(0.40, 0.0)], [{"GR_DE": 1, "CO_DE": 1, "CO_GR": 1, "X_sum": 2, "costs_opt": 0.70}]) == [0.275]


def test_ohne_verbrauch_gilt_der_netzpreis():
    assert _prices([(0.40, 0.0)], [{"X_sum": 0}]) == [0.4]


def test_leere_eingaben():
    assert effective_price.compute_hourly_prices("p_buy\n0.4", "") == []


def test_wirkungsgrad_wird_aus_dem_demo_lauf_abgelesen_und_preise_sind_plausibel():
    with open(os.path.join(HERE, "demo_data", "demo_input.csv")) as f:
        inp = f.read()
    with open(os.path.join(HERE, "demo_data", "demo_output.csv")) as f:
        out = f.read()
    rows = list(__import__("csv").DictReader(__import__("io").StringIO(out)))
    assert effective_price._eta(rows, 9.5) == pytest.approx(0.92, abs=0.005)
    prices = effective_price.compute_hourly_prices(inp, out)
    assert len(prices) == len(rows)
    assert all(0.0 <= p["price"] <= 1.0 for p in prices)


@pytest.fixture
def push_env(monkeypatch, tmp_path):
    cache_path = tmp_path / "dashboard.json"
    monkeypatch.setattr(app, "DASHBOARD_CACHE_PATH", str(cache_path))
    monkeypatch.setattr(app, "get_ha_timezone", lambda: TZ)
    monkeypatch.setattr(app, "is_demo_mode", lambda: False)
    pushed = []

    class FakeHA:
        def set_entity_state(self, entity_id, state, attributes=None):
            pushed.append((entity_id, state, attributes))

    monkeypatch.setattr(app, "homeassistant_adapter", FakeHA())
    return cache_path, pushed


def test_push_beginnt_bei_der_laufenden_stunde(push_env):
    cache_path, pushed = push_env
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = now_hour - timedelta(hours=1)  # Lauf von der Vorstunde: Zeile 0 ist schon vorbei
    inp, out = _csvs([(0.50, 0.0), (0.40, 0.0), (0.30, 0.10)], [
        {"GR_DE": 1, "X_sum": 1}, {"GR_DE": 1, "X_sum": 1}, {"PV_DE": 1, "GR_DE": 1, "X_sum": 2},
    ])
    cache_path.write_text(json.dumps({"input_csv": inp, "output_csv": out, "creation_date": int(start.timestamp() * 1000)}))
    app.push_effective_price_sensor()
    entity_id, state, attrs = pushed[0]
    assert entity_id == "sensor.shyft_strompreis"
    assert state == 0.4
    assert attrs["unit_of_measurement"] == "EUR/kWh"
    assert [h["price"] for h in attrs["forecast"]] == [0.4, 0.2]
    assert "battery_price" in attrs["forecast"][0]
    assert attrs["forecast"][0]["datetime"] == now_hour.astimezone(TZ).isoformat()


def test_kein_push_im_demomodus_oder_bei_veraltetem_plan(push_env, monkeypatch):
    cache_path, pushed = push_env
    old = datetime.now(timezone.utc) - timedelta(hours=5)
    inp, out = _csvs([(0.5, 0.0)], [{"GR_DE": 1, "X_sum": 1}])
    cache_path.write_text(json.dumps({"input_csv": inp, "output_csv": out, "creation_date": int(old.timestamp() * 1000)}))
    app.push_effective_price_sensor()
    assert pushed == []
    monkeypatch.setattr(app, "is_demo_mode", lambda: True)
    app.push_effective_price_sensor()
    assert pushed == []
