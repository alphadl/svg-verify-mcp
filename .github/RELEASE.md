### SVG Verify MCP v0.3.1 · Compare & Repair · 2027-01-02

[Repair demo](https://liamding.cc/svg-verify-mcp/repair/) · [Input SVG](https://liamding.cc/svg-verify-mcp/repair/repair.svg) · [Reference PNG](https://liamding.cc/svg-verify-mcp/repair/reference.png) · [Guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.3.1)

**Update from 0.3.0 for stronger text protection.** A child can restore visibility even if its group is hidden. Patterns can also repeat labels. SVG Verify now withholds a repair when it cannot establish those text bounds.

Each repaired attribute gets a new test value on a temporary copy after the export and undo checks. Both renderers must detect a change in every repair box, with none outside or on protected text. The JSON report includes the per-box counts. Reports and the gallery flag increases in edge error or the number of high-error pixels.

- `compare` measures rendered RGB error and draws a heatmap. `diagnose` locates mismatches and suggests objects to inspect.
- Older Inkscape builds use a temporary SVG 2 instance compatibility copy. Unmeasured text instances prevent automatic repair.
- `repair` tries solid color corrections and small translations. Both Inkscape and librsvg must confirm the improvement and the checks on unchanged areas and exported artwork.
- `deliver` requires an explicit error ceiling. Use `--max-mae 0` for a pixel match at the tested resolution. Review text and fine details even when the average error is low.

The four commands also ship as Python and MCP tools, bringing the server to ten tools. The [price picker](https://liamding.cc/svg-verify-mcp/pick/), [bolt example](https://github.com/alphadl/svg-verify-mcp/blob/v0.3.1/examples/bolts.svg) and five ComfyUI nodes remain available.

### Try the synthetic chart

Use Python 3.10+ with `inkscape` and `rsvg-convert` on PATH. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.3.1
svg-verify doctor --cross
curl -fL https://liamding.cc/svg-verify-mcp/repair/repair.svg -o repair.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/reference.png -o reference.png
svg-verify repair repair.svg --reference reference.png --out review
svg-verify deliver repair.svg --reference reference.png --max-mae 0 --out checked
```

Open `review/report.html` and inspect `review/candidate.svg`. On this **synthetic chart**, correcting the April fill and shifting the June marker 6 px left reduced 3,388 differing pixels to zero in both renderers. Use a fresh output folder for each command.

Supply a still PNG, JPEG or WebP of the same artwork. Use `--align contain` when the reference needs centering and white padding. Restrict edits with `--box` and repeat `--protect` to exclude sensitive regions. Automatic repair does not rewrite text or infer design intent.

### Unlimited-SVG reference comparison

We started from all **60 original image and SVG pairs** in the pinned Unlimited-SVG gallery. **38 improved** in both renderers. We kept the original for 18 more and blocked four SVGs with invalid IDs or references. Of the 56 comparable pairs, 15 reduced full-page error by at least 1% in both engines.

| Renderer | Full-page RGB MAE before → after | Full-page reduction | Reduction inside accepted boxes | Pixels changed outside |
|---|---:|---:|---:|---:|
| Inkscape | 8.4326 → 8.3590 | 0.87% | 9.66% | 0 |
| librsvg | 8.5669 → 8.4933 | 0.86% | 9.54% | 0 |

The 277 accepted edits changed 142 fills, 85 strokes and 50 positions. All 38 copies passed export and undo checks. Both engines detected the follow-up edit in all 277 boxes with zero changes outside them. The page score weights all comparable pixels equally, counting withheld repairs as unchanged. Local scores cover only the accepted boxes. No corrected copy was pixel-perfect across the whole page.

[Explore all 60 results](https://liamding.cc/svg-verify-mcp/repair/#evidence) · [Method and limitations](https://github.com/alphadl/svg-verify-mcp/tree/v0.3.1/benchmarks) · [Per-file evidence](https://github.com/alphadl/svg-verify-mcp/blob/v0.3.1/benchmarks/repairs.json)

### Installation options

If your index is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.3.1/svg_verify_mcp-0.3.1-py3-none-any.whl). The [client guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.3.1/integrations/install) covers the installed launcher, uv and Claude Desktop. The bundle needs uv and access to the pinned package on PyPI.

The release includes the wheel, source distribution, desktop bundle, node pack, example drawings and SHA-256 checksums. No model weights or third-party sample artwork are bundled.
