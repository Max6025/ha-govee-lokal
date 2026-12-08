"""Govees offizielle Schnittstelle (Platform API) fuer das, was die Lampe lokal nicht anbietet:
Segmentfarben, Musikmodi, eigene (DIY-)Szenen und Schnappschuesse. Braucht nur den API-Schluessel -
keine Anmeldung mit Konto, keine Sitzung, die ablaufen koennte.
"""
from __future__ import annotations

import asyncio
from typing import Any
import uuid

import aiohttp

from .const import CLOUD_URL


class CloudFehler(Exception):
    """Die Cloud hat abgelehnt oder ist nicht erreichbar."""


class Cloud:
    def __init__(self, sitzung: aiohttp.ClientSession, schluessel: str, sku: str, kennung: str) -> None:
        self._sitzung = sitzung
        self._schluessel = schluessel
        self.sku = sku
        self.kennung = kennung

    async def _ruf(self, pfad: str, daten: dict | None = None) -> dict[str, Any]:
        kopf = {"Govee-API-Key": self._schluessel, "Content-Type": "application/json"}
        try:
            async with asyncio.timeout(12):
                if daten is None:
                    antwort = await self._sitzung.get(CLOUD_URL + pfad, headers=kopf)
                else:
                    antwort = await self._sitzung.post(CLOUD_URL + pfad, headers=kopf, json=daten)
                if antwort.status == 429:
                    raise CloudFehler("Govee meldet: zu viele Befehle in kurzer Zeit - bitte kurz warten")
                if antwort.status in (401, 403):
                    raise CloudFehler("Govee lehnt den API-Schlüssel ab")
                inhalt = await antwort.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as fehler:
            raise CloudFehler(f"Govee-Cloud nicht erreichbar: {fehler}") from fehler
        code = inhalt.get("code", 200) if isinstance(inhalt, dict) else 0
        if code != 200:
            raise CloudFehler(f"Govee meldet Fehler {code}: {inhalt.get('msg') or inhalt.get('message')}")
        return inhalt

    def _rumpf(self, **mehr: Any) -> dict[str, Any]:
        return {"requestId": str(uuid.uuid4()), "payload": {"sku": self.sku, "device": self.kennung, **mehr}}

    async def faehigkeiten(self) -> list[dict[str, Any]]:
        """Was die Lampe laut Govee kann (Segmente, Musikmodi, Schnappschuesse ...)."""
        for geraet in (await self._ruf("/user/devices")).get("data", []):
            if geraet.get("device") == self.kennung:
                return geraet.get("capabilities", [])
        raise CloudFehler("Die Lampe gehört nicht zu dem Konto dieses API-Schlüssels")

    async def eigene_szenen(self) -> dict[str, Any]:
        inhalt = await self._ruf("/device/diy-scenes", self._rumpf())
        aus: dict[str, Any] = {}
        for f in inhalt.get("payload", {}).get("capabilities", []):
            for o in (f.get("parameters") or {}).get("options", []):
                aus[str(o["name"])] = o["value"]
        return aus

    async def stellen(self, art: str, instanz: str, wert: Any) -> None:
        await self._ruf(
            "/device/control",
            self._rumpf(capability={"type": f"devices.capabilities.{art}", "instance": instanz, "value": wert}),
        )
