"""PDF settings, ownership, format fallback, cache and optional real rendering."""
import ast
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace as N
import sqlite3, threading, json
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from etaqdimot import database, pdf as renderer
tree=ast.parse((root/'app.py').read_text())
nodes={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
db=sqlite3.connect(':memory:',check_same_thread=False)
database.ensure_schema(db)
database.ensure_schema(db)
sent=[]; notices=[]; formats={}; calls=[]
def convert(path,target):
    calls.append(path)
    Path(target).write_bytes(b'%PDF-test')
def send(chat,f,**kw):
    data=f if isinstance(f,str) else f.read()
    sent.append((chat,data,kw))
    return N(document=N(file_id='id-'+str(len(sent))))
bot=N(send_document=send,send_message=lambda chat,text:notices.append(text))
ns=dict(_db=db,db_lock=threading.Lock(),today_str=lambda:"2026-12-31",PDF_DAILY_LIMIT=5,json=json,L=lambda uid,text:text,
        get_setting=lambda key,default:formats.get(key,default),
        pdf_renderer=N(convert=convert),result_keyboard=lambda *a,**k:"buttons",
        _remove=lambda p:Path(p).unlink(missing_ok=True),bot=bot,safe_err=lambda e,*a:str(e))
names=['save_delivery','get_output_format','pdf_files','remember_document','reserve_pdf','finish_pdf_reservation','pdf_quota_notice','send_presentation','process_pdf_request']
exec(compile(ast.Module(body=[nodes[n] for n in names],type_ignores=[]),'<pdf>','exec'),ns)
def make(uid=1):
    return ns['save_delivery'](uid,uid,'Test',2,'','','en',[])
with tempfile.TemporaryDirectory() as tmp:
    p=str(Path(tmp)/'test.pptx');Path(p).write_bytes(b'PK-test')
    def deliver(fmt):
        did=make();formats['output_format:1']=fmt
        ns['send_presentation'](1,1,did,p,'Test','Done')
        assert not Path(p+'.pdf').exists()
        assert ns['pdf_files'](did,2,1) is None
        assert ns['pdf_files'](did,1,2) is None
        return ns['pdf_files'](did,1,1)
    assert deliver('pptx')==('Test','id-1',None) and not calls
    assert deliver('both')==('Test','id-2','id-3') and len(calls)==1
    assert deliver('pdf')==('Test',None,'id-4') and len(calls)==2
    def fail(*a): raise RuntimeError('offline')
    ns['pdf_renderer'].convert=fail
    assert deliver('pdf')==('Test','id-5',None) and notices
    assert deliver('both')==('Test','id-6',None)
    assert ns['get_output_format'](2)=='pptx'
    assert ns['get_output_format'](1)=='both'
    ns.update(is_banned=lambda _:False,ADMIN_IDS={1},is_closed=lambda:False,
              _pdf_slots=threading.BoundedSemaphore(1))
    ns['_pdf_slots'].acquire()
    ns['process_pdf_request'](1,1,2)
    assert sent[-1][1]=='id-3' # cached PDF, no render
    assert ns['_pdf_slots'].acquire(blocking=False)
    size=len(sent)
    ns['process_pdf_request'](2,1,2)
    assert len(sent)==size
# Two successful PDFs, failed conversions refunded.
assert db.execute("SELECT COUNT(*) FROM pdf_attempts WHERE uid=1 AND day='2026-12-31'").fetchone()==(2,)
# Parallel reservations share the exact same quota, and a duplicate request cannot reserve twice.
from concurrent.futures import ThreadPoolExecutor
ids=[make(1) for _ in range(8)]
with ThreadPoolExecutor(max_workers=8) as pool:
    results=list(pool.map(lambda did:ns["reserve_pdf"](1,did),ids))
assert sum(token is not None for token,reason in results)==3
assert all(reason=="limit" for token,reason in results if not token)
token=next(t for t,r in results if t)
ns["finish_pdf_reservation"](token,False)
did=make(1);token,reason=ns["reserve_pdf"](1,did);assert token
assert ns["reserve_pdf"](1,did)==(None,"busy")
ns["finish_pdf_reservation"](token,True)
for t,r in results:
    if t: ns["finish_pdf_reservation"](t,True)
assert ns["reserve_pdf"](1,make(1))==(None,"limit")
assert ns["reserve_pdf"](1,2)==(None,"cached")
assert ns["reserve_pdf"](2,make(1))==(None,"missing")
# Automatic PDF-only limit fallback must still send the PPTX, not consume extra credits.
with tempfile.TemporaryDirectory() as tmp:
    p=str(Path(tmp)/'test.pptx');Path(p).write_bytes(b'PK-test')
    formats['output_format:1']='pdf'
    did=make(1);ns['send_presentation'](1,1,did,p,'Test','Done')
    assert sent[-1][1]==b'PK-test' and '5 ta' in notices[-1]
# Another user and another day get their own limit, and persisted usage survives startup schema.
assert ns["reserve_pdf"](2,make(2))[0] is not None
database.ensure_schema(db)
assert ns["reserve_pdf"](1,make(1))==(None,"limit")
ns["today_str"]=lambda:"2027-01-01"
assert ns["reserve_pdf"](1,make(1))[0] is not None
print('PASS: PDF format choice, cache, daily quota, parallel requests, failure refund, midnight reset, restart persistence, PPTX fallback')
# Actual local rendering if installed, without a real bot or network.
if renderer.available():
    from pptx import Presentation
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/'source.pptx';target=Path(tmp)/'out.pdf'
        deck=Presentation()
        for i in range(2):
            slide=deck.slides.add_slide(deck.slide_layouts[0])
            slide.shapes.title.text=f"PDF smoke test {i+1}"
        deck.save(source)
        renderer.convert(source,target)
        assert target.read_bytes().startswith(b'%PDF-')
        print('PASS: real LibreOffice PPTX-to-PDF render')
else:
    print('SKIP: LibreOffice is not installed; converter intentionally optional')
