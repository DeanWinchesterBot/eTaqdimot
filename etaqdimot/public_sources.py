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
from urllib.parse import urlsplit, urljoin, unquote, quote
from urllib.robotparser import RobotFileParser
from lxml import html
import threading
import io
import gzip
from collections import OrderedDict

MDN="https://developer.mozilla.org"
OWID="https://ourworldindata.org"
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
        # MDN's published documentation license is CC BY-SA 2.5 or later.
        # The actual footer may link to MDN's terms rather than a CC deed.
        # Require that page's own Creative Commons notice and reject conflicts.
        if not licenses:
            footer=" ".join(_text(n) for n in root.xpath("//footer")).casefold()
            if "creative commons" not in footer or "noncommercial" in footer or "all rights reserved" in footer:return None,[]
            licenses=["https://creativecommons.org/licenses/by-sa/2.5/"]
        main=next(iter(root.xpath("//main//article|//main[@id='content']|//main")),None)
        if main is None:return None,[]
        title=next(iter(main.xpath(".//h1")),None)
        title=_text(title)
        # The document title often includes the subject category (e.g. JavaScript).
        # Use that literal metadata, never add the user's words to source evidence.
        page_title=_text(next(iter(root.xpath("//head/title")),None))
        page_title=re.sub(r"\s*[|–-]\s*MDN(?: Web Docs)?\s*$","",page_title)
        if title and title.casefold() in page_title.casefold() and len(page_title)<=180:title=page_title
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

def site_url(value,host):
    if host=="developer.mozilla.org":return mdn_url(value)
    if host!="ourworldindata.org":return None
    try:
        u=urlsplit(value)
        if u.scheme!="https" or u.netloc!=host or u.query or u.fragment:return None
        path=unquote(u.path)
        if not re.fullmatch(r"/(?:[a-z0-9][a-z0-9-]{1,140}|data-insights/[a-z0-9][a-z0-9-]{1,140})/?",path):return None
        if path.rstrip("/") in ("/donate","/privacy","/contact","/about","/subscribe","/newsletter","/search","/login","/grapher"):return None
        return OWID+path.rstrip("/")
    except (TypeError,ValueError):return None

def resource_url(value,host):
    # Sitemap locations are also restricted to a registered HTTPS origin.
    try:
        u=urlsplit(value)
        path=unquote(u.path)
        if u.scheme!="https" or u.netloc!=host or u.query or u.fragment:return None
        if any(v in (".","..") for v in path.split("/")):return None
        if not re.fullmatch(r"/sitemap[A-Za-z0-9_./-]*\.xml(?:\.gz)?",path,re.I):return None
        return f"https://{host}"+u.path
    except (TypeError,ValueError):return None

def score_category(topic,category,language):
    from .search_rank import coverage,ordered_terms
    return coverage(set(ordered_terms(topic,language)),category.replace("/"," "),language)>0

def sitemap_entries(raw,host):
    """Parse bounded sitemap XML, never open entities or follow arbitrary hosts."""
    try:
        if raw.startswith(b"\x1f\x8b"):
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as z:raw=z.read(2_000_001)
        if len(raw)>2_000_000:return []
        root=etree.fromstring(raw,parser=etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False))
        root_name=etree.QName(root).localname
        if root_name not in ("urlset","sitemapindex"):return []
        out=[]
        for node in list(root)[:12000]:
            loc=node.find("{*}loc")
            if loc is None or not loc.text or len(loc.text)>512:continue
            url=(resource_url(loc.text.strip(),host) if root_name=="sitemapindex" else site_url(loc.text.strip(),host))
            if url:out.append((url,root_name=="sitemapindex"))
        return list(dict.fromkeys(out))
    except (ValueError,TypeError,OSError,EOFError,etree.XMLSyntaxError):return []

