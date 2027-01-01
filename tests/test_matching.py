"""Registration controls for role, instance, edge and ambiguity handling."""
import io
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

from svg_verify import matching, moves
from svg_verify.model import parse
from svg_verify.reference import rgb
from svg_verify.render import RenderError, render, version
from svg_verify.repair import run_reference

HEADER = b'<svg xmlns="http://www.w3.org/2000/svg" width="220" height="140">'
SIGNAL = b'<rect id="signal" x="35" y="61" width="24" height="18" fill="#206090"/>'
SOURCE = HEADER + SIGNAL + b'</svg>'
MARK = dict(index=1, kind='rect', id='signal', box=[34,60,60,80])


def image(*offsets):
    result = Image.new("RGB", (220,140), "white")
    for x in offsets:
        result.paste("#206090",(35+x,61,59+x,79))
    return result


class MatchingTests(unittest.TestCase):
    def test_disjoint_match_and_missing_support(self):
        [q] = matching.propose(SOURCE,image(42),image(0),[MARK])
        self.assertEqual(q["value"], "translate(42 0)")
        self.assertEqual(q["box"], [34,60,102,80])
        self.assertEqual(q["match"]["role"], "signal")
        self.assertEqual(q["match"]["appearance"], 1)
        self.assertEqual(q["match"]["boundary"], 1)
        self.assertGreater(q["match"]["margin"], 0)
        for target in (image(), image(0), image(42,-31), image(80)):
            self.assertFalse(matching.propose(SOURCE,target,image(0),[MARK]))
        solid = image()
        solid.paste("#206090", (67,26,181,111))
        self.assertFalse(matching.propose(SOURCE,solid,image(0),[MARK]))
        self.assertFalse(matching.propose(SOURCE,image(42),image(0),[MARK],limit=0))

    def test_context_prohibits_crossing_a_peer_and_moving_shared_geometry(self):
        peer = SIGNAL.replace(b"signal", b"fellow").replace(b'x="35"', b'x="62"')
        sibling = dict(index=2,kind="rect",id="fellow",box=[61,60,87,80])
        # An aligned sibling is already correct. The first shape cannot jump it.
        self.assertFalse(matching.propose(HEADER+SIGNAL+peer+b'</svg>',image(27,54),
                                         image(0,27),[MARK,sibling]))
        shared = HEADER + SIGNAL + b'<use href="#signal" x="106"/></svg>'
        self.assertFalse(matching.propose(shared,image(42),image(0),[MARK]))
        for role in (b"legend",b"salesBars",b"horizontal-axis",b"annotation"):
            data = HEADER + b'<g id="' + role + b'">' + SIGNAL + b'</g></svg>'
            self.assertFalse(matching.propose(data,image(42),image(0),[dict(MARK,index=2)]))

    def test_position_annotation_works_under_scaled_groups(self):
        data = HEADER + b'<g transform="scale(2)">' + SIGNAL + b'</g></svg>'
        t = dict(MARK, index=2, box=[69,121,119,159])
        data = data.replace(b'height="140"', b'height="280"')
        before = image(0).resize((440,280),Image.Resampling.NEAREST).crop((0,0,220,280))
        target = image(3).resize((440,280),Image.Resampling.NEAREST).crop((0,0,220,280))
        proposals = moves.propose(data,target,before,[t])
        [p] = matching.annotate(data,target,before,[t],proposals)
        self.assertEqual(p['value'],'translate(3 0)')
        self.assertEqual(p['match']['dx'],6)
        self.assertEqual(p['match']['boundary'],1)
        self.assertNotIn('match',proposals[0])

    def test_fractional_contour_fit_and_text_protection(self):
        shifted = image(0)
        for x in (35,59):
            shifted.paste("#90b0c8",(x,61,x+1,79))
        [q] = matching.propose(SOURCE,shifted,image(0),[MARK])
        self.assertEqual(q["value"], "translate(0.5 0)")
        self.assertEqual(q["match"]["basis"], "source edge")
        label = dict(index=2,kind="text",id="name",box=[65,61,78,80])
        data = HEADER+SIGNAL+b'<text id="name" x="66" y="72">X</text></svg>'
        self.assertFalse(matching.propose(data,image(42),image(0),[MARK,label]))

    def test_shape_evidence_resolves_competing_paint(self):
        before = image(0)
        # A wedge and a full rectangle have the same paint and scale.
        # Only the wedge has the correct silhouette.
        def notch(page, x):
            ImageDraw.Draw(page).polygon([(x,61),(x+17,61),(x,76)],fill="white")
        notch(before,35)
        goal = image(-31,42)
        notch(goal,77)
        source = HEADER + b'<path id="signal" d="M35 78L54 61H59V79H35Z" fill="#206090"/></svg>'
        [q] = matching.propose(source,goal,before,[dict(MARK, kind="path")])
        self.assertEqual(q["value"],"translate(42 0)")

    def test_local_fallback_cannot_break_a_tie(self):
        try:
            version("inkscape")
            version("librsvg")
        except RenderError:
            self.skipTest("Two renderers required")
        data = (b'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="100">'
                b'<rect id="icon" x="40" y="40" width="6" height="6" fill="#206090"/></svg>')
        reference = Image.new("RGB",(120,100),"white")
        for x in (30,50):
            reference.paste("#206090",(x,40,x+6,46))
        ref = io.BytesIO()
        reference.save(ref,"PNG")
        result = run_reference(data,ref.getvalue())
        self.assertFalse(result["deliverable"])
        self.assertEqual(result["edits"],[])
        self.assertEqual(result["proposals_by_type"]["ambiguous_moves_held"],1)

    def test_real_placement_with_dual_renderer_and_protected_box(self):
        try:
            version("inkscape")
            version("librsvg")
        except RenderError:
            self.skipTest("Two renderers required")
        ref = io.BytesIO()
        rgb(render(SOURCE.replace(b'x="35"', b'x="77"'),220,140)).save(ref,"PNG")
        with tempfile.TemporaryDirectory() as root:
            dest = Path(root)/"repair"
            result = run_reference(SOURCE,ref.getvalue(),out=dest)
            self.assertTrue(result["deliverable"],result["reasons"])
            self.assertEqual(len(result["edits"]),1)
            self.assertEqual(result["edits"][0]["match"]["role"],"signal")
            self.assertTrue(result["followup"]["restored"])
            for report in result["engines"].values():
                self.assertEqual(report["after"]["abs_error"],0)
                self.assertEqual(report["outside"]+report["reedit_drift"]+report["export_drift"],0)
            doc = parse((dest/"candidate.svg").read_bytes())
            self.assertEqual(doc.ids["signal"].get("transform"),"translate(42 0)")
            # A protected destination cannot justify painting out the source.
            locked = run_reference(SOURCE,ref.getvalue(),protect=[[78,62,82,74]])
            self.assertFalse(locked["deliverable"])
            self.assertEqual(locked["edits"],[])
            blocked = run_reference(SOURCE,ref.getvalue(),
                                    protect=[[38,63,42,75],[78,62,82,74]])
            self.assertFalse(blocked["deliverable"])
            self.assertEqual(blocked["edits"],[])
