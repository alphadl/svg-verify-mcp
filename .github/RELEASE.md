### SVG Verify MCP v0.6.0 · 2027-01-02

A label can be present in the XML, covered by another object and still match the supplied screenshot perfectly. SVG Verify now checks whether each required chart label or bar actually contributes visible pixels before it approves delivery.

- `svg-verify visibility daily.svg --id mon-value` checks a named object on white.
- `svg-verify links drawing.svg --out refs` checks local references and saves a copy only for verified, unambiguous duplicate-ID repairs.
- `svg-verify optimize-check original.svg optimized.svg --out audit` compares structure and exact pixels. Install the [optional renderers](https://github.com/alphadl/svg-verify-mcp#add-resvg-and-chromium) and add `--four` for resvg and Chromium.

[Explore 1,000 real SVGs](https://liamding.cc/svg-verify-mcp/audit/) · [Try reference repair](https://liamding.cc/svg-verify-mcp/repair/) · [Replay the study](https://github.com/alphadl/svg-verify-mcp/blob/v0.6.0/benchmarks/SCALE.md)

## SVG 1000

We ran the default SVGO preset on [1,000 real SVGs](https://liamding.cc/svg-verify-mcp/audit/). The v0.5.0 wheel and v0.6.0 agreed on all 1,000 static input checks and on exact pixel counts in both shared renderers for all 960 comparable pairs. The other 40 originals included 36 charts outside the static profile, three duplicate-ID documents and one unresolved reference. All remain in the results.

| Check on the same 960 pairs | Pairs passing |
|---|---:|
| v0.5 and v0.6 · exact Inkscape and librsvg pixels | 549 |
| v0.6 · also exact in resvg and Chromium | 284 |
| v0.6 · also retain the checked editing and accessibility hooks | 50 |

The extra renderers flagged **265** differences that the first two missed. None of those extra differences crossed the 1% screen described in the method. In **[234 more cases](https://liamding.cc/svg-verify-mcp/audit/?signal=invisible#files)**, all four renders matched, yet the document structure changed. A removed ID might break your editor or be an intentional optimization. Check the affected hooks before accepting the result. The 910 reviews include tiny raster differences and intentional edits. Do not use the review count to estimate SVGO defects.

We used v0.5's render and diff functions as a baseline. The dedicated optimization command is new in v0.6. [Method, licenses and replay](https://github.com/alphadl/svg-verify-mcp/blob/v0.6.0/benchmarks/SCALE.md) · [Summary JSON](https://github.com/alphadl/svg-verify-mcp/blob/v0.6.0/benchmarks/scale.json) · [Raw records](https://github.com/alphadl/svg-verify-mcp/tree/v0.6.0/docs/audit/)

**Reference repair held steady.** The direct rerun on the same 60 Unlimited-SVG pairs matched the v0.5 result file byte for byte. Both runs improved 43 files, left 13 unchanged and blocked 4. The 473 accepted edits changed zero pixels outside their approved boxes in either renderer. In a [separate two-step run](https://github.com/alphadl/svg-verify-mcp/blob/v0.6.0/benchmarks/linked-repair.json), resolving the duplicate ID in `usvg-people-03` made 24 further paint edits possible. Full-page RGB error fell about 2.89% in both renderers. Edge error rose slightly.

**Can a perfect PNG hide a missing label?** Yes. In [seven synthetic controls](https://github.com/alphadl/svg-verify-mcp/blob/v0.6.0/benchmarks/visibility-controls.json), both versions matched the supplied PNGs exactly. v0.5 accepted all four hidden or low-contrast cases. v0.6 held all four for review. Both versions accepted all three visible cases. These controls are separate from the real files.

### Installation options

If your index is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg_verify_mcp-0.6.0-py3-none-any.whl). The [client guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.6.0/integrations/install) covers the installed launcher, uv and Claude Desktop. The bundle needs uv and access to the pinned package on PyPI.

The release includes the wheel, source distribution, desktop bundle, node pack, example drawings and SHA-256 checksums. No model weights or third-party sample artwork are bundled.
