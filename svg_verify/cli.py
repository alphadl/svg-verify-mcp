"""Command line interface for SVG Verify MCP."""
import argparse
import json
from pathlib import Path
import sys

from . import (__version__, svg_check, svg_targets, svg_test_editability,
               svg_verify_edit, svg_verify_export)
from .core import run
from .audit import svg_visibility, svg_repair_links, svg_verify_optimization
from .repair import svg_compare, svg_diagnose, svg_repair, svg_deliver
from .picker import svg_pick
from .workflow import svg_edit, load_plan
from .model import read_svg
from .installer import CLIENTS, doctor, setup


def _rect(arg):
    try:
        coords=[int(v) for v in arg.split(",")]
        if len(coords)==4:
            return coords
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected x0,y0,x1,y1 in rendered pixels.")


def demo(out,cross):
    data=read_svg(Path(__file__).with_name("bolts.svg"))
    box=[226,46,254,74]
    if out:
        out.mkdir(parents=True,exist_ok=False)
    bad=run(data,operation="verify",candidate=data.replace(b"#ad7d44",b"#0568ff"),
            box=box,cross=cross,out=out/"shared" if out else None)
    good=run(data,operation="probe",target="target",op="fill",from_color="#ad7d44",
             value="#0568ff",box=box,cross=cross,out=out/"isolated" if out else None)
    passed=(good["status"]=="ready" and bad["status"]=="failed"
            and len(bad["engines"])==1+int(cross)
            and all(stats["outside"]>0 for stats in bad["engines"].values()))
    return dict(status="ready" if passed else "needs_review",shared=bad,isolated=good)


