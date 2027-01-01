"""Reference-guided shifts of isolated native labels, preserving glyph content."""
from __future__ import annotations

from functools import reduce

from lxml import etree as ET
import numpy as np
from PIL import ImageChops

from .model import SVG, SVGError, name, parse
from .moves import _locked, _translation
from .reference import rgb
from .render import render
from .targets import _hidden, _paint, _property, _unpainted

_RADIUS = 18


def _fit(ref, before, box):
    """Search nearby positions on a uniform substrate with observed glyph ink.

    Every position competes with the unshifted label. Only visible ink can
    support a match. Require a blank margin, including the destination, to
    avoid mistaking an adjacent label or rule for part of the moving glyphs.
    """
    x, y, right, bottom = box
    left, top = max(0, x-_RADIUS), max(0, y-_RADIUS)
    area = np.s_[top:bottom+_RADIUS, left:right+_RADIUS]
    canvas = before[area].astype(np.int16)
    goal = ref[area].astype(np.int16)
    x, y, right, bottom = x-left, y-top, right-left, bottom-top
    patch = canvas[y:bottom, x:right]
    edge = np.concatenate([patch[0], patch[-1], patch[1:-1, 0], patch[1:-1, -1]])
    bg = edge[0]
    if (bg != edge).any():
        return
    v, u = np.nonzero((patch != bg).any(axis=2))
    if len(v) < 4 or len(v) > 4096:
        return
    v += y
    u += x
    ink = canvas[v, u]
    mass = int(np.abs(ink-bg).sum())
    err = int(np.abs(ink-goal[v, u]).sum())
    if mass < 340 or err < mass*.07:
        return

    erased = canvas.copy()
    erased[v, u] = bg
    dx, dy = (k.ravel() for k in np.meshgrid(
        np.arange(-x, canvas.shape[1]-right+1), np.arange(-y, canvas.shape[0]-bottom+1)))
    occupied = (erased != bg).any(axis=2)
    count = np.pad(occupied.cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32), ((1,0),(1,0)))
    clear = ((count[bottom+dy, right+dx] - count[bottom+dy, x+dx]
              - count[y+dy, right+dx] + count[y+dy, x+dx]) == 0)
    dx, dy = dx[clear], dy[clear]
    blank = np.abs(goal-bg).sum(axis=2, dtype=np.int32)
    removal = err - int(blank[v, u].sum())

    def support(xs, ys, sample):
        a, b = u[sample]+xs[:, None], v[sample]+ys[:, None]
        loss = np.abs(ink[sample]-goal[b, a]).sum(axis=2, dtype=np.int32)
        return (blank[b, a]-loss).sum(axis=1)

    # Shortlist with evenly sampled foreground, then rescore every glyph pixel.
    if len(v) > 60:
        sample = np.linspace(0, len(v)-1, 60, dtype=int)
        best = np.argsort(-support(dx, dy, sample), kind="stable")[:16]
        dx, dy = dx[best], dy[best]
    scores = support(dx, dy, slice(None))
    i = int(np.argmax(scores - (dx*dx + dy*dy)*.001))
    dx, dy = int(dx[i]), int(dy[i])
    gain = float(scores[i] + removal)
    if not (dx or dy) or scores[i] < .24*mass or gain < max(220, err*.12, mass*.06):
        return
    # Do not pick between equally plausible copies of the same label.
    if np.count_nonzero(scores == scores[i]) > 1:
        return
    painted = erased
    painted[v+dy, u+dx] = ink
    delta = (painted != canvas).any(axis=2)
    prior = np.max(np.abs(canvas-goal), axis=2)[delta]
    post = np.max(np.abs(painted-goal), axis=2)[delta]
    risky = bool((prior == 0).any() or ((prior <= 8) & (post > 16)).any())
    return dx, dy, gain, risky


def _eligible(node, ids):
    if (len(node) or not (node.text or "").strip() or _hidden(node)
            or _unpainted(node, "text")
            or _paint(node, "stroke")[0].lower() != "none"):
        return False
    for ancestor in (node, *node.iterancestors()):
        if ancestor.get("id") in ids:
            return False
        if any(_property(ancestor, k)[0] not in (None, "none") for k in ("filter", "mask")):
            return False
    return True


