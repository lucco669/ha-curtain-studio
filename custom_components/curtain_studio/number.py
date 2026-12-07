"""Brightness used for every frame the engine sends."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode, RestoreNumber
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import EngineEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([BrightnessNumber(entry.runtime_data)])


class BrightnessNumber(EngineEntity, RestoreNumber, NumberEntity):
    _attr_native_min_value = 1
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:brightness-6"

    def __init__(self, engine) -> None:
        super().__init__(engine, "brightness")

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_value:
            self.engine.brightness = int(last.native_value)

    @property
    def native_value(self) -> float:
        return self.engine.brightness

    async def async_set_native_value(self, value: float) -> None:
        self.engine.brightness = int(value)
        self.engine._changed()  # noqa: SLF001
