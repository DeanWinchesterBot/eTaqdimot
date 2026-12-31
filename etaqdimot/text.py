"""Unicode topic parsing, language selection and slide text normalization."""
import json
import re

_COUNT_UNITS = (
    r"slayd(?:lik|lar)?|bet(?:lik|lar)?|sahifa(?:lik|lar)?|"
    r"слайд(?:ов|а|ы|лар|тар|тан)?|бет(?:лик|лар|тер)?|саҳифа(?:лик|лар)?|"
    r"страниц(?:а|ы)?|парақ(?:тар)?|slides?|pages?|slayt(?:lar)?|sayfa(?:lar)?|"
    r"diapositivas?|folien|folie|folhas?|páginas?|paginas?|diapositives?|"
    r"diapositive|diapositiva|diapositivo|"
    r"شرائح|شريحة|صفحات|صفحة|स्लाइड(?:ें)?|स्लाइड्स|पन्ने|หน้า|สไลด์|"
    r"trang|trình\s+chiếu|halaman|slaids?"
)



COUNT_RE = re.compile(
    rf"(?<!\d)(\d{{1,6}})\s*(?:(?:ta|та|шт\.?)\s*)?(?:{_COUNT_UNITS})(?!\w)",
    re.IGNORECASE,
)



_COUNT_CJK = re.compile(
    r"(?<!\d)(\d{1,6})\s*(?:枚(?:のスライド)?|张(?:幻灯片)?|頁|页|"
    r"個(?:のスライド)?|个(?:幻灯片)?|장(?:의\s*슬라이드|으로)?|슬라이드|スライド|幻灯片|投影片)"
)



COUNT_END_RE = re.compile(r"(?<!\d)(\d{1,6})\s*(?:ta|та|шт\.?)\s*[.!?]?\s*$", re.I)



_PREFIX_RE = re.compile(
    r"^(?:please\s+)?(?:create|make|generate|prepare|сделай|создай|подготовь|"
    r"menga|менга|iltimos|илтимос)\s*[:,-]?\s+", re.I)



_EDGE_RE = re.compile(
    r"^(?:about|on the topic of|о|об|про|sobre|über|sur)\s+|"
    r"\s+(?:haqida|ҳақида|хакида|тўғрисида|mavzusida|мавзусида|"
    r"kerak|керак|tayyorla|тайёрла|qilib ber|қилиб бер|hakkında|туралы)\s*$", re.I)



def parse_request(text: str):
    original = (text or "").strip()
    # NFKC makes full-width digits readable without changing the original topic.
    import unicodedata
    normalized = unicodedata.normalize("NFKC", original)
    # Only use normalized offsets if they remain compatible with the original.
    working = normalized if len(normalized) == len(original) else original
    matches = [m for rx in (COUNT_RE, _COUNT_CJK) for m in rx.finditer(working)]
    m = max(matches, key=lambda v: v.end() - v.start()) if matches else COUNT_END_RE.search(working)
    count = max(3, min(int(m.group(1)), 25)) if m else 10
    topic = original[:m.start()] + " " + original[m.end():] if m else original
    topic = re.sub(r"\s+", " ", topic).strip(" .,:;!?–—-")
    if m:
        # Keep Unicode names and original script.
        for _ in range(3):
            topic = _PREFIX_RE.sub("", topic).strip()
            topic = _EDGE_RE.sub("", topic).strip(" .,:;!?–—-")
    return (topic or original)[:200], count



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
            "image_query": str(item.get("image_query") or "").strip()[:120],
            "image_entity": str(item.get("image_entity") or "").strip()[:90],
        })
    if len(slides) < 2:
        raise ValueError("Gemini yaroqli slaydlar qaytarmadi")
    return slides[:count]



def parse_json_array(text: str):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    i, j = text.find("["), text.rfind("]")
    if i == -1 or j == -1:
        i, j = text.find("{"), text.rfind("}")
    return json.loads(text[i:j + 1])



LANGS = {
    "auto": "🌐 Avtomatik (mavzu tili)",
    "uz": "🇺🇿 O'zbekcha (lotin)",
    "uzc": "🇺🇿 O'zbekcha (kirill)",
    "uzn": "🇺🇿 O'zbekcha (yangi alifbo)",
    "ru": "🇷🇺 Русский",
    "en": "🇬🇧 English",
    "tr": "🇹🇷 Türkçe",
    "kk": "🇰🇿 Қазақша",
    "kaa": "Qaraqalpaqsha",
    "ar": "العربية",
    "zh": "中文",
    "ja": "日本語",
    "ko": "한국어",
    "fr": "Français",
    "de": "Deutsch",
    "es": "Español",
    "pt": "Português",
    "hi": "हिन्दी",
    "ky": "🇰🇬 Кыргызча", "tg": "🇹🇯 Тоҷикӣ", "tk": "🇹🇲 Türkmençe",
    "fa-af": "🇦🇫 دری", "ps": "🇦🇫 پښتو",
}



