"""Optional, offline SVG image renderers for same-engine export comparisons.

The parent validates static SVG bytes. Each engine runs in a private worker so
that native errors and hangs cannot take down the MCP server. This is defense
in depth. Process untrusted input in a separate, resource-limited OS sandbox.
"""
from __future__ import annotations

import atexit
import base64
import importlib.util
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PIL import Image

if __name__ != "__main__":
    from .model import parse, SVGError
    from .render import RenderError, _MAX_EDGE, _MAX_PIXELS, _TIMEOUT


def _serve(version, rasterize):
    # A fixed protocol carries only validated bytes, dimensions and PNG output.
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    print(version, flush=True)
    for line in stdin:
        width, height, size = map(int, line.split())
        data = stdin.read(size)
        if len(data) != size:
            return
        png = rasterize(data, width, height)
        print(len(png), flush=True)
        stdout.write(png)
        stdout.flush()


def _resvg():
    if sys.platform.startswith("linux"):
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        limit = 2 * 1024**3
        if soft == resource.RLIM_INFINITY or soft > limit:
            resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
    import resvg_py

    def rasterize(data, width, height):
        return resvg_py.svg_to_bytes(svg_string=data.decode("utf-8-sig"),
                                     width=width, height=height, dpi=96)
    _serve(f"resvg {resvg_py.__resvg_version__} (resvg-py {resvg_py.__version__})", rasterize)


def _chromium():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        # Browser binaries come only from the host installation. Keep Chromium's
        # sandbox enabled even when Playwright would otherwise turn it off.
        with pw.chromium.launch(
            executable_path=os.environ.get("SVG_VERIFY_CHROMIUM") or None,
            headless=True, chromium_sandbox=True, timeout=12000,
            env=dict(os.environ, HOME=os.getcwd(), USERPROFILE=os.getcwd()),
        ) as browser:
            page = browser.new_page(java_script_enabled=False, offline=True,
                                    service_workers="block", device_scale_factor=1)
            page.set_default_timeout(12000)
            page.route("**/*", lambda route: route.abort())

            def rasterize(data, width, height):
                viewport = {"width": width, "height": height}
                if page.viewport_size != viewport:
                    page.set_viewport_size(viewport)
                # Never insert SVG markup into HTML or navigate to a supplied URL.
                src = base64.b64encode(data).decode("ascii")
                page.set_content(
                    '<!doctype html><meta http-equiv="Content-Security-Policy" '
                    'content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
                    '<body style="margin:0;overflow:hidden">'
                    f'<img style="display:block" width="{width}" height="{height}" '
                    f'src="data:image/svg+xml;base64,{src}">', wait_until="load")
                # Only this fixed Playwright probe runs. A failed decode must
                # never count as a pair of matching broken-image placeholders.
                page.locator("img").evaluate("img => img.decode()")
                return page.screenshot(type="png", omit_background=True)

            _serve(f"Chromium {browser.version}", rasterize)


if __name__ == "__main__":
    # -I excludes the caller's working directory and arbitrary PYTHONPATH.
    sys.path.insert(0, sys.argv[2])
    {"resvg": _resvg, "chromium": _chromium}[sys.argv[1]]()
    sys.exit(0)


_MODULES = {"resvg": "resvg_py", "chromium": "playwright"}
_ENV = {"PATH", "HOME", "LANG", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "USERPROFILE",
        "WINDIR", "FONTCONFIG_PATH", "FONTCONFIG_FILE", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH",
        "XDG_DATA_DIRS", "PLAYWRIGHT_BROWSERS_PATH", "SVG_VERIFY_CHROMIUM"}


