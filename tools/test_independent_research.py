"""Regression for the actual reported HRM spelling, no-key mode, and source recovery."""
import sys,json,sqlite3,threading,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research,content,pptx_renderer,design_studio
from pptx import Presentation
from PIL import Image
calls=[]
def offline(*args,**kwargs):
    calls.append(args)
    raise AssertionError("No network allowed for local lessons")
engine=research.Engine(offline)
hr="Inson resurslarini boshqarishda texnologiyanin oʻrni"
nav="Alisher navoiy asarlari"
for topic in (hr,nav):
    for count in range(3,16):
        slides=engine.generate(topic,count,"uz")
        assert len(slides)==count and not content.content_issues(slides)
        assert all(s["source_ref"]["origin"]=="original" for s in slides[1:])
assert calls==[],calls
assert any("HRIS" in s["title"] for s in engine.generate(hr,13,"uz"))
assert any("Farhod" in s["title"] for s in engine.generate(nav,10,"uz"))
assert engine.generate(hr,13,"uzc")[0]["title"]==hr
assert engine.generate(hr,13,"uzn",extra_info="rasmsiz")[0]["research_no_images"]
# Untested topic/unsupported language is not silently substituted.
try:engine.generate("Haqiqiy mavzuga aloqasi yo‘q test",5,"uz",3)
except research.InsufficientResearch:pass
else:raise AssertionError("Invented unsupported content")
print("PASS: reported topics, counts 3–15, correct language, no network, no filler")
# Restore a verified public-source deck after process/cache restart.
para="Solar panels use photovoltaic cells to convert incoming sunlight into electricity when the cells receive sufficient radiation from the surrounding environment. Connected electrical circuits collect the energy that is produced by the photovoltaic materials and transfer it toward equipment that regulates current. Temperature and shading influence performance because each panel receives a different amount of energy during daily operation and loses some energy through heat."
para2="Installation teams inspect the structural support before attaching the equipment to the roof and choose locations that allow maintenance workers to inspect the panels safely. A suitable orientation and unobstructed sunlight can improve the amount of energy captured over the course of an ordinary day. The installation should include correctly rated electrical protection and inspection because the equipment is connected to an electrical system that requires careful maintenance."
license_url="https://creativecommons.org/licenses/by-sa/4.0/"
legacy=f'<div class="mw-parser-output"><p>{para}</p><div class="mw-heading mw-heading2"><h2>Installation</h2></div><p>{para2}</p><h2>References</h2><p>{para}</p></div>'
network=[]
def fake_fetch(url,params,deadline,limit):
    network.append((url,params))
    if url.endswith("/revision/42/html"):raise OSError("REST unavailable")
    if params.get("action")=="parse":
        assert params["oldid"]==42 and params["prop"]=="text|revid"
        return json.dumps({"parse":{"revid":42,"text":legacy}}).encode()
    return json.dumps({"query":{"rightsinfo":{"url":license_url},"pages":[{"ns":0,"pageid":1,"lastrevid":42,"title":"Solar panels"}]}}).encode()
with tempfile.TemporaryDirectory() as tmp:
    dbfile=Path(tmp)/"cache.db"
    lock=threading.Lock()
    db=sqlite3.connect(dbfile)
    cache=research.DeckCache(db,lock)
    result=research.Engine(fake_fetch,cache).generate("Solar panels",3,"en")
    assert len(result)==3 and result[1]["source_ref"]["url"].endswith("/42")
    assert result[2]["title"]=="Installation"
    assert len(network)==3
    db.close()
    db=sqlite3.connect(dbfile)
    clock=SimpleNamespace(time=lambda:__import__("time").time())
    new=research.Engine(offline,research.DeckCache(db,lock,clock))
    before=len(calls)
    assert new.generate("Solar panels",3,"en")==result and len(calls)==before
    clock.time=lambda:__import__("time").time()+8*86400
    assert new.deck_cache.get(("Solar panels",3,"en",(),False),3,"en") is None
    db.close()
    # Use the actual renderer and reopen both outputs. Network image lookup is disabled;
    # the local HR flow diagrams must still produce embedded pictures.
    catalog=design_studio.catalog()
    renderer=pptx_renderer.Renderer(catalog,{t["id"]:t for t in catalog},catalog,
        build_file=None,download_image=lambda *args:(args[0][0],None),
        remove=lambda p:Path(p).unlink(missing_ok=True),use_images=True,max_images=6,
        generate_image=None)
    for topic,count in ((hr,13),(nav,10)):
        out=Path(tmp)/("hr.pptx" if topic==hr else "nav.pptx")
        deck=engine.generate(topic,count,"uz")
        renderer.build(deck,str(out),catalog[0]["id"],lang="uz",render_meta={"topic":topic})
        file=Presentation(out)
        assert len(file.slides)==count and out.stat().st_size>10000
        for slide in list(file.slides)[1:]:
            assert "Original educational explanation" in slide.notes_slide.notes_text_frame.text
        if topic==hr:
            assert sum(1 for slide in file.slides for shape in slide.shapes if shape.shape_type==13)>=3
print("PASS: pinned Action API alternative, no reference sections, restart cache and TTL, actual 13/10-slide editable PPTX with local HR diagrams")
