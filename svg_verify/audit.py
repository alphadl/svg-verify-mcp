"""File APIs shared by Python, the CLI and workspace-constrained MCP tools."""
from pathlib import Path

from .links import run_links
from .model import read_svg
from .optimization import run_optimization
from .visibility import run_visibility


def svg_visibility(path, ids, *, out=None):
    """Check object visibility by original ID on white with both renderers."""
    result = run_visibility(read_svg(path), ids)
    if out is not None:
        from .report import write_report
        write_report(Path(out), result, {}, None)
    return result


def svg_repair_links(path, *, out=None):
    """Check local references and safely disambiguate duplicate IDs on a copy."""
    return run_links(read_svg(path), out=out)


def svg_verify_optimization(before, after, *, four=False, out=None):
    """Compare editing hooks and exact pixels before and after optimization."""
    return run_optimization(read_svg(before), read_svg(after), four=four, out=out)
