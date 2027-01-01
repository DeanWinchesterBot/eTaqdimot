"""Keyless arbitrary-topic regression. Synthetic HTTP fixtures, real editable PPTX."""
import json,sys,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research,design_studio,pptx_renderer,content
from pptx import Presentation
from PIL import Image
topic="Effects of urban trees on air pollution"
assert research.query_plan(topic,"en")
assert "texnologiya" in research.topic_terms("Inson resurslarini boshqarishda texnologiyanin oʻrni","uz")
# Broad source has both unrelated and relevant sections. Only actual excerpts
# about both urban trees and air pollution may be admitted.
one="Urban trees influence air pollution through the physical interaction of their leaves with airborne particles that travel through the surrounding city atmosphere. The surface of the foliage captures some particulate matter before rain and wind redistribute the deposited material across the ground beneath the canopy. Scientists carefully measure local conditions to distinguish changes in the concentration of airborne particles from the effect of changing weather patterns."
two="Urban trees affect air pollution in streets differently depending on the geometry of buildings and the ability of moving air to disperse pollutants away from pedestrians. A continuous canopy can modify airflow within narrow streets where tall buildings surround the roadway and change the movement of airborne contaminants. Researchers compare measurements across several sites because the specific placement of vegetation influences how comfortably the air can circulate."
wrong="The local park provides recreational areas for children and families throughout the summer months when community gatherings take place in the open space. The playground facilities are inspected regularly by maintenance personnel responsible for public equipment and the cleanliness of the surrounding grounds. Visitors enjoy the seasonal festivals and participate in local sporting events organized by volunteers from nearby residential neighborhoods."
fixture=f'<section><h2>Local festivals</h2><p>{wrong}</p></section><section><h2>Air pollution particles</h2><p>{one}</p><figure><img resource="./File:City canopy.jpg" src="//upload.wikimedia.org/wikipedia/commons/a/ab/City_canopy.jpg"/><figcaption>Urban tree canopy and air pollution particles</figcaption></figure></section><section><h2>Street air circulation</h2><p>{two}</p></section>'.encode()
rights="https://creativecommons.org/licenses/by-sa/4.0/"
calls=[]
def fetch(url,params,deadline,limit):
    calls.append((url,params))
    if "/revision/" in url:
        assert url.endswith("/42/html")
        return fixture
    pages=[]
    if params.get("gsrsearch")=="urban tree":
        pages=[{"ns":0,"pageid":1,"lastrevid":42,"title":"Urban trees"},
               {"ns":0,"pageid":2,"lastrevid":99,"title":"Music festivals"}]
    return json.dumps({"query":{"rightsinfo":{"url":rights},"pages":pages}}).encode()
# function must discover arbitrary source; exact topic search always misses.
deck=research.Engine(fetch).generate(topic,3,"en")
assert deck[0]["title"]==topic and len(deck)==3 and not content.content_issues(deck)
assert all("air pollution" in " ".join(item["points"]) for item in deck[1:])
assert all(item["source_ref"]["url"].endswith("/42") for item in deck[1:])
assert "Local festivals" not in [item["title"] for item in deck]
assert any(item.get("research_image")=="City canopy.jpg" for item in deck)
assert len(calls)<=18
# Refuse broad source without evidence for the other part of the topic.
try: research.assemble(topic,3,"en",[({"title":"Urban trees","required_terms":tuple(research.topic_terms(topic,"en"))},[("Festivals",list(research.sentences(wrong)),[])])])
except research.InsufficientResearch:pass
else:raise AssertionError("Unrelated evidence admitted")
# Render using a fake image transport, with an actual raster and no AI generator.
with tempfile.TemporaryDirectory() as tmp:
    catalog=design_studio.catalog()
    image_calls=[]
    def download(task,*args,**kw):
        idx,entity,query,path=task
        image_calls.append(query)
        if not query.startswith("research-photo:"):return idx,None
        if "City canopy.jpg" not in query:return idx,None
        Image.new("RGB",(500,300),"green").save(path)
        return idx,path
    renderer=pptx_renderer.Renderer(catalog,{t["id"]:t for t in catalog},catalog,
        build_file=None,download_image=download,remove=lambda p:Path(p).unlink(missing_ok=True),
        use_images=True,max_images=3,generate_image=None)
    output=Path(tmp)/"arbitrary.pptx"
    renderer.build(deck,str(output),catalog[0]["id"],lang="en")
    prs=Presentation(output)
    assert len(prs.slides)==3 and sum(s.shape_type==13 for slide in prs.slides for s in slide.shapes)>=1
    assert all("PermanentLink/42" in s.notes_slide.notes_text_frame.text for s in list(prs.slides)[1:])
print("PASS: arbitrary topic, decomposed search, per-excerpt relevance, unrelated source rejection, documentary image, editable PPTX, zero AI")
# Non-catalog Uzbek topic: spelling and suffix normalization must work.
uz_topic="Oʻsimliklarda suvning harakati"
uz_a="Oʻsimliklarda suvning harakati ildiz tukchalari orqali boshlanadi va suv tuproqdan tomir tizimiga oʻtib hujayralarni zarur namlik bilan taʼminlaydi. Suvning harakati ildiz yuzasidagi suv miqdori hamda hujayralarning ichki sharoiti bilan bogʻliq boʻlib bu jarayon oʻsimlikning oʻsishi uchun muhimdir. Oʻsimlik tanasida suv barglarga yetib borgach bugʻlanish jarayoni davom etadi va butun tomir tizimida suv oqimi saqlanib turadi."
uz_b="Barglardagi ogʻizchalar orqali suv bugʻlanishi oʻsimlik tanasidagi suvning harakati uchun zarur boʻlgan tortish kuchining paydo boʻlishiga yordam beradi. Havoning namligi va harorati barglardan suvning bugʻlanish tezligiga taʼsir koʻrsatadi shuning uchun turli sharoitlarda oʻsimliklarning suv sarfi bir xil boʻlmaydi. Suv yetishmaganda oʻsimlik barglaridagi ogʻizchalar yopilishi mumkin va bunday holatda tomirlar orqali suvning harakati sekinlashadi hamda oʻsimlikning oʻsish surʼati oʻzgaradi."
uz_html=f'<section><h2>Ildiz orqali shimilish</h2><p>{uz_a}</p></section><section><h2>Barglarda bugʻlanish</h2><p>{uz_b}</p></section>'.encode()
def uz_fetch(url,params,deadline,limit):
    if "/revision/" in url:return uz_html
    pages=[]
    if params.get("gsrsearch")=="oʻsimlik":
        pages=[{"ns":0,"pageid":3,"lastrevid":45,"title":"Oʻsimlik"}]
    return json.dumps({"query":{"rightsinfo":{"url":rights},"pages":pages}}).encode()
uz_deck=research.Engine(uz_fetch).generate(uz_topic,3,"uz")
assert len(uz_deck)==3 and uz_deck[0]["title"]==uz_topic
assert all("suv" in " ".join(item["points"]) for item in uz_deck[1:])
print("PASS: arbitrary Uzbek inflected topic, exact subject preserved")
