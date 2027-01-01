"""Find missing, axis-aligned rules in a registered reference.

Fit a thin stroke to a flat, high-contrast run with blank space on both
sides. Avoid duplicate lines alongside an existing stroke. These are only
proposals. Rendering and locality checks decide whether a path can be added.
"""
from __future__ import annotations

import math

import numpy as np

from .model import SVG, parse


def _coordinates(doc):
    """User-space origin and units per rendered pixel at the SVG root."""
    (width, height), vb, aspect = doc.viewport
    w, h = doc.size
    if vb is None:
        return 0., 0., width/w, height/h
    x, y, vw, vh = vb
    parts = aspect.split()
    if not parts or parts[0] == "defer":
        return None
    if parts[0] == "none":
        return x, y, vw/w, vh/h
    align = parts[0]
    ax = {"xMin": 0, "xMid": .5, "xMax": 1}.get(align[:4])
    ay = {"YMin": 0, "YMid": .5, "YMax": 1}.get(align[4:])
    if ax is None or ay is None or len(parts) > 2 or parts[1:] not in ([], ["meet"], ["slice"]):
        return None
    scale = (max if parts[1:] == ["slice"] else min)(width/vw, height/vh)
    if not math.isfinite(scale) or scale <= 0:
        return None
    return x - ax*(width/scale-vw), y - ay*(height/scale-vh), width/(scale*w), height/(scale*h)


def _runs(mask, minimum):
    """Emit long runs of true pixels with bounded temporary storage."""
    width = mask.shape[1]
    for off in range(0, mask.shape[0], 64):
        strip = np.pad(mask[off:off+64], ((0, 0), (1, 1)))
        edges = np.flatnonzero(strip[:, 1:] != strip[:, :-1]).reshape(-1, 2)
        for start, end in edges[edges[:, 1]-edges[:, 0] >= minimum]:
            y, x = divmod(int(start), width+1)
            yield off+y, x, x+int(end-start)


def _fit(before, goal, y, a, b):
    """Fit a flat stroke and infer fractional coverage at its two edges."""
    lo, hi = max(0, y-6), min(len(goal), y+7)
    current = before[lo:hi, a:b]
    reference = goal[lo:hi, a:b]
    center = y-lo
    profile = np.median(reference, axis=1)
    strength = 255 - profile.min(axis=1)
    start = end = center
    while start > 0 and strength[start-1] >= 22:
        start -= 1
    while end+1 < len(profile) and strength[end+1] >= 22:
        end += 1
    depth = end-start+1
    if not start or end == len(profile)-1 or depth > 6 or b-a < 7*depth:
        return
    # Clean shoulders in the reference distinguish lines from the edge
    # of a solid object. A parallel source stroke suggests displacement.
    if any((reference[i].min(axis=1) < 232).mean() > .3 for i in (start-1, end+1)):
        return
    if np.max((current.min(axis=2) < 238).mean(axis=1)) > .35:
        return
    peak = start + int(np.argmax(strength[start:end+1]))
    if peak != center or strength[peak] < 42:
        return
    color = np.rint(profile[peak]).astype(np.int16)
    if (np.abs(reference[peak]-color).max(axis=1) > 20).mean() > .12:
        return
    # The edge pixels must be consistent with the same ink on white.
    coverage = strength[start:end+1] / strength[peak]
    if len(coverage) > 2 and min(coverage[1:-1]) < .86:
        return
    ink = np.rint(255 - coverage[:, None] * (255-color))
    if np.max(abs(ink-profile[start:end+1])) > 18:
        return
    # An orthogonal tick can intersect a faint antialiased margin of
    # a rule. Leave that margin out rather than drawing across the tick.
    if start < peak and coverage[0] < .5 and current[start].min() < 235:
        start += 1
        coverage, ink = coverage[1:], ink[1:]
    if end > peak and coverage[-1] < .5 and current[end].min() < 235:
        end -= 1
        coverage, ink = coverage[:-1], ink[:-1]
    old = current[start:end+1].astype(np.int16)
    target = reference[start:end+1].astype(np.int16)
    error = np.abs(old-target)
    fit = np.abs(ink[:, None, :]-target)
    # Never divide a line into arbitrary fragments in order to hide a
    # disagreement. Withhold candidates crossing existing marks.
    clear = (old.min(axis=(0, 2)) >= 235) & (error.max(axis=2).min(axis=0) > 8)
    ok = np.flatnonzero(clear)
    if not len(ok):
        return
    first, stop = int(ok[0]), int(ok[-1])+1
    if len(ok) != stop-first or len(ok) < max(16, b-a-4):
        return
    a, b = a+first, a+stop
    error, fit = error[:, first:stop], fit[:, first:stop]
    if np.count_nonzero(fit.sum(axis=2) > error.sum(axis=2)) > .04*error.shape[1]:
        return
    saving = float(error.sum() - fit.sum())
    if saving < max(900, .72*error.sum()):
        return
    start_px = lo+start
    end_px = lo+end+1
    lower = start_px+1-coverage[0]
    upper = end_px-1+coverage[-1]
    return a, b, start_px, end_px, (lower+upper)/2, upper-lower, color, saving


def propose(data, ref, before, targets, *, limit=60):
    """Recover simple missing lines as editable, independent native paths."""
    if limit <= 0 or ref.size != before.size or ref.mode != "RGB" or before.mode != "RGB":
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
    if abs(x0)+sx*ref.width >= 1e9 or abs(y0)+sy*ref.height >= 1e9:
        return []
    page, goal = np.asarray(before), np.asarray(ref)
    # Restrict recovery to missing dark or colored marks on light paper.
    seeds = (page.min(axis=2) >= 245) & (goal.min(axis=2) <= 218)
    minimum = max(18, min(60, round(max(ref.size)*.024)))
    result = []
    for vertical in (False, True):
        candidates = _runs(seeds.T if vertical else seeds, minimum)
        src, dst = (a.swapaxes(0, 1) if vertical else a for a in (page, goal))
        # Limit effort on dense scans, stripes and other repeated patterns.
        for i, (y, a, b) in enumerate(candidates):
            if i >= 1200:
                break
            model = _fit(src, dst, y, a, b)
            if not model:
                continue
            a, b, low, high, mid, thickness, color, gain = model
            if vertical:
                box = [low, a, high, b]
                path = f"M{x0+mid*sx:.12g} {y0+a*sy:.12g}V{y0+b*sy:.12g}"
                width = thickness*sx
            else:
                box = [a, low, b, high]
                path = f"M{x0+a*sx:.12g} {y0+mid*sy:.12g}H{x0+b*sx:.12g}"
                width = thickness*sy
            if not 1e-8 <= width < 1e7:
                continue
            attrs = {"d": path, "stroke": "#%02x%02x%02x" % tuple(color),
                     "fill": "none", "stroke-width": f"{width:.12g}", "stroke-linecap": "butt"}
            result.append(dict(attr="insert", kind="path", value=attrs, box=box,
                               score=gain, reason="A straight reference stroke is missing on a blank region."))
    return sorted(result, key=lambda r: -r["score"])[:limit]
