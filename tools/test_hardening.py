"""Offline security regressions. All network tests target only this temporary loopback server."""
import io,sys,zipfile,sqlite3,threading,time,socket,urllib.request,urllib.error
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import security,database,miniapp
from pptx import Presentation

def rejects(fn,*args):
    try:fn(*args)
    except ValueError:return
    raise AssertionError("Rejected input was accepted")
b=io.BytesIO();Presentation().save(b)
normal=b.getvalue();assert "presentationml.presentation.main+xml" in security.inspect_pptx(normal)
def mutate(name,content):
    dst=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(normal)) as src,zipfile.ZipFile(dst,"w",zipfile.ZIP_DEFLATED) as out:
        for i in src.infolist():
            if i.filename!=name:out.writestr(i.filename,src.read(i))
        out.writestr(name,content)
    return dst.getvalue()
for name,content in (
    ("../bad.txt",b"test"),("ppt/vbaProject.bin",b"not a macro"),
    ("ppt/embeddings/obj.bin",b"test"),("ppt/media/oversized.bin",b"x"*(13*security.MB)),
    ("ppt/_rels/extra.xml.rels",b'<Relationships><Relationship TargetMode="External" Target="https://example.test"/></Relationships>'),
    ("ppt/_rels/extra.xml.rels",'<!DOCTYPE x [<!ENTITY y "text">]><x>&y;</x>'.encode("utf-16"))):
    rejects(security.inspect_pptx,mutate(name,content))
for url in ("http://docs.google.com/a","https://127.0.0.1/x","https://docs.google.com.evil.test/x","https://u:p@docs.google.com/a","https://github.com:1234/x","https://[::1]/x"):
    rejects(security.trusted_template_url,url)
assert security.trusted_template_url("https://docs.google.com/presentation/d/example/export/pptx")=="docs.google.com"
r=security.RateLimit(limit=2,period=60,capacity=2)
assert r.allow(1,0) and r.allow(1,0) and not r.allow(1,0)
assert r.allow(2,0) and not r.allow(3,0) and r.allow(3,61)
assert "sample-secret" not in security.redact("token=sample-secret",["sample-secret"])
assert "sample-secret" not in security.redact("Authorization: Bearer sample-secret")
db=sqlite3.connect(":memory:");database.ensure_schema(db);lock=threading.Lock();m=security.Monitor()
for _ in range(5):m.record("api_auth")
m.record("unknown");m.flush(db,lock);assert m.summary(db,lock)[0]=={"api_auth":5}
events=[]
srv=miniapp.start_api_server(0,"https://example.test/app",lambda _:17,lambda:{"ok":True},lambda *a:{},lambda *a:{},str,security_event=events.append)
socks=[]
try:
    for _ in range(8):
        sock=socket.create_connection(("127.0.0.1",srv.server_port),timeout=2);sock.sendall(b"GET /api/ping HTTP/1.1\r\n");socks.append(sock)
    time.sleep(.25)
    with socket.create_connection(("127.0.0.1",srv.server_port),timeout=2) as other:
        assert b"503" in other.recv(4096)
    assert "api_busy" in events
    for sock in socks:sock.close()
    socks.clear();time.sleep(.15)
    url=f"http://127.0.0.1:{srv.server_port}/api/ping"
    assert urllib.request.urlopen(url,timeout=2).status==200
    try:urllib.request.urlopen(urllib.request.Request(url,headers={"Origin":"https://other.test"}),timeout=2)
    except urllib.error.HTTPError as e:assert e.code==400
    else:raise AssertionError("Untrusted origin accepted")
finally:
    for sock in socks:sock.close()
    srv.shutdown();srv.server_close()
print("PASS: normal PPTX, hostile ZIP/XML and external relationship rejection, trusted URL policy, token redaction, bounded rate state and HTTP workers, aggregate journal")

# Restore confirmation is bound to the requesting admin and a specific nonce.
import ast
from pathlib import Path
from types import SimpleNamespace as N
tree=ast.parse((Path(__file__).resolve().parents[1]/"app.py").read_text())
node=next(f for n in tree.body if isinstance(n,ast.If) for f in n.body if isinstance(f,ast.FunctionDef) and f.name=="cb_restore")
node.decorator_list=[]
pending={17:{"nonce":"abc","path":"dummy","ts":time.time()}}
removed=[];acks=[];audit=[]
ns=dict(ADMIN_IDS={17},is_private=lambda m:m.chat.type=="private",security_event=audit.append,
        ack=lambda *a:acks.append(a),pending_restore=pending,restore_lock=threading.Lock(),
        _remove_db=removed.append,time=time,RESTORE_TTL=120,
        bot=N(edit_message_text=lambda *args:None))
exec(compile(ast.Module(body=[node],type_ignores=[]),"<restore test>","exec"),ns)
def restore_call(data,typ="private",uid=17):
    return N(data=data,from_user=N(id=uid),message=N(chat=N(id=uid,type=typ),message_id=10))
for c in [restore_call("rst:yes"),restore_call("rst:wrong:yes"),restore_call("rst:abc:yes","group"),restore_call("rst:abc:yes",uid=18)]:
    ns["cb_restore"](c);assert 17 in pending and not removed
ns["cb_restore"](restore_call("rst:abc:no"));assert not pending and removed==["dummy"]
ns["cb_restore"](restore_call("rst:abc:yes"));assert removed==["dummy"] and audit.count("restore_denied")==5
print("PASS: restore confirmation rejects stale, replayed, group and unauthorized callbacks")
