"""Offline integration: actual HTTP server, HMAC admin auth and inline launch."""
import ast
import hashlib
import hmac
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etaqdimot import miniapp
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
names = ["verify_init_data","start_api_server","analytics_webapp_url","stats_keyboard","main_menu_keyboard"]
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
def request(path, token="", method="GET"):
    req=urllib.request.Request(base+path, headers={"X-Init-Data": token,
        "Origin":"https://deanwinchesterbot.github.io"}, method=method)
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
    assert status==204 and headers["Access-Control-Allow-Headers"]=="X-Init-Data"
finally:
    srv.shutdown(); srv.server_close()
ns["MINIAPP_URL"]=""
assert len(ns["stats_keyboard"]().rows)==1
print("PASS: inline admin launch, text menu, live HTTP endpoints, HMAC auth, CORS and no-API fallback")
