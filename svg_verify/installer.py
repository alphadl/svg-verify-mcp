"""Project-local MCP configuration and an isolated startup check."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from . import __version__
from .render import RenderError, version

CLIENTS = {
    "codex": ".codex/config.toml",
    "claude": ".mcp.json",
    "cursor": ".cursor/mcp.json",
    "vscode": ".vscode/mcp.json",
}
BOLTS = Path(__file__).with_name("bolts.svg")
TOOLS = {"svg_visibility", "svg_repair_links", "svg_verify_optimization", "svg_compare", "svg_diagnose", "svg_repair", "svg_deliver", "svg_edit", "svg_check", "svg_targets", "svg_test_editability",
         "svg_verify_edit", "svg_verify_export"}


def workspace_dir(workspace=None, *, create=False):
    """Only the implicit default may be created or seeded with a sample."""
    if workspace is not None:
        folder = Path(workspace).expanduser()
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError("Choose an existing SVG directory, not a symlink.")
        folder = folder.resolve(strict=True)
        if folder == folder.parent or folder == Path.home().resolve():
            raise ValueError("Use a dedicated directory rather than home or a drive root.")
        return folder

    home = Path.home().resolve(strict=True)
    folder = home / "svg-verify-workspace"
    if folder.is_symlink() or folder.resolve() != folder or (folder.exists() and not folder.is_dir()):
        raise ValueError("Unsafe default workspace. Supply --workspace with an SVG directory.")
    if create:
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.is_symlink() or folder.resolve() != folder:
            raise ValueError("Default workspace may not be a symlink.")
        sample = folder / "bolts.svg"
        if not sample.exists() and not sample.is_symlink():
            try:
                with sample.open("xb") as f:
                    f.write(BOLTS.read_bytes())
            except FileExistsError:
                pass
    return folder


def _fragment(client, workspace, launcher):
    command = "svg-verify-mcp"
    args = []
    if launcher == "uvx":
        command = "uvx"
        args.extend(["--from", f"svg-verify-mcp=={__version__}", "svg-verify-mcp"])
    if workspace is not None:
        path = str(workspace_dir(workspace))
        if any(c in path for c in ("\n", "\r", "\x00", "${")):
            raise ValueError("Workspace path may not contain substitutions or line breaks.")
        args.extend(["--workspace", path])
    if client == "codex":
        return (f'[mcp_servers.svg-verify]\ncommand = "{command}"\n'
                f'args = {json.dumps(args, ensure_ascii=False)}\n')
    entry = {"command": command, "args": args}
    if client == "vscode":
        entry["type"] = "stdio"
    key = "servers" if client == "vscode" else "mcpServers"
    return json.dumps({key: {"svg-verify": entry}}, indent=2, ensure_ascii=False) + "\n"


async def _probe(folder, cross):
    """Start the current package over stdio without calling any installed client."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "svg_verify.server", "--workspace", str(folder)],
        cwd=str(Path(__file__).resolve().parent.parent),
    )
    async with stdio_client(server) as (reader, writer):
        async with ClientSession(reader, writer, read_timeout_seconds=timedelta(seconds=60)) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            if names != TOOLS:
                raise RuntimeError("Unexpected MCP tool list.")
            call = await session.call_tool("svg_test_editability", {
                "path": "bolts.svg", "target": "target", "op": "fill",
                "from_color": "#ad7d44", "value": "#0568ff", "box": [226, 46, 254, 74],
                "cross": cross,
            })
            if call.isError:
                raise RuntimeError("MCP edit probe failed.")
            result = getattr(call, "structuredContent", None) or json.loads(call.content[0].text)
            result = result.get("result", result)
            return sorted(names), result


def doctor(cross=False):
    """Verify installed dependencies and a real MCP edit using disposable files."""
    report = {"status": "needs_review", "version": __version__, "python": sys.version.split()[0],
              "uvx_available": bool(shutil.which("uvx")), "versions": {}}
    try:
        for engine in (("inkscape", "librsvg") if cross else ("inkscape",)):
            report["versions"][engine] = version(engine)
        with TemporaryDirectory(prefix="svg-verify-doctor-") as tmp:
            folder = Path(tmp)
            shutil.copyfile(BOLTS, folder / "bolts.svg")
            names, result = asyncio.run(asyncio.wait_for(_probe(folder, cross), timeout=90))
        report.update(tools=names, engines=result["engines"], reasons=result["reasons"])
        if (result["status"] == "ready" and result["export_verified"] is True
                and set(result["engines"]) == set(report["versions"])
                and all(stats["inside"] > 0 and stats["outside"] == 0
                        for stats in result["engines"].values())):
            report["status"] = "ready"
        elif not report["reasons"]:
            report["reasons"] = ["The saved probe could not be verified."]
    except RenderError as exc:
        report["reasons"] = [str(exc)]
    except Exception as exc:
        # MCP and AnyIO may wrap startup failures in nested exception groups.
        report["reasons"] = [f"Local MCP startup or edit failed ({type(exc).__name__}): {exc}"]
    return report


def setup(client, *, workspace=None, dry_run=False, launcher="uvx"):
    """Create a fresh project config. Existing files are never rewritten."""
    project = Path.cwd().resolve()
    if project == project.parent or project == Path.home().resolve():
        raise ValueError("Run setup in a project directory below the home or drive root.")
    target = project / CLIENTS[client]
    if target.is_symlink() or target.parent.is_symlink() or target.resolve() != target:
        raise ValueError("Refusing a linked configuration path.")
    body = _fragment(client, workspace, launcher)
    report = dict(status="ready", client=client, config_path=str(target),
                  workspace=str(workspace_dir(workspace)), dry_run=dry_run, written=False,
                  configuration=body)
    if target.exists():
        if target.is_file() and target.stat().st_size <= 65536 and target.read_bytes() == body.encode():
            report["message"] = "Configuration already present."
        else:
            report.update(status="needs_review", reasons=[
                "Existing configuration left unchanged. Merge the displayed server entry manually."
            ])
        return report
    if dry_run:
        return report
    executable = "uvx" if launcher == "uvx" else "svg-verify-mcp"
    if not shutil.which(executable):
        report.update(status="needs_review", reasons=[f"Install {executable} and add it to PATH first."])
        return report
    report["doctor"] = doctor()
    if report["doctor"]["status"] != "ready":
        report.update(status="needs_review", reasons=["Fix the doctor findings before setup."])
        return report
    target.parent.mkdir(mode=0o700, exist_ok=True)
    if target.parent.is_symlink() or target.parent.resolve() != target.parent:
        raise ValueError("Refusing a linked configuration folder.")
    with target.open("xb") as stream:
        stream.write(body.encode())
    report.update(written=True, message="Review the server in your client, then start a new session.")
    return report
