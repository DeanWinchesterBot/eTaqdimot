"""Durable, keyless web corpus. Hot cache remains independent and small.
A disk-backed SQLite full-text index, compressed attributed documents, canonical
keys and a bounded incoming-link signal. No user IDs, profile data or query logs.
"""
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import zlib
from pathlib import Path
from urllib.parse import urlsplit
from . import search_index, search_rank

MAX_DOCS=20_000
MAX_DISK=160*1024*1024
MAX_RAW=150_000
MAX_RESULTS=12
LANGUAGES=("uz","ru","en")

def canonical(source,language):
    from .research import norm
    u=urlsplit(source["url"])
    if u.hostname and re.fullmatch(r"(?:uz|ru|en)\.(?:wikipedia|wikibooks|wikiversity)\.org",u.hostname):
        return language+"|"+u.hostname+"|"+norm(source["title"])
    return language+"|"+source["url"]

def prepare(article,language):
    if language not in LANGUAGES or not isinstance(article,(tuple,list)) or len(article)!=2:return None
    source,blocks=article
    if not search_index.valid_source(source) or not isinstance(blocks,list):return None
    title=source.get("title")
    if not isinstance(title,str) or not 1<=len(title)<=300:return None
    # Never save request-specific attributes, arbitrary private fields, or external
    # URLs from source metadata. Preserve the renderer's attributed source fields.
    src={k:source[k] for k in ("title","url","authors","license","project","english_title","related","entity_id","lead_image","work_links","retrieved","abstract_metadata") if k in source}
    if not isinstance(src.get("authors"),str) or not src["authors"] or len(src["authors"])>3500:return None
    for k in ("project","english_title","entity_id","lead_image","retrieved"):
        if k in src and not isinstance(src[k],str):src.pop(k)
    src["related"]=[x[:180] for x in src.get("related",[])[:100] if isinstance(x,str)] if isinstance(src.get("related"),list) else []
    src["work_links"]=[list(v) for v in src.get("work_links",[])[:40] if isinstance(v,(tuple,list)) and len(v)==2 and all(isinstance(x,str) and len(x)<=180 for x in v)] if isinstance(src.get("work_links"),list) else []
    safe=[]
    for block in blocks[:80]:
        if not isinstance(block,(tuple,list)) or len(block)!=3:continue
        heading,rows,images=block
        if not isinstance(heading,str) or not isinstance(rows,list):continue
        rows=[x for x in rows[:120] if isinstance(x,str) and 7<=len(x)<=530]
        if not rows:continue
        pictures=[list(v) for v in images[:3] if isinstance(v,(tuple,list)) and len(v)==2 and all(isinstance(x,str) and len(x)<=500 for x in v)] if isinstance(images,list) else []
        safe.append((heading[:90],rows,pictures))
    while safe:
        encoded=json.dumps({"source":src,"blocks":safe,"facet":[]},ensure_ascii=False,separators=(",",":")).encode()
        if len(encoded)<=MAX_RAW:break
        safe.pop()
    if not safe:return None
    return src,safe,encoded

