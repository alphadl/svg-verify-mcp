"""Property, local render, export and follow-up evidence for one named edit.

The follow-up is a disposable control made on the saved bytes, never the
deliverable. These checks do not perform OCR or establish general readability.
"""
from __future__ import annotations

from functools import reduce
from unicodedata import decimal

from lxml import etree as ET
from PIL import ImageChops

from . import core
from .model import SVG, SVGError, edit, name, parse, sha
from .render import RenderError

_CHECKS = ("requested_content", "locality", "visibility", "reedit", "export")
_ORDER = ("not_tested", "ready", "needs_review", "failed")


def verify_handoff(data: bytes, candidate: bytes, *, target, op, value, box,
                   from_color=None, cross=False, out=None):
    """Verify an externally edited file against the specified change to data."""
    return core.run(data, operation="handoff", candidate=candidate, target=target,
                    op=op, value=value, box=box, from_color=from_color,
                    cross=cross, out=out)


def _result(record, key, verdict="ready", reason=None):
    # A later renderer cannot clear a previous failure.
    checks = record["checks"]
    if _ORDER.index(verdict) > _ORDER.index(checks[key]):
        checks[key] = verdict
    if reason:
        core._issue(record, reason, verdict)


def _alternate(op, value):
    if op != "text":
        return "#{:06x}".format(int(value[1:], 16) ^ 0xffffff)
    # Change only the last digit of a price, even if it has a suffix.
    # For a label use the final non-space character instead.
    i = next((i for i in reversed(range(len(value))) if value[i].isdecimal()), None)
    if i is None:
        i = len(value.rstrip()) - 1
        if i < 0:
            raise SVGError("There is no non-space character to test.")
        other = "I" if value[i] != "I" else "L"
    else:
        digit = decimal(value[i])
        other = chr(ord(value[i]) - digit + (8 if digit != 8 else 9))
    return value[:i] + other + value[i+1:]


def _style(node, extra):
    node.set("style", node.get("style", "").rstrip("; ") + ";" + extra)


def _text_controls(saved, target):
    """Return two controls with the exact saved layout and page transform.

    One suppresses the target. The other isolates its glyphs from neighboring
    objects, ancestor clips and masks. Keep sibling text for layout so text
    anchors and kerning are not reset by removing neighboring characters.
    """
    hidden = parse(saved)
    node = hidden.ids[target]
    # Inkscape ignores opacity/visibility on some inline tspans. Suppressing
    # paints retains their layout, unlike display:none which moves siblings.
    no_paint = "fill:none;stroke:none;fill-opacity:0;stroke-opacity:0"
    _style(node, no_paint)
    alone = parse(saved)
    node = alone.ids[target]
    current = node
    while current is not None:
        for attr in ("clip-path", "mask", "filter"):
            current.attrib.pop(attr, None)
        _style(current, "clip-path:none;mask:none;filter:none")
        parent = current.getparent()
        if parent is not None and parent.tag not in (SVG + "text", SVG + "tspan"):
            for sibling in parent:
                if sibling is current or name(sibling) in (
                    "defs", "style", "title", "desc", "metadata", "symbol",
                    "linearGradient", "radialGradient", "clipPath", "mask",
                    "marker", "pattern", "filter",
                ):
                    continue
                _style(sibling, "display:none")
        current = parent
    # Reapply the same limits to every generated document before rendering.
    def validated(doc):
        return parse(ET.tostring(doc.root, encoding="UTF-8")).data

    isolated = validated(alone)
    sibling_only = None
    if node.tag == SVG + "tspan":
        # Keep neighboring runs (and bare parent text) at their exact positions.
        _style(node, no_paint)
        sibling_only = validated(alone)
    return validated(hidden), isolated, sibling_only


