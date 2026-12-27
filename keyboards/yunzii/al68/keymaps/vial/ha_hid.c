// Copyright 2026 Sander Brauns
// SPDX-License-Identifier: GPL-2.0-or-later

#include QMK_KEYBOARD_H
#include "via.h"
#include "ha_hid.h"

// Physical LED indices on AL68 WS2812 chain (from al68.c)
#define HA_IND_LED_UPPER 3
#define HA_IND_LED_LOWER 4
#define HA_LED_NUM_1     55
#define HA_LED_NUM_COUNT 10

static uint8_t  notify_mode       = HA_NOTIFY_NONE;
static uint8_t  notify_r          = 0;
static uint8_t  notify_g          = 0;
static uint8_t  notify_b          = 0;
static uint32_t notify_start_ms   = 0;
static uint32_t notify_dur_ms     = 0; // 0 = persistent until cleared
static uint16_t notify_blink_ms   = 250;
static bool     notify_forced_rgb = false;

static void ha_notify_clear(void) {
    notify_mode = HA_NOTIFY_NONE;
    if (notify_forced_rgb) {
        notify_forced_rgb = false;
        rgb_matrix_disable_noeeprom();
    }
}

static void ha_fill_status(uint8_t *data, uint8_t cmd) {
    uint8_t led_flags = 0;
    if (host_keyboard_led_state().caps_lock) {
        led_flags |= 0x01;
    }
    if (is_caps_word_on()) {
        led_flags |= 0x02;
    }

    data[0]  = HA_HID_PREFIX;
    data[1]  = cmd;
    data[2]  = HA_HID_PROTO_VERSION;
    data[3]  = al68_get_battery_level();
    data[4]  = al68_is_usb_plugged() ? 1 : 0;
    data[5]  = al68_get_mode();
    data[6]  = al68_get_wireless_channel();
    data[7]  = al68_is_wireless_connected() ? 1 : 0;
    data[8]  = get_highest_layer(layer_state | default_layer_state);
    data[9]  = get_highest_layer(default_layer_state);
    data[10] = led_flags;
    data[11] = (rgb_matrix_is_enabled() && !notify_forced_rgb) ? 1 : 0;
    data[12] = rgb_matrix_get_mode();
    data[13] = rgb_matrix_get_hue();
    data[14] = rgb_matrix_get_sat();
    data[15] = rgb_matrix_get_val();
    data[16] = rgb_matrix_get_speed();
    data[17] = notify_mode;
}

