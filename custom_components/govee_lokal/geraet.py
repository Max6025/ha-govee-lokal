"""Eine Lampe: ihr Zustand, das regelmaessige Nachfragen und alle Befehle."""
from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
import logging
import time
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store

from . import pakete, szenenbild
from .cloud import Cloud, CloudFehler
from .const import (
    APP_KENNUNG,
    APP_VERSION,
    AUSFALL_NACH,
    CONF_API_KEY,
    CONF_AUSDUENNEN,
    CONF_GERAET,
    CONF_IP,
    CONF_SKU,
    DOMAIN,
    KATALOG_S,
    KATALOG_URL,
    LISTEN_S,
    NACHFRAGE_S,
    PRAEFIX_DIY,
    PRAEFIX_MUSIK,
    PRAEFIX_SCHNAPPSCHUSS,
    TAKT_S,
)
from .lan import LanHub

_LOGGER = logging.getLogger(__name__)

RGB = tuple[int, int, int]


KATALOG_FORMAT = 3              # 3: alle Szenen gemerkt, die Auswahl fuer die Liste entsteht beim Start
# Bei gleicher Bewegung bleibt die weihnachtlichste Szene in der Liste (Max' Wunsch), sonst die erste im Katalog.
FESTLICH = (("christmas", "santa"), ("candy", "snow", "gingerbread", "winter"))
KATEGORIEN = {"Natural": "Natur", "Life": "Alltag", "Festival": "Feste", "Sleep": "Schlafen", "Starry Sky": "Sternenhimmel"}


def _sauber(name: str) -> str:
    """Szenennamen von Govee enthalten geschuetzte Leerzeichen."""
    return " ".join(str(name).replace("\xa0", " ").split())


