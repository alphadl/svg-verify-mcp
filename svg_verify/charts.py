"""Conservative checks for native chart marks and explicitly supplied facts.

Automatic checks test internal consistency only. Original element indices,
rather than temporary IDs made during discovery, identify the same objects
after changes. Never derive an alleged ground truth from the reference image.
"""
from __future__ import annotations

from collections import defaultdict
import math
import re
from statistics import median

from .model import ID, NUMBER, SVG, SVGError, name, parse
from .paints import _color

_LABEL = re.compile(r"[+-]?(?:\d{1,3}(?:[ ,]\d{3})+|\d+)(?:\.\d+)?%?")
_RECT = re.compile(rf"\s*M\s*({NUMBER})[\s,]+({NUMBER})\s*H\s*({NUMBER})\s*V\s*({NUMBER})\s*H\s*({NUMBER})\s*[Zz]\s*")
_MAX_FACTS = 128


def _number(value):
    value = value.strip().replace("−", "-").replace("\xa0", " ").replace("\u202f", " ")
    if len(value) <= 48 and _LABEL.fullmatch(value):
        return float(value.rstrip("%").replace(",", "").replace(" ", ""))


def _finite(v):
    return type(v) in (float, int) and -1e12 <= v <= 1e12 and math.isfinite(v)


def _check_contract(contract):
    allowed = {"labels", "bars", "zero_y", "pixels_per_unit", "tolerance_px"}
    if not isinstance(contract, dict) or set(contract) - allowed or not ({"labels","bars"} & set(contract)):
        raise SVGError("Supply a chart contract with labels or bars and no unknown fields.")
    for key in ("labels", "bars"):
        if key not in contract:
            continue
        values = contract[key]
        if (not isinstance(values, dict) or not 1 <= len(values) <= _MAX_FACTS or
                any(not isinstance(k, str) or len(k) > 256 or not ID.fullmatch(k) for k in values)):
            raise SVGError("Use 1 to 128 original SVG IDs for each chart contract section.")
        if key == "labels":
            if any(not isinstance(v, str) or not 0 < len(v) <= 4096 for v in values.values()):
                raise SVGError("Each label must be a nonempty string of at most 4096 characters.")
        elif not all(_finite(v) for v in values.values()):
            raise SVGError("Use finite numeric values for bars.")
    if "bars" in contract:
        if (not _finite(contract.get("zero_y")) or not _finite(contract.get("pixels_per_unit"))
                or contract["pixels_per_unit"] <= 0 or not _finite(contract.get("tolerance_px", 1))
                or not 0 <= contract.get("tolerance_px", 1) <= 8):
            raise SVGError("Bars require zero_y, positive pixels_per_unit and tolerance_px from 0 to 8.")
    elif set(contract) != {"labels"}:
        raise SVGError("Supply bars when specifying an axis.")


def _check(code, ok, message, indices, **kwargs):
    return dict(code=code, status="pass" if ok else "review", message=message,
                indices=list(indices), **kwargs)


def _contract_checks(doc, targets, contract, protected):
    """Measured bounds are rounded outward and padded by one pixel in targets."""
    by_id = {t["id"]: t for t in targets if not t.get("generated") and t["id"] in doc.ids}
    for key, expected in contract.get("labels", {}).items():
        node, t = doc.ids.get(key), by_id.get(key)
        ok = (t is not None and name(node) in ("text", "tspan")
              and "".join(node.itertext()) == expected)
        yield _check("contract_label", ok,
                     "Native label matches." if ok else "Native label is absent, unmeasured or different.",
                     [t["index"]] if t else [], id=key)
    for key, value in contract.get("bars", {}).items():
        t = by_id.get(key)
        start = contract["zero_y"]
        end = start - value * contract["pixels_per_unit"]
        expected = sorted((start, end))
        measured = None
        if t and t["kind"] == "rect" and doc.root.find(".//"+SVG+"style") is None:
            protected.add(t["index"])
            x, y, right, bottom = t["box"]
            n = doc.ids[key]
            # Page-clamped or rotated bounds are ambiguous. A clipped or
            # stroked outline can report a different height from its fill.
            if (0 < x < right < doc.size[0] and 0 < y < bottom < doc.size[1]
                    and t.get("stroke", "none") == "none"
                    and not any(a.get("clip-path") or a.get("mask")
                                or re.search("rotate|matrix|skew", a.get("transform", ""), re.I)
                                or re.search("transform|clip-path|mask", a.get("style", ""), re.I)
                                for a in (n, *n.iterancestors()))):
                measured = [y + 1, bottom - 1]
        ok = measured is not None and all(
            abs(a-b) <= contract.get("tolerance_px", 1) for a,b in zip(expected, measured))
        yield _check("contract_bar", ok,
                     "Vertical bar bounds match." if ok else "Vertical bar is missing, unsupported or off scale.",
                     [t["index"]] if t else [], id=key, expected_y=expected, measured_y=measured)


