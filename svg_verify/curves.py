"""Recover missing smooth stroke runs on light backgrounds as cubic SVG paths.

Each candidate is a single-valued curve along at least one page axis.
Every column of its support must contain visible reference ink on empty
paper. We never join runs across gaps or estimate invisible connections.
"""
from __future__ import annotations

import math
import re

import numpy as np

from .geometry import _coordinates
from .model import HEX, NUMBER, SVG, parse


def validate(value):
    """Accept only one open, solid, bounded line or cubic chain with explicit controls."""
    if not isinstance(value, dict) or set(value) != {
            "d", "stroke", "fill", "stroke-linecap", "stroke-width"}:
        return False
    if (not all(isinstance(v, str) for v in value.values())
            or value["fill"] != "none" or value["stroke-linecap"] != "butt"
            or not HEX.fullmatch(value["stroke"]) or len(value["stroke-width"]) > 32
            or not re.fullmatch(NUMBER, value["stroke-width"])
            or not 1e-8 <= float(value["stroke-width"]) < 1e7):
        return False
    path = value["d"]
    if not path.startswith("M") or len(path) > 2048:
        return False
    line = "L" in path
    pieces = path[1:].split("L" if line else "C")
    if line and len(pieces) != 2:
        return False
    if not 2 <= len(pieces) <= 13:
        return False
    for i, piece in enumerate(pieces):
        coords = piece.split()
        if len(coords) != (6 if i and not line else 2):
            return False
        if any(len(v) > 32 or not re.fullmatch(NUMBER, v) or not abs(float(v)) < 1e9
               for v in coords):
            return False
    return True


def _traces(paper, ink, minimum):
    """Link narrow, unambiguous ink cross-sections on consecutive scan lines."""
    active = []
    count = 0
    for offset in range(0, len(ink), 96):
        strip = np.pad(ink[offset:offset+96] >= 23, ((0,0), (1,1)))
        edges = np.flatnonzero(strip[:, 1:] != strip[:, :-1]).reshape(-1, 2)
        edges = edges[edges[:,1] - edges[:,0] <= 10]
        count += len(edges)
        if count > 100000:
            return
        stride = ink.shape[1] + 1
        x, lo = np.divmod(edges[:,0], stride)
        hi = edges[:,1] % stride
        valid = (lo >= 3) & (hi+3 < stride)
        x, lo, hi = (t[valid] for t in (x,lo,hi))
        margin = np.arange(1,4)
        xpage = offset+x[:,None]
        valid = (ink[xpage,lo[:,None]-margin].max(axis=1)<23) & (
            ink[xpage,hi[:,None]+margin-1].max(axis=1)<23)
        valid &= (paper[xpage,lo[:,None]-margin[:1]].min(axis=1)>=240) & (
            paper[xpage,hi[:,None]+margin[:1]-1].min(axis=1)>=240)
        x, lo, hi = (t[valid] for t in (x,lo,hi))
        band = np.minimum(lo[:,None] + np.arange(10),hi[:,None]-1)
        valid = (paper[offset+x[:,None],band].min(axis=1)>=240) & (
            ink[offset+x[:,None],band].max(axis=1)>=40)
        x, lo, hi = (t[valid] for t in (x,lo,hi))
        bounds = np.searchsorted(x, np.arange(len(strip)+1))
        for j in range(len(strip)):
            along = offset+j
            starts = [(along,int(lo[k]),int(hi[k])) for k in range(bounds[j],bounds[j+1])]
            following = []
            # Accepted intervals are separated by at least three blank
            # pixels. Only a unique nearby continuation may extend a run.
            cursor = 0
            for seq in active:
                center = sum(seq[-1][1:])
                while cursor < len(starts) and sum(starts[cursor][1:]) < center-4:
                    following.append([starts[cursor]])
                    cursor += 1
                if (cursor < len(starts) and abs(sum(starts[cursor][1:])-center) <= 4
                        and (cursor+1 == len(starts) or sum(starts[cursor+1][1:])-center > 4)):
                    seq.append(starts[cursor])
                    following.append(seq)
                    cursor += 1
                elif len(seq) >= minimum:
                    yield seq
            active = following + [[v] for v in starts[cursor:]]
    yield from (s for s in active if len(s) >= minimum)


def _spline(profile):
    """Fit a small uniform cubic B-spline and convert each span to Bézier form."""
    length = len(profile)
    # Leave axis-aligned rules to the straight-line model. A true bend
    # should be visible beyond the quantization of a one-pixel line.
    chord = np.linspace(profile[0], profile[-1], length)
    if np.max(abs(profile-chord)) < 1.15:
        if abs(chord[0]-chord[-1]) < 4:
            return
        # Use a genuine straight segment for an oblique rule.
        u = np.linspace(-1.,1.,length)
        line = profile.mean() + (profile @ u)/(u @ u)*u
        if np.max(abs(line-profile)) < .36 and np.std(line-profile) < .14:
            return line, line[[0,-1]]
        return
    for n in (1, 2, 3, 4, 6, 8, 12):
        if n * 9 > length:
            break
        u = np.linspace(0, n, length)
        i = np.minimum(n-1, u.astype(int))
        t = u-i
        basis = np.zeros((length,n+3))
        basis[np.arange(length)[:,None],i[:,None]+np.arange(4)] = np.stack(
            ((1-t)**3, 3*t**3-6*t*t+4, 1+3*t+3*t*t-3*t**3, t**3), axis=1)/6
        c = np.linalg.lstsq(basis,profile,rcond=None)[0]
        estimate = basis @ c
        residual = np.abs(estimate-profile)
        if residual.max() > .45 or (residual**2).mean() > .025:
            continue
        if np.max(abs(np.diff(estimate))) > 2 or np.max(abs(np.diff(estimate,2))) > .22:
            return
        controls = np.stack(((2*c[1:-2]+c[2:-1])/3, (c[1:-2]+2*c[2:-1])/3,
                             (c[1:-2]+4*c[2:-1]+c[3:])/6),axis=1)
        return estimate, np.r_[estimate[0],controls.ravel()]


