"""Die Integration in Home Assistant - mit einer nachgestellten Lampe statt echtem Netz."""
from datetime import timedelta
import aiohttp
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.govee_lokal import pakete
from custom_components.govee_lokal.const import DOMAIN

KENNUNG = "AA:BB:CC:DD:EE:FF:11:22"
IP = "192.0.2.10"
LICHT = "light.govee_h6022"
FOREST = "AyYAAQAKAgH/GQG0CgoCyBQF//8AAP//////AP//lP8AFAGWAAAAACMAAg8FAgH/FAH7AAAB+goEBP8AtP8AR///4/8AAAAAAAAAABoAAAABAgH/BQHIFBQC7hQBAP8AAAAAAAAAAA=="
KATALOG = {"data": {"categories": [{"categoryName": "Natural", "scenes": [
    {"sceneName": "Forest", "lightEffects": [{"sceneCode": 212, "scenceParam": FOREST}]},
    {"sceneName": "Milky\xa0Way", "lightEffects": [{"sceneCode": 42, "scenceParam": ""}]},
]}]}}
FAEHIGKEITEN = {"data": [{"device": KENNUNG, "sku": "H6022", "capabilities": [
    {"instance": "segmentedColorRgb", "parameters": {"fields": [{"fieldName": "segment", "elementRange": {"min": 0, "max": 14}}]}},
    {"instance": "musicMode", "parameters": {"fields": [{"fieldName": "musicMode", "options": [{"name": "Energic", "value": 5}, {"name": "Rhythm", "value": 3}]}]}},
    {"instance": "snapshot", "parameters": {"options": [{"name": "gg", "value": 3023538}]}},
]}]}
EIGENE = {"code": 200, "payload": {"capabilities": [{"parameters": {"options": [{"name": "tt", "value": 11568664}]}}]}}


class FalscheLampe:
    """Steht anstelle des LAN-Hubs: fuehrt Befehle aus und antwortet auf Abfragen."""

    def __init__(self):
        self.zustand = {"onOff": 1, "brightness": 100, "color": {"r": 255, "g": 0, "b": 0}, "colorTemInKelvin": 0}
        self.befehle = []
        self.antwortet = True
        self.gefunden = {KENNUNG: {"ip": IP, "device": KENNUNG, "sku": "H6022"}}
        self._zustand = {}
        self._adresse = {}
        self.suchen_gerufen = 0

    async def starten(self): ...
    def beenden(self): ...
    def anmelden(self, kennung, ip, zustand, adresse):
        self._zustand[ip] = zustand
        self._adresse[kennung] = adresse
    def abmelden(self, kennung, ip):
        self._zustand.pop(ip, None)
    def umziehen(self, alt, neu):
        self._zustand[neu] = self._zustand.pop(alt)
    def suche_ausloesen(self):
        self.suchen_gerufen += 1
    async def suchen(self, dauer=2.0):
        return dict(self.gefunden)
    async def einzeln_fragen(self, ip, dauer=1.5):
        return next((d for d in self.gefunden.values() if d["ip"] == ip), None)
    def senden(self, ip, cmd, daten=None):
        daten = daten or {}
        if cmd != "devStatus":
            self.befehle.append((cmd, daten))
        if not self.antwortet:
            return
        if cmd == "turn":
            self.zustand["onOff"] = daten["value"]
        elif cmd == "brightness":
            self.zustand["brightness"] = daten["value"]
        elif cmd == "colorwc":
            self.zustand["color"] = daten["color"]
            self.zustand["colorTemInKelvin"] = daten["colorTemInKelvin"]
        elif cmd == "devStatus" and ip in self._zustand:
            self._zustand[ip](dict(self.zustand, color=dict(self.zustand["color"])))


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(hass, enable_custom_integrations):
    hass.config.language = "de"
    yield


@pytest.fixture
def lampe(hass):
    falsch = FalscheLampe()
    hass.data[DOMAIN] = falsch
    return falsch


