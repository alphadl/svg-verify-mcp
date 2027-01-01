# What happens on the next edit?

[Compare the renders](https://liamding.cc/svg-verify-mcp/edits/) · [All 234 edits](../docs/edits/results.json) · [11 single-setting tests](../docs/edits/minimal.json) · [39 inline pairs](../docs/edits/flags.json)

In [fruitSales.svg](https://github.com/observablehq/plot/blob/fddb8ce10b4a7dc459038321178d02ffa53dc2e8/test/output/fruitSales.svg), the first rectangle draws the bottom bar. Try highlighting it.

```js
svg.querySelector('[aria-label="bar"] > :first-child')
   .setAttribute('fill', '#e54c2c')
```

On the source, 10,811 pixels changed. SVGO's default preset combined all four bars into one path. The selector still found one element. This time 23,218 pixels changed, including 12,407 outside the intended bar. Inkscape, librsvg, resvg and Chromium all gave those counts at 640 × 140. Every renderer matched its own source before the edit.

## What counted

We selected all 234 [SVG 1000](SCALE.md) rows with zero changed pixels in all four renderers and a structural finding. These are 157 flags, 61 Plot charts, 10 OpenMoji images and 6 Unlimited-SVG outputs. For each, we defined one downstream editing task. These are constructed tasks on real files, chosen after seeing the audit. They do not establish what any particular user intended or measure the defect rate of an optimizer. Combining paths can be useful for static delivery.

| Result | Files | What happened |
|---|---:|---|
| More shapes changed | 7 | The selected element now drew multiple marks. The new edit covered all intended pixels and more. |
| Wrong tick | 4 | One text element still matched. The new edit missed every intended pixel and changed another label. |
| Internal lookup failed | 63 | 45 ID lookups and 18 structural selectors no longer found their target. A different selector may still work. |
| Whole-flag lookup failed | 118 | The external root ID disappeared. This does not imply a loss of internal geometry. |
| Same result | 31 | All four edited renders matched. |
| Renderer disagreement | 9 | A clip transform changed the source in three engines and had no effect in Inkscape. |
| No visible source edit | 2 | No renderer saw a change in the source. |

Only the first two rows count toward the **11 silent mis-edits**. These are 11 files, including similar examples, from one chart library. The original structural checks identified candidates. They did not predict the exact edits or directly diagnose all eleven. The additional tests are benchmark scripts. The v0.6.0 API is unchanged.

### How we picked an edit

- For Plot, [the selector list](plot_ops.py) picks the first eligible mark, axis title or frame. Four log-scale charts have an explicit operation to populate the first empty tick. In [metroInequality.svg](https://github.com/observablehq/plot/blob/fddb8ce10b4a7dc459038321178d02ffa53dc2e8/test/output/metroInequality.svg), the third of 18 labels should read `400k`. Six text nodes survive optimization. Writing to the third now replaces `1M`. Files 152 and 193 replace `10` with `3`, and 166 replaces `1` with `0.8`. These selectors are examples of external dependencies. Plot makes no such guarantee here.
- For OpenMoji, dim the named color layer. On other drawings, use the first eligible internal ID in document order to adjust opacity, a gradient stop or a clipping transform. If none qualifies, try the root ID. [The runner](edit_replay.py) records the exact selector, attribute and value. A missing or ambiguous target leaves the document unchanged.
- The same selector and value are replayed on the validated, XML-serialized source, default output and custom output at the pinned dimensions. We compare exact RGBA within each engine. Spill is the set of pixels changed on the default export but untouched by the source edit. A miss is the reverse. A pre-edit mismatch aborts the run. A failed render never counts as a match. Three Chromium cases needed a retry in this run. All 936 file/engine records are present.
- In [results.json](../docs/edits/results.json), `hits` and `bytes` follow source, default, custom order. `pixels` uses the listed engine and field orders. The two final columns compare custom to source before and after editing. `customMatch` requires an unambiguous custom hit, a visible source edit in every engine and exact agreement both times. Join by ID to [the original audit](../docs/audit/) for the source URLs and input hashes. The explorer reuses a single PNG wherever measured pixels coincide. Tick underlines are annotations on the page.

## Smallest tested change

For the seven color edits, disable one plugin in the default preset.

```js
export default {
  plugins: [{
    name: 'preset-default',
    params: { overrides: { mergePaths: false } }
  }]
}
```

For the four tick edits, use `removeEmptyText: false` instead. [These runs](edit_minimal.py) change only one setting per chart. All eleven matched before and after in all four engines. The 11 files totalled 137,828 bytes originally, 66,870 by default and 79,615 with the individual overrides. The apple chart went from 1,975 to 2,167 bytes. The tick example went from 11,050 to 11,697.

For comparison, a [single configuration](edit_preset.mjs) disables five plugins on all 234 files. It keeps IDs, separate paths, groups, basic shapes and empty text in these examples. It passed the tested edit on the 11 mis-edits, the 63 internal lookups, the 118 root lookups and the 31 already working edits. Exclude the nine mixed and two invisible source edits from this claim. Total bytes went from 5,602,144 at source to 4,355,132 by default or 4,423,680 with all five overrides. Keep an editable master and test the operations your app actually uses.

## A separate test for inline icons

Take the 39 flags with both ID and reference findings. Render each on its own, then place it on the right of a 1280 × 480 SVG with Myanmar on the left. For Myanmar itself, use Hong Kong on the left. This is a fixed set of ordered pairs. The 39 files are already in the 234.

All 39 default outputs matched in isolation. With a shared ID namespace, 25 pairs changed on the right in resvg. [Myanmar](https://github.com/lipis/flag-icons/blob/800b69b1fdc022f14592d15ee4335d1db3b0f723/flags/4x3/mm.svg) and [Hong Kong](https://github.com/lipis/flag-icons/blob/800b69b1fdc022f14592d15ee4335d1db3b0f723/flags/4x3/hk.svg) both used `#a` for different paths. Four petals disappeared, changing 24,913 pixels. Renaming just the right-hand `a` and its local references restored all 25 pairs. All 39 also matched with the five overrides. [The pair runner](inline_flags.py) uses a literal replacement limited to these pinned files. Use unique prefixes for general inline composition. The flag-icons repository ships its own SVGO configuration. The reproduction used a separate default pass.

## Can the optimized file still produce its official outline?

OpenMoji’s [export script](https://github.com/hfg-gmuend/openmoji/blob/122132b88b586f31f75e50794908a81c9718314e/helpers/lib/export-svg-black.js#L14-L20) removes layers by ID to turn a color icon into an outline. That gives us a reference for the edit. Compare this [color icon](https://github.com/hfg-gmuend/openmoji/blob/122132b88b586f31f75e50794908a81c9718314e/color/svg/1F1EF-1F1F5.svg) with its [outline](https://github.com/hfg-gmuend/openmoji/blob/122132b88b586f31f75e50794908a81c9718314e/black/svg/1F1EF-1F1F5.svg).

We repeated the selection and removal step on all ten OpenMoji files in the 234. All ten looked the same after optimization. On the default exports the selector found no layers, so the icons stayed in color. The originals and the five-override exports each matched all ten official outlines in both librsvg and resvg at 72 × 72. We added the optimization step ourselves and did not run OpenMoji’s full build.

This is a separate operation on the same files. It adds no cases to the eleven chart edits. In [the ten records](../docs/edits/outlines.json), each triple follows source, default and five-override order. Before editing, we compare each render with the original color icon. After editing, we compare it with the official outline from the same commit.

## Replay

Follow [SVG 1000 setup](SCALE.md#replay) through the creation of `../run/corpus` and `../run/optimized`. Use a fresh run directory and the same [SVGO checkout](https://github.com/svg/svgo/tree/8b555c50e2e53be34d99afa1db61c6be5d9d1311). From the repository root run the following in Bash.

```sh
set -e
node benchmarks/edit_preset.mjs "$SVGO" ../run/corpus ../run/kept
mkdir -p ../run/images
for engine in inkscape librsvg resvg chromium; do
  python -m benchmarks.edit_replay ../run "$engine" --images "../run/images/$engine" > "../run/$engine.jsonl"
done
python -m benchmarks.edit_summary ../run > ../run/results.json
python -m benchmarks.edit_minimal ../run "$SVGO" > ../run/minimal.json
python -m benchmarks.inline_flags ../run ../run/images > ../run/flags.json
```

For the additional outline check, set `OPENMOJI` to a local [OpenMoji checkout](https://github.com/hfg-gmuend/openmoji/tree/122132b88b586f31f75e50794908a81c9718314e) at the linked commit. Run `python -m benchmarks.outline_export ../run "$OPENMOJI/black/svg" > ../run/outlines.json` and compare the result with the published records, including the reference hashes.

The single-override check uses the published 11 cases and requires their original and default pixel counts to reproduce. Font, renderer or host differences may fail this check. The chart illustrations use librsvg and the flag pair uses resvg. [Image credits and permissions](../docs/edits/NOTICE.txt).
