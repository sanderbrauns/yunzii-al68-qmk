# YUNZII AL68 — Custom QMK Firmware (Vial & VIA)

Custom **QMK Userspace** firmware with both **Vial (`vial.rocks`, recommended)** and **VIA (`usevia.app`)** builds for the **YUNZII AL68** tri-mode 65% mechanical keyboard.

Built on top of [`fholmer/qmk_firmware` (`yunzii` branch)](https://github.com/fholmer/qmk_firmware/tree/yunzii) (and ported onto [`vial-kb/vial-qmk`](https://github.com/vial-kb/vial-qmk)), combining YUNZII's STM32F103 port, full Bluetooth / 2.4 GHz wireless & battery ADC drivers, the DFU bootloader `BKP->DR10` fix, factory USB IDs (`0x4D4B:0x304E`), fixed encoder direction, wireless status indicator bar, deep-sleep reliability fixes, and `USB_SUSPEND_WAKEUP_DELAY 200` for Linux/Ubuntu standby resume.

---

## Features

- **Full VIA Support (`VIA_ENABLE = yes`):**
  - 4 VIA-editable layers: **Layer 0** (Windows/Linux Base), **Layer 1** (Windows/Linux Fn), **Layer 2** (macOS Base), **Layer 3** (macOS Fn)
  - Per-layer rotary knob mapping via `ENCODER_MAP_ENABLE = yes`
  - Expanded **2 KB wear-leveled EEPROM** (`WEAR_LEVELING_LOGICAL_SIZE = 2048`, `4096` backing) for 4 layers, encoder map, and ~1.3 KB of VIA macros
  - Custom VIA V3 JSON definition ([`via/yunzii_al68_via.json`](via/yunzii_al68_via.json)) exposing all 6 AL68 wireless/battery keycodes (`KC_USB`, `KC_BLE1`, `KC_BLE2`, `KC_BLE3`, `KC_24G`, `KC_BAT`), rotary encoder `e0`, and 34 RGB Matrix effects synced 1:1 with firmware
  - Raw HID replies work over USB even while the physical switch is in wireless mode
- **Tri-Mode Wireless & Battery:**
  - Physical 3-way switch selects **BT / USB / 2.4 GHz**
  - `KC_USB` (`Fn + Tab`) overrides into wired USB mode without moving the switch (when cable is attached)
  - `KC_BLE1`–`KC_BLE3` (`Fn + Q/W/E`): tap to switch profile, hold 3s to pair
  - `KC_24G` (`Fn + R`): hold 3s to re-pair the 2.4 GHz dongle
  - `KC_BAT` (`Fn + B`): hold to display battery level across keys `1`–`0` (red ≤30%, yellow 40–70%, green ≥80%)
  - Indicator bar: BT1 blue, BT2 cyan, BT3 magenta, 2.4 GHz green (fast blink = pairing, slow blink = reconnecting, solid 3s = connected, off = USB)
- **Typing & Indicator Extras:**
  - **Caps Word** enabled (`Both Shifts` or `Fn + Caps Lock`)
  - **Caps Lock** lights the Caps Lock key white; **Caps Word** lights it cyan
  - **50 RGB Matrix effects** (full QMK suite including reactive, Typing Heatmap, Digital Rain, Starlight, Flower Blooming, Riverflow)
  - **Linux/Ubuntu Standby Resume:** Includes `USB_SUSPEND_WAKEUP_DELAY 200` alongside the `BKP->DR10` DFU fix and deep-sleep wake clock fix

---

## Default Keymap Highlights

### Layer Switching & OS Modes
| Shortcut | Action |
| --- | --- |
| `Fn + A` | Switch default layer to **Windows / Linux** (Layer 0) |
| `Fn + S` | Switch default layer to **macOS** (Layer 2, Option/Command swapped) |
| `Left Shift + Right Shift` or `Fn + Caps` | Toggle **Caps Word** |

### Rotary Knob (Editable per Layer in VIA)
| Layer | Rotate CCW / CW | Press |
| --- | --- | --- |
| Layer 0 (Win/Linux Base) | Volume Down / Up | Mute |
| Layer 1 (Win/Linux Fn) | RGB Brightness Down / Up | Play / Pause |
| Layer 2 (macOS Base) | Volume Down / Up | Mute |
| Layer 3 (macOS Fn) | Screen Brightness Down / Up | Play / Pause |

### Wireless, Battery, RGB & System (Fn Layer)
| Shortcut | Action |
| --- | --- |
| `Fn + Q / W / E` | Bluetooth 1 / 2 / 3 (tap: switch, hold 3s: pair) |
| `Fn + R` | 2.4 GHz (hold 3s: re-pair dongle) |
| `Fn + Tab` | `KC_USB` — force wired USB while switch is in wireless position |
| `Fn + B` | Hold to display battery level on keys `1`–`0` |
| `Fn + Esc` | `` ` `` / `~` |
| `Fn + 1..=` | `F1`–`F12` (Win/Linux) / media & brightness (macOS) |
| `Fn + PgUp / PgDn / Del` | `Home` / `End` / `Insert` |
| `Fn + Enter` | RGB Toggle (`RM_TOGG`) |
| `Fn + \` | Next RGB Effect (`RM_NEXT`) |
| `Fn + Up / Down` | RGB Brightness (`RM_VALU` / `RM_VALD`) |
| `Fn + Left / Right` | RGB Speed (`RM_SPDD` / `RM_SPDU`) |
| `Fn + ; / '` | RGB Hue (`RM_HUED` / `RM_HUEU`) |
| `Fn + , / .` | RGB Saturation (`RM_SATD` / `RM_SATU`) |
| `Fn + /` | **`QK_BOOT`** — reboot into STM32 DFU bootloader for flashing |

---

## Building Locally

Prerequisites (Ubuntu/Debian):
- `gcc-arm-none-eabi`, `binutils-arm-none-eabi`, `libnewlib-arm-none-eabi`, `dfu-util`
- `qmk` CLI (installed in `~/.local/qmk-venv`)
- `fholmer/qmk_firmware` (`yunzii` branch) cloned at `/srv/GIT/qmk_firmware` (override with `QMK_HOME=...`)

```bash
# Build Vial firmware (recommended — full visual dial mapper, VialRGB, Tap Dance, Combos, no JSON upload)
make build-vial

# Build VIA firmware + verify VIA JSON matches firmware definitions
make build

# Build both Vial and VIA binaries
make all
```

Compiled firmware outputs:
- **Vial:** `build/yunzii_al68_vial.bin` (~67 KB; `STM32F103xB` has 116 KB available after bootloader & wear-leveling EEPROM)
- **VIA:** `build/yunzii_al68_via.bin` (~55 KB)

---

## Flashing the YUNZII AL68

> **Important:** Always connect the keyboard via **USB-C cable** with the physical mode switch set to **USB (Wired)** when flashing.

### 1. Enter STM32 DFU Bootloader Mode
Use any of these three methods:
1. **Keycode (once this firmware is installed):** Press `Fn + /` (`QK_BOOT`).
2. **Bootmagic:** Unplug USB, hold **Enter** (or **Esc** on stock firmware), and plug the USB cable back in.
3. **Hardware button:** Briefly press the physical reset button on the back of the PCB.

### 2. Flash `build/yunzii_al68_via.bin`
- **Linux CLI (`dfu-util` / QMK):**
  ```bash
  make flash
  ```
  *(Or directly: `dfu-util -a 2 -d 1EAF:0003 -D build/yunzii_al68_via.bin` once the stm32duino DFU device appears.)*
- **Windows / macOS (QMK Toolbox):**
  1. Open **QMK Toolbox**.
  2. Open `build/yunzii_al68_via.bin`.
  3. Put the keyboard into bootloader mode — wait for the yellow STM32 DFU connected message.
  4. Click **Flash**.

---

## Using Vial (`vial.rocks`) — Recommended

1. Flash `build/yunzii_al68_vial.bin` (`dfu-util -a 2 -d 1EAF:0003 -D build/yunzii_al68_vial.bin`).
2. Connect via **USB-C** and open [https://vial.rocks](https://vial.rocks) in Chrome/Chromium (or the Vial desktop app).
3. Click **Start Vial** and authorize **YUNZII AL68** — **no JSON upload needed** (the layout is compressed inside the firmware).
4. On every layer (`0`–`3`), the rotary knob appears as three clickable controls with the full visual keycode palette:
   - Knob key (`0,14`): **Press**
   - `↺` (`0,0`): **Rotate Counterclockwise**
   - `↻` (`0,1`): **Rotate Clockwise**
5. Wireless & battery keycodes appear under **User** (`USB`, `BT 1`, `BT 2`, `BT 3`, `2.4G`, `BATT`).
6. **Lighting** uses **VialRGB** (auto-discovers all 50 compiled RGB Matrix effects).
7. If Vial asks to **Unlock** (for editing macros, `QK_BOOT`, or security settings), hold **`Esc` + `Enter`** together until the unlock bar completes.

---

## Using VIA (`usevia.app`)

1. Connect the AL68 via **USB-C**.
2. Open [https://usevia.app](https://usevia.app) in a Chromium-based browser (Chrome, Edge, Brave).
3. Go to **Settings** (gear icon) and enable **Show Design tab**.
4. Open the **Design** tab (paintbrush icon) and click **Load** → select [`via/yunzii_al68_via.json`](via/yunzii_al68_via.json).
   - Ensure **"Use V2 definitions (deprecated)"** is **OFF** (this is a VIA V3 definition).
5. Switch to the **Configure** tab and authorize **YUNZII AL68 (fholmer)**.
   - Your wireless & battery keycodes appear under **Special → Custom** (`USB`, `BT 1`, `BT 2`, `BT 3`, `2.4G`, `BATT`).
   - Clicking the top-right knob configures press & CCW/CW rotation per layer.
   - The **Lighting** tab controls brightness, effect (all 34 modes), speed, and color.

---

## Home Assistant Integration (HACS Custom Integration + Ubuntu Desktop Bridge)

No YAML editing or MQTT broker required! This repository is directly **HACS-installable** ([`custom_components/yunzii_al68/`](custom_components/yunzii_al68/)) and pairs with the lightweight [`ha_bridge/`](ha_bridge/) daemon on your Ubuntu Desktop over Home Assistant's built-in WebSocket API:

- **Native F13–F24 Device Automation Triggers (USB, 2.4 GHz, AND Bluetooth):**
  - Map `F13`–`F24` to any key or rotary dial layer in [vial.rocks](https://vial.rocks).
  - In Home Assistant **Settings → Automations → Add Trigger → Device → YUNZII AL68**, pick **`F13 pressed`** through **`F24 pressed`** (or **`Any F13-F24 key pressed`**) directly from the dropdown to control lights, scenes, or your Denon AVR!
- **Native Backlight Light Entity (`light.yunzii_al68_backlight`, over USB Raw HID `0xD0`, Vial-safe):**
  - On/Off, Brightness slider, HS Color wheel, and all 50 RGB Matrix effects directly in Home Assistant dashboards.
- **Native LED Notification Action (`yunzii_al68.notify`):**
  - Flash the indicator bar, number row, or full keyboard in any RGB color from HA automations (with full UI selectors).
- **Live Device Sensors:**
  - `sensor.yunzii_al68_battery` (`%`), `sensor.yunzii_al68_connection_mode`, `sensor.yunzii_al68_active_layer`, `sensor.yunzii_al68_last_key_pressed`
  - `binary_sensor.yunzii_al68_desktop_bridge`, `binary_sensor.yunzii_al68_usb_connected`, `binary_sensor.yunzii_al68_caps_lock`, `binary_sensor.yunzii_al68_caps_word`

### Setup Steps
1. **Flash Vial firmware** (`build/yunzii_al68_vial.bin`, includes `0xD0` Home Assistant Raw HID):
   ```bash
   dfu-util -a 2 -d 1EAF:0003 -D build/yunzii_al68_vial.bin
   ```
2. **Install the Home Assistant Custom Integration:**
   - Copy `custom_components/yunzii_al68` into `<HA config>/custom_components/` (or add this GitHub repo as a custom Integration repository in **HACS**) and restart Home Assistant.
   - Go to **Settings → Devices & Services → Add Integration → YUNZII AL68 Keyboard**.
3. **Install & start the Ubuntu Desktop bridge:**
   ```bash
   ./ha_bridge/install.sh
   ```
   Edit `~/.config/al68-ha-bridge/config.yaml` with your Home Assistant URL and a Long-Lived Access Token, then run:
   ```bash
   systemctl --user enable --now al68-ha-bridge.service
   ```
4. **Build automations in HA UI:** Map `F13`–`F24` on your keys or rotary dial in [vial.rocks](https://vial.rocks), then choose **Device → YUNZII AL68 → F13 pressed .. F24 pressed** as triggers in Home Assistant!

---

## Repository Structure

```text
/srv/GIT/yunzii-al68-qmk/
├── qmk.json                                     # QMK Userspace target manifest
├── Makefile                                     # verify, build, flash, clean targets
├── keyboards/yunzii/al68/keymaps/via/
│   ├── rules.mk                                 # VIA, Encoder Map, Caps Word
│   ├── config.h                                 # 4 layers, 2 KB EEPROM, 34 RGB Matrix effects
│   └── keymap.c                                 # Win/Mac layers, encoder map, Caps Lock/Word LED
├── via/
│   └── yunzii_al68_via.json                     # VIA V3 definition synced 1:1 with firmware
├── scripts/
│   └── verify_via_json.py                       # Automated sync checker (VID/PID, layout, keycodes, RGB)
└── .github/workflows/
    └── build_binaries.yml                       # GitHub Actions CI build against fholmer/qmk_firmware@yunzii
```
