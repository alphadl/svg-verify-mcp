# SVG Verify MCP benchmarks

## SVG 1000

We ran the default SVGO preset on [1,000 real SVGs](https://liamding.cc/svg-verify-mcp/audit/). The v0.5.0 wheel and v0.6.0 agreed on all 1,000 static input checks and on exact pixel counts in both shared renderers for all 960 comparable pairs. The other 40 originals included 36 charts outside the static profile, three duplicate-ID documents and one unresolved reference. All remain in the results.

| Check on the same 960 pairs | Pairs passing |
|---|---:|
| v0.5 and v0.6 · exact Inkscape and librsvg pixels | 549 |
| v0.6 · also exact in resvg and Chromium | 284 |
| v0.6 · also retain the checked editing and accessibility hooks | 50 |

The extra renderers flagged **265** differences that the first two missed. None of those extra differences crossed the 1% screen described in the method. In **[234 more cases](https://liamding.cc/svg-verify-mcp/audit/?signal=invisible#files)**, all four renders matched, yet the document structure changed. A removed ID might break your editor or be an intentional optimization. Check the affected hooks before accepting the result. The 910 reviews include tiny raster differences and intentional edits. Do not use the review count to estimate SVGO defects.

### I only wanted to highlight the apples

[![The same edit highlights apples in the source SVG and all four bars after default optimization](../docs/edits/apples.png)](https://liamding.cc/svg-verify-mcp/edits/)

The charts matched pixel for pixel in four renderers. Then we set the fill on the first child of the bar group. SVGO had combined four rectangles into a single path, so all four bars changed color. Keeping the paths separate cost 192 bytes.

We replayed one edit on each of **234** flagged, pixel-identical pairs. **11** edits still matched a single element but changed the wrong pixels. Seven recolored extra marks and four overwrote another tick. Each of those eleven worked with one preset override. We counted missing selectors separately.

[Try the three comparisons](https://liamding.cc/svg-verify-mcp/edits/) · [Method and results](EDITS.md) · [Chart credit](../docs/edits/NOTICE.txt)

We used v0.5's render and diff functions as a baseline. The dedicated optimization command is new in v0.6. [Method, licenses and replay](SCALE.md) · [Summary JSON](scale.json) · [Raw records](../docs/audit/)

**Reference repair held steady.** The direct rerun on the same 60 Unlimited-SVG pairs matched the v0.5 result file byte for byte. Both runs improved 43 files, left 13 unchanged and blocked 4. The 473 accepted edits changed zero pixels outside their approved boxes in either renderer. In a [separate two-step run](linked-repair.json), resolving the duplicate ID in `usvg-people-03` made 24 further paint edits possible. Full-page RGB error fell about 2.89% in both renderers. Edge error rose slightly.

**Can a perfect PNG hide a missing label?** Yes. In [seven synthetic controls](visibility-controls.json), both versions matched the supplied PNGs exactly. v0.5 accepted all four hidden or low-contrast cases. v0.6 held all four for review. Both versions accepted all three visible cases. These controls are separate from the real files.

## v0.5 · Repair against the source image

We ran **v0.4.0 and v0.5.0 on the same 60 Unlimited-SVG pairs**. In both renderers, 33 pages scored better than v0.4, 20 tied and 3 scored worse. Against the original SVGs, 43 improved (up from 38), 13 stayed unchanged and 4 invalid inputs had no score.

| Renderer | Original RGB MAE | v0.4.0 | v0.5.0 | Full-page error reduction, old → new |
|---|---:|---:|---:|---:|
| Inkscape | 8.4326 | 8.3501 | 8.3145 | 0.979% → 1.401% |
| librsvg | 8.5669 | 8.4844 | 8.4489 | 0.963% → 1.378% |

The additional error reduction was **0.42 percentage points in Inkscape and 0.41 in librsvg**. We summed absolute RGB error across all 56 comparable pages on white. Withheld repairs retained their original scores. 21 pages improved by at least 1% in both renderers, up from 17. None matched the reference exactly. These cases informed development.

- **473 edits**, up from 336. The run changed 229 fills, 152 strokes and 11 gradient stops, moved 55 objects and 17 native labels, and added 9 paths. Every accepted file passed export and undo checks. Both engines verified each edit separately with zero changed pixels outside its box.
- **Where it helped.** The new paint measurements supported 128 edits and the visual matcher placed 20 objects. [Scene 01](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-scenes-01#files) went from no accepted repair to 3.19% and 3.16% less page error. No new cubic or tspan edit cleared all checks on the original pairs.
- **Trade-offs.** Three pages had more residual error than v0.4 did, namely [Science 04](https://liamding.cc/svg-verify-mcp/repair/?sample=usvg-science-04#files), Science 10 and CAD 12. We held ambiguous or conflicting movements, even when a displacement could have improved the pixel score. Compared with the original SVGs, each renderer recorded higher edge MAE on 5 pages and more high-error pixels on 2. Inspect the residuals before delivery.

## Controlled faults on gallery copies

The solver received a modified SVG and a PNG of the intact drawing, with no hint about the affected object. [v0.4.0](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/controls-040.json) withheld all 28 trials. v0.5.0 improved 12. These trials are separate from the 60 original pairs.

| Injected fault | Trials | v0.5.0 result |
|---|---:|---|
| [Remove a curved path](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/curve-controls.json) | 10 | 3 partial repairs. Two gained cubic segments and one gained a diagonal. |
| [Shift the last line of text blocks](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/reflow-controls.json) | 12 | 3 copies improved, one fully. Of 60 shifted rows, 8 returned exactly, 52 stayed in place and no other row changed. |
| [Displace an isolated object by 32 px](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/match-controls.json) | 6 | All 6 objects returned to their original positions. Each renderer matched its intact page pixel for pixel. Two other files failed isolation checks before testing. |

[Explore all 60 results](https://liamding.cc/svg-verify-mcp/repair/#evidence) · [Method](https://github.com/alphadl/svg-verify-mcp/tree/v0.5.0/benchmarks) · [Paired comparison](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/versus-040.json) · [Individual probes](https://github.com/alphadl/svg-verify-mcp/blob/v0.5.0/benchmarks/individual.json)

| Gallery category | Original pairs | Improved | Withheld | Blocked | Edits | Page error reduction · Inkscape | Page error reduction · librsvg |
|---|---:|---:|---:|---:|---:|---:|---:|
| nature | 4 | 2 | 1 | 1 | 46 | 1.72% | 1.71% |
| scenes | 3 | 2 | 0 | 1 | 14 | 2.00% | 1.99% |
| people | 3 | 1 | 0 | 2 | 24 | 1.71% | 1.71% |
| calligraphy | 4 | 4 | 0 | 0 | 46 | 0.89% | 0.89% |
| science | 11 | 9 | 2 | 0 | 73 | 1.30% | 1.30% |
| architecture | 10 | 6 | 4 | 0 | 57 | 0.73% | 0.75% |
| charts | 12 | 6 | 6 | 0 | 38 | 0.89% | 0.93% |
| cad | 13 | 13 | 0 | 0 | 175 | 1.65% | 1.52% |

## How to reproduce the run

Use an installed checkout with Inkscape and librsvg on PATH. Run these commands from the repository root. Use fresh destination paths for the output JSON and evidence. Omit `--fetch` for an already populated corpus.

```sh
python -m pip install .
python -m benchmarks.repair ../pairs --fetch --jobs 4 --keep ../evidence --output ../rerun.json
python -m benchmarks.individual --evidence ../evidence --report ../rerun.json --out ../isolated.json
git show v0.4.0:benchmarks/repairs.json > ../baseline.json
python -m benchmarks.versus ../baseline.json ../rerun.json --output ../comparison.json
python -m unittest discover -s tests -p test_repairs_benchmark.py
```

We ran the v0.4.0 benchmark with the published PyPI v0.4.0 wheel against the same local files. Its output matched [the published baseline](https://github.com/alphadl/svg-verify-mcp/blob/v0.4.0/benchmarks/repairs.json) byte for byte. The comparison command pins this digest and verifies both input hashes, alignment, renderer versions and pre-repair metrics for every pair. Use matching renderer builds and fonts. If your environment differs, compare your own run against its original inputs. [Recorded v0.5 measurements](repairs.json) include per-file renderer versions.

The benchmark run verifies the 60 pairs, saves per-file reports and checks every candidate against its recorded digest. The test checks the evidence committed to this repository and its website projection offline. To rebuild the explorer from `benchmarks/repairs.json`, run `python -m scripts.build_repair_site`. Renderer versions, fonts, resampling and system libraries may affect the results.

- **Sampling.** We paired the 60 Unlimited-SVG files in [the existing manifest](manifest.json) with [source rasters](references.json) from the same gallery revision and stem. We verified all 120 SHA-256 digests. These are original gallery outputs, with no new generation or manually corrected inputs. Development included these cases, so they do not constitute a held-out evaluation. [Source and license notes](SOURCES.md) apply. The repository distributes measurements and links only for these gallery images.
- **Alignment.** All files use `--align contain` to center the reference on white at the SVG's page size, preserving aspect ratio without cropping. Eight references needed resizing or padding. Two architecture images have aspect ratios outside the default strict tolerance. Framing, JPEG compression and font differences can affect even a correct drawing.
- **Scoring.** Compare each render with the same reference. Sum absolute differences across all RGB channels on white, divide by three times the number of pixels for MAE, and divide the total decrease by the original error for the relative reduction. Withheld cases contribute their original error twice. Four invalid files have no raster comparison. Local reduction pools only the disjoint, predeclared boxes of accepted changes. The median per-page reduction was 0.65% in Inkscape and 0.65% in librsvg. Inside approved boxes, the reductions were 7.72% and 7.61%. Those boxes differ across versions, so we compare releases by full-page error.

- **Verification.** Both engines must show lower error per box and per page. Raw RGBA changes outside the boxes, altered exact matches, changes to protected text and large regressions on near matches veto a patch. All original nodes and text content remain in place in the DOM. New strokes are appended as named paths. Only specifically selected labels may move. Additional checks compare a plain SVG export with the candidate and a reversed edit with the source in both engines. Version 0.5.0 also reopens the repaired bytes and sets every repaired attribute to a different value in a temporary copy. Paint trials toggle the high bits of the color channels. Position trials halve the applied displacement. The edits run together in disjoint boxes. Both engines must show a nonzero RGBA change per box and zero changes elsewhere or on protected text. Reversing the trial must restore the candidate structure. The SHA-256, values and counts are recorded under `followup`. An independent replay changes each object alone from a fresh copy, including the stroke of each recovered path. It checks that the batch and isolated pixel counts agree. This checks these particular properties and does not establish arbitrary future editability.
- **Scope.** The four blocked inputs had ID or reference errors. For the 13 withheld cases, see the recorded reasons in [repairs.json](repairs.json). No replacement was issued. The checks constrain pixel changes and document structure. They cannot establish design intent or certify the numbers in a chart. Only 3 of 12 charts exposed enough structure for internal checks. No external data tables were supplied.

## Controlled faults

The baseline script verifies every modified SVG and reference PNG digest before scoring the same input with the published v0.4.0 package. These diagnostic experiments use separate modified copies. They never enter the main comparison. The target PNG comes from rendering the intact SVG in Inkscape, so librsvg can have a nonzero residual on the intact drawing.

- [Object placement](match-controls.json) screened eight files for an isolated mark and clear landing. Two failed preflight. For each of the six eligible cases, we displaced one object by 32 px. One inverse transform on the same node restored the entire page pixel for pixel in each renderer. This does not measure general recognition in cluttered images.
- [Curve omissions](curve-controls.json) remove one selected native curved path per file. Two CAD cases gained cubic segments. One scientific diagram gained an oblique segment. None recovered the whole path. Across all ten, total error fell 2.23% and 1.30% relative to the damaged renderings.
- [Multiline offsets](reflow-controls.json) cover 6 eligible files from 10 architecture drawings. Shift the last row of each of 30 blocks by 6 units horizontally or 4 vertically in separate copies. Three of 12 variants improved and one fully recovered. Six horizontal and two vertical offsets were restored exactly. No other rows changed.

```sh
python -m benchmarks.match_controls ../pairs --output ../matches.json
python -m benchmarks.curve_controls ../pairs --output ../curves.json
python -m benchmarks.reflow_controls --corpus ../pairs --output ../reflow.json
python -m venv ../baseline-env
../baseline-env/bin/python -m pip install svg-verify-mcp==0.4.0
../baseline-env/bin/python -I benchmarks/control_baseline.py ../pairs --output ../controls-040.json
```

# SVG Verify MCP v0.2 · Original files

[100 originals](manifest.json) · [Per-file evidence](originals.json) · [Paired text evidence](labels.json) · [Selection and licensing](SOURCES.md)

For each file we verified the original SHA-256 before and after the run, tested an unedited export and measured objects with Inkscape. Anonymous objects get temporary IDs on a working copy only after source validation. The page must render identically after adding the IDs. The input remains untouched.

| Check | Passed | Failed | Review |
|---|---:|---:|---:|
| Original export | 91 / 100 | 9 | 0 |
| Edit with the original region | 75 / 95 | 13 | 7 |
| Edit with an inferred region | 73 / 95 | 13 | 9 |

Discovery located **8,173 candidates across 96 originals**, including **95 of 95** frozen targets. The other four inputs failed static checks. Both edit runs used the same targets and instructions. They differ only in how the allowed region is set.

We also replayed all **27 native text tasks** once in English and once in Chinese without an ID or a box. Each language produced **19 ready**, 4 failed and 4 for review. No passing result targeted a different object. These are paired literal replacements on the same 27 tasks.

| Source | Files | Candidates | Exports ready | Frozen tasks | Fixed ready | Inferred ready |
|---|---:|---:|---:|---:|---:|---:|
| Unlimited-SVG gallery | 60 | 6,337 | 51 | 56 | 38 | 37 |
| Observable Plot | 12 | 1,619 | 12 | 12 | 11 | 10 |
| Tabler Icons | 10 | 39 | 10 | 10 | 10 | 10 |
| OpenMoji | 10 | 118 | 10 | 10 | 9 | 9 |
| flag-icons | 8 | 60 | 8 | 7 | 7 | 7 |
| **Total** | **100** | **8,173** | **91** | **95** | **75** | **73** |

### What the replay measures

- The v0.1 selection used tree traversal indices. We map each frozen index back to its discovered object and send an instruction with its ID through the normal editor on the raw original. The editor must discover the target again. No IDs are manually added to inputs. These 95 tasks measure execution with known targets. They do not measure unaided intent inference. Three duplicate-ID inputs and one missing reference remain blocked. The Canadian flag is discoverable but had no frozen task.
- The fixed and inferred runs use the same replacement as before, either `7` or `#0969da`. The fixed run reuses the original allowed box. Inferred bounds start with the source and, for text, the layout of the requested value. The observed difference never determines the box. We did not retry with new targets or expand boxes to fit observed changes.
- Both Inkscape 1.4 and librsvg 2.60.0 must see a local change, zero outside changes, visible ink or paint evidence, a stable export and a successful second edit on the saved bytes. Each engine compares its own renders. We verified the saved file hash and that no candidate was written for a rejected or undecided edit. A diagnostic hash in a failed row can refer to a temporary internal export.
- In the fixed run the one previously passing task now blocked is `usvg-architecture-10`. Both renderers found two solid ink pixels without visible contribution. This is a conservative signal, insufficient to conclude a character was unreadable. With inferred bounds, `usvg-charts-12` changes 31 pixels outside the region during the second edit. The proposed region overlaps another label in `plot-autoconnectedscatterplot` and `usvg-cad-02`, so the latter two require review.
- The additional text-only test uses the source string to build `Replace "…" with "7"` and `把“…”改成“7”` with no object ID or box. The historical target is used to source the literal and score the outcome. Each request starts again on the raw original. Results are paired across languages. This is a controlled grammar test, with no human prompts or model inference.
- The 95 paired controls described below belong to v0.1. The new clipping, partial occlusion, hidden overlay and follow-up controls live in [the regression tests](../tests/test_proof.py).

### Reproduce v0.2

Use the exact renderer and font environment when comparing pixel counts. Results may differ with other versions and fallback fonts. Install the package and both renderers, then use fresh output paths.

```sh
python benchmarks/fetch.py --out ../corpus
python benchmarks/fetch.py --out ../corpus --check
python -m benchmarks.originals ../corpus --jobs 4 --output ../originals.json
python -m benchmarks.labels ../corpus --jobs 2 --output ../labels.json
```

## Historical v0.1 benchmark

Use [the v0.1 source](https://github.com/alphadl/svg-verify-mcp/tree/v0.1.0) for the historical procedure below. Later verification rules have changed.

[Manifest with pinned sources](manifest.json) · [Per-file results](results.json) · [Selection and licensing notes](SOURCES.md)

This is a test of a local workflow on a curated set. The assets come from public repositories. No new inference was performed. We ran Inkscape 1.4 and librsvg 2.60.0 on Linux at the natural page dimensions. Each renderer compared its own transparent RGBA output with zero tolerated changed pixels outside the box.

| Source | Files | Static checks passed | Export passed | Probes run | Probes passed |
|---|---:|---:|---:|---:|---:|
| Unlimited-SVG gallery | 60 | 56 | 51 | 56 | 39 |
| Observable Plot | 12 | 12 | 12 | 12 | 11 |
| Tabler Icons | 10 | 10 | 10 | 10 | 10 |
| OpenMoji | 10 | 10 | 10 | 10 | 9 |
| flag-icons | 8 | 8 | 8 | 7 | 7 |
| **Total** | **100** | **96** | **91** | **95** | **76** |

### What passes mean

1. **Static checks.** The entire manifest is checked. Three documents contained duplicate IDs and one had an unresolved local reference. The verifier refused to render these four. They count as export failures and remain visible in the results.
2. **Round trip.** For the 96 accepted documents, save through Inkscape's plain SVG writer. Compare page geometry, native text, original IDs, ordered use references and pixels on disk. Five accepted inputs failed this check. For example, `usvg-architecture-01` retained 23 text elements. Inkscape showed 0 changed pixels while librsvg showed 5,099 after saving. The native text strings also differed.
3. **Probe.** On a separate copy, assign temporary IDs to eligible unnamed leaves and measure visual bounds with Inkscape. Alternate a preference for text or a painted shape by manifest index. Choose a box close to 5% of the page after padding, excluding boxes over 80%. Skip empty geometry and non-drawing definitions. The Canadian flag had no eligible bounded target. No retries or selection by success.
4. Replace the selected text with `7` or paint with `#0969da`. Reopen the saved file and require the specified value, a visible in-box change, zero outside changes, and no rendering drift from the staged edit. Paint also needs local RGB evidence. Text needs measured bounds within the page. **23/27** text, **27/37** fill and **26/31** stroke probes passed. Of 95 probes, 12 failed and 7 needed review because the requested paint could not be confirmed. A document may support other edits even when its selected probe fails.

### Paired controls

For every eligible target, add a small green square inside its approved box. Compare a second version containing the same square plus a magenta square in a protected corner. Both marks have an explicit `stroke="none"` to avoid inheriting an outline. In an earlier dry run five Tabler marks inherited a stroke and visibly crossed their boxes. Those controls were corrected before repeating the full run, without relaxing the verifier.

Both engines detected out-of-box changes on **95/95** negative controls. The in-box-only version passed on **95/95** positive controls. An injected change counts as detected only when both renderers see changed pixels inside and outside. All 95 negative controls were rejected.

These are deliberate, high-contrast edits on real files. They do not measure sensitivity to subtle changes, wrong content inside the box, occluded objects or arbitrary human edits. The synthetic controls run separately from the paint and text probes. Neither the pass counts nor differences between collections should be interpreted as a model ranking.

### Repeat

Install the project, Inkscape and librsvg. Run from the repository root. Initial materialization needs network access. Subsequent runs can use the verified cache offline. Fonts, tool versions and font fallback can change exact results.

```sh
python benchmarks/fetch.py --out ../corpus
python benchmarks/fetch.py --out ../corpus --check
python -m benchmarks.run ../corpus --jobs 2 --output ../rerun.json
```

The downloader checks 100 distinct source digests. `run.py` checks them again, retains the input order and writes a summary plus each target, region, reason and per-engine result. It performs no uploads. Use a new output path to preserve existing results.
