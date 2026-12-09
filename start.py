import os
import runpy
import time


def env_int(name, default, minimum=None, maximum=None):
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


def env_bool(name, default="0"):
    value = os.environ.get(name, default).strip().lower()
    os.environ[name] = "1" if value in {"1", "true", "yes", "on"} else "0"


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

app_globals = runpy.run_path(os.path.join(os.path.dirname(__file__), "app.py"), run_name="etaqdimot_app")
bot = app_globals["bot"]

_original_generate_slide_data = app_globals["generate_slide_data"]
_original_build_pptx = app_globals["build_pptx"]


def generate_slide_data(topic: str, count: int, extra_info: str = ""):
    topic = " ".join((topic or "").split()).strip()[:200]
    extra_info = " ".join((extra_info or "").split()).strip()[:400]
    result = _original_generate_slide_data(topic, count, extra_info=extra_info)

    if extra_info and result:
        extra_text = f"Qo'shimcha ma'lumot: {extra_info}"
        points = result[0].get("points") or []
        if extra_text not in points:
            result[0]["points"] = ([extra_text] + points)[:5]
    return result


def build_pptx(slides_data: list, output_file: str, template: int = 0, author: str = ""):
    author = " ".join((author or "").split()).strip()[:50]
    template_name = _original_build_pptx(slides_data, output_file, template=template, author="")

    if author:
        try:
            from pptx import Presentation
            from pptx.util import Inches, Pt
            from pptx.enum.text import PP_ALIGN

            prs = Presentation(output_file)
            slide = prs.slides[0]
            for shape in list(slide.shapes):
                if getattr(shape, "has_text_frame", False):
                    old = (shape.text or "").strip()
                    if old == "eTaqdimot" or old.startswith("Tayyorladi:"):
                        slide.shapes._spTree.remove(shape._element)

            label = f"Tayyorladi: {author}"
            font_size = 16 if len(label) <= 32 else 13 if len(label) <= 42 else 11
            box = slide.shapes.add_textbox(Inches(1.2), Inches(6.55), Inches(8.5), Inches(0.55))
            frame = box.text_frame
            frame.margin_left = frame.margin_right = 0
            frame.margin_top = frame.margin_bottom = 0
            paragraph = frame.paragraphs[0]
            paragraph.alignment = PP_ALIGN.LEFT
            run = paragraph.add_run()
            run.text = label
            run.font.size = Pt(font_size)
            run.font.bold = True
            prs.save(output_file)
        except Exception as exc:
            print("Muallifni titul slaydiga yozishda xato:", exc)

    return template_name


app_globals["generate_slide_data"] = generate_slide_data
app_globals["build_pptx"] = build_pptx

_original_set_draft = app_globals["set_draft"]
_original_get_draft = app_globals["get_draft"]
_original_clear_draft = app_globals["clear_draft"]


def set_draft(uid, data):
    data = dict(data)
    data["_updated_at"] = time.time()
    _original_set_draft(uid, data)


def get_draft(uid):
    d = _original_get_draft(uid)
    if d and time.time() - d.get("_updated_at", 0) > 600:
        _original_clear_draft(uid)
        return None
    return d


app_globals["set_draft"] = set_draft
app_globals["get_draft"] = get_draft

_original_set_setting = app_globals["set_setting"]


def unified_set_setting(key, value):
    if key == "closed":
        _original_set_setting("closed", value)
        _original_set_setting("mode", "test" if value == "1" else "live")
        app_globals["_mode_cache"] = {"v": "test" if value == "1" else "live", "t": time.time()}
    else:
        _original_set_setting(key, value)


def unified_set_mode(value):
    value = "test" if value == "test" else "live"
    _original_set_setting("closed", "1" if value == "test" else "0")
    _original_set_setting("mode", value)
    app_globals["_mode_cache"] = {"v": value, "t": time.time()}


app_globals["set_setting"] = unified_set_setting
app_globals["set_mode"] = unified_set_mode

import telebot

BTN_CREATE = "📊 Taqdimot yaratish"
BTN_TEMPLATES = "🎨 Shablonlar"
BTN_BALANCE = "💳 Balans"
BTN_MORE = "⋯ Boshqa"
BTN_ADMIN = "🛠 Admin panel"


def compact_main_menu(uid):
    kb = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, is_persistent=True)
    kb.row(BTN_CREATE, BTN_TEMPLATES)
    kb.row(BTN_BALANCE, BTN_MORE)
    if uid in app_globals["ADMIN_IDS"]:
        kb.row(BTN_ADMIN)
    return kb


