"""Message text entity: typing a message shows it on the curtain."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .color import parse_color
from .entity import EngineEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([MessageText(entry.runtime_data)])


class MessageText(EngineEntity, TextEntity, RestoreEntity):
    _attr_native_max = 255
    _attr_icon = "mdi:message-text"

    def __init__(self, engine) -> None:
        super().__init__(engine, "message")
        self._value = ""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last and last.state not in ("unknown", "unavailable"):
            self._value = last.state

    @property
    def native_value(self) -> str:
        return self._value

    async def async_set_value(self, value: str) -> None:
        self._value = value
        self.async_write_ha_state()
        if not value.strip():
            await self.engine.stop()
            return
        mode = getattr(self.engine, "text_mode", "auto")
        color = parse_color(getattr(self.engine, "text_color", "white"))
        await self.engine.show_text(value, mode=mode, color=color, loops=0)
