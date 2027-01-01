"""Audit local references. Rename only uniquely typed duplicate ID collisions."""
from __future__ import annotations

from collections import Counter, defaultdict
import re
from xml.parsers import expat

from .core import _finish, _issue, _retention, _start, _structural, difference
from .model import SVG, URL, SVGError, _parse, name, parse, reference, sha
from .render import RenderError, export_plain, render, version

_PAINT = {"linearGradient", "radialGradient", "pattern"}
_TARGETS = {"fill": _PAINT, "stroke": _PAINT, "clip-path": {"clipPath"},
            "mask": {"mask"}, "filter": {"filter"},
            **{k: {"marker"} for k in ("marker", "marker-start", "marker-mid", "marker-end")}}
_ARIA = {"aria-activedescendant", "aria-controls", "aria-describedby", "aria-details",
         "aria-errormessage", "aria-flowto", "aria-labelledby", "aria-owns"}


def _links(doc):
    """Index all consumers. Unknown roles veto any change to that ID."""
    consumers = defaultdict(list)
    for el in doc.root.iter():
        if reference(el):
            consumers[reference(el)[1:]].append("href")
        for attr, value in el.attrib.items():
            if attr in _ARIA:
                for key in value.split():
                    consumers[key].append(attr)
            elif not attr.startswith(("aria-", "data-")):
                for m in URL.finditer(value):
                    consumers[m[1][1:]].append(attr)
        if el.tag == SVG+"style":
            for m in URL.finditer(el.text or ""):
                consumers[m[1][1:]].append("style")
    return consumers


def _wrong_targets(doc, consumers, duplicates=()):
    """Check explicit URL attributes whose specifications constrain target types."""
    return sorted(k for k, roles in consumers.items() if k in doc.ids and k not in duplicates
                  and any(role in _TARGETS and name(doc.ids[k]) not in _TARGETS[role]
                          for role in roles))


def _counts(consumers):
    # Saving as plain SVG may move a presentation attribute into inline CSS.
    return Counter((key, role if role in _ARIA or role == "href" else "url")
                   for key, roles in consumers.items() for role in roles)


def _plan(doc, duplicates, consumers):
    if next(doc.root.iter(SVG+"style"), None) is not None:
        raise SVGError("Stylesheet selectors may depend on duplicate IDs.")
    groups = defaultdict(list)
    for index, el in enumerate(doc.root.iter()):
        if el.get("id") in duplicates:
            groups[el.get("id")].append((index, name(el)))
    if sum(len(group) - 1 for group in groups.values()) > 256:
        raise SVGError("More than 256 ID changes require manual review.")
    edits = []
    reserved = set(doc.ids)
    for key, elements in groups.items():
        roles = set(consumers.get(key, []))
        eligible = [i for i, tag in elements if roles and
                    all(tag in _TARGETS.get(role, ()) for role in roles)]
        if len(eligible) != 1:
            raise SVGError(f"Cannot identify one target for #{key[:80]}. Check the duplicate IDs manually.")
        suffix = 1
        for index, tag in elements:
            if index == eligible[0]:
                continue
            while True:
                new = f"{key[:64]}-svgv-{suffix}"
                suffix += 1
                if new not in reserved:
                    break
            reserved.add(new)
            edits.append(dict(index=index, tag=tag, attr="id", old=key, value=new,
                              retained_index=eligible[0], roles=sorted(roles)))
    return sorted(edits, key=lambda e: e["index"])


# Expat supplies the byte position of each opening tag. Match attributes only
# at token boundaries, including quoted '>' and id-like text in other values.
_TAG = re.compile(br"<[^\s/>]+")
_ATTR = re.compile(br"""\s+([^\s=/>]+)\s*=\s*(["'])(.*?)\2""", re.S)


def _patch(data, edits):
    """Change only ID value bytes, preserving comments, whitespace and quoting."""
    parser = expat.ParserCreate(encoding="UTF-8")
    by_index = {edit["index"]: edit for edit in edits}
    parts, end, index = [], 0, -1

    def start(tag, attrs):
        nonlocal index, end
        index += 1
        edit = by_index.pop(index, None)
        if edit is None:
            return
        if attrs.get("id") != edit["old"]:
            raise SVGError("Source ID changed before repair.")
        token = _TAG.match(data, parser.CurrentByteIndex)
        while token:
            token = _ATTR.match(data, token.end())
            if token and token[1] == b"id":
                parts.extend((data[end:token.start(3)], edit["value"].encode()))
                edit.update(source_offset=token.start(3), original=token[3].decode())
                end = token.end(3)
                return
        raise SVGError("Cannot isolate the original ID attribute.")

    parser.StartElementHandler = start
    # Called only after the static profile has rejected DTDs and entities.
    parser.Parse(data, True)
    if by_index:
        raise SVGError("Cannot recover source element positions.")
    candidate = b"".join([*parts, data[end:]])
    undo, end, delta = [], 0, 0
    for edit in edits:
        offset = edit["candidate_offset"] = edit["source_offset"] + delta
        raw = edit["original"].encode()
        undo.extend((candidate[end:offset], raw))
        end = offset + len(edit["value"].encode())
        delta += (end - offset) - len(raw)
    if b"".join([*undo, candidate[end:]]) != data:
        raise SVGError("Reversing the ID changes did not restore the source bytes.")
    return parse(candidate)


