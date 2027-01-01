"""Associate an editable mark with an unambiguous visual target on the reference.

Appearance is measured on the rendered ink, silhouette on directed edges.
SVG roles restrict matching between repeated instances. The scores describe a
registered image comparison, not probabilities or a language model's verdict.
The final renderer checks must always run on the proposed native transform.
"""
from __future__ import annotations

from collections import defaultdict
import math
import re

import numpy as np

from .model import SHAPES, SVG, name, parse, reference
from .moves import _locked, _space, _translation
from .targets import _hidden

# Marks tied to data or annotation references must not be reassigned by
# matching their appearance, even if the chart detector cannot read the data.
_RESERVED = re.compile(r"(?:^|[\W_])(?:bar[s]?|legend|swatch|key|axis|axes|tick[s]?|series|"
                       r"dimension[s]?|leader[s]?|connector[s]?|annotation[s]?|background|"
                       r"scale|grid|trend|scatter|data|label[s]?)(?:[\W_]|$)", re.I)
_OFFSET = re.compile(r"translate\(\s*([-+.0-9eE]+)[,\s]+([-+.0-9eE]+)\s*\)")


def _scope(doc, targets):
    """Use original names, reference identity and the containing SVG group."""
    nodes = list(doc.root.iter())
    peers = defaultdict(list)
    groups = {}
    for t in targets:
        node = nodes[t["index"]]
        if t["kind"] not in SHAPES | {"use"}:
            continue
        ref = reference(node) if t["kind"] == "use" else None
        names = [p.get("id") for p in (node, *node.iterancestors()) if p.get("id")]
        role = (ref or next(iter(names), t["kind"])).lstrip("#")
        group = (node.getparent(), t["kind"], ref)
        peers[group].append(t["box"])
        restricted = any(_RESERVED.search(re.sub(r"([a-z])([A-Z])", r"\1-\2", s))
                         for s in [role] + names)
        groups[t["index"]] = (node, role, peers[group], restricted)
    return groups


def _ordered(box, peers, dx, dy):
    """Avoid stepping over an aligned sibling or occupying another instance."""
    x, y, r, b = box
    w, h = r-x, b-y
    for other in peers:
        if other == box:
            continue
        a, c, u, v = other
        if not (.63*w <= u-a <= 1.58*w and .63*h <= v-c <= 1.58*h):
            continue
        tx, ty = (a+u-x-r)/2, (c+v-y-b)/2
        if ((abs(ty) < .4*h and (tx-dx)*tx <= 0 and tx != 0)
                or (abs(tx) < .4*w and (ty-dy)*ty <= 0 and ty != 0)
                or (abs(tx-dx) < .45*w and abs(ty-dy) < .45*h)):
            return False
    return True


def _template(before, box):
    x, y, r, b = box
    patch = before[y:b, x:r].astype(np.int16)
    rim = np.concatenate((patch[0], patch[-1], patch[1:-1,0], patch[1:-1,-1]))
    bg = np.rint(np.median(rim, axis=0)).astype(np.int16)
    fg = np.max(abs(patch-bg),axis=2) >= 10
    # Avoid learning unrelated strokes that pass through this element.
    fg[fg[:,0] & fg[:,-1],:] = False
    fg[:,fg[0] & fg[-1]] = False
    fg[[0,-1],:] = fg[:,[0,-1]] = False
    v, u = np.nonzero(fg)
    if len(v)<4:
        return
    ink = patch[v,u]
    mass = int(abs(ink-bg).sum())
    if mass < 320:
        return
    # Directed pairs from the foreground to its outline carry both edge
    # orientation and contrast. Uniform interior matches alone do not count.
    edges = []
    for sy,sx in ((0,1),(0,-1),(1,0),(-1,0)):
        active = ~fg[v+sy,u+sx]
        edges.append((v[active],u[active],v[active]+sy,u[active]+sx))
    a,c,d,e = np.concatenate(edges,axis=1)
    good = abs(patch[a,c]-patch[d,e]).max(axis=1) >= 14
    if not good.any():
        return
    shape = (a[good]+y,c[good]+x,d[good]+y,e[good]+x,
             patch[a[good],c[good]]-patch[d[good],e[good]])
    return (v+y, u+x, ink, bg, mass, shape,
            float((abs(rim-bg).max(axis=1) <= 10).mean()))


