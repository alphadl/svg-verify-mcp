# SVG Verify MCP

## v0.6.0 · 2027-01-02

- Check visible ink, coverage, contrast and page bounds for required chart objects. Hold delivery when a required label is hidden, even at zero reference error.
- Audit supplied optimizer outputs for changes to native text, identifiers, local bindings and accessibility hooks. Compare exact pixels in Inkscape and librsvg, optionally also in resvg and sandboxed Chromium.
- Audit local references and offer reversible, typed duplicate-ID repairs only after both renderers verify the copy, a second rename and a plain SVG export.
- Add three CLI, Python and MCP operations. Keep all ten existing tools and the five ComfyUI nodes.
- Publish [SVG 1000](benchmarks/SCALE.md), [seven visibility controls](benchmarks/visibility-controls.json) and a separate [repair after reference recovery](benchmarks/linked-repair.json). Direct repair on the existing 60 pairs matches v0.5.

## v0.5.0 · 2027-01-02

- Recover isolated open strokes as cubic Bézier chains or oblique lines. Keep each new path editable under its own ID.
- Align sibling labels and independently positioned tspan rows while preserving content, font, reading order and visibility.
- Match displaced marks with ink, contours, SVG roles and sibling order. Reject competing placements in the local fallback. Probe visible paint contributions for native colors and unshared gradient stops.
- Keep the existing ten MCP tools and CLI. Add a [route map example](https://liamding.cc/svg-verify-mcp/repair/#map), patch evidence and a [v0.4.0 comparison](benchmarks/versus-040.json). Both engines recorded 33 wins, 20 ties and 3 losses. All 473 accepted edits passed isolated follow-up tests.
- Report the [controlled faults](benchmarks/README.md#controlled-faults) separately from the 60 original gallery pairs.

## v0.4.0 · 2027-01-02

- Recover high-confidence missing straight rules on light backgrounds and realign isolated native labels with dual-engine visibility checks. Try smaller solid-paint adjustments when the first estimate fails.
- Check chart structure, protect data marks and keep legend swatches tied to series. Supply optional `chart` facts through Python and MCP or `--chart` through the CLI. Unresolved chart warnings block delivery.
- Expose diagnosis suggestions, checks and review reasons in local reports. Keep the ten MCP tool names and existing command defaults.
- Replay 60 reference pairs against v0.3.1. Both engines recorded 24 wins, 31 ties and one regression, with four invalid inputs. Publish an individual edit audit and a [paired breakdown](benchmarks/versus-031.json).

## v0.3.1 · 2027-01-02

- Withhold repairs if bounds are unavailable for text that may be visible inside hidden groups or repeated through linked paint and clipping resources.
- After export and undo verification, try another value for every repaired attribute on a disposable copy. Require visible changes in every repair box in both renderers, with no changes outside the boxes or on protected text.
- Show per-box follow-up counts in JSON and on the [benchmark page](https://liamding.cc/svg-verify-mcp/repair/#evidence). Flag higher edge error and increases in pixels exceeding 16 levels of error in local reports and the gallery.

## v0.3.0 · 2027-01-02

- Compare a static SVG with a PNG, JPEG or WebP. Measure RGB error, inspect a heatmap and locate nearby editable objects.
- Detect Inkscape builds that ignore local SVG 2 instances. Adapt only temporary Inkscape inputs and hold back edits if text bounds are missing.
- Try local solid fill, stroke and position corrections on a copy. Restrict changes to a box and protect selected regions. Verify improvement in Inkscape and librsvg, check unchanged areas and reopen the export.
- Add `compare`, `diagnose`, `repair` and `deliver` to the CLI and their Python and MCP counterparts. The server now exposes ten tools. The optional ComfyUI pack still has five nodes.
- Set the required delivery threshold with `--max-mae`. Inspect the before and after images, remaining differences and per-renderer evidence in the local report.
- Add a [synthetic chart and reference](https://liamding.cc/svg-verify-mcp/repair/) and a [script to reproduce the example](scripts/repair_example.py). Existing object selection, edit verification and export checks remain available.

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
