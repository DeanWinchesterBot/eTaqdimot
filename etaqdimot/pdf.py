"""Optional local PPTX-to-PDF rendering, no external uploads or AI calls."""
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from .resources import HEAVY_RENDER

MAX_SOURCE = 15 * 1024 * 1024
MAX_OUTPUT = 45 * 1024 * 1024
_render = HEAVY_RENDER


def available():
    return os.environ.get("PDF_ENABLED", "1") == "1" and bool(shutil.which("soffice") or shutil.which("libreoffice"))


def convert(source, target):
    """Render with isolated profile, one process at a time, bounded files/time."""
    if not available():
        raise RuntimeError("PDF renderer unavailable")
    if os.path.getsize(source) > MAX_SOURCE:
        raise ValueError("PDF source too large")
    # Avoid launching a heavyweight renderer when a small container is already full.
    # cgroup v2 may be absent; the host remains the final memory authority.
    try:
        limit = Path("/sys/fs/cgroup/memory.max").read_text().strip()
        current = int(Path("/sys/fs/cgroup/memory.current").read_text())
        if limit != "max" and int(limit) - current < 150 * 1024 * 1024:
            raise RuntimeError("Insufficient memory for PDF")
    except (OSError, ValueError):
        pass
    if not _render.acquire(blocking=False):
        raise RuntimeError("PDF renderer busy")
    try:
        office = shutil.which("soffice") or shutil.which("libreoffice")
        with tempfile.TemporaryDirectory(prefix="etaqdimot_pdf_") as temp:
            work = Path(temp)
            src = work / "slides.pptx"
            shutil.copyfile(source, src)
            subprocess.run([office, "--headless", "--nologo", "--nodefault", "--norestore",
                            f"-env:UserInstallation={(work / 'profile').as_uri()}",
                            "--convert-to", "pdf:impress_pdf_Export", "--outdir", str(work), str(src)],
                           check=True, timeout=80, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            out = work / "slides.pdf"
            if not out.is_file() or not 0 < out.stat().st_size <= MAX_OUTPUT:
                raise RuntimeError("Invalid PDF output")
            with out.open("rb") as f:
                if f.read(5) != b"%PDF-":
                    raise RuntimeError("Invalid PDF header")
            shutil.copyfile(out, target)
    finally:
        _render.release()
