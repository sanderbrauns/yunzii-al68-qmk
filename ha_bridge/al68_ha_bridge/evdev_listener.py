"""Async Linux evdev listener for YUNZII AL68 hotkeys across USB, 2.4 GHz, and Bluetooth."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

LOGGER = logging.getLogger(__name__)

# Standard Linux input keycodes for F13-F24 (unused by normal desktop apps,
# transmitted identically over USB, 2.4 GHz wireless dongle, and Bluetooth).
DEFAULT_WATCH_KEYS: dict[str, int] = {
    "F13": 183,
    "F14": 184,
    "F15": 185,
    "F16": 186,
    "F17": 187,
    "F18": 188,
    "F19": 189,
    "F20": 190,
    "F21": 191,
    "F22": 192,
    "F23": 193,
    "F24": 194,
}


def matches_al68(name: str, vendor: int, product: int, name_patterns: list[str]) -> bool:
    """Match AL68 across USB (4d4b:304e), 2.4GHz dongle, and Bluetooth device names."""
    if vendor == 0x4D4B and product == 0x304E:
        return True
    lower = name.lower()
    return any(pat.lower() in lower for pat in name_patterns)


class EvdevHotkeyMonitor:
    """Monitors matching Linux input devices for mapped keys with hotplug auto-discovery."""

    def __init__(
        self,
        *,
        on_key: Callable[[str], Awaitable[None]],
        watch_keys: dict[str, int] | None = None,
        device_name_patterns: list[str] | None = None,
        all_keyboards: bool = False,
        min_repeat_interval_s: float = 0.08,
        rescan_interval_s: float = 3.0,
    ) -> None:
        self._on_key = on_key
        self._key_by_code: dict[int, str] = {
            code: name for name, code in (watch_keys or DEFAULT_WATCH_KEYS).items()
        }
        self._name_patterns = device_name_patterns or ["yunzii", "al68", "2.4g", "usb gaming"]
        self._all_keyboards = all_keyboards
        self._min_repeat_s = min_repeat_interval_s
        self._rescan_s = rescan_interval_s
        self._active_tasks: dict[str, asyncio.Task[None]] = {}
        self._last_fired: dict[str, float] = {}

    async def run(self, stop_event: asyncio.Event) -> None:
        try:
            import evdev
        except ImportError:
            LOGGER.error("python-evdev is not installed; hotkey listener disabled")
            return

        while not stop_event.is_set():
            self._discover_devices(evdev)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=self._rescan_s)
            except asyncio.TimeoutError:
                pass

        for task in list(self._active_tasks.values()):
            task.cancel()
        if self._active_tasks:
            await asyncio.gather(*self._active_tasks.values(), return_exceptions=True)

    def _discover_devices(self, evdev: Any) -> None:
        for path in list(self._active_tasks):
            if self._active_tasks[path].done():
                self._active_tasks.pop(path, None)

        for path in evdev.list_devices():
            if path in self._active_tasks:
                continue
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue

            caps = dev.capabilities()
            ev_keys = set(caps.get(evdev.ecodes.EV_KEY, []))
            if not (ev_keys & set(self._key_by_code)):
                dev.close()
                continue

            info = dev.info
            if not self._all_keyboards and not matches_al68(
                dev.name, info.vendor, info.product, self._name_patterns
            ):
                dev.close()
                continue

            LOGGER.info(
                "Listening for hotkeys on %s (%s, %04x:%04x)",
                path,
                dev.name,
                info.vendor,
                info.product,
            )
            self._active_tasks[path] = asyncio.create_task(self._read_device(dev, evdev))

    async def _read_device(self, dev: Any, evdev: Any) -> None:
        path = dev.path
        try:
            async for event in dev.async_read_loop():
                if event.type != evdev.ecodes.EV_KEY:
                    continue
                # Fire on key press (1) and key repeat (2); ignore release (0)
                if event.value not in (1, 2):
                    continue
                key_name = self._key_by_code.get(event.code)
                if not key_name:
                    continue
                now = time.monotonic()
                if now - self._last_fired.get(key_name, 0.0) < self._min_repeat_s:
                    continue
                self._last_fired[key_name] = now
                asyncio.create_task(self._safe_dispatch(key_name))
        except asyncio.CancelledError:
            raise
        except OSError as exc:
            LOGGER.info("Input device disconnected (%s): %s", path, exc)
        finally:
            try:
                dev.close()
            except OSError:
                pass
            self._active_tasks.pop(path, None)

    async def _safe_dispatch(self, key_name: str) -> None:
        try:
            await self._on_key(key_name)
        except Exception:
            LOGGER.exception("Failed handling hotkey %s", key_name)
