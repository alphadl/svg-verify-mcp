"""Block reflow controls for absolute text rows, relative tspans and withheld edits."""
import io
import unittest

from PIL import Image, ImageDraw

from svg_verify import multiline
from svg_verify.model import parse, SVGError
from svg_verify.reference import rgb
from svg_verify.render import render, version, RenderError
from svg_verify.targets import prepare


HEADER = b'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180">'
FOOTER = b'</svg>'
TEXT = (HEADER + b'<text x="40" y="60" id="a">A</text>'
        b'<text x="40" y="92" id="b">B</text>' + FOOTER)
ROWS = [dict(index=i, kind="text", id=k, text=k.upper(), box=[39,y-13,52,y+1])
        for i,k,y in ((1,"a",60),(2,"b",92))]
SPANS = (HEADER + b'<rect width="320" height="180" fill="#ffffff"/>'
         b'<text x="40" y="60" font-family="DejaVu Sans" font-size="16" fill="#163249">'
         b'<tspan id="top" x="40">A</tspan><tspan id="bottom" x="40" dy="32">B</tspan>'
         b'</text>' + FOOTER)
GOAL = SPANS.replace(b'dy="32"',b'dy="52"').replace(b'id="top" x="40"',b'id="top" x="62"')


def paper(y1=60, y2=92):
    image = Image.new("RGB", (320,180), "white")
    draw = ImageDraw.Draw(image)
    for y in (y1,y2):
        draw.rectangle((40,y-12,42,y-1),fill="black")
        draw.rectangle((48,y-12,50,y-1),fill="black")
        draw.rectangle((43,y-7,47,y-5),fill="black")
    return image


class ReflowTest(unittest.TestCase):
    def test_larger_leading_preserves_order_and_content(self):
        moves = multiline.propose(TEXT,paper(38,117),paper(),ROWS)
        self.assertEqual({e["value"] for e in moves},{"translate(0 -22)","translate(0 25)"})
        self.assertEqual({e["layout"]["line"] for e in moves},{1,2})
        self.assertTrue(all(e["layout"]["lines"]==2 for e in moves))
        self.assertEqual(multiline.unlocked(parse(TEXT),moves),{1,2})
        self.assertFalse(multiline.propose(TEXT,paper(),paper(),ROWS))
        self.assertFalse(multiline.propose(TEXT,paper(38,117),paper(),ROWS[:1]))

    def test_no_ambiguous_landing_or_crossing(self):
        goal = paper(60,109)
        goal.paste(paper(60,75).crop((39,62,52,76)),(39,62))
        self.assertFalse(multiline.propose(TEXT,goal,paper(),ROWS))
        # A row must not be allowed to move through another row.
        still = multiline._Option(0,0,0,0,False)
        crossing = multiline._Option(0,26,1000,1,False)
        self.assertEqual(multiline._sequence(ROWS,[[still,crossing],[still]]),[still,still])

    def test_unsafe_alignment_reported_only_as_advice(self):
        ref = paper(60,114)
        ref.putpixel((41,83),(0,0,0))
        self.assertFalse(multiline.propose(TEXT,ref,paper(),ROWS))
        q = multiline.propose(TEXT,ref,paper(),ROWS,advisory=True)
        self.assertTrue(q and q[0]["advisory"])

    def test_cursor_dependencies_and_inline_scripts(self):
        doc = parse(SPANS)
        self.assertTrue(multiline.valid(doc.ids["bottom"],"dy","50"))
        self.assertFalse(multiline.valid(doc.ids["bottom"],"dy","nan"))
        self.assertFalse(multiline.valid(doc.ids["bottom"],"dy","10em"))
        self.assertFalse(multiline.valid(doc.ids["bottom"],"x","50 51"))
        self.assertFalse(multiline.valid(doc.ids["bottom"],"opacity","1"))
        self.assertEqual(multiline.unlocked(doc,[dict(index=4,kind="tspan",attr="dy",value="50")]),
                         {2,4})
        doc.ids["top"].set("y","60")
        self.assertFalse(multiline.valid(doc.ids["top"],"y","40"))
        doc.ids["bottom"].set("baseline-shift","sub")
        self.assertFalse(multiline.valid(doc.ids["bottom"],"dy","50"))
        with self.assertRaises(SVGError):
            multiline.unlocked(doc,[dict(index=4,kind="tspan",attr="dy",value="50")])

    @staticmethod
    def _engines():
        try:
            for engine in ("inkscape","librsvg"):
                version(engine)
        except RenderError:
            raise unittest.SkipTest("Two renderers required")

    def test_measured_spans_and_visibility(self):
        self._engines()
        rows = prepare(SPANS)[1]["targets"]
        ref, before = (rgb(render(d,320,180)) for d in (GOAL,SPANS))
        fits = multiline.propose(SPANS,ref,before,rows)
        self.assertEqual({(q["attr"],q["value"]) for q in fits},{("dy","52"),("x","62")})
        self.assertFalse(multiline.propose(SPANS,ref,before,[r for r in rows if r["id"]!="top"]))
        frames = {k:render(GOAL,320,180,k) for k in ("inkscape","librsvg")}
        multiline.verify_visible(GOAL,fits,frames)
        hidden = GOAL.replace(FOOTER,b'<rect x="34" y="94" width="30" height="28" fill="white"/>'+FOOTER)
        covered = {k:render(hidden,320,180,k) for k in frames}
        with self.assertRaisesRegex(SVGError,"obscured"):
            multiline.verify_visible(hidden,fits,covered)

    def test_real_reflow_combines_absolute_and_relative_line_positions(self):
        from svg_verify.repair import run_reference
        from svg_verify.guard import patch
        self._engines()
        buf = io.BytesIO()
        rgb(render(GOAL,320,180)).save(buf,"PNG")
        result = run_reference(SPANS,buf.getvalue())
        self.assertTrue(result["deliverable"],result.get("reasons"))
        self.assertEqual({(e["kind"], e["attr"], e["value"]) for e in result["edits"]},
                         {("tspan","x","62"),("tspan","dy","52")})
        self.assertEqual(parse(patch(SPANS,result["edits"])).texts(), parse(SPANS).texts())
        self.assertTrue(result["followup"]["restored"])
        self.assertEqual(result["followup"]["outside"],0)
        for report in result["engines"].values():
            self.assertEqual(report["outside"]+report["export_drift"]+report["matched_regressions"],0)
        restricted = run_reference(SPANS,buf.getvalue(),protect=[[34,40,78,65]])
        self.assertEqual([e["attr"] for e in restricted["edits"]],["dy"])
