"""v0.2 original-byte replay. Historic tasks are frozen, never tune after a failure."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .fetch import check_hash, manifest
from svg_verify.core import run
from svg_verify.model import sha
from svg_verify.render import version
from svg_verify.targets import prepare
from svg_verify.workflow import edit_bytes

BASE = Path(__file__).resolve().parent


def evidence(result):
    keep = ("status", "reasons", "export_verified", "box", "checks", "candidate_sha256", "reedit_sha256")
    result_row = {k:result[k] for k in keep if k in result and result[k] is not None}
    metrics = ("inside", "outside", "paint_pixels", "export_drift", "reedit_inside",
               "reedit_outside", "reedit_export_drift", "visibility")
    result_row["engines"] = {e:{k:s[k] for k in metrics if k in s}
                             for e,s in result.get("engines", {}).items()}
    return result_row


def process(arg):
    path, item, old = arg
    data = path.read_bytes()
    check_hash(data, item)
    row = dict(id=item["id"], source=item["source"], sha256=item["sha256"])
    row["export"] = evidence(run(data, operation="export", cross=True))
    _, found = prepare(data, cross=True)
    row.update(discovery=found["status"], count=found["total"], generated=found.get("generated",0),
               discovery_reasons=found["reasons"])
    if "request" in old:
        req = old["request"]
        # The old probe-N denotes a tree traversal index, never an existing ID.
        assert req["target"].startswith("probe-")
        idx = int(req["target"].split("-")[1])
        row["task_index"] = idx
        row["old_status"] = old["probe"]["status"]
        target = next((t for t in found["targets"] if t["index"] == idx), None)
        if target:
            row["selected"] = target["id"]
            row["op"] = req["op"]
            # The verifier starts from the original, not the prepared copy.
            request = f'Set {req["op"]} of #{target["id"]} to {req["value"]}'
            for key, box in (("fixed", req["box"]), ("auto", None)):
                with TemporaryDirectory() as temp:
                    folder = Path(temp)/"review"
                    result = edit_bytes(data, request, box=box, cross=True, out=folder)
                    row[key] = evidence(result)
                    assert result["source_sha256"] == item["sha256"]
                    assert json.loads((folder/"report.json").read_bytes()) == json.loads(json.dumps(result))
                    candidate = folder/"candidate.svg"
                    assert candidate.exists() == (result["status"] == "ready")
                    if candidate.exists():
                        assert result["candidate"] == "candidate.svg" and result["export_verified"]
                        assert sha(candidate.read_bytes()) == result["candidate_sha256"]
                        assert result["selected"] == row["selected"]
    check_hash(path.read_bytes(), item)
    return row


def summary(rows):
    return {
        "files":len(rows),
        "discoverable":sum(r["discovery"]=="ready" for r in rows),
        "export_ready":sum(r["export"]["status"]=="ready" for r in rows),
        "tasks":sum("task_index" in r for r in rows),
        "located":sum("selected" in r for r in rows),
        **{k:dict(sorted(Counter(r[k]["status"] for r in rows if k in r).items()))
           for k in ("fixed","auto")},
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corpus", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=2, choices=range(1,9))
    opts = p.parse_args()
    if opts.output.exists():
        p.error("Select a new result file.")
    frozen = {r["id"]:r for r in json.loads((BASE/"results.json").read_bytes())["rows"]}
    args = [(opts.corpus/(m["id"]+".svg"),m,frozen[m["id"]]) for m in manifest()]
    rows = []
    with ProcessPoolExecutor(opts.jobs) as pool:
        for row in pool.map(process, args):
            rows.append(row)
            print(len(rows), row["id"], row["discovery"], row.get("fixed",{}).get("status"),
                  row.get("auto",{}).get("status"), flush=True)
    report = dict(summary=summary(rows), versions=[version(k) for k in ("inkscape","librsvg")],rows=rows)
    with opts.output.open("x",encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=True, allow_nan=False)
        f.write("\n")
    print(report["summary"])
