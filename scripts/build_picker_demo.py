"""Build a static sample picker and recorded two-renderer price controls.

From the repository root run python -m scripts.build_picker_demo.
"""
import base64
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from svg_verify.picker import page
from svg_verify.targets import prepare
from svg_verify.workflow import edit_bytes


def build():
    root = Path(__file__).resolve().parents[1]
    output = root / "docs" / "pick"
    output.mkdir(parents=True, exist_ok=True)
    data = (root / "examples" / "price.svg").read_bytes()
    _, discovery = prepare(data, cross=True)
    (output / "price.svg").write_bytes(data)
    (output / "index.html").write_text(page(data, discovery, sample=True), encoding="utf-8")
    clipped = data.replace(b'<text id="price"',
        b'<defs><clipPath id="slot"><rect x="15" y="45" width="130" height="80"/></clipPath></defs>'
        b'<g clip-path="url(#slot)"><text id="price"').replace(b'$99</text>', b'$99</text></g>')
    hidden = data.replace(b'</svg>', b'<rect x="93" y="45" width="28" height="78" fill="red"/></svg>')
    cases = {}
    for key, source in [("clear", data), ("clipped", clipped), ("covered", hidden)]:
        with TemporaryDirectory() as temp:
            folder = Path(temp)/"evidence"
            r = edit_bytes(source, 'Replace "$99" with "$1,299"', cross=True,
                           box=[15, 45, 270, 124], out=folder)
            assert r["status"] == ("ready" if key == "clear" else "failed"), r["reasons"]
            assert (folder/"candidate.svg").exists() == (key == "clear")
            assert r["checks"]["reedit"] == ("failed" if key == "clipped" else "ready")
            assert all(e["outside"] == 0 for e in r["engines"].values())
            preview = base64.b64encode((folder/"after.png").read_bytes()).decode("ascii")
            cases[key] = dict(status=r["status"], checks=r["checks"], engines=r["engines"],
                              source_sha256=r["source_sha256"], preview="data:image/png;base64,"+preview)
    (output.parent/"proofs.js").write_text("window.SVG_PROOFS = " + json.dumps(cases) + ";\n", encoding="utf-8")


if __name__ == "__main__":
    build()
