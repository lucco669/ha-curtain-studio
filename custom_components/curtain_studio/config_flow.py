"""Config flow: attach Curtain Studio to a configured Hello Fairy curtain."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CONF_ADDRESS, DOMAIN
from .transport import curtain_addresses


class CurtainStudioConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        configured = {e.data.get(CONF_ADDRESS, "").upper() for e in self._async_current_entries()}
        choices = {
            c["address"].upper(): f"{c['name']} ({c['address'].upper()})"
            for c in curtain_addresses(self.hass)
            if c["address"].upper() not in configured
        }
        if not choices:
            return self.async_abort(reason="no_curtains")
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address)
            self._abort_if_unique_id_configured()
            title = choices[address].rsplit(" (", 1)[0]
            return self.async_create_entry(title=f"Curtain Studio {title}", data={CONF_ADDRESS: address})
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(choices)}),
        )
