"""Check that a required SVG object actually contributes to the rendered page.

Probe two private variants per object. One suppresses only the target. The
other isolates its ink, preserving transforms, inherited paint and DOM order.
All measurements are at native page resolution on a white matte.
"""
from __future__ import annotations

from copy import deepcopy
import re

from lxml import etree as ET
from PIL import ImageChops

from .model import ID, SHAPES, SVG, SVGError, name, parse, reference, sha
from .reference import rgb
from .render import RenderError, query_boxes, render, version
from .targets import _hidden, _property, _unpainted

_MAX_IDS = 32
_MAX_PIXELS = 64 * 1024**2
_INK = 64
_MIN_PIXELS = 4
_MIN_DELTA = 24
_MIN_COVERAGE = .98
_DRAW = SHAPES | {"text", "tspan", "use", "g", "switch", "svg"}
_EFFECTS = ("clip", "clip-path", "mask", "filter", "mix-blend-mode")
_SCOPE = ("At page size on white, compare the original with the object hidden. "
          "Measure the share of isolated ink with a visible RGB change. "
          "This cannot certify readability, OCR, color accessibility or every glyph.")


def _unsupported(doc, node, linked, sheets):
    if node is None:
        return "No such original SVG ID."
    if name(node) not in SHAPES | {"text", "tspan", "use"} or _hidden(node):
        return "Expected a directly painted object in the page."
    # An ID used elsewhere could change several independent placements at once.
    family = (*node.iterancestors(), *node.iter())
    if any(n.get("id") in linked for n in family):
        return "A referenced definition or shared ancestor cannot be probed independently."
    for n in family:
        if name(n) in {"switch", "textPath"} or (n is not doc.root and name(n) == "svg"):
            return "Conditional content, text paths and nested viewports need review."
        if any((_property(n, key)[0] or "none").strip().lower() not in {"none", "normal"}
               for key in _EFFECTS):
            return "Clips, masks, filters and blending require separate inspection."
    if name(node) in ("text", "tspan"):
        # Hiding an inline run must not shift any surviving text into its place.
        if name(node) == "tspan" and any(
                (p.text or "").strip() or any((c.tail or "").strip() for c in p)
                for p in node.iterancestors() if name(p) in {"text", "tspan"}):
            return "Mixed inline text cannot be isolated reliably. Check the parent text."
        if len(node) and (any(name(c) != "tspan" for c in node.iterdescendants()) or
                          re.search(r"(?:display|visibility|opacity|fill|stroke|font-size)\s*:", sheets, re.I)):
            return "Nested label content or CSS may hide part of the required text."
        if any(_hidden(c) or _unpainted(c, "tspan") for c in node.iterdescendants()):
            return "The required text contains a hidden or unpainted run."


def _hide(node):
    # Keep sibling positions stable for CSS selectors and inline text layout.
    style = node.get("style", "").rstrip(" ;")
    style += ";visibility:hidden!important;opacity:0!important"
    # Inkscape can ignore group opacity on a tspan. Suppress the run's
    # paint without removing the advance that positions subsequent glyphs.
    if name(node) == "tspan":
        style += ";fill-opacity:0!important;stroke-opacity:0!important"
    node.set("style", style)


def _variants(doc, key):
    root = deepcopy(doc.root)
    node = next(n for n in root.iter() if n.get("id") == key)
    original = node.get("style")
    _hide(node)
    without = ET.tostring(root, encoding="UTF-8")
    if original is None:
        node.attrib.pop("style")
    else:
        node.set("style", original)
    while node is not root:
        parent = node.getparent()
        for sibling in parent:
            if sibling is not node and name(sibling) in _DRAW:
                _hide(sibling)
        node = parent
    return without, ET.tostring(root, encoding="UTF-8")


