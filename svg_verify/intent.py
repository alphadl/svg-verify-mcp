"""Constrained, local instructions. Never infer an edit from supplied candidate pixels."""
from __future__ import annotations

from dataclasses import dataclass
import re

from .model import HEX, ID

COLORS = {
    "blue": "#0000ff", "red": "#ff0000", "green": "#00ff00",
    "black": "#000000", "white": "#ffffff", "yellow": "#ffff00",
    "蓝": "#0000ff", "红": "#ff0000", "绿": "#00ff00",
    "黑": "#000000", "白": "#ffffff", "黄": "#ffff00",
}
KINDS = {"rectangle": "rect", "rect": "rect", "circle": "circle",
         "ellipse": "ellipse", "path": "path", "line": "line",
         "text": "text", "instance": "use", "bolt": "use",
         "矩形": "rect", "圆形": "circle", "圆": "circle", "路径": "path",
         "直线": "line", "文字": "text", "螺栓": "use", "实例": "use"}
POSITION = {"leftmost": 0, "rightmost": 1, "topmost": 2, "bottommost": 3,
            "最左边的": 0, "最右边的": 1, "最上方的": 2, "最下方的": 3,
            "最左的": 0, "最右的": 1, "最上面的": 2, "最下面的": 3}


class Clarify(ValueError):
    """An underspecified instruction needs a narrower selection."""

    def __init__(self, message, choices=()):
        super().__init__(message)
        self.choices = [dict(id=x["id"], kind=x["kind"], box=x["box"]) for x in choices[:20]]


@dataclass(frozen=True)
class Intent:
    op: str
    value: str
    selector: str
    old: str | None = None


def _literal(s):
    s = s.strip()
    for left, right in [('"', '"'), ("'", "'"), ("“", "”"), ("「", "」")]:
        if s.startswith(left) and s.endswith(right) and len(s) >= 2:
            if left in s[1:-1] or right in s[1:-1]:
                raise Clarify("Use one quoted value. For embedded quotes use the picker.")
            return s[1:-1]
    # Unquoted text is deliberately limited. Never append a second instruction to a label.
    if not re.fullmatch(r"[\w$¥￥€£%+.,:/-]+", s) or s.endswith(","):
        raise Clarify('Quote the entire text value, e.g. Replace "Old price" with "New price".')
    return s


def _color(s):
    s = s.strip().lower()
    if HEX.fullmatch(s):
        return s
    color = COLORS.get(s.removesuffix("色"))
    if not color:
        raise Clarify("Use #rrggbb, or red, green, blue, black, white or yellow.")
    return color


def parse_request(request: str) -> Intent:
    if not isinstance(request, str) or len(request) > 4096 or any(ord(c) < 32 for c in request):
        raise Clarify("Give one short text, fill or stroke instruction.")
    s = request.strip().removesuffix("。").strip()
    s = re.sub(r"[,，]\s*(?:其他地方不要动|其他不变|其余不变|leave everything else unchanged)$",
               "", s, flags=re.I).strip()
    if s.endswith("."):
        s = s[:-1].strip()
    flags = re.I
    m = re.fullmatch(r"(?:replace|change) +(.+?) +(?:with|to) +(.+)", s, flags)
    if m and (m[1].startswith(('"', "'", '“', '「', '$','¥','€','£')) or s.lower().startswith("replace ")):
        return Intent("text", _literal(m[2]), "", _literal(m[1]))
    m = re.fullmatch(r"(?:set|change) +(text|fill|stroke) +(?:of +)?(.+?)(?: +from +(.+?))? +to +(.+)", s, flags)
    if m:
        op = m[1].lower()
        convert = _literal if op == "text" else _color
        return Intent(op, convert(m[4]), m[2].strip(), convert(m[3]) if m[3] else None)
    m = re.fullmatch(r"(?:recolor|paint|turn|make) +(?:the +)?(.+?)(?: +from +(\S+))? +(?:to +)?(\S+)", s, flags)
    if m:
        return Intent("fill", _color(m[3]), m[1].strip(), _color(m[2]) if m[2] else None)
    m = re.fullmatch(r"(?:change|set) +(?:the +)?(price|#\S+) +(?:from +(.+?) +)?to +(.+)", s, flags)
    if m:
        return Intent("text", _literal(m[3]), m[1], _literal(m[2]) if m[2] else None)
    m = re.fullmatch(r"(?:请)?(?:只)?(?:把|将)\s*(.+?)\s*(?:改成|改为|换成|替换为|改到)\s*(.+)", s)
    if m:
        sel, _, old = m[1].partition("从")
        sel = sel.strip()
        for word, op in (("描边", "stroke"), ("填充色", "fill"), ("填充", "fill"), ("颜色", "fill")):
            if sel.endswith(word):
                return Intent(op, _color(m[2]), sel[:-len(word)].removesuffix("的").strip(),
                              _color(old) if old else None)
        if sel.startswith(("“", '"', "'", '「', '$','¥','€','£')):
            return Intent("text", _literal(m[2]), "", _literal(sel))
        if sel.startswith(('文字“', '文字"', '文本“', '文本"')):
            return Intent("text", _literal(m[2]), "", _literal(sel[2:]))
        if sel.endswith(("文字","文本")):
            return Intent("text", _literal(m[2]), sel[:-2].removesuffix("的").strip(),
                          _literal(old) if old else None)
        if sel in ("价格","单价","price"):
            return Intent("text", _literal(m[2]), sel, _literal(old) if old else None)
        return Intent("fill", _color(m[2]), sel, _color(old) if old else None)
    raise Clarify('Use Replace "$99" with "$1,299", Set fill of #id to #0568ff, or choose a target.')


def resolve(intent: Intent, targets: list[dict]) -> dict:
    key = intent.selector.strip()
    if key.lower().startswith("the "):
        key = key[4:]
    if intent.op == "text":
        targets = [t for t in targets if t["kind"] in ("text", "tspan")]
    if not key and intent.old is not None:
        rows = [t for t in targets if t["text"] == intent.old]
    elif key.lower() in ("price", "价格", "单价"):
        named = [t for t in targets if t["id"].lower() in ("price", "unit-price", "unit_price")]
        if named:
            rows = named
        else:
            rows = [t for t in targets if re.fullmatch(r"[$¥￥€£]\s*[0-9,.]+", t.get("text") or "")]
    elif key.startswith("#") and ID.fullmatch(key[1:]):
        rows = [t for t in targets if t["id"] == key[1:]]
    else:
        kind = key.lower()
        order = None
        for prefix, direction in POSITION.items():
            if kind.startswith(prefix):
                order, kind = direction, kind[len(prefix):].strip()
                break
        if kind in KINDS:
            rows = [t for t in targets if t["kind"] == KINDS[kind]]
            if kind in ("bolt", "螺栓"):
                rows = [t for t in rows if t.get("reference") == "#bolt"]
            if order is not None and rows:
                axis = order // 2
                def coord(t):
                    return (t["box"][axis] + t["box"][axis + 2]) * (-1 if order % 2 else 1)
                edge = min(map(coord, rows))
                rows = [t for t in rows if coord(t) == edge]
        else:
            rows = [t for t in targets if t["id"] == key]
    if not rows:
        raise Clarify("No visible target matches the instruction. Check the text or choose an object.")
    if len(rows) != 1:
        raise Clarify("Several objects match. Choose one by ID or in the picker.", rows)
    item = rows[0]
    if intent.op == "text" and intent.old is not None and item["text"] != intent.old:
        raise Clarify("The original text does not match the request.", rows)
    return item
