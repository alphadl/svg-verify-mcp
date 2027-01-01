"""Font-independent proposal tests and native renderer visibility controls."""
from __future__ import annotations

import shutil
import unittest

from PIL import Image, ImageChops, ImageDraw

from svg_verify import guard, layout
from svg_verify.model import parse, SVGError
from svg_verify.reference import rgb
from svg_verify.render import render
from svg_verify.targets import prepare


HEADER = b'<svg xmlns="http://www.w3.org/2000/svg" width="150" height="80">'
LABEL = b'<text id="label" x="30" y="39" fill="black" font-size="16">H</text>'
DATA = HEADER + LABEL + b'</svg>'
ROW = dict(index=1, kind="text", id="label", box=[29, 25, 43, 40])


def letter(dx=0, dy=0):
    image = Image.new("RGB", (150, 80), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((30+dx, 26+dy, 32+dx, 38+dy), "black")
    draw.rectangle((39+dx, 26+dy, 41+dx, 38+dy), "black")
    draw.rectangle((33+dx, 31+dy, 38+dx, 33+dy), "black")
    return image


class LayoutTests(unittest.TestCase):
    def test_parent_coordinates_and_original_transform(self):
        text = LABEL.replace(b'id="label"', b'id="label" transform="scale(0.5)"')
        data = HEADER + b'<g transform="scale(2)">' + text + b'</g></svg>'
        [move] = layout.propose(data, letter(6, -8), letter(), [dict(ROW, index=2)])
        self.assertEqual(move["value"], "translate(3 -4) scale(0.5)")
        self.assertEqual(move["box"], [29, 17, 49, 40])
        self.assertEqual(move["attr"], "transform")
        self.assertEqual(move["kind"], "text")
        self.assertFalse(move["advisory"])

    def test_moving_an_exact_pixel_is_advisory_only(self):
        image = letter(4, 0)
        image.putpixel((30, 27), (0, 0, 0))
        self.assertFalse(layout.propose(DATA, image, letter(), [ROW]))
        [suggestion] = layout.propose(DATA, image, letter(), [ROW], advisory=True)
        self.assertTrue(suggestion["advisory"])

    def test_hold_when_alignment_is_ambiguous_or_label_is_locked(self):
        before = letter()
        for goal in (before, letter(40), Image.new("RGB", before.size, "white"),
                     ImageChops.darker(letter(-16), letter(16))):
            self.assertFalse(layout.propose(DATA, goal, before, [ROW]))
        for markup in (LABEL + b'<use href="#label" x="70"/>',
                       LABEL.replace(b'fill="black"', b'visibility="hidden"'),
                       LABEL.replace(b'fill="black"', b'fill-opacity="0"'),
                       LABEL.replace(b'H</text>', b'<tspan>H</tspan></text>')):
            self.assertFalse(layout.propose(HEADER + markup + b'</svg>', letter(5), before, [ROW]))
        neighbor = dict(ROW, index=2, id="other", box=[45, 21, 60, 40])
        pair = HEADER + LABEL + b'<text id="other" x="45" y="39">X</text></svg>'
        self.assertFalse(layout.propose(pair, letter(5), before, [ROW, neighbor]))
        self.assertFalse(layout.propose(DATA, letter(4), before, [ROW], limit=0))

    @unittest.skipUnless(shutil.which("inkscape"), "Requires Inkscape")
    def test_native_label_and_opaque_cover(self):
        ref = DATA.replace(b'x="30"', b'x="36"')
        before = rgb(render(DATA,150,80))
        target = rgb(render(ref,150,80))
        _, found = prepare(DATA)
        [move] = layout.propose(DATA, target, before, found["targets"])
        self.assertEqual(move["value"], "translate(6 0)")
        candidate = guard.patch(DATA, [dict(move, old=None)])
        self.assertEqual(parse(candidate).texts(), ["H"])
        for engine in ("inkscape", "librsvg"):
            layout.verify_visible(candidate, [move], {engine: render(candidate,150,80,engine)})
            covered = candidate.replace(b'</svg>', b'<rect width="150" height="80" fill="white"/></svg>')
            with self.assertRaisesRegex(SVGError, "obscured"):
                layout.verify_visible(covered, [move], {engine: render(covered,150,80,engine)})
            invisible = candidate.replace(b'fill="black"', b'fill="white"')
            clipped = (HEADER + b'<defs><clipPath id="cut"><rect width="39" height="80"/>'
                       b'</clipPath></defs><g clip-path="url(#cut)">'
                       + LABEL.replace(b'x="30"', b'x="36"') + b'</g></svg>')
            for sample, index in ((invisible, 1), (clipped, 5)):
                frame = render(sample, 150, 80, engine)
                with self.assertRaisesRegex(SVGError, "clipped"):
                    layout.verify_visible(sample, [dict(move, index=index)], {engine: frame})
