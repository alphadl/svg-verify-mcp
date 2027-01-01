from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch
import json
import shutil
import sys

from PIL import Image
from svg_verify import svg_targets
from svg_verify.cli import demo
from svg_verify.core import check, difference, run
from svg_verify.model import parse, sha
from svg_verify.render import RenderError

SAMPLE=Path(__file__).resolve().parents[1]/"examples"/"bolts.svg"
BOX=[226,46,254,74]


def svg(body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">'+body+'</svg>').encode()


class InputTests(TestCase):
    def test_invalid_or_dynamic_inputs(self):
        for bad in [b"",b"<html/>",b"<svg>",b"<!DOCTYPE svg>"+svg(""),
                    svg('<rect id="t"/><path id="t"/>'),
                    svg('<g id="x"><use href="#x"/></g>'),
                    svg('<rect fill="url(#missing)"/>'),
                    svg('<use href="external.svg#id"/>'),
                    svg('<script/>'),svg('<image href="file:///file"/>'),
                    svg('<style>@import "x"</style>'),svg('<g onload="alert(1)"/>'),
                    svg('<rect style="fill:url(http://example.org/x)"/>'),
                    svg('<foreignObject/>'),svg('<animate/>'),svg('<g xml:base="file:///"/>'),
                    svg('<rect/>').replace(b'width="100"',b'width="1e100"')]:
            with self.subTest(bad=bad):
                self.assertEqual(check(bad)["status"],"failed")

    def test_valid_non_css_metadata(self):
        self.assertEqual(check(svg('<text data-ocr="@user">Name</text>'))["status"],"ready")

    def test_invalid_box_and_non_text(self):
        for target,box in [("target",BOX),("missing",BOX),("target",[-1,0,30,50])]:
            with patch("svg_verify.core.export_plain") as fn:
                r=run(SAMPLE.read_bytes(),operation="probe",target=target,op="text",value="new",box=box)
                self.assertEqual(r["status"],"failed")
                fn.assert_not_called()

    def test_ambiguous_paint_is_refused(self):
        r=run(SAMPLE.read_bytes(),operation="probe",target="target",op="fill",value="#0000ff",box=BOX)
        self.assertEqual(r["status"],"failed")

    def test_missing_renderer_is_not_a_pass(self):
        with patch("svg_verify.core.export_plain",side_effect=RenderError("not found")):
            r=run(SAMPLE.read_bytes(),operation="export")
            self.assertEqual(r["status"],"needs_review")
            self.assertFalse(r["export_verified"])

    def test_alpha_and_rgb_with_exact_edges(self):
        a=Image.new("RGBA",(4,4),"white")
        b=a.copy()
        b.putpixel((1,1),(255,255,255,200))
        b.putpixel((2,2),(254,255,255,255))
        r,_=difference(a,b,(1,1,2,2))
        self.assertEqual((r["inside"],r["outside"]),(1,1))

    def test_bad_xml_text(self):
        r=run(svg('<text id="a">old</text>'),operation="probe",target="a",op="text",
              value="one\x01",box=[0,0,90,50])
        self.assertEqual(r["status"],"failed")

    def test_fixture_matches_bundled_copy(self):
        self.assertEqual(SAMPLE.read_bytes(),(SAMPLE.parents[1]/"svg_verify"/"bolts.svg").read_bytes())


@skipUnless(shutil.which("inkscape"), "requires Inkscape")
class IntegrationTests(TestCase):
    def test_visible_change_and_isolation(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"review"
            r=demo(path,False)
            self.assertEqual(r["status"],"ready")
            self.assertGreater(r["shared"]["engines"]["inkscape"]["outside"],0)
            good=r["isolated"]
            self.assertTrue(good["export_verified"])
            self.assertEqual(good["engines"]["inkscape"]["outside"],0)
            self.assertGreater(good["engines"]["inkscape"]["paint_pixels"],0)
            data=(path/"isolated"/"candidate.svg").read_bytes()
            self.assertEqual(good["candidate_sha256"],sha(data))
            self.assertEqual(parse(data).summary()["uses"],21)
            self.assertEqual(sha(SAMPLE.read_bytes()),good["input"]["sha256"])

    def test_target_bounds(self):
        r=svg_targets(SAMPLE)
        self.assertIn("target",[t["id"] for t in r["targets"]])

    def test_noop_wrong_reference_and_outside(self):
        a=svg('<rect width="20" height="20" fill="red"/>')
        b=a.replace(b'red',b'blue')
        for candidate,box,expect in [(a,[0,0,20,20],None),(b,[0,0,19,20],None),(b,[0,0,20,20],a)]:
            r=run(a,operation="verify",candidate=candidate,box=box,expect=expect)
            self.assertEqual(r["status"],"failed")
        self.assertEqual(run(a,operation="verify",candidate=b,box=[0,0,20,20],expect=b)["status"],"ready")

    def test_text_survives_and_overflow_rejected(self):
        r=run(svg('<text x="2" y="30" id="t">1</text>'),operation="probe",
              target="t",op="text",value="2",box=[0,0,50,50])
        self.assertEqual(r["status"],"ready",r)
        r=run(svg('<text x="80" y="32" font-size="20" id="t">1</text>'),operation="probe",
              target="t",op="text",value="12991",box=[75,0,100,48])
        self.assertNotEqual(r["status"],"ready")

    def test_css_override_fails_closed(self):
        a=svg('<style>rect[fill="#ff0000"] {fill:#0000ff}</style>'
              '<rect id="t" width="30" height="30" fill="#000000"/>')
        r=run(a,operation="probe",target="t",op="fill",value="#ff0000",box=[0,0,30,30])
        self.assertNotEqual(r["status"],"ready")

    def test_missing_id_and_dropped_text_on_export(self):
        a=svg('<text id="t" x="20" y="15">Label</text>')
        with patch("svg_verify.core.export_plain",return_value=svg('<path d="M1 1H10V30Z"/>')):
            r=run(a,operation="export")
            self.assertEqual(r["status"],"failed")
            self.assertFalse(r["export_verified"])
            self.assertEqual(r["lost_ids"],["t"])
