"""Die Szenen-Pakete: geprueft gegen das Beispiel aus govee2mqtt (Szene Forest, Code 212)."""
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


def test_szene_nur_code():
    p = pakete.szene(42)
    assert len(p) == 1
    assert p[0].hex(" ").startswith("33 05 04 2a 00")
    assert p[0][-1] == 0x33 ^ 0x05 ^ 0x04 ^ 0x2A


def test_grosser_code():
    assert pakete.szene(8478)[0][3:5] == bytes([8478 & 0xFF, 8478 >> 8])
