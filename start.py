import os
import runpy
import time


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

# Load handlers without starting polling yet, so we can patch the existing
# registered callbacks rather than adding duplicate handlers.
app = runpy.run_path(os.path.join(os.path.dirname(__file__), "app.py"), run_name="etaqdimot_app")
bot = app["bot"]


def safe_delete(chat_id: int, message_id: int) -> None:
    try:
        bot.delete_message(chat_id, message_id)
    except Exception:
        pass


def replace_message(chat_id: int, message_id: int, text: str, keyboard=None) -> None:
    try:
        bot.edit_message_text(text, chat_id, message_id, reply_markup=keyboard)
    except Exception:
        # If Telegram cannot edit the prompt, remove it before sending a replacement.
        safe_delete(chat_id, message_id)
        bot.send_message(chat_id, text, reply_markup=keyboard)


def make_draft_callback(original):
    def patched(call):
        uid = call.from_user.id
        action = (call.data or "").split(":", 1)[-1]
        draft = app["get_draft"](uid)
        try:
            bot.answer_callback_query(call.id)
        except Exception:
            pass
        if not draft or "topic" not in draft:
            replace_message(call.message.chat.id, call.message.message_id,
                            "⚠️ So'rov muddati tugagan. Qaytadan mavzu yozing.")
            return

        chat_id, panel_id = call.message.chat.id, call.message.message_id
        if action in ("author", "extra"):
            draft["step"] = action
            draft["panel_chat_id"] = chat_id
            draft["panel_msg_id"] = panel_id
            app["set_draft"](uid, draft)
            prompt = ("👤 Muallifning ism-familiyasini yuboring:"
                      if action == "author" else
                      "📝 Qo'shimcha ma'lumotni yuboring (guruh, o'qituvchi, universitet va hokazo):")
            replace_message(chat_id, panel_id, prompt)
            return

        if action == "skip" and uid not in app["ADMIN_IDS"] and app["get_credits"](uid) <= 0:
            app["clear_draft"](uid)
            replace_message(chat_id, panel_id,
                            "😔 Slayd kreditlaringiz tugagan. Balansni to'ldiring yoki do'st taklif qiling.")
            return
        return original(call)
    return patched


def make_text_handler(original):
    def patched(message):
        uid = message.from_user.id
        draft = app["get_draft"](uid)
        text = (message.text or "").strip()

        # Any menu action cancels the pending author/extra input, so it cannot
        # accidentally consume the user's next topic as a name.
        menu_actions = {
            "💳 Balans", "⋯ Boshqa", "🎨 Shablonlar", "🛠 Admin panel",
            "📊 Taqdimot yaratish",
        }
        if draft and draft.get("step") in ("author", "extra") and text in menu_actions:
            app["clear_draft"](uid)
            safe_delete(message.chat.id, message.message_id)
            return original(message)

        if draft and draft.get("step") in ("author", "extra") and "topic" in draft:
            step = draft["step"]
            draft["author" if step == "author" else "extra"] = text[:50 if step == "author" else 400]
            draft["step"] = None
            app["set_draft"](uid, draft)

            # Remove the user's reply and update the original panel in place.
            safe_delete(message.chat.id, message.message_id)
            chat_id = draft.get("panel_chat_id", message.chat.id)
            panel_id = draft.get("panel_msg_id")
            summary = app["draft_summary_text"](draft)
            keyboard = app["draft_keyboard"](draft)
            if panel_id:
                replace_message(chat_id, panel_id, summary, keyboard)
            else:
                bot.send_message(chat_id, summary, reply_markup=keyboard)
            return

        # Refuse before creating a topic/draft form if no slide credits remain.
        if (not draft and text and not text.startswith("/")
                and uid not in app["ADMIN_IDS"] and app["get_credits"](uid) <= 0):
            bot.reply_to(message,
                         "😔 Slayd kreditlaringiz tugagan. Balansni to'ldiring yoki do'st taklif qiling.",
                         reply_markup=app["main_menu_keyboard"](uid))
            return
        return original(message)
    return patched


# pyTelegramBotAPI dispatches functions stored directly in these registries.
for registry_name in ("callback_query_handlers", "message_handlers"):
    registry = getattr(bot, registry_name, [])
    for handler in registry:
        func = handler.get("function") if isinstance(handler, dict) else None
        if func is None:
            continue
        if registry_name == "callback_query_handlers" and getattr(func, "__name__", "") == "cb_draft":
            handler["function"] = make_draft_callback(func)
        elif registry_name == "message_handlers" and getattr(func, "__name__", "") == "handle_text":
            handler["function"] = make_text_handler(func)

app["run_bot"]()
