import os
import sys
import re
import json
import math
import glob
import random
import time
import threading
import zipfile
from collections import deque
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
FREE_START = int(os.environ.get("FREE_START", "1"))          # yangi foydalanuvchiga bepul slaydlar
REFERRAL_BONUS = int(os.environ.get("REFERRAL_BONUS", "1"))  # har bir taklif qilingan do'st uchun
ADMIN_IDS = {int(x) for x in os.environ.get("ADMIN_IDS", "").replace(" ", "").split(",") if x.isdigit()}  # limitsiz
DB_PATH = os.environ.get("DB_PATH") or ("/data/etaqdimot.db" if os.path.isdir("/data") else "etaqdimot.db")
USE_IMAGES = os.environ.get("USE_IMAGES", "1") == "1"
MAX_IMAGES = int(os.environ.get("MAX_IMAGES", "6"))
PEXELS_API_KEY = (os.environ.get("PEXELS_API_KEY") or "").strip()
PIXABAY_API_KEY = (os.environ.get("PIXABAY_API_KEY") or "").strip()
IMAGE_SOURCE = os.environ.get("IMAGE_SOURCE", "pixabay")  # "pixabay" yoki "pexels"

# ZIP funksiyasi limitlari (admin uchun cheklov yo'q)
FILE_DAILY_LIMIT = int(os.environ.get("FILE_DAILY_LIMIT", "15"))   # bir kunda yuklash mumkin bo'lgan fayllar
FILE_TTL_MIN = int(os.environ.get("FILE_TTL_MIN", "30"))           # fayllar necha daqiqadan keyin o'chadi
FILE_MAX_MB = int(os.environ.get("FILE_MAX_MB", "20"))             # bitta fayl (Telegram bot yuklab olish chegarasi)
FILE_TOTAL_MB = int(os.environ.get("FILE_TOTAL_MB", "200"))        # bir vaqtda saqlanadigan jami hajm
ZIP_PART_MB = int(os.environ.get("ZIP_PART_MB", "45"))             # bitta ZIP qismi (Telegram: 50 MB gacha)

# Yuklama sozlamalari
AI_PRIMARY = os.environ.get("AI_PRIMARY", "gemini").strip().lower()  # gemini | groq | mix (yarmi-yarmi taqsimlaydi)
BOT_THREADS = int(os.environ.get("BOT_THREADS", "20"))             # xabarlarni qabul qiluvchi oqimlar (tez buyruqlar uchun)
SLIDE_WORKERS = int(os.environ.get("SLIDE_WORKERS", "4"))          # bir vaqtda yasaladigan slaydlar soni
SLIDE_QUEUE_MAX = int(os.environ.get("SLIDE_QUEUE_MAX", "60"))     # navbatda kutishi mumkin bo'lgan so'rovlar
FLOOD_MAX = int(os.environ.get("FLOOD_MAX", "8"))                  # 10 soniyada bitta foydalanuvchidan maksimal xabar

NAVY = RGBColor(18, 38, 82)
ACCENT = RGBColor(37, 99, 235)
TEXT = RGBColor(35, 38, 45)
BG = RGBColor(246, 248, 252)

def safe_err(e, n=200):
    """Xato matnini loglarga yozishdan oldin API kalitlarini yashiradi."""
    msg = str(e)
    msg = re.sub(r"(key=)[^&\s'\"]+", r"\1***", msg)
    return msg[:n]


_SafeBase = getattr(telebot, "ExceptionHandler", object)


class SafeExceptionHandler(_SafeBase):
    """Handler ichidagi xato butun pollingni qayta ishga tushirib yubormasligi uchun."""

    def handle(self, exception):
        print("Handler xatosi (bot davom etadi):", safe_err(repr(exception), 300))
        return True


bot = (
    telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=BOT_THREADS, exception_handler=SafeExceptionHandler())
    if BOT_TOKEN else None
)
client = (
    genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(timeout=90000))
    if GEMINI_API_KEY else None
)


import sqlite3

db_lock = threading.Lock()
_db = sqlite3.connect(DB_PATH, check_same_thread=False)
try:
    _db.execute("PRAGMA journal_mode=WAL")
    _db.execute("PRAGMA synchronous=NORMAL")
    _db.execute("PRAGMA busy_timeout=5000")
except Exception as _e:
    print("PRAGMA sozlanmadi:", _e)
_db.execute(
    "CREATE TABLE IF NOT EXISTS users ("
    "id INTEGER PRIMARY KEY, username TEXT, credits INTEGER NOT NULL DEFAULT 0, "
    "invited_by INTEGER, invited_count INTEGER NOT NULL DEFAULT 0, created_at TEXT)"
)
_db.execute(
    "CREATE TABLE IF NOT EXISTS file_quota ("
    "uid INTEGER NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (uid, day))"
)
_db.execute(
    "CREATE TABLE IF NOT EXISTS slides_log ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, topic TEXT, slides INTEGER, created_at TEXT)"
)
_db.execute(
    "CREATE TABLE IF NOT EXISTS promos ("
    "code TEXT PRIMARY KEY, credits INTEGER NOT NULL, max_uses INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0, created_at TEXT)"
)
_db.execute(
    "CREATE TABLE IF NOT EXISTS promo_redeem (code TEXT NOT NULL, uid INTEGER NOT NULL, PRIMARY KEY (code, uid))"
)
_db.execute("CREATE TABLE IF NOT EXISTS banned (uid INTEGER PRIMARY KEY)")
_db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
try:
    _db.execute("ALTER TABLE users ADD COLUMN blocked INTEGER NOT NULL DEFAULT 0")
except sqlite3.OperationalError:
    pass  # ustun allaqachon bor
_db.commit()
print(f"Ma'lumotlar bazasi: {DB_PATH}")

try:
    from telebot.apihelper import ApiTelegramException
except Exception:  # pragma: no cover
    class ApiTelegramException(Exception):
        pass


# ---------------------------------------------------------------- foydalanuvchilar va balans
def register_user(uid: int, username: str, ref: int = None):
    """Foydalanuvchini ro'yxatga oladi. Yangi bo'lsa FREE_START beradi.
    Qaytaradi: (yangi_mi, taklif_qilgan_id yoki None)."""
    with db_lock:
        row = _db.execute("SELECT id FROM users WHERE id=?", (uid,)).fetchone()
        if row:
            cur = _db.execute("UPDATE users SET blocked=0 WHERE id=? AND blocked=1", (uid,))
            if cur.rowcount:
                _db.commit()
            return False, None
        inviter = None
        if ref and ref != uid:
            if _db.execute("SELECT 1 FROM users WHERE id=?", (ref,)).fetchone():
                inviter = ref
        _db.execute(
            "INSERT INTO users (id, username, credits, invited_by, created_at) VALUES (?,?,?,?,datetime('now'))",
            (uid, username or "", FREE_START, inviter),
        )
        if inviter:
            _db.execute(
                "UPDATE users SET credits = credits + ?, invited_count = invited_count + 1 WHERE id=?",
                (REFERRAL_BONUS, inviter),
            )
        _db.commit()
        return True, inviter


def get_credits(uid: int) -> int:
    with db_lock:
        row = _db.execute("SELECT credits FROM users WHERE id=?", (uid,)).fetchone()
        return row[0] if row else 0


def get_invited_count(uid: int) -> int:
    with db_lock:
        row = _db.execute("SELECT invited_count FROM users WHERE id=?", (uid,)).fetchone()
        return row[0] if row else 0


