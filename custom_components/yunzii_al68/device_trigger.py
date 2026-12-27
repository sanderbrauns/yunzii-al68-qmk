"""Native Home Assistant Device Automation Triggers for YUNZII AL68 F13-F24 keys."""

from __future__ import annotations

from typing import Any

from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event as event_trigger
from homeassistant.const import CONF_DEVICE_ID, CONF_DOMAIN, CONF_PLATFORM, CONF_TYPE
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, EVENT_KEYPRESS, TRIGGER_KEYS

# Home Assistant 2026 migrated DEVICE_TRIGGER_BASE_SCHEMA from voluptuous to probatio.
# Match whichever schema library owns DEVICE_TRIGGER_BASE_SCHEMA so both HA 2024-2025 and 2026+ work.
try:
    import probatio as _schema_lib

    if not isinstance(DEVICE_TRIGGER_BASE_SCHEMA, _schema_lib.Schema):
        import voluptuous as _schema_lib  # type: ignore[no-redef]
except ImportError:
    import voluptuous as _schema_lib  # type: ignore[no-redef]

TRIGGER_TYPES: set[str] = {f"{key.lower()}_pressed" for key in TRIGGER_KEYS} | {"any_key_pressed"}

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend(
    {
        _schema_lib.Required(CONF_TYPE): _schema_lib.In(TRIGGER_TYPES),
    }
)


async def async_get_triggers(
    hass: HomeAssistant, device_id: str
) -> list[dict[str, Any]]:
    """Return F13-F24 press triggers for the YUNZII AL68 device in HA's Automation UI."""
    triggers: list[dict[str, Any]] = [
        {
            CONF_PLATFORM: "device",
            CONF_DEVICE_ID: device_id,
            CONF_DOMAIN: DOMAIN,
            CONF_TYPE: f"{key.lower()}_pressed",
        }
        for key in TRIGGER_KEYS
    ]
    triggers.append(
        {
            CONF_PLATFORM: "device",
            CONF_DEVICE_ID: device_id,
            CONF_DOMAIN: DOMAIN,
            CONF_TYPE: "any_key_pressed",
        }
    )
    return triggers


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    """Attach an event trigger matching the selected F13-F24 key on this device."""
    trigger_type: str = config[CONF_TYPE]
    event_data: dict[str, Any] = {CONF_DEVICE_ID: config[CONF_DEVICE_ID]}
    if trigger_type != "any_key_pressed":
        event_data["key"] = trigger_type.removesuffix("_pressed").upper()

    event_config = event_trigger.TRIGGER_SCHEMA(
        {
            "platform": "event",
            "event_type": EVENT_KEYPRESS,
            "event_data": event_data,
        }
    )
    return await event_trigger.async_attach_trigger(
        hass, event_config, action, trigger_info, platform_type="device"
    )
