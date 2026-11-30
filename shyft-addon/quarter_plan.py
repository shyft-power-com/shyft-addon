"""Viertelstunden-Planung innerhalb einer vom Optimierer berechneten Stunde.

Der Optimierer rechnet stuendlich (Stundenpreis = Durchschnitt der vier Viertelstundenpreise). Die Funktionen hier verteilen die Energie bzw. den Start
einer Aktion INNERHALB der Stunde auf die guenstigsten Viertelstunden - die Energie je Stunde bleibt dabei immer exakt wie vom Optimierer geplant.
Reine Funktionen ohne Seiteneffekte (siehe test_quarter_plan.py); die Anbindung an Aktionen und Geraete steht in app.py.
"""
from itertools import combinations

QUARTER_HOURS = 0.25
ENERGY_EPSILON = 1e-9


def _switch_count(active, usable):
    "Zahl der Wechsel (an<->aus) zwischen den nutzbaren aufeinanderfolgenden Viertelstunden einer Stunde."
    flags = [active[i] for i in range(len(active)) if usable[i]]
    return sum(1 for a, b in zip(flags, flags[1:]) if a != b)


def allocate_quarters(energy_kwh, prices, max_kw, min_kw=0.0, fractions=None, max_switches=2):
    """Verteilt energy_kwh einer Stunde auf ihre vier Viertelstunden: guenstigste Viertelstunden zuerst mit max_kw, nur der Rest geht in teurere. Jede
    aktive Viertelstunde laeuft mit mindestens min_kw (Wallbox-Minimum) - ein darunter liegender Rest wird aus der naechst-guenstigeren Viertelstunde
    aufgefuellt (kleinere Energie dort), pausierte Energie also auf die uebrigen Viertelstunden umgelegt. Hoechstens max_switches Wechsel zwischen
    "laedt" und "pausiert" innerhalb der Stunde (schont Wallbox und Auto).

    prices: vier Preise (EUR/kWh); fractions: Anteil jeder Viertelstunde, der noch bevorsteht (1.0 = ganz; fuer die laufende Stunde 0.0 fuer vergangene und
    <1 fuer die angebrochene Viertelstunde). Gibt (Leistung je Viertelstunde in kW, ueberschuessige Energie kWh) zurueck: die Leistung gilt fuer den
    (restlichen) Teil der Viertelstunde, der Rest ist Energie, die in die Stunde nicht mehr passt (max_kw zu klein). (None, 0.0), wenn die Energie sich
    nicht sinnvoll aufteilen laesst (z.B. weniger als das Minimum einer Viertelstunde) - der Aufrufer bleibt dann beim gleichmaessigen Stundenwert."""
    fractions = list(fractions) if fractions is not None else [1.0, 1.0, 1.0, 1.0]
    usable = [f > 1e-6 for f in fractions]
    if len(prices) != 4 or len(fractions) != 4 or not any(usable) or max_kw <= 0:
        return None, 0.0
    if energy_kwh <= ENERGY_EPSILON:
        return [0.0] * 4, 0.0
    cap = [max_kw * QUARTER_HOURS * fractions[i] for i in range(4)]
    low = [min_kw * QUARTER_HOURS * fractions[i] for i in range(4)]
    total_cap = sum(cap)
    overflow = max(0.0, energy_kwh - total_cap)
    energy = min(energy_kwh, total_cap)

    candidates = []  # (Kosten, Wechsel, Menge aktiver Viertelstunden, Aufteilung)
    usable_idx = [i for i in range(4) if usable[i]]
    for size in range(1, len(usable_idx) + 1):
        for subset in combinations(usable_idx, size):
            if sum(cap[i] for i in subset) < energy - ENERGY_EPSILON or sum(low[i] for i in subset) > energy + ENERGY_EPSILON:
                continue
            split = {i: low[i] for i in subset}
            remaining = energy - sum(low[i] for i in subset)
            for i in sorted(subset, key=lambda k: (prices[k], k)):
                add = min(cap[i] - low[i], remaining)
                split[i] += add
                remaining -= add
            cost = sum(prices[i] * split[i] for i in subset)
            active = [i in split for i in range(4)]
            candidates.append((cost, _switch_count(active, usable), size, split))
    if not candidates:
        return None, 0.0
    allowed = [c for c in candidates if c[1] <= max_switches] or candidates
    cost, _, _, split = min(allowed, key=lambda c: (round(c[0], 9), c[1], c[2]))
    powers = [round(split[i] / (QUARTER_HOURS * fractions[i]), 4) if i in split else 0.0 for i in range(4)]
    return powers, overflow