def _evidence(ref, mark, box, scope, dx, dy, margin=None):
    v,u,ink,bg,mass,edge,_ = mark
    a,c,d,e,contrast = edge
    _, role, peers, _ = scope
    target = ref[v+dy,u+dx].astype(np.int16)
    gap = abs(target-ink).sum()
    projected = ref[a+dy,c+dx].astype(np.int16)-ref[d+dy,e+dx]
    # Positive aligned contrast, capped by each original channel's strength.
    aligned = np.clip(projected*np.sign(contrast), 0, abs(contrast))
    return dict(role=role, dx=dx, dy=dy, peers=len(peers)-1,
                ordered=bool(_ordered(box, peers, dx, dy)),
                appearance=round(float(max(0, 1-gap/mass)),5),
                boundary=round(float(aligned.sum()/abs(contrast).sum()),5),
                margin=margin)


def annotate(data, ref, before, targets, proposals):
    """Describe earlier local translations using the same image evidence."""
    if not proposals:
        return []
    doc = parse(data)
    context = _scope(doc,targets)
    by_id = {t["index"]: t for t in targets}
    ref, before = np.asarray(ref), np.asarray(before)
    result = []
    for p in proposals:
        i = p["index"]
        m = _OFFSET.match(p["value"]) if p["attr"]=="transform" else None
        if i in context and m and "match" not in p:
            try:
                shift = _space(doc,context[i][0]) @ list(map(float,m.groups()))
                dx,dy = map(round, shift)
            except (ValueError, FloatingPointError, OverflowError):
                result.append(p)
                continue
            box = by_id[i]["box"]
            x,y,r,b = box
            if (0<=x+dx<r+dx<=ref.shape[1] and 0<=y+dy<b+dy<=ref.shape[0]
                    and (b-y)*(r-x) <= 65536 and min(r-x,b-y)>=3):
                mark = _template(before,box)
                if mark:
                    evidence = _evidence(ref,mark,box,context[i],dx,dy)
                    # A short translation must respect the same identity veto
                    # as wider searches. A tie must not become a fallback.
                    if _search(ref,before,box,context[i],mark) is False:
                        evidence["ambiguous"] = True
                    p = dict(p, match=evidence)
        result.append(p)
    return result


