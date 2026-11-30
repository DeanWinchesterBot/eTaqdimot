import os
import sys
import re
import json
import math
import random
import time
import threading
import urllib.parse
from collections import defaultdict
from datetime import date
from concurrent.futures import ThreadPoolExecutor

import requests
import telebot
from google import genai
from google.genai import types
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN

BOT_TOKEN = (os.environ.get("BOT_TOKEN") or "").strip()
GEMINI_API_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "3"))      # bitta foydalanuvchiga kuniga
USE_IMAGES = os.environ.get("USE_IMAGES", "1") == "1"
MAX_IMAGES = int(os.environ.get("MAX_IMAGES", "6"))
PEXELS_API_KEY = (os.environ.get("PEXELS_API_KEY") or "").strip()
PIXABAY_API_KEY = (os.environ.get("PIXABAY_API_KEY") or "").strip()
IMAGE_SOURCE = os.environ.get("IMAGE_SOURCE", "pixabay")  # "pixabay" yoki "pexels"
ALLOWED_USERS = set()  # bo'sh = hamma uchun ochiq. Masalan: {123456789}
ADMIN_IDS = set()      # limitdan ozod foydalanuvchilar

NAVY = RGBColor(18, 38, 82)
ACCENT = RGBColor(37, 99, 235)
TEXT = RGBColor(35, 38, 45)
BG = RGBColor(246, 248, 252)

bot = telebot.TeleBot(BOT_TOKEN, threaded=True) if BOT_TOKEN else None
client = (
    genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(timeout=90000))
    if GEMINI_API_KEY else None
)

usage = defaultdict(lambda: {"day": None, "n": 0})
usage_lock = threading.Lock()


# ---------------------------------------------------------------- limitlar
def is_allowed(user_id: int) -> bool:
    return not ALLOWED_USERS or user_id in ALLOWED_USERS


