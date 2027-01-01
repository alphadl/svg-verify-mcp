# SVG Verify MCP

<!-- mcp-name: io.github.alphadl/svg-verify-mcp -->

Select a real object, edit a copy and verify the saved SVG locally. Version 0.2.0 includes an English and Chinese picker, a CLI, Python, six MCP tools and five optional ComfyUI nodes.

[Try the picker](https://liamding.cc/svg-verify-mcp/pick/) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh) · [Install guide](https://github.com/alphadl/svg-verify-mcp/blob/v0.2.0/integrations/install/README.md) · [Source](https://github.com/alphadl/svg-verify-mcp)

## Change the price on a copy

Install Python 3.10+ and put Inkscape on PATH. For two renderers, install librsvg too and add `--cross`. On Ubuntu the packages are `inkscape` and `librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.2.0
svg-verify doctor
curl -fL https://liamding.cc/svg-verify-mcp/pick/price.svg -o price.svg
svg-verify edit price.svg 'Replace "$99" with "$1,299"' --out review
svg-verify edit price.svg '把价格从 $99 改成 $1,299' --out review-zh
```

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.2.0/svg_verify_mcp-0.2.0-py3-none-any.whl).

Open `review/report.html`. A ready edit saves `candidate.svg` after checking the value, the changed region, visible text ink or paint, export and a second edit on the reopened target. Use a new output folder each time. For an external proposal, add `--after supplier.svg` to `edit`.

## Pick a target

```sh
svg-verify pick price.svg --out picker --serve
```

Open the printed loopback URL, select the price and verify a replacement. Stop with Ctrl+C. For offline selection omit `--serve`, open `picker/index.html` and download the edit plan. Run `svg-verify apply price.svg edit-plan.json --out plan-review` on the exact original.

## Connect a client

Run `svg-verify setup codex --launcher installed` in a trusted project directory. Substitute `claude`, `cursor` or `vscode` as needed. Existing configurations stay intact. The default server creates `~/svg-verify-workspace` with a sample. Use `--workspace` for an existing dedicated folder. Start with `svg_edit` for a single request or `svg_targets` for discovery.

## Check generated files

```sh
svg-verify-generated --source unlimited-svg output.svg --cross --out baidu-review
svg-verify-generated --source qwen-svg illustration.svg --out qwen-review
```

Use `--require-text` when at least one nonempty native text element is required. Only static files are supported. The checks do not run a generator or infer design intent. Use trusted files and updated renderers. Run unknown files in an isolated environment.

[Generator guide](https://github.com/alphadl/svg-verify-mcp/tree/main/integrations/generators) · [ComfyUI guide](https://github.com/alphadl/svg-verify-mcp/tree/main/integrations/comfyui) · [100-file benchmark](https://github.com/alphadl/svg-verify-mcp/tree/main/benchmarks) · [Mesh Repair MCP](https://github.com/alphadl/mesh-repair-mcp)
