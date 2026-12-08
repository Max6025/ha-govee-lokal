"""Die LAN-Schnittstelle der Govee-Lampen: UDP, ohne Anmeldung, ohne Internet.

Suche:    {"msg":{"cmd":"scan",...}} an 239.255.255.250:4001 - jede Lampe antwortet an Port 4002.
Befehle:  an <Lampe>:4003 (turn, brightness, colorwc, ptReal, devStatus).
Antwort:  auf devStatus kommt der Zustand ebenfalls an Port 4002.

Ein gemeinsamer Lauscher fuer alle Lampen, weil der Port 4002 nur einmal vergeben werden kann.
"""
from __future__ import annotations

import asyncio
from collections.abc import Callable
import json
import logging
import socket
from typing import Any

from .const import MULTICAST, PORT_ANTWORT, PORT_BEFEHL, PORT_SUCHE

_LOGGER = logging.getLogger(__name__)


class _Lauscher(asyncio.DatagramProtocol):
    def __init__(self, hub: LanHub) -> None:
        self.hub = hub

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        try:
            msg = json.loads(data.decode())["msg"]
        except (ValueError, KeyError, UnicodeDecodeError):
            return
        self.hub.empfangen(addr[0], msg.get("cmd"), msg.get("data") or {})


class PortBelegt(Exception):
    """Der Antwort-Port ist von einem anderen Programm belegt (z. B. govee2mqtt)."""


class LanHub:
    def __init__(self) -> None:
        self._lauscher: asyncio.DatagramTransport | None = None
        self._sender: socket.socket | None = None
        self.gefunden: dict[str, dict[str, Any]] = {}          # Kennung -> Antwort auf die Suche
        self._zustand: dict[str, Callable[[dict], None]] = {}   # IP -> Empfaenger des Zustands
        self._adresse: dict[str, Callable[[str], None]] = {}    # Kennung -> Empfaenger einer neuen IP

    async def starten(self) -> None:
        if self._lauscher is not None:
            return
        loop = asyncio.get_running_loop()
        try:
            self._lauscher, _ = await loop.create_datagram_endpoint(
                lambda: _Lauscher(self), local_addr=("0.0.0.0", PORT_ANTWORT)
            )
        except OSError as fehler:
            raise PortBelegt(str(fehler)) from fehler
        self._sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sender.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        self._sender.setblocking(False)

    def beenden(self) -> None:
        if self._lauscher:
            self._lauscher.close()
            self._lauscher = None
        if self._sender:
            self._sender.close()
            self._sender = None

    # ---------- Empfang ----------
    def empfangen(self, ip: str, cmd: str | None, daten: dict) -> None:
        if cmd == "scan":
            kennung = daten.get("device")
            if not kennung:
                return
            daten.setdefault("ip", ip)
            self.gefunden[kennung] = daten
            if kennung in self._adresse:
                self._adresse[kennung](daten["ip"])
        elif cmd == "devStatus" and ip in self._zustand:
            self._zustand[ip](daten)

    def anmelden(self, kennung: str, ip: str, zustand: Callable[[dict], None], adresse: Callable[[str], None]) -> None:
        self._zustand[ip] = zustand
        self._adresse[kennung] = adresse

    def umziehen(self, alte_ip: str, neue_ip: str) -> None:
        if alte_ip in self._zustand:
            self._zustand[neue_ip] = self._zustand.pop(alte_ip)

    def abmelden(self, kennung: str, ip: str) -> None:
        self._zustand.pop(ip, None)
        self._adresse.pop(kennung, None)

    # ---------- Senden ----------
    def _schicken(self, ziel: tuple[str, int], cmd: str, daten: dict) -> None:
        if self._sender is None:
            return
        try:
            self._sender.sendto(json.dumps({"msg": {"cmd": cmd, "data": daten}}).encode(), ziel)
        except OSError as fehler:
            _LOGGER.debug("Senden an %s fehlgeschlagen: %s", ziel, fehler)

    def senden(self, ip: str, cmd: str, daten: dict | None = None) -> None:
        self._schicken((ip, PORT_BEFEHL), cmd, daten or {})

    def suche_ausloesen(self) -> None:
        self._schicken((MULTICAST, PORT_SUCHE), "scan", {"account_topic": "reserve"})

    async def suchen(self, dauer: float = 2.0) -> dict[str, dict[str, Any]]:
        """Im Netz nach Lampen fragen und kurz auf die Antworten warten."""
        await self.starten()
        self.suche_ausloesen()
        await asyncio.sleep(dauer / 2)
        self.suche_ausloesen()
        await asyncio.sleep(dauer / 2)
        return dict(self.gefunden)

    async def einzeln_fragen(self, ip: str, dauer: float = 1.5) -> dict[str, Any] | None:
        """Eine bestimmte Adresse fragen (wenn die Suche per Multicast im Netz nicht durchkommt)."""
        await self.starten()
        self._schicken((ip, PORT_SUCHE), "scan", {"account_topic": "reserve"})
        await asyncio.sleep(dauer)
        return next((d for d in self.gefunden.values() if d.get("ip") == ip), None)