def _ink(record, stats, engine, after, controls):
    hidden, alone, sibling_only = controls
    off = core.render(hidden, *after.size, engine)
    signal = reduce(ImageChops.lighter, ImageChops.difference(after, off).split())
    del off
    alpha = core.render(alone, *after.size, engine).getchannel("A")
    if sibling_only is not None:
        other = core.render(sibling_only, *after.size, engine).getchannel("A")
        alpha = ImageChops.subtract(alpha, other)
    # Avoid interpreting subpixel antialiasing differences as missing letters.
    ink = alpha.point([0]*128 + [255]*128)
    count = ink.histogram()[255]
    silent = ImageChops.multiply(ink, signal.point([255] + [0]*255))
    missing = silent.histogram()[255]
    stats["visibility"] = dict(ink_pixels=count, missing_pixels=missing,
                               missing_bounds=silent.getbbox(), alpha_min=128)
    if not count:
        _result(record, "visibility", "needs_review",
                f"{engine}: isolated text has no solid ink to verify.")
    elif missing:
        _result(record, "visibility", "failed",
                f"{engine}: {missing} text ink pixels make no visible contribution. "
                "Check clipping, masks, overlapping layers and text contrast.")
    elif ImageChops.multiply(ink, signal.point([255]*3 + [0]*253)).getbbox():
        _result(record, "visibility", "needs_review",
                f"{engine}: very low text contrast needs inspection.")
    else:
        _result(record, "visibility")


def _repeat(saved, target, op, value, record):
    """Stage and reopen a second edit made from the first exported bytes."""
    alternate = _alternate(op, value)
    again = parse(edit(parse(saved.data), target, op, alternate, None if op == "text" else value))
    reopened = parse(core.export_plain(again.data))
    if (not core._persisted(again, target, op, alternate)
            or not core._persisted(reopened, target, op, alternate)):
        raise SVGError("The second value did not survive export.")
    if not core._structural(saved, reopened, record):
        raise SVGError("The second edit changed page geometry.")
    evidence = core._start("export", "Second edit")
    core._retention(again, reopened, evidence)
    if evidence["reasons"]:
        raise SVGError("Second edit: " + " ".join(evidence["reasons"]))
    record["reedit_sha256"] = sha(reopened.data)
    return again, reopened, alternate


def _check_repeat(record, stats, engine, after, repeat, expected_retry, op, box):
    staged, reopened, alternate = repeat
    secondary = core.render(reopened.data, *after.size, engine)
    diff = core.difference(after, secondary, box)[0]
    stats.update(reedit_inside=diff["inside"], reedit_outside=diff["outside"])
    drift = core.difference(secondary, core.render(staged.data, *after.size, engine))[0]["changed"]
    stats["reedit_export_drift"] = drift
    if drift:
        _result(record, "reedit", "failed", f"{engine}: second edit drifted during export.")
    if not diff["inside"]:
        _result(record, "reedit", "failed",
                f"{engine}: editing the saved target again caused no visible in-box change.")
        if op == "text":
            _result(record, "visibility", "failed",
                    f"{engine}: changing a character produced no visible response in the box.")
    if diff["outside"]:
        _result(record, "reedit", "failed",
                f"{engine}: second edit changed {diff['outside']} pixels outside the approved box.")
    if op != "text":
        stats["reedit_paint_pixels"] = core._paint_evidence(after, secondary, box, alternate)
        if not stats["reedit_paint_pixels"]:
            _result(record, "reedit", "needs_review",
                    f"{engine}: could not confirm the second paint in changed pixels.")
    if expected_retry is not None:
        expected = core.render(expected_retry.data, *after.size, engine)
        mismatch = core.difference(expected, secondary)[0]["changed"]
        stats["reedit_expected_mismatch"] = mismatch
        if mismatch:
            _result(record, "reedit", "failed",
                    f"{engine}: the saved target no longer responds like the source object.")
    _result(record, "reedit")


