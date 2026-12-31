"""YUNZII AL68 Keyboard Home Assistant custom integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr

from .const import (
    CLOCK_STYLES,
    CONF_NAME,
    DEFAULT_NAME,
    DOMAIN,
    EVENT_CLEAR_LEDS,
    EVENT_KEYPRESS,
    EVENT_NOTIFY,
    EVENT_SET_LEDS,
    EVENT_SHOW_TIME,
    LED_ANIMATIONS,
    NOTIFY_MODES,
    SERVICE_CLEAR_LEDS,
    SERVICE_NOTIFY,
    SERVICE_SET_LEDS,
    SERVICE_SHOW_TIME,
    WS_CMD_BRIDGE_STATUS,
    WS_CMD_KEYPRESS,
    WS_CMD_TELEMETRY,
)
from .coordinator import YunziiAL68Coordinator

LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.EVENT,
]

type YunziiAL68ConfigEntry = ConfigEntry[YunziiAL68Coordinator]

SERVICE_NOTIFY_SCHEMA = vol.Schema(
    {
        vol.Optional("mode", default="bar_blink"): vol.In(NOTIFY_MODES),
        vol.Optional("color", default=[0, 255, 128]): vol.All(
            [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))],
            vol.Length(min=3, max=3),
        ),
        vol.Optional("duration", default=5.0): vol.All(
            vol.Coerce(float), vol.Range(min=0.0, max=25.5)
        ),
        vol.Optional("blink_ms", default=250): vol.All(
            vol.Coerce(int), vol.Range(min=50, max=2550)
        ),
    }
)


def _normalize_leds_field(value: Any) -> list[int | str]:
    """Accept a single key/index, comma-separated string, or list of keys/indices."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [item if isinstance(item, int) else str(item).strip() for item in value]
    if isinstance(value, int):
        return [value]
    return [part.strip() for part in str(value).split(",") if part.strip()]


SERVICE_SET_LEDS_SCHEMA = vol.Schema(
    {
        vol.Required("leds"): _normalize_leds_field,
        vol.Optional("animation", default="solid"): vol.In(LED_ANIMATIONS),
        vol.Optional("color", default=[0, 255, 128]): vol.All(
            [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))],
            vol.Length(min=3, max=3),
        ),
        vol.Optional("speed_ms", default=500): vol.All(
            vol.Coerce(int), vol.Range(min=10, max=60000)
        ),
        vol.Optional("duration", default=0.0): vol.All(
            vol.Coerce(float), vol.Range(min=0.0, max=6553.5)
        ),
        vol.Optional("clear_others", default=False): bool,
    }
)

SERVICE_CLEAR_LEDS_SCHEMA = vol.Schema(
    {
        vol.Optional("leds"): _normalize_leds_field,
    }
)

_RGB_COLOR = vol.All(
    [vol.All(vol.Coerce(int), vol.Range(min=0, max=255))],
    vol.Length(min=3, max=3),
)

SERVICE_SHOW_TIME_SCHEMA = vol.Schema(
    {
        vol.Optional("duration", default=10.0): vol.All(
            vol.Coerce(float), vol.Range(min=1.0, max=300.0)
        ),
        vol.Optional("style", default="pair"): vol.In(CLOCK_STYLES),
        vol.Optional("color", default=[0, 220, 255]): _RGB_COLOR,
        vol.Optional("minute_color", default=[255, 160, 0]): _RGB_COLOR,
        vol.Optional("background_color", default=[0, 0, 0]): _RGB_COLOR,
        vol.Optional("speed_ms", default=0): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=10000)
        ),
        vol.Optional("time"): str,
        vol.Optional("format_12h", default=False): bool,
    }
)


def _get_primary_entry_and_coordinator(
    hass: HomeAssistant,
) -> tuple[YunziiAL68ConfigEntry | None, YunziiAL68Coordinator | None]:
    entries = hass.config_entries.async_entries(DOMAIN)
    for entry in entries:
        coord = getattr(entry, "runtime_data", None)
        if coord is not None:
            return entry, coord
    return None, None


