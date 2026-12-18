"""Mehrere Sensoren je Wechselrichter-Leistungsfeld (Haushalt, Netz, Batterie).

Manche Geraete (z.B. SENEC) liefern Netzbezug/-einspeisung bzw. Batterie-Laden/-Entladen als je zwei getrennte,
jeweils positive Sensoren statt eines einzigen vorzeichenbehafteten. Die Felder "Haushalt/Netz/Batterie: Aktuelle
Leistung" der Wechselrichter-Kachel nehmen deshalb mehrere Entitaeten auf:

* sensorMappings[<key>]                 - die erste Entitaet (String, wie immer - alle bisherigen Leser bleiben gueltig)
* sensorMappings[<key>_additional]      - weitere Entitaeten (Liste)
* config["powerSensorSigns"]            - manuelle Vorzeichen-Umschaltung je Entitaet: "plus" | "minus" (fehlt = automatisch)
* config["powerSensorSignDetected"]     - automatisch (aus dem SOC-Verlauf) erkanntes Vorzeichen je Batterie-Entitaet: 1 | -1

Konvention (nach der Vorzeichen-Korrektur): Netz positiv = Bezug, negativ = Einspeisung; Batterie positiv = laedt,
negativ = entlaedt; Haushalt immer positiv. Die Vorzeichen-Logik greift NUR, wenn mehrere Sensoren im Feld stehen -
mit genau einem Sensor bleibt alles wie bisher (Rohwert, beim Akku die bisherige Konvention-Erkennung).

Dieses Modul kennt weder Flask noch die App-Konfiguration: Home-Assistant-Zugriff und Einheiten-Umrechnung werden
als Funktionen uebergeben, damit app.py und sync_service.py es gleichermassen nutzen koennen.
"""

ADDITIONAL_SUFFIX = "_additional"
KEY_LOAD = "photovoltaic_powerflow_load"
KEY_GRID = "photovoltaic_powerflow_grid"
KEY_BATTERY = "photovoltaic_powerflow_battery"
MULTI_POWER_KEYS = (KEY_LOAD, KEY_GRID, KEY_BATTERY)
# Nur hier gibt es ein Vorzeichen zu klaeren - der Haushalt ist nie negativ.
SIGNED_POWER_KEYS = (KEY_GRID, KEY_BATTERY)

SIGN_PLUS = "plus"
SIGN_MINUS = "minus"


def additional_key(sensor_key):
    return sensor_key + ADDITIONAL_SUFFIX


def additional_entity_ids(sensor_mappings, sensor_key):
    "Die weiteren Entitaeten eines Feldes (ohne Leerwerte/Duplikate, ohne die erste Entitaet)."
    sensor_mappings = sensor_mappings or {}
    primary = sensor_mappings.get(sensor_key)
    extra = sensor_mappings.get(additional_key(sensor_key)) or []
    if not isinstance(extra, list):
        return []
    result = []
    for entity_id in extra:
        if isinstance(entity_id, str) and entity_id and entity_id != primary and entity_id not in result:
            result.append(entity_id)
    return result


def field_entity_ids(sensor_mappings, sensor_key):
    "Alle Entitaeten eines Feldes: die erste (falls gesetzt) plus die weiteren."
    sensor_mappings = sensor_mappings or {}
    primary = sensor_mappings.get(sensor_key)
    ids = [primary] if isinstance(primary, str) and primary else []
    if sensor_key in MULTI_POWER_KEYS:
        ids.extend(additional_entity_ids(sensor_mappings, sensor_key))
    return ids


def is_multi(config, sensor_key):
    "True, wenn das Feld mehrere Sensoren enthaelt (nur dann gilt die Vorzeichen-Logik)."
    return sensor_key in MULTI_POWER_KEYS and len(field_entity_ids(config.get("sensorMappings"), sensor_key)) > 1


# ---------------------------------------------------------------------------
# Vorzeichen
# ---------------------------------------------------------------------------

