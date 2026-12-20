import ev_tiers


def _history(days=35):
    # 0.20 .. 0.60 EUR/kWh gleichmaessig verteilt
    n = days * 24
    return [0.20 + 0.40 * i / (n - 1) for i in range(n)]


def test_legacy_mapping():
    assert ev_tiers.charge_rule_from_legacy_soc_normal("10 %") == "sehr günstig"
    assert ev_tiers.charge_rule_from_legacy_soc_normal("20 %") == "sehr günstig"
    assert ev_tiers.charge_rule_from_legacy_soc_normal("30 %") == "mittel"
    assert ev_tiers.charge_rule_from_legacy_soc_normal("50 %") == "mittel"
    assert ev_tiers.charge_rule_from_legacy_soc_normal("60 %") == "Komfort"
    assert ev_tiers.charge_rule_from_legacy_soc_normal("80 %") == "Komfort"
    assert ev_tiers.charge_rule_from_legacy_soc_normal(None) == "mittel"
    assert ev_tiers.charge_rule_from_legacy_soc_normal("kaputt") == "mittel"


def test_charge_rule_prefers_new_key_then_legacy_then_default():
    assert ev_tiers.charge_rule({"evChargeRule": "Komfort", "evSocNormal": "10 %"}) == "Komfort"
    assert ev_tiers.charge_rule({"evSocNormal": "10 %"}) == "sehr günstig"
    assert ev_tiers.charge_rule({}) == "mittel"
    assert ev_tiers.charge_rule({"evChargeRule": "unbekannt"}) == "mittel"


def test_pv_cap_per_rule():
    assert ev_tiers.pv_surplus_soc_cap_percent({"evChargeRule": "sehr günstig"}) == 70
    assert ev_tiers.pv_surplus_soc_cap_percent({"evChargeRule": "mittel"}) == 80
    assert ev_tiers.pv_surplus_soc_cap_percent({"evChargeRule": "Komfort"}) == 90


def test_quantile_matches_numpy_style_interpolation():
    assert ev_tiers.quantile([1, 2, 3, 4], 0.5) == 2.5
    assert ev_tiers.quantile([1, 2, 3, 4], 0.0) == 1
    assert ev_tiers.quantile([1, 2, 3, 4], 1.0) == 4


def test_dynamic_tiers_mittel():
    t = ev_tiers.build_tiers("mittel", _history(), [0.3, 0.4], pv_mode=False)
    p, soc = t["p"], t["soc"]
    assert len(p) == 6 and len(soc) == 5
    # nicht steigend (konkav), Kanten aufsteigend
    assert all(a >= b for a, b in zip(p, p[1:]))
    assert all(a <= b for a, b in zip(soc, soc[1:]))
    assert p[0] == ev_tiers.EV_TIER_VALUE_HARD and soc[0] == 0.30
    # Reserve bis 35 %, Komfort bis 70 %, Sparzone bis 90 %, oben hoechstens 5 ct
    assert soc[1:4] == [0.35, 0.70, 0.90]
    assert p[1] > p[2] > p[3] > p[4]
    assert p[4] == 0.05 and p[5] == 0.05
    h = _history()
    assert abs(p[2] - round(ev_tiers.quantile(h, 0.20), 4)) < 1e-9
    assert abs(p[3] - round(ev_tiers.quantile(h, 0.10), 4)) < 1e-9


def test_dynamic_tiers_komfort_has_no_saving_zone():
    t = ev_tiers.build_tiers("Komfort", _history(), [0.3], pv_mode=False)
    # Reserve bis 45 %, Komfort bis 90 %, darueber 5 ct -> 4 verschiedene Stufen, Rest aufgefuellt
    assert t["soc"][:3] == [0.30, 0.45, 0.90]
    assert t["p"][3] == 0.05 and t["p"][4] == 0.05 and t["soc"][3:] == [1.0, 1.0]


def test_known_prices_without_history():
    t = ev_tiers.build_tiers("sehr günstig", None, [0.30, 0.25, 0.30], pv_mode=False)
    p = t["p"]
    assert t["basis"].startswith("bekannte Preise")
    # 'sehr guenstig': Reserve (bis 25 %) liegt komplett in der harten Stufe (bis 30 %)
    assert p[0] == ev_tiers.EV_TIER_VALUE_HARD and t["soc"][0] == 0.30
    assert abs(p[1] - 0.28) < 1e-9          # guenstigster + 3 ct bis zum Komfort-Ladestand
    assert p[3] == 0.05                     # darueber nur bei sehr billigem Strom


def test_short_history_falls_back_to_known_prices():
    t = ev_tiers.build_tiers("mittel", _history(days=5), [0.30], pv_mode=False)
    assert t["basis"].startswith("bekannte Preise")


def test_no_prices_no_tiers():
    assert ev_tiers.build_tiers("mittel", None, [], pv_mode=False) is None


