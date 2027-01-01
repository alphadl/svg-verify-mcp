<img align="right" src="docs/mark.svg" width="60" height="60" alt="">

# SVG Verify MCP · Compare & Repair

[![Release](https://img.shields.io/github/v/release/alphadl/svg-verify-mcp)](https://github.com/alphadl/svg-verify-mcp/releases/latest)
[![PyPI](https://img.shields.io/pypi/v/svg-verify-mcp?logo=pypi&logoColor=white)](https://pypi.org/project/svg-verify-mcp/)
[![MCP Registry](https://img.shields.io/badge/MCP_Registry-latest-166a59)](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.alphadl%2Fsvg-verify-mcp/versions/latest)
[![CI](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml/badge.svg)](https://github.com/alphadl/svg-verify-mcp/actions/workflows/test.yml)
[![License](https://img.shields.io/badge/license-MIT-137466)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-225588)](pyproject.toml)
[![Real SVGs](https://img.shields.io/badge/real_SVGs-1000-006b6e)](benchmarks/SCALE.md)

**Repair a generated SVG against its reference image. Keep it editable.** Restore missing strokes, reposition text rows and find misplaced objects by appearance and SVG role. Check that the labels are visible, repair duplicate IDs when the target is clear and [compare optimized files in four renderers](#check-a-file-before-and-after-optimization).

[Replay an edit](https://liamding.cc/svg-verify-mcp/edits/) · [Try the route map](https://liamding.cc/svg-verify-mcp/repair/#map) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh) · [Install](#install) · [1,000 real files · v0.6 vs v0.5](#svg-1000) · [Agents](#use-with-an-agent) · [ComfyUI](#generated-svg-and-comfyui)

| Before · a missing curve and shifted objects | After · four independent edits |
|:---:|:---:|
| [![Disconnected stops, uneven labels and a shifted marker](docs/repair/map.svg)](https://liamding.cc/svg-verify-mcp/repair/#map) | [![A fitted Bézier curve, aligned labels and evenly spaced markers](docs/repair/map-fixed.svg)](https://liamding.cc/svg-verify-mcp/repair/#map) |

In this **authored example**, SVG Verify fitted a cubic Bézier path, adjusted two native text rows and moved the green marker 41 px left. Full-page RGB error fell 91.9% in Inkscape and 91.5% in librsvg. Curve ends and glyph edges still differ. See [the separate 60-pair benchmark](#60-image-pairs) for real results.

## Install

Use Python 3.10+ with [Inkscape](https://inkscape.org/release/) and librsvg on PATH as `inkscape` and `rsvg-convert`. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.6.0
svg-verify doctor --cross
```

Doctor starts the MCP server, checks that all thirteen tools are present and tests a temporary drawing. Comparison and diagnosis use Inkscape by default. Add `--cross` to measure with both renderers. **Repair and delivery always require both.**

## Repair missing strokes and misplaced objects

Use the three commands below to reproduce the route map. Run `svg-verify diagnose map.svg --reference map.png --out findings` for suggestions without writing a repair.

```sh
curl -fL https://liamding.cc/svg-verify-mcp/repair/map.svg -o map.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/map.png -o map.png
svg-verify repair map.svg --reference map.png --out route-review
```

Inspect `route-review/report.html`, the residual map and `candidate.svg`. Use the same arguments with `svg_repair` in MCP or Python. No model download, API key or new dependency is required.

| Evidence | What v0.6 can edit | Where it stops |
|---|---|---|
| A continuous stroke on light paper | Fit a straight segment or an open chain of up to 12 cubic Béziers. Each path has a new ID. | No closed or self-crossing contours, extrapolation across gaps, or tracing near labels and duplicate strokes. |
| Related rows of native text | Align sibling text rows and simple `tspan` rows. Adjust independent x, y or dy values within a 32 px search radius, preserving order, words and fonts. | No word wrapping, OCR, splitting strings or converting text to outlines. Ambiguous and dependent lines stay in place. |
| An object with a distinct silhouette | Compare ink, boundaries, SVG names, referenced shapes and sibling order. Search up to 80 px per axis and refine small edge offsets. | Local matching uses visible evidence and document structure. It cannot identify arbitrary depicted objects or infer intent. |
| A visible color contribution | Temporarily recolor an isolated object to measure its coverage, then fit a bounded solid paint or an unshared gradient stop. | No changes to shared gradient definitions. A blank destination is insufficient evidence to fade a misplaced object. |

The JSON report records `match` (role, appearance, boundary and peer evidence), `layout` (block, row and displacement), `curve` or `appearance` for applicable edits. These describe how a proposal was found. Acceptance depends on actual rendering. An advisory proposal is never applied as such.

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

- **Geometry.** The chart example adds a missing horizontal baseline and keeps all six bars independently editable.
- **Text.** A standalone, unlinked label can move up to 18 page pixels per axis when reference ink identifies a clear destination. The verifier tests whether its ink remains visible in both engines. It preserves the string and font. Use independent tspan rows for multiline alignment. Outlined lettering cannot be reflowed.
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
| `visibility` | `svg_visibility` | Verify visible contributions from the named objects on white. |
| `links` | `svg_repair_links` | Audit references and verify a reversible duplicate-ID repair. |
| `optimize-check` | `svg_verify_optimization` | Inspect a supplied pair in two or four renderers. |
| `compare` | `svg_compare` | Measure the difference and draw a heatmap. A completed comparison can still show errors. |
| `diagnose` | `svg_diagnose` | Locate differences and suggest nearby SVG objects to inspect. Several objects can share a region. |
| `repair` | `svg_repair` | Recover strokes, realign rows, match objects and adjust native paint on a copy. Check each patch and the full page. |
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

**Try another edit.** Version 0.6.0 tests a new color for each edited paint or recovered stroke and half of each displacement. It makes these changes together on a temporary copy. Both engines must see a change inside every repair box, with none outside the boxes or on protected text. The trial is discarded. See `followup.changed_per_box` in the JSON report. Unmeasured text in hidden groups or linked patterns can block repair.

Inspect residuals before using a result. The automatic repair tools leave words, dimensions and drawing semantics to the reviewer. Use [a specific edit request](#change-the-price-in-one-line) when you know the intended text.

## Check a file before and after optimization

Run your optimizer separately. Supply the original and the saved output. Each engine compares its own pair at the source page size. Even one changed RGBA pixel triggers review. The tool also checks native text and runs, IDs, class hooks, titles and descriptions, references, language, ARIA and data attributes. External CSS, JavaScript consumers and every possible future edit are outside the check.

```sh
svg-verify optimize-check original.svg optimized.svg --out diff
svg-verify visibility daily.svg --id mon-value --id mon --out visible
svg-verify links drawing.svg --out references
```

Use [daily.svg](docs/repair/daily.svg) for the visibility example. With a chart contract, verification also checks required labels and bars before and after repair. The test compares each isolated object with its contribution to the page on white. It requires at least four visible ink pixels and 98% coverage under the [contrast rules](svg_verify/visibility.py). Edge contact, uncertain isolation and unsupported effects trigger review. It does not read or recognize the text. Use up to 32 original IDs within a combined 67,108,864 page-pixel budget.

The links command checks fragment references and explicit paint, clip, marker, mask and filter target types. It changes only duplicate ID values whose intended target is unique by type. Ambiguous links and missing targets need human inspection. Check external consumers separately. Only an approved repair creates `candidate.svg`. Check `outcome` for `clean`, `repaired`, `withheld` or `failed`. The source is never overwritten.

### Add resvg and Chromium

The default optimization check requires Inkscape and librsvg. To require all four engines, run the following in the same Python environment. Use a local Chromium executable via `SVG_VERIFY_CHROMIUM` if already installed. Chromium needs a working sandbox. A missing engine holds the result for review. The four-engine option applies to optimization. Reference repairs retain the two original renderers.

```sh
python -m pip install 'svg-verify-mcp[renderers]==0.6.0'
python -m playwright install chromium
svg-verify optimize-check original.svg optimized.svg --four --out four-way
```

In Python, import `svg_visibility`, `svg_repair_links` and `svg_verify_optimization` from `svg_verify`. In MCP, use workspace-relative paths. For the four-engine check pass `{"before":"original.svg","after":"optimized.svg","four":true,"out":"audit"}`. Install the optional dependencies in the environment running the server. Standard one-click launchers use the base package.

## SVG 1000

We ran the default SVGO preset on [1,000 real SVGs](https://liamding.cc/svg-verify-mcp/audit/). The v0.5.0 wheel and v0.6.0 agreed on all 1,000 static input checks and on exact pixel counts in both shared renderers for all 960 comparable pairs. The other 40 originals included 36 charts outside the static profile, three duplicate-ID documents and one unresolved reference. All remain in the results.

| Check on the same 960 pairs | Pairs passing |
|---|---:|
| v0.5 and v0.6 · exact Inkscape and librsvg pixels | 549 |
| v0.6 · also exact in resvg and Chromium | 284 |
| v0.6 · also retain the checked editing and accessibility hooks | 50 |

The extra renderers flagged **265** differences that the first two missed. None of those extra differences crossed the 1% screen described in the method. In **[234 more cases](https://liamding.cc/svg-verify-mcp/audit/?signal=invisible#files)**, all four renders matched, yet the document structure changed. A removed ID might break your editor or be an intentional optimization. Check the affected hooks before accepting the result. The 910 reviews include tiny raster differences and intentional edits. Do not use the review count to estimate SVGO defects.

### I only wanted to highlight the apples

[![The same edit highlights apples in the source SVG and all four bars after default optimization](docs/edits/apples.png)](https://liamding.cc/svg-verify-mcp/edits/)

The charts matched pixel for pixel in four renderers. Then we set the fill on the first child of the bar group. SVGO had combined four rectangles into a single path, so all four bars changed color. Keeping the paths separate cost 192 bytes.

We replayed one edit on each of **234** flagged, pixel-identical pairs. **11** edits still matched a single element but changed the wrong pixels. Seven recolored extra marks and four overwrote another tick. Each of those eleven worked with one preset override. We counted missing selectors separately.

[Try the three comparisons](https://liamding.cc/svg-verify-mcp/edits/) · [Method and results](benchmarks/EDITS.md) · [Chart credit](docs/edits/NOTICE.txt)

We used v0.5's render and diff functions as a baseline. The dedicated optimization command is new in v0.6. [Method, licenses and replay](benchmarks/SCALE.md) · [Summary JSON](benchmarks/scale.json) · [Raw records](docs/audit/)

**Reference repair held steady.** The direct rerun on the same 60 Unlimited-SVG pairs matched the v0.5 result file byte for byte. Both runs improved 43 files, left 13 unchanged and blocked 4. The 473 accepted edits changed zero pixels outside their approved boxes in either renderer. In a [separate two-step run](benchmarks/linked-repair.json), resolving the duplicate ID in `usvg-people-03` made 24 further paint edits possible. Full-page RGB error fell about 2.89% in both renderers. Edge error rose slightly.

**Can a perfect PNG hide a missing label?** Yes. In [seven synthetic controls](benchmarks/visibility-controls.json), both versions matched the supplied PNGs exactly. v0.5 accepted all four hidden or low-contrast cases. v0.6 held all four for review. Both versions accepted all three visible cases. These controls are separate from the real files.

## 60 image pairs

We ran **v0.4.0 and v0.5.0 on the same 60 Unlimited-SVG pairs**. In both renderers, 33 pages scored better than v0.4, 20 tied and 3 scored worse. Against the original SVGs, 43 improved (up from 38), 13 stayed unchanged and 4 invalid inputs had no score.

| Renderer | Original RGB MAE | v0.4.0 | v0.5.0 | Full-page error reduction, old → new |
|---|---:|---:|---:|---:|
| Inkscape | 8.4326 | 8.3501 | 8.3145 | 0.979% → 1.401% |
| librsvg | 8.5669 | 8.4844 | 8.4489 | 0.963% → 1.378% |

The additional error reduction was **0.42 percentage points in Inkscape and 0.41 in librsvg**. We summed absolute RGB error across all 56 comparable pages on white. Withheld repairs retained their original scores. 21 pages improved by at least 1% in both renderers, up from 17. None matched the reference exactly. These cases informed development.

- **473 edits**, up from 336. The run changed 229 fills, 152 strokes and 11 gradient stops, moved 55 objects and 17 native labels, and added 9 paths. Every accepted file passed export and undo checks. Both engines verified each edit separately with zero changed pixels outside its box.
- **Where it helped.** The new paint measurements supported 128 edits and the visual matcher placed 20 objects. [Scene 01](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-scenes-01#files) went from no accepted repair to 3.19% and 3.16% less page error. No new cubic or tspan edit cleared all checks on the original pairs.
- **Trade-offs.** Three pages had more residual error than v0.4 did, namely [Science 04](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-science-04#files), Science 10 and CAD 12. We held ambiguous or conflicting movements, even when a displacement could have improved the pixel score. Compared with the original SVGs, each renderer recorded higher edge MAE on 5 pages and more high-error pixels on 2. Inspect the residuals before delivery.

### Controlled faults on gallery copies

The solver received a modified SVG and a PNG of the intact drawing, with no hint about the affected object. [v0.4.0](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/controls-040.json) withheld all 28 trials. v0.5.0 improved 12. These trials are separate from the 60 original pairs.

| Injected fault | Trials | v0.5.0 result |
|---|---:|---|
| [Remove a curved path](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/curve-controls.json) | 10 | 3 partial repairs. Two gained cubic segments and one gained a diagonal. |
| [Shift the last line of text blocks](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/reflow-controls.json) | 12 | 3 copies improved, one fully. Of 60 shifted rows, 8 returned exactly, 52 stayed in place and no other row changed. |
| [Displace an isolated object by 32 px](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/match-controls.json) | 6 | All 6 objects returned to their original positions. Each renderer matched its intact page pixel for pixel. Two other files failed isolation checks before testing. |

[Explore all 60 results](https://liamding.cc/svg-verify-mcp/repair/#evidence) · [Method](https://github.com/alphadl/svg-verify-mcp/tree/v0.5.0/benchmarks) · [Paired comparison](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/versus-040.json) · [Individual probes](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/individual.json)

## Connect an editor

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg_verify_mcp-0.6.0-py3-none-any.whl) and follow [the installed launcher instructions](#use-with-an-agent). The one-click launchers use the pinned release on PyPI.

[Open in Cursor](https://cursor.com/install-mcp?name=svg-verify&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJzdmctdmVyaWZ5LW1jcD09MC42LjAiLCJzdmctdmVyaWZ5LW1jcCJdfQ%3D%3D) · [Open in VS Code](https://vscode.dev/redirect?url=vscode%3Amcp%2Finstall%3F%257B%2522name%2522%253A%2522svg-verify%2522%252C%2522type%2522%253A%2522stdio%2522%252C%2522command%2522%253A%2522uvx%2522%252C%2522args%2522%253A%255B%2522--from%2522%252C%2522svg-verify-mcp%253D%253D0.6.0%2522%252C%2522svg-verify-mcp%2522%255D%257D) · [Claude Desktop](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg-verify-mcp.mcpb) · [Install guide](integrations/install/README.md) · [ComfyUI nodes](integrations/comfyui/README.md) · [Examples](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg-verify-examples.zip)

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) in addition to the renderers above. The editor links open a confirmation prompt. For Codex or Claude Code, run **one** command inside a trusted project. Setup runs an MCP self-test and preserves existing settings.

```sh
uvx --from svg-verify-mcp==0.6.0 svg-verify setup codex
uvx --from svg-verify-mcp==0.6.0 svg-verify setup claude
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
- **[ComfyUI](integrations/comfyui/README.md)** — [Download five nodes](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/ComfyUI-SVGVerify.zip), try the [canvas demo](integrations/comfyui/probe-demo.json), or connect the [Unlimited-SVG API workflow](integrations/comfyui/baidu-api.json). The [ComfyUI 0.50.0 CPU queue](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157515063) passed three published model outputs, caught an outside change and blocked a failed edit downstream.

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
