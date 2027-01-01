"""Optional rasterizers, with no browser download or network in the test suite."""
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from svg_verify import extra_render as extra
from svg_verify.render import RenderError

SAMPLE = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 8">'
          b'<rect width="4" height="4" fill="red"/></svg>')


class ValidationTests(unittest.TestCase):
    @patch("subprocess.Popen")
    def test_reject_before_launch(self, start):
        for engine in ("resvg", "chromium"):
            for bad in (b"", SAMPLE.replace(b'rect', b'script'),
                        SAMPLE.replace(b'rect', b'rect onclick="alert(1)"'),
                        SAMPLE.replace(b'red', b'url(https://example.org/remote.svg)'),
                        SAMPLE.replace(b'rect', b'use href="file:///etc/passwd"'),
                        SAMPLE.replace(b'16 8', b'8192 8192')):
                with self.subTest(engine=engine, bad=bad), self.assertRaises(RenderError):
                    extra.render_extra(bad, 16, 8, engine)
            for size in [(True, 1), (0, 1), (1, 8193), (8192, 4096), (1.2, 1)]:
                with self.assertRaises(RenderError):
                    extra.render_extra(SAMPLE, *size, engine)
        for engine in ("/usr/local/bin/custom", "chrome --no-sandbox", None):
            with self.assertRaises(RenderError):
                extra.version_extra(engine)
        start.assert_not_called()

    @patch("importlib.util.find_spec", return_value=None)
    def test_missing_optional_dependency(self, _):
        with self.assertRaisesRegex(RenderError, "renderers"):
            extra._Worker("resvg").request()

    @patch.object(extra, "_TIMEOUT", 0.2)
    def test_worker_timeout(self):
        worker = extra._Worker("resvg")
        proc = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(20)"],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        worker.process = proc
        try:
            with self.assertRaisesRegex(RenderError, "timed out"):
                worker.request()
            self.assertIsNone(worker.process)
            self.assertIsNotNone(proc.poll())
        finally:
            worker.close()

    @patch.object(extra._workers["chromium"], "request", return_value=b"invalid image")
    def test_decode_error(self, _):
        with self.assertRaisesRegex(RenderError, "invalid PNG"):
            extra.render_extra(SAMPLE, 16, 8, "chromium")


class RendererTests(unittest.TestCase):
    def check_renderer(self, engine):
        self.assertTrue(extra.version_extra(engine).lower().startswith(engine + " "))

        def render(color):
            return extra.render_extra(SAMPLE.replace(b"red", color), 32, 16, engine)
        with ThreadPoolExecutor(2) as pool:
            red, blue = pool.map(render, (b"red", b"blue"))
        self.assertEqual(red.mode, "RGBA")
        self.assertEqual(red.size, (32, 16))
        self.assertEqual(red.getbbox(), (0, 0, 8, 8))
        self.assertEqual(red.getpixel((2, 2)), (255, 0, 0, 255))
        self.assertEqual(blue.getpixel((2, 2)), (0, 0, 255, 255))
        self.assertEqual(blue.getpixel((20, 5)), (0, 0, 0, 0))
        square = extra.render_extra(SAMPLE, 16, 16, engine)
        self.assertEqual(square.getbbox(), (0, 4, 4, 8))

    @unittest.skipUnless(find_spec("resvg_py"), "requires resvg-py")
    def test_resvg(self):
        self.check_renderer("resvg")

    @unittest.skipUnless(find_spec("playwright") and os.environ.get("SVG_VERIFY_CHROMIUM"),
                         "set SVG_VERIFY_CHROMIUM to a local Chromium executable")
    def test_chromium(self):
        self.check_renderer("chromium")

    @unittest.skipUnless(find_spec("resvg_py"), "requires resvg-py")
    def test_worker_cleanup(self):
        worker = extra._Worker("resvg")
        try:
            worker.request()
            tmp = Path(worker.directory)
            self.assertTrue(tmp.is_dir())
        finally:
            worker.close()
        self.assertFalse(tmp.exists())
