"""Effektiver Strompreis je Plan-Stunde aus dem Optimierungsergebnis (output_csv) - Grundlage des
gepushten Home-Assistant-Sensors sensor.shyft_strompreis (siehe push_effective_price_sensor in app.py).

Bewusst NICHT der Boersen-/Netzpreis, sondern die tatsaechlichen Stromkosten je kWh laut Plan (Nutzer-Vorgabe):

    Preis = costs_opt / X_sum

costs_opt sind die vom Optimierer berechneten Kosten der Stunde, X_sum der Verbrauch der Stunde. Weil PV- und
Batteriestrom in costs_opt nichts kosten, ergibt das automatisch den gewichteten Preis aus PV-, Batterie- und
Netzstrom.
"""
import csv
import io

# Unterhalb dieser Verbrauchsmenge (kWh) ist das Verhaeltnis nicht aussagekraeftig - dann gilt der Netzpreis.
MIN_USAGE_KWH = 0.01


def _f(row, key):
    try:
        value = float(row.get(key) or 0.0)
    except (TypeError, ValueError):
        return 0.0
    return value if value == value and abs(value) != float("inf") else 0.0  # NaN/Inf -> 0


def compute_hourly_prices(input_csv, output_csv):
    """Liste je output_csv-Zeile (Zeile 0 = Startstunde des Laufs): {"price": costs_opt / X_sum in EUR/kWh,
    "grid_price": p_buy aus input_csv}. Leere Liste ohne Daten. Bei (fast) keinem Verbrauch gilt der Netzpreis."""
    if not output_csv:
        return []
    in_rows = list(csv.DictReader(io.StringIO(input_csv or ""), delimiter=";"))
    result = []
    for i, row in enumerate(csv.DictReader(io.StringIO(output_csv))):
        grid_price = _f(in_rows[i], "p_buy") if i < len(in_rows) else None
        usage = _f(row, "X_sum")
        if usage >= MIN_USAGE_KWH:
            price = _f(row, "costs_opt") / usage
        else:
            price = grid_price if grid_price is not None else 0.0
        result.append({"price": round(price, 4), "grid_price": None if grid_price is None else round(grid_price, 4)})
    return result