_LANG_NAMES = {
    "uz": "Uzbek, standard Latin script",
    "uzc": "Uzbek, standard Latin script (will be converted to Cyrillic afterwards)",
    "uzn": "Uzbek, standard Latin script (will be converted afterwards)",
    "ru": "Russian", "en": "English", "tr": "Turkish", "kk": "Kazakh",
    "kaa": "Karakalpak", "ar": "Arabic", "zh": "Simplified Chinese",
    "ja": "Japanese", "ko": "Korean", "fr": "French", "de": "German",
    "es": "Spanish", "pt": "Portuguese", "hi": "Hindi",
    "ky": "Kyrgyz", "tg": "Tajik", "tk": "Turkmen", "fa-af": "Dari Persian", "ps": "Pashto",
}



_AUTHOR_LABEL = {
    "uz": "Tayyorladi", "uzn": "Tayyorladi", "uzc": "Тайёрлади",
    "ru": "Подготовил(а)", "en": "Prepared by", "tr": "Hazırlayan",
    "kk": "Дайындаған", "kaa": "Tayarlaǵan", "ar": "إعداد", "zh": "制作",
    "ja": "作成", "ko": "작성", "fr": "Préparé par", "de": "Erstellt von",
    "es": "Preparado por", "pt": "Preparado por", "hi": "प्रस्तुतकर्ता",
    "ky": "Даярдаган", "tg": "Омода кард", "tk": "Taýýarlan", "fa-af": "تهیه‌کننده", "ps": "چمتو کوونکی",
}



def valid_language(code: str) -> bool:
    if not isinstance(code, str):
        return False
    if code in LANGS:
        return True
    if not code.startswith("custom:"):
        return False
    import unicodedata
    name = code[7:]
    return (1 <= len(name) <= 40 and any(c.isalpha() for c in name)
            and all(c in " -'’()" or unicodedata.category(c)[0] in ("L", "M") for c in name))



def language_label(code: str) -> str:
    if valid_language(code) and code.startswith("custom:"):
        return code[7:]
    return LANGS.get(code, LANGS["auto"])



def language_instruction(code: str, editing=False) -> str:
    if code == "auto":
        return ("Detect and preserve the language and script of the existing slide content, "
                "not the edit instruction." if editing else
                "Detect the language and script of the original topic, and write the presentation in that same language and script.")
    if valid_language(code) and code.startswith("custom:"):
        return "Language requested by the user: " + code[7:]
    return _LANG_NAMES.get(code, _LANG_NAMES["uz"])



def _norm_apostrophe(text: str) -> str:
    return re.sub("[ʻʼ‘’`´]", "'", text)



_CYR_VOWELS = set("aeiouаеиоуэюяёў")



_CYR_MAP = {"a": "а", "b": "б", "d": "д", "f": "ф", "g": "г", "h": "ҳ", "i": "и", "j": "ж", "k": "к", "l": "л", "m": "м",
            "n": "н", "o": "о", "p": "п", "q": "қ", "r": "р", "s": "с", "t": "т", "u": "у", "v": "в", "x": "х", "y": "й",
            "z": "з", "c": "ц", "w": "в"}



_CYR_TOKEN = re.compile(r"(?i)o'|g'|sh|ch|yo(?!')|yu|ya|ye|ts(?=[aeiou])|[a-z]|'")



def _cyr_word(word: str) -> str:
    out, prev_vowel, first = [], False, True
    allcaps = len(word) > 1 and word.isupper()
    for m in _CYR_TOKEN.finditer(word):
        tok = m.group(0)
        low = tok.lower()
        if low == "o'": r = "ў"
        elif low == "g'": r = "ғ"
        elif low == "sh": r = "ш"
        elif low == "ch": r = "ч"
        elif low == "yo": r = "ё"
        elif low == "yu": r = "ю"
        elif low == "ya": r = "я"
        elif low == "ye": r = "е" if (first or prev_vowel) else "йе"
        elif low == "ts": r = "ц"
        elif low == "e": r = "э" if (first or prev_vowel) else "е"
        elif low == "'": r = "ъ"
        else: r = _CYR_MAP.get(low, tok)
        if tok[0].isupper() and not (low == "'"):
            r = r.upper() if (allcaps or len(r) == 1) else r[0].upper() + r[1:]
        out.append(r)
        prev_vowel = low in ("a", "e", "i", "o", "u", "o'", "yo", "yu", "ya", "ye")
        first = False
    return "".join(out)



