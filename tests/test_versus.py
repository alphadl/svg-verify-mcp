"""Verify paired scoring without downloading source images or starting renderers."""
import copy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from benchmarks import versus


def _page(name, original, after=None):
    row = dict(id=name, category="test", source_sha256="svg", reference_sha256="image",
               outcome="withheld", size=[8, 8], alignment={"mode": "contain"},
               edits=0, patches=[], engines={})
    if original is None:
        row["outcome"] = "blocked"
        return row
    if after is not None:
        row.update(outcome="improved", edits=1, patches=[{"attr": "fill"}])
    for engine in versus.ENGINES:
        scores = dict(version="1", before=dict(abs_error=original, edge_mae=1, significant_pixels=1))
        if after is not None:
            scores["after"] = dict(abs_error=after, edge_mae=1, significant_pixels=1)
        row["engines"][engine] = scores
    return row


def _report(rows):
    return json.dumps({"rows": rows, "summary": {"edits": 999}}).encode()


class PairedTests(unittest.TestCase):
    def setUp(self):
        self.old = _report([_page("a", 1000, 900), _page("b", 100, 90),
                            _page("c", 0), _page("d", None)])
        self.rows = [_page("a", 1000, 800), _page("b", 100), _page("c", 0), _page("d", None)]
        self.rows[0]["patches"] = [{"attr": "insert"}, {"attr": "transform", "kind": "text"}]
        self.rows[0]["edits"] = 2
        self.rows[0]["engines"]["inkscape"]["after"].update(edge_mae=2, significant_pixels=3)
        self.rows[0]["engines"]["librsvg"]["after"]["abs_error"] = 900

    def compare(self, rows):
        with patch.object(versus, "BASELINE_SHA256", sha256(self.old).hexdigest()):
            return versus.compare(self.old, _report(rows))

    def test_rejects_unpinned_baseline(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            versus.compare(self.old, _report(self.rows))

    def test_weighted_full_page_scores_and_per_engine_outcomes(self):
        result = self.compare(self.rows[::-1])
        self.assertEqual(["a", "b", "c", "d"], [r["id"] for r in result["rows"]])
        self.assertEqual({}, result["rows"][3]["engines"])
        self.assertEqual(-10, result["rows"][1]["engines"]["inkscape"]["saved"])
        stats = result["summary"]
        self.assertEqual((4, 3), (stats["total"], stats["compared"]))
        self.assertEqual((2, 1), (stats["baseline_improved"], stats["candidate_improved"]))
        self.assertEqual(2, stats["candidate_edits"])
        self.assertEqual({"insert": 1, "layout": 1}, stats["candidate_operations"])
        ink = stats["engines"]["inkscape"]
        self.assertEqual((1, 1, 1), (ink["wins"], ink["ties"], ink["losses"]))
        self.assertEqual(110 / 1100, ink["baseline_reduction"])
        self.assertEqual(200 / 1100, ink["candidate_reduction"])
        self.assertEqual(90, ink["saved"])
        self.assertEqual(1, ink["candidate_edge_regressions"])
        self.assertEqual(1, ink["candidate_significant_regressions"])
        rsvg = stats["engines"]["librsvg"]
        self.assertEqual((0, 2, 1), (rsvg["wins"], rsvg["ties"], rsvg["losses"]))
        self.assertEqual(0, rsvg["candidate_edge_regressions"])

    def test_rejects_missing_duplicate_or_unpaired_evidence(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[0]], self.rows[:3] + [_page("x", None)]):
            with self.assertRaisesRegex(ValueError, "IDs"):
                self.compare(rows)
        for key in ("source_sha256", "reference_sha256", "alignment", "size", "engines", "edits"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.compare([dict(self.rows[0], **{key: 0 if key == "edits" else {}}), *self.rows[1:]])
        for key in ("before", "version", "after"):
            rows = copy.deepcopy(self.rows)
            engine = rows[0]["engines"]["librsvg"]
            if key == "before":
                engine["before"]["abs_error"] += 1
            elif key == "version":
                engine["version"] = "2"
            else:
                del engine["after"]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.compare(rows)


if __name__ == "__main__":
    unittest.main()
