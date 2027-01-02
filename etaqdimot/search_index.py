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
from . import search_rank

MAX_DOCUMENTS = 128
MAX_PAYLOAD = 4_000_000
MAX_DOCUMENT = 150_000
MAX_DISK_PAGES = 4096  # 16 MiB at 4096-byte pages
MAX_FRONTIER = 1600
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
        if u.hostname in ("developer.mozilla.org","ourworldindata.org"):
            from .public_sources import site_url
            return site_url(source["url"],u.hostname) is not None
        if u.hostname=="doaj.org":
            return bool(re.fullmatch(r"/article/[a-f0-9]{32}",u.path)) and not u.query and not u.fragment and source.get("abstract_metadata") is True and source.get("license")=="https://creativecommons.org/publicdomain/zero/1.0/"
        if u.hostname=="zenodo.org":
            return bool(re.fullmatch(r"/records/[1-9][0-9]{0,15}",u.path)) and not u.query and not u.fragment and source.get("abstract_metadata") is True and source.get("license")=="https://creativecommons.org/publicdomain/zero/1.0/"
        if u.hostname=="doi.org":
            return bool(re.fullmatch(r"/10\.[0-9]{4,9}/[A-Za-z0-9._~()/:+-]{1,180}",u.path)) and not u.query and not u.fragment and source.get("project")=="api.datacite.org" and source.get("abstract_metadata") is True and source.get("license")=="https://creativecommons.org/publicdomain/zero/1.0/"
        if u.hostname=="europepmc.org":
            return bool(re.fullmatch(r"/articles/PMC[0-9]+",u.path)) and not u.query and not u.fragment
        return False
    except (KeyError,TypeError,ValueError):return False

def tokens(value,language):
    # Import lazily: research owns the shared language/morphology implementation.
    return " ".join(search_rank.ordered_terms(value,language))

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
            self.db.execute("PRAGMA cache_size=-768")
            self.db.execute("PRAGMA temp_store=MEMORY")
            with self.db:
                self.db.execute("CREATE TABLE IF NOT EXISTS docs (id TEXT PRIMARY KEY, language TEXT NOT NULL, body TEXT NOT NULL, bytes INTEGER NOT NULL, updated REAL NOT NULL)")
                self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(doc_id UNINDEXED, language UNINDEXED, block_no UNINDEXED, title, heading, prose, tokenize='unicode61 remove_diacritics 2')")
                self.db.execute("CREATE TABLE IF NOT EXISTS frontier (url TEXT PRIMARY KEY, label TEXT NOT NULL, updated REAL NOT NULL)")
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
        self.db.execute("DELETE FROM frontier WHERE updated<=?",(self.clock()-TTL,))
        self.db.execute("DELETE FROM frontier WHERE url NOT IN (SELECT url FROM frontier ORDER BY updated DESC,url LIMIT ?)",(MAX_FRONTIER,))
    def record(self,article,language,facet=None):
        if language not in ("uz","ru","en"):return False
        source,blocks=article
        if not valid_source(source) or not isinstance(blocks,list) or not blocks:return False
        # Retain only original source data; never persist query-specific flags.
        source={k:source[k] for k in ("title","url","authors","license","project","english_title","related","entity_id","lead_image","work_links","retrieved","abstract_metadata") if k in source}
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
    def search(self,query,language,limit=8):
        words=list(dict.fromkeys(tokens(query,language).split()))[:18]
        if not words or language not in ("uz","ru","en"):return []
        match=" OR ".join('"'+w.replace('"','')+'"' for w in words)
        try:
            with self.lock:
                rows=self.db.execute("""SELECT doc_id,block_no,bm25(passages,0,0,0,4,2,1) AS score
                    FROM passages WHERE passages MATCH ? AND language=? ORDER BY score LIMIT 600""",(match,language)).fetchall()
                # Distinct documents first, not 100 passages from one long article.
                best={}
                for doc_id,_,score in rows:best.setdefault(doc_id,score)
                candidates=[]
                for doc_id,score in list(best.items())[:24]:
                    row=self.db.execute("SELECT body,updated FROM docs WHERE id=? AND updated>?",(doc_id,self.clock()-TTL)).fetchone()
                    if not row:continue
                    record=json.loads(row[0])
                    if not valid_source(record.get("source")):continue
                    merit=search_rank.document_score(query,record,language,score,row[1],self.clock())
                    candidates.append((merit,row[1],record))
                candidates.sort(key=lambda x:(x[0],x[1]),reverse=True)
                results=[]; fingerprints=set()
                for _,_,record in candidates:
                    fingerprint=search_rank.fingerprint(record["blocks"],language)
                    if fingerprint in fingerprints:continue
                    fingerprints.add(fingerprint);results.append(record)
                    if len(results)>=max(1,min(12,limit)):break
                return results
        except (sqlite3.Error,ValueError,TypeError):return []
    def remember_links(self,links):
        from .public_sources import site_url
        safe=[]
        for url,label in links[:200]:
            if not isinstance(url,str) or not isinstance(label,str) or len(url)>512:continue
            if not site_url(url,urlsplit(url).hostname):continue
            safe.append((url,label[:100],self.clock()))
        if not safe:return
        try:
            with self.lock,self.db:
                self.db.executemany("INSERT INTO frontier VALUES(?,?,?) ON CONFLICT(url) DO UPDATE SET label=CASE WHEN excluded.label='' THEN frontier.label ELSE excluded.label END,updated=excluded.updated",safe)
                self.db.execute("DELETE FROM frontier WHERE url NOT IN (SELECT url FROM frontier ORDER BY updated DESC,url LIMIT ?)",(MAX_FRONTIER,))
        except sqlite3.Error:pass
    def frontier(self,query,language,host,limit=30):
        from .public_sources import site_url
        try:
            with self.lock:
                rows=self.db.execute("SELECT url,label FROM frontier WHERE updated>?",(self.clock()-TTL,)).fetchall()
            ranked=[(search_rank.url_score(query,url,label,language),url,label) for url,label in rows if urlsplit(url).hostname==host and site_url(url,host)]
            ranked.sort(reverse=True)
            return [(url,label) for score,url,label in ranked[:limit] if score>0]
        except (sqlite3.Error,ValueError,TypeError):return []
    def image_names(self,query,language,limit=3):
        from .research import topic_terms,covers
        wanted=topic_terms(query,language)
        if not wanted:return []
        found=[]
        for record in self.search(query,language,limit=6):
            source=record["source"]
            for _,_,images in record["blocks"]:
                for name,caption in images:
                    if isinstance(name,str) and isinstance(caption,str) and covers(wanted,caption,language) and re.search(r"\.(?:jpe?g|png|svg)$",name,re.I):found.append(name)
            lead=source.get("lead_image","")
            if lead and covers(wanted,source["title"],language):found.append(lead)
        return list(dict.fromkeys(found))[:limit]
    def stats(self):
        with self.lock:
            n,b=self.db.execute("SELECT COUNT(*),COALESCE(SUM(bytes),0) FROM docs WHERE updated>?",(self.clock()-TTL,)).fetchone()
            return {"documents":n,"bytes":b,"disk_pages":self.db.execute("PRAGMA page_count").fetchone()[0],"known_urls":self.db.execute("SELECT COUNT(*) FROM frontier WHERE updated>?",(self.clock()-TTL,)).fetchone()[0]}
    def close(self):
        with self.lock:self.db.close()

def open_index(db_path):
    if db_path==":memory:":return SearchIndex(":memory:")
    return SearchIndex(os.path.join(os.path.dirname(os.path.abspath(db_path)),"etaqdimot_search_v38.sqlite3"))
