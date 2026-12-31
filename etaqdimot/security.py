"""Lightweight defensive controls: bounded rate state, aggregate audit, trusted imports."""
from collections import Counter
import io
import re
import threading
import time
import zipfile
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit

MB=1024*1024
LABELS={
    "api_auth":"API ruxsati rad etildi", "api_rate":"API tezlik limiti",
    "api_busy":"API ulanish limiti", "api_invalid":"Noto'g'ri API so'rovi",
    "promo_failed":"Promokod rad etildi", "promo_limit":"Promokod limiti",
    "admin_denied":"Admin ruxsati rad etildi", "import_denied":"Xavfli shablon rad etildi",
    "restore_denied":"Tiklash tasdig'i rad etildi", "restore_done":"Baza tiklandi",
    "bot_denied":"Bot ruxsati rad etildi", "file_limit":"Fayl limiti", "bot_rate":"Bot tezlik limiti"}
class Monitor:
    """Fixed keys; no IP, raw requests, messages, credentials or user IDs."""
    def __init__(self):
        self.lock=threading.Lock();self.pending=Counter()
    def record(self,event):
        if event in LABELS:
            with self.lock:self.pending[event]+=1
    def flush(self,db,db_lock):
        with self.lock:
            batch=dict(self.pending);self.pending.clear()
        if not batch:return
        try:
            with db_lock:
                try:
                    db.executemany("INSERT INTO security_daily(day,event,n) VALUES(date('now','+5 hours'),?,?) ON CONFLICT(day,event) DO UPDATE SET n=n+excluded.n",batch.items())
                    db.execute("DELETE FROM security_daily WHERE day<date('now','-30 days')")
                    db.commit()
                except Exception:
                    db.rollback();raise
        except Exception:
            with self.lock:self.pending.update(batch)
            raise
    def summary(self,db,db_lock):
        self.flush(db,db_lock)
        with db_lock:
            rows=db.execute("SELECT event,SUM(n) FROM security_daily WHERE day>=date('now','+5 hours','-6 days') GROUP BY event").fetchall()
            today=db.execute("SELECT event,n FROM security_daily WHERE day=date('now','+5 hours')").fetchall()
        return dict(today),dict(rows)

class RateLimit:
    """Bounded per-key token bucket. No IP trust; authenticated identities only."""
    def __init__(self,limit=60,period=60,capacity=2048):
        self.limit=limit;self.period=period;self.capacity=capacity
        self.entries={};self.lock=threading.Lock()
    def allow(self,key,now=None):
        now=time.monotonic() if now is None else now
        with self.lock:
            if key not in self.entries and len(self.entries)>=self.capacity:
                self.entries={k:v for k,v in self.entries.items() if now-v[1]<self.period}
                if len(self.entries)>=self.capacity:return False
            tokens,last=self.entries.get(key,(float(self.limit),now))
            tokens=min(self.limit,tokens+max(0,now-last)*self.limit/self.period)
            self.entries[key]=(max(0,tokens-1),now)
            return tokens>=1

def trusted_template_url(url):
    """Restrict remote imports and every redirect to explicitly trusted hosting services."""
    p=urlsplit(url)
    host=(p.hostname or "").lower().rstrip(".")
    allowed=host in {"docs.google.com","drive.google.com","drive.usercontent.google.com",
                     "github.com","raw.githubusercontent.com","objects.githubusercontent.com",
                     "release-assets.githubusercontent.com","codeload.github.com"} or host.endswith(".googleusercontent.com")
    if not allowed or p.scheme!="https" or p.username or p.password or p.port not in (None,443) or p.fragment:
        raise ValueError("Shablon havolasi ishonchli HTTPS manbadan bo'lishi kerak; yoki faylni Telegram orqali yuboring.")
    return host

def inspect_pptx(data,max_input=15*MB):
    """Reject active content, external relationships and unsafe ZIPs before parsing."""
    if len(data)>max_input:raise ValueError("Shablon fayli juda katta")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos=z.infolist();names=[i.filename for i in infos]
            if len(infos)>1200 or sum(i.file_size for i in infos)>60*MB:
                raise ValueError("Shablon haddan tashqari katta ochiladi")
            if len({x.casefold() for x in names})!=len(names):
                raise ValueError("Shablonda takroriy fayl nomi")
            if not {"[Content_Types].xml","ppt/presentation.xml"}<=set(names):
                raise ValueError("PowerPoint fayli emas")
            for i in infos:
                name=i.filename.replace("\\","/");low=name.casefold()
                if (i.file_size>12*MB or i.flag_bits&1 or name.startswith("/") or
                    ":" in name or ".." in name.split("/") or "\\" in i.filename or
                    any(x in low for x in ("/embeddings/","/activex/","vbaproject","/macros/"))):
                    raise ValueError("Shablonda xavfli yoki qo'llanmaydigan obyekt")
                if low.endswith((".xml",".rels")):
                    if i.file_size>3*MB:raise ValueError("XML qismi juda katta")
                    raw=z.read(i)
                    if re.search(br"<!\s*(?:DOCTYPE|ENTITY)",raw.replace(b"\x00",b""),re.I):
                        raise ValueError("Shablonda tashqi XML obyekt")
                    # Relationship and content-type schemas are security-sensitive.
                    if low.endswith(".rels") or name in ("[Content_Types].xml","ppt/presentation.xml"):
                        root=ET.fromstring(raw)
                        for e in root.iter():
                            if e.tag.rsplit("}",1)[-1]=="sldSz":
                                w,h=int(e.get("cx","0")),int(e.get("cy","0"))
                                if min(w,h)<457200 or max(w,h)>45720000 or max(w,h)>min(w,h)*4:
                                    raise ValueError("Shablon slayd o'lchami xavfsiz chegaradan tashqarida")
                            if e.get("TargetMode","").casefold()=="external":raise ValueError("Shablonda tashqi bog'lanish mavjud")
                            content=(e.get("ContentType","")+" "+e.get("Type","")).casefold()
                            if any(x in content for x in ("macroenabled","vbaproject","oleobject","activex")) or e.get("Type","").casefold().endswith("/package"):
                                raise ValueError("Shablonda faol yoki ichki biriktirilgan obyekt")
                if low.startswith("ppt/media/") and low.endswith((".png",".jpeg",".jpg",".gif",".bmp",".tif",".tiff",".webp")):
                    from PIL import Image
                    try:
                        with Image.open(io.BytesIO(z.read(i))) as image:
                            if image.width*image.height>16_000_000:raise ValueError("Shablondagi rasm juda katta")
                    except (OSError,Image.DecompressionBombError) as e:raise ValueError("Shablondagi rasm xavfsiz emas") from e
            return z.read("[Content_Types].xml").decode("utf-8","strict")
    except (zipfile.BadZipFile,ET.ParseError,UnicodeError) as e:
        raise ValueError("PowerPoint fayli buzilgan") from e

def redact(text,secrets=(),limit=200):
    text=str(text)
    for value in secrets:
        if value and len(value)>=8:text=text.replace(value,"***")
    text=re.sub(r"(?i)((?:[?&]|\b)(?:key|api_key|token|access_token|launch|signature|sig|x-amz-signature)=)[^&\s'\"]+",r"\1***",text)
    text=re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+",r"\1***",text)
    text=re.sub(r"\b\d{6,}:[A-Za-z0-9_-]{30,}\b","***",text)
    text=re.sub(r"\b\d{1,20}\.\d{10}\.[0-9a-f]{64}\b","***",text)
    return text.replace("\r"," ").replace("\n"," ")[:limit]