def test_pv_mode_caps_above_reserve_and_stops_at_pv_cap():
    t = ev_tiers.build_tiers("sehr günstig", _history(), [0.3], pv_mode=True, sell_ref=0.07)
    p, soc = t["p"], t["soc"]
    # harte Stufe (bis 30 %, deckt bei 'sehr guenstig' die Reserve bis 25 % mit ab) bleibt ungedeckelt; darueber hoechstens Einspeisepreis + 3 ct bis zur PV-Grenze 70 %, danach knapp unter dem Einspeisepreis
    assert soc[:3] == [0.30, 0.50, 0.70] or soc[:2] == [0.30, 0.70]
    assert p[0] == ev_tiers.EV_TIER_VALUE_HARD
    assert abs(p[1] - 0.10) < 1e-9
    below_cap = [v for v, hi in zip(p, soc + [1.0]) if hi > 0.70 + 1e-9 and v < 0.10]
    assert below_cap and all(v <= 0.06 + 1e-9 for v in below_cap) and abs(max(below_cap) - 0.06) < 1e-9
    assert all(a >= b for a, b in zip(p, p[1:]))


def test_pv_mode_negative_feed_in_allows_full_charge():
    t = ev_tiers.build_tiers("Komfort", _history(), [0.3], pv_mode=True, sell_ref=-0.02)
    # Einspeisung kostet: Stufen oberhalb der Reserve sind ueberall nicht teurer als sell_ref + 3 ct
    assert max(t["p"][2:]) <= 0.01 + 1e-9


def test_reserve_charge_decision():
    d = ev_tiers.reserve_charge_decision
    # Start nur eingesteckt, unter 10 % und ohne andere laufende Ladung
    assert d(False, True, 3, False, 0, 0, None) == "start"
    assert d(False, True, 10, False, 0, 0, None) is None
    assert d(False, False, 3, False, 0, 0, None) is None
    assert d(False, True, None, False, 0, 0, None) is None
    assert d(False, True, 3, True, 0, 0, None) is None
    # laeuft: bis 12 % weiter, dann stoppen (oder nur beenden, wenn eine andere Ladung uebernommen hat)
    assert d(True, True, 11, False, 3.4, 60000, 0) is None
    assert d(True, True, 12, False, 3.4, 60000, 0) == "stop"
    assert d(True, True, 12, True, 3.4, 60000, 0) == "end"
    assert d(True, False, 5, False, 0, 60000, 0) == "end"
    # Wallbox laedt nicht: erst nach der Wartezeit erneut starten
    assert d(True, True, 5, False, 0, 60000, 0) is None
    assert d(True, True, 5, False, 0, ev_tiers.EV_RESERVE_RESTART_MS, 0) == "restart"
    assert d(True, True, 5, True, 0, ev_tiers.EV_RESERVE_RESTART_MS, 0) is None


def test_time_preference_applies_only_with_wallbox_and_non_dynamic_tariff():
    assert ev_tiers.time_preference_applies({}, True)  # ohne Angabe gilt der Festpreis
    assert ev_tiers.time_preference_applies({"electricityTariffMode": "fixed"}, True)
    assert ev_tiers.time_preference_applies({"electricityTariffMode": "ht_nt"}, True)
    assert ev_tiers.time_preference_applies({"electricityTariffMode": "fixed_variable"}, True)
    assert not ev_tiers.time_preference_applies({"electricityTariffMode": "dynamic"}, True)
    assert not ev_tiers.time_preference_applies({"electricityTariffMode": "dynamic_variable"}, True)
    assert not ev_tiers.time_preference_applies({"electricityTariffMode": "fixed"}, False)


def test_time_preference_fixed_price_rises_from_now():
    prices, start = ev_tiers.apply_time_preference([0.30] * 5)
    assert start == 0
    assert prices == [0.30, 0.3003, 0.3006, 0.3009, 0.3012]


def test_time_preference_starts_now_when_night_tariff_is_active():
    nt, ht = 0.25, 0.35
    prices, start = ev_tiers.apply_time_preference([nt, nt, ht, ht, nt, nt])
    assert start == 0
    assert prices == [0.25, 0.2503, 0.3506, 0.3509, 0.2512, 0.2515]


def test_time_preference_waits_for_next_night_tariff_during_high_tariff():
    nt, ht = 0.25, 0.35
    prices, start = ev_tiers.apply_time_preference([ht, ht, nt, nt, ht, nt])
    assert start == 2
    # bis zum Beginn der naechsten NT-Phase unveraendert, danach +0,03 ct je Stunde
    assert prices == [0.35, 0.35, 0.25, 0.2503, 0.3506, 0.2509]


def test_time_preference_keeps_order_of_tariff_steps():
    # Der Aufschlag ueber 72 Stunden bleibt weit unter dem HT/NT-Unterschied und dem Rundlauf-Verlust der Batterie
    prices, _ = ev_tiers.apply_time_preference([0.25] * 72)
    assert prices[-1] - prices[0] < 0.025
    assert ev_tiers.apply_time_preference([]) == ([], 0)
