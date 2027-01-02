"""Optional in-process private engine; public bot retains the stable local fallback.
No install, private token, user profile transfer or network service is required.
"""
import os
from pathlib import Path
from . import research

def open_private(db_path, environ=os.environ):
    if environ.get("RESEARCH_PRIVATE_ENGINE","0")!="1":return None
    try:
        from eta_search import SearchEngine
        directory=environ.get("RESEARCH_PRIVATE_DATA") or str(Path(db_path).resolve().parent/"private_search")
        return SearchEngine(directory)
    except (ImportError,OSError,RuntimeError,ValueError) as e:
        print("Private Search: unavailable; built-in engine retained",type(e).__name__)
        return None

def generate(private,local,topic,count,lang,seconds,extra_info=""):
    if private is None:
        return local.generate(topic,count,lang,seconds,extra_info=extra_info) if extra_info else local.generate(topic,count,lang,seconds)
    import time
    from eta_search.research import InsufficientResearch
    started=time.monotonic()
    try:return private.generate(topic,count,lang,seconds,extra_info)
    except InsufficientResearch as exc:
        remaining=seconds-(time.monotonic()-started)
        if remaining>=6:
            try:return local.generate(topic,count,lang,remaining,extra_info=extra_info) if extra_info else local.generate(topic,count,lang,remaining)
            except research.InsufficientResearch as backup:
                raise research.InsufficientResearch(str(backup),max(exc.available_count,backup.available_count)) from None
        raise research.InsufficientResearch(str(exc),exc.available_count) from None
