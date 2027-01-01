"""Small persistent budgets and bounded stock-search cache; no credentials in storage."""
import hashlib
import json
import math
import time
import threading
from email.utils import parsedate_to_datetime

def retry_after(headers, now, default=60):
    try:
        value=headers.get("Retry-After")
        if value is None:return default
        try: seconds=float(value)
        except (ValueError,TypeError): seconds=parsedate_to_datetime(value).timestamp()-now
        if not math.isfinite(seconds):return default
        return max(1,min(86400,math.ceil(seconds)))
    except (TypeError,ValueError,OverflowError,AttributeError):return default

class Budget:
    def __init__(self,db,lock,clock=time):
        self.db,self.lock,self.clock=db,lock,clock
    def reserve(self,name,cost=1):
        # UTC day; fixed keys and small JSON records in existing settings.
        now=self.clock.time()
        day=time.strftime("%Y-%m-%d",time.gmtime(now))
        month=day[:7]
        minute=int(now//60)
        hour=int(now//3600)
        caps={"openrouter":(18,50,None,None), "cloudflare":(None,3500,None,None),
              "pixabay":(90,None,None,None),"pexels":(None,None,180,19000)}
        if name not in caps:return True
        key="provider_budget_v33_"+name
        periods=(minute,day,hour,month)
        with self.lock,self.db:
            if name=="cloudflare":
                row=self.db.execute("SELECT value FROM settings WHERE key='image_gen_quota'").fetchone()
                try:
                    img=json.loads(row[0]) if row else {}
                    if img.get("day")==day and img.get("blocked"):return False
                except (ValueError,TypeError,AttributeError):pass
            row=self.db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
            try: old=json.loads(row[0]) if row else []
            except (ValueError,TypeError):old=[]
            counts=[]
            for i,(period,cap) in enumerate(zip(periods,caps[name])):
                try: n=max(0,int(old[i][1])) if old[i][0]==period else 0
                except (IndexError,TypeError,ValueError):n=0
                if cap is not None and n+cost>cap:return False
                counts.append([period,n+cost if cap is not None else 0])
            self.db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(key,json.dumps(counts)))
            return True

def text_cost(model,prompt,tokens):
    if model=="@cf/google/gemma-4-26b-a4b-it":
        # Conservative estimate: UTF-8 byte count as an input-token bound.
        return max(1,math.ceil(((len(prompt.encode("utf-8"))+64)*9091+tokens*27273)/1_000_000))
    # Explicit custom models have unknown rates; don't assume a cheaper model.
    return 500

class StockSearch:
    def __init__(self,db,lock,budget,clock=time):
        self.db,self.lock,self.budget,self.clock=db,lock,budget,clock
        self.gates={name:threading.Lock() for name in ("pixabay","pexels")}
        self.until={}
        with lock,db:
            db.execute("CREATE TABLE IF NOT EXISTS stock_search_cache_v33 (key TEXT PRIMARY KEY, expires REAL, value TEXT)")
    def get(self,name,query,fetch):
        key=hashlib.sha256((name+"\0"+query.strip().casefold()).encode()).hexdigest()
        # Serialize same-provider searches; cache hits avoid quota even during cooldown.
        with self.gates[name]:
            now=self.clock.time()
            with self.lock:
                row=self.db.execute("SELECT value FROM stock_search_cache_v33 WHERE key=? AND expires>?",(key,now)).fetchone()
            if row:
                try:return json.loads(row[0])
                except (ValueError,TypeError):pass
            if self.until.get(name,0)>now or not self.budget.reserve(name):return []
            try:
                response=fetch()
                status=getattr(response,"status_code",200)
                if status!=200:
                    delay=3600 if status in (401,403) else retry_after(getattr(response,"headers",{}),now,60 if status==429 else 30)
                    self.until[name]=now+delay
                    print(f"Rasm API {name}: HTTP {status}; {delay}s tanaffus")
                    return []
                body=response.json()
                if not isinstance(body,dict):return []
                rows=body.get("hits" if name=="pixabay" else "photos",[])
                if not isinstance(rows,list):return []
                result=[]
                for p in rows[:15]:
                    if not isinstance(p,dict):continue
                    url=(p.get("webformatURL") or p.get("largeImageURL")) if name=="pixabay" else (p.get("src") or {}).get("large")
                    if not isinstance(url,str) or not url.startswith("https://"):continue
                    result.append([str(p.get("tags" if name=="pixabay" else "alt",""))[:400],url[:600],
                                   str(p.get("user" if name=="pixabay" else "photographer",""))[:100],
                                   str(p.get("pageURL" if name=="pixabay" else "url",""))[:600]])
                with self.lock,self.db:
                    self.db.execute("DELETE FROM stock_search_cache_v33 WHERE expires<=?",(now,))
                    self.db.execute("INSERT OR REPLACE INTO stock_search_cache_v33 VALUES(?,?,?)",(key,now+86400,json.dumps(result,ensure_ascii=False)))
                    self.db.execute("DELETE FROM stock_search_cache_v33 WHERE key NOT IN (SELECT key FROM stock_search_cache_v33 ORDER BY expires DESC LIMIT 256)")
                return result
            except Exception:
                self.until[name]=now+15
                return []
