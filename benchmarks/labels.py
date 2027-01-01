"""Replay every frozen native text task by literal string only in two languages."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .fetch import check_hash, manifest
from .originals import BASE, evidence
from svg_verify.model import parse, sha
from svg_verify.workflow import edit_bytes


def process(args):
    path, item, req = args
    data = path.read_bytes()
    check_hash(data, item)
    index = int(req["target"].split("-")[1])
    # The input string comes from the original. The expected ID is only used
    # for scoring after the call. Never send an ID, box or hint to the editor.
    node = list(parse(data).root.iter())[index]
    original = node.text
    expected = node.get("id") or f"sv-{sha(data)[:12]}-{index}"
    value = req["value"]
    row = dict(id=item["id"], sha256=sha(data), task_index=index, expected=expected)
    for lang, instruction in (("en", f'Replace "{original}" with "{value}"'),
                              ("zh", f'把“{original}”改成“{value}”')):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "check"
            r = edit_bytes(data, instruction, cross=True, out=folder)
            e = row[lang] = evidence(r)
            e["selected"] = r.get("selected")
            e["alternatives"] = len(r.get("choices", []))
            e["instruction_sha256"] = sha(instruction.encode())
            assert r["source_sha256"] == item["sha256"]
            candidate = folder/"candidate.svg"
            assert candidate.exists() == (r["status"] == "ready")
            if candidate.exists():
                assert sha(candidate.read_bytes()) == r["candidate_sha256"]
    check_hash(path.read_bytes(), item)
    return row


def summary(rows):
    return {lang:dict(
        outcomes=dict(sorted(Counter(row[lang]["status"] for row in rows).items())),
        wrong_ready=sum(row[lang]["status"] == "ready" and row[lang]["selected"] != row["expected"]
                        for row in rows),
    ) for lang in ("en","zh")}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corpus", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=2, choices=range(1,9))
    opts = p.parse_args()
    if opts.output.exists():
        p.error("Select a new result file.")
    frozen = {r["id"]:r.get("request",{}) for r in json.loads((BASE/"results.json").read_bytes())["rows"]}
    args = [(opts.corpus/(m["id"]+".svg"), m, frozen[m["id"]]) for m in manifest()
            if frozen[m["id"]].get("op") == "text"]
    rows = []
    with ProcessPoolExecutor(opts.jobs) as pool:
        for row in pool.map(process, args):
            rows.append(row)
            print(len(rows), row["id"], row["en"]["status"], row["zh"]["status"], flush=True)
    report = dict(summary=summary(rows),rows=rows)
    with opts.output.open("x",encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=True, allow_nan=False)
        f.write("\n")
    print(report["summary"])