def _cloud(aioclient_mock):
    aioclient_mock.get("https://openapi.api.govee.com/router/api/v1/user/devices", json=FAEHIGKEITEN)
    aioclient_mock.post("https://openapi.api.govee.com/router/api/v1/device/diy-scenes", json=EIGENE)
    aioclient_mock.post("https://openapi.api.govee.com/router/api/v1/device/control", json={"code": 200, "msg": "success"})


async def _aufbau(hass, aioclient_mock, schluessel=None):
    aioclient_mock.get("https://app2.govee.com/appsku/v1/light-effect-libraries?sku=H6022", json=KATALOG)
    if schluessel:
        _cloud(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN, title="Govee H6022", unique_id=KENNUNG,
        data={"geraet": KENNUNG, "ip": IP, "sku": "H6022"}, options={"api_key": schluessel} if schluessel else {},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _weiter(hass, freezer, sekunden):
    freezer.tick(timedelta(seconds=sekunden))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_zustand_und_szenen_ohne_schluessel(hass: HomeAssistant, lampe, aioclient_mock) -> None:
    await _aufbau(hass, aioclient_mock)
    z = hass.states.get(LICHT)
    assert z.state == "on"
    assert z.attributes["rgb_color"] == (255, 0, 0)
    assert z.attributes["brightness"] == 255
    assert z.attributes["effect_list"] == ["Natur · Forest", "Natur · Milky Way"]
    assert z.attributes["cloud"] == "kein API-Schlüssel"
    assert hass.states.get("light.govee_h6022_segment_01_ganz_unten") is None


async def test_befehle_gehen_lokal(hass: HomeAssistant, lampe, aioclient_mock, freezer) -> None:
    await _aufbau(hass, aioclient_mock)
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "brightness": 128, "rgb_color": [0, 120, 255]}, blocking=True)
    assert lampe.befehle == [
        ("brightness", {"value": 50}),
        ("colorwc", {"color": {"r": 0, "g": 120, "b": 255}, "colorTemInKelvin": 0}),
    ]
    await _weiter(hass, freezer, 1)
    z = hass.states.get(LICHT)
    assert z.attributes["rgb_color"] == (0, 120, 255)
    assert z.attributes["brightness"] == 128
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "color_temp_kelvin": 3000}, blocking=True)
    await _weiter(hass, freezer, 1)
    assert hass.states.get(LICHT).attributes["color_temp_kelvin"] == 3000
    assert hass.states.get(LICHT).attributes["color_mode"] == "color_temp"
    await hass.services.async_call("light", "turn_off", {"entity_id": LICHT}, blocking=True)
    assert lampe.befehle[-1] == ("turn", {"value": 0})
    await _weiter(hass, freezer, 1)
    assert hass.states.get(LICHT).state == "off"
    lampe.befehle.clear()
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT}, blocking=True)
    assert lampe.befehle == [("turn", {"value": 1})]


async def test_szene_lokal_und_effekt_endet_bei_fremder_farbe(hass: HomeAssistant, lampe, aioclient_mock, freezer) -> None:
    await _aufbau(hass, aioclient_mock)
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Natur · Forest"}, blocking=True)
    cmd, daten = lampe.befehle[-1]
    assert cmd == "ptReal"
    assert daten["command"] == pakete.als_base64(pakete.szene(212, FOREST, "H6022"))
    await _weiter(hass, freezer, 1)
    assert hass.states.get(LICHT).attributes["effect"] == "Natur · Forest"
    # der bloße Name geht auch (fuer Automationen)
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Milky Way"}, blocking=True)
    assert hass.states.get(LICHT).attributes["effect"] == "Natur · Milky Way"
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Natur · Forest"}, blocking=True)
    await _weiter(hass, freezer, 30)
    assert hass.states.get(LICHT).attributes["effect"] == "Natur · Forest"      # bleibt, solange sich nichts aendert
    lampe.zustand["color"] = {"r": 1, "g": 2, "b": 3}                       # in der Govee-App eine Farbe gewaehlt
    await _weiter(hass, freezer, 11)
    assert hass.states.get(LICHT).attributes["effect"] is None
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Gibt es nicht"}, blocking=True)


