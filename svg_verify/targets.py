"""Find stable ID targets and suggested boxes in page pixels."""
import math
from .model import SHAPES, name, parse, read_svg, SVGError
from .render import query_boxes, RenderError


def svg_targets(path, limit=100, offset=0):
    if not (1<=limit<=500 and offset>=0):
        raise ValueError("Use a limit of 1..500 and a nonnegative offset.")
    try:
        doc=parse(read_svg(path))
        boxes=query_boxes(doc.data)
    except (SVGError,RenderError) as error:
        return {"status":"needs_review","reasons":[str(error)]}
    targets=[]
    w,h=doc.size
    for key,n in doc.ids.items():
        if key not in boxes or name(n) not in SHAPES | {"text","tspan","use"}:
            continue
        if any(name(a) in ("defs","symbol","mask","clipPath","pattern","marker")
               for a in n.iterancestors()):
            continue
        x,y,dx,dy=boxes[key]
        box=[max(0,math.floor(x)-1),max(0,math.floor(y)-1),
             min(w,math.ceil(x+dx)+1),min(h,math.ceil(y+dy)+1)]
        if box[0]<box[2] and box[1]<box[3]:
            targets.append(dict(id=key,kind=name(n),box=box))
    return dict(status="ready" if targets else "needs_review",size=list(doc.size),
                scope="Inkscape bounds for existing IDs. Review suggested boxes before editing.",
                reasons=[] if targets else ["No eligible IDs. Inspect an exported copy."],
                total=len(targets),targets=targets[offset:offset+limit])
