"""Native integration tests plus subprocess safety checks (stdlib unittest)."""
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from svg_verify.render import RenderError, export_plain, query_boxes, render, version


SAMPLE = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="4 8 20 10" width="40" height="20">
  <rect id="field" fill="#1166ff" x="6" y="9" width="6" height="4"/>
  <text id="note" x="14" y="16" font-size="2">TEST</text>
</svg>"""


class ProcessTests(unittest.TestCase):
    def test_unknown_engine_is_not_an_executable(self):
        with patch("subprocess.run") as run, self.assertRaises(RenderError):
            render(SAMPLE, 80, 40, "unregistered")
        run.assert_not_called()

    def test_bad_sizes_never_start_a_process(self):
        with patch("subprocess.run") as run:
            for width, height in [(0, 1), (100, -1), (5000, 5000), (10000, 1),
                                  (True, 3), ("20", 100), (1, 2.5)]:
                with self.subTest(size=(width, height)), self.assertRaises(RenderError):
                    render(SAMPLE, width, height)
        run.assert_not_called()

    @patch("svg_verify.render.shutil.which", return_value=None)
    def test_missing_inkscape(self, _):
        with self.assertRaisesRegex(RenderError, "Inkscape"):
            export_plain(SAMPLE)

    @patch("svg_verify.render.shutil.which", return_value="/usr/bin/inkscape")
    def test_timeout_cleans_up_private_directory(self, _):
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("cmd", 20)) as run:
            with self.assertRaisesRegex(RenderError, "timed out"):
                render(SAMPLE, 80, 40)
        self.assertFalse(Path(run.call_args.kwargs["cwd"]).exists())
        self.assertFalse(run.call_args.kwargs.get("shell"))
        self.assertNotIn(SAMPLE.decode(), run.call_args.args[0])

    @patch("svg_verify.render.shutil.which", return_value="/usr/bin/inkscape")
    def test_success_exit_without_a_file_does_not_pass(self, _):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)):
            with self.assertRaises(RenderError):
                export_plain(SAMPLE)

    @patch("svg_verify.render._run", return_value=b"invalid image")
    def test_invalid_output(self, _):
        with self.assertRaisesRegex(RenderError, "invalid PNG"):
            render(SAMPLE, 80, 40)


@unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
class InkscapeTests(unittest.TestCase):
    @patch("svg_verify.render._svg2_instances", return_value=False)
    def test_legacy_inkscape_adapts_only_private_use_links(self, _):
        from svg_verify.render import _inkscape_input
        data = (b'<svg xmlns="http://www.w3.org/2000/svg" width="50" height="50">'
                b'<defs><rect width="15" height="9" id="mark"/>'
                b'<g id="wrapped"><use href="#mark"/></g></defs>'
                b'<use id="copy" href="#wrapped" x="10" y="20"/></svg>')
        adapted = _inkscape_input(data)
        self.assertEqual(adapted.count(b'xlink:href='), 2)
        self.assertEqual(_inkscape_input(adapted), adapted)
        self.assertNotIn(b'xlink', data)
        with patch("svg_verify.render._svg2_instances", return_value=True):
            self.assertEqual(_inkscape_input(data), data)
        self.assertEqual(query_boxes(data)["copy"], (10., 20., 15., 9.))
        self.assertEqual(render(data, 50, 50).getbbox(), (10, 20, 25, 29))
        self.assertEqual(render(export_plain(data), 50, 50).getbbox(), (10, 20, 25, 29))
        with self.assertRaises(RenderError):
            _inkscape_input(data.replace(b"<defs>", b'<style>[href]{fill:red}</style><defs>'))

    def test_visual_coordinates_include_viewbox_transform(self):
        self.assertEqual(query_boxes(SAMPLE)["field"], (4.0, 2.0, 12.0, 8.0))

    def test_export_reopen_and_transparency(self):
        self.assertIn("inkscape", version().lower())
        image = render(SAMPLE, 80, 40)
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.size, (80, 40))
        self.assertEqual(image.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(image.getpixel((11, 6)), (17, 102, 255, 255))
        saved = export_plain(SAMPLE)
        root = ElementTree.fromstring(saved)
        self.assertEqual(root.find(".//{http://www.w3.org/2000/svg}text").text, "TEST")
        self.assertEqual(render(saved, 80, 40).tobytes(), image.tobytes())


class LibrsvgTests(unittest.TestCase):
    def test_optional_native_backend(self):
        try:
            info = version("librsvg")
        except RenderError as exc:
            if not shutil.which("rsvg-convert") and ("Missing " in str(exc) or "2.52+" in str(exc)):
                self.skipTest(str(exc))
            raise
        self.assertIn("rsvg", info.lower())
        image = render(SAMPLE, 80, 40, "librsvg")
        self.assertEqual(image.mode, "RGBA")
        self.assertEqual(image.size, (80, 40))
        self.assertEqual(image.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(image.getpixel((11, 6)), (17, 102, 255, 255))
