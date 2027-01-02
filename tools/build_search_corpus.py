"""Build or inspect the separate local index. No Telegram token or AI keys."""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot.web_index import WebIndex
from etaqdimot.corpus_crawler import CorpusCrawler
from etaqdimot import research, public_sources

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",required=True,type=Path)
    sub=p.add_subparsers(dest="command",required=True)
    crawl=sub.add_parser("crawl")
    crawl.add_argument("--languages",default="uz,ru,en")
    crawl.add_argument("--pages",type=int,default=20,help="per language, max 1000")
    crawl.add_argument("--seconds",type=int,default=120,help="per language")
    crawl.add_argument("--project",choices=["wikipedia","wikibooks","wikiversity"],default="wikipedia")
    crawl.add_argument("--start",default="")
    crawl.add_argument("--seed",action="append",default=[])
    sites=sub.add_parser("site")
    sites.add_argument("host",choices=["developer.mozilla.org","ourworldindata.org"])
    sites.add_argument("--lang",choices=["en","ru"],default="en");sites.add_argument("--pages",type=int,default=10)
    discover=sub.add_parser("discover",help="collect open sources about an arbitrary term")
    discover.add_argument("topic");discover.add_argument("--lang",choices=["uz","ru","en"],default="uz")
    find=sub.add_parser("search")
    find.add_argument("topic");find.add_argument("--lang",choices=["uz","ru","en"],default="uz")
    find.add_argument("--count",type=int,default=0,help="also verify an offline deck of this size")
    sub.add_parser("stats")
    a=p.parse_args()
    a.db.parent.mkdir(parents=True,exist_ok=True)
    index=WebIndex(a.db)
    try:
        if a.command=="crawl":
            crawler=CorpusCrawler(index)
            for lang in a.languages.split(","):
                print(json.dumps(crawler.crawl(lang,a.project,a.pages,a.seconds,a.seed,a.start),ensure_ascii=False),flush=True)
        elif a.command=="site":
            print(json.dumps(CorpusCrawler(index).crawl_site(a.host,a.lang,a.pages),ensure_ascii=False))
        elif a.command=="discover":
            engine=research.Engine(index=index,public_sources=public_sources.PublicSources(research.fetch))
            try:
                deck=engine.generate(a.topic,3,a.lang,seconds=40)
                print("Verified online deck:",len(deck))
            except research.InsufficientResearch as e:print("No verified deck:",e.available_count)
        elif a.command=="search":
            before=time.monotonic()
            records=index.search(a.topic,a.lang)
            for rec in records:print(rec["source"]["title"],rec["source"]["url"])
            print("results",len(records),"seconds",round(time.monotonic()-before,3))
            if a.count:
                # Deliberately block network: offline index must stand on its own.
                engine=research.Engine(lambda *a: (_ for _ in ()).throw(RuntimeError("offline")),index=index)
                deck=engine.generate(a.topic,a.count,a.lang,seconds=12)
                print("Verified offline deck:",len(deck))
        print(json.dumps(index.stats(),ensure_ascii=False))
    finally:index.close()
if __name__=="__main__":main()
