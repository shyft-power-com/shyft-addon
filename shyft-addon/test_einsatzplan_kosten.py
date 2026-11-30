"""Einsatzplan-Kachel "Kosten": Bezug * Preis minus Einspeiseerloes (siehe _compute_einsatzplan_kpis)."""
import app


def _hour(cost, revenue, purchased=1.0):
    return {"usage": 1.0, "purchased": purchased, "cost": cost, "revenue": revenue, "pv_used": 0.0, "pv_fed": 0.0}


def test_kosten_are_cost_minus_revenue():
    assert app._compute_einsatzplan_kpis([_hour(1.50, 0.20), _hour(0.80, 0.0)])["kosten_eur"] == 2.10


def test_kosten_negative_when_feed_in_exceeds_purchase():
    assert app._compute_einsatzplan_kpis([_hour(0.10, 0.90), _hour(0.0, 0.50)])["kosten_eur"] == -1.30


def test_kosten_skip_hours_without_price():
    hours = [_hour(None, None), _hour(2.0, 0.5)]
    assert app._compute_einsatzplan_kpis(hours)["kosten_eur"] == 1.5


def test_kosten_none_without_priced_hours_and_for_empty():
    assert app._compute_einsatzplan_kpis([_hour(None, None)])["kosten_eur"] is None
    assert app._compute_einsatzplan_kpis([])["kosten_eur"] is None


def test_missing_revenue_counts_as_zero():
    assert app._compute_einsatzplan_kpis([_hour(1.0, None)])["kosten_eur"] == 1.0


def test_archived_hours_use_their_quarter_accurate_net_cost():
    archived = dict(_hour(1.0, 0.0), net_cost=0.8)
    assert app._compute_einsatzplan_kpis([archived, _hour(2.0, 0.5)])["kosten_eur"] == 2.3


def test_archived_hour_without_price_still_counts_via_net_cost():
    archived = dict(_hour(None, None), net_cost=0.4)
    assert app._compute_einsatzplan_kpis([archived])["kosten_eur"] == 0.4
