# SVG Verify MCP · 100-file run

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