def owid_article(raw,url,language):
    from .research import sentences,WORDS,SKIP
    if language!="en" or not site_url(url,"ourworldindata.org"):return None,[]
    try:
        root=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8"))
        if any(any(x in n.get("content","").casefold() for x in ("noindex","noarchive","nosnippet")) for n in root.xpath('//meta[translate(@name,"ROBOTS","robots")="robots"]')):return None,[]
        main=next(iter(root.xpath("//article|//main")),None)
        if main is None:return None,[]
        links=[]
        for a in main.xpath(".//a[@href]")[:600]:
            link=site_url(urljoin(url,a.get("href","")).split("#",1)[0],"ourworldindata.org")
            if link and link!=url:links.append((link,_text(a)[:100]))
        links=list(dict.fromkeys(links))[:150]
        title=_text(next(iter(main.xpath(".//h1")),None))
        if not title or len(title)>180:return None,links
        # Only own text with explicit BY license and a real byline.
        license_url=""
        for a in root.xpath('//a[@rel="license"]|//footer//a[@href]|//a[contains(@href,"creativecommons.org/licenses/by/")]'):
            href=a.get("href","").replace("http://creativecommons.org/","https://creativecommons.org/",1)
            href=re.sub(r"/deed(?:\.[a-zA-Z_-]+)?$","/",href)
            if allowed_license(href) and "/licenses/by/" in href:license_url=href;break
        names=[n.get("content","").strip() for n in root.xpath('//meta[@name="author"]')]
        names.extend(_text(n) for n in main.xpath('.//a[@rel="author"]|.//a[starts-with(@href,"/team/")]|.//a[starts-with(@href,"/author/")]')[:12])
        # OWID JSON-LD provides authors on article pages. Never read code as instructions.
        for node in root.xpath('//script[@type="application/ld+json"]')[:8]:
            try:
                data=json.loads((node.text or "")[:100000]);items=data if isinstance(data,list) else [data]
                for item in items:
                    if not isinstance(item,dict):continue
                    for obj in ([item]+(item.get("@graph",[]) if isinstance(item.get("@graph"),list) else []))[:30]:
                        if not isinstance(obj,dict):continue
                        authors=obj.get("author",[])
                        if isinstance(authors,dict):authors=[authors]
                        if isinstance(authors,list):
                            names.extend(a.get("name","") for a in authors if isinstance(a,dict) and isinstance(a.get("name"),str))
            except (TypeError,ValueError):pass
        names=list(dict.fromkeys(n for n in names if isinstance(n,str) and 2<len(n)<=100))[:8]
        if not names or not license_url:return None,links
        blocks=[];heading=WORDS["en"][0];rows=[]
        for node in main.xpath(".//h2|.//h3|.//p")[:500]:
            if any(p.tag in ("aside","nav","footer","blockquote","pre","table","figure","header") for p in node.iterancestors()):continue
            if node.tag in ("h2","h3"):
                if rows:blocks.append((heading[:90],rows[:160],[]))
                heading=_text(node);rows=[];continue
            if SKIP.match(heading) or node.xpath(".//q|.//cite|.//iframe") or re.search(r"^\s*(?:reuse this work|subscribe|cite this work|all visualizations|this article was first published)",_text(node),re.I):continue
            rows.extend(sentences(_text(node)))
        if rows:blocks.append((heading[:90],rows[:160],[]))
        if not blocks:return None,links
        return ({"title":title,"url":url,"authors":"; ".join(names),"license":license_url,"project":"ourworldindata.org","english_title":title,"related":[],"retrieved":time.strftime("%Y-%m-%d",time.gmtime())},blocks),links
    except (ValueError,TypeError):return None,[]

