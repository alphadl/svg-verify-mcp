"""Build the static gallery data from recorded measurements, without network access."""
import json
from hashlib import sha256
from pathlib import Path

from benchmarks.repair import pairs, summary

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/repair/results.js"


def build():
    run = json.loads((ROOT / "benchmarks/repairs.json").read_bytes())
    rows = run["rows"]
    if summary(rows) != run["summary"]:
        raise ValueError("Recorded totals do not match the measurements.")
    paired = json.loads((ROOT / "benchmarks/versus-040.json").read_bytes())
    digest = sha256((ROOT / "benchmarks/repairs.json").read_bytes()).hexdigest()
    if paired["candidate_sha256"] != digest:
        raise ValueError("Regenerate the v0.4.0 comparison after updating the measurements.")
    comparisons = {r["id"]: r["engines"] for r in paired["rows"]}
    gallery = []
    for row, (source, ref) in zip(rows, pairs(), strict=True):
        if (row["id"], row["source_sha256"], row["reference_sha256"]) != (
            source["id"], source["sha256"], ref["sha256"]
        ):
            raise ValueError("Gallery sources differ from the pinned inputs.")
        item = {k: row[k] for k in ("id", "category", "status", "outcome", "edits", "reasons", "patches")}
        item["paired"] = {k: {z: v[z] for z in ("baseline", "candidate", "result")}
                          for k,v in comparisons[row["id"]].items()}
        if row.get("chart", {}).get("detected"):
            item["chart"] = row.get("chart_after", row["chart"])["checks"]
        item.update(svg=source["url"], reference=ref["reference"])
        item["engines"] = {}
        for name, engine in row["engines"].items():
            values = {k: engine[k] for k in ("outside", "changed") if k in engine}
            for stage in ("before", "after"):
                if stage in engine:
                    values[stage] = {k: engine[stage][k] for k in ("abs_error", "mae", "edge_mae", "significant_pixels")}
            item["engines"][name] = values
        if "followup" in row:
            item["second_edit"] = row["followup"]["changed_per_box"]
        gallery.append(item)
    data = {"summary": run["summary"], "rows": gallery}
    return "window.REPAIR_RESULTS = " + json.dumps(data, separators=(",", ":"), allow_nan=False) + ";\n"


if __name__ == "__main__":
    OUTPUT.write_text(build(), encoding="utf-8")
