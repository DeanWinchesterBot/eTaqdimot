"""templates/ papkasidagi .pptx/.potx fayllardan mini app uchun docs/files.js yasaydi (faqat standart kutubxonalar)."""
import glob, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile, zlib

SRC, OUT = "templates", os.path.join("docs", "files.js")
PREV = os.path.join("docs", "previews")
FONTS = ["Calibri", "Georgia", "Arial", "Cambria"]


def lum(c):
    return (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def scale(c, k):
    return [max(0, min(255, int(v * k))) for v in c]


def lighter(c, k):
    return [int(v + (255 - v) * k) for v in c]


def mix(a, b, k):
    return [int(x + (y - x) * k) for x, y in zip(a, b)]


def tcolor(xml, tag):
    m = re.search(r'<a:' + tag + r'>\s*<a:(?:srgbClr\s+val|sysClr\s+val="[^"]*"\s+lastClr)="([0-9A-Fa-f]{6})"', xml)
    return rgb(m.group(1)) if m else None


def theme_of(path):
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if re.match(r"ppt/theme/theme\d+\.xml$", n))
        xml = z.read(names[0]).decode("utf8", "ignore")
    dark = tcolor(xml, "dk2")
    if not dark or lum(dark) > 0.5:
        dark = tcolor(xml, "dk1") or [30, 58, 138]
    for _ in range(10):
        if lum(dark) <= 0.45:
            break
        dark = scale(dark, 0.8)
    acc = tcolor(xml, "accent1")
    if not acc or lum(acc) > 0.8:
        acc = tcolor(xml, "accent2") or [37, 99, 235]
    for _ in range(10):
        if lum(acc) <= 0.8:
            break
        acc = scale(acc, 0.85)
    m = re.search(r'<a:majorFont>\s*<a:latin\s+typeface="([^"]*)"', xml)
    f = m.group(1) if m else ""
    font = next((x for x in FONTS if x.lower() == f.lower()), None) or (
        "Georgia" if re.search(r"times|garamond|palatino|book|serif|georgia|cambria", f, re.I) else "Calibri")
    return dark, acc, font


def render_preview(path, tid):
    """pptx -> docs/previews/<id>.jpg (titul) va <id>_2.jpg (ikkinchi slayd). Qaytaradi: (img, img2)."""
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if not office or not shutil.which("pdftoppm"):
        return False, False
    digest = hashlib.sha1(open(path, "rb").read()).hexdigest()
    p1, p2, mark = (os.path.join(PREV, f"{tid}{x}") for x in (".jpg", "_2.jpg", ".sha"))
    if os.path.exists(p1) and os.path.exists(mark) and open(mark).read() == digest:
        return True, os.path.exists(p2)
    work = tempfile.mkdtemp()
    try:
        subprocess.run([office, "--headless", f"-env:UserInstallation=file://{work}/lo", "--convert-to", "pdf",
                        "--outdir", work, path], check=True, timeout=180, capture_output=True)
        pdf = os.path.join(work, os.path.splitext(os.path.basename(path))[0] + ".pdf")
        subprocess.run(["pdftoppm", "-jpeg", "-jpegopt", "quality=72", "-r", "48", "-f", "1", "-l", "2", pdf,
                        os.path.join(work, "pg")], check=True, timeout=120, capture_output=True)
        pages = sorted(glob.glob(os.path.join(work, "pg*.jpg")))
        if not pages:
            return False, False
        os.makedirs(PREV, exist_ok=True)
        shutil.copy(pages[0], p1)
        if len(pages) > 1:
            shutil.copy(pages[1], p2)
        elif os.path.exists(p2):
            os.remove(p2)
        open(mark, "w").write(digest)
        return True, len(pages) > 1
    except Exception as e:
        print("Rasm yaratilmadi:", os.path.basename(path), str(e)[:100])
        return False, False
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    items, used = [], set()
    for fname in sorted(os.listdir(SRC)) if os.path.isdir(SRC) else []:
        if not fname.lower().endswith((".pptx", ".potx")):
            continue
        try:
            dark, acc, font = theme_of(os.path.join(SRC, fname))
        except Exception as e:
            print("O'tkazib yuborildi:", fname, e)
            continue
        stem = re.sub(r"[|~&=#%<>]", " ", os.path.splitext(fname)[0]).strip()
        cat = ""
        if " - " in stem:   # "Talim - Qizil kitob" -> kategoriya "Talim", nom "Qizil kitob"
            cat, stem = (x.strip() for x in stem.split(" - ", 1))
        base = stem[:20] or "Shablon"
        nm, k = base, 2
        while nm.lower() in used:
            nm, k = f"{base[:17]} {k}", k + 1
        used.add(nm.lower())
        tid = 100000 + zlib.crc32(fname.encode("utf-8")) % 900000
        img, img2 = render_preview(os.path.join(SRC, fname), tid)
        items.append(dict(id=tid, name=nm, cat=cat[:16], img=img, img2=img2, emoji="📄", dark=dark, accent=acc,
                          bg=lighter(acc, 0.95), text=mix(dark, [0, 0, 0], 0.45), border=lighter(dark, 0.82),
                          card=[255, 255, 255], head=dark, hl=dark, header="bar", title="dark", cardstyle="white",
                          badge="oval", font=font))
    os.makedirs("docs", exist_ok=True)
    keep = {str(i["id"]) for i in items}
    for f in glob.glob(os.path.join(PREV, "*")):   # o'chirilgan shablonlarning rasmlarini tozalash
        if os.path.basename(f).split(".")[0].split("_")[0] not in keep:
            os.remove(f)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("/* avtomatik yaratilgan: templates/ papkasidagi fayllar */\nwindow.FILE_DESIGNS = " +
                json.dumps(items, ensure_ascii=False) + ";\n")
    print(len(items), "ta shablon yozildi")


main()
