"""Static generator adapters. Tests never contact a model or download artwork."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest
from unittest.mock import patch

from integrations.generators import qwen_examples
from svg_verify.generators import extract, main, verify_generated
from svg_verify.model import SVGError, sha

PREFIX = b'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="42">'
CARD = PREFIX + b'<text x="4" y="26">120</text></svg>'
OUTLINE = PREFIX + b'<path class="ink" data-ocr="120" d="M2 2H11V12Z"/></svg>'


class AdapterTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.input = self.root / "input"
        self.input.mkdir()
        self.out = self.root / "output"

    def test_metadata_is_static_and_preserved(self):
        from svg_verify.core import check, run
        plain = CARD.replace(PREFIX, PREFIX+b"<metadata>diagram 1</metadata>")
        self.assertEqual(check(plain)["status"], "ready")
        for attrs, body in [(b"", b"<script/>"), (b"", b"<g/>"),
                            (b' href="https://example.org/"', b"remote"),
                            (b' onload="alert(0)"', b"event")]:
            doc = PREFIX + b"<metadata" + attrs + b">" + body + b"</metadata></svg>"
            self.assertEqual(check(doc)["status"], "failed")
        if shutil.which("inkscape"):
            self.assertTrue(run(plain, operation="export")["export_verified"])
            with patch("svg_verify.core.export_plain", return_value=CARD):
                result = run(plain, operation="export")
            self.assertFalse(result["export_verified"])
            self.assertIn("Plain text metadata changed during export.", result["reasons"])

    def test_baidu_raw_or_fenced(self):
        for prefix in (b"", b"<image> SVG: ", b"SVG:\n"):
            for response in (CARD, b"```svg\n" + CARD + b"\n```"):
                self.assertEqual(extract(prefix + response, "unlimited-svg", ".txt"), CARD)
        with self.assertRaises(SVGError):
            extract(b"```xml\n" + CARD + b"\n```\n```svg\n" + CARD + b"\n```",
                    "unlimited-svg", ".md")

    def test_incomplete_or_multiple_documents_blocked(self):
        path = self.input / "output-vllm.txt"
        for i, content in enumerate([CARD[:-6], CARD + CARD, CARD + b" trailing prose"]):
            path.write_bytes(content)
            with patch("svg_verify.generators.run") as verify:
                result = verify_generated(path, source="unlimited-svg", out=self.root / str(i))
                self.assertEqual(result["failed"], 1)
                verify.assert_not_called()

    def test_no_dynamic_or_mixed_content_reaches_renderer(self):
        unsafe = [b"<script/>", b"<animateTransform/>", b"<cosine/>", b"<band/>",
                  b'<g style="animation: test 2s"/>', b"<style>g{transition:all 1s}</style>",
                  b'<image href="file:///input.png"/>', b'<g onload="alert(1)"/>']
        for i, element in enumerate(unsafe):
            (self.input / f"{i}.svg").write_bytes(PREFIX + element + b"</svg>")
        with patch("svg_verify.generators.run") as verify:
            summary = verify_generated(self.input, source="qwen-svg", out=self.out, jobs=2)
            verify.assert_not_called()
        self.assertEqual(summary["failed"], len(unsafe))
        self.assertFalse(list(self.out.glob("*/candidate.svg")))
        self.assertTrue(all(i["candidate"] is None for i in summary["items"]))

    def test_require_text_rejects_ocr_and_paths(self):
        (self.input / "paths.svg").write_bytes(OUTLINE)
        with patch("svg_verify.generators.run") as verify:
            result = verify_generated(self.input, source="qwen-svg", out=self.out, require_text=True)
            verify.assert_not_called()
        self.assertEqual(result["failed"], 1)
        self.assertEqual(result["items"][0]["features"]["ink_paths"], 1)
        self.assertIn("native text", result["items"][0]["reasons"][0])

    def test_failed_export_is_not_released(self):
        (self.input / "label.svg").write_bytes(CARD)

        def refused(data, *, operation, out, cross):
            out.mkdir()
            (out / "candidate.svg").write_bytes(OUTLINE)
            return dict(operation=operation, status="failed", reasons=["Text changed"],
                        export_verified=False, engines={}, candidate_sha256=sha(OUTLINE))

        with patch("svg_verify.generators.run", side_effect=refused):
            result = verify_generated(self.input, source="qwen-svg", out=self.out)
        self.assertEqual(result["failed"], 1)
        self.assertIsNone(result["items"][0]["candidate"])
        self.assertFalse(list(self.out.glob("*/candidate.svg")))
        self.assertTrue((self.out / result["items"][0]["report"]).is_file())

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    def test_mixed_folder_cli_export_and_digest(self):
        (self.input / "native.svg").write_bytes(CARD)
        (self.input / "invalid.svg").write_bytes(CARD[:-6])
        (self.input / "notes.txt").write_bytes(b"ignored in folder mode")
        console = StringIO()
        with redirect_stdout(console):
            code = main(["--source", "unlimited-svg", str(self.input), "--out", str(self.out)])
        summary = json.loads(console.getvalue())
        self.assertEqual(summary, json.loads((self.out / "summary.json").read_text("utf-8")))
        self.assertEqual((code, summary["total"], summary["ready"]), (1, 2, 1))
        row = summary["items"][1]
        self.assertEqual(row["features"]["native_text"], 1)
        self.assertEqual(sha((self.out / row["candidate"]).read_bytes()), row["candidate_sha256"])
        self.assertEqual((self.input / "native.svg").read_bytes(), CARD)
        with self.assertRaises(FileExistsError):
            verify_generated(self.input, source="unlimited-svg", out=self.out)

    def test_official_sample_filter_and_independent_requests(self):
        text = "\n".join(f"[image source (SVG)](https://{qwen_examples.ORIGIN}{path}?signature=test)"
                         for path in qwen_examples.PATHS.values())
        wrong_host = text.replace(qwen_examples.ORIGIN, "example.org")
        with self.assertRaises(ValueError):
            qwen_examples.image_url(wrong_host, "lilac.svg")
        with patch.dict(qwen_examples.DIGESTS, {"04spring.svg": sha(OUTLINE)}), patch.object(qwen_examples, "fetch",
                          side_effect=[text.encode(), OSError("secret"), OUTLINE]):
            result = qwen_examples.download(self.out)
        self.assertFalse(result["samples"][0]["downloaded"])
        self.assertEqual((self.out / "04spring.svg").read_bytes(), OUTLINE)
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("signature", json.dumps(result))
