"""Effektiver Strompreis je Plan-Stunde aus dem Optimierungsergebnis (output_csv) - Grundlage des
gepushten Home-Assistant-Sensors sensor.shyft_strompreis (siehe push_effective_price_sensor in app.py).

Bewusst NICHT der Boersen-/Netzpreis, sondern was eine im Haus verbrauchte Kilowattstunde laut Plan kostet,
gewichtet nach Herkunft (Nutzer-Vorgabe):

    Preis = Summe(Energie je Herkunft * Preis der Herkunft) / Summe(Energie)

  - Netzstrom (GR_*):   p_buy der Stunde
  - PV-Strom (PV_*):    p_sell der Stunde - die entgangene Einspeiseverguetung (0 ohne Einspeisung)
  - BHKW-Strom (CO_*):  Gaskosten je erzeugter kWh (Rest von costs_opt nach Abzug des Netzbezugs)
  - Batteriestrom (B_*): der Ladepreis des Batterieinhalts, mitgefuehrt ueber den Plan (gleitender Mittelwert):
      * Laden: jede geladene kWh bringt ihren Herkunftspreis mit (GR_B zu p_buy, PV_B zu p_sell, CO_B zu BHKW-Kosten),
        gespeichert werden davon nur ETA kWh (Ladeverlust).
      * Entladen: fuer 1 kWh aus der Batterie werden 1/ETA kWh Inhalt verbraucht (Entladeverlust) - Preis =
        mittlerer Preis des Inhalts / ETA.
      * Der Inhalt zu Planbeginn (SOC_B der ersten Zeile) hat keinen bekannten Ladepreis; er wird mit dem mittleren
        Ladepreis aller Ladungen im Plan bewertet (ohne Ladung im Plan: Netzpreis der ersten Stunde).
    ETA (Wirkungsgrad je Richtung) wird aus dem Lauf selbst abgelesen (SOC-Aenderung vs. Lade-/Entlademenge),
    sonst DEFAULT_ETA - der Wert, mit dem der Optimierer rechnet.

Verbraucher sind Haus (DE), Waermepumpe (HP), sonstiges Geraet (OD) und Auto (EV) - zusammen X_sum. Das Laden der
Batterie ist kein Verbrauch: seine Kosten stecken im Ladepreis des Inhalts und tauchen beim Entladen wieder auf.
"""
import csv
import io
import statistics

CONSUMERS = ("DE", "HP", "OD", "EV")
DEFAULT_ETA = 0.92
# Unterhalb dieser Verbrauchsmenge (kWh) ist das Verhaeltnis nicht aussagekraeftig - dann gilt der Netzpreis.
MIN_USAGE_KWH = 0.01


