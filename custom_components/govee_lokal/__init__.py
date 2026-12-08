"""Govee Lokal: Govee-Lampen ohne Bridge und ohne Konto-Anmeldung.

Ein/Aus, Helligkeit, Farbe, Farbtemperatur, die fertigen Szenen und der Zustand laufen ueber die
LAN-Schnittstelle der Lampe (UDP im eigenen Netz). Segmentfarben, Musikmodi, eigene Szenen und
Schnappschuesse bietet die Lampe lokal nicht an - dafuer nutzt die Integration, wenn ein API-Schluessel
eingetragen ist, Govees offizielle Schnittstelle (einzelne Aufrufe, keine Sitzung).
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DOMAIN
from .geraet import Geraet
from .lan import LanHub, PortBelegt

PLATFORMS = [Platform.LIGHT, Platform.NUMBER, Platform.SWITCH, Platform.BUTTON]


async def hub_holen(hass: HomeAssistant) -> LanHub:
    """Der eine gemeinsame Lauscher am Antwort-Port."""
    hub: LanHub | None = hass.data.get(DOMAIN)
    if hub is None:
        hub = LanHub()
        await hub.starten()
        hass.data[DOMAIN] = hub
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, lambda _e: hub.beenden())
    return hub


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    try:
        hub = await hub_holen(hass)
    except PortBelegt as fehler:
        raise ConfigEntryNotReady(
            f"UDP-Port 4002 ist belegt ({fehler}) - läuft noch govee2mqtt oder „Govee lights local“?"
        ) from fehler
    geraet = Geraet(hass, entry, hub)
    await geraet.starten()
    entry.runtime_data = geraet
    entry.async_on_unload(entry.add_update_listener(_neu_laden))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await entry.runtime_data.beenden()
    return ok


async def _neu_laden(hass: HomeAssistant, entry: ConfigEntry) -> None:
    # nur bei geaenderten Einstellungen (API-Schluessel) - eine neue IP-Adresse laedt nicht neu
    if entry.runtime_data.entry_optionen != dict(entry.options):
        await hass.config_entries.async_reload(entry.entry_id)
