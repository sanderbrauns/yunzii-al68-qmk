#!/usr/bin/env python3
"""Real-time PipeWire Audio Spectrum Visualizer for YUNZII AL68 (VialRGB Direct).

Captures desktop audio directly from the default PipeWire output monitor using
`pw-record` and streams 68-LED HSV frames to the AL68 over USB Raw HID using
VialRGB Direct (`0x07 0x42`). Automatically saves and restores your previous
RGB effect on Ctrl+C.

Requirements (all standard on Ubuntu Desktop):
  - python3 + numpy
  - pw-record (pipewire-audio-client-libraries / pipewire-bin)
  - AL68 connected via USB-C (any switch position)
"""

from __future__ import annotations

import argparse
import math
import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

AL68_VID = 0x4D4B
AL68_PID = 0x304E
RAW_EPSIZE = 32

# VIA / VialRGB command IDs (quantum/via.h & quantum/vialrgb.h)
ID_LIGHTING_SET_VALUE = 0x07
ID_LIGHTING_GET_VALUE = 0x08

VIALRGB_GET_INFO = 0x40
VIALRGB_GET_MODE = 0x41
VIALRGB_GET_NUMBER_LEDS = 0x43
VIALRGB_GET_LED_INFO = 0x44

VIALRGB_SET_MODE = 0x41
VIALRGB_DIRECT_FASTSET = 0x42

VIALRGB_EFFECT_DIRECT = 1

# Physical indicator bar LED indices on AL68
IND_LEDS = {3, 4}


def _pad(payload: bytes | bytearray) -> bytes:
    if len(payload) >= RAW_EPSIZE:
        return bytes(payload[:RAW_EPSIZE])
    return bytes(payload) + b"\x00" * (RAW_EPSIZE - len(payload))


def find_al68_hidraws() -> list[str]:
    """Return /dev/hidraw* nodes matching the AL68 USB VID:PID."""
    sys_hidraw = Path("/sys/class/hidraw")
    if not sys_hidraw.exists():
        return []
    target_suffix = f":{AL68_VID:08X}:{AL68_PID:08X}"
    found: list[str] = []
    for entry in sorted(sys_hidraw.iterdir()):
        uevent = entry / "device" / "uevent"
        try:
            text = uevent.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith("HID_ID=") and line.upper().endswith(target_suffix):
                dev = f"/dev/{entry.name}"
                if os.path.exists(dev):
                    found.append(dev)
                break
    return found


