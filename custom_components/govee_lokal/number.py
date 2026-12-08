"""Empfindlichkeit der Musikmodi."""
from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE, EntityCategory

from .entity import GoveeEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    if entry.runtime_data.cloud:
        async_add_entities([Empfindlichkeit(entry, "musik_empfindlichkeit")])


class Empfindlichkeit(GoveeEntity, NumberEntity):
    _attr_translation_key = "musik_empfindlichkeit"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:microphone"

    @property
    def native_value(self) -> float:
        return self.geraet.musik_empfindlichkeit

    async def async_set_native_value(self, value: float) -> None:
        self.geraet.musik_empfindlichkeit = int(value)
        self.geraet.sichern()
        self.geraet.melden()
        await self.geraet.musik_neu_senden()
