import os


def env_int(name, default, minimum=None, maximum=None):
    raw = os.environ.get(name, str(default)).strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        print(f"{name}: invalid value; using {default}")
        value = default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    os.environ[name] = str(value)


def env_bool(name, default="0"):
    value = os.environ.get(name, default).strip().lower()
    os.environ[name] = "1" if value in {"1", "true", "yes", "on"} else "0"


for name, default, low, high in (
    ("FREE_START", 1, 0, 100), ("REFERRAL_BONUS", 1, 0, 100),
    ("MAX_IMAGES", 6, 0, 20), ("FILE_DAILY_LIMIT", 15, 1, 1000),
    ("FILE_TTL_MIN", 30, 1, 10080), ("FILE_MAX_MB", 20, 1, 45),
    ("FILE_TOTAL_MB", 200, 1, 2048), ("ZIP_PART_MB", 45, 1, 45),
    ("BOT_THREADS", 20, 1, 100), ("SLIDE_WORKERS", 4, 1, 32),
    ("SLIDE_QUEUE_MAX", 60, 1, 500), ("FLOOD_MAX", 8, 1, 100),
    ("CB_FLOOD_MAX", 25, 1, 500), ("DRAFT_TTL_MIN", 20, 1, 1440),
    ("REFERRAL_MAX", 100, 0, 100000), ("TZ_OFFSET", 5, -12, 14),
    ("FILE_GLOBAL_MB", 2000, 1, 100000), ("DOWNLOAD_PARALLEL", 4, 1, 32),
    ("JOB_TIMEOUT_SEC", 300, 120, 3600), ("PROMO_FAIL_MAX", 5, 1, 1000),
    ("BACKUP_HOUR", 3, 0, 23), ("MAX_TEMPLATE_MB", 15, 1, 45),
    ("MAX_CUSTOM_TEMPLATES", 8, 0, 1000),
):
    env_int(name, default, low, high)
for name in ("USE_IMAGES", "USE_WIKI", "RESEARCH", "PROOFREAD"):
    env_bool(name, "1")
os.environ.setdefault("GEMINI_MODEL", "gemini-2.5-flash")

for name, allowed, default in (
    ("AI_PRIMARY", {"gemini", "groq", "mix", "fallback"}, "gemini"),
    ("IMAGE_SOURCE", {"pixabay", "pexels"}, "pixabay"),
    ("START_MODE", {"test", "live"}, "live"),
):
    value = os.environ.get(name, default).strip().lower()
    os.environ[name] = value if value in allowed else default

admin_ids = []
for value in os.environ.get("ADMIN_IDS", "").replace(";", ",").split(","):
    value = value.strip()
    if value.lstrip("-").isdigit():
        admin_ids.append(str(int(value)))
if admin_ids:
    os.environ["ADMIN_IDS"] = ",".join(admin_ids)

# PORT birinchi, API_PORT zaxira sifatida ishlaydi.
for name in ("PORT", "API_PORT"):
    if os.environ.get(name):
        env_int(name, 0, 0, 65535)


if __name__ == "__main__":
    from app import run_bot
    run_bot()
