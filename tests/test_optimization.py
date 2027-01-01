import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

from svg_verify import svg_verify_optimization, svg_visibility
from svg_verify.optimization import run_optimization
from svg_verify.render import RenderError


SVG = b'''<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32">
<title id="caption">Order</title>
<rect id="box" x="5" y="5" width="20" height="18" aria-labelledby="caption"
 class="item" data-unit="USD" fill="#435566"/>
<text x="7" y="16">12</text></svg>'''


class AuditTest(unittest.TestCase):
    def setUp(self):
        for attr, value in (("render", Image.new("RGBA", (32, 32))),
                            ("version", "test"), ("version_extra", "test")):
            handle = patch("svg_verify.optimization." + attr, return_value=value)
            self.addCleanup(handle.stop)
            setattr(self, attr, handle.start())

    def test_preserve_implicit_contract(self):
        self.assertEqual(run_optimization(SVG, SVG)["status"], "ready")
        for a, b, key in [
            (b"Order", b"Total", "labels"), (b"12", b"21", "native_text"),
            (b"12", b"<tspan>12</tspan>", "text_runs"),
            (b' id="box"', b"", "ids"), (b"USD", b"RMB", "attributes"),
            (b"item", b"row", "classes"), (b'rect ', b'path ', "ids"),
            (b'width="32"', b'width="33"', "page"),
            (b'aria-labelledby="caption"', b'aria-labelledby="missing"', "aria_targets"),
        ]:
            with self.subTest(key=key):
                r = run_optimization(SVG, SVG.replace(a, b))
                self.assertEqual(r["status"], "needs_review")
                self.assertFalse(r["structural_checks"][key])
                self.assertTrue(all(e["changed"] == 0 for e in r["engines"].values()))

    def test_same_type_ids_swapped_and_invalid_paint(self):
        a = SVG.replace(b"</svg>", b'<rect id="other"/></svg>')
        b = a.replace(b'id="box"', b'id="temp"').replace(b'id="other"', b'id="box"').replace(b'id="temp"', b'id="other"')
        self.assertFalse(run_optimization(a, b)["structural_checks"]["id_order"])
        c = SVG.replace(b"#435566", b"url(#caption)")
        self.assertFalse(run_optimization(c, c)["structural_checks"]["target_types"])

    def test_reference_retargeted(self):
        a = SVG.replace(b"</svg>", b'<use href="#box"/></svg>')
        b = a.replace(b"#box", b"#caption")
        self.assertFalse(run_optimization(a, b)["structural_checks"]["links"])

    def test_unavailable_engine_cannot_pass(self):
        with patch("svg_verify.optimization.render_extra", side_effect=RenderError("missing")):
            r = run_optimization(SVG, SVG, four=True)
        self.assertEqual(r["status"], "needs_review")
        self.assertIn("error", r["engines"]["chromium"])
        with self.assertRaises(ValueError):
            run_optimization(SVG, SVG, four="false")

    def test_equal_within_engine_different_between_engines(self):
        with patch("svg_verify.optimization.render_extra", return_value=Image.new("RGBA", (32,32), "red")):
            r = run_optimization(SVG, SVG, four=True)
        self.assertEqual(r["status"], "ready")
        self.assertEqual(len(r["engines"]), 4)

    def test_invalid_input_stops_all_renderers(self):
        with patch("svg_verify.optimization.render_extra") as extra:
            r = run_optimization(SVG, SVG.replace(b"rect ", b"script "), four=True)
            self.assertEqual(r["status"], "failed")
            self.render.assert_not_called()
            extra.assert_not_called()

    def test_small_alpha_delta_requires_review(self):
        self.render.side_effect = [Image.new("RGBA", (32,32), (255,255,255,n)) for n in (0,1,0,0)]
        r = run_optimization(SVG, SVG)
        self.assertEqual(r["status"], "needs_review")
        self.assertEqual(r["engines"]["inkscape"]["changed"], 1024)
        self.assertEqual(r["engines"]["inkscape"]["over_16"], 0)


@unittest.skipUnless(shutil.which("inkscape"), "needs Inkscape")
class FileTest(unittest.TestCase):
    def test_reports(self):
        with tempfile.TemporaryDirectory() as folder:
            d = Path(folder)
            a, b = d / "a.svg", d / "b.svg"
            a.write_bytes(SVG)
            b.write_bytes(SVG.replace(b"USD", b"RMB"))
            r = svg_verify_optimization(a, b, out=d/"audit")
            self.assertEqual(r["status"], "needs_review")
            self.assertTrue(all(e["changed"] == 0 for e in r["engines"].values()))
            svg_visibility(a, ["box"], out=d/"visible")
            for name in ("audit", "visible"):
                self.assertTrue((d/name/"report.html").exists())
                self.assertTrue(json.loads((d/name/"report.json").read_text())["engines"])
                self.assertFalse((d/name/"candidate.svg").exists())
            self.assertEqual(a.read_bytes(), SVG)
