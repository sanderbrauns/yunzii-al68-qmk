"""Pure-Python codec for the YUNZII AL68 Home Assistant Raw HID protocol (0xD0)."""

from __future__ import annotations

from dataclasses import dataclass

RAW_EPSIZE = 32
HA_HID_PREFIX = 0xD0
HA_HID_PROTO_VERSION = 0x01

HA_CMD_GET_STATUS = 0x01
HA_CMD_SET_BACKLIGHT = 0x02
HA_CMD_NOTIFY = 0x03
HA_CMD_PING = 0x04

HA_BL_SET_ENABLE = 1 << 0
HA_BL_SET_VAL = 1 << 1
HA_BL_SET_HS = 1 << 2
HA_BL_SET_MODE = 1 << 3
HA_BL_SET_SPEED = 1 << 4
HA_BL_SAVE_EE = 1 << 5

NOTIFY_MODES: dict[str, int] = {
    "clear": 0,
    "none": 0,
    "bar_solid": 1,
    "bar_blink": 2,
    "all_blink": 3,
    "all_flash": 3,
    "num_row": 4,
}
NOTIFY_MODE_NAMES: dict[int, str] = {
    0: "none",
    1: "bar_solid",
    2: "bar_blink",
    3: "all_blink",
    4: "num_row",
}

LAYER_NAMES: dict[int, str] = {
    0: "Base (Win/Linux)",
    1: "Fn (Win/Linux)",
    2: "Base (macOS)",
    3: "Fn (macOS)",
}

# Exact 1:1 order with keyboards/yunzii/al68/keymaps/vial/config.h + QMK rgb_matrix_effects.inc
RGB_EFFECTS: list[str] = [
    "All Off",
    "Solid Color",
    "Alphas Mods",
    "Gradient Up/Down",
    "Gradient Left/Right",
    "Breathing",
    "Band Sat",
    "Band Val",
    "Band Pinwheel Sat",
    "Band Pinwheel Val",
    "Band Spiral Sat",
    "Band Spiral Val",
    "Cycle All",
    "Cycle Left/Right",
    "Cycle Up/Down",
    "Rainbow Moving Chevron",
    "Cycle Out/In",
    "Cycle Out/In Dual",
    "Cycle Pinwheel",
    "Cycle Spiral",
    "Dual Beacon",
    "Rainbow Beacon",
    "Rainbow Pinwheels",
    "Flower Blooming",
    "Raindrops",
    "Jellybean Raindrops",
    "Hue Breathing",
    "Hue Pendulum",
    "Hue Wave",
    "Pixel Rain",
    "Pixel Flow",
    "Pixel Fractal",
    "Typing Heatmap",
    "Digital Rain",
    "Solid Reactive Simple",
    "Solid Reactive",
    "Solid Reactive Wide",
    "Solid Reactive Multiwide",
    "Solid Reactive Cross",
    "Solid Reactive Multicross",
    "Solid Reactive Nexus",
    "Solid Reactive Multinexus",
    "Splash",
    "Multisplash",
    "Solid Splash",
    "Solid Multisplash",
    "Starlight Smooth",
    "Starlight",
    "Starlight Dual Sat",
    "Starlight Dual Hue",
    "Riverflow",
    "VialRGB Direct",
    "Solid Splash Inverted",
    "Solid Multisplash Inverted",
]
RGB_EFFECT_TO_ID: dict[str, int] = {name.lower(): idx for idx, name in enumerate(RGB_EFFECTS)}


@dataclass(frozen=True)
class KeyboardStatus:
    protocol_version: int
    battery_pct: int
    usb_plugged: bool
    kb_mode_raw: int
    wireless_channel: int
    wireless_connected: bool
    active_layer: int
    default_layer: int
    caps_lock: bool
    caps_word: bool
    rgb_enabled: bool
    rgb_mode: int
    rgb_hue: int
    rgb_sat: int
    rgb_val: int
    rgb_speed: int
    notify_mode: int

    @property
    def mode_name(self) -> str:
        if self.kb_mode_raw == 0:
            return "USB"
        if self.kb_mode_raw == 1:
            ch = self.wireless_channel if 1 <= self.wireless_channel <= 3 else 1
            return f"BT {ch}"
        if self.kb_mode_raw == 2:
            return "2.4 GHz"
        return "Unknown"

    @property
    def layer_name(self) -> str:
        return LAYER_NAMES.get(self.active_layer, f"Layer {self.active_layer}")

    @property
    def effect_name(self) -> str:
        if 0 <= self.rgb_mode < len(RGB_EFFECTS):
            return RGB_EFFECTS[self.rgb_mode]
        return f"Effect {self.rgb_mode}"

    @property
    def hs_color_ha(self) -> list[float]:
        """Convert QMK HSV hue (0..255) & sat (0..255) to HA HS ([0..360, 0..100])."""
        return [
            round((self.rgb_hue / 255.0) * 360.0, 1),
            round((self.rgb_sat / 255.0) * 100.0, 1),
        ]

    @property
    def notify_mode_name(self) -> str:
        return NOTIFY_MODE_NAMES.get(self.notify_mode, "none")