class RobotsPolicy:
    """robots.txt group matching with wildcard/end-anchor path rules."""
    def __init__(self,text):
        self.parser=RobotFileParser();self.parser.parse(text.splitlines())
        groups=[];agents=[];rules=[];has_directive=False
        for line in text.splitlines():
            line=line.split("#",1)[0].strip()
            if ":" not in line:continue
            key,value=(x.strip() for x in line.split(":",1));key=key.lower()
            if key=="user-agent":
                if has_directive:
                    if agents:groups.append((agents,rules))
                    agents=[];rules=[];has_directive=False
                if value:agents.append(value.casefold())
            elif key in ("allow","disallow","crawl-delay","request-rate") and agents:
                has_directive=True
                if key in ("allow","disallow") and value:rules.append((key=="allow",value[:512]))
        if agents:groups.append((agents,rules))
        self.groups=groups
    def can_fetch(self,agent,url):
        agent=agent.casefold()
        selected=[];best=-1
        for agents,rules in self.groups:
            matches=[len(a) if a!="*" else 0 for a in agents if a=="*" or agent.startswith(a)]
            if not matches:continue
            score=max(matches)
            if score>best:selected=list(rules);best=score
            elif score==best:selected.extend(rules)
        path=unquote(urlsplit(url).path or "/")
        if urlsplit(url).query:path+="?"+urlsplit(url).query
        matches=[]
        for allow,pattern in selected:
            pattern=unquote(pattern)
            end=pattern.endswith("$")
            core=pattern[:-1] if end else pattern
            expr="^"+".*".join(re.escape(part) for part in core.split("*"))+("$" if end else "")
            if re.search(expr,path):matches.append((len(core.replace("*","")),allow))
        return max(matches)[1] if matches else True
    def crawl_delay(self,agent):return self.parser.crawl_delay(agent)
    def request_rate(self,agent):return self.parser.request_rate(agent)

