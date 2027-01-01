"""Task-specific checks. Pixel counts use the rendered page, never SVG user units."""
from __future__ import annotations

from functools import reduce
from pathlib import Path
from PIL import Image, ImageChops, ImageDraw

from .model import SVG, SVGError, edit, parse, read_svg, reference, sha
from .render import RenderError, export_plain, render, version, query_boxes


def _box(box, size):
    if not isinstance(box,(tuple,list)) or len(box)!=4 or any(type(n) is not int for n in box):
        raise SVGError("Specify four integers x0,y0,x1,y1 in rendered pixels.")
    x,y,r,b = box
    if not (0 <= x < r <= size[0] and 0 <= y < b <= size[1]):
        raise SVGError(f"Edit box must lie within the {size[0]} x {size[1]} pixel page.")
    return tuple(box)


def difference(before, after, box=None, preview=False):
    """Count exact changes in any RGBA channel, including alpha-only edits."""
    if before.size != after.size:
        raise SVGError("Image dimensions differ.")
    mask = reduce(ImageChops.lighter, ImageChops.difference(before,after).split())
    mask = mask.point([0]+[255]*255)
    changed = mask.histogram()[255]
    inside = mask.crop(box).histogram()[255] if box else changed
    stats = dict(changed=changed, inside=inside, outside=changed-inside, bbox=mask.getbbox())
    visual = None
    if preview:
        visual = Image.new("RGB", mask.size, "#102839")
        visual.paste("#f34d52" if box else "#ffb850",(0,0,*mask.size),mask)
        if box:
            visual.paste("#20d5b0", box, mask.crop(box))
            x,y,r,b = box
            ImageDraw.Draw(visual).rectangle((x,y,r-1,b-1), outline="#fbd575")
    return stats,visual


def _paint_evidence(before, after, box, value):
    """Count changed pixels with the requested RGB. Blends can be inconclusive."""
    a, b = before.crop(box), after.crop(box)
    mask = reduce(ImageChops.lighter, ImageChops.difference(a,b).split())
    match = mask.point([0]+[255]*255)
    rgb = bytes.fromhex(value[1:])
    for channel, wanted in zip(b.split()[:3], rgb):
        lut = [255 if abs(i-wanted) <= 2 else 0 for i in range(256)]
        match = ImageChops.darker(match,channel.point(lut))
    visible = b.getchannel("A").point([0]+[255]*255)
    return ImageChops.darker(match,visible).histogram()[255]


def _start(operation, scope):
    return dict(operation=operation,scope=scope,status="ready", reasons=[],engines={},
                export_verified=None)


def _issue(r, message, status="failed"):
    if status=="failed" or r["status"]=="ready":
        r["status"]=status
    if message not in r["reasons"]:
        r["reasons"].append(message)


def _finish(r, out, imgs, saved):
    if saved is not None:
        r["candidate_sha256"]=sha(saved)
    if out is not None:
        from .report import write_report
        write_report(Path(out),r,imgs,saved)
    return r


def _structural(a,b,r):
    if a.size != b.size or a.viewport != b.viewport:
        _issue(r, "Page geometry or viewBox changed.")
        return False
    return True


def _retention(a,b,r):
    if [n.text for n in a.root.iter(SVG+"metadata")] != [n.text for n in b.root.iter(SVG+"metadata")]:
        _issue(r,"Plain text metadata changed during export.")
    if a.texts()!=b.texts():
        _issue(r,"Native text changed during export.")
    missing=sorted(a.ids.keys()-b.ids.keys())
    if missing:
        r["lost_ids"]=missing[:50]
        _issue(r,"Export dropped one or more source IDs.")
    if [reference(n) for n in a.root.iter(SVG+"use")] != [reference(n) for n in b.root.iter(SVG+"use")]:
        _issue(r,"Export changed the ordered use references.")


def check(data):
    """Check XML, local references, and page size only. No rendering."""
    r=_start("check","Static input profile only. No visual or edit test.")
    try:
        r["input"]=parse(data).summary()
    except SVGError as exc:
        _issue(r,str(exc))
    return r


def _persisted(doc,target,op,value):
    n=doc.ids.get(target)
    if n is None:
        return False
    if op=="text":
        return n.tag in (SVG+"text",SVG+"tspan") and "".join(n.itertext())==value
    if n.tag==SVG+"use":
        n=doc.ids[reference(n)[1:]]
    return any(el.get(op,"").lower()==value.lower() for el in n.iter())


