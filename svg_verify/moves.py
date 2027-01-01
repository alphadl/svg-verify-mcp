"""Propose small, reversible translations from local image evidence.

The fit approximates a foreground element moving over flat background. It does
not certify a repair. The caller must render the resulting SVG and test the
actual change against the reference and every protected pixel.
"""
from __future__ import annotations

import math
import re

import numpy as np

from .model import SHAPES, SVG, URL, name, parse, reference

_RADIUS = 12
_GRID = np.arange(-_RADIUS, _RADIUS + 1, dtype=np.int32)
_DX, _DY = (v.ravel() for v in np.meshgrid(_GRID, _GRID))


def _linear(raw):
    """Linear part of a transform list. Translations do not scale a vector."""
    m = np.eye(2)
    while raw.strip(" \t\n\r,"):
        part = re.match(r"[\s,]*([a-zA-Z]+)\s*\(([^()]*)\)", raw)
        if not part:
            raise ValueError
        kind, values = part.groups()
        raw = raw[part.end():]
        if len(values) > 256:
            raise ValueError
        args = [float(x) for x in re.split(r"[\s,]+", values.strip())]
        if not all(map(math.isfinite, args)):
            raise ValueError
        if kind == "translate" and len(args) in (1, 2):
            continue
        if kind == "scale" and len(args) in (1, 2):
            a = ((args[0], 0), (0, args[-1]))
        elif kind == "rotate" and len(args) in (1, 3):
            angle = math.radians(args[0])
            c, s = math.cos(angle), math.sin(angle)
            a = ((c, -s), (s, c))
        elif kind == "matrix" and len(args) == 6:
            a = ((args[0], args[2]), (args[1], args[3]))
        else:
            raise ValueError
        m = m @ a
    return m


def _space(doc, node):
    """Map displacements in parent user units to displacements on the page."""
    matrix = np.eye(2)
    for parent in reversed(list(node.iterancestors())):
        raw = parent.get("transform", "")
        if len(raw) > 1024 or "transform" in parent.get("style", "").lower():
            raise ValueError
        if raw:
            matrix = matrix @ _linear(raw)
        if parent.tag == SVG + "svg":
            if parent is doc.root:
                (w, h), vb, mode = doc.viewport
            else:
                w, h = (float(parent.get(k, "").removesuffix("px")) for k in ("width", "height"))
                mode = parent.get("preserveAspectRatio", "xMidYMid meet")
                vb = parent.get("viewBox")
                if vb:
                    vb = list(map(float, re.split(r"[\s,]+", vb.strip())))
                    if len(vb) != 4 or min(vb[2:]) <= 0:
                        raise ValueError
            if vb:
                sx, sy = w / vb[2], h / vb[3]
                if mode.strip() != "none":
                    sx = sy = (max if "slice" in mode else min)(sx, sy)
                matrix = matrix @ np.diag([sx, sy])
    return np.diag(np.array(doc.size) / doc.viewport[0]) @ matrix


def _translation(doc, node, dx, dy):
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        try:
            a, b = np.linalg.solve(_space(doc, node), [dx, dy])
        except (ValueError, FloatingPointError, np.linalg.LinAlgError):
            return None
    if not all(math.isfinite(x) and abs(x) < 1e6 for x in (a, b)):
        return None
    old = node.get("transform", "")
    if "transform" in node.get("style", "").lower() or len(old) > 1024:
        return None
    a, b = (0.0 if abs(u) < 1e-10 else u for u in (a, b))
    return f"translate({a:.10g} {b:.10g})" + (" " + old if old else "")


