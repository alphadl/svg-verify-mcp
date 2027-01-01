import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from PIL import Image

from svg_verify.links import run_links
from svg_verify.model import SVGError, parse, sha
from svg_verify.render import RenderError, version as renderer_version


def svg(body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" width="32" height="24">'
            + body + '</svg>').encode()


PAINT = ('<defs><linearGradient id="a"><stop offset="0" stop-color="red"/>'
         '<stop offset="1" stop-color="blue"/></linearGradient></defs>')
BLOCK = '<g id="a"><rect fill="url(#a)" width="16" height="16"/></g>'
SOURCE = svg(PAINT + BLOCK)


class TestLinks(TestCase):
    def test_noop_is_a_static_check(self):
        source = svg(PAINT + BLOCK.replace('id="a"', 'id="block"'))
        with patch("svg_verify.links.render") as render, patch("svg_verify.links.export_plain") as export:
            r = run_links(source)
        self.assertEqual((r["status"], r["outcome"]), ("ready", "clean"))
        self.assertIsNone(r["export_verified"])
        self.assertNotIn("candidate_sha256", r)
        render.assert_not_called()
        export.assert_not_called()

    def test_missing_and_ambiguous_references_never_go_to_renderers(self):
        with patch("svg_verify.links.render") as render, patch("svg_verify.links.export_plain") as export:
            for body in ('<use href="#person"/>', '<use xlink:href="#person"/>',
                         '<rect fill="url(#person)"/>', '<g aria-labelledby="person"/>',
                         '<style>rect {fill:url(#person)}</style>'):
                with self.subTest(body=body):
                    r = run_links(svg(body))
                    self.assertEqual(r["missing"], ["person"])
                    self.assertEqual(r["status"], "needs_review")
            for body in ('<g id="a"/><g id="a"/>', PAINT + BLOCK + PAINT,
                         PAINT + BLOCK + '<use href="#a"/>',
                         PAINT + BLOCK + '<style>#a {opacity:0}</style>',
                         PAINT + BLOCK + '<g aria-describedby="a"/>',
                         PAINT + BLOCK + '<use href="#missing"/>'):
                with self.subTest(body=body):
                    r = run_links(svg(body))
                    self.assertEqual((r["status"], r["outcome"]), ("needs_review", "withheld"))
                    self.assertEqual(r["duplicates"], ["a"])
                    self.assertFalse(r["edits"])
        render.assert_not_called()
        export.assert_not_called()

    def test_referenced_element_has_wrong_type(self):
        with patch("svg_verify.links.render") as render, patch("svg_verify.links.export_plain") as export:
            r = run_links(svg('<g id="paint"/><path fill="url(#paint)"/>'))
            self.assertEqual(r["wrong_targets"], ["paint"])
            self.assertEqual(r["status"], "needs_review")
        render.assert_not_called()
        export.assert_not_called()

    def test_strict_profile_is_not_relaxed(self):
        with self.assertRaises(SVGError):
            parse(SOURCE)
        with patch("svg_verify.links.render") as render, patch("svg_verify.links.export_plain") as export:
            for body in ('<use href="#missing"/><script/>', '<rect fill="url(https://invalid/)"/>',
                         '<g id="x"><use href="#x"/></g>', '<use href="data:image/png,1"/>',
                         '<g onload="x"/>', '<g id="bad id"/>'):
                with self.subTest(body=body):
                    self.assertEqual(run_links(svg(PAINT + BLOCK + body))["status"], "failed")
            self.assertEqual(run_links(b'<!DOCTYPE svg>' + SOURCE)["status"], "failed")
        render.assert_not_called()
        export.assert_not_called()

    @patch("svg_verify.links.version", return_value="test")
    @patch("svg_verify.links.export_plain", side_effect=lambda data: data)
    def test_exact_undo_multiple_ids_and_lexical_preservation(self, export, version):
        body = (PAINT + '<!-- id="a" -->' + '<g id="a-svgv-1"/>' +
                BLOCK.replace('id="a"', '''data-x="> id='a'" id = '&#97;' ''') +
                '<g id="a"><text>保留文字</text></g>')
        data = b"\xef\xbb\xbf" + svg(body)
        with TemporaryDirectory() as tmp, patch("svg_verify.links.render",
                return_value=Image.new("RGBA", (32, 24), "red")):
            out = Path(tmp) / "result"
            r = run_links(data, out=out)
            self.assertEqual(r["outcome"], "repaired", r)
            candidate = (out / "candidate.svg").read_bytes()
            self.assertEqual(candidate, data.replace(b"&#97;", b"a-svgv-2")
                             .replace(b'<g id="a">', b'<g id="a-svgv-3">'))
            for edit in reversed(r["edits"]):
                offset = edit["candidate_offset"]
                candidate = (candidate[:offset] + edit["original"].encode() +
                             candidate[offset+len(edit["value"].encode()):])
            self.assertEqual(candidate, data)
            self.assertTrue(r["reversible"])
            self.assertEqual(r["source_sha256"], sha(candidate))
            with self.assertRaises(FileExistsError):
                run_links(data, out=out)

    @patch("svg_verify.links.version", return_value="test")
    def test_withhold_on_each_failed_check(self, version):
        original = Image.new("RGBA", (32, 24), "red")
        changed = original.copy()
        changed.putpixel((0, 0), (255, 0, 0, 254))
        with TemporaryDirectory() as tmp:
            for index, field in enumerate(("changed", "reedit_drift", "export_drift"), 1):
                out = Path(tmp) / field
                frames = [original] * 8
                frames[4+index] = changed
                with patch("svg_verify.links.render", side_effect=frames), \
                     patch("svg_verify.links.export_plain", side_effect=lambda data: data):
                    r = run_links(SOURCE, out=out)
                self.assertEqual(r["engines"]["librsvg"][field], 1)
                self.assertEqual(r["status"], "needs_review")
                self.assertFalse(r["export_verified"])
                self.assertFalse((out / "candidate.svg").exists())
                self.assertNotIn("candidate_sha256", r)
            with patch("svg_verify.links.export_plain", side_effect=RenderError("no renderer")):
                self.assertEqual(run_links(SOURCE)["outcome"], "withheld")
            with patch("svg_verify.links.export_plain",
                       side_effect=lambda data: data.replace(b"url(#a)", b"red")):
                self.assertEqual(run_links(SOURCE)["outcome"], "withheld")

    @skipUnless(shutil.which("inkscape"), "requires Inkscape")
    def test_repair_and_reopen_with_native_tools(self):
        try:
            renderer_version("librsvg")
        except RenderError as exc:
            if not shutil.which("rsvg-convert") and ("Missing " in str(exc) or "2.52+" in str(exc)):
                self.skipTest(str(exc))
            raise
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            r = run_links(SOURCE, out=out)
            self.assertEqual((r["status"], r["outcome"]), ("ready", "repaired"), r)
            self.assertEqual(json.loads((out / "report.json").read_text()), r)
            self.assertTrue(r["export_verified"])
            self.assertEqual(set(r["engines"]), {"inkscape", "librsvg"})
            candidate = (out / "candidate.svg").read_bytes()
            self.assertEqual(r["candidate_sha256"], sha(candidate))
            self.assertEqual(candidate, SOURCE.replace(b'<g id="a">', b'<g id="a-svgv-1">'))
            self.assertEqual(run_links(candidate)["outcome"], "clean")
