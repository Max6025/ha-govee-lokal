"""Einrichtung: Lampe im Netz suchen (oder Adresse angeben); der API-Schluessel kommt in die Einstellungen."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import hub_holen
from .const import CONF_API_KEY, CONF_AUSDUENNEN, CONF_GERAET, CONF_IP, CONF_SKU, DOMAIN
from .lan import PortBelegt

CONF_WAHL = "wahl"
VON_HAND = "von_hand"


class Einrichtung(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._gefunden: dict[str, dict] = {}

    async def _anlegen(self, info: dict):
        await self.async_set_unique_id(info["device"])
        self._abort_if_unique_id_configured(updates={CONF_IP: info["ip"]})
        return self.async_create_entry(
            title=f"Govee {info.get('sku', 'Lampe')}",
            data={CONF_GERAET: info["device"], CONF_IP: info["ip"], CONF_SKU: info.get("sku", "")},
        )

    async def async_step_user(self, user_input=None):
        fehler: dict[str, str] = {}
        try:
            hub = await hub_holen(self.hass)
        except PortBelegt:
            return self.async_abort(reason="port_belegt")
        if user_input is not None:
            wahl = user_input.get(CONF_WAHL, VON_HAND)
            if wahl != VON_HAND and wahl in self._gefunden:
                return await self._anlegen(self._gefunden[wahl])
            ip = (user_input.get(CONF_IP) or "").strip()
            info = await hub.einzeln_fragen(ip) if ip else None
            if info:
                return await self._anlegen(info)
            fehler["base"] = "keine_antwort" if ip else "ip_fehlt"
        schon = {e.unique_id for e in self._async_current_entries()}
        self._gefunden = {k: v for k, v in (await hub.suchen()).items() if k not in schon}
        auswahl = [
            selector.SelectOptionDict(value=k, label=f"{v.get('sku', '?')} – {v.get('ip')} ({k[-5:]})")
            for k, v in self._gefunden.items()
        ]
        auswahl.append(selector.SelectOptionDict(value=VON_HAND, label="Adresse selbst angeben"))
        schema = vol.Schema(
            {
                vol.Required(CONF_WAHL, default=auswahl[0]["value"]): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=auswahl, mode=selector.SelectSelectorMode.LIST)
                ),
                vol.Optional(CONF_IP): selector.TextSelector(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=fehler)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return Einstellungen()


class Einstellungen(OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_API_KEY: (user_input.get(CONF_API_KEY) or "").strip(),
                    CONF_AUSDUENNEN: bool(user_input.get(CONF_AUSDUENNEN, True)),
                }
            )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_API_KEY, description={"suggested_value": self.config_entry.options.get(CONF_API_KEY, "")}
                ): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
                vol.Required(
                    CONF_AUSDUENNEN, default=self.config_entry.options.get(CONF_AUSDUENNEN, True)
                ): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
