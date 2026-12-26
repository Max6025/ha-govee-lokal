"""Die Befehlspakete, die eine Govee-Lampe ueber die LAN-Schnittstelle (ptReal) versteht.

Eine Szene besteht aus einem Parameterblock, den die Lampe in 20-Byte-Paketen bekommt (Kennung 0xa3,
laufende Nummer, letzte Zeile 0xff, Pruefbyte = XOR), gefolgt vom Paket mit dem Szenen-Code
(0x33 0x05 0x04). Je nach Modell muss der Anfang des Parameterblocks umgeschrieben werden - bei der
H6022 zum Beispiel 0x41 -> 0x58 0x5a. Ohne das nimmt die Lampe den Befehl an und zeigt nichts.

Verfahren und Modelltabelle nach AlgoClaw/Govee (decoded/v1.2) und wez/govee2mqtt (MIT). Geprueft
gegen die dort veroeffentlichten fertigen Befehle: alle 96 Szenen der H6022 stimmen Byte fuer Byte.
"""
from __future__ import annotations

import base64

# je Modell: (Anfang des Parameterblocks, der wegfaellt; was stattdessen davor kommt; Anhang am Code-Paket)
_STANDARD = [("", "02", "")]
MODELLE: dict[str, list[tuple[str, str, str]]] = {
    "H6022": [("41", "585a", ""), ("00", "04", "")],
    "H6052": [("0111", "07", "")],
    "H6061": [("1200000000", "04", ""), ("120000003f", "04", ""), ("1200001c00", "04", ""), ("1200001000", "04", "")],
    "H6065": [("12000c000f", "04", "0247"), ("1200000000", "04", "0047")],
    "H6066": [("1200000000", "04", ""), ("1d", "", "")],
    "H6092": [("21", "560b", "")],
    "H16B0": [],  # BLE-validierter A3-Parameterblock beginnt bereits mit 0x0a.
    "H610A": [],
    "H6079": [],
    "H70C4": [],
}
KENNUNG_MEHRZEILER = {"H70C4": 0xA4}
ERST_EINSCHALTEN = {"H6079", "H6092"}


def _fertig(daten: bytes) -> bytes:
    """Auf 19 Bytes auffuellen und das Pruefbyte anhaengen."""
    pruef = 0
    for b in daten:
        pruef ^= b
    return daten + bytes(19 - len(daten)) + bytes([pruef])


def szene(code: int, parameter_b64: str = "", sku: str = "") -> list[bytes]:
    """Die Pakete fuer eine Szene: erst der Parameterblock (falls vorhanden), dann der Code."""
    pakete: list[bytes] = []
    anhang = ""
    if sku in ERST_EINSCHALTEN:
        pakete.append(_fertig(bytes([0x33, 0x01, 0x01])))
    if parameter_b64:
        block = base64.b64decode(parameter_b64).hex()
        for weg, dazu, anhang_typ in MODELLE.get(sku, _STANDARD):
            if block.startswith(weg):
                block = dazu + block[len(weg):]
                anhang = anhang_typ
                break
        daten = bytes.fromhex(block)
        zeilen = -(-(len(daten) + 2) // 17)
        daten = bytes([0x01, zeilen]) + daten
        kennung = KENNUNG_MEHRZEILER.get(sku, 0xA3)
        teile = [daten[i : i + 17] for i in range(0, len(daten), 17)]
        for i, teil in enumerate(teile):
            pakete.append(_fertig(bytes([kennung, 0xFF if i == len(teile) - 1 else i]) + teil))
    code_bytes = []
    rest = int(code)
    while True:
        code_bytes.append(rest & 0xFF)
        rest >>= 8
        if not rest:
            break
    pakete.append(_fertig(bytes([0x33, 0x05, 0x04, *code_bytes]) + bytes.fromhex(anhang)))
    return pakete


REIHEN, SPALTEN = 11, 12          # LEDs der H6022: Nummer = Reihe * 12 + Spalte


def blinkmuster(reihen: list[int], farbe: tuple[int, int, int], grund: tuple[int, int, int],
                grund_helligkeit: int = 50, tempo: int = 50) -> str:
    """Ein eigenes Bild als Szenen-Parameterblock (H6022): ruhige Grundfarbe, darauf blinken ganze Reihen.

    Aufbau wie bei Govees eigenen Szenen: 0x41, Grundfarbe, ihre Helligkeit, eine Schicht mit den LEDs
    der Reihen in ``farbe`` und der Bewegungsart 0 (an der Lampe gesehen: blinkt), volle Helligkeit.
    """
    leds = [r * SPALTEN + s for r in sorted(set(reihen)) if 0 <= r < REIHEN for s in range(SPALTEN)]
    if not leds:
        raise ValueError("keine gueltige Reihe")
    koerper = bytes([1, len(leds), *farbe, *leds])
    schicht = bytes([0x03]) + len(koerper).to_bytes(2, "little") + koerper
    schicht += bytes([max(1, min(100, tempo)), 0x64, 0x00, 0x00, 0x01, 0xFF, 0xFF, 0, 0, 0, 0])
    roh = bytes([0x41, *grund, max(1, min(100, grund_helligkeit)), 0x00, 0x01])
    roh += len(schicht).to_bytes(2, "little") + schicht
    return base64.b64encode(roh).decode()


# Code einer Govee-Szene, die aus stehenden Bildern besteht - mit ihm wird ein eigenes Bild abgeschickt
CODE_EIGENES_BILD = 21785


def als_base64(pakete: list[bytes]) -> list[str]:
    return [base64.b64encode(p).decode() for p in pakete]