def try_consume(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    today = date.today().isoformat()
    with usage_lock:
        u = usage[user_id]
        if u["day"] != today:
            u["day"], u["n"] = today, 0
        if u["n"] >= DAILY_LIMIT:
            return False
        u["n"] += 1
        return True


def refund(user_id: int):
    with usage_lock:
        if usage[user_id]["n"] > 0:
            usage[user_id]["n"] -= 1


# ---------------------------------------------------------------- matnni tahlil
COUNT_RE = re.compile(
    r"(\d+)\s*(?:ta\s+)?(?:betlik|slaydlik|sahifalik|bet|slayd|sahifa|ta)\b",
    re.IGNORECASE,
)
FILLER_RE = re.compile(
    r"\b(mavzusida|mavzuda|haqida|kerak|tayyorlab|tayyorla|qilib|ber|menga|iltimos|taqdimot|slayd)\b",
    re.IGNORECASE,
)


def parse_request(text: str):
    m = COUNT_RE.search(text)
    count = int(m.group(1)) if m else 10
    count = max(3, min(count, 25))
    topic = COUNT_RE.sub(" ", text)
    topic = FILLER_RE.sub(" ", topic)
    topic = re.sub(r"\s+", " ", topic).strip(" .,:;-") or text.strip()
    return topic[:200], count


# ---------------------------------------------------------------- Gemini
def clean_slides(raw, count):
    if isinstance(raw, dict):
        raw = raw.get("slides", [])
    slides = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        points = [str(p).strip() for p in (item.get("points") or []) if str(p).strip()]
        if not title:
            continue
        slides.append({
            "title": title[:120],
            "points": points[:5],
            "highlight": str(item.get("highlight") or "").strip()[:200],
            "image_prompt": str(item.get("image_prompt") or title),
            "image_query": str(item.get("image_query") or "").strip()[:80],
        })
    if len(slides) < 2:
        raise ValueError("Gemini yaroqli slaydlar qaytarmadi")
    return slides[:count]


def proofread_slides(slides):
    """Ikkinchi o'tish: imlo, grammatika, sarlavha-matn mosligini tekshirish."""
    if os.environ.get("PROOFREAD", "1") != "1" or not client:
        return slides
    payload = [{"title": x["title"], "points": x["points"], "highlight": x["highlight"]} for x in slides]
    prompt = f"""
Quyida o'zbek tilidagi (lotin) taqdimot matni JSON ko'rinishida berilgan. Muharrir sifatida tekshir va tuzat:
1. Imlo va grammatik xatolarni to'g'irla (masalan: e'tirof, rahbarlik, loyallik, ta'minlash).
2. Har bir punktda sarlavha va jumla bir-biriga mos bo'lsin. Mos bo'lmasa, jumlani sarlavhaga moslab qayta yoz.
3. Tugallanmagan, g'alati yoki ma'nosiz jumlalarni to'liq, tabiiy jumlaga aylantir.
4. O'ylab topilgan raqam, foiz yoki isbotlanmagan da'volarni olib tashla yoki ehtiyotkorroq ifodala.
Tuzilmani o'zgartirma: massiv uzunligi, har slayddagi punktlar soni va "Sarlavha: jumla" formati bir xil qolsin.
Mazmunni keraksiz qisqartirma yoki uzaytirma. Faqat JSON massivni qaytar.

{json.dumps(payload, ensure_ascii=False)}
"""
    try:
        resp = client.models.generate_content(
            model=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"),
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json", max_output_tokens=16384, temperature=0.2),
        )
        fixed = json.loads(resp.text)
        if isinstance(fixed, dict):
            fixed = fixed.get("slides", [])
        if not isinstance(fixed, list) or len(fixed) != len(slides):
            raise ValueError("tekshiruv javobi mos kelmadi")
        out = []
        for old, new in zip(slides, fixed):
            pts = [str(p).strip() for p in (new.get("points") or []) if str(p).strip()]
            title = str(new.get("title", "")).strip()
            if not title or len(pts) != len(old["points"]):
                out.append(old)
                continue
            hl = str(new.get("highlight") or "").strip()[:200] if old["highlight"] else ""
            out.append({**old, "title": title[:120], "points": pts, "highlight": hl or old["highlight"]})
        print("Matn tekshiruvdan o'tdi")
        return out
    except Exception as e:
        print("Tekshiruv bosqichi xatosi (asl matn ishlatiladi):", str(e)[:200])
        return slides


def generate_slide_data(topic: str, count: int):
    if not client:
        raise RuntimeError("GEMINI_API_KEY sozlanmagan.")

    prompt = f"""
Mavzu: "{topic}".
Shu mavzuda {count} ta slayddan iborat taqdimot tuzib ber. U tinglovchi uchun foydali, aniq va izchil bo'lsin.

UMUMIY TUZILMA: 1-slayd titul. 2-slayd kirish (tushunchasi va ahamiyati). Keyingi slaydlar mantiqiy
ketma-ketlikda, har biri bitta aniq kichik mavzuni ochadi va bir-birini takrorlamaydi. Oxirgi slayd xulosa.

MUHIM: slaydlar bir xil qolipda bo'lmasin! Har bir slaydga quyidagi "format"lardan birini tanla va
punktlarni shu formatga mos yoz. Ketma-ket ikki slayd bir xil formatda bo'lmasin, formatlar aralash kelsin:
- "tushuncha": ta'rif, asosiy belgilari, turlari, ahamiyati (3-4 punkt);
- "bosqichlar": ketma-ket jarayon, punktlar tartib bilan qadam-baqadam (4-5 punkt, sarlavha qadam nomi);
- "taqqoslash": ikki yondashuv yoki tushunchani solishtirish; sarlavhalar "Afzalligi", "Kamchiligi", "Qachon qo'llanadi" kabi (4 punkt);
- "faktlar": 3-4 ta muhim tezis, har birini jumla bilan asosla;
- "keys": BITTA aniq hayotiy voqea hikoya qilinadi: "Vaziyat", "Muammo", "Yechim", "Natija" sarlavhali punktlar (4 punkt);
- "xatolar": keng tarqalgan xatolar va to'g'ri yo'li (sarlavhada xato, jumlada qanday tuzatish) (3-4 punkt);
- "maslahatlar": amaliy tavsiyalar, sarlavhalar buyruq shaklida (masalan "Rejalashtiring") (4 punkt);
- "savol-javob": sarlavha savol shaklida, jumla qisqa javob (3-4 punkt).
"keys" formatini butun taqdimotda ko'pi bilan 2 marta ishlat. Har bir slaydga "Misol" punktini majburan qo'shma:
misol faqat kerak bo'lgan joyda, mavzuga tabiiy ravishda mos kelsa kiritiladi. Punktlar soni slaydlarda 3 dan 5 gacha bo'lib, turlicha bo'lsin.

Titul slaydi: "format": "titul", "title" - taqdimot nomi, "points" - bitta qisqa kichik sarlavha (sarlavhasiz jumla), "highlight" - bo'sh.
Xulosa slaydi: "format": "xulosa", 4 ta asosiy xulosa.

Har bir slaydda:
- "title": aniq va qisqa sarlavha;
- "points": "Qisqa sarlavha: to'liq jumla" ko'rinishida, jumla 12-20 so'z;
- sarlavha va jumla bir-biriga aniq mos bo'lsin: sarlavha nima haqida bo'lsa, jumla aynan shu haqida gapirsin;
- har bir jumla to'liq, grammatik to'g'ri va ma'noli bo'lsin;
- "samaradorlik oshadi", "muvaffaqiyatli bo'ladi" kabi umumiy, mazmunsiz gaplarni takrorlama, aniq amal, vosita yoki natijani yoz;
- aniq bilmagan raqam, foiz, statistika, qonun moddasi yoki tadqiqot nomini o'ylab topma;
- "highlight": slayd sarlavhasini takrorlamasin. U yangi, esda qoladigan fikr bo'lsin: muhim eslatma, qiziqarli fakt
  yoki amaliy xulosa (bitta to'liq jumla, 10-16 so'z). Har slaydda highlight har xil boshlansin.
Matnlar o'zbek tilida (lotin). Imloga alohida e'tibor ber (masalan: e'tirof, rahbarlik, loyallik), so'zlarni xatosiz yoz.
"image_query" - inglizcha, 2-3 ta oddiy kalit so'z (masalan "business meeting", "team work"), shu slayd mavzusiga mos fotosurat qidirish uchun. Juda tor yoki abstrakt so'z yozma.

Javobni FAQAT JSON massiv ko'rinishida qaytar:
[{{"format": "...", "title": "...", "points": ["...", "..."], "highlight": "...", "image_query": "..."}}]
"""
    models = [os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")]
    fallback = os.environ.get("GEMINI_FALLBACK_MODEL")
    if fallback:
        models.append(fallback)

    last = None
    for attempt in range(5):
        model = models[attempt % len(models)]
        try:
            resp = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(response_mime_type="application/json", max_output_tokens=16384),
            )
            return proofread_slides(clean_slides(json.loads(resp.text), count))
        except Exception as e:
            last = e
            print(f"Gemini urinish {attempt + 1}/5 ({model}) xato: {e}")
            time.sleep(3 * (attempt + 1))
    raise last


# ---------------------------------------------------------------- rasm
def image_from_pexels(query: str):
    if not PEXELS_API_KEY or not query:
        return None
    r = requests.get(
        "https://api.pexels.com/v1/search",
        headers={"Authorization": PEXELS_API_KEY},
        params={"query": query[:100], "per_page": 1, "orientation": "portrait"},
        timeout=20,
    )
    r.raise_for_status()
    photos = r.json().get("photos") or []
    if not photos:
        return None
    img = requests.get(photos[0]["src"]["large"], timeout=25)
    img.raise_for_status()
    return img.content


def image_from_pixabay(query: str):
    if not PIXABAY_API_KEY or not query:
        return None
    words = query.split()
    queries = [query[:100]] + ([" ".join(words[:2])] if len(words) > 2 else [])
    for q in queries:
        for orient in ("vertical", "all"):
            r = requests.get(
                "https://pixabay.com/api/",
                params={"key": PIXABAY_API_KEY, "q": q, "image_type": "photo",
                        "orientation": orient, "safesearch": "true", "per_page": 5},
                timeout=20,
            )
            r.raise_for_status()
            hits = r.json().get("hits") or []
            if hits:
                url = hits[0].get("largeImageURL") or hits[0]["webformatURL"]
                img = requests.get(url, timeout=25)
                img.raise_for_status()
                return img.content
    return None


def image_from_commons(query: str):
    """Kalitsiz zaxira: Wikimedia Commons (muallif litsenziyalari har xil)."""
    if not query:
        return None
    headers = {"User-Agent": "eTaqdimotBot/1.0 (telegram slide bot)"}
    r = requests.get(
        "https://commons.wikimedia.org/w/api.php",
        headers=headers,
        params={
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6, "gsrlimit": 8,
            "prop": "imageinfo", "iiprop": "url|mime|size", "iiurlwidth": 900,
        },
        timeout=20,
    )
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    for page in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        info = (page.get("imageinfo") or [{}])[0]
        if info.get("mime") in ("image/jpeg", "image/png") and info.get("width", 0) >= 700:
            img = requests.get(info.get("thumburl") or info["url"], headers=headers, timeout=25)
            img.raise_for_status()
            return img.content
    return None


def download_single_image(task):
    idx, _prompt, query, filename = task
    attempts = [("pixabay", lambda: image_from_pixabay(query)),
                ("pexels", lambda: image_from_pexels(query))]
    if IMAGE_SOURCE == "pexels":
        attempts.reverse()
    if os.environ.get("ALLOW_COMMONS", "0") == "1":
        attempts.append(("commons", lambda: image_from_commons(query)))
    for name, fn in attempts:
        try:
            data = fn()
            if data and len(data) > 1000:
                with open(filename, "wb") as f:
                    f.write(data)
                print(f"Rasm {idx}: {name} orqali olindi ({query})")
                return idx, filename
        except Exception as e:
            print(f"Rasm {idx} ({name}) xatosi: {str(e)[:200]}")
    return idx, None


# ---------------------------------------------------------------- PPTX
FONT = "Calibri"
WHITE = RGBColor(255, 255, 255)


def rgb(t):
    return RGBColor(*t)


def lighter(c, k):
    return tuple(int(v + (255 - v) * k) for v in c)


THEMES = [
    {"name": "ocean",    "dark": (18, 38, 82),  "accent": (37, 99, 235),  "bg": (246, 248, 252), "text": (35, 38, 45), "border": (214, 222, 238)},
    {"name": "emerald",  "dark": (6, 62, 54),   "accent": (16, 160, 120), "bg": (244, 251, 248), "text": (30, 44, 40), "border": (205, 230, 220)},
    {"name": "sunset",   "dark": (74, 30, 62),  "accent": (240, 110, 60), "bg": (253, 247, 244), "text": (50, 36, 40), "border": (238, 220, 214)},
    {"name": "graphite", "dark": (30, 34, 44),  "accent": (240, 160, 30), "bg": (247, 247, 248), "text": (35, 38, 45), "border": (222, 224, 230)},
    {"name": "violet",   "dark": (40, 28, 92),  "accent": (124, 58, 237), "bg": (248, 246, 254), "text": (38, 34, 55), "border": (224, 218, 244)},
]


# ---- matn o'lchamini hisoblash (sig'maslik va ustma-ust tushishning oldini oladi)
def count_lines(text, pt, width_in, bold=False):
    factor = 0.56 if bold else 0.52
    per_line = max(1, int(width_in * 72 / (factor * pt)))
    lines, cur = 1, 0
    for word in text.split():
        need = len(word) + (1 if cur else 0)
        if cur + need > per_line and cur > 0:
            lines += 1
            cur = len(word)
        else:
            cur += need
    return lines


def fit_pair(head, body, width, height, max_pt, min_pt, head_extra=4):
    for body_pt in range(max_pt, min_pt - 1, -1):
        head_pt = body_pt + head_extra
        h = 0.1
        if head:
            h += count_lines(head, head_pt, width, True) * head_pt * 1.22 / 72
        h += count_lines(body, body_pt, width) * body_pt * 1.22 / 72
        if h <= height:
            return body_pt
    return min_pt


def fit_single(text, width, height, max_pt, min_pt, bold=True):
    for pt in range(max_pt, min_pt - 1, -1):
        if count_lines(text, pt, width, bold) * pt * 1.22 / 72 + 0.08 <= height:
            return pt
    return min_pt


# ---- yordamchi chizish funksiyalari
def add_shape(slide, kind, x, y, w, h, fill, line=None):
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(1)
    shp.shadow.inherit = False
    return shp


def add_text(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.LEFT):
    """paras: [(matn, pt, qalin, rang, keyingi_oraliq_pt), ...]"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    for i, (text, pt, bold, color, space) in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        run = p.add_run()
        run.text = text
        run.font.name = FONT
        run.font.size = Pt(pt)
        run.font.bold = bold
        run.font.color.rgb = rgb(color)
        p.space_after = Pt(space)
    return tb


def badge(slide, t, x, y, d, text, pt=18):
    c = add_shape(slide, MSO_SHAPE.OVAL, x, y, d, d, t["accent"])
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = str(text)
    r.font.name = FONT
    r.font.size = Pt(pt)
    r.font.bold = True
    r.font.color.rgb = WHITE
    return c


def split_point(text):
    """'Sarlavha: tushuntirish' -> (sarlavha, tushuntirish)"""
    if ":" in text[:70]:
        head, body = text.split(":", 1)
        if body.strip():
            return head.strip(), body.strip()
    return "", text.strip()


def add_image(slide, t, path, x, y, w, h):
    try:
        from PIL import Image
        with Image.open(path) as im:
            ratio = im.width / im.height
        target = w / h
        pic = slide.shapes.add_picture(path, Inches(x), Inches(y), width=Inches(w), height=Inches(h))
        if ratio > target:
            c = (1 - target / ratio) / 2
            pic.crop_left = pic.crop_right = c
        else:
            c = (1 - ratio / target) / 2
            pic.crop_top = pic.crop_bottom = c
        pic.line.color.rgb = rgb(t["border"])
        pic.line.width = Pt(1)
        return True
    except Exception as e:
        print("Rasm joylashda xato:", e)
        return False


# ---- slayd qismlari
def slide_base(prs, t):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(t["bg"])
    return slide


def draw_header(slide, t, title, number):
    add_shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, 13.333, 1.3, t["dark"])
    add_shape(slide, MSO_SHAPE.RECTANGLE, 0, 1.3, 13.333, 0.07, t["accent"])
    pt = fit_single(title, 10.9, 1.0, 32, 20)
    add_text(slide, 0.65, 0.15, 10.9, 1.0, [(title, pt, True, WHITE, 0)])
    badge(slide, t, 12.0, 0.3, 0.7, number)


def draw_highlight(slide, t, text):
    box = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.7, 6.4, 11.95, 0.78, t["dark"])
    box.adjustments[0] = 0.2
    add_shape(slide, MSO_SHAPE.RECTANGLE, 0.7, 6.4, 0.12, 0.78, t["accent"])
    pt = fit_single(text, 11.3, 0.74, 18, 12)
    add_text(slide, 1.05, 6.4, 11.4, 0.78, [(text, pt, True, WHITE, 0)])


def layout_list(slide, t, points, top, bottom, img):
    n = len(points)
    gap = 0.15
    ch = (bottom - top - gap * (n - 1)) / n
    cw = 8.45 if img else 11.95
    tw = cw - 1.45
    sizes = []
    for p in points:
        head, body = split_point(p)
        sizes.append(fit_pair(head, body, tw, ch - 0.06, 24, 12))
    pt = min(sizes)
    for i, p in enumerate(points):
        y = top + i * (ch + gap)
        head, body = split_point(p)
        card = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.7, y, cw, ch, (255, 255, 255), t["border"])
        card.adjustments[0] = 0.12
        badge(slide, t, 0.95, y + ch / 2 - 0.3, 0.6, i + 1)
        paras = []
        if head:
            paras.append((head, pt + 4, True, t["dark"], 2))
        paras.append((body, pt, False, t["text"], 0))
        add_text(slide, 1.75, y + 0.05, tw, ch - 0.1, paras)
    if img:
        add_image(slide, t, img, 9.35, top, 3.3, bottom - top)


def layout_split(slide, t, points, top, bottom, img):
    n = len(points)
    add_image(slide, t, img, 0.7, top, 3.9, bottom - top)
    x0, w = 4.9, 7.75
    ih = (bottom - top) / n
    tw = w - 1.0
    pt = min(fit_pair(*split_point(p), tw, ih - 0.12, 24, 11) for p in points)
    for i, p in enumerate(points):
        y = top + i * ih
        head, body = split_point(p)
        add_text(slide, x0, y, 0.8, ih, [(str(i + 1), 34, True, t["accent"], 0)], align=PP_ALIGN.CENTER)
        paras = []
        if head:
            paras.append((head, pt + 4, True, t["dark"], 2))
        paras.append((body, pt, False, t["text"], 0))
        add_text(slide, x0 + 0.9, y + 0.03, tw, ih - 0.06, paras)
        if i < n - 1:
            add_shape(slide, MSO_SHAPE.RECTANGLE, x0, y + ih - 0.01, w, 0.02, t["border"])


def layout_grid(slide, t, points, top, bottom, img=None):
    n = len(points)
    cols = 2 if n > 1 else 1
    rows = math.ceil(n / cols)
    gap = 0.2
    full_w = 11.95
    cw = (full_w - gap * (cols - 1)) / cols
    ch = (bottom - top - gap * (rows - 1)) / rows
    spans = []
    for i in range(n):
        last_alone = (i == n - 1 and n % cols == 1 and cols > 1)
        spans.append(full_w if last_alone else cw)
    pt = min(
        fit_pair(*split_point(p), w - 1.25, ch - 0.25, 20, 11)
        for p, w in zip(points, spans)
    )
    for i, p in enumerate(points):
        r, c = divmod(i, cols)
        x = 0.7 + c * (cw + gap)
        y = top + r * (ch + gap)
        w = spans[i]
        head, body = split_point(p)
        card = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, ch, (255, 255, 255), t["border"])
        card.adjustments[0] = 0.08
        add_shape(slide, MSO_SHAPE.RECTANGLE, x + 0.02, y + 0.25, 0.08, ch - 0.5, t["accent"])
        badge(slide, t, x + 0.3, y + 0.2, 0.55, i + 1, 16)
        paras = []
        if head:
            paras.append((head, pt + 4, True, t["dark"], 2))
        paras.append((body, pt, False, t["text"], 0))
        add_text(slide, x + 1.0, y + 0.12, w - 1.2, ch - 0.24, paras)


def build_title_slide(prs, t, item):
    slide = slide_base(prs, t)
    slide.background.fill.fore_color.rgb = rgb(t["dark"])
    add_shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, 0.45, 7.5, t["accent"])
    add_shape(slide, MSO_SHAPE.OVAL, 9.6, -1.6, 6.2, 6.2, lighter(t["dark"], 0.08))
    add_shape(slide, MSO_SHAPE.OVAL, 11.0, 4.6, 3.6, 3.6, lighter(t["dark"], 0.14))
    title = item["title"]
    sub = split_point(item["points"][0])[1] if item["points"] else ""
    tpt = fit_single(title, 9.6, 2.4, 50, 28)
    paras = [(title, tpt, True, WHITE, 18)]
    if sub:
        spt = fit_single(sub, 9.6, 1.2, 24, 14, bold=False)
        paras.append((sub, spt, False, lighter(t["accent"], 0.6), 0))
    add_text(slide, 1.2, 1.9, 9.8, 3.6, paras)
    add_text(slide, 1.2, 6.5, 6, 0.5, [("eTaqdimot", 14, False, lighter(t["dark"], 0.6), 0)])


def build_content_slide(prs, t, item, number, layout, img=None):
    slide = slide_base(prs, t)
    draw_header(slide, t, item["title"], number)
    points = item["points"] or [""]
    has_hl = bool(item.get("highlight"))
    top, bottom = 1.7, (6.2 if has_hl else 7.05)
    if layout == "split" and img:
        layout_split(slide, t, points, top, bottom, img)
    elif layout == "grid":
        layout_grid(slide, t, points, top, bottom)
    else:
        layout_list(slide, t, points, top, bottom, img)
    if has_hl:
        draw_highlight(slide, t, item["highlight"])


def build_pptx(slides_data: list, output_file: str):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    t = random.choice(THEMES)
    last = len(slides_data) - 1

    cycle = ["list", "split", "grid"]
    layouts = {}
    for idx in range(1, len(slides_data)):
        layouts[idx] = "grid" if idx == last else cycle[(idx - 1) % 3]

    image_paths, tasks = {}, []
    stamp = int(time.time() * 1000)
    if USE_IMAGES:
        for idx, item in enumerate(slides_data):
            if 0 < idx < last and layouts[idx] in ("list", "split") and len(tasks) < MAX_IMAGES:
                tasks.append((idx, item.get("image_prompt", ""), item.get("image_query") or item["title"],
                              f"img_{idx}_{stamp}.png"))
    if tasks:
        with ThreadPoolExecutor(max_workers=3) as ex:
            for idx, path in ex.map(download_single_image, tasks):
                if path:
                    image_paths[idx] = path
        print(f"Rasmlar: {len(image_paths)}/{len(tasks)} ta olindi")

    try:
        for idx, item in enumerate(slides_data):
            if idx == 0:
                build_title_slide(prs, t, item)
            else:
                build_content_slide(prs, t, item, idx + 1, layouts[idx], image_paths.get(idx))
        prs.save(output_file)
    finally:
        for path in image_paths.values():
            if os.path.exists(path):
                os.remove(path)


# ---------------------------------------------------------------- Telegram
if bot:
    @bot.message_handler(commands=["start", "help"])
    def cmd_start(message):
        if not is_allowed(message.from_user.id):
            bot.reply_to(message, "Bu bot hozircha faqat test guruhi uchun ishlaydi.")
            return
        bot.reply_to(
            message,
            "Salom! Mavzu va slaydlar sonini yozing:\n\n"
            "Menejment asoslari mavzusida 12 betlik slayd kerak\n\n"
            f"Kuniga {DAILY_LIMIT} tagacha taqdimot yasash mumkin.",
        )

    @bot.message_handler(content_types=["text"])
    def handle_text(message):
        uid = message.from_user.id
        if not is_allowed(uid):
            bot.reply_to(message, "Bu bot hozircha faqat test guruhi uchun ishlaydi.")
            return

        text = (message.text or "").strip()
        if len(text) < 3:
            bot.reply_to(message, "Mavzuni yozing, masalan: Menejment asoslari 10 ta slayd")
            return
        if not try_consume(uid):
            bot.reply_to(message, f"Bugungi limit ({DAILY_LIMIT} ta) tugadi. Ertaga qayta urinib ko'ring.")
            return

        topic, count = parse_request(text)
        wait_msg = bot.reply_to(message, f"⚙️ {topic} mavzusida {count} betlik slayd tayyorlanmoqda...")
        out_file = f"slayd_{message.chat.id}_{int(time.time())}.pptx"

        try:
            data = generate_slide_data(topic, count)
            build_pptx(data, out_file)
            with open(out_file, "rb") as f:
                bot.send_document(
                    message.chat.id, f,
                    caption=f"✅ Tayyor!\n📌 Mavzu: {topic}\n📄 Slaydlar: {len(data)} bet",
                )
            bot.delete_message(message.chat.id, wait_msg.message_id)
        except Exception as e:
            print("Xato:", repr(e))
            refund(uid)  # xato bo'lsa limit qaytariladi
            bot.edit_message_text(
                "❌ Slayd tayyorlab bo'lmadi. Birozdan keyin qayta urinib ko'ring.",
                message.chat.id, wait_msg.message_id,
            )
        finally:
            if os.path.exists(out_file):
                os.remove(out_file)


def run_bot():
    sys.stdout.reconfigure(line_buffering=True)
    if not bot:
        print("XATO: BOT_TOKEN topilmadi!")
        return
    try:
        bot.remove_webhook()
    except Exception as e:
        print("Webhook o'chirishda xato:", e)
    if not (PEXELS_API_KEY or PIXABAY_API_KEY):
        print("Eslatma: PIXABAY_API_KEY topilmadi, taqdimotlar rasmsiz chiqadi")
    print("Telegram bot polling boshlandi...")
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print("Polling xatosi:", e)
            time.sleep(5)


if __name__ == "__main__":
    run_bot()
