"""A second edit must be observable, local and disposable."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from svg_verify import guard
from svg_verify.model import SVGError
from svg_verify.recheck import _trial, verify_followup


class FollowupTests(unittest.TestCase):
    def test_new_values_keep_existing_transform(self):
        change = _trial(dict(attr="transform", value="translate(-4 1) scale(2)", old="scale(2)"))
        self.assertEqual(change["value"], "translate(-2 0.5) scale(2)")
        self.assertEqual(change["old"], "translate(-4 1) scale(2)")
        for key in ("stroke", "fill"):
            e = _trial(dict(attr=key, old="#808080", value="#000000"))
            self.assertNotIn(e["value"], ("#000000", "#808080"))

    def test_every_box_both_engines_and_text(self):
        data = b'''<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">
        <rect width="4" height="4" fill="#222222"/>
        <rect x="10" width="4" height="4" fill="#222222"/></svg>'''
        edits = [dict(attr="fill", kind="rect", old=None, value="#222222",
                      box=[x,0,x+4,4], index=i+1) for i,x in enumerate([0,10])]
        original = Image.new("RGBA", (20,20), "#222222")
        targets = {"inkscape":original, "librsvg":original}
        ok = original.copy()
        ok.putpixel((1,1),(0,0,0,255))
        ok.putpixel((11,1),(0,0,0,255))
        mask = guard.mask_for(ok.size, [])
        with patch("svg_verify.recheck.render", return_value=ok):
            result = verify_followup(data, edits, targets, mask)
            self.assertEqual(result["changed_per_box"], {k:[1,1] for k in targets})
            with self.assertRaisesRegex(SVGError, "touched text"):
                verify_followup(data, edits, targets, guard.mask_for(ok.size, [[0,0,3,3]]))
        missing = ok.copy()
        missing.putpixel((11,1), original.getpixel((11,1)))
        escaped = ok.copy()
        escaped.putpixel((17,18), (34,34,34,254))
        for bad in (missing, escaped):
            with patch("svg_verify.recheck.render", side_effect=[ok, bad]), self.assertRaisesRegex(
                    SVGError, "librsvg"):
                verify_followup(data, edits, targets, mask)

    def test_report_shows_secondary_metric_regressions(self):
        from svg_verify.repair_report import _engine
        before = dict(mae=2, edge_mae=1, significant_pixels=80)
        after = dict(mae=1, edge_mae=1.1, significant_pixels=81)
        html = _engine("inkscape", dict(before=before, after=after))
        self.assertIn("Edge MAE increased", html)
        self.assertIn("More pixels exceed", html)
        self.assertNotIn("Review details", _engine("inkscape", dict(before=after, after=before)))

    def test_failure_withholds_candidate(self):
        from svg_verify.repair import svg_repair
        from svg_verify.render import version, RenderError
        try:
            for engine in ("inkscape", "librsvg"):
                version(engine)
        except RenderError:
            self.skipTest("Both renderers required")
        examples = Path(__file__).resolve().parents[1] / "examples"
        with TemporaryDirectory() as tmp, patch("svg_verify.recheck.verify_followup",
                                               side_effect=SVGError("failed probe")):
            out = Path(tmp)/"review"
            result = svg_repair(examples/"repair.svg", examples/"reference.png", out=out)
            self.assertEqual(result["outcome"], "withheld")
            self.assertIn("failed probe", result["reasons"])
            self.assertFalse(result["deliverable"])
            self.assertFalse((out/"candidate.svg").exists())
