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


def _solve(data, doc, ref, initial, targets, result, area, protected, limit, frames):
    from . import guard, moves, paints
    from .recheck import verify_followup
    from .reference import rgb, heatmap

    # Proposals use only the source and reference. No change can widen the
    # predeclared regions, even on subsequent passes.
    base = rgb(initial["inkscape"])
    proposals = (paints.propose(data, ref, base, targets, limit=96)
                 + moves.propose(data, ref, base, targets, limit=96))
    result["proposed"] = len(proposals)
    text_mask = guard.mask_for(doc.size,guard.text_boxes(doc,targets))
    pool = proposals
    changes = guard.select(doc,targets,pool,area,protected,limit)
    result["attempts"] = []
    for attempt in range(4):
        if not changes:
            break
        candidate = guard.patch(data,changes)
        kept = set(range(len(changes)))
        staged, reports, region_stats = {}, {}, {}
        for engine, before in initial.items():
            staged[engine]=render(candidate,*doc.size,engine)
            stats,details = guard.inspect(ref,before,staged[engine],changes,text_mask)
            reports[engine]=stats
            region_stats[engine]=details
            if stats["outside"]:
                raise SVGError(f"{engine}: changes escaped the proposed regions. No file released.")
            kept.intersection_update(i for i,x in enumerate(details) if x["passed"])
        result["attempts"].append(dict(tested=len(changes), passed=len(kept)))
        if len(kept)==len(changes):
            evidence={k:{**result["engines"][k],**reports[k]} for k in initial}
            proof = guard.verify(data,candidate,changes,initial,staged,ref,evidence)
            for i,e in enumerate(changes):
                e["evidence"]={k:stats[i] for k,stats in region_stats.items()}
            threshold = result.get("max_mae")
            if threshold is not None and any(v["after"]["mae"]>threshold for v in evidence.values()):
                result["proposed_mae"]={k:v["after"]["mae"] for k,v in evidence.items()}
                raise SVGError("The candidate exceeds the requested maximum RGB MAE. Hold delivery.")
            proof["followup"] = verify_followup(candidate, changes, staged, text_mask)
            result.update(proof, engines=evidence, edits=changes, outcome="improved",
                          candidate_sha256=sha(candidate), deliverable=True)
            if frames is not None:
                frames["after"]=rgb(staged["inkscape"])
                frames["residual"]=heatmap(ref,frames["after"])
            return candidate
        # Reject individual regressions, then render the reduced set again.
        # Only disjoint, independently improving objects can proceed.
        bad = {c["index"] for i,c in enumerate(changes) if i not in kept}
        pool = [p for p in pool if p["index"] not in bad]
        if attempt < 2:
            changes = guard.select(doc,targets,pool,area,protected,limit)
        else:
            changes = [c for i,c in enumerate(changes) if i in kept]
        del staged
    result.update(status="needs_review",outcome="withheld")
    result["reasons"].append("No safe gain confirmed. Inspect the difference map and protected regions.")
    return None


def run_reference(data:bytes, reference:bytes, *, operation="repair", align="strict", cross=True, box=None,
                  protect=None, limit=24, max_mae=None, out=None):
    """Compare, localize, repair, or deliver with a user-specified absolute tolerance."""
    from .reference import heatmap, load_reference, locate, metrics, rgb
    if operation not in ("compare","diagnose","repair","deliver"):
        raise ValueError("Unknown reference operation.")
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
        if operation!="compare" and not exact:
            phase="diagnose"
            _,d = prepare(data,cross=cross)
            if d["status"]=="ready":
                targets=d["targets"]
            else:
                r["reasons"].extend(d["reasons"])
                r.update(status="needs_review",outcome="withheld")
            r["object_count"]=len(targets)
        r["regions"]=locate(ref,primary,targets)
        if exact:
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
            saved=_solve(data,doc,ref,initial,targets,r,area,protected,limit,frames)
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


def svg_diagnose(path,reference,*,align="strict",cross=False,out=None):
    """Locate residuals and nearby editable object handles."""
    return _run(path,reference,align=align,operation="diagnose",cross=cross,out=out)


def svg_repair(path,reference,*,align="strict",box=None,protect=None,limit=24,out=None):
    """Return reversible, dual-renderer local improvements where supported."""
    return _run(path,reference,align=align,operation="repair",box=box,protect=protect,limit=limit,out=out)


def svg_deliver(path,reference,*,align="strict",max_mae,box=None,protect=None,limit=24,out=None):
    """Also enforce a specified upper bound on the post-repair mean RGB error."""
    return _run(path,reference,align=align,operation="deliver",box=box,protect=protect,limit=limit,
                max_mae=max_mae,out=out)
