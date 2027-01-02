"""Opt-in real network diagnostic, independent of Telegram, AI keys and user data."""
import argparse, tempfile, time, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research, search_index, public_sources
p=argparse.ArgumentParser()
p.add_argument("topic")
p.add_argument("--lang",choices=["uz","en","ru"],default="uz")
p.add_argument("--count",type=int,default=3)
a=p.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    idx=search_index.SearchIndex(Path(tmp)/"probe.sqlite3")
    try:
        started=time.monotonic()
        deck=research.Engine(index=idx,public_sources=public_sources.PublicSources(research.fetch)).generate(a.topic,a.count,a.lang,seconds=40)
        for item in deck:
            print(item["title"],item.get("source_ref",{}).get("url",""))
        print("PASS",round(time.monotonic()-started,2),"seconds",idx.stats())
    except research.InsufficientResearch as e:
        print("NO VERIFIED DECK",e.available_count,"slides supported",idx.stats())
        sys.exit(2)
    finally:idx.close()
