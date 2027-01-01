"""Portable picker and loopback editing. Browser automation is not required."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import shutil
import socket
from tempfile import TemporaryDirectory
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from PIL import Image

from svg_verify.model import sha
from svg_verify.picker import local_server, page, svg_pick
from svg_verify.targets import prepare

PRICE = (Path(__file__).resolve().parents[1] / "examples" / "price.svg").read_bytes()
PLAN = dict(schema="svg-verify/1", source_sha256=sha(PRICE), target="price", op="text",
            value="$1,299", from_color=None, box=None)
LABEL = "</script><script>bad()</script>&"
DISCOVERY = dict(status="ready", size=[400, 136], source_sha256=sha(PRICE),
                 targets=[dict(id="price", kind="text", text=LABEL, box=[25, 65, 113, 111])])


class PickerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_static_page_contains_inert_data_and_no_source_markup(self):
        with patch("svg_verify.picker.render", return_value=Image.new("RGBA", (400, 136))):
            body = page(PRICE, DISCOVERY, lang="zh")
        self.assertIn("connect-src 'none'", body)
        self.assertIn("data:image/png;base64,", body)
        self.assertNotIn("<svg", body)
        self.assertNotIn(LABEL, body)
        payload = json.loads(body.split('type="application/json">')[1].split("</script>")[0])
        self.assertEqual(payload["targets"][0]["text"], LABEL)
        self.assertEqual(payload["lang"], "zh")
        self.assertFalse(payload["live"])
        with self.assertRaises(ValueError):
            page(PRICE + b" ", DISCOVERY)
        with self.assertRaises(ValueError):
            page(PRICE, {**DISCOVERY, "status": "needs_review"})

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    def test_portable_picker_leaves_original_and_existing_directory_untouched(self):
        source = self.root / "input.svg"
        source.write_bytes(PRICE)
        out = self.root / "pick"
        result = svg_pick(source, out)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(source.read_bytes(), PRICE)
        self.assertNotIn("targets", result)
        contents = (out / result["picker"]).read_bytes()
        self.assertIn(sha(PRICE).encode(), contents)
        with self.assertRaises(FileExistsError):
            svg_pick(source, out)
        self.assertEqual(contents, (out / "index.html").read_bytes())

    def start_picker(self, discovery=DISCOVERY):
        with patch("svg_verify.picker.render", return_value=Image.new("RGBA", (400, 136))):
            self.server = local_server(PRICE, discovery, self.root)
        self.addCleanup(self.server.server_close)
        self.url = urlsplit(self.server.picker_url)
        self.origin = "http://" + self.url.netloc
        thread = Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path, plan=None, **headers):
        conn = HTTPConnection(self.url.netloc, timeout=60 if plan else 3)
        try:
            if plan is None:
                conn.request("GET", path, headers=headers)
            else:
                h = {"Content-Type": "application/json", "Origin": self.origin, **headers}
                conn.request("POST", path, json.dumps(plan), headers=h)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def test_only_session_origin_and_snapshot_can_start_a_check(self):
        self.start_picker()
        prefix = self.url.path
        with socket.create_connection(self.server.server_address, timeout=3):
            status, body = self.request(prefix + "?lang=zh")
            self.assertEqual(status, 200)
            self.assertIn(b"connect-src 'self'", body)
        self.assertEqual(self.request(prefix, Host="other.test")[0], 403)
        self.assertEqual(self.request("/")[0], 404)
        with patch("svg_verify.picker.edit_bytes") as edit:
            self.assertEqual(self.request("/edit", PLAN)[0], 403)
            for headers in ({"Host": "other.test"}, {"Origin": "null"}, {"Content-Type": "text/plain"}):
                self.assertEqual(self.request(prefix + "edit", PLAN, **headers)[0], 403)
            wrong = {**PLAN, "source_sha256": sha(PRICE + b" ")}
            self.assertEqual(self.request(prefix + "edit", wrong)[0], 400)
            self.assertEqual(self.request(prefix + "edit", {**PLAN, "value": "a"*65536})[0], 400)
            edit.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])

    def test_retry_after_busy_and_failed_edits_never_reuses_a_directory(self):
        self.start_picker()
        url = self.url.path + "edit"
        collision = self.root / "review-taken"
        collision.mkdir()
        note = collision / "note"
        note.write_text("preserve")
        with patch("svg_verify.picker.secrets.token_hex", return_value="taken"), \
             patch("svg_verify.picker.edit_bytes") as edit:
            self.assertEqual(self.request(url, PLAN)[0], 400)
            edit.assert_not_called()
        self.assertEqual(note.read_text(), "preserve")
        entered, release = Event(), Event()

        def delayed(*args, **kwargs):
            entered.set()
            release.wait(5)
            raise OSError("interrupted")

        with patch("svg_verify.picker.edit_bytes", side_effect=delayed), \
             ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.request, url, PLAN)
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(self.request(url, PLAN)[0], 409)
            finally:
                release.set()
            self.assertEqual(pending.result()[0], 400)
        with patch("svg_verify.picker.edit_bytes", return_value={"status": "failed", "reasons": []}):
            self.assertEqual(self.request(url, PLAN)[0], 200)

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    def test_local_success_and_failed_retry_only_serve_report_artifacts(self):
        _, discovery = prepare(PRICE)
        self.start_picker(discovery)
        url = self.url.path + "edit"
        folders = set()
        for box, expected in [(None, "ready"), ([25, 65, 113, 111], "failed")]:
            status, raw = self.request(url, {**PLAN, "box": box})
            self.assertEqual(status, 200)
            result = json.loads(raw)
            self.assertEqual(result["status"], expected, result)
            self.assertNotIn(result["folder"], folders)
            folders.add(result["folder"])
            review = self.root / result["folder"]
            prefix = self.url.path + result["folder"] + "/"
            self.assertEqual((review / "candidate.svg").exists(), expected == "ready")
            self.assertEqual(self.request(prefix + "candidate.svg")[0], 404)
            self.assertEqual(self.request(prefix + "../report.html")[0], 404)
            status, report = self.request(prefix + "report.json")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(report)["status"], expected)
            self.assertEqual(self.request(prefix + "report.html")[0], 200)
        # A report path changed into a symlink must no longer be served.
        path = review / "report.json"
        path.unlink()
        try:
            path.symlink_to(review / "report.html")
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertEqual(self.request(prefix + "report.json")[0], 404)
