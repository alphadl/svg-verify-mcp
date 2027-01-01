"""Run the explicit four-engine optimization audit on SVG 1000."""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

from benchmarks.fetch import fetch, manifest
from svg_verify.core import check
from svg_verify.links import run_links
from svg_verify.model import sha
from svg_verify.optimization import run_optimization


def audit(pair):
    path, entry = pair
    fetch(entry, path, True)
    source = path / (entry["id"] + ".svg")
    a = source.read_bytes()
    b = (path.parent / "optimized" / source.name).read_bytes()
    links = run_links(a)
    r = run_optimization(a, b, four=True)
    return dict(id=entry["id"], original=sha(a), optimized=sha(b),
                source=check(a)["status"], output=check(b)["status"],
                links=links["outcome"], status=r["status"], reasons=r["reasons"],
                size=r.get("input", {}).get("size"), engines=r["engines"],
                findings=[k for k, v in r.get("structural_checks", {}).items() if not v])


if __name__ == "__main__":
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        pairs = [(Path(sys.argv[1]), row) for row in sorted(manifest(scale=True), key=lambda e: e["id"])]
        for row in pool.map(audit, pairs):
            print(json.dumps(row), flush=True)
