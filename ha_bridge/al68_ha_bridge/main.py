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

from .clock import (
    CENTER_COLON_LEDS,
    build_scroll_canvas,
    format_time_str,
    render_pair_digits,
    render_static_frame,
    sample_canvas_frame,
)
from .evdev_listener import DEFAULT_WATCH_KEYS, EvdevHotkeyMonitor
from .ha_client import HomeAssistantClient
from .hid_client import AL68HidClient, AL68HidError
from .protocol import RGB_EFFECTS, KeyboardStatus

LOGGER = logging.getLogger("al68_ha_bridge")

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "al68-ha-bridge" / "config.yaml"

WS_CMD_TELEMETRY = "yunzii_al68/telemetry"
WS_CMD_KEYPRESS = "yunzii_al68/keypress"
WS_CMD_BRIDGE_STATUS = "yunzii_al68/bridge_status"


class AL68BridgeApp:
    """Coordinates evdev hotkeys, USB Raw HID telemetry/RGB, and Home Assistant integration."""

    def __init__(self, config: dict[str, Any]) -> None:
        self._cfg = config
        ha_cfg = config["home_assistant"]
        self._ha = HomeAssistantClient(
            base_url=ha_cfg["url"],
            token=ha_cfg["token"],
            verify_ssl=bool(ha_cfg.get("verify_ssl", True)),
        )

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
        self._clock_task: asyncio.Task[None] | None = None

        self._ha.on_event("yunzii_al68_set_backlight", self.handle_set_backlight)
        self._ha.on_event("yunzii_al68_notify", self.handle_notify)
        self._ha.on_event("yunzii_al68_set_leds", self.handle_set_leds)
        self._ha.on_event("yunzii_al68_clear_leds", self.handle_clear_leds)
        self._ha.on_event("yunzii_al68_show_time", self.handle_show_time)
        self._ha.on_connect(self.handle_ha_connected)

    async def handle_ha_connected(self) -> None:
        await self._ha.send_ws_command(WS_CMD_BRIDGE_STATUS, connected=True)
        await self.poll_and_publish(force=True)

    async def handle_hotkey(self, key_name: str) -> None:
        key = key_name.upper()
        LOGGER.info("Hotkey pressed: %s", key)

        # Primary path: send to yunzii_al68 HA integration (fires native Device Automation Trigger!)
        sent = await self._ha.send_ws_command(WS_CMD_KEYPRESS, key=key, action="press")
        if not sent:
            # Fallback if WS is temporarily reconnecting
            await self._ha.fire_event("yunzii_al68_key", {"key": key, "action": "press"})

        # Optional local key_actions in config.yaml (not required when using HA UI Device Triggers)
        action = self._key_actions.get(key)
        if not action:
            return

        actions = action if isinstance(action, list) else [action]
        for step in actions:
            service_str = step.get("service", "")
            if "." not in service_str:
                LOGGER.warning("Invalid service '%s' for key %s", service_str, key)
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

    async def handle_set_leds(self, data: dict[str, Any]) -> None:
        LOGGER.info("HA set_leds request: %s", data)
        leds = data.get("leds", "all")
        animation = data.get("animation", "solid")
        color = data.get("color", [0, 255, 128])
        speed_ms = int(data.get("speed_ms", 500))
        duration = float(data.get("duration", 0.0))
        clear_others = bool(data.get("clear_others", False))

        async with self._hid_lock:
            try:
                await asyncio.to_thread(
                    self._hid.set_leds,
                    leds=leds,
                    animation=animation,
                    color=color,
                    speed_ms=speed_ms,
                    duration_s=duration,
                    clear_others=clear_others,
                )
            except (AL68HidError, ValueError) as exc:
                LOGGER.warning("Cannot set AL68 per-LED state: %s", exc)

    async def _cancel_clock_task(self) -> None:
        task = self._clock_task
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._clock_task = None

    async def handle_clear_leds(self, data: dict[str, Any]) -> None:
        LOGGER.info("HA clear_leds request: %s", data)
        leds = data.get("leds")
        if leds is None or leds == [] or leds == "":
            await self._cancel_clock_task()

        async with self._hid_lock:
            try:
                await asyncio.to_thread(self._hid.clear_leds, leds)
            except (AL68HidError, ValueError) as exc:
                LOGGER.warning("Cannot clear AL68 per-LED state: %s", exc)

    async def handle_show_time(self, data: dict[str, Any]) -> None:
        LOGGER.info("HA show_time request: %s", data)
        await self._cancel_clock_task()
        self._clock_task = asyncio.create_task(self._run_show_time(data), name="show_time")

    async def _hid_show_frame(
        self,
        *,
        bg_color: list[int],
        layers: list[tuple[list[int], str, list[int], int]],
    ) -> None:
        """Apply background + per-layer LED groups atomically under the HID lock."""
        async with self._hid_lock:
            await asyncio.to_thread(
                self._hid.set_leds,
                leds="all",
                animation="solid",
                color=bg_color,
                clear_others=True,
            )
            for leds, anim, col, spd in layers:
                if leds:
                    await asyncio.to_thread(
                        self._hid.set_leds,
                        leds=leds,
                        animation=anim,
                        color=col,
                        speed_ms=spd,
                    )

    async def _run_show_time(self, data: dict[str, Any]) -> None:
        style = str(data.get("style", "pair")).strip().lower()
        duration = max(1.0, min(300.0, float(data.get("duration", 10.0))))
        hour_color = list(data.get("color", [0, 220, 255]))
        minute_color = list(data.get("minute_color", [255, 160, 0]))
        bg_color = list(data.get("background_color", [0, 0, 0]))
        time_override = data.get("time") or None
        format_12h = bool(data.get("format_12h", False))
        speed_ms = int(data.get("speed_ms", 0))

        loop = asyncio.get_running_loop()
        end_time = loop.time() + duration

        try:
            if style == "static":
                blink_ms = speed_ms if speed_ms >= 50 else 500
                last_time = ""
                while loop.time() < end_time:
                    t_str = format_time_str(time_override, format_12h=format_12h)
                    if t_str != last_time:
                        last_time = t_str
                        h_leds, c_leds, m_leds = render_static_frame(t_str)
                        await self._hid_show_frame(
                            bg_color=bg_color,
                            layers=[
                                (h_leds, "solid", hour_color, 500),
                                (m_leds, "solid", minute_color, 500),
                                (c_leds, "blink", hour_color, blink_ms),
                            ],
                        )
                    await asyncio.sleep(min(1.0, max(0.05, end_time - loop.time())))

            elif style == "scroll":
                step_s = max(0.08, (speed_ms if speed_ms >= 80 else 180) / 1000.0)
                offset = 0
                colon_color = [
                    (hour_color[i] + minute_color[i]) // 2 for i in range(3)
                ]
                while loop.time() < end_time:
                    t_str = format_time_str(time_override, format_12h=format_12h)
                    canvas, width = build_scroll_canvas(t_str)
                    h_leds, c_leds, m_leds = sample_canvas_frame(canvas, offset)
                    await self._hid_show_frame(
                        bg_color=bg_color,
                        layers=[
                            (h_leds, "solid", hour_color, 500),
                            (c_leds, "solid", colon_color, 500),
                            (m_leds, "solid", minute_color, 500),
                        ],
                    )
                    offset = (offset + 1) % width
                    await asyncio.sleep(min(step_s, max(0.02, end_time - loop.time())))

            else:  # "pair": big HH then MM in the two full 5-row zones
                half_s = max(0.5, (speed_ms if speed_ms >= 500 else 2000) / 1000.0)
                show_hours = True
                while loop.time() < end_time:
                    t_str = format_time_str(time_override, format_12h=format_12h)
                    hh, mm = t_str.split(":", 1)
                    digits = hh if show_hours else mm
                    col = hour_color if show_hours else minute_color
                    leds = render_pair_digits(digits)
                    # Indicator bar shows cyan/hour vs amber/minute & center colon blinks on hours
                    bar_led = [3] if show_hours else [4]
                    layers: list[tuple[list[int], str, list[int], int]] = [
                        (leds, "fade_in", col, 220),
                        (bar_led, "solid", col, 500),
                    ]
                    if show_hours:
                        layers.append((CENTER_COLON_LEDS, "blink", col, 450))
                    await self._hid_show_frame(bg_color=bg_color, layers=layers)
                    show_hours = not show_hours
                    await asyncio.sleep(min(half_s, max(0.05, end_time - loop.time())))
        except asyncio.CancelledError:
            raise
        except (AL68HidError, ValueError) as exc:
            LOGGER.warning("AL68 show_time stopped: %s", exc)
        finally:
            async with self._hid_lock:
                try:
                    await asyncio.to_thread(self._hid.clear_leds)
                except AL68HidError:
                    pass

    async def _publish_status(self, status: KeyboardStatus, *, force: bool = False) -> None:
        if not force and self._usb_online is True and status == self._last_status:
            return
        self._last_status = status
        self._usb_online = True
        payload = {
            "usb_connected": True,
            "battery_pct": status.battery_pct,
            "usb_plugged": status.usb_plugged,
            "mode": status.mode_name,
            "wireless_channel": status.wireless_channel,
            "wireless_connected": status.wireless_connected,
            "layer": status.layer_name,
            "layer_index": status.active_layer,
            "default_layer": status.default_layer,
            "caps_lock": status.caps_lock,
            "caps_word": status.caps_word,
            "rgb_on": status.rgb_enabled,
            "rgb_brightness": status.rgb_val,
            "rgb_hs_color": status.hs_color_ha,
            "rgb_effect": status.effect_name,
            "rgb_effect_list": RGB_EFFECTS[1:],
            "rgb_speed": status.rgb_speed,
        }
        await self._ha.send_ws_command(WS_CMD_TELEMETRY, data=payload)

    async def poll_and_publish(self, *, force: bool = False) -> None:
        async with self._hid_lock:
            try:
                status = await asyncio.to_thread(self._hid.get_status)
            except AL68HidError:
                status = None

        if status is not None:
            await self._publish_status(status, force=force)
        elif force or self._usb_online is not False:
            self._usb_online = False
            await self._ha.send_ws_command(
                WS_CMD_BRIDGE_STATUS, connected=True, usb_connected=False
            )

    async def _telemetry_loop(self, stop_event: asyncio.Event) -> None:
        while not stop_event.is_set():
            if self._ha.ws_connected:
                try:
                    await self.poll_and_publish()
                except Exception as exc:
                    LOGGER.warning("Failed pushing AL68 telemetry to HA: %s", exc)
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
            await self._ha.send_ws_command(WS_CMD_BRIDGE_STATUS, connected=False)
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        finally:
            await self._cancel_clock_task()
            await self._ha.close()


def load_config(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "home_assistant" not in raw:
        raise ValueError(f"Invalid config file {path}: missing 'home_assistant' section")
    env_token = os.environ.get("HA_TOKEN")
    if env_token:
        raw["home_assistant"]["token"] = env_token
    if not raw["home_assistant"].get("token"):
        raise ValueError(
            "Home Assistant Long-Lived Access Token is required in config.yaml or HA_TOKEN env var"
        )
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
