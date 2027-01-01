"""Reference-driven inspection and bounded repairs. The source is never replaced."""
from __future__ import annotations

import math
from pathlib import Path

from .model import SVGError, parse, read_svg, sha
from .render import RenderError, render, version
from .core import _box
from .targets import prepare


def _read_reference(path):
    from .reference import MAX_REFERENCE_BYTES
    p = Path(path)
    if not p.is_file() or p.suffix.lower() not in (".jpg",".jpeg",".png",".webp"):
        raise SVGError("Use a local PNG, JPEG or WebP file.")
    with p.open("rb") as stream:
        return stream.read(MAX_REFERENCE_BYTES + 1)


def run_reference(data:bytes, reference:bytes, *, operation="repair", align="strict", cross=True, box=None,
                  protect=None, limit=24, max_mae=None, out=None, chart=None):
    """Compare, localize, repair, or deliver with a user-specified absolute tolerance."""
    from .reference import heatmap, load_reference, locate, metrics, rgb
    if operation not in ("compare","diagnose","repair","deliver"):
        raise ValueError("Unknown reference operation.")
    if operation == "compare" and chart is not None:
        raise ValueError("Use diagnose, repair or deliver to check chart facts.")
    fixing = operation in ("repair","deliver")
    if type(cross) is not bool or (fixing and not cross):
        raise ValueError("Repair and delivery require both renderers.")
    if type(limit) is not int or not 1<=limit<=64:
        raise ValueError("Use an edit limit of 1 to 64.")
    if operation == "deliver":
        if type(max_mae) not in (float,int) or not 0<=max_mae<=255 or not math.isfinite(max_mae):
            raise ValueError("Provide a finite maximum RGB MAE from 0 to 255.")
    elif max_mae is not None:
        raise ValueError("Use deliver to set a maximum error.")
    if protect is not None and (not isinstance(protect,(list,tuple)) or len(protect)>128):
        raise ValueError("Specify up to 128 protected boxes.")
    if out is not None and Path(out).exists():
        raise FileExistsError("Choose a new output folder.")
    cross = cross or chart is not None
    engines=("inkscape","librsvg") if cross else ("inkscape",)
    r=dict(operation=operation, status="ready", outcome="measured", reasons=[], engines={},
           source_sha256=sha(data),reference_sha256=sha(reference),regions=[],edits=[],
           candidate=None, export_verified=False,deliverable=False,
           scope=("Lower local and page RGB error on white in both renderers. "
                  "Inspect residuals and transparency. Object IDs refer to the source." if fixing else
                  "Measured on white. A completed comparison does not certify a match."))
    if max_mae is not None:
        r["max_mae"]=max_mae
    frames = {} if out is not None else None
    saved = None
    phase = "input"
    try:
        doc=parse(data)
        r.update(size=list(doc.size), input=doc.summary())
        area = _box(box,doc.size) if box is not None else (0,0,*doc.size)
        protected = [_box(p,doc.size) for p in (protect or [])]
        r.update(box=list(area), protected=[list(b) for b in protected])
        phase="reference"
        ref=load_reference(reference,doc.size,align=align)
        r["alignment"]=dict(source_size=list(ref.info["source_size"]),resized=ref.info["resized"],
                            format=ref.info["format"],matte="white",mode=align)
        phase="compare"
        initial={}
        for engine in engines:
            initial[engine]=render(data,*doc.size,engine)
            r["engines"][engine]=dict(version=version(engine),before=metrics(ref,rgb(initial[engine])))
        primary=rgb(initial["inkscape"])
        if frames is not None:
            frames.update(reference=ref,before=primary,heatmap=heatmap(ref,primary))
        exact=all(v["before"]["abs_error"]==0 for v in r["engines"].values())
        targets=[]
        if operation!="compare" and (not exact or operation=="deliver" or chart is not None):
            phase="diagnose"
            _,d = prepare(data,cross=cross)
            if d["status"]=="ready":
                targets=d["targets"]
            else:
                r["reasons"].extend(d["reasons"])
                r.update(status="needs_review",outcome="withheld")
            r["object_count"]=len(targets)
        r["regions"]=locate(ref,primary,targets)
        if operation != "compare" and targets:
            from . import charts
            phase = "chart"
            r["chart"] = charts.analyze(data, targets, chart, frames=initial)
            if operation == "diagnose" and not exact:
                from .solver import additions
                r["suggestions"] = additions(doc, ref, primary, targets, advisory=True)[:48]
            findings = r["chart"]["checks"]
            mismatch = any(c["code"].startswith("contract") and c["status"]=="review"
                           for c in findings)
            if (chart is not None and mismatch) or (
                    operation == "deliver" and r["chart"]["status"] == "review"):
                reasons = r["chart"].get("visibility", {}).get("reasons", [])
                detail = reasons[0] if reasons else "See chart checks."
                raise SVGError("Review chart labels or values before delivery. " + detail)
        if chart is not None and not targets:
            raise SVGError("The supplied chart contract could not be verified.")
        if exact and r["status"] == "ready":
            r.update(outcome="matched")
            r["scope"]="Exact RGB match at the tested page size on white. No repair needed."
            if operation=="deliver":
                from .core import run
                check=run(data,operation="export",cross=True)
                if check["status"]!="ready":
                    raise SVGError("Source matches but re-export did not pass.")
                r.update(export_verified=True,deliverable=True,candidate_sha256=sha(data))
                saved=data
        elif fixing and targets:
            phase="repair"
            from .solver import solve
            saved=solve(doc,ref,initial,targets,r,area,protected,limit,frames,chart)
            if saved and r["chart"]["status"] == "review":
                r["deliverable"] = False
                r["reasons"].append("Only visual changes were accepted. Review the unresolved chart checks.")
    except (SVGError,RenderError) as exc:
        hard = phase=="input" or (phase=="reference" and "aspect ratio" not in str(exc))
        r.update(status="failed" if hard else "needs_review", outcome="blocked" if hard else "withheld",
                 failed_stage=phase, deliverable=False)
        r["reasons"].append(str(exc))
        saved=None
    if out is not None:
        from .repair_report import write
        if saved is not None:
            r["candidate"]="candidate.svg"
        write(Path(out),r,frames,saved)
    return r


def _run(path,reference,**kwargs):
    return run_reference(read_svg(path),_read_reference(reference),**kwargs)


def svg_compare(path,reference,*,align="strict",cross=False,out=None):
    """Measure a rendered SVG against an aligned raster image."""
    return _run(path,reference,align=align,operation="compare",cross=cross,out=out)


def svg_diagnose(path,reference,*,align="strict",cross=False,out=None,chart=None):
    """Locate residuals and nearby editable object handles."""
    return _run(path,reference,align=align,operation="diagnose",cross=cross,out=out,chart=chart)


def svg_repair(path,reference,*,align="strict",box=None,protect=None,limit=24,out=None,chart=None):
    """Recover missing rules, align native labels and repair local paint and positions."""
    return _run(path,reference,align=align,operation="repair",box=box,protect=protect,limit=limit,out=out,chart=chart)


def svg_deliver(path,reference,*,align="strict",max_mae,box=None,protect=None,limit=24,out=None,chart=None):
    """Also enforce a specified upper bound on the post-repair mean RGB error."""
    return _run(path,reference,align=align,operation="deliver",box=box,protect=protect,limit=limit,
                max_mae=max_mae,out=out,chart=chart)