class WebIndex:
    def __init__(self,path,max_docs=MAX_DOCS,max_disk=MAX_DISK):
        self.path=str(path);self.max_docs=max(1,min(MAX_DOCS,int(max_docs)))
        self.lock=threading.RLock()
        self.db=sqlite3.connect(self.path,check_same_thread=False,timeout=.35)
        try:
            self.db.execute("PRAGMA page_size=4096")
            self.db.execute("PRAGMA journal_mode=DELETE")
            self.db.execute("PRAGMA cache_size=-1024")
            self.db.execute("PRAGMA temp_store=FILE")
            self.db.execute("PRAGMA mmap_size=0")
            limit=max(1_048_576,min(MAX_DISK,int(max_disk)))//4096
            self.db.execute(f"PRAGMA max_page_count={limit}")
            with self.db:
                self.db.execute("""CREATE TABLE IF NOT EXISTS documents(
                    id INTEGER PRIMARY KEY, canonical TEXT UNIQUE NOT NULL, language TEXT NOT NULL,
                    fingerprint TEXT NOT NULL, updated REAL NOT NULL, body BLOB NOT NULL)""")
                self.db.execute("CREATE INDEX IF NOT EXISTS documents_fingerprint ON documents(language,fingerprint)")
                self.db.execute("CREATE INDEX IF NOT EXISTS documents_updated ON documents(updated)")
                self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS lookup USING fts5(title, prose, tokenize='unicode61 remove_diacritics 2')")
                self.db.execute("CREATE TABLE IF NOT EXISTS edges(origin INTEGER NOT NULL,target TEXT NOT NULL,PRIMARY KEY(origin,target)) WITHOUT ROWID")
                self.db.execute("CREATE INDEX IF NOT EXISTS edge_target ON edges(target)")
                self.db.execute("CREATE TABLE IF NOT EXISTS crawler_state(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        except Exception:
            self.db.close();raise
    def record(self,article,language,facet=None):
        # A facet/partial extract must not replace a full canonical document.
        if facet:return False
        result=prepare(article,language)
        if result is None:return False
        source,blocks,raw=result
        key=canonical(source,language)
        fp=search_rank.fingerprint(blocks,language)
        title=search_index.tokens(source["title"],language)
        prose=search_index.tokens(" ".join(h+" "+" ".join(rows) for h,rows,_ in blocks),language)
        if not title or not prose:return False
        try:
            with self.lock,self.db:
                row=self.db.execute("SELECT id,fingerprint,body FROM documents WHERE canonical=?",(key,)).fetchone()
                packed=zlib.compress(raw,3)
                if row and row[1]==fp and row[2]==packed:return True
                duplicate=self.db.execute("SELECT id FROM documents WHERE language=? AND fingerprint=? AND canonical<>? LIMIT 1",(language,fp,key)).fetchone()
                if duplicate and not row:return False
                if row:
                    ident=row[0]
                    self.db.execute("DELETE FROM lookup WHERE rowid=?",(ident,))
                    self.db.execute("DELETE FROM edges WHERE origin=?",(ident,))
                    self.db.execute("UPDATE documents SET fingerprint=?,updated=?,body=? WHERE id=?",(fp,time.time(),packed,ident))
                else:
                    if self.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]>=self.max_docs:return False
                    ident=self.db.execute("INSERT INTO documents(canonical,language,fingerprint,updated,body) VALUES(?,?,?,?,?)",(key,language,fp,time.time(),packed)).lastrowid
                self.db.execute("INSERT INTO lookup(rowid,title,prose) VALUES(?,?,?)",(ident,title,prose))
                # Link signal is a local graph, not a claim to reproduce Google's PageRank.
                host=urlsplit(source["url"]).hostname or ""
                if re.fullmatch(r"(?:uz|ru|en)\.(?:wikipedia|wikibooks|wikiversity)\.org",host):
                    from .research import norm
                    targets={(ident,language+"|"+host+"|"+norm(t)) for t in source["related"] if norm(t) and norm(t)!=norm(source["title"])}
                    self.db.executemany("INSERT OR IGNORE INTO edges VALUES(?,?)",targets)
            return True
        except sqlite3.Error:return False
    @staticmethod
    def decode(packed):
        z=zlib.decompressobj()
        raw=z.decompress(packed,MAX_RAW+1)
        if len(raw)>MAX_RAW or z.unconsumed_tail or not z.eof:return None
        record=json.loads(raw)
        return record if isinstance(record,dict) and search_index.valid_source(record.get("source")) else None
    def search(self,query,language,limit=8):
        words=list(dict.fromkeys(search_index.tokens(query,language).split()))[:14]
        if language not in LANGUAGES or not words or len(query)>200:return []
        escaped=['"'+w.replace('"','')+'"' for w in words]
        found={}
        try:
            with self.lock:
                # Strong lexical match first, broad recall second, no raw FTS syntax.
                for match in (" AND ".join(escaped)," OR ".join(escaped)):
                    rows=self.db.execute("""SELECT d.id,d.body,d.updated,bm25(lookup,5,1),d.fingerprint,
                          (SELECT COUNT(*) FROM edges e WHERE e.target=d.canonical)
                          FROM lookup JOIN documents d ON d.id=lookup.rowid
                          WHERE lookup MATCH ? AND d.language=? ORDER BY rank LIMIT 32""",(match,language)).fetchall()
                    for ident,packed,updated,bm,fp,links in rows:found.setdefault(ident,(packed,updated,bm,fp,links))
                    if len(found)>=32:break
            ranked=[]
            for packed,updated,bm,fp,links in list(found.values())[:48]:
                rec=self.decode(packed)
                if not rec:continue
                score=search_rank.document_score(query,rec,language,bm,updated,time.time())
                # Links only break ties; relevance always dominates.
                score+=min(.6,.08*links)
                ranked.append((score,updated,fp,rec))
            ranked.sort(key=lambda x:(x[0],x[1]),reverse=True)
            seen=set();out=[]
            for _,_,fp,rec in ranked:
                if fp in seen:continue
                seen.add(fp);out.append(rec)
                if len(out)>=max(1,min(MAX_RESULTS,int(limit))):break
            return out
        except (sqlite3.Error,ValueError,TypeError,zlib.error):return []
    def get_state(self,key):
        with self.lock:
            row=self.db.execute("SELECT value FROM crawler_state WHERE key=?",(key,)).fetchone()
        return json.loads(row[0]) if row else None
    def set_state(self,key,value):
        encoded=json.dumps(value,ensure_ascii=False)
        if len(encoded)>200_000:raise ValueError("Crawler state too large")
        with self.lock,self.db:
            self.db.execute("INSERT INTO crawler_state VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,encoded))
    def stats(self):
        with self.lock:
            n=self.db.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            counts=dict(self.db.execute("SELECT language,COUNT(*) FROM documents GROUP BY language"))
            size=self.db.execute("PRAGMA page_count").fetchone()[0]*4096
            edges=self.db.execute("SELECT COUNT(*) FROM edges").fetchone()[0]
            return {"documents":n,"languages":counts,"disk_bytes":size,"incoming_links":edges,"max_documents":self.max_docs,"max_disk_bytes":MAX_DISK}
    def close(self):
        with self.lock:self.db.close()

class CombinedIndex:
    """Retains v39 behavior while reusing the larger corpus when sources go offline."""
    def __init__(self,hot,corpus):self.hot=hot;self.corpus=corpus
    def record(self,article,language,facet=None):
        a=self.hot.record(article,language,facet)
        b=self.corpus.record(article,language,facet)
        return a or b
    def search(self,query,language,limit=8):
        combined=self.corpus.search(query,language,limit=12)+self.hot.search(query,language,limit=12)
        ranked=[];seen=set()
        for i,record in enumerate(combined):
            try:
                fp=search_rank.fingerprint(record["blocks"],language)
                if fp in seen:continue
                seen.add(fp)
                ranked.append((search_rank.document_score(query,record,language)+.4/(i+1),record))
            except (ValueError,TypeError,KeyError):continue
        ranked.sort(key=lambda pair:pair[0],reverse=True)
        return [r for _,r in ranked[:max(1,min(MAX_RESULTS,limit))]]
    def remember_links(self,links):return self.hot.remember_links(links)
    def frontier(self,*args,**kwargs):return self.hot.frontier(*args,**kwargs)
    def image_names(self,query,language,limit=3):
        from .research import topic_terms,covers
        wanted=topic_terms(query,language)
        if not wanted:return []
        out=[]
        for rec in self.search(query,language,limit=8):
            src=rec["source"]
            for _,_,images in rec["blocks"]:
                for name,caption in images:
                    if isinstance(name,str) and isinstance(caption,str) and covers(wanted,caption,language) and re.search(r"\.(?:jpe?g|png|svg)$",name,re.I):out.append(name)
            name=src.get("lead_image","")
            if name and covers(wanted,src["title"],language):out.append(name)
        return list(dict.fromkeys(out))[:limit]
    def stats(self):
        return {**self.hot.stats(),"durable_corpus":self.corpus.stats()}
    def close(self):
        self.hot.close();self.corpus.close()

def corpus_path(db_path):
    if db_path==":memory:":return ":memory:"
    return os.environ.get("RESEARCH_CORPUS_PATH") or str(Path(db_path).resolve().parent/"etaqdimot_web_corpus_v40.sqlite3")

def open_combined(db_path):
    hot=search_index.open_index(db_path)
    if os.environ.get("RESEARCH_CORPUS","1")!="1":return hot
    try:return CombinedIndex(hot,WebIndex(corpus_path(db_path)))
    except (sqlite3.Error,OSError,ValueError):return hot
