# Custom QMK + Vial firmware for YUNZII AL68 (tri-mode wireless + rotary knob)
VIA_ENABLE = yes
VIAL_ENABLE = yes
VIALRGB_ENABLE = yes
RGB_MATRIX_CUSTOM_USER = yes
ENCODER_MAP_ENABLE = yes
CAPS_WORD_ENABLE = yes
QMK_SETTINGS = yes
TAP_DANCE_ENABLE = yes
COMBO_ENABLE = yes
KEY_OVERRIDE_ENABLE = yes

SRC += ha_hid.c