def _measure(page, hidden, isolated):
    # Use the same white matte as the reference comparison. A white mark on
    # transparent paper can have a large alpha difference and no visible ink.
    delta = ImageChops.difference(page, rgb(hidden))
    red, green, blue = delta.split()
    peak = ImageChops.lighter(red, ImageChops.lighter(green, blue))
    alpha = isolated.getchannel("A")
    box = alpha.getbbox()
    ink = alpha.point([0 if a < _INK else 255 for a in range(256)])
    # A lower threshold at antialiased edges accounts for fractional coverage.
    required = alpha.point([max(8, (a * _MIN_DELTA + 254) // 255) for a in range(256)])
    below = ImageChops.subtract(required, peak)
    total = ink.histogram()[255]
    visible = below.histogram(mask=ink)[0]
    coverage = visible / total if total else 0.
    reasons = []
    if total < _MIN_PIXELS:
        reasons.append("Too little isolated ink to verify.")
    elif visible < _MIN_PIXELS or coverage < _MIN_COVERAGE:
        reasons.append("Insufficient visible ink. Check occlusion, opacity and local contrast.")
    if box and (min(box[:2]) == 0 or box[2] == page.width or box[3] == page.height):
        reasons.append("Isolated ink touches the page edge and might be clipped.")
    # Evidence elsewhere is not evidence for this ID. Large collateral changes
    # indicate that hiding it disturbed layout, another instance or a selector.
    stray = ImageChops.subtract(peak, alpha).getextrema()[1]
    if stray > 3:
        reasons.append("The change extends beyond the isolated ink.")
    return dict(ink_pixels=total, visible_pixels=visible, coverage=coverage,
                box=list(box) if box else None, max_delta=peak.getextrema()[1],
                reasons=reasons, status="needs_review" if reasons else "ready")


def measure_visibility(doc, ids, engines, frames=None):
    r = dict(operation="visibility", status="ready", source_sha256=sha(doc.data),
             size=list(doc.size), reasons=[], measurements=[], engines={}, scope=_SCOPE,
             limits=dict(max_ids=_MAX_IDS, max_page_pixels_times_ids=_MAX_PIXELS,
                         min_alpha=_INK, min_pixels=_MIN_PIXELS, min_coverage=_MIN_COVERAGE,
                         min_rgb_delta_at_full_alpha=_MIN_DELTA, delta_floor=8, max_stray_delta=3))
    if len(ids) > _MAX_IDS or len(ids) * doc.size[0] * doc.size[1] > _MAX_PIXELS:
        r.update(status="needs_review", reasons=["Visibility budget exceeded. Use a smaller set of IDs."])
        return r
    sheets = " ".join(s.text or "" for s in doc.root.iter(SVG+"style"))
    if "[" in sheets or re.search(r"(?:clip(?:-path)?|mask|filter|mix-blend-mode)\s*:", sheets, re.I):
        r.update(status="needs_review", reasons=["CSS selectors or effects may alter the isolation probe."])
        return r
    linked = {reference(n)[1:] for n in doc.root.iter() if reference(n)}
    pages = {}
    bounds = None
    try:
        for key in ids:
            node = doc.ids.get(key)
            item = dict(id=key, kind=name(node) if node is not None else None,
                        status="ready", engines={}, reasons=[])
            r["measurements"].append(item)
            issue = _unsupported(doc, node, linked, sheets)
            if not issue and name(node) in ("text", "tspan") and len(node):
                # A whole run can lie outside the page, leaving no ink at
                # its boundary. Inspect unclamped bounds for compound labels.
                if bounds is None:
                    bounds = query_boxes(doc.data)
                x, y, width, height = bounds.get(key, (0, 0, 0, 0))
                w, h = doc.viewport[0]
                if min(x, y) < 0 or min(width, height) <= 0 or x + width > w or y + height > h:
                    issue = "The complete label bounds could not be verified inside the page."
            if issue:
                item["reasons"].append(issue)
            else:
                without, alone = _variants(doc, key)
                for engine in engines:
                    if engine not in pages:
                        r["engines"][engine] = dict(version=version(engine))
                        page = frames[engine] if frames else render(doc.data, *doc.size, engine)
                        pages[engine] = rgb(page)
                    evidence = _measure(pages[engine], render(without, *doc.size, engine),
                                        render(alone, *doc.size, engine))
                    item["engines"][engine] = evidence
                    item["reasons"].extend(f"{engine}: {why}" for why in evidence["reasons"])
            if item["reasons"]:
                item["status"] = "needs_review"
                r["reasons"].extend(f"{key}: {why}" for why in item["reasons"])
    except RenderError as exc:
        item["status"] = "needs_review"
        item["reasons"].append(str(exc))
        r["reasons"].append(f"{key}: {exc}")
    if r["reasons"]:
        r["status"] = "needs_review"
    return r


def run_visibility(data: bytes, ids: list[str], *, cross=True) -> dict:
    """Require visible contributions from distinct original IDs in each requested renderer."""
    if (type(cross) is not bool or not isinstance(ids, list) or not ids
            or any(not isinstance(k, str) or len(k) > 256 or not ID.fullmatch(k) for k in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Use a nonempty list of distinct original SVG IDs and a boolean cross flag.")
    try:
        doc = parse(data)
    except SVGError as exc:
        return dict(operation="visibility", status="failed", reasons=[str(exc)],
                    engines={}, measurements=[], scope=_SCOPE)
    return measure_visibility(doc, ids, ("inkscape", "librsvg") if cross else ("inkscape",))
