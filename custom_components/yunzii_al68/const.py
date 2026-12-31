"""Constants for the YUNZII AL68 Home Assistant integration."""

from __future__ import annotations

DOMAIN = "yunzii_al68"
DEFAULT_NAME = "YUNZII AL68"

CONF_NAME = "name"

# Events fired on HA bus (HA -> Ubuntu Desktop bridge over WebSocket)
EVENT_SET_BACKLIGHT = "yunzii_al68_set_backlight"
EVENT_NOTIFY = "yunzii_al68_notify"
EVENT_SET_LEDS = "yunzii_al68_set_leds"
EVENT_CLEAR_LEDS = "yunzii_al68_clear_leds"
EVENT_SHOW_TIME = "yunzii_al68_show_time"

# Event fired on HA bus when a hotkey is pressed (drives Device Triggers)
EVENT_KEYPRESS = "yunzii_al68_key"

# WebSocket API commands registered by this integration (Ubuntu Desktop bridge -> HA)
WS_CMD_TELEMETRY = "yunzii_al68/telemetry"
WS_CMD_KEYPRESS = "yunzii_al68/keypress"
WS_CMD_BRIDGE_STATUS = "yunzii_al68/bridge_status"

# Services
SERVICE_NOTIFY = "notify"
SERVICE_SET_LEDS = "set_leds"
SERVICE_CLEAR_LEDS = "clear_leds"
SERVICE_SHOW_TIME = "show_time"

CLOCK_STYLES: tuple[str, ...] = (
    "pair",
    "scroll",
    "static",
)

LED_ANIMATIONS: tuple[str, ...] = (
    "solid",
    "blink",
    "breathe",
    "fade_in",
    "fade_out",
    "pulse_once",
    "rainbow",
    "clear",
)

# Triggerable hotkeys exposed in HA's Device Automation UI
TRIGGER_KEYS: tuple[str, ...] = (
    "F13",
    "F14",
    "F15",
    "F16",
    "F17",
    "F18",
    "F19",
    "F20",
    "F21",
    "F22",
    "F23",
    "F24",
)

NOTIFY_MODES: tuple[str, ...] = (
    "bar_blink",
    "bar_solid",
    "all_blink",
    "num_row",
    "clear",
)

# Exact 1:1 effect list matching Vial firmware config.h (indices 1..50)
RGB_EFFECT_LIST: list[str] = [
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
