// Copyright 2026 Sander Brauns
// SPDX-License-Identifier: GPL-2.0-or-later

#include QMK_KEYBOARD_H
#include "lib/lib8tion/lib8tion.h"
#include "via.h"
#include "ha_hid.h"

// Physical LED indices on AL68 WS2812 chain (from al68.c)
#define HA_IND_LED_UPPER 3
#define HA_IND_LED_LOWER 4
#define HA_LED_NUM_1     55
#define HA_LED_NUM_COUNT 10

typedef struct {
    uint8_t  anim;       // enum ha_led_anim (0 = inactive)
    uint8_t  r;
    uint8_t  g;
    uint8_t  b;
    uint16_t speed_ms;   // blink half-period / breathe half-cycle / fade ms / rainbow period
    uint16_t dur_100ms;  // auto-clear duration in 0.1s units (0 = persistent)
    uint32_t start_ms;
} ha_led_slot_t;

static ha_led_slot_t ha_leds[RGB_MATRIX_LED_COUNT];
static uint8_t       ha_active_led_count = 0;

static uint8_t  notify_mode     = HA_NOTIFY_NONE;
static uint8_t  notify_r        = 0;
static uint8_t  notify_g        = 0;
static uint8_t  notify_b        = 0;
static uint32_t notify_start_ms = 0;
static uint32_t notify_dur_ms   = 0; // 0 = persistent until cleared
static uint16_t notify_blink_ms = 250;

static bool ha_forced_rgb = false;

static void ha_ensure_rgb_for_overlay(void) {
    if (!rgb_matrix_is_enabled()) {
        ha_forced_rgb = true;
        rgb_matrix_enable_noeeprom();
    }
}

static void ha_release_forced_rgb_if_idle(void) {
    if (ha_forced_rgb && notify_mode == HA_NOTIFY_NONE && ha_active_led_count == 0) {
        ha_forced_rgb = false;
        rgb_matrix_disable_noeeprom();
    }
}

static void ha_notify_clear(void) {
    notify_mode = HA_NOTIFY_NONE;
    ha_release_forced_rgb_if_idle();
}

static void ha_led_clear_index(uint8_t idx) {
    if (idx < RGB_MATRIX_LED_COUNT && ha_leds[idx].anim != HA_LED_NONE) {
        ha_leds[idx].anim = HA_LED_NONE;
        if (ha_active_led_count > 0) {
            ha_active_led_count--;
        }
    }
}

static void ha_leds_clear_all(void) {
    memset(ha_leds, 0, sizeof(ha_leds));
    ha_active_led_count = 0;
}

