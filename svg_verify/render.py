"""Native rendering backends for prevalidated static SVG bytes.

A fresh working directory isolates each export. Validate SVG content and
references first. Hostile files require a separate OS sandbox.
"""
from __future__ import annotations

from functools import lru_cache
from io import BytesIO
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

_TIMEOUT = 20
_MAX_BYTES = 32 * 1024 * 1024
_MAX_PIXELS = 16_777_216
_MAX_EDGE = 8192


class RenderError(RuntimeError):
    """The requested rendering or export could not be verified."""


def _command(engine: str) -> list[str]:
    if engine == "inkscape":
        binary = shutil.which("inkscape")
        if not binary:
            raise RenderError("Inkscape is required. Install it and put inkscape on PATH.")
        return [binary]
    if engine == "librsvg":
        binary = shutil.which("rsvg-convert")
        if binary:
            return [binary]
        # The optional C bindings are used only in a disposable child.
        return [sys.executable, "-I", "-S", str(Path(__file__).resolve())]
    raise RenderError("Expected engine 'inkscape' or 'librsvg'.")


def _run(engine: str, args: list[str], data: bytes | None = None,
         output: str | None = None) -> bytes:
    cmd = _command(engine) + args
    if data is not None and (not isinstance(data, bytes) or not 0 < len(data) <= _MAX_BYTES):
        raise RenderError("Expected 1 byte to 32 MiB of SVG data.")
    # Avoid preexec_fn, which is unsafe in multithreaded MCP processes.
    if sys.platform.startswith("linux") and (limiter := shutil.which("prlimit")):
        import resource

        def capped(kind: int, limit: int) -> int:
            soft, _ = resource.getrlimit(kind)
            return limit if soft == resource.RLIM_INFINITY else min(soft, limit)

        memory = capped(resource.RLIMIT_AS, 2 * 1024**3)
        file_size = capped(resource.RLIMIT_FSIZE, 128 * 1024**2)
        cmd = [limiter, f"--as={memory}", f"--fsize={file_size}", "--core=0", "--", *cmd]
    try:
        with TemporaryDirectory(prefix="svg-verify-") as tmp:
            root = Path(tmp)
            if data is not None:
                (root / "input.svg").write_bytes(data)
            # Don't pass unrelated host credentials or active GUI sessions to renderers.
            inherited = {
                "PATH", "HOME", "LANG", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT",
                "USERPROFILE", "WINDIR", "TMPDIR", "TEMP", "TMP", "FONTCONFIG_PATH",
                "FONTCONFIG_FILE", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "XDG_DATA_DIRS",
            }
            env = {key: value for key, value in os.environ.items() if key.upper() in inherited}
            env.update(INKSCAPE_PROFILE_DIR=str(root / "profile"),
                       XDG_CONFIG_HOME=str(root / "config"), XDG_DATA_HOME=str(root / "data"),
                       LC_NUMERIC="C", OMP_NUM_THREADS="1", RAYON_NUM_THREADS="1",
                       GIO_USE_VFS="local")
            with (root / "errors.log").open("w+b") as errors:
                result = subprocess.run(
                    cmd, cwd=tmp, env=env, timeout=_TIMEOUT, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL if output else subprocess.PIPE, stderr=errors,
                )
                if result.returncode:
                    errors.seek(max(0, errors.tell() - 500))
                    reason = errors.read(500).decode("utf-8", "replace").strip().replace(tmp, "<tmp>")
                    raise RenderError(f"{engine} exited {result.returncode}: {reason}")
            if output is None:
                return result.stdout
            path = root / output
            limit = _MAX_BYTES if output.endswith(".svg") else 128 * 1024 * 1024
            if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= limit:
                raise RenderError(f"{engine} produced missing, empty, or oversized output.")
            return path.read_bytes()
    except subprocess.TimeoutExpired as exc:
        raise RenderError(f"{engine} timed out after {_TIMEOUT} seconds.") from exc
    except OSError as exc:
        raise RenderError(f"{engine} could not run: {exc.strerror}") from exc


@lru_cache(maxsize=2)
def version(engine: str = "inkscape") -> str:
    """Read the exact version string of the installed backend."""
    out = _run(engine, ["--version"]).decode("utf-8", "replace").strip()
    if not out:
        raise RenderError(f"{engine} returned no version.")
    return out.splitlines()[0]


