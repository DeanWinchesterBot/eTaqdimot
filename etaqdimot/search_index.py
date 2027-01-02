"""eTaqdimot's small, independently ranked, persistent document index.
No provider keys. Only explicitly licensed documents from registered sources.
No user queries, user IDs, profile data, or pictures are persisted here.
"""
import json
import hashlib
import sqlite3
import time
import threading
import os
import re
from urllib.parse import urlsplit

MAX_DOCUMENTS = 96
MAX_PAYLOAD = 2_500_000
MAX_DOCUMENT = 150_000
MAX_DISK_PAGES = 2048  # 8 MiB at 4096-byte pages
TTL = 30 * 86400
LICENSE_RE = re.compile(r"https://creativecommons\.org/(?:licenses/(?:by|by-sa)/(?:2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/?")

def allowed_license(value):
    if not isinstance(value,str):return False
    return bool(LICENSE_RE.fullmatch(value))

def valid_source(source):
    if not isinstance(source,dict) or not allowed_license(source.get("license")):return False
    try:
        u=urlsplit(source["url"])
        if u.scheme!="https" or u.username or u.password or u.port not in (None,443):return False
        if re.fullmatch(r"(?:uz|ru|en)\.(?:wikipedia|wikibooks|wikiversity)\.org",u.hostname or ""):
            return bool(re.fullmatch(r"/wiki/Special:PermanentLink/[0-9]+",u.path)) and not u.query and not u.fragment
        if u.hostname=="developer.mozilla.org":
            from .public_sources import mdn_url
            return mdn_url(source["url"]) is not None
        if u.hostname=="europepmc.org":
            return bool(re.fullmatch(r"/articles/PMC[0-9]+",u.path)) and not u.query and not u.fragment
        return False
    except (KeyError,TypeError,ValueError):return False

def tokens(value,language):
    # Import lazily: research owns the shared language/morphology implementation.
    from .research import topic_terms
    return " ".join(sorted(topic_terms(value,language)))

class SearchIndex:
    def __init__(self,path,clock=time.time,max_documents=MAX_DOCUMENTS,max_payload=MAX_PAYLOAD):
        self.lock=threading.RLock()
        self.clock=clock
        self.max_documents=max(1,min(MAX_DOCUMENTS,int(max_documents)))
        self.max_payload=max(100_000,min(MAX_PAYLOAD,int(max_payload)))
        self.db=sqlite3.connect(path,check_same_thread=False,timeout=5)
        try:
            self.db.execute("PRAGMA page_size=4096")
            self.db.execute(f"PRAGMA max_page_count={MAX_DISK_PAGES}")
            self.db.execute("PRAGMA journal_mode=DELETE")
            self.db.execute("PRAGMA cache_size=-512")
            self.db.execute("PRAGMA temp_store=MEMORY")
            with self.db:
                self.db.execute("CREATE TABLE IF NOT EXISTS docs (id TEXT PRIMARY KEY, language TEXT NOT NULL, body TEXT NOT NULL, bytes INTEGER NOT NULL, updated REAL NOT NULL)")
                self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(doc_id UNINDEXED, language UNINDEXED, block_no UNINDEXED, title, heading, prose, tokenize='unicode61 remove_diacritics 2')")
                self._prune()
        except Exception:
            self.db.close()
            raise
    def _delete(self,doc_id):
        self.db.execute("DELETE FROM passages WHERE doc_id=?",(doc_id,))
        self.db.execute("DELETE FROM docs WHERE id=?",(doc_id,))
    def _prune(self):
        for (doc_id,) in self.db.execute("SELECT id FROM docs WHERE updated<=?",(self.clock()-TTL,)).fetchall():self._delete(doc_id)
        while True:
            count,size=self.db.execute("SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM docs").fetchone()
            if count<=self.max_documents and size<=self.max_payload:break
            row=self.db.execute("SELECT id FROM docs ORDER BY updated,id LIMIT 1").fetchone()
            if not row:break
            self._delete(row[0])
    def record(self,article,language,facet=None):
        if language not in ("uz","ru","en"):return False
        source,blocks=article
        if not valid_source(source) or not isinstance(blocks,list) or not blocks:return False
        # Retain only original source data; never persist query-specific flags.
        source={k:source[k] for k in ("title","url","authors","license","project","english_title","related","entity_id","lead_image","work_links","retrieved") if k in source}
        if not isinstance(source.get("title"),str) or not source["title"]:return False
        safe=[]
        for heading,rows,images in blocks[:90]:
            if not isinstance(heading,str) or not isinstance(rows,list):continue
            rows=[x[:530] for x in rows[:160] if isinstance(x,str) and 0<len(x)<=530]
            if not rows:continue
            safe.append((heading[:90],rows,images[:3] if isinstance(images,list) else []))
        if not safe:return False
        # Bounded corpus, never truncate at an arbitrary point in a source sentence.
        body=""
        while safe:
            body=json.dumps({"source":source,"blocks":safe,"facet":list(facet or ())},ensure_ascii=False,separators=(",",":"))
            if len(body.encode("utf-8"))<=MAX_DOCUMENT:break
            safe.pop()
        if not safe:return False
        size=len(body.encode("utf-8"))
        if size>self.max_payload:return False
        doc_id=hashlib.sha256(json.dumps([source["url"],language,facet],ensure_ascii=False).encode()).hexdigest()
        try:
            with self.lock,self.db:
                self._delete(doc_id)
                self.db.execute("INSERT INTO docs VALUES(?,?,?,?,?)",(doc_id,language,body,size,self.clock()))
                title=tokens(source["title"],language)
                self.db.executemany("INSERT INTO passages VALUES(?,?,?,?,?,?)",[(doc_id,language,i,title,tokens(h,language),tokens(" ".join(rows),language)) for i,(h,rows,_) in enumerate(safe)])
                self._prune()
            return True
        except sqlite3.Error:
            # Database full, unavailable FTS or transient I/O never blocks deck generation.
            return False
    def search(self,query,language,limit=6):
        words=tokens(query,language).split()[:18]
        if not words or language not in ("uz","ru","en"):return []
        # FTS syntax is constructed from normalized alphabetic tokens, never from raw input.
        match=" OR ".join('"'+w.replace('"','')+'"' for w in words)
        try:
            with self.lock:
                rows=self.db.execute("""SELECT doc_id,block_no,bm25(passages,0,0,0,4,2,1) AS score
                    FROM passages WHERE passages MATCH ? AND language=? ORDER BY score LIMIT 100""",(match,language)).fetchall()
                ids=list(dict.fromkeys(row[0] for row in rows))[:max(1,min(12,limit))]
                results=[]
                for doc_id in ids:
                    row=self.db.execute("SELECT body FROM docs WHERE id=? AND updated>?",(doc_id,self.clock()-TTL)).fetchone()
                    if not row:continue
                    record=json.loads(row[0])
                    if not valid_source(record.get("source")):continue
                    results.append(record)
                return results
        except (sqlite3.Error,ValueError,TypeError):return []
    def stats(self):
        with self.lock:
            n,b=self.db.execute("SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM docs WHERE updated>?",(self.clock()-TTL,)).fetchone()
            return {"documents":n,"bytes":b,"disk_pages":self.db.execute("PRAGMA page_count").fetchone()[0]}
    def close(self):
        with self.lock:self.db.close()

def open_index(db_path):
    if db_path==":memory:":return SearchIndex(":memory:")
    return SearchIndex(os.path.join(os.path.dirname(os.path.abspath(db_path)),"etaqdimot_search_v38.sqlite3"))
