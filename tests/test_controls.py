"""Audit controlled faults separately from the scores on unmodified images."""
from collections import Counter
import json
from pathlib import Path
import unittest

from benchmarks.repair import pairs
from benchmarks.versus import BASELINE_SHA256, summary

DATA = Path(__file__).parents[1] / "benchmarks"


def read(name):
    return json.loads((DATA / name).read_bytes())


class ControlEvidence(unittest.TestCase):
    def controls(self, name):
        inputs = {source["id"]: source["sha256"] for source, _ in pairs()}
        data = read(name + "-controls.json")
        self.assertEqual(len(data["rows"]), len({r["id"] for r in data["rows"]}))
        for row in data["rows"]:
            self.assertEqual(row["original_sha256"], inputs[row["id"]])
        return data

    def test_curve_omissions(self):
        data = self.controls("curve")
        self.assertEqual(data["files"], len(data["rows"]))
        self.assertEqual(data["outcomes"], Counter(r["outcome"] for r in data["rows"]))
        for row in data["rows"]:
            fixed = row["outcome"] == "improved"
            self.assertEqual(bool(row["candidate_sha256"]), fixed)
            self.assertEqual(set(row["engines"]), {"inkscape", "librsvg"})
            for e in row["engines"].values():
                if fixed:
                    self.assertLess(e["result"], e["damaged"])
                    self.assertEqual(e["outside"], 0)
                else:
                    self.assertEqual(e["result"], e["damaged"])
                self.assertAlmostEqual(e["reduction"], 1 - e["result"] / e["damaged"])

    def test_multiline_offsets(self):
        data = self.controls("reflow")
        trials = [v for r in data["rows"] for v in r["variants"]]
        total = data["summary"]
        self.assertEqual(len(trials), total["variants"])
        for key in ("injected", "exact", "withheld", "off_target"):
            self.assertEqual(sum(t[key] for t in trials), total[key])
        for t in trials:
            self.assertEqual(t["off_target"], 0)
            self.assertEqual(t["exact"] + t["withheld"], t["injected"])
        self.assertEqual(sum(t["withheld"] == 0 for t in trials), total["fully_restored_variants"])

    def test_isolated_object_moves(self):
        data = self.controls("match")
        rows = data["rows"]
        self.assertEqual(data["files"], len(rows))
        for k, count in data["outcomes"].items():
            self.assertEqual(count, sum(r["placement"] == k for r in rows))
        self.assertEqual(data["attempted"], len(rows) - data["outcomes"]["skipped"])
        for r in rows:
            if r["placement"] != "exact":
                continue
            self.assertTrue(r["same_object_inverse"] and r["export_verified"])
            self.assertTrue(r["undo_verified"] and r["followup_verified"])
            self.assertEqual(set(r["engines"]), {"inkscape", "librsvg"})
            for e in r["engines"].values():
                self.assertEqual(e["pixels_vs_intact"], 0)
                self.assertLess(e["after"], e["before"])
                for k in ("outside", "matched_regressions", "near_regressions",
                          "export_drift", "reedit_drift"):
                    self.assertEqual(e[k], 0)

    def test_baseline_received_identical_faults(self):
        expected = {}
        for kind in ("curve", "reflow", "match"):
            for row in self.controls(kind)["rows"]:
                if row.get("placement") == "skipped":
                    continue
                for item in row.get("variants", [row]):
                    digest = item.get("damaged_sha256", item.get("source_sha256"))
                    expected[kind, item["id"]] = (digest, row["reference_sha256"])
        old = read("controls-040.json")
        self.assertEqual(old["version"], "0.4.0")
        self.assertEqual(old["outcomes"], Counter(r["outcome"] for r in old["rows"]))
        for item in old["rows"]:
            self.assertEqual(expected.pop((item["kind"], item["id"])),
                             (item["input_sha256"], item["reference_sha256"]))
            self.assertEqual(set(item["engines"]), {"inkscape", "librsvg"})
            for before, after in item["engines"].values():
                self.assertEqual(after < before, item["outcome"] == "improved")
                self.assertLessEqual(after, before)
        self.assertFalse(expected)

    def test_paired_summary_matches_the_original_files_only(self):
        data = read("versus-040.json")
        self.assertEqual(data["baseline_sha256"], BASELINE_SHA256)
        self.assertEqual(data["summary"], summary(data["rows"]))
        run = read("repairs.json")
        self.assertEqual(len(data["rows"]), 60)
        for paired, raw in zip(data["rows"], run["rows"], strict=True):
            self.assertEqual(paired["id"], raw["id"])
            self.assertEqual(paired["candidate"], raw["outcome"])
            self.assertEqual(paired["candidate_edits"], raw["edits"])
            for engine, record in raw["engines"].items():
                expected = record.get("after", record["before"])
                self.assertEqual(paired["engines"][engine]["candidate"], expected["abs_error"])
