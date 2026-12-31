"""Pure-stdlib Linux /dev/hidraw client for YUNZII AL68 (open-on-demand, Vial-safe)."""

from __future__ import annotations

import logging
import os
import select
from pathlib import Path

from .protocol import (
    HA_HID_PREFIX,
    RAW_EPSIZE,
    KeyboardStatus,
    decode_ping,
    decode_status,
    encode_clear_leds,
    encode_get_status,
    encode_notify,
    encode_ping,
    encode_set_backlight,
    encode_set_leds,
)

LOGGER = logging.getLogger(__name__)

AL68_VID = 0x4D4B
AL68_PID = 0x304E


class AL68HidError(RuntimeError):
    """Raised when the AL68 Raw HID device is unavailable or fails to respond."""


def _find_candidate_hidraws(vid: int = AL68_VID, pid: int = AL68_PID) -> list[str]:
    """Return /dev/hidraw* paths matching the given USB VID:PID."""
    candidates: list[str] = []
    sys_hidraw = Path("/sys/class/hidraw")
    if not sys_hidraw.exists():
        return candidates

    target_suffix = f":{vid:08X}:{pid:08X}"
    for entry in sorted(sys_hidraw.iterdir()):
        uevent = entry / "device" / "uevent"
        if not uevent.exists():
            continue
        try:
            text = uevent.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith("HID_ID=") and line.upper().endswith(target_suffix):
                dev_path = f"/dev/{entry.name}"
                if os.path.exists(dev_path):
                    candidates.append(dev_path)
                break
    return candidates


def _hidraw_exchange(dev_path: str, packet: bytes, timeout_s: float = 0.25) -> bytes:
    """Open hidraw node, send 32-byte report (with 0x00 report ID prefix), read reply, close."""
    if len(packet) != RAW_EPSIZE:
        raise ValueError(f"Expected {RAW_EPSIZE}-byte packet, got {len(packet)}")

    fd = os.open(dev_path, os.O_RDWR | os.O_NONBLOCK)
    try:
        # Drain any stale buffered replies before transmitting
        while True:
            ready, _, _ = select.select([fd], [], [], 0.0)
            if not ready:
                break
            try:
                os.read(fd, 64)
            except BlockingIOError:
                break

        # Linux hidraw expects leading report ID byte (0x00 for unnumbered QMK raw HID)
        os.write(fd, b"\x00" + packet)

        # Wait for matching 0xD0 reply
        deadline = timeout_s
        for _ in range(4):
            ready, _, _ = select.select([fd], [], [], deadline)
            if not ready:
                break
            reply = os.read(fd, 64)
            if reply and reply[0] == HA_HID_PREFIX:
                return reply[:RAW_EPSIZE]
        raise AL68HidError(f"Timeout waiting for AL68 Raw HID reply on {dev_path}")
    finally:
        os.close(fd)


class AL68HidClient:
    """On-demand Raw HID client that auto-discovers the AL68's 0xFF60 Raw HID interface."""

    def __init__(self, vid: int = AL68_VID, pid: int = AL68_PID, timeout_s: float = 0.25) -> None:
        self._vid = vid
        self._pid = pid
        self._timeout_s = timeout_s
        self._cached_path: str | None = None

    @property
    def device_path(self) -> str | None:
        return self._cached_path

    def discover(self) -> str | None:
        """Probe matching hidraw nodes with HA_CMD_PING to find the Raw HID interface."""
        ping = encode_ping()
        for path in _find_candidate_hidraws(self._vid, self._pid):
            try:
                reply = _hidraw_exchange(path, ping, timeout_s=0.12)
                if decode_ping(reply):
                    if path != self._cached_path:
                        LOGGER.info("Detected AL68 Raw HID interface at %s", path)
                    self._cached_path = path
                    return path
            except OSError as exc:
                LOGGER.debug("Skipping %s during probe: %s", path, exc)
            except AL68HidError:
                continue
        self._cached_path = None
        return None

    def _exchange(self, packet: bytes) -> bytes:
        path = self._cached_path
        if path and os.path.exists(path):
            try:
                return _hidraw_exchange(path, packet, timeout_s=self._timeout_s)
            except (OSError, AL68HidError):
                self._cached_path = None

        path = self.discover()
        if not path:
            raise AL68HidError("YUNZII AL68 Raw HID device not found (is USB-C connected?)")
        return _hidraw_exchange(path, packet, timeout_s=self._timeout_s)

    def get_status(self) -> KeyboardStatus:
        return decode_status(self._exchange(encode_get_status()))

    def set_backlight(
        self,
        *,
        enable: bool | None = None,
        brightness: int | None = None,
        hs_color: tuple[float, float] | list[float] | None = None,
        effect: str | int | None = None,
        speed: int | None = None,
        save: bool = False,
    ) -> KeyboardStatus:
        pkt = encode_set_backlight(
            enable=enable,
            brightness=brightness,
            hs_color=hs_color,
            effect=effect,
            speed=speed,
            save=save,
        )
        return decode_status(self._exchange(pkt))

    def notify(
        self,
        *,
        mode: str | int = "bar_blink",
        color: tuple[int, int, int] | list[int] = (0, 255, 128),
        duration_s: float = 5.0,
        blink_ms: int = 250,
    ) -> None:
        self._exchange(encode_notify(mode=mode, color=color, duration_s=duration_s, blink_ms=blink_ms))

    def set_leds(
        self,
        *,
        leds: int | str | list[int | str] | tuple[int | str, ...] = "all",
        animation: str | int = "solid",
        color: tuple[int, int, int] | list[int] = (0, 255, 128),
        speed_ms: int = 500,
        duration_s: float = 0.0,
        clear_others: bool = False,
    ) -> int:
        packets = encode_set_leds(
            leds=leds,
            animation=animation,
            color=color,
            speed_ms=speed_ms,
            duration_s=duration_s,
            clear_others=clear_others,
        )
        active = 0
        for pkt in packets:
            reply = self._exchange(pkt)
            if len(reply) >= 4:
                active = reply[3]
        return active

    def clear_leds(
        self,
        leds: int | str | list[int | str] | tuple[int | str, ...] | None = None,
    ) -> int:
        packets = encode_clear_leds(leds)
        active = 0
        for pkt in packets:
            reply = self._exchange(pkt)
            if len(reply) >= 4:
                active = reply[3]
        return active
