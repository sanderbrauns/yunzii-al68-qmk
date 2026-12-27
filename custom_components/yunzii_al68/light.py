"""Native Home Assistant Light entity for the YUNZII AL68 RGB Matrix backlight."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import YunziiAL68ConfigEntry
from .const import EVENT_SET_BACKLIGHT
from .entity import YunziiAL68Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YunziiAL68ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([YunziiAL68BacklightEntity(entry.runtime_data, entry)])


class YunziiAL68BacklightEntity(YunziiAL68Entity, LightEntity):
    """Controls the YUNZII AL68 keyboard backlight directly from Home Assistant."""

    _attr_translation_key = "backlight"
    _attr_supported_color_modes = {ColorMode.HS}
    _attr_color_mode = ColorMode.HS
    _attr_supported_features = LightEntityFeature.EFFECT

    def __init__(self, coordinator, entry: YunziiAL68ConfigEntry) -> None:
        super().__init__(coordinator, entry, "backlight")

    @property
    def available(self) -> bool:
        return self.coordinator.data.bridge_connected and self.coordinator.data.usb_connected

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.rgb_on

    @property
    def brightness(self) -> int:
        return self.coordinator.data.rgb_brightness

    @property
    def hs_color(self) -> tuple[float, float]:
        return self.coordinator.data.rgb_hs_color

    @property
    def effect(self) -> str:
        return self.coordinator.data.rgb_effect

    @property
    def effect_list(self) -> list[str]:
        return self.coordinator.data.rgb_effect_list

    async def async_turn_on(self, **kwargs: Any) -> None:
        event_data: dict[str, Any] = {"state": "on"}
        st = self.coordinator.data
        st.rgb_on = True

        if ATTR_BRIGHTNESS in kwargs:
            brightness = max(0, min(255, int(kwargs[ATTR_BRIGHTNESS])))
            event_data["brightness"] = brightness
            st.rgb_brightness = brightness

        if ATTR_HS_COLOR in kwargs:
            h, s = kwargs[ATTR_HS_COLOR]
            event_data["hs_color"] = [float(h), float(s)]
            st.rgb_hs_color = (float(h), float(s))

        if ATTR_EFFECT in kwargs:
            effect = str(kwargs[ATTR_EFFECT])
            event_data["effect"] = effect
            st.rgb_effect = effect

        self.coordinator.async_set_updated_data(st)
        self.hass.bus.async_fire(EVENT_SET_BACKLIGHT, event_data)

    async def async_turn_off(self, **kwargs: Any) -> None:
        st = self.coordinator.data
        st.rgb_on = False
        self.coordinator.async_set_updated_data(st)
        self.hass.bus.async_fire(EVENT_SET_BACKLIGHT, {"state": "off"})
