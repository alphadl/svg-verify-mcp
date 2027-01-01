"""One serial retry for infrastructure errors. Never retry a measured difference."""
import json
from pathlib import Path
import sys

from benchmarks.audit import audit
from benchmarks.fetch import manifest
from svg_verify.links import run_links
from svg_verify.model import sha, parse
from svg_verify.optimization import _compare_structure


def complete(path, row, entry):
    a = (path / (row["id"] + ".svg")).read_bytes()
    if sha(a) != row["original"] or row["original"] != entry["sha256"]:
        raise ValueError("Unexpected source")
    row["links"] = run_links(a)["outcome"]
    b = (path.parent / "optimized" / (row["id"] + ".svg")).read_bytes()
    if sha(b) != row["optimized"]:
        raise ValueError("Unexpected optimizer output")
    if row["source"] == row["output"] == "ready":
        _compare_structure(parse(a), parse(b), row)
        row["findings"] = [k for k,v in row["structural_checks"].items() if not v]
    failures = [k for k, v in row["engines"].items() if "error" in v]
    if not failures:
        return row
    new = json.loads(json.dumps(audit((path, entry))))
    if row["optimized"] != new["optimized"] or row["findings"] != new["findings"]:
        raise ValueError("Unexpected input or structural change")
    for engine, old in row["engines"].items():
        if engine not in failures and old != new["engines"][engine]:
            raise ValueError(f"Unstable {engine} evidence for {row['id']}")
    new["retried"] = failures
    return new


if __name__ == "__main__":
    entries = {r["id"]: r for r in manifest(scale=True)}
    for line in sys.stdin:
        record = json.loads(line)
        result = complete(Path(sys.argv[1]), record, entries[record["id"]])
        print(json.dumps(result), flush=True)
