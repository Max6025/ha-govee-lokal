"""Die Lampe selbst und - mit API-Schluessel - je ein Licht pro Segment."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_EFFECT,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.helpers import config_validation as cv, entity_platform

from .entity import GoveeEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    geraet = entry.runtime_data
    entitaeten: list[LightEntity] = [Lampe(entry)]
    entitaeten += [Segment(entry, n) for n in range(1, geraet.segmente + 1)]
    async_add_entities(entitaeten)
    plattform = entity_platform.async_get_current_platform()
    plattform.async_register_entity_service(
        "segmente_setzen",
        {
            vol.Required("segmente"): vol.All(cv.ensure_list, [vol.Coerce(int)]),
            vol.Required("rgb_color"): vol.All(vol.Coerce(tuple), vol.ExactSequence((cv.byte, cv.byte, cv.byte))),
        },
        "async_segmente_setzen",
    )
    farbe = vol.All(vol.Coerce(tuple), vol.ExactSequence((cv.byte, cv.byte, cv.byte)))
    plattform.async_register_entity_service(
        "blinkmuster",
        {
            vol.Required("reihen"): vol.All(cv.ensure_list, [vol.Coerce(int)]),
            vol.Optional("farbe", default=(255, 0, 0)): farbe,
            vol.Optional("grundfarbe", default=(255, 170, 90)): farbe,
            vol.Optional("grund_helligkeit", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
            vol.Optional("tempo", default=50): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        },
        "async_blinkmuster",
    )


# Modelle, bei denen Segment 1 unten sitzt und das letzte oben (an der Lampe nachgesehen)
VON_UNTEN_NACH_OBEN = {"H6022"}


def _prozent(hell: int) -> int:
    return max(1, round(hell / 255 * 100))


class Lampe(GoveeEntity, LightEntity):
    _attr_name = None
    _attr_supported_color_modes = {ColorMode.RGB, ColorMode.COLOR_TEMP}
    _attr_supported_features = LightEntityFeature.EFFECT
    _attr_min_color_temp_kelvin = 2700
    _attr_max_color_temp_kelvin = 6500

    def __init__(self, entry) -> None:
        super().__init__(entry, "licht")

    @property
    def is_on(self) -> bool:
        return self.geraet.an

    @property
    def brightness(self) -> int:
        return round(self.geraet.helligkeit / 100 * 255)

    @property
    def color_mode(self) -> ColorMode:
        return ColorMode.COLOR_TEMP if self.geraet.kelvin else ColorMode.RGB

    @property
    def rgb_color(self) -> tuple[int, int, int]:
        return self.geraet.rgb

    @property
    def color_temp_kelvin(self) -> int | None:
        return self.geraet.kelvin or None

    @property
    def effect_list(self) -> list[str]:
        return self.geraet.effekte

    @property
    def effect(self) -> str | None:
        return self.geraet.effekt

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        g = self.geraet
        return {
            "adresse": g.ip,
            "segmente": g.segmente,
            "cloud": "kein API-Schlüssel" if not g.cloud else (g.cloud_fehler or "in Ordnung"),
            # Kennzahlen der Bewegung der laufenden Szene (Art.Variante je Schicht) - gleiche Zahlen = gleiche Bewegung
            "bewegung": " + ".join(f"{a}.{v}" for a, v in g.alle_szenen.get(g.effekt or "", {}).get("bewegung", [])) or None,
            # Szenen, die wegen gleicher Bewegung nicht in der Effektliste stehen (ueber den Namen weiter aufrufbar)
            "szenen_ausgeblendet": sorted(s.get("name", a) for a, s in g.alle_szenen.items() if a not in g.szenen),
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        g = self.geraet
        if not g.an:
            await g.schalten(True)
        if ATTR_BRIGHTNESS in kwargs:
            await g.helligkeit_setzen(_prozent(kwargs[ATTR_BRIGHTNESS]))
        if ATTR_RGB_COLOR in kwargs:
            await g.farbe_setzen(kwargs[ATTR_RGB_COLOR])
        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            await g.kelvin_setzen(kwargs[ATTR_COLOR_TEMP_KELVIN])
        if ATTR_EFFECT in kwargs:
            await g.effekt_setzen(kwargs[ATTR_EFFECT])

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.geraet.schalten(False)

    async def async_segmente_setzen(self, segmente: list[int], rgb_color: tuple[int, int, int]) -> None:
        await self.geraet.segmente_setzen(segmente, rgb_color)

    async def async_blinkmuster(self, reihen, farbe, grundfarbe, grund_helligkeit, tempo) -> None:
        if not self.geraet.an:
            await self.geraet.schalten(True)
        await self.geraet.blinkmuster(reihen, farbe, grundfarbe, grund_helligkeit, tempo)


class Segment(GoveeEntity, LightEntity):
    """Ein Segment. Die Lampe meldet Segmentfarben nicht zurueck - gezeigt wird, was zuletzt gesetzt wurde."""

    _attr_supported_color_modes = {ColorMode.RGB}
    _attr_color_mode = ColorMode.RGB
    _attr_icon = "mdi:led-strip-variant"

    def __init__(self, entry, nummer: int) -> None:
        super().__init__(entry, f"segment_{nummer}")
        self.nummer = nummer
        # zweistellig, damit die Liste in Home Assistant in der richtigen Reihenfolge steht (01, 02 ... 15)
        lage = ""
        if self.geraet.sku in VON_UNTEN_NACH_OBEN:
            anzahl = self.geraet.segmente
            lage = {1: " (ganz unten)", (anzahl + 1) // 2: " (Mitte)", anzahl: " (ganz oben)"}.get(nummer, "")
        self._attr_name = f"Segment {nummer:02d}{lage}"
        self._hell = 255

    @property
    def available(self) -> bool:
        return self.geraet.erreichbar and self.geraet.cloud is not None

    def _farbe(self) -> tuple[int, int, int]:
        return self.geraet.segment_farben.get(self.nummer, self.geraet.rgb if not self.geraet.kelvin else (255, 255, 255))

    @property
    def is_on(self) -> bool:
        return self.geraet.an and self._farbe() != (0, 0, 0)

    @property
    def rgb_color(self) -> tuple[int, int, int]:
        r, g, b = self._farbe()
        hoch = max(r, g, b)
        return (255, 255, 255) if hoch == 0 else tuple(round(x * 255 / hoch) for x in (r, g, b))

    @property
    def brightness(self) -> int:
        return max(self._farbe()) if self.nummer in self.geraet.segment_farben else self._hell

    async def async_turn_on(self, **kwargs: Any) -> None:
        rgb = kwargs.get(ATTR_RGB_COLOR) or self.rgb_color
        hell = kwargs.get(ATTR_BRIGHTNESS) or (self.brightness or 255)
        self._hell = hell
        if not self.geraet.an:
            await self.geraet.schalten(True)
        await self.geraet.segmente_setzen([self.nummer], tuple(round(x * hell / 255) for x in rgb))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.geraet.segmente_setzen([self.nummer], (0, 0, 0))
