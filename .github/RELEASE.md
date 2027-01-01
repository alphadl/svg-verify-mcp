### Check an SVG before handing it off

- Connect Cursor, VS Code, Codex and Claude Code. Run `svg-verify doctor` to test a real edit through the five-tool MCP server.
- Check Baidu Unlimited-SVG and Qwen-SVG static outputs in batches. Reports are kept even when the adapter withholds a candidate.
- Install five ComfyUI nodes. The included canvas demo needs no model. The separate API graph connects an existing Unlimited-SVG server.
- Check that top-level plain text metadata survives export.

[Interactive demo and current installers](https://liamding.cc/svg-verify-mcp/#install) · [Generator checks](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.1/integrations/generators) · [ComfyUI](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.1/integrations/comfyui) · [100-file benchmark](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.1/benchmarks)

### Install from this release

Install Inkscape, then run the following with Python 3.10 or newer.

```sh
python -m pip install https://github.com/alphadl/svg-verify-mcp/releases/download/v0.1.1/svg_verify_mcp-0.1.1-py3-none-any.whl
svg-verify doctor
svg-verify demo --out review
```

Use a fresh review folder. For two-renderer checks, install librsvg and add `--cross`. The Claude Desktop bundle needs uv and access to the pinned package on PyPI. Check [installation options](https://github.com/alphadl/svg-verify-mcp/tree/main/integrations/install) if a launcher cannot resolve the package.

The release includes the wheel, source distribution, desktop bundle, node pack, example drawings and SHA-256 checksums. The integrations are independently maintained. No model weights or third-party sample artwork are bundled.
