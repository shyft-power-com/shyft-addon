"""Viertelstunden-Preise: Energy-Charts-Parser, Stundenmittel, Tarif-Arrays (siehe compute_price_buy_quarters) und viertelstundengenaue Fenster."""
from datetime import datetime, timedelta, timezone

import pytest
from zoneinfo import ZoneInfo

import app

BASE = datetime(2026, 6, 2, 22, 0, tzinfo=timezone.utc)  # = Mittwoch 03.06.2026 00:00 Berlin (MESZ)
VAT = app.SPOT_VAT_FACTOR


@pytest.fixture(autouse=True)
def berlin(monkeypatch):
    monkeypatch.setattr(app, "get_ha_timezone", lambda: ZoneInfo("Europe/Berlin"))


def _quarters(values_eur_mwh, base=BASE):
    return {int((base + timedelta(minutes=15 * i)).timestamp() * 1000): round(v / 1000 * VAT, 5) for i, v in enumerate(values_eur_mwh)}


def test_parse_energy_charts_converts_net_mwh_to_gross_kwh_and_skips_null():
    body = {"unix_seconds": [1000, 1900, 2800], "price": [100.0, None, -20.0]}
    assert app._parse_energy_charts_prices(body) == {1000000: round(0.1 * VAT, 5), 2800000: round(-0.02 * VAT, 5)}


def test_parse_energy_charts_tolerates_garbage():
    assert app._parse_energy_charts_prices(None) == {}
    assert app._parse_energy_charts_prices({"unix_seconds": [1], "price": ["x"]}) == {}


def test_hourly_is_mean_of_four_quarters_and_incomplete_hours_are_dropped():
    q = _quarters([100, 110, 120, 130, 200])
    hourly = app._quarters_to_hourly(q)
    start = int(BASE.timestamp() * 1000)
    assert list(hourly) == [start]
    assert hourly[start] == pytest.approx(115 / 1000 * VAT, abs=1e-5)


@pytest.fixture
def spot(monkeypatch):
    def install(values_eur_mwh):
        monkeypatch.setattr(app, "_fetch_spot_quarters", lambda force_refresh=False: _quarters(values_eur_mwh))
        monkeypatch.setattr(app, "_fetch_bubble_price_prediction", lambda: {})
    return install


def test_dynamic_quarters_add_surcharge_and_hourly_array_is_the_mean(spot):
    spot([100, 110, 120, 130, 200, 200, 200, 200])
    config = {"electricityTariffMode": "dynamic", "electricityDynamicSurchargeCent": 10}
    quarters = app.compute_price_buy_quarters(config, BASE, 2)
    assert len(quarters) == 8
    assert quarters[0] == pytest.approx(0.1 * VAT + 0.10, abs=1e-5)
    assert quarters[3] == pytest.approx(0.13 * VAT + 0.10, abs=1e-5)
    hourly = app.compute_price_buy_array(config, BASE, 2)
    assert hourly[0] == pytest.approx(0.115 * VAT + 0.10, abs=1e-5)
    assert hourly[1] == pytest.approx(0.2 * VAT + 0.10, abs=1e-5)


def test_dynamic_without_prices_is_none(spot):
    spot([])
    assert app.compute_price_buy_quarters({"electricityTariffMode": "dynamic", "electricityDynamicSurchargeCent": 10}, BASE, 1) is None


def test_ht_nt_window_with_quarter_precision():
    # HT Mittwoch (weekday 2) 00:30 - 01:15 (lokal), sonst NT
    config = {"electricityTariffMode": "ht_nt", "electricityHtCent": 40, "electricityNtCent": 20,
              "electricityHtWindows": [{"weekday": 2, "from": 0, "fromMinute": 30, "to": 1, "toMinute": 15}]}
    quarters = app.compute_price_buy_quarters(config, BASE, 2)
    assert quarters == [0.2, 0.2, 0.4, 0.4, 0.4, 0.2, 0.2, 0.2]
    assert app.compute_price_buy_array(config, BASE, 2) == [0.3, 0.25]


