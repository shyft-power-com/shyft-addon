import {initAssistantWidget} from './assistant.js';

const outsideHomeAssistant = "http://localhost:8000/0";
const insideHomeAssistant = window.location.pathname;
const configUri = insideHomeAssistant + "/config";
const sensorIdsUri = insideHomeAssistant + "/sensorids";
const integrationsUri = insideHomeAssistant + "/integrations";
// Statisch im Repo (shyft-addon/www/integrationDomainHints.json), erzeugt von
// scripts/gen-integration-hints.mjs aus dem HA-Kern-Integrationskatalog. { "<domain>": ["batterie",
// "wechselrichter", ...] } - reines Ranking-Signal fuer den Geraete-Picker, nie zum Ausblenden.
const integrationDomainHintsUri = insideHomeAssistant + "/integrationDomainHints.json";
const shyftActionsUri = insideHomeAssistant + "/shyft/actions";
const notificationTargetsUri = insideHomeAssistant + "/notification-targets";
const openOnStartUri = insideHomeAssistant + "/open-on-start";
const servicesUri = insideHomeAssistant + "/services";
const systemHealthUri = insideHomeAssistant + "/system-health";
const actionTestStatusUri = insideHomeAssistant + "/actions/test-status";
const actionTestResultsUri = insideHomeAssistant + "/actions/test-results";
let configData = {}
let integrationsData = {integrations: [], entityMap: {}};
let integrationDomainHints = {};
let allSensorIdOptions = [];
let allServiceOptions = [];
let notificationTargetOptions = [];
// ready_key -> true/false, vom Server (siehe /actions/test-status): true nur, wenn der letzte Test
// dieses Aktionstyps noch zur aktuellen Konfiguration passt (Fingerprint-Vergleich serverseitig,
// siehe _action_type_fingerprint) - Grundlage fuer den dauerhaften gruenen Haken der Testen-Zeilen.
let actionTestStatusMap = {};
// ready_key -> {ok, at, label}: Ergebnis + Zeitpunkt des letzten Tests (siehe /actions/test-results)
let actionTestResultsMap = {};

const helpinformation = {
    'electricity_grid_power_sensors': {
        label: 'Netz: Aktuelle Leistung',
        description: ' Aktuelle Leistung, die du aus dem Stromnetz beziehst bzw. dorthin einspeist. Es können mehrere Entitäten ausgewählt werden, wenn Bezug und Einspeisung separat gemessen werden. Wenn der Sensor "Netz: Aktuelle Leistung" am Wechselrichter ebenfalls befüllt wird, nutzt Shyft den jeweils aktuellsten Wert aus beiden Quellen.'
    },
    'photovoltaic_powerflow_load': {
        label: 'Haushalt: Aktuelle Leistung',
        description: ' Die Leistung (in kW), die dein Haushalt aktuell verbraucht. Wird sie von mehreren Sensoren gemessen, kannst du über „Weiteren Sensor hinzufügen“ weitere angeben; Shyft addiert sie.'
    },
    'photovoltaic_powerflow_pv': {
        label: 'PV: Aktuelle Leistung',
        description: ' Die aktuelle Leistung (in kW) deiner PV-Anlage.'
    },
    'photovoltaic_powerflow_grid': {
        label: 'Netz: Aktuelle Leistung',
        description: ' Die aktuelle Leistung (in kW), die dein Haushalt aus dem öffentlichen Stromnetz bezieht bzw. dorthin einspeist. Du kannst den Wechselrichter-Sensor zusätzlich zu einem optional in der "Strom-Kachel" hinterlegten Sensor angeben. Sind mehrere Sensoren in der Strom-Kachel hinterlegt, betrachtet Shyft nur die, die gerade aktuell melden (Aktualisierung höchstens eine Minute hinter dem aktuellsten), und nimmt davon den Wert mit dem größten Betrag - ein träger Sensor wie der des Wechselrichters zählt dann nicht mit. Misst dein Gerät Netzbezug und Einspeisung getrennt (zwei positive Sensoren), füge über „Weiteren Sensor hinzufügen“ den zweiten hinzu: Shyft rechnet die Einspeisung negativ und addiert beide - auch in der Historie. Wähle dort nur Sensoren, die sich ergänzen.'
    },
    'photovoltaic_powerflow_battery': {
        label: 'Batterie: Aktuelle Leistung',
        description: ' Die aktuelle Leistung (in kW), mit dem deine Batterie geladen (positiver Wert) oder entladen (negativer Wert) wird. Misst dein Gerät Laden und Entladen getrennt (zwei positive Sensoren), füge über „Weiteren Sensor hinzufügen“ den zweiten hinzu: Shyft rechnet das Entladen negativ und addiert beide - auch in der Historie. Wähle dort nur Sensoren, die sich ergänzen.'
    },
    'battery_state_of_charge': {
        label: 'Ladestand',
        description: ' Aktueller Ladestand deiner Batterie in Prozent.'
    },
    'battery_storage_command_mode': {
        label: 'Batterie: Steuerungsmodus',
        'description': ' Der Modus, in den deine Batterie versetzt werden kann (z.B. Eigenverbrauchsoptimierung, Netzladen)'
    },
    'battery_charge_limit_current': {
        label: 'Batterie: Aktuelle max. Ladeleistung (Netzladen)',
        description: 'Leistung (in kW), die an der Batterie als aktuelle Begrenzung für die Ladeleistung beim Netzladen eingestellt ist.'
    },
    'battery_charge_limit_current_pv_surplus': {
        label: 'Batterie: Aktuelle max. Ladeleistung (PV-Überschuss)',
        description: 'Leistung (in kW), die an der Batterie als aktuelle Begrenzung für die Ladeleistung bei "Batterie-Laden verschieben (PV-Überschuss)" eingestellt ist. Bei manchen Wechselrichtern dieselbe Entität wie beim Netzladen, bei anderen eine eigene.'
    },
    'battery_discharge_limit_current': {
        label: 'Batterie: Aktuelle max. Entladeleistung',
        description: ' Leistung (in kW), die an der Batterie als aktuelle Begrenzung für die Entladeleistung eingestellt ist.'
    },
    'battery_command_timeout': {
        label: 'Batterie: Command Timeout (Watchdog)',
        description: ' Optionale Zahl-Entität (in Sekunden), nach der der Wechselrichter einen Steuerbefehl der Batterie selbst verwirft und in den Normalbetrieb zurückfällt. Das Addon setzt sie beim Start von "Batterie netzladen" auf 60 Minuten und von "Batterie-Entladen verschieben" auf 10 Stunden.'
    },
    'heatpump_dhw_tank_temp': {
        label: 'Temperatur Warmwassertank (aktuell)',
        description: ' Die aktuelle Temperatur im Warmwassertank (in °C)'
    },
    'heatpump_dhw_target_temp': {
        label: 'Solltemperatur (°C)',
        bold: true,
        description: ' Die Home-Assistant-Entity (number oder climate), über die Shyft die Ziel-/Solltemperatur für die Warmwasserbereitung setzt. Während einer "Warmwasser"-Aktion wird sie auf den von Shyft berechneten Zielwert gesetzt und beim Beenden der Aktion wieder auf den vorherigen Wert zurückgesetzt.'
    },
    'heatpump_dhw_activated': {
        label: 'Warmwasserbereitung aktiviert',
        staticOnOff: true,
        description: ' Steht der Wert auf "An", plant Shyft die Warmwasserbereitung. Steht er auf "Aus", ist die Steuerung der Warmwasserbereitung nicht aktiviert: Shyft berechnet dann keine Warmwasser-Aktionen und optimiert hier nichts. Wähle oben im Dropdown "An" oder "Aus", wenn du keinen passenden Sensor hast oder findest, oder hinterlege eine Home-Assistant-Entität, die den Zustand meldet. Standard ist "An"; bei "unknown"/"unavailable" gilt der zuletzt gemeldete Wert.'
    },
    'heatpump_dhw_on_off': {
        label: 'Warmwasser gerade erwärmt?',
        description: ' Anzeige im Dashboard, ob gerade Brauchwasser erwärmt wird'
    },
    'heatpump_heating_target_temp_normal': {
        label: 'Soll-Raumtemperatur (aktuell)',
        bold: true,
        description: ' Gewünschte Raumtemperatur (Solltemperatur). Über die stündliche Anpassung dieses Wertes steuert Shyft kurzfristig die Leistung deiner Wärmepumpe und stellt die gewünschte Solltemperatur in deinen Räumen sicher.'
    },
    'heatpump_heating_activated': {
        label: 'Heizung aktiviert',
        staticOnOff: true,
        description: ' Steht der Wert auf "An", optimiert Shyft die Heizung. Steht er auf "Aus", ist die Steuerung der Heizung nicht aktiviert: Shyft erzeugt dann keine Heizungs-Aktionen und optimiert hier nichts. Wähle oben im Dropdown "An" oder "Aus", wenn du keinen passenden Sensor hast oder findest, oder hinterlege eine Home-Assistant-Entität, die den Zustand meldet. Standard ist "An". Bei einer Entität zählt jeder Zustand außer "off" als "an" (z.B. auch Betriebsmodi wie "auto" oder "heat").'
    },
    'heatpump_current_power_elect': {
        label: 'Aktuelle Leistung Wärmepumpe (elektrisch)',
        description: ' in kW'
    },
    'heatpump_on_off': {
        label: 'Wärmepumpe an/aus',
        description: ' An/Aus, je nachdem ob deine Wärmepumpe gerade läuft oder aus ist. Jeder Zustand außer "off" zählt als "an" (z.B. auch Betriebsmodi wie "auto").'
    },
    'heatpump_temp_indoor_measured': {
        label: 'Innenraumtemperatur gemessen',
        description: ' Tatsächlich gemessene Innenraumtemperatur in °C. Für diesen Sensor musst du einen Temperatursensor mit Shyft verbinden.'
    },
    'heatpump_supply_temp_hp': {
        label: 'Vorlauftemperatur Wärmepumpe',
        description: 'Die Vorlauftemperatur deiner Wärmepumpe'
    },
    'electronicvehicle_state_of_charge': {
        label: 'Auto - Ladestand',
        description: ' Ladestand deines Autos (in %)'
    },
    'electronicvehicle_home': {
        label: 'Auto - Zuhause?',
        description: ' Optional. Zeigt, ob dein Auto zu Hause ist: Der Sensor muss die Zustände "Zuhause" bzw. "Abwesend" liefern (z.B. bei der Tesla-Integration direkt vorhanden). Liefert dein Auto etwas anderes, richte dir in Home Assistant einen Hilfssensor (z.B. Template-Sensor) mit genau diesen beiden Zuständen ein. Ein Auto, das zu Hause, aber nicht eingesteckt ist, zählt in der Prognose in der nächsten Stunde als abwesend, danach als "kann laden". Außerdem schickt Shyft keine Lade-Ankündigung, solange das Auto unterwegs ist. Die Information wird nur intern im Add-on benutzt und nicht an shyft-power übertragen.'
    },
    'wallbox_current_charging_power': {
        label: 'Wallbox - Ladestrom',
        description: ' Aktueller Ladestrom (in kW)'
    },
    'wallbox_plugged': {
        label: 'Wallbox: Auto verbunden?',
        description: 'Ja / Nein, je nachdem ob der Ladestecker deiner Wallbox im Auto eingesteckt ist oder nicht.'
    },
    'sonstiger_verbraucher_switch_entities': {
        label: 'Sonstiger Verbraucher (aktuell)',
        description: 'An/Aus-Zustand des bzw. der sonstigen Verbraucher(s), die du über shyft-power schalten möchtest.'
    },

}

// Heizstab-Kachel: dieselben Sensoren wie bei der Waermepumpe (gleiche Schluessel, die hinterlegten Werte bleiben erhalten), nur anders
// beschriftet - plus die An-/Aus-Entitaet des Heizstabs (heating_rod_switch).
const HEATING_ROD_SWITCH_KEY = 'heating_rod_switch';
const heatingRodHelpInformation = {
    ...helpinformation,
    'heatpump_dhw_tank_temp': {
        label: 'Temperatur Warmwassertank',
        description: ' Die aktuelle Temperatur im Warmwassertank (in °C), den dein Heizstab erwärmt.'
    },
    'heatpump_dhw_target_temp': {
        label: 'Warmwasser: Solltemperatur (°C)',
        bold: false,
        description: ' Die Home-Assistant-Entity (number oder climate), an der die Ziel-/Solltemperatur des Warmwassers eingestellt ist. Daraus leitet Shyft die Untergrenze für die Warmwasserplanung ab. Da der Heizstab diese Temperatur nicht selbst steuert, kannst du stattdessen auch eine feste Zahl zwischen 20 und 90 °C eintragen.',
        staticNumber: {min: 20, max: 90, placeholder: 'Entität oder Zahl 20–90 °C'}
    },
    [HEATING_ROD_SWITCH_KEY]: {
        label: 'Heizstab ein-/ausschalten',
        description: ' Die An-/Aus-Entität (z. B. ein Schalter oder Relais) aus deinem Heizstab-Gerät, über die Shyft den Heizstab ein- und ausschaltet. Alternativ kann eine Value-Entität (number bzw. input_number, z. B. die „Leistungsvorgabe“ der Integration askoheat) hinterlegt werden: Dann sendet Shyft beim Einschalten die „Heizstab, max. Leistung“ (in der Einheit der Entität, kW oder W) und zum Ausschalten 0.'
    },
};

// Beschriftung/Beschreibung der Sensoren je Kachel (nur die Heizstab-Kachel weicht ab).
function sectionHelpInformation(section) {
    return section.key === 'heizstab' ? heatingRodHelpInformation : helpinformation;
}

const actorHelpInformation = {
    'pv_feed_in_limit': {
        label: 'PV: Einspeisung begrenzen',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft die PV-Einspeisung ins Netz begrenzen möchte.'
    },
    'consumption_limit_14a': {
        label: 'Verbrauch begrenzen (§14a)',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft den Verbrauch im Rahmen von §14a EnWG begrenzen möchte.'
    },
    'battery_charge_shift_pv_surplus': {
        label: 'Batterie-Laden verschieben (PV-Überschuss)',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft das Laden der Batterie aus PV-Überschuss zeitlich verschieben möchte. Der Zielwert wird als {{ target }} übergeben, "start" bzw. "stop" als {{ phase }}.'
    },
    'battery_discharge_shift': {
        label: 'Batterie-Entladen verschieben',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft das Entladen der Batterie zeitlich verschieben möchte. Der Zielwert wird als {{ target }} übergeben, "start" bzw. "stop" als {{ phase }}.'
    },
    'battery_grid_charge': {
        label: 'Batterie netzladen',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft die Batterie aus dem Netz laden möchte. Der Zielwert wird als {{ target }} übergeben, "start" bzw. "stop" als {{ phase }}.'
    },
    'battery_action_stop': {
        label: 'Batterie-Aktion beenden',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft eine laufende Batterie-Aktion beenden möchte (gemeinsam für alle drei Batterie-Aktionstypen oben) - kein Zielwert nötig, {{ target }} ist hier immer leer.'
    },
    'heating_target_temp': {
        label: 'Heizung Soll-Temperatur (aktuell)',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft die Soll-Temperatur der Heizung anpassen möchte.'
    },
    'car_charge_start': {
        label: 'Auto laden',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft das Laden deines Autos starten möchte.'
    },
    'car_charge_stop': {
        label: 'Auto laden beenden',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft das Laden deines Autos beenden möchte.'
    },
    'consumer_on': {
        label: 'Verbraucher an',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft den sonstigen Verbraucher einschalten möchte.'
    },
    'consumer_off': {
        label: 'Verbraucher aus',
        description: ' Home-Assistant-Automation, die ausgelöst wird, wenn Shyft den sonstigen Verbraucher ausschalten möchte.'
    },
}

// Restricts entity suggestions per sensor field. 'none' = no restriction.
// When an entity's state is unavailable/unknown we can't reliably check its
// device_class/state, so it is allowed through rather than hidden.
const SENSOR_ENTITY_FILTERS = {
    'photovoltaic_powerflow_pv': {type: 'power_unit'},
    'photovoltaic_powerflow_load': {type: 'power_unit'},
    'photovoltaic_powerflow_grid': {type: 'power_unit'},
    'electricity_grid_power_sensors': {type: 'power_unit'},
    'photovoltaic_powerflow_battery': {type: 'power_unit'},
    // Keine reine Anzeige-Entitaet: das Addon SCHREIBT hierueber den Steuerungsmodus, muss also eine
    // settable Entitaet mit einer festen Optionsliste sein (select./input_select.).
    'battery_storage_command_mode': {type: 'domain', values: ['select', 'input_select']},
    'battery_state_of_charge': {type: 'device_class', value: 'battery'},
    // Keine reinen Anzeige-Sensoren: das Addon SCHREIBT hierueber die Lade-/Entladeleistungs-Grenze,
    // muss also eine settable Entitaet (number./input_number.) mit Leistungs-Einheit sein.
    'battery_charge_limit_current': {type: 'writable_power'},
    'battery_charge_limit_current_pv_surplus': {type: 'writable_power'},
    'battery_discharge_limit_current': {type: 'writable_power'},
    // Optionaler "Command Timeout"/Watchdog der Batterie: das Addon SCHREIBT hierueber die Dauer
    // (s), nach der der Wechselrichter einen Steuerbefehl selbst verwirft - settable Zahl-Entitaet.
    'battery_command_timeout': {type: 'domain', values: ['number', 'input_number']},
    // Temperatur Warmwassertank ist eine reine Messung (nicht schreibbar); die Solltemperatur ist
    // genau umgekehrt - eine settable Entitaet (number./input_number./climate.), keine Anzeige.
    'heatpump_dhw_tank_temp': {type: 'readonly_temperature'},
    'heatpump_dhw_target_temp': {type: 'writable_temperature'},
    'heatpump_dhw_activated': {type: 'state_on_off'},
    'heatpump_dhw_on_off': {type: 'state_on_off'},
    // Das Addon SCHALTET hierueber den Heizstab: settable An-/Aus-Entitaet (Schalter/Relais/input_boolean).
    // Alternativ eine Value-Entitaet (number/input_number, z.B. askoheat "Leistungsvorgabe"): an = max. Leistung des Heizstabs, aus = 0.
    [HEATING_ROD_SWITCH_KEY]: {type: 'domain', values: ['switch', 'input_boolean', 'light', 'number', 'input_number']},
    'heatpump_heating_target_temp_normal': {type: 'device_class', value: 'temperature'},
    'heatpump_heating_activated': {type: 'state_on_off_or_mode'},
    // Nur Leistungssensoren in W/kW (device_class 'power' liess z.B. auch Einheiten-lose Entitaeten durch)
    'heatpump_current_power_elect': {type: 'power_unit'},
    'heatpump_on_off': {type: 'state_on_off_or_mode'},
    'heatpump_supply_temp_hp': {type: 'device_class', value: 'temperature'},
    'heatpump_temp_indoor_measured': {type: 'device_class', value: 'temperature'},
    'electronicvehicle_state_of_charge': {type: 'device_class', value: 'battery'},
    'wallbox_current_charging_power': {type: 'device_class', value: 'power'},
    // Zusaetzlich zu den numerischen Einheiten die reinen Steuerelemente ausblenden (switch/button/
    // input_*/number/select): "Wallbox verbunden?" ist ein abgelesener Status (sensor./binary_sensor.),
    // kein schaltbares Element - ein binary_sensor mit on/off bleibt aber gueltig.
    'wallbox_plugged': {type: 'exclude_units', values: ['kWh', 'kW', 'W', 'A', 'V', '°C', '%', 'Wh'],
        excludeDomains: ['switch', 'input_boolean', 'button', 'input_button', 'number', 'input_number', 'select', 'input_select', 'input_text']},
    'electronicvehicle_home': {type: 'exclude_units', values: ['kWh', 'kW', 'W', 'A', 'V', '°C', '%', 'Wh'],
        excludeDomains: ['switch', 'input_boolean', 'button', 'input_button', 'number', 'input_number', 'select', 'input_select', 'input_text']},
    'sonstiger_verbraucher_switch_entities': {type: 'state_on_off'},
}

// Namens-Hinweise je sensorMappings-Feld - wie SECTION_MATCH_KEYWORDS beim Geraete-Picker, nur eine
// Ebene tiefer (einzelne Sensor-Entity statt ganze Integration). Treibt scoreSensorEntityForField.
const SENSOR_MATCH_KEYWORDS = {
    'photovoltaic_powerflow_pv': ['pv', 'solar', 'photovolt', 'erzeug', 'generation', 'string'],
    'photovoltaic_powerflow_load': ['load', 'verbrauch', 'haus', 'consumption', 'hausnetz'],
    'photovoltaic_powerflow_grid': ['grid', 'netz', 'einspeis', 'bezug'],
    'photovoltaic_powerflow_battery': ['batter', 'akku', 'speicher', 'storage'],
    'battery_state_of_charge': ['soc', 'ladestand', 'akkustand', 'charge_level', 'state_of_charge'],
    'battery_storage_command_mode': ['mode', 'modus', 'betriebsart', 'command', 'storage_mode', 'operation'],
    'battery_charge_limit_current': ['charge_limit', 'lade_limit', 'ladestrom', 'max_charge', 'charging_current'],
    'battery_charge_limit_current_pv_surplus': ['charge_limit', 'lade_limit', 'ladestrom', 'max_charge', 'charging_current'],
    'battery_discharge_limit_current': ['discharge_limit', 'entlade_limit', 'entladestrom', 'max_discharge', 'discharging_current'],
    'battery_command_timeout': ['command_timeout', 'timeout', 'watchdog'],
    'heatpump_dhw_tank_temp': ['ww', 'dhw', 'warmwasser', 'boiler', 'tank', 'hot_water'],
    'heatpump_dhw_target_temp': ['ww_soll', 'dhw_target', 'warmwasser_soll', 'boiler_target', 'hot_water_target'],
    'heatpump_dhw_activated': ['ww', 'dhw', 'warmwasser', 'einmalige', 'one_time', 'boost'],
    'heatpump_dhw_on_off': ['ww', 'dhw', 'warmwasser', 'boiler'],
    [HEATING_ROD_SWITCH_KEY]: ['heizstab', 'heating_rod', 'boiler', 'heater', 'relay', 'relais', 'schalter', 'switch'],
    'heatpump_heating_target_temp_normal': ['soll', 'target', 'zieltemperatur', 'normaltemperatur', 'raumsoll'],
    'heatpump_heating_activated': ['heizung', 'heating', 'heizen', 'heat'],
    'heatpump_current_power_elect': ['leistung', 'power', 'elektrisch', 'elect'],
    'heatpump_on_off': ['betrieb', 'on_off', 'ein_aus', 'power', 'status', 'run'],
    'heatpump_temp_indoor_measured': ['raum', 'zimmer', 'indoor', 'room'],
    'heatpump_supply_temp_hp': ['vorlauf', 'supply', 'flow_temp', 'vl_temp'],
    'electronicvehicle_state_of_charge': ['soc', 'ladestand', 'akkustand', 'battery', 'charge_level'],
    'wallbox_current_charging_power': ['ladeleist', 'charging_power', 'charge_power', 'wallbox'],
    'wallbox_plugged': ['status', 'verbunden', 'connected', 'plugged', 'stecker', 'plug'],
    'electronicvehicle_home': ['standort', 'location', 'zuhause', 'home', 'tracker', 'presence'],
    'sonstiger_verbraucher_switch_entities': ['switch', 'schalter', 'steckdose', 'plug', 'relay'],
}

// Synthetischer integrationMappings-Eintrag (["demo"]) statt einer echten HA-Integration - siehe
// DEMO_CAPABLE_SECTIONS/DEMO_INTEGRATION_ID in app.py, DEMO_SECTION_SENSORS in sync_service.py.
// Zeigt plausible Beispieldaten, bis der Nutzer ein echtes Geraet hinterlegt - dieser Moment loest
// dann serverseitig automatisch die Anlage eines echten shyft-power-Accounts aus (siehe
// maybe_create_real_account in app.py), ganz ohne Popup/E-Mail-Abfrage.
const DEMO_INTEGRATION_ID = 'demo';

const INTEGRATION_SECTIONS = [
    {
        key: 'wechselrichter',
        label: 'Wechselrichter',
        sensors: ['photovoltaic_powerflow_pv', 'photovoltaic_powerflow_load', 'photovoltaic_powerflow_grid', 'photovoltaic_powerflow_battery'],
        actions: ['pv_feed_in_limit', 'consumption_limit_14a'],
        requiresDeviceClass: 'power',
        hasDemo: true
    },
    {
        key: 'batterie',
        // battery_storage_command_mode/battery_charge_limit_current/battery_discharge_limit_current
        // sind KEINE reinen Anzeige-Sensoren mehr, sondern Steuerungs-Entitaeten - werden jetzt unter
        // der "Steuerung"-Ueberschrift (siehe buildBatterySteuerungSection) verwaltet, nicht mehr hier
        // in der normalen Sensor-Zuordnungstabelle.
        label: 'Batterie',
        sensors: ['battery_state_of_charge'],
        actions: ['battery_charge_shift_pv_surplus', 'battery_discharge_shift', 'battery_grid_charge', 'battery_action_stop'],
        requiresDeviceClass: 'power',
        hasDemo: true
    },
    {
        key: 'heizstab',
        label: 'Heizstab',
        // Dieselben Sensor-Schluessel wie bei der Waermepumpe (Tank-Temperatur, Solltemperatur, "Heizstab aktiviert" = bisheriges
        // "Warmwasser gerade erwaermt?") - dadurch bleiben die Werte beim saisonalen Wechsel erhalten. Dazu die An-/Aus-Entitaet.
        // "Heizstab aktiviert" (heatpump_dhw_on_off) gibt es hier nicht als Sensorfeld: der Status kommt aus dem Schalter der Steuerung
        // "Heizstab ein-/ausschalten" (siehe mapped_entity_id in sync_service.py).
        sensors: ['heatpump_dhw_tank_temp', 'heatpump_dhw_target_temp', HEATING_ROD_SWITCH_KEY],
        actions: [],
        requiresDeviceClass: 'temperature',
        description: 'Wenn du dein Brauchwasser ausschließlich über den Heizstab erwärmst, statt über die Wärmepumpe, dann richte ihn hier ein. Shyft steuert den Stab dann vorausschauend, je nach Warmwasserbedarf.\nWenn du den Heizstab zusätzlich zu einer anderweitig bestehenden Heizung nutzt, dann richte ihn weiter unten als "Sonstigen Verbraucher" ein. Dort wird der Heizstab rein preisgesteuert zugeschaltet.'
    },
    {
        key: 'waermepumpe',
        label: 'Wärmepumpe',
        sensors: ['heatpump_dhw_tank_temp', 'heatpump_dhw_target_temp', 'heatpump_dhw_activated', 'heatpump_dhw_on_off', 'heatpump_heating_target_temp_normal', 'heatpump_heating_activated', 'heatpump_current_power_elect', 'heatpump_on_off', 'heatpump_supply_temp_hp'],
        actions: ['hot_water', 'heating_target_temp'],
        requiresDeviceClass: 'temperature',
        hasDemo: true
    },
    {
        key: 'raumtemperatur',
        label: 'Raumtemperatur',
        sensors: ['heatpump_temp_indoor_measured'],
        actions: [],
        requiresDeviceClass: 'temperature',
        description: 'Hinterlege einen Innenraum-Temperatursensor. Shyft stellt dann sicher, dass deine Räume nie zu kalt werden. Die Vorlauftemperatur deiner Wärmepumpe kann dann ohne Reserven gesteuert werden und so Kosten sparen. Hinterlegst du keinen Sensor, simulieren wir die Raumtemperatur.\nTipp: Wenn du das Minimum mehrerer Temperatursensoren verwenden willst, erstelle in Home Assistant einen entsprechenden Hilfssensor.'
    },
    {
        key: 'auto',
        label: 'Auto',
        sensors: ['electronicvehicle_state_of_charge', 'electronicvehicle_home'],
        actions: [],
        hasDemo: true,
        description: 'Tipp, wenn du Schwierigkeiten hast, dein Auto in Home Assistant einzubinden und Tibber als Stromanbieter nutzt: Hinterlege dein Auto in der Tibber App, dann kannst du über die Tibber-Integration den Ladestand deines Autos auslesen.'
    },
    {
        key: 'wallbox',
        label: 'Wallbox',
        sensors: ['wallbox_current_charging_power', 'wallbox_plugged'],
        actions: ['car_charge_start', 'car_charge_stop'],
        hasDemo: true
    },
    {
        key: 'sonstiger_verbraucher',
        label: 'Sonstiger Verbraucher',
        sensors: ['sonstiger_verbraucher_switch_entities'],
        actions: ['consumer_on', 'consumer_off'],
        description: 'Du kannst ein beliebiges Gerät, das du an- bzw. ausschalten möchtest, in die Shyft-Optimierungen integrieren. Du kannst einstellen, unterhalb welcher Preisschwelle das Gerät angeschaltet werden soll: Shyft berücksichtigt hierbei nicht nur den Preis deines Netzstroms, sondern bei selbst erzeugtem Strom auch deine PV-Einspeisevergütung und Ladeverluste deiner Batterie. Für die Shyft-Optimierungen musst du deshalb die ungefähre Dauerleistung des Geräts angeben.'
    },
]

// Hinweistext beim aktiven Demo-Gerät, je Geraetekachel mit dem passenden Begriff (siehe
// renderSectionBody). Fallback fuer kuenftige hasDemo-Sektionen ohne eigenen Eintrag.
const DEMO_DEVICE_NOTE_PREFIX = 'Demo-Gerät mit Beispieldaten hinterlegt. ';
const DEMO_DEVICE_NOTE_BY_SECTION = {
    wechselrichter: DEMO_DEVICE_NOTE_PREFIX + 'Binde den Wechselrichter aus deiner Home-Assistant-Umgebung ein. Wenn du keinen Wechselrichter hast, lösche das Demo-Gerät.',
    batterie: DEMO_DEVICE_NOTE_PREFIX + 'Binde die Batterie aus deiner Home-Assistant-Umgebung ein. Wenn du keine Batterie hast, lösche das Demo-Gerät.',
    heizstab: DEMO_DEVICE_NOTE_PREFIX + 'Binde den Heizstab aus deiner Home-Assistant-Umgebung ein. Wenn du keinen Heizstab hast, lösche das Demo-Gerät.',
    waermepumpe: DEMO_DEVICE_NOTE_PREFIX + 'Binde die Wärmepumpe aus deiner Home-Assistant-Umgebung ein. Wenn du keine Wärmepumpe hast, lösche das Demo-Gerät.',
    auto: DEMO_DEVICE_NOTE_PREFIX + 'Binde dein Elektroauto aus deiner Home-Assistant-Umgebung ein. Wenn du kein Elektroauto hast, lösche das Demo-Gerät.',
    wallbox: DEMO_DEVICE_NOTE_PREFIX + 'Binde die Wallbox aus deiner Home-Assistant-Umgebung ein. Wenn du keine Wallbox hast, lösche das Demo-Gerät.',
    raumtemperatur: DEMO_DEVICE_NOTE_PREFIX + 'Binde deinen Innenraum-Temperatursensor aus deiner Home-Assistant-Umgebung ein. Wenn du keinen Sensor einbinden möchtest, lösche das Demo-Gerät (Shyft simuliert die Raumtemperatur dann).',
};
const DEMO_DEVICE_NOTE_FALLBACK = DEMO_DEVICE_NOTE_PREFIX + 'Binde dein Gerät aus deiner Home-Assistant-Umgebung ein. Wenn du dieses Gerät nicht nutzt, lösche das Demo-Gerät.';

// Hinweis in der Problemliste der Konfigurationsseite (siehe computeMissingRequiredFieldsWarnings), solange eine
// Kachel das Demo-Geraet nutzt - ein Demo-Geraet gilt in der Navigation nicht als eingerichtet (rotes "✕").
const DEMO_DEVICE_SETUP_HINT_BY_SECTION = {
    wechselrichter: 'Richte deinen Wechselrichter ein oder lösche das Demo-Gerät.',
    batterie: 'Richte deine Batterie ein oder lösche das Demo-Gerät.',
    heizstab: 'Richte deinen Heizstab ein oder lösche das Demo-Gerät.',
    waermepumpe: 'Richte deine Wärmepumpe ein oder lösche das Demo-Gerät.',
    auto: 'Richte dein Elektroauto ein oder lösche das Demo-Gerät.',
    wallbox: 'Richte deine Wallbox ein oder lösche das Demo-Gerät.',
    raumtemperatur: 'Richte deinen Innenraum-Temperatursensor ein oder lösche das Demo-Gerät.',
};

function isDemoSelection(currentIds) {
    return currentIds.length === 1 && currentIds[0] === DEMO_INTEGRATION_ID;
}

// True, sobald mindestens eine Geraetekachel ein Geraet zugeordnet hat UND JEDE zugeordnete Kachel
// ausschliesslich das Demo-Geraet nutzt (kein einziges echtes Geraet irgendwo) - Grundlage fuer den
// "Demomodus. Jetzt Geräte einrichten"-Hinweis (siehe renderDashboardProblemBanner/
// renderSystemHealth). Eine komplett leere Kachel (noch nie etwas ausgewaehlt, z.B. Raumtemperatur/
// Sonstiger Verbraucher im frischen defaultShyftConfig.json) zaehlt dabei nicht gegen den
// Demomodus - sie ist einfach ungenutzt, nicht "auf Demo gestellt".
function isFullyDemoMode() {
    const integrationMappings = configData['integrationMappings'] || {};
    let hasAnyDemo = false;
    for (const section of INTEGRATION_SECTIONS) {
        const currentIds = integrationMappings[section.key] || [];
        if (currentIds.length === 0) continue;
        if (currentIds.length === 1 && currentIds[0] === DEMO_INTEGRATION_ID) {
            hasAnyDemo = true;
            continue;
        }
        return false;
    }
    return hasAnyDemo;
}

// Ohne Timeout bliebe ein haengender Request (Standby, WLAN-Wechsel, Ingress antwortet nicht) fuer immer offen - und
// damit z.B. dashboardLoadInFlight in loadDashboard gesetzt, sodass kein periodischer Refresh mehr durchkommt
// (Daten aktualisieren sich dann nie wieder, bis man die Seite neu laedt).
const GET_JSON_TIMEOUT_MS = 30000;

async function getJson(url, timeoutMs = GET_JSON_TIMEOUT_MS) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
        const response = await fetch(url, {signal: controller.signal});

        if (!response.ok) {
            throw new Error(`HTTP error! Status: ${response.status}`);
        }

        return await response.json();
    } catch (err) {
        if (err && err.name === 'AbortError') {
            throw new Error(`Timeout nach ${timeoutMs} ms: ${url}`);
        }
        throw err;
    } finally {
        clearTimeout(timer);
    }
}

// Test-Popup fuer die "Testen"-Buttons der Konfigurationsseite: zeigt Zeile fuer Zeile, was der Test gerade tut
// (Schritt, Wartezeit, aktueller Zustand der Entitaet, Ergebnis) und kann per "Abbrechen" beendet werden; nach dem
// Ende (erfolgreich, fehlgeschlagen oder abgebrochen) bleibt es offen, bis der Nutzer es mit "Schliessen" schliesst.
// Der Server sammelt die Zeilen unter der hier erzeugten Sitzungs-ID (Header X-Shyft-Test-Id, siehe
// _with_test_session/test_log in app.py) und liefert sie per GET /actions/test-log/<id>; Abbrechen setzt dort nur ein
// Flag, der Test raeumt danach selbst auf (Sollwert/Limits zuruecksetzen). Rueckgabe:
//   headers          - an JEDEN Test-Request dieses Popups haengen (fetch(..., {headers: {...popup.headers}}))
//   log(text, level) - eigene (clientseitige) Zeile, level: info|ok|warn|error|wait
//   isCancelRequested()
//   finish(result)   - Test ist zu Ende: result {success, partial, cancelled, message} (partial = bedingt erfolgreich, orange); holt zuerst noch Zeilen von
//                      Hintergrundschritten (z.B. Zuruecksetzen), zeigt dann das Ergebnis und "Schliessen"
//   closed           - Promise, die beim Schliessen des Popups aufgeloest wird
// options.sessionId: an einen bereits laufenden Test anhaengen (z.B. Heizungs-Test nach Seiten-Neuladen).
const TEST_POPUP_LEVEL_ICONS = {ok: '✓', error: '✗', warn: '!', wait: '…', info: '•', result: '►'};

function openTestPopup(title, options = {}) {
    const sessionId = options.sessionId || ('t' + Date.now().toString(36) + Math.random().toString(36).slice(2, 10));
    const logUri = insideHomeAssistant + '/actions/test-log/' + sessionId;
    const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

    const overlay = document.createElement('div');
    overlay.className = 'testPopupOverlay';
    const box = document.createElement('div');
    box.className = 'testPopup';
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    const heading = document.createElement('h3');
    heading.className = 'testPopupTitle';
    heading.textContent = title;
    const logEl = document.createElement('div');
    logEl.className = 'testPopupLog';
    const footer = document.createElement('div');
    footer.className = 'testPopupFooter';
    const statusEl = document.createElement('span');
    statusEl.className = 'testPopupStatus';
    statusEl.textContent = 'Test läuft …';
    const cancelButton = document.createElement('button');
    cancelButton.type = 'button';
    cancelButton.textContent = 'Abbrechen';
    const closeButton = document.createElement('button');
    closeButton.type = 'button';
    closeButton.textContent = 'Schließen';
    closeButton.hidden = true;
    footer.appendChild(statusEl);
    footer.appendChild(cancelButton);
    footer.appendChild(closeButton);
    box.appendChild(heading);
    box.appendChild(logEl);
    box.appendChild(footer);
    overlay.appendChild(box);
    document.body.appendChild(overlay);
    // Fokus ohne Scrollen setzen und merken, wohin er beim Schliessen zurueckkehrt (Testen-Button): das Popup darf die Seite
    // dahinter weder beim Oeffnen noch beim Schliessen verschieben.
    const previouslyFocused = document.activeElement;
    cancelButton.focus({preventScroll: true});

    let nextIndex = 0;
    let finished = false;
    let cancelRequested = false;
    let resolveClosed = () => {};
    const closed = new Promise(resolve => { resolveClosed = resolve; });

    function addLine(line) {
        const level = line.level || 'info';
        const row = document.createElement('div');
        row.className = 'testPopupLine level-' + level + (line.tone === 'warn' ? ' level-warn' : '');
        const time = document.createElement('span');
        time.className = 'testPopupTime';
        time.textContent = line.t || new Date().toLocaleTimeString('de-DE');
        const icon = document.createElement('span');
        icon.className = 'testPopupIcon';
        icon.textContent = TEST_POPUP_LEVEL_ICONS[level] || '•';
        const text = document.createElement('span');
        text.className = 'testPopupText';
        text.textContent = line.text;
        row.appendChild(time);
        row.appendChild(icon);
        row.appendChild(text);
        logEl.appendChild(row);
        logEl.scrollTop = logEl.scrollHeight;
    }

    async function pollOnce() {
        try {
            const result = await getJson(logUri + '?since=' + nextIndex);
            for (const line of result.lines || []) addLine(line);
            nextIndex = result.next || nextIndex;
            return result;
        } catch (err) {
            console.log(err);
            return null;
        }
    }

    // Abfragen nacheinander, damit keine Zeile doppelt erscheint (Intervall + finish() koennten sich ueberlappen).
    let pollChain = Promise.resolve();
    let pollQueued = false;
    function pollSerial() {
        pollChain = pollChain.then(pollOnce);
        return pollChain;
    }
    const timer = setInterval(() => {
        if (pollQueued || finished) return;
        pollQueued = true;
        pollSerial().finally(() => { pollQueued = false; });
    }, 1000);

    function close() {
        clearInterval(timer);
        document.removeEventListener('keydown', onKeyDown);
        // Scrollposition der Seite merken und nach dem Entfernen des Popups wiederherstellen (Entfernen des fokussierten
        // Schliessen-Buttons bzw. Layout-Aenderungen waehrend des Tests duerfen die Seite nicht springen lassen).
        const scrollX = window.scrollX, scrollY = window.scrollY;
        overlay.remove();
        if (previouslyFocused && previouslyFocused.isConnected && typeof previouslyFocused.focus === 'function') {
            previouslyFocused.focus({preventScroll: true});
        }
        window.scrollTo(scrollX, scrollY);
        requestAnimationFrame(() => window.scrollTo(scrollX, scrollY));
        resolveClosed();
    }
    function onKeyDown(event) {
        if (event.key === 'Escape' && finished) close();
    }
    document.addEventListener('keydown', onKeyDown);
    closeButton.addEventListener('click', close);

    cancelButton.addEventListener('click', async () => {
        cancelRequested = true;
        cancelButton.disabled = true;
        cancelButton.textContent = 'Wird abgebrochen …';
        try {
            const response = await fetch(logUri + '/cancel', {method: 'POST'});
            if (!response.ok) {
                // Der Server kennt die Sitzung (noch) nicht - der Test-Request ist evtl. noch nicht angekommen: nochmal klicken.
                cancelRequested = false;
                cancelButton.disabled = false;
                cancelButton.textContent = 'Abbrechen';
            }
        } catch (err) {
            console.log(err);
            cancelRequested = false;
            cancelButton.disabled = false;
            cancelButton.textContent = 'Abbrechen';
        }
    });

    async function finish(result) {
        if (finished) return;
        finished = true;
        const outcome = result || {success: false, message: 'Der Test konnte nicht abgeschlossen werden (Verbindung zum Add-on unterbrochen?)'};
        statusEl.textContent = 'Räume auf …';
        cancelButton.hidden = true;  // ab hier laeuft nur noch das Aufraeumen/Zuruecksetzen - das soll nicht mehr unterbrochen werden
        // Hintergrundschritte des Tests (z.B. Zuruecksetzen der Batterie-Entitaeten) laufen nach der Antwort noch eine Weile.
        for (let i = 0; i < 20; i++) {
            const state = await pollSerial();
            if (!state || !state.busy) break;
            await sleep(1000);
        }
        cancelButton.hidden = true;
        closeButton.hidden = false;
        closeButton.focus({preventScroll: true});
        if (outcome.cancelled) {
            statusEl.textContent = 'Test abgebrochen';
            statusEl.className = 'testPopupStatus status-warn';
            addLine({level: 'result', text: 'Ergebnis: Test abgebrochen.' + (outcome.message && outcome.message !== 'Test abgebrochen' ? ' ' + outcome.message : '')});
        } else if (outcome.success && outcome.partial) {
            // Bedingt erfolgreich (orange): der Test ist bestanden, ein Teil konnte aber nicht geprueft werden - der Nutzer soll nachsehen.
            statusEl.textContent = 'Test bedingt erfolgreich';
            statusEl.className = 'testPopupStatus status-warn';
            addLine({level: 'result', tone: 'warn', text: 'Ergebnis: Test bedingt erfolgreich.' + (outcome.message ? ' ' + outcome.message : '')});
        } else if (outcome.success) {
            statusEl.textContent = 'Test erfolgreich';
            statusEl.className = 'testPopupStatus status-ok';
            addLine({level: 'result', text: 'Ergebnis: Test erfolgreich.'});
        } else {
            statusEl.textContent = 'Test fehlgeschlagen';
            statusEl.className = 'testPopupStatus status-error';
            addLine({level: 'result', text: 'Ergebnis: Test fehlgeschlagen' + (outcome.message ? ' – ' + outcome.message : '.')});
        }
    }

    return {
        id: sessionId,
        headers: {'X-Shyft-Test-Id': sessionId},
        log: (text, level = 'info') => addLine({level, text}),
        isCancelRequested: () => cancelRequested,
        finish,
        closed,
    };
}

// Historie-abgeleitete Formsignale (negativ? Tag/Nacht-Muster wie PV? bidirektional wie Netz/
// Batterie?) fuer die uebergebenen Entities - siehe /entity-history-signals in app.py und
// scoreSensorEntityForField. Best-effort: {} bei jedem Fehler oder leerer Eingabe, der Aufrufer
// (renderSectionBody) belaesst die Sensor-Dropdowns dann einfach bei der rein namens-/attribut-
// basierten Sortierung.
async function fetchEntityHistorySignals(entityIds) {
    if (!entityIds || entityIds.length === 0) return {};
    try {
        return await getJson(insideHomeAssistant + '/entity-history-signals?entity_ids=' + encodeURIComponent(entityIds.join(',')));
    } catch (err) {
        console.log(err);
        return {};
    }
}

async function putJson(url, data) {
    const response = await fetch(url, {
        method: "PUT",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    });

    if (!response.ok) {
        throw new Error(`HTTP error! Status: ${response.status}`);
    }

    return await response.json();
}

async function postJson(url, data) {
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    });

    if (!response.ok) {
        throw new Error(`HTTP error! Status: ${response.status}`);
    }

    return await response.json();
}


const VALUE_POSTFIX = "_value";
const ACTOR_VALUE_POSTFIX = "_actor_value";
const ACTION_TOGGLE_POSTFIX = "_toggle";

// Actions the addon sets up and calls itself (via a generated script), rather than
// asking the user to paste an automation/script entity id.
// Actions the addon controls directly (writes the entity itself), no user-side automation needed -
// mirrors the Home Assistant entity domains handled in AUTO_MANAGED_CONTROLS in app.py.
const AUTO_MANAGED_CONTROLS = [
    // onlyIncrement: nur der +1°C-Test wird angeboten (Nutzer-Vorgabe: ein Absenktest bringt keinen
    // zusaetzlichen Erkenntnisgewinn gegenueber dem Erhoehungstest).
    {key: 'heating_target_temp', type: 'number', sensorField: 'heatpump_heating_target_temp_normal', actionKeys: ['heating_target_temp'], titleLabel: 'Heizung Soll-Temperatur (aktuell)', unit: '°C', step: 1, onlyIncrement: true, hasAutomationVariant: true},
    // Reine Steuerungen ohne Sensor-Gegenstueck (kein sensorField, keine "Direkt steuern"-Option) -
    // siehe automationOnly in buildAutoManagedNumberControl.
    {key: 'pv_feed_in_limit', type: 'number', actionKeys: ['pv_feed_in_limit'], titleLabel: 'PV: Einspeisung begrenzen', unit: '', step: 1, automationOnly: true,
        tooltip: 'Diese Automation kannst du in Verbindung mit einem SPiNE EnergyLink One Gateway nutzen, um nach §9 EEG die PV-Einspeiseleistung zu begrenzen.'},
    {key: 'consumption_limit_14a', type: 'number', actionKeys: ['consumption_limit_14a'], titleLabel: 'Verbrauch begrenzen §14a', unit: '', step: 1, automationOnly: true,
        tooltip: 'Diese Automation kannst du in Verbindung mit einem SPiNE EnergyLink One Gateway nutzen, um nach §14a EnWG den Stromnetzbezug zu begrenzen.'},
    {key: 'consumer_on_off', type: 'switch', sensorField: 'sonstiger_verbraucher_switch_entities', actionKeys: ['consumer_on', 'consumer_off'], titleLabel: 'Sonstiger Verbraucher (aktuell)', hasAutomationVariant: true},
];
const AUTO_MANAGED_ACTION_KEYS = new Set(AUTO_MANAGED_CONTROLS.flatMap(c => c.actionKeys));

// Die vier Batterie-Aktionstypen bekommen ihre eigene "Steuerung"-UI (siehe
// buildBatterySteuerungSection) statt der generischen einzeiligen Automation-Zuordnung - werden
// deshalb aus der "manualActions"-Tabelle ausgeschlossen (bleiben aber in section.actions, damit
// ihr Toggle weiterhin ueber den bestehenden generischen Mechanismus gespeichert wird).
const BATTERY_DIRECT_ACTION_KEYS = new Set([
    'battery_charge_shift_pv_surplus', 'battery_discharge_shift', 'battery_grid_charge', 'battery_action_stop'
]);
// Je Aktionstyp die "primaere" gekoppelte Steuerungs-Entitaet, die bei Variante "direct"
// mindestens gesetzt sein muss, damit die Geraete-Kachel als vollstaendig konfiguriert gilt -
// analog zu control.sensorField bei AUTO_MANAGED_CONTROLS (siehe isSectionComplete).
const BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS = {
    battery_charge_shift_pv_surplus: 'battery_charge_limit_current_pv_surplus',
    battery_discharge_shift: 'battery_discharge_limit_current',
    battery_grid_charge: 'battery_charge_limit_current',
    battery_action_stop: 'battery_charge_limit_current',
};

// "Auto laden" gets its own bespoke recipe UI (buildCarChargeControl) instead of the uniform
// AUTO_MANAGED_CONTROLS shape, since it's a multi-stage, manufacturer-varying command sequence.
const CAR_CHARGE_ACTION_KEYS = new Set(['car_charge_start', 'car_charge_stop']);

// "Warmwasser" also gets a device+service picker (buildHotWaterControl) rather than the
// "map an existing Home-Assistant automation" approach every other manual action still uses -
// unlike those, it's a single fixed action (no branches, no computed value, no Ende-Verhalten).
const HOT_WATER_ACTION_KEYS = new Set(['hot_water']);

// Kein Befehl zum AKTIVIEREN der Warmwasserbereitung: number.set_value setzt nur einen Zahlenwert (die Solltemperatur
// dafuer kommt ohnehin dynamisch aus dem Target Value der Warmwasser-Aktion, siehe "Warmwasser: Solltemperatur").
// Wird in der Befehlsauswahl ausgeblendet; ein aelter gespeicherter Eintrag wird beim Laden verworfen (siehe
// dropForbiddenHotWaterService) - sonst erschiene wieder das "value"-Feld dieses Befehls.
const HOT_WATER_FORBIDDEN_SERVICES = new Set(['number.set_value']);
function dropForbiddenHotWaterService() {
    const recipe = configData['hotWaterRecipe'];
    if (recipe && HOT_WATER_FORBIDDEN_SERVICES.has(recipe.service)) {
        configData['hotWaterRecipe'] = {...recipe, service: '', sharedFields: {}, branchFields: {}};
    }
}

// The branches each "Auto laden" recipe stage splits its enum fields into (see
// buildBranchedStageFields) - phaseCount by computed phase count, control by start vs. stop.
// amperage has no branches: its Ampere value is always the same computed number regardless of
// outcome, so it gets one or more auto-filled fields instead (see amountFields).
//
// Stufen mit Zweigen (phaseCount, control) speichern je Zweig einen eigenen Befehl samt Feldern:
// {branches: {'1': {service, sharedFields}, '3': {...}}} - so kann "starten" z.B. switch.turn_on und
// "beenden" switch.turn_off sein (siehe buildBranchStage). Aelteres Format (ein Befehl fuer die ganze
// Stufe + branchFields) wird beim Laden umgewandelt (siehe stageToBranches); app.py versteht beide.
const CAR_CHARGE_STAGE_BRANCHES = {
    phaseCount: {keys: ['1', '3'], labels: ['Mit 1 Phase laden', 'Mit 3 Phasen laden']},
    amperage: {keys: [], labels: [], amountUnit: 'A'},
    control: {keys: ['start', 'stop'], labels: ['Ladevorgang starten', 'Ladevorgang beenden']},
};

// Wandelt eine gespeicherte Stufe in das Format "Befehl je Zweig" um: Stufen im alten Format (ein Befehl,
// gemeinsame Felder + branchFields) geben jedem Zweig den bisherigen Befehl mit gemeinsamen und Zweig-Feldern.
function stageToBranches(stage, branchKeys) {
    const result = {};
    const source = stage || {};
    for (const key of branchKeys) {
        if (source.branches) {
            result[key] = source.branches[key] || {service: '', sharedFields: {}};
        } else {
            result[key] = {
                service: source.service || '',
                sharedFields: {...(source.sharedFields || {}), ...((source.branchFields || {})[key] || {})},
            };
        }
    }
    return {branches: result};
}

// Stufe mit Zweigen vollstaendig? Jeder Zweig braucht einen Befehl (altes Format: der eine Befehl der Stufe).
function isBranchStageComplete(stage, branchKeys) {
    if (!stage) return false;
    if (stage.branches) return branchKeys.every(key => !!(stage.branches[key] || {}).service);
    return !!stage.service;
}

// actorMappings keys that get an on/off "nur simulieren" toggle. battery_action_stop/car_charge_stop
// are shared stop-actors for an already-toggled type and don't get their own toggle.
const ACTION_TYPE_TOGGLE_KEYS = new Set([
    'pv_feed_in_limit', 'consumption_limit_14a', 'battery_charge_shift_pv_surplus',
    'battery_discharge_shift', 'battery_grid_charge', 'hot_water', 'car_charge_start', 'consumer_on'
]);

// Aktionstypen, deren Steuerungs-Schalter weiterhin auf der Konfigurationsseite stehen: die zwei SPiNE-Gateway-Automationen
// (standardmaessig aus, nur fuer wenige Nutzer) - alle anderen Schalter stehen auf der Gerätesteuerung-Seite.
const CONFIG_PAGE_TOGGLE_KEYS = new Set(['pv_feed_in_limit', 'consumption_limit_14a']);

const NOTIFICATION_TYPES = {
    'action_start_end': 'Aktionen starten / beenden (alle)',
    'action_start_end_errors_only': 'Aktionen starten / beenden (nur bei Fehlern)',
    'device_status_deviation': 'Geräteverhalten abweichend von Shyft-Steuerung',
    'charge_announcement': 'Geplante Ladevorgänge ankündigen'
};

// Neue Benachrichtigungen, die ohne explizite Zustimmung aus sind (statt der Standardregel "an, solange nicht ausdruecklich aus").
const NOTIFICATION_TYPES_DEFAULT_OFF = new Set(['action_start_end_errors_only', 'charge_announcement']);

// Erklaerung im Info-Fragezeichen neben dem jeweiligen Benachrichtigungs-Toggle (optional).
const NOTIFICATION_TYPE_DESCRIPTIONS = {
    'charge_announcement': 'Schickt um 18 Uhr und um 6 Uhr eine Nachricht, wenn in den nächsten 12 Stunden ein Ladevorgang geplant ist und das Auto nicht eingesteckt ist ("Verbinde dein Fahrzeug, geplante Ladung: XX kWh um XX Uhr. Ersparnis: XX €"). Ist das Auto abwesend (Sensor "Auto - Zuhause?"), kommt die Nachricht sofort bei der Ankunft zu Hause. Wird der Ladevorgang verschoben oder abgesagt, folgt eine Update-Nachricht. Jede Nachricht wird nur einmal gesendet.'
};

// "Alle" und "nur bei Fehlern" schliessen sich gegenseitig aus (Nutzer-Vorgabe: entweder/oder) -
// schaltet der Nutzer eines ein, wird das jeweils andere automatisch ausgeschaltet (siehe
// renderGeneralConfigSection). Bidirektional, damit dieselbe Logik fuer beide Richtungen greift.
const NOTIFICATION_TYPE_EXCLUSIVE_PAIRS = {
    action_start_end: 'action_start_end_errors_only',
    action_start_end_errors_only: 'action_start_end',
};

// Which device section (see INTEGRATION_SECTIONS) each shyft-power "Action Name" belongs to -
// used only to look up that section's selected integration for its brand icon (getActionIconUrl).
const ACTION_NAME_TO_SECTION_KEY = {
    'PV: Einspeisung begrenzen': 'wechselrichter',
    'Verbrauch begrenzen (§14a)': 'wechselrichter',
    'Batterie-Laden verschieben (PV-Überschuss)': 'batterie',
    'Batterie-Entladen verschieben': 'batterie',
    'Batterie netzladen': 'batterie',
    'Warmwasser': 'waermepumpe',
    'Heizung Soll-Temperatur': 'waermepumpe',
    'Auto laden': 'wallbox',
    'Verbraucher an': 'sonstiger_verbraucher',
};

// Home Assistant's public, unauthenticated brand-icon CDN - the same one HA's own frontend uses
// for integration logos in Settings -> Devices & Services, no call to the user's instance needed.
function getActionIconUrl(actionName) {
    const sectionKey = actionName === 'Warmwasser' ? hotWaterSectionKey() : ACTION_NAME_TO_SECTION_KEY[actionName];
    if (!sectionKey) return null;
    const selectedIds = currentIntegrationSelections[sectionKey] || [];
    if (selectedIds.length === 0) return null;
    const integration = integrationsData.integrations.find(i => i.id === selectedIds[0]);
    if (!integration) return null;
    const match = integration.name.match(/\(([^)]+)\)$/);
    if (!match) return null;
    return `https://brands.home-assistant.io/_/${match[1]}/icon.png`;
}

let currentIntegrationSelections = {};

// Reads one recipe stage's service + field values back out of the DOM (see
// buildBranchedStageFields for how they're rendered) - shared by "Auto laden"'s per-stage loop and
// the single-stage "Warmwasserbereitung" recipe, since both are built from the same picker.
// previousSharedFields carries forward whatever was already saved for a field that's no longer
// rendered (see the isNumber branch below), so it isn't silently wiped out on the next save.
function readStageFromDom(idPrefix, stageKey, integrationKey, amountUnit, branchKeys, previousSharedFields, inlineEnum = false) {
    const serviceElement = document.getElementById(idPrefix + stageKey + '_service');
    if (!serviceElement) return null;
    const stage = {service: serviceElement.value, sharedFields: {}, branchFields: {}, amountFields: []};
    const match = allServiceOptions.find(s => s.service === serviceElement.value);
    if (match) {
        // Mehrere Zahlenfelder gleichzeitig (z.B. Easee's set_charger_dynamic_limit: Strom UND
        // time_to_live) lassen sich nur ueber die deklarierte Einheit unterscheiden. Gibt es aber
        // nur EIN Zahlenfeld ueberhaupt (z.B. number.set_value's "value" - HA deklariert dafuer
        // keine feste Einheit, die haengt ja von der Zahlen-Entitaet ab), gibt es nichts zu
        // verwechseln - das ist dann immer das Mengenfeld, auch ohne Einheitstreffer.
        const numberFieldsInMatch = match.fields.filter(f => f.isNumber && f.options.length === 0);
        for (const field of match.fields) {
            // inlineEnum (Befehl je Zweig): auch Felder mit festen Auswahlwerten stehen als normales Feld im Block
            if (field.options.length === 0 || inlineEnum) {
                if (field.isDevice) {
                    // never shown in the UI - always the already-selected integration's own device
                    const devices = getIntegrationDevices(integrationKey);
                    if (devices.length > 0) stage.sharedFields[field.name] = devices[0].id;
                    continue;
                }
                if (amountUnit && field.isNumber) {
                    if (field.unit === amountUnit || numberFieldsInMatch.length === 1) {
                        // reliably picked out via its declared unit (e.g. "A"), or - if it's the
                        // only number field this service has at all - by elimination; never shown
                        // in the UI, always gets the computed value at call time
                        stage.amountFields.push(field.name);
                    } else if (previousSharedFields && previousSharedFields[field.name] !== undefined) {
                        // a stage that cares about an amount field (e.g. the amperage stage) also
                        // hides any OTHER number field it has (e.g. Easee's time_to_live) - it's
                        // config-once data, not something worth re-showing an input for every
                        // time, so just keep whatever was already configured
                        stage.sharedFields[field.name] = previousSharedFields[field.name];
                    }
                    continue;
                }
                const el = document.getElementById(idPrefix + stageKey + '_field_' + field.name);
                if (el) stage.sharedFields[field.name] = el.value;
            } else {
                for (const branchKey of branchKeys) {
                    const el = document.getElementById(idPrefix + stageKey + '_branch_' + branchKey + '_field_' + field.name);
                    if (el) {
                        stage.branchFields[branchKey] = stage.branchFields[branchKey] || {};
                        stage.branchFields[branchKey][field.name] = el.value;
                    }
                }
            }
        }
    }
    return stage;
}

async function saveConfigurationNow() {
    const sensorValues = {...(configData["sensorMappings"] || {})};
    const actorValues = {...(configData["actorMappings"] || {})};
    const integrationValues = {};
    const actionTypeEnabled = {...(configData["actionTypeEnabled"] || {})};

    for (const section of INTEGRATION_SECTIONS) {
        integrationValues[section.key] = currentIntegrationSelections[section.key] || [];

        for (const key of section.sensors) {
            const element = document.getElementById(key + VALUE_POSTFIX);
            // Nur echte Eingabefelder: Mehrfachauswahlen (buildMultiSensorField) tragen dieselbe Id an ihrem
            // Container-<div>, halten ihre Liste aber direkt in configData - nicht aus dem DOM ueberschreiben.
            if (element && typeof element.value === 'string') {
                sensorValues[key] = extractEntityId(element.value);
            }
        }
        for (const key of section.actions) {
            const element = document.getElementById(key + ACTOR_VALUE_POSTFIX);
            if (element) {
                actorValues[key] = extractEntityId(element.value);
            }
            const toggleElement = document.getElementById(key + ACTION_TOGGLE_POSTFIX);
            if (toggleElement) {
                actionTypeEnabled[key] = toggleElement.checked;
            }
        }
    }
    const controlVariant = {...(configData["controlVariant"] || {})};
    for (const control of AUTO_MANAGED_CONTROLS) {
        const toggleKey = control.actionKeys[0];
        const toggleElement = document.getElementById(toggleKey + ACTION_TOGGLE_POSTFIX);
        if (toggleElement) {
            actionTypeEnabled[toggleKey] = toggleElement.checked;
        }
        if (!control.hasAutomationVariant) continue;
        const variantElement = document.getElementById(control.key + '_variant');
        if (variantElement) {
            controlVariant[control.key] = variantElement.value;
        }
        if (control.type === 'number') {
            const automationElement = document.getElementById(control.key + '_ha_automation_entity');
            if (automationElement) {
                actorValues[control.key] = automationElement.value;
            }
        } else {
            const onElement = document.getElementById('consumer_on_ha_automation_entity');
            if (onElement) actorValues['consumer_on'] = onElement.value;
            const offElement = document.getElementById('consumer_off_ha_automation_entity');
            if (offElement) actorValues['consumer_off'] = offElement.value;
        }
    }

    // Batterie-Steuerung: analog zum AUTO_MANAGED_CONTROLS-Muster oben, aber eigenstaendig
    // (siehe buildBatterySteuerungSection) - Varianten-Dropdown + HA-Automation-Feld je Aktionstyp.
    // Die gekoppelten Limit-Entitaeten (Lade-/Entladeleistung/Timeout) schreiben sich selbst direkt
    // in configData['sensorMappings'] (siehe buildBatteryCoupledEntityField) und werden hier ueber
    // den sensorValues-Spread oben bereits mit uebernommen.
    for (const actionKey of BATTERY_DIRECT_ACTION_KEYS) {
        const variantElement = document.getElementById(actionKey + '_variant');
        if (variantElement) {
            controlVariant[actionKey] = variantElement.value;
        }
        const automationElement = document.getElementById(actionKey + '_ha_automation_entity');
        if (automationElement) {
            actorValues[actionKey] = automationElement.value;
        }
    }
    const batteryModeNetzladenElement = document.getElementById('battery_mode_netzladen_value');
    const batteryModeNetzladenValue = batteryModeNetzladenElement ? batteryModeNetzladenElement.value : (configData["batteryModeNetzladenValue"] ?? null);
    const batteryModeSelfConsumptionElement = document.getElementById('battery_mode_self_consumption_value');
    const batteryModeSelfConsumptionValue = batteryModeSelfConsumptionElement ? batteryModeSelfConsumptionElement.value : (configData["batteryModeSelfConsumptionValue"] ?? null);

    const notificationTargets = {...(configData["notificationTargets"] || {})};
    const phoneInput = document.getElementById('notificationPhone');
    if (phoneInput) {
        notificationTargets['phone'] = phoneInput.value;
    }
    const notificationsEnabled = {...(configData["notificationsEnabled"] || {})};
    for (const key of Object.keys(NOTIFICATION_TYPES)) {
        const toggleElement = document.getElementById('notification_' + key + ACTION_TOGGLE_POSTFIX);
        if (toggleElement) {
            notificationsEnabled[key] = toggleElement.checked;
        }
    }

    const carChargeRecipe = {...(configData["carChargeRecipe"] || {})};
    const recipeTypeElement = document.getElementById('car_charge_recipe_type');
    if (recipeTypeElement) {
        carChargeRecipe.type = recipeTypeElement.value;
    }
    const haAutomationEntityElement = document.getElementById('car_charge_ha_automation_entity');
    if (haAutomationEntityElement) {
        carChargeRecipe.haAutomationEntityId = haAutomationEntityElement.value;
    }
    for (const stageKey of Object.keys(CAR_CHARGE_STAGE_BRANCHES)) {
        const branch = CAR_CHARGE_STAGE_BRANCHES[stageKey];
        if (branch.keys.length > 0) {
            // Stufe mit Zweigen: je Zweig ein eigener Befehl samt Feldern (siehe buildBranchStage)
            const previousBranches = stageToBranches(carChargeRecipe[stageKey], branch.keys).branches;
            const branches = {};
            let anyBlock = false;
            for (const key of branch.keys) {
                const block = readStageFromDom('car_charge_', stageKey + '_' + key, 'wallbox', undefined, [], (previousBranches[key] || {}).sharedFields, true);
                if (block) {
                    anyBlock = true;
                    branches[key] = {service: block.service, sharedFields: block.sharedFields};
                } else {
                    branches[key] = previousBranches[key];
                }
            }
            if (anyBlock) carChargeRecipe[stageKey] = {branches};
            continue;
        }
        const stage = readStageFromDom('car_charge_', stageKey, 'wallbox', branch.amountUnit, branch.keys, (carChargeRecipe[stageKey] || {}).sharedFields);
        if (stage) carChargeRecipe[stageKey] = stage;
    }

    const hotWaterStage = readStageFromDom('hot_water_', 'hotWater', 'waermepumpe', undefined, [], (configData["hotWaterRecipe"] || {}).sharedFields);
    const hotWaterRecipe = hotWaterStage || (configData["hotWaterRecipe"] || {});
    const hotWaterVariantElement = document.getElementById('hot_water_variant');
    if (hotWaterVariantElement) {
        hotWaterRecipe.type = hotWaterVariantElement.value;
    }
    const hotWaterAutomationElement = document.getElementById('hot_water_ha_automation_entity');
    if (hotWaterAutomationElement) {
        hotWaterRecipe.haAutomationEntityId = hotWaterAutomationElement.value;
    }

    const toBeWritten = {
        "sensorMappings": sensorValues,
        "actorMappings": actorValues,
        "integrationMappings": integrationValues,
        "actionTypeEnabled": actionTypeEnabled,
        "controlVariant": controlVariant,
        "carChargeRecipe": carChargeRecipe,
        "hotWaterRecipe": hotWaterRecipe,
        "notificationTargets": notificationTargets,
        "notificationsEnabled": notificationsEnabled,
        "wallboxConnectionStatusMapping": configData["wallboxConnectionStatusMapping"] || {},
        "carBatteryCapacityKwh": configData["carBatteryCapacityKwh"] ?? null,
        "carConsumptionKwhPer100km": configData["carConsumptionKwhPer100km"] ?? null,
        "wallboxMaxPhases": configData["wallboxMaxPhases"] ?? 3,
        "wallboxMaxCurrentAmps": configData["wallboxMaxCurrentAmps"] ?? 16,
        "batteryFlowSignOverride": configData["batteryFlowSignOverride"] ?? null,
        "powerSensorSigns": configData["powerSensorSigns"] ?? {},
        "evChargeRule": configData["evChargeRule"] ?? evChargeRuleFromLegacy(configData["evSocNormal"]),
        // Bis 0.0.44.33 fehlten alle uebrigen "einfachen" staticConfig-Felder (Waermepumpe/Batterie/
        // Strompreise/Optimierung) hier komplett - sie wurden per change-Handler nur lokal in
        // configData gesetzt, aber nie tatsaechlich per PUT mitgeschickt. writeConfig in app.py
        // uebernimmt nur Keys, die im PUT-Body stehen (data.update(incoming)) - die Auswahl ging
        // also bei jedem naechsten Speichern wieder verloren. Default-Werte hier spiegeln exakt die
        // defaultValue der jeweiligen buildXyzField-Funktion oben.
        "hpType": configData["hpType"] ?? 'Air-Water',
        "hpBuildingSize": configData["hpBuildingSize"] ?? '130 m²',
        "hpEnergyEfficiency": configData["hpEnergyEfficiency"] ?? 'C (90 kWh/a/m²)',
        "hpDhwTankSize": configData["hpDhwTankSize"] ?? 'klein (200 Liter)',
        "hpMaxPower": configData["hpMaxPower"] ?? 'mittel (6 kW)',
        "hpMaxSupplyTempC": configData["hpMaxSupplyTempC"] ?? 55,
        "hpHeatingTargetTempMin": configData["hpHeatingTargetTempMin"] ?? 21,
        "hpHeatingBuffer": configData["hpHeatingBuffer"] ?? 'mittel__0.2',
        "hpHeatingCurveLevel": configData["hpHeatingCurveLevel"] ?? 0,
        "hpHeatingCurveSlope": configData["hpHeatingCurveSlope"] ?? 1.2,
        "batteryCapacityKwh": configData["batteryCapacityKwh"] ?? 10,
        "batterySocMinPercent": configData["batterySocMinPercent"] ?? 10,
        "batteryMaxChargeKw": configData["batteryMaxChargeKw"] ?? null,
        "batteryModeNetzladenValue": batteryModeNetzladenValue,
        "batteryModeSelfConsumptionValue": batteryModeSelfConsumptionValue,
        "coPriceGas": configData["coPriceGas"] ?? 0.1,
        "odPriceThresholdCent": configData["odPriceThresholdCent"] ?? null,
        "odPowerKw": configData["odPowerKw"] ?? null,
        "optimizationPeriodsSite": configData["optimizationPeriodsSite"] ?? 48,
        "electricityPriceBuy": configData["electricityPriceBuy"] ?? 'mittel (30 Cent)',
        "electricityPriceSell": configData["electricityPriceSell"] ?? 'mittel (10 Cent)',
        "electricityTariffMode": configData["electricityTariffMode"] ?? 'fixed',
        "electricityFixedCent": configData["electricityFixedCent"] ?? null,
        "electricityHtCent": configData["electricityHtCent"] ?? null,
        "electricityNtCent": configData["electricityNtCent"] ?? null,
        "electricityHtWindows": configData["electricityHtWindows"] ?? [],
        "electricityDynamicSurchargeCent": configData["electricityDynamicSurchargeCent"] ?? null,
        "electricityNetzentgeltHtCent": configData["electricityNetzentgeltHtCent"] ?? null,
        "electricityNetzentgeltNtCent": configData["electricityNetzentgeltNtCent"] ?? null,
        "electricityNetzentgeltStandardCent": configData["electricityNetzentgeltStandardCent"] ?? null,
        "electricityNetzentgeltWindows": configData["electricityNetzentgeltWindows"] ?? [],
        "electricityModul3HtCent": configData["electricityModul3HtCent"] ?? null,
        "electricityModul3NtCent": configData["electricityModul3NtCent"] ?? null,
        "electricityModul3StandardCent": configData["electricityModul3StandardCent"] ?? null,
        "electricityNetzentgeltQuarters": configData["electricityNetzentgeltQuarters"] ?? [],
        "electricityGridOperatorId": configData["electricityGridOperatorId"] ?? '',
        "electricityGridOperatorName": configData["electricityGridOperatorName"] ?? '',
        "electricityGridOperatorYear": configData["electricityGridOperatorYear"] ?? null,
        "electricityGridFeeCent": configData["electricityGridFeeCent"] ?? null,
        "electricityNetzentgeltOtherCent": configData["electricityNetzentgeltOtherCent"] ?? null,
        "electricitySellCent": configData["electricitySellCent"] ?? null,
        "electricitySellMode": configData["electricitySellMode"] ?? 'feed_in_tariff',
        "electricityDirectMarketingCostCent": configData["electricityDirectMarketingCostCent"] ?? null,
        "feedInLimitEnabled": configData["feedInLimitEnabled"] === true,
        "feedInLimitKw": configData["feedInLimitKw"] ?? null,
        "heatingRodControl": isHeatingRodToggleOn(),
        "heatingRodMaxPowerKw": configData["heatingRodMaxPowerKw"] ?? null,
        "heatingRodMaxPower": configData["heatingRodMaxPower"] ?? null,  // Altbestand (Stufen-Auswahl), nur noch Quelle fuer den Default von heatingRodMaxPowerKw
        "heatingRodMaxTempC": configData["heatingRodMaxTempC"] ?? 95,
        // Konfig-Keys, die der Nutzer bewusst geaendert/bestaetigt hat (siehe markConfigFieldTouched) -
        // steuert den roten Rahmen um unbestaetigte Default-Felder und das Aufklappen der Kachel.
        "touchedFields": configData["touchedFields"] || [],
    };
    const response = await putJson(configUri, toBeWritten);
    configData = response;
    for (const control of document.querySelectorAll('.autoActionControl')) {
        if (control.__refresh) {
            control.__refresh();
        }
    }
}

let saveStatusTimeout = null;

// Sammelstelle fuer Konfigurations-Warnhinweise ("muss behoben werden, bevor Shyft funktioniert")
// oben auf der Konfigurationsseite - zwei Quellen: backend-seitige Pruefungen, die Live-Daten
// brauchen (siehe compute_config_warnings in app.py, z.B. die Wallbox-Status-Zuordnung), und die
// rein client-seitige computeMissingRequiredFieldsWarnings oben (fehlende Pflichtfelder je Geraet -
// braucht nur configData, das liegt schon vollstaendig im Frontend vor). Ein Klick auf eine Zeile
// mit sectionKey scrollt zur betroffenen Geraetekachel (siehe scrollToIntegrationSection).
// Scrollt zur Geraetekachel eines Abschnitts (siehe INTEGRATION_SECTIONS) und klappt sie bei Bedarf
// auf - gemeinsam genutzt von den Konfigurations-Warnungen oben und der "zu den Einstellungen"-Zeile
// an fehlgeschlagenen Aktionen (siehe renderSystemHealth). Wechselt dafuer selbst auf den
// Konfigurations-Tab, falls man gerade woanders ist (z.B. vom Dashboard-Problem-Banner aus).
// fieldId (optional): DOM-Id des konkret betroffenen Sensor-/Steuerungsfelds (siehe
// resolveActionControlFieldId) - die Kachel scrollt weiterhin wie bisher an den oberen Bildschirmrand,
// aber liegt das Feld bei einer langen Kachel danach immer noch ausserhalb des Viewports, wird
// zusaetzlich (nur so weit wie noetig) bis zu genau diesem Feld nachgescrollt.
function scrollToIntegrationSection(sectionKey, fieldId) {
    const konfigButton = document.querySelector('.tabButton[data-tab="konfiguration"]');
    const cameFromOtherTab = !!konfigButton && !konfigButton.classList.contains('active');
    if (cameFromOtherTab) konfigButton.click();
    const sectionDiv = document.querySelector(`.integrationSection[data-section-key="${sectionKey}"]`);
    if (!sectionDiv) {
        if (cameFromOtherTab) window.scrollTo({top: 0, behavior: 'instant'});
        return;
    }
    const bodyDiv = document.getElementById('section_body_' + sectionKey);
    if (bodyDiv && bodyDiv.style.display === 'none') {
        const toggleButton = sectionDiv.querySelector('.sectionToggleButton');
        if (toggleButton) toggleButton.click();
    }
    if (cameFromOtherTab) {
        // Kommt man z.B. aus einer Dashboard-Fehlermeldung, soll die Konfigurationsseite GANZ OBEN beginnen - dort
        // steht die Fehlerkarte mit der Meldung samt "zu den Einstellungen"-Link. Die alte Scrollposition der
        // Konfigurationsseite (bzw. ein Sprung zur Kachel) wuerde sie aus dem Bild schieben.
        window.scrollTo({top: 0, behavior: 'instant'});
        return;
    }
    requestAnimationFrame(() => {
        sectionDiv.scrollIntoView({behavior: 'smooth', block: 'start'});
        if (fieldId) {
            // Wartet kurz, bis der obige Smooth-Scroll (in etwa) abgeschlossen ist, bevor das
            // konkrete Feld nachgescrollt wird - 'center' bringt es mittig ins Bild (Nutzer-Vorgabe),
            // statt (wie zuvor 'nearest') nur gerade so weit wie noetig an den Rand.
            setTimeout(() => {
                const fieldElement = document.getElementById(fieldId);
                if (fieldElement) fieldElement.scrollIntoView({behavior: 'smooth', block: 'center'});
            }, 400);
        }
    });
}

// Ein <li> fuer die Problemliste in renderSystemHealth - Text plus optionaler "zu den
// Einstellungen"-Link, wenn ein sectionKey bekannt ist (gemeinsam fuer System-Health-Probleme und
// Konfigurations-Warnungen genutzt, die den Link auf unterschiedlichen Wegen ermitteln).
// Fuer "sensor_unavailable:<entity_id>"/"sensor_stale:<entity_id>"-Probleme: Link in die HA-Oberflaeche
// zur Integration, zu der der Sensor gehoert (aus den ohnehin geladenen integrationsData) - dort sieht
// der Nutzer, ob die Integration selbst einen Fehler hat, und kommt ueber die Entitaetenliste an die
// Sensor-Einstellungen. Gehoert der Sensor zu keiner bekannten Integration (z.B. YAML-/Template-Sensor
// ohne Config-Entry), die Entitaetenliste gefiltert auf den Sensor. null fuer alle anderen Problem-IDs.
function sensorProblemHaLink(problemId) {
    const prefix = ['sensor_unavailable:', 'sensor_stale:'].find(p => (problemId || '').startsWith(p));
    if (!prefix) return null;
    const entityId = problemId.slice(prefix.length);
    const entryId = Object.keys(integrationsData.entityMap || {})
        .find(id => (integrationsData.entityMap[id] || []).includes(entityId));
    const integration = entryId && integrationsData.integrations.find(i => i.id === entryId);
    if (integration && integration.domain) {
        return {
            href: `/config/integrations/integration/${encodeURIComponent(integration.domain)}`,
            label: 'Integration in Home Assistant öffnen',
        };
    }
    return {
        href: `/config/entities?search=${encodeURIComponent(entityId)}`,
        label: 'Sensor in Home Assistant öffnen',
    };
}

function buildProblemListItem(message, sectionKey, fieldId, haLink) {
    const item = document.createElement('li');
    item.appendChild(document.createTextNode(message));
    if (haLink) {
        const link = document.createElement('a');
        link.href = haLink.href;
        link.target = '_blank';
        link.rel = 'noopener';
        link.className = 'systemHealthProblemLink';
        link.textContent = haLink.label;
        item.appendChild(document.createTextNode(' '));
        item.appendChild(link);
    }
    if (sectionKey) {
        const link = document.createElement('a');
        link.href = '#';
        link.className = 'systemHealthProblemLink';
        link.textContent = 'zu den Einstellungen';
        link.addEventListener('click', (event) => {
            event.preventDefault();
            scrollToIntegrationSection(sectionKey, fieldId);
        });
        item.appendChild(document.createTextNode(' '));
        item.appendChild(link);
    }
    return item;
}

// Legt/entfernt den roten Rahmen (siehe .configFieldError in index.html) um genau die Sensor-/
// Steuerungsfelder, die gerade eine Fehlermeldung (fehlgeschlagene Aktion ODER fehlendes
// Pflichtfeld) ausloesen - fieldIds ist eine flache Liste aller betroffenen DOM-Ids (siehe
// actionFailedFieldId/computeMissingRequiredFieldsWarnings). Entfernt zuerst IMMER alle bisherigen
// Markierungen, damit ein inzwischen behobenes Feld seinen roten Rahmen auch wieder verliert.
// fieldHints (optional): {fieldId: Text} - zeigt den Text zusaetzlich direkt unter dem Feld (rot), nicht
// nur in der Fehlerkarte oben (siehe 'fieldHint' der Konfigurations-Warnungen). Auch diese Hinweise werden
// bei jedem Aufruf zuerst entfernt.
function applyConfigFieldErrorHighlights(fieldIds, fieldHints = {}) {
    for (const el of document.querySelectorAll('.configFieldError')) {
        el.classList.remove('configFieldError');
    }
    for (const el of document.querySelectorAll('.configFieldErrorRow')) {
        el.remove();
    }
    for (const el of document.querySelectorAll('.configFieldErrorText')) {
        el.remove();
    }
    for (const fieldId of fieldIds) {
        const el = document.getElementById(fieldId);
        if (el) el.classList.add('configFieldError');
    }
    for (const [fieldId, text] of Object.entries(fieldHints)) {
        const el = document.getElementById(fieldId);
        if (!el) continue;
        const hint = document.createElement('div');
        hint.className = 'configFieldErrorText';
        hint.textContent = text;
        const cell = el.closest('td');
        const row = cell && cell.parentElement;
        if (row && row.tagName === 'TR') {
            // Eigene Zeile direkt unter dem Feld: wuerde der Text in der Wert-Zelle stehen, waere die Zeile hoeher und die
            // Beschriftung links (vertikal zentriert) rutschte zwischen Eingabefeld und Fehlertext.
            const hintRow = document.createElement('tr');
            hintRow.className = 'configFieldErrorRow';
            for (let i = 0; i < cell.cellIndex; i++) hintRow.appendChild(document.createElement('td'));
            const hintCell = document.createElement('td');
            hintCell.colSpan = Math.max(1, row.cells.length - cell.cellIndex);
            hintCell.appendChild(hint);
            hintRow.appendChild(hintCell);
            row.parentNode.insertBefore(hintRow, row.nextSibling);
        } else {
            (cell || el.parentNode).appendChild(hint);
        }
    }
}

// Nutzer-sichtbare Fehler-/Statuskarte ganz oben auf der Konfigurationsseite: entweder
// "Alle Systeme laufen" (dezent gruen) oder eine einzige durchnummerierte Liste. Fasst ZWEI Quellen
// unter EINER Ueberschrift/Zaehlung zusammen - Laufzeit-Probleme (/system-health,
// problem_registry.py serverseitig; eine Problem-ID wird vom jeweiligen Code-Pfad selbst wieder
// freigegeben, sobald er wieder erfolgreich laeuft) UND Konfigurations-Warnungen (/config/warnings
// plus computeMissingRequiredFieldsWarnings). Vorher hatten diese zwei Quellen getrennte Blocks
// (renderSystemHealth/renderConfigWarnings), wobei nur der System-Health-Block eine Ueberschrift mit
// Anzahl hatte - die Zahl dort passte dadurch nicht zur Gesamtsumme im Dashboard-Problem-Banner
// (siehe renderDashboardProblemBanner, das von Anfang an beide Quellen zusammenzaehlt).
// "Optimierung anstoßen" darf im Demomodus (kein echter shyft-power-Account, siehe is_demo_mode in
// app.py) nicht aufgerufen werden koennen - das Addon wuerde den Aufruf ohnehin nur mit
// {"status": "skipped"} kommentarlos verwerfen (siehe trigger() in index.html), ohne deaktivierten
// Button wirkte das aber wie ein hilfloser Klick ins Leere. isFullyDemoMode() (rein aus der
// Geraete-Konfiguration abgeleitet) ist dafuer NICHT das richtige Signal: der eigentliche
// Account-Status kommt vom Server (/account-status), unabhaengig davon welche Geraete gerade
// konfiguriert sind (z.B. wenn der Zugangsschluessel aus irgendeinem Grund verloren ging, obwohl
// laengst echte Geraete hinterlegt sind).
const NEXT_STEP_FIRST_TEST_TEXT = 'Richte die folgenden Geräte ein. Anschließend berechnet shyft automatisch den ersten Gerätefahrplan.';

// true, wenn noch kein echtes Konto existiert (Demomodus laut Server), schon ein echtes Geraet eingerichtet ist und
// der naechste Schritt damit der erste Steuerungstest ist. warnings: die aktuellen Konfigurationswarnungen.
async function isAwaitingFirstControlTest(warnings) {
    if (isFullyDemoMode()) return false;
    if (!(warnings || []).some(w => String(w.key || '').startsWith('action_test_failed:'))) return false;
    try {
        const status = await getJson(insideHomeAssistant + '/account-status');
        return !!status.isDemo;
    } catch (err) {
        console.log(err);
        return false;
    }
}

// Eingerichtete, aber (noch) nicht erfolgreich getestete Aktionstypen - die Warnungen
// "action_test_failed:<ready_key>" von /config/warnings (siehe _action_not_ready_warnings in app.py).
// Solange es welche gibt, fuehrt das Addon diese Aktionen nicht aus; "Optimierung anstoßen" bleibt gesperrt.
async function fetchUntestedActionWarnings() {
    try {
        const result = await getJson(insideHomeAssistant + '/config/warnings');
        return (result.warnings || []).filter(w => String(w.key || '').startsWith('action_test_failed:'));
    } catch (err) {
        console.log(err);
        return [];
    }
}

// Sperrt "Optimierung anstoßen" im Demomodus UND solange eine eingerichtete Aktion ungetestet ist; je
// ungetesteter Aktion steht ueber dem Button ein Hinweis mit Link zur Geraetekachel (testen oder Geraet entfernen).
async function applyTriggerButtonDemoState() {
    const button = document.getElementById('triggerOptimizationButton');
    const hint = document.getElementById('triggerOptimizationHint');
    const blockers = document.getElementById('triggerBlockers');
    if (!button || !hint) return;
    let isDemo = false;
    let hasOptimization = true;
    try {
        const status = await getJson(insideHomeAssistant + '/account-status');
        isDemo = !!status.isDemo;
        hasOptimization = !!status.hasOptimization;
    } catch (err) {
        console.log(err);
        return;
    }
    const untested = await fetchUntestedActionWarnings();
    button.disabled = isDemo || untested.length > 0;
    // Solange noch etwas offen ist und die erste Optimierung nicht angekommen ist, schwebt Button + Hinweis am unteren Rand (siehe .triggerDock).
    const dock = document.getElementById('triggerDock');
    if (dock) dock.classList.toggle('is-floating', !hasOptimization && button.disabled);
    // Im Demomodus mit ungetesteter Aktion erklaert die Liste unten den naechsten Schritt besser als der Standardtext
    hint.hidden = !isDemo || untested.length > 0;
    if (!blockers) return;
    blockers.innerHTML = '';
    blockers.hidden = untested.length === 0;
    if (untested.length === 0) return;
    const intro = document.createElement('div');
    intro.textContent = 'Die Optimierung kann erst angestoßen werden, wenn alle eingerichteten Steuerungen getestet sind:';
    blockers.appendChild(intro);
    const list = document.createElement('ul');
    for (const warning of untested) {
        list.appendChild(buildProblemListItem(
            `„${warning.label || warning.key}“ wurde noch nicht erfolgreich getestet – bitte testen oder das Gerät entfernen.`,
            warning.sectionKey, null));
    }
    blockers.appendChild(list);
}

// Schraeger Eck-Sticker "Add-on: TESTUMGEBUNG" / "vX.Y.Z.N" / "Bubble: TEST|LIVE" - erscheint
// AUSSCHLIESSLICH auf einem vom "test"-Branch gebauten Add-on (accountStatus.isTestBuild, siehe
// /account-status), niemals auf einem main-/PROD-Build. Die Versionszeile hilft beim Abgleich "laeuft
// hier schon die erwartete Version" (Supervisor-Update kann verzoegert sein). Die letzte Zeile ist
// unabhaengig davon, ob der hinterlegte shyft_access_key ein test_-Praefix traegt
// (accountStatus.isTestEnvironment) - warnt insbesondere vor der gefaehrlichen Kombination
// "Test-Branch-Add-on faelschlich mit einem echten/LIVE-Schluessel".
async function renderEnvironmentBadge() {
    try {
        const status = await getJson(insideHomeAssistant + '/account-status');
        if (!status.isTestBuild) return;
        if (document.getElementById('environmentBadge')) return;
        const badge = document.createElement('div');
        badge.id = 'environmentBadge';
        badge.className = 'environmentBadge';
        const line1 = document.createElement('span');
        line1.textContent = 'Add-on: TESTUMGEBUNG';
        const line2 = document.createElement('span');
        line2.textContent = 'v' + (status.version || '?');
        const line3 = document.createElement('span');
        line3.textContent = 'Bubble: ' + (status.isTestEnvironment ? 'TEST' : 'LIVE');
        badge.appendChild(line1);
        badge.appendChild(line2);
        badge.appendChild(line3);
        document.body.appendChild(badge);
    } catch (err) {
        console.log(err);
    }
}

// Analyse-Tab (siehe accountStatus.isTestEnvironment in app.py/account-status) - nur sichtbar mit
// einem test_-praefixierten shyft_access_key, eine bewusst einfache/nicht-live Testmoeglichkeit vor
// dem allgemeinen Rollout. Die Datenerfassung selbst (energy_archive) laeuft unabhaengig davon fuer
// alle Nutzer.
async function applyAnalyseTabVisibility() {
    const button = document.getElementById('analyseTabButton');
    if (!button) return;
    try {
        const status = await getJson(insideHomeAssistant + '/account-status');
        button.hidden = !status.isTestEnvironment;
    } catch (err) {
        console.log(err);
    }
}

// Verlassen des Demomodus ohne Neuladen: Das Konto legt der Server im Hintergrund an, sobald ein
// steuerbares echtes Geraet erfolgreich getestet wurde (siehe maybe_create_real_account in app.py).
// Solange der Server isDemo meldet, fragt die Seite alle ACCOUNT_STATUS_POLL_MS nach; springt der
// Status auf "echtes Konto", werden alle vom Demomodus abhaengigen Teile sofort neu aufgebaut.
const ACCOUNT_STATUS_POLL_MS = 3000;
let accountStatusPollTimer = null;

async function watchForAccountCreation() {
    if (accountStatusPollTimer) return;
    let status;
    try {
        status = await getJson(insideHomeAssistant + '/account-status');
    } catch (err) {
        console.log(err);
        return;
    }
    if (!status.isDemo) return;
    accountStatusPollTimer = setInterval(async () => {
        if (document.visibilityState !== 'visible') return;
        try {
            const current = await getJson(insideHomeAssistant + '/account-status');
            if (current.isDemo) return;
            clearInterval(accountStatusPollTimer);
            accountStatusPollTimer = null;
            onDemoModeLeft();
        } catch (err) {
            console.log(err);
        }
    }, ACCOUNT_STATUS_POLL_MS);
}

function onDemoModeLeft() {
    renderSystemHealth();
    renderDashboardProblemBanner();
    applyAnalyseTabVisibility();
    refreshActiveTabNow();
    const statusElement = document.getElementById('saveStatus');
    if (statusElement) {
        statusElement.classList.remove('status-error');
        statusElement.classList.add('status-saved');
        statusElement.textContent = 'shyft-power-Konto angelegt – Demomodus beendet';
        clearTimeout(saveStatusTimeout);
        saveStatusTimeout = setTimeout(() => {
            statusElement.textContent = '';
            statusElement.classList.remove('status-saved');
        }, 6000);
    }
}

// Hilfe-Assistent (KI-Chat, siehe assistant.js), auf allen Seiten.
// uiHelp gibt der KI die Feldbeschreibungen der Oberflaeche mit (Tooltips), damit sie die Begriffe kennt.
function buildAssistantUiHelp() {
    const lines = [];
    for (const source of [helpinformation, actorHelpInformation]) {
        for (const info of Object.values(source)) {
            if (info && info.label) lines.push(`${info.label}: ${String(info.description || '').trim()}`);
        }
    }
    return lines.join('\n');
}

function applyAssistantWidget() {
    initAssistantWidget({getJson, baseUri: insideHomeAssistant, buildUiHelp: buildAssistantUiHelp});
}

// "Neue Version verfuegbar"-Hinweis ganz oben auf dem Dashboard - nur wenn ein Update bereitsteht und
// Auto-Update AUS ist (entscheidet /addon-update-status, auch im Demo-Modus). Pro Version wegklickbar (merkt
// sich der Browser); bei der naechsten neueren Version erscheint er wieder.
const UPDATE_BANNER_DISMISSED_KEY = 'shyftUpdateBannerDismissedVersion';
const UPDATE_BANNER_REFRESH_INTERVAL_MS = 3600 * 1000;

async function renderUpdateBanner() {
    const banner = document.getElementById('dashboardUpdateBanner');
    if (!banner) return;
    let status;
    try {
        status = await getJson(insideHomeAssistant + '/addon-update-status');
    } catch (err) {
        console.log(err);
        banner.hidden = true;
        return;
    }
    let dismissedVersion = null;
    try { dismissedVersion = localStorage.getItem(UPDATE_BANNER_DISMISSED_KEY); } catch (err) { /* Browser-Speicher nicht verfuegbar */ }
    if (!status.show || !status.latest || dismissedVersion === status.latest) {
        banner.hidden = true;
        return;
    }
    banner.innerHTML = '';
    const text = document.createElement('span');
    text.className = 'dashboardUpdateBannerText';
    text.appendChild(document.createTextNode(`Es gibt eine neue Version von shyft-power (${status.latest}, installiert: ${status.installed || '?'}). `));
    if (status.slug) {
        const link = document.createElement('a');
        // Seit HA 2026.2 heissen Add-ons "Apps"; die Detailseite liegt unter /config/app/<slug>/info (/hassio/addon/... gibt es nicht mehr).
        link.href = `/config/app/${status.slug}/info`;
        link.target = '_blank';
        link.rel = 'noopener';
        link.textContent = 'Jetzt aktualisieren';
        text.appendChild(link);
    }
    banner.appendChild(text);
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'dashboardUpdateBannerClose';
    close.textContent = '×';
    close.setAttribute('aria-label', 'Hinweis schließen');
    close.addEventListener('click', () => {
        try { localStorage.setItem(UPDATE_BANNER_DISMISSED_KEY, status.latest); } catch (err) { /* egal */ }
        banner.hidden = true;
    });
    banner.appendChild(close);
    banner.hidden = false;
}

// Zaehler gegen ueberlappende Aufrufe: renderSystemHealth wird von vielen Stellen angestossen und wartet
// mehrfach auf Requests. Ohne Zaehler leeren zwei parallele Aufrufe die Karte und haengen danach beide ihren
// Inhalt an - der Block erschien doppelt.
let renderSystemHealthSeq = 0;

async function renderSystemHealth() {
    applyTriggerButtonDemoState();
    const container = document.getElementById('systemHealthCard');
    if (!container) return;
    const seq = ++renderSystemHealthSeq;
    let health;
    try {
        health = await getJson(systemHealthUri);
    } catch (err) {
        console.log(err);
        return;
    }
    if (seq !== renderSystemHealthSeq) return;
    const problems = health.ok ? [] : (health.problems || []);
    let warnings = [];
    try {
        const result = await getJson(insideHomeAssistant + '/config/warnings');
        warnings = result.warnings || [];
    } catch (err) {
        console.log(err);
    }
    warnings = warnings.concat(computeMissingRequiredFieldsWarnings());
    if (seq !== renderSystemHealthSeq) return;

    const count = problems.length + warnings.length;
    // Alle weiteren Abfragen VOR dem Leeren der Karte erledigen, damit der Aufbau danach ohne Wartepunkt
    // (synchron) laeuft und sich nicht mit einem anderen Aufruf vermischt.
    let optimizationReceived = true;
    let awaitingFirstTest = false;
    if (count > 0) {
        try {
            optimizationReceived = !!(await getJson(insideHomeAssistant + '/account-status')).hasOptimization;
        } catch (err) {
            console.log(err);
        }
        awaitingFirstTest = await isAwaitingFirstControlTest(warnings);
        if (seq !== renderSystemHealthSeq) return;
    }

    container.innerHTML = '';
    if (count === 0) {
        const demoMode = isFullyDemoMode();
        if (!demoMode) {
            // "Alle Systeme laufen" bringt keinen Mehrwert, wenn es stimmt - Karte bleibt einfach
            // leer (siehe #systemHealthCard:empty in index.html), statt einen eigenen Hinweis dafuer
            // zu zeigen (Nutzer-Feedback).
            container.className = 'systemHealthCard';
            applyConfigFieldErrorHighlights([]);
            renderDeviceNav([], []);
            return;
        }
        container.className = 'systemHealthCard is-demo-mode';
        const icon = document.createElement('span');
        icon.className = 'systemHealthCardIcon';
        icon.textContent = '!';
        container.appendChild(icon);
        const text = document.createElement('span');
        text.textContent = 'Demomodus. Jetzt Geräte einrichten';
        container.appendChild(text);
        applyConfigFieldErrorHighlights([]);
        renderDeviceNav([], []);
        return;
    }
    container.className = 'systemHealthCard has-problems';
    const title = document.createElement('div');
    title.className = 'systemHealthCardTitle';
    // Solange noch keine Optimierung empfangen wurde, ist es Einrichtung statt Problem - werblicher formuliert.
    if (!optimizationReceived) {
        title.textContent = count === 1
            ? 'Noch 1 Schritt, bis dein System eingerichtet ist:'
            : `Noch ${count} Schritte, bis dein System eingerichtet ist:`;
    } else {
        title.textContent = count === 1
            ? 'Ein Problem erfordert deine Aufmerksamkeit:'
            : count + ' Probleme erfordern deine Aufmerksamkeit:';
    }
    container.appendChild(title);
    // Naechster Einrichtungsschritt: Geraet ist eingerichtet, aber noch kein shyft-power-Konto - das legt das Addon
    // automatisch an, sobald die erste Steuerung erfolgreich getestet ist (siehe maybe_create_real_account).
    if (awaitingFirstTest) {
        const nextStep = document.createElement('div');
        nextStep.className = 'systemHealthNextStep';
        nextStep.textContent = NEXT_STEP_FIRST_TEST_TEXT;
        container.appendChild(nextStep);
    }
    const list = document.createElement('ul');
    list.className = 'systemHealthProblemList';
    const errorFieldIds = [];
    for (const problem of problems) {
        const availability = sensorAvailabilityProblemFieldAndSection(problem.id);
        const fieldId = actionFailedFieldId(problem.id) || deviceDeviationProblemFieldId(problem.id) || availability.fieldId;
        // Abweichungen (device_deviation) nur melden, das Sensorfeld nicht rot umranden: an der Sensorauswahl laesst sich nichts aendern.
        if (fieldId && !deviceDeviationKey(problem.id)) errorFieldIds.push(fieldId);
        const sectionKey = actionFailedProblemSectionKey(problem.id) || deviceDeviationProblemSectionKey(problem.id) || availability.sectionKey
            || (problem.id === 'grid_fee_year' ? 'strom' : null);
        list.appendChild(buildProblemListItem(problem.message, sectionKey, fieldId, sensorProblemHaLink(problem.id)));
    }
    for (const warning of warnings) {
        errorFieldIds.push(...(warning.fieldIds || (warning.fieldId ? [warning.fieldId] : [])));
        list.appendChild(buildProblemListItem(warning.message, warning.sectionKey, warning.fieldId));
    }
    container.appendChild(list);
    const fieldHints = {};
    for (const warning of warnings) {
        if (warning.fieldId && warning.fieldHint) fieldHints[warning.fieldId] = warning.fieldHint;
    }
    applyConfigFieldErrorHighlights(errorFieldIds, fieldHints);
    renderDeviceNav(problems, warnings);
}

// Sprungmarken-Leiste ueber den Geraetekacheln (siehe INTEGRATION_SECTIONS) - haelt beim Scrollen
// durch die lange Konfigurationsseite sticky unter der Kopfzeile (siehe .deviceNav in index.html).
// Ein Klick scrollt/klappt wie der bestehende "zu den Einstellungen"-Link zur jeweiligen Kachel
// (siehe scrollToIntegrationSection). Status-Icon je Geraet: kein Icon, solange kein Geraet gewaehlt
// ist (nichts zu pruefen); rotes "!", wenn entweder ein Pflichtfeld fehlt ODER eine fehlgeschlagene
// Aktion dieser Kachel gerade aktiv gemeldet ist; sonst gruener Haken. Nutzt dieselben problems/
// warnings, die renderSystemHealth ohnehin schon geladen hat - kein zusaetzlicher Request.
// Baut einen einzelnen Chip fuer renderDeviceNav - iconState ist 'unconfigured' (kein Icon,
// gedaempfte Farbe), 'error' (rotes "!") oder 'ok' (gruener Haken).
function buildDeviceNavChip(label, sectionKey, iconState) {
    const chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'deviceNavChip';

    const icon = document.createElement('span');
    icon.className = 'deviceNavChipIcon';
    if (iconState === 'unconfigured') {
        chip.classList.add('deviceNavChip--unconfigured');
    } else if (iconState === 'error') {
        icon.textContent = '!';
        icon.classList.add('status-error');
    } else if (iconState === 'demo') {
        // Demo-Geraet: gilt nicht als eingerichtet (Nutzer-Vorgabe) - rotes "✕" statt Haken.
        icon.textContent = '✕';
        icon.classList.add('status-error');
    } else {
        icon.textContent = '✓';
        icon.classList.add('status-ok');
    }
    chip.appendChild(icon);
    chip.appendChild(document.createTextNode(label));
    chip.addEventListener('click', () => scrollToIntegrationSection(sectionKey));
    return chip;
}

function renderDeviceNav(problems, warnings) {
    const container = document.getElementById('deviceNav');
    if (!container) return;
    container.innerHTML = '';

    const failedSectionKeys = new Set(problems.map(p => actionFailedProblemSectionKey(p.id)).filter(Boolean));
    const warningSectionKeys = new Set(warnings.map(w => w.sectionKey).filter(Boolean));

    // "Strom" ist die site-weite Kachel oberhalb der Geraetekacheln (siehe renderGeneralConfigSection) -
    // gruener Haken, sobald Tarif + Einspeiseverguetung ausgefuellt sind, sonst nur als Sprungmarke.
    container.appendChild(buildDeviceNavChip('Strom', 'strom', isElectricityConfigComplete() ? 'ok' : 'unconfigured'));

    for (const section of INTEGRATION_SECTIONS) {
        const currentIds = currentIntegrationSelections[section.key] || [];
        const iconState = (currentIds.length === 0 || isSectionDisabled(section.key, currentIds)) ? 'unconfigured'
            : isDemoSelection(currentIds) ? 'demo'
            : (failedSectionKeys.has(section.key) || warningSectionKeys.has(section.key)) ? 'error' : 'ok';
        container.appendChild(buildDeviceNavChip(section.label, section.key, iconState));
    }

    // "Benachrichtigungen" ist keine Geraetekachel (kein Eintrag in INTEGRATION_SECTIONS, kein
    // Konfigurations-Vollstaendigkeits-/Fehler-Konzept dafuer) - deshalb ohne Status-Icon, nur als
    // zusaetzliche Sprungmarke.
    container.appendChild(buildDeviceNavChip('Benachrichtigungen', 'benachrichtigungen', 'unconfigured'));
}

// Ordnet ein "action_failed:<slug>"-Problem (siehe _action_problem_id/_note_action_outcome in
// app.py) der Geraetekachel zu, zu der die fehlgeschlagene Aktion inhaltlich gehoert - fuer den
// "zu den Einstellungen"-Link an fehlgeschlagenen Aktionen (siehe renderSystemHealth). <slug> ist
// derselbe deterministische Slug wie serverseitig (Kleinbuchstaben, alles ausser a-z/0-9 zu "_"),
// hier als feste Tabelle statt neu berechnet, da es nur die derzeit sieben moeglichen Aktionsnamen
// betrifft.
const ACTION_FAILED_SLUG_TO_SECTION = {
    'auto_laden': 'wallbox',
    'warmwasser': 'waermepumpe',
    'batterie_netzladen': 'batterie',
    'batterie_entladen_verschieben': 'batterie',
    'batterie_laden_verschieben_pv_berschuss': 'batterie',
    'heizung_soll_temperatur': 'waermepumpe',
    'verbraucher_an': 'sonstiger_verbraucher',
    'pv_einspeisung_begrenzen': 'wechselrichter',
    'verbrauch_begrenzen_14a': 'wechselrichter',
};

function actionFailedProblemSectionKey(problemId) {
    if (!problemId || !problemId.startsWith('action_failed:')) return null;
    const slug = problemId.slice('action_failed:'.length);
    return (slug === 'warmwasser' ? hotWaterSectionKey() : ACTION_FAILED_SLUG_TO_SECTION[slug]) || null;
}

// Wie ACTION_FAILED_SLUG_TO_SECTION oben, aber auf den internen Aktions-Schluessel (nicht die
// Geraetekachel) - Grundlage fuer resolveActionControlFieldId/actionFailedFieldId, damit der
// "zu den Einstellungen"-Link nicht nur zur Kachel, sondern zum tatsaechlich betroffenen Feld
// scrollt und es rot umrandet.
const ACTION_FAILED_SLUG_TO_ACTION_KEY = {
    'auto_laden': 'car_charge_start',
    'warmwasser': 'hot_water',
    'batterie_netzladen': 'battery_grid_charge',
    'batterie_entladen_verschieben': 'battery_discharge_shift',
    'batterie_laden_verschieben_pv_berschuss': 'battery_charge_shift_pv_surplus',
    'heizung_soll_temperatur': 'heating_target_temp',
    'verbraucher_an': 'consumer_on',
    'pv_einspeisung_begrenzen': 'pv_feed_in_limit',
    'verbrauch_begrenzen_14a': 'consumption_limit_14a',
};

// Ermittelt die DOM-Id des konkreten Eingabefelds fuer einen Aktions-/Steuerungs-Schluessel (nicht
// zu verwechseln mit section.sensors weiter oben, die immer direkt <key>+VALUE_POSTFIX sind) - je
// nach hinterlegter Variante (direkte Entitaet vs. HA-Automation) ein anderes Feld. null, wenn es
// (wie bei "Auto laden" mit dreistufiger Steuerung, mehrere Teilfelder statt einem) kein einzelnes
// Zielfeld gibt. Gemeinsam genutzt von computeMissingRequiredFieldsWarnings (fehlende Pflichtfelder)
// und actionFailedFieldId (fehlgeschlagene Aktion).
function resolveActionControlFieldId(actionKey) {
    if (BATTERY_DIRECT_ACTION_KEYS.has(actionKey)) {
        const variant = (configData['controlVariant'] || {})[actionKey] || 'direct';
        return variant === 'ha_automation'
            ? actionKey + '_ha_automation_entity'
            : BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS[actionKey] + VALUE_POSTFIX;
    }
    const control = AUTO_MANAGED_CONTROLS.find(c => c.actionKeys.includes(actionKey));
    if (control) {
        const variant = control.automationOnly ? 'ha_automation'
            : control.hasAutomationVariant ? ((configData['controlVariant'] || {})[control.key] || 'direct')
            : 'direct';
        if (variant === 'ha_automation') {
            if (control.type === 'number') return control.key + '_ha_automation_entity';
            if (actionKey === 'consumer_on') return 'consumer_on_ha_automation_entity';
            if (actionKey === 'consumer_off') return 'consumer_off_ha_automation_entity';
        }
        return control.sensorField ? control.sensorField + VALUE_POSTFIX : null;
    }
    if (CAR_CHARGE_ACTION_KEYS.has(actionKey)) {
        const recipe = configData['carChargeRecipe'] || {};
        return recipe.type === 'ha_automation' ? 'car_charge_ha_automation_entity' : null;
    }
    if (HOT_WATER_ACTION_KEYS.has(actionKey)) {
        if (isHeatingRodActive()) return HEATING_ROD_SWITCH_KEY + VALUE_POSTFIX;
        const recipe = configData['hotWaterRecipe'] || {};
        return recipe.type === 'ha_automation' ? 'hot_water_ha_automation_entity' : null;
    }
    return actionKey + ACTOR_VALUE_POSTFIX;
}

function actionFailedFieldId(problemId) {
    if (!problemId || !problemId.startsWith('action_failed:')) return null;
    const actionKey = ACTION_FAILED_SLUG_TO_ACTION_KEY[problemId.slice('action_failed:'.length)];
    return actionKey ? resolveActionControlFieldId(actionKey) : null;
}

// Ordnet ein "device_deviation:<key>"-Problem (siehe check_device_status_deviation in app.py) dem
// betroffenen sensorMappings-Feld bzw. dessen Geraetekachel zu - fuer den "zu den Einstellungen"-
// Link (Nutzer-Vorgabe: fuer ALLE Fehlermeldungen, die einen Sensor benennen, nicht nur
// fehlgeschlagene Aktionen/fehlende Pflichtfelder). <key> ist derselbe feste Schluessel wie
// serverseitig (siehe die _check_numeric_deviation/_check_raw_state_deviation-Aufrufe dort).
const DEVICE_DEVIATION_KEY_TO_SENSOR_FIELD = {
    battery_charge_limit: 'battery_charge_limit_current',
    battery_charge_limit_pv_surplus: 'battery_charge_limit_current_pv_surplus',
    battery_discharge_limit: 'battery_discharge_limit_current',
    battery_mode: 'battery_storage_command_mode',
    sonstiger_verbraucher: 'sonstiger_verbraucher_switch_entities',
    heizung_soll_temp: 'heatpump_heating_target_temp_normal',
    warmwasser_soll_temp: 'heatpump_dhw_target_temp',
    auto_laden: 'wallbox_current_charging_power',
};
const DEVICE_DEVIATION_KEY_TO_SECTION = {
    battery_charge_limit: 'batterie',
    battery_charge_limit_pv_surplus: 'batterie',
    battery_discharge_limit: 'batterie',
    battery_mode: 'batterie',
    sonstiger_verbraucher: 'sonstiger_verbraucher',
    heizung_soll_temp: 'waermepumpe',
    warmwasser_soll_temp: 'waermepumpe',
    auto_laden: 'wallbox',
};

function deviceDeviationKey(problemId) {
    return (problemId || '').startsWith('device_deviation:') ? problemId.slice('device_deviation:'.length) : null;
}

function deviceDeviationProblemSectionKey(problemId) {
    const key = deviceDeviationKey(problemId);
    return key ? (DEVICE_DEVIATION_KEY_TO_SECTION[key] || null) : null;
}

function deviceDeviationProblemFieldId(problemId) {
    const key = deviceDeviationKey(problemId);
    const sensorField = key ? DEVICE_DEVIATION_KEY_TO_SENSOR_FIELD[key] : null;
    return sensorField ? sensorField + VALUE_POSTFIX : null;
}

// Welche sensorMappings-Feld gerade diese Entitaet haelt (Einzel- oder Mehrfachfeld) - Basis fuer den
// "zu den Einstellungen"-Link bei "sensor_unavailable:<entity_id>"/"sensor_stale:<entity_id>"-
// Problemen (Nutzer-Vorgabe, wie bei device_deviation oben), die sonst nur extern auf die
// Home-Assistant-Integration/Entitaetenliste verlinken (siehe sensorProblemHaLink).
function sensorFieldForEntityId(entityId) {
    const sensorMappings = configData['sensorMappings'] || {};
    for (const [field, value] of Object.entries(sensorMappings)) {
        if (Array.isArray(value) ? value.includes(entityId) : value === entityId) return field;
    }
    return null;
}

function sensorFieldSectionKey(sensorField) {
    // Die Warmwasser-Sensoren gehoeren zu Waermepumpe UND Heizstab - die gerade aktive Kachel gewinnt.
    const section = INTEGRATION_SECTIONS.find(s => s.sensors.includes(sensorField) && !isSectionDisabled(s.key, currentIntegrationSelections[s.key] || []))
        || INTEGRATION_SECTIONS.find(s => s.sensors.includes(sensorField));
    return section ? section.key : null;
}

function sensorAvailabilityProblemFieldAndSection(problemId) {
    const prefix = ['sensor_unavailable:', 'sensor_stale:'].find(p => (problemId || '').startsWith(p));
    if (!prefix) return {fieldId: null, sectionKey: null};
    const field = sensorFieldForEntityId(problemId.slice(prefix.length));
    return field ? {fieldId: field + VALUE_POSTFIX, sectionKey: sensorFieldSectionKey(field)} : {fieldId: null, sectionKey: null};
}

// Kurzer, klickbarer Hinweis ganz oben auf dem Dashboard, sobald es auf der Konfigurationsseite
// etwas zu beheben gibt - fasst dieselben zwei Quellen zusammen, die dort in EINER Liste angezeigt
// werden (siehe renderSystemHealth): Laufzeit-Probleme (/system-health) UND
// Konfigurations-Warnungen (/config/warnings). Ein Klick wechselt direkt auf den
// Konfigurations-Tab (simuliert denselben Tab-Button-Klick wie der Nutzer selbst, statt die
// Tab-Wechsel-Logik hier zu duplizieren).
async function renderDashboardProblemBanner() {
    const banner = document.getElementById('dashboardProblemBanner');
    if (!banner) return;
    // Ein einziger String traegt die Entscheidung "ueberhaupt anzeigen?" - baut sich der Banner
    // je (Demomodus vs. Probleme) unten trotzdem auf einen leeren Text zusammen (z.B. ein
    // unerwarteter Zwischenzustand), bleibt er verlaesslich versteckt statt als leerer Floater
    // sichtbar zu werden.
    let bannerText = '';
    // Sonderfall, unabhaengig von isFullyDemoMode() (das ist rein aus der Geraete-Konfiguration
    // abgeleitet): echte Geraete sind konfiguriert, aber der Server hat (noch/nicht mehr) einen
    // gueltigen shyft-power-Account (/account-status) - andere Ursache, anderer Hinweistext als der
    // normale "richte deine Geraete ein"-Demomodus-Hinweis unten (siehe Nutzer-Feedback: das war
    // vorher gar nicht sichtbar, obwohl update_site_addon in diesem Zustand nie etwas sendet).
    let accountIsDemo = false;
    try {
        const accountStatus = await getJson(insideHomeAssistant + '/account-status');
        accountIsDemo = !!accountStatus.isDemo;
    } catch (err) {
        console.log(err);
    }
    // Anzahl offener Einrichtungsschritte / Probleme - dieselbe Zaehlung wie in renderSystemHealth (Laufzeit-Probleme,
    // Konfigurationswarnungen, fehlende Pflichtfelder), damit Karte und Banner dieselbe Zahl nennen.
    const countOpenItems = async () => {
        let n = 0;
        try {
            const health = await getJson(systemHealthUri);
            if (!health.ok) {
                n += health.problemCount || (health.problems || []).length;
            }
        } catch (err) {
            console.log(err);
        }
        try {
            const warningsResult = await getJson(insideHomeAssistant + '/config/warnings');
            n += (warningsResult.warnings || []).length;
        } catch (err) {
            console.log(err);
        }
        return n + computeMissingRequiredFieldsWarnings().length;
    };
    if (accountIsDemo && !isFullyDemoMode() && (await fetchUntestedActionWarnings()).length > 0) {
        // Noch kein Konto im Bubble-Backend, weil noch keine Steuerung erfolgreich getestet wurde (siehe
        // maybe_create_real_account): bis dahin laeuft das Addon im Demomodus - Hinweis darauf plus Schrittzaehler.
        const steps = await countOpenItems();
        bannerText = steps === 0
            ? 'Demomodus. Teste die Steuerung deines Geräts, um dein System einzurichten'
            : steps === 1
                ? 'Demomodus. Noch 1 Schritt, bis dein System eingerichtet ist'
                : `Demomodus. Noch ${steps} Schritte, bis dein System eingerichtet ist`;
    } else if (accountIsDemo && !isFullyDemoMode()) {
        bannerText = 'Optimierung nicht möglich. Prüfe deinen shyft_access_key in der Konfiguration des Addons oder wende dich an info@shyft-power.com.';
    } else if (isFullyDemoMode()) {
        bannerText = 'Demomodus. Jetzt Geräte einrichten';
    } else {
        const problemCount = await countOpenItems();
        if (problemCount > 0) {
            // Wie in renderSystemHealth: vor der ersten empfangenen Optimierung ist es Einrichtung statt Problem.
            let optimizationReceived = true;
            try {
                optimizationReceived = !!(await getJson(insideHomeAssistant + '/account-status')).hasOptimization;
            } catch (err) {
                console.log(err);
            }
            if (!optimizationReceived) {
                bannerText = problemCount === 1
                    ? 'Noch 1 Schritt, bis dein System eingerichtet ist'
                    : `Noch ${problemCount} Schritte, bis dein System eingerichtet ist`;
            } else {
                bannerText = problemCount === 1
                    ? '1 Problem erfordert deine Aufmerksamkeit'
                    : `${problemCount} Probleme erfordern deine Aufmerksamkeit`;
            }
        }
    }
    if (!bannerText) {
        banner.hidden = true;
        return;
    }
    banner.innerHTML = '';
    const text = document.createElement('span');
    text.textContent = bannerText;
    banner.appendChild(text);
    const arrow = document.createElement('span');
    arrow.className = 'dashboardProblemBannerArrow';
    arrow.textContent = '→';
    arrow.setAttribute('aria-hidden', 'true');
    banner.appendChild(arrow);
    banner.hidden = false;
    banner.onclick = () => {
        const konfigButton = document.querySelector('.tabButton[data-tab="konfiguration"]');
        if (konfigButton) konfigButton.click();
        // Die Konfigurationsseite beginnt ganz oben, dort steht die Fehlerkarte - sonst bliebe die alte
        // Scrollposition (die Seite teilt sich einen Scrollbereich mit dem Dashboard) und die Meldung laege ausserhalb.
        window.scrollTo({top: 0, behavior: 'instant'});
    };
}

async function autoSave() {
    const statusElement = document.getElementById('saveStatus');
    try {
        if (statusElement) {
            statusElement.classList.remove('status-saved', 'status-error');
            statusElement.textContent = 'Speichere...';
        }
        await saveConfigurationNow();
        reapplyTestGates();
        renderSystemHealth();
        if (statusElement) {
            statusElement.classList.remove('status-error');
            statusElement.classList.add('status-saved');
            statusElement.textContent = 'Gespeichert';
            clearTimeout(saveStatusTimeout);
            saveStatusTimeout = setTimeout(() => {
                statusElement.textContent = '';
                statusElement.classList.remove('status-saved');
            }, 2000);
        }
    } catch (err) {
        console.log(err);
        if (statusElement) {
            statusElement.classList.remove('status-saved');
            statusElement.classList.add('status-error');
            statusElement.textContent = 'Fehler beim Speichern';
        }
    }
}

const loadConfiguration = async (event) => {
    try {
        console.log("loadConfiguration called");
        configData = await getJson(configUri);
        dropForbiddenHotWaterService();
        // /sensorids und /integrations brauchen die Home-Assistant-API. Schlaegt die fehl (z.B.
        // fehlender/ungueltiger Supervisor-Token, gerade fuer den Demomodus ein realistischer Fall),
        // darf die Konfigurationsseite trotzdem laden - configData (aus der lokalen config.json)
        // reicht, um alle Kacheln zu rendern; die Entitaets-Dropdowns bleiben dann eben leer.
        try {
            allSensorIdOptions = await getJson(sensorIdsUri);
        } catch (err) {
            console.log(err);
            allSensorIdOptions = [];
        }
        try {
            integrationsData = await getJson(integrationsUri);
        } catch (err) {
            console.log(err);
            integrationsData = {integrations: [], entityMap: {}};
        }
        try {
            integrationDomainHints = await getJson(integrationDomainHintsUri);
        } catch (err) {
            console.log(err);
            integrationDomainHints = {};
        }
        try {
            notificationTargetOptions = await getJson(notificationTargetsUri);
        } catch (err) {
            console.log(err);
            notificationTargetOptions = [];
        }
        try {
            allServiceOptions = await getJson(servicesUri);
        } catch (err) {
            console.log(err);
            allServiceOptions = [];
        }
        try {
            actionTestStatusMap = await getJson(actionTestStatusUri);
        } catch (err) {
            console.log(err);
            actionTestStatusMap = {};
        }
        try {
            actionTestResultsMap = await getJson(actionTestResultsUri);
        } catch (err) {
            console.log(err);
            actionTestResultsMap = {};
        }

        const allEntityOptionsElement = document.getElementById('allEntityOptions');
        for (const entity of allSensorIdOptions) {
            const option = document.createElement("option");
            option.value = entity.label;
            allEntityOptionsElement.appendChild(option);
        }

        // Vorab laden, damit die Modus-Dropdowns in buildBatterySteuerungSection beim ersten Rendern
        // gleich die volle Optionsliste zeigen, statt zunaechst nur den gespeicherten Wert (siehe
        // buildBatteryModeValueSelect) - renderIntegrationSections ist synchron, ein Await danach
        // haette also zu spaet kommen.
        await loadBatteryModeOptions();

        renderGeneralConfigSection();
        renderIntegrationSections();
        renderNotificationSection();
        renderOpenOnStartSection();
        renderSystemHealth();
        renderDashboardProblemBanner();
    } catch (err) {
        console.log(err);
    }
}

function isAmbiguousState(state) {
    const normalized = (state || '').toLowerCase();
    return normalized === 'unavailable' || normalized === 'unknown' || normalized === '';
}

function matchesDeviceClass(entity, deviceClass) {
    if (entity.device_class === deviceClass) return true;
    // give the benefit of the doubt only when we genuinely have no class info to check - and only for entities
    // that can be a measurement at all (a button/switch in state "unknown" is never a sensor)
    return isAmbiguousState(entity.state) && !entity.device_class && MEASUREMENT_DOMAINS.includes(entity.entity_id.split('.')[0]);
}

// Domains, die einen Messwert/Sollwert liefern koennen - Schalter, Buttons, Szenen usw. nie (auch nicht im Zustand
// "unknown"/"unavailable", wo Einheit und device_class nicht pruefbar sind).
const MEASUREMENT_DOMAINS = ['sensor', 'number', 'input_number', 'climate', 'water_heater'];

// Unlike matchesDeviceClass('power'), this also excludes binary_sensor entities that carry HA's
// (legitimate, but here irrelevant) binary_sensor device_class "power" (on/off "is drawing power",
// not a numeric W/kW reading) - those were showing up in the Wechselrichter sensor dropdowns.
function matchesPowerUnit(entity) {
    if (entity.unit === 'W' || entity.unit === 'kW') return true;
    // give the benefit of the doubt only when we genuinely have no unit info to check - nur fuer Messwert-Domains
    // (ein button.* in Zustand "unknown" wurde sonst als Leistungssensor angeboten)
    return isAmbiguousState(entity.state) && !entity.unit && MEASUREMENT_DOMAINS.includes(entity.entity_id.split('.')[0]);
}

function matchesOnOffState(entity) {
    const state = (entity.state || '').toLowerCase();
    if (state === 'on' || state === 'off') return true;
    return isAmbiguousState(entity.state);
}

// Entitaeten, deren Zustand ein Betriebsmodus statt on/off ist (z.B. climate.* mit "auto"/"heat"/"off",
// select.*, water_heater.*) - fuer "Heizung aktiviert?"/"Waermepumpe an/aus", wo jeder Zustand ausser "off"
// als "an" zaehlt (siehe _read_mapped_bool_on/anything_but_off in app.py und normalize_mode_to_on_off in
// sync_service.py). Reine Zustands-Pruefung wie matchesOnOffState reicht dafuer nicht: "auto" ist weder on noch off.
const MODE_STATE_DOMAINS = ['climate', 'select', 'input_select', 'water_heater'];
function matchesOnOffOrModeState(entity) {
    return matchesOnOffState(entity) || MODE_STATE_DOMAINS.includes(entity.entity_id.split('.')[0]);
}

// Fuer Felder, ueber die das Addon tatsaechlich einen Wert SCHREIBT (z.B. Lade-/Entladeleistung
// begrenzen) statt ihn nur abzulesen - ein reiner Anzeige-Sensor (sensor.*) waere hier nutzlos, auch
// wenn Geraeteklasse/Einheit passen. Die Domaene ist immer aus der entity_id ablesbar (nie vom
// aktuellen Zustand abhaengig) - anders als device_class/unit gibt es hier bewusst KEINE
// "unavailable -> trotzdem erlauben"-Kulanz, ein sensor. bleibt ein sensor., egal in welchem Status.
function matchesWritablePower(entity) {
    const domain = entity.entity_id.split('.')[0];
    if (domain !== 'number' && domain !== 'input_number') return false;
    if (entity.unit === 'W' || entity.unit === 'kW') return true;
    return isAmbiguousState(entity.state) && !entity.unit;
}

// Fuer Solltemperatur-Felder, ueber die das Addon einen Zielwert SCHREIBT (z.B. Warmwasser-
// Solltemperatur) - ein reiner Anzeige-Sensor waere hier nutzlos. climate.-Entitaeten werden
// domaenenweit vertraut (ihre Solltemperatur steckt in einem Attribut, das /sensorids nicht liefert,
// also gibt es dort nichts weiter zu pruefen); number./input_number. brauchen zusaetzlich ein
// Temperatur-Indiz (Geraeteklasse/Einheit). Keine "unavailable"-Kulanz auf die Domaene selbst,
// die ist immer aus der entity_id ablesbar.
function matchesWritableTemperature(entity) {
    const domain = entity.entity_id.split('.')[0];
    if (domain === 'climate') return true;
    if (domain !== 'number' && domain !== 'input_number') return false;
    if (entity.device_class === 'temperature' || entity.unit === '°C') return true;
    return isAmbiguousState(entity.state) && !entity.device_class && !entity.unit;
}

// Gegenstueck fuer reine Anzeige-Temperaturen (z.B. Temperatur Warmwassertank) - schliesst settable
// Domaenen bewusst aus, auch wenn Geraeteklasse/Einheit passen wuerden: ein number./input_number./
// climate.-Wert ist ein SOLLwert oder Steuerelement, keine reine Messung.
function matchesReadonlyTemperature(entity) {
    const domain = entity.entity_id.split('.')[0];
    if (domain === 'number' || domain === 'input_number' || domain === 'climate') return false;
    return matchesDeviceClass(entity, 'temperature');
}

function entityMatchesSensorFilter(entity, filter) {
    if (!filter || filter.type === 'none') return true;
    if (filter.type === 'device_class') return matchesDeviceClass(entity, filter.value);
    if (filter.type === 'state_on_off') return matchesOnOffState(entity);
    if (filter.type === 'state_on_off_or_mode') return matchesOnOffOrModeState(entity);
    if (filter.type === 'writable_power') return matchesWritablePower(entity);
    if (filter.type === 'writable_temperature') return matchesWritableTemperature(entity);
    if (filter.type === 'readonly_temperature') return matchesReadonlyTemperature(entity);
    if (filter.type === 'power_unit') return matchesPowerUnit(entity);
    if (filter.type === 'exclude_units') {
        if (filter.values.includes(entity.unit)) return false;
        if (filter.excludeDomains && filter.excludeDomains.includes(entity.entity_id.split('.')[0])) return false;
        return true;
    }
    if (filter.type === 'domain') return filter.values.includes(entity.entity_id.split('.')[0]);
    return true;
}

// Wie scoreIntegrationForSection, nur eine Ebene tiefer: bewertet eine einzelne Sensor-Entity fuer
// ein sensorMappings-Feld, treibt die "Passende Sensoren"/"Sonstige Sensoren"-Aufteilung im Entity-
// Dropdown (siehe populateSensorDatalist/attachEntityDropdown). Ein Sensor im Status "unavailable"/
// "unknown"/leer landet IMMER in "Sonstige" (Nutzer-Vorgabe) - dafuer reicht score<=0, hier -1, da
// sich aus dem aktuellen Zustand ohnehin nichts Verlaessliches ueber Form/Verlauf ableiten laesst.
// historySignal (optional, siehe /entity-history-signals) verfeinert nur die vier Wechselrichter-
// Leistungsfelder (PV/Last/Netz/Batterie) - fuer alle anderen Felder reicht der Namens-/Attribut-
// Abgleich, dafuer muss nicht extra Historie geladen werden.
function scoreSensorEntityForField(entity, key, historySignal) {
    if (isAmbiguousState(entity.state)) return -1;
    let score = 0;
    const filter = SENSOR_ENTITY_FILTERS[key];
    if (filter) {
        if (filter.type === 'device_class' && entity.device_class === filter.value) score += 4;
        else if (filter.type === 'power_unit' && (entity.unit === 'W' || entity.unit === 'kW')) score += 4;
        else if (filter.type === 'state_on_off' && ['on', 'off'].includes((entity.state || '').toLowerCase())) score += 4;
        else if (filter.type === 'state_on_off_or_mode' && (['on', 'off'].includes((entity.state || '').toLowerCase()) || MODE_STATE_DOMAINS.includes(entity.entity_id.split('.')[0]))) score += 4;
        else if (filter.type === 'writable_power' && (entity.unit === 'W' || entity.unit === 'kW')) score += 4;
        else if (filter.type === 'domain' && filter.values.includes(entity.entity_id.split('.')[0])) score += 4;
        else if (filter.type === 'writable_temperature' && (entity.entity_id.startsWith('climate.') || entity.device_class === 'temperature' || entity.unit === '°C')) score += 4;
        else if (filter.type === 'readonly_temperature' && entity.device_class === 'temperature') score += 4;
    }
    const haystack = (entity.entity_id + ' ' + entity.label).toLowerCase();
    const keywords = SENSOR_MATCH_KEYWORDS[key] || [];
    if (keywords.some(k => haystack.includes(k))) score += 3;

    // Die Heizungs-Solltemperatur wird bei "Direkt steuern" GESCHRIEBEN - nur number./climate.-Entitäten
    // lassen sich beschreiben (siehe build_number_script_config in app.py). Sensoren bleiben wählbar
    // (z. B. wenn eine eigene Automation schreibt), rutschen aber nach "Sonstige Sensoren".
    if (key === 'heatpump_heating_target_temp_normal') {
        const domain = entity.entity_id.split('.')[0];
        score += (domain === 'number' || domain === 'climate') ? 5 : -7;
    }

    if (historySignal) {
        if (key === 'photovoltaic_powerflow_pv') {
            // PV-Erzeugung darf nie negativ sein; das vom Nutzer beschriebene Muster (nachts ~0,
            // tagsueber an mind. einem Tag > 0) ist ein starkes Signal, sobald es beobachtet wurde.
            if (historySignal.hasNegative) score -= 5;
            else if (historySignal.isSolarLike) score += 5;
        } else if (key === 'photovoltaic_powerflow_load') {
            // Haushaltslast ist nie negativ (im Gegensatz zu Netz/Batterie, die die Flussrichtung wechseln).
            if (historySignal.hasNegative) score -= 5;
        } else if (key === 'photovoltaic_powerflow_grid' || key === 'photovoltaic_powerflow_battery') {
            // Netzbezug/-einspeisung bzw. Laden/Entladen wechselt das Vorzeichen - PV und Last nicht.
            if (historySignal.hasNegative && historySignal.hasPositive) score += 4;
        }
    }
    return score;
}

// Baut/ersetzt die <option>-Elemente einer Sensor-Datalist, sortiert nach scoreSensorEntityForField
// und mit data-bucket annotiert - attachEntityDropdown liest dieses Attribut beim Oeffnen des Panels
// aus, um "Passende Sensoren"/"Sonstige Sensoren (N)" zu bilden (wie beim Geraete-Picker). Wird
// zunaechst synchron ohne historySignals aufgerufen (renderSectionBody), fuer die vier Wechsel-
// richter-Leistungsfelder danach ein zweites Mal, sobald /entity-history-signals geantwortet hat -
// ersetzt die Optionen dann einfach neu sortiert/annotiert (siehe attachEntityDropdown: liest die
// Datalist bei jedem Oeffnen live aus, kein Re-Render der Sektion noetig).
// Reine Mess-Felder (Temperatur, Leistung, Batterie-SOC): auch Sensoren ANDERER Integrationen als der beim Geraet gewaehlten
// sind waehlbar (z.B. ein Temperaturfuehler einer zweiten ASKO-/Shelly-Integration fuer den Warmwassertank des Heizstabs) -
// sie stehen unter "Sonstige Sensoren". Bei Schreib-/Steuerfeldern bleibt es beim Kandidatenkreis der Geraete-Integration.
const CROSS_INTEGRATION_FILTER_TYPES = ['readonly_temperature', 'device_class', 'power_unit'];

function populateSensorDatalist(datalist, candidateEntities, key, historySignals) {
    const filter = SENSOR_ENTITY_FILTERS[key];
    const scored = candidateEntities
        .filter(entity => entityMatchesSensorFilter(entity, filter))
        .map(entity => ({entity, score: scoreSensorEntityForField(entity, key, (historySignals || {})[entity.entity_id])}))
        .sort((a, b) => b.score - a.score);
    let otherIntegrationEntities = [];
    if (filter && CROSS_INTEGRATION_FILTER_TYPES.includes(filter.type)) {
        const candidateIds = new Set(candidateEntities.map(entity => entity.entity_id));
        otherIntegrationEntities = allSensorIdOptions
            .filter(entity => !candidateIds.has(entity.entity_id) && entityMatchesSensorFilter(entity, filter))
            .sort((a, b) => String(a.label).localeCompare(String(b.label)));
    }
    datalist.innerHTML = '';
    const appendOption = (entity, bucket) => {
        const option = document.createElement('option');
        option.value = entity.label;
        option.dataset.bucket = bucket;
        if (entity.friendly_name) option.dataset.friendlyName = entity.friendly_name;
        datalist.appendChild(option);
    };
    for (const {entity, score} of scored) appendOption(entity, score > 0 ? 'match' : 'other');
    for (const entity of otherIntegrationEntities) appendOption(entity, 'other');
}

// Namens-Hinweise fuer die Warmwasserbereitungs-Schalt-/Relaisentitaet (siehe scoreDhwSwitchCandidate).
const DHW_SWITCH_MATCH_KEYWORDS = ['ww', 'dhw', 'warmwasser', 'boiler', 'boost', 'heizstab', 'tauchsieder', 'hot_water', 'einmalige', 'one_time'];

// Bewertet eine Entitaets-Kandidatin fuer das "Entity"-Feld eines Warmwasserbereitungs-Befehls
// (z.B. switch.turn_on/number.set_value). Anders als bei den PV-Leistungsfeldern ist hier die
// Historie das STAERKERE Signal (Nutzer-Vorgabe): eine Warmwasser-Boost-Schaltung ist meistens aus
// und nur einige Male am Tag fuer wenige Minuten bis 1-2 Stunden an (siehe isIntermittentOnLike in
// /entity-history-signals) - Namens-Konventionen variieren zu stark zwischen Herstellern, um sich
// darauf allein zu verlassen.
function scoreDhwSwitchCandidate(entity, historySignal) {
    if (isAmbiguousState(entity.state)) return -1;
    let score = 0;
    const haystack = (entity.entity_id + ' ' + entity.label).toLowerCase();
    if (DHW_SWITCH_MATCH_KEYWORDS.some(k => haystack.includes(k))) score += 3;
    if (historySignal) {
        if (historySignal.isIntermittentOnLike) score += 6;
        else if (historySignal.isAlwaysOn) score -= 4;
    }
    return score;
}

// Wie populateSensorDatalist, aber fuer die Warmwasserbereitungs-Entitaetsliste (kein
// SENSOR_ENTITY_FILTERS-Eintrag - die Kandidaten kommen hier bereits vorgefiltert von
// buildBranchedStageFields, ueber die Service-Domaenen der Waermepumpen-Integration).
function populateDhwSwitchDatalist(datalist, candidates, historySignals) {
    const scored = candidates
        .map(entity => ({entity, score: scoreDhwSwitchCandidate(entity, (historySignals || {})[entity.entity_id])}))
        .sort((a, b) => b.score - a.score);
    datalist.innerHTML = '';
    for (const {entity, score} of scored) {
        const option = document.createElement('option');
        option.value = entity.entity_id;
        option.textContent = entity.label;
        option.dataset.bucket = score > 0 ? 'match' : 'other';
        if (entity.friendly_name) option.dataset.friendlyName = entity.friendly_name;
        datalist.appendChild(option);
    }
}

function integrationHasDeviceClass(entryId, deviceClass) {
    // strict match on purpose: the permissive "unavailable -> allow" rule in matchesDeviceClass
    // is meant for individual sensor suggestions, not for this existence check - otherwise any
    // integration with one unrelated unavailable entity would satisfy every possible requirement
    const entityIds = integrationsData.entityMap[entryId] || [];
    return allSensorIdOptions.some(entity => entityIds.includes(entity.entity_id) && entity.device_class === deviceClass);
}

// Stichwoerter je Geraetekachel fuer die Entitaets-Namens-Heuristik in scoreIntegrationForSection -
// gegen entity_id + Anzeigename geprueft, klein geschrieben. Ergaenzt integrationDomainHints
// (Domain-basiert, aus dem HA-Katalog) um ein integrations-agnostisches Signal, das sich selbst
// pflegt: es liest die real vorhandenen Entitaeten der Integration statt eine feste Liste.
const SECTION_MATCH_KEYWORDS = {
    wechselrichter: ['solar', 'pv_', 'photovolt', 'inverter', 'wechselrichter', 'einspeis', 'grid_power'],
    batterie: ['batter', 'akku', 'speicher', 'powerwall', 'state_of_charge', '_soc', 'bess'],
    heizstab: ['heizstab', 'heating_rod', 'boiler', 'heater', 'warmwasser', '_dhw', 'relay', 'relais', 'shelly', 'switch'],
    waermepumpe: ['heat_pump', 'heatpump', 'waermepumpe', 'wärmepumpe', 'thermostat', 'vorlauf', 'heizung', 'heating', 'warmwasser', '_dhw', 'flow_temp', 'hvac', 'klima'],
    auto: ['vehicle', '_car', 'ev_', 'fahrzeug', 'odometer', 'state_of_charge', '_soc'],
    wallbox: ['wallbox', 'charg', 'evse', 'ladeleist', 'ladestrom', 'charge_current', 'charging_power', 'chargepoint', 'go_e'],
    raumtemperatur: ['temperatur', 'temperature', 'raum', 'zimmer', 'room', 'indoor', 'thermostat', 'klima', 'climate'],
};

// Verdichtete Sicht auf die Entitaeten einer Integration - Grundlage der Form-Heuristik in
// scoreIntegrationForSection (entity-Domain, device_class, Namens-Heuhaufen).
function integrationEntityShape(entryId) {
    const entityIds = new Set(integrationsData.entityMap[entryId] || []);
    const shape = {entityDomains: new Set(), deviceClasses: new Set(), haystack: []};
    for (const entity of allSensorIdOptions) {
        if (!entityIds.has(entity.entity_id)) continue;
        shape.entityDomains.add(entity.entity_id.split('.')[0]);
        if (entity.device_class) shape.deviceClasses.add(entity.device_class);
        shape.haystack.push((entity.entity_id + ' ' + (entity.label || '')).toLowerCase());
    }
    return shape;
}

// HA-Integrations-Domain (stabil, wird praktisch nie umbenannt). Bevorzugt das vom Adapter
// mitgelieferte Feld, faellt sonst auf "Titel (domain)" im Namen zurueck.
function integrationDomainOf(integration) {
    if (!integration) return '';
    if (integration.domain) return String(integration.domain).toLowerCase();
    const m = /\(([a-z0-9_]+)\)\s*$/i.exec(integration.name || '');
    return m ? m[1].toLowerCase() : '';
}

// > 0  => Integration passt plausibel zu dieser Geraetekachel ("Passende Geräte", oben einsortiert).
//   0  => kein Signal ("Weitere Geräte (N)", eingeklappt) - NIE ausgeblendet: Wrapper wie modbus/
//         esphome/template/mqtt koennen jedes Geraet hosten.
function scoreIntegrationForSection(integration, section) {
    if (!integration || integration.id === DEMO_INTEGRATION_ID) return 0;
    let score = 0;

    const hints = integrationDomainHints[integrationDomainOf(integration)] || [];
    if (hints.includes(section.key)) score += 10;

    const shape = integrationEntityShape(integration.id);
    const keywords = SECTION_MATCH_KEYWORDS[section.key] || [];
    const nameHit = keywords.some(k => shape.haystack.some(h => h.includes(k)));
    if (nameHit) score += 2;

    if (section.key === 'heizstab') {
        if (shape.entityDomains.has('switch') && nameHit) score += 4;
    } else if (section.key === 'waermepumpe') {
        if (shape.entityDomains.has('climate') || shape.entityDomains.has('water_heater')) score += 6;
    } else if (section.key === 'batterie') {
        const hasPower = shape.deviceClasses.has('power') || shape.deviceClasses.has('energy') || shape.deviceClasses.has('battery');
        if (shape.entityDomains.has('select') && hasPower) score += 4;
    } else if (section.key === 'wallbox') {
        const hasCurrentOrPower = shape.deviceClasses.has('current') || shape.deviceClasses.has('power');
        if (shape.entityDomains.has('number') && hasCurrentOrPower) score += 4;
    } else if (section.key === 'wechselrichter') {
        const hasPower = shape.deviceClasses.has('power') || shape.deviceClasses.has('energy');
        if (hasPower && nameHit) score += 4;
    } else if (section.key === 'auto') {
        if (shape.deviceClasses.has('battery') && nameHit) score += 4;
    } else if (section.key === 'raumtemperatur') {
        // Innenraum-Temperatur: alles mit einer temperature-device_class-Entitaet (sensor.* oder
        // climate.*) gilt als passend - der Nutzer hinterlegt dort ohnehin einen einzelnen
        // Temperatursensor bzw. einen selbst gebauten Min-Hilfssensor, kein ganzes Geraet.
        if (shape.deviceClasses.has('temperature')) score += 6;
    }

    if (section.requiresDeviceClass && integrationHasDeviceClass(integration.id, section.requiresDeviceClass)) {
        score += 1;
    }
    return score;
}

let openIntegrationPicker = null;

function closeOpenIntegrationPicker() {
    if (openIntegrationPicker) {
        openIntegrationPicker.panel.hidden = true;
        openIntegrationPicker = null;
    }
}

document.addEventListener('mousedown', (event) => {
    if (openIntegrationPicker && !openIntegrationPicker.wrapper.contains(event.target)) {
        closeOpenIntegrationPicker();
    }
});

// Schalter "Heizstab steuern" (heatingRodControl). Der Schalter ist auch ohne Geraet sichtbar und schaltbar. Ohne gespeicherten Wert
// (Altbestand) galt frueher heatingRodEnabled, Standard an - aber nur mit Heizstab-Geraet.
function heatingRodDeviceIds() {
    return currentIntegrationSelections['heizstab'] ?? ((configData['integrationMappings'] || {})['heizstab'] || []);
}

function isHeatingRodToggleOn() {
    if (typeof configData['heatingRodControl'] === 'boolean') return configData['heatingRodControl'];
    return heatingRodDeviceIds().length > 0 && configData['heatingRodEnabled'] !== false;
}

// Heizstab-Betrieb: die Kachel "Heizstab" hat ein Geraet UND der Schalter "Heizstab steuern" ist an.
// Dann erwaermt der Heizstab das Brauchwasser und die Waermepumpe ist deaktiviert (Spiegel von heating_rod_active in sync_service.py).
function isHeatingRodActive() {
    return heatingRodDeviceIds().length > 0 && isHeatingRodToggleOn();
}

// Hinweis hinter der Kachel-Ueberschrift, wenn die Kachel gerade deaktiviert ist (leer = aktiv): die Waermepumpe bei aktivem
// Heizstab, der Heizstab bei ausgeschaltetem Schalter "Heizstab steuern". Deaktivierte Kacheln zeigen keine Details, behalten aber
// alle hinterlegten Werte.
function sectionDisabledNoteFor(sectionKey, selectedIds) {
    if (sectionKey === 'waermepumpe' && isHeatingRodActive()) return ' (deaktiviert, Heizstab eingerichtet)';
    if (sectionKey === 'heizstab' && selectedIds.length > 0 && !isHeatingRodActive()) return ' (deaktiviert)';
    return '';
}

function isSectionDisabled(sectionKey, selectedIds) {
    return sectionDisabledNoteFor(sectionKey, selectedIds || []) !== '';
}

// Kachel, zu der die Warmwasserbereitung gerade gehoert: der Heizstab, solange er aktiv ist, sonst die Waermepumpe.
function hotWaterSectionKey() {
    return isHeatingRodActive() ? 'heizstab' : 'waermepumpe';
}

// Baut alle Geraetekacheln neu auf (z.B. nach dem Umschalten Heizstab/Waermepumpe) und haelt die Scrollposition der Seite.
// anchorId (optional): ein Element, das nach dem Neuaufbau an derselben Stelle im Bild bleiben soll (die Kacheln darueber/darunter
// aendern ihre Hoehe, wenn eine auf- und die andere zuklappt) - z.B. der Schalter, den der Nutzer gerade bedient hat.
function rerenderIntegrationSectionsKeepingScroll(anchorId = null) {
    const x = window.scrollX, y = window.scrollY;
    const anchorBefore = anchorId ? document.getElementById(anchorId) : null;
    const anchorTop = anchorBefore ? anchorBefore.getBoundingClientRect().top : null;
    renderIntegrationSections();
    window.scrollTo(x, y);
    const anchorAfter = anchorId ? document.getElementById(anchorId) : null;
    if (anchorAfter && anchorTop !== null) window.scrollBy(0, anchorAfter.getBoundingClientRect().top - anchorTop);
    renderSystemHealth();
    renderControlToggles();
}

// Steuerung per Toggle deaktiviert? Dann gibt es weder Fehlermeldungen (Dashboard/Konfigurationsseite) noch ein
// Aufklappen der Kachel wegen fehlender Einrichtung oder ausstehender Tests - die Aktion wird ja nur simuliert.
function isActionToggleOff(toggleKey) {
    return (configData['actionTypeEnabled'] || {})[toggleKey] === false;
}

// Spiegel von ACTION_TYPE_TOGGLE_KEYS in app.py: shyft-power "Action Name" -> Steuerungs-Schalter (actionTypeEnabled-Key).
const ACTION_NAME_TO_TOGGLE_KEY = {
    'PV: Einspeisung begrenzen': 'pv_feed_in_limit',
    'Verbrauch begrenzen (§14a)': 'consumption_limit_14a',
    'Batterie-Laden verschieben (PV-Überschuss)': 'battery_charge_shift_pv_surplus',
    'Batterie-Entladen verschieben': 'battery_discharge_shift',
    'Batterie netzladen': 'battery_grid_charge',
    'Warmwasser': 'hot_water',
    'Heizung Soll-Temperatur': 'heating_target_temp',
    'Auto laden': 'car_charge_start',
    'Verbraucher an': 'consumer_on',
};

// Ist eine Aktion deaktiviert (wird nur simuliert)? Noch nicht beendete Aktionen folgen dem AKTUELLEN Schalter - der
// Execution Status wird beim Anlegen gesetzt und kann veralten, wenn der Nutzer den Schalter danach umlegt. Beendete
// Aktionen behalten, was beim Start galt (Execution Status "no, deactivated", siehe handle_shyft_action_start).
function isShyftActionDeactivated(action) {
    const status = (action['Status'] || '').toLowerCase();
    if (status.includes('deaktiviert')) return true; // Altbestand: Suffix von shyft-power
    const toggleKey = ACTION_NAME_TO_TOGGLE_KEY[action['Action Name']];
    if (!toggleKey) return false;
    const end = action['Date End'];
    const ended = status.startsWith('beendet') || (end && new Date(end).getTime() <= Date.now());
    if (!ended) return isActionToggleOff(toggleKey);
    return (action['Execution Status'] || '').toLowerCase() === 'no, deactivated';
}

// Welche Aktionstypen ein Dashboard-Chart zeigt (Schluessel = Chart-Titel, wie an buildLineChart/buildForecastActualChart
// uebergeben). Sind sie per Schalter aus, bekommt der Titel ein Label "deaktiviert" (bei mehreren nur teilweise: "teilweise
// deaktiviert", der Tooltip nennt die betroffenen Aktionstypen).
const CHART_TITLE_TO_TOGGLE_KEYS = {
    'Warmwasser': ['hot_water'],
    'Raumtemperatur': ['heating_target_temp'],
    'Ladestand Heimspeicher': ['battery_grid_charge', 'battery_charge_shift_pv_surplus', 'battery_discharge_shift'],
    'Ladestand Auto': ['car_charge_start'],
    'Sonstiger Verbraucher': ['consumer_on'],
};

function appendChartDeactivatedBadge(titleEl, chartTitle) {
    const keys = CHART_TITLE_TO_TOGGLE_KEYS[chartTitle];
    if (!keys) return;
    const off = keys.filter(isActionToggleOff);
    if (off.length === 0) return;
    const badge = document.createElement('span');
    badge.className = 'dashboardChartTitleBadge deactivated hasValueTooltip';
    const all = off.length === keys.length;
    badge.textContent = all ? 'deaktiviert' : 'teilweise deaktiviert';
    const names = off.map(key => (CONTROL_TOGGLE_CARDS.find(card => card.key === key) || {}).label || key);
    attachTooltip(badge, (all && keys.length === 1 ? 'Die Steuerung ist' : `Deaktiviert: ${names.join(', ')}. Die Steuerung ist`)
        + ' auf der Seite Gerätesteuerung ausgeschaltet - Shyft plant die Aktionen, führt sie aber nicht aus.');
    titleEl.appendChild(badge);
}

// Ist eine sensorMappings-Zuordnung leer? Einzelfelder halten einen String, Mehrfachfelder (siehe
// buildMultiSensorField, z.B. "Sonstiger Verbraucher") eine Liste - und eine leere Liste ist in JS truthy,
// ein simples !mapping wuerde sie faelschlich als "gesetzt" werten.
function isEntityMappingEmpty(value) {
    return Array.isArray(value) ? value.length === 0 : !value;
}

// Whether a device tile has everything filled in yet, checked from configData alone (no need to
// wait for any live status fetch) - an empty sensor/action mapping, an unconfigured auto-managed
// control, or an incomplete "Auto laden" recipe all count as incomplete. A section with no
// integration selected at all has nothing to show either way, so it's not forced open.
function isSectionComplete(section, currentIds) {
    if (currentIds.length === 0) return true;
    // Deaktivierte Kachel (Waermepumpe bei aktivem Heizstab bzw. umgekehrt): nichts zu pruefen, nichts aufzuklappen.
    if (isSectionDisabled(section.key, currentIds)) return true;
    // Demo-Geraet braucht keine Sensor-/Actor-Zuordnung - zeigt Beispieldaten (siehe get_demo_value
    // in sync_service.py), gilt also immer als vollstaendig konfiguriert.
    if (currentIds.length === 1 && currentIds[0] === DEMO_INTEGRATION_ID) return true;

    const sensorMappings = configData['sensorMappings'] || {};
    const actorMappings = configData['actorMappings'] || {};

    for (const key of section.sensors) {
        // Optionale Felder (siehe REQUIRED_FIELD_OPTIONAL_SENSOR_KEYS) duerfen leer bleiben, ohne dass das
        // Geraet als unvollstaendig gilt - sonst bliebe die Kachel (z.B. Waermepumpe ohne Vorlauftemperatur)
        // aufgeklappt/mit "!" markiert, obwohl kein einziges Pflichtfeld rot markiert ist.
        if (REQUIRED_FIELD_OPTIONAL_SENSOR_KEYS.has(key)) continue;
        // Sensor gehoert zu einer per Toggle deaktivierten Steuerung: nicht Pflicht
        if (AUTO_MANAGED_CONTROLS.some(c => c.sensorField === key && isActionToggleOff(c.actionKeys[0]))) continue;
        if (isEntityMappingEmpty(sensorMappings[key])) return false;
    }

    for (const control of AUTO_MANAGED_CONTROLS) {
        if (!control.actionKeys.some(k => section.actions.includes(k))) continue;
        if (isActionToggleOff(control.actionKeys[0])) continue;
        // Seltene Zusatzfunktionen ohne "Direkt steuern"-Modus (automationOnly, kein sensorField) -
        // gelten wie in computeMissingRequiredFieldsWarnings als optional, keine Voraussetzung fuer
        // "vollstaendig konfiguriert". Ohne diesen Ausschluss fiel die Variante hier mangels
        // hasAutomationVariant immer auf 'direct' zurueck und prüfte ein gar nicht existierendes
        // sensorField - das Geraet galt dadurch NIE als vollstaendig, auch wenn alle echten Sensoren
        // gesetzt waren (siehe CHANGELOG: Wechselrichter blieb trotz vollstaendiger Konfiguration
        // immer aufgeklappt).
        if (control.actionKeys.every(k => REQUIRED_FIELD_OPTIONAL_ACTION_KEYS.has(k))) continue;
        const variant = control.hasAutomationVariant ? ((configData['controlVariant'] || {})[control.key] || 'direct') : 'direct';
        if (variant === 'ha_automation') {
            if (control.type === 'number') {
                if (!actorMappings[control.key]) return false;
            } else if (!actorMappings['consumer_on'] || !actorMappings['consumer_off']) {
                return false;
            }
        } else if (isEntityMappingEmpty(sensorMappings[control.sensorField])) {
            return false;
        }
    }

    const manualActions = section.actions.filter(key => !AUTO_MANAGED_ACTION_KEYS.has(key) && !CAR_CHARGE_ACTION_KEYS.has(key) && !HOT_WATER_ACTION_KEYS.has(key) && !BATTERY_DIRECT_ACTION_KEYS.has(key));
    for (const key of manualActions) {
        if (REQUIRED_FIELD_OPTIONAL_ACTION_KEYS.has(key)) continue;
        if (isActionToggleOff(key)) continue;
        if (!actorMappings[key]) return false;
    }

    for (const key of section.actions.filter(k => BATTERY_DIRECT_ACTION_KEYS.has(k) && !isActionToggleOff(k))) {
        const variant = (configData['controlVariant'] || {})[key] || 'direct';
        if (variant === 'ha_automation') {
            if (!actorMappings[key]) return false;
        } else if (!sensorMappings[BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS[key]]) {
            return false;
        }
    }

    if (section.actions.some(k => CAR_CHARGE_ACTION_KEYS.has(k)) && !isActionToggleOff('car_charge_start')) {
        const recipe = configData['carChargeRecipe'] || {};
        const amperageStage = recipe.amperage || {};
        const isThreeStageComplete = recipe.type === 'three_stage' && isBranchStageComplete(recipe.phaseCount, CAR_CHARGE_STAGE_BRANCHES.phaseCount.keys)
            && amperageStage.service && (amperageStage.amountFields || []).length > 0 && isBranchStageComplete(recipe.control, CAR_CHARGE_STAGE_BRANCHES.control.keys);
        const isHaAutomationComplete = recipe.type === 'ha_automation' && !!recipe.haAutomationEntityId;
        if (!(isThreeStageComplete || isHaAutomationComplete)) {
            return false;
        }
    }

    if (section.actions.some(k => HOT_WATER_ACTION_KEYS.has(k)) && !isActionToggleOff('hot_water')) {
        const recipe = configData['hotWaterRecipe'] || {};
        const isComplete = recipe.type === 'ha_automation' ? !!recipe.haAutomationEntityId : !!recipe.service;
        if (!isComplete) return false;
    }

    return true;
}

// Sensor-/Steuerungsfelder, die auch bei konfiguriertem Geraet leer bleiben duerfen (Nutzer-Vorgabe)
// - gelten weder fuer isSectionComplete oben (Checkmarkierung/Aufklappen der Kachel) noch fuer die
// Warnmeldung unten als Pflichtfeld:
// die Waermepumpen-Leistung ist rein informativ, der Raumtemperatur-Sensor hat einen eigenen
// Auto-Simulations-Fallback (siehe dessen description oben in INTEGRATION_SECTIONS), §14a/
// PV-Einspeisung sind seltene Zusatzfunktionen, keine Grundvoraussetzung, "Heizung aktiviert?"
// blockiert ohne Zuordnung nichts (compute_heizung_actions/collect_live_values in app.py bzw.
// sync_service.py behandeln nicht-zugeordnet wie "an", nicht wie "aus"), und die Vorlauftemperatur
// ist rein informativ, kein Pflichtfeld (Nutzer-Vorgabe).
const REQUIRED_FIELD_OPTIONAL_SENSOR_KEYS = new Set(['heatpump_current_power_elect', 'heatpump_temp_indoor_measured', 'heatpump_heating_activated', 'heatpump_supply_temp_hp', 'heatpump_dhw_activated', 'electronicvehicle_home']);
const REQUIRED_FIELD_OPTIONAL_ACTION_KEYS = new Set(['consumption_limit_14a', 'pv_feed_in_limit']);

// Ausfuehrlichere Schwester von isSectionComplete oben: statt nur true/false liefert das hier je
// unvollstaendigem Geraet die konkret fehlenden Feldbezeichnungen - Grundlage fuer die
// "noch nicht vollstaendig konfiguriert"-Warnung (siehe renderSystemHealth/
// renderDashboardProblemBanner). Spiegelt dieselbe Variantenlogik wie isSectionComplete (Direkte
// Entitaets-Steuerung vs. HA-Automation, je nach Aktionstyp in controlVariant/hotWaterRecipe.type/
// carChargeRecipe.type gespeichert), nur mit den oben genannten Ausnahmen und lesbaren Labels statt
// eines fruehen Abbruchs.
function computeMissingRequiredFieldsWarnings() {
    const integrationMappings = configData['integrationMappings'] || {};
    const sensorMappings = configData['sensorMappings'] || {};
    const actorMappings = configData['actorMappings'] || {};
    const warnings = [];

    for (const section of INTEGRATION_SECTIONS) {
        const currentIds = integrationMappings[section.key] || [];
        if (currentIds.length === 0) continue;
        if (isDemoSelection(currentIds)) {
            warnings.push({
                key: 'demo_device:' + section.key,
                sectionKey: section.key,
                fieldId: null,
                message: DEMO_DEVICE_SETUP_HINT_BY_SECTION[section.key] || `Richte ${section.label} ein oder lösche das Demo-Gerät.`,
            });
            continue;
        }
        if (isSectionDisabled(section.key, currentIds)) continue;

        // {label, fieldId} statt nur eines Labels - fieldId ist die DOM-Id des konkreten
        // Eingabefelds (siehe resolveActionControlFieldId), Grundlage fuer den roten Rahmen um den
        // betroffenen Sensor UND fuer das gezielte Nachscrollen zu genau diesem Feld (statt nur zur
        // Geraetekachel), sobald man dem "zu den Einstellungen"-Link folgt. null, wenn es (wie bei
        // "Auto laden" mit dreistufiger Steuerung) kein einzelnes Zielfeld gibt.
        const missing = [];

        for (const key of section.sensors) {
            if (REQUIRED_FIELD_OPTIONAL_SENSOR_KEYS.has(key)) continue;
            if (AUTO_MANAGED_CONTROLS.some(c => c.sensorField === key && isActionToggleOff(c.actionKeys[0]))) continue;
            if (isEntityMappingEmpty(sensorMappings[key])) missing.push({label: (sectionHelpInformation(section)[key] || {}).label || key, fieldId: key + VALUE_POSTFIX});
        }

        for (const control of AUTO_MANAGED_CONTROLS) {
            if (!control.actionKeys.some(k => section.actions.includes(k))) continue;
            if (control.actionKeys.every(k => REQUIRED_FIELD_OPTIONAL_ACTION_KEYS.has(k))) continue;
            if (isActionToggleOff(control.actionKeys[0])) continue;
            const variant = control.hasAutomationVariant ? ((configData['controlVariant'] || {})[control.key] || 'direct') : 'direct';
            if (variant === 'ha_automation') {
                if (control.type === 'number') {
                    if (!actorMappings[control.key]) missing.push({label: control.titleLabel + ' (Automation)', fieldId: control.key + '_ha_automation_entity'});
                } else if (!actorMappings['consumer_on'] || !actorMappings['consumer_off']) {
                    missing.push({
                        label: control.titleLabel + ' (Automation)',
                        fieldId: !actorMappings['consumer_on'] ? 'consumer_on_ha_automation_entity' : 'consumer_off_ha_automation_entity',
                    });
                }
            } else if (isEntityMappingEmpty(sensorMappings[control.sensorField])) {
                missing.push({label: control.titleLabel, fieldId: control.sensorField + VALUE_POSTFIX});
            }
        }

        const manualActions = section.actions.filter(key => !AUTO_MANAGED_ACTION_KEYS.has(key) && !CAR_CHARGE_ACTION_KEYS.has(key) && !HOT_WATER_ACTION_KEYS.has(key) && !BATTERY_DIRECT_ACTION_KEYS.has(key));
        for (const key of manualActions) {
            if (REQUIRED_FIELD_OPTIONAL_ACTION_KEYS.has(key)) continue;
            if (isActionToggleOff(key)) continue;
            if (!actorMappings[key]) missing.push({label: (actorHelpInformation[key] || {}).label || key, fieldId: key + ACTOR_VALUE_POSTFIX});
        }

        for (const key of section.actions.filter(k => BATTERY_DIRECT_ACTION_KEYS.has(k) && !isActionToggleOff(k))) {
            const variant = (configData['controlVariant'] || {})[key] || 'direct';
            const label = (actorHelpInformation[key] || {}).label || key;
            if (variant === 'ha_automation') {
                if (!actorMappings[key]) missing.push({label, fieldId: key + '_ha_automation_entity'});
            } else if (!sensorMappings[BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS[key]]) {
                missing.push({label, fieldId: BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS[key] + VALUE_POSTFIX});
            }
        }

        if (section.actions.some(k => CAR_CHARGE_ACTION_KEYS.has(k)) && !isActionToggleOff('car_charge_start')) {
            const recipe = configData['carChargeRecipe'] || {};
            const amperageStage = recipe.amperage || {};
            const isThreeStageComplete = recipe.type === 'three_stage' && isBranchStageComplete(recipe.phaseCount, CAR_CHARGE_STAGE_BRANCHES.phaseCount.keys)
                && amperageStage.service && (amperageStage.amountFields || []).length > 0 && isBranchStageComplete(recipe.control, CAR_CHARGE_STAGE_BRANCHES.control.keys);
            const isHaAutomationComplete = recipe.type === 'ha_automation' && !!recipe.haAutomationEntityId;
            if (!(isThreeStageComplete || isHaAutomationComplete)) {
                missing.push({label: 'Auto laden (Ladesteuerung)', fieldId: recipe.type === 'ha_automation' ? 'car_charge_ha_automation_entity' : null});
            }
        }

        if (section.actions.some(k => HOT_WATER_ACTION_KEYS.has(k)) && !isActionToggleOff('hot_water')) {
            const recipe = configData['hotWaterRecipe'] || {};
            const isComplete = recipe.type === 'ha_automation' ? !!recipe.haAutomationEntityId : !!recipe.service;
            if (!isComplete) missing.push({label: 'Warmwasser', fieldId: recipe.type === 'ha_automation' ? 'hot_water_ha_automation_entity' : null});
        }

        if (missing.length > 0) {
            warnings.push({
                key: 'missing_required_fields:' + section.key,
                sectionKey: section.key,
                fieldId: missing[0].fieldId || null,
                fieldIds: missing.map(m => m.fieldId).filter(Boolean),
                message: `${section.label} noch nicht vollständig konfiguriert - es fehlen: ${missing.map(m => m.label).join(', ')}.`,
            });
        }
    }
    return warnings;
}

// Catches errors that only show up after an async status fetch resolves (e.g. an entity that's
// mapped but currently unreadable) - forces the tile open the moment one appears, even though
// the initial synchronous isSectionComplete check couldn't have known about it yet.
function watchForErrorsToExpand(bodyDiv, onError) {
    const observer = new MutationObserver((mutations) => {
        for (const mutation of mutations) {
            if (mutation.target.classList && mutation.target.classList.contains('status-error')) {
                onError();
                observer.disconnect();
                return;
            }
        }
    });
    observer.observe(bodyDiv, {attributes: true, attributeFilter: ['class'], subtree: true});
}

// Site-weite staticConfig-Felder, die zu keinem einzelnen Geraet gehoeren (Stromtarife) - eigener
// Block oberhalb der Geraete-Kacheln statt einer davon. Optimierungszeitraum bekommt bewusst kein
// Eingabefeld (bleibt serverseitig beim Default 48h, spaeter automatisch reduziert falls der
// Optimizer zu lange braucht) und Gaspreis gehoert an ein noch nicht implementiertes
// "Blockheizkraftwerk"-Geraet - beide Felder bleiben in collect_static_config vorbereitet, nur ohne UI.
const WEEKDAY_NAMES = ['Montag', 'Dienstag', 'Mittwoch', 'Donnerstag', 'Freitag', 'Samstag', 'Sonntag'];

// Gilt die Strom-Kachel als vollstaendig ausgefuellt? Dann startet sie eingeklappt (wie die
// Geraetekacheln, siehe isSectionComplete). Die Grundlast wird seit 0.0.45.209 aus der Sensor-Historie geschaetzt (kein Eingabefeld mehr);
// geprueft werden Tarif (je nach Modus) und Einspeiseverguetung.
function isElectricityConfigComplete() {
    const has = (k) => configData[k] !== undefined && configData[k] !== null && configData[k] !== '';
    const mode = configData['electricityTariffMode'] || 'fixed';
    let tariffOk = false;
    if (mode === 'fixed') tariffOk = has('electricityFixedCent');
    else if (mode === 'fixed_variable') tariffOk = has('electricityFixedCent') && has('electricityModul3HtCent') && has('electricityModul3NtCent') && has('electricityModul3StandardCent');
    else if (mode === 'ht_nt') tariffOk = has('electricityHtCent') && has('electricityNtCent');
    else if (mode === 'dynamic') tariffOk = has('electricityDynamicSurchargeCent');
    else if (mode === 'dynamic_variable') tariffOk = has('electricityNetzentgeltHtCent') && has('electricityNetzentgeltNtCent') && has('electricityNetzentgeltStandardCent');
    const sellMode = configData['electricitySellMode'];
    const sellOk = sellMode === 'none' ? true
        : sellMode === 'direct_marketing' ? has('electricityDirectMarketingCostCent') : has('electricitySellCent');
    return tariffOk && sellOk;
}

function renderGeneralConfigSection() {
    const container = document.getElementById('config');
    if (!container) {
        return;
    }
    container.innerHTML = '';
    // Eigene Kachel im .integrationSection-Look, oberhalb der Geraete-Kacheln (siehe #config in index.html).
    container.className = 'integrationSection electricitySection';
    // Fuer scrollToIntegrationSection / renderDeviceNav - wie bei den Geraetekacheln.
    container.dataset.sectionKey = 'strom';

    let expanded = !isElectricityConfigComplete();

    const heading = document.createElement('div');
    heading.className = 'integrationHeading';
    const headingRow = document.createElement('div');
    headingRow.className = 'integrationHeadingRow';

    const toggleButton = document.createElement('button');
    toggleButton.type = 'button';
    toggleButton.className = 'sectionToggleButton';
    toggleButton.setAttribute('aria-label', 'Ein-/ausklappen');
    toggleButton.textContent = '▾';
    headingRow.appendChild(toggleButton);

    const h2 = document.createElement('h2');
    h2.textContent = 'Strom';
    headingRow.appendChild(h2);
    heading.appendChild(headingRow);
    container.appendChild(heading);

    // Deutlich sichtbarer Einblenden-Button (wie bei den Geraetekacheln) - nur sichtbar, wenn eingeklappt.
    const showDetailsButton = document.createElement('button');
    showDetailsButton.type = 'button';
    showDetailsButton.className = 'sectionShowDetailsButton';
    showDetailsButton.textContent = 'Details einblenden';
    showDetailsButton.addEventListener('click', () => {
        expanded = true;
        updateBodyVisibility();
    });
    container.appendChild(showDetailsButton);

    const bodyDiv = document.createElement('div');
    bodyDiv.id = 'section_body_strom';

    bodyDiv.appendChild(buildElectricitySubheading('Stromtarif (Strombezug)'));
    bodyDiv.appendChild(buildElectricityTariffControl());

    bodyDiv.appendChild(buildElectricitySubheading('Einspeisung'));
    bodyDiv.appendChild(buildElectricitySellControl());

    // Optional: zusaetzliche(r) Netzleistungs-Sensor(en) unabhaengig vom (ebenfalls optionalen)
    // Wechselrichter-Sensor "photovoltaic_powerflow_grid" - siehe read_grid_power_kw in app.py, das
    // von den gerade aktuell meldenden Quellen den betragsmaessig groessten Wert verwendet. Mehrfachauswahl, da
    // manche Integrationen (z.B. Tibber Pulse) Netzbezug und Einspeisung als zwei getrennte Sensoren
    // liefern statt eines einzigen vorzeichenbehafteten.
    bodyDiv.appendChild(buildElectricitySubheading('Netzsensor (optional)'));
    bodyDiv.appendChild(buildMultiSensorField('electricity_grid_power_sensors'));
    container.appendChild(bodyDiv);

    // Ein nie bestaetigtes Default-Feld haelt die Kachel offen (siehe
    // isUnconfirmedDefault) - wie bei den Geraetekacheln.
    if (bodyDiv.querySelector('.configFieldUnconfirmed')) expanded = true;

    function updateBodyVisibility() {
        bodyDiv.style.display = expanded ? '' : 'none';
        toggleButton.classList.toggle('collapsed', !expanded);
        showDetailsButton.style.display = expanded ? 'none' : '';
    }
    toggleButton.addEventListener('click', () => {
        expanded = !expanded;
        updateBodyVisibility();
    });
    updateBodyVisibility();
}

function buildElectricitySubheading(text) {
    const h = document.createElement('h3');
    h.className = 'electricitySubheading';
    h.textContent = text;
    return h;
}

// Drei-Wege-Umschalter (segmented control) - kein bestehendes Widget dafuer, buildToggleSwitch ist binaer.
function buildSegmentedControl(options, current, onChange) {
    const group = document.createElement('div');
    group.className = 'segmentedControl';
    for (const [value, label] of options) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = label;
        btn.className = 'segmentedControlButton' + (value === current ? ' active' : '');
        btn.addEventListener('click', () => {
            if (btn.classList.contains('active')) return;
            for (const b of group.children) b.classList.toggle('active', b === btn);
            onChange(value);
        });
        group.appendChild(btn);
    }
    return group;
}

function buildElectricityTariffControl() {
    const wrap = document.createElement('div');
    const mode = configData['electricityTariffMode'] || 'fixed';
    if (configData['electricityTariffMode'] === undefined) configData['electricityTariffMode'] = 'fixed';

    wrap.appendChild(buildSegmentedControl([
        ['fixed', 'Fixer Tarif'],
        ['fixed_variable', 'Fixer Tarif + variable Netzentgelte (Modul 3)'],
        ['ht_nt', 'Hoch-/Niedertarif'],
        ['dynamic', 'Dynamischer Tarif + fixe Netzentgelte'],
        ['dynamic_variable', 'Dynamischer Tarif + variable Netzentgelte (Modul 3)'],
    ], mode, (val) => {
        configData['electricityTariffMode'] = val;
        gridFeeState.message = null;
        renderPanels(val);
        autoSave();
    }));

    const panels = document.createElement('div');
    panels.className = 'electricityTariffPanels';
    wrap.appendChild(panels);

    function centField(label, tooltip, id, configKey, placeholder) {
        // step: '1' statt '0.01' - die Pfeile am Zahlenfeld sollen um ganze Cent aendern, nicht um
        // Hundertstel-Cent (Nutzer-Vorgabe). Freie Eingabe (Tippen) bleibt davon unberuehrt, nur die
        // Schrittweite der Spinner-Pfeile aendert sich.
        return buildConfigNumberField({label, tooltip, id, configKey, placeholder, step: '1', min: '0', unit: 'ct/kWh', required: true});
    }

    // Pruefzeilen je Tarifstufe (nur im Modus 'dynamic_variable' belegt, siehe renderPanels). Jede Eingabe/
    // Aenderung/Klick im Panel (Felder, Zeitfenster, Quartale) loest eine entprellte Neuberechnung aus.
    let variableTariffPreview = null;
    for (const eventName of ['input', 'change', 'click']) {
        panels.addEventListener(eventName, () => { if (variableTariffPreview) variableTariffPreview.scheduleRefresh(); });
    }

    function renderPanels(m) {
        panels.innerHTML = '';
        variableTariffPreview = null;
        if (m === 'fixed') {
            panels.appendChild(centField('Kosten (brutto)',
                'Dein fester Arbeitspreis pro Kilowattstunde.',
                'electricity_fixed_cent', 'electricityFixedCent', 'z.B. 30'));
        } else if (m === 'fixed_variable') {
            renderFixedVariablePanel();
        } else if (m === 'ht_nt') {
            const note = document.createElement('p');
            note.className = 'electricityHint';
            note.textContent = 'Zwei-Stufen-Tarif: zu den unten definierten Zeitfenstern gilt der Hochtarif, zu allen übrigen Zeiten der Niedertarif.';
            panels.appendChild(note);
            panels.appendChild(centField('Kosten Hochtarif (brutto)',
                'Arbeitspreis in den Hochtarif-Zeitfenstern.',
                'electricity_ht_cent', 'electricityHtCent', 'z.B. 35'));
            panels.appendChild(buildHtWindowEditor('electricityHtWindows',
                'Noch keine Hochtarif-Zeitfenster - ohne Fenster gilt durchgehend der Niedertarif.'));
            panels.appendChild(centField('Niedertarif (brutto)',
                'Arbeitspreis zu allen übrigen Zeiten.',
                'electricity_nt_cent', 'electricityNtCent', 'z.B. 25'));
        } else if (m === 'dynamic_variable') {
            const note = document.createElement('p');
            note.className = 'electricityHint';
            note.textContent = 'Die Börsenpreise (Brutto, EPEX Day-Ahead) werden automatisch von der Strombörse abgerufen. Lege zuerst fest, wann welche Tarifstufe gilt (§14a, Modul 3): in den unten gewählten Quartalen gilt in den Hochtarif-Zeitfenstern der Hochtarif, in den Niedertarif-Zeitfenstern der Niedertarif und zu allen übrigen Zeiten der Standardtarif - außerhalb der gewählten Quartale durchgehend der Standardtarif. Überlappen sich zwei Zeitfenster, gilt der Hochtarif. Trag danach pro Tarifstufe alle fixen Preisbestandteile ein (zeitvariables Netzentgelt plus Abgaben, Umlagen, Stromsteuer, Lieferantenmarge und Mehrwertsteuer) - sie werden auf den jeweiligen Börsen-Stundenpreis addiert.';
            panels.appendChild(note);
            panels.appendChild(buildGridOperatorPanel(() => { renderPanels(m); autoSave(); }));
            panels.appendChild(buildHtWindowEditor('electricityNetzentgeltWindows',
                'Noch keine Zeitfenster - ohne Fenster gilt durchgehend der Standardtarif.',
                {withTariff: true}));
            panels.appendChild(buildNetzentgeltQuarterField());
            const ntField = centField('Fixe Preisbestandteile, Niedertarif (brutto)',
                'Alles, was in den Niedertarif-Zeitfenstern zum Börsenpreis dazukommt: das zeitvariable Netzentgelt plus Abgaben, Umlagen, Stromsteuer, Lieferantenmarge und Mehrwertsteuer (brutto).',
                'electricity_netzentgelt_nt_cent', 'electricityNetzentgeltNtCent', 'z.B. 7');
            const htField = centField('Fixe Preisbestandteile, Hochtarif (brutto)',
                'Alles, was in den Hochtarif-Zeitfenstern zum Börsenpreis dazukommt: das zeitvariable Netzentgelt plus Abgaben, Umlagen, Stromsteuer, Lieferantenmarge und Mehrwertsteuer (brutto).',
                'electricity_netzentgelt_ht_cent', 'electricityNetzentgeltHtCent', 'z.B. 18');
            const standardField = centField('Fixe Preisbestandteile, Standardtarif (brutto)',
                'Alles, was zu allen Zeiten ohne Hoch-/Niedertarif-Zeitfenster sowie außerhalb der gewählten Quartale zum Börsenpreis dazukommt: das Netzentgelt plus Abgaben, Umlagen, Stromsteuer, Lieferantenmarge und Mehrwertsteuer (brutto).',
                'electricity_netzentgelt_standard_cent', 'electricityNetzentgeltStandardCent', 'z.B. 14');
            panels.append(ntField, standardField, htField);
            variableTariffPreview = buildNetzentgeltTariffPreviews({nt: ntField, ht: htField, standard: standardField});
            variableTariffPreview.refresh();
        } else {
            const note = document.createElement('p');
            note.className = 'electricityHint';
            note.textContent = 'Die Börsenpreise (Brutto, EPEX Day-Ahead) werden automatisch von der Strombörse abgerufen. Trag hier nur deinen festen Aufschlag ein (Netzentgelt, Abgaben, Steuer, Lieferantenmarge) - er wird auf jeden Börsen-Stundenpreis addiert.';
            panels.appendChild(note);
            const surchargeField = centField('Fixer Anteil (brutto)',
                'Wird auf jeden Börsen-Stundenpreis aufgeschlagen.',
                'electricity_dyn_surcharge_cent', 'electricityDynamicSurchargeCent', 'z.B. 15');
            panels.appendChild(surchargeField);

            // Pruefzeile: sobald der fixe Anteil eingetragen ist, die aktuellen Gesamtpreise
            // (Börse + Anteil) zeigen - stündlich und als daraus abgeleitete 15-Min-Werte.
            const surchargeInput = surchargeField.querySelector('input');
            const preview = buildElectricityPricePreview(() => {
                const v = parseFloat(surchargeInput ? surchargeInput.value : configData['electricityDynamicSurchargeCent']);
                return isNaN(v) ? null : v;
            });
            panels.appendChild(preview.element);
            if (surchargeInput) {
                surchargeInput.addEventListener('input', () => preview.scheduleRefresh());
                surchargeInput.addEventListener('change', () => preview.refresh());
            }
            preview.refresh();
        }
    }
    // Fester Preis + Modul 3: der Arbeitspreis gilt im Standardtarif, in den HT-/NT-Fenstern kommt die
    // Differenz der Netzentgelte dazu (siehe compute_price_buy_quarters, Modus 'fixed_variable').
    function renderFixedVariablePanel() {
        const rerender = () => { renderPanels('fixed_variable'); autoSave(); };
        // Netzbetreiber schon im dynamischen Modul-3-Tarif gewaehlt: dessen Netzentgelte uebernehmen
        if (gridFeeState.pending) applyGridFees(gridFeeState.pending);
        const fees = configData['electricityGridFeeCent'];
        if (fees && Object.values(MODUL3_FEE_KEYS).every(key => configData[key] === undefined || configData[key] === null)) {
            setModul3Fees(fees);
        }
        const note = document.createElement('p');
        note.className = 'electricityHint';
        note.textContent = 'Dein fester Preis gilt im Standardtarif. In den Niedertarif-Zeitfenstern wird er um das reduzierte Netzentgelt gesenkt, in den Hochtarif-Zeitfenstern um das höhere Netzentgelt erhöht (§14a, Modul 3).';
        panels.appendChild(note);
        const fixedField = centField('Kosten (brutto)',
            'Dein fester Arbeitspreis pro Kilowattstunde, inklusive Netzentgelt im Standardtarif.',
            'electricity_fixed_cent', 'electricityFixedCent', 'z.B. 30');
        panels.appendChild(fixedField);
        panels.appendChild(buildGridOperatorPanel(rerender, {withOther: false}));
        panels.appendChild(buildHtWindowEditor('electricityNetzentgeltWindows',
            'Noch keine Zeitfenster - ohne Fenster gilt durchgehend dein fester Preis.',
            {withTariff: true}));
        panels.appendChild(buildNetzentgeltQuarterField());
        const feeField = (label, id, configKey, placeholder) => buildConfigNumberField({
            label, id, configKey, placeholder, step: '0.01', min: '0', unit: 'ct/kWh', required: true,
            tooltip: 'Nur das Netzentgelt dieser Tarifstufe (brutto), ohne Steuern, Umlagen und Energiepreis. Es steht im Preisblatt deines Netzbetreibers.',
        });
        const feeFields = {
            nt: feeField('Netzentgelt Niedertarif (brutto)', 'electricity_modul3_nt_cent', MODUL3_FEE_KEYS.nt, 'z.B. 1'),
            st: feeField('Netzentgelt Standardtarif (brutto)', 'electricity_modul3_standard_cent', MODUL3_FEE_KEYS.st, 'z.B. 10'),
            ht: feeField('Netzentgelt Hochtarif (brutto)', 'electricity_modul3_ht_cent', MODUL3_FEE_KEYS.ht, 'z.B. 16'),
        };
        panels.append(feeFields.nt, feeFields.st, feeFields.ht);
        const result = document.createElement('p');
        result.className = 'electricityHint';
        panels.appendChild(result);
        const inputs = [fixedField, feeFields.nt, feeFields.st, feeFields.ht].map(f => f.querySelector('input'));
        const update = () => {
            const [fixed, nt, st, ht] = inputs.map(input => parseFloat(input.value));
            const fmt = (n) => n.toLocaleString('de-DE', {minimumFractionDigits: 2, maximumFractionDigits: 2});
            result.textContent = [fixed, nt, st, ht].some(isNaN) ? ''
                : `Dein Preis: Niedertarif ${fmt(fixed + nt - st)} · Standardtarif ${fmt(fixed)} · Hochtarif ${fmt(fixed + ht - st)} ct/kWh`;
        };
        inputs.forEach(input => input.addEventListener('input', update));
        update();
    }

    renderPanels(mode);
    return wrap;
}

// Zeitfenster-Grenzen in Minuten seit Mitternacht. Neben from/to (volle Stunden, to bis 24) gibt es die optionalen Felder
// fromMinute/toMinute (0/15/30/45) - aeltere Eintraege ohne sie gelten unveraendert (siehe _window_minutes in app.py).
function htWindowStartMinutes(w) { return w.from * 60 + (w.fromMinute || 0); }
function htWindowEndMinutes(w) { return w.to * 60 + (w.toMinute || 0); }

// Belegte Viertelstunden (0-95) eines Zeitfensters an SEINEM Wochentag - to <= from = ueber Mitternacht,
// wird (wie in _hour_in_ht_windows in app.py) an demselben Wochentag ausgewertet: from-24 Uhr plus 0-to.
function htWindowQuarters(w) {
    const quarters = new Set();
    const a = htWindowStartMinutes(w), b = htWindowEndMinutes(w);
    if (b > a) {
        for (let m = a; m < b; m += 15) quarters.add(m / 15);
    } else {
        for (let m = a; m < 1440; m += 15) quarters.add(m / 15);
        for (let m = 0; m < b; m += 15) quarters.add(m / 15);
    }
    return quarters;
}

// Zwei Zeitfenster ueberschneiden sich, wenn sie am selben Wochentag mindestens eine Viertelstunde gemeinsam
// belegen (direkt aneinander anschliessende Fenster, z.B. 0-5 und 5-9 Uhr, tun das nicht).
function htWindowsOverlap(a, b) {
    if (a.weekday !== b.weekday) return false;
    const quartersA = htWindowQuarters(a);
    for (const q of htWindowQuarters(b)) {
        if (quartersA.has(q)) return true;
    }
    return false;
}

// "6 Uhr" bzw. "6:30 Uhr" fuer eine Fensterzeit
function htClockText(hour, minute) {
    return minute ? `${hour}:${String(minute).padStart(2, '0')}` : String(hour);
}

const WEEKDAY_SHORT_NAMES = ['Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So'];

// Kurztext der gewaehlten Wochentage fuer den Picker-Button: mindestens drei zusammenhaengende Tage als
// Bereich ("Mo-Fr"), sonst Aufzaehlung ("Mo, Mi"); alle sieben = "Alle Tage"; keiner = Platzhalter.
function summarizeWeekdays(days) {
    const sorted = [...days].sort((a, b) => a - b);
    if (sorted.length === 0) return 'Wochentage wählen';
    if (sorted.length === 7) return 'Alle Tage';
    const parts = [];
    let i = 0;
    while (i < sorted.length) {
        let j = i;
        while (j + 1 < sorted.length && sorted[j + 1] === sorted[j] + 1) j++;
        parts.push(j - i >= 2
            ? WEEKDAY_SHORT_NAMES[sorted[i]] + '-' + WEEKDAY_SHORT_NAMES[sorted[j]]
            : sorted.slice(i, j + 1).map(d => WEEKDAY_SHORT_NAMES[d]).join(', '));
        i = j + 1;
    }
    return parts.join(', ');
}

// Dropdown mit Haekchen fuer die Wochentage eines Tarif-Zeitfensters (mehrere Tage auf einmal; fuer jeden
// gewaehlten Tag entsteht beim Hinzufuegen ein eigenes Fenster, siehe buildHtWindowEditor). Nutzt die
// Klassen/das Schliessverhalten der Geraeteauswahl (openIntegrationPicker). Mit Schnellwahl
// "Mo-Fr" / "Sa-So" / "Alle".
function buildWeekdayMultiPicker() {
    const wrapper = document.createElement('div');
    wrapper.className = 'integrationPicker weekdayPicker';

    const button = document.createElement('div');
    button.className = 'integrationPickerButton';
    button.setAttribute('role', 'button');
    button.tabIndex = 0;
    button.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            button.click();
        }
    });
    const buttonText = document.createElement('span');
    buttonText.className = 'integrationPickerButtonText';
    const buttonArrow = document.createElement('span');
    buttonArrow.className = 'integrationPickerButtonArrow';
    buttonArrow.textContent = '▾';
    button.append(buttonText, buttonArrow);
    wrapper.appendChild(button);

    const panel = document.createElement('div');
    panel.className = 'integrationPickerPanel';
    panel.hidden = true;
    wrapper.appendChild(panel);

    const selected = new Set();
    const checkboxes = [];

    function sync() {
        buttonText.textContent = summarizeWeekdays(selected);
        checkboxes.forEach((cb, day) => { cb.checked = selected.has(day); });
        button.classList.remove('configFieldError');
    }

    const shortcuts = document.createElement('div');
    shortcuts.className = 'weekdayPickerShortcuts';
    for (const [label, days] of [['Mo-Fr', [0, 1, 2, 3, 4]], ['Sa-So', [5, 6]], ['Alle', [0, 1, 2, 3, 4, 5, 6]]]) {
        const shortcut = document.createElement('button');
        shortcut.type = 'button';
        shortcut.className = 'weekdayPickerShortcut';
        shortcut.textContent = label;
        shortcut.addEventListener('click', () => {
            selected.clear();
            days.forEach(d => selected.add(d));
            sync();
        });
        shortcuts.appendChild(shortcut);
    }
    panel.appendChild(shortcuts);

    const list = document.createElement('div');
    list.className = 'integrationPickerList';
    WEEKDAY_NAMES.forEach((name, day) => {
        const optionLabel = document.createElement('label');
        optionLabel.className = 'integrationPickerOption';
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.addEventListener('change', () => {
            if (checkbox.checked) selected.add(day); else selected.delete(day);
            sync();
        });
        checkboxes[day] = checkbox;
        const text = document.createElement('span');
        text.textContent = name;
        optionLabel.append(checkbox, text);
        list.appendChild(optionLabel);
    });
    panel.appendChild(list);

    button.addEventListener('click', (event) => {
        event.stopPropagation();
        const wasOpen = !panel.hidden;
        closeOpenIntegrationPicker();
        if (wasOpen) return;
        panel.hidden = false;
        openIntegrationPicker = {wrapper, panel};
    });

    sync();
    return {
        element: wrapper,
        getSelected: () => [...selected].sort((a, b) => a - b),
        // Hinzufuegen ohne gewaehlten Tag: Auswahl kurz rot markieren statt stumm zu ignorieren.
        markMissing: () => button.classList.add('configFieldError'),
    };
}

// Wochentag/Stundenfenster-Editor fuer Tarif-Zeitfenster - von 'ht_nt' und 'dynamic_variable'
// geteilt (je eigener configKey: electricityHtWindows bzw. electricityNetzentgeltWindows), da beide
// Tarifarten eigene, unabhaengige Zeitfenster brauchen koennen (unterschiedliche Vertraege).
// withTariff (nur Modul 3): jedes Fenster gehoert zusaetzlich zum Hoch- oder Niedertarif (Feld "tariff":
// 'ht' | 'nt'); ohne withTariff sind es reine Hochtarif-Fenster (kein tariff-Feld). Aeltere Modul-3-
// Eintraege ohne tariff gelten als Hochtarif.
function buildHtWindowEditor(configKey, emptyHint, {withTariff = false} = {}) {
    const wrap = document.createElement('div');
    wrap.className = 'htWindowEditor';

    const form = document.createElement('div');
    form.className = 'htWindowForm';
    const weekdayPicker = buildWeekdayMultiPicker();
    const fromSel = document.createElement('select');
    fromSel.className = 'sensorInput';
    // Auswahl in Viertelstunden: value = Minuten seit Mitternacht (Zeitfenster sind viertelstundengenau)
    const clockOption = (minutes) => {
        const o = document.createElement('option');
        o.value = String(minutes);
        o.textContent = htClockText(Math.floor(minutes / 60), minutes % 60) + ' Uhr';
        return o;
    };
    for (let m = 0; m < 1440; m += 15) fromSel.appendChild(clockOption(m));
    const toSel = document.createElement('select');
    toSel.className = 'sensorInput';
    // "bis" muss spaeter liegen als "von": die Auswahl beginnt eine Viertelstunde nach dem Startwert (Start 6 Uhr ->
    // bis ab 6:15 Uhr) und wird bei jeder Aenderung von "von" neu aufgebaut; eine bereits gewaehlte, noch gueltige
    // Endzeit bleibt erhalten. Fenster ueber Mitternacht gibt es damit nicht mehr - sie werden als zwei Fenster
    // (z.B. 22-24 Uhr und 0-6 Uhr des Folgetags) eingegeben.
    function refreshToOptions() {
        const fromMinutes = parseInt(fromSel.value, 10);
        const previous = parseInt(toSel.value, 10);
        toSel.innerHTML = '';
        for (let m = fromMinutes + 15; m <= 1440; m += 15) toSel.appendChild(clockOption(m));
        toSel.value = String(previous > fromMinutes ? previous : Math.min(fromMinutes + 60, 1440));
    }
    fromSel.addEventListener('change', refreshToOptions);
    refreshToOptions();
    const addBtn = document.createElement('button');
    addBtn.type = 'button';
    addBtn.className = 'htWindowAddButton';
    addBtn.textContent = 'Zeitraum hinzufügen';
    const lbl = (t) => {
        const s = document.createElement('span');
        s.className = 'htWindowFormLabel';
        s.textContent = t;
        return s;
    };
    let tariffSel = null;
    if (withTariff) {
        tariffSel = document.createElement('select');
        tariffSel.className = 'sensorInput';
        const placeholder = document.createElement('option');
        placeholder.value = '';
        placeholder.textContent = 'Tarifoption';
        placeholder.disabled = true;
        placeholder.selected = true;
        tariffSel.appendChild(placeholder);
        for (const [value, label] of [['nt', 'Niedertarif'], ['ht', 'Hochtarif']]) {
            const o = document.createElement('option');
            o.value = value;
            o.textContent = label;
            tariffSel.appendChild(o);
        }
        tariffSel.addEventListener('change', () => tariffSel.classList.remove('status-error'));
        form.append(weekdayPicker.element, lbl('von'), fromSel, lbl('bis'), toSel, lbl('gilt der'), tariffSel, addBtn);
    } else {
        form.append(weekdayPicker.element, lbl('von'), fromSel, lbl('bis'), toSel, addBtn);
    }
    wrap.appendChild(form);

    // Fehlermeldung, wenn ein neues Fenster ein bestehendes ueberschneidet (siehe htWindowsOverlap)
    const errorEl = document.createElement('p');
    errorEl.className = 'htWindowError';
    errorEl.hidden = true;
    wrap.appendChild(errorEl);
    const clearError = () => { errorEl.hidden = true; errorEl.textContent = ''; };
    form.addEventListener('change', clearError);

    const list = document.createElement('div');
    list.className = 'htWindowList';
    wrap.appendChild(list);

    function describeWindowTimes(w) {
        const tariffSuffix = withTariff ? `, ${w.tariff === 'nt' ? 'NT' : 'HT'}` : '';
        return `${htClockText(w.from, w.fromMinute || 0)} - ${htClockText(w.to, w.toMinute || 0)} Uhr${tariffSuffix}`;
    }

    function describeWindow(w) {
        return `${WEEKDAY_NAMES[w.weekday] || '?'}: ${describeWindowTimes(w)}`;
    }

    function render() {
        list.innerHTML = '';
        const windows = configData[configKey] || [];
        if (!windows.length) {
            const empty = document.createElement('p');
            empty.className = 'electricityHint';
            empty.textContent = emptyHint;
            list.appendChild(empty);
            return;
        }
        // Pro Wochentag ein Block (Montag bis Sonntag), darin nach Uhrzeit sortiert. Nur die Anzeige ist
        // sortiert - gespeichert bleibt die Eingabereihenfolge; idx verweist beim Loeschen auf den
        // gespeicherten Eintrag.
        const byDay = new Map();
        windows.forEach((w, idx) => {
            if (!byDay.has(w.weekday)) byDay.set(w.weekday, []);
            byDay.get(w.weekday).push({w, idx});
        });
        for (const weekday of [...byDay.keys()].sort((a, b) => a - b)) {
            const entries = byDay.get(weekday).sort((a, b) => htWindowStartMinutes(a.w) - htWindowStartMinutes(b.w) || htWindowEndMinutes(a.w) - htWindowEndMinutes(b.w));
            const dayRow = document.createElement('div');
            dayRow.className = 'htWindowDay';
            const dayLabel = document.createElement('span');
            dayLabel.className = 'htWindowDayLabel';
            dayLabel.textContent = WEEKDAY_NAMES[weekday] || '?';
            const chips = document.createElement('div');
            chips.className = 'htWindowDayChips';
            for (const {w, idx} of entries) {
                const chip = document.createElement('div');
                chip.className = 'htWindowChip';
                const text = document.createElement('span');
                text.textContent = describeWindowTimes(w);
                const del = document.createElement('button');
                del.type = 'button';
                del.className = 'htWindowDelete';
                del.title = `Zeitfenster ${describeWindow(w)} entfernen`;
                del.textContent = '🗑';
                del.addEventListener('click', () => {
                    configData[configKey].splice(idx, 1);
                    render();
                    autoSave();
                });
                chip.append(text, del);
                chips.appendChild(chip);
            }
            dayRow.append(dayLabel, chips);
            list.appendChild(dayRow);
        }
    }

    addBtn.addEventListener('click', () => {
        const days = weekdayPicker.getSelected();
        if (days.length === 0) {
            weekdayPicker.markMissing();
            return;
        }
        const fromTotal = parseInt(fromSel.value, 10);
        const toTotal = parseInt(toSel.value, 10);
        if (toTotal === fromTotal) return;
        const from = Math.floor(fromTotal / 60), fromMinute = fromTotal % 60;
        const to = Math.floor(toTotal / 60), toMinute = toTotal % 60;
        let tariff = null;
        if (tariffSel) {
            if (!tariffSel.value) {
                // ohne Tarifoption kein Fenster - Auswahlfeld kurz hervorheben statt stumm zu ignorieren
                tariffSel.focus();
                tariffSel.classList.add('status-error');
                return;
            }
            tariffSel.classList.remove('status-error');
            tariff = tariffSel.value;
        }
        // Ein Fenster je gewaehltem Tag (gleiche Uhrzeiten/gleicher Tarif) - das Datenmodell bleibt
        // unveraendert. Alles oder nichts: ueberschneidet sich auch nur ein Tag, wird keiner hinzugefuegt.
        const newWindows = days.map(weekday => {
            const w = {weekday, from, to};
            // Minuten nur speichern, wenn sie nicht 0 sind: ganzstuendige Fenster sehen exakt aus wie bisher (Bestandskunden/aeltere Add-on-Staende)
            if (fromMinute) w.fromMinute = fromMinute;
            if (toMinute) w.toMinute = toMinute;
            if (tariff) w.tariff = tariff;
            return w;
        });
        configData[configKey] = configData[configKey] || [];
        for (const w of newWindows) {
            const conflict = configData[configKey].find(existing => htWindowsOverlap(existing, w));
            if (conflict) {
                errorEl.textContent = `Dieses Zeitfenster überschneidet sich mit "${describeWindow(conflict)}". Zeitfenster dürfen sich nicht überschneiden - passe Tage bzw. von/bis an oder entferne das andere Fenster zuerst.${newWindows.length > 1 ? ' Es wurde kein Zeitfenster hinzugefügt.' : ''}`;
                errorEl.hidden = false;
                return;
            }
        }
        clearError();
        configData[configKey].push(...newWindows);
        render();
        autoSave();
    });

    render();
    return wrap;
}

// Quartals-Checkboxen fuer 'dynamic_variable' (§14a Modul 3) - in welchen Kalenderquartalen das
// variable Netzentgelt gilt (sonst durchgehend der Standardtarif). Kalenderquartale, LOKALE Zeit
// (siehe compute_price_buy_array in app.py: quarter = (month - 1) // 3 + 1).
function buildNetzentgeltQuarterField() {
    const wrap = document.createElement('div');

    const hint = document.createElement('p');
    hint.className = 'electricityHint';
    hint.textContent = 'In diesen Quartalen gilt das variable Netzentgelt (Hoch-/Niedertarif); in den übrigen Quartalen gilt durchgehend der Standardtarif.';
    wrap.appendChild(hint);

    const list = document.createElement('div');
    list.className = 'quarterCheckboxRow';
    const quarters = configData['electricityNetzentgeltQuarters'] || [];
    for (let q = 1; q <= 4; q++) {
        const label = document.createElement('label');
        label.className = 'quarterCheckboxItem';
        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.checked = quarters.includes(q);
        cb.addEventListener('change', () => {
            const current = new Set(configData['electricityNetzentgeltQuarters'] || []);
            if (cb.checked) current.add(q); else current.delete(q);
            configData['electricityNetzentgeltQuarters'] = Array.from(current).sort((a, b) => a - b);
            autoSave();
        });
        label.append(cb, document.createTextNode(q + '. Quartal'));
        list.appendChild(label);
    }
    wrap.appendChild(list);
    return wrap;
}

// Netzbetreiber-Auswahl fuer Modul 3 (siehe grid_fees.py): fuellt Netzentgelte, Zeitfenster und Quartale aus.
// Die drei Modul-3-Werte der Konfiguration sind Gesamtpreise, deshalb: Netzentgelt aus der Datenbank
// (electricityGridFeeCent) + uebrige Preisbestandteile des Nutzers (electricityNetzentgeltOtherCent).
// gridFeeState ueberlebt das Neuzeichnen der Tarif-Felder.
const gridFeeState = {pending: null, message: null, operators: null};
const GRID_FEE_TARIFF_KEYS = {
    ht: 'electricityNetzentgeltHtCent', st: 'electricityNetzentgeltStandardCent', nt: 'electricityNetzentgeltNtCent',
};

// Modus 'fixed_variable': die reinen Netzentgelte je Tarifstufe, ohne uebrige Preisbestandteile
const MODUL3_FEE_KEYS = {
    ht: 'electricityModul3HtCent', st: 'electricityModul3StandardCent', nt: 'electricityModul3NtCent',
};

function setModul3Fees(fees) {
    for (const [tariff, key] of Object.entries(MODUL3_FEE_KEYS)) {
        configData[key] = fees[tariff];
        markConfigFieldTouched(key);
    }
}

function setGridFeeTotals() {
    const fees = configData['electricityGridFeeCent'];
    const other = configData['electricityNetzentgeltOtherCent'];
    if (!fees || other === null || other === undefined) return false;
    for (const [tariff, key] of Object.entries(GRID_FEE_TARIFF_KEYS)) {
        configData[key] = Math.round((fees[tariff] + other) * 100) / 100;
        markConfigFieldTouched(key);
    }
    return true;
}

function applyGridFees(data) {
    const fmt = (v) => (v === null || v === undefined || v === '') ? '–' : Number(v).toLocaleString('de-DE', {minimumFractionDigits: 2});
    const fixedMode = configData['electricityTariffMode'] === 'fixed_variable';
    const keys = fixedMode ? MODUL3_FEE_KEYS : GRID_FEE_TARIFF_KEYS;
    const before = Object.fromEntries(Object.entries(keys).map(([t, key]) => [t, configData[key]]));
    configData['electricityGridOperatorId'] = data.operator.id;
    configData['electricityGridOperatorName'] = data.operator.name;
    configData['electricityGridOperatorYear'] = data.operator.year;
    configData['electricityGridFeeCent'] = data.fees;
    configData['electricityNetzentgeltWindows'] = data.windows;
    configData['electricityNetzentgeltQuarters'] = data.quarters;
    setModul3Fees(data.fees);
    setGridFeeTotals();
    gridFeeState.pending = null;
    const times = (tariff) => data.windows.filter(w => w.weekday === 0 && w.tariff === tariff)
        .map(w => `${htClockText(w.from, w.fromMinute || 0)}-${htClockText(w.to, w.toMinute || 0)}`).join(', ') || '–';
    const line = (label, tariff) => fixedMode
        ? `${label}: ${fmt(data.fees[tariff])} ct/kWh Netzentgelt (vorher ${fmt(before[tariff])})`
        : `${label}: ${fmt(data.fees[tariff])} Netzentgelt + ${fmt(configData['electricityNetzentgeltOtherCent'])} übrige = `
            + `${fmt(configData[keys[tariff]])} ct/kWh (vorher ${fmt(before[tariff])})`;
    gridFeeState.message = {
        title: `Werte ${data.operator.year} von ${data.operator.name} übernommen. Bitte prüfen:`,
        lines: [line('Niedertarif', 'nt'), line('Standardtarif', 'st'), line('Hochtarif', 'ht'),
            `Zeitfenster Niedertarif: ${times('nt')}`, `Zeitfenster Hochtarif: ${times('ht')}`,
            `Quartale: ${data.quarters.map(q => 'Q' + q).join(', ')}`,
            ...data.warnings.map(w => '⚠ ' + w)],
        url: data.url,
    };
}

function buildGridOperatorPanel(rerender, {withOther = true} = {}) {
    const wrap = document.createElement('div');
    const el = (tag, className, text) => {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    };
    const button = (text, onClick) => {
        const node = el('button', 'htWindowAddButton', text);
        node.type = 'button';
        node.addEventListener('click', onClick);
        return node;
    };
    const status = el('p', 'electricityHint');
    status.hidden = true;
    const say = (text) => { status.textContent = text; status.hidden = !text; };
    const hasOther = () => typeof configData['electricityNetzentgeltOtherCent'] === 'number';

    async function fetchFees(id) {
        say('Ruft die Werte ab …');
        let data;
        try {
            data = await getJson(insideHomeAssistant + '/electricity/grid-operators/' + encodeURIComponent(id));
        } catch (err) {
            console.log(err);
            data = {ok: false, error: 'Werte konnten nicht abgerufen werden. Bitte später erneut versuchen.'};
        }
        if (!data.ok) {
            say(data.error);
            return;
        }
        if (!withOther || hasOther()) {
            applyGridFees(data);
        } else {
            gridFeeState.pending = data;
            gridFeeState.message = null;
        }
        rerender();
    }

    const operatorId = configData['electricityGridOperatorId'];
    const savedYear = configData['electricityGridOperatorYear'];
    const year = new Date().getFullYear();

    if (operatorId && savedYear < year) {
        const ask = el('div', 'gridFeeYearPrompt');
        ask.appendChild(el('strong', null, `Neues Jahr: Netzentgelte für ${year} bestätigen`));
        ask.appendChild(el('p', 'electricityHint', `Deine Werte stammen aus ${savedYear}. Rufe die neuen Werte ab oder bestätige die bisherigen. ${withOther ? 'Prüfe auch die übrigen Preisbestandteile, Umlagen und Steuern können sich ebenfalls ändern.' : 'Prüfe auch deinen festen Preis.'}`));
        ask.append(
            button(`Werte ${year} abrufen und übernehmen`, () => fetchFees(operatorId)),
            button('Bisherige Werte bestätigen', () => {
                configData['electricityGridOperatorYear'] = year;
                gridFeeState.message = null;
                rerender();
            }));
        wrap.appendChild(ask);
    }

    wrap.appendChild(el('p', 'electricityHint', 'Netzbetreiber wählen: Netzentgelte (inkl. MwSt.), Zeitfenster und Quartale werden automatisch ausgefüllt. Du findest ihn auf deiner Stromrechnung oder über vnbdigital.de. Nicht dabei? Dann trag die Werte unten von Hand ein.'));
    const search = el('input', 'sensorInput gridOperatorSearch');
    search.type = 'search';
    search.placeholder = 'Netzbetreiber oder Ort suchen …';
    search.value = gridFeeState.pending ? gridFeeState.pending.operator.name : (configData['electricityGridOperatorName'] || '');
    const results = el('div', 'gridOperatorResults');
    results.hidden = true;
    wrap.append(search, results, status);

    async function showResults() {
        if (!gridFeeState.operators) {
            say('Lädt die Netzbetreiber …');
            try {
                const data = await getJson(insideHomeAssistant + '/electricity/grid-operators');
                if (!data.ok) {
                    say(data.error);
                    return;
                }
                gridFeeState.operators = data.operators;
                say('');
            } catch (err) {
                console.log(err);
                say('Netzbetreiber konnten nicht geladen werden. Bitte später erneut versuchen.');
                return;
            }
        }
        // Nach einer Auswahl steht der Name im Feld - dann wieder alle anbieten
        const typed = search.value === configData['electricityGridOperatorName'] ? '' : search.value;
        const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
        const hits = gridFeeState.operators.filter(o => words.every(w => `${o.name} ${o.place}`.toLowerCase().includes(w)));
        results.replaceChildren(...hits.slice(0, 30).map(o => {
            const item = el('button', 'gridOperatorResult', o.place ? `${o.name} (${o.place})` : o.name);
            item.type = 'button';
            item.addEventListener('click', () => {
                search.value = o.name;
                results.hidden = true;
                fetchFees(o.id);
            });
            return item;
        }));
        if (!hits.length) results.appendChild(el('p', 'electricityHint', 'Kein Treffer.'));
        if (hits.length > 30) results.appendChild(el('p', 'electricityHint', `${hits.length - 30} weitere, bitte genauer suchen.`));
        results.hidden = false;
    }
    search.addEventListener('focus', showResults);
    search.addEventListener('input', showResults);
    // die Suchfeld-Events sollen nicht die Pruefzeilen (Boersenpreis-Abruf) ausloesen
    for (const name of ['input', 'change']) search.addEventListener(name, (e) => e.stopPropagation());

    const otherField = buildConfigNumberField({
        label: 'Übrige Preisbestandteile (brutto)',
        tooltip: 'Alles, was außer dem Netzentgelt zum Börsenpreis dazukommt: Stromsteuer, Konzessionsabgabe, Umlagen, Lieferantenmarge und Mehrwertsteuer. Wird auf das Netzentgelt jeder Tarifstufe addiert.',
        id: 'electricity_netzentgelt_other_cent', configKey: 'electricityNetzentgeltOtherCent', placeholder: 'z.B. 10', step: '0.01', unit: 'ct/kWh',
    });
    otherField.querySelector('input').addEventListener('change', () => {
        if (!hasOther()) return;
        if (gridFeeState.pending) applyGridFees(gridFeeState.pending);
        else if (!setGridFeeTotals()) return;
        rerender();
    });
    if (withOther) wrap.appendChild(otherField);

    if (gridFeeState.pending) {
        wrap.appendChild(el('p', 'electricityHint', 'Trag jetzt noch die übrigen Preisbestandteile ein, dann werden die Werte übernommen.'));
    }
    if (gridFeeState.message) {
        const box = el('div', 'gridFeeResult');
        box.appendChild(el('strong', null, gridFeeState.message.title));
        const list = el('ul');
        list.append(...gridFeeState.message.lines.map(text => el('li', null, text)));
        box.appendChild(list);
        if (gridFeeState.message.url) {
            const link = el('a', null, 'Preisblatt öffnen (Preise dort ohne MwSt.)');
            Object.assign(link, {href: gridFeeState.message.url, target: '_blank', rel: 'noopener'});
            box.appendChild(link);
        }
        wrap.appendChild(box);
    }
    if (operatorId) {
        wrap.appendChild(button('Netzbetreiber entfernen', () => {
            configData['electricityGridOperatorId'] = '';
            configData['electricityGridOperatorName'] = '';
            configData['electricityGridOperatorYear'] = null;
            configData['electricityGridFeeCent'] = null;
            gridFeeState.pending = null;
            gridFeeState.message = null;
            rerender();
        }));
    }
    const source = el('p', 'electricityHint', 'Quelle: ');
    const sourceLink = el('a', null, 'Par14a-Database (the78mole), CC BY 4.0');
    Object.assign(sourceLink, {href: 'https://github.com/the78mole/Par14a-Database', target: '_blank', rel: 'noopener'});
    source.append(sourceLink, ' - Community-Daten, bitte prüfen.');
    wrap.appendChild(source);
    return wrap;
}

// Pruefzeilen fuer den Modus "Dynamischer Tarif + variable Netzentgelte" (Modul 3): hinter jedem der drei
// Preisbestandteil-Felder (fields = {nt, ht, standard}, je das von buildConfigNumberField gelieferte Element)
// steht der Gesamtpreis einer passenden Stunde von heute - laufende Stunde, sonst die naechste, sonst die
// zuletzt zurueckliegende dieser Tarifstufe (siehe /electricity/variable-tariff-preview) - jeweils eine
// Viertelstunde (die Boerse liefert 15-Minuten-Preise). Die Werte kommen live aus den Eingabefeldern
// (auch waehrend des Tippens), Zeitfenster/Quartale aus configData.
function buildNetzentgeltTariffPreviews(fields) {
    const lines = {};
    for (const [tariff, fieldEl] of Object.entries(fields)) {
        const line = document.createElement('div');
        line.className = 'electricityTariffPreviewLine';
        const cells = fieldEl.querySelectorAll('td');
        (cells[cells.length - 1] || fieldEl).appendChild(line);
        lines[tariff] = line;
    }
    const inputIds = {
        nt: 'electricity_netzentgelt_nt_cent',
        ht: 'electricity_netzentgelt_ht_cent',
        standard: 'electricity_netzentgelt_standard_cent',
    };
    const fmt = (n) => Number(n).toLocaleString('de-DE', {minimumFractionDigits: 2, maximumFractionDigits: 2});
    let debounceTimer = null;
    let requestCounter = 0;

    function describe(tariff, info) {
        if (!info) return '';
        if (info.status === 'quarter_inactive') return 'gilt im aktuellen Quartal nicht';
        if (info.status === 'no_window') return tariff === 'standard' ? 'heute keine Viertelstunde im Standardtarif' : 'heute kein Zeitfenster';
        if (info.status === 'no_spot') return 'Börsenpreis für diese Viertelstunde nicht abrufbar';
        const clock = (minutes) => String(Math.floor(minutes / 60) % 24).padStart(2, '0') + ':' + String(minutes % 60).padStart(2, '0');
        const prefix = (info.start !== undefined ? 'heute ' + clock(info.start) + '-' + clock(info.end) : 'heute ' + info.start_hour + '-' + info.end_hour) + ' Uhr: ';
        // Börse brutto UND netto: andere Apps (z.B. Tibber) zeigen den Spotpreis netto, die Summe rechnet mit brutto.
        const spot = 'Börse ' + fmt(info.spot_ct) + ' brutto (' + fmt(info.spot_ct_netto) + ' netto)';
        if (info.fixed_ct === null || info.fixed_ct === undefined) {
            return prefix + spot + ' ct/kWh - Fixe Preisbestandteile eintragen für den Gesamtpreis';
        }
        return prefix + 'Fix ' + fmt(info.fixed_ct) + ' + ' + spot + ' = ' + fmt(info.total_ct) + ' ct/kWh';
    }

    async function refresh() {
        const ticket = ++requestCounter;
        const centValue = (tariff) => {
            const el = document.getElementById(inputIds[tariff]);
            const parsed = parseFloat(el ? el.value : '');
            return isNaN(parsed) ? null : parsed;
        };
        let result;
        try {
            result = await postJson(insideHomeAssistant + '/electricity/variable-tariff-preview', {
                nt_ct: centValue('nt'),
                ht_ct: centValue('ht'),
                standard_ct: centValue('standard'),
                windows: configData['electricityNetzentgeltWindows'] || [],
                quarters: configData['electricityNetzentgeltQuarters'] || [],
            });
        } catch (e) {
            console.log(e);
            result = {ok: false};
        }
        if (ticket !== requestCounter) return;  // eine neuere Anfrage ist unterwegs/fertig
        for (const [tariff, line] of Object.entries(lines)) {
            line.textContent = result.ok
                ? describe(tariff, (result.tariffs || {})[tariff])
                : 'Börsenpreis ist derzeit nicht abrufbar. Bitte später erneut prüfen.';
        }
    }

    function scheduleRefresh() {
        if (debounceTimer) clearTimeout(debounceTimer);
        debounceTimer = setTimeout(refresh, 600);
    }

    return {refresh, scheduleRefresh};
}

// Pruefzeile fuer den dynamischen Stromtarif. getSurcharge() liefert den aktuell im Feld
// stehenden fixen Anteil in Cent (live, auch waehrend des Tippens) oder null. Ruft
// /electricity/price-preview ab und zeigt NUR den Gesamtpreis (Boerse + fixer Anteil) der
// aktuellen Viertelstunde.
function buildElectricityPricePreview(getSurcharge) {
    const box = document.createElement('div');
    box.className = 'electricityPricePreview';
    let debounceTimer = null;
    let state = null;            // null | 'loading' | Antwortobjekt

    const fmt = (n, d = 1) => Number(n).toLocaleString('de-DE', {minimumFractionDigits: d, maximumFractionDigits: d});
    const hhmm = (iso) => {
        const t = new Date(iso);
        return String(t.getHours()).padStart(2, '0') + ':' + String(t.getMinutes()).padStart(2, '0');
    };

    function render() {
        box.innerHTML = '';
        if (getSurcharge() === null) {
            const h = document.createElement('p');
            h.className = 'electricityHint';
            h.textContent = 'Sobald du den fixen Anteil einträgst, erscheint hier der aktuelle Gesamtstrompreis zum Prüfen.';
            box.appendChild(h);
            return;
        }

        const title = document.createElement('div');
        title.className = 'electricityPricePreviewTitle';
        title.textContent = 'Aktueller Gesamtstrompreis (Börse + fixer Anteil)';
        box.appendChild(title);

        if (state === 'loading') {
            const p = document.createElement('p');
            p.className = 'electricityHint';
            p.textContent = 'Börsenpreis wird abgerufen …';
            box.appendChild(p);
            return;
        }
        if (!state || !state.ok) {
            const p = document.createElement('p');
            p.className = 'electricityHint';
            p.textContent = (state && state.reason === 'no_spot')
                ? 'Börsenpreis ist derzeit nicht abrufbar. Bitte später erneut prüfen.'
                : 'Der Gesamtpreis konnte nicht berechnet werden.';
            box.appendChild(p);
            return;
        }

        const now = document.createElement('div');
        now.className = 'electricityPriceNow';
        const label = document.createElement('span');
        label.className = 'electricityPriceNowLabel';
        label.textContent = 'Viertelstunde ab ' + hhmm(state.hour.start) + ' Uhr';
        const value = document.createElement('span');
        value.className = 'electricityPriceNowValue';
        value.textContent = fmt(state.hour.total_ct, 1) + ' ct/kWh';
        now.append(label, value);
        box.appendChild(now);

        // Netto UND Brutto zeigen: andere Anbieter (z.B. Tibber) weisen ihren "Spotpreis" netto aus,
        // waehrend dieses Addon brutto (inkl. 19% USt., siehe
        // SPOT_VAT_FACTOR in app.py) rechnet - ein reiner Brutto-Wert liess den Boersenpreis im
        // Vergleich mit anderen Apps faelschlich viel zu hoch wirken (Nutzer-Feedback).
        const foot = document.createElement('p');
        foot.className = 'electricityPricePreviewFoot';
        foot.textContent = 'Börse ' + fmt(state.spot_ct_netto, 2) + ' ct (Netto, ' + fmt(state.spot_ct, 2) + ' ct Brutto) + fixer Anteil ' + fmt(state.surcharge_ct, 2)
            + ' ct. Stand ' + new Date(state.generated_at).toLocaleTimeString('de-DE') + '.';
        box.appendChild(foot);
    }

    async function refresh() {
        const s = getSurcharge();
        if (s === null) { state = null; render(); return; }
        state = 'loading';
        render();
        try {
            state = await getJson(insideHomeAssistant + '/electricity/price-preview?surcharge_ct=' + encodeURIComponent(s));
        } catch (e) {
            console.log(e);
            state = {ok: false};
        }
        render();
    }

    function scheduleRefresh() {
        if (debounceTimer) clearTimeout(debounceTimer);
        debounceTimer = setTimeout(refresh, 600);
    }

    render();
    return {element: box, refresh, scheduleRefresh};
}

// true, wenn als einziges Geraet das Demo-Geraet gewaehlt ist.
function isDemoOnlySelection(ids) {
    return (ids || []).length === 1 && ids[0] === DEMO_INTEGRATION_ID;
}

let expandHeatingRodSectionOnce = false;
function renderIntegrationSections() {
    const container = document.getElementById('deviceSections');
    container.innerHTML = '';
    const integrationMappings = configData["integrationMappings"] || {};
    // Ein Demo-Geraet an der Waermepumpe wuerde mit aktivem Heizstab nur deaktiviert dastehen und liesse sich nicht mehr loeschen -
    // deshalb wird es dann gleich entfernt (und nach dem Aufbau gespeichert).
    let removedDemoHeatpump = false;
    if (isHeatingRodActive() && isDemoSelection(integrationMappings['waermepumpe'] || [])) {
        integrationMappings['waermepumpe'] = [];
        configData['integrationMappings'] = integrationMappings;
        removedDemoHeatpump = true;
    }

    for (const section of INTEGRATION_SECTIONS) {
        const sectionDiv = document.createElement('div');
        sectionDiv.className = 'integrationSection';
        // Fuer scrollToIntegrationSection (Konfigurations-Warnungen/fehlgeschlagene Aktionen) - die
        // Heading-Zeile selbst hat keine eigene id, nur bodyDiv ('section_body_'+key).
        sectionDiv.dataset.sectionKey = section.key;

        const currentIds = integrationMappings[section.key] || [];
        currentIntegrationSelections[section.key] = currentIds;
        // Waermepumpe bei aktivem Heizstab bzw. Heizstab bei ausgeschaltetem Schalter: grau, ohne Details (Werte bleiben erhalten).
        const sectionDisabledNote = sectionDisabledNoteFor(section.key, currentIds);
        const sectionDisabled = sectionDisabledNote !== '';
        let expanded = !sectionDisabled && !isSectionComplete(section, currentIds);
        // Heizstab-Schalter gerade eingeschaltet, aber noch nicht (vollstaendig) eingerichtet: Kachel aufklappen (siehe buildHeatingRodModeToggle).
        if (section.key === 'heizstab' && expandHeatingRodSectionOnce) {
            expandHeatingRodSectionOnce = false;
            if (!sectionDisabled && (currentIds.length === 0 || !isSectionComplete(section, currentIds))) expanded = true;
        }

        const heading = document.createElement('div');
        heading.className = 'integrationHeading' + (sectionDisabled ? ' integrationHeadingDisabled' : '');
        const headingRow = document.createElement('div');
        headingRow.className = 'integrationHeadingRow';

        const toggleButton = document.createElement('button');
        toggleButton.type = 'button';
        toggleButton.className = 'sectionToggleButton';
        toggleButton.setAttribute('aria-label', 'Ein-/ausklappen');
        toggleButton.textContent = '▾';
        headingRow.appendChild(toggleButton);

        const headingTitle = document.createElement('h2');
        headingTitle.textContent = section.label + sectionDisabledNote;
        headingRow.appendChild(headingTitle);
        if (section.description) {
            headingRow.appendChild(buildTooltip(section.description));
        }
        heading.appendChild(headingRow);

        const bodyDiv = document.createElement('div');
        bodyDiv.id = 'section_body_' + section.key;
        watchForErrorsToExpand(bodyDiv, () => {
            if (!expanded) {
                expanded = true;
                updateBodyVisibility();
            }
        });

        // Der Geraete-Dropdown (picker) wird VOR updateBodyVisibility definiert, damit dessen
        // Sichtbarkeit von Anfang an mitgesteuert werden kann.
        const picker = buildIntegrationPicker(section, currentIds, (selectedIds) => {
            const previousIds = currentIntegrationSelections[section.key];
            const wasEmpty = previousIds.length === 0;
            // Demo->echtes Geraet zaehlt wie "vorher leer" - der Nutzer muss die neuen Sensorfelder
            // ja jetzt erst ausfuellen, genau wie bei einer erstmaligen Auswahl.
            const wasDemo = previousIds.length === 1 && previousIds[0] === DEMO_INTEGRATION_ID;
            const becameReal = !(selectedIds.length === 1 && selectedIds[0] === DEMO_INTEGRATION_ID);
            currentIntegrationSelections[section.key] = selectedIds;
            // Neueinrichtung einer Waermepumpe: "Warmwasserbereitung aktiviert" und "Heizung aktiviert" starten mit "An".
            if (section.key === 'waermepumpe' && becameReal && (wasEmpty || wasDemo)) {
                configData['sensorMappings'] = configData['sensorMappings'] || {};
                for (const staticKey of ['heatpump_dhw_activated', 'heatpump_heating_activated']) {
                    if (!configData['sensorMappings'][staticKey]) configData['sensorMappings'][staticKey] = STATIC_SENSOR_ON;
                }
            }
            if (selectedIds.length > 0) {
                renderSectionBody(bodyDiv, section, selectedIds, wasEmpty || (wasDemo && becameReal));
                if (wasEmpty || (wasDemo && becameReal)) expanded = true;
            } else {
                bodyDiv.innerHTML = '';
            }
            updateBodyVisibility();
            if (section.key === 'heizstab') {
                // Ein Heizstab-Geraet (oder dessen Entfernen) entscheidet, ob Heizstab oder Waermepumpe aktiv ist: alle Kacheln neu aufbauen.
                autoSave().then(rerenderIntegrationSectionsKeepingScroll);
            } else {
                autoSave();
            }
        });
        // Heizstab: Dropdown steht im aufklappbaren Bereich unter dem Schalter (siehe unten), nicht in der Ueberschrift.
        if (section.key !== 'heizstab') heading.appendChild(picker);

        // Der Aufklapp-Pfeil (toggleButton) allein ist zu unauffaellig, um als Einblenden-Aktion
        // gefunden zu werden - dieser zusaetzliche, deutlich sichtbarere Text-Button uebernimmt das
        // Einblenden; Ausblenden bleibt wie gehabt allein Aufgabe des Pfeils. Nur sichtbar, wenn
        // eingeklappt UND ueberhaupt ein Geraet gewaehlt ist (sonst gibt es nichts einzublenden).
        const showDetailsButton = document.createElement('button');
        showDetailsButton.type = 'button';
        showDetailsButton.className = 'sectionShowDetailsButton';
        showDetailsButton.textContent = 'Details einblenden';
        showDetailsButton.addEventListener('click', () => {
            expanded = true;
            updateBodyVisibility();
        });

        function updateBodyVisibility() {
            const hasSelection = currentIntegrationSelections[section.key].length > 0;
            // Mit eingerichtetem Demo-Geraet bleibt die Kachel immer ausgeklappt (kein Einklappen, kein "Details einblenden").
            const demoOnly = !sectionDisabled && hasSelection && isDemoOnlySelection(currentIntegrationSelections[section.key]);
            if (demoOnly) {
                expanded = true;
                bodyDiv.style.display = '';
                picker.style.display = '';
                toggleButton.classList.remove('collapsed');
                toggleButton.disabled = true;
                showDetailsButton.style.display = 'none';
                return;
            }
            bodyDiv.style.display = (hasSelection && expanded && !sectionDisabled) ? '' : 'none';
            // Eingeklappt (expanded=false) zeigt NUR die Ueberschriften-Zeile - der Geraete-Dropdown
            // blendet sich mit aus, nicht nur die Sensor-Zuordnungsfelder darunter. Einklappen ist
            // erst moeglich, wenn schon ein Geraet gewaehlt ist (toggleButton.disabled unten), das
            // Ausblenden des Dropdowns kann die Erstauswahl also nie versperren: solange KEIN Geraet
            // gewaehlt ist, bleibt der Dropdown immer sichtbar (eine noch leere Kachel gilt via
            // isSectionComplete als "vollstaendig" -> expanded=false, Pfeil disabled, kein
            // "Details einblenden" - ohne diese Ausnahme koennte man dort nie ein Geraet auswaehlen).
            // Deaktivierte Waermepumpe: keine Details und keine Geraeteauswahl; der deaktivierte Heizstab behaelt seine Geraeteauswahl
            // (zum Entfernen) und den Schalter "Wärmepumpe steuern" darueber.
            // Heizstab-Kachel: eingeklappt bleibt nur der Schalter "Heizstab steuern" sichtbar; der Geraete-Dropdown
            // (auch "nicht vorhanden") liegt im aufklappbaren Bereich, Pfeil und "Details einblenden" sind immer aktiv.
            const isRodSection = section.key === 'heizstab';
            if (isRodSection) {
                picker.style.display = expanded ? '' : 'none';
                toggleButton.classList.toggle('collapsed', !expanded);
                toggleButton.disabled = false;
                showDetailsButton.style.display = expanded ? 'none' : '';
                return;
            }
            picker.style.display = sectionDisabled ? 'none' : ((expanded || !hasSelection) ? '' : 'none');
            toggleButton.classList.toggle('collapsed', !expanded);
            toggleButton.disabled = !hasSelection || sectionDisabled;
            showDetailsButton.style.display = (hasSelection && !expanded && !sectionDisabled) ? '' : 'none';
        }

        if (currentIds.length > 0 && !sectionDisabled) {
            renderSectionBody(bodyDiv, section, currentIds);
            // Ein nie bestaetigtes Default-Feld (siehe isUnconfirmedDefault) haelt die Kachel offen,
            // damit der Nutzer den Wert bewusst prueft statt ihn eingeklappt zu uebersehen.
            if (bodyDiv.querySelector('.configFieldUnconfirmed')) expanded = true;
        }
        updateBodyVisibility();

        toggleButton.addEventListener('click', () => {
            expanded = !expanded;
            updateBodyVisibility();
        });

        sectionDiv.appendChild(heading);
        // Schalter "Heizstab steuern" direkt unter der Ueberschrift - auch bei eingeklappter Kachel und ohne gewaehltes Geraet sichtbar
        // (siehe buildHeatingRodModeToggle).
        if (section.key === 'heizstab') sectionDiv.appendChild(buildHeatingRodModeToggle());
        sectionDiv.appendChild(showDetailsButton);
        if (section.key === 'heizstab') sectionDiv.appendChild(picker);
        sectionDiv.appendChild(bodyDiv);

        container.appendChild(sectionDiv);
    }
    if (removedDemoHeatpump) autoSave();
}

function renderNotificationSection() {
    const container = document.getElementById('notificationSection');
    container.innerHTML = '';

    const sectionDiv = document.createElement('div');
    sectionDiv.className = 'integrationSection';
    // Fuer scrollToIntegrationSection (siehe renderDeviceNav) - kein eigenes bodyDiv/Toggle wie bei
    // den Geraetekacheln, deshalb wird beim Scrollen dorthin nichts aufgeklappt, nur gescrollt.
    sectionDiv.dataset.sectionKey = 'benachrichtigungen';

    const heading = document.createElement('div');
    heading.className = 'integrationHeading';
    const headingTitle = document.createElement('h2');
    headingTitle.textContent = 'Benachrichtigungen';
    heading.appendChild(headingTitle);
    sectionDiv.appendChild(heading);

    const phoneRow = document.createElement('tr');
    const phoneKeyCell = document.createElement('td');
    phoneKeyCell.textContent = 'Handy';
    phoneKeyCell.appendChild(buildTooltip('Das Handy (Home-Assistant-Mobile-App-Integration), an das shyft-power Benachrichtigungen schicken soll.'));
    const phoneValueCell = document.createElement('td');
    const phoneSelect = document.createElement('select');
    phoneSelect.id = 'notificationPhone';
    phoneSelect.className = 'sensorInput';

    const currentPhone = (configData["notificationTargets"] || {})['phone'] || '';
    const emptyOption = document.createElement('option');
    emptyOption.value = '';
    emptyOption.textContent = '– kein Handy ausgewählt –';
    phoneSelect.appendChild(emptyOption);

    let currentPhoneFound = false;
    for (const target of notificationTargetOptions) {
        const option = document.createElement('option');
        option.value = target.service;
        option.textContent = target.label;
        if (target.service === currentPhone) {
            currentPhoneFound = true;
        }
        phoneSelect.appendChild(option);
    }
    // keep a previously configured target selectable even if it's currently not reported by HA
    // (e.g. app temporarily offline), instead of silently discarding it on the next save
    if (currentPhone && !currentPhoneFound) {
        const staleOption = document.createElement('option');
        staleOption.value = currentPhone;
        staleOption.textContent = currentPhone + ' (nicht gefunden)';
        phoneSelect.appendChild(staleOption);
    }
    phoneSelect.value = currentPhone;
    phoneSelect.addEventListener('change', autoSave);

    phoneValueCell.appendChild(phoneSelect);
    phoneRow.appendChild(phoneKeyCell);
    phoneRow.appendChild(phoneValueCell);

    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    tbody.appendChild(phoneRow);
    table.appendChild(tbody);
    sectionDiv.appendChild(table);

    const notifyHeading = document.createElement('div');
    // Wie die "Steuerung"-Ueberschrift, aber ohne den Trennstrich darueber (Nutzerwunsch) - hier
    // trennt schon die Handy-Auswahl-Tabelle sichtbar genug ab.
    notifyHeading.className = 'sectionSubHeading controlSectionHeading controlSectionHeading--noRule';
    notifyHeading.textContent = 'Benachrichtigen bei';
    sectionDiv.appendChild(notifyHeading);

    const notifyTable = document.createElement('table');
    const notifyTbody = document.createElement('tbody');
    const notificationsEnabled = configData["notificationsEnabled"] || {};
    for (const [key, label] of Object.entries(NOTIFICATION_TYPES)) {
        const row = document.createElement('tr');
        const keyCell = document.createElement('td');
        keyCell.textContent = label;
        if (NOTIFICATION_TYPE_DESCRIPTIONS[key]) {
            keyCell.appendChild(buildTooltip(NOTIFICATION_TYPE_DESCRIPTIONS[key]));
        }
        const toggleCell = document.createElement('td');
        toggleCell.className = 'toggleCell';
        const toggleId = 'notification_' + key + ACTION_TOGGLE_POSTFIX;
        const pairedKey = NOTIFICATION_TYPE_EXCLUSIVE_PAIRS[key];
        // "nur bei Fehlern" ist neu und faellt ohne explizite Zustimmung standardmaessig aus (anders
        // als die generische "!== false"-Standardregel unten) - sonst wuerden bestehende Nutzer nach
        // diesem Update ploetzlich BEIDE Toggles an dieser Stelle als aktiv sehen.
        const checked = NOTIFICATION_TYPES_DEFAULT_OFF.has(key) ? notificationsEnabled[key] === true : notificationsEnabled[key] !== false;
        if (pairedKey) {
            const bareToggle = buildBareToggleSwitch(checked);
            const input = bareToggle.querySelector('input');
            input.id = toggleId;
            input.addEventListener('change', () => {
                if (input.checked) {
                    const pairedInput = document.getElementById('notification_' + pairedKey + ACTION_TOGGLE_POSTFIX);
                    if (pairedInput) pairedInput.checked = false;
                }
                autoSave();
            });
            toggleCell.appendChild(bareToggle);
        } else {
            toggleCell.appendChild(buildToggleSwitch(toggleId, checked));
        }
        row.appendChild(keyCell);
        row.appendChild(toggleCell);
        notifyTbody.appendChild(row);
    }
    notifyTable.appendChild(notifyTbody);
    sectionDiv.appendChild(notifyTable);

    container.appendChild(sectionDiv);
}

// Ganz unten auf der Konfigurationsseite: Toggle, der shyft-power zum system-weiten Standard-Panel von Home
// Assistant macht (HA oeffnet dann direkt dieses Add-on). Der Zustand liegt in HA selbst (nicht in configData),
// deshalb eigene Endpunkte /open-on-start statt autoSave.
async function renderOpenOnStartSection() {
    const container = document.getElementById('openOnStartSection');
    if (!container) return;
    container.innerHTML = '';

    let enabled = false;
    try {
        const state = await getJson(openOnStartUri);
        if (state.status !== 'success') return;
        enabled = state.enabled;
    } catch (err) {
        console.log(err);
        return;
    }

    const sectionDiv = document.createElement('div');
    sectionDiv.className = 'integrationSection';
    const heading = document.createElement('div');
    heading.className = 'integrationHeading';
    const headingTitle = document.createElement('h2');
    headingTitle.textContent = 'Home Assistant';
    heading.appendChild(headingTitle);
    sectionDiv.appendChild(heading);

    const row = document.createElement('tr');
    const keyCell = document.createElement('td');
    keyCell.textContent = 'shyft-power beim Öffnen von Home Assistant direkt starten';
    keyCell.appendChild(buildTooltip('Macht shyft-power zur Startseite von Home Assistant (Standard-Panel für alle Nutzer). Beim Ausschalten wird die Startseite wieder auf Home Assistants Standard zurückgesetzt. Erfordert einen Administrator.'));
    const toggleCell = document.createElement('td');
    toggleCell.className = 'toggleCell';
    const toggle = buildBareToggleSwitch(enabled);
    const input = toggle.querySelector('input');
    input.addEventListener('change', async () => {
        const wanted = input.checked;
        input.disabled = true;
        try {
            const response = await fetch(openOnStartUri, {
                method: 'PUT',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({enabled: wanted})
            });
            const result = await response.json();
            if (result.status !== 'success') throw new Error(result.message || 'unbekannter Fehler');
        } catch (err) {
            input.checked = !wanted;
            alert('Die Einstellung konnte nicht gespeichert werden: ' + err.message);
        } finally {
            input.disabled = false;
        }
    });
    toggleCell.appendChild(toggle);
    row.appendChild(keyCell);
    row.appendChild(toggleCell);
    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    tbody.appendChild(row);
    table.appendChild(tbody);
    sectionDiv.appendChild(table);
    container.appendChild(sectionDiv);
}

function buildIntegrationPicker(section, currentIds, onChange) {
    const wrapper = document.createElement('div');
    wrapper.className = 'integrationPicker';

    // Ein <div role="button"> statt eines echten <button> - die pro Geraet anzeigten "×"-Buttons
    // (siehe buildChip) muessen selbst echte <button>-Elemente sein (fuer Tastatur-Bedienbarkeit),
    // und ein <button> im <button> ist ungueltiges HTML mit inkonsistentem Verhalten je nach Browser.
    const button = document.createElement('div');
    button.className = 'integrationPickerButton';
    button.setAttribute('role', 'button');
    button.tabIndex = 0;
    button.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            button.click();
        }
    });
    const buttonText = document.createElement('span');
    buttonText.className = 'integrationPickerButtonText';
    const buttonArrow = document.createElement('span');
    buttonArrow.className = 'integrationPickerButtonArrow';
    buttonArrow.textContent = '▾';
    button.appendChild(buttonText);
    button.appendChild(buttonArrow);
    wrapper.appendChild(button);

    const panel = document.createElement('div');
    panel.className = 'integrationPickerPanel';
    panel.hidden = true;

    const search = document.createElement('input');
    search.type = 'text';
    search.className = 'integrationPickerSearch';
    search.setAttribute('autocomplete', 'off');
    search.placeholder = 'Suchen...';
    panel.appendChild(search);

    const list = document.createElement('div');
    list.className = 'integrationPickerList';
    panel.appendChild(list);

    wrapper.appendChild(panel);

    // Bewusst NICHT mehr per requiresDeviceClass hart gefiltert - jede Integration mit mindestens
    // einer Entitaet bleibt waehlbar (Wrapper wie modbus/esphome/template/mqtt hosten beliebige
    // Geraete). Die Einordnung "Passende Geräte" vs. eingeklappte "Weitere Geräte (N)" macht
    // scoreIntegrationForSection weiter unten in renderList.
    const options = integrationsData.integrations.filter(integration =>
        (integrationsData.entityMap[integration.id] || []).length > 0
    );
    // Demo-Geraet als eigene, synthetische Option ganz oben - kein integrationsData-Eintrag, wird
    // separat behandelt (siehe DEMO_INTEGRATION_ID).
    const demoOption = section.hasDemo ? {id: DEMO_INTEGRATION_ID, name: 'Demo-Gerät'} : null;

    // Einklapp-Zustand der "Weitere Geräte"-Gruppe, ueber die renderList-Aufrufe hinweg gehalten
    // (Tippen im Suchfeld zeichnet die Liste neu). Bei aktiver Suche immer aufgeklappt, damit die
    // Suche auch dort trifft.
    let showOtherDevices = false;

    let selectedIds = [...currentIds];

    // Entfernt genau ein ausgewaehltes Geraet (per Checkbox-Abwaehl ODER per "×" an seinem Chip, siehe
    // buildChip) - zentral hier statt an beiden Stellen dupliziert, da beide denselben Ablauf
    // brauchen: selectedIds aktualisieren, Button+Liste neu zeichnen, onChange (schreibt configData/
    // integrationMappings) benachrichtigen.
    function removeSelection(id) {
        selectedIds = selectedIds.filter(existing => existing !== id);
        updateButtonText();
        if (!panel.hidden) renderList(search.value);
        onChange([...selectedIds]);
    }

    // Ein "×" pro ausgewaehltem Geraet direkt im (geschlossenen) Button, statt das Panel oeffnen und
    // die Checkbox suchen zu muessen, um ein versehentlich gewaehltes Geraet wieder loszuwerden.
    function buildChip(id, name) {
        const chip = document.createElement('span');
        chip.className = 'integrationPickerChip';
        const label = document.createElement('span');
        label.className = 'integrationPickerChipLabel';
        label.textContent = name;
        chip.appendChild(label);
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'integrationPickerChipRemove';
        remove.textContent = '×';
        remove.title = `${name} entfernen`;
        remove.setAttribute('aria-label', `${name} entfernen`);
        remove.addEventListener('click', (event) => {
            // Verhindert, dass der Klick zum umschliessenden Button durchreicht und das Panel
            // oeffnet/schliesst - das "×" soll ausschliesslich das Geraet entfernen.
            event.stopPropagation();
            removeSelection(id);
        });
        chip.appendChild(remove);
        return chip;
    }

    function updateButtonText() {
        buttonText.innerHTML = '';
        if (selectedIds.length === 0) {
            buttonText.textContent = 'nicht vorhanden';
        } else if (demoOption && selectedIds.length === 1 && selectedIds[0] === DEMO_INTEGRATION_ID) {
            buttonText.appendChild(buildChip(demoOption.id, demoOption.name));
        } else {
            for (const id of selectedIds) {
                const name = (integrationsData.integrations.find(integration => integration.id === id) || {}).name || id;
                buttonText.appendChild(buildChip(id, name));
            }
        }
    }

    function renderList(filterText) {
        list.innerHTML = '';
        const normalizedFilter = (filterText || '').trim().toLowerCase();
        const filtered = options.filter(integration => integration.name.toLowerCase().includes(normalizedFilter));
        // Demo-Geraet nur anzeigen, solange danach gesucht wird bzw. das Suchfeld leer ist - sonst
        // taucht "Demo-Gerät" bei jeder Sensor-Suche mit auf.
        const showDemoOption = demoOption && demoOption.name.toLowerCase().includes(normalizedFilter);

        if (filtered.length === 0 && !showDemoOption) {
            const empty = document.createElement('div');
            empty.className = 'integrationPickerEmpty';
            empty.textContent = 'Keine Treffer';
            list.appendChild(empty);
            return;
        }

        function buildCheckbox(id, name, {isDemo = false} = {}) {
            const optionLabel = document.createElement('label');
            optionLabel.className = 'integrationPickerOption';

            const checkbox = document.createElement('input');
            checkbox.type = 'checkbox';
            checkbox.value = id;
            checkbox.checked = selectedIds.includes(id);
            checkbox.addEventListener('change', () => {
                if (checkbox.checked) {
                    // Demo-Geraet und echte Integrationen schliessen sich gegenseitig aus - entweder
                    // Beispieldaten oder ein echtes Geraet, nie beides gleichzeitig.
                    selectedIds = isDemo ? [id] : [...selectedIds.filter(existing => existing !== DEMO_INTEGRATION_ID), id];
                    updateButtonText();
                    renderList(search.value);
                    onChange([...selectedIds]);
                } else {
                    removeSelection(id);
                }
            });

            const text = document.createElement('span');
            text.textContent = name;

            optionLabel.appendChild(checkbox);
            optionLabel.appendChild(text);
            return optionLabel;
        }

        // Ueberschrift ganz oben (siehe Nutzer-Wunsch nach durchgaengigen Dropdown-Ueberschriften) -
        // rein optisch/nicht interaktiv, listet nicht als eigene Option mit (anders als bei einem
        // <datalist>, wo eine "Kopfzeile" technisch nicht moeglich ist - siehe attachEntityDropdown,
        // das denselben Wunsch fuer alle Automations-/Entitaets-Felder auf andere Weise loest).
        const header = document.createElement('div');
        header.className = 'integrationPickerHeader';
        header.textContent = 'Gerät';
        list.appendChild(header);

        if (showDemoOption) {
            list.appendChild(buildCheckbox(demoOption.id, demoOption.name, {isDemo: true}));
        }
        if (showDemoOption && filtered.length > 0) {
            // Sichtbare Trennung zwischen dem synthetischen Demo-Geraet und der echten, aus Home
            // Assistant stammenden Liste - keine eigene Textueberschrift fuer letztere, "Gerät" oben
            // deckt beide Gruppen gemeinsam ab.
            const divider = document.createElement('hr');
            divider.className = 'integrationPickerDivider';
            list.appendChild(divider);
        }
        // Zwei Ebenen: "Passende Geräte" (Score > 0, nach Score sortiert) zuerst, dann - nur wenn es
        // ueberhaupt Treffer gab - eine aufklappbare Gruppe "Weitere Geräte (N)" fuer den Rest.
        // Ohne jeglichen Treffer bleibt es eine flache Liste unter "Gerät".
        const scored = filtered.map(integration => ({
            integration,
            // Bereits ausgewaehlte Geraete immer oben zeigen, egal wie sie scoren - sonst waere ihre
            // Checkbox in der eingeklappten "Weitere Geräte"-Gruppe versteckt.
            score: selectedIds.includes(integration.id)
                ? Infinity
                : scoreIntegrationForSection(integration, section),
        }));
        const matching = scored.filter(s => s.score > 0).sort((a, b) => b.score - a.score);
        const others = scored.filter(s => s.score <= 0);
        const hasSearch = normalizedFilter.length > 0;

        if (matching.length === 0) {
            for (const {integration} of scored) {
                list.appendChild(buildCheckbox(integration.id, integration.name));
            }
            return;
        }

        const matchHeader = document.createElement('div');
        matchHeader.className = 'integrationPickerHeader';
        matchHeader.textContent = 'Passende Geräte';
        list.appendChild(matchHeader);
        for (const {integration} of matching) {
            list.appendChild(buildCheckbox(integration.id, integration.name));
        }

        if (others.length === 0) return;

        const othersOpen = showOtherDevices || hasSearch;
        const toggle = document.createElement('div');
        toggle.className = 'integrationPickerHeader integrationPickerHeaderToggle';
        toggle.textContent = `${othersOpen ? '▾' : '▸'} Weitere Geräte (${others.length})`;
        if (!hasSearch) {
            toggle.setAttribute('role', 'button');
            toggle.tabIndex = 0;
            const flip = () => { showOtherDevices = !showOtherDevices; renderList(search.value); };
            toggle.addEventListener('click', flip);
            toggle.addEventListener('keydown', (event) => {
                if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); flip(); }
            });
        }
        list.appendChild(toggle);

        if (othersOpen) {
            for (const {integration} of others) {
                list.appendChild(buildCheckbox(integration.id, integration.name));
            }
        }
    }

    search.addEventListener('input', () => renderList(search.value));

    button.addEventListener('click', (event) => {
        event.stopPropagation();
        const wasOpen = !panel.hidden;
        closeOpenIntegrationPicker();
        if (wasOpen) {
            return;
        }
        panel.hidden = false;
        openIntegrationPicker = {wrapper, panel};
        search.value = '';
        renderList('');
        search.focus();
    });

    updateButtonText();

    return wrapper;
}

// firstSetup: das Geraet wurde gerade erstmals eingerichtet (siehe Geraete-Picker) - nur dann ersetzt ein Community-Vorschlag
// auch den automatischen Standardwert "An" eines Felds.
function renderSectionBody(bodyDiv, section, entryIds, firstSetup = false) {
    renderSectionBodyContent(bodyDiv, section, entryIds);
    applyCommunitySuggestions(section, entryIds, firstSetup);
}

function renderSectionBodyContent(bodyDiv, section, entryIds) {
    bodyDiv.innerHTML = '';

    // Demo-Geraet: keine echten Entities zum Mappen, keine echte Steuerung - kurzer Hinweis statt
    // der ganzen Sensor-/Steuerungs-UI. Sensorwerte kommen stattdessen aus get_demo_value
    // (sync_service.py), automatisch verwendet sobald integrationMappings[section.key] == ["demo"].
    if (entryIds.length === 1 && entryIds[0] === DEMO_INTEGRATION_ID) {
        const note = document.createElement('div');
        note.className = 'intro';
        note.textContent = DEMO_DEVICE_NOTE_BY_SECTION[section.key] || DEMO_DEVICE_NOTE_FALLBACK;
        bodyDiv.appendChild(note);
        return;
    }

    const integrationEntityIds = new Set();
    for (const entryId of entryIds) {
        for (const entityId of (integrationsData.entityMap[entryId] || [])) {
            integrationEntityIds.add(entityId);
        }
    }
    const candidateEntities = allSensorIdOptions.filter(entity => integrationEntityIds.has(entity.entity_id));

    if (section.sensors.length > 0) {
        const sensorDatalistIds = {};
        for (const key of section.sensors) {
            const datalistId = 'entityOptions_' + section.key + '_' + key;
            const datalist = document.createElement('datalist');
            datalist.id = datalistId;
            populateSensorDatalist(datalist, candidateEntities, key, {});
            bodyDiv.appendChild(datalist);
            sensorDatalistIds[key] = datalistId;
        }

        // Die vier Wechselrichter-Leistungsfelder (PV/Last/Netz/Batterie) teilen sich denselben
        // Filter (power_unit), also auch denselben Kandidatenkreis - eine einzige Historie-Abfrage
        // reicht, ihr Ergebnis verfeinert danach alle vier Datalists (siehe scoreSensorEntityForField).
        const historySignalKeys = section.sensors.filter(k => (SENSOR_ENTITY_FILTERS[k] || {}).type === 'power_unit');
        if (historySignalKeys.length > 0) {
            const historyCandidateIds = candidateEntities
                .filter(e => entityMatchesSensorFilter(e, SENSOR_ENTITY_FILTERS[historySignalKeys[0]]))
                .map(e => e.entity_id);
            fetchEntityHistorySignals(historyCandidateIds).then(signals => {
                if (!signals || Object.keys(signals).length === 0) return;
                for (const key of historySignalKeys) {
                    const datalist = document.getElementById(sensorDatalistIds[key]);
                    if (datalist) populateSensorDatalist(datalist, candidateEntities, key, signals);
                }
            });
        }

        const sensorsHeading = document.createElement('div');
        sensorsHeading.className = 'sectionSubHeading';
        sensorsHeading.textContent = 'Sensoren';
        bodyDiv.appendChild(sensorsHeading);

        if (section.key === 'waermepumpe') {
            appendWaermepumpeSensorLayout(bodyDiv, section, sensorDatalistIds);
        } else if (section.key === 'heizstab') {
            // "Warmwasser-Speichergröße" gehoert direkt unter die zugehoerige Sensor-Zeile
            // "Temperatur Warmwassertank" (Nutzer-Feedback) - dafuer wird dieser eine Sensor hier
            // vorgezogen und das Feld gleich daruntergesetzt, statt es weiter unten im Konfig-Block
            // zu belassen. heatpump_dhw_tank_temp ist ohnehin der erste Eintrag in section.sensors.
            bodyDiv.appendChild(buildMappingTable(['heatpump_dhw_tank_temp'], configData["sensorMappings"] || {}, sectionHelpInformation(section), VALUE_POSTFIX, key => sensorDatalistIds[key], true));
            bodyDiv.appendChild(buildHpDhwTankSizeField());
        }

        // "Wallbox: Auto verbunden?" (wallbox_plugged) wird bewusst NICHT in dieser oberen Tabelle,
        // sondern weiter unten nach "Max. Stromstärke (pro Phase)" gerendert (siehe wallbox-Block) -
        // direkt vor der davon abhaengigen Status-Zuordnung.
        const topSensorKeys = section.key === 'wallbox'
            ? section.sensors.filter(k => k !== 'wallbox_plugged')
            : section.key === 'waermepumpe'
                ? []  // komplett in appendWaermepumpeSensorLayout
                : section.key === 'heizstab'
                    // Die An-/Aus-Entitaet steht weiter unten unter "Steuerung" (siehe buildHeatingRodControl).
                    ? section.sensors.filter(k => k !== 'heatpump_dhw_tank_temp' && k !== HEATING_ROD_SWITCH_KEY)
                    : section.key === 'sonstiger_verbraucher'
                        // Mehrfachauswahl (Liste) statt der Einzelzeile - siehe buildMultiSensorField unten.
                        ? section.sensors.filter(k => k !== 'sonstiger_verbraucher_switch_entities')
                        : section.sensors;
        if (topSensorKeys.length > 0) {
            // Wechselrichter: Haushalt/Netz/Batterie nehmen weitere Sensoren auf (z.B. SENEC mit getrenntem Bezug/Einspeisung) -
            // die Zusatz-Zeilen haengen sich unter die jeweilige Einzelzeile und folgen jeder Aenderung des ersten Sensors.
            const onPowerFieldChange = section.key === 'wechselrichter' ? () => refreshMultiPowerControls(bodyDiv, sensorDatalistIds) : undefined;
            const mappingTable = buildMappingTable(topSensorKeys, configData["sensorMappings"] || {}, sectionHelpInformation(section), VALUE_POSTFIX, key => sensorDatalistIds[key], true, undefined, onPowerFieldChange);
            bodyDiv.appendChild(mappingTable);
            if (section.key === 'wechselrichter') refreshMultiPowerControls(bodyDiv, sensorDatalistIds);
        }
        if (section.key === 'heizstab') {
            bodyDiv.appendChild(buildHeatingRodMaxPowerField());
            bodyDiv.appendChild(buildHeatingRodMaxTempField());
        }

        if (section.key === 'wechselrichter') {
            bodyDiv.appendChild(buildFeedInLimitSection());
        }
        if (section.key === 'wallbox') {
            bodyDiv.appendChild(buildWallboxMaxPhasesField());
            bodyDiv.appendChild(buildWallboxMaxCurrentField());
            // Die Status-Zuordnung (buildWallboxConnectionStatusMapping) fragt beim Bauen einmalig
            // /wallbox-connection-status-options ab - ohne Neu-Rendern bliebe nach dem erstmaligen
            // Zuordnen von "Auto verbunden?" dauerhaft "Noch keine Status-Werte beobachtet" stehen.
            // Deshalb hier: nach dem (abgewarteten) autoSave die ganze Sektion neu aufbauen.
            const wallboxRefresh = () => renderSectionBody(bodyDiv, section, entryIds);
            bodyDiv.appendChild(buildMappingTable(['wallbox_plugged'], configData["sensorMappings"] || {}, helpinformation, VALUE_POSTFIX, key => sensorDatalistIds[key], true, undefined, wallboxRefresh));
            bodyDiv.appendChild(buildWallboxConnectionStatusMapping());
        }
        if (section.key === 'batterie') {
            bodyDiv.appendChild(buildBatteryFlowSignOverrideField());
            bodyDiv.appendChild(buildBatteryCapacityField());
            bodyDiv.appendChild(buildBatterySocMinField());
            bodyDiv.appendChild(buildBatteryMaxChargeKwField());
            bodyDiv.appendChild(buildBatterySteuerungSection(bodyDiv, section, entryIds, candidateEntities));
        }
        if (section.key === 'auto') {
            bodyDiv.appendChild(buildCarBatteryCapacityField());
            bodyDiv.appendChild(buildCarConsumptionField());
            bodyDiv.appendChild(buildEvChargeRuleField());
        }
        if (section.key === 'sonstiger_verbraucher') {
            bodyDiv.appendChild(buildMultiSensorField('sonstiger_verbraucher_switch_entities', candidateEntities));
            bodyDiv.appendChild(buildOdPriceThresholdField());
            bodyDiv.appendChild(buildOdPowerField());
        }
    }

    // Die "Steuerung" der Wechselrichter-Kachel (PV: Einspeisung begrenzen / Verbrauch begrenzen §14a) ist vorerst vollstaendig
    // ausgeblendet (kommt spaeter) - an ihrer Stelle steht "Einspeisung drosseln" (buildFeedInLimitSection). Die Toggles bleiben deaktiviert.
    const hideSteuerung = section.key === 'wechselrichter';
    const manualActions = hideSteuerung ? [] : section.actions.filter(key => !AUTO_MANAGED_ACTION_KEYS.has(key) && !CAR_CHARGE_ACTION_KEYS.has(key) && !HOT_WATER_ACTION_KEYS.has(key) && !BATTERY_DIRECT_ACTION_KEYS.has(key));
    const sectionControls = hideSteuerung ? [] : AUTO_MANAGED_CONTROLS.filter(c => c.actionKeys.some(k => section.actions.includes(k)));
    const hasCarCharge = section.actions.some(k => CAR_CHARGE_ACTION_KEYS.has(k));
    const hasHotWater = section.actions.some(k => HOT_WATER_ACTION_KEYS.has(k));

    // Ausnahmsweise einklappbar, nur fuer "Wechselrichter": deren Steuerung besteht ausschliesslich
    // aus PV: Einspeisung begrenzen/Verbrauch begrenzen §14a - Automationen, die nur mit einem
    // SPiNE EnergyLink One Gateway gebraucht werden und deshalb standardmaessig deaktiviert sind
    // (siehe defaultShyftConfig.json). Andere Sektionen (Waermepumpe/Sonstiger Verbraucher/Auto)
    // haben hier aktiv genutzte Steuerungen und bleiben unveraendert immer ausgeklappt.
    const isCollapsibleSteuerung = section.key === 'wechselrichter';
    const steuerungTarget = isCollapsibleSteuerung ? document.createElement('div') : bodyDiv;
    let steuerungExpanded = false;
    let steuerungToggle = null;

    if (manualActions.length > 0 || sectionControls.length > 0 || hasCarCharge || hasHotWater) {
        const controlHeading = document.createElement('div');
        controlHeading.className = 'sectionSubHeading controlSectionHeading';
        const controlHeadingText = document.createElement('span');
        controlHeadingText.textContent = 'Steuerung';
        controlHeading.appendChild(controlHeadingText);
        if (isCollapsibleSteuerung) {
            steuerungToggle = document.createElement('button');
            steuerungToggle.type = 'button';
            // Bewusst NUR controlSectionToggleButton (nicht zusaetzlich sectionToggleButton) - die
            // zwei Klassen teilten sich zwar die .collapsed-Rotationsanimation, aber .sectionToggleButton
            // erzwingt "position: absolute; top: 1em; right: 1.25em" (fuer den Haupt-Klapp-Pfeil der
            // Kachel gedacht) - dadurch sprang dieser Button auf dieselbe Position wie der Kachel-
            // Pfeil und liess sich nicht mehr sinnvoll anklicken (Regression aus 0.0.45.34).
            steuerungToggle.className = 'controlSectionToggleButton collapsed';
            steuerungToggle.setAttribute('aria-label', 'Steuerung ein-/ausklappen');
            steuerungToggle.textContent = '▾';
            steuerungToggle.addEventListener('click', () => {
                steuerungExpanded = !steuerungExpanded;
                steuerungTarget.style.display = steuerungExpanded ? '' : 'none';
                steuerungToggle.classList.toggle('collapsed', !steuerungExpanded);
            });
            controlHeading.appendChild(steuerungToggle);
            // Die roten Markierungen (fehlendes Pflichtfeld/fehlgeschlagene Aktion/unbestaetigter
            // Default) landen erst asynchron NACH diesem Render (siehe applyConfigFieldErrorHighlights/
            // renderSystemHealth) - ein einmaliger Check hier waere immer leer. Ein MutationObserver
            // faengt das nachtraeglich ab und klappt notfalls auf, statt eine Fehlermeldung in einer
            // eingeklappten Sektion zu verstecken.
            const steuerungErrorObserver = new MutationObserver((mutations) => {
                for (const mutation of mutations) {
                    const cls = mutation.target.classList;
                    if (cls && (cls.contains('configFieldError') || cls.contains('configFieldUnconfirmed'))) {
                        steuerungExpanded = true;
                        steuerungTarget.style.display = '';
                        steuerungToggle.classList.remove('collapsed');
                        steuerungErrorObserver.disconnect();
                        return;
                    }
                }
            });
            steuerungErrorObserver.observe(steuerungTarget, {attributes: true, attributeFilter: ['class'], subtree: true});
        }
        bodyDiv.appendChild(controlHeading);
        if (isCollapsibleSteuerung) {
            steuerungTarget.style.display = 'none';
            bodyDiv.appendChild(steuerungTarget);
        }
    }

    if (manualActions.length > 0) {
        steuerungTarget.appendChild(buildMappingTable(manualActions, configData["actorMappings"] || {}, actorHelpInformation, ACTOR_VALUE_POSTFIX, () => 'allEntityOptions', false, configData["actionTypeEnabled"] || {}));
    }

    // Waermepumpe: erst Warmwasser, dann Heizung (Nutzer-Vorgabe) - Warmwasser ist die einzige Steuerung mit hasHotWater.
    if (hasHotWater) {
        steuerungTarget.appendChild(buildHotWaterControl());
    }

    for (const control of sectionControls) {
        steuerungTarget.appendChild(control.type === 'switch' ? buildAutoManagedSwitchControl(control) : buildAutoManagedNumberControl(control));
    }

    if (hasCarCharge) {
        steuerungTarget.appendChild(buildCarChargeControl());
    }

    if (section.key === 'heizstab') {
        const controlHeading = document.createElement('div');
        controlHeading.className = 'sectionSubHeading controlSectionHeading';
        const controlHeadingText = document.createElement('span');
        controlHeadingText.textContent = 'Steuerung';
        controlHeading.appendChild(controlHeadingText);
        bodyDiv.appendChild(controlHeading);
        bodyDiv.appendChild(buildHeatingRodControl());
    }
}

// Schalter "Heizstab steuern" unter der Ueberschrift der Heizstab-Kachel: an = Shyft steuert den Heizstab und die Waermepumpe ist
// deaktiviert, aus = saisonaler Wechsel zurueck zur Waermepumpe (Beschriftung bleibt immer "Heizstab steuern"). Es geht nichts verloren:
// alle Werte beider Geraete bleiben gespeichert. Ein Wechsel baut alle Kacheln neu auf (siehe rerenderIntegrationSectionsKeepingScroll);
// dabei klappt die Heizstab-Kachel auf, wenn sie noch nicht vollstaendig eingerichtet ist (isSectionComplete).
function buildHeatingRodModeToggle() {
    const active = isHeatingRodToggleOn();
    const row = document.createElement('div');
    row.className = 'autoActionTitle heatingRodModeRow';
    const label = document.createElement('span');
    label.textContent = 'Heizstab steuern';
    row.appendChild(label);
    row.appendChild(buildTooltip('Mit diesem Schalter wechselst du zwischen Heizstab und Wärmepumpe, z. B. saisonal. Ist er an, steuert Shyft den Heizstab und die Wärmepumpe ist deaktiviert; ist er aus, steuert Shyft die Wärmepumpe. Alle hinterlegten Werte bleiben erhalten, du musst nichts neu eingeben.'));
    const toggle = buildBareToggleSwitch(active);
    const input = toggle.querySelector('input');
    input.id = 'heating_rod_enabled';
    input.addEventListener('change', async () => {
        input.disabled = true;
        configData['heatingRodControl'] = input.checked;
        expandHeatingRodSectionOnce = input.checked;
        try {
            await autoSave();
        } finally {
            rerenderIntegrationSectionsKeepingScroll('heating_rod_enabled');
        }
    });
    row.appendChild(toggle);
    return row;
}

// "Steuerung" der Heizstab-Kachel: die An-/Aus-Entitaet des Heizstabs (aus dem Heizstab-Geraet) samt Testen-Button. Eine "Warmwasser"-Aktion
// schaltet sie ein und am Ende wieder aus (siehe execute_heating_rod in app.py; Annahme vorerst: der Heizstab laeuft dann mit voller Leistung).
function buildHeatingRodControl() {
    const wrapper = document.createElement('div');
    wrapper.className = 'autoActionControl';

    // Titel ohne Haken - der gruene Haken steht neben dem Testen-Button (siehe buildBatteryDirectTestRow).
    const title = document.createElement('div');
    title.className = 'autoActionTitle';
    const titleText = document.createElement('span');
    titleText.textContent = 'Heizstab ein-/ausschalten';
    title.appendChild(titleText);
    title.appendChild(buildTooltip('Wenn Shyft Warmwasser bereiten will, schaltet es diese Entität ein und nach dem Ende der Aktion wieder aus. Shyft geht vorerst davon aus, dass der Heizstab dann mit voller Leistung läuft. Bei einer Value-Entität (number/input_number, z. B. askoheat „Leistungsvorgabe“) sendet Shyft stattdessen die „Heizstab, max. Leistung“ und zum Beenden 0.'));
    wrapper.appendChild(title);

    const checkmark = document.createElement('span');  // nur fuer applyTestGate, wird nicht eingefuegt
    checkmark.hidden = true;
    const hint = buildTestGateHint();
    const refreshGate = () => {
        const input = document.getElementById(HEATING_ROD_SWITCH_KEY + VALUE_POSTFIX);
        applyTestGate('heating_rod', checkmark, hint, !!(input && input.value));
    };
    wrapper.appendChild(buildMappingTable([HEATING_ROD_SWITCH_KEY], configData['sensorMappings'] || {}, heatingRodHelpInformation, VALUE_POSTFIX,
        key => 'entityOptions_heizstab_' + key, true, undefined, refreshGate));
    wrapper.appendChild(hint);
    refreshGate();
    wrapper.appendChild(buildBatteryDirectTestRow('heating_rod', checkmark, hint, null,
        {testUrl: insideHomeAssistant + '/actions/heating_rod/test', title: 'Test: Heizstab'}));
    return wrapper;
}

// "Einspeisung drosseln" (Wechselrichter-Kachel, Solarspitzengesetz §9 EEG): Toggle + Eingabefeld "Einspeiseleistung drosseln auf
// [ ] kW". Der Wert geht als "LPP" (kW) in die Optimierung (siehe collect_static_config in sync_service.py). Ist der Toggle an,
// ist das Feld Pflicht - fehlt der Wert, wird nichts an die Optimierung gesendet und das Feld rot umrandet (Konfigurations-Warnung
// feed_in_limit_missing in compute_config_warnings, fieldId feed_in_limit_kw).
function buildFeedInLimitSection() {
    const wrapper = document.createElement('div');
    wrapper.className = 'feedInLimitSection';

    const title = document.createElement('div');
    title.className = 'autoActionTitle sectionSubHeading';
    const titleText = document.createElement('span');
    titleText.textContent = 'Einspeisung drosseln (§9 EEG)';
    title.appendChild(titleText);
    title.appendChild(buildTooltip('Wenn du nach dem Solarspitzengesetz (§9 EEG) verpflichtet bist, die Einspeiseleistung zu drosseln, kannst du Shyft dies in der Optimierung berücksichtigen lassen. Shyft verschiebt deine Verbräuche und Batterienutzung dann so, dass möglichst wenig gedrosselt wird. Dass die Einspeisung tatsächlich gedrosselt wird, steuert Shyft nicht, dies musst du am Wechselrichter einstellen.'));
    const toggle = buildBareToggleSwitch(configData['feedInLimitEnabled'] === true);
    toggle.querySelector('input').id = 'feed_in_limit_enabled';
    title.appendChild(toggle);
    wrapper.appendChild(title);

    const field = buildConfigNumberField({
        label: 'Einspeiseleistung drosseln auf',
        tooltip: 'Maximale Einspeiseleistung in kW, auf die deine Anlage nach dem Solarspitzengesetz begrenzt ist. Shyft berücksichtigt den Wert in der Optimierung.',
        id: 'feed_in_limit_kw',
        configKey: 'feedInLimitKw',
        placeholder: 'z.B. 5,0',
        step: '0.5',
        min: '0',
        unit: 'kW',
    });
    field.style.display = toggle.querySelector('input').checked ? '' : 'none';
    wrapper.appendChild(field);

    toggle.querySelector('input').addEventListener('change', () => {
        const checked = toggle.querySelector('input').checked;
        configData['feedInLimitEnabled'] = checked;
        field.style.display = checked ? '' : 'none';
        autoSave();
    });
    return wrapper;
}

// Lets the user classify each status value that has actually shown up on their "Wallbox: Auto
// verbunden?" sensor as "Auto kann laden" (physisch eingesteckt) oder "Auto kann nicht laden"
// (abwesend) - needed because most Wallbox-Integrationen ihren eigenen, nicht standardisierten
// Wortschatz für diesen Status verwenden (z.B. "awaiting_authorization"), den das Addon nicht im
// Voraus kennen kann. Diese Zuordnung speist die Anwesenheitsprognose (siehe
// /dashboard/car-presence-forecast).
function buildWallboxConnectionStatusMapping() {
    const wrapper = document.createElement('div');
    wrapper.className = 'wallboxStatusMapping';

    const heading = document.createElement('div');
    heading.className = 'sectionSubHeading';
    heading.textContent = 'Status-Zuordnung für Anwesenheitsprognose';
    heading.appendChild(buildTooltip('Ordne jedem bei dir tatsächlich vorkommenden Wert von "Wallbox: Auto verbunden?" zu, ob er bedeutet, dass das Auto gerade laden kann (physisch eingesteckt) oder nicht (abwesend). Daraus lernt shyft-power mit der Zeit, wann dein Auto typischerweise eingesteckt ist.'));
    wrapper.appendChild(heading);

    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    table.appendChild(tbody);
    wrapper.appendChild(table);

    function renderMessageRow(text) {
        tbody.innerHTML = '';
        const row = document.createElement('tr');
        const cell = document.createElement('td');
        cell.colSpan = 2;
        cell.textContent = text;
        row.appendChild(cell);
        tbody.appendChild(row);
    }

    renderMessageRow('Lade beobachtete Status-Werte...');

    (async () => {
        let options = [];
        try {
            options = await getJson(insideHomeAssistant + '/wallbox-connection-status-options');
        } catch (err) {
            console.log(err);
        }
        if (options.length === 0) {
            renderMessageRow('Noch keine Status-Werte beobachtet - sobald "Wallbox: Auto verbunden?" befüllt ist und Werte vorliegen, erscheinen sie hier.');
            return;
        }
        tbody.innerHTML = '';
        const mapping = configData['wallboxConnectionStatusMapping'] || {};
        for (const value of options) {
            const row = document.createElement('tr');
            const labelCell = document.createElement('td');
            labelCell.textContent = value;
            const selectCell = document.createElement('td');
            const select = document.createElement('select');
            select.className = 'sensorInput';
            const unsetOption = document.createElement('option');
            unsetOption.value = '';
            unsetOption.textContent = '– noch nicht zugeordnet –';
            select.appendChild(unsetOption);
            const canChargeOption = document.createElement('option');
            canChargeOption.value = 'true';
            canChargeOption.textContent = 'Auto kann laden / lädt';
            select.appendChild(canChargeOption);
            const cannotChargeOption = document.createElement('option');
            cannotChargeOption.value = 'false';
            cannotChargeOption.textContent = 'Auto kann nicht laden';
            select.appendChild(cannotChargeOption);
            const current = mapping[value];
            select.value = current === true ? 'true' : (current === false ? 'false' : '');
            select.addEventListener('change', () => {
                const updatedMapping = {...(configData['wallboxConnectionStatusMapping'] || {})};
                if (select.value === '') {
                    delete updatedMapping[value];
                } else {
                    updatedMapping[value] = select.value === 'true';
                }
                configData['wallboxConnectionStatusMapping'] = updatedMapping;
                select.classList.toggle('status-error', select.value === '');
                autoSave();
            });
            selectCell.appendChild(select);
            row.appendChild(labelCell);
            row.appendChild(selectCell);
            tbody.appendChild(row);
            // erst NACH dem Einhaengen in den (schon von watchForErrorsToExpand beobachteten) Baum
            // togglen, sonst wird die bereits beim Erzeugen gesetzte Klasse nicht als Mutation
            // erkannt und die Kachel klappt sich bei einer fehlenden Zuordnung nicht automatisch auf
            select.classList.toggle('status-error', select.value === '');
        }
    })();

    return wrapper;
}

// Reine Konfigurationszahl (keine Entity-Zuordnung), gleiches Muster fuer mehrere Felder unter
// "Auto" (Akkukapazitaet, Verbrauch/100km) - siehe buildCarBatteryCapacityField/buildCarConsumptionField.
// Ein Konfig-Feld gilt als "vom Nutzer bestaetigt", sobald er es einmal angefasst hat - entweder
// per change-Event (Wert geaendert, auch nur bestaetigt) ODER einfach per Hineinklicken/Fokus
// (focus-Event, siehe markConfigFieldConfirmedOnInteraction): der Nutzer soll den Default nicht
// erst aendern und zuruecksetzen muessen, um die rote Markierung loszuwerden. Die Liste wird
// mitgespeichert (siehe toBeWritten in saveConfigurationNow). Ein Pflichtfeld, das noch nie
// angefasst wurde und dessen Wert exakt der Default ist, wird rot umrandet (.configFieldUnconfirmed)
// und haelt seine Geraetekachel offen (siehe renderIntegrationSections / renderGeneralConfigSection).
function isConfigFieldTouched(configKey) {
    return (configData['touchedFields'] || []).includes(configKey);
}
function markConfigFieldTouched(configKey) {
    if (!configKey) return;
    const list = configData['touchedFields'] || (configData['touchedFields'] = []);
    if (!list.includes(configKey)) list.push(configKey);
}
// Fokus/Klick ins Feld genuegt als Bestaetigung - markiert das Feld als angefasst, entfernt die
// rote Umrandung und speichert (nur beim ersten Mal, danach No-op). Der Wert selbst bleibt
// unveraendert (der Default ist ohnehin schon in configData festgehalten, siehe die build*-Funktionen).
function markConfigFieldConfirmedOnInteraction(el, configKey) {
    el.addEventListener('focus', () => {
        if (isConfigFieldTouched(configKey)) return;
        markConfigFieldTouched(configKey);
        el.classList.remove('configFieldUnconfirmed');
        autoSave();
    });
}
// true, wenn das Feld nie bestaetigt wurde UND noch exakt auf seinem (nicht-leeren) Default steht.
function isUnconfirmedDefault(configKey, defaultValue) {
    if (defaultValue === null || defaultValue === undefined) return false;
    if (isConfigFieldTouched(configKey)) return false;
    const v = configData[configKey];
    return v !== undefined && v !== null && String(v) === String(defaultValue);
}

// required: Pflichtfeld - im Demomodus (siehe isFullyDemoMode) rot umrandet (.configFieldUnconfirmed), solange es leer ist; die
// Markierung verschwindet, sobald etwas eingetippt ist (blosses Hineinklicken genuegt hier nicht, anders als bei isUnconfirmedDefault).
function buildConfigNumberField({label, tooltip, id, configKey, placeholder, step = '0.1', defaultValue = null, min = '0', max = null, unit = '', required = false}) {
    const wrapper = document.createElement('div');
    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    const row = document.createElement('tr');
    const labelCell = document.createElement('td');
    labelCell.textContent = label;
    labelCell.appendChild(buildTooltip(tooltip));
    const valueCell = document.createElement('td');
    const input = document.createElement('input');
    input.type = 'number';
    input.id = id;
    input.className = 'sensorInput';
    input.min = min;
    if (max !== null) input.max = max;
    input.step = step;
    input.placeholder = placeholder;
    input.value = configData[configKey] ?? defaultValue ?? '';
    // Wie bei buildConfigSelectField: einen vorhandenen Default sofort in configData festhalten,
    // damit ein nie angefasstes Feld nicht als null gespeichert wird.
    if ((configData[configKey] === undefined || configData[configKey] === null) && defaultValue !== null) {
        configData[configKey] = defaultValue;
    }
    if (isUnconfirmedDefault(configKey, defaultValue)) input.classList.add('configFieldUnconfirmed');
    markConfigFieldConfirmedOnInteraction(input, configKey);
    input.addEventListener('change', () => {
        const parsed = parseFloat(input.value);
        configData[configKey] = isNaN(parsed) ? null : parsed;
        markConfigFieldTouched(configKey);
        input.classList.remove('configFieldUnconfirmed');
        autoSave();
    });
    if (required) {
        // Nach den uebrigen Listenern registriert - die entfernen die Markierung schon beim Fokus/change, hier wird sie fuer ein
        // weiterhin leeres Pflichtfeld wieder gesetzt.
        const markIfMissing = () => input.classList.toggle('configFieldUnconfirmed', isFullyDemoMode() && input.value.trim() === '');
        for (const eventName of ['focus', 'input', 'change']) input.addEventListener(eventName, markIfMissing);
        markIfMissing();
    }
    if (unit) {
        // Einheit als eigenes Suffix-Element rechts neben dem Eingabefeld (statt Teil des Werts -
        // <input type="number"> kann selbst kein "80 %" als Wert halten), z.B. "80" [Feld] "%".
        const fieldWrap = document.createElement('div');
        fieldWrap.className = 'configNumberFieldWrap';
        const unitEl = document.createElement('span');
        unitEl.className = 'configNumberUnit';
        unitEl.textContent = unit;
        fieldWrap.appendChild(input);
        fieldWrap.appendChild(unitEl);
        valueCell.appendChild(fieldWrap);
    } else {
        valueCell.appendChild(input);
    }
    row.appendChild(labelCell);
    row.appendChild(valueCell);
    tbody.appendChild(row);
    table.appendChild(tbody);
    wrapper.appendChild(table);
    return wrapper;
}

// Generic dropdown config field, analogous to buildConfigNumberField - options is a list of
// [value, label] pairs. value is what gets stored in configData[configKey] (and later sent to
// shyft-power as-is, since these values are meant to match Bubble Option Set entries exactly).
function buildConfigSelectField({label, tooltip, id, configKey, options, defaultValue = null}) {
    const wrapper = document.createElement('div');
    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    const row = document.createElement('tr');
    const labelCell = document.createElement('td');
    labelCell.textContent = label;
    labelCell.appendChild(buildTooltip(tooltip));
    const valueCell = document.createElement('td');
    const select = document.createElement('select');
    select.id = id;
    select.className = 'sensorInput';
    for (const [value, text] of options) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = text;
        select.appendChild(option);
    }
    select.value = configData[configKey] ?? defaultValue ?? options[0][0];
    // Den effektiven (Default-aufgeloesten) Wert sofort in configData festhalten, nicht erst beim
    // ersten 'change'. Sonst wird ein nie angefasstes Dropdown beim Speichern als null/undefined
    // geschrieben (writeConfig uebernimmt nur, was im PUT-Body steht) und der sichtbare Default
    // greift nie - z.B. evChargeRule landete so dauerhaft als null in der Config.
    if (configData[configKey] === undefined || configData[configKey] === null) {
        configData[configKey] = select.value;
    }
    if (isUnconfirmedDefault(configKey, defaultValue)) select.classList.add('configFieldUnconfirmed');
    markConfigFieldConfirmedOnInteraction(select, configKey);
    select.addEventListener('change', () => {
        configData[configKey] = select.value;
        markConfigFieldTouched(configKey);
        select.classList.remove('configFieldUnconfirmed');
        autoSave();
    });
    valueCell.appendChild(select);
    row.appendChild(labelCell);
    row.appendChild(valueCell);
    tbody.appendChild(row);
    table.appendChild(tbody);
    wrapper.appendChild(table);
    return wrapper;
}

// staticConfig fields shyft-power's optimizer needs but that aren't live sensor readings - asked
// once here in the addon instead of via a Bubble form. Values match Bubble Option Set entries
// exactly (see shyft's SiteEntityRepository mapToXyz switch statements) so the Java server can
// look them up unchanged. See addon_sensor_data_JSON/staticConfig in sync_site_data (app.py).

// Kleine Zwischenueberschrift innerhalb eines Abschnitts (kleiner als "Sensoren"/"Steuerung"); spaced = mit etwas Abstand davor
// (z.B. "Optionale Sensoren").
function buildMinorHeading(text, spaced = false) {
    const heading = document.createElement('div');
    heading.className = 'sectionMinorHeading' + (spaced ? ' sectionMinorHeadingSpaced' : '');
    heading.textContent = text;
    return heading;
}

// Sensor-Teil der Waermepumpen-Kachel (Nutzer-Vorgabe): Warmwasser / Heizung / System-Gebaeude mit Zwischenueberschriften und
// eigenen "Optionale Sensoren"-Gruppen. Die Reihenfolge der Felder steht hier, nicht in section.sensors.
function appendWaermepumpeSensorLayout(bodyDiv, section, sensorDatalistIds) {
    const table = keys => buildMappingTable(keys, configData["sensorMappings"] || {}, sectionHelpInformation(section), VALUE_POSTFIX, key => sensorDatalistIds[key], true);

    bodyDiv.appendChild(buildMinorHeading('Warmwasser'));
    bodyDiv.appendChild(buildHpDhwTankSizeField());
    bodyDiv.appendChild(table(['heatpump_dhw_tank_temp', 'heatpump_dhw_target_temp', 'heatpump_dhw_activated']));
    bodyDiv.appendChild(buildMinorHeading('Optionale Sensoren', true));
    bodyDiv.appendChild(table(['heatpump_dhw_on_off']));

    bodyDiv.appendChild(buildMinorHeading('Heizung'));
    bodyDiv.appendChild(table(['heatpump_heating_activated', 'heatpump_heating_target_temp_normal']));
    bodyDiv.appendChild(buildMinorHeading('Optionale Sensoren', true));
    bodyDiv.appendChild(table(['heatpump_current_power_elect', 'heatpump_on_off', 'heatpump_supply_temp_hp']));

    bodyDiv.appendChild(buildMinorHeading('System / Gebäude'));
    bodyDiv.appendChild(buildHpHeatingTargetTempMinField());
    bodyDiv.appendChild(buildHpBuildingSizeField());
    bodyDiv.appendChild(buildHpEnergyEfficiencyField());
    bodyDiv.appendChild(buildHpHeatingBufferField());
    bodyDiv.appendChild(buildHpTypeField());
    bodyDiv.appendChild(buildHpMaxPowerField());
    bodyDiv.appendChild(buildHpHeatingCurveLevelField());
    bodyDiv.appendChild(buildHpHeatingCurveSlopeField());
    bodyDiv.appendChild(buildHpMaxSupplyTempField());
}

function buildHpBuildingSizeField() {
    return buildConfigSelectField({
        label: 'Wohnfläche',
        tooltip: 'Beheizte Wohnfläche des Gebäudes - wird für die Heizlastberechnung benötigt.',
        id: 'hp_building_size',
        configKey: 'hpBuildingSize',
        options: ['80 m²', '130 m²', '180 m²', '230 m²', '300 m²', '400 m²'].map(v => [v, v]),
        defaultValue: '130 m²',
    });
}

function buildHpEnergyEfficiencyField() {
    return buildConfigSelectField({
        label: 'Energieeffizienz Gebäude',
        tooltip: 'Grobe Einstufung der Gebäudedämmung (Energiebedarf pro m² und Jahr) - je niedriger, desto besser gedämmt.',
        id: 'hp_energy_efficiency',
        configKey: 'hpEnergyEfficiency',
        options: [
            'A (40 kWh/a/m²)', 'B (60 kWh/a/m²)', 'C (90 kWh/a/m²)',
            'D (120 kWh/a/m²)', 'E (160 kWh/a/m²)', 'F (200 kWh/a/m²)',
        ].map(v => [v, v]),
        defaultValue: 'C (90 kWh/a/m²)',
    });
}

function buildHpDhwTankSizeField() {
    return buildConfigSelectField({
        label: 'Warmwasser-Speichergröße',
        tooltip: 'Größe deines Warmwasserspeichers.',
        id: 'hp_dhw_tank_size',
        configKey: 'hpDhwTankSize',
        options: [
            'sehr klein (100 Liter)', 'klein (200 Liter)', 'mittel (300 Liter)',
            'groß (400 Liter)', 'sehr groß (600 Liter)', 'riesig (1.000 Liter)',
        ].map(v => [v, v]),
        defaultValue: 'klein (200 Liter)',
    });
}

// "Heizstab max. Leistung": freie Zahleneingabe in kW (0 bis 30), elektrisch = thermisch (COP 1). Geht 1:1 als "hp_max_power_kw" (und fuer aeltere
// Server zusaetzlich als naechstliegende Stufe in "HP - Max. Power") an den Optimierer, solange der Heizstab aktiv ist (siehe collect_static_config).
// Default: die Zahl der frueheren Stufen-Auswahl (z.B. 'mittel (6 kW)' -> 6), sonst 4 kW.
function buildHeatingRodMaxPowerField() {
    const legacy = /\((\d+(?:[.,]\d+)?)\s*kW\)/.exec(String(configData['heatingRodMaxPower'] || ''));
    return buildConfigNumberField({
        label: 'Heizstab max. Leistung',
        tooltip: 'Maximale elektrische Leistung deines Heizstabs in kW (frei wählbar zwischen 0 und 30 kW).',
        id: 'heating_rod_max_power',
        configKey: 'heatingRodMaxPowerKw',
        placeholder: 'z.B. 4',
        defaultValue: legacy ? parseFloat(legacy[1].replace(',', '.')) : 4,
        step: '0.1',
        min: '0',
        max: '30',
        unit: 'kW',
    });
}

// "Temperatur Obergrenze" des Heizstabs: hoechste Temperatur, auf die Shyft das Warmwasser erwaermen darf (eigener Wert, unabhaengig von
// der Waermepumpe). Geht als "HP - Max Supply Temp" an den Optimierer, solange der Heizstab aktiv ist.
function buildHeatingRodMaxTempField() {
    return buildConfigNumberField({
        label: 'Temperatur Obergrenze (°C)',
        tooltip: 'Höchste Temperatur, auf die Shyft das Warmwasser mit dem Heizstab erwärmen darf (maximale Speichertemperatur).',
        id: 'heating_rod_max_temp',
        configKey: 'heatingRodMaxTempC',
        placeholder: 'z.B. 95',
        defaultValue: 95,
        step: '1',
        max: '95',
        unit: '°C',
    });
}

function buildHpMaxPowerField() {
    return buildConfigSelectField({
        label: 'Max. thermische Leistung',
        tooltip: 'Über welche Leistung verfügt deine Wärmepumpe ungefähr? Du findest die maximale Nennleistung (thermische Wärmeleistung) im Datenblatt deines Geräts.',
        id: 'hp_max_power',
        configKey: 'hpMaxPower',
        options: ['klein (4 kW)', 'mittel (6 kW)', 'groß (8 kW)', 'sehr groß (12 kW)'].map(v => [v, v]),
        defaultValue: 'mittel (6 kW)',
    });
}

function buildHpTypeField() {
    return buildConfigSelectField({
        label: 'Wärmepumpen-Typ',
        tooltip: 'Bauart deiner Wärmepumpe.',
        id: 'hp_type',
        configKey: 'hpType',
        options: [['Air-Air', 'Luft-Luft'], ['Air-Water', 'Luft-Wasser'], ['Brine-Water', 'Sole-Wasser']],
        defaultValue: 'Air-Water',
    });
}

// Untergrenze fuer die Innentemperatur (= T_i_min in der Optimierung, eigene CSV-Spalte). Dient
// ausserdem als Referenzpunkt fuer die addon-seitige T_i_0-Kompression und -Klemmung (siehe
// compute_ti0_field in app.py): die gemessene Temperatur wird auf [t_min, t_min+Puffer] gehalten,
// sonst kann der Julia-Optimierer bei einem Rohwert an/ueber der Puffer-Obergrenze infeasible
// werden und NaN ausgeben.
function buildHpHeatingTargetTempMinField() {
    return buildConfigNumberField({
        label: 'Gewünschte Raumtemperatur (mindestens)',
        tooltip: 'Untergrenze für die Raumtemperatur, auf Zehntelgrad genau (z.B. 21,5). Die Optimierung hält die Innentemperatur immer mindestens auf diesem Wert (und höchstens den Heizungspuffer darüber).',
        id: 'hp_heating_target_temp_min',
        configKey: 'hpHeatingTargetTempMin',
        placeholder: 'z.B. 21',
        defaultValue: 21,
        step: '0.1',
        min: '15',
        max: '30',
        unit: '°C',
    });
}

// Bubble's Option Set entries here encode the numeric buffer factor directly in the value
// ("name__zahl", e.g. "mittel__0.2") so new options can be added on the Bubble side without a
// server code change (see HpHeatingBuffer.java's extractValueFromName fallback) - the label shown
// here is just the "name" part, the "__zahl" suffix is invisible to the user.
function buildHpHeatingBufferField() {
    return buildConfigSelectField({
        label: 'Schwankungen Raumtemperatur / Gebäudepuffer',
        tooltip: 'Wie viel Spielraum die Optimierung beim Vorheizen der Innentemperatur oberhalb der Soll-Temperatur nutzen darf, bevor sie stoppt.',
        id: 'hp_heating_buffer',
        configKey: 'hpHeatingBuffer',
        options: [['gering__0.1', 'gering'], ['mittel__0.2', 'mittel'], ['hoch__0.3', 'hoch']],
        defaultValue: 'mittel__0.2',
    });
}

function buildHpMaxSupplyTempField() {
    return buildConfigNumberField({
        label: 'Temperaturobergrenze, Heizungssystem (°C)',
        tooltip: 'Höchste Temperatur, auf die Shyft das Warmwasser erwärmen darf / maximale Systemtemperatur.',
        id: 'hp_max_supply_temp',
        configKey: 'hpMaxSupplyTempC',
        placeholder: 'z.B. 55',
        defaultValue: 55,
        step: '1',
    });
}

function buildHpHeatingCurveLevelField() {
    return buildConfigNumberField({
        label: 'Heizkurve, Niveau',
        tooltip: 'Niveau-Parameter deiner Heizkurve (aus der Wärmepumpen-App/-Anzeige übernehmen).',
        id: 'hp_heating_curve_level',
        configKey: 'hpHeatingCurveLevel',
        placeholder: 'z.B. 0',
        defaultValue: 0,
        step: '1',
    });
}

function buildHpHeatingCurveSlopeField() {
    return buildConfigNumberField({
        label: 'Heizkurve, Steigung',
        tooltip: 'Steigungs-Parameter deiner Heizkurve (aus der Wärmepumpen-App/-Anzeige übernehmen).',
        id: 'hp_heating_curve_slope',
        configKey: 'hpHeatingCurveSlope',
        placeholder: 'z.B. 1.2',
        defaultValue: 1.2,
    });
}

function buildBatteryCapacityField() {
    return buildConfigNumberField({
        label: 'Kapazität (kWh)',
        tooltip: 'Gesamtkapazität deines Hausspeichers.',
        id: 'battery_capacity_kwh',
        configKey: 'batteryCapacityKwh',
        placeholder: 'z.B. 10',
        defaultValue: 10,
        step: '0.5',
    });
}

// Statischer, vom Nutzer eingetragener Sicherheitswert - deckelt den Zielwert von "Batterie
// netzladen" im Addon direkt (siehe compute_battery_grid_charge_actions in app.py), zusaetzlich
// zum optionalen Live-Sensor "Aktuelle max. Ladeleistung". Hintergrund: der Optimierer nimmt
// intern pauschal 50% der Batteriekapazitaet als maximale Lade-/Entladeleistung an (siehe
// run_SHEMS.jl), was von der tatsaechlichen Geraetegrenze abweichen kann - kleine Abweichungen der
// Optimierung sind unproblematisch, diese Deckelung ist nur ein Sicherheitsnetz.
function buildBatteryMaxChargeKwField() {
    return buildConfigNumberField({
        label: 'Max. Lade/Entladeleistung (kW)',
        tooltip: 'Maximale Lade- bzw. Entladeleistung deiner Batterie (laut Datenblatt/Wechselrichter). Shyft nutzt diesen Wert dreifach: (1) als Sicherheitsgrenze für "Batterie netzladen" - der berechnete Zielwert wird nie darüber hinaus gesetzt, egal was die Optimierung ausrechnet; (2) als "kein Limit"-Wert: nach einer Batterie-Aktion setzt Shyft das Lade- und das Entladeleistungs-Limit der Batterie auf diesen Wert zurück (höchstens auf das Maximum der jeweiligen Entität); (3) als erwarteter Ruhewert, wenn gerade keine Aktion läuft. Ohne Wert werden die Limits nach einer Aktion nicht zurückgesetzt.',
        id: 'battery_max_charge_kw',
        configKey: 'batteryMaxChargeKw',
        placeholder: 'z.B. 5',
        step: '0.5',
        unit: 'kW',
    });
}

function buildBatterySocMinField() {
    return buildConfigNumberField({
        label: 'Min. Ladestand (%)',
        tooltip: 'Ladestand, unter den die Optimierung deinen Hausspeicher nicht entladen soll.',
        id: 'battery_soc_min',
        configKey: 'batterySocMinPercent',
        placeholder: 'z.B. 10',
        defaultValue: 10,
        step: '1',
    });
}

// Laderegel (ersetzt 'Mindestladestand' und 'Limit PV-Überschussladen'): Bestandsnutzer bekommen die Regel aus ihrem bisherigen
// Mindestladestand abgeleitet - dieselbe Abbildung wie ev_tiers.charge_rule_from_legacy_soc_normal im Add-on (Migration beim Start).
function evChargeRuleFromLegacy(legacyEvSocNormal) {
    if (legacyEvSocNormal === undefined || legacyEvSocNormal === null) return 'mittel';
    const pct = parseFloat(String(legacyEvSocNormal).replace('%', '').replace(',', '.'));
    if (Number.isNaN(pct)) return 'mittel';
    if (pct <= 20) return 'sehr günstig';
    if (pct <= 50) return 'mittel';
    return 'Komfort';
}

function buildEvChargeRuleField() {
    return buildConfigSelectField({
        label: 'Laderegel',
        tooltip: 'Fällt der Ladestand eines eingesteckten Autos unter 10 %, lädt Shyft sofort, um den Akku zu schonen und spontane Kurzfahrten zu ermöglichen. ' +
            'Zudem stellt Shyft sicher, dass für alle prognostizierten und geplanten Fahrten ausreichend geladen wird. ' +
            'Drittens plant Shyft opportunistische Ladevorgänge, bei im historischen Vergleich niedrigen prognostizierten Preisen. Shyft kann entweder den Akku möglichst leer halten und auf die allergünstigsten Preise warten („sehr günstig“), oder für mehr „Komfort“ tendenziell häufiger laden.',
        id: 'ev_charge_rule',
        configKey: 'evChargeRule',
        options: ['sehr günstig', 'mittel', 'Komfort'].map(v => [v, v]),
        defaultValue: evChargeRuleFromLegacy(configData["evSocNormal"]),
    });
}

// "Sonstiger Verbraucher": beide Werte gehen als staticConfig an die Site (OD - Price Threshold /
// OD - Power) und landen im Optimierer als OD_running_hours (Cent/kWh, Julia teilt selbst durch
// 100) bzw. otherDevice_P (kW). Kein Default - das Geraet nimmt nur an der Optimierung teil, wenn
// beide Felder gesetzt sind (sonst schickt collect_static_config sie nicht mit).
function buildOdPriceThresholdField() {
    return buildConfigNumberField({
        label: 'Strompreis-Grenze (Ein-/Ausschalten)',
        tooltip: 'Schalte das Gerät unterhalb dieses Strompreises ein. Shyft berechnet den korrekt gewichteten Durchschnittsstrompreis aus PV- und Netzstrom.',
        id: 'od_price_threshold',
        configKey: 'odPriceThresholdCent',
        placeholder: 'z.B. 15',
        step: '1',
        unit: 'Cent/kWh',
    });
}

function buildOdPowerField() {
    return buildConfigNumberField({
        label: 'Geräteleistung',
        tooltip: 'Ungefähre Dauerleistung des Geräts bzw. der Geräte. Angabe wird für die Shyft-Optimierung benötigt.',
        id: 'od_power_kw',
        configKey: 'odPowerKw',
        placeholder: 'z.B. 2',
        step: '0.1',
        unit: 'kW',
    });
}

// Site-weite Felder ohne eigene Geräte-Kachel - siehe buildGeneralConfigSection.
function buildCoPriceGasField() {
    return buildConfigNumberField({
        label: 'Gaspreis (€/kWh)',
        tooltip: 'Dein aktueller Gaspreis, falls du eine zweite Wärmequelle (z.B. Gas-Zusatzheizung) hast.',
        id: 'co_price_gas',
        configKey: 'coPriceGas',
        placeholder: 'z.B. 0.10',
        defaultValue: 0.1,
        step: '0.01',
    });
}

function buildOptimizationPeriodsField() {
    return buildConfigNumberField({
        label: 'Optimierungszeitraum (Stunden)',
        tooltip: 'Wie viele Stunden im Voraus die Optimierung plant.',
        id: 'optimization_periods_site',
        configKey: 'optimizationPeriodsSite',
        placeholder: 'z.B. 48',
        defaultValue: 48,
        step: '1',
    });
}

// Einspeisung: Radiobuttons "Einspeisevergütung (brutto)" (fester Satz, bisheriges Feld electricitySellCent - Bestandskunden bleiben unverändert dabei)
// oder "Direktvermarktung (Börsenstrompreis)" (Börsenpreis minus Kostenabzug des Direktvermarkters, siehe compute_price_sell_array in app.py)
// oder "Keine Einspeisung" (kein Wechselrichter/Nulleinspeisung, p_sell = 0 fuer den Optimierer, siehe sync_site_data).
// electricitySellMode fehlt bei Bestandskunden = Einspeisevergütung; es wird bewusst nicht vorab in configData geschrieben.
function buildElectricitySellControl() {
    const wrap = document.createElement('div');
    const current = ['direct_marketing', 'none'].includes(configData['electricitySellMode']) ? configData['electricitySellMode'] : 'feed_in_tariff';

    const radioGroup = document.createElement('div');
    radioGroup.className = 'electricityRadioGroup';
    radioGroup.setAttribute('role', 'radiogroup');
    const panel = document.createElement('div');

    function renderPanel(mode) {
        panel.innerHTML = '';
        if (mode === 'direct_marketing') {
            panel.appendChild(buildConfigNumberField({
                label: 'Kostenabzug pro kWh',
                tooltip: 'Was dein Direktvermarkter dir pro eingespeister Kilowattstunde vom Börsenstrompreis abzieht.',
                id: 'electricity_direct_marketing_cost_cent',
                configKey: 'electricityDirectMarketingCostCent',
                placeholder: 'z.B. 0.4',
                step: '0.1',
                min: '0',
                unit: 'ct/kWh',
                required: true,
            }));
            const note = document.createElement('p');
            note.className = 'electricityHint';
            note.textContent = 'Du erhältst für deine eingespeisten kWh Strom den aktuellen Börsenstrompreis, abzüglich dieser Kosten des Direktvermarkters.';
            panel.appendChild(note);
        } else if (mode === 'none') {
            const note = document.createElement('p');
            note.className = 'electricityHint';
            note.textContent = 'Für Anlagen ohne Wechselrichter oder mit Nulleinspeisung: Shyft rechnet für eingespeisten Strom mit 0 ct/kWh.';
            panel.appendChild(note);
        } else {
            panel.appendChild(buildElectricityPriceSellField());
        }
    }

    for (const [value, label] of [['feed_in_tariff', 'Einspeisevergütung (brutto)'], ['direct_marketing', 'Direktvermarktung (Börsenstrompreis)'], ['none', 'Keine Einspeisung']]) {
        const option = document.createElement('label');
        option.className = 'electricityRadioOption';
        const input = document.createElement('input');
        input.type = 'radio';
        input.name = 'electricity_sell_mode';
        input.value = value;
        input.checked = value === current;
        input.addEventListener('change', () => {
            if (!input.checked) return;
            configData['electricitySellMode'] = value;
            markConfigFieldTouched('electricitySellMode');
            renderPanel(value);
            autoSave();
        });
        option.appendChild(input);
        option.appendChild(document.createTextNode(label));
        radioGroup.appendChild(option);
    }
    wrap.appendChild(radioGroup);
    wrap.appendChild(panel);
    renderPanel(current);
    return wrap;
}

function buildElectricityPriceSellField() {
    return buildConfigNumberField({
        label: 'Einspeisevergütung (brutto)',
        tooltip: 'Deine Einspeisevergütung für PV-Überschuss pro Kilowattstunde.',
        id: 'electricity_sell_cent',
        configKey: 'electricitySellCent',
        placeholder: 'z.B. 8',
        step: '1',
        min: '0',
        unit: 'ct/kWh',
        required: true,
    });
}

function buildCarBatteryCapacityField() {
    return buildConfigNumberField({
        label: 'Akkukapazität (kWh)',
        tooltip: 'Diese Angabe benötigt Shyft zur Umrechnung von Ladestandsänderungen der Autobatterie in Stromverbrauch.',
        id: 'car_battery_capacity_kwh',
        configKey: 'carBatteryCapacityKwh',
        placeholder: 'z.B. 60',
        step: '5',
    });
}

// Zusammen mit der Akkukapazität die Grundlage für die Reichweitenanzeige (Akkukapazität × SOC ÷
// Verbrauch) im Energiefluss-Widget - und künftig auch umgekehrt: eine gewünschte Reichweite in
// benötigte kWh umrechnen.
function buildCarConsumptionField() {
    return buildConfigNumberField({
        label: 'Verbrauch (kWh/100km)',
        tooltip: 'Diese Angabe benötigt Shyft, um zusammen mit der Akkukapazität die aktuelle Reichweite zu berechnen (und künftig umgekehrt, um eine gewünschte Reichweite in kWh umzurechnen).',
        id: 'car_consumption_kwh_per_100km',
        configKey: 'carConsumptionKwhPer100km',
        placeholder: 'z.B. 18',
        step: '1',
    });
}

// Begrenzen zusammen mit "Max. Stromstärke (pro Phase)" den maximal an die Wallbox gesendeten
// Ziel-kW-Wert (z.B. beim PV-Überschussladen-Regelkreis) - ohne diese Obergrenze kann ein
// Regelkreis einen Wert anfordern, den die Wallbox ohnehin ablehnt (siehe compute_wallbox_max_kw
// in app.py). 3 ist die häufigste Anschlussart und daher vorbelegt.
function buildWallboxMaxPhasesField() {
    const wrapper = document.createElement('div');
    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    const row = document.createElement('tr');
    const labelCell = document.createElement('td');
    labelCell.textContent = 'Max. Anzahl an Phasen';
    labelCell.appendChild(buildTooltip('Wie viele Phasen deine Wallbox maximal nutzen kann (3 bei einem dreiphasigen Anschluss, 1 bei einer einphasigen Wallbox). Zusammen mit "Max. Stromstärke (pro Phase)" begrenzt shyft-power damit den höchsten Wert, den es z.B. beim PV-Überschussladen jemals anfordert.'));
    const valueCell = document.createElement('td');
    const select = document.createElement('select');
    select.id = 'wallbox_max_phases';
    select.className = 'sensorInput';
    for (const value of ['1', '3']) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = value === '1' ? '1 (einphasig)' : '3 (dreiphasig)';
        select.appendChild(option);
    }
    select.value = String(configData['wallboxMaxPhases'] ?? 3);
    select.addEventListener('change', () => {
        configData['wallboxMaxPhases'] = parseInt(select.value, 10);
        autoSave();
    });
    valueCell.appendChild(select);
    row.appendChild(labelCell);
    row.appendChild(valueCell);
    tbody.appendChild(row);
    table.appendChild(tbody);
    wrapper.appendChild(table);
    return wrapper;
}

function buildWallboxMaxCurrentField() {
    return buildConfigNumberField({
        label: 'Max. Stromstärke (pro Phase)',
        tooltip: 'Die höchste Stromstärke pro Phase, die deine Wallbox (bzw. der Stromkreis, an dem sie hängt) zulässt. Zusammen mit "Max. Anzahl an Phasen" begrenzt shyft-power damit den höchsten Ziel-kW-Wert, den es z.B. beim PV-Überschussladen jemals anfordert - unabhängig davon, wie hoch der berechnete Überschuss gerade ist.',
        id: 'wallbox_max_current_amps',
        configKey: 'wallboxMaxCurrentAmps',
        placeholder: 'z.B. 16',
        defaultValue: 16,
        step: '1',
    });
}

// Batterie-Fluss-Vorzeichen ist herstellerabhaengig (manche Integrationen melden Laden als
// positiv, andere als negativ) - shyft-power erkennt es automatisch aus dem SOC-Verlauf (siehe
// detect_battery_flow_sign_convention), diese Auswahl ist nur die manuelle Notbremse, falls die
// Erkennung mal danebenliegt oder noch keine Datenbasis hat.
function buildBatteryFlowSignOverrideField() {
    const wrapper = document.createElement('div');
    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    const row = document.createElement('tr');
    const labelCell = document.createElement('td');
    labelCell.textContent = 'Batterie-Vorzeichen';
    labelCell.appendChild(buildTooltip('Positiv soll immer "lädt", negativ "entlädt" bedeuten. Shyft erkennt automatisch, ob dein Sensor das schon so meldet oder umgekehrt (aus dem Verlauf von Ladestand und Leistung). Falls die Darstellung im Dashboard trotzdem falsch herum wirkt, kannst du das Vorzeichen hier manuell umkehren.'));
    const valueCell = document.createElement('td');
    const select = document.createElement('select');
    select.id = 'battery_flow_sign_override';
    select.className = 'sensorInput';
    const detected = configData['batteryFlowSignConvention'];
    const detectedLabel = detected === 'raw_negative_is_charging' ? ' (aktuell erkannt: negativ = lädt)'
        : detected === 'raw_positive_is_charging' ? ' (aktuell erkannt: positiv = lädt)'
        : ' (noch nicht erkannt)';
    for (const [value, text] of [
        ['', 'Automatisch erkennen' + detectedLabel],
        ['false', 'So wie vom Sensor gemeldet (nicht umkehren)'],
        ['true', 'Umgekehrt zum Sensor (Vorzeichen umkehren)'],
    ]) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = text;
        select.appendChild(option);
    }
    const override = configData['batteryFlowSignOverride'];
    select.value = override === true ? 'true' : (override === false ? 'false' : '');
    select.addEventListener('change', () => {
        configData['batteryFlowSignOverride'] = select.value === '' ? null : select.value === 'true';
        autoSave();
    });
    valueCell.appendChild(select);
    row.appendChild(labelCell);
    row.appendChild(valueCell);
    tbody.appendChild(row);
    table.appendChild(tbody);
    wrapper.appendChild(table);
    return wrapper;
}

function buildAutoActionTitle(control, toggleKey) {
    const title = document.createElement('div');
    title.className = 'autoActionTitle';
    const titleText = document.createElement('span');
    titleText.textContent = control.titleLabel;
    title.appendChild(titleText);
    if (control.tooltip) {
        title.appendChild(buildTooltip(control.tooltip));
    }
    const checkmark = document.createElement('span');
    checkmark.className = 'autoActionCheckmark';
    checkmark.textContent = ' ✓';
    checkmark.hidden = true;
    title.appendChild(checkmark);
    // Die Steuerungs-Schalter der uebrigen Aktionstypen stehen auf der Gerätesteuerung-Seite (siehe
    // renderControlToggles); hier bleiben nur die beiden SPiNE-Gateway-Automationen, die es dort nicht gibt.
    if (CONFIG_PAGE_TOGGLE_KEYS.has(toggleKey)) {
        const toggleChecked = (configData["actionTypeEnabled"] || {})[toggleKey] !== false;
        title.appendChild(buildToggleSwitch(toggleKey + ACTION_TOGGLE_POSTFIX, toggleChecked));
    }
    return {title, checkmark};
}

// Roter Hinweis, dass eine Steuerung noch nicht erfolgreich getestet wurde und ihre Aktionen deshalb
// von der Bereitschaftspruefung blockiert werden (siehe _action_type_ready in app.py) - eingeblendet
// von applyTestGate() fuer jeden gegateten Aktionstyp (siehe _READY_KEY_TO_LABEL_SECTION).
function buildTestGateHint() {
    const hint = document.createElement('div');
    hint.className = 'autoActionStatus status-missing';
    hint.textContent = 'Bitte Gerätesteuerung testen';
    hint.hidden = true;
    return hint;
}

// Persistenter Gruen-Haken + roter Testhinweis, einheitlich fuer alle Testen-Zeilen: der Haken kommt
// vom Server (actionTestStatusMap, siehe /actions/test-status) statt nur "ist konfiguriert" zu
// pruefen - er bleibt deshalb ueber einen Seiten-Reload hinweg bestehen, bis sich etwas an der
// Steuerung/Zuordnung dieses Aktionstyps aendert. readyKey === null bedeutet "nicht gegatet" (z.B.
// PV-Einspeisung/§14a-Verbrauchsbegrenzung/Batterie-Aktion beenden) - dort bleibt hint immer
// versteckt und der Aufrufer setzt checkmark.hidden selbst (alte "ist konfiguriert"-Logik).
// ready_key -> Schluessel des Toggles (siehe actionTypeEnabled): nur der Verbraucher weicht ab.
const READY_KEY_TO_TOGGLE_KEY = {consumer_on_off: 'consumer_on', heating_rod: 'hot_water'};

function applyTestGate(readyKey, checkmark, hint, configured) {
    if (readyKey === null) return;
    // Argumente merken, damit ein Umschalten des Toggles den Hinweis neu bewerten kann (siehe reapplyTestGates)
    // configured darf eine Funktion sein: wird dann bei jedem Neubewerten frisch ausgewertet (z.B. nach dem Speichern, siehe autoSave)
    hint.__gate = {readyKey, checkmark, configured};
    const passed = !!actionTestStatusMap[readyKey];
    checkmark.hidden = !passed;
    const isConfigured = typeof configured === 'function' ? !!configured() : !!configured;
    // Deaktivierte Steuerung (Toggle aus): kein roter "Bitte testen"-Hinweis
    hint.hidden = !isConfigured || passed || isActionToggleOff(READY_KEY_TO_TOGGLE_KEY[readyKey] || readyKey);
}

function reapplyTestGates() {
    for (const hint of document.querySelectorAll('.autoActionStatus')) {
        if (hint.__gate) applyTestGate(hint.__gate.readyKey, hint.__gate.checkmark, hint, hint.__gate.configured);
    }
}

// Nach einem abgeschlossenen Testklick: lokalen Cache sofort aktualisieren (kein erneuter Fetch
// noetig, der Server hat actionTestPassed/actionTestFailed synchron im selben Request aktualisiert,
// siehe _records_action_test).
// Zeilen mit eigener Ergebnisanzeige ("Erfolgreich getestet" / "Test fehlgeschlagen") melden hier ihre Neuzeichnen-Funktion an.
const testResultRefreshers = new Set();

// Nach dem Wechsel zwischen direkter Steuerung und HA-Automation: Test-Stand frisch vom Server holen (der Test-Fingerprint enthaelt
// die Variante - das Ergebnis der anderen Variante gilt dort nicht und wird nicht angezeigt; beim Zurueckwechseln erscheint das
// fruehere Ergebnis wieder) und alle Anzeigen neu zeichnen. Erst NACH dem Speichern aufrufen (autoSave liefert ein Promise).
async function reloadTestState() {
    try {
        actionTestStatusMap = await getJson(actionTestStatusUri);
        actionTestResultsMap = await getJson(actionTestResultsUri);
    } catch (err) {
        console.log(err);
        return;
    }
    for (const refresh of [...testResultRefreshers]) refresh();
    reapplyTestGates();
    renderSystemHealth();
    renderDashboardProblemBanner();
    refreshCommunitySuggestionMarks();
}

function onControlVariantSaved(savePromise) {
    Promise.resolve(savePromise).then(reloadTestState);
}

function markActionTested(readyKey, passed) {
    if (readyKey === null) return;
    actionTestStatusMap[readyKey] = passed;
    // Hinweise oben (Konfigurationsseite, Dashboard) und die Sperre von "Optimierung anstoßen" neu bewerten
    renderSystemHealth();
    renderDashboardProblemBanner();
    refreshCommunitySuggestionMarks();
}

// Unauffaelliger Textlink am Ende einer Steuerung, der zwischen der Standard-Steuerung (direkte
// Entitaets-Steuerung) und der Experten-Variante "Per Home-Assistant-Automation steuern" umschaltet.
// Ersetzt das fruehere "Varianten"-Dropdown: Standard ist immer die direkte Steuerung, die
// Automation-Variante erreicht man nur ueber diesen Link (und zurueck ueber den zweiten Link).
// Ein verstecktes <input id=hiddenId> haelt den Variantenwert ('ha_automation' oder directValue),
// damit die bestehende Speicherlogik (liest die Variante per getElementById) unveraendert bleibt.
// onToggle(active) wird nach jedem Umschalten aufgerufen; speichern und Sichtbarkeit uebernimmt der Aufrufer.
function buildAutomationExpertLink(hiddenId, directValue, isActive, onToggle) {
    const row = document.createElement('div');
    row.className = 'expertLinkRow';

    const hidden = document.createElement('input');
    hidden.type = 'hidden';
    hidden.id = hiddenId;
    row.appendChild(hidden);

    const link = document.createElement('a');
    link.setAttribute('role', 'button');
    link.tabIndex = 0;
    row.appendChild(link);
    row.appendChild(document.createTextNode(' '));
    const tooltipHolder = document.createElement('span');
    row.appendChild(tooltipHolder);

    let active = isActive;
    function render() {
        hidden.value = active ? 'ha_automation' : directValue;
        link.textContent = active ? '← Zurück zur direkten Steuerung' : 'Volle Individualität: Per Home-Assistant-Automation steuern';
        tooltipHolder.innerHTML = '';
        tooltipHolder.appendChild(buildTooltip(active
            ? 'Shyft löst aktuell deine Home-Assistant-Automation aus, statt die Geräte direkt anzusteuern. Mit dem Link wechselst du zurück zur direkten Steuerung.'
            : 'Für Home-Assistant-Experten: Statt die Geräte direkt anzusteuern, löst Shyft eine von dir erstellte Home-Assistant-Automation aus und übergibt ihr den Zielwert (z.B. {{ target }}). So kannst du eigene Steuerungsregeln aufsetzen und volle Kontrolle über den Ablauf behalten.'));
    }
    const toggle = (event) => {
        event.preventDefault();
        active = !active;
        render();
        onToggle(active);
    };
    link.addEventListener('click', toggle);
    link.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') toggle(event);
    });
    render();
    return row;
}

// Oeffnet den Automation-Editor von Home Assistant fuer eine neue Automation in einem neuen Tab -
// verwendet in jedem Automations-Dropdown als oberste, immer sichtbare Zeile (siehe
// attachEntityDropdown/topAction). Das Addon laeuft per Ingress auf demselben Origin wie das
// HA-Frontend selbst (kein separater Host), daher genuegt window.location.origin als Basis-URL.
function openNewAutomationBuilder() {
    window.open(window.location.origin + '/config/automation/edit/new', '_blank', 'noopener');
}

// Ersetzt fuer ein bestehendes Eingabefeld die native list=<datalistId>-Vorschlagsliste durch ein
// selbst gezeichnetes Panel mit Kopfzeile - kein Browser kann in einem nativen <datalist>-Popup eine
// Kopfzeile darstellen (harte Grenze, kein CSS/JS-Trick hilft), ein eigenes Panel schon. Liest seine
// Optionen weiterhin live aus dem (weiterhin unsichtbar im DOM vorhandenen) <datalist> aus - die
// eigentliche Optionsbefuellung an jeder Aufrufstelle bleibt dadurch unveraendert, nur die Darstellung
// der Vorschlagsliste aendert sich. topAction (optional) fuegt eine anklickbare Extra-Zeile ganz oben
// ein (z.B. "Neue Automation erstellen"), die beim Klick eine eigene Aktion ausloest statt das Feld
// zu befuellen. Gibt einen Wrapper zurueck, der ANSTELLE des bisherigen "cell.appendChild(input)" ins
// DOM eingehaengt wird; das <input>-Element selbst bleibt unveraendert (gleiche id, gleiche externen
// 'change'-Listener, siehe dispatchEvent unten).
function attachEntityDropdown(input, {datalistId, headerText, topAction, staticOptions = null}) {
    input.removeAttribute('list');

    const wrapper = document.createElement('span');
    wrapper.className = 'entityDropdownWrapper';
    wrapper.appendChild(input);

    const panel = document.createElement('div');
    panel.className = 'entityDropdownPanel';
    panel.hidden = true;
    wrapper.appendChild(panel);

    function selectValue(value) {
        input.value = value;
        userIsTyping = false;
        input.dispatchEvent(new Event('change', {bubbles: true}));
        panel.hidden = true;
    }

    function appendOptionRow(opt) {
        const row = document.createElement('div');
        row.className = 'entityDropdownOption';
        row.textContent = opt.label;
        if (opt.suggested) {
            // Community-Vorschlag (siehe applyCommunitySuggestions): kleines Label hinter dem Namen
            const tag = document.createElement('span');
            tag.className = 'entityDropdownSuggestionTag';
            tag.textContent = 'Vorschlag';
            row.appendChild(tag);
        }
        row.addEventListener('mousedown', (event) => {
            event.preventDefault();
            selectValue(opt.value);
        });
        panel.appendChild(row);
    }

    // Bleibt ueber mehrere renderPanel()-Aufrufe hinweg erhalten (Panel wird bei jedem Oeffnen neu
    // gebaut, siehe unten) - wie showOtherDevices beim Geraete-Picker (buildIntegrationPicker).
    let othersExpanded = false;
    // true, sobald der Nutzer seit dem Oeffnen des Panels getippt hat (dann wird nach dem Feldinhalt gefiltert).
    let userIsTyping = false;

    function renderPanel() {
        panel.innerHTML = '';
        if (topAction) {
            const actionRow = document.createElement('div');
            actionRow.className = 'entityDropdownAction';
            actionRow.textContent = topAction.label;
            // mousedown statt click + preventDefault: verhindert, dass das Input vorher den Fokus
            // verliert (blur schliesst das Panel, siehe unten) und der Klick dadurch ins Leere geht.
            actionRow.addEventListener('mousedown', (event) => {
                event.preventDefault();
                topAction.onClick();
                panel.hidden = true;
            });
            panel.appendChild(actionRow);
        }

        // Feste Auswahl (z.B. "An"/"Aus") ganz oben, unabhaengig vom Suchtext - fuer Nutzer ohne passenden Sensor.
        if (staticOptions) {
            for (const opt of staticOptions) {
                appendOptionRow(opt);
                panel.lastChild.classList.add('entityDropdownStaticOption');
            }
        }

        const header = document.createElement('div');
        header.className = 'entityDropdownHeader';
        header.textContent = headerText;
        panel.appendChild(header);

        const datalist = document.getElementById(datalistId);
        const allOptions = datalist
            ? Array.from(datalist.options).map(opt => ({value: opt.value, label: opt.textContent || opt.value, bucket: opt.dataset.bucket, friendlyName: opt.dataset.friendlyName || ''}))
            : [];
        // Eine bereits hinterlegte Entitaet zaehlt wie ein leerer Suchtext: erst sobald der Nutzer
        // tippt (input-Event), wird gefiltert - sonst waere die Liste bei gesetztem Wert fast leer.
        const filterText = userIsTyping ? input.value.trim().toLowerCase() : '';
        const filtered = filterText ? allOptions.filter(opt => (opt.label + ' ' + opt.friendlyName).toLowerCase().includes(filterText)) : allOptions;

        if (filtered.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'entityDropdownEmpty';
            empty.textContent = 'Keine Treffer';
            panel.appendChild(empty);
            return;
        }

        // "Passende Sensoren"/"Sonstige Sensoren"-Aufteilung nur, wenn ueberhaupt beide Gruppen
        // vorkommen (siehe populateSensorDatalist/scoreSensorEntityForField) - sonst (z.B. noch kein
        // Geraet ausgewaehlt, oder alle Optionen gleichermassen unklar) eine schlichte flache Liste.
        // Community-Vorschlaege (datalist.communitySuggestions, gesetzt von applyCommunitySuggestions; bleibt beim Neubefuellen der
        // Optionen erhalten) stehen als erste Eintraege - bei geteilter Liste unter "Passende Sensoren" - und tragen das Label "Vorschlag".
        const suggestedValues = (datalist && datalist.communitySuggestions) || [];
        const suggested = suggestedValues.map(value => filtered.find(opt => opt.value === value)).filter(Boolean).map(opt => ({...opt, suggested: true}));
        const rest = suggested.length ? filtered.filter(opt => !suggestedValues.includes(opt.value)) : filtered;
        const matching = suggested.concat(rest.filter(opt => opt.bucket === 'match'));
        const others = rest.filter(opt => opt.bucket === 'other');
        if (matching.length === 0 || others.length === 0) {
            for (const opt of suggested.concat(rest)) appendOptionRow(opt);
            return;
        }

        const matchHeader = document.createElement('div');
        matchHeader.className = 'entityDropdownHeader entityDropdownGroupHeader';
        matchHeader.textContent = 'Passende Sensoren';
        panel.appendChild(matchHeader);
        for (const opt of matching) appendOptionRow(opt);

        const hasSearch = filterText.length > 0;
        const othersOpen = othersExpanded || hasSearch;
        const toggle = document.createElement('div');
        toggle.className = 'entityDropdownHeader entityDropdownGroupHeader';
        toggle.textContent = `${othersOpen ? '▾' : '▸'} Sonstige Sensoren (${others.length})`;
        if (!hasSearch) {
            toggle.classList.add('entityDropdownGroupToggle');
            toggle.setAttribute('role', 'button');
            toggle.tabIndex = 0;
            const flip = (event) => {
                event.preventDefault();
                othersExpanded = !othersExpanded;
                renderPanel();
            };
            toggle.addEventListener('mousedown', flip);
            toggle.addEventListener('keydown', (event) => {
                if (event.key === 'Enter' || event.key === ' ') flip(event);
            });
        }
        panel.appendChild(toggle);
        if (othersOpen) {
            for (const opt of others) appendOptionRow(opt);
        }
    }

    input.addEventListener('focus', () => {
        userIsTyping = false;
        renderPanel();
        panel.hidden = false;
    });
    // Klick zusaetzlich zu 'focus' noetig: ein Klick auf ein Feld, das (z.B. nach einer Auswahl,
    // siehe selectValue/preventDefault) schon fokussiert ist, loest kein neues 'focus' mehr aus -
    // ohne diesen Handler bliebe das Panel dann faelschlich zu.
    input.addEventListener('click', () => {
        renderPanel();
        panel.hidden = false;
    });
    input.addEventListener('input', () => {
        userIsTyping = true;
        renderPanel();
        panel.hidden = false;
    });
    input.addEventListener('blur', () => {
        panel.hidden = true;
    });
    input.addEventListener('keydown', (event) => {
        if (event.key === 'Escape') {
            panel.hidden = true;
            input.blur();
        }
    });

    return wrapper;
}

// One "pick a HA automation" input + datalist, used for every ha_automation variant field (see
// buildCarChargeControl for the original inline version this generalizes).
function buildAutomationEntityRow(labelText, tooltipText, inputId, value, placeholder) {
    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    const row = document.createElement('tr');
    const labelCell = document.createElement('td');
    labelCell.textContent = labelText;
    labelCell.appendChild(buildTooltip(tooltipText));
    const valueCell = document.createElement('td');
    const input = document.createElement('input');
    input.id = inputId;
    input.className = 'sensorInput';
    input.setAttribute('autocomplete', 'off');
    input.value = value || '';
    const datalistId = inputId + '_options';
    const datalist = document.createElement('datalist');
    datalist.id = datalistId;
    for (const entity of allSensorIdOptions.filter(e => e.entity_id.startsWith('automation.'))) {
        const option = document.createElement('option');
        option.value = entity.entity_id;
        option.textContent = entity.label;
        if (entity.friendly_name) option.dataset.friendlyName = entity.friendly_name;
        datalist.appendChild(option);
    }
    valueCell.appendChild(datalist);
    input.placeholder = placeholder;
    input.addEventListener('change', autoSave);
    valueCell.appendChild(attachEntityDropdown(input, {
        datalistId, headerText: 'Home-Assistant-Automation',
        topAction: {label: '+ Neue Automation erstellen', onClick: openNewAutomationBuilder}
    }));
    row.appendChild(labelCell);
    row.appendChild(valueCell);
    tbody.appendChild(row);
    table.appendChild(tbody);
    return table;
}

function buildAutoManagedNumberControl(control) {
    const wrapper = document.createElement('div');
    wrapper.className = 'autoActionControl';

    const {title, checkmark} = buildAutoActionTitle(control, control.actionKeys[0]);
    wrapper.appendChild(title);

    // automationOnly-Steuerungen (PV-Einspeisung/§14a) sind nicht gegatet (siehe _action_ready_key
    // in app.py) - der Haken folgt dort weiter der alten "ist konfiguriert"-Logik statt eines Tests.
    const readyKey = control.automationOnly ? null : control.key;

    // automationOnly controls (kein sensorField, keine "Direkt steuern"-Option) sind immer
    // ha_automation - kein Dropdown noetig, es gibt ja nur die eine Variante.
    let variant = control.automationOnly ? 'ha_automation'
        : control.hasAutomationVariant ? ((configData['controlVariant'] || {})[control.key] || 'direct')
        : 'direct';

    let automationRow = null;
    if (control.hasAutomationVariant || control.automationOnly) {
        automationRow = buildAutomationEntityRow('HA-Automation auswählen',
            'Zum Auslösen dieser Aktion kannst du deine selber erstellte Automation hinterlegen. Der Zielwert für die Aktion wird als {{ target }} von Shyft übergeben.',
            control.key + '_ha_automation_entity', (configData['actorMappings'] || {})[control.key], 'z.B. automation.meine_aktion');
        automationRow.style.display = variant === 'ha_automation' ? '' : 'none';
        wrapper.appendChild(automationRow);
    }

    const status = document.createElement('div');
    status.className = 'autoActionStatus';
    status.textContent = 'Lade Status...';
    wrapper.appendChild(status);

    const hint = buildTestGateHint();
    wrapper.appendChild(hint);

    const controls = document.createElement('div');
    controls.className = 'autoActionButtons';

    const unitSuffix = control.unit ? ' ' + control.unit : '';
    const minusButton = control.onlyIncrement ? null : document.createElement('button');
    if (minusButton) {
        minusButton.type = 'button';
        minusButton.textContent = `Test: -${control.step}${unitSuffix}`;
    }

    const plusButton = document.createElement('button');
    plusButton.type = 'button';
    plusButton.textContent = control.onlyIncrement ? 'Test: Soll-Temperatur steuern' : `Test: +${control.step}${unitSuffix}`;

    const valueDisplay = document.createElement('span');
    valueDisplay.className = 'autoActionValue';
    valueDisplay.textContent = 'Aktueller Wert: –';

    // Fehlermeldung des Tests (control.onlyIncrement), die stehen bleiben soll, bis die Seite verlassen/neu
    // geladen wird - jeder refreshStatus()-Lauf (Nachlade-Timer, Aktualisierung von aussen) wuerde sie sonst mit
    // "Aktueller Wert: ..." ueberschreiben.
    let pinnedTestError = null;

    async function refreshStatus() {
        await refreshStatusInner();
        if (pinnedTestError) {
            valueDisplay.textContent = pinnedTestError;
            valueDisplay.className = 'autoActionValue';
        }
    }

    async function refreshStatusInner() {
        try {
            const result = await getJson(insideHomeAssistant + '/actions/' + control.key + '/status');
            if (!result.configured) {
                status.textContent = variant === 'ha_automation'
                    ? 'Wähle eine Automation für "' + control.titleLabel + '"'
                    : 'Befülle den Sensor "' + control.titleLabel + '"';
                status.className = 'autoActionStatus status-missing';
                // Deaktivierte Steuerung (Toggle aus): keine Fehlermeldung, auch wenn nichts eingerichtet ist
                if (isActionToggleOff(control.actionKeys[0])) {
                    status.textContent = '';
                    status.className = 'autoActionStatus';
                }
                checkmark.hidden = true;
                hint.hidden = true;
                if (minusButton) minusButton.disabled = true;
                plusButton.disabled = true;
                valueDisplay.textContent = 'Aktueller Wert: –';
                valueDisplay.className = 'autoActionValue';
                return;
            }
            if (minusButton) minusButton.disabled = false;
            plusButton.disabled = false;
            if (readyKey) applyTestGate(readyKey, checkmark, hint, true); else checkmark.hidden = false;
            if (variant === 'ha_automation') {
                status.textContent = '';
                status.className = 'autoActionStatus status-ok';
                return;
            }
            if (result.error) {
                status.textContent = 'Eingerichtet, aktueller Wert aber nicht lesbar: ' + result.error;
                status.className = 'autoActionStatus status-error';
                valueDisplay.textContent = 'Aktueller Wert: –';
                valueDisplay.className = 'autoActionValue';
            } else {
                status.textContent = '';
                status.className = 'autoActionStatus status-ok';
                valueDisplay.textContent = 'Aktueller Wert: ' + result.value + unitSuffix;
                valueDisplay.className = 'autoActionValue';
            }
        } catch (err) {
            console.log(err);
            status.textContent = 'Status konnte nicht geladen werden.';
            status.className = 'autoActionStatus status-error';
            checkmark.hidden = true;
            hint.hidden = true;
            valueDisplay.textContent = 'Aktueller Wert: –';
            valueDisplay.className = 'autoActionValue';
        }
    }

    function handleTestResult(result) {
        if (result.cancelled) {
            // Abgebrochen: weder bestanden noch fehlgeschlagen - Bereitschafts-Haken bleibt unveraendert.
            valueDisplay.textContent = result.message || 'Test abgebrochen';
            valueDisplay.className = 'autoActionValue';
            setTimeout(refreshStatus, 4000);
            return;
        }
        if (readyKey) markActionTested(readyKey, !!result.success);
        if (control.onlyIncrement && variant === 'direct') {
            if (result.success) {
                valueDisplay.textContent = `Erfolgreich: ${result.originalValue}${unitSuffix} → ${result.boostedValue}${unitSuffix} → zurückgesetzt.`;
                valueDisplay.className = 'autoActionValue testSuccess';
            } else {
                // Fehler bleiben stehen (siehe pinnedTestError), auch bei spaeteren refreshStatus()-Laeufen
                pinnedTestError = 'Fehler: ' + (result.message || 'unbekannt');
                valueDisplay.textContent = pinnedTestError;
                valueDisplay.className = 'autoActionValue';
            }
            // Backend hat das Zuruecksetzen schon synchron abgewartet - kein sofortiges
            // refreshStatus() (das wuerde die obige Meldung direkt wieder ueberschreiben),
            // sondern wie ueberall sonst erst nach einer kurzen Anzeigedauer. Bei einem Fehler
            // ist der Timer harmlos: refreshStatus() stellt die angepinnte Meldung wieder her.
            setTimeout(refreshStatus, 4000);
        } else if (result.success) {
            if (variant === 'ha_automation') {
                // fire-and-forget - there's no entity to poll back and confirm, unlike the
                // direct variant's cloud-device round-trip
                valueDisplay.textContent = 'Gesendet: ' + result.value + unitSuffix;
            } else {
                // devices reachable only via a manufacturer cloud API can take a while to
                // report the new value back, so show what we sent right away, then confirm
                valueDisplay.textContent = 'Gesendet: ' + result.value + unitSuffix + ' (wird geprüft...)';
                setTimeout(refreshStatus, 4000);
            }
            valueDisplay.className = 'autoActionValue testSuccess';
        } else {
            valueDisplay.textContent = 'Fehler: ' + (result.message || 'unbekannt');
            valueDisplay.className = 'autoActionValue';
        }
        if (readyKey) applyTestGate(readyKey, checkmark, hint, true);
    }

    const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

    // Fragt den Hintergrund-Test alle 3 s ab, zeigt den Fortschritt und liefert das Endergebnis. Einzelne
    // fehlgeschlagene Abfragen (kurzer Verbindungsabbruch) werden toleriert, der Test laeuft serverseitig weiter.
    async function pollTestUntilDone() {
        let consecutiveFailures = 0;
        for (let attempt = 0; attempt < 400; attempt++) {
            await sleep(3000);
            try {
                const status = await getJson(insideHomeAssistant + '/actions/' + control.key + '/test/status');
                consecutiveFailures = 0;
                if (status.state === 'done' && status.result) return status.result;
                if (status.state === 'idle') return {success: false, message: 'Der Test läuft nicht mehr (Add-on neu gestartet?)'};
                if (status.progress) valueDisplay.textContent = 'Teste … ' + status.progress;
            } catch (err) {
                console.log(err);
                if (++consecutiveFailures >= 10) return {success: false, message: 'Verbindung zum Add-on verloren - der Test läuft im Hintergrund weiter, bitte Seite neu laden und das Ergebnis prüfen'};
            }
        }
        return {success: false, message: 'Der Test dauert ungewöhnlich lange - bitte in der Wärmepumpen-App prüfen'};
    }

    // Beim Laden/Neuladen der Seite einen noch laufenden Test wieder aufgreifen
    async function resumeRunningTest() {
        try {
            const status = await getJson(insideHomeAssistant + '/actions/' + control.key + '/test/status');
            if (status.state !== 'running') return;
            if (minusButton) minusButton.disabled = true;
            plusButton.disabled = true;
            valueDisplay.className = 'autoActionValue testing';
            // Waehrend ein Test laeuft, ist der "Bitte testen"-Hinweis nur verwirrend (Nutzer-
            // Feedback) - applyTestGate() in handleTestResult() blendet ihn danach wieder passend ein.
            hint.hidden = true;
            valueDisplay.textContent = 'Teste … ' + (status.progress || '');
            // Laeuft noch ein Test (Seite neu geladen), das Test-Popup wieder daran anhaengen.
            const popup = status.sessionId ? openTestPopup('Test: ' + control.titleLabel, {sessionId: status.sessionId}) : null;
            const result = await pollTestUntilDone();
            handleTestResult(result);
            if (popup) await popup.finish(result);
        } catch (err) {
            console.log(err);
        } finally {
            if (minusButton) minusButton.disabled = false;
            plusButton.disabled = false;
        }
    }

    async function runTest(delta) {
        if (minusButton) minusButton.disabled = true;
        plusButton.disabled = true;
        valueDisplay.className = 'autoActionValue testing';
        hint.hidden = true;
        // control.onlyIncrement (bisher nur "Heizung Soll-Temperatur"): eigener Endpoint, der
        // serverseitig synchron erhoeht, auf Bestaetigung wartet UND danach IMMER zurueckstellt
        // (siehe /actions/heating_target_temp/test) - kann daher spuerbar laenger dauern als der
        // generische Delta-Test.
        valueDisplay.textContent = control.onlyIncrement && variant === 'direct' ? 'Teste … (kann mehrere Minuten dauern)' : 'Teste...';
        pinnedTestError = null;
        const popup = openTestPopup('Test: ' + control.titleLabel);
        let result = null;
        try {
            const response = await fetch(insideHomeAssistant + '/actions/' + control.key + '/test', {
                method: 'POST',
                headers: {'Content-Type': 'application/json', ...popup.headers},
                body: JSON.stringify({delta})
            });
            result = await response.json();
            // Langer Heizungs-Test: der POST startet ihn nur, das Ergebnis kommt per Abfrage (siehe
            // pollTestUntilDone) - eine einzige lange Anfrage brach an Proxys mit Zeitlimit ab.
            if (control.onlyIncrement && result.running) result = await pollTestUntilDone();
            handleTestResult(result);
        } catch (err) {
            console.log(err);
            if (control.onlyIncrement) pinnedTestError = 'Fehler beim Testen';
            valueDisplay.textContent = 'Fehler beim Testen';
            valueDisplay.className = 'autoActionValue';
        } finally {
            if (minusButton) minusButton.disabled = false;
            plusButton.disabled = false;
            // Ein durch den Test erledigtes Problem ("!" in der Geraete-Navigation) sofort neu bewerten.
            renderSystemHealth();
            await popup.finish(result);
        }
    }

    if (minusButton) minusButton.addEventListener('click', () => runTest(-control.step));
    plusButton.addEventListener('click', () => runTest(control.step));
    if (control.onlyIncrement) resumeRunningTest();

    if (minusButton) controls.appendChild(minusButton);
    controls.appendChild(plusButton);
    controls.appendChild(valueDisplay);
    wrapper.appendChild(controls);

    if (control.hasAutomationVariant) {
        wrapper.appendChild(buildAutomationExpertLink(control.key + '_variant', 'direct', variant === 'ha_automation', (active) => {
            variant = active ? 'ha_automation' : 'direct';
            automationRow.style.display = active ? '' : 'none';
            valueDisplay.textContent = 'Aktueller Wert: –';
            onControlVariantSaved(autoSave());
            refreshStatus();
        }));
    }

    wrapper.__refresh = refreshStatus;
    refreshStatus();

    return wrapper;
}

// Anzeigename einer Entitaet fuer kompakte Statuslisten: friendly_name aus HA, sonst die entity_id.
function entityFriendlyName(entityId) {
    const option = allSensorIdOptions.find(e => e.entity_id === entityId);
    return (option && option.friendly_name) || entityId;
}

// "Aktueller Status" der Schalt-Entitaeten einer Steuerung: bei einem Geraet wie bisher "Aktueller Status: An",
// bei mehreren je Geraet eine Zeile "Name: An/Aus". Erwartet die Eintraege {entity_id, value, error} aus
// /actions/<key>/status.
function describeSwitchStatuses(entities) {
    const label = e => e.error ? 'nicht lesbar' : (e.value === 'on' ? 'An' : 'Aus');
    if (entities.length === 1) return 'Aktueller Status: ' + label(entities[0]);
    return 'Aktueller Status:\n' + entities.map(e => entityFriendlyName(e.entity_id) + ': ' + label(e)).join('\n');
}

function buildAutoManagedSwitchControl(control) {
    const wrapper = document.createElement('div');
    wrapper.className = 'autoActionControl';

    const {title, checkmark} = buildAutoActionTitle(control, control.actionKeys[0]);
    wrapper.appendChild(title);

    const readyKey = control.key;
    let variant = control.hasAutomationVariant ? ((configData['controlVariant'] || {})[control.key] || 'direct') : 'direct';

    let automationRows = null;
    if (control.hasAutomationVariant) {
        automationRows = document.createElement('div');
        const actorMappings = configData['actorMappings'] || {};
        automationRows.appendChild(buildAutomationEntityRow('Sonstigen Verbraucher starten',
            'Automation, die beim Start dieser Aktion getriggert wird. Der Zielwert wird als {{ target }} übergeben.',
            'consumer_on_ha_automation_entity', actorMappings['consumer_on'], 'z.B. automation.verbraucher_starten'));
        automationRows.appendChild(buildAutomationEntityRow('Sonstigen Verbraucher beenden',
            'Automation, die beim Beenden dieser Aktion getriggert wird.',
            'consumer_off_ha_automation_entity', actorMappings['consumer_off'], 'z.B. automation.verbraucher_beenden'));
        automationRows.style.display = variant === 'ha_automation' ? '' : 'none';
        wrapper.appendChild(automationRows);
    }

    const status = document.createElement('div');
    status.className = 'autoActionStatus';
    status.textContent = 'Lade Status...';
    wrapper.appendChild(status);

    const hint = buildTestGateHint();
    wrapper.appendChild(hint);

    const controlsRow = document.createElement('div');
    controlsRow.className = 'autoActionButtons';

    const valueDisplay = document.createElement('span');
    valueDisplay.className = 'autoActionValue';
    valueDisplay.style.whiteSpace = 'pre-line';  // eine Zeile je Geraet bei mehreren Verbrauchern
    valueDisplay.textContent = 'Aktueller Status: –';

    // Single button instead of a toggle - it alternates Start/Ende on each click rather than
    // reflecting/setting an on/off state directly, since the ha_automation variant has no entity
    // to read a real state from in the first place.
    let nextPhase = 'start';
    const testButton = document.createElement('button');
    testButton.type = 'button';
    testButton.textContent = 'Test: Start';

    async function refreshStatus() {
        try {
            const result = await getJson(insideHomeAssistant + '/actions/' + control.key + '/status');
            if (!result.configured) {
                status.textContent = variant === 'ha_automation'
                    ? 'Befülle beide Automationsfelder für "' + control.titleLabel + '"'
                    : 'Befülle den Sensor "' + control.titleLabel + '"';
                status.className = 'autoActionStatus status-missing';
                // Deaktivierte Steuerung (Toggle aus): keine Fehlermeldung, auch wenn nichts eingerichtet ist
                if (isActionToggleOff(control.actionKeys[0])) {
                    status.textContent = '';
                    status.className = 'autoActionStatus';
                }
                checkmark.hidden = true;
                hint.hidden = true;
                testButton.disabled = true;
                valueDisplay.textContent = 'Aktueller Status: –';
                valueDisplay.className = 'autoActionValue';
                return;
            }
            testButton.disabled = false;
            applyTestGate(readyKey, checkmark, hint, true);
            if (variant === 'ha_automation') {
                status.textContent = '';
                status.className = 'autoActionStatus status-ok';
                return;
            }
            // Mehrere Verbraucher moeglich (siehe buildMultiSensorField): der Server liefert je Entitaet einen Eintrag.
            const entities = result.entities || [];
            const readable = entities.filter(e => !e.error);
            if (entities.length > 0 && readable.length === 0) {
                status.textContent = 'Eingerichtet, aktueller Status aber nicht lesbar: ' + entities[0].error;
                status.className = 'autoActionStatus status-error';
                valueDisplay.textContent = 'Aktueller Status: –';
                valueDisplay.className = 'autoActionValue';
            } else {
                status.textContent = entities.length > readable.length
                    ? 'Der Status von ' + (entities.length - readable.length) + ' Gerät(en) ist nicht lesbar.' : '';
                status.className = entities.length > readable.length ? 'autoActionStatus status-error' : 'autoActionStatus status-ok';
                valueDisplay.textContent = describeSwitchStatuses(entities);
                valueDisplay.className = 'autoActionValue';
                // next click should do the opposite of whatever the entities actually report: all on -> Ende,
                // otherwise (all off or mixed) -> Start, which switches every device on.
                const allOn = readable.length > 0 && readable.every(e => e.value === 'on');
                nextPhase = allOn ? 'stop' : 'start';
                testButton.textContent = nextPhase === 'start' ? 'Test: Start' : 'Test: Ende';
            }
        } catch (err) {
            console.log(err);
            status.textContent = 'Status konnte nicht geladen werden.';
            status.className = 'autoActionStatus status-error';
            checkmark.hidden = true;
            hint.hidden = true;
            valueDisplay.textContent = 'Aktueller Status: –';
            valueDisplay.className = 'autoActionValue';
        }
    }

    testButton.addEventListener('click', async () => {
        const phase = nextPhase;
        const popup = openTestPopup('Test: ' + control.titleLabel + ' (' + (phase === 'start' ? 'Start' : 'Ende') + ')');
        let outcome = null;
        testButton.disabled = true;
        valueDisplay.textContent = 'Teste...';
        valueDisplay.className = 'autoActionValue testing';
        hint.hidden = true;
        try {
            const response = await fetch(insideHomeAssistant + '/actions/' + control.key + '/test', {
                method: 'POST',
                headers: {'Content-Type': 'application/json', ...popup.headers},
                body: JSON.stringify({phase})
            });
            const result = await response.json();
            outcome = result;
            if (!result.cancelled) markActionTested(readyKey, !!result.success);
            if (result.success) {
                const phaseLabel = phase === 'start' ? 'Start' : 'Ende';
                if (variant === 'ha_automation') {
                    // fire-and-forget - no entity to poll back and confirm
                    valueDisplay.textContent = 'Gesendet: ' + phaseLabel;
                    nextPhase = phase === 'start' ? 'stop' : 'start';
                    testButton.textContent = nextPhase === 'start' ? 'Test: Start' : 'Test: Ende';
                } else {
                    valueDisplay.textContent = 'Gesendet: ' + phaseLabel + ' (wird geprüft...)';
                    setTimeout(refreshStatus, 4000);
                }
                valueDisplay.className = 'autoActionValue testSuccess';
            } else {
                valueDisplay.textContent = result.cancelled ? 'Test abgebrochen' : 'Fehler: ' + (result.message || 'unbekannt');
                valueDisplay.className = 'autoActionValue';
            }
            applyTestGate(readyKey, checkmark, hint, true);
        } catch (err) {
            console.log(err);
            valueDisplay.textContent = 'Fehler beim Testen';
            valueDisplay.className = 'autoActionValue';
        } finally {
            testButton.disabled = false;
            renderSystemHealth();
            await popup.finish(outcome);
        }
    });

    controlsRow.appendChild(testButton);
    controlsRow.appendChild(valueDisplay);
    wrapper.appendChild(controlsRow);

    if (control.hasAutomationVariant) {
        wrapper.appendChild(buildAutomationExpertLink(control.key + '_variant', 'direct', variant === 'ha_automation', (active) => {
            variant = active ? 'ha_automation' : 'direct';
            automationRows.style.display = active ? '' : 'none';
            valueDisplay.textContent = 'Aktueller Status: –';
            nextPhase = 'start';
            testButton.textContent = 'Test: Start';
            onControlVariantSaved(autoSave());
            refreshStatus();
        }));
    }

    wrapper.__refresh = refreshStatus;
    refreshStatus();

    return wrapper;
}

// "Auto laden" doesn't fit the uniform AUTO_MANAGED_CONTROLS shape: it's a manufacturer-varying
// command sequence (currently one recipe, "Dreistufig": set phase count, then Ampere, then start charging) plus
// an independent single-action "Laden beenden". Kept separate from AUTO_MANAGED_CONTROLS since the
// concrete kW->Phasen/Ampere math lives entirely server-side (see compute_charging_phases_and_amps).
// Domains eligible as a Befehl for a given integration section (e.g. "Auto laden" -> 'wallbox',
// "Warmwasserbereitung" -> 'waermepumpe'): generic controllable-entity domains, plus whatever
// domain(s) the currently selected integration(s) for that section belong to (e.g. 'easee',
// 'vicare') - so integration-specific services like easee.set_charger_phase_mode or a ViCare
// service show up as candidates too.
function getIntegrationServiceDomains(integrationKey) {
    const domains = new Set(['number', 'select', 'button', 'switch']);
    const selectedIds = currentIntegrationSelections[integrationKey] || [];
    for (const integration of integrationsData.integrations) {
        if (selectedIds.includes(integration.id)) {
            const match = integration.name.match(/\(([^)]+)\)$/);
            if (match) domains.add(match[1]);
        }
    }
    return domains;
}

// Devices belonging to the currently selected integration(s) for a given section - lets a service
// field with a "device" selector (e.g. easee.set_charger_phase_mode's device_id) be filled by
// picking from the user's own already-selected device instead of typing a device registry id by
// hand.
function getIntegrationDevices(integrationKey) {
    const selectedIds = currentIntegrationSelections[integrationKey] || [];
    const devices = [];
    for (const entryId of selectedIds) {
        for (const device of (integrationsData.deviceMap || {})[entryId] || []) {
            devices.push(device);
        }
    }
    return devices;
}

// Entity-ids belonging to the currently selected integration(s) for a given section - narrower than
// getIntegrationServiceDomains (Domaenen wie "number"/"switch" kommen in JEDER Integration vor, z.B.
// auch bei Wallbox oder Batterie) auf genau die tatsaechlich zugeordneten Geraete. Ohne dies wurden
// bei der Warmwasserbereitung u.a. Wallbox-/Batterie-Entitaeten als "Entity"-Kandidaten vorgeschlagen,
// nur weil sie zufaellig dieselbe Domaene hatten (Nutzer-Feedback: "nicht wallbox_ladestrom vorschlagen").
function getIntegrationEntityIds(integrationKey) {
    const selectedIds = currentIntegrationSelections[integrationKey] || [];
    const ids = new Set();
    for (const entryId of selectedIds) {
        for (const entityId of (integrationsData.entityMap || {})[entryId] || []) {
            ids.add(entityId);
        }
    }
    return ids;
}

// One field-set for a recipe stage's Home Assistant service: static fields (no fixed choices,
// e.g. device_id) get a single input shared across both branches; fields with a fixed set of
// choices (a "select" selector, e.g. easee.action_command's action_command) get one dropdown per
// branch (e.g. one under "Ladevorgang starten", one under "Ladevorgang beenden") since that's
// exactly the kind of field that differs between the two - the user never has to know or type the
// raw values, and the addon assembles the actual service-call data at runtime (see
// call_recipe_stage in app.py).
// inline=true (Befehl je Zweig, siehe buildBranchStage): der Block ist EIN Zweig - Befehl und alle seine Felder (auch
// die mit festen Auswahlwerten, als Dropdown) stehen direkt darunter; stageData ist {service, sharedFields}.
function buildBranchedStageFields(idPrefix, stageKey, label, tooltip, candidateServices, stageData, branchKeys, branchLabels, placeholderExample, amountUnit, showDot = true, integrationKey = null, inline = false) {
    const wrapper = document.createElement('div');
    wrapper.className = inline ? 'carChargeStage carChargeBranchBlock' : 'carChargeStage';
    // Aktuelle Feldwerte dieses Blocks (Startwerte aus der Konfiguration; applyState setzt sie fuer die Vorbelegung neu)
    let fieldValues = {...(stageData.sharedFields || {})};

    // marks this step on the continuous vertical line running down .carChargeStages (see CSS).
    // Single-stage recipes (e.g. "Warmwasserbereitung") aren't wrapped in .carChargeStages and
    // skip this - a lone dot with no line to sit on would misleadingly suggest a multi-step process.
    // Appended into the label cell itself further down (not here) and centered on it purely via CSS
    // (top:50% relative to that cell) - a fixed top:Xem guess never quite matched the real row
    // height, and a one-time JS offsetTop/offsetHeight measurement (tried before this) came out
    // wrong whenever the row wasn't actually laid out yet at measurement time (e.g. inside a still-
    // collapsed Geraete-Kachel) and never got recomputed after expanding it.
    const stageDot = showDot ? document.createElement('span') : null;
    if (stageDot) stageDot.className = 'carChargeStageDot';

    const serviceDatalistId = idPrefix + 'ServiceOptions_' + stageKey;
    const serviceDatalist = document.createElement('datalist');
    serviceDatalist.id = serviceDatalistId;
    // In einer Stufe mit fester Ziel-Einheit (amountUnit, aktuell nur "Amperezahl setzen" -> "A")
    // die Vorschlagsliste auf Services eingrenzen, die tatsaechlich ein Zahlen-Feld dieser Einheit
    // haben - integrationsunabhaengig ueber die vom Service deklarierte unit_of_measurement (siehe
    // /services in app.py), nicht per fest verdrahteter easee.*-Liste. Fallback: deklariert die
    // Integration an ihrem Number-Feld gar keine Einheit, wird die volle Liste gezeigt statt einer leeren.
    let stageServices = candidateServices;
    if (amountUnit) {
        const want = String(amountUnit).toLowerCase();
        const unitSynonyms = want === 'a' ? ['a', 'amp', 'amps', 'ampere', 'amperes'] : [want];
        const filtered = candidateServices.filter(s => (s.fields || []).some(
            f => f.isNumber && unitSynonyms.includes(String(f.unit || '').toLowerCase())));
        if (filtered.length > 0) stageServices = filtered;
    }
    for (const s of stageServices) {
        const option = document.createElement('option');
        option.value = s.service;
        option.textContent = s.label;
        serviceDatalist.appendChild(option);
    }
    wrapper.appendChild(serviceDatalist);

    const serviceTable = document.createElement('table');
    const serviceTbody = document.createElement('tbody');
    const serviceRow = document.createElement('tr');
    const serviceLabelCell = document.createElement('td');
    serviceLabelCell.className = 'carChargeStageLabelCell';
    serviceLabelCell.textContent = label;
    if (tooltip) serviceLabelCell.appendChild(buildTooltip(tooltip));
    if (stageDot) serviceLabelCell.appendChild(stageDot);
    const serviceValueCell = document.createElement('td');
    const serviceInput = document.createElement('input');
    serviceInput.id = idPrefix + stageKey + '_service';
    serviceInput.value = stageData.service || '';
    serviceInput.setAttribute('class', 'sensorInput');
    serviceInput.setAttribute('autocomplete', 'off');
    serviceInput.placeholder = placeholderExample;
    // Eigenes Panel statt nativem list=-Datalist-Popup (siehe attachEntityDropdown) - dessen Position
    // wird vom Browser selbst bestimmt und erschien in der HA-Ingress-Umgebung teils NEBEN statt
    // UNTER dem Feld (Nutzer-Feedback); mit dem eigenen Panel bestimmen wir die Position per CSS
    // selbst, wie bei jedem anderen Entitaets-Dropdown in diesem Addon.
    serviceValueCell.appendChild(wrapEntityInputWithClear(attachEntityDropdown(serviceInput, {datalistId: serviceDatalistId, headerText: 'Befehl'}), serviceInput));
    serviceRow.appendChild(serviceLabelCell);
    serviceRow.appendChild(serviceValueCell);
    serviceTbody.appendChild(serviceRow);
    serviceTable.appendChild(serviceTbody);
    wrapper.appendChild(serviceTable);

    const fieldsContainer = document.createElement('div');
    wrapper.appendChild(fieldsContainer);

    function renderFields() {
        fieldsContainer.innerHTML = '';
        const match = allServiceOptions.find(s => s.service === serviceInput.value);
        if (!match) return;
        const staticFields = inline ? match.fields : match.fields.filter(f => f.options.length === 0);
        const enumFields = inline ? [] : match.fields.filter(f => f.options.length > 0);

        // device-selector fields (e.g. device_id) are never shown at all - there's exactly one
        // device to mean (the already-selected integration's own), so saveConfigurationNow fills
        // it in directly via getIntegrationDevices() rather than rendering anything to pick.
        // In a stage that cares about an amount field (amountUnit set - currently only the
        // amperage stage), ALL number fields are hidden, not just the one matching that unit:
        // the matching one always gets the freshly computed value, and any other (e.g. Easee's
        // time_to_live) is config-once data that isn't worth a permanent input either - it just
        // keeps whatever was last configured (see readStageFromDom's previousSharedFields).
        const visibleStaticFields = staticFields.filter(f => !f.isDevice && !(amountUnit && f.isNumber));

        if (visibleStaticFields.length > 0) {
            const staticTable = document.createElement('table');
            const staticTbody = document.createElement('tbody');
            for (const field of visibleStaticFields) {
                const row = document.createElement('tr');
                const keyCell = document.createElement('td');
                keyCell.textContent = field.label;
                const valueCell = document.createElement('td');

                if (field.options.length > 0) {
                    // Feld mit festen Auswahlwerten (z.B. easee.action_command) - im Block je Zweig ein Dropdown
                    const select = document.createElement('select');
                    select.id = idPrefix + stageKey + '_field_' + field.name;
                    select.className = 'sensorInput';
                    for (const opt of field.options) {
                        const optionEl = document.createElement('option');
                        optionEl.value = opt.value;
                        optionEl.textContent = String(opt.label) === String(opt.value) ? opt.label : `${opt.label} (${opt.value})`;
                        select.appendChild(optionEl);
                    }
                    if (fieldValues[field.name] !== undefined) select.value = fieldValues[field.name];
                    select.addEventListener('change', autoSave);
                    valueCell.appendChild(select);
                    row.appendChild(keyCell);
                    row.appendChild(valueCell);
                    staticTbody.appendChild(row);
                    continue;
                }

                const input = document.createElement('input');
                input.id = idPrefix + stageKey + '_field_' + field.name;
                input.className = 'sensorInput';
                input.setAttribute('autocomplete', 'off');
                input.value = fieldValues[field.name] || '';
                let inputEl = input;
                if (field.isEntity) {
                    // an "entity_id" target selector (e.g. number.set_value) has no fixed
                    // choices of its own - offer a searchable dropdown of known entities
                    // instead of asking the user to type an id by hand, narrowed down by
                    // whichever of the two is given: the relevant unit (e.g. "A" for the
                    // amperage stage, so only Ladestrom-Entitäten show up) and/or the domain(s)
                    // of the section's own integration (e.g. "waermepumpe" for Warmwasserbereitung,
                    // via getIntegrationServiceDomains - the same domain set already used above to
                    // narrow the service suggestions) - without integrationKey, every entity in HA
                    // showed up here regardless of relevance (Nutzer-Feedback).
                    const entityDatalistId = idPrefix + 'EntityOptions_' + stageKey + '_' + field.name;
                    const entityDatalist = document.createElement('datalist');
                    entityDatalist.id = entityDatalistId;
                    const integrationEntityIds = integrationKey ? getIntegrationEntityIds(integrationKey) : null;
                    const candidates = allSensorIdOptions.filter(e => {
                        if (amountUnit && e.unit !== amountUnit) return false;
                        if (integrationKey && !getIntegrationServiceDomains(integrationKey).has(e.entity_id.split('.')[0])) return false;
                        // Domaene allein reicht nicht - "number"/"switch" etc. kommen in jeder
                        // Integration vor (siehe getIntegrationEntityIds). Nur anwenden, wenn das
                        // ausgewaehlte Geraet ueberhaupt Entitaeten hat (integrationsData.entityMap
                        // kann fuer manche Integrationen leer/unvollstaendig sein) - sonst lieber
                        // die (zu breite) Domaenen-Liste zeigen als versehentlich alles auszublenden.
                        if (integrationEntityIds && integrationEntityIds.size > 0 && !integrationEntityIds.has(e.entity_id)) return false;
                        return true;
                    });
                    if (integrationKey === 'waermepumpe') {
                        // Warmwasserbereitung: typischerweise ein Schalter/Relais, das meistens aus
                        // ist und nur einige Male am Tag fuer wenige Minuten bis 1-2 Stunden an -
                        // per Historie erkennbar (siehe scoreDhwSwitchCandidate/isIntermittentOnLike),
                        // ergaenzt die rein namensbasierte Vorsortierung um dieses Verhaltensmuster.
                        populateDhwSwitchDatalist(entityDatalist, candidates, {});
                        fetchEntityHistorySignals(candidates.map(e => e.entity_id)).then(signals => {
                            if (signals && Object.keys(signals).length > 0) populateDhwSwitchDatalist(entityDatalist, candidates, signals);
                        });
                    } else {
                        for (const entity of candidates) {
                            const option = document.createElement('option');
                            option.value = entity.entity_id;
                            option.textContent = entity.label;
                            if (entity.friendly_name) option.dataset.friendlyName = entity.friendly_name;
                            entityDatalist.appendChild(option);
                        }
                    }
                    fieldsContainer.appendChild(entityDatalist);
                    input.placeholder = amountUnit
                        ? `z.B. number.wallbox_ladestrom (gefiltert nach Einheit "${amountUnit}")`
                        : integrationKey === 'waermepumpe'
                            ? 'z.B. switch.warmwasser_boost'
                            : 'z.B. number.wallbox_ladestrom';
                    inputEl = attachEntityDropdown(input, {datalistId: entityDatalistId, headerText: 'Home-Assistant-Entität'});
                }
                input.addEventListener('change', autoSave);
                // "×" zum Loeschen der Eingabe: bei Entitaetsfeldern mit Dropdown-Pfeil, bei Textfeldern ohne. Nicht beim Feld
                // "option" von select.select_option - das wird bei einer Select-Entitaet durch ein Dropdown ersetzt (wireSelectEntityOptions).
                if (field.isEntity) {
                    inputEl = wrapEntityInputWithClear(inputEl, input);
                } else if (!(inline && serviceInput.value === 'select.select_option' && field.name === 'option')) {
                    inputEl = wrapEntityInputWithClear(inputEl, input, false);
                }
                valueCell.appendChild(inputEl);
                row.appendChild(keyCell);
                row.appendChild(valueCell);
                staticTbody.appendChild(row);
            }
            staticTable.appendChild(staticTbody);
            fieldsContainer.appendChild(staticTable);
            if (inline && serviceInput.value === 'select.select_option') {
                // im eigenen Container suchen - beim ersten Aufbau haengt der Block noch nicht im Dokument
                wireSelectEntityOptions(fieldsContainer.querySelector('[id="' + idPrefix + stageKey + '_field_entity_id"]'),
                    fieldsContainer.querySelector('[id="' + idPrefix + stageKey + '_field_option"]'));
            }
        }

        if (enumFields.length > 0) {
            const branchGroup = document.createElement('div');
            branchGroup.className = 'branchFieldsGroup';
            const branchTable = document.createElement('table');
            const branchTbody = document.createElement('tbody');
            for (let i = 0; i < branchKeys.length; i++) {
                const branchKey = branchKeys[i];
                for (const field of enumFields) {
                    const row = document.createElement('tr');
                    const keyCell = document.createElement('td');
                    // a single enum field is the common case (e.g. just "mode") - name the row
                    // after the branch itself ("Mit 1 Phase laden") rather than the field, since
                    // that's clearer than a generic field label repeated for every branch
                    keyCell.textContent = enumFields.length === 1 ? branchLabels[i] : `${branchLabels[i]}: ${field.label}`;
                    const valueCell = document.createElement('td');
                    const select = document.createElement('select');
                    select.id = idPrefix + stageKey + '_branch_' + branchKey + '_field_' + field.name;
                    select.className = 'sensorInput';
                    for (const opt of field.options) {
                        const optionEl = document.createElement('option');
                        optionEl.value = opt.value;
                        optionEl.textContent = String(opt.label) === String(opt.value) ? opt.label : `${opt.label} (${opt.value})`;
                        select.appendChild(optionEl);
                    }
                    const currentValue = ((stageData.branchFields || {})[branchKey] || {})[field.name];
                    if (currentValue !== undefined) select.value = currentValue;
                    select.addEventListener('change', autoSave);
                    valueCell.appendChild(select);
                    row.appendChild(keyCell);
                    row.appendChild(valueCell);
                    branchTbody.appendChild(row);
                }
            }
            branchTable.appendChild(branchTbody);
            branchGroup.appendChild(branchTable);
            fieldsContainer.appendChild(branchGroup);
        }
    }

    serviceInput.addEventListener('change', () => {
        renderFields();
        autoSave();
    });
    renderFields();

    // Fuer die Vorbelegung des zweiten Zweigs (siehe buildBranchStage): Befehl + Feldwerte auslesen bzw. setzen.
    // Kopiert wird nur der Befehl und die Entitaet - alle anderen Felder (Dropdowns, Optionen, Werte) sollen je Zweig verschieden sein.
    wrapper.getState = () => {
        const state = {service: serviceInput.value, fields: {}};
        const match = allServiceOptions.find(s => s.service === serviceInput.value);
        if (match) {
            for (const field of match.fields) {
                if (!(field.isEntity || field.name === 'entity_id')) continue;
                const el = document.getElementById(idPrefix + stageKey + '_field_' + field.name);
                if (el) state.fields[field.name] = el.value;
            }
        }
        return state;
    };
    wrapper.applyState = (state) => {
        serviceInput.value = state.service;
        fieldValues = {...state.fields};
        renderFields();
    };

    return wrapper;
}

// Zu einem select.select_option-Block: sobald eine Select-Entitaet gewaehlt ist, wird das Feld "option" zu einem
// Dropdown mit den Optionen dieser Entitaet (Attribut "options", siehe /entity-select-options in app.py) - der Nutzer
// muss den genauen Text nicht kennen. Ohne Treffer (Entitaet unbekannt/leer, Abruf fehlgeschlagen) bleibt das Textfeld.
function wireSelectEntityOptions(entityInput, optionInput) {
    if (!entityInput || !optionInput) return;
    const textInput = optionInput;
    let currentField = textInput;
    let requestToken = 0;
    let firstRun = true;

    function useTextInput() {
        if (currentField === textInput) return;
        textInput.value = currentField.value;
        currentField.replaceWith(textInput);
        currentField = textInput;
    }

    async function refresh() {
        const entityId = entityInput.value.trim();
        const token = ++requestToken;
        if (!/^select\.[a-z0-9_]+$/.test(entityId)) {
            useTextInput();
            return;
        }
        let options = [];
        try {
            options = await getJson(insideHomeAssistant + '/entity-select-options?entity_id=' + encodeURIComponent(entityId));
        } catch (err) {
            options = [];
        }
        if (token !== requestToken) return;
        if (!Array.isArray(options) || options.length === 0) {
            useTextInput();
            return;
        }
        const select = document.createElement('select');
        select.id = textInput.id;
        select.className = 'sensorInput';
        // Beim ersten Aufbau bleibt der gespeicherte Wert; wechselt der Nutzer die Entitaet, gilt der alte Wert nur, wenn die neue ihn auch kennt
        let previous = currentField.value;
        const wasFirstRun = firstRun;
        if (!firstRun && !options.includes(previous)) previous = '';
        firstRun = false;
        const values = options.slice();
        if (previous && !values.includes(previous)) values.unshift(previous);
        for (const value of values) {
            const optionEl = document.createElement('option');
            optionEl.value = value;
            optionEl.textContent = value;
            select.appendChild(optionEl);
        }
        select.value = previous && values.includes(previous) ? previous : values[0];
        select.addEventListener('change', autoSave);
        currentField.replaceWith(select);
        currentField = select;
        // Dropdown zeigt sofort einen Wert (den ersten) - der muss auch gespeichert werden, nicht nur angezeigt
        if (!previous && !wasFirstRun) autoSave();
    }

    entityInput.addEventListener('change', refresh);
    refresh();
}

// Stufe mit Zweigen ("1. Phasenanzahl setzen", "3. Ladevorgang steuern"): Kopfzeile mit Stufen-Beschriftung, darunter je Zweig
// ein eigener Block mit Befehl + dessen Feldern (siehe buildBranchedStageFields mit inline=true) - so darf jeder Zweig einen
// anderen Befehl haben (z.B. switch.turn_on / switch.turn_off) oder denselben mit anderen Werten (z.B. easee.action_command).
// Vorbelegung: Ist der letzte Zweig noch leer, uebernimmt er Befehl und Entitaet des ersten, solange der
// Nutzer ihn nicht selbst angefasst hat.
function buildBranchStage(idPrefix, stageKey, label, tooltip, candidateServices, stageData, branchKeys, branchLabels, placeholderExample, integrationKey) {
    const wrapper = document.createElement('div');
    wrapper.className = 'carChargeStage';

    const headerTable = document.createElement('table');
    const headerTbody = document.createElement('tbody');
    const headerRow = document.createElement('tr');
    const headerCell = document.createElement('td');
    headerCell.className = 'carChargeStageLabelCell';
    headerCell.textContent = label;
    headerCell.appendChild(buildTooltip(tooltip));
    const stageDot = document.createElement('span');
    stageDot.className = 'carChargeStageDot';
    headerCell.appendChild(stageDot);
    headerRow.appendChild(headerCell);
    headerTbody.appendChild(headerRow);
    headerTable.appendChild(headerTbody);
    wrapper.appendChild(headerTable);

    const branches = stageToBranches(stageData, branchKeys).branches;
    const blocks = branchKeys.map((key, i) => {
        const block = buildBranchedStageFields(idPrefix, stageKey + '_' + key, branchLabels[i], '', candidateServices,
            branches[key], [], [], placeholderExample, undefined, false, integrationKey, true);
        wrapper.appendChild(block);
        return block;
    });

    if (blocks.length > 1) {
        const first = blocks[0];
        const last = blocks[blocks.length - 1];
        let following = !branches[branchKeys[branchKeys.length - 1]].service;
        last.addEventListener('change', () => {
            following = false;
        });
        first.addEventListener('change', () => {
            if (!following) return;
            const state = first.getState();
            if (!state.service) return;
            last.applyState(state);
            autoSave();
        });
    }
    return wrapper;
}

function buildCarChargeControl() {
    const wrapper = document.createElement('div');
    wrapper.className = 'autoActionControl';

    const {title, checkmark} = buildAutoActionTitle({titleLabel: 'Auto laden'}, 'car_charge_start');
    // Die Titelzeile IST die grosse Ueberschrift "Auto laden" (Haken + Toggle rechts daneben) - frueher folgte
    // nach einer eigenen kleinen Titelzeile mit dem Toggle noch eine zweite, gleichlautende Ueberschrift.
    title.classList.add('sectionSubHeading');
    wrapper.appendChild(title);

    const recipe = configData['carChargeRecipe'] || {};
    const phaseCountStage = recipe.phaseCount || {};
    const amperageStage = recipe.amperage || {};
    const controlStage = recipe.control || {};
    const carChargeHint = buildTestGateHint();
    // Als Funktion: Der Hinweis muss auch erscheinen, wenn die Steuerung erst nach dem Aufbau der Kachel ausgefuellt wird
    // (von Hand oder per Community-Vorschlag) - autoSave bewertet ihn nach jedem Speichern neu (reapplyTestGates).
    applyTestGate('car_charge_start', checkmark, carChargeHint, () => {
        const current = configData['carChargeRecipe'] || {};
        const currentAmperage = current.amperage || {};
        return current.type === 'ha_automation'
            ? !!current.haAutomationEntityId
            : current.type === 'three_stage' && isBranchStageComplete(current.phaseCount, CAR_CHARGE_STAGE_BRANCHES.phaseCount.keys)
                && !!currentAmperage.service && (currentAmperage.amountFields || []).length > 0
                && isBranchStageComplete(current.control, CAR_CHARGE_STAGE_BRANCHES.control.keys);
    });

    const candidateServices = allServiceOptions.filter(s => getIntegrationServiceDomains('wallbox').has(s.service.split('.')[0]));

    // Standard ist immer die dreistufige Steuerung; die HA-Automation erreicht man nur ueber den Textlink
    // am Ende der Kachel (siehe buildAutomationExpertLink).
    let carChargeAutomationActive = recipe.type === 'ha_automation';

    const stagesWrapper = document.createElement('div');
    stagesWrapper.className = 'carChargeStages';
    // a single continuous line (border-left on stagesWrapper itself, see .carChargeStages)
    // now runs alongside all three numbered steps, with a dot marking each one (see the
    // "stageDot" appended inside buildBranchedStageFields) - replaces the old per-gap connector
    stagesWrapper.appendChild(buildBranchStage('car_charge_', 'phaseCount', '1. Phasenanzahl setzen',
        'Befehl, mit dem die Phasenzahl an deiner Wallbox eingestellt wird - getrennt für 1 und 3 Phasen (z.B. dieselbe Select-Entität mit unterschiedlicher Option, oder zwei verschiedene Befehle).',
        candidateServices, phaseCountStage,
        CAR_CHARGE_STAGE_BRANCHES.phaseCount.keys, CAR_CHARGE_STAGE_BRANCHES.phaseCount.labels,
        'z.B. set_charger_phase_mode', 'wallbox'));
    stagesWrapper.appendChild(buildBranchedStageFields('car_charge_', 'amperage', '2. Amperezahl setzen',
        'Befehl, mit dem die Ladestromstärke (Ampere) an deiner Wallbox eingestellt wird. Wähle die Entität, die den Ladestrom entgegennimmt (meist eine number-Entität mit Einheit "A") - das Addon berechnet die passende Amperezahl aus dem Ziel-kW-Wert von shyft-power und sendet sie automatisch.',
        candidateServices, amperageStage,
        CAR_CHARGE_STAGE_BRANCHES.amperage.keys, CAR_CHARGE_STAGE_BRANCHES.amperage.labels,
        'z.B. set_value', CAR_CHARGE_STAGE_BRANCHES.amperage.amountUnit, true, 'wallbox'));
    stagesWrapper.appendChild(buildBranchStage('car_charge_', 'control', '3. Ladevorgang steuern',
        'Befehl, mit dem der Ladevorgang gestartet bzw. beendet wird - getrennt für Starten und Beenden (z.B. switch.turn_on / switch.turn_off, oder derselbe Befehl mit unterschiedlicher Option).',
        candidateServices, controlStage,
        CAR_CHARGE_STAGE_BRANCHES.control.keys, CAR_CHARGE_STAGE_BRANCHES.control.labels,
        'z.B. action_command', 'wallbox'));
    stagesWrapper.style.display = carChargeAutomationActive ? 'none' : '';
    wrapper.appendChild(stagesWrapper);

    // "HA-Automation" is the alternative to the 3-stage recipe: instead of the addon driving
    // individual services itself, it just triggers the user's own automation with target/phase
    // as template variables ({{ target }}, {{ phase }}) - see trigger_ha_automation_recipe in
    // app.py. Only ever one or the other is shown, matching the current variant.
    const automationWrapper = document.createElement('div');
    const automationTable = document.createElement('table');
    const automationTbody = document.createElement('tbody');
    const automationRow = document.createElement('tr');
    const automationLabelCell = document.createElement('td');
    automationLabelCell.textContent = 'HA-Automation auswählen';
    automationLabelCell.appendChild(buildTooltip('Zum Starten bzw. Beenden einer Shyft-Aktion kannst du deine selber erstellte Automation hinterlegen. Der Zielwert für die Aktion wird als {{ target }} von Shyft übergeben, und ob gerade gestartet oder beendet wird als {{ phase }} ("start"/"stop").'));
    const automationValueCell = document.createElement('td');
    const automationInput = document.createElement('input');
    automationInput.id = 'car_charge_ha_automation_entity';
    automationInput.className = 'sensorInput';
    automationInput.setAttribute('autocomplete', 'off');
    automationInput.value = recipe.haAutomationEntityId || '';
    const automationDatalistId = 'carChargeAutomationOptions';
    const automationDatalist = document.createElement('datalist');
    automationDatalist.id = automationDatalistId;
    for (const entity of allSensorIdOptions.filter(e => e.entity_id.startsWith('automation.'))) {
        const option = document.createElement('option');
        option.value = entity.entity_id;
        option.textContent = entity.label;
        if (entity.friendly_name) option.dataset.friendlyName = entity.friendly_name;
        automationDatalist.appendChild(option);
    }
    automationValueCell.appendChild(automationDatalist);
    automationInput.placeholder = 'z.B. automation.mein_auto_laden';
    automationInput.addEventListener('change', autoSave);
    automationValueCell.appendChild(attachEntityDropdown(automationInput, {
        datalistId: automationDatalistId, headerText: 'Home-Assistant-Automation',
        topAction: {label: '+ Neue Automation erstellen', onClick: openNewAutomationBuilder}
    }));
    automationRow.appendChild(automationLabelCell);
    automationRow.appendChild(automationValueCell);
    automationTbody.appendChild(automationRow);
    automationTable.appendChild(automationTbody);
    automationWrapper.appendChild(automationTable);
    automationWrapper.style.display = carChargeAutomationActive ? '' : 'none';
    wrapper.appendChild(automationWrapper);

    const status = document.createElement('div');
    status.className = 'autoActionStatus';
    wrapper.appendChild(status);

    wrapper.appendChild(carChargeHint);

    const controlsRow = document.createElement('div');
    controlsRow.className = 'autoActionButtons';

    const wallboxStatusDisplay = document.createElement('span');
    wallboxStatusDisplay.className = 'autoActionValue';

    function refreshWallboxStatus() {
        wallboxStatusDisplay.className = 'autoActionValue';
        const wallboxEntity = (configData['sensorMappings'] || {})['wallbox_plugged'] || '';
        if (!wallboxEntity) {
            wallboxStatusDisplay.textContent = 'Wallbox-Status: – (kein Sensor zugeordnet)';
            return;
        }
        const match = allSensorIdOptions.find(e => e.entity_id === wallboxEntity);
        wallboxStatusDisplay.textContent = 'Wallbox-Status: ' + (match ? match.state : '–');
    }

    // Nach jedem erfolgreichen Schritt eine kurze Pause, bevor der naechste startet - genug Zeit,
    // damit der Wallbox-Status-Sensor (siehe refreshWallboxStatus) den neuen Zustand einigermassen
    // widerspiegelt, ohne fuer eine harte Bestaetigung auf den Sensor selbst zu warten (Nutzer-
    // Vorgabe: "sobald das (ungefähr) bestätigt ist").
    const WALLBOX_TEST_STEP_PAUSE_MS = 4000;

    // Ein einziger Testlauf statt separater Buttons je Schritt (Nutzer-Vorgabe): 2,3 kW laden (1
    // Phase), dann 6,9 kW laden (3 Phasen - beide Werte decken je einen Zweig von
    // compute_charging_phases_and_amps ab), dann Laden beenden. Nur wenn alle drei Schritte
    // erfolgreich waren, gilt der Test als bestanden.
    const testButton = document.createElement('button');
    testButton.type = 'button';
    testButton.textContent = 'Test: Laden starten und beenden';
    testButton.addEventListener('click', async () => {
        testButton.disabled = true;
        wallboxStatusDisplay.className = 'autoActionValue testing';
        carChargeHint.hidden = true;
        const popup = openTestPopup('Test: Laden starten und beenden');
        let startedCharging = false;
        let ok = true;
        let cancelled = false;
        let failMessage = '';
        let unverifiedSteps = 0;
        let unverifiedStop = false;
        try {
            for (const targetKw of [2.3, 6.9]) {
                const kwLabel = targetKw.toFixed(1).replace('.', ',');
                popup.log(`Teil ${targetKw === 2.3 ? 1 : 2} von 2: mit ${kwLabel} kW laden`, 'info');
                // three sequential HA calls with a 10s pause between each (see
                // CHARGING_STAGE_DELAY_SECONDS in app.py) add up to a noticeable wait - let the
                // user know it's not stuck
                status.textContent = `Teste: mit ${kwLabel} kW laden (ca. 30 s bis 1,5 min - es wird geprüft, ob die Wallbox wirklich lädt...)`;
                status.className = 'autoActionStatus';
                const response = await fetch(insideHomeAssistant + '/actions/car_charge_start/test', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json', ...popup.headers},
                    body: JSON.stringify({targetKw})
                });
                const result = await response.json();
                // commandsSent: die Befehle sind rausgegangen (auch wenn die Wallbox danach nicht laedt) - "Laden
                // beenden" muss dann trotzdem folgen.
                if (result.commandsSent) startedCharging = true;
                if (result.cancelled) {
                    cancelled = true;
                    ok = false;
                    failMessage = 'Test abgebrochen';
                    break;
                }
                if (!result.success) {
                    ok = false;
                    failMessage = `Fehler bei ${kwLabel} kW: ` + (result.message || 'unbekannt');
                    break;
                }
                if (result.verified === false) unverifiedSteps++;
                startedCharging = true;
                refreshWallboxStatus();
                popup.log(`Pause ${WALLBOX_TEST_STEP_PAUSE_MS / 1000} s, damit der Wallbox-Status nachzieht …`, 'wait');
                await new Promise(resolve => setTimeout(resolve, WALLBOX_TEST_STEP_PAUSE_MS));
                if (popup.isCancelRequested()) {
                    cancelled = true;
                    ok = false;
                    failMessage = 'Test abgebrochen';
                    break;
                }
            }
            // Laden auch nach einem fehlgeschlagenen Zwischenschritt beenden, wenn tatsaechlich
            // gestartet wurde - die Wallbox soll nach einem Testlauf nie einfach weiterladen.
            if (startedCharging) {
                status.textContent = 'Teste: Laden beenden...';
                status.className = 'autoActionStatus';
                const stopResponse = await fetch(insideHomeAssistant + '/actions/car_charge_stop/test', {method: 'POST', headers: popup.headers});
                const stopResult = await stopResponse.json();
                if (!stopResult.success) {
                    ok = false;
                    failMessage = failMessage || ('Fehler beim Beenden: ' + (stopResult.message || 'unbekannt'));
                } else if (stopResult.verified === false) {
                    unverifiedStop = true;
                }
            }
            if (!cancelled) markActionTested('car_charge_start', ok);
            applyTestGate('car_charge_start', checkmark, carChargeHint, true);
            if (cancelled) {
                status.textContent = 'Test abgebrochen' + (startedCharging ? ' - der Stopp-Befehl wurde gesendet. Bitte prüfe kurz in deiner Wallbox-App, ob die Wallbox nicht mehr lädt.' : '.');
                status.className = 'autoActionStatus';
                wallboxStatusDisplay.className = 'autoActionValue';
            } else if (ok) {
                status.textContent = 'Erfolgreich: 2,3 kW → 6,9 kW → Laden beendet.'
                    + (unverifiedSteps > 0 || unverifiedStop ? ' (Ladeleistung konnte nicht geprüft werden - Sensor "Wallbox: Ladestrom" nicht lesbar.)' : ' Die Wallbox hat erfolgreich geladen und das Laden wurde nachweislich beendet.');
                status.className = 'autoActionStatus status-ok';
                wallboxStatusDisplay.className = 'autoActionValue testSuccess';
            } else {
                status.textContent = failMessage || 'Fehler beim Testen';
                status.className = 'autoActionStatus status-error';
                wallboxStatusDisplay.className = 'autoActionValue';
            }
        } catch (err) {
            console.log(err);
            status.textContent = 'Fehler beim Testen';
            status.className = 'autoActionStatus status-error';
            wallboxStatusDisplay.className = 'autoActionValue';
            ok = false;
            failMessage = failMessage || 'Fehler beim Testen';
            markActionTested('car_charge_start', false);
            applyTestGate('car_charge_start', checkmark, carChargeHint, true);
        } finally {
            testButton.disabled = false;
            setTimeout(refreshWallboxStatus, 4000);
            await popup.finish({success: ok && !cancelled, cancelled, message: failMessage});
        }
    });

    controlsRow.appendChild(testButton);
    controlsRow.appendChild(wallboxStatusDisplay);
    wrapper.appendChild(controlsRow);

    wrapper.appendChild(buildAutomationExpertLink('car_charge_recipe_type', 'three_stage', carChargeAutomationActive, (active) => {
        carChargeAutomationActive = active;
        stagesWrapper.style.display = active ? 'none' : '';
        automationWrapper.style.display = active ? '' : 'none';
        onControlVariantSaved(autoSave());
    }));

    wrapper.__refresh = refreshWallboxStatus;
    refreshWallboxStatus();

    return wrapper;
}

// "Warmwasserbereitung" is a single fixed action (e.g. a Wärmepumpe-integration's "one-time DHW
// charge" service) rather than a multi-stage recipe like "Auto laden" - one service+field picker,
// filtered to the selected Wärmepumpe integration's own domain/device, no branches needed.
function buildHotWaterControl() {
    const wrapper = document.createElement('div');
    wrapper.className = 'autoActionControl';

    const {title, checkmark} = buildAutoActionTitle({titleLabel: 'Warmwasserbereitung'}, 'hot_water');
    wrapper.appendChild(title);

    const recipe = configData['hotWaterRecipe'] || {};
    // Standard ist immer die direkte Entitaets-Steuerung; die HA-Automation erreicht man nur ueber den
    // Textlink am Ende der Kachel (siehe buildAutomationExpertLink).
    let variant = recipe.type === 'ha_automation' ? 'ha_automation' : 'direct';
    const hotWaterHint = buildTestGateHint();
    applyTestGate('hot_water', checkmark, hotWaterHint,
        variant === 'ha_automation' ? !!recipe.haAutomationEntityId : !!recipe.service);

    const candidateServices = allServiceOptions.filter(s => getIntegrationServiceDomains('waermepumpe').has(s.service.split('.')[0])
        && !HOT_WATER_FORBIDDEN_SERVICES.has(s.service));
    const stageWrapper = buildBranchedStageFields('hot_water_', 'hotWater', 'Befehl',
        'Befehl, mit dem die (einmalige) Warmwasserbereitung an deiner Wärmepumpe aktiviert wird.',
        candidateServices, recipe, [], [], 'z.B. activate_onetimecharge', undefined, false, 'waermepumpe');
    stageWrapper.style.display = variant === 'direct' ? '' : 'none';
    wrapper.appendChild(stageWrapper);

    const automationRow = buildAutomationEntityRow('HA-Automation auswählen',
        'Zum Auslösen der Warmwasserbereitung kannst du deine selber erstellte Automation hinterlegen.',
        'hot_water_ha_automation_entity', recipe.haAutomationEntityId, 'z.B. automation.warmwasser_starten');
    automationRow.style.display = variant === 'ha_automation' ? '' : 'none';
    wrapper.appendChild(automationRow);

    const automationInput = automationRow.querySelector('input');
    function refreshCheckmark() {
        let configured;
        if (variant === 'ha_automation') {
            configured = !!automationInput.value;
        } else if (variant === 'direct') {
            // Im eigenen Block suchen: beim ersten Aufbau haengt die Kachel noch nicht im Dokument
            const serviceInput = stageWrapper.querySelector('[id="hot_water_hotWater_service"]');
            configured = !!(serviceInput && serviceInput.value);
        } else {
            configured = false;
        }
        applyTestGate('hot_water', checkmark, hotWaterHint, configured);
    }
    automationInput.addEventListener('change', refreshCheckmark);
    // change blubbert aus dem Befehls-Feld (auch ueber das "×") bis zum Block - der Listener haengt
    // deshalb am Block statt per getElementById am (beim Aufbau noch nicht im Dokument liegenden) Feld.
    stageWrapper.addEventListener('change', refreshCheckmark);

    const status = document.createElement('div');
    status.className = 'autoActionStatus';
    wrapper.appendChild(status);

    wrapper.appendChild(hotWaterHint);

    const controlsRow = document.createElement('div');
    controlsRow.className = 'autoActionButtons';

    const statusDisplay = document.createElement('span');
    statusDisplay.className = 'autoActionValue';

    // Zeigt den mapped "Warmwasser gerade erwärmt? An/Aus"-Sensor (heatpump_dhw_on_off) - genau
    // das, was der Test unten prueft, statt des davon unabhaengigen "Warmwassermodus aktiviert?"-
    // Sensors (heatpump_dhw_activated, der nur meldet OB die Funktion an der Waermepumpe generell
    // aktiviert ist, nicht ob gerade tatsaechlich erwaermt wird).
    function refreshHotWaterStatus() {
        statusDisplay.className = 'autoActionValue';
        const entity = (configData['sensorMappings'] || {})['heatpump_dhw_on_off'] || '';
        if (!entity) {
            statusDisplay.textContent = 'Warmwasser gerade erwärmt? Aktueller Status: – (kein Sensor zugeordnet)';
            return;
        }
        const match = allSensorIdOptions.find(e => e.entity_id === entity);
        const rawState = match ? match.state : null;
        // rohe HA-Zustaende ("on"/"off") uebersetzen statt sie unuebersetzt anzuzeigen - wie ueberall
        // sonst im Addon (siehe z.B. formatEntityDisplay-Umgebung), nur hier bisher vergessen.
        const displayState = rawState === 'on' ? 'An' : rawState === 'off' ? 'Aus' : (rawState || '–');
        statusDisplay.textContent = 'Warmwasser gerade erwärmt? Aktueller Status: ' + displayState;
    }

    // Ein einziger Test fuer die komplette Warmwasserbereitung (ersetzt die frueher getrennten
    // "Test: Warmwasserbereitung"/"Test: Solltemperatur"-Buttons): erhoeht die Solltemperatur um
    // 5 °C, loest die Aktivierung aus, wartet serverseitig bis zu 3 min darauf, dass "Warmwasser
    // gerade erwärmt?" auf An springt, und setzt die Solltemperatur danach wieder zurueck (siehe
    // /actions/hot_water_target_temp/test) - kann deshalb spuerbar laenger dauern als ein normaler
    // Testklick.
    const testButton = document.createElement('button');
    testButton.type = 'button';
    testButton.textContent = 'Test: Warmwasserbereitung';
    testButton.addEventListener('click', async () => {
        testButton.disabled = true;
        status.textContent = 'Teste... (kann bis zu 3 Minuten dauern)';
        status.className = 'autoActionStatus';
        statusDisplay.className = 'autoActionValue testing';
        hotWaterHint.hidden = true;
        const popup = openTestPopup('Test: Warmwasserbereitung');
        let outcome = null;
        let success = false;
        try {
            const response = await fetch(insideHomeAssistant + '/actions/hot_water_target_temp/test', {method: 'POST', headers: popup.headers});
            const result = await response.json();
            outcome = result;
            success = !!result.success;
            if (!result.cancelled) markActionTested('hot_water', success);
            if (result.cancelled) {
                status.textContent = 'Test abgebrochen.';
                status.className = 'autoActionStatus';
            } else if (success) {
                // Wie bei der Heizung zeigt nur das grüne Häkchen (applyTestGate unten) den bestandenen Test an - kein Meldungstext.
                status.textContent = '';
                status.className = 'autoActionStatus';
            } else {
                status.textContent = 'Fehler: ' + (result.message || 'unbekannt');
                status.className = 'autoActionStatus status-error';
            }
            if (result.activated && !success) {
                status.textContent += ' Der Test beendet die Warmwasserbereitung nicht. Bitte manuell beenden!';
            }
            applyTestGate('hot_water', checkmark, hotWaterHint, true);
        } catch (err) {
            console.log(err);
            status.textContent = 'Fehler beim Testen';
            status.className = 'autoActionStatus status-error';
        } finally {
            testButton.disabled = false;
            // allSensorIdOptions ist vom Seitenladen/letzten Live-Refresh - nach dem Test frisch holen,
            // sonst zeigt die Status-Zeile noch den Zustand von vor dem Test.
            try {
                allSensorIdOptions = await getJson(sensorIdsUri);
            } catch (err) {
                console.log(err);
            }
            refreshHotWaterStatus();
            // refreshHotWaterStatus() setzt statusDisplay wieder auf Grau zurueck (Default) - bei
            // erfolgreichem Test erst DANACH auf Gruen ueberschreiben, siehe Anforderung "geänderten
            // Wert in grün anzeigen".
            if (success) statusDisplay.className = 'autoActionValue testSuccess';
            await popup.finish(outcome);
        }
    });

    controlsRow.appendChild(testButton);
    controlsRow.appendChild(statusDisplay);
    wrapper.appendChild(controlsRow);

    wrapper.appendChild(buildAutomationExpertLink('hot_water_variant', 'direct', variant === 'ha_automation', (active) => {
        variant = active ? 'ha_automation' : 'direct';
        stageWrapper.style.display = active ? 'none' : '';
        automationRow.style.display = active ? '' : 'none';
        refreshCheckmark();
        onControlVariantSaved(autoSave());
    }));

    wrapper.__refresh = refreshHotWaterStatus;
    refreshHotWaterStatus();

    return wrapper;
}

function buildMappingTable(keys, mappingData, helpInfo, valuePostfix, getDatalistId, showLiveValue, toggleData, onChange) {
    const table = document.createElement('table');

    const tbody = document.createElement('tbody');
    for (const key of keys) {
        // Schalter stehen seit 0.0.45.255 auf der Gerätesteuerung-Seite (siehe renderControlToggles) - hier keine mehr.
        const hasToggle = false;
        tbody.appendChild(buildMappingRow(key, mappingData[key] || '', helpInfo, valuePostfix, getDatalistId(key), showLiveValue, hasToggle ? (toggleData[key] !== false) : null, onChange));
    }
    table.appendChild(tbody);

    return table;
}

function buildBareToggleSwitch(checked) {
    const label = document.createElement('label');
    label.className = 'toggleSwitch';
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = checked;
    const slider = document.createElement('span');
    slider.className = 'toggleSlider';
    label.appendChild(input);
    label.appendChild(slider);
    return label;
}

function buildToggleSwitch(id, checked) {
    const label = buildBareToggleSwitch(checked);
    const input = label.querySelector('input');
    input.id = id;
    // Aktions-Toggles sofort in configData uebernehmen (nicht erst nach dem Speichern), damit Hinweise/Warnungen
    // einer deaktivierten Steuerung gleich verschwinden bzw. wieder erscheinen (Benachrichtigungs-Toggles nicht).
    if (id.endsWith(ACTION_TOGGLE_POSTFIX) && !id.startsWith('notification_')) {
        const toggleKey = id.slice(0, -ACTION_TOGGLE_POSTFIX.length);
        input.addEventListener('change', () => {
            configData['actionTypeEnabled'] = {...(configData['actionTypeEnabled'] || {}), [toggleKey]: input.checked};
            reapplyTestGates();
            // Aktionskarten sofort aus- bzw. wieder eingrauen (siehe isShyftActionDeactivated), nicht erst beim naechsten Refresh.
            const actionsBody = document.getElementById('shyftActionsBody');
            if (actionsBody && lastShyftActions.length) renderShyftActions(actionsBody, lastShyftActions, lastShyftDisplayMaxDays);
        });
    }
    input.addEventListener('change', autoSave);
    return label;
}

// Eingabefeld-Text -> entity_id. Unterstuetzt beide Anzeigeformen aus /sensorids: "Anzeigename
// (entity_id, Wert Einheit)" und "entity_id (Wert Einheit)"; ein reiner entity_id-Text sowie das
// aeltere "entity_id: ..."-Format funktionieren weiter. Der Wert im Klammertext kann veraltet sein
// (Live-Wert hat sich seit dem Rendern geaendert) - daher kein exakter Label-Vergleich als einzige Regel.
function extractEntityId(value) {
    const text = (value || '').trim();
    if (!text) return '';
    if (text === 'An') return STATIC_SENSOR_ON;
    if (text === 'Aus') return STATIC_SENSOR_OFF;
    // Feste Zahl statt Entitaet (Heizstab: Warmwasser-Solltemperatur), z.B. "60", "60,5" oder "60 °C" -> "60" / "60.5"
    const number = text.match(/^(\d+(?:[.,]\d+)?)\s*(?:°\s*C)?$/i);
    if (number) return number[1].replace(',', '.');
    const byLabel = allSensorIdOptions.find(entity => entity.label === text);
    if (byLabel) return byLabel.entity_id;
    const inParens = text.match(/\(([a-z0-9_]+\.[a-z0-9_]+),/);
    if (inParens) return inParens[1];
    return text.split(/[:\s]/)[0];
}

// ----------------------------------------------------------------------
// Batterie > Steuerung: vier Aktionstypen mit "Varianten" (Direkt / HA-Automation), analog zum
// Wallbox-Muster. Bei "Direkt" braucht es je nach Aktionstyp einen Modus-Wert (Dropdown, gespeist
// aus /battery-mode-options) und/oder eine Leistungs-Limit-Entitaet. Die Entladeleistungs-Grenze ist
// zwischen "Batterie-Entladen verschieben" und "Batterie-Aktion beenden" GETEILT (gleicher
// sensorMappings-Schluessel ueberall, siehe buildBatteryCoupledEntityField - eine Aenderung an
// einer Stelle gilt dann ueberall). Die Ladeleistungs-Grenze dagegen hat seit Trennung von Netzladen
// und PV-Ueberschuss (Nutzer-Vorgabe: manche Wechselrichter haben dafuer zwei unabhaengige
// Entitaeten) ZWEI eigene Schluessel (battery_charge_limit_current/_pv_surplus) - "Batterie-Aktion
// beenden" zeigt deshalb beide. Da die meisten Nutzer trotzdem dieselbe Entitaet fuer beide
// eintragen, schlaegt das jeweils andere Feld, sobald eines gesetzt ist, dessen Wert als anklickbare
// Top-Option im Dropdown vor (siehe suggestion-Parameter von buildBatteryCoupledEntityField) - ohne
// die freie Auswahl eines abweichenden Sensors einzuschraenken. Automations-Vorschlaege nutzen
// bewusst dieselbe ungefilterte automation.*-Liste wie ueberall sonst im Addon (keine Filterung nach
// Batterie-Bezug - das waere pro Automation ein zusaetzlicher REST-Call und ist (noch) nicht
// umgesetzt).
// ----------------------------------------------------------------------

let batteryModeOptionsCache = null;
async function loadBatteryModeOptions() {
    if (batteryModeOptionsCache) return batteryModeOptionsCache;
    try {
        batteryModeOptionsCache = await getJson(insideHomeAssistant + '/battery-mode-options');
    } catch (err) {
        console.log(err);
        batteryModeOptionsCache = [];
    }
    return batteryModeOptionsCache;
}

function buildLabeledRow(labelText, tooltipText, valueEl) {
    const table = document.createElement('table');
    const tbody = document.createElement('tbody');
    const row = document.createElement('tr');
    const labelCell = document.createElement('td');
    labelCell.textContent = labelText;
    if (tooltipText) labelCell.appendChild(buildTooltip(tooltipText));
    const valueCell = document.createElement('td');
    valueCell.appendChild(valueEl);
    row.appendChild(labelCell);
    row.appendChild(valueCell);
    tbody.appendChild(row);
    table.appendChild(tbody);
    return table;
}

function buildBatteryModeValueSelect(id, currentValue, options) {
    const select = document.createElement('select');
    select.id = id;
    select.className = 'sensorInput';
    const emptyOption = document.createElement('option');
    emptyOption.value = '';
    emptyOption.textContent = '– auswählen –';
    select.appendChild(emptyOption);
    // Der gespeicherte Wert bleibt immer als Option erhalten, auch wenn er gerade nicht (mehr)
    // unter den live von der Entitaet gelesenen Werten ist (z.B. Entitaet kurzzeitig nicht erreichbar).
    const allValues = new Set(options);
    if (currentValue) allValues.add(currentValue);
    for (const value of Array.from(allValues).sort()) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = value;
        select.appendChild(option);
    }
    select.value = currentValue || '';
    select.addEventListener('change', autoSave);
    return select;
}

// Gekoppeltes/gesperrtes Feld: an mehreren Stellen (Aktionstypen) referenziert, aber nur EINMAL
// ausfuellbar - ist schon eine Entitaet zugeordnet, wird sie hier nur noch schreibgeschuetzt
// angezeigt statt erneut editierbar zu sein.
// suggestion (optional): {entityId, siblingLabel} - wenn ein ANDERES (z.B. das Netzladen-Pendant
// dieses PV-Ueberschuss-Felds) Feld schon eine Entitaet hat und dieses Feld hier nicht bereits
// genau dieselbe, wird sie als anklickbare Top-Zeile im Dropdown vorgeschlagen (ueber den
// bestehenden topAction-Mechanismus von attachEntityDropdown) - schraenkt die freie Auswahl eines
// abweichenden Sensors aber nicht ein, der Rest der Liste bleibt unveraendert erreichbar.
function buildBatteryCoupledEntityField(sensorKey, datalistId, onChange, suggestion) {
    const sensorMappings = configData['sensorMappings'] || {};
    const currentValue = sensorMappings[sensorKey] || '';
    const input = document.createElement('input');
    input.id = sensorKey + VALUE_POSTFIX;
    input.className = 'sensorInput';
    input.setAttribute('autocomplete', 'off');
    input.value = formatEntityDisplay(currentValue);
    // Dieselbe sensorKey (z.B. battery_discharge_limit_current) taucht an bis zu zwei Aktionstyp-
    // Bloecken gleichzeitig auf (siehe buildBatterySteuerungSection) - eine hier vorgenommene
    // Aenderung muss ueberall gleich sein. onChange() ist "refresh" (renderSectionBody neu), das
    // laedt configData bereits aktualisiert erneut und rendert damit auch die anderen Vorkommen
    // mit dem neuen Wert - ein frueheres Sperren nach dem ersten Ausfuellen (read-only Span) ist
    // damit nicht mehr noetig und hat den Nutzer nur daran gehindert, die Entitaet je zu korrigieren.
    input.addEventListener('change', async () => {
        const entityId = extractEntityId(input.value);
        input.value = formatEntityDisplay(entityId);
        configData['sensorMappings'] = configData['sensorMappings'] || {};
        configData['sensorMappings'][sensorKey] = entityId;
        // autoSave() erst abwarten, bevor onChange laeuft - z.B. laedt die Modus-Entitaet danach
        // /battery-mode-options neu, das serverseitig die frisch geschriebene Zuordnung braucht.
        await autoSave();
        if (onChange) await onChange();
    });
    let topAction = null;
    if (suggestion && suggestion.entityId && suggestion.entityId !== currentValue) {
        topAction = {
            label: `Gleiche Entität wie bei "${suggestion.siblingLabel}" verwenden: ${formatEntityDisplay(suggestion.entityId)}`,
            onClick: () => {
                input.value = formatEntityDisplay(suggestion.entityId);
                input.dispatchEvent(new Event('change', {bubbles: true}));
            },
        };
    }
    const dropdownEl = datalistId ? attachEntityDropdown(input, {datalistId, headerText: 'Home-Assistant-Entität', topAction}) : input;
    return wrapEntityInputWithClear(dropdownEl, input);
}

// "Testen"-Zeile fuer die "direkte Entitaets-Steuerung"-Variante eines Batterie-Aktionstyps: ein
// Klick fuehrt echt die gleiche Schreib-/Verifikationslogik aus wie eine reale Aktion (siehe
// execute_battery_direct/testBatteryDirectControl in app.py, kuerzere Frist, keine Push bei
// Fehlschlag), zeigt die aktuellen Live-Werte der betroffenen Entitaeten und markiert Erfolg/
// Fehlschlag mit einem gruenen Haken bzw. roten Ausrufezeichen. Ein erfolgreicher Test gibt eine
// zuvor gemeldete "Aktion konnte nicht ... werden"-Fehlermeldung wieder frei (siehe
// renderSystemHealth/_note_action_outcome) - ohne diesen Button blieb die sonst stehen, bis der
// Aktionstyp naechste zufaellig durch den Optimierer erneut UND dabei erfolgreich ausgeloest wurde.
// checkmark/hint: vom Aufrufer (buildBatteryControlBlock) uebergebene Elemente aus dessen
// Ueberschrift, nur fuer gegatete Aktionstypen gesetzt (siehe dort) - null bei "Batterie-Aktion
// beenden" ebenfalls gegatet (siehe blockedReason fuer den noch nicht testbaren Fall).
// blockedReason (optional): "Batterie-Aktion beenden" setzt bei den anderen drei Batterie-
// Aktionstypen die dort konfigurierte(n) Entitaet(en) zurueck (siehe execute_battery_direct) - ein
// Testklick vor deren Einrichtung wuerde deshalb nur mit "Entitaet fehlt" scheitern. Button bleibt
// dann dauerhaft deaktiviert, mit Begruendung statt der Live-Werte.
const BATTERY_TEST_TITLES = {
    battery_grid_charge: 'Batterie netzladen',
    battery_discharge_shift: 'Batterie-Entladen verschieben',
    battery_charge_shift_pv_surplus: 'Batterie-Laden verschieben (PV-Überschuss)',
    battery_action_stop: 'Batterie-Aktion beenden',
};
function buildBatteryDirectTestRow(actionKey, checkmark, hint, blockedReason, options = {}) {
    const wrapper = document.createElement('div');
    wrapper.className = 'autoActionControl';

    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = 'Testen';
    if (blockedReason) button.disabled = true;

    const statusIcon = document.createElement('span');
    statusIcon.className = 'batteryTestStatusIcon';
    statusIcon.hidden = true;

    const statusText = document.createElement('span');
    statusText.className = 'autoActionValue';

    // Ergebnis des letzten Tests (vom Server, bleibt ueber Seiten-Reloads bestehen, bis sich die Steuerung aendert):
    // gruenes Haekchen + "Erfolgreich getestet am ..." bzw. rotes "!" + "Test fehlgeschlagen (...)". Statt der frueheren
    // Live-Werte ("Entladeleistung: 5 kW"), die nach einem Test ewig stehen blieben.
    function renderLastResult() {
        statusIcon.hidden = true;
        statusIcon.title = '';
        statusText.className = 'autoActionValue';
        statusText.textContent = '';
        if (blockedReason) {
            statusText.textContent = blockedReason;
            return;
        }
        const entry = actionTestResultsMap[actionKey];
        const passedWithoutDate = !entry && actionTestStatusMap[actionKey] === true;  // vor diesem Update bestanden, kein Zeitpunkt bekannt
        if (entry && !entry.ok) {
            statusIcon.textContent = '!';
            statusIcon.className = 'batteryTestStatusIcon status-error';
            statusIcon.hidden = false;
            statusText.textContent = `Test fehlgeschlagen (${entry.label})`;
            statusText.className = 'autoActionValue testFailed';
        } else if (entry || passedWithoutDate) {
            statusIcon.textContent = '✓';
            statusIcon.className = 'batteryTestStatusIcon status-ok';
            statusIcon.hidden = false;
            statusText.textContent = 'Erfolgreich getestet';
            if (entry) statusText.title = `Getestet am ${entry.label}`;   // Zeitpunkt nur noch als Tooltip
            statusText.className = 'autoActionValue testSuccess';
        }
    }

    button.addEventListener('click', async () => {
        const popup = openTestPopup(options.title || ('Test: ' + (BATTERY_TEST_TITLES[actionKey] || actionKey)));
        let outcome = null;
        let requestFailed = false;
        button.disabled = true;
        statusIcon.hidden = true;
        statusText.textContent = 'Teste...';
        statusText.className = 'autoActionValue testing';
        if (hint) hint.hidden = true;
        try {
            const response = await fetch(options.testUrl || (insideHomeAssistant + '/actions/battery/' + actionKey + '/test'), {method: 'POST', headers: popup.headers});
            outcome = await response.json();
            if (!outcome.cancelled && checkmark) {
                // Abgebrochen: weder bestanden noch fehlgeschlagen - Bereitschafts-Haken bleibt unveraendert.
                markActionTested(actionKey, !!outcome.success);
                applyTestGate(actionKey, checkmark, hint, true);
            }
        } catch (err) {
            console.log(err);
            requestFailed = true;
        } finally {
            button.disabled = false;
            // Der Server hat Ergebnis und Zeitpunkt synchron im selben Request festgehalten (siehe _record_action_test_result).
            try {
                actionTestResultsMap = await getJson(actionTestResultsUri);
            } catch (err) {
                console.log(err);
            }
            renderLastResult();
            if (requestFailed) {
                statusIcon.textContent = '!';
                statusIcon.className = 'batteryTestStatusIcon status-error';
                statusIcon.title = 'Test fehlgeschlagen';
                statusIcon.hidden = false;
                statusText.textContent = 'Fehler beim Testen';
                statusText.className = 'autoActionValue testFailed';
            } else if (outcome && !outcome.success && !outcome.cancelled) {
                statusIcon.title = outcome.message || 'Test fehlgeschlagen';
            }
            // Fehlerkarte + Geraete-Navigation ("!" statt grünem Haken) sofort neu bewerten.
            renderSystemHealth();
            await popup.finish(outcome);
        }
    });

    const controls = document.createElement('div');
    controls.className = 'autoActionButtons';
    controls.appendChild(button);
    controls.appendChild(statusIcon);
    controls.appendChild(statusText);
    // Der rote Hinweis "Bitte Gerätesteuerung testen" steht direkt ueber dem Testen-Button (bereits eingefuegte Hinweise, z.B. beim
    // Heizstab, bleiben wo sie sind).
    if (hint && !hint.parentNode) wrapper.appendChild(hint);
    wrapper.appendChild(controls);

    renderLastResult();
    wrapper.refreshResult = renderLastResult;
    testResultRefreshers.add(() => { if (wrapper.isConnected) renderLastResult(); });
    return wrapper;
}

// Fuer einen der drei "echten" Batterie-Aktionstypen (nicht battery_action_stop selbst): true, wenn
// er entweder per Toggle deaktiviert ist (zaehlt dann nicht als Voraussetzung) oder sein jeweiliges
// Pflichtfeld ausgefuellt ist (Direkt: das zugeordnete sensorMappings-Feld, siehe
// BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS; HA-Automation: die hinterlegte Automation) - Grundlage fuer
// die "Testen"-Sperre bei "Batterie-Aktion beenden" (siehe buildBatterySteuerungSection).
function isBatteryDirectActionConfigured(actionKey) {
    if (isActionToggleOff(actionKey)) return true;
    const variant = (configData['controlVariant'] || {})[actionKey] || 'direct';
    if (variant === 'ha_automation') return !!(configData['actorMappings'] || {})[actionKey];
    return !isEntityMappingEmpty((configData['sensorMappings'] || {})[BATTERY_DIRECT_REQUIRED_SENSOR_FIELDS[actionKey]]);
}

// Ein einzelner Aktionstyp-Block innerhalb "Steuerung": Ueberschrift+Toggle, "Varianten"-Auswahl,
// darunter je nach Variante entweder die Direkt-Steuerungsfelder (buildDirectFields liefert sie)
// oder ein Automations-Feld. testBlockedReason (optional): wird die "Testen"-Zeile deaktiviert
// weitergegeben (siehe buildBatteryDirectTestRow) - genutzt von "Batterie-Aktion beenden", solange
// die anderen drei Batterie-Aktionstypen noch nicht eingerichtet sind.
function buildBatteryControlBlock(actionKey, label, tooltip, buildDirectFields, testBlockedReason) {
    const wrapper = document.createElement('div');
    wrapper.className = 'autoActionControl';

    const headingRow = document.createElement('div');
    headingRow.className = 'integrationHeadingRow';
    const title = document.createElement('span');
    title.textContent = label;
    if (tooltip) title.appendChild(buildTooltip(tooltip));
    headingRow.appendChild(title);
    // Nur Aktionstypen mit eigenem Bereitschafts-Gating (siehe _READY_KEY_TO_LABEL_SECTION in
    // app.py) bekommen einen Haken - der Haken steht neben dem Testen-Button, siehe
    // buildBatteryDirectTestRow.
    const gated = actionKey in actionTestStatusMap;
    const checkmark = document.createElement('span');
    checkmark.className = 'autoActionCheckmark';
    checkmark.textContent = ' ✓';
    checkmark.hidden = true;
    // Der gruene Haken steht neben dem Testen-Button (siehe buildBatteryDirectTestRow), nicht an der Ueberschrift - das Element
    // bleibt nur fuer applyTestGate (Hinweis "Bitte Gerätesteuerung testen") bestehen und wird nicht eingefuegt.
    // Der Steuerungs-Schalter dieses Batterie-Aktionstyps steht auf der Gerätesteuerung-Seite (siehe
    // renderControlToggles), nicht mehr hier.
    wrapper.appendChild(headingRow);
    // Je Variante (direkt / HA-Automation) ein eigener Hinweis, der in der jeweiligen Testen-Zeile ueber dem Button steht
    // (buildBatteryDirectTestRow fuegt ihn ein). Ist der Test gesperrt (testBlockedReason), gibt es noch nichts zu testen.
    const gateHints = [buildTestGateHint(), buildTestGateHint()];
    if (gated) for (const gateHint of gateHints) applyTestGate(actionKey, checkmark, gateHint, !testBlockedReason);

    const variant = (configData['controlVariant'] || {})[actionKey] || 'direct';

    const directFields = document.createElement('div');
    directFields.style.display = variant === 'direct' ? '' : 'none';
    directFields.appendChild(buildDirectFields());
    directFields.appendChild(buildBatteryDirectTestRow(actionKey, gated ? checkmark : null, gated ? gateHints[0] : null, testBlockedReason));
    wrapper.appendChild(directFields);

    const automationRow = buildAutomationEntityRow('HA-Automation auswählen',
        'Zum Auslösen dieser Aktion kannst du deine selber erstellte Automation hinterlegen.',
        actionKey + '_ha_automation_entity', (configData['actorMappings'] || {})[actionKey], 'z.B. automation.meine_aktion');
    // Auch die HA-Automation-Variante hat einen Testen-Button (loest die Automation mit Testwerten aus und prueft, dass sie
    // lief und target/phase ankamen - siehe _test_battery_automation in app.py): ohne ihn bliebe der rote Hinweis
    // "Bitte Gerätesteuerung testen" dauerhaft stehen. Die Zeile liegt zusammen mit dem Automations-Feld in einem Container.
    const automationFields = document.createElement('div');
    automationFields.style.display = variant === 'ha_automation' ? '' : 'none';
    automationFields.appendChild(automationRow);
    automationFields.appendChild(buildBatteryDirectTestRow(actionKey, gated ? checkmark : null, gated ? gateHints[1] : null, testBlockedReason));
    wrapper.appendChild(automationFields);

    // Sichtbarkeit direkt umschalten statt ueber refresh() neu zu rendern: refresh() haengt von
    // configData ab, das aber erst NACH dem asynchronen PUT in autoSave() aktualisiert wird - ein
    // synchron direkt danach aufgerufenes refresh() wuerde also noch mit dem alten Stand rendern
    // und die Auswahl optisch wieder zuruecksetzen. Selbes Muster wie bei den bestehenden
    // AUTO_MANAGED_CONTROLS-Varianten-Dropdowns (siehe z.B. buildAutoManagedNumberControl).
    wrapper.appendChild(buildAutomationExpertLink(actionKey + '_variant', 'direct', variant === 'ha_automation', (active) => {
        configData['controlVariant'] = configData['controlVariant'] || {};
        configData['controlVariant'][actionKey] = active ? 'ha_automation' : 'direct';
        directFields.style.display = active ? 'none' : '';
        automationFields.style.display = active ? '' : 'none';
        onControlVariantSaved(autoSave());
    }));

    return wrapper;
}

function buildBatterySteuerungSection(bodyDiv, section, entryIds, candidateEntities) {
    const container = document.createElement('div');

    const heading = document.createElement('div');
    heading.className = 'sectionSubHeading';
    heading.textContent = 'Steuerung';
    container.appendChild(heading);

    const refresh = () => renderSectionBody(bodyDiv, section, entryIds);

    // Nach dem Zuordnen der Modus-Entitaet die Rohwert-Liste (/battery-mode-options) frisch holen -
    // sonst blieben die beiden Modus-Dropdowns leer, bis die Seite neu geladen wird.
    const reloadModeOptions = async () => {
        batteryModeOptionsCache = null;
        await loadBatteryModeOptions();
        refresh();
    };

    // Datalist fuer die Modus-Entitaet (battery_storage_command_mode) - muss settable sein und eine
    // feste Optionsliste haben (select./input_select., siehe SENSOR_ENTITY_FILTERS). Lade-/
    // Entladelimit bekommen unten je eine eigene, ebenso enge Datalist (settable, Leistungs-Einheit -
    // siehe matchesWritablePower).
    const datalistId = 'entityOptions_batterie_steuerung';
    const datalist = document.createElement('datalist');
    datalist.id = datalistId;
    populateSensorDatalist(datalist, candidateEntities, 'battery_storage_command_mode', {});
    container.appendChild(datalist);

    const chargeLimitDatalistId = 'entityOptions_batterie_steuerung_charge_limit';
    const chargeLimitDatalist = document.createElement('datalist');
    chargeLimitDatalist.id = chargeLimitDatalistId;
    populateSensorDatalist(chargeLimitDatalist, candidateEntities, 'battery_charge_limit_current', {});
    container.appendChild(chargeLimitDatalist);

    // Eigene Entitaet fuer die PV-Ueberschuss-Ladeleistungsbegrenzung (Nutzer-Vorgabe: bei manchen
    // Wechselrichtern ist das eine andere als die Netzladen-Begrenzung) - siehe Modulkommentar oben.
    const pvSurplusChargeLimitDatalistId = 'entityOptions_batterie_steuerung_charge_limit_pv_surplus';
    const pvSurplusChargeLimitDatalist = document.createElement('datalist');
    pvSurplusChargeLimitDatalist.id = pvSurplusChargeLimitDatalistId;
    populateSensorDatalist(pvSurplusChargeLimitDatalist, candidateEntities, 'battery_charge_limit_current_pv_surplus', {});
    container.appendChild(pvSurplusChargeLimitDatalist);

    const dischargeLimitDatalistId = 'entityOptions_batterie_steuerung_discharge_limit';
    const dischargeLimitDatalist = document.createElement('datalist');
    dischargeLimitDatalist.id = dischargeLimitDatalistId;
    populateSensorDatalist(dischargeLimitDatalist, candidateEntities, 'battery_discharge_limit_current', {});
    container.appendChild(dischargeLimitDatalist);

    const commandTimeoutDatalistId = 'entityOptions_batterie_steuerung_command_timeout';
    const commandTimeoutDatalist = document.createElement('datalist');
    commandTimeoutDatalist.id = commandTimeoutDatalistId;
    populateSensorDatalist(commandTimeoutDatalist, candidateEntities, 'battery_command_timeout', {});
    container.appendChild(commandTimeoutDatalist);

    const commandTimeoutHelp = 'Optional: Entität "Command Timeout" deines Wechselrichters (Zahlenwert in Sekunden). Das Addon setzt sie beim Start der Aktion auf ';

    const netzladenChargeLimitEntity = (configData['sensorMappings'] || {})['battery_charge_limit_current'];
    const pvSurplusChargeLimitEntity = (configData['sensorMappings'] || {})['battery_charge_limit_current_pv_surplus'];

    container.appendChild(buildBatteryControlBlock('battery_charge_shift_pv_surplus', 'Batterie-Laden verschieben (PV-Überschuss)',
        'Verhindert gezieltes Laden aus PV-Überschuss, wenn sich das aktuell nicht lohnt.', () => {
            const wrap = document.createElement('div');
            wrap.appendChild(buildLabeledRow('PV-Ladeleistung begrenzen', 'Entität, über die das Addon die Ladeleistung der Batterie beim PV-Überschuss-Laden begrenzt (Zahlenwert in kW). Bei manchen Wechselrichtern dieselbe Entität wie "Netz-Ladeleistung begrenzen" bei "Batterie netzladen", bei anderen eine eigene.',
                buildBatteryCoupledEntityField('battery_charge_limit_current_pv_surplus', pvSurplusChargeLimitDatalistId, refresh,
                    {entityId: netzladenChargeLimitEntity, siblingLabel: 'Netzladen'})));
            return wrap;
        }));

    container.appendChild(buildBatteryControlBlock('battery_discharge_shift', 'Batterie-Entladen verschieben',
        'Hält die Batterie diese Stunde bewusst vom Entladen ab.', () => {
            const wrap = document.createElement('div');
            wrap.appendChild(buildLabeledRow('Entladeleistung begrenzen', 'Entität, über die das Addon die Entladeleistung der Batterie begrenzt (Zahlenwert in kW).',
                buildBatteryCoupledEntityField('battery_discharge_limit_current', dischargeLimitDatalistId, refresh)));
            wrap.appendChild(buildLabeledRow('Command Timeout (optional)', commandTimeoutHelp + '10 Stunden, damit der Befehl auch über mehrere Stunden hinweg stehen bleibt - ohne diese Entität gilt der Standard-Timeout des Wechselrichters (bei SolarEdge 1 Stunde).',
                buildBatteryCoupledEntityField('battery_command_timeout', commandTimeoutDatalistId, refresh)));
            return wrap;
        }));

    container.appendChild(buildBatteryControlBlock('battery_grid_charge', 'Batterie netzladen',
        'Lädt die Batterie gezielt aus dem Netz, wenn sich das laut Optimierung lohnt.', () => {
            const wrap = document.createElement('div');
            wrap.appendChild(buildLabeledRow('Steuerungs-Modi', 'Die "Steuerungsmodus"-Entität deiner Batterie (meist ein select), deren Modus das Addon umstellt.',
                buildBatteryCoupledEntityField('battery_storage_command_mode', datalistId, reloadModeOptions)));
            const modeOptions = batteryModeOptionsCache || [];
            const modeSelect = buildBatteryModeValueSelect('battery_mode_netzladen_value', configData['batteryModeNetzladenValue'], modeOptions);
            wrap.appendChild(buildLabeledRow('Modus "Netzladen"', 'Welcher Rohwert der Batterie-Modus-Entität bedeutet "aus dem Netz laden" (z.B. "Charge from Solar Power and Grid").', modeSelect));
            wrap.appendChild(buildLabeledRow('Netz-Ladeleistung begrenzen', 'Entität, über die das Addon die Ladeleistung der Batterie beim Netzladen begrenzt (Zahlenwert in kW). Bei manchen Wechselrichtern dieselbe Entität wie "PV-Ladeleistung begrenzen" bei "Batterie-Laden verschieben (PV-Überschuss)", bei anderen eine eigene.',
                buildBatteryCoupledEntityField('battery_charge_limit_current', chargeLimitDatalistId, refresh,
                    {entityId: pvSurplusChargeLimitEntity, siblingLabel: 'PV-Überschuss'})));
            wrap.appendChild(buildLabeledRow('Command Timeout (optional)', commandTimeoutHelp + '60 Minuten - ohne diese Entität gilt der Standard-Timeout des Wechselrichters.',
                buildBatteryCoupledEntityField('battery_command_timeout', commandTimeoutDatalistId, refresh)));
            return wrap;
        }));

    // Die Lade-/Entladeleistungslimit-Entitaeten werden hier bewusst NICHT nochmal zur Auswahl
    // angeboten (Nutzer-Feedback, analog zu "Steuerungs-Modi" oben) - execute_battery_direct setzt
    // beim Beenden ohnehin automatisch genau die Entitaeten zurueck, die bei "Batterie netzladen",
    // "Batterie-Laden verschieben (PV-Überschuss)" und "Batterie-Entladen verschieben" hinterlegt
    // sind. Ein eigenes Testen dieser Aktion ergibt deshalb erst Sinn, wenn diese drei eingerichtet
    // sind - vorher wuerde der Testklick nur mit "Entitaet fehlt" scheitern.
    const otherBatteryActionKeys = ['battery_grid_charge', 'battery_discharge_shift', 'battery_charge_shift_pv_surplus'];
    const othersConfigured = otherBatteryActionKeys.every(isBatteryDirectActionConfigured);
    container.appendChild(buildBatteryControlBlock('battery_action_stop', 'Batterie-Aktion beenden',
        'Setzt den Modus zurück und hebt die Lade-/Entladelimits wieder auf - wird ausgelöst, sobald eine der drei Aktionen oben endet.', () => {
            const wrap = document.createElement('div');
            const modeOptions = batteryModeOptionsCache || [];
            const modeSelect = buildBatteryModeValueSelect('battery_mode_self_consumption_value', configData['batteryModeSelfConsumptionValue'], modeOptions);
            wrap.appendChild(buildLabeledRow('Modus zurückstellen auf "Eigenverbrauchsmaximierung"', 'Welcher Rohwert der Batterie-Modus-Entität den Normalbetrieb bedeutet (z.B. "Maximize Self Consumption").', modeSelect));
            return wrap;
        }, othersConfigured ? null : 'Bitte zuerst "Batterie netzladen", "Batterie-Laden verschieben (PV-Überschuss)" und "Batterie-Entladen verschieben" einrichten.'));

    // loadConfiguration() wartet bereits auf die Modus-Optionen, bevor ueberhaupt gerendert wird -
    // dieser Aufruf hier ist nur ein Sicherheitsnetz, falls battery_storage_command_mode erst
    // waehrend dieser Sitzung neu zugeordnet wurde (dann war der Cache beim ersten Laden noch leer).
    loadBatteryModeOptions();

    return container;
}

// Feste An/Aus-Auswahl statt einer Entitaet (siehe STATIC_SENSOR_ON/OFF in sync_service.py): gespeichert als "static_on"/"static_off",
// im Eingabefeld als "An"/"Aus".
const STATIC_SENSOR_ON = 'static_on';
const STATIC_SENSOR_OFF = 'static_off';

// ---- Community-Vorschlaege (siehe community_suggestions.py) ----------------------------------
// Fuer die gewaehlte Integration liefert das Add-on (GET /suggestions/<section>) die haeufigsten Entitaets-
// Zuordnungen anderer Nutzer, schon auf Entitaeten gefiltert, die dieser Nutzer hat. Leere Sensor-/Steuerungs-
// felder werden mit dem haeufigsten Vorschlag belegt und gelb mit "Vorschlag"-Badge markiert; Platz 2 und 3
// stehen oben im Dropdown. Die Markierung verschwindet, sobald der Nutzer das Feld aendert oder eine Aktion
// der Kachel erfolgreich getestet wurde (dann hat der Vorschlag sich bewaehrt).
const SECTION_READY_KEYS = {
    waermepumpe: ['hot_water', 'heating_target_temp'], heizstab: ['heating_rod'], wallbox: ['car_charge_start'],
    auto: ['car_charge_start'], sonstiger_verbraucher: ['consumer_on_off'], batterie: ['battery_charge_shift_pv_surplus', 'battery_discharge_shift', 'battery_grid_charge'],
};
const communitySuggestionCache = {};
const communitySuggestionMarks = [];   // {inputs, badge, sectionKey}

async function loadCommunitySuggestions(sectionKey, entryId) {
    const cacheKey = sectionKey + '|' + entryId;
    if (!communitySuggestionCache[cacheKey]) {
        // Nur nicht-leere Antworten bleiben gecacht: ein leeres Ergebnis (Fehler, Bubble gerade nicht erreichbar) wuerde sonst bis zum
        // Neuladen der Seite jede Vorbelegung verhindern - auch wenn Bubble zwischenzeitlich wieder antwortet.
        const request = getJson(insideHomeAssistant + '/suggestions/' + encodeURIComponent(sectionKey)
            + '?entry=' + encodeURIComponent(entryId)).catch(() => ({}));
        communitySuggestionCache[cacheKey] = request;
        request.then(result => {
            if (!result || !Object.keys(result).length) delete communitySuggestionCache[cacheKey];
        });
    }
    return communitySuggestionCache[cacheKey];
}

function isSectionTestPassed(sectionKey) {
    return (SECTION_READY_KEYS[sectionKey] || []).some(k => actionTestStatusMap[k] === true);
}

function clearSuggestionMark(mark) {
    for (const input of mark.inputs) input.classList.remove('communitySuggested');
    if (mark.badge) mark.badge.remove();
    mark.badge = null;
}

function refreshCommunitySuggestionMarks() {
    for (const mark of communitySuggestionMarks) {
        if (mark.badge && (!mark.inputs[0].isConnected || isSectionTestPassed(mark.sectionKey))) clearSuggestionMark(mark);
    }
}

// Rezept-Formulare (Warmwasser, Auto laden): Slot -> Praefix der Element-Ids und Stufen -> Bloecke im DOM
// (Stufen mit Zweigen heissen <stufe>_<zweig>, siehe buildBranchStage).
const RECIPE_FORMS = {
    'recipe:hot_water': {prefix: 'hot_water_', stages: {main: 'hotWater'}},
    'recipe:car_charge': {prefix: 'car_charge_', stages: {phaseCount: 'phaseCount', amperage: 'amperage', control: 'control'}},
};

function recipeTargets(slot, value) {
    const form = RECIPE_FORMS[slot];
    const targets = [];
    for (const [stageKey, block] of Object.entries(value || {})) {
        const domStage = form.stages[stageKey];
        if (!domStage) return null;
        const blocks = block.branches
            ? Object.entries(block.branches).map(([branch, b]) => [domStage + '_' + branch, b])
            : [[domStage, block]];
        for (const [domKey, b] of blocks) {
            const serviceInput = document.getElementById(form.prefix + domKey + '_service');
            const el = serviceInput && serviceInput.closest('.carChargeStage');
            // der Befehl muss in Home Assistant existieren, sonst laesst sich das Formular nicht sinnvoll fuellen
            if (!serviceInput || !el || !el.applyState || !allServiceOptions.some(o => o.service === b.service)) return null;
            targets.push({serviceInput, el, service: b.service, fields: b.sharedFields || {}});
        }
    }
    return targets.length ? targets : null;
}

function describeRecipeTargets(targets) {
    const services = [...new Set(targets.map(t => t.service))].join(' / ');
    const entityId = targets.map(t => Object.values(t.fields).find(v => typeof v === 'string' && /^[a-z_]+\.[a-z0-9_]+$/.test(v))).find(Boolean);
    return entityId ? services + ' → ' + formatEntityDisplay(entityId) : services;
}

function applyRecipeSuggestion(section, slot, entries) {
    // Alle Vorschlaege, die sich hier umsetzen lassen (Befehle existieren in HA), in Reihenfolge der Haeufigkeit.
    const options = entries.map(entry => ({entry, targets: recipeTargets(slot, entry.value)})).filter(o => o.targets);
    if (!options.length) return;
    const targets0 = options[0].targets;
    const wasEmpty = targets0.every(t => !t.serviceInput.value.trim());
    const matching = options.findIndex(o => o.targets.every(t => t.serviceInput.value === t.service));
    const stillSuggested = !wasEmpty && matching >= 0 && !isSectionTestPassed(section.key);
    if (!wasEmpty && !stillSuggested) return;

    const host = targets0[0].el.closest('.autoActionControl') || targets0[0].el;
    if (host.querySelector('.communitySuggestionBadge')) return;   // schon markiert (zweiter, gleichzeitiger Durchlauf)
    const mark = {inputs: [], badge: null, sectionKey: section.key};
    const title = 'Von anderen Nutzern mit derselben Integration erfolgreich verwendet - bitte testen.';

    function applyOption(index) {
        const option = options[index];
        for (const t of option.targets) t.el.applyState({service: t.service, fields: t.fields});
        // applyState baut die Felder neu auf - Markierung auf den neuen Eingabefeldern setzen
        for (const input of mark.inputs) input.classList.remove('communitySuggested');
        mark.inputs = option.targets.flatMap(t => [...t.el.querySelectorAll('input.sensorInput')].filter(i => i.value));
        if (!mark.inputs.length) mark.inputs = [option.targets[0].serviceInput];
        for (const input of mark.inputs) input.classList.add('communitySuggested');
    }

    if (wasEmpty) {
        applyOption(0);
        autoSave();   // speichert, damit "Testen" die Zuordnung kennt
    } else {
        applyOption(matching);
    }

    let badge;
    if (options.length > 1) {
        // Platz 2 und 3: Auswahl am Badge (ein Vorschlag besteht aus mehreren Feldern, passt also nicht in ein einzelnes Dropdown-Feld)
        badge = document.createElement('select');
        badge.className = 'communitySuggestionBadge communitySuggestionPicker';
        options.forEach((o, i) => {
            const el = document.createElement('option');
            el.value = String(i);
            el.textContent = `Vorschlag ${i + 1} von ${options.length}: ${describeRecipeTargets(o.targets)}`;
            badge.appendChild(el);
        });
        badge.value = String(wasEmpty ? 0 : matching);
        badge.addEventListener('change', (event) => {
            event.stopPropagation();   // zaehlt nicht als Aenderung des Nutzers am Formular
            applyOption(Number(badge.value));
            autoSave();
        });
    } else {
        badge = document.createElement('span');
        badge.textContent = 'Vorschlag';
        badge.className = 'communitySuggestionBadge';
    }
    badge.title = title;
    mark.badge = badge;
    host.insertBefore(badge, host.children[1] || null);
    communitySuggestionMarks.push(mark);

    // jede Aenderung im Formular (ausser der Vorschlagsauswahl) heisst: der Nutzer macht es zu seinem eigenen Setup
    const onUserEdit = (event) => {
        if (!event.isTrusted) return;
        clearSuggestionMark(mark);
        host.removeEventListener('input', onUserEdit);
        host.removeEventListener('change', onUserEdit);
    };
    host.addEventListener('input', onUserEdit);
    host.addEventListener('change', onUserEdit);
}

async function applyCommunitySuggestions(section, entryIds, firstSetup = false) {
    if (entryIds.length !== 1 || entryIds[0] === DEMO_INTEGRATION_ID) return;
    const suggestions = await loadCommunitySuggestions(section.key, entryIds[0]);
    for (const [slot, entries] of Object.entries(suggestions || {})) {
        const [kind, key] = slot.split(':');
        if (kind === 'recipe') { applyRecipeSuggestion(section, slot, entries); continue; }
        if (kind !== 'sensor' && kind !== 'actor') continue;
        const input = document.getElementById(key + (kind === 'sensor' ? VALUE_POSTFIX : ACTOR_VALUE_POSTFIX));
        if (!input || typeof input.value !== 'string' || !entries.length) continue;
        // Die haeufigsten Vorschlaege (Platz 1 bis 3) stehen im Dropdown ganz oben mit dem Label "Vorschlag" (siehe attachEntityDropdown)
        const datalist = document.getElementById('entityOptions_' + section.key + '_' + key);
        if (datalist) datalist.communitySuggestions = entries.map(entry => formatEntityDisplay(entry.value));
        // Schon markiert: ein zweiter, gleichzeitiger Durchlauf fuer dieselbe frisch gebaute Kachel (z.B. durch zwei Render-Aufrufe
        // hintereinander) wuerde sonst ein zweites "Vorschlag"-Badge anhaengen.
        if (input.classList.contains('communitySuggested')) continue;
        const top = formatEntityDisplay(entries[0].value);
        // Bei der Ersteinrichtung ersetzt ein Vorschlag auch den automatischen Standard "An" (siehe Neueinrichtung der Waermepumpe
        // im Geraete-Picker); gibt es keinen Vorschlag, bleibt "An" stehen.
        const isAutoDefault = firstSetup && (configData['sensorMappings'] || {})[key] === STATIC_SENSOR_ON;
        const wasEmpty = !input.value.trim() || isAutoDefault;
        // Bereits per Vorschlag belegt (vor dem letzten Neurendern gespeichert): Markierung erneut setzen,
        // solange noch kein Test der Kachel bestanden ist.
        const stillSuggested = !wasEmpty && input.value === top && !isSectionTestPassed(section.key);
        if (!wasEmpty && !stillSuggested) continue;
        if (wasEmpty) {
            input.value = top;
            input.dispatchEvent(new Event('change', {bubbles: true}));   // speichert (autoSave), damit "Testen" die Zuordnung kennt
        }
        const badge = document.createElement('span');
        badge.className = 'communitySuggestionBadge';
        badge.textContent = 'Vorschlag';
        badge.title = 'Von anderen Nutzern mit derselben Integration erfolgreich verwendet - bitte testen.';
        input.classList.add('communitySuggested');
        // Bei Feldern mit "×"/Pfeil (.clearableInput) hinter den Wrapper statt hinein: sonst wird der Wrapper um das Label
        // hoeher, und das mittig (top: 50%) positionierte "×" sitzt nicht mehr auf Hoehe des Eingabefelds.
        const clearable = input.closest('.clearableInput');
        if (clearable) clearable.after(badge);
        else input.parentNode.appendChild(badge);
        const mark = {inputs: [input], badge, sectionKey: section.key};
        communitySuggestionMarks.push(mark);
        input.addEventListener('input', () => clearSuggestionMark(mark), {once: true});
    }
    // Die roten "Pflichtfeld fehlt"-Rahmen stammen vom Aufbau der Kachel, als die Felder noch leer waren (der Abruf bei shyft-power
    // dauert mehrere Sekunden): nach dem Vorbelegen neu bewerten, sonst bleibt ein rot umrandeter Vorschlag stehen.
    renderSystemHealth();
}

function formatEntityDisplay(entityId) {
    if (!entityId) return '';
    if (entityId === STATIC_SENSOR_ON) return 'An';
    if (entityId === STATIC_SENSOR_OFF) return 'Aus';
    const match = allSensorIdOptions.find(entity => entity.entity_id === entityId);
    if (!match) return entityId;
    return match.label;
}

// Haelt die Sprechblase innerhalb des sichtbaren Bereichs: .tooltip-text ist per CSS auf das
// "?"-Icon zentriert (left:50%; transform:translateX(-50%)) - sitzt das Icon nahe am linken/rechten
// Rand, ragt eine breite Blase dort ohne jeden Abstand ueber den Bildschirmrand hinaus (Nutzer-
// Feedback: "fehlt links Margin"). Bei jedem Einblenden neu vermessen (nicht nur einmal beim Bauen),
// da sich die Position der Kachel zwischenzeitlich veraendert haben kann (z.B. nach Auf-/Zuklappen).
const TOOLTIP_EDGE_MARGIN_PX = 8;

// Haengt einen Tooltip-Bubble-Text (samt Rand-Klemmlogik) an ein BEREITS vorhandenes Element an,
// das dadurch selbst zum Hover-/Tap-Ausloeser wird - ohne eigenes "?"-Icon. Basis fuer buildTooltip
// (dort zusaetzlich mit Icon, siehe unten) UND fuer Stellen wie die Kosten-Zeile einer Aktionskarte,
// wo der gesamte Wertebereich selbst hoverbar/antippbar sein soll (Nutzer-Vorgabe), statt extra ein
// "?"-Icon danebenzusetzen. el muss selbst fuer den Hover-Trigger sorgen (siehe .hasValueTooltip in
// index.html) - diese Funktion kuemmert sich nur um den Bubble-Text und seine Positionierung.
function attachTooltip(el, description) {
    const tooltipText = document.createElement("span");
    tooltipText.className = 'tooltip-text';
    tooltipText.textContent = description;
    el.appendChild(tooltipText);

    el.addEventListener('mouseenter', () => {
        tooltipText.style.transform = '';
        const rect = tooltipText.getBoundingClientRect();
        // Grenze ist der tatsaechlich beschneidende Kasten: <body> ist per overflow-x:clip
        // beschnitten UND auf max-width:960px zentriert. Im HA-Ingress-iframe ist window.innerWidth
        // breiter als dieser Inhalt - ein linker Ueberlauf des Inhalts wurde deshalb bisher gar
        // nicht erkannt und die Blase links abgeschnitten (Nutzer-Screenshot).
        const host = document.body.getBoundingClientRect();
        const minLeft = Math.max(host.left, 0) + TOOLTIP_EDGE_MARGIN_PX;
        const maxRight = Math.min(host.right, window.innerWidth) - TOOLTIP_EDGE_MARGIN_PX;
        let shift = 0;
        if (rect.left < minLeft) {
            shift = minLeft - rect.left;
        } else if (rect.right > maxRight) {
            shift = maxRight - rect.right;
        }
        // Die kleine Pfeilspitze (::after) soll trotz Verschiebung der Blase weiter genau auf das
        // ausloesende Element zeigen, nicht einfach mittig in der (jetzt verschobenen) Blase bleiben
        // - siehe die --tooltip-arrow-shift-Variable in der ::after-Regel.
        if (shift !== 0) {
            tooltipText.style.transform = `translateX(calc(-50% + ${shift}px))`;
            tooltipText.style.setProperty('--tooltip-arrow-shift', shift + 'px');
        } else {
            tooltipText.style.removeProperty('--tooltip-arrow-shift');
        }
    });
    return tooltipText;
}

function buildTooltip(description) {
    const tooltip = document.createElement("span");
    tooltip.className = 'tooltip';
    const tooltipIcon = document.createElement("span");
    tooltipIcon.className = 'tooltip-icon';
    tooltipIcon.textContent = '?';
    tooltip.appendChild(tooltipIcon);
    attachTooltip(tooltip, description);
    return tooltip;
}

// Umschliesst ein (bereits per attachEntityDropdown gewrapptes) Entitaets-Eingabefeld mit einem
// "×"-Loeschknopf und dem dekorativen Dropdown-Pfeil (siehe .clearableInput/.clearInputButton/
// .inputDropdownArrow in index.html). Gemeinsam genutzt von buildMappingRow (Sensor-/Aktor-
// Zuordnung) und den direkten Entitaets-Steuerungsfeldern (buildBatteryCoupledEntityField).
function wrapEntityInputWithClear(dropdownEl, input, showArrow = true) {
    const wrapper = document.createElement('div');
    wrapper.className = showArrow ? 'clearableInput' : 'clearableInput noDropdownArrow';
    wrapper.appendChild(dropdownEl);

    const clearButton = document.createElement('button');
    clearButton.type = 'button';
    clearButton.className = 'clearInputButton';
    clearButton.textContent = '×';
    clearButton.setAttribute('aria-label', 'Eingabe löschen');
    clearButton.addEventListener('click', () => {
        input.value = '';
        input.dispatchEvent(new Event('change', {bubbles: true}));
        input.focus();
    });
    wrapper.appendChild(clearButton);

    if (!showArrow) return wrapper;

    // Rein dekorativ, pointer-events:none reicht Klicks ans Input darunter durch.
    const dropdownArrow = document.createElement('span');
    dropdownArrow.className = 'inputDropdownArrow';
    dropdownArrow.textContent = '▾';
    dropdownArrow.setAttribute('aria-hidden', 'true');
    wrapper.appendChild(dropdownArrow);
    return wrapper;
}

// Mehrfach-Sensor-Zuordnung (aktuell nur fuer "electricity_grid_power_sensors" in der Strom-Kachel,
// siehe renderGeneralConfigSection): mehrere Entitaeten fuer DENSELBEN Signaltyp, z.B. weil manche
// Integrationen (Tibber Pulse) Netzbezug und Einspeisung als zwei getrennte Sensoren liefern statt
// eines einzigen vorzeichenbehafteten. Gleiche Bedienung wie die Geraeteauswahl (buildIntegrationPicker):
// gewaehlte Sensoren erscheinen als Chips mit "×" im Feld, das Dropdown darunter ist eine durchsuchbare
// Checkbox-Liste. Anders als die normalen Sensor-Felder (siehe buildMappingRow, je Schluessel genau EINE
// Entitaet) speichert dieser Schluessel ein ARRAY - schreibt sich deshalb direkt in
// configData['sensorMappings'] (wie buildBatteryCoupledEntityField), statt ueber den generischen
// DOM-id-basierten Sammelmechanismus in saveConfigurationNow zu laufen.
function buildMultiSensorField(sensorKey, entityPool = allSensorIdOptions) {
    const container = document.createElement('div');
    container.className = 'configField multiSensorField';
    // Gleiche Id-Konvention wie die Einzelfelder (siehe buildMappingRow) - damit der rote Rahmen bei fehlendem
    // Pflichtfeld und das gezielte Nachscrollen (applyConfigFieldErrorHighlights/scrollToIntegrationSection)
    // auch hier greifen.
    container.id = sensorKey + VALUE_POSTFIX;

    const labelRow = document.createElement('div');
    labelRow.className = 'multiSensorFieldLabel';
    const context = helpinformation[sensorKey] ?? {label: sensorKey};
    labelRow.textContent = context.label;
    labelRow.appendChild(buildTooltip(context.description ?? sensorKey));
    container.appendChild(labelRow);

    const wrapper = document.createElement('div');
    wrapper.className = 'integrationPicker';
    container.appendChild(wrapper);

    const button = document.createElement('div');
    button.className = 'integrationPickerButton';
    button.setAttribute('role', 'button');
    button.tabIndex = 0;
    button.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            button.click();
        }
    });
    const buttonText = document.createElement('span');
    buttonText.className = 'integrationPickerButtonText';
    const buttonArrow = document.createElement('span');
    buttonArrow.className = 'integrationPickerButtonArrow';
    buttonArrow.textContent = '▾';
    button.appendChild(buttonText);
    button.appendChild(buttonArrow);
    wrapper.appendChild(button);

    const panel = document.createElement('div');
    panel.className = 'integrationPickerPanel';
    panel.hidden = true;
    const search = document.createElement('input');
    search.type = 'text';
    search.className = 'integrationPickerSearch';
    search.setAttribute('autocomplete', 'off');
    search.placeholder = 'Suchen...';
    panel.appendChild(search);
    const list = document.createElement('div');
    list.className = 'integrationPickerList';
    panel.appendChild(list);
    wrapper.appendChild(panel);

    const existing = (configData['sensorMappings'] || {})[sensorKey];
    // Altbestand: vor der Umstellung auf Mehrfachauswahl (z.B. "Sonstiger Verbraucher") hielt der Schluessel eine
    // einzelne Entitaet als String - die wird hier als einzelne Auswahl uebernommen, nicht verworfen.
    let selectedIds = Array.isArray(existing) ? existing.filter(Boolean) : (typeof existing === 'string' && existing ? [existing] : []);

    const filter = SENSOR_ENTITY_FILTERS[sensorKey];
    const candidates = entityPool
        .filter(entity => entityMatchesSensorFilter(entity, filter))
        .map(entity => ({entity, score: scoreSensorEntityForField(entity, sensorKey, undefined)}));

    function save() {
        configData['sensorMappings'] = configData['sensorMappings'] || {};
        configData['sensorMappings'][sensorKey] = [...selectedIds];
        autoSave();
    }

    function removeSelection(entityId) {
        selectedIds = selectedIds.filter(existingId => existingId !== entityId);
        updateButtonText();
        if (!panel.hidden) renderList(search.value);
        save();
    }

    function buildChip(entityId) {
        const chip = document.createElement('span');
        chip.className = 'integrationPickerChip';
        const label = document.createElement('span');
        label.className = 'integrationPickerChipLabel';
        label.textContent = formatEntityDisplay(entityId);
        chip.appendChild(label);
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.className = 'integrationPickerChipRemove';
        remove.textContent = '×';
        remove.title = `${entityId} entfernen`;
        remove.setAttribute('aria-label', `${entityId} entfernen`);
        remove.addEventListener('click', (event) => {
            event.stopPropagation();
            removeSelection(entityId);
        });
        chip.appendChild(remove);
        return chip;
    }

    function updateButtonText() {
        buttonText.innerHTML = '';
        if (selectedIds.length === 0) {
            buttonText.textContent = 'nicht vorhanden';
            return;
        }
        for (const entityId of selectedIds) buttonText.appendChild(buildChip(entityId));
    }

    function buildCheckbox(entityId, labelText, friendlyName) {
        const optionLabel = document.createElement('label');
        optionLabel.className = 'integrationPickerOption';
        const checkbox = document.createElement('input');
        checkbox.type = 'checkbox';
        checkbox.value = entityId;
        checkbox.checked = selectedIds.includes(entityId);
        checkbox.addEventListener('change', () => {
            if (checkbox.checked) {
                selectedIds = [...selectedIds, entityId];
                updateButtonText();
                renderList(search.value);
                save();
            } else {
                removeSelection(entityId);
            }
        });
        const text = document.createElement('span');
        text.textContent = labelText;
        optionLabel.appendChild(checkbox);
        optionLabel.appendChild(text);
        return optionLabel;
    }

    function renderList(filterText) {
        list.innerHTML = '';
        const normalizedFilter = (filterText || '').trim().toLowerCase();
        // Bereits gewaehlte Sensoren, die nicht (mehr) zum Filter passen (z.B. nicht mehr in HA vorhanden),
        // bleiben trotzdem sichtbar/abwaehlbar.
        const knownIds = new Set(candidates.map(c => c.entity.entity_id));
        const orphanSelected = selectedIds.filter(id => !knownIds.has(id)).map(id => ({entity: {entity_id: id, label: id}, score: Infinity}));
        const all = [...orphanSelected, ...candidates]
            .filter(({entity}) => `${entity.label} ${entity.friendly_name || ''}`.toLowerCase().includes(normalizedFilter))
            .map(item => ({...item, score: selectedIds.includes(item.entity.entity_id) ? Infinity : item.score}));

        if (all.length === 0) {
            const empty = document.createElement('div');
            empty.className = 'integrationPickerEmpty';
            empty.textContent = 'Keine Treffer';
            list.appendChild(empty);
            return;
        }

        const header = document.createElement('div');
        header.className = 'integrationPickerHeader';
        header.textContent = 'Home-Assistant-Entität';
        list.appendChild(header);

        const matching = all.filter(item => item.score > 0).sort((a, b) => b.score - a.score);
        const others = all.filter(item => item.score <= 0);
        for (const {entity} of matching) list.appendChild(buildCheckbox(entity.entity_id, entity.label, entity.friendly_name));

        if (others.length === 0) return;
        if (matching.length > 0) {
            const divider = document.createElement('hr');
            divider.className = 'integrationPickerDivider';
            list.appendChild(divider);
        }
        for (const {entity} of others) list.appendChild(buildCheckbox(entity.entity_id, entity.label, entity.friendly_name));
    }

    search.addEventListener('input', () => renderList(search.value));

    button.addEventListener('click', (event) => {
        event.stopPropagation();
        const wasOpen = !panel.hidden;
        closeOpenIntegrationPicker();
        if (wasOpen) return;
        panel.hidden = false;
        openIntegrationPicker = {wrapper, panel};
        search.value = '';
        renderList('');
        search.focus();
    });

    updateButtonText();
    return container;
}

// ---------------------------------------------------------------------------
// Mehrere Sensoren je Leistungsfeld (Haushalt/Netz/Batterie der Wechselrichter-Kachel), z.B. SENEC mit getrenntem Netzbezug/
// Netzeinspeisung bzw. Laden/Entladen. Der erste Sensor bleibt das normale Eingabefeld (sensorMappings[key]), weitere stehen in
// sensorMappings[key + '_additional'] (Liste). Das Vorzeichen je Sensor (nur Netz und Batterie, nur bei mehreren Sensoren) bestimmt
// das Backend (Name -> SOC-Verlauf -> Standard, siehe power_sensors.py); hier kann es manuell umgeschaltet werden
// (configData['powerSensorSigns'][entity_id] = 'plus' | 'minus', fehlt = automatisch).
// ---------------------------------------------------------------------------
const MULTI_POWER_KEYS = ['photovoltaic_powerflow_load', 'photovoltaic_powerflow_grid', 'photovoltaic_powerflow_battery'];
const POWER_SIGN_LABELS = {
    'photovoltaic_powerflow_grid': {plus: 'Netzbezug (+)', minus: 'Einspeisung (−)'},
    'photovoltaic_powerflow_battery': {plus: 'Laden (+)', minus: 'Entladen (−)'},
};
const POWER_SIGN_SOURCE_LABELS = {manual: 'manuell', name: 'aus dem Namen', detected: 'aus dem Ladestand erkannt', default: 'Standard'};

function additionalSensorIds(key) {
    const list = ((configData['sensorMappings'] || {})[key + '_additional']);
    return Array.isArray(list) ? list.filter(Boolean) : [];
}

function setAdditionalSensorIds(key, ids) {
    configData['sensorMappings'] = configData['sensorMappings'] || {};
    configData['sensorMappings'][key + '_additional'] = ids.filter(Boolean);
}

// Effektives Vorzeichen je Sensor laut Backend: {key: {entity_id: {sign: 1|-1, source}}} - nur fuer Felder mit mehreren Sensoren.
async function fetchPowerSensorSigns() {
    try {
        return await getJson(insideHomeAssistant + '/power-sensor-signs');
    } catch (err) {
        console.log(err);
        return {};
    }
}

function buildPowerSignSelect(key, entityId, signInfo, onChange) {
    const labels = POWER_SIGN_LABELS[key];
    const select = document.createElement('select');
    select.className = 'powerSignSelect';
    select.setAttribute('aria-label', 'Vorzeichen dieses Sensors');
    const auto = document.createElement('option');
    auto.value = '';
    if (signInfo) {
        auto.textContent = `Automatisch: ${signInfo.sign > 0 ? labels.plus : labels.minus} (${POWER_SIGN_SOURCE_LABELS[signInfo.source] || signInfo.source})`;
    } else {
        auto.textContent = 'Automatisch';
    }
    select.appendChild(auto);
    for (const [value, label] of [['plus', labels.plus], ['minus', labels.minus]]) {
        const option = document.createElement('option');
        option.value = value;
        option.textContent = label;
        select.appendChild(option);
    }
    select.value = ((configData['powerSensorSigns'] || {})[entityId]) || '';
    select.addEventListener('change', async () => {
        const signs = {...(configData['powerSensorSigns'] || {})};
        if (select.value) signs[entityId] = select.value; else delete signs[entityId];
        configData['powerSensorSigns'] = signs;
        await autoSave();
        if (onChange) onChange();
    });
    return select;
}

// Baut (neu) die Zusatz-Zeilen unter den Eingabefeldern Haushalt/Netz/Batterie der Wechselrichter-Kachel.
async function refreshMultiPowerControls(bodyDiv, sensorDatalistIds) {
    const signs = await fetchPowerSensorSigns();
    for (const key of MULTI_POWER_KEYS) {
        const input = document.getElementById(key + VALUE_POSTFIX);
        if (!input) continue;
        const valueCell = input.closest('td');
        if (!valueCell) continue;
        let box = valueCell.querySelector('.multiPowerExtras');
        if (box) box.remove();
        box = buildMultiPowerBox(key, input, sensorDatalistIds[key], signs[key] || {}, () => refreshMultiPowerControls(bodyDiv, sensorDatalistIds));
        valueCell.appendChild(box);
    }
}

function buildMultiPowerBox(key, primaryInput, datalistId, signInfoByEntity, rebuild) {
    const box = document.createElement('div');
    box.className = 'multiPowerExtras';
    const hasSign = key in POWER_SIGN_LABELS;
    let extras = additionalSensorIds(key);
    const primaryId = extractEntityId(primaryInput.value);

    if (extras.length > 0 && primaryId && hasSign) {
        const row = document.createElement('div');
        row.className = 'multiPowerRow';
        const label = document.createElement('span');
        label.className = 'multiPowerRowLabel';
        label.textContent = 'Erster Sensor zählt als';
        row.appendChild(label);
        row.appendChild(buildPowerSignSelect(key, primaryId, signInfoByEntity[primaryId], rebuild));
        box.appendChild(row);
    }

    function commit(nextIds) {
        setAdditionalSensorIds(key, nextIds);
        return autoSave().then(rebuild);
    }

    extras.forEach((entityId, index) => {
        const row = document.createElement('div');
        row.className = 'multiPowerRow';
        const input = document.createElement('input');
        input.className = 'sensorInput';
        input.setAttribute('autocomplete', 'off');
        input.value = formatEntityDisplay(entityId);
        input.addEventListener('change', () => {
            const next = [...extras];
            next[index] = extractEntityId(input.value);
            commit(next);
        });
        const wrapper = wrapEntityInputWithClear(attachEntityDropdown(input, {datalistId, headerText: 'Home-Assistant-Entität'}), input);
        wrapper.classList.add('multiPowerInput');
        row.appendChild(wrapper);
        if (hasSign) row.appendChild(buildPowerSignSelect(key, entityId, signInfoByEntity[entityId], rebuild));
        box.appendChild(row);
    });

    // Weiteren Sensor hinzufuegen: erst ab einem gewaehlten ersten Sensor; leeres Zusatzfeld wird erst mit Auswahl gespeichert.
    if (primaryId) {
        const addButton = document.createElement('button');
        addButton.type = 'button';
        addButton.className = 'multiPowerAddButton';
        addButton.textContent = '+ Weiteren Sensor hinzufügen';
        addButton.addEventListener('click', () => {
            addButton.hidden = true;
            const row = document.createElement('div');
            row.className = 'multiPowerRow';
            const input = document.createElement('input');
            input.className = 'sensorInput';
            input.setAttribute('autocomplete', 'off');
            input.placeholder = 'Sensor wählen';
            input.addEventListener('change', () => {
                const chosen = extractEntityId(input.value);
                if (chosen) commit([...extras, chosen]); else rebuild();
            });
            const wrapper = wrapEntityInputWithClear(attachEntityDropdown(input, {datalistId, headerText: 'Home-Assistant-Entität'}), input);
            wrapper.classList.add('multiPowerInput');
            row.appendChild(wrapper);
            box.insertBefore(row, addButton);
            input.focus();
        });
        box.appendChild(addButton);
    }
    return box;
}

function buildMappingRow(key, value, helpInfo, valuePostfix, datalistId, showLiveValue, toggleChecked, onChange) {
    const row = document.createElement('tr');
    const keyCell = document.createElement('td');
    const context = helpInfo[key] ?? {label: key};
    keyCell.textContent = context.label;
    if (context.bold) keyCell.style.fontWeight = '700';
    keyCell.appendChild(buildTooltip(context.description ?? key));

    const inputValue = document.createElement('input');
    inputValue.id = key + valuePostfix;
    inputValue.value = showLiveValue ? formatEntityDisplay(value) : value;
    // Felder mit fester An/Aus-Auswahl (siehe STATIC_SENSOR_*): ohne Eintrag gilt "An" (Standard).
    if (context.staticOnOff) inputValue.placeholder = 'An (Standard)';
    inputValue.setAttribute("class", "sensorInput");
    inputValue.setAttribute("autocomplete", "off");
    if (context.staticNumber) inputValue.placeholder = context.staticNumber.placeholder;
    inputValue.addEventListener('change', async () => {
        if (context.staticNumber && /^\d+(?:[.,]\d+)?\s*(?:°\s*C)?$/i.test(inputValue.value.trim())) {
            // Feste Zahl: auf den erlaubten Bereich begrenzen (Server ignoriert Werte ausserhalb)
            const clamped = Math.min(context.staticNumber.max, Math.max(context.staticNumber.min, parseFloat(extractEntityId(inputValue.value))));
            inputValue.value = String(clamped);
        }
        if (showLiveValue) {
            inputValue.value = formatEntityDisplay(extractEntityId(inputValue.value));
        }
        await autoSave();
        if (onChange) onChange();
    });
    const inputWrapper = wrapEntityInputWithClear(
        attachEntityDropdown(inputValue, {datalistId, headerText: 'Home-Assistant-Entität',
            staticOptions: context.staticOnOff ? [{value: 'An', label: 'An'}, {value: 'Aus', label: 'Aus'}] : null}), inputValue);

    const valueCell = document.createElement('td');
    valueCell.appendChild(inputWrapper);

    row.appendChild(keyCell);
    row.appendChild(valueCell);

    if (toggleChecked !== null && toggleChecked !== undefined) {
        const toggleCell = document.createElement('td');
        toggleCell.className = 'toggleCell';
        toggleCell.appendChild(buildToggleSwitch(key + ACTION_TOGGLE_POSTFIX, toggleChecked));
        row.appendChild(toggleCell);
    }
    return row;
}


const LIVE_VALUE_REFRESH_INTERVAL_MS = 30000;

async function refreshLiveSensorValues() {
    if (document.visibilityState !== 'visible') {
        return;
    }
    try {
        allSensorIdOptions = await getJson(sensorIdsUri);
    } catch (err) {
        console.log(err);
        return;
    }

    for (const section of INTEGRATION_SECTIONS) {
        for (const key of section.sensors) {
            const input = document.getElementById(key + VALUE_POSTFIX);
            // skip fields the user is currently typing in so we don't interrupt them
            if (!input || typeof input.value !== 'string' || document.activeElement === input) {
                continue;
            }
            input.value = formatEntityDisplay(extractEntityId(input.value));
        }
    }
    // Status-Zeilen der Aktions-Kacheln (z.B. "Warmwasser gerade erwärmt?") lesen ebenfalls aus
    // allSensorIdOptions - ohne diesen Aufruf blieben sie bis zum naechsten Speichern veraltet.
    for (const control of document.querySelectorAll('.autoActionControl')) {
        if (control.__refresh) {
            control.__refresh();
        }
    }
}

function formatShyftTime(ms) {
    if (!ms) return '';
    return new Date(ms).toLocaleTimeString('de-DE', {hour: '2-digit', minute: '2-digit'});
}

function formatShyftDayHeading(ms) {
    return new Date(ms).toLocaleDateString('de-DE', {day: 'numeric', month: 'long', year: 'numeric'});
}

function shyftDayKey(ms) {
    const date = new Date(ms || Date.now());
    return date.getFullYear() + '-' + date.getMonth() + '-' + date.getDate();
}

// Best-effort guess at the daily savings figure (sum of each action's "Savings" field) -
// not confirmed against shyft-power's own calculation, treat as approximate.
function formatShyftEuro(value) {
    // Nutzer-Vorgabe: eine Ersparnis (Kosten sinken) zeigt einen Pfeil schraeg nach UNTEN, nicht
    // nach oben - "nach unten" passt intuitiv zu sinkenden Kosten, "nach oben" wirkte wie eine
    // Verschlechterung trotz gruener (positiver) Einfaerbung.
    const arrow = value < 0 ? '↗' : (value > 0 ? '↘' : '→');
    return arrow + ' ' + value.toLocaleString('de-DE', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + ' €';
}

// Wie formatShyftEuro, aber ohne Richtungspfeil - fuer die Preispaar-Unterzeile einer Aktion
// (Kosten ohne/mit Optimierung), wo "hoch/niedrig" keine Verbesserung/Verschlechterung ausdrueckt.
function formatShyftEuroPlain(value) {
    return value.toLocaleString('de-DE', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + ' €';
}

// Welche "Log anzeigen"-Details der Nutzer aufgeklappt hat - ueberlebt das komplette Neu-Aufbauen
// der Aktionsliste beim 30-Sekunden-Refresh (renderShyftActions leert den Container), damit sich
// ein geoeffnetes Log nicht bei jedem Refresh wieder zuklappt.
const openActionLogKeys = new Set();
const actionLogKey = a => `${a['Action Name'] || ''}|${a['Date Start'] || ''}`;

// Taegliche Haushaltsstrom-Dummy-Aktion (siehe _household_savings_action, app.py) - kein echter
// Aktionstyp mit eigenem Geraet, deshalb hier per Namen erkannt statt ueber ACTION_NAME_TO_SECTION_KEY.
const HOUSEHOLD_SAVINGS_ACTION_NAME = 'Ersparnis Haushaltsstrom / Batterie';

// Blitz (Strom)-Icon, an das mdi:lightning-bolt angelehnt (kein Icon-Font/CDN-Zugriff im Addon-Frontend
// noetig) - fuer die Haushaltsstrom-Dummy-Aktion, die zu keiner echten Geraete-Kachel gehoert und
// deshalb kein Marken-Icon ueber getActionIconUrl bekommen kann.
const SHYFT_ACTION_BOLT_ICON_SVG = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M11 21h-1l1-7H7.5c-.58 0-.57-.32-.38-.66.19-.34.05-.08.07-.12C8.48 10.94 10.42 7.54 13 3h1l-1 7h3.5c.49 0 .56.33.47.51l-.07.15C12.96 17.55 11 21 11 21z"/></svg>';

function buildShyftActionCard(action) {
    const status = action['Status'] || '';
    const normalizedStatus = status.toLowerCase();
    const isHouseholdSavings = action['Action Name'] === HOUSEHOLD_SAVINGS_ACTION_NAME;
    // Die Haushaltsstrom-Ersparnis ist eine rein rechnerische, taeglich neu erzeugte Dummy-Aktion
    // (siehe _household_savings_action in app.py) - sie steuert nichts und "laeuft" nicht im Sinne
    // der anderen Aktionen, auch wenn ihr Status backendseitig immer "aktiv" ist (fuer den ganzen
    // Kalendertag). Bekommt deshalb bewusst NIE die "is-active"-Hervorhebung (Nutzer-Vorgabe:
    // dezenter darstellen, nicht wie eine echte laufende Geraete-Aktion).
    const isActive = normalizedStatus.startsWith('aktiv') && !isHouseholdSavings;
    const isDeactivated = !isHouseholdSavings && isShyftActionDeactivated(action);
    const baseStatus = status.replace(/\s*\(deaktiviert\)/i, '').trim();
    // "no, error" = Start nicht moeglich (nicht eingerichtet/getestet ODER Geraetefehler),
    // "yes, not finished" = Beenden fehlgeschlagen - beides rot umranden (siehe .shyftActionCard.is-error).
    // "Had Error" (Backend, bleibt dauerhaft gesetzt): auch eine Aktion, bei der ein spaeterer Versuch doch noch
    // klappte (z.B. Beenden beim naechsten Poll), bleibt rot und zeigt statt "beendet" den Status "Fehler".
    const exec = (action['Execution Status'] || '').toLowerCase();
    const isError = exec === 'no, error' || exec === 'yes, not finished' || action['Had Error'] === true;

    const card = document.createElement('div');
    card.className = 'shyftActionCard' + (isActive ? ' is-active' : '') + (isDeactivated ? ' is-deactivated' : '') + (isError ? ' is-error' : '');

    const time = document.createElement('div');
    time.className = 'shyftActionTime';
    const startLine = document.createElement('div');
    const endLine = document.createElement('div');
    if (isHouseholdSavings) {
        // Deckt den ganzen lokalen Kalendertag ab (siehe _household_savings_action) - bewusst "24:00"
        // bis "00:00" statt der (identischen) tatsaechlichen Uhrzeit-Werte (Nutzer-Vorgabe).
        startLine.textContent = '24:00';
        endLine.textContent = '00:00';
    } else {
        startLine.textContent = formatShyftTime(action['Date Start']);
        endLine.textContent = formatShyftTime(action['Date End']);
    }
    time.appendChild(startLine);
    time.appendChild(endLine);
    card.appendChild(time);

    if (isHouseholdSavings) {
        const boltIcon = document.createElement('span');
        boltIcon.className = 'shyftActionIcon shyftActionIconBolt';
        boltIcon.innerHTML = SHYFT_ACTION_BOLT_ICON_SVG;
        card.appendChild(boltIcon);
    } else {
        const iconUrl = getActionIconUrl(action['Action Name']);
        if (iconUrl) {
            const icon = document.createElement('img');
            icon.className = 'shyftActionIcon';
            icon.src = iconUrl;
            icon.alt = '';
            icon.loading = 'lazy';
            icon.addEventListener('error', () => { icon.style.display = 'none'; });
            card.appendChild(icon);
        }
    }

    const main = document.createElement('div');
    main.className = 'shyftActionMain';
    const nameEl = document.createElement('div');
    nameEl.className = 'shyftActionName';
    nameEl.textContent = action['Action Name'] || '–';
    if (action['Tooltip']) nameEl.appendChild(buildTooltip(action['Tooltip']));
    main.appendChild(nameEl);
    if (action['Subtitle']) {
        const subtitleEl = document.createElement('div');
        subtitleEl.className = 'shyftActionSubtitle';
        subtitleEl.textContent = action['Subtitle'];
        main.appendChild(subtitleEl);
    }
    // Unter 1 Cent (Nutzer-Vorgabe) wird die ganze Zeile ausgeblendet statt eine irrefuehrende
    // "0,00 €"-Ersparnis zu zeigen - so klein ist der Wert praktisch nur Rundungsrauschen.
    if (typeof action['Savings'] === 'number' && Math.abs(action['Savings']) >= 0.01) {
        // Einzeilig statt Pill + separater Preiszeile darunter (Nutzer-Vorgabe): Basis-Kosten,
        // Ersparnis-Pill, Kosten mit Shyft nebeneinander, jeweils ohne eigene Beschriftung ("0,14 €"
        // statt "Ohne Optimierung: 0,14 €") - die Bedeutung der drei Werte erklaert stattdessen ein
        // gemeinsamer Hinweis-Tooltip.
        const hasCosts = typeof action['costsbase'] === 'number' && typeof action['costsopt'] === 'number';
        const savingsEl = document.createElement('div');
        savingsEl.className = 'shyftActionSavings';
        if (hasCosts) {
            const base = document.createElement('span');
            base.className = 'shyftActionCostPlain';
            base.textContent = formatShyftEuroPlain(action['costsbase']);
            savingsEl.appendChild(base);
        }
        const pill = document.createElement('span');
        pill.className = 'shyftActionSavingsPill ' + (action['Savings'] < 0 ? 'negative' : 'positive');
        pill.textContent = formatShyftEuro(action['Savings']);
        savingsEl.appendChild(pill);
        if (hasCosts) {
            const opt = document.createElement('span');
            opt.className = 'shyftActionCostPlain';
            opt.textContent = formatShyftEuroPlain(action['costsopt']);
            savingsEl.appendChild(opt);
            // Kein eigenes "?"-Icon (Nutzer-Vorgabe) - die ganze Zeile selbst ist Hover-/Tap-
            // Ausloeser fuer die Erklaerung (siehe attachTooltip/.hasValueTooltip).
            savingsEl.classList.add('hasValueTooltip');
            attachTooltip(savingsEl, 'Kosten ohne Optimierung | Ersparnis | Kosten mit Shyft');
        }
        main.appendChild(savingsEl);
    }
    const logText = action['Log'] || action['Error Message'];
    if (logText) {
        const logDetails = document.createElement('details');
        logDetails.className = 'shyftActionLog';
        const logKey = actionLogKey(action);
        if (openActionLogKeys.has(logKey)) logDetails.open = true;
        logDetails.addEventListener('toggle', () => {
            if (logDetails.open) openActionLogKeys.add(logKey);
            else openActionLogKeys.delete(logKey);
        });
        const logSummary = document.createElement('summary');
        logSummary.textContent = 'Log anzeigen';
        logDetails.appendChild(logSummary);
        const logPre = document.createElement('pre');
        logPre.textContent = logText;
        logDetails.appendChild(logPre);
        main.appendChild(logDetails);
    }
    card.appendChild(main);

    const statusEl = document.createElement('div');
    statusEl.className = 'shyftActionStatus';
    // Die Haushaltsstrom-Ersparnis ist keine echte, gestartete/beendete Aktion (siehe oben) -
    // deshalb ohne Status-Text (Nutzer-Vorgabe), die Spalte bleibt fuer das Layout aber erhalten.
    const statusMain = document.createElement('div');
    statusMain.textContent = isHouseholdSavings ? '' : ((isError && baseStatus.toLowerCase() === 'beendet') ? 'Fehler' : (baseStatus || '–'));
    statusEl.appendChild(statusMain);
    if (isDeactivated && !isHouseholdSavings) {
        const statusSub = document.createElement('div');
        statusSub.className = 'shyftActionStatusSub';
        statusSub.textContent = '(deaktiviert)';
        statusEl.appendChild(statusSub);
    }
    card.appendChild(statusEl);

    return card;
}

// True, wenn mindestens eine Aktion gerade laeuft (Status "Aktiv...") - unabhaengig vom
// Status-Text, allein anhand von "Date Start" (robuster als auf einen bestimmten "geplant"-
// Wortlaut zu pruefen). Genutzt von renderShyftActions, um zu entscheiden, ob ueberhaupt ein
// "keine Aktionen geplant"-Hinweis noetig ist.
function hasActiveAction(actions) {
    return actions.some(action => (action['Status'] || '').toLowerCase().startsWith('aktiv'));
}

// --- Gerätesteuerung: Geräte-Filter (Checkbox-Zeile oben, siehe #shyftActionsFilter) ----------
const SHYFT_ACTIONS_HIDDEN_DEVICES_KEY = 'shyftActionsHiddenDevices';

// Aktions-"Gerät" = die Geraetekachel, zu der der Aktionstyp gehoert (ACTION_NAME_TO_SECTION_KEY);
// alles Unbekannte landet im Sammel-Eimer "sonstige".
function shyftActionDeviceKey(action) {
    const actionName = action && action['Action Name'];
    return (actionName === 'Warmwasser' ? hotWaterSectionKey() : ACTION_NAME_TO_SECTION_KEY[actionName]) || 'sonstige';
}
function shyftDeviceLabel(key) {
    if (key === 'sonstige') return 'Sonstige';
    if (key === 'wallbox') return 'Auto';  // Auto-Aktionen (laden) - im Verlauf-Filter "Auto" statt "Wallbox"
    const section = INTEGRATION_SECTIONS.find(s => s.key === key);
    return section ? section.label : key;
}
function getHiddenShyftDevices() {
    try {
        const raw = localStorage.getItem(SHYFT_ACTIONS_HIDDEN_DEVICES_KEY);
        return new Set(raw ? JSON.parse(raw) : []);
    } catch (e) {
        return new Set();
    }
}
function setHiddenShyftDevices(set) {
    try {
        localStorage.setItem(SHYFT_ACTIONS_HIDDEN_DEVICES_KEY, JSON.stringify([...set]));
    } catch (e) { /* privater Modus o.ae. - Filter wirkt dann nur bis zum Reload */ }
}

// Zuletzt geladene Aktionsliste, damit eine Filteraenderung ohne erneuten /shyft/actions-Abruf
// neu rendern kann.
let lastShyftActions = [];
let lastShyftDisplayMaxDays = 3;

function renderShyftActionsFilter(actions) {
    const bar = document.getElementById('shyftActionsFilter');
    if (!bar) return;
    // vorkommende Geraete in fester Reihenfolge (siehe INTEGRATION_SECTIONS), "Sonstige" ans Ende
    const present = new Set((actions || []).map(shyftActionDeviceKey));
    const devices = [...INTEGRATION_SECTIONS.map(s => s.key), 'sonstige'].filter(k => present.has(k));

    bar.innerHTML = '';
    if (devices.length < 2) return; // nur ein Geraetetyp -> nichts zu filtern

    const hidden = getHiddenShyftDevices();
    const rerender = () => {
        setHiddenShyftDevices(hidden);
        const container = document.getElementById('shyftActionsBody');
        if (container) renderShyftActions(container, lastShyftActions, lastShyftDisplayMaxDays);
        renderShyftActionsFilter(lastShyftActions);
    };

    const allShown = devices.every(k => !hidden.has(k));
    const noneShown = devices.every(k => hidden.has(k));

    const allLabel = document.createElement('label');
    allLabel.className = 'shyftActionsFilterLabel shyftActionsFilterAll';
    const allCb = document.createElement('input');
    allCb.type = 'checkbox';
    allCb.checked = allShown;
    allCb.indeterminate = !allShown && !noneShown;
    allCb.addEventListener('change', () => {
        for (const k of devices) allCb.checked ? hidden.delete(k) : hidden.add(k);
        rerender();
    });
    allLabel.append(allCb, document.createTextNode('Alle Geräte'));
    bar.appendChild(allLabel);

    const sep = document.createElement('span');
    sep.className = 'shyftActionsFilterSep';
    bar.appendChild(sep);

    for (const key of devices) {
        const label = document.createElement('label');
        label.className = 'shyftActionsFilterLabel';
        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.checked = !hidden.has(key);
        cb.addEventListener('change', () => {
            cb.checked ? hidden.delete(key) : hidden.add(key);
            rerender();
        });
        label.append(cb, document.createTextNode(shyftDeviceLabel(key)));
        bar.appendChild(label);
    }
}

// Schutz gegen sich ueberlappende Aktionen desselben Typs (Nutzer-Feedback: "Batterie-Entladen
// verschieben" tauchte mit 9:59-13, 10:59-13 UND 11:59-13 gleichzeitig auf - drei Karten, die
// dieselben Stunden mehrfach beanspruchten, statt sich chronologisch anzuschliessen). Unabhaengig
// von der Ursache im Store soll die Anzeige die Garantie "jede Stunde ist pro Aktionstyp hoechstens
// einmal abgedeckt" einhalten: aktive Aktionen werden immer behalten, danach chronologisch nach
// Date Start - jede weitere Aktion desselben Namens, deren Zeitfenster eine bereits behaltene
// ueberschneidet, wird verworfen statt doppelt angezeigt.
function dedupeOverlappingSameNameActions(actions) {
    const byName = new Map();
    for (const a of actions) {
        const name = a['Action Name'] || '';
        if (!byName.has(name)) byName.set(name, []);
        byName.get(name).push(a);
    }
    const kept = [];
    for (const group of byName.values()) {
        const sorted = [...group].sort((a, b) => {
            const aActive = (a['Status'] || '').toLowerCase().startsWith('aktiv') ? 0 : 1;
            const bActive = (b['Status'] || '').toLowerCase().startsWith('aktiv') ? 0 : 1;
            if (aActive !== bActive) return aActive - bActive;
            return (a['Date Start'] || 0) - (b['Date Start'] || 0);
        });
        const coverage = [];
        for (const action of sorted) {
            const start = action['Date Start'] ?? 0;
            const end = action['Date End'] ?? start;
            if (coverage.some(([cs, ce]) => start < ce && end > cs)) continue;
            coverage.push([start, end]);
            kept.push(action);
        }
    }
    return kept;
}

// Fasst mehrere lueckenlos aufeinanderfolgende Aktionen desselben Typs mit IDENTISCHEM Inhalt zu
// einer einzigen Karte mit kombinierter Start-/Endzeit zusammen - rein fuer die Anzeige. Der Store
// dahinter bleibt stundenweise (jede Stunde bleibt ein eigener Datensatz, der einzeln neu berechnet
// und ausgetauscht wird, sobald ein frischer Optimierungslauf eintrifft - siehe compute_heizung_
// actions & co. in app.py) - hier wird nichts zusammengelegt oder geloescht, nur anders gruppiert
// dargestellt. Zwei Aktionen gelten als identisch, wenn Action Name/Status/Execution Status/
// Subtitle/Target Value uebereinstimmen, keine der beiden ein Log oder eine Fehlermeldung traegt
// (eine Karte mit Log/Fehler bleibt immer einzeln sichtbar) und ihre Zeitfenster nahtlos aneinander
// anschliessen (Date End der einen == Date Start der naechsten).
function coalesceConsecutiveShyftActions(actions) {
    const chronological = [...actions].sort((a, b) => (a['Date Start'] || 0) - (b['Date Start'] || 0));
    const merged = [];
    for (const action of chronological) {
        const last = merged[merged.length - 1];
        if (last
            && last['Action Name'] === action['Action Name']
            && last['Status'] === action['Status']
            && last['Execution Status'] === action['Execution Status']
            && last['Subtitle'] === action['Subtitle']
            && last['Target Value'] === action['Target Value']
            && !last['Log'] && !action['Log']
            && !last['Error Message'] && !action['Error Message']
            && last['Date End'] === action['Date Start']) {
            last['Date End'] = action['Date End'];
            continue;
        }
        merged.push({...action});
    }
    // Wieder absteigend nach Date End, wie der Rest der Liste (siehe renderShyftActions).
    return merged.sort((a, b) => (b['Date End'] || 0) - (a['Date End'] || 0));
}

function renderShyftActions(container, actions, displayMaxDays = 3) {
    // Aufgeklappt-Zustand der Logs behalten, aber nicht mehr vorhandene Aktionen aus dem Set werfen.
    const validLogKeys = new Set(actions.map(actionLogKey));
    for (const k of [...openActionLogKeys]) if (!validLogKeys.has(k)) openActionLogKeys.delete(k);
    container.innerHTML = '';

    // Die Liste zeigt bewusst nur ein begrenztes Fenster (serverseitig, siehe readShyftActions /
    // SHYFT_ACTIONS_DISPLAY_MAX_DAYS) - der Aktions-Store selbst wird nicht beschnitten.
    const windowLabel = displayMaxDays === 1 ? 'im letzten Tag' : `in den letzten ${displayMaxDays} Tagen`;

    if (actions.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'shyftActionsEmpty';
        empty.textContent = `Es wurden ${windowLabel} keine Aktionen berechnet.`;
        container.appendChild(empty);
        return;
    }

    // Geräte-Filter (siehe renderShyftActionsFilter) anwenden.
    const hidden = getHiddenShyftDevices();
    const visible = dedupeOverlappingSameNameActions(actions.filter(a => !hidden.has(shyftActionDeviceKey(a))));
    if (visible.length === 0) {
        const empty = document.createElement('div');
        empty.className = 'shyftActionsEmpty';
        empty.textContent = 'Für die ausgewählten Geräte gibt es keine Aktionen.';
        container.appendChild(empty);
        return;
    }

    // "Jetzt"-Marker (durchgehende Linie, siehe .shyftNowMarker) chronologisch korrekt einsortiert
    // (Nutzer-Feedback): die Liste ist absteigend nach Date End sortiert (spaeteste zuerst, siehe
    // unten) - der Marker gehoert genau zwischen die letzte noch nicht abgeschlossene Aktion
    // (aktiv oder noch in der Zukunft) und die erste bereits beendete. Das muss auf Ebene der
    // EINZELNEN (bereits zusammengefassten) Karte entschieden werden, nicht pro Tag: ein Tag kann
    // durchaus sowohl eine noch bevorstehende als auch schon vergangene Aktionen enthalten (Nutzer-
    // Screenshot: "12:00-13:00" (noch bevorstehend) und mehrere fruehere Stunden desselben Tages).
    // Ein Hinweistext ("Keine Aktionen in den naechsten X Stunden geplant.") erscheint nur, wenn
    // gerade nichts aktiv laeuft - die Linie selbst steht immer, auch waehrend eine Aktion laeuft.
    const nowMs = Date.now();
    const showUpcomingHint = !hasActiveAction(visible);
    const futureStartsMs = visible.map(a => a['Date Start']).filter(s => typeof s === 'number' && s > nowMs);
    const nextStartMs = futureStartsMs.length > 0 ? Math.min(...futureStartsMs) : null;
    // Eine Karte gilt erst als "vergangen", wenn sie weder aktiv ist noch ihr Date End noch aussteht -
    // eine gerade laufende Aktion (Date Start in der Vergangenheit, aber Status "aktiv") bleibt also
    // oberhalb des Markers, genau wie eine noch bevorstehende.
    const isPastAction = (action) => {
        if ((action['Status'] || '').toLowerCase().startsWith('aktiv')) return false;
        const end = typeof action['Date End'] === 'number' ? action['Date End'] : action['Date Start'];
        return typeof end === 'number' && end <= nowMs;
    };

    function buildNowMarker() {
        const marker = document.createElement('div');
        marker.id = 'shyftNowMarker';
        marker.className = 'shyftNowMarker';
        if (showUpcomingHint) {
            marker.classList.add('has-text');
            const text = document.createElement('span');
            text.className = 'shyftNowMarkerText';
            if (nextStartMs === null) {
                text.textContent = 'Keine weiteren Aktionen geplant.';
            } else {
                const hours = Math.max(1, Math.ceil((nextStartMs - nowMs) / 3600000));
                text.textContent = `Keine Aktionen in den nächsten ${hours} Stunden geplant.`;
            }
            marker.appendChild(text);
        }
        return marker;
    }

    // sorted by Date End descending to match shyft-power's own ordering
    const sorted = [...visible].sort((a, b) => (b['Date End'] || 0) - (a['Date End'] || 0));

    const groups = new Map();
    for (const action of sorted) {
        const key = shyftDayKey(action['Date Start'] || action['Date End']);
        if (!groups.has(key)) {
            groups.set(key, []);
        }
        groups.get(key).push(action);
    }

    let markerInserted = false;
    for (const groupActions of groups.values()) {
        const dayDiv = document.createElement('div');
        dayDiv.className = 'shyftDayGroup';

        const heading = document.createElement('div');
        heading.className = 'shyftDayHeading';

        const dateLabel = document.createElement('span');
        dateLabel.className = 'shyftDayDate';
        dateLabel.textContent = formatShyftDayHeading(groupActions[0]['Date Start'] || groupActions[0]['Date End']);
        heading.appendChild(dateLabel);

        const savingsSum = groupActions.reduce((sum, a) => sum + (typeof a['Savings'] === 'number' ? a['Savings'] : 0), 0);
        const savingsLabel = document.createElement('span');
        savingsLabel.className = 'shyftDaySavings ' + (savingsSum < 0 ? 'negative' : 'positive');
        savingsLabel.textContent = formatShyftEuro(savingsSum);
        heading.appendChild(savingsLabel);

        dayDiv.appendChild(heading);

        // savingsSum oben bleibt bewusst auf groupActions (ungemergt) - jede Stunde zaehlt einzeln
        // zur Tagessumme, unabhaengig davon, wie viele Karten daraus visuell werden.
        for (const action of coalesceConsecutiveShyftActions(groupActions)) {
            // Marker direkt vor die erste Karte setzen, die nicht mehr aktiv/zukuenftig ist - kann
            // mitten in einem Tag liegen (siehe Kommentar oben), deshalb Pruefung pro Karte statt pro Tag.
            if (!markerInserted && isPastAction(action)) {
                dayDiv.appendChild(buildNowMarker());
                markerInserted = true;
            }
            dayDiv.appendChild(buildShyftActionCard(action));
        }

        container.appendChild(dayDiv);
    }
    // Fallback fuer den (seltenen) Fall, dass wirklich JEDE sichtbare Aktion noch in der Zukunft
    // liegt (z.B. frisch eingerichtetes Addon ohne Historie) - dann kam der Marker oben in der
    // Schleife nie zum Zug und gehoert ans Ende der (absteigend sortierten) Liste.
    if (!markerInserted) {
        container.appendChild(buildNowMarker());
    }

    maybeAutoScrollToActiveShyftActions();
}

// Bei JEDEM Wechsel auf die Gerätesteuerung (nicht nur beim allerersten Seitenaufruf, siehe
// Nutzer-Korrektur: das Addon laeuft als HA-Ingress-Panel und ein "Seitenaufruf" im Sinne von
// document.readyState passiert praktisch nur einmal pro Browser-Tab - ein erneuter Klick auf den
// Tab soll aber trotzdem jedes Mal zum "Jetzt"-Marker scrollen) zu #shyftNowMarker scrollen (siehe
// renderShyftActions) - bei zwei Dritteln der Bildschirmhoehe von oben (Nutzer-Vorgabe): die Liste ist absteigend
// sortiert, aktive und geplante Aktionen stehen also UEBER dem Marker (2/3 des Bildschirms), die bereits beendeten
// darunter (1/3). Der Marker existiert IMMER (auch waehrend eine Aktion aktiv laeuft, siehe dort), anders als
// die fruehere Ziel-Auswahl ueber ".is-active"-Karten, die bei "gerade nichts aktiv" leer lief.
//
// shyftActionsScrollRequestedAt: "beim naechsten fertigen Render dieses Tabs einmal scrollen" - wird von requestShyftActionsAutoScroll()
// (Tab-Klick, siehe setupTabs) gesetzt. maybeAutoScrollToActiveShyftActions wird nach JEDEM Rendern der Aktionsliste aufgerufen (Erstladen UND
// der 30-Sekunden-Auto-Refresh, siehe refreshShyftActions) - ohne offenen Wunsch ist das dort ein no-op, daher stoert der periodische
// Hintergrund-Refresh die Scrollposition nicht.
// Zuverlaessigkeit (Nutzer-Meldung "funktioniert nicht zuverlaessig"): frueher scrollte schon der Tab-Klick selbst sofort auf die noch
// VORHANDENE (alte) Liste, danach ersetzte das Neuladen (refreshActiveTabNow) die Karten - die Position stimmte dann nicht mehr, und das
// Pending-Flag war schon verbraucht. Ausserdem verbrauchte der Klick es auch, wenn der Container nur eine Fehlermeldung enthielt, und
// nachladende Bilder in den Karten verschoben den Marker nach dem Scrollen. Jetzt:
//  - der Tab-Klick merkt sich den Wunsch nur (mit Ablaufzeit), gescrollt wird erst nach dem Rendern der FRISCH geladenen Liste (der Klick loest
//    ohnehin ein Neuladen aus), und nur, wenn der Marker wirklich im DOM steht;
//  - nach dem Scrollen wird die Position noch kurz nachgefuehrt (nachladende Bilder, Layout), solange der Nutzer nicht selbst scrollt/tippt.
let shyftActionsScrollRequestedAt = 0;
const SHYFT_ACTIONS_SCROLL_REQUEST_TTL_MS = 15000;
const SHYFT_ACTIONS_SCROLL_SETTLE_MS = 2500;
let shyftLastUserInputAt = 0;
let shyftActionsAutoScrollRunId = 0;
['wheel', 'touchstart', 'touchmove', 'keydown', 'mousedown'].forEach(type => {
    window.addEventListener(type, () => { shyftLastUserInputAt = Date.now(); }, {passive: true, capture: true});
});

function requestShyftActionsAutoScroll() {
    shyftActionsScrollRequestedAt = Date.now();
}

function scrollShyftNowMarkerIntoPlace(marker) {
    // bei zwei Dritteln der Bildschirmhoehe von oben (siehe oben); relativ zur aktuellen Position, daher beliebig oft wiederholbar
    const delta = marker.getBoundingClientRect().top - window.innerHeight * 2 / 3;
    if (Math.abs(delta) > 2) window.scrollBy({top: delta, behavior: 'auto'});
}

function maybeAutoScrollToActiveShyftActions() {
    if (!shyftActionsScrollRequestedAt) return;
    if (Date.now() - shyftActionsScrollRequestedAt > SHYFT_ACTIONS_SCROLL_REQUEST_TTL_MS) {
        shyftActionsScrollRequestedAt = 0;  // abgelaufen (z.B. Laden fehlgeschlagen) - ein spaeterer Refresh soll nicht ungefragt scrollen
        return;
    }
    const panel = document.getElementById('tab-geraetesteuerung');
    if (!panel || !panel.classList.contains('active')) return;
    const container = document.getElementById('shyftActionsBody');
    const marker = document.getElementById('shyftNowMarker');
    if (!container || !marker) return; // Liste (noch) nicht gerendert - der Wunsch bleibt bis zum naechsten Rendern/zum Ablauf bestehen
    shyftActionsScrollRequestedAt = 0;
    const runId = ++shyftActionsAutoScrollRunId;
    const startedAt = Date.now();
    const settle = () => {
        // abgebrochen, wenn inzwischen neu gerendert (Marker ausgetauscht), ein neuer Lauf gestartet wurde oder der Nutzer selbst bedient hat
        if (runId !== shyftActionsAutoScrollRunId || !marker.isConnected || shyftLastUserInputAt > startedAt) return;
        scrollShyftNowMarkerIntoPlace(marker);
    };
    // rAF, damit das Layout steht, bevor die Position gemessen wird; danach nachfuehren (Bilder laden nach, siehe oben)
    requestAnimationFrame(settle);
    setTimeout(settle, 250);
    setTimeout(settle, 900);
    const onImageLoad = () => settle();
    container.addEventListener('load', onImageLoad, true);
    setTimeout(() => container.removeEventListener('load', onImageLoad, true), SHYFT_ACTIONS_SCROLL_SETTLE_MS);
}

// --- Gerätesteuerung: Schalter "Steuerung aktivieren/deaktivieren" je Aktionstyp --------------------------
// Karten wie auf der Seite oben (siehe #shyftControlToggles): Symbol, Beschriftung, Schalter. Der Schalter nutzt dieselbe
// Id (<Aktionstyp>_toggle) und dieselbe Speicherlogik (buildToggleSwitch) wie frueher auf der Konfigurationsseite -
// saveConfigurationNow liest ihn weiter ueber diese Id. Gezeigt wird nur, was eingebunden ist (siehe
// controlSectionHasRealDevice).
const CONTROL_TOGGLE_ICONS = {
    thermometer: '<path d="M14 14.76V5a2 2 0 0 0-4 0v9.76a4 4 0 1 0 4 0z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/>',
    radiator: '<path d="M5 5v14M10 5v14M15 5v14M20 5v14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
    battery: '<rect x="2" y="7" width="17" height="10" rx="2" fill="none" stroke="currentColor" stroke-width="2"/><rect x="20" y="10" width="2" height="4" fill="currentColor"/><rect x="5" y="10" width="6" height="4" fill="currentColor"/>',
    car: '<path d="M5 17H3v-5l2-6h14l2 6v5h-2M3 12h18" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/><circle cx="7.5" cy="17" r="1.6" fill="currentColor"/><circle cx="16.5" cy="17" r="1.6" fill="currentColor"/>',
    plug: '<path d="M9 3v5M15 3v5M7 8h10v4a5 5 0 0 1-10 0V8zM12 17v4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>',
};

const CONTROL_TOGGLE_CARDS = [
    {key: 'hot_water', sectionKey: 'waermepumpe', label: 'Warmwasser steuern', icon: 'thermometer'},
    {key: 'heating_target_temp', sectionKey: 'waermepumpe', label: 'Heizung steuern', icon: 'radiator'},
    {key: 'battery_grid_charge', sectionKey: 'batterie', label: 'Batterie netzladen', icon: 'battery'},
    {key: 'battery_charge_shift_pv_surplus', sectionKey: 'batterie', label: 'Batterie schonen (PV-Überschuss)', icon: 'battery'},
    {key: 'battery_discharge_shift', sectionKey: 'batterie', label: 'Batterie-Entladen verschieben', icon: 'battery'},
    {key: 'car_charge_start', sectionKey: 'wallbox', label: 'Auto laden', icon: 'car'},
    {key: 'consumer_on', sectionKey: 'sonstiger_verbraucher', label: 'Verbraucher steuern', icon: 'plug'},
];

// Ein Geraet gilt als eingebunden, wenn die Kachel ein ECHTES Geraet (nicht nur das Demo-Geraet) ausgewaehlt hat UND mindestens
// eine Home-Assistant-Entitaet dafuer hinterlegt ist - ein reiner Demomodus oder eine leere Kachel zeigt keine Schalter.
function controlSectionHasRealDevice(sectionKey) {
    const section = INTEGRATION_SECTIONS.find(s => s.key === sectionKey);
    if (!section) return false;
    const ids = (configData['integrationMappings'] || {})[sectionKey] || [];
    if (!ids.some(id => id !== DEMO_INTEGRATION_ID)) return false;
    const sensors = configData['sensorMappings'] || {};
    return section.sensors.some(key => {
        const value = sensors[key];
        return Array.isArray(value) ? value.some(Boolean) : !!value;
    });
}

// Mit aktivem Heizstab gehoert "Warmwasser steuern" zur Heizstab-Kachel und "Heizung steuern" entfaellt (Waermepumpe deaktiviert).
function controlCardSectionKey(card) {
    if (card.sectionKey === 'waermepumpe' && isHeatingRodActive()) return card.key === 'hot_water' ? 'heizstab' : null;
    return card.sectionKey;
}

function renderControlToggles() {
    const bar = document.getElementById('shyftControlToggles');
    if (!bar) return;
    const cards = CONTROL_TOGGLE_CARDS.filter(card => controlSectionHasRealDevice(controlCardSectionKey(card)));
    const enabled = configData['actionTypeEnabled'] || {};
    const structure = cards.map(card => card.key).join('|');
    if (bar.dataset.structure === structure) {
        // gleiche Karten: nur die Schalterstellung angleichen (z.B. nach einer Aenderung auf der Konfigurationsseite)
        for (const card of cards) {
            const input = document.getElementById(card.key + ACTION_TOGGLE_POSTFIX);
            if (input) input.checked = enabled[card.key] !== false;
        }
        return;
    }
    bar.dataset.structure = structure;
    bar.innerHTML = '';
    bar.hidden = cards.length === 0;
    for (const card of cards) {
        const item = document.createElement('div');
        item.className = 'shyftControlToggle';
        const icon = document.createElement('span');
        icon.className = 'shyftControlToggleIcon';
        icon.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${CONTROL_TOGGLE_ICONS[card.icon] || ''}</svg>`;
        const label = document.createElement('span');
        label.className = 'shyftControlToggleLabel';
        label.textContent = card.label;
        item.append(icon, label, buildToggleSwitch(card.key + ACTION_TOGGLE_POSTFIX, enabled[card.key] !== false));
        bar.appendChild(item);
    }
}

// Blendet die Schalter-Leiste beim Herunterscrollen aus und beim Hinaufscrollen (bzw. ganz oben) wieder ein - sie klebt
// sonst unter der Kopfzeile und nimmt auf dem Handy viel Platz weg.
function setupControlTogglesAutoHide() {
    const bar = document.getElementById('shyftControlToggles');
    if (!bar) return;
    let lastY = window.scrollY;
    // Ausgeblendet wird NUR, wenn der Nutzer selbst scrollt (Mausrad, Touch, Tastatur, Scrollbalken ziehen). Programmatisches
    // Scrollen - z.B. der automatische Sprung zur aktuellen Aktion beim Oeffnen der Seite (maybeAutoScrollToActiveShyftActions)
    // oder Layout-Aenderungen beim Laden - liess die Leiste sonst kurz aufblitzen und sofort wieder verschwinden.
    let lastUserInputAt = 0;
    const markUserInput = () => { lastUserInputAt = Date.now(); };
    for (const type of ['wheel', 'touchmove', 'keydown', 'mousedown']) {
        window.addEventListener(type, markUserInput, {passive: true});
    }
    window.addEventListener('scroll', () => {
        const y = window.scrollY;
        const byUser = Date.now() - lastUserInputAt < 1000;
        if (y <= 24 || y < lastY - 4) bar.classList.remove('is-hidden');
        else if (byUser && y > lastY + 4) bar.classList.add('is-hidden');
        lastY = y;
    }, {passive: true});
    // Beim Oeffnen der Gerätesteuerung-Seite immer eingeblendet starten (siehe setupTabs/loadShyftActions).
    window.showControlToggles = () => {
        bar.classList.remove('is-hidden');
        lastY = window.scrollY;
        lastUserInputAt = 0;
    };
}

async function loadShyftActions() {
    renderControlToggles();
    const container = document.getElementById('shyftActionsBody');
    if (!container) return;

    try {
        const result = await getJson(shyftActionsUri);
        if (result.status !== 'success') {
            showShyftActionsError(container);
            return;
        }
        const actions = (result.response && result.response.actions) || [];
        const displayMaxDays = (result.response && result.response.display_max_days) || 3;
        lastShyftActions = actions;
        lastShyftDisplayMaxDays = displayMaxDays;
        renderShyftActionsFilter(actions);
        renderShyftActions(container, actions, displayMaxDays);
    } catch (err) {
        console.log(err);
        showShyftActionsError(container);
    }
}

function showShyftActionsError(container) {
    container.innerHTML = '';
    const bar = document.getElementById('shyftActionsFilter');
    if (bar) bar.innerHTML = '';
    const error = document.createElement('div');
    error.className = 'shyftActionsError';
    error.textContent = 'Leider konnten keine Aktionen abgerufen werden, überprüfe die Verbindung zu shyft-power.';
    container.appendChild(error);
}

// "Heute: 3 kWh | Morgen: 23 kWh | Übermorgen: 22 kWh" - der volle PV-Ertrag pro Kalendertag
// (lokale Zeit), summiert aus den stündlichen kW-Werten (ein kW-Wert über eine Stunde ist per
// Definition eine kWh). "Heute" ist seit 0.0.45.354 ebenfalls der Gesamttag (Ist bis jetzt + Prognose).
//
// "Übermorgen" wird erst ab 21 Uhr ausgewiesen (siehe computePvEnergySummary) - vorher deckt das
// 48h-Fenster diesen Tag nicht vollstaendig ab, die Summe wirkte irrefuehrend unvollstaendig. "Vollstaendig" heißt hier
// ohnehin nicht "Mitternacht bis Mitternacht", sondern "die PV-Erzeugung ist erkennbar auf 0
// gefallen": sobald ab PV_COMPLETE_CHECK_FROM_HOUR (17 Uhr - spätestens 21 Uhr wäre auch im
// Hochsommer sicher, im Winter geht die Sonne aber teils schon um 17 Uhr unter) ein Wert nahe 0
// auftaucht, gilt der Tag als abgeschlossen; ein erneuter Anstieg danach ist im selben Kalendertag
// praktisch ausgeschlossen. Nur "Heute" ist von dieser Prüfung ausgenommen (enthaelt ohnehin schon die Ist-Werte bis jetzt).
// Die "Einsatzplan"-Karte direkt unter dem PV-Prognose-Chart: Kennzahlen des aktuellen
// Optimierungslaufs (siehe _compute_einsatzplan_summary in app.py), einmal pro Dashboard-Ladung
// aus /dashboard/chart-data gelesen (keine eigene Live-Berechnung im Frontend noetig).
function formatEinsatzplanValue(value, unit, decimals) {
    if (value === null || value === undefined) return '-';
    const formatted = decimals ? value.toFixed(decimals) : Math.round(value);
    // unit optional (leer/null) - fuer die Heute|Morgen-Kurzwerte hinter der grossen Zahl (siehe
    // buildEinsatzplanCard), wo die Einheit schon einmal an der grossen Zahl steht und nicht noch
    // zweimal wiederholt werden soll (v.a. bei "Cent/kWh" faellt das unnoetig lang aus).
    return unit ? `${formatted} ${unit}` : `${formatted}`;
}

// Reihenfolge/Einheiten/Nachkommastellen der Kacheln - dieselben Keys stehen sowohl auf
// Top-Level von 'einsatzplan' (voller Zeitraum) als auch unter 'einsatzplan.heute'/'.morgen'
// (siehe _compute_einsatzplan_kpis in app.py).
// "Berechnet um XX:XX Uhr" in der Einsatzplan-Legende wird farblich markiert, je aelter der
// zugrundeliegende Optimierungslauf ist - Nutzer-Vorgabe, damit ein veralteter (z.B. wegen eines
// fehlgeschlagenen stuendlichen Dashboard-Syncs eingefrorener) Plan sofort auffaellt statt nur an
// falsch wirkenden Chart-Werten erkennbar zu sein.
const EINSATZPLAN_STALE_WARN_MS = (60 + 10) * 60 * 1000;  // 1:10 h
const EINSATZPLAN_STALE_ERROR_MS = (2 * 60 + 10) * 60 * 1000;  // 2:10 h

const EINSATZPLAN_STATS = [
    ['kosten_eur', 'Kosten', '€', 2],
    ['stromverbrauch_kwh', 'Stromverbrauch', 'kWh', 0],
    ['netzstrom_preis_cent', 'ø Netzstrom', 'ct/kWh', 1],
    ['autarkie_pct', 'Autarkie', '%', 0],
    ['eigenverbrauch_pct', 'Eigenverbrauch', '%', 0],
    ['stromertrag_eur', 'Stromertrag', '€', 2],
];

// Kachel "Ersparnis ggü. fossil" im Einsatzplan (Heute | Morgen, siehe _compute_fossil_summary in app.py / fossil_comparison.py): was dieselbe
// Energie von Waermepumpe und Auto mit Gas und E10 gekostet haette, minus dem Strom dafuer. Naeherung - die Herleitung steht im "?"-Popup.
function fossilExplanationLines(label, d) {
    const fmt = (v, dec) => v.toLocaleString('de-DE', {minimumFractionDigits: dec, maximumFractionDigits: dec});
    const a = d.assumptions || {};
    return [
        `${label}: ${fmt(d.savings_eur, 2)} € = ${fmt(d.fossil_cost_eur, 2)} € fossil − ${fmt(d.electric_cost_eur, 2)} € Strom`,
        `• Wärmepumpe ${fmt(d.heatpump_el_kwh, 1)} kWh Strom liefern ${fmt(d.heat_kwh, 1)} kWh Wärme (simuliert). Ein Gaskessel (Wirkungsgrad ${Math.round((a.boiler_efficiency || 0) * 100)} %) bräuchte dafür ${fmt(d.gas_kwh, 1)} kWh Gas × ${fmt(d.gas_ct_per_kwh, 1)} ct = ${fmt(d.fossil_gas_cost_eur, 2)} €`,
        `• Auto ${fmt(d.ev_kwh, 1)} kWh Strom ≈ ${fmt(d.fuel_liters, 1)} l E10 (${fmt(a.ice_l_per_100km, 1)} l/100 km, abgeleitet aus deinen ${fmt(a.ev_kwh_per_100km, 1)} kWh/100 km) × ${fmt(d.e10_eur_per_l, 3)} €/l = ${fmt(d.fossil_fuel_cost_eur, 2)} €`,
        `• Zusammen: ${fmt(d.heatpump_el_kwh + d.ev_kwh, 1)} kWh × ø ${fmt(d.avg_power_price_eur_kwh * 100, 1)} ct/kWh = ${fmt(d.electric_cost_eur, 2)} €`,
    ];
}

function fossilExplanation(fossil) {
    const lines = ['Ersparnis ggü. fossilem Haushalt mit Gasheizung und Benzinauto (E10).'];
    if (fossil.heute.demo) {
        lines.push('', 'Beispielwerte – echte Werte erscheinen, sobald dein shyft-power-Zugang eingerichtet ist.');
        return lines.join('\n');
    }
    lines.push('', ...fossilExplanationLines('Heute', fossil.heute));
    if (fossil.morgen) lines.push('', ...fossilExplanationLines('Morgen', fossil.morgen));
    lines.push('', 'Verbräuche näherungsweise aus dem Shyft-Einsatzplan abgeleitet.');
    return lines.join('\n');
}

// Haengt "Ersparnis ggü. fossil" (Heute | Morgen) mit "?"-Popup an das Raster der Einsatzplan-Kacheln.
let fossilTooltipOpen = false;
let fossilTooltipOutsideClickBound = false;
function appendFossilStat(grid, fossil) {
    const fmt = v => v.toLocaleString('de-DE', {minimumFractionDigits: 2, maximumFractionDigits: 2});
    const stat = document.createElement('div');
    stat.className = 'einsatzplanStat hasValueTooltip';
    const labelEl = document.createElement('div');
    labelEl.className = 'einsatzplanStatLabel';
    labelEl.textContent = 'Ersparnis ggü. fossil';
    const icon = document.createElement('span');
    icon.className = 'einsatzplanHelpIcon';
    icon.textContent = '?';
    labelEl.appendChild(icon);
    const valueRow = document.createElement('div');
    valueRow.className = 'einsatzplanStatValueRow';
    const valueEl = document.createElement('span');
    valueEl.className = 'einsatzplanStatValue';
    const heuteText = fmt(fossil.heute.savings_eur);
    valueEl.textContent = fossil.morgen ? `${heuteText} | ${fmt(fossil.morgen.savings_eur)}` : heuteText;
    const unitEl = document.createElement('span');
    unitEl.className = 'einsatzplanStatUnit';
    unitEl.textContent = '€';
    valueRow.appendChild(valueEl);
    valueRow.appendChild(unitEl);
    stat.appendChild(labelEl);
    stat.appendChild(valueRow);
    const bubble = attachTooltip(stat, fossilExplanation(fossil));
    bubble.classList.add('fossilTooltipText');
    // Mobil: Tippen oeffnet/schliesst das Popup (Hover gibt es dort nicht verlaesslich), Tippen daneben schliesst es.
    // Der Auf-/Zu-Zustand liegt ausserhalb des Elements: das Dashboard baut die Kachel bei jedem 30-s-Refresh neu auf, sonst
    // schloesse sich das Popup dabei von selbst. Ein einziger Dokument-Listener (kein neuer je Neuaufbau).
    stat.classList.toggle('tooltipOpen', fossilTooltipOpen);
    stat.addEventListener('click', e => {
        e.stopPropagation();
        fossilTooltipOpen = !fossilTooltipOpen;
        stat.classList.toggle('tooltipOpen', fossilTooltipOpen);
    });
    if (!fossilTooltipOutsideClickBound) {
        fossilTooltipOutsideClickBound = true;
        document.addEventListener('click', () => {
            fossilTooltipOpen = false;
            document.querySelectorAll('.hasValueTooltip.tooltipOpen').forEach(el => el.classList.remove('tooltipOpen'));
        });
    }
    grid.appendChild(stat);
    grid.classList.add('withFossil');
}

function buildEinsatzplanCard(einsatzplan, optimizerRunning) {
    const card = document.createElement('div');
    card.className = 'einsatzplanCard';
    // Demomodus: erfundene Beispielzahlen statt einer Berechnung (siehe is_demo in app.py) - Band + eigener Legendentext.
    const isDemoPlan = !!einsatzplan.is_demo;
    if (isDemoPlan) {
        card.classList.add('einsatzplanCard--demo');
        card.appendChild(createDemoRibbon('Beispielzahlen – dein erster echter Plan folgt, sobald dein System eingerichtet ist'));
    }

    const title = document.createElement('div');
    title.className = 'einsatzplanTitle';
    title.textContent = 'Einsatzplan';
    card.appendChild(title);

    const heute = einsatzplan.heute || {};
    // Morgen fehlt, wenn der Einsatzplan nicht den ganzen morgigen Tag abdeckt (siehe _compute_einsatzplan_summary in app.py)
    const morgen = einsatzplan.morgen || null;

    const grid = document.createElement('div');
    grid.className = 'einsatzplanGrid';
    for (const [key, label, unit, decimals] of EINSATZPLAN_STATS) {
        const stat = document.createElement('div');
        stat.className = 'einsatzplanStat';
        const labelEl = document.createElement('div');
        labelEl.className = 'einsatzplanStatLabel';
        // Kosten: ist heute oder morgen negativ (Einspeiseerloes uebersteigt den Bezug), heisst die Kachel "Kosten/Ertrag" (negativer Wert = Ertrag)
        const isNegativeCost = key === 'kosten_eur' && ((heute[key] ?? 0) < 0 || (morgen && (morgen[key] ?? 0) < 0));
        labelEl.textContent = isNegativeCost ? 'Kosten/Ertrag' : label;
        // Zwei grosse Zahlen "Heute | Morgen" (ohne Morgen nur eine), dahinter klein die Einheit.
        const valueRow = document.createElement('div');
        valueRow.className = 'einsatzplanStatValueRow';
        const valueEl = document.createElement('span');
        valueEl.className = 'einsatzplanStatValue';
        const heuteText = formatEinsatzplanValue(heute[key], null, decimals);
        valueEl.textContent = morgen ? `${heuteText} | ${formatEinsatzplanValue(morgen[key], null, decimals)}` : heuteText;
        const unitEl = document.createElement('span');
        unitEl.className = 'einsatzplanStatUnit';
        unitEl.textContent = unit;
        valueRow.appendChild(valueEl);
        valueRow.appendChild(unitEl);
        stat.appendChild(labelEl);
        stat.appendChild(valueRow);
        grid.appendChild(stat);
    }
    if (einsatzplan.fossil && einsatzplan.fossil.heute) {
        appendFossilStat(grid, einsatzplan.fossil);
    }
    card.appendChild(grid);

    const legend = document.createElement('div');
    legend.className = 'einsatzplanLegend';
    // validated_at: der Plan wurde zuletzt geprueft und "passt noch" (die stuendliche Optimierung wurde deshalb uebersprungen, siehe
    // skip_hourly_optimization_if_plan_fits in app.py) - dann zaehlt dieser Zeitpunkt fuer die Farbe, nicht das Alter der Berechnung.
    if (isDemoPlan) {
        legend.appendChild(document.createTextNode(`Demo-Zahlen, ${formatShyftTime(einsatzplan.creation_date)} Uhr. Beispielwerte, kein berechneter Einsatzplan – den erstellt shyft, sobald dein System eingerichtet ist.`));
        card.appendChild(legend);
        return card;
    }
    const validatedAt = einsatzplan.validated_at && einsatzplan.validated_at > einsatzplan.creation_date ? einsatzplan.validated_at : null;
    const ageMs = Date.now() - (validatedAt || einsatzplan.creation_date);
    const timeSpan = document.createElement('span');
    timeSpan.textContent = `Berechnet um ${formatShyftTime(einsatzplan.creation_date)} Uhr`;
    if (validatedAt) timeSpan.textContent += ` (um ${formatShyftTime(validatedAt)} Uhr geprüft: Optimierung übersprungen, der Plan passt noch)`;
    if (ageMs >= EINSATZPLAN_STALE_ERROR_MS) {
        timeSpan.className = 'einsatzplanLegendStaleError';
        timeSpan.textContent += '!';
    } else if (ageMs >= EINSATZPLAN_STALE_WARN_MS) {
        timeSpan.className = 'einsatzplanLegendStaleWarn';
    }
    legend.appendChild(timeSpan);
    // heute_bis_hour: der Einsatzplan reicht nicht bis zum Ende des heutigen Tages - "heute" ist dann nur bis dorthin gerechnet (und morgen fehlt).
    const daysText = einsatzplan.heute_bis_hour !== null && einsatzplan.heute_bis_hour !== undefined
        ? `für heute (bis ${einsatzplan.heute_bis_hour} Uhr)`
        : (morgen ? 'jeweils für heute und morgen' : 'für heute');
    // Nach "Berechnet um 15:55 Uhr!" (veralteter Plan) folgt der Satz ohne zusaetzlichen Punkt.
    const sentenceStart = timeSpan.textContent.endsWith('!') ? ' ' : '. ';
    legend.appendChild(document.createTextNode(`${sentenceStart}Kennzahlen ${daysText}, berechnet aus Ist-Werten (heute, bis jetzt) plus den prognostizierten Daten aus dem Einsatzplan (ab jetzt).`));
    if (optimizerRunning) {
        const running = document.createElement('span');
        running.className = 'einsatzplanLegendRunning';
        running.textContent = ' Neue Optimierung läuft…';
        legend.appendChild(running);
    }
    card.appendChild(legend);

    return card;
}

// Voller PV-Ertrag pro Kalendertag (lokale Zeit), summiert aus den stuendlichen kW-Werten
// (ein kW-Wert ueber eine Stunde ist per Definition eine kWh). "Heute" ist - wie die uebrigen
// Tageswerte - der GESAMTTAG (Nutzer-Vorgabe, vorher nur der Rest ab jetzt): vergangene Stunden mit
// ihrem Ist-Wert (actual, sonst Prognose), die laufende Stunde zeitanteilig (Ist-Energie seit
// Stundenbeginn aus actualFine + Prognose * verbleibender Stundenanteil), kommende Stunden mit der
// Prognose. Um 12:30 also: Ist 0-12 Uhr + Ist 12:00-12:30 + halbe Prognose der 12-Uhr-Stunde + Prognose ab 13 Uhr. Wird direkt IN buildPvForecastActualChart eingezeichnet (neben der
// "Jetzt"-Linie bzw. der jeweiligen Tagesgrenze), nicht mehr als eigener Text unter dem Chart -
// stand dort vorher ohne erkennbaren Bezug zum Chart direkt neben der (inhaltlich anderen)
// Einsatzplan-Karte und wurde faelschlich fuer deren "Stromverbrauch"-Kennzahl gehalten.
//
// Heute/Morgen immer, "Übermorgen" erst ab PV_DAY_AFTER_TOMORROW_FROM_HOUR Uhr (21 Uhr): das 48h-Fenster deckt diesen Tag
// erst dann (nahezu) vollstaendig ab - frueher wirkte die Summe irrefuehrend unvollstaendig.
function computePvEnergySummary(labels, values, actual = null, actualFine = null) {
    const PV_ZERO_THRESHOLD_KW = 0.05;
    const PV_COMPLETE_CHECK_FROM_HOUR = 17;
    const PV_DAY_AFTER_TOMORROW_FROM_HOUR = 21;
    const now = new Date();
    const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const currentHourStart = new Date(now.getFullYear(), now.getMonth(), now.getDate(), now.getHours());
    const dayLabels = ['Heute', 'Morgen', 'Übermorgen'];
    const sums = [0, 0, 0];
    const hasData = [false, false, false];
    const reachedZeroInEvening = [false, false, false];

    for (let i = 0; i < labels.length; i++) {
        const d = new Date(labels[i]);
        const startOfThatDay = new Date(d.getFullYear(), d.getMonth(), d.getDate());
        const dayOffset = Math.round((startOfThatDay - startOfToday) / (24 * 60 * 60 * 1000));
        if (dayOffset < 0 || dayOffset > 2) continue;
        let kwh = values[i] ?? 0;
        if (dayOffset === 0 && d < currentHourStart) {
            // schon vergangene Stunde: Ist-Wert (Stundenmittel in kW = kWh), sonst die Prognose
            const ist = actual ? actual[i] : null;
            kwh = (ist !== null && ist !== undefined) ? Math.max(0, ist) : kwh;
        } else if (dayOffset === 0 && d.getTime() === currentHourStart.getTime()) {
            kwh = currentHourPvKwh(currentHourStart, now, values[i] ?? 0, actualFine);
        }
        sums[dayOffset] += kwh;
        hasData[dayOffset] = true;
        if (d.getHours() >= PV_COMPLETE_CHECK_FROM_HOUR && values[i] <= PV_ZERO_THRESHOLD_KW) {
            reachedZeroInEvening[dayOffset] = true;
        }
    }

    // offset 0 = Heute (neben der "Jetzt"-Linie), offset 1 = Morgen (neben der 1. Tagesgrenze), offset 2 = Übermorgen -
    // der Aufrufer (buildPvForecastActualChart) ordnet ueber offset den passenden x-Koordinaten zu.
    const result = [];
    for (let offset = 0; offset < 3; offset++) {
        if (!hasData[offset]) continue;
        if (offset > 0 && !reachedZeroInEvening[offset]) continue;
        if (offset === 2 && now.getHours() < PV_DAY_AFTER_TOMORROW_FROM_HOUR) continue;
        result.push({offset, label: dayLabels[offset], kwh: Math.round(sums[offset])});
    }
    return result;
}

// Laufende Stunde anteilig: gemessene Energie seit Stundenbeginn (actualFine = [[ISO-Beginn, kW], ...]
// in 5-Minuten-Schritten, der letzte Schritt endet bei "jetzt") plus Prognose fuer den noch
// verbleibenden Teil der Stunde. Ohne Feinwerte wird der vergangene Teil mit der Prognose angesetzt.
function currentHourPvKwh(hourStart, now, forecastKw, actualFine) {
    const HOUR_MS = 60 * 60 * 1000;
    const elapsedMs = Math.min(HOUR_MS, Math.max(0, now - hourStart));
    const remainingFraction = 1 - elapsedMs / HOUR_MS;
    const hourEnd = new Date(hourStart.getTime() + HOUR_MS);
    const points = (actualFine || [])
        .map(([t, kw]) => [new Date(t), kw])
        .filter(([t, kw]) => t >= hourStart && t < hourEnd && t < now && kw !== null && kw !== undefined)
        .sort((a, b) => a[0] - b[0]);
    if (points.length === 0) return forecastKw;
    let actualKwh = 0;
    for (let i = 0; i < points.length; i++) {
        const segStart = points[i][0];
        const segEnd = i + 1 < points.length ? points[i + 1][0] : now;
        actualKwh += Math.max(0, points[i][1]) * Math.max(0, Math.min(segEnd, hourEnd) - segStart) / HOUR_MS;
    }
    // Luecke zwischen Stundenbeginn und erstem Feinwert (sollte bei 5-Minuten-Schritten nicht vorkommen) mit Prognose fuellen
    actualKwh += forecastKw * Math.max(0, points[0][0] - hourStart) / HOUR_MS;
    return actualKwh + forecastKw * remainingFraction;
}

// Renders one hourly time series as an interactive inline SVG line chart (no charting library).
// values/labels come straight from /dashboard/chart-data - labels are ISO timestamps this addon
// generated itself server-side (creation_date rounded down to the hour, +1h per row).
//
// options:
//   stepped     - draw a "step-after" path (each hourly value holds flat until the next hour,
//                 then jumps) instead of a straight line between points - for values that
//                 genuinely change once per hour (e.g. an hourly electricity price) rather than
//                 drifting smoothly, a straight line between points would misleadingly imply
//                 a gradual transition
//   colorBands  - {highThreshold, highColor, lowThreshold, lowColor, midColor,
//                 extremeThreshold, extremeColor} - colors each stepped segment by which band its
//                 (already valueScale-applied) value falls into, instead of a single accent color.
//                 extremeThreshold/extremeColor are optional - an additional band strictly above
//                 highThreshold (e.g. eye-catchingly expensive electricity prices). Only meaningful
//                 together with stepped.
//   valueScale  - multiplier applied to every value before anything else (e.g. 100 to show a
//                 €/kWh price as Cent/kWh)
//   minY        - clamps the auto-computed lower axis bound (never shown lower than this) - e.g.
//                 0 for a value that's never actually negative (PV-Leistung)
//   fixedMin/
//   fixedMax    - pins the axis bound to this exact value instead of the auto-computed (padded)
//                 one, regardless of the data's actual range - e.g. 0/100 for a percentage that
//                 should always show its full possible range (Ladestand)
//   decimals    - digits shown in the hover/tap tooltip

// "Huebsche" Y-Achsen-Schritte statt krummer Werte aus Min/Max (Nutzer-Vorgabe: z.B. "20/40/60 Cent
// statt 22.4/40.5", "0/10/20/30" bei Temperatur, "2.5/5" bei PV) - die Schrittweite bleibt variabel
// je nach Wertebereich des jeweiligen Charts/Datensatzes, wird aber immer auf eine der ueblichen
// "nice numbers" (1/2/2.5/5/10 je Zehnerpotenz) gerundet, statt den Bereich stur in (targetCount-1)
// gleiche Teile zu zerlegen. Gemeinsam genutzt von buildLineChart/buildForecastActualChart/
// buildComparisonChart statt je Chart eine eigene (bisher: feste 3 Ticks top/mitte/unten).
// Hoehe der Liniendiagramm-SVGs (viewBox 600 x CHART_SVG_HEIGHT) - 275 statt frueher 220 (+25 %), damit die Charts auf dem
// Handy (wo das SVG auf die Bildschirmbreite skaliert wird) nicht so flach wirken.
const CHART_SVG_HEIGHT = 275;

// Anteil der Diagrammhoehe, den eine Kurve mit "Versatz" (bandPrimary/secondSeries.band, z.B. Raumtemperatur) einnimmt:
// die Hauptkurve (linke Achse) im unteren, die zweite Kurve (rechte Achse) im oberen Teil - so liegen beide eher
// uebereinander statt aufeinander.
const CHART_BAND_FRACTION = 0.6;
// Die zweite Kurve (z.B. Innenraum) bekommt weniger Hoehe (oberes Band): Wertebereich enger, die Kurve liegt hoeher und deutlich
// ueber der Hauptkurve (Heizung-Soll im unteren Band) statt dicht daneben.
const CHART_BAND_FRACTION_SECOND = 0.4;

// Anzahl der Zeitbeschriftungen auf der x-Achse: auf dem Handy weniger, damit sie sich nicht ueberlappen ("Sa, 05 UhrSa, 12 Uhr").
// Abstand zweier aufeinanderfolgender Labels in ms (stuendliche Charts: 3600000, der Strompreis-Chart: 900000).
function chartStepMs(labels) {
    if (!labels || labels.length < 2) return 3600000;
    const step = new Date(labels[1]).getTime() - new Date(labels[0]).getTime();
    return step > 0 ? step : 3600000;
}

function chartXTickCount(n) {
    return Math.min(window.innerWidth <= 700 ? 4 : 6, n);
}

// Haelt den Tooltip innerhalb des Chart-Containers: er ist per translate(-50%) um die Maus-/Touch-Stelle zentriert und
// wuerde am linken/rechten Rand sonst abgeschnitten (bzw. dort umbrechen, siehe .dashboardChartTooltip in index.html).
function clampChartTooltip(tooltip) {
    const container = tooltip.parentElement;
    if (!container) return;
    const half = tooltip.offsetWidth / 2;
    const left = parseFloat(tooltip.style.left);
    if (isNaN(left)) return;
    tooltip.style.left = Math.min(Math.max(left, half), Math.max(half, container.clientWidth - half)).toFixed(1) + 'px';
}

// ---------------------------------------------------------------------------------------------------------------
// Legende der Dashboard-Charts: Linienmuster statt Punkten (durchgezogen = Ist-Wert, gestrichelt = Prognose) und
// Antippen/Anklicken eines Legenden-Eintrags blendet die zugehoerige Kurve aus bzw. wieder ein. Der Zustand wird je
// Chart und Kurve im Browser gespeichert (localStorage, ueberlebt Neuladen/Verlassen der Seite); Standard beim ersten
// Oeffnen: alles eingeblendet. Charts ohne chartKey (Aussentemperatur - nur eine Kurve) bekommen eine Legende ohne
// Schaltfunktion.
// ---------------------------------------------------------------------------------------------------------------
const CHART_HIDDEN_SERIES_STORAGE_KEY = 'shyftChartHiddenSeries';
const chartHiddenSeriesMemory = {};  // Rueckfall (und Cache), falls der Browser-Speicher nicht verfuegbar ist

function loadHiddenChartSeries(chartKey) {
    if (chartKey in chartHiddenSeriesMemory) return new Set(chartHiddenSeriesMemory[chartKey]);
    let list = [];
    try {
        const all = JSON.parse(localStorage.getItem(CHART_HIDDEN_SERIES_STORAGE_KEY) || '{}');
        if (Array.isArray(all[chartKey])) list = all[chartKey];
    } catch (err) { /* Browser-Speicher nicht verfuegbar oder kaputt: alles eingeblendet */ }
    chartHiddenSeriesMemory[chartKey] = list;
    return new Set(list);
}

function saveHiddenChartSeries(chartKey, hiddenSet) {
    chartHiddenSeriesMemory[chartKey] = [...hiddenSet];
    try {
        const all = JSON.parse(localStorage.getItem(CHART_HIDDEN_SERIES_STORAGE_KEY) || '{}');
        if (hiddenSet.size) all[chartKey] = [...hiddenSet]; else delete all[chartKey];
        localStorage.setItem(CHART_HIDDEN_SERIES_STORAGE_KEY, JSON.stringify(all));
    } catch (err) { /* egal - der Zustand gilt dann nur bis zum Neuladen */ }
}

// Zeitfenster der Dashboard-Charts (Handy): beim Oeffnen "heute plus ein halber Tag" (ab 0 Uhr heute 36 Stunden), per
// Wischen (ein Finger) verschiebbar, per Zwei-Finger-Zoom (Pinch) bis auf den gesamten Zeitraum aus- und wieder
// einzoomen. Das Fenster gilt fuer alle Charts gemeinsam (chartGlobalView, nur im Speicher - nach dem Neuladen gilt wieder
// der Standard); null = gesamter Zeitraum (Standard am Desktop). Ein Chart passt sich beim Zoomen/Wischen sofort an, die
// uebrigen nach dem Loslassen.
const CHART_MOBILE_MAX_WIDTH_PX = 700;
const CHART_DEFAULT_VIEW_HOURS = 36;
const CHART_MIN_VIEW_SPAN_MS = 8 * 3600000;

function defaultChartView() {
    try {
        if (!window.matchMedia || !window.matchMedia(`(max-width: ${CHART_MOBILE_MAX_WIDTH_PX}px)`).matches) return null;
    } catch (err) { return null; }
    const midnight = new Date();
    midnight.setHours(0, 0, 0, 0);
    return {startMs: midnight.getTime(), endMs: midnight.getTime() + CHART_DEFAULT_VIEW_HOURS * 3600000};
}

let chartGlobalView = defaultChartView();
const chartRefreshers = new Set();

function applyGlobalChartView(view, exceptEntry) {
    chartGlobalView = view;
    for (const entry of [...chartRefreshers]) {
        if (!entry.wrapper.isConnected) { chartRefreshers.delete(entry); continue; }
        if (entry !== exceptEntry) entry.refresh();
    }
}

// Indizes [i0, i1] der (stuendlichen) labels, die im Zeitfenster view liegen; full=true, wenn das Fenster den ganzen
// Zeitraum dieses Charts abdeckt (oder keins gesetzt ist). Das Fenster wird auf den Zeitraum des Charts geklemmt
// (Breite bleibt erhalten).
function chartWindowIndices(labels, view) {
    const n = labels.length;
    const full = {i0: 0, i1: n - 1, full: true};
    if (!view || n < 3) return full;
    const times = labels.map(l => new Date(l).getTime());
    const fullStart = times[0], fullEnd = times[n - 1];
    const span = view.endMs - view.startMs;
    if (!(span > 0) || span >= fullEnd - fullStart) return full;
    const start = Math.min(Math.max(view.startMs, fullStart), fullEnd - span);
    const end = start + span;
    let i0 = times.findIndex(t => t >= start - 1);
    let i1 = -1;
    for (let k = n - 1; k >= 0; k--) { if (times[k] <= end + 1) { i1 = k; break; } }
    if (i0 < 0 || i1 - i0 < 2) return full;
    return {i0, i1, full: false};
}

const sliceChartSeries = (series, w) => (Array.isArray(series) ? series.slice(w.i0, w.i1 + 1) : series);

// Y-Skala beim Zoomen/Verschieben (Nutzer-Vorgabe): bleibt fuer den ganzen Zeitraum gleich, statt sich an das sichtbare Fenster anzupassen.
// Die Chart-Funktionen veroeffentlichen ihre Skala nach dem Berechnen in ctx.scale und uebernehmen eine vorgegebene aus ctx.fixedScale.
// Hier wird sie einmal je Chart aus einem Probe-Bau mit dem vollen Zeitraum gewonnen (holder merkt sie sich fuer alle weiteren Fenster).
function applyFullRangeScale(ctx, holder, buildFull) {
    if (!holder.scale) {
        const probe = {hidden: ctx.hidden, toggle: null};
        buildFull(probe);
        holder.scale = probe.scale || null;
    }
    ctx.fixedScale = holder.scale;
}

// Touch-Bedienung der Charts (Handy), zentral statt je Chart:
//   Antippen             - Tooltip an dieser Stelle FESTSETZEN (bleibt stehen, auch nach Neuzeichnen/30-s-Refresh); erneut dieselbe
//                          Stelle antippen blendet ihn aus, eine andere Stelle (auch in einem anderen Chart) versetzt ihn
//   Kurz halten + ziehen - Tooltip ueber die Kurven schieben (Ablesen ohne dass der Finger die Stelle verdeckt, auch gezoomt)
//   Sofort wischen       - Zeitfenster verschieben (nur wenn gezoomt; sonst scrollt die Seite wie gewohnt)
//   Zwei Finger          - stufenlos zoomen (Pinch)
//   Doppeltippen         - Zeitfenster auf den Standard zuruecksetzen
// Das Neuzeichnen (entry.refresh) ersetzt das SVG waehrend der Geste: die Touch-Listener haengen deshalb direkt an den
// Touch-Zielen - ein Touch liefert seine Folge-Events weiter an sein urspruengliches Ziel, auch wenn es aus dem DOM verschwindet.
const CHART_LONG_PRESS_MS = 300;
const CHART_TAP_MAX_MOVE_PX = 8;
const CHART_DOUBLE_TAP_MS = 350;
let chartSticky = null;   // {key, ms}: festgesetzter Tooltip (Chart-Schluessel + Zeitpunkt), hoechstens einer
let chartLastTap = null;  // {time, x, y} fuer das Doppeltippen

function setChartSticky(entry, ms) {
    chartSticky = (entry && ms !== null && ms !== undefined) ? {key: entry.stickyKey, ms} : null;
    for (const other of chartRefreshers) {
        if (other !== entry && other.ctx && other.ctx.tooltipApi) other.ctx.tooltipApi.hide();
    }
}

// Schnittstelle eines gebauten Charts zum Touch-Controller (siehe ctx.tooltipApi in den Chart-Funktionen).
function makeChartTooltipApi({svgEl, labels, lastIndex, paddingLeft, plotWidth, width, showTooltip, hideTooltip}) {
    const indexAtClientX = clientX => {
        const rect = svgEl.getBoundingClientRect();
        if (rect.width === 0) return null;
        const scale = rect.width / width;
        return Math.max(0, Math.min(lastIndex, Math.round(((clientX - rect.left) / scale - paddingLeft) / plotWidth * lastIndex)));
    };
    return {
        showAtClientX: showTooltip,
        hide: hideTooltip,
        labelMsAtClientX: clientX => {
            const idx = indexAtClientX(clientX);
            return idx === null ? null : new Date(labels[idx]).getTime();
        },
        showAtLabelMs: ms => {
            const idx = labels.findIndex(l => new Date(l).getTime() === ms);
            const rect = svgEl.getBoundingClientRect();
            if (idx < 0 || idx > lastIndex || rect.width === 0) { hideTooltip(); return; }
            showTooltip(rect.left + (paddingLeft + idx / lastIndex * plotWidth) * rect.width / width);
        },
    };
}

function attachChartViewGestures(entry) {
    const wrapper = entry.wrapper;
    let g = null;
    let rafPending = false;
    const clamp01 = v => Math.min(1, Math.max(0, v));
    const tooltipApi = () => (entry.ctx && entry.ctx.tooltipApi) || null;

    function metrics() {
        const svg = wrapper.querySelector('svg.dashboardChartSvg');
        if (!svg) return null;
        const rect = svg.getBoundingClientRect();
        if (rect.width === 0) return null;
        const k = rect.width / 600;
        const plotLeft = entry.ctx && entry.ctx.plotLeft !== undefined ? entry.ctx.plotLeft : 52;
        const plotRight = entry.ctx && entry.ctx.plotRight !== undefined ? entry.ctx.plotRight : 15;
        return {left: rect.left + plotLeft * k, width: (600 - plotLeft - plotRight) * k};
    }
    function effectiveView() {
        const full = entry.fullRange();
        const fullSpan = full.endMs - full.startMs;
        const v = chartGlobalView;
        if (!v || v.endMs - v.startMs >= fullSpan) return {startMs: full.startMs, endMs: full.endMs, zoomed: false};
        const span = v.endMs - v.startMs;
        const start = Math.min(Math.max(v.startMs, full.startMs), full.endMs - span);
        return {startMs: start, endMs: start + span, zoomed: true};
    }
    function toView(startMs, spanMs) {
        const full = entry.fullRange();
        if (spanMs >= (full.endMs - full.startMs) * 0.98) return null;
        const start = Math.round(Math.min(Math.max(startMs, full.startMs), full.endMs - spanMs) / 3600000) * 3600000;
        return {startMs: start, endMs: start + spanMs};
    }
    function scheduleLive(view) {
        chartGlobalView = view;
        if (rafPending) return;
        rafPending = true;
        requestAnimationFrame(() => { rafPending = false; entry.refresh(); });
    }
    const cancelDefault = e => { if (e.cancelable) e.preventDefault(); };

    function onMove(e) {
        if (!g) return;
        const m = metrics();
        if (!m) return;
        if (g.mode === 'pinch' && e.touches.length >= 2) {
            const a = e.touches[0], b = e.touches[1];
            const dist = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) || 1;
            const mid = (a.clientX + b.clientX) / 2;
            const startSpan = g.start.endMs - g.start.startMs;
            const full = entry.fullRange();
            const newSpan = Math.min(full.endMs - full.startMs, Math.max(CHART_MIN_VIEW_SPAN_MS, startSpan * g.dist0 / dist));
            const anchorMs = g.start.startMs + clamp01((g.mid0 - m.left) / m.width) * startSpan;
            scheduleLive(toView(anchorMs - clamp01((mid - m.left) / m.width) * newSpan, newSpan));
            cancelDefault(e);
            e.stopPropagation();
            return;
        }
        if (e.touches.length !== 1) return;
        const touch = e.touches[0];
        g.lastX = touch.clientX;
        if (g.mode === 'pending') {
            const dx = touch.clientX - g.x0, dy = touch.clientY - g.y0;
            if (Math.hypot(dx, dy) > CHART_TAP_MAX_MOVE_PX) {
                clearTimeout(g.timer);
                // nur horizontal und nur gezoomt: Zeitfenster verschieben; sonst ignorieren (die Seite scrollt senkrecht)
                g.mode = (g.start.zoomed && Math.abs(dx) > Math.abs(dy)) ? 'pan' : 'none';
            }
        }
        if (g.mode === 'pan') {
            const span = g.start.endMs - g.start.startMs;
            scheduleLive(toView(g.start.startMs - (touch.clientX - g.x0) / m.width * span, span));
            cancelDefault(e);
            e.stopPropagation();
        } else if (g.mode === 'scrub') {
            const api = tooltipApi();
            if (api) api.showAtClientX(touch.clientX);
            cancelDefault(e);
            e.stopPropagation();
        }
    }
    function onEnd(e) {
        if (e.touches.length > 0) {
            if (g && g.mode === 'pinch') g.mode = 'ended';
            return;
        }
        const done = g;
        g = null;
        if (!done) return;
        clearTimeout(done.timer);
        if (e.type === 'touchcancel') {
            if (done.mode === 'pan' || done.mode === 'pinch' || done.mode === 'ended') applyGlobalChartView(chartGlobalView, entry);
            return;
        }
        if (done.mode === 'pan' || done.mode === 'pinch' || done.mode === 'ended') {
            applyGlobalChartView(chartGlobalView, entry);
            cancelDefault(e);
        } else if (done.mode === 'scrub') {
            const api = tooltipApi();
            setChartSticky(entry, api ? api.labelMsAtClientX(done.lastX) : null);
            cancelDefault(e);
        } else if (done.mode === 'pending') {
            // Antippen. cancelDefault unterdrueckt die vom Browser nachgeschobenen Maus-Events (mousemove/-leave), die den Tooltip sonst wieder aendern.
            cancelDefault(e);
            const now = Date.now();
            if (chartLastTap && now - chartLastTap.time < CHART_DOUBLE_TAP_MS && Math.hypot(done.x0 - chartLastTap.x, done.y0 - chartLastTap.y) < 40) {
                chartLastTap = null;
                applyGlobalChartView(defaultChartView(), null);  // Doppeltippen: Standard-Zeitfenster
                return;
            }
            chartLastTap = {time: now, x: done.x0, y: done.y0};
            const api = tooltipApi();
            if (!api) return;
            const ms = api.labelMsAtClientX(done.x0);
            if (chartSticky && chartSticky.key === entry.stickyKey && chartSticky.ms === ms) {
                api.hide();
                chartSticky = null;
            } else {
                api.showAtClientX(done.x0);
                setChartSticky(entry, ms);
            }
        }
    }
    function bind(el) {
        if (!el || el.__shyftChartGesture) return;
        el.__shyftChartGesture = true;
        el.addEventListener('touchmove', onMove, {passive: false});
        el.addEventListener('touchend', onEnd);
        el.addEventListener('touchcancel', onEnd);
    }

    wrapper.addEventListener('touchstart', e => {
        if (!e.target.closest || !e.target.closest('svg.dashboardChartSvg')) return;
        for (const t of e.changedTouches) bind(t.target);
        if (g) clearTimeout(g.timer);
        const eff = effectiveView();
        if (e.touches.length >= 2) {
            const a = e.touches[0], b = e.touches[1];
            g = {mode: 'pinch', dist0: Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) || 1, mid0: (a.clientX + b.clientX) / 2, start: eff};
        } else if (e.touches.length === 1) {
            const touch = e.touches[0];
            g = {mode: 'pending', x0: touch.clientX, y0: touch.clientY, lastX: touch.clientX, start: eff, timer: null};
            const current = g;
            current.timer = setTimeout(() => {
                if (g !== current || current.mode !== 'pending') return;
                current.mode = 'scrub';  // langes Halten ohne Bewegung: ab jetzt schiebt der Finger den Tooltip
                if (navigator.vibrate) { try { navigator.vibrate(8); } catch (err) { /* egal */ } }
                const api = tooltipApi();
                if (api) api.showAtClientX(current.lastX);
            }, CHART_LONG_PRESS_MS);
        }
    }, {capture: true, passive: true});
}

// Dezentes "Vergroessern"-Icon oben rechts an jedem Dashboard-Chart (nur Desktop, am Handy per CSS ausgeblendet - dort wird gescrollt/gezoomt).
function buildChartEnlargeButton(chartKey, build, info) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'chartEnlargeButton';
    button.title = 'Vergrößern';
    button.setAttribute('aria-label', 'Chart vergrößern');
    button.innerHTML = '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 2h4v4M6 14H2v-4M14 2l-5 5M2 14l5-5"/></svg>';
    button.addEventListener('click', () => openChartModal(chartKey, build, info));
    return button;
}

// Oeffnet denselben Chart gross in einem Modal (Bildschirmbreite mit Rand). Es wird ein zweiter, voll bedienbarer Chart ueber dieselbe
// build()-Funktion gebaut - nur mit der Modalbreite als SVG-Breite (ctx.chartWidth/chartHeight), damit Schrift und Linien in
// Originalgroesse bleiben und der Chart mehr Platz fuer den Zeitverlauf bekommt. Ausgeblendete Kurven (Legende) gelten gemeinsam.
let chartModalCleanup = null;
function openChartModal(chartKey, build, info) {
    if (chartModalCleanup) chartModalCleanup();
    const overlay = document.createElement('div');
    overlay.className = 'chartModalOverlay';
    const dialog = document.createElement('div');
    dialog.className = 'chartModalDialog';
    dialog.setAttribute('role', 'dialog');
    dialog.setAttribute('aria-modal', 'true');
    const closeButton = document.createElement('button');
    closeButton.type = 'button';
    closeButton.className = 'chartModalClose';
    closeButton.title = 'Schließen';
    closeButton.setAttribute('aria-label', 'Schließen');
    closeButton.textContent = '×';
    const body = document.createElement('div');
    body.className = 'chartModalBody';
    dialog.appendChild(closeButton);
    dialog.appendChild(body);
    overlay.appendChild(dialog);
    document.body.appendChild(overlay);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const chartSize = () => {
        const width = Math.max(600, Math.round(body.clientWidth || 600));
        const height = Math.max(CHART_SVG_HEIGHT, Math.min(800, Math.round(window.innerHeight * 0.92 - 170)));
        return {width, height};
    };
    const chartEl = makeToggleableChart(chartKey, build, {...info, isModal: true, chartSize});
    body.appendChild(chartEl);
    // Erst jetzt, wo der Chart im DOM steht, stimmt body.clientWidth - einmal passend neu zeichnen.
    chartEl.__chartEntry.refresh();

    const onResize = () => chartEl.__chartEntry.refresh();
    const onKey = event => { if (event.key === 'Escape') close(); };
    function close() {
        window.removeEventListener('resize', onResize);
        document.removeEventListener('keydown', onKey);
        document.body.style.overflow = previousOverflow;
        overlay.remove();
        chartModalCleanup = null;
    }
    chartModalCleanup = close;
    window.addEventListener('resize', onResize);
    document.addEventListener('keydown', onKey);
    closeButton.addEventListener('click', close);
    overlay.addEventListener('mousedown', event => { if (event.target === overlay) close(); });
    closeButton.focus();
}

// Baut einen Chart ueber build(ctx) und baut ihn bei Aenderungen an Ort und Stelle neu (Kurve ein-/ausblenden per Legende,
// Zeitfenster per Zoom/Wischen). ctx = {hidden: Set ausgeblendeter Kurven, toggle: Funktion(seriesId) | null (ohne chartKey),
// view: Zeitfenster | null}. Nur die von build() erzeugten Knoten werden getauscht, vom Aufrufer spaeter angehaengte
// Elemente (z.B. Prognose-Details unter "Ladestand Auto") bleiben erhalten. info.labels (stuendliche ISO-Zeitpunkte des
// vollen Zeitraums) schaltet das Zoom-/Wisch-Verhalten ein.
function makeToggleableChart(chartKey, build, info = {}) {
    let wrapper = null;
    let ownNodes = [];
    let lastCtx = null;
    const labelTimes = (info.labels || []).map(l => new Date(l).getTime());
    const entry = {
        wrapper: null,
        stickyKey: info.stickyKey || chartKey || null,
        fullRange: () => ({startMs: labelTimes[0], endMs: labelTimes[labelTimes.length - 1]}),
        refresh: () => rebuild(),
        get ctx() { return lastCtx; },
    };
    // info.chartSize (nur im Vergroessern-Modal, siehe openChartModal): Funktion -> {width, height} in SVG-Einheiten; ohne sie gelten die
    // festen Standardmasse der Chart-Funktionen (600 x CHART_SVG_HEIGHT).
    const makeCtx = () => {
        const size = info.chartSize ? info.chartSize() : null;
        return {hidden: chartKey ? loadHiddenChartSeries(chartKey) : new Set(), toggle: chartKey ? toggle : null, view: chartGlobalView,
            chartWidth: size ? size.width : null, chartHeight: size ? size.height : null};
    };
    function rebuild() {
        lastCtx = makeCtx();
        const next = build(lastCtx);
        const nextNodes = [...next.childNodes];
        const anchor = ownNodes[0] || null;
        for (const node of nextNodes) wrapper.insertBefore(node, anchor);
        for (const node of ownNodes) node.remove();
        ownNodes = nextNodes;
        restoreSticky();
    }
    // Festgesetzten Tooltip (siehe chartSticky) nach dem (Neu-)Bau wieder anzeigen - erst im naechsten Frame, wenn das SVG im DOM steht.
    function restoreSticky() {
        if (!chartSticky || !entry.stickyKey || chartSticky.key !== entry.stickyKey) return;
        const ms = chartSticky.ms;
        requestAnimationFrame(() => {
            if (wrapper.isConnected && lastCtx && lastCtx.tooltipApi) lastCtx.tooltipApi.showAtLabelMs(ms);
        });
    }
    function toggle(seriesId) {
        const hidden = loadHiddenChartSeries(chartKey);
        if (hidden.has(seriesId)) hidden.delete(seriesId); else hidden.add(seriesId);
        saveHiddenChartSeries(chartKey, hidden);
        rebuild();
    }
    lastCtx = makeCtx();
    wrapper = build(lastCtx);
    ownNodes = [...wrapper.childNodes];
    entry.wrapper = wrapper;
    wrapper.__chartEntry = entry;
    if (!info.isModal) wrapper.appendChild(buildChartEnlargeButton(chartKey, build, info));
    restoreSticky();
    if (labelTimes.length > 2) {
        chartRefreshers.add(entry);
        attachChartViewGestures(entry);
    }
    return wrapper;
}

// Reale Werte fortlaufend (Backend: actualFine = [[ISO-Zeitpunkt, Wert], ...] in 5-Minuten-Schritten) statt nur einmal je Stunde.
function parseFinePoints(points) {
    return (points || []).map(([t, v]) => [new Date(t).getTime(), v]).filter(([t, v]) => Number.isFinite(t) && Number.isFinite(v));
}

// Nur die feinen Punkte, die im Zeitraum der (ggf. auf ein Zeitfenster zugeschnittenen) Stunden-Labels liegen.
function filterFineByLabels(points, labels, binMs = 300000) {
    if (!points || labels.length === 0) return points;
    const fromMs = new Date(labels[0]).getTime() - binMs, toMs = new Date(labels[labels.length - 1]).getTime();
    return points.filter(([t]) => { const ms = new Date(t).getTime(); return ms >= fromMs && ms <= toMs; });
}

// Zeichnet feine Ist-Punkte [[ms, Wert], ...] als Linie (stepped: Treppe) und fasst gleichfarbige Abschnitte zu einem Pfad
// zusammen. colorFor(Wert vor einer Stunde, Wert) legt die Farbe fest (Richtung ueber eine Stunde statt je 5-Minuten-Schritt).
// areaParts + baseline (optional): zusaetzlich die Flaeche unter der Linie (gleiche Farbe, wie bei der Prognose) in areaParts; areaEndX
// verlaengert sie nach dem letzten Punkt waagerecht bis zu dieser x-Position (bis die Prognose-Flaeche beginnt).
function fineSeriesMarkup(points, {xOfMs, yOf, stepped = false, colorFor, binMs = 300000, areaParts = null, baseline = 0, areaEndX = null}) {
    const lookback = Math.max(1, Math.round(3600000 / binMs));
    const parts = [];
    let runColor = null, d = '', runStartX = 0, runEndX = 0, runEndY = 0;
    const flush = (final = false) => {
        if (d) {
            parts.push(`<path d="${d}" fill="none" stroke="${runColor}" stroke-width="2" />`);
            if (areaParts) {
                let area = d;
                let endX = runEndX;
                if (final && areaEndX !== null && areaEndX > endX) { area += ` L${areaEndX.toFixed(1)},${runEndY.toFixed(1)}`; endX = areaEndX; }
                areaParts.push(`<path d="${area} L${endX.toFixed(1)},${baseline.toFixed(1)} L${runStartX.toFixed(1)},${baseline.toFixed(1)} Z" fill="${runColor}" opacity="0.15" stroke="none" />`);
            }
        }
        d = ''; runColor = null;
    };
    for (let k = 0; k < points.length - 1; k++) {
        const [t0, v0] = points[k], [t1, v1] = points[k + 1];
        if (t1 - t0 > binMs * 2.5) { flush(); continue; }  // Luecke (z.B. Sensor ohne Daten)
        const color = colorFor(points[Math.max(0, k + 1 - lookback)][1], v1);
        const x0 = xOfMs(t0 + binMs / 2), x1 = xOfMs(t1 + binMs / 2);
        const seg = stepped
            ? `L${x1.toFixed(1)},${yOf(v0).toFixed(1)} L${x1.toFixed(1)},${yOf(v1).toFixed(1)}`
            : `L${x1.toFixed(1)},${yOf(v1).toFixed(1)}`;
        if (color !== runColor || !d) {
            flush();
            runColor = color;
            runStartX = x0;
            d = `M${x0.toFixed(1)},${yOf(v0).toFixed(1)} ${seg}`;
        } else {
            d += ` ${seg}`;
        }
        runEndX = x1;
        runEndY = yOf(v1);
    }
    flush(true);
    return parts.join('');
}

// Ein Legenden-Eintrag. style: 'solid' (Ist-Wert), 'dashed' (Prognose), 'both' (Kurve mit Ist-Wert und Prognose) oder
// 'square' (Flaeche, z.B. Aktion). id=null oder ctx.toggle=null: reine Beschriftung ohne Schaltfunktion.
function chartLegendEntry(ctx, {id = null, label, color = 'var(--color-text-secondary)', style = 'solid', opacity = null}) {
    const hidden = !!id && ctx.hidden.has(id);
    const interactive = !!id && !!ctx.toggle;
    const item = document.createElement(interactive ? 'button' : 'span');
    item.className = 'dashboardChartLegendItem' + (interactive ? ' dashboardChartLegendToggle' : '') + (hidden ? ' is-hidden' : '');
    if (interactive) {
        item.type = 'button';
        item.setAttribute('aria-pressed', hidden ? 'false' : 'true');
        item.title = hidden ? 'Zum Einblenden antippen' : 'Zum Ausblenden antippen';
        item.addEventListener('click', () => ctx.toggle(id));
    }
    const line = (x1, x2, dashed) => `<line x1="${x1}" y1="5" x2="${x2}" y2="5" stroke="${color}" stroke-width="2" ${dashed ? 'stroke-dasharray="4,3"' : ''} />`;
    let svg;
    if (style === 'square') {
        svg = `<svg width="12" height="10" viewBox="0 0 12 10"><rect x="0" y="0" width="12" height="10" fill="${color}" ${opacity ? `opacity="${opacity}"` : ''} /></svg>`;
    } else if (style === 'both') {
        svg = `<svg width="28" height="10" viewBox="0 0 28 10">${line(0, 11, false)}${line(15, 28, true)}</svg>`;
    } else {
        svg = `<svg width="20" height="10" viewBox="0 0 20 10">${line(0, 20, style === 'dashed')}</svg>`;
    }
    const icon = document.createElement('span');
    icon.style.display = 'inline-flex';
    icon.innerHTML = svg;
    item.appendChild(icon);
    item.appendChild(document.createTextNode(label));
    return item;
}

function computeNiceTicks(min, max, targetCount = 4) {
    const range = max - min;
    if (!isFinite(range) || range <= 0) return [min];
    const rawStep = range / targetCount;
    const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
    const residual = rawStep / magnitude;
    const niceResidual = [1, 2, 2.5, 5, 10].find(s => residual <= s) ?? 10;
    const step = niceResidual * magnitude;
    const start = Math.ceil(min / step) * step;
    const ticks = [];
    for (let v = start; v <= max + step * 1e-6; v += step) {
        let cleaned = Math.round(v / step) * step; // Gleitkomma-Drift (z.B. 0.30000000000000004) bereinigen
        if (Object.is(cleaned, -0)) cleaned = 0; // sonst zeigt toFixed() "-0.0" an einer Nulllinie
        ticks.push(cleaned);
    }
    return ticks.length ? ticks : [min];
}

// "Jetzt"-Markierung in den Charts: Punkt auf der Kurve mit einem zweiten, halbtransparenten Ring in Shyft-Gruen (kein senkrechter Strich mehr -
// der wurde mit den Tageswechsel-Linien verwechselt). Ring zuerst, damit der Punkt darueber liegt. Eigene Klassen (nicht dashboardChartMarker), damit
// der verschiebbare Hover-Punkt nicht mit diesem verwechselt wird (er wird per querySelector gesucht).
function nowDotSvg(cx, cy) {
    const x = Number(cx).toFixed(1), y = Number(cy).toFixed(1);
    return `<circle class="dashboardChartNowRing" r="9" cx="${x}" cy="${y}" /><circle class="dashboardChartNowDot" r="4.5" cx="${x}" cy="${y}" />`;
}

// Einheit an den Achsen statt im Titel: oben ueber der jeweiligen Achse (links die der Hauptkurve, rechts die der zweiten Kurve). Auf
// schmalen Bildschirmen (gleiche Grenze wie die vergroesserte Chart-Schrift in index.html) steht eine Einheit mit "/" (ct/kWh)
// zweizeilig ("ct/" ueber "kWh"), weil sie sonst nicht in den Rand neben den Achsenwerten passt - der Kopfbereich wird dafuer hoeher.
function chartAxisUnitText(unit) {
    return unit === 'Cent/kWh' ? 'ct/kWh' : unit;
}

function chartCompactUnits() {
    return typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia('(max-width: 600px)').matches;
}

function chartTopPadding(unit) {
    return chartCompactUnits() && String(chartAxisUnitText(unit) || '').includes('/') ? 38 : 20;
}

function chartAxisUnitMarkup(unit, x, anchor, paddingTop, color = 'var(--color-text-secondary)') {
    const text = chartAxisUnitText(unit);
    if (!text) return '';
    const slash = text.indexOf('/');
    const lines = chartCompactUnits() && slash > 0 ? [text.slice(0, slash + 1), text.slice(slash + 1)] : [text];
    const lastBaseline = paddingTop - 8;
    const lineStep = 17;
    const tspans = lines.map((line, i) => `<tspan x="${x}" y="${lastBaseline - (lines.length - 1 - i) * lineStep}">${line}</tspan>`).join('');
    return `<text x="${x}" y="${lastBaseline}" fill="${color}" text-anchor="${anchor}">${tspans}</text>`;
}

// Wie computeNiceTicks, aber nur "gerade" Schrittweiten (1, 2, 5, 10 ...) - fuer die rechte Achse: 5, 10, 15, 20 statt 2,5 / 7,5 / 12,5.
function computeEvenTicks(min, max, targetCount = 4) {
    const range = max - min;
    if (!isFinite(range) || range <= 0) return [min];
    const rawStep = range / targetCount;
    const magnitude = Math.pow(10, Math.floor(Math.log10(rawStep)));
    const residual = rawStep / magnitude;
    const step = ([1, 2, 5, 10].find(v => residual <= v) ?? 10) * magnitude;
    const ticks = [];
    for (let v = Math.ceil(min / step - 1e-9) * step; v <= max + step * 1e-6; v += step) {
        let cleaned = Math.round(v / step) * step;
        if (Object.is(cleaned, -0)) cleaned = 0;
        ticks.push(cleaned);
    }
    return ticks.length ? ticks : [min];
}

function buildLineChart(title, unit, labels, values, options = {}) {
    const scaleHolder = {};
    return makeToggleableChart(options.chartKey, ctx => {
        const w = chartWindowIndices(labels, ctx.view);
        if (w.full) return buildLineChartImpl(title, unit, labels, values, options, ctx);
        applyFullRangeScale(ctx, scaleHolder, probe => buildLineChartImpl(title, unit, labels, values, options, probe));
        const sliced = {...options};
        if (options.dashedFromIndex !== null && options.dashedFromIndex !== undefined) sliced.dashedFromIndex = Math.max(0, options.dashedFromIndex - w.i0);
        if (options.overlayForecast) sliced.overlayForecast = sliceChartSeries(options.overlayForecast, w);
        if (options.actionHours) sliced.actionHours = sliceChartSeries(options.actionHours, w);
        const windowLabels = sliceChartSeries(labels, w);
        if (options.primaryFine) sliced.primaryFine = filterFineByLabels(options.primaryFine, windowLabels);
        if (options.secondSeries) {
            const s = options.secondSeries;
            const fromMs = new Date(windowLabels[0]).getTime() - chartStepMs(windowLabels), toMs = new Date(windowLabels[windowLabels.length - 1]).getTime() + chartStepMs(windowLabels);
            sliced.secondSeries = {
                ...s, actual: sliceChartSeries(s.actual, w), forecast: sliceChartSeries(s.forecast, w), values: sliceChartSeries(s.values, w),
                fine: s.fine ? s.fine.filter(p => p[0] >= fromMs && p[0] <= toMs) : s.fine,
                actualFine: s.actualFine ? filterFineByLabels(s.actualFine, windowLabels) : s.actualFine,
            };
        }
        return buildLineChartImpl(title, unit, windowLabels, sliceChartSeries(values, w), sliced, ctx);
    }, {labels, stickyKey: options.chartKey || title});
}

function buildLineChartImpl(title, unit, labels, values, options = {}, ctx = {hidden: new Set(), toggle: null}) {
    const {legendSuffix = '', stepped = false, colorBands = null, slopeBands = null, valueScale = 1, minY = null, fixedMin = null, fixedMax = null, decimals = 1, round = false, subtitle = '', presenceForecast = null, blurredLabel = null, secondSeries = null, primaryLabel = null, dashedFromIndex = null, actionHours = null, overlayForecast = null, curveLegend = false, bandPrimary = null, primaryFine = null, axisMax = null, minSpan = null} = options;
    const width = ctx.chartWidth || 600, height = ctx.chartHeight || CHART_SVG_HEIGHT;
    // presenceForecast reserves an extra strip just above the x-axis labels for the
    // Anwesenheitsprognose overlay bar (see below). secondSeries (optionale zweite Kurve mit
    // eigener rechter Skala, siehe unten) braucht zusaetzlichen Platz rechts fuer ihre eigene
    // Achsenbeschriftung.
    const paddingLeft = 52, paddingRight = secondSeries ? 42 : 15, paddingTop = chartTopPadding(unit), paddingBottom = presenceForecast ? 38 : 26;
    ctx.plotLeft = paddingLeft;
    ctx.plotRight = paddingRight;
    const plotWidth = width - paddingLeft - paddingRight;
    const plotHeight = height - paddingTop - paddingBottom;

    const wrapper = document.createElement('div');
    // dashboardChartHalf: zusammen mit dem #dashboardBody-Flex-Layout in index.html sorgt das
    // dafuer, dass zwei dieser (schmaleren) Liniendiagramme nebeneinander passen, statt wie bisher
    // jedes einzeln volle Breite einzunehmen - siehe .dashboardChartHalf dort. Andere
    // Dashboard-Widgets (Energiefluss, Wetter-Streifen, Einsatzplan-Karte) bleiben bewusst
    // vollbreit, bekommen die Klasse also nicht.
    wrapper.className = 'dashboardChart dashboardChartHalf';
    const titleEl = document.createElement('div');
    titleEl.className = 'dashboardChartTitle';
    titleEl.textContent = title + (subtitle ? ` (${subtitle})` : '');
    appendChartDeactivatedBadge(titleEl, title);
    wrapper.appendChild(titleEl);

    // Legende (siehe chartLegendEntry): 'curves' = je Kurve ein Eintrag (Hauptkurve + optionale zweite Kurve, z.B.
    // Raumtemperatur "Heizung-Soll"/"Innenraum", Strompreis/Netzbezug); 'actualForecast' = "Ist-Wert" (durchgezogen) und
    // "Prognose" (gestrichelt) bei einer Kurve, deren Ist-Teil bis dashedFromIndex reicht (z.B. Ladestand Auto).
    const hid = ctx.hidden;
    const legendMode = (secondSeries || curveLegend) ? 'curves' : (dashedFromIndex !== null ? 'actualForecast' : null);
    const legendEntries = [];
    if (legendMode === 'curves') {
        legendEntries.push(chartLegendEntry(ctx, {id: 'primary', label: (primaryLabel || subtitle || title) + legendSuffix, color: 'var(--color-accent)', style: 'both'}));
        if (secondSeries) legendEntries.push(chartLegendEntry(ctx, {id: 'second', label: secondSeries.label, color: secondSeries.color || 'var(--color-text-secondary)', style: 'both'}));
    } else if (legendMode === 'actualForecast') {
        legendEntries.push(chartLegendEntry(ctx, {id: 'actual', label: 'Ist-Wert', color: 'var(--color-text-secondary)', style: 'solid'}));
        legendEntries.push(chartLegendEntry(ctx, {id: 'forecast', label: 'Prognose', color: 'var(--color-text-secondary)', style: 'dashed'}));
    }
    // Aktions-Indikator-Legende - eigener Eintrag nur, wenn der Aufrufer ueberhaupt Aktionsstunden mitgibt. "Aktion
    // (deaktiviert)" nur, wenn tatsaechlich eine deaktivierte Stunde vorkommt (Aktionstyp per Toggle aus - der Optimierer
    // plant trotzdem weiter damit, das Geraet wird aber nie wirklich angesteuert).
    if (actionHours) {
        legendEntries.push(chartLegendEntry(ctx, {id: 'action', label: 'Aktion', color: 'var(--color-accent)', style: 'square', opacity: ACTION_BAND_OPACITY}));
        if (actionHours.includes('deactivated')) legendEntries.push(chartLegendEntry(ctx, {id: 'action:deactivated', label: 'Aktion (deaktiviert)', color: 'var(--color-border)', style: 'square', opacity: ACTION_BAND_OPACITY}));
    }
    // Legende zur farbigen Anwesenheits-Leiste im Chart (die Ueberschrift + Erklaerung "Anwesenheitsprognose" sitzt unter
    // dem Chart, siehe buildPresenceForecastHeading am Aufrufort) - reine Beschriftung, nicht ausblendbar.
    if (presenceForecast) {
        const presenceLegend = [['var(--color-accent)', 'eingesteckt'], ['var(--color-text-secondary)', 'steht'], ['var(--color-error)', 'fährt']];
        if (presenceForecast.hasAtHome) presenceLegend.push([PRESENCE_STATE_COLORS['zu Hause'], 'zu Hause']);
        for (const [color, label] of presenceLegend) {
            legendEntries.push(chartLegendEntry(ctx, {label, color, style: 'square'}));
        }
    }
    if (legendEntries.length > 0) {
        const legend = document.createElement('div');
        legend.className = 'dashboardChartLegend';
        legendEntries.forEach(entry => legend.appendChild(entry));
        wrapper.appendChild(legend);
    }
    const hidePrimarySeg = i => (legendMode === 'curves' ? hid.has('primary')
        : legendMode === 'actualForecast' ? (i >= dashedFromIndex ? hid.has('forecast') : hid.has('actual'))
        : false);
    const hideSecond = !!secondSeries && hid.has('second');

    if (!values || values.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'shyftActionsEmpty';
        empty.textContent = 'Keine Daten verfügbar.';
        wrapper.appendChild(empty);
        return wrapper;
    }

    let scaledValues = values.map(v => v * valueScale);
    if (round) scaledValues = scaledValues.map(Math.round);
    // overlayForecast (gestrichelte Prognose ueber den Ist-Stunden, z.B. Ladestand Auto, Heizung-Soll): ihre Werte zaehlen
    // fuer den Wertebereich mit, damit sie nicht ueber den Rand laufen.
    const overlayValues = overlayForecast
        ? overlayForecast.map(v => (v === null || v === undefined ? null : (round ? Math.round(v * valueScale) : v * valueScale)))
        : null;
    const overlayDefined = overlayValues ? overlayValues.filter(v => v !== null) : [];
    // primaryFine: reale Werte der Hauptkurve fortlaufend (siehe parseFinePoints) - ersetzt deren Ist-Teil (Index < dashedFromIndex)
    const fineP = dashedFromIndex !== null ? parseFinePoints(primaryFine).map(([t, v]) => [t, round ? Math.round(v * valueScale) : v * valueScale]) : [];
    const rawMin = Math.min(...scaledValues, ...overlayDefined, ...fineP.map(p => p[1]));
    const rawMax = Math.max(...scaledValues, ...overlayDefined, ...fineP.map(p => p[1]));
    const valueRange = (rawMax - rawMin) || 1;
    let yMin = rawMin - valueRange * 0.1;
    let yMax = rawMax + valueRange * 0.1;
    if (minY !== null) yMin = Math.max(yMin, minY);
    // minSpan: Mindestspanne der Achse (in Anzeigeeinheiten, z.B. Cent) - bei (fast) konstanten Werten wuerde die Achse sonst
    // auf ein winziges Fenster (z.B. 36,9 bis 37,1) aufgeblasen, in dem jedes Rauschen wie ein Sprung aussieht.
    if (minSpan !== null && (yMax - yMin) < minSpan) {
        const center = (yMax + yMin) / 2;
        yMin = center - minSpan / 2;
        yMax = center + minSpan / 2;
        if (minY !== null) yMin = Math.max(yMin, minY);
    }
    if (fixedMin !== null) yMin = fixedMin;
    if (fixedMax !== null) yMax = fixedMax;
    if (bandPrimary) {
        // Versatz (siehe CHART_BAND_FRACTION): den Wertebereich auf den Bruchteil der Hoehe stauchen und nach unten/oben schieben.
        const totalRange = ((yMax - yMin) || 1) / CHART_BAND_FRACTION;
        if (bandPrimary === 'upper') yMin = yMax - totalRange; else yMax = yMin + totalRange;
    }
    // Zoom/Verschieben: Skala des ganzen Zeitraums statt des sichtbaren Fensters (siehe applyFullRangeScale)
    if (ctx.fixedScale) { yMin = ctx.fixedScale.yMin; yMax = ctx.fixedScale.yMax; }
    ctx.scale = {yMin, yMax};
    const yRange = (yMax - yMin) || 1;
    const lastIndex = scaledValues.length - 1 || 1;
    const stepMs = chartStepMs(labels);  // Abstand der Labels (Stunden- oder Viertelstunden-Raster, z.B. Strompreis-Chart)

    // Zweite Kurve mit EIGENER rechter Skala (Nutzer-Vorgabe, siehe secondSeries oben) - unabhaengig
    // von der Hauptreihe skaliert (eigenes Min/Max +10% Puffer, gleiches Muster wie yMin/yMax),
    // damit beide Kurven trotz ggf. sehr unterschiedlicher Wertebereiche gut lesbar bleiben.
    // Zwei Modi: entweder ein einfacher, einheitlich gefaerbter durchgezogener Verlauf (secondSeries.
    // values, z.B. eine reine Simulationskurve), oder - Nutzer-Vorgabe fuer "Innenraum" - Ist (echte
    // Sensorhistorie, durchgezogen) + Prognose (Rest, gestrichelt) aus secondSeries.actual/.forecast
    // (mutuell exklusiv je Index wie beim Hauptchart), optional mit slopeColors (grau/rot/gruen nach
    // Wertrichtung) statt einer festen Farbe.
    let points2 = null, merged2 = null, yMin2 = 0, yMax2 = 1, yRange2 = 1, dataMin2 = null, secondLineMarkup = '';
    if (secondSeries) {
        merged2 = secondSeries.actual ? labels.map((_, i) => (secondSeries.actual[i] ?? secondSeries.forecast[i])) : secondSeries.values;
        const defined2 = merged2.filter(v => v !== null && v !== undefined);
        if (secondSeries.fine) defined2.push(...secondSeries.fine.map(p => p[1]));
        if (secondSeries.actual && secondSeries.forecast) defined2.push(...secondSeries.forecast.filter(v => v !== null && v !== undefined));
        if (secondSeries.actualFine) defined2.push(...parseFinePoints(secondSeries.actualFine).map(p => p[1]));
        // signed (z.B. Strombezug/Einspeisung): positive UND negative Werte - die Skala schliesst 0 immer ein und geht bei Einspeisung darunter.
        dataMin2 = Math.min(...defined2);
        const rawMin2 = secondSeries.zeroBased ? 0 : (secondSeries.signed ? Math.min(0, ...defined2) : Math.min(...defined2));
        let rawMax2 = secondSeries.signed ? Math.max(0, ...defined2) : Math.max(...defined2);
        // minSpan: Mindestspanne der Achse in Einheiten des Werts (z.B. 1 kW) - sonst zieht winziges Rauschen (z.B. -0,002 kW
        // aus dem Optimierer) auf die volle Diagrammhoehe und die Achse zeigt nur "-0.0".
        if (secondSeries.minSpan && (rawMax2 - rawMin2) < secondSeries.minSpan) rawMax2 = rawMin2 + secondSeries.minSpan;
        const valueRange2 = (rawMax2 - rawMin2) || 1;
        // absolutePadding (z.B. 0.2 °C beim Innenraum): fester Abstand in Einheiten des Werts statt
        // 10 % der Spanne - bei einer kleinen Spanne (Innentemperatur schwankt nur um Zehntel Grad)
        // verlaeuft die Kurve dadurch deutlich flacher, statt die volle Diagrammhoehe auszufuellen.
        const pad2 = secondSeries.absolutePadding ?? valueRange2 * 0.1;
        yMin2 = secondSeries.zeroBased ? 0 : (secondSeries.signed ? (rawMin2 < 0 ? rawMin2 - pad2 : 0) : rawMin2 - pad2);
        yMax2 = rawMax2 + pad2;
        if (secondSeries.signed && yMin2 < 0 && yMax2 < -yMin2 * 0.3 / 0.7) {
            // Bei viel Einspeisung und kaum Bezug bliebe fuer die linke Skala (Preis) oberhalb der Nulllinie fast
            // nichts uebrig - mindestens 30 % der Hoehe dafuer reservieren.
            yMax2 = -yMin2 * 0.3 / 0.7;
        }
        if (secondSeries.band) {
            const totalRange2 = (yMax2 - yMin2) / CHART_BAND_FRACTION_SECOND;
            if (secondSeries.band === 'upper') yMin2 = yMax2 - totalRange2; else yMax2 = yMin2 + totalRange2;
        }
        if (secondSeries.integerTicks && Math.floor(yMax2) - Math.ceil(yMin2) < 1) {
            // integerTicks (z.B. Innenraum in vollen Grad): liegen weniger als zwei ganze Zahlen im Bereich, wird der
            // Bereich auf die naechsten ganzen Zahlen erweitert, damit mindestens zwei Beschriftungen entstehen.
            yMin2 = Math.floor(yMin2);
            yMax2 = Math.ceil(yMax2);
            if (yMax2 === yMin2) yMax2 = yMin2 + 1;
        }
        if (ctx.fixedScale && ctx.fixedScale.yMin2 !== undefined) { yMin2 = ctx.fixedScale.yMin2; yMax2 = ctx.fixedScale.yMax2; }
        ctx.scale.yMin2 = yMin2;
        ctx.scale.yMax2 = yMax2;
        yRange2 = yMax2 - yMin2;
        points2 = merged2.map((v, i) => (v === null || v === undefined ? null : [
            paddingLeft + (i / lastIndex) * plotWidth,
            paddingTop + plotHeight - ((v - yMin2) / yRange2) * plotHeight,
        ]));
        const color2 = secondSeries.color || 'var(--color-text-secondary)';
        if (secondSeries.fine && secondSeries.fine.length >= 2) {
            // Ist in feiner Aufloesung (z.B. 5 Minuten, Punkte [ms, Wert]) durchgezogen, danach ab dem
            // letzten Ist-Punkt gestrichelt mit der stuendlichen Prognose der kommenden Stunden.
            const firstMs2 = new Date(labels[0]).getTime();
            const xMs = ms => paddingLeft + ((ms - firstMs2) / stepMs / lastIndex) * plotWidth;
            const yVal2 = v => paddingTop + plotHeight - ((v - yMin2) / yRange2) * plotHeight;
            const binMs = secondSeries.binMs || 300000;
            const parts = [];
            let run = [];
            const flush = () => { if (run.length >= 2) parts.push(`<path d="${run.join(' ')}" fill="none" stroke="${color2}" stroke-width="2" />`); run = []; };
            let prevMs = null;
            for (const [ms, v] of secondSeries.fine) {
                if (prevMs !== null && ms - prevMs > binMs * 2) flush();
                run.push(`${run.length ? 'L' : 'M'}${xMs(ms + binMs / 2).toFixed(1)},${yVal2(v).toFixed(1)}`);
                prevMs = ms;
            }
            flush();
            const last = secondSeries.fine[secondSeries.fine.length - 1];
            const dash = [`M${xMs(last[0] + binMs / 2).toFixed(1)},${yVal2(last[1]).toFixed(1)}`];
            for (let i = 0; i < labels.length; i++) {
                if (new Date(labels[i]).getTime() <= last[0]) continue;
                const fv = secondSeries.forecast[i];
                if (fv === null || fv === undefined) break;
                dash.push(`L${xMs(new Date(labels[i]).getTime()).toFixed(1)},${yVal2(fv).toFixed(1)}`);
            }
            if (dash.length >= 2) parts.push(`<path d="${dash.join(' ')}" fill="none" stroke="${color2}" stroke-width="2" stroke-dasharray="5,4" />`);
            secondLineMarkup = parts.join('');
        } else if (secondSeries.actual) {
            // Ist (durchgezogen) und Prognose (gestrichelt) sind zwei voneinander unabhaengige Linien -
            // die Prognose laeuft auch ueber bereits vergangene Stunden (Werte aus dem jeweils letzten
            // Optimierungslauf vor der Stunde, siehe Backend) und wird nicht vom Ist verdraengt.
            const parts = [];
            const pt = (series, i) => {
                const v = series ? series[i] : null;
                if (v === null || v === undefined) return null;
                return [paddingLeft + (i / lastIndex) * plotWidth, paddingTop + plotHeight - ((v - yMin2) / yRange2) * plotHeight, v];
            };
            const fine2 = parseFinePoints(secondSeries.actualFine);
            const useFine2 = fine2.length >= 2;
            if (useFine2) {
                // reale Werte fortlaufend (5-Minuten-Schritte) statt je Stunde; Farbe nach Richtung ueber eine Stunde
                const firstMs2 = new Date(labels[0]).getTime();
                parts.push(fineSeriesMarkup(fine2, {
                    xOfMs: ms => paddingLeft + ((ms - firstMs2) / stepMs / lastIndex) * plotWidth,
                    yOf: v => paddingTop + plotHeight - ((v - yMin2) / yRange2) * plotHeight,
                    colorFor: (vPrev, v) => {
                        if (!secondSeries.slopeColors) return color2;
                        const delta = v - vPrev;
                        return delta > 0 ? secondSeries.slopeColors.riseColor
                            : delta <= -(secondSeries.slopeColors.bigDropThreshold ?? 1) ? secondSeries.slopeColors.dropColor
                            : secondSeries.slopeColors.flatColor;
                    },
                }));
            }
            for (const [series, dashed] of (useFine2 ? [[secondSeries.forecast, true]] : [[secondSeries.forecast, true], [secondSeries.actual, false]])) {
                for (let i = 0; i < labels.length - 1; i++) {
                    const a = pt(series, i), b = pt(series, i + 1);
                    if (!a || !b) continue;
                    let segColor = color2;
                    if (secondSeries.slopeColors) {
                        const delta = b[2] - a[2];
                        segColor = delta > 0 ? secondSeries.slopeColors.riseColor
                            : delta <= -(secondSeries.slopeColors.bigDropThreshold ?? 1) ? secondSeries.slopeColors.dropColor
                            : secondSeries.slopeColors.flatColor;
                    }
                    parts.push(`<path d="M${a[0].toFixed(1)},${a[1].toFixed(1)} L${b[0].toFixed(1)},${b[1].toFixed(1)}" fill="none" stroke="${segColor}" stroke-width="2" ${dashed ? 'stroke-dasharray="5,4"' : ''} />`);
                }
            }
            secondLineMarkup = parts.join('');
        } else {
            const linePath2 = points2.map((p, i) => (i === 0 ? 'M' : 'L') + p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
            secondLineMarkup = `<path d="${linePath2}" fill="none" stroke="${color2}" stroke-width="2" />`;
        }
    }

    // Hauptkurve (linke Skala): endet unten auf Hoehe der Nulllinie der rechten, vorzeichenbehafteten Skala
    // (z.B. Strompreis vs. Strombezug/Einspeisung) - Bezug "haengt" so nicht in der Luft, sobald es Einspeisung
    // gibt. Unterhalb der Nulllinie bleibt Platz nur fuer die Einspeisung (siehe belowZeroMarkup).
    let primaryBottom = paddingTop + plotHeight;
    if (secondSeries && secondSeries.signed && !hideSecond && yMin2 < 0 && yMax2 > 0) {
        primaryBottom = paddingTop + plotHeight - ((0 - yMin2) / yRange2) * plotHeight;
    }
    const primaryHeight = primaryBottom - paddingTop;
    const yPrimary = v => primaryBottom - ((v - yMin) / yRange) * primaryHeight;
    const points = scaledValues.map((v, i) => [
        paddingLeft + (i / lastIndex) * plotWidth,
        yPrimary(v),
    ]);

    function colorForValue(v) {
        if (!colorBands) return 'var(--color-accent)';
        if (colorBands.extremeThreshold !== undefined && v >= colorBands.extremeThreshold) return colorBands.extremeColor;
        if (v >= colorBands.highThreshold) return colorBands.highColor;
        if (v <= colorBands.lowThreshold) return colorBands.lowColor;
        return colorBands.midColor;
    }

    // slope-based coloring (e.g. Warmwasser, Ladestand): colors a segment by how much the value
    // changed over it, rather than by its absolute level - rising is always "good" (riseColor),
    // a small drop is unremarkable (flatColor), a drop at or past bigDropThreshold is called out
    // (dropColor). Naturally a per-segment property, so it works for a smooth (non-stepped) line.
    function colorForSlope(v0, v1) {
        if (!slopeBands) return 'var(--color-accent)';
        const delta = v1 - v0;
        if (delta > (slopeBands.riseThreshold ?? 0)) return slopeBands.riseColor;
        if (delta <= -(slopeBands.bigDropThreshold ?? 1)) return slopeBands.dropColor;
        return slopeBands.flatColor;
    }

    // A stepped segment's vertical "jump" connector can cross one or two colorBands thresholds
    // (e.g. 20 -> 31 crossing the 25 boundary) - splitting it into sub-segments at the exact
    // crossing point(s) keeps the connector's color matching what it's actually passing through,
    // instead of taking on a single (misleading) color for its whole length.
    function splitJumpByBands(v0, v1, y0, y1) {
        if (!colorBands || v0 === v1) return [{y0, y1, color: colorForValue(v1)}];
        const candidateThresholds = [colorBands.lowThreshold, colorBands.highThreshold];
        if (colorBands.extremeThreshold !== undefined) candidateThresholds.push(colorBands.extremeThreshold);
        const thresholds = candidateThresholds
            .filter(t => t > Math.min(v0, v1) && t < Math.max(v0, v1))
            .sort((a, b) => (v0 < v1 ? a - b : b - a));
        const stops = [{v: v0, y: y0}, ...thresholds.map(t => ({v: t, y: y0 + (t - v0) / (v1 - v0) * (y1 - y0)})), {v: v1, y: y1}];
        const segments = [];
        for (let k = 0; k < stops.length - 1; k++) {
            segments.push({y0: stops[k].y, y1: stops[k + 1].y, color: colorForValue((stops[k].v + stops[k + 1].v) / 2)});
        }
        return segments;
    }

    const baseline = paddingTop + plotHeight;
    let lineMarkup, areaMarkup;
    // Gestrichelte Teile bestehen aus vielen kurzen Einzelpfaden (Viertelstunde auf dem Handy nur 1-2 px), jeder Pfad beginnt
    // das Muster sonst von vorn und wirkt durchgezogen. Deshalb das Muster per dashoffset ueber die Pfade fortlaufen lassen.
    let dashRun = 0;
    const dashAttrFor = (i, length) => {
        if (dashedFromIndex === null || i < dashedFromIndex) return '';
        const attr = `stroke-dasharray="5,4" stroke-dashoffset="${(dashRun % 9).toFixed(1)}"`;
        dashRun += length;
        return attr;
    };
    if (stepped) {
        // one path per segment so each can be colored by its own (held-flat) value; the vertical
        // "jump" connecting two segments is split at any colorBands threshold it crosses (see
        // splitJumpByBands), or otherwise takes the color of the value it's leaving
        const lineParts = [], areaParts = [];
        for (let i = 0; i < points.length - 1; i++) {
            if (hidePrimarySeg(i)) continue;
            if (fineP.length >= 2 && i < dashedFromIndex) continue;  // Ist-Teil kommt aus den feinen Punkten (fineMarkup)
            const color = colorBands ? colorForValue(scaledValues[i]) : colorForSlope(scaledValues[i], scaledValues[i + 1]);
            // Nutzer-Vorgabe (Strompreis): ab dashedFromIndex (jenseits des bekannten Awattar-Fensters)
            // gestrichelt statt durchgezogen - reine Prognose statt bekanntem/veroeffentlichtem Preis.
            const [x0, y0] = points[i];
            const [x1] = points[i + 1];
            lineParts.push(`<path d="M${x0.toFixed(1)},${y0.toFixed(1)} L${x1.toFixed(1)},${y0.toFixed(1)}" fill="none" stroke="${color}" stroke-width="2" ${dashAttrFor(i, x1 - x0)} />`);
            areaParts.push(`<path d="M${x0.toFixed(1)},${primaryBottom.toFixed(1)} L${x0.toFixed(1)},${y0.toFixed(1)} L${x1.toFixed(1)},${y0.toFixed(1)} L${x1.toFixed(1)},${primaryBottom.toFixed(1)} Z" fill="${color}" opacity="0.15" stroke="none" />`);
            const [, yNext] = points[i + 1];
            if (colorBands) {
                for (const seg of splitJumpByBands(scaledValues[i], scaledValues[i + 1], y0, yNext)) {
                    lineParts.push(`<path d="M${x1.toFixed(1)},${seg.y0.toFixed(1)} L${x1.toFixed(1)},${seg.y1.toFixed(1)}" fill="none" stroke="${seg.color}" stroke-width="2" ${dashAttrFor(i, Math.abs(seg.y1 - seg.y0))} />`);
                }
            } else {
                lineParts.push(`<path d="M${x1.toFixed(1)},${y0.toFixed(1)} L${x1.toFixed(1)},${yNext.toFixed(1)}" fill="none" stroke="${color}" stroke-width="2" ${dashAttrFor(i, Math.abs(yNext - y0))} />`);
            }
        }
        lineMarkup = lineParts.join('');
        areaMarkup = areaParts.join('');
    } else if (slopeBands) {
        // one straight sub-path per segment, colored by that segment's own rise/fall
        const lineParts = [], areaParts = [];
        for (let i = 0; i < points.length - 1; i++) {
            if (hidePrimarySeg(i)) continue;
            if (fineP.length >= 2 && i < dashedFromIndex) continue;  // Ist-Teil kommt aus den feinen Punkten (fineMarkup)
            const color = colorForSlope(scaledValues[i], scaledValues[i + 1]);
            const [x0, y0] = points[i];
            const [x1, y1] = points[i + 1];
            lineParts.push(`<path d="M${x0.toFixed(1)},${y0.toFixed(1)} L${x1.toFixed(1)},${y1.toFixed(1)}" fill="none" stroke="${color}" stroke-width="2" ${dashAttrFor(i, Math.hypot(x1 - x0, y1 - y0))} />`);
            areaParts.push(`<path d="M${x0.toFixed(1)},${primaryBottom.toFixed(1)} L${x0.toFixed(1)},${y0.toFixed(1)} L${x1.toFixed(1)},${y1.toFixed(1)} L${x1.toFixed(1)},${primaryBottom.toFixed(1)} Z" fill="${color}" opacity="0.15" stroke="none" />`);
        }
        lineMarkup = lineParts.join('');
        areaMarkup = areaParts.join('');
    } else {
        const color = colorForValue(scaledValues[0]);
        const linePath = points.map((p, i) => (i === 0 ? 'M' : 'L') + p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ');
        const areaPath = `${linePath} L${points[points.length - 1][0].toFixed(1)},${primaryBottom.toFixed(1)} L${points[0][0].toFixed(1)},${primaryBottom.toFixed(1)} Z`;
        areaMarkup = hidePrimarySeg(0) ? '' : `<path d="${areaPath}" fill="${color}" opacity="0.15" stroke="none" />`;
        lineMarkup = hidePrimarySeg(0) ? '' : `<path d="${linePath}" fill="none" stroke="${color}" stroke-width="2" />`;
    }

    if (fineP.length >= 2 && (stepped || slopeBands)) {
        const firstMs = new Date(labels[0]).getTime();
        const hideFine = (legendMode === 'curves' && hid.has('primary')) || (legendMode === 'actualForecast' && hid.has('actual'));
        if (!hideFine) {
            const fineAreaParts = [];
            lineMarkup += fineSeriesMarkup(fineP, {
                xOfMs: ms => paddingLeft + ((ms - firstMs) / stepMs / lastIndex) * plotWidth,
                yOf: yPrimary,
                stepped,
                colorFor: (vPrev, v) => (stepped ? 'var(--color-accent)' : colorForSlope(vPrev, v)),
                areaParts: fineAreaParts,
                baseline: primaryBottom,
                areaEndX: paddingLeft + (dashedFromIndex / lastIndex) * plotWidth,
            });
            areaMarkup += fineAreaParts.join('');
        }
    }

    // overlayForecast (Ladestand Auto): die Prognose-Linie (gestrichelt) laeuft zusaetzlich ueber die
    // Stunden, fuer die es schon einen Ist-Wert gibt (die Hauptlinie zeigt dort das Ist) - Werte aus
    // dem jeweils letzten Optimierungslauf vor der Stunde. Ab dashedFromIndex uebernimmt die Hauptlinie.
    let overlayMarkup = '';
    if (overlayForecast && dashedFromIndex !== null && !(legendMode === 'actualForecast' && hid.has('forecast')) && !(legendMode === 'curves' && hid.has('primary'))) {
        const parts = [];
        const ov = overlayValues;
        const xOf = i => paddingLeft + (i / lastIndex) * plotWidth;
        const yOf = yPrimary;
        for (let i = 0; i < Math.min(dashedFromIndex, ov.length, points.length - 1); i++) {
            if (ov[i] === null) continue;
            const next = i + 1 < ov.length ? ov[i + 1] : null;
            if (stepped) {
                // Treppenkurve (Heizung-Soll): waagerecht ueber die Stunde, senkrecht zum naechsten Wert
                parts.push(`<path d="M${xOf(i).toFixed(1)},${yOf(ov[i]).toFixed(1)} L${xOf(i + 1).toFixed(1)},${yOf(ov[i]).toFixed(1)}" fill="none" stroke="var(--color-accent)" stroke-width="2" stroke-dasharray="5,4" />`);
                if (next !== null && i + 1 < dashedFromIndex) {
                    parts.push(`<path d="M${xOf(i + 1).toFixed(1)},${yOf(ov[i]).toFixed(1)} L${xOf(i + 1).toFixed(1)},${yOf(next).toFixed(1)}" fill="none" stroke="var(--color-accent)" stroke-width="2" stroke-dasharray="5,4" />`);
                }
            } else if (next !== null) {
                parts.push(`<path d="M${xOf(i).toFixed(1)},${yOf(ov[i]).toFixed(1)} L${xOf(i + 1).toFixed(1)},${yOf(next).toFixed(1)}" fill="none" stroke="${colorForSlope(ov[i], next)}" stroke-width="2" stroke-dasharray="5,4" />`);
            }
        }
        overlayMarkup = parts.join('');
    }

    const tickCount = chartXTickCount(labels.length);
    const tickIndices = [...new Set(Array.from({length: tickCount}, (_, i) => Math.round(i * lastIndex / (tickCount - 1 || 1))))];
    const xLabels = tickIndices.map(i => {
        const x = (paddingLeft + (i / lastIndex) * plotWidth).toFixed(1);
        const tickDate = new Date(labels[i]);
        // Viertelstunden-Raster (Strompreis-Chart): Ticks mit Minuten (14:15 bzw. 14:00), stuendliche Charts wie bisher (nur die Stunde)
        const text = tickDate.toLocaleString('de-DE', chartStepMs(labels) < 3600000 ? {weekday: 'short', hour: '2-digit', minute: '2-digit'} : {weekday: 'short', hour: '2-digit'}).replace('.', '');
        return `<text x="${x}" y="${height - 6}" fill="var(--color-text-secondary)" text-anchor="${i === lastIndex ? 'end' : 'middle'}">${text}</text>`;
    }).join('');

    // Mit zweiter Kurve gehoeren die linke Achse zur Hauptkurve (Farbe der Hauptkurve) und die rechte zur zweiten Kurve (deren Farbe).
    // axisMax: hoechster beschrifteter Wert der linken Achse (z.B. Raumtemperatur: die Hauptkurve belegt nur die untere Haelfte des Charts).
    const leftAxisColor = secondSeries ? 'var(--color-accent)' : 'var(--color-text-secondary)';
    const yTicks = computeNiceTicks(yMin, yMax).filter(v => axisMax === null || v <= axisMax);
    const yLabels = yTicks.map(v => {
        const y = yPrimary(v).toFixed(1);
        return `<text x="${paddingLeft - 8}" y="${(parseFloat(y) + 3).toFixed(1)}" fill="${leftAxisColor}" text-anchor="end">${round ? Math.round(v) : v.toFixed(1)}</text>`;
    }).join('');

    // Rechte Achsenbeschriftung fuer secondSeries - eigene Skala, also eigene Ticks (gleiches Muster
    // wie yLabels links), am rechten Rand nach aussen ausgerichtet.
    let yLabels2 = '';
    let zeroLine2Markup = '';
    let axisUnitMarkup = chartAxisUnitMarkup(unit, paddingLeft - 6, 'end', paddingTop, leftAxisColor);
    if (secondSeries) {
        const color2 = secondSeries.color || 'var(--color-text-secondary)';
        if (secondSeries.signed && yMin2 < 0) {
            // Nulllinie der rechten Skala (Bezug darueber, Einspeisung darunter)
            const zy2 = (paddingTop + plotHeight - ((0 - yMin2) / yRange2) * plotHeight).toFixed(1);
            // Nulllinie als durchgezogene graue x-Achse; darunter (Einspeisung) weisser Hintergrund
            zeroLine2Markup = `<rect x="${paddingLeft + 1}" y="${zy2}" width="${(plotWidth - 1).toFixed(1)}" height="${(baseline - parseFloat(zy2)).toFixed(1)}" fill="var(--color-bg)" />`
                + `<line x1="${paddingLeft}" y1="${zy2}" x2="${width - paddingRight}" y2="${zy2}" stroke="var(--color-border)" />`;
        }
        // Beschriftet werden nur "gerade" Werte (5, 10, 15 ...), nicht die Raender des Wertebereichs.
        let yTicks2 = computeEvenTicks(yMin2, yMax2);
        if (secondSeries.integerTicks) {
            // Nur gerade ganze Zahlen (z.B. Innenraum 16, 18, 20), beginnend beim niedrigsten dargestellten Wert (abgerundet) - darunter
            // belegt die Hauptkurve den Chart, die Achse soll dort nichts beschriften.
            const lowTick = Math.floor((dataMin2 ?? yMin2) / 2 + 1e-9) * 2, highTick = Math.floor(yMax2 + 1e-9);
            const tickStep = 2 * Math.max(1, Math.ceil((highTick - lowTick) / 2 / 4));
            yTicks2 = [];
            for (let v = lowTick; v <= highTick + 1e-9; v += tickStep) {
                if (v >= yMin2 - 1e-9) yTicks2.push(v);
            }
            if (yTicks2.length < 2) {
                // Zu kleiner Bereich fuer zwei gerade Werte: alle ganzen Zahlen im Bereich
                yTicks2 = [];
                for (let v = Math.ceil(Math.max(yMin2, dataMin2 ?? yMin2) - 1e-9); v <= highTick + 1e-9; v += 1) yTicks2.push(v);
            }
        }
        const decimals2 = secondSeries.integerTicks ? 0 : (secondSeries.decimals ?? 1);
        yLabels2 = yTicks2.map(v => {
            const y = (paddingTop + plotHeight - ((v - yMin2) / yRange2) * plotHeight).toFixed(1);
            return `<text x="${(width - paddingRight + 6).toFixed(1)}" y="${(parseFloat(y) + 3).toFixed(1)}" fill="${color2}" text-anchor="start">${Number.isInteger(v) ? v.toFixed(0) : v.toFixed(decimals2)}</text>`;
        }).join('');
        axisUnitMarkup += chartAxisUnitMarkup(secondSeries.unit !== undefined ? secondSeries.unit : unit, width - paddingRight + 6, 'start', paddingTop, color2);
    }

    // vertical marker wherever the local calendar date changes between two consecutive hourly
    // points - shown on every chart so a day boundary is easy to spot regardless of which
    // variable is plotted
    let dayBoundaryMarkup = '';
    for (let i = 1; i < labels.length; i++) {
        const prevDate = new Date(labels[i - 1]);
        const curDate = new Date(labels[i]);
        if (curDate.getDate() !== prevDate.getDate()) {
            const x = (paddingLeft + (i / lastIndex) * plotWidth).toFixed(1);
            const dateText = curDate.toLocaleDateString('de-DE', {day: '2-digit', month: '2-digit'});
            dayBoundaryMarkup += `<line x1="${x}" y1="${paddingTop}" x2="${x}" y2="${baseline.toFixed(1)}" stroke="var(--color-text-secondary)" stroke-width="1.5" stroke-dasharray="4,3" />`;
            dayBoundaryMarkup += `<text x="${x}" y="${paddingTop - 4}" fill="var(--color-text)" font-weight="700" text-anchor="middle">${dateText}</text>`;
        }
    }

    // "Jetzt"-Markierung (Nutzer-Vorgabe: wie bei den Prognose-vs-Ist-Charts, siehe nowMarkup in
    // buildForecastActualChart) - fuer Charts auf einer ab 0 Uhr durchgehenden Stundenachse (z.B.
    // Strompreis). Nur gezeichnet, wenn "jetzt" ueberhaupt im angezeigten Zeitraum liegt; auf die
    // naechstgelegene Stunde gerundet statt exakt interpoliert, wie bei den uebrigen Chart-Markern.
    let nowMarkup = '';
    const nowMs = Date.now();
    const firstLabelMs = new Date(labels[0]).getTime();
    const nowIndex = Math.round((nowMs - firstLabelMs) / stepMs);
    if (nowIndex >= 0 && nowIndex <= lastIndex) {
        // Dauerhaft sichtbarer Punkt mit Ring auf der Kurve (siehe nowDotSvg) - kein senkrechter Strich mehr.
        // Hauptkurve mit feinen Ist-Punkten (z.B. Heizung-Soll als Treppe): der Punkt sitzt auf dem LETZTEN Ist-Punkt (aktueller Wert, bei
        // einem Sprung also oben), nicht auf dem Stundenwert - der steht sonst am Anfang des Sprungs auf dem alten Wert. Nur, wenn dieser
        // Punkt auch aktuell ist (sonst Stundenwert wie bisher).
        let primaryNowPoint = points[nowIndex];
        if (fineP.length >= 2) {
            const [lastFineMs, lastFineValue] = fineP[fineP.length - 1];
            const fineX = paddingLeft + ((lastFineMs + 150000 - firstLabelMs) / stepMs / lastIndex) * plotWidth;
            if (Math.abs(nowMs - lastFineMs) <= 5400000 && fineX >= paddingLeft && fineX <= width - paddingRight) {
                primaryNowPoint = [fineX, yPrimary(lastFineValue)];
            }
        }
        for (const p of [hidePrimarySeg(nowIndex) ? null : primaryNowPoint, hideSecond ? null : (points2 && points2[nowIndex])]) {
            if (p) nowMarkup += nowDotSvg(p[0], p[1]);
        }
    }

    // Anwesenheitsprognose overlay: one cell per point in THIS chart's own x-scale (not the
    // forecast's own 48-point grid) - looked up by exact ISO-hour label match - so it stays
    // pixel-aligned with the SOC line above it instead of drawing a second, slightly-offset axis.
    // Cells with no matching forecast hour (out of the 48h window) are simply left blank. Each
    // cell shows the single MOST LIKELY of the three Zustände (eingesteckt/steht/fährt) in its
    // own color, opacity = that state's own probability - a proportional 3-way stacked bar would
    // be unreadable at this strip height (10px).
    let presenceMarkup = '';
    if (presenceForecast) {
        const barY = baseline + 6;
        const cellWidth = plotWidth / (points.length - 1 || 1);
        for (let i = 0; i < points.length; i++) {
            const best = mostLikelyPresenceState(presenceForecast.byLabel[labels[i]]);
            if (best === null) continue;
            const opacity = (0.1 + Math.max(0, Math.min(1, best.p)) * 0.8).toFixed(2);
            const x = (points[i][0] - cellWidth / 2).toFixed(1);
            presenceMarkup += `<rect x="${x}" y="${barY.toFixed(1)}" width="${cellWidth.toFixed(1)}" height="10" fill="${PRESENCE_STATE_COLORS[best.label]}" opacity="${opacity}" />`;
        }
    }

    // Aktions-Indikator (siehe ACTION_BAND_OPACITY/buildForecastActualChart) - hier fuer Charts, die
    // bei buildLineChart bleiben (z.B. Ladestand Auto wegen der Anwesenheitsprognose-Leiste darunter).
    let actionBandsMarkup = '';
    if (actionHours) {
        for (let i = 0; i < labels.length; i++) {
            const category = actionHours[i];
            if (!category) continue;
            if (hid.has(category === 'deactivated' ? 'action:deactivated' : 'action')) continue;
            const xStart = paddingLeft + (i / lastIndex) * plotWidth;
            const xEnd = i < lastIndex ? paddingLeft + ((i + 1) / lastIndex) * plotWidth : (width - paddingRight);
            const color = category === 'deactivated' ? 'var(--color-border)' : 'var(--color-accent)';
            actionBandsMarkup += `<rect x="${xStart.toFixed(1)}" y="${paddingTop}" width="${(xEnd - xStart).toFixed(1)}" height="${plotHeight.toFixed(1)}" fill="${color}" opacity="${ACTION_BAND_OPACITY}" />`;
        }
    }

    const chartContainer = document.createElement('div');
    chartContainer.className = 'dashboardChartContainer' + (blurredLabel ? ' dashboardChartContainer--blurred' : '');
    chartContainer.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" class="dashboardChartSvg">
            <line x1="${paddingLeft}" y1="${paddingTop}" x2="${paddingLeft}" y2="${baseline.toFixed(1)}" stroke="var(--color-border)" />
            <line x1="${paddingLeft}" y1="${baseline.toFixed(1)}" x2="${width - paddingRight}" y2="${baseline.toFixed(1)}" stroke="var(--color-border)" />
            ${actionBandsMarkup}
            ${areaMarkup}
            ${lineMarkup}
            ${overlayMarkup}
            ${hideSecond ? '' : zeroLine2Markup}
            ${hideSecond ? '' : secondLineMarkup}
            ${presenceMarkup}
            ${nowMarkup}
            ${dayBoundaryMarkup}
            ${yLabels}
            ${hideSecond ? '' : yLabels2}
            ${axisUnitMarkup}
            ${xLabels}
            <circle class="dashboardChartMarker" r="4.5" cx="0" cy="0" visibility="hidden" />
            ${secondSeries && !hideSecond ? '<circle class="dashboardChartMarker dashboardChartMarkerSecond" r="4.5" cx="0" cy="0" visibility="hidden" />' : ''}
        </svg>`;
    wrapper.appendChild(chartContainer);

    if (blurredLabel) {
        const overlay = document.createElement('div');
        overlay.className = 'dashboardChartBlurOverlay';
        overlay.textContent = blurredLabel;
        chartContainer.appendChild(overlay);
    }

    const tooltip = document.createElement('div');
    tooltip.className = 'dashboardChartTooltip';
    tooltip.hidden = true;
    chartContainer.appendChild(tooltip);

    const svgEl = chartContainer.querySelector('svg');
    const marker = chartContainer.querySelector('.dashboardChartMarker');
    const marker2 = secondSeries ? chartContainer.querySelector('.dashboardChartMarkerSecond') : null;

    // Sichtbarer Punkt auf der Linie an der gerade ausgewaehlten Stunde - vor allem fuers Touch-
    // Swipen auf dem Handy gedacht (siehe Nutzer-Feedback): der Finger verdeckt die beruehrte
    // Stelle selbst, ohne einen Marker war dort nicht erkennbar, welche Stunde man gerade trifft.
    // Zeigt bei secondSeries beide Werte im selben Tooltip an (Nutzer-Vorgabe), statt zwei getrennte
    // Tooltips zu ueberlagern.
    function showTooltip(clientX) {
        const rect = svgEl.getBoundingClientRect();
        if (rect.width === 0) return;
        const scale = rect.width / width;
        const svgX = (clientX - rect.left) / scale;
        const idx = Math.max(0, Math.min(lastIndex, Math.round((svgX - paddingLeft) / plotWidth * lastIndex)));
        const d = new Date(labels[idx]);
        const dateText = d.toLocaleString('de-DE', {weekday: 'short', hour: '2-digit', minute: '2-digit'}).replace('.', '');
        const primaryHiddenHere = hidePrimarySeg(idx);
        let text;
        if (secondSeries) {
            // Zeitpunkt, dann je Kurve eine Zeile - bei Kurven mit Ist- UND Prognose-Teil je eine Zeile fuer "Ist-Wert" und
            // "Prognose" (Raumtemperatur: Heizung-Soll Ist-Wert/Prognose, Innenraum Ist-Wert/Prognose). Ausgeblendete Kurven fehlen.
            const lines = [dateText];
            const fmtPrimary = v => `${v.toFixed(decimals)}${unit ? ' ' + unit : ''}`;
            const primaryName = primaryLabel || subtitle || title;
            if (!primaryHiddenHere) {
                if (overlayValues) {
                    if (dashedFromIndex !== null && idx < dashedFromIndex) {
                        lines.push(`${primaryName} Ist-Wert: ${fmtPrimary(scaledValues[idx])}`);
                        if (overlayValues[idx] !== null && overlayValues[idx] !== undefined) lines.push(`${primaryName} Prognose: ${fmtPrimary(overlayValues[idx])}`);
                    } else {
                        lines.push(`${primaryName} Prognose: ${fmtPrimary(scaledValues[idx])}`);
                    }
                } else {
                    lines.push(`${primaryName}: ${fmtPrimary(scaledValues[idx])}`);
                }
            }
            if (!hideSecond) {
                const unit2 = secondSeries.unit !== undefined ? secondSeries.unit : unit;
                const fmtSecond = v => `${v.toFixed(secondSeries.decimals ?? 1)}${unit2 ? ' ' + unit2 : ''}`;
                const present = v => v !== null && v !== undefined;
                if (secondSeries.actual && secondSeries.forecast) {
                    const a = secondSeries.actual[idx], f = secondSeries.forecast[idx];
                    if (present(a)) lines.push(`${secondSeries.label} Ist-Wert: ${fmtSecond(a)}`);
                    if (present(f)) lines.push(`${secondSeries.label} Prognose: ${fmtSecond(f)}`);
                    if (!present(a) && !present(f)) lines.push(`${secondSeries.label}: –`);
                } else {
                    const v2 = merged2[idx];
                    lines.push(present(v2) ? `${secondSeries.label}: ${fmtSecond(v2)}` : `${secondSeries.label}: –`);
                }
            }
            text = lines.join('\n');
        } else {
            text = primaryHiddenHere ? dateText : `${dateText}: ${scaledValues[idx].toFixed(decimals)}${unit ? ' ' + unit : ''}`;
        }
        tooltip.textContent = text;
        tooltip.style.left = (points[idx][0] * scale).toFixed(1) + 'px';
        tooltip.style.top = (points[idx][1] * scale).toFixed(1) + 'px';
        tooltip.hidden = false;
        clampChartTooltip(tooltip);
        marker.setAttribute('cx', points[idx][0].toFixed(1));
        marker.setAttribute('cy', points[idx][1].toFixed(1));
        marker.setAttribute('visibility', primaryHiddenHere ? 'hidden' : 'visible');
        if (marker2 && points2 && points2[idx]) {
            marker2.setAttribute('cx', points2[idx][0].toFixed(1));
            marker2.setAttribute('cy', points2[idx][1].toFixed(1));
            marker2.setAttribute('visibility', 'visible');
        } else if (marker2) {
            marker2.setAttribute('visibility', 'hidden');
        }
    }

    function hideTooltip() {
        tooltip.hidden = true;
        marker.setAttribute('visibility', 'hidden');
        if (marker2) marker2.setAttribute('visibility', 'hidden');
    }

    svgEl.addEventListener('mousemove', e => showTooltip(e.clientX));
    svgEl.addEventListener('mouseleave', hideTooltip);
    // Touch-Bedienung (Antippen, Halten + Ziehen, Wischen, Zoom) laeuft zentral ueber attachChartViewGestures.
    ctx.tooltipApi = makeChartTooltipApi({svgEl, labels, lastIndex, paddingLeft, plotWidth, width, showTooltip, hideTooltip});

    return wrapper;
}

// Vergleicht die fuer heute aufgezeichnete PV-Prognose (vergangene Stunden eingefroren, kommende
// laufend nachgetragen) mit den tatsaechlichen Messwerten (siehe
// /dashboard/pv-forecast-vs-actual) - eigene, schlankere Chart-Funktion statt buildLineChart zu
// erweitern: die war bisher nie fuer zwei Reihen auf gemeinsamer Zeitachse mit Luecken (null-Werte,
// wo eine Reihe fuer diese Stunde keine Daten hat) gebaut, und alle anderen Charts sollen davon
// unberuehrt bleiben. labels/forecast/actual sind bereits synchron (eine Stunde pro Index, ab 0 Uhr
// lokal) - siehe readPvForecastVsActual in app.py.
// Gemeinsamer Chart-Typ "Prognose vs. Ist" auf einer ab 0 Uhr (lokal) durchgehenden Stundenachse:
// Ist-Werte (durchgezogen) bis zur zuletzt bekannten Stunde, danach Prognose (gestrichelt) - beide
// Reihen duerfen sich an der "Jetzt"-Stunde ueberlappen, die Linie geht dann nahtlos ineinander ueber
// (siehe buildSeriesPath). Urspruenglich nur fuer PV (buildPvForecastActualChart, siehe dort), auf
// Nutzer-Wunsch jetzt allgemein fuer jeden Chart mit demselben Muster (aktuell zusaetzlich
// "Ladestand Heimspeicher", siehe buildBatterySocForecastActualChart) - Optik/Interaktion (Tooltip,
// Touch-Marker, Tagesgrenzen) bleiben fuer alle gleich, nur Titel/Einheit/Skalierung/Nachkommastellen
// und die PV-spezifische Ertragssumme sind parametrisiert.
function buildPvForecastActualChart(labels, forecast, actual, actualFine = null) {
    return buildForecastActualChart('PV-Leistung', 'kW', labels, forecast, actual, {decimals: 1, energySummary: true, chartKey: 'pvLeistung', actualFine});
}

// "Ladestand Heimspeicher": Ist-Werte kommen direkt aus der echten Sensorhistorie (siehe
// /dashboard/battery-soc-forecast-vs-actual), nicht aus der Optimierer-Prognose - bewusst OHNE
// eingefrorenen Prognose-Snapshot wie bei PV (Nutzer-Vorgabe: der SOC-Ladestand hat keine sich im
// Tagesverlauf aendernde Prognose wie eine Wetterprognose). Feste 0-100%-Skala statt der generischen
// "10% Padding"-Logik, da der Wertebereich von vornherein bekannt ist.
// Gemeinsames "altes Farbschema" (Nutzer-Vorgabe): grau = gleichbleibend, rot = fallend, gruen =
// steigend - fuer Ladestand Heimspeicher/Warmwasser/Ladestand Auto/Sonstiges Geraet dieselben
// Schwellen wie zuvor in den jeweiligen buildLineChart-Aufrufen (siehe Git-Historie), jetzt gebuendelt.
const TEMPERATURE_SLOPE_COLORS = {riseColor: 'var(--color-accent)', dropColor: 'var(--color-error)', flatColor: 'var(--color-text-secondary)', bigDropThreshold: 1};
// Warmwasser: gruen nur bei einem echten Anstieg (Aufheizen), nicht schon bei Sensorrauschen/Rundungsdifferenzen
// im Zehntelgradbereich - ein gleichbleibender Verlauf soll grau bleiben (Nutzer-Feedback). Aufheizen steigt
// um mehrere Grad pro Stunde, deshalb reicht ein Schwellwert deutlich unter 1 °C.
const WARMWASSER_SLOPE_COLORS = {...TEMPERATURE_SLOPE_COLORS, riseThreshold: 0.5};
const PERCENT_SLOPE_COLORS = {riseColor: 'var(--color-accent)', dropColor: 'var(--color-error)', flatColor: 'var(--color-text-secondary)', bigDropThreshold: 0.1};
const ON_OFF_SLOPE_COLORS = {riseColor: 'var(--color-accent)', dropColor: 'var(--color-error)', flatColor: 'var(--color-text-secondary)', bigDropThreshold: 50};

// Nutzer-Vorgabe: Batterie-Aktions-Hintergrund nach Kategorie eingefaerbt statt einheitlich - gruen
// NUR fuers aktive Netzladen, grau fuer "passiv" (sowohl Entladen verschieben als auch Laden
// verschieben, siehe BATTERY_ACTION_CATEGORY_BY_NAME in app.py - Nutzer-Korrektur: "Laden verschieben
// bedeutet, dass man nicht laedt").
const BATTERY_ACTION_COLORS = {
    charging: {color: 'var(--color-accent)', label: 'Aktion: Netzladen'},
    passive: {color: 'var(--color-text-secondary)', label: 'Aktion: nicht laden/entladen'},
    // Aktionstyp per Toggle aus (Nutzer-Feedback) - heller als "passive", damit eine wirklich
    // deaktivierte Stunde nicht mit einer bewusst passiven (aber aktiven Plan-)Stunde verwechselt wird.
    deactivated: {color: 'var(--color-border)', label: 'Aktion (deaktiviert)'},
};

function buildBatterySocForecastActualChart(labels, forecast, actual, actionHours, plannedHistory, actualFine = null) {
    return buildForecastActualChart('Ladestand Heimspeicher', '%', labels, forecast, actual, {
        decimals: 0, yBounds: {min: 0, max: 100}, actionHours, actionColors: BATTERY_ACTION_COLORS, plannedHistory, slopeColors: PERCENT_SLOPE_COLORS, chartKey: 'ladestandHeimspeicher', actualFine,
    });
}

function buildWarmwasserForecastActualChart(labels, forecast, actual, actionHours, actualFine = null, blurredLabel = null) {
    return buildForecastActualChart('Warmwasser', '°C', labels, forecast, actual, {decimals: 1, actionHours, slopeColors: WARMWASSER_SLOPE_COLORS, chartKey: 'warmwasser', actualFine, blurredLabel});
}

function buildLadestandAutoForecastActualChart(labels, forecast, actual, actionHours) {
    return buildForecastActualChart('Ladestand Auto', '%', labels, forecast, actual, {decimals: 0, yBounds: {min: 0, max: 100}, actionHours, slopeColors: PERCENT_SLOPE_COLORS, chartKey: 'ladestandAutoFA'});
}

// Neu (Nutzer-Vorgabe): bisher gab es fuer "Sonstiger Verbraucher" im Dashboard nur ein Icon im
// Energiefluss-Widget, keinen Zeitverlauf. 0/100 = aus/an, siehe /dashboard/sonstiges-geraet-
// forecast-vs-actual (Ist aus der echten Schalter-Historie, Prognose aus den geplanten/ausgefuehrten
// "Verbraucher an"-Aktionsfenstern statt einer output_csv-Spalte).
function buildSonstigesGeraetForecastActualChart(labels, forecast, actual, actionHours) {
    return buildForecastActualChart('Sonstiger Verbraucher', '%', labels, forecast, actual, {decimals: 0, yBounds: {min: 0, max: 100}, actionHours, slopeColors: ON_OFF_SLOPE_COLORS, chartKey: 'sonstigesGeraet'});
}

// Aussentemperatur bleibt bewusst durchgehend gruen (Nutzer-Vorgabe, kein grau/rot/gruen wie bei den
// anderen) - nur durchgezogen (Historie)/gestrichelt (Prognose) kommt dazu, siehe flatColor in
// buildForecastActualChart. labels/temperature kommen komplett aus dem input_csv/open-meteo (echte
// Vergangenheit + Prognose in EINER Spalte, siehe pv_forecast.py) - forecast/actual werden hier rein
// im Frontend anhand der aktuellen Uhrzeit aus derselben Werteliste gesplittet, kein eigener Endpunkt noetig.
function buildAussentemperaturForecastActualChart(labels, temperature) {
    const nowMs = Date.now();
    const actual = temperature.map((v, i) => (new Date(labels[i]).getTime() <= nowMs ? v : null));
    // Die gestrichelte Prognose beginnt am letzten Ist-Punkt (statt erst an der naechsten Stunde) - sonst bleibt zwischen "jetzt"
    // und der naechsten vollen Stunde eine Luecke in der Kurve. Die Temperatur ist ohnehin EINE durchgehende Reihe.
    let lastActualIndex = -1;
    actual.forEach((v, i) => { if (v !== null) lastActualIndex = i; });
    const forecast = temperature.map((v, i) => (i >= lastActualIndex && (lastActualIndex >= 0 || new Date(labels[i]).getTime() >= nowMs) ? v : null));
    return buildForecastActualChart('Außentemperatur', '°C', labels, forecast, actual, {decimals: 1, flatColor: 'var(--color-accent)'});
}

// Deckkraft der Aktions-Flaeche in buildForecastActualChart - vorher 0.12, auf dem Bildschirm des
// Nutzers kaum erkennbar (siehe Nutzer-Feedback), deutlich angehoben.
const ACTION_BAND_OPACITY = 0.32;

function buildForecastActualChart(title, unit, labels, forecast, actual, options = {}) {
    const scaleHolder = {};
    return makeToggleableChart(options.chartKey, ctx => {
        const w = chartWindowIndices(labels, ctx.view);
        if (w.full) return buildForecastActualChartImpl(title, unit, labels, forecast, actual, options, ctx);
        applyFullRangeScale(ctx, scaleHolder, probe => buildForecastActualChartImpl(title, unit, labels, forecast, actual, options, probe));
        // summaryLabels/summaryForecast: die PV-Ertragssumme (Heute | Morgen) bezieht sich immer auf den vollen Zeitraum
        const windowLabels = sliceChartSeries(labels, w);
        const sliced = {...options, plannedHistory: sliceChartSeries(options.plannedHistory, w), actionHours: sliceChartSeries(options.actionHours, w),
            summaryLabels: labels, summaryForecast: forecast, summaryActual: actual, summaryActualFine: options.actualFine, actualFine: filterFineByLabels(options.actualFine, windowLabels)};
        return buildForecastActualChartImpl(title, unit, windowLabels, sliceChartSeries(forecast, w), sliceChartSeries(actual, w), sliced, ctx);
    }, {labels, stickyKey: options.chartKey || title});
}

function buildForecastActualChartImpl(title, unit, labels, forecast, actual, {decimals = 1, yBounds = null, energySummary = false, actionHours = null, actionColors = null, plannedHistory = null, slopeColors = null, flatColor = null, summaryLabels = null, summaryForecast = null, summaryActual = null, summaryActualFine = null, actualFine = null, blurredLabel = null} = {}, ctx = {hidden: new Set(), toggle: null}) {
    // "Prognose" ist visuell EINE Linie ueber den ganzen Tag: fuer bereits vergangene Stunden der zu
    // ihrer Zeit juengste Planungsstand (plannedHistory), fuer die Zukunft die aktuelle Prognose
    // (forecast) - ersetzt die fruehere separate dritte Linie/Legende "Letzter Planungsstand".
    // forecast/plannedHistory ueberschneiden sich fuer keine Stunde (siehe
    // readBatterySocForecastVsActual), das Mergen ist deshalb konfliktfrei. Die GESAMTE Prognose-
    // Linie ist gestrichelt, auch ihr plannedHistory-Abschnitt (Nutzer-Feedback: durchgezogen war sie
    // optisch nicht von der ebenfalls durchgezogenen Ist-Linie zu unterscheiden, sobald beide
    // auseinanderliefen) - Ob eine Stunde "vergangen" ist, wird - statt eines eigenen Flags - daran
    // erkannt, ob 'actual' dort einen Wert hat (bei jedem Aufrufer nur fuer bereits vergangene/
    // laufende Stunden befuellt).
    const prognose = plannedHistory ? labels.map((_, i) => (plannedHistory[i] ?? forecast[i])) : forecast;
    const width = ctx.chartWidth || 600, height = ctx.chartHeight || CHART_SVG_HEIGHT;
    const paddingLeft = 52, paddingRight = 15, paddingTop = chartTopPadding(unit), paddingBottom = 26;
    ctx.plotLeft = paddingLeft;
    ctx.plotRight = paddingRight;
    const plotWidth = width - paddingLeft - paddingRight;
    const plotHeight = height - paddingTop - paddingBottom;

    const wrapper = document.createElement('div');
    // dashboardChartHalf: zusammen mit dem #dashboardBody-Flex-Layout in index.html sorgt das
    // dafuer, dass zwei dieser (schmaleren) Liniendiagramme nebeneinander passen, statt wie bisher
    // jedes einzeln volle Breite einzunehmen - siehe .dashboardChartHalf dort. Andere
    // Dashboard-Widgets (Energiefluss, Wetter-Streifen, Einsatzplan-Karte) bleiben bewusst
    // vollbreit, bekommen die Klasse also nicht.
    wrapper.className = 'dashboardChart dashboardChartHalf';
    const titleEl = document.createElement('div');
    titleEl.className = 'dashboardChartTitle';
    titleEl.textContent = title;
    appendChartDeactivatedBadge(titleEl, title);
    wrapper.appendChild(titleEl);

    const legend = document.createElement('div');
    legend.className = 'dashboardChartLegend';
    // Linienmuster statt Punkten (Nutzer-Vorgabe): zuerst "Ist-Wert" (durchgezogen), dann "Prognose" (gestrichelt). Bei
    // slopeColors zeigt die Farbe der Kurve die Wertrichtung (grau/rot/gruen) - das Legenden-Muster bleibt dann neutral.
    const actualLegendColor = slopeColors ? 'var(--color-text-secondary)' : (flatColor || 'var(--color-text)');
    const forecastLegendColor = slopeColors ? 'var(--color-text-secondary)' : (flatColor || 'var(--color-accent)');
    legend.appendChild(chartLegendEntry(ctx, {id: 'actual', label: 'Ist-Wert', color: actualLegendColor, style: 'solid'}));
    legend.appendChild(chartLegendEntry(ctx, {id: 'forecast', label: 'Prognose', color: forecastLegendColor, style: 'dashed'}));
    // Aktions-Indikator (siehe actionHours/actionBandsMarkup unten) - eigener Legenden-Eintrag nur,
    // wenn der Aufrufer ueberhaupt Aktionsstunden mitgibt. actionColors (nur Ladestand Heimspeicher,
    // Nutzer-Vorgabe): je Aktions-Kategorie (siehe BATTERY_ACTION_CATEGORY_BY_NAME in app.py) eine eigene
    // Farbe/Legenden-Zeile statt einer einzigen "Aktion"-Farbe fuer alle.
    if (actionColors) {
        for (const [category, {color, label}] of Object.entries(actionColors)) {
            if (actionHours.includes(category)) legend.appendChild(chartLegendEntry(ctx, {id: `action:${category}`, label, color, style: 'square', opacity: ACTION_BAND_OPACITY}));
        }
    } else if (actionHours) {
        legend.appendChild(chartLegendEntry(ctx, {id: 'action', label: 'Aktion', color: 'var(--color-accent)', style: 'square', opacity: ACTION_BAND_OPACITY}));
        // Aktionstyp per Toggle aus (Nutzer-Feedback) - der Optimierer plant trotzdem weiter damit,
        // das Geraet wird aber nie wirklich angesteuert, siehe _action_hours_for in app.py.
        if (actionHours.includes('deactivated')) legend.appendChild(chartLegendEntry(ctx, {id: 'action:deactivated', label: 'Aktion (deaktiviert)', color: 'var(--color-border)', style: 'square', opacity: ACTION_BAND_OPACITY}));
    }
    wrapper.appendChild(legend);
    const showActual = !ctx.hidden.has('actual');
    const showForecast = !ctx.hidden.has('forecast');

    const fineActual = parseFinePoints(actualFine);
    const definedValues = [...prognose, ...actual, ...fineActual.map(p => p[1])].filter(v => v !== null && v !== undefined);
    if (labels.length === 0 || definedValues.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'shyftActionsEmpty';
        empty.textContent = 'Keine Daten verfügbar.';
        wrapper.appendChild(empty);
        return wrapper;
    }

    let yMin, yMax;
    if (yBounds) {
        ({min: yMin, max: yMax} = yBounds);
    } else {
        const rawMin = Math.min(...definedValues, 0);
        const rawMax = Math.max(...definedValues);
        const valueRange = (rawMax - rawMin) || 1;
        // Standardfall (PV-Leistung): nie negativ - der generische "10% Padding nach unten" wuerde
        // sonst z.B. -0.5 kW auf der Achse zeigen, obwohl kein Wert der Reihe negativ ist. Ein Chart
        // mit von vornherein bekannter fester Spanne (z.B. Ladestand 0-100%) uebergibt stattdessen yBounds.
        // Ausnahme: hat die Reihe tatsaechlich negative Werte (z.B. Aussentemperatur unter 0 °C), reicht die Achse ins Negative.
        yMin = rawMin < 0 ? rawMin - valueRange * 0.1 : Math.max(0, rawMin - valueRange * 0.1);
        yMax = rawMax + valueRange * 0.1;
    }
    // Zoom/Verschieben: Skala des ganzen Zeitraums statt des sichtbaren Fensters (siehe applyFullRangeScale)
    if (ctx.fixedScale) { yMin = ctx.fixedScale.yMin; yMax = ctx.fixedScale.yMax; }
    ctx.scale = {yMin, yMax};
    const yRange = (yMax - yMin) || 1;
    const lastIndex = labels.length - 1 || 1;

    const xFor = i => paddingLeft + (i / lastIndex) * plotWidth;
    const yFor = v => paddingTop + plotHeight - ((v - yMin) / yRange) * plotHeight;
    const baseline = paddingTop + plotHeight;

    // Baut den Linienpfad einer Reihe, die Luecken (null) enthalten kann, als eine Folge einzelner
    // Segment-Pfade (statt eines einzigen mehrteiligen Pfads) - noetig, damit jedes Segment ueber
    // styleFor(i, v0, v1) seine EIGENE Farbe/Linienart bekommen kann (slopeColors: Farbe nach
    // Wertrichtung; Prognose: immer gestrichelt, Ist immer durchgezogen). Eine Luecke ueberspringt
    // einfach das betroffene Segment, wie es die alte "M/L"-Variante durch einen neuen Teilpfad tat.
    function buildSegmentedPath(values, styleFor) {
        const parts = [];
        for (let i = 0; i < values.length - 1; i++) {
            const v0 = values[i], v1 = values[i + 1];
            if (v0 === null || v0 === undefined || v1 === null || v1 === undefined) continue;
            const {color, dashed} = styleFor(i, v0, v1);
            const x0 = xFor(i).toFixed(1), y0 = yFor(v0).toFixed(1);
            const x1 = xFor(i + 1).toFixed(1), y1 = yFor(v1).toFixed(1);
            parts.push(`<path d="M${x0},${y0} L${x1},${y1}" fill="none" stroke="${color}" stroke-width="2" ${dashed ? 'stroke-dasharray="5,4"' : ''} />`);
        }
        return parts.join('');
    }

    // grau (gleichbleibend) / rot (fallend) / gruen (steigend) je Segment, statt einer festen Farbe
    // je Reihe - Nutzer-Vorgabe, nur fuer Charts mit uebergebenem slopeColors (siehe Aufrufer).
    function colorForSlope(v0, v1, fallback) {
        if (!slopeColors) return fallback;
        const delta = v1 - v0;
        if (delta > (slopeColors.riseThreshold ?? 0)) return slopeColors.riseColor;
        if (delta <= -(slopeColors.bigDropThreshold ?? 1)) return slopeColors.dropColor;
        return slopeColors.flatColor;
    }

    // Ist-Wert: fortlaufend (feine Punkte), sonst je Stunde
    const firstLabelMs = new Date(labels[0]).getTime();
    const xOfMs = ms => paddingLeft + ((ms - firstLabelMs) / 3600000 / lastIndex) * plotWidth;
    const useFineActual = showActual && fineActual.length >= 2;
    const actualPath = !showActual ? ''
        : useFineActual
            ? fineSeriesMarkup(fineActual, {xOfMs, yOf: yFor, colorFor: (vPrev, v) => colorForSlope(vPrev, v, flatColor || 'var(--color-text)')})
            : buildSegmentedPath(actual, (i, v0, v1) => ({color: colorForSlope(v0, v1, flatColor || 'var(--color-text)'), dashed: false}));
    // "Prognose" (siehe prognose-Merge oben): immer gestrichelt, auch der plannedHistory-Abschnitt.
    const forecastPath = showForecast ? buildSegmentedPath(prognose, (i, v0, v1) => ({color: colorForSlope(v0, v1, flatColor || 'var(--color-accent)'), dashed: true})) : '';

    const tickCount = chartXTickCount(labels.length);
    const tickIndices = [...new Set(Array.from({length: tickCount}, (_, i) => Math.round(i * lastIndex / (tickCount - 1 || 1))))];
    const xLabels = tickIndices.map(i => {
        const x = xFor(i).toFixed(1);
        const tickDate = new Date(labels[i]);
        // Viertelstunden-Raster (Strompreis-Chart): Ticks mit Minuten (14:15 bzw. 14:00), stuendliche Charts wie bisher (nur die Stunde)
        const text = tickDate.toLocaleString('de-DE', chartStepMs(labels) < 3600000 ? {weekday: 'short', hour: '2-digit', minute: '2-digit'} : {weekday: 'short', hour: '2-digit'}).replace('.', '');
        return `<text x="${x}" y="${height - 6}" fill="var(--color-text-secondary)" text-anchor="${i === lastIndex ? 'end' : 'middle'}">${text}</text>`;
    }).join('');

    const yTicks = computeNiceTicks(yMin, yMax);
    const yLabels = yTicks.map(v => {
        const y = yFor(v).toFixed(1);
        return `<text x="${paddingLeft - 8}" y="${(parseFloat(y) + 3).toFixed(1)}" fill="var(--color-text-secondary)" text-anchor="end">${v.toFixed(decimals)}</text>`;
    }).join('');
    // Reicht die Achse ins Negative, markiert eine gestrichelte Linie die Null.
    const zeroLineMarkup = (yMin < 0 && yMax > 0)
        ? `<line x1="${paddingLeft}" y1="${yFor(0).toFixed(1)}" x2="${width - paddingRight}" y2="${yFor(0).toFixed(1)}" stroke="var(--color-text-secondary)" stroke-width="1" stroke-dasharray="2,3" opacity="0.7" />`
        : '';

    // "Jetzt"-Markierung: nur noch ein Punkt mit Ring auf der Kurve (siehe nowDotSvg), kein senkrechter Strich mehr - der wurde mit den
    // Tageswechsel-Linien verwechselt. "jetzt" = der letzte Index, an dem ein Ist-Wert vorliegt. nowMarkup bleibt (leer) fuer den SVG-Aufbau unten.
    let nowMarkup = '';
    const lastActualIndex = actual.reduce((last, v, i) => (v !== null && v !== undefined ? i : last), -1);
    // Wird UEBER den Linien gezeichnet (siehe nowDotMarkup im SVG unten).
    let nowDotMarkup = '';
    if (lastActualIndex >= 0 && showActual) {
        const nowDotValue = actual[lastActualIndex] ?? prognose[lastActualIndex];
        if (nowDotValue !== null && nowDotValue !== undefined) {
            nowDotMarkup = nowDotSvg(xFor(lastActualIndex), yFor(nowDotValue));
        }
    }
    if (useFineActual) {
        // "Jetzt" = letzter feiner Ist-Punkt (statt der Stundengrenze)
        const [lastMs, lastValue] = fineActual[fineActual.length - 1];
        const nowX = xOfMs(lastMs + 150000);
        if (nowX >= paddingLeft && nowX <= width - paddingRight) {
            nowDotMarkup = nowDotSvg(nowX, yFor(lastValue));
        }
    }

    // Aktions-Indikator: eine Stunde mit Aktion (siehe actionHours) bekommt eine volldeckende
    // Hintergrundflaeche ueber die volle Chart-Hoehe, eine Stunde ohne bleibt einfach unbelegt (=
    // der normale, blasse Karten-Hintergrund) - der Kontrast allein reicht als "voll" vs. "blass",
    // ohne eine zusaetzliche Grauflaeche fuer "keine Aktion" zu brauchen. Jede Stunde spannt von
    // ihrer eigenen Beschriftung bis zur naechsten (letzte Stunde bis zum rechten Rand).
    let actionBandsMarkup = '';
    if (actionHours) {
        for (let i = 0; i < labels.length; i++) {
            if (!actionHours[i]) continue;
            if (ctx.hidden.has(actionColors ? `action:${actionHours[i]}` : (actionHours[i] === 'deactivated' ? 'action:deactivated' : 'action'))) continue;
            // actionColors (nur Ladestand Heimspeicher): actionHours[i] ist dann die Kategorie
            // (z.B. "charging"/"passive"/"deactivated") statt "active" - eigene Farbe je Kategorie.
            // Ohne actionColors gibt es nur "active" (gruen) und "deactivated" (hellgrau, Nutzer-
            // Feedback: Aktionstyp per Toggle aus - der Optimierer plant trotzdem weiter damit).
            const color = actionColors
                ? (actionColors[actionHours[i]] || {}).color || 'var(--color-accent)'
                : (actionHours[i] === 'deactivated' ? 'var(--color-border)' : 'var(--color-accent)');
            const xStart = xFor(i);
            const xEnd = i < lastIndex ? xFor(i + 1) : (width - paddingRight);
            actionBandsMarkup += `<rect x="${xStart.toFixed(1)}" y="${paddingTop}" width="${(xEnd - xStart).toFixed(1)}" height="${plotHeight.toFixed(1)}" fill="${color}" opacity="${ACTION_BAND_OPACITY}" />`;
        }
    }

    let dayBoundaryMarkup = '';
    for (let i = 1; i < labels.length; i++) {
        const prevDate = new Date(labels[i - 1]);
        const curDate = new Date(labels[i]);
        if (curDate.getDate() !== prevDate.getDate()) {
            const x = xFor(i).toFixed(1);
            const dateText = curDate.toLocaleDateString('de-DE', {day: '2-digit', month: '2-digit'});
            dayBoundaryMarkup += `<line x1="${x}" y1="${paddingTop}" x2="${x}" y2="${baseline.toFixed(1)}" stroke="var(--color-text-secondary)" stroke-width="1.5" stroke-dasharray="4,3" />`;
            dayBoundaryMarkup += `<text x="${x}" y="${paddingTop - 4}" fill="var(--color-text)" font-weight="700" text-anchor="middle">${dateText}</text>`;
        }
    }

    const chartContainer = document.createElement('div');
    chartContainer.className = 'dashboardChartContainer' + (blurredLabel ? ' dashboardChartContainer--blurred' : '');
    chartContainer.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" class="dashboardChartSvg">
            <line x1="${paddingLeft}" y1="${paddingTop}" x2="${paddingLeft}" y2="${baseline.toFixed(1)}" stroke="var(--color-border)" />
            <line x1="${paddingLeft}" y1="${baseline.toFixed(1)}" x2="${width - paddingRight}" y2="${baseline.toFixed(1)}" stroke="var(--color-border)" />
            ${actionBandsMarkup}
            ${nowMarkup}
            ${forecastPath}
            ${actualPath}
            ${nowDotMarkup}
            ${dayBoundaryMarkup}
            ${zeroLineMarkup}
            ${yLabels}
            ${chartAxisUnitMarkup(unit, paddingLeft - 6, 'end', paddingTop)}
            ${xLabels}
            <circle class="dashboardChartMarker" r="4.5" cx="0" cy="0" visibility="hidden" />
        </svg>`;
    wrapper.appendChild(chartContainer);

    if (blurredLabel) {
        const overlay = document.createElement('div');
        overlay.className = 'dashboardChartBlurOverlay';
        overlay.textContent = blurredLabel;
        chartContainer.appendChild(overlay);
    }

    // PV-Ertrag Heute|Morgen (ab 21 Uhr auch Übermorgen, siehe computePvEnergySummary) als schlichter Text UNTER diesem Chart -
    // ein Versuch, die Werte stattdessen platzsparend IN den Chart einzuzeichnen (neben "Jetzt"-Linie/
    // Tagesgrenze) wirkte trotz Kollisionsvermeidung nicht sauber genug. Direkt hier (statt weiter
    // unten separat im Dashboard-Flow) verankert, damit der Bezug zu DIESEM Chart eindeutig bleibt.
    // Nur bei PV (energySummary): eine kWh-Ertragssumme ergibt fuer andere Prognose/Ist-Charts (z.B.
    // Ladestand Heimspeicher in %) keinen Sinn.
    if (energySummary) {
        const pvSummaryParts = computePvEnergySummary(summaryLabels || labels, summaryForecast || forecast, summaryActual || actual, summaryActualFine || actualFine).map(({label, kwh}) => `${label}: ${kwh} kWh`);
        if (pvSummaryParts.length > 0) {
            const pvSummary = document.createElement('div');
            pvSummary.className = 'dashboardPvEnergySummary';
            pvSummary.textContent = pvSummaryParts.join(' | ');
            wrapper.appendChild(pvSummary);
        }
    }

    const tooltip = document.createElement('div');
    tooltip.className = 'dashboardChartTooltip';
    tooltip.hidden = true;
    chartContainer.appendChild(tooltip);

    const svgEl = chartContainer.querySelector('svg');
    const marker = chartContainer.querySelector('.dashboardChartMarker');

    // Sichtbarer Punkt auf der Linie an der gerade ausgewaehlten Stunde - vor allem fuers Touch-
    // Swipen auf dem Handy gedacht (siehe Nutzer-Feedback): der Finger verdeckt die beruehrte
    // Stelle selbst, ohne einen Marker war dort nicht erkennbar, welche Stunde man gerade trifft.
    function showTooltip(clientX) {
        const rect = svgEl.getBoundingClientRect();
        if (rect.width === 0) return;
        const scale = rect.width / width;
        const svgX = (clientX - rect.left) / scale;
        const idx = Math.max(0, Math.min(lastIndex, Math.round((svgX - paddingLeft) / plotWidth * lastIndex)));
        const d = new Date(labels[idx]);
        const dateText = d.toLocaleString('de-DE', {weekday: 'short', hour: '2-digit', minute: '2-digit'}).replace('.', '');
        const parts = [];
        if (showForecast && prognose[idx] !== null && prognose[idx] !== undefined) parts.push(`Prognose ${prognose[idx].toFixed(decimals)} ${unit}`);
        if (showActual && actual[idx] !== null && actual[idx] !== undefined) parts.push(`Ist-Wert ${actual[idx].toFixed(decimals)} ${unit}`);
        tooltip.textContent = `${dateText}: ${parts.join(' / ') || '–'}`;
        const markerY = yFor((showForecast ? prognose[idx] : null) ?? (showActual ? actual[idx] : null) ?? yMin);
        tooltip.style.left = xFor(idx).toFixed(1) * scale + 'px';
        tooltip.style.top = markerY.toFixed(1) * scale + 'px';
        tooltip.hidden = false;
        clampChartTooltip(tooltip);
        marker.setAttribute('cx', xFor(idx).toFixed(1));
        marker.setAttribute('cy', markerY.toFixed(1));
        marker.setAttribute('visibility', 'visible');
    }

    function hideTooltip() {
        tooltip.hidden = true;
        marker.setAttribute('visibility', 'hidden');
    }

    svgEl.addEventListener('mousemove', e => showTooltip(e.clientX));
    svgEl.addEventListener('mouseleave', hideTooltip);
    // Touch-Bedienung (Antippen, Halten + Ziehen, Wischen, Zoom) laeuft zentral ueber attachChartViewGestures.
    ctx.tooltipApi = makeChartTooltipApi({svgEl, labels, lastIndex, paddingLeft, plotWidth, width, showTooltip, hideTooltip});

    return wrapper;
}

// Beta-Vergleichschart "Shyft-Plan" (optimierter Lauf) vs. "Ohne Steuerung" (Base Case, siehe
// base_case.py / /dashboard/chart-data: opt_cost/opt_usage vs. base_cost/base_usage) auf
// gemeinsamer Stundenachse. Bewusst eigene Funktion (wie buildPvForecastActualChart): zwei Reihen
// ohne Luecken, Summen in der Legende, "(Beta)" im Titel.
function buildComparisonChart(title, unit, labels, optValues, baseValues, options = {}) {
    const scaleHolder = {};
    return makeToggleableChart(options.chartKey, ctx => {
        const w = chartWindowIndices(labels, ctx.view);
        if (w.full) return buildComparisonChartImpl(title, unit, labels, optValues, baseValues, options, ctx);
        applyFullRangeScale(ctx, scaleHolder, probe => buildComparisonChartImpl(title, unit, labels, optValues, baseValues, options, probe));
        const windowLabels = sliceChartSeries(labels, w);
        const fromMs = new Date(windowLabels[0]).getTime() - 3600000, toMs = new Date(windowLabels[windowLabels.length - 1]).getTime() + 3600000;
        const sliced = {...options, actualValues: sliceChartSeries(options.actualValues, w),
            actualFine: options.actualFine ? options.actualFine.filter(([t]) => { const ms = new Date(t).getTime(); return ms >= fromMs && ms <= toMs; }) : options.actualFine};
        return buildComparisonChartImpl(title, unit, windowLabels, sliceChartSeries(optValues, w), sliceChartSeries(baseValues, w), sliced, ctx);
    }, {labels, stickyKey: options.chartKey || title});
}

function buildComparisonChartImpl(title, unit, labels, optValues, baseValues, {decimals = 2, summary = null, badgeLabel = null, highlightPositive = false, actualValues = null, actualFine = null} = {}, ctx = {hidden: new Set(), toggle: null}) {
    const width = ctx.chartWidth || 600, height = ctx.chartHeight || CHART_SVG_HEIGHT;
    const paddingLeft = 52, paddingRight = 15, paddingTop = 20, paddingBottom = 26;
    ctx.plotLeft = paddingLeft;
    ctx.plotRight = paddingRight;
    const plotWidth = width - paddingLeft - paddingRight;
    const plotHeight = height - paddingTop - paddingBottom;

    const wrapper = document.createElement('div');
    wrapper.className = 'dashboardChart dashboardChartHalf';
    const titleEl = document.createElement('div');
    titleEl.className = 'dashboardChartTitle';
    titleEl.textContent = `${title} (Beta)`;
    wrapper.appendChild(titleEl);

    const fmt = n => (Number.isFinite(n) ? n : 0).toLocaleString('de-DE', {maximumFractionDigits: decimals});
    const total = arr => arr.reduce((a, v) => a + (Number.isFinite(v) ? v : 0), 0);
    // Legenden-Summe: bevorzugt der volle Optimierungszeitraum-Wert vom Server (summary.*.total,
    // beim Base Case inkl. Endwert-Korrektur), sonst als Fallback die Summe der gezeigten Stunden.
    const seriesTotal = (key, values) => (summary && summary[key] && Number.isFinite(summary[key].total))
        ? summary[key].total : total(values);
    // "(heute X | morgen Y)" wie bei der PV-Prognose - nur wenn der Server die Aufschluesselung mitschickt.
    const dayPart = key => {
        const s = summary && summary[key];
        if (!s || (!Number.isFinite(s.today) && !Number.isFinite(s.tomorrow))) return '';
        return ` (heute ${fmt(s.today || 0)} ${unit} | morgen ${fmt(s.tomorrow || 0)} ${unit})`;
    };

    // Badge im Titel (Nutzer-Vorgabe): Differenz "ohne Optimierung" minus "optimiert" ueber den
    // gesamten gezeigten Zeitraum. Bei den Stromkosten ist das eine echte Ersparnis - gruen
    // hinterlegt, aber nur wenn tatsaechlich positiv (sonst neutral, strukturell sollte das laut
    // Optimierer ohnehin nicht vorkommen, siehe compute_battery_grid_charge_actions-Nachbarkommentare
    // zum Base-Case-Vergleich). Beim Stromverbrauch ist ein Mehrverbrauch durch die Optimierung der
    // Normalfall, keine "Verschlechterung" - deshalb bewusst OHNE Hintergrundfarbe.
    if (badgeLabel) {
        const diff = seriesTotal('base', baseValues) - seriesTotal('opt', optValues);
        const badge = document.createElement('span');
        badge.className = 'dashboardChartTitleBadge' + (highlightPositive && diff > 0 ? ' positive' : '');
        badge.textContent = `${badgeLabel}: ${fmt(diff)} ${unit}`;
        titleEl.appendChild(badge);
    }

    // Shyft-Plan gruen (Erfolg/aktiv, wie ueberall sonst im Addon), Base Case grau+gestrichelt (klar
    // als Vergleichs-/Referenzlinie erkennbar) - Nutzer-Feedback: beide Linien waren bisher farblich
    // zu aehnlich (Text-/Text-Secondary-Grauton), schwer auseinanderzuhalten. "Ist" (Nutzer-Vorgabe):
    // fuer heute bereits abgelaufene Stunden eine einzelne durchgezogene gruene Linie statt der
    // beiden Prognose-Linien - fuer die Vergangenheit ergibt "ohne Optimierung" (Base Case) kein
    // reales Gegenstueck, nur "optimiert" (das ist ja tatsaechlich passiert).
    const legend = document.createElement('div');
    legend.className = 'dashboardChartLegend';
    // [Farbe, Linienart, Beschriftung, Schluessel (Summen/Sichtbarkeit), Werte] - zuerst "Ist-Wert", dann die Prognosen.
    const legendRows = actualValues
        ? [
            ['var(--color-accent)', 'solid', 'Ist-Wert', 'actual', actualValues],
            ['var(--color-accent)', 'dashed', 'Shyft-Plan', 'opt', optValues],
            ['var(--color-text-secondary)', 'dashed', 'Ohne Steuerung', 'base', baseValues],
        ]
        : [
            ['var(--color-accent)', 'solid', 'Shyft-Plan', 'opt', optValues],
            ['var(--color-text-secondary)', 'dashed', 'Ohne Steuerung', 'base', baseValues],
        ];
    for (const [color, lineStyle, label, key, values] of legendRows) {
        legend.appendChild(chartLegendEntry(ctx, {id: key, label: `${label} (${fmt(seriesTotal(key, values))} ${unit})${dayPart(key)}`, color, style: lineStyle}));
    }
    wrapper.appendChild(legend);

    const n = Math.min(labels.length, Math.max(optValues.length, baseValues.length, (actualValues || []).length));
    // actualFine (Nutzer-Vorgabe, nur "Dein Stromverbrauch"): Ist-Verlauf in 5-Minuten-Schritten
    // [[ISO, Wert], ...] statt der Stundenwerte - Wert = mittlere Leistung im Schritt (kW = kWh pro Stunde,
    // liegt damit auf derselben Achse wie die Stundenwerte).
    const fine = (actualFine || []).map(([t, v]) => [new Date(t).getTime(), v]).filter(([t, v]) => Number.isFinite(t) && Number.isFinite(v));
    const useFine = fine.length >= 2 && actualValues;
    const defined = [...optValues.slice(0, n), ...baseValues.slice(0, n), ...(actualValues || []).slice(0, n), ...(useFine ? fine.map(p => p[1]) : [])].filter(v => Number.isFinite(v));
    if (n === 0 || defined.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'shyftActionsEmpty';
        empty.textContent = 'Noch keine Vergleichsdaten verfügbar.';
        wrapper.appendChild(empty);
        return wrapper;
    }

    const rawMin = Math.min(...defined, 0);
    const rawMax = Math.max(...defined, 0);
    const range = (rawMax - rawMin) || 1;
    let yMin = rawMin - range * 0.08;
    let yMax = rawMax + range * 0.08;
    // Zoom/Verschieben: Skala des ganzen Zeitraums statt des sichtbaren Fensters (siehe applyFullRangeScale)
    if (ctx.fixedScale) { yMin = ctx.fixedScale.yMin; yMax = ctx.fixedScale.yMax; }
    ctx.scale = {yMin, yMax};
    const yRange = (yMax - yMin) || 1;
    const lastIndex = n - 1 || 1;

    const xFor = i => paddingLeft + (i / lastIndex) * plotWidth;
    const yFor = v => paddingTop + plotHeight - ((v - yMin) / yRange) * plotHeight;
    const baseline = paddingTop + plotHeight;

    function seriesPath(values, color, dashed = false) {
        const parts = [];
        for (let i = 0; i < n; i++) {
            const v = values[i];
            if (!Number.isFinite(v)) { parts.length = 0; continue; }
            parts.push(`${parts.length ? 'L' : 'M'}${xFor(i).toFixed(1)},${yFor(v).toFixed(1)}`);
        }
        const dashAttr = dashed ? ' stroke-dasharray="6,4"' : '';
        return parts.length < 2 ? '' : `<path d="${parts.join(' ')}" fill="none" stroke="${color}" stroke-width="2"${dashAttr} />`;
    }
    // Wie seriesPath, aber als Folge einzelner Segment-Pfade statt eines einzigen mehrteiligen Pfads -
    // noetig, damit das gruene "Ist"/"Shyft-Plan"-Gesamtband je Segment durchgezogen oder gestrichelt
    // sein kann (siehe dashedAt), was ein einzelnes <path>-Element mit EINEM stroke-dasharray nicht
    // koennte.
    function segmentedPath(values, dashedAt, color, skipAt = null) {
        const parts = [];
        for (let i = 0; i < n - 1; i++) {
            const v0 = values[i], v1 = values[i + 1];
            if (!Number.isFinite(v0) || !Number.isFinite(v1)) continue;
            if (skipAt && skipAt(i)) continue;
            const dashAttr = dashedAt(i) ? ' stroke-dasharray="6,4"' : '';
            parts.push(`<path d="M${xFor(i).toFixed(1)},${yFor(v0).toFixed(1)} L${xFor(i + 1).toFixed(1)},${yFor(v1).toFixed(1)}" fill="none" stroke="${color}" stroke-width="2"${dashAttr} />`);
        }
        return parts.join('');
    }
    // Base Case bleibt grau und IMMER gestrichelt (reine Vergleichs-/Referenzlinie, nie ein echtes
    // Ist) - ihre Werte sind fuer bereits vergangene Stunden ohnehin null (siehe comparison_base_*
    // in app.py), die Linie beginnt dort also automatisch erst in der Zukunft. "Ist"/"Shyft-Plan"
    // sind EIN visuelles Band: Ist (durchgezogen) fuer bereits vergangene Stunden, nahtlos uebergehend
    // in Shyft-Plan (gestrichelt) fuer die Zukunft - Nutzer-Vorgabe, analog zur Historisch/Prognose-
    // Linie im Ladestand-Heimspeicher-Chart.
    const basePathMarkup = ctx.hidden.has('base') ? '' : seriesPath(baseValues, 'var(--color-text-secondary)', true);
    const isHistorical = i => !!(actualValues && Number.isFinite(actualValues[i]));
    const firstMs = new Date(labels[0]).getTime();
    const xForMs = ms => paddingLeft + ((ms - firstMs) / 3600000 / lastIndex) * plotWidth;
    let finePathMarkup = '';
    if (useFine) {
        // Ist durchgezogen aus den 5-Minuten-Werten (Luecken > 2 Schritte unterbrechen die Linie),
        // dann ab dem letzten Ist-Punkt gestrichelt weiter mit dem Shyft-Plan der kommenden Stunden.
        const binMs = Math.max(60000, fine.length > 1 ? fine[1][0] - fine[0][0] : 300000);
        const parts = [];
        let run = [];
        const flush = () => { if (run.length >= 2) parts.push(`<path d="${run.join(' ')}" fill="none" stroke="var(--color-accent)" stroke-width="2" />`); run = []; };
        let prevMs = null;
        for (const [ms, v] of fine) {
            if (prevMs !== null && ms - prevMs > binMs * 2) flush();
            run.push(`${run.length ? 'L' : 'M'}${xForMs(ms + binMs / 2).toFixed(1)},${yFor(v).toFixed(1)}`);
            prevMs = ms;
        }
        flush();
        const fineSolidMarkup = parts.join('');  // Ist-Wert (durchgezogen)
        parts.length = 0;
        const last = fine[fine.length - 1];
        const lastX = xForMs(last[0] + binMs / 2), lastY = yFor(last[1]);
        let curIdx = -1;
        for (let i = 0; i < n; i++) if (new Date(labels[i]).getTime() <= last[0]) curIdx = i;
        const dash = [`M${lastX.toFixed(1)},${lastY.toFixed(1)}`];
        for (let i = curIdx + 1; i < n; i++) {
            if (!Number.isFinite(optValues[i])) break;
            dash.push(`L${xFor(i).toFixed(1)},${yFor(optValues[i]).toFixed(1)}`);
        }
        if (dash.length >= 2) parts.push(`<path d="${dash.join(' ')}" fill="none" stroke="var(--color-accent)" stroke-width="2" stroke-dasharray="6,4" />`);
        finePathMarkup = (ctx.hidden.has('actual') ? '' : fineSolidMarkup) + (ctx.hidden.has('opt') ? '' : parts.join(''));
    }
    const optPathMarkup = useFine ? finePathMarkup : actualValues
        ? segmentedPath(
            Array.from({length: n}, (_, i) => (isHistorical(i) ? actualValues[i] : optValues[i])),
            i => !isHistorical(i),
            'var(--color-accent)',
            i => (isHistorical(i) ? ctx.hidden.has('actual') : ctx.hidden.has('opt')))
        : (ctx.hidden.has('opt') ? '' : seriesPath(optValues, 'var(--color-accent)'));

    const tickCount = chartXTickCount(n);
    const tickIndices = [...new Set(Array.from({length: tickCount}, (_, i) => Math.round(i * lastIndex / (tickCount - 1 || 1))))];
    const xLabels = tickIndices.map(i => {
        const text = new Date(labels[i]).toLocaleString('de-DE', {weekday: 'short', hour: '2-digit'}).replace('.', '');
        return `<text x="${xFor(i).toFixed(1)}" y="${height - 6}" fill="var(--color-text-secondary)" text-anchor="${i === lastIndex ? 'end' : 'middle'}">${text}</text>`;
    }).join('');

    const yTicks = computeNiceTicks(yMin, yMax);
    const yDecimals = decimals === 0 ? 0 : 1;
    const yLabels = yTicks.map(v => `<text x="${paddingLeft - 8}" y="${(yFor(v) + 3).toFixed(1)}" fill="var(--color-text-secondary)" text-anchor="end">${v.toFixed(yDecimals)}</text>`).join('');

    let zeroLine = '';
    if (0 > yMin && 0 < yMax) {
        const zy = yFor(0).toFixed(1);
        zeroLine = `<line x1="${paddingLeft}" y1="${zy}" x2="${width - paddingRight}" y2="${zy}" stroke="var(--color-border)" stroke-dasharray="2,3" />`;
    }

    let dayBoundaryMarkup = '';
    for (let i = 1; i < n; i++) {
        const prev = new Date(labels[i - 1]), cur = new Date(labels[i]);
        if (cur.getDate() !== prev.getDate()) {
            const x = xFor(i).toFixed(1);
            dayBoundaryMarkup += `<line x1="${x}" y1="${paddingTop}" x2="${x}" y2="${baseline.toFixed(1)}" stroke="var(--color-text-secondary)" stroke-width="1.5" stroke-dasharray="4,3" />`;
            dayBoundaryMarkup += `<text x="${x}" y="${paddingTop - 4}" fill="var(--color-text)" font-weight="700" text-anchor="middle">${cur.toLocaleDateString('de-DE', {day: '2-digit', month: '2-digit'})}</text>`;
        }
    }

    const chartContainer = document.createElement('div');
    chartContainer.className = 'dashboardChartContainer';
    chartContainer.innerHTML = `
        <svg viewBox="0 0 ${width} ${height}" class="dashboardChartSvg">
            <line x1="${paddingLeft}" y1="${paddingTop}" x2="${paddingLeft}" y2="${baseline.toFixed(1)}" stroke="var(--color-border)" />
            <line x1="${paddingLeft}" y1="${baseline.toFixed(1)}" x2="${width - paddingRight}" y2="${baseline.toFixed(1)}" stroke="var(--color-border)" />
            ${zeroLine}
            ${basePathMarkup}
            ${optPathMarkup}
            ${dayBoundaryMarkup}
            ${yLabels}
            ${xLabels}
            <circle class="dashboardChartMarker" r="4.5" cx="0" cy="0" visibility="hidden" />
        </svg>`;
    wrapper.appendChild(chartContainer);

    const tooltip = document.createElement('div');
    tooltip.className = 'dashboardChartTooltip';
    tooltip.hidden = true;
    chartContainer.appendChild(tooltip);
    const svgEl = chartContainer.querySelector('svg');
    const marker = chartContainer.querySelector('.dashboardChartMarker');

    function showTooltip(clientX) {
        const rect = svgEl.getBoundingClientRect();
        if (rect.width === 0) return;
        const scale = rect.width / width;
        const idx = Math.max(0, Math.min(lastIndex, Math.round(((clientX - rect.left) / scale - paddingLeft) / plotWidth * lastIndex)));
        const dateText = new Date(labels[idx]).toLocaleString('de-DE', {weekday: 'short', hour: '2-digit', minute: '2-digit'}).replace('.', '');
        const o = optValues[idx], b = baseValues[idx];
        const parts = [];
        // Mit 5-Minuten-Ist: den naechstgelegenen Ist-Schritt zum Cursor zeigen (nur wo der Ist-Verlauf reicht)
        let fineHit = null;
        if (useFine) {
            const cursorMs = firstMs + (((clientX - rect.left) / scale - paddingLeft) / plotWidth * lastIndex) * 3600000;
            const binMs = fine.length > 1 ? fine[1][0] - fine[0][0] : 300000;
            for (const p of fine) if (Math.abs(p[0] + binMs / 2 - cursorMs) <= binMs / 2 + 1) { fineHit = p; break; }
            if (fineHit && !ctx.hidden.has('actual')) parts.push(`Ist-Wert ${fmt(fineHit[1])} ${unit === 'kWh' ? 'kW' : unit}`);
        }
        if (Number.isFinite(o) && !ctx.hidden.has('opt')) parts.push(`Shyft ${fmt(o)} ${unit}`);
        if (Number.isFinite(b) && !ctx.hidden.has('base')) parts.push(`ohne ${fmt(b)} ${unit}`);
        tooltip.textContent = `${dateText}: ${parts.join(' / ') || '–'}`;
        const my = yFor(fineHit ? fineHit[1] : Number.isFinite(o) ? o : (Number.isFinite(b) ? b : yMin));
        tooltip.style.left = (xFor(idx) * scale).toFixed(1) + 'px';
        tooltip.style.top = (my * scale).toFixed(1) + 'px';
        tooltip.hidden = false;
        clampChartTooltip(tooltip);
        marker.setAttribute('cx', xFor(idx).toFixed(1));
        marker.setAttribute('cy', my.toFixed(1));
        marker.setAttribute('visibility', 'visible');
    }
    function hideTooltip() { tooltip.hidden = true; marker.setAttribute('visibility', 'hidden'); }
    svgEl.addEventListener('mousemove', e => showTooltip(e.clientX));
    svgEl.addEventListener('mouseleave', hideTooltip);
    // Touch-Bedienung (Antippen, Halten + Ziehen, Wischen, Zoom) laeuft zentral ueber attachChartViewGestures.
    ctx.tooltipApi = makeChartTooltipApi({svgEl, labels, lastIndex, paddingLeft, plotWidth, width, showTooltip, hideTooltip});

    return wrapper;
}

// Welcher der drei Anwesenheits-Zustaende fuer eine Stunde als "der wahrscheinlichste" gilt (reine
// Mehrheitsentscheidung der drei Wahrscheinlichkeiten) - gemeinsam genutzt vom Anwesenheits-Balken
// im Chart (buildLineChart) und der Verbrauchsprognose-Liste (buildCarConsumptionForecastDetails),
// damit beide garantiert dieselbe Klassifizierung je Stunde zeigen (siehe Nutzer-Nachfrage: die
// Farbe im Chart darf der Stunde in der Liste nicht widersprechen).
const PRESENCE_STATE_COLORS = {
    eingesteckt: 'var(--color-accent)',
    steht: 'var(--color-text-secondary)',
    fährt: 'var(--color-error)',
    'zu Hause': 'var(--color-warning)',
};
function mostLikelyPresenceState(entry) {
    if (!entry) return null;
    // "zu Hause": Auto da, aber nicht eingesteckt (Sensor "Auto - Zuhause?", nur die laufende Stunde) - hat Vorrang vor der Wahrscheinlichkeit.
    if (entry.atHome) return {label: 'zu Hause', p: 1};
    // Reihenfolge fährt -> steht -> eingesteckt und ">=" statt ">": bei Gleichstand gewinnt
    // "fährt". Genau dieselbe Bruch-Entscheidung nutzt die Verbrauchszuteilung in app.py
    // (_is_predicted_driving), damit eine Stunde mit kWh > 0 in der Liste nie "eingesteckt"/"steht"
    // heissen kann.
    const states = [
        {label: 'fährt', p: entry.driving},
        {label: 'steht', p: entry.standing},
        {label: 'eingesteckt', p: entry.connected},
    ];
    return states.reduce((a, b) => (b.p > a.p ? b : a));
}

// Einfacher, aufklappbarer Zahlenvektor der für die nächsten 48h prognostizierten Verbräuche
// (kWh) - erstmal ohne eigenes Diagramm, bis die input.csv-Erzeugung selbst ins Addon wandert.
// presenceForecast (optional, dieselbe {byLabel} Struktur wie beim Chart) faerbt jede Zeile nach
// ihrem wahrscheinlichsten Zustand ein und nennt ihn explizit - vorher stand hier nur die kWh-Zahl
// ohne erkennbaren Bezug zur Chart-Farbe.
// consumptionBasis (siehe compute_car_presence_forecast in app.py): 'ok' -> belastbar, kein
// Hinweis, keine ~-Markierung. 'learning' -> erst wenige Fahrtage Historie. 'default' -> noch gar
// kein Fahrtag, Standard-Fahrprofil aktiv. Die kWh-Werte sind exakt die, die auch als d_ev_kwh in
// die optimizer-input.csv gehen (build_ev_optimizer_fields).
// "Prognose im Detail"-Ueberschrift (+ Erklaer-Tooltip) fuer den Bereich unter dem
// "Ladestand Auto"-Chart - Ueberschrift der aufklappbaren "Prognose im Detail (48h)"-Details.
function buildPresenceForecastHeading() {
    const subheading = document.createElement('div');
    subheading.className = 'dashboardChartSubheading';
    subheading.textContent = 'Prognose im Detail';
    subheading.appendChild(buildTooltip('Statistische Vorhersage aus der bisher geloggten Anwesenheits-/Fahrhistorie: für jede Kombination aus Wochentag und Uhrzeit werden mindestens drei historische Beobachtungen benötigt, sonst greift ein grober Rückfall auf ein Standardprofil (weniger verlässlich). Die Daten in der Detailprognose und im Diagramm können zwischen zwei Optimierungsläufen voneinander abweichen.'));
    return subheading;
}

// Debounced Sammel-Trigger fuer per Muelleimer-Icon geloeschte Verbrauchsprognose-Stunden (siehe
// buildCarConsumptionForecastDetails): loest NICHT bei jedem einzelnen Klick sofort eine Neu-
// Optimierung aus, sondern wartet 10s ab dem letzten Loeschen, falls kurz danach noch weitere
// Stunden geloescht werden - danach genau ein /trigger-Aufruf (identisch zum "Optimierung
// anstoßen"-Button, siehe trigger() in index.html), still im Hintergrund (kein alert()).
const CONSUMPTION_FORECAST_DELETE_TRIGGER_DELAY_MS = 10000;
let consumptionForecastDeleteTriggerTimer = null;

function scheduleConsumptionForecastOptimizerTrigger() {
    if (consumptionForecastDeleteTriggerTimer) clearTimeout(consumptionForecastDeleteTriggerTimer);
    consumptionForecastDeleteTriggerTimer = setTimeout(async () => {
        consumptionForecastDeleteTriggerTimer = null;
        try {
            await postJson(insideHomeAssistant + '/trigger', {});
        } catch (err) {
            console.log(err);
        }
    }, CONSUMPTION_FORECAST_DELETE_TRIGGER_DELAY_MS);
}

// Aufklapp-Zustand von "Prognose im Detail" dauerhaft im Speicher halten (statt ihn beim Refresh aus
// dem alten DOM-Element abzulesen): Das Widget wird alle 30s komplett neu gebaut, und wenn dabei
// einmal kein <details> existiert (z.B. Prognose-Abruf kurz fehlgeschlagen/leer), ging der Zustand
// verloren und die Liste blieb danach zu.
let consumptionForecastDetailsOpen = false;

function buildCarConsumptionForecastDetails(labels, consumptionKwh, consumptionBasis, presenceForecast, simulatedHours = []) {
    const details = document.createElement('details');
    details.className = 'dashboardConsumptionForecast';
    details.open = consumptionForecastDetailsOpen;
    details.addEventListener('toggle', () => { consumptionForecastDetailsOpen = details.open; });
    const summary = document.createElement('summary');
    summary.textContent = `Prognose im Detail (${labels.length}h) anzeigen`;
    details.appendChild(summary);
    const uncertain = consumptionBasis && consumptionBasis !== 'ok';
    if (uncertain) {
        const note = document.createElement('p');
        note.className = 'dashboardConsumptionForecastNote';
        note.textContent = consumptionBasis === 'default'
            ? 'Noch keine Fahrhistorie (bzw. Akkukapazität nicht gesetzt) – die Prognose nutzt vorerst ein Standard-Fahrprofil und lernt in den nächsten Tagen aus dem tatsächlichen Ladeverlauf deines Autos dazu.'
            : 'Die Verbrauchsprognose basiert erst auf wenigen Tagen Historie und wird in den nächsten Tagen genauer.';
        details.appendChild(note);
    }
    const list = document.createElement('div');
    list.className = 'dashboardConsumptionForecastList';
    labels.forEach((label, i) => {
        const hourMs = new Date(label).getTime();
        const timeText = new Date(label).toLocaleString('de-DE', {weekday: 'short', hour: '2-digit', minute: '2-digit'}).replace('.', '');
        const marker = uncertain ? '~' : '';
        const state = presenceForecast ? mostLikelyPresenceState(presenceForecast.byLabel[label]) : null;
        const row = document.createElement('div');
        row.className = 'dashboardConsumptionForecastRow';
        if (state) {
            const dot = document.createElement('span');
            dot.className = 'dashboardChartLegendDot';
            dot.style.background = PRESENCE_STATE_COLORS[state.label];
            row.appendChild(dot);
        }
        const text = document.createElement('span');
        text.className = 'dashboardConsumptionForecastRowText';
        text.textContent = `${marker}${timeText}: ${consumptionKwh[i].toFixed(3)} kWh` + (state ? ` (${state.label})` : '') + (simulatedHours[i] ? ' – simuliert' : '');
        if (simulatedHours[i]) {
            // Siehe "Notnagel" in compute_car_presence_forecast (app.py): Platzhalter, keine vorhergesagte Fahrt.
            row.title = 'Simulierte Fahrt: Für einen Tag im Zeitraum ist keine Fahrstunde vorhergesagt. Damit der Optimierer den üblichen Tagesverbrauch nicht ignoriert, wird er (bei angeschnittenen Tagen anteilig) in die letzte Stunde des Zeitraums gelegt.';
        }
        row.appendChild(text);
        // Muelleimer-Icon: nagelt diese Stunde dauerhaft auf "abwesend, keine Fahrt" fest (siehe
        // deleteConsumptionForecast/_apply_manual_absence_overrides in app.py) - fuer eine einzelne
        // Stunde, in der der Nutzer weiss, dass die vorhergesagte Fahrt nicht stattfindet.
        const del = document.createElement('button');
        del.type = 'button';
        del.className = 'dashboardConsumptionForecastDelete';
        del.title = 'Verbrauch für diese Stunde löschen (Auto abwesend, keine Fahrt)';
        del.textContent = '🗑';
        del.addEventListener('click', async () => {
            del.disabled = true;
            try {
                const result = await postJson(insideHomeAssistant + '/dashboard/delete-consumption-forecast', {hourMs});
                if (result.status !== 'success') throw new Error(result.message || 'unbekannter Fehler');
                row.classList.add('dashboardConsumptionForecastRowDeleted');
                text.textContent = `${timeText}: 0.000 kWh (abwesend)`;
                if (state) {
                    const dot = row.querySelector('.dashboardChartLegendDot');
                    if (dot) dot.style.background = PRESENCE_STATE_COLORS.steht;
                }
                scheduleConsumptionForecastOptimizerTrigger();
            } catch (err) {
                console.log(err);
                del.disabled = false;
            }
        });
        row.appendChild(del);
        list.appendChild(row);
    });
    details.appendChild(list);
    return details;
}

// ============================================================================
// "Fahrt planen": Button unter "Ladestand Auto" oeffnet ein Popup, in dem der Nutzer eine
// zusaetzliche, noch nicht in der Anwesenheitshistorie steckende Fahrt ankuendigen kann (Abfahrt +
// gefahrene km). POST /dashboard/plan-trip rechnet das in kWh um (ueber die konfigurierte
// Fahrzeug-Verbrauchsangabe), ERSETZT die Anwesenheits-/Verbrauchsprognose fuer das entsprechende
// Abwesenheitsfenster (siehe _apply_planned_car_trips in app.py - einmalig, keine dauerhafte
// Aenderung des gelernten Fahrprofils) und stoesst danach dieselbe Optimierung wie "Optimierung
// anstoßen" an.
// ============================================================================

// Feste Kilometer-Stufen laut Vorgabe - grobe Abstufung reicht, eine exakte Kilometereingabe
// waere Praezision, die die anschliessende Umrechnung (Pauschal-Verbrauch, Pauschal-Dauer) ohnehin
// nicht hergibt.
const TRIP_PLAN_KM_OPTIONS = [20, 30, 50, 75, 100, 125, 150, 175, 200, 250, 300, 400, 500];

// Stuendliche Abfahrtszeiten fuer die naechsten 48h, beginnend bei der aktuellen (auf die volle
// Stunde abgerundeten) Stunde - dieselbe "Stunde 1 = jetzt"-Konvention wie beim Optimierer-Horizont.
function buildTripPlanDepartureOptions() {
    const start = new Date();
    start.setMinutes(0, 0, 0);
    const options = [];
    for (let i = 0; i < 48; i++) {
        const d = new Date(start.getTime() + i * 3600000);
        const label = d.toLocaleString('de-DE', {weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'}).replace(',', '');
        options.push({iso: d.toISOString(), label});
    }
    return options;
}

let openTripPlanOverlay = null;

function closeTripPlanModal() {
    if (openTripPlanOverlay) {
        openTripPlanOverlay.remove();
        openTripPlanOverlay = null;
        document.removeEventListener('keydown', handleTripPlanEscape);
    }
}

function handleTripPlanEscape(event) {
    if (event.key === 'Escape') closeTripPlanModal();
}

function openTripPlanModal() {
    closeTripPlanModal();

    const overlay = document.createElement('div');
    overlay.className = 'tripPlanOverlay';
    overlay.addEventListener('click', (event) => {
        if (event.target === overlay) closeTripPlanModal();
    });

    const modal = document.createElement('div');
    modal.className = 'tripPlanModal';
    overlay.appendChild(modal);

    const heading = document.createElement('h3');
    heading.textContent = 'Zusätzliche Fahrt einplanen';
    modal.appendChild(heading);

    const subtitle = document.createElement('p');
    subtitle.className = 'tripPlanSubtitle';
    subtitle.textContent = 'Shyft stellt sicher, dass dein Auto bis dahin so günstig wie möglich geladen wird.';
    modal.appendChild(subtitle);

    const departureField = document.createElement('div');
    departureField.className = 'tripPlanField';
    const departureLabel = document.createElement('label');
    departureLabel.textContent = 'Abfahrt um:';
    departureField.appendChild(departureLabel);
    const departureSelect = document.createElement('select');
    for (const {iso, label} of buildTripPlanDepartureOptions()) {
        const option = document.createElement('option');
        option.value = iso;
        option.textContent = label;
        departureSelect.appendChild(option);
    }
    departureField.appendChild(departureSelect);
    modal.appendChild(departureField);

    const kmField = document.createElement('div');
    kmField.className = 'tripPlanField';
    const kmLabel = document.createElement('label');
    kmLabel.textContent = 'Gefahrene Kilometer:';
    kmField.appendChild(kmLabel);
    const kmSelect = document.createElement('select');
    for (const km of TRIP_PLAN_KM_OPTIONS) {
        const option = document.createElement('option');
        option.value = km;
        option.textContent = `${km} km`;
        kmSelect.appendChild(option);
    }
    kmField.appendChild(kmSelect);
    modal.appendChild(kmField);

    const hint = document.createElement('p');
    hint.className = 'tripPlanHint';
    hint.textContent = 'Es dauert einige Minuten, bis ein neuer Ladeplan berechnet wird.';
    modal.appendChild(hint);

    const actions = document.createElement('div');
    actions.className = 'tripPlanActions';
    const cancelButton = document.createElement('button');
    cancelButton.type = 'button';
    cancelButton.className = 'tripPlanSecondaryButton';
    cancelButton.textContent = 'Abbrechen';
    cancelButton.addEventListener('click', closeTripPlanModal);
    const confirmButton = document.createElement('button');
    confirmButton.type = 'button';
    confirmButton.className = 'tripPlanPrimaryButton';
    confirmButton.textContent = 'Fahrt ergänzen';
    confirmButton.addEventListener('click', async () => {
        confirmButton.disabled = true;
        cancelButton.disabled = true;
        confirmButton.textContent = 'Wird übernommen...';
        try {
            const response = await fetch(insideHomeAssistant + '/dashboard/plan-trip', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({departureIso: departureSelect.value, km: Number(kmSelect.value)}),
            });
            const data = await response.json();
            closeTripPlanModal();
            // Dieselbe Rueckmeldungslogik wie der "Optimierung anstoßen"-Button (siehe trigger() in
            // index.html) - identische Antwortform, da planCarTrip() intern sync_site_data() aufruft.
            if (data['status'] === 'skipped') {
                alert('Noch kein eigener shyft-power-Account vorhanden. Bitte zuerst ein eigenes Gerät hinterlegen.');
            } else if (data['external_status'] === 401) {
                alert('Aufruf nicht erlaubt. Prüfe deinen shyft_access_key in der Konfiguration des Addons oder wende dich an info@shyft-power.com.');
            } else if (data['status'] === 'error') {
                alert('Fehler beim Senden der Daten: ' + (data['message'] || 'unbekannter Fehler') + '. Bitte wende dich an info@shyft-power.com.');
            } else {
                alert('Fahrt ergänzt. Optimierung angestoßen - das Ergebnis wird in einigen Minuten importiert.');
            }
            // Die Anwesenheits-/Verbrauchsprognose ist addon-seitig berechnet und beruecksichtigt die
            // neue Fahrt sofort (unabhaengig davon, wie lange der neue Optimierungslauf braucht) -
            // deshalb das Dashboard direkt neu laden, statt auf den naechsten periodischen Refresh zu warten.
            loadDashboard();
        } catch (err) {
            confirmButton.disabled = false;
            cancelButton.disabled = false;
            confirmButton.textContent = 'Fahrt ergänzen';
            alert('Fehler: ' + err);
        }
    });
    actions.appendChild(cancelButton);
    actions.appendChild(confirmButton);
    modal.appendChild(actions);

    document.body.appendChild(overlay);
    document.addEventListener('keydown', handleTripPlanEscape);
    openTripPlanOverlay = overlay;
}

function buildTripPlanButtonRow() {
    const row = document.createElement('div');
    row.className = 'tripPlanButtonRow';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'tripPlanButton';
    button.textContent = 'Fahrt planen';
    button.addEventListener('click', openTripPlanModal);
    row.appendChild(button);
    return row;
}

// ============================================================================
// Energiefluss-Widget: live-animierte Haus-Grafik oben auf dem Dashboard (siehe
// GET /dashboard/energy-flow, compute_energy_flow_data in app.py). Alle Icons sind selbst
// gezeichnete, einfache Flat-Shapes (Pfade/Formen direkt hier im Code) statt externer Grafiken -
// lizenzfrei per Konstruktion. Zeigt jedes Geraet nur, wenn es tatsaechlich als Integration
// ausgewaehlt ist (data.<gerät>.configured).
// ============================================================================

const SVG_NS = 'http://www.w3.org/2000/svg';

// Farbe des aktuellen Strompreises ueber dem Strommast im Energiefluss-Widget - dieselben Farben wie die Preisbaender
// im Strompreis-Chart (guenstig = Akzent/gruen, mittel = grau, teuer = rot); die Einstufung kommt vom Backend
// (priceLevel, dieselben Schwellen wie der Chart). WICHTIG: als Inline-Style setzen - die CSS-Klasse
// .energyFlowLabel legt fill fest und ueberstimmt ein fill-Attribut (der Preis blieb deshalb immer dunkelblau).
function energyFlowPriceColor(level) {
    if (level === 'hoch') return 'var(--color-error)';
    if (level === 'niedrig') return 'var(--color-accent)';
    return 'var(--color-text-secondary)';
}

function svgEl(tag, attrs = {}, children = []) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [key, value] of Object.entries(attrs)) {
        if (value !== undefined && value !== null) el.setAttribute(key, value);
    }
    for (const child of children) {
        if (child) el.appendChild(child);
    }
    return el;
}

function formatKwValue(kw) {
    if (kw === null || kw === undefined) return '–';
    return kw.toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' kW';
}

// Unterhalb dieser Schwelle (kW, absolut) gilt eine Leitung als "kein nennenswerter Fluss" - sie
// bleibt als graue Leitung sichtbar, bekommt aber keine wandernden Punkte. Grid nutzt stattdessen
// die explizit gewuenschten 0.1 kW (siehe buildEnergyFlowWidget).
const FLOW_DOT_THRESHOLD_KW = 0.05;
let flowDotIdCounter = 0;

// Wanderungsdauer eines Punkts: logarithmisch schneller bei mehr kW, ohne harte Obergrenze bei
// kW selbst (nur die Dauer naehert sich einem praktischen Minimum an, damit es nie "hektisch"
// wirkt). 10 kW ist bewusst kein hartes Maximum, sondern nur ein Bezugspunkt der Kurve.
// Kalibriert auf FLOW_DOT_REFERENCE_LENGTH (siehe dort) - fuer eine Leitung anderer Laenge skaliert
// buildFlowDots diese Dauer proportional zur tatsaechlichen Pfadlaenge, damit die Punkte ueberall
// gleich schnell (px/s) wirken statt auf kurzen Leitungen (z.B. Haushaltsstrom) langsamer zu kriechen.
function flowDotDuration(kw) {
    const absKw = Math.abs(kw || 0);
    const minDuration = 1.1, maxDuration = 6.5;
    const duration = maxDuration / (1 + Math.log2(1 + absKw));
    return Math.max(minDuration, duration);
}

// Referenzlaenge (px, in SVG-Nutzereinheiten), auf die obige flowDotDuration-Kurve kalibriert ist -
// ungefaehr die typische Laenge einer Verbraucher-Zeile (busX bis Geraet). Siehe computePathLength.
const FLOW_DOT_REFERENCE_LENGTH = 100;

// Reine Geometrie-Berechnung der Gesamtlaenge eines Pfads, ohne dafuer ein <path>-Element ins DOM
// haengen zu muessen (SVGGeometryElement.getTotalLength() bräuchte das eigentlich nicht, ist aber
// je nach Browser zuverlässiger mit einem tatsächlich angehängten Element) - deckt genau die drei
// Pfad-Formen ab, die in diesem Widget je an buildFlowDots gehen: buildFlowPath (M + L, oder M+H+V),
// buildBusFlowPath (M+H+V+H) und die manuellen Spine-Pfade (M+V). Kein Bogen/Kurven-Support noetig,
// weil hier nie welche vorkommen.
function computePathLength(d) {
    const tokens = d.trim().split(/\s+/);
    let x = 0, y = 0, length = 0;
    for (let i = 0; i < tokens.length; i++) {
        const cmd = tokens[i];
        if (cmd === 'M' || cmd === 'L') {
            const [nx, ny] = tokens[++i].split(',').map(Number);
            if (cmd === 'L') length += Math.hypot(nx - x, ny - y);
            x = nx; y = ny;
        } else if (cmd === 'H') {
            const nx = Number(tokens[++i]);
            length += Math.abs(nx - x);
            x = nx;
        } else if (cmd === 'V') {
            const ny = Number(tokens[++i]);
            length += Math.abs(ny - y);
            y = ny;
        }
    }
    return length;
}

// Gerade Verbindung (Netz/Batterie), oder ein rechtwinkliger Knick, falls y1 != y2.
function buildFlowPath(x1, y1, x2, y2) {
    if (y1 === y2) return `M ${x1},${y1} L ${x2},${y2}`;
    return `M ${x1},${y1} H ${x2} V ${y2}`;
}

// Ein gemeinsamer Strompfad "Haus -> Verbraucher" (busX), der sich dort erst auf die jeweilige
// Verbraucher-Reihe aufteilt - alle vier rechten Verbraucher (Waermepumpe/Wallbox/Sonstiges
// Geraet/Haushaltsstrom) gehen vom selben Hausaustrittspunkt ab und teilen sich denselben
// senkrechten Bus, statt dass z.B. die Waermepumpen-Linie quer durch das Wallbox-Icon liefe.
function buildBusFlowPath(x1, y1, busX, y2, x2) {
    return `M ${x1},${y1} H ${busX} V ${y2} H ${x2}`;
}

// Die Leitung selbst (grau, statisch, immer sichtbar sobald das Geraet konfiguriert ist - auch
// ohne Fluss, siehe buildFlowLineFromPath) plus, bei nennenswertem Fluss, 2 versetzt wandernde
// leuchtende Punkte per <animateMotion an <mpath>, die derselben Pfad-Geometrie folgen.
// reversed dreht die Laufrichtung um (Ende->Start statt Start->Ende), fuer z.B. Einspeisung
// Richtung Netz statt Bezug vom Netz.
function buildFlowDots(d, kw, {reversed = false, thresholdKw = FLOW_DOT_THRESHOLD_KW} = {}) {
    const g = svgEl('g');
    const pathId = 'efw-flow-path-' + (flowDotIdCounter++);
    const conduit = svgEl('path', {d, id: pathId, class: 'energyFlowConduit', fill: 'none'});
    g.appendChild(conduit);

    const absKw = Math.abs(kw || 0);
    if (absKw < thresholdKw) {
        return g;
    }

    // Auf die tatsaechliche Pfadlaenge skaliert (siehe FLOW_DOT_REFERENCE_LENGTH) - sonst legen die
    // Punkte auf einer kurzen Leitung (z.B. Haushaltsstrom) dieselbe Dauer wie auf einer langen
    // zurueck und wirken dadurch sichtbar langsamer, obwohl derselbe kW-Wert dieselbe Geschwindigkeit
    // (px/s) suggerieren sollte.
    const pathLength = computePathLength(d);
    const duration = Math.max(0.2, Math.min(20, flowDotDuration(kw) * (pathLength / FLOW_DOT_REFERENCE_LENGTH)));
    for (const offsetFraction of [0, 0.5]) {
        const dot = svgEl('circle', {r: 3.2, class: 'energyFlowDot'});
        const motion = svgEl('animateMotion', {
            dur: duration + 's',
            begin: (-offsetFraction * duration) + 's',
            repeatCount: 'indefinite',
            rotate: 'auto',
        });
        if (reversed) {
            motion.setAttribute('keyPoints', '1;0');
            motion.setAttribute('keyTimes', '0;1');
            motion.setAttribute('calcMode', 'linear');
        }
        motion.appendChild(svgEl('mpath', {href: '#' + pathId}));
        dot.appendChild(motion);
        g.appendChild(dot);
    }
    return g;
}

// Fehlt der Messwert (kw null/undefined, z.B. Sensor gerade nicht lesbar), bleibt die graue Leitung
// trotzdem stehen - nur ohne wandernde Punkte (buildFlowDots wertet null wie 0 kW). Sonst verschwaenden
// die Leitungen Wolke-Haus bzw. Haus-Batterie, sobald PV-/Batterie-Leistung kurz nicht verfuegbar ist.
function buildFlowLineFromPath(d, kw, options = {}) {
    return buildFlowDots(d, kw, options);
}

function buildFlowLine(x1, y1, x2, y2, kw, options = {}) {
    return buildFlowLineFromPath(buildFlowPath(x1, y1, x2, y2), kw, options);
}

// Baut eine horizontale Sammel-Zuleitung (ein Ast des Verbraucher-Bus, siehe buildEnergyFlowSvgMobile)
// fuer mehrere an einer Achse haengende Geraete, mit korrekt pro Abschnitt getrennter Animation:
// das haeuserseitige Segment bis zum naechstgelegenen Geraet traegt die kombinierte Last ALLER
// Geraete auf diesem Ast (die muessen es alle durchqueren), jedes weitere Segment danach nur noch
// die Last der noch nicht erreichten (weiter entfernten) Geraete. Ohne diese Aufteilung trug der
// GESAMTE Ast bis zum am weitesten entfernten Geraet die volle kombinierte Last - ist z.B. nur ein
// naeher liegendes Geraet aktiv, sah es so aus, als flösse auch zum weiter entfernten (ausgeschalteten)
// Geraet Strom (siehe Nutzer-Meldung: Fluss zur ausgeschalteten Waermepumpe, obwohl nur das Auto laedt).
function buildDeviceBusChain(startX, y, deviceXs, deviceKws) {
    const order = deviceXs.map((_, i) => i).sort((a, b) => Math.abs(deviceXs[a] - startX) - Math.abs(deviceXs[b] - startX));
    const elements = [];
    let fromX = startX;
    for (let rank = 0; rank < order.length; rank++) {
        const idx = order[rank];
        const remainingKw = order.slice(rank).reduce((sum, j) => sum + deviceKws[j], 0);
        const toX = deviceXs[idx];
        const segment = buildFlowLineFromPath(`M ${fromX},${y} H ${toX}`, remainingKw, {thresholdKw: 0.1});
        if (segment) elements.push(segment);
        fromX = toX;
    }
    return elements;
}

// Echte Fotos/Illustrationen des Nutzers (shyft-power.com) statt selbst gezeichneter Formen -
// siehe www/assets/. Nur die animierten Stromfluss-Linien selbst (buildFlowLine & Co., weiter
// unten) sind weiterhin eigenes SVG, plus die drei Icons, fuer die keine Bild-Assets existieren
// (Stecker/Blitz/Sonne-Mond).
function buildFlowImage(href, cx, cy, naturalW, naturalH, targetW) {
    const targetH = targetW * (naturalH / naturalW);
    return svgEl('image', {href, x: cx - targetW / 2, y: cy - targetH / 2, width: targetW, height: targetH});
}

// Die Hausbilder haben links einen eigenen Strommasten samt Frei-/Erdleitung eingezeichnet - der
// laesst sich nicht animieren (ist Teil des Fotos). Blendet ihn per clipPath aus, damit
// stattdessen der eigene, animierbare buildPylonIcon links davor Platz hat. Geschnitten wird von
// links UND von oben (die Freileitung reicht schraeg nach oben weiter nach rechts als der
// Mast-Pfosten selbst) - beides faellt in den Bildbereich oberhalb/links vom Haus, das Haus selbst
// beginnt (Dach/First) erst weiter unten/rechts und bleibt dadurch unangetastet.
let houseClipIdCounter = 0;
function buildCroppedHouseImage(href, naturalW, naturalH, cropLeftFraction, cropTopFraction, x, y, visibleW) {
    const fullW = visibleW / (1 - cropLeftFraction);
    const fullH = fullW * (naturalH / naturalW);
    const cropTopPx = fullH * cropTopFraction;
    const imgX = x - fullW * cropLeftFraction;
    const imgY = y - cropTopPx;
    const visibleH = fullH - cropTopPx;
    // Eindeutige ID pro Aufruf (statt eines fest verdrahteten Strings) - buildEnergyFlowWidget baut
    // Desktop- UND Mobil-<svg> gleichzeitig in dasselbe Dokument (siehe dort), ein hart codierter Id
    // waere dort doppelt vergeben. Bei doppelter ID loest der Browser url(#...) auf DAS GESAMTE
    // Dokument bezogen auf, nicht pro <svg> - das Mobil-Hausbild haette dann faelschlich den
    // Zuschnitt des Desktop-Layouts benutzt (andere Koordinaten/Groesse) und der eigentlich
    // ausgeblendete Mast waere wieder sichtbar geworden.
    const clipId = 'efw-house-clip-' + (houseClipIdCounter++);
    const g = svgEl('g');
    const defs = svgEl('defs');
    const clip = svgEl('clipPath', {id: clipId});
    clip.appendChild(svgEl('rect', {x, y, width: visibleW, height: visibleH}));
    defs.appendChild(clip);
    g.appendChild(defs);
    g.appendChild(svgEl('image', {href, x: imgX, y: imgY, width: fullW, height: fullH, 'clip-path': `url(#${clipId})`}));
    return {group: g, height: visibleH};
}

function buildGroundShadow(cx, cy, rx, ry) {
    return svgEl('ellipse', {cx, cy, rx, ry, fill: 'rgba(20, 30, 20, 0.16)'});
}

// Eigener, animierbarer Strommast (statt des im Hausbild eingezeichneten) - siehe buildCroppedHouseImage.
function buildPylonIcon(cx, cy) {
    const g = svgEl('g');
    g.appendChild(buildGroundShadow(cx, cy + 42, 26, 7));
    const lines = svgEl('g', {stroke: 'var(--flow-metal-dark)', 'stroke-width': 2.2, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round'});
    lines.appendChild(svgEl('path', {d: `M ${cx - 20},${cy + 40} L ${cx - 4},${cy - 42} L ${cx + 4},${cy - 42} L ${cx + 20},${cy + 40}`}));
    for (const [yTop, yBot] of [[-42, -18], [-18, 8], [8, 34]]) {
        const wTop = 4 + (yTop + 42) / 82 * 16, wBot = 4 + (yBot + 42) / 82 * 16;
        lines.appendChild(svgEl('path', {d: `M ${cx - wTop},${cy + yTop} L ${cx + wBot},${cy + yBot} M ${cx + wTop},${cy + yTop} L ${cx - wBot},${cy + yBot}`}));
    }
    lines.appendChild(svgEl('line', {x1: cx - 26, y1: cy - 44, x2: cx + 26, y2: cy - 44}));
    g.appendChild(lines);
    for (const dx of [-26, 0, 26]) {
        g.appendChild(svgEl('circle', {cx: cx + dx, cy: cy - 44, r: 2.4, fill: 'var(--flow-metal-light)', stroke: 'var(--flow-metal-dark)', 'stroke-width': 1}));
    }
    return g;
}

function formatTemp(value) {
    if (value === null || value === undefined) return '–';
    return value.toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' °C';
}

// Die Batterie-Bilder existieren nur in 5 festen Stufen - auf die naeheste runden statt zu interpolieren.
const BATTERY_IMAGE_BUCKETS = [
    {soc: 10, href: 'assets/battery-10.jpg'},
    {soc: 40, href: 'assets/battery-40.jpg'},
    {soc: 60, href: 'assets/battery-60.png'},
    {soc: 80, href: 'assets/battery-80.png'},
    {soc: 100, href: 'assets/battery-100.png'},
];

function batteryImageFor(socPercent) {
    const soc = socPercent ?? 0;
    return BATTERY_IMAGE_BUCKETS.reduce((closest, b) => Math.abs(b.soc - soc) < Math.abs(closest.soc - soc) ? b : closest).href;
}

// Welche Hausgrafik gezeigt wird, haengt nur davon ab, ob PV bzw. Batterie konfiguriert sind (die
// beiden sind direkt im Bild eingezeichnet) - Auto/Waermepumpe/Sonstiges erscheinen nie im
// Hausbild selbst, sondern als eigene Bilder/Icons daneben.
function houseImageFor(data) {
    const pv = !!(data.pv && data.pv.configured);
    const battery = !!(data.battery && data.battery.configured);
    if (pv && battery) return {href: 'assets/house-pv-battery.jpg', w: 1296, h: 810};
    if (pv) return {href: 'assets/house-pv.jpg', w: 962, h: 598};
    return {href: 'assets/house-none.png', w: 962, h: 598};
}

// scale 2.4 bringt die Groesse in etwa auf Augenhoehe mit den anderen Verbraucher-Icons (Bilder,
// 80-130px Zielbreite) - das schematisch gezeichnete Steckersymbol wirkte vorher winzig daneben.
function buildPlugIcon(cx, cy, on, scale = 2.4) {
    // Feste (nicht theme-abhaengige) Farbe fuer den Aus-Zustand - das Widget bleibt immer hell
    // (siehe .energyFlowWidget), var(--color-text-secondary) waere im Dark Mode zu blass dafuer.
    const color = on ? 'var(--color-accent)' : '#8b95ab';
    const g = svgEl('g', {opacity: on ? 1 : 0.45, transform: `translate(${cx},${cy}) scale(${scale}) translate(${-cx},${-cy})`});
    g.appendChild(svgEl('rect', {x: cx - 11, y: cy - 12, width: 22, height: 20, rx: 6, fill: 'var(--flow-metal-light)', stroke: color, 'stroke-width': 2}));
    for (const dx of [-4, 4]) {
        g.appendChild(svgEl('circle', {cx: cx + dx, cy: cy - 4, r: 1.8, fill: color}));
    }
    g.appendChild(svgEl('path', {d: `M ${cx},${cy + 8} q 0,10 8,10`, stroke: color, 'stroke-width': 2.5, fill: 'none', 'stroke-linecap': 'round'}));
    return g;
}

function buildLightningIcon(cx, cy) {
    return svgEl('path', {
        d: `M ${cx - 4},${cy - 12} L ${cx - 10},${cy + 2} L ${cx - 2},${cy + 2} L ${cx - 6},${cy + 14} L ${cx + 10},${cy - 3} L ${cx + 2},${cy - 3} Z`,
        fill: 'var(--color-accent)', stroke: 'var(--flow-metal-dark)', 'stroke-width': 0.6, 'stroke-linejoin': 'round',
    });
}

// Himmels-Icon ueber dem Haus: bei klarem Himmel (oder wenn keine Wetterdaten vorliegen) die
// gezeichnete Sonne bzw. der Mond je nach Uhrzeit; sonst das Emoji des aktuellen open-meteo-
// Wettercodes (currentWeatherCode, gesetzt in loadDashboard - dieselbe Zuordnung wie der
// Wetter-Streifen, siehe weatherCodeemoji).
function renderSkyIcon(cx, cy) {
    const hour = new Date().getHours();
    const isDaytime = hour >= 6 && hour < 20;
    const code = currentWeatherCode;

    // 0 = klar, 1 = ueberwiegend klar -> weiterhin die gezeichnete Sonne/Mond (passt optisch besser
    // als ein Emoji und entspricht der bisherigen Darstellung)
    if (code === null || code === undefined || code === 0 || (isDaytime && code === 1)) {
        return renderDrawnSunOrMoon(cx, cy, isDaytime);
    }

    const g = svgEl('g');
    const text = svgEl('text', {
        x: cx, y: cy, 'text-anchor': 'middle', 'dominant-baseline': 'central', 'font-size': 46,
    });
    text.textContent = weatherCodeemoji(code) || (isDaytime ? '☀️' : '🌙');
    g.appendChild(text);
    return g;
}

function renderDrawnSunOrMoon(cx, cy, isDaytime) {
    const g = svgEl('g');
    if (isDaytime) {
        g.appendChild(svgEl('circle', {cx, cy, r: 20, fill: '#f4c542'}));
        for (let i = 0; i < 8; i++) {
            const angle = (i / 8) * 2 * Math.PI;
            const x1 = cx + Math.cos(angle) * 27, y1 = cy + Math.sin(angle) * 27;
            const x2 = cx + Math.cos(angle) * 35, y2 = cy + Math.sin(angle) * 35;
            g.appendChild(svgEl('line', {x1, y1, x2, y2, stroke: '#f4c542', 'stroke-width': 3, 'stroke-linecap': 'round'}));
        }
    } else {
        // Mond als zwei volle Kreise mit fill-rule evenodd (der kleinere, leicht nach rechts
        // versetzte Kreis "stanzt" die Sichel aus) - robuster als ein Zwei-Bogen-Pfad, bei dem der
        // zweite Radius kleiner als der halbe Punktabstand war (SVG skaliert einen zu kleinen
        // Bogenradius automatisch hoch, wodurch die Sichel vorher unsichtbar wurde)
        const R = 20, r = 15.5, offset = 10;
        g.appendChild(svgEl('path', {
            'fill-rule': 'evenodd',
            fill: '#c9d3e8',
            d: `M ${cx - R},${cy} a ${R} ${R} 0 1 0 ${2 * R} 0 a ${R} ${R} 0 1 0 ${-2 * R} 0 Z
                M ${cx + offset - r},${cy} a ${r} ${r} 0 1 0 ${2 * r} 0 a ${r} ${r} 0 1 0 ${-2 * r} 0 Z`,
        }));
        for (const [dx, dy] of [[31, -14], [40, 6], [26, 17]]) {
            g.appendChild(svgEl('circle', {cx: cx + dx, cy: cy + dy, r: 2, fill: '#c9d3e8'}));
        }
    }
    return g;
}

// Zeilenhoehe (px) von .energyFlowLabel (siehe index.html) - Basis fuer die vertikale Zentrierung
// mehrzeiliger Labels in buildEnergyFlowLabel. FLOW_LABEL_BASELINE_ADJUST gleicht aus, dass eine
// SVG-Text-y-Koordinate die Baseline meint, nicht die optische Mitte der Schrift (empirisch
// ermittelt, vorher schon so fuer die Batterie-Beschriftung verwendet).
const FLOW_LABEL_LINE_HEIGHT = 14;
// Der tatsaechliche Zeilenabstand ist 1.2em (siehe dy weiter unten) - 14 passt zur Desktop-Schrift
// (13px * 1.2 = 15.6, gerundet 14 als Kompromiss). Das Mobil-Layout hat eine deutlich groessere
// Schrift (25px, siehe .energyFlowLabel-Media-Query in index.html) und braucht deshalb ihren
// eigenen, groesseren Wert (25 * 1.2 = 30) - siehe buildEnergyFlowSvgMobile.
const MOBILE_FLOW_LABEL_LINE_HEIGHT = 30;
const FLOW_LABEL_BASELINE_ADJUST = 4;
// Gemeinsamer Abstand ueber der jeweiligen (horizontalen) Stromleitung fuer Grid- und
// Eigenverbrauchs-Beschriftung - beide Leitungen liegen auf derselben Hoehe (pylonCy === houseCy),
// mit demselben Gap landen ihre Labels dadurch auch auf derselben Hoehe.
const FLOW_LINE_LABEL_GAP = 24;

// Ein "(HH:MM)"- bzw. "(D.M. HH:MM)"-Zeitstempel-Suffix (siehe withStaleness/formatTimeHHMM - Datum
// wird ergaenzt, wenn der Zeitstempel nicht von heute ist) bricht auf eine eigene Zeile um, statt die
// Zeile beliebig lang werden zu lassen - sonst laufen laengere Werte (z.B. "Ladestand: 36 % (183 km)
// (28.8. 09:17)") ueber den verfuegbaren Platz neben dem Geraete-Icon hinaus. Eigene Funktion (statt
// nur Teil von buildEnergyFlowLabel), damit buildEnergyFlowSvgMobile die resultierende Zeilenzahl
// schon VOR dem eigentlichen Bauen kennt (siehe placeLabelBelow dort) - fuer die Restplatz-Berechnung
// unterhalb eines Geraete-Icons.
function wrapEnergyFlowLines(lines) {
    return lines.flatMap(line => {
        const match = /^(.*) (\((?:\d{1,2}\.\d{1,2}\.\s)?\d{2}:\d{2}\))$/.exec(line);
        return match ? [match[1], match[2]] : [line];
    });
}

function buildEnergyFlowLabel(x, centerY, lines, {anchor = 'start', noWrap = false, lineHeight = FLOW_LABEL_LINE_HEIGHT} = {}) {
    // noWrap ueberspringt das Umbrechen: fuer die vier reinen Leistungswerte an den Stromleitungen
    // (Grid/PV/Eigenverbrauch/Batterie) ist neben dem Wert genug Platz, dort soll der Zeitstempel in
    // derselben Zeile stehen statt darunter.
    const wrappedLines = noWrap ? lines : wrapEnergyFlowLines(lines);
    // centerY ist die Mitte der zugehoerigen Stromleitung (bzw. des Geraete-Icons auf ihr) - der
    // gesamte, ggf. mehrzeilige Textblock wird darum zentriert, statt centerY als Anker der ERSTEN
    // Zeile zu behandeln. Sonst haengt die sichtbare Hoehe eines Labels davon ab, ob es (z.B. durch
    // einen zusaetzlichen Zeitstempel bei veralteten Sensorwerten) ein- oder zweizeilig ist, und
    // zwei Labels an derselben Leitung/Hoehe koennten je nach Zeilenzahl unterschiedlich hoch
    // erscheinen. lineHeight muss zum tatsaechlichen Zeilenabstand passen (dy: 1.2em weiter unten,
    // also 1.2 * aktuelle .energyFlowLabel-Schriftgroesse) - der Default passt zur Desktop-Schrift
    // (13px), das Mobil-Layout ist deutlich groesser (18px) und muss deshalb einen groesseren Wert
    // uebergeben (siehe MOBILE_FLOW_LABEL_LINE_HEIGHT), sonst rutschen mehrzeilige Bloecke ineinander.
    const startY = centerY - ((wrappedLines.length - 1) * lineHeight) / 2 + FLOW_LABEL_BASELINE_ADJUST;
    const text = svgEl('text', {x, y: startY, 'text-anchor': anchor, class: 'energyFlowLabel'});
    // dy in em (relativ zur aktuellen Schriftgroesse) statt fest 14px - so bleibt der Zeilenabstand
    // korrekt, wenn .energyFlowLabel die Schriftgroesse per Media Query fuer mobile aendert (siehe
    // index.html), statt dass sich mehrzeilige Labels dann ueberlappen.
    wrappedLines.forEach((line, i) => {
        text.appendChild(svgEl('tspan', {x, dy: i === 0 ? 0 : '1.2em'}, [document.createTextNode(line)]));
    });
    return text;
}

// Schwellwerte (Minuten), ab denen ein Sensorwert im Widget als "veraltet" gilt und sein
// Zeitstempel eingeblendet wird - 1 Minute fuer die direkten Wechselrichter-Fluesse (Grid/
// Household/Battery/PV), 10 Minuten fuer alle uebrigen HA-Sensorwerte im Bild (Waermepumpe, Auto
// etc.). Werte, die nicht direkt aus HA kommen (z.B. der Strompreis), bekommen gar keinen
// Zeitstempel - dafuer withStaleness einfach nicht aufrufen.
const INVERTER_STALE_MINUTES = 1;
const OTHER_STALE_MINUTES = 10;

function isStale(updatedAtIso, thresholdMinutes) {
    if (!updatedAtIso) return false;
    const updatedAt = new Date(updatedAtIso);
    if (Number.isNaN(updatedAt.getTime())) return false;
    return (Date.now() - updatedAt.getTime()) / 60000 > thresholdMinutes;
}

function formatTimeHHMM(updatedAtIso) {
    const d = new Date(updatedAtIso);
    if (Number.isNaN(d.getTime())) return '';
    const time = d.toLocaleTimeString('de-DE', {hour: '2-digit', minute: '2-digit'});
    const now = new Date();
    const isToday = d.getFullYear() === now.getFullYear() && d.getMonth() === now.getMonth() && d.getDate() === now.getDate();
    if (isToday) return time;
    // Nicht vom heutigen Tag - Datum ergaenzen (z.B. "28.8. 17:01"), sonst wirkt ein alter
    // Zeitstempel wie einer von heute morgen frueh. de-DE haengt bei numeric/numeric bereits einen
    // Punkt an ("28.8."), daher hier kein zusaetzlicher davor.
    const date = d.toLocaleDateString('de-DE', {day: 'numeric', month: 'numeric'});
    return `${date} ${time}`;
}

// Haengt " (HH:MM)" an valueText an, wenn der zugehoerige HA-Sensor (updatedAtIso, siehe
// compute_energy_flow_data in app.py) aelter als thresholdMinutes ist - sonst valueText
// unveraendert.
function withStaleness(valueText, updatedAtIso, thresholdMinutes) {
    if (!isStale(updatedAtIso, thresholdMinutes)) return valueText;
    return `${valueText} (${formatTimeHHMM(updatedAtIso)})`;
}

// Fluss-Groessen der vier "rechten"/"unteren" Verbraucher (Waermepumpe/Auto/Sonstiges Geraet/
// Haushaltsstrom) - von Desktop- UND Mobil-Layout gemeinsam genutzt (siehe buildEnergyFlowSvgDesktop/
// buildEnergyFlowWidgetMobile), da beide dieselbe Logik brauchen, nur mit unterschiedlicher Geometrie.
// Mit aktivem Heizstab (data.heatpump.isRod, siehe compute_energy_flow_data) zeigt das Dashboard an der Stelle der Waermepumpe den Heizstab.
function heatDeviceImage(data) {
    return data.heatpump && data.heatpump.isRod ? 'assets/heating-rod.svg' : 'assets/heatpump.jpg';
}
function heatDeviceName(data) {
    return data.heatpump && data.heatpump.isRod ? 'Heizstab' : 'Wärmepumpe';
}

// Waermepumpen-Icon mit drehendem Rotor: das JPG zeigt den Rotor starr hinter den Gitterringen. Darueber wird das Luftgitter
// (dunkle Flaeche, drei Fluegel, weisse Ringe) als SVG nachgezeichnet; die Fluegel drehen sich langsam, solange die
// Waermepumpe an ist. Alle Masse in Pixeln des Originalbilds (heatpump.jpg, 499x492; Gitter-Mitte 151,5/176). Der Heizstab hat
// keinen Rotor und bleibt ein einfaches Bild.
const HEATPUMP_IMG_W = 499, HEATPUMP_IMG_H = 492;
const HEATPUMP_FAN_CENTER = [151.5, 176];
const HEATPUMP_FAN_RING_RX = [20.5, 34.5, 48.5, 62.5, 77, 91];
const HEATPUMP_FAN_RING_RY = [26.5, 43.5, 60.5, 78.5, 95.5, 112.5];
const HEATPUMP_ROTOR_SECONDS = 6;
const HEATPUMP_BLADE_PATH = 'M 0,-10 C -38,-25 -52,-62 -34,-84 C -18,-96 24,-90 40,-68 C 50,-50 28,-22 0,-10 Z';

function buildHeatpumpImage(data, cx, cy, targetW) {
    if (data.heatpump && data.heatpump.isRod) return buildFlowImage(heatDeviceImage(data), cx, cy, HEATPUMP_IMG_W, HEATPUMP_IMG_H, targetW);
    const scale = targetW / HEATPUMP_IMG_W;
    const g = svgEl('g', {transform: `translate(${cx - targetW / 2} ${cy - (HEATPUMP_IMG_H * scale) / 2}) scale(${scale})`});
    g.appendChild(svgEl('image', {href: heatDeviceImage(data), x: 0, y: 0, width: HEATPUMP_IMG_W, height: HEATPUMP_IMG_H}));
    const [fanX, fanY] = HEATPUMP_FAN_CENTER;
    const outerRx = HEATPUMP_FAN_RING_RX[HEATPUMP_FAN_RING_RX.length - 1], outerRy = HEATPUMP_FAN_RING_RY[HEATPUMP_FAN_RING_RY.length - 1];
    g.appendChild(svgEl('ellipse', {cx: fanX, cy: fanY, rx: outerRx, ry: outerRy, fill: '#8f7f7f'}));
    // Der Rotor wird in Kreis-Koordinaten gezeichnet und per scale in die Ellipse (Blick schraeg von der Seite) gestaucht.
    const squash = HEATPUMP_FAN_RING_RY[0] / HEATPUMP_FAN_RING_RX[0];
    const rotorHolder = svgEl('g', {transform: `translate(${fanX} ${fanY}) scale(1 ${squash})`});
    const rotor = svgEl('g');
    if (data.heatpump && data.heatpump.on) {
        rotor.setAttribute('class', 'energyFlowRotorSpin');
        // Das Widget wird alle 30 s neu gebaut: die Startphase aus der Uhrzeit ableiten, damit die Drehung dabei nicht zurueckspringt.
        rotor.style.animationDuration = `${HEATPUMP_ROTOR_SECONDS}s`;
        rotor.style.animationDelay = `-${((Date.now() / 1000) % HEATPUMP_ROTOR_SECONDS).toFixed(2)}s`;
    }
    for (const angle of [0, 120, 240]) {
        rotor.appendChild(svgEl('path', {d: HEATPUMP_BLADE_PATH, transform: `rotate(${angle})`, fill: '#c2b8b7'}));
    }
    rotorHolder.appendChild(rotor);
    g.appendChild(rotorHolder);
    g.appendChild(svgEl('ellipse', {cx: fanX, cy: fanY, rx: HEATPUMP_FAN_RING_RX[0], ry: HEATPUMP_FAN_RING_RY[0], fill: '#c2b8b7'}));
    HEATPUMP_FAN_RING_RX.forEach((rx, i) => {
        g.appendChild(svgEl('ellipse', {cx: fanX, cy: fanY, rx, ry: HEATPUMP_FAN_RING_RY[i], fill: 'none', stroke: '#ffffff', 'stroke-width': 3}));
    });
    return g;
}

function computeEnergyFlowKw(data) {
    const heatpumpOn = !!(data.heatpump && data.heatpump.configured && data.heatpump.on);
    const carCharging = !!(data.car && data.car.configured && data.car.state === 'charging');
    const sonstigerOn = !!(data.sonstigerVerbraucher && data.sonstigerVerbraucher.configured && data.sonstigerVerbraucher.on);
    return {
        heatpumpOn,
        heatpumpFlowKw: heatpumpOn ? (data.heatpump.kw || 0.3) : 0,
        carCharging,
        carFlowKw: carCharging ? (data.car.chargingKw || 0.5) : 0,
        sonstigerOn,
        sonstigerFlowKw: sonstigerOn ? 0.3 : 0,
        householdFlowKw: (data.household && data.household.configured) ? (data.household.residualKw ?? 0.1) : 0,
    };
}

// Baut nur das eigentliche Desktop-<svg> (siehe buildEnergyFlowWidget fuer den gemeinsamen Wrapper
// mit dem Mobil-Pendant buildEnergyFlowWidgetMobile).
function buildEnergyFlowSvgDesktop(data) {
    // Breiter als hoch (statt quadratischer 940x560) - das Haus steht jetzt mittig, links bleibt
    // Platz fuer den Netz-Anschluss, rechts fuer die Verbraucher-Spalte samt ihrer (teils mehrzeiligen)
    // Labels, ohne dass beide Seiten sich in die Quere kommen.
    // VIEW_W von 1100 auf 1300 erhoeht (siehe auch der groessere busX->columnX-Abstand unten) - bei
    // 1100 ragten breitere Geraete-Icons (v.a. das 130px breite Auto-Bild) links in den senkrechten
    // Verbraucher-Bus hinein statt sichtbar rechts davon abgesetzt zu stehen.
    const VIEW_W = 1300, VIEW_H = 560;
    const svg = svgEl('svg', {viewBox: `0 0 ${VIEW_W} ${VIEW_H}`});

    // Haus: der im Bild eingezeichnete Strommast/die Leitung laesst sich nicht animieren - wird
    // per Crop ausgeblendet (siehe buildCroppedHouseImage), der eigene buildPylonIcon uebernimmt
    // seinen Platz links davor. PV und Batterie sind im Bild bereits eingezeichnet, Grid/PV/
    // Haushalt bekommen deshalb reine Text-Label statt einer eigenen Animations-Linie zum Haus.
    const house = houseImageFor(data);
    // Mast+Freileitung im Bild werden per Crop ausgeblendet: von links (entfernt Mast-Pfosten +
    // das gruene Erdkabel zum Zaehlerkasten) UND von oben (entfernt die schraeg nach oben
    // laufenden Freileitungen, die weiter nach rechts reichen als der Mast selbst) - eine einzelne
    // Ecke lässt sich mit einem Rechteck ausblenden, ohne das Haus selbst anzuschneiden, weil
    // Hausdach/-wand erst bei einer groesseren y-Koordinate (weiter unten) beginnen als die
    // Freileitungen enden.
    // Werte per Pixelanalyse des Originalbilds ermittelt (nicht mehr geschaetzt): Hauswand beginnt
    // bei ca. 43,6% Bildbreite, Dachfirst bei ca. 37% Bildhoehe - 0.40/0.28 lassen Mast, Freileitung
    // und Baum vollstaendig verschwinden, ohne das Haus selbst anzuschneiden (mit Sicherheitsabstand).
    const houseCropLeftFraction = 0.40, houseCropTopFraction = 0.28;
    const houseVisibleW = 230;
    // houseH vorab berechnet (dieselbe Formel wie in buildCroppedHouseImage) - wird gebraucht, um
    // das Haus auch vertikal zu zentrieren, bevor wir es platzieren (nicht erst danach, siehe
    // cropped.height weiter unten, die denselben Wert liefert).
    const houseFullW = houseVisibleW / (1 - houseCropLeftFraction);
    const houseFullH = houseFullW * (house.h / house.w);
    const houseH = houseFullH - houseFullH * houseCropTopFraction;
    // Haus mittig in der Grafik (horizontal UND vertikal) - alle anderen Elemente richten sich
    // relativ dazu aus (Sonne/Batterie senkrecht ueber/unter dem Haus-Mittelpunkt).
    const houseCx = VIEW_W / 2, houseCy = VIEW_H / 2;
    const houseX = houseCx - houseVisibleW / 2, houseY = houseCy - houseH / 2;
    const cropped = buildCroppedHouseImage(house.href, house.w, house.h, houseCropLeftFraction, houseCropTopFraction, houseX, houseY, houseVisibleW);
    svg.appendChild(cropped.group);

    // Deutlich mehr Abstand zum Haus als vorher, und groesser (siehe renderSkyIcon).
    const sunCy = houseY - 95;
    svg.appendChild(renderSkyIcon(houseCx, sunCy));

    // Fluss-Groessen der vier rechten Verbraucher vorab bestimmen (statt wie frueher erst weiter
    // unten, im jeweils eigenen Block) - der Trunk (Haus -> Knotenpunkt, siehe busX unten) braucht
    // sie schon fuer seine eigene, gemeinsame Punkte-Animation, bevor die einzelnen Zweige gezeichnet
    // werden.
    const {heatpumpFlowKw, carCharging, carFlowKw, sonstigerOn, sonstigerFlowKw, householdFlowKw} = computeEnergyFlowKw(data);

    if (data.grid && data.grid.configured) {
        const pylonCx = houseX - 135, pylonCy = houseCy;
        // Mast-Abstand zum Haus jetzt genauso gross wie Haus-Abstand zum Verbraucher-Knotenpunkt
        // (busX unten, ebenfalls 135) statt fest bei 90 - der ungenutzte linke Rand wird per
        // Crop aus dem viewBox entfernt (siehe svg.setAttribute weiter unten), die Grafik wird
        // dadurch insgesamt schmaler.
        svg.appendChild(buildPylonIcon(pylonCx, pylonCy));
        // Bagatellgrenze 0.1 kW (absolut): darunter bleibt die Leitung sichtbar, aber grau/inaktiv
        // statt einen kaum vorhandenen Fluss zu animieren.
        const line = buildFlowLine(pylonCx + 24, pylonCy, houseX, houseCy, data.grid.kw, {reversed: (data.grid.kw || 0) < 0, thresholdKw: 0.1});
        if (line) svg.appendChild(line);
        // Feste Farben statt der theme-abhaengigen --color-error/--color-text-secondary - das
        // Widget bleibt immer hell (siehe .energyFlowWidget), Dark-Mode-Toene waeren hier blass.
        const priceColor = energyFlowPriceColor(data.grid.priceLevel);
        const priceText = data.grid.priceCent !== null ? `${data.grid.priceCent.toLocaleString('de-DE')} Cent` : '';
        // kW-Wert mittig ueber der Leitung (horizontaler Fluss -> Beschriftung ueber der Leitung),
        // Mittelpunkt der Strecke Mast->Haus. Der Strompreis bleibt dagegen wie urspruenglich ueber
        // dem Mast selbst - er ist kein Leitungs-Fluesswert, sondern eine dem Mast zugeordnete
        // Zusatzinfo.
        const gridLabelX = (pylonCx + 24 + houseX) / 2;
        svg.appendChild(buildEnergyFlowLabel(gridLabelX, pylonCy - FLOW_LINE_LABEL_GAP, [withStaleness(formatKwValue(data.grid.kw), data.grid.updatedAt, INVERTER_STALE_MINUTES)], {anchor: 'middle', noWrap: true}));
        if (priceText) {
            // Kein Zeitstempel hier - der Strompreis kommt nicht direkt aus HA (siehe
            // _read_current_price_info in app.py), sondern aus dem shyft-Cache.
            svg.appendChild(svgEl('text', {x: pylonCx, y: pylonCy - 54, 'text-anchor': 'middle', class: 'energyFlowLabel', style: `fill:${priceColor}`}, [document.createTextNode(priceText)]));
        }
    }
    if (data.pv && data.pv.configured) {
        // Leitung Sonne/Mond -> Haus: wie bei allen anderen Fluessen bleibt sie (grau, ohne Punkte)
        // auch bei 0 kW sichtbar (siehe buildFlowLine/buildFlowDots) statt bei fehlendem PV-Ertrag
        // (z.B. nachts) ganz zu verschwinden. 45px Abstand unter sunCy, damit die Leitung nicht in
        // die Sonnenstrahlen bzw. den Mond hineinragt (aeusserer Radius dort ca. 35px).
        const pvLineTopY = sunCy + 45, pvLineBottomY = houseY;
        const pvLine = buildFlowLine(houseCx, pvLineTopY, houseCx, pvLineBottomY, data.pv.kw);
        if (pvLine) svg.appendChild(pvLine);
        const pvLineCenterY = (pvLineTopY + pvLineBottomY) / 2;
        svg.appendChild(buildEnergyFlowLabel(houseCx + 30, pvLineCenterY, [withStaleness(formatKwValue(data.pv.kw), data.pv.updatedAt, INVERTER_STALE_MINUTES)], {noWrap: true}));
    }

    if (data.battery && data.battery.configured) {
        // Unterhalb des Hauses statt daneben - sonst ueberschneidet sich die Linie mit dem
        // Verbraucher-Bus (siehe unten), der auf gleicher Hoehe vom Haus abgeht
        const batteryImgW = 42, batteryImgH = batteryImgW / 0.535;
        // Deutlich mehr Abstand zum Haus als vorher (60 statt 20).
        const batteryGap = 60;
        const batteryCx = houseCx, batteryCy = houseY + houseH + batteryGap + batteryImgH / 2;
        const batteryLineTopY = houseY + houseH, batteryLineBottomY = batteryCy - batteryImgH / 2 - 4;
        const line = buildFlowLine(houseCx, batteryLineTopY, batteryCx, batteryLineBottomY, data.battery.kw, {reversed: (data.battery.kw || 0) < 0});
        if (line) svg.appendChild(line);
        svg.appendChild(buildFlowImage(batteryImageFor(data.battery.soc), batteryCx, batteryCy, 240, 448, batteryImgW));
        // kW-Wert an der Leitung selbst (vertikal mittig darauf, wie Grid/PV/Eigenverbrauch) - der
        // Zeitstempel steht bei Bedarf daneben statt darunter (noWrap), hier ist genug Platz dafuer.
        const batteryLineCenterY = (batteryLineTopY + batteryLineBottomY) / 2;
        svg.appendChild(buildEnergyFlowLabel(batteryCx + batteryImgW / 2 + 10, batteryLineCenterY, [withStaleness(formatKwValue(data.battery.kw), data.battery.updatedAt, INVERTER_STALE_MINUTES)], {noWrap: true}));
        // SOC + Modus dagegen weiterhin neben dem Icon selbst (nicht an der Leitung) - das war schon
        // richtig so, nur der kW-Wert gehoert an die Leitung.
        const batterySocModeLines = [`${Math.round(data.battery.soc ?? 0)} %`];
        if (data.battery.mode) batterySocModeLines.push(data.battery.mode);
        svg.appendChild(buildEnergyFlowLabel(batteryCx + batteryImgW / 2 + 10, batteryCy, batterySocModeLines));
    }

    const houseRightX = houseX + houseVisibleW;
    // Gemeinsamer Bus "Haus -> Verbraucher": alle vier rechten Verbraucher gehen vom selben
    // Hausaustrittspunkt ab und teilen sich eine senkrechte Spalte (der "Trunk"), bevor sie zur
    // jeweiligen Reihe abzweigen - so laeuft z.B. die Waermepumpen-Leitung nicht quer durchs
    // Wallbox-Icon. Trunk kurz (Haus ist ja jetzt zentriert, direkt daneben), individuelle Leitungen
    // von busX bis dicht ans jeweilige Geraet-Icon heran entsprechend laenger.
    const busX = houseRightX + 135;
    // 110 statt vorher 30 - bei 30 ragte das 130px breite Auto-Bild (columnX +/-65) mit seiner
    // linken Haelfte in den senkrechten Bus (busX) hinein, statt sichtbar rechts davon abgesetzt zu
    // stehen. 110 laesst selbst dem breitesten Geraete-Icon (Auto) noch reichlich Abstand zur Leitung.
    const columnX = busX + 110;
    const consumerAnchorX = columnX - 10;
    // Reihen symmetrisch um houseCy verteilt (Hausmitte liegt jetzt zwischen den Reihen), statt
    // wie vorher alle unterhalb des - damals houseCy-nahen - Hausoberkante.
    const rowYHeatpump = houseCy - 180, rowYCar = houseCy - 60, rowYOther = houseCy + 60, rowYHousehold = houseCy + 180;
    const trunkTopY = Math.min(rowYHeatpump, rowYCar, rowYOther, rowYHousehold);
    const trunkBottomY = Math.max(rowYHeatpump, rowYCar, rowYOther, rowYHousehold);
    // Der Trunk (Haus -> Knotenpunkt -> obere/untere Haelfte des Verbraucher-Bus) bekommt jetzt
    // wieder eine eigene, durchgehende Punkte-Animation, statt komplett statisch/punktlos zu sein.
    // Anders als vorher NICHT mehr eine einzige Linie ueber die volle Bus-Hoehe (das erzwang eine
    // Fliessrichtung fuer alle vier Zweige gleichzeitig, obwohl die obere Haelfte "nach oben" und
    // die untere "nach unten" abzweigt) - stattdessen 3 Segmente, jedes mit seiner eigenen,
    // plausiblen Geschwindigkeit: der horizontale Hausaustritt (Summe aller aktiven Verbraucher),
    // sowie je ein Segment vom Knotenpunkt nach oben (Waermepumpe+Auto) bzw. nach unten
    // (Sonstiges+Haushaltsstrom).
    const trunkKw = heatpumpFlowKw + carFlowKw + sonstigerFlowKw + householdFlowKw;
    const trunkLine = buildFlowLineFromPath(buildFlowPath(houseRightX, houseCy, busX, houseCy), trunkKw, {thresholdKw: 0.1});
    if (trunkLine) svg.appendChild(trunkLine);
    // Jede Spine-Haelfte nochmal am naeheren der beiden Geraete geteilt (Auto/Sonstiges liegen
    // naeher an houseCy als Waermepumpe/Haushaltsstrom, siehe rowY*-Konstanten oben): das Segment
    // zwischen Knoten und dem naeheren Geraet traegt beide Lasten (beide muessen es durchqueren),
    // das Segment DANACH bis zum weiter entfernten Geraet nur noch dessen eigene Last. Vorher trug
    // die komplette Spine bis ganz nach oben/unten die kombinierte Last - lud z.B. gerade das Auto,
    // wanderten Punkte sichtbar bis auf Waermepumpen-Hoehe, obwohl die selbst 0 kW hatte (siehe
    // Nutzer-Meldung: "warum fliesst Strom zur ausgeschalteten Waermepumpe").
    const upperNearSpineKw = heatpumpFlowKw + carFlowKw;
    const upperNearSpine = buildFlowLineFromPath(`M ${busX},${houseCy} V ${rowYCar}`, upperNearSpineKw, {thresholdKw: 0.1});
    if (upperNearSpine) svg.appendChild(upperNearSpine);
    const upperFarSpine = buildFlowLineFromPath(`M ${busX},${rowYCar} V ${trunkTopY}`, heatpumpFlowKw, {thresholdKw: 0.1});
    if (upperFarSpine) svg.appendChild(upperFarSpine);
    const lowerNearSpineKw = sonstigerFlowKw + householdFlowKw;
    const lowerNearSpine = buildFlowLineFromPath(`M ${busX},${houseCy} V ${rowYOther}`, lowerNearSpineKw, {thresholdKw: 0.1});
    if (lowerNearSpine) svg.appendChild(lowerNearSpine);
    const lowerFarSpine = buildFlowLineFromPath(`M ${busX},${rowYOther} V ${trunkBottomY}`, householdFlowKw, {thresholdKw: 0.1});
    if (lowerFarSpine) svg.appendChild(lowerFarSpine);
    // Der Haushaltsstrom-Wert (Gesamt-Hausverbrauch) gehoert auf diesen Trunk, nicht auf den
    // separaten Zweig unten - dort steht ohnehin nur der Rest-Anteil (residualKw), der die
    // Wallbox-/Waermepumpen-Leistung schon herausrechnet.
    if (data.household && data.household.configured) {
        const trunkLabelX = (houseRightX + busX) / 2;
        // Gleicher Gap wie beim Grid-Label (FLOW_LINE_LABEL_GAP) - Grid- und Trunk-Leitung liegen auf
        // derselben Hoehe (houseCy === pylonCy), damit landen auch beide Beschriftungen auf derselben
        // Hoehe, statt (wie vorher) mit unterschiedlichen Offsets leicht versetzt zu wirken.
        svg.appendChild(buildEnergyFlowLabel(trunkLabelX, houseCy - FLOW_LINE_LABEL_GAP, [withStaleness(formatKwValue(data.household.kw), data.household.updatedAt, INVERTER_STALE_MINUTES)], {anchor: 'middle', noWrap: true}));
    }

    if (data.heatpump && data.heatpump.configured) {
        const rowY = rowYHeatpump;
        // Leitung immer sichtbar (grau, siehe buildFlowDots), Punkte nur wenn sie tatsaechlich
        // laeuft - sonst wirkt es so, als flösse Strom zu einem ausgeschalteten Geraet.
        const line = buildFlowLineFromPath(buildFlowPath(busX, rowY, consumerAnchorX, rowY), heatpumpFlowKw);
        if (line) svg.appendChild(line);
        svg.appendChild(buildHeatpumpImage(data, columnX, rowY, 80));
        const statusLines = [
            withStaleness(data.heatpump.on === null ? heatDeviceName(data) : (data.heatpump.on ? 'An' : 'Aus'), data.heatpump.updatedAt, OTHER_STALE_MINUTES),
            data.heatpump.targetTempC !== null ? `Soll (aktuell): ${formatTemp(data.heatpump.targetTempC)}` : null,
            !data.heatpump.isRod && data.indoorTemp && data.indoorTemp.configured && data.indoorTemp.tempC !== null ? withStaleness(`Ist: ${formatTemp(data.indoorTemp.tempC)}`, data.indoorTemp.updatedAt, OTHER_STALE_MINUTES) : null,
            data.heatpump.dhwTankTempC !== null ? `WW-Speicher: ${formatTemp(data.heatpump.dhwTankTempC)}` : null,
            (!data.heatpump.isRod && (data.heatpump.heatingOn !== null || data.heatpump.supplyTempC !== null))
                ? `Heizung: ${data.heatpump.heatingOn ? 'An' : 'Aus'}` + (data.heatpump.supplyTempC !== null ? ` (${formatTemp(data.heatpump.supplyTempC)})` : '')
                : null,
        ].filter(Boolean);
        // Vertikal mittig an der Leitung/dem Icon (rowY) statt an einem festen Offset - so bleibt die
        // Beschriftung auf Leitungshoehe, egal wie viele der optionalen statusLines gerade anfallen.
        // noWrap: true - im Desktop-Layout ist neben dem Wert genug Platz, der Zeitstempel (z.B. bei
        // "Ist: 22,4 °C (19:43)") soll in derselben Zeile stehen statt darunter (siehe noWrap-Kommentar
        // bei buildEnergyFlowLabel).
        svg.appendChild(buildEnergyFlowLabel(columnX + 46, rowY, statusLines, {noWrap: true}));
    }

    if (data.car && data.car.configured) {
        const rowY = rowYCar;
        const isAway = data.car.state === 'away' || data.car.state === 'home';
        const isCharging = carCharging;
        // Leitung immer sichtbar (auch "abwesend"), Punkte nur waehrend des Ladens.
        const line = buildFlowLineFromPath(buildFlowPath(busX, rowY, consumerAnchorX, rowY), carFlowKw);
        if (line) svg.appendChild(line);
        // Ein Bild pro Zustand (das "verbunden"-Bild zeigt Auto+Wallbox bereits zusammen) statt
        // zweier separater Icons - siehe ev-connected.jpg/ev-away.jpg
        const carImg = isAway ? {href: 'assets/ev-away.jpg', w: 356, h: 239} : {href: 'assets/ev-connected.jpg', w: 464, h: 229};
        const carTargetW = 130;
        svg.appendChild(buildFlowImage(carImg.href, columnX, rowY, carImg.w, carImg.h, carTargetW));
        const carLines = [];
        if (data.car.soc !== null) carLines.push(withStaleness(`Ladestand: ${Math.round(data.car.soc)} %` + (data.car.rangeKm !== null ? ` (${data.car.rangeKm} km)` : ''), data.car.updatedAt, OTHER_STALE_MINUTES));
        if (data.car.state === 'away') carLines.push('abwesend');
        else if (data.car.state === 'home') carLines.push('zu Hause');
        else if (data.car.state === 'charging') carLines.push(data.car.chargingKw != null ? `Lädt (${formatKwValue(data.car.chargingKw)})` : 'lädt');
        else if (data.car.state === 'connected') carLines.push('eingesteckt');
        const carLabel = buildEnergyFlowLabel(columnX + carTargetW / 2 + 10, rowY, carLines);
        svg.appendChild(carLabel);

        // "Fahrt planen" zentriert unter Auto-Icon + Beschriftung ZUSAMMEN (Nutzer-Vorgabe: nicht mehr
        // nur weiter unten beim "Ladestand Auto"-Chart, siehe .tripPlanButtonRow-Ausblendung fuer Desktop
        // in index.html). Anders als im Mobil-Layout (buildEnergyFlowSvgMobile) stehen Icon und
        // Beschriftung hier NEBENEINANDER statt uebereinander - die Textbreite der Beschriftung haengt
        // vom Inhalt ab (z.B. "abwesend" vs. "Lädt (3,7 kW)") und ist erst nach dem Anhaengen ans DOM per
        // getBBox() bekannt; kurz unsichtbar anhaengen, messen, wieder loesen (gleiches Muster wie der
        // abschliessende Zuschnitt in buildEnergyFlowSvgMobile).
        const carMeasureHost = document.createElement('div');
        carMeasureHost.style.cssText = 'position:absolute;visibility:hidden;width:0;height:0;overflow:hidden;';
        document.body.appendChild(carMeasureHost);
        carMeasureHost.appendChild(svg);
        const carLabelBox = carLabel.getBBox();
        document.body.removeChild(carMeasureHost);

        const carIconLeft = columnX - carTargetW / 2;
        const carIconBottom = rowY + (carTargetW * (carImg.h / carImg.w)) / 2;
        const carGroupCenterX = (carIconLeft + (carLabelBox.x + carLabelBox.width)) / 2;
        const carGroupBottomY = Math.max(carIconBottom, carLabelBox.y + carLabelBox.height);

        const tripPlanButtonW = 150, tripPlanButtonH = 34;
        const tripPlanFo = svgEl('foreignObject', {
            x: carGroupCenterX - tripPlanButtonW / 2, y: carGroupBottomY - 4, width: tripPlanButtonW, height: tripPlanButtonH,
        });
        const tripPlanFoDiv = document.createElement('div');
        tripPlanFoDiv.setAttribute('xmlns', 'http://www.w3.org/1999/xhtml');
        tripPlanFoDiv.style.cssText = 'width:100%;height:100%;display:flex;align-items:center;justify-content:center;';
        const tripPlanButton = document.createElement('button');
        tripPlanButton.type = 'button';
        tripPlanButton.textContent = 'Fahrt planen';
        // Eigene, ans SVG angepasste Groesse statt der normalen .tripPlanButton-Klasse (deren Schrift
        // waere bei diesem viewBox->Viewport-Massstab kaum lesbar, siehe Kommentar bei der Mobil-Variante).
        tripPlanButton.style.cssText = 'font-family:var(--font-body);background:var(--color-input-bg);' +
            'color:var(--color-text);border:1px solid var(--color-input-border);border-radius:6px;' +
            'padding:4px 10px;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap;';
        tripPlanButton.addEventListener('click', openTripPlanModal);
        tripPlanFoDiv.appendChild(tripPlanButton);
        tripPlanFo.appendChild(tripPlanFoDiv);
        svg.appendChild(tripPlanFo);
    }

    if (data.sonstigerVerbraucher && data.sonstigerVerbraucher.configured) {
        const rowY = rowYOther;
        const on = sonstigerOn;
        // Groesse des Stecker-Icons (siehe buildPlugIcon) - Leitungsende und Label-Start muessen
        // sich danach richten, sonst laufen beide ins vergroesserte Icon hinein statt daneben.
        const plugScale = 2.4, plugHalfWidth = 11 * plugScale;
        // Leitung immer sichtbar; kein Leistungssensor fuer "Sonstiger Verbraucher" vorgesehen (nur
        // an/aus) - fester Platzhalterwert nur fuer eine plausible Punkte-Geschwindigkeit, wenn an.
        const line = buildFlowLineFromPath(buildFlowPath(busX, rowY, columnX - plugHalfWidth - 6, rowY), sonstigerFlowKw);
        if (line) svg.appendChild(line);
        svg.appendChild(buildPlugIcon(columnX, rowY, on, plugScale));
        svg.appendChild(buildEnergyFlowLabel(columnX + plugHalfWidth + 10, rowY, ['Sonstiges Gerät']));
    }

    if (data.household && data.household.configured) {
        const rowY = rowYHousehold;
        const line = buildFlowLineFromPath(buildFlowPath(busX, rowY, consumerAnchorX, rowY), householdFlowKw);
        if (line) svg.appendChild(line);
        svg.appendChild(buildLightningIcon(columnX, rowY));
        svg.appendChild(buildEnergyFlowLabel(columnX + 24, rowY, ['Haushaltsstrom']));
    }

    // Ungenutzten linken Rand wegschneiden, der durch den naeher heranger ueckten Mast frei wurde
    // (siehe pylonCx oben) - verschiebt nur den viewBox-Ursprung nach rechts, alle Koordinaten
    // rechts davon (Haus, Bus, Verbraucher-Spalte) bleiben unveraendert gueltig.
    const viewCropLeft = Math.max(0, (houseX - 135) - 90);
    svg.setAttribute('viewBox', `${viewCropLeft} 0 ${VIEW_W - viewCropLeft} ${VIEW_H}`);

    return svg;
}

// Wie buildEnergyFlowLabel, aber fuer Labels, die UNTERHALB eines festen Punkts (Geraete-Icon) nach
// unten wachsen sollen, statt um eine Mitte zentriert zu werden - buildEnergyFlowLabel zentriert den
// gesamten (ggf. durch einen Zeitstempel umgebrochenen) Textblock um centerY, hier kennen wir aber
// erst den TOP-Punkt (Icon-Unterkante + Abstand) und wollen den Block von dort abwaerts wachsen
// lassen. Gibt zusaetzlich bottomY zurueck (fuer die dynamische viewBox-Hoehe des Mobil-Layouts,
// siehe buildEnergyFlowSvgMobile).
function placeLabelBelow(x, topY, lines, opts = {}) {
    const lineHeight = opts.lineHeight || FLOW_LABEL_LINE_HEIGHT;
    const wrapped = wrapEnergyFlowLines(lines);
    const centerY = topY + ((wrapped.length - 1) * lineHeight) / 2;
    const bottomY = topY + (wrapped.length - 1) * lineHeight + FLOW_LABEL_BASELINE_ADJUST + 8;
    return {el: buildEnergyFlowLabel(x, centerY, lines, opts), bottomY};
}

// Abstand (Mitte der untersten Zeile) einer Beschriftung ueber einer waagerechten Stromleitung im Mobil-Layout.
const MOBILE_FLOW_LINE_LABEL_GAP = 22;

// Wie placeLabelBelow, aber nach OBEN wachsend: die unterste Zeile steht immer im selben Abstand ueber der Leitung (lineY), ein
// zusaetzlicher Zeitstempel (zweite Zeile) schiebt den Textblock also nach oben statt die Leitung zu verdecken.
function placeLabelAbove(x, lineY, lines, opts = {}) {
    const lineHeight = opts.lineHeight || FLOW_LABEL_LINE_HEIGHT;
    const lineCount = wrapEnergyFlowLines(lines).length;
    const centerY = lineY - MOBILE_FLOW_LINE_LABEL_GAP - ((lineCount - 1) * lineHeight) / 2;
    return buildEnergyFlowLabel(x, centerY, lines, opts);
}

// Breite (SVG-Einheiten) eines Textes in der Mobil-Schrift (25px, siehe .energyFlowLabel-Media-Query) - vorab gemessen, um den Abstand von
// Mast/Batterie zum Haus an die Textbreite anzupassen. Ohne Layout (z.B. in Tests) eine grobe Schaetzung.
function measureEnergyFlowTextWidth(text, fontSizePx = 25) {
    const host = document.createElement('div');
    host.style.cssText = 'position:absolute;visibility:hidden;width:0;height:0;overflow:hidden;';
    const svg = svgEl('svg');
    const textEl = svgEl('text', {class: 'energyFlowLabel', style: `font-size:${fontSizePx}px`}, [document.createTextNode(text)]);
    svg.appendChild(textEl);
    host.appendChild(svg);
    document.body.appendChild(host);
    let width = 0;
    try {
        width = textEl.getBBox().width;
    } catch (err) {
        width = 0;
    }
    document.body.removeChild(host);
    return width || text.length * fontSizePx * 0.56;
}

// Mobil-Layout: schmaler und hochkant statt breit (buildEnergyFlowSvgDesktop), damit bei derselben
// Containerbreite mehr Bildschirmpixel pro SVG-Einheit zur Verfuegung stehen (= groesserer, lesbarer
// Text - siehe .energyFlowLabel-Media-Query in index.html) statt auf einem schmalen Screen unleserlich
// klein zu skalieren. Layout gegenueber Desktop gedreht: Batterie steht rechts neben dem Haus (dort,
// wo auf Desktop die Verbraucher-Spalte beginnt), Waermepumpe/Auto/Sonstiges Geraet/Haushaltsstrom
// stehen dafuer nebeneinander UNTER dem Haus (statt in einer Spalte rechts) - dadurch wird die Grafik
// insgesamt schmaler, ohne Geraete wegzulassen. Aktiv unter genau der Breite, ab der .energyFlowLabel
// per Media Query vergroessert wird (siehe .energyFlowSvgMobile/.energyFlowSvgDesktop in index.html).
function buildEnergyFlowSvgMobile(data) {
    // 1150 statt z.B. 640 - mit vier vollen Verbraucher-Labels nebeneinander (Waermepumpe/Auto/
    // Sonstiges Geraet/Haushaltsstrom) reicht ein schmaleres viewBox nicht: einzelne Zeilen wie
    // "Sonstiges Gerät" oder "eingesteckt" sind bei gut lesbarer Schriftgroesse (siehe
    // .energyFlowLabel-Media-Query) schon fuer sich genommen breiter als eine schmalere Spalte
    // erlauben wuerde. Ausserdem brauchen Mast/Batterie mehr Abstand zum Haus (siehe pylonCx/
    // batteryCx) und die Beschriftungen auf den horizontalen Leitungen (Grid/Batterie) mehr Luft,
    // sonst wirkt es zu eng. 1150 ist trotzdem noch etwas schmaler als das Desktop-Layout (1300).
    const VIEW_W = 1150;
    const svg = svgEl('svg');

    const house = houseImageFor(data);
    const houseCropLeftFraction = 0.40, houseCropTopFraction = 0.28;
    const houseVisibleW = 170;
    const houseFullW = houseVisibleW / (1 - houseCropLeftFraction);
    const houseFullH = houseFullW * (house.h / house.w);
    const houseH = houseFullH - houseFullH * houseCropTopFraction;
    const houseCx = VIEW_W / 2;
    const houseY = 160;
    const houseX = houseCx - houseVisibleW / 2;
    const houseCy = houseY + houseH / 2;
    const cropped = buildCroppedHouseImage(house.href, house.w, house.h, houseCropLeftFraction, houseCropTopFraction, houseX, houseY, houseVisibleW);
    svg.appendChild(cropped.group);

    const sunCy = houseY - 90;
    svg.appendChild(renderSkyIcon(houseCx, sunCy));

    const flows = computeEnergyFlowKw(data);

    if (data.pv && data.pv.configured) {
        const pvLineTopY = sunCy + 40, pvLineBottomY = houseY;
        const pvLine = buildFlowLine(houseCx, pvLineTopY, houseCx, pvLineBottomY, data.pv.kw);
        if (pvLine) svg.appendChild(pvLine);
        const pvLineCenterY = (pvLineTopY + pvLineBottomY) / 2;
        svg.appendChild(buildEnergyFlowLabel(houseCx + 26, pvLineCenterY, [withStaleness(formatKwValue(data.pv.kw), data.pv.updatedAt, INVERTER_STALE_MINUTES)], {noWrap: true}));
    }

    const houseRightX = houseX + houseVisibleW;

    // Waermepumpe/Auto/Sonstiges Geraet/Haushaltsstrom nebeneinander unter dem Haus - nur die
    // tatsaechlich konfigurierten, gleichmaessig ueber die Breite verteilt (dieselbe
    // configured-Pruefung wie im Desktop-Layout, nur andere Geometrie).
    const devices = [];
    if (data.heatpump && data.heatpump.configured) devices.push('heatpump');
    if (data.car && data.car.configured) devices.push('car');
    if (data.sonstigerVerbraucher && data.sonstigerVerbraucher.configured) devices.push('sonstiger');
    if (data.household && data.household.configured) devices.push('household');

    const trunkTopY = houseY + houseH;
    let contentBottomY = trunkTopY + 20;

    if (devices.length > 0) {
        // 75 statt 55 - der Trunk (Haus -> Verbraucher-Bus) traegt jetzt links die Beschriftung des
        // Gesamt-Hausverbrauchs (siehe unten) und braucht dafuer etwas mehr Hoehe.
        const busY = trunkTopY + 75;
        const rowY = busY + 80;
        const n = devices.length;
        const colXs = devices.map((_, i) => (VIEW_W / (n + 1)) * (i + 1));

        // Der waagerechte Verbraucher-Bus wird am Knotenpunkt (houseCx, wo der Trunk vom Haus
        // eintritt) in zwei Segmente geteilt - eine einzige durchgehende Linie liesse die Punkte auf
        // der Haelfte LINKS vom Knoten in die falsche Richtung laufen (der Strom fliesst vom Knoten
        // nach BEIDEN Seiten nach aussen, nicht quer durch). Jedes Segment startet am Knoten, die
        // Punkte laufen also nach aussen zum jeweiligen Geraet. Analog zum Desktop-upper-/lowerSpine.
        const branchKwByType = {heatpump: flows.heatpumpFlowKw, car: flows.carFlowKw, sonstiger: flows.sonstigerFlowKw, household: flows.householdFlowKw};
        const leftXs = [], leftKws = [], rightXs = [], rightKws = [];
        let leftKw = 0, rightKw = 0;
        devices.forEach((type, i) => {
            const kw = branchKwByType[type] || 0;
            if (colXs[i] <= houseCx) { leftXs.push(colXs[i]); leftKws.push(kw); leftKw += kw; }
            else { rightXs.push(colXs[i]); rightKws.push(kw); rightKw += kw; }
        });
        const trunkLine = buildFlowLineFromPath(buildFlowPath(houseCx, trunkTopY, houseCx, busY), leftKw + rightKw, {thresholdKw: 0.1});
        if (trunkLine) svg.appendChild(trunkLine);
        // Gesamt-Hausverbrauch (household.kw) links neben dem Trunk, vertikal mittig - wie im
        // Desktop-Layout gehoert er auf den Trunk, nicht auf den Haushaltsstrom-Zweig (dort steckt
        // nur der Rest-Anteil residualKw). Fehlte im Mobil-Layout bisher ganz.
        if (data.household && data.household.configured) {
            svg.appendChild(buildEnergyFlowLabel(houseCx - 14, (trunkTopY + busY) / 2, [withStaleness(formatKwValue(data.household.kw), data.household.updatedAt, INVERTER_STALE_MINUTES)], {anchor: 'end', noWrap: true}));
        }
        if (n > 1) {
            for (const el of buildDeviceBusChain(houseCx, busY, leftXs, leftKws)) svg.appendChild(el);
            for (const el of buildDeviceBusChain(houseCx, busY, rightXs, rightKws)) svg.appendChild(el);
        }

        // Nur die Icons stehen nebeneinander (wie gewuenscht) - das volle Detail je Geraet (wie auf
        // Desktop, keine gekuerzten Werte) passt bei bis zu 4 Spalten nicht OHNE Ueberlappung darunter
        // zentriert. Stattdessen wird die Detail-Liste weiter unten fuer jedes Geraet komplett
        // untereinander geschrieben (siehe deviceDetailBlocks) - dafuer ist ja, anders als in der
        // Breite, reichlich Platz nach unten vorhanden.
        const deviceDetailBlocks = [];

        devices.forEach((type, i) => {
            const colX = colXs[i];

            if (type === 'heatpump') {
                const iconHalfH = 35;
                const drop = buildFlowLineFromPath(`M ${colX},${busY} V ${rowY - iconHalfH}`, flows.heatpumpFlowKw);
                if (drop) svg.appendChild(drop);
                svg.appendChild(buildHeatpumpImage(data, colX, rowY, 70));
                deviceDetailBlocks.push({colX, type, lines: [
                    withStaleness(data.heatpump.on === null ? '–' : (data.heatpump.on ? 'An' : 'Aus'), data.heatpump.updatedAt, OTHER_STALE_MINUTES),
                    data.heatpump.targetTempC !== null ? `Soll (aktuell): ${formatTemp(data.heatpump.targetTempC)}` : null,
                    !data.heatpump.isRod && data.indoorTemp && data.indoorTemp.configured && data.indoorTemp.tempC !== null ? withStaleness(`Ist: ${formatTemp(data.indoorTemp.tempC)}`, data.indoorTemp.updatedAt, OTHER_STALE_MINUTES) : null,
                    // Label und Wert auf zwei Zeilen statt einer zu langen - "WW-Speicher: 36,5 °C"
                    // war bei der groesseren Mobil-Schrift die tatsaechlich breiteste Zeile im ganzen
                    // Block (breiter als "Wärmepumpe: An"), lief also trotz der Heizung-Aufteilung
                    // unten weiterhin in die Nachbarspalte.
                    data.heatpump.dhwTankTempC !== null ? 'WW-Speicher:' : null,
                    data.heatpump.dhwTankTempC !== null ? formatTemp(data.heatpump.dhwTankTempC) : null,
                    // Heizungsstatus und Vorlauftemperatur auf zwei Zeilen statt einer zu langen -
                    // "Heizung: An (45,2 °C)" lief bei der groesseren Mobil-Schrift leicht in die
                    // Nachbarspalte (dasselbe Problem wie zuvor bei Ladestand/Reichweite des Autos).
                    !data.heatpump.isRod && data.heatpump.heatingOn !== null ? `Heizung: ${data.heatpump.heatingOn ? 'An' : 'Aus'}` : null,
                    data.heatpump.supplyTempC !== null ? `(${formatTemp(data.heatpump.supplyTempC)})` : null,
                ].filter(Boolean)});
            } else if (type === 'car') {
                const iconHalfH = 38;
                const drop = buildFlowLineFromPath(`M ${colX},${busY} V ${rowY - iconHalfH}`, flows.carFlowKw);
                if (drop) svg.appendChild(drop);
                const isAway = data.car.state === 'away' || data.car.state === 'home';
                const carImg = isAway ? {href: 'assets/ev-away.jpg', w: 356, h: 239} : {href: 'assets/ev-connected.jpg', w: 464, h: 229};
                svg.appendChild(buildFlowImage(carImg.href, colX, rowY, carImg.w, carImg.h, 100));
                const carLines = [];
                // Ladestand und Reichweite auf zwei Zeilen statt einer langen - bei der ohnehin
                // schmalen Pro-Spalte-Breite im Mobil-Layout (bis zu 4 Geraete nebeneinander) lief
                // eine einzelne Zeile "Auto: Ladestand 55 % (183 km)" leicht in die Nachbarspalte.
                if (data.car.soc !== null) {
                    carLines.push(withStaleness(`Ladestand ${Math.round(data.car.soc)} %`, data.car.updatedAt, OTHER_STALE_MINUTES));
                    if (data.car.rangeKm !== null) carLines.push(`(${data.car.rangeKm} km)`);
                }
                if (data.car.state === 'away') carLines.push('abwesend');
                else if (data.car.state === 'home') carLines.push('zu Hause');
                else if (data.car.state === 'charging') carLines.push(data.car.chargingKw != null ? `Lädt (${formatKwValue(data.car.chargingKw)})` : 'lädt');
                else if (data.car.state === 'connected') carLines.push('eingesteckt');
                if (carLines.length === 0) carLines.push('–');
                deviceDetailBlocks.push({colX, type, lines: carLines});
            } else if (type === 'sonstiger') {
                const iconHalfH = 34;
                const plugScale = 1.9;
                const drop = buildFlowLineFromPath(`M ${colX},${busY} V ${rowY - iconHalfH}`, flows.sonstigerFlowKw);
                if (drop) svg.appendChild(drop);
                svg.appendChild(buildPlugIcon(colX, rowY, flows.sonstigerOn, plugScale));
                // "Sonstiges" statt "Sonstiges Gerät" - im Mobil-Layout etwas kuerzer, damit die
                // Zeile bei der groesseren Schrift nicht in die Nachbarspalte (Auto) laeuft; der
                // Geraetename selbst steht ohnehin schon im Konfigurations-/Ueberschriftenkontext.
                deviceDetailBlocks.push({colX, type, lines: [`Sonstiges: ${flows.sonstigerOn ? 'An' : 'Aus'}`]});
            } else if (type === 'household') {
                const iconHalfH = 16;
                const drop = buildFlowLineFromPath(`M ${colX},${busY} V ${rowY - iconHalfH}`, flows.householdFlowKw);
                if (drop) svg.appendChild(drop);
                svg.appendChild(buildLightningIcon(colX, rowY));
                deviceDetailBlocks.push({colX, type, lines: ['Haushaltsstrom']});
            }
        });

        // Jeder Block bleibt horizontal unter SEINEM EIGENEN Icon (colX) zentriert, statt alle am
        // selben linken Rand zu starten - sonst wirkt es z.B. so, als gehoerten die Wallbox-Werte zur
        // Waermepumpe, weil beide am selben x anfangen. Vertikal starten jetzt ALLE Bloecke an
        // derselben Hoehe (nicht mehr nacheinander gestapelt) - sonst rutscht z.B. der Auto-Block
        // immer weiter nach unten, nur weil die (laengere) Waermepumpen-Liste davor mehr Zeilen
        // brauchte. Kollisionsgefahr besteht trotzdem nicht: die Bloecke stehen ja bereits an
        // unterschiedlichem x (siehe oben).
        const detailBlocksTopY = rowY + 60;
        let carBlock = null;
        for (const {colX, type, lines} of deviceDetailBlocks) {
            const placed = placeLabelBelow(colX, detailBlocksTopY, lines, {anchor: 'middle', lineHeight: MOBILE_FLOW_LABEL_LINE_HEIGHT});
            svg.appendChild(placed.el);
            contentBottomY = Math.max(contentBottomY, placed.bottomY + 16);
            if (type === 'car') carBlock = {colX, bottomY: placed.bottomY};
        }

        // "Fahrt planen" direkt unter dem Auto-Icon/der Beschriftung statt weiter unten beim
        // "Ladestand Auto"-Chart (Nutzer-Feedback: dort war der Zusammenhang mit dem Auto nicht
        // sofort ersichtlich). foreignObject statt eines separaten HTML-Elements ausserhalb des SVG,
        // damit der Button automatisch an derselben X-Position wie das Auto-Icon bleibt, auch wenn
        // sich colX durch mehr/weniger konfigurierte Geraete verschiebt. Eigene, deutlich groessere
        // Schrift/Polsterung statt der normalen .tripPlanButton-Klasse: Inhalt eines foreignObject
        // wird vom selben viewBox->Viewport-Massstab wie der Rest des SVG herunterskaliert (bei
        // ca. 900 Einheiten Breite auf ca. 330 echte Pixel etwa Faktor 0,35) - normale 16px-Schrift
        // waere danach nur noch ca. 5-6 echte Pixel gross.
        if (carBlock) {
            const buttonW = 380, buttonH = 90;
            const fo = svgEl('foreignObject', {
                x: carBlock.colX - buttonW / 2, y: carBlock.bottomY + 16, width: buttonW, height: buttonH,
            });
            const foDiv = document.createElement('div');
            foDiv.setAttribute('xmlns', 'http://www.w3.org/1999/xhtml');
            foDiv.style.cssText = 'width:100%;height:100%;display:flex;align-items:center;justify-content:center;';
            const button = document.createElement('button');
            button.type = 'button';
            button.textContent = 'Fahrt planen';
            button.style.cssText = 'font-family:var(--font-body);background:var(--color-input-bg);' +
                'color:var(--color-text);border:2px solid var(--color-input-border);border-radius:12px;' +
                'padding:12px 24px;font-size:34px;font-weight:600;cursor:pointer;';
            button.addEventListener('click', openTripPlanModal);
            foDiv.appendChild(button);
            fo.appendChild(foDiv);
            svg.appendChild(fo);
            contentBottomY = Math.max(contentBottomY, carBlock.bottomY + 16 + buttonH + 10);
        }
    }

    // Huellkurve des bisher gezeichneten Inhalts. getBBox() braucht ein angehaengtes Element - kurz unsichtbar
    // ins DOM haengen, um die reale gezeichnete Breite zu messen, dann wieder entfernen.
    // Die animierten Fluss-Punkte (buildFlowDots, <animateMotion>) wandern kontinuierlich entlang
    // ihrer Leitung - ihre Position IN DIESEM MOMENT ist zufaellig (der zweite Punkt je Leitung
    // startet per negativem "begin" sogar schon in der Mitte seines Laufs) und darf die Zuschnitt-
    // Berechnung nicht verzerren, sonst haengt der Rand vom Animationsstand statt vom tatsaechlichen
    // Inhalt ab (Nutzer-Feedback: sehr grosser, wechselnder Rand auf einer Seite). Fuer die Messung
    // kurz ausblenden (getBBox() ignoriert display:none), danach sofort wieder sichtbar machen.
    const measureContentBox = () => {
        const measureHost = document.createElement('div');
        measureHost.style.cssText = 'position:absolute;visibility:hidden;width:0;height:0;overflow:hidden;';
        document.body.appendChild(measureHost);
        measureHost.appendChild(svg);
        const dots = svg.querySelectorAll('.energyFlowDot');
        for (const dot of dots) dot.style.display = 'none';
        const box = svg.getBBox();
        for (const dot of dots) dot.style.display = '';
        document.body.removeChild(measureHost);
        return box;
    };

    // Mast und Batterie stehen symmetrisch links/rechts vom Haus (Abstand sideDistance zur Hausmitte) und moeglichst weit aussen: so weit, dass
    // die breiteste Beschriftung (Batterie-Modus, z.B. "Maximize Self Consumption", einzeilig) noch in die Breite passt, die die uebrigen Inhalte
    // (Geraete unter dem Haus) ohnehin schon belegen. Mindestabstand, damit der kW-Wert ueber der Leitung zwischen Haus und Mast/Batterie Platz hat.
    const hasGrid = !!(data.grid && data.grid.configured);
    const hasBattery = !!(data.battery && data.battery.configured);
    const batteryImgW = 42, batteryImgH = batteryImgW / 0.535;
    if (hasGrid || hasBattery) {
        const batterySocModeLines = [`${Math.round((data.battery && data.battery.soc) ?? 0)} %`];
        if (hasBattery && data.battery.mode) batterySocModeLines.push(data.battery.mode);
        const sideHalfWidth = Math.max(60, batteryImgW / 2, ...(hasBattery ? batterySocModeLines.map(line => measureEnergyFlowTextWidth(line) / 2) : []));
        const contentBox = measureContentBox();
        const availableHalfSpan = Math.max(houseCx - contentBox.x, (contentBox.x + contentBox.width) - houseCx);
        const sideDistance = Math.min(420, Math.max(260, availableHalfSpan - sideHalfWidth));

        if (hasGrid) {
            // Mast: Haus-/Mast-Abstand symmetrisch zur Batterie (siehe sideDistance). Der Mast selbst ist ca. 90 breit inkl. Freileitung
            // (siehe buildPylonIcon) und reicht von cy-44 (oberste Freileitung) bis cy+42 (Fuss).
            const pylonCx = houseCx - sideDistance, pylonCy = houseCy;
            svg.appendChild(buildPylonIcon(pylonCx, pylonCy));
            const line = buildFlowLine(pylonCx + 24, pylonCy, houseX, houseCy, data.grid.kw, {reversed: (data.grid.kw || 0) < 0, thresholdKw: 0.1});
            if (line) svg.appendChild(line);
            const priceColor = energyFlowPriceColor(data.grid.priceLevel);
            const priceText = data.grid.priceCent !== null ? `${data.grid.priceCent.toLocaleString('de-DE')} Cent` : '';
            // kW-Wert mittig ueber der Leitung (ein-, mit Aktualisierungszeit zweizeilig), auf derselben Hoehe wie der Batterie-Wert.
            const gridLabelX = (pylonCx + 24 + houseX) / 2;
            svg.appendChild(placeLabelAbove(gridLabelX, houseCy, [withStaleness(formatKwValue(data.grid.kw), data.grid.updatedAt, INVERTER_STALE_MINUTES)], {anchor: 'middle', lineHeight: MOBILE_FLOW_LABEL_LINE_HEIGHT}));
            if (priceText) {
                svg.appendChild(svgEl('text', {x: pylonCx, y: pylonCy - 44 - 18, 'text-anchor': 'middle', class: 'energyFlowLabel', style: `fill:${priceColor}`}, [document.createTextNode(priceText)]));
            }
        }

        // Batterie rechts neben dem Haus (horizontaler Fluss, wie Grid links) statt wie auf Desktop darunter - dort unten stehen
        // stattdessen die vier Verbraucher nebeneinander.
        if (hasBattery) {
            const batteryCx = houseCx + sideDistance, batteryCy = houseCy;
            const batteryLineEndX = batteryCx - batteryImgW / 2 - 4;
            const line = buildFlowLine(houseRightX, houseCy, batteryLineEndX, houseCy, data.battery.kw, {reversed: (data.battery.kw || 0) < 0});
            if (line) svg.appendChild(line);
            svg.appendChild(buildFlowImage(batteryImageFor(data.battery.soc), batteryCx, batteryCy, 240, 448, batteryImgW));
            // kW-Wert mittig ueber der Leitung, SOC + Modus mit Abstand unterhalb des Icons (dort ist auf Mobil mehr Platz in der Breite als seitlich).
            svg.appendChild(placeLabelAbove((houseRightX + batteryLineEndX) / 2, houseCy, [withStaleness(formatKwValue(data.battery.kw), data.battery.updatedAt, INVERTER_STALE_MINUTES)], {anchor: 'middle', lineHeight: MOBILE_FLOW_LABEL_LINE_HEIGHT}));
            svg.appendChild(placeLabelBelow(batteryCx, batteryCy + batteryImgH / 2 + 30, batterySocModeLines, {anchor: 'middle', lineHeight: MOBILE_FLOW_LABEL_LINE_HEIGHT}).el);
        }
    }

    // Horizontal auf den tatsaechlich gezeichneten Inhalt zuschneiden (wie viewCropLeft im Desktop-
    // Layout, hier zusaetzlich auch rechts) - VIEW_W=1150 ist bewusst grosszuegig bemessen (siehe
    // Kommentar oben), aber je nach konfigurierten Geraeten bleibt links und/oder rechts ungenutzter
    // Rand. Ungenutzt liess das Widget auf schmalen Bildschirmen kleiner wirken, als der verfuegbare
    // Platz hergibt (Nutzer-Feedback).
    const contentBox = measureContentBox();
    const cropMargin = 32;
    // Symmetrisch um houseCx zuschneiden (nicht einfach die engste Huelle um den ganzen Inhalt) -
    // sonst waeren Haus/senkrechte Leitungen/Auto/Sonne nicht mittig, sobald z.B. der Mast samt
    // Preis-Beschriftung links weiter herausragt als die rechte Verbraucher-Spalte (Nutzer-Feedback:
    // linker Rand deutlich groesser als rechter). Der groessere der beiden Abstaende bestimmt die
    // halbe Breite - auf der kuerzeren Seite bleibt dafuer etwas mehr Luft als unbedingt noetig.
    const halfSpan = Math.max(houseCx - contentBox.x, (contentBox.x + contentBox.width) - houseCx) + cropMargin;
    const cropLeft = houseCx - halfSpan;
    const cropRight = houseCx + halfSpan;

    // Hoehe (anders als beim Desktop-Layout mit fester VIEW_H) dynamisch anhand des tatsaechlich
    // gezeichneten Inhalts - die Verbraucher-Labels unten sind unterschiedlich lang (bis zu 5 Zeilen
    // bei der Waermepumpe), eine feste Hoehe wuerde entweder abschneiden oder unnoetig viel Leerraum
    // lassen.
    svg.setAttribute('viewBox', `${cropLeft} 0 ${cropRight - cropLeft} ${contentBottomY}`);
    return svg;
}

// Baut BEIDE Layouts (Desktop + Mobil) und lässt CSS per @media-Breakpoint (siehe
// .energyFlowSvgDesktop/.energyFlowSvgMobile in index.html, dieselbe 600px-Grenze wie die
// vergroesserte .energyFlowLabel-Mobil-Schrift) entscheiden, welches sichtbar ist - robuster als ein
// JS-seitiger resize-Listener (funktioniert auch bei Rotation/Fenstergroessenaenderung ohne
// Nachbau-Aufruf) und aendert am periodischen Dashboard-Refresh (updateOrAppendDashboardWidget
// ersetzt einfach den ganzen .energyFlowWidget-Knoten) nichts.
function buildEnergyFlowWidget(data) {
    const wrapper = document.createElement('div');
    wrapper.className = 'energyFlowWidget dashboardChart';
    const desktopSvg = buildEnergyFlowSvgDesktop(data);
    desktopSvg.classList.add('energyFlowSvgDesktop');
    wrapper.appendChild(desktopSvg);
    const mobileSvg = buildEnergyFlowSvgMobile(data);
    mobileSvg.classList.add('energyFlowSvgMobile');
    wrapper.appendChild(mobileSvg);
    return wrapper;
}

// WMO-Wettercode -> Emoji (grobe Gruppen). Siehe open-meteo-Doku / pv_forecast.py.
function weatherCodeemoji(code) {
    if (code === null || code === undefined) return '';
    if (code === 0) return '☀️';                 // klar
    if (code === 1 || code === 2) return '🌤️'; // leicht bewölkt
    if (code === 3) return '☁️';                 // bedeckt
    if (code === 45 || code === 48) return '🌫️'; // Nebel
    if (code >= 51 && code <= 57) return '🌦️';   // Niesel
    if (code >= 61 && code <= 67) return '🌧️';   // Regen
    if (code >= 71 && code <= 77) return '🌨️';   // Schnee
    if (code >= 80 && code <= 82) return '🌦️';   // Regenschauer
    if (code === 85 || code === 86) return '🌨️'; // Schneeschauer
    if (code >= 95) return '⛈️';                 // Gewitter
    return '';
}

// Aktueller Wettercode (WMO) fuer "jetzt" - gesetzt in loadDashboard aus /dashboard/weather,
// gelesen von renderSkyIcon (Himmels-Icon ueber dem Haus im Energiefluss-Widget). null = unbekannt.
let currentWeatherCode = null;

function weatherCodeForNow(weather) {
    const datetimes = (weather && weather.datetimes) || [];
    const codes = (weather && weather.weatherCode) || [];
    const nowMs = Date.now();
    let best = null;
    for (let i = 0; i < datetimes.length; i++) {
        // Stunden-Bucket [datetimes[i], datetimes[i] + 1h): der, in den "jetzt" faellt
        if (datetimes[i] <= nowMs && nowMs < datetimes[i] + 3600 * 1000) {
            best = codes[i];
            break;
        }
    }
    return (best === undefined) ? null : best;
}

// Kompakter, horizontal scrollbarer Wetter-Streifen ueber dem PV-Chart (nur Addon-Anzeige,
// speist sich aus /dashboard/weather bzw. pv_forecast.py). Zeigt ab "jetzt" die naechsten Stunden.
function buildWeatherStrip(weather) {
    const datetimes = weather.datetimes || [];
    const codes = weather.weatherCode || [];
    const temps = weather.temperature || [];
    if (!datetimes.length || codes.every(c => c === null || c === undefined)) return null;
    const nowMs = Date.now();
    const wrap = document.createElement('div');
    wrap.className = 'weatherStrip';
    let shown = 0;
    for (let i = 0; i < datetimes.length && shown < 24; i++) {
        if (datetimes[i] < nowMs - 3600 * 1000) continue; // vergangene Stunden ueberspringen
        const cell = document.createElement('div');
        cell.className = 'weatherCell';
        const d = new Date(datetimes[i]);
        const hh = document.createElement('div');
        hh.className = 'weatherCellHour';
        hh.textContent = d.getHours() + ' Uhr';
        const ic = document.createElement('div');
        ic.className = 'weatherCellIcon';
        ic.textContent = weatherCodeemoji(codes[i]);
        const tp = document.createElement('div');
        tp.className = 'weatherCellTemp';
        tp.textContent = (temps[i] === null || temps[i] === undefined) ? '' : Math.round(temps[i]) + '°';
        cell.appendChild(hh);
        cell.appendChild(ic);
        cell.appendChild(tp);
        wrap.appendChild(cell);
        shown++;
    }
    return shown ? wrap : null;
}

// Entfernt so lange die letzte Kachel, bis der Streifen ohne Scrollen in seine Breite passt - muss
// NACH dem Einhaengen ins Dokument aufgerufen werden (vorher ist die Breite 0, nicht messbar). Statt
// z.B. per em-Rechnung vorab zu schaetzen, wie viele Kacheln passen (fehleranfaellig bei
// Schriftgroesse/Zoom), wird einfach so lange real gemessen/entfernt, bis kein Overflow mehr da ist -
// robust gegen jede Bildschirmbreite, ohne dass eine Kachel am Rand angeschnitten wirkt.
function trimWeatherStripToFit(strip) {
    while (strip.scrollWidth > strip.clientWidth && strip.lastElementChild) {
        strip.removeChild(strip.lastElementChild);
    }
}

// Kleiner Hinweis unter einem Dashboard-Chart (Widget-Element von buildLineChart/buildForecastActualChart).
// parts: Strings und/oder {text, sensorField} - letzteres wird ein Link, der zur Sensor-Zuordnung in den Einstellungen springt.
function appendChartHint(widgetEl, parts) {
    const hint = document.createElement('p');
    hint.className = 'chartHint';
    for (const part of parts) {
        if (typeof part === 'string') {
            hint.appendChild(document.createTextNode(part));
            continue;
        }
        const link = document.createElement('a');
        link.href = '#';
        link.className = 'systemHealthProblemLink';
        link.style.whiteSpace = 'normal';
        link.textContent = part.text;
        link.addEventListener('click', (event) => {
            event.preventDefault();
            scrollToIntegrationSection(sensorFieldSectionKey(part.sensorField), part.sensorField + VALUE_POSTFIX);
        });
        hint.appendChild(link);
    }
    widgetEl.appendChild(hint);
    return widgetEl;
}

// Warmwasser: Tank mind. 3 K unter der Untergrenze des Modells (hw_soc_min) -> die Prognose startet bei der Untergrenze, nicht beim Ist-Wert.
const DHW_HINT_MIN_DEVIATION_K = 3;
// Heizung: Raum mind. 0,2 K unter der Solltemperatur.
const HEATING_HINT_MIN_DEVIATION_K = 0.2;

function dhwHintParts(comparison) {
    const tank = comparison && comparison.liveTankTempC, min = comparison && comparison.hwSocMinC;
    if (typeof tank !== 'number' || typeof min !== 'number' || tank > min - DHW_HINT_MIN_DEVIATION_K) return null;
    return ['Stelle durch Einstellungen an der Wärmepumpe sicher, dass die ', {text: 'Mindesttemperatur', sensorField: 'heatpump_dhw_target_temp'}, ' immer eingehalten wird.'];
}

function heatingHintParts(comparison) {
    const indoor = comparison && comparison.liveIndoorTempC, target = comparison && comparison.liveTargetTempC;
    if (typeof indoor !== 'number' || typeof target !== 'number' || indoor > target - HEATING_HINT_MIN_DEVIATION_K) return null;
    return ['Wenn dein Gebäude in den nächsten Stunden nicht auf Solltemperatur aufheizt, ist die Heizkurve in den Einstellungen deiner Wärmepumpe zu niedrig eingestellt.'];
}

// Ersetzt (oder haengt beim allerersten Aufruf neu an) ein Dashboard-Widget anhand eines stabilen
// Schluessels, statt die gesamte #dashboardBody bei jedem Refresh neu aufzubauen (siehe Nutzer-
// Feedback: der 30-Sekunden-Hintergrund-Refresh liess vorher die ganze Seite "neu laden" - jedes
// Widget blitzte auf, die Scrollposition sprang zurueck). Nur der EINE betroffene Knoten wird
// ausgetauscht, Reihenfolge/Struktur der uebrigen Elemente bleiben unberuehrt.
// Dashboard-Widget -> Geraetekacheln (INTEGRATION_SECTIONS), aus denen es seine Daten bezieht. Nur Charts, die eindeutig
// zu Geraeten gehoeren; gemischte Ansichten (Energiefluss, Kosten, Verbrauch, Einsatzplan) werden nicht markiert.
const DEMO_CHART_INTEGRATION_KEYS = {
    pvLeistung: ['wechselrichter'],
    ladestandHeimspeicher: ['batterie'],
    ladestandAuto: ['auto'],
    raumtemperatur: ['raumtemperatur'],
    warmwasser: ['waermepumpe', 'heizstab'],
    sonstigesGeraet: ['sonstiger_verbraucher'],
};

// Demo-Chart: JEDE belegte Kachel des Widgets nutzt nur das Demo-Geraet (mind. eine davon) - sobald ein echtes
// Geraet beteiligt ist, zeigt der Chart echte Daten und bleibt unmarkiert.
function isDemoDashboardWidget(key) {
    const integrationKeys = DEMO_CHART_INTEGRATION_KEYS[key];
    if (!integrationKeys) return false;
    const mappings = (typeof configData !== 'undefined' && configData && configData['integrationMappings']) || {};
    let demoFound = false;
    for (const integrationKey of integrationKeys) {
        const ids = mappings[integrationKey] || [];
        if (ids.length === 0) continue;
        if (!isDemoSelection(ids)) return false;
        demoFound = true;
    }
    return demoFound;
}

// Schraeges "Demo"-Band in der oberen rechten Ecke des Diagrammbereichs plus leichte Abdunklung (siehe
// .dashboardChartContainer--demo in index.html). Das Band blockiert keine Mausereignisse ausser auf dem Schriftzug selbst
// (Hinweistext); Tooltips, Zoom und "Vergroessern" bleiben bedienbar.
function applyDemoChartMark(widgetEl, key) {
    if (!isDemoDashboardWidget(key)) return;
    const chartContainer = widgetEl.querySelector('.dashboardChartContainer') || widgetEl;
    chartContainer.classList.add('dashboardChartContainer--demo');
    chartContainer.appendChild(createDemoRibbon('Demodaten – so sieht es mit einem echten Gerät aus'));
}

// Das schraege "Demo"-Band selbst (Host-Element braucht position: relative, siehe .dashboardChartContainer / .einsatzplanCard).
function createDemoRibbon(hint) {
    const ribbonBox = document.createElement('div');
    ribbonBox.className = 'demoChartRibbon';
    const ribbonLabel = document.createElement('span');
    ribbonLabel.className = 'demoChartRibbonLabel';
    ribbonLabel.textContent = 'Demo';
    ribbonLabel.title = hint;
    ribbonBox.appendChild(ribbonLabel);
    return ribbonBox;
}

// Geraete-Charts, die nur erscheinen, wenn mindestens eine der genannten Geraetekacheln (INTEGRATION_SECTIONS) ein Geraet
// zugeordnet hat - ohne Auto kein "Ladestand Auto" usw. Ein UNVOLLSTAENDIG eingerichtetes Geraet zaehlt als zugeordnet: dann
// bleibt der Chart sichtbar (die fehlenden Angaben meldet die Statuskarte). Nicht aufgefuehrt: PV-Leistung, Energiefluss,
// Strompreis, Kosten/Verbrauch - die haengen nicht an einem einzelnen Geraet.
const DEVICE_CHART_REQUIRES_ANY = {
    ladestandAuto: ['auto'],
    ladestandHeimspeicher: ['batterie'],
    raumtemperatur: ['waermepumpe', 'raumtemperatur'],
    warmwasser: ['waermepumpe', 'heizstab'],
    sonstigesGeraet: ['sonstiger_verbraucher'],
};

function isDeviceChartRequired(key) {
    const requiredAny = DEVICE_CHART_REQUIRES_ANY[key];
    if (!requiredAny) return true;
    // Konfiguration noch nicht geladen (loadConfiguration() und loadDashboard() starten beim ersten Seitenaufruf parallel):
    // nichts ausblenden, sonst flackerten die Charts weg und wieder herein.
    const mappings = typeof configData !== 'undefined' && configData ? configData['integrationMappings'] : null;
    if (!mappings) return true;
    return requiredAny.some(integrationKey => (mappings[integrationKey] || []).length > 0);
}

function updateOrAppendDashboardWidget(container, key, newEl) {
    if (!isDeviceChartRequired(key)) {
        const stale = container.querySelector(`[data-dashboard-widget-key="${key}"]`);
        if (stale) stale.remove();
        return;
    }
    newEl.dataset.dashboardWidgetKey = key;
    applyDemoChartMark(newEl, key);
    const existing = container.querySelector(`[data-dashboard-widget-key="${key}"]`);
    if (existing) {
        existing.replaceWith(newEl);
    } else {
        // erstes Widget da: "Diagramme werden geladen ..." (siehe loadDashboard) ist nicht mehr noetig
        const loadingNotice = container.querySelector('.dashboardLoadingNotice');
        if (loadingNotice) loadingNotice.remove();
        container.appendChild(newEl);
    }
}

// Toleriert vereinzelte, kurze Ladefehler (z.B. ein einzelner verpasster 30s-Refresh-Tick) ohne
// sofort die alarmierende Fehlermeldung zu zeigen - erst DASHBOARD_CHART_LOAD_FAILURE_THRESHOLD
// aufeinanderfolgende Fehlschlaege gelten als echtes, anhaltendes Problem (Nutzer-Vorgabe: ein
// einzelner Fehlschlag ist nicht ungewoehnlich). Wird bei jedem erfolgreichen Laden zurueckgesetzt
// (siehe loadDashboard).
let dashboardChartLoadFailureCount = 0;
const DASHBOARD_CHART_LOAD_FAILURE_THRESHOLD = 3;

// immediate=true: der Erstaufbau hat seine automatischen Wiederholungen schon hinter sich (siehe loadDashboard) - dann sofort anzeigen,
// statt erneut auf DASHBOARD_CHART_LOAD_FAILURE_THRESHOLD Fehlschlaege zu warten.
function showDashboardChartLoadError(container, message, immediate = false) {
    dashboardChartLoadFailureCount++;
    if (!immediate && dashboardChartLoadFailureCount < DASHBOARD_CHART_LOAD_FAILURE_THRESHOLD) {
        console.log(`[Shyft] Dashboard-Chart-Laden fehlgeschlagen (Versuch ${dashboardChartLoadFailureCount}/${DASHBOARD_CHART_LOAD_FAILURE_THRESHOLD}), noch keine Anzeige: ${message}`);
        return;
    }
    container.innerHTML = '';
    const error = document.createElement('p');
    error.className = 'shyftActionsError';
    error.textContent = message;
    container.appendChild(error);
    const retryButton = document.createElement('button');
    retryButton.type = 'button';
    retryButton.textContent = 'Erneut versuchen';
    retryButton.addEventListener('click', () => {
        dashboardChartLoadFailureCount = 0;
        loadDashboard();
    });
    container.appendChild(retryButton);
}

// Hinweis "wird geladen" (neutral, kein Fehler) solange noch kein Widget steht - z.B. direkt nach dem Klick auf "Dashboard" oder wenn der
// Server (Home Assistant Ingress, frisch gestartetes Add-on) einige Sekunden zum Antworten braucht. Wird vom ersten angehaengten Widget entfernt
// (siehe updateOrAppendDashboardWidget).
function showDashboardLoadingNotice(container, text) {
    let notice = container.querySelector('.dashboardLoadingNotice');
    if (!notice) {
        container.querySelectorAll('.shyftActionsError').forEach(el => el.remove());
        notice = document.createElement('p');
        notice.className = 'shyftActionsEmpty dashboardLoadingNotice';
        container.appendChild(notice);
    }
    notice.textContent = text;
}

// Automatische Wiederholungen des allerersten Ladens (Pause vor dem 2., 3., ... Versuch) - erst danach gilt es als Fehler.
const DASHBOARD_INITIAL_LOAD_RETRY_DELAYS_MS = [2000, 4000, 8000, 15000];
let dashboardLoadInFlight = null;

// Baut/aktualisiert alle Dashboard-Widgets - sowohl beim ersten Seitenaufruf (container ist leer,
// jedes updateOrAppendDashboardWidget haengt einfach an) als auch bei jedem periodischen Refresh
// (siehe refreshDashboard unten): dann wird JEDES Widget einzeln an seinem bestehenden Platz
// ausgetauscht, ohne die Seite als Ganzes neu aufzubauen.
// Ein Aufruf zur Zeit: Klick auf den Tab, 30-s-Refresh und "Tab wieder sichtbar" koennen gleichzeitig laden - mehrere parallele (langsame) Aufrufe
// zaehlten sonst ihre Fehlschlaege zusammen und zeigten die Fehlermeldung, obwohl der naechste Versuch geklappt haette.
function loadDashboard() {
    if (!dashboardLoadInFlight) {
        dashboardLoadInFlight = loadDashboardImpl().finally(() => { dashboardLoadInFlight = null; });
    }
    return dashboardLoadInFlight;
}

async function loadDashboardImpl() {
    const container = document.getElementById('dashboardBody');
    if (!container) return;
    // Noch kein Widget (erster Aufruf): "wird geladen" zeigen und bei Fehlern automatisch wiederholen, statt sofort eine Fehlermeldung.
    const isInitialLoad = !container.querySelector('[data-dashboard-widget-key]');
    if (isInitialLoad) showDashboardLoadingNotice(container, 'Diagramme werden geladen …');
    try {
        let data;
        for (let attempt = 0; ; attempt++) {
            try {
                data = await getJson(insideHomeAssistant + '/dashboard/chart-data');
                break;
            } catch (err) {
                if (!isInitialLoad || attempt >= DASHBOARD_INITIAL_LOAD_RETRY_DELAYS_MS.length) throw err;
                console.log(`[Shyft] Dashboard-Daten noch nicht erreichbar (Versuch ${attempt + 1}), neuer Versuch in ${DASHBOARD_INITIAL_LOAD_RETRY_DELAYS_MS[attempt]} ms:`, err);
                showDashboardLoadingNotice(container, 'Diagramme werden geladen … (der Server antwortet gerade langsam, neuer Versuch)');
                await new Promise(resolve => setTimeout(resolve, DASHBOARD_INITIAL_LOAD_RETRY_DELAYS_MS[attempt]));
            }
        }
        if (data.status !== 'success') {
            if (isInitialLoad) {
                // Server antwortet, hat aber (noch) keine Daten - z.B. nach einer Neuinstallation vor der ersten Optimierung: Hinweis, kein Fehler.
                showDashboardLoadingNotice(container, data.message || 'Noch keine Diagrammdaten vorhanden.');
                return;
            }
            showDashboardChartLoadError(container, data.message || 'Diagrammdaten konnten nicht geladen werden.');
            return;
        }
        dashboardChartLoadFailureCount = 0;
        // Eine evtl. von einem vorherigen fehlgeschlagenen Ladeversuch (z.B. Addon-Neustart durch
        // auto_update) noch vorhandene Fehlermeldung entfernen - der Erfolgspfad hier unten baut die
        // Widgets nur einzeln per updateOrAppendDashboardWidget auf/aus (kein voller Container-Reset),
        // das kennt die Fehlermeldung nicht als eigenes Widget und liesse sie sonst dauerhaft stehen,
        // auch nachdem die Daten wieder da sind (Nutzer-Feedback).
        const staleError = container.querySelector('.shyftActionsError');
        if (staleError) staleError.remove();
        // Wetter zuerst holen: der aktuelle Wettercode fliesst ins Himmels-Icon des Energiefluss-
        // Widgets (renderSkyIcon) und wird weiter unten fuer den Wetter-Streifen wiederverwendet.
        let weather = null;
        try {
            const weatherResponse = await getJson(insideHomeAssistant + '/dashboard/weather');
            if (weatherResponse.status === 'success') {
                weather = weatherResponse;
                currentWeatherCode = weatherCodeForNow(weather);
            }
        } catch (err) {
            console.log(err);
        }
        let flowData = null;
        try {
            flowData = await getJson(insideHomeAssistant + '/dashboard/energy-flow');
            updateOrAppendDashboardWidget(container, 'energyFlow', buildEnergyFlowWidget(flowData));
        } catch (err) {
            // best-effort: ein fehlgeschlagenes Energiefluss-Widget darf die restlichen Charts nicht verhindern
            console.log(err);
        }
        // Beide ab 0 Uhr heute statt 'ab jetzt' (Nutzer-Vorgabe: Historie + Prognose statt nur
        // Prognose) - /dashboard/chart-data ankert labels/p_buy/temperature am gecachten
        // Optimierungslauf, nicht an Mitternacht, und schneidet Stunden vor 'jetzt' sogar explizit ab
        // (siehe dortigen "skip"-Kommentar). Eigene, an Mitternacht verankerte Endpunkte, best-effort
        // mit Rueckfall auf die alten (nur-Prognose-)Felder aus data.
        let strompreisLabels = data.labels, strompreisValues = data.p_buy, strompreisDashedFromIndex = null, spotPriceSource = null;
        try {
            const strompreisData = await getJson(insideHomeAssistant + '/dashboard/strompreis');
            if (strompreisData.status === 'success' && strompreisData.labels.length > 0) {
                if ((strompreisData.p_buy_quarters || []).length > 0) {
                    // Viertelstunden-Raster: der Strompreis-Chart zeigt die 15-Minuten-Preise (der Optimierer rechnet weiter stuendlich)
                    strompreisLabels = strompreisData.quarterLabels;
                    strompreisValues = strompreisData.p_buy_quarters;
                    strompreisDashedFromIndex = strompreisData.knownQuarters ?? null;
                } else {
                    strompreisLabels = strompreisData.labels;
                    strompreisValues = strompreisData.p_buy;
                    strompreisDashedFromIndex = strompreisData.knownHours ?? null;
                }
                spotPriceSource = strompreisData.source || null;
            }
        } catch (err) {
            console.log(err);
        }
        // Ist-Verbrauch in 5-Minuten-Schritten (best-effort, siehe /dashboard/usage-fine) - auch fuer die
        // optionale Stromverbrauch-Linie im Strompreis-Chart (Legenden-Eintrag, standardmaessig aus).
        let usageFinePoints = [], usageFineBinMs = 300000;
        try {
            const usageFine = await getJson(insideHomeAssistant + '/dashboard/usage-fine');
            if (usageFine.status === 'success') {
                usageFinePoints = usageFine.points.map(([t, v]) => [new Date(t).getTime(), v]);
                usageFineBinMs = (usageFine.binMinutes || 5) * 60000;
            }
        } catch (err) {
            console.log(err);
        }
        // Strombezug/Einspeisung (Bezug positiv, Einspeisung negativ) fuer die Netz-Linie im Strompreis-Chart
        let gridFinePoints = [];
        try {
            const gridFine = await getJson(insideHomeAssistant + '/dashboard/usage-fine?source=grid');
            if (gridFine.status === 'success') {
                gridFinePoints = gridFine.points.map(([t, v]) => [new Date(t).getTime(), v]);
            }
        } catch (err) {
            console.log(err);
        }
        // Demomodus: der Plan stammt aus den statischen Beispieldateien - dessen Netz-Prognose (praktisch 0 kW mit Rauschen) ist
        // erfunden und wuerde neben den echten Wechselrichter-Werten stehen. Dann nur die gemessene Netz-Linie zeigen (falls vorhanden).
        let strompreisAccountIsDemo = false;
        try {
            strompreisAccountIsDemo = !!(await getJson(insideHomeAssistant + '/account-status')).isDemo;
        } catch (err) {
            console.log(err);
        }
        // Rauschen unter 0,05 kW (Anzeige: "0.0") als 0 behandeln, damit die Linie nicht zwischen -0,002 und 0 zittert.
        const GRID_NOISE_KW = 0.05;
        const denoiseGrid = v => (Number.isFinite(v) && Math.abs(v) < GRID_NOISE_KW ? 0 : v);
        const gridPlanByHour = strompreisAccountIsDemo ? [] : (data.comparison_opt_grid_import || []);
        const buildStrompreisChart = () => {
            const showUsage = true;  // ob die Netzbezug-Kurve sichtbar ist, steuert die Legende (chartKey 'strompreis')
            let secondSeries = null;
            if (showUsage && strompreisLabels.length > 0 && (gridFinePoints.length > 0 || gridPlanByHour.length > 0)) {
                const labelMs = strompreisLabels.map(l => new Date(l).getTime());
                const lastFineMs = gridFinePoints.length ? gridFinePoints[gridFinePoints.length - 1][0] : -Infinity;
                const optByMs = new Map(strompreisAccountIsDemo ? [] : (data.comparison_labels || []).map((l, k) => [new Date(l).getTime(), denoiseGrid(gridPlanByHour[k])]));
                // Stundenwerte fuer Tooltip/Skalierung: Ist = Mittel der 5-Minuten-Schritte der Stunde (fuer die
                // laufende und vergangene Stunden), Prognose = Shyft-Plan fuer die Stunden danach.
                const slotMs = labelMs.length > 1 ? labelMs[1] - labelMs[0] : 3600000;  // Stunden- oder Viertelstunden-Raster
                const actual = labelMs.map(ms => {
                    const bins = gridFinePoints.filter(p => p[0] >= ms && p[0] < ms + slotMs);
                    return bins.length ? denoiseGrid(bins.reduce((a, p) => a + p[1], 0) / bins.length) : null;
                });
                // Der Optimierer-Plan ist stuendlich: im Viertelstunden-Raster gilt der Stundenwert fuer alle vier Viertelstunden.
                const optAt = ms => optByMs.get(ms - ms % 3600000);
                const forecast = labelMs.map((ms, k) => (actual[k] === null && ms > lastFineMs && Number.isFinite(optAt(ms)) ? optAt(ms) : null));
                secondSeries = {
                    label: 'Strombezug/Einspeisung', unit: 'kW', decimals: 1, color: 'var(--color-text-secondary)',
                    actual, forecast, fine: gridFinePoints.length >= 2 ? gridFinePoints.map(([t, v]) => [t, denoiseGrid(v)]) : null, binMs: usageFineBinMs, signed: true, minSpan: 1,
                };
            }
            return buildLineChart('Strompreis', 'Cent/kWh', strompreisLabels, strompreisValues, {
                chartKey: 'strompreis',
                curveLegend: true,
                primaryLabel: 'Strompreis',
                minSpan: 5,
                secondSeries,
            subtitle: 'Bezug',
            legendSuffix: spotPriceSource ? ' *)' : '',
            stepped: true,
            valueScale: 100,
            decimals: 0,
            // extremeThreshold/-Color: Nutzer-Vorgabe, sehr teure Stunden (>80 Cent) zusaetzlich
            // zum normalen "teuer"-Rot (>40 Cent) farblich abheben, statt gleich auszusehen.
            colorBands: {extremeThreshold: 80, extremeColor: '#8e24aa', highThreshold: 40, highColor: 'var(--color-error)', lowThreshold: 25, lowColor: 'var(--color-accent)', midColor: 'var(--color-text-secondary)'},
            // Nutzer-Vorgabe: alle veroeffentlichten Boersenwerte durchgezogen zeichnen (auch in der
            // Zukunft - die sind bekannt, keine Prognose), erst danach gestrichelt.
            dashedFromIndex: strompreisDashedFromIndex,
        });
        };
        updateOrAppendDashboardWidget(container, 'strompreis', buildStrompreisChart());
        let aussentemperaturLabels = data.labels, aussentemperaturValues = data.temperature;
        try {
            const aussentemperaturData = await getJson(insideHomeAssistant + '/dashboard/aussentemperatur');
            if (aussentemperaturData.status === 'success' && aussentemperaturData.labels.length > 0) {
                aussentemperaturLabels = aussentemperaturData.labels;
                aussentemperaturValues = aussentemperaturData.temperature;
            }
        } catch (err) {
            console.log(err);
        }
        updateOrAppendDashboardWidget(container, 'aussentemperatur', buildAussentemperaturForecastActualChart(aussentemperaturLabels, aussentemperaturValues));
        // Ersetzt die reine Prognose-Ansicht: gemeinsame Stundenachse ab 0 Uhr heute, aufgezeichnete
        // Prognose (heute, vergangene Stunden eingefroren/kommende laufend aktualisiert + ab morgen
        // live) gegen tatsaechliche Ist-Werte (siehe
        // readPvForecastVsActual) - best-effort, faellt auf den einfachen Prognose-Chart zurueck,
        // falls der neue Endpunkt (noch) nichts liefert (z.B. frische Installation ohne Snapshot).
        if (weather) {
            const strip = buildWeatherStrip(weather);
            if (strip) {
                updateOrAppendDashboardWidget(container, 'weatherStrip', strip);
                trimWeatherStripToFit(strip);
            }
        }
        let pvChartRendered = false;
        try {
            const pvComparison = await getJson(insideHomeAssistant + '/dashboard/pv-forecast-vs-actual');
            if (pvComparison.status === 'success' && pvComparison.labels.length > 0) {
                updateOrAppendDashboardWidget(container, 'pvLeistung', buildPvForecastActualChart(pvComparison.labels, pvComparison.forecast, pvComparison.actual, pvComparison.actualFine));
                pvChartRendered = true;
            }
        } catch (err) {
            console.log(err);
        }
        if (!pvChartRendered) {
            updateOrAppendDashboardWidget(container, 'pvLeistung', buildLineChart('PV-Leistung', 'kW', data.labels, data.pv_generation, {minY: 0}));
        }
        if (data.einsatzplan) {
            updateOrAppendDashboardWidget(container, 'einsatzplan', buildEinsatzplanCard(data.einsatzplan, data.optimizer_running));
        }
        // "Innenraum" (Zweitkurve): Ist aus der echten Sensorhistorie statt der bisher gezeigten,
        // vom Optimierer nur SIMULIERTEN Innentemperatur (Nutzer-Vorgabe) - best-effort wie bei den
        // anderen Prognose-vs-Ist-Charts, faellt bei einem Fehler auf die reine Simulationskurve zurueck.
        let raumtemperaturLabels = data.output_labels, raumtemperaturValues = data.t_i_target, raumtemperaturDashedFromIndex = null, raumtemperaturOverlay = null, raumtemperaturFine = null, raumtemperaturHint = null;
        let raumtemperaturSecondSeries = {values: data.t_i, label: 'Innenraum', color: 'var(--color-text-secondary)', decimals: 1, absolutePadding: 0.2, integerTicks: true, band: 'upper'};
        try {
            const raumtemperaturComparison = await getJson(insideHomeAssistant + '/dashboard/raumtemperatur-forecast-vs-actual');
            raumtemperaturHint = heatingHintParts(raumtemperaturComparison);
            if (raumtemperaturComparison.status === 'success' && raumtemperaturComparison.labels.length > 0) {
                // Beide Kurven laufen ab 0 Uhr (Historie des heutigen Tages + Prognose, wie bei Ladestand Auto):
                // "Heizung-Soll" = Verlauf der Solltemperatur-Entitaet bis jetzt, danach (gestrichelt) der Plan des
                // Optimierers; "Innenraum" = Sensorhistorie + Prognose. Luecken der Hauptkurve (Hauptreihe kann keine
                // Luecken zeichnen) werden mit dem jeweils letzten bekannten Wert (am Anfang dem ersten) gefuellt.
                const targetActual = raumtemperaturComparison.targetActual || [];
                const targetForecast = raumtemperaturComparison.targetForecast || [];
                const target = raumtemperaturComparison.labels.map((_, i) => (targetActual[i] ?? targetForecast[i] ?? null));
                const firstKnownTarget = target.find(v => v !== null && v !== undefined);
                if (firstKnownTarget !== undefined) {
                    let lastKnownTarget = firstKnownTarget;
                    raumtemperaturLabels = raumtemperaturComparison.labels;
                    raumtemperaturValues = target.map(v => { if (v !== null && v !== undefined) lastKnownTarget = v; return lastKnownTarget; });
                    const actualCount = targetActual.filter(v => v !== null && v !== undefined).length;
                    raumtemperaturDashedFromIndex = actualCount > 0 ? actualCount : null;
                    // Plan der vergangenen Stunden (gestrichelt ueber dem Ist-Verlauf, wie bei den anderen Charts) - nur wo gespeichert
                    raumtemperaturFine = raumtemperaturComparison.targetActualFine || null;
                    raumtemperaturOverlay = raumtemperaturDashedFromIndex !== null && targetForecast.some(v => v !== null && v !== undefined) ? targetForecast : null;
                    raumtemperaturSecondSeries = {
                        actual: raumtemperaturComparison.actual, forecast: raumtemperaturComparison.forecast,
                        label: 'Innenraum', color: 'var(--color-text-secondary)', decimals: 1, absolutePadding: 0.2,
                        slopeColors: TEMPERATURE_SLOPE_COLORS, integerTicks: true, band: 'upper',
                        actualFine: raumtemperaturComparison.actualFine || null,
                    };
                }
            }
        } catch (err) {
            console.log(err);
        }
        const heatingDeactivated = !!(flowData && flowData.heatpump && flowData.heatpump.heatingOn === false);
        const raumtemperaturWidget = buildLineChart('Raumtemperatur', '°C', raumtemperaturLabels, raumtemperaturValues, {
            // Kein subtitle mehr (Nutzer-Vorgabe: Titel bleibt schlicht "Raumtemperatur (°C)"),
            // primaryLabel beschriftet stattdessen nur die Legende darunter.
            primaryLabel: 'Heizung-Soll',
            // Linke Achse (Heizung-Soll, untere Kurve) nur bis 25 beschriften, die rechte (Innenraum, obere Kurve) erst ab dem niedrigsten Wert
            // der Innenraum-Kurve - so ist an den Beschriftungen erkennbar, welche Achse zu welcher Kurve gehoert.
            axisMax: 25,
            chartKey: 'raumtemperatur',
            bandPrimary: 'lower',
            stepped: true,
            round: true,
            decimals: 0,
            secondSeries: raumtemperaturSecondSeries,
            dashedFromIndex: raumtemperaturDashedFromIndex,
            overlayForecast: raumtemperaturOverlay,
            primaryFine: raumtemperaturFine,
            // Solange "Heizung aktiviert?" (heatpump_heating_activated) explizit auf Aus steht,
            // berechnet das Addon keine Heizungs-Aktionen mehr (siehe compute_heizung_actions in
            // app.py) - der Chart bleibt technisch bestehen, wird aber bewusst als "gerade nicht
            // relevant" markiert. null/nicht zugeordnet blendet nichts aus (kein falscher Alarm).
            blurredLabel: (flowData && flowData.heatpump && flowData.heatpump.heatingOn === false)
                ? 'Heizung deaktiviert - keine Heizungs-Aktionen'
                : null,
        });
        if (raumtemperaturHint && !heatingDeactivated) appendChartHint(raumtemperaturWidget, raumtemperaturHint);
        updateOrAppendDashboardWidget(container, 'raumtemperatur', raumtemperaturWidget);
        // Steht "Warmwassermodus aktiviert?" auf Aus, bekommt der Optimierer keinen Warmwasserbedarf (siehe build_hot_water_optimizer_fields) - die Prognose waere
        // bedeutungslos. Der Chart bleibt, wird aber wie bei der Raumtemperatur als "deaktiviert" ausgeblendet (Heizstab/nicht zugeordnet: null -> nichts ausgeblendet).
        const warmwasserBlurredLabel = (flowData && flowData.heatpump && flowData.heatpump.dhwActivated === false)
            ? 'Warmwasser deaktiviert - keine Warmwasser-Aktionen'
            : null;
        let warmwasserChartRendered = false;
        try {
            const warmwasserComparison = await getJson(insideHomeAssistant + '/dashboard/warmwasser-forecast-vs-actual');
            if (warmwasserComparison.status === 'success' && warmwasserComparison.labels.length > 0) {
                const warmwasserWidget = buildWarmwasserForecastActualChart(warmwasserComparison.labels, warmwasserComparison.forecast, warmwasserComparison.actual, warmwasserComparison.actionHours, warmwasserComparison.actualFine, warmwasserBlurredLabel);
                const warmwasserHint = dhwHintParts(warmwasserComparison);
                if (warmwasserHint && !warmwasserBlurredLabel) appendChartHint(warmwasserWidget, warmwasserHint);
                updateOrAppendDashboardWidget(container, 'warmwasser', warmwasserWidget);
                warmwasserChartRendered = true;
            }
        } catch (err) {
            console.log(err);
        }
        if (!warmwasserChartRendered) {
            updateOrAppendDashboardWidget(container, 'warmwasser', buildLineChart('Warmwasser', '°C', data.output_labels, data.t_hw, {
                slopeBands: WARMWASSER_SLOPE_COLORS,
                blurredLabel: warmwasserBlurredLabel,
            }));
        }
        // Ist-Teil (0 Uhr bis jetzt) aus der echten Sensorhistorie statt aus der Optimierer-Prognose
        // (siehe /dashboard/battery-soc-forecast-vs-actual, Nutzer-Vorgabe) - best-effort wie beim
        // PV-Chart: schlaegt der neue Endpunkt fehl, faellt es auf die reine Prognose-Ansicht zurueck.
        let batterySocChartRendered = false;
        try {
            const batterySocComparison = await getJson(insideHomeAssistant + '/dashboard/battery-soc-forecast-vs-actual');
            if (batterySocComparison.status === 'success' && batterySocComparison.labels.length > 0) {
                updateOrAppendDashboardWidget(container, 'ladestandHeimspeicher', buildBatterySocForecastActualChart(batterySocComparison.labels, batterySocComparison.forecast, batterySocComparison.actual, batterySocComparison.actionHours, batterySocComparison.plannedHistory, batterySocComparison.actualFine));
                batterySocChartRendered = true;
            }
        } catch (err) {
            console.log(err);
        }
        if (!batterySocChartRendered) {
            updateOrAppendDashboardWidget(container, 'ladestandHeimspeicher', buildLineChart('Ladestand Heimspeicher', '%', data.output_labels, data.soc_b, {
                fixedMin: 0,
                fixedMax: 100,
                slopeBands: {riseColor: 'var(--color-accent)', dropColor: 'var(--color-error)', flatColor: 'var(--color-text-secondary)', bigDropThreshold: 0.1},
            }));
        }
        // Ist-Teil aus der echten EV-SOC-Sensorhistorie statt aus der Optimierer-Prognose (Nutzer-
        // Vorgabe, wie bei den anderen Kacheln) - best-effort, faellt auf die reine Prognose zurueck.
        // Bleibt bei buildLineChart (nicht buildForecastActualChart) wegen der Anwesenheitsprognose-
        // Leiste/Verbrauchsprognose-Details darunter, die dort nicht existieren.
        let ladestandAutoLabels = data.output_labels, ladestandAutoValues = data.soc_ev, ladestandAutoValueScale = 100;
        let ladestandAutoDashedFromIndex = null, ladestandAutoActionHours = null, ladestandAutoOverlayForecast = null, ladestandAutoFine = null;
        try {
            const ladestandAutoComparison = await getJson(insideHomeAssistant + '/dashboard/ladestand-auto-forecast-vs-actual');
            if (ladestandAutoComparison.status === 'success' && ladestandAutoComparison.labels.length > 0) {
                ladestandAutoLabels = ladestandAutoComparison.labels;
                ladestandAutoValues = ladestandAutoComparison.labels.map((_, i) => (ladestandAutoComparison.actual[i] ?? ladestandAutoComparison.forecast[i]));
                ladestandAutoValueScale = 1;
                ladestandAutoDashedFromIndex = ladestandAutoComparison.actual.filter(v => v !== null && v !== undefined).length;
                ladestandAutoActionHours = ladestandAutoComparison.actionHours;
                ladestandAutoOverlayForecast = ladestandAutoComparison.forecast;
                ladestandAutoFine = ladestandAutoComparison.actualFine || null;
            }
        } catch (err) {
            console.log(err);
        }
        // best-effort: a missing/failed Anwesenheitsprognose (e.g. no wallbox-Status-Zuordnung
        // gepflegt, oder noch keine Historie vorhanden) just means the chart renders without the
        // overlay bar, not that the whole Dashboard-tab fails
        let presenceForecast = null;
        let consumptionForecast = null;
        try {
            const presenceData = await getJson(insideHomeAssistant + '/dashboard/car-presence-forecast');
            if (presenceData.status === 'success') {
                const byLabel = {};
                presenceData.labels.forEach((label, i) => {
                    byLabel[label] = {
                        connected: presenceData.probabilities[i],
                        standing: presenceData.standingProbabilities[i],
                        driving: presenceData.drivingProbabilities[i],
                        atHome: !!(presenceData.atHome && presenceData.atHome[i]),
                    };
                });
                presenceForecast = {byLabel, hasAtHome: Object.values(byLabel).some(entry => entry.atHome)};
                consumptionForecast = {labels: presenceData.labels, consumptionKwh: presenceData.consumptionKwh, consumptionBasis: presenceData.consumptionBasis, simulatedHours: presenceData.simulatedHours || []};
            }
        } catch (err) {
            console.log(err);
        }
        // Wrapper hier festhalten statt direkt an container zu haengen: die Verbrauchsprognose-
        // Details sollen darunter erscheinen (siehe Nutzer-Feedback), nicht als eigenes, eigenstaen-
        // diges Element in der #dashboardBody-Flex-Reihenfolge - dort wuerde sie durch die
        // Zweispaltigkeit (siehe .dashboardChartHalf) unter BEIDEN Spalten statt gezielt unter
        // "Ladestand Auto" landen.
        const ladestandAutoChart = buildLineChart('Ladestand Auto', '%', ladestandAutoLabels, ladestandAutoValues, {
            fixedMin: 0,
            fixedMax: 100,
            valueScale: ladestandAutoValueScale,
            slopeBands: PERCENT_SLOPE_COLORS,
            dashedFromIndex: ladestandAutoDashedFromIndex,
            actionHours: ladestandAutoActionHours,
            presenceForecast,
            overlayForecast: ladestandAutoOverlayForecast,
            primaryFine: ladestandAutoFine,
            chartKey: 'ladestandAuto',
        });
        if (presenceForecast) {
            ladestandAutoChart.appendChild(buildPresenceForecastHeading());
        }
        if (consumptionForecast) {
            const consumptionDetails = buildCarConsumptionForecastDetails(
                consumptionForecast.labels, consumptionForecast.consumptionKwh, consumptionForecast.consumptionBasis, presenceForecast, consumptionForecast.simulatedHours);
            ladestandAutoChart.appendChild(consumptionDetails);
        }
        // Unconditional wie der Chart selbst (der auch ohne konfiguriertes Auto leer/flach
        // gerendert wird) - kein configData-Gate noetig, das wegen des parallelen
        // loadConfiguration()/loadDashboard()-Starts beim allerersten Seitenaufruf noch leer waere.
        ladestandAutoChart.appendChild(buildTripPlanButtonRow());
        updateOrAppendDashboardWidget(container, 'ladestandAuto', ladestandAutoChart);

        // Neu (Nutzer-Vorgabe): bisher gab es fuer "Sonstiger Verbraucher" nur ein Icon im
        // Energiefluss-Widget, keinen eigenen Zeitverlauf-Chart.
        try {
            const sonstigesGeraetComparison = await getJson(insideHomeAssistant + '/dashboard/sonstiges-geraet-forecast-vs-actual');
            if (sonstigesGeraetComparison.status === 'success' && sonstigesGeraetComparison.labels.length > 0) {
                updateOrAppendDashboardWidget(container, 'sonstigesGeraet', buildSonstigesGeraetForecastActualChart(
                    sonstigesGeraetComparison.labels, sonstigesGeraetComparison.forecast, sonstigesGeraetComparison.actual, sonstigesGeraetComparison.actionHours));
            }
        } catch (err) {
            console.log(err);
        }

        // Beta: optimierter Lauf vs. Base Case ("Ohne Steuerung", siehe base_case.py) - ganz unten,
        // unter allen bestehenden Charts. comparison_labels/comparison_opt_*/comparison_base_*/
        // actual_* (statt labels/opt_*/base_*): eigene, Mitternacht-verankerte Reihen mit vorangestellten
        // Ist-Werten fuer bereits vergangene Stunden heute (Nutzer-Vorgabe) - siehe deren Aufbau in
        // readDashboardChartData.
        if ((data.comparison_base_cost && data.comparison_base_cost.length) || (data.comparison_opt_cost && data.comparison_opt_cost.length)) {
            updateOrAppendDashboardWidget(container, 'kostenVergleich', buildComparisonChart(
                'Deine Stromkosten / -erträge', '€', data.comparison_labels, data.comparison_opt_cost || [], data.comparison_base_cost || [],
                {decimals: 2, summary: data.cost_summary, badgeLabel: 'Ersparnis', highlightPositive: true, actualValues: data.actual_cost || [], chartKey: 'kostenVergleich'}));
            updateOrAppendDashboardWidget(container, 'verbrauchVergleich', buildComparisonChart(
                'Dein Stromverbrauch', 'kWh', data.comparison_labels, data.comparison_opt_usage || [], data.comparison_base_usage || [],
                {decimals: 1, summary: data.usage_summary, badgeLabel: 'Differenz', actualValues: data.actual_usage || [], chartKey: 'verbrauchVergleich',
                 actualFine: usageFinePoints.map(([ms, v]) => [new Date(ms).toISOString(), v])}));
        }
        // Quellenangabe der Boersenpreise (Lizenz CC BY 4.0), klein ganz unten - bei jedem Refresh ans Ende gerueckt, falls spaeter weitere Widgets dazukommen.
        if (spotPriceSource) {
            const sourceEl = document.createElement('div');
            sourceEl.className = 'dashboardSourceNote';
            sourceEl.textContent = '*) ' + spotPriceSource;
            updateOrAppendDashboardWidget(container, 'spotPriceSource', sourceEl);
            container.appendChild(sourceEl);
        }
    } catch (err) {
        console.log(err);
        showDashboardChartLoadError(container, 'Diagrammdaten konnten nicht geladen werden.', isInitialLoad);
    }
}

// Gemeinsames Intervall fuer alle periodischen Hintergrund-Refreshs (Dashboard, Gerätesteuerung, ...).
const ENERGY_FLOW_REFRESH_INTERVAL_MS = 30000;

// Wie refreshDashboard/refreshShyftActions unten: die Gerätesteuerung-Liste wurde bisher
// nur einmal beim Öffnen der Seite geladen (loadShyftActions) - ein zwischenzeitlicher Statuswechsel
// (z.B. "aktiv" -> "beendet" zur vollen Stunde, siehe run_hourly_action_transition) blieb im Browser
// unsichtbar, bis man die Seite manuell neu laedt. loadShyftActions baut die Liste komplett neu auf
// (renderShyftActions) - das ist unproblematisch, da maybeAutoScrollToActiveShyftActions ohne von
// requestShyftActionsAutoScroll gesetztes Pending-Flag (siehe dort) ein no-op ist und diesen
// periodischen Hintergrund-Refresh daher nicht ungefragt scrollt.
async function refreshShyftActions() {
    if (document.visibilityState !== 'visible') return;
    const panel = document.getElementById('tab-geraetesteuerung');
    if (!panel || !panel.classList.contains('active')) return;
    await loadShyftActions();
}
setInterval(refreshShyftActions, ENERGY_FLOW_REFRESH_INTERVAL_MS);

// Wie refreshShyftActions oben: loadDashboard() lief bisher nur einmal beim Seitenaufruf - die
// Charts (Strompreis, PV-Leistung, Raumtemperatur, ...) zeigten dann als erste Stunde weiterhin den
// Stand von damals, auch wenn /dashboard/chart-data serverseitig laengst vergangene Stunden
// abschneidet (siehe readDashboardChartData) - ohne einen erneuten Fetch bekommt das Frontend davon
// schlicht nichts mit. Anders als frueher (und anders als refreshShyftActions) baut loadDashboard()
// dafuer NICHT die komplette Sektion neu auf - jedes Widget wird einzeln per
// updateOrAppendDashboardWidget an seinem bestehenden Platz ausgetauscht (siehe dort), damit die
// Seite beim periodischen Refresh nicht sichtbar "neu laedt"/die Scrollposition zurueckspringt.
async function refreshDashboard() {
    if (document.visibilityState !== 'visible') return;
    const panel = document.getElementById('tab-dashboard');
    if (!panel || !panel.classList.contains('active')) return;
    await loadDashboard();
}
setInterval(refreshDashboard, ENERGY_FLOW_REFRESH_INTERVAL_MS);

// Aktualisiert den GERADE aktiven Tab sofort (Dashboard/Geraetesteuerung), statt auf den naechsten
// planmaessigen 30s-Tick von refreshDashboard/refreshShyftActions zu warten - deren visibilityState-
// Check haette den ausstehenden Tick sonst ohnehin uebersprungen, waehrend der Tab/die Seite nicht
// sichtbar war (Nutzer-Feedback: Werte nach laengerer Inaktivitaet erst nach bis zu 30s aktuell).
function refreshActiveTabNow(withLoader = false) {
    const activeButton = document.querySelector('.tabButton.active');
    const tab = activeButton ? activeButton.dataset.tab : null;
    let loading = null;
    if (tab === 'dashboard') {
        loading = loadDashboard();
    } else if (tab === 'geraetesteuerung') {
        loading = loadShyftActions();
    }
    if (withLoader && loading) showLoaderWhileLoading(loading);
}

// ============================================================================
// Analyse-Tab: geplant-optimal/Basisfall/tatsaechlich je Zeitraum (siehe /analysis/summary), plus
// Detail-Aufklapp der an einem Tag erfolgreich ausgefuehrten Aktionen (siehe /analysis/day-actions).
// Bewusst als Tabelle statt eigenem SVG-Chart wie im Dashboard - hier geht es um den Vergleich
// mehrerer Kennzahlen ueber laengere Zeitraeume, nicht um einen zeitlichen Kurvenverlauf.
// ============================================================================

const ANALYSE_GRANULARITY_LABELS = {
    hourly: 'Stündlich', daily: 'Täglich', weekly: 'Wöchentlich', monthly: 'Monatlich', yearly: 'Jährlich',
};

function formatAnalysePeriod(period, granularity) {
    if (granularity === 'yearly') return period;
    if (granularity === 'monthly') {
        const [y, m] = period.split('-');
        return `${m}.${y}`;
    }
    if (granularity === 'hourly') {
        const d = new Date(period + 'Z');
        const two = v => String(v).padStart(2, '0');
        return `${two(d.getDate())}.${two(d.getMonth() + 1)}., ${two(d.getHours())} Uhr`;
    }
    // daily/weekly: period ist ein YYYY-MM-DD-Datum (bei weekly: der Montag der jeweiligen Woche)
    const label = new Date(period + 'T00:00:00Z').toLocaleDateString('de-DE', {day: '2-digit', month: '2-digit', year: 'numeric'});
    return granularity === 'weekly' ? `Woche ab ${label}` : label;
}

function formatEuro(value) {
    return (Number.isFinite(value) ? value : 0).toLocaleString('de-DE', {minimumFractionDigits: 2, maximumFractionDigits: 2}) + ' €';
}

function formatKwh(value) {
    return (Number.isFinite(value) ? value : 0).toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' kWh';
}

function analyseSavingsClass(value) {
    return Number.isFinite(value) && value < 0 ? 'analyseSavingsNegative' : 'analyseSavingsPositive';
}

async function loadAnalyseDayActions(dateStr, container) {
    container.innerHTML = '<p class="shyftActionsEmpty">Lade Aktionen…</p>';
    let actions = [];
    try {
        const result = await getJson(insideHomeAssistant + '/analysis/day-actions?date=' + encodeURIComponent(dateStr));
        actions = result.actions || [];
    } catch (err) {
        console.log(err);
    }
    const heading = new Date(dateStr + 'T00:00:00').toLocaleDateString('de-DE', {weekday: 'long', day: '2-digit', month: '2-digit', year: 'numeric'});
    if (actions.length === 0) {
        container.innerHTML = `<div class="analyseDayActions">Keine erfolgreich ausgeführten Aktionen am ${heading}.</div>`;
        return;
    }
    const items = actions.map(a => {
        const from = new Date(a.date_start_ms).toLocaleTimeString('de-DE', {hour: '2-digit', minute: '2-digit'});
        const to = a.date_end_ms ? new Date(a.date_end_ms).toLocaleTimeString('de-DE', {hour: '2-digit', minute: '2-digit'}) : '?';
        const power = Number.isFinite(a.power_kw) ? `${a.power_kw.toFixed(1)} kW` : '–';
        const savings = Number.isFinite(a.savings_eur) ? formatEuro(a.savings_eur) : '–';
        return `<li>${from}–${to} Uhr: <strong>${a.action_type}</strong> (${power}, Ersparnis ${savings})</li>`;
    }).join('');
    container.innerHTML = `<div class="analyseDayActions">Aktionen am ${heading}<ul>${items}</ul></div>`;
}

// PV-Prognose vs. Ist: Spalten der Analyse-Tabelle (Felder pv_* aus /analysis/summary, siehe _pv_accuracy_entry in app.py).
// Abweichung = Ist - Prognose; bei kleiner Prognose liefert der Server keine Abweichung (null) -> "-".
function formatPvKwh(value) {
    return Number.isFinite(value) ? value.toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1}) + ' kWh' : '–';
}

function formatSignedKwh(value) {
    if (!Number.isFinite(value)) return '-';
    const text = Math.abs(value).toLocaleString('de-DE', {minimumFractionDigits: 1, maximumFractionDigits: 1});
    return (value >= 0.05 ? '+' : value <= -0.05 ? '−' : '±') + text + ' kWh';
}

function formatSignedPercent(value) {
    if (!Number.isFinite(value)) return '-';
    const text = Math.abs(value).toLocaleString('de-DE', {minimumFractionDigits: 0, maximumFractionDigits: 0});
    return (value >= 0.5 ? '+' : value <= -0.5 ? '−' : '±') + text + ' %';
}

function pvDeviationClass(value) {
    if (!Number.isFinite(value) || Math.abs(value) < 0.05) return '';
    return value > 0 ? 'analysePvAbove' : 'analysePvBelow';
}

async function loadAnalyse() {
    const body = document.getElementById('analyseBody');
    if (!body) return;
    const previousSelect = document.getElementById('analyseGranularity');
    const granularity = previousSelect ? previousSelect.value : 'daily';

    body.innerHTML = `
        <div class="analyseControls">
            <label for="analyseGranularity">Zeitraum:</label>
            <select id="analyseGranularity">
                ${Object.entries(ANALYSE_GRANULARITY_LABELS).map(([key, label]) =>
                    `<option value="${key}"${key === granularity ? ' selected' : ''}>${label}</option>`).join('')}
            </select>
        </div>
        <div class="analyseSummaryCard"><p class="shyftActionsEmpty">Lade Daten…</p></div>
        <div id="analyseDayActions"></div>
    `;
    document.getElementById('analyseGranularity').addEventListener('change', loadAnalyse);

    const summaryCard = body.querySelector('.analyseSummaryCard');
    let rows = [];
    try {
        const result = await getJson(insideHomeAssistant + '/analysis/summary?granularity=' + granularity);
        rows = result.rows || [];
    } catch (err) {
        console.log(err);
    }
    if (rows.length === 0) {
        summaryCard.innerHTML = '<p class="shyftActionsEmpty">Noch keine Analyse-Daten vorhanden - das Archiv füllt sich stündlich, sobald ein frischer Optimierungslauf und die zugehörige abgeschlossene Stunde vorliegen.</p>';
        return;
    }

    const clickable = granularity === 'daily';
    const rowsHtml = rows.map(r => `
        <tr${clickable ? ` data-date="${r.period}"` : ''}>
            <td>${formatAnalysePeriod(r.period, granularity)}</td>
            <td>${formatKwh(r.planned_usage_kwh)}</td>
            <td>${formatKwh(r.base_usage_kwh)}</td>
            <td>${formatKwh(r.actual_usage_kwh)}</td>
            <td>${formatEuro(r.planned_cost_eur)}</td>
            <td>${formatEuro(r.base_cost_eur)}</td>
            <td>${formatEuro(r.actual_cost_eur)}</td>
            <td class="${analyseSavingsClass(r.savings_vs_base_eur)}">${formatEuro(r.savings_vs_base_eur)}</td>
            <td class="${analyseSavingsClass(r.planned_minus_actual_eur)}">${formatEuro(r.planned_minus_actual_eur)}</td>
            <td class="${analyseSavingsClass(r.fossil_savings_eur)}">${r.fossil_savings_eur == null ? '–' : formatEuro(r.fossil_savings_eur)}</td>
            <td>${formatPvKwh(r.pv_forecast_kwh)}</td>
            <td>${formatPvKwh(r.pv_actual_kwh)}</td>
            <td class="${pvDeviationClass(r.pv_error_kwh)}">${formatSignedKwh(r.pv_error_kwh)}</td>
            <td class="${pvDeviationClass(r.pv_error_kwh)}">${formatSignedPercent(r.pv_error_pct)}</td>
        </tr>`).join('');

    summaryCard.innerHTML = `
        <table class="analyseTable">
            <thead><tr>
                <th>Zeitraum</th>
                <th>Verbrauch geplant</th><th>Verbrauch Basisfall</th><th>Verbrauch Ist</th>
                <th>Kosten geplant</th><th>Kosten Basisfall</th><th>Kosten Ist</th>
                <th>Ersparnis ggü. Basisfall (Basisfall − geplant)</th><th>Kosten geplant − Ist</th><th>Ersparnis fossil ggü. Ist</th>
                <th>PV Prognose</th><th>PV Ist</th><th colspan="2">PV Abweichung</th>
            </tr></thead>
            <tbody>${rowsHtml}</tbody>
        </table>
        <p class="analysePvNote">PV-Abweichung = Ist minus Prognose (+ = mehr erzeugt als vorhergesagt), in % der Prognose; die Summen über mehrere Stunden gleichen zu viel und zu wenig mit Vorzeichen aus. Prognose = letzte Vorhersage für die jeweilige Stunde. Bei einer Prognose unter 0,5 kWh wird keine Abweichung angezeigt (-).</p>
    `;

    if (clickable) {
        const dayDetail = document.getElementById('analyseDayActions');
        summaryCard.querySelectorAll('tbody tr[data-date]').forEach(tr => {
            tr.addEventListener('click', () => loadAnalyseDayActions(tr.dataset.date, dayDetail));
        });
    }
}

function setupTabs() {
    setupControlTogglesAutoHide();
    const buttons = document.querySelectorAll('.tabButton');
    for (const button of buttons) {
        button.addEventListener('click', () => {
            for (const b of buttons) {
                b.classList.remove('active');
            }
            button.classList.add('active');
            for (const panel of document.querySelectorAll('.tabPanel')) {
                panel.classList.remove('active');
            }
            document.getElementById('tab-' + button.dataset.tab).classList.add('active');
            if (button.dataset.tab === 'geraetesteuerung') {
                if (window.showControlToggles) window.showControlToggles();
                requestShyftActionsAutoScroll();
            }
            if (button.dataset.tab === 'analyse') {
                loadAnalyse();
            }
            refreshActiveTabNow();
        });
    }
    // Ebenso beim Zurueckkehren zur Seite selbst (z.B. Browser-Tab-Wechsel, Bildschirm entsperrt,
    // Laptop aus dem Standby) - visibilityState war waehrenddessen 'hidden', der periodische Refresh
    // lief also die ganze Zeit nicht mit (siehe refreshDashboard/refreshShyftActions/
    // refreshLiveSensorValues), ohne dies koennten seit der letzten Sichtbarkeit Stunden vergangen sein.
    // Rueckkehr in die App erkennen - je nach WebView (HA-Companion-App Android/iOS, iframe) feuert nur ein Teil dieser
    // Ereignisse; daher alle nutzen und doppelte Ausloesung innerhalb von 3s zusammenfassen.
    let lastResumeRefresh = 0;
    const onAppResumed = () => {
        if (document.visibilityState !== 'visible') return;
        const now = Date.now();
        if (now - lastResumeRefresh < 3000) return;
        lastResumeRefresh = now;
        refreshActiveTabNow(true);
        refreshLiveSensorValues();
        renderSystemHealth();
        renderDashboardProblemBanner();
    };
    document.addEventListener('visibilitychange', onAppResumed);
    window.addEventListener('pageshow', onAppResumed);
    window.addEventListener('focus', onAppResumed);
    document.addEventListener('resume', onAppResumed);
    // Eingefrorene WebViews melden manchmal gar nichts: ein Timer, der ploetzlich stark verspaetet feuert, zeigt die Rueckkehr.
    let lastTick = Date.now();
    setInterval(() => {
        const now = Date.now();
        const gap = now - lastTick;
        lastTick = now;
        if (gap > 8000) onAppResumed();
    }, 2000);
}

// Setzt --topbar-height (siehe .topBar-Kommentar in index.html) auf die tatsaechliche Hoehe der
// sticky Kopfzeile - .dashboardProblemBanner haengt sich sticky direkt darunter,
// .integrationSection nutzt denselben Wert als scroll-margin-top. Einmalig beim Laden reicht: die
// Hoehe von .topBar haengt nur an Logo/Schriftgroesse, nicht am Viewport, aendert sich also nicht
// durch Fenstergroesse/Rotation (kein Resize-Listener noetig).
function syncTopBarHeightVar() {
    const topBar = document.querySelector('.topBar');
    if (!topBar) return;
    document.documentElement.style.setProperty('--topbar-height', topBar.offsetHeight + 'px');
}

// Setzt --devicenav-height auf die Hoehe der sticky Sprungmarken-Leiste (#deviceNav, inkl. evtl.
// horizontaler Scrollleiste) - .integrationSection addiert sie zu --topbar-height in scroll-margin-top,
// damit die Kachelueberschrift beim Anspringen nicht hinter der Leiste verschwindet. Die Leiste wird
// erst nach dem Laden der Konfiguration befuellt, daher per ResizeObserver statt einmalig.
function syncDeviceNavHeightVar() {
    const nav = document.getElementById('deviceNav');
    if (!nav) return;
    const update = () => document.documentElement.style.setProperty('--devicenav-height', nav.offsetHeight + 'px');
    update();
    if (typeof ResizeObserver !== 'undefined') new ResizeObserver(update).observe(nav);
}

// Vollbild: das Add-on laeuft in einem iframe der Home-Assistant-Seite (gleiche Adresse, daher Zugriff auf
// window.top). Im Vollbild wird dieser iframe ueber das ganze Fenster gelegt (verdeckt Home-Assistant-Seitenleiste
// und -Kopfzeile) und, wo der Browser es erlaubt, zusaetzlich der echte Browser-Vollbildmodus eingeschaltet.
// Relative Zugriffe auf window.top - funktioniert lokal, ueber Cloudflare/Nabu Casa und mobil gleichermassen.
const FULLSCREEN_ICON_ENTER = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>';
const FULLSCREEN_ICON_EXIT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';

function setupFullscreenToggle() {
    const button = document.getElementById('fullscreenToggle');
    if (!button) return;
    let frame;
    let topDocument;
    try {
        frame = window.frameElement;
        topDocument = window.top.document;
        if (!frame || !topDocument) return;
    } catch (e) {
        return;
    }

    const savedStyles = {};
    const OVERLAY_STYLES = {position: 'fixed', top: '0', left: '0', width: '100vw', height: '100vh', 'max-width': 'none', 'z-index': '2147483647', border: '0', margin: '0'};
    let active = false;
    let usedBrowserFullscreen = false;

    function render() {
        const label = active ? 'Vollbildmodus verlassen' : 'Vollbildmodus';
        button.innerHTML = active ? FULLSCREEN_ICON_EXIT : FULLSCREEN_ICON_ENTER;
        button.title = label;
        button.setAttribute('aria-label', label);
    }

    function enter() {
        for (const [property, value] of Object.entries(OVERLAY_STYLES)) {
            savedStyles[property] = [frame.style.getPropertyValue(property), frame.style.getPropertyPriority(property)];
            frame.style.setProperty(property, value, 'important');
        }
        active = true;
        try {
            if (topDocument.documentElement.requestFullscreen) {
                topDocument.documentElement.requestFullscreen().then(() => { usedBrowserFullscreen = true; }).catch(() => {});
            }
        } catch (e) { /* kein Browser-Vollbild verfuegbar (z. B. App/iOS) - das Overlay genuegt */ }
        render();
    }

    function leave() {
        for (const [property, [value, priority]] of Object.entries(savedStyles)) {
            if (value) frame.style.setProperty(property, value, priority);
            else frame.style.removeProperty(property);
        }
        active = false;
        if (usedBrowserFullscreen && topDocument.fullscreenElement) {
            topDocument.exitFullscreen().catch(() => {});
        }
        usedBrowserFullscreen = false;
        render();
    }

    button.addEventListener('click', () => (active ? leave() : enter()));
    document.addEventListener('keydown', event => { if (event.key === 'Escape' && active) leave(); });
    // Esc im Browser-Vollbild beendet auch das Overlay
    topDocument.addEventListener('fullscreenchange', () => {
        if (active && usedBrowserFullscreen && !topDocument.fullscreenElement) leave();
    });
    render();
    button.hidden = false;
}

// --- Mobil: Seite durch Herunterziehen aktualisieren (Pull-to-Refresh) --------------------------------------------
// Nur auf Touch-Geraeten und nur ganz oben auf der Seite. Aktualisiert den aktiven Tab wie refreshActiveTabNow, wartet
// aber auf das Laden (Spinner bis fertig). Die Konfiguration hat keinen eigenen Nachlade-Pfad - dort wird die Seite neu
// geladen (vorher das fokussierte Feld verlassen, damit dessen change-Event noch speichert, siehe autoSave).
const PULL_REFRESH_THRESHOLD_PX = 64;
const PULL_REFRESH_MAX_PX = 96;
const PULL_REFRESH_TIMEOUT_MS = 20000;

async function refreshActiveTabForPull() {
    const activeButton = document.querySelector('.tabButton.active');
    const tab = activeButton ? activeButton.dataset.tab : null;
    if (tab === 'dashboard') return loadDashboard();
    if (tab === 'geraetesteuerung') return loadShyftActions();
    if (tab === 'analyse') return loadAnalyse();
    if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
    await new Promise(resolve => setTimeout(resolve, 400));
    window.location.reload();
    return new Promise(() => {}); // Spinner bleibt bis zum Neuladen stehen
}

function setupPullToRefresh() {
    if (!('ontouchstart' in window) && !(navigator.maxTouchPoints > 0)) return;
    if (document.getElementById('pullRefreshIndicator')) return;
    const indicator = document.createElement('div');
    indicator.id = 'pullRefreshIndicator';
    indicator.setAttribute('aria-hidden', 'true');
    indicator.innerHTML = '<svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v5h-5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    document.body.appendChild(indicator);

    let startX = 0, startY = null, pull = 0, tracking = false, refreshing = false;
    let backgroundLoads = 0;
    const atTop = () => (window.scrollY || document.documentElement.scrollTop || 0) <= 0;
    const render = () => {
        const progress = Math.min(1, pull / PULL_REFRESH_THRESHOLD_PX);
        indicator.style.transform = `translate(-50%, ${pull - 48}px) rotate(${progress * 270}deg)`;
        indicator.style.opacity = String(Math.min(1, progress * 1.4));
        indicator.classList.toggle('is-ready', pull >= PULL_REFRESH_THRESHOLD_PX);
    };
    const reset = () => {
        tracking = false;
        startY = null;
        pull = 0;
        indicator.classList.add('is-settling');
        render();
        setTimeout(() => indicator.classList.remove('is-settling'), 250);
    };

    window.addEventListener('touchstart', e => {
        if (refreshing || e.touches.length !== 1 || !atTop() || e.target.closest?.('input, textarea, select, dialog')) {
            startY = null;
            return;
        }
        startX = e.touches[0].clientX;
        startY = e.touches[0].clientY;
        tracking = false;
    }, {passive: true});

    window.addEventListener('touchmove', e => {
        if (startY === null) return;
        // Ein Chart-Gesture (Wischen/Zoomen/Tooltip-Schieben, siehe makeToggleableChart) hat Vorrang
        if (e.defaultPrevented || e.touches.length !== 1) { if (tracking) reset(); else startY = null; return; }
        const dx = e.touches[0].clientX - startX;
        const dy = e.touches[0].clientY - startY;
        if (!tracking) {
            if (dy > 10 && dy > Math.abs(dx) * 1.5 && atTop()) {
                tracking = true;
                startY = e.touches[0].clientY; // ab hier zaehlen, kein Sprung
                indicator.classList.remove('is-settling', 'is-spinning');
            } else if (Math.abs(dx) > 10 || dy < -4) {
                startY = null; // horizontale Geste oder normales Scrollen nach unten
            }
            return;
        }
        e.preventDefault(); // kein Gummiband-/Browser-Refresh waehrend wir ziehen
        const raw = Math.max(0, e.touches[0].clientY - startY);
        pull = Math.min(PULL_REFRESH_MAX_PX, raw * 0.55);
        render();
    }, {passive: false});

    const onEnd = async () => {
        if (!tracking) { startY = null; return; }
        if (pull < PULL_REFRESH_THRESHOLD_PX) { reset(); return; }
        tracking = false;
        startY = null;
        refreshing = true;
        pull = PULL_REFRESH_THRESHOLD_PX;
        indicator.classList.add('is-settling', 'is-spinning');
        indicator.style.transform = `translate(-50%, ${pull - 48}px)`;
        indicator.style.opacity = '1';
        try {
            await Promise.race([refreshActiveTabForPull(), new Promise(resolve => setTimeout(resolve, PULL_REFRESH_TIMEOUT_MS))]);
        } catch (err) {
            console.log('[Shyft] Aktualisieren per Herunterziehen fehlgeschlagen:', err);
        }
        refreshing = false;
        indicator.classList.remove('is-spinning');
        reset();
    };
    window.addEventListener('touchend', onEnd, {passive: true});
    window.addEventListener('touchcancel', onEnd, {passive: true});

    // Gleicher Loader fuer Ladevorgaenge ohne Herunterziehen (App oeffnen, Seite wieder sichtbar, erstes Laden):
    // dreht, bis das Laden fertig ist (hoechstens PULL_REFRESH_TIMEOUT_MS). Ein laufendes Herunterziehen hat Vorrang.
    trackBackgroundLoadSpinner = promise => {
        backgroundLoads++;
        if (!refreshing && !tracking) {
            pull = PULL_REFRESH_THRESHOLD_PX;
            indicator.classList.add('is-settling', 'is-spinning');
            indicator.style.transform = `translate(-50%, ${pull - 48}px)`;
            indicator.style.opacity = '1';
        }
        const done = () => {
            backgroundLoads = Math.max(0, backgroundLoads - 1);
            if (backgroundLoads > 0 || refreshing || tracking) return;
            indicator.classList.remove('is-spinning');
            reset();
        };
        // Mindestens kurz sichtbar, sonst blitzt der Kreis bei schnellen Antworten unsichtbar kurz auf.
        Promise.race([Promise.resolve(promise), new Promise(resolve => setTimeout(resolve, PULL_REFRESH_TIMEOUT_MS))])
            .catch(err => console.log('[Shyft] Laden im Hintergrund fehlgeschlagen:', err))
            .then(() => new Promise(resolve => setTimeout(resolve, 700)))
            .then(done);
        return promise;
    };
}

// Wird von setupPullToRefresh gesetzt (nur auf Touch-Geraeten); ohne Loader laeuft das Laden einfach ohne Anzeige.
let trackBackgroundLoadSpinner = null;
function showLoaderWhileLoading(promise) {
    return trackBackgroundLoadSpinner ? trackBackgroundLoadSpinner(promise) : promise;
}

// loadShyftActions waits for loadConfiguration so the action cards' brand icons (getActionIconUrl)
// have integrationsData/currentIntegrationSelections available on the very first render
if (document.readyState === 'complete') {
    loadConfiguration().then(loadShyftActions);
    setupPullToRefresh();
    showLoaderWhileLoading(loadDashboard());
    setupTabs();
    syncTopBarHeightVar();
    syncDeviceNavHeightVar();
    setupFullscreenToggle();
    applyAnalyseTabVisibility();
    applyAssistantWidget();
    renderUpdateBanner();
    renderEnvironmentBadge();
    watchForAccountCreation();
} else {
    window.addEventListener('load', () => {
        loadConfiguration().then(loadShyftActions);
        setupPullToRefresh();
        showLoaderWhileLoading(loadDashboard());
        setupTabs();
        syncTopBarHeightVar();
        syncDeviceNavHeightVar();
        setupFullscreenToggle();
        applyAnalyseTabVisibility();
        applyAssistantWidget();
        renderUpdateBanner();
        renderEnvironmentBadge();
        watchForAccountCreation();
    });
}

setInterval(renderUpdateBanner, UPDATE_BANNER_REFRESH_INTERVAL_MS);

setInterval(refreshLiveSensorValues, LIVE_VALUE_REFRESH_INTERVAL_MS);

// Statuskarte oben auf der Konfigurationsseite UND der Problem-Hinweis oben auf dem Dashboard
// regelmaessig auffrischen (wie das Dashboard seine Live-Werte), damit ein zwischenzeitlich
// behobenes/neu aufgetretenes Problem auf beiden sichtbar wird, ohne dass der Nutzer die Seite neu
// laden muss. renderDashboardProblemBanner() fehlte hier bisher - der Banner wurde nur einmal beim
// initialen Laden gerendert und blieb danach auf dem Stand von damals stehen, selbst wenn sich das
// gemeldete Problem laengst erledigt hatte (Nutzer-Feedback: Dashboard zeigte "Ein Problem...",
// die Konfigurationsseite (die dank dieses Intervalls schon aktuell war) aber keinen Hinweis mehr).
const SYSTEM_HEALTH_REFRESH_INTERVAL_MS = 30000;
setInterval(() => {
    if (document.visibilityState === 'visible') {
        renderSystemHealth();
        renderDashboardProblemBanner();
    }
}, SYSTEM_HEALTH_REFRESH_INTERVAL_MS);
