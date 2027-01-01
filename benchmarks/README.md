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