class VialRGBClient:
    """Minimal pure-Python /dev/hidraw client for VialRGB Direct."""

    def __init__(self, dev_path: str) -> None:
        self.dev_path = dev_path
        self.fd = os.open(dev_path, os.O_RDWR | os.O_NONBLOCK)

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def drain(self) -> None:
        while True:
            ready, _, _ = select.select([self.fd], [], [], 0.0)
            if not ready:
                break
            try:
                os.read(self.fd, 64)
            except BlockingIOError:
                break

    def exchange(self, payload: bytes, timeout_s: float = 0.2) -> bytes | None:
        pkt = _pad(payload)
        self.drain()
        os.write(self.fd, b"\x00" + pkt)
        deadline = time.monotonic() + timeout_s
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                return None
            ready, _, _ = select.select([self.fd], [], [], rem)
            if not ready:
                return None
            try:
                reply = os.read(self.fd, 64)
            except BlockingIOError:
                continue
            if len(reply) >= 2 and reply[0] == pkt[0] and reply[1] == pkt[1]:
                return reply[:RAW_EPSIZE]

    def send_nowait(self, payload: bytes) -> None:
        os.write(self.fd, b"\x00" + _pad(payload))

    def get_info(self) -> tuple[int, int] | None:
        reply = self.exchange(bytes([ID_LIGHTING_GET_VALUE, VIALRGB_GET_INFO]), timeout_s=0.12)
        if not reply:
            return None
        proto = reply[2] | (reply[3] << 8)
        max_bright = reply[4]
        return (proto, max_bright) if proto == 1 else None

    def get_mode(self) -> tuple[int, int, int, int, int]:
        reply = self.exchange(bytes([ID_LIGHTING_GET_VALUE, VIALRGB_GET_MODE]))
        if not reply:
            raise RuntimeError("Failed to read current VialRGB mode")
        mode_id = reply[2] | (reply[3] << 8)
        return (mode_id, reply[4], reply[5], reply[6], reply[7])

    def set_mode(self, mode_id: int, speed: int, h: int, s: int, v: int) -> None:
        self.exchange(
            bytes([
                ID_LIGHTING_SET_VALUE,
                VIALRGB_SET_MODE,
                mode_id & 0xFF,
                (mode_id >> 8) & 0xFF,
                speed & 0xFF,
                h & 0xFF,
                s & 0xFF,
                v & 0xFF,
            ])
        )

    def get_led_positions(self) -> list[tuple[int, int]]:
        reply = self.exchange(bytes([ID_LIGHTING_GET_VALUE, VIALRGB_GET_NUMBER_LEDS]))
        if not reply:
            raise RuntimeError("Failed to read LED count")
        count = reply[2] | (reply[3] << 8)
        positions: list[tuple[int, int]] = []
        for idx in range(count):
            r = self.exchange(
                bytes([
                    ID_LIGHTING_GET_VALUE,
                    VIALRGB_GET_LED_INFO,
                    idx & 0xFF,
                    (idx >> 8) & 0xFF,
                ])
            )
            if not r:
                raise RuntimeError(f"Failed to read LED info for index {idx}")
            positions.append((r[2], r[3]))
        return positions

    def send_frame(self, hsv_frame: np.ndarray) -> None:
        """Stream an (N, 3) uint8 HSV array in 9-LED fastset chunks."""
        n = hsv_frame.shape[0]
        raw = hsv_frame.tobytes()
        for start in range(0, n, 9):
            chunk_leds = min(9, n - start)
            payload = bytearray(5 + chunk_leds * 3)
            payload[0] = ID_LIGHTING_SET_VALUE
            payload[1] = VIALRGB_DIRECT_FASTSET
            payload[2] = start & 0xFF
            payload[3] = (start >> 8) & 0xFF
            payload[4] = chunk_leds
            payload[5:] = raw[start * 3 : (start + chunk_leds) * 3]
            self.send_nowait(payload)
        self.drain()


def discover_vialrgb() -> tuple[VialRGBClient, int]:
    for path in find_al68_hidraws():
        try:
            client = VialRGBClient(path)
        except OSError:
            continue
        info = client.get_info()
        if info is not None:
            return client, info[1]
        client.close()
    raise RuntimeError(
        "Could not find YUNZII AL68 VialRGB interface. "
        "Make sure the keyboard is plugged in via USB-C."
    )


def build_freq_bands(
    num_bands: int, sample_rate: int, fft_size: int, f_min: float = 40.0, f_max: float = 12000.0
) -> list[tuple[int, int]]:
    """Logarithmically spaced FFT bin slices from f_min to f_max."""
    edges = np.geomspace(f_min, f_max, num_bands + 1)
    freqs = np.fft.rfftfreq(fft_size, d=1.0 / sample_rate)
    bands: list[tuple[int, int]] = []
    for i in range(num_bands):
        lo = int(np.searchsorted(freqs, edges[i], side="left"))
        hi = int(np.searchsorted(freqs, edges[i + 1], side="right"))
        lo = max(1, min(lo, len(freqs) - 1))
        hi = max(lo + 1, min(hi, len(freqs)))
        bands.append((lo, hi))
    return bands


def theme_hue(theme: str, x_norm: float, y_from_bottom: float, phase: float) -> tuple[int, int]:
    """Return QMK (hue 0..255, sat 0..255) for a given normalized position."""
    if theme == "vu":
        # Classic green (85) -> yellow (42) -> red (0) from bottom to top
        h = int(85 * (1.0 - y_from_bottom))
        return h & 0xFF, 255
    if theme == "fire":
        # Deep red (0) at bottom -> orange (18) -> yellow-white (36) at peak
        h = int(38 * y_from_bottom)
        s = int(255 - 80 * max(0.0, y_from_bottom - 0.7) / 0.3)
        return h & 0xFF, max(120, min(255, s))
    if theme == "ocean":
        # Deep blue (170) -> cyan (128) -> seafoam (108)
        h = int(172 - 64 * y_from_bottom)
        return h & 0xFF, 240
    if theme == "cyber":
        # Magenta (215) on bass -> electric cyan (130) on treble
        h = int(220 - 90 * x_norm)
        return h & 0xFF, 255
    # Default: "rainbow" — slowly drifting rainbow across X
    h = int((x_norm * 200.0 + phase * 24.0) % 256.0)
    return h, 255


