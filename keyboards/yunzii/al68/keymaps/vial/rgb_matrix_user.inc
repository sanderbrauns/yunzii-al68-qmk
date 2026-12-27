// Copyright 2026 Sander Brauns
// SPDX-License-Identifier: GPL-2.0-or-later
//
// Custom QMK RGB Matrix effects:
//   - SOLID_SPLASH_INVERTED:      All LEDs stay on in your selected color; typing a key
//                                 sends a dark ripple outward where LEDs turn off and fade back on.
//   - SOLID_MULTISPLASH_INVERTED: Same, tracking multiple rapid keypresses simultaneously.

#ifdef RGB_MATRIX_KEYREACTIVE_ENABLED

RGB_MATRIX_EFFECT(SOLID_SPLASH_INVERTED)
RGB_MATRIX_EFFECT(SOLID_MULTISPLASH_INVERTED)

#    ifdef RGB_MATRIX_CUSTOM_EFFECT_IMPLS

static bool solid_splash_inverted_runner(uint8_t start, effect_params_t* params) {
    RGB_MATRIX_USE_LIMITS(led_min, led_max);

    uint8_t count = g_last_hit_tracker.count;
    for (uint8_t i = led_min; i < led_max; i++) {
        RGB_MATRIX_TEST_LED_FLAGS();
        hsv_t hsv = rgb_matrix_config.hsv;
        hsv.v     = 255;
        for (uint8_t j = start; j < count; j++) {
            int16_t  dx   = g_led_config.point[i].x - g_last_hit_tracker.x[j];
            int16_t  dy   = g_led_config.point[i].y - g_last_hit_tracker.y[j];
            uint8_t  dist = sqrt16(dx * dx + dy * dy);
            uint16_t tick = scale16by8(g_last_hit_tracker.tick[j], qadd8(rgb_matrix_config.speed, 1));
            uint16_t effect = tick - dist;
            if (effect > 255) {
                effect = 255;
            }
            hsv.v = qsub8(hsv.v, (uint8_t)(255 - effect));
        }
        hsv.v     = scale8(hsv.v, rgb_matrix_config.hsv.v);
        rgb_t rgb = rgb_matrix_hsv_to_rgb(hsv);
        rgb_matrix_set_color(i, rgb.r, rgb.g, rgb.b);
    }
    return rgb_matrix_check_finished_leds(led_max);
}

static bool SOLID_SPLASH_INVERTED(effect_params_t* params) {
    return solid_splash_inverted_runner(qsub8(g_last_hit_tracker.count, 1), params);
}

static bool SOLID_MULTISPLASH_INVERTED(effect_params_t* params) {
    return solid_splash_inverted_runner(0, params);
}

#    endif // RGB_MATRIX_CUSTOM_EFFECT_IMPLS
#endif     // RGB_MATRIX_KEYREACTIVE_ENABLED
