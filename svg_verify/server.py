"""Read local SVGs and write new review folders in a dedicated workspace."""
import argparse
from pathlib import Path
from typing import Literal
from mcp.server.fastmcp import FastMCP
from pydantic import StrictBool, StrictFloat, StrictInt
from . import core, targets, repair, audit
from .installer import workspace_dir
from .picker import svg_pick
from .workflow import svg_edit as edit_file, load_plan


class VerifyServer(FastMCP):
    async def call_tool(self, name, arguments):
        # FastMCP may silently drop misspelled options such as "protected".
        # Check the advertised schema before any path or write is attempted.
        if name in {"svg_visibility", "svg_repair_links", "svg_verify_optimization", "svg_compare", "svg_diagnose", "svg_repair", "svg_deliver"}:
            schema = next(t.inputSchema for t in await self.list_tools() if t.name == name)
            unknown = set(arguments or {}) - set(schema["properties"])
            if unknown:
                raise ValueError("Unknown parameter(s) for " + name + ": " + ", ".join(sorted(unknown)))
        return await super().call_tool(name, arguments)


def make_server(workspace):
    base=Path(workspace).resolve(strict=True)
    if not base.is_dir():
        raise ValueError("Workspace must be a directory.")
    # Some MCP 1.x versions defer resolving Settings.lifespan until first use.
    # Resolve the SDK's forward references before pydantic-settings reads them.
    try:
        from mcp.server.fastmcp.server import Settings
    except ImportError:
        pass
    else:
        if not Settings.__pydantic_complete__:
            Settings.model_rebuild(raise_errors=False)
    app=VerifyServer("SVG Verify MCP")

    def resolve(path: str, output=False):
        raw=Path(path)
        if raw.is_absolute() or ".." in raw.parts or not raw.parts:
            raise ValueError("Use a relative path inside the workspace.")
        current=base
        for part in raw.parts:
            current=current/part
            if current.is_symlink():
                raise ValueError("Symlinks are not accepted.")
        resolved=current.resolve()
        if not resolved.is_relative_to(base):
            raise ValueError("Path leaves the workspace.")
        if output and resolved.exists():
            raise ValueError("Choose a new report folder.")
        return resolved

    def folder(out):
        return resolve(out,True) if out is not None else None

    @app.tool()
    def svg_check(path:str) -> dict:
        """Check static XML, IDs, references and page size only. No render or edit."""
        return core.svg_check(resolve(path))

    @app.tool()
    def svg_targets(path:str, limit:int=100, offset:int=0, cross:bool=False,
                    out:str|None=None, lang:Literal["en","zh"]="en") -> dict:
        """Discover visible candidates, including anonymous IDs tied to this file.
        With out, save a local clickable index.html for all objects instead of a list.
        Bounding boxes are hints. Confirm the object before editing."""
        if out is not None:
            return svg_pick(resolve(path),folder(out),cross=cross,lang=lang)
        return targets.svg_targets(resolve(path),limit,offset,cross=cross)

    @app.tool()
    def svg_edit(path:str, request:str|None=None, plan:str|None=None, after:str|None=None,
                 box:list[int]|None=None, cross:bool=False, out:str|None=None) -> dict:
        """Start here for one local edit. Give request OR picker plan JSON path.
        Examples: Replace "$99" with "$1,299" or Set fill of #title to #0055cc.
        把价格从 $99 改成 $1,299. Optional after checks an external candidate.
        Resolves targets, verifies visible changes, re-edits and reopens a copy.
        Use out to save a report and only a ready candidate. If ambiguous ask the
        user to choose. Never widen an explicit region without user approval."""
        return edit_file(resolve(path),request,plan=load_plan(resolve(plan)) if plan is not None else None,
                         after=resolve(after) if after is not None else None,box=box,cross=cross,out=folder(out))

    @app.tool()
    def svg_test_editability(path:str, target:str, op:Literal["text","fill","stroke"],
                             value:str, box:list[int], from_color:str|None=None,
                             cross:bool=False, out:str|None=None) -> dict:
        """Probe an ID on a copy. Box [left,top,right,bottom) in pixels. Use #rrggbb
        for paint. Optional cross requires librsvg. Optional out creates a new folder.
        Only accept status ready and export_verified true for this specific edit."""
        return core.svg_test_editability(resolve(path),target,op,value,box,from_color=from_color,
                                         cross=cross,out=folder(out))

    @app.tool()
    def svg_verify_edit(before:str, after:str, box:list[int], expect:str|None=None,
                        cross:bool=False, out:str|None=None) -> dict:
        """Locality only. Use svg_edit with after to verify requested content and re-editability.
        Require a visible change inside the pixel box and none outside.
        Set expect to an approved SVG to check appearance and native text.
        Optional out creates a new report folder."""
        return core.svg_verify_edit(resolve(before),resolve(after),box,
                                     expect=resolve(expect) if expect is not None else None,
                                     cross=cross,out=folder(out))

    @app.tool()
    def svg_verify_export(path:str, cross:bool=False, out:str|None=None) -> dict:
        """Round-trip through Inkscape and inspect the saved bytes.
        Optional cross requires librsvg. Optional out writes a new review folder."""
        return core.svg_verify_export(resolve(path),cross=cross,out=folder(out))

    @app.tool()
    def svg_compare(path:str, reference:str, cross:StrictBool=False, align:Literal["strict","contain"]="strict", out:str|None=None) -> dict:
        """Measure SVG vs a local PNG/JPEG/WebP. Ready means measured, not identical.
        Use out for a local difference heatmap. Images are compared on white."""
        return repair.svg_compare(resolve(path),resolve(reference),align=align,cross=cross,out=folder(out))

    @app.tool()
    def svg_diagnose(path:str, reference:str, cross:StrictBool=False, align:Literal["strict","contain"]="strict", out:str|None=None,
                     chart:dict|None=None) -> dict:
        """Locate residuals, proposed curves, text block shifts and visual object matches. Optional chart checks original IDs.
        Use svg_repair with an explicit box or protected areas for a local attempt."""
        return repair.svg_diagnose(resolve(path),resolve(reference),align=align,cross=cross,out=folder(out),chart=chart)

    @app.tool()
    def svg_repair(path:str, reference:str, box:list[StrictInt]|None=None,
                   protect:list[list[StrictInt]]|None=None, limit:StrictInt=24, align:Literal["strict","contain"]="strict", out:str|None=None,
                     chart:dict|None=None) -> dict:
        """Recover smooth strokes, realign native lines and match misplaced objects using local visual evidence.
        Optional chart contract uses labels {ID: text} or bars {ID: value} with
        zero_y and pixels_per_unit in rendered page pixels. Never guess values.
        Page pixel boxes are left,top,right,bottom, exclusive at right and bottom.
        Protect is a list of regions to leave untouched. Both renderers required.
        With out, save a candidate only after all checks pass. Inspect residuals."""
        return repair.svg_repair(resolve(path),resolve(reference),align=align,box=box,protect=protect,
                                 limit=limit,out=folder(out),chart=chart)

    @app.tool()
    def svg_deliver(path:str, reference:str, max_mae:StrictFloat, box:list[StrictInt]|None=None,
                    protect:list[list[StrictInt]]|None=None, limit:StrictInt=24, align:Literal["strict","contain"]="strict", out:str|None=None,
                     chart:dict|None=None) -> dict:
        """Apply the same repair and require a user-specified mean absolute RGB error
        ceiling (0 to 255) in BOTH engines. Never relax a user's acceptance threshold.
        Check optional chart labels and calibrated vertical bars. Unresolved chart findings block delivery."""
        return repair.svg_deliver(resolve(path),resolve(reference),align=align,max_mae=max_mae,
                                  box=box,protect=protect,limit=limit,out=folder(out),chart=chart)

    @app.tool()
    def svg_visibility(path:str, ids:list[str], out:str|None=None) -> dict:
        """Test specific original IDs on white in Inkscape and librsvg. Reports ink,
        occlusion and contrast evidence. Readability still needs human judgment."""
        return audit.svg_visibility(resolve(path), ids, out=folder(out))

    @app.tool()
    def svg_repair_links(path:str, out:str|None=None) -> dict:
        """Check local references. Repair only unambiguous duplicate IDs on a copy.
        With out, save a candidate only after both renderers verify it and its export."""
        return audit.svg_repair_links(resolve(path), out=folder(out))

    @app.tool()
    def svg_verify_optimization(before:str, after:str, four:StrictBool=False, out:str|None=None) -> dict:
        """Verify a supplied optimization. Require retained editing and accessibility
        hooks and exact same-engine pixels. Four also requires resvg and Chromium."""
        return audit.svg_verify_optimization(resolve(before), resolve(after), four=four, out=folder(out))

    return app


def main():
    parser=argparse.ArgumentParser(prog="svg-verify-mcp")
    parser.add_argument("--workspace",type=Path,help="Existing SVG directory (default ~/svg-verify-workspace)")
    args=parser.parse_args()
    try:
        directory=workspace_dir(args.workspace, create=True)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    make_server(directory).run(transport="stdio")


if __name__=="__main__":
    main()
