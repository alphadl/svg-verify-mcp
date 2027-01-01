### SVG Verify MCP v0.2.0 · 2027-01-02

[Try the price picker](https://liamding.cc/svg-verify-mcp/pick/) · [Original price card](https://liamding.cc/svg-verify-mcp/pick/price.svg) · [Guide](https://github.com/alphadl/svg-verify-mcp/tree/v0.2.0)

- Discover objects directly on an original SVG, including objects without IDs. Choose one in the English or Chinese picker.
- Request one text, fill or stroke change with `edit` or the sixth MCP tool, `svg_edit`. Add `--after supplier.svg` to check an external proposal.
- Catch clipped text, covered glyphs and overlays that look correct on the first pass. Check the saved target with another real edit and a second export. Only successful `edit` and `apply` results include a candidate.

### Original-file replay

The [100-file replay](https://github.com/alphadl/svg-verify-mcp/tree/v0.2.0/benchmarks) uses pinned originals, historical target selections and both renderers.

| Check | Passed | Failed | Review |
|---|---:|---:|---:|
| Original export | 91 / 100 | 9 | 0 |
| Edit with the original region | 75 / 95 | 13 | 7 |
| Edit with an inferred region | 73 / 95 | 13 | 9 |

Discovery located **8,173 candidates across 96 originals**, including **95 of 95** frozen targets. The other four inputs failed static checks. Both edit runs used the same targets and instructions. They differ only in how the allowed region is set.

We also replayed all **27 native text tasks** once in English and once in Chinese without an ID or a box. Each language produced **19 ready**, 4 failed and 4 for review. No passing result targeted a different object. These are paired literal replacements on the same 27 tasks.

### Install from this release

Install Inkscape, then run the following with Python 3.10 or newer.

```sh
python -m pip install https://github.com/alphadl/svg-verify-mcp/releases/download/v0.2.0/svg_verify_mcp-0.2.0-py3-none-any.whl
svg-verify doctor
curl -fL https://liamding.cc/svg-verify-mcp/pick/price.svg -o price.svg
svg-verify edit price.svg 'Replace "$99" with "$1,299"' --out review
svg-verify pick price.svg --out picker --serve
```

Open `review/report.html` or visit the printed loopback URL for the picker. Stop the local session with Ctrl+C. Use a fresh folder for each command. For two-renderer checks, install librsvg and add `--cross`. The Claude Desktop bundle needs uv and access to the pinned package on PyPI. Check [installation options](https://github.com/alphadl/svg-verify-mcp/tree/v0.2.0/integrations/install) if a launcher cannot resolve the package.

The release includes the wheel, source distribution, desktop bundle, node pack, example drawings and SHA-256 checksums. The integrations are independently maintained. No model weights or third-party sample artwork are bundled.
