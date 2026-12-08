"""Die Befehlspakete, die eine Govee-Lampe ueber die LAN-Schnittstelle (ptReal) versteht.

Szenen bestehen aus einem langen Parameterblock, den die Lampe in 20-Byte-Paketen bekommt
(Kennung 0xa3, laufende Nummer, letzte Zeile 0xff, Pruefbyte = XOR), gefolgt vom Paket mit dem
Szenen-Code (0x33 0x05 0x04). Format nach wez/govee2mqtt (MIT) und der dort genannten Analyse.
"""
from __future__ import annotations

import base64


def _fertig(daten: list[int]) -> bytes:
    """Auf 19 Bytes auffuellen und das Pruefbyte anhaengen."""
    pruef = 0
    for b in daten:
        pruef ^= b
    return bytes(daten + [0] * (19 - len(daten)) + [pruef])


def szene(code: int, parameter_b64: str = "") -> list[bytes]:
    """Die Pakete fuer eine Szene: erst der Parameterblock (falls vorhanden), dann der Code."""
    pakete: list[bytes] = []
    if parameter_b64:
        daten = [0xA3, 0x00, 0x01, 0x00, 0x02]
        zeilen = 0
        marke = 1
        for b in base64.b64decode(parameter_b64):
            if len(daten) % 19 == 0:
                zeilen += 1
                daten.append(0xA3)
                marke = len(daten)
                daten.append(zeilen)
            daten.append(b)
        daten[marke] = 0xFF             # die letzte Zeile traegt 0xff statt ihrer Nummer
        daten[3] = zeilen + 1           # Anzahl der Zeilen
        for i in range(0, len(daten), 19):
            pakete.append(_fertig(daten[i : i + 19]))
    pakete.append(_fertig([0x33, 0x05, 0x04, code & 0xFF, (code >> 8) & 0xFF]))
    return pakete


def als_base64(pakete: list[bytes]) -> list[str]:
    return [base64.b64encode(p).decode() for p in pakete]
