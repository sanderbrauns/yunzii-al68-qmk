"""Sensors for the YUNZII AL68 keyboard (battery, mode, active layer, last key)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import YunziiAL68ConfigEntry
from .coordinator import YunziiAL68State
from .entity import YunziiAL68Entity


@dataclass(frozen=True, kw_only=True)
class YunziiAL68SensorDescription(SensorEntityDescription):
    value_fn: Callable[[YunziiAL68State], Any]
    attrs_fn: Callable[[YunziiAL68State], dict[str, Any]] | None = None
    requires_usb: bool = True


SENSOR_DESCRIPTIONS: tuple[YunziiAL68SensorDescription, ...] = (
    YunziiAL68SensorDescription(
        key="battery",
        translation_key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.battery_pct,
        attrs_fn=lambda s: {"usb_plugged": s.usb_plugged},
    ),
    YunziiAL68SensorDescription(
        key="connection_mode",
        translation_key="connection_mode",
        icon="mdi:keyboard-wireless",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.mode,
        attrs_fn=lambda s: {
            "wireless_channel": s.wireless_channel,
            "wireless_connected": s.wireless_connected,
        },
    ),
    YunziiAL68SensorDescription(
        key="active_layer",
        translation_key="active_layer",
        icon="mdi:layers",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.layer,
        attrs_fn=lambda s: {
            "layer_index": s.layer_index,
            "default_layer": s.default_layer,
        },
    ),
    YunziiAL68SensorDescription(
        key="last_key",
        translation_key="last_key",
        icon="mdi:keyboard",
        requires_usb=False,
        value_fn=lambda s: s.last_key,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YunziiAL68ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(
        YunziiAL68SensorEntity(entry.runtime_data, entry, desc)
        for desc in SENSOR_DESCRIPTIONS
    )


class YunziiAL68SensorEntity(YunziiAL68Entity, SensorEntity):
    entity_description: YunziiAL68SensorDescription

    def __init__(self, coordinator, entry: YunziiAL68ConfigEntry, description: YunziiAL68SensorDescription) -> None:
        super().__init__(coordinator, entry, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        if not self.coordinator.data.bridge_connected:
            return False
        if self.entity_description.requires_usb:
            return self.coordinator.data.usb_connected
        return True

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
