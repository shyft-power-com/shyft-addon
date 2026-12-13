"""§ 14a Modul 3: Netzentgelte je Netzbetreiber aus der Community-Datenbank Par14a-Database
(https://github.com/the78mole/Par14a-Database, Daten unter CC BY 4.0). Je Jahr eine JSON-Datei mit
Nettopreisen und Zeitfenstern je Quartal. Uebernommen aus dem HEMS-Vergleich-Add-on (netz.py).

Abgerufen wird nur auf Wunsch des Nutzers (Netzbetreiber waehlen), nie im Hintergrund: die Werte soll man
beim Uebernehmen kontrollieren koennen. Anders als im HEMS-Vergleich liefert dieses Modul nur das Netzentgelt;
die uebrigen fixen Preisbestandteile (Steuer, Umlagen, Marge) traegt der Nutzer selbst ein, das Frontend
addiert beides zu den drei Modul-3-Werten der Konfiguration."""
import re
import time

import requests

import problem_registry

BASE_URL = "https://the78mole.github.io/Par14a-Database/daten"
VAT = 1.19
CACHE_SECONDS = 3600
PROBLEM_ID = "grid_fee_year"
_cache = {}  # Jahr -> (Abrufzeit, {vnb_id: Eintrag})


class Failed(Exception):
    """Meldung fuer die Oberflaeche."""


def _entries(year, fresh=False):
    cached = _cache.get(year)
    if cached and not fresh and time.time() - cached[0] < CACHE_SECONDS:
        return cached[1]
    try:
        response = requests.get(f"{BASE_URL}/{year}.json", timeout=30)
        if response.status_code == 404:
            raise Failed(f"Für {year} gibt es in der Datenbank noch keine Daten.")
        response.raise_for_status()
        entries = {str(e["vnb_id"]): e for e in response.json()}
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise Failed(f"Netzentgelt-Datenbank nicht erreichbar: {error}") from error
    _cache[year] = (time.time(), entries)
    return entries


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _usable(entry):
    sheet = entry.get("pb") or {}
    return _number(sheet.get("m3_st_ct_kwh")) and bool(sheet.get("zf"))


def _quarters(sheet):
    """Quartale mit Modul 3. Die Datenbank liefert sie als Text, z. B. "1,4"."""
    found = {int(q) for q in re.findall(r"[1-4]", str(sheet.get("m3_quartale_aktiv") or ""))}
    if not found:
        found = {int(q) for q, w in (sheet.get("zf") or {}).items() if w.get("ht") or w.get("nt")}
    return sorted(found)


def _spans(texts):
    """["22:45-06:00"] -> [(von, bis)] in Minuten; ueber Mitternacht wird geteilt (die Konfiguration kennt nur von < bis)."""
    spans = []
    for text in texts or []:
        match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})\s*", str(text))
        if not match:
            raise ValueError(text)
        h1, m1, h2, m2 = (int(g) for g in match.groups())
        start, end = h1 * 60 + m1, h2 * 60 + m2
        if h1 > 23 or m1 > 59 or m2 > 59 or end > 1440:
            raise ValueError(text)
        end = end or 1440
        if end > start:
            spans.append((start, end))
        else:
            spans.append((start, 1440))
            if end < start:
                spans.append((0, end))
    return sorted(spans)


def _config_windows(spans, tariff):
    """Zeitfenster im Format von electricityNetzentgeltWindows: je Wochentag eines."""
    windows = []
    for weekday in range(7):
        for start, end in spans:
            window = {"weekday": weekday, "from": start // 60, "to": end // 60, "tariff": tariff}
            if start % 60:
                window["fromMinute"] = start % 60
            if end % 60:
                window["toMinute"] = end % 60
            windows.append(window)
    return windows


def operators(year):
    items = [{"id": key, "name": e.get("name") or key,
              "place": " ".join(str(e.get(k) or "") for k in ("plz", "ort")).strip()}
             for key, e in _entries(year).items() if _usable(e)]
    return sorted(items, key=lambda i: i["name"].lower())


def fees_for(operator_id, year):
    """Netzentgelte (ct/kWh brutto) und Zeitfenster eines Netzbetreibers fuer 'year'."""
    entry = _entries(year, fresh=True).get(str(operator_id))
    if not entry or not _usable(entry):
        raise Failed(f"Für diesen Netzbetreiber fehlen die Modul-3-Daten für {year}. Bitte von Hand eintragen.")
    sheet = entry["pb"]
    quarters = _quarters(sheet)
    per_quarter = []
    try:
        for quarter in quarters:
            windows = sheet["zf"].get(str(quarter)) or {}
            per_quarter.append((_spans(windows.get("ht")), _spans(windows.get("nt"))))
    except (ValueError, AttributeError) as error:
        raise Failed(f"Zeitfenster nicht lesbar ({error}). Bitte von Hand eintragen.") from error
    filled = [w for w in per_quarter if w[0] or w[1]]
    if not filled:
        raise Failed("Im Datensatz stehen keine Zeitfenster. Bitte von Hand eintragen.")
    ht, nt = filled[0]

    def gross(key):
        net = sheet.get(f"m3_{key}_ct_kwh")
        return round(net * VAT + 1e-9, 2) if _number(net) else None

    fees = {key: gross(key) for key in ("ht", "st", "nt")}
    for key, spans in (("ht", ht), ("nt", nt)):
        if fees[key] is None:
            if spans:
                raise Failed("Im Datensatz fehlt ein Preis zu den Zeitfenstern. Bitte von Hand eintragen.")
            fees[key] = fees["st"]  # ohne Fenster nie abgerechnet, die Konfiguration braucht aber alle drei Werte

    warnings = []
    if sheet.get("status") != "endgueltig":
        warnings.append("Das Preisblatt ist noch vorläufig, die Werte können sich ändern.")
    if any(w != filled[0] for w in per_quarter):
        warnings.append("Die Zeitfenster unterscheiden sich je Quartal. Übernommen wurde das erste Quartal "
                        "mit Fenstern, bitte mit dem Preisblatt vergleichen.")
    notes = sheet.get("hinweise")
    if notes:
        warnings.append("Hinweis aus der Datenbank: " + (" ".join(map(str, notes)) if isinstance(notes, list) else str(notes)))
    url = str(sheet.get("preisblatt_url") or sheet.get("quelle_seite_url") or "")
    return {
        "operator": {"id": str(operator_id), "name": entry.get("name") or str(operator_id), "year": year},
        "fees": fees,
        "windows": _config_windows(ht, "ht") + _config_windows(nt, "nt"),
        "quarters": quarters,
        "url": url if url.startswith(("https://", "http://")) else "",
        "warnings": warnings,
    }


def outdated(config, year):
    """Stammen die uebernommenen Netzentgelte aus einem frueheren Jahr?"""
    saved = config.get("electricityGridOperatorYear")
    return bool(config.get("electricityTariffMode") == "dynamic_variable"
                and config.get("electricityGridOperatorId") and isinstance(saved, int) and saved < year)


def refresh_problem(config, year):
    """Haelt den Hinweis zum Jahreswechsel in der Problem-Karte aktuell (Konfiguration und Dashboard)."""
    if not outdated(config, year):
        problem_registry.clear(PROBLEM_ID)
    elif not problem_registry.is_active(PROBLEM_ID):
        problem_registry.register(PROBLEM_ID, f"Neues Jahr: Bitte bestätige oder aktualisiere deine Netzentgelte "
                                              f"(Modul 3) für {year}.")
