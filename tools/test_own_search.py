"""Offline transport fixtures: exercise the real crawler, index and deck generation."""
import json
import sys
import tempfile
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research, search_index, public_sources

topic="Effects of urban trees on air pollution"
one="Urban trees influence air pollution through the physical interaction of their leaves with airborne particles that travel through the surrounding city atmosphere. The surface of the foliage captures some particulate matter before rain and wind redistribute the deposited material across the ground beneath the canopy. Scientists carefully measure local conditions to distinguish changes in the concentration of airborne particles from the effect of changing weather patterns."
two="Urban trees affect air pollution in streets differently depending on the geometry of buildings and the ability of moving air to disperse pollutants away from pedestrians. A continuous canopy can modify airflow within narrow streets where tall buildings surround the roadway and change the movement of airborne contaminants. Researchers compare measurements across several sites because the specific placement of vegetation influences how comfortably the air can circulate."
wrong="The local park provides recreational areas for children and families throughout the summer months when community gatherings take place in the open space. The playground facilities are inspected regularly by maintenance personnel responsible for public equipment and the cleanliness of the surrounding grounds. Visitors enjoy the seasonal festivals and participate in local sporting events organized by volunteers from nearby residential neighborhoods."
fixture=f'<section><h2>Local festivals</h2><p>{wrong}</p></section><section><h2>Air pollution particles</h2><p>{one}</p><figure><img resource="./File:City canopy.jpg" src="//upload.wikimedia.org/wikipedia/commons/a/ab/City_canopy.jpg"/><figcaption>Urban tree canopy and air pollution particles</figcaption></figure></section><section><h2>Street air circulation</h2><p>{two}</p></section>'.encode()
rights="https://creativecommons.org/licenses/by-sa/4.0/"
calls=[]
def fetch(url,params,deadline,limit):
    calls.append((url,params))
    if "/revision/" in url:return fixture
    pages=[]
    # Exact title and ordinary title search miss; full-text search returns broad title.
    if params.get("gsrwhat")=="text":
        pages=[{"ns":0,"pageid":1,"lastrevid":42,"title":"Urban trees"}]
    return json.dumps({"query":{"rightsinfo":{"url":rights},"pages":pages}}).encode()
with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/"search.db"
    clock=[10000000]
    idx=search_index.SearchIndex(db,clock=lambda:clock[0],max_documents=2)
    eng=research.Engine(fetch,index=idx)
    deck=eng.generate(topic,3,"en")
    assert len(deck)==3 and all("air pollution" in " ".join(x["points"]) for x in deck[1:])
    assert any(x.get("research_image")=="City canopy.jpg" for x in deck)
    assert idx.stats()["documents"]==1
    assert idx.search(topic,"en") and not idx.search(topic,"ru")
    assert isinstance(idx.search('") OR * NOT title: urban','en'),list)
    idx.close()
    idx=search_index.SearchIndex(db,clock=lambda:clock[0],max_documents=2)
    offline_calls=[]
    def offline(*args):offline_calls.append(args);raise RuntimeError("offline")
    # Not exact deck cache: a new engine, changed query, no remote calls.
    warm=research.Engine(offline,index=idx).generate("Urban trees and air pollution",3,"en")
    assert len(warm)==3 and not offline_calls
    assert all("air pollution" in " ".join(x["points"]) for x in warm[1:])
    assert any(x.get("research_image")=="City canopy.jpg" for x in warm)
    # Relevant search terms do not authorize unrelated content.
    try: research.Engine(offline,index=idx).generate("Urban trees and cryptocurrency",3,"en",seconds=3)
    except research.InsufficientResearch:pass
    else:raise AssertionError("irrelevant evidence accepted")
    record=idx.search(topic,"en")[0]
    invalid={**record["source"],"license":"https://creativecommons.org/licenses/by-nc/4.0/"}
    assert not idx.record((invalid,record["blocks"]),"en")
    assert not idx.record(({**record["source"],"url":"https://evil.example/article"},record["blocks"]),"en")
    for n in range(3):
        assert idx.record(({**record["source"],"url":f"https://en.wikipedia.org/wiki/Special:PermanentLink/{50+n}"},record["blocks"]),"en")
    assert idx.stats()["documents"]==2 and idx.stats()["disk_pages"]<=2048
    clock[0]+=search_index.TTL+1
    assert not idx.search(topic,"en") and idx.stats()["documents"]==0
    idx.close()
