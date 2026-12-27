"""Base entity for the YUNZII AL68 integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_NAME, DEFAULT_NAME, DOMAIN
from .coordinator import YunziiAL68Coordinator


class YunziiAL68Entity(CoordinatorEntity[YunziiAL68Coordinator]):
    """Shared base entity linking all AL68 controls and sensors to one HA Device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: YunziiAL68Coordinator, entry: ConfigEntry, key: str) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        device_name = entry.data.get(CONF_NAME, DEFAULT_NAME)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name,
            manufacturer="YUNZII",
            model="AL68 (QMK/Vial)",
        )