def _verify(doc, edits, result, images, preview):
    candidate = _patch(doc.data, edits)
    result.update(reversible=True, export_verified=False)
    reserved = set(candidate.ids)
    trial_edits = []
    for edit in edits:
        new = edit["value"] + "-probe"
        while new in reserved:
            new += "-x"
        reserved.add(new)
        trial_edits.append(dict(index=edit["index"], old=edit["value"], value=new))
    trial = _patch(candidate.data, trial_edits)
    saved = parse(export_plain(candidate.data))
    _retention(candidate, saved, result)
    if not _structural(candidate, saved, result):
        return
    if any(saved.ids.get(k) is None or saved.ids[k].tag != n.tag for k, n in candidate.ids.items()):
        raise SVGError("A saved ID no longer identifies the same element type.")
    saved_links = _links(saved)
    if (_counts(_links(candidate)) - _counts(saved_links)
            or saved_links.keys() - saved.ids.keys() or _wrong_targets(saved, saved_links)):
        raise SVGError("Export dropped or invalidated local references.")
    for engine in ("inkscape", "librsvg"):
        before = render(doc.data, *doc.size, engine)
        after = render(candidate.data, *doc.size, engine)
        show = preview and engine == "inkscape"
        stats, visual = difference(before, after, preview=show)
        if show:
            images.update(before=before, after=after, diff=visual)
        stats["version"] = version(engine)
        result["engines"][engine] = stats
        for field, other in (("reedit_drift", trial), ("export_drift", saved)):
            stats[field] = difference(after, render(other.data, *doc.size, engine))[0]["changed"]
        for field in ("changed", "reedit_drift", "export_drift"):
            if stats[field]:
                _issue(result, f"{engine}: {field} = {stats[field]} pixels.", "needs_review")
        if not after.getchannel("A").getbbox():
            _issue(result, f"{engine}: fully transparent page.", "needs_review")
    if result["status"] == "ready":
        result.update(outcome="repaired", output=candidate.summary(), export_verified=True,
                      export_sha256=sha(saved.data), probe_sha256=sha(trial.data))
        return candidate.data


def run_links(data: bytes, *, out=None):
    """Return a JSON-ready audit. Write a repair only after exact dual-engine checks."""
    result = _start("links", "Static audit of local IDs, href, URL and ARIA references.")
    result.update(outcome="withheld", edits=[], duplicates=[], missing=[], wrong_targets=[], reversible=None)
    images, saved = {}, None
    if isinstance(data, bytes):
        result["source_sha256"] = sha(data)
    try:
        issues = dict(duplicates=set(), missing=set())
        doc = _parse(data, link_issues=issues)
        result["input"] = doc.summary()
        consumers = _links(doc)
        result.update(duplicates=sorted(issues["duplicates"]),
                      missing=sorted(issues["missing"] | (consumers.keys() - doc.ids.keys())))
        result["wrong_targets"] = _wrong_targets(doc, consumers, issues["duplicates"])
        if result["missing"]:
            _issue(result, f"Missing target #{result['missing'][0][:80]}. No replacement inferred.",
                   "needs_review")
        elif result["wrong_targets"]:
            key = result["wrong_targets"][0]
            _issue(result, f"#{key[:80]} identifies an incompatible target type.", "needs_review")
        elif not result["duplicates"]:
            result["outcome"] = "clean"
        else:
            result["scope"] += (" Duplicate ID repair requires zero pixel changes in Inkscape "
                                "and librsvg after rename, a second rename and plain SVG export.")
            try:
                result["edits"] = _plan(doc, issues["duplicates"], consumers)
                saved = _verify(doc, result["edits"], result, images, out is not None)
            except (SVGError, RenderError, expat.ExpatError) as exc:
                _issue(result, str(exc), "needs_review")
    except SVGError as exc:
        _issue(result, str(exc))
    if result["status"] == "failed":
        result["outcome"] = "failed"
    return _finish(result, out, images, saved)