def try_consume(uid: int) -> bool:
    if uid in ADMIN_IDS:
        return True
    with db_lock:
        cur = _db.execute("UPDATE users SET credits = credits - 1 WHERE id=? AND credits > 0", (uid,))
        _db.commit()
        return cur.rowcount == 1


def refund(uid: int):
    if uid in ADMIN_IDS:
        return
    with db_lock:
        _db.execute("UPDATE users SET credits = credits + 1 WHERE id=?", (uid,))
        _db.commit()


_bot_username = None


def invite_link(uid: int) -> str:
    global _bot_username
    if not _bot_username:
        try:
            _bot_username = bot.get_me().username or ""
        except Exception:
            _bot_username = ""   # xato bo'lsa keshlanmaydi, keyingi safar yana urinadi
    return f"https://t.me/{_bot_username}?start=ref_{uid}" if _bot_username else ""


# ---------------------------------------------------------------- admin: kredit, statistika, promokod, ban
USER_COLS = "id, username, credits, invited_count, created_at, blocked"


def add_credits(uid: int, n: int) -> int:
    with db_lock:
        _db.execute("UPDATE users SET credits = MAX(0, credits + ?) WHERE id=?", (n, uid))
        _db.commit()
    return get_credits(uid)


def find_user(arg: str):
    arg = (arg or "").strip()
    with db_lock:
        if arg.lstrip("-").isdigit():
            return _db.execute(f"SELECT {USER_COLS} FROM users WHERE id=?", (int(arg),)).fetchone()
        name = arg.lstrip("@").lower()
        if not name:
            return None
        return _db.execute(f"SELECT {USER_COLS} FROM users WHERE lower(username)=?", (name,)).fetchone()


def list_user_ids():
    with db_lock:
        return [r[0] for r in _db.execute("SELECT id FROM users WHERE blocked=0").fetchall()]


def mark_blocked(uid: int):
    with db_lock:
        _db.execute("UPDATE users SET blocked=1 WHERE id=?", (uid,))
        _db.commit()


def log_slide(uid: int, topic: str, n: int):
    with db_lock:
        _db.execute(
            "INSERT INTO slides_log (uid, topic, slides, created_at) VALUES (?,?,?,datetime('now'))",
            (uid, topic[:200], n),
        )
        _db.commit()


def stats_summary() -> dict:
    with db_lock:
        q = lambda sql, *a: _db.execute(sql, a).fetchone()[0] or 0
        return {
            "total": q("SELECT COUNT(*) FROM users"),
            "new_today": q("SELECT COUNT(*) FROM users WHERE date(created_at)=date('now')"),
            "blocked": q("SELECT SUM(blocked) FROM users"),
            "credits": q("SELECT SUM(credits) FROM users"),
            "referrals": q("SELECT SUM(invited_count) FROM users"),
            "slides_today": q("SELECT COUNT(*) FROM slides_log WHERE date(created_at)=date('now')"),
            "slides_total": q("SELECT COUNT(*) FROM slides_log"),
            "active_today": q("SELECT COUNT(DISTINCT uid) FROM slides_log WHERE date(created_at)=date('now')"),
        }


def user_slide_info(uid: int):
    with db_lock:
        cnt = _db.execute("SELECT COUNT(*) FROM slides_log WHERE uid=?", (uid,)).fetchone()[0]
        last = _db.execute(
            "SELECT topic FROM slides_log WHERE uid=? ORDER BY id DESC LIMIT 3", (uid,)
        ).fetchall()
    return cnt, [r[0] for r in last]


def create_promo(code: str, credits: int, max_uses: int) -> bool:
    code = code.strip().upper()
    with db_lock:
        if _db.execute("SELECT 1 FROM promos WHERE code=?", (code,)).fetchone():
            return False
        _db.execute(
            "INSERT INTO promos (code, credits, max_uses, used, created_at) VALUES (?,?,?,0,datetime('now'))",
            (code, credits, max_uses),
        )
        _db.commit()
        return True


def list_promos():
    with db_lock:
        return _db.execute(
            "SELECT code, credits, max_uses, used FROM promos ORDER BY created_at DESC LIMIT 20"
        ).fetchall()


def redeem_promo(uid: int, code: str):
    """Qaytaradi: (ok, xabar_yoki_kredit)."""
    code = (code or "").strip().upper()
    with db_lock:
        row = _db.execute("SELECT credits, max_uses, used FROM promos WHERE code=?", (code,)).fetchone()
        if not row:
            return False, "Bunday promokod topilmadi."
        credits, max_uses, used = row
        if used >= max_uses:
            return False, "Bu promokod tugagan."
        if _db.execute("SELECT 1 FROM promo_redeem WHERE code=? AND uid=?", (code, uid)).fetchone():
            return False, "Siz bu promokodni allaqachon ishlatgansiz."
        _db.execute("INSERT INTO promo_redeem (code, uid) VALUES (?,?)", (code, uid))
        _db.execute("UPDATE promos SET used = used + 1 WHERE code=?", (code,))
        _db.execute("UPDATE users SET credits = credits + ? WHERE id=?", (credits, uid))
        _db.commit()
        return True, credits


def get_setting(key: str, default: str = "") -> str:
    with db_lock:
        row = _db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row and row[0] is not None else default


def set_setting(key: str, value: str):
    with db_lock:
        _db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        _db.commit()


def news_block() -> str:
    news = get_setting("news").strip()
    return f"📢 Yangilik:\n{news}\n\n" if news else ""


def is_banned(uid: int) -> bool:
    if uid in ADMIN_IDS:
        return False
    with db_lock:
        return _db.execute("SELECT 1 FROM banned WHERE uid=?", (uid,)).fetchone() is not None


def set_ban(uid: int, flag: bool):
    with db_lock:
        if flag:
            _db.execute("INSERT OR IGNORE INTO banned (uid) VALUES (?)", (uid,))
        else:
            _db.execute("DELETE FROM banned WHERE uid=?", (uid,))
        _db.commit()


ADMIN_HELP = (
    "🛠 Admin buyruqlari:\n\n"
    "/stats — umumiy statistika\n"
    "/user <id yoki @nom> — foydalanuvchi haqida\n"
    "/addcredit <id yoki @nom> <son> — kredit qo'shish (manfiy son ayiradi)\n"
    "/giftall <son> [xabar] — hammaga bonus kredit\n"
    "/broadcast <matn> — hammaga xabar (rasm/video uchun: xabarga reply qilib /broadcast)\n"
    "/confirm — kutilayotgan jo'natishni tasdiqlash, /cancel — bekor qilish\n"
    "/newpromo <KOD> <kredit> <necha_kishi> — promokod yaratish\n"
    "/promos — promokodlar ro'yxati\n"
    "/ban <id>, /unban <id> — bloklash\n"
    "/setnews <matn> — yangilikni saqlash (yangi foydalanuvchilarga /start da ko'rsatiladi)\n"
    "/clearnews — yangilikni o'chirish\n"
    "/users — oxirgi 50 ta foydalanuvchi"
)

pending_actions = {}   # admin_id -> {"type", ..., "ts"}


def _send_one(uid: int, action: dict):
    if action["type"] == "broadcast_copy":
        bot.copy_message(uid, action["chat_id"], action["msg_id"])
    else:
        bot.send_message(uid, action["text"])


