"""The public explorer and the downloadable summary must tell the same story."""
import json
from pathlib import Path
import unittest

from benchmarks.fetch import manifest
from benchmarks.summarize_audit import summarize


class ScaleTest(unittest.TestCase):
    def test_join_and_status_invariants(self):
        root = Path(__file__).resolve().parents[1]
        rows = []
        for i in range(10):
            part = json.loads((root / "docs/audit" / f"part-{i}.json").read_bytes())
            self.assertEqual(len(part), 100)
            rows.extend(part)
        inputs = manifest(scale=True)
        self.assertEqual(inputs[:100], manifest())
        self.assertEqual(len(rows), len(inputs))
        for r, entry in zip(rows, inputs):
            self.assertEqual((r["id"], r["original"], r["url"]),
                             (entry["id"], entry["sha256"], entry["url"]))
            self.assertRegex(r["optimized"], r"^[0-9a-f]{64}$")
            self.assertEqual(r["base"], r["counts"][:2])
            if r["source"] == r["output"] == "ready":
                self.assertTrue(all(type(n) is int and n >= 0 for n in r["counts"] + r["large"]))
                self.assertEqual(r["status"], "needs_review" if r["findings"] or any(r["counts"]) else "ready")
            else:
                self.assertEqual(r["status"], "failed")
                self.assertEqual(r["counts"], [None]*4)
        expected = json.loads((root / "benchmarks/scale.json").read_bytes())
        self.assertEqual(len(expected.pop("engines")), 4)
        self.assertEqual(expected, summarize(rows))
