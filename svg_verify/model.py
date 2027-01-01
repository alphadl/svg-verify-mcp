"""A conservative allowlist for local, static SVG. This is not a sanitizer."""
from __future__ import annotations

import copy
import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path

from lxml import etree as ET

SVG = "{http://www.w3.org/2000/svg}"
XLINK = "{http://www.w3.org/1999/xlink}href"
MAX = 8 * 1024 * 1024
SHAPES = {"path", "rect", "ellipse", "circle", "polygon", "polyline", "line"}
TAGS = SHAPES | set("""
svg g title desc metadata defs text tspan textPath use symbol switch style
linearGradient radialGradient stop clipPath mask marker pattern filter
feGaussianBlur feOffset feColorMatrix feComposite feMerge feMergeNode feFlood
feBlend feDropShadow feTurbulence feDisplacementMap feMorphology
""".split())
URL = re.compile(r"""url\(\s*['"]?(#[\w.:-]+)['"]?\s*\)""", re.I)
HEX = re.compile(r"#[0-9a-fA-F]{6}")
ID = re.compile(r"[\w.:-]+")
NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"


class SVGError(ValueError):
    """The input is invalid or outside the supported static profile."""


def read_svg(path):
    path = Path(path)
    if path.suffix.lower() != ".svg" or not path.is_file():
        raise SVGError("Expected a local regular .svg file.")
    with path.open("rb") as f:
        data = f.read(MAX + 1)
    if len(data) > MAX:
        raise SVGError("SVG exceeds 8 MiB.")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def name(node):
    return ET.QName(node).localname


def reference(node):
    return node.get("href", node.get(XLINK))


def _size(root):
    vb = root.get("viewBox")
    if vb is not None:
        parts = re.split(r"[\s,]+", vb.strip())
        if len(parts) != 4 or not all(re.fullmatch(NUMBER, x) for x in parts):
            raise SVGError("Invalid viewBox.")
        viewport = tuple(map(float, parts))
        if not all(map(math.isfinite, viewport)) or min(viewport[2:]) <= 0:
            raise SVGError("Invalid viewBox bounds.")
    else:
        viewport = None
    lengths = []
    for i, key in enumerate(("width", "height")):
        raw = root.get(key)
        if raw is None and viewport:
            length = viewport[2+i]
        elif raw and (m := re.fullmatch(f"({NUMBER})(px|pt|in|mm|cm|pc)?", raw.strip())):
            units = {None: 1, "px": 1, "pt": 96/72, "in": 96, "mm": 96/25.4, "cm": 96/2.54, "pc": 16}
            length = float(m[1]) * units[m[2]]
        else:
            raise SVGError("Set an absolute width and height or a viewBox.")
        if not 0 < length <= 8192:
            raise SVGError("Page dimensions must be positive and at most 8192 px.")
        lengths.append(length)
    size = tuple(max(1, round(v)) for v in lengths)
    if math.prod(size) > 16777216:
        raise SVGError("Page exceeds 16 megapixels.")
    return size, (tuple(lengths), viewport, root.get("preserveAspectRatio", "xMidYMid meet"))


@dataclass
class Document:
    data: bytes
    root: ET._Element
    ids: dict
    size: tuple
    viewport: tuple

    def texts(self):
        return ["".join(t.itertext()) for t in self.root.iter(SVG+"text")]

    def summary(self):
        return dict(sha256=sha(self.data), size=list(self.size), ids=len(self.ids),
                    text_elements=len(self.texts()), uses=sum(1 for _ in self.root.iter(SVG+"use")),
                    elements=sum(1 for _ in self.root.iter()))


def parse(data: bytes) -> Document:
    return _parse(data)


