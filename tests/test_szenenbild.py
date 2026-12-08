"""Farben und Bewegung aus den Szenendaten lesen - an echten Szenen der H6022."""
import json
import pathlib

from custom_components.govee_lokal import szenenbild

FAELLE = json.load(open(pathlib.Path(__file__).parent / "h6022_faelle.json"))


def test_sunrise():
    bild = szenenbild.lesen(FAELLE["Sunrise"]["param"])
    assert bild["farben"][:3] == ["gelb", "rosa", "orange"]
    assert bild["bewegung"] == [(3, 1)]


def test_einfacher_farbwechsel():
    bild = szenenbild.lesen(FAELLE["typ00"]["param"])          # "Breathe": nur eine Farbliste
    assert len(bild["farben"]) >= 3 and bild["bewegung"] == []


def test_ohne_daten_und_unbekannt():
    assert szenenbild.lesen("") == {"farben": [], "bewegung": []}
    assert szenenbild.lesen("AyYAAQAK") == {"farben": [], "bewegung": []}      # anderes Modell
    assert szenenbild.lesen("QQ==") == {"farben": [], "bewegung": []}          # abgeschnitten


def test_farbnamen():
    assert szenenbild.farbname((255, 0, 0)) == "rot"
    assert szenenbild.farbname((0, 255, 0)) == "grün"
    assert szenenbild.farbname((58, 134, 255)) == "blau"
    assert szenenbild.farbname((255, 255, 255)) == "weiß"
    assert szenenbild.farbname((1, 1, 1)) == ""
