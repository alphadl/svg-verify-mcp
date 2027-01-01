# SVG Verify MCP v0.4 · Repair against the source image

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

| Gallery category | Original pairs | Improved | Withheld | Blocked | Edits | Page error reduction · Inkscape | Page error reduction · librsvg |
|---|---:|---:|---:|---:|---:|---:|---:|
| nature | 4 | 2 | 1 | 1 | 37 | 1.67% | 1.67% |
| scenes | 3 | 0 | 2 | 1 | 0 | 0.00% | 0.00% |
| people | 3 | 1 | 0 | 2 | 24 | 1.71% | 1.71% |
| calligraphy | 4 | 4 | 0 | 0 | 17 | 0.22% | 0.22% |
| science | 11 | 9 | 2 | 0 | 69 | 1.79% | 1.79% |
| architecture | 10 | 5 | 5 | 0 | 45 | 0.59% | 0.61% |
| charts | 12 | 4 | 8 | 0 | 26 | 0.59% | 0.62% |
| cad | 13 | 13 | 0 | 0 | 118 | 1.49% | 1.38% |

## How to reproduce the run

Use an installed checkout with Inkscape and librsvg on PATH. Run these commands from the repository root. Use fresh destination paths for the output JSON and evidence. Omit `--fetch` for an already populated corpus.

```sh
python -m pip install .
python -m benchmarks.repair ../pairs --fetch --jobs 4 --keep ../evidence --output ../rerun.json
python -m benchmarks.individual --evidence ../evidence --report ../rerun.json --out ../isolated.json
git show v0.3.1:benchmarks/repairs.json > ../baseline.json
python -m benchmarks.versus ../baseline.json ../rerun.json --output ../comparison.json
python -m unittest discover -s tests -p test_repairs_benchmark.py
```

For the comparison above, the published PyPI v0.3.1 wheel ran the v0.3.1 benchmark against the very same local files. Its output matched [the published baseline](https://github.com/alphadl/svg-verify-mcp/blob/v0.3.1/benchmarks/repairs.json) byte for byte. The comparison command pins this digest and verifies both input hashes, alignment, renderer versions and pre-repair metrics for every pair. Use matching renderer builds and fonts. If your environment differs, compare your own run against its original inputs. [Recorded v0.4 measurements](repairs.json) include per-file renderer versions.

The benchmark run verifies the 60 pairs, saves per-file reports and checks every candidate against its recorded digest. The test checks the evidence committed to this repository and its website projection offline. To rebuild the explorer from `benchmarks/repairs.json`, run `python -m scripts.build_repair_site`. Renderer versions, fonts, resampling and system libraries may affect the results.

- **Sampling.** We paired the 60 Unlimited-SVG files in [the existing manifest](manifest.json) with [source rasters](references.json) from the same gallery revision and stem. We verified all 120 SHA-256 digests. These are original gallery outputs, with no new generation or manually corrected inputs. Development included these cases, so they do not constitute a held-out evaluation. [Source and license notes](SOURCES.md) apply. The repository distributes measurements and links only for these gallery images.
- **Alignment.** All files use `--align contain` to center the reference on white at the SVG's page size, preserving aspect ratio without cropping. Eight references needed resizing or padding. Two architecture images have aspect ratios outside the default strict tolerance. Framing, JPEG compression and font differences can affect even a correct drawing.
- **Scoring.** Compare each render with the same reference. Sum absolute differences across all RGB channels on white, divide by three times the number of pixels for MAE, and divide the total decrease by the original error for the relative reduction. Withheld cases contribute their original error twice. Four invalid files have no raster comparison. Local reduction pools only the disjoint, predeclared boxes of accepted changes. The median per-page reduction was 0.44% in Inkscape and 0.42% in librsvg. Inside approved boxes, the reductions were 9.30% and 9.20%. Those boxes differ across versions, so we compare releases by full-page error.

- **Verification.** Both engines must show lower error per box and per page. Raw RGBA changes outside the boxes, altered exact matches, changes to protected text and large regressions on near matches veto a patch. All original nodes and text content remain in place in the DOM. New lines are appended as named paths. Only specifically selected labels may move. Additional checks compare a plain SVG export with the candidate and a reversed edit with the source in both engines. Version 0.4.0 also reopens the repaired bytes and sets every repaired attribute to a different value in a temporary copy. Paint trials toggle the high bits of the color channels. Position trials halve the applied translation. The edits run together in disjoint boxes. Both engines must show a nonzero RGBA change per box and zero changes elsewhere or on protected text. Reversing the trial must restore the candidate structure. The SHA-256, values and counts are recorded under `followup`. An independent replay changes each object alone from a fresh copy, including the stroke of each recovered path. It checks that the batch and isolated pixel counts agree. This checks these particular properties and does not establish arbitrary future editability.
- **Withheld cases.** Thirteen had no confirmed safe gain. Two showed render drift after export or a second edit, two changed native text on export and one changed pixels outside its allowed boxes. Three blocked inputs had duplicate or invalid IDs, and one had a missing reference. No replacement SVG was issued in any of these cases.
- **Limits.** RGB improvement does not prove labels, shapes, geometry or dimensions are correct. Edge MAE increased on 6 of 38 improved pairs in each engine. Inspect the residuals and the drawing at its intended size before delivery.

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
