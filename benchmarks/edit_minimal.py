"""Measure one preset override on each chart where the edit hit the wrong pixels."""
import json
from pathlib import Path
import subprocess
import sys

from .edit_replay import cases, ENGINES, measure, AUDIT
from svg_verify.render import RenderError

NODE = """
import {pathToFileURL} from 'node:url';
import fs from 'node:fs';
const {optimize} = await import(pathToFileURL(process.argv[1]));
const svg = fs.readFileSync(0, 'utf8');
const overrides = {[process.argv[2]]: false};
process.stdout.write(optimize(svg, {plugins: [{name:'preset-default', params:{overrides}}]}).data);
"""


def test_one_setting(run, checkout):
    cases_by_id = {r["id"]: r for r in cases()}
    baseline = json.loads((AUDIT.parent / "edits/results.json").read_text())
    folder = run / "single"
    folder.mkdir()
    output = []
    for r in baseline["rows"]:
        if r["result"] not in ("spill", "retargeted"):
            continue
        key = r["id"]
        row = cases_by_id[key]
        plugin = "mergePaths" if r["result"] == "spill" else "removeEmptyText"
        name = key + ".svg"
        src = (run / "corpus" / name).read_bytes()
        data = subprocess.check_output(["node", "--input-type=module", "-e", NODE,
                                        str((checkout / "lib/svgo-node.js").resolve()), plugin], input=src)
        (folder / name).write_bytes(data)
        pixels = []
        for i, engine in enumerate(ENGINES):
            for attempt in range(4):
                try:
                    rec = measure(row, run, engine, profile="single")
                    break
                except RenderError:
                    if attempt == 3:
                        raise
            if rec["hits"] != [1, 1, 1] or rec["pixels"][:5] != r["pixels"][i][:5]:
                raise ValueError(f"Baseline drift for {key} in {engine}")
            pixels.append(rec["pixels"][5:])
        output.append(dict(id=key, disabled=plugin, bytes=rec["bytes"], sha256=rec["kept"],
                           beforeAfterDifferences=pixels))
    return output


if __name__ == "__main__":
    print(json.dumps(test_one_setting(Path(sys.argv[1]), Path(sys.argv[2])), indent=2))
