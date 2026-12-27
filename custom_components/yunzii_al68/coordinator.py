"""Push-only coordinator holding live state for the YUNZII AL68 keyboard."""

from __future__ import annotations

from dataclasses import dataclass, field
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN, RGB_EFFECT_LIST

LOGGER = logging.getLogger(__name__)


@dataclass
class YunziiAL68State:
    """Live state of the YUNZII AL68 keyboard pushed by the desktop bridge."""

    bridge_connected: bool = False
    usb_connected: bool = False
    battery_pct: int | None = None
    usb_plugged: bool = False
    mode: str | None = None
    wireless_channel: int | None = None
    wireless_connected: bool = False
    layer: str | None = None
    layer_index: int | None = None
    default_layer: int | None = None
    caps_lock: bool = False
    caps_word: bool = False
    rgb_on: bool = False
    rgb_brightness: int = 128
    rgb_hs_color: tuple[float, float] = (0.0, 100.0)
    rgb_effect: str = "Solid Color"
    rgb_effect_list: list[str] = field(default_factory=lambda: list(RGB_EFFECT_LIST))
    rgb_speed: int = 128
    last_key: str | None = None


class YunziiAL68Coordinator(DataUpdateCoordinator[YunziiAL68State]):
    """Push-driven coordinator updated directly via Home Assistant WebSocket commands."""

    def __init__(self, hass: HomeAssistant, name: str) -> None:
        super().__init__(
            hass,
            LOGGER,
            name=f"{DOMAIN}_{name}",
            update_interval=None,
        )
        self.data = YunziiAL68State()
        self._key_listeners: list[Any] = []

    def register_key_listener(self, callback_fn: Any) -> Any:
        self._key_listeners.append(callback_fn)

        def _unsub() -> None:
            if callback_fn in self._key_listeners:
                self._key_listeners.remove(callback_fn)

        return _unsub

    def apply_bridge_status(self, *, connected: bool, usb_connected: bool | None = None) -> None:
        self.data.bridge_connected = connected
        if not connected:
            self.data.usb_connected = False
        elif usb_connected is not None:
            self.data.usb_connected = usb_connected
        self.async_set_updated_data(self.data)

    def apply_telemetry(self, payload: dict[str, Any]) -> None:
        st = self.data
        st.bridge_connected = True
        st.usb_connected = bool(payload.get("usb_connected", True))

        if st.usb_connected:
            if "battery_pct" in payload and payload["battery_pct"] is not None:
                st.battery_pct = int(payload["battery_pct"])
            if "usb_plugged" in payload:
                st.usb_plugged = bool(payload["usb_plugged"])
            if "mode" in payload:
                st.mode = str(payload["mode"])
            if "wireless_channel" in payload and payload["wireless_channel"] is not None:
                st.wireless_channel = int(payload["wireless_channel"])
            if "wireless_connected" in payload:
                st.wireless_connected = bool(payload["wireless_connected"])
            if "layer" in payload:
                st.layer = str(payload["layer"])
            if "layer_index" in payload and payload["layer_index"] is not None:
                st.layer_index = int(payload["layer_index"])
            if "default_layer" in payload and payload["default_layer"] is not None:
                st.default_layer = int(payload["default_layer"])
            if "caps_lock" in payload:
                st.caps_lock = bool(payload["caps_lock"])
            if "caps_word" in payload:
                st.caps_word = bool(payload["caps_word"])
            if "rgb_on" in payload:
                st.rgb_on = bool(payload["rgb_on"])
            if "rgb_brightness" in payload and payload["rgb_brightness"] is not None:
                st.rgb_brightness = max(0, min(255, int(payload["rgb_brightness"])))
            if "rgb_hs_color" in payload and isinstance(payload["rgb_hs_color"], (list, tuple)) and len(payload["rgb_hs_color"]) == 2:
                st.rgb_hs_color = (float(payload["rgb_hs_color"][0]), float(payload["rgb_hs_color"][1]))
            if "rgb_effect" in payload and payload["rgb_effect"]:
                st.rgb_effect = str(payload["rgb_effect"])
            if "rgb_effect_list" in payload and isinstance(payload["rgb_effect_list"], list) and payload["rgb_effect_list"]:
                st.rgb_effect_list = [str(x) for x in payload["rgb_effect_list"]]
            if "rgb_speed" in payload and payload["rgb_speed"] is not None:
                st.rgb_speed = max(0, min(255, int(payload["rgb_speed"])))

        self.async_set_updated_data(st)

    def record_keypress(self, key: str) -> None:
        self.data.bridge_connected = True
        self.data.last_key = key
        self.async_set_updated_data(self.data)
        for listener in list(self._key_listeners):
            listener(key)