def propose(data, ref, before, targets, *, limit=60, advisory=False):
    """Suggest only bounded, native text translations. Advisory rows are review-only."""
    doc = parse(data)
    if limit <= 0 or ref.size != before.size or ref.size != doc.size:
        return []
    if doc.root.find(".//" + SVG + "style") is not None:
        return []
    labels = [t for t in targets if t["kind"] in ("text", "use", "tspan")]
    if not labels or len(labels) > 2048:
        return []
    ref, before = np.asarray(ref), np.asarray(before)
    ids = _locked(doc)
    nodes = list(doc.root.iter())
    width, height = doc.size
    results = []
    remaining = 256
    for t in labels:
        if t["kind"] != "text":
            continue
        x, y, right, bottom = t["box"]
        node = nodes[t["index"]]
        if (x < 1 or y < 1 or right >= width or bottom >= height
                or min(right-x, bottom-y) < 3 or max(right-x, bottom-y) > 768
                or (right-x)*(bottom-y) > 32768 or not _eligible(node, ids)):
            continue
        if remaining <= 0:
            break
        remaining -= 1
        result = _fit(ref, before, t["box"])
        if not result:
            continue
        dx, dy, gain, risky = result
        if risky and not advisory:
            continue
        value = _translation(doc, node, dx, dy)
        if not value:
            continue
        box = [x+min(0, dx), y+min(0, dy), right+max(0, dx), bottom+max(0, dy)]
        if min(box[:2]) < 1 or box[2] >= width or box[3] >= height:
            continue
        if any(o["index"] != t["index"] and max(a,box[0]) < min(c,box[2])
               and max(b,box[1]) < min(d,box[3]) for o in labels for a,b,c,d in [o["box"]]):
            continue
        results.append(dict(index=t["index"], id=t["id"], kind="text", box=box, attr="transform",
                            value=value, score=gain, advisory=risky,
                            reason=f"Reference ink suggests moving native text by ({dx}, {dy}) px."))
    return sorted(results, key=lambda q: -q["score"])[:limit]


def verify_visible(candidate, edits, staged):
    """Verify strong glyph pixels still contribute after a layout change.

    The selected boxes are disjoint. Suppress the moved labels on one copy
    and isolate those labels without masks or clipping paths on a second.
    """
    moved = [e for e in edits if e.get("kind") == "text"]
    if not moved:
        return
    hidden = parse(candidate)
    nodes = list(hidden.root.iter())
    for e in moved:
        n = nodes[e["index"]]
        n.set("style", n.get("style", "").rstrip("; ") + ";display:none")
    alone = parse(candidate)
    nodes = list(alone.root.iter())
    keep = set()
    for e in moved:
        n = nodes[e["index"]]
        keep.update((n, *n.iterancestors()))
    for n in nodes:
        if n in keep:
            for k in ("mask", "clip-path", "filter"):
                n.attrib.pop(k, None)
            n.set("style", n.get("style", "").rstrip("; ") +
                  ";clip-path:none;mask:none;filter:none;overflow:visible")
        elif n.getparent() in keep and name(n) not in ("defs","style","title","desc","metadata"):
            n.set("style", n.get("style", "").rstrip("; ") + ";display:none")
    off, glyphs = (parse(ET.tostring(d.root, encoding="UTF-8")).data for d in (hidden, alone))
    for engine, frame in staged.items():
        baseline = rgb(render(off, *frame.size, engine))
        signal = reduce(ImageChops.lighter, ImageChops.difference(rgb(frame), baseline).split())
        alpha = render(glyphs, *frame.size, engine).getchannel("A")
        ink = alpha.point([0]*128 + [255]*128)
        weak = signal.point([255]*3 + [0]*253)
        if (ImageChops.multiply(ink, weak).getbbox()
                or any(not ink.crop(e["box"]).getbbox() for e in moved)):
            raise SVGError(f"{engine}: moved text is clipped, obscured or too faint.")
