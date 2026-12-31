import ast, sqlite3, threading, json, time
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etaqdimot import database as storage, interface
from types import SimpleNamespace as N
tree=ast.parse((Path(__file__).resolve().parents[1] / 'app.py').read_text())
nodes={}
for n in tree.body:
    if isinstance(n,ast.FunctionDef): nodes[n.name]=n
    if isinstance(n,ast.Assign):
        for t in n.targets:
            if isinstance(t,ast.Name): nodes[t.id]=n
    if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='bot':
        for f in n.body:
            if isinstance(f,ast.FunctionDef):
                f.decorator_list=[]
                nodes[f.name]=f

class Button:
    def __init__(self,text,callback_data=None): self.text=text; self.callback_data=callback_data
class KB:
    def __init__(self, row_width=2): self.buttons=[]
    def row(self,*args): self.buttons += list(args)
    def add(self,*args): self.buttons += list(args)
class Bot:
    def __init__(self): self.sent=[]; self.edits={}; self.acks=[]; self.fail=False
    def edit_message_text(self,text,chat,mid,reply_markup=None): self.edits[chat,mid]=(text,reply_markup)
    def edit_message_caption(self,caption,chat,mid,reply_markup=None): self.edits[chat,mid]=(caption,reply_markup)
    def edit_message_reply_markup(self,chat,mid,reply_markup=None): self.edits[chat,mid]=('',reply_markup)
    def send_message(self,chat,text,**kwargs):
        if self.fail: raise RuntimeError('fake send failure')
        self.sent.append((chat,text,kwargs)); return N(message_id=123)
    def reply_to(self,m,text,**kwargs): return self.send_message(m.chat.id,text,**kwargs)
    def answer_callback_query(self,*args,**kwargs): self.acks.append((args,kwargs))
b=Bot()
db=sqlite3.connect(':memory:',check_same_thread=False)
db.execute('CREATE TABLE feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, rating INTEGER, reason TEXT, created_at TEXT)')
db.execute("INSERT INTO feedback(uid,rating,reason,created_at) VALUES (12,0,'design',datetime('now'))")
db.commit()
ns=dict(L=lambda uid,text:text,interface=interface,storage=storage,sqlite3=sqlite3,_db=db, db_lock=threading.Lock(),threading=threading,json=json,time=time,bot=b,ADMIN_IDS={999},
    telebot=N(types=N(InlineKeyboardButton=Button, InlineKeyboardMarkup=KB)), safe_err=lambda e,*a:str(e),
    is_banned=lambda uid:False, cb_flood_ok=lambda uid:True,guard=lambda m:True,
    main_menu_keyboard=lambda uid:"MAIN",cancel_wait=lambda uid:None,edit_pending={},
    delete_quietly=lambda *a:None, _AN_NOT_ADMIN="uid NOT IN (999,0)",TZ_OFFSET=5,
    local_now=lambda:time.gmtime(),job_lock=threading.Lock(),jobs_waiting=0,active_users=set(),
    SLIDE_QUEUE_MAX=2,slide_pool=N(submit=lambda *a:None),process_edit_job=lambda *a:None)
names=['ensure_schema','FB_REASONS','FB_ASK','FB_TEXT_ASK','FB_TEXT_MAX','_FB_FIELDS','_FB_SELECT','_feedback_locks',
    'feedback_lock','_feedback_record','get_feedback','feedback_waiting','feedback_open_for_delivery','create_feedback','set_feedback_state',
    'feedback_keyboard','show_feedback_state','close_feedback','cancel_feedback','expire_feedback','notify_complaint','FB_REPLY',
    '_ACTION_COLUMN','save_delivery','get_delivery','delivery_action_flags','delivery_action_allowed','reserve_delivery_action','release_delivery_action','source_already_rated','refresh_delivery_actions','restore_delivery_action','result_keyboard','is_private','ack','handle_complaint_text','cb_feedback','detail_query','dash_feedback','finish_status','start_edit']
exec(compile(ast.Module(body=[nodes[n] for n in names],type_ignores=[]),'<audit>','exec'),ns)
ns['ensure_schema'](); ns['ensure_schema']()
assert db.execute("SELECT reason,state FROM feedback WHERE uid=12").fetchone()==('design','done')
save=ns['save_delivery']
for uid in (10,11,999):
    db.execute("INSERT OR IGNORE INTO users(id,username) VALUES (?,?)",(uid,'tester'))
db.commit()
def delivery(uid=10): return save(uid,uid,'Topic',10,'','', 'uz',[])
did1,did2=delivery(),delivery()
def call(data,mid,uid=10,caption='Original',chat=None):
    return N(data=data,id='call',from_user=N(id=uid),message=N(chat=N(id=uid if chat is None else chat,type='private'),message_id=mid,caption=caption))
