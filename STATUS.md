# Project Status — YUNZII AL68 QMK/Vial Firmware & Home Assistant Integration

- **Repository:** `https://github.com/sanderbrauns/yunzii-al68-qmk`
- **Current Version:** `1.2.0` (`main`, synced with `origin/main`, tags `v1.0.1`, `v1.1.0`, `v1.2.0`)
- **Domain:** `yunzii_al68` (`iot_class: local_push`, zero external HA pip dependencies)
- **Firmware Binary:** `build/yunzii_al68_vial.bin` (77,574 B / 118,784 B flash; ~6.1 KB / 20 KB SRAM free; `protocol_version=2`, flashed on hardware)
- **Test Suite:** 11/11 unit tests passing (`pytest`) + GitHub Actions CI (Vial & VIA builds + HACS release)

---

## 1. Current Architecture

```
Home Assistant (192.168.2.11:8123)
  ├── Entities: light.yunzii_al68_backlight, 4 sensors, 4 binary_sensors, event.yunzii_al68_hotkey
  ├── Device Triggers: F13–F24 pressed + Any F13–F24 key pressed
  └── Actions: notify, set_leds, clear_leds, show_time
          ▲  WebSocket (push events & commands; no MQTT broker)
          ▼
al68-ha-bridge.service  (Ubuntu Desktop systemd user service)
  ├── evdev_listener.py   → F13–F24 hotkeys over USB, 2.4 GHz, AND Bluetooth
  ├── hid_client.py       → Open-on-demand /dev/hidraw* client (coexists with vial.rocks)
  ├── protocol.py         → 0xD0 v2 Raw HID codec + 68-LED key/group/range resolver
  └── clock.py            → 7-segment 3x5 LED clock renderer (pair / scroll / static)
          ▲  USB Raw HID (0xD0 prefix, collision-free with VIA 0x01–0x13 & Vial 0xFE)
          ▼
YUNZII AL68 Firmware  (vial-qmk + patches/al68_ha_accessors.patch + keymaps/vial/)
  ├── al68.c / al68.h     → Tri-mode BT/2.4G/USB, DFU fix, USB-aware LED sleep/suspend
  ├── ha_hid.c / ha_hid.h → 0xD0 v2 handler + 68-LED animation engine (816 B SRAM)
  └── VialRGB Direct      → Used by scripts/audio_visualizer.py (PipeWire spectrum / mic)
```

### Key Paths & Modules

| Path | Responsibility |
| --- | --- |
| `patches/al68_ha_accessors.patch` | Board patch applied onto `vial-qmk` (`al68.c`/`al68.h`): HA state accessors, indicator-bar RGB flag, USB-aware LED idle/sleep (`rgb_matrix_set_suspend_state` on battery only, QMK `RGB_MATRIX_SLEEP` on PC standby/suspend/off in all 3 switch positions) |
| `keyboards/yunzii/al68/keymaps/vial/` | Vial keymap (`Fn+A` Win/Linux, `Fn+S` macOS, `Fn+/` DFU, `Fn+Tab` USB override), 50 built-in + 2 custom inverted splash effects, and `ha_hid.{c,h}` `0xD0` v2 per-LED animation engine |
| `keyboards/yunzii/al68/keymaps/via/` & `via/` | VIA V3 build and synced `via/yunzii_al68_via.json` |
| `ha_bridge/al68_ha_bridge/` | Ubuntu Desktop companion daemon (`main.py`, `ha_client.py`, `hid_client.py`, `protocol.py`, `clock.py`, `evdev_listener.py`) |
| `custom_components/yunzii_al68/` | HACS integration (`__init__.py`, `const.py`, `coordinator.py`, `config_flow.py`, `light.py`, `sensor.py`, `binary_sensor.py`, `event.py`, `device_trigger.py`, `services.yaml`, `strings.json`, `translations/en.json`) |
| `scripts/audio_visualizer.py` | Standalone PipeWire audio spectrum visualizer (desktop output or `--mic --target <id>`, `--list-devices`, themes: `rainbow`/`vu`/`fire`/`ocean`/`cyber`, modes: `bars`/`pulse`/`wave`) |
| `.github/workflows/build_binaries.yml` | CI test suite, VIA JSON verification, Vial + VIA firmware builds, automatic GitHub Releases on `v*` tags |

---

## 2. What Is Finished

- **Custom QMK + Vial Firmware (`v1.1.0` / `protocol_version=2`, flashed & verified live):**
  - 4 Vial-editable layers (`0` Base Win/Linux, `1` Fn Win/Linux, `2` Base macOS, `3` Fn macOS), rotary knob map, 2 KB wear-leveled EEPROM, DFU `BKP->DR10` fix, deep-sleep wake clock fix, `USB_SUSPEND_WAKEUP_DELAY 200`.
  - **USB-aware LED sleep & suspend fix:** Eliminated `rgb_matrix_disable_noeeprom()` from idle/sleep so Vial never switches to `Disable` or gets stuck off. Idle dimming (3 min) and deep sleep run **only when USB is unplugged (`!PLUG_IN_PIN`)**. While USB is plugged in (in all 3 switch positions), LEDs stay on while the PC is awake and turn off cleanly via QMK `RGB_MATRIX_SLEEP` when the PC enters standby, suspend, or power-off (with 5VSB), waking back up with the PC.
  - **Firmware-native 68-LED animation engine (`0xD0 0x05` / `0x06`):** Independent per-LED slots (`solid`, `blink`, `breathe`, `fade_in`, `fade_out`, `pulse_once`, `rainbow`, `clear`) with 16-bit `speed_ms` (10–60,000 ms) and `duration` (0 = persistent, or auto-clear), rendered smoothly on top of the active RGB effect (and automatically enabling a black background if main backlight is off).
