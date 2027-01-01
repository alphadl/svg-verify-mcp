"""Bounded SVG patches. The only output is a native, reversible source edit."""
from __future__ import annotations

from functools import reduce
import math
import re

from lxml import etree as ET
import numpy as np
from PIL import Image, ImageChops, ImageDraw

from .core import _box, _retention, _start, _structural, difference
from .model import HEX, NUMBER, SHAPES, SVG, URL, SVGError, name, parse, reference, sha
from .reference import metrics, rgb
from .render import export_plain, render
from .targets import _NON_DRAWING

_STEP = re.compile(rf"translate\(\s*({NUMBER})[\s,]+({NUMBER})\s*\)")


def area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def overlaps(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def contains(a, b):
    return a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3]


def text_boxes(doc, targets, moved=()):
    """Include indirect text reached via use, groups and nested symbols."""
    nodes=list(doc.root.iter())
    seen={}

    def has_text(node):
        if node not in seen:
            if node.tag==SVG+"use":
                seen[node]=has_text(doc.ids[reference(node)[1:]])
            else:
                seen[node]=name(node) in ("text","tspan","textPath") or any(has_text(c) for c in node)
        return seen[node]

    # Discovery skips hidden ancestors, but a descendant can explicitly
    # restore visibility. Only definitions are safe to ignore here. Each
    # rendered use must have its own bounds, including nested text instances.
    measured = {t["index"] for t in targets}
    linked = {reference(n)[1:] for n in nodes if reference(n)}
    linked.update(m[1][1:] for n in nodes for v in n.attrib.values() for m in URL.finditer(v))
    for i, n in enumerate(nodes):
        # A pattern or marker may repeat a label at many locations. The
        # bounds of its definition cannot protect those rendered copies.
        if (name(n) in {"pattern", "marker", "mask", "clipPath", "filter"}
                and n.get("id") in linked and has_text(n)):
            raise SVGError("Cannot establish bounds for all text instances. No file released.")
        if (i not in measured and name(n) in ("text", "use") and has_text(n)
                and not any(name(a) in _NON_DRAWING for a in n.iterancestors())):
            raise SVGError("Cannot establish bounds for all text instances. No file released.")
    return [t["box"] for t in targets if t["index"] not in moved and has_text(nodes[t["index"]])]


def _covers_neighbor(t, union, targets):
    # A new opaque shape over a matching small object can erase its independent
    # editability with no RGB penalty. Reject newly enclosing placements.
    a,b,c,d=t["box"]
    dx,dy=union[0]+union[2]-a-c,union[1]+union[3]-b-d
    landing=(a+dx,b+dy,c+dx,d+dy)
    return any(other["index"]!=t["index"] and contains(landing,other["box"])
               and not contains(t["box"],other["box"]) for other in targets)


def _validate_line(value):
    """Accept independent rules and finite open Bézier chains only."""
    from . import curves
    if curves.validate(value):
        return
    if not isinstance(value, dict) or set(value) != {
            "d", "stroke", "fill", "stroke-linecap", "stroke-width"}:
        raise SVGError("Unsupported geometry patch.")
    if (not all(isinstance(v, str) for v in value.values()) or
            value["fill"] != "none" or value["stroke-linecap"] != "butt" or
            not HEX.fullmatch(value["stroke"]) or
            not re.fullmatch(NUMBER, value["stroke-width"]) or
            not 0 < float(value["stroke-width"]) < 1e7):
        raise SVGError("Invalid geometry paint.")
    line = re.fullmatch(rf"M\s*({NUMBER})[\s,]+({NUMBER})\s*[HV]\s*({NUMBER})\s*", value["d"])
    if not line or not all(abs(float(v)) < 1e9 for v in line.groups()):
        raise SVGError("Invalid geometry coordinates.")


