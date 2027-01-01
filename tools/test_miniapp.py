"""Offline integration: actual HTTP server, HMAC admin auth and inline launch."""
import ast
import hashlib
import hmac
import json
import threading
import sqlite3
import re
from collections import deque
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etaqdimot import miniapp, database, security, accounts, profiles
from types import SimpleNamespace as N

tree = ast.parse((Path(__file__).resolve().parents[1] / "app.py").read_text())
nodes = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
for n in tree.body:
    if isinstance(n, ast.Assign):
        for t in n.targets:
            if isinstance(t, ast.Name):
                nodes[t.id] = n

class KB:
    def __init__(self, **kwargs): self.rows = []
    def row(self, *args): self.rows.append(args)
    def add(self, *args): self.row(*args)

def button(text, **kwargs): return N(text=text, **kwargs)
def dash():
    return dict(e="20261230", n=[1]*90, s=[2]*90, a=[1]*90, ap=[1,2,3],
                t=5,b=1,c=8,r=2,ts=8,nt=1,sd=1,ad=1,z="0900",fb=[0]*7)
ns = dict(miniapp=miniapp,urllib=urllib, hashlib=hashlib, hmac=hmac, json=json, threading=threading,
          time=time, BOT_TOKEN="fake-token-only-for-tests", ADMIN_IDS={17},
          API_PORT=0, API_URL="https://etaqdimot.fadehost.app",
          MINIAPP_URL="https://deanwinchesterbot.github.io/eTaqdimot/",
          MINIAPP_VERSION="test", dash_data=dash, _b36=str,
          miniapp_url=lambda *_a, **_kw: "https://example.test",
          safe_err=lambda e, *_: str(e), templates_button=lambda _: "Templates", language_button=lambda _: "Til", settings_button=lambda _: "Sozlamalar",zip_button=lambda _: "ZIP", L=lambda uid,text:text,
          users_query=lambda page,size,q,blocked: {"total":1,"items":[{"id":22,"u":q,"blocked":blocked}]},
          detail_query=lambda kind,page,size: {"total":1,"items":[{"a":kind}]},
          telebot=N(types=N(ReplyKeyboardMarkup=KB, InlineKeyboardMarkup=KB,
                            KeyboardButton=button, InlineKeyboardButton=button, WebAppInfo=lambda **kw:N(**kw))))
db=sqlite3.connect(":memory:",check_same_thread=False)
database.ensure_schema(db)
db.executemany("INSERT INTO users(id,credits,invited_count) VALUES(?,?,?)",[(17,4,1),(18,0,2),(19,5,3)])
db.execute("INSERT INTO promos(code,credits,max_uses,used) VALUES('TEST',3,10,0)")
db.commit()
monitor=security.Monitor()
ns.update(security_event=monitor.record,re=re,_db=db,db_lock=threading.Lock(),REFERRAL_BONUS=1,REFERRAL_MAX=100,is_banned=lambda uid:uid==19,
          is_closed=lambda:False,invite_link=lambda uid:f"https://t.me/testbot?start=ref_{uid}",flood_ok=lambda uid:True,
          _promo_fails={},PROMO_FAIL_MAX=5,deque=deque)
ns["account_store"] = accounts.Store(lambda: ns["_db"], ns["db_lock"], ns["ADMIN_IDS"])
ns["profiles"]=profiles
names = ["verify_profile_auth","profile_state","profile_save","verify_init_data","verify_bonus_auth","bonus_state","bonus_redeem","redeem_promo","get_credits","_promo_blocked","_promo_fail","start_api_server","analytics_webapp_url","stats_keyboard","main_menu_keyboard"]
names += [k for k in nodes if k.startswith("BTN_")]
exec(compile(ast.Module(body=[nodes[k] for k in names], type_ignores=[]), "<miniapp>", "exec"), ns)
kb = ns["main_menu_keyboard"](17)
assert kb.rows[0] == (ns["BTN_A_STATS"], ns["BTN_A_USERS"])
ns["API_PORT"]=8080
assert ns["main_menu_keyboard"](17).rows[0]==(ns["BTN_A_USERS"],)
ns["API_PORT"]=0
inline = ns["stats_keyboard"]().rows
assert inline[0][0].text == "📊 Batafsil statistika"
url = inline[0][0].web_app.url
q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
assert q["api"] == [ns["API_URL"]] and "u" not in q
assert inline[1][0].callback_data == "stats:refresh"

