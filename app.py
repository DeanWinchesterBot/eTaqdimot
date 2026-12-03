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
