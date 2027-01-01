"""Offline check: real photos first, bounded remote fallback, visible AI labels and cleanup."""
import ast, base64, io, json, os, sqlite3, sys, threading, time
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from etaqdimot import image_generator, images, pptx_renderer, design_studio, database
assert images.matches_entity("Amir Temur","Tamerlane portrait painting")
assert not images.matches_entity("Amir Temur","random king portrait")
assert "Timur portrait" in images.query_variants("Amir Temur portrait")
assert images.request_for({"title":"Ancient Japanese pottery"},"Japan",2)[0]=="Ancient Japanese pottery"
buf=io.BytesIO();Image.new("RGB",(180,180),"blue").save(buf,"PNG")
payload=json.dumps({"success":True,"result":{"image":base64.b64encode(buf.getvalue()).decode()}}).encode()
class Response:
    status_code=200
    headers={}
    def __enter__(self): return self
    def __exit__(self,*a):pass
    def raise_for_status(self):pass
    def iter_content(self,n):yield payload
calls=[]
def post(url,**kw):
    calls.append((url,kw))
    assert url.endswith(image_generator.MODEL)
    assert not kw["allow_redirects"]
    return Response()
os.environ["CLOUDFLARE_ACCOUNT_ID"]="a"*32
os.environ["CLOUDFLARE_API_TOKEN"]="fake-test-token"
assert image_generator.configured()
count=[0]
def reserve():
    count[0]+=1
    return True
g=image_generator.Generator(N(post=post),reserve,str)
catalog=design_studio.catalog()
slides=[{"title":"Amir Temur","points":["Overview"]}]+[
    {"title":f"Timurid architecture {i}","points":["Architecture: Historic buildings connect urban architecture and culture."],"image_query":"Timurid architecture","image_entity":"Timurid architecture"} for i in range(1,7)
]+[{"title":"Conclusion","points":["Summary"]}]
def stock(task,*args):
    idx, entity, query, path=task
    if idx==1:
        Image.new("RGB",(180,180),"green").save(path)
        return idx,path
    return idx,None
with TemporaryDirectory() as d:
    cwd=os.getcwd();os.chdir(d)
    try:
        r=pptx_renderer.Renderer(catalog,{x["id"]:x for x in catalog},catalog,
            build_file=None,download_image=stock,remove=os.remove,use_images=True,max_images=8,
            generate_image=g)
        r.build(slides,"out.pptx",template=catalog[0]["id"],lang="en")
        deck=Presentation("out.pptx")
        assert len(deck.slides)==8
        assert count[0]==4 and len(calls)==4
        assert sum(any(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sh in sl.shapes) for sl in deck.slides)==5
        assert sum(any(sh.has_text_frame and "AI illustration" in sh.text for sh in sl.shapes) for sl in deck.slides)==4
        assert not list(Path(".").glob("img_*"))
    finally:os.chdir(cwd)
# Test persisted daily cap; no DB schema change needed.
db=sqlite3.connect(":memory:",check_same_thread=False);database.ensure_schema(db)
node=next(x for x in ast.parse((Path(__file__).resolve().parents[1]/"app.py").read_text()).body if isinstance(x,ast.FunctionDef) and x.name=="reserve_generated_image")
ns=dict(time=time,json=json,db_lock=threading.Lock(),_db=db)
exec(compile(ast.Module(body=[node],type_ignores=[]),"app.py","exec"),ns)
assert sum(ns["reserve_generated_image"]() for _ in range(40))==30
print("PASS: exact identity aliases, stock-first image fallback, four generated-image limit, captions, cleanup and persistent daily cap")
