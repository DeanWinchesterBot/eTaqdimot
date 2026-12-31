"""Default regional language picker and private, bounded per-user favourites."""
import json
from .text import LANGS, valid_language, language_label

DEFAULTS = ("auto","uz","uzc","uzn","ru","en","kk","kaa","ky","tg","tk","fa-af","ps")
MAX_SAVED = 10

def saved_codes(raw):
    try:
        data=json.loads(raw or "[]")
        if not isinstance(data,list):
            return []
    except (ValueError,TypeError):
        return []
    result=[]
    for code in data[:100]:
        if valid_language(code) and code not in DEFAULTS and code.casefold() not in {v.casefold() for v in result}:
            result.append(code)
    return result[:MAX_SAVED]

def remember(raw, code):
    result=saved_codes(raw)
    if valid_language(code) and code not in DEFAULTS:
        result=[v for v in result if v.casefold()!=code.casefold()]
        result.insert(0,code)
    return json.dumps(result[:MAX_SAVED],ensure_ascii=False)

def choices(raw, current):
    codes=list(DEFAULTS)+saved_codes(raw)
    if valid_language(current) and current not in codes:
        codes.append(current)
    return [[code,language_label(code)] for code in codes]