def click(data,mid,uid=10,caption='Original'): ns['cb_feedback'](call(data,mid,uid,caption))
def actions(mid,uid=10):
    kb=b.edits[uid,mid][1]
    return [x.callback_data for x in kb.buttons] if kb else []
def state(mid,uid=10): return ns['get_feedback'](uid,uid,mid)
def msg(text,uid=10): return N(from_user=N(id=uid),chat=N(id=uid,type='private'),text=text)
def hidden(mid): assert not any(x.startswith(('rb:','ed:')) for x in actions(mid))
def restored(mid,did): assert actions(mid)==[f'pdf:{did}',f'rb:{did}',f'ed:{did}']
click(f'fb:0:{did1}',100)
hidden(100)
assert len(actions(100))==6 and state(100)['state']=='reason'
click(f'fb:0:{did1}',100)
assert db.execute('SELECT COUNT(*) FROM feedback WHERE uid=10').fetchone()[0]==1
click(f'fb:0:{did2}',101)
click(f'fbr:design:{did1}',100)
restored(100,did1)
assert state(100)['reason']=='design' and state(101)['reason'] is None
click(f'fbr:other:{did2}',101)
hidden(101)
assert actions(101)==[f'fbr:cancel:{did2}'] and state(101)['state']=='text'
ns['handle_complaint_text'](msg('x'))
assert state(101)['state']=='text'
ns['handle_complaint_text'](msg('a'*1001))
assert state(101)['state']=='text'
ns['handle_complaint_text'](msg('Slaydda matn noto‘g‘ri.'))
restored(101,did2)
assert state(101)['detail']=='Slaydda matn noto‘g‘ri.' and state(101)['reason']=='other'
assert any(chat==999 and 'Slaydda matn' in t for chat,t,k in b.sent)
assert any(chat==10 and 'qabul qilindi' in t for chat,t,k in b.sent)
assert any('Slaydda matn' in x['b'] for x in ns['detail_query']('feedback')['items'])
assert ns['dash_feedback']()[6]==1
click(f'fbr:other:{did2}',101); assert state(101)['state']=='done'
assert state(101)['detail']=='Slaydda matn noto‘g‘ri.'
did3=delivery(); click(f'fb:0:{did3}',102); click(f'fbr:other:{did3}',102)
did4=delivery(); click(f'fb:0:{did4}',103); click(f'fbr:other:{did4}',103)
assert state(102)['state']=='text' and state(103)['state']=='reason'
click(f'fbr:cancel:{did3}',102)
restored(102,did3)
assert state(102)['state']=='cancelled'
ns['cancel_feedback'](10,10)
restored(103,did4)
assert state(103)['state']=='cancelled'
did5=delivery(); click(f'fb:0:{did5}',104)
db.execute("UPDATE feedback SET state_at=datetime('now','-31 minutes') WHERE message_id=104"); db.commit()
ns['expire_feedback'](); restored(104,did5)
assert state(104)['state']=='cancelled'
did6=delivery(); click(f'fb:1:{did6}',105)
assert state(105)['rating']==1; restored(105,did6)
click(f'fb:0:{did6}',105); assert state(105)['rating']==1
click(f'fb:0:{did6}',106,uid=11); assert state(106,11) is None
did7=delivery(); click(f'fbr:other:{did7}',107,caption='Original\n\n💬 Old prompt')
assert state(107)['state']=='text'
ns['handle_complaint_text'](msg('Old menu complaint'))
assert state(107)['base_caption']=='Original'; restored(107,did7)
# Restart-style reloading keeps persisted pending state because it is in SQLite.
did8=delivery(); click(f'fb:0:{did8}',108); click(f'fbr:other:{did8}',108)
assert ns['feedback_waiting'](10,10)['delivery_id']==did8
ns['cancel_feedback'](10,10)
# queue rollback when Telegram send fails
b.fail=True; ns['start_edit'](10,10,did1,'Edit')
assert ns['jobs_waiting']==0 and not ns['active_users']
b.fail=False; ns['jobs_waiting']=2; ns['start_edit'](10,10,did1,'Edit')
assert ns['jobs_waiting']==2 and not ns['active_users']
print('PASS: schema migration, positive/negative votes, deduplication, exact presentation IDs, other text, admin delivery, dashboard, invalid text, concurrent complaint, cancel, timeout, legacy menu, ownership, queue rollback/cap')
assert 'daily_report_loop' not in nodes
print('PASS: daily report removed')
