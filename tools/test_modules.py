"""Offline direct tests: new modules do not require bot credentials or startup."""
import sys
import sqlite3
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etaqdimot import database, miniapp
from etaqdimot.text import (parse_request, uz_to_cyrillic, uz_to_new_alphabet,
    valid_language, localize_slides, clean_slides, parse_json_array, LANGS)

for request, expected in [
    ("Менежмент асослари 12 бет", ("Менежмент асослари", 12)),
    ("Make 8 slides about HRM", ("HRM", 8)),
    ("生产管理 １２页", ("生产管理", 12)),
    ("経営学 12枚", ("経営学", 12)),
    ("2026 yil iqtisodiyoti", ("2026 yil iqtisodiyoti", 10)),
    ("Menga 2 ta slayd marketing haqida", ("marketing", 3)),
    ("Marketing 999999 slides", ("Marketing", 25)),
]:
    assert parse_request(request) == expected, request
assert len(LANGS) == 18
assert valid_language("custom:ქართული") and not valid_language("custom:123")
assert uz_to_cyrillic("O‘zbekiston, shahar va g‘oya") == "Ўзбекистон, шаҳар ва ғоя"
assert uz_to_new_alphabet("O‘zbekiston, shahar va g‘oya") == "Özbekiston, şahar va ğoya"
slides = clean_slides(parse_json_array('~~~'.replace('~','`')+'json\n[{"title":"Shahar"},{"title":"G‘oya"}]\n'+'~~~'.replace('~','`')), 2)
assert localize_slides(slides, "uzc")[0]["title"] == "Шаҳар"
assert slides[0]["title"] == "Shahar"
with sqlite3.connect(":memory:") as db:
    database.ensure_schema(db)
    db.execute("INSERT INTO users(id, credits) VALUES (17, 9)")
    database.ensure_schema(db)
    assert db.execute("SELECT credits FROM users WHERE id=17").fetchone() == (9,)
assert miniapp.verify_init_data("", "test-token", {17}) is None
assert miniapp.valid_api_url("https://example.test")
print("PASS: independent imports, multilingual parsing, transliteration, schema preservation, URL validation")
