"""Offline deterministic fixtures, resource bounds, real PPTX and resumable crawl."""
import json,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research,web_index,search_index,public_sources,corpus_crawler
from etaqdimot import design_studio,pptx_renderer
from pptx import Presentation

topic="Inson resurslarini boshqarishda texnologiya"
a="Inson resurslarini boshqarishda texnologiya tashkilot xodimlarining ish jarayonlarini tartibga solish va hujjatlarni samarali yuritish uchun qoʻllaniladi. Raqamli dasturlar yordamida rahbarlar xodimlarning ish natijalarini tahlil qiladi va maʼlumotlarni bir joyda saqlash imkoniyatiga ega boʻladi. Inson resurslarini boshqarishda texnologiya orqali ishchilar bilan bogʻliq maʼlumotlarni tezkor almashish hamda kerakli hisobotlarni tayyorlash mumkin."
b="Inson resurslarini boshqarishda texnologiya xodimlarni tanlash va yangi ish joylariga qabul qilish jarayonida turli imkoniyatlarni yaratadi. Elektron tizimlar ish beruvchiga nomzodlar haqidagi maʼlumotlarni toʻplash bilan birga ularning malakalarini oʻrganishda ham yordam beradi. Bunday vositalar orqali xodimlarning kasbiy rivojlanishi uchun oʻquv dasturlarini rejalashtirish va bajarilgan ishlarni muntazam kuzatish mumkin."
rights="https://creativecommons.org/licenses/by-sa/4.0/"
def source(title,rev,txt,other=(),language="uz"):
    host=language+".wikipedia.org"
    return ({"title":title,"url":f"https://{host}/wiki/Special:PermanentLink/{rev}","authors":"Fixture contributors","license":rights,"project":host,"related":list(other)},[("Kirish",list(research.sentences(txt)),[])])
def mk(i):
    return source("Laboratoriya jihozlari "+str(i),1000+i,
        f"Laboratoriya jarayonida o‘lchov asboblari yordamida kuzatuvlar olib boriladi va har bir natija alohida elektron jadvalga yoziladi {i}. Mutaxassis qurilmalarni taqqoslab, tajriba sharoitida tekshiruvdan o‘tkazilgan usullarning natijalarini amaliy mashg‘ulotlarda muntazam ravishda tahlil qiladi.")
with tempfile.TemporaryDirectory() as tmp:
    tmp=Path(tmp);idx=web_index.WebIndex(tmp/"corpus.sqlite3")
    assert idx.record(source(topic,1,a),"uz")
    assert idx.record(source("Xodimlar va inson resurslarini boshqarishda texnologiya",2,b,[topic]),"uz")
    assert not idx.record(source("Duplicate",3,a),"uz")
    assert not idx.record(source(topic,4,b),"uz",facet=("history",))
    # 2,000 unrelated unique pages, not merely one cached topic.
    for i in range(2000):assert idx.record(mk(i),"uz")
    started=time.monotonic()
    records=idx.search(topic,"uz")
    elapsed=time.monotonic()-started
    assert records[0]["source"]["title"]==topic and len(records)>=2
    assert idx.search(topic,"ru")==[]
    assert idx.stats()["documents"]==2002 and idx.stats()["incoming_links"]>=1
    assert idx.stats()["disk_bytes"]<web_index.MAX_DISK
    idx.close()
    idx=web_index.WebIndex(tmp/"corpus.sqlite3")
    hot=search_index.SearchIndex(tmp/"hot.sqlite3",max_documents=1)
    composite=web_index.CombinedIndex(hot,idx)
    engine=research.Engine(lambda *a: (_ for _ in ()).throw(AssertionError("network must not be used")),index=composite)
    deck=engine.generate(topic,3,"uz",seconds=10)
    assert len(deck)==3
    catalog=design_studio.catalog()
    renderer=pptx_renderer.Renderer(catalog,{t["id"]:t for t in catalog},catalog,build_file=None,download_image=None,remove=lambda p:None,use_images=False,max_images=0)
    out=tmp/"offline.pptx";renderer.build(deck,str(out),catalog[0]["id"],lang="uz")
    prs=Presentation(out)
    assert len(prs.slides)==3 and all("PermanentLink/" in slide.notes_slide.notes_text_frame.text for slide in list(prs.slides)[1:])
    print("PASS 2002-doc corpus, language separation, offline PPTX, duplicates and restart",round(elapsed,4),"s",idx.stats(),flush=True)
    composite.close()
