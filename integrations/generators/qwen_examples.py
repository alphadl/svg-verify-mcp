"""Fetch just the two static image examples linked from Qwen's public README.

No scripts or media are executed. Do not upload the resulting files or logs
containing request URLs. The official image links have expiring signatures.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

REVISION = "bb976b0b694277c87d0af3d94de572a92c1b2281"
README = f"https://raw.githubusercontent.com/QwenLM/Qwen-SVG/{REVISION}/README.md"
ORIGIN = "ofasys-vgen-shanghai.oss-cn-shanghai.aliyuncs.com"
PATHS = {
    "lilac.svg": "/qwen-svg/add-project-page/97da417-20261208T181654Z/assets/lilac.svg",
    "04spring.svg": "/qwen-svg/github/main/2ab3fa0-20261209T101332Z/assets/04spring.svg",
}
DIGESTS = {
    "lilac.svg": "a509dfef016d74542774ea48b4adc6faa8d1a075f801cb8ead850c0905f3b193",
    "04spring.svg": "a684358ae6db0f08ad7dbb3bb66b27b45a2ab79e7a2564c38186f73ba68c5012",
}
MAX_SIZE = 8 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(url: str, size: int) -> bytes:
    with urllib.request.build_opener(NoRedirect()).open(url, timeout=45) as response:
        data = response.read(size + 1)
    if not 0 < len(data) <= size:
        raise ValueError("Unexpected response size")
    return data


def image_url(text: str, name: str) -> str:
    for url in re.findall(r"\[image source \(SVG\)\]\((https://[^)\s]+)\)", text):
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme == "https" and parts.netloc == ORIGIN
                and parts.path == PATHS[name] and not parts.fragment):
            return url
    raise ValueError("No matching static image link")


def download(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=False)
    samples = []
    readme = None
    for name in PATHS:
        item = {"file": name, "downloaded": False}
        try:
            if readme is None:
                readme = fetch(README, 256 * 1024).decode("utf-8")
            data = fetch(image_url(readme, name), MAX_SIZE)
            if not re.search(br"<svg(?:\s|>)", data[:4096]):
                raise ValueError("Response does not start with SVG")
            if hashlib.sha256(data).hexdigest() != DIGESTS[name]:
                raise ValueError("Unexpected example digest")
            with (out / name).open("xb") as stream:
                stream.write(data)
            item.update(downloaded=True, sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
        except urllib.error.HTTPError as exc:
            item["error"] = f"HTTP {exc.code}"
        except (OSError, ValueError) as exc:
            # A transport exception can contain a signed URL. Report just its type.
            item["error"] = type(exc).__name__
        samples.append(item)
    return {"readme_commit": REVISION, "samples": samples}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Fresh directory")
    args = parser.parse_args()
    try:
        summary = download(args.out)
    except OSError as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2))
    return 0 if all(sample["downloaded"] for sample in summary["samples"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
