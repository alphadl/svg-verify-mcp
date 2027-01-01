"""Local solid color estimation with known masks and a real renderer."""
import json
import shutil
import unittest

from PIL import Image, ImageDraw
from lxml import etree as ET

from svg_verify.model import parse
from svg_verify.paints import propose
from svg_verify.reference import rgb
from svg_verify.render import render
from svg_verify.targets import prepare


def svg(markup):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="90" height="60">' +
            markup + '</svg>').encode()


RECT = '<rect id="one" x="8" y="8" width="20" height="20" fill="#f00"/>'
SOURCE = svg(RECT)
TARGET = dict(index=1, id="one", box=[7, 7, 29, 29])


def chip(color):
    image = Image.new("RGB", (90, 60), "white")
    ImageDraw.Draw(image).rectangle((8, 8, 27, 27), fill=color)
    return image


class PaintTest(unittest.TestCase):
    def test_flat_color_and_outlier(self):
        reference = chip("#00ac90")
        reference.putpixel((13, 16), (5, 42, 242))
        before = chip("red")
        choices = propose(SOURCE, reference, before, [TARGET])
        self.assertEqual(len(choices), 1)
        p = choices[0]
        self.assertEqual(p["attr"], "fill")
        self.assertEqual(p["value"], "#00ac90")
        self.assertEqual(p["box"], TARGET["box"])
        self.assertGreater(p["score"], 0)
        self.assertEqual(json.loads(json.dumps(p)), p)
        self.assertEqual(before.getpixel((13, 16)), (255, 0, 0))
        self.assertEqual(propose(SOURCE, reference, before, [TARGET], limit=0), [])

    def test_no_already_matching_paint_noise_or_erasure(self):
        before = chip("red")
        for ref in (before, chip("#fc0203"), chip("white")):
            self.assertEqual(propose(SOURCE, ref, before, [TARGET]), [])
        mixed = chip("blue")
        mixed.putpixel((19, 18), (255, 0, 0))
        self.assertEqual(propose(SOURCE, mixed, before, [TARGET]), [])
        with self.assertRaises(ValueError):
            propose(SOURCE, before.crop((0, 0, 12, 12)), before, [TARGET])

    def test_close_colors_constrain_the_estimate(self):
        # A noisy pixel is already almost the right shade of red. An
        # unconstrained median would push it far away from its reference.
        reference = chip("#a00000")
        reference.putpixel((12, 19), (252, 0, 0))
        q = propose(SOURCE, reference, chip("red"), [TARGET])[0]
        self.assertEqual(q["value"], "#ec0000")

    def test_protected_properties_and_references(self):
        for shape in [
            RECT + '<use href="#one" x="30"/>',
            RECT + '<style>rect {fill: red}</style>',
            RECT.replace('fill="#f00"', 'style="fill:red"'),
            RECT.replace('fill="#f00"', 'fill="#f00" opacity=".8"'),
            RECT.replace('fill="#f00"', 'fill="#f00" fill-opacity="0.5"'),
            RECT.replace('fill="#f00"', 'fill="url(#grad)"') +
                '<defs><linearGradient id="grad"/></defs>',
            '<text id="one" fill="red">42</text>',
        ]:
            with self.subTest(markup=shape):
                self.assertEqual(propose(svg(shape), chip("blue"), chip("red"), [TARGET]), [])
        large = dict(TARGET, box=[0, 0, 90, 60])
        self.assertEqual(propose(SOURCE, chip("blue"), chip("red"), [large]), [])

    def test_explicit_stroke_and_inherited_override(self):
        line = svg('<line id="one" x1="8" y1="18" x2="28" y2="18" stroke="red" stroke-width="20"/>')
        row = propose(line, chip("blue"), chip("red"), [TARGET])[0]
        self.assertEqual((row["attr"], row["value"]), ("stroke", "#0000ff"))
        group = svg('<g fill="rgb(255,0,0)">' + RECT.replace(' fill="#f00"', '') + '</g>')
        row = propose(group, chip("blue"), chip("red"), [dict(TARGET, index=2)])[0]
        self.assertEqual((row["index"], row["attr"], row["value"]), (2, "fill", "#0000ff"))

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    def test_one_leaf_can_be_repainted_without_touching_its_sibling(self):
        source = svg('<g fill="#f00"><circle cx="15" cy="15" r="10"/>'
                     '<circle cx="55" cy="15" r="10"/></g>')
        goal = source.replace(b'cx="15"', b'cx="15" fill="#0088cc"')
        _, found = prepare(source)
        def page(data):
            return rgb(render(data, 90, 60))
        proposals = propose(source, page(goal), page(source), found["targets"])
        self.assertEqual(len(proposals), 1)
        p = proposals[0]
        original = parse(source)
        list(original.root.iter())[p["index"]].set(p["attr"], p["value"])
        self.assertEqual(page(ET.tostring(original.root)).tobytes(), page(goal).tobytes())
