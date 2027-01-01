"""Compare flags in isolation and in one shared SVG after edit_replay (resvg)."""
import argparse
from io import BytesIO
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image
import resvg_py

from svg_verify.model import parse, read_svg, sha
from .edit_replay import cases

MM, HK = "extra-flag-002", "extra-flag-057"
W, H = 640, 480


def inputs(run, row, kept_hash):
    key = row["id"]
    if not re.fullmatch(r"extra-flag-[0-9]{3}", key) or row["size"] != [W, H]:
        raise ValueError(f"Unexpected flag: {key}")
    flags = []
    for folder, expected in (("corpus", row["original"]), ("optimized", row["optimized"]),
                             ("kept", kept_hash)):
        path = run / folder / (key + ".svg")
        data = read_svg(path)
        if sha(data) != expected:
            raise ValueError(f"SHA-256 mismatch: {path}")
        doc = parse(data)
        if doc.size != (W, H) or not data.startswith(b"<svg ") or any(
            attr in doc.root.attrib for attr in ("x", "y", "width", "height")
        ):
            raise ValueError(f"Unexpected viewport: {path}")
        flags.append(data.decode("utf-8"))
    return flags


def render(*flags):
    # Give each flag its own viewport, keeping IDs and references exactly as supplied.
    width = len(flags) * W
    body = "".join(
        svg.replace("<svg ", f'<svg x="{i * W}" width="{W}" height="{H}" ', 1)
        for i, svg in enumerate(flags)
    )
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{H}">{body}</svg>'
    data = resvg_py.svg_to_bytes(svg_string=svg, skip_system_fonts=True)
    with Image.open(BytesIO(data)) as image:
        if image.size != (width, H):
            raise ValueError("Unexpected resvg output size")
        return np.asarray(image.convert("RGBA"))


def diff(source, output):
    changed = np.any(source != output, axis=2)
    return [int(changed[:, x:x + W].sum()) for x in range(0, changed.shape[1], W)]


def measure(run, images):
    rows = [r for r in cases() if r["category"] == "flag" and set(r["findings"]) == {"ids", "links"}]
    replay = [json.loads(line) for line in (run / "resvg.jsonl").read_text().splitlines()]
    kept = {r["id"]: r["kept"] for r in replay if r["engine"] == "resvg"}
    if len(kept) != len(replay):
        raise ValueError("Duplicate IDs or mixed renderers in resvg.jsonl")
    flags = {r["id"]: inputs(run, r, kept[r["id"]]) for r in rows}
    if len(flags) != 39 or len(rows) != 39 or not {MM, HK} <= flags.keys():
        raise ValueError("Unexpected inline flag sample set")

    pairs = []
    for row in rows:
        right = row["id"]
        # One fixed neighbour, except when it would duplicate the same flag.
        left = MM if right != MM else HK
        alone = [render(svg) for svg in flags[right]]
        source, default, custom = [render(a, b) for a, b in zip(flags[left], flags[right])]
        # Isolate the effect of the shared "a" in these pinned files.
        # This literal replacement is specific to the corpus, not a general ID repair.
        right_svg = flags[right][1]
        if right_svg.count('id="a"') != 1 or "right-only-a" in right_svg + flags[left][1]:
            raise ValueError("Unexpected ID pattern")
        renamed = (right_svg.replace('id="a"', 'id="right-only-a"')
                   .replace('href="#a"', 'href="#right-only-a"')
                   .replace('url(#a)', 'url(#right-only-a)'))
        parse(renamed.encode())
        isolated = render(flags[left][1], renamed)
        pairs.append(dict(
            left=left, right=right, url=row["url"],
            alone=dict(default=diff(alone[0], alone[1])[0], kept=diff(alone[0], alone[2])[0]),
            default=diff(source, default), kept=diff(source, custom), renamed=diff(source, isolated),
        ))
        if right == HK:
            tiled = np.concatenate((render(flags[left][1]), alone[1]), axis=1)
            pictures = dict(source=source, default=default, kept=custom, alone=tiled)

    images.mkdir(parents=True, exist_ok=True)
    for label, pixels in pictures.items():
        Image.fromarray(pixels).save(images / f"flags-{label}.png")
    summary = {"pairs": len(pairs)}
    for preset in ("default", "kept"):
        summary[f"alone_{preset}"] = sum(p["alone"][preset] != 0 for p in pairs)
        summary[f"inline_{preset}"] = sum(any(p[preset]) for p in pairs)
    summary["inline_renamed"] = sum(any(p["renamed"]) for p in pairs)
    engine = f"resvg {resvg_py.__resvg_version__} (resvg-py {resvg_py.__version__})"
    return dict(engine=engine, size=[2 * W, H], summary=summary, pairs=pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("images", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.run, args.images), indent=2))