def select(doc, targets, proposals, allowed, protected, limit):
    """Freeze disjoint regions before rendering any proposed change."""
    nodes = list(doc.root.iter())
    mapping = {t["index"]: t for t in targets}
    measured = {nodes[i] for i in mapping}
    linked = {reference(n)[1:] for n in nodes if reference(n)}
    if any(n.tag == SVG+"style" for n in nodes):
        # Attribute selectors could affect a second object or a hidden state.
        return []
    result, total = [], 0
    page = math.prod(doc.size)
    from . import multiline
    for q in sorted(proposals, key=lambda s: (-s["score"], s["index"], s["attr"])):
        if q.get("advisory"):
            continue
        meta = {k:q[k] for k in ("match","appearance","layout","curve") if k in q}
        b = _box(q["box"], doc.size)
        if not contains(allowed,b) or any(overlaps(b,p) for p in protected):
            continue
        if area(b)*3 > page or (total+area(b))*5 > page*2:
            continue
        if any(q["index"]==j["index"] or overlaps(b,j["box"]) for j in result):
            continue
        if not math.isfinite(q["score"]) or q["score"] <= 0:
            continue
        attr, value = q["attr"], q["value"]
        if attr == "insert":
            _validate_line(value)
            if (q["id"] in doc.ids or q["index"] < len(nodes)
                    or any(contains(b, t["box"]) for t in targets)):
                continue
            result.append(dict(index=q["index"], id=q["id"], kind="path", box=list(b),
                               attr=attr, old=None, value=value, reason=q["reason"], **meta))
            total += area(b)
            if len(result) >= limit:
                break
            continue
        t = mapping.get(q["index"])
        if attr == "stop-color":
            owner = mapping.get(q.get("appearance", {}).get("owner"))
            stop = nodes[q["index"]]
            if (stop.tag != SVG+"stop" or not owner or b != tuple(owner["box"])
                    or stop.get("style") or not stop.get("stop-color") or not HEX.fullmatch(value)):
                continue
            g = stop.getparent()
            if (name(g) not in ("linearGradient","radialGradient") or not g.get("id")
                    or g.get("id") in linked or reference(g)):
                continue
            users = [n for n in nodes for raw in n.attrib.values() for m in URL.finditer(raw)
                     if m[1][1:] == g.get("id")]
            if users != [nodes[owner["index"]]]:
                continue
            result.append(dict(index=q["index"], id=q["id"], kind="stop", box=list(b), attr=attr,
                               old=stop.get(attr), value=value, reason=q["reason"], **meta))
            total += area(b)
            if len(result) >= limit:
                break
            continue
        if not t or t["id"] != q["id"] or t["kind"] not in SHAPES | {"use","text","tspan"}:
            continue
        if t["kind"] == "text" and attr != "transform":
            continue
        n = nodes[t["index"]]
        if len(n) or any(s.get("id") in linked for s in (n,*n.iterancestors())):
            continue
        if not overlaps(b,t["box"]):
            continue
        old = n.get(attr)
        if t["kind"] == "tspan":
            if (not multiline.valid(n, attr, value) or _covers_neighbor(t,b,targets)
                    or not all(s in measured for s in n.getparent())):
                continue
        elif attr in ("fill","stroke"):
            if t["kind"] == "use" or not HEX.fullmatch(value):
                continue
        elif attr == "transform":
            if _covers_neighbor(t,b,targets):
                continue
            m = _STEP.match(value)
            if (not m or value[m.end():].strip() != (old or "").strip()
                    or not all(math.isfinite(float(v)) for v in m.groups())):
                continue
        else:
            continue
        if value == old:
            continue
        result.append(dict(index=t["index"], id=t["id"], kind=t["kind"], box=list(b),
                           attr=attr, old=old, value=value, reason=q["reason"], **meta))
        total += area(b)
        if len(result) >= limit:
            break
    return result


def patch(data, changes, reverse=False):
    """Replay the precise attribute edits and append or remove validated paths."""
    doc = parse(data)
    parser = ET.XMLParser(resolve_entities=False, load_dtd=False, no_network=True,
                          strip_cdata=False, encoding="UTF-8")
    root = ET.fromstring(data,parser)
    nodes = [n for n in root.iter() if isinstance(n.tag,str)]
    expected_ids = list(doc.ids)
    for edit in changes:
        if edit["attr"] == "insert":
            _validate_line(edit["value"])
            attrs = {"id": edit["id"], **edit["value"]}
            if reverse:
                n = doc.ids.get(edit["id"])
                if (n is None or n.tag != SVG+"path" or dict(n.attrib) != attrs or len(n)
                        or n.getparent() is not doc.root or edit["index"] >= len(nodes)
                        or nodes[edit["index"]].get("id") != edit["id"]):
                    raise SVGError("The recovered path no longer matches the patch.")
                root.remove(nodes[edit["index"]])
                expected_ids.remove(edit["id"])
            else:
                if edit["index"] != len(nodes) or edit["id"] in expected_ids:
                    raise SVGError("Invalid new path index or ID.")
                nodes.append(ET.SubElement(root, SVG+"path", attrs))
                expected_ids.append(edit["id"])
            continue
        n = nodes[edit["index"]]
        key = edit["attr"]
        old, new = edit["old"], edit["value"]
        if reverse:
            old,new = new,old
        if n.get(key) != old or name(n) != edit["kind"]:
            raise SVGError("The patch does not match the source element.")
        if new is None:
            del n.attrib[key]
        else:
            n.set(key,new)
    result = ET.tostring(root.getroottree(), encoding="UTF-8")
    other = parse(result)
    if (doc.viewport != other.viewport or doc.texts() != other.texts()
            or expected_ids != list(other.ids)):
        raise SVGError("The patch altered page geometry, original IDs or native text.")
    return result


