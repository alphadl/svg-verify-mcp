"""Run the fixed corpus from the repository root with python -m benchmarks.run."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
from lxml import etree as ET
from .fetch import manifest
from svg_verify.core import run, check
from svg_verify.model import parse, name, SVG, SHAPES, sha
from svg_verify.render import query_boxes, version, RenderError

HERE = Path(__file__).resolve().parent


def target(data, prefer_text):
    doc = parse(data)
    w,h = doc.size
    available = []
    for i,e in enumerate(doc.root.iter()):
        if name(e) not in SHAPES | {"text"} or len(e):
            continue
        if any(name(a) in ("defs","clipPath","marker","symbol","mask","pattern")
               for a in e.iterancestors()):
            continue
        if not e.get("id"):
            ident = f"probe-{i}"
            if ident in doc.ids:
                continue
            e.set("id",ident)
        available.append(e)
    src=ET.tostring(doc.root)
    boxes=query_boxes(src)
    candidates=[]
    for e in available:
        key=e.get("id")
        if key not in boxes:
            continue
        x,y,dx,dy=boxes[key]
        if not all(map(math.isfinite, (x,y,dx,dy))):
            continue
        margin=1 if min(w,h)<64 else 3
        box=[max(0,math.floor(x)-margin),max(0,math.floor(y)-margin),
             min(w,math.ceil(x+dx)+margin),min(h,math.ceil(y+dy)+margin)]
        if box[0]>=box[2] or box[1]>=box[3] or dx<=0 or dy<=0:
            continue
        area=(box[2]-box[0])*(box[3]-box[1])
        if area>w*h*.80:
            continue
        text=name(e)=="text"
        if text and not (e.text or "").strip():
            continue
        op="text" if text else "fill"
        for parent in [e,*e.iterancestors()]:
            if parent.get("fill") is not None:
                if not text and parent.get("fill")=="none":
                    op="stroke"
                break
        if name(e)=="line":
            op="stroke"
        value="7" if text else "#0969da"
        candidates.append(((text==prefer_text,-abs(area/(w*h)-.05)),dict(
            target=key,op=op,value=value,box=box)))
    if not candidates:
        return None
    return src,max(candidates,key=lambda c:c[0])[1]


def compact(r):
    return dict(status=r["status"],reasons=r["reasons"],engines={
        k:{field:v for field,v in row.items() if field in ("changed","inside","outside","export_drift","paint_pixels")}
        for k,row in r["engines"].items()})


def process(args):
    i,info,corpus = args
    data=(corpus/(info["id"]+".svg")).read_bytes()
    if sha(data)!=info["sha256"]:
        raise ValueError("Source digest mismatch: "+info["id"])
    row={"id":info["id"],"source":info["source"],"category":info["category"]}
    r=check(data)
    row["check"]=r["status"]
    row["export"]=compact(run(data,operation="export",cross=True))
    if r["status"]!="ready":
        row["blocked"]=r["reasons"]
        return row
    try:
        case=target(data,i%2==0)
    except RenderError as error:
        row["blocked"]=[str(error)]
        return row
    if case is None:
        row["blocked"]=["No bounded leaf with space for a control."]
        return row
    source,options=case
    row["request"]=options
    row["probe"]=compact(run(source,operation="probe",cross=True,**options))
    # Independent sensitivity control. Add one high-contrast mark in a protected corner.
    # Only an actual positive outside count in BOTH engines counts as detection.
    doc=parse(source)
    w,h=doc.size
    x0,y0,x1,y1=options["box"]
    margin,side=max((x0,"left"),(w-x1,"right"),(y0,"top"),(h-y1,"bottom"))
    vw=doc.viewport[1] or (0,0,w,h)
    scale=min(w/vw[2],h/vw[3])
    edge=max(1,min(6,margin))
    x=w-edge if side=="right" else 0
    y=h-edge if side=="bottom" else 0
    ux=vw[0]+(x-(w-scale*vw[2])/2)/scale
    uy=vw[1]+(y-(h-scale*vw[3])/2)/scale
    # Positive and negative share the exact same inside mark. A detector cannot
    # pass this pair just by treating missing target changes as a failure.
    inside=min(4,x1-x0,y1-y0)
    mx=vw[0]+((x0+x1-inside)/2-(w-scale*vw[2])/2)/scale
    my=vw[1]+((y0+y1-inside)/2-(h-scale*vw[3])/2)/scale
    ET.SubElement(doc.root,SVG+"rect",x=str(mx),y=str(my),width=str(inside/scale),
                  height=str(inside/scale),stroke="none",fill="#19bf82")
    positive=run(source,operation="verify",candidate=ET.tostring(doc.root),
                 box=options["box"],cross=True)
    row["positive"]=compact(positive)
    ET.SubElement(doc.root,SVG+"rect",x=str(ux),y=str(uy),width=str(edge/scale),
                  height=str(edge/scale),stroke="none",fill="#ff00e7")
    control=run(source,operation="verify",candidate=ET.tostring(doc.root),
                box=options["box"],cross=True)
    row["control"]=compact(control)
    row["detected"]=len(control["engines"])==2 and all(
        stats["outside"]>0 and stats["inside"]>0 for stats in control["engines"].values())
    return row


def main():
    args=argparse.ArgumentParser()
    args.add_argument("corpus",type=Path)
    args.add_argument("--jobs",type=int,default=2)
    args.add_argument("--output",type=Path,default=HERE/"results.json")
    opts=args.parse_args()
    entries=manifest()
    with ProcessPoolExecutor(opts.jobs) as pool:
        rows=[]
        for r in pool.map(process,[(i,e,opts.corpus) for i,e in enumerate(entries)]):
            rows.append(r)
            print(len(rows),r['id'],r['export']['status'],r.get("probe",{}).get("status"),
                  r.get("detected"),flush=True)
    summary=dict(total=len(rows),check_ready=sum(r["check"]=="ready" for r in rows),
                 export_ready=sum(r["export"]["status"]=="ready" for r in rows),
                 probes_run=sum("probe" in r for r in rows),
                 probe_ready=sum(r.get("probe",{}).get("status")=="ready" for r in rows),
                 positive_ready=sum(r.get("positive",{}).get("status")=="ready" for r in rows),
                 controls_detected=sum(r.get("detected",False) for r in rows),
                 controls_run=sum("control" in r for r in rows),
                 sources=[{"name":k,"count":v} for k,v in Counter(r["source"] for r in rows).items()])
    results={"summary":summary,"versions":{e:version(e) for e in ("inkscape","librsvg")},"rows":rows}
    opts.output.write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(summary)


if __name__=="__main__":
    main()