class SiteCrawler:
    def __init__(self,fetcher,index=None,host="developer.mozilla.org"):
        if host not in ("developer.mozilla.org","ourworldindata.org"):raise ValueError("Unknown site")
        self.fetch=fetcher;self.index=index;self.host=host;self.base="https://"+host
        self.lock=threading.Lock()
        self.robots=None;self.robots_at=0;self.next_at=0
        self.frontier=OrderedDict();self.pages=OrderedDict()
        self.sitemaps=[];self.sitemap_cache=OrderedDict()
    def _policy(self,deadline):
        if self.robots and time.monotonic()-self.robots_at<3600:return self.robots
        try:
            raw=self.fetch(self.base+"/robots.txt",None,deadline,128_000)
            text=raw.decode("utf-8")
            if "<html" in text.casefold():return None
            policy=RobotsPolicy(text)
            self.sitemaps=[u for line in text.splitlines() if line.lower().startswith("sitemap:") for u in [resource_url(line.split(":",1)[1].strip(),self.host)] if u][:3]
            self.robots=policy;self.robots_at=time.monotonic()
            return policy
        except Exception:return None
    def _read(self,url,policy,deadline,limit):
        if not policy.can_fetch(AGENT,url):return None
        delay=max(1,policy.crawl_delay(AGENT) or 0)
        rate=policy.request_rate(AGENT)
        if rate and rate.requests>0:delay=max(delay,rate.seconds/rate.requests)
        pause=max(0,self.next_at-time.monotonic())
        if time.monotonic()+pause>deadline-2:return None
        if pause:time.sleep(pause)
        try:return self.fetch(url,None,deadline,limit)
        except Exception:return None
        finally:self.next_at=time.monotonic()+delay
    def _map(self,url,policy,deadline):
        entry=self.sitemap_cache.get(url)
        if entry and time.monotonic()-entry[0]<24*3600:return entry[1]
        raw=self._read(url,policy,deadline,2_000_000)
        if raw is None:return []
        entries=sitemap_entries(raw,self.host)
        if entries:
            self.sitemap_cache[url]=(time.monotonic(),entries)
            while len(self.sitemap_cache)>2:self.sitemap_cache.popitem(last=False)
        return entries
    def _discover_map(self,topic,language,policy,deadline):
        from .search_rank import url_score
        found=[]
        locale="en-us" if language=="en" else "ru"
        for url in self.sitemaps[:1]:
            entries=list(self._map(url,policy,deadline))
            children=[x for x,is_map in entries if is_map]
            # Match locale first; at most one child to fit a small server request budget.
            children.sort(key=lambda v:(locale in v.lower(),url_score(topic,v,"",language)),reverse=True)
            for child in children[:1]:
                entries.extend((x,k) for x,k in self._map(child,policy,deadline) if not k)
            for url,is_map in entries:
                if is_map or (self.host=="developer.mozilla.org" and ("/en-US/" if language=="en" else "/ru/") not in url):continue
                score=url_score(topic,url,"",language)
                if score>0:found.append((score,url,""))
        found.sort(reverse=True)
        return [(u,l) for _,u,l in found[:40]]
    def discover(self,topic,language,deadline):
        from .search_rank import url_score
        if language not in ("en","ru") or (self.host=="ourworldindata.org" and language!="en") or time.monotonic()>deadline-3:return
        if not self.lock.acquire(timeout=min(1,max(0,deadline-time.monotonic()))):return
        try:
            policy=self._policy(deadline)
            if not policy:return
            locale="en-US" if language=="en" else "ru"
            seeds=[MDN+f"/{locale}/docs/Web",MDN+f"/{locale}/docs/Learn_web_development"] if self.host=="developer.mozilla.org" else [OWID+"/topics"]
            if self.host=="developer.mozilla.org":
                # Broad site navigation categories, not a prewritten topic catalogue.
                prefix=MDN+f"/{locale}/docs/Web/"
                categories=["JavaScript","JavaScript/Guide","CSS","HTML","API","HTTP","SVG","Accessibility"]
                seeds+= [prefix+x for x in categories if score_category(topic,x,language)]
            for url in seeds:self.frontier.setdefault(url,"")
            if self.index:
                for url,label in self.index.frontier(topic,language,self.host):self.frontier[url]=label
            score=lambda url,label:url_score(topic,url,label,language)
            if not any(score(u,l)>=4 and u not in seeds for u,l in self.frontier.items()) and time.monotonic()<deadline-5:
                links=self._discover_map(topic,language,policy,min(deadline-3,time.monotonic()+5))
                for url,label in links:self.frontier.setdefault(url,label)
                if self.index:self.index.remember_links(links)
            visited=set()
            for _ in range(4):
                if time.monotonic()>deadline-2:break
                choices=[(url,label) for url,label in self.frontier.items() if (self.host!="developer.mozilla.org" or f"/{locale}/" in url) and url not in visited and (url in seeds or score(url,label)>0)]
                if not choices:break
                url,label=max(choices,key=lambda item:(score(*item),item[0] in self.pages))
                visited.add(url)
                if not policy.can_fetch(AGENT,url):continue
                entry=self.pages.get(url)
                if entry and time.monotonic()-entry[0]<3600:
                    _,article,links=entry
                else:
                    raw=self._read(url,policy,deadline,MAX_XML)
                    if not raw:continue
                    article,links=mdn_article(raw,url,language) if self.host=="developer.mozilla.org" else owid_article(raw,url,language)
                    if article or links:
                        self.pages[url]=(time.monotonic(),article,links)
                        while len(self.pages)>4:self.pages.popitem(last=False)
                for linked,label in links:
                    self.frontier.setdefault(linked,label)
                    while len(self.frontier)>350:self.frontier.popitem(last=False)
                if self.index:self.index.remember_links(links)
                if article:yield article
        finally:self.lock.release()

