"""Replay two originals per family against themselves, separate from the optimizer."""
import json
import sys
from pathlib import Path

from benchmarks.fetch import manifest, fetch
from svg_verify.optimization import run_optimization


if __name__ == "__main__":
    corpus = Path(sys.argv[1])
    records = []
    # Begin with the first two entries of each family from SVG 100.
    rows = manifest()
    for source in dict.fromkeys(r["source"] for r in rows):
        for entry in [r for r in rows if r["source"] == source][:2]:
            fetch(entry, corpus, True)
            data = (corpus / (entry["id"] + ".svg")).read_bytes()
            result = run_optimization(data, data, four=True)
            if result["status"] != "ready":
                raise ValueError(f'{entry["id"]} {result["reasons"]}')
            records.append(dict(id=entry["id"], source=entry["sha256"], status=result["status"],
                                changed={k:v["changed"] for k,v in result["engines"].items()}))
    print(json.dumps(records, indent=2))
