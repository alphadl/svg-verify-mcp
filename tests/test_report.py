"""Review-bundle tests. No renderer or network access is needed."""

import base64
import io
import json
from pathlib import Path
import tempfile
import unittest

from lxml import html
from PIL import Image

from svg_verify.report import write_report


class ReportTest(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.out = Path(root.name) / "new" / "report"
        self.row = {
            "status": "ready", "operation": "probe", "scope": "Local recolor",
            "reasons": [], "box": [0, 0, 10, 10], "export_verified": True,
            "engines": {
                "inkscape": {"changed": 6, "inside": 6, "outside": 0, "bbox": [2, 1, 4, 4]},
                "librsvg": {"changed": 5, "inside": 5, "outside": 0, "bbox": [2, 1, 4, 4]},
            },
        }

    def doc(self):
        return html.fromstring((self.out / "report.html").read_text(encoding="utf-8"))

    def test_bundle_and_previews(self):
        images = {key: Image.new("RGBA", (1080, 300), color)
                  for key, color in zip(("before", "after", "diff"), ("red", "blue", "black"))}
        saved = b'<svg xmlns="http://www.w3.org/2000/svg"><title>PRIVATE_SOURCE</title></svg>'
        write_report(self.out, self.row, images, saved)
        self.assertEqual({p.name for p in self.out.iterdir()}, {
            "report.html", "report.json", "before.png", "after.png", "diff.png", "candidate.svg"
        })
        self.assertEqual((self.out / "candidate.svg").read_bytes(), saved)
        self.assertEqual(json.loads((self.out / "report.json").read_bytes()), self.row)
        doc = self.doc()
        self.assertIn("Ready", doc.text_content())
        self.assertIn("Local recolor", doc.text_content())
        self.assertNotIn("PRIVATE_SOURCE", doc.text_content())
        self.assertEqual(doc.xpath("//h3/text()"), ["inkscape", "librsvg"])
        previews = doc.xpath("//img/@src")
        self.assertEqual(len(previews), 3)
        for key, preview in zip(images, previews):
            self.assertTrue(preview.startswith("data:image/png;base64,"))
            with Image.open(io.BytesIO(base64.b64decode(preview.split(",")[1]))) as im:
                self.assertEqual(im.format, "PNG")
                self.assertLessEqual(max(im.size), 720)
            with Image.open(self.out / f"{key}.png") as full:
                self.assertEqual(full.size, (1080, 300))
                self.assertEqual(full.tobytes(), images[key].tobytes())
            self.assertEqual(images[key].size, (1080, 300))

    def test_no_overwrite(self):
        self.out.mkdir(parents=True)
        old = self.out / "report.json"
        old.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            write_report(self.out, self.row, {})
        self.assertEqual(old.read_bytes(), b"keep")
        self.assertEqual(list(self.out.iterdir()), [old])

    def test_no_evidence_and_no_export(self):
        self.row.update(status="needs_review", operation="export", reasons=["Missing renderer"],
                        engines={}, box=None, export_verified=None)
        write_report(self.out, self.row, {})
        doc = self.doc()
        self.assertFalse(doc.xpath("//img"))
        self.assertIn("Missing renderer", doc.text_content())
        self.assertIn("Needs review", doc.text_content())
        self.assertIn("Not tested", doc.text_content())
        self.assertEqual(len(list(self.out.iterdir())), 2)

    def test_untrusted_strings_are_text(self):
        attack = '</style><script>alert(1)</script><img src="//example.org" onerror="bad"><svg/>'
        self.row.update(status="failed", operation=attack, scope=attack, reasons=[attack],
                        box=[attack], engines={attack: {"bbox": [attack], "outside": attack}},
                        export_verified=False, extra=attack)
        write_report(self.out, self.row, {"../../escape": Image.new("RGB", (1, 1))})
        doc = self.doc()
        self.assertFalse(doc.xpath("//script|//svg|//img|//*[@onerror]"))
        self.assertEqual(doc.xpath("//a/@href"), ["report.json"])
        self.assertIn(attack, doc.text_content())
        self.assertIn("Failed", doc.text_content())
        self.assertIn("Not verified", doc.text_content())
        self.assertIn("default-src 'none'", doc.xpath("//meta[@http-equiv]/@content")[0])
        self.assertFalse((self.out.parent.parent / "escape.png").exists())


if __name__ == "__main__":
    unittest.main()
