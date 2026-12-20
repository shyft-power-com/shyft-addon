# Changelog

## 0.0.45.447

* **Neues Erscheinungsbild.** Neues Logo und Add-on-Icon, Überschriften in Poppins und Text in Open Sans (als Dateien im Add-on, keine Verbindung zu Google Fonts). Grün bleibt die Markenfarbe für Flächen und Hauptbuttons, die Schrift darauf ist jetzt Navy statt Weiß (besser lesbar). Links, aktive Reiter und grüne Texte sind im hellen Modus Navy, im dunklen Modus weiterhin grün. Fehler- und Warnfarben im hellen Modus dunkler für besseren Kontrast. Keine funktionale Änderung.

## 0.0.45.446

* **Laden bei Festpreis und HT/NT nicht mehr ans Ende des Planungsfensters geschoben.** Der Optimierer bewertet den Ladestand des Autos nur am Ende seines Planungsfensters. Sind alle Stunden einer Tarifstufe gleich teuer (Festpreis, Niedertarif), ist ihm egal, wann er lädt – er schob das Laden ans Fensterende, das mit jedem Lauf weiterwanderte. Das Auto blieb dann bei der Notladung (10–12 %) hängen, obwohl die Laderegel einen höheren Ladestand vorsieht. Jetzt schickt das Add-on dem Optimierer Einkaufspreise mit einem winzigen Aufschlag von 0,03 ct je Stunde auf spätere Stunden. Bei gleichem Preis lädt er damit in der frühesten günstigen Phase. Gilt während des Hochtarifs, beginnt der Aufschlag erst mit der nächsten Niedertarif-Phase. Nur mit eingerichteter Wallbox (und Auto) und bei Festpreis, HT/NT oder Festpreis mit variablem Netzentgelt; bei dynamischem Tarif unverändert. Der Aufschlag liegt über dem Standverlust des Autos (ca. 0,012–0,016 ct je kWh und Stunde) und weit unter dem Rundlauf-Verlust der Hausbatterie, sodass nichts künstlich hin- und hergeladen wird. **Hinweis:** Der Aufschlag steckt in `p_buy` der Optimierer-Eingabe und damit leicht in den daraus berechneten Kosten (bis ca. 1,4 ct je kWh am Ende eines 48-h-Fensters, im Mittel etwa 0,7 ct); die Ersparnis bleibt praktisch gleich, weil der Base Case mit denselben Preisen rechnet. Preis-Chart und aktueller Strompreis zeigen weiter den echten Tarif (`ev_tiers.apply_time_preference`, Aufruf in `sync_site_data`).

## 0.0.45.445

* **Messfelder zeigen wieder nur Sensoren der beim Gerät gewählten Integration.** Die Erweiterung aus 0.0.45.444 (Sensoren anderer Integrationen unter „Sonstige Sensoren“) ist zurückgenommen: Fehlt ein erwarteter Sensor, ist meist die falsche Integration beim Gerät gewählt – die Auswahl dort ändern.

## 0.0.45.443

* **Dashboard: Geräte-Charts erscheinen nur noch, wenn ein passendes Gerät hinterlegt ist.** „Ladestand Auto“ ohne Auto, „Ladestand Heimspeicher“ ohne Batterie, „Raumtemperatur“ ohne Wärmepumpe und Raumtemperatur-Sensor, „Warmwasser“ ohne Wärmepumpe und Heizstab sowie „Sonstiges Gerät“ ohne sonstigen Verbraucher werden nicht mehr angezeigt – auch nicht mehr nach dem Löschen eines Demo-Geräts. Ist ein Gerät nur unvollständig eingerichtet, bleibt der Chart sichtbar (die fehlenden Angaben meldet weiter die Statuskarte). PV-Leistung, Energiefluss, Strompreis sowie Kosten und Verbrauch bleiben unverändert.

## 0.0.45.442

* **Strompreis-Chart: Netz-Linie nicht mehr aufgeblasen und im Demomodus nicht mehr erfunden.** (1) Im Demomodus zeigt „Strombezug/Einspeisung“ keine Prognose mehr aus dem Beispiel-Plan (praktisch 0 kW mit Rauschen), die neben deinen echten Wechselrichter-Werten stand. (2) Die Achsen haben eine Mindestspanne (Netz: 1 kW, Preis: 5 Cent) und Werte unter 0,05 kW zählen als 0 – vorher wurde Rauschen von ±0,002 kW auf die volle Höhe gezogen („-0.0“ an der Achse, springende Kurve), und die Preisachse reichte nur von 36,9 bis 37,1 Cent. (3) Im Demomodus liefert `/dashboard/usage-fine` jetzt die echte Historie des Wechselrichter-Sensors (Netz bzw. Haushalt), sobald dort ein echter Sensor zugeordnet ist; leer bleibt es nur, wenn das Feld auf dem Demo-Gerät steht.

## 0.0.45.441

* **Einsatzplan im Demomodus: „Demo-Zahlen“ statt „Berechnet um …“.** Solange das Add-on im Demomodus läuft, stammen die Kennzahlen aus Beispieldaten, nicht aus einer Berechnung. Die Karte zeigt deshalb oben rechts das schräge „Demo“-Band und unten „Demo-Zahlen, 23:00 Uhr. Beispielwerte, kein berechneter Einsatzplan – den erstellt shyft, sobald dein System eingerichtet ist.“ statt „Berechnet um 23:00 Uhr“. Sobald ein echter Plan vorliegt, gilt wieder der bisherige Text.

## 0.0.45.440

* **Dashboard-Charts von Demo-Geräten sind jetzt klar als Demo erkennbar.** Charts, die nur Daten eines Demo-Geräts zeigen (PV-Leistung, Ladestand Heimspeicher, Ladestand Auto, Raumtemperatur, Warmwasser, Sonstiges Gerät), bekommen oben rechts ein schräges „Demo“-Band und sind leicht abgedunkelt. Sie bleiben lesbar und wie gewohnt bedienbar (Tooltips, Zoom, Vergrößern); beim Überfahren des Bands erscheint „Demodaten – so sieht es mit einem echten Gerät aus“. Sobald ein echtes Gerät beteiligt ist, verschwindet die Markierung. Gemischte Ansichten (Energiefluss, Kosten, Verbrauch, Einsatzplan) bleiben unmarkiert.

## 0.0.45.439

* **Fix: Der Einrichtungs-Hinweis oben auf der Konfigurationsseite erschien doppelt.** Wurde die Statuskarte kurz hintereinander mehrfach neu aufgebaut (z. B. nach dem Laden und dem Speichern einer Einstellung), hängten zwei Durchläufe ihren Inhalt nacheinander an dieselbe Karte an: „Noch N Schritte …“, der Hinweistext und die Liste standen zweimal untereinander. Die Karte wird jetzt erst nach allen Abfragen in einem Zug aufgebaut, und ein veralteter Durchlauf bricht ab.

## 0.0.45.438

* **Demo-Wärmepumpe verschwindet, sobald ein Heizstab eingerichtet ist.** Vorher stand das Demo-Gerät dann nur noch deaktiviert da und ließ sich nicht mehr löschen. Jetzt wird es automatisch entfernt, wenn die Wärmepumpe durch den Heizstab deaktiviert wird.

## 0.0.45.437

* **Mehrere Sensoren für Haushalt, Netz und Batterie am Wechselrichter.** Messen deine Geräte Netzbezug und Einspeisung bzw. Batterie-Laden und -Entladen getrennt (zwei positive Sensoren, z. B. SENEC), fügst du unter dem jeweiligen Feld über „+ Weiteren Sensor hinzufügen“ den zweiten Sensor hinzu. Shyft addiert die Werte mit dem richtigen Vorzeichen (Netz: Bezug positiv, Einspeisung negativ; Batterie: Laden positiv, Entladen negativ) – für die aktuelle Anzeige, den Energiefluss, die an shyft-power gesendeten Werte und die Historie im Energie-Archiv (Kosten, Ist-Verbrauch). Beim Haushalt werden die Werte einfach addiert. Mit nur einem Sensor im Feld ändert sich nichts.
* **Vorzeichen-Erkennung bei mehreren Sensoren:** zuerst anhand des Namens („Einspeisung“, „Entladung“, „export“, „discharge“ …), sonst bei der Batterie aus dem Ladestand-Verlauf der letzten Tage, sonst positiv. Hinter jedem Sensor zeigt eine Auswahl „Automatisch: … (aus dem Namen)“ das Ergebnis und lässt sich manuell auf „Netzbezug (+)“ / „Einspeisung (−)“ bzw. „Laden (+)“ / „Entladen (−)“ umstellen. Der zusätzliche Netzsensor in der Strom-Kachel bleibt unverändert.

## 0.0.45.436

* **Einrichtungs-Hinweise überarbeitet.** In der Karte auf der Konfigurationsseite steht, solange noch kein Konto existiert, jetzt „Richte die folgenden Geräte ein. Anschließend berechnet shyft automatisch den ersten Gerätefahrplan.“ statt des Hinweises zum Steuerungstest. Der Hinweis oben im Dashboard nennt in diesem Zustand den Demomodus und die Zahl der offenen Schritte („Demomodus. Noch 7 Schritte, bis dein System eingerichtet ist“). Die Formulierung „… bis dein System eingerichtet ist“ gilt jetzt auch in der Karte.
* **Kacheln mit Demo-Gerät bleiben immer ausgeklappt.** Pfeil und „Details einblenden“ entfallen, solange nur das Demo-Gerät gewählt ist.

## 0.0.45.435

* **Fix: Links sind jetzt auch im dunklen Design gut lesbar.** Statt im Standard-Blau des Browsers erscheinen sie in der grünen Akzentfarbe.

## 0.0.45.434

* **Neuer Stromtarif "Fixer Tarif + variable Netzentgelte (Modul 3)".** Dein fester Preis gilt im Standardtarif; in den Niedertarif-Zeitfenstern sinkt er um die Differenz zum reduzierten Netzentgelt, in den Hochtarif-Zeitfenstern steigt er um die Differenz zum höheren. Netzentgelte, Zeitfenster und Quartale füllt die Netzbetreiber-Auswahl aus, von Hand geht es auch.

## 0.0.45.433

* **Modul 3: Netzbetreiber wählen, Werte werden automatisch eingetragen.** Im Stromtarif "Dynamischer Tarif + variable Netzentgelte" füllt die Auswahl Netzentgelte (inkl. MwSt.), Zeitfenster und Quartale aus der Par14a-Database aus. Dazu trägst du einmal die übrigen Preisbestandteile (Steuer, Umlagen, Marge) ein. Ab dem Jahreswechsel fordert dich das Add-on auf, die Werte zu aktualisieren oder zu bestätigen.

## 0.0.45.432

* **Strompreis-Sensor bewertet PV- und Batteriestrom jetzt mit ihren echten Kosten.** Bisher rechnete `sensor.shyft_strompreis` `costs_opt / X_sum`; dadurch wirkten Stunden mit Netzladen der Batterie doppelt so teuer und Stunden mit Batterieentladung kostenlos. Jetzt zählt je Herkunft: Netzstrom zum Netzpreis, PV-Strom zur entgangenen Einspeisevergütung, Batteriestrom zum Ladepreis seines Inhalts (gleitend mitgeführt aus PV- und Netzladung, inklusive Lade- und Entladeverlusten mit dem Wirkungsgrad aus dem Optimierungslauf), BHKW-Strom zu den Gaskosten. Das Laden der Batterie zählt nicht als Verbrauch. Neu im Attribut `forecast`: `battery_price` je Stunde.

## 0.0.45.431

* **Neuer Sensor `sensor.shyft_strompreis`: effektiver Strompreis aus der Optimierung.** Nicht der Börsenpreis, sondern die tatsächlichen Stromkosten je kWh laut Plan: `costs_opt` geteilt durch den Verbrauch `X_sum` der Stunde. Da PV- und Batteriestrom in `costs_opt` nichts kosten, ist das automatisch der gewichtete Preis aus PV-, Batterie- und Netzstrom; bei (fast) keinem Verbrauch gilt der Netzpreis. Aufbau wie die PV-Prognose: Zustand = Preis der laufenden Stunde in EUR/kWh, Attribut `forecast` = alle Plan-Stunden ab jetzt mit `price` (effektiv) und `grid_price` (Netzpreis). Aktualisiert nach jedem neuen Optimierungslauf, zu jeder vollen Stunde und beim Start. Im Demomodus wird kein Sensor gesetzt. Gedacht für eigene Automationen, z. B. die Spülmaschine in die günstigste Stunde schieben.

## 0.0.45.430

* **Optimierung: Scheitert schon das Senden, wartet das Add-on nicht mehr 10 Minuten; Netzwerkfehler des Nutzers werden nicht mehr gemeldet.** Bisher lief nach einem gescheiterten Senden an shyft-power (z. B. DNS-Fehler) trotzdem das ganze Warten auf ein Ergebnis und endete mit einem Fehlerbericht „kein Optimierungsergebnis“. Jetzt gilt: Kommt keine Antwort von shyft-power, weil das Netzwerk des Nutzers scheitert (DNS, Verbindung, TLS, Zeitüberschreitung), gibt es nur eine Logzeile – kein Warten, kein Fehlerbericht, der nächste stündliche Lauf sendet erneut. Lehnt shyft-power das Senden mit einem anderen Fehlerstatus ab (z. B. 500) oder scheitert das Add-on selbst unerwartet, geht sofort ein Fehlerbericht (`optimizer_send_failed`, mit der Diagnose aus 0.0.45.428) an shyft-power, und der Nutzer sieht die Problem-Karte „Die Daten konnten nicht an shyft-power übergeben werden …“ mit Verweis auf „Log senden“. Kommt nach erfolgreichem Senden kein Ergebnis, wird weiter gemeldet – außer alle Nachfragen scheiterten nur am Netzwerk des Nutzers. HTTP 400 (Version zu alt) und 401 (Zugangsschlüssel) laufen unverändert.

## 0.0.45.429

* **Fix: Strompreis-Chart zeigt die Prognose wieder gestrichelt.** Seit den 15-Minuten-Preisen waren die einzelnen Linienstücke auf dem Handy kürzer als ein Strich, jedes begann das Muster von vorn und die Prognose wirkte durchgezogen. Das Strichmuster läuft jetzt über die Stücke hinweg fort.

## 0.0.45.428

* **Kein Optimierungsergebnis: Fehlerbericht mit kurzer Diagnose und Hinweis für den Nutzer.** Kommt nach dem Senden an shyft-power kein Ergebnis (nach 10 Minuten Nachfragen bzw. nach den Timeout-Wiederholungen), hängt das Add-on dem automatischen Fehlerbericht jetzt eine kurze Diagnose an: HTTP-Status und Antwortauszug des Sendens (`update_site_addon`, höchstens die letzten drei Versuche), Ergebnis der letzten Nachfrage und den Zeitpunkt der letzten erfolgreichen Optimierung. Kein Add-on-Log, keine Geräte, Entity-IDs, Sensorwerte oder Preise; Zugangsdaten werden geschwärzt, jeder Textteil ist gekürzt. Bisher blieb ein stiller Fehler (z. B. HTTP 500 oder Zeitüberschreitung beim Senden) für shyft-power unsichtbar. Der Nutzer sieht dazu oben die Problem-Karte „Die Optimierung hat kein Ergebnis geliefert …“ mit dem Hinweis, dass ein Fehlerbericht gesendet wurde, und dem Verweis auf den Hilfe-Assistenten („Log senden“). Die Karte verschwindet, sobald wieder ein Optimierungsergebnis ankommt. Keine Änderung in Bubble nötig (`error_message` ist ein Freitext).

## 0.0.45.427

* **Heizung Soll-Temperatur: Aufteilung bei Preissprüngen innerhalb der Stunde liefert jetzt keine Zacken mehr.** Springt der Preis um :15 oder :30, gilt davor der Sollwert, mit dem die Vorstunde geendet hat, danach der Sollwert der Stunde selbst. Springt er um :45, gilt davor der Sollwert der Stunde, danach der der Folgestunde. Bisher nahmen zwei benachbarte Stunden mit Sprung jeweils die Werte der Nachbarstunde (z. B. 22 → 20 → 21 → 19 °C statt 22 → 21 → 20 → 19 °C). Jetzt folgt der Verlauf der Reihenfolge der Optimierer-Werte.

## 0.0.45.426

* **Dashboard: Das *) zur Quellenangabe der Börsenpreise steht jetzt hinter „Strompreis“ in der Legende statt in der Chart-Überschrift.**

## 0.0.45.425

* **Batterie netzladen: Die Ladeleistung wird nur noch durch „Max. Lade/Entladeleistung (kW)“ aus der Konfiguration begrenzt.** Bisher galt zusätzlich der aktuelle Wert des Ladelimits in Home Assistant, den shyft-power selbst setzt – dadurch konnten viel zu kleine Werte wie 0,1 kW entstehen. Greift eine Begrenzung, passt auch der angezeigte Ziel-Ladestand dazu.

## 0.0.45.424

* **Auto laden: Das Aktions-Log ist kürzer.** Bei der Viertelstunden-Steuerung steht nur noch die Zeile „Viertelstunden-Plan (preisoptimiert): …“ im Log; die Einzelmeldungen zu Pausieren, Fortsetzen und Ladekontrolle entfallen (Fehler werden weiterhin protokolliert).

## 0.0.45.423

* **Verlauf: Der Geräte-Filter heißt jetzt „Auto“ statt „Wallbox“.**

## 0.0.45.422

* **Viertelstunden-Steuerung ist immer aktiv.** Die Option zum Ab- und Anschalten (`quarterHourControl`) ist komplett entfernt; Auto laden, Warmwasser und Heizung steuern immer viertelstündlich.

## 0.0.45.421

* **Geräte­steuerung: Die „¼ h“-Häkchen sind wieder entfernt.**

## 0.0.45.420

* **Börsenpreise jetzt in Viertelstunden (Quelle: Energy-Charts statt Awattar).** Der Börsen-Strompreis kommt von Energy-Charts (Fraunhofer ISE, Daten der Bundesnetzagentur | SMARD.de, CC BY 4.0) in 15-Minuten-Auflösung. Der Stundenpreis für den Optimierer ist der Durchschnitt der vier Viertelstundenpreise (identisch zum bisherigen Awattar-Stundenpreis); Optimierer-Eingabe, Brutto-/Netto-Rechnung, Aufschläge und Bubbles Preisprognose jenseits des veröffentlichten Fensters bleiben unverändert. Die Quelle steht klein unten auf dem Dashboard.
* **Dashboard: Der Strompreis-Chart zeigt die 15-Minuten-Preise.** Alle übrigen Charts (Optimierer-Linien, PV, Temperatur …) bleiben stündlich. Auch die Prüfzeilen beim dynamischen Tarif zeigen die laufende Viertelstunde.
* **Zeitfenster (Hoch-/Niedertarif, Modul 3) sind auf 15 Minuten genau eingebbar** (z. B. 17:30–19:15 Uhr). Bestehende Eingaben bleiben unverändert gültig. Der Einspeisepreis bei Direktvermarktung rechnet ebenfalls mit Viertelstundenpreisen.
* **Ist-Kosten viertelstundengenau.** Das Energie-Archiv rechnet Netzbezug und Einspeisung je Viertelstunde mit dem jeweiligen Viertelstundenpreis (dynamische Tarife werden so abgerechnet); die Einsatzplan-Kachel „Kosten“ nutzt diese Werte für vergangene Stunden.
* **Auto laden: günstigste Viertelstunden zuerst.** Der Optimierer plant weiter stündlich; die Energie jeder Stunde wird innerhalb der Stunde auf die günstigsten Viertelstunden gelegt, nur der Rest geht in teurere. Pausierte Energie wird auf die übrigen Viertelstunden umgelegt, höchstens zwei Wechsel (laden/pausieren) je Stunde, die Phasenzahl bleibt innerhalb der Stunde gleich. Der Plan und jede Umstellung stehen im Log der Aktion, der Gewinn steckt in der Ersparnis.
* **Warmwasser: Start um 15/30 Minuten verschieben.** Fällt der Preis in den ersten 15/30 Minuten stärker, als er in der Stunde danach steigt, startet der Vorgang (bei mehreren Stunden hintereinander der ganze Vorgang) später; sonst wie bisher zur vollen Stunde. Nicht bei überwiegend PV-betriebenen Stunden.
* **Heizung: Preissprung innerhalb der Stunde.** Springt der Preis innerhalb einer Stunde um mehr als 4 Cent, richtet sich der Abschnitt vor dem Sprung nach dem Sollwert der Vorstunde, der Abschnitt danach nach dem der Folgestunde. Sonst keine Änderung.
* **Neuer Schalter „¼ h“** an den Karten „Auto laden“, „Warmwasser“ und „Heizung“ auf der Gerätesteuerung-Seite: die Viertelstunden-Steuerung lässt sich je Aktionstyp ausschalten (Standard: an).
* **Der Aktions-Abgleich (Starten/Beenden/Verlängern) läuft jetzt alle 15 Minuten** statt nur zur vollen Stunde, damit verschobene und geteilte Aktionen zur Viertelstunde beginnen und enden.
* **Auto laden: Der Ladevorgang stoppt zur vollen Stunde nicht mehr, solange die Phasenzahl gleich bleibt.** Unterscheiden sich zwei aufeinanderfolgende Stunden nur in der Ladeleistung (beide 1-phasig oder beide 3-phasig), wird die laufende Aktion verlängert und nur die Stromstärke an der Wallbox angepasst – kein Beenden und kein Neustart mehr. Die Leistungsänderung steht im Log der Aktion. Nur bei einem Wechsel zwischen 1 und 3 Phasen wird weiterhin gestoppt und neu gestartet, weil die Wallbox die Phasenzahl nur im Stillstand umstellen kann.
* **Einsatzplan: neue Kachel „Kosten“ (als erste, vor „Stromverbrauch“).** Sie zeigt Netzbezug mal Strompreis minus Einspeiseerlös, für heute und morgen. Vergangene Stunden zählen mit den gemessenen Werten, ab der laufenden Stunde gilt der Plan des Optimierers. Ist der Wert negativ (Einspeiseerlös höher als der Bezug), heißt die Kachel „Kosten/Ertrag“.

## 0.0.45.419

* **Fix: Link "Jetzt aktualisieren" im Update-Hinweis führte weiterhin auf eine 404-Seite.** Seit Home Assistant 2026.2 heißen Add-ons „Apps“, und die alten `/hassio/addon/...`-Seiten gibt es nicht mehr. Der Link zeigt jetzt auf die Detailseite der App unter `/config/app/<slug>/info`.

## 0.0.45.418

* **Fossil-Kachel: Info-Text** – die Summenzeile „Strom“ (Wärmepumpe + Auto) heißt jetzt „Zusammen“, damit sie nicht mit dem Haushaltsstromverbrauch verwechselt wird.

## 0.0.45.417

* Änderung aus 0.0.45.416 (Ausreißerfilter für die simulierte Innentemperatur im Raumtemperatur-Chart) zurückgenommen, damit die Ursache des T_i-Ausreißers sichtbar bleibt und gefunden werden kann.

## 0.0.45.415

* **Fossil-Kachel: Info-Text gekürzt** (Einleitung, „simuliert“ statt COP-Hinweis, kürzere Schlusszeile).

## 0.0.45.414

* **Außentemperatur-Chart zeigt negative Werte:** Die y-Achse reicht jetzt ins Negative, sobald die Reihe Werte unter 0 enthält (vorher wurde bei 0 abgeschnitten). Eine gestrichelte Null-Linie markiert dann den Nullpunkt. Gilt für alle Prognose-/Ist-Charts.

## 0.0.45.413

* **TEST: Add-on-Name und Seitenleisten-Titel wieder „shyft-power (TEST)“.** Beim Release 0.0.45.404 (Name/panel_title für `main` zurückgesetzt) ging die Test-Kennzeichnung auch auf `test` verloren. Beim nächsten Release nach `main` muss der Name wieder auf „shyft-power“ (ohne `panel_title`) zurückgesetzt werden.

## 0.0.45.412

* **Fix: Das „?“-Popup bei „Ersparnis ggü. fossil“ schließt sich nicht mehr von selbst.** Der 30-Sekunden-Refresh baut die Kachel neu auf und hat das Popup dabei geschlossen; der geöffnete Zustand bleibt jetzt erhalten, bis man daneben tippt oder erneut auf die Kachel.

## 0.0.45.411

* **Heizstab: Kachel klappt auf, wenn man „Heizstab steuern“ einschaltet und der Heizstab noch nicht vollständig eingerichtet ist** (kein Gerät gewählt oder Pflichtfelder fehlen).

## 0.0.45.410

* **Lade-Kreis beim Zurückholen der App aus dem Hintergrund zuverlässiger.** Die Rückkehr wird jetzt zusätzlich über Fokus-, Resume- und Timer-Verzögerungs-Erkennung bemerkt (manche Handy-WebViews melden keine Sichtbarkeitsänderung), und der Kreis bleibt mindestens kurz sichtbar, auch wenn die Daten sehr schnell da sind.

## 0.0.45.409

* **Fossil-Vergleich sitzt jetzt als Kachel „Ersparnis ggü. fossil“ (Heute | Morgen) im Einsatzplan, direkt hinter „Stromertrag“** – statt als eigener Abschnitt. Ein „?“ öffnet per Mouseover (am Handy per Tippen) die Herleitung der Werte. Die Quellenangaben stehen nicht mehr in der App.

## 0.0.45.408

* **Fossil-Kachel: COP jetzt direkt aus dem Optimierer.** Heizen nutzt die Spalte „COP“ des Optimierer-Ergebnisses je Stunde, Warmwasser denselben Ansatz wie das Julia-Modell (aus der mittleren Speichertemperatur und der Außentemperatur; Heizstab: COP 1) – statt einer festen Annahme.

## 0.0.45.407

* **Neue Dashboard-Kachel „Ersparnis vs. fossiler Haushalt“ (unter dem Einsatzplan) und neue Spalte „Ersparnis fossil ggü. Ist“ im Analyse-Tab.** Verglichen wird über den ganzen Optimierungszeitraum ab heute 0 Uhr: Was hätten Gas (statt Wärmepumpe) und Benzin E10 (statt E-Auto) gekostet – gegenüber dem Strom, den Wärmepumpe und Auto verbrauchen? Die Verbräuche stammen aus dem Optimierer-Ergebnis (nicht aus Home Assistant); für die schon vergangenen Stunden von heute wird deren Anteil am Gesamtverbrauch als Quote auf den gemessenen Verbrauch angewendet. Gas rechnet mit 92 % Kesselwirkungsgrad aus der von der Wärmepumpe gelieferten Wärme (COP je Stunde aus dem Optimierer), der Benzinverbrauch wird aus dem in der Konfiguration eingetragenen Auto-Verbrauch (kWh/100 km) abgeleitet. Gas- (Destatis) und E10-Preis (Tankerkönig, Berlin-Mitte, CC BY 4.0) holt das Add-on höchstens einmal pro Woche aus shyft-power. Ohne shyft_access_key (Demomodus) zeigt die Kachel einen Beispielwert. Alles sind Näherungen – die Annahmen stehen als Fußnote in der Kachel.

## 0.0.45.406

* **Neu: Klare Meldung bei ungültigem shyft_access_key.** Lehnt shyft-power die Optimierungsanfrage mit „401 Invalid or expired token“ ab, stand im Dashboard nur „Noch keine Dashboard-Daten von shyft-power vorhanden – die nächste stündliche Aktualisierung steht noch aus.“, und es kam nie eine Optimierung. Jetzt erscheint „Probleme mit deinem shyft_access_key. Bitte wende dich an den shyft-Service: info@shyft-power.com.“ im Dashboard und in der Problemkarte. Der Log-Versand wird hier bewusst nicht angeboten, da er denselben abgelehnten Schlüssel nutzt und ebenfalls scheitern würde. Die Meldung verschwindet, sobald shyft-power die Anfrage wieder annimmt.
* **Hilfe-Chat: „Log senden“ wird im Demomodus nicht mehr angeboten.** Ohne echtes shyft-power-Konto (kein shyft_access_key) kann der Log-Versand nicht funktionieren. Die Zeile „Du kannst uns bei einem Problem deine Log-Dateien senden“ und das Support-Angebot der KI erscheinen daher erst mit echtem Konto; im Demomodus bleibt der Hinweis auf die E-Mail an info@shyft-power.com.

## 0.0.45.405

* **Fix: Vor der ersten Optimierung erschien die Meldung „‚Sonstiger Verbraucher‘ weicht ab: Shyft erwartet ‚off‘, gemessen wird ‚on‘“ (und entsprechende für die Batterie).** Der Soll-Ist-Abgleich nahm im Ruhezustand ohne laufende Aktion automatisch „aus“ als Soll an – auch wenn shyft noch nie optimiert und das Gerät nie gesteuert hatte (z. B. weil es von Hand an ist). Jetzt gibt es diese Ruhezustands-Erwartung erst, wenn mindestens eine Optimierung von shyft-power empfangen wurde. Der Abgleich während laufender Aktionen ändert sich nicht.

## 0.0.45.404

* **Fix: Eingaben (z. B. Batterie-Kapazität und Mindest-Ladestand) gingen beim Speichern verloren, das Feld blieb rot.** Beim Öffnen und Anklicken von Feldern löst die Konfigurationsseite mehrere Speicherungen kurz hintereinander aus. Sie benutzten dieselbe Zwischendatei – eine Speicherung scheiterte dann mit „No such file or directory: config.json.tmp“ (HTTP-Fehler 500), ihr Wert wurde nicht abgelegt, und die Seite fiel auf den Standardwert zurück. Jetzt hat jede Speicherung ihre eigene Zwischendatei, und gleichzeitige Speicherungen laufen nacheinander ab, sodass keine ältere eine neuere überschreibt.

## 0.0.45.403

* **Wallbox: Der rote Hinweis „Bitte Gerätesteuerung testen“ erscheint jetzt auch über dem Test-Button „Laden starten und beenden“.** Er wurde nur einmal beim Aufbau der Kachel bewertet – war die Ladesteuerung da noch leer und wurde erst danach ausgefüllt (von Hand oder per Vorschlag), blieb der Hinweis versteckt. Jetzt wird er nach jedem Speichern neu bewertet.

## 0.0.45.402

* **„Optimierung anstoßen“ und die Hinweise dazu schweben jetzt am unteren Bildrand.** Solange noch Steuerungen getestet werden müssen (oder noch kein eigenes Gerät eingerichtet ist) und die erste Optimierung noch nicht angekommen ist, bleiben der Button und die Liste „… wurde noch nicht erfolgreich getestet“ am unteren Rand der Konfigurationsseite sichtbar – auch am Handy (dort mit kleinerer Schrift und begrenzter Höhe, rechts Platz für das Hilfe-Symbol). Danach liegt der Block wieder wie gewohnt am Seitenende.

## 0.0.45.401

* **Auch der Hinweis oben auf dem Dashboard sagt jetzt „Noch X Schritte, bis shyft bei dir eingerichtet ist“.** Bis zur ersten empfangenen Optimierung steht im Banner unter der Navigation dieselbe einladende Formulierung wie in der Karte darunter statt „X Probleme erfordern deine Aufmerksamkeit“.

## 0.0.45.400

* **Einrichtungs-Hinweis auf dem Dashboard klingt jetzt einladender.** Solange noch keine Optimierung von shyft-power empfangen wurde, steht über der Liste nicht mehr „5 Probleme erfordern deine Aufmerksamkeit:“, sondern „Noch 5 Schritte, bis shyft bei dir eingerichtet ist:“ (bei einem Schritt: „Noch 1 Schritt, …“). Sobald die erste Optimierung angekommen ist, gilt wieder die bisherige Formulierung.

## 0.0.45.399

* **Der Lade-Kreis erscheint jetzt auch, wenn die Daten im Hintergrund nachladen.** Bisher drehte sich der Kreis oben nur beim Herunterziehen der Seite. Jetzt zeigt er sich auch beim Öffnen der App (erstes Laden des Dashboards) und wenn du zur App zurückkehrst und das Dashboard (oder die Gerätesteuerung) sich aktualisiert – er dreht, bis die Daten da sind. Die regelmäßige Auffrischung alle 30 Sekunden bleibt unauffällig ohne Kreis.

## 0.0.45.398

* **Fehlende Sensor-Zuordnung bricht die Übertragung an shyft-power nicht mehr ab.** Fehlte in der Konfiguration ein Sensor-Schlüssel ganz (nicht nur leer) – z. B. „Warmwasser: Solltemperatur“ bei einer Anlage ohne Wärmepumpe –, brach das Einsammeln der Live-Werte mit einem Fehler ab (im Log: „Neubewertung 'input_csv_missing_data' fehlgeschlagen: KeyError('heatpump_dhw_target_temp')“). Dadurch wurde auch die stündliche Übertragung an shyft-power nicht ausgeführt, und es kam keine Optimierung zustande. Ein fehlender Schlüssel gilt jetzt wie ein nicht zugeordneter Sensor und wird übersprungen.

## 0.0.45.397

* **Abgelehnte Aufrufe an shyft-power stehen jetzt im Log.** Antwortet shyft-power auf einen Aufruf (z. B. Standort, Daten, Fehlermeldungen) mit einem Fehlerstatus – etwa 401 bei ungültigem oder abgelaufenem Zugangsschlüssel –, schrieb das Add-on das bisher nur bei aktiviertem ausführlichem Logging. Jetzt steht immer eine Zeile „shyft-power hat … abgelehnt: HTTP …“ im Log.

## 0.0.45.396

* **Heizstab: Warmwasser-Solltemperatur kann eine feste Zahl sein.** Der Heizstab steuert diese Temperatur nicht selbst – bisher musste trotzdem eine Home-Assistant-Entität zugeordnet werden. Jetzt kannst du im Feld „Warmwasser: Solltemperatur (°C)“ der Heizstab-Kachel statt einer Entität auch eine Zahl zwischen 20 und 90 °C eintragen (z. B. „60“). Sie dient wie bisher als Untergrenze für die Warmwasserplanung. Zahlen außerhalb von 20–90 werden auf den Bereich begrenzt. Bei der Wärmepumpe bleibt das Feld eine Entität.

## 0.0.45.395

* **„Batterie-Aktion beenden“ muss jetzt getestet werden.** Bisher zählte der Test nicht: die Batterie in der Navigation wurde auch ohne ihn grün und „Optimierung anstoßen“ nicht gesperrt, obwohl eine nicht funktionierende Rückstellung die Batterie nach einer Aktion im falschen Modus lassen kann. Jetzt gilt „Beenden“ wie die drei anderen Batterie-Aktionen: Ist sie eingerichtet (und die drei anderen Aktionen auch), steht sie ungetestet als „Noch nicht erfolgreich getestet“ in der Navigation und sperrt die Optimierung, bis der Test bestanden ist. Bereits früher bestandene Tests von „Beenden“ gelten nicht mehr und müssen einmal wiederholt werden.
* **Der Hinweis „Bitte Gerätesteuerung testen“ steht bei den Batterie-Aktionen jetzt direkt über dem „Testen“-Button** statt unter der Überschrift der Aktion.

## 0.0.45.394

* **Konfiguration: „×“ zum Löschen sitzt wieder mittig im Eingabefeld.** Bei Feldern mit „Vorschlag“-Label saß das „×“ (und der Dropdown-Pfeil) zu tief, weil das Label die Höhe des Feldwrappers vergrößerte und die Mitte nach unten rutschte. Das Label steht jetzt unter dem Wrapper statt darin.

## 0.0.45.393

* **Hilfe-Chat: Aus dem Log-Formular kommt man wieder zur Eingabemaske der KI zurück.** Nach Klick auf „Log senden“ wurde die Eingabe für die KI dauerhaft ausgeblendet, und der Chat blieb auch bei Klick daneben offen. Jetzt gibt es im Formular „← Zurück zum Chat“ (ein schon gestartetes Logging läuft weiter, das Formular erscheint über „Log senden“ wieder), und der Chat lässt sich außerhalb wieder schließen, sobald das Formular ausgeblendet ist.
* **Log-Formular startet mit „Hallo, ich habe folgendes Problem:“.** Statt der automatisch eingetragenen Systemmeldungen (z. B. „Es wird keine Optimierung gestartet. …“) beginnt die Beschreibung mit diesem Satz. „Logging starten“ ist erst klickbar, wenn danach noch etwas ergänzt wurde.

## 0.0.45.392

* **Automations-Test der Batterie-Aktionen: „Test bedingt erfolgreich“ in Orange, verständlichere Hinweise.** Lässt sich nicht prüfen, ob die Automation `target` und `phase` erhalten hat (Home Assistant hat keinen Trace gespeichert oder die Werte stehen nicht darin), endet das Test-Popup jetzt orange mit „Test bedingt erfolgreich“ statt grün mit „Test erfolgreich“. Der Hinweis erklärt auf Deutsch, was der Trace ist, und verweist auf die Traces der Automation in Home Assistant; das Gating wird weiterhin freigegeben. Die übrigen Meldungen des Tests sind ebenfalls neu formuliert („Zielleistung“ statt `target`).

## 0.0.45.391

* **Wechsel zwischen direkter Steuerung und HA-Automation setzt die Test-Anzeige zurück.** Bisher blieb „Erfolgreich getestet“ (bzw. eine Fehlermeldung) und der grüne Haken stehen, wenn man per Link zwischen „Direkte Steuerung“ und „Per Home-Assistant-Automation steuern“ wechselte, obwohl der Test nur für die jeweils andere Variante gilt. Jetzt zeigt die gewählte Variante nur ihr eigenes Testergebnis; wechselt man zurück, erscheint das frühere Ergebnis wieder (solange man die andere Variante nicht inzwischen getestet hat). Gilt für Batterie-Aktionen, Heizung Soll-Temperatur, Sonstigen Verbraucher, Warmwasser und Auto laden.

## 0.0.45.390

* **Community-Vorschläge: Label „Vorschlag“ verschwindet auch beim „Sonstigen Verbraucher“, sobald dessen Test bestanden ist.** Auf der Konfigurationsseite blieb das gelbe „Vorschlag“-Label bei dieser Kachel dauerhaft stehen, weil ihr Test nicht berücksichtigt wurde. Im Dropdown bleibt das Label unverändert erhalten.

## 0.0.45.389

* **Batterie-Aktionen: Testen-Button auch für die Variante „Per Home-Assistant-Automation“.** Bisher gab es für die Automations-Variante keinen Testen-Button, obwohl „Bitte Gerätesteuerung testen“ dastand. Jetzt löst der Test die hinterlegte Automation mit Testwerten aus (`phase = start`, `target = 0,5 kW`; bei „Batterie-Aktion beenden“ `phase = stop`) und prüft, dass sie existiert und eingeschaltet ist, wirklich ausgeführt wurde (`last_triggered`) und – soweit der Trace lesbar ist – ohne Fehler lief und `target`/`phase` erhalten hat. Was die Automation danach am Gerät tut, kann Shyft nicht prüfen. Ist kein Trace verfügbar, genügt der Nachweis der Ausführung.

## 0.0.45.388

* **Community-Vorschläge: jeder bestandene Test meldet, was noch nicht gemeldet wurde, und der Command Timeout geht mit.** Bisher meldete nur ein Test, bei dem sich die Konfiguration seit dem letzten bestandenen Test geändert hatte; war eine Steuerung schon einmal bestanden, kam danach nie eine Meldung. Jetzt meldet jeder bestandene Test, und das Add-on überspringt nur, was es selbst schon genauso gemeldet hat. Bei den Batterie-Aktionen (Entladen/Laden verschieben, Netzladen) wird außerdem der zugeordnete „Command Timeout“ mitgemeldet, und der Sensor-Check kennt ihn als Zuordnung mit plausiblem Wert.

## 0.0.45.387

* **Batterie-Tests: Erfolgsmeldung gekürzt auf „Erfolgreich getestet“.** Der Zeitpunkt („am 11.11.2026, 21:50 Uhr“) steht nur noch im Tooltip.

## 0.0.45.386

* **Community-Vorschläge: eigene Eingaben bleiben ein Vorschlag, werden aber erst nach einer Stunde zurückgespielt.** Der Add-on-seitige Filter für eigene Meldungen (0.0.45.384/385) entfällt. Stattdessen liefert shyft-power eine Zuordnung erst aus, wenn ihr Eintrag mehr als eine Stunde alt ist; später eingerichtete Nutzer sind davon nicht betroffen, weil sich das Erstellungsdatum nicht ändert. Damit taucht eine gerade eingegebene Entität nicht sofort mit dem Label „Vorschlag“ im eigenen Feld auf.

## 0.0.45.385

* **Community-Vorschläge: shyft-power liefert keinen Zähler mehr mit.** Der öffentliche Abruf enthielt bisher je Vorschlag, wie oft er gemeldet wurde, und ließ so Rückschlüsse auf die Nutzerzahl zu. Jetzt kommen nur noch Slot und Zuordnung, sortiert nach Häufigkeit; die Rangfolge (Platz 1 bis 3) ergibt sich aus der Reihenfolge. Eigene Meldungen eines Add-ons werden ihm dadurch nie als Vorschlag zurückgespielt, auch nicht, wenn andere dieselbe Zuordnung ebenfalls gemeldet haben.

## 0.0.45.384

* **Community-Vorschläge: eigene Meldungen kommen nicht mehr als „Vorschlag“ zurück.** Gab man selbst eine Entität ein und wurde sie (nach einem Test oder dem Sensor-Check) gemeldet, tauchte sie kurz darauf mit dem Label „Vorschlag“ im eigenen Feld auf. Jetzt merkt sich das Add-on, was es selbst gemeldet hat, und zeigt eine Zuordnung nicht an, wenn sie nur von diesem Add-on stammt (Zähler 1). Haben mindestens zwei Nutzer dieselbe Zuordnung gemeldet, bleibt sie ein Vorschlag. Vorschläge anderer Nutzer erscheinen weiter schon ab dem ersten Nutzer.

## 0.0.45.383

* **Community-Vorschläge: „Vorschlag“-Label erscheint nur noch einmal.** Wurde eine Kachel kurz hintereinander zweimal gebaut, lief die Vorbelegung zweimal und hängte ein zweites Label an dasselbe Feld. Ein bereits markiertes Feld (bzw. Rezept) wird jetzt übersprungen.

## 0.0.45.382

* **Info-Text „Netz: Aktuelle Leistung“ (Strom-Kachel) gekürzt.** Der Text erklärt jetzt knapp: Bezug und Einspeisung können als getrennte Entitäten angegeben werden, und ein zusätzlich am Wechselrichter befüllter Netz-Sensor wird mit dem jeweils aktuellsten Wert beider Quellen genutzt.

## 0.0.45.381

* **Community-Vorschläge auch für Sensoren ohne Aktionstest (Wechselrichter, Netzsensor, Batterie-, Wallbox- und Auto-Sensoren).** Bisher wurde nur nach einem bestandenen Aktionstest gemeldet, Kacheln ohne Aktion lieferten deshalb nie Vorschläge. Jetzt prüft das Add-on kurz nach dem Start und danach alle 6 Stunden, ob ein zugeordneter Sensor der gewählten Integration gerade einen plausiblen Wert liefert (z. B. Leistung in sinnvollem Bereich, Ladestand 0–100 %, An/Aus), und meldet ihn anonym als Schlüssel aus Integration und Entitätsname. Je Zuordnung geht die Meldung nur einmal (bzw. nach einer Änderung erneut) raus. Nicht gemeldet werden Demo-Geräte, feste An/Aus-Werte, Skripte/Helfer und Sensoren ohne gültigen Wert.

## 0.0.45.380

* **Community-Vorschläge im Dropdown ganz oben mit Label „Vorschlag“.** Die bis zu drei häufigsten Vorschläge stehen im Entitäten-Dropdown als erste Einträge (bei geteilter Liste unter „Passende Sensoren“) mit einem kleinen Label „Vorschlag“. Sie bleiben dort auch, wenn die Liste neu aufgebaut wird; vorher waren sie nicht zu sehen.
* **Bei der Ersteinrichtung ersetzt ein Vorschlag auch den Standardwert „An“.** „Warmwasserbereitung aktiviert“ und „Heizung aktiviert“ starten bei einer neuen Wärmepumpe mit „An“ und galten deshalb nicht als leer. Gibt es einen Community-Vorschlag, wird er jetzt gesetzt; ohne Vorschlag bleibt „An“. Bei bereits eingerichteten Geräten ändert sich nichts.

## 0.0.45.379

* **Community-Vorschläge: kein roter Rand mehr um vorbelegte Felder.** Der Abruf der Vorschläge dauert einige Sekunden. Die roten „Pflichtfeld fehlt“-Rahmen stammten noch vom Aufbau der Kachel mit leeren Feldern und blieben um den gelben Vorschlag stehen, bis die Seite neu geladen wurde. Nach dem Vorbelegen werden die Pflichtfelder jetzt sofort neu bewertet.

## 0.0.45.378

* **Community-Vorschläge: leere Ergebnisse werden nicht mehr bis zum Neuladen der Seite zwischengespeichert.** War shyft-power beim ersten Abruf nicht erreichbar, blieben die Felder bis zum Neuladen rot und leer, auch wenn der Abruf danach wieder funktionierte. Das Add-on-Log nennt jetzt je Abruf, wie viele Vorschläge aus shyft-power kamen und wie viele zu den eigenen Entitäten passen.

## 0.0.45.377

* **Community-Vorschläge: eigene Skripte, Automationen, Szenen, Gruppen, Templates und Helfer werden nicht mehr gemeldet oder vorbelegt.** Bisher ging bei „Heizung Soll-Temperatur“ das vom Add-on selbst angelegte Hilfsskript (`script.shyft_heizung_soll_temperatur`) als Vorschlag nach Bubble. Das gibt es beim nächsten Nutzer nicht von allein. Gemeldet werden nur Entitäten und Befehle der Integration selbst (z. B. der Warmwasser-Befehl `button.press` auf „Activate one-time charge“).

## 0.0.45.376

* **Warmwasserbereitung: nach bestandenem Test nur noch das grüne Häkchen.** Wie bei der Heizung entfällt die grüne Erfolgsmeldung samt Hinweis „Der Test beendet die Warmwasserbereitung nicht. Bitte manuell beenden!“. Schlägt der Test fehl, aber die Warmwasserbereitung wurde schon aktiviert, steht der Hinweis weiter bei der Fehlermeldung.

## 0.0.45.375

* **Community-Vorschläge für Zuordnungen.** Nach einem erfolgreichen Aktionstest meldet das Add-on anonym an shyft-power, welche Entitäten (und bei „Warmwasser“/„Auto laden“ welche Service-Rezepte) für die gewählte Integration funktioniert haben – als stabiler Schlüssel aus Integrations-Domain und `translation_key`/`original_name`, nicht als umbenennbare `entity_id`, ohne Zahlenwerte, Geräte-IDs oder Nutzerbezug. Mit dem letzten bestandenen Test einer Kachel gehen auch deren übrige Sensoren mit. Ein unveränderter Wiederholungstest meldet nichts. Wählt ein neuer Nutzer dieselbe Integration, werden leere Sensor-/Steuerungsfelder mit dem häufigsten Vorschlag belegt (nur Entitäten, die er hat; bei mehreren gleichen die erste), gelb markiert mit Badge „Vorschlag“; Platz 2 und 3 stehen oben im Dropdown. Die Markierung verschwindet nach Änderung des Felds oder erfolgreichem Test. Auch die Rezepte „Warmwasserbereitung“ und „Auto laden“ (Befehl, Entität und feste Auswahlwerte je Stufe) werden vorbelegt und gelb markiert, sofern die Befehle in Home Assistant existieren; die Geräte-ID setzt das Add-on selbst ein. Gibt es mehrere passende Rezepte, wird das häufigste eingetragen und die Plätze 2 und 3 stehen in einer Auswahl „Vorschlag 1 von 3“ am Badge zur Verfügung.

## 0.0.45.374

* **Warmwasserbereitung: roter Hinweis „Bitte Gerätesteuerung testen“ erscheint jetzt, sobald ein Befehl gewählt ist.** Der Hinweis wurde bisher erst nach einem Neuladen der Seite angezeigt, weil sein Listener am Befehlsfeld beim Aufbau der Kachel noch ins Leere lief. Auch das Leeren des Felds über das „×“ löst jetzt die Neubewertung aus.
* **Heizung Soll-Temperatur: „Volle Individualität: Per Home-Assistant-Automation steuern“.** Wie bei den anderen Steuerungen lässt sich statt der direkten Entität eine eigene Automation hinterlegen (Zielwert als `{{ target }}`). Der Test löst die Automation mit der Standard-Temperatur aus; was sie danach tut, kann Shyft nicht prüfen.
* **„Optimierung anstoßen“ ist gesperrt, solange eine eingerichtete Steuerung nicht erfolgreich getestet ist.** Über dem Button steht je ungetesteter Aktion ein Hinweis mit Link zur Gerätekachel (testen oder Gerät entfernen). Die Hinweise oben auf der Seite (inkl. Zähler) gab es schon und werden nach jedem Test sofort neu bewertet.
* **Neuer Hinweis „Nächster Schritt: Gerätesteuerung testen“** auf der Konfigurationsseite und im Dashboard, solange noch kein shyft-power-Konto existiert, aber ein echtes Gerät eingerichtet ist. Das Konto (Token) legt das Add-on automatisch nach dem ersten erfolgreichen Test an und stößt die erste Optimierung selbst an – ein manuelles „Optimierung anstoßen“ ist dafür nicht nötig.

## 0.0.45.373

* **Konfiguration: Entitäts-Dropdown zeigt bei hinterlegter Entität die volle Liste.** Beim Öffnen eines Entitäts-Felds mit bereits gesetztem Wert wird dieser nicht mehr als Suchtext gewertet, sondern wie ein leeres Feld behandelt: Das Dropdown zeigt alles, was auch bei leerem Feld erscheint. Gefiltert wird erst, sobald du tippst.

## 0.0.45.372

* **Fix: Hilfsskripte (z. B. `script.shyft_heizung_soll_temperatur`) verschwinden nicht mehr, wenn mehrere shyft-Add-ons in einer Home-Assistant-Instanz laufen.** Die Skript-Namen sind für alle Instanzen gleich. Beim Start löschte ein Add-on mit leerer Zuordnung das Skript einer anderen Instanz, und die Aktion „Heizung Soll-Temperatur“ scheiterte mit „Hilfsskript existiert nicht“. Jetzt löscht das Add-on beim Start nie mehr ein Skript (es legt fehlende nur an bzw. aktualisiert sie). Beim Speichern einer geleerten Zuordnung wird nur ein Skript gelöscht, das dieses Add-on selbst angelegt hat. Dafür trägt jedes automatisch verwaltete Skript in der `description` den Slug seines Add-ons (`shyft-addon-owner=<slug>`). Ältere Skripte ohne Markierung werden nur gelöscht, wenn hier vorher eine Entität zugeordnet war. Skript-Namen und Konfiguration bleiben unverändert, eine Migration ist nicht nötig.

## 0.0.45.371

* **Base Case: E-Auto ohne festen Ladeverlust, Selbstentladung 0,0004.** Der Optimierer (Server 0.46.31.0, `OPTIMIZER_VERSION` v52) rechnet den festen Ladeverlust von 0,2 kWh je Ladestunde nicht mehr mit und setzt die Selbstentladung des Autos von 0,00004 auf 0,0004 je Stunde (ca. 30 W bei 75 kWh). Der Base Case in `base_case.py` zieht nach: `EV_FIXED_LOSS_KWH` ist 0, `EV_LOSS` ist 0,0004. Damit stimmen die Ladestände von Base Case und Optimierer-Plan im Vergleich wieder überein. Die Schwelle, ab der der Base Case ein Komfort-Defizit unter `ev_soc_norm` nachlädt, bleibt bei 0,2 kWh (neue Konstante `EV_CHARGE_HYSTERESIS_KWH`), das Regelverhalten ändert sich also nicht. Reihenfolge beim Ausrollen: erst Server 0.46.31.0, dann dieses Add-on.

## 0.0.45.370

* **Strompreisprognose: Sicherheitsaufschlag auf den Einkaufspreis, wachsend mit dem Vorlauf.** Zusätzlich zum Niveauausgleich an der Naht (0.0.45.364) wird jede Prognosestunde ab der letzten Stunde mit echtem Day-ahead-Preis um einen Aufschlag angehoben (brutto): 1 ct am Anfang, 1,5 ct nach 4 h, 2 ct nach 15 h, 3 ct ab 24 h, dazwischen linear (`FORECAST_MARKUP_POINTS`). Hintergrund: Die Prognose liegt in den billigsten Stunden meist zu niedrig, der Optimierer wartete deshalb auf scheinbar günstige Prognosestunden (z. B. für die Auto-Ladung), die beim Näherkommen teurer wurden, und schob die Ladung immer weiter. Jetzt wird nur noch auf prognostizierte Stunden gewartet, die deutlich günstiger sind. Wirkt nur auf den Einkaufspreis (nicht auf die Einspeisevergütung, auch nicht bei Direktvermarktung) und nur auf Bubbles Prognose, nicht auf echte Preise.

## 0.0.45.369

* **Laderegel: kürzerer Hilfetext.** Der Hinweis zur Laderegel erklärt jetzt in drei Sätzen: Sofortladen unter 10 %, ausreichend Ladung für geplante Fahrten und opportunistisches Laden bei niedrigen Preisen („sehr günstig“ vs. „Komfort“).

## 0.0.45.368

* **Dashboard: Hinweise unter Warmwasser und Raumtemperatur.** Liegt der Warmwassertank mindestens 3 °C unter der Untergrenze, die der Optimierer ansetzt (`hw_soc_min`), startet die Prognose bei dieser Untergrenze statt beim Ist-Wert. Der Chart weist dann darauf hin, an der Wärmepumpe sicherzustellen, dass die Mindesttemperatur immer eingehalten wird (mit Link zur Sensor-Zuordnung der Warmwasser-Solltemperatur). Liegt die Raumtemperatur mindestens 0,2 °C unter der Solltemperatur, erscheint unter dem Raumtemperatur-Chart der Hinweis, dass die Heizkurve der Wärmepumpe zu niedrig eingestellt sein kann. Bei deaktiviertem Warmwasser bzw. deaktivierter Heizung werden die Hinweise nicht gezeigt.

## 0.0.45.367

* **TEST: Add-on-Name und Seitenleisten-Titel wieder „shyft-power (TEST)“.** Beim Merge in 0.0.45.363 ging `name`/`panel_title` auf `test` verloren (Konflikt in `config.yaml`, die `main`-Zeile blieb stehen). Außerdem trugen `main` und `test` danach dieselbe Version 0.0.45.366, sodass das vom `main`-Build erzeugte Image (ohne „TESTUMGEBUNG“-Sticker) das des `test`-Builds überschreiben konnte. Mit der neuen Version kommt das Image nur noch vom `test`-Build, der Eck-Sticker erscheint wieder. Beim Release nach `main` muss der Name weiterhin auf „shyft-power“ zurückgesetzt werden.

## 0.0.45.366

* **Heizung Soll-Temperatur: echte Fehlerursache statt „400: Bad Request“.** Lehnt Home Assistant den Skriptaufruf ab (z.B. Wert außerhalb des erlaubten Bereichs), stand die Ursache weder in der REST-Antwort noch im System-Log – die Aktionskarte zeigte nur `POST /api/services/script/... failed: 400 400: Bad Request`. Das Add-on liest die Ursache jetzt zusätzlich aus dem Skript-Trace von Home Assistant, hängt Zielwert und Entität an die Meldung an und schreibt den Fehler ins Add-on-Log sowie ins Home-Assistant-Log (Logger `shyft`).
* **Fix: Dashboard aktualisierte sich nach dem Öffnen nicht mehr automatisch.** `getJson` hatte kein Timeout. Blieb ein Request hängen (Standby, WLAN-Wechsel, Ingress antwortet nicht), blieb `loadDashboard` dauerhaft „in Arbeit“ und der 30-Sekunden-Refresh sowie der Refresh beim Sichtbarwerden kamen nie mehr durch – bis zum manuellen Neuladen. Jetzt bricht jeder Request nach 30 s ab (der nächste Refresh versucht es neu), und beim Wiederherstellen der Seite aus dem Back-Forward-Cache (`pageshow`) wird sofort aktualisiert.

## 0.0.45.365

* **Warmwasser-Abweichung: Meldung erst ab mehr als 4 °C, Temperaturen in ganzen Grad.** Die Push-Nachricht „Warmwasser-Solltemperatur weicht ab“ kommt nur noch bei mehr als 4 °C (vorher 1,5 °C) Unterschied zwischen Soll und Ist; die Werte sind auf ganze Grad gerundet.
* **Fix: Auto-Ladestand 0 % im Optimierer.** Meldete der Sensor „unavailable“/„unknown“, ging dieser Text an den Optimierer und wurde als 0 % gewertet. Bei allen Zahlen-Sensoren geht jetzt nie Text raus (ungültige Werte werden weggelassen); beim Auto-Ladestand gilt der zuletzt gültige Wert weiter.
* **Fix: Kein Laden, wenn das Auto nicht eingesteckt ist.** Meldet die Wallbox „nicht verbunden“, wird kein Startbefehl gesendet. Ist das Auto zum Startzeitpunkt einer „Auto laden“-Aktion nicht eingesteckt, wird die Aktion kommentarlos gelöscht.

## 0.0.45.364

* **Strompreisprognose: Differenz an der Nahtstelle schmilzt nicht mehr ab, plus fester Abzug für den Mitternachtsrückgang.** Eine Auswertung von 668 gespeicherten Bubble-Läufen (seit Dez 2024) gegen die später veröffentlichten Preise zeigt: Die Prognose liegt im Mittel 1,5 ct (Winter 25/26: 2 ct) zu niedrig, seit August 2026 sogar 4–5 ct, und der Fehler wächst mit dem Vorlauf; an den 5 billigsten Stunden eines Tages liegt sie an 70–80 % der Tage zu niedrig. Der Anker an der Nahtstelle (letzter echter Preis gegen erste Prognosestunde) beseitigt diesen Niveaufehler fast vollständig, aber nur, wenn er nicht abschmilzt: mit 0,1 ct/h blieben nach 2–3 Tagen wieder 2–4 ct Fehler übrig. Die Differenz bleibt deshalb jetzt über den ganzen Prognosezeitraum konstant (`BUBBLE_BIAS_MELT_PER_HOUR_EUR = 0`). Außerdem wird vom letzten echten Preis der übliche Preisrückgang von 23 auf 0 Uhr abgezogen (`BUBBLE_MIDNIGHT_STEP_EUR`, 0,5 ct netto = Mittel über 660 Tage; seit August 0,9 ct, Winter 0,26 ct), damit dieser normale Rückgang nicht als Niveaufehler aufgeschlagen wird. Gilt nur, wenn Bubbles Reihe selbst bis zur Naht echte Preise enthält (price_origin „market“); ist Awattar weiter als Bubble, bleibt es beim Prognosefehler an der letzten Awattar-Stunde (ohne Abzug, ohne Abschmelzen). Das Log nennt jetzt „bleibt über den ganzen Prognosezeitraum unverändert“ und den Abzug.

## 0.0.45.363

* **Strompreisprognose: kein Sprung mehr am Ende der echten Day-ahead-Preise.** Bubbles Prognose (energyforecast.de) besteht vorn aus echten Day-ahead-Preisen (`price_origin` „market“) und danach aus Prognosewerten („forecast“), die nicht an den letzten echten Preis angebunden sind. Bubble-Läufe nach der Veröffentlichung (ca. 13 Uhr) enthalten die echten Preise von morgen schon, deshalb war die Differenz an der letzten echten Stunde 0 und die Korrektur aus 0.0.45.319 hat nichts aufgeschlagen: der Preis sprang am Tageswechsel um mehrere Cent (z. B. 21,1 → 14,8 ct netto). Das Add-on liest jetzt das rohe energyforecast-JSON (`api_body` am Bubble-Objekt „Electr. Price Prediction“, kommt über `price_prediction` von `provide_input_output_csv` mit) und kennt dadurch die Grenze zwischen echten und prognostizierten Preisen. Aufschlag = letzter echter Preis minus Prognose der ersten Folgestunde; der Preis läuft also ohne Sprung weiter und nähert sich der Prognose mit 0,1 Cent/kWh (netto) je Stunde. Ist Awattar weiter als Bubbles echte Preise, bleibt es beim Prognosefehler an der letzten Awattar-Stunde wie bisher. Ohne `api_body` (ältere Datensätze) gilt weiter die bisherige Awattar-Grenze. Das Log nennt „Prognose-Korrektur: …“ mit letztem echtem Preis, Vergleichswert und Differenz; der Abruf-Log nennt zusätzlich, bis wann Bubble echte Marktpreise enthält.

## 0.0.45.362

* **TEST: Eck-Sticker, Analyse-Tab und negative Ersparnis wieder sichtbar.** Der schräge „TESTUMGEBUNG“-Sticker im Dashboard, der Analyse-Tab in der Navigation und die Ersparnis-Zeile bei Aktionen mit negativer Ersparnis werden wieder angezeigt (Rücknahme der für Videoaufnahmen ausgeblendeten Version 0.0.45.360).

## 0.0.45.361

* **Neu: Sofortladen unter 10 %.** Fällt der Ladestand eines eingesteckten Autos unter 10 %, startet das Add-on die Wallbox sofort mit voller Leistung und lädt bis 12 % (2 % Puffer, damit das Auto durch den Standverlust nicht gleich wieder unter 10 % fällt) – unabhängig vom Plan des Optimierers. Bisher war die 10-%-Reserve nur eine Endbedingung bzw. Endwert-Stufe am Ende des Planungsfensters; der Optimierer durfte das Laden dafür in die günstigsten Stunden der nächsten Tage schieben, auch wenn das Auto mit 3 % in der Garage stand. Läuft gerade eine geplante „Auto laden“-Aktion oder PV-Überschussladen, steuert diese die Wallbox; endet sie vor 12 %, übernimmt das Sofortladen wieder. In der Aktionsliste erscheint es als „Auto laden“ mit dem Untertitel „Sofortladen: Ladestand unter 10 %, lädt bis 12 % (x kWh)“, ohne Ersparnis. Voraussetzung: Ladestand-Sensor des Autos und Aktion „Auto laden“ eingeschaltet (`ev_tiers.reserve_charge_decision`, Job `run_ev_reserve_charging_periodically`, Sessions in `/data/ev_reserve_actions.json`).
* **Laderegel: erste Endwert-Stufe bis 30 % statt 10 %.** Am Ende des Planungsfensters soll das Auto mindestens 30 % haben (Wert 60 ct/kWh, lädt also praktisch immer – aber in den günstigsten Stunden). Bei „sehr günstig“ geht die bisherige Reserve-Stufe bis 25 % damit in dieser Stufe auf; bei „mittel“/„Komfort“ beginnt die Reserve-Stufe bei 30 % (bis 35 % / 45 %). Die Endbedingung `EV - SOC Normal` bleibt bei 10 %.

## 0.0.45.360

* **TEST-Rollout ohne Eck-Sticker, Analyse-Tab und negative Ersparnis (vorübergehend, zum Zurückrollen gedacht).** Der schräge „TESTUMGEBUNG“-Sticker im Dashboard wird nicht mehr angezeigt, der Analyse-Tab ist ausgeblendet, und bei Aktionen mit negativer Ersparnis entfällt die Ersparnis-Zeile (Kosten ohne Optimierung | Ersparnis | Kosten mit Shyft). Alles in `www/app.js`; Zurückrollen per `git revert` dieses Commits.

## 0.0.45.359

* **Fix: Die Ist-Linie im Chart „Deine Stromkosten / -erträge“ hatte Lücken.** Eine abgelaufene Stunde wurde nur um :03 und nur mit einem aufgezeichneten Optimierungslauf archiviert; nach Neustart oder Ausfall blieb sie für immer leer. Jetzt werden fehlende Stunden der letzten 72 Stunden nachgerechnet (Netz-Sensor-Historie × Preis der Stunde, bei dynamischen Tarifen aus der Börsenpreis-Historie), stündlich und beim Laden des Dashboards (höchstens alle 10 Minuten). Stunden ohne Optimierungslauf bekommen nur Ist-Verbrauch und Ist-Kosten, Plan und Ersparnis bleiben dort leer.
* **Außentemperatur-Chart:** Die gestrichelte Prognose beginnt am letzten Ist-Punkt, zwischen „jetzt“ und der nächsten Stunde gibt es keine Lücke mehr.
* **Raumtemperatur-Chart:** Der „jetzt“-Punkt sitzt auf dem aktuellen Ist-Wert, bei einem Sprung der Solltemperatur also oben.
* **Strompreis-Chart:** Die Linie heißt jetzt „Strombezug/Einspeisung“ statt „Netzbezug/Einspeisung“.

## 0.0.45.358

* **Dashboard: Charts lassen sich vergrößern (Desktop).** Oben rechts an jedem Chart sitzt ein dezentes „Vergrößern“-Icon (am Handy ausgeblendet). Der Chart öffnet in einem Modal in Bildschirmbreite mit Rand rundherum, mit Tooltips und Legende wie im normalen Chart. Schließen per ×, Klick daneben oder Esc.
* **Wärmepumpe: „Warmwasserbereitung aktiviert“ und „Heizung aktiviert“ lassen sich fest auf „An“ oder „Aus“ stellen.** Ganz oben im Dropdown stehen jetzt die Einträge „An“ und „Aus“, für Nutzer ohne passenden Sensor. Der Info-Text erklärt: Bei „Aus“ ist die Steuerung nicht aktiviert, es werden keine Pläne gesetzt und nichts optimiert. Bei der Neueinrichtung einer Wärmepumpe steht beides auf „An“. Ohne Eintrag gilt weiterhin „An“.
* **Wärmepumpen-Kachel neu sortiert** mit Zwischenüberschriften „Warmwasser“, „Heizung“ und „System / Gebäude“ sowie je einer Gruppe „Optionale Sensoren“. Umbenannt: „Temperatur Warmwassertank (aktuell)“, „Solltemperatur (°C)“ und „Soll-Raumtemperatur (aktuell)“ (beide fett, da für die Aktion relevant), „Warmwasserbereitung aktiviert“, „Heizung aktiviert“, „Warmwasser gerade erwärmt?“ (Info: Anzeige im Dashboard), „Schwankungen Raumtemperatur / Gebäudepuffer“ und „Temperaturobergrenze, Heizungssystem“.
* **Steuerung der Wärmepumpe:** erst Warmwasser, dann Heizung. Der Test-Button der Heizung heißt „Test: Soll-Temperatur steuern“. Die Kachel „Raumtemperatur“ steht jetzt hinter der Kachel „Wärmepumpe“.
* **Konfiguration aufgeräumt (aus 0.0.45.357):** Das „Varianten“-Dropdown ist weg, die Home-Assistant-Automation steht nur noch als dezenter Textlink am Ende der Kachel zur Wahl.

## 0.0.45.357

* **Konfiguration aufgeräumt: Das „Varianten“-Dropdown ist weg.** Standard ist immer die direkte Steuerung (bei der Wallbox die dreistufige). Die Home-Assistant-Automation ist nur noch über einen dezenten Textlink am Ende der Kachel erreichbar („Volle Individualität: Per Home-Assistant-Automation steuern“, mit Info-Symbol für Experten). Der Link schaltet die Kachel auf das Automations-Feld um, ein „← Zurück zur direkten Steuerung“-Link wechselt zurück. Betrifft Sonstigen Verbraucher, Auto laden, Warmwasserbereitung und die drei Batterie-Aktionen. Bereits hinterlegte Automationen bleiben aktiv.

## 0.0.45.356

* **Fix: „Prognose im Detail“ klappt sich nicht mehr von selbst zu.** Der Aufklapp-Zustand wird jetzt dauerhaft gemerkt und nicht mehr aus dem beim 30-Sekunden-Refresh ersetzten Element gelesen. Fehlte beim Refresh kurz die Prognose, ging der Zustand vorher verloren.

## 0.0.45.355

* **Dashboard: Auto „zu Hause“ statt „abwesend“.** Ist das Auto nicht eingesteckt, meldet der Sensor „Auto - Zuhause?“ aber „Zuhause“, steht in der Energiefluss-Grafik (Desktop und Mobil) jetzt „zu Hause“ statt „abwesend“. Ohne Sensor oder bei unbekanntem Sensorzustand bleibt es bei „abwesend“.

## 0.0.45.354

* **Dashboard: PV-Ertrag „Heute“ ist jetzt der Gesamttag.** Unter dem Chart „PV-Leistung“ stand bei „Heute“ bisher nur der Rest-Ertrag ab jetzt. Jetzt zählt wie bei Morgen/Übermorgen der ganze Tag: vergangene Stunden mit der gemessenen PV-Leistung, die laufende Stunde anteilig (gemessen seit Stundenbeginn + Prognose für den Rest der Stunde), kommende Stunden mit der Prognose.
* **Konfiguration Auto: Frage „Ø Fahrleistung (km/Tag)“ entfernt.** Der Wert wurde nur als Startwert für die Verbrauchsprognose genutzt, solange noch kein Fahrtag bekannt ist. Beim Einrichten rekonstruiert das Add-on die letzten 30 Tage ohnehin aus der Home-Assistant-Historie von Wallbox-Status und Akkustand und lernt die Fahrleistung daraus. Bis dahin gelten fest 50 km/Tag; ein früher gespeicherter Wert wird ignoriert.
* **Benachrichtigungen: Erklärung zu „Geplante Ladevorgänge ankündigen“** steht jetzt im Info-Fragezeichen statt als Text unter dem Schalter.

## 0.0.45.353 – Laderegel: Auto laden nach Preis-Historie statt „günstigster Preis + 3 Cent“

Die Einstellungen „Mindestladestand“ und „Limit PV-Überschussladen“ werden durch **eine** Einstellung ersetzt: **Laderegel** (sehr günstig / mittel / Komfort). Sie entscheidet, wie voll das Auto bei günstigen Strompreisen geladen wird.

* **Neue Zielfunktion im Optimierer (Server ab 0.46.29.0).** Der Ladestand am Ende des Planungsfensters ist keine Gerade (`p_min` pro kWh) mehr, sondern eine Treppe: Ladestandsbereiche mit jeweils einem Preis, unter dem sich das Laden lohnt. Der Optimierer sucht dafür die günstigsten Stunden des Fensters heraus und wartet auf die allergünstigsten, statt loszuladen, sobald es sich irgendwie lohnt.
  * Bis 10 % lädt das Auto immer sofort (fest, früher „Mindestladestand“).
  * Reserve-Stufe (Preisgrenze: 70-%-Quantil der letzten 35 Tage, sehr günstig bis 25 %, mittel bis 35 %, Komfort bis 45 %), Komfort-Stufe (20-%-Quantil, bis 50 / 70 / 90 %), Spar-Stufe (10-%-Quantil, bis 90 %), darüber nur bei sehr billigem Strom (unter 5 Cent brutto – das gibt es fast nur bei negativen Preisen, schont den Akku).
  * Rückblick-Rechnung über zwei Jahre (Börsenpreise 2024–2026, typisches Fahrprofil, 64-kWh-Auto): 514 € (sehr günstig) / 517 € (mittel) / 532 € (Komfort) Netzkosten pro Jahr gegenüber 567 € mit der bisherigen Regel. „sehr günstig“ spart einige Euro, dafür steht das Auto öfter bei niedrigem Ladestand (Ø 60 % gegenüber 73 % bei Komfort).
* **Preis-Historie.** Das Add-on speichert die Börsenpreise der letzten 35 Tage (beim ersten Start von Awattar nachgeladen) und rechnet sie mit deinem aktuellen Tarif (Netzentgelt-Fenster, Aufschlag) in Brutto-Einkaufspreise um. Bei Festpreis, HT/NT oder noch fehlender Historie (unter 14 Tage) werden die Stufen aus den bekannten Preisen berechnet: günstigster Preis + 3 Cent bis zum Komfort-Ladestand, darüber nur unter 5 Cent.
* **PV-Überschuss.** Der Schalter (PV-Überschuss im letzten Plan, `p_sell`-Basis) bleibt: Dann deckelt die Einspeisevergütung die Stufen oberhalb der Reserve, und oberhalb der PV-Grenze (70 % / 80 % / 90 %) lädt PV nicht mehr. Dieselbe Grenze gilt für das Laden mit PV-Überschuss durch das Add-on selbst.
* **Bestandsnutzer.** Der bisherige Mindestladestand wird einmalig auf die Laderegel abgebildet: bis 20 % → sehr günstig, 30–50 % → mittel, ab 60 % → Komfort. Das „Limit PV-Überschussladen“ entfällt. Ohne bisherige Einstellung gilt „mittel“.
* **Referenzfall (Ersparnis-Anzeige):** Ohne Optimierung lädt das Auto sofort bis zum Komfort-Ladestand der Laderegel.
* **Server:** Das Add-on sendet die Stufen als `ev_tier_p1`…`p6` und `ev_tier_soc1`…`soc5` (Live-Werte) und weiterhin `WB - p_min`. Ein Server ohne Stufen-Unterstützung (< 0.46.29.0) nutzt weiter `WB - p_min`, die Reserve ist dort aber fest 10 % (`EV - SOC Normal`). Server daher erst nach dem Add-on-Update umstellen.

## 0.0.45.352

* **Neu: optionaler Sensor „Auto - Zuhause?“ und Zustand „zu Hause“ in der Anwesenheitsprognose.** Der Sensor (Kachel „Auto“) liefert die Zustände „Zuhause“ bzw. „Abwesend“ (z. B. bei der Tesla-Integration direkt vorhanden; auch `home`/`not_home`, Groß-/Kleinschreibung egal). Liefert dein Auto etwas anderes, richte dir einen Hilfssensor mit diesen beiden Zuständen ein. Ist das Auto zu Hause, aber nicht eingesteckt, zählt die laufende Stunde in der Prognose als abwesend, ab der Folgestunde als „kann laden“. Bei `unknown`/`unavailable` oder ohne Sensor bleibt alles wie bisher. Der Sensor wird nur intern im Add-on benutzt und nicht an shyft-power übertragen.
* **Dashboard: Zustand „zu Hause“ in der Anwesenheitsprognose.** Ist das Auto zu Hause, aber nicht eingesteckt, zeigt die laufende Stunde im Balken unter „Ladestand Auto“, in der Legende und in „Prognose im Detail“ den Zustand „zu Hause“ (orange) statt „steht“.
* **Neu: Benachrichtigung „Geplante Ladevorgänge ankündigen“ (Standard aus).** Um 18 und 6 Uhr (lokale Zeit) kommt eine Nachricht, wenn in den nächsten 12 Stunden eine Ladung geplant ist und das Auto nicht eingesteckt ist: „Verbinde dein Fahrzeug, geplante Ladung: XX kWh um XX Uhr. Ersparnis: XX €“. Ist das Auto abwesend, entfällt die Nachricht und kommt sofort beim Wechsel auf „Zuhause“ (ohne Wartezeit); dabei wird auch neu optimiert. Jede Ladung wird nur einmal angekündigt. Wird eine angekündigte, noch nicht gestartete Ladung verschoben oder abgesagt, folgt nach dem nächsten Optimierungslauf eine Update-Nachricht („Ladevorgang auf XX:XX Uhr verschoben“ / „Ladevorgang abgesagt“).

## 0.0.45.351

* **Batterie: Command-Timeout auch beim Netzladen 36000 s (10 h).** Bisher setzte „Batterie netzladen“ 3600 s. Lief die Aktion über den Stundenwechsel weiter, ohne dass ein neuer Befehl gesendet wurde, fiel der Wechselrichter nach genau einer Stunde auf „Maximize Self Consumption“ zurück (01.11.2026: Laden endete um 04:00:49 statt 05:00).
* **Watchdog für „Batterie-Entladen verschieben“.** Solange die Aktion am Gerät läuft, prüft das Add-on die Entladeleistung sofort bei jeder Änderung der Entität (nach 20 s Bestätigung) und zusätzlich jede Minute. Steht sie nicht mehr auf 0 W (z. B. weil der Wechselrichter Entladeleistung und Timeout von sich aus zurückgesetzt hat, 01.11.2026 05:16), werden die Startbefehle inkl. Command-Timeout erneut gesendet und im Log der Aktion vermerkt.
  * Gelingt das erneute Senden, bleibt die Aktion erfolgreich; schlägt es fehl, wird sie als Fehler markiert.
  * Push-Benachrichtigung, wenn „Aktionen starten / beenden“ (alle oder nur bei Fehlern) eingeschaltet ist.
  * Keine Prüfung in der ersten Minute nach dem Start, in den letzten 90 s vor dem geplanten Ende und bis 90 s nach einem eigenen Schreibvorgang des Add-ons (Beenden/Ablösen setzt den Ruhewert, während die Aktion noch als aktiv gespeichert ist). Erneutes Senden höchstens alle 5 Minuten je Aktion.

## 0.0.45.350

* **Verständliche Fehlermeldung, wenn die Heizungs-Solltemperatur einem Sensor zugeordnet ist.** Bei „Direkt steuern“ lässt sich nur eine number.- oder climate.-Entität beschreiben; war ein reiner Sensor (z. B. `sensor.vicare_zieltemperatur`) zugeordnet, entstand kein Hilfsskript, und der Test endete mit dem kryptischen „400: Bad Request“. Der Test nennt jetzt direkt den Grund und was zu tun ist, ebenso das Speichern der Zuordnung und ein fehlendes Hilfsskript.
* **Auswahl der Heizungs-Solltemperatur schlägt zuerst number.- und climate.-Entitäten vor.** Sensoren bleiben wählbar, stehen aber unter „Sonstige Sensoren“.

## 0.0.45.349

* **Fix: Automatische Konto-Erstellung legte bei jeder Änderung auf der Konfigurationsseite einen neuen shyft-power-Account an.** Sobald ein echtes Gerät ausgewählt war, rief jedes automatische Speichern `create_user_addon` auf. Die Live-Antwort von Bubble enthielt keinen Token, das Add-on blieb deshalb im Demomodus und versuchte es beim nächsten Speichern erneut – am 31.10.2026 entstanden so 48 Accounts in 30 Minuten. Jetzt gilt:
  * Der Demomodus endet erst, wenn ein **steuerbares** echtes Gerät (Warmwasser, Heizstab, Heizung, Wallbox, Verbraucher, Batterie) mit dem Testen-Button **erfolgreich getestet** wurde. Speichern, reine Sensor-Geräte (Wechselrichter/PV) und Demo-Geräte lösen nichts mehr aus.
  * Höchstens ein Versuch alle 5 Minuten (`shyftAccountCreateAttemptAt`), auch bei Netzwerkfehlern oder einer Antwort ohne Token; gleichzeitige Tests sind gegeneinander gesperrt.
  * **Demomodus endet ohne Neuladen.** Sobald Bubble das Konto bestätigt und der Token im Add-on hinterlegt ist, baut die Seite Statuskarte, Dashboard-Hinweis, „Optimierung anstoßen“ und den aktiven Tab neu auf und meldet „shyft-power-Konto angelegt – Demomodus beendet“. Dazu fragt sie im Demomodus alle 3 Sekunden `/account-status` ab. Die erste Übertragung an shyft-power startet sofort statt beim nächsten stündlichen Lauf.
  * Der Token wird unter `response.token` und `response.access_key` gelesen; `has_account` wird nicht mehr ausgewertet (der Merker `shyftAccountCreated` verhindert weiterhin ein zweites Konto).

## 0.0.45.348

* **Heizstab: „Heizstab ein-/ausschalten“ akzeptiert auch eine Value-Entität.** Neben Schalter/Relais kann jetzt eine `number`- bzw. `input_number`-Entität hinterlegt werden, z. B. die „Leistungsvorgabe“ der Integration askoheat. Beim Start der Aktion sendet Shyft dann die „Heizstab, max. Leistung“ an die Entität (in deren Einheit: kW bzw. W, ohne Einheit W), zum Beenden der Aktion 0. Test und Dashboard-Status (An = Wert größer 0) funktionieren ebenfalls mit Value-Entitäten.

## 0.0.45.347

* **Fix: Ersparnis aller Aktionen war negativ, weil der Optimierer das Auto voller zuruecklaesst als der Base Case.** Der Optimierer bewertet gespeicherte Energie im Auto mit `p_min` und laedt dadurch in jeder Stunde mit `p_buy < p_min`, auch ueber den Bedarf hinaus. Seine Netzkosten (nur Bargeld) enthielten diese Ladung, der Base Case liess das Auto dagegen leer zurueck – im Log vom 27.10.: Optimierer 25,37 EUR gegen Base Case 19,06 EUR bei 56,9 gegen 36,8 kWh Ladestand am Ende (20,1 kWh x 0,31 EUR = 6,2 EUR der 6,3 EUR Differenz). Jetzt bringt der Base Case das Auto am Ende des Optimierungszeitraums auf denselben Ladestand wie der Optimierer: Er laedt dafuer in den letzten Stunden, in denen das Auto eingesteckt ist, und zahlt die Preise genau dieser Stunden (kein `p_min`, denn „genau dort laden, wo es billig ist“ waere selbst schon eine Optimierung). Ist der Zielstand nicht mehr erreichbar, wird der Rest zum letzten `p_buy` berechnet. In `base_end_value` steht der Zielstand als `soc_ev_kwh_target`.

## 0.0.45.346

* **Log entschlackt.** Mit aktiviertem „detailed_logging“ stand jeder Home-Assistant-History-Abruf komplett in einer Zeile (10–20 kB) und verdrängte die Aktions- und Diagnosezeilen innerhalb weniger Minuten aus dem Log. Detail-Meldungen werden jetzt auf 600 Zeichen gekürzt (die Gesamtlänge bleibt im Text sichtbar), das Zugriffslog des Webservers (eine Zeile pro Dashboard-Abruf) ist abgeschaltet – Fehler bleiben erhalten – und die dauernd wiederkehrende Warnung „Akkustand konnte nicht gelesen werden“ der Anwesenheitsprognose erscheint höchstens alle 30 Minuten.
* **Fix: Base Case bewertet die Raumtemperatur am Horizont-Ende richtig.** Der Wärmespeicher des Gebäudes wurde mit der falschen Einheit (dT geteilt statt multipliziert durch C_STORE·Wohnfläche, ohne COP) bewertet – um etwa den Faktor 1900 zu klein. Ein ausgekühltes Haus kostete im Base Case dadurch fast nichts, und die Ersparnis der Heizungsaktionen fiel zu niedrig bis negativ aus.

## 0.0.45.345

* **Verbrauch geplant/Basisfall ohne Batterieladung.** Der geplante Verbrauch ist jetzt `X_sum` (Geräte), der Basisfall-Verbrauch die entsprechende Summe ohne Batterieladung. Vorher wurde die Energie, die in die Batterie geladen wird, mitgezählt, und kam beim späteren Entladen an einen Verbraucher nochmal vor. Die Werte sind damit mit „Verbrauch Ist“ (Haushalts-Leistungssensor) vergleichbar. Gilt auch für den Dashboard-Chart „Dein Stromverbrauch (Beta)“. Bereits archivierte Stunden behalten ihren alten Wert.
* **Grundlast-Prognose: Mittelwert statt Median.** Das Profil je Werktag/Wochenende und Stunde (und der Ersatzwert ohne Slot-Messung) ist jetzt der Mittelwert der gespeicherten Messungen. Der Median lag bei Lastspitzen (Kochen, Trockner) unter dem Mittelwert, Plan und Basisfall waren dadurch im Schnitt zu billig. Die Prognose liegt damit öfter daneben, aber monetär im Mittel näher an der Realität. Gilt ab dem nächsten Optimierungslauf, die gespeicherten Messwerte bleiben unverändert.
* **Analyse: Ersparnis neu definiert, auch rückwirkend.** „Ersparnis ggü. Basisfall“ ist jetzt Kosten Basisfall minus Kosten geplant (Ersparnis laut Optimierung, positiv = Plan billiger). Neue Spalte „Kosten geplant − Ist“ ersetzt „Ersparnis ggü. Planung“. Beide werden beim Abruf aus den gespeicherten Stundenkosten gerechnet und gelten damit für alle bereits archivierten Stunden, ohne Neuaufzeichnung. Die alte Variante (Basisfall minus Ist) vermischte Prognose und reale Werte und konnte so durch Prognosefehler negativ werden.
* **Analyse: PV-Prognose vs. Ist als Spalten in der Haupttabelle.** Die separate PV-Tabelle entfällt; je Zeitraum (stündlich bis jährlich) stehen jetzt PV Prognose, PV Ist und PV Abweichung (kWh und %) direkt neben Verbrauch, Kosten und Ersparnis. Bei einer Prognose unter 0,5 kWh wird keine Abweichung angezeigt, sondern „-“. Der Endpunkt `/analysis/pv-forecast` ist entfallen, `/analysis/summary` liefert die `pv_*`-Felder mit.
* **Analyse: Kopfzeile und linke Spalte bleiben sichtbar.** Die Tabelle scrollt in einem eigenen Bereich (Höhe an das Fenster angepasst); die Spalte „Zeitraum“ und die Überschriften bleiben dabei stehen.

## 0.0.45.344

* **Konfiguration: Toggle „shyft-power beim Öffnen von Home Assistant direkt starten“.** Ganz unten auf der Konfigurationsseite. Eingeschaltet setzt das Add-on sich als systemweites Standard-Panel von Home Assistant, sodass HA direkt shyft-power öffnet; ausgeschaltet wird die Startseite wieder zurückgesetzt (nur, wenn shyft-power selbst das Standard-Panel ist). Das Feature lag bisher nur auf einem eigenen Branch und war in keinem Test-Build enthalten.
* **Heizungsaktionen in ganzen Grad, kaufmännisch gerundet.** Die Aktionen „Heizung Soll-Temperatur“ werden jetzt schon bei der Planung auf ganze Grad gerundet (x,5 nach oben, sonst zum nächsten ganzen Grad), Anzeige und Abweichungsprüfung zeigen also genau den Wert, der an die Wärmepumpe geht. Die Rückstellung nach einer Aktion geht auf die ebenso gerundete gewünschte Raumtemperatur (z. B. 21,5 → 22 °C); Aktionen, deren Sollwert darauf fällt, entfallen. Bisher rundete das Senden x,5 auf die gerade Zahl (22,5 → 22), wodurch eine Aktion bei 21,5 °C Wunschtemperatur wirkungslos sein konnte.

## 0.0.45.343

* **Heizung Soll-Temperatur: an das Gerät geht ein ganzzahliger Wert.** Die Solltemperatur in der Konfiguration darf weiterhin eine Nachkommastelle haben, und der Optimierer rechnet damit. Der Sollwert, den die Aktion „Heizung Soll-Temperatur“ an die Wärmepumpe sendet (Skript und eigene HA-Automation, auch beim Test), wird jedoch auf eine ganze Zahl gerundet, da nicht jede Integration Nachkommastellen verarbeitet.

## 0.0.45.342

* **Rotes „!“ neben „Sonstiger Verbraucher“ verschwindet nach bestandenem Test.** Ein früher gemeldetes Problem „Aktion konnte nicht … werden“ blieb auch nach erfolgreichem Test der Schalter-/Zahlensteuerung (Sonstiger Verbraucher, Heizung Soll-Temperatur u. a.) bestehen, sodass das „!“ in der Navigation nicht wieder zum grünen Haken wurde. Ein erfolgreicher Test gibt das Problem jetzt frei, und die Navigation wird direkt danach neu bewertet.

## 0.0.45.341

* **Sonstiger Verbraucher: Schalter-Auswahl zeigt nur noch Entitäten des gewählten Geräts.** Die Auswahl „Home-Assistant-Entität“ listete bisher alle Entitäten aus Home Assistant, unabhängig vom oben gewählten Gerät. Jetzt werden wie bei den übrigen Sensorfeldern nur die Entitäten der gewählten Geräte angeboten; bereits gewählte Entitäten bleiben sichtbar und abwählbar.

## 0.0.45.340

* **Gewünschte Raumtemperatur auf Zehntelgrad.** Das Feld „Gewünschte Raumtemperatur (mindestens)“ ist jetzt ein Zahlenfeld (15 bis 30 °C, Schritt 0,1) statt einer Auswahl in ganzen Grad. Der Optimierer bekommt den Wert mit einer Nachkommastelle (Server und Optimierer rechnen mit Dezimalzahlen). Die Heizungs-Sollwerte der Aktionen liegen in ganzen Grad Abstand zu diesem Wert (z. B. 20,5 / 21,5 / 22,5 bei 21,5), nach einer Aktion wird exakt auf den eingestellten Wert zurückgestellt.

## 0.0.45.339

* **Dashboard: Energiefluss (mobil).** Unter der Batterie stehen Ladestand und Modus mit mehr Abstand. Strommast und Batterie rücken symmetrisch zum Haus so weit nach außen, dass „Maximize Self Consumption“ weiterhin in eine Zeile mit Rand zum rechten Bildrand passt. Netzbezug und Batterieleistung stehen mittig über ihrer Leitung, auf gleicher Höhe; mit Aktualisierungszeit zweizeilig. „Auto: “ und „Wärmepumpe: “ entfallen, die Icons genügen.
* **Wärmepumpe: Rotor dreht sich.** Das Pulsieren der eingeschalteten Wärmepumpe ist weg. Stattdessen dreht sich der Rotor im Lüftergitter langsam (eine Umdrehung in 6 Sekunden), solange die Wärmepumpe an ist.
* **Charts: Einheiten an den Achsen.** Die Einheit steht nicht mehr im Titel, sondern oben an der jeweiligen Achse (links Hauptkurve, rechts zweite Kurve; „ct/kWh“ mobil zweizeilig). Der Strompreis-Chart heißt „Strompreis (Bezug)“. Die rechte Achse beschriftet nur gerade Werte (z. B. 5, 10, 15, 20). Bei der Raumtemperatur endet die linke Achse bei 25 und die rechte (Innenraum) beginnt beim niedrigsten dargestellten Wert (auf gerade Grad abgerundet); beide Achsen tragen die Farbe ihrer Kurve.
* **Einsatzplan: Heute und Morgen aus Ist und Plan.** Die Kacheln zeigen statt reiner Prognose zwei Zahlen „Heute | Morgen“ für jeweils volle 24 Stunden. Heute besteht aus den gemessenen Werten bis jetzt (Verbrauch, Netzbezug, Einspeisung, PV; bewertet mit dem Strom- bzw. Einspeisepreis der jeweiligen Stunde) und ab jetzt aus dem Einsatzplan. Deckt der Plan morgen nicht komplett ab, entfällt Morgen; reicht er nicht bis zum Ende von heute, gilt Heute bis zum Planende („bis XX Uhr“). Einheit „ct/kWh“ statt „Cent/kWh“, die Kacheln sind kompakter.

## 0.0.45.338

* **Konfiguration geändert → neue Optimierung nach 3 Minuten.** Sobald in der Konfiguration etwas gespeichert wird, das sich tatsächlich geändert hat, wartet das Add-on 3 Minuten auf weitere Änderungen (jede weitere Änderung setzt die Frist zurück) und stößt dann einmal eine neue Optimierung an. Das passiert auch dann, wenn der letzte Plan sonst noch gepasst hätte und die stündliche Optimierung übersprungen worden wäre.
* **Dashboard: Hinweis „Optimierung übersprungen“.** Wurde die stündliche Optimierung übersprungen, weil der Plan noch passt, steht bei „Berechnet um …“ jetzt „(um 15:55 Uhr geprüft: Optimierung übersprungen, der Plan passt noch)“.

## 0.0.45.338 (Haushaltsstrom mobil)

* **Energiefluss (Mobil): Haushaltsstrom-Verbrauch wird angezeigt.** Der Gesamt-Hausverbrauch stand bisher nur in der Desktop-Grafik. Im Mobil-Layout steht er jetzt links neben der Leitung vom Haus zu den Verbrauchern; die Leitung ist dafür etwas länger, die Grafik etwas höher.

## 0.0.45.337

* **Analyse: PV-Prognose vs. Ist.** Neuer Bereich im Analyse-Tab mit den letzten 31 Tagen: je Tag Prognose, tatsächliche PV-Erzeugung und Abweichung (Ist minus Prognose) in kWh und in Prozent der Prognose. Ein Tipp auf den Tag klappt die Stunden auf. Die Tagesabweichung addiert die stündlichen Abweichungen mit Vorzeichen, zu viel und zu wenig gleichen sich also aus. Stunden ohne Erzeugung und Prognose (Nacht) sind ausgeblendet; bei sehr kleiner Prognose (unter 0,05 kWh) steht statt einer Prozentangabe „–“.
* **Aufzeichnung.** Prognose ist die letzte Vorhersage für die jeweilige Stunde (aus dem Tages-Snapshot), Ist das Stundenmittel des PV-Sensors wie im Dashboard. Das Add-on speichert beides stündlich im Energie-Archiv und holt verpasste Stunden der letzten 48 Stunden nach. Nach dem Start trägt es einmalig bis zu 10 Tage aus dem PV-Sync-Protokoll und der Home-Assistant-Historie nach, soweit diese noch vorliegen.

## 0.0.45.336

* **Mobil: Seite durch Herunterziehen aktualisieren.** Ganz oben auf der Seite nach unten ziehen, bis der Kreis-Pfeil grün wird, dann loslassen. Dashboard, Gerätesteuerung und Analyse laden ihre Daten neu; der Pfeil dreht sich, bis das Laden fertig ist. Auf der Konfigurationsseite wird die ganze Seite neu geladen (das gerade bearbeitete Feld wird vorher noch gespeichert). Wischen und Zoomen in den Charts bleibt unberührt.

## 0.0.45.335

* **Steuerungs-Schalter während einer laufenden Aktion umlegen: Start bzw. Stopp wird nachgeholt.** Wird die Steuerung eines Aktionstyps aktiviert, während eine Aktion läuft, sendet das Add-on den Startbefehl sofort nachträglich ans Gerät. Bisher passierte das nicht, wenn die Aktion deaktiviert gestartet und damit nur simuliert worden war. Beim Deaktivieren geht der Stoppbefehl sofort raus; die restliche Zeit wird nur simuliert. Mehrfaches Umlegen funktioniert in beide Richtungen, und das reguläre Ende zur Endzeit greift weiterhin. Schlägt ein nachgeholter Start oder Stopp fehl, wiederholt ihn jeder Poll, bis er gelingt.
* **Log der Aktion.** Jeder dieser Schritte steht im Log der Aktion, ebenso ein Hinweis, wenn eine Aktion bei ausgeschalteter Steuerung nur simuliert gestartet wurde.

## 0.0.45.334

* **Strompreis-Chart: Netzbezug hängt nicht mehr in der Luft.** Die linke Preisachse endet unten immer auf Höhe der Null-Linie des Netzbezugs, auch wenn es zwischendurch Einspeisung gab. Die farbigen Preisflächen starten dort. Bei Einspeisung bricht die Netzkurve unter die Null-Linie aus, vor weißem Hintergrund. Die Null-Linie ist jetzt durchgehend als graue x-Achse markiert.

* **Deaktivierte Steuerung im Dashboard sichtbar.** Ist auf der Gerätesteuerung die Steuerung eines Aktionstyps ausgeschaltet, trägt der zugehörige Chart-Titel ein Label „deaktiviert“: Warmwasser, Raumtemperatur (Heizung), Ladestand Heimspeicher, Ladestand Auto und Sonstiger Verbraucher. Beim Heimspeicher mit drei Aktionstypen heißt es „teilweise deaktiviert“, wenn nur einige aus sind. Der Tooltip nennt die betroffenen Aktionstypen.
* **Deaktivierte Aktionen auf der Gerätesteuerung ausgegraut.** Aktionen eines ausgeschalteten Aktionstyps erscheinen ausgegraut und gestrichelt umrandet, mit dem Hinweis „(deaktiviert)“ und ohne grüne Hervorhebung, auch wenn sie gerade laufen. Bisher erkannte die Karte das nur am alten Status-Suffix von shyft-power, das seit dem Add-on-eigenen Schalter fehlt. Geplante und laufende Aktionen folgen dem aktuellen Schalter, beendete zeigen, was beim Start galt. Beim Umlegen des Schalters werden die Karten sofort aus- bzw. wieder eingegraut.
* **„Fahrt planen“ sitzt im Desktop-Layout näher am Auto.** Der Button im Energiefluss-Widget rückt etwas nach oben, damit er optisch eindeutig zum Auto und nicht mehr zum „Sonstigen Gerät“ darunter gehört.

## 0.0.45.333

* **Auto laden: Preisgrenze `p_min` von +2 auf +3 Cent.** Die Preisgrenze, bis zu der der Optimierer das Auto lädt (`p_min`), liegt jetzt 3 Cent statt 2 Cent über dem niedrigsten kommenden Strompreis (`WB_P_MIN_MARGIN_EUR`). Bei +2 Cent war der Gewinn je kWh für den Optimierer so klein, dass er in der Rechengenauigkeit unterging und das Auto in sehr günstigen Nächten gar nicht lud. In Testrechnungen mit dem Optimierer lädt der Wagen ab +3 Cent in den günstigsten Stunden.

## 0.0.45.332

* **Test-Add-on: automatisch angelegtes Konto in der Bubble-Testversion.** Ein vom `test`-Branch gebautes Add-on legt beim ersten echten Gerät (Wechsel aus dem Demomodus) das shyft-power-Konto jetzt in der Bubble-Testversion (`version-test`) an statt in PROD und speichert den Zugangsschlüssel mit dem Präfix `test_`. Dadurch verbindet sich das Test-Add-on auch danach mit der Testversion. Ein Add-on vom `main`-Branch legt das Konto wie bisher in PROD an.

## 0.0.45.331

* **Demomodus: Dashboard-Charts ohne Lücken.** Der mitgelieferte Demo-Datensatz ist jetzt fest ab 0 Uhr verankert, statt bei jedem Sync „ab jetzt“ neu zu beginnen. Für Demo-Geräte erzeugt das Add-on daraus synthetische Ist-Werte (Ladestand Heimspeicher, Warmwasser, Ladestand Auto) und die Prognose für die bereits vergangenen Stunden – auch für Stunden, in denen das Add-on nicht lief. Der Live-Wert im Energiefluss passt dazu. Alles lokal, ohne Bubble-Aufruf.
* **Demomodus: explizit keine Kommunikation mit Bubble.** Bubbles Strompreisprognose und Fehlerreports werden ohne echten shyft-power-Account jetzt ausdrücklich übersprungen (bisher nur indirekt über das fehlende Zugangstoken).
* **Strom-Kachel: Pflichtfelder im Demomodus rot umrandet.** Solange sie leer sind, z. B. „Kosten (brutto)“ und „Einspeisevergütung (brutto)“. Nach einem Wechsel von Tarif oder Einspeiseart werden die neuen Pflichtfelder markiert; die Markierung verschwindet, sobald etwas eingetragen ist.
* **Einspeisung: neue Option „Keine Einspeisung“.** Für Anlagen ohne Wechselrichter oder mit Nulleinspeisung. Der Optimierer bekommt dann einen Einspeisepreis von 0 (`p_sell_addon` und `p_sell_array_addon`), die Strom-Kachel gilt ohne Vergütung als vollständig.
* **Konfiguration: Demo-Geräte gelten nicht als eingerichtet.** In der Navigation steht bei einem Demo-Gerät ein rotes „✕“ statt des Hakens, und die Problemliste zeigt je Gerät „Richte deinen … ein oder lösche das Demo-Gerät“. Die Hinweistexte in den Gerätekacheln sind neu formuliert („Binde den Wechselrichter aus deiner Home-Assistant-Umgebung ein. Wenn du keinen Wechselrichter hast, lösche das Demo-Gerät.“).

## 0.0.45.330

* **Diagnose der PV-Prognose (Ursachensuche für unplausible PV-Werte im Dashboard).** Im Chart standen abends und morgens PV-Werte (z. B. 4,4 kW um 20 Uhr), die weder die Wetter-API (0 W/m²) noch die eigene Prognose des Add-ons (0 kW) hergeben. Das Add-on hält deshalb bei jedem Sync fest, was es an den Server schickt (PV-Liste, Temperatur, Einstrahlung aus dem Wetter-Cache, m2-Profil, Stand von Wetter-Cache und Kalibrierung, Datei `pv_sync_log.jsonl`, letzte 72 Syncs), und vergleicht den zurückgekommenen Optimierer-Input Stunde für Stunde damit, auch mit Zeitversatz von ±3 Stunden (Datei `pv_diagnose.jsonl`, einmal je Lauf). Das Log nennt „PV-Sync: …“ (Maximum, Cache-Stand, Warnung bei Leistung trotz Einstrahlung unter der Schwelle) und „PV-Diagnose: …“ mit den abweichenden Stunden (gesendet / erhalten, Einstrahlung, m2) und der Treffer-Quote samt Temperatur. Der neue Endpunkt `/diagnostics/pv-forecast` liefert die Protokolle (`?syncs=N&diagnoses=N`). Zusätzlich loggen Wetter-Abruf („Wetter-Abruf ok: … Einstrahlung heute max …“) und Kalibrierung („PV-Kalibrierung: … m2 je UTC-Stunde …“) jetzt eine Zusammenfassung. Die Prognose selbst ändert sich dadurch nicht.

## 0.0.45.329

* **Gerätesteuerung: „Jetzt“-Strich im unteren Drittel.** Beim Öffnen der Gerätesteuerung scrollt die Seite jetzt so, dass der „Jetzt“-Strich bei zwei Dritteln der Bildschirmhöhe von oben liegt statt bei einem Drittel. Die Liste ist absteigend sortiert (neueste zuerst): aktive und geplante Aktionen stehen über dem Strich und belegen jetzt zwei Drittel des Bildschirms, die bereits beendeten darunter ein Drittel. Vorher war es umgekehrt, und man sah überwiegend die Historie.

## 0.0.45.328

* **Ladekontrolle „Auto laden“: Wallbox-Status im Log.** Die Logzeilen „Wallbox lädt nicht (…)“ und „Wiederholung x/10: Startbefehl wird erneut gesendet (…)“ nennen jetzt zusätzlich den aktuellen Status der Wallbox (der zugeordnete Sensor „Wallbox-Status“, z. B. „Wallbox-Status: awaiting_authorization“). So sieht man, ob die Wallbox den Befehl annimmt (z. B. `awaiting_start`) und das Auto nur nicht reagiert. Gilt für Optimierer-Aktion und PV-Überschuss-Session. Die Wiederholungen selbst (Abstand, Anzahl) sind unverändert.

## 0.0.45.327

* **PV-Überschussladen stoppt erst bei 95 % Heimspeicher-Ladestand.** Die Grenze, bis zu der der Heimspeicher beim Überschussladen (Optimierer-Aktion und Fallback-Session) entladen werden darf, sinkt von 97 auf 95 %. Bei einem Ladestand von 95 % oder darunter wird die Aktion beendet, nicht neu gestartet und zur vollen Stunde nicht verlängert; darüber läuft sie weiter. Vorher stoppte sie schon bei 97 %.

## 0.0.45.326

* **Test-Add-on: eigener Seitenleisten-Titel.** Der Eintrag in der Seitenleiste von Home Assistant zeigte trotz des neuen Add-on-Namens weiter „shyft-power“. Auf `test` steht deshalb zusätzlich `panel_title: "shyft-power (TEST)"` in der `config.yaml`, damit der Titel ausdrücklich festgelegt ist. Der pre-push-Hook und der Build auf `main` lehnen jetzt auch einen Test-`panel_title` ab.

## 0.0.45.325

* **Test-Add-on heißt „shyft-power (TEST)“.** Auf dem Branch `test` steht der Add-on-Name jetzt in der `config.yaml` als „shyft-power (TEST)“, damit eine parallel zu PROD installierte Test-Instanz im App Store und in der Seitenleiste von Home Assistant unterscheidbar ist (der frühere Zusatz im Build-Workflow kam bei Home Assistant nie an: Supervisor liest den Namen aus dem Repository, nicht aus dem Image). Auf `main` bleibt der Name „shyft-power“; ein Push dorthin mit Test-Namen wird lokal vom pre-push-Hook abgelehnt, und der Build auf `main` bricht dann ab.

## 0.0.45.324

* **Strompreis-Chart: Netz-Linie zeigt Bezug und Einspeisung.** Die Kurve „Netzbezug“ heißt jetzt „Netzbezug/Einspeisung“ und zeigt den Netzsaldo mit Vorzeichen: Bezug über der Nulllinie, Einspeisung darunter. Vorher wurde die Einspeisung auf 0 gekappt. Der Ist-Verlauf ist weiter der 5-Minuten-Mittelwert des Netz-Sensors (jetzt ohne Kappung), die Prognose der Netto-Saldo `GR_sum` des Optimierers. Die rechte Achse reicht bei Einspeisung unter 0 und hat eine „0“-Marke samt gestrichelter Nulllinie; ohne Einspeisung bleibt sie wie bisher bei 0 verankert.

## 0.0.45.323

* **Einspeisung: neue Option „Direktvermarktung (Börsenstrompreis)“.** Unter „Strom“ → „Einspeisung“ wählst du per Radiobutton zwischen „Einspeisevergütung (brutto)“ und „Direktvermarktung (Börsenstrompreis)“. Die Einspeisevergütung funktioniert wie bisher, der eingetragene Satz gilt auch für Bestandskunden unverändert weiter (ohne gespeicherte Auswahl ist sie vorausgewählt). Bei „Direktvermarktung“ erscheint das Feld „Kostenabzug pro kWh“ (ct/kWh): Du erhältst für jede eingespeiste kWh den aktuellen Börsenstrompreis abzüglich dieser Kosten des Direktvermarkters. Das Add-on berechnet daraus für den gesamten Optimierungszeitraum einen stündlichen Einspeisepreis: Börsenpreis (netto, EPEX Day-Ahead ohne Mehrwertsteuer – so wird er ausgezahlt) minus Kostenabzug; für die Stunden, für die noch keine Day-Ahead-Preise vorliegen, gilt wie beim dynamischen Stromtarif Bubbles Preisprognose samt Fehlerkorrektur. Der Einspeisepreis kann dabei bei negativen Börsenpreisen negativ werden. Er geht als neues Feld `p_sell_array_addon` (Stundenwerte wie `p_buy_addon`) an den Server, der Mittelwert zusätzlich als flacher `p_sell_addon` für einen Server ohne Stundenwerte. **Braucht den Server ab 0.46.27.0** (liest `p_sell_array_addon`); ein älterer Server rechnet mit dem flachen Mittelwert. Fehlt bei Direktvermarktung der Kostenabzug, wird – wie bei der Einspeisevergütung – keine Optimierung gestartet und die Konfigurationsseite weist darauf hin.

## 0.0.45.322

* **Strompreis-Chart: Rot erst ab 40 Cent.** Die Grenze, ab der der Strompreis im Strompreis-Chart rot eingefärbt wird, steigt von 35 auf 40 Cent/kWh. Dieselbe Grenze gilt für die Einstufung „hoch“ beim Strompreis über dem Strommast im Energiefluss, damit beide Darstellungen übereinstimmen. Grün (bis 25 Cent) und Lila (ab 80 Cent) bleiben unverändert.

## 0.0.45.321

* **Dashboard: Warmwasser-Chart wird bei deaktiviertem Warmwasser ausgeblendet.** Steht „Warmwassermodus aktiviert?“ auf Aus, bekommt der Optimierer keinen Warmwasserbedarf mehr, und die „Prognose“-Linie (simulierte Tanktemperatur, zuletzt 53–59 °C bei echten 26 °C) ist dann bedeutungslos. Der Chart wird deshalb wie „Raumtemperatur“ bei deaktivierter Heizung geblurrt und mit „Warmwasser deaktiviert - keine Warmwasser-Aktionen“ beschriftet. Gleiche Logik wie beim Optimierer: nicht zugeordnet = aktiv, bei „unknown“ gilt der letzte bekannte Zustand; mit Heizstab wird nichts ausgeblendet.

## 0.0.45.320

* **Dashboard-Charts: „Jetzt“ nur noch als Punkt mit Ring, kein senkrechter Strich mehr.** Der gestrichelte senkrechte Strich bei „Jetzt“ konnte mit den Tageswechsel-Linien verwechselt werden und ist in allen Charts entfernt. Stattdessen hat der „Jetzt“-Punkt auf der Kurve jetzt einen zweiten, halbtransparenten Ring in Shyft-Grün, damit er besser auffällt (auch bei den Charts mit zwei Kurven je Kurve).

## 0.0.45.319

* **Strompreisprognose: Fehler am Ende der echten Day-ahead-Preise wird auf die Prognose übertragen.** Die Prognose (Bubble/energyforecast.de) liegt erfahrungsgemäß über Stunden bis Tage auf derselben Seite des echten Preises (z. B. am Tageswechsel zu niedrig → auch danach zu niedrig), und zwischen der Veröffentlichung der Day-ahead-Preise (ca. 14 Uhr) und dem nächsten Bubble-Lauf beruht sie noch auf dem Stand davor. Das Add-on misst deshalb bei jeder Preisberechnung die Differenz zwischen dem letzten echten Day-ahead-Preis (Awattar) und der Prognose für genau diese Stunde (beides netto) und schlägt sie auf die Prognose der Folgestunden auf. Die Korrektur schmilzt je Stunde um 0,1 Cent/kWh (netto) ab und endet bei 0 (bei einer Differenz von 3,4 Cent nach etwa 34 Stunden). Ist Bubbles Prognose für diese Stunde schon identisch mit dem echten Preis, passiert nichts. Die Abschwächung der Extreme in der Prognose bleibt bewusst unverändert. Das Log nennt bei jeder Änderung der Differenz den letzten echten Preis, die Prognose dafür, die Differenz und die Abschmelzdauer („Prognose-Korrektur: …“). Wirkt auf den Strompreis-Chart, den Strompreis im Energiefluss und `p_buy_addon` für den Optimierer.

## 0.0.45.318

* **Strompreisprognose-Abruf ohne Wiederholungen.** Die Wiederholungen alle 5 Minuten aus 0.0.45.317 entfallen: Ist Bubbles Prognose beim Abruf unverändert oder schlägt der Abruf fehl, fällt der Lauf einfach aus (es gilt der letzte Stand) und der nächste Abruf folgt zur nächsten festen Zeit, 12 Stunden später (06:05 und 18:05 Uhr, Europe/Berlin). Der Cache bleibt als Sicherheitsnetz bis zu 14 Stunden gültig.

## 0.0.45.317

* **Bubbles Strompreisprognose wird zweimal täglich passend zu Bubbles Läufen abgerufen.** Bubble aktualisiert seine Prognose um 05:59 und 17:59 Uhr (Europe/Berlin); das Add-on holt sie jetzt um 06:05 und 18:05 Uhr und nutzt dazwischen den zwischengespeicherten Stand (bisher wurde alle 30 Minuten neu geholt, und der Cache lief unabhängig von Bubbles Läufen ab). Ist die Prognose beim Abruf noch unverändert (Bubble noch nicht fertig) oder schlägt der Abruf fehl, wird bis zu dreimal im Abstand von 5 Minuten wiederholt. Der Cache gilt maximal 14 Stunden als Sicherheitsnetz (z. B. nach einem Neustart ohne Cache). Das Log nennt je Abruf Stundenanzahl, Zeitraum und wie viele Werte sich gegenüber dem letzten Stand geändert haben.

## 0.0.45.316

* **Dashboard: „wird geladen“ statt sofort „Diagrammdaten konnten nicht geladen werden“.** Beim Öffnen des Dashboards zeigt die Seite jetzt „Diagramme werden geladen …“, solange noch nichts da ist. Antwortet der Server (z. B. direkt nach einem Add-on-Start) nicht sofort, wird der Abruf automatisch bis zu viermal wiederholt (nach 2, 4, 8 und 15 s) und dabei „… der Server antwortet gerade langsam, neuer Versuch“ gezeigt. Erst wenn auch das nicht klappt, erscheint die Fehlermeldung, jetzt mit einem Knopf „Erneut versuchen“. Antwortet der Server mit „noch keine Daten“ (z. B. vor der ersten Optimierung), ist das ein neutraler Hinweis und keine Fehlermeldung. Außerdem läuft das Laden nur noch einmal gleichzeitig: Tab-Klick, 30-s-Refresh und „Tab wieder sichtbar“ zählten Fehlschläge bisher gemeinsam und lösten die Fehlermeldung zu früh aus.
* **Gerätesteuerung: Sprung zur aktiven Aktion bzw. zur „Jetzt“-Linie zuverlässiger.** Der Tab-Klick scrollte bisher sofort auf die noch vorhandene (alte) Liste; kurz danach ersetzte das Neuladen die Karten, die Position stimmte nicht mehr, und der Wunsch war schon verbraucht. Er wurde außerdem auch verbraucht, wenn der Container nur eine Fehlermeldung enthielt, und nachladende Bilder verschoben die Linie nach dem Scrollen. Jetzt wird erst nach dem Rendern der frisch geladenen Liste gescrollt (nur wenn die „Jetzt“-Linie wirklich da ist, Wunsch läuft nach 15 s ab), und die Position wird kurz nachgeführt (nach 250 ms, 900 ms und bei nachladenden Bildern), solange du nicht selbst scrollst oder tippst.

## 0.0.45.315

* **`WB - p_min`: Schwelle für den PV-Überschuss gilt jetzt pro Tag.** Bisher schaltete `p_min` (Endwert des Stroms im Auto im Optimierer) auf die Einspeisevergütung als Basis um, sobald `PV_GR` + `PV_EV` im letzten Plan über den gesamten Zeitraum mehr als 5 kWh ergaben – unabhängig davon, wie lang der Optimierungszeitraum ist. Jetzt sind es 5 kWh **pro Tag**, auf den tatsächlichen Zeitraum hochgerechnet: 5 / 24 kWh je Stunde mal Stunden des Laufs (48 h → 10 kWh, 24 h → 5 kWh, 72 h → 15 kWh). Alles andere bleibt: darüber gilt die Einspeisevergütung plus 2 Cent, sonst der niedrigste kommende Preis plus 2 Cent. Der Diagnose-Log „WB p_min=…“ nennt die Schwelle jetzt als „10,0 kWh = 5,0 kWh/Tag x 48 h“.

## 0.0.45.314

* **PV-Prognose: Summe für Übermorgen ab 21 Uhr.** Unter dem PV-Chart steht ab 21:00 Uhr zusätzlich „| Übermorgen: XX kWh“. Vorher ist die Summe bewusst ausgeblendet, weil das 48-Stunden-Fenster den Tag erst am späten Abend nahezu vollständig abdeckt (die Prüfung, dass die PV-Erzeugung am Abend auf 0 gefallen ist, gilt wie bei Morgen).
* **Diagnose-Log für `WB - p_min`.** Beim Berechnen von `p_min` (Endwert des Stroms im Auto im Optimierer: Laden lohnt sich nur in Stunden mit `p_buy` unter `p_min`) schreibt das Add-on eine Log-Zeile „WB p_min=…“: den Wert, die gewählte Basis (`p_buy` oder `p_sell`), die PV-Überschuss-Summe (`PV_GR`+`PV_EV`) des letzten Plans samt Schwelle, den niedrigsten kommenden Preis der Basis, die Marge, den niedrigsten kommenden `p_buy` zum Vergleich und den verwendeten Cache-Lauf. Die Berechnung ist unverändert.

## 0.0.45.313

* **„Warmwassermodus aktiviert?“ = Off unterdrückt keine Warmwasser-Aktionen mehr im Add-on.** Bei „Off“ sendet das Add-on weiterhin keinen Warmwasserbedarf an den Optimierer (`hotwaterkwh` überall 0, `hw_usage_h` leer); der Optimierer plant dann kein Warmwasser. Das Add-on filtert die Aktionen aber nicht zusätzlich selbst heraus, damit die Fehlersuche einfach bleibt – angezeigt und ausgeführt wird, was der Optimierer liefert. (Die Aussage „keine Warmwasser-Aktionen“ im Eintrag zu 0.0.45.312 gilt damit nicht mehr.)

## 0.0.45.312

* **„Warmwassermodus aktiviert? An/Aus“ ist jetzt optional und steuert die Warmwasserplanung.** Das Feld ist kein Pflichtfeld mehr; ist nichts hinterlegt, gilt „An“. Steht der Sensor auf „On“, läuft alles wie bisher. Steht er auf „Off“, sendet das Add-on keinen Warmwasserbedarf an den Optimierer (`hotwaterkwh` in allen Stunden 0, keine Verbrauchsstunden in `hw_usage_h`) – der Optimierer plant dann kein Warmwasser, ohne dass am Optimierer etwas geändert werden muss – und es werden keine „Warmwasser“-Aktionen angezeigt oder ausgeführt. Bei „unknown“/„unavailable“ (z. B. kurzer Ausfall) gilt der zuletzt gesehene Zustand, nicht automatisch „Aus“. Der Zustand geht außerdem immer explizit als „on“/„off“ an shyft-power (bisher fehlte der Wert, wenn kein Sensor hinterlegt war, und der Server nahm „aus“ an). Mit aktivem Heizstab bleibt der Sensor ohne Wirkung. Der Info-Text des Felds ist entsprechend angepasst.

## 0.0.45.311

* **Fix: gestartete Aktionen verschwinden nicht mehr aus der Gerätesteuerung.** Bisher wurde eine laufende Aktion samt Eintrag gelöscht, wenn ein neuer Optimierungslauf sie nicht mehr enthielt – besonders häufig, wenn das Ergebnis des stündlichen Laufs kurz vor dem Stundenwechsel (nach :55) eintraf. Die Aktion wurde dann ein paar Minuten zu früh beendet, verschwand aus der Liste und fehlte in der Auswertung, obwohl sie gelaufen war (z. B. „Batterie netzladen“ in der Nacht). Jetzt gilt:
  * Nach Minute :55 legt ein neuer Lauf **keine neue Aktion** für die laufende Stunde mehr an und ersetzt eine laufende nicht mehr durch eine neue. Beenden (Plan will sie nicht mehr) und das Anpassen des Zielwerts bleiben möglich; die Folgestunde wird weiterhin neu geplant.
  * Eine **gestartete Aktion bleibt immer erhalten**: Wird sie vorzeitig beendet oder durch eine Aktion mit anderem Zielwert abgelöst, steht sie mit dem tatsächlichen Ende und dem Status „beendet“ bzw. „abgelöst“ weiter in der Liste (mit eigener ID, damit eine neue Aktion derselben Stunde nicht kollidiert) und ist in der Auswertung. Nur geplante, nie gestartete Aktionen fallen bei einer geänderten Planung weiter weg.

## 0.0.45.310

* **Diagnose-Log für den Zielwert von „Batterie netzladen“.** Damit nachvollziehbar ist, woher z. B. 1,2 kW kommen, schreibt das Add-on beim Berechnen der Aktion für die laufende und die nächste Stunde eine Log-Zeile („Netzladen-Zielwert …“): Netzanteil `GR_B`, PV-Anteil `PV_B`, den daraus gebildeten Wert, den 95-%-Deckel bei Sonnenprognose, die Obergrenzen (Max-Ladeleistung, Live-Limit), den Ziel-Wert sowie die vom Plan vorgesehene Ladestand-Änderung (SOC von → auf, in kWh). Die Berechnung selbst ist unverändert.

## 0.0.45.309

* **Fix: falsche Meldung „Batterie-Ladeleistungslimit (PV-Überschuss) weicht ab“.** Haben „Batterie netzladen“ und die PV-Überschuss-Begrenzung dieselbe Entität (z. B. SolarEdge hat nur ein „Storage Charge Limit“), prüfte das Add-on zwei getrennte Erwartungswerte für dieselbe Zahl. Während „Batterie netzladen“ z. B. 1,2 kW setzte, erwartete die PV-Überschuss-Prüfung (dort läuft keine Aktion) den Ruhewert 5 kW und meldete dauerhaft „Limit ist bei 1,2 kW, erwartet 5 kW“. Bei einer gemeinsamen Entität gibt es jetzt nur einen erwarteten Wert: den Zielwert der gerade laufenden Aktion (Netzladen oder PV-Überschuss), sonst den Ruhewert. Laufen beide gleichzeitig, wird nicht verglichen. Eine bereits angezeigte Meldung dieser Art verschwindet beim nächsten Poll. Echte Abweichungen werden weiter erkannt; bei getrennten Entitäten bleibt alles wie bisher.

## 0.0.45.308

* **Fix: Auto-Laden wurde beim Stundenwechsel zu früh beendet.** Um :00 laufen der 15-Minuten-Poll und der Stundenwechsel gleichzeitig. Ging eine Aktion mit demselben Zielwert in der Folgestunde weiter (z. B. Laden mit 11 kW von 13:42 bis 15:00 Uhr), verlängert der Stundenwechsel sie ohne Stopp – der Poll kannte diese Verlängerung nicht. Lief er zuerst, beendete er die Aktion um 14:00 Uhr und stoppte die Wallbox, die danach nicht wieder startete; die Aktion stand trotzdem bis 15:00 Uhr als laufend da. Jetzt verlängert auch der Poll eine auslaufende Aktion in die Folgestunde mit gleichem Zielwert (gemeinsame Funktion für beide Jobs), die Reihenfolge der Jobs spielt keine Rolle mehr. Gilt für alle Aktionstypen mit aufeinanderfolgenden Stunden.

## 0.0.45.307

* **Strompreis im Energiefluss einheitlich mit dem Strompreis-Chart.** Der Preis über dem Strommast kam bisher aus der Eingabe des gecachten Optimierungslaufs und zeigte dadurch einen anderen (meist niedrigeren) Wert als der Chart, z. B. 18,6 Cent statt 32 Cent. Jetzt wird derselbe Brutto-Preis wie im Chart verwendet: Börsenpreis inklusive Aufschlag bzw. Netzentgelten, oder der feste bzw. HT/NT-Tarif aus der Konfiguration. Die Farbe (günstig/mittel/teuer) richtet sich nach diesem Preis. Nur wenn der Tarif nicht konfiguriert ist oder keine Preise vorliegen, gilt weiter der Preis aus dem Optimierungslauf.

## 0.0.45.306

* **Diagramme: feste Skala beim Zoomen und Verschieben.** Die senkrechte Skala (auch die rechte Achse der zweiten Kurve, z. B. beim Innenraum) richtet sich jetzt immer nach dem gesamten Zeitraum des Diagramms statt nach dem gerade sichtbaren Ausschnitt. Beim Hineinzoomen und Verschieben bleiben die Achsenwerte dadurch unverändert, und Kurven lassen sich über verschiedene Zeitfenster hinweg vergleichen. Gilt für alle Diagramme mit Zoom (Linien-, Prognose-/Ist- und Vergleichsdiagramme).

## 0.0.45.305

* **Auto laden: „×“ zum Löschen in allen Eingabefeldern.** In den drei Stufen (Phasenanzahl, Ampere, Ladevorgang) haben der Befehl, die Entität und freie Textfelder jetzt wie die übrigen Entitätsfelder das kleine „×“, mit dem sich eine Eingabe mit einem Klick löschen lässt.

## 0.0.45.304

* **Heizstab-Kachel einklappbar wie die anderen Kacheln.** Der Aufklapp-Pfeil und der Link „Details einblenden“ sind jetzt auch beim Heizstab immer aktiv. Der Geräte-Dropdown (auch „nicht vorhanden“) liegt im aufklappbaren Bereich; im eingeklappten Zustand bleibt nur der Schalter „Heizstab steuern“ sichtbar.

## 0.0.45.303

* **Auto laden: eigener Befehl je Zweig.** Die Stufen „Phasenanzahl setzen“ und „Ladevorgang steuern“ haben jetzt für jeden Zweig („Mit 1 Phase laden“ / „Mit 3 Phasen laden“ bzw. „Ladevorgang starten“ / „beenden“) einen eigenen Block mit Befehl und Feldern. So lässt sich z. B. `select.select_option` mit je eigener Option einrichten (go-e: Phasenmodus und „Laden erzwingen“) oder `switch.turn_on` zum Starten und `switch.turn_off` zum Beenden. Bei einer Select-Entität zeigt das Feld „Option“ ein Dropdown mit den Optionen der Entität. Ist der zweite Zweig noch leer, übernimmt er Befehl und Entität des ersten (Optionen und Werte nicht). Die Ampere-Stufe bleibt unverändert; bestehende Konfigurationen (z. B. Easee) werden beim Laden automatisch umgewandelt und weiter ausgeführt.
* **Test „Laden starten und beenden“ prüft jetzt auch das Beenden.** Nach dem Stopp-Befehl wartet der Test bis zu 60 s, ob die Ladeleistung der Wallbox unter 0,5 kW fällt. Lädt sie weiter, gilt der Test als fehlgeschlagen (Hinweis im Protokoll: bei go-e bedeutet der Wert „Neutral“ nicht „Nicht laden“). Ist der Sensor „Wallbox: Ladestrom“ nicht zugeordnet oder nicht lesbar, bleibt es bei der bisherigen Bewertung ohne Prüfung.

## 0.0.45.301

* **Diagnose-Log für auffällige PV-Prognosen.** Damit sich ein Ausreißer wie der Spitzenwert von 8,9 kW um 12 Uhr nachvollziehen lässt, schreibt das Add-on jetzt einen Log-Eintrag („PV-Prognose-Auffälligkeit“, im Add-on-Log und in `/data/pv_forecast_anomalies.jsonl`), wenn der Prognosewert einer Stunde über 3 kW liegt und mehr als doppelt so hoch ist wie in der Vorstunde. Der Eintrag enthält alle Eingangswerte: Einstrahlung der Mittelungsstunden, die genutzte Fläche (m², auch ob das Standardprofil galt), die rechnerisch nötige Einstrahlung, Wettercode/Bewölkung sowie Stand von Wetter-Cache und Kalibrierung. Dasselbe gilt für den Wert, der im Optimierungs-Input ankommt (inklusive Sprüngen gegenüber dem für dieselbe Stunde gespeicherten Wert), und für die Wetterdaten selbst (Einstrahlung über 1.000 W/m² oder eine einzelne Spitze). Die Prognose selbst bleibt unverändert.

## 0.0.45.300

* **Kein Fehler mehr beim Speichern der Konfiguration, wenn ein Hilfsskript schon fehlt.** Home Assistant antwortet beim Löschen eines nicht vorhandenen Skripts mit „400 Resource not found“ statt 404; das Add-on wertete das als Fehler („Failed to sync heating_target_temp script“) und meldete ihn bei jedem Speichern. Es gilt jetzt – wie 404 – als „ist schon weg“.

## 0.0.45.299

* **Vollbildmodus ohne Zusatz-Plugin.** Das Vollbild-Symbol rechts in der Kopfzeile legt das Add-on jetzt direkt über das ganze Fenster (Home-Assistant-Seitenleiste und -Kopfzeile sind verdeckt) und schaltet, wo der Browser es erlaubt, zusätzlich den echten Browser-Vollbildmodus ein. Das „X“ (oder die Escape-Taste) stellt die normale Ansicht wieder her. Das Kiosk-Dashboard `/shyft-kiosk`, dessen automatisches Anlegen, das Plugin „Kiosk Mode“ und der zugehörige Hinweis entfallen (der Zugriff über ein Dashboard scheiterte am Ingress-Zugang mit 401). Funktioniert lokal, über Cloudflare/Nabu Casa und mobil.

## 0.0.45.298

* **Heizstab: „Heizstab aktiviert“ entfällt als Sensorfeld.** Der Status (an/aus) kommt jetzt direkt aus dem Schalter der Steuerung „Heizstab ein-/ausschalten“ – das ist ohnehin dieselbe Entität. Im Heizstab-Betrieb liest das Addon überall (Sync an shyft-power, Dashboard) diesen Schalter; eine Zuordnung der Wärmepumpe unter demselben Schlüssel wird dann nicht mehr benutzt und bleibt gespeichert. Die Kachel muss dafür nichts mehr abfragen, ein Pflichtfeld weniger.

## 0.0.45.297

* **Hinweis, wenn das Plugin „Kiosk Mode“ fehlt.** Beim Klick auf das Vollbild-Symbol prüft das Add-on, ob das HACS-Plugin Kiosk Mode in Home Assistant installiert ist. Fehlt es, erscheint zuerst ein Hinweis mit Anleitung und Links (direkt zu HACS und zur GitHub-Seite des Plugins); mit „Trotzdem öffnen“ lässt sich das Dashboard dennoch aufrufen. Lässt sich der Status nicht ermitteln, öffnet der Vollbildmodus wie bisher direkt.

## 0.0.45.296

* **Vollbild-Dashboard wird automatisch angelegt.** Beim ersten erfolgreichen Start legt das Add-on in Home Assistant das Dashboard „Shyft“ (`/shyft-kiosk`) selbst an – eine Vollbild-Ansicht mit dem Add-on, auf die das Vollbild-Symbol in der Kopfzeile verweist. Ein bereits vorhandenes Dashboard mit diesem Namen wird nie verändert, und ein später vom Nutzer gelöschtes wird nicht wieder angelegt. Schlägt das Anlegen fehl, steht der Grund im Add-on-Log und der nächste Start versucht es erneut. Header und Seitenleiste werden nur ausgeblendet, wenn das HACS-Plugin „Kiosk Mode“ installiert ist; ohne das Plugin läuft das Dashboard trotzdem.

## 0.0.45.295

* **Leistung geht jetzt als elektrische kW an shyft-power.** Das Addon sendet in der `staticConfig` den neuen Wert `hp_max_power_kw` (maximale **elektrische** Leistung): beim Heizstab die eingegebene Leistung 1:1 (COP 1), bei der Wärmepumpe die Hälfte der gewählten thermischen Leistung (z. B. „groß (8 kW)“ → 4 kW). Der Server nimmt den Wert 1:1 für die Optimierung und rechnet nichts mehr um. `HP - Max. Power` (alter Stufen-Text) geht für noch nicht aktualisierte Server weiter mit; `heating_rod_power_kw` aus 0.0.45.294 entfällt (nie veröffentlicht).
* **Beschriftung korrigiert:** „Max. elektrische Leistung“ der Wärmepumpe heißt jetzt „Max. thermische Leistung“, mit dem Info-Text „Über welche Leistung verfügt deine Wärmepumpe ungefähr? Du findest die maximale Nennleistung (thermische Wärmeleistung) im Datenblatt deines Geräts.“ Die Auswahl selbst ändert sich nicht.

## 0.0.45.294

* **Heizstab-Kachel überarbeitet.**
  * **Schalter „Heizstab steuern“** steht jetzt immer direkt unter der Überschrift – auch bei eingeklappter Kachel und noch ohne gewähltes Gerät. Die Beschriftung „Wärmepumpe steuern“ bei ausgeschaltetem Schalter entfällt. Schaltest du ihn ein und der Heizstab ist noch nicht vollständig eingerichtet, klappt die Kachel auf. Der Zustand wird als `heatingRodControl` gespeichert; bestehende Konfigurationen behalten ihr bisheriges Verhalten (Heizstab aktiv, sobald ein Heizstab-Gerät gewählt ist).
  * **Max. Leistung als freie Eingabe:** statt der Stufen-Auswahl trägst du die elektrische Leistung des Heizstabs jetzt frei ein (0 bis 30 kW, in 0,1-kW-Schritten). Eine frühere Stufen-Auswahl wird als Startwert übernommen (z. B. „mittel (6 kW)“ → 6 kW). Der Wert geht als `heating_rod_power_kw` an shyft-power; zusätzlich bekommt `HP - Max. Power` weiterhin die nächstliegende alte Stufe, damit ein noch nicht aktualisierter Server weiterrechnet (dort gilt dann höchstens die größte Stufe).
  * **„Temperatur Obergrenze“ auch beim Heizstab:** neues Feld mit Standard 95 °C, getrennt von der Wärmepumpe. Im Heizstab-Betrieb geht es als `HP - Max Supply Temp` raus und begrenzt auch die Warmwasser-Zieltemperatur der Aktionen. Das bisherige Feld „Max. Vorlauftemperatur“ der Wärmepumpe heißt jetzt ebenfalls „Temperatur Obergrenze“ (Wert und Standard 55 °C unverändert).
  * `heating_rod` (`yes`/`no`) geht wie bisher in der `staticConfig` an shyft-power.

## 0.0.45.293

* **Vollbildmodus.** Rechts in der Kopfzeile gibt es ein Vollbild-Symbol (Tooltip „Vollbildmodus“). Es öffnet das Add-on im Kiosk-Dashboard `/shyft-kiosk` von Home Assistant, also ohne dessen Kopfzeile und Seitenleiste. Dort zeigt das Symbol ein „X“ („Vollbildmodus verlassen“) und führt zur zuvor geöffneten Seite zurück. Die Adressen sind relativ und funktionieren daher lokal, über Cloudflare/Nabu Casa und mobil. Voraussetzung: das Dashboard `shyft-kiosk` mit dem HACS-Plugin Kiosk Mode existiert; ohne iframe (z. B. direkter Aufruf) bleibt das Symbol ausgeblendet.

## 0.0.45.292

* **Ausnahme für neue Day-ahead-Preise.** Bei dynamischen Tarifen fragen die stündlichen Läufe um 13:55, 14:55 und 15:55 Uhr (also rund um 14, 15 und 16 Uhr) Awattar in jedem Fall neu ab, ohne den Zwischenspeicher, solange der letzte Optimierungslauf noch keine Preise des Folgetags kannte. Liefert Awattar neue Preise, werden sie übernommen und sofort eine neue Optimierung angestoßen – auch wenn der Plan sonst noch gepasst hätte. Gibt es noch keine neuen Preise, gilt die normale Prüfung („Optimierung nur bei Bedarf“).

## 0.0.45.291

* **Optimierung nur bei Bedarf.** Der stündliche Lauf fordert keine neue Optimierung mehr an, solange der letzte Plan noch zur Wirklichkeit passt. Verglichen wird der aktuelle Messwert mit dem geplanten Wert zum jetzigen Zeitpunkt: Batterie-Ladestand ±10 Prozentpunkte, Warmwassertemperatur ±5 Grad, Auto-Ladestand ±5 Prozentpunkte, Innenraumtemperatur ±0,2 Grad (wie im Chart „Raumtemperatur“ auf die gemessene Raumluft hochgerechnet). Geprüft werden nur Geräte, die es gibt und deren Sensor einen Wert liefert; ist nichts vergleichbar, wird optimiert. Spätestens nach 4 Stunden (bzw. beim letzten Lauf davor, damit es nicht länger als 4 Stunden dauert) wird auf jeden Fall neu optimiert, ebenso wenn die letzte Anfrage ohne Ergebnis blieb. Andere Auslöser (Verbindung testen, Auto eingesteckt, Fahrt geplant) optimieren weiter wie bisher. Der Grund steht im Add-on-Log.
* **Dashboard „Berechnet um …“ bleibt grün**, wenn die Optimierung deshalb übersprungen wurde: Der Plan zählt dann ab der letzten Prüfung („Berechnet um 07:00 Uhr (um 09:55 Uhr geprüft: passt noch)“) und wird erst gelb bzw. rot, wenn die Prüfung selbst ausbleibt.

## 0.0.45.290

* **Neues Gerät „Heizstab“.** Über der Wärmepumpe gibt es eine neue Kachel „Heizstab“ (Info-Symbol mit Erklärung). Wer sein Brauchwasser ausschließlich über einen Heizstab erwärmt, richtet ihn hier ein: Gerät auswählen, dann „Temperatur Warmwassertank“, „Warmwasser-Speichergröße“, „Warmwasser: Solltemperatur“, „Heizstab aktiviert“ (der bisherige Sensor „Warmwasser gerade erwärmt?“, gleiche Logik) und „Heizstab max. Leistung“. Die Berechnungen zum Warmwasserbedarf bleiben unverändert.
* **Steuerung des Heizstabs.** Unter „Steuerung“ wird die An-/Aus-Entität „Heizstab ein-/ausschalten“ aus dem Heizstab-Gerät ausgewählt, mit Testen-Button und Testergebnis. Löst Shyft eine Warmwasser-Aktion aus, schaltet es statt der Wärmepumpe den Heizstab ein (vorerst mit voller Leistung, ohne Modulation) und nach dem Ende der Aktion wieder aus.
* **Schalter „Heizstab steuern“ / „Wärmepumpe steuern“.** Oben in der Heizstab-Kachel wechselst du zwischen beiden Geräten (z. B. saisonal), ohne Werte neu einzugeben. Ist ein Heizstab eingerichtet und der Schalter an, ist die Wärmepumpe deaktiviert: Die Überschrift wird grau mit dem Zusatz „(deaktiviert, Heizstab eingerichtet)“, Details lassen sich nicht einblenden, die hinterlegten Werte bleiben erhalten. Wird der Heizstab entfernt oder per Schalter deaktiviert, ist die Wärmepumpe wieder normal da.
* **An shyft-power gesendet.** Neuer Parameter `heating_rod` (`yes`/`no`) in den statischen Daten (`staticConfig`): „yes“, wenn der Heizstab eingerichtet und aktiv ist, sonst „no“. Mit aktivem Heizstab geht „HP - Heating Activated“ immer als „off“ raus, und „Heizstab max. Leistung“ wird als „HP - Max. Power“ gesendet (gleiche Leistungsstufen wie bei der Wärmepumpe).
* **Dashboard und Gerätesteuerung.** In der Geräteübersicht ersetzt ein Heizstab-Bild (Warmwasserspeicher mit Heizstab) die Wärmepumpe, ohne Heizungs- und Raumtemperatur-Angaben; der Chart „Raumtemperatur“ zeigt „Heizung deaktiviert“. Auf der Seite Gerätesteuerung gehört „Warmwasser steuern“ dann zum Heizstab, „Heizung steuern“ entfällt.

## 0.0.45.289

* **Batterie-Steuerung: Testergebnis statt Werte neben „Testen“.** Neben den Testen-Buttons stehen keine Werte aus dem letzten Test mehr (z. B. „Entladeleistung: 5 kW“). Stattdessen zeigt die Zeile das letzte Ergebnis dauerhaft an: grünes Häkchen und „Erfolgreich getestet am TT.MM.JJJJ, HH:MM Uhr“ bzw. rotes „!“ und „Test fehlgeschlagen (TT.MM.JJJJ, HH:MM Uhr)“. Der grüne Haken steht jetzt neben dem Button statt an der Überschrift der Steuerung. Die Anzeige bleibt nach einem Neuladen erhalten, bis sich etwas an der Steuerung ändert.
* **„Einspeisung drosseln“: Hinweistext am Feld angepasst** – „Bitte die maximale Einspeiseleistung in kW eintragen oder die Funktion deaktivieren.“
* **Test-Popup: Seite springt beim Schließen nicht mehr.** Beim Öffnen und Schließen des Testprotokolls bleibt die Scrollposition der Konfigurationsseite unverändert (der Fokus kehrt ohne Scrollen zum Testen-Button zurück).

## 0.0.45.288

* **Test-Popup: Zurücksetzen der Werte klar bestätigt.** Nach dem Test prüft das Protokoll bis zu 30 Sekunden lang alle 3 Sekunden, ob die Entitäten wieder auf ihren Ausgangswerten stehen (manche Integrationen melden geschriebene Werte erst verzögert). Jede Entität wird gemeldet, sobald sie wieder passt, und zum Schluss steht „Alle Werte stehen wieder auf ihren Ausgangswerten.“ – nur wenn nach 30 Sekunden noch etwas abweicht, erscheint stattdessen die Warnung zu dieser Entität.

## 0.0.45.287

* **Raumtemperatur-Chart: Fläche durchgehend, mehr Abstand.** Die grüne Fläche unter „Heizung-Soll“ reicht jetzt auch durch die Vergangenheit (bisher nur bei der Prognose) und schließt nahtlos an die Prognose an – das gilt genauso für „Ladestand Auto“. Die Kurve „Innenraum“ bekommt weniger Höhe (engere Skala) und liegt dadurch höher, mit mehr Abstand zur Heizungs-Soll-Kurve.

## 0.0.45.286

* **„Einspeisung drosseln (§9 EEG)“ überarbeitet.** Die Überschrift heißt jetzt „Einspeisung drosseln (§9 EEG)“ und hat mehr Abstand nach oben (wie „Sensoren“/„Steuerung“); die Erläuterung (Fragezeichen) erklärt, dass Shyft Verbräuche und Batterienutzung so verschiebt, dass möglichst wenig gedrosselt wird, und dass die tatsächliche Drosselung am Wechselrichter eingestellt werden muss. Das Feld „Einspeiseleistung drosseln auf“ springt mit den Pfeiltasten in 0,5-kW-Schritten (Beispiel „5,0“). Fehlermeldungen unter Eingabefeldern stehen jetzt in einer eigenen Zeile, sodass die Beschriftung links vertikal am Eingabefeld zentriert bleibt.

## 0.0.45.285

* **Mindestversion: `addon_version` wird als Zahl gesendet.** Beim Senden der Optimierungsdaten (`update_site_addon`) geht die Add-on-Version jetzt als Zahl mit (jeder Versionsteil mit drei Stellen, z. B. 0.0.45.285 → 45285), nicht mehr als Text. Liegt sie unter der von shyft-power gesetzten Mindestversion, antwortet der Server mit HTTP 400: das Add-on startet dann keine Wartezeit auf ein Ergebnis und zeigt im Dashboard die Meldung „Optimierung fehlgeschlagen. Aktualisiere deine Shyft-App, deine Version wird nicht mehr unterstützt.“ Bei einer erfolgreichen Antwort verschwindet die Meldung wieder.

## 0.0.45.284

* **Raumtemperatur: simulierte Prognose richtig umgerechnet.** Nur die simulierte Innentemperatur-Prognose (auch für vergangene Stunden) wird umgerechnet, die gemessene Temperatur bleibt unverändert: gewünschte Raumtemperatur + 10 × (simulierte Temperatur − gewünschte Raumtemperatur). „Gewünschte Raumtemperatur“ ist der Wert „Gewünschte Raumtemperatur (mindestens)“ aus der Wärmepumpen-Konfiguration – derselbe, den die Optimierung als Untergrenze verwendet, die simulierte Temperatur liegt also nie darunter und das Ergebnis wird nie niedriger als dieser Wert. Zuvor wurde gegen die Heizkurven-Solltemperatur gerechnet, die bis zu 4 Grad unter der Raumtemperatur liegen kann (das ergab z. B. −23,5 °C).

## 0.0.45.283

* **Neu: „Einspeisung drosseln“ (Wechselrichter, Solarspitzengesetz §9 EEG).** In der Wechselrichter-Kachel gibt es einen Toggle „Einspeisung drosseln“ mit dem Feld „Einspeiseleistung drosseln auf [ ] kW“. Ist er aktiv und ein Wert eingetragen, sendet das Add-on diesen als `LPP` (kW, maximal bezahlte Einspeiseleistung) in der `staticConfig` an shyft-power; die Optimierung verschiebt Lasten dann so, dass die Grenze möglichst eingehalten wird (die physische Drosselung der Anlage stellt Shyft nicht sicher). Ist der Toggle aus oder das Feld leer, wird nichts gesendet. Ist der Toggle an, aber das Feld leer, ist es ein Pflichtfeld: es wird rot umrandet, eine Fehlermeldung erscheint, und es wird keine Optimierung angestoßen.
* **Wechselrichter: Bereich „Steuerung“ ausgeblendet.** „PV: Einspeisung begrenzen“ und „Verbrauch begrenzen (§14a)“ erscheinen vorerst nicht mehr (kommen später wieder); ihre Toggles bleiben deaktiviert.
* **Raumtemperatur: Umrechnung der simulierten Innentemperatur geändert** (siehe 0.0.45.284 für die endgültige Fassung).

## 0.0.45.282

* **Reale Werte fortlaufend statt stündlich.** Die Ist-Kurven der Charts (PV-Leistung, Ladestand Heimspeicher, Warmwasser, Ladestand Auto, Heizung-Soll und gemessene Innenraumtemperatur) werden jetzt in 5-Minuten-Schritten aus der Sensor-Historie gezeichnet (gemittelt je Schritt), nicht mehr nur als ein Wert je Stunde. Die Farbe der Kurve (steigend/fallend/gleichbleibend) richtet sich nach der Entwicklung über eine Stunde. Der „Jetzt“-Punkt sitzt auf dem letzten Messpunkt.
* **Raumtemperatur: simulierte Innentemperatur zurückgerechnet.** Die vom Optimierer simulierte Innentemperatur ist die träge Gebäudetemperatur und reagiert viel schwächer als die gemessene Raumluft. Für den Vergleich wird sie deshalb umgerechnet: Soll + 10 × (simulierte Temperatur − Soll), mit dem geplanten Soll der jeweiligen Stunde (sonst dem tatsächlichen Soll).
* **Raumtemperatur-Tooltip mit vier Einträgen.** Für Stunden mit Historie zeigt der Tooltip „Heizung-Soll Ist-Wert“, „Heizung-Soll Prognose“, „Innenraum Ist-Wert“ und „Innenraum Prognose“; für die Zukunft nur die beiden Prognosen. Entsprechend zeigt der Strompreis-Chart „Netzbezug Ist-Wert/Prognose“.

## 0.0.45.281

* **Fix: Add-on-Version heißt in Bubble `addon_version`.** Seit 0.0.45.280 ging der Parameter versehentlich als `Addon Version` an `update_site_addon`; der Parameter im Bubble-Workflow heißt aber `addon_version`. Der Name ist jetzt korrigiert, die Version kommt damit im `toBeOptimized`-Eintrag an.

## 0.0.45.280

* **Ohne Strompreis keine Optimierung mehr, dafür eine Problemmeldung.** Fehlt der Einkaufspreis (je nach Tarif z. B. kein Arbeitspreis, kein Aufschlag, kein Netzentgelt oder keine Awattar-Börsenpreise) oder – bei zugeordneter PV-Anlage – die Einspeisevergütung, sendet der stündliche Sync nichts mehr an shyft-power (`update_site_addon` legt die Site in die Optimierungs-Queue). Bisher rechnete der Server dann mit 0 €/kWh und lieferte unbrauchbare Läufe, ohne dass irgendwo ein Fehler zu sehen war. Stattdessen erscheint in der Statuskarte das Problem `price_missing` mit der konkreten Ursache und dem Hinweis, wo der Wert einzutragen ist; es verschwindet von selbst, sobald die Preise wieder berechnet werden können.
* **Add-on-Version wird mitgeschickt.** `update_site_addon` bekommt den neuen Parameter `Addon Version` (die `version` aus der config.yaml), damit shyft-power Aufrufe veralteter Add-ons erkennen und blocken kann. Der Parameter muss im Bubble-Workflow angelegt sein.

## 0.0.45.279

* **Charts auf dem Handy: Werte auch im gezoomten Zustand ablesen.** Die Touch-Bedienung der Charts ist neu geregelt: **Antippen** setzt den Tooltip an dieser Stelle fest (er bleibt stehen, auch nach dem automatischen Aktualisieren; dieselbe Stelle noch einmal antippen blendet ihn aus, eine andere versetzt ihn). **Kurz halten und ziehen** schiebt den Tooltip über die Kurven (leichtes Vibrieren zeigt den Start). **Sofort wischen** verschiebt das Zeitfenster (nur wenn gezoomt, sonst scrollt die Seite wie gewohnt). **Zwei Finger** zoomen wie bisher. **Doppeltippen** setzt das Zeitfenster auf den Standard (heute plus halber Tag) zurück. Der bisherige Ein-Finger-Wisch zum Ablesen entfällt zugunsten von „Halten + Ziehen“; am Desktop bleibt der Tooltip beim Darüberfahren mit der Maus. Außerdem zeigen die Charts auf dem Handy nur noch vier statt sechs Zeitbeschriftungen unter der Achse, damit sie sich nicht überlappen.

## 0.0.45.278

* **Heizung: keine Aktionen mehr für die Standard-Temperatur, Rückstellung am Ende jeder Aktion.** Will die Optimierung genau die gewünschte Raumtemperatur („Gewünschte Raumtemperatur (mindestens)“, z. B. 20 °C) einstellen, wird keine „Heizung Soll-Temperatur“-Aktion mehr erzeugt (bisher entstand eine, sobald der Sollwert vom aktuellen Wert der Wärmepumpe abwich, z. B. nach einer 19-°C-Aktion). Dafür stellt jede Heizungs-Aktion beim Beenden den Sollwert selbst auf die Standard-Temperatur zurück – das war bisher **nicht** umgesetzt (das Ende einer Heizungs-Aktion tat nichts, der Sollwert blieb stehen, bis eine neue Aktion kam). Folgt in der nächsten Stunde eine Heizungs-Aktion mit anderem Sollwert, entfällt die Zwischen-Rückstellung; gleiche Sollwerte hintereinander werden wie bisher verlängert. Gilt für die direkte Steuerung und für die eigene Home-Assistant-Automation (die bekommt die Standard-Temperatur als Zielwert).

## 0.0.45.277

* **Raumtemperatur-Chart: „Heizung-Soll“ mit zwei Linien.** Wie beim Ladestand Heimspeicher zeigt „Heizung-Soll“ jetzt für vergangene Stunden zusätzlich zum tatsächlichen Verlauf (durchgezogen) den damals geplanten Wert (gestrichelt, der zum Beginn der Stunde jüngste Planungsstand). Beide Linien lassen sich über den Legenden-Eintrag „Heizung-Soll“ gemeinsam aus- und einblenden. Der geplante Verlauf wird erst ab dieser Version gespeichert – für frühere Stunden gibt es nur die durchgezogene Linie.

## 0.0.45.276

* **Dashboard-Charts auf dem Handy: Zeitfenster mit Wischen und Zwei-Finger-Zoom.** Beim Öffnen der Seite zeigen die Charts auf dem Handy (Bildschirmbreite bis 700 px) nur „heute plus einen halben Tag“ (0 Uhr heute bis 12 Uhr morgen), damit die Kurven größer sind. Mit einem Finger nach links wischen zeigt die späteren Stunden, zurück nach rechts die früheren. Mit zwei Fingern lässt sich stufenlos auf den gesamten Zeitraum heraus- und wieder hineinzoomen (mindestens 8 Stunden sichtbar). Das Fenster gilt für alle Charts gemeinsam; ein Chart reagiert sofort, die übrigen nach dem Loslassen. Ist der gesamte Zeitraum sichtbar, zeigt der Ein-Finger-Wisch wie bisher den Tooltip. Nach dem Neuladen gilt wieder der Standard. Am Desktop bleibt der gesamte Zeitraum sichtbar. Die PV-Ertragssumme („Heute | Morgen“) und die Summen der Vergleichs-Charts beziehen sich weiterhin auf den vollen Zeitraum.

## 0.0.45.275

* **Kurven in allen Dashboard-Charts per Antippen der Legende aus-/einblendbar.** Ein Tipp auf einen Legenden-Eintrag blendet die Kurve aus, ein weiterer wieder ein (ausgeblendete Einträge sind abgeblendet und durchgestrichen). Der Zustand wird je Chart und Kurve im Browser gespeichert und bleibt beim Verlassen/Neuladen der Seite erhalten; beim ersten Öffnen ist alles eingeblendet (auch die Netzbezug-Linie im Strompreis-Chart, die bisher standardmäßig aus war). Ausnahme: Außentemperatur (nur eine Kurve, Legende ohne Schaltfunktion). Auch die Aktions-Flächen (z. B. „Aktion“, „Aktion: Netzladen“) lassen sich über ihren Legenden-Eintrag ausblenden.
* **Einheitliche Legenden.** Statt runder Punkte zeigen die Legenden jetzt Linien – durchgezogen für „Ist-Wert“, gestrichelt für „Prognose“ (zuerst Ist-Wert, dann Prognose; „Historisch“ und „Ist-Werte“ heißen überall „Ist-Wert“). Charts mit zwei Kurven (Raumtemperatur: „Heizung-Soll“/„Innenraum“, Strompreis: „Strompreis“/„Netzbezug“) zeigen je Kurve einen Eintrag mit durchgezogenem und gestricheltem Abschnitt; Flächen (Aktion, Anwesenheit) erscheinen als kleine Rechtecke.
* **Kürzere Überschriften:** „PV-Leistung (kW)“, „Warmwasser (°C)“, „Ladestand Heimspeicher (%)“ ohne den Zusatz „Prognose vs. Ist“.
* **Raumtemperatur-Chart: Kurven versetzt.** „Heizung-Soll“ (Verlauf bis jetzt durchgezogen, danach gestrichelt) liegt jetzt im unteren, „Innenraum“ im oberen Teil des Charts, sodass die Kurven übereinander statt aufeinander verlaufen. Die Achsen bleiben in vollen Grad beschriftet.

## 0.0.45.274

* **Dashboard-Charts um 25 % höher.** Die Liniendiagramme (Strompreis, PV, Raumtemperatur, Ladestand, Warmwasser, …) sind jetzt 275 statt 220 Einheiten hoch – auf dem Handy, wo sie auf die Bildschirmbreite skaliert werden, wirkten sie zu flach.
* **Tooltip beim Darüberfahren/Antippen bricht nicht mehr um.** Der Tooltip (z. B. „Heizung-Soll: 21 °C“ beim Raumtemperatur-Chart) ist so breit wie seine Beschriftung und wird am linken/rechten Rand des Charts nach innen geschoben, statt dort umzubrechen oder abgeschnitten zu werden.

## 0.0.45.273

* **Raumtemperatur-Chart zeigt die Historie des heutigen Tages.** Der Chart beginnt jetzt – wie Ladestand Auto und Warmwasser – um 0 Uhr: „Heizung-Soll“ zeigt den tatsächlichen Verlauf der Solltemperatur-Entität bis jetzt, danach gestrichelt den Plan der Optimierung; „Innenraum“ zeigt die Sensorhistorie plus Prognose. Zuvor begann der Chart bei der aktuellen Stunde, und die Innenraum-Historie wurde dabei an die falschen Stunden gezeichnet (die Werte ab 0 Uhr lagen auf der Achse ab „jetzt“). Ohne Historie der Solltemperatur (Entität nicht zugeordnet) bleibt der Chart wie bisher ab „jetzt“.
* **Rechte Achse (Innenraum) in vollen Grad beschriftet.** Es erscheinen nur ganze Gradzahlen (höchstens etwa fünf); liegt weniger als eine volle Gradzahl im Wertebereich, wird der Bereich auf die nächsten ganzen Zahlen erweitert.

## 0.0.45.272

* **Auto-Prognose: simulierte Fahrt am Ende des Zeitraums nicht mehr überzogen.** Sieht das Modell an einem Tag im Optimierungszeitraum keine Fahrstunde, legt es dessen Tagesverbrauch („Notnagel“) in die letzte Stunde des Zeitraums. Bei einem nur angeschnittenen Tag (z. B. Sonntag nur 0–4 Uhr im Zeitraum, oder der heutige Rest-Tag) war das der KOMPLETTE Tagesdurchschnitt – im Ladestand-Auto-Chart zeigte sich das als unplausible Fahrt in einer Stunde (z. B. 82,9 % → 20 %). Jetzt wird der Verbrauch solcher Tage anteilig (Stunden im Zeitraum / 24) angesetzt.
* **„Prognose im Detail“ zeigt jetzt dasselbe wie der Optimierer.** Sie rechnete bisher mit anderem Zeitraum und ohne Pufferstunde als die an den Optimierer gesendeten Werte, deshalb fehlte dort die simulierte Fahrt. Jetzt gilt derselbe Zeitraum (Einstellung „Optimierungszeitraum“, Titel zeigt die tatsächliche Stundenzahl), und simulierte Stunden sind mit „– simuliert“ gekennzeichnet (Tooltip erklärt den Hintergrund).

## 0.0.45.271

* **Verständlichere, sparsame Fehler-Einträge im Log von Aktionen.** Ein Fehler beim Starten oder Beenden wird erst ins Log geschrieben, wenn er nach 2 Minuten noch besteht – gelingt der Start vorher (das Add-on wiederholt automatisch), steht gar nichts im Log. Danach gibt es höchstens alle 15 Minuten einen weiteren Eintrag, bei Erfolg einen kurzen Abschluss („Start jetzt gelungen.“). Der Eintrag ist kurz und sagt, was in Home Assistant nicht geklappt hat, z. B. „Fehler beim Starten. Grund: Home Assistant meldet „500 Internal Server Error“ für die Entität number.xyz.“, „… Die Entität number.xyz übernimmt den Wert nicht (steht weiterhin auf 5000).“ oder „… ist in Home Assistant nicht verfügbar.“ Statt „Batterie-Steuerung unvollständig: Timeout, Entladeleistung“. Die Wiederholungen selbst (alle 30 Sekunden in den ersten 15 Minuten, danach im 15-Minuten-Takt) laufen unverändert weiter. In Meldungen heißt die Entität „Timeout“ jetzt „Command-Timeout (Watchdog)“ (der Watchdog-Wert, den das Add-on setzt).

## 0.0.45.269

* **Kein Log-Eintrag mehr beim Ablösen von Aktionen.** Wenn eine Batterie- oder Heizungs-Aktion eine andere ablöst, standen bisher „löst die laufende Aktion ab (neuer Optimierungslauf)“ bzw. „abgelöst durch …“ im Log. Ein Ablösen ohne Fehler ist der Normalfall und braucht keinen Eintrag – der Status „abgelöst“ zeigt es bereits. Schlägt etwas fehl, steht der Fehler wie bisher im Log der Aktion.

## 0.0.45.268

* **Strompreis-Chart: optionale Linie zeigt jetzt den Netzbezug statt des Gesamtverbrauchs.** Der Legenden-Eintrag heißt „Netzbezug“. Ist (durchgezogen, 5-Minuten-Auflösung) kommt aus dem Netz-Sensor (nur positive Leistung, Einspeisung zählt als 0), die Prognose (gestrichelt) aus dem Netzbezug des Optimierungslaufs (GR_sum, nur positive Werte). „Dein Stromverbrauch“ bleibt beim Gesamtverbrauch des Haushalts. `/dashboard/usage-fine` liefert mit `?source=grid` den Netzbezug.

## 0.0.45.267

* **Steuerungs-Schalter kompakter.** Die Leiste auf der Gerätesteuerung-Seite ist deutlich kleiner: kleinere Schrift, Schalter und Symbole, weniger Abstand, linksbündige Beschriftung und bis zu 4 Karten pro Zeile (bei schmaleren Fenstern 3 bzw. 2/1). Nur Optik.

## 0.0.45.266

* **Steuerungs-Schalter: „Wallbox steuern“ heißt jetzt „Auto laden“.** Nur die Beschriftung der Karte auf der Gerätesteuerung-Seite, keine Änderung am Verhalten.

## 0.0.45.265

* **Fix: Steuerungs-Schalter blitzten beim Öffnen der Gerätesteuerung nur kurz auf.** Die Leiste mit den Schaltern wurde bei jedem Scrollen nach unten ausgeblendet – auch beim automatischen Sprung zur aktuellen Aktion und bei Layout-Änderungen während des Ladens. Jetzt blendet sie sich nur noch aus, wenn der Nutzer selbst nach unten scrollt (Mausrad, Touch, Tastatur, Scrollbalken); beim Öffnen der Seite startet sie immer eingeblendet, beim Hinaufscrollen kommt sie wie bisher wieder.

## 0.0.45.264

* **Prognose-vs.-Ist-Charts: durchgehende Prognose aus den Optimierungsläufen.** Der Ist-Wert wird nicht mehr an der „Jetzt“-Stunde in die Prognose-Linie eingesetzt (0.0.45.260 zurückgenommen). Stattdessen setzt das Add-on die Prognose Stunde für Stunde aus den Läufen zusammen: Jede Stunde zeigt den Wert des jüngsten Optimierungslaufs, der **vor** Beginn dieser Stunde lief. Zeile 1 eines Laufs (seine Startstunde, basiert auf Ist-Werten) zählt nicht als Prognose. Beispiel: Der Lauf von 8:33 liefert 9:00 und alle folgenden Stunden; kommt um 9:10 ein neuer Lauf, werden 10:00 ff. neu geschrieben, 9:00 bleibt aus dem 8:33-Lauf, 8:00 aus dem Lauf davor. Kommt kein neuer Lauf, stammen 9:00, 10:00 usw. weiter aus dem 8:33-Lauf. Die Prognose ist immer gestrichelt, Ist-Werte immer durchgezogen; beide Linien laufen unabhängig nebeneinander (auch über vergangene Stunden). Gilt für Ladestand Heimspeicher, Warmwasser, Raumtemperatur (Innenraum), Ladestand Auto und – ab der laufenden Stunde – Sonstiger Verbraucher. Technisch: neue Datei `forecast_stitched.json` (nur heutige Stunden), für Stunden vor dem Update bleibt der bisherige Planungsstand-Snapshot als Rückfall. Die PV-Prognose bleibt unverändert (Wetterprognose je Stunde, hier gab es keine Lücke).

## 0.0.45.263

* **„Auto laden“-Ladekontrolle: Abweichung vom Sollwert nur bei Auto-Ladestand unter 90 %.** Ab 90 % drosselt das Auto die Ladeleistung selbst, eine niedrigere Leistung als vorgegeben ist dann normal. Ab 90 % wird deshalb nur noch geprüft, ob überhaupt geladen wird (Ladeleistung > 0) – Log-Eintrag „Ladeleistung weicht ab“, Wiederholung und Fehler-Bewertung gelten dann nur noch für „lädt gar nicht“. Ohne zugeordneten Sensor für den Auto-Ladestand wird wie bisher immer gegen den Sollwert geprüft.

## 0.0.45.262

* **„Auto laden“: Ladekontrolle prüft, ob die Wallbox tatsächlich lädt.** Solange eine Auto-laden-Aktion läuft (Optimierer-Aktion und PV-Überschussladen), vergleicht das Add-on jede Minute die gemessene Wallbox-Ladeleistung mit dem Sollwert: Sie muss größer als 0 sein und innerhalb von ±2 kW um den Sollwert liegen. Die ersten 3 Minuten nach dem Start (bzw. 2 Minuten nach einer Wiederholung) zählen nicht, weil die Wallbox erst anläuft.
  * **Log:** Lädt die Wallbox nicht, steht im Log der Aktion „Wallbox lädt nicht (gemessen … kW, Soll … kW)“; weicht die Leistung um mehr als 2 kW ab, „Ladeleistung weicht ab …“. Es wird nur beim Wechsel protokolliert (nach 2 aufeinanderfolgenden Messungen), nicht jede Minute; eine Erholung wird ebenfalls vermerkt.
  * **Wiederholung:** Lädt die Wallbox nicht, wird der Startbefehl alle 3 Minuten erneut gesendet (höchstens 10-mal, jeweils im Log vermerkt).
  * **Fehler:** Wurde über die geplante Zeit der Aktion (Stunde) überwiegend nicht geladen (mehr als die Hälfte ohne Ladeleistung), wird die Aktion rot umrandet und nach ihrem Ende als „Fehler“ statt „beendet“ angezeigt; dazu kommt eine Push-Benachrichtigung. Eine Ladeleistung außerhalb der Toleranz, aber über 0, wird nur protokolliert und zählt nicht als „nicht geladen“.
  * **Nicht bewertet:** Zeiten, in denen das Auto nicht ladebereit ist oder schon voll geladen ist (≥ 99 %), sowie Aktionen ohne zugeordneten Sensor „Wallbox: Ladestrom“.

## 0.0.45.261

* **„Dein Stromverbrauch“: Ist-Verlauf alle 5 Minuten.** Der bisherige Stundenwert für heute wird durch den tatsächlichen Verlauf in 5-Minuten-Schritten ersetzt (mittlere Leistung je Schritt aus der Haushalts-Sensor-Historie, in kW = kWh pro Stunde, also auf derselben Achse wie die Stundenwerte). Die gestrichelte Shyft-Plan-Linie setzt direkt am letzten Ist-Punkt an; im Tooltip erscheint der Ist-Wert des 5-Minuten-Schritts. Ohne Haushalts-Sensor bleibt es bei den Stundenwerten. Neuer Endpunkt `/dashboard/usage-fine` (60 s zwischengespeichert).
* **Strompreis-Chart: optionale Stromverbrauch-Linie.** Unter dem Titel steht ein Legenden-Eintrag „Stromverbrauch“ (graue Markierung), standardmäßig ausgegraut. Ein Klick blendet den Verbrauch als graue Linie mit eigener Skala rechts ein: Ist durchgezogen (5-Minuten-Auflösung), Prognose (Shyft-Plan) gestrichelt; ein weiterer Klick blendet sie wieder aus. Die Wahl wird im Browser gemerkt.

## 0.0.45.260

* **Prognose-Linie bei „Prognose vs. Ist“-Charts ohne Lücke an der aktuellen Stunde.** Bisher war die gestrichelte Prognose-Linie zwischen der Vorstunde, „jetzt“ und der Folgestunde unterbrochen. Jetzt läuft sie vom Prognosewert der Vorstunde über den „Jetzt“-Punkt (Ist-Wert) weiter zum Prognosewert der nächsten Stunde. Gilt für alle Prognose-vs.-Ist-Charts auf dem Dashboard (Ladestand Heimspeicher, Warmwasser, Raumtemperatur, Ladestand Auto, Sonstiges Gerät, PV). Nur die gezeichnete Linie ändert sich, Tooltips und Skalierung bleiben unverändert.

## 0.0.45.259

* **Test-Popup mit Live-Protokoll für alle „Testen“-Buttons.** Ein Klick auf einen Test (Batterie-Aktionen, Warmwasser, Auto laden, Heizung Soll-Temperatur, Sonstige Verbraucher) öffnet ein Popup, in dem Zeile für Zeile zu sehen ist, was der Test gerade tut: welche Entität auf welchen Wert gesetzt wird, ob der Schritt geklappt hat, worauf gerade gewartet wird (mit dem aktuellen Zustand der Entität) und am Ende das Ergebnis. „Abbrechen“ beendet den Test sauber: Sollwerte bzw. Limits werden dabei wieder auf ihre Ausgangswerte zurückgesetzt, ein abgebrochener Test gilt weder als bestanden noch als fehlgeschlagen. Nach dem Ende (erfolgreich, fehlgeschlagen oder abgebrochen) bleibt das Popup mit „Schließen“ offen; beim Batterie-Test zeigt es auch das Zurücksetzen der Entitäten samt Kontrolle der Zustände. Ein nach einem Neuladen der Seite noch laufender Heizungs-Test wird im Popup wieder aufgegriffen. Technisch: Der Server sammelt die Zeilen je Test-Sitzung (Header `X-Shyft-Test-Id`, `GET /actions/test-log/<id>`, `POST /actions/test-log/<id>/cancel`); echte Aktionen sind davon unberührt.
* **Batterie-Test: Ergebniszeile verschwindet nach einem erfolgreichen Test.** Die grüne Werte-Zeile („Entladeleistung: … | Limit Ladeleistung …“) wird 10 Sekunden nach dem Schließen des Popups ausgeblendet (die Werte wurden ohnehin schon zurückgesetzt und zeigten nur den Testwert). Fehlgeschlagene Tests bleiben stehen.

## 0.0.45.258

* **Abweichungsmeldungen färben das Sensorfeld nicht mehr rot.** Meldet die Geräteüberwachung eine Abweichung (z. B. „Batterie-Ladelimit weicht ab“), erscheint nur noch die Meldung im Problemkasten (inkl. Link „zu den Einstellungen“). Das Sensorfeld in der Konfiguration bleibt unmarkiert, weil sich an der Sensorauswahl nichts ändern lässt – die Abweichung entsteht in der Regel durch manuelle Änderungen am Gerät.

## 0.0.45.257

* **Batterie-Konfiguration: „Max. Ladeleistung (kW)“ heißt jetzt „Max. Lade/Entladeleistung (kW)“.** Der Wert gilt schon bisher auch für die Entladeleistung (Rückstellwert „kein Limit“ nach einer Batterie-Aktion), das war aus Beschriftung und Tooltip nicht ersichtlich. Der Tooltip beschreibt jetzt alle drei Verwendungen: Sicherheitsgrenze für „Batterie netzladen“, „kein Limit“-Wert für Lade- und Entladeleistungs-Limit nach einer Aktion, erwarteter Ruhewert. Nur Beschriftung/Text, keine Änderung am Verhalten; der gespeicherte Wert bleibt unverändert.

## 0.0.45.256

* **Fix: Add-on startete seit 0.0.45.254 nicht mehr.** Der neue Zeitstempel für jede Protokollzeile (0.0.45.254) konnte nur Text verarbeiten; beim Start schreibt Flask über `click.echo` aber Bytes in den Stream (Server-Banner „Running on …“) - das Add-on brach mit „TypeError: endswith first arg must be bytes or a tuple of bytes, not str“ ab und stand auf „Fehler“. Der Zeitstempel-Stream wandelt Bytes jetzt in Text um. Geprüft durch einen echten Start von `app.py` (läuft bis „Running on …“) und Regressionstests für den click-Pfad.

## 0.0.45.255

* **Steuerungs-Schalter auf die Gerätesteuerung-Seite verschoben.** Die Schalter zum Aktivieren/Deaktivieren der Steuerungen (Warmwasser, Heizung, Batterie netzladen, Batterie schonen (PV-Überschuss), Batterie-Entladen verschieben, Wallbox, Verbraucher) stehen jetzt oben auf der Gerätesteuerung-Seite als Kartenraster mit Symbol, Beschriftung und Schalter, darunter die Überschrift „Verlauf“. Sie sind aus den Geräte-Kacheln der Konfiguration entfallen; nur „PV: Einspeisung begrenzen“ und „Verbrauch begrenzen §14a“ (SPiNE-Gateway, standardmäßig aus) behalten ihren Schalter dort. Gezeigt wird eine Karte nur, wenn das Gerät eingebunden ist: nicht der reine Demomodus, sondern ein echtes Gerät mit mindestens einer hinterlegten Home-Assistant-Entität. Die Leiste klebt unter der Kopfzeile, blendet sich beim Herunterscrollen aus und beim Hinaufscrollen (bzw. ganz oben) wieder ein; auf schmalen Bildschirmen (unter 760 px) scrollt sie einfach mit der Seite weg. Die Schalter speichern wie bisher sofort; gespeicherte Einstellungen bleiben unverändert.

## 0.0.45.254

* **Add-on-Protokoll: jede Zeile mit Datum und Uhrzeit.** Im Protokoll in Home Assistant standen bei den meisten Zeilen (Meldungen des Add-ons, Zugriffs- und Scheduler-Zeilen) keine Uhrzeiten, die Suche nach einem bestimmten Zeitpunkt war kaum möglich. Jetzt beginnt jede Zeile mit „JJJJ-MM-TT HH:MM:SS“ in der Zeitzone von Home Assistant (in den allerersten Startzeilen, bevor sie bekannt ist, in UTC und mit „UTC“ gekennzeichnet). Die Zeitstempel in den Aktions-Logs der Gerätesteuerung gab es schon und sind unverändert.
* **Dashboard-Charts: aktuelle Uhrzeit mit Punkt auf der Linie.** Der senkrechte „Jetzt“-Strich war zu unauffällig, zusätzlich steht jetzt ein dauerhaft sichtbarer Punkt (gleiches Aussehen wie beim Mouse-over) an der aktuellen Stunde auf der Linie - in allen Charts mit „Jetzt“-Markierung (z. B. Strompreis, Raumtemperatur, PV, Warmwasser, Ladestand). Beim Mouse-over/Touch erscheint wie bisher die Beschriftung mit dem Hover-Punkt; der „Jetzt“-Punkt bleibt dabei stehen.

## 0.0.45.253

* **Dashboard: Der aktuelle Strompreis über dem Strommast ist jetzt wirklich farbig.** Die Einstufung (günstig/mittel/teuer, dieselben Schwellen wie im Strompreis-Chart: bis 25 ct grün, ab 35 ct rot, dazwischen grau) wurde schon berechnet, aber die Schriftfarbe der Beschriftung wurde von der Stylesheet-Regel des Widgets überschrieben - der Preis stand immer in Dunkelblau. Die Farbe wird jetzt als Inline-Style gesetzt und nutzt dieselben Farbvariablen wie der Chart (hell/dunkel passend). Die Grenzwerte 25/35 ct gelten wie im Chart jeweils inklusive. Die violette Stufe des Charts (ab 80 ct) gibt es beim Preis über dem Mast nicht - dort bleibt es bei rot.

## 0.0.45.252

* **Neuer Aktionsstatus „abgelöst“: Batterie-Aktionen und Heizungs-Solltemperaturen werden abgelöst statt beendet und neu gestartet.** Löst am Stundenwechsel (oder durch einen neuen Optimierungslauf) eine Batterie-Aktion eine andere Batterie-Aktion ab (Netzladen, Entladen verschieben, Laden verschieben untereinander und innerhalb desselben Typs mit neuem Zielwert), wird die alte nicht mehr beendet - bisher setzte „Aktion beenden“ Modus und Limits auf den Ruhewert, nur damit der Start der neuen sie sofort wieder umstellte. Die alte Aktion bekommt den Status „abgelöst“ (Log: „abgelöst durch …“), die neue startet einfach. Damit dabei nichts vom Zustand der alten stehen bleibt (z. B. Modus „Netzladen“ oder Entladelimit 0 W), setzt der Start einer ablösenden Batterie-Aktion die übrigen Limits/den Modus auf den Ruhewert („Max. Ladeleistung“), aber nur, wenn sie davon abweichen. Bei der Heizung wird eine neue Solltemperatur ebenfalls direkt geschrieben (z. B. 23 → 20 °C), ohne Zwischenschritt über den Ruhewert. Übernimmt keine andere Aktion (oder ist deren Aktionstyp ausgeschaltet), wird wie bisher regulär beendet. Entfällt eine laufende Batterie-Aktion durch einen neuen Lauf, wird erst nach allen Batterie-Abgleichen entschieden, ob eine andere sie ablöst oder wirklich beendet wird.

## 0.0.45.251

* **Batterie-Aktionen: fehlgeschlagene Starts/Enden werden alle 30 Sekunden wiederholt (erste 15 Minuten), Ersatz-Aktion startet sofort.** (1) Schlägt der Start oder das Beenden einer Batterie-Aktion fehl (z. B. weil die Integration zum Wechselrichter kurz „unavailable“ ist), wird alle 30 s bis zu 15 Minuten nach dem ersten Fehler neu versucht; danach wie bisher im 15-Minuten-Poll, solange die Aktion läuft. Bei Wiederholungen gibt es keine weitere Push-Nachricht je Versuch und keine 30-s-Wartezeit auf „unavailable“-Entitäten; dieselbe Fehlermeldung steht nur einmal im Log. (2) Am Stundenwechsel wurde ein fehlgeschlagener Start/Beenden bisher trotzdem als erledigt vorgemerkt und nie wiederholt - jetzt wird er wie im Poll behandelt. (3) Beendet ein neuer Optimierungslauf eine laufende Aktion (z. B. „Batterie netzladen“ wird durch eine neu berechnete ersetzt), startet der Ersatz sofort statt erst beim nächsten Viertelstunden-Poll (vorher bis zu 15 Minuten ohne Steuerung: Modus und Limits waren zurückgesetzt). (4) Stundenwechsel, Poll, Wiederholungen und Sofortstart laufen nacheinander, nie gleichzeitig, damit keine Aktion doppelt gestartet wird.

## 0.0.45.250

* **Fix: Am Stundenwechsel läuft das Beenden der alten Aktion jetzt immer vor dem Start der neuen.** Bisher wurden Start und Ende pro Aktionstyp nacheinander abgearbeitet, je nach Reihenfolge im Speicher also manchmal erst der Start der neuen und danach das Beenden der alten Batterie-Aktion. Da „Batterie-Aktion beenden“ Modus und Limits zurücksetzt, überschrieb es den gerade gesetzten Start (z. B. Netzladen-Limit 600 W um 04:00:00, um 04:00:21 wieder auf dem Maximum - der Speicher lud bis zum nächsten Poll unbegrenzt; oder „Entladen verschieben“ 0 W um 03:00:00, 21 s später zurückgesetzt). Jetzt werden im stündlichen Wechsel und im 15-Minuten-Poll zuerst alle Enden (über alle Aktionstypen), dann alle Starts ausgeführt. Es gibt weiterhin immer nur eine Batterie-Aktion zur selben Zeit - geändert ist nur die Reihenfolge der Ausführung.

## 0.0.45.249

* **Zurückgenommen: „Kein Limit“ der Batterie wieder aus der Eingabe „Max. Ladeleistung (kW)“ statt aus dem `max`-Attribut der Entität (Änderung aus 0.0.45.234).** Das `max` der Lade-/Entladeleistungs-Entitäten ist bei manchen Integrationen nicht die echte Leistungsgrenze, sondern nur der erlaubte Eingabebereich - bei SolarEdge z. B. 1.000.000 W statt der tatsächlichen 5.000 W. „Batterie-Aktion beenden“ setzte dort die Limits dadurch auf 1.000.000 W. Das Konfigurationsfeld „Max. Ladeleistung (kW)“ ist deshalb wieder da und wird für das Zurücksetzen der Limits, die Abweichungsüberwachung und die Deckelung von „Batterie netzladen“ genutzt (jeweils zusätzlich auf das `max` der Entität begrenzt, damit Home Assistant den Wert annimmt). **Bitte den Wert in der Konfiguration (Batterie-Kachel) kontrollieren bzw. neu eintragen** - ohne Wert werden beim Beenden keine Limits zurückgesetzt. Die Verfügbarkeits-Hinweise aus 0.0.45.235 bleiben.

## 0.0.45.248

* **Gerätesteuerung: Aktionen mit Fehler zeigen „Fehler“ und bleiben rot.** Bisher war die Karte nur rot, solange der aktuelle Status „Fehler“ war; klappte das Beenden/Starten beim nächsten Poll doch noch (z. B. nach einem kurzen Verbindungsabbruch zum Wechselrichter), stand sie wieder als normal „beendet“ da und der Fehler war nur im Log zu finden. Jetzt merkt sich die Aktion dauerhaft, dass sie auf einen Fehler gelaufen ist (neues Feld „Had Error“): die Karte bleibt rot umrandet und zeigt als Status „Fehler“ statt „beendet“; der Fehlertext steht im aufklappbaren Log. Gilt auch für bereits gespeicherte Aktionen mit einem „Fehler beim Starten/Beenden“ im Log. Aktive/geplante Aktionen behalten ihren Status-Text, werden aber ebenfalls rot umrandet.

## 0.0.45.247

* **Einsatzplan: „Eigenverbrauch“ nach der üblichen Definition berechnet.** Der Wert ist jetzt der Anteil der genutzten PV-Erzeugung, der nicht ins Netz eingespeist wird: (1 − Σ Einspeisung ÷ Σ genutzte PV) × 100, aus den Optimierer-Spalten `PV_GR` und `PV_sum_44`. PV, die in die Batterie geladen wird, zählt damit sofort als Eigenverbrauch. Bisher war es (Verbrauch − Netzbezug) ÷ PV-Prognose: eingespeicherte PV wurde erst bei der späteren Entladung gezählt (blieb Energie am Tagesende im Speicher, fehlte sie), Netzladen der Batterie wurde abgezogen und die PV-Prognose roh (vor Wechselrichterverlusten) als Nenner genommen - das ergab oft einen deutlich zu niedrigen Wert (z. B. 74 % für einen PV-starken Tag). Fehlen die Spalten (ältere Läufe), gilt weiter die alte Formel. „Autarkie“ und die übrigen Kennzahlen sind unverändert.

## 0.0.45.246

* **Warmwasser-Chart: gleichbleibende Verläufe grau statt grün.** Bisher wurde jedes Linienstück grün, sobald der Wert auch nur minimal stieg (Sensorrauschen/Rundungsdifferenzen im Zehntelgradbereich). Jetzt ist ein Stück nur noch bei einem Anstieg von mehr als 0,5 °C je Stunde grün (Aufheizen); darunter bleibt es grau, ein Abfall um 1 °C oder mehr bleibt rot. Gilt für Historie und Prognose, auch für die Ansicht ohne Ist-Vergleich. Die anderen Charts (Raumtemperatur, Ladestände) sind unverändert.

## 0.0.45.245

* **Stromtarif Modul 3, Preis-Prüfzeilen: Börse brutto und netto, zwei Nachkommastellen.** Die Zeile zeigt jetzt z. B. „heute 21-22 Uhr: Fix 27,54 + Börse 23,82 brutto (20,02 netto) = 51,36 ct/kWh“. Der Nettowert ist der Börsenpreis ohne Mehrwertsteuer - so weisen ihn andere Apps (z. B. Tibber) als Spotpreis aus; gerechnet wird mit dem Bruttowert. Alle Werte mit zwei Nachkommastellen, damit die Summe ohne Rundungsabweichung aufgeht (vorher z. B. 27,5 + 23,8 = „51,4“).

## 0.0.45.244

* **Stromtarif Modul 3: Reihenfolge der Tarifstufen-Felder.** Die drei Felder „Fixe Preisbestandteile“ stehen jetzt in der Reihenfolge Niedertarif, Standardtarif, Hochtarif (vorher Niedertarif, Hochtarif, Standardtarif). Nur die Anordnung ändert sich.

## 0.0.45.243

* **Stromtarif Modul 3, Preis-Prüfzeilen: nie die erste oder letzte Stunde eines Zeitfensters.** Beginnt oder endet ein Tarif mitten in einer Stunde, ist der Preis der Randstunde gemischt. Deshalb zeigen die Zeilen jetzt für ein künftiges Fenster dessen zweite Stunde (hat es nur eine, diese), für ein zurückliegendes die vorletzte; liegt die laufende Stunde im Fenster, bleibt sie, solange sie keine Randstunde ist (sonst gilt dieselbe Regel). Ein Fenster ist eine zusammenhängende Folge von Stunden derselben Tarifstufe am heutigen Tag. Nur die Anzeige ändert sich, nicht die Preisberechnung für den Optimierer.

## 0.0.45.242

* **Stromtarif-Zeitfenster: Liste übersichtlich nach Wochentag und Uhrzeit sortiert.** Die eingetragenen Zeitfenster stehen nicht mehr in Eingabereihenfolge durcheinander, sondern als ein Block je Wochentag (Montag bis Sonntag), darin nach Uhrzeit sortiert, z. B. „Montag: 0 - 6 Uhr, NT | 17 - 20 Uhr, HT | 22 - 24 Uhr, NT“. Nur die Anzeige ist sortiert, an den gespeicherten Daten und der Preisberechnung ändert sich nichts; Löschen entfernt weiterhin genau das angeklickte Zeitfenster.

## 0.0.45.241

* **Stromtarif-Zeitfenster: mehrere Wochentage auf einmal wählen.** Die Tagesauswahl im Zeitfenster-Editor (Hoch-/Niedertarif und Modul 3) ist jetzt ein Dropdown mit Häkchen statt einer Einzelauswahl, mit Schnellwahl „Mo-Fr“, „Sa-So“ und „Alle“. Beim Hinzufügen entsteht für jeden gewählten Tag ein eigenes Zeitfenster (gleiche Uhrzeiten, gleicher Tarif) - das gespeicherte Format ist unverändert. Überschneidet sich auch nur ein Tag mit einem bestehenden Fenster, wird kein Fenster hinzugefügt und die Meldung nennt das kollidierende. Ohne gewählten Tag wird die Auswahl rot markiert.

## 0.0.45.240

* **Add-on-Beschreibung: doppelter Schlusspunkt entfernt.** Home Assistant hängt beim Anzeigen der Beschreibung selbst einen Punkt an, die Beschreibung in `config.yaml` endete ebenfalls mit einem - im Add-on-Store stand dadurch „Batteriesteuerung..“.

## 0.0.45.239

* **Stromtarif „Dynamischer Tarif + variable Netzentgelte (Modul 3)“: klarere Eingabe und Preisprüfung je Tarifstufe.** (1) Die drei Felder heißen jetzt „Fixe Preisbestandteile, Niedertarif / Hochtarif / Standardtarif (brutto)“ - gemeint ist, wie bisher gerechnet, der gesamte Aufschlag auf den Börsenpreis (zeitvariables Netzentgelt plus Abgaben, Umlagen, Stromsteuer, Lieferantenmarge und Mehrwertsteuer), nicht nur das Netzentgelt; Tooltips und Hinweistext sagen das jetzt auch. (2) Reihenfolge: erst die Zeitfenster und Quartale, dann die drei Tarifstufen. (3) Hinter jedem der drei Felder steht der heutige Gesamtpreis einer passenden Stunde, z. B. „heute 18-19 Uhr: Fix 18,0 + Börse 12,3 = 30,3 ct/kWh“ - die laufende Stunde, wenn sie in dieser Tarifstufe liegt, sonst die nächste spätere, sonst die zuletzt zurückliegende. Gibt es heute keine Stunde in dieser Stufe, steht dort „heute kein Zeitfenster“, bzw. „gilt im aktuellen Quartal nicht“, wenn das aktuelle Quartal nicht gewählt ist. Es ist eine Stunde statt einer Viertelstunde, weil die Strombörse (Awattar) nur Stundenpreise liefert und die Zeitfenster stundengenau sind. Die Anzeige aktualisiert sich beim Tippen sowie beim Ändern von Zeitfenstern und Quartalen. An der Preisberechnung für den Optimierer ändert sich nichts.

## 0.0.45.238

* **Fix: Aktionsliste (Gerätesteuerung) konnte komplett leer werden - inklusive aller historischen Aktionen.** Ursache: Der lokale Aktions-Speicher wurde beim Schreiben zuerst gekürzt und dann neu befüllt, und ein nicht lesbarer Speicher galt als „leer". Wurde er genau dann gelesen (parallel laufender Job) oder brach das Schreiben durch einen Neustart/ein Update ab, schrieb der nächste Optimierungslauf bzw. Stundenwechsel die leere Liste zurück - alle Aktionen waren weg. Jetzt wird atomar geschrieben (temporäre Datei, dann austauschen), Lesen und Schreiben sind gegeneinander gesperrt, die vorherige Fassung bleibt als Sicherungskopie (`computed_actions.json.bak`) erhalten, und ein defekter Speicher wird aus dieser Kopie wiederhergestellt statt als leer behandelt. Bereits verlorene Aktionen kommen dadurch nicht zurück.

## 0.0.45.237

* **Konfiguration: Warnung am Feld „Max. Vorlauftemperatur (°C)“, wenn die Warmwasser-Entität weniger annimmt.** Liegt der eingetragene Wert über dem Maximum der zugeordneten Warmwasser-Solltemperatur-Entität (`max` bei number-, `max_temp` bei climate-Entitäten), wird das Feld rot markiert, der Grund steht direkt darunter und zusätzlich in der Fehlerkarte oben (mit Sprung zum Feld). Hintergrund: Der Optimierer plant dann Zieltemperaturen, die die Wärmepumpe ablehnt, und die Aktion „Warmwasser“ schlägt fehl. Nur ein Hinweis - an der Steuerung und an den Optimierungsdaten ändert sich nichts. Ist das Maximum nicht lesbar, erscheint keine Warnung. Die Heizungs-Solltemperatur wird nicht verglichen (das ist eine Raumtemperatur, keine Vorlauftemperatur).

## 0.0.45.236

* **Kleine Textanpassungen** (Nutzer-Vorgabe): Im Testergebnis von „Batterie netzladen“ heißt die Anzeige jetzt „Ladeleistung“ statt „Limit Ladeleistung“. Die Karte „Ersparnis Haushaltsstrom / Batterie“ in der Gerätesteuerung zeigt keinen Status („aktiv“/„beendet“) mehr, da sie keine echte gestartete oder beendete Aktion ist.

## 0.0.45.235

* **Fehlermeldungen nennen jetzt die tatsächliche Ursache.** (1) Batterie-Steuerung: Fällt eine Entität erst während der Wiederholversuche aus (z. B. Integration verliert die Verbindung zum Wechselrichter), wird sie in der Meldung jetzt ebenfalls als „nicht verfügbar (unavailable)" genannt - bisher stand dort nur die zuletzt geprüfte Entität, obwohl mehrere Felder gescheitert waren. (2) Warmwasser-Solltemperatur: Die Meldung „Solltemperatur konnte nicht auf X °C gesetzt werden" enthält jetzt in Klammern den Grund (Fehlertext von Home Assistant, Entität nicht verfügbar oder Entität steht unverändert auf dem alten Wert) - bisher stand das nur im Add-on-Log. Gilt auch für das Zurücksetzen und den Test-Button. Am Verhalten der Steuerung selbst ändert sich nichts.

## 0.0.45.234

* **Batterie: „kein Limit" ist jetzt das Maximum der jeweiligen Entität - das Konfigurationsfeld „Max. Ladeleistung (kW)" entfällt.** „Batterie-Aktion beenden" setzt Entladeleistung, Netz-Ladeleistung und PV-Ladeleistung auf das `max`-Attribut der jeweiligen Home-Assistant-Entität zurück (statt auf einen einzigen, vom Nutzer eingetragenen Wert, der für die Lade-/Entladeleistungs-Entitäten nicht passen musste und dessen zweite Verwendung im Tooltip nie erklärt war). Nicht zugeordnete Limit-Entitäten werden dabei übersprungen, ein nicht lesbares Maximum führt zu einer ausdrücklichen Fehlermeldung. Dieselbe Quelle gilt für die Abweichungsüberwachung (erwarteter Ruhewert) und für die Deckelung des Zielwerts von „Batterie netzladen" (Maximum der Netz-Ladeleistungs-Entität, einmal je Berechnung gelesen). Ein bereits eingetragener Wert in bestehenden Konfigurationen wird nicht mehr ausgewertet.

## 0.0.45.233

* **Fix: „Batterie-Aktion beenden" scheiterte bei Wechselrichtern, deren Lade-/Entladeleistungs-Entität weniger als „Max. Ladeleistung" erlaubt** (Nutzer-Log, Huawei LUNA2000: Entladeleistung und Ladeleistung max. 5000 W, „Max. Ladeleistung" 8,8 kW). Das Add-on schrieb 8800 W als „kein Limit", Home Assistant lehnte das mit einem 500er ab - das Zurücksetzen schlug dauerhaft fehl, ein Ladelimit blieb z.B. auf 100 W hängen. Geschrieben wird jetzt höchstens das Maximum der jeweiligen Entität.
* **Fix: falsche Abweichungsmeldungen „Batterie-Entladeleistungslimit/-Ladeleistungslimit weicht ab: erwartet 8.8 kW, gemessen 5.0 kW".** Der erwartete „kein Limit"-Ruhewert wird ebenfalls auf das Maximum der Entität begrenzt; echte Abweichungen (z.B. Limit hängt auf 0,1 kW) werden weiter gemeldet.
* **Fix: Abweichungsüberwachung für per Toggle ausgeschaltete Aktionstypen entfällt** (Batterie, Heizung, Warmwasser, Sonstiger Verbraucher, Auto laden). Dort wird nie etwas ans Gerät geschrieben, ein Unterschied zum Plan-Zielwert (z.B. „Heizungs-Solltemperatur: erwartet 20 °C, gemessen 18 °C") ist der Normalfall und keine Störung.
* **Batterie-Steuerung: Schreibzugriffe werden immer seltener wiederholt** - sofort, nach 10 s, dann nach weiteren 20 s, 30 s, ... (statt alle 10 s). Zwischen den Schreibzugriffen wird nur alle 5 s der Zustand gelesen, damit eine verzögert übernommene Änderung sofort als Erfolg erkannt wird. Schont langsame oder fragile Wechselrichter-Verbindungen (z.B. Modbus).

## 0.0.45.232

* **Batterie-Steuerung: nicht verfügbare Entitäten werden nicht mehr 2 Minuten lang bedrängt, sondern ausdrücklich gemeldet.** Steht eine Entität (z.B. Betriebsmodus oder Lade-/Entladeleistung) in Home Assistant auf „unavailable"/„unknown" - typisch, wenn die Integration die Verbindung zum Wechselrichter verloren hat -, wartet das Add-on höchstens 30 s (gemeinsam für alle Entitäten einer Aktion, falls es nur ein kurzer Aussetzer ist), schreibt dann nicht mehr auf diese Entität und bricht ab. Die Fehlermeldung (Fehlerkarte, „Testen"-Ergebnis, Push) nennt jetzt die betroffenen Entitäten samt Namen und den Hinweis, die Verbindung der Integration zum Wechselrichter zu prüfen. Verfügbare Entitäten der Aktion werden weiterhin gesetzt.

## 0.0.45.231

* **Fix: Batterie-Test/-Aktion wartete je Entität das volle Zeitfenster, statt einmal insgesamt** (bei vier Entitäten bis zum Vierfachen; „Aktion beenden" hätte mit 150 s bis zu 10 Minuten gedauert und lief an Proxys in den Zeitlimit-Fehler). Alle Schreibvorgänge einer Aktion teilen sich jetzt ein gemeinsames Zeitfenster; der Test-Button wartet insgesamt höchstens 90 s.

## 0.0.45.230

* **Batterie-„Testen"-Button wartet jetzt bis zu 150 s statt 20 s auf die Bestätigung** (Nutzer-Meldung: Tests für „PV-Überschuss" und „Netzladen" schlugen mit Fehler 500 fehl, obwohl Home Assistant die Werte etwa eine Minute später übernahm - die Entitäten reagieren verzögert).
* **Log: Add-on-Version beim Start und Fehlerdetails bei fehlgeschlagenem Batterie-Test** - erleichtert die Fehlersuche.

## 0.0.45.229

* **Fix: Geräteverhalten-Abweichungsmeldung für "Batterie-Ladeleistungslimit (PV-Überschuss)" verglich Watt gegen Kilowatt** (Nutzer-Meldung: „Shyft erwartet 5.0 kW, gemessen werden 5000.0 kW" - der Sensor liefert tatsächlich Watt). Der beim Einführen der PV-Überschuss-Ladeleistungslimit-Entität vergessene Eintrag in der Einheiten-Umrechnungstabelle ist jetzt ergänzt.
* **„Zu den Einstellungen"-Link jetzt auch für Geräteverhalten-Abweichungen und nicht erreichbare/veraltete Sensoren** (Nutzer-Vorgabe) - scrollt direkt zum betroffenen Sensorfeld, statt nur zur Fehlermeldung selbst. Das Zielfeld wird dabei jetzt mittig statt nur knapp sichtbar ins Bild gescrollt (gilt für alle „Zu den Einstellungen"-Links, nicht nur die neuen).

* **Fix: eine sofort beendete Aktion, die in derselben Stunde neu angelegt wurde, blieb auf „aktiv“, ohne das Gerät zu steuern** (Nutzer-Meldung „Batterie-Entladen verschieben“: Entladelimit stand auf 5000 W, obwohl die Aktion aktiv war). Die Aktions-ID hängt am Stundenbeginn; beim sofortigen Beenden (neuer Optimierungslauf enthält die Aktion für die laufende Stunde nicht mehr) blieb sie in `startedShyftActionIds`/`endedShyftActionIds` stehen. Legte ein späterer Lauf dieselbe Aktion in derselben Stunde neu an, hielt `process_shyft_actions` sie für „schon gestartet“ und löste weder Start noch späteres Ende aus. Die ID wird jetzt beim sofortigen Beenden aus beiden Listen entfernt.

## 0.0.45.227

* **Deaktivierte Aktionstypen werden in den Charts jetzt hellgrau statt grün/dunkelgrau dargestellt** (Nutzer-Feedback). Ist ein Aktionstyp per Toggle ausgeschaltet, plant der Optimierer trotzdem weiter damit (z.B. eine Warmwasser-Aufheizung im Prognoseverlauf), das Gerät wird aber nie wirklich angesteuert - bisher erschien eine für die Zukunft geplante, aber deaktivierte Aktion trotzdem als normale (grüne) Aktionsfläche, eine bereits abgelaufene gar nicht. Beide Fälle zeigen jetzt eine hellgraue Fläche samt eigenem Legenden-Eintrag „Aktion (deaktiviert)“ - bei der Batterie ersetzt das auch das bisherige Dunkelgrau von „Laden/Entladen verschieben“, wenn deren Aktionstyp deaktiviert ist.

## 0.0.45.226

* **„Command Timeout“ der Batterie ist in der Konfiguration wieder zuordenbar** (Nutzer-Vorgabe) - optionales Feld unter „Batterie netzladen“ und „Batterie-Entladen verschieben“ (dieselbe Entität, zwei Anzeigeorte). Ohne Zuordnung blieb der Standard-Timeout des Wechselrichters (SolarEdge: 3600 s) aktiv, sodass ein Befehl über mehrere Stunden hinweg nach spätestens einer Stunde zurückfiel. Mit Zuordnung setzt das Addon beim Start 60 Min (Netzladen) bzw. 10 h (Entladen verschieben).

## 0.0.45.225

* **Fix: "Bitte Gerätesteuerung testen" blieb sichtbar, während gerade ein Test lief** (Nutzer-Feedback) - der rote Hinweis wird jetzt für die Dauer des Testklicks ausgeblendet und danach wie gehabt passend zum Testergebnis wieder ein-/ausgeblendet.

## 0.0.45.224

* **Stromkosten-/Stromverbrauch-Vergleichscharts zeigen jetzt auch die heutige Historie** (Nutzer-Vorgabe): für bereits vergangene Stunden eine einzelne durchgezogene grüne "Ist"-Linie statt der beiden Prognose-Linien (für die Vergangenheit gibt es kein reales "ohne Optimierung"-Gegenstück) - ab jetzt laufen "Shyft-Plan" (grün) und "Ohne Steuerung" (grau) wie bisher weiter, jetzt aber beide gestrichelt. Datenquelle ist das bereits bestehende Energie-Archiv (zeitgewichteter Ist-Verbrauch/-Netzbezug je Stunde, verrechnet mit dem damaligen Strompreis inkl. PV-Eigenverbrauchsanteil) statt einer einfachen Verbrauch-mal-Preis-Rechnung, damit es methodisch zu den bestehenden Kosten-Werten passt.

* **Fix: im Ladestand-Heimspeicher-Chart war die historische Prognose nicht von der Ist-Linie zu unterscheiden** (Nutzer-Feedback) - beide waren durchgezogen. Die gesamte Prognose-Linie (auch ihr vergangener, als "Alt" gekennzeichneter Abschnitt) ist jetzt durchgehend gestrichelt, wie es die Chart-Legende ohnehin schon versprach.
* **Stromkosten-/Stromverbrauch-Vergleichscharts zeigen jetzt im Titel die Differenz "ohne Optimierung" minus "optimiert" über den gesamten gezeigten Zeitraum.** Bei den Stromkosten als grün hinterlegte "Ersparnis" (nur wenn positiv), beim Stromverbrauch als neutrale "Differenz" ohne Hintergrundfarbe - ein Mehrverbrauch durch die Optimierung ist dort der Normalfall, keine Verschlechterung.

* **"Batterie-Aktion beenden": die Lade-/Entladeleistungslimit-Felder müssen dort nicht mehr (erneut) ausgefüllt werden** (Nutzer-Feedback). Beim Beenden setzt das Addon ohnehin automatisch genau die Entitäten zurück, die bei "Batterie netzladen", "Batterie-Laden verschieben (PV-Überschuss)" und "Batterie-Entladen verschieben" hinterlegt sind - eine erneute Auswahl hier war überflüssig und hätte nur suggeriert, es könnte eine andere Entität sein. Der "Testen"-Button bei "Batterie-Aktion beenden" ist jetzt zusätzlich deaktiviert (mit Begründung), bis diese drei anderen Batterie-Aktionstypen eingerichtet sind - ein Testklick vorher wäre ohnehin nur an einer fehlenden Entität gescheitert.

## 0.0.45.221

* **Aktionsberechnung (Auto laden, Warmwasser, Heizung Soll-Temperatur, Verbraucher an, alle drei Batterie-Verschiebe-Aktionstypen) deckt jetzt den gesamten Optimierungszeitraum ab, nicht mehr nur die ersten zehn Stunden.** Die bisherige Zehn-Stunden-Grenze war reine (unbegründete) Datensparsamkeit - Charts mit Aktions-Hintergrundbalken (z.B. Ladestand Auto) können dadurch auch weiter in der Zukunft liegende, bereits geplante Aktionen anzeigen (behebt den gemeldeten Fall: eine für morgen 13 Uhr geplante Ladesession fehlte bisher im Chart). Die Gerätesteuerung-Tab-Liste selbst bleibt zur Übersichtlichkeit weiterhin auf die nächsten zehn Stunden begrenzt.

## 0.0.45.220

* **Batterie: Ladeleistungsbegrenzung für Netzladen und PV-Überschuss-Verschieben sind jetzt zwei unabhängige Entitäten** statt einer gemeinsamen (Nutzer-Hinweis: bei manchen Wechselrichtern ist das tatsächlich getrennt). Die Felder heißen entsprechend jetzt „Netz-Ladeleistung begrenzen" bzw. „PV-Ladeleistung begrenzen". Ist bereits eine Entität in einem der beiden Felder hinterlegt, wird sie im jeweils anderen Feld als anklickbare Top-Option im Dropdown vorgeschlagen - ein abweichender Sensor lässt sich weiterhin frei wählen. Bestehende Installationen (bisher eine gemeinsame Entität) behalten diese beim Update automatisch für beide Felder, bis man sie bewusst trennt. „Batterie-Aktion beenden" setzt beim Beenden jetzt beide Limits zurück, und die Geräteverhalten-Abweichungsüberwachung prüft beide Entitäten unabhängig voneinander.

## 0.0.45.219

* **Fix: sichtbarer Sprung zwischen Ist und Prognose genau an der laufenden Stunde** (Nutzer-Beobachtung am Warmwasser-Chart, betraf auch Raumtemperatur/Ladestand Auto/Ladestand Heimspeicher/Sonstiger Verbraucher). Die laufende Stunde hat für diese Zustandssensoren immer schon einen echten `actual`-Wert; bisher wurde zusätzlich noch ein (teils längst veralteter) Prognosewert für dieselbe Stunde gezeigt, was wie ein Datensprung aussah. Prognose beginnt jetzt erst eine Stunde nach der aktuellen, nicht mehr ab einschließlich - im Chart entsteht dadurch eine kleine, bewusste Lücke an der „Jetzt"-Linie statt eines irreführenden Sprungs.

## 0.0.45.218

* **„Jetzt"-Markierung jetzt auch im Strompreis-Chart** (und allen anderen über `buildLineChart` gezeichneten Karten, z.B. Außentemperatur/Warmwasser im Fallback) – gleicher gestrichelter senkrechter Strich wie bei den Prognose-vs-Ist-Charts (PV, Ladestände, …), bisher fehlte er dort.

## 0.0.45.217

* **Zurückgerollt:** der Netzladen-Ausschluss aus 0.0.45.216 für die PV-Kalibrierung. Nutzer-Korrektur: Die als Ursache vermutete Sensor-Vorlage ist bewusst so gebaut, dass sie reine PV-Leistung liefert (Korrektur eines bekannten Messfehlers der reinen Modbus-DC-Summe) - keine Vermischung mit Netzladen. Die eigentliche Ursache der „362 kWh"-PV-Prognose ist damit weiterhin ungeklärt; es wird nichts geändert, bis sie wirklich feststeht. Bleibt bestehen: die in 0.0.45.215 eingeführte Ausreißer-Ratio-Bremse (max. 3-fache Abweichung pro Kalibrierungslauf) und die 150-W/m²-Einstrahlungs-Schwelle.

## 0.0.45.215

* **Zurückgerollt:** die in 0.0.45.214 eingeführte Plausibilitätsprüfung für die PV-Prognose (Nutzer-Feedback: verschleiert echte Fehler, statt sie sichtbar zu machen).
* **Echte Ursache der „362 kWh für morgen“-PV-Prognose gefunden und behoben: numerisch instabile Kalibrierung bei schwacher Einstrahlung.** `m2_implied = gemessene Leistung / Einstrahlung` dividiert bei kleiner Einstrahlung durch eine sehr kleine Zahl - ein ansonsten unauffälliger Messwert (z.B. durch einen kurzen Wolkenrand-Lensing-Effekt oder einen Sensor-Spike knapp über der alten 50-W/m²-Schwelle) konnte dadurch einen stark überhöhten `m2_implied`-Wert erzeugen, der sich per EWMA in die dauerhafte Kalibrierung einschlich und sich - vor allem an wiederkehrenden Morgen-/Abendstunden - über mehrere Kalibrierungsläufe hinweg verstärken statt abklingen konnte. Zwei Maßnahmen: `CALIBRATION_MIN_IRRADIANCE_WM2` von 50 auf 150 W/m² angehoben, und ein neuer Ausreißer-Schutz überspringt einen `m2_implied`-Wert komplett (statt ihn gedämpft einfließen zu lassen), wenn er mehr als das 3-fache über oder unter dem aktuellen Kalibrierungswert dieser Stunde liegt.

## 0.0.45.214

* **Fix: PV-Prognose zeigte wiederholt physikalisch unmögliche Ausreißer** (Nutzer-Beobachtung: „362 kWh für morgen“, einzelne Stunden über 100 kW). Der gecachte Optimierungslauf übernahm diese Werte unverändert; sie werden jetzt gegen eine frisch berechnete, garantiert plausible Referenz geprüft und bei Überschreitung (mehr als das 3-fache, und absolut über 1 kW) durch diese Referenz ersetzt, statt unverändert angezeigt zu werden.
* **Fix: „Sonstiger Verbraucher“-Chart erschien weiterhin, obwohl das Gerät aus der Kachel entfernt war.** Geprüft wurde nur die (dabei bestehen bleibende) Sensor-Zuordnung, nicht die eigentliche Geräte-Zuordnung (`integrationMappings`) - dasselbe Muster, das an anderer Stelle im Code bereits für genau diesen Fall vorgesehen ist.

## 0.0.45.213

* **Fix: „Laden verschieben“ war fälschlich grün statt grau.** Nutzer-Korrektur: „Laden verschieben“ bedeutet, dass die Batterie gerade NICHT lädt (wie „Entladen verschieben“ nicht entlädt) - beide zählen jetzt als „passiv“ (grau), nur noch das tatsächlich aktive Netzladen ist grün.

## 0.0.45.212

* **Aktions-Legende heißt jetzt einfach „Aktion“** statt „Aktion geplant/ausgeführt“.
* **Ladestand Heimspeicher: unterschiedliche Aktions-Hintergrundfarben je Aktionsart.** Grün für Laden (Netzladen und PV-Überschuss-Laden verschieben), grau für „nicht entladen“ (Entladen verschieben) - vorher einheitlich grün für alle drei Aktionstypen.
* **Y-Achsen-Beschriftung auf „hübsche“ Schritte gerundet, statt krummer Werte aus Min/Max.** Betrifft alle Dashboard-Charts (Strompreis, Temperatur, PV, Ladestände, Kostenvergleich, …): z.B. 20/40/60 Cent statt 22,4/40,5, oder 0/10/20/30 °C statt krummer Zwischenwerte. Die Schrittweite bleibt variabel je nach Wertebereich des jeweiligen Charts, wird aber immer auf eine der üblichen „nice numbers“ (1/2/2,5/5/10 je Zehnerpotenz) gerundet.

## 0.0.45.211

* **Fix: Außentemperatur/Strompreis zeigten gar keine historischen Stunden.** Beide Charts bezogen ihre Daten bisher aus `/dashboard/chart-data`, das absichtlich „ab jetzt" beginnt (und frühere Stunden sogar explizit abschneidet) - für die neue Historisch/Prognose-Aufteilung fehlte ihnen dadurch die ganze Vergangenheit von heute. Neue, an Mitternacht verankerte Endpunkte `/dashboard/aussentemperatur` und `/dashboard/strompreis` (best-effort mit Rückfall auf die alten Felder).
* **Legende: grau/rot/grün-Erklärung entfernt** (Nutzer-Feedback: selbsterklärend) - übrig bleiben nur noch „Historisch“/„Prognose“.
* **Sonstiger Verbraucher:** Chart heißt jetzt „Sonstiger Verbraucher“ statt „Sonstiges Gerät“ und erscheint gar nicht erst, wenn kein Verbraucher zugeordnet ist (vorher eine leere 0%-Linie).
* **Fix: Legenden-Text brach teils unleserlich mitten im Wort um.** `.dashboardChartLegend` erlaubt jetzt Zeilenumbruch zwischen ganzen Einträgen (`flex-wrap`), einzelne Einträge brechen nicht mehr selbst mitten im Text um (`white-space: nowrap` je Eintrag) - betraf vor allem lange Einträge wie beim Kostenvergleich-Chart und mehrzeilige Legenden (z.B. Ladestand Auto: Anwesenheits- + Aktions-Legende).

## 0.0.45.210

* **Dashboard-Charts: einheitliches Prognose-vs-Ist-Farbschema, fünf neue/erweiterte Karten, kräftigerer Aktions-Indikator.**
  - **Ladestand Heimspeicher:** „Letzter Planungsstand“ heißt jetzt „Prognose“ und teilt sich deren Farbe - nur noch zwei Farben im Chart (Ist, Prognose), Alt (vergangene Stunden) durchgezogen, Neu (Zukunft) gestrichelt. Ist und Prognose sind jetzt zusätzlich grau/rot/grün nach Wertrichtung eingefärbt (gleichbleibend/fallend/steigend) statt fest grün/dunkel.
  - **Raumtemperatur:** die „Innenraum“-Zweitkurve zeigt für die Vergangenheit jetzt die echte Sensorhistorie (`heatpump_temp_indoor_measured`) statt der bisherigen, rein simulierten Optimierer-Temperatur - die bleibt für die Zukunft als Prognose. „Heizung-Soll“ unverändert.
  - **Warmwasser, Ladestand Auto:** wie beim Heimspeicher jetzt Ist (echte Sensorhistorie: Tanktemperatur bzw. EV-SOC) durchgezogen vs. Prognose gestrichelt, grau/rot/grün nach Wertrichtung.
  - **Neu: Sonstiges Gerät.** Bisher gab es dafür nur ein Icon im Energiefluss-Widget - jetzt ein eigener Ein/Aus-Verlaufschart (Ist aus der Schalter-Historie, Prognose aus den geplanten „Verbraucher an“-Aktionsfenstern).
  - **Außentemperatur:** bleibt durchgehend grün, bekommt aber ebenfalls die Historisch-durchgezogen/Prognose-gestrichelt-Aufteilung.
  - **Strompreis:** unverändertes günstig/mittel/teuer-Farbschema, aber alle bereits von Awattar veröffentlichten (also bekannten, nicht vorhergesagten) Preise werden jetzt durchgezogen gezeichnet, auch wenn sie in der Zukunft liegen - erst danach beginnt die gestrichelte Prognose.
  - **Aktions-Indikator** (Hintergrundfläche für Stunden mit aktiver/geplanter Aktion) ist jetzt auf allen Karten mit Prognose-vs-Ist deutlich kräftiger (Deckkraft 0,12 → 0,32, Nutzer-Feedback: bisher kaum erkennbar) und neu auch bei Raumtemperatur, Warmwasser, Ladestand Auto und Sonstiges Gerät vorhanden (vorher nur Ladestand Heimspeicher).
  - Neue Endpunkte `/dashboard/raumtemperatur-forecast-vs-actual`, `/dashboard/warmwasser-forecast-vs-actual`, `/dashboard/ladestand-auto-forecast-vs-actual`, `/dashboard/sonstiges-geraet-forecast-vs-actual`; `_battery_action_hours` ist jetzt eine generische `_action_hours_for(action_names, ...)`, wiederverwendet für alle fünf Aktions-Indikatoren.

## 0.0.45.209

* **Grundlast wird jetzt aus der Sensor-Historie geschätzt - das Dropdown „Grundlast (Ø Dauerleistung)“ entfällt.** Neues Modul `base_load.py`: stündlich werden die abgeschlossenen Stunden des Sensors „Haushalt: Aktuelle Leistung“ ausgewertet, aber nur Stunden, in denen Wallbox und Wärmepumpe (jeweils unter 50 W) und alle „Sonstiger Verbraucher“-Schalter (durchgehend „off“) aus waren; nicht zugeordnete Geräte gelten als aus. Stundenmittel unter 50 W oder über 3 kW gelten als unplausibel und werden verworfen. Das Profil ist der Median je lokaler Tagesstunde, getrennt nach Werktag und Wochenende (letzte 8 gültige Messwerte je Slot, SQLite `/data/base_load.db`). Weil die HA-Historie nur ~10 Tage reicht und die Wärmepumpe im Winter tagelang durchlaufen kann, bleibt ein älteres Profil (z.B. aus dem Sommer) gültig, bis neue gültige Stunden es Slot für Slot überschreiben; fehlt ein Slot, gilt der Gesamtmedian, ganz ohne Messung 500 W.
* Der Wert geht als stündliche Liste `electkwh` (zusammen mit `baseTime`) in die `liveValues`; der Server schreibt sie je Zeile in die optimizer-input.csv (shyft-Server ab 0.46.20.0 - ältere Server ignorieren das Feld und nutzen weiter den festen Wert). `electricityBaseLoad` wird nicht mehr an den Server gesendet.

## 0.0.45.208

* **Fix: Ladestand Heimspeicher konnte für dieselbe Stunde gleichzeitig „Prognose“ und „Letzter Planungsstand“ zeigen.** Der gecachte Optimierungslauf ist an seine eigene Erstellzeit verankert - ist er veraltet (der nächste Lauf lässt auf sich warten), lag seine erste Zeile teils schon in der echten Vergangenheit, wurde dort aber trotzdem noch als „Prognose“ angezeigt (Nutzer-Beobachtung: Tooltip zeigte für eine Stunde Prognose, Ist UND Planungsstand gleichzeitig). „Prognose“ zeigt jetzt nur noch Stunden ab der echten aktuellen Stunde, „Letzter Planungsstand“ ausschließlich davor - beide Linien überschneiden sich für keine Stunde mehr.

## 0.0.45.207

* **Fix: Aktions-Indikator im Ladestand-Heimspeicher-Chart zeigte nie eine normal beendete Batterie-Aktion an.** `_battery_action_hours` erkannte als "tatsächlich ausgeführt" bisher nur Execution Status "yes, started" - eine Batterie-Aktion wechselt beim normalen Beenden aber auf "yes, finished" (bzw. "yes, not finished" bei einem fehlgeschlagenen Beenden-Versuch), dieselbe Unterscheidung wie beim regulären Aktions-Ablauf. Jede bereits abgeschlossene Batterie-Aktion blieb dadurch im Chart unsichtbar, nur eine gerade laufende oder rein geplante wurde markiert (Nutzer-Beobachtung: "ich sehe noch keinen Indikator").

## 0.0.45.206

* **TESTUMGEBUNG-Sticker: Versionsnummer ergänzt, Position korrigiert.** Der Sticker zeigt jetzt zusätzlich die laufende Add-on-Version (dritte Zeile), praktisch um abzugleichen, ob ein Supervisor-Update schon angekommen ist. Außerdem saß der Sticker noch zu hoch und war am oberen Rand nicht ganz lesbar - Position neu berechnet, damit er bei jeder Bildschirmgröße vollständig im sichtbaren Bereich liegt.

## 0.0.45.205

* **Experimentell: „Letzter Planungsstand“ im Ladestand-Heimspeicher-Chart.** Zusaetzliche gepunktete Linie, die fuer bereits vergangene Stunden von heute zeigt, was der zu ihrer Zeit juengste Optimierungslauf fuer sie geplant hatte - macht sichtbar, wie stark der Batterie-Plan im Tagesverlauf durch Neuplanungen noch revidiert wird. Beeinflusst die normale Prognose-Anzeige nicht, ist auf Nutzer-Wunsch als Test gedacht. Die Aufzeichnung beginnt erst mit diesem Update - fruehere Stunden bleiben leer.
* **Fix: Der PV-Prognose-Snapshot verlor bereits eingefrorene fruehe Tagesstunden.** Jeder Optimierungslauf deckt nur noch ab seiner eigenen Erstellzeit vorwaerts ab; ein spaeterer Lauf am selben Tag enthielt fuer laengst vergangene fruehe Stunden keine Zeile mehr, wodurch sie beim naechsten Sync aus dem fuer den PV-Prognose-vs-Ist-Vergleich aufgezeichneten Snapshot herausfielen, statt (wie beabsichtigt) eingefroren zu bleiben. Betraf denselben, neu hinzugefuegten Mechanismus fuer „Ladestand Heimspeicher“ ebenso - beide sind jetzt korrigiert.

## 0.0.45.204

* **Fix: Ein erfolgreicher Test räumt jetzt sofort die dazugehörige „wurde noch nicht erfolgreich getestet“-Problemmeldung ab.** Bisher blieb dieser Hinweis (Problem-Banner auf der Konfigurationsseite) so lange stehen, bis der nächste tatsächliche Ausführungsversuch der Steuerung erfolgreich lief - im schlechtesten Fall erst eine Stunde später, obwohl der Test selbst schon bewiesen hatte, dass die Steuerung funktioniert. Ein Test-Erfolg gibt die Meldung jetzt unmittelbar frei.

## 0.0.45.203

* **Add-on-Name trägt jetzt „(TEST)“ auf einem vom test-Branch gebauten Add-on.** In der Supervisor-Add-on-Liste/-Sidebar heißt das Add-on dann „shyft-power (TEST)“ statt nur „shyft-power“ - zur Unterscheidung, wenn PROD- und Test-Add-on parallel installiert sind. Wird wie der „TESTUMGEBUNG“-Sticker rein zur Build-Zeit in der CI angehängt, ein main-/PROD-Build ist unverändert.
* **Fix: „TESTUMGEBUNG“-Sticker war am linken Rand abgeschnitten.** Sticker verlängert und nach rechts gerückt, damit „Add-on: TESTUMGEBUNG“ / „Bubble: TEST“ vollständig lesbar sind.

## 0.0.45.202

* **Ladestand Heimspeicher: Aktions-Indikator im Chart.** Stunden mit einer Batterie-Aktion (Netzladen, Entladen verschieben oder Laden verschieben) sind jetzt als grün eingefärbte Fläche hervorgehoben, Stunden ohne bleiben unauffällig. Für die Vergangenheit/laufende Stunde zählt nur, was tatsächlich ausgeführt wurde (Execution Status „yes, started“ - eine nur geplante, aber fehlgeschlagene oder noch nicht gestartete Aktion zählt nicht mit), für die Zukunft die aktuell geplanten Aktionen. Datenquelle ist ausschließlich der ohnehin nie beschnittene lokale Aktions-Store, kein neuer Speicherort nötig.

## 0.0.45.201

* **Ladestand Heimspeicher: Ist-Werte kommen jetzt aus der echten Sensorhistorie.** Wie beim PV-Leistung-Chart zeigt die Kurve ab 0 Uhr eine durchgezogene Ist-Linie aus der tatsächlichen `battery_state_of_charge`-Historie, dann eine senkrechte „Jetzt“-Markierung, danach gestrichelt die Prognose des zuletzt gecachten Optimierungslaufs (`SOC_B`) - keine Optimierer-Daten mehr für die Vergangenheit. Bewusst ohne eingefrorenen Prognose-Snapshot (anders als bei PV): der Ladestand hat keine sich im Tagesverlauf ändernde Wetterprognose, die einfache Variante genügt. Neuer Endpunkt `/dashboard/battery-soc-forecast-vs-actual`; schlägt er fehl, zeigt die Kachel wie bisher die reine Prognose. Die Chart-Funktion ist jetzt allgemein für „Prognose vs. Ist“ nutzbar (`buildForecastActualChart`), PV läuft unverändert darüber.

## 0.0.45.200

* **Neu: „TESTUMGEBUNG“-Hinweis auf einem vom test-Branch gebauten Add-on.** Ein schräger Sticker oben links zeigt „Add-on: TESTUMGEBUNG“ plus „Bubble: TEST“ bzw. „Bubble: LIVE“ (je nachdem, ob der hinterlegte shyft_access_key ein test_-Präfix trägt) - auf allen Tabs sichtbar. Erscheint ausschließlich auf einem vom test-Branch gebauten Image (CI schreibt den bauenden Branch vor dem Docker-Build in eine Datei, die das Add-on beim Start liest); ein main-/PROD-Build zeigt den Hinweis nie, unabhängig vom verwendeten Schlüssel.

## 0.0.45.199

* **Fix: Dashboard-Cache-Schreiben atomar gemacht.** Bisher wurde die Cache-Datei fürs Dashboard direkt überschrieben statt (wie die Konfigurationsdatei) über eine temporäre Datei + atomarem Umbenennen. Traf ein Seitenaufruf genau auf einen laufenden Schreibvorgang (stündlicher Sync oder Optimierungs-Trigger), konnte er die Datei nur teilweise geschrieben lesen und scheiterte mit einem JSON-Fehler - sichtbar als regelmäßig kurz aufblitzendes „Diagrammdaten konnten nicht geladen werden“, bis der nächste 30-Sekunden-Refresh wieder eine vollständige Datei antraf. Das Schreiben ist jetzt atomar, ein Lesezugriff trifft immer entweder die alte oder die neue vollständige Datei.
* **„Fahrt planen“ sitzt im Desktop-Layout jetzt auch direkt im Energiefluss-Widget.** Zentriert unter dem Auto-Icon samt Beschriftung, wie es im Mobil-Layout bereits der Fall war - der alte Button unter dem „Ladestand Auto“-Chart entfällt auf dem Desktop-Layout damit (Mobil-Layout unverändert).

## 0.0.45.198

* **Fix: Dashboard verlor Raumtemperatur-, Warmwasser-, Batterie- und Auto-Chart.** Der stündliche Dashboard-Sync holte den neuesten Optimierungslauf allein anhand von `input_csv` und Erstellzeitpunkt - hatte der Optimierer für diesen Lauf noch keine `output_csv` geliefert (noch nicht fertig oder in seinen eigenen 600s-Timeout gelaufen), wurde trotzdem eine leere `output_csv` in den Dashboard-Cache geschrieben. Damit blieben „PV-Leistung“ und „Deine Stromkosten“ (kommen aus `input_csv` bzw. dem lokal berechneten Base Case) zwar sichtbar, aber „Raumtemperatur“, „Warmwasser“, „Ladestand Heimspeicher“ und „Ladestand Auto“ (alle aus `output_csv`) zeigten „Keine Daten verfügbar“, obwohl zuvor ein vollständiger Lauf gecacht war. Ein Lauf ohne `output_csv` wird jetzt übersprungen; der Cache behält den letzten vollständigen Lauf, bis Bubble einen neuen mit Ergebnis liefert.

## 0.0.45.197

* **PV-Historie: zeitgewichtetes Mittel statt erstem Messwert.** Für die PV-Historie, die an Shyft übertragen wird, und die Ist-Kurve im PV-Diagramm galt bisher der jeweils erste Messwert eines 20-Minuten-Abschnitts für den ganzen Abschnitt. Ein aus mehreren Werten berechneter PV-Sensor (z. B. Wechselrichter + Batterie über Modbus) zeigt beim Aktualisieren für wenige Millisekunden einen falschen Zwischenwert – der landete so als PV-Leistung für 20 Minuten in der Historie (beobachtet: 1,16 kW um 2 Uhr nachts). Jetzt zählt jeder Messwert nur so lange, wie er tatsächlich galt; kurze Ausreißer fallen nicht mehr ins Gewicht.
* **PV-Prognose-Kalibrierung ebenfalls zeitgewichtet.** Die tägliche Anpassung des PV-Prognosemodells bildete pro Stunde den einfachen Durchschnitt aller Messpunkte – bei einem solchen Sensor war etwa jeder zweite Messpunkt ein kurzer Ausreißer und zählte genauso viel wie ein 5 Minuten gültiger Wert. Jetzt zählt auch hier jeder Messwert nur so lange, wie er galt; Zeiten, in denen der Sensor „nicht verfügbar“ war, zählen nicht mit.

## 0.0.45.196

* **Fix: „×“-Löschknopf an den Entitäts-Eingabefeldern schwebte abseits vom Feld.** Seit der Begrenzung der Eingabefelder auf 420 px Breite (0.0.45.176) blieb der Rahmen um Löschknopf und Dropdown-Pfeil auf voller Kartenbreite, während das sichtbare Eingabefeld selbst nur noch 420 px breit war - beide sahen dadurch aus wie losgelöst neben dem Feld (betraf u. a. die vier Sensorfelder der Wechselrichter-Kachel). Der Rahmen ist jetzt auf dieselbe Breite begrenzt wie das Feld, Löschknopf und Pfeil sitzen wieder direkt daran.

## 0.0.45.195

* **Sensor-Auswahl: Template-Helfer am Gerät werden jetzt angeboten.** Ein Template-Sensor, der in Home Assistant einem Gerät zugewiesen ist (z. B. eine selbst berechnete PV-Leistung am SolarEdge-Modbus-Wechselrichter), erscheint jetzt auch in der Sensor-Auswahl der Integration dieses Geräts. Bisher tauchte er nur auf, wenn man zusätzlich den Template-Helfer selbst als Gerät auswählte.

## 0.0.45.194

* **Behoben: Aktionen mit Zeitfenster „13:00 – 13:00“, die trotzdem „aktiv“ waren.** Kam ein Optimierungslauf erst nach Ablauf seiner Startstunde an (z. B. um 12:55 erstellt, aber erst nach 13:00 abgeholt), wurde für die bereits vergangene Stunde noch eine „aktive“ Aktion angelegt – mit Beginn = jetzt und Ende = 13:00. Aus bereits abgelaufenen Stunden werden jetzt keine Aktionen mehr erzeugt; die übrigen Stunden des Laufs bleiben unverändert (die laufende Stunde startet wie gewohnt sofort).
* **Zusätzliche Absicherung:** Aktionen, deren Ende nicht nach ihrem Beginn liegt, werden grundsätzlich nicht mehr angelegt.

## 0.0.45.193

* **Heizung Soll-Temperatur: Untergrenze wie im Optimierer.** Statt fix 17 °C gilt jetzt „Gewünschte Raumtemperatur (mindestens)“ minus 4 °C als Untergrenze (z. B. 17 °C bei 21 °C); die Obergrenze bleibt 25 °C.

## 0.0.45.192

* **Zielwerte der Aktionen werden jetzt auf plausible Grenzen begrenzt.** Die Optimierung liefert gelegentlich unplausible Werte (beobachtet: „Auto laden“ mit 100000 kW und Ziel-Ladestand 124750 % bei stark negativem Strompreis). Beim Erzeugen der Aktionen gilt jetzt:
  * **Auto laden:** höchstens die maximale Wallbox-Leistung aus „Max. Anzahl an Phasen“ × „Max. Stromstärke (pro Phase)“ × 230 V; der angezeigte Ziel-Ladestand höchstens 100 %.
  * **Heizung Soll-Temperatur:** zwischen 17 °C und 25 °C.
  * **Warmwasser:** höchstens die „Max. Vorlauftemperatur (°C)“ aus der Konfiguration (Standard 55 °C).

## 0.0.45.191

* **Fehlerkarte: Link zum Sensor in Home Assistant.** Meldet die Karte, dass ein Sensor keinen Wert liefert (unavailable) oder veraltet ist, steht dahinter jetzt „Integration in Home Assistant öffnen“ – der Link führt direkt zur Integration, zu der der Sensor gehört. Gehört der Sensor zu keiner Integration (z. B. Template-/YAML-Sensor), heißt der Link „Sensor in Home Assistant öffnen“ und öffnet die Entitätenliste, gefiltert auf den Sensor.

## 0.0.45.190

* **Warmwasser-Test: Hinweis zum Beenden.** Hat der Test die Warmwasserbereitung ausgelöst (bei Erfolg, aber auch wenn der Status nicht rechtzeitig umgesprungen ist), steht in der Meldung jetzt zusätzlich „Der Test beendet die Warmwasserbereitung nicht. Bitte manuell beenden!“

* **Hilfe-Assistent: Support-Anfrage neu geregelt - Logging startet erst per Klick.** Bisher startete das 5-Minuten-Logging schon beim Anzeigen des Formulars, und der Button „Log senden“ war missverständlich. Jetzt steht im Formular „Bitte klicke „Logging starten“ und stelle das Problem dann noch einmal nach. Das Log wird nach Ablauf von 5 Minuten an shyft-power gesendet.“ Der Button „Logging starten“ ist erst klickbar, wenn eine Problembeschreibung eingetragen ist - Logs ohne Beschreibung gibt es nicht mehr. Der Klick aktiviert das ausführliche Logging für 5 Minuten (mit Countdown), sperrt Beschreibung und E-Mail und sendet danach immer automatisch Log und Beschreibung an shyft-power, auch bei geschlossenem Chat. Ein bereits laufendes Logging-Fenster wird dabei auf volle 5 Minuten neu gestartet. Der Endpunkt `/assistant/support/start` entfällt; `/assistant/support/send` startet das Logging selbst.

## 0.0.45.189

* **Warmwasser-Test: wartet jetzt bis zu 3 Minuten und fragt den Status aktiv nach.** Cloud-Integrationen wie ViCare pollen nur alle paar Minuten – bei der Vitocal sprang „Einmalige Ladung“ erst ~2 Minuten nach dem Aktivieren auf An, der Test gab aber schon nach 90 s auf. Der Test wartet jetzt bis zu 3 Minuten und stößt alle 30 s per `homeassistant.update_entity` eine Aktualisierung des Status-Sensors an.
* **Behoben: „Warmwasser gerade erwärmt?“-Status auf der Konfigurationsseite blieb veraltet.** Die Anzeige wurde nur beim Seitenladen bzw. Speichern aktualisiert – jetzt auch beim regelmäßigen Live-Refresh (alle 30 s) und direkt nach dem Test.

## 0.0.45.188

* **Hilfe-Assistent: Aufforderung nach Ende des Loggings.** Ist das 5-Minuten-Logging abgelaufen und wurde noch nicht auf „Log senden“ geklickt, lautet der Hinweis jetzt „Das detaillierte Logging ist beendet. Bitte die Logs jetzt senden.“

## 0.0.45.187

* **Hilfe-Assistent: Support-Formular klarer formuliert.** Der Logging-Hinweis sagte „Das Log wird nach Ablauf der 5 Minuten gesendet.“ - das klang, als würde automatisch gesendet. Gesendet wird aber erst nach dem Klick auf den Button. Der Hinweis lautet jetzt „… Bitte stelle das Problem jetzt noch einmal nach und klicke danach „Log senden“.“, der Button heißt „Log senden“ statt „An shyft-power senden“.

## 0.0.45.186

* **Hilfe-Assistent: Chat bleibt beim Nachstellen des Problems offen.** Solange das Support-Formular („Log senden“) angezeigt wird, schließt ein Klick irgendwo im Add-on den Chat nicht mehr - man kann das Problem also nachstellen, während der Countdown läuft. Schließen geht weiterhin über × oder Esc.
* **Hilfe-Assistent: Hinweistext im Support-Formular angepasst:** „… und das Add-on-Log (höchstens 1 MB, höchstens die letzten 5 Minuten).“

## 0.0.45.185

* **Hilfe-Assistent: Aufgeräumtes Layout.** Unter der KI-Eingabe steht jetzt direkt der Datenschutzhinweis, darunter (durch Trennlinien abgesetzt) der Text „Du kannst uns bei einem Problem deine Log-Dateien senden. Wir schauen uns das Problem dann an und versuchen es zu beheben.“ mit dem Link „Log senden“ und ganz unten der Hinweis auf info@shyft-power.com. Öffnet man das Support-Formular über „Log senden“, werden KI-Eingabe und Datenschutzhinweis ausgeblendet, sodass nur noch das Formular im Blick ist.

## 0.0.45.184

* **Hilfe-Assistent: „Problem an das Shyft-Team melden (Log senden)“ auch ohne KI.** Unter dem Eingabefeld steht jetzt immer ein Link, der dasselbe Support-Formular öffnet wie das Angebot der KI - auch wenn in Home Assistant keine KI (z. B. Google Gemini) eingerichtet ist. Die Beschreibung ist mit den aktuell aktiven Problemen aus der Fehlerkarte vorbelegt (bis zu drei, bearbeitbar); das 5-Minuten-Logging startet wie gehabt mit dem Formular. Pro Chat gibt es weiterhin nur ein Formular, ein zweiter Klick springt zu ihm.

## 0.0.45.183

* **Neu: Hilfe-Assistent kann Log und Problembeschreibung an das Shyft-Team senden.** Geht es in einer Antwort um ein Integrationsproblem oder einen Fehler, den die KI nicht sicher lösen kann, hängt sie am Ende die Markierung `[[SUPPORT_ANGEBOT: kurze Problembeschreibung]]` an. Der Chat zeigt die Markierung nie an, sondern (höchstens einmal pro Chat) ein Formular: bearbeitbare Beschreibung, optionale E-Mail-Adresse für eine Rückmeldung, ein Hinweis auf die gesendeten Daten und der Button „An shyft-power senden“. Sobald das Formular erscheint, ist das ausführliche Logging für 5 Minuten aktiviert (mit Countdown und der Bitte, das Problem noch einmal nachzustellen); danach schaltet es sich von selbst auf den Wert der Add-on-Option zurück. Der Klick auf „An shyft-power senden“ stellt die Anfrage ein: nach Ablauf der 5 Minuten (auch bei geschlossenem Chat) holt das Add-on das Log der letzten 5 Minuten, schwärzt Zugangsdaten (Supervisor-Token, `shyft_access_key`, Token/Passwörter), begrenzt es auf 1 MB (die neuesten Zeilen bleiben, einzelne Zeilen werden auf 2.000 Zeichen gekürzt) und sendet es an den Bubble-Workflow `ha_addon_error_logging` (Test bzw. Produktion je nach Zugangsschlüssel): `user` = Nutzer-ID, `meta` = Beschreibung, Leerzeile, `addon_version=…` und ggf. `email=…`, `error_type` = `service_request`, `error_message` = das Log. Der Status (wartet/gesendet/Fehler) erscheint im Formular. Ohne shyft-power-Konto (Demomodus) ist das Senden nicht möglich; ein Add-on-Neustart während des Wartens bricht den Versand ab (das Formular weist darauf hin). Der bestehende Fehlerreport bleibt unverändert.

## 0.0.45.182

* **Wallbox-Test: Erfolgsmeldung ehrlicher formuliert.** Ob das Laden nach „Laden beenden“ wirklich aufhört (Ladeleistung zurück auf 0), prüft der Test nicht. Die Meldung lautet deshalb jetzt „Die Wallbox hat erfolgreich geladen. Bitte prüfe kurz in deiner Wallbox-App, ob das Laden auch erfolgreich beendet wurde.“ statt „… nachweislich geladen.“

## 0.0.45.181

* **Wallbox-Test prüft jetzt, ob die Wallbox wirklich lädt.** Bisher galt „Laden starten“ als erfolgreich, sobald Home Assistant alle Befehle (Phasen, Ampere, Start) fehlerfrei angenommen hatte - eine Wallbox, die den Start ignoriert (Auto nicht eingesteckt/ladebereit, Freigabe ausstehend, Lastmanagement), wurde trotzdem als „erfolgreich“ gemeldet, obwohl sich nur die Ampere-Zahl geändert hatte. Jetzt wartet der Test nach jedem Start-Schritt (2,3 kW und 6,9 kW) bis zu 60 s darauf, dass der zugeordnete Sensor „Wallbox: Ladestrom“ mindestens 0,3 kW meldet. Bleibt die Ladeleistung aus, schlägt der Test mit einer verständlichen Meldung fehl („Home Assistant hat die Befehle angenommen, die Wallbox lädt aber nicht … Ist das Auto eingesteckt und ladebereit?“); „Laden beenden“ wird trotzdem noch gesendet. Gilt für „Dreistufig“ und „HA-Automation“. Ist der Sensor nicht lesbar, bleibt es bei der bisherigen Bewertung, mit Hinweis im Ergebnis. Die Meldung an shyft-power bei Fehlern bleibt unverändert (dieser Fall wird nicht gemeldet). Der Test dauert dadurch im Fehlerfall bis zu ca. 1,5 min je Schritt länger.
* **Fix: „Laden beenden“ setzte einen fehlgeschlagenen Wallbox-Test wieder auf „bestanden“.** Der Beenden-Schritt des Tests speicherte sein Ergebnis unter demselben Schlüssel wie der Start-Test, sodass ein erfolgreiches Beenden nach einem fehlgeschlagenen Start den Test serverseitig als bestanden markierte (die Anzeige zeigte weiter den Fehler). Erfolge des Beenden-Schritts werden nicht mehr gespeichert, Fehlschläge weiterhin.

## 0.0.45.180

* **Fix: „Aktuelle Leistung Wärmepumpe (elektrisch)“ bot Buttons und Schalter an.** Die Auswahl ließ jede Entität durch, deren Zustand „unknown“/„unavailable“ war und die keine Einheit meldet (dort lässt sich Einheit/Geräteklasse nicht prüfen) - dadurch erschien z. B. `button.e3_vitocal_16_einmalige_ladung_deaktivieren`. Jetzt werden nur Sensoren mit der Einheit W/kW angeboten; die Ausnahme für nicht prüfbare Entitäten gilt nur noch für Messwert-Domains (`sensor`, `number`, `input_number`, `climate`, `water_heater`) - Buttons, Schalter, Szenen usw. erscheinen in keinem Sensorfeld mehr als „nicht prüfbar“. Betrifft auch die Leistungsfelder des Wechselrichters und alle Geräteklassen-Felder.
* **„Aktuelle Leistung Wärmepumpe“ löst keine Fehlermeldung mehr aus.** Der Sensor fließt nicht in die Optimierung ein (nur Anzeige im Energiefluss-Widget); fehlt er oder ist er „unavailable“, erscheint kein Problem mehr. Eine bereits offene Meldung dazu wird beim nächsten Add-on-Start automatisch abgeräumt.

## 0.0.45.179

* **Fehlermeldung auf dem Dashboard führt nach ganz oben auf der Konfigurationsseite.** Bisher blieb beim Wechsel vom Dashboard über den Problem-Banner (oder einen „zu den Einstellungen“-Link von einem anderen Tab aus) die Scrollposition der Konfigurationsseite erhalten - war man dort vorher heruntergescrollt, lag die Fehlerkarte mit der Meldung außerhalb des Bildes. Die Konfigurationsseite beginnt in diesem Fall jetzt immer ganz oben. Innerhalb der Konfigurationsseite springt „zu den Einstellungen“ weiterhin zur betroffenen Kachel.

## 0.0.45.178

* **Deaktivierte Steuerungen melden keine Fehler mehr.** Steht der Toggle einer Steuerung (Verbraucher, Heizung Soll-Temperatur, Warmwasser, Auto laden, Batterie-Aktionen, PV-Einspeisung/§14a) auf „inaktiv“, erscheint weder auf dem Dashboard noch auf der Konfigurationsseite eine Meldung, wenn die Steuerung nicht eingerichtet oder nicht getestet ist: keine „Noch nicht erfolgreich getestet“-Warnung, kein „… noch nicht vollständig konfiguriert“-Eintrag für diese Steuerung, kein roter Hinweis „Bitte Gerätesteuerung testen“ bzw. „Befülle den Sensor …“, und die Kachel klappt deswegen nicht mehr auf. Das Umschalten wirkt sofort (ohne Neuladen), auch beim Wieder-Aktivieren.

## 0.0.45.177

* **Warmwasserbereitung: `number.set_value` ist kein wählbarer Befehl mehr.** `number.set_value` setzt nur einen Zahlenwert und aktiviert keine Warmwasserbereitung; dennoch stand er in der Befehlsauswahl und blendete ein Feld „value“ mit einem festen Wert ein. Die Solltemperatur setzt Shyft ohnehin selbst dynamisch: während einer „Warmwasser“-Aktion aus deren Zielwert (Sensorfeld „Warmwasser: Solltemperatur“), beim Test 5 °C über dem aktuellen Sollwert. Der Befehl wird deshalb aus der Auswahl entfernt. Ein bereits gespeicherter `number.set_value`-Befehl wird beim Laden verworfen (Befehlsfeld leer, Warmwasser gilt bis zur Auswahl eines echten Aktivierungsbefehls als nicht vollständig eingerichtet) und in der Ausführung nicht mehr aufgerufen (klare Fehlermeldung statt stillem Setzen eines festen Werts).

## 0.0.45.176

* **„Auto laden“: Toggle sitzt rechts neben der großen Überschrift.** Die zusätzliche kleine Titelzeile (mit Haken und Toggle) über der gleichlautenden großen Überschrift entfällt - Haken und Toggle stehen jetzt in der großen Überschrift „Auto laden“, der Toggle ganz rechts. Bei „Heizung Soll-Temperatur“, „Warmwasserbereitung“ und den übrigen Steuerungen steht der Toggle ebenfalls rechts in der Titelzeile; die Titelzeile ist dafür ausdrücklich auf volle Breite gesetzt, damit die Ausrichtung nicht vom umgebenden Layout abhängt.

## 0.0.45.175

* **Fix: „Noch nicht erfolgreich getestet“ blieb nach dem Entfernen eines Geräts stehen.** Wird das Gerät einer Kachel (z. B. „Sonstiger Verbraucher“) wieder gelöscht, bleiben seine Sensor-/Aktions-Zuordnungen in der Konfiguration erhalten und ließen den Aktionstyp weiterhin als „vollständig eingerichtet, aber nicht getestet“ erscheinen - das Problem-Banner zeigte „1 Problem“ für ein Gerät, das es gar nicht mehr gibt. Die Test-Warnung erscheint jetzt nur noch für Kacheln, denen aktuell ein Gerät zugeordnet ist (gilt für alle Aktionstypen: Verbraucher, Heizung, Warmwasser, Auto laden, Batterie).

## 0.0.45.174

* **Neu: „Sonstiger Verbraucher“ kann mehrere Geräte umfassen.** Statt einer einzelnen Entität wählst du jetzt wie beim Wechselrichter mehrere Schalt-Entitäten aus (Chips + durchsuchbare Liste). Die Steuerung schaltet dann alle ausgewählten Entitäten gemeinsam an bzw. aus (ein einziger `homeassistant.turn_on`/`turn_off`-Aufruf mit der ganzen Liste). Beim Test listet „Aktueller Status“ jedes Gerät einzeln (`Zweitkühlschrank: An`, `Poolpumpe: Aus`, …); „Test: Ende“ wird angeboten, sobald alle an sind, sonst „Test: Start“. Für das Dashboard zählt der Verbraucher nur als „an“, wenn alle lesbaren Geräte an sind, und die Staleness-Anzeige richtet sich nach dem am längsten nicht aktualisierten Gerät; der Geräteverhalten-Abgleich meldet eine Abweichung auch bei nur teilweise eingeschalteten Geräten. Ein bereits gespeicherter einzelner Verbraucher wird automatisch als Auswahl übernommen. Kommt ein Gerät hinzu, muss die Steuerung neu getestet werden (Test-Fingerprint enthält jetzt die Geräteliste).
* **„Sonstiger Verbraucher“: Texte und Felder überarbeitet.** Der Hilfetext der Entitäten-Auswahl lautet jetzt „An/Aus-Zustand des bzw. der sonstigen Verbraucher(s), die du über shyft-power schalten möchtest.“; die Strompreis-Grenze lässt sich in ganzen Cent hoch- und runterklicken (vorher 0,5-Schritte) und erklärt, dass Shyft den gewichteten Durchschnittspreis aus PV- und Netzstrom verwendet; „Leistung des Geräts“ heißt jetzt „Geräteleistung“ (Hilfetext: „Ungefähre Dauerleistung des Geräts bzw. der Geräte. Angabe wird für die Shyft-Optimierung benötigt.“).
* **Konfigurationsseite: Toggles größer und einheitlich rechtsbündig, Eingabefelder kürzer.** Die Schalter zum Aktivieren/Simulieren der Geräteaktionen sind etwas größer und sitzen in jeder Titelzeile ganz rechts am Rand. Dafür enden Eingabefelder auf breiten Bildschirmen nach höchstens 420 px (wie die Geräteauswahl) statt am rechten Kartenrand; mobil bleibt es bei voller Breite.

## 0.0.45.173

* **Fix: Link "Jetzt aktualisieren" im Update-Hinweis führte auf eine 404-Seite.** Der Link zeigte auf `/hassio/addon/<slug>/info` - die Home-Assistant-Oberfläche für die Add-on-Detailseite liegt aber unter `/hassio/addon/<slug>` (ohne `/info`).

## 0.0.45.172

* **Fix: Log-Eintrag bei geändertem Zielwert nannte bei „Heizung Soll-Temperatur“ und „Warmwasser“ fälschlich „kW“ statt „°C“.** Die Zeile „HH:MM Uhr: neuer Zielwert X kW“ im Aktions-Log verwendete für alle Aktionstypen pauschal „kW“ - bei den beiden Temperatur-Aktionen stand dort z. B. „neuer Zielwert 25.0 kW“ statt „25.0 °C“. Jetzt richtet sich die Einheit nach dem Aktionstyp.

## 0.0.45.171

* **Diagnose „Plan teurer als Base Case“ läuft jetzt auch beim Add-on-Start.** Der ausführliche Log-Eintrag `[Shyft] Optimierer-Plan teurer als Base Case …` entstand bisher nur, wenn ein *frischer* Optimierungslauf verarbeitet wurde. Ein Neustart (z. B. Update) leert das Container-Log, und kam danach kein neuer Lauf, fehlte die Diagnose zu der Karte „Ersparnis Haushaltsstrom / Batterie“ komplett. Jetzt wertet das Add-on beim Start den zuletzt gecachten Lauf noch einmal aus: immer mit einer kurzen Zeile `[Shyft] Plan-vs-Base-Diagnose (gecachter Lauf …): base48=…, opt48=…, diff(opt-base)=…` (zeigt, dass die Auswertung lief), und ist der Plan teurer als der Base Case, folgt zusätzlich die ausführliche Zeile.

## 0.0.45.170

* **PV-Überschussladen: Die Session läuft über die volle Stunde hinaus weiter, statt jede Stunde zu enden und neu zu starten.** Bisher wurde die Session zur vollen Stunde mit „Stunde abgelaufen“ beendet (samt Stopp-Kommando an die Wallbox, einer „beendet“- und einer „gestartet“-Benachrichtigung) und unmittelbar als neue Karte wieder eröffnet. Jetzt wird sie zur vollen Stunde um eine weitere Stunde verlängert (Log: „Stunde verlängert“) - eine Karte, keine Wallbox-Unterbrechung, keine doppelten Benachrichtigungen. Voraussetzung sind dieselben Bedingungen wie für einen Neustart: Auto ladebereit, Heimspeicher-SOC über der Stoppgrenze, Auto-Ladestand unter dem Limit und weiterhin PV-Überschuss. Der Überschuss wird dabei ohne die eigene Last der Session beurteilt (Netz-Leistung minus Wallbox-Leistung), denn solange die Wallbox lädt, ist der Netz-Sensor ausgeregelt und zeigt selbst bei reichlich PV keine Einspeisung. Ist die Bedingung nicht erfüllt, endet die Session wie bisher mit „Stunde abgelaufen“.
* **Ersparnis mehrstündiger PV-Überschuss-Sessions wird je Stunde bewertet.** Die geladene Energie wird an den Stundengrenzen aufgeteilt und mit `p_buy`/`p_sell` der jeweiligen Stunde bewertet und summiert. Die Preise einer Stunde werden bei deren Beginn in der Session festgehalten (der Dashboard-Cache enthält nur den jeweils letzten Optimierungslauf, vergangene Stunden ließen sich sonst nicht mehr nachschlagen).
* **Karten-Untertitel zeigt die geladene Energie statt der Ziel-Leistung.** „PV-Überschussladen (5.4 kW)“ zeigte nur den zuletzt eingestellten Zielwert der Regelung und ließ sich nicht einordnen; jetzt steht dort die bisher (bzw. insgesamt) geladene Energie, z. B. „PV-Überschussladen (3.1 kWh)“.

## 0.0.45.169

* **Fix: Heizungs-Test meldete "Fehler beim Testen", obwohl er erfolgreich durchlief.** Der Test dauert wegen der Cloud-Latenz der Wärmepumpe mehrere Minuten und lief bisher als EINE HTTP-Anfrage; Proxys mit Zeitlimit (z.B. Cloudflare-Tunnel, Nabu Casa) brachen sie ab, die Anzeige zeigte den Fehler, während der Test im Hintergrund weiterlief und die Temperatur tatsächlich verstellt und zurückgesetzt wurde. Jetzt startet ein Klick den Test nur noch (Hintergrund-Thread), die Seite zeigt den Fortschritt an ("Erhöhung auf 21 °C gesendet, warte auf Bestätigung …" / "Zurücksetzen …") und das Endergebnis. Nach einem Neuladen der Seite wird ein noch laufender Test wieder aufgegriffen; ein zweiter Klick startet keinen zweiten Test.

## 0.0.45.168

* **Einsatzplan: Kennzahlen und Text zählen jetzt nur noch die Stunden ab jetzt.** Bisher stand immer "für die nächsten 48 Stunden", obwohl der Optimierungslauf schon Stunden alt sein konnte und die ersten Stunden längst vergangen waren - die Kennzahlen (Stromverbrauch, ø Netzstrom, Autarkie, Eigenverbrauch, Stromertrag) schlossen diese mit ein. Jetzt werden nur die verbleibenden Stunden (ab der aktuellen) gerechnet, und der Text nennt genau diese Anzahl ("für die nächsten 45 Stunden"). Außerdem steht bei einem veralteten Plan das Ausrufezeichen ohne Leerzeichen direkt hinter "Uhr" ("Berechnet um 19:58 Uhr!").

## 0.0.45.167

* **Neu: Update-Hinweis auf dem Dashboard.** Steht eine neuere Version des Add-ons bereit und ist Auto-Update ausgeschaltet, erscheint oben auf dem Dashboard ein Hinweis mit Link zur Add-on-Seite in Home Assistant ("Jetzt aktualisieren"); er lässt sich pro Version wegklicken. Bei aktivem Auto-Update erscheint er nie (auch nicht, wenn die Abfrage nichts Eindeutiges liefert). Gilt auch im Demo-Modus. Die Angaben kommen vom Supervisor (`/addons/self/info`) und werden stündlich aktualisiert.

## 0.0.45.166

* **Heizungs-Test: Fehlermeldungen bleiben stehen.** Die Fehlermeldung nach dem Klick auf "Test: +1 °C" verschwand nach wenigen Sekunden wieder (der Status wurde neu geladen und hat sie überschrieben). Sie bleibt jetzt stehen, bis die Seite verlassen/neu geladen oder ein neuer Test gestartet wird.

## 0.0.45.165

* **Fix: Die Meldung "Es fehlen aktuell die grundlegenden Stromfluss-Werte (PV, Haushalt, Netz)" blieb stehen, obwohl die Sensoren längst wieder lesbar waren.** Sie wurde nur beim stündlichen Sync (:55) neu bewertet. Jetzt wird sie sofort nach dem Speichern der Konfiguration und danach alle 5 Minuten (nur solange sie aktiv ist) neu geprüft und verschwindet von selbst, sobald ein Sensor wieder Werte liefert.

## 0.0.45.164

* **Heizungs-Test und Aktionen zeigen jetzt die echte Fehlerursache statt "nicht innerhalb von 300s bestätigt" bzw. "500 Server got itself in trouble".** Schlägt schon der Aufruf des Heizungs-Skripts fehl (z.B. weil die Herstellercloud das Gateway der Wärmepumpe als offline meldet: `GATEWAY_OFFLINE`), liest das Add-on die Ursache aus dem Home-Assistant-Log und zeigt sie an ("Die Wärmepumpe konnte nicht angesteuert werden: … Es wurde nichts geändert."). In diesem Fall wartet der Test nicht mehr 5 Minuten und versucht auch kein Zurücksetzen - es wurde ja nichts gesendet. Dieselbe Ursache erscheint im Log der Aktionskarte.

## 0.0.45.163

* **"Heizung aktiviert?" und "Wärmepumpe an/aus" bieten jetzt auch Heizungs-Entitäten mit Betriebsmodi an** (z.B. `climate.vicare_heating` mit "auto"/"heat"/"off", auch `select`/`water_heater`). Bisher zeigte die Auswahl nur Entitäten, die gerade genau "on" oder "off" melden - eine Heizung im Modus "auto" fehlte. Jeder Zustand außer "off" zählt als "an"; an shyft-power gehen für diese beiden Sensoren nur "on"/"off" (Betriebsmodus → "on").

## 0.0.45.162

* **Hilfe-Assistent bekommt einen Auszug aus dem Add-on-Log.** Bei jeder Frage holt das Add-on die letzten 2000 Logzeilen (Supervisor-API `/addons/self/logs`) und reicht nur die Fehler- und Warnzeilen an die KI weiter (Stichwörter wie „Fehler“, „failed“, „Exception“, „Invalid“, „not found“, Traceback-Blöcke, HTTP-5xx). Gleiche Zeilen werden zusammengefasst („(x50)“), es bleiben höchstens 40 Einträge bzw. 8000 Zeichen, die neuesten zuerst. Zugangsdaten (Supervisor-Token, Zugangsschlüssel samt Teilen, „Bearer …“, „token=…“/„password: …“) werden vorher geschwärzt. Ist das Log nicht abrufbar, erfährt die KI das und die Anfrage läuft trotzdem. Der Hinweis im Assistenten nennt die Weitergabe jetzt ausdrücklich: „Sensorzustände sowie einen Auszug aus dem Add-on-Log (nur Fehler- und Warnzeilen, ohne Zugangsdaten)“.
* **Texte zu „Netz: Aktuelle Leistung“ korrigiert.** Die beiden Tooltips (Strom-Kachel und Wechselrichter) und die Wissensbasis der KI sagten noch „Shyft wählt jeweils den aktuellsten Wert aus“. Seit 0.0.45.146 gilt: Unter den Sensoren, die gerade aktuell melden (höchstens eine Minute hinter dem aktuellsten), gewinnt der mit dem größten Betrag; ein träger Sensor zählt nicht mit. Der Tooltip erklärt zusätzlich, dass ein Sensor mit „Einspeise“ im Namen automatisch als Einspeisung (negatives Vorzeichen) gewertet wird.

## 0.0.45.161

* **Tarif-Zeitfenster: "bis" muss nach "von" liegen.** Die Auswahl der Endzeit beginnt eine Stunde nach dem gewählten Start (Start 6 Uhr → bis ab 7 Uhr) und passt sich an, wenn der Start geändert wird; eine noch gültige Endzeit bleibt erhalten. Fenster über Mitternacht (z.B. 22 - 6 Uhr) lassen sich damit nicht mehr in einem Schritt eingeben - stattdessen zwei Fenster (bis 24 Uhr und ab 0 Uhr des Folgetags).

## 0.0.45.160

* **Wichtiger Fix: Sensor-Zuordnungen wurden beim Speichern zerstört (seit 0.0.45.141).** Das neue Anzeigeformat "Anzeigename (entity_id, Wert Einheit)" wurde beim Speichern an der ersten Leerstelle abgeschnitten - aus "E3 Vitocal 16 ... (sensor.xyz, 45 °C)" wurde das Mapping "E3", aus "PV Leistung ..." wurde "PV". Home Assistant kennt solche Entitäten nicht, dadurch erschienen Sensor-Fehlermeldungen ("liefert keinen Wert") und "aktueller Wert nicht lesbar". Jetzt wird die entity_id aus der Klammer gelesen (Frontend UND Backend, ältere Formate funktionieren weiter). Zusätzlich behält das Backend ein bestehendes gültiges Mapping, wenn ein Wert ohne gültige entity_id (kein "domain.objekt") ankommt. **Bereits beschädigte Zuordnungen (Werte wie "E3", "PV", "Batterie") lassen sich nicht automatisch wiederherstellen - bitte in der Konfiguration die betroffenen Sensoren neu auswählen.**

## 0.0.45.159

* **Tarif-Zeitfenster (Hoch-/Niedertarif und §14a Modul 3): Fenster dürfen sich nicht mehr überschneiden.** Beim Hinzufügen wird geprüft, ob das neue Fenster am selben Wochentag mindestens eine Stunde mit einem bestehenden teilt (auch bei Fenstern über Mitternacht, z.B. 22 - 6 Uhr); dann wird es nicht übernommen und eine Meldung nennt das kollidierende Fenster. Direkt aneinander anschließende Fenster (z.B. 0 - 5 und 5 - 9 Uhr) sind erlaubt. Bereits gespeicherte, sich überlappende Fenster bleiben unverändert.

## 0.0.45.158

* **§14a Modul 3: Zeitfenster gibt es jetzt für Hoch- UND Niedertarif.** Beim Hinzufügen eines Zeitfensters wählst du zusätzlich per Dropdown "gilt der Niedertarif / Hochtarif"; in der Liste steht das Kürzel (HT/NT) hinter jedem Fenster. In den gewählten Quartalen gilt in den Hochtarif-Fenstern das Hochtarif-Netzentgelt, in den Niedertarif-Fenstern das Niedertarif-Netzentgelt und **zu allen übrigen Zeiten der Standardtarif** (vorher: Niedertarif) - ebenso außerhalb der gewählten Quartale. Überlappen sich zwei Fenster, gilt der Hochtarif. Bereits gespeicherte Fenster ohne Tarifangabe gelten weiter als Hochtarif; wer bisher "alle übrigen Zeiten = Niedertarif" gerechnet hat, legt dafür jetzt Niedertarif-Fenster an oder trägt den Niedertarif-Wert auch als Standardtarif ein. Die Felder sind jetzt in der Reihenfolge Niedertarif, Hochtarif, Zeitfenster, Standardtarif angeordnet.

## 0.0.45.157

* **Strom-Kachel: Netz-Sensorfeld heißt jetzt ebenfalls "Netz: Aktuelle Leistung"** (vorher "Aktueller Strom - Netz"), passend zu den vier Wechselrichter-Sensoren.

## 0.0.45.156

* **Wechselrichter-Sensoren umbenannt:** "Aktueller Strom - PV/Haushalt/Netz/Batterie" heißen jetzt "PV: Aktuelle Leistung", "Haushalt: Aktuelle Leistung", "Netz: Aktuelle Leistung" und "Batterie: Aktuelle Leistung" (Konfiguration, Tooltips und Problemmeldungen). Das Feld "Aktueller Strom - Netz" in der Strom-Kachel behält seinen Namen.

## 0.0.45.155

* **Fix: Dashboard/Aktionen hingen stundenlang an einem alten Optimierungslauf, obwohl in Bubble längst neuere existierten.** Zwei Ursachen: (1) Der stündliche Dashboard-Sync fragte mit `since` = Erstellzeit des bereits gecachten Laufs (`creation_date >= since`) - liefert Bubble bei mehreren Treffern den ältesten, kam dabei immer wieder der gecachte Lauf selbst zurück. Jetzt wird strikt nach neueren Läufen gefragt (+1 ms) und so lange nachgeholt, bis der neueste erreicht ist (egal ob Bubble den ältesten oder neuesten Treffer liefert). (2) Der Optimierer braucht mit ca. 10 Minuten so lange wie das Warte-Fenster nach dem Absenden (:55 + 10 Min), der Lauf wurde knapp verpasst und erst zum nächsten vollen Stundenwechsel abgeholt. Zusätzliche Nachhol-Abfragen laufen jetzt um :05, :10, :15, :20 und :30 sowie einmalig kurz nach dem Add-on-Start.

## 0.0.45.154

* **Fix: Energiefluss-Widget - die grauen Leitungen Wolke-Haus und Haus-Batterie verschwanden**, sobald PV- bzw. Batterie-Leistung gerade nicht lesbar war (Anzeige "–"). Die graue Leitung bleibt jetzt immer stehen, sobald das Gerät konfiguriert ist - nur ohne wandernde Punkte, solange kein Messwert vorliegt.

## 0.0.45.153

* **Analyse-Tab: "Verbrauch Ist" zeigt jetzt den Haushaltsverbrauch** (Sensor "Aktueller Strom - Haushalt") statt des Netto-Netzbezugs - damit ist er mit "Verbrauch geplant" und "Verbrauch Basisfall" vergleichbar. Die Kosten und Ersparnisse werden weiterhin aus Netzbezug und Einspeisung berechnet. Bereits archivierte Stunden der letzten ca. 9 Tage werden im Hintergrund automatisch neu berechnet (je Lauf bis zu 72 Stunden, neueste zuerst); ältere Stunden behalten ihren bisherigen Wert.
* **Analyse-Tab: Stundenbezeichnung korrigiert** - statt "1909., 21 Uhr Uhr" steht dort jetzt "19.09., 21 Uhr".

## 0.0.45.152

* **Charts: Achsenbeschriftungen deutlich größer** (Desktop 9 → 13 px, Handy 12 → 16 px), betrifft alle Dashboard-Charts; die letzte Zeitbeschriftung ist rechtsbündig, damit sie am Rand nicht abgeschnitten wird.
* **Raumtemperatur-Chart: Innenraum-Kurve flacher.** Die rechte Skala lässt jetzt 0,2 °C Platz unter und über den Innenraum-Werten (statt 10 % der Spanne), sodass kleine Schwankungen nicht mehr die ganze Diagrammhöhe ausfüllen.
* **Hilfe-Assistent: Klick außerhalb schließt das Popup.**

## 0.0.45.151

* **Hilfe-Assistent: Button "Google Gemini einrichten".** Ist in Home Assistant noch keine KI eingerichtet, erscheint unter dem Eingabefeld ein Button, der Home Assistants eigenen "Integration hinzufügen"-Dialog für Google Gemini öffnet (dort wird auch der API-Schlüssel eingegeben), samt Link zu Google AI Studio für den Schlüssel. Beim Zurückkehren zum Add-on wird automatisch neu geprüft, ob die KI jetzt vorhanden ist.

## 0.0.45.150

* **Fix: Gerätekacheln (z.B. Wärmepumpe) blieben aufgeklappt und mit "!" markiert, obwohl kein Pflichtfeld fehlte.** Die Vollständigkeitsprüfung der Kachel wertete auch die optionalen Felder (z.B. Wärmepumpen-Leistung, Vorlauftemperatur, "Heizung aktiviert?") als Pflicht, die Warnmeldung dagegen nicht. Beide Prüfungen behandeln optionale Felder jetzt gleich.

## 0.0.45.149

* **Hilfe-Assistent jetzt für alle Nutzer sichtbar** - nicht mehr nur mit einem `test_`-Zugangsschlüssel.

## 0.0.45.148

* **Diagnose-Log: Optimierer-Plan teurer als Base Case.** Strukturell sollte der Plan des Optimierers nie teurer sein als der Base Case - sonst wäre die Ersparnis jeder Aktion (Verbrauchsanteil × (Base − Opt)) negativ, wie bei einer beobachteten „Heizung Soll-Temperatur“-Aktion (0,08 € / −0,07 € / 0,15 €). Liegen die Optimierer-Gesamtkosten mehr als 0,5 Cent über denen des Base Case, protokolliert das Addon pro Optimierungslauf beide Gesamtsummen, den Gesamtverbrauch, die Kosten je Stunde beider Seiten (zeigt, ob die Differenz aus der Endwert-Stunde oder dem gesamten Verlauf stammt), die Summe ohne letzte Stunde, die Startzustände sowie die Endzustands-Aufschlüsselung von Base Case und Optimierer. Reine Diagnose - Berechnung und Anzeige bleiben unverändert.

## 0.0.45.147

* **Hilfe-Assistent (Testumgebung): kompakteres Popup und schlichteres Icon.** Das Chat-Icon zeigt nur noch die Sprechblase (ohne Fragezeichen); solange noch keine Frage gestellt wurde, ist nur das Eingabefeld sichtbar (kleineres Popup). Die KI verweist in ihren Antworten nicht mehr auf den GitHub-Code.

## 0.0.45.146

* **Netzwert bei mehreren Sensoren: betragsmäßig größter Wert statt „zuletzt aktualisiert“.** Bei getrennten Bezug-/Einspeise-Sensoren (z. B. Tibber Pulse) melden beide laufend, sodass der zuletzt aktualisierte Wert zufällig mal der Bezugs-, mal der Einspeise-Sensor war. Jetzt zählen nur Sensoren, die höchstens 60 s hinter dem aktuellsten liegen (ein träger Wechselrichter-Sensor fällt daneben raus), und daraus gewinnt der Sensor mit dem größten Betrag - es kann nur bezogen ODER eingespeist werden, der andere Sensor zeigt statt 0 mitunter einen kleinen Rauschwert. Gilt für Energiefluss-Bild und Live-Trigger gleichermaßen.

## 0.0.45.145

* **Energiefluss-Bild: Der Netzwert kommt jetzt auch aus den Sensoren der „Strom"-Kachel, nicht nur vom Wechselrichter.** Bisher las das Bild ausschließlich den Wechselrichter-Sensor; meldete der nur alle paar Minuten oder Stunden, blieb dort ein veralteter Wert samt „(20:00)"-Zeitstempel stehen, obwohl ein sekundenaktueller Stromsensor (z. B. Tibber Pulse) vorlag. Jetzt wird wie im übrigen Addon der zuletzt aktualisierte Wert aller konfigurierten Netz-Sensoren verwendet - samt dessen Zeitstempel.
* **Börsenpreise: Awattar wird jetzt mit explizitem Zeitfenster abgefragt.** Ohne Angabe liefert die Awattar-API nur die nächsten 24 Stunden ab der aktuellen Stunde - obwohl ab dem Nachmittag der komplette Folgetag (bis 24 Uhr) veröffentlicht ist. Dadurch griff das Addon für die letzten Stunden des Folgetags unnötig auf die Preisprognose statt auf die echten Day-Ahead-Preise zurück. Abgefragt werden jetzt 24 h zurück bis 72 h voraus (Awattar liefert nur, was bereits veröffentlicht ist).

## 0.0.45.144

* **Neu (nur Testumgebung, Zugangsschlüssel mit `test_`): Hilfe-Assistent.** Auf allen Seiten erscheint unten rechts ein Chat-Icon; ein Klick öffnet ein Eingabefeld ("Frage die KI um Hilfe"), die Antwort kommt über die in Home Assistant eingerichtete KI (`ai_task.generate_data`, z.B. Google Gemini). Ist keine KI eingerichtet, erklärt das Feld, wie man die Integration einbindet. Der KI werden Wissensbasis, Feldbeschreibungen der Oberfläche, die aktuelle Konfiguration (ohne Zugangsdaten), aktive Probleme, die Werte der zugeordneten Sensoren und eine Auswahl weiterer Entitäten mitgegeben; unter dem Eingabefeld steht der Datenschutz-Hinweis sowie die Kontaktadresse für Fragen an das Shyft-Team.

## 0.0.45.143

* **Base Case erfüllt jetzt die Endbedingungen des Optimierers, statt Endzustände nachträglich zu bewerten** (Nutzer-Vorschlag). Batterie: am Horizont-Ende mindestens `max(0,9 × Start-SOC, Mindest-SOC)` (run_SHEMS.jl:182) - der Fehlbetrag wird in den letzten Stunden aus dem Netz nachgeladen, darunter wird nicht mehr entladen. Warmwasser: Tank muss am Ende wieder `T_hw_0` erreichen (run_SHEMS.jl:223) - die Wärmepumpe heizt in den letzten Stunden nach (bisher kühlte der Tank im Base Case über den ganzen Horizont ohne Nachheizen aus und wurde erst über eine Kostenkorrektur am Ende bewertet). Auto: Ladestand zu Beginn der letzten Stunde ≥ `ev_soc_norm` (run_SHEMS.jl:236), rückwärts bis in die letzten Ladestunden durchgereicht. Die pauschale Endwert-Korrektur für Batterie und EV (Endzustand vs. Startzustand) entfällt; übrig bleiben nur Fehlbeträge, falls eine Endbedingung physikalisch nicht mehr erreichbar war, sowie der (rundungsgroße) Raumtemperatur-Term.
* Diagnose: `opt_end_value` in `/dashboard/chart-data` zeigt jetzt Endzustände samt Zielwerten des Optimierers (statt nachgerechneter Bewertungs-Terme), passend zu `base_end_value`.

## 0.0.45.142

* **Base Case: SOC_EV hält jetzt die Optimierer-Nebenbedingungen ein.** Die Mindest-SOC-Rückwärtsrechnung für kommende Fahrten ignorierte den variablen Ladeverlust (`ev.loss`) und wandte auf den Fahrt-Bedarf die 0,2-kWh-Hysterese an - dadurch konnte der Ladestand vor einer Fahrt knapp unter 0 landen (live: -0,00007). Fahrt-Deckung ist jetzt Pflicht (keine Hysterese, inkl. Verlust), die Hysterese gilt nur noch für das Halten von `ev_soc_norm`; Ladeleistung ≤ `ev_charge_rate`, SOC ≤ Akkukapazität wie bisher.
* **Base-Case-Traces (`T_i`, `T_HW`, `SOC_B`, `SOC_EV`) beziehen sich jetzt wie die Optimierer-Spalten auf den Zustand zu BEGINN jeder Stunde** (Stunde 0 = Startzustand) statt auf den Zustand danach - vorher waren beide Seiten im Vergleich um eine Stunde verschoben.
* **Neu (Diagnose): Aufschlüsselung der Endwert-Korrektur.** `/dashboard/chart-data` liefert `base_end_value` (Base Case: Terme Batterie/EV/Raumtemperatur/Warmwasser samt Start-/Endzuständen und Preisen) und `opt_end_value` (dieselben Terme für den Endzustand des Optimierers, aus den Bilanzgleichungen nachgerechnet). Hintergrund: Der Base Case schlägt die Restwert-Korrektur komplett auf seine letzte Stunde auf, `profits_net_opt` enthält dagegen nur den Warmwasser-Anteil - beide Seiten sind damit bisher nicht mit demselben Massstab bewertet. Ändert noch keine Kosten- oder Ersparnis-Zahl.

## 0.0.45.141

* **Sensor-Anzeige in der Konfiguration einheitlich als "Anzeigename (entity_id, Wert Einheit)"** (z.B. "Einspeisung (sensor.power_clayallee_241, 1.1 kW)") - in allen Sensor-Dropdowns, den Eingabefeldern und den Chips der Netzsensor-Auswahl. Sensoren ohne eigenen Anzeigenamen erscheinen weiter als "entity_id (Wert Einheit)". Die Suche findet nach wie vor über Anzeigename und entity_id.

## 0.0.45.140

* **Strom-Kachel: "Aktueller Strom - Netz" nutzt jetzt dieselbe Mehrfachauswahl wie die Geräteauswahl (z.B. Wechselrichter)** - gewählte Sensoren erscheinen als Chips mit "×", darunter eine durchsuchbare Checkbox-Liste, statt "+ Sensor hinzufügen"-Button mit einzelnen Eingabezeilen.
* **Sensor-Suche findet jetzt auch über den Anzeigenamen aus Home Assistant** (z.B. "Einspeisung" findet `sensor.power_clayallee_241`) - in allen Sensor-/Entitäts-Dropdowns; der Anzeigename wird zusätzlich hinter dem Eintrag angezeigt.

## 0.0.45.139

* **Umbenannt: Aktion "Ersparnis Haushaltsstrom" heißt jetzt "Ersparnis Haushaltsstrom / Batterie"** (Gerätesteuerung, Historie und Tages-Detailansicht im Analyse-Tab). Bereits archivierte Tageswerte erscheinen ebenfalls unter dem neuen Namen.

## 0.0.45.138

* **Fix: Test "Heizung Soll-Temperatur" schlug fehl, obwohl die Wärmepumpe den Wert übernahm.** Cloud-Wärmepumpen (z.B. Viessmann) melden einen geschriebenen Wert erst nach ca. 90 s (Erhöhen) bzw. bis ca. 200 s (Zurücksetzen) an Home Assistant zurück - die Test-Fristen (90 s / 60 s) waren dafür zu knapp. Beide Fristen liegen jetzt bei 5 Minuten, der Hinweistext im Test-Button wurde entsprechend angepasst.

## 0.0.45.137

* **Fix: Zielwerte für direkt gesteuerte "number"-Aktoren (Heizung Soll-Temperatur, PV-Einspeiselimit, Verbrauchslimit §14a) werden jetzt auf den vom Gerät selbst gemeldeten Wertebereich begrenzt** - bisher konnte ein vom Optimierer berechneter Zielwert außerhalb des vom Regler (z.B. Viessmann Vitocal) erlaubten Bereichs liegen und wurde dann bei jedem Versuch mit einem HTTP-500-Fehler abgelehnt, ohne dass die Integration selbst fehlerhaft war. Meldet das Gerät kein Minimum/Maximum, bleibt es beim bisherigen Verhalten (Fehlermeldung im Log). Musste tatsächlich geklemmt werden, wird das als normaler (nicht rot markierter) Log-Eintrag an der Aktion vermerkt, mit dem Hinweis, die Min-/Max-Grenzen in der Konfiguration zu prüfen.

## 0.0.45.136

* **Fix: fehlende Umlaute in einigen Nutzer-sichtbaren Fehler- und Hinweistexten** (z.B. "Sensor fuer" statt "Sensor für", "unvollstaendig" statt "unvollständig") - betraf Problemmeldungen (Dashboard/Konfigurationsseite) und Fehlermeldungen auf Aktionskarten für Sensor-Ausfälle, Innenraumtemperatur-Staleness, Batterie- und Warmwasser-Steuerungsfehler.

## 0.0.45.135

* **Neu: "Strom"-Kachel bekommt ein optionales Feld "Aktueller Strom - Netz" mit Mehrfachauswahl.** Damit lässt sich zusätzlich zum (weiterhin unterstützten) Wechselrichter-Sensor ein oder mehrere Netzleistungs-Sensoren hinterlegen - z.B. für einen Tibber Pulse, der Netzbezug und Einspeisung als zwei getrennte, jeweils positive Sensoren liefert statt eines einzigen vorzeichenbehafteten. Ein Sensorname, der "einspeise" enthält, wird automatisch als Einspeiseleistung erkannt und sein Vorzeichen gedreht. Von allen konfigurierten Quellen (Wechselrichter + "Strom"-Kachel) wird jeweils der zuletzt aktualisierte Wert verwendet - u.a. für die PV-Überschusssteuerung und deren Live-Reaktion auf Sensor-Änderungen. Betrifft (noch) nur Live-Lesungen, nicht die kWh-Historie im Energie-Archiv (dafür bräuchte es einen echten Mehrfach-Historien-Merge - ggf. später).

## 0.0.45.134

* **Diagnose-Log für unerwartet negative PV-Überschussladen-Bewertung**: `_pv_surplus_session_value` protokolliert jetzt energy_kwh, die verwendete Stunde, p_buy/p_sell und die rohe Leistungshistorie, sobald costsbase oder costsopt negativ herauskommt (strukturell sollte das nie passieren) - damit sich ein solcher Fall beim nächsten Auftreten nachvollziehen lässt, statt wie bisher spurlos zu bleiben, sobald der Dashboard-Cache überschrieben ist.

## 0.0.45.133

* **"Ersparnis Haushaltsstrom" wird jetzt archiviert** - bisher wurde diese Karte bei jedem Laden frisch nur für den heutigen Tag berechnet und war danach unwiederbringlich weg (Nutzer-Meldung: für vergangene Tage nicht mehr sichtbar). Der jeweils letzte Tageswert wird jetzt fortlaufend festgehalten und erscheint dauerhaft sowohl in der Gerätesteuerung-Historie als auch in der Tages-Detailansicht des Analyse-Tabs.
* **Analyse-Tab: Einträge jetzt absteigend sortiert** (neuestes zuerst) statt aufsteigend.

## 0.0.45.132

* **Fix: Log-Zeitstempel, Hoch-/Niedertarif-Fenster (dynamischer Tarif), §14a-Zeitfenster und diverse Tagesgrenzen (Verbrauchs-/Anwesenheitsprognose, Haushaltsstrom-Ersparnis) verließen sich bisher auf die Systemzeitzone des Addon-Containers** (`datetime.now()`/`.astimezone()` ohne Argument) - die ist bei Home-Assistant-Add-ons nicht garantiert korrekt gesetzt und war hier auf UTC statt der echten lokalen Zeitzone. Sichtbar wurde das z.B. an einem Log-Eintrag, der scheinbar VOR dem eigentlichen Aktionsstart lag (tatsächlich exakt um den UTC/Sommerzeit-Versatz von 2 Stunden verschoben). Alle betroffenen Stellen fragen jetzt einmalig (gecacht) die von Home Assistant selbst konfigurierte Zeitzone ab (`GET /api/config`) statt sich auf die Container-Systemzeit zu verlassen.
* **PV-Überschussladen (Fallback): Referenzpreis fürs Laden vereinfacht** - statt (wenn vorhanden) den Preis der letzten regulären Optimierer-Ladeaktion heranzuziehen, wird jetzt immer einheitlich `p_buy` der Start-Stunde aus der input.csv verwendet (voller Bezugspreis inkl. Netzentgelte/Abgaben), unabhängig davon, ob/wann zuletzt eine reguläre Ladeaktion lief.

## 0.0.45.131

* **Fix: widersprüchliche Kosten-Anzeige bei "Batterie-Entladen/-Laden verschieben"** (z.B. "0,00 € / Ersparnis 0,02 € / 0,00 €") - die stündliche Verlängerungslogik summierte bisher immer alle Geld-Felder (auch costsbase/costsopt), obwohl diese Aktionstypen bewusst gar kein Kosten-Paar führen (ihre Ersparnis ist die unabhängige "Batterieschonung"-Kennzahl). costsbase/costsopt werden jetzt nur noch summiert, wenn sie tatsächlich gesetzt waren - für diese Aktionstypen erscheint jetzt nur noch die Ersparnis-Pille, ohne widersprüchliches Kosten-Paar.
* **Aktionskarten: Kosten-Zeile mit Ersparnis unter 1 Cent wird jetzt komplett ausgeblendet**, statt eine irreführende "0,00 €"-Ersparnis anzuzeigen.
* **Hinweis zur Kosten-Zeile jetzt ohne eigenes "?"-Icon** - die ganze Zeile (Kosten ohne Optimierung / Ersparnis / Kosten mit Shyft) ist jetzt selbst per Hover bzw. Antippen der Auslöser für die Erklärung.

## 0.0.45.130

* **Base Case berücksichtigt jetzt "Sonstiger Verbraucher" (OD).** Bisher war dieser Aktionstyp im Base Case gar nicht modelliert. Er läuft jetzt mit derselben Schwellenpreis-Logik wie der Optimierer (`otherDevice_P` an, sobald `p_buy` unter dem in `OD_running_hours` hinterlegten Schwellenpreis liegt, Cent/kWh) - eine echte Mindestlaufzeit-Garantie gibt es weder hier noch im Optimierer (der einzige Julia-Codepfad dafür ist deaktiviert). Weil beide Modelle dieselbe Ein/Aus-Entscheidung treffen, ergibt sich für dieses Gerät selbst strukturell keine Ersparnis - sein Verbrauch steht aber jetzt auch im Base Case, genau wie beim Optimierer, den anderen Verbrauchern nicht mehr aus PV/Batterie zur Verfügung (statt wie zuvor komplett zu fehlen).
* Base Case liefert außerdem `ODLoadBaseList` (Leistung des Sonstigen Verbrauchers je Stunde) als zusätzlichen Debug-Trace, analog zu `T_iBaseList`/`T_HWBaseList`/`SOC_BBaseList`/`SOC_EVBaseList` (0.0.45.127).

## 0.0.45.129

* **Gerätesteuerung: Aktions-Karten überarbeitet** - gleicher Abstand links und rechts vom Geräte-Icon (Zeitspalte hatte vorher unsichtbaren Leerraum, der das Icon zu weit nach rechts schob; der Gerätename hat dadurch jetzt mehr Platz). Ersparnis-Pill zeigt jetzt einen Pfeil schräg nach unten statt nach oben (passt intuitiv zu sinkenden Kosten). Kosten ohne Optimierung, Ersparnis-Pill und Kosten mit Optimierung stehen jetzt in einer Zeile ohne eigene Textbeschriftung ("0,14 €" statt "Ohne Optimierung: 0,14 €"); ein Hinweis-Symbol daneben erklärt beim Überfahren oder Antippen die Bedeutung der drei Werte.

## 0.0.45.128

* **Raumtemperatur-Chart: zweite Kurve heißt jetzt "Innenraum"** (statt "Innenräume / Gebäude", war zu lang für die Legende).
* **Tooltip beim Überfahren mit der Maus ist jetzt dreizeilig**: Zeitpunkt, "Heizung-Soll: X °C", "Innenraum: Y °C" - statt einer einzelnen, mit "·" zusammengequetschten Zeile.

## 0.0.45.127

* **Base Case liefert jetzt auch Temperatur-/Ladestand-Traces je Stunde** (`T_iBaseList`, `T_HWBaseList`, `SOC_BBaseList`, `SOC_EVBaseList` in `base_case.compute_base_case`, durchgereicht über den Dashboard-Cache als `base_t_i`/`base_t_hw`/`base_soc_b`/`base_soc_ev` in `/dashboard/chart-data`) - reine Debug-/Vergleichswerte, ändern nichts an den bisherigen Kostenzahlen, machen aber den direkten Vergleich mit den gleichnamigen Optimierer-Output-Spalten `T_i`/`T_HW`/`SOC_B`/`SOC_EV` möglich.

## 0.0.45.126

* **Raumtemperatur-Chart: Beschriftungen angepasst** - Titel heißt jetzt schlicht "Raumtemperatur (°C)" (statt "Raumtemperatur (Ziel, °C)"), die Legende darunter zeigt "Heizung-Soll" (statt "Ziel") und "Innenräume / Gebäude" (statt "Ist (Modell)").

## 0.0.45.125

* **Kritischer Fix: eine beschädigte config.json legte reihenweise Dashboard-/Config-Endpunkte mit 500-Fehlern lahm** (u.a. Anwesenheits-/Verbrauchsprognose unter "Ladestand Auto", Energiefluss-Widget, PV-Prognose-vs-Ist, Konfigurations-Warnungen, die Konfigurationsseite selbst) - Ursache war ein nicht-atomares Schreiben der Konfigurationsdatei: ein überlappender oder durch einen Addon-Neustart (auto_update) unterbrochener Schreibzugriff konnte Restbytes einer vorherigen, längeren Version stehen lassen ("Extra data"-JSON-Fehler). Die Datei wird jetzt atomar geschrieben (temporäre Datei + Umbenennen), und eine bereits beschädigte Datei wird beim nächsten Lesen automatisch repariert (führendes gültiges JSON-Objekt wird übernommen, Rest verworfen), statt weiterhin jeden betroffenen Endpunkt lahmzulegen.

## 0.0.45.124

* **Dashboard: "Diagrammdaten konnten nicht geladen werden" erscheint jetzt erst nach 3 aufeinanderfolgenden fehlgeschlagenen Ladeversuchen**, nicht mehr schon beim ersten. Ein einzelner kurzer Ladefehler (z.B. ein verpasster 30-Sekunden-Refresh-Tick) ist nicht ungewöhnlich und soll nicht sofort alarmieren; der Zähler wird bei jedem erfolgreichen Laden zurückgesetzt.

## 0.0.45.123

* **Raumtemperatur-Chart zeigt jetzt zusätzlich die vom Optimierer simulierte tatsächliche Innentemperatur (T_i aus der output.csv)** als zweite, graue, durchgezogene Linie mit eigener rechter Skala neben der bisherigen Soll-Temperatur-Kurve. Der Tooltip beim Überfahren mit der Maus zeigt beide Werte gemeinsam an.

## 0.0.45.122

* **Fix: "Diagrammdaten konnten nicht geladen werden" blieb auf dem Dashboard stehen, obwohl die Daten beim nächsten Aktualisierungslauf schon wieder da waren** (z.B. nach einem kurzen Ladefehler während eines Addon-Neustarts durch `auto_update`). Der Erfolgspfad baut die Widgets nur einzeln auf, ohne die zuvor eingeblendete Fehlermeldung zu kennen - sie wird jetzt beim nächsten erfolgreichen Laden explizit entfernt.

## 0.0.45.121

* **Einsatzplan: "Berechnet um XX:XX Uhr" wird jetzt farblich markiert, je älter der zugrundeliegende Optimierungslauf ist** - orange ab 1:10 Std., rot mit zusätzlichem Ausrufezeichen ab 2:10 Std. Alter, damit ein eingefrorener Plan (z.B. nach einem fehlgeschlagenen stündlichen Dashboard-Sync) sofort auffällt statt nur an falsch wirkenden Chart-Werten erkennbar zu sein.
* **Dashboard: etwas mehr Abstand zwischen dem "Ladestand Auto"-Chart und der Überschrift darunter.**
* **"Anwesenheitsprognose" und "Verbrauchsprognose" heißen jetzt einheitlich "Prognose im Detail"** (Ladestand Auto). Der Hinweistext (?) weist zusätzlich darauf hin, dass Detailprognose und Diagramm zwischen zwei Optimierungsläufen leicht voneinander abweichen können.
* **Neu: einzelne Stunden in der "Prognose im Detail" können jetzt per Mülleimer-Icon gelöscht werden**, wenn die vorhergesagte Fahrt nicht stattfinden wird - die Stunde gilt danach als "abwesend" mit 0 kWh Verbrauch. Nach 10 Sekunden ohne weitere Löschung (falls mehrere Stunden nacheinander korrigiert werden) wird automatisch ein neuer Optimierungslauf angestoßen.
* **Fix: ein aufgeklapptes "Prognose im Detail" klappte sich beim automatischen 30-Sekunden-Refresh des Dashboards wieder von selbst zu.** Der Aufklapp-Zustand wird jetzt über den Refresh hinweg beibehalten.
* **Neu: springt der Wallbox-Status von "kann laden" auf "kann nicht laden" (Auto abgesteckt), wird jetzt ebenfalls sofort eine neue Optimierung angestoßen** - bisher löste nur der umgekehrte Übergang ("kann jetzt laden") sofort aus, der Fall "Auto abgesteckt" musste bis zu eine Stunde auf den nächsten stündlichen Sync warten.

## 0.0.45.120

* **Fix: Energiefluss-Widget zeigte animierten Stromfluss zu einem ausgeschalteten Gerät (z.B. Wärmepumpe), wenn ein anderes Gerät auf derselben gemeinsamen Zuleitung aktiv war (z.B. Auto lädt).** Wärmepumpe+Auto sowie Sonstiges+Haushaltsstrom teilen sich je eine Zuleitung vom Haus - die wurde bisher über ihre gesamte Länge mit der kombinierten Last beider Geräte animiert, auch auf dem Teilstück hinter dem näher liegenden Gerät, das eigentlich nur noch die Last des weiter entfernten Geräts führt. Die Zuleitung wird jetzt am Abzweigpunkt des näheren Geräts in zwei Segmente geteilt (Desktop- und Mobil-Layout), jedes mit nur der tatsächlich dort fließenden Last.

## 0.0.45.119

* **"Batterie-Entladen verschieben" startet jetzt nicht mehr blind bei (fast) vollem Speicher, solange noch PV-Überschuss anliegt** (Nutzer-Feedback: die Aktion hielt den Speicher dann fest, obwohl es bei ~100 % Ladestand nichts zu "verschieben" gibt - kleine Verbrauchsschwankungen konnten weder aus dem Speicher gedeckt noch unvorhergesehener PV-Überschuss dort zwischengespeichert werden). Der tatsächliche Start wird jetzt aufgeschoben, solange PV-Leistung > 0,2 kW UND Speicher-SOC > 98 % gemessen werden: die Aktion bleibt dafür als "geplant" mit korrektem Enddatum, aber leerem Startzeitpunkt sichtbar. Ein Live-Listener auf den Speicher-SOC-Sensor startet sie sofort, sobald der Ladestand wieder unter 98 % fällt (zusätzlich zum ohnehin laufenden 15-Minuten-Poll) - mit einem Log-Eintrag sowohl beim Aufschub als auch beim tatsächlichen Start.

## 0.0.45.118

* **Gerätesteuerung: "Jetzt"-Zeitpunkt jetzt korrekt platziert und optisch sichtbar abgetrennt.** Der Hinweis "Keine Aktionen in den nächsten X Stunden geplant." saß bisher teils immer noch zu weit oben, wenn ein Tag sowohl eine noch bevorstehende als auch bereits vergangene Aktionen enthielt (Nutzer-Screenshot) - die Platzierung wird jetzt pro Karte statt pro Tag entschieden. Zusätzlich trennt eine durchgehende Linie den aktuellen Zeitpunkt immer sichtbar von der Historie ab, auch während gerade eine Aktion läuft (dann ohne Hinweistext).
* **Öffnen des Tabs scrollt jetzt zu diesem "Jetzt"-Marker** statt zur zuletzt aktiven Aktion (die bei "gerade nichts aktiv" gar nicht existierte) - positioniert bei einem Drittel der Bildschirmhöhe von oben, sodass oben Platz für vergangene und darunter für aktuelle/zukünftige Aktionen bleibt.

## 0.0.45.117

* **Fix: Der Basisfall ("was ohne Shyft-Optimierung passiert wäre") startete jede stündliche Neuberechnung mit dem ECHTEN, vom Optimierer bereits günstig vorbereiteten Zustand** (vorgeheiztes Haus, voller Heimspeicher, warmes Wasser, Auto-Ladestand) - er "erbte" so faktisch den Erfolg der Optimierung, ohne je für eine eigene (schlechtere) Vorstunden-Entscheidung zu bezahlen. Sichtbar wurde das im neuen Analyse-Tab: die Basisfall-Kosten lagen über mehrere zusammenhängende Stunden exakt bei 0 €, obwohl unverändert Grundlast anfiel (der simulierte Speicher deckte sie im Basisfall aus einem Ladestand, der real nur dank der Optimierung so hoch war).
  * `base_case.compute_base_case()` führt jetzt optional seine eigene, unabhängige Zustands-Trajektorie über Stunden hinweg fort (Raumtemperatur, Warmwassertank-Temperatur, Auto- und Heimspeicher-Ladestand) statt sie bei jedem Lauf aus `input_csv` zu übernehmen - Nachfrage-/Wetter-/Preisreihen kommen weiterhin unverändert aus dem jeweils aktuellsten `input_csv`. Nur beim allerersten Lauf sowie nach einer Lücke (Neustart, übersprungener Sync) fällt der Startzustand auf `input_csv` zurück (`nextState`/`state_overrides`, persistiert in `/data/base_case_running_state.json`).
  * Das macht eine einzelne Stunde weniger direkt mit dem Optimierer vergleichbar, dafür wird der Vergleich über längere Zeiträume korrekt - wirkt sich auf alle Verbraucher des Basisfalls aus: den Dashboard-Vergleichs-Chart, die Ersparnis-pro-Aktion-Berechnung UND das Energie-Archiv (Analyse-Tab).

## 0.0.45.116

* **Ersparnis-Anzeige an den Aktionskarten vervollständigt.** "Batterie-Laden verschieben (PV-Überschuss)" bekommt jetzt ebenfalls die "Batterieschonung"-Kennzahl (bisher nur "Batterie-Entladen verschieben"). Wird eine Aktion in die nächste Stunde hinein verlängert, addieren sich jetzt auch deren `Energy (electr)`/`costsbase`/Ersparnis auf die laufende Aktion (bisher nur `costsopt`). Neu: eine tägliche Dummy-Aktion **"Ersparnis Haushaltsstrom"** (Blitz-Icon, Zeit "24:00"–"00:00", Info-Tooltip) zeigt den rechnerischen Ersparnis-Anteil der reinen Haushalts-Grundlast, die sonst keiner Aktion zugeordnet werden kann. Das eigenständige PV-Überschussladen (die addon-interne Rückfalllogik, unabhängig vom Optimierer) bekommt jetzt ebenfalls eine Ersparnis: geladene Energiemenge mal (Preis der letzten regulären "Auto laden"-Aktion minus PV-Einspeisevergütung, Fallback auf den Strompreis der Stunde). Jede Aktionskarte zeigt ihre Ersparnis jetzt als grünes/rotes Label mit Preis ohne/mit Optimierung darunter; der Demo-Modus zeigt dafür plausible Beispielwerte statt durchgehend "-".

## 0.0.45.115

* **Fix: Gerätesteuerung zeigte teils mehrere sich überlappende Aktionen desselben Typs gleichzeitig** (z.B. "Batterie-Entladen verschieben" als 9:59-13, 10:59-13 UND 11:59-13 Uhr nebeneinander, statt sich chronologisch anzuschließen). Die Anzeige garantiert jetzt, dass jede Stunde pro Aktionstyp höchstens einmal abgedeckt ist: eine aktive Aktion wird immer behalten, jede weitere Aktion desselben Namens, deren Zeitfenster eine bereits behaltene überschneidet, wird verworfen. Die genaue Ursache im Store ließ sich nicht abschließend nachvollziehen - das ist ein Sicherheitsnetz auf Anzeige-Ebene, kein Fix der zugrunde liegenden Berechnung.

## 0.0.45.113

* **Neu (nur auf einer Test-Instanz sichtbar): Analyse-Tab mit stündlichem Energie-Archiv.** Ein neues Modul `energy_archive.py` speichert ab sofort für jede abgeschlossene Stunde Verbrauch und Kosten geplant-optimal/Basisfall/tatsächlich sowie die daraus resultierende Ersparnis dauerhaft in einer SQLite-Datenbank (`/data/energy_archive.db`) - anders als die übrigen `/data/*.json`-Dateien, weil die künftig anwachsende Stundenhistorie damit nicht mehr sinnvoll skalieren würde.
  * **Geplant-optimal/Basisfall** kommen aus Zeile 0 des jeweils aktuellsten Optimierungslaufs (`output_csv`/`base_case.py`) - landen mehrere Läufe innerhalb derselben Stunde, wird zeitanteilig gemittelt, wie lange jeder Lauf tatsächlich "der aktuelle Plan" war.
  * **Tatsächlicher Verbrauch** kommt aus der Grid-Sensor-Historie (Treppenfunktions-Integration über die Stunde), **tatsächliche Kosten** aus Bezug/Einspeisung mal dem zuletzt bekannten Strompreis dieser Stunde (`p_buy`/`p_sell`).
  * Erfolgreich ausgeführte Aktionen (Aktionstyp, Ersparnis, Leistung, Datum von-bis) werden zusätzlich kompakt mitgeloggt, fürs Detail-Aufklapp eines Tages im neuen Tab.
  * Der Tab liegt zwischen "Gerätesteuerung" und "Konfiguration", ist aber nur sichtbar, wenn der hinterlegte `shyft_access_key` ein `test_`-Präfix trägt (`/account-status` liefert jetzt zusätzlich `isTestEnvironment`) - eine bewusst einfache, nicht-live Testmöglichkeit vor dem allgemeinen Rollout. Die Datenerfassung selbst läuft unabhängig davon für alle Nutzer, damit beim späteren Rollout bereits Historie vorhanden ist.

## 0.0.45.112

* **"Auto laden", "Warmwasser", "Heizung Soll-Temperatur" und "Verbraucher an" zeigen jetzt eine echte Ersparnis statt immer "-".** Bisher bekamen nur wenige Aktionstypen ein "Savings"-Feld befüllt; die vier oben genannten trugen dauerhaft `None`. Jetzt läuft für alle vier dieselbe Verbrauchsanteils-Formel (`_action_energy_savings`): Anteil der Aktion an `X_sum` über den gesamten Optimierungslauf, multipliziert mit den Gesamtkosten Basisfall bzw. Optimierer (`netProfitBase48HoursSum` bzw. der neu aufsummierten `profits_net_opt`-Spalte).
* **"Batterie-Entladen verschieben" und "Batterie-Laden verschieben (PV-Überschuss)" bekommen ebenfalls eine Ersparnis-Kennzahl**, aber bewusst außerhalb der Verbrauchsanteils-Formel (beide verbrauchen selbst nichts): eine neue "Batterieschonung"-Kennzahl auf Basis von Ladestand und Kapazität - je weiter der Ladestand von 100 % entfernt ist, desto höher der Wert der Schonung.

## 0.0.45.111

* **Log der Aktionen: nur noch Uhrzeit statt Datum + Uhrzeit** (die Karte trägt ihr Datum bereits in der Tagesüberschrift).
* **"(gestartet)" beim Start des PV-Überschussladens aus der Log-Zeile entfernt** (überflüssig).

## 0.0.45.110

* **Gerätesteuerung: "Keine Aktionen in den nächsten X Stunden geplant" chronologisch einsortiert statt immer ganz oben** - liegt eine Aktion weiter in der Zukunft, steht sie jetzt korrekt vor dem Hinweis statt dahinter.
* **X ist jetzt die tatsächliche Zeit bis zur nächsten geplanten Aktion** statt einer festen Zahl (bisher immer 3 Stunden) - gibt es gar keine weitere geplante Aktion, steht dort "Keine weiteren Aktionen geplant." ohne Stundenangabe.

## 0.0.45.109

* **Fix: Aktion "Warmwasser" konnte fehlschlagen ("Solltemperatur konnte nicht auf 45.87 °C gesetzt werden"), weil die Wärmepumpen-Solltemperatur-Entität nur ganze Grad annimmt, der vom Optimierer berechnete Zielwert aber eine Nachkommastelle hatte.** Sowohl das Setzen beim Start als auch das Zurücksetzen beim Beenden runden den Wert jetzt auf ganze Grad.

## 0.0.45.108

* **Test "Heizung Soll-Temperatur" (+1°C) setzt die Temperatur jetzt am Ende automatisch auf den ursprünglichen Wert zurück**, statt dauerhaft erhöht zu bleiben. Der Test wartet dafür serverseitig bis zu 90s auf eine Bestätigung durch den zugeordneten Sensor und stellt danach immer (auch ohne Bestätigung) den Ausgangswert wieder her.
* **Fix: Der bisherige Test (und die echte Aktion) meldete "erfolgreich", sobald der zugrunde liegende Home-Assistant-Skript-Aufruf akzeptiert wurde - unabhängig davon, ob die Wärmepumpe den Wert tatsächlich übernahm.** Bei einer Nutzer-Rückfrage stellte sich heraus, dass eine echte Aktion vom Addon als erfolgreich geloggt wurde, die Wärmepumpe (Viessmann/ViCare) den Zielwert aber real erst rund 18 Minuten später übernahm - ganz ohne Verifikation. Der Test prüft jetzt aktiv per Live-Status nach, statt dem fire-and-forget-Skriptaufruf blind zu vertrauen.

## 0.0.45.107

* **Gerätesteuerung: lückenlos aufeinanderfolgende, inhaltsgleiche Aktionen werden zu einer Karte zusammengefasst** (z. B. sieben Stunden "Heizung Soll-Temperatur, 19 °C" als eine Karte 00:00–07:00 statt sieben Einzelkarten). Rein optisch – der Store bleibt weiter stundenweise, jede Stunde wird unverändert einzeln neu berechnet/ersetzt. Zusammengefasst wird nur, wenn Action Name, Status, Execution Status, Subtitle und Target Value exakt übereinstimmen, keine der beteiligten Stunden ein Log/eine Fehlermeldung trägt und die Zeitfenster nahtlos aneinander anschließen; die Tagessumme der Ersparnis zählt weiterhin jede Stunde einzeln.

## 0.0.45.106

* **Geräteverhalten-Abweichungsmeldungen zeigen jetzt den konkret gemessenen Wert an**, statt nur "gemessen wird ein anderer Wert" bzw. gar keinen Ist-Wert zu nennen (betrifft Batterie-Lade-/Entladeleistungslimit, Batterie-Modus, "Sonstiger Verbraucher", Heizungs- und Warmwasser-Solltemperatur).

## 0.0.45.105

* **Fix: Der Problem-Hinweis oben auf dem Dashboard konnte veraltet bleiben, während die Statuskarte auf der Konfigurationsseite (die schon regelmäßig auffrischte) längst wieder leer war.** `renderDashboardProblemBanner()` wurde bisher nur einmal beim initialen Laden der Seite gerendert und danach nie wieder - ein zwischenzeitlich behobenes Problem verschwand dort deshalb erst nach einem manuellen Neuladen. Läuft jetzt wie die Konfigurationsseiten-Statuskarte alle 30s mit (und beim Zurückkehren zur Seite, z.B. nach Bildschirmsperre/Tab-Wechsel).

## 0.0.45.104

* **Strompreis-Chart: neue Farbe (Purpur) für Stunden über 80 Cent/kWh**, zusätzlich zum bisherigen "teuer"-Rot (>35 Cent) - hebt extrem teure Stunden nochmal deutlicher ab.

## 0.0.45.103

* **Test "Batterie netzladen" zeigt jetzt zusätzlich zum Ladeleistungslimit auch den Batterie-Steuerungsmodus an.** Der Modus schaltet beim Netzladen tatsächlich um und ist damit ein aussagekräftigeres Signal als das Limit allein, dessen Schreiben bei manchen Wechselrichter-Integrationen unzuverlässig sein kann.

## 0.0.45.102

* **Fix: Wechselte der Wallbox-Status von "Auto kann nicht laden" zu "Auto kann laden / lädt", wurde keine neue Optimierung angestoßen.** Der Live-Websocket-Handler für Wallbox-Statusänderungen (`_on_wallbox_state_live_update`) loggte den neuen Status zwar sofort fürs Anwesenheits-Log und wertete die PV-Überschuss-Regelung neu aus, schickte aber keine aktualisierten Inputdaten (insb. Auto-Status und neue Anwesenheitsprognose) an Bubble - das passierte bisher frühestens beim nächsten stündlichen Sync. Bei einem Wechsel von "kann nicht laden" (oder unbekannt) zu "kann laden" (siehe `classify_wallbox_connection_state`) wird jetzt sofort derselbe volle Sync wie beim "Optimierung anstoßen"-Button ausgelöst (`sync_site_data`).

## 0.0.45.101

* **"Alle Systeme laufen" wird nicht mehr angezeigt, wenn alles läuft** - die Karte bleibt dann einfach leer statt eines eigenen Hinweises dafür.
* **Fix: Die Karte zeigte "Alle Systeme laufen", obwohl vollständig konfigurierte Aktionstypen noch nie erfolgreich getestet worden waren.** `_action_not_ready_warnings` meldete bisher nur einen explizit fehlgeschlagenen Test (`actionTestFailed`) - ein noch nie getesteter, aber sonst vollständig eingerichteter Aktionstyp fiel komplett durch, obwohl die Bereitschaftsprüfung ihn genauso von echten Aktionen ausschloss. Jetzt wird jeder vollständig konfigurierte, aber aktuell nicht erfolgreich getestete Aktionstyp gemeldet (gleiche Bedingung wie `_action_type_ready`) - konsistent mit dem roten "Bitte Gerätesteuerung testen"-Hinweis in der Konfiguration (siehe 0.0.45.92).

## 0.0.45.100

* **Fix: Bei "Auto laden" (Dreistufig) waren die grünen Punkte der Schritt-Linie ("1.", "2.", "3.") weiterhin nicht auf Höhe der jeweiligen Beschriftung, und der grüne Strich reichte über "Ladevorgang beenden" hinaus.** Ursache: die Punktposition wurde per JavaScript einmalig nach dem Erstellen gemessen (`offsetTop`/`offsetHeight`) - stand die Geräte-Kachel dabei noch eingeklappt (`display:none`), lieferte das 0 und die Messung wurde beim späteren Aufklappen nicht wiederholt. Jetzt rein per CSS zentriert (der Punkt sitzt als Kind der Beschriftungszelle selbst, `top: 50%`) - unabhängig vom Kachel-Zustand beim Rendern immer korrekt, keine Messung mehr nötig. Der Strich selbst endete strukturell bereits korrekt bei "Ladevorgang beenden"; das falsch positionierte "3."-Symbol ließ es nur länger wirken.

## 0.0.45.99

* **"Geräteverhalten abweichend von Shyft-Steuerung" ist jetzt implementiert** (war bisher ein reiner Platzhalter ohne Vergleichslogik - der Toggle existierte, hat aber nie etwas ausgelöst). Prüft bei jedem 15-Minuten-Poll für alle direkt gesteuerten Aktionstypen sowohl den aktiven Zustand (z.B. lädt die Wallbox während "Auto laden" wirklich?) als auch den Ruhezustand (z.B. steht die Batterie-Entladeleistung wieder auf dem Normalwert, wenn "Batterie-Entladen verschieben" nicht läuft? - genau der ursprünglich gemeldete Fall). Abgedeckt: Batterie (Lade-/Entladeleistungslimit, Modus), Sonstiger Verbraucher (Schalter), Heizung Soll-Temperatur, Warmwasser-Solltemperatur-Boost, Auto laden (Ladeleistung). Nur für "direkt" gesteuerte Aktionstypen möglich - bei per HA-Automation gesteuerten weiß das Add-on nicht, welchen Wert die Automation gesetzt hat. Jede Abweichung erscheint dauerhaft im Dashboard-Problemhinweis; eine Push-Benachrichtigung kommt nur einmalig beim Auftreten, nicht bei jedem weiteren Poll.

## 0.0.45.97

* **Konfiguration, Test "Heizung Soll-Temperatur": nur noch der +1°C-Test wird angeboten**, der bisherige zusätzliche -1°C-Test entfällt (kein zusätzlicher Erkenntnisgewinn gegenüber dem Erhöhungstest).

## 0.0.45.96

* **Fix: PV-Kalibrierung verglich Messwerte aus dem falschen Zeitfenster.** `_hourly_measured_kw` (nächtliche m²-Kalibrierung, `calibrate_pv_forecast`) mittelte die gemessene Leistung bisher in einem auf die volle Stunde **zentrierten** ±30-Minuten-Fenster (für "Stunde 13" also 12:30–13:30), während die zugehörige Bestrahlungsprognose (`_irr_avg_at`) wie überall sonst im Addon (Aktionen, `ev_usage_h`/`hw_usage_h`, `readPvForecastVsActual`) das **vorwärts gerichtete** Fenster 13:00–14:00 verwendet. Beide Fenster liefen um 30 Minuten auseinander, was den m²-Faktor besonders an Tagen mit wechselhafter Bewölkung verzerrte. Jetzt vorwärts gerichtet, konsistent mit dem Rest des Addons.

## 0.0.45.95

* **Benachrichtigungen "Aktionen starten / beenden" in "alle" und "nur bei Fehlern" aufgeteilt** - zwei Toggles, die sich in der Konfiguration gegenseitig ausschließen (Aktivieren des einen schaltet automatisch das andere aus). "Nur bei Fehlern" schickt ausschließlich Push-Benachrichtigungen für tatsächlich fehlgeschlagene Aktionen, nicht für normale Starts/Enden. Bestehende Installationen bleiben unverändert bei "alle" (Standard).

## 0.0.45.94

* **Fix: Wechselrichter-Kachel in der Konfiguration blieb trotz vollständiger Sensor-Zuordnung immer aufgeklappt.** Die (optionalen) Zusatzfunktionen "PV: Einspeisung begrenzen" (§9 EEG) und "Verbrauch begrenzen §14a" haben keinen "Direkt steuern"-Modus - die Vollständigkeitsprüfung für Ein-/Ausklappen prüfte für sie trotzdem ein gar nicht existierendes Sensorfeld und schlug dadurch immer fehl. Beide gelten jetzt wie schon in der Warnliste als optional.
* **Fix: "Heizung aktiviert?" (`heatpump_heating_activated`) wurde als "Aus" behandelt, obwohl der Sensor einen Betriebsmodus wie "auto" meldete.** Betraf sowohl die Dashboard-Anzeige (Energiefluss-Widget, "Heizung deaktiviert"-Hinweis am Raumtemperatur-Chart) als auch `compute_heizung_actions`, das dadurch gar keine Heizungs-Aktionen mehr plante. Zählt jetzt wie `heatpump_on_off` (0.0.45.90) jeden Zustand außer "off" als "an".
* **Energiefluss-Widget (Desktop): "Soll" bei der Wärmepumpe heißt jetzt "Soll (aktuell)"** (konsistent mit dem Label in der Konfiguration), und der Zeitstempel hinter "Ist: ..." steht jetzt in derselben Zeile statt darunter - für diesen Block ist genug Platz.

## 0.0.45.93

* **Fix: kurzlebige Aktionen (z.B. "Batterie netzladen" von 13:59 bis 14:00) konnten trotz bestehender Absicherung entstehen.** Die bisherige Regel ließ eine neu berechnete, laufende Aktion in den letzten 10 Minuten der Stunde stehen, sobald irgendeine Aktion desselben Typs auch für die Folgestunde vorgesehen war - diese Prognose für die Folgestunde kann sich aber bis zum tatsächlichen Stundenwechsel wieder ändern. Die Regel prüft jetzt zusätzlich, ob es sich um dieselbe Aktion (gleicher Zielwert) handelt ("1:1 fortgesetzt"), sonst wird die Aktion unterdrückt; das Zeitfenster wurde von 10 auf 5 Minuten verkürzt.
* **Fix: Der "X Probleme erfordern deine Aufmerksamkeit"-Hinweis auf dem Dashboard blieb als leere Box sichtbar, obwohl keine Probleme mehr vorlagen.** Ursache: das eigene `display: flex` der Banner-Klasse überschrieb den Browser-Standard für das `hidden`-Attribut. Eine explizite `[hidden]`-Regel stellt das korrekte Aus-/Einblenden wieder her.

## 0.0.45.92

* **Konfiguration: Alle "Testen"-Zeilen (Warmwasserbereitung, Heizung Soll-Temperatur, Sonstiger Verbraucher, Auto laden, Batterie-Steuerung) einheitlich überarbeitet.** Die Statusanzeige ist jetzt standardmäßig grau in normaler Schrift statt fett, färbt sich während eines laufenden Tests schwarz und zeigt nach erfolgreichem Test den geänderten Wert grün an. Button steht jetzt vor der Statusanzeige (nicht mehr dahinter). Der grüne Haken neben dem Aktionsnamen ist jetzt daran gekoppelt, ob der letzte Test in der aktuellen Konfiguration noch als erfolgreich gilt (serverseitig über `actionTestPassed` mit Fingerprint-Vergleich hinterlegt, siehe `/actions/test-status`) statt nur "ist konfiguriert" - er bleibt deshalb über einen Seiten-Reload hinweg bestehen, bis sich etwas an der Steuerung/Zuordnung dieses Aktionstyps ändert. Neu: ein roter Hinweis "Bitte Gerätesteuerung testen" erscheint, solange eine eingerichtete Steuerung noch nicht erfolgreich getestet wurde - genau die Fälle, in denen die Bereitschaftsprüfung reale Aktionen blockiert (siehe `_action_type_ready`).

## 0.0.45.91

* **Strompreisprognose nutzt jetzt zusätzlich Bubbles eigene, mehrtägige Strompreisprognose als Fallback.** Der `provide_input_output_csv`-Endpunkt liefert jetzt zusätzlich einen reinen (netto) Börsenstrompreis für ca. 4-5 Tage im Voraus (Feld „price_prediction"). Für Stunden, die noch nicht im echten, tagesaktuellen Awattar-Fenster liegen, wird dieser jetzt zuerst verwendet (netto → brutto umgerechnet, danach wie gehabt mit Aufschlag/Netzentgelt versehen) statt eines wiederverwendeten älteren Tagesprofils - eine echte, tagesspezifische Prognose statt einer Näherung. Die 0.0.45.88-Rückfallkette (älterer Tag, zuletzt eingefrorener Wert) bleibt als letzter Rückfall bestehen, falls auch Bubbles Prognose fehlt.

## 0.0.45.90

* **„Wärmepumpe an/aus": jeder Zustand außer „off" zählt jetzt als „an"** (z.B. Betriebsmodi wie „auto", „heat", „eco" statt eines reinen on/off-Schalters). Betrifft das Energiefluss-Widget (`heatpump.on`); die bisherige strikte „on"/„off"-Auswertung ist als Default für andere Sensoren (Heizung aktiviert, Warmwasser an/aus, Sonstiger Verbraucher) unverändert erhalten.

## 0.0.45.89

* **Fix (Ursache statt nur Symptom): ev_usage_h (die an den Java-Optimierer gesendete Liste der Abwesenheits-Stunden) schloss bisher nur vorhergesagte Fahrstunden ein, nicht vorhergesagte "steht"-Stunden (abwesend, aber nicht fahrend, z.B. Auto beim Arbeitgeber geparkt).** Für den Optimierer sah eine solche Stunde dadurch wie eine ganz normale Zuhause-Stunde aus - er konnte trotz vorhergesagter Abwesenheit eine Ladung einplanen. ev_usage_h umfasst jetzt beide Abwesenheits-Zustände; d_ev_kwh (der tatsächliche Fahrstromverbrauch) bleibt für "steht"-Stunden weiterhin 0. Die in 0.0.45.88 ergänzte Prüfung in der addon-eigenen Ladeplanung bleibt zusätzlich bestehen - sie reagiert schneller auf Änderungen als ein voller Optimierer-Zyklus (bis zu einer Stunde).
* **Umbenennung: Der Anwesenheits-Zustand "unterwegs" heißt jetzt "fährt"** (Dashboard-Anzeige, Legende, interne Bezeichnung) - bereits geloggte Verlaufsdaten mit dem alten Namen werden weiterhin korrekt als Fahrstunde erkannt.

## 0.0.45.88

* **Fix: Strompreisprognose zeigte für weiter in der Zukunft liegende Stunden (z.B. übermorgen) teils einen eingefrorenen, konstanten Preis, der dann schlagartig auf den echten Kurs "abstürzte".** Der Preis-Fallback für Stunden jenseits des von Awattar veröffentlichten Fensters suchte bisher nur exakt 1 bzw. 2 Tage rückwärts nach einem echten Börsenpreis zur gleichen Uhrzeit - beim vollen 72h-Standardhorizont (Optimierungsperiode 48h + 24h) schlugen beide Versuche für die am weitesten in der Zukunft liegenden Stunden regelmäßig fehl, wodurch der Fallback auf einen einzigen eingefrorenen Wert zurückfiel und diesen für den gesamten Rest des Horizonts beibehielt. Die Suche geht jetzt bis zu 8 Tage rückwärts, sodass immer ein echtes (variierendes) Tagesprofil verwendet wird statt eines flachen Platzhalterwerts.
* **Robustheit: Ein einzelner fehlgeschlagener Awattar-Abruf (Netzwerkfehler) ließ den berechneten Strompreis für diesen stündlichen Sync komplett ausfallen**, obwohl noch ein (nur leicht veralteter) Cache-Stand vorlag - dieser wird jetzt als Rückfall verwendet, statt den kompletten Sync ohne Preisangabe an den Server zu schicken.
* **Fix: Für zukünftige ("geplant") Stunden wurde eine "Auto laden"-Aktion auch dann eingeplant, wenn die Anwesenheitsprognose das Auto für diese Stunde als abwesend (aber nicht fahrend, Status "steht") vorhersagte.** Ursache: dem Optimierer werden über ev_usage_h/d_ev_kwh nur die vorhergesagten Fahrstunden mitgeteilt - eine vorhergesagte "steht"-Stunde sieht für ihn wie eine ganz normale Zuhause-Stunde aus. Die Ladeplanung prüft für alle Stunden außer der laufenden jetzt zusätzlich die Anwesenheitsprognose und überspringt die Stunde, wenn "eingesteckt" nicht der wahrscheinlichste Zustand ist. Die laufende Stunde bleibt unverändert allein vom Live-Wallbox-Status abhängig.

## 0.0.45.87

* **Fix: Energiefluss-Widget (Mobil) hatte teils einen viel zu breiten Rand auf einer Seite.** Der neue Zuschnitt (0.0.45.86) maß versehentlich auch die Position der animierten Stromfluss-Punkte mit - deren Position ist durch die laufende Animation zufällig (der zweite Punkt je Leitung startet sogar schon mitten im Umlauf) und ließ den Rand mal größer, mal kleiner wirken, je nachdem wo die Punkte gerade standen. Die Punkte werden für die Zuschnitt-Berechnung jetzt ausgeblendet, direkt danach wieder eingeblendet.

## 0.0.45.86

* **Energiefluss-Widget (Mobil): Haus/Leitungen/Auto/Sonne jetzt exakt mittig, gleich großer Rand links und rechts.** Der Zuschnitt orientierte sich bisher an der engsten Hülle um den gesamten Inhalt - ragte z.B. der Netzmast samt Preis-Beschriftung links weiter heraus als die Verbraucher-Spalten rechts, wirkte der linke Rand größer. Jetzt wird symmetrisch um die Haus-Mitte zugeschnitten.
* **Schrift im Mobil-Layout nochmal größer** (21px → 25px) - dafür mussten einige der längsten Detailzeilen (Warmwasserspeicher-Temperatur, Heizungsstatus+Vorlauftemperatur, "Sonstiges Gerät" gekürzt zu "Sonstiges") auf zwei Zeilen bzw. kürzer gefasst werden, sonst liefen sie bei der größeren Schrift in die Nachbarspalte - macht die Grafik dafür etwas länger, wie vorgeschlagen.

## 0.0.45.85

* **Fix: Nach dem Tausch eines Sensors (z.B. Innenraumtemperatur) blieb die "hat sich seit X Stunden nicht aktualisiert"-Meldung für den ALTEN Sensor stehen**, obwohl er in keinem Feld mehr zugeordnet war. Der bestehende Abgleich beim Speichern gab bisher nur ein offenes "sensor_unavailable"-Problem für die alte Entität frei, nicht das ebenso pro Entität geführte "sensor_stale". Zusätzlich prüft das Addon das jetzt auch einmalig beim Start (Self-Heal) - deckt auch einen Sensor-Tausch ab, der schon vor diesem Fix passiert ist und dessen Meldung sonst dauerhaft hängen geblieben wäre.

## 0.0.45.84

* **Energiefluss-Widget im Mobil-Layout deutlich größer und besser lesbar.** Die Grafik wird jetzt horizontal auf den tatsächlich gezeichneten Inhalt zugeschnitten (statt eines festen, oft halb leeren Rahmens) und die Schrift ist größer - zusammen wirkt die gesamte Übersichtsgrafik proportional größer, mit nur noch normalem Rand statt breiten leeren Seitenstreifen.
* **"Fahrt planen" sitzt im Mobil-Layout jetzt direkt unter dem Auto-Icon** im Energiefluss-Widget, statt weiter unten beim "Ladestand Auto"-Chart - der Zusammenhang mit dem Auto war dort vorher nicht auf den ersten Blick klar. Das Desktop-Layout hat dafür (noch) nicht genug Platz und behält den Button an der bisherigen Stelle.

## 0.0.45.83

* **Dashboard/Gerätesteuerung aktualisieren sich jetzt sofort beim Zurückkehren zur Seite**, statt bis zu 30s auf den nächsten planmäßigen Hintergrund-Refresh zu warten - sowohl beim Wechsel zwischen den In-App-Tabs als auch beim Zurückkehren zum Browser-Tab/Fenster (z.B. nach längerer Inaktivität, Bildschirmsperre, Standby). Der periodische Refresh selbst pausiert weiterhin korrekt, während die Seite nicht sichtbar ist.
* **Beta-Vergleichscharts ("Deine Stromkosten/-erträge", "Dein Stromverbrauch") jetzt besser unterscheidbar:** Shyft-Plan grün (durchgezogen), "Ohne Steuerung" grau und gestrichelt - vorher beide in sehr ähnlichen Grautönen.

## 0.0.45.82

* **Fix: Der "Entity"-Vorschlag beim Warmwasserbereitungs-Befehl zeigte auch Entitäten fremder Geräte** (z.B. `number.wallbox_ladestrom`, Batterie-Entitäten) - die Eingrenzung filterte bisher nur nach Home-Assistant-Domäne (`number`/`switch`/...), die aber in jeder Integration vorkommt. Jetzt zusätzlich auf die Entitäten der tatsächlich zugeordneten Wärmepumpen-Integration eingegrenzt. Der Platzhaltertext zeigt dafür jetzt auch ein passendes Beispiel (`switch.warmwasser_boost` statt `number.wallbox_ladestrom`).

## 0.0.45.81

* **Warmwasserbereitung, Wärmepumpe:** "Temperatur Warmwassertank" (reine Messung) zeigt jetzt nur noch nicht-schreibbare Sensoren, "Warmwasser: Solltemperatur" umgekehrt nur noch settable Entitäten (`number.`/`input_number.`/`climate.`) - bisher teilten sich beide Felder denselben Filter (nur Geräteklasse Temperatur), sodass z.B. ein reiner Anzeige-Sensor auch für die Solltemperatur vorgeschlagen wurde.
* **"Vorlauftemperatur Wärmepumpe" ist kein Pflichtfeld mehr** - erscheint bei Fehlen nicht mehr rot umrandet und nicht mehr in der "noch nicht vollständig konfiguriert"-Warnung (rein informativ, wie die elektrische Leistungsaufnahme).
* **"Varianten" bei der Warmwasserbereitung ist jetzt auf "Direkte Entitäts-Steuerung" vorausgewählt**, solange nicht explizit "HA-Automation" gewählt wurde - vorher startete das Feld leer ("Befehl auswählen").
* **Fix: der "Befehl"-Vorschlag (Warmwasserbereitung/Auto-Laden) erschien teils neben statt unter dem Feld.** Nutzte als einziges verbliebenes Dropdown noch das native `list=`-Datalist-Popup, dessen Position der Browser selbst bestimmt; jetzt dasselbe selbst positionierte Panel wie jedes andere Entitäts-Dropdown im Addon.
* **Neu: Vorschlag der passenden Schalt-/Relaisentität für die Warmwasserbereitung anhand der Historie.** Eine Boost-Schaltung ist meist aus und nur einige Male am Tag für wenige Minuten bis 1-2 Stunden an - Kandidaten, die dieses Muster in den letzten 3 Tagen zeigen, werden jetzt unter "Passende Sensoren" vorgeschlagen (neuer Endpunkt-Zusatz `isIntermittentOnLike`/`isAlwaysOn` in `/entity-history-signals`).

## 0.0.45.80

* **Batterie-Steuerung: deutlich engere Entitäts-Vorschläge.** "Ladeleistung begrenzen"/"Entladeleistung begrenzen" zeigen jetzt nur noch settable Entitäten (`number.`/`input_number.`) mit Leistungs-Einheit (W/kW) - bisher genügte irgendeine Entität mit `device_class: power`, auch reine Anzeige-Sensoren. "Steuerungs-Modi" (vorher "Modus-Entität") zeigt jetzt nur noch settable Entitäten mit fester Optionsliste (`select.`/`input_select.`). Beide Felder profitieren zusätzlich von der neuen "Passende Sensoren"-Sortierung (siehe 0.0.45.78).
* **"Batterie-Aktion beenden" zeigt "Steuerungs-Modi" nicht mehr doppelt an** - dieselbe Entität ist schon bei "Batterie netzladen" gepflegt (gemeinsamer Konfigurationswert), eine erneute Auswahl war überflüssig und wirkte wie eine mögliche zweite, unabhängige Zuordnung.
* Die "Testen"-Zeile bei Lade-/Entladeleistung zeigt den Messwert jetzt inkl. Einheit (z.B. "Limit Ladeleistung: 3200 kW").

## 0.0.45.79

* **Fix: "Steuerung" beim Wechselrichter ließ sich nicht mehr einblenden.** Regression aus 0.0.45.34: der Auf-/Zuklapp-Button bekam neben `controlSectionToggleButton` zusätzlich die Klasse `sectionToggleButton` - die erzwingt `position: absolute` an der Stelle des Haupt-Klapp-Pfeils der Kachel, wodurch der Button dort landete statt neben der "Steuerung"-Überschrift und sich nicht mehr sinnvoll anklicken ließ. Jetzt nur noch `controlSectionToggleButton`, wie ursprünglich vorgesehen.

## 0.0.45.78

* **"Passende Sensoren" / "Sonstige Sensoren" auch bei allen Sensor-Zuordnungsfeldern**, analog zum bestehenden Geräte-Picker. Sortiert Kandidaten nach Namens-/Attribut-Übereinstimmung (neue `SENSOR_MATCH_KEYWORDS`); Sensoren im Status "unavailable"/"unknown" landen immer in "Sonstige". Für die vier Wechselrichter-Leistungsfelder (PV/Haushalt/Netz/Batterie) zusätzlich ein neuer Backend-Endpunkt `/entity-history-signals`, der aus den letzten 3 Tagen Historie ableitet, ob ein Sensor je negativ war und ob er dem von PV-Erzeugung typischen Tag-/Nachtmuster (nachts ~0, mittags an mind. einem Tag > 0, nie negativ) entspricht - verfeinert die Sortierung, sobald die Antwort da ist, ohne die Sektion neu aufzubauen.

## 0.0.45.77

* **Fix: Automatisch angelegter Zugangsschlüssel ging nach erfolgreicher Konto-Erstellung wieder verloren, `shyft_access_key` blieb auf "notset".** `_persist_shyft_access_key` schickte beim Speichern über die Supervisor-API (`POST /addons/self/options`) nur `shyft_access_key` mit. Supervisor ERSETZT den kompletten Optionen-Satz bei diesem Aufruf, statt ihn zu mergen - das in `config.yaml` als Pflichtfeld deklarierte `detailed_logging` fehlte dadurch, Supervisor lehnte den gesamten Aufruf ab ("Missing option 'detailed_logging'") und der frisch von Bubble erhaltene Token wurde verworfen. Live beobachtet: ein neuer Account wurde in Bubble angelegt, der Schlüssel im Addon blieb aber unverändert "notset". Jetzt wird `detailed_logging` immer mitgeschickt.

## 0.0.45.76

* **Demomodus-Hinweis auf der Konfigurationsseite nicht mehr grün mit Häkchen.** Der Status-Hinweis "Demomodus. Jetzt Geräte einrichten" sah bisher optisch identisch zu "Alle Systeme laufen" aus (grün, Häkchen) - das wirkte irreführend positiv, obwohl noch eine Aktion vom Nutzer erforderlich ist. Jetzt neutral/schwarz mit Ausrufezeichen, analog zum bereits so gestalteten Demomodus-Banner auf dem Dashboard.

## 0.0.45.75

* **Beschreibungstexte aktualisiert** (`DOCS.md` und Add-on-Store-Kurzbeschreibung in `config.yaml`) - die alte, rein auf "Sensorwerte auslesen und Geräte steuern" fokussierte Formulierung erwähnte weder PV-Prognose, Auto-Anwesenheitsprognose, Wärmepumpen-/Batteriesteuerung noch die freie Hersteller-Anbindung über Home Assistant. `DOCS.md` nennt zudem gleich zu Beginn von "Konfiguration", dass das Add-on im Demomodus startet und nach dem Hinterlegen der Geräte automatisch der erste Einsatzplan berechnet wird.

## 0.0.45.74

* **Neuer Stromtarif "Dynamischer Tarif + variable Netzentgelte" (§14a, Modul 3).** Zusätzlich zum automatisch abgerufenen EPEX-Börsenpreis lässt sich jetzt ein zeitvariables Netzentgelt hinterlegen (Hochtarif/Niedertarif, inkl. Abgaben/Steuer/Lieferantenmarge), das nur in ausgewählten Kalenderquartalen gilt - außerhalb davon greift durchgehend ein Standardtarif. Die Hochtarif-Zeitfenster (Wochentag + Stunden) werden mit demselben Editor gepflegt wie beim bestehenden "Hoch-/Niedertarif". Der bisherige "Dynamischer Tarif" heißt jetzt "Dynamischer Tarif + fixe Netzentgelte", um beide Varianten zu unterscheiden.

## 0.0.45.73

* **Fix: Nach einem fehlgeschlagenen `create_user_addon`-Versuch ließ sich die automatische Konto-Erstellung nur durch Hin- und Herschalten eines Geräts erneut auslösen.** `maybe_create_real_account` prüfte bisher nur den exakten Demo→Echt-Übergangsmoment; jetzt reicht jedes erneute Speichern, solange mindestens ein echtes Gerät konfiguriert, noch kein Account angelegt und das Addon noch im Demomodus ist.

## 0.0.45.72

* **Fix: `maybe_create_real_account` konnte den Zugangsschlüssel aus einer erfolgreichen `create_user_addon`-Antwort nicht auslesen.** Die tatsächliche Bubble-Antwort verschachtelt die Werte unter `"response"` und nennt sie `has_account`/`token` statt der bisher erwarteten obersten Ebene mit `"has an account"`/`access_key` – ein erfolgreicher Aufruf wurde dadurch fälschlich als „kein Token erhalten" gewertet. Live gegen Prod verifiziert (echter `create_user_addon`-Aufruf, Token korrekt übernommen).

## 0.0.45.71

* **Fix „Fahrt planen": frühere Rückkehr wird jetzt erkannt.** Meldet der Live-Wallbox-Sensor für die aktuelle Stunde „eingesteckt", während eine geplante Zusatzfahrt (siehe 0.0.45.70) laut ihrem Abwesenheitsfenster noch laufen sollte, wird die Fahrt sofort verworfen statt weiter eine überholte Abwesenheit zu erzwingen – ab dann zählt wieder die normale gelernte Anwesenheitsprognose. Die feste Dauer (3/10/24h) passt sich davon abgesehen nicht dynamisch an, sie läuft entweder ab oder wird so durch die Realität überholt.

## 0.0.45.70

* **Neuer Button „Fahrt planen" unter „Ladestand Auto" im Dashboard.** Popup fragt Abfahrtszeit (nächste 48h) und gefahrene Kilometer (20–500 km) ab, rechnet die km über die konfigurierte Fahrzeug-Verbrauchsangabe (`carConsumptionKwhPer100km`) in kWh um und legt eine einmalige Zusatzfahrt an: 3 h Abwesenheit bis 50 km, 10 h bis 200 km, sonst 24 h. Die Fahrt **ersetzt** (statt zu addieren) die gelernte Anwesenheits-/Verbrauchsprognose für ihr Abwesenheitsfenster – Auto gilt dort als vollständig abwesend, der kWh-Betrag gleichmäßig auf die Fensterstunden verteilt – und beeinflusst das gelernte Fahrprofil danach nicht weiter (kein Log-Eintrag in der Anwesenheitshistorie). Nach dem Anlegen wird sofort dieselbe Optimierung wie über „Optimierung anstoßen" angestoßen (`POST /dashboard/plan-trip` → `sync_site_data()`).
* Neu: `_apply_planned_car_trips` (überschreibt `compute_car_presence_forecast` für aktive geplante Fahrten, wirkt automatisch auch auf `build_ev_optimizer_fields`/`ev_usage_h`/`d_ev_kwh`), `/data/planned_car_trips.json` (abgelaufene Fenster werden beim Lesen automatisch entfernt).

## 0.0.45.69

* **„Wallbox verbunden?"-Gerätedropdown blendet jetzt reine Steuerelemente aus** (`switch`, `button`, `input_boolean`, `input_button`, `number`, `input_number`, `select`, `input_select`, `input_text`) – das Feld erwartet einen abgelesenen Status (`sensor.`/`binary_sensor.`), kein schaltbares Element. Ein `binary_sensor` mit on/off bleibt gültig.

## 0.0.45.68

* **Raumtemperatur-Gerätedropdown sortiert jetzt auch vor:** Integrationen mit einer Temperatur-Entität (device_class `temperature`) bzw. passendem Namen (Temperatur/Raum/Zimmer/Thermostat/Klima …) stehen als „Passende Geräte" oben, der Rest in der eingeklappten „Weitere Geräte (N)"-Gruppe – wie bei den anderen Gerätekacheln. Nichts wird hart ausgeblendet.
* **Ein Default-Feld gilt jetzt schon als bestätigt, sobald man einmal hineinklickt** (Fokus), nicht erst nach einer Wertänderung. Die rote Umrandung verschwindet dann sofort – man muss den Wert nicht mehr ändern und zurücksetzen.

## 0.0.45.67

* **`create_user_addon` (automatische Konto-Erstellung) ruft jetzt den umgebungsrichtigen Endpunkt auf** statt fest die Testumgebung. Ein Zugangsschlüssel ohne `test_`-Präfix (dazu zählt auch der `notset`-Default eines frischen Addons) gilt als Produktivumgebung und trifft `https://shyft-power.com/api/1.1/wf/create_user_addon` – vorher lief der Aufruf immer gegen `.../version-test/...`.

## 0.0.45.66

* **Beta-Vergleichscharts: Legende zeigt jetzt den vollen Optimierungszeitraum-Wert plus `(heute | morgen)`.** Die Endwert-Korrektur des Base Case (Rest­ladung Batterie/E-Auto, Tank-Abkühlung, Innentemp – Excel `O106`: `−AR8 + S108 − T109 − S110`) wird komplett auf die **letzte Stunde** des Optimierungszeitraums aufgeschlagen, sowohl in der Chart-Linie (Ausschlag am rechten Rand) als auch in der Summe. Dadurch ist `sum(netProfitBaseList) == netProfitBase48HoursSum`. `/dashboard/chart-data` liefert neu `cost_summary` / `usage_summary` mit `total` / `today` / `tomorrow` je Reihe (lokale Zeitzone, wie die PV-Prognose-Zusammenfassung – `total` deckt auch Stunden jenseits von morgen ab).

## 0.0.45.65

* **Dashboard: zwei neue Vergleichs-Charts ganz unten (Beta).** „Deine Stromkosten / -erträge (Beta)" und „Dein Stromverbrauch (Beta)" stellen den optimierten Lauf („Shyft-Plan", aus `output_csv`: `profits_net_opt` bzw. `X_sum + B_sum_in_45`) dem Base Case gegenüber („Ohne Steuerung", aus `netProfitBaseList` / `PowerUsageBaseList`, siehe `base_case.py`). Die Legende zeigt je Reihe die Summe über den gezeigten Zeitraum. `/dashboard/chart-data` liefert dafür `base_cost` / `base_usage` / `opt_cost` / `opt_usage`.

## 0.0.45.64

* **Fix: `SUPERVISOR_TOKEN` wird jetzt auch aus der s6-overlay-Datei gelesen.** Neuere Home-Assistant-Basis-Images exportieren die vom Supervisor injizierten Variablen nicht mehr in die Umgebung des Startbefehls (`run.sh` läuft ohne `with-contenv`) – dadurch war `os.getenv("SUPERVISOR_TOKEN")` leer und jeder HA-Core-API-Aufruf lief mit `Bearer None` auf `401` (leere Konfigurationsseite, kein Wetter/keine Live-Entitäten, Skript-Sync schlug fehl). `app.py` und `homeassistant_adapter` lesen den Token jetzt zusätzlich aus `/run/s6/container_environment/SUPERVISOR_TOKEN`; der Adapter beschafft ihn bei jedem Request frisch, statt einmal beim Import.

## 0.0.45.63

* **Fix: die Konfigurationsseite blieb komplett leer, wenn das Add-on keine Home-Assistant-API erreicht** (kein/ungültiger `SUPERVISOR_TOKEN` → HA-Core-API `401`). `loadConfiguration()` brach beim ersten fehlgeschlagenen `/sensorids`- bzw. `/integrations`-Aufruf ab; auch der Dashboard-Banner blieb leer und „Optimierung anstoßen" aktiv. Beide Aufrufe laufen jetzt in `try/catch` mit Fallback – die lokale `config.json` reicht, um alle Kacheln zu rendern (nur die Entitäts-Dropdowns bleiben dann leer). Das ist genau der Fall, für den der Demomodus gedacht ist.

## 0.0.45.62

* **Base Case ("was ohne Shyft-Optimierung passiert wäre").** Neues Modul `base_case.py`: sequentielle Stunden-Simulation über denselben `input_csv`, den der Julia-Optimierer bekommt – Bedarf wird im Moment des Anfalls gedeckt, die Batterie fährt reine Eigenverbrauchsmaximierung, das E-Auto lädt sofort bis `ev_soc_norm` und Fahrten so spät wie möglich. Formeln, Wirkungsgrade und Restwert-Terme sind 1:1 aus `run_SHEMS.jl`/`main.jl` übernommen (COP `5.5 − ΔT/20`, Batterie-η 0.92, `b_soc_min` aus dem CSV, WP deckt exakt den Stundenbedarf ohne Modulationsuntergrenze), damit `netProfitBase48HoursSum` und die später identisch nachgerechnete Optimierer-Zahl auf demselben Fundament stehen. Ergebnis (`netProfitBase48HoursSum`, `netProfitBaseList`, `PowerUsageBaseList` = Brutto-Verbrauch je Stunde inkl. EV- und Batterieladung) wird bei jedem Optimierungslauf in den Dashboard-Cache geschrieben. Die eigentliche Ersparnis-Berechnung je Aktion folgt separat.
* **Demo-Modus: der Tab „Gerätesteuerung" ist nicht mehr leer.** `/shyft/actions` liefert in demo eine illustrative Aktionsliste (abgeschlossene, eine laufende, mehrere geplante Aktionen über die typischen Aktionstypen) – rein zur Anzeige, nichts davon wird ausgeführt oder gespeichert.

## 0.0.45.61

* **Fix Build-Pipeline: `arch` auf `aarch64` + `amd64` reduziert** (Add-on-`config.yaml` und Builder-Workflow-Matrix). `armv7` (sowie das schon zuvor entfernte `armhf`/`i386`) wird von Home Assistant nicht mehr unterstützt – der `home-assistant/builder` warf dafür `Argument '--armv7' unknown` und ließ den kompletten Multi-Arch-Build fehlschlagen, sodass für neue Versionen kein `amd64`/`aarch64`-Image entstand.
* Hinweis: Damit `Aktualisieren` funktioniert, müssen die GHCR-Pakete `ghcr.io/shyft-power-com/{aarch64,amd64}-shyft-addon` **öffentlich** sein (sonst `manifest ... unauthorized` / „update konnte nicht ausgeführt werden"). Einmalig in den Paket-Einstellungen der Organisation umstellen.

## 0.0.45.60

* Demo-Charts: fixer Anteil für die Live-Strompreiskurve von 15 auf **22 ct/kWh** angehoben (`DEMO_DYNAMIC_SURCHARGE_CENT`).

## 0.0.45.59

* **Fix: im Demo-Modus zeigte das Dashboard gar keine Charts mehr.** Der Demo-Zweig von `sync_dashboard_chart_data()` liest `demo_data/demo_input.csv` + `demo_output.csv` – diese Dateien waren nie im Repo (nur ein README) und fehlten zusätzlich im vorgebauten GHCR-Image (`Dockerfile` kopierte `demo_data/` nicht). Beide Dateien sind jetzt vorhanden (ein echtes Optimierungslauf-Paar) und werden per `COPY demo_data /app/demo_data` ins Image übernommen.
* **Demo-Charts: Temperatur, PV-Leistung und Strompreis werden jetzt live überlagert** (`_overlay_live_demo_series`) – open-meteo-Wetter + Default-m²-PV-Prognose + Awattar-Börsenpreis samt fixem Anteil (`DEMO_DYNAMIC_SURCHARGE_CENT = 15`), damit die Kurven zur aktuellen Jahreszeit/Börsenlage passen statt eine statische Sommerkurve zu zeigen. Bewusst inkonsistent zum restlichen (statischen) Demo-Datensatz; fällt eine Live-Quelle aus, bleibt die jeweilige Spalte auf den statischen Werten.

## 0.0.45.58

* Fix: doppelter Punkt am Ende der Add-on-Beschreibung (Home Assistant hängt dahinter automatisch noch einen "Weitere Informationen …"-Satz mit eigenem Punkt an).

## 0.0.45.57

* **Vorgebaute Add-on-Images statt lokalem Build bei jedem Nutzer.** Bisher hatte die `config.yaml` keinen `image:`-Key – jede Installation baute das Add-on auf der Hardware des Nutzers aus dem `Dockerfile` (Docker-Hub-Pull von `python:3.14-alpine` + `pip install` auf dem Raspberry Pi, langsam und fehleranfällig). Jetzt bauen die GitHub Actions (`.github/workflows/builder.yaml`) bei jeder Add-on-Änderung auf `main` Multi-Arch-Images und pushen sie nach `ghcr.io/shyft-power-com/<arch>-shyft-addon`; die Installation ist nur noch ein Image-Pull.
  * Neu: `shyft-addon/build.yaml` (HA-Basis-Images je Architektur), `image:` in `config.yaml`.
  * `Dockerfile` nimmt das Basis-Image jetzt über `BUILD_FROM` entgegen (Fallback `python:3.13-alpine` für lokale Builds) und installiert `tzdata` für `tzlocal`/APScheduler.
  * `arch` auf `aarch64`, `amd64`, `armv7` reduziert – `armhf` (armv6) und `i386` waren mit dem Python-Alpine-Image ohnehin nicht sinnvoll bedienbar und hätten betroffenen Nutzern nur einen harten Fehlschlag beschert.
* Repo-README: „Add repository"-Button-Link korrekt URL-kodiert (führte zu „invalid parameters given") und manuelle Fallback-URL ergänzt.
* Veraltete `shyft-addon/README.adoc` (falsche Repo-URL, überholte Dev-Hinweise) durch ein `DOCS.md` ersetzt, das Home Assistant im „Documentation"-Tab des Add-ons anzeigt.

## 0.0.45.56

* **Dashboard-Floating-Hinweis erkennt jetzt auch den Fall "echte Geräte konfiguriert, aber kein gültiger shyft-power-Account"** – bisher basierte der Hinweis rein auf der Geräte-Konfiguration (Demomodus = alle Geräte sind Demo-Geräte) und blieb unsichtbar, wenn der Account-Status (`/account-status`) unabhängig davon verloren ging. Zeigt in diesem Fall "Optimierung nicht möglich. Prüfe deinen shyft_access_key in der Konfiguration des Addons oder wende dich an info@shyft-power.com." statt des normalen "Demomodus. Jetzt Geräte einrichten"-Hinweises.

## 0.0.45.55

* **Fix: ein einmal hinterlegter echter shyft-power-Zugangsschlüssel konnte theoretisch ein zweites Mal überschrieben werden**, falls der Account jemals wieder als „nicht angelegt" erschien (z.B. durch einen externen Reset des Supervisor-Konfigurationswerts). Ein neuer, dauerhafter Merker (`shyftAccountCreated` in der addon-eigenen Config) sorgt jetzt dafür, dass `create_user_addon` im gesamten Leben des Addons **nur ein einziges Mal erfolgreich** aufgerufen wird – unabhängig vom aktuellen Zustand des Zugangsschlüssels. Zusätzlich verweigert `_persist_shyft_access_key` jetzt grundsätzlich das Schreiben eines leeren/Platzhalter-Werts.
* **Erster Wetter-Abruf jetzt direkt beim Verlassen des Demomodus**, nicht erst beim nächsten 3-Stunden-Takt – damit der bald folgende erste echte Sync an shyft-power nicht mit veralteten/leeren Wetterdaten rausgeht.
* **„Optimierung anstoßen" ist jetzt deaktiviert, solange kein echter shyft-power-Account existiert** (Demomodus), mit Hinweistext „Bitte zuerst ein eigenes Gerät hinterlegen." – vorher lief der Klick ins Leere (das Addon hat den Aufruf ohnehin nur stillschweigend übersprungen), ohne dass das sichtbar war.
* **Klarere Fehlermeldungen beim „Optimierung anstoßen"-Button:** „Aufruf nicht erlaubt. Prüfe deinen shyft_access_key in der Konfiguration des Addons oder wende dich an info@shyft-power.com." bei einer Unauthorized-Antwort (z.B. ungültiger/abgelaufener Schlüssel), eine eigene Meldung für den (jetzt durch den deaktivierten Button eigentlich unerreichbaren) Demomodus-Fall, und eine für einen echten Verbindungsfehler – vorher zeigten alle drei dieselbe generische Meldung bzw. fälschlich eine Erfolgsmeldung.

## 0.0.45.54

* **Fix: „?"-Sprechblasen wurden am linken Rand abgeschnitten** (z.B. beim neuen „Auto"-Tipp). Die Randerkennung verglich mit `window.innerWidth`, im Home-Assistant-Ingress-iframe ist der sichtbare Inhalt aber der zentrierte, per `overflow-x: clip` beschnittene `<body>`-Kasten (max. 960 px). Sie richtet sich jetzt nach dessen tatsächlichen Kanten, sodass die Blase vollständig sichtbar bleibt und die Pfeilspitze weiter aufs Icon zeigt.

## 0.0.45.53

* **Fix: ein manuell (oder stündlich) angestoßenes Optimierungsergebnis konnte komplett verloren gehen**, wenn das Addon während des Wartefensters (1-10 Min. nach dem Absenden) neu startet (z.B. durch ein Update - `auto_update` ist an). Die geplanten Nachfragen lebten bisher nur im Prozessspeicher und wurden durch den Neustart ersatzlos gelöscht - "Einsatzplan" zeigte dann nie ein neues Ergebnis an. Der Wartezustand wird jetzt zusätzlich in einer Datei gemerkt und beim nächsten Addon-Start automatisch fortgesetzt; überfällige Nachfragen feuern dank eines großzügigeren Zeitfensters (10 statt 2 Minuten) praktisch sofort nach.

## 0.0.45.52

* **Gerätesteuerung: neue Geräte-Filterzeile oben.** Eine Checkbox je vorkommendem Gerät (Wallbox, Wärmepumpe, Batterie, Wechselrichter, Sonstiger Verbraucher …) plus „Alle Geräte" (Tri-State). Die Auswahl filtert die Aktionsliste sofort, ohne neuen Abruf, und wird pro Browser gemerkt (`localStorage`). Erscheint nur, wenn mindestens zwei Gerätetypen in der Liste vorkommen.

## 0.0.45.51

* **Fix: eine "aktive" Aktion konnte nach einem Addon-Neustart bis zu 15-60 Minuten fälschlich aktiv bleiben**, obwohl ihre Zeit längst abgelaufen war (z.B. wenn ein Update-Neustart mitten in eine laufende Stunde fällt). `process_shyft_actions`/`run_hourly_action_transition` liefen bisher nur über ihren Cron (alle 15 Min. bzw. zur vollen Stunde) - sie laufen jetzt zusätzlich einmal sofort beim Hochfahren des Addons, wie alle anderen Selbst-Heilungs-Routinen (PV-Kalibrierung, Anwesenheitslog, PV-Überschussladen usw.) auch schon.

## 0.0.45.50

* **Geräte-Dropdown filtert jetzt sinnvoll vor:** In jeder Geräte-Kachel stehen oben die **„Passenden Geräte"** – Integrationen, die laut ihrer HA-Domain (`www/integrationDomainHints.json`, erzeugt aus dem offiziellen HA-Integrationskatalog von `scripts/gen-integration-hints.mjs`) und/oder der Form ihrer Entitäten (z. B. `climate.*`/`water_heater.*` ⇒ Wärmepumpe, `select.*` + Leistungssensor ⇒ Batterie, `number.*` + Strom/Leistung ⇒ Wallbox) zur Kachel passen. Alles andere landet in einer eingeklappten Gruppe **„Weitere Geräte (N)"**.
* **Nichts wird mehr hart ausgeblendet.** Die bisherige `device_class`-Pflichtfilterung (Batterie/Wechselrichter brauchten `power`, Wärmepumpe `temperature`) ist entfallen – Wrapper-Integrationen wie Modbus, ESPHome, MQTT oder Template-Helfer können beliebige Geräte bereitstellen und blieben sonst unsichtbar. Der `device_class`-Treffer fließt jetzt nur noch als schwaches Signal in die Einsortierung ein.
* Die Wallbox-Kachel hatte bisher gar keine Vorsortierung – jetzt schon.
* `homeassistant_adapter`: jede Integration liefert zusätzlich ihre stabile HA-Domain (`domain`) mit, damit die Zuordnung nicht auf Namens-Rennerei angewiesen ist.

## 0.0.45.49

* **Gerätesteuerung: die Aktionsliste zeigt jetzt nur noch die letzten 3 Tage** (plus alle noch laufenden/geplanten Aktionen), statt der kompletten, unbegrenzt wachsenden Historie – die Liste wurde bei jedem 30-Sekunden-Refresh komplett neu aufgebaut. Der lokale Aktions-Store (`computed_actions.json`) wird dabei **nicht** beschnitten: alle Aktionen bleiben für spätere Auswertungen dauerhaft erhalten, nur die Anzeige ist begrenzt (`SHYFT_ACTIONS_DISPLAY_MAX_DAYS`).

## 0.0.45.48

* Geräte-Kachel „Auto": „?" mit Tipp ergänzt – wer sein Auto schwer direkt in Home Assistant einbindet und Tibber nutzt, kann es in der Tibber-App hinterlegen und den Ladestand über die Tibber-Integration auslesen.

## 0.0.45.47

* **„Heizung aktiviert?" (`heatpump_heating_activated`) ist jetzt kein Pflichtfeld mehr** – eine leere Zuordnung markiert die Wärmepumpen-Kachel nicht länger als unvollständig.
* **Fix: fehlt die Zuordnung für „Heizung aktiviert?", schickt das Addon jetzt explizit „on" an shyft-power statt den Wert einfach wegzulassen.** shyft-power fällt beim Fehlen server-seitig sonst auf „aus" zurück – bestehende Installationen ohne diesen (optionalen) Sensor kämen dadurch sonst fälschlich als „Heizung deaktiviert" an, sobald der Server diesen Wert für die Optimierung nutzt. (Das Berechnen der „Heizung Soll-Temperatur"-Aktion bei explizit deaktivierter Heizung wird bereits seit 0.0.44.86 übersprungen.)
* Warmwassertest: Statuszeile umformuliert zu „Warmwasser gerade erwärmt? Aktueller Status: An/Aus" (vorher der unübersetzte rohe Sensorzustand, z.B. „on").

## 0.0.45.46

* Fehlermeldung beim „Optimierung anstoßen"-Button auf „Fehler beim Senden der Daten. Bitte wende dich an info@shyft-power.com." geändert (vorher „… Sensordatan … shyft-Token prüfen").

## 0.0.45.45

* Button „Verbindung testen" heißt jetzt „Optimierung anstoßen"; die Erfolgsmeldung lautet „Optimierung angestoßen. Das Ergebnis wird in einigen Minuten importiert."

## 0.0.45.44

* Die direkten Entitäts-Steuerungsfelder (z.B. „Ladeleistung begrenzen", „Modus-Entität" bei der Batterie) haben jetzt wie die Sensor-Zuordnungsfelder einen „×"-Knopf, um eine eingetragene Entität wieder zu löschen (`wrapEntityInputWithClear`, gemeinsam mit `buildMappingRow`).

## 0.0.45.43

* Feld „Heizkurve, Niveau": Die Spinner-Pfeile verändern den Wert jetzt in ganzen Schritten (`step: 1`) statt in 0,1er-Schritten.

## 0.0.45.42

* Erklärtext zu „Max. Vorlauftemperatur" umformuliert: „Vorlauftemperatur, auf die Shyft Warmwasser maximal erwärmen soll / maximale Systemtemperatur."

## 0.0.45.41

* Warmwasserbereitung: Die Varianten-Option „HA-Aktion" heißt jetzt „Direkte Entitäts-Steuerung" (konsistent mit den anderen Aktionstypen).
* Wärmepumpen-Konfiguration: Das Feld „Warmwasser-Speichergröße" steht jetzt direkt unter der Sensor-Zeile „Temperatur Warmwassertank" statt weiter unten im Konfigurationsblock.

## 0.0.45.40

* Energiefluss-Widget (Mobil): Die Strom-Punkte auf dem waagerechten Verbraucher-Bus liefen links vom Knotenpunkt (vor dem Haus) in die falsche Richtung. Der Bus wird jetzt am Knoten in zwei Segmente geteilt, die beide vom Knoten nach außen zum jeweiligen Gerät fließen (analog zum Desktop-Layout). Betraf u.a. die Leitung zwischen Knoten und Wärmepumpe.

## 0.0.45.39

* Benachrichtigungen: der Trennstrich zwischen der Handy-Auswahl und der Überschrift „Benachrichtigen bei" ist entfernt.

## 0.0.45.38

* **Fix: bei noch nicht eingerichteten Geräte-Kacheln (z.B. „Sonstiger Verbraucher", „Raumtemperatur") ließ sich nichts auswählen.** Eine leere Kachel gilt als „vollständig" und startete daher eingeklappt – dabei war zusätzlich der Geräte-Dropdown ausgeblendet, der Aufklapp-Pfeil deaktiviert und „Details einblenden" nicht vorhanden. Der Geräte-Dropdown bleibt jetzt immer sichtbar, solange noch kein Gerät gewählt ist.
* **„Auto laden" / „2. Amperezahl setzen": Hat der gewählte Befehl nur ein einziges Zahlen-Feld** (z.B. `number.set_value`), wird dieses jetzt auch ohne Einheiten-Angabe als das automatisch zu befüllende Amperezahl-Feld erkannt (vorher nur bei explizit als „A" deklarierter Einheit).

## 0.0.45.37

* Demo-Geräte-Hinweistext (0.0.45.33) je Gerätekachel mit dem passenden Begriff statt überall „Batterie" - eigene Formulierung für Batterie / Wärmepumpe / Auto / Wallbox / Raumtemperatur (`DEMO_DEVICE_NOTE_BY_SECTION`), generischer Fallback für künftige Demo-Kacheln.

## 0.0.45.36

* **„Auto laden" / Stufe „2. Amperezahl setzen": die Befehl-Vorschlagsliste zeigt jetzt nur noch Services, die ein Zahlen-Feld mit Einheit „A" haben.** Integrationsunabhängig über die vom Service in Home Assistant deklarierte `unit_of_measurement` (nicht per fest verdrahteter Integrations-Liste). Deklariert eine Wallbox-Integration an ihrem Ampere-Feld keine Einheit, wird weiterhin die volle Liste angezeigt.

## 0.0.45.35

* **Fix: „Status-Zuordnung für Anwesenheitsprognose" erschien nicht, nachdem „Wallbox: Auto verbunden?" zugeordnet wurde.** Der Abschnitt fragte die beobachteten Status-Werte nur einmalig beim Rendern ab; jetzt wird die Wallbox-Kachel nach dem Zuordnen des Sensors neu aufgebaut (nach abgeschlossenem Speichern), sodass die Status-Werte sofort erscheinen – ohne Seiten-Reload.
* **„Wallbox: Auto verbunden?" sitzt jetzt unter „Max. Stromstärke (pro Phase)"** – direkt über der davon abhängigen Status-Zuordnung, statt oben in der Sensor-Tabelle.
* **Auto: Schrittweiten der Pfeiltasten angepasst** – Ø Fahrleistung in 5-km-Schritten, Verbrauch in 1-kWh-Schritten, Akkukapazität in 5-kWh-Schritten.

## 0.0.45.34

* **„PV: Einspeisung begrenzen" und „Verbrauch begrenzen §14a" sind jetzt standardmäßig deaktiviert** und haben je ein „?" mit Erklärtext (§9 EEG bzw. §14a EnWG, Nutzung in Verbindung mit einem SPiNE EnergyLink One Gateway) - beide Automationen werden bislang von den wenigsten Nutzern gebraucht.
* **„Steuerung" ist beim Wechselrichter jetzt einklappbar** (Standard: eingeklappt) - enthält dort nur die beiden oben genannten, selten genutzten Automationen. Klappt automatisch auf, sobald ein Fehler/unbestätigter Default darin auftaucht.
* **Fix: „?"-Erklärtexte konnten am linken/rechten Bildschirmrand über den Rand hinausragen.** Betrifft alle Tooltips im Addon, nicht nur einen bestimmten - die Sprechblase weicht jetzt beim Einblenden automatisch zur Seite aus, wenn sie sonst am Rand abgeschnitten würde.
* **Batterie: „Aktuelle max. Ladeleistung"/„Aktuelle max. Entladeleistung" umbenannt in „Ladeleistung begrenzen"/„Entladeleistung begrenzen".**
* **Fix: die Entität für „Ladeleistung begrenzen"/„Entladeleistung begrenzen" ließ sich nach dem ersten Ausfüllen nicht mehr ändern.** Das Feld ist jetzt dauerhaft editierbar; da dieselbe Entität an bis zu drei Stellen hinterlegt wird, aktualisiert eine Änderung an einer Stelle jetzt auch die anderen.
* **Maximale Ladeleistung (kW) der Batterie** lässt sich über die Pfeiltasten jetzt in 0,5-kW-Schritten statt 0,1-kW-Schritten einstellen.
* **Varianten-Dropdowns bei der Batterie-Direktsteuerung starten jetzt auf „Direkte Entitäts-Steuerung"** statt „HA-Automation" (bei noch keiner Auswahl); Erklärtext dazu präzisiert: direkte Steuerung bevorzugen, eigene HA-Automation nur als Fallback, falls die Batterie das nicht direkt unterstützt.
* **Testen-Zeile bei der Batterie-Direktsteuerung überarbeitet:** „Ladeleistung" heißt jetzt „Limit Ladeleistung" (Verwechslungsgefahr mit der tatsächlichen Ladeleistung); „Modus" und „Timeout" werden nicht mehr angezeigt („Timeout" hat aktuell kein Konfigurationsfeld und stand ohnehin immer auf „–").
* **Fix: ein Testklick bei der Batterie-Direktsteuerung veränderte die Batterie dauerhaft.** Die für den Test geschriebenen Werte (Ladeleistungslimit, Modus, Timeout) werden jetzt 5 Sekunden nach dem Test automatisch auf ihren Stand von vor dem Test zurückgestellt.

## 0.0.45.33

* Hinweistext beim Demo-Gerät umformuliert: „Demo-Gerät mit Beispieldaten hinterlegt. Lösche das Demo-Gerät, wenn du über keine Batterie verfügst, oder binde deine echte Batterie aus deiner Home-Assistant-Umgebung ein."

## 0.0.45.32

* **Ct/kWh-Preisfelder (Fixer Tarif, Hoch-/Niedertarif, Einspeisevergütung) ändern jetzt in ganzen Cent** über die Pfeiltasten am Zahlenfeld, statt in Hundertstel-Cent-Schritten.
* **Die Pfeile an Zahlenfeldern deutlich vergrößert** (per CSS, betrifft Chrome/Edge/die HA-App-WebViews - Firefox stellt dafür keinen stylebaren Hook bereit) - vorher kaum sichtbar/schwer zu treffen.

## 0.0.45.31

* **Prüfzeile im dynamischen Tarif zeigt den Börsenpreis jetzt netto UND brutto.** Bisher nur brutto (inkl. 19% USt., wie awattar ihn dem Addon liefert) - im Vergleich mit anderen Apps (z.B. Tibber, die ihren "Spotpreis" netto ausweisen) wirkte der Wert dadurch fälschlich viel zu hoch. Zeile lautet jetzt: "Börse X ct (Netto, Y ct Brutto) + fixer Anteil Z ct".

## 0.0.45.30

* **Unbestätigte Default-Werte werden jetzt sichtbar gemacht.** Ein Konfigurationsfeld, das der Nutzer noch nie angefasst hat und das exakt auf seinem Default steht, bekommt einen **roten Rahmen**, und die zugehörige Geräte-Kachel (bzw. die „Strom"-Kachel) startet **aufgeklappt** statt eingeklappt – damit jeder Default bewusst geprüft statt stillschweigend übernommen wird. Sobald das Feld einmal geändert/bestätigt wurde, verschwindet die Markierung dauerhaft (gemerkt in `config.touchedFields`). Betrifft die Zahlen-/Auswahlfelder unter Wärmepumpe, Batterie, Auto, Wallbox und Strom (Grundlast).

## 0.0.45.29

* **Neuer Hinweis "Demomodus. Jetzt Geräte einrichten" statt "Alle Systeme laufen"**, solange ausschließlich Demo-Geräte zugeordnet sind (kein einziges echtes Gerät) - sowohl in der Statuskarte auf der Konfigurationsseite als auch im klickbaren Dashboard-Banner.
* **Fix: das Dashboard-Problem-Banner konnte leer erscheinen.** Die Sichtbarkeit hängt jetzt an einem tatsächlich vorhandenen, nicht-leeren Hinweistext statt nur an einer Zählvariable - ein unerwarteter Zwischenzustand zeigt den Floater jetzt gar nicht mehr an, statt leer zu erscheinen.

## 0.0.45.28

* **Prüfzeile im dynamischen Tarif zeigt nur noch den aktuellen Stundenpreis.** Die Strombörse (Awattar) stellt keine 15-Minuten-Preise bereit – Umschalter und Viertelstunden-Zeile sind entfallen. `GET /electricity/price-preview` liefert entsprechend nur noch `hour`.
* **Ein fehlgeschlagener Gerätetest zeigt jetzt ein Fehler-„!" in der Geräte-Navigation** (statt des grünen Hakens) und einen Eintrag in der Fehlerkarte / im Problem-Banner mit „zu den Einstellungen"-Link. Der Testausgang wird pro Aktionstyp in `config.actionTestFailed` gemerkt (mit Konfig-Fingerprint – ein erfolgreicher Test oder eine Konfig-Änderung räumt den Marker wieder ab). Nach einem Test wird die Bewertung sofort aktualisiert, ohne Reload.

## 0.0.45.27

* **Prüfzeile im dynamischen Tarif zeigt jetzt nur den gerade gültigen Wert** – den Gesamtstrompreis für die aktuelle Stunde und die aktuelle Viertelstunde, statt der ganzen Preisliste. Fußzeile: Zusammensetzung (Börse + fixer Anteil) und Stand-Uhrzeit, ohne Quellenangabe.

## 0.0.45.26

* **Dynamischer Stromtarif: Prüfzeile.** Sobald der feste Anteil eingetragen ist, zeigt die „Strom"-Kachel die aktuellen Gesamtstrompreise (Börse + fixer Anteil) als Chip-Leiste – umschaltbar **stündlich / 15 Min**. Neuer Endpunkt `GET /electricity/price-preview` (Awattar-Börsenpreise brutto + Aufschlag). Awattar liefert Stundenpreise; die 15-Minuten-Werte sind daraus abgeleitet (je Stunde vier gleiche Werte, im Fuß der Leiste vermerkt).
* **Die „Strom"-Kachel klappt jetzt ein**, sobald Tarif und Einspeisevergütung ausgefüllt sind – aufklappbar über den Pfeil bzw. „Details einblenden", wie die Geräte-Kacheln. **„Strom"** ist zusätzlich als erste Sprungmarke in der Geräte-Navigation.
* **Add-on-Beschreibung:** den doppelten Satz „Weitere Informationen …" entfernt – die von Home Assistant aus dem `url`-Feld erzeugte, verlinkte Zeile auf shyft-power.com bleibt die einzige.
* **Batterie-Steuerung: das Feld „Timeout-Entität (Watchdog)" ist ausgeblendet.** Ein bereits gesetztes Mapping bleibt erhalten und wird weiter aufgefrischt; ohne Mapping wird der Schritt übersprungen (kein Pflichtfeld – nicht jede Wechselrichter-Integration hat einen Command-Timeout). Der aufgefrischte Wert ist jetzt je Aktionstyp verschieden: **Batterie netzladen → 3600 s (60 min)**, **Batterie-Entladen verschieben → 36000 s (10 h)**.

## 0.0.45.25

* **Neue „Strom"-Kachel oben auf der Konfigurationsseite** (vor den Geräte-Kacheln): Abschnitt „Stromverbrauch, Grundlast" (Dropdown jetzt mit Ø-Dauerleistung in W: 150 / 300 / 500 / 750 / 1.000 / 1.500 W) und Abschnitt „Stromtarif (Strombezug)" mit Umschalter **Fixer Tarif · Hoch-/Niedertarif · Dynamischer Tarif**.
  * **Fixer Tarif**: ein Arbeitspreis in ct/kWh (brutto).
  * **Hoch-/Niedertarif**: Hochtarif-Preis + Editor für Zeitfenster (Wochentag, von–bis Stunde, lokale Zeit, „Zeitraum hinzufügen" / Löschen); zu allen übrigen Zeiten gilt der eingegebene Niedertarif. Fenster über Mitternacht werden unterstützt.
  * **Dynamischer Tarif**: die EPEX-Day-Ahead-Börsenpreise (brutto) werden automatisch von der Awattar-API abgerufen; dazu wird der eingegebene feste Aufschlag (Netzentgelt/Abgaben/Steuer/Marge) auf jeden Stundenpreis addiert. Randstunden jenseits des veröffentlichten Fensters werden über das Tagesprofil fortgeschrieben.
* **Einspeisevergütung ist jetzt ein Eingabefeld (ct/kWh)** statt eines groben Dropdowns.
* **Der stündliche Einkaufspreis-Vektor geht als neues Feld `p_buy_addon` an den Optimierer** (die Einspeisevergütung als `p_sell_addon`) – zusätzlich zum bisherigen `Electricity Price Buy`/`Electricity Price Sell`, damit der Server getrennt umgestellt werden kann. §14a-Modul-3 (variable Netzentgelte) folgt später.

## 0.0.45.24

* **Fix: 0.0.45.23 startete nicht** (`NameError: name '_records_action_test' is not defined` beim Modul-Import). Der `@_records_action_test`-Decorator an den `/actions/**/test`-Endpunkten wird zur Ladezeit ausgewertet, die Helferfunktion war aber erst weiter unten in `app.py` definiert. Der komplette Bereitschafts-/Test-Helfer-Block liegt jetzt vor den Test-Endpunkten.

## 0.0.45.23

* **Fehlgeschlagene Aktionen werden markiert.** Neue `Execution Status`-Werte `no, error` (Aktion konnte nicht gestartet werden) und `yes, not finished` (Aktion konnte nicht beendet werden), jeweils mit `Error Message` als Klartext-Grund. Die Aktionskarte im Gerätesteuerung-Tab wird dann **rot umrandet** und bekommt ein aufklappbares „Log" mit dem Grund (wie beim PV-Überschussladen). Bei jedem folgenden 15-Minuten-Poll wird die Aktion erneut versucht – sie „heilt" von selbst, sobald das Gerät wieder funktioniert. Benachrichtigt wird nur beim ersten Fehlschlag, nicht bei jedem Retry.
* **Eine Aktion wird nur noch ausgeführt, wenn ihr Gerät vollständig eingerichtet UND zuletzt erfolgreich getestet ist.** Sonst: `Execution Status = no, error` statt `yes, started`, plus ein Eintrag in der Fehlerkarte / im Problem-Banner mit „zu den Einstellungen"-Link. Der Testerfolg wird pro Aktionstyp in `config.actionTestPassed` gespeichert (Fingerprint der relevanten Konfig-Felder) – die Test-Buttons (`/actions/**/test`) setzen ihn bei Erfolg, löschen ihn bei Misserfolg, und jede Änderung an den zugehörigen Sensor-/Aktor-/Recipe-Feldern invalidiert ihn automatisch. **Nach diesem Update muss jeder genutzte Aktionstyp einmal erfolgreich getestet werden, sonst pausiert er.**

## 0.0.45.22

* **Neu: PV-Prognose als eigenständiger Home-Assistant-Sensor.** `sensor.shyft_pv_prognose` wird jetzt per REST-API ins Addon-eigene Home Assistant gepusht (State = die für die aktuelle Stunde prognostizierte Leistung in kW, `forecast`-Attribut mit allen 48 Stunden ab heute 0 Uhr für eigene Diagramme/Automationen). Läuft automatisch mit, sobald ein PV-Erzeugungssensor zugeordnet ist - damit lässt sich das Addon jetzt auch ausschließlich für die PV-Prognose nutzen, ganz ohne die übrige Gerätesteuerung/Optimierung einzurichten. Aktualisiert sich stündlich, zusätzlich sofort nach jedem frischen Wetter-Abruf und beim Addon-Start.

## 0.0.45.21

* **Die laufende Optimierer-PV-Überschuss-„Auto laden"-Aktion wird jetzt von derselben Regelkreis-Logik geregelt wie eine originäre Fallback-Session.** `_recheck_active_pv_surplus_optimizer_action` übergibt die Aktion an die Fallback-Session (Wallbox lädt unterbrechungsfrei weiter, Optimierer-Aktion nur buchhalterisch beendet), statt sie mit der einmaligen PV-Prognose-Formel `EV_sum + (PV_jetzt − PV_Prognose)/2` nachzukorrigieren. Ab der Übergabe greifen: Mindestintervall zwischen Korrekturen, additiver Anstieg nur bei echter neuer Netz-Messung (Anti-Eskalation gegen das früher beobachtete Hochlaufen bis zum Wallbox-Anschlag), multiplikatives Absenken bei Netzbezug, Deckel aus Wallbox-Eckdaten UND aktueller PV-Leistung — plus alle Stopp-Wächter (Auto nicht mehr ladebereit, Heimspeicher-SoC ≤ 97 %, Stunde abgelaufen).
* Der Stopp bei **Auto-Ladestand ≥ „Limit PV-Überschussladen"** (`evSocMaxPvSurplus`, live gemessen) sitzt jetzt direkt in der Fallback-Session-Regelung (Start- und Regel-Zweig) und gilt damit für beide Pfade. Der aus 0.0.45.19 stammende separate Stopp im Optimierer-Recheck entfällt dadurch.
* `_apply_ev_pv_surplus_start_correction` läuft nur noch beim tatsächlichen Start (Ausgangs-Zielwert), nicht mehr periodisch.

## 0.0.45.20

* Dashboard: Die „Anwesenheitsprognose"-Überschrift (mit Erklär-`?`) sitzt jetzt unter dem „Ladestand Auto"-Chart als Überschrift der „Verbrauchsprognose (48h)"-Details, statt oben als Unterzeile des Charts. Die farbige Anwesenheits-Legende und die Overlay-Leiste im Chart bleiben.
* Dashboard: Ein aufgeklapptes „Log anzeigen" einer Aktion bleibt beim 30-Sekunden-Datenrefresh offen (der Aufklapp-Zustand wird pro Aktion gemerkt und beim Neu-Aufbau der Liste wiederhergestellt).

## 0.0.45.19

* **Fix: Eine laufende Optimierer-PV-Überschuss-„Auto laden"-Aktion hatte keine Stopp-Bedingung.** `_recheck_active_pv_surplus_optimizer_action` korrigierte nur den Ziel-kW-Wert anhand der PV-Leistung und lud bis zum Stundenende weiter — auch wenn längst kein Überschuss mehr da war und der Heimspeicher in die Wallbox entladen wurde (nur die separate Fallback-Session kannte den `PV_SURPLUS_BATTERY_STOP_SOC`-Stopp). Jetzt bricht dieser Pfad ab, sobald der Heimspeicher-SoC ≤ 97 % fällt **oder** der **live** gemessene Auto-Ladestand die Grenze „Limit PV-Überschussladen" (`evSocMaxPvSurplus`) erreicht — die wurde bisher nur gegen den evtl. veralteten `SOC_EV` aus der letzten `output.csv` geprüft. Dieselben zwei Wächter greifen jetzt auch in `compute_ev_charge_actions`, damit der nächste Optimierungslauf die Aktion nicht sofort neu anlegt.

## 0.0.45.18

* Dashboard-Energiefluss: Der Auto-Status zeigt beim Laden jetzt „Lädt (11,0 kW)" (aktuelle Ladeleistung aus `WB - Current Charging Power`) statt nur „lädt". Ist die Leistung gerade nicht lesbar, bleibt es bei „lädt".

## 0.0.45.17

* **`WB - p_min`: PV-Überschuss-Erkennung jetzt über `PV_GR + PV_EV`** statt `GR_sum + PV_EV` (0.0.45.16). `PV_GR` (PV → Netz) und `PV_EV` (PV → Auto) sind beide ≥ 0 und beschreiben sauber die über den Sofortbedarf hinaus verfügbare PV-Energie — kein Vorzeichen-Durcheinander wie beim Netto-Netzbezug `GR_sum`. Übersteigt die Summe über den ganzen Optimierungszeitraum der letzten `output.csv` 5 kWh, wird `p_min` aus `min(p_sell) + 0,02 €` gerechnet, sonst aus `min(p_buy) + 0,02 €`. Die `+ 0,02 €`-Marge bleibt in beiden Zweigen: im `p_sell`-Zweig hält sie `p_min` knapp über der Einspeisevergütung (PV lädt das Auto weiter), aber unter dem Netz-Einkaufspreis (Netz lädt nur bei ungewöhnlich billigen/negativen Stunden).

## 0.0.45.16

* **`WB - p_min` (`compute_wb_p_min`) berücksichtigt jetzt den Stromüberfluss-Fall** (aus der bisherigen Bubble-Logik übernommen): Ist in der letzten `output.csv` die Summe aus `GR_sum` + `PV_EV` über den gesamten Optimierungszeitraum > 5 kWh, wird `p_min` aus dem niedrigsten noch bevorstehenden **`p_sell`** + 0,02 € gerechnet statt aus `p_buy` + 0,02 € (neu: `_wb_p_min_price_column`). Die Schwelle wird bei jedem Sync anhand der aktuell gecachten `output.csv` neu ausgewertet. **Offen (auf Rückmeldung):** Richtung der `> 5`-Schwelle (`GR_sum` = Netto-Netzbezug, groß/positiv = Netzbezieher — passt das zum `p_sell`-Zweig?) und ob im `p_sell`-Zweig `+ 0,02` oder `− 0,02` korrekt ist.

## 0.0.45.15

* **Fix: eine geplante (noch nicht gestartete) PV-Überschussladen-Aktion zeigte schon "Log anzeigen" an.** Der Log-Eintrag für eine PV-Überschuss-"Auto laden"-Aktion wird jetzt erst erzeugt, sobald die Aktion tatsächlich aktiv/gestartet ist - für rein geplante zukünftige Stunden gibt es gar kein `Log`-Feld mehr, "Log anzeigen" erscheint dort also nicht mehr.

## 0.0.45.14

* **Fix: zwei "Auto laden"-Aktionen konnten gleichzeitig aktiv sein** - eine optimierer-berechnete (COMPUTED_ACTIONS_PATH) und eine unabhängige PV-Überschussladen-Fallback-Session (PV_SURPLUS_ACTIONS_PATH), die bisher bewusst nichts voneinander wussten. Will die Fallback-Session jetzt eine neue Session eröffnen, während bereits eine reguläre (nicht schon selbst PV-Überschuss-markierte) Optimierer-Aktion aktiv läuft, wird diese stattdessen nur in der Buchführung beendet und als "in PV-Überschussladen (Fallback) umgewandelt" vermerkt - die Wallbox lädt dabei unterbrochungsfrei weiter, es existiert danach nur noch der eine, von der Fallback-Session verwaltete Eintrag. Zusätzlich abgesichert gegen zwei Nachbearbeitungspfade, die die umgewandelte Aktion sonst fälschlich ein zweites Mal (und damit die Wallbox real) gestoppt hätten.

## 0.0.45.13

* **Fix: "Auto laden"-Aktionen zeigten einen falschen Ladestand an (z.B. "von 1 % auf 1 %" statt korrekt "von 51 % auf 60 %").** Der Optimierer liefert `SOC_EV` als Bruch (0..1), nicht wie fälschlich angenommen schon in Prozent (0..100) - anders als `SOC_B` bei der Batterie, das tatsächlich schon 0..100-skaliert ist. Über die reine Anzeige hinaus hatte das einen echten Funktionsfehler zur Folge: die "Limit PV-Überschussladen"-Kappung (`evSocMaxPvSurplus`, in Prozent eingegeben) verglich einen Bruch gegen einen Prozentwert und griff dadurch nie - der Ladestand konnte beim PV-Überschussladen also nie auf dem eingestellten Maximum gedeckelt werden. Gefunden und verifiziert anhand echter Live-Daten des Nutzers.

## 0.0.45.12

* **Sprungmarken-Leiste: "Benachrichtigungen" ergänzt.** Die Chip-Reihe auf der Konfigurationsseite scrollt jetzt auch zum Benachrichtigungen-Abschnitt - ohne Status-Icon, da es dafür kein Konfigurations-Vollständigkeits-/Fehlerkonzept gibt.

## 0.0.45.11

* **"Sonstiger Verbraucher": zwei neue Konfigurationsfelder.** Im Abschnitt „Sonstiger Verbraucher" gibt es jetzt „Strompreis-Grenze (Ein-/Ausschalten)" (Cent/kWh) und „Leistung des Geräts" (kW), dazu einen Erklärtext am Abschnitt. Beide gehen als staticConfig (`OD - Price Threshold` / `OD - Power`) an die Site → Optimierer-Spalten `OD_running_hours` (der Julia-Optimierer teilt selbst durch 100) bzw. `otherDevice_P`. Ohne beide Werte nimmt das Gerät nicht an der Optimierung teil (leere Felder werden nicht mitgeschickt). Braucht das zugehörige Server-Deployment (shyft 0.46.14.0), das die zwei Felder aus der Site liest.

## 0.0.45.10

* **Neue Sprungmarken-Leiste auf der Konfigurationsseite.** Direkt unter der Statuskarte listet eine sticky Chip-Reihe alle Geräte (Wechselrichter, Batterie, Wärmepumpe, Auto, Wallbox, Raumtemperatur, Sonstiger Verbraucher) - ein Klick scrollt zur jeweiligen Kachel. Jedes Gerät zeigt sein eigenes grünes Häkchen (vollständig konfiguriert, keine aktive Fehlermeldung) oder rotes "!" (fehlendes Pflichtfeld oder fehlgeschlagene Aktion); noch nicht ausgewählte Geräte bleiben ohne Icon. Auf schmalen/mobilen Bildschirmen scrollt die Leiste horizontal statt eine eigene Sidebar zu brauchen.

## 0.0.45.9

* **EV-Verbrauchsprognose: `E_day` wird jetzt je Wochentag einzeln gelernt** (Mo…So statt der bisherigen zwei Gruppen {Werktag, Wochenende}). Ein Fahrprofil mit einem dominanten Fahrtag – z.B. immer donnerstags Langstrecke, sonst nur Kurzstrecke – wurde vorher verwaschen: jeder Werktag bekam denselben Mischwert. Jetzt trägt der Donnerstag seine echte Tagesfahrleistung, die ruhigen Tage ihre. Rückfallkette pro Wochentag: eigene Historie (≥ 1 Tag, recency-gewichtet) → sonst die Gruppe {Werktag bzw. Wochenende} → sonst alle Tage → sonst das Standard-Fahrprofil.

## 0.0.45.8

* `repository.yaml` maintainer auf `Shyft Power <info@shyft-power.com>` (statt privater Adresse).

## 0.0.45.7

* Repo unter der Organisation `shyft-power-com` (statt `anselmhuewe`), Repo-Name jetzt `shyft-addon`. Alle GitHub-URLs im Repo nachgezogen: „Add repository"-Badge in der `README.md` (zeigte noch auf das ganz alte `ehmkah/ha-shyft-addon`), die `source_url`/`blueprint_url` der beiden Blueprints, `repository.yaml` (`url` + `maintainer`) und der Paketname in `shyft-addon/package.json`. Keine funktionale Änderung am Add-on.

## 0.0.45.6

* **Neu: `hw_soc_min` wird jetzt an shyft-power übermittelt** - die Untergrenze der Warmwasser-Solltemperatur, automatisch aus dem Minimum der letzten 12 Stunden der "Warmwasser: Solltemperatur"-Historie abgeleitet (kein zusätzliches Eingabefeld nötig). Sicherheitsnetz gegen ein Hochschaukeln: eine frische Berechnung wird nur übernommen, solange kein fehlgeschlagenes Zurücksetzen einer "Warmwasser"-Aktion als aktives Problem gemeldet ist - andernfalls bleibt der zuletzt bekannte Wert bestehen. Server-seitig (Bubble/Optimierer) muss dieses neue Feld zusätzlich ausgewertet werden.
* **Fix: Das Zurücksetzen der Solltemperatur am Ende einer "Warmwasser"-Aktion zielt jetzt auf `hw_soc_min`**, nicht mehr auf den unmittelbar vor dieser einen Aktion gemessenen Live-Wert. Das schließt eine Lücke: war jener Wert selbst schon (durch ein vorher fehlgeschlagenes Zurücksetzen) erhöht, hätte sich die Solltemperatur über mehrere Zyklen hinweg immer weiter aufschaukeln können. Fällt nur auf den alten Mechanismus zurück, solange `hw_soc_min` noch nicht berechnet werden konnte.
* **Warmwasser-Test in der Konfiguration konsolidiert:** aus den zwei getrennten Buttons ("Test: Warmwasserbereitung" und "Test: Solltemperatur (+5 °C)") wird ein einziger "Test: Warmwasserbereitung" - erhöht die Solltemperatur testweise um 5 °C, löst die Aktivierung aus, wartet bis zu 90s darauf, dass "Warmwasser gerade erwärmt? An/Aus" auf An springt, und setzt die Solltemperatur danach zurück. Die Statusanzeige zeigt jetzt ebenfalls "Warmwasser gerade erwärmt?" statt des davon unabhängigen "Warmwassermodus aktiviert?"-Sensors.

## 0.0.45.5

* **EV-Verbrauchsprognose: kWh werden jetzt ausschließlich auf Stunden mit prognostiziertem Zustand „unterwegs" verteilt.** Bisher ging der Verbrauch auf alle Stunden mit `P(abwesend) > 0.5` – dadurch konnte er auch auf Stunden landen, deren wahrscheinlichster Zustand „eingesteckt" oder „steht" war (in der Liste als solche beschriftet, aber mit kWh > 0 daneben). Jetzt: eingesteckt / steht / unterwegs sind drei exklusive Zustände (je Stunde der größte der drei Wahrscheinlichkeiten), und Verbrauch entsteht nur, wenn „unterwegs" gewinnt – gewichtet nach `P(unterwegs)`. Ein eingestecktes oder stehendes Auto hat damit garantiert 0 kWh. Chart-Balken, Verbrauchsliste und Zuteilung nutzen dieselbe Bruch-Entscheidung (bei Gleichstand gewinnt „unterwegs").
* **`/dashboard/car-presence-forecast` liefert zusätzlich `state` (pro Stunde), `dEvKwh` und `evUsageH`** – damit die Prognose 1:1 gegen die tatsächliche Optimierer-`input.csv` geprüft werden kann.

## 0.0.45.4

* **EV-Verbrauchsprognose-Notnagel: die 3-Stunden-Sperre (0.0.45.3) zurückgerollt.** Stattdessen schiebt der Notnagel den Tages-`E_day` eines Tages ohne prognostizierte Abwesenheit jetzt auf die **letzte Stunde des Optimierungszeitraums** – dort verzerrt ein erfundener Verbrauch die Optimierung am wenigsten (maximaler Vorlauf, die Stunde wird längst durch frische Daten ersetzt, bevor sie eintritt). Mehrere solche Tage summieren sich dort auf. (Die Pufferstunde jenseits des Optimierungszeitraums bleibt frei.)

## 0.0.45.3

* **EV-Verbrauchsprognose: der Notnagel für Tage ohne prognostizierte Abwesenheit legt keine simulierte Fahrt mehr in die nächsten 3 Stunden.** So nah am Jetzt ist der Auto-Zustand faktisch bekannt (die aktuelle Stunde sowieso) - dort einen Verbrauch zu erfinden, nur um die Tagessumme zu treffen, war schlicht falsch. Bleibt für den (dann sehr kurzen) Rest-Tag keine Stunde übrig, wird er gar nicht mehr bestückt. (Teilkorrektur - die weitergehende Umstellung der Zuteilung auf tatsächlich als "unterwegs" prognostizierte Stunden folgt separat.)

## 0.0.45.2

* **Fix: Autarkiegrad im Einsatzplan konnte weit über 100 % anzeigen** (z.B. 243 %) und schwankte zwischen zwei Optimierungsläufen extrem. Ursache: eingespeister Strom (negativer Netto-`GR_sum`) wurde gegen den Bezug gegengerechnet und landete so im Zähler. Jetzt zählt für die Autarkie nur noch der pro Stunde tatsächlich **eingekaufte** Netzstrom (Einspeise-Stunden auf 0 gesetzt, keine Verrechnung mit Bezug) – der Wert liegt damit von Natur aus zwischen 0 % und 100 %.

## 0.0.45.1

* **Verbrauchsprognose fürs Auto grundlegend überarbeitet – konsistent mit der Anwesenheitsprognose.** Bisher wurde der erwartete Tagesverbrauch als „P(fahren) × Ø-Verbrauch" über *alle* Stunden verschmiert (plus eine Nachkorrektur nur für datenarme Stunden). Dadurch konnte der prognostizierte Ladestand über Tage abrutschen, obwohl die Anwesenheitsprognose „überwiegend eingesteckt" zeigte. Jetzt zweistufig: (1) Anwesenheit prognostizieren, (2) die historische Tagesfahrleistung **vollständig auf die für den Tag prognostizierten Abwesenheitsstunden** verteilen. Die Tagessumme der Prognose entspricht damit per Konstruktion der historischen Tagesfahrleistung, und die stündlichen kWh-Werte finden sich **1:1** in der `d_ev_kwh`-Spalte der Optimierer-Eingabe wieder (`ev_usage_h` ist jetzt exakt die Stundenmenge mit Verbrauch > 0).
* **Werktag und Wochenende werden getrennt gelernt** (eigener recency-gewichteter Tagesdurchschnitt je Gruppe). Vampire-/Standzeit-Verbrauch wird bewusst vernachlässigt – klein gegenüber echten Fahrten und macht die Prognose verständlicher.
* **Recency-Gewichtung:** alle aus dem Anwesenheits-Log gelernten Größen (Markov-Raten, Fahranteil, Tagesfahrleistung) gewichten neuere Beobachtungen stärker – eine ~30 Tage alte Beobachtung zählt halb so viel wie eine aktuelle. Außerdem genügt jetzt **eine** Beobachtung für einen (Wochentag, Stunde)-Bucket, um sie statt des groben Fallbacks zu nutzen; der Fallback greift nur noch bei gar keiner Beobachtung.
* **Neues Feld „Ø Fahrleistung (km/Tag)"** (Abschnitt Auto, Standard 50): Startwert für die Verbrauchsprognose, solange keine eigene Fahrhistorie vorliegt. Ohne Historie greift ein festes Default-Profil (an Werktagen je 25 km um 7–8 und 17–18 Uhr, am Wochenende 50 km um 15–18 Uhr, km→kWh über den Verbrauchswert). Ein Hinweis unter der Prognose weist darauf hin und verschwindet (samt der `~`-Markierungen) automatisch, sobald genug echte Fahrtage vorliegen.
* **Fix: das „Verbrauchsprognose (48h)"-Aufklapp-Element überlappte die Chart-Beschriftung und ließ sich nicht anklicken** – ein negativer oberer Außenabstand zog es unter das darüberliegende Chart-SVG.

## 0.0.45.0

* **"Zu den Einstellungen"-Link scrollt jetzt bis zum konkret betroffenen Sensor-/Steuerungsfeld**, nicht nur zur Geraetekachel - liegt das Feld bei einer langen Kachel nach dem gewohnten Scrollen zur Kachel immer noch außerhalb des sichtbaren Bereichs, wird zusätzlich (nur so weit wie nötig) bis dorthin nachgescrollt.
* **Sensoren/Steuerungsfelder, die gerade eine Fehlermeldung auslösen (fehlgeschlagene Aktion oder fehlendes Pflichtfeld), werden jetzt rot umrandet.**

## 0.0.44.99

* **PV-Überschussladen (Fallback): Ladeleistung auf die tatsächlich am Wechselrichter gemessene PV-Leistung gedeckelt.** Bisher richtete sich das Ziel beim Starten und beim Erhöhen ausschließlich nach dem Netz-Sensor - physikalisch kann die Ladeleistung aber nie höher liegen als die aktuell erzeugte PV-Leistung. Ist ein PV-Erzeugungssensor zugeordnet, gilt diese Grenze jetzt zusätzlich zur Wallbox-Obergrenze (die jeweils engere gewinnt); ohne zugeordneten Sensor bleibt das Verhalten unverändert.

## 0.0.44.98

* **PV-Überschussladen-Regelung: Sperrfrist zwischen automatischen Ziel-Anpassungen von 5 auf 2 Minuten verkürzt.** Zusätzlich gilt jetzt: eine automatische Erhöhung wird nur noch angewendet, wenn sich der Netz-Sensor seit der letzten Erhöhung tatsächlich spürbar verändert hat (mind. 0,1 kW) - reine verstrichene Zeit ohne echte neue Messung reicht nicht mehr aus. Verhindert, dass mehrere schnell aufeinanderfolgende Ticks noch auf derselben (von Wallbox/Auto noch gar nicht umgesetzten) Messung aufbauen. Der Absenk-Zweig ist davon bewusst ausgenommen, da er durch Prozentsatz und feste Untergrenze bereits selbstbegrenzend ist.

## 0.0.44.97

* **Neue Wärmepumpen-Konfiguration "Warmwasser: Solltemperatur (°C)".** Die "Warmwasser"-Aktion berechnet längst einen Zielwert (die vom Optimierer prognostizierte Warmwassertemperatur), der bisher nirgends an ein Gerät ging - die Aktivierung löste nur den festen "einmalig aufheizen"-Befehl aus, ohne Zieltemperatur. Ist jetzt eine `number`- oder `climate`-Entität hinterlegt, wird sie zu Beginn der "Warmwasser"-Aktion auf den berechneten Zielwert gesetzt (mit Schreib-/Lese-Verifikation und Wiederholung) und beim Beenden der Aktion wieder auf den Wert zurückgesetzt, der unmittelbar davor an ihr eingestellt war. Der Ausgangswert wird an der Aktion selbst gemerkt und übersteht damit einen Addon-Neustart zwischen Start und Ende.
* **Neuer Test-Button "Test: Solltemperatur (+5 °C)"** im Warmwasser-Abschnitt: erhöht den aktuell gelesenen Sollwert testweise um 5 °C, löst danach dieselbe Warmwasserbereitung wie eine echte Aktion aus und gilt nur als erfolgreich, wenn beides geklappt hat. Der Sollwert wird nach 3 Minuten automatisch im Hintergrund zurückgesetzt.

## 0.0.44.96

* **Fix: PV-Überschussladen (Fallback) eskalierte innerhalb weniger Minuten bis zur Wallbox-Obergrenze**, obwohl real gar keine so große PV-Spitze vorlag. Jede Ziel-Anpassung reagierte bisher sofort auf den Netz-Sensor - Wallbox und Auto brauchen nach einer Änderung aber selbst einige Sekunden bis Minuten, um die tatsächlich bezogene Leistung anzuheben. Feuerte in dieser Zeit ein weiterer Live-Tick (was bei schwankendem PV-Ertrag alle paar Sekunden passieren kann), sah dieser denselben, noch nicht abgebauten Überschuss erneut und legte wieder oben drauf - Schritt für Schritt bis zum Anschlag. Automatische Anpassungen einer laufenden Session sind jetzt auf höchstens eine pro 5 Minuten begrenzt, damit Wallbox/Auto Zeit zum Nachziehen bekommen, bevor der nächste Schritt berechnet wird. Das dürfte auch erklären, warum die Easee-App/-Integration kurz nach Ladestart wiederholt auf "Warten auf Genehmigung" zurücksprang: jede zu schnell wiederholte Start-Anfrage an dieselbe Automation unterbricht vermutlich die laufende Freigabe-Verhandlung des Ladevorgangs.

## 0.0.44.95

* **Fix: der 30-Sekunden-Hintergrund-Refresh des Dashboards liess die ganze Seite sichtbar "neu laden".** Jedes Chart blitzte auf und die Scrollposition sprang zurück, weil `loadDashboard()` bei jedem Refresh die komplette Sektion abgerissen und neu aufgebaut hat. Ersetzt jetzt nur noch das jeweils betroffene Widget an seinem bestehenden Platz - Struktur, Reihenfolge und Scrollposition bleiben dabei unverändert, nur die Werte in den Charts/der EV-Prognose aktualisieren sich.
* **Fix: PV-Überschussladen (Fallback) konnte mehrfach pro Minute starten/stoppen.** Der Start einer neuen Ladesession prüfte den Heimspeicher-Ladestand nicht - eine Session, die gerade wegen gefallenem Speicher-SOC beendet wurde, konnte Sekunden später sofort neu starten, sobald der Netz-Sensor kurz erneut eine Einspeisung meldete. Ein Start ist jetzt nur noch möglich, wenn der Speicher (falls vorhanden) tatsächlich über der Abbruchschwelle liegt, und zusätzlich erst nach einer kurzen Sperrfrist seit dem letzten Ende - außer die vorherige Session ist regulär zur vollen Stunde ausgelaufen, dann läuft die nächste bei fortbestehendem Überschuss nahtlos weiter.
* **"(Fallback, X kW)" beim PV-Überschussladen entfernt** - stand ohne weitere Erklärung in der Aktionsliste und ist für die Anzeige nicht relevant.

## 0.0.44.94

* **Fix: Anwesenheitsprognose blieb auch bei historisch geringer Fahrleistung nicht überwiegend "eingesteckt".** Die Fallback-Logik (ohne genug Daten für die konkrete Wochentag/Stunde-Kombination) nutzte bisher symmetrisch 90%/10%-Übergangsraten - das lässt die Prognose über mehrere Stunden hinweg unweigerlich Richtung 50/50 abdriften, egal wie oft das Auto historisch tatsächlich eingesteckt war. Die beiden Raten werden jetzt so berechnet, dass sich die Prognose langfristig dem tatsächlichen historischen Anteil verbundener Stunden annähert (z.B. ~95%, wenn das Auto nur selten fährt), kurzfristig aber weiterhin stark am aktuellen Zustand festhält.

## 0.0.44.93

* **Fix: die Problem-Statuskarte auf der Konfigurationsseite zählte falsch** - ihre Überschrift ("3 Probleme erfordern deine Aufmerksamkeit") zählte nur die Laufzeit-Probleme aus `/system-health`, während direkt darunter unbeschriftet noch weitere Konfigurations-Warnungen standen, die nirgends mitgezählt wurden. Das widersprach der Summe im Hinweis-Banner auf dem Dashboard, der beide Quellen schon immer zusammenzählte. Beide Listen laufen jetzt unter einer gemeinsamen Überschrift mit der korrekten Gesamtzahl.
* **Fix: der "X Probleme erfordern deine Aufmerksamkeit"-Hinweis auf dem Dashboard verschwand beim Herunterscrollen** unter der Navigationsleiste. Bleibt jetzt sticky direkt darunter sichtbar.
* **Fix: der Pfeil im selben Hinweis war kaum sichtbar und schwebte weit vom Text entfernt** (rechtsbündig statt direkt dahinter). Sitzt jetzt direkt hinter dem Text, in dessen Schriftfarbe, etwas größer und fett für bessere Sichtbarkeit.
* **Fix: ein Klick auf "zu den Einstellungen" scrollte zu weit herunter** und versteckte die Überschrift der Gerätekachel unter der sticky Navigationsleiste. Hält jetzt mit etwas Rand darunter an.

## 0.0.44.92

* **Fix: PV-Prognose-Chart zeigte für die frühen Morgenstunden eine Lücke statt einer Linie.** Bekommt der Prognose-Snapshot sein erstes Update erst nach 0 Uhr (z.B. nach einem Neustart), gibt es für die Stunden davor im Snapshot technisch nie eine echte Prognose. Anders als beim Snapshot liefert open-meteo bei jedem Abruf aber auch mehrere Tage rückwirkend Wetterdaten - der Chart rekonstruiert fehlende frühe Stunden jetzt direkt aus dem aktuellen Wetter-Cache (dieselbe Formel/Kalibrierung wie sonst), also mit dem echten tageszeitabhängigen Verlauf statt einer künstlich konstanten Linie.
* **Fix: Dashboard-Charts (Strompreis, PV-Leistung, Raumtemperatur, ...) aktualisierten sich nie von selbst.** `loadDashboard()` lief bisher nur einmal beim Öffnen der Seite - in einem lange offenen Browser-Tab (das Addon läuft dauerhaft als HA-Ingress-Panel) zeigten die Charts dadurch weiterhin den Datenstand vom letzten echten Seitenaufruf. Aktualisiert sich jetzt wie die übrigen Dashboard-Kacheln alle 30 Sekunden von selbst.
* **Fix: Verbrauchsprognose fürs Auto stand nach der Zweispaltigkeit der Dashboard-Charts unter beiden Spalten statt gezielt unter "Ladestand Auto".** Ist jetzt fest in dessen Chart-Kachel verschachtelt.
* **Anwesenheitsprognose: die 48 Werte in der aufklappbaren Verbrauchsprognose-Liste sind jetzt farblich unterlegt** (grün/grau/rot, dieselbe Farbe wie im Anwesenheits-Balken darüber) und nennen explizit den wahrscheinlichsten Zustand der Stunde (eingesteckt/steht/unterwegs) - beide Ansichten nutzen jetzt dieselbe Klassifizierungslogik, können sich also nicht mehr widersprechen.

## 0.0.44.91

* **Fix: Gerätesteuerung scrollte nur beim allerersten Seitenaufruf zur aktiven Aktion, nicht bei jedem Tab-Wechsel.** Da das Addon als dauerhaftes HA-Ingress-Panel läuft, passiert ein "echter" Seitenaufruf praktisch nie mehr - jetzt scrollt jeder Klick auf "Gerätesteuerung" erneut zur laufenden Aktion.
* **Anwesenheitsprognose: neue Überschrift + Erklärung** ("mindestens drei Beobachtungen für den Wochentag, sonst Rückfall auf Standardprofil") über dem Chart auf dem Dashboard.
* **Fix: Anwesenheitsprognose sagte "abwesend" voraus, obwohl das Auto gerade eingesteckt lädt.** Ohne genug historische Daten für die konkrete (Wochentag, Stunde)-Kombination fiel die Vorhersage bisher auf den reinen Tagesdurchschnitt zurück und ignorierte dabei den aktuellen Zustand komplett. Neuer Fallback: ohne abweichende starke Historie bleibt der aktuelle Zustand mit ~90 % Wahrscheinlichkeit auch die nächste Stunde bestehen (eingesteckt bleibt eingesteckt, abwesend bleibt abwesend).
* **Fix: Verbrauchsprognose fürs Auto überschätzte die tägliche Fahrleistung teils massiv** (z.B. ~200 km statt realer ~30 km/Tag), weil ein möglicherweise verrauschter Pro-Stunde-Durchschnitt unabhängig auf jede Stunde mit Fahrwahrscheinlichkeit angewendet wurde und sich über mehrere Stunden am Tag aufaddierte. Die Fallback-Prognose verteilt die historische durchschnittliche Tagesleistung jetzt proportional zur stündlichen Fahrwahrscheinlichkeit auf den jeweiligen Kalendertag - die Tagessumme entspricht damit wieder der historischen Realität.
* **Mobile: Tooltip-Blasen (info-"?") laufen nicht mehr über den Bildschirmrand hinaus** - zentriert jetzt am Icon statt links ausgerichtet, mit engerer Breite auf schmalen Bildschirmen.
* **Konfiguration: mehr Abstand zwischen Toggle-Schaltern und ihrem Info-"?"** bei den Batterie-Aktionstypen.
* **Neuer Hinweis auf dem Dashboard**: "X Probleme erfordern deine Aufmerksamkeit →" direkt unter der Navigation, sobald auf der Konfigurationsseite etwas ansteht - ein Klick springt direkt dorthin.
* **Neue Konfigurations-Warnung**: ein Gerät wird jetzt als "noch nicht vollständig konfiguriert" gemeldet, wenn eines seiner Pflicht-Sensor- oder Steuerungsfelder leer ist (variantenbewusst: berücksichtigt pro Aktionstyp, ob "Direkte Entitäts-Steuerung" oder "HA-Automation" gewählt ist). Ausgenommen als optional: Wärmepumpen-Leistung, Raumtemperatur-Sensor, §14a und PV-Einspeisung begrenzen.
* **Batterie-Steuerung bekommt "Testen"-Buttons** (bisher nur bei anderen Aktionstypen vorhanden): steuert bei "Direkte Entitäts-Steuerung" wirklich das Gerät an, zeigt die aktuellen Werte der betroffenen Entitäten sowie grünen Haken/rotes Ausrufezeichen bei Erfolg/Fehlschlag. Ein erfolgreicher Test gibt eine zuvor gemeldete "Aktion konnte nicht … werden"-Fehlermeldung wieder frei, ohne auf den nächsten echten (erfolgreichen) Optimierer-Lauf warten zu müssen.
* **Fehlgeschlagene Aktionen zeigen jetzt einen Link "zu den Einstellungen"**, der direkt zur betroffenen Gerätekachel scrollt und sie aufklappt.

## 0.0.44.90

* **Dashboard-Charts zeigen jetzt einen Punkt auf der Linie an der gerade ausgewählten Stunde**, synchron mit dem Tooltip - vor allem fürs Touch-Swipen auf dem Handy gedacht: der Finger verdeckt die berührte Stelle selbst, ohne diesen Punkt war dort nicht erkennbar, welche Stunde man gerade trifft.

## 0.0.44.89

* **Fix: Dashboard-Charts zeigten als erste Stunde noch den Stand des letzten Cache-Schreibens, statt zur aktuellen Stunde vorzurücken**, solange keine neue Optimierung ankam (z.B. um 8:56 Uhr begannen die Charts noch bei 7:00 statt bei 8:00). `/dashboard/chart-data` schneidet jetzt bei jedem Abruf bereits vergangene volle Stunden vom Anfang der Zeitreihen ab, unabhängig davon, wann die zugrunde liegenden Daten zuletzt aktualisiert wurden.

## 0.0.44.88

* **Fix: "PV-Überschuss"-Klassifizierung für "Auto laden" konnte fälschlich zutreffen, obwohl der Ladestrom überwiegend aus dem Netz kam.** Bisher wurde eine Stunde als PV-Überschuss gewertet, wenn laut Optimierer kaum Netzeinspeisung stattfand (`PV_GR`) UND die Batterie nicht ins Auto entlud (`B_EV`) - beides kann aber auch aus anderen Gründen niedrig sein (z.B. kaum PV vorhanden UND eine parallele "Batterie nicht entladen"-Aktion), ohne dass tatsächlich PV-Überschuss vorliegt. Neue, direkte dritte Bedingung: `GR_EV` (Netzstrom, der laut Optimierer direkt ans Auto geht) muss ebenfalls niedrig sein. Am konkreten Fall vom 04.09. (`GR_EV` ≈ 10 kW) hätte das die fehlerhafte Klassifizierung verhindert.

## 0.0.44.87

* **Fix: PV-Überschussladen ("Auto laden") wurde bisher nur EINMAL beim Start korrigiert und blieb dann die ganze Stunde auf diesem Zielwert stehen**, egal wie sich die tatsächliche PV-Leistung währenddessen entwickelte - live per MCP nachvollzogen: eine Stunde lang konstant ca. 10,3-10,5 kW an der Wallbox, obwohl die PV-Erzeugung in derselben Zeit zwischen 0,55 und 5,06 kW schwankte (der Großteil kam also aus dem Netz, nicht aus PV-Überschuss). Die Nachkorrektur läuft jetzt wie die bestehende Fallback-Regelung alle 5 Minuten sowie sofort bei relevanten Sensoränderungen mit und gibt eine geänderte Zielleistung sofort an die Wallbox weiter.
* **Gerätesteuerung: Die Aktionsliste aktualisiert sich jetzt automatisch alle 30 Sekunden**, solange der Tab geöffnet und sichtbar ist - ein Statuswechsel (z.B. "aktiv" → "beendet" zur vollen Stunde) war bisher erst nach manuellem Neuladen der Seite sichtbar.

## 0.0.44.86

* **Fix: Aktionen mit winzigem Zeitfenster (z.B. "10:59 - 11:00") können nicht mehr entstehen.** Lief die Berechnung eines Optimierungslaufs so spät ab, dass "jetzt" schon in den letzten 10 Minuten der Stunde lag, wurde die "laufende" Aktion trotzdem mit "Date Start = jetzt" angelegt - bei allen sieben Aktionstypen (Auto laden, Warmwasser, Heizung, Verbraucher an, alle drei Batterie-Aktionen). Neue Regel: in den letzten 10 Minuten der aktuellen Stunde wird so eine Aktion nur noch angelegt, wenn sie sich auch in die nächste Stunde verlängern würde (also z.B. 8:59-10:00 bleibt erlaubt, 8:59-9:00 nicht mehr).
* **Heizung: Ist der Sensor "Heizung aktiviert?" explizit auf Aus, werden keine "Heizung Soll-Temperatur"-Aktionen mehr berechnet** (Warmwasser bleibt davon unberührt). Der Raumtemperatur-Chart im Dashboard wird in diesem Fall passend unscharf dargestellt ("Heizung deaktiviert - keine Heizungs-Aktionen"). Ohne zugeordneten Sensor ändert sich nichts.

## 0.0.44.85

* **Gerätesteuerung: beim ersten Öffnen wird jetzt automatisch zur gerade laufenden Aktion gescrollt** (bzw. zur Mitte einer Gruppe gleichzeitig laufender Aktionen), statt dass man erst manuell zum passenden Tagesabschnitt scrollen muss - so sind bereits geplante Aktionen darüber und schon beendete darunter auf einen Blick sichtbar. Ohne aktive Aktion ändert sich nichts an der gewohnten Startposition.

## 0.0.44.84

* **Dashboard-Diagramme sind jetzt kleiner und stehen zu zweit nebeneinander** (ab ~700px Breite), statt jeweils volle Breite einzunehmen - Strompreis, Außentemperatur, PV-Leistung, Raumtemperatur, Warmwasser, Ladestand Heimspeicher und Ladestand Auto. Energiefluss-Widget, Wetter-Streifen und Einsatzplan-Karte bleiben bewusst vollbreit. Auf schmalen Bildschirmen (Handy) fällt das Layout automatisch wieder auf ein Diagramm pro Zeile zurück.

## 0.0.44.83

* **Automations- und Entitäts-Dropdowns bekommen jetzt echte Überschriften.** Ein natives `<datalist>`-Vorschlagspopup kann in keinem Browser eine Kopfzeile anzeigen - alle Felder, die aus einer HA-Automation ("HA-Automation auswählen" u.ä.) oder einer beliebigen Entität wählen lassen, zeigen ihre Vorschlagsliste deshalb jetzt über ein selbst gezeichnetes Panel mit Überschrift ("HOME-ASSISTANT-AUTOMATION" bzw. "HOME-ASSISTANT-ENTITÄT"), analog zum bestehenden Geräte-Dropdown. Die Eingabefelder selbst (freie Texteingabe, Tippen zum Filtern, "×" zum Leeren) verhalten sich unverändert.
* **Automations-Dropdowns bekommen als oberste Zeile "+ Neue Automation erstellen"** - ein Klick öffnet den Home-Assistant-Automation-Editor für eine neue Automation in einem neuen Tab, statt dass man erst manuell dorthin navigieren muss.

## 0.0.44.82

* **Batterie-Steuerung: neuer Bereich "Steuerung" bei der Batterie-Gerätekachel**, analog zum bestehenden Wallbox-Muster - für alle vier Batterie-Aktionstypen ("Batterie-Laden verschieben (PV-Überschuss)", "Batterie-Entladen verschieben", "Batterie netzladen", "Batterie-Aktion beenden") lässt sich jetzt eine "Variante" wählen: entweder eine selbst erstellte HA-Automation (wie bisher) oder direkte Entitäts-Steuerung durch das Addon selbst. Bei "Batterie netzladen"/"Batterie-Aktion beenden" kommt zusätzlich ein Dropdown für den passenden Rohwert der Batterie-Modus-Entität hinzu ("Modus 'Netzladen'" bzw. "Modus zurückstellen auf 'Eigenverbrauchsmaximierung'"), gespeist aus dem neuen Endpoint `/battery-mode-options` (Historie + aktueller Live-Wert + deklarierte `options`-Attribute der Entität, analog zu `/wallbox-connection-status-options`). Die Lade-/Entladeleistungs- und Timeout-Entitäten sind zwischen den vier Aktionstypen "gekoppelt": einmal einer Entität zugeordnet, wird sie an den anderen Stellen nur noch schreibgeschützt angezeigt statt erneut abgefragt.
* **Direkte Entitäts-Steuerung führt jetzt Schreiben+Verifikation+Retry+Benachrichtigung durch**, statt nur einmalig einen Wert zu setzen - übernimmt das Robustheits-Muster aus den bestehenden HA-Automationen des Nutzers (`automation.batterie_netzladen_shyft` u.a.): nach jedem Schreibversuch wird der tatsächliche Entitäts-Zustand gelesen und mit dem Zielwert verglichen; stimmt er nicht überein, wird alle 10 Sekunden erneut versucht, bis zu 2 Minuten lang. Bleibt danach mindestens ein Feld falsch, geht eine Push-Benachrichtigung ans konfigurierte Handy, und der Start/das Beenden der Aktion gilt als fehlgeschlagen. Die separate "Discharge Guard"-Watchdog-Automation des Nutzers (die den Entladelimit-Wert alle paar Minuten proaktiv erneut setzt) wird bewusst nicht repliziert - nur das Schreiben+Verifizieren+Retry+Melden bei einer tatsächlichen Start-/Beenden-Aktion.
* Kleinere Fixes im Zuge dessen: das Varianten-Dropdown pro Aktionstyp schaltet die zugehörigen Felder jetzt direkt per Sichtbarkeits-Umschaltung um statt über ein volles Neu-Rendern der Sektion (das wegen der asynchronen Speicherung sonst kurzzeitig den alten Stand gezeigt hätte); die Modus-Dropdowns laden ihre Optionsliste jetzt schon beim ersten Öffnen der Konfigurationsseite vollständig, statt zunächst nur den gespeicherten Wert zu zeigen.

## 0.0.44.81

* Neues Konfigurationsfeld "Max. Ladeleistung (kW)" bei der Batterie - deckelt den Zielwert von "Batterie netzladen" im Addon direkt, zusätzlich zum bereits bestehenden Live-Sensor-Cap (der jeweils niedrigere Wert gewinnt). Hintergrund: der Julia-Optimierer nimmt intern pauschal 50 % der Batteriekapazität als maximale Lade-/Entladeleistung an (`run_SHEMS.jl`), was von der tatsächlichen Gerätegrenze abweichen kann - kleine Abweichungen der Optimierung selbst sind unproblematisch, diese Deckelung ist nur ein Sicherheitsnetz im Addon.

## 0.0.44.80

* **Siebter und letzter Batterie-Aktionstyp: "Batterie-Laden verschieben (PV-Überschuss)"** (`compute_battery_charge_shift_actions`) - verhindert gezieltes Laden aus PV-Überschuss, wenn sich das nicht lohnt. Trigger, betrachtet über ein 12-Stunden-Fenster ab der jeweiligen Stunde: `SOC_B` bleibt in jeder der 12 Stunden > 25 % UND die Summe von `PV_GR` über denselben Zeitraum ist > 5 kWh. Reicht `output_csv` für eine Stunde nicht mehr für die volle 12h-Vorschau, wird sie (und jede spätere) übersprungen. `Energy (electr) = 0`, `Target Value = 0,1` (fester Signalwert, nicht 0), Subtitle "Batterie nicht laden". Damit sind alle sieben geplanten Aktionstypen umgesetzt.
* **Fix: "Batterie netzladen" deckelt den Zielwert jetzt zusätzlich sicherheitshalber auf die maximale Ladeleistung der Batterie** (Live-Sensor `battery_charge_limit_current`, nicht ein statischer Konfigurationswert, da die tatsächlich erlaubte Ladeleistung z.B. temperatur-/BMS-abhängig schwanken kann) - unabhängig von der bereits bestehenden 95%-SOC-Deckelung bei Sonnenschein.

## 0.0.44.79

* **Sechster addon-berechneter Aktionstyp: "Batterie-Entladen verschieben"** (`compute_battery_discharge_shift_actions`) - hält die Batterie diese Stunde bewusst vom Entladen ab, um den Ladestand für eine später günstigere/teurere Stunde aufzuheben. Läuft nur bei konfigurierter Batterie UND dynamischem Stromtarif (mindestens zwei unterschiedliche `p_buy`-Werte über die gesamte `input_csv`, sonst lohnt sich das Verschieben nicht - gilt für den gesamten Lauf, nicht pro Stunde). Trigger je Stunde: `(CO_B < 0,2 ODER GR_B < 0,2)` UND `GR_sum > 0` UND `SOC_B > 15 %` UND `SOC_B(diese Stunde) − SOC_B(nächste Stunde) ≤ 0,5 Prozentpunkte` UND `costs_opt > 0,1`. "Batterie netzladen" hat Vorrang (`GR_B > 0,2` blockiert diese Aktion für dieselbe Stunde). `Energy (electr)`/`Target Value` sind konstant 0, Subtitle "Ladestand bei XX %".
* `recompute_actions_from_optimizer_run` berechnet "Batterie-Entladen verschieben" jetzt vor "Batterie netzladen", damit dessen Vorrang-Check (`_discharge_shift_reserved_for_hour`) den frischen Stand aus demselben Optimierungslauf sieht statt den vom letzten Lauf.

## 0.0.44.78

* **Fünfter addon-berechneter Aktionstyp: "Batterie netzladen"** (`compute_battery_grid_charge_actions`) - läuft nur, wenn eine Batterie konfiguriert ist. Eine Aktion entsteht, wenn `GR_B > 0,2` kW. `Energy (electr) = GR_B + 0,6 × PV_B`, `Start Value = SOC_B`, `Target Value` = gerundeter Energiewert, Subtitle "Laden mit XXX kW, von YY % auf ZZ %" (ZZ = `SOC_B` der nächsten Zeile). Hat keinen Vorrang, wenn für dieselbe Stunde schon "Batterie-Entladen verschieben" reserviert ist (folgt als nächster Aktionstyp) - Name/ID-Präfix sind dafür schon reserviert. In Stunden mit vorhergesagtem Sonnenschein (`PV_sum_44 > 0`) wird auf 95 % SOC gedeckelt: liegt der aktuelle `SOC_B` schon darüber, entfällt die Aktion für diese Stunde; sonst wird der Zielwert über die konfigurierte Batteriekapazität (`batteryCapacityKwh`) so reduziert, dass die Ladung genau bei 95 % endet.
* **`_reconcile_computed_actions` unterstützt jetzt `replace_running=True`** - anders als die anderen vier Aktionstypen (die die laufende Stunde nur im Zielwert aktualisieren) wird "Batterie netzladen" bei jeder neuen Optimierung wirklich beendet und durch die frisch berechnete Aktion abgelöst, auch für die gerade laufende Stunde. Verwendet dieselbe `"_id"` (an den Stundenbeginn gebunden), entfernt sie aber aus `startedShyftActionIds`, damit `process_shyft_actions` die Ablösung nicht fälschlich als "schon gestartet" überspringt.

## 0.0.44.77

* **"Details einblenden"-Button unter jeder eingeklappten Gerätekachel** (Konfiguration) - der Aufklapp-Pfeil allein war zu unauffällig, um als Einblenden-Aktion gefunden zu werden. Ausblenden bleibt weiterhin Aufgabe des Pfeils.
* **Geräte-Dropdown bekommt eine Überschrift** ("GERÄT"), darunter weiterhin zuerst "Demo-Gerät", dann sichtbar abgetrennt die echte, aus Home Assistant stammende Geräteliste.

## 0.0.44.76

* **Fix: der Nacht-Fallback von 0.0.44.75 war selbst fehlerhaft.** Er hat bei fehlenden Events den *letzten bekannten* PV-Leistungswert vorwärts fortgeführt (`_forward_fill_hourly`, eigentlich für Zustände wie Wallbox-Status/SOC gedacht, die sich zwischen Events wirklich nicht ändern) - für eine Leistungsmessung ergab das Unsinn: ein zuletzt positiver Wert vor Verstummen des Sensors wäre stundenlang als "immer noch produziert" weitergeschrieben worden. Jede Stunde ohne echten Messwert wird jetzt direkt auf 0 gesetzt, nicht auf den letzten Zustand.

## 0.0.44.75

* PV-Leistung-Chart: Y-Achse beginnt jetzt fest bei 0 statt durch das generische 10%-Padding leicht ins Negative zu rutschen (PV-Leistung kann nie negativ sein).
* **Fix: Ist-Werte-Kurve zeigte nachts eine Lücke statt 0 kW.** Meldet der PV-Sensor nachts gar keine neuen Events (Wechselrichter schläft, statt weiter "0" zu senden), blieb die Stunde bisher komplett leer. Neuer Fallback: fehlt für eine Stunde ein echter (gemittelter) Messwert, wird jetzt der letzte bekannte Zustand von vor Mitternacht vorwärts gefüllt (`_forward_fill_hourly`, wie schon beim Anwesenheits-Backfill) - aber nur, wenn dieser letzte Zustand selbst eine echte Zahl war (kein geratener Wert, wenn der Sensor zuletzt "unavailable" war).

## 0.0.44.74

* **EV-Ladestand-Umrechnung (0.0.44.72) ist jetzt einheitengesteuert statt größenbasiert.** Bisher wurde `EV - SOC` durch 100 geteilt, wenn der Wert `> 1` war - dabei ist `1` mehrdeutig (1 % vs. 100 %). Jetzt entscheidet die von Home Assistant gemeldete Einheit: meldet der Sensor `"%"`, wird durch 100 geteilt; liefert er den Wert bereits als Bruch (keine oder andere Einheit), bleibt er unangetastet. Meldet ein Prozent-Sensor gar keine Einheit, wird nicht umgerechnet - dann ist die Sensor-Konfiguration in HA zu korrigieren.

## 0.0.44.73

* **PV-Prognose-Aufzeichnung ist jetzt rollierend statt einmalig eingefroren.** `_maybe_freeze_pv_forecast_snapshot` schreibt für heute noch bevorstehende Stunden bei jedem Sync (stündlich, `sync_dashboard_chart_data`) die jeweils aktuellste Prognose fort - erst sobald eine Stunde tatsächlich eingetreten ist, friert ihr Wert endgültig ein ("letzte Prognose vor Eintritt der Stunde"). Vorher wurde die gesamte Tagesprognose beim ersten Sync des Tages ein für alle Mal eingefroren.
* **open-meteo-Rohdaten werden jetzt fortlaufend geloggt** (`/data/weather_forecast_log.jsonl`, eine Zeile pro Abruf alle 3h, 30 Tage Historie, automatisch bereinigt) - für eine spätere Prognose-vs-Ist-Analyse, ohne aus späteren Abrufen zurückrechnen zu müssen. Zusätzlich wird jetzt auch `cloud_cover` mit abgefragt (bisher nur `global_tilted_irradiance`/`temperature_2m`/`weather_code`) - fließt nicht in die kW-Prognose ein, hilft aber zu unterscheiden, ob eine falsche Prognose an falsch vorhergesagter Bewölkung lag oder daran, dass die Strahlung selbst bei richtig erkannter Bewölkung zu hoch berechnet wurde.

## 0.0.44.72

* **Fix: EV-Ladestand wird jetzt als Bruch 0..1 an die Site geschickt statt als Prozentzahl.** Der Julia-Optimierer verrechnet `ev_soc_0` als `SOC_ev_0 * ev_b_size` zu kWh (ohne eigenes `/100`). Ein HA-SoC-Sensor mit z.B. `79` (%) ergab so `SOC_EV[1] = 79 * 90 = 7110 kWh` und verletzte die harte Nebenbedingung `SOC_EV[h] <= ev.soc_max`, sobald das Auto Fahrten hat (`ev_usage_h` nicht leer) → Modell unlösbar → alle Optimierer-Ausgaben `NaN` (`optimizer output column 'profits_net_opt' has non-numeric value 'NaN'`). `collect_live_values` teilt `EV - SOC` jetzt durch 100 (Guard auf `> 1`). Der Hausspeicher-Ladestand `B - SOC` bleibt bewusst Prozent - dessen Server-Spalte heißt `SOC_b_0_percent` und wird erst im Optimierer geteilt. Kein Server-Deployment nötig (die serverseitige Normalisierung 0.46.12.0 wurde zugunsten dieser Addon-Lösung zurückgenommen).

## 0.0.44.71

* **Fehlerhinweis auf der Konfigurationsseite, wenn der Innenraumtemperatur-Sensor veraltet ist.** Aktualisiert sich der zugeordnete Sensor länger als 1 Stunde nicht, erscheint auf der Fehler-/Statuskarte `sensor_stale:<entity_id>` mit Angabe, seit wann. shyft-power rechnet solange mit der Prognose des letzten Laufs bzw. der gewünschten Mindest-Raumtemperatur statt mit dem (eingefrorenen) Messwert. Der Hinweis verschwindet automatisch, sobald der Sensor wieder aktuelle Werte liefert. (`_note_indoor_temp_staleness` in `compute_ti0_field`.)
* **Fix: Dropdown-/Zahlenfeld-Defaults auf der Konfigurationsseite griffen nicht, wenn man das Feld nie angefasst hat.** `buildConfigSelectField`/`buildConfigNumberField` schrieben den sichtbaren Default erst beim ersten `change`-Event in `configData` - ein nie geändertes Feld wurde beim Speichern als `null` persistiert. Betraf konkret `evSocNormal` (Mindestladestand Auto): stand dauerhaft auf `null`, dadurch sendete das Add-on `EV - SOC Normal` gar nicht und der Optimierer rechnete mit `ev_soc_norm = 0` statt der vorgesehenen 10 %. Der effektive Wert wird jetzt schon beim Aufbau des Feldes festgehalten.

## 0.0.44.70

* Konfigurationsseite: eingeklappte Geräte-Kacheln zeigen jetzt nur noch die Überschriftenzeile (Titel + Pfeil) - der Geräte-Dropdown blendet sich mit ein/aus statt immer sichtbar zu bleiben.

## 0.0.44.69

* Wetter-Streifen auf dem Dashboard scrollte horizontal, obwohl ohnehin nur ein Teil der Kacheln zu sehen war. Zeigt jetzt nur noch so viele Kacheln, wie ohne Scrollen in die Bildschirmbreite passen (`trimWeatherStripToFit` misst nach dem Einhängen real nach und entfernt überzählige Kacheln, statt die Anzahl anhand von Schriftgröße/em zu schätzen).

## 0.0.44.68

* **Neues Konfigurationsfeld "Gewünschte Raumtemperatur (mindestens)"** (Wärmepumpen-Abschnitt, über "Heizungspuffer") - Dropdown mit ganzen Grad von 18-24 °C, Default 21 °C. Das ist `t_min` für die Optimierung: die Innentemperatur wird immer mindestens auf diesem Wert gehalten (und höchstens den Heizungspuffer darüber). Geht als `HP - Heating Target Temp (min)` in die staticConfig; der Server bevorzugt es vor dem bisherigen sensor-/Default-Wert (20 °C).
* **T_i_0 wird jetzt addon-seitig aufbereitet** und als neues liveValue `HP - Temp Indoor T_i_0` an die Site geschrieben (der Rohwert `HP - Temp Indoor measured` bleibt unverändert für Anzeige/Debug erhalten). Die Abweichung der gemessenen Innentemperatur von `t_min` wird durch 10 gedämpft und auf `[t_min, t_min + Heizungspuffer]` geklemmt. Hintergrund: ein Rohwert an oder über der Puffer-Obergrenze nagelt die in Julia auf `T_i[1]` fixierte Starttemperatur ohne Spielraum an eine harte Schranke - das Modell wird dann unlösbar und liefert eine reine `NaN`-Ausgabe, an der der ganze Lauf scheitert ("Character N is neither a decimal digit…").
  * **Fallback**, wenn der Innentemperatur-Sensor fehlt, nicht zugeordnet oder älter als 1 h ist: die vom letzten Lauf für die aktuelle Stunde prognostizierte `T_i` aus der letzten `output.csv` (auf den Rohwert zurückgerechnet und durch dieselbe Klemm-/Dämpfungs-Pipeline geschickt). Gibt es keine brauchbare vorherige `output.csv`, wird `t_min` gesendet.
* Erfordert das zugehörige Server-Deployment (shyft 0.46.11.0), das die beiden neuen Site-Felder liest.

## 0.0.44.67

* **Fix: Dashboard zeigte "Diagrammdaten konnten nicht geladen werden".** Ursache: der Optimierer kann für nicht (vollständig) konfigurierte Geräte/Größen `"NaN"`/`"Inf"`-Artefaktwerte in `output_csv` schreiben (z.B. bei `SOC_EV` ohne konfiguriertes Auto) - ein einziger solcher Wert, einmal in die `/dashboard/chart-data`-JSON-Antwort eingebettet, machte die **gesamte** Antwort clientseitig unparsbar (Browser-JSON lehnt `NaN`/`Infinity` strikt ab, anders als Pythons `json`-Modul, das sie anstandslos aber nicht-standardkonform ausgibt) - dann schlägt nicht nur eine Kennzahl fehl, sondern das komplette Dashboard.
  * Neue `_safe_float()`-Hilfsfunktion (Ersatz für alle `float(x or 0)`-Stellen, 27 Fundstellen) - NaN/Infinity werden wie ein fehlender Wert behandelt (Default 0.0) statt durchgereicht zu werden. Betrifft sowohl die Dashboard-Chart-Daten als auch alle vier Aktionsberechnungen (Auto laden, Warmwasser, Heizung, Verbraucher an), die potenziell dieselben Optimierer-Artefakte lesen.

## 0.0.44.66

* "Maximaler Ladestand (PV-Überschuss)" umbenannt in "Limit PV-Überschussladen", Platzhalter jetzt "z.B. 80 %". Zahlenfelder können jetzt optional eine Einheit als Suffix neben dem Feld anzeigen (`buildConfigNumberField`, neuer `unit`-Parameter) - der Wert selbst bleibt eine reine Zahl (`<input type="number">` kann kein "80 %" als Wert halten), die Einheit steht nur daneben.

## 0.0.44.65

* **Vierter addon-berechneter Aktionstyp: "Verbraucher an"** (Sonstiger Verbraucher, `compute_od_actions`) - läuft nur, wenn ein Sonstiger-Verbraucher-Gerät konfiguriert ist. Eine Aktion entsteht, wenn `OD_Power` strikt zwischen 0,1 und 99 kW liegt (Werte ≥99 gelten als Optimierer-Artefakt und triggern nicht). Deutlich schlanker als die anderen drei Aktionstypen: kein `Target Value`/`Start Value`/`costsopt`/`Savings`/`costsbase`, da "Verbraucher an" ein reiner Ein/Aus-Schalter ist. `Energy (electr) = OD_Power`, Subtitle `"XXX kW"` (1 Nachkommastelle). Start/Ende-Steuerung war bereits generisch vorhanden (`consumer_on_off`, ein `AUTO_MANAGED_CONTROLS`-Switch-Eintrag).
* **Fix: "wirklich beenden" hing bisher am *aktuellen* Aktionstyp-Toggle statt am tatsächlichen Ausführungsstatus.** Wurde eine Aktion real gestartet (Toggle war an) und der Toggle dann vor dem Beenden ausgeschaltet, hätte das Beenden nur noch simuliert (nicht wirklich gestoppt) - ein real laufendes Gerät wäre nie wirklich abgeschaltet worden. `handle_shyft_action_start` setzt jetzt `Execution Status` auf `"yes, started"`/`"no, deactivated"`, je nachdem ob der Start echt war; alle drei Beenden-Aufrufer (`_reconcile_computed_actions`, `run_hourly_action_transition`, `process_shyft_actions`) prüfen jetzt diesen gespeicherten Wert statt den Toggle zum Beenden-Zeitpunkt neu auszuwerten. Gilt für alle vier Aktionstypen, nicht nur "Verbraucher an".

## 0.0.44.64

* PV-Ertrag Heute|Morgen (siehe 0.0.44.61-Versuch, Werte neben "Jetzt"-Linie/Tagesgrenze in den PV-Prognose-Chart einzuzeichnen) zurückgebaut: stand trotz Kollisionsvermeidung nicht sauber genug im Chart. Wieder schlichter Text, jetzt aber direkt unter dem PV-Chart selbst verankert statt lose im Dashboard-Flow (dort vorher mit der "Stromverbrauch"-Kennzahl der Einsatzplan-Karte verwechselt worden).
* **Fix: "Neue Optimierung läuft…" aktualisierte sich nie von selbst.** Die Einsatzplan-Karte wurde nur einmal beim Laden der Dashboard-Seite gebaut - eine erst danach gestartete (oder zwischenzeitlich abgeschlossene) Optimierung blieb dadurch unsichtbar, ohne die Seite manuell neu zu laden. Die Karte aktualisiert sich jetzt wie das Energiefluss-Widget alle 30s selbst.

## 0.0.44.63

* Einsatzplan-Karte: Beschriftung umformuliert („Berechnet um … Uhr, Kennzahlen jeweils für die nächsten 48 Stunden (bzw. in Klammern für die restlichen heutigen Stunden | für morgen).") und ein dezent pulsierendes **„Neue Optimierung läuft…"** ergänzt, solange nach einem Sync noch auf ein frisches Optimierungsergebnis gewartet wird (`optimizer_running` in `/dashboard/chart-data`, aus dem letzten `update_site_addon`-Absendezeitpunkt vs. `creation_date` des gecachten Laufs bzw. dem Ablauf des Nachfrage-Fensters).

## 0.0.44.62

* PV-/Wetterprognose an die Site: statt `optimizationPeriodsSite` Stunden werden jetzt **`optimizationPeriodsSite + 24`** Stunden gesendet (`Temperature` / `PV Prediction` / `Datetime Weather`). Ein Optimierungslauf startet an der aktuellen Stunde, nicht um Mitternacht - mit nur `optimizationPeriodsSite` Stunden ab heute 0:00 fehlte dem Optimizer sonst das letzte Stück seines Horizonts (er hält dann den letzten Wert konstant, im `input_csv` z.B. als über Stunden gleichbleibende Temperatur sichtbar). open-meteo-Abruf entsprechend auf 4 Tage Vorhersage erhöht.

## 0.0.44.61

* Einleitungstext oben auf dem Konfiguration-Tab ("So richtest du das Add-on ein: ...") entfernt.

## 0.0.44.60

* Einsatzplan-Kacheln kompakter: Die Heute|Morgen-Kurzwerte stehen jetzt hinter der großen Zahl in derselben Zeile statt in einer eigenen Zeile darunter - die Kacheln wirkten dadurch unnötig groß. Die Einheit (z.B. "Cent/kWh") steht dabei nur noch einmal an der großen Zahl, nicht zusätzlich bei jedem der beiden Kurzwerte.
* Legendentext der Einsatzplan-Karte umformuliert: "(berechnet um HH:MM Uhr, Kennzahlen jeweils über die nächsten 48 Stunden. Dahinter: Restliche Stunden heute | morgen)".
* Fix: "Eigenverbrauch" zeigte "-" statt "0 %", wenn im betrachteten Zeitraum keine PV-Erzeugung stattfand - anders als bei Netzstrom-Preis/Autarkie ist das hier kein undefinierter Fall (von 0 kWh PV-Ertrag können auch 0% selbst verbraucht worden sein), sondern eindeutig 0.

## 0.0.44.59

* PV-Prognose: **Self-Heal beim Addon-Start** – ist ein PV-Leistungssensor zugeordnet, aber noch keine `pv_calibration.json` vorhanden (z.B. weil der Sensor schon vor Einführung der PV-Prognose konfiguriert war oder die Datei verloren ging), wird das m²-Äquivalent-Profil sofort einmalig aus 7 Tagen Historie kalibriert, statt bis zum nächsten 22:00-Lauf zu warten. `pv_forecast.is_calibrated()` neu.
* Energiefluss-Widget: Das Himmels-Icon über dem Haus zeigt jetzt das **aktuelle Wetter** (open-meteo `weather_code`, gleiche Icon-Zuordnung wie der Wetter-Streifen) statt nur Sonne/Mond nach Uhrzeit. Bei klarem Himmel bzw. ohne Wetterdaten weiterhin die gezeichnete Sonne/Mond. Das Dashboard holt `/dashboard/weather` jetzt einmalig vor dem Widget-Aufbau und verwendet die Daten für Icon **und** Streifen.

## 0.0.44.58

* **Navigationsleisten-Logo (In-App-Kopfzeile) mit dem richtigen Quellbild neu erzeugt.** Bisher wurde es aus einer quadratischen Icon-Quelle abgeleitet (mit Rand nachgebessert, siehe 0.0.44.52) - der eigentliche Rand-Effekt war aber nicht das Problem, sondern die falsche Quelle: das Logo ist eigentlich als breites Format gedacht (1280×914, breiter als hoch), nicht quadratisch. `www/assets/shyft-icon.png` nutzt jetzt direkt dieses breite Original - die Kopfzeile selbst (`height: 28px; width: auto`) zeigt es dadurch in seinem echten Seitenverhältnis statt gequetscht/beschnitten. `icon.png` (HA-Supervisor-Icon, muss quadratisch bleiben) ist davon unberührt und bleibt bei der quadratischen Version aus 0.0.44.52 - beide Dateien sind ab jetzt bewusst NICHT mehr byte-identisch, da sie unterschiedliche Seitenverhältnisse brauchen.

## 0.0.44.57

* Einsatzplan-Kennzahlen nach Nutzer-Feedback verfeinert (siehe 0.0.44.56):
  * **ø Netzstrom**: zählt jetzt nur tatsächlich eingekauften Netzstrom - eingespeister Strom wird nicht gegengerechnet (vorher netto, konnte negativ werden). "-" wenn gar nichts eingekauft wurde.
  * **Autarkie**: bewusst wieder ungekappt (nutzt den rohen, vorzeichenbehafteten `GR_sum`) - bei Netto-Einspeisung (mehr Ertrag als Bezug) kann Autarkie korrekterweise über 100% liegen; nur nach unten auf 0% begrenzt.
  * **Neue fünfte Kachel "Stromertrag"** (€): Summe von `profits_opt` aus `output_csv` - der vom Optimierer direkt berechnete Einspeise-Erlös, unabhängig von `GR_sum` ermittelt.
  * Eigenverbrauch unverändert (weiterhin auf Basis des eingekauften Anteils, auf 100% gedeckelt).

## 0.0.44.56

* **Fix: Einsatzplan-Kacheln zeigten teils absurde Werte** (z.B. -3,2 Cent/kWh ø Netzstrom, 234% Autarkie). Ursache: `GR_sum` in `output_csv` ist laut Optimierer ein **Netto**-Wert ("net load / feed in from / to the grid", run_SHEMS.jl) und wird in einspeisungsreichen Stunden negativ - die bisherige Berechnung hat das ungefiltert als "eingekaufte Netzenergie" behandelt. Jetzt wird `GR_sum` pro Stunde bei 0 gekappt, bevor es in ø Netzstrom/Autarkie/Eigenverbrauch einfließt (eine Einspeise-Stunde zählt als 0 eingekaufte Energie, nicht negativ); Autarkie/Eigenverbrauch zusätzlich hart auf [0, 100] % gedeckelt.
* Einsatzplan-Kacheln zeigen jetzt zusätzlich eine kleine "Rest heute (inkl. laufender Stunde) | Morgen"-Aufschlüsselung unter der großen Kennzahl (ohne Beschriftung, passt sonst nicht in die Kachel) - die Erklärung dazu steht jetzt als Legende unter den Kacheln statt in der Überschrift: "(berechnet um HH:MM Uhr, Kennzahlen jeweils über die nächsten N Stunden bzw. restliche Stunden Heute | Morgen)".
* PV-Erzeugungs-Zusammenfassung unter dem PV-Prognose-Chart zeigt nur noch Heute/Morgen, kein "Übermorgen" mehr - das 48h-Fenster deckt diesen Tag nie vollständig ab, die Summe wirkte irreführend unvollständig.

## 0.0.44.55

* **Fix: Mast aus dem Hausbild war auf Mobil wieder sichtbar.** `buildCroppedHouseImage` (blendet den im Hausfoto eingezeichneten Strommasten per `clipPath` aus) hat eine fest verdrahtete `id` benutzt - seit es Desktop- UND Mobil-`<svg>` gleichzeitig im selben Dokument gibt (0.0.44.48), gab es diese ID doppelt. Der Browser löst `url(#...)` dokumentweit auf, nicht pro `<svg>` - das Mobil-Hausbild bekam dadurch fälschlich den Desktop-Zuschnitt (andere Koordinaten) und der eigentlich ausgeblendete Mast blitzte wieder durch. IDs sind jetzt pro Aufruf eindeutig.
* Energiefluss-Widget (Mobil): Grafik nochmal breiter (1150 statt 980), damit die Beschriftungen an den horizontalen Leitungen (Grid/Batterie) mehr Luft haben.
* Energiefluss-Widget (Mobil): Die Detail-Blöcke (Wärmepumpe/Auto/Sonstiges Gerät/Haushaltsstrom) starteten nacheinander gestapelt, dadurch rutschten die hinteren (z.B. Auto) immer weiter nach unten, nur weil die Wärmepumpe davor mehr Zeilen brauchte. Alle vier starten jetzt auf gleicher Höhe.

## 0.0.44.54

* **PV-Erzeugungsprognose ins Addon verlagert** (`pv_forecast.py`, ersetzt die frühere bubble-seitige „PV Prediction").
  * Holt alle 3 h `global_tilted_irradiance` (fest 35°/Süd), `temperature_2m` und `weather_code` von open-meteo (7 Tage Rückschau + 3 Tage Vorhersage, `timezone=Europe/Berlin`). Cache in `/data/weather_forecast.json`. Koordinaten aus HA `/api/config`. Erster Abruf beim Addon-Start.
  * Lernt pro Anlage ein „m²-Äquivalent" je Tagesstunde (0–23) in `/data/pv_calibration.json`: `Prognose_kW = (irr[i]+irr[i+1])/2 / 1000 · m²[h] · 0,2`, 0 unter 4 W/m², minus 5 % + 100 W Sicherheitsabschlag. Kalibrierung per EWMA (α = 0,25, robust gegen Ausreißertage): täglich 22:00 lokal mit den Messwerten des Tages, sowie einmalig aus 7 Tagen Historie, sobald erstmals ein PV-Leistungssensor zugeordnet wird. Startprofil ~50 m² tagsüber.
  * `update_site_addon` sendet jetzt zusätzlich die neuen Endpunkt-Parameter `Temperature`, `PV Prediction` (je `optimizationPeriodsSite` kommaseparierte Werte) und `Datetime Weather` (Bubble-Timestamps in ms, ab heute 0:00 Berlin). Ohne PV-Sensor werden Nullen gesendet.
  * Neuer Endpunkt `GET /dashboard/weather` + Wetter-Icon-Streifen über dem PV-Chart im Dashboard.
  * Der bisherige, bubble-seitige Temperatur-Weg wird damit abgelöst (Server-Änderung separat).

## 0.0.44.53

* Energiefluss-Widget (Mobil), drei Layout-Korrekturen:
  * Die Detail-Werte je Verbraucher (Wärmepumpe/Auto/Sonstiges Gerät/Haushaltsstrom) standen alle am selben linken Rand untereinander, dadurch wirkte es z.B. so, als gehörten die Wallbox-Werte zur Wärmepumpe. Jeder Block steht jetzt unter seinem eigenen Icon zentriert.
  * Strommast und Batterie standen zu eng am Haus - beide haben jetzt deutlich mehr Abstand.
  * Grafik insgesamt breiter (980 statt 820), damit die Leistungswerte (kW) an Mast und Batterie nicht mehr in die jeweilige Grafik hineinreichen.

## 0.0.44.52

* **Fix: Navigationsleisten-Icon wirklich nicht mehr abgeschnitten.** Die bisherigen Deploys (u.a. 0.0.44.43) hatten das Icon zwar korrekt aus dem Original-Logo erzeugt, aber randlos gefüllt - die Sonnenstrahlen/der Bogen berührten dadurch exakt die Bildkante, was in jeder Navigationsleiste "abgeschnitten" wirkte, obwohl die Datei technisch vollständig war. Icon jetzt mit echtem Sicherheitsabstand (aus der unbeschnittenen Quelle `assets/IconOnly_Transparent_NoBuffer_32px.png` neu erzeugt, auf 84% verkleinert und zentriert) - berührt jetzt keine Kante mehr. Betrifft sowohl `icon.png` (HA-Supervisor-Seite) als auch `www/assets/shyft-icon.png` (In-App-Navigationsleiste), weiterhin byte-identisch. Quelldatei erstmals ins Repo aufgenommen, damit sich das Icon künftig aus derselben Quelle neu erzeugen lässt.

* **Fix: Dashboard-Charts standen seit Samstag.** `provide_input_output_csv` liefert den Erstellzeitpunkt des Optimierungslaufs als Bubbles natives Feld **`Created Date`** (ms), nicht als `creation_date`. Das Add-on las nur `optimizer_run.get("creation_date")` → `None` → verwarf jeden Lauf mit „input_csv oder creation_date fehlt", obwohl `input_csv`/`output_csv` voll befüllt waren. Neuer Helfer `_optimizer_run_creation_ms` akzeptiert `Created Date` **und** `creation_date`; angewandt im stündlichen Dashboard-Sync und im Warte-Poll nach „Verbindung testen" (der aus demselben Grund nie aktualisiert hat). Per MCP am Live-System verifiziert: der Optimizer lief die ganze Zeit (heute 21:06 CEST, Laufzeit 203 s, kein Timeout) - nur die Antwort wurde add-on-seitig weggeworfen.

## 0.0.44.50

* `provide_input_output_csv`-Abruf, Diagnose des seit Samstag stehengebliebenen Dashboards:
  * **`creation_date` jetzt als Unix-Millisekunden-Integer** statt als `datetime.isoformat()`-String. Bubble speichert Datumsfelder intern als ms und parst ISO-8601-Strings mit Sekundenbruchteilen/Offset (`…123456+00:00`) im API-Workflow unzuverlässig - ein nicht geparster Wert lässt die "`creation_date >= X`"-Suche potenziell ins Leere laufen.
  * **Request-Payload und Response-Body werden jetzt geloggt** (`get_input_output_csv`, nur bei `detailed_logging`) - bisher stand nur die URL im Log, das genau gesendete `creation_date` und die Antwort waren nicht sichtbar.
  * **Stündlicher Dashboard-Refresh nutzt als `since` den `creation_date` des zuletzt gecachten Laufs** statt pauschal "jetzt − 5 h". Vor dem zuletzt bekannten Lauf gibt es ohnehin nichts Neueres zu holen (ein Output entsteht immer nach seinem Input). Nur beim allerersten Lauf ohne Cache greift eine kurze Rückschau (3 h). Der Warte-Poll nach `sync_site_data` nutzt wie bisher den exakten Absendezeitpunkt.

## 0.0.44.49

* Energiefluss-Widget (Mobil): Die Icons von Wärmepumpe/Auto/Sonstiges Gerät/Haushaltsstrom stehen weiterhin nebeneinander unter dem Haus, aber die vollständigen Detailwerte (wie auf Desktop, z.B. Ist-Temperatur, WW-Speicher, Heizungsstatus bei der Wärmepumpe bzw. Reichweite/Zeitstempel beim Auto) stehen jetzt untereinander darunter, statt gekürzt zu werden - dafür ist ja nach unten genug Platz. Behebt außerdem einen Layout-Fehler, durch den sich diese Textblöcke bei der größeren Mobil-Schrift teilweise überlappt hätten.

## 0.0.44.48

* Energiefluss-Widget bekommt jetzt ein eigenes, gedrehtes Layout für schmale Bildschirme (Mobil), statt das breite Desktop-Layout nur herunterzuskalieren (dort bisher kaum lesbar). Auf Mobil steht die Batterie rechts neben dem Haus (dort, wo auf Desktop die Verbraucher-Spalte beginnt), Wärmepumpe/Auto/Sonstiges Gerät/Haushaltsstrom stehen dafür nebeneinander unter dem Haus - weiterhin über animierte Stromleitungen verbunden. Die Schrift ist auf Mobil dadurch spürbar größer/lesbarer als vorher. Wärmepumpe und Auto zeigen dort aus Platzgründen nur die wichtigsten Werte (Status + Soll-Temperatur bzw. Ladestand + Status) statt aller Detailzeilen - das volle Detail bleibt unverändert auf Desktop sichtbar. Desktop-Ansicht selbst ist unverändert.

## 0.0.44.47

* Energiefluss-Widget: Bei der Batterie stehen SOC und Modus ("Maximize Self Consumption" o.ä.) wieder wie ursprünglich neben dem Batterie-Icon - nur der kW-Wert ist an der Leitung selbst zentriert (0.0.44.45 hatte versehentlich den ganzen Block inkl. SOC/Modus an die Leitung gehängt).
* Bei allen vier Leistungswerten an den Stromleitungen (Grid, PV, Eigenverbrauch, Batterie) steht ein Zeitstempel jetzt in derselben Zeile neben dem Wert (z.B. "-1,2 kW (19:41)") statt in einer eigenen Zeile darunter - dort ist genug Platz dafür.

## 0.0.44.46

* Jedes ausgewählte Gerät im Integrations-Dropdown (z.B. "Wechselrichter", "Batterie", ...) zeigt jetzt ein eigenes "×" zum direkten Entfernen, statt dafür das Dropdown öffnen und die Checkbox abwählen zu müssen. Wird ein Gerät so (oder über die Checkbox) entfernt, bleiben die zugehörigen Sensor-/Steuerungs-Zuordnungen erhalten - wählt man später dasselbe (oder ein anderes) Gerät wieder aus, sind die zuvor eingetragenen Werte weiterhin vorausgefüllt. Ein versehentliches Löschen führt also nicht zu Datenverlust.

## 0.0.44.45

* Der Button "Shyft-Zugangstoken ändern" in der In-App-Konfiguration hatte keine erkennbare Funktion mehr und wurde entfernt (samt dem zugehörigen `/set-access-key`-Endpoint). Stattdessen zeigt jetzt die native Add-on-Konfigurationsseite von Home Assistant (Supervisor-Tab, zwischen "Info" und "Protokoll") den Zugangstoken maskiert an - `shyft_access_key` nutzt dort HA's eingebauten `password`-Feldtyp inkl. Anzeigen-Button, statt ihn im Klartext zu zeigen.
* Energiefluss-Widget: Alle Leistungsfluss-Beschriftungen (Grid, Eigenverbrauch, Batterie, Wärmepumpe, Auto, Sonstiges Gerät, Haushaltsstrom) werden jetzt vertikal mittig an ihrer jeweiligen Stromleitung ausgerichtet, statt an einem festen Offset - dadurch bleiben sie auf gleicher Höhe, egal ob z.B. durch einen zusätzlichen Zeitstempel eine oder zwei Zeilen angezeigt werden. Grid- und Eigenverbrauchs-Beschriftung liegen jetzt zusätzlich auf exakt derselben Höhe (beide Leitungen liegen auf gleicher Höhe).
* Energiefluss-Widget: Die Leitung zwischen Sonne/Mond und Haus (PV) bleibt jetzt auch bei 0 kW sichtbar (grau, ohne Strompunkte) statt bei fehlendem PV-Ertrag ganz zu verschwinden - wie bei allen anderen Verbraucher-Leitungen.

## 0.0.44.44

* **Dritter addon-berechneter Aktionstyp: "Heizung Soll-Temperatur"**, nach demselben Muster wie "Warmwasser" (`compute_heizung_actions`) - läuft nur, wenn eine Wärmepumpe konfiguriert ist. Eine Aktion entsteht, wenn `T_i_Target` aus `output_csv` (auf 0 Nachkommastellen gerundet) vom aktuell aktiven Sollwert abweicht (Live-Wert des Controls "Heizung Soll-Temperatur (aktuell)", derselbe Referenzwert für alle 10 Stunden dieses Laufs). `Energy (electr) = HP_FH`, `Start Value = T_i` (aktuelle Raumtemperatur), `Target Value = T_i_Target` (gerundet), `costsopt = HP_FH × Durchschnittspreis`, Subtitle "Soll: XXX °C (YYY kWh elektr.)" (beide auf 0 Nachkommastellen). Start/Ende-Steuerung war bereits generisch vorhanden ("Heizung Soll-Temperatur" ist ein normaler `AUTO_MANAGED_CONTROLS`-Eintrag), keine Sonderbehandlung nötig.

## 0.0.44.43

* Fix: das Navigationsleisten-Icon (`www/assets/shyft-icon.png`, innerhalb der Addon-Seite - nicht zu verwechseln mit `icon.png`/`logo.png` für die HA-Supervisor-UI, siehe 0.0.44.30) war seit längerem als sauber freigestellte 128×128-Version vorbereitet, aber nie tatsächlich deployed. Jetzt live

## 0.0.44.41

* Warmwasserbereitung-Konfiguration: "Varianten"-Dropdown hat jetzt drei echte Zustände ("Befehl auswählen", "HA-Aktion", "HA-Automation") statt automatisch auf "Befehl" zu fallen - das "Befehl"-Feld blendet sich erst ein, wenn "HA-Aktion" explizit gewählt wird. "Varianten" steht jetzt auch vor statt nach dem "Befehl"-Feld
* Fix: Tooltip-Text lief bei einem Info-Icon nahe am linken Rand (z.B. in der ersten Tabellenspalte) über den Viewport-Rand hinaus und war dadurch abgeschnitten - Tooltip startet jetzt am Icon statt zentriert darüber

## 0.0.44.40

* Warmwasser-Aktion (siehe 0.0.44.39) bekommt jetzt eine Subtitle: "Von XXX °C auf YYY °C erwärmen (ZZZ kWh elektr.)" - XXX/YYY sind `T_HW` der aktuellen bzw. nächsten Stunde (auf 0 Nachkommastellen gerundet), ZZZ ist `HP_HW` (auf 1 Nachkommastelle).

## 0.0.44.39

* **Zweiter addon-berechneter Aktionstyp: "Warmwasser" (DHW)**, nach demselben Muster wie "Auto laden" (siehe 0.0.44.36/38) - läuft nur, wenn eine Wärmepumpe konfiguriert ist (`compute_dhw_actions`). Eine Aktion entsteht, wenn `HP_HW >= 0,2` in `output_csv`: `Energy (electr) = HP_HW`, `Start Value = T_HW` (aktuelle Zeile), `Target Value = T_HW der nächsten Zeile`, `costsopt = HP_HW × Durchschnittspreis` (dieselbe Berechnung wie bei "Auto laden"). Stunde 0 (die laufende Stunde) bekommt sofort `Status = "aktiv"` (Date Start = jetzt), damit sie nicht erst bis zu 59 Minuten auf den Stundenwechsel-Mechanismus warten muss; Stunden 1–9 bleiben "geplant". Nutzt dieselbe generische Reconciliation (`_reconcile_computed_actions`) und denselben Stundenwechsel-Mechanismus (`run_hourly_action_transition`) wie "Auto laden" - Start/Ende-Steuerung (`execute_hot_water_activate`) war bereits vorhanden.

## 0.0.44.38

* PV-Überschussladen: die Zielwert-Korrektur anhand der aktuell gemessenen PV-Leistung (siehe 0.0.44.36) passiert jetzt erst im tatsächlichen Startmoment der Aktion (`_apply_ev_pv_surplus_start_correction`, aufgerufen aus `handle_shyft_action_start`), nicht mehr schon bei der Berechnung - zwischen Berechnung und tatsächlichem Start können mehrere Minuten liegen, in denen sich die PV-Leistung schon geändert haben kann. `compute_ev_charge_actions` speichert dafür bei PV-Überschuss-Aktionen zusätzlich `PV Surplus`/`PV Sum Forecast` auf der Aktion.
* Korrektur: `SOC_EV` in `output.csv` ist bereits 0–100-skaliert (nicht 0–1, wie zunächst angenommen) - die Subtitle-Prozentanzeige und der Vergleich gegen "Maximaler Ladestand (PV-Überschuss)" rechnen jetzt nicht mehr fälschlich ×100.
* **Neuer, aktionstyp-übergreifender Stundenwechsel-Mechanismus** (`run_hourly_action_transition`, stündlich zur vollen Stunde): beendet abgelaufene aktive Aktionen (Status → "beendet" + tatsächliche Steuerung) und startet fällige geplante Aktionen (Status → "aktiv" + tatsächliche Steuerung) - gilt für jeden Aktionstyp im lokalen Store, nicht nur "Auto laden". Verlängerung statt Beenden+Neustart: hat die Aktion der unmittelbar folgenden Stunde denselben Target Value, wird sie gelöscht, ihre `costsopt` zur laufenden Aktion addiert und deren `Date End` um eine Stunde verlängert, statt das Gerät unnötig erneut zu triggern. Teilt sich `startedShyftActionIds`/`endedShyftActionIds` mit `process_shyft_actions`, damit nichts doppelt feuert.

## 0.0.44.37

* Energiefluss-Widget: Zeitstempel bei veralteten Werten (z.B. "Ist: 21,4 °C (17:01)") zeigen jetzt zusätzlich das Datum, wenn der Zeitstempel nicht vom heutigen Tag ist (z.B. "28.8. 17:01") - vorher wirkte ein mehrere Tage alter Wert wie einer von heute früh

## 0.0.44.36

* **Aktionsberechnung für "Auto laden" komplett aus Bubble herausgelöst - läuft jetzt rein im Addon**, kein Bubble-Call mehr für Aktionen (weder lesend noch schreibend). Erster Schritt einer schrittweisen Ablösung von `return_actions_to_addon`/`Create_Change_Action`; weitere Aktionstypen (Heizung, Zweitheizung, Warmwasser, Batterie) folgen später demselben Muster.
  * `recompute_actions_from_optimizer_run` (app.py) wird bei jedem frischen Optimierungslauf ausgelöst (stündlicher Sync UND die neue Warte-/Retry-Logik, siehe `_write_dashboard_cache`) und berechnet `compute_ev_charge_actions` für die ersten 10 Stunden von `output_csv` (Stunde 0 = die gerade laufende Stunde): eine Aktion entsteht, wenn `EV_sum > 0,3` (und in Stunde 0 zusätzlich nur, wenn das Auto laut `is_car_ready_to_charge` mit der Wallbox verbunden ist).
  * PV-Überschuss-Erkennung (`PV_GR < 1` und `B_EV < 0,3`): eigener Subtitle "PV-Überschussladen" plus Log-Eintrag; in der laufenden Stunde wird der Zielwert zusätzlich um die halbe Differenz zwischen aktuell gemessener PV-Leistung und der PV-Prognose des Laufs angehoben (gedeckelt auf 6A/1-phasig bis zur maximalen Wallbox-Leistung) - außer der in der Konfiguration hinterlegte "Maximaler Ladestand (PV-Überschuss)" ist schon erreicht, dann entsteht keine Aktion.
  * Durchschnittspreis je Stunde (für Subtitle-Anzeige und `costsopt`) aus Netzstromanteil (`GR_sum` zu `p_buy`) und PV-Eigenverbrauchsanteil (`X_sum - GR_sum` zu `p_sell`, als Opportunitätskosten).
  * Reconciliation (`_reconcile_computed_actions`, im neuen lokalen Store `COMPUTED_ACTIONS_PATH`): die laufende Stunde wird bei jedem neuen Lauf nur im Zielwert aktualisiert (nicht beendet und neu angelegt) und sofort beendet, falls die Bedingung nicht mehr gegeben ist; die Stunden 1–9 werden bei jedem Lauf verworfen und aus dem aktuellen Ergebnis neu aufgebaut. Der allgemeine, aktionstyp-unabhängige "zur vollen Stunde beenden/starten/verlängern"-Mechanismus folgt als separater, späterer Schritt.
  * `/shyft/actions` und `process_shyft_actions` lesen jetzt aus diesem lokalen Store statt von Bubble; `ShyftAdapter.get_actions`/`return_actions_to_addon` entfernt.

## 0.0.44.35

* Neue Felder `hw_usage_h`/`hotwaterkwh` in der an shyft-power gesendeten JSON (analog zu `ev_usage_h`/`d_ev_kwh`) - fester Default von 10 kWh/Tag Warmwasserbedarf, gleichmäßig auf die Stunden zwischen 6 und 22 Uhr verteilt (0,625 kWh/h), außerhalb 0. Noch kein eigenes Konfigurationsfeld dafür (bewusst erstmal einfach gehalten) - nur wenn eine Wärmepumpe konfiguriert ist

## 0.0.44.34

* Fix: 16 weitere Konfigurationsfelder (Wärmepumpe: Typ/Wohnfläche/Energieeffizienz/WW-Speicher/Max. Leistung/Max. Vorlauftemp./Heizungspuffer/Heizkurve Niveau+Steigung; Batterie: Kapazität/Min. Ladestand; Strom/Optimierung: Gaspreis/Optimierungszeitraum/Grundlast/Strompreis Einkauf/Einspeisevergütung) fehlten bislang im PUT-Body beim Speichern (nur lokal in configData gesetzt) - jede Auswahl ging beim nächsten Speichern wieder verloren. Alle jetzt korrekt in saveConfigurationNow enthalten, mit denselben Default-Werten wie ihr jeweiliges Eingabefeld

## 0.0.44.33

* "Ziel-Ladestand (normal)" beim Auto umbenannt in "Mindestladestand" (samt klarerer Erläuterung). Neues Feld "Maximaler Ladestand (PV-Überschuss)" (60–95 %) - deckelt nur das PV-Überschussladen, um die Autobatterie zu schonen; geplante Strecken und günstiger Netzstrom laden weiterhin voll. Neues Bubble-Feld `EV - SOC Max PV Surplus`
* Fix: beide Felder (und "Ziel-Ladestand normal" selbst) wurden bisher beim Speichern nicht tatsächlich mitgeschickt (nur lokal in configData gesetzt) - eine Auswahl ging beim nächsten Speichern wieder verloren. Jetzt korrekt in saveConfigurationNow enthalten

## 0.0.44.32

* Energiefluss-Widget: die durch die Zeitstempel-Anzeige verlängerten Geräte-Labels ließen die Icons (v.a. das 130px breite Auto-Bild) in den senkrechten Verbraucher-Bus hineinragen - Grafik verbreitert (1100→1300) und der Abstand zwischen Bus und Geräte-Spalte deutlich vergrößert (30→110px), sodass alle Icons klar abgesetzt rechts der Leitung stehen. Ein "(HH:MM)"-Zeitstempel-Suffix bricht jetzt automatisch auf eine eigene Zeile um, statt die Zeile beliebig lang werden zu lassen. Die wandernden Stromfluss-Punkte bewegen sich jetzt unabhängig von der jeweiligen Leitungslänge gleich schnell (px/s) - vorher liefen sie auf kurzen Leitungen (z.B. Haushaltsstrom) sichtbar langsamer, weil dieselbe Umlaufdauer bei kürzerer Strecke automatisch eine geringere Geschwindigkeit ergab

## 0.0.44.31

* Neue "Einsatzplan"-Karte im Dashboard-Tab, direkt unter der PV-Prognose: fasst den aktuellen Optimierungslauf in vier Kennzahlen zusammen - Stromverbrauch (kWh), ø Netzstrom (Cent/kWh), Autarkie (%) und Eigenverbrauch (%), jeweils über die Laufzeit des Optimizer-Runs (Zeilenzahl von `output_csv`). Titel zeigt zusätzlich die Uhrzeit des Laufs ("berechnet um HH:MM Uhr").
  * Backend (`_compute_einsatzplan_summary` in `app.py`, Teil von `/dashboard/chart-data`): `Stromverbrauch = Σ X_sum`; `ø Netzstrom = Σ costs_opt / Σ GR_sum * 100` ("-" wenn `GR_sum` ~0); `Autarkie = (Σ X_sum - Σ GR_sum) / Σ X_sum * 100` ("-" wenn `X_sum` ~0); `Eigenverbrauch = min(Σ X_sum - Σ GR_sum, PV-Erzeugung) / PV-Erzeugung * 100`, gedeckelt auf 100% ("-" wenn PV-Erzeugung ~0). `X_sum`/`GR_sum`/`costs_opt` sind Pro-Stunde-Spalten in `output_csv`, die PV-Erzeugung kommt aus `input_csv` (`PV_generation`), begrenzt auf dieselbe Stundenzahl.
  * Frontend (`buildEinsatzplanCard` in `app.js`): vier grüne Kennzahl-Kacheln analog zum Vorbild-Design.

## 0.0.44.30

* `icon.png`/`logo.png` (Home Assistant Supervisor: Add-on-Liste/Navigation bzw. Info-Header) waren bislang ein auf 67×46px seitlich beschnittener Ausschnitt des Logos, wodurch links und rechts Teile fehlten. Neu erzeugt aus den unbeschnittenen Quellbildern (`www/assets/shyft-icon.png`/`shyft-logo.png`): `icon.png` als quadratisches 128×128-Sonnensymbol (dieser Slot wird von HA fest quadratisch dargestellt), `logo.png` als 250×61 breites "SHYFT"-Wortmarken-Logo (dieser Slot erlaubt nicht-quadratisch, HA schneidet dort nichts ab).

## 0.0.44.29

* Präzise Optimizer-Timeout-Erkennung (statt der bisherigen "output_csv leer"-Heuristik aus 0.0.44.28): `_check_optimizer_result` prüft jetzt gezielt das `Infos`-Feld des `optimizer_run`-Objekts auf `"Timeout during optimizer call happened. Optimizing took more than 600 seconds."` (`_optimizer_run_indicates_timeout`, `OPTIMIZER_TIMEOUT_DETAIL_MARKER`) - funktioniert unabhängig davon, ob Bubble `Infos` als verschachteltes Objekt oder als roher JSON-String liefert. Die leere-`output_csv`-Prüfung bleibt als Fallback zusätzlich bestehen.

## 0.0.44.28

* Nach dem Absenden der Site-Daten (`sync_site_data`, sowohl der stündliche Sync als auch der manuelle `/trigger`) wartet das Addon jetzt aktiv auf ein frisches Optimierungsergebnis, statt nur auf den nächsten stündlichen `sync_dashboard_chart_data`-Lauf zu hoffen:
  * Nachfrage bei `provide_input_output_csv` (mit `since` = Absendezeitpunkt) nach 1, 2, 4:30, 7 und 10 Minuten (`OPTIMIZER_WAIT_POLL_DELAYS_MINUTES`, `schedule_optimizer_result_wait`) - der erste Treffer mit gefülltem `optimizer_run` gewinnt und bricht die noch ausstehenden Nachfragen für diesen Versuch ab (`_check_optimizer_result`/`_cancel_remaining_optimizer_wait_jobs`).
  * Kommt `optimizer_run` mit leerem `output_csv` zurück (Optimizer im eigenen 600s-Timeout), wird bis zu `MAX_OPTIMIZER_TIMEOUT_RETRIES` (2) mal automatisch mit um `OPTIMIZER_PERIOD_REDUCTION_ON_TIMEOUT` (2) reduzierter Optimizer-Periode neu getriggert (`_handle_optimizer_timeout` → erneuter `sync_site_data`-Aufruf mit `optimizer_period_override`).
  * Kommt nach der letzten Nachfrage (10 Minuten) weiterhin kein Ergebnis, oder sind die Timeout-Neuversuche aufgebraucht, wird ein Fehler über den bestehenden `log_error_to_shyft`/`ha_addon_error_logging`-Weg an shyft-power gemeldet (`_handle_optimizer_wait_exhausted`).
  * `sync_service.collect_static_config` unterstützt jetzt `optimizer_periods_override`, um für so einen Retry nur den gesendeten Wert zu verringern, ohne die gespeicherte Konfiguration zu verändern.
  * Der Cache-Schreibvorgang für die Dashboard-Charts (`DASHBOARD_CACHE_PATH` + PV-Prognose-Snapshot) ist jetzt in `_write_dashboard_cache` zusammengefasst und wird sowohl vom stündlichen `sync_dashboard_chart_data` als auch vom erfolgreichen Warte-Ergebnis genutzt.

## 0.0.44.27

* Zwei Anpassungen an `provide_input_output_csv`, nachdem sich das Bubble-seitige Antwortformat geändert hat:
  * `input_csv`/`output_csv`/`creation_date` stecken jetzt eine Ebene tiefer, im verschachtelten `optimizer_run`-Objekt statt direkt in `response` (`sync_dashboard_chart_data` liest jetzt `response.optimizer_run.*`).
  * `creation_date` ist jetzt Pflichtparameter (Bubble "Date"-Feld, UTC) - `ShyftAdapter.get_input_output_csv` sendet ihn jetzt immer mit; ohne explizite Angabe standardmäßig "vor 5 Stunden" (`DEFAULT_SINCE_LOOKBACK_HOURS`, vorläufiger Wert, solange die "nur neuer als X"-Logik bubble-seitig noch nicht fertig ist).

## 0.0.44.26

* Demo-Modus braucht keinen (Fake-)Bubble-Account mehr - `is_demo_mode()` (app.py) prüft stattdessen einfach, ob überhaupt ein echter `shyft_access_key` hinterlegt ist (config.yaml's eigener Default `"notset"`, kein separater Demo-Key/-Vergleich mehr nötig). Solange das so ist, ruft das Addon **niemals** Bubble auf:
  * `sync_site_data`/`sync_pv_history` überspringen den Bubble-Call ganz (statt es zu versuchen und am ungültigen Token zu scheitern).
  * `sync_dashboard_chart_data` lädt für die Dashboard-Charts stattdessen zwei statische, mit dem Addon ausgelieferte Dateien (`demo_data/demo_input.csv`/`demo_output.csv`, noch nachzuliefern - siehe `demo_data/README.md`) - `creation_date` wird dabei automatisch auf die aktuelle volle Stunde gesetzt, damit die Beispieldaten immer aktuell wirken.
  * Aktions-Abruf (`/shyft/actions`, `process_shyft_actions`, Fehlerreports) war über die bestehende `user_id`-Extraktion aus dem Token bereits automatisch demo-sicher (kein echter Token → keine gültige `user_id` → kein Call).

## 0.0.44.25

* **Kompletter Umbau der Onboarding-Logik** (ersetzt das Demo-Popup aus 0.0.44.24 - wieder entfernt, kein E-Mail/Passwort mehr vom Nutzer):
  * Neuinstallationen starten jetzt mit einem synthetischen "Demo-Gerät" für Wechselrichter, Batterie, Wärmepumpe, Auto und Wallbox (auswählbar/änderbar im selben Dropdown wie echte HA-Integrationen, schließt sich gegenseitig mit einer echten Auswahl aus). Demo und echtes Gerät zeigen sich gegenseitig exklusiv im Dropdown (Auswahl des einen deselektiert das andere).
  * Solange ein Demo-Gerät aktiv ist, liefern Dashboard, Energiefluss-Widget und die an shyft-power gesendeten Live-Werte plausible Beispieldaten (`get_demo_value`/`DEMO_SECTION_SENSORS` in `sync_service.py`, zentral eingehängt in `_read_mapped_entity_state` in `app.py` - PV folgt grob einer Tageslichtkurve, der Rest sind plausible statische Werte) statt leer zu bleiben. Kein Sensor-Mapping nötig, `isSectionComplete` behandelt ein Demo-Gerät immer als vollständig konfiguriert.
  * Sobald erstmals ein echtes Gerät für eine dieser fünf Kategorien hinterlegt wird (und der Zugangstoken noch der gemeinsame Demo-Key ist), legt `maybe_create_real_account` (app.py, aufgerufen aus `writeConfig`) automatisch im Hintergrund einen echten shyft-power-Account an (`create_user_addon`, jetzt ohne Parameter - Bubble erzeugt E-Mail/Username/Passwort selbst) und übernimmt den zurückgegebenen Zugangstoken sofort. Kein Popup, keine Nutzerinteraktion nötig.
  * "Shyft-Zugangstoken ändern" (aus 0.0.44.24) bleibt für den manuellen Fall (bestehenden Account hinterlegen, Konto wechseln).

## 0.0.44.24

* Demo-Modus-Popup + eigenes Zugangstoken-Management auf der Konfigurationsseite, für neue Nutzer, die nur mit dem Addon (nicht mit Bubble direkt) arbeiten sollen:
  * Solange der hinterlegte `shyft_access_key` exakt dem gemeinsamen Demo-Konto entspricht (`DEMO_SHYFT_ACCESS_KEY` in `constants.py` - **Platzhalterwert, noch mit dem echten Demo-Key zu befüllen**), zeigt die Konfigurationsseite automatisch (aber wegklickbar) ein Popup: "Du befindest dich noch im Demomodus...". Neuer Endpunkt `GET /account-status`.
  * Formular für E-Mail + Passwort ruft `POST /create-account` auf, das den neuen Bubble-Workflow `create_user_addon` aufruft (aktuell fest gegen die shyft-power-Testumgebung verdrahtet, siehe `ShyftAdapter.create_user` - der Workflow existiert bislang nur dort). `"has an account": "yes"` in der Antwort wird als Fehler gedeutet (E-Mail bereits vergeben) und nichts gespeichert; sonst wird der zurückgegebene `access_key` direkt übernommen.
  * Der Zugangstoken wird jetzt erstmals im Addon-eigenen Frontend änderbar gemacht (bisher nur über HAs generisches Add-on-Konfigurationsformular möglich) - standardmäßig ausgeblendet, Button "Shyft-Zugangstoken ändern" blendet ein leeres Eingabefeld ein (der echte aktuelle Wert wird nie ans Frontend zurückgegeben). Neuer Endpunkt `POST /set-access-key`, für bestehende Accounts oder einen Kontowechsel.
  * Serverseitig neu: `_persist_shyft_access_key` (app.py) schreibt einen neuen Token über die Supervisor-API (`POST /addons/self/options`, neue `HomeAssistantAdapter.post_to_supervisor`) - direktes Schreiben von `/data/options.json` funktioniert nicht, das verwaltet Supervisor selbst. Aktualisiert zusätzlich sofort den laufenden Prozess (`shyft_adapter.set_access_key`), kein Neustart nötig.

## 0.0.44.23

* PV-Leistung: Prognose vs. Ist - Farben konsistent zu den übrigen Charts: Prognose grün (--color-accent), Ist-Werte in Textfarbe (--color-text, theme-aware statt hartem Schwarz)

## 0.0.44.22

* PV-Leistung-Chart zeigt jetzt Prognose gegen Ist-Werte: neue tägliche, eingefrorene Prognose-Momentaufnahme (einmal pro Kalendertag, damit spätere Vergleiche nicht die im Tagesverlauf laufend korrigierte Prognose zeigen) plus stundenweise gemittelte tatsächliche PV-Leistung, beide auf einer gemeinsamen Zeitachse ab 0 Uhr (lokal) bis in die Zukunft. Neuer Endpunkt `GET /dashboard/pv-forecast-vs-actual`, neue Persistenz `/data/pv_forecast_snapshot.json`

## 0.0.44.21

* Energiefluss-Widget aktualisiert sich jetzt alle 30s selbstständig (nur solange der Dashboard-Tab sichtbar/aktiv ist) - vorher blieb es auf dem Stand des Seitenaufrufs stehen, bis man manuell neu geladen hat. Ersetzt gezielt nur das Widget, nicht den ganzen Dashboard-Tab (Liniencharts bleiben unberührt, kein Aufblitzen/Scroll-Reset)

## 0.0.44.20

* Zwei neue berechnete Werte im addon_sensor_data_JSON, für die `shyft`-Server (Java) jetzt `ev_charge_rate`/`p_min` bezieht statt sie selbst per Sensor abzufragen:
  * `WB - Max Charging Power` (staticConfig, nur wenn eine Wallbox konfiguriert ist): aus den bereits vorhandenen Feldern "Max. Anzahl an Phasen" × "Max. Stromstärke (pro Phase)" × 230V - `compute_wallbox_max_kw` ist dafür von `app.py` nach `sync_service.py` gewandert (wird dort jetzt auch für `collect_static_config` gebraucht), `app.py` importiert sie von dort für die PV-Überschussladen-Rückfalllogik weiter wie bisher.
  * `WB - p_min` (liveValues, neu `compute_wb_p_min`): der niedrigste ab der aktuellen Stunde (inklusive, Vergangenheit ausgeschlossen) noch bevorstehende Strompreis aus dem gecachten `input.csv` (dieselbe Quelle wie der Strompreis-Chart), plus 0,02 € Sicherheitsmarge - kein neues Konfigurationsfeld, komplett serverseitig berechnet.

## 0.0.44.19

* Fix: Die "Aktualisierungszeiten" im Energiefluss-Widget (Staleness-Anzeige) lasen bisher `last_updated`, das nur bei einer Werte- oder Attributänderung fortschreibt - meldet ein Sensor wiederholt denselben Wert (z.B. Autobatterie-SOC über längere Standzeit), wirkte er dadurch älter als er war, obwohl Home Assistant ihn längst neu abgerufen hatte. Jetzt wird `last_reported` gelesen (fällt auf `last_updated` zurück, falls eine ältere Home-Assistant-Version das Feld noch nicht liefert) - das ist der tatsächliche Zeitpunkt der letzten Aktualisierung, unabhängig davon, ob sich der Wert geändert hat.

## 0.0.44.18

* **Verhaltensänderung:** Die `development_mode`-Konfigurationsoption (Umschalter Prod/Test-Umgebung, für jeden Nutzer in der Addon-Konfiguration sichtbar) ist entfernt. Stattdessen entscheidet jetzt der `shyft_access_key` selbst: ein Key mit `test_`-Präfix routet an die shyft-power-Testumgebung (Präfix wird vor dem eigentlichen Request abgeschnitten), alles andere an Prod - analog zu z.B. Stripes `sk_test_...`/`sk_live_...`-Schlüsseln. Kein normaler Nutzer bekommt einen Key mit diesem Präfix, kann also nicht mehr versehentlich (oder absichtlich) seine eigenen Daten in die Testumgebung umleiten. `ShyftAdapter.set_access_key(raw_key)` kapselt das Parsen; `bubble_token`/`development_mode` werden nie mehr einzeln gesetzt. **Wer bisher `development_mode: true` genutzt hat** (z.B. für eigene Tests), muss dem eigenen `shyft_access_key` in der Addon-Konfiguration manuell `test_` voranstellen, sonst läuft der Key ab diesem Update gegen Prod.

## 0.0.44.17

* Neue nutzer-sichtbare Fehler-/Statuskarte ganz oben auf der Konfigurationsseite (unter dem Erklärtext): zeigt entweder „Alle Systeme laufen" (dezent grün, mit Häkchen) oder bis zu 5 laufende Probleme in Klartext (Deutsch). Aktualisiert sich beim Laden der Seite, nach jedem Speichern und alle 30 s.
* Serverseitig neu: eine „Problem-Registry" (`problem_registry.py`, persistiert nach `/data/problems.json`, eigenes Modul ohne Import-Zyklus zu `app.py`/`sync_service.py`). Jedes Problem hat eine stabile ID (z.B. `action_failed:auto_laden`, `input_csv_missing_data`, `sensor_unavailable:<entity_id>`); tritt dasselbe Problem erneut auf, werden nur Zeitstempel/Zähler aktualisiert statt ein Duplikat anzulegen. Ein Problem verfällt **nicht** von selbst – der jeweilige Code-Pfad gibt seine ID aktiv wieder frei, sobald er wieder erfolgreich durchläuft. Neuer Endpunkt `GET /system-health`.
* Erste drei angebundene Quellen:
  * **Aktion vom Gerät abgelehnt:** `handle_shyft_action_start`/`handle_shyft_action_end` melden bei einer Ausnahme aus `execute_car_charge_start`/`execute_hot_water_activate`/`execute_auto_managed_action`/`trigger_ha_automation` ein `action_failed:<Aktionsname>` mit der Fehlermeldung des Geräts; ein erfolgreicher Lauf (oder ein deaktivierter Aktionstyp) gibt es wieder frei.
  * **Sensordaten unavailable:** `_read_mapped_entity_state` meldet für die für die `input.csv` benötigten Sensoren (`HEALTH_MONITORED_SENSOR_KEYS`) ein `sensor_unavailable:<entity_id>`, sobald der zugeordnete Sensor `unavailable`/nicht lesbar ist, und gibt es beim nächsten gültigen Wert wieder frei. Beim Neu-Zuordnen/Entfernen eines Sensors wird ein noch offener Eintrag der alten Entity in `writeConfig` aktiv gelöscht.
  * **Daten für die `input.csv` fehlen:** `sync_site_data` meldet `input_csv_missing_data`, wenn ein Wechselrichter zugeordnet ist, aber keiner der Kern-Stromfluss-Werte (PV/Haushalt/Netz) an shyft-power gesendet werden konnte.

## 0.0.44.16

* Gerätesteuerung: Hinweistext "Keine Aktionen in den nächsten 3 Stunden geplant." wird jetzt angezeigt, wenn gerade keine Aktion aktiv ist und auch keine innerhalb der nächsten 3 Stunden startet (anhand `Date Start` der von `/shyft/actions` gelieferten Aktionen, unabhängig vom genauen Status-Wortlaut).

## 0.0.44.15

* Energiefluss-Widget, mehrere Anpassungen:
  * Strommast steht jetzt so nah am Haus wie der Knotenpunkt (Abstand Mast↔Haus = Abstand Haus↔Knotenpunkt) - die Grafik ist dadurch insgesamt schmaler geworden. Der dadurch frei gewordene linke Rand wird per `viewBox`-Crop entfernt statt als leerer Platz zu bleiben.
  * Der Haushaltsstrom-Gesamtverbrauch (`household.kw`) fehlte bisher komplett in der Grafik - steht jetzt als eigene Beschriftung auf dem Stromfluss Haus→Knotenpunkt.
  * Die durchgehende Punkte-Animation vom Haus bis zum jeweiligen Verbraucher war seit der letzten Überarbeitung unterbrochen (der gemeinsame Bus-Abschnitt war rein statisch). Jetzt bekommt der Bus wieder eine eigene, durchgehende Animation - aufgeteilt in 3 Segmente (Haus→Knoten, Knoten→oben für Wärmepumpe/Auto, Knoten→unten für Sonstiges/Haushalt) mit jeweils plausibler eigener Geschwindigkeit, statt einer einzelnen Linie über den ganzen Bus mit uneindeutiger Fließrichtung.
  * Zeitstempel-Anzeige bei veralteten Sensorwerten: Wechselrichter-Flüsse (Grid/PV/Battery/Household) zeigen den Zeitstempel, sobald der Wert älter als 1 Minute ist; übrige HA-Sensorwerte (Wärmepumpe, Innentemperatur, Auto-Ladestand) ab 10 Minuten. Werte, die nicht direkt aus HA kommen (Strompreis), bleiben unverändert ohne Zeitstempel. Dafür führt `homeassistant_adapter.EntityState` jetzt `last_updated` mit, und `compute_energy_flow_data` liefert es je Feld mit aus.
  * kW-Wert bei horizontalen Flüssen (Grid, Haus→Knoten) steht jetzt mittig über der Leitung statt daneben; bei vertikalen Flüssen (Batterie) bleibt die Beschriftung wie zuvor neben dem Icon. Strompreis bleibt über dem Mast, Batterie-SOC/-Modus bleiben neben dem Batterie-Icon.
  * Mobile Lesbarkeit: `.energyFlowLabel`-Schriftgröße wird unter 600px per Media Query von 13px auf 16px angehoben (Zeilenabstand jetzt `em`-basiert statt fest 14px, damit mehrzeilige Labels dabei nicht überlappen); Verbraucher-Spalte etwas nach links gerückt, damit die längeren Statuszeilen (Wärmepumpe/Auto) bei größerer Schrift nicht über den rechten Rand hinauslaufen.

## 0.0.44.14

* **Kritischer Fix:** `compute_car_presence_forecast(hours=...)` hatte zwei interne Schleifen, die trotz des neuen `hours`-Parameters weiterhin fest auf `48` verdrahtet waren - bei `hours=49` (der übliche Fall, `optimizer_period=48 + 1` Puffer) führte das zu `IndexError: list index out of range` in `build_ev_optimizer_fields`. Dadurch schlug **jeder** `/trigger`-Aufruf (Button "Verbindung testen" wie auch der stündliche Cron-Job) mit HTTP 500 fehl - der stündliche Bubble-Sync lief seit Einführung in 0.0.44.8 nie erfolgreich durch. Live per `ha_get_logs(source=supervisor)` gefunden und verifiziert.

## 0.0.44.13

* "Auto laden"-Stufen (1./2./3.): Der Verbindungspunkt auf der Linie sitzt jetzt exakt vertikal mittig zur Zeile, statt einen festen `top`-Wert zu schätzen, der nicht immer genau passte.
* "PV: Einspeisung begrenzen" und "Verbrauch begrenzen §14a" sind jetzt reine Steuerungen ohne Sensor-Gegenstück: aus der Sensor-Zuordnungstabelle entfernt, "Direkt steuern" als Variante entfernt (nur noch HA-Automation). Serverseitig über `AUTOMATION_ONLY_CONTROL_KEYS`/`resolve_control_variant` abgesichert, damit ein evtl. gespeicherter "direct"-Wert nicht mehr greift. Dabei einen Bug gefunden und mitbehoben: Der Konfigurations-Speichern-Endpunkt hätte bei *jedem* Speichern die HA-Automation-Zuordnung dieser beiden Steuerungen unbeabsichtigt auf leer zurückgesetzt (Skript-Sync-Schleife lief unconditional für alle number-Steuerungen).

## 0.0.44.12

* Sensor-Zuordnungsfelder (Konfigurationsseite): eigener, immer sichtbarer Dropdown-Pfeil (ganz rechts) statt des browsereigenen, der bei `list=`-Inputs bisher nur bei Hover deutlich zu sehen war (und in Firefox gar nicht existiert). "×"-Löschen-Button sitzt jetzt links daneben, beide vertikal mittig am Feld ausgerichtet.

## 0.0.44.11

* Energiefluss-Widget, weitere Korrekturen: Haus jetzt wirklich horizontal UND vertikal zentriert (breiterer viewBox, 1100x560 statt 940x560), größerer Abstand Haus↔Sonne/Batterie, Sonne nochmal größer. Sammelbus/Trunk in einen eigenen, statischen (grauen, punktlosen) Pfad ausgelagert - vorher zeichnete jeder Verbraucher seine eigene Kopie des gemeinsamen Leitungsstücks mit, wodurch sich dort mehrere unabhängig schnelle Punktanimationen überlagerten und "ungleichmäßig" wirkten. Trunk auf Rückmeldung hin nochmal deutlich verlängert, Knotenpunkt nach rechts verschoben. Fließgeschwindigkeit insgesamt deutlich gedrosselt (wirkte zu unruhig). "Sonstiges Gerät"-Leitung/Label laufen nicht mehr ins vergrößerte Stecker-Icon hinein. Batterie-Beschriftung jetzt vertikal mittig am Icon (statt festem Offset, unabhängig von 2 oder 3 Textzeilen). Auto-Ladestand-Zeile beginnt jetzt mit "Ladestand: ".
* Konfigurationsseite: "Optimierungszeitraum" und "Gaspreis" (gehört zu einem noch nicht implementierten "Blockheizkraftwerk"-Gerät) haben vorerst kein Eingabefeld mehr - Optimierungszeitraum bleibt serverseitig beim Default 48h. "Allgemein"-Block heißt jetzt "Strom".
* Wechselrichter-Sensor-Dropdowns (PV-Powerflow) filtern jetzt nach Einheit (W/kW, plus "nicht erreichbar") statt nach `device_class: power` - Letzteres ließ auch binäre Sensoren mit HAs `binary_sensor`-Device-Class "power" (an/aus "zieht Strom", kein numerischer Wert) fälschlich durch.
* Neues, kompakteres Icon in der Navigationsleiste (ersetzt das breitere Wortmarken-Logo).

## 0.0.44.10

* Energiefluss-Widget überarbeitet: Sonne jetzt zentriert über dem Haus (statt fester Position), Batterie senkrecht darunter/darunter der Sonne. Sammelbus zu den Verbrauchern kürzer, individuelle Leitungen zum jeweiligen Gerät länger. Leitungen sind jetzt immer sichtbar (grau/inaktiv statt komplett unsichtbar), auch wenn gerade kein Strom fließt (z.B. Wärmepumpe aus, Auto abwesend) - Netzleitung nutzt dafür eine Bagatellgrenze von 0.1 kW. Neue Animation: statt einer grün gestrichelten Linie wandern kleine leuchtende Punkte auf der (grauen) Leitung entlang, Geschwindigkeit logarithmisch zur Leistung (Bezugspunkt 10 kW, keine harte Obergrenze). "Sonstiges Gerät"-Icon vergrößert, war im Vergleich zu den anderen Geräte-Icons zu klein.

## 0.0.44.9

* Neue Konfigurationsfelder für die `staticConfig`-Hälfte von `addon_sensor_data_JSON`: Wärmepumpe (Typ, Wohnfläche, Energieeffizienz, Warmwasser-Speichergröße, max. Leistung, max. Vorlauftemperatur, Heizkurve Niveau/Steigung, Heizungspuffer), Batterie (Kapazität, min. Ladestand), Auto (Ziel-Ladestand normal - Batteriegröße nutzt weiterhin das bestehende Zahlenfeld, wird beim Senden auf die nächstgelegene Bubble-Option gerundet) sowie ein neuer "Allgemein"-Block oberhalb der Geräte-Kacheln (Optimierungszeitraum, Gaspreis, Stromgrundlast, Strompreis Ein-/Verkauf). `Electricity Base Load` bettet den kWh-Wert direkt im gesendeten Text ein (`label__wert`, wie bei `Heating Buffer`), damit Java dafür keinen zusätzlichen Bubble-Aufruf braucht.
* Behebt nebenbei einen nicht geschlossenen `<div id="config"/>` in `index.html`, der `deviceSections`/`notificationSection`/den Aktions-Bereich unbeabsichtigt als Kinder verschachtelt hätte, sobald dieser Block erstmals befüllt wird.

## 0.0.44.8

* Ersetzt den alten stündlichen `addon_sensor_data`-Sensor-Sync (`sync_all_sensors`/`send_sensor_values`) durch `update_site_addon`: `sync_site_data()` baut jetzt `liveValues` (aus den bestehenden Sensor-Mappings, `SyncService.collect_live_values()`) plus die EV-Prognosefelder (`build_ev_optimizer_fields`, siehe 0.0.44.7) zu einem `addon_sensor_data_JSON` zusammen und schickt das als Ganzes. Betrifft sowohl den stündlichen Cron-Job als auch den "Verbindung testen"-Button (`/trigger`). `staticConfig` fehlt hier noch (keine Konfigurationsseite dafür), `update_location_addon` (Latitude/Longitude) ist ebenfalls noch nicht angebunden.

## 0.0.44.7

* Vorarbeit für den Bubble-JSON-Sync (`addon_sensor_data_JSON`): `compute_car_presence_forecast` nimmt jetzt einen `hours`-Parameter (Dashboard-Route bleibt bei 48h); neue `build_ev_optimizer_fields` leitet daraus `ev_usage_h`/`d_ev_kwh` für den Julia-Optimizer ab (leer, wenn kein EV/Wallbox konfiguriert ist, sonst pro Stunde ein Verbrauchswert plus kompakte Liste der Abwesenheitsstunden - mit Fallback, falls die Prognose innerhalb der optimizer_period nie über die Weg-Wahrscheinlichkeits-Schwelle kommt, damit shyft nicht fälschlich "kein EV" annimmt). Noch nicht an einen Endpunkt/Trigger angebunden.

## 0.0.44.6

* Energiefluss-Widget: Haus-Bildausschnitt per Pixelanalyse des Originalbilds neu vermessen (links 0,45→0,40, oben 0,22→0,28) - der vorherige Ausschnitt schnitt bereits in die Hauswand hinein ("Haus abgeschnitten"); Sonne/Mond-Symbol von ganz rechts in die freie Lücke zwischen Haus und Verbraucher-Spalte verschoben (520/42 statt 870/45)

## 0.0.44.5

* Die Wallbox-Obergrenze (aus "Max. Anzahl an Phasen"/"Max. Stromstärke pro Phase") sitzt jetzt direkt in `execute_car_charge_start` statt nur im lokalen PV-Überschussladen-Regelkreis - damit gilt sie auch für shyft-powers eigene Cloud-"Auto laden"-Aktionen, die dieselbe Funktion direkt aufrufen und bisher nicht gedeckelt waren (live beobachtet: 32A angefordert, weit über dem Stromkreislimit)

## 0.0.44.4

* PV-Überschussladen-Regelkreis: jede Session ist jetzt auf die volle Stunde befristet (endet spätestens zur nächsten vollen Stunde), statt unbegrenzt weiterzulaufen. Läuft die Frist ab, wird die Session sauber beendet; eine bereits abgelaufene Session wird nie wieder aktiv genommen - stattdessen wird bei weiterhin vorliegendem Überschuss eine genuin neue Session eröffnet. Solange eine Session noch läuft, wird weiterhin einfach ihr Zielwert aktualisiert (kein Stop/Start-Zyklus bei jedem Tick)

## 0.0.44.3

* PV-Überschussladen-Regelkreis: neue Konfigurationsfelder "Max. Anzahl an Phasen" (1/3, vorbelegt 3) und "Max. Stromstärke (pro Phase)" (vorbelegt 16A) unter Wallbox begrenzen jetzt den maximal angeforderten Ladewert - vorher konnte der Regelkreis bei anhaltender Einspeisung unbegrenzt weiter aufaddieren und Werte weit jenseits dessen anfordern, was die Wallbox überhaupt zulässt (beobachtet: 180A/41kW, durchgehend von Easee mit 400 Bad Request abgelehnt). Außerdem wird der Zielwert nicht mehr aktualisiert, wenn der Wallbox-Befehl fehlschlägt - vorher baute jeder fehlgeschlagene Versuch auf dem vorherigen (ungültigen) Wert weiter auf, statt zurückzufallen

## 0.0.44.2

* Energiefluss-Widget: Hausbild-Ausschnitt schneidet jetzt auch von oben zu (nicht nur von links), damit die schräg laufende Freileitung im Bild vollständig verschwindet, nicht nur der Mast-Pfosten; Batterie-Grafik deutlich verkleinert (war viel zu groß); Sonne/Mond-Symbol repariert (der Mond-Sichel-Pfad war durch einen ungültigen Bogenradius unsichtbar); Netz-Werte sitzen jetzt oberhalb statt unterhalb des Mastes, mit mehr Abstand zum Haus; die Wärmepumpen-Leitung animiert nur noch, wenn sie tatsächlich läuft (vorher auch im "Aus"-Zustand, was wie eine falsche Verbindung wirkte)

## 0.0.44.1

* Energiefluss-Widget: mehrere Layout-Korrekturen anhand eines echten Screenshots - der Strommast im Hausbild ist ausgeblendet (per Bildausschnitt), stattdessen steht wieder ein eigener, animierter Strommast davor; die Batterie-Fluss-Linie überschnitt sich mit der Leitung zu Wärmepumpe/Auto (Batterie steht jetzt unterhalb statt neben dem Haus, dadurch auch kein Layout-Konflikt mehr); ein fehlender Haushaltsstrom-Wert zeigte einen bedeutungslosen Strich statt einfach nichts anzuzeigen; Temperaturwerte werden jetzt einheitlich mit einer Nachkommastelle dargestellt. Batterie-Grafik zudem größer

## 0.0.44.0

* Energiefluss-Widget: eigene Illustrationen von shyft-power.com statt selbst gezeichneter Icons - Haus (3 Varianten je nach PV/Batterie), Batterie (5 Ladestufen), Wärmepumpe und Auto/Wallbox sind jetzt echte Bilder. Der farbige Himmel/Rasen-Hintergrund ist wieder weg, das Widget bleibt dafür bewusst immer hell (unabhängig vom Dark Mode der restlichen Seite), da die Bilder keinen transparenten Hintergrund haben. Die animierten Stromfluss-Linien sind unverändert erhalten geblieben

## 0.0.43.0

* Energiefluss-Widget: Haus, Batterie, Wärmepumpe, Auto und Wallbox sind jetzt echte isometrische 3D-Objekte (Standard-Isometrie-Projektion mit heller/mittlerer/dunkler Flächenschattierung je Objekt) statt flacher 2D-Formen - Strommast, Stecker-Symbol und Blitz-Symbol bleiben bewusst flache Icons (wie in den meisten isometrischen Dashboards üblich)

## 0.0.42.2

* Fix: Energiefluss-Widget - die Leitung zur Wärmepumpe lief teils quer durchs Wallbox-Icon. Alle vier Verbraucher (Wärmepumpe, Wallbox, Sonstiges Gerät, Haushaltsstrom) gehen jetzt vom selben Hausaustrittspunkt über einen gemeinsamen Bus ab, der sich erst kurz vor der jeweiligen Reihe aufteilt

## 0.0.42.1

* Energiefluss-Widget: alle Icons deutlich detaillierter gestaltet (Haus mit Fenster/Tür/Dachschattierung, Batterie als moderner Speicher-Pack mit Status-LED, Strommast als Gittermast, Wärmepumpe als Außengerät mit Lüftungsgitter, Auto mit rundem Karosserie-Umriss, eigenes Ladesäulen-Symbol neben dem Auto) statt einfacher geometrischer Grundformen, mit Schlagschatten und einer Himmel/Rasen-Hintergrundszene, in die alles eingebettet ist

## 0.0.42.0

* Neu: Energiefluss-Widget oben auf dem Dashboard - eine live-animierte Hausgrafik mit den aktuellen Werten von Netz, PV, Batterie, Wärmepumpe, Auto/Wallbox, Sonstigem Verbraucher und Haushaltsstrom. Stromfluss-Linien sind animiert (schneller bei mehr Leistung, nie ganz angehalten), der Wärmepumpen-Ventilator dreht sich, wenn sie läuft, und das Auto wird je nach Status anders dargestellt (abwesend/eingesteckt/lädt). Jedes Gerät erscheint nur, wenn es tatsächlich als Integration ausgewählt ist. Alle Icons sind selbst gezeichnet (kein externes Bildmaterial)
* Neu: Eingabefeld "Verbrauch (kWh/100km)" unter "Auto" - zusammen mit der Akkukapazität die Grundlage für die Reichweitenanzeige im neuen Widget (künftig auch für die Umkehrung: gewünschte Reichweite in kWh)
* Neu: Batterie-Vorzeichen (lädt/entlädt) wird automatisch aus dem Verlauf von Ladestand und Leistung erkannt, da das je nach Wechselrichter-Integration unterschiedlich gemeldet wird - mit manuellem Override unter "Batterie", falls die Erkennung mal danebenliegt oder noch keine Datenbasis hat

## 0.0.41.0

* Noch nicht zugeordnete Werte in "Status-Zuordnung" sind jetzt rot umrandet; das Gerät "Wallbox" klappt sich beim Öffnen der Konfiguration automatisch auf, solange eine Zuordnung fehlt (wie bei allen anderen Geräten mit fehlenden Angaben)
* Behoben: ein einmaliger, kaputter Sensorwert ("unknown 0", von einem Easee-Integration-Reload) wurde fälschlich als zuzuordnender Status-Wert angezeigt - Werte, die mit "unknown" beginnen, werden jetzt komplett ignoriert
* Kopf der Seite ist jetzt eine schlanke, beim Scrollen fixierte Leiste mit dem shyft-Logo (verlinkt auf shyft-power.com) statt der großen Überschrift; die kleine Scrollleiste unter den Tabs auf breiten Bildschirmen ist weg (das Swipen der Tab-Leiste auf schmalen Bildschirmen bleibt erhalten)
* Die Anwesenheitsprognose im "Ladestand Auto"-Chart hat jetzt eine kleine Farb-Legende statt eines Bildunterschrift-Texts

## 0.0.40.2

* Changelog liegt jetzt als CHANGELOG.md statt CHANGELOG.adoc vor - Home Assistant Supervisor zeigt diese Datei automatisch im "Changelog"-Dialog des Addons an, damit Updates direkt in Home Assistant nachvollziehbar sind, ohne extra ins GitHub-Repo schauen zu müssen

## 0.0.40.1

* Der Warnhinweis zur Wallbox-Status-Zuordnung ist jetzt allgemein oben auf der Konfigurationsseite zu finden (statt als Banner nur unter "Status-Zuordnung") und erste Instanz einer künftig wachsenden Sammlung an "muss behoben werden, bevor Shyft funktioniert"-Hinweisen (/config/warnings). Er greift jetzt auch bei jedem noch nicht zugeordneten, aus der Integration (deklarierte Statuswerte) oder der Historie bekannten Statuswert, nicht mehr nur beim gerade aktuellen - und erscheint nur, wenn überhaupt eine Wallbox als Gerät ausgewählt ist

## 0.0.40.0

* Neu: Anwesenheits-/Verbrauchsprognose fürs Auto muss nicht mehr wochenlang organisch anwachsen - sobald eine (neue oder geänderte) Status-Zuordnung für "Wallbox: Auto verbunden?" gespeichert wird, rekonstruiert das Addon die Historie rückwirkend direkt aus Home Assistants Sensor-Historie (so weit der Recorder zurückreicht, i.d.R. mindestens 10 Tage)
* Neu: Warnhinweis unter "Status-Zuordnung", wenn der gerade aktuelle Wallbox-Status noch nicht zugeordnet ist - das blockiert nämlich nicht nur die Prognose, sondern lässt z.B. auch die PV-Überschussladen-Rückfalllogik ohne jede Fehlermeldung gar nicht erst starten
* Neu: die Verbrauchsprognose markiert jetzt Stunden mit "~", für die (noch) zu wenig Datenbasis vorliegt (Cold-Start oder wenig Historie für diesen Wochentag/Stunde-Zeitpunkt), statt eine scheinbar präzise Zahl ohne Kontext zu zeigen

## 0.0.39.1

* Behoben: die Erkennung der beobachteten Status-Werte für "Wallbox: Auto verbunden?" (Status-Zuordnung) konnte nie mehr als den gerade aktuellen Wert anzeigen. Ursache war ein fehlendes URL-Encoding beim Abruf der Sensor-Historie - ein "+" in der Zeitzonenangabe wurde von Home Assistant als Leerzeichen interpretiert und die Anfrage deshalb abgelehnt. Betroffene Nutzer sollten unter "Status-Zuordnung" erneut nachsehen, jetzt sollten alle in den letzten 10 Tagen beobachteten Werte auftauchen

## 0.0.39.0

* Neu: Fahrverhalten-/Verbrauchsprognose fürs Auto (erste Version) - erweitert die Anwesenheitsprognose um eine dritte Unterscheidung während "nicht eingesteckt": steht (nur Vampire Drain) vs. unterwegs (echter Fahrverbrauch), abgeleitet aus dem Akkustand-Verlauf (Rückgang ≥1%/h = unterwegs). Ein SOC-Anstieg während der Abwesenheit (Laden an einem Schnelllader o.ä., nicht der eigenen Wallbox) wird komplett herausgerechnet, verzerrt also weder die Zustands- noch die Verbrauchsstatistik
* Neu: Eingabefeld "Akkukapazität (kWh)" unter "Auto" - wird benötigt, um Ladestandsänderungen der Autobatterie in kWh umzurechnen
* Die Anwesenheitsprognose im "Ladestand Auto"-Chart zeigt jetzt drei Farben statt einer (grün eingesteckt, grau steht, rot unterwegs); darunter ein aufklappbarer 48h-Zahlenvektor mit der prognostizierten stündlichen Verbrauchsprognose (kWh) - vorerst nur zur Ansicht, das Einspeisen in shyft-powers input_csv folgt erst mit der geplanten Verlagerung der Optimierungslogik ins Addon

## 0.0.38.0

* Neu: dauerhafte Websocket-Verbindung zu Home Assistant (live_entity_watcher.py) - reagiert sofort auf Sensoränderungen statt auf den nächsten Polling-Zyklus zu warten. Aktuell angeschlossen: Netzeinspeisung (löst ab 0,1 kW Änderung sofort eine PV-Überschussladen-Neubewertung aus, statt bis zu 5 Minuten zu warten) und Wallbox-Verbindungsstatus (sofortiger Log-Eintrag für die Anwesenheitsprognose + sofortige PV-Überschuss-Neubewertung, z.B. bei Abstecken). Die bisherigen Polling-Jobs laufen als Sicherheitsnetz weiter, falls die Websocket-Verbindung mal steht; die Sensor-Zuordnung wird bei jedem automatischen Reconnect (alle 30 Minuten oder bei Verbindungsabbruch) neu aus der Konfiguration gelesen, wirkt eine Änderung also ohne Addon-Neustart
* Eine Sperre verhindert, dass ein live ausgelöster und ein zeitgesteuerter Regelkreis-Tick gleichzeitig laufen und sich dabei gegenseitig überschreiben (z.B. zwei parallel gestartete Ladesessions)

## 0.0.37.0

* Neu: PV-Überschussladen-Rückfalllogik fürs Auto - läuft unabhängig von shyft-powers eigener PV-Prognose-basierter "Auto laden"-Aktion. Startet, wenn der Wechselrichter ins Netz einspeist (Schwelle -0,3 kW mit Heimspeicher, -1,5 kW ohne) und das Auto ladebereit + "Auto laden" aktiviert ist, und regelt die Ladeleistung danach alle 5 Minuten anhand der aktuellen Einspeisung nach (erhöhen bei fortgesetzter Einspeisung, senken sobald keine mehr da ist). Stoppt bei Heimspeicher-SOC ≤97 % (mit Speicher) bzw. sobald die Mindestladeleistung erreicht und weiterhin keine Einspeisung da ist (ohne Speicher)
* Die Fallback-Ladevorgänge erscheinen wie eigene shyft-Aktionen ("Auto laden" / "PV-Überschussladen") im Gerätesteuerung-Tab, inklusive aufklappbarem Log mit Ladeleistung und Uhrzeit je Regelschritt

## 0.0.36.0

* Unter "PV-Leistung" wird jetzt der verbleibende/volle PV-Ertrag pro Tag angezeigt ("Heute: 3 kWh | Morgen: 27 kWh"), auf ganze kWh gerundet. "Übermorgen" erscheint nur, wenn der PV-Ertrag an diesem Tag in den Daten erkennbar auf 0 gefallen ist (ab 17 Uhr geprüft, deckt auch einen frühen Wintersonnenuntergang ab)

## 0.0.35.1

* Anwesenheitsprognose: neue feste Sicherheits-Heuristik - je länger das Auto ununterbrochen abwesend ist (über eine normale Tagesabwesenheit hinaus), desto stärker wird die gelernte Rückkehrwahrscheinlichkeit gedeckelt, unabhängig davon, ob dafür schon eine vergleichbar lange Abwesenheit in der Historie beobachtet wurde (z.B. beim ersten Urlaub)
* Anwesenheitsprognose berücksichtigt jetzt zusätzlich den Akkustand (falls "EV - SOC" zugeordnet ist): ein leerer Akku erhöht die Einsteck-Wahrscheinlichkeit leicht, bewusst mit begrenztem Einfluss

## 0.0.35.0

* Neu: Anwesenheitsprognose fürs Auto (erste Version) - lernt aus der Historie des Sensors "Wallbox: Auto verbunden?", wann das Auto typischerweise eingesteckt ist (Wochentag/Stunde-Muster, reagiert auch kurzfristig auf eine unerwartete aktuelle Abwesenheit/Anwesenheit)
* Neu: unter "Wallbox: Auto verbunden?" können die bei dir tatsächlich vorkommenden Sensor-Statuswerte (z.B. "awaiting_authorization") einmalig als "Auto kann laden" oder "Auto kann nicht laden" zugeordnet werden - nötig, weil jede Wallbox-Integration ihr eigenes Vokabular für diesen Status verwendet
* Die Prognose für die nächsten 48 Stunden wird als Balken im "Ladestand Auto"-Diagramm auf dem Dashboard angezeigt (dunkler = wahrscheinlicher eingesteckt)

## 0.0.34.1

* Ladestand Heimspeicher/Auto: Y-Achse ist jetzt fix auf 0-100 % skaliert, statt sich am tatsächlichen Wertebereich zu orientieren

## 0.0.34.0

* Strompreis- und Raumtemperatur-Titel zeigen die Einheit jetzt in einer Klammer zusammen mit der Zusatzangabe ("Bezug, Cent/kWh" bzw. "Ziel, °C")
* Behoben: Springt der Strompreis über eine Farbschwelle (z.B. von 20 auf 31 Cent), wird die Verbindungslinie jetzt an der Schwelle farblich geteilt statt komplett in der falschen Farbe zu erscheinen
* Tageswechsel-Markierung in allen Diagrammen deutlicher sichtbar (dickere Linie, fettere Beschriftung)
* Raumtemperatur (Ziel) wird jetzt als Stufenfunktion und auf ganze Grad gerundet dargestellt
* Warmwasser sowie Ladestand Heimspeicher/Auto sind jetzt farbcodiert: grün bei Anstieg, grau bei kleinem Rückgang, rot bei stärkerem Rückgang (Schwelle 1 °C/h bzw. 0,1 %/h)

## 0.0.33.1

* Ladestand Auto: Wert war fraktional (0-1) statt Prozent - wird jetzt wie Ladestand Heimspeicher als 0-100 % dargestellt

## 0.0.33.0

* Neu: Die Variante "HA-Automation" (deine selbst erstellte Automation triggern statt eine Entität direkt zu steuern) ist jetzt auch bei "PV: Einspeisung begrenzen", "Verbrauch begrenzen §14a", "Warmwasserbereitung" und "Sonstiger Verbraucher" wählbar (Dropdown "Varianten")
* "Sonstiger Verbraucher": bei "HA-Automation" gibt es zwei Automationsfelder (Start/Ende); der Toggle beim Testen ist einem einzelnen Button gewichen, der bei jedem Klick zwischen Start und Ende wechselt

## 0.0.32.0

* Dashboard: ist jetzt der Standard-Tab beim Öffnen; die Tab-Leiste lässt sich horizontal swipen/scrollen, damit "Konfiguration" auf schmalen Bildschirmen erreichbar bleibt; Diagramm-Beschriftungen sind auf Mobilgeräten größer
* Strompreis wird jetzt in Cent/kWh angezeigt (statt €/kWh) und dreifarbig dargestellt (rötlich über 35 Cent, grün bis 25 Cent, dazwischen grau)
* Alle Diagramme: Tooltip mit dem genauen Wert bei Hover (Desktop) bzw. Tippen (Mobile); ein gestrichelter senkrechter Strich markiert jeden Tageswechsel
* PV-Leistung: Y-Achse beginnt jetzt bei 0 (keine negativen Werte mehr durch die Achsen-Rundung)
* Neu: Vier weitere Diagramme aus shyft-powers Optimierer-output_csv - Raumtemperatur (Ziel), Warmwasser, Ladestand Heimspeicher, Ladestand Auto
* "Auto laden": Zahlenfelder außer der Amperezahl (z.B. "minutes") werden jetzt nicht mehr angezeigt, sobald ein Amperezahl-Feld erkannt wurde - der zuletzt gespeicherte Wert bleibt aktiv, ohne dass ein Eingabefeld dafür nötig ist
* Neu: "Auto laden" kann jetzt auch über eine eigene Home-Assistant-Automation gesteuert werden (Variante "HA-Automation") - die Automation wird beim Start bzw. Ende der Aktion getriggert, mit dem Zielwert als {{ target }} und "start"/"stop" als {{ phase }}

## 0.0.31.2

* "Strompreis (Bezug)" wird jetzt als Stufenfunktion dargestellt (Wert bleibt bis zur nächsten Stunde konstant, statt zwischen zwei Stunden zu verlaufen) - passend dazu, dass sich der Preis stündlich ändert. Außentemperatur und PV-Leistung bleiben unverändert als geglättete Linie

## 0.0.31.1

* Die Dashboard-Diagrammdaten (input_csv) werden jetzt stündlich im Hintergrund von shyft-power abgerufen und lokal zwischengespeichert (zusammen mit dem stündlichen Aktions-Abruf), statt bei jedem Öffnen des Dashboard-Tabs live abgefragt zu werden

## 0.0.31.0

* Neu: Tab "Dashboard" (vor "Gerätesteuerung") mit drei Diagrammen für die nächsten Stunden - Strompreis (Bezug), Außentemperatur und PV-Leistung. Die Daten kommen aus shyft-powers Optimierer-Rohdaten (input_csv); die Zeitachse startet bei creation_date, abgerundet auf die volle Stunde, mit einem Wert pro Stunde

## 0.0.30.1

* Aufklapp-Pfeil bei den Gerätekacheln ist jetzt größer und oben rechts statt oben links
* Der Verbindungsstrich bei "Auto laden" läuft jetzt durchgehend neben allen drei Schritten (statt nur als kurzer Verbinder in den Lücken), mit einem Punkt an jedem Schritt

## 0.0.30.0

* Neu: "Warmwasserbereitung" bekommt einen eigenen Befehl-Auswahl analog zu "Auto laden" (Dropdown, gefiltert auf die Wärmepumpen-Integration deines gewählten Geräts, Geräte-ID automatisch befüllt) statt einer selbst zu bauenden Home-Assistant-Automation - einfache Einzelaktion, kein mehrstufiger Prozess. Dazu ein "Test: Warmwasserbereitung"-Button, der den Sensor "Warmwassermodus aktiviert?" nach dem Auslösen anzeigt
* Fix: "2. Amperezahl setzen" erkennt das Feld für die Amperezahl jetzt zuverlässig an dessen deklarierter Einheit (z.B. "A") statt über eine Checkbox - das betroffene Feld wird automatisch befüllt und gar nicht mehr angezeigt, andere Zahlenfelder (z.B. "minutes") bleiben normale Eingabefelder
* Mobile-Optimierung: Fehlendes Viewport-Meta-Tag ergänzt (Seite wurde auf Handys winzig dargestellt); Sensor-/Aktion-Tabellen brechen unter 600px Breite jetzt in eine gestapelte Ansicht um, statt die Seite horizontal scrollen zu lassen
* Fix: Bei Sensor-Werten ohne Einheit (z.B. "on"/"off") stand ein überflüssiges Leerzeichen vor der schließenden Klammer (z.B. "on )" statt "on)")
* Wortlaut: "Befülle die '...'" heißt jetzt "Befülle den Sensor '...'"

## 0.0.29.0

* "Auto laden": Springt die Ziel-Ladeleistung über die 1-/3-Phasen-Grenze (z.B. von 2,3 kW auf 6,9 kW oder umgekehrt), stoppt das Addon den Ladevorgang jetzt zuerst und wartet 10s, bevor es die neue Phasenzahl setzt - Wallboxen können die Phase nur wechseln, während gerade nicht geladen wird. Erkannt wird das am Sensor "Wallbox - Ladestrom" (aktuelle Ladeleistung) im Vergleich zum neuen Zielwert; ist der Sensor nicht zugeordnet oder sein Wert nicht lesbar, wird sicherheitshalber immer zuerst gestoppt

## 0.0.28.1

* Fix: Bei "2. Amperezahl setzen" wurde die berechnete Amperezahl in das zuletzt durchlaufene Zahlenfeld des gewählten Befehls geschrieben, unabhängig davon, ob dieses Feld überhaupt für die Stromstärke gedacht war (z.B. bei easee.set_charger_dynamic_limit landete sie im "minutes"-Feld statt in "amps", "amps" blieb leer). Zahlenfelder bekommen jetzt eine eigene Checkbox "automatisch aus berechneter Amperezahl" - nur die dort markierten Felder werden befüllt, alle anderen (z.B. "minutes") bleiben normale, manuell einzutragende Felder

## 0.0.28.0

* "Auto laden" setzte bislang keine Amperezahl an der Wallbox, obwohl sie aus dem Ziel-kW-Wert berechnet wurde - die berechnete Amperezahl wird jetzt tatsächlich gesendet. Dafür neuer Zwischenschritt "2. Amperezahl setzen" (Variante heißt jetzt "Dreistufig" statt "Zweistufig"): Entität auswählen (Dropdown, gefiltert auf Entitäten mit Einheit "A"), das zugehörige Befehlsfeld wird automatisch mit dem berechneten Wert befüllt
* Generische Home-Assistant-Befehle wie z.B. number.set_value (die ihre Entität nicht als eigenes Feld, sondern als "Ziel" deklarieren) bekommen jetzt ebenfalls ein Entity-Auswahlfeld angeboten - vorher gab es dafür gar keine Eingabemöglichkeit
* Zwischen allen drei Schritten (Phasenanzahl, Amperezahl, Ladevorgang starten) liegen jetzt 10s Pause statt 5s nur zwischen Phasenanzahl und Start - ein Test hat gezeigt, dass die Phasenumschaltung bei zu eng getakteten Befehlen von der Wallbox nicht übernommen wurde

## 0.0.27.0

* Schlägt ein Test-Button (Sensor/Aktion-Kacheln, "Auto laden") fehl, meldet das Addon den Fehler jetzt zusätzlich an shyft-power (Nutzer, Kontext, Fehlertyp, Fehlermeldung, aufgerufener Befehl und gesendete Daten) - hilft beim Support, ohne dass Nutzer das Home-Assistant-Log selbst weiterreichen müssen
* Der Text "(wird geprüft...)" nach einem gesendeten "Auto laden"-Befehl ist entfernt, da dafür kein Sensor für die tatsächliche Ladeleistung bekannt ist und sich der Text nie auflöste - das Addon zeigt nur noch, was gesendet wurde

## 0.0.26.1

* Fix: "Auto laden" konnte device_id leer an Home Assistant senden, wenn der Wert schon vor der automatischen Befüllung gespeichert war (z.B. vor dem Update, oder solange noch kein Speichern ausgelöst wurde). Der Aufruf ergänzt device_id jetzt zusätzlich zur Laufzeit direkt aus dem aktuell ausgewählten Wallbox-Gerät, statt sich allein auf den zuletzt gespeicherten Konfigurationsstand zu verlassen

## 0.0.26.0

* Geräte-Kacheln in der Konfiguration sind jetzt ein-/ausklappbar (Pfeil vor der Überschrift). Beim Laden sind unvollständige Kacheln (leere Sensor-/Aktion-Zuordnung, unvollständige "Auto laden"-Variante) automatisch ausgeklappt, vollständige eingeklappt - Kacheln ohne ausgewählte Integration bleiben eingeklappt (nichts zum Anzeigen). Taucht später ein Fehler auf (z.B. eine zugeordnete Entity liefert keinen lesbaren Wert), klappt sich die betroffene Kachel automatisch auf
* "Auto laden": Die device_id (bzw. jedes Feld mit Geräte-Bezug) wird nicht mehr angezeigt - sie ist immer eindeutig die des bereits ausgewählten Wallbox-Geräts und wird beim Speichern automatisch gesetzt
* Der verbindende vertikale Strich läuft jetzt nicht mehr neben "1. Phasenanzahl setzen"/"2. Ladevorgang steuern" selbst, sondern nur noch als kurzer Verbinder in der Lücke dazwischen
* Mehr Logging beim Ausführen eines "Auto laden"-Befehls (welcher Service mit welchen Daten aufgerufen wird, und der Fehler bei einem Fehlschlag) - hilfreich zum Abgleich mit Home Assistants eigenem Log, da dessen REST-Antwort bei einem 500er meist keine weiteren Details enthält

## 0.0.25.0

* "Auto laden": Felder, die eine Home-Assistant-Geräte-ID erwarten (z.B. device_id bei easee.set_charger_phase_mode), werden jetzt automatisch aus der bereits gewählten Wallbox-Integration befüllt (Dropdown statt Freitext) - dafür liefert /integrations jetzt auch die Geräte pro Integration mit
* "Mit 1 Phase laden" / "Mit 3 Phasen laden" statt "Wert für 1 Phase" + separatem Feldnamen, "Ladevorgang starten" / "Ladevorgang beenden" jeweils direkt als Zeilenbeschriftung
* Die beiden Fälle je Schritt sind jetzt sichtbar eingerückt, und ein durchgehender vertikaler Strich verbindet "1. Phasenanzahl setzen" und "2. Ladevorgang steuern" links, um den zusammenhängenden Ablauf zu verdeutlichen

## 0.0.24.0

* "Auto laden" braucht jetzt keine "Ziel-Entity" und keine "Datenfelder (JSON)" mehr. Stattdessen erzeugt das Addon automatisch ein Eingabefeld pro Parameter des gewählten Befehls: Parameter ohne feste Werte (z.B. device_id) bekommen ein einzelnes, gemeinsames Feld; Parameter mit festen Werten (z.B. mode bei easee.set_charger_phase_mode) bekommen ein Dropdown pro Fall - bei "Phasenanzahl setzen" je eins für "1 Phase" und "3 Phasen", bei "Ladevorgang steuern" je eins für "Ladevorgang starten" und "Ladevorgang beenden". Nutzer müssen die tatsächlichen Werte damit nirgends mehr selbst kennen oder eintippen
* "2. Ladevorgang starten" umbenannt in "2. Ladevorgang steuern" und um die "Beenden"-Variante erweitert - der bisher eigenständige Abschnitt "Laden beenden" ist jetzt darin enthalten (ein Befehl, zwei Fälle), inklusive gemeinsamem Test-Button

## 0.0.23.0

* Sensordaten an shyft-power werden jetzt bei Bedarf in die erwartete Einheit umgerechnet (z.B. W → kW, ÷1000), statt die von Home Assistant gelieferte Einheit unverändert durchzureichen. Sensoren ohne numerische Einheit (Modi, An/Aus) bleiben unangetastet
* "Auto laden": 5 Sekunden Pause zwischen "Phasenanzahl setzen" und "Ladevorgang starten" (real wie im Test), damit die Wallbox den Phasenwechsel sicher verarbeitet hat, bevor der Startbefehl kommt
* "Auto laden": Datenfelder-Auswahl zeigt jetzt bei Befehlen mit festen Wertebereichen (z.B. easee.set_charger_phase_mode) ein Dropdown mit den echten, von Home Assistant gemeldeten Optionen inkl. Klartext-Label, statt dass man die exakten Werte selbst kennen und eintippen muss. Neue Datenfeld-Konvention {"$map": {"1": "1_phase", "3": "3_phase"}} für Felder, die statt der berechneten Zahl einen bestimmten Text erwarten
* "Auto laden": Test jetzt mit zwei festen Buttons ("Test: mit 2,3 kW laden" / "Test: mit 6,9 kW laden") statt Phasenzahl-Eingabefeld - deckt beide Rechenpfade (1-phasig, 3-phasig) ab und durchläuft dieselbe kW-zu-Phasen/Ampere-Berechnung wie eine echte Aktion
* Aktionskarten in der Gerätesteuerung zeigen jetzt das Marken-Icon der zuständigen Integration (von Home Assistants öffentlichem Icon-Verzeichnis brands.home-assistant.io)
* Kleinere Korrekturen: "Auto laden"-Überschrift/Beschriftungen, Platzhaltertexte bei der Befehlsauswahl, veralteter "Nur zur Anzeige"-Hinweis auf dem Gerätesteuerung-Tab entfernt

## 0.0.22.0

* "Auto laden" ruft jetzt echte Home-Assistant-Befehle (Services) statt nur Entities auf - nötig, weil manche Wallbox-Integrationen (z.B. Easee) Phasenwahl/Start/Stopp über eigene Services wie easee.set_charger_phase_mode oder easee.action_command abbilden, nicht über number/button-Entities. Jede Stufe bekommt eine Service-Auswahl (vorgeschlagen werden generische Entity-Services plus alle Services der Domain deiner gewählten Wallbox-Integration), ein optionales Ziel-Entity und ein JSON-Feld für die übrigen Parameter, mit "{value}" als Platzhalter für die berechnete Phasen-/Amperezahl. Neuer Endpoint GET /services listet die Kandidaten inkl. ihrer deklarierten Feldnamen
* "Auto laden"-Überschrift vereinfacht: "Auto laden" statt "Lade-Rezept", Feldbezeichnung "Varianten" statt "Rezept"

## 0.0.21.0

* "Auto laden" bekommt ein Lade-Rezept in der Konfiguration, ohne dass der Nutzer merkt, dass technisch eine Befehlskette läuft: Dropdown "Rezept" (aktuell nur "Zweistufig"), das bei Auswahl zwei Entity-Zuordnungen einblendet - "Phasenzahl setzen" und "Ladevorgang starten" (number/select/button/switch, gefiltert auf diese Domains, Befehl wird passend zur Entity-Domain abgeleitet). Test-Button testet beide Stufen und zeigt danach den Wallbox-Status-Sensor als Erfolgskontrolle. "Laden beenden" ist eine eigene, vom Rezept unabhängige einzelne Entity-Zuordnung (mit eigenem Test-Button), da das herstellerübergreifend meist eine einzelne Aktion ist
* Gerätesteuerung für "Auto laden" ist jetzt ebenfalls scharf: das Addon berechnet aus dem kW-Zielwert einer shyft-power-Aktion die passende Phasenzahl und Amperezahl (230V/Phase, 16A Einphasen-Grenze, Aufrunden auf mind. 6A - noch nicht konfigurierbar, shyft-powers eigene Leistungsgrenzen werden noch nicht ans Addon übermittelt) und ruft dann Phasenzahl- und Start-Entity auf; "Beenden" ruft die Stop-Entity
* Fix: "Auto verbunden?" am Auto entfernt (redundant zum Sensor an der Wallbox, der dieselbe Information liefert) - inklusive des zugehörigen Datenpunkts im stündlichen Sync an shyft-power
* Fix: "Wallbox: Auto verbunden?" filterte Entities nicht mehr nach Einheit - jetzt werden Entities mit kWh/kW/W/A/V/°C/%/Wh ausgeblendet, Text-/Zahl-/Boolean-Zustände bleiben wählbar

## 0.0.20.0

* Drei weitere Aktionen sind jetzt auto-managed (Entity direkt steuerbar, keine eigene Automation nötig), mit Test-Button/-Toggle, Checkmark und Live-Status/-Wert in der Konfiguration - wie bisher schon bei "Heizung Soll-Temperatur": "PV: Einspeisung begrenzen" und "Verbrauch begrenzen (§14a)" (jeweils number/climate-Entity, Test ±1), sowie "Sonstiger Verbraucher" (switch-Entity, Test-Toggle An/Aus statt Buttons)
* Neue Sensor-Zuordnungsfelder dafür: "PV: Einspeisung begrenzen (aktuell)", "Verbrauch begrenzen §14a (aktuell)" unter Wechselrichter, "Sonstiger Verbraucher (aktuell)" unter Sonstiger Verbraucher
* Gerätesteuerung ist jetzt scharf: für diese vier Aktionstypen führt das Addon Start/Ende bei einer shyft-power-Aktion wirklich aus (Entity setzen bzw. ein-/ausschalten), sofern der jeweilige Aktionstyp-Toggle an ist (Default: an) - vorher war das überall nur simuliert/geloggt. Alle anderen Aktionstypen bleiben bis auf Weiteres Platzhalter
* Auto-managed Scripts werden jetzt auch beim Addon-Start neu synchronisiert (nicht nur beim Speichern der Konfiguration), damit ein Neustart oder ein versehentlich gelöschtes Script sich von selbst repariert

## 0.0.19.2

* Benachrichtigungstyp umbenannt: "Geräteverhalten abweichend von Shyft-Steuerung" statt "Gerätestatus..."

## 0.0.19.1

* Handy-Auswahl unter "Benachrichtigungen" ist jetzt ein Dropdown statt Freitext, auf Handys beschränkt (Home Assistant Mobile-App-Integration, per notify-Service - keine Entity nötig). Ein zuvor gespeichertes, aktuell nicht gemeldetes Handy bleibt als Option erhalten ("nicht gefunden"), statt beim nächsten Speichern stillschweigend verloren zu gehen
* Neuer Endpoint GET /notification-targets, neue Adapter-Methode get_mobile_app_notify_targets()

## 0.0.19.0

* Per-Aktionstyp-Toggle in der Konfiguration ("nur simulieren"), default An - ersetzt shyft-powers eigene "(deaktiviert)"-Logik vollständig; der Zustand des Toggles entscheidet jetzt, ob Start/Ende einer Aktion real oder nur simuliert (geloggt) wird. Die reinen "Stopp"-Aktoren (Batterie-Aktion beenden, Auto laden beenden) haben bewusst keinen eigenen Toggle, sie folgen dem Toggle ihres zugehörigen Start-Aktionstyps
* Wird ein Aktionstyp umgeschaltet, während eine passende Aktion gerade läuft, wird sie sofort gestoppt bzw. gestartet, statt auf den nächsten 15-Minuten-Poll zu warten
* Neuer Konfigurationsbereich "Benachrichtigungen": Handy-Zielfeld (Home-Assistant notify-Entity oder -Service) plus an/aus-Schalter pro Benachrichtigungstyp. Erster Typ: "Aktionen starten / beenden" (aktiv). Zweiter Typ "Gerätestatus abweichend von Shyft-Steuerung" ist im 15-Minuten-Poll verdrahtet, aber die eigentliche Abweichungserkennung fehlt noch - die braucht dieselbe pro-Aktion-Logik wie die Start/Ende-Ausführung selbst und folgt in einem späteren Schritt
* Entfernt: das interne "shyftActionsEnabled"-Flag aus 0.0.18.0 (nie in der UI sichtbar) - durch die Aktionstyp-Toggles ersetzt

## 0.0.18.0

* New cron job: polls the shyft-power action queue on the hour and every 15 minutes and fires start/end hooks per action (start: Status "aktiv" and Date Start passed; end: Date End passed, regardless of Status). Both are deduplicated per action id via a persisted set that survives addon restarts, so an extended action (same id, later Date End) doesn't re-fire start, while a superseded ("abgelöst") action - which gets a new id from shyft-power - correctly fires its own start. What start/end actually do per action type is not implemented yet (placeholder logging only), pending a follow-up step
* New "shyftActionsEnabled" config flag (defaults to off, no UI toggle yet) to later gate whether these hooks are allowed to act on real devices
* Fix: saving the configuration form overwrote the whole config file instead of merging, which would have silently wiped the new action-tracking state on every normal save

## 0.0.17.1

* Fix: BUBBLE_URI_TEST (development_mode) still pointed at the old anselmhuewe.bubbleapps.io domain; now https://shyft-power.com/version-test/, so development_mode correctly targets shyft-power's test environment for all workflows including the new action queue

## 0.0.17.0

* Switch the outbound Bubble endpoint from anselmhuewe.bubbleapps.io to shyft-power.com
* New "Gerätesteuerung" tab, alongside the existing config UI now under a "Konfiguration" tab, showing the read-only action queue pulled from shyft-power's new return_actions_to_addon endpoint - grouped by day with a daily savings figure, matching shyft-power's own web UI. Nothing here executes anything on the user's devices yet
* New backend: ShyftAdapter.get_actions() and GET /shyft/actions, using the user id embedded in the shyft_access_key

## 0.0.16.3

* Log heating_target_temp script-sync failures to the addon log instead of swallowing them silently

## 0.0.16.2

* Update "Zieltemperatur (aktuell)" tooltip text
* Fix: config.yaml's version was left at 0.0.16.0 in the previous release even though the code shipped as 0.0.16.1, so Supervisor never offered the update. The version now lives only in config.yaml (app.py reads it at startup) instead of also being duplicated in version.py, removing the class of bug entirely

## 0.0.16.1

* Remove the "Shyft-Sensor / Home Assistant Entity ID" and "Shyft-Aktion / Home Assistant Automation" table headers; replace with clear "Sensoren" / "Steuerung" section headings, with more visual separation before "Steuerung"
* Show a green checkmark next to "Heizung Soll-Temperatur" instead of "Eingerichtet (entity_id)" text
* Sensor entity fields now permanently show "entity_id (state unit)" instead of just the bare id, and refresh automatically every 30s (paused while the tab isn't visible, and skips fields currently being edited)
* Fix: the addon wrote the auto-managed script's config but never told Home Assistant to reload it, so the script entity never actually appeared - now calls script.reload after every write/delete
* Fix: the status check now verifies the script entity itself exists, instead of only checking that the mapped sensor entity is readable
* Fix: value-extraction on save only handled the old "entity_id: state unit" format; now handles "entity_id (state unit)" too

## 0.0.16.0

* First auto-managed action: "Heizung Soll-Temperatur" no longer needs a manually entered automation/script - the addon creates and maintains a script (number.set_value or climate.set_temperature) itself, targeting whatever entity is mapped at "Zieltemperatur (aktuell)"
* New "Test: +1 Grad" / "Test: -1 Grad" buttons with live current-value display to verify the setup actually works
* Addon can now write to Home Assistant (script config API, service calls) - previously read-only. New adapter methods: post/delete_from_homeassistant, put/delete_script_config, call_service, read_entity_numeric_value

## 0.0.15.1

* Add a clear ("×") button to sensor/action entity fields
* Filter sensor entity suggestions by device_class instead of unit_of_measurement (power/battery/temperature/on-off, per field), with a permissive fallback for entities that are unavailable/unknown
* Wärmepumpe integration picker now requires at least one temperature-class sensor, same as the existing power-sensor requirement for Wechselrichter/Batterie
* Fix: the "allow when uncertain" rule no longer lets any integration with one unrelated unavailable entity satisfy every device-class requirement

## 0.0.15.0

* Integration picker is now multi-select (checkboxes + search) instead of one integration per device type, so sensors from several integrations can feed the same device section
* Fix: integration names in the picker no longer show the raw internal ID
* Fix: disable browser autofill on sensor/action entity fields so the browser's own form-fill history no longer bleeds into the entity suggestions
* Add visual separation between the Sensor and Aktion tables within a section

## 0.0.14.3

* Add a cache-busting version query param to app.js so browsers can't keep serving a stale, pre-update copy (the no-cache header in 0.0.14.2 only prevented *future* staleness, it couldn't undo an already-cached copy)

## 0.0.14.2

* Send no-cache headers so the browser always loads the latest app.js/index.html after an addon update

## 0.0.14.1

* Mask SUPERVISOR_TOKEN and SHYFT_ACCESS_KEY in startup logs instead of printing them in plain text

## 0.0.14.0

* KAN-163 : Filter pv history values better (two values for one hour)