def run_broadcast(admin_chat: int, action: dict):
    """Fon oqimida: (kerak bo'lsa) kredit beradi va hammaga xabar yuboradi."""
    try:
        if action["type"] == "giftall":
            with db_lock:
                _db.execute("UPDATE users SET credits = credits + ?", (action["n"],))
                _db.commit()
        ids = list_user_ids()
        sent = failed = blocked = 0
        for uid in ids:
            for attempt in range(2):
                try:
                    _send_one(uid, action)
                    sent += 1
                    break
                except ApiTelegramException as e:
                    code = getattr(e, "error_code", None)
                    if code == 429 and attempt == 0:
                        retry = 5
                        try:
                            retry = int(e.result_json["parameters"]["retry_after"]) + 1
                        except Exception:
                            pass
                        time.sleep(min(retry, 60))
                        continue
                    if code in (403, 400):
                        mark_blocked(uid)
                        blocked += 1
                    else:
                        failed += 1
                    break
                except Exception:
                    failed += 1
                    break
            time.sleep(0.05)   # Telegram: soniyasiga ~30 xabar chegarasi
        extra = f"\n🎁 Har biriga +{action['n']} slayd qo'shildi." if action["type"] == "giftall" else ""
        bot.send_message(
            admin_chat,
            f"✅ Jo'natish tugadi.\nYetkazildi: {sent}\nBloklaganlar: {blocked}\nXato: {failed}{extra}",
        )
    except Exception as e:
        print("Jo'natish xatosi:", safe_err(e))
        try:
            bot.send_message(admin_chat, "❌ Jo'natishda xatolik chiqdi, loglarni tekshiring.")
        except Exception:
            pass


# ---------------------------------------------------------------- ZIP uchun fayllar (limit + 30 daqiqada o'chirish)
user_files = {}  # uid -> [{"path", "name", "size", "ts"}]
file_lock = threading.Lock()


def today_str() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def uploads_today(uid: int) -> int:
    with db_lock:
        row = _db.execute("SELECT n FROM file_quota WHERE uid=? AND day=?", (uid, today_str())).fetchone()
        return row[0] if row else 0


def add_upload_count(uid: int) -> int:
    with db_lock:
        _db.execute(
            "INSERT INTO file_quota (uid, day, n) VALUES (?,?,1) "
            "ON CONFLICT(uid, day) DO UPDATE SET n = n + 1",
            (uid, today_str()),
        )
        _db.execute("DELETE FROM file_quota WHERE day < date('now', '-7 day')")
        _db.commit()
    return uploads_today(uid)


def safe_filename(name: str) -> str:
    base = os.path.basename((name or "").replace("\\", "/"))
    base = re.sub(r"[^\w.\- ()]", "_", base).strip(" .")[:100]
    return base or "file"


def add_user_file(uid: int, path: str, name: str, size: int) -> int:
    with file_lock:
        user_files.setdefault(uid, []).append({"path": path, "name": name, "size": size, "ts": time.time()})
        return len(user_files[uid])


def get_user_files(uid: int):
    with file_lock:
        return list(user_files.get(uid, []))


def total_user_size(uid: int) -> int:
    with file_lock:
        return sum(x["size"] for x in user_files.get(uid, []))


def _remove(path: str):
    try:
        if os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def clear_user_files(uid: int):
    with file_lock:
        files = user_files.pop(uid, [])
    for item in files:
        _remove(item["path"])


def cleanup_expired():
    """FILE_TTL_MIN daqiqadan eski fayllarni xotiradan va diskdan o'chiradi."""
    limit = time.time() - FILE_TTL_MIN * 60
    expired = []
    with file_lock:
        for uid in list(user_files.keys()):
            keep = []
            for item in user_files[uid]:
                (expired if item["ts"] < limit else keep).append(item)
            if keep:
                user_files[uid] = keep
            else:
                del user_files[uid]
    for item in expired:
        _remove(item["path"])
    if expired:
        print(f"Muddati o'tgan {len(expired)} ta fayl o'chirildi")


def cleanup_loop():
    while True:
        time.sleep(60)
        try:
            cleanup_expired()
        except Exception as e:
            print("Tozalash xatosi:", repr(e))


def cleanup_leftovers():
    """Bot qayta ishga tushganda qolib ketgan vaqtinchalik fayllarni o'chiradi."""
    n = 0
    for pattern in ("tmp_*", "img_*", "slayd_*", "files_*.zip"):
        for p in glob.glob(pattern):
            _remove(p)
            n += 1
    if n:
        print(f"Eski vaqtinchalik fayllar o'chirildi: {n}")


def create_zip(file_paths: list, zip_name: str) -> str:
    """file_paths: [(path, zip_ichidagi_nom), ...] yoki oddiy path stringlari."""
    used = set()
    with zipfile.ZipFile(zip_name, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in file_paths:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                path, arcname = item
            else:
                path = item
                arcname = os.path.basename(path)
            if not os.path.isfile(path):
                continue
            base, ext = os.path.splitext(arcname)
            candidate, k = arcname, 2
            while candidate in used:        # bir xil nomli fayllar bir-birini bosib ketmasin
                candidate = f"{base} ({k}){ext}"
                k += 1
            used.add(candidate)
            zf.write(path, candidate)
    return zip_name


def split_parts(files: list, limit_bytes: int):
    """Fayllarni har biri limit_bytes dan oshmaydigan guruhlarga bo'ladi."""
    parts, cur, cur_size = [], [], 0
    for f in files:
        if cur and cur_size + f["size"] > limit_bytes:
            parts.append(cur)
            cur, cur_size = [], 0
        cur.append(f)
        cur_size += f["size"]
    if cur:
        parts.append(cur)
    return parts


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


SEARCH_OFF = False


def research_topic(topic: str) -> str:
    """Gemini internetdan (Google Search) qidirib, mavzu bo'yicha erkin, batafsil ma'lumot yozadi."""
    global SEARCH_OFF
    if not client or SEARCH_OFF or os.environ.get("RESEARCH", "1") != "1":
        return ""
    model = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
    prompt = (
        f"{topic} haqida batafsil va to'liq ma'lumot ber. Barcha muhim sanalar, ismlar, joy nomlari, "
        "voqealar, raqamlar va misollarni keltir. O'zbek tilida (lotin yozuvida) yoz."
    )
    for attempt in range(2):
        try:
            cfg = types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
                max_output_tokens=16384,
            )
            resp = client.models.generate_content(model=model, contents=prompt, config=cfg)
            text = (resp.text or "").strip()
            if len(text) > 300:
                print(f"Tadqiqot tayyor (Google Search, {len(text)} belgi)")
                return text[:14000]
        except Exception as e:
            msg = str(e)
            print(f"Tadqiqot urinish {attempt + 1} xatosi: {msg[:200]}")
            if any(k in msg for k in ("RESOURCE_EXHAUSTED", "PERMISSION_DENIED", "INVALID_ARGUMENT", "not supported")):
                SEARCH_OFF = True
                print("Google Search ishlamadi (kvota yoki ruxsat yo'q), Vikipediya zaxirasiga o'tildi")
                return ""
            time.sleep(3)
    return ""


def _topic_matches(topic: str, title: str, text: str) -> bool:
    """Vikipediya maqolasi mavzuga haqiqatan mosligini taxminiy tekshiradi (so'z boshlanishlari bo'yicha)."""
    haystack = (title + " " + text[:600]).lower()
    tokens = [w for w in re.findall(r"\w+", topic.lower()) if len(w) >= 4]
    if not tokens:
        return True
    return any(w[:5] in haystack for w in tokens)


