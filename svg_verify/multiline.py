"""Reference-guided line spacing for native SVG text and independent tspan rows.

Horizontal alignment and reading order are fitted over a block. Each proposed
line has its own evidence and must remain safe even if its peers are withheld.
"""
from __future__ import annotations

from collections import defaultdict
from functools import reduce
import re
from typing import NamedTuple

from lxml import etree as ET
import numpy as np
from PIL import ImageChops

from .layout import _eligible
from .model import NUMBER, SVG, SVGError, parse
from .moves import _locked, _space, _translation
from .reference import rgb
from .render import render

_RADIUS = 32
_ROWS = 24


def _number(raw):
    return (isinstance(raw, str) and len(raw) < 40 and re.fullmatch(NUMBER, raw) is not None
            and abs(float(raw)) < 1e7)


def _rows(parent):
    """Only plain lines with independent horizontal origins and no mixed ink."""
    if (parent is None or parent.tag != SVG+"text" or not 2 <= len(parent) <= _ROWS
            or (parent.text or "").strip() or parent.get("rotate") or parent.get("dx")
            or parent.get("dy") or parent.get("textLength")):
        return False
    for i, n in enumerate(parent):
        if (n.tag != SVG+"tspan" or len(n) or (n.tail or "").strip() or not (n.text or "").strip()
                or not _number(n.get("x")) or n.get("dx") or n.get("transform")
                or n.get("rotate") or n.get("baseline-shift") or n.get("textLength")
                or ("dy" in n.attrib and "y" in n.attrib)
                or (i and "dy" not in n.attrib and "y" not in n.attrib)
                or any(k in n.attrib and not _number(n.get(k)) for k in ("y", "dy"))):
            return False
    return True


def valid(node, attr, value):
    """Moving this line cannot move the cursor of the following line."""
    if (attr not in ("x", "y", "dy") or node.tag != SVG+"tspan" or not _rows(node.getparent())
            or not _number(node.get(attr)) or not _number(value)):
        return False
    nxt = node.getnext()
    if attr != "x" and nxt is not None and "y" not in nxt.attrib:
        return False
    return 0 < abs(float(value) - float(node.get(attr))) < 1e6


def unlocked(doc, edits):
    """Remove a moved tspan's aggregate parent box, never its siblings' boxes."""
    nodes = list(doc.root.iter())
    indices = {n: i for i, n in enumerate(nodes)}
    moved = {e["index"] for e in edits if e["kind"] == "text"}
    for e in edits:
        if e["kind"] == "tspan":
            node = nodes[e["index"]]
            if not valid(node, e["attr"], e["value"]):
                raise SVGError("Cannot isolate an independent tspan row.")
            moved.update((e["index"], indices[node.getparent()]))
    return moved


def _neighbors(a, b):
    x, y, r, s = a["box"]
    u, v, w, z = b["box"]
    h = max(s-y, z-v)
    return (min(s-y, z-v)*2 >= h and -1 <= v-s <= 1.7*h and
            min(abs(x-u), abs(r-w), abs((x+r-u-w)/2)) <= max(4, h*.7)
            and a.get("fill") == b.get("fill"))


def _blocks(doc, targets, nodes):
    ids = _locked(doc)
    indices = {n: i for i, n in enumerate(nodes)}
    measured = {t["index"]:t for t in targets if t["kind"] in ("text", "tspan")}
    groups = defaultdict(list)
    for i, t in measured.items():
        if t["kind"] != "text":
            continue
        parent = nodes[i]
        if len(parent):
            # Every visible sibling must have measured protection before the
            # aggregate parent box can be unlocked. Reject inline scripts.
            if (_rows(parent) and all(indices[n] in measured and _eligible(n, ids) for n in parent)):
                rows = [measured[indices[n]] for n in parent]
                if all(a["box"][3] <= b["box"][1]+1 for a,b in zip(rows,rows[1:])):
                    yield i, rows
        elif _eligible(parent, ids):
            groups[parent.getparent()].append(t)
    # Pair consecutive, similarly sized lines sharing a left, center or right
    # edge. Numeric-only stacks are typically ticks, not paragraphs.
    for siblings in groups.values():
        run = []
        for t in siblings+[None]:
            if run and (t is None or not _neighbors(run[-1], t)):
                if 2 <= len(run) <= _ROWS and any(
                        any(c.isalpha() for c in nodes[row["index"]].text) for row in run):
                    yield run[0]["index"], run
                run = []
            run.append(t)


class _Option(NamedTuple):
    dx: int
    dy: int
    gain: float
    merit: float
    risky: bool


