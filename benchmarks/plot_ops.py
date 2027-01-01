"""Replay small CSS-based edits on the Observable Plot fixtures."""
import re

# One-based ordinal of the first blank label, and the value of that log tick.
_TICKS = {"extra-plot-078": (3, "400k"), "extra-plot-152": (3, "3"),
          "extra-plot-166": (7, "0.8"), "extra-plot-193": (3, "3")}
_MARKS = ("bar", "rect", "cell", "dot", "area", "line", "text", "rule", "tick",
          "x-axis label", "y-axis label", "fx-axis label", "fy-axis label")


def _tag(node):
    return node.tag.rsplit("}", 1)[-1]


def _children(node):
    return (c for c in node if isinstance(c.tag, str))


def probes(root, case_id):
    """Use the source alone to pick edits. Prefer marks over axis titles."""
    if case_id in _TICKS:
        n, value = _TICKS[case_id]
        yield f'[aria-label="x-axis tick label"] > text:nth-child({n})', "textContent", value
    groups = {}
    for node in root.iter():
        if label := node.get("aria-label"):
            groups.setdefault(label, []).append(node)
    for label in _MARKS:
        nodes = groups.get(label, [])
        if len(nodes) != 1:
            continue
        node = nodes[0]
        selector = f'[aria-label="{label}"]'
        # Descend into the first facet. Skip marker definitions, counting
        # them in :nth-child just as the browser does.
        while _tag(node) == "g":
            for i, child in enumerate(_children(node), 1):
                if _tag(child) != "marker":
                    selector += " > " + (":first-child" if i == 1 else f":nth-child({i})")
                    node = child
                    break
            else:
                break
        if _tag(node) in {"rect", "circle", "text", "line", "path"}:
            attr = "stroke" if label in {"line", "rule", "tick"} else "fill"
            yield selector, attr, "#e54c2c"
    if "frame" in groups:
        yield 'line[aria-label="frame"]:first-of-type', "stroke", "#e54c2c"


def apply(root, probe):
    """Match just the selectors above. Never mutate an ambiguous target."""
    selector, action, value = probe
    head, *steps = selector.split(" > ")
    label = head.split('"')[1]
    nodes = [n for n in root.iter() if n.get("aria-label") == label]
    if head.startswith("line["):
        nodes = [n for n in nodes if _tag(n) == "line" and
                 not any(p.tag == n.tag for p in n.itersiblings(preceding=True))]
    for step in steps:
        tag, position = step.split(":")
        index = 1 if position == "first-child" else int(re.fullmatch(r"nth-child\((\d+)\)", position)[1])
        nodes = [c for n in nodes for i, c in enumerate(_children(n), 1)
                 if i == index and (not tag or _tag(c) == tag)]
    if len(nodes) == 1:
        node = nodes[0]
        if action == "textContent":
            for child in list(node):
                node.remove(child)
            node.text = value
        else:
            node.set(action, value)
    return len(nodes)
