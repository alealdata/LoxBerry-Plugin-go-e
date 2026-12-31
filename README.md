# LoxBerry-Plugin go-e Charger

Bindet eine go-e Wallbox (Gemini, Gemini flex, HOMEfix ab Firmware 052) in Loxone ein, über die go-e-Cloud oder lokal im Heimnetz.

**[Demo ansehen](https://alealdata.github.io/LoxBerry-Plugin-go-e/)** · **[Anleitung für die Energie AG: API-Key freischalten](https://alealdata.github.io/LoxBerry-Plugin-go-e/energie-ag.html)**

- **Mehrere Lader:** bis zu 8 Wallboxen hinzufügen, umschalten und löschen, jede mit eigenen Loxone-Adressen und eigenem Verlauf
- **Gesamtkosten:** Kosten und Energie aller Lader pro Monat, zusammen und einzeln
- **Gemeinsame Stromgrenze:** teilt den Ladestrom auf, wenn mehrere Autos laden
- **Werte:** Ladeleistung, Ströme und Spannungen je Phase, Fahrzeugstatus, geladene Energie, Zählerstand, eingestellter und erlaubter Strom, Temperatur, Fehler, Grund für Laden oder Nichtladen
- **Befehle:** starten, stoppen, Automatik, Ladestrom, 1-/3-phasig, Energielimit, Lademodus (Eco, Basic, Daily Trip)
- **Ladeverlauf:** Energie, Dauer und Kosten je Ladung und Monat, mit festem Strompreis oder dem aktuellen Preis über MQTT (etwa aus dem Plugin Strommanager)
- **Handy-Seite:** eigene Seite im App-Stil über einen geheimen Link oder QR-Code, ohne LoxBerry-Anmeldung, auf Wunsch nur zum Ansehen
- **Übertragung:** MQTT und UDP, mit Vorlagen für Loxone Config

## Voraussetzungen

- LoxBerry ab 3.0
- Seriennummer der Wallbox und das API-Token der go-e-Cloud. Das Token steht in der go-e App unter „Internet“, „Erweiterte Einstellungen“; dort muss die Cloud-API eingeschaltet sein. Verwaltet ein Anbieter die Wallbox, muss er beides freigeben.
- Alternativ die lokale HTTP-API v2, in der go-e App eingeschaltet

## Stand

Bisher mit einer simulierten Wallbox getestet, noch nicht an einem echten Gerät. Rückmeldungen bitte als Issue.

## Installation

ZIP aus dem [neuesten Release](https://github.com/alealdata/LoxBerry-Plugin-go-e/releases/latest) in der LoxBerry-Pluginverwaltung hochladen, das Plugin öffnen und unter „Einstellungen“ den Zugang eintragen.

## Entwicklung

- `bin/charger.py` HTTP-API der Wallbox, `bin/goe.py` Dienst, `bin/udp.py` UDP
- Tests: `python -m unittest discover tests`
- Oberfläche mit simulierter Wallbox: `python tests/ui_server.py`
- Demo neu bauen (nach jeder Änderung der Oberfläche): `python demo/make_demo.py`
- ZIP bauen: `build.ps1`

Inoffizielles Projekt, keine Verbindung zur go-e GmbH. Schnittstelle: <https://github.com/goecharger/go-eCharger-API-v2>