def _text_bounds(record, saved, target):
    boxes = core.query_boxes(saved.data)
    bounds = boxes.get(target)
    if not bounds:
        _result(record, "visibility", "needs_review", "Could not verify the saved text bounds.")
        return
    x, y, width, height = bounds
    record["text_bounds_xywh"] = list(bounds)
    page_width, page_height = saved.viewport[0]
    if x < 0 or y < 0 or x + width > page_width or y + height > page_height:
        _result(record, "visibility", "failed", "Edited text extends outside the page.")
    elif width <= 0 or height <= 0:
        _result(record, "visibility", "needs_review", "Edited text has no measurable bounds.")

    # The new text can paint over another label while every one of its own
    # glyphs is visible. A bounding-box intersection warrants manual review.
    node = saved.ids[target]
    family = set(node.iterancestors()) | {node}
    for label in saved.root.iter(SVG + "text"):
        if label in family or any(name(p) in ("defs", "symbol", "clipPath", "mask", "pattern")
                                  for p in label.iterancestors()):
            continue
        other = boxes.get(label.get("id"))
        if not other:
            continue
        a, b, w, h = other
        if min(x + width, a + w) > max(x, a) and min(y + height, b + h) > max(y, b):
            record["overlapping_label"] = label.get("id")
            _result(record, "visibility", "needs_review",
                    "Another label intersects the edited text bounds. Inspect both labels.")
            break


def _targeted(data, original, target, cross):
    if not isinstance(target, str) or not target:
        raise SVGError("Expected a nonempty target ID.")
    if target in original.ids:
        return original
    if not target.startswith("sv-" + sha(data)[:12] + "-"):
        raise SVGError("Target ID not found.")
    from .targets import prepare
    working, discovery = prepare(data, cross=cross)
    if discovery["status"] != "ready":
        if discovery["status"] == "needs_review":
            raise RenderError("Could not verify target annotations: " + " ".join(discovery["reasons"]))
        raise SVGError("Could not prepare target: " + " ".join(discovery["reasons"]))
    if discovery.get("source_sha256") != sha(data) or discovery.get("working_sha256") != sha(working):
        raise SVGError("Target discovery evidence does not match the supplied bytes.")
    prepared = parse(working)
    if prepared.size != original.size or prepared.viewport != original.viewport:
        raise SVGError("Target preparation changed page geometry.")
    if target not in prepared.ids or not any(row["id"] == target for row in discovery["targets"]):
        raise SVGError("Target ID not found.")
    return prepared


