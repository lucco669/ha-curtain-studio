"""Shared entity base: one device per curtain, linked to the Hello Fairy device."""

from __future__ import annotations

from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL_STATUS
from .player import CurtainEngine


class EngineEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, engine: CurtainEngine, key: str) -> None:
        self.engine = engine
        self._attr_unique_id = f"{engine.address}_{key}"
        self._attr_translation_key = key
        info = dict(
            identifiers={(DOMAIN, engine.address)},
            name="Curtain Studio",
            manufacturer="curtain_studio",
            model="20x20 LED curtain",
        )
        parents = dr.async_get(engine.hass).async_get_devices(
            identifiers={("hello_fairy_ble", engine.address)}
        )
        if parents:
            info["via_device_id"] = next(iter(parents)).id
        self._attr_device_info = DeviceInfo(**info)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, SIGNAL_STATUS.format(self.engine.address), self.async_write_ha_state
            )
        )
