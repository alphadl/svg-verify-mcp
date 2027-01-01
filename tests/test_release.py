from collections import Counter
import json
from pathlib import Path
from unittest import TestCase
from benchmarks.fetch import manifest

ROOT=Path(__file__).resolve().parents[1]


class BenchmarkReportTests(TestCase):
    def test_recompute_counts_from_published_rows(self):
        files=manifest()
        report=json.loads((ROOT/"benchmarks/results.json").read_text("utf-8"))
        rows=report["rows"]
        self.assertEqual([r["id"] for r in rows],[f["id"] for f in files])
        for r,f in zip(rows,files):
            self.assertEqual(r["source"],f["source"])
            self.assertEqual(r["category"],f["category"])
            if "control" in r:
                engines=r["control"]["engines"]
                self.assertEqual(set(engines),{"inkscape","librsvg"})
                self.assertEqual(r["detected"],all(s["inside"]>0 and s["outside"]>0
                                                     for s in engines.values()))
            for field in ("positive","probe","export"):
                if r.get(field,{}).get("status")=="ready":
                    evidence=r[field]["engines"]
                    self.assertEqual(len(evidence),2)
                    for stats in evidence.values():
                        self.assertEqual(stats["outside"],0)
                        if field=="export":
                            self.assertEqual(stats["changed"],0)
                        else:
                            self.assertGreater(stats["inside"],0)
                        if field=="probe" and r["request"]["op"]!="text":
                            self.assertGreater(stats["paint_pixels"],0)
        s=report["summary"]
        self.assertEqual(s["total"],len(files))
        self.assertEqual(s["check_ready"],sum(r["check"]=="ready" for r in rows))
        for key in ("probe","positive","export"):
            self.assertEqual(s[key+"_ready"],sum(r.get(key,{}).get("status")=="ready" for r in rows))
        self.assertEqual(s["controls_detected"],sum(bool(r.get("detected")) for r in rows))
        self.assertEqual(s["controls_run"],sum("control" in r for r in rows))
        self.assertEqual(s["probes_run"],sum("probe" in r for r in rows))
        self.assertEqual({i["name"]:i["count"] for i in s["sources"]},Counter(f["source"] for f in files))
        if (ROOT/"docs/results.js").exists():
            payload=(ROOT/"docs/results.js").read_text("utf-8").strip()
            self.assertEqual(json.loads(payload.removeprefix("window.SVG_RESULTS = ").removesuffix(";")),s)
