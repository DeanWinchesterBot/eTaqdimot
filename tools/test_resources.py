"""Real bounded archive streams, photos and metadata queue; no network."""
import ast, io, json, os, sqlite3, sys, tempfile, threading, time, uuid, zipfile
from pathlib import Path
from types import SimpleNamespace as N
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from etaqdimot import resources
from PIL import Image
class Response:
    status_code=200
    headers={}
    def raise_for_status(self): pass
    def iter_content(self,n): yield b"abc"; yield b"def"
    def __enter__(self): return self
    def __exit__(self,*a): pass
assert b"".join(resources.bounded_chunks(Response(),6))==b"abcdef"
try: list(resources.bounded_chunks(Response(),5)); raise AssertionError("oversize accepted")
except ValueError: pass
calls=[]
def fetch(url,**kw):
    calls.append((url,kw))
    return Response()
assert b"".join(resources.telegram_chunks(N(get_file=lambda f:N(file_size=6,file_path="documents/test")),N(get=fetch),"dummy","id",6))==b"abcdef"
assert calls[0][1]["stream"] and not calls[0][1]["allow_redirects"]
with tempfile.TemporaryDirectory() as tmp:
    arc=Path(tmp)/"out.zip"
    resources.stream_zip(arc,[{"name":"one.txt"},{"name":"ONE.txt"}],lambda _:iter([b"abc",b"def"]))
    with zipfile.ZipFile(arc) as z:
        assert z.namelist()==["one.txt","ONE (2).txt"]
        assert all(z.read(x)==b"abcdef" for x in z.namelist())
        assert z.testzip() is None
    im=Image.new("RGB",(2400,1200),"red");buf=io.BytesIO();im.save(buf,"PNG")
    with Image.open(io.BytesIO(resources.compact_photo(buf.getvalue()))) as resized:
        assert resized.size==(1600,800) and resized.format=="JPEG"
p=ast.parse((root/"app.py").read_text());nodes={n.name:n for n in p.body if isinstance(n,ast.FunctionDef)}
ns=dict(file_lock=threading.Lock(),user_files={},pending_bytes={},FILE_TOTAL_MB=200,FILE_GLOBAL_MB=2000,MB=1048576,FILE_TTL_MIN=30,time=time,uuid=uuid)
names=["reserve_space","commit_file","get_user_files","clear_user_files","cleanup_expired","release_space"]
exec(compile(ast.Module(body=[nodes[n] for n in names],type_ignores=[]),"<queue>","exec"),ns)
assert ns["reserve_space"](1,100) is None
ns["commit_file"](1,100,"file-id","test.txt",100)
old=ns["get_user_files"](1)
assert old[0]["file_id"]=="file-id" and "path" not in old[0] and ns["pending_bytes"]=={}
assert ns["reserve_space"](1,200) is None
ns["commit_file"](1,200,"new-id","new.txt",200)
ns["clear_user_files"](1,old)
assert [x["file_id"] for x in ns["get_user_files"](1)]==["new-id"]
ns["user_files"][1][0]["ts"]=0;ns["cleanup_expired"]();assert not ns["get_user_files"](1)
print("PASS: stream caps, ZIP CRC and duplicate filenames, photo dimensions, reference-only queue and concurrent upload preservation")
# Exercise actual bot ZIP orchestration with Telegram IDs and a fake transport.
sent=[]
def send_document(chat,f,**kw):
    sent.append(f if isinstance(f,str) else f.read())
ns.update(main_menu_keyboard=lambda _:None, L=lambda uid,t:t,
          _zip_slots=threading.BoundedSemaphore(1),bot=N(send_document=send_document,send_message=lambda *a,**k:N(message_id=1)),
          resources=resources, telegram_file_chunks=lambda file_id,lim:iter([file_id.encode()]),
          FILE_MAX_MB=20,ZIP_PART_MB=45,os=os,finish_status=lambda *a:None,safe_err=str,
          _remove=lambda p:Path(p).unlink(missing_ok=True))
for name in ("split_parts","run_zip"):
    exec(compile(ast.Module(body=[nodes[name]],type_ignores=[]),"<zip-bot>","exec"),ns)
ns["commit_file"](1,0,"a","a.txt",1)
ns["run_zip"](1,1)
assert sent[-1]=="a" and not ns["get_user_files"](1)
ns["commit_file"](1,0,"b","b.txt",1)
ns["commit_file"](1,0,"c","c.txt",1)
with tempfile.TemporaryDirectory() as tmp:
    old=os.getcwd()
    try:
        os.chdir(tmp);ns["run_zip"](1,1)
        assert not list(Path(tmp).iterdir())
    finally: os.chdir(old)
with zipfile.ZipFile(io.BytesIO(sent[-1])) as arc:
    assert arc.read("b.txt")==b"b" and arc.read("c.txt")==b"c"
assert not ns["get_user_files"](1)
print("PASS: actual bot single-file reuse and streamed multi-file archive, no lingering disk files")
