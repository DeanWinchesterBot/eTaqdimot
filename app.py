import os
import sys
import re
import json
import math
import random
import time
import threading
import urllib.parse
import zipfile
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

NAVY = RGBColor(18, 38, 82)
ACCENT = RGBColor(37, 99, 235)
TEXT = RGBColor(35, 38, 45)
BG = RGBColor(246, 248, 252)

bot = telebot.TeleBot(BOT_TOKEN, threaded=True) if BOT_TOKEN else None
client = (
    genai.Client(api_key=GEMINI_API_KEY, http_options=types.HttpOptions(timeout=90000))
    if GEMINI_API_KEY else None
)

import sqlite3

db_lock = threading.Lock()
_db = sqlite3.connect(DB_PATH, check_same_thread=False)
_db.execute(
    "CREATE TABLE IF NOT EXISTS users ("
    "id INTEGER PRIMARY KEY, username TEXT, credits INTEGER NOT NULL DEFAULT 0, "
    "invited_by INTEGER, invited_count INTEGER NOT NULL DEFAULT 0, created_at TEXT)"
)
_db.commit()
print(f"Ma'lumotlar bazasi: {DB_PATH}")


def register_user(uid: int, username: str, ref: int = None):
    """Foydalanuvchini ro'yxatga oladi. Yangi bo'lsa FREE_START beradi.
    Qaytaradi: (yangi_mi, taklif_qilgan_id yoki None)."""
    with db_lock:
        row = _db.execute("SELECT id FROM users WHERE id=?", (uid,)).fetchone()
        if row:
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
    if _bot_username is None:
        try:
            _bot_username = bot.get_me().username
        except Exception:
            _bot_username = ""
    return f"https://t.me/{_bot_username}?start=ref_{uid}" if _bot_username else ""


def create_zip(file_paths: list, zip_name: str) -> str:
    """
    Ko'p fayllarni bitta ZIP ga yig'adi.
    file_paths: [('path/to/file1.pptx', 'ichida_nomi.pptx'), ...] yoki oddiy path stringlari
    Qaytaradi: yaratilgan zip fayl yo'li
    """
    with zipfile.ZipFile(zip_name, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for item in file_paths:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                path, arcname = item
            else:
                path = item
                arcname = os.path.basename(path)
            if os.path.isfile(path):
                zf.write(path, arcname)
    return zip_name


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
