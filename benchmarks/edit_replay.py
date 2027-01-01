"""Run one specified downstream edit per pixel-identical flagged SVG."""
import argparse
import json
from pathlib import Path

from lxml import etree
import numpy as np

from svg_verify.extra_render import render_extra, version_extra
from svg_verify.model import name, parse, sha
from svg_verify.render import render, version, RenderError
from . import plot_ops

ENGINES = ("inkscape", "librsvg", "resvg", "chromium")
AUDIT = Path(__file__).resolve().parents[1] / "docs" / "audit"


def cases():
    rows = [r for part in sorted(AUDIT.glob("part-*.json"))
            for r in json.loads(part.read_text()) if r["findings"] and r["counts"] == [0]*4]
    if len(rows) != 234 or len({r["original"] for r in rows}) != 234:
        raise ValueError("Unexpected sample set")
    return rows


def choose(doc, row):
    if row["category"] == "plot":
        return next(plot_ops.probes(doc.root, row["id"]))
    if row["category"] == "emoji":
        return "#color", "opacity", "0.25"
    # Prefer an internal handle to the whole flag. Use only information
    # from the source drawing, in document order.
    for node in doc.root.iterdescendants():
        if key := node.get("id"):
            if name(node) in ("linearGradient", "radialGradient") and node.find("{*}stop") is not None:
                return f"#{key} > stop:first-of-type", "stop-color", "#e54c2c"
            if name(node) == "clipPath":
                return f"#{key}", "transform", "scale(0.75)"
            if name(node) in ("g", "path", "circle", "rect") and key != "background":
                return f"#{key}", "opacity", "0.25"
    return "#" + doc.root.attrib["id"], "opacity", "0.25"


def apply(doc, probe):
    selector, action, value = probe
    if not selector.startswith("#"):
        return plot_ops.apply(doc.root, probe)
    target, _, step = selector.partition(" > ")
    node = doc.ids.get(target[1:])
    if node is not None and step:
        node = node.find("{*}stop")
    if node is None:
        return 0
    node.set(action, value)
    return 1


def prepare(row, run, profile="kept"):
    filename = row["id"] + ".svg"
    files = [(run / folder / filename).read_bytes() for folder in ("corpus", "optimized", profile)]
    if [sha(d) for d in files[:2]] != [row["original"], row["optimized"]]:
        raise ValueError("Input hash mismatch")
    docs = [parse(data) for data in files]
    op = choose(docs[0], row)
    base = [etree.tostring(d.root) for d in docs]
    hits = [apply(d, op) for d in docs]
    if hits[0] != 1:
        raise ValueError("Ambiguous source selector")
    after = [etree.tostring(d.root) for d in docs]
    for b in after:
        parse(b)
    info = dict(id=row["id"], op=op, hits=hits, bytes=list(map(len, files)), kept=sha(files[2]))
    return info, base + after


def measure(row, run, engine, images=None, profile="kept"):
    info, data = prepare(row, run, profile)
    render_fn = render if engine in ENGINES[:2] else render_extra
    cache = {}
    frames = []
    for i, b in enumerate(data):
        if b not in cache:
            pic = render_fn(b, *row["size"], engine)
            cache[b] = np.asarray(pic)
            if images and row["id"] in ("extra-plot-162", "extra-plot-078"):
                pic.save(images / f"{row['id']}-{i}.png")
        frames.append(cache[b])

    def diff(i, j):
        return np.any(frames[i] != frames[j], axis=2)

    if diff(0, 1).any():
        raise ValueError("Pre-edit mismatch on replay")
    want = diff(0, 3)
    got = diff(1, 4)
    # Source, default, disagreement, spill beyond the intended mask,
    # missed support, customized preset before / after vs source.
    info["pixels"] = [int(m.sum()) for m in (want, got, diff(3, 4), got & ~want,
                                              want & ~got, diff(0, 2), diff(3, 5))]
    return info


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("engine", choices=ENGINES)
    parser.add_argument("--images", type=Path)
    args = parser.parse_args()
    if args.images:
        args.images.mkdir(parents=True, exist_ok=True)
    ver = (version if args.engine in ENGINES[:2] else version_extra)(args.engine)
    for row in cases():
        for attempt in range(4):
            try:
                info = measure(row, args.run, args.engine, args.images)
                break
            except RenderError:
                if attempt == 3:
                    raise
        print(json.dumps(dict(info, engine=args.engine, version=ver)), flush=True)
