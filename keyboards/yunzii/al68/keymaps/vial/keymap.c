// Copyright 2026 Sander Brauns
// SPDX-License-Identifier: GPL-2.0-or-later

#include QMK_KEYBOARD_H
#include "ha_hid.h"

enum layer_names {
    _BASE = 0,   // Windows / Linux base layer
    _FN,         // Windows / Linux Fn layer (F-keys, wireless, RGB, media)
    _MAC,        // macOS base layer (Option / Command swapped)
    _MAC_FN      // macOS Fn layer
};

// LED index of Caps Lock key in g_led_config (matrix row 2, col 0)
#define LED_CAPS_LOCK 25

#if defined(ENCODER_MAP_ENABLE)
const uint16_t PROGMEM encoder_map[][NUM_ENCODERS][NUM_DIRECTIONS] = {
    [_BASE]   = { ENCODER_CCW_CW(KC_VOLD, KC_VOLU) },
    [_FN]     = { ENCODER_CCW_CW(RM_VALD, RM_VALU) },
    [_MAC]    = { ENCODER_CCW_CW(KC_VOLD, KC_VOLU) },
    [_MAC_FN] = { ENCODER_CCW_CW(KC_BRID, KC_BRIU) },
};
#endif

const uint16_t PROGMEM keymaps[][MATRIX_ROWS][MATRIX_COLS] = {
    /* Layer 0: Windows / Linux Base */
    [_BASE] = LAYOUT_65_ansi_blocker(
        KC_ESC,   KC_1,     KC_2,     KC_3,     KC_4,     KC_5,     KC_6,     KC_7,     KC_8,     KC_9,     KC_0,     KC_MINS,  KC_EQL,   KC_BSPC,  KC_MUTE,
        KC_TAB,   KC_Q,     KC_W,     KC_E,     KC_R,     KC_T,     KC_Y,     KC_U,     KC_I,     KC_O,     KC_P,     KC_LBRC,  KC_RBRC,  KC_BSLS,  KC_DEL,
        KC_CAPS,  KC_A,     KC_S,     KC_D,     KC_F,     KC_G,     KC_H,     KC_J,     KC_K,     KC_L,     KC_SCLN,  KC_QUOT,            KC_ENT,   KC_PGUP,
        KC_LSFT,  KC_Z,     KC_X,     KC_C,     KC_V,     KC_B,     KC_N,     KC_M,     KC_COMM,  KC_DOT,   KC_SLSH,  KC_RSFT,            KC_UP,    KC_PGDN,
        KC_LCTL,  KC_LGUI,  KC_LALT,                      KC_SPC,                                 MO(_FN),  KC_RCTL,            KC_LEFT,  KC_DOWN,  KC_RGHT
    ),

    /* Layer 1: Windows / Linux Fn (Wireless, F-Keys, Media, RGB, System) */
    [_FN] = LAYOUT_65_ansi_blocker(
        KC_GRV,   KC_F1,    KC_F2,    KC_F3,    KC_F4,    KC_F5,    KC_F6,    KC_F7,    KC_F8,    KC_F9,    KC_F10,   KC_F11,   KC_F12,   KC_INS,   KC_MPLY,
        KC_USB,   KC_BLE1,  KC_BLE2,  KC_BLE3,  KC_24G,   _______,  _______,  _______,  _______,  _______,  KC_PSCR,  KC_BRID,  KC_BRIU,  RM_NEXT,  KC_HOME,
        CW_TOGG,  DF(_BASE),DF(_MAC), _______,  _______,  _______,  _______,  _______,  _______,  _______,  RM_HUED,  RM_HUEU,            RM_TOGG,  KC_END,
        _______,  KC_MPRV,  KC_MPLY,  KC_MNXT,  _______,  KC_BAT,   _______,  _______,  RM_SATD,  RM_SATU,  QK_BOOT,  _______,            RM_VALU,  _______,
        _______,  _______,  _______,                      _______,                                _______,  _______,            RM_SPDD,  RM_VALD,  RM_SPDU
    ),

    /* Layer 2: macOS Base */
    [_MAC] = LAYOUT_65_ansi_blocker(
        KC_ESC,   KC_1,     KC_2,     KC_3,     KC_4,     KC_5,     KC_6,     KC_7,     KC_8,     KC_9,     KC_0,     KC_MINS,  KC_EQL,   KC_BSPC,  KC_MUTE,
        KC_TAB,   KC_Q,     KC_W,     KC_E,     KC_R,     KC_T,     KC_Y,     KC_U,     KC_I,     KC_O,     KC_P,     KC_LBRC,  KC_RBRC,  KC_BSLS,  KC_DEL,
        KC_CAPS,  KC_A,     KC_S,     KC_D,     KC_F,     KC_G,     KC_H,     KC_J,     KC_K,     KC_L,     KC_SCLN,  KC_QUOT,            KC_ENT,   KC_PGUP,
        KC_LSFT,  KC_Z,     KC_X,     KC_C,     KC_V,     KC_B,     KC_N,     KC_M,     KC_COMM,  KC_DOT,   KC_SLSH,  KC_RSFT,            KC_UP,    KC_PGDN,
        KC_LCTL,  KC_LALT,  KC_LGUI,                      KC_SPC,                                 MO(_MAC_FN), KC_RCTL,         KC_LEFT,  KC_DOWN,  KC_RGHT
    ),

    /* Layer 3: macOS Fn */
    [_MAC_FN] = LAYOUT_65_ansi_blocker(
        KC_GRV,   KC_BRID,  KC_BRIU,  KC_MCTL,  KC_LPAD,  _______,  _______,  KC_MPRV,  KC_MPLY,  KC_MNXT,  KC_MUTE,  KC_VOLD,  KC_VOLU,  KC_INS,   KC_MPLY,
        KC_USB,   KC_BLE1,  KC_BLE2,  KC_BLE3,  KC_24G,   _______,  _______,  _______,  _______,  _______,  _______,  KC_F11,   KC_F12,   RM_NEXT,  KC_HOME,
        CW_TOGG,  DF(_BASE),DF(_MAC), _______,  _______,  _______,  _______,  _______,  _______,  _______,  RM_HUED,  RM_HUEU,            RM_TOGG,  KC_END,
        _______,  KC_MPRV,  KC_MPLY,  KC_MNXT,  _______,  KC_BAT,   _______,  _______,  RM_SATD,  RM_SATU,  QK_BOOT,  _______,            RM_VALU,  _______,
        _______,  _______,  _______,                      _______,                                _______,  _______,            RM_SPDD,  RM_VALD,  RM_SPDU
    ),
};

void housekeeping_task_user(void) {
    ha_hid_task();
}

bool rgb_matrix_indicators_advanced_user(uint8_t led_min, uint8_t led_max) {
    if (host_keyboard_led_state().caps_lock) {
        RGB_MATRIX_INDICATOR_SET_COLOR(LED_CAPS_LOCK, 255, 255, 255);
    } else if (is_caps_word_on()) {
        RGB_MATRIX_INDICATOR_SET_COLOR(LED_CAPS_LOCK, 0, 200, 255);
    }
    ha_hid_render_indicators(led_min, led_max);
    return false;
}
