### SVG Verify MCP v0.5.0 · Compare & Repair · 2027-01-02

[Repair demo](https://liamding.cc/svg-verify-mcp/repair/) · [Input SVG](https://liamding.cc/svg-verify-mcp/repair/repair.svg) · [Reference PNG](https://liamding.cc/svg-verify-mcp/repair/reference.png) · [Guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.5.0)

**Repair a missing curve, realign two text rows and match a misplaced marker.** [Inspect the new example](https://liamding.cc/svg-verify-mcp/repair/#map) or use the map files in the examples ZIP.

```sh
python -m pip install svg-verify-mcp==0.5.0
svg-verify repair map.svg --reference map.png --out route-review
```

- Fit open cubic Bézier chains and oblique strokes to continuous visible evidence. Avoid nearby labels and likely duplicate contours.
- Align sibling text and independent tspan rows. Keep strings, fonts and order intact. Word wrapping and OCR remain outside the scope.
- Combine appearance and edge evidence with SVG roles and sibling order. Measure the visible contribution of native paints and unshared gradient stops before changing them.
- Retain ten MCP tools and the existing CLI. Inspect the local report, secondary metrics and remaining differences before delivery.

### Try the synthetic chart

Use Python 3.10+ with `inkscape` and `rsvg-convert` on PATH. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.5.0
svg-verify doctor --cross
curl -fL https://liamding.cc/svg-verify-mcp/repair/repair.svg -o repair.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/reference.png -o reference.png
svg-verify repair repair.svg --reference reference.png --out review
svg-verify deliver repair.svg --reference reference.png --max-mae 0 --out checked
```

Open `review/report.html` and inspect `review/candidate.svg`. On this **synthetic chart**, correcting the April fill and shifting the June marker 6 px left reduced 3,388 differing pixels to zero in both renderers. Use a fresh output folder for each command.

Supply a still PNG, JPEG or WebP of the same artwork. Use `--align contain` when the reference needs centering and white padding. Restrict edits with `--box` and repeat `--protect` to exclude sensitive regions. Automatic repair does not rewrite text or infer design intent.

### Unlimited-SVG reference comparison

We ran **v0.4.0 and v0.5.0 on the same 60 Unlimited-SVG pairs**. In both renderers, 33 pages scored better than v0.4, 20 tied and 3 scored worse. Against the original SVGs, 43 improved (up from 38), 13 stayed unchanged and 4 invalid inputs had no score.

| Renderer | Original RGB MAE | v0.4.0 | v0.5.0 | Full-page error reduction, old → new |
|---|---:|---:|---:|---:|
| Inkscape | 8.4326 | 8.3501 | 8.3145 | 0.979% → 1.401% |
| librsvg | 8.5669 | 8.4844 | 8.4489 | 0.963% → 1.378% |

The additional error reduction was **0.42 percentage points in Inkscape and 0.41 in librsvg**. We summed absolute RGB error across all 56 comparable pages on white. Withheld repairs retained their original scores. 21 pages improved by at least 1% in both renderers, up from 17. None matched the reference exactly. These cases informed development.

- **473 edits**, up from 336. The run changed 229 fills, 152 strokes and 11 gradient stops, moved 55 objects and 17 native labels, and added 9 paths. Every accepted file passed export and undo checks. Both engines verified each edit separately with zero changed pixels outside its box.
- **Where it helped.** The new paint measurements supported 128 edits and the visual matcher placed 20 objects. [Scene 01](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-scenes-01#files) went from no accepted repair to 3.19% and 3.16% less page error. No new cubic or tspan edit cleared all checks on the original pairs.
- **Trade-offs.** Three pages had more residual error than v0.4 did, namely [Science 04](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-science-04#files), Science 10 and CAD 12. We held ambiguous or conflicting movements, even when a displacement could have improved the pixel score. Compared with the original SVGs, each renderer recorded higher edge MAE on 5 pages and more high-error pixels on 2. Inspect the residuals before delivery.

### Controlled faults on gallery copies

The solver received a modified SVG and a PNG of the intact drawing, with no hint about the affected object. [v0.4.0](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/controls-040.json) withheld all 28 trials. v0.5.0 improved 12. These trials are separate from the 60 original pairs.

| Injected fault | Trials | v0.5.0 result |
|---|---:|---|
| [Remove a curved path](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/curve-controls.json) | 10 | 3 partial repairs. Two gained cubic segments and one gained a diagonal. |
| [Shift the last line of text blocks](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/reflow-controls.json) | 12 | 3 copies improved, one fully. Of 60 shifted rows, 8 returned exactly, 52 stayed in place and no other row changed. |
| [Displace an isolated object by 32 px](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/match-controls.json) | 6 | All 6 objects returned to their original positions. Each renderer matched its intact page pixel for pixel. Two other files failed isolation checks before testing. |

[Explore all 60 results](https://liamding.cc/svg-verify-mcp/repair/#evidence) · [Method](https://github.com/alphadl/svg-verify-mcp/tree/v0.5.0/benchmarks) · [Paired comparison](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/versus-040.json) · [Individual probes](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/individual.json)

### Installation options

If your index is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.5.0/svg_verify_mcp-0.5.0-py3-none-any.whl). The [client guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.5.0/integrations/install) covers the installed launcher, uv and Claude Desktop. The bundle needs uv and access to the pinned package on PyPI.

The release includes the wheel, source distribution, desktop bundle, node pack, example drawings and SHA-256 checksums. No model weights or third-party sample artwork are bundled.
