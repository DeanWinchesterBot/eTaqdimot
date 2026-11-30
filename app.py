import os
import sys
import re
import json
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

BOT_TOKEN = (os.environ.get("BOT_TOKEN") or "").strip()
GEMINI_API_KEY = (os.environ.get("GEMINI_API_KEY") or "").strip()
DAILY_LIMIT = int(os.environ.get("DAILY_LIMIT", "3"))      # bitta foydalanuvchiga kuniga
USE_IMAGES = os.environ.get("USE_IMAGES", "1") == "1"
MAX_IMAGES = int(os.environ.get("MAX_IMAGES", "6"))
IMAGE_MODEL = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")
PEXELS_API_KEY = (os.environ.get("PEXELS_API_KEY") or "").strip()
IMAGE_SOURCE = os.environ.get("IMAGE_SOURCE", "gemini")  # "gemini" yoki "pexels"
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
        })
    if len(slides) < 2:
        raise ValueError("Gemini yaroqli slaydlar qaytarmadi")
    return slides[:count]


def generate_slide_data(topic: str, count: int):
    if not client:
        raise RuntimeError("GEMINI_API_KEY sozlanmagan.")

    prompt = f"""
Mavzu: "{topic}".
Shu mavzuda {count} ta slayddan iborat professional taqdimot tuzib ber.
1-slayd titul slaydi: "title" - taqdimot nomi, "points" - bitta qisqa kichik sarlavha, "highlight" - bo'sh qoldir.
Oxirgi slayd xulosa bo'lsin.
Qolgan har bir slaydda:
- "title": aniq va qisqa sarlavha;
- "points": aynan 4 ta punkt. Har biri "Qisqa sarlavha: 1-2 jumlali tushuntirish" ko'rinishida (jami 15-25 so'z), imkon bo'lsa aniq misol bilan. Aniq bilmagan raqam, foiz yoki statistikani o'ylab topma;
- "highlight": shu slaydning asosiy fikri, bitta lo'nda jumla (10-16 so'z).
Matnlar o'zbek tilida (lotin), mazmunli va takrorsiz bo'lsin.
"image_prompt" - inglizcha, 8-14 so'z, slayd mavzusiga mos aniq sahna yoki obyekt tavsifi (matnsiz, yozuvsiz).

Javobni FAQAT JSON massiv ko'rinishida qaytar:
[{{"title": "...", "points": ["...", "..."], "highlight": "...", "image_prompt": "..."}}]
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
                config=types.GenerateContentConfig(response_mime_type="application/json"),
            )
            return clean_slides(json.loads(resp.text), count)
        except Exception as e:
            last = e
            print(f"Gemini urinish {attempt + 1}/5 ({model}) xato: {e}")
            time.sleep(3 * (attempt + 1))
    raise last


# ---------------------------------------------------------------- rasm
def image_from_gemini(prompt: str):
    if not client:
        return None
    full = (
        f"{prompt}. Clean modern flat illustration, soft blue and white palette, "
        "professional presentation style, no text, no letters, no watermark."
    )
    resp = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=full,
        config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"]),
    )
    for cand in resp.candidates or []:
        for part in (cand.content.parts if cand.content else []) or []:
            data = getattr(getattr(part, "inline_data", None), "data", None)
            if data:
                return data
    return None


def image_from_pexels(prompt: str):
    if not PEXELS_API_KEY:
        return None
    r = requests.get(
        "https://api.pexels.com/v1/search",
        headers={"Authorization": PEXELS_API_KEY},
        params={"query": prompt[:100], "per_page": 1, "orientation": "portrait"},
        timeout=20,
    )
    r.raise_for_status()
    photos = r.json().get("photos") or []
    if not photos:
        return None
    img = requests.get(photos[0]["src"]["large"], timeout=25)
    img.raise_for_status()
    return img.content


def download_single_image(task):
    idx, prompt, filename = task
    sources = [image_from_gemini, image_from_pexels]
    if IMAGE_SOURCE == "pexels":
        sources.reverse()
    for fn in sources:
        try:
            data = fn(prompt)
            if data and len(data) > 1000:
                with open(filename, "wb") as f:
                    f.write(data)
                return idx, filename
        except Exception as e:
            print(f"Rasm {idx} ({fn.__name__}) xatosi: {e}")
    return idx, None


# ---------------------------------------------------------------- PPTX
WHITE = RGBColor(255, 255, 255)
SOFT = RGBColor(219, 230, 255)
MUTED = RGBColor(95, 105, 125)
BORDER = RGBColor(214, 222, 238)


def add_shape(slide, kind, x, y, w, h, fill, line=None):
    shp = slide.shapes.add_shape(kind, x, y, w, h)
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(1)
    shp.shadow.inherit = False
    return shp


def add_rect(slide, x, y, w, h, color):
    return add_shape(slide, MSO_SHAPE.RECTANGLE, x, y, w, h, color)


def split_point(text):
    """'Sarlavha: tushuntirish' -> (sarlavha, tushuntirish)"""
    if ":" in text[:70]:
        head, body = text.split(":", 1)
        if body.strip():
            return head.strip(), body.strip()
    return "", text.strip()


def build_title_slide(prs, item):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = NAVY
    add_rect(slide, 0, 0, Inches(0.45), prs.slide_height, ACCENT)
    add_shape(slide, MSO_SHAPE.OVAL, Inches(9.6), Inches(-1.6), Inches(6.2), Inches(6.2), RGBColor(26, 52, 108))
    add_shape(slide, MSO_SHAPE.OVAL, Inches(11.0), Inches(4.6), Inches(3.6), Inches(3.6), RGBColor(32, 64, 130))

    tb = slide.shapes.add_textbox(Inches(1.2), Inches(2.1), Inches(9.8), Inches(3.0))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = item["title"]
    p.font.size = Pt(48 if len(item["title"]) < 45 else 38)
    p.font.bold = True
    p.font.color.rgb = WHITE
    if item["points"]:
        p2 = tf.add_paragraph()
        p2.text = split_point(item["points"][0])[1]
        p2.font.size = Pt(22)
        p2.font.color.rgb = SOFT
        p2.space_before = Pt(20)

    tag = slide.shapes.add_textbox(Inches(1.2), Inches(6.5), Inches(6), Inches(0.5))
    tag.text_frame.word_wrap = True
    tp = tag.text_frame.paragraphs[0]
    tp.alignment = 1
    tp.text = "eTaqdimot"
    tp.font.size = Pt(14)
    tp.font.color.rgb = SOFT


def build_content_slide(prs, item, number, img_path=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = BG
    W = prs.slide_width

    # sarlavha paneli
    add_rect(slide, 0, 0, W, Inches(1.3), NAVY)
    add_rect(slide, 0, Inches(1.3), W, Inches(0.07), ACCENT)
    tb = slide.shapes.add_textbox(Inches(0.7), Inches(0.2), Inches(11.0), Inches(0.9))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = item["title"]
    p.font.size = Pt(32 if len(item["title"]) < 45 else 26)
    p.font.bold = True
    p.font.color.rgb = WHITE
    badge = add_shape(slide, MSO_SHAPE.OVAL, Inches(12.0), Inches(0.3), Inches(0.7), Inches(0.7), ACCENT)
    bt = badge.text_frame
    bt.paragraphs[0].text = str(number)
    bt.paragraphs[0].font.size = Pt(18)
    bt.paragraphs[0].font.bold = True
    bt.paragraphs[0].font.color.rgb = WHITE
    bt.paragraphs[0].alignment = 2  # center

    points = item["points"] or [""]
    n = len(points)
    has_hl = bool(item.get("highlight"))
    top = 1.7
    bottom = 6.2 if has_hl else 7.0
    gap = 0.15
    card_h = (bottom - top - gap * (n - 1)) / n
    card_w = 7.9 if img_path else 11.95
    lead_pt = 22 if n <= 4 else 19
    body_pt = 18 if n <= 4 else 15

    for i, pt in enumerate(points):
        y = top + i * (card_h + gap)
        card = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.7), Inches(y),
                         Inches(card_w), Inches(card_h), WHITE, BORDER)
        card.adjustments[0] = 0.12
        num = add_shape(slide, MSO_SHAPE.OVAL, Inches(0.95), Inches(y + card_h / 2 - 0.3),
                        Inches(0.6), Inches(0.6), ACCENT)
        nt = num.text_frame.paragraphs[0]
        nt.text = str(i + 1)
        nt.font.size = Pt(18)
        nt.font.bold = True
        nt.font.color.rgb = WHITE
        nt.alignment = 2

        head, body = split_point(pt)
        box = slide.shapes.add_textbox(Inches(1.8), Inches(y + 0.05), Inches(card_w - 1.4), Inches(card_h - 0.1))
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = 3  # middle
        first = True
        if head:
            hp = tf.paragraphs[0]
            hp.text = head
            hp.font.size = Pt(lead_pt)
            hp.font.bold = True
            hp.font.color.rgb = NAVY
            first = False
        bp = tf.paragraphs[0] if first else tf.add_paragraph()
        bp.text = body
        bp.font.size = Pt(body_pt)
        bp.font.color.rgb = TEXT

    if img_path:
        pic_w, pic_h = 3.75, bottom - top
        try:
            from PIL import Image
            with Image.open(img_path) as im:
                ratio = im.width / im.height
            target = pic_w / pic_h
            pic = slide.shapes.add_picture(img_path, Inches(8.9), Inches(top),
                                           width=Inches(pic_w), height=Inches(pic_h))
            if ratio > target:
                c = (1 - target / ratio) / 2
                pic.crop_left = pic.crop_right = c
            else:
                c = (1 - ratio / target) / 2
                pic.crop_top = pic.crop_bottom = c
            pic.line.color.rgb = BORDER
            pic.line.width = Pt(1)
        except Exception as e:
            print("Rasm joylashda xato:", e)

    if has_hl:
        strip = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.7), Inches(6.4),
                          Inches(11.95), Inches(0.75), NAVY)
        strip.adjustments[0] = 0.2
        add_rect(slide, Inches(0.7), Inches(6.4), Inches(0.12), Inches(0.75), ACCENT)
        st = slide.shapes.add_textbox(Inches(1.1), Inches(6.4), Inches(11.4), Inches(0.75))
        stf = st.text_frame
        stf.word_wrap = True
        stf.vertical_anchor = 3
        sp = stf.paragraphs[0]
        sp.text = item["highlight"]
        sp.font.size = Pt(17)
        sp.font.bold = True
        sp.font.color.rgb = WHITE


def build_pptx(slides_data: list, output_file: str):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    image_paths, tasks = {}, []
    stamp = int(time.time() * 1000)
    if USE_IMAGES:
        for idx, item in enumerate(slides_data):
            if 0 < idx < len(slides_data) - 1 and len(tasks) < MAX_IMAGES:
                tasks.append((idx, item["image_prompt"], f"img_{idx}_{stamp}.png"))
    if tasks:
        with ThreadPoolExecutor(max_workers=3) as ex:
            for idx, path in ex.map(download_single_image, tasks):
                if path:
                    image_paths[idx] = path

    try:
        last = len(slides_data) - 1
        for idx, item in enumerate(slides_data):
            if idx == 0:
                build_title_slide(prs, item)
            else:
                img = image_paths.get(idx) if idx != last else None
                build_content_slide(prs, item, idx + 1, img)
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
    print("Telegram bot polling boshlandi...")
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print("Polling xatosi:", e)
            time.sleep(5)


if __name__ == "__main__":
    run_bot()