with tempfile.TemporaryDirectory() as tmp:
    # Mock outbound network only. Page enumeration and the persistent crawl checkpoint are real.
    idx=web_index.WebIndex(Path(tmp)/"crawl.sqlite3");calls=[]
    def fetch(url,params,deadline,limit):
        calls.append((url,params))
        if url.endswith("/w/api.php"):
            pages=[{"pageid":101,"lastrevid":101,"title":topic,"ns":0},{"pageid":102,"lastrevid":102,"title":"Xodimlar va "+topic,"ns":0}]
            if params.get("gapcontinue"):pages=[{"pageid":103,"lastrevid":103,"title":"Zamonaviy "+topic,"ns":0}]
            data={"query":{"rightsinfo":{"url":rights},"pages":pages}}
            if not params.get("gapcontinue"):data["continue"]={"gapcontinue":"Z","continue":"gapcontinue||"}
            return json.dumps(data).encode()
        if "/revision/101/" in url:return ("<html><section><p>"+a+"</p></section></html>").encode()
        if "/revision/102/" in url:return ("<html><section><p>"+b+"</p></section></html>").encode()
        return ("<html><section><p>"+a.replace("tashkilot","korxona")+"</p></section></html>").encode()
    c=corpus_crawler.CorpusCrawler(idx,fetcher=fetch,sleep=lambda _:None)
    assert c.crawl("uz",max_pages=1,seconds=10)["stored"]==1
    state=idx.get_state("wiki:uz.wikipedia.org");assert len(state["pending"])==1
    idx.close();idx=web_index.WebIndex(Path(tmp)/"crawl.sqlite3")
    c=corpus_crawler.CorpusCrawler(idx,fetcher=fetch,sleep=lambda _:None)
    assert c.crawl("uz",max_pages=2,seconds=10)["stored"]==2
    assert idx.stats()["documents"]==3
    assert any(params and params.get("gapcontinue")=="Z" for _,params in calls)
    idx.close()
print("PASS resumable crawl, canonical pinned revisions and actual source license")
def hit(ident,title,description,language="uz",kind="publication"):
    return {"id":ident,"metadata":{"title":title,"description":description,"resource_type":{"type":kind},"language":language,"creators":[{"name":"Fixture Author","email":"not_saved@example.org"}]}}
def zenodo_fetch(url,params,deadline,limit):
    assert url=="https://zenodo.org/api/records"
    return json.dumps({"hits":{"hits":[hit(1,topic,a),hit(2,topic,b),hit(3,topic,a,"en"),hit(4,topic,a,kind="software")]}}).encode()
found=list(public_sources.Zenodo(zenodo_fetch).discover(topic,"uz",time.monotonic()+7))
assert len(found)==2 and all(search_index.valid_source(x[0]) for x in found)
assert all(x[0]["authors"]=="Fixture Author" and x[0]["abstract_metadata"] for x in found)
print("PASS Zenodo metadata license, topic/language match, private field omission")

def dc(ident,title,abstract,lang="uz"):
    return {"id":ident,"attributes":{"doi":ident,"types":{"resourceTypeGeneral":"JournalArticle"},"titles":[{"title":title}],"descriptions":[{"descriptionType":"Abstract","description":abstract}],"language":lang,"creators":[{"name":"Fixture Author","nameIdentifiers":[{"nameIdentifier":"private@example.org"}]}]}}
def dc_fetch(url,params,deadline,limit):
    assert url=="https://api.datacite.org/dois"
    return json.dumps({"data":[dc("10.1234/fixture.1",topic,a),dc("10.1234/fixture.2",topic,b),dc("10.1234/fixture.3",topic,a,"en")]}).encode()
articles=list(public_sources.DataCite(dc_fetch).discover(topic,"uz",time.monotonic()+8))
assert len(articles)==2 and all(search_index.valid_source(x[0]) for x in articles)
assert all(x[0]["authors"]=="Fixture Author" for x in articles)
print("PASS DataCite abstract licensing, DOI provenance, language and privacy")
