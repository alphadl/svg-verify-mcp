"""Local verification for static Unlimited-SVG and Qwen-SVG exports."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from PIL import Image

from .core import run
from .model import MAX, SVG, SVGError, name, parse, sha
from .report import write_report


SOURCES = ("unlimited-svg", "qwen-svg")
FENCED = re.compile(rb"```(?:svg|xml)?[ \t]*\r?\n(.+?)\r?\n[ \t]*```", re.S | re.I)
MOVING = re.compile(r"(?i)(?:^|[;{\s])(?:-\w+-)?(?:animation|transition)(?:-[\w-]+)?\s*:")


def extract(raw: bytes, source: str, suffix: str) -> bytes:
    """Accept a complete document or one fenced response. Never repair truncation."""
    if source not in SOURCES:
        raise SVGError("Unknown generator profile.")
    if not 0 < len(raw) <= MAX:
        raise SVGError("Expected nonempty input up to 8 MiB.")
    if suffix == ".svg":
        return raw
    if suffix not in (".txt", ".md"):
        raise SVGError("Use a .svg file or a single .txt or .md model response.")
    data = raw.removeprefix(b"\xef\xbb\xbf").strip()
    if source == "unlimited-svg":
        for prefix in (b"<image> SVG:", b"SVG:"):
            if data.startswith(prefix):
                data = data[len(prefix):].lstrip()
                break
    if data.startswith(b"```"):
        match = FENCED.fullmatch(data)
        if not match or b"```" in match[1]:
            raise SVGError("Expected one complete SVG or XML code block.")
        data = match[1].strip()
    return data


def _features(doc, source):
    counts = Counter(name(n) for n in doc.root.iter())
    for el in doc.root.iter():
        style = el.get("style", "")
        if el.tag == SVG + "style":
            style += " " + (el.text or "")
        if MOVING.search(style):
            raise SVGError("CSS animation and transitions are outside the static profile.")
    features = {
        "native_text": sum(bool(t.strip()) for t in doc.texts()),
        "paths": counts["path"],
        "groups": counts["g"],
        "gradients": counts["linearGradient"] + counts["radialGradient"],
    }
    if source == "unlimited-svg":
        features["ocr_attributes"] = sum("data-ocr" in el.attrib for el in doc.root.iter())
        features["use_instances"] = counts["use"]
    else:
        # Qwen CodeLanguage may store the outline and stroke centerline separately.
        paths = list(doc.root.iter(SVG + "path"))
        for kind in ("ink", "median"):
            features[kind + "_paths"] = sum(kind in p.get("class", "").split() for p in paths)
    return features


def _export(data, destination, cross):
    # The general CLI can preserve failed candidates for diagnosis. The generator
    # adapter deliberately keeps those bytes in a temporary directory only.
    with TemporaryDirectory(prefix="svg-verify-generated-") as tmp:
        stage = Path(tmp) / "stage"
        result = run(data, operation="export", cross=cross, out=stage)
        if result["status"] == "ready" and result["export_verified"] is True:
            candidate = (stage / "candidate.svg").read_bytes()
            if sha(candidate) != result["candidate_sha256"]:
                raise SVGError("The verified candidate changed before handoff.")
        else:
            candidate = None
            if result["status"] == "ready":
                result["status"] = "needs_review"
                result["reasons"].append("Missing verified export.")
        images = {}
        for key in ("before", "after", "diff"):
            path = stage / (key + ".png")
            if path.is_file():
                with Image.open(path, formats=["PNG"]) as img:
                    images[key] = img.copy()
        write_report(destination, result, images, candidate)
        return result


def _item(index, path, source, out, cross, require_text):
    folder = f"{index:04d}"
    destination = out / folder
    item = {"file": path.name, "sha256": None, "features": {}, "candidate": None}
    try:
        if path.is_symlink() or not path.is_file():
            raise SVGError("Expected a regular input file, not a symbolic link.")
        with path.open("rb") as stream:
            raw = stream.read(MAX + 1)
        if len(raw) <= MAX:
            item["sha256"] = sha(raw)
        data = extract(raw, source, path.suffix.lower())
        doc = parse(data)
        item["svg_sha256"] = sha(data)
        item["features"] = _features(doc, source)
        if require_text and not item["features"]["native_text"]:
            raise SVGError("Requested native text is absent. Outlines and OCR metadata do not qualify.")
        result = _export(data, destination, cross)
    except SVGError as exc:
        result = dict(status="failed", operation="export", export_verified=False,
                      reasons=[str(exc)], engines={}, scope="Static generator input check.")
        write_report(destination, result, {})
    item.update({k: result[k] for k in ("status", "reasons", "export_verified", "engines")})
    item["report"] = folder + "/report.html"
    if result["status"] == "ready" and result["export_verified"] is True:
        item["candidate"] = folder + "/candidate.svg"
        item["candidate_sha256"] = result["candidate_sha256"]
    return item


def verify_generated(path, *, source, out, cross=False, require_text=False, jobs=1):
    """Return a per-file summary for a file or a flat directory of SVGs."""
    path, out = Path(path), Path(out)
    if source not in SOURCES or not 1 <= jobs <= 8:
        raise ValueError("Use a supported source and 1 to 8 workers.")
    if path.is_symlink():
        raise SVGError("Symbolic links are not supported.")
    if path.is_dir():
        files = sorted(p for p in path.iterdir() if p.suffix.lower() == ".svg")
    elif path.is_file():
        files = [path]
    else:
        raise SVGError("Input not found.")
    if not files:
        raise SVGError("No .svg files found in the input directory.")
    out.mkdir(parents=True, exist_ok=False)

    def process(pair):
        i, file = pair
        return _item(i, file, source, out, cross, require_text)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        items = list(pool.map(process, enumerate(files, 1)))
    counts = Counter(row["status"] for row in items)
    summary = dict(source=source, cross=cross, require_text=require_text, total=len(files),
                   ready=counts["ready"], failed=counts["failed"],
                   needs_review=counts["needs_review"], items=items)
    with (out / "summary.json").open("x", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, allow_nan=False)
        f.write("\n")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(prog="svg-verify-generated", description=__doc__)
    parser.add_argument("--source", choices=SOURCES, required=True)
    parser.add_argument("input", type=Path, help="One .svg, .txt or .md file, or a directory of SVGs")
    parser.add_argument("--out", type=Path, required=True, help="New review directory")
    parser.add_argument("--cross", action="store_true", help="Also require librsvg")
    parser.add_argument("--require-text", action="store_true", help="Require nonempty native text")
    parser.add_argument("--jobs", type=int, default=1, help="Parallel workers, 1 to 8")
    args = parser.parse_args(argv)
    try:
        result = verify_generated(args.input, source=args.source, out=args.out, cross=args.cross,
                                  require_text=args.require_text, jobs=args.jobs)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 1 if result["failed"] else 3 if result["needs_review"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