class DOAJ:
    """CC0 article metadata only; never downloads a publisher's full text."""
    def __init__(self,fetcher):self.fetch=fetcher
    def discover(self,topic,language,deadline):
        from .research import topic_terms,sentences,covers,uz_latin,language_ok
        wanted=topic_terms(topic,language)
        if not wanted or time.monotonic()>deadline-2:return
        # A bounded field search in the documented public metadata API.
        terms=sorted(wanted,key=lambda x:(-len(x),x))[:7]
        queries=[" AND ".join((w+"*" if language in ("uz","ru") and len(w)>=4 else '"'+w+'"') for w in terms)]
        if len(terms)>2:queries.append(" AND ".join((w+"*" if language in ("uz","ru") and len(w)>=4 else '"'+w+'"') for w in terms[:2]))
        items=[]
        for q in queries:
            if time.monotonic()>deadline-2:break
            try:
                raw=self.fetch("https://doaj.org/api/search/articles/"+quote(q,safe=""),{"pageSize":8},deadline,400_000)
                found=json.loads(raw)
                items.extend(found.get("results",[])[:8])
                if len(items)>=8:break
            except Exception:break
        seen=set()
        for item in items:
            try:
                ident=item.get("id","");bib=item["bibjson"]
                if not re.fullmatch(r"[0-9a-f]{32}",ident) or ident in seen:continue
                seen.add(ident)
                title=bib.get("title","");abstract=bib.get("abstract","")
                if not isinstance(title,str) or not isinstance(abstract,str) or not 3<=len(title)<=300 or not 150<=len(abstract)<=18000:continue
                if "<" in title:title=html.fromstring("<div>"+title+"</div>").text_content()
                if "<" in abstract:abstract=html.fromstring("<div>"+abstract+"</div>").text_content()
                if language=="uz":
                    # Transliterate Uzbek Cyrillic only when Uzbek letters or Uzbek
                    # vocabulary provide evidence; don't transliterate Russian into Uzbek.
                    if any(c in abstract.casefold() for c in "ўқғҳ"):abstract,title=uz_latin(abstract),uz_latin(title)
                    if sum(bool(re.search(r"\b"+w+r"\b",abstract.casefold())) for w in ("va","uchun","bilan","orqali","ham","boʻyicha","bo'yicha","maqola","tadqiqot","boʻlib","mazkur"))<2:continue
                if not language_ok(abstract,language) or not language_ok(title,language):continue
                if language=="en" and sum(bool(re.search(r"\b"+w+r"\b",abstract.casefold())) for w in ("the","and","with","this","from","were","are","study","which","for"))<3:continue
                if not covers(wanted,title+" "+abstract,language):continue
                authors=[a.get("name","") for a in bib.get("author",[])[:20] if isinstance(a,dict) and isinstance(a.get("name"),str)]
                authors=[a[:100] for a in authors if a.strip()]
                if not authors:continue
                rows=list(sentences(abstract))
                if len(rows)<3:continue
                heading={"uz":"Maqola annotatsiyasi","ru":"Аннотация статьи","en":"Research abstract"}[language]
                yield ({"title":title,"url":"https://doaj.org/article/"+ident,"authors":"; ".join(authors),"license":"https://creativecommons.org/publicdomain/zero/1.0/","project":"doaj.org","related":[],"abstract_metadata":True,"retrieved":time.strftime("%Y-%m-%d",time.gmtime())},[(heading,rows[:40],[])])
            except (TypeError,KeyError,ValueError):continue

