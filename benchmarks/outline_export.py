"""Replay OpenMoji's layer removal on three inputs and compare with official outlines."""
from argparse import ArgumentParser
import json
from pathlib import Path

from lxml import etree
import numpy as np

from svg_verify.extra_render import render_extra
from svg_verify.model import parse, read_svg, sha
from svg_verify.render import render
from .edit_replay import AUDIT, cases

LAYERS = {"grid", "color", "color-foreground", "skin", "skin-shadow", "hair"}


def outline(svg):
    root = parse(svg).root
    layers = [node for node in root.iterdescendants() if node.get("id") in LAYERS]
    for layer in layers:
        layer.getparent().remove(layer)
    return etree.tostring(root), len(layers)


def compare(run, black):
    folder = AUDIT.parent / "edits"
    custom = {r["id"]: r["kept"] for r in json.loads((folder / "results.json").read_text())["rows"]}
    rows = []
    for src in cases():
        if src["category"] != "emoji":
            continue
        key = src["id"]
        url = src["url"].replace("/color/svg/", "/black/svg/")
        ref = read_svg(black / url.rsplit("/", 1)[-1])
        data = [read_svg(run / directory / (key + ".svg"))
                for directory in ("corpus", "optimized", "kept")]
        if [sha(s) for s in data] != [src["original"], src["optimized"], custom[key]]:
            raise ValueError(f"Input changed for {key}")
        if parse(ref).size != tuple(src["size"]):
            raise ValueError(f"Unexpected outline size for {key}")
        edited, counts = zip(*(outline(svg) for svg in data))
        row = dict(id=key, reference=url, refSHA256=sha(ref), hits=list(counts))
        for name, draw in (("resvg", render_extra), ("librsvg", render)):
            def pixels(svg):
                return np.asarray(draw(svg, *src["size"], name))

            def differences(images, target):
                return [int(np.any(pixels(svg) != target, axis=2).sum()) for svg in images]

            row[name] = dict(before=differences(data, pixels(data[0])),
                             after=differences(edited, pixels(ref)))
        rows.append(row)
    return rows


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("black", type=Path, help="black/svg in the pinned OpenMoji checkout")
    args = parser.parse_args()
    print(json.dumps(compare(args.run, args.black), indent=2))
