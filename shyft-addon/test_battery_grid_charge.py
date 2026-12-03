"Batterie netzladen: Deckel ist nur die konfigurierte Max. Lade/Entladeleistung, kein Wert aus Home Assistant."
from datetime import datetime, timedelta, timezone

import app


def _actions(monkeypatch, max_kw, gr_b, soc_next):
    monkeypatch.setattr(app, "_is_battery_configured", lambda config: True)
    monkeypatch.setattr(app, "_discharge_shift_reserved_for_hour", lambda hour: False)
    monkeypatch.setattr(app, "is_action_type_enabled", lambda config, name: True)
    # Stand des Ladelimits in Home Assistant (von Shyft selbst geschrieben) - darf nichts deckeln.
    monkeypatch.setattr(app, "_read_mapped_numeric", lambda config, key: 0.05)
    start = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    rows = [{"GR_B": gr_b, "PV_B": 0, "SOC_B": 66, "PV_sum_44": 0}, {"GR_B": 0, "SOC_B": soc_next}]
    config = {"batteryCapacityKwh": 10, "batteryMaxChargeKw": max_kw}
    return app.compute_battery_grid_charge_actions(config, rows, [{}, {}], start, "run")


def test_ha_limit_deckelt_nicht(monkeypatch):
    action = _actions(monkeypatch, max_kw=5, gr_b=3.4, soc_next=100)[0]
    assert action["Target Value"] == 3.4
    assert action["Subtitle"] == "Laden mit 3.4 kW, von 66 % auf 100 %"


def test_konfigurierter_deckel_passt_ziel_ladestand_an(monkeypatch):
    action = _actions(monkeypatch, max_kw=2, gr_b=3.4, soc_next=100)[0]
    assert action["Target Value"] == 2.0
    assert action["Subtitle"] == "Laden mit 2.0 kW, von 66 % auf 86 %"