class Zenodo:
    """Public scholarly metadata search, CC0 descriptions only; no file downloads.
    Zenodo terms: https://about.zenodo.org/policies/ (email addresses excluded).
    """
    def __init__(self,fetcher):self.fetch=fetcher
    def discover(self,topic,language,deadline):
        from .research import topic_terms,sentences,covers,uz_latin,language_ok
        wanted=topic_terms(topic,language)
        # Only sanitized bounded lexical terms; never forward arbitrary search syntax.
        terms=sorted((w for w in wanted if re.fullmatch(r"[^\W_]{3,40}",w)),key=lambda w:(-len(w),w))[:7]
        if not terms or time.monotonic()>deadline-2:return
        queries=[" AND ".join('('+w+'*'+')' for w in terms)]
        if len(terms)>2:queries.append(" AND ".join('('+w+'*'+')' for w in terms[:2]))
        seen=set()
        for q in queries:
            if time.monotonic()>deadline-2:break
            try:
                data=json.loads(self.fetch("https://zenodo.org/api/records",{"q":q,"size":8},deadline,700_000))
                hits=data.get("hits",{}).get("hits",[])
            except Exception:break
            for item in hits[:8]:
                try:
                    ident=str(item.get("id",""));meta=item.get("metadata",{})
                    if not re.fullmatch(r"[1-9][0-9]{0,15}",ident) or ident in seen:continue
                    seen.add(ident)
                    resource=meta.get("resource_type",{})
                    if not isinstance(resource,dict) or resource.get("type")!="publication":continue
                    title=meta.get("title","");abstract=meta.get("description","")
                    if not isinstance(title,str) or not isinstance(abstract,str) or not 3<=len(title)<=300 or not 150<=len(abstract)<=25000:continue
                    # Strip markup, scripts and quoted fragments. Treat text as data only.
                    def plain(v):
                        node=html.fromstring("<div>"+v+"</div>")
                        for bad in node.xpath(".//script|.//style|.//blockquote|.//q|.//iframe|.//cite"):bad.drop_tree()
                        return _text(node)
                    title,abstract=plain(title),plain(abstract)
                    if "@" in abstract or re.search(r"\b(?:all rights reserved|copyright reserved|not for reuse)\b",abstract,re.I):continue
                    lang=meta.get("language")
                    if isinstance(lang,dict):lang=lang.get("id")
                    if lang and isinstance(lang,str) and lang.casefold() not in {"uz":("uz","uzb","uzbek"),"ru":("ru","rus","russian"),"en":("en","eng","english")}[language]:continue
                    if language=="uz":
                        if any(c in abstract.casefold() for c in "ўқғҳ"):abstract,title=uz_latin(abstract),uz_latin(title)
                        if sum(bool(re.search(r"\b"+w+r"\b",abstract.casefold())) for w in ("va","uchun","bilan","orqali","ham","maqola","tadqiqot","mazkur"))<2:continue
                    if language=="en" and sum(bool(re.search(r"\b"+w+r"\b",abstract.casefold())) for w in ("the","and","with","this","from","were","are","study","which","for"))<3:continue
                    if not language_ok(abstract,language) or not language_ok(title,language) or not covers(wanted,title+" "+abstract,language):continue
                    names=[a.get("name","") for a in meta.get("creators",[])[:20] if isinstance(a,dict)]
                    names=[a[:100] for a in names if isinstance(a,str) and a.strip() and "@" not in a]
                    rows=list(sentences(abstract))
                    if not names or len(rows)<3:continue
                    heading={"uz":"Maqola annotatsiyasi","ru":"Аннотация статьи","en":"Research abstract"}[language]
                    yield ({"title":title,"url":"https://zenodo.org/records/"+ident,"authors":"; ".join(names),"license":"https://creativecommons.org/publicdomain/zero/1.0/","project":"zenodo.org","abstract_metadata":True,"related":[],"retrieved":time.strftime("%Y-%m-%d",time.gmtime())},[(heading,rows[:40],[])])
                except (ValueError,KeyError,TypeError):continue