static void ha_led_set_slot(uint8_t idx, uint8_t anim, uint8_t r, uint8_t g, uint8_t b,
                            uint16_t speed_ms, uint16_t dur_100ms, uint32_t now) {
    if (idx >= RGB_MATRIX_LED_COUNT) {
        return;
    }
    if (anim == HA_LED_NONE || anim > HA_LED_PULSE_ONCE) {
        ha_led_clear_index(idx);
        return;
    }
    if (ha_leds[idx].anim == HA_LED_NONE) {
        ha_active_led_count++;
    }
    ha_leds[idx].anim      = anim;
    ha_leds[idx].r         = r;
    ha_leds[idx].g         = g;
    ha_leds[idx].b         = b;
    ha_leds[idx].speed_ms  = speed_ms ? speed_ms : 500U;
    ha_leds[idx].dur_100ms = dur_100ms;
    ha_leds[idx].start_ms  = now;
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
    data[11] = (rgb_matrix_is_enabled() && !ha_forced_rgb) ? 1 : 0;
    data[12] = rgb_matrix_get_mode();
    data[13] = rgb_matrix_get_hue();
    data[14] = rgb_matrix_get_sat();
    data[15] = rgb_matrix_get_val();
    data[16] = rgb_matrix_get_speed();
    data[17] = notify_mode;
    data[18] = ha_active_led_count;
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
                ha_forced_rgb = false;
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
                    // If per-LED or notify overlay is still active, re-enable
                    // in forced-black background mode so overlays stay visible.
                    if (notify_mode != HA_NOTIFY_NONE || ha_active_led_count > 0) {
                        ha_ensure_rgb_for_overlay();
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
                ha_ensure_rgb_for_overlay();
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

        case HA_CMD_SET_LEDS: {
            if (length < 12) {
                data[0] = id_unhandled;
                return;
            }
            uint8_t  anim      = data[2];
            uint8_t  r         = data[3];
            uint8_t  g         = data[4];
            uint8_t  b         = data[5];
            uint16_t speed_ms  = (uint16_t)data[6] | ((uint16_t)data[7] << 8);
            uint16_t dur_100ms = (uint16_t)data[8] | ((uint16_t)data[9] << 8);
            uint8_t  flags     = data[10];
            uint8_t  count     = data[11];
            uint32_t now       = timer_read32();

            if (flags & HA_LEDS_CLEAR_OTHERS) {
                ha_leds_clear_all();
            }

            if (flags & HA_LEDS_ALL) {
                for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
                    ha_led_set_slot(i, anim, r, g, b, speed_ms, dur_100ms, now);
                }
            } else {
                uint8_t max_count = (length > 12) ? (length - 12) : 0;
                if (count > max_count) {
                    count = max_count;
                }
                for (uint8_t i = 0; i < count; i++) {
                    ha_led_set_slot(data[12 + i], anim, r, g, b, speed_ms, dur_100ms, now);
                }
            }

            if (ha_active_led_count > 0) {
                ha_ensure_rgb_for_overlay();
            } else {
                ha_release_forced_rgb_if_idle();
            }

            memset(data, 0, length);
            data[0] = HA_HID_PREFIX;
            data[1] = HA_CMD_SET_LEDS;
            data[2] = 0x00;
            data[3] = ha_active_led_count;
            break;
        }

        case HA_CMD_CLEAR_LEDS: {
            uint8_t count = data[2];
            if (count == 0) {
                ha_leds_clear_all();
            } else {
                uint8_t max_count = (length > 3) ? (length - 3) : 0;
                if (count > max_count) {
                    count = max_count;
                }
                for (uint8_t i = 0; i < count; i++) {
                    ha_led_clear_index(data[3 + i]);
                }
            }
            ha_release_forced_rgb_if_idle();

            memset(data, 0, length);
            data[0] = HA_HID_PREFIX;
            data[1] = HA_CMD_CLEAR_LEDS;
            data[2] = 0x00;
            data[3] = ha_active_led_count;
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

    if (ha_active_led_count > 0) {
        for (uint8_t i = 0; i < RGB_MATRIX_LED_COUNT; i++) {
            ha_led_slot_t *slot = &ha_leds[i];
            if (slot->anim == HA_LED_NONE) {
                continue;
            }
            uint32_t elapsed = timer_elapsed32(slot->start_ms);
            if (slot->dur_100ms > 0 && elapsed >= (uint32_t)slot->dur_100ms * 100U) {
                ha_led_clear_index(i);
                continue;
            }
            if (slot->anim == HA_LED_FADE_OUT && elapsed >= slot->speed_ms) {
                ha_led_clear_index(i);
                continue;
            }
            if (slot->anim == HA_LED_PULSE_ONCE && elapsed >= (uint32_t)slot->speed_ms * 2U) {
                ha_led_clear_index(i);
                continue;
            }
        }
        ha_release_forced_rgb_if_idle();
    }
}

static void ha_render_led_slot(uint8_t idx, const ha_led_slot_t *slot) {
    uint32_t elapsed = timer_elapsed32(slot->start_ms);
    uint16_t spd     = slot->speed_ms ? slot->speed_ms : 500U;
    uint8_t  r       = slot->r;
    uint8_t  g       = slot->g;
    uint8_t  b       = slot->b;

    switch (slot->anim) {
        case HA_LED_SOLID:
            break;

        case HA_LED_BLINK: {
            if (((elapsed / spd) & 1U) != 0) {
                r = g = b = 0;
            }
            break;
        }

        case HA_LED_BREATHE: {
            uint32_t period = (uint32_t)spd * 2U;
            uint8_t  phase  = (uint8_t)(((elapsed % period) * 256U) / period);
            // sin8(192) == 0, sin8(64) == 255 -> starts dark, peaks smoothly, returns dark
            uint8_t  scale  = sin8((uint8_t)(phase + 192U));
            r = scale8(r, scale);
            g = scale8(g, scale);
            b = scale8(b, scale);
            break;
        }

        case HA_LED_FADE_OUT: {
            uint8_t scale = (elapsed >= spd) ? 0 : (uint8_t)(((spd - elapsed) * 255U) / spd);
            r = scale8(r, scale);
            g = scale8(g, scale);
            b = scale8(b, scale);
            break;
        }

        case HA_LED_FADE_IN: {
            uint8_t scale = (elapsed >= spd) ? 255 : (uint8_t)((elapsed * 255U) / spd);
            r = scale8(r, scale);
            g = scale8(g, scale);
            b = scale8(b, scale);
            break;
        }

        case HA_LED_RAINBOW: {
            uint8_t hue = (uint8_t)(((elapsed % spd) * 256U) / spd);
            uint8_t val = r;
            if (g > val) val = g;
            if (b > val) val = b;
            if (val == 0) val = 255;
            rgb_t rgb = hsv_to_rgb((hsv_t){.h = hue, .s = 255, .v = val});
            r = rgb.r;
            g = rgb.g;
            b = rgb.b;
            break;
        }

        case HA_LED_PULSE_ONCE: {
            uint32_t period = (uint32_t)spd * 2U;
            if (elapsed >= period) {
                r = g = b = 0;
            } else {
                uint8_t phase = (uint8_t)((elapsed * 256U) / period);
                uint8_t scale = sin8((uint8_t)(phase + 192U));
                r = scale8(r, scale);
                g = scale8(g, scale);
                b = scale8(b, scale);
            }
            break;
        }

        default:
            return;
    }

    rgb_matrix_set_color(idx, r, g, b);
}

void ha_hid_render_indicators(uint8_t led_min, uint8_t led_max) {
    if (notify_mode == HA_NOTIFY_NONE && ha_active_led_count == 0) {
        return;
    }

    if (ha_forced_rgb) {
        for (uint8_t i = led_min; i < led_max; i++) {
            rgb_matrix_set_color(i, 0, 0, 0);
        }
    }

    // Render per-LED HA overrides
    if (ha_active_led_count > 0) {
        for (uint8_t i = led_min; i < led_max; i++) {
            if (ha_leds[i].anim != HA_LED_NONE) {
                ha_render_led_slot(i, &ha_leds[i]);
            }
        }
    }

    // Legacy / quick global notification overlay (takes priority over per-LED on its target LEDs)
    if (notify_mode == HA_NOTIFY_NONE) {
        return;
    }

    bool on = true;
    if (notify_mode == HA_NOTIFY_BAR_BLINK || notify_mode == HA_NOTIFY_ALL_BLINK) {
        on = ((timer_elapsed32(notify_start_ms) / notify_blink_ms) & 1U) == 0;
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
