"""Materialize 100 or 1,000 upstream SVG fixtures, or verify a local copy offline."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_BYTES = 2_000_000
RAW = re.compile(
    r"https://raw\.githubusercontent\.com/([\w.-]+/[\w.-]+)/"
    r"[0-9a-f]{40}/[\w./-]+\.svg", re.ASCII
)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The manifest pins direct URLs. Reject redirects to other resources."""

    def redirect_request(self, *args, **kwargs):
        return None


def manifest(scale=False):
    entries = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    count = 1000 if scale else 100
    if scale:
        for kind in ("plot", "emoji", "icon", "flag"):
            entries.extend(json.loads((HERE / f"selected-{kind}.json").read_text(encoding="utf-8")))
    for key in ("id", "url", "sha256"):
        if len(entries) != count or len({e[key] for e in entries}) != count:
            raise ValueError(f"Expected {count} distinct {key} values")
    for e in entries:
        match = RAW.fullmatch(e["url"])
        if not (
            match
            and match[1] == e["source"]
            and ".." not in e["url"].split("/")
            and re.fullmatch(r"[a-z0-9-]+", e["id"])
            and re.fullmatch(r"[0-9a-f]{64}", e["sha256"])
        ):
            raise ValueError(f"Invalid fixture record {e['id']!r}")
    return entries


def check_hash(content: bytes, entry: dict):
    if len(content) > MAX_BYTES or hashlib.sha256(content).hexdigest() != entry["sha256"]:
        raise ValueError("SHA-256 mismatch or file too large")


def fetch(entry: dict, directory: Path, offline: bool):
    target = directory / (entry["id"] + ".svg")
    if target.is_symlink():
        raise ValueError("Refusing a symbolic link")
    if offline or target.exists():
        if not target.is_file():
            raise ValueError("Missing regular file")
        with target.open("rb") as handle:
            check_hash(handle.read(MAX_BYTES + 1), entry)
        return
    request = urllib.request.Request(entry["url"], headers={"User-Agent": "svg-verify-mcp"})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        data = response.read(MAX_BYTES + 1)
    check_hash(data, entry)
    with target.open("xb") as handle:
        handle.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path)
    parser.add_argument("--out", type=Path, help="Output directory (default: ./corpus)")
    parser.add_argument("--check", action="store_true", help="Check all files without network access")
    parser.add_argument("--scale", action="store_true", help="Use all 1,000 pinned inputs")
    args = parser.parse_args()
    if args.out and args.directory:
        parser.error("Specify either a positional directory or --out")
    directory = args.out or args.directory or Path("corpus")
    fixtures = manifest(args.scale)
    if not args.check:
        directory.mkdir(parents=True, exist_ok=True)

    def run(entry):
        try:
            fetch(entry, directory, args.check)
        except (OSError, ValueError) as exc:
            return f"{entry['id']}: {exc}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        errors = [error for error in pool.map(run, fixtures) if error]
    for error in errors:
        print(error, file=sys.stderr)
    print(f"{len(fixtures) - len(errors)}/{len(fixtures)} verified in {directory}")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
