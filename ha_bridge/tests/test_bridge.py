"""Unit tests for YUNZII AL68 Home Assistant bridge protocol and app dispatch."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from typing import Any

from al68_ha_bridge.clock import (
    build_scroll_canvas,
    format_time_str,
    render_pair_digits,
    render_static_frame,
    sample_canvas_frame,
)
from al68_ha_bridge.evdev_listener import matches_al68
from al68_ha_bridge.main import AL68BridgeApp
from al68_ha_bridge.protocol import (
    HA_BL_SAVE_EE,
    HA_BL_SET_ENABLE,
    HA_BL_SET_HS,
    HA_BL_SET_MODE,
    HA_BL_SET_SPEED,
    HA_BL_SET_VAL,
    HA_CMD_CLEAR_LEDS,
    HA_CMD_GET_STATUS,
    HA_CMD_NOTIFY,
    HA_CMD_PING,
    HA_CMD_SET_BACKLIGHT,
    HA_CMD_SET_LEDS,
    HA_HID_PREFIX,
    HA_LEDS_ALL,
    HA_LEDS_CLEAR_OTHERS,
    RAW_EPSIZE,
    RGB_EFFECTS,
    KeyboardStatus,
    decode_ping,
    decode_status,
    effect_name_to_id,
    encode_clear_leds,
    encode_get_status,
    encode_notify,
    encode_ping,
    encode_set_backlight,
    encode_set_leds,
    ha_hs_to_qmk,
    resolve_leds,
)


def test_ping_codec() -> None:
    pkt = encode_ping()
    assert len(pkt) == RAW_EPSIZE
    assert pkt[:2] == bytes([HA_HID_PREFIX, HA_CMD_PING])
    assert decode_ping(bytes([HA_HID_PREFIX, HA_CMD_PING, 1]) + b"AL68" + bytes(25))
    assert not decode_ping(bytes([0xFF, HA_CMD_PING, 1]) + b"AL68" + bytes(25))


def test_status_decode_and_properties() -> None:
    req = encode_get_status()
    assert len(req) == RAW_EPSIZE and req[:2] == bytes([HA_HID_PREFIX, HA_CMD_GET_STATUS])

    raw = bytearray(RAW_EPSIZE)
    raw[0] = HA_HID_PREFIX
    raw[1] = HA_CMD_GET_STATUS
    raw[2] = 1      # proto version
    raw[3] = 87     # battery 87%
    raw[4] = 1      # usb plugged
    raw[5] = 1      # kb_mode = BLE
    raw[6] = 2      # BT channel 2
    raw[7] = 1      # wireless connected
    raw[8] = 1      # active layer 1
    raw[9] = 0      # default layer 0
    raw[10] = 0x03  # caps_lock + caps_word
    raw[11] = 1     # rgb enabled
    raw[12] = 5     # Breathing
    raw[13] = 128   # hue ~180 deg
    raw[14] = 255   # sat 100%
    raw[15] = 200   # val 200
    raw[16] = 128   # speed 128
    raw[17] = 2     # bar_blink

    st = decode_status(bytes(raw))
    assert st.battery_pct == 87
    assert st.usb_plugged is True
    assert st.mode_name == "BT 2"
    assert st.layer_name == "Fn (Win/Linux)"
    assert st.caps_lock is True and st.caps_word is True
    assert st.rgb_enabled is True
    assert st.effect_name == "Breathing"
    assert st.hs_color_ha == [180.7, 100.0]
    assert st.notify_mode_name == "bar_blink"


def test_backlight_encode_and_hs_conversion() -> None:
    assert ha_hs_to_qmk(0, 100) == (0, 255)
    assert ha_hs_to_qmk(180, 50) == (128, 128)
    assert effect_name_to_id("Breathing") == 5
    assert effect_name_to_id("solid color") == 1
    assert effect_name_to_id("All Off") is None

    pkt = encode_set_backlight(
        enable=True,
        brightness=180,
        hs_color=[120, 100],
        effect="Cycle Left/Right",
        speed=140,
        save=True,
    )
    assert len(pkt) == RAW_EPSIZE
    assert pkt[0] == HA_HID_PREFIX and pkt[1] == HA_CMD_SET_BACKLIGHT
    expected_flags = (
        HA_BL_SET_ENABLE | HA_BL_SET_VAL | HA_BL_SET_HS | HA_BL_SET_MODE | HA_BL_SET_SPEED | HA_BL_SAVE_EE
    )
    assert pkt[2] == expected_flags
    assert pkt[3] == 1
    assert pkt[4] == 180
    assert pkt[5] == 85
    assert pkt[6] == 255
    assert pkt[7] == effect_name_to_id("Cycle Left/Right")
    assert pkt[8] == 140


def test_notify_encode() -> None:
    pkt = encode_notify(mode="bar_blink", color=[255, 64, 0], duration_s=5.0, blink_ms=250)
    assert len(pkt) == RAW_EPSIZE
    assert list(pkt[:8]) == [HA_HID_PREFIX, HA_CMD_NOTIFY, 2, 255, 64, 0, 50, 25]

    clear_pkt = encode_notify(mode="clear", duration_s=0)
    assert clear_pkt[2] == 0 and clear_pkt[6] == 0


def test_per_led_resolve_and_encode() -> None:
    assert resolve_leds("esc, bar, 0") == (False, [54, 3, 4, 64])
    assert resolve_leds(["wasd", 9]) == (False, [51, 26, 27, 28, 9])
    assert resolve_leds("55..58") == (False, [55, 56, 57, 58])
    assert resolve_leds("all") == (True, [])

    # Single-packet all-LEDs breathe
    all_pkts = encode_set_leds(
        leds="all", animation="breathe", color=[0, 128, 255], speed_ms=1200, duration_s=10.5
    )
    assert len(all_pkts) == 1
    p = all_pkts[0]
    assert len(p) == RAW_EPSIZE
    assert p[0] == HA_HID_PREFIX and p[1] == HA_CMD_SET_LEDS
    assert p[2] == 3  # breathe
    assert list(p[3:6]) == [0, 128, 255]
    assert (p[6] | (p[7] << 8)) == 1200
    assert (p[8] | (p[9] << 8)) == 105
    assert p[10] == HA_LEDS_ALL and p[11] == 0

    # Multi-packet chunking (>20 LEDs) with clear_others only on first chunk
    many_pkts = encode_set_leds(
        leds="keys", animation="fade_out", color=[255, 0, 0], speed_ms=800, clear_others=True
    )
    assert len(many_pkts) == 4  # 66 keys -> 20 + 20 + 20 + 6
    assert many_pkts[0][10] == HA_LEDS_CLEAR_OTHERS and many_pkts[0][11] == 20
    assert many_pkts[1][10] == 0 and many_pkts[1][11] == 20
    assert many_pkts[3][10] == 0 and many_pkts[3][11] == 6

    # Clear all vs clear specific
    clr_all = encode_clear_leds()
    assert len(clr_all) == 1 and list(clr_all[0][:3]) == [HA_HID_PREFIX, HA_CMD_CLEAR_LEDS, 0]
    clr_two = encode_clear_leds(["esc", "enter"])
    assert len(clr_two) == 1 and list(clr_two[0][:5]) == [HA_HID_PREFIX, HA_CMD_CLEAR_LEDS, 2, 54, 37]


def test_seven_segment_clock_renderer() -> None:
    assert format_time_str("20:18") == "20:18"
    assert format_time_str("20:18", format_12h=True) == "08:18"
    assert format_time_str("00:05", format_12h=True) == "12:05"

    # "88" lights 13 pixels per 3x5 digit -> 26 LEDs total across left & right zones
    leds_88 = render_pair_digits("88")
    assert len(leds_88) == 26
    assert len(set(leds_88)) == 26
    assert all(0 <= i < 68 for i in leds_88)

    # Scroll canvas & sampling
    canvas, width = build_scroll_canvas("20:18")
    assert len(canvas) == 5 and width > 20
    h, c, m = sample_canvas_frame(canvas, 15)
    assert len(h) > 0 and len(c) == 2 and len(m) > 0

    # Static 4-digit frame
    sh, sc, sm = render_static_frame("20:18")
    assert len(sh) > 0 and len(sc) == 2 and len(sm) > 0
    assert set(sh).isdisjoint(sm)


def test_rgb_effects_match_vial_firmware_config() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    vial_dir = repo_root / "keyboards" / "yunzii" / "al68" / "keymaps" / "vial"
    vial_cfg = (vial_dir / "config.h").read_text()
    macros = re.findall(r"^\s*#define\s+ENABLE_RGB_MATRIX_(\w+)", vial_cfg, re.M)
    user_inc = (vial_dir / "rgb_matrix_user.inc").read_text()
    custom_effects = re.findall(r"^\s*RGB_MATRIX_EFFECT\s*\(\s*(\w+)\s*\)", user_inc, re.M)
    # RGB_EFFECTS = ["All Off", "Solid Color", ...enabled macros, "VialRGB Direct", ...custom effects]
    expected = ["ALL_OFF", "SOLID_COLOR", *macros, "VIALRGB_DIRECT", *custom_effects]
    assert len(RGB_EFFECTS) == len(expected)
    for effect_name, expected_name in zip(RGB_EFFECTS, expected):
        norm = re.sub(r"[^A-Z0-9]+", "_", effect_name.upper()).strip("_")
        assert norm == expected_name


def test_evdev_device_matching() -> None:
    assert matches_al68("Any Name", 0x4D4B, 0x304E, ["yunzii"])
    assert matches_al68("YUNZII AL68 BT-1", 0x05AC, 0x024F, ["yunzii", "al68"])
    assert matches_al68("2.4G Wireless Receiver", 0x1234, 0x5678, ["yunzii", "2.4g"])
    assert not matches_al68("Logitech MX Master 3", 0x046D, 0xB023, ["yunzii", "al68", "2.4g"])


def test_app_hotkey_and_backlight_dispatch() -> None:
    cfg: dict[str, Any] = {
        "home_assistant": {"url": "http://ha.local:8123", "token": "test-token"},
        "key_actions": {
            "F13": {"service": "media_player.volume_down", "entity_id": "media_player.denon"},
            "F16": {"service": "light.toggle", "entity_id": "light.office"},
        },
    }
    app = AL68BridgeApp(cfg)

    calls: list[tuple[str, Any]] = []

    class FakeHA:
        ws_connected = True

        async def send_ws_command(self, msg_type: str, **payload: Any) -> bool:
            calls.append(("ws", (msg_type, payload)))
            return True

        async def fire_event(self, ev: str, data: dict[str, Any] | None = None) -> None:
            calls.append(("event", (ev, data)))

        async def call_service(self, domain: str, service: str, data: dict[str, Any] | None = None) -> None:
            calls.append(("service", (domain, service, data)))

    fake_status = KeyboardStatus(1, 92, True, 0, 1, False, 0, 0, False, False, True, 1, 85, 255, 200, 128, 0)

    class FakeHid:
        def set_backlight(self, **kwargs: Any) -> KeyboardStatus:
            calls.append(("hid_backlight", kwargs))
            return fake_status

        def notify(self, **kwargs: Any) -> None:
            calls.append(("hid_notify", kwargs))

        def set_leds(self, **kwargs: Any) -> int:
            calls.append(("hid_set_leds", kwargs))
            return 2

        def clear_leds(self, leds: Any = None) -> int:
            calls.append(("hid_clear_leds", leds))
            return 0

    app._ha = FakeHA()  # type: ignore[assignment]
    app._hid = FakeHid()  # type: ignore[assignment]

    async def scenario() -> None:
        await app.handle_hotkey("F13")
        await app.handle_set_backlight({"state": "on", "brightness": 200, "hs_color": [120, 100]})
        await app.handle_notify({"mode": "bar_blink", "color": [255, 0, 0], "duration": 3})
        await app.handle_set_leds(
            {"leds": ["esc", "bar"], "animation": "blink", "color": [255, 0, 0], "speed_ms": 200, "duration": 5}
        )
        await app.handle_clear_leds({"leds": ["esc"]})

    asyncio.run(scenario())

    assert ("ws", ("yunzii_al68/keypress", {"key": "F13", "action": "press"})) in calls
    assert ("service", ("media_player", "volume_down", {"entity_id": "media_player.denon"})) in calls
    assert any(kind == "hid_backlight" and payload["brightness"] == 200 for kind, payload in calls)
    assert any(kind == "hid_notify" and payload["mode"] == "bar_blink" for kind, payload in calls)
    assert any(
        kind == "hid_set_leds" and payload["leds"] == ["esc", "bar"] and payload["animation"] == "blink"
        for kind, payload in calls
    )
    assert ("hid_clear_leds", ["esc"]) in calls
    assert any(
        kind == "ws"
        and payload[0] == "yunzii_al68/telemetry"
        and payload[1]["data"]["battery_pct"] == 92
        and payload[1]["data"]["rgb_on"] is True
        for kind, payload in calls
    )
