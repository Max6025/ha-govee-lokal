# Govee Lokal

Home-Assistant-Integration für Govee-Lampen mit LAN-Schnittstelle – ohne Bridge, ohne MQTT, ohne
Anmeldung mit dem Govee-Konto. Entstanden für die Govee Table Lamp 2 (H6022).

## Was wie läuft

| Funktion | Weg | Braucht |
|---|---|---|
| Ein/Aus, Helligkeit, Farbe, Farbtemperatur | lokal (UDP im eigenen Netz) | „LAN-Steuerung“ in der Govee-App |
| Zustand (auch nach Bedienung per App oder Taste) | lokal, alle 10 s und nach jedem Befehl | – |
| Fertige Szenen (bei der H6022: 96) | lokal; der Katalog wird einmal geholt und gemerkt | – |

Szenen brauchen je nach Modell eine eigene Kodierung. Hinterlegt sind H6022, H6052, H6061, H6065, H6066,
H6092, H610A, H6079, H70C4 und H16B0; alle anderen Modelle bekommen die übliche Form.
| Segmentfarben | Govees offizielle Schnittstelle | API-Schlüssel |
| Musikmodi (mit Empfindlichkeit und Auto-Farbe) | Govees offizielle Schnittstelle | API-Schlüssel |
| Eigene (DIY-)Szenen und Schnappschüsse | Govees offizielle Schnittstelle | API-Schlüssel |

Die offizielle Schnittstelle arbeitet mit einzelnen Aufrufen und dem API-Schlüssel. Es gibt keine
Sitzung, die ablaufen könnte, und keine Anmeldung mit Mail und Passwort. Fällt das Internet aus, läuft
alles Lokale weiter; die gemerkten Listen bleiben erhalten.

Wechselt die Lampe ihre IP-Adresse, findet die Integration sie über die Suche im Netz wieder.

## Einrichten

1. In der Govee-App bei der Lampe „LAN-Steuerung“ einschalten.
2. Integration „Govee Lokal“ hinzufügen – die Lampe wird im Netz gefunden.
3. Für Segmente, Musik und eigene Szenen: in den Einstellungen der Integration den Govee-API-Schlüssel
   eintragen.

Der UDP-Port 4002 kann nur von einem Programm belegt werden: govee2mqtt oder die eingebaute Integration
„Govee lights local“ müssen dafür beendet sein.

## Effektnamen

Fertige Szenen heißen `Kategorie · Name – Farben`, zum Beispiel `Natur · Sunrise – gelb/rosa/orange`, und
stehen in Govees Reihenfolge der Kategorien. Die Farben liest die Integration aus den Szenendaten
(`szenenbild.py`); Govee beschreibt die Szenen nirgends. Der bloße Name (`Sunrise`) wird als Effekt
ebenfalls angenommen. Läuft eine Szene, zeigt das Attribut `bewegung` ihre Bewegungs-Kennzahlen –
Szenen mit denselben Zahlen bewegen sich gleich und unterscheiden sich in Bild und Farben.

Von Szenen mit gleicher Bewegung steht nur eine in der Liste (bevorzugt eine weihnachtliche, sonst die
erste im Katalog); abschaltbar in den Einstellungen. Die ausgeblendeten nennt das Attribut
`szenen_ausgeblendet`, sie lassen sich über ihren Namen weiter aufrufen.

## Entitäten

- **Licht** (die Lampe): Effekte = Szenen, dazu `Musik: …`, `Eigene: …`, `Schnappschuss: …`.
  Attribute `adresse`, `segmente`, `cloud` (Zustand der Cloud-Verbindung).
- **Licht „Segment 01…n“**: Farbe je Segment. Die Lampe meldet Segmentfarben nicht zurück, gezeigt wird
  der zuletzt gesetzte Stand.
- **Zahl „Musik-Empfindlichkeit“**, **Schalter „Musik: Farben automatisch“**
- **Taste „Szenenlisten neu laden“** – nach einer neuen eigenen Szene in der Govee-App.

Aktion `govee_lokal.segmente_setzen` stellt mehrere Segmente in einem Befehl:

```yaml
action: govee_lokal.segmente_setzen
target:
  entity_id: light.govee_h6022
data:
  segmente: [1, 2, 3]
  rgb_color: [255, 0, 0]
```

## Tests

```
pip install pytest-homeassistant-custom-component
pytest tests/
```

Das Paketformat der Szenen folgt [wez/govee2mqtt](https://github.com/wez/govee2mqtt) (MIT).
