"""Effektiver Strompreis je Plan-Stunde aus dem Optimierungsergebnis (output_csv) - Grundlage des
gepushten Home-Assistant-Sensors sensor.shyft_strompreis (siehe push_effective_price_sensor in app.py).

Bewusst NICHT der Boersen-/Netzpreis, sondern das, was eine Kilowattstunde im Haus in dieser Stunde laut
Plan tatsaechlich kostet - gewichtet nach Herkunft (Nutzer-Vorgabe):

    Preis = Kosten der verbrauchten Energie / Verbrauch

  - PV-Strom (PV_*):        0 EUR/kWh
  - Netzstrom (GR_*):       p_buy der Stunde (input_csv)
  - BHKW-Strom (CO_*):      die Gaskosten der Stunde je erzeugter kWh. costs_opt enthaelt neben dem
                            Netzbezug (GR * p_buy) ggf. die Gaskosten; der Rest von costs_opt nach Abzug
                            des Netzbezugs wird deshalb auf die BHKW-Erzeugung der Stunde verteilt.
  - Batteriestrom (B_*):    der mittlere Preis der im Planungszeitraum in die Batterie geladenen Energie
                            (PV_B kostenlos, GR_B zu p_buy, CO_B zu BHKW-Kosten). Ohne Ladung im Plan 0.

Verbraucher sind Haus (DE), Waermepumpe (HP), sonstiges Geraet (OD) und Auto (EV) - zusammen X_sum.
Das Laden der Batterie selbst ist kein Verbrauch: dessen Kosten landen ueber den Batteriepreis in den
Stunden, in denen die Batterie wieder entladen wird. Sonst wuerde eine Stunde mit Netzladen absurd teuer
und eine Stunde mit Batterieentladung kostenlos wirken.
"""
import csv
import io

CONSUMERS = ("DE", "HP", "OD", "EV")
# Unterhalb dieser Verbrauchsmenge (kWh) ist das Verhaeltnis nicht aussagekraeftig - dann gilt der Netzpreis.
MIN_USAGE_KWH = 0.01


def _f(row, key):
    try:
        value = float(row.get(key) or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return value if value == value and abs(value) != float("inf") else 0.0  # NaN/Inf -> 0


def _flow(row, source, consumer):
    return max(0.0, _f(row, f"{source}_{consumer}"))


def _co_unit_cost(row, p_buy):
    "Gaskosten je kWh BHKW-Strom in dieser Stunde (Rest von costs_opt nach Abzug des Netzbezugs), 0 ohne BHKW."
    co_total = sum(max(0.0, _f(row, f"CO_{c}")) for c in CONSUMERS + ("B", "GR"))
    if co_total <= 0:
        return 0.0
    grid_import = sum(_flow(row, "GR", c) for c in CONSUMERS + ("B",))
    gas_cost = max(0.0, _f(row, "costs_opt") - grid_import * p_buy)
    return gas_cost / co_total


def compute_hourly_prices(input_csv, output_csv):
    """Liste je output_csv-Zeile (Zeile 0 = Startstunde des Laufs): {"price": EUR/kWh effektiv, "grid_price": p_buy}.
    Leere Liste ohne Daten. input_csv liefert p_buy (Semikolon-getrennt, gleiche Stundenzuordnung wie output_csv)."""
    if not input_csv or not output_csv:
        return []
    in_rows = list(csv.DictReader(io.StringIO(input_csv), delimiter=";"))
    out_rows = list(csv.DictReader(io.StringIO(output_csv)))
    if not out_rows:
        return []

    hours = []
    for i, row in enumerate(out_rows):
        p_buy = _f(in_rows[i], "p_buy") if i < len(in_rows) else None
        if p_buy is None:
            # input_csv kuerzer als output_csv: Netzpreis aus Kosten/Netzbezug der Stunde, sonst den letzten bekannten.
            grid_import = sum(_flow(row, "GR", c) for c in CONSUMERS + ("B",))
            p_buy = _f(row, "costs_opt") / grid_import if grid_import > 0 else (hours[-1]["grid_price"] if hours else 0.0)
        hours.append({"row": row, "grid_price": p_buy, "co_cost": _co_unit_cost(row, p_buy)})

    # Mittlerer Preis der in die Batterie geladenen Energie ueber den ganzen Plan.
    charged_kwh = charged_cost = 0.0
    for h in hours:
        row = h["row"]
        pv_b, gr_b, co_b = (max(0.0, _f(row, k)) for k in ("PV_B", "GR_B", "CO_B"))
        charged_kwh += pv_b + gr_b + co_b
        charged_cost += gr_b * h["grid_price"] + co_b * h["co_cost"]
    battery_price = charged_cost / charged_kwh if charged_kwh > 0 else 0.0

    result = []
    for h in hours:
        row, p_buy = h["row"], h["grid_price"]
        usage = cost = 0.0
        for c in CONSUMERS:
            pv, b, gr, co = (_flow(row, s, c) for s in ("PV", "B", "GR", "CO"))
            usage += pv + b + gr + co
            cost += b * battery_price + gr * p_buy + co * h["co_cost"]
        if usage < MIN_USAGE_KWH:
            # Aeltere Laeufe ohne Fluss-Spalten oder praktisch kein Verbrauch: Kosten/Verbrauch aus den Summenspalten,
            # zuletzt der Netzpreis.
            x_sum = _f(row, "X_sum")
            price = _f(row, "costs_opt") / x_sum if x_sum >= MIN_USAGE_KWH else p_buy
        else:
            price = cost / usage
        result.append({"price": round(price, 4), "grid_price": round(p_buy, 4)})
    return result
