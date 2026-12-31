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
        MINIAPP_URL='',API_URL='',USE_IMAGES='0',RESEARCH='0',USE_WIKI='0')
    import start
    import app
    assert len(app.language_menu.DEFAULTS)==13 and len(app.TEMPLATES)>=15
    assert app.bot is not None and callable(app.run_bot)
    names=[item['function'].__name__ for item in app.bot.message_handlers]
    assert 'handle_complaint_text' in names and 'handle_text' in names
    assert names.index('handle_complaint_text') < names.index('handle_text')
    assert app.register_user(10,'test')[0]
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
    app.generate_slide_data = lambda *a,**kw: slides
    assert app.register_user(101,"first")[0]
    assert app.get_lang(101) == "auto"
    assert app.get_credits(101) == app.FREE_START
    assert app.start_slide_generation(101,101,"Logistika sohasi bilimlari",2,lang=app.get_lang(101))
    assert sent[0][0] == 101 and sent[0][1].startswith(b"PK")
    assert app.get_credits(101) == app.FREE_START - 1
    assert statuses[-1][2].startswith("✅") and not deleted
    assert not app.active_users and app.jobs_waiting == app.jobs_running == 0
    assert app.register_user(102,"second")[0]
    def fake_failure(*a,**kw): raise RuntimeError("mock provider outage")
    app.generate_slide_data = fake_failure
    assert app.start_slide_generation(102,102,"Logistika sohasi bilimlari",2,lang=app.get_lang(102))
    assert app.get_credits(102) == app.FREE_START
    assert statuses[-1][2].startswith("❌") and not deleted and len(sent)==1
    assert not app.active_users and app.jobs_waiting == app.jobs_running == 0
    app.bot.stop_bot()
    app._db.close()
print('PASS: real app startup, handler registration and SQLite without network')
