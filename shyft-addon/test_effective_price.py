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

OUT_COLS = ["costs_opt", "X_sum", "PV_DE", "B_DE", "GR_DE", "CO_DE", "PV_HP", "B_HP", "GR_HP", "CO_HP",
            "PV_EV", "B_EV", "GR_EV", "CO_EV", "PV_B", "GR_B", "CO_B", "CO_GR"]


def _csvs(p_buys, rows):
    inp = "p_buy;electkwh\n" + "\n".join(f"{p};0" for p in p_buys)
    out = ",".join(OUT_COLS) + "\n" + "\n".join(",".join(str(r.get(c, 0)) for c in OUT_COLS) for r in rows)
    return inp, out


def test_mischpreis_aus_pv_und_netz():
    # 1 kWh PV (0 ct) + 1 kWh Netz (40 ct) -> 20 ct
    inp, out = _csvs([0.40], [{"PV_DE": 1, "GR_DE": 1, "X_sum": 2, "costs_opt": 0.40}])
    assert effective_price.compute_hourly_prices(inp, out) == [{"price": 0.2, "grid_price": 0.4}]


def test_netzladen_der_batterie_wandert_in_die_entladestunde():
    # Stunde 0: 2 kWh Netz in die Batterie zu 30 ct, Haus bezieht 1 kWh Netz -> Hauspreis 30 ct, NICHT 90 ct.
    # Stunde 1: Haus aus der Batterie -> 30 ct (Ladepreis), nicht 0.
    inp, out = _csvs([0.30, 0.50], [
        {"GR_B": 2, "GR_DE": 1, "X_sum": 1, "costs_opt": 0.90},
        {"B_DE": 1, "X_sum": 1, "costs_opt": 0.0},
    ])
    prices = effective_price.compute_hourly_prices(inp, out)
    assert [p["price"] for p in prices] == [0.3, 0.3]
    assert [p["grid_price"] for p in prices] == [0.3, 0.5]


def test_batteriepreis_mischt_pv_und_netzladung():
    # 1 kWh PV + 1 kWh Netz zu 40 ct in die Batterie -> Batteriestrom kostet 20 ct
    inp, out = _csvs([0.40, 0.60], [
        {"PV_B": 1, "GR_B": 1, "PV_DE": 0.5, "X_sum": 0.5, "costs_opt": 0.40},
        {"B_EV": 2, "X_sum": 2},
    ])
    assert effective_price.compute_hourly_prices(inp, out)[1]["price"] == 0.2


def test_bhkw_strom_traegt_die_gaskosten():
    # costs_opt = 1 kWh Netz * 40 ct + 0,30 EUR Gas; BHKW erzeugt 2 kWh (1 Haus, 1 Netz) -> 15 ct/kWh BHKW-Strom
    inp, out = _csvs([0.40], [{"GR_DE": 1, "CO_DE": 1, "CO_GR": 1, "X_sum": 2, "costs_opt": 0.70}])
    assert effective_price.compute_hourly_prices(inp, out)[0]["price"] == pytest.approx((0.40 + 0.15) / 2, abs=1e-4)


def test_ohne_fluss_spalten_kosten_durch_verbrauch_sonst_netzpreis():
    inp = "p_buy\n0.40\n0.50"
    out = "costs_opt,X_sum\n0.30,1.5\n0.0,0.0"
    assert [p["price"] for p in effective_price.compute_hourly_prices(inp, out)] == [0.2, 0.5]


def test_leere_eingaben():
    assert effective_price.compute_hourly_prices("", "a,b\n1,2") == []
    assert effective_price.compute_hourly_prices("p_buy\n0.4", "") == []


def test_demo_lauf_liefert_plausible_preise():
    with open(os.path.join(HERE, "demo_data", "demo_input.csv")) as f:
        inp = f.read()
    with open(os.path.join(HERE, "demo_data", "demo_output.csv")) as f:
        out = f.read()
    prices = effective_price.compute_hourly_prices(inp, out)
    assert len(prices) == len(out.strip().splitlines()) - 1
    for p in prices:
        # effektiv nie teurer als der teuerste Netzpreis des Plans und nie negativ
        assert 0.0 <= p["price"] <= max(q["grid_price"] for q in prices) + 1e-9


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
    inp, out = _csvs([0.50, 0.40, 0.30], [
        {"GR_DE": 1, "X_sum": 1}, {"GR_DE": 1, "X_sum": 1}, {"PV_DE": 1, "GR_DE": 1, "X_sum": 2},
    ])
    cache_path.write_text(json.dumps({"input_csv": inp, "output_csv": out, "creation_date": int(start.timestamp() * 1000)}))
    app.push_effective_price_sensor()
    entity_id, state, attrs = pushed[0]
    assert entity_id == "sensor.shyft_strompreis"
    assert state == 0.4
    assert attrs["unit_of_measurement"] == "EUR/kWh"
    assert [h["price"] for h in attrs["forecast"]] == [0.4, 0.15]
    assert attrs["forecast"][0]["datetime"] == now_hour.astimezone(TZ).isoformat()


def test_kein_push_im_demomodus_oder_bei_veraltetem_plan(push_env, monkeypatch):
    cache_path, pushed = push_env
    old = datetime.now(timezone.utc) - timedelta(hours=5)
    inp, out = _csvs([0.5], [{"GR_DE": 1, "X_sum": 1}])
    cache_path.write_text(json.dumps({"input_csv": inp, "output_csv": out, "creation_date": int(old.timestamp() * 1000)}))
    app.push_effective_price_sensor()
    assert pushed == []
    monkeypatch.setattr(app, "is_demo_mode", lambda: True)
    app.push_effective_price_sensor()
    assert pushed == []