app_globals["main_menu_keyboard"] = compact_main_menu


def more_menu_keyboard():
    kb = telebot.types.InlineKeyboardMarkup(row_width=2)
    kb.add(
        telebot.types.InlineKeyboardButton("🎟 Promokod", callback_data="more:promo"),
        telebot.types.InlineKeyboardButton("👥 Taklif qilish", callback_data="more:invite"),
        telebot.types.InlineKeyboardButton("📦 ZIP", callback_data="more:zip"),
        telebot.types.InlineKeyboardButton("📰 Yangiliklar", callback_data="more:news"),
        telebot.types.InlineKeyboardButton("❓ Yordam", callback_data="more:help"),
    )
    return kb


try:
    original_set_my_commands = bot.set_my_commands

    def ordered_set_my_commands(commands, scope=None, language_code=None):
        if scope is not None:
            return original_set_my_commands(commands, scope=scope, language_code=language_code)
        user_commands = [
            telebot.types.BotCommand("start", "Bosh menyu"),
            telebot.types.BotCommand("taqdimot", "Taqdimot yaratish"),
            telebot.types.BotCommand("shablon", "Shablonlar"),
            telebot.types.BotCommand("balans", "Balans"),
            telebot.types.BotCommand("yordam", "Yordam"),
        ]
        result = original_set_my_commands(user_commands)
        admin_commands = [
            telebot.types.BotCommand("admin", "Admin panel"),
            telebot.types.BotCommand("stats", "Statistika"),
            telebot.types.BotCommand("users", "Foydalanuvchilar"),
            telebot.types.BotCommand("newpromo", "Promokod yaratish"),
            telebot.types.BotCommand("broadcast", "Hammaga xabar"),
            telebot.types.BotCommand("giftall", "Hammaga kredit"),
            telebot.types.BotCommand("mode", "Test/live rejimi"),
            telebot.types.BotCommand("ban", "Foydalanuvchini bloklash"),
        ]
        for admin_id in app_globals["ADMIN_IDS"]:
            try:
                original_set_my_commands(admin_commands, scope=telebot.types.BotCommandScopeChat(admin_id))
            except Exception as exc:
                print("Admin buyruqlarini sozlashda xato:", exc)
        return result

    bot.set_my_commands = ordered_set_my_commands
except Exception as exc:
    print("Buyruqlar menyusini tartiblashda xato:", exc)


_original_handle_text = None
_original_cb_draft = None

for item in getattr(bot, "message_handlers", []):
    if getattr(item.get("function"), "__name__", "") == "handle_text":
        _original_handle_text = item.get("function")
        break

for item in getattr(bot, "callback_query_handlers", []):
    if getattr(item.get("function"), "__name__", "") == "cb_draft":
        _original_cb_draft = item.get("function")
        break


def clean_draft_message(chat_id, message_id, text, keyboard=None):
    try:
        if keyboard is None:
            bot.edit_message_text(text, chat_id, message_id)
        else:
            bot.edit_message_text(text, chat_id, message_id, reply_markup=keyboard)
    except Exception:
        try:
            bot.delete_message(chat_id, message_id)
        except Exception:
            pass
        bot.send_message(chat_id, text, reply_markup=keyboard)


def cb_draft_clean(call):
    uid = call.from_user.id
    action = call.data.split(":", 1)[1]
    d = app_globals["get_draft"](uid)

    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass

    if not d or "topic" not in d:
        clean_draft_message(call.message.chat.id, call.message.message_id, "⚠️ So'rov muddati tugagan. Qaytadan mavzu yozing.")
        return

    chat_id = call.message.chat.id
    panel_id = call.message.message_id

    if action in ("author", "extra"):
        d["step"] = action
        d["panel_chat_id"] = chat_id
        d["panel_msg_id"] = panel_id
        app_globals["set_draft"](uid, d)
        prompt = "👤 Muallifning <b>Ism familiyasini</b> yozing:" if action == "author" else "📝 <b>Qo‘shimcha ma'lumotlarni</b> yozing:\nGuruh, o'qituvchi, universitet yoki ustun ma'lumotlar."
        clean_draft_message(chat_id, panel_id, prompt)
        return

    if action == "skip":
        if uid not in app_globals["ADMIN_IDS"] and app_globals["get_credits"](uid) <= 0:
            app_globals["clear_draft"](uid)
            clean_draft_message(chat_id, panel_id, "😔 Slaydlaringiz tugadi. Balansni to'ldiring yoki do'st taklif qiling.", compact_main_menu(uid))
            return
        if _original_cb_draft:
            _original_cb_draft(call)
        return

    if action == "cancel":
        app_globals["clear_draft"](uid)
        clean_draft_message(chat_id, panel_id, "❌ Taqdimot yaratish bekor qilindi.")