@lru_cache(maxsize=1)
def _svg2_instances() -> bool:
    """Probe the actual Inkscape binary. Some builds ignore SVG 2 href on use."""
    from PIL import Image
    probe = (b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="8">'
             b'<defs><rect id="unit" width="4" height="4"/></defs>'
             b'<use href="#unit" x="2" y="2"/></svg>')
    png = _run("inkscape", ["input.svg", "--export-area-page", "--export-background-opacity=0",
                            "--export-filename=output.png"], probe, "output.png")
    try:
        with Image.open(BytesIO(png), formats=["PNG"]) as frame:
            return frame.size == (8, 8) and frame.convert("RGBA").getpixel((3, 3))[3] == 255
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise RenderError("Inkscape could not verify SVG instance support.") from exc


def _inkscape_input(data: bytes) -> bytes:
    """Adapt local SVG 2 use links only in Inkscape's disposable input file.

    Query, render and export must see the same objects. Never mutate user bytes,
    the native candidate, or the independent librsvg input.
    """
    if (not isinstance(data, bytes) or len(data) > _MAX_BYTES or b"href" not in data
            or _svg2_instances()):
        return data
    from lxml import etree as ET
    from .model import SVG, XLINK
    parser = ET.XMLParser(resolve_entities=False, load_dtd=False, no_network=True,
                          strip_cdata=False, encoding="UTF-8")
    try:
        root = ET.fromstring(data, parser)
    except ET.XMLSyntaxError as exc:
        raise RenderError("Cannot inspect Inkscape instance links.") from exc
    instances = [n for n in root.iter(SVG+"use") if "href" in n.attrib]
    if not instances:
        return data
    if any("[" in (s.text or "") for s in root.iter(SVG+"style")):
        raise RenderError("SVG attribute selectors require native SVG 2 instance support.")
    if any(n.get(XLINK) is not None or not n.get("href").startswith("#") for n in instances):
        raise RenderError("Expected unambiguous local instance links.")
    # Ensure a named xlink prefix even in documents with no namespace declaration.
    ns = "http://www.w3.org/1999/xlink"
    if root.nsmap.get("xlink", ns) != ns:
        raise RenderError("Unexpected xlink namespace.")
    prefixes = {k for n in root.iter() for k in n.nsmap if k}
    ET.cleanup_namespaces(root, top_nsmap={"xlink": ns}, keep_ns_prefixes=sorted(prefixes | {"xlink"}))
    for n in instances:
        n.set(XLINK, n.attrib.pop("href"))
    return ET.tostring(root.getroottree(), encoding="UTF-8")


def export_plain(data: bytes) -> bytes:
    """Save via Inkscape's plain SVG writer. Caller must revalidate the result."""
    return _run("inkscape", ["input.svg", "--export-plain-svg", "--export-filename=output.svg"],
                _inkscape_input(data), "output.svg")


def render(data: bytes, width: int, height: int, engine: str = "inkscape") -> Image.Image:
    """Render the full page on a transparent surface at the requested dimensions."""
    from PIL import Image

    if (any(type(n) is not int or not 1 <= n <= _MAX_EDGE for n in (width, height))
            or width * height > _MAX_PIXELS):
        raise RenderError("Use positive integer dimensions up to 8192 per side and 16 MP total.")
    if engine == "inkscape":
        data = _inkscape_input(data)
        args = ["input.svg", "--export-area-page", "--export-background-opacity=0",
                f"--export-width={width}", f"--export-height={height}",
                "--export-filename=output.png"]
    else:
        args = ["--width", str(width), "--height", str(height), "--dpi-x", "96",
                "--dpi-y", "96", "--output", "output.png", "input.svg"]
    png = _run(engine, args, data, "output.png")
    try:
        with Image.open(BytesIO(png), formats=["PNG"]) as img:
            if img.size != (width, height):
                raise RenderError(f"{engine} rendered {img.size} instead of {(width, height)}.")
            rgba = img.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise RenderError(f"{engine} produced invalid PNG output.") from exc
    # Inkscape may store white under alpha=0 while Cairo stores black.
    mask = rgba.getchannel("A").point([255] + [0] * 255)
    rgba.paste((0, 0, 0, 0), (0, 0, width, height), mask)
    return rgba


