# SVG 100 · source manifest

[manifest.json](manifest.json) identifies 100 distinct, pre-existing SVG files from five public projects. Each row pins a Git commit and the SHA-256 of the original bytes. The corpus is a stress test of document structures and rendering behavior. It uses a curated sample with no population weights. It cannot estimate model performance or the likelihood of a defect in production.

| Source | Count | Selection | Upstream licensing information |
| --- | ---: | --- | --- |
| [Unlimited-SVG gallery](https://github.com/Unlimited-SVG/Unlimited-SVG.github.io/blob/af72e7fa1dae1b403ddbd2aef156fc0a9e672706/case-gallery/catalog.json) | 60 | All 13 CAD, 12 charts, 11 science and 10 architecture examples, plus the first 4 nature, 3 scenes, 3 people and 4 calligraphy examples in catalog order | NOASSERTION. No explicit asset license found in the gallery repository. |
| [Observable Plot](https://github.com/observablehq/plot/blob/fddb8ce10b4a7dc459038321178d02ffa53dc2e8/LICENSE) | 12 | Existing chart outputs from the upstream regression suite, including financial plots, distributions, arcs and heatmaps | ISC · Observable, Inc. |
| [Tabler Icons](https://github.com/tabler/tabler-icons/blob/c85b1d2a4cb0ec82b50c72473d04876f6dcffe42/LICENSE) | 10 | Outline icons, including a bicycle, bridge and calendar | MIT · Paweł Kuna |
| [OpenMoji](https://github.com/hfg-gmuend/openmoji/blob/122132b88b586f31f75e50794908a81c9718314e/LICENSE.txt) | 10 | Full-color emoji, including plants, objects and animals | CC BY-SA 4.0 · OpenMoji contributors |
| [flag-icons](https://github.com/lipis/flag-icons/blob/800b69b1fdc022f14592d15ee4335d1db3b0f723/LICENSE) | 8 | 4×3 flags for AU, BR, CA, CN, DE, JP, NZ and ZA | MIT · Panayiotis Lipiridis |

The manifest was fixed before running the verifier. The 60 gallery files are published examples. There was no new inference run. The remaining files come from libraries and design projects. The upstream photos, data, marks and artwork may have additional rights. The repository distributes the manifest only. Review upstream terms before reuse. Keep local inputs and derivatives outside your release.

The set contains 53 files with native SVG text elements, 44 with `use` references, 24 with clip paths and 8 with filters. Counts overlap. The presence of a text element says nothing about the editability of a particular label.

## Reproduce the inputs

Run from the repository root. Python uses only the standard library for this step.

```sh
python benchmarks/fetch.py --out ../corpus
python benchmarks/fetch.py --out ../corpus --check
```

The first command accesses raw.githubusercontent.com for missing files only. It refuses to overwrite existing files or accept mismatched data. The second command verifies the 100 manifest entries offline and exits with an error if any are missing or different. Both commands ignore unrelated files in the directory.

To inspect the tank drawing with repeated bolts, open `usvg-cad-01.svg` in the downloaded set. Its source is the first CAD entry in the gallery catalog.