void raw_hid_receive_kb(uint8_t *data, uint8_t length) {
    if (length < 8 || data[0] != HA_HID_PREFIX) {
        data[0] = id_unhandled;
        return;
    }

    uint8_t cmd = data[1];
    switch (cmd) {
        case HA_CMD_GET_STATUS: {
            memset(data, 0, length);
            ha_fill_status(data, HA_CMD_GET_STATUS);
            break;
        }

        case HA_CMD_SET_BACKLIGHT: {
            uint8_t flags  = data[2];
            uint8_t enable = data[3];
            uint8_t val    = data[4];
            uint8_t hue    = data[5];
            uint8_t sat    = data[6];
            uint8_t mode   = data[7];
            uint8_t speed  = data[8];
            bool    save   = (flags & HA_BL_SAVE_EE) != 0;

            if (flags & HA_BL_SET_ENABLE) {
                notify_forced_rgb = false;
                if (enable) {
                    if (save) {
                        rgb_matrix_enable();
                    } else {
                        rgb_matrix_enable_noeeprom();
                    }
                } else {
                    if (save) {
                        rgb_matrix_disable();
                    } else {
                        rgb_matrix_disable_noeeprom();
                    }
                }
            }

            if ((flags & HA_BL_SET_MODE) && mode > 0 && mode < RGB_MATRIX_EFFECT_MAX) {
                if (save) {
                    rgb_matrix_mode(mode);
                } else {
                    rgb_matrix_mode_noeeprom(mode);
                }
            }

            if (flags & (HA_BL_SET_HS | HA_BL_SET_VAL)) {
                uint8_t new_h = (flags & HA_BL_SET_HS) ? hue : rgb_matrix_get_hue();
                uint8_t new_s = (flags & HA_BL_SET_HS) ? sat : rgb_matrix_get_sat();
                uint8_t new_v = (flags & HA_BL_SET_VAL) ? val : rgb_matrix_get_val();
                if (save) {
                    rgb_matrix_sethsv(new_h, new_s, new_v);
                } else {
                    rgb_matrix_sethsv_noeeprom(new_h, new_s, new_v);
                }
            }

            if (flags & HA_BL_SET_SPEED) {
                if (save) {
                    rgb_matrix_set_speed(speed);
                } else {
                    rgb_matrix_set_speed_noeeprom(speed);
                }
            }

            memset(data, 0, length);
            ha_fill_status(data, HA_CMD_SET_BACKLIGHT);
            break;
        }

        case HA_CMD_NOTIFY: {
            uint8_t mode = data[2];
            if (mode == HA_NOTIFY_NONE || mode > HA_NOTIFY_NUM_ROW) {
                ha_notify_clear();
            } else {
                notify_mode     = mode;
                notify_r        = data[3];
                notify_g        = data[4];
                notify_b        = data[5];
                notify_dur_ms   = (uint32_t)data[6] * 100U;
                notify_blink_ms = data[7] ? (uint16_t)data[7] * 10U : 250U;
                notify_start_ms = timer_read32();

                if (!rgb_matrix_is_enabled()) {
                    notify_forced_rgb = true;
                    rgb_matrix_enable_noeeprom();
                }
            }
            memset(data, 0, length);
            data[0] = HA_HID_PREFIX;
            data[1] = HA_CMD_NOTIFY;
            data[2] = 0x00;
            data[3] = notify_mode;
            break;
        }

        case HA_CMD_PING: {
            memset(data, 0, length);
            data[0] = HA_HID_PREFIX;
            data[1] = HA_CMD_PING;
            data[2] = HA_HID_PROTO_VERSION;
            data[3] = 'A';
            data[4] = 'L';
            data[5] = '6';
            data[6] = '8';
            break;
        }

        default:
            data[0] = id_unhandled;
            break;
    }
}

void ha_hid_task(void) {
    if (notify_mode != HA_NOTIFY_NONE && notify_dur_ms > 0) {
        if (timer_elapsed32(notify_start_ms) >= notify_dur_ms) {
            ha_notify_clear();
        }
    }
}

void ha_hid_render_indicators(uint8_t led_min, uint8_t led_max) {
    if (notify_mode == HA_NOTIFY_NONE) {
        return;
    }

    if (notify_forced_rgb) {
        rgb_matrix_set_color_all(0, 0, 0);
    }

    bool on = true;
    if (notify_mode == HA_NOTIFY_BAR_BLINK || notify_mode == HA_NOTIFY_ALL_BLINK) {
        on = ((timer_elapsed32(notify_start_ms) / notify_blink_ms) & 1) == 0;
    }

    uint8_t r = on ? notify_r : 0;
    uint8_t g = on ? notify_g : 0;
    uint8_t b = on ? notify_b : 0;

    switch (notify_mode) {
        case HA_NOTIFY_BAR_SOLID:
        case HA_NOTIFY_BAR_BLINK:
            RGB_MATRIX_INDICATOR_SET_COLOR(HA_IND_LED_UPPER, r, g, b);
            RGB_MATRIX_INDICATOR_SET_COLOR(HA_IND_LED_LOWER, r, g, b);
            break;

        case HA_NOTIFY_ALL_BLINK:
            for (uint8_t i = led_min; i < led_max; i++) {
                rgb_matrix_set_color(i, r, g, b);
            }
            break;

        case HA_NOTIFY_NUM_ROW:
            for (uint8_t i = 0; i < HA_LED_NUM_COUNT; i++) {
                RGB_MATRIX_INDICATOR_SET_COLOR(HA_LED_NUM_1 + i, r, g, b);
            }
            break;

        default:
            break;
    }
}
