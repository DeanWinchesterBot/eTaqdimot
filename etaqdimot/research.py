"""Keyless, source-attributed extractive decks. No LLM, no arbitrary URL input.
Only explicitly licensed registered sources are eligible; insufficient evidence is a normal failure.
"""
import json
import hashlib
import copy
import re
import time
import unicodedata
import threading
from collections import OrderedDict, Counter
from urllib.parse import urlencode, quote, unquote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from lxml import html
from . import research_catalog, search_index
from . import wiki, content, images as image_quality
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
HOSTS = {f"{lang}.{project}.org" for lang in set(LANG.values()) for project in ("wikipedia","wikibooks","wikiversity")} | {"commons.wikimedia.org","upload.wikimedia.org","thumb.wikimedia.org","api.openverse.org","www.wikidata.org","www.ebi.ac.uk","developer.mozilla.org","ourworldindata.org","doaj.org","zenodo.org","api.datacite.org"}
MAX_HTML = 1_500_000
MAX_JSON = 200_000
UA = "eTaqdimotBot/2.0 (https://t.me/eTaqdimot_bot; source-attributed education)"
class InsufficientResearch(RuntimeError):
    def __init__(self,message,available_count=0):
        super().__init__(message)
        self.available_count=available_count


# Independent search provider has its own cooldown, never bypass Wikimedia limits.
openverse_gate = wiki.Gate()
scientific_gate = wiki.Gate()
crawler_gate = wiki.Gate()
world_gate = wiki.Gate()
journals_gate = wiki.Gate()
zenodo_gate = wiki.Gate()
datacite_gate = wiki.Gate()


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
        malformed=(x.count("(")!=x.count(")") or x.count("[")!=x.count("]") or
                   bool(re.search(r"\b(?:quyidagicha|as follows|следующим образом)\b",x,re.I)) or
                   bool(re.search(r"\d[’ʻʼ]\d",x)))
        if not malformed and 7<=n<=65 and len(x)<=530 and x[-1:] in ".!?":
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
    gate=openverse_gate if u.hostname=="api.openverse.org" else scientific_gate if u.hostname=="www.ebi.ac.uk" else crawler_gate if u.hostname=="developer.mozilla.org" else world_gate if u.hostname=="ourworldindata.org" else journals_gate if u.hostname=="doaj.org" else zenodo_gate if u.hostname=="zenodo.org" else datacite_gate if u.hostname=="api.datacite.org" else wiki.gate
    remaining=deadline-time.monotonic()
    if remaining<1 or not gate.lock.acquire(timeout=min(2,remaining)):
        raise InsufficientResearch("Research busy")
    try:
        if gate.blocked(): raise InsufficientResearch("Source cooldown")
        if params: url+="?"+urlencode(params)
        req=Request(url,headers={"User-Agent":UA,"Accept":"application/json, text/html, application/xml"})
        try:
            with build_opener(SafeRedirect()).open(req,timeout=max(1,min(6,deadline-time.monotonic()))) as r:
                if u.hostname in ("developer.mozilla.org","ourworldindata.org") and any(v in r.headers.get("X-Robots-Tag","").casefold() for v in ("noindex","noarchive","nosnippet")):
                    raise InsufficientResearch("Indexing prohibited by source")
                data=bytearray()
                while True:
                    if time.monotonic()>=deadline: raise InsufficientResearch("Research deadline")
                    chunk=r.read(min(16384,limit+1-len(data)))
                    if not chunk: break
                    data.extend(chunk)
                    if len(data)>limit: raise InsufficientResearch("Source too large")
                return bytes(data)
        except HTTPError as e:
            if e.code==403 and u.hostname in ("doaj.org","zenodo.org","api.datacite.org"):
                gate.until=gate.clock.monotonic()+3600
                print(f"Research {u.hostname}: HTTP 403; 3600 soniya tanaffus")
            if e.code==429:
                try: wait=int(e.headers.get("Retry-After","600"))
                except (ValueError,TypeError): wait=600
                gate.until=gate.clock.monotonic()+max(600,min(86400,wait))
            raise
    finally:
        gate.lock.release()

# Preserve the intended topic facet when a standalone article is unavailable.
FACETS={
    "tarixi":("tarix","tarixi","tarixiy davrlar"),
    "geografiyasi":("geografiya","geografiyasi","tabiati","geografik oʻrni"),
    "iqtisodiyoti":("iqtisodiyot","iqtisodiyoti","xoʻjaligi"),
    "madaniyati":("madaniyat","madaniyati"),
    "hayoti":("hayoti","tarjimayi holi","biografiyasi","yoshlik yillari"),
    "ijodi":("ijodi","ijodiy faoliyati","asarlari"),
    "asarlari":("asarlari","asarlar","adabiy merosi","kitoblari","risolalari","badiiy asarlar","ilmiy asarlar"),
}
def uz_latin(value):
    table={"а":"a","б":"b","в":"v","г":"g","д":"d","е":"e","ё":"yo","ж":"j","з":"z","и":"i","й":"y","к":"k","л":"l","м":"m","н":"n","о":"o","п":"p","р":"r","с":"s","т":"t","у":"u","ф":"f","х":"x","ц":"ts","ч":"ch","ш":"sh","щ":"sh","ъ":"ʼ","ь":"","э":"e","ю":"yu","я":"ya","ў":"oʻ","қ":"q","ғ":"gʻ","ҳ":"h"}
    return "".join(table.get(c.casefold(),c).capitalize() if c.isupper() and c.casefold() in table else table.get(c.casefold(),c) for c in value)

def topic_facet(topic,language):
    if language=="uz":
        root,sep,facet=topic.rpartition(" ")
        return (root,FACETS[facet.casefold()]) if sep and root and facet.casefold() in FACETS else None
    # Other supported languages retain the same narrow subject scope.
    pattern=r"^(?:works|books|writings)\s+of\s+(.+)$" if language=="en" else r"^(?:произведения|труды|сочинения|книги)\s+(.+)$"
    match=re.match(pattern,topic,re.I)
    words=("works","books","writings","literary works","publications") if language=="en" else ("произведения","труды","сочинения","книги","научные труды")
    return (match.group(1),words) if match else None

def facet_match(heading,facet):
    h=norm(heading)
    return any(" "+norm(x)+" " in " "+h+" " for x in facet)

def query_variants(topic, language):
    topic=uz_latin(topic) if language=="uz" else topic
    if language=="uz" and re.fullmatch(r"(?:rux|ruh)shunoslik(?:ka)?\s+(?:kirish|asoslari)",topic,re.I):
        topic="Psixologiya"
    first=ALIASES.get(norm(topic),{}).get(language,topic)
    result=[first]
    # Only strip generic request suffixes; never remove an actual subject word.
    if language=="uz":
        q=re.sub(r"\s+(?:sohasi bilimlari|fani asoslari|mavzusi haqida|haqida ma[ʼʻ’']?lumot|mavzusi|haqida|asoslari)$","",first,flags=re.I).strip()
        if q and q!=first:result.append(q)
        programming=re.fullmatch(r"(Python|Java|JavaScript|PHP|Ruby|Pascal|Kotlin|Swift|Rust|Go|C\+\+|C#)\s+dasturlash(?:\s+tili)?",first,re.I)
        if programming:
            result.append(programming.group(1)+" (dasturlash tili)")
            if programming.group(1).casefold()=="python":
                result.append("Python")
    return result

