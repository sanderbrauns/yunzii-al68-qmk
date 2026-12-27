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
    CONF_NAME,
    DEFAULT_NAME,
    DOMAIN,
    EVENT_KEYPRESS,
    EVENT_NOTIFY,
    NOTIFY_MODES,
    SERVICE_NOTIFY,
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
    if hass.services.has_service(DOMAIN, SERVICE_NOTIFY):
        return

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
        if hass.services.has_service(DOMAIN, SERVICE_NOTIFY):
            hass.services.async_remove(DOMAIN, SERVICE_NOTIFY)
    return unloaded