def _parse(data: bytes, *, link_issues=None) -> Document:
    """For the link audit only, collect duplicate and missing IDs.

    Keep every other profile check. Callers must withhold unresolved files and
    reject ambiguous use targets before rendering a source with duplicate IDs.
    """
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX:
        raise SVGError("Expected nonempty SVG bytes up to 8 MiB.")
    if b'\x00' in data or re.search(br'<!\s*(DOCTYPE|ENTITY)|<\?(?!xml\s)', data, re.I):
        raise SVGError("Only static UTF-8 SVG without DTDs or processing instructions is supported.")
    try:
        data.decode("utf-8-sig")
        parser = ET.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                              huge_tree=False, remove_comments=True, encoding="UTF-8")
        root = ET.fromstring(data, parser=parser)
    except (ET.XMLSyntaxError, UnicodeError) as exc:
        raise SVGError(f"Invalid SVG XML: {exc}") from exc
    if root.tag != SVG+"svg" or root.getroottree().docinfo.doctype:
        raise SVGError("Expected an SVG root in the SVG namespace without DTD.")
    if data.lstrip(b'\xef\xbb\xbf').startswith(b'<?xml'):
        decl = data.split(b'?>',1)[0]
        if b'encoding' in decl and not re.search(br"""encoding\s*=\s*['"]utf-8['"]""", decl, re.I):
            raise SVGError("Expected UTF-8.")
    size, viewport = _size(root)
    ids, refs = {}, set()
    for idx, el in enumerate(root.iter()):
        if idx >= 50000:
            raise SVGError("Too many elements.")
        tag = name(el)
        if el.tag != SVG+tag or tag not in TAGS:
            raise SVGError(f"Unsupported static element: {tag}")
        if tag == "metadata" and (len(el) or el.getparent() is not root):
            raise SVGError("Only top-level, plain text metadata is supported.")
        if "id" in el.attrib:
            key = el.get("id")
            if not ID.fullmatch(key) or (key in ids and link_issues is None):
                raise SVGError(f"Invalid or duplicate id: {key[:80]}")
            if key in ids:
                link_issues["duplicates"].add(key)
            else:
                ids[key] = el
        if el.get("href") is not None and el.get(XLINK) is not None:
            raise SVGError("Ambiguous href and xlink:href.")
        ref = reference(el)
        if tag == "use" and not ref:
            raise SVGError("Missing use reference.")
        if ref is not None:
            if not ref.startswith("#") or not ID.fullmatch(ref[1:]):
                raise SVGError("Only local fragment references are supported.")
            refs.add(ref[1:])
        for attr in el.attrib:
            k = ET.QName(attr).localname.lower()
            if k.startswith("on") or k in {"base","src","data","poster"}:
                raise SVGError(f"Unsupported attribute: {k}")
            if k == "href" and attr not in ("href", XLINK):
                raise SVGError("Unexpected href namespace.")
        values = [v for k, v in el.attrib.items() if not k.startswith(("data-", "aria-"))]
        if tag == "style":
            if len(el):
                raise SVGError("Nested markup in style.")
            values.append(el.text or "")
        for value in values:
            if any(c in value for c in ("\\", "/*", "@")):
                raise SVGError("Unsupported CSS escape, comment or at-rule.")
            if "url" in value.lower():
                refs.update(m[1][1:] for m in URL.finditer(value))
                if re.search(r"url\s*\(", URL.sub("", value), re.I):
                    raise SVGError("Non-local or unsupported CSS URL.")
    if link_issues is not None:
        link_issues["missing"].update(refs - ids.keys())
    elif refs - ids.keys():
        raise SVGError(f"Broken local reference: {sorted(refs - ids.keys())[0][:80]}")
    # Bound transitive <use> expansion, including mutually recursive symbols.
    costs = {}
    def visit(node, stack, depth):
        if depth > 128 or node in stack:
            raise SVGError("Cyclic or excessively deep use tree.")
        if node not in costs:
            stack.add(node)
            cost = 1 + sum(visit(child, stack, depth+1) for child in node)
            if node.tag == SVG+"use":
                target = reference(node)[1:]
                if target in ids:
                    cost += visit(ids[target], stack, depth+1)
            stack.remove(node)
            if cost > 200000:
                raise SVGError("Excessive use expansion.")
            costs[node] = cost
        return costs[node]
    visit(root, set(), 0)
    return Document(data, root, ids, size, viewport)


def _set_color(node, op, value):
    if not HEX.fullmatch(value):
        raise SVGError("Use a six-digit hex color.")
    style = node.get("style", "")
    if re.search(rf"(?:^|;)\s*{op}\s*:", style, re.I):
        raise SVGError("Inline CSS overrides this attribute. Edit the style explicitly.")
    node.set(op,value.lower())


def edit(doc, target, op, value, from_color=None):
    """Return new bytes. A use instance gets a private paint definition."""
    if not isinstance(value, str) or not value or len(value)>4096:
        raise SVGError("Expected a nonempty value of up to 4096 characters.")
    if from_color is not None and (not isinstance(from_color, str) or not HEX.fullmatch(from_color)):
        raise SVGError("Specify a six-digit source color.")
    if not isinstance(target, str) or target not in doc.ids:
        raise SVGError("Target ID not found.")
    node = doc.ids[target]
    if op == "text":
        if node.tag not in [SVG+"text", SVG+"tspan"] or len(node):
            raise SVGError("Select a leaf text or tspan. Outlines are not text.")
        try:
            node.text = value
        except (ValueError, UnicodeError) as exc:
            raise SVGError("Cannot represent replacement as XML text.") from exc
    elif op in ("fill","stroke"):
        if node.tag == SVG+"use":
            source = doc.ids[reference(node)[1:]]
            clone = copy.deepcopy(source)
            # Inkscape adds IDs to every shape in a saved symbol. A subsequent
            # edit can clone these shapes if their labels are not dependencies.
            # Never drop the source labels or guess how to rewrite nested links.
            nested = {e.get("id") for e in clone.iterdescendants() if "id" in e.attrib}
            if nested:
                for el in doc.root.iter():
                    if (el.tag == SVG+"style" or (reference(el) or "")[1:] in nested
                            or any(m[1][1:] in nested for v in el.attrib.values()
                                   for m in URL.finditer(v))):
                        raise SVGError("Nested IDs with styles or references require an explicit edit.")
                for el in clone.iterdescendants():
                    el.attrib.pop("id", None)
            i = 1
            while (new_id := f"svg-verify-{i}") in doc.ids:
                i += 1
            clone.set("id",new_id)
            choices = [e for e in clone.iter() if e.get(op,"").lower() not in ("", "none")
                       and (not from_color or e.get(op).lower()==from_color.lower())]
            if len(choices)!=1:
                raise SVGError("Select exactly one explicit paint with --from-color.")
            _set_color(choices[0],op,value)
            defs = doc.root.find(SVG+"defs")
            if defs is None:
                defs = ET.Element(SVG+"defs")
                doc.root.insert(0,defs)
            defs.append(clone)
            node.set("href" if "href" in node.attrib else XLINK,"#"+new_id)
        else:
            if name(node) not in SHAPES | {"text","tspan"}:
                raise SVGError("Select a leaf shape, text or use element.")
            if from_color and node.get(op,"").lower()!=from_color.lower():
                raise SVGError("Original paint does not match.")
            _set_color(node,op,value)
    else:
        raise SVGError("Supported operations: text, fill, stroke.")
    return ET.tostring(doc.root, encoding="UTF-8")
