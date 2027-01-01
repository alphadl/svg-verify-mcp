"""Seven synthetic delivery controls, separate from the real SVG benchmark.

Run from the v0.6 checkout with both native renderers on PATH or librsvg
available as a library. Set PY05 to the Python executable of a separate
environment containing svg-verify-mcp==0.5.0. Use Bash to run sequentially.

    BASE=$("$PY05" -I benchmarks/visibility_controls.py --baseline)
    python -m benchmarks.visibility_controls --output replay.json <<< "$BASE"
"""
from __future__ import annotations

from argparse import ArgumentParser
from io import BytesIO
import json
from pathlib import Path
import sys

from PIL import Image, __version__ as pillow_version

import svg_verify
from svg_verify.render import version
from svg_verify.repair import run_reference


PRICE = b"""<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">
  <text id="price" x="30" y="30">75%</text>
  <rect width="120" height="80" fill="white"/>
  <rect x="10" y="50" width="10" height="10" fill="red"/>
</svg>"""

# Truth is assigned by construction, before either verifier runs. Cover spans
# are half-open x intervals. All painted rectangles have integral coordinates.
BARS = (
    ("dark-on-white", "white", "#09375f", None, True, "Unobstructed dark bar."),
    ("white-on-black", "black", "white", None, True, "Unobstructed white bar."),
    ("adjacent", "white", "black", (50, 60), True, "Cover starts at the right edge of the bar."),
    ("covered", "white", "black", (30, 50), False, "Opaque rectangle covers the entire bar."),
    ("half-covered", "white", "black", (30, 40), False, "Only the right half remains visible."),
    ("low-contrast", "white", "#f3f3f3", None, False, "The bar differs from white by only 12 RGB levels."),
)


def controls():
    # Reference pixels come from the scene description, independent of either
    # SVG renderer. The red square remains visible even when the target vanishes.
    page = Image.new("RGB", (120, 80), "white")
    page.paste("red", (10, 50, 20, 60))
    yield ("hidden-price", False, "An opaque white page covers the required 75% label.",
           PRICE, page, {"labels": {"price": "75%"}})
    for key, background, color, cover, expected, why in BARS:
        page = Image.new("RGB", (120, 80), background)
        page.paste(color, (30, 40, 50, 60))
        page.paste("red", (10, 50, 20, 60))
        body = (f'<svg xmlns="http://www.w3.org/2000/svg" width="120" height="80">'
                f'<rect width="120" height="80" fill="{background}"/>'
                f'<rect id="bar" x="30" y="40" width="20" height="20" fill="{color}"/>'
                f'<rect x="10" y="50" width="10" height="10" fill="red"/>')
        if cover:
            left, right = cover
            body += (f'<rect x="{left}" y="40" width="{right-left}" height="20" '
                     f'fill="{background}"/>')
            page.paste(background, (left, 40, right, 60))
        yield (key, expected, why, (body + '</svg>').encode(), page,
               {"bars": {"bar": 20}, "zero_y": 60, "pixels_per_unit": 1})


def evaluate(expected_version):
    if svg_verify.__version__ != expected_version:
        raise ValueError(f"Expected {expected_version}, loaded {svg_verify.__version__}.")
    engines = {engine: version(engine) for engine in ("inkscape", "librsvg")}
    rows = []
    for key, expected, why, data, image, contract in controls():
        ref = BytesIO()
        image.save(ref, "PNG")
        r = run_reference(data, ref.getvalue(), operation="deliver", max_mae=0, chart=contract)
        checks = {c["code"]: c["status"] for c in r["chart"]["checks"]}
        errors = {k: v["before"]["abs_error"] for k, v in r["engines"].items()}
        if (set(errors) != set(engines) or any(errors.values()) or r["edits"]
                or checks.get("contract_label" if "labels" in contract else "contract_bar") != "pass"
                or r["status"] not in {"ready", "needs_review"}
                or r["deliverable"] and not r["export_verified"]):
            raise ValueError(f"{key} did not isolate visibility: {r}")
        answer = dict(deliverable=r["deliverable"], status=r["status"], outcome=r["outcome"],
                      export_verified=r["export_verified"], checks=checks, abs_error=errors)
        if expected_version == "0.6.0":
            visibility = r["chart"]["visibility"]["measurements"][0]
            if set(visibility["engines"]) != set(engines):
                raise ValueError(f"Missing renderer evidence for {key}")
            answer["visibility"] = {
                engine: {field: m[field] for field in ("ink_pixels", "visible_pixels", "coverage")}
                for engine, m in visibility["engines"].items()
            }
        rows.append(dict(id=key, expected_delivery=expected, rationale=why, contract=contract,
                         source_sha256=r["source_sha256"], reference_sha256=r["reference_sha256"],
                         result=answer))
    return dict(version=expected_version, renderers=engines, pillow=pillow_version, rows=rows)


def paired(baseline, current):
    if baseline["version"] != "0.5.0" or baseline["renderers"] != current["renderers"]:
        raise ValueError("Expected a 0.5.0 baseline with the same native renderers.")
    rows = []
    for old, new in zip(baseline["rows"], current["rows"], strict=True):
        results = {"0.5.0": old.pop("result"), "0.6.0": new.pop("result")}
        if old != new:
            raise ValueError("Mismatched controls, source or reference hashes.")
        rows.append(dict(new, results=results))
    expected = sum(row["expected_delivery"] for row in rows)
    counts = {}
    for v in ("0.5.0", "0.6.0"):
        counts[v] = dict(
            false_deliveries=sum(row["results"][v]["deliverable"] and not row["expected_delivery"]
                                 for row in rows),
            visible_delivered=sum(row["results"][v]["deliverable"] and row["expected_delivery"]
                                  for row in rows))
    return dict(
        method="Synthetic delivery controls, excluded from the real SVG corpus. Each supplied PNG "
               "reproduces the final scene, even when it hides a required chart object. Both renderers "
               "must match it exactly before the contract check. No repair is requested or needed.",
        scope="These cases exercise occlusion and local contrast. They do not measure OCR or readability.",
        reproduction=__doc__.strip(), operation="deliver", max_mae=0, size=[120, 80],
        renderers=current["renderers"], pillow={r["version"]: r["pillow"] for r in (baseline, current)},
        cases=len(rows), expected_delivery=expected, expected_hold=len(rows)-expected,
        counts=counts, rows=rows)


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--baseline", action="store_true")
    mode.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.baseline:
        print(json.dumps(evaluate("0.5.0"), allow_nan=False))
        return
    report = paired(json.load(sys.stdin), evaluate("0.6.0"))
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
    print(report["counts"])


if __name__ == "__main__":
    main()
