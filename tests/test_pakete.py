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


# H16B0: Referenzkatalog und A3/0x0a-Upload aus der hardwaregeprueften BLE-Integration
# fhaala/ha-govee-led-ble (dev/codex-h16b0, docs/h16b0-development.md).
H16B0_OCEAN = "CgckUAAAAgIBLS0C0RQUAwAUAwAA/wVk/wh6/gAAgAAAgAABAQD/KwAAAAQCAS0eAwAUFAMAFAU0bP4HX/8GV/4GaP40bP8QAO8AAIAAAQIBAv8tVQIDAQAB//8AABQUAd0UBgf/Wf9hB/9CdxgX/4sA//8AABAA+QAAgAEAAQD/LVACAwEAAf//AAAUFAHdFAYH/1T/agf/QncYF///AACLAP8WAPkAAIABAAEA/ysAAgIBAAH//wAAFBQB8hQFphb/Pv6g/4JA/xaRGBf/EgDyAACAAQECAQL/KwACAgEAAf//AAAUFAHyFAX/Cww+/qD/gkCLAP8YF/8QAPIAAIABAQIBAv8kVQAAAgIBLS0C0RQUAwAUAwh6/gVk/wAA/wAAgAAAgAABAQD/"


def test_h16b0_szenen_nur_code():
    for code, erwartet in [(22, "3305041600"), (10, "3305040a00")]:
        p = pakete.szene(code, "", "H16B0")
        assert len(p) == 1
        assert p[0].hex().startswith(erwartet)
        assert p[0][5:19] == bytes(14)
        assert p[0][-1] == 0x33 ^ 0x05 ^ 0x04 ^ code


def test_h16b0_ocean():
    import base64
    import functools
    import operator

    roh = base64.b64decode(H16B0_OCEAN)
    p = pakete.szene(15996, H16B0_OCEAN, "H16B0")
    upload = p[:-1]
    assert len(upload) == 18
    assert all(len(frame) == 20 for frame in p)
    assert all(frame[-1] == functools.reduce(operator.xor, frame[:-1], 0) for frame in p)
    assert [frame[:2] for frame in upload] == [bytes([0xa3, i]) for i in range(17)] + [b"\xa3\xff"]
    inhalt = b"".join(frame[2:19] for frame in upload)
    assert inhalt[:2] == bytes([1, 18])
    assert inhalt[2:2 + len(roh)] == roh
    assert inhalt[2 + len(roh):] == bytes(len(inhalt) - 2 - len(roh))
    assert p[-1][:5] == bytes.fromhex("3305047c3e")
    assert p[-1][5:19] == bytes(14)
