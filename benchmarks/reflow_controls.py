"""Controlled last-line shifts on the ten architecture SVGs.

Keep these tests separate from the unmodified gallery comparison. The reference
is an Inkscape rendering of the original SVG, not the paired upstream raster.
All variants and images live in memory. Only measurements are written.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
from pathlib import Path

from lxml import etree as ET

from benchmarks.fetch import check_hash, fetch, manifest
from svg_verify import __version__
from svg_verify.guard import patch
from svg_verify.model import SVG, parse, sha
from svg_verify.multiline import _rows
from svg_verify.reference import rgb
from svg_verify.render import render, version
from svg_verify.repair import run_reference


def variants(source):
    """Perturb the last row once per block. Indices never depend on temporary IDs."""
    for axis, delta in (("x", 6), ("vertical", 4)):
        doc = parse(source)
        nodes = {node: i for i, node in enumerate(doc.root.iter())}
        changes = []
        for parent in doc.root.iter(SVG + "text"):
            if not _rows(parent):
                continue
            line = parent[-1]
            attr = "x" if axis == "x" else ("dy" if line.get("dy") is not None else "y")
            original = line.get(attr)
            value = f"{float(original)+delta:g}"
            if abs(float(value)-float(original)-delta) > 1e-8:
                raise ValueError("The requested shift did not survive serialization.")
            line.set(attr, value)
            changes.append(dict(index=nodes[line], attr=attr, original=original, perturbed=value))
        if changes:
            yield axis, ET.tostring(doc.root, encoding="UTF-8"), changes


def measure(name, axis, data, reference, changes):
    report = run_reference(data, reference)
    if report["source_sha256"] != sha(data) or report["reference_sha256"] != sha(reference):
        raise ValueError("Unexpected input digest.")
    edits = report["edits"]
    if edits:
        if (report["outcome"] != "improved" or not report["export_verified"]
                or not report["reversible"] or not report["followup"]["restored"]
                or report["followup"]["outside"] or set(report["engines"]) != {"inkscape","librsvg"}):
            raise ValueError("Incomplete acceptance evidence.")
        for evidence in report["engines"].values():
            if (evidence["after"]["abs_error"] >= evidence["before"]["abs_error"]
                    or any(evidence[key] for key in ("outside","matched_regressions","near_regressions",
                                                       "export_drift","reedit_drift"))):
                raise ValueError("Unsafe accepted edit.")
        repaired = patch(data, edits)
        if sha(repaired) != report["candidate_sha256"] or parse(data).texts() != parse(repaired).texts():
            raise ValueError("Unexpected repaired file.")
    elif report["outcome"] != "withheld":
        raise ValueError("Unexpected control outcome.")

    pending = {(c["index"], c["attr"]): c for c in changes}
    off_target = []
    for edit in edits:
        row = pending.pop((edit["index"], edit["attr"]), None)
        if (row is not None and edit["kind"] == "tspan" and edit["old"] == row["perturbed"]
                and float(edit["value"]) == float(row["original"])):
            row["result"] = "exact"
        else:
            if row is not None:
                row["result"] = "off_target"
            off_target.append(dict(index=edit["index"], attr=edit["attr"]))
    for row in pending.values():
        row["result"] = "withheld"
    return dict(id=f"{name}-{axis}", axis=axis, outcome=report["outcome"],
                injected=len(changes), exact=sum(c["result"]=="exact" for c in changes),
                withheld=len(pending), off_target=len(off_target), off_target_edits=off_target,
                source_sha256=sha(data), candidate_sha256=report.get("candidate_sha256"),
                reasons=report["reasons"], changes=changes)


def run(args):
    folder, entry = args
    source = (folder / (entry["id"] + ".svg")).read_bytes()
    check_hash(source, entry)
    doc = parse(source)
    row = dict(id=entry["id"], original_sha256=sha(source), variants=[])
    trials = list(variants(source))
    if trials:
        reference = BytesIO()
        rgb(render(source, *doc.size, "inkscape")).save(reference, "PNG")
        row["reference_sha256"] = sha(reference.getvalue())
        for axis, data, changes in trials:
            result = measure(entry["id"], axis, data, reference.getvalue(), changes)
            row["variants"].append(result)
            print(result["id"], result["outcome"], result["exact"], "/", len(changes), flush=True)
    return row


def summarize(trials):
    totals = {key: sum(t[key] for t in trials) for key in ("injected","exact","withheld","off_target")}
    return dict(variants=len(trials), improved_variants=sum(t["outcome"]=="improved" for t in trials),
                fully_restored_variants=sum(t["exact"]==t["injected"] and not t["off_target"] for t in trials),
                withheld_variants=sum(t["outcome"]=="withheld" for t in trials), **totals)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2, choices=range(1,5))
    opts = parser.parse_args()
    if opts.output.exists() or opts.output.is_symlink():
        parser.error("Choose a new JSON file for the measurements.")
    entries = [e for e in manifest() if e["source"]=="Unlimited-SVG/Unlimited-SVG.github.io"
               and e["category"]=="architecture"]
    if [e["id"] for e in entries] != [f"usvg-architecture-{i:02d}" for i in range(1,11)]:
        raise ValueError("Expected the ten pinned architecture examples in order.")
    for entry in entries:
        fetch(entry, opts.corpus, offline=True)
    with ProcessPoolExecutor(opts.jobs) as pool:
        rows = list(pool.map(run, [(opts.corpus, e) for e in entries]))
    trials = [t for row in rows for t in row["variants"]]
    summary = dict(sources=len(rows), eligible_sources=sum(bool(r["variants"]) for r in rows),
                   by_axis={k:summarize([t for t in trials if t["axis"]==k]) for k in ("x","vertical")},
                   **summarize(trials))
    if not trials or len({t["id"] for t in trials}) != len(trials):
        raise ValueError("Missing or duplicate controls.")
    data = dict(version=__version__, engines={k:version(k) for k in ("inkscape","librsvg")},
                protocol="Controlled perturbations only. Each last-row x increases by 6 or y/dy by 4 "
                         "in SVG user units. Compare to the unmodified SVG rendered by Inkscape.",
                summary=summary, rows=rows)
    with opts.output.open("x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=True, allow_nan=False, indent=2)
        output.write("\n")
    print(json.dumps(summary, indent=2))
    if summary["off_target"]:
        raise SystemExit("Unexpected edits in controlled reflow tests.")


if __name__ == "__main__":
    main()
