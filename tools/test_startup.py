"""Integration smoke test using the real installed dependencies; no bot or AI network calls."""
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(DB_PATH=str(Path(tmp)/'test.db'),
        BOT_TOKEN='123456789:offline_testing_token_not_real', GEMINI_API_KEY='',
        GROQ_API_KEY='',MISTRAL_API_KEY='',OPENROUTER_API_KEY='',ADMIN_IDS='17',
        MINIAPP_URL='',API_URL='',NEWS_CHANNEL='',USE_IMAGES='0',RESEARCH='0',USE_WIKI='0')
    import start
    import app
    assert len(app.language_menu.DEFAULTS)==13 and len(app.TEMPLATES)>=15
    assert app.bot is not None and callable(app.run_bot)
    names=[item['function'].__name__ for item in app.bot.message_handlers]
    assert 'handle_complaint_text' in names and 'handle_text' in names
    assert names.index('handle_complaint_text') < names.index('handle_text')
    assert app.register_user(10,'test')[0]
    # New Year bonus is limited to the three calendar days in Tashkent.
    import datetime as dt
    from unittest.mock import patch
    tz = dt.timezone(dt.timedelta(hours=5))
    start_ts = dt.datetime(2026, 12, 31, tzinfo=tz).timestamp()
    end_ts = dt.datetime(2027, 1, 3, tzinfo=tz).timestamp()
    assert app.NEW_YEAR_START == start_ts and app.NEW_YEAR_END == end_ts
    assert app.new_year_signup_bonus(11, start_ts - 1) == 0
    assert app.new_year_signup_bonus(11, start_ts) == 2
    assert app.new_year_signup_bonus(11, end_ts - 1) == 2
    assert app.new_year_signup_bonus(11, end_ts) == 0
    assert app.new_year_signup_bonus(17, start_ts) == 0
    original_bonus = app.new_year_signup_bonus
    with patch.object(app, 'new_year_signup_bonus', wraps=lambda uid: original_bonus(uid, start_ts)):
        assert app.register_user(11, 'holiday') == (True, None, app.FREE_START + 2)
        assert app.register_user(11, 'holiday') == (False, None, 0)
        assert app.get_credits(11) == app.FREE_START + 2
        assert app.register_user(12, 'referred', 11) == (True, 11, app.FREE_START + 2)
        assert app.get_credits(11) == app.FREE_START + 2 + app.REFERRAL_BONUS
    with patch.object(app, 'new_year_signup_bonus', wraps=lambda uid: original_bonus(uid, end_ts)):
        assert app.register_user(13, 'after') == (True, None, app.FREE_START)
        assert app.get_credits(12) == app.FREE_START + 2
        assert app.get_credits(13) == app.FREE_START
    did=app.save_delivery(10,10,'test',3,'','','uz',[])
    assert app.delivery_action_flags(did)==(True,True)
    assert app.reserve_delivery_action(10,10,did,'edit')
    assert not app.reserve_delivery_action(10,10,did,'edit')
    assert app.delivery_action_flags(did)==(True,False)
    # Confirm long explanatory paragraphs survive actual PPTX packaging.
    point = "Process: Workers examine production problems and record the causes before the team evaluates a practical solution and tests it on the factory floor."
    slides = [{"title":"Management","points":["Overview"]},
              {"title":"Process improvement","points":[point, point.replace("Process:", "Review:"), point.replace("Process:", "Testing:")], "highlight":"Practical improvement"}]
    out = str(Path(tmp)/"detailed.pptx")
    app.build_pptx(slides,out,template=1,lang="en")
    deck = app.Presentation(out)
    assert len(deck.slides)==2
    rendered=" ".join(shape.text for shape in deck.slides[1].shapes if shape.has_text_frame)
    assert rendered.count(point.split(": ",1)[1])==3
    # First-time ordinary users: default language and credit through a real PPTX job.
    from types import SimpleNamespace as N
    sent, statuses, deleted = [], [], []
    app.bot.send_message = lambda chat,text,**kw: N(message_id=123)
    app.bot.edit_message_text = lambda text,chat,mid,**kw: statuses.append((chat,mid,text))
    app.bot.delete_message = lambda *a,**kw: deleted.append(a)
    app.bot.send_document = lambda chat,f,**kw: sent.append((chat,f.read(),kw))
    app.slide_pool = N(submit=lambda fn,*args: fn(*args))
    app.TEMPLATES[:] = app.BUILTIN_TEMPLATES
    actual_generation = app.generate_slide_data
    app.generate_slide_data = lambda *a,**kw: slides
    assert app.register_user(101,"first")[0]
    assert app.get_lang(101) == "uz"
    assert app.get_credits(101) == app.FREE_START + app.new_year_signup_bonus(101)
    assert app.start_slide_generation(101,101,"Logistika sohasi bilimlari",2,lang=app.get_lang(101))
    assert app.get_output_format(101) == "pptx"
    assert len(sent) == 1
    assert sent[0][0] == 101 and sent[0][1].startswith(b"PK")
    assert app.get_credits(101) == app.FREE_START + app.new_year_signup_bonus(101) - 1
    assert statuses[-1][2].startswith("✅") and not deleted
    assert not app.active_users and app.jobs_waiting == app.jobs_running == 0
    assert app.register_user(102,"second")[0]
    def fake_failure(*a,**kw): raise RuntimeError("mock provider outage")
    app.generate_slide_data = fake_failure
    assert app.start_slide_generation(102,102,"Logistika sohasi bilimlari",2,lang=app.get_lang(102))
    assert app.get_credits(102) == app.FREE_START + app.new_year_signup_bonus(102)
    assert statuses[-1][2].startswith("❌") and not deleted and len(sent)==1
    assert not app.active_users and app.jobs_waiting == app.jobs_running == 0
    # Actual keyless generation and delivery path with a fake Telegram transport.
    from io import BytesIO
    from etaqdimot import research
    app.register_user(17,"admin")
    app.set_mode("test")
    os.environ["RESEARCH_ENGINE"]="1"
    os.environ["RESEARCH_AI_FALLBACK"]="0"
    app.generate_slide_data=actual_generation
    with patch.object(app.ai_service,"generate_slide_data",side_effect=AssertionError("AI must not be called")):
        assert app.start_slide_generation(17,17,"Pifagor teoremasi",6,lang="uz")
    assert len(sent)==2 and len(app.Presentation(BytesIO(sent[-1][1])).slides)==6
    assert statuses[-1][2].startswith("✅")
    with patch.object(app.ai_service,"generate_slide_data",side_effect=AssertionError("AI must not be called")):
        assert app.start_slide_generation(17,17,"Python dasturlash",6,extra="titul: TATU; e'tibor: funksiyalar; rasmsiz",lang="uz")
    assert len(sent)==3
    deck=app.Presentation(BytesIO(sent[-1][1]))
    assert len(deck.slides)==6
    cover=" ".join(s.text for s in deck.slides[0].shapes if s.has_text_frame)
    assert "TATU" in cover and "rasmsiz" not in cover
    assert any("Funksiyalar" in s.text for sl in list(deck.slides)[1:] for s in sl.shapes if s.has_text_frame)
    app.set_mode("live")
    app.register_user(104,"live_profile")
    app.set_setting(app.profiles.key(104,"name"),"Test Author")
    app.set_setting(app.profiles.key(104,"organization"),"Test University")
    identity=app.profiles.defaults(104,app.get_setting)
    before=app.get_credits(104)
    with patch.object(app.ai_service,"generate_slide_data",side_effect=AssertionError("AI must not be called in opt-in LIVE")):
        assert app.start_slide_generation(104,104,"Pifagor teoremasi",6,author=identity["name"],extra=app.profiles.pack(identity["organization"],""),lang="uz")
    assert len(sent)==4 and app.get_credits(104)==before-1
    live_deck=app.Presentation(BytesIO(sent[-1][1]))
    assert len(live_deck.slides)==6
    cover=" ".join(s.text for s in live_deck.slides[0].shapes if s.has_text_frame)
    assert "Test Author" in cover and "Test University" in cover and app.profiles.MARKER not in cover
    app.register_user(103,"third")
    def insufficient(*a,**kw): raise research.InsufficientResearch("test",3)
    app.generate_slide_data=insufficient
    before=app.get_credits(103)
    assert app.start_slide_generation(103,103,"Example",8,lang="uz")
    assert app.get_credits(103)==before and "3 ta slayd" in statuses[-1][2] and len(sent)==4
    assert not app.active_users and app.jobs_waiting==app.jobs_running==0
    # The two reported production failures must complete with every AI API disabled.
    app.generate_slide_data=actual_generation
    app.register_user(105,"keyless")
    before=app.get_credits(105)
    with patch.object(app.ai_service,"generate_slide_data",side_effect=AssertionError("No AI allowed")), patch.object(app.research_engine,"fetch",side_effect=AssertionError("No source API allowed")) as fetch:
        assert app.start_slide_generation(105,105,"Inson resurslarini boshqarishda texnologiyanin oʻrni",13,lang="uz")
        assert statuses[-1][2].startswith("✅") and len(app.Presentation(BytesIO(sent[-1][1])).slides)==13
        assert app.start_slide_generation(17,17,"Alisher navoiy asarlari",10,lang="uz")
        assert statuses[-1][2].startswith("✅") and len(app.Presentation(BytesIO(sent[-1][1])).slides)==10
        assert not fetch.called
    assert app.get_credits(105)==before-1 and len(sent)==6
    assert not app.active_users and app.jobs_waiting == app.jobs_running == 0
    app.bot.stop_bot()
    app._db.close()
print('PASS: real app startup, handler registration and SQLite without network')

# Also exercise a previously unknown topic against deterministic public-source HTTP fixtures.
import runpy
runpy.run_path(str(Path(__file__).resolve().with_name("test_universal_research.py")),run_name="__main__")
runpy.run_path(str(Path(__file__).resolve().with_name("test_focused_research.py")),run_name="__main__")
runpy.run_path(str(Path(__file__).resolve().with_name("test_own_search.py")),run_name="__main__")
runpy.run_path(str(Path(__file__).resolve().with_name("test_search_v39.py")),run_name="__main__")

runpy.run_path(str(Path(__file__).resolve().with_name("test_web_index.py")),run_name="__main__")
