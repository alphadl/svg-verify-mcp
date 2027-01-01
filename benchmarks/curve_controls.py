"""Controlled path omissions in ten pinned SVGs, separate from the original pairs.

This is a selected diagnostic set. Each target is an Inkscape rendering of
an intact gallery SVG. The solver receives that PNG and a copy missing one
existing curved path. It receives neither the target path nor its location.
A recovered run may cover only part of an omitted path.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree as ET

from .fetch import check_hash, manifest
from svg_verify.model import SVG, parse, sha
from svg_verify.reference import metrics, rgb
from svg_verify.render import render
from svg_verify.repair import run_reference


# Exploratory selection of native curved paths across four gallery categories.
# Index is the zero-based position in the parsed source, including its root.
CASES = [
    ("science-05", 59), ("cad-07", 38), ("cad-12", 18), ("architecture-06", 58),
    ("science-09", 32), ("science-04", 88), ("architecture-02", 138), ("cad-11", 16),
    ("charts-11", 37), ("science-06", 67),
]


def evaluate(job):
    path, entry, index = job
    raw = path.read_bytes()
    check_hash(raw, entry)
    doc = parse(raw)
    selected = list(doc.root.iter())[index]
    if selected.tag != SVG+"path" or not any(c in selected.get("d", "") for c in "QqCc"):
        raise ValueError("Expected a native quadratic or cubic path")
    selected.getparent().remove(selected)
    damaged = ET.tostring(doc.root, encoding="UTF-8")
    goal = rgb(render(raw, *doc.size, "inkscape"))
    buf = BytesIO()
    goal.save(buf, "PNG")
    with TemporaryDirectory() as tmp:
        out = Path(tmp)/"review"
        result = run_reference(damaged, buf.getvalue(), out=out)
        destination = out/"candidate.svg"
        approved = result["outcome"] == "improved"
        if approved != destination.is_file() or sha(damaged) != result["source_sha256"]:
            raise ValueError("Inconsistent repair evidence")
        saved = destination.read_bytes() if approved else damaged
        changes = result["edits"]
        if approved and (sha(saved) != result["candidate_sha256"]
                         or not result["reversible"] or not result["export_verified"]
                         or not result["followup"]["restored"]):
            raise ValueError("Missing candidate evidence")
        operations = Counter(e.get("curve",e["attr"]) for e in changes)
        row = dict(id=entry["id"], removed_path_index=index, original_sha256=entry["sha256"],
                   damaged_sha256=sha(damaged), reference_sha256=sha(buf.getvalue()),
                   candidate_sha256=result.get("candidate_sha256"), outcome=result["outcome"],
                   reasons=result["reasons"], operations=dict(operations),
                   cubic_segments=sum(e["value"]["d"].count("C") for e in changes if e["attr"]=="insert"),
                   engines={})
        for engine in ("inkscape","librsvg"):
            report = result["engines"][engine]
            intact = rgb(render(raw,*doc.size,engine))
            candidate = rgb(render(saved,*doc.size,engine))
            before = report["before"]["abs_error"]
            after = metrics(goal,candidate)["abs_error"]
            if before <= 0 or after != report.get("after",report["before"])["abs_error"]:
                raise ValueError("The omission was invisible or could not be remeasured")
            if approved and (after >= before or any(report[k] for k in (
                    "outside","matched_regressions","near_regressions","export_drift","reedit_drift"))):
                raise ValueError("Candidate violates a visual check")
            row["engines"][engine] = dict(version=report["version"],
                intact=metrics(goal,intact)["abs_error"], damaged=before, result=after,
                reduction=(before-after)/before, outside=report.get("outside"))
        print(entry["id"], result["outcome"],dict(operations),flush=True)
        return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--jobs",type=int,default=2,choices=range(1,5))
    args = parser.parse_args()
    sources = {entry["id"]:entry for entry in manifest()}
    tasks = [(args.corpus/(entry["id"]+".svg"),entry,index) for name,index in CASES
             for entry in [sources["usvg-"+name]]]
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(evaluate,tasks))
    report = dict(method="One native curved path removed from each selected SVG. "
                  "Full-page absolute RGB error against the intact SVG rendered in Inkscape. "
                  "Unchanged files retain the damaged score. Separate from original gallery pairs.",
                  files=len(rows), outcomes=dict(Counter(r["outcome"] for r in rows)), rows=rows)
    with args.output.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,ensure_ascii=True,indent=2,allow_nan=False)
        stream.write("\n")


if __name__=="__main__":
    main()
