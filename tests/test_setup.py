"""Check local configuration generation without touching real client files."""
import base64
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

from svg_verify import __version__
from svg_verify.cli import main
from svg_verify.installer import BOLTS, CLIENTS, doctor, setup, workspace_dir
from svg_verify.render import RenderError

PIN = f"svg-verify-mcp=={__version__}"


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "test home"
        self.home.mkdir()
        self.project = self.root / "example project"
        self.project.mkdir()
        for mock in [patch.object(Path, "home", return_value=self.home),
                     patch.object(Path, "cwd", return_value=self.project)]:
            mock.start()
            self.addCleanup(mock.stop)

    def test_default_folder_is_dedicated_and_preserves_existing_files(self):
        folder = workspace_dir()
        self.assertEqual(folder, self.home / "svg-verify-workspace")
        self.assertFalse(folder.exists())
        workspace_dir(create=True)
        sample = folder / "bolts.svg"
        self.assertEqual(sample.read_bytes(), BOLTS.read_bytes())
        sample.write_bytes(b"custom")
        workspace_dir(create=True)
        self.assertEqual(sample.read_bytes(), b"custom")
        self.assertEqual(workspace_dir(self.project, create=True), self.project)
        self.assertEqual(list(self.project.iterdir()), [])

    def test_refuse_root_and_home(self):
        for folder in [self.home, Path(self.project.anchor), self.project / "missing"]:
            with self.assertRaises(ValueError):
                workspace_dir(folder)

    def test_refuse_links(self):
        try:
            (self.project / ".cursor").symlink_to(self.home, target_is_directory=True)
            (self.home / "svg-verify-workspace").symlink_to(self.project, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            setup("cursor")
        with self.assertRaises(ValueError):
            workspace_dir(create=True)
        self.assertFalse((self.home / "mcp.json").exists())
        self.assertFalse((self.project / "bolts.svg").exists())

    @patch("svg_verify.installer.doctor")
    def test_preview_makes_no_changes(self, check):
        capture = StringIO()
        with redirect_stdout(capture):
            self.assertEqual(main(["setup","codex","--dry-run"]),0)
        self.assertIn(PIN, json.loads(capture.getvalue())["configuration"])
        self.assertEqual(list(self.project.iterdir()),[])
        self.assertEqual(list(self.home.iterdir()),[])
        check.assert_not_called()

    @patch("svg_verify.installer.shutil.which",return_value="/usr/bin/uvx")
    @patch("svg_verify.installer.doctor",return_value={"status":"ready"})
    def test_fresh_setup_is_idempotent(self, check, which):
        expected_args = ["--from", PIN, "svg-verify-mcp", "--workspace", str(self.project)]
        for client, path in CLIENTS.items():
            with self.subTest(client=client):
                r = setup(client, workspace=self.project)
                self.assertTrue(r["written"])
                data = (self.project / path).read_text("utf8")
                if client == "codex":
                    self.assertIn('[mcp_servers.svg-verify]',data)
                    self.assertIn('command = "uvx"',data)
                    self.assertEqual(json.loads(data.split("args = ")[1]),expected_args)
                else:
                    container = "servers" if client=="vscode" else "mcpServers"
                    config = json.loads(data)[container]["svg-verify"]
                    self.assertEqual(config["command"],"uvx")
                    self.assertEqual(config["args"],expected_args)
                    if client=="vscode":
                        self.assertEqual(config["type"],"stdio")
                self.assertFalse(setup(client,workspace=self.project)["written"])
        self.assertEqual(check.call_count, 4)

    def test_existing_settings_stay_private_and_unmodified(self):
        path = self.project / ".mcp.json"
        original = b'{"unknown":"private-value"}'
        path.write_bytes(original)
        r = setup("claude", launcher="installed")
        self.assertEqual(r["status"],"needs_review")
        self.assertNotIn("private-value",json.dumps(r))
        self.assertEqual(path.read_bytes(),original)

    @patch("svg_verify.installer.shutil.which",return_value="uvx")
    @patch("svg_verify.installer.doctor",return_value={"status":"needs_review"})
    def test_failed_probe_cancels_setup(self, check, which):
        self.assertEqual(setup("vscode")["status"],"needs_review")
        self.assertFalse((self.project / ".vscode").exists())

    @patch("svg_verify.installer.version",side_effect=RenderError("Inkscape missing"))
    def test_missing_engine_returns_review(self, _):
        r = doctor()
        self.assertEqual(r["status"],"needs_review")
        self.assertIn("Inkscape missing",r["reasons"])

    @unittest.skipUnless(shutil.which("inkscape"),"requires Inkscape")
    def test_real_doctor(self):
        r = doctor()
        self.assertEqual(r["status"],"ready",r)
        self.assertEqual(len(r["tools"]),10)
        self.assertEqual(r["engines"]["inkscape"]["outside"],0)
        self.assertEqual(list(self.home.iterdir()),[])

    def test_install_links_round_trip_pinned_package(self):
        guide = Path(__file__).resolve().parents[1] / "integrations/install/README.md"
        if not guide.is_file():
            self.skipTest("Install guide is in the source checkout")
        text = guide.read_text("utf8")
        cursor, code = re.findall(r'\[Open in (?:Cursor|VS Code)\]\(([^)]+)\)',text)
        cfg = parse_qs(urlsplit(cursor).query)
        self.assertEqual(cfg["name"],["svg-verify"])
        c = json.loads(base64.b64decode(cfg["config"][0],validate=True))
        link = parse_qs(urlsplit(code).query)["url"][0]
        self.assertTrue(link.startswith("vscode:mcp/install?"))
        v = json.loads(unquote(urlsplit(link).query))
        self.assertEqual(c,{"command":"uvx", "args":["--from", PIN, "svg-verify-mcp"]})
        self.assertEqual(v,dict(name="svg-verify",type="stdio",**c))
