# SVG Verify MCP

**Try a real edit on a copy. Catch changes outside the target. Reopen the saved SVG and verify it.**

[Interactive demo](https://liamding.cc/svg-verify-mcp/) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh) · [100-file benchmark](benchmarks/README.md) · [Install](https://liamding.cc/svg-verify-mcp/#install) · [Generators and ComfyUI](#generated-svg-and-comfyui) · [Mesh Repair MCP](https://github.com/alphadl/mesh-repair-mcp)

[![Release](https://img.shields.io/github/v/release/alphadl/svg-verify-mcp)](https://github.com/alphadl/svg-verify-mcp/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/svg-verify-mcp?logo=pypi&logoColor=white)](https://pypi.org/project/svg-verify-mcp/)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-0.1.1-166a59)](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.alphadl%2Fsvg-verify-mcp/versions/0.1.1)
[![CI](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml)
[![License](https://img.shields.io/badge/license-MIT-137466)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-225588)](pyproject.toml)
[![Real SVGs](https://img.shields.io/badge/real_SVGs-100-006b6e)](benchmarks/manifest.json)

### Turn only the top bolt blue

Both edits change the same 363 pixels inside the target. Check the spare on the right.

| Shared definition · 20 unintended edits | Isolated instance · only one bolt changes |
|:---:|:---:|
| [![All 21 bolts turn blue](examples/shared.svg)](https://liamding.cc/svg-verify-mcp/) | [![Only the top bolt turns blue](examples/isolated.svg)](https://liamding.cc/svg-verify-mcp/) |
| **7,313 pixels changed outside** | **0 pixels changed outside** |

The [source drawing](examples/bolts.svg) uses one definition 21 times. The probe copies the definition, changes a single paint and redirects only the chosen instance. Inkscape 1.4 and librsvg 2.60.0 agreed at 480 × 360. [Explore the difference map](https://liamding.cc/svg-verify-mcp/#demo).

## Install

[Open in Cursor](https://cursor.com/install-mcp?name=svg-verify&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJzdmctdmVyaWZ5LW1jcD09MC4xLjEiLCJzdmctdmVyaWZ5LW1jcCJdfQ%3D%3D) · [Open in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522svg-verify%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522svg-verify-mcp%253D%253D0.1.1%2522%252C%2522svg-verify-mcp%2522%255D%257D) · [Claude Desktop](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.1.1/svg-verify-mcp.mcpb) · [Install guide](integrations/install/README.md) · [ComfyUI nodes](integrations/comfyui/README.md) · [Examples](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.1.1/svg-verify-examples.zip)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Inkscape](https://inkscape.org/release/) first. The editor links open a confirmation prompt. For Codex or Claude Code, run **one** command inside a trusted project. Setup runs an MCP self-test and preserves existing settings.

```sh
uvx --from svg-verify-mcp==0.1.1 svg-verify setup codex
uvx --from svg-verify-mcp==0.1.1 svg-verify setup claude
```

The [public installation test](https://github.com/alphadl/svg-verify-mcp/actions/runs/53159220537/job/164615956711) exercises the installed wheel, uvx and the desktop server command over stdio. The default server starts with a drawing in `~/svg-verify-workspace`. For a different folder, pass `--workspace ./assets` to setup. The Claude Desktop extension asks you to select a folder. [Try a prompt](#use-with-an-agent).

### Run it locally

Install Python 3.10+ and **Inkscape**. Check that `inkscape --version` works in the same terminal. On Ubuntu, `sudo apt install inkscape librsvg2-bin` installs both engines. The CLI uses Inkscape by default. Add `--cross` to also require librsvg.

```sh
python -m pip install svg-verify-mcp==0.1.1
svg-verify doctor
svg-verify demo --out review
```

Open `review/shared/report.html` and `review/isolated/report.html`. The demo succeeds when it **rejects** the shared edit and **accepts** the isolated one. It runs offline with the bundled drawing. No account, GPU or model required.

The doctor launches the installed server over stdio, discovers five tools and verifies one isolated edit on a temporary drawing. Use `svg-verify doctor --cross` to test both renderers.

Every `--out` folder must be new. Without it, results go to stdout as JSON and the working files are discarded. The original stays untouched.

## Generated SVG and ComfyUI

Put verification between a generator and a save or handoff step. Both adapters accept a static SVG, a single raw or fenced response, or a folder of SVGs. Inspect `summary.json` for per-file evidence. A rejected file gets a report without a candidate.

```sh
svg-verify-generated --source unlimited-svg output-vllm.svg --out baidu-check --cross
svg-verify-generated --source qwen-svg lilac.svg --out qwen-check --cross
```

- **[Baidu Unlimited-SVG](integrations/generators/README.md#baidu-unlimited-svg)** — 51 of 60 published gallery files passed the two-renderer round trip. Four failed input checks. Five changed during export. These are the same 60 files included in the benchmark below.
- **[Qwen-SVG](integrations/generators/README.md#qwen-svg)** — Verify static artwork. Add `--require-text` to reject files without nonempty native SVG text. [Both pinned illustrations](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157754093/job/164611129297) survived export. Neither contains native text, so a text replacement task would need a different source.
- **[ComfyUI](integrations/comfyui/README.md)** — [Download five nodes](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.1.1/ComfyUI-SVGVerify.zip), try the [canvas demo](integrations/comfyui/probe-demo.json), or connect the [Unlimited-SVG API workflow](integrations/comfyui/baidu-api.json). The [ComfyUI 0.50.0 CPU queue](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157515063) passed three published model outputs, caught an outside change and blocked a failed edit downstream.

To install the nodes, use ComfyUI’s Python for the package installation above, then run the following from outside the source tree. Restart ComfyUI and drag `probe-demo.json` from the installed folder onto the canvas.

```sh
python -m svg_verify.comfyui.install --custom-nodes /path/to/ComfyUI/custom_nodes
```

These independent integrations check existing output files. The tests use public examples without running model inference. They measure file behavior, not model quality.

## Check a file

```sh
svg-verify check drawing.svg
svg-verify targets drawing.svg
svg-verify export drawing.svg --out export-review --cross
```

- **check** inspects the supported static profile, page dimensions, duplicate IDs, local links and use cycles. This step does not render the drawing.
- **targets** lists existing drawable IDs and approximate Inkscape bounds. Review the box before approving it. If the input lacks IDs, try `targets` on a verified plain export.
- **export** saves a plain SVG with Inkscape, reopens the bytes and checks the page, native text, original IDs, ordered use references and every rendered pixel.

### Try a specific edit

From a repository checkout, these commands exercise the two bundled drawings.

```sh
svg-verify probe examples/bolts.svg --target target --op fill \
  --from-color '#ad7d44' --value '#0568ff' --box 226,46,254,74 --out bolt-review --cross

svg-verify probe examples/price.svg --target price --op text \
  --value '$1,299' --box 15,45,270,124 --out price-review
```

A box is **left, top, right, bottom** in page pixels at 96 dpi, with the right and bottom edges excluded. Coordinates start at the upper left. Leave room for the replacement. A whole-page box provides no protection outside the target.

Paint probes support `fill` and `stroke` using six-digit hex values. On a shared `use`, select one explicit paint with `--from-color`. Ambiguous paints and nested IDs require an explicit edit. A pass requires changed pixels showing the requested RGB within two levels per channel. Blends can require review. Text probes require an editable leaf `text` or `tspan`, retained characters and measurable bounds inside the page.

### Review an agent's output

```sh
svg-verify verify examples/bolts.svg examples/shared.svg --box 226,46,254,74 --out rejected
svg-verify verify examples/bolts.svg examples/isolated.svg --box 226,46,254,74 --out accepted
```

The first command intentionally exits 1. By default, `verify` establishes **locality**. It requires a visible change inside the box and zero changes outside. A wrong number inside the box can pass this test. Supply `--expect approved.svg` to also require the approved appearance and native text. Use `export` separately to check the edited file after saving.

## Read the evidence

| Exit | Status | Meaning |
|---:|---|---|
| 0 | `ready` | The requested checks passed. For a saved probe or export, also require `export_verified: true`. |
| 1 | `failed` | A requirement failed or the file is outside the supported profile. Inspect the reasons. |
| 2 | `error` | Check the arguments, input path or output folder. |
| 3 | `needs_review` | The available evidence is inconclusive or a required renderer was unavailable. |

The offline HTML report includes PNG previews. `report.json` records hashes, changed pixel counts, bounding boxes, versions and reasons. In edit diffs, green means changed inside, red means changed outside and yellow outlines the box. A candidate may be saved for diagnosis even when it fails. **Never use file existence as a pass.**

## Use with an agent

After installation, run the following in a trusted project directory. Substitute `claude`, `cursor` or `vscode` for `codex` as needed. Existing config files stay intact. Add `--dry-run` for a preview.

```sh
svg-verify setup codex --launcher installed
```

The default server creates `~/svg-verify-workspace` and seeds it with `bolts.svg` if absent. For a custom workspace, use a dedicated existing folder. Replace the example absolute path below and ensure the client can find both the server and Inkscape.

```json
{
  "mcpServers": {
    "svg-verify": {
      "command": "svg-verify-mcp",
      "args": ["--workspace", "/absolute/path/to/assets"]
    }
  }
}
```

The stdio server exposes `svg_check`, `svg_targets`, `svg_test_editability`, `svg_verify_edit` and `svg_verify_export`. File paths must be relative to the workspace. The server rejects traversal, symbolic links and existing output folders. Omit `out` for an in-memory result. Set `cross` to true to require both engines.

> In bolts.svg, recolor only the top bolt with ID target from #ad7d44 to #0568ff. Keep changes within [226, 46, 254, 74]. Test a copy, save evidence in bolt-review and report any changes outside the box. Only deliver the candidate if the task and the saved export both pass.

## Python

```python
from svg_verify import svg_test_editability

result = svg_test_editability(
    "examples/bolts.svg", target="target", op="fill", value="#0568ff",
    from_color="#ad7d44", box=[226, 46, 254, 74], cross=True, out="python-review",
)
if result["status"] == "ready" and result["export_verified"] is True:
    print("python-review/candidate.svg")
else:
    print(result["reasons"])
```

## 100 real SVG files

| Check | Result |
|---|---:|
| Static profile passed | 96 / 100 |
| Inkscape export verified by both renderers | 91 / 100 |
| Selected edit verified | 76 / 95 attempted · 76 / 100 total |
| Allowed-only control accepted | 95 / 95 |
| Injected outside edit detected by both engines | 95 / 95 |

The 0.1.1 regression run reproduced the [recorded JSON](benchmarks/results.json) byte for byte. Four files failed input checks and one had no eligible bounded target. Among the 95 attempted edits, 12 failed and 7 lacked enough visible paint evidence. [Read the method and limitations](benchmarks/README.md).

The [pinned inputs](benchmarks/manifest.json) include 60 public examples from Baidu's Unlimited-SVG gallery and 40 files from Observable Plot, Tabler Icons, OpenMoji and flag-icons. The [per-file results](benchmarks/results.json) include every blocked case. The edit targets are selected by a fixed rule. The injected controls are synthetic changes to real documents. These counts do not estimate general model accuracy or performance on arbitrary user edits.

## Limits and safe use

- This version covers static UTF-8 SVG up to 8 MiB, 8,192 px per side and 16 megapixels. Scripts, animation, external references, embedded images, DTDs, foreign objects and some CSS are outside the profile.
- Each engine compares its own before and after renders at the selected page resolution. Cross-checks do not require different engines to produce identical images. Fonts, renderer versions and anti-aliasing can affect results. A single changed channel counts.
- A pass covers one requested operation. It cannot verify design intent, engineering dimensions, missing glyphs, hidden changes, every kind of clipping or editability in Figma, Illustrator or PowerPoint.
- Use trusted inputs and current renderers. Input checks and subprocess limits do not provide system isolation. Use a locked-down environment without network access or secrets for untrusted files. Keep reports private when the art or text is confidential.

[Contribute a test](CONTRIBUTING.md) · [MIT license](LICENSE) · [3D companion](https://github.com/alphadl/mesh-repair-mcp)
