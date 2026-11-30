"""'Auto laden' ueber die volle Stunde: gleiche Phasenzahl -> Aktion verlaengern (Leistung anpassen), Phasenwechsel -> beenden und neu starten."""
import pytest

import app

HOUR_MS = 3600 * 1000


def _action(action_id, start, target, status="geplant", **extra):
    action = {"_id": action_id, "Action Name": app.EV_CHARGE_ACTION_NAME, "Status": status, "Target Value": target,
              "Date Start": start, "Date End": start + HOUR_MS, "Energy (electr)": target, "Savings": 1.0,
              "Execution Status": "yes, started" if status == "aktiv" else "yes, planned"}
    action.update(extra)
    return action


@pytest.fixture
def adjustments(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "execute_car_charge_adjust_power", lambda kw: calls.append(kw))
    return calls


def test_same_phase_count_extends_and_adjusts_power(adjustments):
    current, nxt = _action("a", 0, 7.4, "aktiv"), _action("b", HOUR_MS, 5.0)
    absorbed = app._extend_into_next_hour([current, nxt], current)
    assert absorbed is nxt
    assert current["Date End"] == 2 * HOUR_MS
    assert current["Target Value"] == 5.0
    assert current["Energy (electr)"] == 12.4
    assert adjustments == [5.0]
    assert "Leistung von 7,4 auf 5,0 kW" in current["Log"]


def test_one_phase_to_three_phase_is_not_extended(adjustments):
    current, nxt = _action("a", 0, 3.0, "aktiv"), _action("b", HOUR_MS, 7.4)
    assert app._extend_into_next_hour([current, nxt], current) is None
    assert current["Target Value"] == 3.0
    assert adjustments == []


def test_three_phase_to_one_phase_is_not_extended(adjustments):
    current, nxt = _action("a", 0, 11.0, "aktiv"), _action("b", HOUR_MS, 2.0)
    assert app._extend_into_next_hour([current, nxt], current) is None
    assert adjustments == []


def test_equal_target_extends_without_device_call(adjustments):
    current, nxt = _action("a", 0, 7.4, "aktiv"), _action("b", HOUR_MS, 7.4)
    assert app._extend_into_next_hour([current, nxt], current) is nxt
    assert adjustments == []
    assert "Log" not in current


def test_pv_surplus_actions_are_not_phase_extended(adjustments):
    current, nxt = _action("a", 0, 7.4, "aktiv", **{"PV Surplus": True}), _action("b", HOUR_MS, 5.0)
    assert app._extend_into_next_hour([current, nxt], current) is None
    assert adjustments == []


def test_not_really_started_only_logs(adjustments):
    current, nxt = _action("a", 0, 7.4, "aktiv"), _action("b", HOUR_MS, 5.0)
    current["Execution Status"] = "no, deactivated"
    assert app._extend_into_next_hour([current, nxt], current) is nxt
    assert adjustments == []
    assert current["Target Value"] == 5.0


def test_failed_adjustment_is_logged_but_still_extended(monkeypatch):
    def boom(kw):
        raise Exception("Wallbox nicht erreichbar")
    monkeypatch.setattr(app, "execute_car_charge_adjust_power", boom)
    current, nxt = _action("a", 0, 7.4, "aktiv"), _action("b", HOUR_MS, 5.0)
    assert app._extend_into_next_hour([current, nxt], current) is nxt
    assert "Umstellen fehlgeschlagen: Wallbox nicht erreichbar" in current["Log"]


def test_other_action_types_still_need_equal_target(adjustments):
    current = _action("a", 0, 21.0, "aktiv", **{"Action Name": "Heizung Soll-Temperatur"})
    nxt = _action("b", HOUR_MS, 22.0, **{"Action Name": "Heizung Soll-Temperatur"})
    assert app._extend_into_next_hour([current, nxt], current) is None


def test_chain_of_three_hours(adjustments):
    a, b, c = _action("a", 0, 7.4, "aktiv"), _action("b", HOUR_MS, 5.0), _action("c", 2 * HOUR_MS, 4.0)
    group = [a, b, c]
    assert app._extend_into_next_hour(group, a) is b
    group.remove(b)
    assert app._extend_into_next_hour(group, a) is c
    assert a["Date End"] == 3 * HOUR_MS and a["Target Value"] == 4.0
    assert adjustments == [5.0, 4.0]