def _role(node, pattern):
    return any(re.search(pattern, a.get("id", "") + " " + a.get("class", ""), re.I)
               for a in (node, *node.iterancestors()))


def _rect(node):
    if name(node) == "rect":
        return True
    if name(node) != "path":
        return False
    d = node.get("d", "")
    m = len(d) <= 256 and _RECT.fullmatch(d)
    return bool(m and float(m[1]) == float(m[5]))


def _mid(t, axis):
    box = t["box"]
    return (box[axis] + box[axis+2]) / 2


def _bars(shapes, nodes, numeric):
    """Find a non-overlapping run sharing a baseline and thickness."""
    groups = defaultdict(list)
    has_key = any(_role(nodes[t["index"]], r"legend|swatch|\bkey\b") for t in shapes)
    for t in shapes:
        node = nodes[t["index"]]
        if t.get("fill") in ("none","transparent") or not _rect(node):
            continue
        x,y,r,b = t["box"]
        if min(r-x,b-y) <= 3:
            continue
        for axis, base in ((0,b),(1,x)):
            groups[node.getparent(), axis, base].append(t)
    runs = []
    for (_,axis,_), items in groups.items():
        if len(items) < 3:
            continue
        width = median(t["box"][axis+2] - t["box"][axis] for t in items)
        marks = sorted((t for t in items if abs(
            t["box"][axis+2]-t["box"][axis]-width) <= 2), key=lambda t:_mid(t,axis))
        if len(marks) < 3 or any(_mid(b, axis) - _mid(a, axis) < width-2
                                 for a,b in zip(marks, marks[1:])):
            continue
        lengths = [t["box"][3-axis] - t["box"][1-axis] for t in marks]
        if max(lengths) - min(lengths) < 3:
            continue
        if len(numeric) >= 3 or has_key or _role(nodes[marks[0]["index"]], r"\bbars?\b|series|plot"):
            runs.append((axis, marks))
    return max(runs, key=lambda r:len(r[1]), default=(None, []))


def _axis_checks(numbers, nodes, axis, marks):
    """Inspect native numeric scales at the outside of a plot."""
    left = min(m["box"][axis] for m in marks) if marks else None
    right = max(m["box"][axis+2] for m in marks) if marks else None
    groups = defaultdict(list)
    for t, value in numbers:
        n = nodes[t["index"]]
        if marks:
            lo,hi = t["box"][axis],t["box"][axis+2]
            side = "left" if hi <= left else "right" if lo >= right else None
            if not side or _role(n, r"value[-_ ]?labels?|category|year"):
                continue
        elif _role(n, r"axis|axes|tick|scale"):
            side = "explicit"
        else:
            continue
        groups[n.getparent(),side,t["text"].strip().endswith("%")].append((t,value))
    for rows in groups.values():
        if len(rows) < 3:
            continue
        # Numeric labels can be left-, center- or right-aligned.
        offsets = [[a["box"][axis] for a, _ in rows], [_mid(a,axis) for a,_ in rows],
                   [a["box"][axis+2] for a,_ in rows]]
        if min(max(v)-min(v) for v in offsets) > 4:
            continue
        rows.sort(key=lambda x:_mid(x[0],1-axis))
        coords = [_mid(t,1-axis) for t,_ in rows]
        values = [v for _,v in rows]
        indices = [t["index"] for t,_ in rows]
        steps = [b-a for a,b in zip(values,values[1:])]
        monotone = min(steps)>0 or max(steps)<0
        yield _check("tick_order", monotone,
                     "Numeric ticks are strictly ordered." if monotone else
                     "Repeated or reversed numeric ticks need review.", indices)
        if monotone and max(steps)-min(steps) <= 1e-6*abs(steps[0]):
            step = (coords[-1]-coords[0])/(len(coords)-1)
            regular = step > 0 and max(abs(x-(coords[0]+i*step))
                                       for i,x in enumerate(coords)) <= max(3, step*.12)
            yield _check("tick_spacing", regular,
                         "Equal numeric intervals have consistent spacing." if regular else
                         "Equal numeric intervals have uneven spacing.", indices)


