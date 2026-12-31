# GEMINI.md — Project Context & Engineering Guide

This repository (**`yunzii-al68-qmk`**) contains everything for the **YUNZII AL68** tri-mode 65% mechanical keyboard:

1. **Custom QMK + Vial firmware** (`keyboards/yunzii/al68/keymaps/vial/`) with visual rotary-dial mapper, VialRGB, 50 built-in + 2 custom inverted splash RGB Matrix effects, tri-mode wireless (USB / BT 1–3 / 2.4 GHz), DFU `BKP->DR10` fix, deep-sleep wake fix, USB-aware LED sleep/suspend (`rgb_matrix_set_suspend_state` only on battery; QMK `RGB_MATRIX_SLEEP` on PC standby/off in all 3 switch positions), `USB_SUSPEND_WAKEUP_DELAY 200`, and a collision-free `0xD0` Raw HID protocol (`v2`) with a firmware-native 68-LED per-key animation engine (`solid`, `blink`, `breathe`, `fade_in`, `fade_out`, `pulse_once`, `rainbow`).
2. **Custom QMK + VIA firmware & synced VIA V3 JSON** (`keyboards/yunzii/al68/keymaps/via/`, `via/yunzii_al68_via.json`, verified by `scripts/verify_via_json.py`).
3. **Ubuntu Desktop Companion Bridge** (`ha_bridge/`) connecting the AL68 on the user's Ubuntu Desktop directly to Home Assistant's WebSocket + REST API (no MQTT broker):
   - `evdev` listener for `F13`–`F24` across **USB, 2.4 GHz, and Bluetooth**
   - Open-on-demand `/dev/hidraw*` client for `0xD0` telemetry, backlight control, LED notifications, per-LED overrides (by key name, group, range, or index `0`–`67`), and 7-segment clock rendering (`clock.py`, styles: `pair`, `scroll`, `static`) — coexists cleanly with `vial.rocks`
4. **HACS-compatible Home Assistant Custom Integration** (`custom_components/yunzii_al68/`, `hacs.json`, `v1.2.0`):
   - Native `F13`–`F24` Device Automation Triggers (`device_trigger.py`) + `Hotkey` `EventEntity` (`event.py`)
   - Native `light.yunzii_al68_backlight` (`light.py`, HS color + brightness + all effects)
   - Live sensors (`Battery`, `Connection Mode`, `Active Layer`, `Last Key Pressed`, `Desktop Bridge`, `USB Connected`, `Caps Lock`, `Caps Word`)
   - Native actions (`services.yaml`): `yunzii_al68.notify`, `yunzii_al68.set_leds`, `yunzii_al68.clear_leds`, and `yunzii_al68.show_time`
5. **Real-time PipeWire Audio Spectrum Visualizer** (`scripts/audio_visualizer.py`): streams 68-LED HSV frames over `VialRGB Direct` from desktop speaker output or a microphone (`--mic --target <id>`, `--list-devices`), restoring the previous RGB effect on `Ctrl+C`.

---

## 1. Local Workspace Layout

- **Main project repo:** `/mnt/srv/GIT/yunzii-al68-qmk` (NFS mount of `192.168.2.11:/srv/GIT/yunzii-al68-qmk`) → `https://github.com/sanderbrauns/yunzii-al68-qmk`
- **Upstream QMK base (VIA):** `/mnt/srv/GIT/qmk_firmware` (`fholmer/qmk_firmware`, branch `yunzii`)
- **Upstream Vial base (Vial):** `/mnt/srv/GIT/vial-qmk` (`vial-kb/vial-qmk`, branch `vial`, with `keyboards/yunzii/` copied from `qmk_firmware` and patched with `patches/al68_ha_accessors.patch`)
- **QMK CLI venv:** `~/.local/qmk-venv/bin/qmk` (toolchain: system `arm-none-eabi-gcc`, `dfu-util`)
- **GitHub Actions CI:** `.github/workflows/build_binaries.yml` runs all Python tests, verifies VIA JSON, builds both `yunzii_al68_vial.bin` & `yunzii_al68_via.bin`, and publishes GitHub Releases on `v*` tags.

---

## 2. Exact Build / Verify / Test / Flash Commands

