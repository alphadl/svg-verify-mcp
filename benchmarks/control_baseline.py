"""Replay the frozen induced faults using the installed 0.4.0 wheel under python -I."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
from pathlib import Path

from lxml import etree as ET

from svg_verify import __version__, moves
from svg_verify.model import parse, sha
from svg_verify.reference import rgb
from svg_verify.render import render, version
from svg_verify.repair import run_reference


def evaluate(task):
    corpus, kind, case = task
    raw = (corpus / (case["id"] + ".svg")).read_bytes()
    if sha(raw) != case["original_sha256"]:
        raise ValueError("Wrong gallery input")
    doc = parse(raw)
    ref = BytesIO()
    rgb(render(raw, *doc.size, "inkscape")).save(ref, "PNG")
    if sha(ref.getvalue()) != case["reference_sha256"]:
        raise ValueError("Renderer or reference changed")
    results = []
    for item in case.get("variants", [case]):
        doc = parse(raw)
        nodes = list(doc.root.iter())
        if kind == "curve":
            node = nodes[item["removed_path_index"]]
            node.getparent().remove(node)
        elif kind == "match":
            node = nodes[item["index"]]
            node.set("transform", moves._translation(doc, node, *item["shift_px"]))
        else:
            for c in item["changes"]:
                nodes[c["index"]].set(c["attr"], c["perturbed"])
        data = ET.tostring(doc.root, encoding="UTF-8")
        if sha(data) != item.get("damaged_sha256", item.get("source_sha256")):
            raise ValueError("Different perturbation")
        result = run_reference(data, ref.getvalue())
        if result["outcome"] not in ("improved", "withheld") or len(result["engines"]) != 2:
            raise ValueError("Missing baseline evidence")
        results.append(dict(id=item["id"], kind=kind, input_sha256=sha(data),
                            reference_sha256=sha(ref.getvalue()), outcome=result["outcome"],
                            edits=len(result["edits"]), engines={
                                k: [v["before"]["abs_error"], v.get("after", v["before"])["abs_error"]]
                                for k, v in result["engines"].items()}))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    if __version__ != "0.4.0":
        parser.error("Run with an isolated Python environment containing svg-verify-mcp==0.4.0")
    tasks = []
    for k in ("match", "curve", "reflow"):
        source = Path(__file__).with_name(k + "-controls.json")
        for row in json.loads(source.read_bytes())["rows"]:
            if row.get("placement") != "skipped" and row.get("variants", True):
                tasks.append((args.corpus, k, row))
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = [r for group in pool.map(evaluate, tasks) for r in group]
    report = dict(version=__version__, engines={k: version(k) for k in ("inkscape", "librsvg")},
                  metric="Full-page absolute RGB error before and after, unchanged when withheld.",
                  outcomes=dict(Counter(r["outcome"] for r in rows)), rows=rows)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(len(rows), report["outcomes"])


if __name__ == "__main__":
    main()
