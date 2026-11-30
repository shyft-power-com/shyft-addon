"""'Auto laden' mit Viertelstunden-Plan: Plan anlegen, anwenden (Pause/Fortsetzen/Leistung), Verlaengern, Ladekontrolle."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

import app

HOUR_MS = 3600 * 1000
Q = app.QUARTER_MS
T0 = int(datetime(2026, 6, 3, 10, 0, tzinfo=timezone.utc).timestamp() * 1000)  # 12:00 Berlin


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setattr(app, "get_ha_timezone", lambda: ZoneInfo("Europe/Berlin"))
    monkeypatch.setattr(app, "compute_wallbox_max_kw", lambda config: 11.0)
    calls = []
    monkeypatch.setattr(app, "execute_car_charge_start", lambda kw: calls.append(("start", kw)))
    monkeypatch.setattr(app, "execute_car_charge_stop", lambda target_kw=None: calls.append(("stop", None)))
    monkeypatch.setattr(app, "execute_car_charge_adjust_power", lambda kw: calls.append(("adjust", kw)))
    return calls


def _action(start_ms=T0, hours=1, target=5.5, plan=None, status="aktiv", execution="yes, started", energy=None):
    action = {"_id": f"ev_{start_ms}", "Action Name": app.EV_CHARGE_ACTION_NAME, "Status": status, "Execution Status": execution,
              "Target Value": target, "Date Start": start_ms, "Date End": start_ms + hours * HOUR_MS,
              "Energy (electr)": energy if energy is not None else target * hours, "Savings": 1.0, "costsopt": 2.0, "costsbase": 3.0}
    if plan is not None:
        action["Quarter Plan"] = plan
    return action


PRICES = [0.30, 0.10, 0.20, 0.40]


def test_attach_plan_puts_energy_into_cheapest_quarters_and_adds_saving():
    action = _action(target=5.5)
    app._attach_ev_quarter_plan(action, {}, PRICES, T0, 5.5)
    plan = action["Quarter Plan"]
    assert plan == {str(T0): 0.0, str(T0 + Q): 11.0, str(T0 + 2 * Q): 11.0, str(T0 + 3 * Q): 0.0}
    saving = action["_qpSavingEur"]
    assert saving == pytest.approx(5.5 * 0.25 - (2.75 * 0.10 + 2.75 * 0.20))
    assert action["Savings"] == pytest.approx(1.0 + saving)
    assert action["costsopt"] == pytest.approx(2.0 - saving)
    assert action["costsbase"] == 3.0


def test_attach_plan_keeps_one_phase_class():
    action = _action(target=3.0, energy=3.0)
    app._attach_ev_quarter_plan(action, {}, PRICES, T0, 3.0)
    powers = [v for v in action["Quarter Plan"].values() if v > 0]
    assert all(1.38 - 1e-9 <= p <= 3.68 + 1e-9 for p in powers)
    assert sum(action["Quarter Plan"].values()) * 0.25 == pytest.approx(3.0)


def test_attach_plan_skipped_for_flat_prices():
    action = _action(target=5.5)
    app._attach_ev_quarter_plan(action, {}, [0.2] * 4, T0, 5.5)
    assert "Quarter Plan" not in action or action["_qpSavingEur"] == 0


def test_attach_plan_skipped_when_energy_does_not_fit():
    action = _action(target=20.0, energy=20.0)
    app._attach_ev_quarter_plan(action, {}, PRICES, T0, 11.0)
    assert "Quarter Plan" not in action


def test_attach_plan_for_started_hour_ignores_elapsed_quarters():
    action = _action(start_ms=T0 + 2 * Q + 5 * 60 * 1000, target=5.5, energy=1.2)  # 12:35 gestartet
    action["Date End"] = T0 + HOUR_MS
    app._attach_ev_quarter_plan(action, {}, PRICES, T0, 5.5)
    plan = action["Quarter Plan"]
    assert str(T0) not in plan and str(T0 + Q) not in plan
    assert sum(plan.values()) > 0


def test_apply_pauses_resumes_and_adjusts(env):
    calls = env
    plan = {str(T0): 11.0, str(T0 + Q): 0.0, str(T0 + 2 * Q): 5.0, str(T0 + 3 * Q): 8.0}
    action = _action(plan=plan)
    action["_qp"] = {"on": True, "kw": 11.0, "logged_hour": T0}

    assert app._apply_ev_quarter_plan(action, T0 + 20 * 60 * 1000, {})        # 12:20 -> Viertelstunde 12:15: pausiert
    assert calls[-1] == ("stop", None) and action["_qp"]["on"] is False
    assert "pausiert" in action["Log"]

    assert not app._apply_ev_quarter_plan(action, T0 + 25 * 60 * 1000, {})    # nochmal in derselben Viertelstunde: nichts zu tun
    assert len(calls) == 1

    assert app._apply_ev_quarter_plan(action, T0 + 31 * 60 * 1000, {})        # 12:30 -> 5 kW: fortsetzen
    assert calls[-1] == ("start", 5.0) and action["_qp"] == {"on": True, "kw": 5.0, "logged_hour": T0}
    assert "fortgesetzt" in action["Log"]

    assert app._apply_ev_quarter_plan(action, T0 + 46 * 60 * 1000, {})        # 12:45 -> 8 kW, gleiche Phasenzahl: nur Leistung
    assert calls[-1] == ("adjust", 8.0)
    assert "von 5,0 auf 8,0 kW" in action["Log"]


def test_apply_phase_change_restarts(env):
    calls = env
    plan = {str(T0): 3.0, str(T0 + Q): 8.0}
    action = _action(plan=plan)
    action["_qp"] = {"on": True, "kw": 3.0, "logged_hour": T0}
    app._apply_ev_quarter_plan(action, T0 + Q + 1000, {})
    assert calls == [("start", 8.0)]


def test_apply_logs_hour_plan_once(env):
    plan = {str(T0 + q * Q): 11.0 for q in range(4)}
    action = _action(plan=plan)
    action["_qp"] = {"on": True, "kw": 11.0}
    assert app._apply_ev_quarter_plan(action, T0 + 10 * 1000, {})
    assert action["Log"].count("Viertelstunden-Plan") == 1
    assert not app._apply_ev_quarter_plan(action, T0 + 20 * 1000, {})
    assert action["Log"].count("Viertelstunden-Plan") == 1


def test_apply_failure_is_logged_and_state_kept(monkeypatch, env):
    def boom():
        raise Exception("Wallbox offline")
    monkeypatch.setattr(app, "execute_car_charge_stop", lambda target_kw=None: boom())
    action = _action(plan={str(T0): 0.0})
    action["_qp"] = {"on": True, "kw": 11.0, "logged_hour": T0}
    assert app._apply_ev_quarter_plan(action, T0 + 1000, {})
    assert action["_qp"]["on"] is True
    assert "fehlgeschlagen" in action["Log"] and "Wallbox offline" in action["Log"]


def test_apply_without_plan_resumes_a_paused_wallbox(env):
    calls = env
    action = _action(target=7.0)
    action["_qp"] = {"on": False, "kw": 0.0}
    assert app._apply_ev_quarter_plan(action, T0 + 1000, {})
    assert calls == [("start", 7.0)]


def test_apply_without_plan_and_running_does_nothing(env):
    assert not app._apply_ev_quarter_plan(_action(), T0 + 1000, {})
    assert env == []


def test_extension_merges_plans_and_skips_device_call(env):
    calls = env
    first = _action(start_ms=T0, plan={str(T0): 11.0, str(T0 + Q): 0.0, str(T0 + 2 * Q): 11.0, str(T0 + 3 * Q): 0.0}, target=5.5)
    second = _action(start_ms=T0 + HOUR_MS, plan={str(T0 + HOUR_MS + q * Q): 6.0 for q in range(4)}, target=6.0, status="geplant", execution="yes, planned")
    assert app._extend_into_next_hour([first, second], first) is second
    assert len(first["Quarter Plan"]) == 8
    assert first["Date End"] == T0 + 2 * HOUR_MS and first["Target Value"] == 6.0
    assert calls == []   # die Leistung stellt der Viertelstunden-Poll


def test_extension_with_plan_only_on_one_side_uses_flat_plan_for_the_other(env):
    first = _action(start_ms=T0, target=5.5)
    second = _action(start_ms=T0 + HOUR_MS, plan={str(T0 + HOUR_MS): 11.0, str(T0 + HOUR_MS + Q): 0.0}, target=5.5, status="geplant", execution="yes, planned")
    app._extend_into_next_hour([first, second], first)
    assert first["Quarter Plan"][str(T0 + 2 * Q)] == 5.5 and first["Quarter Plan"][str(T0 + HOUR_MS + Q)] == 0.0


def test_merge_keeps_past_quarters_and_takes_new_future_ones():
    old = {str(T0): 11.0, str(T0 + Q): 0.0, str(T0 + 2 * Q): 11.0, str(T0 + 3 * Q): 0.0}
    new = {str(T0 + Q): 5.0, str(T0 + 2 * Q): 6.0, str(T0 + 3 * Q): 7.0}
    merged = app._merge_quarter_plans(old, new, T0 + Q + 1000)
    assert merged == {str(T0): 11.0, str(T0 + Q): 0.0, str(T0 + 2 * Q): 6.0, str(T0 + 3 * Q): 7.0}
    assert app._merge_quarter_plans(None, None, T0) is None


def test_quarter_kw_lookup():
    action = _action(plan={str(T0 + Q): 4.5})
    assert app._ev_quarter_kw(action, T0 + Q + 5000) == 4.5
    assert app._ev_quarter_kw(action, T0 + 5000) is None
    assert app._ev_quarter_kw(_action(), T0) is None


def test_monitor_does_not_check_paused_quarter_and_uses_quarter_target(monkeypatch):
    seen = {}

    def fake_step(state, target_kw, live_kw, paused_reason, now_ms, start, end, check_deviation, status):
        seen.update(target=target_kw, paused=paused_reason)
        return {"messages": [], "retry": False, "error": None}

    monkeypatch.setattr(app, "ev_charge_check_step", fake_step)
    monkeypatch.setattr(app, "_read_mapped_raw_state", lambda config, key: None)
    monkeypatch.setattr(app, "_update_computed_action", lambda action: None)
    action = _action(plan={str(T0): 0.0, str(T0 + Q): 9.0}, target=5.0)
    app._ev_check_computed_action(action, {}, 0.0, None, T0 + 1000)
    assert seen["paused"] and "pausiert" in seen["paused"]
    app._ev_check_computed_action(action, {}, 9.0, None, T0 + Q + 1000)
    assert seen["paused"] is None and seen["target"] == 9.0


def test_quarter_control_flag_defaults_on_and_can_be_switched_off():
    assert app.is_quarter_control_enabled({}, "Auto laden")
    assert not app.is_quarter_control_enabled({"quarterHourControl": {"car_charge_start": False}}, "Auto laden")
    assert app.is_quarter_control_enabled({"quarterHourControl": {"car_charge_start": False}}, "Warmwasser")
    assert not app.is_quarter_control_enabled({}, "Batterie netzladen")