print("PASS: full text discovery, persisted BM25 index, different query without network or AI, images retained, relevance, authorization, expiry, bounds")
# Scientific source licensing and source author preservation.
def xml(license="https://creativecommons.org/licenses/by/4.0/"):
    return f'''<article xml:lang="en" xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><article-id pub-id-type="pmc">12345</article-id>
    <title-group><article-title>Urban trees and air pollution</article-title></title-group>
    <contrib-group><contrib contrib-type="author"><name><surname>Researcher</surname><given-names>Example</given-names></name></contrib></contrib-group>
    <permissions><license xlink:href="{license}"/></permissions></article-meta></front><body>
    <sec><title>Air pollution particles</title><p>{one}</p></sec><sec><title>Air circulation</title><p>{two}</p></sec></body></article>'''.encode()
article=public_sources.article_xml(xml(),"PMC12345")
assert article and article[0]["license"].endswith("/by/4.0/") and "Researcher" in article[0]["authors"]
assert not public_sources.article_xml(xml("https://creativecommons.org/licenses/by-nc/4.0/"),"PMC12345")
assert not public_sources.article_xml(xml(),"PMC99999")
def science_fetch(url,params,*a):
    if url.endswith("/search"):return b'{"resultList":{"result":[{"pmcid":"PMC12345"}]}}'
    if url.endswith("/PMC12345/fullTextXML"):return xml()
    return b'{}'
found=list(public_sources.EuropePMC(science_fetch).discover(topic,time.monotonic()+15))
assert len(found)==1
with tempfile.TemporaryDirectory() as tmp:
    idx=search_index.SearchIndex(Path(tmp)/"index.db")
    class Science:
        def discover(self,query,lang,deadline):return iter(found)
    eng=research.Engine(lambda *args:b'{}',index=idx,public_sources=Science())
    deck=eng.generate(topic,3,"en")
    assert len(deck)==3 and all("europepmc.org" in x["source_ref"]["url"] for x in deck[1:])
    assert idx.stats()["documents"]==1
    idx.close()
print("PASS: independent scientific full text, correct license and attribution, source fallback")
# Actual link traversal: seed -> linked page, robots rejection, license rejection.
seed=public_sources.MDN+"/en-US/docs/Web"
target=seed+"/Urban_trees"
def html(title,body,license=rights):
    return f'<html><main><h1>{title}</h1>{body}</main><footer><a href="{license}">License</a></footer></html>'.encode()
seed_html=html("Web",f'<a href="{target}">Urban trees and air pollution</a>')
target_html=html("Urban trees and air pollution",f'<h2>Air pollution particles</h2><p>{one}</p><h2>Air circulation</h2><p>{two}</p>')
crawl_calls=[]
def crawl(url,*a):
    crawl_calls.append(url)
    if url.endswith("/robots.txt"):return b"User-agent: *\nDisallow: /private"
    if url==seed:return seed_html
    if url==target:return target_html
    return b""
crawler=public_sources.SiteCrawler(crawl)
discovered=list(crawler.discover(topic,"en",time.monotonic()+10))
assert any(x[0]["url"]==target for x in discovered) and target in crawl_calls
assert not public_sources.mdn_article(html("Bad",f"<p>{one}</p>","https://creativecommons.org/licenses/by-nc/4.0/"),target,"en")[0]
assert public_sources.mdn_url("https://developer.mozilla.org/en-US/docs/Web/%2e%2e/private") is None
deny_calls=[]
def deny(url,*a):deny_calls.append(url);return b"User-agent: *\nDisallow: /"
assert not list(public_sources.SiteCrawler(deny).discover(topic,"en",time.monotonic()+10))
assert len(deny_calls)==1
print("PASS: no-key website link traversal, robots exclusion, permitted licensing, URL validation")
