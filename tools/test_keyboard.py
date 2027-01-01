import ast, time, threading
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etaqdimot.text import LANGS, valid_language, language_label
from etaqdimot import language_menu, database, interface
import sqlite3
from types import SimpleNamespace
src=ast.parse((Path(__file__).resolve().parents[1] / 'app.py').read_text())
nodes={}
for n in src.body:
    if isinstance(n,ast.FunctionDef): nodes[n.name]=n
    if isinstance(n,ast.Assign):
        for t in n.targets:
            if isinstance(t,ast.Name): nodes[t.id]=n
    if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=='bot':
        for f in n.body:
            if isinstance(f,ast.FunctionDef):
                f.decorator_list=[]
                nodes[f.name]=f
class KB:
    def __init__(self, **kw): self.rows=[]; self.kw=kw
    def row(self,*args): self.rows.append(args)
class Bot:
    def __init__(self): self.sent=[]
    def send_message(self,chat,text,**kwargs): self.sent.append((chat,text,kwargs.get('reply_markup')))
    def reply_to(self,m,text,**kwargs): return self.send_message(m.chat.id,text,**kwargs)
bot=Bot()
db=sqlite3.connect(':memory:')
database.ensure_schema(db)
def get_setting(key,default=''):
    row=db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone()
    return row[0] if row else default
def set_setting(key,value):
    db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,value));db.commit()
refreshed=[]
ns=dict(LANGS=LANGS,valid_language=valid_language,language_label=language_label,bot=bot,telebot=SimpleNamespace(types=SimpleNamespace(ReplyKeyboardMarkup=KB)),
    time=time,threading=threading,DRAFT_TTL_MIN=20,
    get_setting=get_setting,set_setting=set_setting,language_menu=language_menu,interface=interface,_db=db,db_lock=threading.Lock(),API_URL='',API_PORT=0,
    refresh_panel=lambda uid:refreshed.append(uid), is_private=lambda m:True, guard=lambda m:True,
    register_user=lambda *a:None,is_banned=lambda uid:False,cb_flood_ok=lambda uid:True,ack=lambda *a:None,
    pending_actions={}, edit_pending={}, cancel_feedback=lambda *a:None, ADMIN_IDS={99}, MINIAPP_URL="", flood_ok=lambda uid:False,
    templates_button=lambda uid:"🎨 Shablonlar",zip_button=lambda uid:"📦 ZIP qilish",settings_button=lambda uid:"⚙️ Sozlamalar")
names=['get_ui_lang','L','set_ui_lang','get_lang','set_lang','LANG_BUTTONS','LANG_BUTTON_CODES','BTN_LANG_CUSTOM','BTN_LANG_BACK','lang_keyboard',
'user_drafts','draft_lock','DRAFT_TTL','set_draft','get_draft','clear_draft','cancel_wait','open_language_menu','finish_language_menu','parse_language_name','btn_language','handle_text','cb_lang','cmd_cancel','main_menu_keyboard','language_button']
names.extend(k for k in nodes if k.startswith('BTN_') and k not in names)
exec(compile(ast.Module(body=[nodes[n] for n in names],type_ignores=[]),'<isolated app>','exec'),ns)
def msg(text,uid=1): return SimpleNamespace(text=text,from_user=SimpleNamespace(id=uid,username='tester'),chat=SimpleNamespace(id=uid),message_id=42)
def open_menu(uid=1):
    ns['btn_language'](msg(ns['BTN_LANGUAGE'],uid))
    kb=bot.sent[-1][2]
    assert isinstance(kb,KB)
    assert len([x for row in kb.rows for x in row])==len(language_menu.choices(get_setting(f'languages:{uid}'),ns['get_lang'](uid)))+2
    assert ns['get_draft'](uid)['step']=='lang_pick'
def main_return(uid=1):
    rows=bot.sent[-1][2].rows
    assert any(ns['BTN_SETTINGS'] in row for row in rows)
    assert (ns['BTN_A_STATS'] in rows[0]) if uid==99 else (ns['BTN_CREATE'] in rows[0])
    if uid==99: assert any(ns['BTN_TEMPLATES'] in row for row in rows)
assert set(language_menu.DEFAULTS)==set(ns['LANG_BUTTONS'])
assert len(ns['LANG_BUTTONS'])==13
assert 'ja' not in ns['LANG_BUTTONS']
for code,label in ns['LANG_BUTTONS'].items():
    open_menu()
    ns['handle_text'](msg(label))
    assert ns['get_lang'](1)==code and ns['get_draft'](1) is None
    main_return()
open_menu(99)
ns['handle_text'](msg(ns['LANG_BUTTONS']['uzc'],99))
main_return(99)
assert ns['get_lang'](99)=='uzc'
open_menu()
ns['handle_text'](msg(ns['BTN_LANG_CUSTOM']))
assert ns['get_draft'](1)['step']=='lang_custom'
assert bot.sent[-1][2].rows==[(ns['BTN_LANG_BACK'],)]
ns['handle_text'](msg('123'))
assert ns['get_draft'](1)['step']=='lang_custom'
ns['handle_text'](msg('Italian'))
assert ns['get_lang'](1)=='custom:Italian'
assert 'custom:Italian' in language_menu.saved_codes(get_setting('languages:1'))
assert not language_menu.saved_codes(get_setting('languages:99'))
main_return()
open_menu()
ns['handle_text'](msg(ns['BTN_LANG_BACK']))
assert ns['get_lang'](1)=='custom:Italian' and ns['get_draft'](1) is None
main_return()
ns['set_draft'](1,{'topic':'Mavzu','count':10,'author':'Ali','extra':'text','step':None,'lang':'uz'})
open_menu()
ns['handle_text'](msg(ns['LANG_BUTTONS']['ru']))
d=ns['get_draft'](1)
assert d['lang']=='ru' and d['step'] is None and d['author']=='Ali' and d['extra']=='text' and d['count']==10 and refreshed[-1]==1
main_return()
open_menu()
ns['handle_text'](msg(ns['BTN_LANG_BACK']))
assert ns['get_draft'](1)['topic']=='Mavzu'
main_return()
open_menu()
ns['btn_language'](msg('/til Japanese'))
assert ns['get_lang'](1)=='custom:Italian' and ns['get_draft'](1)['lang']=='custom:Japanese'
main_return()
open_menu()
ns['cmd_cancel'](msg('/cancel'))
assert ns['get_draft'](1) is None
main_return()
ns['cb_lang'](SimpleNamespace(data='lang:en',from_user=SimpleNamespace(id=1),message=msg('')))
assert ns['get_lang'](1)=='en'
main_return()
assert ns["set_ui_lang"](1,"ru")
assert ns["get_lang"](1)=="ru" and ns["get_ui_lang"](1)=="ru"
assert ns["get_ui_lang"](99)=="uz"
assert interface.canonical(ns["L"](1,ns["BTN_CREATE"]))==ns["BTN_CREATE"]
assert ns["set_ui_lang"](1,"en")
assert ns["get_lang"](1)=="en"
assert not ns["set_ui_lang"](1,"bad")
print('PASS: 13 regional options, admin/user menus, custom validation, back, draft preservation, /til, /cancel and old callbacks')