def _search(ref, before, box, scope, mark):
    """Shortlist by appearance then test full silhouettes and an alternate peak."""
    x,y,r,b = box
    v,u,ink,bg,mass,edge,coverage = mark
    if coverage < .69 or len(v)<6 or len(v)>16000:
        return
    here = ref[v,u].astype(np.int16)
    old = abs(ink-here)
    if int(old.sum()) < max(260,.18*mass):
        return
    # An overlapping match can share pristine interior ink. It can only
    # be retained if those pixels are unchanged after the move.
    partial = (old.max(axis=1) <= 8).mean() > .08
    radius = min(80, max(32, int(max(ref.shape[:2])*.25)))
    if partial:
        radius = min(radius, max(12, r-x, b-y))
    left, top = max(0,x-radius), max(0,y-radius)
    endx, endy = min(ref.shape[1],r+radius), min(ref.shape[0],b+radius)
    canvas = before[top:endy,left:endx].astype(np.int16)
    goal = ref[top:endy,left:endx].astype(np.int16)
    v,u = v-top,u-left
    canvas[v,u] = bg
    gain = abs(canvas-goal).sum(axis=2,dtype=np.int32)
    erase = float(old.sum()-gain[v,u].sum())
    if erase < -.4*mass:
        return

    # A sparse vote from multiple ink pixels proposes translations. Avoid
    # constructing a window tensor with a full object per offset.
    nx,ny = endx-r+x-left+1,endy-b+y-top+1
    votes = np.zeros((ny,nx),dtype=np.int32)
    for i in np.linspace(0,len(v)-1,min(len(v),9),dtype=int):
        a,c = int(v[i]-y+top), int(u[i]-x+left)
        sl = np.s_[a:a+ny,c:c+nx]
        votes += gain[sl]-abs(goal[sl]-ink[i]).sum(axis=2,dtype=np.int32)
    # Keep a representative of disconnected alternative peaks. Otherwise a
    # broad near-match can consume all places and hide a competing match.
    peaks = votes.copy()
    positions = []
    for _ in range(7):
        peak = int(peaks.argmax())
        j,i = divmod(peak,nx)
        if peaks[j,i] <= 0:
            break
        positions.extend((a,c) for a in range(max(0,j-1),min(ny,j+2))
                         for c in range(max(0,i-1),min(nx,i+2)))
        peaks[max(0,j-3):j+4,max(0,i-3):i+4] = 0
    if not positions:
        return
    yy,xx = np.asarray(positions).T
    dy,dx = yy+top-y,xx+left-x
    iy,ix = v+dy[:,None],u+dx[:,None]
    added = abs(goal[iy,ix]-ink).sum(axis=2,dtype=np.int32)
    support = (gain[iy,ix]-added).sum(axis=1)
    # Retain the best appearance per peak and assess the directed outline.
    ranked = []
    for j in np.argsort(-support,kind="stable"):
        if support[j] < .18*mass or support[j]+erase < max(120,.09*mass):
            break
        a,c = int(dx[j]),int(dy[j])
        if any(max(abs(a-p[1]),abs(c-p[2]))<3 for p in ranked):
            continue
        if a==0 and c==0:
            continue
        match = _evidence(ref,mark,box,scope,a,c)
        if match["appearance"] < .26 or match["boundary"] < .17:
            continue
        if (abs(canvas[iy[j],ix[j]]-bg).max(axis=1)>16).mean()>.16:
            continue
        weight = .5*support[j]/mass + .3*match["appearance"] + .2*match["boundary"]
        ranked.append((float(weight),a,c,j,match))
    if not ranked:
        return
    ranked.sort(key=lambda p:-p[0])
    score,a,c,j,match = ranked[0]
    margin = score - (ranked[1][0] if len(ranked)>1 else 0)
    if margin < .06 or not match["ordered"]:
        return False  # ambiguous identity, do not fall back to a local fit
    if max(abs(a), abs(c)) > 12 and (score < .46 or match["boundary"] < .28):
        return
    # Require a clean landing even for the estimated displacement. This is
    # only a screen. Exact RGBA and proximity checks still run on both SVGs.
    prior = before[top:endy,left:endx].astype(np.int16)
    canvas[iy[j],ix[j]] = ink
    close = abs(prior-goal).max(axis=2)
    if (((close == 0) & (prior!=canvas).any(axis=2)).any()
            or ((close <= 8) & (abs(canvas-goal).max(axis=2)>16)).any()):
        return
    match["margin"] = round(min(1.,margin),5)
    return a,c,float(support[j]+erase),match


def _fine(ref, before, box, scope, mark):
    """Estimate fractional normal displacement from an existing matched edge.

    A rigid translation should improve opposite sides of a silhouette. A
    one-sided paint change or width change cannot establish that agreement.
    Test subpixel models on native axes, leaving actual antialiasing to the
    two independent renderers.
    """
    x,y,r,b = box
    v,u,ink,bg,mass,edge,coverage = mark
    if coverage < .66 or mass < 1200:
        return
    canvas = before[y:b,x:r].astype(np.int16)
    goal = ref[y:b,x:r].astype(np.int16)
    err = abs(goal-canvas)
    if err.sum() < 180:
        return
    at_origin = _evidence(ref,mark,box,scope,0,0)
    if (at_origin["appearance"] < .18 or at_origin["boundary"] < .12
            or not at_origin["ordered"]):
        return
    # Estimate subpixel shift from contrast changes near the silhouette.
    # Separate estimates by axis and direction to enforce a unique best fit.
    alternatives = []
    for axis in (0,1):
        for sign in (-1,1):
            delta = np.roll(canvas,sign,axis=axis)-canvas
            if axis == 0:
                delta[0 if sign>0 else -1] = 0
            else:
                delta[:,0 if sign>0 else -1] = 0
            active = abs(delta).max(axis=2)>16
            if np.count_nonzero(active)<6:
                continue
            weight = delta[active]
            residual = (goal-canvas)[active]
            old = err[active]
            # A contour moves by transferring contrast across the two sides.
            polar = (abs(canvas[active]-bg).sum(axis=1)
                     > abs(canvas[active]+weight-bg).sum(axis=1))
            if polar.all() or not polar.any():
                continue
            sample = np.linspace(0,len(weight)-1,min(1024,len(weight)),dtype=int)
            movement = (np.arange(1,8)[:,None,None]*weight[sample]+4)//8
            loss = abs(residual[sample]-movement)
            saved = (old[sample]-loss).sum(axis=2)
            quality = saved.sum(axis=1)
            # Fully exact and close pixels matter most. Even if most ink
            # improves, reject shifts that damage a clearly matching edge.
            near = old[sample].max(axis=1)
            risk = (((near==0) & (abs(movement).max(axis=2)>8))
                    | ((near<=8) & (loss.max(axis=2)>16)))
            valid = ((saved[:,polar[sample]].sum(axis=1)>0)
                     & (saved[:,~polar[sample]].sum(axis=1)>0)
                     & (risk.sum(axis=1)<=len(sample)*.09))
            if not valid.any():
                continue
            best = int(np.argmax(np.where(valid,quality,-1)))
            shift = (best+1)*sign/8
            gain = float(quality[best]*len(weight)/len(sample))
            if gain < max(120,2*len(weight),.06*old.sum()):
                continue
            alternatives.append((gain,shift if axis else 0,0 if axis else shift))
    if not alternatives:
        return
    alternatives.sort(reverse=True)
    gain, dx, dy = alternatives[0]
    margin = 1-(alternatives[1][0]/gain if len(alternatives)>1 else 0)
    if margin < .08:
        return
    at_origin.update(dx=dx,dy=dy,margin=round(margin,5),basis="source edge")
    return dx,dy,gain,at_origin


