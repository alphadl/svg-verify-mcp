"""Portable reference decoding, comparison, attribution and evidence tests."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, features

from svg_verify.model import SVGError
from svg_verify.reference import heatmap, load_reference, locate, metrics, rgb


def encoded(image, fmt="PNG", **kwargs):
    buf = BytesIO()
    image.save(buf, format=fmt, **kwargs)
    return buf.getvalue()


class RasterTests(unittest.TestCase):
    def test_white_matte_for_alpha_and_palette(self):
        image = Image.new("RGBA", (3, 1))
        image.putdata([(255, 0, 0, 0), (0, 0, 255, 128), (5, 20, 70, 255)])
        out = load_reference(encoded(image), (3, 1))
        self.assertEqual(out.mode, "RGB")
        self.assertEqual(out.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(out.getpixel((1, 0)), (127, 127, 255))
        self.assertEqual(out.getpixel((2, 0)), (5, 20, 70))
        palette = Image.new("P", (2, 2), 0)
        palette.putpalette([210, 20, 40, 10, 20, 20])
        self.assertEqual(load_reference(encoded(palette, transparency=0), (2, 2)).getpixel((1, 0)),
                         (255, 255, 255))

    def test_decode_and_resize_after_orientation(self):
        im = Image.new("RGB", (4, 8), "#2474bd")
        tags = Image.Exif()
        tags[274] = 6
        raw = encoded(im, "JPEG", exif=tags)
        resized = load_reference(raw, [16, 8])
        self.assertEqual(resized.size, (16, 8))
        self.assertTrue(resized.info["resized"])
        self.assertEqual(resized.info["source_size"], (8, 4))
        self.assertEqual(resized.info["format"], "JPEG")
        with self.assertRaisesRegex(SVGError, "aspect ratio"):
            load_reference(raw, (4, 8))
        if features.check("webp"):
            self.assertEqual(load_reference(encoded(im, "WEBP"), (4, 8)).info["format"], "WEBP")

    def test_no_stretch_beyond_one_percent(self):
        self.assertEqual(load_reference(encoded(Image.new("RGB", (101, 10))), (100, 10)).size, (100, 10))
        with self.assertRaisesRegex(SVGError, "aspect ratio"):
            load_reference(encoded(Image.new("RGB", (102, 10))), (100, 10))

    def test_invalid_formats_sizes_animation_and_corruption(self):
        im = Image.new("RGB", (8, 8), "green")
        apng = encoded(im, save_all=True, append_images=[Image.new("RGB", (8, 8), "red")])
        for data in [b"", b"not an image", b"<svg/>", encoded(im, "GIF"), apng,
                     encoded(im)[:-22], encoded(Image.new("L", (8193, 1)))]:
            with self.subTest(prefix=data[:16]), self.assertRaises(SVGError):
                load_reference(data, (8, 8))
        for size in [(8193, 2), (5000, 5000), (0, 1), (True, 1), (8.0, 8), (4,), None]:
            with self.subTest(size=size), self.assertRaises(SVGError):
                load_reference(encoded(im), size)
        with patch("svg_verify.reference.MAX_REFERENCE_BYTES", 16), self.assertRaises(SVGError):
            load_reference(encoded(im), im.size)

    def test_grayscale_16_bit_preserves_shades(self):
        u16 = Image.fromarray(np.array([[0, 32896, 65535]], dtype=np.uint16))
        self.assertEqual(rgb(u16).tobytes(), bytes([0]*3+[128]*3+[255]*3))

    def test_absolute_deltas_and_strict_threshold(self):
        a = Image.new("RGB", (2, 2))
        b = a.copy()
        b.putpixel((0, 1), (0, 16, 0))
        b.putpixel((1, 0), (17, 255, 1))
        m = metrics(a, b)
        self.assertEqual(m["changed_pixels"], 2)
        self.assertEqual(m["significant_pixels"], 1)
        self.assertEqual(m["abs_error"], 289)
        self.assertEqual(m["mae"], 289/12)
        self.assertGreater(m["edge_mae"], 0)
        self.assertEqual(m, metrics(b, a))
        self.assertEqual(metrics(a, Image.new("RGB", a.size, "white"))["edge_mae"], 0)
        self.assertEqual(sum(metrics(a, a).values()), 0)
        self.assertEqual(locate(a, a, []), [])
        self.assertNotEqual(heatmap(a,b).getpixel((0, 0)), heatmap(a,b).getpixel((1, 0)))
        json.dumps(m, allow_nan=False)

    def test_gradients_across_strip_boundaries(self):
        a = Image.new("RGB", (1024, 513))
        b = a.copy()
        b.paste((255, 255, 255), (0, 512, 1024, 513))
        self.assertAlmostEqual(metrics(a,b)["edge_mae"], 255 * 1024 / (2*1024*513-1024-513))

    def test_tight_boxes_localize_small_and_distant_defects(self):
        a = Image.new("RGB", (192,128), "white")
        b = a.copy()
        b.paste((0, 0, 0), (22, 35, 28, 40))
        b.putpixel((191,127), (255, 0, 0))
        targets = [{"id":"page","box":[0,0,192,128]}, {"id":"small","box":[21,34,29,41]},
                   {"id":"unrelated","box":[111,23,165,87]}]
        regions = locate(a, b, targets)
        self.assertEqual([r["box"] for r in regions], [[22,35,28,40], [191,127,192,128]])
        self.assertEqual(regions[0]["targets"], ["small", "page"])
        self.assertEqual(regions[0]["significant_pixels"], 30)
        self.assertEqual(locate(a,b,targets,1), regions[:1])
        self.assertEqual(locate(b,a,targets), regions)
        json.dumps(regions, allow_nan=False)

    def test_diffuse_or_faint_changes_are_reported_in_bounded_regions(self):
        a = Image.new("RGB", (128, 60), "white")
        b = Image.new("RGB", a.size, (254, 255, 255))
        boxes = locate(a, b, [], limit=4)
        self.assertEqual(len(boxes), 4)
        self.assertTrue(all(r["score"] == 1 and r["box"] != [0,0,128,60] for r in boxes))
        with self.assertRaises(SVGError):
            locate(a, b, [], 0)
        with self.assertRaises(SVGError):
            heatmap(a, b.convert("RGBA"))
        with self.assertRaises(SVGError):
            metrics(a, b.resize((128,61)))


class ReportTests(unittest.TestCase):
    def test_escaped_raster_only_evidence_and_new_output(self):
        from svg_verify.repair_report import write
        from lxml import html
        value = '</code><script>alert("hello")</script>'
        result = dict(operation="repair", status="ready", outcome="improved", scope=value,
                      engines={value:{"before":{"mae":1.0},"after":{"mae":0.0}}},
                      source_sha256=value, edits=[dict(id=value, attr="fill", value=value, reason=value,
                                                     box=[10,5,34,50])],
                      regions=[dict(box=[10,5,34,50], score=3.5, targets=[value])])
        frame = Image.new("RGB", (80, 80), "white")
        frame.info["unsafe"] = value
        frames = {key:frame for key in ("reference","before","after","heatmap","residual","../escape")}
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"result"
            write(out, result, frames, b"<svg/>")
            self.assertEqual(json.loads((out/"report.json").read_bytes()), result)
            self.assertEqual((out/"candidate.svg").read_bytes(), b"<svg/>")
            self.assertEqual(len(list(out.glob("*.png"))), 5)
            self.assertFalse((out.parent/"escape.png").exists())
            root = html.fromstring((out/"report.html").read_text("utf-8"))
            self.assertFalse(root.xpath("//script|//svg|//object|//iframe"))
            self.assertIn(value, root.text_content())
            imgs = root.xpath("//img/@src")
            self.assertGreaterEqual(len(imgs), 8)
            self.assertTrue(all(s.startswith("data:image/png;base64,") for s in imgs))
            self.assertIn("unsafe", frame.info)
            with Image.open(out/"before.png") as recorded:
                self.assertFalse(recorded.info)
                self.assertEqual(recorded.convert("RGB").tobytes(), frame.tobytes())
            with self.assertRaises(FileExistsError):
                write(out, result, {}, None)

    def test_failures_need_no_images_or_candidate(self):
        from svg_verify.repair_report import write
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"result"
            write(out, {"status":"failed","reasons":["Input <rejected>"]}, {})
            self.assertFalse((out/"candidate.svg").exists())
            page = (out/"report.html").read_text("utf-8")
            self.assertIn("Input &lt;rejected&gt;", page)
            self.assertIn("Check failed", page)
