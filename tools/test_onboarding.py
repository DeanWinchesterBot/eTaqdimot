"""Test first-start language and referral behavior without network."""
import ast,sqlite3,threading,sys
from pathlib import Path
from types import SimpleNamespace as N
from concurrent.futures import ThreadPoolExecutor
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from etaqdimot import accounts,database,interface
db=sqlite3.connect(":memory:",check_same_thread=False)
database.ensure_schema(db)
db.execute("INSERT INTO users(id,username,credits) VALUES(10,'existing',8)")
db.commit()
store=accounts.Store(lambda:db,threading.Lock(),{99})
def register(uid,username,ref=None):
    return store.register(uid,username,ref,free_start=1,signup_bonus=lambda uid:2,referral_bonus=1,referral_max=100)
def setting(key,default=""):
    with store.lock:
        row=db.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        return row[0] if row else default
def L(uid,text):return interface.text(text,setting(f"ui_lang:{uid}","uz"))
class KB:
    def __init__(self,**kw):self.buttons=[]
    def add(self,*buttons):self.buttons.extend(buttons)
messages=[];edits=[];welcomes=[];commands=[]
bot=N(send_message=lambda uid,text,**kw:messages.append((uid,text,kw)),reply_to=lambda *a,**k:None,
      edit_message_text=lambda *a,**kw:edits.append(a))
ns=dict(bot=bot,telebot=N(types=N(InlineKeyboardMarkup=KB,InlineKeyboardButton=lambda label,**kw:N(label=label,**kw))),
        interface=interface,account_store=store,ADMIN_IDS={99},L=L,register_user=register,is_private=lambda m:m.chat.type=="private",
        _from_id=lambda m:m.from_user.id,is_banned=lambda uid:False,is_closed=lambda:False,cb_flood_ok=lambda uid:True,ack=lambda *a:None,
        cancel_feedback=lambda *a:None,clear_draft=lambda *a:None,edit_pending={},show_banner=lambda *a:None,
        get_mode=lambda:"live",jobs_running=0,jobs_waiting=0,main_menu_keyboard=lambda uid:None,
        REFERRAL_BONUS=1,get_credits=store.get_credits,safe_err=lambda e,*a:str(e),
        set_user_commands=lambda *a:commands.append(a),welcome_user=lambda *a:welcomes.append(a),get_setting=setting)
nodes=[]
for node in ast.walk(ast.parse((root/"app.py").read_text())):
    if isinstance(node,ast.FunctionDef) and node.name in ("first_language_prompt","cb_first_language","cmd_start"):
        node.decorator_list=[]
        nodes.append(node)
exec(compile(ast.Module(body=nodes,type_ignores=[]),"app.py","exec"),ns)
def message(uid,txt="/start",chat_id=None):
    return N(chat=N(type="private",id=uid if chat_id is None else chat_id),from_user=N(id=uid,username="test"),text=txt,message_id=1)
start=ns["cmd_start"];click=ns["cb_first_language"]
start(message(11,"/start ref_10"))
assert store.get_credits(11)==3 and store.get_credits(10)==9
assert store.pending_language(11)==3 and not welcomes
assert [b.callback_data for b in messages[-1][2]["reply_markup"].buttons]==["firstlang:uz","firstlang:ru","firstlang:en"]
start(message(11,"/start ref_10"))
assert store.get_credits(10)==9
click(N(from_user=N(id=12),message=message(11),data="firstlang:ru"))
assert store.pending_language(11)==3
click(N(from_user=N(id=11),message=message(11),data="firstlang:xx"))
assert store.pending_language(11)==3
ns["is_closed"]=lambda:True
click(N(from_user=N(id=11),message=message(11),data="firstlang:ru"))
assert store.pending_language(11)==3
ns["is_closed"]=lambda:False
click(N(from_user=N(id=11),message=message(11),data="firstlang:ru"))
assert setting("ui_lang:11")==setting("lang:11")=="ru"
assert welcomes==[(11,11,True,3)]
click(N(from_user=N(id=11),message=message(11),data="firstlang:en"))
assert setting("ui_lang:11")=="ru" and len(welcomes)==1
start(message(11))
assert welcomes[-1]==(11,11,False,0)
start(message(10))
assert welcomes[-1]==(10,10,False,0) and store.pending_language(10) is None
for uid,lang in [(12,"en"),(13,"uz")]:
    start(message(uid)); assert store.pending_language(uid)==3
    click(N(from_user=N(id=uid),message=message(uid),data=f"firstlang:{lang}"))
    assert setting(f"ui_lang:{uid}")==setting(f"lang:{uid}")==lang
register(14,"race")
with ThreadPoolExecutor(max_workers=8) as pool:
    results=list(pool.map(lambda _:store.choose_first_language(14,"en"),range(10)))
assert results.count(3)==1 and results.count(None)==9
assert store.get_credits(14)==3
# After DB restoration/restart the pending marker and chosen language remain.
register(15,"pending")
restored=sqlite3.connect(":memory:",check_same_thread=False);db.backup(restored)
restored_store=accounts.Store(lambda:restored,threading.Lock(),{99})
assert restored_store.pending_language(15)==3 and restored_store.pending_language(11) is None
assert restored.execute("SELECT value FROM settings WHERE key='ui_lang:11'").fetchone()[0]=="ru"
print("PASS: new users, all three languages, referral/bonus, stale/foreign callbacks, TEST gate, concurrent selection and persistence")

# Optional identity never grants credits and survives restarts; no dependency on start mode.
from etaqdimot import profiles
def save_profile(uid,field,value):
    db.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(profiles.key(uid,field),profiles.clean(field,value)));db.commit()
assert profiles.defaults(11,setting)=={"name":"","organization":""}
save_profile(11,"name","  Ali  Valiyev ")
save_profile(11,"organization","Test University")
assert profiles.defaults(11,setting)=={"name":"Ali Valiyev","organization":"Test University"}
assert profiles.defaults(10,setting)=={"name":"","organization":""}
assert store.get_credits(11)==3
assert profiles.split(profiles.pack("Test University","more detail"))==("Test University","more detail")
assert profiles.split("old extra")==("","old extra")
save_profile(11,"organization","—")
assert profiles.defaults(11,setting)["organization"]==""
for field,value in [("name","x"*81),("organization","a\x00b"),("organization",profiles.MARKER)]:
    try:profiles.clean(field,value)
    except ValueError:pass
    else:raise AssertionError("invalid identity accepted")
db.backup(restored)
assert restored.execute("SELECT value FROM settings WHERE key=?",(profiles.key(11,"name"),)).fetchone()[0]=="Ali Valiyev"
print("PASS: private optional profile, clear, validation, user isolation, persistence, no credit changes")
