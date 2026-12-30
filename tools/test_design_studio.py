"""Offline checks: native PPTX for 20 templates, long text, and identical preview geometry."""
import os, sys, tempfile, json, math
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import design_studio as ds
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(DB_PATH=str(Path(tmp)/'test.db'),BOT_TOKEN='123456789:offline_testing_token_not_real',
        GEMINI_API_KEY='',GROQ_API_KEY='',MISTRAL_API_KEY='',OPENROUTER_API_KEY='',
        ADMIN_IDS='17', MINIAPP_URL='', API_URL='', USE_IMAGES='0', RESEARCH='0', USE_WIKI='0')
    import app
    from PIL import Image
    from pptx import Presentation
    cat=ds.catalog()
    assert len(cat)==20 and len({t["cover"] for t in cat})==20 and len({t["body"] for t in cat})==20
    assert len(app.BUILTIN_TEMPLATES)==20
    assert {t['id'] for t in cat}==set(range(73,93))
    js=(Path(__file__).resolve().parents[1]/"docs/designs.js").read_text()
    browser=json.loads(js.split("window.EXTRA_DESIGNS = ",1)[1].rstrip().rstrip(";"))
    assert [t["id"] for t in browser]==[t["id"] for t in cat]
    for t,b in zip(cat,browser):
        for k in ("title","content"):
            assert json.loads(json.dumps(ds.preview_plan(t,k)))==b["preview"][k]
            im=app._thumb(t,k,420)
            assert im.size==(420,236)
        for n in range(1,6):
            for photo in (False,True):
                for op in ds.content_plan(t,"Mavzu",["Point: example"]*n,2,"Xulosa",image=photo):
                    _,x,y,w,h,*_=op
                    assert x>=-1e-6 and y>=-1e-6 and w>0 and h>0 and x+w<=ds.W+.02 and y+h<=ds.H+.02,(t["name"],op)
        for op in ds.cover_plan(t,"Mavzu","Tavsif","Muallif","Izoh"):
            _,x,y,w,h,*_=op
            assert x>=0 and y>=0 and x+w<=ds.W+.02 and y+h<=ds.H+.02,(t["name"],op)
        points=[f"Nuqta {j}: Har bir ish jarayonida sabablar, amaliy yechimlar va natijalarni batafsil tushuntirish zarur." for j in range(1,6)]
        out=Path(tmp)/f"{t['id']}.pptx"
        slides=[{"title":"Yaponiya menejmenti","points":["Kaizen va Kanban yondashuvlari"]},
                {"title":"Menejmentda takomillashtirish", "points":points[:3],"highlight":"Amaliy natija"},
                {"title":"Menejmentdagi amaliy usullar", "points":points,"highlight":"Dalil va xulosa"}]
        app.build_pptx(slides,str(out),template=t["id"],author="Test User",lang="uz")
        deck=Presentation(out)
        assert len(deck.slides)==3
        for idx in (1,2):
            actual=" ".join(sh.text for sh in deck.slides[idx].shapes if sh.has_text_frame)
            for p in slides[idx]["points"]:
                assert p.split(": ",1)[1] in actual and p.split(": ",1)[0] in actual,(t["name"],p)
        # No objects leave canvas boundaries.
        for sl in deck.slides:
            for sh in sl.shapes:
                assert sh.left>=0 and sh.top>=0 and sh.left+sh.width<=deck.slide_width+2000 and sh.top+sh.height<=deck.slide_height+2000,(t["name"],sh.name)
    if os.getenv("STUDIO_MONTAGE"):
        sheet=Image.new("RGB",(840,236*20),(235,235,235))
        for i,t in enumerate(cat):
            sheet.paste(app._thumb(t,"title",420),(0,236*i));sheet.paste(app._thumb(t,"content",420),(420,236*i))
        sheet.save(os.getenv("STUDIO_MONTAGE"))
    app.bot.stop_bot()
    app._db.close()
print("PASS: 20 distinct studio styles, 40 previews, 20 native PPTX decks with long text")
