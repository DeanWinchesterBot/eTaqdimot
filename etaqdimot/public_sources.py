"""Public scientific source discovery; fixed, documented API and explicit reuse rights."""
import json
import re
import time
from lxml import etree
from .search_index import allowed_license

BASE="https://www.ebi.ac.uk/europepmc/webservices/rest"
PMCID=re.compile(r"PMC[1-9][0-9]{0,12}")
MAX_XML=1_500_000

def _text(node):
    return " ".join(" ".join(node.itertext()).split()) if node is not None else ""

def article_xml(raw,pmcid):
    from .research import sentences, WORDS, SKIP
    if not PMCID.fullmatch(pmcid):return None
    try:
        root=etree.fromstring(raw,parser=etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False))
        # Do not include non-article elements, subsidiary papers or third-party images.
        if root.tag!="article":return None
        meta=root.find("./front/article-meta")
        if meta is None:return None
        if not any(_text(n)==pmcid or _text(n)=="PMC"+pmcid[3:] or _text(n)==pmcid[3:] for n in meta.findall("article-id") if n.get("pub-id-type") in ("pmc","pmcid")):return None
        licenses=meta.findall("./permissions/license")
        permitted=[]
        for n in licenses:
            href=n.get("{http://www.w3.org/1999/xlink}href","")
            href=href.replace("http://creativecommons.org/","https://creativecommons.org/",1)
            if not allowed_license(href):return None
            permitted.append(href)
        if len(set(permitted))!=1:return None
        license_url=permitted[0]
        if root.get("{http://www.w3.org/XML/1998/namespace}lang","en") not in ("en","eng","en-US","en-GB"):return None
        title=_text(meta.find("./title-group/article-title"))
        if not title or len(title)>300:return None
        authors=[]
        for node in meta.findall("./contrib-group/contrib[@contrib-type='author']")[:30]:
            name=_text(node.find("name")) or _text(node.find("collab"))
            if name:authors.append(name)
        if not authors:return None
        blocks=[]
        for sec in root.xpath("./body|./body//sec")[:60]:
            heading=_text(sec.find("title")) or WORDS["en"][0]
            if SKIP.match(heading) or re.match(r"^(methods|materials and methods|acknowledg|conflict of interest|author contributions|funding|data availability)",heading,re.I):continue
            if any(re.match(r"^(methods|materials and methods|acknowledg)",_text(p.find("title")),re.I) for p in sec.iterancestors("sec")):continue
            rows=[]
            for p in sec.findall("p")[:60]:
                # Avoid copying separately attributed quotations, tables, figures and formulas.
                if p.xpath(".//disp-quote|.//table-wrap|.//fig|.//supplementary-material|.//disp-formula|.//*[@specific-use='non-cc']"):continue
                for elem in p.xpath(".//xref[@ref-type='bibr']"):
                    parent=elem.getparent()
                    if parent is not None:parent.remove(elem)
                rows.extend(sentences(_text(p)))
            if rows:blocks.append((heading[:90],rows[:160],[]))
        if not blocks:return None
        return ({"title":title,"url":f"https://europepmc.org/articles/{pmcid}","authors":"; ".join(authors),"license":license_url,"project":"europepmc.org","related":[],"english_title":title},blocks)
    except (etree.XMLSyntaxError,ValueError,TypeError):return None

