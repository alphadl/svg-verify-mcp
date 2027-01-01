### SVG Verify MCP v0.4.0 · Compare & Repair · 2027-01-02

[Repair demo](https://liamding.cc/svg-verify-mcp/repair/) · [Input SVG](https://liamding.cc/svg-verify-mcp/repair/repair.svg) · [Reference PNG](https://liamding.cc/svg-verify-mcp/repair/reference.png) · [Guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.4.0)

**Recover missing lines, align native text and verify chart values.** Try the [new daily orders example](https://liamding.cc/svg-verify-mcp/repair/#daily) to see all three together.

- Restore high-confidence horizontal and vertical strokes as independent SVG paths. Move isolated text up to 18 pixels per axis without changing its string or font.
- Detect inconsistent ticks and protect series-to-legend links. Pass `--chart facts.json` or a `chart` object to check original label IDs and calibrated vertical bar heights. Unsupported or conflicting supplied data blocks automatic repair.
- Keep existing commands and ten MCP tools. Both renderers still check each box and the whole page, the export, a second edit and undo. Review residuals, fonts and any unresolved chart findings before delivery.

### Try the synthetic chart

Use Python 3.10+ with `inkscape` and `rsvg-convert` on PATH. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.4.0
svg-verify doctor --cross
curl -fL https://liamding.cc/svg-verify-mcp/repair/repair.svg -o repair.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/reference.png -o reference.png
svg-verify repair repair.svg --reference reference.png --out review
svg-verify deliver repair.svg --reference reference.png --max-mae 0 --out checked
```

Open `review/report.html` and inspect `review/candidate.svg`. On this **synthetic chart**, correcting the April fill and shifting the June marker 6 px left reduced 3,388 differing pixels to zero in both renderers. Use a fresh output folder for each command.

Supply a still PNG, JPEG or WebP of the same artwork. Use `--align contain` when the reference needs centering and white padding. Restrict edits with `--box` and repeat `--protect` to exclude sensitive regions. Automatic repair does not rewrite text or infer design intent.

### Unlimited-SVG reference comparison

We replayed all **60 Unlimited-SVG pairs** against the published v0.3.1 package and v0.4.0. Both renderers found **24 lower errors, 31 ties and 1 higher error** across 56 comparable files. Each version improved 38 files. v0.4 kept 18 originals unchanged and rejected four invalid SVGs. Seventeen pages improved by at least 1% in both engines, up from 15.

| Renderer | Original RGB MAE | v0.3.1 | v0.4.0 | Full-page error reduction, old → new |
|---|---:|---:|---:|---:|
| Inkscape | 8.4326 | 8.3590 | 8.3501 | 0.873% → 0.979% |
| librsvg | 8.5669 | 8.4933 | 8.4844 | 0.860% → 0.963% |

We sum absolute RGB error on white over all comparable pixels. A withheld repair keeps the original error. The additional gain was about **0.10 percentage points**. No repaired page matched its reference exactly in both engines.

- **336 local edits**, up from 277. The new run added 9 paths, moved 17 native labels and 50 other objects, and changed 165 fills and 95 strokes. All 38 files passed export and undo checks. All 336 edits were exercised individually in both renderers. No pixels changed outside the assigned boxes.
- [Chart 03](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-charts-03#files) recovered two vertical axes. Its page error fell 11.45% and 11.53% from the original, up from 8.12% and 8.18%. [Architecture 04](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-architecture-04#files) gained three native label corrections.
- [Chart 02](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-charts-02#files) was the only loss. Keeping the swatch linked to nine bars cost 3,995 units of summed RGB error in each engine. Only 3 of 12 chart files had enough recognizable structure for internal checks. No external data tables were supplied for this run.
- Edge MAE rose on 6 of 38 improved pages and high-error pixel counts rose on 3, down from 9 and 4 respectively. These gallery cases informed development. The results measure this corpus and rendering setup.

[Explore all 60 results](https://liamding.cc/svg-verify-mcp/repair/#evidence) · [Method](https://github.com/alphadl/svg-verify-mcp/tree/v0.4.0/benchmarks) · [Paired comparison](https://github.com/alphadl/svg-verify-mcp/blob/v0.4.0/benchmarks/versus-031.json) · [Individual probes](https://github.com/alphadl/svg-verify-mcp/blob/v0.4.0/benchmarks/individual.json)

### Installation options

If your index is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.4.0/svg_verify_mcp-0.4.0-py3-none-any.whl). The [client guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.4.0/integrations/install) covers the installed launcher, uv and Claude Desktop. The bundle needs uv and access to the pinned package on PyPI.

The release includes the wheel, source distribution, desktop bundle, node pack, example drawings and SHA-256 checksums. No model weights or third-party sample artwork are bundled.
