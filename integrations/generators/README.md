# Verify static output from Unlimited-SVG and Qwen-SVG

Place this check **after generation, before handing an SVG to another editor**. The adapter reads local files, validates the static profile, exports a copy using Inkscape, reopens the saved bytes and tests the result. It makes no network calls. The generator names select input conventions and diagnostics. They do not establish where a file came from or imply upstream endorsement.

Install SVG Verify MCP and Inkscape. For the examples below also install librsvg. Omit `--cross` for Inkscape alone. Choose a **fresh** review directory each time. The installed command `svg-verify-generated` is equivalent to `python -m svg_verify.generators`.

## Baidu Unlimited-SVG

The [official inference examples](https://github.com/baidu/Unlimited-SVG#inference) write `output.svg` and `output.txt` with Transformers, or `output-vllm.svg` and `output-vllm.txt` with vLLM. Run the appropriate command once the generator has finished.

```sh
svg-verify-generated --source unlimited-svg output.svg --out review-hf --cross
svg-verify-generated --source unlimited-svg output-vllm.svg --out review-vllm --cross
```

If generation stopped before creating the SVG, check the raw response to catch incomplete output.

```sh
svg-verify-generated --source unlimited-svg output-vllm.txt --out review-raw --cross
```

Raw text can contain one complete document, optionally introduced by `SVG:` or `<image> SVG:`, or a single fenced SVG/XML block. Extra prose, multiple documents and truncated code fail closed. The adapter does not add closing tags, unpad the canvas or rename duplicate IDs. The evidence includes counts of use instances and OCR metadata. OCR attributes alone cannot establish that labels can be edited.

**Measured on 60 published gallery files.** Inkscape 1.4 and librsvg 2.60.0 verified 51 exports. The 9 withheld cases comprised three duplicate IDs, one missing local reference and five files with native text or rendered pixel differences after export. The adapter produced 60 reports and 51 candidate files. All 60 dispositions matched the [original export results](../../benchmarks/results.json). This run used pre-existing gallery files without model inference.

To repeat from a repository checkout with the [pinned corpus](../../benchmarks/SOURCES.md), first materialize it, then copy the 60 gallery files to an empty local folder.

```sh
python benchmarks/fetch.py --out ../corpus
mkdir ../baidu-inputs
cp ../corpus/usvg-*.svg ../baidu-inputs/
svg-verify-generated --source unlimited-svg ../baidu-inputs --out ../baidu-checks --cross --jobs 4
```

The last command exits 1 when any file fails. See individual entries in `../baidu-checks/summary.json` before inspecting or passing on a candidate.

## Qwen-SVG

Use static **CodeImage** or **CodeLanguage** source from the [official project](https://github.com/QwenLM/Qwen-SVG). The adapter reports native text, group, gradient and path counts. It also counts paths whose class includes `ink` or `median`. A calligraphic outline can be a valid drawing while remaining unsuitable for text replacement. Add `--require-text` if the job needs at least one nonempty native text element. For a particular label, use an explicit edit probe after export.

```sh
svg-verify-generated --source qwen-svg lilac.svg --out review-illustration --cross
svg-verify-generated --source qwen-svg typeset.svg --out review-words --require-text --cross
```

CodeVideo, CodeAudio, script execution, external assets and mixed animated scenes are outside this adapter. The static profile rejects unsupported elements before rendering. Never open untrusted model output directly in a browser to test it.

**Measured on two public examples.** [The two-renderer run](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157754093/job/164611129297) reopened both exports successfully. `lilac.svg` had 65 paths and ten gradients. `04spring.svg` had 323 paths, including 19 with class `ink` and 149 with class `median`. Both had zero nonempty native text elements. A workflow requiring editable labels would reject them. This is a compatibility check on two files.

An [earlier run](https://github.com/alphadl/svg-verify-mcp/actions/runs/53157515063/job/164610371517) rejected the top-level metadata in `04spring.svg`. The verifier now accepts plain text there and requires that text to survive export. It still blocks nested markup. The downloader checks SHA-256 before writing either file.

The separate, optional sample downloader below is the only networked component here. It retrieves the [pinned Qwen README](https://github.com/QwenLM/Qwen-SVG/blob/bb976b0b694277c87d0af3d94de572a92c1b2281/README.md) and follows exactly two allowlisted static illustration links, `lilac.svg` and `04spring.svg`. Each download is attempted independently. The downloader prints filenames, sizes, SHA-256 and success flags. Signed links can expire or be unavailable. Failed downloads do not count as successful validations. No downloaded artwork is included in this repository.

```sh
python integrations/generators/qwen_examples.py --out ../qwen-images
svg-verify-generated --source qwen-svg ../qwen-images --out ../qwen-checks --cross
```

## Delivery contract

The input is one regular `.svg` file, a single raw or fenced `.txt` or `.md` response, or a flat directory of `.svg` files. Directory mode ignores other extensions and subdirectories. Input files are capped at 8 MiB each. Use `--jobs 1` through `--jobs 8` to control parallelism. The default is one worker.

The CLI prints the same JSON as `OUT/summary.json`. The summary records `total`, `ready`, `failed`, `needs_review` and per-file `items`. Each item includes input hashes, feature counts when available, renderer evidence, reasons and a relative report path. Each numbered directory contains a local report. The candidate path is null unless the status is `ready`, the saved export is verified and the bytes match the recorded digest. Treat missing or incomplete summaries as errors.

| Exit | Interpretation |
|---:|---|
| 0 | Every file passed the requested export checks. |
| 1 | At least one failed. Other verified candidates are listed separately. |
| 2 | Input, output directory or invocation error. |
| 3 | At least one case needs review and none failed outright. |

```python
from pathlib import Path
from svg_verify.generators import verify_generated

out = Path("review")
result = verify_generated("output.svg", source="unlimited-svg", out=out, cross=True)
for item in result["items"]:
    if item["status"] == "ready" and item["export_verified"] and item["candidate"]:
        print(out / item["candidate"])
    else:
        print(item["file"], item["reasons"])
```

A successful export preserves the measured appearance and checked structure. It does not prove agreement with a source bitmap, correct spelling, complete diagrams or editability of an arbitrary object. Use `svg-verify targets` and `svg-verify probe` on the candidate to test a specific edit. Run untrusted input in an isolated environment without network access or secrets and keep local reports private.
