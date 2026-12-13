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

def _csvs(p_buys, rows):
    inp = "p_buy;electkwh\n" + "\n".join(f"{p};0" for p in p_buys)
    out = "costs_opt,X_sum\n" + "\n".join(f"{r[0]},{r[1]}" for r in rows)
    return inp, out


def test_preis_ist_costs_opt_durch_x_sum():
    # 2 kWh Verbrauch, davon 1 kWh Netz zu 40 ct (costs_opt 0,40) -> 20 ct
    inp, out = _csvs([0.40], [(0.40, 2.0)])
    assert effective_price.compute_hourly_prices(inp, out) == [{"price": 0.2, "grid_price": 0.4}]


def test_ohne_verbrauch_gilt_der_netzpreis():
    inp, out = _csvs([0.40, 0.50], [(0.30, 1.5), (0.0, 0.0)])
    assert [p["price"] for p in effective_price.compute_hourly_prices(inp, out)] == [0.2, 0.5]


def test_leere_eingaben():
    assert effective_price.compute_hourly_prices("p_buy\n0.4", "") == []


def test_demo_lauf_liefert_einen_preis_je_plan_stunde():
    with open(os.path.join(HERE, "demo_data", "demo_input.csv")) as f:
        inp = f.read()
    with open(os.path.join(HERE, "demo_data", "demo_output.csv")) as f:
        out = f.read()
    prices = effective_price.compute_hourly_prices(inp, out)
    assert len(prices) == len(out.strip().splitlines()) - 1
    assert prices[0]["price"] == round(0.169 / 5.136, 4)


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
    inp, out = _csvs([0.50, 0.40, 0.30], [(0.50, 1.0), (0.40, 1.0), (0.30, 2.0)])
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
    inp, out = _csvs([0.5], [(0.5, 1.0)])
    cache_path.write_text(json.dumps({"input_csv": inp, "output_csv": out, "creation_date": int(old.timestamp() * 1000)}))
    app.push_effective_price_sensor()
    assert pushed == []
    monkeypatch.setattr(app, "is_demo_mode", lambda: True)
    app.push_effective_price_sensor()
    assert pushed == []