def main() -> int:
    parser = argparse.ArgumentParser(description="YUNZII AL68 PipeWire Audio Spectrum Visualizer")
    parser.add_argument(
        "--theme",
        choices=["rainbow", "vu", "fire", "ocean", "cyber"],
        default="rainbow",
        help="Color palette (default: rainbow)",
    )
    parser.add_argument(
        "--mode",
        choices=["bars", "pulse", "wave"],
        default="bars",
        help="Visual mode: bars (bottom-up EQ), pulse (bass radial), wave (horizontal glow)",
    )
    parser.add_argument("--fps", type=float, default=35.0, help="Target frame rate (default: 35)")
    parser.add_argument("--brightness", type=int, default=220, help="Max LED brightness 1..255 (default: 220)")
    parser.add_argument("--ambient", type=int, default=10, help="Idle dim backlight floor 0..80 (default: 10)")
    parser.add_argument("--sensitivity", type=float, default=1.0, help="Gain multiplier (default: 1.0)")
    parser.add_argument(
        "--mic",
        action="store_true",
        help="Capture from a microphone input instead of desktop speaker output",
    )
    parser.add_argument(
        "--target",
        type=str,
        default=None,
        help="PipeWire target node ID or name (use --list-devices to see IDs)",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List available PipeWire audio sinks and microphones and exit",
    )
    args = parser.parse_args()

    if args.list_devices:
        out = subprocess.check_output(["wpctl", "status"], text=True)
        in_audio = False
        for line in out.splitlines():
            if line.startswith("Audio"):
                in_audio = True
            elif in_audio and line and not line[0].isspace():
                break
            if in_audio:
                print(line)
        return 0

    client, max_bright = discover_vialrgb()
    brightness = max(1, min(args.brightness, max_bright))
    ambient = max(0, min(args.ambient, brightness // 2))

    saved_mode = client.get_mode()
    positions = client.get_led_positions()
    n_leds = len(positions)

    xs = np.array([p[0] for p in positions], dtype=np.float32)
    ys = np.array([p[1] for p in positions], dtype=np.float32)
    x_norm = xs / max(1.0, float(xs.max()))
    # AL68 y=0 is top row, y=64 is bottom row -> invert so 0.0=bottom, 1.0=top
    y_bot = 1.0 - (ys / max(1.0, float(ys.max())))

    num_bands = 15
    band_idx = np.clip((x_norm * num_bands).astype(np.int32), 0, num_bands - 1)

    sample_rate = 48000
    chunk_samples = max(512, int(sample_rate / args.fps))
    fft_size = 2048
    bands = build_freq_bands(num_bands, sample_rate, fft_size)
    window = np.hanning(fft_size).astype(np.float32)

    pw_cmd = ["pw-record"]
    if not args.mic:
        pw_cmd += ["-P", "{ stream.capture.sink=true }"]
    if args.target:
        pw_cmd += ["--target", args.target]
    pw_cmd += [
        "--rate",
        str(sample_rate),
        "--channels",
        "1",
        "--format",
        "s16",
        "--raw",
        "-",
    ]

    source_desc = f"mic (target={args.target or 'default'})" if args.mic else f"desktop audio (target={args.target or 'default'})"
    print(
        f"AL68 connected on {client.dev_path} ({n_leds} LEDs, max_bright={max_bright})\n"
        f"Source: {source_desc} | Mode: {args.mode} | Theme: {args.theme} | {args.fps:.0f} FPS | Press Ctrl+C to stop & restore RGB."
    )

    running = True

    def _stop(_sig: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    # Switch to VialRGB Direct mode (non-persistent; EEPROM untouched)
    client.set_mode(VIALRGB_EFFECT_DIRECT, saved_mode[1], saved_mode[2], saved_mode[3], brightness)

    proc = subprocess.Popen(pw_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
    assert proc.stdout is not None

    ring = np.zeros(fft_size, dtype=np.float32)
    smooth_bands = np.zeros(num_bands, dtype=np.float32)
    agc_peak = 0.08
    bass_smooth = 0.0
    frame = np.zeros((n_leds, 3), dtype=np.uint8)
    bytes_per_chunk = chunk_samples * 2
    t0 = time.monotonic()

    try:
        while running:
            raw = proc.stdout.read(bytes_per_chunk)
            if not raw:
                break
            samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            n_new = len(samples)
            if n_new >= fft_size:
                ring[:] = samples[-fft_size:]
            else:
                ring[:-n_new] = ring[n_new:]
                ring[-n_new:] = samples

            spec = np.abs(np.fft.rfft(ring * window)) / (fft_size * 0.25)

            # Per-band RMS with gentle treble tilt so highs are as lively as bass
            energies = np.empty(num_bands, dtype=np.float32)
            for i, (lo, hi) in enumerate(bands):
                tilt = 1.0 + 1.6 * (i / max(1, num_bands - 1))
                energies[i] = float(np.sqrt(np.mean(spec[lo:hi] ** 2))) * tilt * args.sensitivity

            # Log compression + adaptive gain control
            compressed = np.log1p(energies * 18.0) / math.log1p(18.0)
            frame_max = float(compressed.max())
            if frame_max > agc_peak:
                agc_peak = agc_peak * 0.75 + frame_max * 0.25
            else:
                agc_peak = max(0.06, agc_peak * 0.992)

            norm = np.clip(compressed / max(agc_peak, 0.06), 0.0, 1.0)
            # Noise gate for silence
            if float(np.max(np.abs(samples))) < 0.0015:
                norm[:] = 0.0

            # Fast attack, smooth decay
            smooth_bands = np.where(norm > smooth_bands, smooth_bands * 0.35 + norm * 0.65, smooth_bands * 0.78 + norm * 0.22)
            bass = float(np.mean(smooth_bands[:3]))
            bass_smooth = bass * 0.6 + bass_smooth * 0.4

            phase = time.monotonic() - t0

            for idx in range(n_leds):
                xn = float(x_norm[idx])
                yb = float(y_bot[idx])
                b = int(band_idx[idx])

                if idx in IND_LEDS:
                    # Indicator bar pulses with bass
                    h, s = theme_hue(args.theme, 0.0, bass_smooth, phase)
                    v = int(ambient + (brightness - ambient) * bass_smooth)
                elif args.mode == "bars":
                    level = float(smooth_bands[b])
                    # Smooth sub-row edge so the 5 rows interpolate fluidly
                    row_span = 0.22
                    fill = (level - yb + row_span * 0.5) / row_span
                    intensity = max(0.0, min(1.0, fill))
                    h, s = theme_hue(args.theme, xn, yb, phase)
                    v = int(ambient + (brightness - ambient) * (intensity ** 1.15))
                elif args.mode == "pulse":
                    # Radial bass wave from center of keyboard
                    dx = (xn - 0.5) * 2.0
                    dy = (yb - 0.5) * 2.0
                    dist = math.hypot(dx, dy) / 1.42
                    level = float(smooth_bands[min(num_bands - 1, int(dist * num_bands))])
                    intensity = max(0.0, min(1.0, bass_smooth * 1.15 - dist * 0.65 + level * 0.35))
                    h, s = theme_hue(args.theme, dist, intensity, phase)
                    v = int(ambient + (brightness - ambient) * intensity)
                else:  # "wave"
                    level = float(smooth_bands[b])
                    h, s = theme_hue(args.theme, xn, level, phase)
                    v = int(ambient + (brightness - ambient) * level)

                frame[idx, 0] = h
                frame[idx, 1] = s
                frame[idx, 2] = max(0, min(brightness, v))

            try:
                client.send_frame(frame)
            except OSError:
                time.sleep(0.02)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            proc.kill()
        try:
            client.set_mode(*saved_mode)
            print("\nRestored previous RGB effect.")
        except OSError:
            pass
        client.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
