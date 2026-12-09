import os
import runpy


def env_int(name: str, default: int, minimum: int | None = None, maximum: int | None = None) -> None:
    raw = os.environ.get(name, str(default)).strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        print(f"{name}: noto'g'ri son '{raw}', default {default} ishlatiladi")
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    os.environ[name] = str(value)


def env_bool(name: str, default: str = "0") -> None:
    value = os.environ.get(name, default).strip().lower()
    os.environ[name] = "1" if value in {"1", "true", "yes", "on"} else "0"


# Xavfsiz defaultlar: hostingda noto'g'ri yoki yo'q environment
# qiymatlar botni ishga tushmaslik holatida qoldirmasligi kerak.
env_int("FREE_START", 1, 0, 100)
env_int("REFERRAL_BONUS", 1, 0, 100)
env_int("MAX_IMAGES", 6, 0, 20)
env_int("FILE_DAILY_LIMIT", 15, 1, 1000)
env_int("FILE_TTL_MIN", 30, 1, 10080)
env_int("FILE_MAX_MB", 20, 1, 45)
env_int("FILE_TOTAL_MB", 200, 1, 2048)
env_int("ZIP_PART_MB", 45, 1, 45)
env_int("BOT_THREADS", 20, 1, 100)
env_int("SLIDE_WORKERS", 4, 1, 32)
env_int("SLIDE_QUEUE_MAX", 60, 1, 500)
env_int("FLOOD_MAX", 8, 1, 100)
env_bool("USE_IMAGES", "1")
env_bool("USE_WIKI", "1")
env_bool("RESEARCH", "1")
env_bool("PROOFREAD", "1")

if not os.environ.get("GEMINI_MODEL", "").strip():
    os.environ["GEMINI_MODEL"] = "gemini-2.5-flash"

ai_primary = os.environ.get("AI_PRIMARY", "gemini").strip().lower()
if ai_primary not in {"gemini", "groq", "mix", "fallback"}:
    ai_primary = "gemini"
os.environ["AI_PRIMARY"] = ai_primary

image_source = os.environ.get("IMAGE_SOURCE", "pixabay").strip().lower()
os.environ["IMAGE_SOURCE"] = image_source if image_source in {"pixabay", "pexels"} else "pixabay"

start_mode = os.environ.get("START_MODE", "live").strip().lower()
os.environ["START_MODE"] = start_mode if start_mode in {"test", "live"} else "live"

# ADMIN_IDS formatini validlash: faqat musbat raqamli Telegram ID lar qabul qilinadi.
admin_ids = []
for item in os.environ.get("ADMIN_IDS", "").replace(";", ",").split(","):
    item = item.strip()
    if item.lstrip("-").isdigit():
        admin_ids.append(str(int(item)))
if admin_ids:
    os.environ["ADMIN_IDS"] = ",".join(admin_ids)

runpy.run_path(os.path.join(os.path.dirname(__file__), "app.py"), run_name="__main__")
