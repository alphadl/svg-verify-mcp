"""Discover local SVG objects on a verified, deterministic in-memory copy.

Boxes indicate where to look, not permission to change a region. Overlapping
objects are kept separately in document order. Discovery alone cannot
establish editability, exact CSS paint, or visibility through overlapping art.
"""
from __future__ import annotations

from collections import Counter
import math
import re

from lxml import etree as ET
from PIL import ImageChops

from .model import HEX, SHAPES, SVG, URL, SVGError, name, parse, read_svg, reference, sha
from .render import query_boxes, render, RenderError, version

_DRAWABLE = SHAPES | {"text", "tspan", "use"}
_NON_DRAWING = {"defs", "symbol", "mask", "clipPath", "pattern", "marker", "filter"}
_SCOPE = ("Suggested Inkscape bounds in page pixels. Confirm the object and edit region. "
          "Paint hints are declarations, not computed CSS. Overlapping objects may be obscured.")


def _property(node, key):
    # Source hints only. Style takes precedence over presentation attributes.
    for declaration in reversed(node.get("style", "").split(";")):
        prop, _, raw = declaration.partition(":")
        if prop.strip().lower() == key and raw.strip():
            return re.sub(r"\s*!\s*important\s*$", "", raw.strip(), flags=re.I), "style"
    return node.get(key), "attribute"


def _paint(node, key, default=None):
    for source in (node, *node.iterancestors()):
        value, kind = _property(source, key)
        if value is not None and value.strip().lower() != "inherit":
            return value.strip(), kind if source is node else "inherited"
    if default is None:
        default = "#000000" if key == "fill" else "none"
    return default, "default"


def _zero(value):
    try:
        return float(value.strip().lower().removesuffix("px").removesuffix("%")) <= 0
    except ValueError:
        return False


def _unpainted(node, kind):
    if kind == "use" or len(node):
        return False
    fill = _paint(node, "fill")[0].lower()
    if kind != "line" and fill not in {"none", "transparent"} and not _zero(
            _paint(node, "fill-opacity", "1")[0]):
        return False
    return (_paint(node, "stroke")[0].lower() in {"none", "transparent"}
            or _zero(_paint(node, "stroke-opacity", "1")[0])
            or _zero(_paint(node, "stroke-width", "1")[0]))


def _hidden(node):
    for parent in (node, *node.iterancestors()):
        if name(parent) in _NON_DRAWING:
            return True
        if (_property(parent, "display")[0] or "").strip().lower() == "none":
            return True
        if (_property(parent, "visibility")[0] or "").strip().lower() in ("hidden", "collapse"):
            return True
        if _zero(_property(parent, "opacity")[0] or "1"):
            return True
    return False


def _nested_locks(doc):
    # Match the private-copy rules in model.edit. Collect once for all instances.
    links = set()
    for node in doc.root.iter():
        if node.tag == SVG+"style":
            return None
        if reference(node):
            links.add(reference(node)[1:])
        for value in node.attrib.values():
            links.update(m[1][1:] for m in URL.finditer(value))
    return links


def _use_options(doc, node, locks):
    """Offer only explicit six-digit paints unique inside a referenced subtree."""
    source = doc.ids[reference(node)[1:]]
    options = {"fill": [], "stroke": []}
    if any("id" in c.attrib and (locks is None or c.get("id") in locks)
           for c in source.iterdescendants()):
        return options
    for key in options:
        colors = Counter(n.get(key, "").lower() for n in source.iter())
        shadowed = {n.get(key, "").lower() for n in source.iter()
                    if _property(n, key)[1] == "style"}
        options[key] = [c for c, count in colors.items()
                        if count == 1 and HEX.fullmatch(c) and c not in shadowed]
    return options


def page_box(bounds, doc):
    """Clamp non-empty visual bounds to a rendered page with a one-pixel pad."""
    if bounds is None:
        return None
    x, y, width, height = bounds
    if not all(map(math.isfinite, bounds)) or min(width, height) <= 0:
        return None
    # query-all has applied the viewBox. Physical dimensions may be fractional
    # at 96 dpi, whereas the image used by the editor has whole-pixel edges.
    w, h = doc.size
    sx, sy = w / doc.viewport[0][0], h / doc.viewport[0][1]
    x0, y0, x1, y1 = x*sx, y*sy, (x+width)*sx, (y+height)*sy
    if not all(map(math.isfinite, (x0, y0, x1, y1))):
        return None
    if x1 <= 0 or y1 <= 0 or x0 >= w or y0 >= h:
        return None
    return [max(0, math.floor(x0)-1), max(0, math.floor(y0)-1),
            min(w, math.ceil(x1)+1), min(h, math.ceil(y1)+1)]


