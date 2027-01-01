"""Paired full-page RGB comparison with the published v0.4.0 Unlimited-SVG run.

Withheld repairs use the unmodified page. Blocked pairs stay in the inventory
but carry no score. Reductions use the sum of absolute RGB errors on entire
pages, so the two versions need not choose the same objects or edit regions.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

BASELINE_SHA256 = "640bbc652406598da86d8346c243a8a40868bc2bce1d432850b715e9c21a7db0"
ENGINES = ("inkscape", "librsvg")
VERSIONS = ("baseline", "candidate")


def _operations(row):
    changes = Counter("layout" if p.get("kind") in ("text","tspan") else p["attr"] for p in row["patches"])
    if (row["edits"] != changes.total() or bool(changes) != (row["outcome"] == "improved")
            or row["outcome"] not in ("blocked", "withheld", "improved")):
        raise ValueError(f"{row['id']}: inconsistent patches or outcome")
    return dict(sorted(changes.items()))


def _reductions(values):
    original = values["before"]
    for prefix in VERSIONS:
        values[prefix + "_reduction"] = (original - values[prefix]) / max(1, original)
    values["saved"] = values["baseline"] - values["candidate"]


def _measure(old, new, engine):
    first = old["engines"][engine]
    second = new["engines"][engine]
    before = first["before"]
    if first["version"] != second["version"] or before != second["before"]:
        raise ValueError(f"{old['id']}: {engine} version or before metrics changed")
    result = {"before": before["abs_error"]}
    for name, row, record in zip(VERSIONS, (old, new), (first, second)):
        if ("after" in record) != (row["outcome"] == "improved"):
            raise ValueError(f"{row['id']}: inconsistent {engine} after metrics")
        after = record.get("after", before)
        error = after["abs_error"]
        if (type(error) is not int or not 0 <= error <= before["abs_error"]
                or ("after" in record and error == before["abs_error"])
                or not isfinite(after["edge_mae"]) or after["edge_mae"] < 0
                or type(after["significant_pixels"]) is not int
                or not 0 <= after["significant_pixels"] <= row["size"][0] * row["size"][1]):
            raise ValueError(f"{row['id']}: invalid {engine} metrics")
        result[name] = error
        result[name + "_edge_delta"] = after["edge_mae"] - before["edge_mae"]
        result[name + "_significant_delta"] = after["significant_pixels"] - before["significant_pixels"]
    _reductions(result)
    result["result"] = "win" if result["saved"] > 0 else "loss" if result["saved"] < 0 else "tie"
    return result


def _pair(old, new):
    for key in ("id", "category", "source_sha256", "reference_sha256", "size", "alignment"):
        if old.get(key) != new.get(key):
            raise ValueError(f"{old['id']}: mismatched {key}")
    expected = set() if old["outcome"] == "blocked" else set(ENGINES)
    for row in (old, new):
        if set(row["engines"]) != expected or (row["outcome"] == "blocked") != (not expected):
            raise ValueError(f"{old['id']}: unmatched engine coverage")
    result = dict(id=old["id"], category=old["category"], engines={})
    for name, row in zip(VERSIONS, (old, new)):
        result[name] = row["outcome"]
        result[name + "_edits"] = row["edits"]
        result[name + "_operations"] = _operations(row)
    if expected:
        result["engines"] = {engine: _measure(old, new, engine) for engine in ENGINES}
    return result


def summary(rows):
    compared = [r for r in rows if r["engines"]]
    total = dict(total=len(rows), compared=len(compared), engines={})
    for name in VERSIONS:
        changes = Counter()
        for row in rows:
            changes.update(row[name + "_operations"])
        total[name + "_operations"] = dict(sorted(changes.items()))
        total[name + "_edits"] = changes.total()
        total[name + "_improved"] = sum(r[name] == "improved" for r in rows)
    for engine in ENGINES:
        scores = [r["engines"][engine] for r in compared]
        stats = {key: sum(s[key] for s in scores) for key in ("before", *VERSIONS)}
        _reductions(stats)
        outcomes = Counter(s["result"] for s in scores)
        stats.update(wins=outcomes["win"], ties=outcomes["tie"], losses=outcomes["loss"])
        for name in VERSIONS:
            for metric in ("edge", "significant"):
                key = f"{name}_{metric}"
                stats[key + "_regressions"] = sum(s[key + "_delta"] > 0 for s in scores)
        total["engines"][engine] = stats
    return total


def compare(baseline: bytes, candidate: bytes):
    """Pin the exact artifact and compare by ID in baseline order, ignoring stored totals."""
    if sha256(baseline).hexdigest() != BASELINE_SHA256:
        raise ValueError("Expected the exact v0.4.0 benchmarks/repairs.json SHA-256")
    original = json.loads(baseline)["rows"]
    current = json.loads(candidate)["rows"]
    by_id = {r["id"]: r for r in current}
    if len(current) != len(by_id) or set(by_id) != {r["id"] for r in original}:
        raise ValueError("Missing, duplicate or unexpected benchmark IDs")
    rows = [_pair(r, by_id[r["id"]]) for r in original]
    return dict(baseline="0.4.0", candidate="0.5.0", baseline_sha256=BASELINE_SHA256,
                candidate_sha256=sha256(candidate).hexdigest(), summary=summary(rows), rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        data = compare(args.baseline.read_bytes(), args.candidate.read_bytes())
        report = json.dumps(data, allow_nan=False, indent=2) + "\n"
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(report)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(data["summary"], indent=2))


if __name__ == "__main__":
    main()
