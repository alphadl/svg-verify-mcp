# SVG Verify MCP

## v0.2.0 · 2027-01-02

- Discover named and anonymous objects from the original SVG. Check that assigning IDs on a copy preserves its rendering and bind picker plans to the source hash.
- Select objects in an offline English or Chinese picker. Use `pick --serve` for immediate local checks or `apply` for a downloaded plan.
- Request one change with `edit` or the sixth MCP tool, `svg_edit`. Check another editor’s work with `--after`. Ambiguous requests need review.
- Detect clipped or obscured text with isolated glyph checks. Reopen the exported copy, edit the same object again and verify a second export. Support repeated edits on shared instances with safe nested IDs.
- Keep rejected copies out of `edit` and `apply` output. Preserve low-level `verify` for comparing locations and optional approved renderings.
- Add a [100-file replay](benchmarks/README.md) from original bytes with fixed and inferred regions.

## v0.1.1

- Add `doctor` and project setup for Codex, Claude Code, Cursor and VS Code. Default MCP sessions use a dedicated sample folder. Custom folders require an explicit path.
- Verify single files, raw responses or folders with `svg-verify-generated` for Unlimited-SVG and static Qwen-SVG. Withhold failed candidates and optionally require native text.
- Support plain text in top-level SVG metadata and check for changes after export.
- Add five ComfyUI nodes, a canvas demo, an Unlimited-SVG API workflow and a CPU queue test.
- Package a Claude Desktop extension and provide pinned release metadata for PyPI and the MCP Registry.

## v0.1.0

- Try text, stroke or fill edits on local copies. Isolate a shared SVG instance when a unique paint can be selected.
- Verify an edit box and optionally require an approved rendering and native text.
- Reopen an Inkscape plain SVG export, require structural retention and compare exact pixels. Add librsvg as a second engine.
- Use five MCP tools, Python or the CLI. Review a static HTML report, full-resolution PNGs and machine-readable evidence.
- [100-file benchmark](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.0/benchmarks) with pinned sources, per-file evidence, paired controls and a rerunnable evaluation.
