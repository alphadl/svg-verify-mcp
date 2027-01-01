"""Open strokes, displacement controls and native, reversible recovery."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

from svg_verify import curves, guard
from svg_verify.model import parse
from svg_verify.reference import rgb
from svg_verify.render import render, version, RenderError
from svg_verify.repair import run_reference

SOURCE = b'''<svg xmlns="http://www.w3.org/2000/svg" width="360" height="260">
<rect id="anchor" x="12" y="222" width="5" height="7" fill="#ccdd00"/></svg>'''
WAVE = b'''<path stroke-width="3" stroke="#14365d" fill="none"
d="M30 90C70 40 110 40 150 90C190 140 230 140 270 90"/>'''


class CurveTests(unittest.TestCase):
    def test_path_subset(self):
        paint = {"stroke":"#14365d", "stroke-width":"2.1", "stroke-linecap":"butt",
                 "fill":"none", "d":"M10 20C30 60 70 50 90 15C110 5 122 14 130 18"}
        self.assertTrue(curves.validate(paint))
        self.assertTrue(curves.validate(dict(paint,d="M10 10L90 50")))
        for change in [{"stroke":"url(#paint)"}, {"extra":"test"}, {"fill":"#222222"},
                       {"stroke-width":"1e999"}, {"d":"M10 10L20 20Z"},
                       {"d":"M10 10C20 20 50 50 60 60L80 80"},
                       {"d":"M10 10C20 20 50 50 60 1e900"},
                       {"d":"M10 10"+"C20 20 30 30 40 40"*13}]:
            self.assertFalse(curves.validate(dict(paint,**change)))

    def test_no_fill_no_shift_no_glyph_fragments(self):
        page = Image.new("RGB",(360,260),"white")
        mark = page.copy()
        ImageDraw.Draw(mark).rectangle((100,90,150,120), fill="black")
        self.assertFalse(curves.propose(SOURCE,mark,page,[]))
        goal = page.copy()
        # A smooth diagonal of constant thickness.
        ImageDraw.Draw(goal).line((42,130,180,268), fill="#222222",width=3)
        earlier = page.copy()
        ImageDraw.Draw(earlier).line((42,122,180,260), fill="#222222",width=3)
        self.assertTrue(curves.propose(SOURCE,goal,page,[]))
        self.assertFalse(curves.propose(SOURCE,goal,earlier,[]))
        self.assertFalse(curves.propose(SOURCE,goal,page,[dict(kind="text",box=[45,130,174,214])]))
        self.assertFalse(curves.propose(SOURCE,goal,page,[],limit=0))

    def test_recover_wave_and_keep_outside_unchanged(self):
        try:
            version("inkscape")
            version("librsvg")
        except RenderError:
            self.skipTest("Requires Inkscape and librsvg")
        expected = SOURCE.replace(b"</svg>", WAVE+b"</svg>")
        ref = rgb(render(expected,360,260))
        buf = BytesIO()
        ref.save(buf,"PNG")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)/"result"
            report = run_reference(SOURCE, buf.getvalue(), out=folder)
            self.assertTrue(report["deliverable"],report["reasons"])
            [edit] = report["edits"]
            self.assertEqual(edit["attr"],"insert")
            self.assertGreaterEqual(edit["value"]["d"].count("C"),2)
            self.assertTrue(curves.validate(edit["value"]))
            for name, engine in report["engines"].items():
                self.assertLess(engine["after"]["abs_error"],.45*engine["before"]["abs_error"])
                for key in ("outside","near_regressions","matched_regressions","export_drift","reedit_drift"):
                    self.assertEqual(0,engine[key])
                self.assertGreater(report["followup"]["changed_per_box"][name][0],0)
            saved = (folder/"candidate.svg").read_bytes()
            self.assertEqual(parse(saved).ids[edit["id"]].get("fill"), "none")
            restored = guard.patch(saved,[edit],reverse=True)
            self.assertEqual(list(parse(restored).ids),["anchor"])
            held = run_reference(SOURCE,buf.getvalue(),protect=[[0,20,320,180]])
            self.assertFalse(held["edits"])
