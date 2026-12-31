"""7-segment LED clock renderer for the YUNZII AL68 65% keyboard."""

from __future__ import annotations

from datetime import datetime

# Classic 3x5 7-segment digit font (row 0 = top, row 4 = bottom)
FONT_3X5: dict[str, tuple[str, ...]] = {
    "0": ("###", "#.#", "#.#", "#.#", "###"),
    "1": ("..#", "..#", "..#", "..#", "..#"),
    "2": ("###", "..#", "###", "#..", "###"),
    "3": ("###", "..#", "###", "..#", "###"),
    "4": ("#.#", "#.#", "###", "..#", "..#"),
    "5": ("###", "#..", "###", "..#", "###"),
    "6": ("###", "#..", "###", "#.#", "###"),
    "7": ("###", "..#", "..#", "..#", "..#"),
    "8": ("###", "#.#", "###", "#.#", "###"),
    "9": ("###", "#.#", "###", "..#", "###"),
    ":": ("...", ".#.", "...", ".#.", "..."),
    " ": ("...", "...", "...", "...", "..."),
}

# Two complete 3x5 physical LED grids on the AL68 with ZERO spacebar gap:
# Left digit: Esc/1/2 down to LCtrl/Win/Alt (x = 0..48)
PAIR_LEFT_GRID: tuple[tuple[int, int, int], ...] = (
    (54, 55, 56),  # Esc,   1,   2
    (53, 52, 51),  # Tab,   Q,   W
    (25, 26, 27),  # Caps,  A,   S
    (24, 20, 19),  # LShft, Z,   X
    (23, 22, 21),  # LCtrl, Win, Alt
)

# Right digit: 0/-/= down to Fn/RCtrl/Left (x = 150..201 — every row aligns cleanly)
PAIR_RIGHT_GRID: tuple[tuple[int, int, int], ...] = (
    (64, 65, 66),  # 0,  -,   =
    (43, 42, 41),  # P,  [,   ]
    (35, 36, 37),  # ;,  ',   Enter
    (12, 11, 10),  # .,  /,   RShift
    (1, 2, 5),     # Fn, RCt, Left
)

# Center colon LEDs (used for pair & static modes)
CENTER_COLON_LEDS: list[int] = [47, 16]  # Y (row 1), B (row 3)

# Full 5x15 physical LED grid for scrolling marquee & 4-digit static layouts.
# None indicates physical gaps (rotary knob at [0,14], spacebar gaps on row 4).
GRID_5X15: tuple[tuple[int | None, ...], ...] = (
    # Row 0: Esc  1   2   3   4   5   6   7   8   9   0   -   =  Bsp (knob)
    (54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, None),
    # Row 1: Tab  Q   W   E   R   T   Y   U   I   O   P   [   ]   \   Del
    (53, 52, 51, 50, 49, 48, 47, 46, 45, 44, 43, 42, 41, 40, 39),
    # Row 2: Cap  A   S   D   F   G   H   J   K   L   ;   '  Ent Ent  PgU
    (25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 37, 38),
    # Row 3: LSh LSh  Z   X   C   V   B   N   M   ,   .   /  RSh Up   PgD
    (24, 24, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8),
    # Row 4: LCt Win Alt  -   -  Spc Spc  -   -   -  Fn  RCt Lft Dn   Rgt
    (23, 22, 21, None, None, 0, 0, None, None, None, 1, 2, 5, 6, 7),
)

CLOCK_STYLES: tuple[str, ...] = ("pair", "scroll", "static")


def format_time_str(time_override: str | None = None, *, format_12h: bool = False) -> str:
    """Return a clean 'HH:MM' string from an optional override or local system clock."""
    if time_override:
        cleaned = time_override.strip()
        parts = cleaned.split(":")
        if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
            hh = int(parts[0]) % 24
            mm = int(parts[1]) % 60
            if format_12h:
                hh = hh % 12 or 12
            return f"{hh:02d}:{mm:02d}"
        digits = "".join(ch for ch in cleaned if ch.isdigit())
        if len(digits) >= 4:
            return f"{digits[:2]}:{digits[2:4]}"
        raise ValueError(f"Invalid time format {time_override!r}; expected 'HH:MM'")

    now = datetime.now()
    hh = now.hour % 12 or 12 if format_12h else now.hour
    return f"{hh:02d}:{now.minute:02d}"


