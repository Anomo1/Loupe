"""Decoding, perceptual hashes, thumbnails."""
import hashlib
import io
import warnings

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_PIXELS = 60_000_000  # checked from the header, before any pixel is decoded
Image.MAX_IMAGE_PIXELS = MAX_PIXELS  # Pillow warns above this and refuses at twice it; decode() refuses above it first
EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "GIF": "gif", "BMP": "bmp", "TIFF": "tif", "AVIF": "avif", "MPO": "jpg"}
SHOWABLE = {"jpg", "png", "webp", "gif", "avif"}


warnings.simplefilter("ignore", Image.DecompressionBombWarning)  # decode() refuses big images itself, before decoding


class NotImage(Exception):
    pass


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def decode(b):
    """Returns (PIL image loaded in RGB, ext, width, height, animated)."""
    try:
        im = Image.open(io.BytesIO(b))
        if im.width * im.height > MAX_PIXELS:
            raise NotImage(f"too many pixels ({im.width}x{im.height})")
        fmt = im.format or ""
        animated = bool(getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1)
        im.seek(0)
        im.load()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise NotImage(type(e).__name__)
    ext = EXT.get(fmt)
    if not ext:
        raise NotImage(f"format {fmt or 'unknown'}")
    try:
        if im.getexif().get(0x0112, 1) != 1:  # only rotate when the file says so (otherwise it is a full copy)
            im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    w, h = im.size
    if im.mode == "P" and "transparency" in im.info:
        im = im.convert("RGBA")  # palette transparency must go through RGBA (Pillow warns otherwise)
    rgb = im if im.mode == "RGB" else im.convert("RGB")
    return rgb, ext, w, h, animated


def to_int64(u):
    return u - (1 << 64) if u >= (1 << 63) else u


_K = np.arange(32)
_DCT = np.sqrt(2 / 32) * np.cos(np.pi * (2 * _K[None, :] + 1) * _K[:, None] / 64)
_DCT[0] /= np.sqrt(2)


def phash(img):
    """64-bit DCT perceptual hash as a signed int (fits SQLite)."""
    g = np.asarray(img.resize((32, 32), Image.LANCZOS).convert("L"), dtype=np.float64)
    d = (_DCT[:8] @ g @ _DCT[:8].T).flatten()
    med = np.median(d[1:])
    bits = d > med
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return to_int64(v)


def hamming_min(h, arr):
    """Smallest Hamming distance from hash h to an int64 numpy array (inf when empty)."""
    if arr is None or len(arr) == 0:
        return 99
    x = np.bitwise_xor(arr.view(np.uint64), np.uint64(h & 0xFFFFFFFFFFFFFFFF))
    bits = np.unpackbits(x.view(np.uint8).reshape(-1, 8), axis=1).sum(axis=1)
    return int(bits.min())


def thumb_bytes(img, size=420):
    t = img.copy()
    t.thumbnail((size, size * 3), Image.LANCZOS)
    out = io.BytesIO()
    t.save(out, "WEBP", quality=82, method=4)
    return out.getvalue()


def to_png(img):
    out = io.BytesIO()
    img.save(out, "PNG", optimize=False)
    return out.getvalue()


def quick_open_for_index(path):
    """Fast decode for the PC index: JPEG draft mode, small grayscale."""
    with Image.open(path) as im:
        try:
            im.draft("L", (128, 128))
        except Exception:
            pass
        im.seek(0)
        im = ImageOps.exif_transpose(im)
        return im.convert("RGB")


def upright(im, flat=False):
    """First frame, turned the way the camera meant (EXIF), with its colour profile when that still fits.

    flat=True gives RGB with any transparency laid on white (for JPEG and training sets).
    Returns (image, icc_profile or None)."""
    im.seek(0)
    src_mode = im.mode
    icc = im.info.get("icc_profile")
    alpha = "A" in im.getbands() or "transparency" in im.info
    im = ImageOps.exif_transpose(im)
    if flat:
        if alpha:
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.getchannel("A"))
            im = bg
        else:
            im = im.convert("RGB")
    elif im.mode not in ("RGB", "RGBA", "L", "LA"):
        im = im.convert("RGBA" if alpha else "RGB")
    # an RGB profile only fits RGB pixels; a CMYK or grey profile on converted pixels would shift every colour
    if src_mode not in ("RGB", "RGBA") or im.mode not in ("RGB", "RGBA"):
        icc = None
    return im, icc


def convert(b, ext):
    """Re-encodes image bytes as jpg, png or webp (the 'save as' setting)."""
    with Image.open(io.BytesIO(b)) as src:
        im, icc = upright(src, flat=ext == "jpg")
        kw = {"icc_profile": icc} if icc else {}
        out = io.BytesIO()
        if ext == "jpg":
            im.save(out, "JPEG", quality=92, optimize=True, **kw)
        elif ext == "webp":
            im.save(out, "WEBP", quality=90, method=4, **kw)
        else:
            im.save(out, "PNG", **kw)
        return out.getvalue()


def square_crop(img, size):
    """A square crop around the busiest part of the picture (edge density), resized to size x size."""
    w, h = img.size
    side = min(w, h)
    if w != h:
        g = np.asarray(img.convert("L").resize((64, max(1, round(64 * h / w))) if w >= h else (max(1, round(64 * w / h)), 64)), np.float32)
        e = np.abs(np.diff(g, axis=0))[:, :-1] + np.abs(np.diff(g, axis=1))[:-1, :]
        tot = float(e.sum()) if e.size else 0.0
        if tot <= 0:  # flat picture or a sliver: the centre
            x0, y0 = (w - side) // 2, (h - side) // 2
            img = img.crop((x0, y0, x0 + side, y0 + side))
        elif w > h:
            # column k of e is the edge between pixels k and k+1, so it sits at k+1
            cx = float((e.sum(axis=0) * (np.arange(e.shape[1]) + 1)).sum() / tot) / g.shape[1] * w
            x0 = int(min(max(cx - side / 2, 0), w - side))
            img = img.crop((x0, 0, x0 + side, side))
        else:
            cy = float((e.sum(axis=1) * (np.arange(e.shape[0]) + 1)).sum() / tot) / g.shape[0] * h
            y0 = int(min(max(cy - side / 2, 0), h - side))
            img = img.crop((0, y0, side, y0 + side))
    return img.resize((size, size), Image.LANCZOS)