def ha_hs_to_qmk(hue_deg: float, sat_pct: float) -> tuple[int, int]:
    """Convert Home Assistant HS ([0..360], [0..100]) to QMK uint8 (0..255, 0..255)."""
    h = int(round((float(hue_deg) % 360.0) / 360.0 * 255.0))
    s = int(round(max(0.0, min(100.0, float(sat_pct))) / 100.0 * 255.0))
    return max(0, min(255, h)), max(0, min(255, s))


def effect_name_to_id(effect: str | int | None) -> int | None:
    if effect is None:
        return None
    if isinstance(effect, int):
        return effect if 1 <= effect < len(RGB_EFFECTS) else None
    key = str(effect).strip().lower()
    if key.isdigit():
        val = int(key)
        return val if 1 <= val < len(RGB_EFFECTS) else None
    idx = RGB_EFFECT_TO_ID.get(key)
    return idx if (idx is not None and idx > 0) else None


def _pad(payload: list[int]) -> bytes:
    if len(payload) > RAW_EPSIZE:
        raise ValueError(f"Payload exceeds {RAW_EPSIZE} bytes")
    return bytes(payload + [0] * (RAW_EPSIZE - len(payload)))


def encode_ping() -> bytes:
    return _pad([HA_HID_PREFIX, HA_CMD_PING])


def decode_ping(data: bytes) -> bool:
    return (
        len(data) >= 7
        and data[0] == HA_HID_PREFIX
        and data[1] == HA_CMD_PING
        and data[3:7] == b"AL68"
    )


def encode_get_status() -> bytes:
    return _pad([HA_HID_PREFIX, HA_CMD_GET_STATUS])


def decode_status(data: bytes) -> KeyboardStatus:
    if len(data) < 18 or data[0] != HA_HID_PREFIX or data[1] not in (HA_CMD_GET_STATUS, HA_CMD_SET_BACKLIGHT):
        raise ValueError(f"Invalid AL68 status packet: {data[:8].hex()}")
    return KeyboardStatus(
        protocol_version=data[2],
        battery_pct=min(100, data[3]),
        usb_plugged=bool(data[4]),
        kb_mode_raw=data[5],
        wireless_channel=data[6],
        wireless_connected=bool(data[7]),
        active_layer=data[8],
        default_layer=data[9],
        caps_lock=bool(data[10] & 0x01),
        caps_word=bool(data[10] & 0x02),
        rgb_enabled=bool(data[11]),
        rgb_mode=data[12],
        rgb_hue=data[13],
        rgb_sat=data[14],
        rgb_val=data[15],
        rgb_speed=data[16],
        notify_mode=data[17],
    )


def encode_set_backlight(
    *,
    enable: bool | None = None,
    brightness: int | None = None,
    hs_color: tuple[float, float] | list[float] | None = None,
    effect: str | int | None = None,
    speed: int | None = None,
    save: bool = False,
) -> bytes:
    flags = 0
    en_byte = 0
    val_byte = 0
    h_byte = 0
    s_byte = 0
    mode_byte = 0
    speed_byte = 0

    if enable is not None:
        flags |= HA_BL_SET_ENABLE
        en_byte = 1 if enable else 0
    if brightness is not None:
        flags |= HA_BL_SET_VAL
        val_byte = max(0, min(255, int(round(brightness))))
    if hs_color is not None and len(hs_color) == 2:
        flags |= HA_BL_SET_HS
        h_byte, s_byte = ha_hs_to_qmk(hs_color[0], hs_color[1])
    eff_id = effect_name_to_id(effect)
    if eff_id is not None:
        flags |= HA_BL_SET_MODE
        mode_byte = eff_id
    if speed is not None:
        flags |= HA_BL_SET_SPEED
        speed_byte = max(0, min(255, int(round(speed))))
    if save:
        flags |= HA_BL_SAVE_EE

    return _pad(
        [
            HA_HID_PREFIX,
            HA_CMD_SET_BACKLIGHT,
            flags,
            en_byte,
            val_byte,
            h_byte,
            s_byte,
            mode_byte,
            speed_byte,
        ]
    )


def encode_notify(
    *,
    mode: str | int = "bar_blink",
    color: tuple[int, int, int] | list[int] = (0, 255, 128),
    duration_s: float = 5.0,
    blink_ms: int = 250,
) -> bytes:
    if isinstance(mode, str):
        mode_id = NOTIFY_MODES.get(mode.strip().lower(), 2)
    else:
        mode_id = max(0, min(4, int(mode)))

    r = max(0, min(255, int(color[0]))) if len(color) >= 1 else 0
    g = max(0, min(255, int(color[1]))) if len(color) >= 2 else 0
    b = max(0, min(255, int(color[2]))) if len(color) >= 3 else 0

    if duration_s <= 0:
        dur_100ms = 0
    else:
        dur_100ms = max(1, min(255, int(round(duration_s * 10.0))))

    blink_10ms = max(5, min(255, int(round(blink_ms / 10.0))))
    return _pad([HA_HID_PREFIX, HA_CMD_NOTIFY, mode_id, r, g, b, dur_100ms, blink_10ms])
