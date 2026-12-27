// Copyright 2026 Sander Brauns
// SPDX-License-Identifier: GPL-2.0-or-later

#pragma once

#include <stdint.h>
#include <stdbool.h>

#define HA_HID_PREFIX         0xD0
#define HA_HID_PROTO_VERSION  0x01

enum ha_hid_cmd {
    HA_CMD_GET_STATUS    = 0x01,
    HA_CMD_SET_BACKLIGHT = 0x02,
    HA_CMD_NOTIFY        = 0x03,
    HA_CMD_PING          = 0x04,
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

void ha_hid_task(void);
void ha_hid_render_indicators(uint8_t led_min, uint8_t led_max);