def wiki_research(topic: str) -> str:
    """Zaxira: Vikipediyadan (uz, keyin en) mavzu bo'yicha maqola matnini olish. Kalit kerak emas."""
    if os.environ.get("USE_WIKI", "1") != "1":
        return ""
    headers = {"User-Agent": "eTaqdimotBot/1.0 (telegram slide bot)"}
    parts = []
    for lang in ("uz", "en"):
        try:
            api = f"https://{lang}.wikipedia.org/w/api.php"
            r = requests.get(api, headers=headers, timeout=15, params={
                "action": "query", "format": "json", "list": "search", "srsearch": topic, "srlimit": 1})
            r.raise_for_status()
            hits = (r.json().get("query") or {}).get("search") or []
            if not hits:
                continue
            title = hits[0]["title"]
            r2 = requests.get(api, headers=headers, timeout=20, params={
                "action": "query", "format": "json", "prop": "extracts", "explaintext": 1,
                "exsectionformat": "plain", "titles": title, "redirects": 1})
            r2.raise_for_status()
            pages = (r2.json().get("query") or {}).get("pages") or {}
            text = (next(iter(pages.values()), {}).get("extract") or "").strip()
            if len(text) > 500:
                if not _topic_matches(topic, title, text):
                    print(f"Vikipediya ({lang}): '{title}' mavzuga mos emas, o'tkazib yuborildi")
                    continue
                parts.append(f"[{lang}.wikipedia.org: {title}]\n{text[:4500]}")
                print(f"Vikipediya ({lang}): {title}, {len(text)} belgi")
        except Exception as e:
            print(f"Vikipediya ({lang}) xatosi: {str(e)[:150]}")
    return "\n\n".join(parts)


def proofread_slides(slides):
    """Ikkinchi o'tish: imlo, grammatika, sarlavha-matn mosligini tekshirish."""
    if os.environ.get("PROOFREAD", "1") != "1" or not client:
        return slides
    payload = [{"title": x["title"], "points": x["points"], "highlight": x["highlight"]} for x in slides]
    prompt = f"""
Quyida o'zbek tilidagi (lotin) taqdimot matni JSON ko'rinishida berilgan. Muharrir sifatida faqat quyidagilarni tuzat:
1. Imlo va grammatik xatolar (masalan: e'tirof, rahbarlik, loyallik, ta'minlash, asrab-avaylash).
2. Tugallanmagan yoki g'alati jumlalarni tabiiy, to'liq jumlaga aylantir.
3. Sarlavha va jumla bir-biriga mos bo'lsin.
Sanalar, ismlar, joy nomlari, raqamlar va faktlarni O'ZGARTIRMA va OLIB TASHLAMA. Mazmunni qisqartirma.
Tuzilmani o'zgartirma: massiv uzunligi, har slayddagi punktlar soni va "Sarlavha: jumla" formati bir xil qolsin.
Faqat JSON massivni qaytar.

{json.dumps(payload, ensure_ascii=False)}
"""
    for attempt in range(3):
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
            print(f"Tekshiruv urinish {attempt + 1} xatosi:", safe_err(e, 150))
            if "RESOURCE_EXHAUSTED" in str(e):
                break   # kvota tugagan: takror urinishdan foyda yo'q
            time.sleep(3 * (attempt + 1))
    print("Tekshiruv bosqichi o'tkazib yuborildi (asl matn ishlatiladi)")
    return slides


# ---------------------------------------------------------------- zaxira AI (bepul, OpenAI-mos)
def fallback_providers():
    """Kaliti kiritilgan zaxira provayderlar ro'yxati: (nom, base_url, kalit, model)."""
    spec = [
        ("groq", "https://api.groq.com/openai/v1", "GROQ_API_KEY", os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")),
        ("mistral", "https://api.mistral.ai/v1", "MISTRAL_API_KEY", os.environ.get("MISTRAL_MODEL", "mistral-small-latest")),
        ("openrouter", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", os.environ.get("OPENROUTER_MODEL", "")),
    ]
    out = []
    for name, base, env, model in spec:
        key = (os.environ.get(env) or "").strip()
        if key and model:
            out.append((name, base, key, model))
    return out


def parse_json_array(text: str):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    i, j = text.find("["), text.rfind("]")
    if i == -1 or j == -1:
        i, j = text.find("{"), text.rfind("}")
    return json.loads(text[i:j + 1])


def fallback_slides(prompt: str, count: int):
    for name, base, key, model in fallback_providers():
        try:
            r = requests.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": [{"role": "user", "content": prompt[:20000]}],
                      "temperature": 0.4, "max_tokens": 8000},
                timeout=120,
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"]["content"]
            slides = clean_slides(parse_json_array(content), count)
            print(f"Zaxira AI ishladi: {name} ({model})")
            return slides
        except Exception as e:
            print(f"Zaxira AI ({name}) xatosi: {safe_err(e)}")
    return None


def generate_slide_data(topic: str, count: int):
    if not client and not fallback_providers():
        raise RuntimeError("GEMINI_API_KEY sozlanmagan.")

    source_name = ""
    research = research_topic(topic)
    if research:
        source_name = "Google Search"
    else:
        research = wiki_research(topic)
        if research:
            source_name = "Vikipediya"
    def make_prompt(res: str) -> str:
        if res:
            source = (
                f"Quyida \"{topic}\" mavzusi bo'yicha manba matn berilgan. U FAQAT faktlar (sana, ism, joy, voqea) uchun "
                f"yordamchi material. Undan jumlalarni so'zma-so'z ko'chirma, uslubini ham olma. Manba to'liq bo'lmasligi yoki "
                f"mavzuga qisman mos kelishi mumkin: mos faktlarni ol, yetishmaganini o'z bilimingdan to'ldir:\n\n"
                f"{res}\n\n"
            )
            task = "Shu faktlar va o'z bilimingdan foydalanib, hammasini O'Z SO'ZLARING BILAN, sodda va tushunarli tilda yozib"
        else:
            source, task = "", f"\"{topic}\" mavzusida o'z bilimingdan foydalanib"
        return f"""
{source}{task} {count} ta slayddan iborat taqdimot tuz.
Manbadagi muhim sanalar, ismlar, joy nomlari va voqealarni slaydlarga kirit, lekin matnni o'zing yoz: har bir punkt tayyor, tushunarli, ravon o'zbek tilida va o'z so'zlaring bilan bo'lsin (Vikipediya jumlalarini ko'chirma).

Tuzilma: 1-slayd titul, 2-slayd kirish, keyingi slaydlar mantiqiy ketma-ketlikda, oxirgi slayd xulosa.
Slaydlar bir-biriga o'xshamasin: har birida har xil yo'nalish bo'lsin (ta'rif, voqealar xronologiyasi, bosqichlar,
shaxslar, solishtirish, misol, savol-javob, tavsiyalar va hokazo), mavzuga qaysi biri mos kelsa o'shani ishlat.

Joylashuv uchun texnik talablar:
- har slaydda 3 dan 5 gacha punkt;
- har punkt "Qisqa sarlavha: jumla" ko'rinishida, jumla 12-25 so'z;
- "highlight": slaydning asosiy fikri, bitta jumla (titul slaydda bo'sh);
- titul slaydda "points" ichida bitta qisqa kichik sarlavha;
- matn o'zbek tilida (lotin), imlo xatosiz;
- "image_query": inglizcha 2-3 ta oddiy kalit so'z, slayd mavzusiga mos fotosurat qidirish uchun.

Javobni FAQAT JSON massiv ko'rinishida qaytar:
[{{"title": "...", "points": ["...", "..."], "highlight": "...", "image_query": "..."}}]
"""

    prompt = make_prompt(research)
    has_fallback = bool(fallback_providers())
    models = [os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")]
    fallback = os.environ.get("GEMINI_FALLBACK_MODEL")
    if fallback:
        models.append(fallback)

    last = RuntimeError("Gemini ishlamadi")

    def run_gemini():
        nonlocal last
        if not client:
            return None
        max_attempts = 3 if has_fallback else 5
        for attempt in range(max_attempts):
            model = models[attempt % len(models)]
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_mime_type="application/json", max_output_tokens=16384),
                )
                result = proofread_slides(clean_slides(json.loads(resp.text), count))
                if source_name:
                    result[0]["source"] = source_name
                print("Slaydlar Gemini orqali tuzildi")
                return result
            except Exception as e:
                last = e
                print(f"Gemini urinish {attempt + 1}/{max_attempts} ({model}) xato: {safe_err(e)}")
                if has_fallback and "RESOURCE_EXHAUSTED" in str(e):
                    break   # kvota tugagan: kutib o'tirmasdan boshqa AI'ga o'tamiz
                time.sleep(3 * (attempt + 1))
        return None

    def run_fallback():
        if not has_fallback:
            return None
        # token limiti kichikroq bo'lgani uchun ma'lumot matni qisqartiriladi
        fb = fallback_slides(make_prompt(research[:6000]), count)
        if not fb:
            return None
        fb = proofread_slides(fb)   # imlo tekshiruvi (Gemini ishlasa); ishlamasa matn o'zgarmaydi
        if source_name:
            fb[0]["source"] = source_name
        return fb

    first = AI_PRIMARY
    if first == "mix":
        first = random.choice(["gemini", "groq"])
    order = [run_fallback, run_gemini] if first in ("groq", "fallback") else [run_gemini, run_fallback]
    for fn in order:
        result = fn()
        if result:
            return result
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
        for attempt in range(2):
            try:
                data = fn()
                if data and len(data) > 1000:
                    with open(filename, "wb") as f:
                        f.write(data)
                    print(f"Rasm {idx}: {name} orqali olindi ({query})")
                    return idx, filename
                break  # javob bo'sh: qayta urinishdan foyda yo'q, keyingi manbaga o'tamiz
            except Exception as e:
                print(f"Rasm {idx} ({name}) xatosi: {safe_err(e)}")
                time.sleep(2)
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
def send_wait(message, caption: str):
    """Oddiy kutish xabari (matn)."""
    return bot.reply_to(message, caption)


