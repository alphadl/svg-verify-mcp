"""Bundle local integrations with fixed timestamps and explicit file lists."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]


def bundle(path, files):
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, "w") as archive:
        for member, source in sorted(files.items()):
            info = ZipInfo(member)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, source.read_bytes(), compress_type=ZIP_DEFLATED)


def build(out):
    desktop = {f: ROOT / "desktop" / f for f in ["server.py", "manifest.json", "pyproject.toml"]}
    desktop["LICENSE"] = ROOT / "LICENSE"
    bundle(out / "svg-verify-mcp.mcpb", desktop)
    folder = ROOT / "integrations" / "comfyui"
    nodes = {"ComfyUI-SVG-Verify/"+p.name: p for p in folder.iterdir()
             if p.is_file() and p.suffix in {".py",".json",".txt",".md"}}
    assert "ComfyUI-SVG-Verify/__init__.py" in nodes
    nodes["ComfyUI-SVG-Verify/LICENSE"] = ROOT/"LICENSE"
    bundle(out / "ComfyUI-SVGVerify.zip", nodes)
    examples = {p.name: p for p in (ROOT/"examples").iterdir() if p.suffix in (".svg",".png",".json")}
    examples.update({p.name: p for p in (ROOT/"docs"/"repair").iterdir()
                     if p.name in {"map.svg", "map.png", "map-fixed.svg", "daily.svg", "daily.png", "daily.json", "daily-fixed.svg"}})
    bundle(out / "svg-verify-examples.zip", examples)


if __name__ == "__main__":
    build(ROOT / "dist")