def _value_check(numbers, nodes, axis, marks):
    labels = [(t, v) for t,v in numbers if _role(nodes[t["index"]], r"value[-_ ]?labels?")]
    if not marks or not labels:
        return
    labels.sort(key=lambda p:_mid(p[0], axis))
    lengths = [t["box"][3-axis] - t["box"][1-axis] - 2 for t in marks]
    positions = [_mid(m, axis) for m in marks]
    max_gap = .45 * min(b-a for a,b in zip(positions,positions[1:]))
    indices = [t["index"] for t,_ in labels]
    aligned = len(labels) == len(marks) and all(
        abs(_mid(t,axis)-p) <= max_gap for (t,_),p in zip(labels, positions))
    yield _check("bar_label_alignment", aligned,
                 "Each bar has one aligned numeric label." if aligned else
                 "Check the count and alignment of the value labels.", indices)
    if aligned:
        sizes = sorted(zip(lengths, [v for _,v in labels]))
        # A two-pixel tie allows antialiasing and rounded bounds.
        lower, highest, ok = 0, -math.inf, True
        for span,value in sizes:
            while sizes[lower][0] < span-2:
                highest = max(highest,sizes[lower][1])
                lower += 1
            if value < highest:
                ok = False
        yield _check("bar_value_order", ok,
                     "Bar lengths agree with the order of the numeric labels." if ok else
                     "A longer bar has a smaller label. Check scale and assignments.", indices)


def _paint(t, doc):
    key = "stroke" if t.get("fill") == "none" else "fill"
    raw = (t.get(key) or "").strip()
    m = re.fullmatch(r"url\(#([\w.:-]+)\)",raw)
    if m and m[1] in doc.ids:
        stops = {stop.get("stop-color") for stop in doc.ids[m[1]] if stop.tag == SVG+"stop"}
        if len(stops)==1:
            raw = stops.pop() or ""
    c = _color(raw) if len(raw) <= 64 else None
    return key, "#%02x%02x%02x" % c if c else None


