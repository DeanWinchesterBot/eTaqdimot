"""Small persistent cache of already verified public documentary images.
No user uploads, personal data, raw queries or generated images.
"""
import json
import re
import sqlite3
import threading
import time
from urllib.parse import urlsplit

MAX_BYTES=512*1024
MAX_PAGES=8192 # 32 MiB; SQLite temporary journal not included
MAX_ENTRIES=96
TTL=7*86400

def valid_credit(credit):
    if not isinstance(credit,dict):return False
    try:
        u=urlsplit(credit['source'])
        if u.scheme!='https' or u.hostname!='commons.wikimedia.org' or u.username or u.password or u.port not in (None,443):return False
        if u.path!='/' or not re.fullmatch(r'curid=[1-9][0-9]{0,15}',u.query) or u.fragment:return False
        return bool(re.fullmatch(r'(?:PUBLIC DOMAIN|CC0(?: 1\.0)?|CC BY(?:-SA)? (?:[1234]\.0|2\.5))',credit['license'])) and all(isinstance(credit.get(k),str) and len(credit[k])<=240 for k in ('artist','title','license_url'))
    except (KeyError,TypeError,ValueError):return False

class PhotoStore:
    def __init__(self,path,clock=time.time):
        self.clock=clock;self.lock=threading.RLock()
        self.db=sqlite3.connect(path,timeout=.35,check_same_thread=False)
        try:
            self.db.execute("PRAGMA page_size=4096")
            self.db.execute(f"PRAGMA max_page_count={MAX_PAGES}")
            self.db.execute("PRAGMA journal_mode=DELETE")
            self.db.execute("PRAGMA cache_size=-512")
            self.db.execute("PRAGMA temp_store=FILE")
            with self.db:
                self.db.execute("CREATE TABLE IF NOT EXISTS photos(name TEXT PRIMARY KEY, jpeg BLOB NOT NULL, credit TEXT NOT NULL, expires REAL NOT NULL, touched REAL NOT NULL)")
                self.db.execute("DELETE FROM photos WHERE expires<=?",(self.clock(),))
        except Exception:self.db.close();raise
    def get(self,name):
        try:
            with self.lock,self.db:
                now=self.clock()
                row=self.db.execute("SELECT jpeg,credit FROM photos WHERE name=? AND expires>?",(name,now)).fetchone()
                if not row:return None
                raw,credit=row[0],json.loads(row[1])
                if not isinstance(raw,bytes) or len(raw)>MAX_BYTES or not raw.startswith(b"\xff\xd8") or not valid_credit(credit):return None
                self.db.execute("UPDATE photos SET touched=? WHERE name=?",(now,name))
                return raw,credit
        except (sqlite3.Error,ValueError,TypeError):return None
    def put(self,name,item):
        raw,credit=item
        if not isinstance(name,str) or not 1<=len(name)<=180 or not isinstance(raw,bytes) or not 1000<=len(raw)<=MAX_BYTES or not raw.startswith(b"\xff\xd8") or not valid_credit(credit):return False
        try:
            with self.lock,self.db:
                now=self.clock()
                self.db.execute("DELETE FROM photos WHERE expires<=?",(now,))
                # Evict before inserting to leave room even at the hard page cap.
                while True:
                    n,total=self.db.execute("SELECT COUNT(*),COALESCE(SUM(length(jpeg)),0) FROM photos WHERE name<>?",(name,)).fetchone()
                    if n<MAX_ENTRIES and total+len(raw)<24*1024*1024:break
                    self.db.execute("DELETE FROM photos WHERE name=(SELECT name FROM photos WHERE name<>? ORDER BY touched LIMIT 1)",(name,))
                self.db.execute("INSERT OR REPLACE INTO photos VALUES(?,?,?,?,?)",(name,raw,json.dumps(credit,ensure_ascii=False),now+TTL,now))
            return True
        except sqlite3.Error:return False
    def close(self):
        with self.lock:self.db.close()
