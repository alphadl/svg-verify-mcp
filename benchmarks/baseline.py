"""Measure v0.5.0 on exactly the same inputs, using its supported primitives."""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import svg_verify
from svg_verify.core import check, difference
from svg_verify.model import parse, sha
from svg_verify.render import render, RenderError


def run(path):
    a = path.read_bytes()
    b = (path.parent.parent / "optimized" / path.name).read_bytes()
    row = dict(id=path.stem, original=sha(a), optimized=sha(b),
               source=check(a)["status"], output=check(b)["status"])
    if row["source"] == row["output"] == "ready":
        x, y = parse(a), parse(b)
        row["page"] = x.size == y.size and x.viewport == y.viewport
        row["text"] = x.texts() == y.texts()
        for engine in ("inkscape", "librsvg"):
            try:
                before = render(a, *x.size, engine)
                after = render(b, *x.size, engine)
                row[engine] = difference(before, after)[0]["changed"]
            except RenderError:
                row[engine] = None
    return row


if __name__ == "__main__":
    if svg_verify.__version__ != "0.5.0":
        raise SystemExit("Use the released 0.5.0 wheel in a separate environment.")
    paths = sorted(Path(sys.argv[1]).glob("*.svg"))
    if len(paths) != 1000:
        raise SystemExit("Expected exactly 1,000 inputs in the corpus folder.")
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        for row in pool.map(run, paths):
            print(json.dumps(row), flush=True)
