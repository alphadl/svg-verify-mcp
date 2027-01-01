"""ComfyUI adapter tests. No endpoint, torch or model weights required."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from integrations import comfyui as pack
from integrations.comfyui.install import install
from svg_verify.model import sha

DIR = Path(pack.__file__).parent
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SAMPLE = (EXAMPLES/"bolts.svg").read_text("utf-8")
BOX = "226,46,254,74"


class Blocked:
    def __init__(self, message):
        self.message = message


class NodeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inputs = self.root/"input"
        self.inputs.mkdir()
        modules = patch.dict(sys.modules, {
            "folder_paths":SimpleNamespace(get_input_directory=lambda: str(self.inputs)),
            "comfy_execution.graph_utils":SimpleNamespace(ExecutionBlocker=Blocked),
        })
        modules.start()
        self.addCleanup(modules.stop)

    def test_schema_and_demo_links(self):
        self.assertEqual(len(pack.NODE_CLASS_MAPPINGS),5)
        graph = json.loads((DIR/"probe-demo.json").read_text("utf-8"))
        nodes = {node["id"]:node for node in graph["nodes"]}
        for node in graph["nodes"]:
            if node["type"] == "PreviewAny":  # Built into ComfyUI
                self.assertEqual(node["inputs"][0]["name"], "source")
                continue
            cls = pack.NODE_CLASS_MAPPINGS[node["type"]]
            self.assertEqual(cls.RETURN_TYPES,tuple(i["type"] for i in node["outputs"]))
            self.assertTrue(callable(getattr(cls(),cls.FUNCTION)))
        for idx, src, slot, dst, port, kind in graph["links"]:
            self.assertEqual(nodes[dst]["inputs"][port]["link"], idx)
            self.assertIn(idx, nodes[src]["outputs"][slot]["links"])
            self.assertIn(nodes[dst]["inputs"][port]["type"], (kind, "*"))
            self.assertEqual(nodes[src]["outputs"][slot]["type"], kind)
        api = json.loads((DIR/"baidu-api.json").read_text("utf-8"))
        self.assertEqual(api["4"]["inputs"]["svg"], ["3",0])
        self.assertEqual(api["4"]["inputs"]["unlimited_info"], ["3",2])
        self.assertEqual(api["5"]["inputs"]["svg"], ["4",2])

    def test_install_and_import_without_overwrite(self):
        custom = self.root/"custom_nodes"
        custom.mkdir()
        dst = install(custom)
        spec = importlib.util.spec_from_file_location("svg_verify_test_pack", dst/"__init__.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(set(mod.NODE_CLASS_MAPPINGS),set(pack.NODE_CLASS_MAPPINGS))
        self.assertEqual((dst/"probe-demo.json").read_bytes(),(DIR/"probe-demo.json").read_bytes())
        with self.assertRaises(FileExistsError):
            install(custom)
        with self.assertRaises(ValueError):
            install(self.inputs)

    def test_restricted_file_input_and_cache_key(self):
        node = pack.SVGVerifyLoad()
        self.assertEqual(node.load("demo:bolts"),(SAMPLE,))
        target = self.inputs/"art.svg"
        target.write_bytes(SAMPLE.encode())
        self.assertEqual(node.load(target.name),(SAMPLE,))
        self.assertEqual(node.IS_CHANGED(target.name),sha(target.read_bytes()))
        for invalid in ("../art.svg","folder/art.svg",str(target),"F:\\art.svg",".hidden.svg","file.txt"):
            with self.assertRaises(ValueError):
                node.load(invalid)
        try:
            (self.inputs/"link.svg").symlink_to(target)
        except OSError:
            return
        with self.assertRaises(ValueError):
            node.load("link.svg")

    def test_truncated_or_unknown_generation_info_is_blocked(self):
        gate = pack.SVGVerifyExport()
        with patch.object(pack,"run") as native:
            for info in ["truncated=True","", "truncated=False, truncated=True", "unknown"]:
                result = gate.evaluate(SAMPLE, unlimited_info=info)
                self.assertFalse(result["result"][1])
                self.assertIsInstance(result["result"][2],Blocked)
                self.assertEqual(result["ui"]["text"][0],result["result"][0])
            native.assert_not_called()

    def test_validation_and_review_never_release_a_candidate(self):
        self.assertFalse(pack.SVGVerifyCheck().evaluate("bad")["result"][1])
        self.assertTrue(pack.SVGVerifyCheck().evaluate(SAMPLE)["result"][1])
        self.assertFalse(pack.SVGVerifyCompare().evaluate(SAMPLE,SAMPLE,"bad")["result"][1])
        for report in [dict(status="needs_review",export_verified=True),
                       dict(status="ready",export_verified=False),
                       dict(status="failed",export_verified=True)]:
            with patch.object(pack,"run",return_value=report):
                r = pack.SVGVerifyExport().evaluate(SAMPLE)["result"]
                self.assertFalse(r[1])
                self.assertIsInstance(r[2],Blocked)

    @unittest.skipUnless(shutil.which("inkscape"),"requires Inkscape")
    def test_shared_local_and_saved_outputs(self):
        gate = pack.SVGVerifyExport()
        r = gate.evaluate(SAMPLE,unlimited_info="0.2s, tokens=55, truncated=False, elements=20")["result"]
        self.assertTrue(r[1], r[0])
        self.assertEqual(json.loads(r[0])["candidate_sha256"], sha(r[2].encode()))
        probe = pack.SVGVerifyProbe()
        report,ready,output = probe.evaluate(SAMPLE,"target","fill","#0568ff",BOX,False,"#ad7d44")["result"]
        self.assertTrue(ready,report)
        self.assertEqual(json.loads(report)["engines"]["inkscape"]["outside"],0)
        rejected = probe.evaluate(SAMPLE,"unknown","fill","#0568ff",BOX)["result"]
        self.assertIsInstance(rejected[2],Blocked)
        compare = pack.SVGVerifyCompare()
        self.assertTrue(compare.evaluate(SAMPLE,output,BOX,expected=output)["result"][1])
        shared = (EXAMPLES/"shared.svg").read_text("utf-8")
        rejected = compare.evaluate(SAMPLE,shared,BOX)["result"]
        self.assertFalse(rejected[1])
        self.assertGreater(json.loads(rejected[0])["engines"]["inkscape"]["outside"],0)


if __name__ == "__main__":
    unittest.main()
