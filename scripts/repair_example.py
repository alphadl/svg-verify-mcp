"""Build the paired chart fixture with no font dependencies.

Run python -m scripts.repair_example from the repository root. The goal
is drawn first. Two deliberate edits produce the input to be repaired.
"""
from pathlib import Path

from svg_verify.render import render

ROOT = Path(__file__).resolve().parents[1]
NAVY = "#102739"
BLUE = "#114fcf"
MINT = "#29ad98"
ORANGE = "#f17a42"

# Original geometric lettering for an axis-aligned, hinting-independent
# fixture. Neither endpoint depends on a system font or font substitution.
GLYPHS = {
    "O": "M0 0H5V7H0ZM1 1V6H4V1Z",
    "R": "M0 0H5V4H4V5H5V7H4V5H3V4H1V7H0ZM1 1V3H4V1Z",
    "D": "M0 0H4V1H5V6H4V7H0ZM1 1V6H4V1Z",
    "E": "M0 0H5V1H1V3H4V4H1V6H5V7H0Z",
    "S": "M0 0H5V1H1V3H5V7H0V6H4V4H0Z",
    "0": "M0 0H5V7H0ZM1 1V6H4V1Z",
    "1": "M1 0H3V6H5V7H0V6H2V1H1Z",
    "2": "M0 0H5V4H1V6H5V7H0V3H4V1H0Z",
    "3": "M0 0H5V7H0V6H4V4H1V3H4V1H0Z",
    "4": "M0 0H1V3H4V0H5V7H4V4H0Z",
    "5": "M0 0H5V1H1V3H5V7H0V6H4V4H0Z",
    "6": "M0 0H5V1H1V3H5V7H0ZM1 4V6H4V4Z",
}


def chart():
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="320" viewBox="0 0 640 320">',
        '  <title>Orders from January to June in two sample years</title>',
        '  <desc>Mint bars show 2025. Blue bars with dark caps show 2026.</desc>',
    ]

    def rect(key, x, y, w, h, color):
        parts.append(f'  <rect id="{key}" x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>')

    def label(value, x, y, color, scale=2):
        parts.append(f'  <g transform="translate({x} {y}) scale({scale})" fill="{color}" fill-rule="evenodd">')
        for i, glyph in enumerate(value):
            parts.append(f'    <path transform="translate({7*i} 0)" d="{GLYPHS[glyph]}"/>')
        parts.append('  </g>')

    rect("page", 0, 0, 640, 320, "#ffffff")
    rect("header", 0, 0, 640, 58, NAVY)
    for i, height in enumerate((10, 18, 26)):
        rect(f"icon-{i}", 26 + 9*i, 42-height, 6, height, "#77dccc")
    label("ORDERS", 68, 18, "#ffffff", 3)
    for i, (year, color) in enumerate((("2025", MINT), ("2026", BLUE))):
        x = 413 + 112*i
        rect(f"key-{year}", x, 21, 16, 16, color)
        label(year, x+26, 22, "#ffffff")
    for i, (count, y) in enumerate((("150", 84), ("100", 144), ("50", 204), ("0", 264))):
        label(count, 58 - (7*len(count)-2)*2, y-6, "#617589")
        rect(f"guide-{i}", 72, y, 538, 2, "#c9d8e4" if i < 3 else NAVY)

    for i, (a, b) in enumerate(((44, 68), (64, 106), (83, 79), (76, 128), (98, 115), (122, 159))):
        month = f"{i+1:02d}"
        x = 116 + i*90
        rect(f"previous-{month}", x-29, 264-a, 26, a, MINT)
        rect(f"current-{month}", x+3, 264-b, 26, b, BLUE)
        rect(f"cap-{month}", x+3, 252-b, 26, 5, NAVY)
        label(month, x-12, 283, NAVY)
    return ("\n".join(parts) + "\n</svg>\n").encode()


def build(directory):
    clean = chart()
    damaged = []
    for line in clean.decode().splitlines(keepends=True):
        if 'id="current-04"' in line:
            line = line.replace(BLUE, ORANGE)
        if 'id="cap-06"' in line:
            line = line.replace('x="569"', 'x="575"')
        damaged.append(line)
    goal = render(clean, 640, 320).convert("RGB")
    goal.info.clear()
    goal.save(directory / "reference.png")
    (directory / "repair.svg").write_bytes("".join(damaged).encode())


if __name__ == "__main__":
    build(ROOT / "examples")
