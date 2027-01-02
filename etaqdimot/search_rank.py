"""Small, deterministic relevance signals; no model, no proprietary ranking code."""
import re
import hashlib
from urllib.parse import unquote,urlsplit

def ordered_terms(text,lang):
    from .research import query_words,stem,STOP,GENERIC_WORDS
    return [stem(w,lang) for w in query_words(text,lang) if len(w)>2 and w not in STOP and w not in GENERIC_WORDS]

def coverage(wanted,value,lang):
    from .research import term_match
    found=set(ordered_terms(value,lang))
    return sum(term_match(word,found,lang) for word in wanted)/max(1,len(wanted))

def phrase_match(query,value,lang):
    q=ordered_terms(query,lang); t=ordered_terms(value,lang)
    return bool(q) and any(t[i:i+len(q)]==q for i in range(len(t)-len(q)+1))

def fingerprint(blocks,lang):
    # Ignore heading/URL aliases and formatting for exact text duplicates.
    from .research import norm
    return hashlib.sha256("\n".join(norm(row) for _,rows,_ in blocks for row in rows).encode()).hexdigest()

def document_score(query,record,lang,bm25=0.0,updated=0,now=0):
    wanted=set(ordered_terms(query,lang))
    if not wanted:return -1
    source=record["source"];title=source["title"]
    title_cover=coverage(wanted,title,lang)
    top=0
    for heading,rows,_ in record["blocks"]:
        # Ask for a matching passage, rather than all words somewhere in a huge page.
        for i in range(0,len(rows),3):
            top=max(top,coverage(wanted,title+" "+heading+" "+" ".join(rows[i:i+3]),lang))
    phrase=phrase_match(query,title,lang)
    # Query coverage dominates frequency; the BM25 signal is bounded.
    lexical=min(2,max(0,-bm25))
    # Recency is a weak discovery-date signal only for explicitly fresh queries.
    fresh=bool(re.search(r"\b(?:latest|recent|newest|hozirgi|so.nggi|yangi|последние|новейшие|актуальные)\b",query,re.I))
    recency=max(0,1-(now-updated)/86400/30) if fresh and updated else 0
    return 8*top+5*title_cover+3*phrase+lexical+.25*recency

def url_score(query,url,label,lang):
    path=unquote(urlsplit(url).path)
    # Ignore routing words and rank navigation by query/URL/title.
    value=re.sub(r"[/_.-]+"," ",path)+" "+label
    wanted=set(ordered_terms(query,lang))
    leaf=re.sub(r"[_-]+"," ",path.rstrip("/").split("/")[-1])
    return 4*coverage(wanted,value,lang)+2*phrase_match(query,label,lang)+coverage(wanted,leaf,lang)+.5*coverage(wanted,re.sub(r"[/_.-]+"," ",path),lang)
