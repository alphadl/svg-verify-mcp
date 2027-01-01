"""Missing strokes must be measurable, native, isolated and editable."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from svg_verify.geometry import propose
from svg_verify.guard import patch
from svg_verify.model import parse, SVG
from svg_verify.repair import run_reference
from svg_verify.render import RenderError, version


SOURCE = b'''<svg xmlns="http://www.w3.org/2000/svg" width="160" height="100">
<rect id="anchor" x="8" y="8" width="10" height="10" fill="#cc5500"/></svg>'''


def pair():
    before = Image.new("RGB", (160, 100), "white")
    before.paste("#cc5500", (8, 8, 18, 18))
    ref = before.copy()
    ref.paste("#174695", (40, 30, 120, 32))
    ref.paste("#444444", (130, 8, 131, 92))
    return ref, before


class GeometryTests(unittest.TestCase):
    def test_lines_in_root_coordinates(self):
        ref, before = pair()
        result = propose(SOURCE, ref, before, [])
        self.assertEqual({q["value"]["d"] for q in result}, {"M40 31H120", "M130.5 8V92"})
        self.assertEqual({tuple(q["box"]) for q in result}, {(40, 30, 120, 32), (130, 8, 131, 92)})
        self.assertTrue(all(q["attr"] == "insert" and q["kind"] == "path" for q in result))
        self.assertEqual(propose(SOURCE, ref, before, [], limit=1), result[:1])
        self.assertEqual(propose(SOURCE, ref, before, [], limit=0), [])
        scaled = SOURCE.replace(b'<svg ', b'<svg viewBox="1 2 80 50" ')
        paths = propose(scaled, ref, before, [])
        self.assertEqual({q["value"]["d"] for q in paths}, {"M21 17.5H61", "M66.25 6V48"})

    def test_faint_bands_fills_and_existing_lines_are_not_new_rules(self):
        ref, before = pair()
        self.assertFalse(propose(SOURCE, ref, ref, []))
        existing = before.copy()
        existing.paste("#174695", (40, 35, 120, 37))
        existing.paste("#444444", (128, 8, 129, 92))
        self.assertFalse(propose(SOURCE, ref, existing, []))
        for color, box in [("#efefef", (20, 40, 130, 42)), ("#222222", (20, 40, 130, 55)),
                           ("#222222", (20, 40, 28, 42))]:
            target = before.copy()
            target.paste(color, box)
            self.assertFalse(propose(SOURCE, target, before, []))

    def test_unknown_root_effects_and_css(self):
        ref, before = pair()
        for source in (SOURCE.replace(b"<svg ", b'<svg transform="scale(2)" '),
                       SOURCE.replace(b"</svg>", b"<style>path{stroke:red}</style></svg>")):
            self.assertFalse(propose(source, ref, before, []))

    def test_dual_renderer_recovery_and_protection(self):
        try:
            version("inkscape")
            version("librsvg")
        except RenderError:
            self.skipTest("requires both renderers")
        ref, _ = pair()
        image = BytesIO()
        ref.save(image, "PNG")
        with TemporaryDirectory() as temp:
            dest = Path(temp)/"rules"
            result = run_reference(SOURCE, image.getvalue(), out=dest)
            self.assertEqual(result["outcome"], "improved", result)
            self.assertEqual(len(result["edits"]), 2)
            final = (dest/"candidate.svg").read_bytes()
            doc = parse(final)
            self.assertEqual(doc.ids["anchor"].get("fill"), "#cc5500")
            self.assertEqual(len(list(doc.root.iter(SVG+"path"))), 2)
            restored = parse(patch(final, result["edits"], reverse=True))
            self.assertEqual(set(restored.ids), {"anchor"})
            self.assertEqual(len(restored.root), 1)
            for engine, evidence in result["engines"].items():
                self.assertEqual(evidence["after"]["abs_error"], 0)
                self.assertEqual(evidence["outside"], 0)
                self.assertEqual(evidence["export_drift"], 0)
                self.assertEqual(sorted(result["followup"]["changed_per_box"][engine]), [84, 160])
            locked = run_reference(SOURCE, image.getvalue(), protect=[[70, 26, 83, 33]])
            self.assertEqual([e["box"] for e in locked["edits"]], [[130, 8, 131, 92]])