def _f(row, key):
    try:
        value = float(row.get(key) or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return value if value == value and abs(value) != float("inf") else 0.0  # NaN/Inf -> 0


def _pos(row, key):
    return max(0.0, _f(row, key))


def _battery_in(row):
    return sum(_pos(row, f"{s}_B") for s in ("PV", "GR", "CO"))


def _battery_out(row):
    return sum(_pos(row, f"B_{c}") for c in CONSUMERS)


def _eta(out_rows, capacity_kwh):
    "Wirkungsgrad je Richtung aus Stunden mit reinem Laden bzw. Entladen (SOC_B = Stand zu Stundenbeginn, in %)."
    if capacity_kwh <= 0:
        return DEFAULT_ETA
    ratios = []
    for row, nxt in zip(out_rows, out_rows[1:]):
        if row.get("SOC_B") in (None, "") or nxt.get("SOC_B") in (None, ""):
            continue
        delta = (_f(nxt, "SOC_B") - _f(row, "SOC_B")) / 100 * capacity_kwh
        b_in, b_out = _battery_in(row), _battery_out(row)
        if b_in > 0.3 and b_out < 0.01 and delta > 0:
            ratios.append(delta / b_in)
        elif b_out > 0.3 and b_in < 0.01 and delta < 0:
            ratios.append(b_out / -delta)
    eta = statistics.median(ratios) if ratios else DEFAULT_ETA
    return eta if 0.5 <= eta <= 1.0 else DEFAULT_ETA


def compute_hourly_prices(input_csv, output_csv):
    """Liste je output_csv-Zeile (Zeile 0 = Startstunde des Laufs): {"price": effektiver Preis EUR/kWh,
    "grid_price": p_buy, "battery_price": Preis einer kWh aus der Batterie in dieser Stunde}. Leere Liste ohne Daten.
    input_csv (Semikolon-getrennt) liefert p_buy/p_sell je Stunde sowie Kapazitaet und Start-SOC der Batterie."""
    if not output_csv:
        return []
    in_rows = list(csv.DictReader(io.StringIO(input_csv or ""), delimiter=";"))
    out_rows = list(csv.DictReader(io.StringIO(output_csv)))
    if not out_rows:
        return []

    hours = []
    for i, row in enumerate(out_rows):
        src = in_rows[i] if i < len(in_rows) else (in_rows[-1] if in_rows else {})
        p_buy, p_sell = _f(src, "p_buy"), _f(src, "p_sell")
        co_total = sum(_pos(row, f"CO_{c}") for c in CONSUMERS + ("B", "GR"))
        grid_import = sum(_pos(row, f"GR_{c}") for c in CONSUMERS + ("B",))
        co_cost = max(0.0, _f(row, "costs_opt") - grid_import * p_buy) / co_total if co_total > 0 else 0.0
        charge_kwh = _battery_in(row)
        charge_cost = _pos(row, "GR_B") * p_buy + _pos(row, "PV_B") * p_sell + _pos(row, "CO_B") * co_cost
        hours.append({"row": row, "p_buy": p_buy, "p_sell": p_sell, "co_cost": co_cost,
                      "charge_kwh": charge_kwh, "charge_cost": charge_cost})

    first_in = in_rows[0] if in_rows else {}
    capacity = _f(first_in, "b_soc_max_kWh")
    eta = _eta(out_rows, capacity)
    soc0 = _f(out_rows[0], "SOC_B") if out_rows[0].get("SOC_B") not in (None, "") else _f(first_in, "SOC_b_0_percent")

    total_charge = sum(h["charge_kwh"] for h in hours)
    initial_price = (sum(h["charge_cost"] for h in hours) / total_charge) if total_charge > 0 else hours[0]["p_buy"]
    # Batterieinhalt: gespeicherte kWh und deren Wert (EUR); Preis je gespeicherter kWh = value / stored.
    stored = max(0.0, soc0 / 100 * capacity)
    value = stored * initial_price / eta  # je gespeicherter kWh wurden 1/eta kWh zum Ladepreis geladen

    result = []
    for h in hours:
        row = h["row"]
        # Erst die Ladung der Stunde in den Inhalt aufnehmen, dann entladen.
        stored += h["charge_kwh"] * eta
        value += h["charge_cost"]
        stored_price = value / stored if stored > 1e-6 else initial_price / eta
        battery_price = stored_price / eta
        needed = _battery_out(row) / eta
        value -= min(needed, stored) * stored_price
        stored = max(0.0, stored - needed)
        if stored <= 1e-6:
            stored, value = 0.0, 0.0

        usage = cost = 0.0
        for c in CONSUMERS:
            gr, pv, b, co = (_pos(row, f"{s}_{c}") for s in ("GR", "PV", "B", "CO"))
            usage += gr + pv + b + co
            cost += gr * h["p_buy"] + pv * h["p_sell"] + b * battery_price + co * h["co_cost"]
        price = cost / usage if usage >= MIN_USAGE_KWH else h["p_buy"]
        result.append({"price": round(price, 4), "grid_price": round(h["p_buy"], 4), "battery_price": round(battery_price, 4)})
    return result
