"""Cross-check package identity before publishing. Requires Python 3.11+."""
import argparse
import json
from pathlib import Path
import re
import tarfile
import tomllib
from zipfile import ZipFile


def check(dist=False):
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    name = project["name"]
    version = project["version"]
    pin = f"{name}=={version}"
    server = json.loads(Path("server.json").read_text())
    desktop = json.loads(Path("desktop/manifest.json").read_text())
    assert re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
    assert name == "svg-verify-mcp" and server["name"] == f"io.github.alphadl/{name}"
    assert desktop["version"] == server["version"] == version
    assert f'__version__ = "{version}"' in Path("svg_verify/__init__.py").read_text()
    assert "mcp-name: " + server["name"] in Path("PYPI.md").read_text()
    assert pin == Path("integrations/comfyui/requirements.txt").read_text().strip()
    assert pin in tomllib.loads(Path("desktop/pyproject.toml").read_text())["project"]["dependencies"]
    assert server["packages"] == [{"registryType":"pypi", "identifier":name, "version":version,
                                    "transport":{"type":"stdio"}}]
    if not dist:
        return
    folder = Path("dist")
    base = f"svg_verify_mcp-{version}"
    with ZipFile(folder / f"{base}-py3-none-any.whl") as wheel:
        assert b"mcp-name: io.github.alphadl/svg-verify-mcp" in wheel.read(f"{base}.dist-info/METADATA")
        for file in ["bolts.svg", "repair.py", "reference.py", "moves.py", "recheck.py", "layout.py", "geometry.py", "charts.py", "solver.py", "audit.py", "links.py", "visibility.py", "optimization.py", "extra_render.py", "curves.py", "multiline.py", "matching.py", "appearance.py", "paints.py", "repair_report.py", "guard.py",
                     "picker.html", "workflow.py", "proof.py", "picker.py", "intent.py", "installer.py", "generators.py", "comfyui/__init__.py",
                     "comfyui/install.py", "comfyui/probe-demo.json", "comfyui/baidu-api.json"]:
            assert wheel.read("svg_verify/" + file)
    with tarfile.open(folder / f"{base}.tar.gz") as src:
        for file in ["server.json", "PYPI.md", "integrations/generators/qwen_examples.py",
                     "integrations/install/README.md", "integrations/comfyui/probe-demo.json"]:
            assert src.getmember(f"{base}/{file}").isfile()
    with ZipFile(folder / f"{name}.mcpb") as archive:
        assert json.loads(archive.read("manifest.json")) == desktop
    with ZipFile(folder / "ComfyUI-SVGVerify.zip") as archive:
        assert archive.read("ComfyUI-SVG-Verify/probe-demo.json") == Path(
            "integrations/comfyui/probe-demo.json").read_bytes()
    with ZipFile(folder / "svg-verify-examples.zip") as archive:
        for sample in ["map.svg","map.png","map-fixed.svg","daily.svg","daily.png","daily.json","daily-fixed.svg"]:
            assert archive.read(sample) == (Path("docs/repair") / sample).read_bytes()
        assert archive.read("orders.json") == Path("examples/orders.json").read_bytes()
        assert archive.read("bolts.svg") == Path("svg_verify/bolts.svg").read_bytes()
    print(f"Verified {name} {version} and companion archives")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", action="store_true")
    check(parser.parse_args().dist)
