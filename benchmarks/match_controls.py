"""Controlled object displacements in selected frozen SVGs, separate from gallery scores."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from lxml import etree as ET
import numpy as np

from .fetch import check_hash, manifest
from svg_verify import charts, guard, matching, moves
from svg_verify.model import SHAPES, URL, parse, sha
from svg_verify.reference import rgb
from svg_verify.render import render
from svg_verify.repair import run_reference
from svg_verify.targets import prepare


def select(doc, targets, before, locked):
    """Choose by source geometry and visibility only, before running any repair."""
    roles = matching._scope(doc, targets)
    linked = moves._locked(doc)
    image = np.asarray(before)
    for t in targets:
        i = t["index"]
        if t["kind"] not in SHAPES or i in locked:
            continue
        n, _, _, restricted = roles[i]
        x,y,r,b = t["box"]
        if (restricted or len(n) or min(r-x,b-y)<3 or max(r-x,b-y)>72 or
                any(a.get("id") in linked or any(URL.search(v) for v in a.attrib.values())
                    for a in (n,*n.iterancestors()))):
            continue
        patch = image[y:b,x:r]
        rim = np.concatenate([patch[0],patch[-1],patch[:,0],patch[:,-1]])
        bg = np.median(rim,axis=0)
        ink = abs(patch.astype(np.int16)-bg).max(axis=2)
        if ((ink>=20).sum()<6 or abs(rim-bg).max()>8):
            continue
        for k,l in ((32,0),(40,0),(24,0),(24,24),(32,16),(24,8),(16,32),(8,24)):
            for dx,dy in ((k,l),(-k,l),(l,-k),(-l,-k),(l,k),(-l,k),(k,-l),(-k,-l)):
                if abs(dx)<r-x and abs(dy)<b-y:
                    continue
                a,c,u,v = x+min(dx,0),y+min(dy,0),r+max(dx,0),b+max(dy,0)
                if min(a,c,doc.size[0]-u,doc.size[1]-v)<2:
                    continue
                if abs(image[y+dy:b+dy,x+dx:r+dx]-bg).max()>8:
                    continue
                if any(t["index"]!=o["index"] and guard.overlaps((a,c,u,v),o["box"])
                       and o["kind"] in ("text","tspan") for o in targets):
                    continue
                value = moves._translation(doc,n,dx,dy)
                if value:
                    return n,t,dx,dy,value


# Exploratory subset screened for available space, independent of solver outcomes.
CASES = ("architecture-10","cad-02","cad-05","cad-09","scenes-01","scenes-03","science-01","science-04")


def evaluate(job):
    folder, entry = job
    key = entry["id"]
    raw = (folder/(key+".svg")).read_bytes()
    check_hash(raw,entry)
    doc = parse(raw)
    base = render(raw,*doc.size,"inkscape")
    goal = rgb(base)
    targets = prepare(raw)[1]["targets"]
    facts = charts.analyze(raw,targets)
    row = dict(id=key,original_sha256=sha(raw),placement="skipped")
    selection = select(doc,targets,goal,facts["protected"])
    if not selection:
        return dict(row,reason="No eligible isolated native shape and empty destination.")
    node,t,dx,dy,value = selection
    node.set("transform",value)
    damaged = ET.tostring(doc.root,encoding="UTF-8")
    frame = render(damaged,*doc.size,"inkscape")
    x,y,r,b = t["box"]
    landing = (x+dx,y+dy,r+dx,b+dy)
    delta = guard._delta(base,frame)
    empty = np.asarray(rgb(frame))[y:b,x:r]
    mask = guard.mask_for(doc.size,[t["box"],landing])
    row.update(index=t["index"],kind=t["kind"],shift_px=[dx,dy])
    if (not delta.crop(t["box"]).getbbox() or not delta.crop(landing).getbbox()
            or (np.asarray(delta)[np.asarray(mask)==0]!=0).any()
            or np.ptp(empty,axis=(0,1)).max()>16):
        return dict(row,reason="Translation failed the isolation or visibility control.")
    png = BytesIO()
    goal.save(png,"PNG")
    with TemporaryDirectory() as temp:
        dest = Path(temp)/"evidence"
        report = run_reference(damaged,png.getvalue(),out=dest)
        approved = report["outcome"]=="improved"
        path = dest/"candidate.svg"
        if path.exists()!=approved or report["source_sha256"]!=sha(damaged):
            raise ValueError("Inconsistent candidate status")
        saved = path.read_bytes() if approved else damaged
        actions = report["edits"]
        moves_found = [e for e in actions if e["index"]==t["index"] and e["attr"]=="transform"]
        inverse = moves._translation(doc,node,-dx,-dy)
        same = bool(moves_found and moves_found[0]["value"]==inverse)
        if approved:
            probe = report["followup"]
            if not (sha(saved)==report["candidate_sha256"] and report["reversible"]
                    and report["export_verified"] and probe["restored"]
                    and not probe["outside"] and not probe["text_touched"]
                    and all(min(counts)>0 for counts in probe["changed_per_box"].values())):
                raise ValueError("Candidate failed structural or follow-up verification")
        row.update(damaged_sha256=sha(damaged),reference_sha256=sha(png.getvalue()),
                   candidate_sha256=report.get("candidate_sha256"),outcome=report["outcome"],
                   edits=len(actions),same_object_inverse=same,
                   export_verified=report["export_verified"],undo_verified=report.get("reversible"),
                   followup_verified=bool(approved),engines={})
        for engine, evidence in report["engines"].items():
            intact = base if engine=="inkscape" else render(raw,*doc.size,engine)
            result = render(saved,*doc.size,engine)
            error = guard._delta(intact,result)
            changed = sum(error.histogram()[1:])
            controls = ("outside","matched_regressions","near_regressions","export_drift","reedit_drift")
            if approved and (any(evidence[k] for k in controls) or
                             evidence["after"]["abs_error"]>=evidence["before"]["abs_error"]):
                raise ValueError("Candidate failed visual verification")
            row["engines"][engine] = dict(version=evidence["version"],pixels_vs_intact=changed,
                before=evidence["before"]["abs_error"],after=evidence.get("after",evidence["before"])["abs_error"],
                **{k:evidence.get(k) for k in controls})
        exact = same and len(row["engines"])==2 and all(
            v["pixels_vs_intact"]==0 for v in row["engines"].values())
        row["placement"] = ("exact" if exact else "partial" if moves_found else
                            "other" if approved else "withheld")
        print(key,row["placement"], row["edits"],flush=True)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("--jobs",type=int,choices=(1,2),default=2)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    entries = {r["id"]:r for r in manifest()}
    with ProcessPoolExecutor(args.jobs) as pool:
        rows = list(pool.map(evaluate,[(args.corpus,entries["usvg-"+n]) for n in CASES]))
    counts = Counter(r["placement"] for r in rows)
    report = dict(method="Exploratory synthetic translations in eight pinned gallery SVGs screened for "
        "available space. Separate from original pairs. Choose the first isolated native non-data shape "
        "in document order with a uniform rim and an empty destination 24 to 40 pixels away. Exclude "
        "text, instances, shared marks and URLs. Check both ends for visibility and isolation before repair. "
        "Supply only the damaged SVG and an intact Inkscape PNG. Exact requires an inverse translation "
        "of the same node and full-page RGBA equality to each engine's intact image. Partial means a "
        "non-exact move of the same node. Other means only unrelated edits were accepted.",
        files=len(rows),attempted=len(rows)-counts["skipped"],
        outcomes={k:counts[k] for k in ("exact","partial","other","withheld","skipped")},rows=rows)
    with args.output.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(report["outcomes"])


if __name__=="__main__":
    main()
