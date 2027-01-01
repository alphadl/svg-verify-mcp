# SVG 1000

We kept the [original 100 files](SOURCES.md). We then added 300 Observable Plot charts, 200 color OpenMoji images, 250 outline Tabler icons and 150 flags in 4×3 format. The resulting 1,000 source hashes and URLs are unique. There are **60** published Unlimited-SVG outputs in this set. Only those 60 have paired reference images. No model was run.

## What changed in v0.6

The v0.5.0 wheel supplies the static checker, page and text comparisons, Inkscape and librsvg rasterizers and exact RGBA difference function. The [baseline runner](baseline.py) combines them for this study. It does not manufacture a v0.5 optimizer verdict. v0.6.0 measures the same inputs and adds resvg, Chromium and checks on the document structure. Both versions use the **same** optimized file for each source. The [summary](scale.json) and [per-file data](../docs/audit/) are public.

A review can mean an intentional change. For instance, an optimizer may legitimately shorten a gradient ID that an external editor still needs. Exact RGBA includes changes at transparent edges. The separate counts over 16 use the maximum absolute RGB channel difference after compositing on white. The 1% screen is descriptive only. All acceptance checks still require zero changed pixels. This sample cannot establish a real-world defect rate, a repair success rate for 1,000 images or human readability.

## Recorded run

Of the 960 comparable pairs, 549 had no change in the original two renderers, 284 matched across all four and 50 also passed the structure checks. The 265 additional raster findings were below the 1% screen. A further 234 pairs matched in all four with structural findings. The remaining 40 inputs include 36 unsupported Plot documents and four gallery files with invalid references or IDs. We retried 102 missing Chromium measurements serially after resource pressure during the parallel run. All 102 completed. Each retried row retains the renderer name. All 960 shared-engine count pairs reproduced exactly.

As a negative control, the [first two originals per family](identity.json) each passed unchanged in all four engines. Run `python -m benchmarks.identity ../run/corpus` to repeat those ten comparisons. They are not extra samples.

## Inputs and reuse

Each [chart](selected-plot.json), [emoji](selected-emoji.json), [icon](selected-icon.json) and [flag](selected-flag.json) record pins the same project commit and license as [SVG 100](SOURCES.md). This audit distributes manifests and numeric observations. The separate [edit replay](EDITS.md) includes credited renders of two charts and two flags. Review upstream terms before reusing any graphics. There is no asserted license for the 60 gallery files.

The [selector](select_scale.py) orders paths by the SHA-256 of the UTF-8 repository-relative path. Within each pinned directory it considers direct children with simple ASCII names ending in .svg, between 1 and 2,000,000 bytes. It skips source hashes already in the set. Selection precedes parsing, optimization and rendering. Unsupported documents stay in the denominator. To reconstruct the extra manifests, place the four pinned GitHub source tarballs in a scratch directory as plot.tgz, emoji.tgz, icon.tgz and flag.tgz, create its corpus subdirectory and run `python -m benchmarks.select_scale /path/to/scratch`. For a normal replay just download the pinned inputs below.

## Replay

Use a separate Python environment with the released 0.5.0 wheel for PY05. In the current environment, install this checkout with the renderers extra, Inkscape and librsvg. The published run used Python 3.12, Node 24.24.0 and the default preset from [SVGO at 8b555c5](https://github.com/svg/svgo/tree/8b555c50e2e53be34d99afa1db61c6be5d9d1311). Set SVGO to that checkout with its dependencies installed. Fonts, rasterizers and browser builds affect counts. For Chromium, supply SVG_VERIFY_CHROMIUM or install the browser for Playwright. Keep its sandbox enabled.

```sh
python -m pip install '.[renderers]'
python -m playwright install chromium
mkdir ../run
python benchmarks/fetch.py --scale --out ../run/corpus
python benchmarks/fetch.py --scale --check ../run/corpus
node --max-old-space-size=768 benchmarks/optimize.mjs "$SVGO" ../run/corpus ../run/optimized
"$PY05" -I benchmarks/baseline.py ../run/corpus 2 > ../run/base.jsonl
python -m benchmarks.audit ../run/corpus 1 > ../run/audit.jsonl
python -m benchmarks.complete ../run/corpus < ../run/audit.jsonl > ../run/full.jsonl
python -m benchmarks.summarize_audit ../run/base.jsonl ../run/full.jsonl ../run/data > ../run/scale.json
```

The baseline and current run compare original-size images within each renderer. Unsupported input or output stops the raster check. A failed renderer never counts as a match. The completion step rechecks document structure and source links, retries only missing render measurements serially and requires any previously measured renderer to agree. The join rejects missing rows, different input hashes, different optimized hashes and disagreement on shared renderers. Use one worker on memory-constrained machines.

The ten JSON parts each hold 100 cases in manifest order. `counts` and `large` use Inkscape, librsvg, resvg and Chromium in that order. `base` holds the first two counts measured with v0.5. Null means no measurement. `base_page` and `base_text` record page and native text equality. `findings` lists structural checks requiring review. `links` is a separate audit of the **original** document. A repaired copy is never substituted into the optimizer comparison.

## Independent checks

Run `python -m benchmarks.repair ../pairs --fetch --jobs 2 --output ../pairs-060.json` against the [same paired sources](README.md). The complete v0.6 output matched [the v0.5.0 JSON](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/repairs.json) byte for byte, SHA-256 `4f0a0036ab213faf406427ca5513a9675321dfebf315c3b8710f1990c9a8cdb6`. That comparison uses no chart contract and does not run ID repair first.

[Seven synthetic delivery tests](visibility-controls.json) exercise a different question. Can a required object be hidden when both renderers match a PNG exactly? The [runner](visibility_controls.py) compares both versions with max_mae=0. These tests are excluded from SVG 1000. The [SVGO pull request experiment](https://github.com/svg/svgo/pull/2368) also has a separate protocol. It compares two versions of the optimizer on 56 supported gallery files.

### One extra repair after resolving a collision

In [usvg-people-03](linked-repair.json), the original shared ID identifies a paint server and a group. The group's ID changed on a copy. Both renderers found zero changed pixels on rename, second rename and plain export. The copy then passed 24 local adjustments, 21 fills and 3 strokes. Full-page RGB MAE fell from 36.705 to 35.645 in Inkscape and from 36.747 to 35.687 in librsvg. The edge metric rose slightly in both. This is a separate two-step example, excluded from the direct comparison.

```sh
svg-verify links ../pairs/usvg-people-03.svg --out ../fixed-ids
svg-verify repair ../fixed-ids/candidate.svg --reference ../pairs/usvg-people-03.jpg --align contain --out ../after-links
```
