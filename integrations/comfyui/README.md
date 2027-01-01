# SVG Verify for ComfyUI

The v0.5.0 pack includes five nodes. Try a local edit, compare two drawings or check an SVG produced by a model before saving it. This independent node pack handles static SVG strings. It uses Inkscape on CPU. No model or API key is required for the included local example.

## Install

Install Inkscape and check that `inkscape --version` works in the terminal that launches ComfyUI. Run these commands **with ComfyUI's Python** outside a checkout of the source repository. On a portable Windows install, replace `python` with the path to `python_embeded\python.exe`.

```sh
python -m pip install svg-verify-mcp==0.5.0
python -m svg_verify.comfyui.install --custom-nodes /path/to/ComfyUI/custom_nodes
```

If your package mirror is still updating, install the [release wheel](https://github.com/alphadl/svg-verify-mcp/releases/download/v0.5.0/svg_verify_mcp-0.5.0-py3-none-any.whl).

Restart ComfyUI. Drag `ComfyUI/custom_nodes/ComfyUI-SVG-Verify/probe-demo.json` onto the canvas and run it. The bundled diagram loads from `demo:bolts`. The probe isolates the top bolt and the comparison checks that the rest of the page stayed unchanged. The built-in Preview as Text node shows the comparison report. Connect it to another node's `report_json` to inspect that step. Enable `cross` to require librsvg as well.

From a checkout, install the core with `python -m pip install .`, then run `python integrations/comfyui/install.py --custom-nodes /path/to/ComfyUI/custom_nodes`. For a manual install, first install the release wheel above, then copy this directory to `ComfyUI/custom_nodes/ComfyUI-SVG-Verify`. The pinned requirements file alone requires version 0.5.0 on your package index. Only install one copy. The installer refuses to overwrite an existing directory.

## Nodes

| Node | Inputs and result |
|---|---|
| Load from Input | Enter a single filename in ComfyUI's input directory, or `demo:bolts`. Paths and symbolic links are rejected. |
| Check Structure | Check a string for a supported static document. Returns JSON and a boolean. |
| Test Edit | Supply an ID, text or paint operation and an approved pixel box. Specify the original color for a shared paint. The saved target must also pass a second edit. |
| Compare Edit | Compare before and after strings. Optionally connect an approved SVG to `expected` to check rendered appearance and native text. |
| Export Gate | Save a temporary plain SVG with Inkscape and reopen it. Optional `unlimited_info` checks generation truncation. |

Only Test Edit and Export Gate return a `verified_svg` string. If a check fails or needs review, an execution blocker prevents the candidate from reaching downstream nodes. JSON and status remain available. All intermediate files are temporary. A separate save node decides where to store an accepted result.

To find an ID on an unlabelled drawing, run `svg-verify targets input.svg` locally. Use the exact same source bytes for a generated ID. Use the [CLI picker](https://github.com/alphadl/svg-verify-mcp#pick-an-object-visually) for interactive selection.

Boxes use left, top, right and bottom page pixels, excluding the right and bottom edges. Compare Edit alone tests visible changes within the box and zero outside. Without an approved reference it cannot tell whether the replacement was the right one. No result establishes semantic fidelity to a source image.

## Baidu Unlimited-SVG

The [community adapter](https://github.com/gulucaptain/ComfyUI-Unlimited-SVG/blob/f14fd19eaea7e8920f9bd6aa71d601d5f6469b2d/comfyui/ComfyUI-Unlimited-SVG/nodes.py) exposes `UnlimitedSVGVectorize` outputs as a list of SVG strings on slot 0, image previews on slot 1 and status strings on slot 2. ComfyUI maps the verification node over the list.

1. Connect the generator's `svg` and `info` outputs to Export Gate's `svg` and `unlimited_info`.
2. Connect **only** `verified_svg` to the generator pack's Save SVG node. Remove any direct generator-to-save link.
3. Inspect the report. A connected info string must explicitly say `truncated=False`. A missing connection checks just the file itself.

[baidu-api.json](baidu-api.json) is an API prompt for users who already have that community adapter and a local Unlimited-SVG vLLM endpoint. Replace `example.png`, wrap the graph under a `prompt` key and submit it to the local ComfyUI queue. The API prompt invokes the configured model. The separate [canvas demo](probe-demo.json) runs without a generator. Neither workflow handles animated SVG.

## Compare a saved SVG with its source image

The five nodes check SVG structure, edits and exports. To compare a saved file against the original PNG, JPEG or WebP, run the [repair workflow](https://liamding.cc/svg-verify-mcp/repair/) separately with the CLI. Install librsvg alongside Inkscape and use a fresh output directory.

```sh
svg-verify doctor --cross
svg-verify diagnose output.svg --reference source.png --out diagnosis
svg-verify repair output.svg --reference source.png --out repaired
```

Inspect `repaired/report.html` for remaining differences. A verified improvement writes `repaired/candidate.svg`. The original stays untouched. Automatic corrections cover solid colors and small position errors. Check lettering and other details by eye.

## Reproduce checks

On a fresh CPU ComfyUI installation with this pack installed, run from the SVG Verify MCP repository root.

```sh
python integrations/comfyui/smoke.py --comfy /path/to/ComfyUI
```

The [historical CPU run](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157515063/job/164610371560) used ComfyUI 0.50.0, Inkscape 1.2.2 and librsvg 2.58.0. All three public outputs passed with zero export drift on both engines. The injected shared-paint change was rejected and a missing target blocked the downstream node.

The script starts a temporary loopback server, queues a local edit and a shared-definition error, checks that a downstream node is blocked on failure and stops the server. Add `--tango` to download three hash-pinned [public model outputs](https://github.com/gulucaptain/ComfyUI-Unlimited-SVG/blob/f14fd19eaea7e8920f9bd6aa71d601d5f6469b2d/examples/real/SOURCES.md). All three passed the Export Gate in a direct local run using Inkscape 1.4 and librsvg 2.60.0, with zero changed pixels per engine. These are existing outputs. The smoke test makes no inference requests.

Use trusted files and a private local ComfyUI instance. A static check does not sandbox native renderers. Keep workflow history private if reports or SVG text contain confidential data.
