"""Gemeinsame Basis der Entitaeten."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .geraet import Geraet


class GoveeEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, schluessel: str) -> None:
        self.geraet: Geraet = entry.runtime_data
        self._attr_unique_id = f"{self.geraet.kennung}_{schluessel}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self.geraet.kennung)},
            name=entry.title,
            manufacturer="Govee",
            model=self.geraet.sku,
            configuration_url=None,
        )

    @property
    def available(self) -> bool:
        return self.geraet.erreichbar

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.geraet.anmelden(self.async_write_ha_state))
