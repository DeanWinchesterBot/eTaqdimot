"""Keyless, source-attributed extractive decks. No LLM, no arbitrary URL input.
Only licensed Wikimedia content is eligible; insufficient evidence is a normal failure.
"""
import json
import re
import time
import unicodedata
import threading
from collections import OrderedDict
from urllib.parse import urlencode, quote, unquote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from lxml import html
from . import wiki, content
from .text import require_language

LANG = {"uz":"uz", "uzc":"uz", "uzn":"uz", "ru":"ru", "en":"en"}
WORDS = {"uz":("Kirish", "Manba", "Manbadan olingan maʼlumotlar"),
         "ru":("Введение", "Источник", "Сведения из источников"),
         "en":("Introduction", "Source", "Source excerpts")}
ALIASES = {"amir temur maqbarasi": {"uz":"Goʻri Amir","en":"Gur-e-Amir"},
           "yaponiya tarixi": {"uz":"Yaponiya tarixi"},
           "sun iy intellekt": {"uz":"Sunʼiy intellekt"},
           "suniy intellekt": {"uz":"Sunʼiy intellekt"}}
SKIP = re.compile(r"^(?:manbalar|adabiyotlar|havolalar|yana qarang|izohlar|qarang|references|external links|see also|notes|bibliography|further reading|sources|примечания|литература|ссылки|см\. также|источники)(?:\s|$)", re.I)
STOP = set("va bilan haqida mavzusi asoslari the of and in a an for on about и в о об по".split())
# Decimal points, abbreviations and initials are protected before sentence splitting.
ABBR = re.compile(r"\b(?:[A-ZА-ЯЁ]|[IVX]+|Mr|Dr|Prof|St|etc|mas|yaʼni|mil|avv|г|им|т|д|рис)\.",re.I)
HOSTS = {f"{lang}.{project}.org" for lang in set(LANG.values()) for project in ("wikipedia","wikibooks")} | {"commons.wikimedia.org","upload.wikimedia.org","thumb.wikimedia.org"}
MAX_HTML = 1_500_000
MAX_JSON = 200_000
UA = "eTaqdimotBot/2.0 (https://t.me/eTaqdimot_bot; source-attributed education)"
class InsufficientResearch(RuntimeError): pass

def norm(s):
    s=unicodedata.normalize("NFKD",str(s).casefold())
    s="".join(c for c in s if not unicodedata.combining(c))
    s=re.sub(r"[ʻʼ’‘'`]+"," ",s)
    return " ".join(re.findall(r"[^\W_]+",s))

def terms(s):
    return {x for x in norm(s).split() if len(x)>2 and x not in STOP}

def clean(s):
    s=re.sub(r"\[(?:\d+[–,\s-]*|note\s*\d+)\]","",s,flags=re.I)
    return " ".join(s.split()).strip()

