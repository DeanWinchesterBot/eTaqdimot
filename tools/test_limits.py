import runpy, ast, sqlite3, threading, uuid, math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as N

# Reuse the real SQLite/mocked Telegram fixture and regression checks.
f=runpy.run_path(str(Path(__file__).with_name('test_feedback.py')))
ns=f['ns']; nodes=f['nodes']; db=f['db']; b=f['b']
from etaqdimot import research
ns['research']=research
ns.update(resolve_language=lambda topic,lang,fallback:lang,require_language=lambda data,lang:data,get_ui_lang=lambda uid:"uz",get_setting=lambda key,default="":default,jobs_waiting=0,jobs_running=0,active_users=set(),uuid=uuid,math=math,JOB_TIMEOUT_SEC=300,SLIDE_WORKERS=1,
    generate_slide_data=lambda *a,**k:[{"title":"sample","points":["one"]}],
    edit_slides_ai=lambda *a,**k:[{"title":"edited","points":["one"]}],
    localize_slides=lambda data,lang:data,get_template=lambda uid:0,BUILTIN_TEMPLATES=[{"id":7,"name":"Sample"}],TEMPLATES=[{"id":7,"name":"Sample"}],
    get_credits=lambda uid:4, safe_filename=lambda text:text, 
    _remove=lambda p:Path(p).unlink(missing_ok=True),log_slide=lambda *a:None,invite_text=lambda uid:"invite")
charges=[]; refunds=[]; documents=[]; jobs=[]
ns['try_consume']=lambda uid: charges.append(uid) or True
ns['refund']=lambda uid: refunds.append(uid)
def build(data,file,*args,**kwargs):
    if kwargs.get('render_meta') is not None: kwargs['render_meta']['template_id']=args[0] or 7
    if kwargs.get('progress'):
        kwargs['progress']('photos'); kwargs['progress']('render')
    Path(file).write_bytes(b'fake pptx'); return 'Sample'
ns['build_pptx']=build
b.send_document=lambda chat,file,**kwargs: documents.append((chat,kwargs)) or N(message_id=300)
ns['slide_pool']=N(submit=lambda fn,*args: jobs.append((fn,args)))
for n in ['get_output_format','remember_document','reserve_pdf','finish_pdf_reservation','pdf_quota_notice','send_presentation','job_progress','recover_template','process_edit_job','process_slide_job','start_slide_generation','_owned_delivery','cb_rebuild','cb_edit','cb_rebuild_no']:
    exec(compile(ast.Module(body=[nodes[n]],type_ignores=[]),'<limits>','exec'),ns)
save=ns['save_delivery']; flags=ns['delivery_action_flags']; reserve=ns['reserve_delivery_action']; release=ns['release_delivery_action']; get=ns['get_delivery']
def fresh(uid=10): return save(uid,uid,'Topic',10,'','','uz',[{"title":"sample","points":["one"]}],template_id=7)
legacy=save(10,10,'Old',10,'','','uz',[])
assert get(legacy)['template_id'] is None
assert ns['recover_template'](get(legacy),"🎨 Shablon: Sample")==7
assert get(legacy)['template_id']==7
def callbacks(kb): return [x.callback_data for x in kb.buttons] if kb else []
def call(data,did,mid=300,uid=10):
    kb=ns['result_keyboard'](did)
    return N(data=data,id='call',from_user=N(id=uid),message=N(chat=N(id=uid,type='private'),message_id=mid,caption='Original',
            reply_markup=N(keyboard=[kb.buttons] if kb else [])))
def submit_next():
    fn,args=jobs.pop(0); fn(*args)
def children(did):
    return db.execute('SELECT id,origin FROM deliveries WHERE parent_id=? ORDER BY id',(did,)).fetchall()

