"""Selects: text mode, text colour, speed profile, orientation."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .color import NAMED, RAINBOW
from .const import DEFAULT_PROFILE, ORIENTATIONS, PROFILES
from .entity import EngineEntity

TEXT_MODES = ["auto", "static", "scroll", "native"]
TEXT_COLORS = [RAINBOW, *[c for c in NAMED if c not in ("black", "none", "off")]]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    engine = entry.runtime_data
    add(
        [
            OptionSelect(engine, "text_mode", TEXT_MODES, "auto", "mdi:format-text"),
            OptionSelect(engine, "text_color", TEXT_COLORS, "white", "mdi:palette"),
            OptionSelect(engine, "profile", list(PROFILES), DEFAULT_PROFILE, "mdi:speedometer", config=True),
            OrientationSelect(engine),
        ]
    )


class OptionSelect(EngineEntity, SelectEntity, RestoreEntity):
    def __init__(self, engine, key: str, options: list[str], default: str, icon: str, config: bool = False) -> None:
        super().__init__(engine, key)
        self._key = key
        self._attr_options = options
        self._attr_icon = icon
        self._default = default
        if config:
            self._attr_entity_category = EntityCategory.CONFIG

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        value = last.state if last and last.state in self.options else self._default
        self._apply(value)

    def _apply(self, value: str) -> None:
        if self._key == "profile":
            self.engine.profile = value
        else:
            setattr(self.engine, self._key, value)

    @property
    def current_option(self) -> str:
        if self._key == "profile":
            return self.engine.profile
        return getattr(self.engine, self._key, self._default)

    async def async_select_option(self, option: str) -> None:
        self._apply(option)
        self.engine._changed()  # noqa: SLF001


class OrientationSelect(EngineEntity, SelectEntity):
    """How the curtain is hung. Stored in the config entry's options, not restored state."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:flip-horizontal"
    _attr_options = ORIENTATIONS

    def __init__(self, engine) -> None:
        super().__init__(engine, "orientation")

    @property
    def current_option(self) -> str:
        return self.engine.orientation

    async def async_select_option(self, option: str) -> None:
        await self.engine.set_orientation(option)
