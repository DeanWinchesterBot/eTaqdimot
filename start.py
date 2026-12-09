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


# Safe environment defaults.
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

os.environ.setdefault("GEMINI_MODEL", "gemini-2.5-flash")

ai_primary = os.environ.get("AI_PRIMARY", "gemini").strip().lower()
os.environ["AI_PRIMARY"] = ai_primary if ai_primary in {"gemini", "groq", "mix", "fallback"} else "gemini"

image_source = os.environ.get("IMAGE_SOURCE", "pixabay").strip().lower()
os.environ["IMAGE_SOURCE"] = image_source if image_source in {"pixabay", "pexels"} else "pixabay"

start_mode = os.environ.get("START_MODE", "live").strip().lower()
os.environ["START_MODE"] = start_mode if start_mode in {"test", "live"} else "live"

admin_ids = []
for item in os.environ.get("ADMIN_IDS", "").replace(";", ",").split(","):
    item = item.strip()
    if item.lstrip("-").isdigit():
        admin_ids.append(str(int(item)))
if admin_ids:
    os.environ["ADMIN_IDS"] = ",".join(admin_ids)


# app.py ni runpy orqali yuklaymiz, chunki app.py pollingni __main__ ichida boshlaydi.
app_globals = runpy.run_path(
    os.path.join(os.path.dirname(__file__), "app.py"),
    run_name="etaqdimot_app",
)

_original_generate_slide_data = app_globals["generate_slide_data"]
_original_build_pptx = app_globals["build_pptx"]


def generate_slide_data(topic: str, count: int, extra_info: str = ""):
    """
    Qo'shimcha ma'lumotni mustaqil qo'llanma sifatida uzatadi.
    Uning ichidagi matn boshqa mavzu deb qabul qilinishiga yo'l qo'ymaydi.
    """
    topic = " ".join((topic or "").split()).strip()[:200]
    extra_info = " ".join((extra_info or "").split()).strip()[:400]

    if extra_info:
        extra_info = (
            "MUHIM CHEGARALAR:\n"
            "- Quyidagi matn faqat qo'shimcha ko'rsatma va urg'u berish uchun.\n"
            "- Bu matndan mavzu almashmasin: taqdimotning ASOSIY MAVZUSI o'zgarmasdan qolishi shart.\n"
            "- Guruh raqami, fan nomi yoki shunga o'xshash ma'lumotlarni mavzu so'rovida o'zgartirmang.\n"
            f"- Qo'shimcha ma'lumot: {extra_info}\n"
        )

    return _original_generate_slide_data(topic, count, extra_info=extra_info)


def build_pptx(slides_data: list, output_file: str, template: int = 0, author: str = "") -> str:
    """PPTX tayyor bo'lgach, birinchi slaydga muallif ma'lumotini aniq yozadi."""
    template_name = _original_build_pptx(slides_data, output_file, template=template, author="")

    if author:
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
            from pptx.enum.text import PP_ALIGN

            prs = Presentation(output_file)
            slide = prs.slides[0]

            # Avvalgi wrapper/footer obyektlarini tozalaydi.
            remove_shapes = []
            for shape in slide.shapes:
                if not getattr(shape, "has_text_frame", False):
                    continue
                old = (shape.text or "").strip()
                if old == "eTaqdimot" or old.startswith("Tayyorladi:"):
                    remove_shapes.append(shape)
            for shape in remove_shapes:
                slide.shapes._spTree.remove(shape._element)

            box = slide.shapes.add_textbox(Inches(1.2), Inches(6.55), Inches(8.5), Inches(0.55))
            frame = box.text_frame
            frame.margin_left = frame.margin_right = 0
            frame.margin_top = frame.margin_bottom = 0
            paragraph = frame.paragraphs[0]
            paragraph.alignment = PP_ALIGN.LEFT
            run = paragraph.add_run()
            run.text = f"Tayyorladi: {author[:80]}"
            run.font.size = Pt(16)
            run.font.bold = True

            prs.save(output_file)
        except Exception as exc:
            print("Muallifni titul slaydiga yozishda xato:", exc)

    return template_name


app_globals["generate_slide_data"] = generate_slide_data
app_globals["build_pptx"] = build_pptx

# app.py ichidagi main() chaqiruvi uchun patched globals bilan botni ishga tushiramiz.
app_globals["run_bot"]()
