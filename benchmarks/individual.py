"""Individually retest accepted edits from stored SVG Verify MCP benchmark evidence.

Run with python -m benchmarks.individual --evidence FOLDER --out NEW_FILE.
This script deliberately never imports the solver, patcher, or follow-up logic.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import reduce
import hashlib
import json
from pathlib import Path

from lxml import etree as ET
from PIL import ImageChops

from svg_verify.model import parse
from svg_verify.render import render

ENGINES = ("inkscape", "librsvg")
FIELDS = ("index", "kind", "id", "attr", "old", "value", "box", "match", "appearance", "curve", "layout")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def entry(path):
    report = json.loads(path.read_bytes())
    key = {k: report.get(k) for k in ("candidate_sha256", "source_sha256", "reference_sha256",
                                     "outcome", "status", "followup")}
    key.update(id=path.parent.name, edits=len(report["edits"]),
               patches=[{k: edit[k] for k in FIELDS if k in edit} for edit in report["edits"]])
    return key


def exercise(path):
    row = entry(path)
    name = row["id"]
    raw = (path.parent / "candidate.svg").read_bytes()
    assert digest(raw) == row["candidate_sha256"], name
    doc = parse(raw)
    frames = {k: render(raw, *doc.size, k) for k in ENGINES}
    result = []
    follow = row["followup"]
    for i, (change, newval) in enumerate(zip(row["patches"], follow["values"], strict=True)):
        # Start over from exactly the delivered file for each isolated exercise.
        tree = ET.fromstring(raw, ET.XMLParser(resolve_entities=False, load_dtd=False,
                             no_network=True, strip_cdata=False, encoding="UTF-8"))
        nodes = [n for n in tree.iter() if isinstance(n.tag, str)]
        node = nodes[change["index"]]
        assert ET.QName(node).localname == change["kind"], (name, i)
        key = change["attr"]
        if key == "insert":
            # The accepted stroke comprises a new path. Only exercise its paint.
            assert node.getparent() is tree and change["kind"] == "path", (name, i)
            assert dict(node.attrib) == {"id": change["id"], **change["value"]}, (name, i)
            key = "stroke"
        else:
            assert node.get(key) == change["value"], (name, i)
            if change["kind"] in ("text","tspan"):
                assert (node.text or "").strip(), (name,i)
                assert key in ({"transform"} if change["kind"]=="text" else {"x","y","dy"}), (name,i)
        old = node.get(key)
        assert newval != old and newval != change["old"], (name, i)
        node.set(key, newval)
        edited = ET.tostring(tree.getroottree(), encoding="UTF-8")
        probe = parse(edited)
        assert probe.texts() == doc.texts() and list(probe.ids) == list(doc.ids), (name, i)
        assert probe.viewport == doc.viewport, (name, i)
        node.set(key, old)
        assert ET.tostring(parse(ET.tostring(tree, encoding="UTF-8")).root) == ET.tostring(doc.root)
        trial = dict(id=name, index=change["index"], kind=change["kind"], attribute=change["attr"],
                     tested=key, box=change["box"], value=newval)
        for engine in ENGINES:
            frame = render(edited, *doc.size, engine)
            delta = reduce(ImageChops.lighter, ImageChops.difference(frame, frames[engine]).split())
            inside = sum(delta.crop(change["box"]).histogram()[1:])
            outside = sum(delta.histogram()[1:]) - inside
            trial[engine] = dict(inside=inside, outside=outside,
                                 batch_count=follow["changed_per_box"][engine][i])
        result.append(trial)
    print(name, len(result), flush=True)
    return row, result


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--jobs", default=4, type=int, choices=range(1, 5))
    args.add_argument("--report", type=Path, default=Path(__file__).with_name("repairs.json"))
    args.add_argument("--evidence", type=Path, required=True)
    args.add_argument("--out", type=Path, required=True)
    opts = args.parse_args()
    if not __debug__:
        args.error("Run with assertions enabled.")
    bench = json.loads(opts.report.read_bytes())
    improved = [r for r in bench["rows"] if r["edits"]]
    assert len(improved) == bench["summary"]["improved"]
    paths = [opts.evidence / r["id"] / "report.json" for r in improved]
    rows = []
    with ProcessPoolExecutor(opts.jobs) as pool:
        for row, (seen, trials) in zip(improved, pool.map(exercise, paths), strict=True):
            assert all(row.get(k) == v for k, v in seen.items()), row["id"]
            assert len(trials) == row["edits"]
            rows.extend(trials)
    bad = [r for r in rows if any(r[k]["inside"] == 0 or r[k]["outside"] or
            r[k]["batch_count"] != r[k]["inside"] for k in ENGINES)]
    counts = Counter("layout" if e["kind"] in ("text","tspan") else e["attribute"] for e in rows)
    print("files", len(improved), "total", len(rows), "operations", dict(counts), "failed", len(bad), bad[:2])
    for engine in ENGINES:
        print(engine, "inside", sum(r[engine]["inside"] for r in rows),
              "outside", sum(r[engine]["outside"] for r in rows))
    assert counts == bench["summary"]["operations"]
    assert len(rows) == bench["summary"]["edits"] and rows and not bad
    with opts.out.open("x", encoding="utf-8") as stream:
        stream.write("[\n" + ",\n".join(json.dumps(r,separators=(",",":")) for r in rows) + "\n]\n")


if __name__ == "__main__":
    main()
