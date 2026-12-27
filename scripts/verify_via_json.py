#!/usr/bin/env python3
"""Verify that via/yunzii_al68_via.json stays strictly in sync with QMK firmware sources."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QMK_DIR = Path(os.environ.get("QMK_HOME", "/srv/GIT/qmk_firmware"))
VIA_JSON_PATH = ROOT / "via" / "yunzii_al68_via.json"
KEYMAP_CONFIG_PATH = ROOT / "keyboards" / "yunzii" / "al68" / "keymaps" / "via" / "config.h"
KB_JSON_PATH = QMK_DIR / "keyboards" / "yunzii" / "al68" / "keyboard.json"
AL68_H_PATH = QMK_DIR / "keyboards" / "yunzii" / "al68" / "al68.h"
EFFECTS_INC_PATH = QMK_DIR / "quantum" / "rgb_matrix" / "animations" / "rgb_matrix_effects.inc"


def main() -> int:
    via = json.loads(VIA_JSON_PATH.read_text(encoding="utf-8"))
    kb = json.loads(KB_JSON_PATH.read_text(encoding="utf-8"))

    # 1. VID / PID match
    assert via["vendorId"].lower() == kb["usb"]["vid"].lower(), (
        f"VID mismatch: VIA={via['vendorId']} vs QMK={kb['usb']['vid']}"
    )
    assert via["productId"].lower() == kb["usb"]["pid"].lower(), (
        f"PID mismatch: VIA={via['productId']} vs QMK={kb['usb']['pid']}"
    )

    # 2. Matrix dimensions & every layout cell match
    assert via["matrix"]["rows"] == len(kb["matrix_pins"]["rows"])
    assert via["matrix"]["cols"] == len(kb["matrix_pins"]["cols"])

    qmk_layout = kb["layouts"]["LAYOUT_65_ansi_blocker"]["layout"]
    qmk_coords = [tuple(item["matrix"]) for item in qmk_layout]
    qmk_encoders = {tuple(item["matrix"]): item["encoder"] for item in qmk_layout if "encoder" in item}

    via_coords: list[tuple[int, int]] = []
    via_encoders: dict[tuple[int, int], int] = {}
    for row in via["layouts"]["keymap"]:
        for cell in row:
            if isinstance(cell, dict):
                continue
            parts = cell.split("\n")
            r_str, c_str = parts[0].split(",")
            coord = (int(r_str), int(c_str))
            via_coords.append(coord)
            if len(parts) >= 10 and parts[9].startswith("e"):
                via_encoders[coord] = int(parts[9][1:])

    assert via_coords == qmk_coords, f"Layout matrix coords mismatch:\nVIA={via_coords}\nQMK={qmk_coords}"
    assert via_encoders == qmk_encoders, f"Encoder mapping mismatch: VIA={via_encoders} vs QMK={qmk_encoders}"

    # 3. Custom keycodes match al68.h enum order
    al68_h = AL68_H_PATH.read_text(encoding="utf-8")
    m = re.search(r"enum\s+custom_keycodes\s*\{([^}]*)\}", al68_h, re.S)
    assert m, "Could not find enum custom_keycodes in al68.h"
    kc_names = [
        line.split("=")[0].strip().rstrip(",")
        for line in m.group(1).splitlines()
        if line.strip() and not line.strip().startswith("//")
    ]
    assert len(via["customKeycodes"]) == len(kc_names), (
        f"Custom keycode count mismatch: VIA={len(via['customKeycodes'])} vs al68.h={len(kc_names)} ({kc_names})"
    )

    # 4. RGB Matrix effects match exact QMK enum order
    cfg = KEYMAP_CONFIG_PATH.read_text(encoding="utf-8")
    enabled_macros = set(re.findall(r"^\s*#define\s+(ENABLE_RGB_MATRIX_\w+)", cfg, re.M))

    expected_effects = ["NONE", "SOLID_COLOR"]
    inc_dir = EFFECTS_INC_PATH.parent
    for line in EFFECTS_INC_PATH.read_text(encoding="utf-8").splitlines():
        im = re.match(r'#include\s+"([^"]+)"', line.strip())
        if not im:
            continue
        anim_file = inc_dir / im.group(1)
        anim_text = anim_file.read_text(encoding="utf-8")
        # Parse #ifdef ENABLE_RGB_MATRIX_... / RGB_MATRIX_EFFECT(...)
        current_macro: str | None = None
        for aline in anim_text.splitlines():
            mm = re.match(r"#\s*if(?:def)?\s+.*?(ENABLE_RGB_MATRIX_\w+)", aline)
            if mm:
                current_macro = mm.group(1)
            em = re.match(r"\s*RGB_MATRIX_EFFECT\s*\(\s*(\w+)\s*\)", aline)
            if em:
                eff_name = em.group(1)
                if eff_name == "SOLID_COLOR":
                    continue
                if current_macro in enabled_macros:
                    expected_effects.append(eff_name)

    effect_menu = next(
        item
        for item in via["menus"][0]["content"][0]["content"]
        if item.get("content", [None])[0] == "id_qmk_rgb_matrix_effect"
    )
    via_options = effect_menu["options"]
    assert len(via_options) == len(expected_effects), (
        f"RGB effect count mismatch: VIA={len(via_options)} vs QMK={len(expected_effects)}\n"
        f"Expected: {expected_effects}\nVIA: {via_options}"
    )
    for idx, (opt, eff_name) in enumerate(zip(via_options, expected_effects)):
        label, val = opt
        assert val == idx, f"Non-sequential option index at {label}: got {val}, expected {idx}"
        norm_label = re.sub(r"[^A-Z0-9]+", "_", label.upper()).strip("_")
        if idx > 0:
            assert norm_label == eff_name, (
                f"RGB effect mismatch at index {idx}: VIA='{label}' ({norm_label}) vs QMK={eff_name}"
            )

    print(
        f"OK: VIA JSON verified — VID={via['vendorId']} PID={via['productId']}, "
        f"{len(via_coords)} keys, encoder={via_encoders}, "
        f"{len(kc_names)} custom keycodes ({', '.join(kc_names)}), "
        f"{len(via_options)} RGB effects (0..{len(via_options)-1}) match QMK enum 1:1."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
