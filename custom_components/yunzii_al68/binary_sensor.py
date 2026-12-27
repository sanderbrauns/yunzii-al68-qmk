"""Binary sensors for the YUNZII AL68 keyboard."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import YunziiAL68ConfigEntry
from .coordinator import YunziiAL68State
from .entity import YunziiAL68Entity


@dataclass(frozen=True, kw_only=True)
class YunziiAL68BinarySensorDescription(BinarySensorEntityDescription):
    value_fn: Callable[[YunziiAL68State], bool]
    always_available: bool = False
    requires_usb: bool = True


BINARY_SENSOR_DESCRIPTIONS: tuple[YunziiAL68BinarySensorDescription, ...] = (
    YunziiAL68BinarySensorDescription(
        key="bridge_connected",
        translation_key="bridge_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        always_available=True,
        requires_usb=False,
        value_fn=lambda s: s.bridge_connected,
    ),
    YunziiAL68BinarySensorDescription(
        key="usb_connected",
        translation_key="usb_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        always_available=True,
        requires_usb=False,
        value_fn=lambda s: s.bridge_connected and s.usb_connected,
    ),
    YunziiAL68BinarySensorDescription(
        key="caps_lock",
        translation_key="caps_lock",
        icon="mdi:apple-keyboard-caps",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.caps_lock,
    ),
    YunziiAL68BinarySensorDescription(
        key="caps_word",
        translation_key="caps_word",
        icon="mdi:format-letter-case-upper",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.caps_word,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YunziiAL68ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(
        YunziiAL68BinarySensorEntity(entry.runtime_data, entry, desc)
        for desc in BINARY_SENSOR_DESCRIPTIONS
    )


class YunziiAL68BinarySensorEntity(YunziiAL68Entity, BinarySensorEntity):
    entity_description: YunziiAL68BinarySensorDescription

    def __init__(
        self,
        coordinator,
        entry: YunziiAL68ConfigEntry,
        description: YunziiAL68BinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        if self.entity_description.always_available:
            return True
        if not self.coordinator.data.bridge_connected:
            return False
        if self.entity_description.requires_usb:
            return self.coordinator.data.usb_connected
        return True

    @property
    def is_on(self) -> bool:
        return self.entity_description.value_fn(self.coordinator.data)
