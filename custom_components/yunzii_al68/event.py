"""Native Home Assistant Event entity for YUNZII AL68 F13-F24 hotkeys."""

from __future__ import annotations

from homeassistant.components.event import EventDeviceClass, EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import YunziiAL68ConfigEntry
from .const import TRIGGER_KEYS
from .entity import YunziiAL68Entity

EVENT_TYPES: list[str] = [k.lower() for k in TRIGGER_KEYS]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YunziiAL68ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([YunziiAL68HotkeyEventEntity(entry.runtime_data, entry)])


class YunziiAL68HotkeyEventEntity(YunziiAL68Entity, EventEntity):
    """Fires a native HA Event entity whenever F13-F24 is pressed on the AL68."""

    _attr_translation_key = "hotkey"
    _attr_device_class = EventDeviceClass.BUTTON
    _attr_event_types = EVENT_TYPES

    def __init__(self, coordinator, entry: YunziiAL68ConfigEntry) -> None:
        super().__init__(coordinator, entry, "hotkey")
        self._unsub_key = None

    @property
    def available(self) -> bool:
        return self.coordinator.data.bridge_connected

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._unsub_key = self.coordinator.register_key_listener(self._handle_key)

    async def async_will_remove_from_hass(self) -> None:
        if self._unsub_key is not None:
            self._unsub_key()
            self._unsub_key = None
        await super().async_will_remove_from_hass()

    @callback
    def _handle_key(self, key: str) -> None:
        event_type = key.lower()
        if event_type in self._attr_event_types:
            self._trigger_event(event_type, {"key": key.upper()})
            self.async_write_ha_state()