class Geraet:
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, hub: LanHub) -> None:
        self.hass = hass
        self.entry = entry
        self.hub = hub
        self.kennung: str = entry.data[CONF_GERAET]
        self.ip: str = entry.data[CONF_IP]
        self.sku: str = entry.data.get(CONF_SKU, "")
        schluessel = (entry.options.get(CONF_API_KEY) or "").strip()
        self.cloud: Cloud | None = (
            Cloud(async_get_clientsession(hass), schluessel, self.sku, self.kennung) if schluessel else None
        )
        self.entry_optionen = dict(entry.options)
        self._speicher: Store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        # Zustand, wie ihn die Lampe lokal meldet
        self.erreichbar = False
        self.an = False
        self.helligkeit = 100           # Prozent
        self.rgb: RGB = (255, 255, 255)
        self.kelvin = 0                 # 0 = Farbbetrieb
        # was wir selbst gesetzt haben (die Lampe meldet es nicht zurueck)
        self.effekt: str | None = None
        self._effekt_bei: tuple[RGB, int] | None = None
        self.segment_farben: dict[int, RGB] = {}
        # Listen
        self.szenen: dict[str, dict[str, Any]] = {}             # die angebotenen: Anzeigename -> {"code", "param", ...}
        self.alle_szenen: dict[str, dict[str, Any]] = {}        # der ganze Katalog, auch die ausgeblendeten
        self.ausduennen = bool(entry.options.get(CONF_AUSDUENNEN, True))
        self.musikmodi: dict[str, Any] = {}
        self.eigene: dict[str, Any] = {}
        self.schnappschuesse: dict[str, Any] = {}
        self.segmente = 0
        self.musik_empfindlichkeit = 80
        self.musik_autofarbe = True
        self.cloud_fehler: str | None = None
        self._katalog_um = 0.0
        self._offen = 0                 # unbeantwortete Abfragen in Folge
        self._hoerer: list[Callable[[], None]] = []
        self._abbau: list[CALLBACK_TYPE] = []
        self._nachfrage: CALLBACK_TYPE | None = None

    # ---------- Aufbau ----------
    async def starten(self) -> None:
        alt = await self._speicher.async_load() or {}
        self.alle_szenen = alt.get("szenen", {})
        self._szenen_waehlen()
        self._katalog_um = alt.get("katalog_um", 0.0)
        if alt.get("katalog_format") != KATALOG_FORMAT:
            self._katalog_um = 0.0          # gemerkter Katalog im alten Format: beim Start neu holen
        self.musikmodi = alt.get("musikmodi", {})
        self.eigene = alt.get("eigene", {})
        self.schnappschuesse = alt.get("schnappschuesse", {})
        self.segmente = alt.get("segmente", 0)
        self.musik_empfindlichkeit = alt.get("musik_empfindlichkeit", 80)
        self.musik_autofarbe = alt.get("musik_autofarbe", True)
        self.hub.anmelden(self.kennung, self.ip, self._zustand_empfangen, self._adresse_empfangen)
        self._abbau.append(async_track_time_interval(self.hass, self._abfragen, timedelta(seconds=TAKT_S)))
        self._abbau.append(async_track_time_interval(self.hass, self._listen_takt, timedelta(seconds=LISTEN_S)))
        # Beim ersten Mal muessen die Listen da sein, bevor die Entitaeten entstehen (Zahl der Segmente);
        # spaeter reicht der gemerkte Stand, und erneuert wird im Hintergrund.
        if not self.alle_szenen or not self._katalog_um:
            await self.katalog_laden()
        if self.cloud and not self.segmente:
            await self.listen_laden()
        self.hass.async_create_task(self._listen_takt())
        self._abfragen()

    async def beenden(self) -> None:
        for weg in self._abbau:
            weg()
        self._abbau.clear()
        if self._nachfrage:
            self._nachfrage()
            self._nachfrage = None
        self.hub.abmelden(self.kennung, self.ip)
        await self._speicher.async_save(self._zu_speichern())

    def _zu_speichern(self) -> dict[str, Any]:
        return {
            "szenen": self.alle_szenen,
            "katalog_um": self._katalog_um,
            "katalog_format": KATALOG_FORMAT,
            "musikmodi": self.musikmodi,
            "eigene": self.eigene,
            "schnappschuesse": self.schnappschuesse,
            "segmente": self.segmente,
            "musik_empfindlichkeit": self.musik_empfindlichkeit,
            "musik_autofarbe": self.musik_autofarbe,
        }

    def sichern(self) -> None:
        self._speicher.async_delay_save(self._zu_speichern, 2)

    def anmelden(self, hoerer: Callable[[], None]) -> Callable[[], None]:
        self._hoerer.append(hoerer)
        return lambda: self._hoerer.remove(hoerer)

    @callback
    def melden(self) -> None:
        for hoerer in list(self._hoerer):
            hoerer()

    # ---------- Listen: Szenenkatalog (oeffentlich) und Cloud ----------
    async def katalog_laden(self) -> bool:
        """Die fertigen Szenen des Modells holen. Braucht keinen Schluessel; wird gemerkt."""
        try:
            sitzung = async_get_clientsession(self.hass)
            async with asyncio.timeout(15):
                antwort = await sitzung.get(
                    KATALOG_URL.format(sku=self.sku),
                    headers={"AppVersion": APP_VERSION, "User-Agent": APP_KENNUNG},
                )
                inhalt = await antwort.json(content_type=None)
            # Anzeigename: "Kategorie · Name – Farben", in Govees Reihenfolge der Kategorien und
            # darin nach Namen - so stehen verwandte Szenen beieinander und man sieht, was einen erwartet.
            szenen: dict[str, dict[str, Any]] = {}
            for kategorie in inhalt["data"]["categories"]:
                gruppe = _sauber(kategorie.get("categoryName") or "")
                gruppe = KATEGORIEN.get(gruppe, gruppe)
                for s in sorted(kategorie["scenes"], key=lambda x: _sauber(x["sceneName"]).lower()):
                    for e in s.get("lightEffects", [])[:1]:
                        if not e.get("sceneCode"):
                            continue
                        name = _sauber(s["sceneName"])
                        bild = szenenbild.lesen(e.get("scenceParam") or "")
                        anzeige = (f"{gruppe} · " if gruppe else "") + name
                        if bild["farben"]:
                            anzeige += " – " + "/".join(bild["farben"][:3])
                        szenen[anzeige] = {
                            "code": int(e["sceneCode"]),
                            "param": e.get("scenceParam") or "",
                            "name": name,
                            "farben": bild["farben"],
                            "bewegung": [list(x) for x in bild["bewegung"]],
                        }
        except Exception as fehler:  # noqa: BLE001 - ohne Katalog laeuft alles andere weiter
            _LOGGER.warning("Szenenkatalog für %s nicht ladbar: %s", self.sku, fehler)
            return False
        if szenen:
            self.alle_szenen = szenen
            self._szenen_waehlen()
            self._katalog_um = time.time()
            self.sichern()
            self.melden()
        return bool(szenen)

    def _szenen_waehlen(self) -> None:
        """Aus dem ganzen Katalog die Liste machen: von Szenen mit gleicher Bewegung bleibt eine.

        "Gleiche Bewegung" heisst: dieselben Bewegungsarten in den Schichten - solche Szenen unterscheiden
        sich nur in Bild und Farben. Szenen ohne lesbare Bewegung (eingebaute wie "Fire", einfache
        Farbwechsel) bleiben alle. Ausgeblendete lassen sich weiter ueber ihren Namen aufrufen.
        """
        if not self.ausduennen:
            self.szenen = dict(self.alle_szenen)
            return

        def rang(eintrag: tuple[int, str]) -> tuple[int, int]:
            stelle, anzeige = eintrag
            name = str(self.alle_szenen[anzeige].get("name", anzeige)).lower()
            for stufe, worte in enumerate(FESTLICH):
                if any(w in name for w in worte):
                    return (stufe, stelle)
            return (len(FESTLICH), stelle)

        familien: dict[tuple, list[tuple[int, str]]] = {}
        for stelle, (anzeige, s) in enumerate(self.alle_szenen.items()):
            bewegung = tuple(tuple(x) for x in s.get("bewegung") or [])
            familien.setdefault(bewegung or ("einzeln", anzeige), []).append((stelle, anzeige))
        bleibt = {min(mitglieder, key=rang)[1] for mitglieder in familien.values()}
        self.szenen = {a: s for a, s in self.alle_szenen.items() if a in bleibt}

    async def listen_laden(self) -> None:
        """Musikmodi, Segmentzahl, eigene Szenen und Schnappschuesse aus der Cloud."""
        if not self.cloud:
            return
        try:
            for f in await self.cloud.faehigkeiten():
                parameter = f.get("parameters") or {}
                if f.get("instance") == "segmentedColorRgb":
                    for feld in parameter.get("fields", []):
                        if feld.get("fieldName") == "segment":
                            self.segmente = int(feld.get("elementRange", {}).get("max", -1)) + 1
                elif f.get("instance") == "musicMode":
                    for feld in parameter.get("fields", []):
                        if feld.get("fieldName") == "musicMode":
                            self.musikmodi = {str(o["name"]): o["value"] for o in feld.get("options", [])}
                elif f.get("instance") == "snapshot":
                    self.schnappschuesse = {str(o["name"]): o["value"] for o in parameter.get("options", [])}
            self.eigene = await self.cloud.eigene_szenen()
            self.cloud_fehler = None
        except CloudFehler as fehler:
            self.cloud_fehler = str(fehler)
            _LOGGER.warning("Govee %s: %s", self.kennung, fehler)
        self.sichern()
        self.melden()

    async def _listen_takt(self, _jetzt: datetime | None = None) -> None:
        if time.time() - self._katalog_um > KATALOG_S:
            await self.katalog_laden()
        await self.listen_laden()

    @property
    def effekte(self) -> list[str]:
        liste = list(self.szenen)       # in der Reihenfolge des Katalogs: nach Kategorie, darin nach Namen
        liste += [PRAEFIX_MUSIK + n for n in self.musikmodi]
        liste += [PRAEFIX_DIY + n for n in sorted(self.eigene)]
        liste += [PRAEFIX_SCHNAPPSCHUSS + n for n in sorted(self.schnappschuesse)]
        return liste

    # ---------- lokal: Zustand ----------
    @callback
    def _abfragen(self, _jetzt: datetime | None = None) -> None:
        if self._offen >= AUSFALL_NACH:
            if self.erreichbar:
                self.erreichbar = False
                self.melden()
            self.hub.suche_ausloesen()      # vielleicht hat die Lampe eine neue Adresse bekommen
        self._offen += 1
        self.hub.senden(self.ip, "devStatus")

    @callback
    def _zustand_empfangen(self, daten: dict) -> None:
        self._offen = 0
        farbe = daten.get("color") or {}
        rgb = (int(farbe.get("r", 0)), int(farbe.get("g", 0)), int(farbe.get("b", 0)))
        kelvin = int(daten.get("colorTemInKelvin") or 0)
        neu = (True, bool(daten.get("onOff")), int(daten.get("brightness") or 0), rgb, kelvin)
        if self._effekt_bei is not None and (rgb, kelvin) != self._effekt_bei:
            # Farbe von aussen geaendert (App, Taste): der gemerkte Effekt gilt nicht mehr
            self.effekt = None
            self._effekt_bei = None
            self.segment_farben.clear()
        if neu != (self.erreichbar, self.an, self.helligkeit, self.rgb, self.kelvin):
            self.erreichbar, self.an, self.helligkeit, self.rgb, self.kelvin = neu
            self.melden()

    @callback
    def _adresse_empfangen(self, ip: str) -> None:
        if ip != self.ip:
            _LOGGER.info("Govee %s hat eine neue Adresse: %s (bisher %s)", self.kennung, ip, self.ip)
            self.hub.umziehen(self.ip, ip)
            self.ip = ip
            self.hass.config_entries.async_update_entry(self.entry, data={**self.entry.data, CONF_IP: ip})

    def _nachlesen(self) -> None:
        if self._nachfrage:
            self._nachfrage()

        @callback
        def _los(_jetzt: datetime) -> None:
            self._nachfrage = None
            self.hub.senden(self.ip, "devStatus")

        self._nachfrage = async_call_later(self.hass, NACHFRAGE_S, _los)

    # ---------- lokal: Befehle ----------
    def _effekt_vorbei(self) -> None:
        self.effekt = None
        self._effekt_bei = None
        self.segment_farben.clear()

    async def schalten(self, an: bool) -> None:
        self.hub.senden(self.ip, "turn", {"value": 1 if an else 0})
        self.an = an
        self.melden()
        self._nachlesen()

    async def helligkeit_setzen(self, prozent: int) -> None:
        prozent = max(1, min(100, int(prozent)))
        self.hub.senden(self.ip, "brightness", {"value": prozent})
        self.helligkeit = prozent
        self.melden()
        self._nachlesen()

    async def farbe_setzen(self, rgb: RGB) -> None:
        r, g, b = (max(0, min(255, int(x))) for x in rgb)
        self.hub.senden(self.ip, "colorwc", {"color": {"r": r, "g": g, "b": b}, "colorTemInKelvin": 0})
        self.rgb, self.kelvin = (r, g, b), 0
        self._effekt_vorbei()
        self.melden()
        self._nachlesen()

    async def kelvin_setzen(self, kelvin: int) -> None:
        kelvin = max(2000, min(9000, int(kelvin)))
        self.hub.senden(self.ip, "colorwc", {"color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": kelvin})
        self.kelvin = kelvin
        self._effekt_vorbei()
        self.melden()
        self._nachlesen()

    def _effekt_merken(self, name: str) -> None:
        self.effekt = name
        self._effekt_bei = (self.rgb, self.kelvin)
        self.segment_farben.clear()
        self.melden()
        self._nachlesen()

    async def effekt_setzen(self, name: str) -> None:
        """Fertige Szene (lokal) oder Musikmodus / eigene Szene / Schnappschuss (Cloud)."""
        if name not in self.alle_szenen:
            # auch der bloße Szenenname gilt ("Sunrise"), damit Automationen nicht an der Anzeige haengen
            name = next((k for k, v in self.alle_szenen.items() if v.get("name") == name), name)
        if name in self.alle_szenen:
            s = self.alle_szenen[name]
            self.hub.senden(self.ip, "ptReal", {"command": pakete.als_base64(pakete.szene(s["code"], s["param"], self.sku))})
        elif name.startswith(PRAEFIX_MUSIK) and name[len(PRAEFIX_MUSIK):] in self.musikmodi:
            await self._cloud(
                "music_setting",
                "musicMode",
                {
                    "musicMode": self.musikmodi[name[len(PRAEFIX_MUSIK):]],
                    "sensitivity": int(self.musik_empfindlichkeit),
                    "autoColor": 1 if self.musik_autofarbe else 0,
                    **({} if self.musik_autofarbe else {"rgb": (self.rgb[0] << 16) | (self.rgb[1] << 8) | self.rgb[2]}),
                },
            )
        elif name.startswith(PRAEFIX_DIY) and name[len(PRAEFIX_DIY):] in self.eigene:
            await self._cloud("dynamic_scene", "diyScene", self.eigene[name[len(PRAEFIX_DIY):]])
        elif name.startswith(PRAEFIX_SCHNAPPSCHUSS) and name[len(PRAEFIX_SCHNAPPSCHUSS):] in self.schnappschuesse:
            await self._cloud("dynamic_scene", "snapshot", self.schnappschuesse[name[len(PRAEFIX_SCHNAPPSCHUSS):]])
        else:
            raise HomeAssistantError(f"Den Effekt „{name}“ kennt die Lampe nicht")
        self._effekt_merken(name)

    async def blinkmuster(self, reihen: list[int], farbe: RGB, grund: RGB, grund_helligkeit: int, tempo: int) -> None:
        """Lokal: ruhige Grundfarbe, darauf blinken ganze LED-Reihen (gezaehlt ab 1) in einer Farbe."""
        try:
            block = pakete.blinkmuster([int(r) - 1 for r in reihen], tuple(farbe), tuple(grund), int(grund_helligkeit), int(tempo))
        except ValueError as fehler:
            raise HomeAssistantError(f"Reihen gibt es von 1 bis {pakete.REIHEN}") from fehler
        self.hub.senden(
            self.ip, "ptReal",
            {"command": pakete.als_base64(pakete.szene(pakete.CODE_EIGENES_BILD, block, self.sku))},
        )
        self._effekt_merken("Blinkmuster")

    async def musik_neu_senden(self) -> None:
        """Empfindlichkeit oder Auto-Farbe geaendert: wirkt sofort, wenn gerade ein Musikmodus laeuft."""
        if self.effekt and self.effekt.startswith(PRAEFIX_MUSIK):
            await self.effekt_setzen(self.effekt)

    # ---------- Cloud: Segmente ----------
    async def _cloud(self, art: str, instanz: str, wert: Any) -> None:
        if not self.cloud:
            raise HomeAssistantError("Dafür fehlt der Govee-API-Schlüssel in den Einstellungen der Integration")
        try:
            await self.cloud.stellen(art, instanz, wert)
            self.cloud_fehler = None
        except CloudFehler as fehler:
            self.cloud_fehler = str(fehler)
            raise HomeAssistantError(str(fehler)) from fehler

    async def segmente_setzen(self, nummern: list[int], rgb: RGB) -> None:
        """Mehrere Segmente (gezaehlt ab 1) in einem Befehl auf eine Farbe stellen."""
        gueltig = sorted({int(n) for n in nummern if 1 <= int(n) <= self.segmente})
        if not gueltig:
            raise HomeAssistantError(f"Segmente gibt es von 1 bis {self.segmente}")
        r, g, b = (max(0, min(255, int(x))) for x in rgb)
        await self._cloud(
            "segment_color_setting",
            "segmentedColorRgb",
            {"segment": [n - 1 for n in gueltig], "rgb": (r << 16) | (g << 8) | b},
        )
        if not self.segment_farben:
            self.effekt = None
        for n in gueltig:
            self.segment_farben[n] = (r, g, b)
        self._effekt_bei = (self.rgb, self.kelvin)
        self.melden()
        self._nachlesen()