```bash
# Build Vial firmware (recommended) -> build/yunzii_al68_vial.bin
cd /srv/GIT/yunzii-al68-qmk && make build-vial

# Verify VIA JSON sync + build VIA firmware -> build/yunzii_al68_via.bin
cd /srv/GIT/yunzii-al68-qmk && make build

# Run Home Assistant integration unit tests (offline HA stubs)
cd /srv/GIT/yunzii-al68-qmk && pytest -v tests/test_ha_integration.py

# Run Ubuntu Desktop bridge unit tests (includes 1:1 RGB effects parity check)
cd /srv/GIT/yunzii-al68-qmk/ha_bridge && pytest -v

# Flash on Ubuntu Desktop (press Fn + / first to enter STM32duino DFU mode)
dfu-util -a 2 -d 1EAF:0003 -D /mnt/srv/GIT/yunzii-al68-qmk/build/yunzii_al68_vial.bin

# Update & restart Ubuntu Desktop bridge service
/mnt/srv/GIT/yunzii-al68-qmk/ha_bridge/install.sh
systemctl --user restart al68-ha-bridge.service
journalctl --user -u al68-ha-bridge.service -n 20 -f

# Push to GitHub
cd /srv/GIT/yunzii-al68-qmk && GIT_TERMINAL_PROMPT=0 git push origin main
```

---

## 3. Key Architecture & Gotchas

- **MCU / Memory Budgets (`STM32F103xB` / `GD32F103xB`):**
  - 128 KB flash − 8 KB `stm32duino` bootloader − 4 KB wear-leveling EEPROM (`WEAR_LEVELING_BACKING_SIZE=4096`, `LOGICAL_SIZE=2048`) = **116 KB usable flash**, 20 KB SRAM.
  - Current Vial build (`yunzii_al68_vial.bin`) is ~77.6 KB (~41 KB flash & ~6.1 KB SRAM free).
  - `rgb_config_t.mode` is 6 bits (`0..63` max); currently using `0..53` (50 built-in + `VialRGB Direct` + 2 custom effects).
- **1:1 RGB Effect List Sync:**
  - Whenever adding/removing RGB Matrix effects in `keyboards/yunzii/al68/keymaps/vial/config.h` or `rgb_matrix_user.inc`, keep `ha_bridge/al68_ha_bridge/protocol.py` (`RGB_EFFECTS`) and `custom_components/yunzii_al68/const.py` (`RGB_EFFECT_LIST`) in the exact same order (`test_rgb_effects_match_vial_firmware_config` enforces this).
- **Keeping `patches/al68_ha_accessors.patch` in Sync:**
  - Any edits to `/mnt/srv/GIT/vial-qmk/keyboards/yunzii/al68/al68.{c,h}` MUST be exported back into `patches/al68_ha_accessors.patch` using relative `a/keyboards/...` and `b/keyboards/...` headers so GitHub Actions CI can apply it cleanly with `patch -d vial-qmk -p1`.
- **Home Assistant `0xD0` Raw HID Protocol v2 (`ha_hid.c`):**
  - Prefix `0xD0` avoids VIA (`0x01–0x13`) and Vial (`0xFE`). Subcommands: `0x01` Get Status, `0x02` Set Backlight, `0x03` Notify (`bar_solid`, `bar_blink`, `all_blink`, `num_row`, `clear`), `0x04` Ping (`AL68`), `0x05` Set Per-LED (`solid`, `blink`, `breathe`, `fade_out`, `fade_in`, `rainbow`, `pulse_once`, up to 20 LEDs/packet or `HA_LEDS_ALL`), `0x06` Clear Per-LEDs.
  - `hid_client.py` opens `/dev/hidraw*` only for the ~2 ms of each transaction and immediately closes it so `vial.rocks` works side-by-side without contention.
- **Home Assistant 2026 Compatibility (`device_trigger.py`):**
  - HA 2026 migrated `DEVICE_TRIGGER_BASE_SCHEMA` from `voluptuous` to `probatio`. `device_trigger.py` auto-detects which schema library owns `DEVICE_TRIGGER_BASE_SCHEMA`, and `event.py` also exposes a native `EventEntity` (`event.yunzii_al68_hotkey`).
- **Ubuntu Desktop Input & GNOME Notes:**
  - User needs `/etc/udev/rules.d/51-yunzii-al68-input.rules` (`TAG+="uaccess"` for `4d4b:304e` `input` `event*`) and/or `input` group membership for `evdev` hotkey capture across USB/2.4G/BT.
  - Ubuntu GNOME maps `F13` (`XF86Tools`) to Settings by default; clear both `control-center` and `control-center-static` in `org.gnome.settings-daemon.plugins.media-keys` (or use `F14`–`F19`, `F24` which are unbound).
- **Wireless & Battery Behavior:**
  - `F13`–`F24` triggers work in **USB, 2.4 GHz, and Bluetooth** via `evdev`.
  - RGB backlight control, LED notifications, telemetry, and `vial.rocks` require **USB-C** (the AL68's secondary UART radio chip has no Raw HID GATT channel).
  - Leaving the physical switch on **BT** while plugged into USB-C charges the battery AND allows switching between USB (`Fn+Tab`) and BT 1–3 (`Fn+Q/W/E`) via hotkeys.
