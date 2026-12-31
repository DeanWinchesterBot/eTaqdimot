"""Bounded downloads and archives. Files are fetched only when actually needed."""
import io
import os
import zipfile
import threading

HEAVY_RENDER = threading.BoundedSemaphore(1)
from urllib.parse import quote

CHUNK = 64 * 1024


def bounded_chunks(response, limit):
    response.raise_for_status()
    declared = response.headers.get("Content-Length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise ValueError("File exceeds limit")
    count = 0
    for chunk in response.iter_content(CHUNK):
        if not chunk:
            continue
        count += len(chunk)
        if count > limit:
            raise ValueError("File exceeds limit")
        yield chunk


def telegram_chunks(bot, requests, token, file_id, limit):
    info = bot.get_file(file_id)
    if getattr(info, "file_size", 0) and info.file_size > limit:
        raise ValueError("File exceeds limit")
    path = quote(info.file_path, safe="/")
    with requests.get("https://api.telegram.org/file/bot"+token+"/"+path,
                      stream=True, timeout=(10, 25), allow_redirects=False) as response:
        if response.status_code != 200:
            raise RuntimeError("Telegram download failed")
        yield from bounded_chunks(response, limit)


def download_to(path, chunks):
    with open(path, "wb") as target:
        for chunk in chunks:
            target.write(chunk)


def stream_zip(path, items, chunks_for):
    """Write a single bounded stream at a time, without keeping original files."""
    used = set()
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        for item in items:
            base, ext = os.path.splitext(item["name"])
            name = item["name"]
            k = 2
            while name.casefold() in used:
                name = f"{base} ({k}){ext}"
                k += 1
            used.add(name.casefold())
            with archive.open(name, "w") as entry:
                for chunk in chunks_for(item):
                    entry.write(chunk)


def compact_photo(raw, max_side=1600):
    """Fit photos to slide resolution; reject oversized decompression before decoding."""
    from PIL import Image, ImageOps
    with Image.open(io.BytesIO(raw)) as src:
        if src.width * src.height > 16_000_000:
            raise ValueError("Image dimensions too large")
        src.draft("RGB", (max_side, max_side))
        im = ImageOps.exif_transpose(src)
        try:
            im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            if im.mode in ("RGBA", "LA") or "transparency" in im.info:
                base = Image.new("RGB", im.size, (255, 255, 255))
                rgba = im.convert("RGBA")
                base.paste(rgba, mask=rgba.getchannel("A"))
                rgba.close()
            else:
                base = im.convert("RGB")
            try:
                out = io.BytesIO()
                base.save(out, "JPEG", quality=88, optimize=True)
                return out.getvalue()
            finally:
                base.close()
        finally:
            im.close()
