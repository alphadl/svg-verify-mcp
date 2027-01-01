import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from svg_verify.cli import main
from svg_verify.intent import Clarify, parse_request, resolve
from svg_verify.workflow import edit_bytes

PRICE = (Path(__file__).resolve().parents[1]/"examples"/"price.svg").read_bytes()
REQUEST = "把价格从 $99 改成 $1,299，其他地方不要动。"
RECT = b'''<svg xmlns="http://www.w3.org/2000/svg" width="150" height="50" viewBox="0 0 150 50">
<rect x="10" y="10" width="30" height="30" fill="#ff0000"/>
<rect x="80" y="10" width="30" height="30" fill="#ff0000"/></svg>'''


class RequestTests(unittest.TestCase):
    def test_bilingual(self):
        self.assertEqual(parse_request(REQUEST).value, "$1,299")
        self.assertEqual(parse_request('Replace "Small sign" with "New sign".').old, "Small sign")
        self.assertEqual(parse_request("把最左边的矩形改成蓝色").value, "#0000ff")
        self.assertEqual(parse_request("Set stroke of #mark to #0862ee").op, "stroke")
        self.assertEqual(parse_request("Set fill of #target from #ad7d44 to #0568ff").old, "#ad7d44")
        with self.assertRaises(Clarify):
            parse_request("Make it look good")
        with self.assertRaises(Clarify):
            parse_request('Replace "old" with "a" and "b"')
        with self.assertRaises(Clarify):
            resolve(parse_request("Turn the bolt blue"),
                    [dict(id="other",kind="use",reference="#leaf",box=[1,2,3,4])])


@unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
class EditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_cli_price_and_handoff(self):
        original = self.root/"label.svg"
        original.write_bytes(PRICE)
        review = self.root/"review"
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            code = main(["edit", str(original), REQUEST, "--out", str(review)])
        result = json.loads(stdout.getvalue())
        self.assertEqual(code, 0, result)
        self.assertEqual(result["selected"], "price")
        self.assertEqual(result["region_source"], "inferred")
        self.assertEqual(result["source_sha256"], hashlib.sha256(PRICE).hexdigest())
        self.assertEqual(result["checks"], dict.fromkeys(
            ["requested_content","locality","visibility","reedit","export"], "ready"))
        self.assertEqual(original.read_bytes(), PRICE)
        html = (review/"report.html").read_text()
        self.assertIn("Second edit", html)
        self.assertIn("Missing ink", html)
        self.assertIn("$1,299", (review/"candidate.svg").read_text())
        external = PRICE.replace(b"$99", b"$1,299")
        self.assertEqual(edit_bytes(PRICE, REQUEST, after=external)["status"], "ready")
        wrong = self.root/"wrong"
        verdict = edit_bytes(PRICE, REQUEST, after=external.replace(b"$1,299",b"$1,298"), out=wrong)
        self.assertNotEqual(verdict["status"], "ready")
        self.assertFalse((wrong/"candidate.svg").exists())
        with self.assertRaises(FileExistsError):
            edit_bytes(PRICE, REQUEST, out=review)

    def test_ambiguity_and_bound_plan(self):
        ambiguous = edit_bytes(RECT, "Turn the rectangle blue")
        self.assertEqual(ambiguous["status"], "needs_review")
        self.assertEqual(len(ambiguous["choices"]), 2)
        plan = dict(schema="svg-verify/1",source_sha256=ambiguous["source_sha256"],
                    target=ambiguous["choices"][0]["id"],op="fill",value="#0000ff")
        approved = edit_bytes(RECT, plan=plan)
        self.assertEqual(approved["status"], "ready", approved)
        self.assertEqual(edit_bytes(RECT, "把最左边的矩形改成蓝色")["selected"], plan["target"])
        self.assertEqual(edit_bytes(RECT, plan=plan, after=RECT.replace(b"ff0000",b"0000ff",1))["status"], "ready")
        self.assertEqual(edit_bytes(RECT + b" ",plan=plan)["status"], "failed")
        self.assertEqual(edit_bytes(RECT,plan=plan,box=[1,1,50,45])["status"], "failed")
        self.assertEqual(edit_bytes(RECT,plan={**plan,"box":[0,0,150,50]})["status"], "needs_review")

    def test_anonymous_label_and_rejections(self):
        anon = PRICE.replace(b' id="price"', b"")
        r = edit_bytes(anon, 'Replace "$99" with "$1,299"')
        self.assertEqual(r["status"], "ready", r)
        self.assertNotEqual(r["selected"], "price")
        for index, (request, box) in enumerate([
            ('Replace "$99" with "$1,299"', [25,65,125,110]),
            ("把价格从 $95 改成 $96", None),
            ("Make it prettier", None)
        ]):
            out = self.root/str(index)
            rejected = edit_bytes(anon, request, box=box, out=out)
            self.assertNotEqual(rejected["status"], "ready")
            self.assertFalse((out/"candidate.svg").exists())
            self.assertTrue((out/"report.json").exists())
