"""Optional presentation identity: local settings, never AI research input."""
import re
import unicodedata

FIELDS = {"name": 80, "organization": 140}
MARKER = "[[etaqdimot-profile-organization]]"
LABELS = {
    "uz": ("👤 Taqdimot profili", "Ism familiya", "Universitet yoki tashkilot", "⚠️ Ixtiyoriy. Saqlangan ma’lumotlar yangi taqdimotlarning titul sahifasiga avtomatik yoziladi. Har safar ularni o‘zgartirish yoki olib tashlash mumkin. Xohlamasangiz, o‘tkazib yuboring.", "O‘tkazib yuborish / Yopish", "Qiymatni yozing. O‘chirish uchun — yuboring yoki /cancel bosing.", "✅ Profil saqlandi.", "Iltimos, qisqaroq va to‘g‘ri ma’lumot yozing."),
    "ru": ("👤 Профиль презентаций", "Имя и фамилия", "Университет или организация", "⚠️ Необязательно. Сохранённые данные автоматически появятся на титульном слайде новых презентаций. Их можно изменить или убрать для отдельной презентации.", "Пропустить / Закрыть", "Введите значение. Отправьте — для удаления или /cancel для отмены.", "✅ Профиль сохранён.", "Введите корректное и более короткое значение."),
    "en": ("👤 Presentation profile", "Full name", "University or organization", "⚠️ Optional. Saved details appear automatically on the title slide of new presentations. You can change or remove them for any individual presentation.", "Skip / Close", "Enter the value. Send — to clear it or /cancel to cancel.", "✅ Profile saved.", "Please enter a valid, shorter value.")
}

def labels(lang):
    return LABELS.get(lang, LABELS["uz"])

def clean(field, value):
    if field not in FIELDS or not isinstance(value, str):
        raise ValueError("invalid profile field")
    value = re.sub(r"\s+", " ", value).strip()
    if value in ("", "-", "—"):
        return ""
    if len(value) > FIELDS[field] or not any(c.isalnum() for c in value) or any(unicodedata.category(c).startswith("C") for c in value) or MARKER in value:
        raise ValueError("invalid profile value")
    return value

def key(uid, field):
    if field not in FIELDS:
        raise ValueError("invalid profile field")
    return f"profile:{int(uid)}:{field}"

def defaults(uid, get_setting):
    return {field: get_setting(key(uid, field), "") for field in FIELDS}

def pack(organization, extra):
    organization = clean("organization", organization or "")
    if not organization:
        return extra or ""
    return MARKER + organization + "\n" + (extra or "")

def split(extra):
    extra = extra or ""
    if not extra.startswith(MARKER):
        return "", extra
    header, sep, rest = extra.partition("\n")
    if not sep:
        return "", extra
    try:
        org = clean("organization", header[len(MARKER):])
    except ValueError:
        return "", extra
    return org, rest

def cover(org, extra):
    return " · ".join(v for v in (org, extra) if v)
