"""Was in einer Szene steckt: welche Farben sie zeigt und wie sie sich bewegt.

Govee beschreibt die Szenen nirgends. Der Parameterblock im Katalog laesst sich aber lesen (bei der
H6022 und verwandten Lampen mit einzeln ansteuerbaren LEDs):

  0x41 | Grundfarbe RGB | Helligkeit | Merker | Anzahl Schichten | Schichten ...
  Schicht: Laenge (2) | 0x03 | Laenge (2) | Anzahl Gruppen | Gruppen | Bewegung (11 Byte)
  Gruppe:  Anzahl LEDs | Farbe RGB | Nummern der LEDs
  Bewegung: Tempo | 0x64 | Art | 0x00 | Variante | ff ff 00 00 00 00

  0x00 | drei Byte | Laenge der Farbliste | Farben RGB ...      (einfache Farbwechsel wie "Breathe")

Daraus kommen die Farbangaben in den Effektnamen. Die Bewegungsart (0 bis 8) ist als Zahl bekannt,
ihre Bedeutung nicht belegt - sie wird deshalb nur als Kennzahl gefuehrt, nicht benannt.
"""
from __future__ import annotations

import base64
from collections import Counter
import colorsys


def farbname(rgb: tuple[int, int, int]) -> str:
    r, g, b = (x / 255 for x in rgb)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    h *= 360
    if v < 0.12:
        return ""
    if s < 0.18:
        return "weiß" if v > 0.6 else "grau"
    if s < 0.45 and v > 0.8 and (h < 40 or h > 330):
        return "rosa"
    for grenze, name in ((15, "rot"), (40, "orange"), (68, "gelb"), (160, "grün"), (200, "türkis"),
                         (255, "blau"), (290, "violett"), (335, "pink"), (361, "rot")):
        if h < grenze:
            return name
    return ""


def lesen(parameter_b64: str) -> dict:
    """Farben (haeufigste zuerst) und Bewegungsarten einer Szene; leer, wenn der Block unbekannt ist."""
    leer = {"farben": [], "bewegung": []}
    if not parameter_b64:
        return leer
    try:
        b = base64.b64decode(parameter_b64)
        gewicht: Counter[str] = Counter()
        bewegung: list[tuple[int, int]] = []
        if b[0] == 0x41:
            grund = farbname(tuple(b[1:4]))
            if grund:
                gewicht[grund] += 40
            p = 7
            for _ in range(b[6]):
                ende = p + 2 + int.from_bytes(b[p : p + 2], "little")
                gruppen = b[p + 5]
                p += 6
                for _ in range(gruppen):
                    anzahl = b[p]
                    name = farbname(tuple(b[p + 1 : p + 4]))
                    if name:
                        gewicht[name] += anzahl
                    p += 4 + anzahl
                schluss = b[p:ende]
                if len(schluss) >= 5:
                    bewegung.append((schluss[2], schluss[4]))
                p = ende
        elif b[0] == 0x00 and len(b) >= 5:
            for i in range(5, 5 + b[4] - 2, 3):
                name = farbname(tuple(b[i : i + 3]))
                if name:
                    gewicht[name] += 1
        else:
            return leer
        return {"farben": [n for n, _ in gewicht.most_common()], "bewegung": sorted(set(bewegung))}
    except (IndexError, ValueError):
        return leer
