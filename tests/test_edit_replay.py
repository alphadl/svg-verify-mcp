"""Cross-check the edit replays with the frozen four-engine audit."""
import json
import unittest
from collections import Counter

from benchmarks.edit_replay import AUDIT, apply, cases, choose
from benchmarks.edit_summary import classify
from svg_verify.model import parse


class EditReplayTest(unittest.TestCase):
    def test_replay_ledger(self):
        folder = AUDIT.parent / "edits"
        data = json.loads((folder / "results.json").read_bytes())
        rows = data["rows"]
        self.assertEqual([r["id"] for r in rows], [r["id"] for r in cases()])
        self.assertEqual(Counter(r["result"] for r in rows), dict(
            root=118, missing=63, spill=7, retargeted=4, same=31, mixed=9, inconclusive=2))
        for row in rows:
            self.assertEqual(row["result"], classify(row))
            self.assertEqual(len(row["pixels"]), 4)
            for source, default, delta, spill, miss, pre, post in row["pixels"]:
                self.assertEqual(source - miss, default - spill)
                self.assertGreaterEqual(delta, spill + miss)
                self.assertEqual((pre, post), (0, 0))
            if row["result"] in ("spill", "retargeted"):
                self.assertEqual(row["hits"], [1, 1, 1])
                self.assertTrue(row["customMatch"])
        single = json.loads((folder / "minimal.json").read_bytes())
        self.assertEqual([s["id"] for s in single], [r["id"] for r in rows
                                                     if r["result"] in ("spill", "retargeted")])
        self.assertEqual(Counter(s["disabled"] for s in single), dict(mergePaths=7, removeEmptyText=4))
        for item in single:
            self.assertEqual(item["beforeAfterDifferences"], [[0, 0]] * 4)
        flags = json.loads((folder / "flags.json").read_bytes())
        pairs = flags["pairs"]
        self.assertEqual(len({r["right"] for r in pairs}), 39)
        self.assertEqual(sum(bool(r["default"][1]) for r in pairs), 25)
        for pair in pairs:
            self.assertFalse(any(pair["alone"].values()) or pair["default"][0])
            self.assertFalse(any(pair["renamed"] + pair["kept"]))

    def test_official_outlines(self):
        from benchmarks.outline_export import outline

        rows = json.loads((AUDIT.parent / "edits/outlines.json").read_bytes())
        self.assertEqual(len(rows), 10)
        self.assertEqual([r["id"] for r in rows], [c["id"] for c in cases() if c["category"] == "emoji"])
        for row in rows:
            self.assertGreater(min(row["hits"][0], row["hits"][2]), 0)
            self.assertEqual(row["hits"][1], 0)
            for engine in ("librsvg", "resvg"):
                self.assertEqual(row[engine]["before"], [0, 0, 0])
                src, default, kept = row[engine]["after"]
                self.assertEqual((src, kept), (0, 0))
                self.assertGreater(default, 0)
        data = (b'<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72">'
                b'<g id="color"/><g id="skin-shadow"/><g id="line"/></svg>')
        result, count = outline(data)
        self.assertEqual(count, 2)
        self.assertEqual(set(parse(result).ids), {"line"})

    def test_empty_tick_and_duplicate_target(self):
        def doc(contents):
            return parse(('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="32">'
                          + contents + '</svg>').encode())
        group = '<g aria-label="x-axis tick label"><text>A</text><text>B</text><text/><text>D</text></g>'
        svg = doc(group)
        probe = choose(svg, dict(category="plot", id="extra-plot-078"))
        self.assertEqual(apply(svg, probe), 1)
        self.assertEqual(svg.texts(), ["A", "B", "400k", "D"])
        moved = doc(group.replace("<text/>", ""))
        self.assertEqual(apply(moved, probe), 1)
        self.assertEqual(moved.texts(), ["A", "B", "400k"])
        ambiguous = doc(group * 2)
        self.assertEqual(apply(ambiguous, probe), 2)
        self.assertNotIn("400k", ambiguous.texts())