def run(data, *, operation, candidate=None, box=None, target=None, op=None,
        value=None, from_color=None, expect=None, cross=False, out=None):
    """Verify bytes. For probe and export, Inkscape rewrites a copy before comparison.

    expect is an optional approved SVG for verify. It requires exact visible
    equivalence plus native text equality. No natural-language intent is inferred.
    """
    scopes={
        "probe":"Specified paint or text persists, changes the box and leaves its exterior untouched.",
        "export":"Plain SVG round trip: page, IDs, native text, use references and exact pixels.",
        "verify":"Visible change inside the box, unchanged exterior and matching page geometry.",
    }
    if operation not in scopes:
        raise ValueError("Unknown operation.")
    r=_start(operation,scopes[operation])
    imgs={}
    saved=None
    try:
        a=parse(data)
        r["input"]=a.summary()
        if operation!="export":
            box=_box(box,a.size)
            r["box"]=list(box)
        else:
            box=None
        if operation=="verify":
            b=parse(candidate)
            if expect is not None:
                expected=parse(expect)
                r["scope"]+=" Also checks the approved rendering and native text."
                r["expected_sha256"]=sha(expect)
                if not _structural(a,expected,r):
                    return _finish(r,out,imgs,None)
                if b.texts()!=expected.texts():
                    _issue(r,"Native text differs from the approved file.")
        else:
            r["export_verified"]=False
            staged=a
            if operation=="probe":
                r["target"]=target
                r["edit"]=op
                # Never mutate the reference tree used for retention checks.
                staged=parse(edit(parse(data),target,op,value,from_color))
                if not _persisted(staged,target,op,value):
                    raise SVGError("Requested value is absent from the staged target.")
            b=parse(export_plain(staged.data))
            saved=b.data
            _retention(staged,b,r)
            if operation=="probe" and not _persisted(b,target,op,value):
                _issue(r,"The requested value did not survive export.")
        r["output"]=b.summary()
        if not _structural(a,b,r):
            return _finish(r,out,imgs,saved)
        export_ok=not r["reasons"]
        if operation=="probe" and op=="text":
            bounds=query_boxes(b.data).get(target)
            if not bounds:
                _issue(r,"Could not verify the saved text bounds.","needs_review")
            else:
                x,y,width,height=bounds
                r["text_bounds_xywh"]=list(bounds)
                if x < 0 or y < 0 or x+width > a.size[0] or y+height > a.size[1]:
                    _issue(r,"Edited text extends outside the page.")
                elif width<=0 or height<=0:
                    _issue(r,"Edited text has no measurable bounds.","needs_review")
        for engine in (("inkscape","librsvg") if cross else ("inkscape",)):
            before=render(data,*a.size,engine)
            after=render(b.data,*a.size,engine)
            show=out is not None and engine=="inkscape"
            stats,visual=difference(before,after,box,show)
            stats["version"]=version(engine)
            r["engines"][engine]=stats
            if show:
                imgs=dict(before=before,after=after,diff=visual)
            if operation=="export":
                stats["export_drift"]=stats["changed"]
                if stats["changed"]:
                    _issue(r,f"{engine}: pixels changed on export.")
                    export_ok=False
            else:
                if stats["outside"]:
                    _issue(r,f"{engine}: {stats['outside']} pixels changed outside the approved box.")
                if not stats["inside"]:
                    _issue(r,f"{engine}: no visible change inside the approved box.")
                if operation=="verify" and expect is not None:
                    ref=render(expect,*a.size,engine)
                    stats["expected_mismatch"]=difference(ref,after)[0]["changed"]
                    if stats["expected_mismatch"]:
                        _issue(r,f"{engine}: differs from the approved rendering.")
                if operation=="probe":
                    if op in ("stroke","fill"):
                        evidence=_paint_evidence(before,after,box,value)
                        stats["paint_pixels"]=evidence
                        if not evidence:
                            _issue(r,f"{engine}: requested paint not confirmed in changed pixels.","needs_review")
                    prior=render(staged.data,*a.size,engine)
                    drift=difference(prior,after)[0]["changed"]
                    stats["export_drift"]=drift
                    if drift:
                        _issue(r,f"{engine}: staged edit changed during export.")
                        export_ok=False
            if not after.getchannel("A").getbbox():
                _issue(r,f"{engine}: output is fully transparent.","needs_review")
                export_ok=False
        if operation!="verify":
            r["export_verified"]=export_ok
    except SVGError as exc:
        _issue(r,str(exc))
    except RenderError as exc:
        _issue(r,str(exc),"needs_review")
    return _finish(r,out,imgs,saved)


def svg_check(path):
    return check(read_svg(path))


def svg_test_editability(path, target, op, value, box, *, from_color=None, cross=False, out=None):
    return run(read_svg(path),operation="probe",target=target,op=op,value=value,box=box,
               from_color=from_color,cross=cross,out=out)


def svg_verify_edit(before, after, box, *, expect=None, cross=False, out=None):
    return run(read_svg(before),operation="verify",candidate=read_svg(after),box=box,
               expect=read_svg(expect) if expect else None,cross=cross,out=out)


def svg_verify_export(path, *, cross=False, out=None):
    return run(read_svg(path),operation="export",cross=cross,out=out)
