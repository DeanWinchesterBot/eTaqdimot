"""Synthetic source responses, real indexing/PPTX. No external calls or secrets."""
import sys, tempfile, json, time, gzip
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research,search_index,public_sources,search_rank,pptx_renderer,design_studio
from pptx import Presentation

topic="Urban trees and air pollution"
one="Urban trees influence air pollution through the physical interaction of their leaves with airborne particles that travel through the surrounding city atmosphere. The surface of the foliage captures some particulate matter before rain and wind redistribute the deposited material across the ground beneath the canopy. Scientists carefully measure local conditions to distinguish changes in the concentration of airborne particles from the effect of changing weather patterns."
two="Urban trees affect air pollution in streets differently depending on the geometry of buildings and the ability of moving air to disperse pollutants away from pedestrians. A continuous canopy can modify airflow within narrow streets where tall buildings surround the roadway and change the movement of airborne contaminants. Researchers compare measurements across several sites because the specific placement of vegetation influences how comfortably the air can circulate."
wrong="Trees contribute to attractive recreation spaces when city planners establish facilities to meet the needs of families and community groups. These facilities support public events that benefit local organizations through collaboration among volunteers from the surrounding residential areas. The regional festivals take place during the warmer months when visitors enjoy spending time together in neighborhood parks."
rights="https://creativecommons.org/licenses/by-sa/4.0/"
def record(title,rev,body,caption=""):
    return ({"title":title,"url":f"https://en.wikipedia.org/wiki/Special:PermanentLink/{rev}","license":rights,"authors":"Fixture contributors","project":"en.wikipedia.org","related":[]},
            [("Overview",list(research.sentences(body)),[("Canopy.jpg",caption)] if caption else [])])
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/"idx.db"
    idx=search_index.SearchIndex(path)
    assert idx.record(record("City recreational trees",11,wrong),"en")
    assert idx.record(record("Urban trees and air pollution",12,one,"Urban trees and air pollution"),"en")
    assert idx.record(record("Duplicate page",13,one),"en")
    assert idx.record(record("Street air circulation",14,two),"en")
    ranked=idx.search(topic,"en")
    assert ranked[0]["source"]["title"]=="Urban trees and air pollution"
    assert "Duplicate page" not in [r["source"]["title"] for r in ranked]
    assert idx.image_names(topic,"en")==["Canopy.jpg"]
    assert idx.image_names("unrelated landscape","en")==[]
    # Sitemap discovers an unvisited page without a title-search API.
    seed="https://developer.mozilla.org/en-US/docs/Web"
    target=seed+"/Urban_trees_and_air_pollution"
    root_map="https://developer.mozilla.org/sitemap.xml"
    child_map="https://developer.mozilla.org/sitemap-en-us.xml"
    robots=f"User-agent: *\nDisallow: /*private*\nSitemap: {root_map}".encode()
    maps={root_map:f'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>{child_map}</loc></sitemap><sitemap><loc>https://evil.example/sitemap.xml</loc></sitemap></sitemapindex>'.encode(),
          child_map:gzip.compress(f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>{target}</loc></url><url><loc>{seed}/private</loc></url><url><loc>https://evil.example/page</loc></url></urlset>'.encode())}
    page=f'<html><main><h1>{topic}</h1><h2>Particles</h2><p>{one}</p><h2>Circulation</h2><p>{two}</p></main><footer><a href="{rights}">License</a></footer></html>'.encode()
    calls=[]
    def fetch(url,*args):
        calls.append(url)
        if url.endswith("/robots.txt"):return robots
        if url in maps:return maps[url]
        if url==target:return page
        return b""
    crawler=public_sources.SiteCrawler(fetch,idx)
    found=list(crawler.discover(topic,"en",time.monotonic()+15))
    assert found and target in calls and root_map in calls and child_map in calls
    assert not any("evil.example" in x for x in calls)
    assert idx.stats()["known_urls"]>=1
    idx.close()
    idx=search_index.SearchIndex(path)
    assert idx.frontier(topic,"en","developer.mozilla.org")[0][0]==target
    calls.clear()
    crawler=public_sources.SiteCrawler(fetch,idx)
    assert list(crawler.discover(topic,"en",time.monotonic()+8))
    assert root_map not in calls and target in calls
    assert not public_sources.sitemap_entries(gzip.compress(b"A"*2_000_001),"developer.mozilla.org")
    policy=public_sources.RobotsPolicy("User-agent: *\nDisallow: /*private*\nAllow: /en-US/docs/Web/private-public$")
    assert not policy.can_fetch("eTaqdimotBot",seed+"/private-hidden")
    assert policy.can_fetch("eTaqdimotBot",seed+"/private-public")
    assert not policy.can_fetch("eTaqdimotBot",seed+"/private-public-other")
    idx.close()
print("PASS: passage relevance, exact duplicate removal, local image lookup, compressed sitemaps, hostile URL rejection, persistent frontier, robots wildcard")
# Uzbek long-tail abstract metadata; no Wikimedia or AI necessary.
uztopic="Inson resurslarini boshqarishda texnologiya"
a="Inson resurslarini boshqarishda texnologiya tashkilot xodimlarining ish jarayonlarini tartibga solish va hujjatlarni samarali yuritish uchun qoʻllaniladi. Raqamli dasturlar yordamida rahbarlar xodimlarning ish natijalarini tahlil qiladi va maʼlumotlarni bir joyda saqlash imkoniyatiga ega boʻladi. Inson resurslarini boshqarishda texnologiya orqali ishchilar bilan bogʻliq maʼlumotlarni tezkor almashish hamda kerakli hisobotlarni tayyorlash mumkin."
b="Inson resurslarini boshqarishda texnologiya xodimlarni tanlash va yangi ish joylariga qabul qilish jarayonida turli imkoniyatlarni yaratadi. Elektron tizimlar ish beruvchiga nomzodlar haqidagi maʼlumotlarni toʻplash bilan birga ularning malakalarini oʻrganishda ham yordam beradi. Bunday vositalar orqali xodimlarning kasbiy rivojlanishi uchun oʻquv dasturlarini rejalashtirish va bajarilgan ishlarni muntazam kuzatish mumkin."
def entry(i,txt,title=uztopic):
    return {"id":str(i)*32,"bibjson":{"title":title,"abstract":txt,"author":[{"name":"Fixture Author"}]}}
def doaj_fetch(url,params,*args):
    if url.startswith("https://doaj.org/api/search/articles/"):
        return json.dumps({"results":[entry(1,a),entry(2,b),entry(3,one,"Urban trees and air pollution")]}).encode()
    return b'{}'
adapter=public_sources.DOAJ(doaj_fetch)
articles=list(adapter.discover(uztopic,"uz",time.monotonic()+10))
assert len(articles)==2 and all(x[0]["abstract_metadata"] for x in articles)
with tempfile.TemporaryDirectory() as tmp:
    idx=search_index.SearchIndex(Path(tmp)/"idx.db")
    sources=public_sources.PublicSources(doaj_fetch,idx)
    engine=research.Engine(doaj_fetch,index=idx,public_sources=sources)
    deck=engine.generate(uztopic,3,"uz",seconds=20)
    assert len(deck)==3 and all(x["source_ref"]["abstract_metadata"] for x in deck[1:])
    assert all("not full article" in research.source_notes(x) for x in deck[1:])
    assert idx.stats()["documents"]==2
    catalog=design_studio.catalog()
    renderer=pptx_renderer.Renderer(catalog,{t["id"]:t for t in catalog},catalog,build_file=None,download_image=None,remove=lambda p:None,use_images=False,max_images=0)
    output=Path(tmp)/"uz.pptx";renderer.build(deck,str(output),catalog[0]["id"],lang="uz")
    prs=Presentation(output)
    assert len(prs.slides)==3 and all("doaj.org/article/" in slide.notes_slide.notes_text_frame.text for slide in list(prs.slides)[1:])
    offline=research.Engine(lambda *a: (_ for _ in ()).throw(RuntimeError("offline")),index=idx)
    assert len(offline.generate(uztopic,3,"uz"))==3
    idx.close()
print("PASS: non-catalog Uzbek research from independent source, cross-language rejection, provenance, real editable PPTX, restart reuse")
owid="https://ourworldindata.org/urban-trees"
owid_html=f'<html><head><meta name="author" content="Example Author"/></head><main><h1>{topic}</h1><h2>Particles</h2><p>{one}</p><h2>Circulation</h2><p>{two}</p></main><footer><a rel="license" href="https://creativecommons.org/licenses/by/4.0/">CC BY</a></footer></html>'.encode()
art,_=public_sources.owid_article(owid_html,owid,"en")
assert art and art[0]["authors"]=="Example Author"
assert public_sources.owid_article(owid_html.replace(b"/by/4.0/",b"/by-nc/4.0/"),owid,"en")[0] is None
assert public_sources.owid_article(owid_html,owid,"ru")[0] is None
assert public_sources.site_url("https://ourworldindata.org/%2e%2e/private","ourworldindata.org") is None
print("PASS: OWID authors, explicit CC BY, noncommercial and invalid source refusal")
