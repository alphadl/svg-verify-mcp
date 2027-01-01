"""Use a temporary repaint to measure which reference pixels belong to an object."""
from __future__ import annotations

from collections import Counter
import math

from lxml import etree as ET
import numpy as np

from . import guard
from .model import SVG, URL, SHAPES, name, parse, reference
from .paints import _color
from .reference import rgb
from .render import render
from .targets import _property


def _hex(color):
    return "#%02x%02x%02x" % tuple(color)


def _fit(before, test, goal, old, trial):
    # Each RGB channel measures the same rendered coverage. Agreement is
    # required before a partially transparent region can inform a paint fit.
    change = test.astype(np.int16) - before
    mask = abs(change).max(axis=-1) >= 5
    if mask.sum() < 30:
        return
    residual = goal[mask].astype(np.int16) - before[mask]
    response = change[mask] / (trial-old)
    w = np.median(response,axis=1)
    if (np.ptp(response,axis=1) > .045).mean() > .02 or (w <= 0).any():
        return
    ink = w > max(.09, np.quantile(w,.85)*.45)
    if ink.sum() < 24 or w.sum() < 20:
        return
    # The weighted median minimizes the L1 error of a single paint under
    # alpha compositing. Measure native coverage instead of assuming the bbox
    # is opaque. Do not chase outliers or flatten the object into its backdrop.
    weight = w[ink]
    delta = []
    for channel in range(3):
        samples = residual[ink,channel]/weight
        order = np.argsort(samples)
        delta.append(samples[order[np.searchsorted(weight[order].cumsum(),weight.sum()/2)]])
    d = np.asarray(delta)
    near = abs(residual).max(axis=1) <= 8
    if near.any():
        d = np.clip(d, ((residual[near]-15)/w[near,None]).max(axis=0),
                    ((residual[near]+15)/w[near,None]).min(axis=0))
    d = np.clip(np.rint(d),-28,28).astype(int)
    new = np.clip(old+d,0,255)
    if np.max(abs(new-old)) < 2:
        return
    # Only use this estimate for moderate refinements of existing paint.
    # The original and proposed SVG must still pass both renderers separately.
    prior = abs(residual).sum(axis=1)
    predicted = np.rint(w[:,None]*(new-old))
    post = abs(residual-predicted).sum(axis=1)
    gain = float((prior-post).sum())
    if (gain < max(900, 2.1*len(w)) or (post[ink]<prior[ink]).mean()<.56
            or gain < .035*prior.sum() or (prior == 0).any()):
        return
    rim = np.pad(mask,1)
    ring = (~mask) & (rim[:-2,1:-1]|rim[2:,1:-1]|rim[1:-1,:-2]|rim[1:-1,2:])
    if not ring.any():
        return
    bg = np.median(before[ring],axis=0)
    # If the reference shows only the surrounding substrate, the object
    # might have moved. A shift toward the background would merely fade it.
    reference_bg = np.median(goal[ring],axis=0)
    if np.linalg.norm(np.median(goal[mask][ink],axis=0)-reference_bg) < 12:
        return
    if np.linalg.norm(bg-new) < max(12,.6*np.linalg.norm(bg-old)):
        return
    return _hex(new), gain, int(ink.sum())


def propose(doc, ref, before, targets, fixed, allowed, protected, *, rounds=3):
    """Probe disjoint native paint properties, never shared or CSS-controlled paint."""
    if doc.root.find(".//"+SVG+"style") is not None:
        return []
    nodes = list(doc.root.iter())
    ids = {n:i for i,n in enumerate(nodes)}
    used = Counter(m[1][1:] for n in nodes for v in n.attrib.values() for m in URL.finditer(v))
    named = {reference(n)[1:] for n in nodes if reference(n)} | set(used)
    locked = [e["box"] for e in fixed] + list(protected)
    work = []
    for t in targets:
        b = t["box"]
        size = guard.area(b)
        if (t["kind"] not in SHAPES or size < 120 or size*3 > math.prod(doc.size)
                or not guard.contains(allowed,b) or any(guard.overlaps(b,k) for k in locked)):
            continue
        n = nodes[t["index"]]
        if len(n) or any(a.get("id") in named or name(a) in {"defs","pattern","marker","clipPath","mask","symbol"}
                         or _property(a,"filter")[0] not in (None, "none") for a in (n,*n.iterancestors())):
            continue
        for key in ("fill","stroke"):
            if t.get(key+"_source") == "style" or _property(n,key)[1]=="style":
                continue
            paint = t.get(key) or ""
            c = _color(paint)
            if c and not (key=="fill" and t["kind"]=="line"):
                work.append((size,t,key,t["index"],c))
            elif (match:=URL.fullmatch(paint)) and used[match[1][1:]]==1 and n.get(key)==paint:
                gradient = doc.ids[match[1][1:]]
                if (name(gradient) in ("linearGradient","radialGradient") and not reference(gradient)
                        and all(reference(a)!=match[1] for a in nodes)):
                    for stop in gradient:
                        color = _color(stop.get("stop-color",""))
                        if name(stop)=="stop" and color and not stop.get("style"):
                            work.append((size,t,"stop-color",ids[stop],color))
    work.sort(key=lambda p:-p[0])
    base, goal = np.asarray(before), np.asarray(ref)
    result = []
    for _ in range(rounds):
        picked, positions, later = [], [], []
        for job in work:
            b = job[1]["box"]
            if any(guard.overlaps(b,q) for q in positions):
                later.append(job)
            else:
                picked.append(job)
                positions.append(b)
            if len(picked)>=48:
                break
        if not picked:
            break
        work = later
        probe = parse(doc.data)
        copy = list(probe.root.iter())
        for _, t, key, index, c in picked:
            copy[index].set(key,_hex(np.array(c)^128))
        painted = np.asarray(rgb(render(ET.tostring(probe.root,encoding="UTF-8"),*doc.size,"inkscape")))
        for _, t, key, index, c in picked:
            x,y,u,v = t["box"]
            sample = np.s_[y:v,x:u]
            color = np.array(c)
            fit = _fit(base[sample],painted[sample],goal[sample],color,color^128)
            if not fit:
                continue
            value, gain, count = fit
            result.append(dict(index=index, id=nodes[index].get("id") or (
                t["id"] if key!="stop-color" else f'{t["id"]}/stop-{index}'),
                attr=key, kind=name(nodes[index]), box=t["box"], value=value, score=gain,
                appearance={"owner":t["index"],"pixels":count},
                reason="A temporary paint probe isolated the visible contribution of this object."))
    return result