def _render_digit_on_grid(digit: str, grid: tuple[tuple[int, int, int], ...]) -> list[int]:
    glyph = FONT_3X5.get(digit, FONT_3X5[" "])
    leds: list[int] = []
    for r in range(5):
        for c in range(3):
            if glyph[r][c] == "#":
                leds.append(grid[r][c])
    return leds


def render_pair_digits(two_digits: str) -> list[int]:
    """Render two 3x5 7-segment digits onto the AL68's left and right full 5-row zones."""
    text = (two_digits + "  ")[:2]
    leds = _render_digit_on_grid(text[0], PAIR_LEFT_GRID)
    leds.extend(_render_digit_on_grid(text[1], PAIR_RIGHT_GRID))
    return leds


def build_scroll_canvas(time_str: str) -> tuple[list[list[str]], int]:
    """Build a 5-row marquee canvas where each cell is '.', 'h' (hour), 'c' (colon), or 'm' (min)."""
    # Layout: [pad 15 cols] H1(3) gap(1) H2(3) gap(1) :(1) gap(1) M1(3) gap(1) M2(3) [pad 2 cols]
    hh, mm = time_str.split(":", 1)
    chars: list[tuple[str, str]] = [
        (hh[0], "h"),
        (hh[1], "h"),
        (":", "c"),
        (mm[0], "m"),
        (mm[1], "m"),
    ]
    rows: list[list[str]] = [["."] * 15 for _ in range(5)]
    for idx, (ch, tag) in enumerate(chars):
        glyph = FONT_3X5.get(ch, FONT_3X5[" "])
        cols = (1,) if ch == ":" else (0, 1, 2)
        for r in range(5):
            for c in cols:
                rows[r].append(tag if glyph[r][c] == "#" else ".")
        if idx < len(chars) - 1:
            for r in range(5):
                rows[r].append(".")
    for r in range(5):
        rows[r].extend(["."] * 4)
    return rows, len(rows[0])


def sample_canvas_frame(
    canvas: list[list[str]], offset: int
) -> tuple[list[int], list[int], list[int]]:
    """Sample a 15-column window starting at `offset` into (hour_leds, colon_leds, minute_leds)."""
    width = len(canvas[0])
    hour_leds: list[int] = []
    colon_leds: list[int] = []
    minute_leds: list[int] = []
    seen: set[int] = set()

    for r in range(5):
        for c in range(15):
            led = GRID_5X15[r][c]
            if led is None or led in seen:
                continue
            src_c = (offset + c) % width
            tag = canvas[r][src_c]
            if tag == "h":
                seen.add(led)
                hour_leds.append(led)
            elif tag == "c":
                seen.add(led)
                colon_leds.append(led)
            elif tag == "m":
                seen.add(led)
                minute_leds.append(led)

    return hour_leds, colon_leds, minute_leds


def render_static_frame(time_str: str) -> tuple[list[int], list[int], list[int]]:
    """Render all 4 digits HH:MM simultaneously across the 15-column AL68 grid."""
    hh, mm = time_str.split(":", 1)
    # Placements (col start): H1=0..2, H2=4..6, colon=7, M1=8..10, M2=12..14
    placements = [
        (hh[0], 0, "h"),
        (hh[1], 4, "h"),
        (mm[0], 8, "m"),
        (mm[1], 12, "m"),
    ]
    hour_leds: list[int] = []
    minute_leds: list[int] = []
    seen: set[int] = set()

    for ch, col_start, tag in placements:
        glyph = FONT_3X5.get(ch, FONT_3X5[" "])
        for r in range(5):
            for c in range(3):
                if glyph[r][c] != "#":
                    continue
                col = col_start + c
                if col >= 15:
                    continue
                led = GRID_5X15[r][col]
                if led is None or led in seen:
                    continue
                seen.add(led)
                if tag == "h":
                    hour_leds.append(led)
                else:
                    minute_leds.append(led)

    colon_leds = [led for led in (46, 15) if led not in seen]  # U (row 1, col 7), N (row 3, col 7)
    return hour_leds, colon_leds, minute_leds
