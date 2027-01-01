"""Join the four independent edit replays. Refuse incomplete or inconsistent runs."""
import json
from pathlib import Path
import sys

from .edit_replay import cases, ENGINES, prepare


def classify(r):
    scores = r["pixels"]
    if not any(p[0] for p in scores):
        return "inconclusive"
    if not all(p[0] for p in scores):
        return "mixed"
    if r["hits"][1] == 0:
        if r["op"][0].startswith("#flag-icons-"):
            return "root"
        return "missing"
    if all(p[3] > 0 and p[0] == p[4] for p in scores):
        return "retargeted"
    if all(p[3] > 0 and p[4] == 0 for p in scores):
        return "spill"
    if all(p[2] == 0 for p in scores):
        return "same"
    return "mixed"


def join(run):
    rows = cases()
    data = [prepare(row, run)[0] for row in rows]
    for r in data:
        r["op"] = list(r["op"])
        r["pixels"] = []
    versions = []
    for engine in ENGINES:
        stream = (run / (engine + ".jsonl")).read_text().splitlines()
        version = None
        for row, line in zip(data, stream, strict=True):
            part = json.loads(line)
            pixels = part.pop("pixels")
            build = part.pop("version")
            if (part.pop("engine") != engine or build != (version or build)
                    or part != {k: v for k, v in row.items() if k != "pixels"}
                    or len(pixels) != 7 or not all(type(n) is int and n >= 0 for n in pixels)):
                raise ValueError(f"Inconsistent record for {row['id']} {engine}")
            version = build
            row["pixels"].append(pixels)
        versions.append(version)
    for row in data:
        row["result"] = classify(row)
        row["customMatch"] = (row["hits"][2] == 1 and
                           all(p[0] > 0 and p[5:] == [0, 0] for p in row["pixels"]))
    return dict(engines=versions, fields=["source", "default", "difference", "spill", "miss",
                                        "customBeforeDifference", "customAfterDifference"], rows=data)


if __name__ == "__main__":
    print(json.dumps(join(Path(sys.argv[1])), separators=(",", ":")))
