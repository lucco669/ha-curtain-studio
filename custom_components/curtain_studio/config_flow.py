"""Config flow: find Hello Fairy curtains over Home Assistant's Bluetooth."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak, async_discovered_service_info
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig, SelectSelectorMode

from . import protocol as proto
from .const import CONF_ADDRESS, CONF_ORIENTATION, DEFAULT_ORIENTATION, DOMAIN, HF_DOMAIN, ORIENTATIONS


def is_curtain(info: BluetoothServiceInfoBleak) -> bool:
    """Hello Fairy name, or the address-based service UUID nameless units send."""
    if (info.name or "").startswith(proto.NAME_PREFIX):
        return True
    mac = info.address.replace(":", "").lower()
    return any(
        uuid.lower().startswith(proto.UUID_PREFIX)
        and uuid.lower().endswith(proto.UUID_SUFFIX)
        and mac in uuid.replace("-", "").lower()
        for uuid in info.service_uuids
    )


def _label(info: BluetoothServiceInfoBleak) -> str:
    name = info.name if info.name and info.name != info.address else "Hello Fairy"
    return f"{name} ({info.address})"


class CurtainStudioConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CurtainStudioOptionsFlow()

    def __init__(self) -> None:
        self._discovered: BluetoothServiceInfoBleak | None = None
        self._found: dict[str, str] = {}

    def _in_hello_fairy(self, address: str) -> bool:
        for entry in self.hass.config_entries.async_entries(HF_DOMAIN):
            ids = {str(entry.unique_id or "").upper(), str(entry.data.get(CONF_ADDRESS, "")).upper()}
            if address.upper() in ids and entry.disabled_by is None:
                return True
        return False

    def _create(self, address: str, name: str) -> ConfigFlowResult:
        return self.async_create_entry(title=name, data={CONF_ADDRESS: address.upper()})

    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info.address.upper())
        self._abort_if_unique_id_configured()
        if not is_curtain(discovery_info):
            return self.async_abort(reason="not_supported")
        self._discovered = discovery_info
        self.context["title_placeholders"] = {"name": _label(discovery_info)}
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._discovered is not None
        info = self._discovered
        if self._in_hello_fairy(info.address):
            return self.async_abort(reason="hello_fairy_in_use")
        if user_input is not None:
            return self._create(info.address, info.name or "Hello Fairy curtain")
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm", description_placeholders={"name": _label(info)}
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address.upper(), raise_on_progress=False)
            self._abort_if_unique_id_configured()
            if self._in_hello_fairy(address):
                return self.async_abort(reason="hello_fairy_in_use")
            return self._create(address, self._found[address].rsplit(" (", 1)[0])

        configured = self._async_current_ids(include_ignore=False)
        self._found = {
            info.address.upper(): _label(info)
            for info in async_discovered_service_info(self.hass, connectable=True)
            if is_curtain(info) and info.address.upper() not in configured
        }
        if not self._found:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_ADDRESS): vol.In(self._found)}),
        )


class CurtainStudioOptionsFlow(OptionsFlow):
    """How the curtain is hung: pictures are turned to match before upload."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={**self.config_entry.options, **user_input})
        current = self.config_entry.options.get(CONF_ORIENTATION, DEFAULT_ORIENTATION)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ORIENTATION, default=current): SelectSelector(
                        SelectSelectorConfig(
                            options=ORIENTATIONS, translation_key=CONF_ORIENTATION, mode=SelectSelectorMode.LIST
                        )
                    )
                }
            ),
        )
