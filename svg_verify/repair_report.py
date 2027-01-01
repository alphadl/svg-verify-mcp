"""Offline, raster-only evidence for reference comparison and local repair."""
from __future__ import annotations

import base64
from html import escape
from io import BytesIO
import json
from pathlib import Path

from PIL import Image, ImageDraw

_FRAMES = {"reference": "Aligned reference", "before": "Original render",
           "after": "Repaired render", "heatmap": "Original error", "residual": "Residual error"}
_OPERATIONS = {"compare": "Reference comparison", "diagnose": "Difference diagnosis",
               "repair": "Local repair", "deliver": "Delivery check"}
_LABELS = {"ready": "Ready", "needs_review": "Review needed", "failed": "Check failed"}
_STYLE = """
*{box-sizing:border-box}
body{margin:0;color:#162c39;background:#f4f6f6;font:16px/1.55 system-ui,sans-serif}
main{margin:auto;width:min(1170px,94%);padding:25px 0 45px;overflow-wrap:anywhere}
header,.row,figcaption{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px}
header{padding:0 0 14px;border-bottom:2px solid #162c39;font-size:14px}
header b,.tag{letter-spacing:.08em;font-size:13px}
h1,h2,h3,figure,p,dl{margin:0}
h1{font-size:clamp(1.9rem,4vw,3rem);line-height:1.15;letter-spacing:-.04em;margin:7px 0 13px}
h2{font-size:1.32rem;letter-spacing:-.025em;margin:1.7rem 0 .5rem}
h3{font-size:1rem}p+p{margin-top:7px}
a{color:#125d95;text-underline-offset:3px}
.banner{color:#895100;border-left:5px solid currentColor;background:white;margin-top:20px;padding:19px;border-radius:6px}
.ready{color:#006452}.failed{color:#aa361d}
.banner p,dl,ul{color:#233e4f}
dl{display:grid;gap:10px 14px;grid-template-columns:repeat(auto-fit,minmax(min(135px,100%),1fr));margin-top:13px}
dt,.note,small,footer{font-size:14px;color:#4b6270}dd{margin:0;font-weight:620;font-variant-numeric:tabular-nums}
.note{margin:5px 0 13px}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(251px,100%),1fr))}
figure,article{border-radius:8px;border:1px solid #d2dde0;background:white;overflow:hidden}
article{padding:13px 15px;margin:10px 0}
figcaption{font-weight:600;font-size:14px;padding:10px 12px;border-bottom:1px solid #d2dde0}
figure img{width:100%;height:clamp(180px,23vw,325px);object-fit:contain;display:block;background:white}
figure a:focus img{outline:3px solid #1764ba;outline-offset:-3px}
figure:target{grid-column:1/-1;border-color:#226c8a}
figure:target img{height:auto;max-height:85vh}
details{margin-top:13px}summary{cursor:pointer;font-weight:600}
.local{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin:11px 0 5px}
.local>div{flex:1;min-width:min(152px,100%);text-align:center}
.local img{width:100%;height:134px;object-fit:contain;display:block;margin-bottom:3px}
code{font-size:13px;word-break:break-all}
footer{margin-top:24px;padding:14px 0;border-top:1px solid #b8ced8}
@media print{body{background:white}figure,article,.banner{break-inside:avoid}}
"""


def _t(value):
    if value is None:
        return "—"
    if type(value) is int:
        return f"{value:,}"
    if type(value) is float:
        return f"{value:,.4f}"
    return escape(str(value), quote=True)


def _field(label, value):
    return f"<div><dt>{_t(label)}</dt><dd>{_t(value)}</dd></div>"


def _engine(name, d):
    out = f'<article><div class="row"><h3>{_t(name)}</h3><small>{_t(d.get("version"))}</small></div>'
    for stage, title in (("before", "Original"), ("after", "Repaired")):
        if not isinstance(d.get(stage), dict):
            continue
        numbers = d[stage]
        fields = _field("Render", title)
        for k, label in (("mae","RGB MAE"), ("abs_error","RGB error sum"), ("edge_mae","Edge MAE"),
                         ("changed_pixels","Different pixels"), ("significant_pixels","Over 16 levels")):
            fields += _field(label, numbers.get(k))
        out += f"<dl>{fields}</dl>"
    if "after" in d and "before" in d:
        warnings = [label for key, label in (("edge_mae", "Edge MAE increased."),
                    ("significant_pixels", "More pixels exceed 16 levels of error."))
                    if d["after"].get(key, 0) > d["before"].get(key, 0)]
        if warnings:
            out += '<p class="banner"><b>Review details.</b> ' + " ".join(warnings) + "</p>"
    more = "".join(_field(label, d[k]) for k, label in (
        ("changed", "Changed by edit"), ("outside", "Outside regions"),
        ("matched_regressions", "Exact match losses"), ("near_regressions", "Near match losses"),
        ("local_before", "Local error before"),
        ("local_after", "Local error after"), ("export_drift", "Export drift"),
        ("reedit_drift", "Undo drift")) if k in d)
    return out + (f"<dl>{more}</dl>" if more else "") + "</article>"