# Original credit usage remains unchanged.
assert ns['start_slide_generation'](10,10,'New topic',10)
submit_next()
assert charges==[10] and not refunds
original=db.execute("SELECT max(id) FROM deliveries WHERE topic='New topic'").fetchone()[0]
assert flags(original)==(True,True) and get(original)['template_id']==7
ns['get_template']=lambda uid:9 # Changing preference cannot alter an old file's template.
# Exactly one free rebuild. Old markup cannot start another request.
ns['cb_rebuild'](call(f'rb:{original}',original))
assert flags(original)==(False,True) and len(jobs)==1
assert callbacks(b.edits[10,300][1])==[f'pdf:{original}',f'fb:1:{original}',f'fb:0:{original}',f'ed:{original}']
ns['cb_rebuild'](call(f'rb:{original}',original))
ns['cb_rebuild'](call(f'rbc:{original}',original))
assert len(jobs)==1
submit_next()
rebuilt=children(original)[0][0]
assert get(rebuilt)['template_id']==7
assert get(rebuilt)['origin']=='rebuild' and flags(rebuilt)==(False,False)
assert callbacks(documents[-1][1]['reply_markup'])==[f'pdf:{rebuilt}',f'fb:1:{rebuilt}',f'fb:0:{rebuilt}']
ns['cb_rebuild'](call(f'rb:{rebuilt}',rebuilt,301))
ns['cb_edit'](call(f'ed:{rebuilt}',rebuilt,301))
assert not jobs and 10 not in ns['edit_pending']
# The other original-file action is independent and succeeds only once.
ns['cb_edit'](call(f'ed:{original}',original,300))
ep=ns['edit_pending'].pop(10)
assert ns['start_edit'](10,10,ep['did'],'Change',ep['source_mid'],ep['rated'])
assert flags(original)==(False,False)
assert callbacks(b.edits[10,300][1])==[f'pdf:{original}',f'fb:1:{original}',f'fb:0:{original}']
assert not ns['start_edit'](10,10,original,'Again')
submit_next()
assert [x[1] for x in children(original)]==['rebuild','edit']
edited=children(original)[1][0]
assert get(edited)['template_id']==7
assert flags(edited)==(False,False) and callbacks(documents[-1][1]['reply_markup'])==[f'pdf:{edited}']
assert not ns['start_edit'](10,10,edited,'Again')
ns['cb_rebuild'](call(f'rb:{edited}',edited,302))
assert not jobs and charges==[10] and not refunds
# A rating or complaint closure never recreates spent action buttons.
ns['cb_feedback'](call(f'fb:0:{original}',original,300))
ns['cb_feedback'](call(f'fbr:design:{original}',original,300))
assert callbacks(b.edits[10,300][1])==[f'pdf:{original}']
# DB contention, both admin and ordinary user: only one winner per operation.
for uid in (10,999):
    did=fresh(uid)
    with ThreadPoolExecutor(max_workers=12) as pool:
        results=list(pool.map(lambda _:reserve(uid,uid,did,'rebuild'), range(20)))
    assert sum(results)==1
    with ThreadPoolExecutor(max_workers=12) as pool:
        results=list(pool.map(lambda _:reserve(uid,uid,did,'edit'), range(20)))
    assert sum(results)==1
    assert flags(did)==(False,False)
    # Re-running schema on restart must not turn a used original into a derivative.
    ns['ensure_schema']()
    assert get(did)['origin']=='original' and flags(did)==(False,False)
# Failed enqueue and AI worker failures restore the used slot.
did=fresh()
ns['jobs_waiting']=ns['SLIDE_QUEUE_MAX']
ns['cb_rebuild'](call(f'rb:{did}',did))
assert flags(did)==(True,True) and not jobs
assert not ns['start_edit'](10,10,did,'Change') and flags(did)==(True,True)
ns['jobs_waiting']=0
ns['cb_rebuild'](call(f'rb:{did}',did))
old=ns['generate_slide_data']
def fail(*a,**k): raise RuntimeError('mock worker failure')
ns['generate_slide_data']=fail
submit_next()
assert flags(did)==(True,True) and not refunds
ns['generate_slide_data']=old
assert ns['start_edit'](10,10,did,'Change')
ns['edit_slides_ai']=fail
submit_next()
assert flags(did)==(True,True) and ns['jobs_waiting']==ns['jobs_running']==0
# A failed Telegram delivery also restores the slot.
ns['edit_slides_ai']=lambda *a,**k:[{"title":"edited","points":["one"]}]
old_send=b.send_document; b.send_document=fail
ns['cb_rebuild'](call(f'rb:{did}',did))
submit_next(); assert flags(did)==(True,True)
b.send_document=old_send
# Foreign deliveries and old edited files denied.
assert not reserve(11,10,did,'edit')
legacy=sqlite3.connect(':memory:')
legacy.execute('CREATE TABLE deliveries (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, chat_id INTEGER, topic TEXT, count INTEGER, author TEXT, extra TEXT, lang TEXT, slides TEXT, rebuilt INTEGER DEFAULT 0, edits INTEGER DEFAULT 0, created_at TEXT)')
legacy.execute("INSERT INTO deliveries(uid,chat_id,edits,rebuilt,created_at) VALUES(10,10,1,0,datetime('now'))")
legacy.execute("INSERT INTO deliveries(uid,chat_id,edits,rebuilt,created_at) VALUES(10,10,0,1,datetime('now'))")
ns['_db']=legacy; ns['ensure_schema']()
assert flags(1)==(False,False) and get(1)['origin']=='legacy_edit'
assert flags(2)==(False,True) and get(2)['origin']=='original'
print('PASS: one rebuild + one edit, derived lock, credit retention, stale buttons, complaint closure, concurrent clicks (including admin), restart/migration, failed jobs and queue rollback')