def plan_energy_cost(powers, prices, fractions=None):
    "Kosten (EUR) einer Leistungsverteilung powers (kW je Viertelstunde) zu den Viertelstundenpreisen."
    fractions = fractions if fractions is not None else [1.0] * 4
    return sum(p * QUARTER_HOURS * f * price for p, f, price in zip(powers, fractions, prices))


def flat_plan_cost(powers, prices, fractions=None):
    """Kosten derselben Energie bei gleichmaessiger Verteilung ueber die nutzbaren Viertelstunden (also zum Durchschnittspreis, was der Optimierer annimmt) -
    Vergleichswert fuer die zusaetzliche Ersparnis der Viertelstunden-Planung."""
    fractions = fractions if fractions is not None else [1.0] * 4
    energy = sum(p * QUARTER_HOURS * f for p, f in zip(powers, fractions))
    weights = [f for f in fractions]
    total_weight = sum(weights)
    if total_weight <= 0:
        return 0.0
    return sum(energy * (w / total_weight) * price for w, price in zip(weights, prices))


def best_start_shift(prices, run_quarters, max_shift_quarters=2, min_gain_eur_per_kwh=0.002):
    """Waehlt die Verschiebung (in Viertelstunden, 0..max_shift_quarters) fuer den Start eines Vorgangs, der run_quarters Viertelstunden laeuft - z.B. Warmwasser,
    das typischerweise bis zu 60 Minuten dauert: verglichen wird der Durchschnittspreis des Fensters [s, s+run_quarters) fuer jede Verschiebung s (prices
    beginnt am geplanten Start). Das ist dieselbe Regel wie "sinkt der Preis in den ersten 15/30 Minuten staerker, als er danach steigt": das teure Anfangsstueck
    faellt weg, das neue Endstueck kommt dazu. Verschoben wird nur, wenn der Durchschnitt dadurch um mindestens min_gain_eur_per_kwh sinkt; bei Gleichstand gewinnt
    die kleinere Verschiebung. Reichen die Preise fuer eine Verschiebung nicht, wird sie nicht in Betracht gezogen.
    Gibt (Verschiebung in Viertelstunden, Durchschnittspreis ohne, Durchschnittspreis mit Verschiebung) zurueck."""
    if run_quarters <= 0 or len(prices) < run_quarters:
        return 0, None, None

    def average(shift):
        window = prices[shift:shift + run_quarters]
        return sum(window) / len(window) if len(window) == run_quarters else None

    nominal = average(0)
    best_shift, best_avg = 0, nominal
    for shift in range(1, max_shift_quarters + 1):
        candidate = average(shift)
        if candidate is not None and candidate < best_avg - 1e-12:
            best_shift, best_avg = shift, candidate
    if nominal - best_avg < min_gain_eur_per_kwh:
        return 0, nominal, nominal
    return best_shift, nominal, best_avg


def largest_price_step(prices, threshold_eur=0.04):
    """Die groesste Preisstufe zwischen zwei aufeinanderfolgenden Viertelstunden EINER Stunde (prices: vier Preise): (k, Betrag) mit k = Index der ersten
    Viertelstunde NACH dem Sprung (1..3), wenn der Betrag groesser als threshold_eur ist, sonst (None, 0). Bei gleich grossen Spruengen gewinnt der fruehere."""
    best_k, best_step = None, 0.0
    for k in range(1, len(prices)):
        step = abs(prices[k] - prices[k - 1])
        if step > threshold_eur + 1e-9 and step > best_step + 1e-12:
            best_k, best_step = k, step
    return best_k, best_step
