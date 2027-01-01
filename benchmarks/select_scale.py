"""Extend SVG 100 deterministically from four pinned upstream tar.gz snapshots."""
import hashlib
import json
import re
import sys
import tarfile
from pathlib import Path

from benchmarks.fetch import MAX_BYTES, manifest


def select(directory):
    rows = manifest()
    known = {r["sha256"] for r in rows}
    for category, count in (("plot", 300), ("emoji", 200), ("icon", 250), ("flag", 150)):
        seed = next(r for r in rows if r["category"] == category)
        base = seed["url"].rsplit("/", 1)[0] + "/"
        prefix = base.split("/", 6)[6]
        # Only ordinary direct children of the original upstream directory.
        with tarfile.open(directory / (category + ".tgz")) as archive:
            files = {f.name.split("/", 1)[1]: archive.extractfile(f).read() for f in archive
                     if f.isfile() and 0 < f.size <= MAX_BYTES and "/" in f.name
                     and f.name.split("/", 1)[1].startswith(prefix) and f.name.endswith(".svg")}
            paths = [p for p in files if re.fullmatch(re.escape(prefix) + r"[A-Za-z0-9_.-]+\.svg", p)]
            i = 0
            for path in sorted(paths, key=lambda p: hashlib.sha256(p.encode()).digest()):
                data = files[path]
                digest = hashlib.sha256(data).hexdigest()
                if digest in known:
                    continue
                known.add(digest)
                i += 1
                entry = dict(seed, id=f"extra-{category}-{i:03d}", url=base + path[len(prefix):], sha256=digest)
                rows.append(entry)
                (directory / "corpus" / (entry["id"] + ".svg")).write_bytes(data)
                if i == count:
                    break
            if i != count:
                raise ValueError(f"Found only {i} files for {category}")
        print(category, i, flush=True)
        (directory / ("selected-" + category + ".json")).write_text(
            json.dumps(rows[-count:], indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    select(Path(sys.argv[1]))
