# Connect SVG Verify MCP

## Install from PyPI

Use Python 3.10+ and [Inkscape](https://inkscape.org/release/). Add librsvg for repair, delivery and cross-renderer checks. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`. Check that your editor can find `svg-verify-mcp`, `inkscape` and `rsvg-convert` on PATH. Run setup in a trusted project directory.

```sh
python -m pip install svg-verify-mcp==0.6.0
svg-verify doctor --cross
svg-verify setup codex --launcher installed
```

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg_verify_mcp-0.6.0-py3-none-any.whl).

| Client | Project setup command | File created |
|---|---|---|
| [Codex](https://developers.openai.com/codex/mcp/) | `svg-verify setup codex --launcher installed` | `.codex/config.toml` |
| [Claude Code](https://code.claude.com/docs/en/mcp) | `svg-verify setup claude --launcher installed` | `.mcp.json` |
| [Cursor](https://cursor.com/docs/context/mcp/install-links) | `svg-verify setup cursor --launcher installed` | `.cursor/mcp.json` |
| [VS Code](https://code.visualstudio.com/api/extension-guides/ai/mcp) | `svg-verify setup vscode --launcher installed` | `.vscode/mcp.json` |

Add `--dry-run` to preview the exact file and entry. Setup checks the launcher on PATH and runs the local doctor before creating a configuration. If your file exists with other settings, setup leaves it untouched, prints the proposed entry and exits 3. Merge only the named server into the existing section. Keep `--launcher installed` for the wheel. Omitting it selects the optional uvx launcher below.

## First test

The first default server start creates `~/svg-verify-workspace` with an example `bolts.svg` if absent. Use paths relative to that folder. The current project is not automatically shared. To choose a different existing directory, add `--workspace ./assets` to setup. This records an absolute local path in the project file. Review that path before sharing the configuration. A custom workspace is never seeded with sample files.

Open a new session in your client. In Codex or Claude Code, check `/mcp`. In Cursor or VS Code, open the MCP server list and review the server. With the default workspace, try this prompt.

> Call svg_test_editability on bolts.svg. For target ID target, change fill #ad7d44 to #0568ff within [226, 46, 254, 74]. Set from_color to #ad7d44. Write evidence to first-review. Report the outside pixel count and whether the saved export was verified.

Expect `ready`, zero outside changes and `export_verified: true`. Open `~/svg-verify-workspace/first-review/report.html`. Choose a fresh output folder each time.

To try `svg_edit`, save the [original price card](https://liamding.cc/svg-verify-mcp/pick/price.svg) as `price.svg` in the workspace and ask your client to run the following task.

> Call svg_edit on price.svg with the request ‘Replace "$99" with "$1,299"’ and out set to price-check. Open the report and confirm whether all five checks passed.

For a visual selection, ask `svg_targets` to write a picker to a new `out` folder, open its `index.html` and save the downloaded plan in the workspace. Call `svg_edit` with `plan` instead of `request`.

## Compare and repair a chart

Download the [chart SVG](https://liamding.cc/svg-verify-mcp/repair/repair.svg) and [reference PNG](https://liamding.cc/svg-verify-mcp/repair/reference.png) to the same workspace. Both files are separate from the bundled bolt sample. Ask your client to run the following task.

> Compare repair.svg with reference.png using svg_diagnose. Identify the affected objects. Run svg_repair with out set to chart-review. Report the edits, the remaining error in both renderers and the pixel changes outside the affected regions.

Open `chart-review/report.html` in the workspace. This [synthetic example](https://liamding.cc/svg-verify-mcp/repair/) has a wrong April bar color and a misaligned June marker. For a measurement only, call `svg_compare`. To require a specific error ceiling, use `svg_deliver` with `max_mae`. A lower error alone cannot establish that every detail is correct.

## Diagnose startup

```sh
svg-verify doctor
svg-verify doctor --cross
```

Doctor starts the current package as a temporary MCP subprocess, discovers thirteen tools and asks the server to isolate one bolt, export the drawing and verify the saved bytes. The second command also requires librsvg. Both run in a temporary folder and leave your client settings unchanged. A successful result checks the server in the current shell. An editor may use a different PATH.

To disconnect a project, remove just its `svg-verify` entry. For a link-based installation use your editor's MCP management UI. Removing the connection does not remove your SVGs or evidence.

## Optional launchers with uv

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) for this option. Ensure your editor can find `uvx` and the renderers on PATH. The first launch may download Python and the package. SVG checks run locally. The following links, command templates and [Claude Desktop extension](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg-verify-mcp.mcpb) require `svg-verify-mcp==0.6.0` on PyPI. The [v0.1.1 release check](https://github.com/alphadl/svg-verify-mcp/actions/runs/53159220537) checked published package hashes and ran the installed server, uvx and the desktop command. If your index does not yet have v0.6.0, use the GitHub release above. For Claude Desktop, open the bundle in a client with support for uv extensions. Choose a dedicated folder and copy [bolts.svg](../../examples/bolts.svg) into that folder to try the first prompt above.

### Choose one connection

[Open in Cursor](https://cursor.com/install-mcp?name=svg-verify&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJzdmctdmVyaWZ5LW1jcD09MC42LjAiLCJzdmctdmVyaWZ5LW1jcCJdfQ%3D%3D) · [Open in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522svg-verify%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522svg-verify-mcp%253D%253D0.6.0%2522%252C%2522svg-verify-mcp%2522%255D%257D)

The links open the editor's review prompt for a local stdio server named `svg-verify`. Confirm the command and arguments before accepting.

```sh
uvx --from svg-verify-mcp==0.6.0 svg-verify-mcp
```

Alternatively, run **one** command from a trusted project directory. Avoid registering the same server in both the editor and project.

| Client | Project setup command | File created |
|---|---|---|
| [Codex](https://developers.openai.com/codex/mcp/) | `uvx --from svg-verify-mcp==0.6.0 svg-verify setup codex` | `.codex/config.toml` |
| [Claude Code](https://code.claude.com/docs/en/mcp) | `uvx --from svg-verify-mcp==0.6.0 svg-verify setup claude` | `.mcp.json` |
| [Cursor](https://cursor.com/docs/context/mcp/install-links) | `uvx --from svg-verify-mcp==0.6.0 svg-verify setup cursor` | `.cursor/mcp.json` |
| [VS Code](https://code.visualstudio.com/api/extension-guides/ai/mcp) | `uvx --from svg-verify-mcp==0.6.0 svg-verify setup vscode` | `.vscode/mcp.json` |

To test the package selected by uvx, run the same checks through its launcher.

```sh
uvx --from svg-verify-mcp==0.6.0 svg-verify doctor
uvx --from svg-verify-mcp==0.6.0 svg-verify doctor --cross
```
