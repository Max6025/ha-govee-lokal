"""Musikmodi: Farben von der Lampe waehlen lassen oder die eingestellte Farbe nehmen."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory

from .entity import GoveeEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    if entry.runtime_data.cloud:
        async_add_entities([Autofarbe(entry, "musik_autofarbe")])


class Autofarbe(GoveeEntity, SwitchEntity):
    _attr_translation_key = "musik_autofarbe"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:palette"

    @property
    def is_on(self) -> bool:
        return self.geraet.musik_autofarbe

    async def _setzen(self, an: bool) -> None:
        self.geraet.musik_autofarbe = an
        self.geraet.sichern()
        self.geraet.melden()
        await self.geraet.musik_neu_senden()

    async def async_turn_on(self, **kwargs) -> None:
        await self._setzen(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._setzen(False)
