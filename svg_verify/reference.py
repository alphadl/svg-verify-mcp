"""Raster comparison at the SVG page resolution, with a white matte.

RGB values are interpreted as decoded 8-bit channels, without ICC conversion.
The regions reported by locate() are inspection hints, never edit permissions.
"""
from __future__ import annotations

from io import BytesIO
from math import sqrt
import struct

import numpy as np
from PIL import Image, ImageOps

from .model import SVGError

MAX_REFERENCE_BYTES = 32 * 1024 * 1024
_FORMATS = ("PNG", "JPEG", "WEBP")


def _check_size(size):
    if (not isinstance(size, (list, tuple)) or len(size) != 2
            or any(type(x) is not int or not 1 <= x <= 8192 for x in size)
            or size[0] * size[1] > 16_777_216):
        raise SVGError("Reference and page must each fit 8192 px per side and 16 megapixels.")


def rgb(image: Image.Image) -> Image.Image:
    """Flatten alpha on white, including palette transparency. Discard metadata."""
    _check_size(image.size)
    if image.mode == "RGB" and "transparency" not in image.info:
        out = image.copy()
    else:
        if image.mode.startswith("I;16"):
            # Pillow's default I;16 -> RGB conversion clips samples above 255.
            if "transparency" in image.info:
                raise SVGError("Convert transparent 16-bit grayscale to 8-bit RGBA first.")
            image = image.convert("I").point(lambda x: x / 257).convert("L")
        layer = image.convert("RGBA")
        out = Image.new("RGB", image.size, "white")
        out.paste(layer, mask=layer.getchannel("A"))
    out.info.clear()
    return out


def load_reference(data: bytes, size: tuple[int, int], *, align="strict") -> Image.Image:
    """Decode a single PNG, JPEG or WebP. Never crop or silently stretch a different page."""
    _check_size(size)
    if align not in ("strict", "contain"):
        raise SVGError("Choose strict or contain alignment.")
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_REFERENCE_BYTES:
        raise SVGError("Expected nonempty reference image bytes up to 32 MiB.")
    try:
        with Image.open(BytesIO(data), formats=_FORMATS) as source:
            _check_size(source.size)
            if getattr(source, "n_frames", 1) != 1 or getattr(source, "is_animated", False):
                raise SVGError("Use a single still image as the reference.")
            fmt = source.format
            source.verify()
        with Image.open(BytesIO(data), formats=_FORMATS) as source:
            oriented = ImageOps.exif_transpose(source)
            w, h = oriented.size
            width, height = size
            if align == "strict" and abs(w * height - width * h) * 100 > width * h:
                raise SVGError("Reference aspect ratio differs from the SVG by over 1%. "
                               "Align the reference to the same canvas before comparing.")
            result = rgb(oriented)
    except SVGError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, EOFError,
            SyntaxError, ValueError, TypeError, OverflowError, IndexError, struct.error) as exc:
        raise SVGError("Invalid reference image. Use a complete PNG, JPEG or WebP.") from exc
    resized = (w, h) != tuple(size)
    if resized and align == "contain":
        result = ImageOps.pad(result, tuple(size), method=Image.Resampling.LANCZOS, color="white")
    elif resized:
        result = result.resize(tuple(size), Image.Resampling.LANCZOS)
    result.info.update(source_size=(w, h), resized=resized, format=fmt)
    return result


