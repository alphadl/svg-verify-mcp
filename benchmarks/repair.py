"""Reference repair of the frozen 60 Unlimited-SVG gallery pairs, in manifest order."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import urllib.request

from .fetch import HERE, NoRedirect, check_hash, fetch, manifest
from svg_verify.model import parse, sha
from svg_verify.repair import svg_repair


def pairs():
    sources=[x for x in manifest() if x["source"]=="Unlimited-SVG/Unlimited-SVG.github.io"]
    refs=json.loads((HERE/"references.json").read_bytes())
    if len(sources)!=60 or [x["id"] for x in sources]!=[x["id"] for x in refs]:
        raise ValueError("The benchmark must cover the same 60 SVGs.")
    for svg,ref in zip(sources,refs):
        if not any(ref["reference"]==svg["url"][:-4]+ext for ext in (".jpg",".png",".webp",".jpeg")):
            raise ValueError("Unpaired reference.")
    return list(zip(sources,refs))


def image_path(folder,ref):
    return folder/(ref["id"]+Path(ref["reference"]).suffix)


def prepare(job):
    folder,svg,ref,offline=job
    fetch(svg,folder,offline)
    image=image_path(folder,ref)
    if image.is_symlink():
        raise ValueError("Refusing a symlink")
    if image.exists() or offline:
        data=image.read_bytes()
    else:
        op=urllib.request.build_opener(NoRedirect())
        with op.open(ref["reference"],timeout=60) as response:
            data=response.read(32*1024*1024+1)
    if sha(data)!=ref["sha256"]:
        raise ValueError("Reference hash mismatch for "+svg["id"])
    if not image.exists():
        with image.open("xb") as stream:
            stream.write(data)


def run_one(job):
    folder,svg,ref,keep=job
    name=svg["id"]
    original=folder/(name+".svg")
    raster=image_path(folder,ref)
    check_hash(original.read_bytes(),svg)
    assert sha(raster.read_bytes())==ref["sha256"]
    # One alignment rule for all images. Never crop, tune by result or stretch.
    with TemporaryDirectory() as tmp:
        dest=(keep or Path(tmp))/name
        result=svg_repair(original,raster,align="contain",out=dest)
        row=json.loads((dest/"report.json").read_bytes())
        assert row==json.loads(json.dumps(result))
        assert row["source_sha256"]==svg["sha256"]==sha(original.read_bytes())
        assert row["reference_sha256"]==ref["sha256"]==sha(raster.read_bytes())
        assert (dest/"report.html").is_file()
        candidate=dest/"candidate.svg"
        assert candidate.exists()==(row["outcome"]=="improved")
        if candidate.exists():
            assert sha(candidate.read_bytes())==row["candidate_sha256"]
            assert parse(candidate.read_bytes()).texts()==parse(original.read_bytes()).texts()
            assert row["status"]=="ready" and row["reversible"] and row["export_verified"]
            probe = row["followup"]
            assert probe["restored"] and not probe["outside"] and not probe["text_touched"]
            assert set(probe["changed_per_box"]) == {"inkscape", "librsvg"}
            for counts in probe["changed_per_box"].values():
                assert len(counts) == len(row["edits"]) and all(n > 0 for n in counts)
            for d in row["engines"].values():
                assert d["before"]["abs_error"]>d["after"]["abs_error"]
                assert d["outside"]==d["export_drift"]==d["reedit_drift"]==0
                assert d["matched_regressions"]==d["near_regressions"]==0
        # Keep exact patch details and all per-engine aggregate measurements.
        entry={k:row[k] for k in ("source_sha256","reference_sha256","candidate_sha256","status",
                "outcome","reasons","size","alignment","engines","export_verified","reversible",
                "followup","chart","chart_after","fallback_reason","expansion_held","proposals_by_type","object_count","proposed","attempts","reedit_sha256","export_sha256") if k in row}
        entry.update(id=name,category=svg["category"],edits=len(row["edits"]),
                     hotspots=len(row["regions"]),
                     patches=[{k:q[k] for k in ("index","kind","id","attr","old","value","box","match","appearance","layout","curve") if k in q}
                              for q in row["edits"]])
        return entry


def summary(rows):
    improved=[r for r in rows if r["outcome"]=="improved"]
    compared=[r for r in rows if len(r["engines"])==2]
    def stats(engine):
        pairs=[(e["before"],e.get("after",e["before"])) for e in (r["engines"][engine] for r in compared)]
        before=sum(x["abs_error"] for x,_ in pairs)
        after=sum(y["abs_error"] for _,y in pairs)
        pixels=sum(r["size"][0]*r["size"][1] for r in compared)
        reductions=[(x["abs_error"]-y["abs_error"])/max(1,x["abs_error"]) for x,y in pairs]
        local1=sum(r["engines"][engine]["local_before"] for r in improved)
        local2=sum(r["engines"][engine]["local_after"] for r in improved)
        return dict(before=before,after=after,mae_before=before/max(1,3*pixels),mae_after=after/max(1,3*pixels),
                    reduction=(before-after)/max(before,1),median_reduction=median(reductions) if reductions else 0,
                    local_before=local1,local_after=local2,local_reduction=(local1-local2)/max(1,local1),
                    changed=sum(r["engines"][engine]["changed"] for r in improved),
                    outside=sum(r["engines"][engine]["outside"] for r in improved))
    return dict(total=len(rows),compared=len(compared),improved=len(improved),
                outcomes=dict(sorted(Counter(r["outcome"] for r in rows).items())),
                edits=sum(r["edits"] for r in rows),
                operations=dict(sorted(Counter("layout" if e.get("kind") in ("text","tspan") else e["attr"] for r in rows for e in r["patches"]).items())),
                engines={k:stats(k) for k in ("inkscape","librsvg")})


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("corpus",type=Path)
    ap.add_argument("--fetch",action="store_true",help="Download missing original pairs before testing.")
    ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--keep",type=Path,help="New directory for every local report and accepted patch.")
    ap.add_argument("--jobs",type=int,default=2,choices=range(1,7))
    args=ap.parse_args()
    if args.output.exists():
        ap.error("Select a new report path.")
    if args.fetch:
        args.corpus.mkdir(parents=True,exist_ok=True)
    items=pairs()
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(prepare,[(args.corpus,s,r,not args.fetch) for s,r in items]))
    if args.keep:
        args.keep.mkdir(parents=True,exist_ok=False)
    rows=[]
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run_one,[(args.corpus,s,r,args.keep) for s,r in items]):
            rows.append(row)
            print(len(rows),row["id"],row["outcome"],row["edits"],str(row["reasons"])[:120],flush=True)
    result=summary(rows)
    with args.output.open("x",encoding="utf-8") as f:
        f.write('{"summary":'+json.dumps(result,allow_nan=False)+',\n"rows":[\n')
        f.write(',\n'.join(json.dumps(r,ensure_ascii=True,allow_nan=False,separators=(',',':')) for r in rows))
        f.write('\n]}\n')
    print(result)


if __name__=="__main__":
    main()