async def test_nicht_erreichbar_und_neue_adresse(hass: HomeAssistant, lampe, aioclient_mock, freezer) -> None:
    entry = await _aufbau(hass, aioclient_mock)
    lampe.antwortet = False
    for _ in range(5):
        await _weiter(hass, freezer, 10)
    assert hass.states.get(LICHT).state == "unavailable"
    assert lampe.suchen_gerufen >= 1                                    # es wird nach ihr gesucht
    lampe._adresse[KENNUNG]("192.0.2.77")                             # sie meldet sich unter neuer Adresse
    assert entry.data["ip"] == "192.0.2.77"
    lampe.antwortet = True
    await _weiter(hass, freezer, 10)
    assert hass.states.get(LICHT).state == "on"


async def test_mit_schluessel_segmente_musik_eigene(hass: HomeAssistant, lampe, aioclient_mock, freezer) -> None:
    await _aufbau(hass, aioclient_mock, schluessel="geheim")
    z = hass.states.get(LICHT)
    assert z.attributes["effect_list"] == ["Natur · Forest", "Natur · Milky Way", "Musik: Energic", "Musik: Rhythm", "Eigene: tt", "Schnappschuss: gg"]
    assert z.attributes["segmente"] == 15
    assert z.attributes["cloud"] == "in Ordnung"
    assert hass.states.get("light.govee_h6022_segment_15_ganz_oben") is not None
    assert hass.states.get("light.govee_h6022_segment_16") is None

    def letzter():
        return [c for c in aioclient_mock.mock_calls if str(c[1]).endswith("/device/control")][-1][2]["payload"]

    await hass.services.async_call("light", "turn_on", {"entity_id": "light.govee_h6022_segment_03", "rgb_color": [0, 255, 0]}, blocking=True)
    assert letzter()["capability"] == {"type": "devices.capabilities.segment_color_setting", "instance": "segmentedColorRgb", "value": {"segment": [2], "rgb": 0x00FF00}}
    assert letzter()["device"] == KENNUNG and letzter()["sku"] == "H6022"
    assert hass.states.get("light.govee_h6022_segment_03").attributes["rgb_color"] == (0, 255, 0)
    await hass.services.async_call(DOMAIN, "segmente_setzen", {"entity_id": LICHT, "segmente": [1, 2, 15], "rgb_color": [255, 0, 255]}, blocking=True)
    assert letzter()["capability"]["value"] == {"segment": [0, 1, 14], "rgb": 0xFF00FF}
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.govee_h6022_segment_03"}, blocking=True)
    assert letzter()["capability"]["value"] == {"segment": [2], "rgb": 0}
    assert hass.states.get("light.govee_h6022_segment_03").state == "off"

    await hass.services.async_call("number", "set_value", {"entity_id": "number.govee_h6022_musik_empfindlichkeit", "value": 60}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Musik: Rhythm"}, blocking=True)
    assert letzter()["capability"] == {"type": "devices.capabilities.music_setting", "instance": "musicMode", "value": {"musicMode": 3, "sensitivity": 60, "autoColor": 1}}
    assert hass.states.get(LICHT).attributes["effect"] == "Musik: Rhythm"
    await hass.services.async_call("number", "set_value", {"entity_id": "number.govee_h6022_musik_empfindlichkeit", "value": 90}, blocking=True)
    assert letzter()["capability"]["value"]["sensitivity"] == 90         # wirkt sofort auf den laufenden Modus
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Eigene: tt"}, blocking=True)
    assert letzter()["capability"] == {"type": "devices.capabilities.dynamic_scene", "instance": "diyScene", "value": 11568664}
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Schnappschuss: gg"}, blocking=True)
    assert letzter()["capability"] == {"type": "devices.capabilities.dynamic_scene", "instance": "snapshot", "value": 3023538}


async def test_cloud_fehler_wird_gemeldet_lokal_laeuft_weiter(hass: HomeAssistant, lampe, aioclient_mock) -> None:
    await _aufbau(hass, aioclient_mock, schluessel="geheim")
    aioclient_mock.clear_requests()
    aioclient_mock.post("https://openapi.api.govee.com/router/api/v1/device/control", status=429, json={})
    with pytest.raises(HomeAssistantError, match="zu viele Befehle"):
        await hass.services.async_call("light", "turn_on", {"entity_id": "light.govee_h6022_segment_01_ganz_unten", "rgb_color": [1, 2, 3]}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "rgb_color": [9, 9, 9]}, blocking=True)
    assert lampe.befehle[-1][0] == "colorwc"