class DataCite:
    """Findable DOI metadata; public API, CC0 metadata, not the linked file.
    https://support.datacite.org/docs/harvesting-datacite-doi-metadata
    """
    def __init__(self,fetcher):self.fetch=fetcher
    def discover(self,topic,language,deadline):
        from .research import topic_terms,sentences,covers,uz_latin,language_ok
        wanted=topic_terms(topic,language)
        terms=sorted((w for w in wanted if re.fullmatch(r"[^\W_]{3,40}",w)),key=lambda w:(-len(w),w))[:7]
        if not terms or time.monotonic()>deadline-2:return
        queries=[" AND ".join(w+"*" for w in terms)]
        if len(terms)>2:queries.append(" AND ".join(w+"*" for w in terms[:2]))
        seen=set()
        for q in queries:
            if time.monotonic()>deadline-2:break
            try:
                data=json.loads(self.fetch("https://api.datacite.org/dois",{"query":q,"page[size]":8},deadline,800_000))
                items=data.get("data",[])
            except Exception:break
            for item in items[:8]:
                try:
                    meta=item["attributes"];doi=meta.get("doi",item.get("id",""))
                    if not isinstance(doi,str) or not re.fullmatch(r"10\.[0-9]{4,9}/[A-Za-z0-9._~()/:+-]{1,180}",doi) or doi.casefold() in seen:continue
                    seen.add(doi.casefold())
                    if meta.get("types",{}).get("resourceTypeGeneral") not in ("Text","JournalArticle","Dissertation","Book","BookChapter","ConferencePaper","Report","Preprint"):continue
                    titles=[v.get("title","") for v in meta.get("titles",[]) if isinstance(v,dict)]
                    descriptions=[v.get("description","") for v in meta.get("descriptions",[]) if isinstance(v,dict) and v.get("descriptionType")=="Abstract"]
                    lang=meta.get("language")
                    if isinstance(lang,str) and lang and lang.casefold() not in {"uz":("uz","uzb","uz-latn","uzbek"),"ru":("ru","rus","russian"),"en":("en","eng","en-us","en-gb","english")}[language]:continue
                    names=[v.get("name","") for v in meta.get("creators",[])[:20] if isinstance(v,dict)]
                    names=[v[:100] for v in names if isinstance(v,str) and v.strip() and "@" not in v]
                    if not names:continue
                    for title in titles[:3]:
                        if not isinstance(title,str) or not 3<=len(title)<=300:continue
                        for abstract in descriptions[:3]:
                            if not isinstance(abstract,str) or not 150<=len(abstract)<=25000 or "@" in abstract:continue
                            if re.search(r"\b(?:all rights reserved|copyright reserved|not for reuse)\b",abstract,re.I):continue
                            def plain(v):
                                node=html.fromstring("<div>"+v+"</div>")
                                for bad in node.xpath(".//script|.//style|.//blockquote|.//q|.//iframe|.//cite"):bad.drop_tree()
                                return _text(node)
                            t,a=plain(title),plain(abstract)
                            if language=="uz":
                                if any(c in a.casefold() for c in "ўқғҳ"):a,t=uz_latin(a),uz_latin(t)
                                if sum(bool(re.search(r"\b"+w+r"\b",a.casefold())) for w in ("va","uchun","bilan","orqali","ham","maqola","tadqiqot","mazkur"))<2:continue
                            if language=="en" and sum(bool(re.search(r"\b"+w+r"\b",a.casefold())) for w in ("the","and","with","this","from","were","are","study","which","for"))<3:continue
                            if not language_ok(a,language) or not language_ok(t,language) or not covers(wanted,t+" "+a,language):continue
                            rows=list(sentences(a))
                            if len(rows)<3:continue
                            heading={"uz":"Maqola annotatsiyasi","ru":"Аннотация статьи","en":"Research abstract"}[language]
                            yield ({"title":t,"url":"https://doi.org/"+doi,"authors":"; ".join(names),"license":"https://creativecommons.org/publicdomain/zero/1.0/","project":"api.datacite.org","abstract_metadata":True,"related":[],"retrieved":time.strftime("%Y-%m-%d",time.gmtime())},[(heading,rows[:40],[])])
                            break
                except (ValueError,KeyError,TypeError):continue

class PublicSources:
    def __init__(self,fetcher,index=None):
        self.science=EuropePMC(fetcher)
        self.crawler=SiteCrawler(fetcher,index)
        self.world=SiteCrawler(fetcher,index,"ourworldindata.org")
        self.journals=DOAJ(fetcher)
        self.zenodo=Zenodo(fetcher)
        self.datacite=DataCite(fetcher)
    def discover(self,topic,language,deadline):
        if language in ("uz","ru"):
            yield from self.zenodo.discover(topic,language,min(deadline,time.monotonic()+6))
            yield from self.datacite.discover(topic,language,min(deadline,time.monotonic()+6))
            yield from self.journals.discover(topic,language,min(deadline,time.monotonic()+6))
            if language=="ru":yield from self.crawler.discover(topic,language,deadline)
        elif language=="en":
            # Prefer scientific metadata for long-tail topics, then full licensed sources.
            technical=bool(re.search(r"\b(?:javascript|html|css|browser|web api|http|web development|dom)\b",topic,re.I))
            if technical:yield from self.crawler.discover(topic,language,min(deadline,time.monotonic()+8))
            yield from self.datacite.discover(topic,language,min(deadline,time.monotonic()+5))
            yield from self.zenodo.discover(topic,language,min(deadline,time.monotonic()+5))
            yield from self.journals.discover(topic,language,min(deadline,time.monotonic()+5))
            if not technical:yield from self.world.discover(topic,language,min(deadline,time.monotonic()+6))
            yield from self.science.discover(topic,deadline)
