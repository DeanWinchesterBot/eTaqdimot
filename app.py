import os
import re
import sys
import json
import uuid
import time
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor

import psycopg
import telebot
from google import genai
from google.genai import types
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

# ------------------------------- Config
BOT_TOKEN = (os.getenv("BOT_TOKEN") or "").strip()
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]
DAILY_LIMIT = max(0, int(os.getenv("DAILY_LIMIT", "3")))
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
DB_TIMEZONE = os.getenv("DB_TIMEZONE", "Asia/Tashkent")
ADMIN_IDS = {
    int(value.strip()) for value in os.getenv("ADMIN_IDS", "").split(",")
    if value.strip().isdigit()
}
MAX_SLIDES = 25
MIN_SLIDES = 3

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("etaqdimot")

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is required")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY environment variable is required")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL environment variable is required")

bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=4)
ai = genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(timeout=120000))
executor = ThreadPoolExecutor(max_workers=3)


# ------------------------------- Database
def db():
    return psycopg.connect(DATABASE_URL)


def local_today():
    return datetime.now(ZoneInfo(DB_TIMEZONE)).date()


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT NOT NULL DEFAULT '',
                first_name TEXT NOT NULL DEFAULT '',
                bonus_balance INTEGER NOT NULL DEFAULT 0 CHECK (bonus_balance >= 0),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                referred_id BIGINT PRIMARY KEY REFERENCES users(user_id),
                inviter_id BIGINT NOT NULL REFERENCES users(user_id),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CHECK (referred_id <> inviter_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_usage (
                user_id BIGINT NOT NULL REFERENCES users(user_id),
                usage_date DATE NOT NULL,
                used_count INTEGER NOT NULL DEFAULT 0 CHECK (used_count >= 0),
                PRIMARY KEY (user_id, usage_date)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS consumptions (
                token UUID PRIMARY KEY,
                user_id BIGINT NOT NULL REFERENCES users(user_id),
                kind TEXT NOT NULL CHECK (kind IN ('bonus', 'daily', 'admin')),
                usage_date DATE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
    log.info("PostgreSQL schema is ready")


def register_user(user_id, username="", first_name="", referrer_id=None):
    """Register only once. A referral can credit an inviter only for a truly new user."""
    with db() as conn:
        created = conn.execute(
            """INSERT INTO users(user_id, username, first_name)
               VALUES (%s, %s, %s)
               ON CONFLICT (user_id) DO NOTHING
               RETURNING user_id""",
            (user_id, username or "", first_name or ""),
        ).fetchone()
        is_new = created is not None

        if not is_new:
            conn.execute(
                "UPDATE users SET username=%s, first_name=%s WHERE user_id=%s",
                (username or "", first_name or "", user_id),
            )

        if is_new and referrer_id and referrer_id != user_id:
            inviter = conn.execute(
                "SELECT user_id FROM users WHERE user_id=%s FOR UPDATE",
                (referrer_id,),
            ).fetchone()
            if inviter:
                linked = conn.execute(
                    """INSERT INTO referrals(referred_id, inviter_id)
                       VALUES (%s, %s)
                       ON CONFLICT (referred_id) DO NOTHING
                       RETURNING referred_id""",
                    (user_id, referrer_id),
                ).fetchone()
                if linked:
                    conn.execute(
                        "UPDATE users SET bonus_balance=bonus_balance+1 WHERE user_id=%s",
                        (referrer_id,),
                    )
                    log.info("Referral credited: inviter=%s new_user=%s", referrer_id, user_id)
    return is_new


def consume_one(user_id):
    """Return a unique consumption token, or None if the daily quota is exhausted."""
    token = uuid.uuid4()
    if user_id in ADMIN_IDS:
        with db() as conn:
            conn.execute(
                "INSERT INTO consumptions(token,user_id,kind) VALUES (%s,%s,'admin')",
                (token, user_id),
            )
        return token

    today = local_today()
    with db() as conn:
        conn.execute(
            "INSERT INTO users(user_id) VALUES (%s) ON CONFLICT (user_id) DO NOTHING",
            (user_id,),
        )
        user = conn.execute(
            "SELECT bonus_balance FROM users WHERE user_id=%s FOR UPDATE",
            (user_id,),
        ).fetchone()

        if user[0] > 0:
            conn.execute(
                "UPDATE users SET bonus_balance=bonus_balance-1 WHERE user_id=%s",
                (user_id,),
            )
            kind = "bonus"
        else:
            conn.execute(
                """INSERT INTO daily_usage(user_id,usage_date,used_count)
                   VALUES (%s,%s,0) ON CONFLICT (user_id,usage_date) DO NOTHING""",
                (user_id, today),
            )
            used = conn.execute(
                """SELECT used_count FROM daily_usage
                   WHERE user_id=%s AND usage_date=%s FOR UPDATE""",
                (user_id, today),
            ).fetchone()[0]
            if used >= DAILY_LIMIT:
                return None
            conn.execute(
                """UPDATE daily_usage SET used_count=used_count+1
                   WHERE user_id=%s AND usage_date=%s""",
                (user_id, today),
            )
            kind = "daily"

        conn.execute(
            """INSERT INTO consumptions(token,user_id,kind,usage_date)
               VALUES (%s,%s,%s,%s)""",
            (token, user_id, kind, today),
        )
    return token


def refund_consumption(token):
    """Refund exactly the quota item reserved for a failed generation."""
    if not token:
        return
    with db() as conn:
        row = conn.execute(
            "SELECT user_id,kind,usage_date FROM consumptions WHERE token=%s FOR UPDATE",
            (token,),
        ).fetchone()
        if not row:
            return
        user_id, kind, usage_date = row
        if kind == "bonus":
            conn.execute(
                "UPDATE users SET bonus_balance=bonus_balance+1 WHERE user_id=%s",
                (user_id,),
            )
        elif kind == "daily":
            conn.execute(
                """UPDATE daily_usage SET used_count=GREATEST(0,used_count-1)
                   WHERE user_id=%s AND usage_date=%s""",
                (user_id, usage_date),
            )
        conn.execute("DELETE FROM consumptions WHERE token=%s", (token,))


def get_referral_stats(user_id):
    with db() as conn:
        invited = conn.execute(
            "SELECT COUNT(*) FROM referrals WHERE inviter_id=%s",
            (user_id,),
        ).fetchone()[0]
        balance = conn.execute(
            "SELECT bonus_balance FROM users WHERE user_id=%s",
            (user_id,),
        ).fetchone()
    return invited, balance[0] if balance else 0


# ------------------------------- Request parsing and Gemini
COUNT_RE = re.compile(
    r"(\d+)\s*(?:ta\s+)?(?:betlik|slaydlik|sahifalik|bet|slayd|sahifa|ta)\b",
    re.IGNORECASE,
)
FILLER_RE = re.compile(
    r"\b(mavzusida|mavzuda|haqida|kerak|tayyorlab|tayyorla|qilib|ber|menga|iltimos|taqdimot|slayd)\b",
    re.IGNORECASE,
)


def parse_request(raw):
    match = COUNT_RE.search(raw)
    count = int(match.group(1)) if match else 10
    count = max(MIN_SLIDES, min(count, MAX_SLIDES))
    topic = COUNT_RE.sub(" ", raw)
    topic = FILLER_RE.sub(" ", topic)
    topic = re.sub(r"\s+", " ", topic).strip(" .,:;-") or raw.strip()
    return topic[:200], count


def generate_slide_data(topic, count):
    prompt = f"""
O'zbek tilida (lotin yozuvida) {count} slaydli taqdimot tuz.
Mavzu: {topic}
Har bir slaydda title, points (3-5 ta punkt), highlight (asosiy fikr) bo'lsin.
Birinchi slayd titul, ikkinchi kirish, oxirgisi xulosa bo'lsin.
Faktlarni uydirma. Matn lo'nda, tushunarli va imloviy jihatdan to'g'ri bo'lsin.
Faqat quyidagi shakldagi JSON massivni qaytar:
[
 {{"title":"Sarlavha","points":["Qisqa sarlavha: izoh","..."],"highlight":"Asosiy fikr"}}
]
"""
    response = ai.models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            max_output_tokens=12000,
            temperature=0.35,
        ),
    )
    raw = json.loads(response.text or "[]")
    if isinstance(raw, dict):
        raw = raw.get("slides", [])
    slides = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title", "")).strip()
        points = [str(x).strip() for x in item.get("points", []) if str(x).strip()]
        if title:
            slides.append({
                "title": title[:120],
                "points": points[:5] or ["Mavzu bo'yicha asosiy ma'lumotlar."],
                "highlight": str(item.get("highlight", "")).strip()[:250],
            })
    if len(slides) < 2:
        raise ValueError("Gemini yetarli slayd yaratmadi")
    return slides[:count]


# ------------------------------- PowerPoint design
NAVY = RGBColor(18, 38, 82)
BLUE = RGBColor(37, 99, 235)
INK = RGBColor(35, 38, 45)
PALE = RGBColor(246, 248, 252)
WHITE = RGBColor(255, 255, 255)


def add_text(slide, x, y, w, h, text, size=20, bold=False, color=INK, align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Inches(0.08)
    frame.margin_right = Inches(0.08)
    frame.margin_top = Inches(0.04)
    frame.margin_bottom = Inches(0.04)
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = frame.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.name = "Aptos"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    return box


def add_rect(slide, x, y, w, h, color, radius=True):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape


def split_point(value):
    if ":" in value[:65]:
        left, right = value.split(":", 1)
        if right.strip():
            return left.strip(), right.strip()
    return "", value


def build_pptx(slides_data, path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # Cover
    cover = prs.slides.add_slide(prs.slide_layouts[6])
    cover.background.fill.solid()
    cover.background.fill.fore_color.rgb = NAVY
    add_rect(cover, 0, 0, 0.28, 7.5, BLUE, False)
    add_rect(cover, 9.9, -1.0, 4.5, 4.5, RGBColor(29, 55, 108))
    add_text(cover, 1.0, 1.65, 10.8, 2.4, slides_data[0]["title"], 38, True, WHITE)
    subtitle = slides_data[0]["points"][0] if slides_data[0]["points"] else "Taqdimot"
    add_text(cover, 1.05, 4.15, 10.0, 0.8, subtitle, 21, False, RGBColor(190, 210, 255))
    add_text(cover, 1.05, 6.65, 5.0, 0.4, "eTaqdimot", 14, False, RGBColor(190, 210, 255))

    for index, item in enumerate(slides_data[1:], start=2):
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = PALE
        add_rect(slide, 0, 0, 13.333, 1.15, NAVY, False)
        add_rect(slide, 0, 1.15, 13.333, 0.07, BLUE, False)
        add_text(slide, 0.55, 0.12, 11.5, 0.85, item["title"], 27, True, WHITE)
        add_text(slide, 12.0, 0.2, 0.75, 0.7, str(index), 22, True, WHITE, PP_ALIGN.CENTER)

        points = item["points"]
        n = len(points)
        top = 1.55
        bottom = 6.55 if item.get("highlight") else 7.05
        gap = 0.16
        card_h = (bottom - top - gap * (n - 1)) / n
        for j, point in enumerate(points):
            y = top + j * (card_h + gap)
            add_rect(slide, 0.65, y, 12.0, card_h, WHITE)
            add_rect(slide, 0.65, y, 0.09, card_h, BLUE, False)
            add_text(slide, 0.95, y + 0.05, 0.55, card_h - 0.1, str(j + 1), 22, True, BLUE, PP_ALIGN.CENTER)
            heading, body = split_point(point)
            if heading:
                add_text(slide, 1.65, y + 0.02, 10.65, 0.35, heading, 17, True, NAVY)
                add_text(slide, 1.65, y + 0.36, 10.65, max(0.28, card_h - 0.4), body, 15, False, INK)
            else:
                add_text(slide, 1.65, y + 0.05, 10.65, card_h - 0.1, body, 16, False, INK)

        if item.get("highlight"):
            add_rect(slide, 0.65, 6.65, 12.0, 0.55, NAVY)
            add_text(slide, 0.9, 6.68, 11.5, 0.48, item["highlight"], 13, True, WHITE)

    prs.save(path)


# ------------------------------- Telegram handlers
def safe_register(message, referrer_id=None):
    user = message.from_user
    register_user(user.id, user.username, user.first_name, referrer_id)


@bot.message_handler(commands=["start", "help"])
def start_handler(message):
    uid = message.from_user.id
    referrer = None
    parts = (message.text or "").split(maxsplit=1)
    if len(parts) > 1:
        payload = parts[1].strip()
        if payload.startswith("ref") and payload[3:].isdigit():
            referrer = int(payload[3:])
        elif payload.isdigit():
            referrer = int(payload)
    try:
        safe_register(message, referrer)
    except Exception:
        log.exception("Could not register Telegram user")
        bot.reply_to(message, "Hozircha bazaga ulanishda muammo bor. Keyinroq urinib ko'ring.")
        return

    bot.reply_to(
        message,
        "Salom! ð eTaqdimot botiga xush kelibsiz.\n\n"
        "Taqdimot mavzusi va slaydlar sonini yuboring.\n"
        "Masalan: O'zbekiston tarixi 12 ta slayd\n\n"
        f"Kunlik bepul limit: {DAILY_LIMIT} ta.\n"
        "Har bir yangi do'stingiz botni taklif havolangiz orqali birinchi marta boshlasa, +1 bonus olasiz.\n"
        "Shaxsiy havola: /invite",
    )


@bot.message_handler(commands=["invite"])
def invite_handler(message):
    try:
        safe_register(message)
        me = bot.get_me()
        invited, balance = get_referral_stats(message.from_user.id)
        link = f"https://t.me/{me.username}?start=ref{message.from_user.id}"
        bot.reply_to(
            message,
            "ð Sizning shaxsiy taklif havolangiz:\n"
            f"{link}\n\n"
            f"ð¥ Taklif qilgan yangi do'stlar: {invited}\n"
            f"â­ Ishlatilmagan bonuslar: {balance}\n\n"
            "Do'stingiz havola orqali botni birinchi marta /start qilganda sizga 1 ta bonus taqdimot beriladi. "
            "Bonuslar kunlik limitdan alohida.",
            disable_web_page_preview=True,
        )
    except Exception:
        log.exception("Invite command failed")
        bot.reply_to(message, "Taklif havolasini yaratishda xato. Keyinroq urinib ko'ring.")


def process_presentation(message, topic, count, token, wait_message):
    uid = message.from_user.id
    output = f"/tmp/etaqdimot_{message.chat.id}_{uuid.uuid4().hex}.pptx"
    try:
        slides = generate_slide_data(topic, count)
        build_pptx(slides, output)
        with open(output, "rb") as file_obj:
            bot.send_document(
                message.chat.id,
                file_obj,
                caption=f"â Taqdimot tayyor!\nð {topic}\nð {len(slides)} ta slayd",
            )
        try:
            bot.delete_message(message.chat.id, wait_message.message_id)
        except Exception:
            pass
    except Exception:
        log.exception("Presentation generation failed")
        try:
            refund_consumption(token)
        except Exception:
            log.exception("Could not refund quota")
        try:
            bot.edit_message_text(
                "â Taqdimot tayyorlashda xatolik yuz berdi. Sarflangan limit qaytarildi. "
                "Birozdan keyin qayta urinib ko'ring.",
                message.chat.id,
                wait_message.message_id,
            )
        except Exception:
            bot.send_message(message.chat.id, "Taqdimot tayyorlanmadi. Sarflangan limit qaytarildi.")
    finally:
        if os.path.exists(output):
            os.remove(output)


@bot.message_handler(content_types=["text"])
def text_handler(message):
    raw = (message.text or "").strip()
    if raw.startswith("/"):
        return
    if len(raw) < 3:
        bot.reply_to(message, "Mavzuni batafsilroq yozing. Masalan: Marketing strategiyasi 10 ta slayd")
        return

    try:
        safe_register(message)
        token = consume_one(message.from_user.id)
    except Exception:
        log.exception("Quota reservation failed")
        bot.reply_to(message, "Bazaga ulanishda xato. Keyinroq urinib ko'ring.")
        return

    if token is None:
        bot.reply_to(
            message,
            f"Bugungi bepul limit ({DAILY_LIMIT} ta) tugadi. /invite orqali do'st taklif qilib bonus oling.",
        )
        return

    topic, count = parse_request(raw)
    wait = bot.reply_to(message, f"âï¸ Â«{topic}Â» mavzusida {count} slayd tayyorlanmoqda...")
    executor.submit(process_presentation, message, topic, count, token, wait)


def main():
    init_db()
    try:
        bot.remove_webhook()
    except Exception:
        log.exception("Webhook removal warning")
    log.info("eTaqdimot Telegram bot is running (public mode)")
    bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    main()