def _annotate(doc, digest):
    """Assign deterministic handles to anonymous, potentially editable objects."""
    generated = set()
    keys = set(doc.ids)
    sheets = [style.text or "" for style in doc.root.iter(SVG+"style")]
    candidates = []
    for index, node in enumerate(doc.root.iter()):
        kind = name(node)
        if kind not in _DRAWABLE or _hidden(node):
            continue
        if not sheets and _unpainted(node, kind):
            continue
        if kind in ("text", "tspan") and not "".join(node.itertext()).strip():
            continue
        key = node.get("id")
        if key is None:
            key = f"sv-{digest[:12]}-{index}"
            while key in keys:
                key += "-x"
            node.set("id", key)
            keys.add(key)
            generated.add(key)
        candidates.append((index, node))
    if generated:
        # Inkscape may create IDs internally before applying CSS. An [id]
        # selector can therefore change browser behavior even if its PNG agrees.
        for css in sheets:
            if re.search(r"\[\s*(?:\*?\|)?id\b", css, re.I):
                raise SVGError("ID-dependent CSS requires manual target selection.")
    return candidates, generated


def _verified_copy(doc, generated, result, cross):
    data = ET.tostring(doc.root, encoding="UTF-8") if generated else doc.data
    if generated:
        reopened = parse(data)
        # Remove just the annotations from a freshly parsed copy. This checks
        # text, existing IDs, attributes, references and ordering, even in defs.
        for key in generated:
            del reopened.ids[key].attrib["id"]
        original = parse(doc.data)
        if ET.tostring(reopened.root) != ET.tostring(original.root):
            raise SVGError("ID annotation changed the document structure.")
    for engine in (("inkscape", "librsvg") if cross else ("inkscape",)):
        before = render(doc.data, *doc.size, engine)
        after = render(data, *doc.size, engine) if generated else before
        delta = ImageChops.difference(before, after)
        # max across all RGBA bands. Pillow's default RGBA getbbox tests alpha only.
        changed = any(hi for lo, hi in delta.getextrema())
        result["engines"][engine] = {"version": version(engine), "unchanged": not changed}
        if changed:
            raise SVGError(f"{engine}: assigning IDs changed the rendering.")
        if not after.getchannel("A").getbbox():
            raise SVGError(f"{engine}: no visible artwork on the page.")
    return data


def prepare(data: bytes, *, cross=False) -> tuple[bytes, dict]:
    """Return the verified working bytes and all candidates. No writes.

    A generated ID is scoped to the source bytes. On an error or an inconclusive
    check, return the original bytes and an empty target list.
    """
    digest = sha(data) if isinstance(data, bytes) else None
    result = dict(status="needs_review", scope=_SCOPE, size=None, source_sha256=digest,
                  reasons=[], engines={}, targets=[], total=0)
    try:
        doc = parse(data)
    except SVGError as exc:
        result.update(status="failed", reasons=[str(exc)])
        return data, result
    result["size"] = list(doc.size)
    try:
        items, generated = _annotate(doc, digest)
        if not items:
            raise SVGError("No eligible drawable elements.")
        working = _verified_copy(doc, generated, result, cross)
        boxes = query_boxes(working)
        targets = []
        palettes = {}
        locks = _nested_locks(doc) if any(name(n) == "use" for _, n in items) else None
        for index, node in items:
            key = node.get("id")
            box = page_box(boxes.get(key), doc)
            if not box:
                continue
            kind = name(node)
            text = node.text if kind in ("text", "tspan") and not len(node) else None
            item = dict(id=key, kind=kind, index=index, generated=key in generated, box=box, text=text)
            if kind == "use":
                ref = reference(node)
                if ref not in palettes:
                    palettes[ref] = _use_options(doc, node, locks)
                item["paint_options"] = palettes[ref]
                item["reference"] = ref
            for prop in ("fill", "stroke"):
                value, source = _paint(node, prop)
                if kind == "use":
                    options = item["paint_options"][prop]
                    value, source = (options[0] if len(options) == 1 else None), "reference"
                item[prop], item[prop+"_source"] = value, source
            targets.append(item)
        if not targets:
            raise SVGError("No measurable targets in the page bounds.")
        result.update(status="ready", working_sha256=sha(working), targets=targets,
                      total=len(targets), generated=sum(row["generated"] for row in targets))
        return working, result
    except (SVGError, RenderError) as exc:
        result["reasons"].append(str(exc))
        return data, result


def svg_targets(path, limit=100, offset=0, *, cross=False):
    """List a page of targets without modifying the source or saving a copy."""
    if type(limit) is not int or type(offset) is not int or not (1 <= limit <= 500 and offset >= 0):
        raise ValueError("Use a limit of 1..500 and a nonnegative offset.")
    try:
        _, result = prepare(read_svg(path), cross=cross)
    except SVGError as error:
        return {"status": "needs_review", "reasons": [str(error)], "targets": [], "total": 0}
    result["targets"] = result["targets"][offset:offset+limit]
    return result
