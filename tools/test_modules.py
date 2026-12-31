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
from etaqdimot import language_menu
assert len(language_menu.DEFAULTS) == 13 and set(language_menu.DEFAULTS) <= set(LANGS)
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
# Verify both browser previews match the renderer's actual scene plans.
from etaqdimot.design_studio import catalog, studio_variant, preview_plan
import json
js=(Path(__file__).resolve().parents[1]/"docs"/"studio_variants.js").read_text()
variants=json.loads(js.split("window.STUDIO_VARIANTS = ")[1].rstrip().rstrip(";"))
for t in catalog():
    for palette in (1,2):
        v=studio_variant(t["id"],palette)
        for kind in ("title","content"):
            assert variants[f"{t['id']}:{palette}"]["preview"][kind]==json.loads(json.dumps(preview_plan(v,kind)))
print("PASS: Studio variants match 80 preview layouts")