class _Worker:
    def __init__(self, engine):
        self.engine = engine
        self.lock = threading.Lock()
        self.process = self.directory = self.version = None

    def _start(self):
        spec = importlib.util.find_spec(_MODULES[self.engine])
        if not spec or not spec.origin:
            raise RenderError(f"Install svg-verify-mcp[renderers] for {self.engine}.")
        self.directory = tmp = tempfile.mkdtemp(prefix="svg-verify-")
        env = {k: v for k, v in os.environ.items() if k.upper() in _ENV}
        env.update(XDG_CONFIG_HOME=tmp, XDG_DATA_HOME=tmp, TMPDIR=tmp, TEMP=tmp, TMP=tmp,
                   RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1")
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), self.engine,
             str(Path(spec.origin).resolve().parent.parent)],
            cwd=tmp, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL)

    def close(self):
        if self.process is not None:
            proc = self.process
            self.process = self.version = None
            try:
                proc.stdin.close()
                proc.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait()
            finally:
                proc.stdout.close()
        if self.directory is not None:
            shutil.rmtree(self.directory, ignore_errors=True)
            self.directory = None

    def request(self, data=None, width=None, height=None):
        with self.lock:
            timer = None
            expired = threading.Event()
            try:
                if self.process is not None and self.process.poll() is not None:
                    self.close()
                if self.process is None:
                    self._start()
                proc = self.process

                def expire():
                    expired.set()
                    proc.kill()

                timer = threading.Timer(_TIMEOUT, expire)
                timer.daemon = True
                timer.start()
                if self.version is None:
                    self.version = proc.stdout.readline(256).decode().strip()
                    if not self.version.lower().startswith(self.engine + " "):
                        hint = ("Install Chromium and check OS sandbox support."
                                if self.engine == "chromium" else "Check the resvg-py installation.")
                        raise RenderError(f"Cannot start {self.engine}. {hint}")
                if data is None:
                    return self.version
                proc.stdin.write(f"{width} {height} {len(data)}\n".encode())
                proc.stdin.write(data)
                proc.stdin.flush()
                size = int(proc.stdout.readline(16))
                if not 0 < size <= 128 * 1024**2:
                    raise ValueError
                png = proc.stdout.read(size)
                if len(png) != size:
                    raise ValueError
                return png
            except (RenderError, OSError, ValueError, ImportError, subprocess.SubprocessError) as exc:
                self.close()
                if expired.is_set():
                    raise RenderError(f"{self.engine} timed out after {_TIMEOUT} seconds.") from exc
                if isinstance(exc, RenderError):
                    raise
                raise RenderError(f"{self.engine} could not render the SVG.") from exc
            except BaseException:
                # An interrupted pipe transfer must not poison a future request.
                self.close()
                raise
            finally:
                if timer is not None:
                    timer.cancel()


def _init_workers():
    # Never share a worker pipe or a locked mutex across forked clients.
    global _workers
    _workers = {engine: _Worker(engine) for engine in _MODULES}


_init_workers()
if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_init_workers)


@atexit.register
def _shutdown():
    for worker in _workers.values():
        worker.close()


def _worker(engine):
    if not isinstance(engine, str) or engine not in _workers:
        raise RenderError("Expected engine 'resvg' or 'chromium'.")
    return _workers[engine]


def version_extra(engine: str) -> str:
    """Verify the optional engine starts and return its actual version."""
    return _worker(engine).request()


def render_extra(data: bytes, width: int, height: int, engine: str) -> Image.Image:
    """Render a static local SVG with an explicitly selected optional engine."""
    from PIL import Image
    worker = _worker(engine)
    if (any(type(n) is not int or not 1 <= n <= _MAX_EDGE for n in (width, height))
            or width * height > _MAX_PIXELS):
        raise RenderError("Use positive integer dimensions up to 8192 per side and 16 MP total.")
    try:
        parse(data)
    except SVGError as exc:
        raise RenderError(str(exc)) from exc
    png = worker.request(data, width, height)
    try:
        with Image.open(BytesIO(png), formats=["PNG"]) as img:
            if img.size == (width, height):
                rgba = img.convert("RGBA")
            elif (engine == "resvg" and img.width <= width and img.height <= height
                  and (img.width == width or img.height == height)):
                # resvg-py fits the intrinsic aspect ratio in the given box.
                # Center on a transparent canvas, without resampling pixels.
                rgba = Image.new("RGBA", (width, height))
                rgba.paste(img.convert("RGBA"), ((width - img.width) // 2, (height - img.height) // 2))
            else:
                raise RenderError(f"{engine} rendered {img.size} instead of {(width, height)}.")
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise RenderError(f"{engine} produced invalid PNG output.") from exc
    mask = rgba.getchannel("A").point([255] + [0] * 255)
    rgba.paste((0, 0, 0, 0), (0, 0, width, height), mask)
    return rgba