def sentences(s):
    s=clean(s)
    s=ABBR.sub(lambda m:m.group().replace(".","\uFFF0"),s)
    s=re.sub(r"(?<=\d)\.(?=\d)","\uFFF0",s)
    for x in re.split(r"(?<=[.!?])\s+(?=[«“\"'A-ZА-ЯЁʻʼ0-9])",s):
        x=x.replace("\uFFF0",".").strip()
        n=content._depth(x)
        if 12<=n<=65 and len(x)<=530 and x[-1:] in ".!?":
            yield x

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u=urlsplit(newurl)
        original=urlsplit(req.full_url).hostname
        photo_hosts={"upload.wikimedia.org","thumb.wikimedia.org"}
        if u.scheme!="https" or (u.hostname!=original and not ({u.hostname,original}<=photo_hosts)) or u.port not in (None,443) or u.username or u.password:
            raise InsufficientResearch("Unexpected source redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(url, params, deadline, limit):
    """Bounded downloads, same-origin redirects only, shared Wikimedia backoff."""
    u=urlsplit(url)
    if u.scheme!="https" or u.hostname not in HOSTS or u.username or u.password or u.port not in (None,443):
        raise InsufficientResearch("Unsupported source")
    remaining=deadline-time.monotonic()
    if remaining<1 or not wiki.gate.lock.acquire(timeout=min(2,remaining)):
        raise InsufficientResearch("Research busy")
    try:
        if wiki.gate.blocked(): raise InsufficientResearch("Wikimedia cooldown")
        if params: url+="?"+urlencode(params)
        req=Request(url,headers={"User-Agent":UA,"Accept":"application/json, text/html"})
        try:
            with build_opener(SafeRedirect()).open(req,timeout=max(1,min(6,deadline-time.monotonic()))) as r:
                data=bytearray()
                while True:
                    if time.monotonic()>=deadline: raise InsufficientResearch("Research deadline")
                    chunk=r.read(min(16384,limit+1-len(data)))
                    if not chunk: break
                    data.extend(chunk)
                    if len(data)>limit: raise InsufficientResearch("Source too large")
                return bytes(data)
        except HTTPError as e:
            if e.code==429:
                try: wait=int(e.headers.get("Retry-After","600"))
                except (ValueError,TypeError): wait=600
                wiki.gate.until=wiki.gate.clock.monotonic()+max(600,min(3600,wait))
            raise
    finally:
        wiki.gate.lock.release()

def relevant(query,title):
    q,t=terms(query),terms(title)
    return bool(q) and q<=t and len(t-q)<=3

def sections(raw, intro):
    root=html.fromstring(raw)
    # Remove navigation, citations, references and rendered templates outside prose.
    for el in root.xpath('//sup[contains(@class,"reference") or contains(@typeof,"mw:Extension/ref")] | //style | //script | //table | //nav | //ol[contains(@class,"references")]'):
        el.drop_tree()
    result=[]
    for sec in root.xpath("//section")[:90]:
        parents=sec.xpath("ancestor::section")
        if any(SKIP.match(clean(h.text_content())) for parent in parents for h in parent.xpath("./h2|./h3|./h4")): continue
        headings=sec.xpath("./h2|./h3|./h4|./h5")
        heading=clean(headings[0].text_content()) if headings else intro
        if SKIP.match(heading): continue
        paras=[clean(p.text_content()) for p in sec.xpath("./p") if len(clean(p.text_content()))>70]
        rows=[]
        for p in paras:
            rows.extend(sentences(p))
        if rows:
            # Use actual article-linked visual titles only, not an invented subject.
            images=[]
            for f in sec.xpath("./figure|./div/figure"):
                for img in f.xpath(".//img"):
                    resource=img.get("resource","")
                    # Resource namespaces are localized (Fayl:, Файл:, File:).
                    src=img.get("src","")
                    if "/wikipedia/commons/" not in src or ":" not in resource: continue
                    name=unquote(resource.split(":",1)[1]).replace("_"," ").strip()
                    caption=clean(" ".join(f.xpath("./figcaption//text()")))
                    if name and len(name)<=180 and re.search(r"\.(?:jpe?g|png)$",name,re.I):
                        images.append((name,caption[:250]))
            result.append((heading[:90],rows[:70],images[:3]))
    return result

class Engine:
    def __init__(self, fetcher=fetch):
        self.fetch=fetcher
        self.cache=OrderedDict()
        self.lock=threading.Lock()
    def _get_json(self,host,params,deadline):
        return json.loads(self.fetch(f"https://{host}/w/api.php",{"action":"query","format":"json","formatversion":2,**params},deadline,MAX_JSON))
    def _pages(self,host,query,deadline,search=False):
        params={"prop":"info|pageprops","inprop":"url","meta":"siteinfo","siprop":"rightsinfo","redirects":"1"}
        params.update({"generator":"search","gsrsearch":query,"gsrnamespace":0,"gsrlimit":5} if search else {"titles":query})
        result=self._get_json(host,params,deadline).get("query",{})
        rights=result.get("rightsinfo",{})
        license_url=rights.get("url","")
        if not re.fullmatch(r"https?://creativecommons\.org/licenses/by-sa/(?:3\.0|4\.0)/?(?:deed\.[a-zA-Z_-]+)?",license_url):
            return []
        license_url=license_url.split("deed.",1)[0]
        pages=[]
        for page in result.get("pages",[]):
            if page.get("missing") or page.get("ns")!=0 or "disambiguation" in page.get("pageprops",{}): continue
            if not page.get("title") or not page.get("pageid") or not page.get("lastrevid"): continue
            if search and not relevant(query,page["title"]): continue
            pages.append((page,license_url))
        return pages
    def _article(self,host,page,license_url,deadline,language):
        title=page["title"]
        rev=page["lastrevid"]
        key=(host,rev)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        # Fetch a pinned revision rather than attributing a potentially different version.
        path=f"https://{host}/w/rest.php/v1/revision/{int(rev)}/html"
        raw=self.fetch(path,None,deadline,MAX_HTML)
        blocks=sections(raw,WORDS[language][0])
        # The article lead image is attached to the exact title, not guessed from a query.
        lead=page.get("pageprops",{}).get("page_image_free","").replace("_"," ")
        if blocks and blocks[0][0]==WORDS[language][0] and lead and len(lead)<=180 and re.search(r"\.(?:jpe?g|png)$",lead,re.I):
            blocks[0][2].insert(0,(lead,title))
        source={"title":title,"url":f"https://{host}/wiki/Special:PermanentLink/{int(rev)}",
                "authors":f"https://{host}/w/index.php?title={quote(title.replace(' ','_'))}&action=history",
                "license":license_url,"project":host}
        article=(source,blocks)
        with self.lock:
            self.cache[key]=article
            self.cache.move_to_end(key)
            while len(self.cache)>8:self.cache.popitem(last=False)
        return article
    def generate(self, topic, count, lang, seconds=30):
        language=LANG.get(lang)
        if not language or not 3<=count<=25 or not topic.strip() or "|" in topic or len(topic)>200: raise InsufficientResearch("Unsupported language or count")
        if seconds<3:raise InsufficientResearch("Research deadline")
        deadline=time.monotonic()+min(45,seconds)
        query=ALIASES.get(norm(topic),{}).get(language,topic)
        # Direct title first, then conservative search; a second wiki project if data is sparse.
        articles=[]; seen=set()
        for project in ("wikipedia","wikibooks"):
            host=f"{language}.{project}.org"
            for search in (False,True):
                if time.monotonic()>deadline-2:break
                try: pages=self._pages(host,query,deadline,search)
                except Exception: continue
                for page,license_url in pages[:3]:
                    ident=(host,page["pageid"])
                    if ident in seen:continue
                    seen.add(ident)
                    try:
                        article=self._article(host,page,license_url,deadline,language)
                        if article[1]:articles.append(article)
                        return assemble(topic,count,language,articles)
                    except Exception:continue
            if wiki.gate.blocked():break
        raise InsufficientResearch("Not enough relevant, same-language licensed evidence")

def assemble(topic,count,language,articles):
    # Pick entire source sentences, preserving their order and factual wording.
    candidates=[]; seen=[]
    root_words={w[:5] for w in terms(topic)}
    for source,blocks in articles:
        for heading,rows,images in blocks:
            unique=[]
            for row in rows:
                signature=terms(row)
                if not signature or any(len(signature&old)/max(1,len(signature|old))>.75 for old in seen):continue
                seen.append(signature);unique.append(row)
            # Adjacent sentences from a single section. No invented headings or filler.
            for i in range(0,len(unique)-2,3):
                points=unique[i:i+3]
                if not 48<=sum(content._depth(x) for x in points)<=98:continue
                words={w[:5] for w in terms(heading+" "+" ".join(points))}
                matched=[]
                for name,caption in images:
                    caption_words={w[:5] for w in terms(caption)}
                    overlap=caption_words & words
                    if (heading==WORDS[language][0] and norm(caption)==norm(source["title"])) or (
                        len(overlap)>=2 and bool(overlap-root_words)):
                        matched.append((name,len(overlap)))
                matched.sort(key=lambda x:-x[1])
                candidates.append((source,heading,points,[n for n,_ in matched]))
    if len(candidates)<count-1: raise InsufficientResearch("Too few distinct detailed sections")
    # Disjoint chronological bins spread across the source. Alternating bins favor
    # well-matched documentary visuals, without sacrificing the depth threshold.
    slots=count-1
    indexes=[]
    selected_images=set()
    for i in range(slots):
        lo=i*len(candidates)//slots
        hi=(i+1)*len(candidates)//slots
        center=(lo+hi-1)/2
        choices=list(range(lo,hi))
        if i%2==0 and i<slots-1:
            pictured=[j for j in choices if any(n not in selected_images for n in candidates[j][3])]
            if pictured:choices=pictured
        idx=min(choices,key=lambda j:abs(j-center))
        if i==0 and candidates[0][1]==WORDS[language][0]:idx=0
        indexes.append(idx)
        selected_images.update(candidates[idx][3][:1])
    cards=[{"title":articles[0][0]["title"][:120] if language in ("ru","en") and not relevant(topic,articles[0][0]["title"]) else topic[:120],"points":[WORDS[language][2]],"highlight":"","source":"Research Engine"}]
    heading_counts={}
    used_images=set()
    selected_headings=[candidates[i][1] for i in indexes]
    for idx in indexes:
        source,heading,points,images=candidates[idx]
        heading_counts[heading]=heading_counts.get(heading,0)+1
        if selected_headings.count(heading)==1 or heading_counts[heading]==1 and heading==WORDS[language][0]:
            title=heading
        else:
            # Source-derived headline, never generic numbering or invented classification.
            phrase=" ".join(points[0].split()[:9]).rstrip(" ,;:.–-")
            title=phrase[:95].rsplit(" ",1)[0] + "…" if len(phrase)>95 else phrase+"…"
        image=next((n for n in images if n not in used_images),"")
        if image:used_images.add(image)
        cards.append({"title":title[:120],"points":points,"highlight":f"{WORDS[language][1]}: {source['title']} · CC BY-SA"[:150],
                      "source_ref":source,"image_query":"","image_entity":"",
                      "research_image":image})
    content.require_detailed(cards,count)
    require_language(cards,language)
    return cards

def source_notes(item):
    ref=item.get("source_ref")
    if not isinstance(ref,dict):return ""
    # All field values are metadata from the pinned, permitted source.
    return ("Source excerpt (selected and rearranged; CC BY-SA)\n"
            + str(ref.get("title",""))+"\n"+str(ref.get("url",""))+"\n"
            +"Contributors: "+str(ref.get("authors",""))+"\nLicense: "+str(ref.get("license","")))

def commons_photo(name, deadline, fetcher=fetch):
    """Resolve an exact article-linked file; validate reuse rights and origin before download."""
    if not name or len(name)>180 or not re.search(r"\.(?:jpe?g|png)$",name,re.I): return None
    params={"action":"query","format":"json","formatversion":2,"titles":"File:"+name,
            "prop":"imageinfo","iiprop":"url|mime|size|extmetadata","iiurlwidth":850}
    try:
        result=json.loads(fetcher("https://commons.wikimedia.org/w/api.php",params,deadline,MAX_JSON))
        pages=result.get("query",{}).get("pages",[])
        if len(pages)!=1:return None
        page=pages[0]; info=(page.get("imageinfo") or [{}])[0]
        meta=info.get("extmetadata",{})
        def value(k):
            v=str(meta.get(k,{}).get("value",""))
            try:return clean(html.fromstring("<div>"+v+"</div>").text_content())
            except (ValueError,TypeError):return ""
        license_name=value("LicenseShortName").casefold()
        if not (license_name in ("public domain","cc0","cc0 1.0") or re.fullmatch(r"cc by(?:-sa)? (?:[1234]\.0|2\.5)",license_name)):return None
        if info.get("mime") not in ("image/jpeg","image/png") or info.get("width",0)<300:return None
        url=info.get("thumburl") or info.get("url") or ""
        host=urlsplit(url).hostname
        if host not in ("upload.wikimedia.org","thumb.wikimedia.org"):return None
        raw=fetcher(url,None,deadline,4*1024*1024)
        from .resources import compact_photo
        photo=compact_photo(raw,max_side=1100)
        credit={"artist":value("Artist")[:120] or "Unknown author","license":license_name.upper(),
                "source":"https://commons.wikimedia.org/?curid="+str(page["pageid"]),
                "license_url":value("LicenseUrl")[:200],"title":page["title"][:160]}
        return photo,credit
    except Exception:return None