# A generic, deterministic query planner. Search terms are derived from the user's
# topic, not from a list of supported subjects. Every decomposed hit must prove
# the entire topic in its own excerpt before it can become a slide.
GENERIC_WORDS=set("mavzusi mavzu haqida asoslari kirish ahamiyati roli orni o‘rni ta’siri tasiri tushunchasi xususiyatlari bo‘yicha boyicha ma’lumot malumot introduction overview importance role impact effects study analysis research basics topic the of in on for and a an to with и в на о об для роль значение влияние основы введение обзор".split())

def query_words(value,language):
    value=uz_latin(value) if language=="uz" else value
    value=re.sub(r"[ʻʼ’‘'`]", "",value.casefold())
    return re.findall(r"[^\W_]+",value)

def stem(word,language):
    if language=="uz":
        for _ in range(2):
            old=word
            for suffix in ("laridagi","larining","larida","lardagi","larini","lardan","larning","ning","dagi","nin","larni","larda","idan","iga","ida","dan","lar","ni","da","ga"):
                if word.endswith(suffix) and len(word)-len(suffix)>=4:
                    word=word[:-len(suffix)];break
            if word==old:break
    elif language=="en" and len(word)>4 and word.endswith("s") and not word.endswith("ss"):
        word=word[:-1]
    return word

def topic_terms(value,language):
    return {stem(w,language) for w in query_words(value,language) if len(w)>2 and w not in STOP and w not in GENERIC_WORDS}

def term_match(word,words,language):
    return word in words or (language in ("uz","ru") and len(word)>=6 and any(len(other)>=6 and word[:5]==other[:5] for other in words))

def covers(required,value,language):
    found=topic_terms(value,language)
    return bool(required) and all(term_match(w,found,language) for w in required)

def query_plan(topic,language):
    raw=uz_latin(topic) if language=="uz" else topic
    tokens=re.findall(r"[^\W_]+(?:[ʻʼ’‘'`][^\W_]*)*",raw)
    filtered=[x for x in tokens if topic_terms(x,language)]
    required=topic_terms(raw,language)
    if len(required)<2:return []
    # Prioritize coherent adjacent noun phrases, then smaller anchor terms.
    # Use normalized noun forms as well as originals: search is not exact-title-only.
    candidates=[]
    for width in (2,1,3):
        for i in range(len(filtered)-width+1):
            chunk=filtered[i:i+width]
            if width==len(filtered) and len(filtered)>2:continue
            # Preserve apostrophes and letters that are part of the Uzbek spelling.
            words=[stem(x.casefold(),language) for x in chunk]
            query=" ".join(words)
            anchor=topic_terms(query,language)
            if not anchor or query in candidates or norm(query)==norm(raw):continue
            candidates.append(query)
    # Limit outbound requests and favor multiword anchors over broad nouns.
    return [(q,tuple(sorted(topic_terms(q,language))),tuple(sorted(required))) for q in candidates[:8]]

def generic_evidence(source,heading,points,language):
    required=set(source.get("required_terms",()))
    if not required:return True
    return covers(required,source["title"]+" "+heading+" "+" ".join(points),language)

def cover_metadata(extra):
    """Keep personal cover text local; generation directives never appear on slides."""
    if not isinstance(extra,str):return ""
    fields=[]
    for part in re.split(r"[;\n]+",extra):
        part=part.strip()
        m=re.match(r"^(?:titul|cover|титул)\s*[:：]\s*(.+)$",part,re.I)
        if m:fields.append(m.group(1).strip())
        elif re.search(r"(?:\b\d+[ -]*guruh\b|\b(?:guruh|o.qituvchi|universitet|institut|fakultet|группа|преподаватель|университет|group|teacher|university)\s*[:：])",part,re.I) and not re.match(r"^(?:focus|e.tibor|asosiy e.tibor|diqqat|акцент)\s*:",part,re.I):
            fields.append(part)
    return "; ".join(fields)[:150]

def options(extra):
    """Small, deterministic instruction vocabulary; no pretending to interpret arbitrary prompts."""
    if not isinstance(extra,str) or len(extra)>400:
        raise InsufficientResearch("Additional instructions too long")
    focus=[]; no_images=False
    for raw in re.split(r"[;\n]+",extra):
        raw=raw.strip()
        if not raw:continue
        if cover_metadata(raw):continue
        n=norm(raw)
        if n in ("rasmsiz","rasm qo shma","without images","no images","без картинок","без изображений"):
            no_images=True;continue
        if n in ("misollar bilan","amaliy misollar","with examples","examples","с примерами"):
            focus.append("__examples__");continue
        m=re.match(r"^(?:focus|e.tibor|asosiy e.tibor|diqqat|акцент)\s*[:：]\s*(.+)$",raw,re.I)
        if m:
            parts=re.split(r"\s+(?:va|and|и)\s+|,",m.group(1),flags=re.I)
            for value in parts:
                value=value.strip()
                if not 1<=len(terms(value))<=6:raise InsufficientResearch("Invalid focus")
                focus.append(value)
            continue
        raise InsufficientResearch("Unsupported additional instruction: use e'tibor: ...; misollar bilan; rasmsiz")
    if len(focus)>3:raise InsufficientResearch("Too many focus requests")
    return tuple(dict.fromkeys(focus)),no_images

def focus_score(focus, heading, points):
    text=heading+" "+" ".join(points)
    if focus=="__examples__":
        return int(bool(re.search(r"\b(?:masalan|misol|shartli misol|for example|example|например|пример)\b",text,re.I)))
    # Require every requested keyword; light prefix match handles Uzbek suffixes.
    q=terms(focus); t=terms(text); h=terms(heading)
    def has(word,words):return word in words or len(word)>=5 and any(x[:5]==word[:5] for x in words)
    return (1+sum(has(w,h) for w in q)) if q and all(has(w,t) for w in q) else 0

def focus_indexes(candidates, focuses, slots):
    forced=set()
    for f in focuses:
        scored=[(focus_score(f,h,p),i) for i,(h,p) in enumerate(candidates)]
        score,idx=max(scored,default=(0,0))
        if not score:raise InsufficientResearch("Requested focus not found in relevant sources")
        forced.add(idx)
    if len(forced)>slots:raise InsufficientResearch("Too few slides for requested focus")
    return forced

def select_pack(deck,count,focus):
    if not focus:return deck[:count]
    rows=[(x["title"],x["points"]) for x in deck[1:]]
    picked=focus_indexes(rows,focus,count-1)
    for i in [0,len(rows)-1,*range(len(rows))]:
        if len(picked)>=count-1:break
        picked.add(i)
    result=[deck[0],*[deck[i+1] for i in sorted(picked)]]
    content.require_detailed(result,count)
    return result

def linked_titles(raw, topic):
    root=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
    scores=Counter()
    anchors=terms(topic)
    for a in root.xpath('//section//p//a[@rel="mw:WikiLink"]')[:300]:
        href=a.get("href","")
        if not href.startswith("./") or "#" in href or ":" in href:continue
        title=unquote(href[2:]).replace("_"," ").strip()
        label=clean(a.text_content())
        if not 3<=len(title)<=90 or not terms(title) or re.search(r"^\d|\byil\b",title,re.I):continue
        if not terms(label)&terms(title):continue
        # Links in real prose are evidence of relationship, not independent proof.
        if norm(title)==norm(topic):continue
        scores[title]+=1+2*len(anchors&terms(title))+(1 if len(terms(title))>=2 else 0)
    return [t for t,_ in scores.most_common(8)]

