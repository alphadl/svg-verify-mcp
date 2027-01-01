"""Exercise new values on a disposable copy of every accepted repair."""
from __future__ import annotations

from lxml import etree as ET
from PIL import ImageChops

from . import guard
from .model import SVGError, parse, sha
from .render import render


def _trial(edit):
    """Change the same attribute again, without simply restoring the input."""
    value = edit["value"]
    if edit["attr"] == "insert":
        # The geometry already exists in the repaired copy. Exercise its stroke.
        return _trial(dict(edit, attr="stroke", old=None, value=value["stroke"]))
    if edit.get("kind") == "tspan":
        trial = f'{(float(edit["old"])+float(value))/2:.12g}'
        if float(trial) in (float(value), float(edit["old"])):
            raise SVGError("The row shift is too small for an independent trial.")
    elif edit["attr"] == "transform":
        # Change the leading displacement only. Preserve any existing
        # transform list and stay between the original and repaired positions.
        step = guard._STEP.match(value)
        if not step:
            raise SVGError("Cannot isolate a translation for the follow-up edit.")
        x, y = (float(v) / 2 for v in step.groups())
        trial = f"translate({x:.10g} {y:.10g})" + value[step.end():]
    else:
        # Toggle the high bit of each channel for a visible, deterministic test.
        color = int(value[1:], 16)
        trial = f"#{color ^ 0x808080:06x}"
        if trial == (edit["old"] or "").lower():
            trial = f"#{color ^ 0xc0c0c0:06x}"
    return dict(edit, old=value, value=trial)


def verify_followup(candidate, edits, staged, text_mask):
    """Probe disjoint regions together. No probe bytes reach the deliverable."""
    changes = [_trial(edit) for edit in edits]
    trial = guard.patch(candidate, changes)
    restored = guard.patch(trial, changes, reverse=True)
    if ET.tostring(parse(restored).root) != ET.tostring(parse(candidate).root):
        raise SVGError("The follow-up edit did not restore the repaired SVG.")
    mask = guard.mask_for(text_mask.size, [e["box"] for e in changes])
    counts = {}
    for engine, before in staged.items():
        frame = render(trial, *before.size, engine)
        delta = guard._delta(before, frame)
        if (ImageChops.subtract(delta, mask).getbbox()
                or ImageChops.multiply(delta, text_mask).getbbox()):
            raise SVGError(f"{engine}: follow-up edit escaped the boxes or touched text.")
        counts[engine] = [
            sum(delta.crop(e["box"]).histogram()[1:]) for e in changes
        ]
        if not all(counts[engine]):
            raise SVGError(f"{engine}: follow-up edit had no visible effect in a repaired box.")
    return dict(sha256=sha(trial), values=[e["value"] for e in changes],
                changed_per_box=counts, outside=0, text_touched=False, restored=True)
