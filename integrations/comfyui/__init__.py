"""ComfyUI custom nodes. SVG inputs are strings, never caller-supplied output paths."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import tempfile

from svg_verify.core import check, run
from svg_verify.model import MAX, sha

_SOCKET = ("STRING", {"forceInput": True})
_CROSS = ("BOOLEAN", {"default": False})
_REGION = ("STRING", {"default": "226,46,254,74"})
_CATEGORY = "SVG Verify"


def _document(svg):
    if not isinstance(svg, str) or len(svg) > MAX:
        raise ValueError("Expected one SVG string up to 8 MiB.")
    data = svg.encode("utf-8")
    if len(data) > MAX:
        raise ValueError("SVG exceeds 8 MiB.")
    return data


def _read_input(filename):
    if filename == "demo:bolts":
        from importlib.resources import files
        return files("svg_verify").joinpath("bolts.svg").read_bytes()
    import folder_paths

    if (not isinstance(filename, str) or not filename.lower().endswith(".svg")
            or any(c in filename for c in ("/", "\\", ":", "\x00"))
            or filename.startswith(".")):
        raise ValueError("Use a plain .svg filename in ComfyUI/input.")
    folder = Path(folder_paths.get_input_directory()).resolve(strict=True)
    path = folder / filename
    if path.is_symlink() or not path.is_file() or path.resolve().parent != folder:
        raise ValueError("Expected a regular SVG inside ComfyUI/input.")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("Expected a regular file.")
        raw = f.read(MAX + 1)
    if len(raw) > MAX:
        raise ValueError("SVG exceeds 8 MiB.")
    return raw


def _region(box):
    parts = [int(x) for x in box.split(",")]
    if len(parts) != 4:
        raise ValueError("Use left,top,right,bottom page pixels.")
    return parts


def _blocked():
    # Import lazily so the installer and standalone unit tests need no torch.
    try:
        from comfy_execution.graph_utils import ExecutionBlocker
    except ImportError:
        # Never substitute an empty SVG that a downstream save node could write.
        from comfy_execution.graph import ExecutionBlocker
    return ExecutionBlocker(None)


def _failure(reason):
    return {"status": "failed", "reasons": [str(reason)], "export_verified": False}


def _output(report, candidate=None, gate=False):
    ready = report["status"] == "ready"
    if gate and ready and (report.get("export_verified") is not True or not candidate):
        report = _failure("The verified export was not available.")
        ready = False
    payload = json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2)
    result = (payload, ready)
    if gate:
        result += (candidate if ready else _blocked(),)
    return {"ui": {"text": [payload]}, "result": result}


def _saved(data, operation, cross, **args):
    # Keep diagnostic files away from ComfyUI's publicly served output directory.
    with tempfile.TemporaryDirectory(prefix="svg-verify-") as root:
        out = Path(root) / "review"
        report = run(data, operation=operation, cross=cross, out=out, **args)
        if report["status"] != "ready" or report.get("export_verified") is not True:
            return _output(report, gate=True)
        saved = (out / "candidate.svg").read_bytes()
        if sha(saved) != report.get("candidate_sha256"):
            return _output(_failure("Export digest mismatch."), gate=True)
        return _output(report, saved.decode("utf-8"), gate=True)


class SVGVerifyLoad:
    CATEGORY = _CATEGORY
    FUNCTION = "load"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("svg",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"filename": ("STRING", {"default": "drawing.svg"})}}

    @classmethod
    def IS_CHANGED(cls, filename):
        return sha(_read_input(filename))

    def load(self, filename):
        return (_read_input(filename).decode("utf-8"),)


class SVGVerifyCheck:
    CATEGORY = _CATEGORY
    FUNCTION = "evaluate"
    OUTPUT_NODE = True
    RETURN_TYPES = ("STRING", "BOOLEAN")
    RETURN_NAMES = ("report_json", "ready")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"svg": _SOCKET}}

    def evaluate(self, svg):
        try:
            return _output(check(_document(svg)))
        except ValueError as exc:
            return _output(_failure(exc))


class SVGVerifyCompare(SVGVerifyCheck):
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"before": _SOCKET, "after": _SOCKET,
                             "box": _REGION, "cross": _CROSS},
                "optional": {"expected": _SOCKET}}

    def evaluate(self, before, after, box, cross=False, expected=None):
        try:
            return _output(run(_document(before), operation="verify",
                               candidate=_document(after), box=_region(box), cross=cross,
                               expect=_document(expected) if expected is not None else None))
        except ValueError as exc:
            return _output(_failure(exc))


class SVGVerifyExport(SVGVerifyCheck):
    RETURN_TYPES = ("STRING", "BOOLEAN", "STRING")
    RETURN_NAMES = ("report_json", "ready", "verified_svg")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"svg": _SOCKET, "cross": _CROSS},
                "optional": {"unlimited_info": _SOCKET}}

    def evaluate(self, svg, cross=False, unlimited_info=None):
        try:
            if unlimited_info is not None:
                statuses = re.findall(r"\btruncated\s*=\s*([^,\s]+)", unlimited_info, re.I)
                if len(statuses) != 1 or statuses[0].lower() != "false":
                    raise ValueError("Unlimited-SVG output was truncated or its status is unknown.")
            return _saved(_document(svg), "export", cross)
        except (OSError, ValueError) as exc:
            return _output(_failure(exc), gate=True)


class SVGVerifyProbe(SVGVerifyExport):
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "svg": _SOCKET, "target": ("STRING", {"default": "target"}),
            "op": (["fill", "stroke", "text"],),
            "value": ("STRING", {"default": "#0568ff"}),
            "box": _REGION, "cross": _CROSS,
            "from_color": ("STRING", {"default": ""}),
        }}

    def evaluate(self, svg, target, op, value, box, cross=False, from_color=""):
        try:
            return _saved(_document(svg), "probe", cross, target=target, op=op,
                          value=value, box=_region(box), from_color=from_color or None)
        except (OSError, ValueError) as exc:
            return _output(_failure(exc), gate=True)


NODE_CLASS_MAPPINGS = {
    cls.__name__: cls for cls in (
        SVGVerifyLoad, SVGVerifyCheck, SVGVerifyCompare, SVGVerifyProbe, SVGVerifyExport
    )
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "SVGVerifyLoad": "SVG Verify · Load from Input",
    "SVGVerifyCheck": "SVG Verify · Check Structure",
    "SVGVerifyCompare": "SVG Verify · Compare Edit",
    "SVGVerifyProbe": "SVG Verify · Test Edit",
    "SVGVerifyExport": "SVG Verify · Export Gate",
}
