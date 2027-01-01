"""Audit the frozen original-byte results without fetching any artwork."""
import json
from pathlib import Path
import unittest

from benchmarks import labels, originals
from benchmarks.fetch import manifest

BASE = Path(__file__).resolve().parents[1]/"benchmarks"


class ReplayTests(unittest.TestCase):
    def assert_gated(self, result):
        if result["status"] != "ready":
            self.assertIn(result["status"], ("failed","needs_review"))
            self.assertTrue(result["reasons"])
            return
        self.assertTrue(result["export_verified"])
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["checks"], dict.fromkeys([
            "requested_content", "locality", "visibility", "export", "reedit"], "ready"))
        self.assertRegex(result["candidate_sha256"], "^[a-f0-9]{64}$")
        self.assertRegex(result["reedit_sha256"], "^[a-f0-9]{64}$")
        self.assertNotEqual(result["candidate_sha256"], result["reedit_sha256"])
        self.assertEqual(set(result["engines"]), {"inkscape", "librsvg"})
        for engine in result["engines"].values():
            for k in ("outside","export_drift","reedit_outside","reedit_export_drift"):
                self.assertEqual(engine[k], 0)
            self.assertGreater(engine["inside"], 0)
            self.assertGreater(engine["reedit_inside"], 0)
            if "visibility" in engine:
                self.assertEqual(engine["visibility"]["missing_pixels"], 0)
                self.assertGreater(engine["visibility"]["ink_pixels"], 0)
            else:
                self.assertGreater(engine["paint_pixels"], 0)

    def test_frozen_replay(self):
        report = json.loads((BASE/"originals.json").read_bytes())
        rows = report["rows"]
        self.assertEqual(report["summary"], originals.summary(rows))
        sources = manifest()
        old = json.loads((BASE/"results.json").read_bytes())["rows"]
        self.assertEqual([x["id"] for x in sources],[x["id"] for x in rows])
        self.assertEqual(len(rows), 100)
        self.assertEqual(sum(r["count"] for r in rows),8173)
        self.assertEqual(report["summary"]["tasks"], 95)
        self.assertEqual(report["summary"]["located"], 95)
        for item, r, prev in zip(sources, rows, old):
            self.assertEqual(r["id"],prev["id"])
            self.assertEqual(item["sha256"],r["sha256"])
            self.assertEqual(item["source"],r["source"])
            if "request" not in prev:
                self.assertNotIn("fixed", r)
                continue
            self.assertEqual("probe-"+str(r["task_index"]), prev["request"]["target"])
            self.assertEqual(r["selected"], "sv-"+item["sha256"][:12]+"-"+str(r["task_index"]))
            self.assertEqual(r["op"],prev["request"]["op"])
            self.assertEqual(r["old_status"],prev["probe"]["status"])
            self.assertEqual(r["fixed"]["box"], prev["request"]["box"])
            self.assert_gated(r["fixed"])
            self.assert_gated(r["auto"])

    def test_literal_requests_have_no_wrong_delivery(self):
        report = json.loads((BASE/"labels.json").read_bytes())
        tasks = [r for r in json.loads((BASE/"originals.json").read_bytes())["rows"] if r.get("op")=="text"]
        self.assertEqual(len(report["rows"]),27)
        self.assertEqual(report["summary"],labels.summary(report["rows"]))
        self.assertEqual([t["id"] for t in tasks],[r["id"] for r in report["rows"]])
        for row, original in zip(report["rows"],tasks):
            self.assertEqual(row["sha256"],original["sha256"])
            self.assertEqual(row["expected"], original["selected"])
            self.assertEqual(row["en"]["status"], row["zh"]["status"])
            for lang in ("en","zh"):
                self.assert_gated(row[lang])
                if row[lang]["status"] == "ready":
                    self.assertEqual(row[lang]["selected"],row["expected"])
                    self.assertEqual(row[lang]["candidate_sha256"],original["auto"]["candidate_sha256"])
