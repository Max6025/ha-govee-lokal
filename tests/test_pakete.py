"""Die Szenen-Pakete: geprueft gegen das Beispiel aus govee2mqtt (Szene Forest, Code 212)."""
import json
import pathlib

from custom_components.govee_lokal import pakete

FOREST = "AyYAAQAKAgH/GQG0CgoCyBQF//8AAP//////AP//lP8AFAGWAAAAACMAAg8FAgH/FAH7AAAB+goEBP8AtP8AR///4/8AAAAAAAAAABoAAAABAgH/BQHIFBQC7hQBAP8AAAAAAAAAAA=="
ERWARTET = """
a3 00 01 07 02 03 26 00 01 00 0a 02 01 ff 19 01 b4 0a 0a d9
a3 01 02 c8 14 05 ff ff 00 00 ff ff ff ff ff 00 ff ff 94 12
a3 02 ff 00 14 01 96 00 00 00 00 23 00 02 0f 05 02 01 ff 0a
a3 03 14 01 fb 00 00 01 fa 0a 04 04 ff 00 b4 ff 00 47 ff b3
a3 04 ff e3 ff 00 00 00 00 00 00 00 00 1a 00 00 00 01 02 5d
a3 05 01 ff 05 01 c8 14 14 02 ee 14 01 00 ff 00 00 00 00 92
a3 ff 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 5c
33 05 04 d4 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 e6
""".strip().splitlines()


def test_szene_mit_parameter():
    p = pakete.szene(212, FOREST)
    assert [x.hex(" ") for x in p] == ERWARTET
    assert all(len(x) == 20 for x in p)


def test_h6022_stimmt_mit_den_veroeffentlichten_befehlen():
    """Die H6022 braucht eine eigene Umschreibung des Parameterblocks (0x41 -> 0x58 0x5a, 0x00 -> 0x04)."""
    faelle = json.load(open(pathlib.Path(__file__).parent / "h6022_faelle.json"))
    assert set(faelle) == {"Sunrise", "Rainbow", "typ00"}
    for fall in faelle.values():
        assert pakete.als_base64(pakete.szene(fall["code"], fall["param"], "H6022")) == fall["befehle"]
    # ohne die Modellangabe kaeme ein anderer (bei dieser Lampe wirkungsloser) Befehl heraus
    s = faelle["Sunrise"]
    assert pakete.als_base64(pakete.szene(s["code"], s["param"])) != s["befehle"]


def test_modell_ohne_vorsatz():
    # H610A: der Parameterblock geht unveraendert hinaus (erstes Paket a3 00 01 <Zeilen> 0a 02 ...)
    p = pakete.szene(2381, "CgIkAAAA", "H610A")
    assert p[0].hex(" ").startswith("a3 ff 01 01 0a 02 24 00 00 00")
    assert p[-1].hex(" ").startswith("33 05 04 4d 09")


def test_szene_nur_code():
    p = pakete.szene(42)
    assert len(p) == 1
    assert p[0].hex(" ").startswith("33 05 04 2a 00")
    assert p[0][-1] == 0x33 ^ 0x05 ^ 0x04 ^ 0x2A


def test_grosser_code():
    assert pakete.szene(8478)[0][3:5] == bytes([8478 & 0xFF, 8478 >> 8])


# Ocean, wie in der BLE-Integration fhaala/ha-govee-led-ble fuer die H16B0 geprueft.
OCEAN = "CgckUAAAAgIBLS0C0RQUAwAUAwAA/wVk/wh6/gAAgAAAgAABAQD/KwAAAAQCAS0eAwAUFAMAFAU0bP4HX/8GV/4GaP40bP8QAO8AAIAAAQIBAv8tVQIDAQAB//8AABQUAd0UBgf/Wf9hB/9CdxgX/4sA//8AABAA+QAAgAEAAQD/LVACAwEAAf//AAAUFAHdFAYH/1T/agf/QncYF///AACLAP8WAPkAAIABAAEA/ysAAgIBAAH//wAAFBQB8hQFphb/Pv6g/4JA/xaRGBf/EgDyAACAAQECAQL/KwACAgEAAf//AAAUFAHyFAX/Cww+/qD/gkCLAP8YF/8QAPIAAIABAQIBAv8kVQAAAgIBLS0C0RQUAwAUAwh6/gVk/wAA/wAAgAAAgAABAQD/"
OCEAN_ERWARTET = """
a3 00 01 12 0a 07 24 50 00 00 02 02 01 2d 2d 02 d1 14 14 1b
a3 01 03 00 14 03 00 00 ff 05 64 ff 08 7a fe 00 00 80 00 db
a3 02 00 80 00 01 01 00 ff 2b 00 00 00 04 02 01 2d 1e 03 c2
a3 03 00 14 14 03 00 14 05 34 6c fe 07 5f ff 06 57 fe 06 1a
a3 04 68 fe 34 6c ff 10 00 ef 00 00 80 00 01 02 01 02 ff 16
a3 05 2d 55 02 03 01 00 01 ff ff 00 00 14 14 01 dd 14 06 11
a3 06 07 ff 59 ff 61 07 ff 42 77 18 17 ff 8b 00 ff ff 00 2c
a3 07 00 10 00 f9 00 00 80 01 00 01 00 ff 2d 50 02 03 01 4f
a3 08 00 01 ff ff 00 00 14 14 01 dd 14 06 07 ff 54 ff 6a 5d
a3 09 07 ff 42 77 18 17 ff ff 00 00 8b 00 ff 16 00 f9 00 f3
a3 0a 00 80 01 00 01 00 ff 2b 00 02 02 01 00 01 ff ff 00 fd
a3 0b 00 14 14 01 f2 14 05 a6 16 ff 3e fe a0 ff 82 40 ff a7
a3 0c 16 91 18 17 ff 12 00 f2 00 00 80 01 01 02 01 02 ff 46
a3 0d 2b 00 02 02 01 00 01 ff ff 00 00 14 14 01 f2 14 05 67
a3 0e ff 0b 0c 3e fe a0 ff 82 40 8b 00 ff 18 17 ff 10 00 9c
a3 0f f2 00 00 80 01 01 02 01 02 ff 24 55 00 00 02 02 01 50
a3 10 2d 2d 02 d1 14 14 03 00 14 03 08 7a fe 05 64 ff 00 66
a3 ff 00 ff 00 00 80 00 00 80 00 01 01 00 ff 00 00 00 00 5c
33 05 04 7c 3e 00 00 00 00 00 00 00 00 00 00 00 00 00 00 70
""".strip().splitlines()


def test_h16b0_ocean():
    """Die H16B0 braucht keinen Vorsatz: der Parameterblock beginnt schon mit 0x0a."""
    p = pakete.szene(15996, OCEAN, "H16B0")
    assert [x.hex(" ") for x in p] == OCEAN_ERWARTET
    assert pakete.szene(15996, OCEAN) != p


def test_h16b0_szene_nur_code():
    # Rainbow und Reading brauchen keinen Parameterblock.
    assert [x.hex(" ") for x in pakete.szene(22, "", "H16B0")] == [
        "33 05 04 16 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 24",
    ]
    assert [x.hex(" ") for x in pakete.szene(10, "", "H16B0")] == [
        "33 05 04 0a 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 38",
    ]
