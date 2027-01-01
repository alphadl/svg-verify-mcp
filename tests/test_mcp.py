"""Exercise the actual MCP stdio entry point, tool contracts, and path guards."""

from contextlib import asynccontextmanager
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SOURCE = b"""<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32" viewBox="0 0 64 32">
<rect id="left" x="4" y="4" width="16" height="16" fill="#557799"/>
<rect id="right" x="44" y="4" width="16" height="16" fill="#557799"/>
</svg>"""
BOX = [3, 3, 21, 21]
PROBE = dict(path="in.svg", target="left", op="fill", value="#f02953", box=BOX)
VERIFY = dict(before="in.svg", after="edited.svg", box=BOX)
REQUIRED = {
    "svg_visibility": {"path", "ids"},
    "svg_repair_links": {"path"},
    "svg_verify_optimization": {"before", "after"},
    "svg_compare": {"path","reference"},
    "svg_diagnose": {"path","reference"},
    "svg_repair": {"path","reference"},
    "svg_deliver": {"path","reference","max_mae"},
    "svg_edit": {"path"},
    "svg_check": {"path"},
    "svg_targets": {"path"},
    "svg_test_editability": {"path", "target", "op", "value", "box"},
    "svg_verify_edit": {"before", "after", "box"},
    "svg_verify_export": {"path"},
}


@asynccontextmanager
async def connected(workspace):
    command = StdioServerParameters(
        command=sys.executable,
        args=["-m", "svg_verify.server", "--workspace", str(workspace)],
    )
    async with stdio_client(command) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=60)) as client:
            await client.initialize()
            yield client


class MCPTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.workspace = self.root / "working dir"
        self.workspace.mkdir()
        (self.root / "outside.svg").write_bytes(SOURCE)
        self.inputs = {
            "in.svg": SOURCE,
            "edited.svg": SOURCE.replace(b"#557799", b"#f02953", 1),
            "both.svg": SOURCE.replace(b"#557799", b"#f02953"),
        }
        for name, data in self.inputs.items():
            (self.workspace / name).write_bytes(data)

    def tearDown(self):
        for name, data in self.inputs.items():
            self.assertEqual((self.workspace / name).read_bytes(), data)
        self.assertEqual((self.root / "outside.svg").read_bytes(), SOURCE)

    async def call(self, client, tool, **args):
        response = await client.call_tool(tool, arguments=args)
        self.assertFalse(response.isError, response.content)
        result = getattr(response, "structuredContent", None)
        if result is None:  # Some SDK versions deliver a JSON text block only.
            result = json.loads(response.content[0].text)
        if set(result) == {"result"}:
            result = result["result"]
        self.assertIsInstance(result, dict)
        return result

    async def test_schema_and_check(self):
        async with connected(self.workspace) as client:
            tools = (await client.list_tools()).tools
            self.assertEqual(len(tools), 13)
            self.assertEqual({tool.name for tool in tools}, set(REQUIRED))
            for tool in tools:
                schema = tool.inputSchema
                self.assertEqual(schema["type"], "object")
                self.assertEqual(set(schema["required"]), REQUIRED[tool.name])
                properties = schema["properties"]
                for arg in REQUIRED[tool.name]:
                    if arg == "max_mae":
                        self.assertEqual(properties[arg]["type"], "number")
                    elif arg == "ids":
                        self.assertEqual(properties[arg]["type"], "array")
                        self.assertEqual(properties[arg]["items"]["type"], "string")
                    elif arg == "box":
                        self.assertEqual(properties[arg]["type"], "array")
                        self.assertEqual(properties[arg]["items"]["type"], "integer")
                    else:
                        self.assertEqual(properties[arg]["type"], "string")
                if "op" in properties:
                    self.assertEqual(set(properties["op"]["enum"]), {"text", "fill", "stroke"})
            clean = await self.call(client, "svg_repair_links", path="in.svg")
            self.assertEqual(clean["outcome"], "clean")
            for tool, args in [("svg_verify_optimization", {"before":"in.svg", "after":"../bad.svg"}),
                               ("svg_visibility", {"path":"in.svg", "ids":["left"], "out":"../out"}),
                               ("svg_repair_links", {"path":"in.svg", "force":True})]:
                self.assertTrue((await client.call_tool(tool, arguments=args)).isError)
            checked = await self.call(client, "svg_check", path="in.svg")
            self.assertEqual(checked["status"], "ready")
            self.assertEqual(checked["input"]["sha256"], hashlib.sha256(SOURCE).hexdigest())
            self.assertIsNone(checked["export_verified"])
            self.assertEqual(checked["engines"], {})
            invalid = await client.call_tool("svg_test_editability", {**PROBE, "op": "invalid"})
            self.assertTrue(invalid.isError)

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    async def test_probe_verify_and_reopen(self):
        async with connected(self.workspace) as client:
            found = await self.call(client, "svg_targets", path="in.svg", limit=1)
            self.assertEqual(found["total"], 2)
            self.assertEqual(len(found["targets"]), 1)
            self.assertEqual(found["targets"][0]["id"], "left")
            self.assertEqual(found["targets"][0]["box"], BOX)
            probe = await self.call(client, "svg_test_editability", **PROBE, out="reviews/probe")
            self.assertEqual(probe["status"], "ready", probe)
            self.assertIs(probe["export_verified"], True)
            folder = self.workspace / "reviews" / "probe"
            self.assertEqual(json.loads((folder / "report.json").read_bytes()), probe)
            candidate = (folder / "candidate.svg").read_bytes()
            self.assertEqual(hashlib.sha256(candidate).hexdigest(), probe["candidate_sha256"])
            verified = await self.call(client, "svg_verify_edit", before="in.svg",
                                       after="reviews/probe/candidate.svg", box=BOX, expect="edited.svg")
            self.assertEqual(verified["status"], "ready", verified)
            pixels = verified["engines"]["inkscape"]
            self.assertGreater(pixels["inside"], 0)
            self.assertEqual(pixels["outside"], 0)
            self.assertEqual(pixels["expected_mismatch"], 0)
            bad = await self.call(client, "svg_verify_edit", before="in.svg", after="both.svg", box=BOX)
            self.assertEqual(bad["status"], "failed")
            self.assertGreater(bad["engines"]["inkscape"]["outside"], 0)
            exported = await self.call(client, "svg_verify_export",
                                       path="reviews/probe/candidate.svg", out="reviews/reopened")
            self.assertEqual(exported["status"], "ready", exported)
            self.assertIs(exported["export_verified"], True)
            self.assertEqual(exported["engines"]["inkscape"]["changed"], 0)
            self.assertEqual((folder / "candidate.svg").read_bytes(), candidate)

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    async def test_checked_edit_and_picker(self):
        async with connected(self.workspace) as client:
            found = await self.call(client, "svg_targets", path="in.svg", out="ui", lang="zh")
            self.assertEqual(found["picker"], "index.html")
            self.assertTrue((self.workspace/"ui"/"index.html").is_file())
            plan = dict(schema="svg-verify/1", source_sha256=hashlib.sha256(SOURCE).hexdigest(),
                        op="fill", value="#f02953", target="left")
            (self.workspace/"plan.json").write_text(json.dumps(plan))
            result = await self.call(client, "svg_edit", path="in.svg", plan="plan.json",
                                     after="edited.svg", out="external")
            self.assertEqual(result["status"], "ready", result)
            self.assertTrue((self.workspace/"external"/"candidate.svg").is_file())
            rejected = await self.call(client, "svg_edit", path="in.svg",
                                       request="Set fill of #left to #f02953", after="both.svg", out="bad")
            self.assertEqual(rejected["status"], "failed")
            self.assertFalse((self.workspace/"bad"/"candidate.svg").exists())

    @unittest.skipUnless(shutil.which("inkscape"), "requires Inkscape")
    async def test_reference_workflow(self):
        examples=Path(__file__).resolve().parents[1]/"examples"
        for item in ("repair.svg","reference.png"):
            shutil.copyfile(examples/item,self.workspace/item)
        async with connected(self.workspace) as client:
            common={"path":"repair.svg","reference":"reference.png"}
            measure=await self.call(client,"svg_compare",**common)
            self.assertGreater(measure["engines"]["inkscape"]["before"]["mae"],0)
            diagnose=await self.call(client,"svg_diagnose",**common)
            self.assertTrue(diagnose["regions"][0]["targets"])
            for key, bad in (("max_mae", True), ("max_mae", False), ("limit", True),
                             ("protected", [[0, 0, 640, 320]]),
                             ("box", [False, 0, 640, 320]), ("protect", [[True, 1, 2, 2]])):
                args = {**common, "max_mae": 0, "out": "must-not-exist", key: bad}
                response = await client.call_tool("svg_deliver", arguments=args)
                self.assertTrue(response.isError, (key, bad))
                self.assertFalse((self.workspace / "must-not-exist").exists())
            repair=await self.call(client,"svg_repair",**common,out="new")
            if repair["status"]=="needs_review" and "librsvg" in str(repair["reasons"]):
                self.skipTest("requires librsvg")
            self.assertEqual(repair["outcome"],"improved",repair)
            passed=await self.call(client,"svg_deliver",path="new/candidate.svg",
                                   reference="reference.png",max_mae=0, out="delivery")
            self.assertTrue(passed["deliverable"])
            self.assertEqual(passed["candidate_sha256"],repair["candidate_sha256"])

    async def test_workspace_and_output_guards(self):
        existing = self.workspace / "old"
        existing.mkdir()
        marker = existing / "report.json"
        marker.write_bytes(b"keep")
        cases = [
            ("svg_compare", {"path":"in.svg", "reference":"../ref.png"}),
            ("svg_repair", {"path":"in.svg", "reference":"ref.png", "out":"../escaped"}),
            ("svg_targets", {"path":"in.svg", "out":"../escaped"}),
            ("svg_edit", {"path":"in.svg", "plan":"../plan.json"}),
            ("svg_edit", {"path":"in.svg", "request":"Turn the rectangle blue", "after":"../outside.svg"}),
            ("svg_check", {"path": "../outside.svg"}),
            ("svg_check", {"path": str(self.root / "outside.svg")}),
            ("svg_check", {"path": str(self.workspace / "in.svg")}),
            ("svg_targets", {"path": "old/../in.svg"}),
            ("svg_test_editability", {**PROBE, "out": "../escaped"}),
            ("svg_verify_edit", {**VERIFY, "before": "../outside.svg"}),
            ("svg_verify_edit", {**VERIFY, "after": "../outside.svg"}),
            ("svg_verify_edit", {**VERIFY, "expect": "../outside.svg"}),
            ("svg_verify_export", {"path": "in.svg", "out": "old"}),
            ("svg_verify_export", {"path": "in.svg", "out": str(self.root / "escaped")}),
        ]
        async with connected(self.workspace) as client:
            for name, args in cases:
                with self.subTest(name=name, arguments=args):
                    result = await client.call_tool(name, arguments=args)
                    self.assertTrue(result.isError, result.content)
            # Rejection must not terminate the stdio session.
            self.assertEqual((await self.call(client, "svg_check", path="in.svg"))["status"], "ready")
        self.assertFalse((self.root / "escaped").exists())
        self.assertEqual(marker.read_bytes(), b"keep")
        self.assertEqual(list(existing.iterdir()), [marker])

    async def test_reject_symlinks_even_if_destination_is_local(self):
        try:
            (self.workspace / "alias.svg").symlink_to(self.workspace / "in.svg")
            (self.workspace / "parent").symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlinks unavailable in this environment: {exc}")
        async with connected(self.workspace) as client:
            for name, args in [
                ("svg_check", {"path": "alias.svg"}),
                ("svg_check", {"path": "parent/outside.svg"}),
                ("svg_verify_export", {"path": "in.svg", "out": "parent/escaped"}),
            ]:
                with self.subTest(name=name, arguments=args):
                    result = await client.call_tool(name, arguments=args)
                    self.assertTrue(result.isError, result.content)
        self.assertFalse((self.root / "escaped").exists())
