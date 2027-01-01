"""Write an offline review bundle with static raster evidence."""

from __future__ import annotations

import base64
import json
from html import escape
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

_FRAMES = {"before": "Before", "after": "After", "diff": "Pixel difference"}
_VERDICTS = {
    "ready": ("Ready", "The tested requirements passed. Check any other delivery requirements separately."),
    "failed": ("Failed", "Keep the original. Inspect the failed checks, correct the edit and rerun."),
    "needs_review": ("Needs review", "Hold delivery. Resolve the findings or repeat the check with more evidence."),
}
_OPERATIONS = {
    "links": "Local reference audit",
    "visibility": "Object visibility",
    "optimization": "Optimization audit",
    "probe": "Editability probe",
    "edit": "Checked edit",
    "handoff": "External edit acceptance",
    "verify": "Edit verification",
    "export": "Export verification",
}
_STYLE = """
*{box-sizing:border-box}
body{margin:0;font:16px/1.55 system-ui,sans-serif;color:#182932;background:#f4f6f6}
main{max-width:1040px;margin:auto;padding:28px clamp(16px,4vw,40px);overflow-wrap:anywhere}
header,figcaption{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px}
header{align-items:center;padding-bottom:16px;border-bottom:2px solid #193948}
header b{letter-spacing:.1em;font-size:14px}
a{color:#165888;text-underline-offset:3px}
h1,h2,p,figure,ul{margin:0}
h1{font-size:clamp(30px,6vw,44px);letter-spacing:-.035em;line-height:1.16;margin:4px 0 12px}
h2{font-size:20px;line-height:1.35;margin-bottom:12px}
p+p,ul{margin-top:8px}
ul{padding-left:22px}
li+li{margin-top:6px}
section,footer{margin-top:22px}
.verdict{padding:20px;background:#fff;border-left:5px solid currentColor;border-radius:5px}
.verdict p{color:#233e4f}
.verdict small,dt{font-size:13px;letter-spacing:.035em;font-weight:650}
.ready{color:#006954}
.failed{color:#a33222}
.needs_review{color:#895100}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:14px;margin:16px 0 0}
dt,footer,.hint{color:#4d626f}
dd{margin:3px 0 0;font-weight:560}
.views{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
figure,.result{border:1px solid #d1dce1;border-radius:7px;overflow:hidden;background:#fff}
figcaption{font-size:14px;padding:10px 12px;border-bottom:1px solid #d1dce1}
img{display:block;width:100%;height:clamp(160px,23vw,275px);object-fit:contain;
background:repeating-conic-gradient(#eef1f2 0 25%,white 0 50%) 0/16px 16px}
.result{display:flex;align-items:center;gap:12px;padding:14px 16px;margin:10px 0}
.result h3{font-size:16px;margin:0;flex:1}
.result dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr)) minmax(0,2fr);
flex:4;gap:12px;margin:0;font-variant-numeric:tabular-nums}
.hint,footer{font-size:14px}
.hint{margin-top:10px}
footer{border-top:1px solid #ccd7dc;padding-top:16px}
@media(max-width:700px){
.views{grid-template-columns:1fr}
.result{display:block}
.result dl{margin-top:8px;grid-template-columns:repeat(3,minmax(0,1fr))}
.result dl div:last-child{grid-column:1/-1}
img{height:230px}
}
@media print{body{background:white}.result,figure,.verdict{break-inside:avoid}a{color:inherit}}
"""


def _text(value) -> str:
    if value is None:
        return "—"
    if type(value) is int:
        return f"{value:,}"
    return escape(str(value), quote=True)


def _field(name: str, value) -> str:
    return f"<div><dt>{_text(name)}</dt><dd>{_text(value)}</dd></div>"


def _engine(name: str, values: dict) -> str:
    stats = "".join(_field(label, values.get(key)) for key, label in (
        ("changed", "Changed"), ("inside", "Inside"), ("outside", "Outside"),
        ("bbox", "Changed bounds"),
    ))
    for key, label in (("version","Renderer"), ("error","Unavailable"),
                       ("over_16","Pixels over 16 on white"), ("max_rgb_delta","Max RGB delta on white"),
                       ("reedit_drift","Second rename drift")):
        if key in values:
            stats += _field(label, values[key])
    if "export_drift" in values and "reedit_inside" not in values:
        stats += _field("Export drift", values["export_drift"])
    if "reedit_inside" in values:
        stats += _field("Edit 2 inside", values["reedit_inside"])
        stats += _field("Edit 2 outside", values.get("reedit_outside"))
        stats += _field("Export drift", values.get("export_drift"))
        stats += _field("Edit 2 export drift", values.get("reedit_export_drift"))
    if "visibility" in values:
        stats += _field("Text ink", values["visibility"]["ink_pixels"])
        stats += _field("Missing ink", values["visibility"]["missing_pixels"])
    return f'<div class="result"><h3>{_text(name)}</h3><dl>{stats}</dl></div>'


def _frame(out: Path, key: str, image: Image.Image) -> str:
    # Serialize only raster pixels. No input file names, metadata, or XML are
    # needed to display the evidence. Inline previews keep the HTML portable.
    image = image.convert("RGBA")
    image.info.clear()
    image.save(out / f"{key}.png", format="PNG")
    image.thumbnail((720, 720))
    buf = BytesIO()
    image.save(buf, format="PNG")
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    label = _FRAMES[key]
    return (
        f'<figure><figcaption><b>{label}</b><a href="{key}.png">Full PNG</a></figcaption>'
        f'<img alt="{label} preview" src="data:image/png;base64,{data}"></figure>'
    )


