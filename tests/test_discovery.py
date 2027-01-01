"""From original files to temporary SVG selection handles."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from svg_verify.model import parse, sha
from svg_verify.render import RenderError
from svg_verify.targets import page_box, prepare, svg_targets


def svg(content):
    return ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="120" height="80">'
            + content + '</svg>').encode()


ANON = svg('<rect width="40" height="30" x="15" y="8" fill="#e16445"/>')


class DiscoveryTests(unittest.TestCase):
    def test_unsupported_input_is_not_silently_repaired(self):
        data = svg('<rect id="x"/><path id="x"/>')
        with patch("svg_verify.targets.render") as renderer:
            out, report = prepare(data)
        self.assertEqual(data, out)
        self.assertEqual((report["status"], report["total"]), ("failed", 0))
        renderer.assert_not_called()

    def test_css_id_dependent_paint_does_not_get_implicit_ids(self):
        data = svg('<style>rect[id] {fill:red}</style><rect width="5" height="4"/>')
        with patch("svg_verify.targets.render") as renderer:
            out, report = prepare(data)
        self.assertEqual(out, data)
        self.assertEqual(report["status"], "needs_review")
        self.assertIn("ID-dependent", report["reasons"][0])
        renderer.assert_not_called()

    def test_no_annotation_published_if_one_engine_disagrees(self):
        # Only the second engine sees a one-level RGB change. The alpha is unchanged.
        ref = Image.new("RGBA", (120, 80), (230, 100, 69, 255))
        alt = ref.copy()
        alt.putpixel((2, 1), (230, 101, 69, 255))
        with patch("svg_verify.targets.render", side_effect=[ref, ref, ref, alt]), \
             patch("svg_verify.targets.version", return_value="test"), \
             patch("svg_verify.targets.query_boxes") as bounds:
            out, report = prepare(ANON, cross=True)
        self.assertEqual(out, ANON)
        self.assertEqual((report["status"], report["targets"]), ("needs_review", []))
        self.assertTrue(report["engines"]["inkscape"]["unchanged"])
        self.assertFalse(report["engines"]["librsvg"]["unchanged"])
        bounds.assert_not_called()

    def test_missing_engine_or_unmeasurable_object_cannot_approve_a_copy(self):
        with patch("svg_verify.targets.render", side_effect=RenderError("renderer missing")):
            out, report = prepare(ANON)
        self.assertEqual(out, ANON)
        self.assertEqual(report["status"], "needs_review")
        self.assertEqual(report["targets"], [])
        self.assertNotIn("working_sha256", report)
        with patch("svg_verify.targets.render") as renderer:
            for element in ('<g opacity="0"><rect width="10" height="5"/></g>',
                            '<defs><rect width="10" height="5"/></defs>',
                            '<text x="50" y="10">  </text>'):
                self.assertEqual(prepare(svg(element))[1]["status"], "needs_review")
        renderer.assert_not_called()

    def test_bbox_excludes_empty_off_page_or_nonfinite_extents(self):
        doc = parse(ANON)
        for bounds in [None, (0, 0, 0, 5), (0, 0, 5, 0), (120, 0, 1, 2),
                       (-10, 50, 10, 5), (0, 0, float("inf"), 5), (0, float("nan"), 1, 1)]:
            self.assertIsNone(page_box(bounds, doc))
        self.assertEqual(page_box((-3, 75, 4, 10), doc), [0, 74, 2, 80])

    def test_invalid_pagination_rejected_before_discovery(self):
        for args in [(1, -1), (501, 0), (0, 0), (True, 0), (1, 0.5)]:
            with self.assertRaises(ValueError):
                svg_targets("never-read.svg", *args)


@unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
class DiscoveryRendererTests(unittest.TestCase):
    def test_unchanged_file_stable_handles_and_reproducible_pagination(self):
        data = svg('<g stroke="#00abcd"><rect x="4" y="5" width="12" height="13"/>'
                   '<text id="existing" x="20" y="25">Total</text>'
                   '<text x="20" y="50">Total</text></g>')
        work, found = prepare(data)
        self.assertEqual(found["status"], "ready", found)
        self.assertEqual((found["source_sha256"], found["working_sha256"]), (sha(data), sha(work)))
        self.assertTrue(found["engines"]["inkscape"]["unchanged"])
        self.assertEqual((found["total"], found["generated"]), (3, 2))
        rect, first, second = found["targets"]
        self.assertEqual(rect["index"], 2)
        self.assertEqual((rect["stroke"], rect["stroke_source"]), ("#00abcd", "inherited"))
        self.assertEqual(first["id"], "existing")
        self.assertFalse(first["generated"])
        self.assertEqual(first["text"], second["text"])
        self.assertNotEqual(first["id"], second["id"])
        self.assertIn(rect["id"], parse(work).ids)
        self.assertNotIn(rect["id"], parse(data).ids)
        with TemporaryDirectory() as d:
            path = Path(d)/"input.svg"
            path.write_bytes(data)
            page = svg_targets(path, limit=1, offset=2)
            self.assertEqual(page["targets"], [second])
            self.assertEqual(page["total"], 3)
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(list(path.parent.iterdir()), [path])
        changed = prepare(data.replace(b'Total', b'Other'))[1]
        self.assertNotEqual(changed["targets"][0]["id"], rect["id"])

    def test_hidden_defs_empty_and_off_page_do_not_make_phantom_hotspots(self):
        data = svg('''
          <defs><rect id="definition" width="12" height="8"/></defs>
          <g visibility="hidden"><circle cx="10" cy="10" r="6"/></g>
          <rect fill="none" width="16" height="10"/>
          <rect fill-opacity="0%" width="16" height="10"/>
          <rect opacity="0.0" width="16" height="10"/>
          <rect width="16" height="10" x="120"/>
          <rect width="0" height="10" x="100"/>
          <rect style="display:none !important" width="12" height="8"/>
          <rect id="only" width="16" height="10" style="fill:#078abc"/>
        ''')
        work, found = prepare(data)
        self.assertEqual([row["id"] for row in found["targets"]], ["only"])
        self.assertEqual(found["targets"][0]["fill_source"], "style")
        self.assertIn("definition", parse(work).ids)

    def test_two_overlapping_objects_remain_distinct_and_in_paint_order(self):
        data = svg('<rect x="16" y="20" width="12" height="8" fill="#123456"/>'
                   '<rect x="16" y="20" width="12" height="8" fill="#abcdef"/>')
        _, report = prepare(data)
        bottom, top = report["targets"]
        self.assertEqual(bottom["box"], top["box"])
        self.assertNotEqual(bottom["id"], top["id"])
        self.assertEqual((bottom["fill"], top["fill"]), ("#123456", "#abcdef"))

    def test_unit_conversions_and_nested_transform_use_page_pixel_grid(self):
        data = (b'<svg xmlns="http://www.w3.org/2000/svg" width="2in" height="1in" '
                b'viewBox="4 8 96 48"><g transform="translate(3,4)">'
                b'<rect x="6" y="9" width="6" height="4"/></g></svg>')
        _, found = prepare(data)
        self.assertEqual(found["size"], [192, 96])
        self.assertEqual(found["targets"][0]["box"], [9, 9, 23, 19])

    def test_instances_reuse_unique_paints_and_exclude_protected_definition(self):
        data = svg('''<defs><g id="badge">
          <rect id="saved-shape" width="16" height="10" fill="#22acde"/>
          <circle cx="9" cy="6" r="1" fill="#cccccc"/>
          <circle cx="3" cy="6" r="1" fill="#cccccc"/>
        </g></defs>
        <use xlink:href="#badge" x="10" y="8"/><use xlink:href="#badge" x="40" y="5"/>''')
        work, found = prepare(data)
        self.assertEqual(found["total"], 2)
        for row in found["targets"]:
            self.assertEqual((row["kind"], row["reference"]), ("use", "#badge"))
            self.assertEqual(row["paint_options"]["fill"], ["#22acde"])
            self.assertEqual(row["fill_source"], "reference")
        self.assertIn("saved-shape", parse(work).ids)
        locked = prepare(data.replace(b'</svg>', b'<use xlink:href="#saved-shape" x="75"/></svg>'))[1]
        self.assertEqual(locked["targets"][0]["paint_options"]["fill"], [])
