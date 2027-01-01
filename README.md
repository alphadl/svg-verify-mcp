<a name="svg-verify-mcp--compare--repair"></a>
<img align="right" src="docs/mark.svg" width="60" height="60" alt="">

# SVG Verify MCP

[![PyPI](https://img.shields.io/pypi/v/svg-verify-mcp?logo=pypi&logoColor=white)](https://pypi.org/project/svg-verify-mcp/)
[![CI](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-latest-166a59)](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.alphadl%2Fsvg-verify-mcp/versions/latest)
[![License](https://img.shields.io/badge/license-MIT-137466)](LICENSE)
[![1,000 real SVGs](https://img.shields.io/badge/SVG_benchmark-1%2C000-006b6e)](benchmarks/SCALE.md)

**Repair a generated SVG and keep it editable.** SVG Verify compares it with the reference image, fixes a local copy and tests a second edit.

[**Try the map**](https://liamding.cc/svg-verify-mcp/repair/#map) · [**Replay an edit**](https://liamding.cc/svg-verify-mcp/edits/) · [**Install**](#install) · [**Connect an agent**](#use-with-an-agent) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh)

| Before | After |
|:---:|:---:|
| [![Disconnected stops, uneven labels and a shifted marker](docs/repair/map.svg)](https://liamding.cc/svg-verify-mcp/repair/#map) | [![A fitted Bézier curve, aligned labels and evenly spaced markers](docs/repair/map-fixed.svg)](https://liamding.cc/svg-verify-mcp/repair/#map) |

*This demo restores the missing route as a Bézier path, aligns two editable labels and moves the green marker 41 px left.*

## Install

Use [Python 3.10+](pyproject.toml), [Inkscape](https://inkscape.org/release/) and librsvg. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.6.0
svg-verify doctor --cross
```

`doctor --cross` tests a real edit through MCP. Repair and delivery require both renderers. No model or API key is needed.

<a name="repair-missing-strokes-and-misplaced-objects"></a>

## Repair your own SVG

Start with a static SVG and a PNG, JPEG or WebP of the same artwork. Choose a fresh output folder for each run.

```sh
svg-verify repair drawing.svg --reference original.png --out review
```

Open `review/report.html` to see what changed and where the image still differs. Before using `review/candidate.svg`, check `review/report.json` for `deliverable: true` and `export_verified: true`. Your input stays untouched.

No reference image? [Try a single edit](#verify-a-single-edit) or [check an optimized copy](#check-an-optimized-svg).

<details>
<summary>Reproduce the route map</summary>

```sh
curl -fL https://liamding.cc/svg-verify-mcp/repair/map.svg -o map.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/map.png -o map.png
svg-verify repair map.svg --reference map.png --out route-review
```

Open `route-review/report.html`. On this hand-built example, full-page RGB error fell 91.9% in Inkscape and 91.5% in librsvg. Both measured zero changes outside the four repair regions. The curve ends and glyph edges still differ. [See results on 60 generated SVGs](#60-image-pairs).

To inspect the differences without attempting a repair, run `svg-verify diagnose map.svg --reference map.png --out findings`.

</details>

<details>
<summary>Repair options, protected areas and acceptance checks</summary>

| Evidence | What v0.6 can edit | Where it stops |
|---|---|---|
| A continuous stroke on light paper | Fit a straight segment or an open chain of up to 12 cubic Béziers. Each path has a new ID. | No closed or self-crossing contours, extrapolation across gaps, or tracing near labels and duplicate strokes. |
| Related rows of native text | Align sibling text rows and simple `tspan` rows. Adjust independent x, y or dy values within a 32 px search radius, preserving order, words and fonts. | No word wrapping, OCR, splitting strings or converting text to outlines. Ambiguous and dependent lines stay in place. |
| An object with a distinct silhouette | Compare ink, boundaries, SVG names, referenced shapes and sibling order. Search up to 80 px per axis and refine small edge offsets. | Local matching uses visible evidence and document structure. It cannot identify arbitrary depicted objects or infer intent. |
| A visible color contribution | Temporarily recolor an isolated object to measure its coverage, then fit a bounded solid paint or an unshared gradient stop. | No changes to shared gradient definitions. A blank destination is insufficient evidence to fade a misplaced object. |

The JSON report records `match` (role, appearance, boundary and peer evidence), `layout` (block, row and displacement), `curve` or `appearance` for applicable edits. Rendering determines whether a proposed edit passes.

- **Alignment.** Supply a still PNG, JPEG or WebP of the same artwork. The default `--align strict` resizes to the SVG page and rejects aspect ratios differing by more than 1%. Use `--align contain` to fit and center the full reference on white when the source actually needs padding. Verify the framing first.
- **Older Inkscape builds.** A small probe checks whether SVG 2 `use href` references render. When necessary, the verifier uses equivalent local `xlink:href` links in temporary Inkscape inputs for discovery, rendering and export. The source, candidate and librsvg input retain their original syntax. Use a viewer with native SVG 2 support to open such files directly. Unmeasured text instances block repair.
- **Boundaries.** `--box` limits changes to a page rectangle. Repeat `--protect` to reserve areas such as labels and logos. In MCP, use `protect` with a list of boxes. Use left, top, right, bottom in pixels with exclusive right and bottom edges. `--limit` caps local edits at 24 by default, from 1 to 64.
- **Acceptance.** Each accepted region and the entire page must improve in both renderers. Pixels outside the selected regions and previously exact matches must stay unchanged. The verifier also guards close matches, preserves native text, checks the exported rendering and tests undo on a separate copy. It never embeds the reference as the result.
- **Interpretation.** `improved` means less visual error. `matched` means an exact RGB match at the tested resolution on white. A matching input needs no repair. Use `deliver` to request a checked copy. RGB MAE averages absolute differences across all pixels and three channels on a 0–255 scale. A small error can still hide a wrong digit or disconnected line.

**Try another edit.** SVG Verify tests a new color for each edited paint or recovered stroke and half of each displacement. It makes these changes together on a temporary copy. Both engines must see a change inside every repair box, with none outside the boxes or on protected text. The trial is discarded. See `followup.changed_per_box` in the JSON report. Unmeasured text in hidden groups or linked patterns can block repair.

Inspect residuals before using a result. The automatic repair tools leave words, dimensions and drawing semantics to the reviewer. Use [a specific edit request](#change-the-price-in-one-line) when you know the intended text.

</details>

<details>
<summary>Check chart labels and bar heights against data</summary>

### Repair with chart data

Download [daily.svg](https://liamding.cc/svg-verify-mcp/repair/daily.svg), [daily.png](https://liamding.cc/svg-verify-mcp/repair/daily.png) and [daily.json](https://liamding.cc/svg-verify-mcp/repair/daily.json) into one folder.

```sh
svg-verify diagnose daily.svg --reference daily.png --chart daily.json --out findings
svg-verify repair daily.svg --reference daily.png --chart daily.json --out daily-review
```

Use `--chart` on `diagnose`, `repair` or `deliver`. In Python and MCP, pass the same object as `chart`. A minimal example for the Thursday bar follows.

```json
{"labels":{"thu-value":"120"},"bars":{"thu":120},"zero_y":250,"pixels_per_unit":1,"tolerance_px":1}
```

- **Geometry.** The chart example adds a missing horizontal baseline and keeps all six bars independently editable.
- **Text.** A standalone, unlinked label can move up to 18 page pixels per axis when reference ink identifies a clear destination. The verifier tests whether its ink remains visible in both engines. It preserves the string and font. Use independent tspan rows for multiline alignment. Outlined lettering cannot be reflowed.
- **Charts.** Supply original SVG IDs for exact label strings, calibrated vertical rectangle bars or both. Positive values extend up from `zero_y`. Scale uses page pixels per unit. The default tolerance is 1 px, adjustable from 0 to 8. Unsupported marks and conflicting supplied values block the repair. The tool never rewrites a number to fit an image.
- **Without supplied data**, the verifier checks recognizable tick order and spacing, value ordering and legend links where possible. It locks identified marks against movement. `unknown` means insufficient evidence. `pass` covers only the recorded checks. A structural warning can leave a visual preview with `deliverable: false` and blocks `deliver`. Inspect `chart.checks`, `chart_after` and the residual image.

### Repair the chart

The separate six-month example below exercises color and position changes. Pass [orders.json](examples/orders.json) with `--chart` to check its six current-year bars.

```sh
curl -fL https://liamding.cc/svg-verify-mcp/repair/repair.svg -o repair.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/reference.png -o reference.png
svg-verify repair repair.svg --reference reference.png --out orders-review
```

Open `orders-review/report.html` for the original, reference, repaired rendering and remaining differences. Inspect `orders-review/report.json` for the changed attributes, boxes and per-renderer checks. A verified improvement writes `orders-review/candidate.svg`.

```sh
svg-verify compare repair.svg --reference reference.png --cross --out comparison
svg-verify diagnose repair.svg --reference reference.png --out diagnosis
svg-verify repair repair.svg --reference reference.png --box 380,125,422,270 --protect 555,84,610,108 --out bar-only
svg-verify deliver repair.svg --reference reference.png --max-mae 0 --out checked
```

The third command permits only the April fix and protects the June marker. The final command starts again from the input and requires an exact match on this example. Real scans, compression and font substitution can leave differences even after a useful repair.

</details>

<a name="connect-an-editor"></a>

## Use with an agent

Run setup in a trusted project. For Claude Code, Cursor or VS Code, replace `codex` with `claude`, `cursor` or `vscode`.

```sh
svg-verify setup codex --launcher installed
```

Start a new session and try the bundled `bolts.svg` in `~/svg-verify-workspace`.

> Use `svg_edit` on `bolts.svg` with the request `Set fill of #target from #ad7d44 to #0568ff`. Limit the edit to `[226, 46, 254, 74]`. Save the report in `bolt-review` and tell me whether any pixels changed outside the box.

[Client setup](integrations/install/README.md) · [Claude Desktop](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg-verify-mcp.mcpb) · [ComfyUI](integrations/comfyui/README.md) · [Python](#python)

<details>
<summary>Cursor, VS Code, uvx and custom workspaces</summary>

For the one-click links or commands below, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and both renderers. Choose one launcher. The links open your editor’s confirmation prompt.

[Open in Cursor](https://cursor.com/install-mcp?name=svg-verify&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJzdmctdmVyaWZ5LW1jcD09MC42LjAiLCJzdmctdmVyaWZ5LW1jcCJdfQ%3D%3D) · [Open in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522svg-verify%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522svg-verify-mcp%253D%253D0.6.0%2522%252C%2522svg-verify-mcp%2522%255D%257D)

```sh
uvx --from svg-verify-mcp==0.6.0 svg-verify setup codex
uvx --from svg-verify-mcp==0.6.0 svg-verify setup claude
```

Add `--dry-run` to preview the configuration. If a configuration already exists, setup leaves it intact. Merge the proposed server entry manually. Use `--workspace ./assets` for a dedicated existing folder. Custom folders start without the sample drawing. The Claude Desktop extension asks you to select a folder.

For a manual stdio connection, replace the path below and make sure the client can find `svg-verify-mcp` and the renderers.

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

Use workspace-relative paths. The server rejects traversal, symbolic links and existing output folders. Omit `out` for an in-memory result.

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg_verify_mcp-0.6.0-py3-none-any.whl).

</details>

<details>
<summary>All 13 MCP tools and their CLI commands</summary>

| CLI | MCP tool | Use it to |
|---|---|---|
| `compare` | `svg_compare` | Measure differences from a reference image and draw a heatmap. |
| `diagnose` | `svg_diagnose` | Find nearby objects that could explain a difference. |
| `repair` | `svg_repair` | Repair a copy and check each region and the full page. |
| `deliver` | `svg_deliver` | Also enforce an RGB error limit in both renderers. |
| `check` | `svg_check` | Check the static SVG structure without rendering. |
| `targets`, `pick` | `svg_targets` | Find editable objects or create a visual picker. |
| `edit`, `apply` | `svg_edit` | Apply a request or plan, or check a supplied edit. |
| `probe` | `svg_test_editability` | Test a specific text or paint change on a copy. |
| `verify` | `svg_verify_edit` | Check where a proposed edit changed pixels. |
| `export` | `svg_verify_export` | Reopen the exported file and verify it. |
| `visibility` | `svg_visibility` | Measure how much of each named object is visible. |
| `links` | `svg_repair_links` | Audit references and repair unambiguous duplicate IDs. |
| `optimize-check` | `svg_verify_optimization` | Compare two SVGs in two or four renderers. |

For visual selection, call `svg_targets` with `out` to create a picker. Pass the resulting plan path to `svg_edit` in place of a request. Use `after` to check an external proposal.

For a repair, put [repair.svg](docs/repair/repair.svg) and [reference.png](docs/repair/reference.png) in the workspace.

> Compare repair.svg with reference.png using svg_diagnose. Then run svg_repair with out set to chart-repair. List each changed object, both renderers’ before and after errors, and any pixels changed outside the repair regions.

</details>

<a name="turn-only-the-top-bolt-blue"></a>

## Verify a single edit

Try turning just the top bolt blue. All 21 bolts share one SVG definition, so changing its fill recolors the whole set. The demo also tries giving the top bolt its own copy of the shape.

```sh
svg-verify demo --cross --out bolts-review
```

In both renderers, each edit changed 363 pixels inside the box. Outside it, the shared edit changed **7,313 pixels** and the isolated edit changed **zero**.

<details>
<summary>Compare the two bolt edits</summary>

| Shared definition | Only the top bolt |
|:---:|:---:|
| [![All 21 bolts turn blue](examples/shared.svg)](https://liamding.cc/svg-verify-mcp/) | [![Only the top bolt turns blue](examples/isolated.svg)](https://liamding.cc/svg-verify-mcp/) |
| **7,313 pixels changed outside the box** | **0 pixels changed outside the box** |

Open `bolts-review/shared/report.html` and `bolts-review/isolated/report.html` to inspect the [source drawing](examples/bolts.svg) and the results in both renderers. [Explore the difference map](https://liamding.cc/svg-verify-mcp/#demo).

</details>

<details>
<summary>Change a price, pick a target and check a proposed edit</summary>

### Change the price in one line

A price can change from `$99` to `$1,299` in the XML while a clip hides the last digit. [Compare three measured examples](https://liamding.cc/svg-verify-mcp/#price-test).

Download the [original price card](https://liamding.cc/svg-verify-mcp/pick/price.svg) or use [examples/price.svg](examples/price.svg) from this repository. Run either instruction on the original. The outer single quotes protect the dollar signs in a shell.

```sh
curl -fL https://liamding.cc/svg-verify-mcp/pick/price.svg -o price.svg
svg-verify edit price.svg 'Replace "$99" with "$1,299"' --out price-review
svg-verify edit price.svg '把价格从 $99 改成 $1,299' --out price-review-zh
```

Open `price-review/report.html`. On success, `candidate.svg` contains `$1,299`. The disposable second edit never replaces it. Every `--out` directory must be new. Omit `--out` for JSON on stdout and no saved copy.

The local parser accepts one text, fill or stroke request at a time. Try `Set fill of #price to #0568ff` or `把最右边的矩形填充改成蓝色`. Quote labels with spaces. A missing or ambiguous match needs review. No model or account is required.

### Pick an object visually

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

### Check someone else's edit

Keep the original and the proposed `supplier.svg` side by side. Use the same request or the approved plan to check the proposal.

```sh
svg-verify edit price.svg 'Replace "$99" with "$1,299"' --after supplier.svg --out supplier-check --cross
svg-verify apply price.svg edit-plan.json --after supplier.svg --out plan-check
```

SVG Verify computes the expected change from the original. It checks the submitted value, object identity, native text and rendering, then compares the second edit against the expected response. A missing target, wrong price or overlay can fail even if all changed pixels lie inside the box. For a fixed region, add `--box 15,45,270,124` to `edit`.

</details>

<a name="check-a-file-before-and-after-optimization"></a>
<a name="i-only-wanted-to-highlight-the-apples"></a>

## Check an optimized SVG

[![The same edit highlights apples in the source SVG and all four bars after default optimization](docs/edits/apples.png)](https://liamding.cc/svg-verify-mcp/edits/)

Before the edit, each of four renderers showed identical pixels for the two charts. SVGO had merged the bars into one path, so changing the fill for apples recolored all four. Turning off `mergePaths` kept the bars separate for 192 extra bytes. [Replay the edit](https://liamding.cc/svg-verify-mcp/edits/) · [Chart credit](docs/edits/NOTICE.txt)

Run your optimizer separately, then compare the saved files.

```sh
svg-verify optimize-check original.svg optimized.svg --out diff
```

By default, Inkscape and librsvg each compare their own before and after renders. A single changed RGBA pixel triggers review. SVG Verify also checks text, IDs, classes, references and accessibility attributes. Test any edits that depend on external CSS or scripts separately.

<a name="add-resvg-and-chromium"></a>

<details>
<summary>Add resvg and Chromium for a four-renderer comparison</summary>

The `--four` option applies only to `optimize-check`. Install the extra renderers in the same Python environment.

```sh
python -m pip install 'svg-verify-mcp[renderers]==0.6.0'
python -m playwright install chromium
svg-verify optimize-check original.svg optimized.svg --four --out four-way
```

If you already have Chromium, set `SVG_VERIFY_CHROMIUM` to its executable. Chromium needs a working sandbox. A missing renderer holds the result for review.

In Python, import `svg_visibility`, `svg_repair_links` and `svg_verify_optimization` from `svg_verify`. In MCP, use workspace-relative paths. For the four-engine check pass `{"before":"original.svg","after":"optimized.svg","four":true,"out":"audit"}`. Install the optional dependencies in the environment running the server. Standard one-click launchers use the base package.

</details>

<details>
<summary>Check object visibility and repair duplicate IDs</summary>

```sh
svg-verify visibility daily.svg --id mon-value --id mon --out visible
svg-verify links drawing.svg --out references
```

Use [daily.svg](docs/repair/daily.svg) for the visibility example. With a chart contract, verification also checks required labels and bars before and after repair. The test compares each isolated object with its contribution to the page on white. It requires at least four visible ink pixels and 98% coverage under the [contrast rules](svg_verify/visibility.py). Edge contact, uncertain isolation and unsupported effects trigger review. It does not read or recognize the text. Use up to 32 original IDs within a combined 67,108,864 page-pixel budget.

The `links` command checks fragment references and explicit paint, clip, marker, mask and filter target types. It changes only duplicate ID values whose intended target is unique by type. Ambiguous links and missing targets need human inspection. Check external consumers separately. Only an approved repair creates `candidate.svg`. Check `outcome` for `clean`, `repaired`, `withheld` or `failed`. The source is never overwritten.

</details>

## Benchmarks

<a name="svg-1000"></a>

**[1,000 SVGs optimized with SVGO](https://liamding.cc/svg-verify-mcp/audit/)** · Of 960 comparable pairs, 284 matched pixel for pixel in all four renderers. In [234 of those pairs](https://liamding.cc/svg-verify-mcp/audit/?signal=invisible#files), the structure changed. [Method and exclusions](benchmarks/SCALE.md) · [Raw counts](benchmarks/scale.json)

**[234 edits replayed](benchmarks/EDITS.md)** · We tested one edit per flagged pair separately from `optimize-check`. On **11 Observable Plot charts**, the selector still found one element but changed the wrong pixels. Seven edits recolored extra marks and four overwrote another tick label. A single SVGO setting fixed each case.

<a name="60-image-pairs"></a>

**[60 generated SVGs with reference images](https://liamding.cc/svg-verify-mcp/repair/#evidence)** · On the Unlimited-SVG examples, 43 improved, 13 stayed unchanged and 4 failed input checks. Across 473 edits, both renderers measured **zero pixel changes outside the approved regions**. None matched the reference exactly. [Results and trade-offs](benchmarks/README.md#svg-1000)

<a name="controlled-faults-on-gallery-copies"></a>
<a name="100-real-svg-files"></a>

[Controlled tests](benchmarks/README.md#controlled-faults-on-gallery-copies) · [Earlier export and edit tests](benchmarks/README.md#what-the-replay-measures) · [Sources and licenses](benchmarks/SOURCES.md)

## Project guide

<a name="generated-svg-and-comfyui"></a>

[ComfyUI nodes](integrations/comfyui/README.md) · [Unlimited-SVG](integrations/generators/README.md#baidu-unlimited-svg) · [Qwen-SVG](integrations/generators/README.md#qwen-svg) · [Sample files](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg-verify-examples.zip) · [Latest release](https://github.com/alphadl/svg-verify-mcp/releases/latest)

<details>
<summary>Inspect a file, test a specific edit and verify an export</summary>

### Check a file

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
  --from-color '#ad7d44' --value '#0568ff' --box 226,46,254,74 --out probe-bolt --cross

svg-verify probe examples/price.svg --target price --op text \
  --value '$1,299' --box 15,45,270,124 --out probe-price
```

A box is **left, top, right, bottom** in page pixels at 96 dpi, with the right and bottom edges excluded. Coordinates start at the upper left. Leave room for the replacement. A whole-page box provides no protection outside the target.

Paint probes support `fill` and `stroke` using six-digit hex values. On a shared `use`, select one explicit paint with `--from-color`. Ambiguous paints and nested IDs with styles or references can block the edit. A pass requires changed pixels showing the requested RGB within two levels per channel. Blends can require review. Text probes require an editable leaf `text` or `tspan`, retained characters and measurable bounds inside the page.

### Compare appearance and location only

```sh
svg-verify verify examples/bolts.svg examples/shared.svg --box 226,46,254,74 --out rejected
svg-verify verify examples/bolts.svg examples/isolated.svg --box 226,46,254,74 --out accepted
```

The first command intentionally exits 1. By default, `verify` establishes **locality**. It requires a visible change inside the box and zero changes outside. A wrong number inside the box can pass this test. Supply `--expect approved.svg` to also require the approved appearance and native text. Use `export` separately to check the edited file after saving.

</details>

<a name="python"></a>

<details>
<summary>Python examples</summary>

Use [repair.svg](examples/repair.svg), [reference.png](examples/reference.png) and [price.svg](examples/price.svg) from the examples folder.

```python
from svg_verify import svg_edit, svg_repair

repair = svg_repair("repair.svg", "reference.png", out="python-repair")
if repair["deliverable"] and repair["export_verified"] and repair["candidate"]:
    print(repair["candidate"], repair["edits"])
else:
    print(repair["outcome"], repair["reasons"])

result = svg_edit("price.svg", 'Replace "$99" with "$1,299"', out="python-review")
if result["status"] == "ready" and result["export_verified"] is True:
    print(result["candidate"])
else:
    print(result["reasons"])
```

</details>

<a name="read-the-evidence"></a>

<details>
<summary>Read the report and interpret exit codes</summary>

Use the verdict for the requested operation. A completed comparison can still show differences. For a repair, `improved` means lower error. `matched` means an exact RGB match at the tested resolution on white.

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

For a shared [Asset Verification Report v0.1](https://liamding.cc/verify/report/v0.1/#svg-failed), download the optional [converter](https://liamding.cc/verify/report/v0.1/convert.py) and run `python convert.py svg report.json` on an SVG edit or apply report. A successful export alone cannot rule out changes outside the target. The converter reads the saved report locally and leaves the original unchanged.

</details>

## Limits and safe use

- Use static UTF-8 SVGs up to 8 MiB, 8,192 px per side and 16 megapixels. Scripts, animation, external references, embedded images, DTDs, foreign objects and some CSS are unsupported.
- Reference images can be up to 32 MiB. Comparisons use RGB on white without ICC conversion. Fonts, renderer versions and anti-aliasing affect the results.
- A pass covers one operation at the tested resolution. Check design intent, dimensions and future edits in your target editor.
- Use trusted inputs and current renderers. Isolate untrusted files from the network and secrets. Reports may contain your artwork and text.

<a name="related-projects"></a>

[Contribute a test](CONTRIBUTING.md) · [MIT license](LICENSE) · [AlphaDL Verify](https://liamding.cc/verify/) · [Mesh Repair MCP for 3D models](https://github.com/alphadl/mesh-repair-mcp)