def groups(rows):
    """Consume adjacent complete sentences; count the exact displayed text."""
    i=0
    while i<len(rows):
        # 3 or 4 complete paragraphs; allow short neighboring sentences to join.
        points=[]
        j=i
        while j<len(rows) and len(points)<3:
            point=rows[j]
            j+=1
            while content._depth(content.explanation(point))<12 and j<len(rows) and len(point)+len(rows[j])<=530:
                point+=" "+rows[j];j+=1
            points.append(point)
        if len(points)==3:
            depth=sum(content._depth(content.explanation(x)) for x in points)
            if 48<=depth<=98 and all(content._depth(content.explanation(x))>=12 for x in points):
                yield points
                i=j
                continue
        i+=1

def relevant(query,title):
    q,t=terms(query),terms(title)
    return bool(q) and q<=t and (q==t if len(q)==1 else len(t-q)<=2)

def sections(raw, intro, facet=None):
    root=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
    # REST HTML uses sections; the alternative pinned Action API returns legacy
    # heading/paragraph markup. Normalize only article prose, not navigation.
    if not root.xpath("//section"):
        article=root.xpath('//*[contains(concat(" ",normalize-space(@class)," ")," mw-parser-output ")]')
        if not article:return []
        tree=html.Element("div"); stack=[(1,html.Element("section"))];tree.append(stack[0][1])
        for child in article[0]:
            heading=child if child.tag in ("h2","h3","h4","h5") else next(iter(child.xpath("./h2|./h3|./h4|./h5")),None) if child.tag=="div" else None
            if heading is not None:
                level=int(heading.tag[1])
                while len(stack)>1 and stack[-1][0]>=level:stack.pop()
                sec=html.Element("section");sec.append(copy.deepcopy(heading));stack[-1][1].append(sec);stack.append((level,sec))
            elif child.tag in ("p","figure"):stack[-1][1].append(copy.deepcopy(child))
            elif child.tag=="div":
                for fig in child.xpath("./figure|./div/figure")[:5]:stack[-1][1].append(copy.deepcopy(fig))
        root=tree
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
        if facet and not any(facet_match(h,facet) for h in [heading,*[clean(h.text_content()) for parent in parents for h in parent.xpath("./h2|./h3|./h4|./h5")]]):continue
        paras=[clean(p.text_content()) for p in sec.xpath("./p") if len(clean(p.text_content()))>70]
        rows=[]
        for p in paras:
            rows.extend(sentences(p))
        if rows:
            # Use actual article-linked visual titles only, not an invented subject.
            images=[]
            for f in sec.xpath("./figure|./div/figure"):
                for img in f.xpath(".//img"):
                    resource=img.get("resource","") or next(iter(img.xpath("ancestor::a[1]/@href")),"")
                    # Resource namespaces are localized (Fayl:, Файл:, File:).
                    src=img.get("src","")
                    if "/wikipedia/commons/" not in src or ":" not in resource: continue
                    name=unquote(resource.split(":",1)[1]).replace("_"," ").strip()
                    caption=clean(" ".join(f.xpath("./figcaption//text()")))
                    if name and len(name)<=180 and re.search(r"\.(?:jpe?g|png|svg)$",name,re.I):
                        images.append((name,caption[:250]))
            result.append((heading[:90],rows[:160],images[:3]))
    return result

WORK_MARKERS=re.compile(r"\b(?:asar\w*|kitob\w*|risola\w*|qo[ʻʼ’‘']?lyozma\w*|doston\w*|work\w*|book\w*|treatise\w*|manuscript\w*|произведени\w*|труд\w*|книг\w*|трактат\w*|сочинени\w*)\b",re.I)

def works_facet(facet):
    return bool(facet) and any(x in facet for x in ("asarlari","works","произведения"))

def work_links(raw,facet):
    if not works_facet(facet):return []
    root=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
    result=[]
    for p in root.xpath("//p")[:220]:
        body=clean(p.text_content())
        if not WORK_MARKERS.search(body):continue
        for a in p.xpath(".//a")[:30]:
            href=a.get("href","")
            if href.startswith("./"):part=href[2:]
            elif href.startswith("/wiki/"):part=href[6:]
            else:continue
            name=unquote(part).replace("_"," ").strip()
            label=clean(a.text_content())
            if not 3<=len(name)<=100 or "#" in name or ":" in name or not terms(label):continue
            italic=bool(a.xpath("ancestor::i|ancestor::em|./i|./em"))
            quoted=any(q+label+e in body for q,e in (("«","»"),("“","”"),('"','"')))
            if not (italic or quoted or WORK_MARKERS.search(label)):continue
            if not any(x[0]==name for x in result):result.append((name,label))
            if len(result)>=12:return result
    return result

def linked_works(source,heading,points,language):
    body=heading+" "+" ".join(points)
    return [name for name,label in source.get("work_links",[]) if covers(topic_terms(label,language),body,language)]

def photo_work_titles(source,heading,points,language):
    names=linked_works(source,heading,points,language)
    if works_facet(source.get("topic_scope")):
        # Explicitly named works without hyperlinks can still have their own page.
        # Require the name to appear in a sentence actually discussing a work.
        for point in points:
            if not WORK_MARKERS.search(point):continue
            for match in re.finditer(r'«([^»]{3,90})»|“([^”]{3,90})”|"([^"]{3,90})"',point):
                title=next((x.strip() for x in match.groups() if x), "")
                if len(topic_terms(title,language))>=2 and title not in names:names.append(title)
    return names[:2]