def _displaced(seq, page, ink):
    """A nearby unmatched parallel stroke suggests a shift, not extra ink."""
    x, low, high = np.asarray(seq).T
    mid = (low+high)//2
    offsets = np.arange(-24,25)
    band = np.clip(mid[:,None]+offsets,0,page.shape[1]-1)
    surplus = page[x[:,None],band].astype(np.int16)+ink[x[:,None],band] < 212
    return (surplus.mean(axis=0).max() > .4
            or surplus[:,8:-8].any(axis=1).mean() > .5)


def _near_text(box, targets):
    # A displaced label must remain native text. Include enough clearance
    # to cover a shifted glyph outside its current ink bounds.
    x,y,right,bottom = box
    for t in targets:
        if t["kind"] not in ("text","tspan","use"):
            continue
        a,b,c,d = t["box"]
        gap = min(96,max(12,d-b))
        if x < c+gap and a-gap < right and y < d+gap and b-gap < bottom:
            return True
    return False


def _fit(seq, goal, ink):
    # Include the antialiased shoulders when computing subpixel centroids.
    x, lo, hi = np.asarray(seq).T
    pos = lo[:,None]-1+np.arange(int((hi-lo).max())+2)
    pos = np.minimum(pos,ink.shape[1]-1)
    strength = np.where(pos <= hi[:,None], ink[x[:,None],pos], 0)
    mass = strength.sum(axis=1)
    profile = (strength*pos).sum(axis=1)/mass+.5
    fit = _spline(profile)
    if fit is None:
        return
    center, controls = fit
    peaks = goal[x, pos[np.arange(len(x)),strength.argmax(axis=1)]]
    color = np.rint(np.median(peaks,axis=0)).astype(np.int16)
    if np.mean(np.max(abs(peaks-color),axis=1)>32) > .17:
        return
    # Normalize by slope so that curved strokes of constant physical
    # width are represented by one native stroke-width attribute.
    slope = np.gradient(center)
    scale = np.hypot(1,slope)
    widths = mass / ((255-int(color.min())) * scale)
    width = float(np.median(widths))
    if not .65 <= width <= 7 or np.quantile(abs(widths-width),.94) > .43*width:
        return
    # Inset the fitted core to keep antialiasing away from matching paper.
    # Remaining fringe differences are preferable to changing matched ink.
    core = max(.35, width - .72)
    return controls, core, color, float(mass.sum()*core/width)


def propose(data, ref, before, targets, *, limit=60):
    """Propose independent native curves. Dual rendering decides acceptance."""
    if limit <= 0 or before.size != ref.size or before.mode != "RGB" or ref.mode != "RGB":
        return []
    doc = parse(data)
    if doc.size != ref.size or doc.root.find(".//"+SVG+"style") is not None:
        return []
    if any(doc.root.get(k) for k in ("transform", "style", "marker", "marker-start",
                                      "marker-mid", "marker-end", "mask", "filter")):
        return []
    coords = _coordinates(doc)
    if not coords or not all(math.isfinite(u) and abs(u) <= 1e8 for u in coords):
        return []
    x0, y0, sx, sy = coords
    if min(sx,sy) <= 0 or max(sx,sy) > 1.01*min(sx,sy):
        return []
    goal = np.asarray(ref)
    paper = np.asarray(before).min(axis=2)
    ink = 255-goal.min(axis=2)
    minimum = max(18, min(34, round(max(ref.size)*.012)))
    result = []
    for vertical in (False,True):
        g, substrate, contrast = ((goal,paper,ink) if vertical else
                                   (goal.swapaxes(0,1),paper.T,ink.T))
        for i, seq in enumerate(_traces(substrate,contrast,minimum)):
            if i >= 300:
                break
            # Butt caps and endpoints do not offer full cross sections.
            seq = seq[2:-2]
            if _displaced(seq,substrate,contrast):
                continue
            model = _fit(seq,g,contrast)
            if model is None:
                continue
            controls, width, color, gain = model
            left, right = seq[0][0],seq[-1][0]+1
            low = min(a for _,a,b in seq)
            high = max(b for _,a,b in seq)
            # Leave margin for caps and antialiasing on each engine.
            left_pad = max(0,left-2)
            right_pad = min(len(contrast),right+2)
            across = np.linspace(left+.5, right-.5, len(controls))
            if vertical:
                x,y = controls, across
                box = [low-2,left_pad,high+2,right_pad]
            else:
                x,y = across, controls
                box = [left_pad,low-2,right_pad,high+2]
            if _near_text(box,targets):
                continue
            pairs = [f"{a:.12g} {b:.12g}" for a,b in zip(x0+x*sx,y0+y*sy)]
            path = "M"+pairs[0]+"".join("C"+" ".join(pairs[k:k+3]) for k in range(1,len(pairs),3))
            if len(pairs) == 2:
                path = "M"+pairs[0]+"L"+pairs[1]
            attrs = {"d":path, "fill":"none", "stroke":"#%02x%02x%02x" % tuple(color),
                     "stroke-width":f"{width*sx:.12g}", "stroke-linecap":"butt"}
            if validate(attrs):
                result.append(dict(attr="insert",kind="path",value=attrs,box=box,score=gain,
                                   reason=("A missing oblique stroke has a consistent width and angle." if len(pairs) == 2 else
                                           "Missing continuous stroke fitted with cubic Bézier segments.")))
    return sorted(result,key=lambda q:-q["score"])[:limit]