def write_report(out: Path, result: dict, images: dict[str, Image.Image],
                 saved: bytes | None = None) -> None:
    """Create a fresh report directory. Never open an existing one for writing.

    The caller decides which validated output, if any, to include as saved.
    The HTML can be viewed independently without loading the candidate SVG.
    """
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    payload = json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    previews = "".join(_frame(out, k, images[k]) for k in _FRAMES if k in images)
    if saved is not None:
        (out / "candidate.svg").write_bytes(saved)

    status = result.get("status")
    if status not in _VERDICTS:
        status = "needs_review"
    title, advice = _VERDICTS[status]
    operation = _OPERATIONS.get(result.get("operation"), "Verification")
    verified = result.get("export_verified")
    export = "Verified" if verified is True else "Not verified" if verified is False else "Not tested"
    scope = _text(result.get("scope") or "See report.json for the checks performed.")
    facts = _field("Saved export", export) + _field("Approved box", result.get("box"))
    facts += _field("Candidate file", "candidate.svg" if saved is not None else "None")
    if "selected" in result:
        operation = "External edit acceptance" if "submitted_sha256" in result else "Checked edit"
        facts += _field("Selected object", result["selected"])
        facts += _field("Requested " + result["requested_operation"], result["requested_value"])
        facts += _field("Region", result["region_source"])
    if saved is not None and status != "ready":
        advice = "Diagnostic candidate only. Do not deliver this file. " + advice
    checklist = ""
    if result.get("checks"):
        fields = "".join(_field(label, result["checks"].get(key, "not_tested").replace("_", " "))
                         for key, label in (("requested_content", "Requested change"),
                                            ("locality", "Other areas"), ("visibility", "Visibility"),
                                            ("reedit", "Second edit"), ("export", "Reopened export")))
        checklist = f"""<section><h2>Acceptance checks</h2><dl>{fields}</dl>
<p class="hint">The second edit runs on a temporary copy of the saved SVG. Missing ink counts
text pixels with alpha at least 128 that did not contribute visibly. These checks do not read the words.</p></section>"""
    reasons = "".join(f"<li>{_text(r)}</li>" for r in result.get("reasons", []))
    findings = f"<section><h2>Findings</h2><ul>{reasons}</ul></section>" if reasons else ""
    engines = "".join(_engine(k, v) for k, v in result.get("engines", {}).items())
    pixels = ""
    if engines:
        pixels = f"""<section><h2>Pixel checks</h2>{engines}
<p class="hint">Each row compares two renders from the same engine.
Outside counts changes beyond the approved box when one is set.
A dash indicates unavailable data. Zero changes can mean an edit had no visible effect.</p></section>"""
    if "structural_checks" in result:
        checks = "".join(_field(k.replace("_", " ").capitalize(), "Pass" if v else "Review")
                         for k, v in result["structural_checks"].items())
        checklist += f"<section><h2>Editing and accessibility</h2><dl>{checks}</dl></section>"
    if result.get("operation") == "links":
        facts += _field("Outcome", result["outcome"])
        for edit in result["edits"]:
            facts += _field(edit["tag"] + " · proposed ID", edit["old"] + " → " + edit["value"])
    if result.get("operation") == "visibility":
        rows = []
        for item in result["measurements"]:
            for engine, m in item["engines"].items():
                fields = _field("Ink", m["ink_pixels"]) + _field("Visible", m["visible_pixels"])
                fields += _field("Coverage", f"{m['coverage']:.2%}") + _field("Bounds", m["box"])
                rows.append(f'<div class="result"><h3>#{_text(item["id"])} · {_text(engine)}</h3><dl>{fields}</dl></div>')
        pixels = "<section><h2>Contribution on white</h2>" + "".join(rows) + "</section>" if rows else ""
    views = ""
    if previews:
        views = f"""<section><h2>Primary renderer</h2><div class="views">{previews}</div>
<p class="hint">The checkerboard shows transparency. Open the full PNGs in this folder
to inspect small details at the measured resolution. In edit diffs, green marks changes within the yellow box and red marks changes outside it. In export diffs, orange marks changes.</p></section>"""
    else:
        views = '<section><h2>Visual evidence</h2><p>No preview was recorded for this run.</p></section>'
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · SVG Verify MCP</title><style>{_STYLE}</style></head>
<body><main>
<header><b>SVG VERIFY MCP</b><a href="report.json">Full result JSON</a></header>
<section class="verdict {status}"><small>{operation}</small><h1>{title}</h1>
<p>{scope}</p><p><b>Next step</b> · {advice}</p><dl>{facts}</dl></section>
{findings}{checklist}{views}{pixels}
<footer>This verdict covers only the stated checks and tested renderers.
It cannot establish design intent or guarantee editability in other software.
Review the JSON for exact settings and any checks that were skipped.</footer>
</main></body></html>"""
    (out / "report.json").write_text(payload, encoding="utf-8")
    (out / "report.html").write_text(doc, encoding="utf-8")