def propose(data, ref, before, targets, *, limit=60, advisory=False):
    """Propose bounded visual registrations. Only renderers can accept them."""
    doc = parse(data)
    if (limit<=0 or ref.size != before.size or ref.size != doc.size or
            ref.mode!="RGB" or before.mode!="RGB" or doc.root.find(".//"+SVG+"style") is not None):
        return []
    context = _scope(doc,targets)
    locked = _locked(doc)
    ref, before = np.asarray(ref), np.asarray(before)
    page = doc.size[0]*doc.size[1]
    labels = [t["box"] for t in targets if t["kind"] in ("text","tspan")]
    result = []
    budget = 260
    for t in targets:
        i,box = t["index"],t["box"]
        if i not in context:
            continue
        node,role,_,reserved = context[i]
        x,y,r,b = box
        if (reserved or len(node) or _hidden(node) or
                any(n.get("id") in locked for n in (node,*node.iterancestors())) or
                min(x,y,doc.size[0]-r,doc.size[1]-b)<1 or min(r-x,b-y)<3 or
                max(r-x,b-y)>480 or (r-x)*(b-y)>min(24000,.20*page)):
            continue
        if t["kind"] == "use":
            source = doc.ids[reference(node)[1:]]
            if any(name(c) not in SHAPES | {"g","symbol","title","desc"} for c in source.iter()):
                continue
        if budget<=0:
            break
        budget -= 1
        mark = _template(before,box)
        if not mark:
            continue
        move = _search(ref,before,box,context[i],mark)
        if move is None:
            move = _fine(ref,before,box,context[i],mark)
        if not move:
            continue
        dx,dy,gain,match = move
        value = _translation(doc,node,dx,dy)
        union = [x+min(math.floor(dx),0),y+min(math.floor(dy),0),
                 r+max(math.ceil(dx),0),b+max(math.ceil(dy),0)]
        if (not value or (union[2]-union[0])*(union[3]-union[1]) > page*.25
                or any(max(a,union[0])<min(c,union[2]) and max(q,union[1])<min(d,union[3])
                       for a,q,c,d in labels)):
            continue
        result.append(dict(index=i,kind=t["kind"],id=t["id"],attr="transform",value=value,
                           box=union,score=gain,match=match,advisory=False,
                           reason=f"Matched {role} by ink and contour at ({dx}, {dy}) px."))
    # Two different objects cannot both own the same visual destination.
    # Ambiguous pairs are withheld together, independent of traversal order.
    conflicts = set()
    boxes = {t["index"]: t["box"] for t in targets}
    locations = []
    for p in result:
        i = p["index"]
        x,y,r,b = boxes[i]
        xx = (x+r)/2 + p["match"]["dx"]
        yy = (y+b)/2 + p["match"]["dy"]
        for j,a,c,w,h in locations:
            if (abs(xx-a)<2 and abs(yy-c)<2 and abs(w-(r-x))<3 and abs(h-(b-y))<3):
                conflicts.update((i,j))
        locations.append((i,xx,yy,r-x,b-y))
    return sorted((p for p in result if p["index"] not in conflicts),
                  key=lambda p:-p["score"])[:limit]