class EuropePMC:
    def __init__(self,fetcher):
        self.fetch=fetcher
    def discover(self,topic,deadline):
        from .research import topic_terms
        words=[w for w in re.findall(r"[A-Za-z0-9]{3,}",topic.casefold()) if w not in {"the","and","for","with","from","into","about","effects","effect","study","role","between","what","how"}][:8]
        if not words or time.monotonic()>deadline-3:return
        # Only normalized terms enter the query syntax. No free-form data URLs.
        # Restrict to open access; verify the actual article's individual license later.
        query="OPEN_ACCESS:Y AND LANG:eng AND ("+" AND ".join('"'+w+'"' for w in words)+")"
        try:
            found=json.loads(self.fetch(BASE+"/search",{"query":query,"format":"json","pageSize":5,"resultType":"core"},deadline,400_000))
        except Exception:return
        seen=set()
        for item in found.get("resultList",{}).get("result",[])[:5]:
            pmcid=item.get("pmcid","")
            if not isinstance(pmcid,str) or not PMCID.fullmatch(pmcid) or pmcid in seen or time.monotonic()>deadline-3:continue
            seen.add(pmcid)
            if len(seen)>3:break
            try:
                raw=self.fetch(BASE+"/"+pmcid+"/fullTextXML",None,deadline,MAX_XML)
                article=article_xml(raw,pmcid)
                if article:yield article
            except Exception:continue

# Site crawler: fixed seed URLs, not a topic catalogue. Pages discover other
# public pages via their own links; query terms guide traversal. No search API.
from urllib.parse import urlsplit, urljoin, unquote
from urllib.robotparser import RobotFileParser
from lxml import html
import threading
from collections import OrderedDict

MDN="https://developer.mozilla.org"
MDN_VALID=re.compile(r"/(?:en-US|ru)/docs/(?:Web|Learn_web_development)(?:/[A-Za-z0-9_.~%+\-/]+)?/?")
AGENT="eTaqdimotBot"

def mdn_url(value):
    try:
        u=urlsplit(value)
        if u.scheme!="https" or u.netloc!="developer.mozilla.org" or u.query or u.fragment or not MDN_VALID.fullmatch(u.path):return None
        path=unquote(u.path)
        if any(piece in (".","..") for piece in path.split("/")) or "\\" in path or not MDN_VALID.fullmatch(path):return None
        return MDN+u.path.rstrip("/")
    except (ValueError,TypeError):return None

def mdn_article(raw,url,language):
    from .research import sentences, WORDS, SKIP
    if not mdn_url(url):return None,[]
    try:
        root=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
        # Honor page-specific directives. License footer must be present and must
        # affirm commercial reuse; do not infer license from the host alone.
        for node in root.xpath('//meta[translate(@name,"ROBOTS","robots")="robots"]'):
            if any(x in node.get("content","").casefold() for x in ("noindex","noarchive","nosnippet")):return None,[]
        licenses=[]
        for a in root.xpath('//footer//a[@href]|//a[@rel="license"]'):
            href=a.get("href","").replace("http://creativecommons.org/","https://creativecommons.org/",1)
            # Deed locale suffix only; license still explicitly identifies a version.
            href=re.sub(r"/deed(?:\.[a-zA-Z_-]+)?$","/",href)
            if allowed_license(href):licenses.append(href)
            elif "creativecommons.org/licenses/" in href:return None,[]
        if not licenses:return None,[]
        main=next(iter(root.xpath("//main//article|//main[@id='content']|//main")),None)
        if main is None:return None,[]
        title=next(iter(main.xpath(".//h1")),None)
        title=_text(title)
        if not title or len(title)>180:return None,[]
        links=[]
        for a in main.xpath(".//a[@href]")[:600]:
            external=mdn_url(urljoin(url,a.get("href","")).split("#",1)[0])
            if external and external!=url and external not in [x[0] for x in links]:
                links.append((external,_text(a)[:100]))
                if len(links)>=150:break
        blocks=[];heading=WORDS[language][0];rows=[]
        for node in main.xpath(".//h2|.//h3|.//p")[:400]:
            if any(parent.tag in ("aside","nav","footer","blockquote","pre","table","figure") for parent in node.iterancestors()):continue
            if node.tag in ("h2","h3"):
                if rows:blocks.append((heading[:90],rows[:160],[]))
                heading=_text(node);rows=[]
            elif not SKIP.match(heading):
                if node.xpath(".//q|.//cite|.//iframe"):continue
                rows.extend(sentences(_text(node)))
        if rows:blocks.append((heading[:90],rows[:160],[]))
        if not blocks:return None,links
        source={"title":title,"url":url,"authors":"Mozilla Contributors","license":licenses[0],
                "project":"developer.mozilla.org","related":[],"english_title":title if language=="en" else "",
                "retrieved":time.strftime("%Y-%m-%d",time.gmtime())}
        return (source,blocks),links
    except (ValueError,TypeError):return None,[]

