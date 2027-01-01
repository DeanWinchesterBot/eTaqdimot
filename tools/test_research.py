"""Offline research regressions: licenses, relevance, completeness, provenance and TEST isolation."""
import ast,json,sys,tempfile
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research,content,pptx_renderer,design_studio
from pptx import Presentation
from urllib.parse import urlsplit

# Artificial fixtures are intentionally unique and sufficient; no third-party text in test repo.
fixture = b"""<html><body><section><p>Solar panels use photovoltaic materials to transform incoming sunlight into electricity when the surface receives enough radiation during the daytime. Electric circuits collect the energy from connected panels and transport it through conductive wires to an inverter that supplies usable current. Weather conditions influence the efficiency because clouds change the amount of direct radiation reaching the individual photovoltaic cells throughout the day.</p>
<figure><a href="./File:Example.jpg"><img resource="./File:Example.jpg" src="//upload.wikimedia.org/wikipedia/commons/a/ab/Example.jpg"/></a><figcaption>Solar panels and photovoltaic cells</figcaption></figure></section>
<section><h2>Installation</h2><p>Professional installers inspect the building structure before attaching mounting brackets and verify that the roof can support the additional system weight. Orientation affects production because a properly positioned surface receives usable sunlight for a longer period across changing seasonal conditions. Maintenance technicians examine electrical connections to detect damaged cables, loose contacts and faults that could reduce performance or create hazards.</p></section>
<section><h2>References</h2><p>References are never used as substantive information, even when they contain long strings of text and bibliographic data. These are not research paragraphs and they must not become a presentation slide with an invented explanation.</p></section></body></html>"""
calls=[]
rights="https://creativecommons.org/licenses/by-sa/4.0/deed.en"
def fetch(url,params,deadline,limit):
    calls.append((url,params))
    if url.endswith("api.php"):
        return json.dumps({"query":{"rightsinfo":{"url":rights},"pages":[{"ns":0,"pageid":1,"lastrevid":42,"title":"Solar panels"}]}}).encode()
    assert url.endswith("/revision/42/html")
    return fixture
engine=research.Engine(fetch)
data=engine.generate("Solar panels",3,"en")
assert len(data)==3 and not content.content_issues(data)
assert data[1]["research_image"]=="Example.jpg"
assert data[1]["source_ref"]["url"].endswith("/42")
assert "References" not in [x["title"] for x in data]
assert len(calls)==2
assert engine.generate("Solar panels",3,"en")==data and len(calls)==2
try:engine.generate("Solar panels",10,"en",3)
except research.InsufficientResearch:pass
else:raise AssertionError("inadequate material padded")
assert not research.relevant("Amir Temur maqbarasi","Amir Temur")
assert not research.relevant("solar panels","wind turbine")
rights="https://example.com/copyright"
try:research.Engine(fetch).generate("Solar panels",3,"en",3)
except research.InsufficientResearch:pass
else:raise AssertionError("unlicensed data used")
# No live-mode behavior change.
tree=ast.parse((Path(__file__).resolve().parents[1]/"app.py").read_text())
fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="_generate_slide_data")
ns={"os":N(environ={"RESEARCH_ENGINE":"1"}),"is_closed":lambda:False,
    "ai_service":N(generate_slide_data=lambda *args:"original"),"research_engine":N(generate=lambda *args:"research"),
    "time":N(time=lambda:0),"research":research}
exec(compile(ast.Module(body=[fn],type_ignores=[]),"<test>","exec"),ns)
assert ns["_generate_slide_data"]("Solar panels",3)=="original"
ns["is_closed"]=lambda:True
assert ns["_generate_slide_data"]("Solar panels",3)=="research"
try:ns["_generate_slide_data"]("Solar panels",3,"Custom instructions")
except research.InsufficientResearch:pass
else:raise AssertionError("custom instructions silently ignored")
ns["os"].environ={"RESEARCH_ENGINE":"1","RESEARCH_AI_FALLBACK":"1"}
assert ns["_generate_slide_data"]("Solar panels",3,"Custom instructions")=="original"
ns["os"].environ={}
assert ns["_generate_slide_data"]("Solar panels",3)=="original"
# Existing editable renderer must preserve source notes, never ask FLUX to depict research-only pictures.
with tempfile.TemporaryDirectory() as tmp:
    catalog=design_studio.catalog()
    path=Path(tmp)/"out.pptx"
    r=pptx_renderer.Renderer(catalog,{t["id"]:t for t in catalog},catalog,
        build_file=None,download_image=lambda *args:(args[0][0],None),remove=lambda p:Path(p).unlink(missing_ok=True),
        use_images=True,max_images=4,generate_image=lambda *a:(_ for _ in ()).throw(AssertionError("AI image")))
    r.build(data,str(path),catalog[0]["id"],lang="en")
    prs=Presentation(path)
    assert len(prs.slides)==3
    assert "PermanentLink/42" in prs.slides[1].notes_slide.notes_text_frame.text
    assert "creativecommons.org" in prs.slides[1].notes_slide.notes_text_frame.text
print("PASS: evidence depth, exact source revision, licensing, cache, rejection, TEST-only isolation and editable PPTX provenance")