async def test_start_ohne_internet_nimmt_den_gemerkten_stand(hass: HomeAssistant, lampe, aioclient_mock) -> None:
    entry = await _aufbau(hass, aioclient_mock, schluessel="geheim")
    assert await hass.config_entries.async_unload(entry.entry_id)
    aioclient_mock.clear_requests()                                     # ab jetzt ist das Internet weg
    weg = aiohttp.ClientConnectionError("kein Netz")
    aioclient_mock.get("https://openapi.api.govee.com/router/api/v1/user/devices", exc=weg)
    aioclient_mock.post("https://openapi.api.govee.com/router/api/v1/device/diy-scenes", exc=weg)
    aioclient_mock.get("https://app2.govee.com/appsku/v1/light-effect-libraries?sku=H6022", exc=weg)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    z = hass.states.get(LICHT)
    assert z.state == "on"
    assert "Natur · Forest" in z.attributes["effect_list"] and "Eigene: tt" in z.attributes["effect_list"]
    assert hass.states.get("light.govee_h6022_segment_15_ganz_oben") is not None
    assert "nicht erreichbar" in z.attributes["cloud"]                  # und es steht da, dass die Cloud fehlt


async def test_einrichtung_findet_die_lampe(hass: HomeAssistant, lampe, aioclient_mock) -> None:
    aioclient_mock.get("https://app2.govee.com/appsku/v1/light-effect-libraries?sku=H6022", json=KATALOG)
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert r["type"] == "form"
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"wahl": KENNUNG})
    assert r["type"] == "create_entry"
    assert r["title"] == "Govee H6022"
    assert r["data"] == {"geraet": KENNUNG, "ip": IP, "sku": "H6022"}
    await hass.async_block_till_done()
    assert hass.states.get(LICHT).state == "on"
    # ein zweites Mal wird sie nicht mehr angeboten
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {"wahl": "von_hand", "ip": IP})
    assert r["type"] == "abort"


def _block(farbe, art, variante):
    """Ein Szenen-Parameterblock im Format der H6022: eine Schicht, eine Farbgruppe, eine Bewegung."""
    gruppe = bytes([3, *farbe, 0, 1, 2])
    schicht = bytes([0x03]) + (len(gruppe) + 1).to_bytes(2, "little") + bytes([1]) + gruppe
    schicht += bytes([0x32, 0x64, art, 0x00, variante, 0xFF, 0xFF, 0, 0, 0, 0])
    roh = bytes([0x41, 1, 1, 1, 0x64, 0x00, 0x01]) + len(schicht).to_bytes(2, "little") + schicht
    return __import__("base64").b64encode(roh).decode()