def task(data, *, operation, candidate, box, target, op, value, from_color, cross, out):
    """Check the initial edit, then the behavior of the reopened target."""
    external = operation == "handoff"
    scope = ("Requested content, in-box change, saved export, visible text ink or paint "
             "and a second edit on the reopened target. No OCR or design-intent check.")
    r = core._start(operation, scope)
    r.update(checks=dict.fromkeys(_CHECKS, "not_tested"), export_verified=False)
    images, saved = {}, None
    phase = "requested_content"
    try:
        source = parse(data)
        r.update(input=source.summary(), source_sha256=sha(data))
        box = core._box(box, source.size)
        r["box"] = list(box)
        working = _targeted(data, source, target, cross)
        r.update(target=target, edit=op, working_sha256=sha(working.data))
        expected = parse(edit(parse(working.data), target, op, value, from_color))
        staged = parse(candidate) if external else expected
        if external:
            r.update(supplied_sha256=sha(candidate), expected_sha256=sha(expected.data))
            if not core._structural(source, staged, r):
                raise SVGError("The supplied edit changed the page.")
            if working.ids.keys() - staged.ids.keys():
                raise SVGError("The supplied edit lost original object IDs.")
            if staged.ids[target].tag != working.ids[target].tag:
                raise SVGError("The supplied edit changed the target type.")
            if ([n.text for n in staged.root.iter(SVG + "metadata")]
                    != [n.text for n in working.root.iter(SVG + "metadata")]):
                raise SVGError("The supplied edit changed original plain text metadata.")
            if staged.texts() != expected.texts():
                raise SVGError("Native text differs from the requested result.")
        if not core._persisted(staged, target, op, value):
            raise SVGError("Requested value is absent from the staged target.")
        phase = "export"
        reopened = parse(core.export_plain(staged.data))
        r["output"] = reopened.summary()
        core._retention(staged, reopened, r)
        if not core._structural(source, reopened, r):
            raise SVGError("The saved edit changed page geometry.")
        if not core._persisted(reopened, target, op, value):
            _result(r, "requested_content", "failed", "The requested value did not survive export.")
        if r["reasons"]:
            raise SVGError("The saved export lost required structure or content.")
        saved = reopened.data
        _result(r, "requested_content")
        phase = "visibility"
        controls = None
        if op == "text":
            _text_bounds(r, reopened, target)
            controls = _text_controls(saved, target)
        phase = "reedit"
        retry_reference = repeat = None
        try:
            repeat = _repeat(reopened, target, op, value, r)
            if external:
                retry_reference = parse(edit(parse(expected.data), target, op, repeat[2],
                                             None if op == "text" else value))
        except SVGError as exc:
            _result(r, "reedit", "failed", f"Could not edit the saved target again. {exc}")
        engines = ("inkscape", "librsvg") if cross else ("inkscape",)
        for engine in engines:
            phase = "export"
            before = core.render(data, *source.size, engine)
            after = core.render(saved, *source.size, engine)
            stats, visual = core.difference(before, after, box, out is not None and engine == "inkscape")
            stats["version"] = core.version(engine)
            r["engines"][engine] = stats
            if visual is not None:
                images = dict(before=before, after=after, diff=visual)
            prior = core.render(staged.data, *source.size, engine)
            stats["export_drift"] = core.difference(prior, after)[0]["changed"]
            del prior
            if stats["export_drift"]:
                _result(r, "export", "failed", f"{engine}: staged edit changed during export.")
            if not after.getchannel("A").getbbox():
                _result(r, "export", "needs_review", f"{engine}: output is fully transparent.")
            if external:
                phase = "requested_content"
                baseline = core.render(expected.data, *source.size, engine)
                stats["expected_mismatch"] = core.difference(baseline, after)[0]["changed"]
                del baseline
                if stats["expected_mismatch"]:
                    _result(r, "requested_content", "failed",
                            f"{engine}: supplied edit differs from the requested rendering.")
            if stats["outside"]:
                _result(r, "locality", "failed",
                        f"{engine}: {stats['outside']} pixels changed outside the approved box.")
            if not stats["inside"]:
                _result(r, "locality", "failed",
                        f"{engine}: no visible change inside the approved box.")
            _result(r, "locality")
            phase = "visibility"
            if controls is not None:
                _ink(r, stats, engine, after, controls)
            else:
                stats["paint_pixels"] = core._paint_evidence(before, after, box, value)
                if not stats["paint_pixels"]:
                    _result(r, "visibility", "needs_review",
                            f"{engine}: requested paint not confirmed in changed pixels.")
                else:
                    _result(r, "visibility")
            if repeat is not None:
                phase = "reedit"
                _check_repeat(r, stats, engine, after, repeat, retry_reference, op, box)
        _result(r, "export")
        r["export_verified"] = r["checks"]["export"] == "ready"
    except SVGError as exc:
        _result(r, phase, "failed", str(exc))
    except RenderError as exc:
        _result(r, phase, "needs_review", str(exc))
    r["deliverable"] = r["status"] == "ready" and all(v == "ready" for v in r["checks"].values())
    if r["status"] == "ready" and not r["deliverable"]:
        core._issue(r, "Incomplete evidence for this edit.", "needs_review")
    # Preserve historical probe diagnostics. An external handoff returns only
    # a verified new file, never the submitted or second-edit bytes.
    if external and not r["deliverable"]:
        saved = None
    return core._finish(r, out, images, saved)