def uz_to_cyrillic(text: str) -> str:
    """O'zbek lotin matnini kirill yozuviga o'giradi."""
    text = _norm_apostrophe(text or "")
    return re.sub(r"[A-Za-z']+", lambda m: _cyr_word(m.group(0)), text)



def uz_to_new_alphabet(text: str) -> str:
    """Joriy lotindan yangi alifboga (o'->ö, g'->ğ, sh->ş, ch->ç)."""
    text = _norm_apostrophe(text or "")
    table = {"o'": "ö", "g'": "ğ", "sh": "ş", "ch": "ç"}

    def rp(m):
        tok = m.group(0)
        r = table[tok.lower()]
        return r.upper() if tok[0].isupper() else r
    return re.sub(r"(?i)o'|g'|sh|ch", rp, text)



def localize_slides(slides: list, lang: str) -> list:
    """Slaydlar matnini tanlangan yozuvga o'giradi (kanonik matn lotinda saqlanadi)."""
    conv = uz_to_cyrillic if lang == "uzc" else uz_to_new_alphabet if lang == "uzn" else None
    if not conv:
        return slides
    out = []
    for x in slides:
        y = dict(x)
        y["title"] = conv(x.get("title", ""))
        y["points"] = [conv(p) for p in x.get("points", [])]
        y["highlight"] = conv(x.get("highlight", ""))
        out.append(y)
    return out



def localize_text(text: str, lang: str) -> str:
    return uz_to_cyrillic(text) if lang == "uzc" else uz_to_new_alphabet(text) if lang == "uzn" else text



def resolve_language(topic, selected="auto", fallback="uz"):
    """Prefer explicit selection. Resolve common local-language topics before calling AI."""
    if selected != "auto":
        return selected
    s = _norm_apostrophe(topic or "").casefold()
    words = set(re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*", s))
    if re.search(r"[\u3040-\u30ff]", s): return "ja"
    if re.search(r"[\uac00-\ud7af]", s): return "ko"
    if re.search(r"[\u4e00-\u9fff]", s): return "zh"
    if re.search(r"[\u0900-\u097f]", s): return "hi"
    if re.search(r"[ўҳ]", s) or words & {"тарихи","асослари","ҳақида","мавзуси"}: return "uzc"
    if re.search(r"[әіңүұқөһ]", s): return "kk"
    if re.search(r"[а-яё]", s): return "ru"
    uz_markers = {"tarixi","tarix","asoslari","haqida","mavzusi","sohasi","bilimlari","rivojlanishi","ahamiyati",
                  "tizimi","boshqaruvi","boshqarish","iqtisodiyoti","o'zbekiston","yaponiya","o'rni","usullari",
                  "ta'lim","fanining","turlari","tushunchasi","jarayoni","o'zgarishi","shakllanishi"}
    if words & uz_markers or re.search(r"\b[og]'[a-z]", s):
        return "uz"
    if words & {"the","and","of","history","management","introduction","about","english","basics","development"}:
        return "en"
    # Don't guess an unrelated Latin-script language from a short/ambiguous proper name.
    if words and len(words) <= 2 and fallback in ("uz","en","ru") and not re.search(r"[^a-z0-9 '.,!?-]",s):
        return fallback
    return "auto"


def require_language(slides, lang):
    """Reject clear Azerbaijani/Turkish leakage in canonical Uzbek output."""
    if lang not in ("uz","uzc","uzn"):
        return slides
    value = " ".join(" ".join([str(s.get("title","")), *map(str,s.get("points",[])), str(s.get("highlight",""))])
                     for s in slides).casefold()
    # Azerbaijani ə is not a standard Uzbek letter; use count to tolerate a proper noun.
    foreign = len(re.findall(r"[ə]", value))
    markers = re.findall(r"\b(?:və|ilə|üçün|haqqında|dövrü|mədəniyyət|inkişaf|müasir|qədim|əsas|olaraq|tərəfindən|təşkil|həyat|olunur|edilir)\b",value)
    if foreign >= 3 or len(markers) >= 4:
        raise ValueError("AI returned the wrong language (expected Uzbek)")
    return slides