def _alignments(before, ref, box, spans, advisory):
    """Shortlist from glyph samples, then rescore every displaced ink pixel."""
    x,y,r,b = box
    h,w = before.shape[:2]
    if min(x,y,w-r,h-b)<1 or min(r-x,b-y)<3 or r-x>1024 or b-y>128 or (r-x)*(b-y)>32768:
        return []
    x0, y0 = max(0,x-_RADIUS), max(0,y-_RADIUS)
    section = np.s_[y0:b+_RADIUS, x0:r+_RADIUS]
    canvas = before[section].astype(np.int16)
    goal = ref[section].astype(np.int16)
    x,y,r,b = x-x0,y-y0,r-x0,b-y0
    patch = canvas[y:b,x:r]
    bg = patch[0,0]
    if any((edge != bg).any() for edge in (patch[0], patch[-1], patch[:,0], patch[:,-1])):
        return []
    v,u = np.nonzero((patch != bg).any(axis=2))
    if not 4 <= len(v) <= 4096:
        return []
    u += x
    v += y
    ink = canvas[v,u]
    mass = float(np.abs(ink-bg).sum())
    err = float(np.abs(ink-goal[v,u]).sum())
    if mass < 340 or err < .07*mass:
        return []
    clean = canvas.copy()
    clean[v,u] = bg
    occupied = (clean != bg).any(axis=2)
    prefix = np.pad(occupied.cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32), ((1,0),(1,0)))
    dx,dy = (q.ravel() for q in np.meshgrid(np.arange(-x,canvas.shape[1]-r+1),
                                           np.arange(-y,canvas.shape[0]-b+1)))
    keep = (prefix[b+dy,r+dx] - prefix[y+dy,r+dx] - prefix[b+dy,x+dx] + prefix[y+dy,x+dx]) == 0
    if spans:
        keep &= (dx == 0) | (dy == 0)
    dx,dy = dx[keep],dy[keep]
    blank = np.abs(goal-bg).sum(axis=2, dtype=np.int32)
    removal = err - float(blank[v,u].sum())

    def support(sample):
        a,b = u[sample]+dx[:,None],v[sample]+dy[:,None]
        loss = np.abs(ink[sample]-goal[b,a]).sum(axis=2, dtype=np.int32)
        return (blank[b,a]-loss).sum(axis=1)

    if len(dx)>24:
        probe = np.linspace(0,len(v)-1,min(len(v),48),dtype=int)
        best = np.argsort(-support(probe), kind="stable")[:24]
        dx,dy = dx[best],dy[best]
    scores = support(slice(None))
    offers = []
    for i in np.argsort(-scores,kind="stable")[:8]:
        a,b = int(dx[i]),int(dy[i])
        gain = float(scores[i]+removal)
        if ((a==0 and b==0) or scores[i] < mass*.24 or gain < max(220,err*.12,mass*.06)
                or scores[i] < .75*max(scores)):
            continue
        painted = clean.copy()
        painted[v+b,u+a] = ink
        changed = (painted != canvas).any(axis=2)
        prior = np.abs(canvas[changed]-goal[changed]).max(axis=1)
        post = np.abs(painted[changed]-goal[changed]).max(axis=1)
        risk = bool((prior==0).any() or ((prior<=8) & (post>16)).any())
        if risk and not advisory:
            continue
        offers.append(_Option(a,b,gain,gain/mass,risk))
    return offers


def _patch(doc, n, move):
    if n.tag == SVG+"text":
        return "transform", _translation(doc,n,move.dx,move.dy)
    try:
        m = _space(doc,n)
        if not np.isfinite(m).all() or m[0,1] or m[1,0] or min(m[0,0],m[1,1]) <= 1e-6:
            return None,None
    except (ValueError, FloatingPointError, np.linalg.LinAlgError):
        return None,None
    if move.dx:
        attr, step = "x", move.dx/m[0,0]
    else:
        attr, step = ("dy" if "dy" in n.attrib else "y"), move.dy/m[1,1]
    if not _number(n.get(attr)):
        return None,None
    value = f"{float(n.get(attr))+step:.12g}"
    return (attr, value) if valid(n,attr,value) else (None,None)


def _sequence(rows, options):
    """Fit one ordered column, penalizing changes in horizontal alignment.

    Reject moves that would cross even an unchanged neighboring line. This
    also makes a subset safe if protection or a renderer removes a proposal.
    """
    states = [(0., [])]
    for i,(row, choices) in enumerate(zip(rows,options)):
        y, bottom = row["box"][1::2]
        h = bottom-y
        next_states = []
        for move in choices:
            possible = []
            for score, path in states:
                penalty = 0.
                if path:
                    prev = path[-1]
                    gap = y-rows[i-1]["box"][3]
                    if gap + min(0,move.dy) - max(0,prev.dy) < min(0,gap):
                        continue
                    penalty = .10*abs(move.dx-prev.dx)/h + .03*abs(move.dy-prev.dy)/h
                possible.append((score+move.merit-penalty,path+[move]))
            if possible:
                next_states.append(max(possible,key=lambda pair:pair[0]))
        states = next_states
    if not states:
        return []
    ranked = sorted(states,key=lambda pair:-pair[0])
    if len(ranked)>1 and abs(ranked[0][0]-ranked[1][0])<1e-8:
        return []
    return ranked[0][1]