def signed(uid):
    fields = dict(auth_date=str(int(time.time())), user=json.dumps({"id":uid}), query_id="test")
    check = "\n".join(f"{k}={v}" for k,v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", ns["BOT_TOKEN"].encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(fields)

srv=ns["start_api_server"]()
base=f"http://127.0.0.1:{srv.server_port}"
def request(path, token="", method="GET", launch="", body=None):
    req=urllib.request.Request(base+path, headers={"X-Init-Data": token,"X-Bonus-Token":launch,
        "Origin":"https://deanwinchesterbot.github.io","Content-Type":"application/json"}, method=method,
        data=json.dumps(body).encode() if body is not None else None)
    try: r=urllib.request.urlopen(req, timeout=3)
    except urllib.error.HTTPError as e: r=e
    with r:
        data=r.read()
        return r.status,dict(r.headers),json.loads(data) if data else None
try:
    assert request("/api/ping")[2]=={"ok":True}
    for path in ("/api/dash","/api/detail?kind=slides_today","/api/users?q=foo"):
        assert request(path)[0]==403
        assert request(path,signed(18))[0]==403
        assert request(path,signed(17)+"&hash=bad")[0]==403
        status,headers,data=request(path,signed(17))
        assert status==200 and data
        assert headers["Access-Control-Allow-Origin"]=="https://deanwinchesterbot.github.io"
        assert headers["Cache-Control"]=="no-store"
    assert request("/api/users?q=foo&blocked=1",signed(17))[2]["items"][0]["u"]=="foo"
    assert request("/api/detail?kind=slides_today",signed(17))[2]["items"][0]["a"]=="slides_today"
    status,headers,_=request("/api/dash",method="OPTIONS")
    assert status==204 and "X-Bonus-Token" in headers["Access-Control-Allow-Headers"]
    launch=miniapp.bonus_launch_token(18,ns["BOT_TOKEN"])
    profile_token=miniapp.bonus_launch_token(18,ns["BOT_TOKEN"],scope="profile")
    assert request("/api/profile")[0]==403
    assert request("/api/profile",launch=launch)[0]==403
    assert request("/api/bonus",launch=profile_token)[0]==403
    assert request("/api/profile",signed(17),launch=profile_token)[0]==403
    expired=miniapp.bonus_launch_token(18,ns["BOT_TOKEN"],now=time.time()-86401,scope="profile")
    assert request("/api/profile",launch=expired)[0]==403
    assert request("/api/profile",signed(18),launch=expired)[0]==200
    assert request("/api/profile",signed(18)+"&hash=invalid",launch=expired)[0]==403
    assert request("/api/profile",launch=profile_token)[2]=={"name":"","organization":""}
    assert request("/api/profile",method="POST",launch=profile_token,body={"name":"Test User","organization":"Test University"})[2]=={"name":"Test User","organization":"Test University"}
    assert request("/api/profile",signed(17))[2]=={"name":"","organization":""}
    assert request("/api/profile",signed(19))[0]==403
    assert request("/api/profile",method="POST",launch=profile_token,body={"name":"x"*81,"organization":""})[0]==400
    assert request("/api/profile",method="POST",launch=profile_token,body={"name":"","organization":""})[2]=={"name":"","organization":""}
    assert request("/api/bonus")[0]==403
    assert request("/api/bonus",signed(18))[2]["invited"]==2
    assert request("/api/bonus?uid=17",launch=launch)[2]["link"].endswith("ref_18")
    assert request("/api/dash",launch=launch)[0]==403
    assert request("/api/bonus",signed(17),launch=launch)[0]==403
    assert request("/api/bonus",signed(19))[0]==403
    assert request("/api/bonus",launch=launch+"bad")[0]==403
    assert miniapp.verify_bonus_launch(launch,ns["BOT_TOKEN"],now=time.time()+86401) is None
    result=request("/api/bonus/redeem",method="POST",launch=launch,body={"code":"TEST","uid":17})
    assert result[2]["ok"] and result[2]["credits"]==3
    assert not request("/api/bonus/redeem",method="POST",launch=launch,body={"code":"TEST"})[2]["ok"]
    assert request("/api/bonus/redeem",method="POST",body={"code":"TEST"})[0]==403
    assert request("/api/bonus/redeem",method="POST",launch=launch,body={"code":[]})[0]==400
    assert db.execute("SELECT credits FROM users WHERE id=17").fetchone()[0]==4
    assert request("/api/users?page=9999999999999999999",signed(17))[0]==400
    assert request("/api/users?page=0&page=1",signed(17))[0]==400
    for _ in range(4): assert not request("/api/bonus/redeem",method="POST",launch=launch,body={"code":"UNKNOWN"})[2]["ok"]
    database.ensure_schema(db)
    assert ns["_promo_blocked"](18)
    monitor.flush(db,ns["db_lock"])
    assert db.execute("SELECT n FROM security_daily WHERE event='api_auth'").fetchone()[0]>0
    assert db.execute("SELECT n FROM security_daily WHERE event='promo_failed'").fetchone()[0]>=5
finally:
    srv.shutdown(); srv.server_close()
ns["MINIAPP_URL"]=""
assert len(ns["stats_keyboard"]().rows)==1
print("PASS: admin isolation, scoped bonus tokens, real promo redemption and replay protection, CORS")