def is_private(message) -> bool:
    return getattr(message.chat, "type", "private") == "private"


def invite_text(uid: int) -> str:
    link = invite_link(uid)
    return (
        f"👥 Do'stingizni taklif qiling: har bir qo'shilgan do'st uchun +{REFERRAL_BONUS} bepul slayd.\n"
        f"Sizning havolangiz:\n{link}"
    )


# ---------------------------------------------------------------- slayd navbati va spamdan himoya
slide_pool = ThreadPoolExecutor(max_workers=SLIDE_WORKERS, thread_name_prefix="slide")
job_lock = threading.Lock()
jobs_waiting = 0
jobs_running = 0
active_users = set()

_flood = {}
flood_lock = threading.Lock()


def flood_ok(uid: int) -> bool:
    """10 soniyada FLOOD_MAX tadan ko'p xabar yuborgan oddiy foydalanuvchini jim o'tkazib yuboradi."""
    if uid in ADMIN_IDS:
        return True
    now = time.time()
    with flood_lock:
        dq = _flood.setdefault(uid, deque())
        while dq and now - dq[0] > 10:
            dq.popleft()
        if len(dq) >= FLOOD_MAX:
            return False
        dq.append(now)
        if len(_flood) > 5000:   # xotira to'lib ketmasligi uchun eskilarini tozalash
            for k in [k for k, v in _flood.items() if not v or now - v[-1] > 60]:
                _flood.pop(k, None)
        return True


def process_slide_job(message, uid: int, topic: str, count: int, wait_msg, queued: bool):
    """Fon oqimida slayd yasaydi (navbatdan chiqqanda ishga tushadi)."""
    global jobs_waiting, jobs_running
    with job_lock:
        jobs_waiting -= 1
        jobs_running += 1
    out_file = f"slayd_{message.chat.id}_{int(time.time() * 1000)}.pptx"
    try:
        if queued:
            try:
                bot.edit_message_text("⚙️ Tayyorlanmoqda...", message.chat.id, wait_msg.message_id)
            except Exception:
                pass
        data = generate_slide_data(topic, count)
        build_pptx(data, out_file)
        left = "cheksiz" if uid in ADMIN_IDS else f"{get_credits(uid)} ta"
        caption = f"✅ Tayyor!\n📌 Mavzu: {topic}\n📄 Slaydlar: {len(data)} bet"
        if data[0].get("source") == "Vikipediya":
            caption += "\n📚 Ma'lumot manbasi: Vikipediya"
        caption += f"\n💳 Qolgan balans: {left}"
        log_slide(uid, topic, len(data))
        with open(out_file, "rb") as f:
            bot.send_document(message.chat.id, f, caption=caption)
        try:
            bot.delete_message(message.chat.id, wait_msg.message_id)
        except Exception:
            pass
    except Exception as e:
        print("Xato:", safe_err(e, 300))
        refund(uid)  # xato bo'lsa balans qaytariladi
        try:
            bot.delete_message(message.chat.id, wait_msg.message_id)
        except Exception:
            pass
        try:
            bot.reply_to(
                message,
                "❌ Slayd tayyorlab bo'lmadi. Balansingiz qaytarildi, birozdan keyin qayta urinib ko'ring.",
            )
        except Exception:
            pass
    finally:
        _remove(out_file)
        with job_lock:
            jobs_running -= 1
            active_users.discard(uid)


# ---------------------------------------------------------------- fayl yuklash: bir nechta fayl uchun bitta umumiy xabar
upload_batches = {}   # uid -> {"added": n, "rej": {sabab: n}, "msg": birinchi xabar, "timer": Timer}
batch_lock = threading.Lock()
BATCH_DELAY = 2.0     # oxirgi fayldan keyin shuncha soniya kutib, bitta xabar yuboramiz

REJECT_TEXT = {
    "big": "❌ {n} ta fayl juda katta (bitta fayl {mb} MB dan oshmasligi kerak)",
    "limit": "😔 {n} ta fayl qabul qilinmadi: bugungi limit ({lim} ta) tugadi. Ertaga qayta urinib ko'ring.",
    "total": "📦 {n} ta fayl qabul qilinmadi: yig'ilgan hajm katta bo'ldi. Avval /zip yozib oling yoki /clear qiling.",
    "fail": "❌ {n} ta faylni yuklab bo'lmadi",
}


def note_upload(uid: int, message, kind: str):
    """kind: 'added' yoki rad etish sababi. Ketma-ket kelgan fayllar uchun bitta xabar yuboriladi."""
    with batch_lock:
        b = upload_batches.get(uid)
        if b is None:
            b = {"added": 0, "rej": {}, "msg": message, "timer": None}
            upload_batches[uid] = b
        if kind == "added":
            b["added"] += 1
        else:
            b["rej"][kind] = b["rej"].get(kind, 0) + 1
        if b["timer"]:
            b["timer"].cancel()
        timer = threading.Timer(BATCH_DELAY, flush_upload_batch, args=(uid,))
        timer.daemon = True
        b["timer"] = timer
        timer.start()


