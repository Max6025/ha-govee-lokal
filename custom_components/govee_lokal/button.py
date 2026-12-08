"""Listen neu laden: nach einer neuen eigenen Szene oder einem neuen Schnappschuss in der Govee-App."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory

from .entity import GoveeEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    async_add_entities([ListenLaden(entry, "listen_laden")])


class ListenLaden(GoveeEntity, ButtonEntity):
    _attr_translation_key = "listen_laden"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:playlist-edit"

    async def async_press(self) -> None:
        await self.geraet.katalog_laden()
        await self.geraet.listen_laden()