class SiteCrawler:
    def __init__(self,fetcher):
        self.fetch=fetcher
        self.lock=threading.Lock()
        self.robots=None
        self.robots_at=0
        self.next_at=0
        self.frontier=OrderedDict()
        self.pages=OrderedDict()
    def _policy(self,deadline):
        if self.robots and time.monotonic()-self.robots_at<3600:return self.robots
        try:
            raw=self.fetch(MDN+"/robots.txt",None,deadline,128_000)
            text=raw.decode("utf-8")
            if "<html" in text.casefold():return None
            policy=RobotFileParser();policy.parse(text.splitlines())
            self.robots=policy;self.robots_at=time.monotonic()
            return policy
        except Exception:return None  # fail closed on missing robots
    def discover(self,topic,language,deadline):
        from .research import topic_terms,term_match
        if language not in ("en","ru") or time.monotonic()>deadline-3:return
        if not self.lock.acquire(timeout=min(1,max(0,deadline-time.monotonic()))):return
        try:
            policy=self._policy(deadline)
            if not policy:return
            locale="en-US" if language=="en" else "ru"
            seeds=[MDN+f"/{locale}/docs/Web",MDN+f"/{locale}/docs/Learn_web_development"]
            for url in seeds:self.frontier.setdefault(url,"")
            wanted=topic_terms(topic,language)
            visited=set()
            def score(url,label):
                found=topic_terms(unquote(url).replace("/"," ").replace("_"," ")+" "+label,language)
                return sum(term_match(word,found,language) for word in wanted)
            for _ in range(4):
                if time.monotonic()>deadline-3:break
                choices=[(url,label) for url,label in self.frontier.items() if f"/{locale}/" in url and url not in visited and (url in seeds or score(url,label)>0)]
                if not choices:break
                # Follow discovered, matching links before generic seeds.
                url,label=max(choices,key=lambda item:(score(*item),item[0] in self.pages))
                visited.add(url)
                if not policy.can_fetch(AGENT,url):continue
                if url in self.pages:
                    article,links=self.pages[url]
                else:
                    delay=max(1,policy.crawl_delay(AGENT) or 0)
                    rate=policy.request_rate(AGENT)
                    if rate and rate.requests>0:delay=max(delay,rate.seconds/rate.requests)
                    pause=max(0,self.next_at-time.monotonic())
                    if time.monotonic()+pause>deadline-3:break
                    if pause:time.sleep(pause)
                    try:
                        raw=self.fetch(url,None,deadline,MAX_XML)
                        article,links=mdn_article(raw,url,language)
                    except Exception:
                        article,links=None,[]
                    self.next_at=time.monotonic()+delay
                    if article or links:
                        self.pages[url]=(article,links)
                        while len(self.pages)>6:self.pages.popitem(last=False)
                for linked,label in links:
                    self.frontier.setdefault(linked,label)
                    while len(self.frontier)>350:self.frontier.popitem(last=False)
                if article:yield article
        finally:self.lock.release()

class PublicSources:
    def __init__(self,fetcher):
        self.science=EuropePMC(fetcher)
        self.crawler=SiteCrawler(fetcher)
    def discover(self,topic,language,deadline):
        if language=="en":
            # Leave room for both sources, and do not make discovery a background daemon.
            yield from self.crawler.discover(topic,language,min(deadline,time.monotonic()+max(4,min(12,(deadline-time.monotonic())*.45))))
            yield from self.science.discover(topic,deadline)
        elif language=="ru":
            yield from self.crawler.discover(topic,language,deadline)