def flush_upload_batch(uid: int):
    with batch_lock:
        b = upload_batches.pop(uid, None)
    if not b:
        return
    lines = []
    if b["added"]:
        lines.append(f"✅ {b['added']} ta fayl qo'shildi. Jami: {len(get_user_files(uid))} ta.")
        lines.append(f"📊 Limit: {file_limit_text(uid)}")
    for kind, n in b["rej"].items():
        lines.append(REJECT_TEXT[kind].format(n=n, mb=FILE_MAX_MB, lim=FILE_DAILY_LIMIT))
    if b["added"]:
        lines.append("")
        lines.append("Yana fayl yuboring yoki /zip yozib oling.")
        lines.append(f"⏱ Fayllar {FILE_TTL_MIN} daqiqadan keyin o'chiriladi. /clear — tozalash")
    try:
        bot.reply_to(b["msg"], "\n".join(lines))
    except Exception as e:
        print("Fayl xabarini yuborib bo'lmadi:", safe_err(e))


def try_reserve_upload(uid: int) -> bool:
    """Kunlik limitdan bitta joyni atomik band qiladi (parallel yuborilgan fayllarda limit buzilmasligi uchun)."""
    today = today_str()
    with db_lock:
        row = _db.execute("SELECT n FROM file_quota WHERE uid=? AND day=?", (uid, today)).fetchone()
        if (row[0] if row else 0) >= FILE_DAILY_LIMIT:
            return False
        _db.execute(
            "INSERT INTO file_quota (uid, day, n) VALUES (?,?,1) ON CONFLICT(uid, day) DO UPDATE SET n = n + 1",
            (uid, today),
        )
        _db.commit()
        return True


def release_upload(uid: int):
    with db_lock:
        _db.execute("UPDATE file_quota SET n = MAX(0, n - 1) WHERE uid=? AND day=?", (uid, today_str()))
        _db.commit()


def file_limit_text(uid: int) -> str:
    if uid in ADMIN_IDS:
        return "cheksiz"
    return f"bugun {uploads_today(uid)}/{FILE_DAILY_LIMIT}"


