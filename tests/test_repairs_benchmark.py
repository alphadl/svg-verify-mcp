"""Audit published evidence offline, independently of the two rendering binaries."""
import json
import unittest

from benchmarks.repair import pairs, summary
from scripts.build_repair_site import build, OUTPUT, ROOT


class PublishedRepairTests(unittest.TestCase):
    def test_frozen_inputs_and_accepted_changes(self):
        data = json.loads((ROOT / "benchmarks/repairs.json").read_bytes())
        self.assertEqual(60, len(data["rows"]))
        self.assertEqual(summary(data["rows"]), data["summary"])
        for row, (source, ref) in zip(data["rows"], pairs(), strict=True):
            with self.subTest(pair=row["id"]):
                self.assertEqual(source["id"], row["id"])
                self.assertEqual(source["category"], row["category"])
                self.assertEqual(source["sha256"], row["source_sha256"])
                self.assertEqual(ref["sha256"], row["reference_sha256"])
                self.assertEqual(row["edits"], len(row["patches"]))
                if row["outcome"] == "blocked":
                    self.assertEqual({}, row["engines"])
                    self.assertEqual("failed", row["status"])
                    self.assertTrue(row["reasons"])
                else:
                    self.assertEqual({"inkscape", "librsvg"}, set(row["engines"]))
                    self.assertEqual("contain", row["alignment"]["mode"])
                if row["outcome"] != "improved":
                    self.assertFalse(row["edits"])
                    self.assertNotIn("candidate_sha256", row)
                    for engine in row["engines"].values():
                        self.assertNotIn("after", engine)
                    continue
                self.assertGreater(row["edits"], 0)
                self.assertEqual("ready", row["status"])
                self.assertTrue(row["reversible"] and row["export_verified"])
                self.assertNotEqual(row["source_sha256"], row["candidate_sha256"])
                for key in ("candidate_sha256", "reedit_sha256", "export_sha256"):
                    self.assertRegex(row[key], "^[a-f0-9]{64}$")
                probe = row["followup"]
                self.assertNotIn(probe["sha256"], [row["source_sha256"], row["candidate_sha256"]])
                self.assertTrue(probe["restored"])
                self.assertEqual(0, probe["outside"])
                self.assertFalse(probe["text_touched"])
                self.assertEqual(set(row["engines"]), set(probe["changed_per_box"]))
                for counts in probe["changed_per_box"].values():
                    self.assertEqual(row["edits"], len(counts))
                    self.assertTrue(all(n > 0 for n in counts))
                for edit, trial in zip(row["patches"], probe["values"], strict=True):
                    self.assertNotIn(trial, (edit["old"], edit["value"]))
                    self.assertIn(edit["attr"], ("transform", "fill", "stroke", "insert", "stop-color", "x", "y", "dy"))
                    self.assertNotEqual(edit["old"], edit["value"])
                for engine in row["engines"].values():
                    for key in ("outside", "matched_regressions", "near_regressions",
                                "export_drift", "reedit_drift"):
                        self.assertEqual(0, engine[key])
                    self.assertGreater(engine["changed"], 0)
                    delta = engine["before"]["abs_error"] - engine["after"]["abs_error"]
                    self.assertGreater(delta, 0)
                    self.assertEqual(delta, engine["local_before"] - engine["local_after"])

    def test_individual_followups_and_chart_links(self):
        from svg_verify.charts import regressions
        data = json.loads((ROOT / "benchmarks/repairs.json").read_bytes())
        records = json.loads((ROOT / "benchmarks/individual.json").read_bytes())
        self.assertEqual(len(records), data["summary"]["edits"])
        trials = iter(records)
        for row in data["rows"]:
            if row["edits"] and row["chart"]["detected"]:
                self.assertFalse(regressions(row["chart"], row["chart_after"]))
            for i, edit in enumerate(row["patches"]):
                trial = next(trials)
                self.assertEqual(row["id"], trial["id"])
                self.assertEqual(edit["index"], trial["index"])
                self.assertEqual(edit["box"], trial["box"])
                self.assertEqual(edit["attr"], trial["attribute"])
                self.assertEqual(row["followup"]["values"][i], trial["value"])
                for name in row["engines"]:
                    self.assertEqual(0, trial[name]["outside"])
                    self.assertEqual(row["followup"]["changed_per_box"][name][i], trial[name]["inside"])

    def test_website_is_derived_from_the_evidence(self):
        self.assertEqual(build(), OUTPUT.read_text(encoding="utf-8"))
