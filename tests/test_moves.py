"""Behavior on known translations, ambiguous changes and independent instances."""
import shutil
import unittest

from lxml import etree as ET
from PIL import Image, ImageChops

from svg_verify.model import parse
from svg_verify.moves import propose
from svg_verify.render import render
from svg_verify.targets import prepare


BASE = b'<svg xmlns="http://www.w3.org/2000/svg" width="96" height="72">'
SHAPE = b'<rect id="box" x="30" y="30" width="12" height="12" fill="#206090"/>'
ART = BASE + SHAPE + b'</svg>'
TARGET = dict(kind="rect", index=1, id="box", box=[29, 29, 43, 43])


def drawing(dx=0, dy=0):
    image = Image.new("RGB", (96, 72), "white")
    image.paste("#206090", (30+dx, 30+dy, 42+dx, 42+dy))
    return image


class MoveTests(unittest.TestCase):
    def test_translation_and_region(self):
        [suggestion] = propose(ART, drawing(5, -3), drawing(), [TARGET])
        self.assertEqual(suggestion["value"], "translate(5 -3)")
        self.assertEqual(suggestion["box"], [29, 26, 48, 43])
        self.assertGreater(suggestion["score"], 0)

    def test_no_guess_for_match_missing_or_distant_target(self):
        for ref in (drawing(), drawing(30, 5), Image.new("RGB", (96, 72), "white")):
            self.assertEqual(propose(ART, ref, drawing(), [TARGET]), [])
        self.assertEqual(propose(ART, drawing(5, 0), drawing(), [TARGET], limit=0), [])

    def test_skip_referenced_geometry_or_native_text(self):
        shared = BASE + SHAPE + b'<use href="#box" x="31"/></svg>'
        self.assertEqual(propose(shared, drawing(4, 0), drawing(), [TARGET]), [])
        letter = dict(kind="text", id="label", index=2, box=[45, 32, 60, 42])
        target = BASE + SHAPE + b'<text id="label" x="45" y="42">15</text></svg>'
        self.assertEqual(propose(target, drawing(4, 0), drawing(), [TARGET, letter]), [])

    def test_preserve_prior_transform_and_respect_parent_space(self):
        node = SHAPE.replace(b'id="box"', b'id="box" transform="rotate(30)"')
        target = dict(TARGET, index=2)
        for parent, expected in [
            ("rotate(90)", "translate(2 -4) rotate(30)"),
            ("translate(25 0) scale(2 4)", "translate(2 0.5) rotate(30)"),
            ("matrix(1 0 0 1 35 10)", "translate(4 2) rotate(30)"),
            ("scale(0)", None),
            ("invalid", None),
        ]:
            source = BASE + b'<g transform="' + parent.encode() + b'">' + node + b'</g></svg>'
            rows = propose(source, drawing(4, 2), drawing(), [target])
            self.assertEqual([r["value"] for r in rows], [expected] if expected else [])

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    def test_instance_move_against_real_reference_on_scaled_view(self):
        data = BASE + b'''
        <defs><path id="mark" d="M0 0V16" stroke="black" stroke-width="4"/></defs>
        <rect width="96" height="72" fill="white"/>
        <g transform="translate(2 4)">
        <svg width="96" height="72" viewBox="0 0 192 144">
          <use href="#mark" x="48" y="60"/>
          <use href="#mark" x="80" y="60"/>
        </svg></g></svg>'''
        desired = data.replace(b'x="48" y="60"', b'x="48" y="44"')
        before = render(data, 96, 72).convert("RGB")
        ref = render(desired, 96, 72).convert("RGB")
        _, discovery = prepare(data)
        [action] = propose(data, ref, before, discovery["targets"])
        doc = parse(data)
        moved = list(doc.root.iter())[action["index"]]
        self.assertEqual(moved.get("x"), "48")
        self.assertEqual(action["attr"], "transform")
        moved.set("transform", action["value"])
        after = render(ET.tostring(doc.root), 96, 72).convert("RGB")
        self.assertIsNone(ImageChops.difference(after, ref).getbbox())