def query_boxes(data: bytes) -> dict[str, tuple[float, float, float, float]]:
    """Get visual bounds (x, y, width, height) in Inkscape page pixels at 96 dpi.

    The root viewBox transforms are already applied. Inkscape assigns temporary
    IDs to unlabeled elements. Match only IDs actually present in the input.
    """
    rows = _run("inkscape", ["input.svg", "--query-all"], _inkscape_input(data))
    boxes = {}
    for row in rows.decode("utf-8", "replace").splitlines():
        try:
            key, *fields = row.rsplit(",", 4)
            x, y, w, h = map(float, fields)
        except ValueError:
            continue
        if key and all(map(math.isfinite, (x, y, w, h))) and w >= 0 and h >= 0:
            boxes[key] = x, y, w, h
    return boxes


def _librsvg_child() -> None:
    """Minimal rsvg-convert fallback for distributions shipping only the library.

    Resolve symbols in a separate Python process. Only this worker loads native
    SVG/Cairo libraries, and its lifetime is exactly one request.
    """
    import ctypes as c
    import ctypes.util as util

    def load(name):
        path = util.find_library(name)
        if not path:
            raise RenderError(f"Missing {name}. Install rsvg-convert for the librsvg backend.")
        return c.CDLL(path)

    def bind(lib, name, restype, *argtypes):
        fn = getattr(lib, name)
        fn.argtypes = argtypes
        fn.restype = restype
        return fn

    svg, cairo = load("rsvg-2"), load("cairo")
    parts = tuple(c.c_uint.in_dll(svg, f"rsvg_{level}_version").value
                  for level in ("major", "minor", "micro"))
    if parts < (2, 52, 0):
        raise RenderError("Install librsvg 2.52+ or rsvg-convert.")
    if sys.argv[1:] == ["--version"]:
        print("librsvg " + ".".join(map(str, parts)))
        return
    width, height = int(sys.argv[2]), int(sys.argv[4])
    data = Path("input.svg").read_bytes()
    ptr, dbl, integer = c.c_void_p, c.c_double, c.c_int
    new_handle = bind(svg, "rsvg_handle_new_from_data", ptr, c.c_char_p, c.c_size_t, ptr)
    handle = new_handle(data, len(data), None)
    if not handle:
        raise RenderError("librsvg could not parse the SVG.")
    bind(svg, "rsvg_handle_set_dpi", None, ptr, dbl)(handle, 96.0)

    # Match explicit --width and --height even when the native aspect ratio
    # differs. Documents with relative sizes use their viewBox if available.
    rect = (dbl * 4)(0, 0, width, height)
    native_w, native_h = dbl(), dbl()
    pixels = bind(svg, "rsvg_handle_get_intrinsic_size_in_pixels", integer, ptr, ptr, ptr)
    if pixels(handle, c.byref(native_w), c.byref(native_h)):
        rect[2], rect[3] = native_w.value, native_h.value
    else:
        dimensions = bind(svg, "rsvg_handle_get_intrinsic_dimensions", None, *([ptr] * 7))
        has_box, box = integer(), (dbl * 4)()
        dimensions(handle, None, None, None, None, c.byref(has_box), box)
        if has_box.value:
            rect[2], rect[3] = box[2], box[3]
    if not all(math.isfinite(v) and v > 0 for v in rect[2:]):
        raise RenderError("Invalid librsvg viewport.")

    surface = bind(cairo, "cairo_image_surface_create", ptr, integer, integer, integer)(0, width, height)
    context = bind(cairo, "cairo_create", ptr, ptr)(surface)
    bind(cairo, "cairo_scale", None, ptr, dbl, dbl)(context, width / rect[2], height / rect[3])
    draw = bind(svg, "rsvg_handle_render_document", integer, ptr, ptr, ptr, ptr)
    write = bind(cairo, "cairo_surface_write_to_png", integer, ptr, c.c_char_p)
    if not draw(handle, context, rect, None) or write(surface, b"output.png"):
        raise RenderError("librsvg could not render to PNG.")


if __name__ == "__main__":
    try:
        _librsvg_child()
    except (RenderError, OSError, AttributeError, ValueError, IndexError) as error:
        sys.exit(str(error))
