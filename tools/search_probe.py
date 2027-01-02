"""Opt-in real network diagnostic, independent of Telegram, AI keys and user data."""
import argparse, tempfile, time, sys, json
from urllib.parse import urlsplit
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research, search_index, public_sources
p=argparse.ArgumentParser()
p.add_argument("topic")
p.add_argument("--lang",choices=["uz","en","ru"],default="uz")
p.add_argument("--count",type=int,default=3)
p.add_argument("--source",choices=["all","mdn","owid","doaj","zenodo","datacite"],default="all")
a=p.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    idx=search_index.SearchIndex(Path(tmp)/"probe.sqlite3")
    try:
        started=time.monotonic()
        def logged_fetch(url,params,deadline,limit):
            path=urlsplit(url).path
            host=urlsplit(url).hostname
            try:
                raw=research.fetch(url,params,deadline,limit)
                details=""
                if host in ("doaj.org","zenodo.org","api.datacite.org"):
                    value=json.loads(raw);details=" total="+str(value.get("total",value.get("hits",{}).get("total",value.get("meta",{}).get("total","unknown"))))
                print("FETCH",host,path[:140],len(raw),"bytes"+details,flush=True)
                return raw
            except Exception as exc:
                print("FETCH FAILED",host,path[:140],type(exc).__name__,str(exc)[:180],flush=True)
                raise
        sources=public_sources.PublicSources(logged_fetch,idx)
        if a.source=="all":
            deck=research.Engine(logged_fetch,index=idx,public_sources=sources).generate(a.topic,a.count,a.lang,seconds=40)
        else:
            adapter={"mdn":sources.crawler,"owid":sources.world,"doaj":sources.journals,"zenodo":sources.zenodo,"datacite":sources.datacite}[a.source]
            articles=[]
            deadline=time.monotonic()+40
            for source,blocks in adapter.discover(a.topic,a.lang,deadline):
                idx.record((source,blocks),a.lang)
                articles.append(({**source,"required_terms":tuple(sorted(research.topic_terms(a.topic,a.lang)))},blocks))
                try:deck=research.assemble(a.topic,a.count,a.lang,articles)
                except research.InsufficientResearch:continue
                break
            else:raise research.InsufficientResearch("Independent source did not yield sufficient verified text")
        for item in deck:
            print(item["title"],item.get("source_ref",{}).get("url",""))
        print("PASS",round(time.monotonic()-started,2),"seconds",idx.stats())
    except research.InsufficientResearch as e:
        print("NO VERIFIED DECK",e.available_count,"slides supported",idx.stats())
        sys.exit(2)
    finally:idx.close()
