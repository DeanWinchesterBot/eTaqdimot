import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor

import telebot
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

# ---------------------------------------------------------------- SOZLAMALAR
BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "").strip()
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "").strip()
DB_PATH = os.environ.get("DB_PATH", "bot.db").strip() or "bot.db"

ADMIN_IDS = {
    int(x)
    for x in os.environ.get("ADMIN_IDS", "").replace(",", " ").split()
    if x.strip().lstrip("-").isdigit()
}
FREE_START = int(os.environ.get("FREE_START", "3"))
REFERRAL_BONUS = int(os.environ.get("REFERRAL_BONUS", "2"))

FILE_DAILY_LIMIT = int(os.environ.get("FILE_DAILY_LIMIT", "15"))
FILE_MAX_MB = int(os.environ.get("FILE_MAX_MB", "15"))
FILE_TOTAL_MB = int(os.environ.get("FILE_TOTAL_MB", "40"))
FILE_TTL_MIN = int(os.environ.get("FILE_TTL_MIN", "30"))
ZIP_PART_MB = int(os.environ.get("ZIP_PART_MB", "45"))
CLEANUP_SEC = 300

BOT_THREADS = int(os.environ.get("BOT_THREADS", "16"))
SLIDE_WORKERS = int(os.environ.get("SLIDE_WORKERS", "6"))
SLIDE_QUEUE_MAX = int(os.environ.get("SLIDE_QUEUE_MAX", "200"))

START_MODE = os.environ.get("START_MODE", "live").strip().lower()
if START_MODE not in ("test", "live"):
    START_MODE = "live"

AI_PRIMARY = os.environ.get("AI_PRIMARY", "gemini").strip().lower()
if AI_PRIMARY not in ("gemini", "groq", "mix"):
    AI_PRIMARY = "gemini"

W, H = 13.333, 7.5
MIN_SLIDES, MAX_SLIDES, DEFAULT_SLIDES = 5, 25, 10
MAX_WORDS = 80
MIN_WORDS = 25

CLOSED_TEXT = "Bot hozir yangilanmoqda, keyinroq urinib ko'ring."

ADMIN_HELP = (
    "🛠 Admin buyruqlari:\n"
    "/stats — statistika\n"
    "/users — foydalanuvchilar\n"
    "/user <id yoki @nom> — batafsil\n"
    "/addcredit <id yoki @nom> <son> — kredit berish/olish\n"
    "/giftall <son> [matn] — hammaga kredit\n"
    "/broadcast <matn> — hammaga xabar (yoki rasm/videoga reply)\n"
    "/setnews <matn> — e'lon qo'yish\n"
    "/clearnews — e'lonni o'chirish\n"
    "/newpromo <KOD> <kredit> <limit> — promokod\n"
    "/promos — promokodlar\n"
    "/ban <id> va /unban <id> — bloklash\n"
    "/close va /open — botni yopish / ochish\n"
    "/mode test yoki /mode live — rejim"
)


def safe_err(e, limit=160) -> str:
    s = re.sub(r"(key|api_key|token|secret)=[^&\s]+", r"\1=***", str(e), flags=re.I)
    s = re.sub(r"AIza[A-Za-z0-9_-]{10,}", "AIza***", s)
    s = re.sub(r"gsk_[A-Za-z0-9_-]{10,}", "gsk_***", s)
    return s[:limit]


# ---------------------------------------------------------------- BAZA (SQLite)
db_lock = threading.Lock()


def _connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


