"""Read local SVGs and write new review folders in a dedicated workspace."""
import argparse
from pathlib import Path
from typing import Literal
from mcp.server.fastmcp import FastMCP
from . import core, targets
from .installer import workspace_dir
from .picker import svg_pick
from .workflow import svg_edit as edit_file, load_plan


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
    app=FastMCP("SVG Verify MCP")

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
