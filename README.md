<img align="right" src="docs/mark.svg" width="60" height="60" alt="">

# SVG Verify MCP

[![Release](https://img.shields.io/github/v/release/alphadl/svg-verify-mcp)](https://github.com/alphadl/svg-verify-mcp/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/svg-verify-mcp?logo=pypi&logoColor=white)](https://pypi.org/project/svg-verify-mcp/)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-latest-166a59)](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.alphadl%2Fsvg-verify-mcp/versions/latest)
[![CI](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml)
[![License](https://img.shields.io/badge/license-MIT-137466)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-225588)](pyproject.toml)
[![Real SVGs](https://img.shields.io/badge/real_SVGs-100-006b6e)](benchmarks/manifest.json)

**Edit one object in an SVG. Check that the change is visible, everything outside its box stayed the same, and the saved object can still be edited.**

[Try the price picker](https://liamding.cc/svg-verify-mcp/pick/) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh) · [Install](#install) · [100 real SVGs](#100-real-svg-files) · [Agents](#use-with-an-agent) · [ComfyUI](#generated-svg-and-comfyui)

**AI generates. We verify.** A price can change from **$99** to **$1,299** in the XML while a clip hides the last digit. A blue rectangle can cover a red object and look correct until the next edit. [Compare three measured examples](https://liamding.cc/svg-verify-mcp/#price-test). SVG Verify checks the requested change on a copy, reopens it through Inkscape and makes a second, disposable edit to the same object.

## Install

Use Python 3.10+ and put [Inkscape](https://inkscape.org/release/) on PATH. On Ubuntu, `sudo apt install inkscape librsvg2-bin` installs both renderers. Inkscape is the default. Add `--cross` to require librsvg too.

```sh
python -m pip install svg-verify-mcp==0.2.0
svg-verify doctor
```

Doctor starts the MCP server, checks all six tools are present and tests an isolated edit on a temporary drawing. Run `svg-verify doctor --cross` to check both renderers.

### Connect an editor

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.2.0/svg_verify_mcp-0.2.0-py3-none-any.whl) and follow [the installed launcher instructions](#use-with-an-agent). The one-click launchers use the pinned release on PyPI.

[Open in Cursor](https://cursor.com/install-mcp?name=svg-verify&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJzdmctdmVyaWZ5LW1jcD09MC4yLjAiLCJzdmctdmVyaWZ5LW1jcCJdfQ%3D%3D) · [Open in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522svg-verify%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522svg-verify-mcp%253D%253D0.2.0%2522%252C%2522svg-verify-mcp%2522%255D%257D) · [Claude Desktop](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.2.0/svg-verify-mcp.mcpb) · [Install guide](integrations/install/README.md) · [ComfyUI nodes](integrations/comfyui/README.md) · [Examples](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.2.0/svg-verify-examples.zip)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Inkscape](https://inkscape.org/release/) first. The editor links open a confirmation prompt. For Codex or Claude Code, run **one** command inside a trusted project. Setup runs an MCP self-test and preserves existing settings.

```sh
uvx --from svg-verify-mcp==0.2.0 svg-verify setup codex
uvx --from svg-verify-mcp==0.2.0 svg-verify setup claude
```

The [v0.1.1 public installation test](https://github.com/alphadl/svg-verify-mcp/actions/runs/53159220537/job/164615956711) exercised the installed wheel, uvx and the desktop server command over stdio. The default server starts with a drawing in `~/svg-verify-workspace`. For a different folder, pass `--workspace ./assets` to setup. The Claude Desktop extension asks you to select a folder. [Try a prompt](#use-with-an-agent).

## Change the price in one line

Download the [original price card](https://liamding.cc/svg-verify-mcp/pick/price.svg) or use [examples/price.svg](examples/price.svg) from this repository. Run either English or Chinese instruction on the original. The outer single quotes protect the dollar signs in a shell.

```sh
curl -fL https://liamding.cc/svg-verify-mcp/pick/price.svg -o price.svg
svg-verify edit price.svg 'Replace "$99" with "$1,299"' --out price-review
svg-verify edit price.svg '把价格从 $99 改成 $1,299' --out price-review-zh
```

Open `price-review/report.html`. On success, `candidate.svg` contains **$1,299**. The disposable second edit never replaces it. Every `--out` directory must be new. Omit `--out` for JSON on stdout and no saved copy.

The local parser accepts one text, fill or stroke request at a time. Try `Set fill of #price to #0568ff` or `把最右边的矩形填充改成蓝色`. Quote labels with spaces. A missing or ambiguous match needs review. No model or account is required.

## Pick an object visually

[Try the sample picker](https://liamding.cc/svg-verify-mcp/pick/) or use your own file locally. Click the price, type `$1,299`, review the region and confirm. Click again to cycle through overlapping objects.

```sh
svg-verify targets price.svg
svg-verify pick price.svg --out picker
```

Open `picker/index.html` and download `edit-plan.json` next to the original. The offline picker shows a PNG preview. The plan records which object to edit and the SHA-256 of the original bytes. Re-select the object if the source changes, even if only its whitespace changed.

```sh
svg-verify apply price.svg edit-plan.json --out checked-plan
```

For immediate verification from the browser, start a local session and open the printed loopback URL. Each check writes a fresh review directory under `live-picker`. Keep the URL private. Stop with Ctrl+C. Add `--lang zh` for Chinese controls.

```sh
svg-verify pick price.svg --out live-picker --serve
```

Discovery measures eligible objects, including those without IDs. It assigns missing IDs on a working copy and checks the rendered page for changes. Bounds are selection hints. Text regions include the old and proposed bounds. When those bounds intersect another label, review the layout before proceeding.

## Check someone else's edit

Keep the original and the proposed `supplier.svg` side by side. Use the same request or the approved plan to check the proposal.

```sh
svg-verify edit price.svg 'Replace "$99" with "$1,299"' --after supplier.svg --out supplier-check --cross
svg-verify apply price.svg edit-plan.json --after supplier.svg --out plan-check
```

SVG Verify computes the expected change from the original. It checks the submitted value, object identity, native text and rendering, then compares the second edit against the expected response. A missing target, wrong price or overlay can fail even if all changed pixels lie inside the box. For a fixed region, add `--box 15,45,270,124` to `edit`.

### Turn only the top bolt blue

Both edits change the same 363 pixels inside the target. Check the spare on the right.

| Shared definition · 20 unintended edits | Isolated instance · only one bolt changes |
|:---:|:---:|
| [![All 21 bolts turn blue](examples/shared.svg)](https://liamding.cc/svg-verify-mcp/) | [![Only the top bolt turns blue](examples/isolated.svg)](https://liamding.cc/svg-verify-mcp/) |
| **7,313 pixels changed outside** | **0 pixels changed outside** |

The [source drawing](examples/bolts.svg) uses one definition 21 times. The probe copies the definition, changes a single paint and redirects only the chosen instance. Inkscape 1.4 and librsvg 2.60.0 agreed at 480 × 360. [Explore the difference map](https://liamding.cc/svg-verify-mcp/#demo).

```sh
svg-verify demo --out review
```

Open `review/shared/report.html` and `review/isolated/report.html`. This offline demo succeeds when the shared change fails and the isolated edit passes.

## Generated SVG and ComfyUI

Put verification between a generator and a save or handoff step. Both adapters accept a static SVG, a single raw or fenced response, or a folder of SVGs. Inspect `summary.json` for per-file evidence. A rejected file gets a report without a candidate.

```sh
svg-verify-generated --source unlimited-svg output-vllm.svg --out baidu-check --cross
svg-verify-generated --source qwen-svg lilac.svg --out qwen-check --cross
```

- **[Baidu Unlimited-SVG](integrations/generators/README.md#baidu-unlimited-svg)** — In the [v0.1.0 benchmark](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.0/benchmarks), 51 of 60 published gallery files passed the two-renderer round trip. Four failed input checks. Five changed during export. These are the same 60 files included in the benchmark below.
- **[Qwen-SVG](integrations/generators/README.md#qwen-svg)** — Verify static artwork. Add `--require-text` to reject files without nonempty native SVG text. [Both pinned illustrations](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157754093/job/164611129297) survived export. Neither contains native text, so a text replacement task would need a different source.
- **[ComfyUI](integrations/comfyui/README.md)** — [Download five nodes](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.2.0/ComfyUI-SVGVerify.zip), try the [canvas demo](integrations/comfyui/probe-demo.json), or connect the [Unlimited-SVG API workflow](integrations/comfyui/baidu-api.json). The [ComfyUI 0.50.0 CPU queue](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157515063) passed three published model outputs, caught an outside change and blocked a failed edit downstream.

To install the nodes, use ComfyUI’s Python for the package installation above, then run the following from outside the source tree. Restart ComfyUI and drag `probe-demo.json` from the installed folder onto the canvas.

```sh
python -m svg_verify.comfyui.install --custom-nodes /path/to/ComfyUI/custom_nodes
```

These independent integrations check existing output files. The tests use public examples without running model inference. They measure exported file behavior.

## Check a file

```sh
svg-verify check drawing.svg
svg-verify targets drawing.svg
svg-verify export drawing.svg --out export-review --cross
```

- **check** inspects the supported static profile, page dimensions, duplicate IDs, local links and use cycles. This step does not render the drawing.
- **targets** lists named and unnamed candidates with approximate Inkscape bounds. Use `--limit` and `--offset` for large files. A generated ID works with `probe` on the exact original.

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

Paint probes support `fill` and `stroke` using six-digit hex values. On a shared `use`, select one explicit paint with `--from-color`. Ambiguous paints and nested IDs with styles or references can block the edit. A pass requires changed pixels showing the requested RGB within two levels per channel. Blends can require review. Text probes require an editable leaf `text` or `tspan`, retained characters and measurable bounds inside the page.

### Compare appearance and location only

```sh
svg-verify verify examples/bolts.svg examples/shared.svg --box 226,46,254,74 --out rejected
svg-verify verify examples/bolts.svg examples/isolated.svg --box 226,46,254,74 --out accepted
```

The first command intentionally exits 1. By default, `verify` establishes **locality**. It requires a visible change inside the box and zero changes outside. A wrong number inside the box can pass this test. Supply `--expect approved.svg` to also require the approved appearance and native text. Use `export` separately to check the edited file after saving.

## Read the evidence

Inspect the input, edit a copy, compare the changes and reopen the export. Use the verdict for the requested operation. For a new output, check its path and export verification before delivery.

For a shared [Asset Verification Report v0.1](https://liamding.cc/verify/report/v0.1/#svg-failed), download the optional [converter](https://liamding.cc/verify/report/v0.1/convert.py) and run `python convert.py svg report.json` on an SVG edit or apply report. A successful export alone cannot rule out changes outside the target. The converter reads the saved report locally and leaves the original unchanged.

| Exit | Status | Meaning |
|---:|---|---|
| 0 | `ready` | The requested checks passed. For a saved probe or export, also require `export_verified: true`. |
| 1 | `failed` | A requirement failed or the file is outside the supported profile. Inspect the reasons. |
| 2 | `error` | Check the arguments, input path or output folder. |
| 3 | `needs_review` | The available evidence is inconclusive or a required renderer was unavailable. |

For `edit` and `apply`, release only a `ready` result with `export_verified: true` and all five checks ready. These commands withhold the candidate on failure or uncertainty. Low-level `probe` and `export` may retain diagnostic files even on failure.

| Check | Evidence in `report.json` |
|---|---|
| `requested_content` | The intended object retains the requested value. External proposals also match the expected rendering. |
| `locality` | At least one pixel changes inside the region and zero outside. |
| `visibility` | Changed pixels show the requested paint, or isolated text ink contributes to the final image. |
| `export` | The saved copy preserves required structure, text and exact rendered pixels of the staged edit. |
| `reedit` | A second edit on the reopened target changes pixels inside the same region, leaves the exterior unchanged and survives another export. |

For text, the verifier compares a rendering without the target against the saved page and checks solid ink from an isolated rendering with ancestor clips and masks removed. A covered middle digit can fail even if changing the last digit works. Ink below alpha 128 is excluded from this test. A label with no solid ink needs review.

The report records hashes, bounds, engine versions and reasons. In edit diffs, green marks inside changes, red marks outside changes and yellow outlines the box.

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

The stdio server exposes `svg_edit`, `svg_check`, `svg_targets`, `svg_test_editability`, `svg_verify_edit` and `svg_verify_export`. File paths must be relative to the workspace. The server rejects traversal, symbolic links and existing output folders. Omit `out` for an in-memory result. Set `cross` to true to require both engines.

> Use svg_edit on bolts.svg with the request “Set fill of #target from #ad7d44 to #0568ff”. Keep changes within [226, 46, 254, 74]. Save evidence in bolt-review. Report the outside pixel counts for both edits and deliver the candidate only if all checks pass.

For visual selection, call `svg_targets` with `out` to create a picker. Pass the resulting plan path to `svg_edit` in place of a request. Use `after` to check an external proposal.

## Python

```python
from svg_verify import svg_edit

result = svg_edit("price.svg", 'Replace "$99" with "$1,299"', out="python-review")
if result["status"] == "ready" and result["export_verified"] is True:
    print(result["candidate"])
else:
    print(result["reasons"])
```

## 100 real SVG files

The [pinned sources](benchmarks/manifest.json) include 60 Unlimited-SVG gallery examples and 40 files from Observable Plot, Tabler Icons, OpenMoji and flag-icons. The [v0.2 replay](benchmarks/README.md) starts each task from the original bytes and keeps the original target selection. It compares fixed and inferred regions with both renderers.

| Check | Passed | Failed | Review |
|---|---:|---:|---:|
| Original export | 91 / 100 | 9 | 0 |
| Edit with the original region | 75 / 95 | 13 | 7 |
| Edit with an inferred region | 73 / 95 | 13 | 9 |

Discovery located **8,173 candidates across 96 originals**, including **95 of 95** frozen targets. The other four inputs failed static checks. Both edit runs used the same targets and instructions. They differ only in how the allowed region is set.

We also replayed all **27 native text tasks** once in English and once in Chinese without an ID or a box. Each language produced **19 ready**, 4 failed and 4 for review. No passing result targeted a different object. These are paired literal replacements on the same 27 tasks. [Per-file evidence](benchmarks/originals.json) · [Paired text checks](benchmarks/labels.json)

The [historical v0.1.0 run](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.0/benchmarks) verified 91 of 100 exports and 76 of 95 attempted edits under earlier criteria. The paired controls tested deliberate in-box and out-of-box marks. These counts apply to the specified files and tasks only.

## Limits and safe use

- This version covers static UTF-8 SVG up to 8 MiB, 8,192 px per side and 16 megapixels. Scripts, animation, external references, embedded images, DTDs, foreign objects and some CSS are outside the profile.
- Each engine compares its own before and after renders at the selected page resolution. Cross-checks do not require different engines to produce identical images. Fonts, renderer versions and anti-aliasing can affect results. A single changed channel counts.
- A pass covers one requested operation. It cannot verify design intent, engineering dimensions, missing glyphs, hidden changes, every kind of clipping or editability in Figma, Illustrator or PowerPoint.
- Use trusted inputs and current renderers. Input checks and subprocess limits do not provide system isolation. Use a locked-down environment without network access or secrets for untrusted files. Keep reports private when the art or text is confidential.

[Contribute a test](CONTRIBUTING.md) · [MIT license](LICENSE)

## Related projects

[**AlphaDL Verify**](https://liamding.cc/verify/) · [2D and 3D benchmarks](https://liamding.cc/verify/benchmarks/#svg-study) · [Report schema v0.1](https://liamding.cc/verify/report/v0.1/schema.json)

**Working with a 3D model?** [Mesh Repair MCP](https://github.com/alphadl/mesh-repair-mcp) checks mesh defects, repairs a copy and reopens the export to verify its geometry. [Try the 3D demo](https://liamding.cc/mesh-repair-mcp/) · [Installation](https://github.com/alphadl/mesh-repair-mcp#connect-an-mcp-client)