class DeckCache:
    """Bounded persistent cache for evidence-verified public-source decks.

    The key contains only a digest; identity and profile fields are never included.
    Local lessons are cheap and do not occupy disk cache space.
    """
    def __init__(self, db, lock, clock=time):
        self.db,self.lock,self.clock=db,lock,clock
        with lock,db:
            db.execute("CREATE TABLE IF NOT EXISTS research_decks_v35 (key TEXT PRIMARY KEY, expires REAL, body TEXT)")
            db.execute("DELETE FROM research_decks_v35 WHERE expires<=?",(clock.time(),))
    @staticmethod
    def key(key):
        return hashlib.sha256(json.dumps(("search-v41",key),ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
    def get(self,key,count,lang):
        with self.lock:
            row=self.db.execute("SELECT body FROM research_decks_v35 WHERE key=? AND expires>?",(self.key(key),self.clock.time())).fetchone()
        if not row:return None
        try:
            result=json.loads(row[0])
            if not isinstance(result,list) or result[0].get("source")!="Research Engine":return None
            content.require_detailed(result,count)
            require_language(result,lang)
            if not all(search_index.allowed_license(item.get("source_ref",{}).get("license","")) for item in result[1:]):return None
            return result
        except (ValueError,TypeError,IndexError,AttributeError):return None
    def put(self,key,deck):
        if not all(search_index.allowed_license(item.get("source_ref",{}).get("license","")) for item in deck[1:]):return
        body=json.dumps(deck,ensure_ascii=False,separators=(",",":"))
        if len(body.encode("utf-8"))>128*1024:return
        now=self.clock.time()
        with self.lock,self.db:
            self.db.execute("DELETE FROM research_decks_v35 WHERE expires<=?",(now,))
            self.db.execute("INSERT OR REPLACE INTO research_decks_v35 VALUES(?,?,?)",(self.key(key),now+7*86400,body))
            self.db.execute("DELETE FROM research_decks_v35 WHERE key NOT IN (SELECT key FROM research_decks_v35 ORDER BY expires DESC LIMIT 16)")

class Engine:
    def __init__(self, fetcher=fetch, deck_cache=None, index=None, public_sources=None):
        self.fetch=fetcher
        self.deck_cache=deck_cache
        self.index=index
        self.public_sources=public_sources
        self.cache=OrderedDict()
        self.cache_sizes={}
        self.page_cache=OrderedDict()
        self.decks=OrderedDict()
        self.lock=threading.Lock()
    def _get_json(self,host,params,deadline):
        return json.loads(self.fetch(f"https://{host}/w/api.php",{"action":"query","format":"json","formatversion":2,**params},deadline,MAX_JSON))
    def _pages(self,host,query,deadline,search=False,link_target="en",anchor=(),fulltext=False):
        cache_key=(host,query,search,link_target,anchor,fulltext)
        with self.lock:
            entry=self.page_cache.get(cache_key)
            if entry and time.monotonic()-entry[0]<300:
                self.page_cache.move_to_end(cache_key)
                return entry[1]
        params={"prop":"info|pageprops|langlinks|pageimages","piprop":"name","pilicense":"free","lllang":link_target,"lllimit":1,"inprop":"url","meta":"siteinfo","siprop":"rightsinfo","redirects":"1"}
        params.update({"generator":"search","gsrsearch":query,"gsrnamespace":0,"gsrlimit":5} if search else {"titles":query})
        if fulltext:params["gsrwhat"]="text"
        result=self._get_json(host,params,deadline).get("query",{})
        rights=result.get("rightsinfo",{})
        license_url=rights.get("url","")
        if not re.fullmatch(r"https?://creativecommons\.org/licenses/by-sa/(?:3\.0|4\.0)/?(?:deed\.[a-zA-Z_-]+)?",license_url):
            return []
        license_url=license_url.split("deed.",1)[0].replace("http://creativecommons.org/","https://creativecommons.org/",1)
        pages=[]
        for page in result.get("pages",[]):
            if page.get("missing") or page.get("ns")!=0 or "disambiguation" in page.get("pageprops",{}): continue
            if not page.get("title") or not page.get("pageid") or not page.get("lastrevid"): continue
            if anchor:
                if not covers(set(anchor),page["title"],host.split(".")[0]):continue
            elif search and not fulltext and not relevant(query,page["title"]): continue
            pages.append((page,license_url))
        with self.lock:
            self.page_cache[cache_key]=(time.monotonic(),pages)
            self.page_cache.move_to_end(cache_key)
            while len(self.page_cache)>24:self.page_cache.popitem(last=False)
        return pages
    def _entity_titles(self,query,language,deadline):
        if not self.index or not 2<=len(query)<=100 or wiki.gate.blocked() or time.monotonic()>deadline-4:return []
        url="https://www.wikidata.org/w/api.php"
        try:
            result=json.loads(self.fetch(url,{"action":"wbsearchentities","format":"json","language":language,"uselang":language,"search":query,"limit":5,"type":"item"},deadline,MAX_JSON))
            requested=topic_terms(query,language);ids=[]
            for item in result.get("search",[])[:5]:
                match=item.get("match",{})
                if not isinstance(match,dict) or match.get("language")!=language:continue
                text=match.get("text","")
                ident=item.get("id","")
                if not isinstance(text,str) or not isinstance(ident,str) or not re.fullmatch(r"Q[1-9][0-9]{0,14}",ident):continue
                if norm(query)!=norm(text) and topic_terms(text,language)!=requested:continue
                ids.append(ident)
            # Ambiguous aliases require discovery by ordinary text, not a guess.
            if len(set(ids))!=1:return []
            result=json.loads(self.fetch(url,{"action":"wbgetentities","format":"json","ids":ids[0],"props":"sitelinks","sitefilter":language+"wiki"},deadline,MAX_JSON))
            title=result.get("entities",{}).get(ids[0],{}).get("sitelinks",{}).get(language+"wiki",{}).get("title","")
            return [title] if isinstance(title,str) and 2<=len(title)<=180 and not any(x in title for x in "|:#") else []
        except Exception:return []
    def _article(self,host,page,license_url,deadline,language,facet=None):
        title=page["title"]
        rev=page["lastrevid"]
        key=(host,rev,facet)
        with self.lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                return self.cache[key]
        # Fetch a pinned revision rather than attributing a potentially different version.
        path=f"https://{host}/w/rest.php/v1/revision/{int(rev)}/html"
        raw=b""
        try:
            raw=self.fetch(path,None,deadline,MAX_HTML)
            blocks=sections(raw,WORDS[language][0],facet)
        except Exception:
            blocks=[]
        if not blocks and not wiki.gate.blocked() and time.monotonic()<deadline-2:
            # Same licensed, pinned revision; only alternate representation,
            # never an attempt to bypass a provider's 429.
            answer=json.loads(self.fetch(f"https://{host}/w/api.php",
                {"action":"parse","oldid":int(rev),"prop":"text|revid","format":"json","formatversion":2,"disablelimitreport":1},
                deadline,MAX_HTML))
            parsed=answer.get("parse",{})
            if parsed.get("revid")!=int(rev) or not isinstance(parsed.get("text"),str):raise InsufficientResearch("Unverified article revision")
            raw=parsed["text"].encode("utf-8")
            blocks=sections(raw,WORDS[language][0],facet)
        # The article lead image is attached to the exact title, not guessed from a query.
        lead=(page.get("pageimage") or page.get("pageprops",{}).get("page_image_free","")).replace("_"," ")
        if blocks and blocks[0][0]==WORDS[language][0] and lead and len(lead)<=180 and re.search(r"\.(?:jpe?g|png|svg)$",lead,re.I):
            blocks[0][2].insert(0,(lead,title))
        source={"title":title,"url":f"https://{host}/wiki/Special:PermanentLink/{int(rev)}",
                "authors":f"https://{host}/w/index.php?title={quote(title.replace(' ','_'))}&action=history",
                "license":license_url,"project":host,"english_title":next((x.get("title","") for x in page.get("langlinks",[]) if x.get("lang")=="en"),""),"related":linked_titles(raw,title) if not facet else [],"entity_id":page.get("pageprops",{}).get("wikibase_item",""),"lead_image":lead,"work_links":work_links(raw,facet or FACETS["asarlari"]) if raw else []}
        article=(source,blocks)
        if self.index and blocks:
            try:self.index.record(article,language,facet)
            except Exception:pass
        with self.lock:
            self.cache[key]=article
            self.cache.move_to_end(key)
            self.cache_sizes[key]=len(json.dumps(article,ensure_ascii=False).encode("utf-8"))
            while len(self.cache)>8 or sum(self.cache_sizes.values())>2*1024*1024:
                old,_=self.cache.popitem(last=False)
                self.cache_sizes.pop(old,None)
        return article
    def generate(self, topic, count, lang, seconds=30, extra_info=""):
        if not isinstance(topic,str) or type(count)!=int or not isinstance(lang,str) or not 0<seconds<=3600:
            raise InsufficientResearch("Unsupported request")
        # Exact spelling/count/language: do not return another user's differently worded deck.
        focus,no_images=options(extra_info)
        key=(topic.strip(),count,lang,focus,no_images)
        now=time.monotonic()
        with self.lock:
            cached=self.decks.get(key)
            if cached and now-cached[0]<3600:
                self.decks.move_to_end(key)
                return copy.deepcopy(cached[1])
        if self.deck_cache:
            try:cached=self.deck_cache.get(key,count,lang)
            except Exception:cached=None
            if cached:
                print("Research: verified disk cache hit")
                return cached
        deck=self._generate(topic,count,lang,seconds,focus)
        if no_images:deck[0]["research_no_images"]=True
        if self.deck_cache:
            try:self.deck_cache.put(key,deck)
            except Exception:pass  # a valid deck should still be delivered
        with self.lock:
            self.decks[key]=(now,copy.deepcopy(deck),len(json.dumps(deck,ensure_ascii=False).encode("utf-8")))
            self.decks.move_to_end(key)
            while len(self.decks)>12 or sum(v[2] for v in self.decks.values())>1024*1024:self.decks.popitem(last=False)
        return deck

    def _generate(self, topic, count, lang, seconds=30, focus=()):
        language=LANG.get(lang)
        if not language or not 3<=count<=25 or not topic.strip() or "|" in topic or len(topic)>200: raise InsufficientResearch("Unsupported language or count")
        if seconds<3:raise InsufficientResearch("Research deadline")
        deadline=time.monotonic()+min(45,seconds)
        queries=query_variants(topic,language)
        # Exact, narrow mathematical topic: fully deterministic, derived examples.
        # This is educational material, not a claim that it was scraped from a page.
        if language=="uz" and norm(queries[-1])=="pifagor teoremasi" and count<=10:
            from .research_math import pythagoras
            deck=pythagoras(uz_latin(topic),10 if focus else count)
            if focus:deck=select_pack(deck,count,focus)
            require_language(deck,language)
            return deck
        # Reviewed original explanatory packs only for exact, known topics.
        study_key=norm(queries[-1])
        local_key=research_catalog.lookup(study_key) if language=="uz" else None
        if local_key and count<=len(research_catalog.PACKS[local_key])+1:
            from .research_study import build
            deck=build(uz_latin(topic),len(research_catalog.PACKS[local_key])+1 if focus else count,local_key)
            if focus:deck=select_pack(deck,count,focus)
            if deck:
                require_language(deck,language)
                return deck
        if language=="uz" and study_key in ("fotosintez","logistika","logistika sohasi bilimlari","python") and count<=(10 if study_key=="python" else 8):
            from .research_study import build
            deck=build(uz_latin(topic),(10 if study_key=="python" else 8) if focus else count,study_key if study_key in ("fotosintez","python") else "logistika")
            if focus:deck=select_pack(deck,count,focus)
            if deck:
                require_language(deck,language)
                return deck
        articles=[]; seen=set()
        scope=topic_facet(queries[-1],language)
        public_enabled=bool(self.public_sources and language in ("en","ru","uz"))
        wiki_deadline=deadline-18 if public_enabled and seconds>=30 else (deadline-12 if public_enabled and seconds>=24 else deadline)
        public_tried=False
        projects=("wikipedia","wikibooks","wikiversity") if language!="uz" or self.index else ("wikipedia","wikibooks")
        def collect(host,query,search=False,related=False,facet=None,linked=False,anchor=(),required=(),work=False,fulltext=False):
            if time.monotonic()>wiki_deadline-2 or wiki.gate.blocked():return
            try: pages=self._pages(host,query,wiki_deadline,search,anchor=anchor,fulltext=fulltext)
            except Exception:return
            for page,license_url in pages[:3]:
                if scope and not work:
                    # A redirect from "X works" to X is NOT a standalone works article.
                    direct_work_title=covers(topic_terms(scope[0],language),page["title"],language) and facet_match(page["title"],scope[1])
                    facet=None if direct_work_title else scope[1]
                    if not covers(topic_terms(scope[0],language),page["title"],language):continue
                if work and norm(page["title"])!=norm(query):continue
                ident=(host,page["pageid"],facet,required,work)
                if ident in seen:continue
                seen.add(ident)
                try:
                    article=self._article(host,page,license_url,wiki_deadline,language,facet)
                    if article[1]:
                        if related: article=({**article[0],"context_source":True},article[1])
                        if scope and not work: article=({**article[0],"topic_scope":scope[1],"work_links":article[0].get("work_links") or []},article[1])
                        if work: article=({**article[0],"verified_work":True},article[1])
                        if linked: article=({**article[0],"linked_title":True},article[1])
                        if required and not scope: article=({**article[0],"required_terms":required},article[1])
                        if not scope and not work and not related and not linked and not relevant(query,page["title"]) and not required and norm(query)!=norm(page["title"]):
                            article=({**article[0],"required_terms":tuple(sorted(topic_terms(query,language)))},article[1])
                        articles.append(article)
                except Exception:continue
        capacity=0
        def ready():
            nonlocal capacity
            if not articles:return None
            try:return assemble(topic,count,language,articles,focus)
            except InsufficientResearch as e:
                capacity=max(capacity,e.available_count)
                return None
            except ValueError:return None
        if self.index:
            # Search own corpus before sending queries to any remote provider. Reapply
            # the original topic scope; never trust a previous query's selection.
            try:records=self.index.search(queries[-1],language)
            except Exception:records=[]
            for record in records:
                source,blocks=record["source"],record["blocks"]
                old_scope=tuple(record.get("facet",[]))
                if scope:
                    if not covers(topic_terms(scope[0],language),source["title"],language):continue
                    if old_scope!=scope[1] and not facet_match(source["title"],scope[1]):
                        blocks=[b for b in blocks if facet_match(b[0],scope[1])]
                    source={**source,"topic_scope":scope[1]}
                else:
                    # Previously narrow article sections cannot substitute for a general theme.
                    if old_scope:continue
                    if not relevant(queries[-1],source["title"]):
                        source={**source,"required_terms":tuple(sorted(topic_terms(queries[-1],language)))}
                if blocks:articles.append((source,blocks))
            deck=ready()
            if deck:
                print(f"Own Search: local index hit ({len(records)} sources)")
                return deck
        # Reuse indexed work pages referenced by the primary subject, without
        # introducing unrelated biographical passages or unverified title guesses.
        if scope and works_facet(scope[1]) and self.index and articles:
            verified_links=[]
            for source,blocks in articles[:4]:
                for title,label in source.get("work_links",[])[:8]:
                    if any(covers(topic_terms(label,language),heading+" "+" ".join(rows),language) for heading,rows,_ in blocks):
                        if title not in verified_links:verified_links.append(title)
            urls={src["url"] for src,_ in articles}
            for title in verified_links[:6]:
                try:linked_records=self.index.search(title,language,limit=3)
                except Exception:continue
                for rec in linked_records:
                    source,blocks=rec["source"],rec["blocks"]
                    if rec.get("facet") or source["url"] in urls or norm(source["title"])!=norm(title):continue
                    urls.add(source["url"]);articles.append(({**source,"verified_work":True},blocks))
            deck=ready()
            if deck:return deck
        expanded=set()
        def expand_primary(limit):
            if not articles:return None
            primary=articles[0][0]
            if scope:
                if not works_facet(scope[1]):return None
                for title,_ in primary.get("work_links",[])[:limit]:
                    if title in expanded or time.monotonic()>deadline-3:continue
                    # Only expand links which actually occur in a selected work section.
                    if not any(covers(topic_terms(label,language),heading+" "+" ".join(rows),language) for name,label in primary.get("work_links",[]) if name==title for heading,rows,_ in articles[0][1]):continue
                    expanded.add(title);collect(primary["project"],title,work=True)
                    deck=ready()
                    if deck:return deck
                return None
            if primary.get("required_terms") or primary.get("project") not in HOSTS:return None
            for title in primary.get("related",[])[:limit]:
                if title in expanded or time.monotonic()>deadline-3:continue
                expanded.add(title)
                collect(primary["project"],title,related=True,required=tuple(sorted(topic_terms(queries[-1],language))) if self.index else ())
                deck=ready()
                if deck:return deck
            return None
        def discover_public(source_deadline=None):
            nonlocal public_tried
            source_deadline=min(deadline,source_deadline or deadline)
            if public_tried or not public_enabled or time.monotonic()>source_deadline-3:return None
            public_tried=True
            for article in self.public_sources.discover(queries[-1],language,source_deadline):
                if self.index:
                    try:self.index.record(article,language)
                    except Exception:pass
                source,blocks=article
                if scope:
                    if not covers(topic_terms(scope[0],language),source["title"],language):continue
                    if not facet_match(source["title"],scope[1]):
                        blocks=[b for b in blocks if facet_match(b[0],scope[1])]
                    source={**source,"topic_scope":scope[1]}
                else:
                    source={**source,"required_terms":tuple(sorted(topic_terms(queries[-1],language)))}
                if not blocks:continue
                articles.append((source,blocks))
                deck=ready()
                if deck:
                    print("Own Search: independent public-source crawler")
                    return deck
            return None
        # Long-tail Uzbek questions are often indexed in scholarly repositories
        # rather than as an exact encyclopaedia article. Try the independent
        # metadata search first so the bot does not spend 25 seconds walking
        # unrelated Wikipedia results. Keep the full remaining time for Wiki.
        if public_enabled and language=="uz" and not scope and len(topic_terms(queries[-1],language))>=4 and seconds>=16 and not wiki.gate.blocked():
            deck=discover_public(time.monotonic()+min(14,seconds*.45))
            if deck:return deck
            wiki_deadline=deadline
        if wiki.gate.blocked():
            deck=discover_public()
            if deck:return deck
        for project in projects:
            host=f"{language}.{project}.org"
            for query in queries:
                for search in (False,True):
                    collect(host,query,search)
                    deck=ready()
                    if deck:return deck
            if self.index and not scope and time.monotonic()>wiki_deadline-2:
                pass  # reserve time for the independent corpus
            elif self.index and not scope:
                required=tuple(sorted(topic_terms(queries[-1],language)))
                if required:
                    # Same official API, but title no longer has to equal the question.
                    # Actual text is checked per slide, not accepted because search ranked it.
                    collect(host,queries[-1],search=True,fulltext=True,required=required)
                    deck=ready()
                    if deck:return deck
                    variants=query_plan(queries[-1],language)
                    if variants:
                        collect(host,variants[0][0],search=True,fulltext=True,required=required)
                        deck=ready()
                        if deck:return deck
            if project=="wikipedia":
                # Exact same-language entity aliases, never cross-language text or a guessed name.
                if self.index and not articles and time.monotonic()<wiki_deadline-6:
                    for title in self._entity_titles(scope[0] if scope else queries[-1],language,wiki_deadline):
                        collect(host,title,linked=True)
                        deck=ready()
                        if deck:return deck
                facet=topic_facet(queries[-1],language)
                if facet:
                    collect(host,facet[0],facet=facet[1])
                    deck=ready()
                    if deck:return deck
                # For arbitrary long topics, query title anchors first and then
                # check the complete topic against each individual text group.
                for query,anchor,required in ([] if scope else query_plan(queries[-1],language)):
                    if time.monotonic()>deadline-3 or wiki.gate.blocked():break
                    collect(host,query,search=True,anchor=anchor,required=required)
                    deck=ready()
                    if deck:return deck
                # Try directly linked context while time remains, before slower secondary projects.
                deck=expand_primary(2)
                if deck:return deck
                # Exact cross-language links, not machine translations or foreign text.
                if not articles and time.monotonic()<wiki_deadline-5:
                    for foreign in ("en","ru","uz"):
                        if foreign==language or time.monotonic()>wiki_deadline-5:continue
                        try:
                            links=self._pages(f"{foreign}.wikipedia.org",queries[-1],wiki_deadline,link_target=language)
                            for page,_ in links[:1]:
                                target=next((l.get("title") for l in page.get("langlinks",[]) if l.get("lang")==language and isinstance(l.get("title"),str)),None)
                                if target and len(target)<=180 and "|" not in target:
                                    collect(host,target,linked=True)
                                    deck=ready()
                                    if deck:return deck
                        except Exception:continue
            if project!="wikipedia":
                if scope:collect(host,scope[0],facet=scope[1])
                deck=ready()
                if deck:return deck
                for query,anchor,required in ([] if scope else query_plan(queries[-1],language)[:3]):
                    collect(host,query,search=True,anchor=anchor,required=required)
                    deck=ready()
                    if deck:return deck
            if wiki.gate.blocked() or time.monotonic()>wiki_deadline-2:break
        deck=discover_public()
        if deck:return deck
        # Related source expansion only from links in a directly relevant article.
        # Keep at least half of content in primary sources; no unrelated filler.
        deck=expand_primary(4)
        if deck:return deck
        # Only advertise a smaller count after it independently passes the exact validator.
        if capacity>=3:
            for n in range(min(count-1,capacity),2,-1):
                try:assemble(topic,n,language,articles,focus)
                except (InsufficientResearch,ValueError):continue
                raise InsufficientResearch("Not enough relevant, same-language licensed evidence",n)
        print(f"Research manbalar: {len(articles)} maqola; tekshirilgan sig‘im: {capacity}; Wikimedia cooldown={wiki.gate.blocked()}")
        raise InsufficientResearch("Not enough relevant, same-language licensed evidence")


def language_ok(text,language):
    words=re.findall(r"[^\W\d_]+",text.casefold())
    if not words:return False
    letters=[c for c in text if c.isalpha()]
    cyr=sum("CYRILLIC" in unicodedata.name(c,"") for c in letters)
    if language=="ru":return cyr>=len(letters)*.48
    if cyr>len(letters)*.28:return False
    if language=="uz":
        english=sum(w in {"the","and","of","with","that","from","is","are","was","were","for","in","to","by","as","has","have","an","this","it","not","be","a","should","will"} for w in words)
        uzbek=sum(w in {"va","ham","uchun","bilan","bu","esa","orqali","yoki","boʻlgan","edi","bir","shuningdek"} or w.endswith(("ning","lar","lari","dan","dagi","gan","ishi")) for w in words)
        foreign=sum(w in {"və","ilə","üçün","haqqında","dövrü","mədəniyyət","inkişaf","müasir","qədim","əsas","olaraq","tərəfindən","təşkil","həyat","olunur","edilir"} for w in words)
        if (english>=4 and uzbek<2) or foreign>=2 or text.casefold().count("ə")>=3:return False
    elif language=="en":
        uz=sum(w in {"va","uchun","bilan","orqali","mazkur","hamda","shuningdek"} for w in words)
        en=sum(w in {"the","and","of","with","that","from","is","are","was","were","for","in","to","by","as","has","have","an","this","it"} for w in words)
        if uz>=3 and en<2:return False
    return True

def license_label(url):
    if "/publicdomain/zero/" in url:return "CC0"
    if "/licenses/by-sa/" in url:return "CC BY-SA"
    if "/licenses/by/" in url:return "CC BY"
    return "Source license"

def assemble(topic,count,language,articles,focus=()):
    # Pick entire source sentences, preserving their order and factual wording.
    candidates=[]; seen=[]
    root_words={w[:5] for w in terms(topic)}
    for source,blocks in articles:
        for heading,rows,images in blocks:
            unique=[]
            for row in rows:
                if not language_ok(row,language):continue
                signature=terms(row)
                if not signature or any(len(signature&old)/max(1,len(signature|old))>.75 for old in seen):continue
                unique.append(row)
            # Adjacent sentences from a single section. No invented headings or filler.
            for points in groups(unique):
                if not generic_evidence(source,heading,points,language):continue
                if works_facet(source.get("topic_scope")) and not source.get("verified_work"):
                    if facet_match(heading,("hayoti","tarjimayi holi","yoshlik yillari","bolaligi","biography","early life","childhood","биография","детство")):continue
                    named=linked_works(source,heading,points,language)
                    if not named and not WORK_MARKERS.search(" ".join(points)):continue
                signatures=[terms(point) for point in points]
                if any(any(len(signature&old)/max(1,len(signature|old))>.75 for old in seen+signatures[:i]) for i,signature in enumerate(signatures)):continue
                seen.extend(signatures)
                words={w[:5] for w in terms(heading+" "+" ".join(points))}
                matched=[]
                for name,caption in images:
                    caption_words={w[:5] for w in terms(caption)}
                    overlap=caption_words & words
                    if (heading==WORDS[language][0] and norm(caption)==norm(source["title"])) or (
                        len(overlap)>=2 and bool(overlap-root_words)) or (
                        len(root_words)>=2 and root_words<=caption_words and len(caption_words-root_words)>=1):
                        matched.append((name,len(overlap)))
                matched.sort(key=lambda x:-x[1])
                candidates.append((source,heading,points,[n for n,_ in matched]))
    # Related pages are clearly labeled and cannot dominate the deck.
    primary=[c for c in candidates if not c[0].get("context_source")]
    related=[c for c in candidates if c[0].get("context_source")]
    if len(primary)<(count-1+1)//2:raise InsufficientResearch("Too little primary topic evidence",min(25,1+len(primary)+min(len(primary),len(related))))
    allowed=max(0,count-1-len(primary))
    candidates=primary+related[:allowed]
    if len(candidates)<count-1: raise InsufficientResearch("Too few distinct detailed sections",len(candidates)+1)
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
    if focus:
        forced=focus_indexes([(c[1],c[2]) for c in candidates],focus,slots)
        for idx in indexes:
            if len(forced)>=slots:break
            forced.add(idx)
        indexes=sorted(forced)
    cover_source=primary[0][0]
    cover_title=cover_source["title"][:120] if not cover_source.get("required_terms") and (cover_source.get("linked_title") or language in ("ru","en") and not relevant(topic,cover_source["title"])) else topic[:120]
    cards=[{"title":cover_title,"points":[WORDS[language][2]],"highlight":"","source":"Research Engine"}]
    if not cover_source.get("required_terms"):
        lead=cover_source.get("lead_image","")
        if lead and re.search(r"\.(?:jpe?g|png|svg)$",lead,re.I):cards[0]["research_image"]=lead
        cover=next((c for c in primary if c[0]["url"]==cover_source["url"] and c[1]==WORDS[language][0] and c[3]),None)
        if cover and not cards[0].get("research_image") and not any(cover[3][0] in candidates[i][3] for i in indexes):cards[0]["research_image"]=cover[3][0]
        cards[0]["research_entity_id"]=cover_source.get("entity_id","")
        cards[0]["research_query"]=(cover_source.get("english_title") or cover_source["title"])[:100]
    else:
        cards[0]["research_query"]=topic[:100]
    heading_counts={}
    used_images={cards[0]["research_image"]} if cards[0].get("research_image") else set()
    selected_headings=[candidates[i][1] for i in indexes]
    for idx in indexes:
        source,heading,points,images=candidates[idx]
        heading_counts[heading]=heading_counts.get(heading,0)+1
        if (source.get("context_source") or source.get("verified_work")) and heading==WORDS[language][0]:
            title=source["title"]
        elif selected_headings.count(heading)==1 or heading_counts[heading]==1 and heading==WORDS[language][0]:
            title=heading
        else:
            # Source-derived headline, never generic numbering or invented classification.
            phrase=" ".join(points[0].split()[:9]).rstrip(" ,;:.–-")
            title=phrase[:95].rsplit(" ",1)[0] + "…" if len(phrase)>95 else phrase+"…"
        image=next((n for n in images if n not in used_images),"")
        if not image and source.get("verified_work"):
            lead=source.get("lead_image","")
            if lead and lead not in used_images:image=lead
        if image:used_images.add(image)
        cards.append({"title":title[:120],"points":points,"highlight":f"{WORDS[language][1]}: {source['title']} · {license_label(source['license'])}"[:150],
                      "source_ref":{k:v for k,v in source.items() if k not in ("related","english_title","work_links","lead_image")},"image_query":"","image_entity":"",
                      "research_image":image,
                      "research_images":[n for n in images if n!=image][:2],
                      "research_query":photo_query(source,heading,language,points,first=idx==indexes[0]),
                      "research_lookup":photo_work_titles(source,heading,points,language),
                      "research_lookup_lang":language,
                      "research_entity_id":source.get("entity_id","") if heading==WORDS[language][0] and idx==indexes[0] else ""})
    content.require_detailed(cards,count)
    require_language(cards,language)
    return cards

def photo_query(source,heading,language,points,first=False):
    title=source["title"]
    if source.get("verified_work"):return (source.get("english_title") or title)[:100]
    if works_facet(source.get("topic_scope")):
        names=photo_work_titles(source,heading,points,language)
        return names[0][:100] if names else ""
    if heading==WORDS[language][0]:
        if first:return (source.get("english_title") or title)[:100]
        # Subsequent introductory extracts must name a specific concept in the text.
        body=terms(" ".join(points))
        for link in source.get("related",[]):
            if terms(link) and terms(link)<=body:
                return (title+" "+link)[:100]
        return ""
    # A vague heading (e.g. History) alone would otherwise match unrelated images.
    if len(terms(heading))<2:
        body=terms(" ".join(points))
        for link in source.get("related",[]):
            if len(terms(link))>=2 and terms(link)<=body:return (title+" "+link)[:100]
        return ""
    return (title+" "+heading)[:100]

def source_notes(item):
    ref=item.get("source_ref")
    if not isinstance(ref,dict):return ""
    if ref.get("origin")=="original":
        return ("Original educational explanation; background reference (not copied text): "+str(ref.get("url","")))
    if ref.get("origin")=="computed":
        return ("Original educational explanation and mathematical derivation. Related reading (not a quoted source): "+str(ref.get("url","")))
    # All field values are metadata from the pinned, permitted source.
    return (("Research abstract metadata (not full article; CC0 metadata)\n" if ref.get("abstract_metadata") else f"Source excerpt (selected and rearranged; {license_label(str(ref.get('license','')))})\n")
            + str(ref.get("title",""))+"\n"+str(ref.get("url",""))+"\n"
            +"Contributors: "+str(ref.get("authors",""))+"\nLicense: "+str(ref.get("license",""))+("\nRetrieved: "+str(ref["retrieved"]) if ref.get("retrieved") else ""))

def commons_photo(name, deadline, fetcher=fetch):
    """Resolve an exact article-linked file; validate reuse rights and origin before download."""
    if not name or len(name)>180 or not re.search(r"\.(?:jpe?g|png|svg)$",name,re.I): return None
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
        if info.get("mime") not in ("image/jpeg","image/png","image/svg+xml") or info.get("width",0)<250:return None
        if info.get("mime")=="image/svg+xml":
            # Vector diagrams are rendered by Wikimedia; never parse external SVG locally.
            url=info.get("thumburl","")
            if not urlsplit(url).path.lower().endswith(".png"):return None
        else:url=info.get("thumburl") or info.get("url") or ""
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

def _photo_match(query,title):
    # Filename/title only: description keywords alone do not establish identity.
    q=image_quality._terms(query)
    t=image_quality._terms(title)
    return bool(q) and q<=t and len(t-q)<=10

def commons_names(query,deadline,fetcher=fetch):
    if not query or len(query)>100:return []
    params={"action":"query","format":"json","formatversion":2,"list":"search",
            "srnamespace":6,"srsearch":query,"srlimit":8}
    try:
        result=json.loads(fetcher("https://commons.wikimedia.org/w/api.php",params,deadline,MAX_JSON))
        names=[]
        for row in result.get("query",{}).get("search",[]):
            title=row.get("title","")
            if not title.startswith("File:"):continue
            name=title[5:]
            if _photo_match(query,name) and re.search(r"\.(?:jpe?g|png|svg)$",name,re.I):names.append(name)
        return names[:3]
    except Exception:return []

def openverse_names(query,deadline,fetcher=fetch):
    """Independent discovery, but verify original Commons rights before reuse."""
    if not query or len(query)>100:return []
    params={"q":query,"page_size":8,"license":"by,by-sa,cc0,pdm","mature":"false"}
    try:
        result=json.loads(fetcher("https://api.openverse.org/v1/images/",params,deadline,MAX_JSON))
        names=[]
        for row in result.get("results",[]):
            if not _photo_match(query,row.get("title","")) or row.get("license") not in ("by","by-sa","cc0","pdm"):continue
            u=urlsplit(row.get("url",""))
            # Do not fetch arbitrary URLs supplied by search results. Resolve original
            # file using Commons API, where license is checked again.
            if u.scheme!="https" or u.hostname!="upload.wikimedia.org" or u.username or u.password or u.port not in (None,443):continue
            if not u.path.startswith("/wikipedia/commons/") or "/thumb/" in u.path:continue
            name=unquote(u.path.rsplit("/",1)[-1]).replace("_"," ")
            if 0<len(name)<=180 and re.search(r"\.(?:jpe?g|png|svg)$",name,re.I):names.append(name)
        return list(dict.fromkeys(names))[:3]
    except Exception:return []

photo_cache=OrderedDict()
photo_lock=threading.Lock()
photo_store=None
def configure_photo_store(path):
    global photo_store
    try:
        from .photo_store import PhotoStore
        photo_store=PhotoStore(path)
        return True
    except (OSError,ValueError,RuntimeError):
        return False
    except Exception:
        return False
def cached_photo(name,deadline,fetcher=fetch):
    key=unicodedata.normalize("NFC",name.replace("_"," ")).strip()
    # Only production downloads are cached; test fixtures never leak into real cache.
    if fetcher is fetch:
        with photo_lock:
            entry=photo_cache.get(key)
            if entry and time.monotonic()-entry[0]<1800:
                photo_cache.move_to_end(key)
                return entry[1]
    if fetcher is fetch and photo_store:
        saved=photo_store.get(key)
        if saved:return saved
    result=commons_photo(name,deadline,fetcher)
    if result and fetcher is fetch:
        if photo_store:photo_store.put(key,result)
        with photo_lock:
            photo_cache[key]=(time.monotonic(),result)
            photo_cache.move_to_end(key)
            while len(photo_cache)>8 or sum(len(v[1][0]) for v in photo_cache.values())>2*1024*1024:
                photo_cache.popitem(last=False)
    return result

def entity_photo_names(entity,deadline,fetcher=fetch):
    if not isinstance(entity,str) or not re.fullmatch(r"Q[1-9][0-9]{0,14}",entity):return []
    try:
        data=json.loads(fetcher("https://www.wikidata.org/w/api.php",{"action":"wbgetclaims","format":"json","entity":entity,"property":"P18"},deadline,MAX_JSON))
        names=[]
        for item in data.get("claims",{}).get("P18",[])[:5]:
            name=item.get("mainsnak",{}).get("datavalue",{}).get("value","")
            if item.get("rank")!="deprecated" and isinstance(name,str) and 0<len(name)<=180 and re.search(r"\.(?:jpe?g|png|svg)$",name,re.I):names.append(name)
        return list(dict.fromkeys(names))[:2]
    except Exception:return []

def linked_photo_names(title,language,deadline,fetcher=fetch):
    if language not in set(LANG.values()) or not isinstance(title,str) or not 3<=len(title)<=100 or any(x in title for x in ("|",":","#")):return []
    try:
        data=json.loads(fetcher(f"https://{language}.wikipedia.org/w/api.php",{"action":"query","format":"json","formatversion":2,"titles":title,"prop":"pageimages|pageprops","piprop":"name","pilicense":"free"},deadline,MAX_JSON))
        for page in data.get("query",{}).get("pages",[]):
            if page.get("ns")!=0 or norm(page.get("title",""))!=norm(title) or page.get("missing") or "disambiguation" in page.get("pageprops",{}):continue
            name=page.get("pageimage","")
            if name and re.search(r"\.(?:jpe?g|png|svg)$",name,re.I):return [name.replace("_"," ")]
            return entity_photo_names(page.get("pageprops",{}).get("wikibase_item",""),deadline,fetcher)
    except Exception:pass
    return []

def find_photo(names,query,deadline,fetcher=fetch,accept=None,entity="",lookups=(),language="uz",index=None):
    """Article files first, then tightly matched search; bounded attempts."""
    tried=set()
    def attempt(candidates):
        for name in candidates:
            if len(tried)>=4 or time.monotonic()>deadline-1:break
            key=norm(name)
            if not key or key in tried:continue
            tried.add(key)
            item=cached_photo(name,deadline,fetcher)
            if item and (accept is None or accept(item[0])):return item
        return None
    result=attempt(names[:3])
    if result:return result
    if index and query and time.monotonic()<deadline-2:
        try:result=attempt(index.image_names(query,language))
        except Exception:result=None
        if result:return result
    if time.monotonic()>deadline-3 or wiki.gate.blocked():return None
    if entity:
        result=attempt(entity_photo_names(entity,deadline,fetcher))
        if result:return result
    for title in list(lookups)[:2]:
        if time.monotonic()>deadline-3 or wiki.gate.blocked():break
        result=attempt(linked_photo_names(title,language,deadline,fetcher))
        if result:return result
    if not query:return None
    result=attempt(commons_names(query,deadline,fetcher))
    if result or len(tried)>=4 or time.monotonic()>deadline-3 or wiki.gate.blocked():return result
    return attempt(openverse_names(query,deadline,fetcher))