def mask_for(size, boxes):
    m = Image.new("L",size)
    pen = ImageDraw.Draw(m)
    for x,y,r,b in boxes:
        pen.rectangle((x,y,r-1,b-1),fill=255)
    return m


def _delta(a,b):
    return reduce(ImageChops.lighter,ImageChops.difference(a,b).split())


def inspect(ref, original, modified, edits, text_mask):
    """Check uncomposited RGBA locality and white-matte color agreement."""
    mask = mask_for(ref.size, [e["box"] for e in edits])
    delta = _delta(original,modified).point([0]+[255]*255)
    before, after = rgb(original),rgb(modified)
    local = []
    for e in edits:
        box=e["box"]
        a,b,t = (np.asarray(i.crop(box),dtype=np.int16) for i in (before,after,ref))
        old = np.abs(t-a)
        new = np.abs(t-b)
        prior, post = int(old.sum()),int(new.sum())
        match = old.max(axis=2)
        # Never disturb an exact match, even if a large gain elsewhere would
        # outweigh it. Also protect close matches from a large regression.
        exact = int(np.count_nonzero((match==0) & (np.asarray(delta.crop(box))>0)))
        damaged = int(np.count_nonzero((match<=8) & (new.max(axis=2)>16)))
        text = ImageChops.multiply(delta.crop(box), text_mask.crop(box)).getbbox()
        count = delta.crop(box).histogram()[255]
        ok = (prior > post and (prior-post) >= max(12, count*2)
              and not (exact or damaged or text) and count>0)
        local.append(dict(before=prior, after=post, changed=count, matched_regressions=exact,
                          near_regressions=damaged, text_touched=bool(text), passed=ok))
    stats = dict(changed=delta.histogram()[255],
                 outside=ImageChops.subtract(delta,mask).histogram()[255],
                 local_before=sum(x["before"] for x in local),
                 local_after=sum(x["after"] for x in local),
                 matched_regressions=sum(x["matched_regressions"] for x in local),
                 near_regressions=sum(x["near_regressions"] for x in local))
    return stats,local


def verify(data, candidate, edits, initial, staged, ref, evidence):
    """Independently verify the re-opened deliverable and a disposable undo."""
    source = parse(data)
    saved = parse(candidate)
    undo = patch(saved.data,edits,reverse=True)
    restored = parse(undo)
    if ET.tostring(restored.root) != ET.tostring(source.root):
        raise SVGError("A second edit did not restore all original elements and attributes.")
    plain = parse(export_plain(saved.data))
    check = _start("export","Check the additional Inkscape export.")
    _structural(saved,plain,check)
    _retention(saved,plain,check)
    if check["reasons"]:
        raise SVGError(" ".join(check["reasons"]))
    for engine,frame in initial.items():
        stats = evidence[engine]
        stats["export_drift"] = difference(staged[engine],render(plain.data,*source.size,engine))[0]["changed"]
        stats["reedit_drift"] = difference(frame,render(undo,*source.size,engine))[0]["changed"]
        if stats["export_drift"] or stats["reedit_drift"]:
            raise SVGError(f"{engine}: re-export or second edit drifted.")
        stats["after"] = metrics(ref,rgb(staged[engine]))
        if stats["after"]["abs_error"] >= stats["before"]["abs_error"]:
            raise SVGError(f"{engine}: the whole-page error did not improve.")
    return dict(reedit_sha256=sha(undo),export_sha256=sha(plain.data),
                export_verified=True,reversible=True)
