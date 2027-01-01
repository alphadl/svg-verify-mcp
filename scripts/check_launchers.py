"""After installing the wheel and running build_extensions.py, test real MCP launchers."""
import argparse
import asyncio
from datetime import timedelta
from importlib.metadata import distribution
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BUNDLE = Path(__file__).resolve().parents[1] / "dist/svg-verify-mcp.mcpb"
PACKAGE = distribution("svg-verify-mcp")
TOOLS = {"svg_visibility", "svg_repair_links", "svg_verify_optimization", "svg_compare", "svg_diagnose", "svg_repair", "svg_deliver", "svg_edit", "svg_check", "svg_targets", "svg_test_editability", "svg_verify_edit", "svg_verify_export"}


async def probe(name, cwd, command, args, env=None):
    params = StdioServerParameters(command=command, args=args, cwd=str(cwd), env=env)
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=180)) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            if names != TOOLS:
                raise RuntimeError(f"{name}: unexpected tools {names}")
            call = await session.call_tool("svg_test_editability", {
                "path": "bolts.svg", "target": "target", "op": "fill",
                "from_color": "#ad7d44", "value": "#0568ff", "box": [226, 46, 254, 74],
                "cross": True, "out": name,
            })
            if call.isError:
                raise RuntimeError(f"{name}: {call.content}")
            data = getattr(call, "structuredContent", None) or json.loads(call.content[0].text)
            result = data.get("result", data)
            engines = result["engines"]
            if not (result["status"] == "ready" and result["export_verified"] is True
                    and set(engines) == {"inkscape", "librsvg"}
                    and all(e["inside"] > 0 and e["outside"] == e["export_drift"] == 0
                            for e in engines.values())
                    and (cwd / "SVG files" / name / "report.html").is_file()):
                raise RuntimeError(f"{name}: failed bounded edit or export: {result}")
            print(json.dumps({"launcher": name, "tools": sorted(names), "engines": engines}))


async def check(cwd, public):
    workspace = cwd / "SVG files"
    workspace.mkdir()
    shutil.copyfile(PACKAGE.locate_file("svg_verify/bolts.svg"), workspace / "bolts.svg")
    desktop = cwd / "extension"
    with ZipFile(BUNDLE) as archive:
        for member in ("manifest.json", "pyproject.toml", "server.py"):
            archive.extract(member, desktop)
    manifest = json.loads((desktop / "manifest.json").read_text(encoding="utf-8"))
    if manifest["version"] != PACKAGE.version or {t["name"] for t in manifest["tools"]} != TOOLS:
        raise RuntimeError("Desktop bundle and installed wheel disagree.")
    config = manifest["server"]["mcp_config"]
    env = {k: v.replace("${user_config.project_dir}", str(workspace)) for k, v in config["env"].items()}
    env["UV_CACHE_DIR"] = str(cwd / "uv-cache")
    for launcher in (["installed", "uvx"] if public else ["installed"]):
        raw = subprocess.check_output(["svg-verify", "setup", "cursor", "--dry-run",
                                       "--workspace", str(workspace), "--launcher", launcher], cwd=cwd)
        server = json.loads(json.loads(raw)["configuration"])["mcpServers"]["svg-verify"]
        expected = ["svg-verify-mcp"] if launcher == "installed" else [
            "uvx", "--from", f"svg-verify-mcp=={PACKAGE.version}", "svg-verify-mcp"]
        if [server["command"], *server["args"]] != expected + ["--workspace", str(workspace)]:
            raise RuntimeError(f"Unexpected setup command: {server}")
        await probe(launcher, cwd, **server, env={"UV_CACHE_DIR": env["UV_CACHE_DIR"]})
    await probe("desktop", cwd, sys.executable, ["-I", str(desktop / manifest["server"]["entry_point"])], env)
    if public:
        args = [arg.replace("${__dirname}", str(desktop)) for arg in config["args"]]
        await probe("desktop-uv", cwd, config["command"], args, env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public", action="store_true", help="Also fetch the release via uvx and uv run")
    options = parser.parse_args()
    with TemporaryDirectory(prefix="svg-launchers-") as temp:
        asyncio.run(check(Path(temp).resolve(), options.public))