if bot:
    @bot.message_handler(commands=["start"])
    def cmd_start(message):
        uid = message.from_user.id
        ref = None
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) > 1 and parts[1].startswith("ref_") and parts[1][4:].isdigit():
            ref = int(parts[1][4:])
        is_new, inviter = register_user(uid, message.from_user.username, ref)
        if inviter:
            try:
                bot.send_message(
                    inviter,
                    f"🎉 Do'stingiz botga qo'shildi! Sizga +{REFERRAL_BONUS} bepul slayd berildi.\n"
                    f"Hozir balansingiz: {get_credits(inviter)} ta.",
                )
            except Exception as e:
                print("Taklif qilganga xabar yuborilmadi:", str(e)[:100])

        greet = "Salom! 👋" if is_new else "Qaytganingiz bilan! 👋"
        bonus = f"\n🎁 Sizga {FREE_START} ta bepul slayd berildi." if is_new else ""
        bot.reply_to(
            message,
            f"{greet} Men mavzu bo'yicha tayyor taqdimot (slayd) yasab beraman.{bonus}\n\n"
            + news_block() +
            "📌 Taqdimot uchun: mavzu yozing\n"
            "Masalan: Menejment asoslari 12 ta slayd\n\n"
            "📦 Fayllarni ZIP qilish uchun:\n"
            f"Fayllarni yuboring (kuniga {FILE_DAILY_LIMIT} tagacha, {FILE_TTL_MIN} daqiqa saqlanadi), "
            "keyin /zip yozing\n\n"
            f"🎟 Promokodingiz bormi? /promo KOD\n"
            f"💳 Balans: {get_credits(uid)} ta slayd\n\n" + invite_text(uid),
        )

    @bot.message_handler(commands=["balans", "balance", "hisob"])
    def cmd_balance(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        bot.reply_to(
            message,
            f"💳 Balans: {get_credits(uid)} ta slayd\n"
            f"👥 Taklif qilgan do'stlaringiz: {get_invited_count(uid)} ta\n"
            f"📦 Fayl yuklash: {file_limit_text(uid)}\n\n" + invite_text(uid),
        )

    @bot.message_handler(commands=["taklif", "invite", "help"])
    def cmd_invite(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        bot.reply_to(message, invite_text(uid))

    @bot.message_handler(commands=["zip"])
    def cmd_zip(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        if is_banned(uid):
            return
        files = get_user_files(uid)
        if not files:
            bot.reply_to(message, "Hali hech qanday fayl yuborilmadi.\n\nFayllarni yuboring, keyin /zip yozing.")
            return
        if len(files) == 1:
            # bitta fayl bo'lsa ZIP qilmasdan yuboramiz
            item = files[0]
            try:
                with open(item["path"], "rb") as f:
                    bot.send_document(message.chat.id, f, caption=f"📄 {item['name']}", visible_file_name=item["name"])
            except Exception as e:
                print("Faylni yuborishda xato:", safe_err(e))
                bot.reply_to(message, "❌ Faylni yuborib bo'lmadi, qayta urinib ko'ring.")
                return
            clear_user_files(uid)
            return

        parts = split_parts(files, ZIP_PART_MB * 1024 * 1024)
        wait = bot.reply_to(message, f"📦 {len(files)} ta fayl ZIP qilinmoqda...")
        stamp = int(time.time())
        created = []
        try:
            for i, part in enumerate(parts, 1):
                zip_name = f"files_{uid}_{stamp}_{i}.zip"
                created.append(zip_name)
                create_zip([(x["path"], x["name"]) for x in part], zip_name)
                if len(parts) == 1:
                    caption = f"✅ {len(part)} ta fayl ZIP qilindi"
                else:
                    caption = f"✅ ZIP {i}/{len(parts)}: {len(part)} ta fayl (hajm katta bo'lgani uchun qismlarga bo'lindi)"
                with open(zip_name, "rb") as f:
                    bot.send_document(message.chat.id, f, caption=caption)
                _remove(zip_name)
            try:
                bot.delete_message(message.chat.id, wait.message_id)
            except Exception:
                pass
            clear_user_files(uid)
        except Exception as e:
            print("ZIP xato:", safe_err(e))
            bot.reply_to(message, "❌ ZIP qilib bo'lmadi, qayta urinib ko'ring.")
        finally:
            for z in created:
                _remove(z)

    @bot.message_handler(commands=["clear", "tozala"])
    def cmd_clear(message):
        uid = message.from_user.id
        clear_user_files(uid)
        bot.reply_to(message, "🗑 Yig'ilgan fayllar tozalandi.")

    @bot.message_handler(commands=["users", "foydalanuvchilar", "userlar"])
    def cmd_users(message):
        uid = message.from_user.id
        if uid not in ADMIN_IDS:
            return  # oddiy foydalanuvchiga javob bermaydi
        with db_lock:
            rows = _db.execute(
                "SELECT id, username, credits, invited_count, created_at FROM users ORDER BY created_at DESC"
            ).fetchall()
        if not rows:
            bot.reply_to(message, "Hali foydalanuvchi yo'q.")
            return
        total = len(rows)
        lines = [f"👥 Jami foydalanuvchilar: {total}\n"]
        for i, (uid_, uname, credits, invited, created) in enumerate(rows[:50], 1):
            name = f"@{uname}" if uname else "—"
            created_str = created or "—"
            lines.append(f"{i}. {name} | id: {uid_} | 💳 {credits} | 👥 {invited} | {created_str}")
        if total > 50:
            lines.append(f"\n... va yana {total - 50} ta")
        text_out = "\n".join(lines)
        if len(text_out) > 4000:
            text_out = text_out[:4000] + "\n..."
        bot.reply_to(message, text_out)

    # ------------------------------------------------ promokod (hamma uchun)
    @bot.message_handler(commands=["promo", "kod"])
    def cmd_promo(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        if is_banned(uid):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(message, "Promokodni shunday yuboring: /promo KOD")
            return
        ok, res = redeem_promo(uid, parts[1])
        if ok:
            bot.reply_to(message, f"🎉 Promokod qabul qilindi! Sizga +{res} bepul slayd berildi.\n💳 Balans: {get_credits(uid)} ta")
        else:
            bot.reply_to(message, f"❌ {res}")

    @bot.message_handler(commands=["yangilik", "news"])
    def cmd_news(message):
        register_user(message.from_user.id, message.from_user.username)
        block = news_block()
        bot.reply_to(message, block.strip() if block else "Hozircha yangilik yo'q.")

    # ------------------------------------------------ admin buyruqlari
    def is_admin_msg(message) -> bool:
        return message.from_user.id in ADMIN_IDS

    @bot.message_handler(commands=["admin"])
    def cmd_admin(message):
        if is_admin_msg(message):
            bot.reply_to(message, ADMIN_HELP)

    @bot.message_handler(commands=["stats", "statistika"])
    def cmd_stats(message):
        if not is_admin_msg(message):
            return
        s = stats_summary()
        bot.reply_to(
            message,
            "📊 Statistika\n\n"
            f"👥 Foydalanuvchilar: {s['total']} (bugun yangi: {s['new_today']})\n"
            f"🚫 Botni bloklaganlar: {s['blocked']}\n"
            f"📄 Slaydlar: bugun {s['slides_today']}, jami {s['slides_total']}\n"
            f"🔥 Bugun faol: {s['active_today']} kishi\n"
            f"🤝 Takliflar: {s['referrals']} ta\n"
            f"💳 Foydalanuvchilardagi jami kredit: {s['credits']}",
        )

    @bot.message_handler(commands=["user", "info"])
    def cmd_user(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            bot.reply_to(message, "Foydalanish: /user <id yoki @nom>")
            return
        row = find_user(parts[1])
        if not row:
            bot.reply_to(message, "Foydalanuvchi topilmadi.")
            return
        uid_, uname, credits, invited, created, blocked = row
        cnt, last = user_slide_info(uid_)
        bot.reply_to(
            message,
            f"👤 {('@' + uname) if uname else '—'} | id: {uid_}\n"
            f"💳 Kredit: {credits}\n👥 Taklif qilgan: {invited}\n📄 Yasagan slaydlari: {cnt}\n"
            f"📅 Qo'shilgan: {created}\n"
            f"🚫 Bot'ni bloklagan: {'ha' if blocked else 'yoq'} | Ban: {'ha' if is_banned(uid_) else 'yoq'}\n"
            + ("\nSo'nggi mavzular:\n" + "\n".join(f"• {t}" for t in last) if last else ""),
        )

    @bot.message_handler(commands=["addcredit", "kredit"])
    def cmd_addcredit(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split()
        if len(parts) < 3 or not parts[2].lstrip("-").isdigit():
            bot.reply_to(message, "Foydalanish: /addcredit <id yoki @nom> <son>\nMasalan: /addcredit @ali 5")
            return
        row = find_user(parts[1])
        if not row:
            bot.reply_to(message, "Foydalanuvchi topilmadi (u botga kamida bir marta /start yozgan bo'lishi kerak).")
            return
        n = int(parts[2])
        if abs(n) > 1000:
            bot.reply_to(message, "Bir martada 1000 tadan ko'p bo'lmasin.")
            return
        new_balance = add_credits(row[0], n)
        notified = ""
        if n > 0:
            try:
                bot.send_message(row[0], f"🎁 Sizga +{n} bepul slayd berildi!\n💳 Balans: {new_balance} ta")
            except Exception:
                notified = "\n(foydalanuvchiga xabar yetmadi)"
        bot.reply_to(message, f"✅ {row[1] and '@' + row[1] or row[0]}: {n:+d}. Yangi balans: {new_balance}{notified}")

    @bot.message_handler(commands=["giftall"])
    def cmd_giftall(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split(maxsplit=2)
        if len(parts) < 2 or not parts[1].isdigit() or not (1 <= int(parts[1]) <= 100):
            bot.reply_to(message, "Foydalanish: /giftall <son 1-100> [xabar matni]")
            return
        n = int(parts[1])
        text = parts[2].strip() if len(parts) > 2 else f"🎁 Sizga +{n} bepul slayd sovg'a qilindi! Balans: /balans"
        pending_actions[message.from_user.id] = {"type": "giftall", "n": n, "text": text, "ts": time.time()}
        bot.reply_to(
            message,
            f"⚠️ Barcha {len(list_user_ids())} ta foydalanuvchiga +{n} slayd beriladi va quyidagi xabar yuboriladi:\n\n{text}\n\n"
            "Tasdiqlash: /confirm   Bekor qilish: /cancel",
        )

    @bot.message_handler(commands=["broadcast", "xabar"])
    def cmd_broadcast(message):
        if not is_admin_msg(message):
            return
        count = len(list_user_ids())
        if message.reply_to_message:
            src = message.reply_to_message
            pending_actions[message.from_user.id] = {
                "type": "broadcast_copy", "chat_id": src.chat.id, "msg_id": src.message_id, "ts": time.time()}
            bot.reply_to(message, f"⚠️ Shu xabar {count} ta foydalanuvchiga yuboriladi.\nTasdiqlash: /confirm   Bekor: /cancel")
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, "Foydalanish: /broadcast <matn>\nYoki rasm/video xabarga reply qilib /broadcast yozing.")
            return
        text = parts[1].strip()[:4000]
        pending_actions[message.from_user.id] = {"type": "broadcast", "text": text, "ts": time.time()}
        bot.reply_to(
            message,
            f"⚠️ Quyidagi xabar {count} ta foydalanuvchiga yuboriladi:\n\n{text}\n\nTasdiqlash: /confirm   Bekor: /cancel",
        )

    @bot.message_handler(commands=["setnews"])
    def cmd_setnews(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, "Foydalanish: /setnews <yangilik matni>\nMatn yangi foydalanuvchilarga /start da va /yangilik da ko'rsatiladi.")
            return
        set_setting("news", parts[1].strip()[:3000])
        bot.reply_to(message, "✅ Yangilik saqlandi. Endi /start bosgan har bir kishi buni ko'radi.\n\n" + news_block())

    @bot.message_handler(commands=["clearnews"])
    def cmd_clearnews(message):
        if not is_admin_msg(message):
            return
        set_setting("news", "")
        bot.reply_to(message, "🗑 Yangilik o'chirildi.")

    @bot.message_handler(commands=["confirm"])
    def cmd_confirm(message):
        if not is_admin_msg(message):
            return
        action = pending_actions.pop(message.from_user.id, None)
        if not action or time.time() - action["ts"] > 600:
            bot.reply_to(message, "Kutilayotgan amal yo'q (yoki 10 daqiqadan oshib ketdi).")
            return
        bot.reply_to(message, "🚀 Jo'natish boshlandi. Tugagach hisobot yuboraman.")
        threading.Thread(target=run_broadcast, args=(message.chat.id, action), daemon=True).start()

    @bot.message_handler(commands=["cancel"])
    def cmd_cancel(message):
        if not is_admin_msg(message):
            return
        pending_actions.pop(message.from_user.id, None)
        bot.reply_to(message, "Bekor qilindi.")

    @bot.message_handler(commands=["newpromo"])
    def cmd_newpromo(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split()
        if len(parts) < 4 or not parts[2].isdigit() or not parts[3].isdigit():
            bot.reply_to(message, "Foydalanish: /newpromo <KOD> <kredit> <necha_kishi ishlata oladi>\nMasalan: /newpromo BAHOR 3 100")
            return
        code = re.sub(r"[^A-Za-z0-9_-]", "", parts[1]).upper()[:30]
        if not code:
            bot.reply_to(message, "Kod faqat harf, raqam, _ va - dan iborat bo'lsin.")
            return
        if create_promo(code, int(parts[2]), int(parts[3])):
            bot.reply_to(message, f"✅ Promokod yaratildi: {code}\n+{parts[2]} slayd, {parts[3]} kishi ishlata oladi.\nFoydalanuvchilar: /promo {code}")
        else:
            bot.reply_to(message, "Bunday kod allaqachon bor.")

    @bot.message_handler(commands=["promos"])
    def cmd_promos(message):
        if not is_admin_msg(message):
            return
        rows = list_promos()
        if not rows:
            bot.reply_to(message, "Promokodlar yo'q.")
            return
        bot.reply_to(message, "🎟 Promokodlar:\n" + "\n".join(f"{c}: +{cr} slayd, {u}/{m} ishlatilgan" for c, cr, m, u in rows))

    @bot.message_handler(commands=["ban", "unban"])
    def cmd_ban(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split()
        if len(parts) < 2 or not parts[1].lstrip("-").isdigit():
            bot.reply_to(message, "Foydalanish: /ban <id>  yoki  /unban <id>")
            return
        flag = parts[0].lstrip("/").split("@")[0].lower() == "ban"
        if int(parts[1]) in ADMIN_IDS:
            bot.reply_to(message, "Adminni bloklab bo'lmaydi.")
            return
        set_ban(int(parts[1]), flag)
        bot.reply_to(message, f"{'🚫 Bloklandi' if flag else '✅ Blokdan chiqarildi'}: {parts[1]}")

    @bot.message_handler(content_types=["document", "photo", "video", "audio", "voice"])
    def handle_files(message):
        if not is_private(message):
            return
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        is_admin = uid in ADMIN_IDS
        if is_banned(uid) or not flood_ok(uid):
            return

        file_id, file_name, size = None, "file", 0
        if message.document:
            d = message.document
            file_id, size = d.file_id, d.file_size or 0
            file_name = d.file_name or f"document_{d.file_unique_id}"
        elif message.photo:
            p = message.photo[-1]
            file_id, size = p.file_id, p.file_size or 0
            file_name = f"photo_{p.file_unique_id}.jpg"
        elif message.video:
            v = message.video
            file_id, size = v.file_id, v.file_size or 0
            file_name = v.file_name or f"video_{v.file_unique_id}.mp4"
        elif message.audio:
            a = message.audio
            file_id, size = a.file_id, a.file_size or 0
            file_name = a.file_name or f"audio_{a.file_unique_id}.mp3"
        elif message.voice:
            v = message.voice
            file_id, size = v.file_id, v.file_size or 0
            file_name = f"voice_{v.file_unique_id}.ogg"
        if not file_id:
            return

        if size > FILE_MAX_MB * 1024 * 1024:
            note_upload(uid, message, "big")
            return
        reserved = False
        if not is_admin:
            if total_user_size(uid) + size > FILE_TOTAL_MB * 1024 * 1024:
                note_upload(uid, message, "total")
                return
            if not try_reserve_upload(uid):
                note_upload(uid, message, "limit")
                return
            reserved = True

        try:
            file_info = bot.get_file(file_id)
            downloaded = bot.download_file(file_info.file_path)
            clean_name = safe_filename(file_name)
            save_path = f"tmp_{uid}_{int(time.time() * 1000)}_{clean_name}"
            with open(save_path, "wb") as f:
                f.write(downloaded)
            add_user_file(uid, save_path, clean_name, len(downloaded))
            note_upload(uid, message, "added")
        except Exception as e:
            print("Fayl yuklash xatosi:", safe_err(e))
            if reserved:
                release_upload(uid)   # yuklanmagan fayl limitdan hisoblanmasin
            note_upload(uid, message, "fail")

    @bot.message_handler(content_types=["text"])
    def handle_text(message):
        if not is_private(message):
            return
        uid = message.from_user.id
        register_user(uid, message.from_user.username)

        if is_banned(uid):
            return
        text = (message.text or "").strip()
        if text.startswith("/"):
            bot.reply_to(message, "Noma'lum buyruq. Mavjud buyruqlar: /start, /balans, /taklif, /promo, /zip, /clear")
            return
        if len(text) < 3:
            bot.reply_to(message, "Mavzuni yozing, masalan: Menejment asoslari 10 ta slayd")
            return
        if not flood_ok(uid):
            return
        topic, count = parse_request(text)
        global jobs_waiting
        reason = None
        with job_lock:
            if uid not in ADMIN_IDS and uid in active_users:
                reason = "busy_user"
            elif jobs_waiting >= SLIDE_QUEUE_MAX:
                reason = "queue_full"
            else:
                jobs_waiting += 1          # joyni band qilamiz
                active_users.add(uid)
                position = jobs_waiting + jobs_running
        if reason == "busy_user":
            bot.reply_to(message, "⏳ Oldingi so'rovingiz hali tayyorlanmoqda. Tayyor bo'lgach yangisini yuboring.")
            return
        if reason == "queue_full":
            bot.reply_to(message, "😔 Hozir so'rovlar juda ko'p. Bir necha daqiqadan keyin qayta urinib ko'ring. (Balansingizdan yechilmadi.)")
            return
        if not try_consume(uid):
            with job_lock:                 # band qilingan joyni qaytaramiz
                jobs_waiting -= 1
                active_users.discard(uid)
            bot.reply_to(message, "😔 Bepul slaydlaringiz tugadi.\n\n" + invite_text(uid))
            return

        queued = position > SLIDE_WORKERS
        if queued:
            eta = max(1, math.ceil((position - SLIDE_WORKERS) / SLIDE_WORKERS) * 2)
            wait_text = f"⏳ Navbatdasiz: {position}-o'rin. Taxminan {eta}-{eta + 2} daqiqa kuting, o'zim yuboraman."
        else:
            wait_text = "⏳ Tayyorlanmoqda..."
        try:
            wait_msg = send_wait(message, wait_text)
            slide_pool.submit(process_slide_job, message, uid, topic, count, wait_msg, queued)
        except Exception as e:
            print("Navbatga qo'yib bo'lmadi:", safe_err(e))
            refund(uid)
            with job_lock:
                jobs_waiting -= 1
                active_users.discard(uid)
            bot.reply_to(message, "❌ Xatolik chiqdi, qayta urinib ko'ring. Balansingiz qaytarildi.")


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
    cleanup_leftovers()
    threading.Thread(target=cleanup_loop, daemon=True).start()
    print(f"AI tartibi: AI_PRIMARY={AI_PRIMARY} (gemini | groq | mix)")
    print("Zaxira AI:", [f"{n} ({m})" for n, _b, _k, m in fallback_providers()] or "yo'q (GROQ_API_KEY kiritilmagan)")
    print(f"Yuklama: {BOT_THREADS} ta qabul oqimi, {SLIDE_WORKERS} ta slayd ishchisi, navbat {SLIDE_QUEUE_MAX} gacha")
    print(f"Fayl limitlari: kuniga {FILE_DAILY_LIMIT} ta, {FILE_TTL_MIN} daqiqa saqlanadi, ZIP qismi {ZIP_PART_MB} MB")
    print("Telegram bot polling boshlandi...")
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=20, long_polling_timeout=20)
        except Exception as e:
            print("Polling xatosi:", e)
            time.sleep(5)


if __name__ == "__main__":
    run_bot()