_db = _connect()
with db_lock:
    _db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT,
            credits INTEGER DEFAULT 3,
            invited_by INTEGER,
            invited_count INTEGER DEFAULT 0,
            blocked INTEGER DEFAULT 0,
            banned INTEGER DEFAULT 0,
            template INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS slide_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            topic TEXT,
            slides_count INTEGER,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS promos (
            code TEXT PRIMARY KEY,
            credits INTEGER,
            max_uses INTEGER,
            uses INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS promo_uses (
            code TEXT,
            user_id INTEGER,
            PRIMARY KEY (code, user_id)
        );
        CREATE TABLE IF NOT EXISTS user_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            path TEXT,
            name TEXT,
            size INTEGER,
            created_at INTEGER
        );
        CREATE TABLE IF NOT EXISTS file_quota (
            user_id INTEGER,
            day TEXT,
            count INTEGER DEFAULT 0,
            PRIMARY KEY (user_id, day)
        );
        CREATE INDEX IF NOT EXISTS idx_slide_logs_created ON slide_logs(created_at);
        CREATE INDEX IF NOT EXISTS idx_user_files_user ON user_files(user_id);
        CREATE INDEX IF NOT EXISTS idx_user_files_created ON user_files(created_at);
        """
    )
    cols = {r[1] for r in _db.execute("PRAGMA table_info(users)").fetchall()}
    if "blocked" not in cols:
        _db.execute("ALTER TABLE users ADD COLUMN blocked INTEGER DEFAULT 0")
    if "banned" not in cols:
        _db.execute("ALTER TABLE users ADD COLUMN banned INTEGER DEFAULT 0")
    if "template" not in cols:
        _db.execute("ALTER TABLE users ADD COLUMN template INTEGER DEFAULT 0")
    _db.commit()


def get_setting(key: str, default: str = "") -> str:
    with db_lock:
        row = _db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row[0] if row else default


def set_setting(key: str, value: str):
    with db_lock:
        _db.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )
        _db.commit()


def is_closed() -> bool:
    return get_setting("closed") == "1"


def get_mode() -> str:
    m = get_setting("mode")
    return m if m in ("test", "live") else START_MODE


def set_mode(m: str):
    if m in ("test", "live"):
        set_setting("mode", m)


def apply_start_closed():
    if not get_setting("mode"):
        set_mode(START_MODE)


def register_user(uid: int, username: str, invited_by: int = None):
    uname = (username or "").lstrip("@") or None
    if invited_by == uid:
        invited_by = None
    with db_lock:
        row = _db.execute("SELECT id, invited_by FROM users WHERE id=?", (uid,)).fetchone()
        if not row:
            inv = None
            if invited_by and _db.execute("SELECT 1 FROM users WHERE id=?", (invited_by,)).fetchone():
                inv = invited_by
            _db.execute(
                "INSERT INTO users(id, username, credits, invited_by) VALUES(?, ?, ?, ?)",
                (uid, uname, FREE_START, inv),
            )
            if inv:
                _db.execute(
                    "UPDATE users SET credits = credits + ?, invited_count = invited_count + 1 WHERE id=?",
                    (REFERRAL_BONUS, inv),
                )
            _db.commit()
            return True, inv
        _db.execute(
            "UPDATE users SET username = COALESCE(?, username), blocked = 0 WHERE id=?",
            (uname, uid),
        )
        _db.commit()
        return False, None


def get_credits(uid: int) -> int:
    with db_lock:
        row = _db.execute("SELECT credits FROM users WHERE id=?", (uid,)).fetchone()
        return int(row[0]) if row else 0


def set_template(uid: int, tpl: int):
    with db_lock:
        _db.execute("UPDATE users SET template=? WHERE id=?", (tpl, uid))
        _db.commit()


def get_template(uid: int) -> int:
    with db_lock:
        row = _db.execute("SELECT template FROM users WHERE id=?", (uid,)).fetchone()
        return int(row[0]) if row and row[0] is not None else 0


def is_banned(uid: int) -> bool:
    if uid in ADMIN_IDS:
        return False
    with db_lock:
        row = _db.execute("SELECT banned FROM users WHERE id=?", (uid,)).fetchone()
        return bool(row and row[0])


def set_ban(uid: int, banned: bool):
    with db_lock:
        _db.execute("UPDATE users SET banned=? WHERE id=?", (1 if banned else 0, uid))
        _db.commit()


def set_blocked(uid: int, blocked: bool):
    with db_lock:
        _db.execute("UPDATE users SET blocked=? WHERE id=?", (1 if blocked else 0, uid))
        _db.commit()


def try_consume(uid: int) -> bool:
    if uid in ADMIN_IDS:
        return True
    with db_lock:
        cur = _db.execute(
            "UPDATE users SET credits = credits - 1 WHERE id=? AND credits > 0",
            (uid,),
        )
        _db.commit()
        return cur.rowcount > 0


def refund(uid: int):
    if uid in ADMIN_IDS:
        return
    with db_lock:
        _db.execute("UPDATE users SET credits = credits + 1 WHERE id=?", (uid,))
        _db.commit()


def add_credits(uid: int, delta: int) -> int:
    with db_lock:
        _db.execute(
            "UPDATE users SET credits = MAX(0, credits + ?) WHERE id=?",
            (delta, uid),
        )
        _db.commit()
        row = _db.execute("SELECT credits FROM users WHERE id=?", (uid,)).fetchone()
        return int(row[0]) if row else 0


def gift_all_users(delta: int) -> list:
    with db_lock:
        _db.execute("UPDATE users SET credits = credits + ?", (delta,))
        rows = _db.execute("SELECT id FROM users WHERE blocked=0 AND banned=0").fetchall()
        _db.commit()
        return [r[0] for r in rows]


def get_invited_count(uid: int) -> int:
    with db_lock:
        row = _db.execute("SELECT invited_count FROM users WHERE id=?", (uid,)).fetchone()
        return int(row[0]) if row else 0


def log_slide(uid: int, topic: str, count: int):
    with db_lock:
        _db.execute(
            "INSERT INTO slide_logs(user_id, topic, slides_count) VALUES(?, ?, ?)",
            (uid, topic[:200], count),
        )
        _db.commit()


def list_user_ids() -> list:
    with db_lock:
        return [r[0] for r in _db.execute("SELECT id FROM users WHERE blocked=0 AND banned=0").fetchall()]


def find_user(query: str):
    q = query.strip().lstrip("@")
    with db_lock:
        if q.lstrip("-").isdigit():
            return _db.execute(
                "SELECT id, username, credits, invited_count, created_at, blocked FROM users WHERE id=?",
                (int(q),),
            ).fetchone()
        return _db.execute(
            "SELECT id, username, credits, invited_count, created_at, blocked FROM users WHERE lower(username)=lower(?)",
            (q,),
        ).fetchone()


def user_slide_info(uid: int):
    with db_lock:
        cnt = _db.execute("SELECT COUNT(*) FROM slide_logs WHERE user_id=?", (uid,)).fetchone()[0]
        rows = _db.execute(
            "SELECT topic FROM slide_logs WHERE user_id=? ORDER BY id DESC LIMIT 5",
            (uid,),
        ).fetchall()
        return cnt, [r[0] for r in rows]


def create_promo(code: str, credits: int, max_uses: int) -> bool:
    with db_lock:
        try:
            _db.execute(
                "INSERT INTO promos(code, credits, max_uses) VALUES(?, ?, ?)",
                (code.upper(), credits, max_uses),
            )
            _db.commit()
            return True
        except sqlite3.IntegrityError:
            return False


def list_promos():
    with db_lock:
        return _db.execute("SELECT code, credits, max_uses, uses FROM promos ORDER BY code").fetchall()


def redeem_promo(uid: int, code: str):
    c = code.strip().upper()
    with db_lock:
        p = _db.execute("SELECT credits, max_uses, uses FROM promos WHERE code=?", (c,)).fetchone()
        if not p:
            return False, "Bunday promokod topilmadi."
        credits, max_uses, uses = p
        if uses >= max_uses:
            return False, "Bu promokod ishlatib bo'lingan."
        if _db.execute("SELECT 1 FROM promo_uses WHERE code=? AND user_id=?", (c, uid)).fetchone():
            return False, "Siz bu promokodni allaqachon ishlatgansiz."
        _db.execute("INSERT INTO promo_uses(code, user_id) VALUES(?, ?)", (c, uid))
        _db.execute("UPDATE promos SET uses = uses + 1 WHERE code=?", (c,))
        _db.execute("UPDATE users SET credits = credits + ? WHERE id=?", (credits, uid))
        _db.commit()
        return True, credits


def stats_text() -> str:
    with db_lock:
        users_cnt = _db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        blocked_cnt = _db.execute("SELECT COUNT(*) FROM users WHERE blocked=1").fetchone()[0]
        banned_cnt = _db.execute("SELECT COUNT(*) FROM users WHERE banned=1").fetchone()[0]
        today_users = _db.execute(
            "SELECT COUNT(*) FROM users WHERE date(created_at)=date('now')"
        ).fetchone()[0]
        slides_all = _db.execute("SELECT COUNT(*) FROM slide_logs").fetchone()[0]
        slides_today = _db.execute(
            "SELECT COUNT(*) FROM slide_logs WHERE date(created_at)=date('now')"
        ).fetchone()[0]
        top = _db.execute(
            "SELECT topic, COUNT(*) c FROM slide_logs GROUP BY topic ORDER BY c DESC LIMIT 5"
        ).fetchall()
    with job_lock:
        q_wait, q_run = jobs_waiting, jobs_running
    top_str = "\n".join(f"  {i}. {t} ({c})" for i, (t, c) in enumerate(top, 1)) or "  —"
    return (
        f"📊 Statistika ({get_mode().upper()}):\n"
        f"• Foydalanuvchilar: {users_cnt} (bugun +{today_users}, bloklagan {blocked_cnt}, ban {banned_cnt})\n"
        f"• Yasalgan taqdimotlar: {slides_all} (bugun {slides_today})\n"
        f"• Navbat: {q_run} ishlamoqda, {q_wait} kutmoqda\n"
        f"• Ommabop mavzular:\n{top_str}"
    )


# ---------------------------------------------------------------- FAYLLAR VA ZIP
def _day_str() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def _remove(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def get_user_files(uid: int) -> list:
    cutoff = int(time.time()) - FILE_TTL_MIN * 60
    with db_lock:
        _db.execute("DELETE FROM user_files WHERE created_at < ?", (cutoff,))
        _db.commit()
        rows = _db.execute(
            "SELECT id, path, name, size FROM user_files WHERE user_id=? ORDER BY id",
            (uid,),
        ).fetchall()
    return [{"id": r[0], "path": r[1], "name": r[2], "size": r[3]} for r in rows]


def total_user_size(uid: int) -> int:
    return sum(f["size"] for f in get_user_files(uid))


def try_reserve_upload(uid: int) -> bool:
    day = _day_str()
    with db_lock:
        row = _db.execute(
            "SELECT count FROM file_quota WHERE user_id=? AND day=?", (uid, day)
        ).fetchone()
        cnt = int(row[0]) if row else 0
        if cnt >= FILE_DAILY_LIMIT:
            return False
        _db.execute(
            "INSERT INTO file_quota(user_id, day, count) VALUES(?, ?, 1) "
            "ON CONFLICT(user_id, day) DO UPDATE SET count = count + 1",
            (uid, day),
        )
        _db.commit()
        return True


def release_upload(uid: int):
    day = _day_str()
    with db_lock:
        _db.execute(
            "UPDATE file_quota SET count = MAX(0, count - 1) WHERE user_id=? AND day=?",
            (uid, day),
        )
        _db.commit()


def add_user_file(uid: int, path: str, name: str, size: int):
    with db_lock:
        _db.execute(
            "INSERT INTO user_files(user_id, path, name, size, created_at) VALUES(?, ?, ?, ?, ?)",
            (uid, path, name, size, int(time.time())),
        )
        _db.commit()


def clear_user_files(uid: int):
    with db_lock:
        rows = _db.execute("SELECT path FROM user_files WHERE user_id=?", (uid,)).fetchall()
        _db.execute("DELETE FROM user_files WHERE user_id=?", (uid,))
        _db.commit()
    for (p,) in rows:
        _remove(p)


def cleanup_expired_files():
    cutoff = int(time.time()) - FILE_TTL_MIN * 60
    with db_lock:
        rows = _db.execute("SELECT path FROM user_files WHERE created_at < ?", (cutoff,)).fetchall()
        _db.execute("DELETE FROM user_files WHERE created_at < ?", (cutoff,))
        _db.execute("DELETE FROM file_quota WHERE day < ?", (_day_str(),))
        _db.commit()
    for (p,) in rows:
        _remove(p)


def cleanup_leftovers():
    now = time.time()
    try:
        for fname in os.listdir("."):
            if fname.startswith("tmp_") or fname.startswith("files_"):
                try:
                    if now - os.path.getmtime(fname) > FILE_TTL_MIN * 60:
                        _remove(fname)
                except Exception:
                    pass
    except Exception:
        pass


def cleanup_loop():
    while True:
        time.sleep(CLEANUP_SEC)
        try:
            cleanup_expired_files()
            cleanup_leftovers()
        except Exception as e:
            print("Tozalashda xato:", safe_err(e))


def safe_filename(name: str) -> str:
    name = os.path.basename(name or "file")
    name = re.sub(r'[\\/:*?"<>|\r\n]+', "_", name).strip(" .")
    return (name or "file")[:100]


def split_parts(files: list, max_bytes: int) -> list:
    parts, cur, cur_sz = [], [], 0
    for f in files:
        sz = f["size"] + 1024
        if cur and cur_sz + sz > max_bytes:
            parts.append(cur)
            cur, cur_sz = [], 0
        cur.append(f)
        cur_sz += sz
    if cur:
        parts.append(cur)
    return parts


def create_zip(items: list, zip_path: str):
    used = {}
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for src_path, arc_name in items:
            if not os.path.exists(src_path):
                continue
            base = safe_filename(arc_name)
            n = used.get(base, 0) + 1
            used[base] = n
            if n > 1:
                stem, ext = os.path.splitext(base)
                base = f"{stem}_{n}{ext}"
            zf.write(src_path, arcname=base)


def file_limit_text(uid: int) -> str:
    if uid in ADMIN_IDS:
        return f"cheksiz (har fayl {FILE_MAX_MB} MB gacha)"
    return f"kuniga {FILE_DAILY_LIMIT} ta, har biri {FILE_MAX_MB} MB, jami {FILE_TOTAL_MB} MB ({FILE_TTL_MIN} daq)"


# ---------------------------------------------------------------- AI (GEMINI + GROQ)
def _http_post_json(url: str, payload: dict, headers: dict, timeout: int = 90) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_gemini(prompt: str, model: str = "gemini-2.5-flash") -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
    data = _http_post_json(
        url,
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.4},
        },
        {},
    )
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _call_groq(prompt: str, model: str = "llama-3.3-70b-versatile") -> str:
    data = _http_post_json(
        "https://api.groq.com/openai/v1/chat/completions",
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
        },
        {"Authorization": f"Bearer {GROQ_API_KEY}"},
    )
    return data["choices"][0]["message"]["content"]


def fallback_providers():
    out = []
    if GROQ_API_KEY:
        out.append(("Groq", _call_groq, GROQ_API_KEY, "llama-3.3-70b-versatile"))
    return out


def _provider_chain():
    g = ("Gemini", _call_gemini, GEMINI_API_KEY, "gemini-2.5-flash")
    q = ("Groq", _call_groq, GROQ_API_KEY, "llama-3.3-70b-versatile")
    if AI_PRIMARY == "groq":
        order = [q, g]
    elif AI_PRIMARY == "mix":
        order = [g, q] if int(time.time()) % 2 == 0 else [q, g]
    else:
        order = [g, q]
    return [(name, fn, m) for name, fn, key, m in order if key]


def ask_ai(prompt: str) -> str:
    chain = _provider_chain()
    if not chain:
        raise RuntimeError("AI kaliti topilmadi")
    errors = []
    for name, fn, model in chain:
        try:
            text = (fn(prompt, model) or "").strip()
            if text:
                return text
        except Exception as e:
            errors.append(f"{name}: {safe_err(e, 110)}")
    raise RuntimeError("; ".join(errors))


# ---------------------------------------------------------------- VIKIPEDIYA
def _wiki_api(lang: str, params: dict) -> dict:
    params = {**params, "format": "json"}
    url = f"https://{lang}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "SlideBot/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_wikipedia(topic: str):
    for lang in ("uz", "ru", "en"):
        try:
            search = _wiki_api(lang, {"action": "query", "list": "search", "srsearch": topic, "srlimit": 1})
            hits = search.get("query", {}).get("search", [])
            if not hits:
                continue
            title = hits[0]["title"]
            page = _wiki_api(
                lang,
                {
                    "action": "query",
                    "prop": "extracts|pageimages",
                    "titles": title,
                    "explaintext": 1,
                    "exsectionformat": "plain",
                    "pithumbsize": 1000,
                },
            )
            pages = page.get("query", {}).get("pages", {})
            p = next(iter(pages.values()), {})
            text = (p.get("extract") or "").strip()
            if len(text) < 200:
                continue
            thumb = (p.get("thumbnail") or {}).get("source")
            return title, text[:12000], thumb
        except Exception as e:
            print(f"Vikipediya ({lang}) xatosi:", safe_err(e))
    return None


# ---------------------------------------------------------------- RASMLAR (PEXELS / PIXABAY)
_img_cache = {}
_img_lock = threading.Lock()


def _http_get_json(url: str, headers: dict = None):
    req = urllib.request.Request(url, headers={"User-Agent": "SlideBot/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _download_image(url: str):
    if not url:
        return None
    with _img_lock:
        if url in _img_cache:
            return _img_cache[url]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "SlideBot/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = resp.read()
        if len(data) < 2000:
            return None
        with _img_lock:
            _img_cache[url] = data
        return data
    except Exception:
        return None


def search_image(query: str, used_urls: set = None):
    q = re.sub(r"[^\w\s-]", "", query or "").strip()
    if not q:
        return None
    used = used_urls if used_urls is not None else set()
    urls = []
    if PEXELS_API_KEY:
        try:
            api = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(
                {"query": q, "per_page": 6, "orientation": "landscape"}
            )
            data = _http_get_json(api, {"Authorization": PEXELS_API_KEY})
            for ph in data.get("photos", []):
                src = ph.get("src", {})
                u = src.get("large2x") or src.get("large") or src.get("original")
                if u:
                    urls.append(u)
        except Exception as e:
            print("Pexels xatosi:", safe_err(e))
    if PIXABAY_API_KEY:
        try:
            api = "https://pixabay.com/api/?" + urllib.parse.urlencode(
                {"key": PIXABAY_API_KEY, "q": q, "per_page": 6, "image_type": "photo", "safesearch": "true"}
            )
            data = _http_get_json(api)
            for hit in data.get("hits", []):
                u = hit.get("largeImageURL") or hit.get("webformatURL")
                if u:
                    urls.append(u)
        except Exception as e:
            print("Pixabay xatosi:", safe_err(e))

    for u in urls:
        if u not in used:
            img = _download_image(u)
            if img:
                used.add(u)
                return img
    for u in urls:
        img = _download_image(u)
        if img:
            return img
    return None


# ---------------------------------------------------------------- MAVZU VA SLAYD SONI
def parse_request(text: str):
    s = re.sub(r"\s+", " ", (text or "").strip())
    count = DEFAULT_SLIDES
    m = re.search(
        r"(?:^|[\s,;:-])(\d{1,2})\s*(?:ta\s*)?(?:slayd(?:li|lik)?|slide|bet(?:li|lik)?|varaq(?:li|lik)?)\b",
        s,
        re.I,
    )
    if m:
        count = max(MIN_SLIDES, min(MAX_SLIDES, int(m.group(1))))
        s = (s[: m.start()] + " " + s[m.end() :]).strip(" ,;:-")
    s = re.sub(r"^(?:mavzu(?:\s*[:\-–—])?\s*|taqdimot\s*[:\-–—]?\s*)", "", s, flags=re.I).strip()
    return (s or "Taqdimot"), count


def _count_words(slide: dict) -> int:
    parts = [slide.get("title", ""), slide.get("subtitle", "")]
    for b in slide.get("bullets") or []:
        parts.append(str(b))
    for r in slide.get("table") or []:
        parts.extend(str(c) for c in r)
    return sum(len(p.split()) for p in parts)


def _trim_slide(slide: dict) -> dict:
    bullets = [re.sub(r"\s+", " ", str(b)).strip(" -•·\t") for b in (slide.get("bullets") or []) if str(b).strip()]
    while len(bullets) > 4 and _count_words({**slide, "bullets": bullets}) > MAX_WORDS:
        bullets.pop()
    for i in range(len(bullets) - 1, -1, -1):
        if _count_words({**slide, "bullets": bullets}) <= MAX_WORDS:
            break
        words = bullets[i].split()
        if len(words) > 6:
            bullets[i] = " ".join(words[: max(6, len(words) // 2)])
    slide["bullets"] = bullets[:5]
    return slide


def _build_prompt(topic: str, count: int, wiki_text: str = None, extra_info: str = "") -> str:
    extra_block = (
        f"\nFoydalanuvchi kiritgan qo'shimcha ma'lumotlar va talablar:\n{extra_info}\n"
        if extra_info
        else ""
    )
    if wiki_text:
        source, task = (
            f"Quyidagi Vikipediya matni asosida:\n\"\"\"\n{wiki_text}\n\"\"\"\n\n",
            f'"{topic}" mavzusida faqat shu matndagi faktlarga tayanib',
        )
    else:
        source, task = "", f'"{topic}" mavzusida o\'z bilimingdan foydalanib'
    return f"""
{source}{task} {count} ta slayddan iborat taqdimot tuz.{extra_block}
Til: foydalanuvchi yozgan tilda (o'zbekcha bo'lsa — lotin o'zbek tilida, kirill bo'lsa — kirillda).