def analyze(data: bytes, targets: list, contract=None, *, frames=None) -> dict:
    """Report structural evidence. Reference operations supply frames to verify required ink."""
    if contract is not None:
        _check_contract(contract)
    doc = parse(data)
    nodes = list(doc.root.iter())
    checks, protected, links = [], set(), []
    visibility = None
    if contract is not None:
        checks.extend(_contract_checks(doc, targets, contract, protected))
        if frames is not None:
            from .visibility import measure_visibility
            required = list(dict.fromkeys(c["id"] for c in checks))
            visibility = measure_visibility(doc, required, ("inkscape", "librsvg"), frames)
            by_id = {row["id"]: row for row in visibility["measurements"]}
            for fact in list(checks):
                item = by_id.get(fact["id"])
                ok = item is not None and item["status"] == "ready"
                why = item["reasons"] if item else visibility["reasons"]
                message = "Visible in both renderers." if ok else "Visibility not verified. " + why[0]
                checks.append(_check("contract_visibility", ok, message, fact["indices"], id=fact["id"]))
    # Analyze native text and simple aligned bars. A plain diagram with
    # arbitrary labels should not be mistaken for a quantitative plot.
    shapes = [t for t in targets if t["kind"] not in ("text","tspan")]
    numbers = [(t, value) for t in targets if t["kind"] == "text" and t.get("text")
               and (value := _number(t["text"])) is not None]
    axis, marks = _bars(shapes, nodes, numbers)
    if marks:
        ids = [t["index"] for t in marks]
        protected.update(ids)
        checks.append(_check("bar_baseline", True, "Repeated bars share a measured baseline.", ids,
                             orientation="horizontal" if axis else "vertical"))
        checks.extend(_value_check(numbers, nodes, axis, marks))
        checks.extend(_axis_checks(numbers, nodes, axis, marks))
    elif len(numbers)>=3:
        for dim in (0,1):
            checks.extend(_axis_checks(numbers, nodes,dim,[]))
    detected = bool(checks)
    if detected:
        linked = defaultdict(list)
        swatches = set()
        for t in shapes:
            i = t["index"]
            n = nodes[i]
            legend = _role(n,r"legend|swatch|\bkey\b")
            if legend:
                swatches.add(i)
            if (legend or i in protected or _role(n,r"series|trend|scatter|data[-_ ]?point|\bbars?\b")
                    or t["kind"] in {"circle","polyline","polygon"}):
                protected.add(i)
                key, color = _paint(t,doc)
                if color:
                    linked[key,color].append(i)
        # Shared fill/stroke identity is a semantic constraint. Changing a
        # single swatch would detach the legend from its series.
        for (key, color), group in sorted(linked.items()):
            if len(group)>1 and swatches.intersection(group) and set(group)-swatches:
                links.append(dict(attr=key, color=color, indices=group))
        if links:
            checks.append(_check("legend_links", True, "Series and swatches share declared colors.",
                                 sorted(i for link in links for i in link["indices"])))
    status = ("review" if any(c["status"] == "review" for c in checks)
              else "pass" if checks else "unknown")
    report = dict(detected=detected, checks=checks, protected=sorted(protected), status=status,
                  paint_links=links, scope="Internal structure and supplied facts only. No OCR or inferred data.")
    if visibility is not None:
        report["visibility"] = visibility
        report["scope"] += " " + visibility["scope"]
    return report


def filter_paints(analysis, edits):
    """Keep linked swatches and marks in sync, even in a reduced retry set."""
    values = {(e["index"],e["attr"]):e["value"] for e in edits if e["attr"] in ("fill","stroke")}
    locked = set()
    for link in analysis.get("paint_links", []):
        keys = [(i,link["attr"]) for i in link["indices"]]
        if len({values.get(k,link["color"]) for k in keys})>1:
            locked.update(keys)
    return [e for e in edits if e["attr"] not in ("fill","stroke")
            or (e["index"], e["attr"]) not in locked]


def regressions(before, after):
    """Return reasons to withhold if the repair introduced or obscured a finding."""
    def signature(c):
        return c["code"], c.get("id"), tuple(c["indices"])
    old = {signature(c):c["status"] for c in before["checks"] if c["code"] != "legend_links"}
    new = {signature(c):c["status"] for c in after["checks"] if c["code"] != "legend_links"}
    issues = set()
    # New marks can legitimately join a series. Previously distinct groups
    # cannot silently merge, split or lose their legend swatch.
    current = {(i, g["attr"]):g["color"] for g in after["paint_links"] for i in g["indices"]}
    claimed = set()
    for group in before["paint_links"]:
        colors = {current.get((i,group["attr"])) for i in group["indices"]}
        if None in colors or len(colors) != 1 or (group["attr"],next(iter(colors))) in claimed:
            issues.add("legend_links")
        else:
            claimed.add((group["attr"],next(iter(colors))))
    for key, verdict in old.items():
        if key not in new or (verdict == "pass" and new[key] == "review"):
            issues.add(key[0])
    for key, verdict in new.items():
        if verdict == "review" and key not in old:
            issues.add(key[0])
    return sorted(issues)
