"""Suggest a solid paint for an editable SVG shape from registered RGB pixels.

The matching color in a box is only a hypothesis about paint ownership. These
proposals must be rendered again and checked before any result is released.
"""
from __future__ import annotations

import math
import re

import numpy as np
from PIL import ImageColor

from .model import SHAPES, SVG, URL, name, parse, reference
from .targets import _paint, _property


def _color(value):
    # Only opaque solid colors. RGB channels and named SVG colors can be
    # resolved locally. Exclude paint servers, context colors and CSS functions.
    if not re.fullmatch(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?|[a-zA-Z]+|rgb\([0-9, %]+\)", value):
        return None
    try:
        c = ImageColor.getrgb(value)
    except ValueError:
        return None
    return c if len(c) == 3 and all(0 <= v <= 255 for v in c) else None


def _opaque(node, prop):
    value = (_property(node, prop)[0] or "1").strip()
    try:
        return float(value.removesuffix("%")) == (100 if value.endswith("%") else 1)
    except ValueError:
        return False


def _eligible(node, referenced):
    if name(node) not in SHAPES or len(node):
        return False
    for ancestor in (node, *node.iterancestors()):
        if ancestor.get("id") in referenced or name(ancestor) in {
                "defs", "pattern", "marker", "filter", "clipPath", "mask", "symbol"}:
            return False
        if not _opaque(ancestor, "opacity"):
            return False
        for prop in ("mask", "filter", "mix-blend-mode"):
            if _property(ancestor, prop)[0] not in (None, "none", "normal"):
                return False
    return True


def _estimate(source, goal, old):
    # Use only pixels carrying the current paint exactly. Do not sample the
    # white page through the bounds of a circle or use antialiased fringes as
    # color evidence. Prefer the interior for broad areas.
    mask = (source[..., 0] == old[0]) & (source[..., 1] == old[1]) & (source[..., 2] == old[2])
    n = int(mask.sum())
    if n < 8 or n * 200 < mask.size or n == mask.size:
        return None
    support = mask[1:-1, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:]
    support &= mask[:-2, 1:-1] & mask[2:, 1:-1]
    if support.sum() >= max(8, n // 4):
        interior = goal[1:-1, 1:-1][support]
    else:
        interior = goal[mask]
    # The per-channel median minimizes absolute error. Disregard small shifts
    # consistent with compression or color rounding.
    new = np.rint(np.median(interior, axis=0)).astype(np.int16)
    if np.abs(new - old).max() < 5:
        return None
    samples = goal[mask].astype(np.int16)
    distances = np.abs(samples - np.asarray(old, dtype=np.int16))
    prior = distances.sum(axis=1)
    if np.any(prior == 0):
        return None
    diff = np.abs(samples - new).sum(axis=1)
    gain = int(prior.sum() - diff.sum())
    # Avoid recoloring a mixed patch or a geometrically misregistered edge.
    if gain < 80 or gain < 0.18 * prior.sum() or np.count_nonzero(diff < prior) < 0.7 * n:
        return None
    # A full correction may damage an already close pixel. The best
    # constrained absolute-error fit is the median clipped to the common
    # feasible interval for all such pixels. Actual rendered edges and
    # overlaps are still checked by the delivery guard.
    close = samples[distances.max(axis=1) <= 8]
    if close.size:
        new = np.clip(new, close.max(axis=0) - 16, close.min(axis=0) + 16)
        diff = np.abs(samples - new).sum(axis=1)
        gain = int(prior.sum() - diff.sum())
        if gain < max(80, n * 2) or np.count_nonzero(diff < prior) < 0.7 * n:
            return None
    # A nearby plain background is not evidence that the shape itself needs to
    # be painted out. Require contrast across its observed boundary.
    surround = np.zeros_like(mask)
    surround[1:] |= mask[:-1]
    surround[:-1] |= mask[1:]
    surround[:, 1:] |= mask[:, :-1]
    surround[:, :-1] |= mask[:, 1:]
    surround &= ~mask
    if np.median(np.abs(goal[surround] - new).sum(axis=1)) < 12:
        return None
    return ("#%02x%02x%02x" % tuple(new), float(gain))


def propose(data: bytes, ref, before, targets: list[dict], *, limit: int = 50) -> list[dict]:
    """Return ranked local overrides. Never change a shared declaration."""
    if limit <= 0:
        return []
    doc = parse(data)
    if ref.mode != "RGB" or before.mode != "RGB" or ref.size != doc.size or before.size != doc.size:
        raise ValueError("Paint estimation requires registered RGB page renders.")
    if doc.root.find(".//" + SVG + "style") is not None:
        return []
    nodes = list(doc.root.iter())
    locked = {reference(e)[1:] for e in nodes if reference(e)}
    locked.update(m[1][1:] for n in nodes for value in n.attrib.values() for m in URL.finditer(value))
    w, h = doc.size
    src, dest = np.asarray(before), np.asarray(ref)
    proposals = []
    # Limit work on highly overlapping or repeated artwork. Each proposal is
    # sampled deterministically at full resolution for small shapes.
    budget = 24_000_000
    for obj in targets:
        i = obj["index"]
        node = nodes[i]
        if not _eligible(node, locked):
            continue
        x0, y0, x1, y1 = obj["box"]
        width, height = x1 - x0, y1 - y0
        area = width * height
        if min(width, height) < 3 or area * 3 > w * h:
            continue
        step = max(1, math.ceil(math.sqrt(area / 160_000)))
        patch = src[y0:y1:step, x0:x1:step]
        reference_patch = dest[y0:y1:step, x0:x1:step]
        for attr in ("fill", "stroke"):
            if attr == "fill" and name(node) == "line":
                continue
            if not all(_opaque(a, attr + "-opacity") for a in (node, *node.iterancestors())):
                continue
            value, kind = _paint(node, attr)
            color = _color(value)
            if color is None or kind == "style" or _property(node, attr)[1] == "style":
                continue
            budget -= patch.size // 3
            if budget < 0:
                break
            suggestion = _estimate(patch, reference_patch, color)
            if suggestion:
                replacement, gain = suggestion
                proposals.append(dict(index=i, id=obj["id"], box=list(obj["box"]), attr=attr,
                                      value=replacement, score=gain*step*step,
                                      reason="Visible solid paint differs from the local reference median."))
        if budget < 0:
            break
    return sorted(proposals, key=lambda p: -p["score"])[:limit]
