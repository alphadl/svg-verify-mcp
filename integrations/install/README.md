# Connect SVG Verify MCP

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Inkscape](https://inkscape.org/release/). Confirm that the editor can find both `uvx` and `inkscape` on its PATH. The first launch may download Python and the pinned package. Local SVG checks do not upload files.

## GitHub release

To install directly from the tag with Python 3.10+ and Git, run these commands in a trusted project folder. Substitute your preferred client for `codex`. Ensure your editor can find the installed executables.

```sh
python -m pip install "git+https://github.com/alphadl/svg-verify-mcp.git@v0.1.1"
svg-verify setup codex --launcher installed
```

## PyPI launchers

The following links, command templates and [Claude Desktop extension](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.1.1/svg-verify-mcp.mcpb) require `svg-verify-mcp==0.1.1` on PyPI. The [release check](https://github.com/alphadl/svg-verify-mcp/actions/runs/53159220537) checks the public package hashes and launches the installed server, uvx and the desktop command. If your index lacks the package, use the GitHub release above. For Claude Desktop, open the bundle in a client with support for uv extensions. Choose a dedicated folder and copy [bolts.svg](../../examples/bolts.svg) into that folder to try the prompt below.

### Choose one connection

[Open in Cursor](https://cursor.com/install-mcp?name=svg-verify&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJzdmctdmVyaWZ5LW1jcD09MC4xLjEiLCJzdmctdmVyaWZ5LW1jcCJdfQ%3D%3D) · [Open in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522svg-verify%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522svg-verify-mcp%253D%253D0.1.1%2522%252C%2522svg-verify-mcp%2522%255D%257D)

The links open the editor's review prompt for a local stdio server named `svg-verify`. Confirm the command and arguments before accepting.

```sh
uvx --from svg-verify-mcp==0.1.1 svg-verify-mcp
```

Alternatively, run **one** command from a trusted project directory. Avoid registering the same server in both the editor and project.

| Client | Project setup command | File created |
|---|---|---|
| [Codex](https://developers.openai.com/codex/mcp/) | `uvx --from svg-verify-mcp==0.1.1 svg-verify setup codex` | `.codex/config.toml` |
| [Claude Code](https://code.claude.com/docs/en/mcp) | `uvx --from svg-verify-mcp==0.1.1 svg-verify setup claude` | `.mcp.json` |
| [Cursor](https://cursor.com/docs/context/mcp/install-links) | `uvx --from svg-verify-mcp==0.1.1 svg-verify setup cursor` | `.cursor/mcp.json` |
| [VS Code](https://code.visualstudio.com/api/extension-guides/ai/mcp) | `uvx --from svg-verify-mcp==0.1.1 svg-verify setup vscode` | `.vscode/mcp.json` |

Add `--dry-run` to preview the exact file and entry. Setup checks the launcher on PATH and runs the local doctor before creating a configuration. If your file exists with other settings, setup leaves it untouched, prints the proposed entry and exits 3. Merge only the named server into the existing section. Use `--launcher installed` if the client should call an already installed `svg-verify-mcp` directly.

## First test

The first default server start creates `~/svg-verify-workspace` with an example `bolts.svg` if absent. Use paths relative to that folder. The current project is not automatically shared. To choose a different existing directory, add `--workspace ./assets` to setup. This records an absolute local path in the project file. Review that path before sharing the configuration. A custom workspace is never seeded with sample files.

Open a new session in your client. In Codex or Claude Code, check `/mcp`. In Cursor or VS Code, open the MCP server list and review the server. With the default workspace, try this prompt.

> Call svg_test_editability on bolts.svg. For target ID target, change fill #ad7d44 to #0568ff within [226, 46, 254, 74]. Set from_color to #ad7d44. Write evidence to first-review. Report the outside pixel count and whether the saved export was verified.

Expect `ready`, zero outside changes and `export_verified: true`. Open `~/svg-verify-workspace/first-review/report.html`. Choose a fresh output folder each time.

## Diagnose startup

```sh
uvx --from svg-verify-mcp==0.1.1 svg-verify doctor
uvx --from svg-verify-mcp==0.1.1 svg-verify doctor --cross
```

Doctor starts the current package as a temporary MCP subprocess, discovers five tools and asks the server to isolate one bolt, export the drawing and verify the saved bytes. The second command also requires librsvg. Both run in a temporary folder and leave your client settings unchanged. A successful result checks the server in the current shell. An editor may use a different PATH.

To disconnect a project, remove just its `svg-verify` entry. For a link-based installation use your editor's MCP management UI. Removing the connection does not remove your SVGs or evidence.
