"""Join two independent runs by source and output hashes. Publish measurements only."""
import json
from collections import Counter
from pathlib import Path
import sys

from benchmarks.fetch import manifest
from svg_verify.optimization import ALL


def read(filename):
    rows = [json.loads(line) for line in Path(filename).read_text().splitlines()]
    keyed = {r["id"]: r for r in rows}
    if len(rows) != 1000 or len(keyed) != 1000:
        raise ValueError("Expected 1,000 distinct records")
    return keyed


def merge(entries, older, newer):
    for meta in entries:
        key = meta["id"]
        a, b = older[key], newer[key]
        if meta["sha256"] != a["original"] or any(a[k] != b[k] for k in ("original", "optimized", "source", "output")):
            raise ValueError(f"Incomparable input or static status for {key}")
        base = [a.get(k) for k in ALL[:2]]
        counts = [b["engines"].get(k, {}).get("changed") for k in ALL]
        large = [b["engines"].get(k, {}).get("over_16") for k in ALL]
        if base != counts[:2]:
            raise ValueError(f"Shared-engine counts differ for {key}")
        valid = a["source"] == a["output"] == "ready"
        if valid and (None in counts or None in large):
            raise ValueError(f"Incomplete rendering for {key}")
        verdict = ("needs_review" if any(counts) or b["findings"] else "ready") if valid else "failed"
        if verdict != b["status"]:
            raise ValueError(f"Unexpected verdict for {key}")
        yield dict(id=key, category=meta["category"], url=meta["url"],
                   original=b["original"], optimized=b["optimized"], size=b["size"],
                   source=b["source"], output=b["output"], status=verdict, links=b["links"],
                   base=base, base_text=a.get("text"), base_page=a.get("page"), counts=counts,
                   large=large, findings=b["findings"], retried=b.get("retried", []),
                   issues=b["reasons"] if not valid else [])


def summarize(rows):
    paired = [r for r in rows if r["status"] != "failed"]
    exact = [r for r in paired if not any(r["counts"])]
    exact2 = [r for r in paired if not any(r["base"])]
    return dict(
        real_inputs=len(rows), paired=len(paired),
        source=Counter(r["source"] for r in rows), output=Counter(r["output"] for r in rows),
        statuses=Counter(r["status"] for r in rows), original_links=Counter(r["links"] for r in rows),
        exact_two=len(exact2), exact_four=len(exact),
        extra_render_flags=sum(any(r["counts"][2:]) for r in exact2),
        structure_only=sum(bool(r["findings"]) for r in exact),
        structure=Counter(k for r in paired for k in r["findings"]),
        changed={key:sum(r["counts"][i] > 0 for r in paired) for i, key in enumerate(ALL)},
        over_16_at_least_one_percent={
            key:sum(r["large"][i] * 100 >= r["size"][0] * r["size"][1] for r in paired)
            for i, key in enumerate(ALL)},
        retried=Counter(e for r in rows for e in r["retried"]),
        by_family={family:Counter(r["status"] for r in rows if group(r)==family)
                   for family in sorted(set(map(group, rows)))})


def group(row):
    return "Unlimited-SVG" if row["id"].startswith("usvg-") else row["category"]


if __name__ == "__main__":
    old, new = map(read, sys.argv[1:3])
    target = Path(sys.argv[3])
    target.mkdir(parents=True, exist_ok=True)
    rows = list(merge(manifest(scale=True), old, new))
    stats = summarize(rows)
    stats["engines"] = {key: sorted({r["engines"][key]["version"] for r in new.values()
                                     if key in r["engines"]}) for key in ALL}
    for i in range(10):
        body = ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows[100*i:100*i+100])
        (target / f"part-{i}.json").write_text("[\n" + body + "\n]\n")
    print(json.dumps(stats, indent=2))
