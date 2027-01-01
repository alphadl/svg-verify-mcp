<img align="right" src="docs/mark.svg" width="60" height="60" alt="">

# SVG Verify MCP · Compare & Repair

[![Release](https://img.shields.io/github/v/release/alphadl/svg-verify-mcp)](https://github.com/alphadl/svg-verify-mcp/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/svg-verify-mcp?logo=pypi&logoColor=white)](https://pypi.org/project/svg-verify-mcp/)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-latest-166a59)](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.alphadl%2Fsvg-verify-mcp/versions/latest)
[![CI](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml)
[![License](https://img.shields.io/badge/license-MIT-137466)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-225588)](pyproject.toml)
[![Real SVGs](https://img.shields.io/badge/real_SVGs-100-006b6e)](benchmarks/manifest.json)

**Repair a generated SVG against its reference image. Keep it editable.** Recover missing lines, reposition native text and check chart values. Inkscape and librsvg verify each local change, the export and another edit on a copy.

[Try the repair](https://liamding.cc/svg-verify-mcp/repair/#daily) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh) · [Install](#install) · [v0.4 vs v0.3.1](#60-image-pairs) · [Pick an object](https://liamding.cc/svg-verify-mcp/pick/) · [Agents](#use-with-an-agent) · [ComfyUI](#generated-svg-and-comfyui)

| Before · missing baseline and misplaced label | After · one new path and two edited objects |
|:---:|:---:|
| [![Thursday's value is too high and the bar is orange](docs/repair/daily.svg)](https://liamding.cc/svg-verify-mcp/repair/#daily) | [![The baseline is restored and Thursday's label is aligned above its blue bar](docs/repair/daily-fixed.svg)](https://liamding.cc/svg-verify-mcp/repair/#daily) |

On this **synthetic chart**, v0.4 restored the baseline, moved Thursday’s 120 down 16 px and restored the blue fill. Six bar heights and six labels matched the [supplied values](docs/repair/daily.json). No pixels changed outside the repair boxes. Inkscape matched the [reference](docs/repair/daily.png) exactly. librsvg retained small differences around the text.

## Install

Use Python 3.10+ with [Inkscape](https://inkscape.org/release/) and librsvg on PATH as `inkscape` and `rsvg-convert`. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.4.0
svg-verify doctor --cross
```

Doctor starts the MCP server, checks that all ten tools are present and tests a temporary drawing. Comparison and diagnosis use Inkscape by default. Add `--cross` to measure with both renderers. **Repair and delivery always require both.**

## Repair with chart data

Download [daily.svg](https://liamding.cc/svg-verify-mcp/repair/daily.svg), [daily.png](https://liamding.cc/svg-verify-mcp/repair/daily.png) and [daily.json](https://liamding.cc/svg-verify-mcp/repair/daily.json) into one folder.

```sh
svg-verify diagnose daily.svg --reference daily.png --chart daily.json --out findings
svg-verify repair daily.svg --reference daily.png --chart daily.json --out daily-review
```

Use `--chart` on `diagnose`, `repair` or `deliver`. In Python and MCP, pass the same object as `chart`. A minimal example for the Thursday bar follows.

```json
{"labels":{"thu-value":"120"},"bars":{"thu":120},"zero_y":250,"pixels_per_unit":1,"tolerance_px":1}
```

- **Geometry.** Strong, continuous evidence on a light background can add a separate horizontal or vertical path. Curves, inferred connections and missing words remain manual.
- **Text.** A simple, unlinked text element can move up to 18 page pixels per axis when reference ink identifies a clear destination. The verifier tests whether its ink remains visible in both engines. It preserves the string and font. Outlined lettering, multi-span reflow and OCR are outside this scope.
- **Charts.** Supply original SVG IDs for exact label strings, calibrated vertical rectangle bars or both. Positive values extend up from `zero_y`. Scale uses page pixels per unit. The default tolerance is 1 px, adjustable from 0 to 8. Unsupported marks and conflicting supplied values block the repair. The tool never rewrites a number to fit an image.
- **Without supplied data**, the verifier checks recognizable tick order and spacing, value ordering and legend links where possible. It locks identified marks against movement. `unknown` means insufficient evidence. `pass` covers only the recorded checks. A structural warning can leave a visual preview with `deliverable: false` and blocks `deliver`. Inspect `chart.checks`, `chart_after` and the residual image.

## Repair the chart

The separate six-month example below exercises color and position changes. Pass [orders.json](examples/orders.json) with `--chart` to check its six current-year bars.

```sh
curl -fL https://liamding.cc/svg-verify-mcp/repair/repair.svg -o repair.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/reference.png -o reference.png
svg-verify repair repair.svg --reference reference.png --out review
```

Open `review/report.html` for the original, reference, repaired rendering and remaining differences. Inspect `review/report.json` for the changed attributes, boxes and per-renderer checks. A verified improvement writes `review/candidate.svg`. The input stays untouched. Choose a new output directory for each command.

| CLI | MCP tool | What it does |
|---|---|---|
| `compare` | `svg_compare` | Measure the difference and draw a heatmap. A completed comparison can still show errors. |
| `diagnose` | `svg_diagnose` | Locate differences and suggest nearby SVG objects to inspect. Several objects can share a region. |
| `repair` | `svg_repair` | Recover straight strokes, move labels or shapes and adjust solid paints on a copy. Check each patch and the full page. |
| `deliver` | `svg_deliver` | Apply the same checks and enforce your maximum mean absolute RGB error in both renderers. |

```sh
svg-verify compare repair.svg --reference reference.png --cross --out comparison
svg-verify diagnose repair.svg --reference reference.png --out diagnosis
svg-verify repair repair.svg --reference reference.png --box 380,125,422,270 --protect 555,84,610,108 --out bar-only
svg-verify deliver repair.svg --reference reference.png --max-mae 0 --out checked
```

The third command permits only the April fix and protects the June marker. The final command starts again from the input and requires an exact match on this example. Real scans, compression and font substitution can leave differences even after a useful repair.

- **Alignment.** Supply a still PNG, JPEG or WebP of the same artwork. The default `--align strict` resizes to the SVG page and rejects aspect ratios differing by more than 1%. Use `--align contain` to fit and center the full reference on white when the source actually needs padding. Verify the framing first.
- **Older Inkscape builds.** A small probe checks whether SVG 2 `use href` references render. When necessary, the verifier uses equivalent local `xlink:href` links in temporary Inkscape inputs for discovery, rendering and export. The source, candidate and librsvg input retain their original syntax. Use a viewer with native SVG 2 support to open such files directly. Unmeasured text instances block repair.
- **Boundaries.** `--box` limits changes to a page rectangle. Repeat `--protect` to reserve areas such as labels and logos. In MCP, use `protect` with a list of boxes. Use left, top, right, bottom in pixels with exclusive right and bottom edges. `--limit` caps local edits at 24 by default, from 1 to 64.
- **Acceptance.** Each accepted region and the entire page must improve in both renderers. Pixels outside the selected regions and previously exact matches must stay unchanged. The verifier also guards close matches, preserves native text, checks the exported rendering and tests undo on a separate copy. It never embeds the reference as the result.
- **Interpretation.** `improved` means less visual error. `matched` means an exact RGB match at the tested resolution on white. A matching input needs no repair. Use `deliver` to request a checked copy. RGB MAE averages absolute differences across all pixels and three channels on a 0–255 scale. A small error can still hide a wrong digit or disconnected line.

**Try another edit.** Version 0.4.0 tests a new color for each repaired fill or stroke and half of each displacement. It makes these changes together on a temporary copy. Both engines must see a change inside every repair box, with none outside the boxes or on protected text. The trial is discarded. See `followup.changed_per_box` in the JSON report. Unmeasured text in hidden groups or linked patterns can block repair.

Inspect residuals before using a result. The automatic repair tools leave words, dimensions and drawing semantics to the reviewer. Use [a specific edit request](#change-the-price-in-one-line) when you know the intended text.

## 60 image pairs

We replayed all **60 Unlimited-SVG pairs** against the published v0.3.1 package and v0.4.0. Both renderers found **24 lower errors, 31 ties and 1 higher error** across 56 comparable files. Each version improved 38 files. v0.4 kept 18 originals unchanged and rejected four invalid SVGs. Seventeen pages improved by at least 1% in both engines, up from 15.

| Renderer | Original RGB MAE | v0.3.1 | v0.4.0 | Full-page error reduction, old → new |
|---|---:|---:|---:|---:|
| Inkscape | 8.4326 | 8.3590 | 8.3501 | 0.873% → 0.979% |
| librsvg | 8.5669 | 8.4933 | 8.4844 | 0.860% → 0.963% |

We sum absolute RGB error on white over all comparable pixels. A withheld repair keeps the original error. The additional gain was about **0.10 percentage points**. No repaired page matched its reference exactly in both engines.

- **336 local edits**, up from 277. The new run added 9 paths, moved 17 native labels and 50 other objects, and changed 165 fills and 95 strokes. All 38 files passed export and undo checks. All 336 edits were exercised individually in both renderers. No pixels changed outside the assigned boxes.
- [Chart 03](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-charts-03#files) recovered two vertical axes. Its page error fell 11.45% and 11.53% from the original, up from 8.12% and 8.18%. [Architecture 04](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-architecture-04#files) gained three native label corrections.
- [Chart 02](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-charts-02#files) was the only loss. Keeping the swatch linked to nine bars cost 3,995 units of summed RGB error in each engine. Only 3 of 12 chart files had enough recognizable structure for internal checks. No external data tables were supplied for this run.
- Edge MAE rose on 6 of 38 improved pages and high-error pixel counts rose on 3, down from 9 and 4 respectively. These gallery cases informed development. The results measure this corpus and rendering setup.

[Explore all 60 results](https://liamding.cc/svg-verify-mcp/repair/#evidence) · [Method](https://github.com/alphadl/svg-verify-mcp/tree/v0.4.0/benchmarks) · [Paired comparison](https://github.com/alphadl/svg-verify-mcp/blob/v0.4.0/benchmarks/versus-031.json) · [Individual probes](https://github.com/alphadl/svg-verify-mcp/blob/v0.4.0/benchmarks/individual.json)

## Connect an editor

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.4.0/svg_verify_mcp-0.4.0-py3-none-any.whl) and follow [the installed launcher instructions](#use-with-an-agent). The one-click launchers use the pinned release on PyPI.

[Open in Cursor](https://cursor.com/install-mcp?name=svg-verify&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJzdmctdmVyaWZ5LW1jcD09MC40LjAiLCJzdmctdmVyaWZ5LW1jcCJdfQ%3D%3D) · [Open in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522svg-verify%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522svg-verify-mcp%253D%253D0.4.0%2522%252C%2522svg-verify-mcp%2522%255D%257D) · [Claude Desktop](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.4.0/svg-verify-mcp.mcpb) · [Install guide](integrations/install/README.md) · [ComfyUI nodes](integrations/comfyui/README.md) · [Examples](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.4.0/svg-verify-examples.zip)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) in addition to the renderers above. The editor links open a confirmation prompt. For Codex or Claude Code, run **one** command inside a trusted project. Setup runs an MCP self-test and preserves existing settings.

```sh
uvx --from svg-verify-mcp==0.4.0 svg-verify setup codex
uvx --from svg-verify-mcp==0.4.0 svg-verify setup claude
```

The default server starts with a drawing in `~/svg-verify-workspace`. For a different folder, pass `--workspace ./assets` to setup. The Claude Desktop extension asks you to select a folder. [Try a prompt](#use-with-an-agent).

## Change the price in one line

A price can change from **$99** to **$1,299** in the XML while a clip hides the last digit. [Compare three measured examples](https://liamding.cc/svg-verify-mcp/#price-test).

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
svg-verify demo --out bolts-review
```

Open `bolts-review/shared/report.html` and `bolts-review/isolated/report.html`. This offline demo succeeds when the shared change fails and the isolated edit passes.

## Generated SVG and ComfyUI

Have the original image? Run `svg-verify repair output.svg --reference original.png --out repaired` on a static generated SVG. The five ComfyUI nodes and the two generator adapters provide separate edit and export checks. Both adapters accept a static SVG, a single raw or fenced response, or a folder of SVGs. Inspect `summary.json` for per-file evidence. A rejected file gets a report without a candidate.

```sh
svg-verify-generated --source unlimited-svg output-vllm.svg --out baidu-check --cross
svg-verify-generated --source qwen-svg lilac.svg --out qwen-check --cross
```

- **[Baidu Unlimited-SVG](integrations/generators/README.md#baidu-unlimited-svg)** — In the [v0.1.0 benchmark](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.0/benchmarks), 51 of 60 published gallery files passed the two-renderer round trip. Four failed input checks. Five changed during export. These are the same 60 files included in the benchmark below.
- **[Qwen-SVG](integrations/generators/README.md#qwen-svg)** — Verify static artwork. Add `--require-text` to reject files without nonempty native SVG text. [Both pinned illustrations](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157754093/job/164611129297) survived export. Neither contains native text, so a text replacement task would need a different source.
- **[ComfyUI](integrations/comfyui/README.md)** — [Download five nodes](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.4.0/ComfyUI-SVGVerify.zip), try the [canvas demo](integrations/comfyui/probe-demo.json), or connect the [Unlimited-SVG API workflow](integrations/comfyui/baidu-api.json). The [ComfyUI 0.50.0 CPU queue](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157515063) passed three published model outputs, caught an outside change and blocked a failed edit downstream.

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

The stdio server exposes the [four reference tools](#repair-the-chart) and six existing tools for inspection and editing, `svg_edit`, `svg_check`, `svg_targets`, `svg_test_editability`, `svg_verify_edit` and `svg_verify_export`. Use workspace-relative paths. The server rejects traversal, symbolic links and existing output folders. Omit `out` for an in-memory result.

Place both chart files in the workspace and try this prompt.

> Compare repair.svg with reference.png using svg_diagnose. Then run svg_repair with out set to chart-repair. List each changed object, both renderers’ before and after errors, and any pixels changed outside the repair regions.

For the bundled plate, try a single edit.

> Use svg_edit on bolts.svg with the request “Set fill of #target from #ad7d44 to #0568ff”. Keep changes within [226, 46, 254, 74]. Save evidence in bolt-review. Report the outside pixel counts for both edits and deliver the candidate only if all checks pass.

For visual selection, call `svg_targets` with `out` to create a picker. Pass the resulting plan path to `svg_edit` in place of a request. Use `after` to check an external proposal.

## Python

```python
from svg_verify import svg_edit, svg_repair

repair = svg_repair("repair.svg", "reference.png", out="python-repair")
if repair["deliverable"] and repair["candidate"]:
    print(repair["candidate"], repair["edits"])
else:
    print(repair["outcome"], repair["reasons"])

result = svg_edit("price.svg", 'Replace "$99" with "$1,299"', out="python-review")
if result["status"] == "ready" and result["export_verified"] is True:
    print(result["candidate"])
else:
    print(result["reasons"])
```

## 100 real SVG files

These historical tests measure export stability and requested edits. See [60 image pairs](#60-image-pairs) for the separate reference comparison.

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

- Use a single reference image up to 32 MiB. Comparisons flatten transparency over white and use decoded RGB values without ICC conversion.
- This version covers static UTF-8 SVG up to 8 MiB, 8,192 px per side and 16 megapixels. Scripts, animation, external references, embedded images, DTDs, foreign objects and some CSS are outside the profile.
- Each engine compares its own before and after renders at the selected page resolution. Cross-checks do not require different engines to produce identical images. Fonts, renderer versions and anti-aliasing can affect results. A single changed channel counts.
- A pass covers one requested operation. It cannot verify design intent, engineering dimensions, missing glyphs, hidden changes, every kind of clipping or editability in Figma, Illustrator or PowerPoint.
- Use trusted inputs and current renderers. Input checks and subprocess limits do not provide system isolation. Use a locked-down environment without network access or secrets for untrusted files. Keep reports private when the art or text is confidential.

[Contribute a test](CONTRIBUTING.md) · [MIT license](LICENSE)

## Related projects

[**AlphaDL Verify**](https://liamding.cc/verify/) · [2D and 3D benchmarks](https://liamding.cc/verify/benchmarks/#svg-study) · [Report schema v0.1](https://liamding.cc/verify/report/v0.1/schema.json)

**Working with a 3D model?** [Mesh Repair MCP](https://github.com/alphadl/mesh-repair-mcp) checks mesh defects, repairs a copy and reopens the export to verify its geometry. [Try the 3D demo](https://liamding.cc/mesh-repair-mcp/) · [Installation](https://github.com/alphadl/mesh-repair-mcp#connect-an-mcp-client)