def handle_text_clean(message):
    uid = message.from_user.id
    text = (message.text or "").strip()

    d = app_globals["get_draft"](uid)

    if text in (BTN_BALANCE, BTN_MORE, BTN_TEMPLATES, BTN_ADMIN):
        app_globals["clear_draft"](uid)

        if text == BTN_BALANCE:
            bal = "cheksiz (Admin)" if uid in app_globals["ADMIN_IDS"] else f"{app_globals['get_credits'](uid)} ta slayd"
            bot.reply_to(message, f"💳 Balans: {bal}", reply_markup=compact_main_menu(uid))
        elif text == BTN_MORE:
            bot.reply_to(message, "✨ Nima qilishni xohlaysiz?", reply_markup=more_menu_keyboard())
        elif text == BTN_TEMPLATES:
            bot.reply_to(message, "🎨 Shablonlar bo'limiga o'tish uchun «Shablonlar» tugmasini bosing.", reply_markup=compact_main_menu(uid))
        elif text == BTN_ADMIN:
            if uid in app_globals["ADMIN_IDS"]:
                bot.reply_to(message, "🛠 Admin panel: /admin", reply_markup=compact_main_menu(uid))
        return

    if d and d.get("step") in ("author", "extra") and "topic" in d:
        step = d["step"]
        if step == "author":
            d["author"] = text[:50]
        else:
            d["extra"] = text[:400]
        d["step"] = None
        app_globals["set_draft"](uid, d)

        chat_id = d.get("panel_chat_id", message.chat.id)
        panel_id = d.get("panel_msg_id")
        summary = app_globals["draft_summary_text"](d)
        keyboard = app_globals["draft_keyboard"](d)
        if panel_id:
            clean_draft_message(chat_id, panel_id, summary, keyboard)
        else:
            bot.send_message(chat_id, summary, reply_markup=keyboard)
        return

    if not d and len(text) >= 3 and not text.startswith("/"):
        if uid not in app_globals["ADMIN_IDS"] and app_globals["get_credits"](uid) <= 0:
            bot.reply_to(message, "😔 Slaydlaringiz tugadi. Balansni to'ldiring yoki do'st taklif qiling.", reply_markup=compact_main_menu(uid))
            return

    if _original_handle_text:
        _original_handle_text(message)


@bot.message_handler(commands=["help", "yordam"])
def cmd_help_clean(message):
    bot.reply_to(
        message,
        "❓ Yordam\n\n"
        "1. Mavzuni yozing.\n"
        "2. Kerak bo'lsa ism, guruh, o'qituvchi yoki universitetni kiriting.\n"
        "3. “Tayyorlashni boshlash” tugmasini bosing.",
        reply_markup=compact_main_menu(message.from_user.id),
    )


@bot.callback_query_handler(func=lambda call: bool(call.data) and call.data.startswith("more:"))
def cb_more_menu(call):
    uid = call.from_user.id
    action = call.data.split(":", 1)[1]
    chat_id = call.message.chat.id
    try:
        bot.answer_callback_query(call.id)
    except Exception:
        pass

    if action == "promo":
        app_globals["set_draft"](uid, {"step": "promo"})
        bot.send_message(chat_id, "🎟 Promokodni kiriting:")
    elif action == "invite":
        bot.send_message(chat_id, app_globals["invite_text"](uid))
    elif action == "zip":
        bot.send_message(chat_id, "📦 Avval fayllarni yuboring, keyin /zip buyrug'ini tanlang.")
    elif action == "news":
        block = app_globals["news_block"]()
        bot.send_message(chat_id, block.strip() if block else "Hozircha yangilik yo'q.")
    elif action == "help":
        cmd_help_clean(call.message)


if bot:
    for item in getattr(bot, "callback_query_handlers", []):
        if getattr(item.get("function"), "__name__", "") == "cb_draft":
            item["function"] = cb_draft_clean

    for item in getattr(bot, "message_handlers", []):
        func = item.get("function")
        if getattr(func, "__name__", "") == "handle_text":
            item["function"] = handle_text_clean

app_globals["run_bot"]()
