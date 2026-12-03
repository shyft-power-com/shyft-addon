"""Heizung (Preissprung innerhalb der Stunde) und Warmwasser (Start verschieben) mit Viertelstundenpreisen sowie das Zusammenspiel mit _reconcile_computed_actions."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

import app

Q = app.QUARTER_MS
HOUR = 3600 * 1000
NOW = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
START = NOW
START_MS = int(START.timestamp() * 1000)


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setattr(app, "get_ha_timezone", lambda: ZoneInfo("Europe/Berlin"))
    monkeypatch.setattr(app, "is_action_type_enabled", lambda config, name: True)
    monkeypatch.setattr(app, "_is_heatpump_configured", lambda config: True)
    monkeypatch.setattr(app, "_read_mapped_bool_on", lambda *a, **k: None)
    monkeypatch.setattr(app, "_is_hot_water_device_configured", lambda config: True)
    monkeypatch.setattr(app, "dhw_max_temp_c", lambda config: 60.0)


def _prices(per_hour):
    "Viertelstundenpreise aus einer Liste von Stunden-Viererlisten"
    return [p for hour in per_hour for p in hour]


def _heat_rows(targets, hp_fh=1.0):
    return [{"T_i_Target": str(t), "T_i": "20.5", "HP_FH": str(hp_fh)} for t in targets]


CONFIG = {"hpHeatingTargetTempMin": 21}


def _heizung(monkeypatch, targets, prices, config=None):
    monkeypatch.setattr(app, "_action_quarter_prices", lambda cfg, start, hours: prices)
    return app.compute_heizung_actions(config or CONFIG, _heat_rows(targets), [], START, "run1", 10.0, 8.0, 100.0)


FLAT = [0.30] * 4
JUMP_UP_AT_30 = [0.30, 0.30, 0.37, 0.37]


def test_segments_without_jump_are_one_hour():
    assert app._heizung_segments(1, [21, 23, 19], _prices([FLAT, FLAT, FLAT])) == [(0, 4, 23)]


def test_segments_early_jump_uses_previous_end_before_and_own_value_after():
    targets = [21, 19, 23, 22]
    prices = _prices([FLAT, FLAT, JUMP_UP_AT_30, FLAT])
    assert app._heizung_segments(2, targets, prices) == [(0, 2, 19), (2, 4, 23)]
    # Vorstunde endete mit einem anderen Wert (z. B. Sprung um :45 in der Vorstunde): der gilt vor dem Sprung
    assert app._heizung_segments(2, targets, prices, prev_end=20) == [(0, 2, 20), (2, 4, 23)]


def test_segments_jump_at_15_early_and_at_45_late():
    targets = [21, 19, 23, 22]
    assert app._heizung_segments(2, targets, _prices([FLAT, FLAT, [0.30, 0.20, 0.20, 0.20], FLAT])) == [(0, 1, 19), (1, 4, 23)]
    assert app._heizung_segments(2, targets, _prices([FLAT, FLAT, [0.30, 0.30, 0.30, 0.40], FLAT])) == [(0, 3, 23), (3, 4, 22)]


def test_segments_chain_of_jumps_is_monotonic():
    # Optimierer 22, 21, 20, 19; Sprung um :45 in Stunde 1 und um :30 in Stunde 2
    targets = [22, 21, 20, 19]
    prices = _prices([FLAT, [0.30, 0.30, 0.30, 0.40], JUMP_UP_AT_30, FLAT])
    seg1 = app._heizung_segments(1, targets, prices, prev_end=22)
    assert seg1 == [(0, 3, 21), (3, 4, 20)]
    assert app._heizung_segments(2, targets, prices, prev_end=seg1[-1][2]) == [(0, 4, 20)]


def test_segments_small_jump_ignored_and_current_hour_never_split_and_equal_neighbours_collapse():
    assert app._heizung_segments(1, [21, 23, 19], _prices([FLAT, [0.30, 0.30, 0.33, 0.33], FLAT])) == [(0, 4, 23)]
    assert app._heizung_segments(0, [23, 19], _prices([JUMP_UP_AT_30, FLAT])) == [(0, 4, 23)]
    assert app._heizung_segments(1, [23, 23, 19], _prices([FLAT, JUMP_UP_AT_30, FLAT])) == [(0, 4, 23)]
    assert app._heizung_segments(1, [21, 19, 19], _prices([FLAT, [0.30, 0.30, 0.30, 0.40], FLAT])) == [(0, 4, 19)]
    assert app._heizung_segments(1, [21, 23, 19], None) == [(0, 4, 23)]


def test_compute_heizung_splits_the_hour_into_two_actions(monkeypatch):
    # Stunde 2: Preissprung um :30 -> davor der Endwert der Vorstunde (22), danach der Wert der Stunde selbst (23)
    prices = _prices([FLAT, FLAT, JUMP_UP_AT_30, FLAT])
    result = _heizung(monkeypatch, [22, 22, 23, 24], prices)
    first, second = result[2], result[(2, 2)]
    hour2 = START_MS + 2 * HOUR
    assert (first["Date Start"], first["Date End"], first["Target Value"]) == (hour2, hour2 + 2 * Q, 22)
    assert (second["Date Start"], second["Date End"], second["Target Value"]) == (hour2 + 2 * Q, hour2 + 4 * Q, 23)
    assert first["_id"] == app._heizung_action_id(START + timedelta(hours=2))
    assert second["_id"] == f"{app.HEIZUNG_ID_PREFIX}_{hour2 + 2 * Q}"
    assert first["Energy (electr)"] == pytest.approx(0.5) and second["Energy (electr)"] == pytest.approx(0.5)
    assert second["Status"] == "geplant"
    # ohne Sprung bleibt alles wie vorher (eine Aktion je Stunde)
    plain = _heizung(monkeypatch, [22, 22, 23, 24], _prices([FLAT] * 4))
    assert set(plain) == {0, 1, 2, 3} and plain[2]["Date End"] - plain[2]["Date Start"] == HOUR


def test_compute_heizung_default_temperature_segment_creates_no_action(monkeypatch):
    # Sprung um :30: davor Endwert der Vorstunde (Standard 21 -> keine Aktion), danach 23
    result = _heizung(monkeypatch, [22, 21, 23, 21], _prices([FLAT, FLAT, JUMP_UP_AT_30, FLAT]))
    assert 2 not in result and result[(2, 2)]["Target Value"] == 23
    # Sprung um :45: davor 23, danach Folgestunde = Standard 21 -> keine Aktion
    result = _heizung(monkeypatch, [22, 21, 23, 21], _prices([FLAT, FLAT, [0.30, 0.30, 0.30, 0.40], FLAT]))
    assert result[2]["Target Value"] == 23 and (2, 3) not in result


def test_compute_heizung_adjacent_jumps_follow_the_optimizer_order(monkeypatch):
    # Optimierer 22, 21, 20 (= Standard), 19; Sprung um :45 in Stunde 1, um :30 in Stunde 2: 22, 21 bis :45, dann 20 (Standard, keine Aktion), dann 19
    prices = _prices([FLAT, [0.30, 0.30, 0.30, 0.40], JUMP_UP_AT_30, FLAT])
    result = _heizung(monkeypatch, [22, 21, 20, 19], prices, config={"hpHeatingTargetTempMin": 20})
    assert result[0]["Target Value"] == 22
    assert result[1]["Target Value"] == 21 and result[1]["Date End"] == START_MS + HOUR + 3 * Q
    assert 2 not in result and (1, 3) not in result
    assert result[3]["Target Value"] == 19


def _dhw_rows(hours_with_dhw, count=6, pv_hp=0.0):
    rows = []
    for i in range(count):
        on = i in hours_with_dhw
        rows.append({"HP_HW": "1.5" if on else "0", "HP_FH": "0", "PV_HP": str(pv_hp if on else 0), "T_HW": "45"})
    return rows


def _dhw(monkeypatch, hours, prices, config=None, pv_hp=0.0):
    monkeypatch.setattr(app, "_action_quarter_prices", lambda cfg, start, hrs: prices)
    return app.compute_dhw_actions(config or {}, _dhw_rows(hours, pv_hp=pv_hp), [], START, "run1", 10.0, 8.0, 100.0)


CHEAP_AFTER_30 = [0.40, 0.40, 0.10, 0.10]


def test_dhw_start_is_shifted_when_price_drops_in_the_first_half_hour(monkeypatch):
    prices = _prices([FLAT, FLAT, CHEAP_AFTER_30, [0.12] * 4, FLAT, FLAT])
    result = _dhw(monkeypatch, {2}, prices)
    action = result[2]
    hour2 = START_MS + 2 * HOUR
    assert action["Date Start"] == hour2 + 2 * Q and action["Date End"] == hour2 + HOUR + 2 * Q
    saving = action["_qpSavingEur"]
    assert saving == pytest.approx(1.5 * (0.25 - 0.11))   # Mittel vorher 0,25, nach Verschiebung (0,10 + 0,10 + 0,12 + 0,12)/4 = 0,11
    assert action["Savings"] == pytest.approx(1.5 / 100 * 2.0 + saving)
    assert "Start" in action["Subtitle"]
    assert action["Energy (electr)"] == pytest.approx(1.5)


def test_dhw_run_of_hours_shifts_only_start_of_run_and_end_of_run(monkeypatch):
    prices = _prices([FLAT, FLAT, [0.40, 0.40, 0.10, 0.10], [0.10] * 4, [0.12] * 4, FLAT])
    result = _dhw(monkeypatch, {2, 3}, prices)
    h2, h3 = START_MS + 2 * HOUR, START_MS + 3 * HOUR
    assert result[2]["Date Start"] == h2 + 2 * Q and result[2]["Date End"] == h3
    assert result[3]["Date Start"] == h3 and result[3]["Date End"] == h3 + HOUR + 2 * Q


def test_dhw_no_shift_when_prices_rise(monkeypatch):
    prices = _prices([FLAT, FLAT, [0.10] * 4, [0.50] * 4, FLAT, FLAT])
    action = _dhw(monkeypatch, {2}, prices)[2]
    assert action["Date Start"] == START_MS + 2 * HOUR and action["Date End"] == START_MS + 3 * HOUR


def test_dhw_current_hour_is_never_shifted(monkeypatch):
    prices = _prices([CHEAP_AFTER_30, [0.12] * 4, FLAT, FLAT, FLAT, FLAT])
    action = _dhw(monkeypatch, {0}, prices)[0]
    assert action["Status"] == "aktiv" and action["Date End"] == START_MS + HOUR


def test_dhw_pv_hours_are_not_shifted(monkeypatch):
    prices = _prices([FLAT, FLAT, CHEAP_AFTER_30, [0.12] * 4, FLAT, FLAT])
    assert _dhw(monkeypatch, {2}, prices, pv_hp=1.0)[2]["Date Start"] == START_MS + 2 * HOUR


def test_dhw_without_prices_is_unchanged(monkeypatch):
    assert _dhw(monkeypatch, {2}, None)[2]["Date Start"] == START_MS + 2 * HOUR


class Store:
    def __init__(self, monkeypatch, actions):
        self.actions = actions
        monkeypatch.setattr(app, "_read_computed_actions", lambda: [dict(a) for a in self.actions])
        monkeypatch.setattr(app, "_write_computed_actions", lambda actions: setattr(self, "actions", actions))
        monkeypatch.setattr(app, "_write_current_config", lambda config: None)
        monkeypatch.setattr(app, "_is_near_hour_boundary", lambda start: False)


def _stored_heizung(start_ms, status="geplant"):
    return {"_id": f"{app.HEIZUNG_ID_PREFIX}_{start_ms}", "Action Name": app.HEIZUNG_ACTION_NAME, "Status": status, "Target Value": 22,
            "Date Start": start_ms, "Date End": start_ms + Q, "Execution Status": "yes, planned"}


def test_reconcile_replaces_stale_split_segments_of_future_hours_and_keeps_new_extras(monkeypatch):
    hour2 = START_MS + 2 * HOUR
    store = Store(monkeypatch, [_stored_heizung(hour2 + 2 * Q), _stored_heizung(hour2)])  # alter Plan: geteilte Stunde 2
    new_hour2 = _stored_heizung(hour2)
    new_hour2["Date End"] = hour2 + HOUR
    app._reconcile_computed_actions({}, app.HEIZUNG_ACTION_NAME, app.HEIZUNG_ID_PREFIX, {2: new_hour2}, START, hour_window=6)
    ids = sorted(a["_id"] for a in store.actions)
    assert ids == [new_hour2["_id"]]   # der alte Folgeabschnitt ist weg


def test_reconcile_writes_extra_segments_of_future_hours(monkeypatch):
    hour2 = START_MS + 2 * HOUR
    store = Store(monkeypatch, [])
    first = _stored_heizung(hour2)
    second = _stored_heizung(hour2 + 2 * Q)
    app._reconcile_computed_actions({}, app.HEIZUNG_ACTION_NAME, app.HEIZUNG_ID_PREFIX, {2: first, (2, 2): second}, START, hour_window=6)
    assert sorted(a["_id"] for a in store.actions) == sorted([first["_id"], second["_id"]])


def test_reconcile_keeps_running_hour0_extras(monkeypatch):
    hour0 = START_MS
    running_extra = _stored_heizung(hour0 + 2 * Q, status="aktiv")
    store = Store(monkeypatch, [running_extra])
    app._reconcile_computed_actions({}, app.HEIZUNG_ACTION_NAME, app.HEIZUNG_ID_PREFIX, {}, START, hour_window=6)
    assert [a["_id"] for a in store.actions] == [running_extra["_id"]]
