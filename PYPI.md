# SVG Verify MCP

<!-- mcp-name: io.github.alphadl/svg-verify-mcp -->

Try an edit on a local SVG, check for unwanted changes and reopen the Inkscape export. Includes an offline report, CLI, Python API, five MCP tools, a static-file adapter for Unlimited-SVG and Qwen-SVG, and optional ComfyUI nodes.

[Interactive demo](https://liamding.cc/svg-verify-mcp/) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh) · [Install guide](https://github.com/alphadl/svg-verify-mcp/blob/main/integrations/install/README.md) · [Source](https://github.com/alphadl/svg-verify-mcp)

## Try the local demo

Use Python 3.10+ and install Inkscape on PATH. The optional second renderer uses librsvg. On Ubuntu, install `inkscape` and `librsvg2-bin` with your system package manager.

```sh
python -m pip install svg-verify-mcp==0.1.1
svg-verify doctor
svg-verify demo --out review
```

Compare `review/shared/report.html` and `review/isolated/report.html`. The first edit changes every bolt. The second duplicates a paint definition and updates only the top bolt. Each report directory must be new.

## MCP with uv

```sh
uvx --from svg-verify-mcp==0.1.1 svg-verify setup codex
```

Run from a project directory. Replace `codex` with `claude`, `cursor` or `vscode`. Existing configuration files stay unchanged. Start the server directly with `uvx svg-verify-mcp@0.1.1`. By default the server creates a dedicated `~/svg-verify-workspace` with a sample. Use `--workspace` to select an existing SVG folder.

## Check generated files

```sh
svg-verify-generated --source unlimited-svg output.svg --cross --out baidu-review
svg-verify-generated --source qwen-svg illustration.svg --out qwen-review
```

Use `--require-text` when at least one nonempty native text element is required. Only static files are supported. The checks do not run a generator or infer design intent. Use trusted files and updated renderers. Run unknown files in an isolated environment.

[Generator guide](https://github.com/alphadl/svg-verify-mcp/tree/main/integrations/generators) · [ComfyUI guide](https://github.com/alphadl/svg-verify-mcp/tree/main/integrations/comfyui) · [100-file benchmark](https://github.com/alphadl/svg-verify-mcp/tree/main/benchmarks) · [Mesh Repair MCP](https://github.com/alphadl/mesh-repair-mcp)
