import json
from datetime import datetime, timezone, timedelta

from constants import BUBBLE_URI_TEST, BUBBLE_URI_PRD,  BUBBLE_TOKEN, DEV_ACCESS_KEY_PREFIX, shorten_log_detail
from homeassistant_adapter import PeriodElement

import requests
import logging

logger = logging.getLogger(__name__)

def is_network_error(error):
    """True, wenn ein Aufruf an shyft-power am Netzwerk des Nutzers scheiterte (DNS, Verbindung, TLS, Zeitueberschreitung) - also keine
    Antwort von Bubble kam. Das ist weder ein Fehler des Add-ons noch des shyft-Backends und soll nicht gemeldet werden."""
    return isinstance(error, (requests.exceptions.ConnectionError, requests.exceptions.Timeout))


# Communicates with shyft on bubble
class ShyftAdapter:

    def __init__(self,
                 bubble_token=BUBBLE_TOKEN):
        self.bubble_token = bubble_token
        self.detailed_logging = False
        self.development_mode = False

    def set_access_key(self, raw_access_key):
        """Parst den rohen shyft_access_key (siehe DEV_ACCESS_KEY_PREFIX in constants.py) und setzt
        bubble_token/development_mode gemeinsam - immer diese Methode statt die beiden Attribute
        einzeln zu setzen, sonst koennten sie auseinanderlaufen. Es gibt bewusst keine eigene
        Konfigurationsoption dafuer mehr (siehe app.py) - die Umgebung ergibt sich allein aus dem
        Schluessel."""
        raw_access_key = raw_access_key or ""
        if raw_access_key.startswith(DEV_ACCESS_KEY_PREFIX):
            self.bubble_token = raw_access_key[len(DEV_ACCESS_KEY_PREFIX):]
            self.development_mode = True
        else:
            self.bubble_token = raw_access_key
            self.development_mode = False

    def send_pv_history(self,
                        pv_history: [PeriodElement]):
        payload = self._map_to_json(pv_history)
        return self._call_workflow("addon_pv_history", payload)

    def send_site_data(self, addon_sensor_data_json: str, weather_fields: dict = None, addon_version: int = None):
        """Sends the consolidated staticConfig+liveValues+EV-forecast JSON to shyft-power
        (update_site_addon workflow) - replaces the old per-sensor addon_sensor_data workflow.

        weather_fields (optional, see pv_forecast.compute_site_weather_fields) fills the three
        additional endpoint parameters the Java optimizer now reads instead of the separate
        "PV Prediction" Bubble object: comma-separated "Temperature"/"PV Prediction" strings and
        the "Datetime Weather" list of Bubble timestamps (Unix ms)."""
        body = {"addon_sensor_data_JSON": addon_sensor_data_json}
        if addon_version is not None:
            # ZAHL (nicht Text): Bubble vergleicht sie per "Only when" mit der Mindestversion - ist addon_version groesser als die
            # Mindestversion, antwortet der Workflow mit 200, sonst mit 400 (siehe sync_site_data in app.py). Landet ausserdem in
            # Bubbles toBeOptimized-Eintrag.
            body["addon_version"] = addon_version
        if weather_fields:
            body["Temperature"] = weather_fields["temperature"]
            body["PV Prediction"] = weather_fields["pvPrediction"]
            body["Datetime Weather"] = weather_fields["datetimeWeatherMs"]
        return self._call_workflow("update_site_addon", json.dumps(body))

    def send_location(self, latitude, longitude):
        "Sends Home Assistant's zone.home coordinates to shyft-power (update_location_addon workflow) - called on location change or first setup (Verbindung testen), not on the hourly sync."
        return self._call_workflow("update_location_addon", json.dumps({"Latitude": latitude, "Longitude": longitude}))

    def send_error_log(self, payload: dict):
        "Best-effort error report to shyft-power, sent whenever a Test-Button click in the addon returns an error (see log_error_to_shyft in app.py for how the payload is assembled)."
        return self._call_workflow("ha_addon_error_logging", json.dumps(payload))

    def send_support_request(self, payload: dict, timeout=90):
        """Support-Anfrage aus dem Hilfe-Assistenten (Log + Problembeschreibung, siehe assistant.build_support_payload)
        an denselben Workflow wie send_error_log. Anders als _call_workflow: wirft bei Netzwerkfehler ODER HTTP-Fehlerstatus
        (der Nutzer soll erfahren, ob es geklappt hat) und protokolliert den Payload nicht - er enthaelt das komplette Log
        (bis 1 MB), das sich sonst bei aktivem detailed_logging selbst ins Log schriebe."""
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.bubble_token}"}
        response = requests.post(self._create_complete_uri("ha_addon_error_logging"), headers=headers,
                                 data=json.dumps(payload), timeout=timeout)
        if not response.ok:
            raise Exception(f"shyft-power hat die Anfrage abgelehnt (HTTP {response.status_code}).")

    # get_actions (return_actions_to_addon) wurde entfernt - die Aktionsberechnung laeuft jetzt
    # komplett lokal im Addon (siehe recompute_actions_from_optimizer_run in app.py), Bubble wird
    # dafuer weder gelesen noch beschrieben.

    def report_suggestion(self, slot: str, ha_integration: str, steps_json: str, timeout=15):
        """Meldet einen erfolgreich getesteten Konfigurations-Slot anonym an shyft-power (ha_app_suggestion_report):
        Bubble legt die Kombination an oder zaehlt #used hoch. Wirft bei Netzwerk-/HTTP-Fehler (Aufrufer faengt ab)."""
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.bubble_token}"}
        payload = {"slot": slot, "ha_integration": ha_integration, "steps_json": steps_json}
        response = requests.post(self._create_complete_uri("ha_app_suggestion_report"), headers=headers,
                                 data=json.dumps(payload), timeout=timeout)
        response.raise_for_status()

    def get_suggestions(self, ha_integration: str, timeout=10):
        "Haeufigste Community-Konfigurationen fuer eine Integrations-Domain (ha_app_suggestion_get, ohne Anmeldung, auch im Demomodus). Gibt den rohen Antworttext zurueck."
        response = requests.post(self._create_complete_uri("ha_app_suggestion_get"),
                                 headers={"Content-Type": "application/json"},
                                 data=json.dumps({"ha_integration": ha_integration}), timeout=timeout)
        response.raise_for_status()
        return response.text

    def get_fossil_prices(self, timeout=10):
        """Tagesaktueller E10-Preis (EUR/l) und Gaspreis (ct/kWh) aus dem Shyft-Admin-Objekt (Bubble-Workflow fossil_prices_get;
        Quelle Tankerkoenig/MTS-K bzw. Destatis, wird von Bubble taeglich um 13 Uhr bzw. monatlich aktualisiert). Gibt das geparste JSON
        zurueck, wirft bei Netz-/HTTP-Fehlern."""
        response = requests.post(self._create_complete_uri("fossil_prices_get"),
                                 headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.bubble_token}"},
                                 data=json.dumps({}), timeout=timeout)
        response.raise_for_status()
        return response.json()

    def create_user(self, test_environment=False):
        """Signs a new shyft-power account up (create_user_addon workflow) in the background, the
        first time a demo-mode addon user successfully tests a controllable real device (see
        maybe_create_real_account in app.py) - no parameters: Bubble generates its own email/username/
        password server-side. Returns the parsed response dict; the token is read from
        response.token or response.access_key (see _extract_account_token in app.py). Raises on a network/HTTP failure, unlike _call_workflow.

        Routet ueber _create_complete_uri, richtet sich also nach development_mode: ein "notset"-
        (bzw. jeder nicht mit test_ praefixierte) Schluessel zaehlt als Produktivumgebung und trifft
        https://shyft-power.com/api/1.1/wf/create_user_addon (nicht version-test). test_environment=True
        erzwingt die Bubble-Testversion (version-test) - fuer Add-ons, die vom test-Branch gebaut wurden
        (siehe maybe_create_real_account in app.py)."""
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.bubble_token}"
        }
        uri = self._create_complete_uri("create_user_addon")
        if test_environment:
            uri = f"{BUBBLE_URI_TEST}api/1.1/wf/create_user_addon"
        self._log_info(f"create_user uri={uri}")
        response = requests.post(uri, headers=headers, data=json.dumps({}))
        response.raise_for_status()
        return response.json()

    # provide_input_output_csv erwartet einen creation_date-Parameter als untere Grenze ("gib mir
    # den Lauf neuer als das"). Ohne "since" (siehe get_input_output_csv) wird dieser Default
    # gesendet - reiner Kaltstart-Fallback, wenn der Aufrufer keinen konkreten Zeitpunkt kennt
    # (die regulaeren Aufrufer tun das inzwischen: der Warte-Poll den Absendezeitpunkt, der
    # Dashboard-Refresh den creation_date des zuletzt gecachten Laufs).
    DEFAULT_SINCE_LOOKBACK_HOURS = 5

    def get_input_output_csv(self, user_id: str, since: datetime = None, since_ms: int = None):
        """Pulls the optimizer's latest input/output CSV data (used to build the addon's
        Dashboard-tab charts, and as the basis for the addon-side action computation, see
        recompute_actions_from_optimizer_run in app.py) for user_id from shyft-power. Unlike
        _call_workflow, returns the actual response body rather than a status string.

        'since' (UTC) wird als Bubble-"Date" gesendet. Bubble speichert Datumsfelder intern als
        Unix-Millisekunden und parst ISO-8601-Strings mit Sekundenbruchteilen/Offset im API-
        Workflow unzuverlaessig (behandelt sie teils als leeren String) - deshalb wird
        creation_date als Millisekunden-Integer uebertragen, nicht als isoformat()-String."""
        # since_ms (exakte Unix-Millisekunden) hat Vorrang - noetig, um "strikt neuer als Lauf X" zu
        # fragen (X + 1 ms), ohne dass die Float-Umrechnung ueber datetime die Millisekunde verschluckt.
        if since_ms is not None:
            creation_date_ms = int(since_ms)
        else:
            since = since or (datetime.now(timezone.utc) - timedelta(hours=self.DEFAULT_SINCE_LOOKBACK_HOURS))
            creation_date_ms = int(since.timestamp() * 1000)
        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.bubble_token}"
            }
            complete_uri = self._create_complete_uri("provide_input_output_csv")
            payload = json.dumps({"user": user_id, "creation_date": creation_date_ms})
            self._log_info(f"get_input_output_csv uri={complete_uri} payload={payload}")
            response = requests.post(complete_uri, headers=headers, data=payload)
            self._log_info(f"get_input_output_csv response=[{response.status_code}] {response.text}")
            response.raise_for_status()
            return response.json()
        except Exception as e:
            return {"status": "error", "message": str(e), "network_error": is_network_error(e)}

    def _call_workflow(self,
                       workflow_name: str,
                       payload: str):
        try:
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.bubble_token}"
            }
            bubble_token_masked= f"{self.bubble_token[:6]}***{self.bubble_token[-1]}"
            complete_uri = self._create_complete_uri(workflow_name)
            self._log_info(f"_call_workflow uri={complete_uri}")
            self._log_info(f"_call_workflow payload={payload}")
            self._log_info(f"_call_workflow bubble_token_masked={bubble_token_masked}")
            response = requests.post(complete_uri, headers=headers, data=payload)
            self._log_info("_call_workflow " + str(response))
            status_code = response.status_code
            if not response.ok:
                # Immer loggen (nicht nur bei detailed_logging): der Rueckgabewert wird von den meisten Aufrufern ignoriert, ein
                # abgelehnter/abgelaufener Zugangsschluessel (401) wuerde sonst alle Meldungen an shyft-power still scheitern lassen.
                print(f"[Shyft] shyft-power hat {workflow_name} abgelehnt: HTTP {status_code} {(response.text or '')[:200]}")
            return json.dumps({
                "status": "success",
                "payload": payload,
                "external_status": status_code,
                "external_body": (response.text or "")[:300]})
        except Exception as e:
            return json.dumps({"status": "error", "message": str(e), "network_error": is_network_error(e)})

    def _create_complete_uri(self, workflow_name: str) -> str:
        bubble_uri = BUBBLE_URI_TEST if True == self.development_mode else BUBBLE_URI_PRD
        complete_uri = f"{bubble_uri}api/1.1/wf/{workflow_name}"
        return complete_uri

    def _map_to_json(self, pv_history: [PeriodElement]):
        list_of_values = []
        for one_history_element in pv_history:
            list_of_values.append({"state": one_history_element.state,
                                   "last_changed": one_history_element.last_changed.isoformat()})
        return json.dumps({"pv_history_list": list_of_values})

    def _log_info(self, log_message: str):
        if self.detailed_logging:
            logger.info(shorten_log_detail(log_message))
