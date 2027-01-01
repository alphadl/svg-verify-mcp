# SVG Verify MCP · Compare & Repair

<!-- mcp-name: io.github.alphadl/svg-verify-mcp -->

Recover open curves, align multiline SVG text and match misplaced objects using contours, colors and declared SVG roles. Each local change must survive two renderers, export, undo and a second edit. Local CLI, Python, thirteen MCP tools and five optional ComfyUI nodes.

[Try the route map](https://liamding.cc/svg-verify-mcp/repair/#map). Download map.svg and map.png, then run `svg-verify repair map.svg --reference map.png --out route-review`. Check the residual image. The tool preserves native text and cannot infer missing words or recover arbitrary paths.

[Repair demo](https://liamding.cc/svg-verify-mcp/repair/) · [Try the picker](https://liamding.cc/svg-verify-mcp/pick/) · [中文](https://liamding.cc/svg-verify-mcp/?lang=zh) · [Install guide](https://github.com/alphadl/svg-verify-mcp/blob/v0.6.0/integrations/install/README.md) · [Source](https://github.com/alphadl/svg-verify-mcp)

## Check optimized copies

Compare two files with `svg-verify optimize-check before.svg after.svg --out audit`. Check named objects with `svg-verify visibility daily.svg --id mon-value`. Run `svg-verify links drawing.svg --out refs` to check local targets. Only a verified duplicate-ID repair produces a candidate copy.

The [1,000-file study](https://liamding.cc/svg-verify-mcp/audit/) found 234 pairs with identical pixels in four renderers and changes to editing or accessibility hooks. The optional four-engine mode needs `python -m pip install 'svg-verify-mcp[renderers]==0.6.0'` and `python -m playwright install chromium`. Add `--four` to the optimization command. Repair still requires Inkscape and librsvg.

## Verify the chart data

[Try the daily orders example](https://liamding.cc/svg-verify-mcp/repair/#daily). With its three inputs in one folder, run `svg-verify repair daily.svg --reference daily.png --chart daily.json --out daily-review`. The optional JSON checks native text and calibrated vertical bars by ID. Without external facts, checks are limited to recognizable internal relationships. No OCR or inferred data values are used.

The direct v0.6 repair replay matched v0.5 byte for byte. On [60 Unlimited-SVG pairs](https://liamding.cc/svg-verify-mcp/repair/#evidence), 33 improved over v0.4.0, 20 tied and 3 scored worse. Four invalid inputs had no score. Full-page RGB error fell 1.401% in Inkscape and 1.378% in librsvg from the original SVGs. Both renderers verified all 473 edits individually. Most additional edits were paint adjustments. The [controlled tests](https://liamding.cc/svg-verify-mcp/repair/#controls) measure induced faults separately.

## Repair a chart

Use Python 3.10+ with Inkscape and librsvg on PATH as `inkscape` and `rsvg-convert`. On Ubuntu, run `sudo apt install inkscape librsvg2-bin`.

```sh
python -m pip install svg-verify-mcp==0.6.0
svg-verify doctor --cross
curl -fL https://liamding.cc/svg-verify-mcp/repair/repair.svg -o repair.svg
curl -fL https://liamding.cc/svg-verify-mcp/repair/reference.png -o reference.png
svg-verify repair repair.svg --reference reference.png --out repaired
```

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.6.0/svg_verify_mcp-0.6.0-py3-none-any.whl).

Open `repaired/report.html`. In this **synthetic example**, an April bar needs a different fill and the June marker needs to move 6 px left. A verified improvement writes `repaired/candidate.svg` after both renderers check the changes, the untouched regions and the export. The original stays intact. Both engines also test a new edit in every repaired box on a temporary copy. A repair is withheld if the checker cannot protect visible text.

```sh
svg-verify compare repair.svg --reference reference.png --cross --out comparison
svg-verify diagnose repair.svg --reference reference.png --out diagnosis
svg-verify repair repair.svg --reference reference.png --box 380,125,422,270 --protect 555,84,610,108 --out bar-only
svg-verify deliver repair.svg --reference reference.png --max-mae 0 --out checked
```

Use a still PNG, JPEG or WebP with the same framing. The default alignment rejects aspect ratios differing by more than 1%. Choose `--align contain` to fit the image on white with padding. Boxes use left, top, right and bottom page pixels with exclusive right and bottom edges. Repeat `--protect` for additional areas.

Delivery can enforce a maximum mean absolute RGB error on a 0–255 scale. Zero requires an exact match at the tested resolution. Inspect residuals for missing or incorrect details, especially text. Use the report to review any changes to curves, text positions, object placement and paints.

## Change the price on a copy

```sh
curl -fL https://liamding.cc/svg-verify-mcp/pick/price.svg -o price.svg
svg-verify edit price.svg 'Replace "$99" with "$1,299"' --out review
svg-verify edit price.svg '把价格从 $99 改成 $1,299' --out review-zh
```

Open `review/report.html`. A ready edit saves `candidate.svg` after checking the value, the changed region, visible text ink or paint, export and a second edit on the reopened target. Use a new output folder each time. For an external proposal, add `--after supplier.svg` to `edit`.

## Pick a target

```sh
svg-verify pick price.svg --out picker --serve
```

Open the printed loopback URL, select the price and verify a replacement. Stop with Ctrl+C. For offline selection omit `--serve`, open `picker/index.html` and download the edit plan. Run `svg-verify apply price.svg edit-plan.json --out plan-review` on the exact original.

## Connect a client

Run `svg-verify setup codex --launcher installed` in a trusted project directory. Substitute `claude`, `cursor` or `vscode` as needed. Existing configurations stay intact. The default server creates `~/svg-verify-workspace` with a sample. Use `--workspace` for an existing dedicated folder. Put the chart and reference in the workspace to use `svg_compare`, `svg_diagnose`, `svg_repair` or `svg_deliver`. For a single edit request, use `svg_edit`. Start with `svg_targets` for object discovery.

## Check generated files

```sh
svg-verify-generated --source unlimited-svg output.svg --cross --out baidu-review
svg-verify-generated --source qwen-svg illustration.svg --out qwen-review
```

Use `--require-text` when at least one nonempty native text element is required. Only static files are supported. The checks do not run a generator or infer design intent. Use trusted files and updated renderers. Run unknown files in an isolated environment.

[Generator guide](https://github.com/alphadl/svg-verify-mcp/tree/main/integrations/generators) · [ComfyUI guide](https://github.com/alphadl/svg-verify-mcp/tree/main/integrations/comfyui) · [100-file benchmark](https://github.com/alphadl/svg-verify-mcp/tree/main/benchmarks) · [Mesh Repair MCP](https://github.com/alphadl/mesh-repair-mcp)
