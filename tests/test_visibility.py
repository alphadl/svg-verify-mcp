"""Required-object probes, including exact reference matches behind opaque art."""
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from svg_verify import charts
from svg_verify.render import RenderError, render, version
from svg_verify.repair import run_reference
from svg_verify.targets import prepare
from svg_verify.visibility import run_visibility


def page(body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">'
            f'{body}</svg>').encode()


LABEL = '<text id="price" x="30" y="30">75%</text>'
BAR = '<rect id="bar" x="30" y="40" width="20" height="20" fill="#09375f"/>'
COVER = '<rect width="120" height="80" fill="white"/>'


class VisibilityTests(unittest.TestCase):
    def test_invalid_svg_and_request(self):
        self.assertEqual(run_visibility(b"<html/>", ["a"])["status"], "failed")
        for ids in ([], ["bad id"], ["x", "x"], "x", [None]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                run_visibility(page(BAR), ids)

    @patch("svg_verify.visibility.render", side_effect=AssertionError("Unexpected render"))
    def test_missing_unsupported_and_over_budget(self, _):
        for svg, ids in [
                (page(BAR), ["absent"]),
                (page(BAR), [str(i) for i in range(33)]),
                (page(BAR).replace(b'120', b'4096').replace(b'80', b'4096'), list("abcde")),
                (page('<defs><clipPath id="crop"><rect width="40" height="80"/></clipPath></defs>'
                      '<g clip-path="url(#crop)">' + BAR + '</g>'), ["bar"]),
                (page(LABEL + '<use href="#price" x="10"/>'), ["price"]),
                (page('<text id="price">75<tspan display="none">%</tspan></text>'), ["price"])]:
            with self.subTest(svg=svg, ids=ids):
                r = run_visibility(svg, ids)
                self.assertEqual(r["status"], "needs_review")
                self.assertTrue(r["reasons"])

    @patch("svg_verify.visibility.version", return_value="test")
    @patch("svg_verify.visibility.render", side_effect=RenderError("backend failed"))
    def test_missing_renderer_never_passes(self, *_):
        result = run_visibility(page(BAR), ["bar"])
        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(result["measurements"][0]["status"], "needs_review")

    def test_cross_requires_both_renderers(self):
        blank = Image.new("RGBA", (120, 80))
        painted = blank.copy()
        painted.paste((0, 0, 0, 255), (30, 40, 50, 60))
        with patch("svg_verify.visibility.version", return_value="test"), patch(
                "svg_verify.visibility.render",
                side_effect=[painted, blank, painted, painted, painted, painted]):
            result = run_visibility(page(BAR), ["bar"])
        self.assertEqual(result["status"], "needs_review")
        engines = result["measurements"][0]["engines"]
        self.assertEqual(engines["inkscape"]["status"], "ready")
        self.assertEqual(engines["librsvg"]["status"], "needs_review")


class NativeVisibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            version("inkscape")
            version("librsvg")
        except RenderError:
            raise unittest.SkipTest("Both renderers required")

    def test_inline_runs_keep_their_advance(self):
        source = page('<text x="20" y="30"><tspan>ABC</tspan><tspan id="price">75%</tspan></text>')
        r = run_visibility(source, ["price"])
        self.assertEqual(r["status"], "ready", r)

    def test_hidden_parts_of_a_label(self):
        for body in ('<style>.hidden{display:none}</style><text id="price" x="20" y="30">'
                     '75<tspan class="hidden">%</tspan></text>',
                     '<text id="price" x="20" y="30">75<tspan x="150">%</tspan></text>',
                     '<text id="price" x="20" y="30">75<title>%</title></text>'):
            self.assertEqual(run_visibility(page(body), ["price"])["status"], "needs_review")

    def test_actual_contribution_is_local_to_each_id(self):
        source = page(COVER + LABEL + BAR + '<rect x="30" y="40" width="10" height="20" fill="white"/>')
        result = run_visibility(source, ["price", "bar"])
        label, bar = result["measurements"]
        self.assertEqual(label["status"], "ready", label)
        self.assertEqual(bar["status"], "needs_review", bar)
        for engine in ("inkscape", "librsvg"):
            self.assertEqual(bar["engines"][engine]["visible_pixels"], 200)
            self.assertEqual(bar["engines"][engine]["coverage"], .5)

    def test_identical_white_text_depends_on_its_local_background(self):
        white = LABEL.replace('<text ', '<text fill="white" ')
        for background, status in (("white", "needs_review"), ("black", "ready")):
            source = page(COVER.replace("white", background) + white)
            r = run_visibility(source, ["price"])
            self.assertEqual(r["status"], status, r)

    def test_white_matte_low_contrast_and_page_crop(self):
        for body in (BAR.replace("#09375f", "#ffffff"), BAR.replace("#09375f", "#f3f3f3"),
                     BAR.replace('x="30"', 'x="-8"')):
            result = run_visibility(page(body), ["bar"], cross=False)
            self.assertEqual(result["status"], "needs_review", result)
            self.assertEqual(set(result["engines"]), {"inkscape"})

    def test_exact_delivery_still_requires_visible_label(self):
        source = page(LABEL + COVER + '<rect x="10" y="50" width="10" height="10" fill="red"/>')
        ref = BytesIO()
        image = Image.new("RGB", (120, 80), "white")
        image.paste("red", (10, 50, 20, 60))
        image.save(ref, "PNG")
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "proof"
            result = run_reference(source, ref.getvalue(), operation="deliver", max_mae=0,
                                   chart={"labels": {"price": "75%"}}, out=output)
            self.assertTrue(all(e["before"]["abs_error"] == 0 for e in result["engines"].values()))
            self.assertEqual(result["chart"]["visibility"]["status"], "needs_review")
            self.assertIn("price", result["reasons"][0])
            self.assertIn("isolated ink pixels", (output / "report.html").read_text(encoding="utf-8"))
            self.assertFalse(result["deliverable"] or result["export_verified"])
            self.assertFalse((output / "candidate.svg").exists())

    def test_post_edit_occlusion_is_a_contract_regression(self):
        contract = dict(bars={"bar": 20}, zero_y=60, pixels_per_unit=1)

        def analyze(data):
            _, found = prepare(data, cross=True)
            frames = {engine: render(data, 120, 80, engine) for engine in ("inkscape", "librsvg")}
            return charts.analyze(data, found["targets"], contract, frames=frames)

        before, after = analyze(page(BAR)), analyze(page(BAR + COVER))
        self.assertEqual(before["status"], "pass", before)
        self.assertEqual(after["status"], "review", after)
        self.assertIn("contract_visibility", charts.regressions(before, after))