FAMILIEN = {"data": {"categories": [
    {"categoryName": "Natural", "scenes": [
        {"sceneName": "Sunrise", "lightEffects": [{"sceneCode": 1, "scenceParam": _block((255, 190, 11), 3, 1)}]},
        {"sceneName": "Sunset", "lightEffects": [{"sceneCode": 2, "scenceParam": _block((255, 0, 0), 3, 1)}]},
        {"sceneName": "Aurora", "lightEffects": [{"sceneCode": 3, "scenceParam": _block((0, 255, 0), 6, 1)}]},
        {"sceneName": "Easter Egg", "lightEffects": [{"sceneCode": 4, "scenceParam": _block((0, 0, 255), 6, 1)}]},
        {"sceneName": "Fire", "lightEffects": [{"sceneCode": 40, "scenceParam": ""}]},
        {"sceneName": "Ocean", "lightEffects": [{"sceneCode": 43, "scenceParam": ""}]},
    ]},
    {"categoryName": "Festival", "scenes": [
        {"sceneName": "Christmas Baubles", "lightEffects": [{"sceneCode": 5, "scenceParam": _block((255, 255, 0), 3, 1)}]},
        {"sceneName": "Candy Cane", "lightEffects": [{"sceneCode": 6, "scenceParam": _block((255, 0, 0), 6, 1)}]},
        {"sceneName": "Smudge", "lightEffects": [{"sceneCode": 7, "scenceParam": _block((255, 0, 0), 2, 1)}]},
    ]},
]}}


async def test_gleiche_bewegung_nur_einmal_weihnachtliches_bleibt(hass: HomeAssistant, lampe, aioclient_mock) -> None:
    aioclient_mock.get("https://app2.govee.com/appsku/v1/light-effect-libraries?sku=H6022", json=FAMILIEN)
    entry = MockConfigEntry(domain=DOMAIN, title="Govee H6022", unique_id=KENNUNG, data={"geraet": KENNUNG, "ip": IP, "sku": "H6022"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    z = hass.states.get(LICHT)
    assert z.attributes["effect_list"] == [
        "Natur · Fire", "Natur · Ocean",                       # eingebaute Szenen bleiben alle
        "Feste · Candy Cane – rot",                            # Bewegung 6.1: Candy Cane statt Aurora / Easter Egg
        "Feste · Christmas Baubles – gelb",                    # Bewegung 3.1: Christmas statt Sunrise / Sunset
        "Feste · Smudge – rot",                                # einzige mit Bewegung 2.1
    ]
    assert z.attributes["szenen_ausgeblendet"] == ["Aurora", "Easter Egg", "Sunrise", "Sunset"]
    # ausgeblendete lassen sich weiter aufrufen
    await hass.services.async_call("light", "turn_on", {"entity_id": LICHT, "effect": "Sunrise"}, blocking=True)
    assert lampe.befehle[-1][0] == "ptReal"
    z = hass.states.get(LICHT)
    assert z.attributes["effect"] == "Natur · Sunrise – gelb"
    assert z.attributes["bewegung"] == "3.1"
    # abgeschaltet: wieder alle
    hass.config_entries.async_update_entry(entry, options={"api_key": "", "ausduennen": False})
    await hass.async_block_till_done()
    assert len(hass.states.get(LICHT).attributes["effect_list"]) == 9


async def test_blinkmuster_geht_lokal(hass: HomeAssistant, lampe, aioclient_mock) -> None:
    await _aufbau(hass, aioclient_mock)
    await hass.services.async_call(DOMAIN, "blinkmuster", {"entity_id": LICHT, "reihen": [1, 2, 3], "farbe": [255, 0, 0], "grundfarbe": [255, 170, 90], "grund_helligkeit": 50}, blocking=True)
    cmd, daten = lampe.befehle[-1]
    assert cmd == "ptReal"
    block = pakete.blinkmuster([0, 1, 2], (255, 0, 0), (255, 170, 90), 50, 50)
    assert daten["command"] == pakete.als_base64(pakete.szene(pakete.CODE_EIGENES_BILD, block, "H6022"))
    roh = __import__("base64").b64decode(block)
    assert roh[:7] == bytes([0x41, 255, 170, 90, 50, 0, 1])          # Grundfarbe und ihre Helligkeit
    assert roh[13] == 36 and list(roh[17:53]) == list(range(36))    # drei Reihen zu zwoelf LEDs
    assert hass.states.get(LICHT).attributes["effect"] == "Blinkmuster"
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(DOMAIN, "blinkmuster", {"entity_id": LICHT, "reihen": [12]}, blocking=True)