# Teile des Anzeigenamens bzw. der entity_id, die eine Richtung nahelegen. Reihenfolge wichtig: "entlad"/"discharg" enthalten
# "lad"/"charg" und muessen vor dem Laden geprueft werden.
_GRID_NEGATIVE = ("einspeis", "feed_in", "feedin", "feed-in", "feed in", "export")
_GRID_POSITIVE = ("bezug", "import", "purchase")
_BATTERY_NEGATIVE = ("entlad", "discharg")
_BATTERY_POSITIVE = ("belad", "charg", "ladung", "laden")


def name_hint(sensor_key, entity_id, friendly_name):
    """+1 / -1, wenn Name oder entity_id die Richtung erkennen lassen, sonst None. Gilt nur fuer Netz und Batterie."""
    haystack = f"{entity_id or ''} {friendly_name or ''}".lower()
    if sensor_key == KEY_GRID:
        negative, positive = _GRID_NEGATIVE, _GRID_POSITIVE
    elif sensor_key == KEY_BATTERY:
        negative, positive = _BATTERY_NEGATIVE, _BATTERY_POSITIVE
    else:
        return None
    if any(word in haystack for word in negative):
        return -1
    if any(word in haystack for word in positive):
        return 1
    return None


def resolve_sign(config, sensor_key, entity_id, friendly_name=None):
    """Vorzeichen-Faktor (+1/-1) fuer eine Entitaet in einem Mehrfach-Feld: manuelle Umschaltung, dann Name, dann der aus
    dem SOC-Verlauf erkannte Wert, sonst +1."""
    if sensor_key not in SIGNED_POWER_KEYS:
        return 1
    override = (config.get("powerSensorSigns") or {}).get(entity_id)
    if override == SIGN_PLUS:
        return 1
    if override == SIGN_MINUS:
        return -1
    hint = name_hint(sensor_key, entity_id, friendly_name)
    if hint is not None:
        return hint
    detected = (config.get("powerSensorSignDetected") or {}).get(entity_id)
    if detected in (1, -1):
        return detected
    return 1


def sign_source(config, sensor_key, entity_id, friendly_name=None):
    "Woher das Vorzeichen stammt: 'manual' | 'name' | 'detected' | 'default' - fuer die Anzeige im Frontend."
    if sensor_key not in SIGNED_POWER_KEYS:
        return "default"
    if (config.get("powerSensorSigns") or {}).get(entity_id) in (SIGN_PLUS, SIGN_MINUS):
        return "manual"
    if name_hint(sensor_key, entity_id, friendly_name) is not None:
        return "name"
    if (config.get("powerSensorSignDetected") or {}).get(entity_id) in (1, -1):
        return "detected"
    return "default"


def sensor_entries(config, sensor_key, friendly_name_of=None):
    """[(entity_id, Vorzeichen-Faktor)] fuer ein Feld. Mit genau einer Entitaet immer Faktor +1 (Rohwert, wie bisher).
    friendly_name_of(entity_id) liefert den Anzeigenamen (oder None) fuer die Namens-Erkennung."""
    ids = field_entity_ids(config.get("sensorMappings"), sensor_key)
    if len(ids) <= 1:
        return [(entity_id, 1) for entity_id in ids]
    entries = []
    for entity_id in ids:
        name = None
        if friendly_name_of is not None:
            try:
                name = friendly_name_of(entity_id)
            except Exception:
                name = None
        entries.append((entity_id, resolve_sign(config, sensor_key, entity_id, name)))
    return entries


# ---------------------------------------------------------------------------
# Live-Wert
# ---------------------------------------------------------------------------

def read_live(config, sensor_key, load_state, to_kw, on_health=None):
    """(kW, last_updated) eines Feldes: Summe der vorzeichenrichtigen Werte aller lesbaren Sensoren, last_updated = die
    juengste Aktualisierung. (None, None), wenn keiner lesbar ist.

    load_state(entity_id) -> EntityState (state, unit, last_updated, friendly_name); to_kw(state) -> float (wirft bei
    Unbrauchbarem). on_health(entity_id, ok) meldet lesbar/nicht lesbar (Problem-Registry)."""
    entries = sensor_entries(config, sensor_key, friendly_name_of=lambda e: load_state(e).friendly_name)
    total = None
    newest = None
    for entity_id, sign in entries:
        try:
            state = load_state(entity_id)
            if state.state in (None, "unknown", "unavailable", ""):
                raise ValueError("nicht verfuegbar")
            value = float(to_kw(state)) * sign
        except Exception:
            if on_health:
                on_health(entity_id, False)
            continue
        if on_health:
            on_health(entity_id, True)
        total = value if total is None else total + value
        if state.last_updated is not None and (newest is None or state.last_updated > newest):
            newest = state.last_updated
    return total, newest


