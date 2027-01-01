"""Raster-only local object picker. Static by default, optional loopback editing."""
from __future__ import annotations

import base64
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
import secrets
import sys
from threading import Lock
from urllib.parse import urlsplit

from .model import read_svg, sha
from .render import render
from .targets import prepare
from .workflow import edit_bytes


def page(data, discovery, *, live=False, lang="en", sample=False):
    if lang not in ("en","zh"):
        raise ValueError("Pick en or zh.")
    if (discovery.get("status") != "ready" or not discovery.get("targets")
            or discovery.get("source_sha256") != sha(data)):
        raise ValueError("Select objects from this exact SVG before creating the picker.")
    image = render(data, *discovery["size"])
    image.info.clear()
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    payload = {k:discovery[k] for k in ("size","targets","source_sha256")}
    payload.update(live=live, sample=sample, lang=lang)
    encoded = json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",",":"))
    # No XML or SVG is loaded in the browser. Data stays inert even when a
    # label in the file contains closing tags or JS-like text.
    template = Path(__file__).with_name("picker.html").read_text(encoding="utf-8")
    return (template.replace("@@CONNECT@@", "'self'" if live else "'none'")
            .replace("@@IMAGE@@", base64.b64encode(buffer.getvalue()).decode("ascii"))
            .replace("@@DATA@@", encoded.replace("<", r"\u003c").replace(">", r"\u003e")
                     .replace("&", r"\u0026")))


def svg_pick(path, out, *, cross=False, lang="en", serve=False):
    if Path(out).exists():
        raise FileExistsError("Choose a new picker folder.")
    data = read_svg(path)
    _, d = prepare(data, cross=cross)
    if d["status"] != "ready":
        return d
    body = page(data, d, lang=lang)
    directory = Path(out)
    directory.mkdir(parents=True, exist_ok=False)
    with (directory/"index.html").open("x", encoding="utf-8") as stream:
        stream.write(body)
    if serve:
        with local_server(data, d, directory, cross=cross, lang=lang) as server:
            print("SVG Verify · " + server.picker_url + "  (Ctrl+C to stop)", file=sys.stderr, flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    return {**{k:v for k,v in d.items() if k!="targets"}, "picker":"index.html"}


def local_server(data, discovery, root, *, cross=False, lang="en"):
    """A single input snapshot, no file selectors or arbitrary filesystem routes."""
    token = "/" + secrets.token_urlsafe(24) + "/"
    html = page(data, discovery, live=True, lang=lang).encode()
    allowed = {token:(html, "text/html; charset=utf-8")}
    # Browsers can pre-open unused connections. Let GETs and idle sockets
    # coexist, but run at most one expensive edit per session.
    editing = Lock()
    reports = {}
    types = {"report.html":"text/html; charset=utf-8", "report.json":"application/json",
             "before.png":"image/png", "after.png":"image/png", "diff.png":"image/png"}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(15)

        def log_message(self, *args):
            pass  # Keep session URLs out of logs.

        def respond(self, status, content, mime="text/plain"):
            try:
                self._send(status, content, mime)
            except (ConnectionError, TimeoutError):
                # A closed tab or interrupted transfer cannot cancel an export.
                self.close_connection = True

        def _send(self, status, content, mime):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self):
            key = urlsplit(self.path).path
            if self.headers.get("Host") != host:
                return self.respond(403, b"Invalid host.")
            if key in allowed:
                return self.respond(200, *allowed[key])
            if key in reports:
                path = reports[key]
                if (not path.parent.is_symlink() and not path.is_symlink()
                        and path.is_file() and path.resolve().is_relative_to(root)):
                    return self.respond(200, path.read_bytes(), types[path.name])
            return self.respond(404, b"Not found.")

        def do_POST(self):
            if (self.path != token+"edit" or self.headers.get("Host") != host
                    or self.headers.get("Origin") != "http://"+host
                    or self.headers.get("Content-Type") != "application/json"):
                return self.respond(403, b"Request must come from this picker.")
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise ValueError("Invalid plan length.")
                plan = json.loads(self.rfile.read(length))
                if not isinstance(plan, dict) or plan.get("source_sha256") != sha(data):
                    raise ValueError("Select an object from this page.")
                if not editing.acquire(blocking=False):
                    return self.respond(409, b"A check is already running.")
                try:
                    dest = root / ("review-"+secrets.token_hex(6))
                    if dest.is_symlink() or dest.exists() or root.resolve() != root:
                        raise ValueError("Choose a new output folder.")
                    r = edit_bytes(data, plan=plan, cross=cross, out=dest)
                finally:
                    editing.release()
                for name in types:
                    if (dest/name).is_file():
                        reports[token+dest.name+"/"+name] = dest/name
                result = {k:r.get(k) for k in ("status","candidate","reasons","checks")}
                result["folder"] = dest.name
                return self.respond(200, json.dumps(result).encode(), "application/json")
            except (ValueError, OSError, RecursionError):
                return self.respond(400, b"Could not process this selection.")

    root = Path(root).resolve()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    host = "127.0.0.1:"+str(server.server_port)
    server.picker_url = "http://"+host+token
    return server