def main(argv=None):
    parser=argparse.ArgumentParser(prog="svg-verify",description="Check local static SVG files.")
    parser.add_argument("--version",action="version",version=__version__)
    commands=parser.add_subparsers(dest="action",required=True)
    health=commands.add_parser("doctor",help="Check renderers and run a real MCP edit on a temporary copy.")
    health.add_argument("--cross",action="store_true",help="Also require librsvg")
    config=commands.add_parser("setup",help="Create project MCP settings without replacing existing files.")
    config.add_argument("client",choices=sorted(CLIENTS))
    config.add_argument("--workspace",type=Path,help="Existing local SVG folder (default ~/svg-verify-workspace)")
    config.add_argument("--dry-run",action="store_true",help="Preview configuration without writing files")
    config.add_argument("--launcher",choices=("uvx","installed"),default="uvx",
                        help="Pin a uvx command or use svg-verify-mcp already on PATH")
    audits = {"visibility": svg_visibility, "links": svg_repair_links,
              "optimize-check": svg_verify_optimization}
    for key, function in audits.items():
        p = commands.add_parser(key, help=function.__doc__, description=function.__doc__)
        p.add_argument("source", type=Path)
        p.add_argument("--out", type=Path, help="New local evidence folder")
        if key == "visibility":
            p.add_argument("--id", action="append", dest="ids", required=True,
                           help="Original ID without #. Repeat for multiple objects.")
        if key == "optimize-check":
            p.add_argument("after", type=Path)
            p.add_argument("--four", action="store_true", help="Also require resvg and Chromium")
    reference_commands = {"compare":svg_compare, "diagnose":svg_diagnose,
                          "repair":svg_repair, "deliver":svg_deliver}
    for key, function in reference_commands.items():
        p=commands.add_parser(key,help=function.__doc__,description=function.__doc__)
        p.add_argument("source",type=Path, help="Original, editable SVG")
        p.add_argument("--align",choices=("strict","contain"),default="strict",
                       help="Reject aspect mismatch or center the reference on white without cropping")
        p.add_argument("--reference",type=Path,required=True,help="Aligned PNG, JPEG or WebP")
        p.add_argument("--out",type=Path,help="New local evidence folder")
        if key != "compare":
            p.add_argument("--chart", type=Path, help="JSON contract with expected native labels or vertical bars")
        if key in ("repair","deliver"):
            p.add_argument("--box",type=_rect,help="Restrict changes to left,top,right,bottom")
            p.add_argument("--protect",type=_rect,action="append",help="Protected box, repeat as needed")
            p.add_argument("--limit",type=int,default=24,help="Maximum number of local changes, 1 to 64")
            p.add_argument("--cross",action="store_true",help="Both engines are always required")
        else:
            p.add_argument("--cross",action="store_true",help="Measure with both renderers")
        if key=="deliver":
            p.add_argument("--max-mae",type=float,required=True,help="Maximum mean absolute RGB error, 0..255")
    for name,summary in [
        ("demo","Compare shared and isolated edits on the bundled plate."),
        ("check","Check the static SVG profile without rendering."),
        ("targets","Discover anonymous and named objects with suggested bounds."),
        ("pick","Create an offline object picker, optionally enabling local verification."),
        ("edit","Apply an English or Chinese instruction or check the proposed --after file."),
        ("apply","Apply an approved JSON plan from the object picker."),
        ("export","Save a plain SVG copy and verify the reopened result."),
        ("probe","Try a bounded edit on a copy and verify the saved file."),
        ("verify","Compare a supplied pair with an optional approved rendering."),
    ]:
        p=commands.add_parser(name,help=summary,description=summary)
        if name!="demo":
            p.add_argument("source",type=Path)
        if name=="targets":
            p.add_argument("--limit",type=int,default=100)
            p.add_argument("--offset",type=int,default=0)
        if name=="pick":
            p.add_argument("--lang",choices=["en","zh"],default="en")
            p.add_argument("--serve",action="store_true",help="Enable edits on a local loopback URL until Ctrl+C")
        if name in ("edit","apply"):
            if name=="edit":
                p.add_argument("request",help='One request, e.g. Replace "Old label" with "New label"')
                p.add_argument("--box",type=_rect,help="Override inferred bounds with approved left,top,right,bottom")
            else:
                p.add_argument("plan",type=Path)
            p.add_argument("--after",type=Path,help="Check an external candidate against the same request")
        if name=="verify":
            p.add_argument("after",type=Path)
            p.add_argument("--expect",type=Path,help="Approved reference SVG")
        if name in ("verify","probe"):
            p.add_argument("--box",type=_rect,required=True,help="x0,y0,x1,y1 in page pixels, exclusive right and bottom")
        if name=="probe":
            p.add_argument("--target",required=True,help="Existing or discovered SVG ID without #")
            p.add_argument("--op",choices=["text","fill","stroke"],required=True)
            p.add_argument("--from-color",help="Select a unique explicit paint on a use instance")
            p.add_argument("--value",required=True,help="Replacement text or #rrggbb")
        if name not in ("check","targets"):
            p.add_argument("--out",type=Path,required=name=="pick",help="New folder for offline report and evidence")
        if name!="check":
            p.add_argument("--cross",action="store_true",help="Require a second check with librsvg")
    a=vars(parser.parse_args(argv))
    action=a.pop("action")
    try:
        if action=="setup":
            result=setup(**a)
        elif action in audits:
            result = audits[action](a.pop("source"), **a)
        elif action in reference_commands:
            if action in ("repair","deliver"):
                a.pop("cross")
            if a.get("chart") is not None:
                with a["chart"].open("rb") as stream:
                    raw = stream.read(65537)
                if len(raw)>65536:
                    raise ValueError("Chart contract exceeds 64 KiB.")
                def unique(items):
                    obj = dict(items)
                    if len(obj) != len(items):
                        raise ValueError("Duplicate chart keys could hide a conflicting value.")
                    return obj
                a["chart"] = json.loads(raw, object_pairs_hook=unique)
                if not isinstance(a["chart"],dict):
                    raise ValueError("Provide a chart contract object.")
            result=reference_commands[action](a.pop("source"),**a)
        elif action=="doctor":
            result=doctor(**a)
        elif action=="demo":
            result=demo(**a)
        else:
            source=a.pop("source")
            if action=="apply":
                a["plan"]=load_plan(a["plan"])
            result={"edit":svg_edit,"apply":svg_edit,"pick":svg_pick,"check":svg_check,"targets":svg_targets,"export":svg_verify_export,
                    "probe":svg_test_editability,"verify":svg_verify_edit}[action](source,**a)
    except (OSError,ValueError) as exc:
        print(json.dumps(dict(status="error",error=str(exc))),file=sys.stderr)
        return 2
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return {"ready":0,"failed":1,"needs_review":3}[result["status"]]


if __name__=="__main__":
    sys.exit(main())
