"""Main daemon entrypoint for YUNZII AL68 <-> Home Assistant bridge."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import signal
from pathlib import Path
from typing import Any

import yaml

from .evdev_listener import DEFAULT_WATCH_KEYS, EvdevHotkeyMonitor
from .ha_client import HomeAssistantClient
from .hid_client import AL68HidClient, AL68HidError
from .protocol import RGB_EFFECTS, KeyboardStatus

LOGGER = logging.getLogger("al68_ha_bridge")

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "al68-ha-bridge" / "config.yaml"


class AL68BridgeApp:
    """Coordinates evdev hotkeys, USB Raw HID telemetry/RGB, and Home Assistant API."""

    def __init__(self, config: dict[str, Any]) -> None:
        self._cfg = config
        ha_cfg = config["home_assistant"]
        self._ha = HomeAssistantClient(
            base_url=ha_cfg["url"],
            token=ha_cfg["token"],
            verify_ssl=bool(ha_cfg.get("verify_ssl", True)),
        )
        self._entity_prefix = str(ha_cfg.get("entity_prefix", "yunzii_al68")).strip("_")
        self._fire_ha_events = bool(ha_cfg.get("fire_key_events", True))

        kb_cfg = config.get("keyboard", {})
        self._hid = AL68HidClient()
        self._hid_lock = asyncio.Lock()
        self._poll_interval = float(kb_cfg.get("telemetry_interval_seconds", 15))
        self._key_actions: dict[str, Any] = {
            k.upper(): v for k, v in (config.get("key_actions") or {}).items()
        }

        self._evdev = EvdevHotkeyMonitor(
            on_key=self.handle_hotkey,
            watch_keys=DEFAULT_WATCH_KEYS,
            device_name_patterns=kb_cfg.get("device_name_patterns"),
            all_keyboards=bool(kb_cfg.get("listen_all_keyboards", False)),
            min_repeat_interval_s=float(kb_cfg.get("min_repeat_interval_seconds", 0.08)),
        )
        self._last_status: KeyboardStatus | None = None
        self._usb_online: bool | None = None

        self._ha.on_event(f"{self._entity_prefix}_set_backlight", self.handle_set_backlight)
        self._ha.on_event(f"{self._entity_prefix}_notify", self.handle_notify)

    async def handle_hotkey(self, key_name: str) -> None:
        LOGGER.info("Hotkey pressed: %s", key_name)
        if self._fire_ha_events:
            await self._ha.fire_event(
                f"{self._entity_prefix}_key",
                {"key": key_name, "action": "press"},
            )

        action = self._key_actions.get(key_name.upper())
        if not action:
            return

        actions = action if isinstance(action, list) else [action]
        for step in actions:
            service_str = step.get("service", "")
            if "." not in service_str:
                LOGGER.warning("Invalid service '%s' for key %s", service_str, key_name)
                continue
            domain, service = service_str.split(".", 1)
            data = dict(step.get("data") or {})
            if "entity_id" in step and "entity_id" not in data:
                data["entity_id"] = step["entity_id"]
            await self._ha.call_service(domain, service, data)

    async def handle_set_backlight(self, data: dict[str, Any]) -> None:
        LOGGER.info("HA set_backlight request: %s", data)
        enable: bool | None = None
        if "state" in data:
            val = data["state"]
            enable = val if isinstance(val, bool) else str(val).lower() in ("on", "true", "1")
        elif "on" in data:
            enable = bool(data["on"])

        brightness = data.get("brightness")
        hs_color = data.get("hs_color")
        effect = data.get("effect")
        speed = data.get("speed")
        save = bool(data.get("save", False))

        async with self._hid_lock:
            try:
                status = await asyncio.to_thread(
                    self._hid.set_backlight,
                    enable=enable,
                    brightness=int(brightness) if brightness is not None else None,
                    hs_color=hs_color,
                    effect=effect,
                    speed=int(speed) if speed is not None else None,
                    save=save,
                )
            except AL68HidError as exc:
                LOGGER.warning("Cannot set AL68 backlight (USB HID unavailable): %s", exc)
                return

        await self._publish_status(status, force=True)

    async def handle_notify(self, data: dict[str, Any]) -> None:
        LOGGER.info("HA notify request: %s", data)
        mode = data.get("mode", "bar_blink")
        color = data.get("color", [0, 255, 128])
        duration = float(data.get("duration", 5.0))
        blink_ms = int(data.get("blink_ms", 250))

        async with self._hid_lock:
            try:
                await asyncio.to_thread(
                    self._hid.notify,
                    mode=mode,
                    color=color,
                    duration_s=duration,
                    blink_ms=blink_ms,
                )
            except AL68HidError as exc:
                LOGGER.warning("Cannot send AL68 LED notification (USB HID unavailable): %s", exc)

    async def _publish_status(self, status: KeyboardStatus, *, force: bool = False) -> None:
        prev = self._last_status
        self._last_status = status
        p = self._entity_prefix

        if force or self._usb_online is not True:
            self._usb_online = True
            await self._ha.set_state(
                f"binary_sensor.{p}_usb_connected",
                "on",
                {"friendly_name": "YUNZII AL68 USB Connected", "device_class": "connectivity"},
            )

        if force or prev is None or prev.battery_pct != status.battery_pct or prev.usb_plugged != status.usb_plugged:
            await self._ha.set_state(
                f"sensor.{p}_battery",
                status.battery_pct,
                {
                    "friendly_name": "YUNZII AL68 Battery",
                    "unit_of_measurement": "%",
                    "device_class": "battery",
                    "state_class": "measurement",
                    "usb_plugged": status.usb_plugged,
                },
            )

        if force or prev is None or prev.mode_name != status.mode_name or prev.wireless_connected != status.wireless_connected:
            await self._ha.set_state(
                f"sensor.{p}_mode",
                status.mode_name,
                {
                    "friendly_name": "YUNZII AL68 Connection Mode",
                    "wireless_channel": status.wireless_channel,
                    "wireless_connected": status.wireless_connected,
                },
            )

        if force or prev is None or prev.active_layer != status.active_layer or prev.caps_lock != status.caps_lock or prev.caps_word != status.caps_word:
            await self._ha.set_state(
                f"sensor.{p}_layer",
                status.layer_name,
                {
                    "friendly_name": "YUNZII AL68 Active Layer",
                    "layer_index": status.active_layer,
                    "default_layer": status.default_layer,
                    "caps_lock": status.caps_lock,
                    "caps_word": status.caps_word,
                },
            )

        if (
            force
            or prev is None
            or (prev.rgb_enabled, prev.rgb_mode, prev.rgb_hue, prev.rgb_sat, prev.rgb_val, prev.rgb_speed)
            != (status.rgb_enabled, status.rgb_mode, status.rgb_hue, status.rgb_sat, status.rgb_val, status.rgb_speed)
        ):
            await self._ha.set_state(
                f"sensor.{p}_backlight_state",
                "on" if status.rgb_enabled else "off",
                {
                    "friendly_name": "YUNZII AL68 Backlight State",
                    "brightness": status.rgb_val,
                    "hs_color": status.hs_color_ha,
                    "effect": status.effect_name,
                    "effect_list": RGB_EFFECTS[1:],
                    "speed": status.rgb_speed,
                },
            )

    async def _telemetry_loop(self, stop_event: asyncio.Event) -> None:
        p = self._entity_prefix
        while not stop_event.is_set():
            async with self._hid_lock:
                try:
                    status = await asyncio.to_thread(self._hid.get_status)
                except AL68HidError:
                    status = None

            if status is not None:
                try:
                    await self._publish_status(status)
                except Exception as exc:
                    LOGGER.warning("Failed pushing AL68 telemetry to HA: %s", exc)
            elif self._usb_online is not False:
                self._usb_online = False
                try:
                    await self._ha.set_state(
                        f"binary_sensor.{p}_usb_connected",
                        "off",
                        {"friendly_name": "YUNZII AL68 USB Connected", "device_class": "connectivity"},
                    )
                except Exception:
                    pass

            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._poll_interval)
            except asyncio.TimeoutError:
                pass

    async def run(self) -> None:
        stop_event = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop_event.set)
            except NotImplementedError:
                pass

        await self._ha.start()
        try:
            tasks = [
                asyncio.create_task(self._ha.run_websocket(stop_event), name="ha_ws"),
                asyncio.create_task(self._evdev.run(stop_event), name="evdev"),
                asyncio.create_task(self._telemetry_loop(stop_event), name="telemetry"),
            ]
            await stop_event.wait()
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            await self._ha.close()


def load_config(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "home_assistant" not in raw:
        raise ValueError(f"Invalid config file {path}: missing 'home_assistant' section")
    # Support optional HA_TOKEN environment variable override
    env_token = os.environ.get("HA_TOKEN")
    if env_token:
        raw["home_assistant"]["token"] = env_token
    if not raw["home_assistant"].get("token"):
        raise ValueError("Home Assistant Long-Lived Access Token is required in config.yaml or HA_TOKEN env var")
    return raw


def run() -> None:
    parser = argparse.ArgumentParser(description="YUNZII AL68 <-> Home Assistant bridge")
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"Path to YAML config (default: {DEFAULT_CONFIG_PATH})",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s [%(name)s] %(message)s",
    )
    cfg = load_config(args.config)
    asyncio.run(AL68BridgeApp(cfg).run())


if __name__ == "__main__":
    run()