def _get_device_id(hass: HomeAssistant, entry: ConfigEntry) -> str | None:
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_device(identifiers={(DOMAIN, entry.entry_id)})
    return device.id if device is not None else None


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_CMD_TELEMETRY,
        vol.Required("data"): dict,
    }
)
@websocket_api.async_response
async def ws_handle_telemetry(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Receive live keyboard status telemetry from the Ubuntu Desktop bridge."""
    _, coordinator = _get_primary_entry_and_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_configured", "YUNZII AL68 integration is not configured")
        return

    coordinator.apply_telemetry(msg["data"])
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_CMD_KEYPRESS,
        vol.Required("key"): str,
        vol.Optional("action", default="press"): str,
    }
)
@websocket_api.async_response
async def ws_handle_keypress(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Receive an F13-F24 keypress from the desktop bridge and fire HA Device Trigger."""
    entry, coordinator = _get_primary_entry_and_coordinator(hass)
    if entry is None or coordinator is None:
        connection.send_error(msg["id"], "not_configured", "YUNZII AL68 integration is not configured")
        return

    key = msg["key"].strip().upper()
    action = msg.get("action", "press")
    coordinator.record_keypress(key)

    device_id = _get_device_id(hass, entry)
    event_data: dict[str, Any] = {"key": key, "action": action}
    if device_id is not None:
        event_data["device_id"] = device_id
    hass.bus.async_fire(EVENT_KEYPRESS, event_data)
    connection.send_result(msg["id"], {"ok": True, "key": key, "device_id": device_id})


@websocket_api.websocket_command(
    {
        vol.Required("type"): WS_CMD_BRIDGE_STATUS,
        vol.Required("connected"): bool,
        vol.Optional("usb_connected"): bool,
    }
)
@websocket_api.async_response
async def ws_handle_bridge_status(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Update desktop bridge & USB connectivity status."""
    _, coordinator = _get_primary_entry_and_coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_configured", "YUNZII AL68 integration is not configured")
        return

    coordinator.apply_bridge_status(
        connected=bool(msg["connected"]),
        usb_connected=msg.get("usb_connected"),
    )
    connection.send_result(msg["id"], {"ok": True})


def _register_ws_commands(hass: HomeAssistant) -> None:
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("ws_registered"):
        return
    websocket_api.async_register_command(hass, ws_handle_telemetry)
    websocket_api.async_register_command(hass, ws_handle_keypress)
    websocket_api.async_register_command(hass, ws_handle_bridge_status)
    domain_data["ws_registered"] = True


def _register_services(hass: HomeAssistant) -> None:
    if not hass.services.has_service(DOMAIN, SERVICE_NOTIFY):
        async def handle_notify(call: ServiceCall) -> None:
            hass.bus.async_fire(
                EVENT_NOTIFY,
                {
                    "mode": call.data["mode"],
                    "color": list(call.data["color"]),
                    "duration": float(call.data["duration"]),
                    "blink_ms": int(call.data["blink_ms"]),
                },
            )

        hass.services.async_register(
            DOMAIN,
            SERVICE_NOTIFY,
            handle_notify,
            schema=SERVICE_NOTIFY_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SET_LEDS):
        async def handle_set_leds(call: ServiceCall) -> None:
            hass.bus.async_fire(
                EVENT_SET_LEDS,
                {
                    "leds": _normalize_leds_field(call.data["leds"]),
                    "animation": call.data.get("animation", "solid"),
                    "color": list(call.data.get("color", [0, 255, 128])),
                    "speed_ms": int(call.data.get("speed_ms", 500)),
                    "duration": float(call.data.get("duration", 0.0)),
                    "clear_others": bool(call.data.get("clear_others", False)),
                },
            )

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_LEDS,
            handle_set_leds,
            schema=SERVICE_SET_LEDS_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_CLEAR_LEDS):
        async def handle_clear_leds(call: ServiceCall) -> None:
            leds = call.data.get("leds")
            payload: dict[str, Any] = {}
            if leds is not None:
                payload["leds"] = _normalize_leds_field(leds)
            hass.bus.async_fire(EVENT_CLEAR_LEDS, payload)

        hass.services.async_register(
            DOMAIN,
            SERVICE_CLEAR_LEDS,
            handle_clear_leds,
            schema=SERVICE_CLEAR_LEDS_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SHOW_TIME):
        async def handle_show_time(call: ServiceCall) -> None:
            payload: dict[str, Any] = {
                "duration": float(call.data.get("duration", 10.0)),
                "style": call.data.get("style", "pair"),
                "color": list(call.data.get("color", [0, 220, 255])),
                "minute_color": list(call.data.get("minute_color", [255, 160, 0])),
                "background_color": list(call.data.get("background_color", [0, 0, 0])),
                "speed_ms": int(call.data.get("speed_ms", 0)),
                "format_12h": bool(call.data.get("format_12h", False)),
            }
            if call.data.get("time"):
                payload["time"] = str(call.data["time"]).strip()
            hass.bus.async_fire(EVENT_SHOW_TIME, payload)

        hass.services.async_register(
            DOMAIN,
            SERVICE_SHOW_TIME,
            handle_show_time,
            schema=SERVICE_SHOW_TIME_SCHEMA,
        )


async def async_setup_entry(hass: HomeAssistant, entry: YunziiAL68ConfigEntry) -> bool:
    """Set up YUNZII AL68 from a config entry."""
    name = entry.data.get(CONF_NAME, DEFAULT_NAME)
    coordinator = YunziiAL68Coordinator(hass, name)
    entry.runtime_data = coordinator

    _register_ws_commands(hass)
    _register_services(hass)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: YunziiAL68ConfigEntry) -> bool:
    """Unload a YUNZII AL68 config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and not hass.config_entries.async_entries(DOMAIN):
        for service_name in (SERVICE_NOTIFY, SERVICE_SET_LEDS, SERVICE_CLEAR_LEDS, SERVICE_SHOW_TIME):
            if hass.services.has_service(DOMAIN, service_name):
                hass.services.async_remove(DOMAIN, service_name)
    return unloaded