def _uri(image):
    buf = BytesIO()
    image.info.clear()
    image.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _frame(out, frames, key):
    if key not in frames:
        return ""
    frame = frames[key].convert("RGBA")
    frame.info.clear()
    frame.save(out/(key+".png"), format="PNG")
    frame.thumbnail((1200, 1000), Image.Resampling.LANCZOS)
    label = _FRAMES[key]
    return (f'<figure id="frame-{key}"><figcaption>{label}<a href="{key}.png">Full PNG</a></figcaption>'
            f'<a href="#frame-{key}"><img src="{_uri(frame)}" alt="Enlarge {label}"></a></figure>')


def _crops(frames, box):
    if not isinstance(box, (tuple,list)) or len(box) != 4 or any(type(v) is not int for v in box):
        return ""
    x, y, r, b = box
    result = []
    for key in ("reference","before","after"):
        frame = frames.get(key)
        if frame is None or not (0 <= x < r <= frame.width and 0 <= y < b <= frame.height):
            continue
        pad = max(12, max(r-x,b-y)//3)
        left, top = max(0,x-pad), max(0,y-pad)
        thumb = frame.crop((left,top,min(r+pad,frame.width),min(b+pad,frame.height))).convert("RGBA")
        bounds = (x-left,y-top,r-left-1,b-top-1)
        # Draw only on a disposable preview. Leave all full-size evidence untouched.
        ImageDraw.Draw(thumb).rectangle(bounds, outline="#ef3860", width=max(1, max(thumb.size)//200))
        thumb.thumbnail((360,195), Image.Resampling.LANCZOS)
        result.append(f'<div><img alt="{_FRAMES[key]} detail" src="{_uri(thumb)}"><small>{_FRAMES[key]}</small></div>')
    return '<div class="local">' + "".join(result) + "</div>" if result else ""


def _chart(r):
    chart = r.get("chart")
    if not chart:
        return ""
    after = r.get("chart_after")
    statuses = {"pass": "Passed", "review": "Review needed", "unknown": "No applicable checks"}
    facts = _field("Original", statuses.get(chart.get("status"), "Unknown"))
    if after:
        facts += _field("Repaired", statuses.get(after.get("status"), "Unknown"))
    facts += _field("Movement locks", len(chart.get("protected") or []))
    facts += _field("Linked color groups", len(chart.get("paint_links") or []))
    scope = chart.get("scope") or "Internal structure and supplied facts only."
    out = (f'<h2>Chart consistency</h2><article><dl>{facts}</dl>'
           f'<p class="note">{_t(scope)} Unchecked values still require comparison with the source data.</p>')
    stages = [("Original", chart)]
    if after and (after.get("checks") != chart.get("checks") or after.get("visibility")):
        stages.append(("Repaired", after))
    for title, stage in stages:
        checks = stage.get("checks") or []
        if not checks:
            continue
        title = "Original and repaired" if after and len(stages) == 1 else title
        unit = "check" if len(checks) == 1 else "checks"
        out += f"<h3>{title} · {len(checks)} {unit}</h3><ul>"
        # Keep contract failures visible even when there are many passing rows.
        for item in sorted(checks, key=lambda c: c.get("status") != "review")[:12]:
            status = statuses.get(item.get("status"), "Unknown")
            row = f'<b>{status}</b> · {_t(item.get("message"))}'
            if item.get("id"):
                row += f' <code>{_t(item["id"])}</code>'
            if "expected_y" in item:
                measured = item.get("measured_y")
                row += f' · Expected Y {_t(item["expected_y"])} px'
                row += f' · Measured Y {_t(measured)} px' if measured else ' · No reliable measurement'
            out += f"<li>{row}</li>"
        out += "</ul>"
        if len(checks) > 12:
            out += '<p class="note">See the JSON for all checks.</p>'
        for item in (stage.get("visibility") or {}).get("measurements", []):
            for engine, data in item["engines"].items():
                out += (f'<p class="note"><code>{_t(item["id"])}</code> · {_t(engine)} · '
                        f'{_t(data["visible_pixels"])} of {_t(data["ink_pixels"])} isolated ink pixels '
                        f'contributed on white.</p>')
    return out + "</article>"


def _proposals(r):
    counts = r.get("proposals_by_type") or {}
    suggestions = r.get("suggestions") or []
    if not (counts or suggestions or "proposed" in r or r.get("fallback_reason") or r.get("proposed_mae")):
        return ""
    out = "<h2>Repair proposals</h2>"
    fields = _field("Considered", r["proposed"]) if "proposed" in r else ""
    fields += "".join(_field(f"{engine} proposed MAE", value)
                      for engine, value in (r.get("proposed_mae") or {}).items())
    fields += "".join(_field(label, counts[key]) for key, label in (
        ("geometry", "Missing rules"), ("layout", "Label moves"),
        ("contours","Bézier or diagonal paths"), ("multiline","Rows in text blocks"),
        ("matched","Visual matches"), ("appearance","Measured paints"),
        ("ambiguous_moves_held", "Ambiguous or conflicting positions held"),
        ("order_moves_held", "Sibling crossings held"), ("data_moves_held", "Data moves held")) if key in counts)
    if fields:
        out += f"<dl>{fields}</dl>"
    if counts.get("data_moves_held"):
        out += '<p class="note">Moving a chart mark could change its encoded value. These moves were excluded.</p>'
    if r.get("expansion_held"):
        out += f'<p><b>Additional changes withheld</b> · {_t(r["expansion_held"])}</p>'
    if r.get("fallback_reason"):
        out += f'<p><b>Reason for retry</b> · {_t(r["fallback_reason"])}</p>'
    if suggestions:
        out += '<p class="note">Suggestions only. No changes were applied.</p>'
        for e in suggestions[:8]:
            out += _object(e, {}, proposed=True)
        if len(suggestions) > 8:
            out += '<p class="note">See the JSON for all suggestions.</p>'
    return out


def _object(e, frames, *, proposed=False):
    attr = e.get("attr")
    kind = ("New path" if attr == "insert" else
            "Native label position" if e.get("kind") in ("text","tspan") else
            "Object position" if attr == "transform" else "Paint")
    fields = "".join(_field(label, e[key]) for key, label in (
        ("id","Object"), ("attr","Attribute"), ("old","Original value"), ("box","Local region"))
        if key in e)
    value = e.get("value")
    if attr == "insert" and isinstance(value, dict):
        fields += "".join(_field(label, value.get(key)) for key, label in (
            ("d","Path"), ("stroke","Stroke"), ("stroke-width","Stroke width")))
    elif "value" in e:
        fields += _field("Proposed value" if proposed else "New value", value)
    if e.get("curve"):
        fields += _field("Contour model", e["curve"])
    if e.get("layout"):
        row = e["layout"]
        fields += _field("Text block", f'Row {row["line"]} of {row["lines"]}, shift {row["shift"]} px')
    if e.get("match"):
        match = e["match"]
        fields += _field("Object role",match["role"]) + _field("Appearance",match["appearance"])
        fields += _field("Boundary agreement",match["boundary"]) + _field("Sibling count",match["peers"])
    if e.get("appearance"):
        fields += _field("Pixels supporting the paint fit",e["appearance"]["pixels"])
    out = f'<article><h3>{kind} · {_t(e.get("reason", "Proposed change"))}</h3><dl>{fields}</dl>'
    if proposed and e.get("advisory"):
        out += '<p class="note">Manual review only. This move risks disturbing matching pixels.</p>'
    if e.get("evidence") and not proposed:
        out += "<details><summary>Local RGB error and pixel checks</summary>"
        for engine, metrics in e["evidence"].items():
            fields = "".join(_field(label, metrics[key]) for key, label in (
                ("before","Error before"), ("after","Error after"), ("changed","Changed pixels"),
                ("matched_regressions","Exact match losses"), ("near_regressions","Near match losses"),
                ("text_touched","Protected text touched"), ("passed","Passed")) if key in metrics)
            out += f"<h3>{_t(engine)}</h3><dl>{fields}</dl>"
        out += "</details>"
    if e.get("box") and frames:
        out += '<details><summary>Inspect this object</summary>' + _crops(frames, e["box"]) + '</details>'
    return out + '</article>'


def _details(r, frames):
    html = _proposals(r)
    edits = r.get("edits") or []
    if edits:
        html += "<h2>Object changes</h2>"
        # Surface structural edits even when the first 16 changes are all paint.
        ordered = sorted(edits, key=lambda e: e.get("attr") != "insert" and e.get("kind") != "text")
        html += "".join(_object(e, frames) for e in ordered[:16])
        if len(edits) > 16:
            html += '<p class="note">See the JSON for all changes.</p>'
    regions = r.get("regions") or []
    if not regions:
        return html
    html += ('<h2>Inspect differences</h2><p class="note">Pink outlines mark the original error regions. '
             'Coordinates use exclusive right and bottom edges. Nearby objects are suggestions. '
             'Their boxes can overlap without causing the error.</p>')
    for i, region in enumerate(regions[:16]):
        box = region.get("box")
        ids = ", ".join(map(str, region.get("targets") or []))
        html += (f'<article><div class="row"><h3>Region {i+1} · {_t(box)}</h3>'
                 f'<small>Peak-channel RMS {_t(region.get("score"))}</small></div>'
                 + _crops(frames, box)
                 + f'<p class="note">Nearby IDs · <code>{_t(ids or None)}</code></p></article>')
    if len(regions) > 16:
        html += '<p class="note">See the JSON for all regions.</p>'
    return html


def write(out: Path, r: dict, frames: dict[str, Image.Image], saved: bytes | None = None):
    """Create a fresh directory. Untrusted SVG source is never embedded in HTML."""
    out = Path(out)
    payload = json.dumps(r, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    out.mkdir(parents=True, exist_ok=False)
    status = r.get("status")
    if status not in _LABELS:
        status = "needs_review"
    operation = _OPERATIONS.get(r.get("operation"), "Reference review")
    previews = "".join(_frame(out, frames, k) for k in ("reference","before","after"))
    maps = "".join(_frame(out, frames, k) for k in ("heatmap","residual"))
    facts = _field("Page pixels", r.get("size"))
    if r.get("alignment"):
        alignment = r["alignment"]
        facts += _field("Reference pixels", alignment.get("source_size"))
        facts += _field("Resized to page", alignment.get("resized"))
    if r.get("operation") in ("repair","deliver"):
        facts += _field("Verified export", r.get("export_verified"))
        facts += _field("Accepted edits", len(r.get("edits") or []))
        if "deliverable" in r:
            facts += _field("Delivery", "Allowed" if r["deliverable"] else "Held")
        if r.get("followup"):
            facts += _field("Regions changed in a second edit", len(r["followup"]["values"]))
    if "max_mae" in r:
        facts += _field("Maximum RGB MAE", r["max_mae"])
    facts += _field("Candidate file", "candidate.svg" if saved is not None else "None")
    reasons = "".join(f"<li>{_t(reason)}</li>" for reason in r.get("reasons") or [])
    scope = _t(r.get("scope") or "Inspect the JSON for the requirements tested.")
    verdict = _LABELS[status]
    if status == "ready":
        verdict = {"measured":"Comparison complete", "matched":"Exact render match",
                   "improved":"Improved match"}.get(r.get("outcome"), verdict)
    parts = [f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{verdict} · SVG Verify</title><style>{_STYLE}</style></head>
<body><main><header><b>SVG VERIFY MCP</b><a href="report.json">Full result JSON</a></header>
<section class="banner {status}"><b class="tag">{operation}</b><h1>{verdict}</h1>
<p>{scope}</p><dl>{facts}</dl></section>"""]
    if reasons:
        parts.append(f"<h2>Findings</h2><ul>{reasons}</ul>")
    parts.append(_chart(r))
    if r.get("followup"):
        parts.append('<p class="note">A temporary copy received a different color or a half-step translation '
                     'for each repaired object. Both renderers saw a change in every repair box and none '
                     'outside the boxes or in protected text. The test edits were discarded.</p>')
    if previews:
        parts.append(f'<h2 id="renders">Render comparison</h2><p class="note">Inkscape on white. Select a preview to enlarge it. '
                     f'Use the PNG links for exact pixels.</p><div class="grid">{previews}</div>')
    engines = r.get("engines") or {}
    if engines:
        parts.append('<h2>Measured error</h2><p class="note">Lower error is closer to the reference on white. '
                     'RGB MAE averages absolute channel differences. Edge MAE compares adjacent brightness changes. '
                     'A significant pixel differs by more than 16 levels in any channel.</p>')
        parts.extend(_engine(k,v) for k,v in engines.items())
    if maps:
        parts.append('<h2>Where pixels differ</h2><p class="note">Largest channel difference per pixel. '
                     'Navy means zero, blue and teal mark smaller errors, orange and yellow mark larger ones.</p>'
                     f'<div class="grid">{maps}</div>')
    parts.append(_details(r, frames))
    parts.append('<footer><p>Pixel evidence cannot establish the meaning of text, dimensions or design intent. '
                 'Review any remaining differences before delivery.</p>')
    for key, label in (("source_sha256","Source"), ("reference_sha256","Reference"),
                       ("candidate_sha256","Candidate")):
        if r.get(key):
            parts.append(f'<p>{label} SHA-256 · <code>{_t(r[key])}</code></p>')
    parts.append('</footer></main></body></html>')
    (out/"report.json").write_text(payload, encoding="utf-8")
    (out/"report.html").write_text("".join(parts), encoding="utf-8")
    if saved is not None:
        (out/"candidate.svg").write_bytes(saved)