def propose(data, ref, before, targets, *, limit=60, advisory=False):
    """Fit line positions without replacing, splitting or joining any words."""
    doc = parse(data)
    if (limit<=0 or ref.size != before.size or ref.size!=doc.size
            or ref.mode!="RGB" or before.mode!="RGB" or doc.root.find(".//"+SVG+"style") is not None):
        return []
    nodes = list(doc.root.iter())
    labels = [t for t in targets if t["kind"] in {"text","tspan","use"}]
    if not 2 <= len(labels) <= 2048:
        return []
    before, ref = np.asarray(before), np.asarray(ref)
    results = []
    unchanged = _Option(0,0,0.,0.,False)
    budget = 128
    for block,rows in _blocks(doc,targets,nodes):
        budget -= len(rows)
        if budget < 0:
            break
        options = []
        for t in rows:
            n = nodes[t["index"]]
            fits = _alignments(before,ref,t["box"],t["kind"]=="tspan",advisory)
            options.append([unchanged]+[q for q in fits if _patch(doc,n,q)[1]])
        for i,(t,move) in enumerate(zip(rows,_sequence(rows,options))):
            if move == unchanged:
                continue
            x,y,r,b = t["box"]
            dx,dy = move.dx,move.dy
            box = [x+min(0,dx),y+min(0,dy),r+max(0,dx),b+max(0,dy)]
            if min(box[:2])<1 or box[2]>=doc.size[0] or box[3]>=doc.size[1]:
                continue
            if any(o["index"]!=t["index"] and not (t["kind"]=="tspan" and o["index"]==block)
                   and max(a,box[0])<min(c,box[2]) and max(v,box[1])<min(d,box[3])
                   for o in labels for a,v,c,d in [o["box"]]):
                continue
            attr,value = _patch(doc,nodes[t["index"]],move)
            results.append(dict(index=t["index"],kind=t["kind"],id=t["id"],attr=attr,value=value,
                                box=box,advisory=move.risky,score=move.gain,
                                layout=dict(block=block,line=i+1,lines=len(rows),shift=[dx,dy]),
                                reason=f"Realign native line {i+1} of {len(rows)} by ({dx}, {dy}) px."))
    return sorted(results,key=lambda q:-q["score"])[:limit]


def verify_visible(candidate, edits, staged):
    """Compare isolated row ink with its actual contribution on the page.

    Transparent siblings keep their original cursor advances, including dy.
    """
    spans = [e for e in edits if e["kind"]=="tspan"]
    if not spans:
        return
    hidden, isolated = parse(candidate), parse(candidate)
    off, solo = list(hidden.root.iter()), list(isolated.root.iter())
    keep = set()

    def mute(n):
        n.set("style",n.get("style","").rstrip("; ")+";fill:none;stroke:none;opacity:0")

    for e in spans:
        mute(off[e["index"]])
        n = solo[e["index"]]
        keep.update((n,*n.iterancestors()))
    for n in solo:
        if n in keep:
            for key in ("mask","clip-path","filter"):
                n.attrib.pop(key,None)
            n.set("style",n.get("style","").rstrip("; ")+";clip-path:none;mask:none;filter:none;overflow:visible")
        elif n.getparent() in keep and n.tag==SVG+"tspan":
            mute(n)
        elif n.getparent() in keep and n.tag not in {SVG+v for v in ("defs","style","title","desc","metadata")}:
            n.set("style",n.get("style","").rstrip("; ")+";display:none")
    hidden, isolated = (ET.tostring(doc.root,encoding="UTF-8") for doc in (hidden,isolated))
    for engine,frame in staged.items():
        base = rgb(render(hidden,*frame.size,engine))
        signal = reduce(ImageChops.lighter,ImageChops.difference(rgb(frame),base).split())
        alpha = render(isolated,*frame.size,engine).getchannel("A")
        ink = alpha.point([0]*128+[255]*128)
        if (ImageChops.multiply(ink,signal.point([255]*3+[0]*253)).getbbox()
                or any(not ink.crop(e["box"]).getbbox() for e in spans)):
            raise SVGError(f"{engine}: a multiline row is clipped, obscured or too faint.")