def _fit(ref, image, box):
    """Compare candidate placements of foreground against reference pixels.

    Use a padded patch, suppress crossing strokes, then estimate the change
    in L1 distance if the foreground were removed and put back elsewhere.
    """
    x, y, right, bottom = box
    w, h = right-x, bottom-y
    px, py = max(0, x-_RADIUS), max(0, y-_RADIUS)
    endx, endy = right+_RADIUS, bottom+_RADIUS
    canvas = image[py:endy, px:endx].astype(np.int16)
    goal = ref[py:endy, px:endx].astype(np.int16)
    x, y = x-px, y-py
    target = canvas[y:y+h, x:x+w]
    rim = np.concatenate((target[0], target[-1], target[1:-1, 0], target[1:-1, -1]))
    bg = np.median(rim, axis=0).astype(np.int16)
    if (np.max(abs(rim-bg), axis=1) <= 8).mean() < 0.68:
        return
    fg = np.max(abs(target-bg), axis=2) >= 16
    # The discovery bounds include one pixel of padding. If a line crosses
    # both sides of the box, it may be an unrelated grid or axis.
    across = fg[:, 0] & fg[:, -1]
    down = fg[0] & fg[-1]
    fg[across, :] = False
    fg[:, down] = False
    rows, cols = np.nonzero(fg[1:-1, 1:-1])
    if len(rows) < 3:
        return
    rows += y+1
    cols += x+1
    fg_color = canvas[rows, cols]
    original = goal[rows, cols]
    err = np.abs(original-fg_color).sum()
    mass = np.abs(fg_color-bg).sum()
    if err < max(160, mass * .025):
        return
    # Moving to empty space to hide a defect is never evidence of a fit.
    # Demand support for the foreground in the new position independently.
    match = np.abs(canvas-goal).max(axis=2)
    ink = target.copy()
    canvas[rows, cols] = bg
    base = np.abs(canvas-goal).sum(axis=2, dtype=np.int32)
    removal = err - base[rows, cols].sum()
    valid = ((x+_DX >= 0) & (x+w+_DX <= canvas.shape[1]) &
             (y+_DY >= 0) & (y+h+_DY <= canvas.shape[0]))
    dx, dy = _DX[valid], _DY[valid]

    def savings(indices, subset):
        yc = rows[subset] + dy[indices, None]
        xc = cols[subset] + dx[indices, None]
        added = np.abs(goal[yc, xc]-fg_color[subset]).sum(axis=2)
        return (base[yc, xc] - added).sum(axis=1)

    possible = np.arange(len(dx))
    if len(rows) > 96:
        sample = np.linspace(0, len(rows)-1, 96, dtype=int)
        possible = np.argsort(savings(possible, sample), kind="stable")[-12:]
    # A shift can score well by fixing the center and still put the tip of a
    # stroke on a pristine background. Penalize placements that would repaint
    # already matching pixels. Include stroke endpoints even at line crossings.
    v, u = np.nonzero(np.max(np.abs(ink[1:-1,1:-1]-bg),axis=2) >= 16)
    if len(v) > 96:
        subset = np.linspace(0, len(v)-1, 96, dtype=int)
        v, u = v[subset], u[subset]
    v, u = v+y+1, u+x+1
    support = savings(possible, slice(None))
    dest_y = v + dy[possible, None]
    dest_x = u + dx[possible, None]
    prior = match[dest_y, dest_x]
    predicted = np.abs(goal[dest_y, dest_x]-ink[v-y, u-x]).max(axis=2)
    at_risk = ((prior <= 8) & (predicted > 16)) | ((prior == 0) & (predicted > 0))
    risk = (at_risk * predicted).sum(axis=1) * 8.
    distances = dx[possible]**2 + dy[possible]**2
    # Favor the smallest shift in a tie. This reduces ambiguity on long,
    # nearly uniform strokes.
    best = int(np.argmax(support - risk - distances * .001))
    idx = possible[best]
    if distances[best] == 0 or support[best] < .13*mass:
        return
    # Do not hide a shape by stacking it on another piece of artwork.
    landing = canvas[dest_y[best], dest_x[best]]
    if (np.max(np.abs(landing-bg), axis=1) >= 16).mean() >= .5:
        return
    gain = float(removal + support[best])
    if gain < max(110, err*.15, mass*.014):
        return
    return int(dx[idx]), int(dy[idx]), gain


def _locked(doc):
    """Do not change nodes that also supply geometry through another link."""
    ids = set()
    for el in doc.root.iter():
        if reference(el):
            ids.add(reference(el)[1:])
        for value in el.attrib.values():
            ids.update(m[1][1:] for m in URL.finditer(value))
    return ids


def propose(data, ref, before, targets, *, limit=50):
    """Rank bounded shape translations. Input images are white-matted RGB."""
    doc = parse(data)
    if limit <= 0 or ref.size != before.size or ref.size != doc.size:
        return []
    if doc.root.find(".//" + SVG + "style") is not None:
        return []
    refs = _locked(doc)
    nodes = list(doc.root.iter())
    page = doc.size[0] * doc.size[1]
    work = []
    labels = [r["box"] for r in targets if r["kind"] in ("text", "tspan")]
    for t in targets:
        if t["kind"] not in SHAPES | {"use"}:
            continue
        x, y, right, bottom = t["box"]
        w, h = right-x, bottom-y
        if (x <= 0 or y <= 0 or right >= doc.size[0] or bottom >= doc.size[1]
                or min(w,h) < 3 or max(w,h) > 320 or w*h > min(16000, page*.24)):
            continue
        node = nodes[t["index"]]
        if any(el.get("id") in refs for el in (node, *node.iterancestors())):
            continue
        if name(node) == "use":
            source = doc.ids[reference(node)[1:]]
            if any(name(c) not in SHAPES | {"g", "symbol", "title", "desc"}
                   for c in source.iter()):
                continue
        work.append(t)
    results = []
    ref, before = np.asarray(ref), np.asarray(before)
    for t in work[:600]:
        move = _fit(ref, before, t["box"])
        if not move:
            continue
        dx, dy, score = move
        value = _translation(doc, nodes[t["index"]], dx, dy)
        if not value:
            continue
        x, y, right, bottom = t["box"]
        box = [min(x, x+dx), min(y, y+dy), max(right, right+dx), max(bottom, bottom+dy)]
        if (box[2]-box[0])*(box[3]-box[1]) > page*.25:
            continue
        # A closer rendered match may hide a native label. Reserve its whole
        # box even if the detected lettering currently appears to be missing.
        if any(max(a, box[0]) < min(c, box[2]) and max(b, box[1]) < min(d, box[3])
               for a, b, c, d in labels):
            continue
        results.append(dict(index=t["index"], id=t["id"], box=box, attr="transform",
                            value=value, score=score,
                            reason=f"Nearby reference shape matches a shift of ({dx}, {dy}) px."))
    return sorted(results, key=lambda row: -row["score"])[:limit]