def _strips(ref, img):
    """Bound temporary allocations independently of full page area."""
    if ref.size != img.size or ref.mode != "RGB" or img.mode != "RGB":
        raise SVGError("Compare two aligned RGB images of the same size.")
    _check_size(ref.size)
    w, h = ref.size
    step = max(1, 524288 // w)
    for y in range(0, h, step):
        box = (0, y, w, min(h, y + step))
        a, b = ref.crop(box), img.crop(box)
        delta = np.subtract(np.asarray(a), np.asarray(b), dtype=np.int16)
        np.abs(delta, out=delta)
        yield y, a, b, delta


def metrics(ref: Image.Image, img: Image.Image) -> dict:
    """Integer RGB L1, mean per channel and edge MAE over signed luma gradients.

    A pixel counts once when any channel changes. Significant means >16 levels.
    Edge MAE compares horizontal and vertical neighbor differences, including
    boundaries between strips. Uniform brightness shifts have zero edge MAE.
    """
    absolute = changed = significant = edge = 0
    last = None
    for _, a, b, delta in _strips(ref, img):
        absolute += int(delta.sum(dtype=np.int64))
        peak = delta.max(axis=2)
        changed += int(np.count_nonzero(peak))
        significant += int(np.count_nonzero(peak > 16))
        lum = np.subtract(np.asarray(a.convert("L")), np.asarray(b.convert("L")), dtype=np.int16)
        if last is not None:
            edge += int(np.abs(lum[0] - last).sum(dtype=np.int64))
        last = lum[-1].copy()
        for axis in (0, 1):
            edge += int(np.abs(np.diff(lum, axis=axis)).sum(dtype=np.int64))
    w, h = ref.size
    return dict(abs_error=absolute, mae=absolute / (3 * w * h),
                changed_pixels=changed, significant_pixels=significant,
                edge_mae=edge / max(1, 2 * w * h - w - h))


def _peak_map(ref, img):
    peak = np.empty((ref.height, ref.width), dtype=np.uint8)
    for y, _, _, delta in _strips(ref, img):
        peak[y:y+len(delta)] = delta.max(axis=2)
    return peak


def heatmap(ref: Image.Image, img: Image.Image) -> Image.Image:
    """Max-channel error, from dark navy via blue and orange to pale yellow."""
    tiles = Image.fromarray(_peak_map(ref, img))
    stops = [0, 16, 64, 128, 255]
    colors = [(13, 27, 44), (29, 88, 162), (21, 188, 204), (255, 132, 58), (255, 246, 175)]
    lut = np.stack([np.interp(np.arange(256), stops, c) for c in zip(*colors)], axis=1)
    tiles.putpalette(lut.astype(np.uint8).tobytes())
    return tiles.convert("RGB")


def _nearby(targets, box, mask):
    # Rank by actual error overlap, penalizing broad background objects. Bounds
    # alone cannot establish which object caused the difference.
    left, top, right, bottom = box
    coverage = np.pad(mask.cumsum(0, dtype=np.int32).cumsum(1, dtype=np.int32), ((1, 0), (1, 0)))
    ranked = []
    for t in targets:
        x, y, r, b = t["box"]
        x0, y0 = max(left, x)-left, max(top, y)-top
        x1, y1 = min(right, r)-left, min(bottom, b)-top
        if x1 <= x0 or y1 <= y0:
            continue
        count = coverage[y1, x1] - coverage[y0, x1] - coverage[y1, x0] + coverage[y0, x0]
        if count:
            ranked.append((-count / sqrt((r-x)*(b-y)), t["id"]))
    ranked.sort()
    return [key for _, key in ranked[:5]]


def locate(ref: Image.Image, img: Image.Image, targets: list[dict], limit=16) -> list[dict]:
    """Rank adaptive 3×3 tile neighborhoods, then tighten to changed pixels.

    Strong differences (>16 in any channel) take priority. If the whole page
    has only faint differences, show those instead. Boxes use exclusive upper
    bounds. The score is the RMS peak-channel error inside the returned box.
    """
    if type(limit) is not int or not 1 <= limit <= 100:
        raise SVGError("Use a difference region limit between 1 and 100.")
    peak = _peak_map(ref, img)
    maximum = int(peak.max())
    if maximum == 0:
        return []
    threshold = 16 if maximum > 16 else 0
    h, w = peak.shape
    tile = max(1, min(max(4, round(max(w, h) / 32)), 96, max(w, h) // 6))
    # Reduce columns before squaring an entire high-resolution array. Summed
    # squared magnitudes favor strong local defects over diffuse JPEG noise.
    xs, ys = np.arange(0, w, tile), np.arange(0, h, tile)
    energy = np.zeros((len(ys), len(xs)), dtype=np.int64)
    for j, y in enumerate(ys):
        strip = peak[y:y+tile].astype(np.int32)
        strip[strip <= threshold] = 0
        energy[j] = np.add.reduceat((strip*strip).sum(axis=0, dtype=np.int64), xs)
    padded = np.pad(energy, 1)
    rows, cols = energy.shape
    priority = 3 * energy
    for i in range(3):
        for j in range(3):
            priority += padded[i:i+rows, j:j+cols]
    regions = []
    # Once a neighborhood is reported, the next one must not cover its tiles.
    for flat in np.argsort(-priority.ravel(), kind="stable"):
        i, j = divmod(int(flat), cols)
        if not energy[i, j]:
            continue
        x0, y0 = max(0, (j-1)*tile), max(0, (i-1)*tile)
        area = peak[y0:(i+2)*tile, x0:(j+2)*tile]
        dy, dx = np.nonzero(area > threshold)
        box = [x0+int(dx.min()), y0+int(dy.min()), x0+int(dx.max())+1, y0+int(dy.max())+1]
        x, y, r, b = box
        local = peak[y:b, x:r]
        regions.append(dict(box=box, score=sqrt(float(np.square(local, dtype=np.float64).mean())),
                            peak=int(local.max()), changed_pixels=int(np.count_nonzero(local)),
                            significant_pixels=int(np.count_nonzero(local > 16)),
                            targets=_nearby(targets, box, local > threshold)))
        if len(regions) == limit:
            break
        energy[max(0, i-2):i+3, max(0, j-2):j+3] = 0
    return regions