MUHIM QOIDALAR:
1. Faqat sof JSON massiv qaytargin (```json ham, boshqa matn ham yozma).
2. Massivda aniq {count} ta obyekt bo'lsin:
   - 1-obyekt: titul slayd -> {{"type": "title", "title": "...", "subtitle": "...", "image_query": "2-4 English words"}}
   - Oxirgi obyekt: xulosa slayd -> {{"type": "end", "title": "...", "subtitle": "...", "bullets": ["..."]}}
   - Qolganlari: mazmunli slaydlar. Har birida 3-5 ta qisqa tezis (har biri 6-12 so'z, bo'sh yoki "1-tezis" kabi soxta matn bo'lmasin).
   - 1-2 ta slaydda jadval bo'lishi mumkin: {{"type": "table", "title": "...", "table": [["Ustun1", "Ustun2"], ["...", "..."]], "bullets": ["..."]}} (maksimum 5 qator, 4 ustun).
3. Har bir oddiy slaydda "image_query" bo'lsin — mavzuga mos 2-4 inglizcha so'z (masalan: "modern office team", "renewable wind turbines").
4. Har bir slayd matni 45-70 so'z atrofida bo'lsin (80 so'zdan oshmasin). Raqamlar va aniq ma'lumotlar ber.
"""


def _extract_json_array(raw: str):
    s = raw.strip()
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s, flags=re.I | re.M).strip()
    start, end = s.find("["), s.rfind("]")
    if start == -1 or end <= start:
        raise ValueError("JSON massiv topilmadi")
    data = json.loads(s[start : end + 1])
    if not isinstance(data, list) or not data:
        raise ValueError("Bo'sh JSON")
    return data


def _normalize_slides(raw_slides: list, topic: str, count: int, source_label: str) -> list:
    slides = [x for x in raw_slides if isinstance(x, dict)]
    if not slides:
        raise ValueError("Yaroqli slayd yo'q")

    first = slides[0]
    if first.get("type") != "title":
        first = {"type": "title", "title": first.get("title") or topic, "subtitle": first.get("subtitle") or "", "image_query": first.get("image_query") or ""}
    first["type"] = "title"
    first["title"] = (first.get("title") or topic)[:90]
    first["subtitle"] = (first.get("subtitle") or "")[:140]
    first["source"] = source_label

    middle = [s for s in slides[1:] if s.get("type") != "end"]
    end_list = [s for s in slides[1:] if s.get("type") == "end"]
    last = end_list[-1] if end_list else {"type": "end", "title": "Xulosa", "bullets": []}
    if not end_list and middle:
        last = middle.pop()
    last["type"] = "end"
    last["title"] = (last.get("title") or "Xulosa")[:90]

    need_mid = max(1, count - 2)
    while len(middle) < need_mid:
        donor = max(middle, key=lambda x: len(x.get("bullets") or []), default={"title": topic, "bullets": []})
        b = list(donor.get("bullets") or [])
        half = b[len(b) // 2 :] if len(b) >= 4 else b
        middle.append({
            "type": "content",
            "title": f"{donor.get('title', topic)} (davomi)",
            "bullets": half or [f"{topic} bo'yicha qo'shimcha ma'lumot"],
            "image_query": donor.get("image_query") or "",
        })
    if len(middle) > need_mid:
        extra_bullets = []
        for drop in middle[need_mid:]:
            extra_bullets.extend(drop.get("bullets") or [])
        middle = middle[:need_mid]
        if extra_bullets:
            last_bullets = list(last.get("bullets") or [])
            last_bullets.extend(extra_bullets[:2])
            last["bullets"] = last_bullets

    result = [first] + middle + [last]
    for s in result[:count]:
        if s.get("type") == "table" and isinstance(s.get("table"), list) and len(s["table"]) >= 2:
            s["type"] = "table"
            s["table"] = [[str(c)[:60] for c in r[:4]] for r in s["table"][:5] if isinstance(r, list)]
        elif s.get("type") != "title":
            s["type"] = "end" if s is result[-1] else "content"
        _trim_slide(s)
        if _count_words(s) < MIN_WORDS and s.get("type") != "title":
            s.setdefault("bullets", [])
            while _count_words(s) < MIN_WORDS and len(s["bullets"]) < 5:
                s["bullets"].append(f"{s.get('title', topic)} — asosiy jihat va amaliy ahamiyati")
    return result[:count]


def generate_slide_data(topic: str, count: int, extra_info: str = ""):
    wiki = fetch_wikipedia(topic)
    if wiki:
        w_title, w_text, w_thumb = wiki
        try:
            raw = ask_ai(_build_prompt(topic, count, wiki_text=w_text, extra_info=extra_info))
            slides = _normalize_slides(_extract_json_array(raw), topic, count, "Vikipediya")
            if w_thumb and len(slides) > 1 and not slides[1].get("image_query"):
                slides[1]["_wiki_thumb"] = w_thumb
            return slides
        except Exception as e:
            print("Vikipediya + AI xatosi, mavzuning o'zidan tuziladi:", safe_err(e))

    raw = ask_ai(_build_prompt(topic, count, extra_info=extra_info))
    return _normalize_slides(_extract_json_array(raw), topic, count, "AI")


# ---------------------------------------------------------------- DIZAYN SHABLONLARI
def c(hex_str: str) -> RGBColor:
    h = hex_str.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


TEMPLATES = [
    {"id": 1, "name": "Zamonaviy ko'k", "emoji": "💎", "font": "Calibri",
     "bg": "F4F7FB", "hero": "0F2942", "accent": "2563EB", "text": "1E293B", "muted": "64748B", "card": "FFFFFF", "line": "E2E8F0"},
    {"id": 2, "name": "Zumrad yashil", "emoji": "🌿", "font": "Calibri",
     "bg": "F2FBF7", "hero": "064E3B", "accent": "059669", "text": "1E293B", "muted": "475569", "card": "FFFFFF", "line": "D1FAE5"},
    {"id": 3, "name": "Quyosh botishi", "emoji": "🌅", "font": "Calibri",
     "bg": "FFF8F5", "hero": "431407", "accent": "EA580C", "text": "292524", "muted": "78716C", "card": "FFFFFF", "line": "FFEDD5"},
    {"id": 4, "name": "Qirollik binafsha", "emoji": "👑", "font": "Calibri",
     "bg": "F8F6FF", "hero": "2E1065", "accent": "7C3AED", "text": "1E1B4B", "muted": "64748B", "card": "FFFFFF", "line": "EDE9FE"},
    {"id": 5, "name": "Qora oltin", "emoji": "✨", "font": "Georgia",
     "bg": "121318", "hero": "0B0C0F", "accent": "D4AF37", "text": "F8FAFC", "muted": "94A3B8", "card": "1C1E26", "line": "2E3240"},
    {"id": 6, "name": "Tungi neon", "emoji": "🚀", "font": "Calibri",
     "bg": "0B1021", "hero": "070A14", "accent": "06B6D4", "text": "F1F5F9", "muted": "94A3B8", "card": "131B33", "line": "1E293B"},
    {"id": 7, "name": "Klassik bordo", "emoji": "🍷", "font": "Georgia",
     "bg": "FDF8F8", "hero": "4C0519", "accent": "BE123C", "text": "1F2937", "muted": "6B7280", "card": "FFFFFF", "line": "FFE4E6"},
    {"id": 8, "name": "Dengiz to'lqini", "emoji": "🌊", "font": "Calibri",
     "bg": "F0FDFA", "hero": "083344", "accent": "0D9488", "text": "0F172A", "muted": "475569", "card": "FFFFFF", "line": "CCFBF1"},
    {"id": 9, "name": "Issiq qum", "emoji": "🏜️", "font": "Georgia",
     "bg": "FAF6F0", "hero": "451A03", "accent": "B45309", "text": "292524", "muted": "78716C", "card": "FFFFFF", "line": "FDE68A"},
    {"id": 10, "name": "Minimal kulrang", "emoji": "⚪", "font": "Arial",
     "bg": "F8FAFC", "hero": "1E293B", "accent": "475569", "text": "0F172A", "muted": "64748B", "card": "FFFFFF", "line": "E2E8F0"},
    {"id": 11, "name": "Lavanda bahori", "emoji": "🌸", "font": "Calibri",
     "bg": "FDF4FF", "hero": "4A044E", "accent": "C026D3", "text": "1E1B4B", "muted": "6B7280", "card": "FFFFFF", "line": "FAE8FF"},
    {"id": 12, "name": "O'rmon zaytun", "emoji": "🫒", "font": "Georgia",
     "bg": "F6F7F2", "hero": "1A2E05", "accent": "65A30D", "text": "1F2937", "muted": "4B5563", "card": "FFFFFF", "line": "ECFCCB"},
    {"id": 13, "name": "Olcha qizil", "emoji": "🍒", "font": "Calibri",
     "bg": "FFF5F5", "hero": "450A0A", "accent": "DC2626", "text": "1F2937", "muted": "6B7280", "card": "FFFFFF", "line": "FEE2E2"},
    {"id": 14, "name": "Osmon moviy", "emoji": "☁️", "font": "Calibri",
     "bg": "F0F9FF", "hero": "0C4A6E", "accent": "0284C7", "text": "0F172A", "muted": "475569", "card": "FFFFFF", "line": "E0F2FE"},
    {"id": 15, "name": "Grafit sariq", "emoji": "⚡", "font": "Arial",
     "bg": "18181B", "hero": "09090B", "accent": "FACC15", "text": "FAFAFA", "muted": "A1A1AA", "card": "27272A", "line": "3F3F46"},
]
TEMPLATE_BY_ID = {t["id"]: t for t in TEMPLATES}


def pick_template(choice: int, seed_key: str) -> dict:
    if choice in TEMPLATE_BY_ID:
        return TEMPLATE_BY_ID[choice]
    idx = sum(ord(ch) for ch in seed_key) % len(TEMPLATES)
    return TEMPLATES[idx]


# ---------------------------------------------------------------- PPTX YASASH
def set_bg(slide, color: RGBColor):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, x, y, w, h, fill_color: RGBColor, line_color: RGBColor = None):
    shp = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill_color
    if line_color:
        shp.line.color.rgb = line_color
        shp.line.width = Pt(1)
    else:
        shp.line.fill.background()
    return shp


def add_text(slide, x, y, w, h, runs, font_name="Calibri", align=1, valign=1):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = valign
    p = tf.paragraphs[0]
    p.alignment = align
    for text, size, bold, color, space_before in runs:
        if space_before:
            p = tf.add_paragraph()
            p.alignment = align
            p.space_before = Pt(space_before)
        r = p.add_run()
        r.text = str(text)
        r.font.name = font_name
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
    return tb


def add_picture_fit(slide, img_bytes: bytes, x: float, y: float, w: float, h: float):
    import io
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            iw, ih = im.size
        if not iw or not ih:
            return False
        box_ratio = w / h
        img_ratio = iw / ih
        if img_ratio > box_ratio:
            pw, ph = w, w / img_ratio
        else:
            ph, pw = h, h * img_ratio
        px = x + (w - pw) / 2
        py = y + (h - ph) / 2
        slide.shapes.add_picture(io.BytesIO(img_bytes), Inches(px), Inches(py), width=Inches(pw), height=Inches(ph))
        return True
    except Exception:
        return False


def _slide_image(item: dict, used_urls: set):
    if item.get("_wiki_thumb"):
        b = _download_image(item["_wiki_thumb"])
        if b:
            return b
    q = item.get("image_query") or ""
    if q:
        return search_image(q, used_urls)
    return None


def build_title_slide(prs, t, item, author: str = ""):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    hero, accent, light = c(t["hero"]), c(t["accent"]), c(t["card"])
    set_bg(slide, hero)
    add_rect(slide, 0, 0, 0.28, H, accent)
    add_rect(slide, 0.28, H - 0.12, W - 0.28, 0.12, accent)

    title = item.get("title") or "Taqdimot"
    subtitle = item.get("subtitle") or ""
    t_size = 42 if len(title) < 45 else 34
    runs = [(title, t_size, True, RGBColor(255, 255, 255), 0)]
    if subtitle:
        runs.append((subtitle, 19, False, c("CBD5E1"), 16))
    footer_label = f"Tayyorladi: {author}" if author else "eTaqdimot"
    add_text(slide, 0.9, 1.5, 11.4, 3.8, runs, font_name=t["font"], align=1, valign=2)
    add_text(slide, 0.9, H - 0.7, 11.4, 0.45, [(footer_label, 15 if author else 13, bool(author), light, 0)], font_name=t["font"], align=1, valign=2)


def build_content_slide(prs, t, item, num: int, total: int, used_urls: set):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg, hero, accent, text_c, muted, card, line = (
        c(t["bg"]), c(t["hero"]), c(t["accent"]), c(t["text"]), c(t["muted"]), c(t["card"]), c(t["line"])
    )
    set_bg(slide, bg)
    add_rect(slide, 0, 0, W, 1.05, hero)
    add_rect(slide, 0, 1.05, W, 0.06, accent)
    add_text(slide, 0.6, 0.15, 10.8, 0.75, [(item.get("title") or "", 24, True, RGBColor(255, 255, 255), 0)], font_name=t["font"], align=1, valign=2)
    add_text(slide, W - 1.5, 0.2, 1.0, 0.65, [(f"{num}/{total}", 15, True, accent, 0)], font_name=t["font"], align=3, valign=2)

    img_bytes = _slide_image(item, used_urls)
    bullets = item.get("bullets") or []
    b_runs = []
    for i, b in enumerate(bullets):
        b_runs.append((f"•  {b}", 17, False, text_c, 12 if i else 0))

    if img_bytes:
        add_rect(slide, 0.6, 1.35, 6.8, 5.5, card, line)
        add_text(slide, 0.85, 1.5, 6.3, 5.2, b_runs, font_name=t["font"], align=1, valign=1)
        add_rect(slide, 7.65, 1.35, 5.08, 5.5, card, line)
        add_picture_fit(slide, img_bytes, 7.8, 1.5, 4.78, 5.2)
    else:
        add_rect(slide, 0.6, 1.35, W - 1.2, 5.5, card, line)
        add_text(slide, 0.9, 1.55, W - 1.8, 5.1, b_runs, font_name=t["font"], align=1, valign=1)

    add_text(slide, 0.6, H - 0.45, W - 1.2, 0.35, [(f"{t['name']}  •  eTaqdimot", 11, False, muted, 0)], font_name=t["font"], align=1, valign=2)


def build_table_slide(prs, t, item, num: int, total: int):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg, hero, accent, text_c, muted, card = (
        c(t["bg"]), c(t["hero"]), c(t["accent"]), c(t["text"]), c(t["muted"]), c(t["card"])
    )
    set_bg(slide, bg)
    add_rect(slide, 0, 0, W, 1.05, hero)
    add_rect(slide, 0, 1.05, W, 0.06, accent)
    add_text(slide, 0.6, 0.15, 10.8, 0.75, [(item.get("title") or "", 24, True, RGBColor(255, 255, 255), 0)], font_name=t["font"], align=1, valign=2)
    add_text(slide, W - 1.5, 0.2, 1.0, 0.65, [(f"{num}/{total}", 15, True, accent, 0)], font_name=t["font"], align=3, valign=2)

    rows_data = item.get("table") or []
    rows_cnt = len(rows_data)
    cols_cnt = max((len(r) for r in rows_data), default=2)
    tbl_h = min(4.3, 0.65 * rows_cnt)
    shape = slide.shapes.add_table(rows_cnt, cols_cnt, Inches(0.6), Inches(1.35), Inches(W - 1.2), Inches(tbl_h))
    tbl = shape.table
    for r_idx, row in enumerate(rows_data):
        for c_idx in range(cols_cnt):
            cell = tbl.cell(r_idx, c_idx)
            cell.fill.solid()
            if r_idx == 0:
                cell.fill.fore_color.rgb = hero
                txt_col = RGBColor(255, 255, 255)
                is_b = True
            else:
                cell.fill.fore_color.rgb = card if r_idx % 2 == 1 else bg
                txt_col = text_c
                is_b = False
            val = row[c_idx] if c_idx < len(row) else ""
            p = cell.text_frame.paragraphs[0]
            p.alignment = 1
            run = p.add_run()
            run.text = str(val)
            run.font.name = t["font"]
            run.font.size = Pt(15 if r_idx == 0 else 14)
            run.font.bold = is_b
            run.font.color.rgb = txt_col

    bullets = item.get("bullets") or []
    if bullets:
        b_runs = [(f"•  {b}", 15, False, text_c, 6 if i else 0) for i, b in enumerate(bullets[:3])]
        add_text(slide, 0.6, 1.45 + tbl_h, W - 1.2, 1.35, b_runs, font_name=t["font"], align=1, valign=1)

    add_text(slide, 0.6, H - 0.45, W - 1.2, 0.35, [(f"{t['name']}  •  eTaqdimot", 11, False, muted, 0)], font_name=t["font"], align=1, valign=2)


def build_end_slide(prs, t, item, num: int, total: int):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    hero, accent, card = c(t["hero"]), c(t["accent"]), c(t["card"])
    set_bg(slide, hero)
    add_rect(slide, 0, 0, W, 0.12, accent)
    add_text(slide, 0.9, 0.9, W - 1.8, 0.9, [(item.get("title") or "Xulosa", 34, True, RGBColor(255, 255, 255), 0)], font_name=t["font"], align=2, valign=2)
    bullets = item.get("bullets") or []
    if bullets:
        runs = [(f"✓  {b}", 18, False, RGBColor(241, 245, 249), 14 if i else 0) for i, b in enumerate(bullets[:4])]
        add_text(slide, 1.2, 2.0, W - 2.4, 3.8, runs, font_name=t["font"], align=1, valign=1)
    add_text(slide, 0.9, H - 0.75, W - 1.8, 0.45, [(f"{num}/{total}  •  E'tiboringiz uchun rahmat!", 15, True, accent, 0)], font_name=t["font"], align=2, valign=2)


def build_pptx(slides_data: list, output_file: str, template: int = 0, author: str = "") -> str:
    prs = Presentation()
    prs.slide_width = Inches(W)
    prs.slide_height = Inches(H)
    t = pick_template(template, output_file)
    total = len(slides_data)
    used_urls = set()
    for idx, item in enumerate(slides_data, 1):
        st = item.get("type")
        if idx == 1 or st == "title":
            build_title_slide(prs, t, item, author=author)
        elif idx == total or st == "end":
            build_end_slide(prs, t, item, idx, total)
        elif st == "table":
            build_table_slide(prs, t, item, idx, total)
        else:
            build_content_slide(prs, t, item, idx, total, used_urls)
    prs.save(output_file)
    return f"{t['emoji']} {t['name']}"


# ---------------------------------------------------------------- SHABLON KO'RINISHI (ALOHIDA RASM)
def _font_for_preview(size):
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "arial.ttf",
    ):
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _thumb(t: dict, kind: str, cw: int) -> Image.Image:
    ch = int(cw * 7.5 / 13.333)
    img = Image.new("RGB", (cw, ch), t["bg"])
    d = ImageDraw.Draw(img)
    f_title = _font_for_preview(max(14, cw // 24))
    f_body = _font_for_preview(max(11, cw // 34))
    if kind == "title":
        d.rectangle([0, 0, cw, ch], fill=t["hero"])
        d.rectangle([0, 0, max(6, cw // 45), ch], fill=t["accent"])
        d.text((cw // 8, ch // 3), t["name"], fill="#FFFFFF", font=f_title)
        d.text((cw // 8, ch // 2), "Titul slayd • eTaqdimot", fill=t["accent"], font=f_body)
    else:
        hh = max(24, ch // 6)
        d.rectangle([0, 0, cw, hh], fill=t["hero"])
        d.rectangle([0, hh, cw, hh + 3], fill=t["accent"])
        d.text((14, 6), t["name"], fill="#FFFFFF", font=f_body)
        pad = 14
        d.rounded_rectangle([pad, hh + 12, cw - pad, ch - 12], radius=8, fill=t["card"], outline=t["line"], width=2)
        for i in range(3):
            y = hh + 24 + i * max(20, (ch - hh - 40) // 3)
            d.ellipse([pad + 12, y + 4, pad + 20, y + 12], fill=t["accent"])
            d.text((pad + 28, y), f"Asosiy tezis #{i + 1}", fill=t["text"], font=f_body)
    return img


_single_tpl_cache = {}
_single_tpl_lock = threading.Lock()


def build_single_template_preview(tid: int) -> bytes:
    import io
    t = TEMPLATE_BY_ID[tid]
    cw = 640
    ch = int(cw * 7.5 / 13.333)
    pad, header_h = 20, 56
    W_img = cw * 2 + pad * 3
    H_img = ch + header_h + pad * 2
    img = Image.new("RGB", (W_img, H_img), (240, 242, 248))
    d = ImageDraw.Draw(img)
    font = _font_for_preview(28)
    d.text((pad, 14), f"{t['emoji']} {t['id']}. {t['name']} — Titul va Oddiy slayd", fill=(20, 24, 40), font=font)
    img.paste(_thumb(t, "title", cw), (pad, header_h + pad))
    img.paste(_thumb(t, "content", cw), (cw + pad * 2, header_h + pad))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


# ---------------------------------------------------------------- ALOHIDA TUGMALAR (USER VA ADMIN)
BTN_U_BALANCE = "💳 Balans"
BTN_U_TEMPLATES = "🎨 Shablonlar"
BTN_U_INVITE = "👥 Taklif qilish"
BTN_U_PROMO = "🎟 Promokod"
BTN_U_ZIP = "📦 ZIP qilish"
BTN_U_NEWS = "📰 Yangiliklar"

BTN_A_STATS = "📊 Statistika"
BTN_A_USERS = "👥 Foydalanuvchilar"
BTN_A_PROMOS = "🎟 Promokodlar"
BTN_A_BROADCAST = "📢 Xabar yuborish"
BTN_A_GIFT = "🎁 Hammaga kredit"
BTN_A_MODE = "🛠 Rejim / Yopish"
BTN_A_USER_VIEW = "👤 User rejimi"


def user_main_keyboard():
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        telebot.types.KeyboardButton(BTN_U_TEMPLATES),
        telebot.types.KeyboardButton(BTN_U_BALANCE),
        telebot.types.KeyboardButton(BTN_U_INVITE),
        telebot.types.KeyboardButton(BTN_U_PROMO),
        telebot.types.KeyboardButton(BTN_U_ZIP),
        telebot.types.KeyboardButton(BTN_U_NEWS),
    )
    return kb


def admin_main_keyboard():
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    kb.add(
        telebot.types.KeyboardButton(BTN_A_STATS),
        telebot.types.KeyboardButton(BTN_A_USERS),
        telebot.types.KeyboardButton(BTN_A_PROMOS),
        telebot.types.KeyboardButton(BTN_A_BROADCAST),
        telebot.types.KeyboardButton(BTN_A_GIFT),
        telebot.types.KeyboardButton(BTN_A_MODE),
        telebot.types.KeyboardButton(BTN_U_TEMPLATES),
        telebot.types.KeyboardButton(BTN_A_USER_VIEW),
    )
    return kb


def menu_for(uid: int):
    return admin_main_keyboard() if uid in ADMIN_IDS else user_main_keyboard()


# ---------------------------------------------------------------- TELEGRAM BOT
bot = telebot.TeleBot(BOT_TOKEN, threaded=True, num_threads=BOT_THREADS) if BOT_TOKEN else None

slide_pool = ThreadPoolExecutor(max_workers=SLIDE_WORKERS)
job_lock = threading.Lock()
jobs_waiting = 0
jobs_running = 0
active_users = set()

flood_lock = threading.Lock()
user_last_msg = {}
pending_actions = {}

user_drafts = {}
draft_lock = threading.Lock()


def set_draft(uid: int, data: dict):
    with draft_lock:
        user_drafts[uid] = data


def get_draft(uid: int):
    with draft_lock:
        return user_drafts.get(uid)


def clear_draft(uid: int):
    with draft_lock:
        user_drafts.pop(uid, None)


def _safe_delete(chat_id: int, msg_id: int):
    if not msg_id or not bot:
        return
    try:
        bot.delete_message(chat_id, msg_id)
    except Exception:
        pass


def draft_summary_text(d: dict) -> str:
    return (
        "📋 Taqdimot ma'lumotlari:\n\n"
        f"📌 Mavzu: {d['topic']}\n"
        f"📄 Slaydlar soni: {d['count']} bet\n"
        f"👤 Ism familiya: {d.get('author') or '— (kiritilmagan)'}\n"
        f"📝 Qo'shimcha ma'lumotlar: {d.get('extra') or '— (kiritilmagan)'}\n\n"
        "Quyidagi tugmalardan birini tanlang 👇"
    )


def draft_keyboard(d: dict):
    kb = telebot.types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        telebot.types.InlineKeyboardButton("👤 Ism familiya", callback_data="draft:author"),
        telebot.types.InlineKeyboardButton("📝 Qo'shimcha ma'lumotlar", callback_data="draft:extra"),
    )
    done_text = "🚀 Tayyorlashni boshlash" if (d.get("author") or d.get("extra")) else "⏭ Tashlab ketish"
    kb.add(telebot.types.InlineKeyboardButton(done_text, callback_data="draft:skip"))
    kb.add(telebot.types.InlineKeyboardButton("❌ Bekor qilish", callback_data="draft:cancel"))
    return kb


def render_draft_panel(chat_id: int, uid: int, d: dict):
    _safe_delete(chat_id, d.get("panel_msg_id"))
    sent = bot.send_message(chat_id, draft_summary_text(d), reply_markup=draft_keyboard(d))
    d["panel_msg_id"] = sent.message_id
    set_draft(uid, d)


def single_template_keyboard(tid: int, uid: int):
    cur = get_template(uid)
    prev_id = len(TEMPLATES) if tid <= 1 else tid - 1
    next_id = 1 if tid >= len(TEMPLATES) else tid + 1
    kb = telebot.types.InlineKeyboardMarkup(row_width=3)
    pick_text = "✅ Tanlangan" if cur == tid else f"✔️ #{tid} ni tanlash"
    kb.add(telebot.types.InlineKeyboardButton(pick_text, callback_data=f"tpl_pick:{tid}"))
    kb.add(
        telebot.types.InlineKeyboardButton("⬅️ Oldingi", callback_data=f"tpl_view:{prev_id}"),
        telebot.types.InlineKeyboardButton(f"{tid}/{len(TEMPLATES)}", callback_data="noop"),
        telebot.types.InlineKeyboardButton("Keyingi ➡️", callback_data=f"tpl_view:{next_id}"),
    )
    kb.add(telebot.types.InlineKeyboardButton("🎲 Tasodifiy rejim", callback_data="tpl_pick:0"))
    return kb


def send_single_template(chat_id: int, uid: int, tid: int = 1, edit_msg_id: int = None):
    import io
    if tid not in TEMPLATE_BY_ID:
        tid = 1
    t = TEMPLATE_BY_ID[tid]
    with _single_tpl_lock:
        img_bytes = _single_tpl_cache.get(tid)
        if img_bytes is None:
            img_bytes = build_single_template_preview(tid)
            _single_tpl_cache[tid] = img_bytes
    cur = get_template(uid)
    status = "✅ Hozir shu shablon tanlangan" if cur == tid else "Tanlash uchun pastdagi tugmani bosing"
    caption = (
        f"{t['emoji']} #{tid}. {t['name']}\n"
        f"Shrift: {t.get('font', 'Calibri')}\n"
        f"Holat: {status}"
    )
    kb = single_template_keyboard(tid, uid)
    if edit_msg_id:
        try:
            media = telebot.types.InputMediaPhoto(io.BytesIO(img_bytes), caption=caption)
            bot.edit_message_media(media, chat_id, edit_msg_id, reply_markup=kb)
            return
        except Exception:
            _safe_delete(chat_id, edit_msg_id)
    bot.send_photo(chat_id, io.BytesIO(img_bytes), caption=caption, reply_markup=kb)


def flood_ok(uid: int) -> bool:
    if uid in ADMIN_IDS:
        return True
    now = time.monotonic()
    with flood_lock:
        last = user_last_msg.get(uid, 0.0)
        if now - last < 0.8:
            return False
        user_last_msg[uid] = now
        if len(user_last_msg) > 5000:
            cutoff = now - 60
            for k in [k for k, v in user_last_msg.items() if v < cutoff]:
                del user_last_msg[k]
        return True


def is_private(message) -> bool:
    return getattr(message.chat, "type", "private") == "private"


def gated(fn):
    def wrapper(message_or_call):
        uid = message_or_call.from_user.id
        if uid in ADMIN_IDS:
            return fn(message_or_call)
        if is_closed():
            return
        if get_mode() == "test":
            if hasattr(message_or_call, "message"):
                try:
                    bot.answer_callback_query(message_or_call.id, CLOSED_TEXT, show_alert=True)
                except Exception:
                    pass
            elif getattr(message_or_call.chat, "type", "private") == "private":
                bot.reply_to(message_or_call, CLOSED_TEXT)
            return
        return fn(message_or_call)
    return wrapper


def bot_username() -> str:
    try:
        return (bot.get_me().username or "").lstrip("@")
    except Exception:
        return ""


def invite_text(uid: int) -> str:
    uname = bot_username()
    link = f"[https://t.me/](https://t.me/){uname}?start=ref_{uid}" if uname else f"(bot username topilmadi) — start=ref_{uid}"
    return (
        f"👥 Do'stlarni taklif qiling!\n"
        f"Har bir yangi foydalanuvchi uchun sizga +{REFERRAL_BONUS} bepul slayd beriladi.\n\n"
        f"Sizning havolangiz:\n{link}"
    )


def news_block() -> str:
    n = get_setting("news").strip()
    return f"📢 Yangilik:\n{n}\n\n" if n else ""


def run_broadcast(admin_chat_id: int, action: dict):
    uids = list_user_ids()
    sent = blocked_cnt = failed_cnt = 0
    for uid in uids:
        try:
            if action["type"] == "giftall":
                add_credits(uid, action["n"])
                bot.send_message(uid, action["text"])
            elif action["type"] == "broadcast_copy":
                bot.copy_message(uid, action["chat_id"], action["msg_id"])
            else:
                bot.send_message(uid, action["text"])
            sent += 1
        except Exception as e:
            err = str(e).lower()
            if "blocked" in err or "deactivated" in err or "chat not found" in err or "initiate" in err:
                set_blocked(uid, True)
                blocked_cnt += 1
            else:
                failed_cnt += 1
        time.sleep(0.05)
    try:
        bot.send_message(
            admin_chat_id,
            f"✅ Jo'natish tugadi.\n• Yetib bordi: {sent}\n• Bloklagan/o'chirilgan: {blocked_cnt}\n• Boshqa xato: {failed_cnt}",
        )
    except Exception:
        pass


def note_upload(uid: int, message, status: str):
    if status == "added":
        files = get_user_files(uid)
        mb = total_user_size(uid) / (1024 * 1024)
        bot.reply_to(
            message,
            f"📎 Qo'shildi ({len(files)} ta fayl, {mb:.1f} MB). Yana yuboring yoki «📦 ZIP qilish» tugmasini bosing.",
            reply_markup=menu_for(uid),
        )
    elif status == "big":
        bot.reply_to(message, f"Fayl hajmi {FILE_MAX_MB} MB dan katta.")
    elif status == "total":
        bot.reply_to(message, f"Jami fayllar hajmi {FILE_TOTAL_MB} MB dan oshmasin. Avval «📦 ZIP qilish» tugmasini bosing.")
    elif status == "limit":
        bot.reply_to(message, f"Kunlik fayl limiti ({FILE_DAILY_LIMIT} ta) tugadi.")
    else:
        bot.reply_to(message, "Faylni yuklab bo'lmadi, qayta urinib ko'ring.")


if bot:
    @bot.message_handler(
        func=lambda m: m.from_user.id not in ADMIN_IDS and is_closed(),
        content_types=["text", "photo", "video", "document", "audio", "voice", "sticker",
                       "video_note", "animation", "contact", "location"],
    )
    def closed_gate(message):
        if getattr(message.chat, "type", "private") == "private" and flood_ok(message.from_user.id):
            bot.reply_to(message, CLOSED_TEXT)

    @bot.callback_query_handler(func=lambda c: c.from_user.id not in ADMIN_IDS and is_closed())
    @gated
    def closed_gate_cb(call):
        try:
            bot.answer_callback_query(call.id, CLOSED_TEXT, show_alert=True)
        except Exception:
            pass

    @bot.message_handler(commands=["start"])
    @gated
    def cmd_start(message):
        uid = message.from_user.id
        clear_draft(uid)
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
            "📌 Taqdimot uchun mavzu yozing (masalan: Menejment asoslari 12 ta slayd).\n"
            "Pastdagi menyu tugmalari orqali bo'limlarga o'ting 👇",
            reply_markup=menu_for(uid),
        )

    @bot.message_handler(commands=["balans", "balance", "hisob"])
    @bot.message_handler(func=lambda m: (m.text or "").strip() == BTN_U_BALANCE)
    @gated
    def cmd_balance(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        bal = "cheksiz (Admin)" if uid in ADMIN_IDS else f"{get_credits(uid)} ta slayd"
        bot.reply_to(
            message,
            f"💳 Balans: {bal}\n"
            f"👥 Taklif qilgan do'stlaringiz: {get_invited_count(uid)} ta\n"
            f"📦 Fayl yuklash: {file_limit_text(uid)}\n\n" + invite_text(uid),
            reply_markup=menu_for(uid),
        )

    @bot.message_handler(commands=["taklif", "invite", "help"])
    @bot.message_handler(func=lambda m: (m.text or "").strip() == BTN_U_INVITE)
    @gated
    def cmd_invite(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        bot.reply_to(message, invite_text(uid), reply_markup=menu_for(uid))

    @bot.message_handler(commands=["shablon", "template", "dizayn"])
    @bot.message_handler(func=lambda m: (m.text or "").strip() == BTN_U_TEMPLATES)
    @gated
    def cmd_template(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        if is_banned(uid) or not flood_ok(uid):
            return
        cur = get_template(uid)
        start_id = cur if cur in TEMPLATE_BY_ID else 1
        send_single_template(message.chat.id, uid, start_id)

    @bot.callback_query_handler(func=lambda c: bool(c.data) and c.data == "noop")
    def cb_noop(call):
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass

    @bot.callback_query_handler(func=lambda c: bool(c.data) and c.data.startswith("tpl_view:"))
    @gated
    def cb_tpl_view(call):
        uid = call.from_user.id
        try:
            tid = int(call.data.split(":", 1)[1])
        except ValueError:
            return
        if tid not in TEMPLATE_BY_ID:
            return
        register_user(uid, call.from_user.username)
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        send_single_template(call.message.chat.id, uid, tid, edit_msg_id=call.message.message_id)

    @bot.callback_query_handler(func=lambda c: bool(c.data) and c.data.startswith("tpl_pick:"))
    @gated
    def cb_tpl_pick(call):
        uid = call.from_user.id
        try:
            tid = int(call.data.split(":", 1)[1])
        except ValueError:
            return
        if tid != 0 and tid not in TEMPLATE_BY_ID:
            return
        register_user(uid, call.from_user.username)
        set_template(uid, tid)
        label = TEMPLATE_BY_ID[tid]["name"] if tid else "Tasodifiy"
        try:
            bot.answer_callback_query(call.id, f"✅ Tanlandi: {label}")
        except Exception:
            pass
        view_id = tid if tid in TEMPLATE_BY_ID else 1
        send_single_template(call.message.chat.id, uid, view_id, edit_msg_id=call.message.message_id)

    @bot.callback_query_handler(func=lambda c: bool(c.data) and c.data.startswith("tpl:"))
    @gated
    def cb_template(call):
        uid = call.from_user.id
        try:
            n = int(call.data.split(":", 1)[1])
        except ValueError:
            return
        if n != 0 and n not in TEMPLATE_BY_ID:
            return
        register_user(uid, call.from_user.username)
        set_template(uid, n)
        label = TEMPLATE_BY_ID[n]["name"] if n else "Tasodifiy"
        try:
            bot.answer_callback_query(call.id, f"✅ Tanlandi: {label}")
        except Exception:
            pass
        view_id = n if n in TEMPLATE_BY_ID else 1
        send_single_template(call.message.chat.id, uid, view_id, edit_msg_id=call.message.message_id)

    @bot.callback_query_handler(func=lambda c: bool(c.data) and c.data.startswith("draft:"))
    @gated
    def cb_draft(call):
        uid = call.from_user.id
        action = call.data.split(":", 1)[1]
        d = get_draft(uid)
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        if not d or "topic" not in d:
            _safe_delete(call.message.chat.id, call.message.message_id)
            return

        if action == "author":
            _safe_delete(call.message.chat.id, d.get("prompt_msg_id"))
            d["step"] = "author"
            d["panel_msg_id"] = call.message.message_id
            q_msg = bot.send_message(call.message.chat.id, "👤 Muallifning Ism familiyasini yozib yuboring:")
            d["prompt_msg_id"] = q_msg.message_id
            set_draft(uid, d)
        elif action == "extra":
            _safe_delete(call.message.chat.id, d.get("prompt_msg_id"))
            d["step"] = "extra"
            d["panel_msg_id"] = call.message.message_id
            q_msg = bot.send_message(
                call.message.chat.id,
                "📝 Qo'shimcha ma'lumotlarni yozib yuboring (masalan: guruh raqami, fan nomi yoki asosiy urg'u):",
            )
            d["prompt_msg_id"] = q_msg.message_id
            set_draft(uid, d)
        elif action == "skip":
            _safe_delete(call.message.chat.id, d.get("prompt_msg_id"))
            _safe_delete(call.message.chat.id, d.get("panel_msg_id"))
            clear_draft(uid)
            topic, count = d["topic"], d["count"]
            author, extra = d.get("author", ""), d.get("extra", "")

            global jobs_waiting
            reason = None
            with job_lock:
                if uid not in ADMIN_IDS and uid in active_users:
                    reason = "busy_user"
                elif jobs_waiting >= SLIDE_QUEUE_MAX:
                    reason = "queue_full"
                else:
                    jobs_waiting += 1
                    active_users.add(uid)
                    position = jobs_waiting + jobs_running
            if reason == "busy_user":
                bot.send_message(call.message.chat.id, "⏳ Oldingi so'rovingiz hali tayyorlanmoqda. Tayyor bo'lgach yangisini yuboring.")
                return
            if reason == "queue_full":
                bot.send_message(call.message.chat.id, "😔 Hozir so'rovlar juda ko'p. Bir necha daqiqadan keyin qayta urinib ko'ring.")
                return
            if not try_consume(uid):
                with job_lock:
                    jobs_waiting -= 1
                    active_users.discard(uid)
                bot.send_message(call.message.chat.id, "😔 Bepul slaydlaringiz tugadi.\n\n" + invite_text(uid))
                return
            queued = position > SLIDE_WORKERS
            if queued:
                eta = max(1, math.ceil((position - SLIDE_WORKERS) / SLIDE_WORKERS) * 2)
                wait_text = f"⏳ Navbatdasiz: {position}-o'rin. Taxminan {eta}-{eta + 2} daqiqa kuting, o'zim yuboraman."
            else:
                wait_text = "⏳ Tayyorlanmoqda..."
            try:
                wait_msg = bot.send_message(call.message.chat.id, wait_text)
                slide_pool.submit(_run_custom_slide_job, call.message.chat.id, uid, topic, count, wait_msg, queued, author, extra)
            except Exception as e:
                print("Navbatga qo'yib bo'lmadi:", safe_err(e))
                refund(uid)
                with job_lock:
                    jobs_waiting -= 1
                    active_users.discard(uid)
                bot.send_message(call.message.chat.id, "❌ Xatolik chiqdi, qayta urinib ko'ring. Balansingiz qaytarildi.")
        elif action == "cancel":
            _safe_delete(call.message.chat.id, d.get("prompt_msg_id"))
            _safe_delete(call.message.chat.id, d.get("panel_msg_id"))
            clear_draft(uid)
            bot.send_message(call.message.chat.id, "❌ Bekor qilindi.", reply_markup=menu_for(uid))

    @bot.message_handler(commands=["zip"])
    @bot.message_handler(func=lambda m: (m.text or "").strip() == BTN_U_ZIP)
    @gated
    def cmd_zip(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        if is_banned(uid):
            return
        files = get_user_files(uid)
        if not files:
            bot.reply_to(message, "Hali hech qanday fayl yuborilmadi.\n\nFayllarni yuboring, keyin «📦 ZIP qilish» tugmasini bosing.", reply_markup=menu_for(uid))
            return
        if len(files) == 1:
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
            _safe_delete(message.chat.id, wait.message_id)
            clear_user_files(uid)
        except Exception as e:
            print("ZIP xato:", safe_err(e))
            bot.reply_to(message, "❌ ZIP qilib bo'lmadi, qayta urinib ko'ring.")
        finally:
            for z in created:
                _remove(z)

    @bot.message_handler(commands=["clear", "tozala"])
    @gated
    def cmd_clear(message):
        uid = message.from_user.id
        clear_user_files(uid)
        bot.reply_to(message, "🗑 Yig'ilgan fayllar tozalandi.", reply_markup=menu_for(uid))

    def _send_users_page(chat_id: int, reply_to=None):
        with db_lock:
            rows = _db.execute(
                "SELECT id, username, credits, invited_count, created_at FROM users ORDER BY created_at DESC"
            ).fetchall()
        if not rows:
            bot.send_message(chat_id, "Hali foydalanuvchi yo'q.")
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
        if reply_to:
            bot.reply_to(reply_to, text_out)
        else:
            bot.send_message(chat_id, text_out)

    @bot.message_handler(commands=["users", "foydalanuvchilar", "userlar"])
    @bot.message_handler(func=lambda m: m.from_user.id in ADMIN_IDS and (m.text or "").strip() == BTN_A_USERS)
    @gated
    def cmd_users(message):
        if message.from_user.id not in ADMIN_IDS:
            return
        _send_users_page(message.chat.id, message)

    @bot.message_handler(commands=["promo", "kod"])
    @gated
    def cmd_promo(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        if is_banned(uid):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2:
            set_draft(uid, {"step": "promo"})
            bot.reply_to(message, "🎟 Promokodni yozib yuboring:")
            return
        ok, res = redeem_promo(uid, parts[1])
        if ok:
            bot.reply_to(message, f"🎉 Promokod qabul qilindi! Sizga +{res} bepul slayd berildi.\n💳 Balans: {get_credits(uid)} ta", reply_markup=menu_for(uid))
        else:
            bot.reply_to(message, f"❌ {res}", reply_markup=menu_for(uid))

    @bot.message_handler(func=lambda m: (m.text or "").strip() == BTN_U_PROMO)
    @gated
    def btn_promo(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        set_draft(uid, {"step": "promo"})
        bot.reply_to(message, "🎟 Promokodni yozib yuboring:")

    @bot.message_handler(commands=["yangilik", "news"])
    @bot.message_handler(func=lambda m: (m.text or "").strip() == BTN_U_NEWS)
    @gated
    def cmd_news(message):
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        block = news_block()
        bot.reply_to(message, block.strip() if block else "Hozircha yangilik yo'q.", reply_markup=menu_for(uid))

    def is_admin_msg(message) -> bool:
        return message.from_user.id in ADMIN_IDS

    @bot.message_handler(commands=["admin"])
    @gated
    def cmd_admin(message):
        if is_admin_msg(message):
            bot.reply_to(message, ADMIN_HELP, reply_markup=admin_main_keyboard())

    @bot.message_handler(func=lambda m: is_admin_msg(m) and (m.text or "").strip() == BTN_A_USER_VIEW)
    @gated
    def btn_admin_user_view(message):
        bot.reply_to(message, "👤 Oddiy foydalanuvchi menyusiga o'tildi. Admin menyuga qaytish uchun /admin yozing.", reply_markup=user_main_keyboard())

    def stats_keyboard():
        kb = telebot.types.InlineKeyboardMarkup()
        kb.add(telebot.types.InlineKeyboardButton("🔄 Yangilash", callback_data="stats:refresh"))
        return kb

    @bot.message_handler(commands=["stats", "statistika"])
    @bot.message_handler(func=lambda m: is_admin_msg(m) and (m.text or "").strip() == BTN_A_STATS)
    def cmd_stats(message):
        if not is_admin_msg(message):
            return
        chat = message.chat.id
        key = f"laststats:{chat}"
        old = get_setting(key)
        if old.isdigit():
            _safe_delete(chat, int(old))
        sent = bot.send_message(chat, stats_text(), reply_markup=stats_keyboard())
        set_setting(key, str(sent.message_id))

    @bot.callback_query_handler(func=lambda c: bool(c.data) and c.data == "stats:refresh")
    def cb_stats_refresh(call):
        if call.from_user.id not in ADMIN_IDS:
            return
        try:
            bot.answer_callback_query(call.id, "Yangilandi")
        except Exception:
            pass
        try:
            bot.edit_message_text(stats_text(), call.message.chat.id, call.message.message_id,
                                  reply_markup=stats_keyboard())
        except Exception as e:
            print("Statistikani yangilab bo'lmadi:", safe_err(e, 100))

    @bot.message_handler(func=lambda m: is_admin_msg(m) and (m.text or "").strip() == BTN_A_BROADCAST)
    @gated
    def btn_admin_broadcast(message):
        bot.reply_to(message, "📢 Hammaga xabar yuborish uchun:\n/broadcast <matn>\nYoki rasm/video xabarga reply qilib /broadcast yozing.")

    @bot.message_handler(func=lambda m: is_admin_msg(m) and (m.text or "").strip() == BTN_A_GIFT)
    @gated
    def btn_admin_gift(message):
        bot.reply_to(message, "🎁 Hammaga kredit berish uchun:\n/giftall <son 1-100> [xabar matni]")

    @bot.message_handler(func=lambda m: is_admin_msg(m) and (m.text or "").strip() == BTN_A_MODE)
    @gated
    def btn_admin_mode(message):
        kb = telebot.types.InlineKeyboardMarkup(row_width=2)
        kb.add(
            telebot.types.InlineKeyboardButton("🔒 Yopish (/close)", callback_data="adm_mode:close"),
            telebot.types.InlineKeyboardButton("🔓 Ochish (/open)", callback_data="adm_mode:open"),
            telebot.types.InlineKeyboardButton("🛠 TEST rejim", callback_data="adm_mode:test"),
            telebot.types.InlineKeyboardButton("✅ LIVE rejim", callback_data="adm_mode:live"),
        )
        bot.reply_to(
            message,
            f"Holat: {'Yopiq' if is_closed() else 'Ochiq'} | Rejim: {get_mode().upper()}",
            reply_markup=kb,
        )

    @bot.callback_query_handler(func=lambda c: bool(c.data) and c.data.startswith("adm_mode:"))
    def cb_adm_mode(call):
        if call.from_user.id not in ADMIN_IDS:
            return
        act = call.data.split(":", 1)[1]
        try:
            bot.answer_callback_query(call.id, "Bajarildi ✅")
        except Exception:
            pass
        if act == "close":
            set_setting("closed", "1")
            msg = "🔒 Bot yopildi: faqat adminlar ishlata oladi."
        elif act == "open":
            set_setting("closed", "0")
            msg = "🔓 Bot hamma uchun ochildi."
        elif act == "test":
            set_mode("test")
            msg = "🛠 TEST rejimi yoqildi."
        elif act == "live":
            set_mode("live")
            msg = "✅ LIVE rejimi yoqildi."
        else:
            msg = "Noma'lum amal."
        try:
            bot.edit_message_text(msg, call.message.chat.id, call.message.message_id)
        except Exception:
            pass

    @bot.message_handler(commands=["user", "info"])
    @gated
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
    @gated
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
    @gated
    def cmd_giftall(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split(maxsplit=2)
        if len(parts) < 2 or not parts[1].isdigit() or not (1 <= int(parts[1]) <= 100):
            bot.reply_to(message, "Foydalanish: /giftall <son 1-100> [xabar matni]")
            return
        n = int(parts[1])
        text = parts[2].strip() if len(parts) > 2 else f"🎁 Sizga +{n} bepul slayd sovg'a qilindi!"
        pending_actions[message.from_user.id] = {"type": "giftall", "n": n, "text": text, "ts": time.time()}
        bot.reply_to(
            message,
            f"⚠️ Barcha {len(list_user_ids())} ta foydalanuvchiga +{n} slayd beriladi va quyidagi xabar yuboriladi:\n\n{text}\n\n"
            "Tasdiqlash: /confirm   Bekor qilish: /cancel",
        )

    @bot.message_handler(commands=["broadcast", "xabar"])
    @gated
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

    @bot.message_handler(commands=["close", "yopish"])
    @gated
    def cmd_close(message):
        if not is_admin_msg(message):
            return
        set_setting("closed", "1")
        bot.reply_to(message, "🔒 Bot yopildi: faqat siz (admin) ishlata olasiz.\nOchish: /open")

    @bot.message_handler(commands=["open", "ochish"])
    @gated
    def cmd_open(message):
        if not is_admin_msg(message):
            return
        set_setting("closed", "0")
        bot.reply_to(message, "🔓 Bot hamma uchun ochildi.\nYopish: /close")

    @bot.message_handler(commands=["mode", "rejim"])
    @gated
    def cmd_mode(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split()
        if len(parts) >= 2 and parts[1].lower() in ("test", "live"):
            set_mode(parts[1].lower())
        mode = get_mode()
        if mode == "test":
            bot.reply_to(message, "🛠 Hozir TEST rejimi: faqat adminlar ishlata oladi.\n\nHammaga ochish: /mode live")
        else:
            bot.reply_to(message, "✅ Hozir LIVE rejimi: bot hamma uchun ochiq.\n\nYopib qo'yish: /mode test")

    @bot.message_handler(commands=["setnews"])
    @gated
    def cmd_setnews(message):
        if not is_admin_msg(message):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            bot.reply_to(message, "Foydalanish: /setnews <yangilik matni>")
            return
        set_setting("news", parts[1].strip()[:3000])
        bot.reply_to(message, "✅ Yangilik saqlandi.\n\n" + news_block())

    @bot.message_handler(commands=["clearnews"])
    @gated
    def cmd_clearnews(message):
        if not is_admin_msg(message):
            return
        set_setting("news", "")
        bot.reply_to(message, "🗑 Yangilik o'chirildi.")

    @bot.message_handler(commands=["confirm"])
    @gated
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
    @gated
    def cmd_cancel(message):
        if not is_admin_msg(message):
            return
        pending_actions.pop(message.from_user.id, None)
        bot.reply_to(message, "Bekor qilindi.")

    @bot.message_handler(commands=["newpromo"])
    @gated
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
            bot.reply_to(message, f"✅ Promokod yaratildi: {code}\n+{parts[2]} slayd, {parts[3]} kishi ishlata oladi.")
        else:
            bot.reply_to(message, "Bunday kod allaqachon bor.")

    @bot.message_handler(commands=["promos", "promokodlar"])
    @bot.message_handler(func=lambda m: is_admin_msg(m) and (m.text or "").strip() == BTN_A_PROMOS)
    @gated
    def cmd_promos(message):
        if not is_admin_msg(message):
            return
        rows = list_promos()
        if not rows:
            bot.reply_to(message, "Promokodlar yo'q.")
            return
        bot.reply_to(message, "🎟 Promokodlar:\n" + "\n".join(f"{c}: +{cr} slayd, {u}/{m} ishlatilgan" for c, cr, m, u in rows))

    @bot.message_handler(commands=["ban", "unban"])
    @gated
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
    @gated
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
                release_upload(uid)
            note_upload(uid, message, "fail")

    @bot.message_handler(content_types=["text"])
    @gated
    def handle_text(message):
        if not is_private(message):
            return
        uid = message.from_user.id
        register_user(uid, message.from_user.username)
        if is_banned(uid):
            return
        text = (message.text or "").strip()
        if text.startswith("/"):
            bot.reply_to(message, "Noma'lum buyruq. Pastdagi tugmalardan foydalaning 👇", reply_markup=menu_for(uid))
            return
        if not flood_ok(uid):
            return

        d = get_draft(uid)
        if d and d.get("step") == "promo":
            clear_draft(uid)
            ok, res = redeem_promo(uid, text)
            if ok:
                bot.reply_to(
                    message,
                    f"🎉 Promokod qabul qilindi! Sizga +{res} bepul slayd berildi.\n💳 Balans: {get_credits(uid)} ta",
                    reply_markup=menu_for(uid),
                )
            else:
                bot.reply_to(message, f"❌ {res}", reply_markup=menu_for(uid))
            return

        if d and d.get("step") in ("author", "extra") and "topic" in d:
            step = d["step"]
            if step == "author":
                d["author"] = text[:80]
            else:
                d["extra"] = text[:400]
            d["step"] = None
            _safe_delete(message.chat.id, d.get("prompt_msg_id"))
            _safe_delete(message.chat.id, message.message_id)
            d["prompt_msg_id"] = None
            set_draft(uid, d)
            render_draft_panel(message.chat.id, uid, d)
            return

        if len(text) < 3:
            bot.reply_to(message, "Mavzuni yozing, masalan: Menejment asoslari 10 ta slayd")
            return

        topic, count = parse_request(text)
        draft = {
            "topic": topic,
            "count": count,
            "author": "",
            "extra": "",
            "step": None,
            "panel_msg_id": None,
            "prompt_msg_id": None,
        }
        set_draft(uid, draft)
        render_draft_panel(message.chat.id, uid, draft)


def _run_custom_slide_job(chat_id: int, uid: int, topic: str, count: int, wait_msg, queued: bool, author: str, extra: str):
    global jobs_waiting, jobs_running
    with job_lock:
        jobs_waiting -= 1
        jobs_running += 1
    out_file = f"slayd_{chat_id}_{int(time.time() * 1000)}.pptx"
    try:
        if queued:
            try:
                bot.edit_message_text("⚙️ Tayyorlanmoqda...", chat_id, wait_msg.message_id)
            except Exception:
                pass
        data = generate_slide_data(topic, count, extra_info=extra)
        tpl_name = build_pptx(data, out_file, get_template(uid), author=author)
        left = "cheksiz" if uid in ADMIN_IDS else f"{get_credits(uid)} ta"
        caption = f"✅ Tayyor!\n📌 Mavzu: {topic}\n📄 Slaydlar: {len(data)} bet"
        if author:
            caption += f"\n👤 Muallif: {author}"
        if data[0].get("source") == "Vikipediya":
            caption += "\n📚 Ma'lumot manbasi: Vikipediya"
        caption += f"\n🎨 Shablon: {tpl_name}"
        caption += f"\n💳 Qolgan balans: {left}"
        log_slide(uid, topic, len(data))
        with open(out_file, "rb") as f:
            bot.send_document(chat_id, f, caption=caption, reply_markup=menu_for(uid))
        _safe_delete(chat_id, wait_msg.message_id)
    except Exception as e:
        print("Xato:", safe_err(e, 300))
        refund(uid)
        _safe_delete(chat_id, wait_msg.message_id)
        try:
            bot.send_message(
                chat_id,
                "❌ Slayd tayyorlab bo'lmadi. Balansingiz qaytarildi, birozdan keyin qayta urinib ko'ring.",
            )
        except Exception:
            pass
    finally:
        _remove(out_file)
        with job_lock:
            jobs_running -= 1
            active_users.discard(uid)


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
    apply_start_closed()
    cleanup_leftovers()
    threading.Thread(target=cleanup_loop, daemon=True).start()
    print(f"Rejim: {get_mode().upper()} (START_MODE={START_MODE})")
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