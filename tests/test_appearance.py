"""Appearance matching must preserve gradients and reject unsupported changes."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from svg_verify import appearance, guard
from svg_verify.model import parse
from svg_verify.reference import rgb
from svg_verify.render import render, version, RenderError
from svg_verify.repair import run_reference

GRADIENT = b'''<svg xmlns="http://www.w3.org/2000/svg" width="320" height="160">
<defs><linearGradient id="source">
<stop offset="0" stop-color="#176699"/>
<stop offset="1" stop-color="#117849"/>
</linearGradient></defs>
<rect id="card" x="32" y="40" width="120" height="60" fill="url(#source)"/>
</svg>'''


class AppearanceTests(unittest.TestCase):
    def test_background_and_exact_pixels_are_protected(self):
        current = np.full((24,24,3),255,dtype=np.uint8)
        trial, ref = current.copy(), current.copy()
        paint = np.array([20,120,60])
        current[2:22,2:22] = paint
        trial[2:22,2:22] = paint^128
        def fit():
            return appearance._fit(current,trial,ref,paint,paint^128)
        self.assertIsNone(fit())
        ref[2:22,2:22] = paint+15
        self.assertEqual(fit()[0],"#23874b")
        ref[3,5] = paint
        self.assertIsNone(fit())

    def test_shared_gradient_stop_not_selectable(self):
        source = GRADIENT.replace(b"</svg>",b'<rect x="167" width="120" height="60" fill="url(#source)"/></svg>')
        doc = parse(source)
        target = dict(index=5, kind="rect", id="card",box=[31,39,153,101])
        proposal = dict(index=3, attr="stop-color", value="#888888", score=2, id="s", reason="test",
                        appearance={"owner":5}, box=target["box"])
        self.assertFalse(guard.select(doc,[target],[proposal],[0,0,*doc.size],[],2))
        self.assertEqual(len(guard.select(parse(GRADIENT),[target],[proposal],[0,0,*doc.size],[],2)),1)

    def test_measured_stop_preserves_the_gradient(self):
        try:
            for engine in ("inkscape","librsvg"):
                version(engine)
        except RenderError:
            self.skipTest("Requires both renderers")
        ref = GRADIENT.replace(b"#176699",b"#2d77ac")
        stream = BytesIO()
        rgb(render(ref,320,160)).save(stream,"PNG")
        with TemporaryDirectory() as temp:
            dest = Path(temp)/"report"
            r = run_reference(GRADIENT,stream.getvalue(),out=dest)
            self.assertTrue(r["deliverable"],r["reasons"])
            self.assertEqual([e["attr"] for e in r["edits"]],["stop-color"])
            doc = parse((dest/"candidate.svg").read_bytes())
            self.assertEqual(doc.ids["card"].get("fill"),"url(#source)")
            self.assertEqual(len(doc.ids["source"]),2)
            self.assertTrue(r["followup"]["restored"])
            for e in r["engines"].values():
                self.assertEqual(0,e["outside"]+e["matched_regressions"]+e["near_regressions"])
