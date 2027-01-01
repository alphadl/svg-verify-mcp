"""Audit two static documents. Neither the optimizer nor supplied SVG code runs here."""
from __future__ import annotations

from functools import reduce
from PIL import Image, ImageChops

from .core import _finish, _issue, _start, difference
from .extra_render import render_extra, version_extra
from .links import _links, _wrong_targets
from .model import SVGError, URL, name, parse, reference
from .render import RenderError, render, version

PRIMARY = ("inkscape", "librsvg")
ALL = PRIMARY + ("resvg", "chromium")
_IDREFS = {"aria-labelledby", "aria-describedby", "aria-controls", "aria-owns",
           "aria-activedescendant", "aria-flowto", "aria-details", "aria-errormessage"}


def _semantics(doc):
    """Compare ordered editing and accessibility hooks, including their owners."""
    labels, attributes, links, text_runs, classes = [], [], [], [], []
    dangling = set()
    for node in doc.root.iter():
        tag = name(node)
        key = node.get("id")
        if tag in {"title", "desc", "metadata"}:
            parent = node.getparent()
            labels.append((tag, parent.get("id"), name(parent), "".join(node.itertext())))
        if tag in {"text", "tspan", "textPath"}:
            text_runs.append((tag, key, node.text, tuple(c.tail for c in node)))
        if "class" in node.attrib:
            classes.append((tag, key, node.get("class")))
        for attr, value in sorted(node.attrib.items()):
            if attr.startswith(("aria-", "data-")) or attr in {"role", "tabindex", "lang", "{http://www.w3.org/XML/1998/namespace}lang"}:
                attributes.append((tag, key, attr, value))
                if attr in _IDREFS:
                    dangling.update(set(value.split()) - doc.ids.keys())
            elif attr.endswith("href") and reference(node):
                links.append((tag, key, "href", reference(node)))
            elif "url" in value.lower():
                links.extend((tag, key, attr, target) for target in URL.findall(value))
        if tag == "style":
            links.extend((tag, key, "style", target) for target in URL.findall(node.text or ""))
    return {"labels": labels, "attributes": attributes, "links": links,
            "text_runs": text_runs, "classes": classes}, sorted(dangling)


def _compare_structure(a, b, result):
    checks = {}
    first, missing_before = _semantics(a)
    last, missing_after = _semantics(b)
    lost = sorted(a.ids.keys() - b.ids.keys())
    retagged = sorted(k for k in a.ids.keys() & b.ids.keys() if a.ids[k].tag != b.ids[k].tag)
    result.update(lost_ids=lost[:50], lost_id_count=len(lost), retagged_ids=retagged[:50],
                  broken_aria_before=missing_before[:50], broken_aria_after=missing_after[:50])
    checks["page"] = a.size == b.size and a.viewport == b.viewport
    checks["native_text"] = a.texts() == b.texts()
    checks["ids"] = not lost and not retagged
    checks["id_order"] = [k for k in a.ids if k in b.ids] == [k for k in b.ids if k in a.ids]
    checks["target_types"] = not (_wrong_targets(a, _links(a)) or _wrong_targets(b, _links(b)))
    checks["aria_targets"] = not missing_before and not missing_after
    checks.update({k: first[k] == last[k] for k in first})
    result["structural_checks"] = checks
    for key, passed in checks.items():
        if not passed:
            _issue(result, {
                "page": "Page size, viewBox or aspect policy changed.",
                "native_text": "Native text content or order changed.",
                "ids": "Source IDs disappeared or changed element type.",
                "id_order": "The order of retained IDs changed.",
                "target_types": "A local URL points to the wrong kind of element.",
                "aria_targets": "An ARIA target is missing.",
                "labels": "Title, description or metadata changed.",
                "attributes": "Accessibility, language or data attributes changed.",
                "links": "Local reference bindings changed.",
                "text_runs": "Native text run structure changed.",
                "classes": "Class hooks changed.",
            }[key], "needs_review")


def _white(image):
    rgb = Image.new("RGB", image.size, "white")
    rgb.paste(image, mask=image.getchannel("A"))
    return rgb


def run_optimization(before: bytes, after: bytes, *, four=False, out=None):
    """Compare each renderer to itself at the source page size, including alpha."""
    if type(four) is not bool:
        raise ValueError("four must be a boolean.")
    engines = ALL if four else PRIMARY
    result = _start("optimization", "Static text, IDs, classes, references and accessibility hooks. "
                    "Exact same-engine RGBA at the original size. External consumers are unknown.")
    result["required_engines"] = list(engines)
    images = {}
    for side, data in (("input", before), ("output", after)):
        try:
            doc = parse(data)
            result[side] = doc.summary()
            if side == "input":
                a = doc
            else:
                b = doc
        except SVGError as exc:
            _issue(result, f"{side}: {exc}")
    if result["status"] == "failed":
        return _finish(result, out, images, None)
    _compare_structure(a, b, result)
    for engine in engines:
        try:
            rasterize, identify = (render, version) if engine in PRIMARY else (render_extra, version_extra)
            x = rasterize(before, *a.size, engine)
            y = rasterize(after, *a.size, engine)
            preview = out is not None and engine == "inkscape"
            stats, diff = difference(x, y, preview=preview)
            delta = reduce(ImageChops.lighter, ImageChops.difference(_white(x), _white(y)).split())
            stats.update(version=identify(engine), over_16=sum(delta.histogram()[17:]),
                         max_rgb_delta=delta.getextrema()[1])
            result["engines"][engine] = stats
            if preview:
                images = dict(before=x, after=y, diff=diff)
            if stats["changed"]:
                _issue(result, f"{engine}: {stats['changed']} changed RGBA pixels.", "needs_review")
        except RenderError as exc:
            result["engines"][engine] = dict(error=str(exc))
            _issue(result, f"{engine}: {exc}", "needs_review")
    return _finish(result, out, images, None)
