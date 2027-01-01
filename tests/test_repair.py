"""Behavioral contracts for source-image repair and the delivery gate."""
from __future__ import annotations
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from svg_verify import guard
from svg_verify.cli import main
from svg_verify.model import parse, sha, SVGError
from svg_verify.reference import load_reference
from svg_verify.render import version, RenderError
from svg_verify.repair import run_reference, svg_deliver, svg_repair

ROOT=Path(__file__).resolve().parents[1]
DEMO=ROOT/"examples/repair.svg"
REF=ROOT/"examples/reference.png"
BASE=b'''<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60">
<!--preserve-me--><rect x="8" y="16" width="22" height="20" fill="#ffaa00"/>
<rect x="62" y="17" width="20" height="20" fill="#337755" id="right"/></svg>'''


def png(im):
    data=BytesIO()
    im.save(data,format="PNG")
    return data.getvalue()


def canvas(fill="#4466aa",other="#337755"):
    im=Image.new("RGB",(100,60),"white")
    im.paste(fill,(8,16,30,36))
    im.paste(other,(62,17,82,37))
    return png(im)


def available():
    try:
        version("librsvg")
        return bool(shutil.which("inkscape"))
    except RenderError:
        return False


class GuardTests(unittest.TestCase):
    def test_missing_text_instance_bounds_block_repair(self):
        src = BASE.replace(b"</svg>", b'<defs><text id="s">ABC</text></defs><use href="#s"/></svg>')
        with self.assertRaisesRegex(SVGError, "bounds for all text"):
            guard.text_boxes(parse(src), [])

    def test_visible_descendants_need_measured_bounds(self):
        cases = (
            b'<text visibility="hidden"><tspan visibility="visible">ABC</tspan></text>',
            b'<defs><text id="s">ABC</text></defs><g visibility="hidden">'
            b'<use style="visibility:visible" href="#s"/></g>',
        )
        for child in cases:
            with self.subTest(child=child), self.assertRaisesRegex(SVGError, "bounds for all text"):
                guard.text_boxes(parse(BASE.replace(b"</svg>", child+b"</svg>")), [])

    def test_text_in_rendered_resources_needs_instance_bounds(self):
        for kind, attr in (("marker","marker-end"), ("mask","mask"), ("clipPath","clip-path"),
                           ("pattern","fill")):
            resource = (f'<defs><text id="s">ABC</text><{kind} id="p">'
                        f'<use href="#s"/></{kind}></defs>').encode()
            ref = f'<path d="M0 0H100" style="{attr}:url(#p)"/>'.encode()
            unused = BASE.replace(b"</svg>", resource+b"</svg>")
            with self.subTest(kind=kind):
                self.assertEqual(guard.text_boxes(parse(unused), []), [])
                with self.assertRaisesRegex(SVGError, "bounds for all text"):
                    guard.text_boxes(parse(unused.replace(b"</svg>", ref+b"</svg>")), [])

    def test_measured_text_use_includes_its_box(self):
        data = BASE.replace(b"</svg>", b'<defs><text id="s">ABC</text></defs><use href="#s"/></svg>')
        doc = parse(data)
        target = dict(index=len(list(doc.root.iter()))-1, box=[1,2,10,20])
        self.assertEqual(guard.text_boxes(doc, [target]), [target["box"]])

    def test_explicit_alignment(self):
        ref=png(Image.new("RGB",(80,40),"red"))
        with self.assertRaises(SVGError):
            load_reference(ref,(80,80))
        img=load_reference(ref,(80,80),align="contain")
        self.assertEqual(img.getpixel((40,1)),(255,255,255))
        self.assertEqual(img.getpixel((40,40)),(255,0,0))

    def test_invalid_input_and_tolerance(self):
        with patch("svg_verify.repair.render") as draw:
            for r in [run_reference(b"not svg",canvas()),run_reference(BASE,b""),
                      run_reference(BASE, png(Image.new("RGB",(5,5))))]:
                self.assertNotEqual(r["status"],"ready")
                self.assertFalse(r["deliverable"])
            for val in (None,-1,True,256,float("nan"),float("inf")):
                with self.assertRaises(ValueError):
                    run_reference(BASE,canvas(),operation="deliver",max_mae=val)
            with self.assertRaises(ValueError):
                run_reference(BASE,canvas(),cross=False)
            draw.assert_not_called()

    def test_matching_pixels_text_and_alpha_are_locked(self):
        ref=Image.new("RGB",(12,10),"white")
        start=ref.convert("RGBA")
        start.paste("red",(2,2,7,6))
        end=ref.convert("RGBA")
        lock=guard.mask_for(ref.size,[])
        region=[dict(box=[1,1,8,7])]
        stats,data=guard.inspect(ref,start,end,region,lock)
        self.assertTrue(data[0]["passed"])
        end.putpixel((11,8),(255,255,255,128))
        self.assertEqual(guard.inspect(ref,start,end,region,lock)[0]["outside"],1)
        end.putpixel((7,4),(0,0,0,255))
        stats,data=guard.inspect(ref,start,end,region,lock)
        self.assertEqual(stats["matched_regressions"],1)
        self.assertFalse(data[0]["passed"])
        start.putpixel((7,4),(253,251,254,255))
        self.assertEqual(guard.inspect(ref,start,end,region,lock)[0]["near_regressions"],1)
        self.assertTrue(guard.inspect(ref,start,end,region,guard.mask_for(ref.size,[[3,3,4,4]]))[1][0]["text_touched"])

    def test_no_shared_or_unapproved_mutation(self):
        doc=parse(BASE)
        target=dict(index=1,id="sv",kind="rect",box=[7,15,31,37])
        for op,val in [("d","M0 0"),("transform","translate(3 5) scale(0)"),("fill","url(#foo)")]:
            proposal=dict(**target,attr=op,value=val,score=2000,reason="test")
            self.assertFalse(guard.select(doc,[target],[proposal],(0,0,100,60),[],1))