- **Ubuntu Desktop Bridge (`al68-ha-bridge.service`, installed & active):**
  - Streams `F13`–`F24` hotkeys over USB, 2.4 GHz, and Bluetooth via `evdev`.
  - Handles `yunzii_al68_set_backlight`, `yunzii_al68_notify`, `yunzii_al68_set_leds`, `yunzii_al68_clear_leds`, and `yunzii_al68_show_time`.
  - Resolves all 66 key names (`esc`, `1`–`0`, `a`–`z`, `backspace`/`bspc`, `del`, `pgup`, `pgdn`, `enter`, `space`, `bar`/`bar_upper`/`bar_lower`, etc.), groups (`all`, `keys`, `num_row`, `row_0`–`row_4`, `arrows`, `nav`, `wasd`, `modifiers`), ranges (`55..64`), and raw indices (`0`–`67`).
  - **7-segment clock (`clock.py`):** Verified live on hardware (`pair`, `scroll`, `static` styles; auto-restores normal RGB after `duration` or immediately on `clear_leds`).
- **Home Assistant Integration (`v1.2.0`, HACS-ready & pushed):**
  - `light.yunzii_al68_backlight`, 4 sensors, 4 binary sensors, `event.yunzii_al68_hotkey`, 13 Device Automation triggers.
  - Actions: `yunzii_al68.notify`, `yunzii_al68.set_leds`, `yunzii_al68.clear_leds`, `yunzii_al68.show_time`.
- **PipeWire Audio Visualizer (`scripts/audio_visualizer.py`):**
  - Verified live against both desktop speaker loopback and Jabra SPEAK 410 USB mic (`--mic --target 47`), cleanly restoring the previous RGB effect on `Ctrl+C`.
- **Automated Tests:** 11/11 passing (`tests/test_ha_integration.py` + `ha_bridge/tests/test_bridge.py`).

---

## 3. Known Limitations, Edge Cases & Notes

1. **PC standby / suspend / power-off LED behavior not yet physically soak-tested:**
   - The new USB-aware sleep/suspend logic in `patches/al68_ha_accessors.patch` is flashed and verified awake (`usb_plugged=True`, `kb_mode_raw=1`, LEDs stay on), but should be verified across a real Ubuntu standby → wake cycle and full power-off cycle with the switch in both `USB` and `BT`.
2. **Bluetooth gating on physical switch:**
   - `KC_BLE1`–`KC_BLE3` (`Fn+Q/W/E`) only act when the physical slide switch is in `BT` (not `USB`). Leave the switch in `BT` while plugged into USB-C and use `Fn+Tab` (`KC_USB`) ↔ `Fn+Q/W/E` to toggle between USB and BT without touching the switch.
3. **USB-C required for Raw HID control:**
   - Backlight, `set_leds`, `show_time`, `notify`, `audio_visualizer.py`, and `vial.rocks` require USB-C; the secondary BLE/2.4G UART radio chip has no Raw HID channel. (`F13`–`F24` hotkeys work in all 3 modes via `evdev`.)
4. **Key-name alias note:**
   - Backspace is currently named `backspace` or `bspc` (LED `67`); `bksp` is not yet an alias in `protocol.py`.
5. **Untracked local file & credentials hygiene:**
   - `via/default.json` is an untracked local backup left untouched in the working tree.
   - A fine-grained GitHub PAT is stored in `~/.git-credentials` (`0600`) on the Ubuntu Desktop; consider rotating it when convenient.

---

## 4. Exact Next Steps & Ideas

1. **Update HACS in Home Assistant to `v1.2.0` and restart HA:**
   - Confirm `yunzii_al68.show_time` (`pair` / `scroll` / `static`), `yunzii_al68.set_leds`, and `yunzii_al68.clear_leds` work from Developer Tools & automations (e.g. bind an `F13`–`F24` hotkey to trigger `yunzii_al68.show_time`!).
2. **Verify real-world standby / off / battery transitions:**
   - Confirm LEDs turn off when Ubuntu suspends or powers off (with switch in `BT` and in `USB`), turn back on cleanly upon wake without Vial showing `Disable`, and still auto-dim after 3 min when unplugged on battery.
3. **Optional polish & future LED ideas:**
   - Add `bksp` (and any other preferred aliases) to `KEY_TO_LED` in `protocol.py`.
   - Wire Home Assistant automations to the new per-LED engine: e.g. Denon AVR volume bar on `1`–`0`, CO₂/sensor status key, door/alarm blinking alerts, or PipeWire mic/webcam "On Air" tally on `Esc` / indicator bar.
   - Optional desktop Screen Ambilight script using `VialRGB Direct`.
