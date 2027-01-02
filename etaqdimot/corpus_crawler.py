"""Offline, resumable corpus construction; runs outside the bot process.

Enumerates public MediaWiki pages using generator=allpages, or starts from
administrator supplied seed titles and traverses verified article links. Does
not depend on a user's search query or a curated catalogue of topics.
"""
import json
import re
import time
from collections import deque
from . import research, search_index, public_sources

LICENSE_RE=re.compile(r"https?://creativecommons\.org/licenses/by-sa/(?:3\.0|4\.0)/?(?:deed\.[a-zA-Z_-]+)?")
PROJECTS=("wikipedia","wikibooks","wikiversity")
LANGUAGES=("uz","ru","en")

class CorpusCrawler:
    def __init__(self,index,fetcher=research.fetch,clock=time.monotonic,sleep=time.sleep):
        self.index=index;self.fetch=fetcher;self.clock=clock;self.sleep=sleep
        self.engine=research.Engine(fetcher,index=index)
    def _request(self,host,params,deadline):
        # maxlag asks the MediaWiki service not to perform work when replicas lag.
        return json.loads(self.fetch("https://"+host+"/w/api.php",
            {"action":"query","format":"json","formatversion":2,"maxlag":5,
             "prop":"info|pageprops|langlinks|pageimages","piprop":"name",
             "pilicense":"free","lllang":"en","lllimit":1,"meta":"siteinfo","siprop":"rightsinfo",
             **params},deadline,300_000))
    def _pages(self,result):
        if not isinstance(result,dict) or "error" in result:return None,[]
        query=result.get("query",{});rights=query.get("rightsinfo",{}).get("url","")
        if not isinstance(rights,str) or not LICENSE_RE.fullmatch(rights):return None,[]
        rights=rights.split("deed.",1)[0].replace("http://creativecommons.org/","https://creativecommons.org/",1)
        pages=[]
        for page in query.get("pages",[])[:20]:
            if not isinstance(page,dict) or page.get("missing") or page.get("ns")!=0 or "disambiguation" in page.get("pageprops",{}):continue
            if not isinstance(page.get("title"),str) or not 1<=len(page["title"])<=300 or type(page.get("lastrevid")) is not int or page["lastrevid"]<=0:continue
            pages.append(page)
        return rights,pages
    def crawl(self,language="uz",project="wikipedia",max_pages=20,seconds=180,seeds=(),start="",delay=1.0,should_stop=lambda:False):
        if language not in LANGUAGES or project not in PROJECTS:raise ValueError("Unsupported source")
        max_pages=max(1,min(1000,int(max_pages)));deadline=self.clock()+max(8,min(1800,int(seconds)))
        host=f"{language}.{project}.org";key="wiki:"+host
        state=self.index.get_state(key) or {}
        # A pending fetched batch survives interruption. Enumeration resumes from
        # the API's continuation token only after the batch has been processed.
        queue=deque(state.get("pending",[]));continuation=state.get("continue",{});frontier=deque(state.get("frontier",[]))
        scanned=bool(state.get("scanned"));attempts=stored=0
        visited=deque(x for x in state.get("visited",[]) if isinstance(x,str));seen=set(visited)
        for title in seeds[:40]:
            if isinstance(title,str) and 1<=len(title)<=180 and "|" not in title and ":" not in title and title not in frontier and title not in seen:frontier.appendleft(title)
        def checkpoint():
            self.index.set_state(key,{"pending":list(queue)[:20],"continue":continuation,"frontier":list(frontier)[:200],"scanned":scanned,"visited":list(visited)[-1600:]})
        while attempts<max_pages and self.clock()<deadline-4 and not research.wiki.gate.blocked() and not should_stop():
            if not queue:
                if scanned and not frontier:break
                try:
                    # Alternate broad enumeration and discovered links so a local
                    # subject cluster does not consume an entire crawl forever.
                    if frontier and (attempts%3==0 or scanned):
                        title=frontier.popleft()
                        data=self._request(host,{"titles":title,"redirects":"1"},deadline)
                    else:
                        args={"generator":"allpages","gapnamespace":0,"gapfilterredir":"nonredirects","gaplimit":min(10,max_pages-attempts)}
                        if start and not continuation and not state:args["gapfrom"]=start
                        args.update({k:v for k,v in continuation.items() if k in ("continue","gapcontinue") and isinstance(v,str) and len(v)<500})
                        data=self._request(host,args,deadline)
                        if "error" not in data:
                            continuation=data.get("continue",{})
                            if not continuation:scanned=True
                    rights,pages=self._pages(data)
                    if not rights:break
                    queue.extend((p,rights) for p in pages)
                    checkpoint()
                    if not queue:
                        if not frontier and not continuation:break
                        attempts+=1
                        self.sleep(max(1,delay));continue
                except Exception:break
            if should_stop():break
            page,rights=queue[0]
            try:
                article=self.engine._article(host,page,rights,deadline,language)
                if article[1] and search_index.valid_source(article[0]):
                    # _article has already persisted its verified data.
                    if self.index.record(article,language):stored+=1
                    for title in article[0].get("related",[])[:8]:
                        if isinstance(title,str) and title not in frontier and title not in seen and len(frontier)<200:frontier.append(title)
                    if page["title"] not in seen:
                        seen.add(page["title"]);visited.append(page["title"])
                        while len(visited)>1600:seen.discard(visited.popleft())
            except Exception:
                if research.wiki.gate.blocked():break
            queue.popleft();attempts+=1;checkpoint()
            if attempts<max_pages:self.sleep(max(1,delay))
        checkpoint()
        return {"host":host,"attempted":attempts,"stored":stored,"pending":len(queue),"frontier":len(frontier),"complete":scanned and not queue and not frontier}

    def crawl_site(self,host,language="en",max_pages=10,seconds=120):
        """Sitemap-first crawl of licensed registered web sites, no query/API.
        Uses existing site-specific robots, source rights and origin checks.
        """
        if host not in ("developer.mozilla.org","ourworldindata.org") or language not in ("en","ru") or (host=="ourworldindata.org" and language!="en"):raise ValueError("Unsupported site")
        deadline=self.clock()+max(10,min(1800,int(seconds)))
        crawler=public_sources.SiteCrawler(self.fetch,host=host)
        policy=crawler._policy(deadline)
        if not policy:return {"host":host,"attempted":0,"stored":0,"reason":"robots unavailable"}
        key="site:"+host+":"+language
        state=self.index.get_state(key) or {"cursor":0}
        offset=max(0,int(state.get("cursor",0)))
        found=[]
        for sm in crawler.sitemaps[:1]:
            entries=crawler._map(sm,policy,deadline)
            children=[u for u,is_map in entries if is_map]
            children.sort(key=lambda u:((("en-us" if language=="en" else "ru") in u.casefold()),u),reverse=True)
            if children:entries=crawler._map(children[0],policy,deadline)
            found.extend(u for u,is_map in entries if not is_map and (host!="developer.mozilla.org" or ("/en-US/" if language=="en" else "/ru/") in u))
        found=list(dict.fromkeys(found))
        attempted=stored=0
        for url in found[offset:offset+max(1,min(200,int(max_pages)))]:
            if self.clock()>deadline-3:break
            raw=crawler._read(url,policy,deadline,public_sources.MAX_XML)
            if raw:
                article,_=(public_sources.mdn_article(raw,url,language) if host=="developer.mozilla.org" else public_sources.owid_article(raw,url,language))
                if article and self.index.record(article,language):stored+=1
            attempted+=1
            self.index.set_state(key,{"cursor":offset+attempted})
        return {"host":host,"attempted":attempted,"stored":stored,"known_urls":len(found),"cursor":offset+attempted}