@unittest.skipUnless(available(),"requires both renderers")
class IntegrationTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)

    def test_full_repair_cli_and_gate(self):
        out=self.folder/"report"
        with redirect_stdout(StringIO()) as log:
            code=main(["repair",str(DEMO),"--reference",str(REF),"--out",str(out)])
        r=json.loads(log.getvalue())
        self.assertEqual(code,0,r)
        self.assertEqual(r,json.loads((out/"report.json").read_bytes()))
        self.assertEqual(r["outcome"],"improved")
        self.assertTrue(r["export_verified"] and r["reversible"])
        self.assertEqual(len(r["edits"]),2)
        self.assertEqual({x["attr"] for x in r["edits"]},{"fill","transform"})
        self.assertEqual(sha((out/"candidate.svg").read_bytes()),r["candidate_sha256"])
        self.assertEqual(r["source_sha256"],sha(DEMO.read_bytes()))
        for k in ("reference","before","after","heatmap","residual"):
            self.assertTrue((out/(k+".png")).is_file())
        for d in r["engines"].values():
            self.assertGreater(d["before"]["mae"],0)
            for field in ("outside","export_drift","reedit_drift","matched_regressions","near_regressions"):
                self.assertEqual(d[field],0)
            self.assertEqual(d["after"]["abs_error"],0)
        with self.assertRaises(FileExistsError):
            svg_repair(DEMO,REF,out=out)
        exact=svg_deliver(out/"candidate.svg",REF,max_mae=0,out=self.folder/"again")
        self.assertEqual(exact["outcome"],"matched")
        self.assertEqual(exact["candidate_sha256"],r["candidate_sha256"])

    def test_protection_and_over_limit(self):
        ref=canvas(other="#dd5577")
        result=run_reference(BASE,ref,protect=[[60,15,83,38]],out=self.folder/"proof")
        self.assertEqual(result["outcome"],"improved",result)
        self.assertEqual(len(result["edits"]),1)
        payload=(self.folder/"proof/candidate.svg").read_bytes()
        self.assertEqual(parse(payload).ids["right"].get("fill"),"#337755")
        self.assertIn(b"preserve-me",payload)
        fail=run_reference(BASE,ref,operation="deliver",max_mae=0,box=[1,1,38,48],out=self.folder/"held")
        self.assertEqual(fail["status"],"needs_review")
        self.assertIn('proposed_mae',fail)
        self.assertFalse((self.folder/"held/candidate.svg").exists())

    def test_no_copy_for_blocked_edit_or_export_failure(self):
        for key in ("blocked","drift"):
            with patch("svg_verify.guard.export_plain",return_value=BASE):
                r=run_reference(BASE,canvas(),protect=[[5,5,40,40]] if key=="blocked" else None,
                                out=self.folder/key)
                self.assertNotEqual(r["status"],"ready",r)
                self.assertFalse((self.folder/key/"candidate.svg").exists())
                self.assertTrue((self.folder/key/"report.html").is_file())

    def test_missing_engine_withholds(self):
        with patch("svg_verify.repair.render",side_effect=RenderError("Unavailable.")):
            r=svg_repair(DEMO,REF,out=self.folder/"missing")
        self.assertEqual(r["status"],"needs_review")
        self.assertIsNone(r["candidate"])

    def test_indirect_text_cannot_disappear_into_a_new_background(self):
        data=b'''<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100">
        <defs><text id="label" x="20" y="34" fill="#000000" font-size="20">ABC</text>
        <g id="wrapped"><use href="#label"/></g></defs>
        <rect x="10" y="10" width="75" height="35" fill="#ff0000"/><use href="#wrapped"/></svg>'''
        im=Image.new("RGB",(200,100),"white")
        im.paste("black",(10,10,85,45))
        r=run_reference(data,png(im),operation="deliver",max_mae=0)
        self.assertFalse(r["deliverable"],r)

    def test_repair_must_not_hide_visible_text_on_a_matching_background(self):
        start = (b'<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100">'
                 b'<rect x="10" y="10" width="75" height="35" fill="#ff0000"/>')
        text = b'<text visibility="visible" x="20" y="34" fill="#000000" font-size="20">ABC</text>'
        cases = {
            "inherited": b'<g visibility="hidden">'+text+b'</g>',
            "repeated": (b'<defs><pattern id="p" patternUnits="userSpaceOnUse" width="100" '
                         b'height="100">'+text+b'</pattern></defs>'
                         b'<rect x="10" y="10" width="75" height="35" fill="url(#p)"/>'),
        }
        im = Image.new("RGB",(200,100),"white")
        im.paste("black",(10,10,85,45))
        for key, child in cases.items():
            with self.subTest(key=key):
                out = self.folder/key
                r = run_reference(start+child+b'</svg>',png(im),operation="deliver",max_mae=0,out=out)
                self.assertEqual(r["status"], "needs_review", r)
                self.assertFalse(r["deliverable"])
                self.assertFalse((out/"candidate.svg").exists())

    def test_moving_a_shape_onto_a_matching_pin_is_blocked(self):
        data=b'''<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50">
        <rect id="pin" x="24" y="13" width="3" height="3" fill="#0000ff"/>
        <rect id="cover" x="10" y="10" width="10" height="10" fill="#0000ff"/></svg>'''
        im=Image.new("RGB",(100,50),"white")
        im.paste("blue",(22,10,32,20))
        r=run_reference(data,png(im),operation="deliver",max_mae=0)
        self.assertFalse(r["deliverable"],r)