# Reject a tangential company article for a one-word educational topic.
assert not research.relevant("Logistika","Logistika menejmenti instituti")
assert research.query_variants("Logistika sohasi bilimlari","uz")[-1]=="Logistika"
assert not research.language_ok("This is a completely unrelated paragraph from an English article and it should not be accepted.", "uz")
assert research.language_ok("Fotosintez jarayonida oʻsimliklar suv va karbonat angidrid yordamida organik moddalar hosil qiladi.", "uz")
assert research._photo_match("Ulugh Beg Observatory","Museum Ulugh Beg Observatory Samarkand.jpg")
assert not research._photo_match("Ulugh Beg Observatory","Generic night sky.jpg")

# Openverse must resolve only a named Commons original and never trust an arbitrary URL.
def openverse_fixture(url,params,deadline,limit):
    return json.dumps({"results":[
        {"title":"Ulugh Beg observatory","license":"by-sa","url":"https://upload.wikimedia.org/wikipedia/commons/a/ab/Ulugh_Beg_observatory.jpg"},
        {"title":"Ulugh Beg observatory","license":"by-nc","url":"https://upload.wikimedia.org/wikipedia/commons/a/ab/Other.jpg"},
        {"title":"Ulugh Beg observatory","license":"by","url":"https://127.0.0.1/image.jpg"},
        {"title":"Random mountain","license":"by","url":"https://upload.wikimedia.org/wikipedia/commons/a/ab/Random.jpg"}
    ]}).encode()
import time
assert research.openverse_names("Ulugh Beg Observatory",time.monotonic()+5,openverse_fixture)==["Ulugh Beg observatory.jpg"]
# Real PNG fixture: SVG must be server-rasterized, never parsed as remote executable XML.
from PIL import Image
import io
buf=io.BytesIO()
Image.new("RGB",(350,350),"white").save(buf,"PNG")
raster=buf.getvalue()
calls=[]
def svg_fixture(url,params,deadline,limit):
    calls.append(url)
    if "api.php" in url:
        return json.dumps({"query":{"pages":[{"pageid":123,"title":"File:Example.svg","imageinfo":[{"mime":"image/svg+xml","width":350,
            "thumburl":"https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Example.svg/850px-Example.svg.png",
            "url":"https://upload.wikimedia.org/wikipedia/commons/a/ab/Example.svg","extmetadata":{"LicenseShortName":{"value":"CC BY-SA 4.0"},"Artist":{"value":"Example Author"}}}]}]}}).encode()
    assert url.endswith(".png")
    return raster
assert research.commons_photo("Example.svg",time.monotonic()+5,svg_fixture)
assert calls[-1].endswith(".png")

# Deterministic maths: every supported length, no network, actual diagram geometry.
from etaqdimot import research_math
def never_fetch(*args):raise AssertionError("Math should not need remote requests")
for n in range(3,11):
    d=research.Engine(never_fetch).generate("Pifagor teoremasi",n,"uz")
    assert len(d)==n and not content.content_issues(d)
    assert all(x["source_ref"]["origin"]=="computed" for x in d[1:])
with tempfile.TemporaryDirectory() as tmp:
    d=research.Engine(never_fetch).generate("Pifagor teoremasi",10,"uz")
    out=Path(tmp)/"math.pptx"
    r=pptx_renderer.Renderer(catalog,{t["id"]:t for t in catalog},catalog,build_file=None,download_image=never_fetch,
        remove=lambda p:Path(p).unlink(missing_ok=True),use_images=True,max_images=8)
    r.build(d,str(out),catalog[0]["id"])
    prs=Presentation(out)
    assert len(prs.slides)==10 and sum(s.shape_type==13 for sl in prs.slides for s in sl.shapes)>=3
    assert not research_math.render_triangle({"kind":"triangle","values":[1,2,3]},str(Path(tmp)/"bad.jpg"))
print("PASS: exact search relevance, language filter, source restrictions, verified SVG, local maths and diagrams")

# V27: cached results survive source outages without mutable cross-request state.
rights="https://creativecommons.org/licenses/by-sa/4.0/"
engine.fetch=never_fetch
copy=engine.generate("Solar panels",3,"en")
copy[1]["points"][0]="mutated"
assert engine.generate("Solar panels",3,"en")==data
assert research.query_variants("Мирзо Улуғбек","uz")[0]=="Mirzo Ulugʻbek"
assert research.query_variants("Python dasturlash","uz")[-1]=="Python (dasturlash tili)"
f=research.sections(fixture,"Introduction",("Installation",))
assert len(f)==1 and f[0][0]=="Installation"
assert not list(research.sentences("This expression has a missing bracket (and must not be shown."))
for subject in ("Fotosintez","Logistika sohasi bilimlari"):
    for n in range(3,9):
        d=research.Engine(never_fetch).generate(subject,n,"uz")
        assert len(d)==n and not content.content_issues(d)
        assert all(s["source_ref"]["origin"]=="original" for s in d[1:])
    with tempfile.TemporaryDirectory() as tmp:
        d=research.Engine(never_fetch).generate(subject,8,"uz")
        out=Path(tmp)/"study.pptx"
        r=pptx_renderer.Renderer(catalog,{t["id"]:t for t in catalog},catalog,build_file=None,download_image=never_fetch,
            remove=lambda p:Path(p).unlink(missing_ok=True),use_images=True,max_images=8)
        r.build(d,str(out),catalog[0]["id"])
        prs=Presentation(out)
        assert len(prs.slides)==8 and any(s.shape_type==13 for sl in prs.slides for s in sl.shapes)
print("PASS: exact Cyrillic queries, selected source facets, bounded cached decks, local study packs and diagrams")
