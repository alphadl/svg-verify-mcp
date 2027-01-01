"""Cross-tool acceptance controls for structural repair with external facts."""
import io
from pathlib import Path
import tempfile
import unittest

from svg_verify.model import parse
from svg_verify.reference import rgb
from svg_verify.render import render, version, RenderError
from svg_verify.repair import run_reference

SOURCE = b"""<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200">
<rect width="320" height="200" fill="#ffffff"/>
<text id="title" x="30" y="39" font-size="16" font-family="DejaVu Sans" fill="#152e44">H</text>
<rect id="q1" x="70" y="106" width="26" height="54" fill="#144fcf"/>
<rect id="q2" x="150" y="68" width="26" height="92" fill="#144fcf"/>
<rect id="q3" x="230" y="87" width="26" height="73" fill="#144fcf"/>
</svg>"""
FACTS = {"labels":{"title":"H"}, "bars":{"q1":54,"q2":92,"q3":73}, "zero_y":160,"pixels_per_unit":1}


def png(source):
    buf = io.BytesIO()
    rgb(render(source, 320, 200)).save(buf, "PNG")
    return buf.getvalue()


class AdvancedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            version("inkscape")
            version("librsvg")
        except RenderError:
            raise unittest.SkipTest("Two renderers required")

    def test_repair_label_and_rule_while_preserving_values(self):
        goal = SOURCE.replace(b'x="30"', b'x="36"').replace(
            b'</svg>', b'<path d="M35 168H282" stroke="#1d395d" stroke-width="2"/></svg>')
        with tempfile.TemporaryDirectory() as root:
            dest = Path(root)/"proof"
            result = run_reference(SOURCE, png(goal), chart=FACTS, out=dest)
            self.assertTrue(result["deliverable"], result["reasons"])
            self.assertEqual({q["attr"] for q in result["edits"]}, {"insert","transform"})
            self.assertEqual(result["chart_after"]["status"], "pass")
            doc = parse((dest/"candidate.svg").read_bytes())
            self.assertEqual(doc.ids["title"].text, "H")
            self.assertEqual(doc.ids["title"].get("transform"), "translate(6 0)")
            for key in FACTS["bars"]:
                self.assertEqual(dict(parse(SOURCE).ids[key].attrib), dict(doc.ids[key].attrib))
            for engine in result["engines"].values():
                self.assertEqual(0, engine["outside"] + engine["matched_regressions"])
            self.assertTrue(result["followup"]["restored"])

    def test_matching_artwork_cannot_override_bad_facts(self):
        source = SOURCE.split(b"<text")[0] + b'<rect id="q1" x="70" y="106" width="26" height="54" fill="#144fcf"/></svg>'
        with tempfile.TemporaryDirectory() as root:
            dest = Path(root)/"proof"
            result = run_reference(source, png(source), chart=dict(FACTS, bars={"q1":22}),
                                   operation="deliver", max_mae=0, out=dest)
            self.assertTrue(all(v["before"]["abs_error"] == 0 for v in result["engines"].values()))
            self.assertEqual("review", result["chart"]["status"])
            self.assertFalse(result["deliverable"])
            self.assertFalse((dest/"candidate.svg").exists())
