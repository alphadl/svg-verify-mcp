"""From original bytes to an independently checked, releasable copy."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree as ET
from PIL import Image

from .core import _box, difference, run
from .intent import Clarify, Intent, parse_request, resolve
from .model import HEX, SVGError, edit, parse, read_svg, sha
from .render import query_boxes, render, RenderError
from .report import write_report
from .targets import prepare


def _suggest(source, target, intent, items):
    # Only source geometry and the requested, staged value can determine the
    # automatic region. Never use the candidate or its observed pixel diff.
    from .targets import page_box

    box = target["box"][:]
    if intent.op == "text":
        staged = edit(parse(source), target["id"], intent.op, intent.value)
        new = page_box(query_boxes(staged).get(target["id"]), parse(staged))
        if not new:
            raise Clarify("No measurable replacement bounds. Inspect the layout.", [target])
        box = [min(box[0], new[0]), min(box[1], new[1]),
               max(box[2], new[2]), max(box[3], new[3])]
        for other in items:
            if other is target or not other.get("text"):
                continue
            a, b, c, d = other["box"]
            if max(a, box[0]) < min(c, box[2]) and max(b, box[1]) < min(d, box[3]):
                raise Clarify("The proposed region intersects another label. Check the layout and supply a box.",
                              [target, other])
    return box


def _align(source, working, candidate, key, cross):
    """Carry anonymous handles across identical element order only, with a render proof."""
    original, marked, submitted = (parse(x) for x in (source, working, candidate))
    if source == working or marked.ids.keys() <= submitted.ids.keys():
        return candidate
    if key in original.ids and key not in submitted.ids:
        raise SVGError("The submitted SVG lost the required target ID.")
    if submitted.viewport != original.viewport or submitted.size != original.size:
        raise SVGError("The submitted page changed.")
    nodes = list(submitted.root.iter())
    if len(nodes) != len(list(marked.root.iter())):
        raise Clarify("Cannot bind an anonymous object after elements were added or removed.")
    for a, b, c in zip(original.root.iter(), marked.root.iter(), nodes):
        if (a.tag, a.get("id")) != (c.tag, c.get("id")):
            raise Clarify("The source element order or IDs changed. Supply stable IDs.")
        if a.get("id") is None and b.get("id"):
            c.set("id", b.get("id"))
    bound = ET.tostring(submitted.root, encoding="UTF-8")
    parse(bound)
    for engine in (("inkscape", "librsvg") if cross else ("inkscape",)):
        def pixels(data):
            return render(data, *original.size, engine)
        if difference(pixels(candidate), pixels(bound))[0]["changed"]:
            raise Clarify("Candidate ID binding changed the rendered result.")
    return bound


def _from_plan(plan, discovery):
    if not isinstance(plan, dict) or set(plan) - {
        "schema", "source_sha256", "target", "op", "value", "from_color", "box"
    }:
        raise SVGError("Invalid plan fields.")
    if plan.get("schema") != "svg-verify/1":
        raise SVGError("Use a plan saved by SVG Verify.")
    if plan.get("source_sha256") != discovery["source_sha256"]:
        raise SVGError("Source changed since selection. Pick again on the current file.")
    op, key = plan.get("op"), plan.get("target")
    if op not in ("fill", "stroke", "text") or not isinstance(key, str) or not key:
        raise SVGError("Invalid operation or target.")
    value, old = plan.get("value"), plan.get("from_color")
    if not isinstance(value, str) or not value.strip() or len(value) > 4096:
        raise SVGError("Specify one nonempty replacement.")
    if old is not None and (op == "text" or not isinstance(old, str) or not HEX.fullmatch(old)):
        raise SVGError("Expected a six-digit source paint.")
    picked = next((x for x in discovery["targets"] if x["id"] == key), None)
    if not picked:
        raise Clarify("Selected object is no longer available.")
    return picked, Intent(op, value, "#"+key, old)


def _evaluate(working, submitted, args, cross, meta, out):
    # Ordinary low-level probes may preserve a failed candidate for debugging.
    # The high-level edit never forwards it. Read back only the verified bytes.
    with TemporaryDirectory(prefix="svg-edit-") as tmp:
        folder = Path(tmp) / "stage"
        outpath = folder if out is not None else None
        if submitted is None:
            result = run(working, operation="probe", cross=cross, out=outpath, **args)
        else:
            from .proof import verify_handoff
            result = verify_handoff(working, submitted, cross=cross, out=outpath, **args)
        result.update(meta)
        passed = (result["status"] == "ready" and result.get("export_verified") is True
                  and all(result.get("checks", {}).get(name) == "ready" for name in
                          ("requested_content", "locality", "visibility", "reedit", "export")))
        if not passed and result["status"] == "ready":
            result["status"] = "needs_review"
            result["reasons"].append("The complete edit, visibility, re-edit and export evidence is required.")
        payload = None
        frames = {}
        if out is not None:
            if passed:
                file = folder / "candidate.svg"
                if not file.is_file() or sha(payload := file.read_bytes()) != result.get("candidate_sha256"):
                    raise SVGError("The saved bytes do not match the verified export.")
            for name in ("before","after","diff"):
                p = folder / (name+".png")
                if p.is_file():
                    with Image.open(p, formats=["PNG"]) as img:
                        frames[name] = img.copy()
        result["candidate"] = "candidate.svg" if payload is not None else None
        if out is not None:
            write_report(Path(out), result, frames, payload)
        return result


def edit_bytes(data, request=None, *, plan=None, after=None, box=None, cross=False, out=None):
    """Perform one bounded edit or check a supplied candidate. No network or model call."""
    if (request is None) == (plan is None):
        raise ValueError("Choose exactly one instruction or picker plan.")
    if out is not None and Path(out).exists():
        raise FileExistsError("Choose a new output directory.")
    if type(cross) is not bool:
        raise ValueError("cross must be a boolean.")
    working, d = prepare(data, cross=cross)
    meta = dict(source_sha256=sha(data), working_sha256=d.get("working_sha256"),
                discovery={k:d.get(k) for k in ("total","generated","engines")})
    if after is not None:
        meta["submitted_sha256"] = sha(after)
    r = dict(operation="edit", status=d["status"], reasons=list(d["reasons"]), candidate=None,
             scope="A single checked edit to a copy of this source.", export_verified=False, engines={})
    try:
        if d["status"] == "ready":
            if plan is None:
                intent = parse_request(request)
                target = resolve(intent, d["targets"])
            else:
                if box is not None:
                    raise SVGError("A picker plan cannot be overridden with --box.")
                target, intent = _from_plan(plan, d)
                box = plan.get("box")
            if not intent.value.strip():
                raise Clarify("Use a visible replacement.")
            old = intent.old if intent.op != "text" else None
            if target["kind"] == "use" and intent.op != "text" and old is None:
                options = target["paint_options"][intent.op]
                if len(options) != 1:
                    raise Clarify("Choose the original paint of the shared instance.", [target])
                old = options[0]
            if intent.op == "text" and target.get("text") is None:
                raise Clarify("Select a leaf text or tspan, rather than an outline or group.", [target])
            auto = box is None
            if auto:
                box = _suggest(working, target, intent, d["targets"])
            x,y,right,bottom = _box(box,d["size"])
            if [x,y,right,bottom] == [0,0,*d["size"]]:
                raise Clarify("A whole-page box protects nothing. Select a smaller region.", [target])
            meta.update(region_source="inferred" if auto else "explicit", selected=target["id"],
                        requested_operation=intent.op, requested_value=intent.value)
            args = dict(target=target["id"], op=intent.op, value=intent.value,
                        from_color=old, box=[x,y,right,bottom])
            submitted = _align(data, working, after, target["id"], cross) if after is not None else None
            return _evaluate(working, submitted, args, cross, meta, out)
    except Clarify as exc:
        r.update(status="needs_review", reasons=[str(exc)], choices=exc.choices)
    except RenderError as exc:
        r.update(status="needs_review", reasons=[str(exc)])
    except SVGError as exc:
        r.update(status="failed", reasons=[str(exc)])
    r.update(meta)
    if out is not None:
        write_report(Path(out), r, {})
    return r


def load_plan(path):
    path = Path(path)
    if path.suffix.lower() != ".json" or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Select a JSON plan up to 64 KiB.")
    obj = json.loads(path.read_bytes())
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON plan object.")
    return obj


def svg_edit(path, request=None, *, plan=None, after=None, box=None, cross=False, out=None):
    """Resolve a local instruction or an approved picker plan on the exact source file."""
    return edit_bytes(read_svg(path), request, plan=plan, after=read_svg(after) if after is not None else None,
                      box=box, cross=cross, out=out)
