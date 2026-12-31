// Copyright 2026 Sander Brauns
// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <stdint.h>
#include <stdbool.h>

#define HA_HID_PREFIX         0xD0
#define HA_HID_PROTO_VERSION  0x02

enum ha_hid_cmd {
    HA_CMD_GET_STATUS    = 0x01,
    HA_CMD_SET_BACKLIGHT = 0x02,
    HA_CMD_NOTIFY        = 0x03,
    HA_CMD_PING          = 0x04,
    HA_CMD_SET_LEDS      = 0x05,
    HA_CMD_CLEAR_LEDS    = 0x06,
};

enum ha_backlight_flags {
    HA_BL_SET_ENABLE = 1 << 0,
    HA_BL_SET_VAL    = 1 << 1,
    HA_BL_SET_HS     = 1 << 2,
    HA_BL_SET_MODE   = 1 << 3,
    HA_BL_SET_SPEED  = 1 << 4,
    HA_BL_SAVE_EE    = 1 << 5,
};

enum ha_notify_mode {
    HA_NOTIFY_NONE      = 0,
    HA_NOTIFY_BAR_SOLID = 1,
    HA_NOTIFY_BAR_BLINK = 2,
    HA_NOTIFY_ALL_BLINK = 3,
    HA_NOTIFY_NUM_ROW   = 4,
};

enum ha_led_anim {
    HA_LED_NONE       = 0,
    HA_LED_SOLID      = 1,
    HA_LED_BLINK      = 2,
    HA_LED_BREATHE    = 3,
    HA_LED_FADE_OUT   = 4,
    HA_LED_FADE_IN    = 5,
    HA_LED_RAINBOW    = 6,
    HA_LED_PULSE_ONCE = 7,
};

enum ha_set_leds_flags {
    HA_LEDS_ALL          = 1 << 0,
    HA_LEDS_CLEAR_OTHERS = 1 << 1,
};

void ha_hid_task(void);
void ha_hid_render_indicators(uint8_t led_min, uint8_t led_max);
