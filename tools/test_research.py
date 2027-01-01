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
assert engine.generate("Solar panels",3,"en")==data and len(calls)==3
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