def test_existing_hour_windows_keep_working_without_minute_fields():
    config = {"electricityTariffMode": "ht_nt", "electricityHtCent": 40, "electricityNtCent": 20,
              "electricityHtWindows": [{"weekday": 2, "from": 6, "to": 22}]}
    midnight = datetime(2026, 6, 2, 22, 0, tzinfo=timezone.utc)
    hourly = app.compute_price_buy_array(config, midnight, 24)
    assert hourly[:6] == [0.2] * 6 and hourly[6:22] == [0.4] * 16 and hourly[22:] == [0.2] * 2


def test_window_over_midnight_with_minutes():
    windows = [{"weekday": 2, "from": 22, "fromMinute": 45, "to": 6, "toMinute": 15}]
    tz = ZoneInfo("Europe/Berlin")
    assert app._hour_in_ht_windows(datetime(2026, 6, 3, 23, 0, tzinfo=tz), windows)
    assert not app._hour_in_ht_windows(datetime(2026, 6, 3, 22, 30, tzinfo=tz), windows)
    assert app._hour_in_ht_windows(datetime(2026, 6, 3, 22, 45, tzinfo=tz), windows)
    assert not app._hour_in_ht_windows(datetime(2026, 6, 3, 6, 15, tzinfo=tz), windows)


def test_dynamic_variable_netzentgelt_switches_inside_the_hour(spot):
    spot([100] * 8)
    config = {"electricityTariffMode": "dynamic_variable", "electricityNetzentgeltHtCent": 17, "electricityNetzentgeltNtCent": 3,
              "electricityNetzentgeltStandardCent": 10, "electricityNetzentgeltQuarters": [2],
              "electricityNetzentgeltWindows": [{"weekday": 2, "from": 0, "fromMinute": 30, "to": 2, "tariff": "ht"}]}
    q = app.compute_price_buy_quarters(config, BASE, 2)
    spot_gross = 0.1 * VAT
    assert q == [pytest.approx(spot_gross + e, abs=1e-5) for e in (0.10, 0.10, 0.17, 0.17, 0.17, 0.17, 0.17, 0.17)]


def test_sell_quarters_direct_marketing(spot):
    spot([100, 100, 100, 100, 50, 50, 50, 50])
    config = {"electricitySellMode": "direct_marketing", "electricityDirectMarketingCostCent": 0.4}
    q = app.compute_price_sell_quarters(config, BASE, 2)
    assert q[0] == pytest.approx(0.1 - 0.004, abs=1e-5) and q[4] == pytest.approx(0.05 - 0.004, abs=1e-5)
    assert app._price_sell_hourly(config, BASE, 2) == [pytest.approx(0.096, abs=1e-5), pytest.approx(0.046, abs=1e-5)]


def test_sell_quarters_fixed_and_none():
    assert app._price_sell_quarters({"electricitySellMode": "none"}, BASE, 1) == [0.0] * 4
    assert app._price_sell_quarters({"electricitySellCent": 8}, BASE, 1) == [0.08] * 4


def test_fixed_variable_shifts_fixed_price_by_grid_fee_difference():
    config = {"electricityTariffMode": "fixed_variable", "electricityFixedCent": 30, "electricityModul3HtCent": 16,
              "electricityModul3StandardCent": 10, "electricityModul3NtCent": 1, "electricityNetzentgeltQuarters": [1, 2, 3, 4],
              "electricityNetzentgeltWindows": [{"weekday": d, "from": 0, "to": 24, "tariff": "ht"} for d in range(7)]}
    assert app.compute_price_buy_quarters(config, BASE, 1) == [0.36] * 4
    config["electricityNetzentgeltWindows"] = [{"weekday": d, "from": 0, "to": 24, "tariff": "nt"} for d in range(7)]
    assert app.compute_price_buy_quarters(config, BASE, 1) == [0.21] * 4
    config["electricityNetzentgeltQuarters"] = []
    assert app.compute_price_buy_quarters(config, BASE, 1) == [0.30] * 4
    del config["electricityModul3NtCent"]
    assert app.compute_price_buy_quarters(config, BASE, 1) is None