# ---------------------------------------------------------------------------
# Historie
# ---------------------------------------------------------------------------

def merge_histories(series_with_signs):
    """Fuehrt mehrere Treppenfunktions-Historien zu einer zusammen. series_with_signs: [(Vorzeichen, [(zeit, kW|None), ...]), ...],
    je Historie chronologisch. Ergebnis: [(zeit, kW|None)] an der Vereinigung aller Zeitpunkte; der Wert ist die Summe der
    vorzeichenrichtigen, jeweils zuletzt bekannten Werte (ein Sensor ohne bekannten Wert zaehlt 0; sind alle unbekannt: None)."""
    if len(series_with_signs) == 1:
        sign, series = series_with_signs[0]
        return [(t, None if v is None else v * sign) for t, v in series]
    times = sorted({t for _, series in series_with_signs for t, _ in series})
    positions = [0] * len(series_with_signs)
    current = [None] * len(series_with_signs)
    merged = []
    for t in times:
        for i, (_, series) in enumerate(series_with_signs):
            while positions[i] < len(series) and series[positions[i]][0] <= t:
                current[i] = series[positions[i]][1]
                positions[i] += 1
        known = [sign * current[i] for i, (sign, _) in enumerate(series_with_signs) if current[i] is not None]
        merged.append((t, sum(known) if known else None))
    return merged


def history_kw(config, sensor_key, start, end, load_history, load_state, to_kw):
    """Historie eines Feldes als [(zeit, kW|None)] (bei mehreren Sensoren zusammengefuehrt), None ohne zugeordnete Entitaet.

    load_history(entity_id, start, end) -> [(zeit, state)]; load_state(entity_id) -> EntityState (Einheit, Anzeigename);
    to_kw(state, unit) -> float (wirft bei "unknown"/"unavailable"). Ein Fehler beim Laden einer Historie wird weitergereicht."""
    entries = sensor_entries(config, sensor_key, friendly_name_of=lambda e: load_state(e).friendly_name)
    if not entries:
        return None
    series_with_signs = []
    for entity_id, sign in entries:
        try:
            unit = load_state(entity_id).unit
        except Exception:
            unit = ""
        raw = load_history(entity_id, start, end)
        series = []
        for t, state in raw:
            try:
                series.append((t, float(to_kw(state, unit))))
            except (TypeError, ValueError):
                series.append((t, None))
        series_with_signs.append((sign, series))
    if not any(series for _, series in series_with_signs):
        return []
    return merge_histories(series_with_signs)


# ---------------------------------------------------------------------------
# Erkennung des Batterie-Vorzeichens je Sensor (SOC-Verlauf)
# ---------------------------------------------------------------------------

def vote_sign_from_soc(flow_by_hour, soc_by_hour, hours, min_samples):
    """+1 (positiver Rohwert = Laden), -1 (positiver Rohwert = Entladen) oder None (zu wenig/keine eindeutige Datenbasis).
    Vergleicht stundenweise den Rohwert mit der SOC-Aenderung der folgenden Stunde - dieselbe Idee wie die bisherige
    Konvention-Erkennung des einzelnen Batterie-Sensors, nur je Entitaet."""
    positive_votes = negative_votes = 0
    for i in range(len(hours) - 1):
        hour, next_hour = hours[i], hours[i + 1]
        if hour not in flow_by_hour or hour not in soc_by_hour or next_hour not in soc_by_hour:
            continue
        try:
            flow = float(flow_by_hour[hour])
        except (TypeError, ValueError):
            continue
        delta = soc_by_hour[next_hour] - soc_by_hour[hour]
        if delta == 0 or flow == 0:
            continue
        if (delta > 0) == (flow > 0):
            positive_votes += 1
        else:
            negative_votes += 1
    if positive_votes + negative_votes < min_samples:
        return None
    return 1 if positive_votes >= negative_votes else -1

