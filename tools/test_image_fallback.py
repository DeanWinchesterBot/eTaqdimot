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
parallel_gate=threading.Barrier(2,timeout=3)
def post(url,**kw):
    calls.append((url,kw))
    assert url.endswith(image_generator.MODEL)
    assert not kw["allow_redirects"]
    assert "photorealistic" in kw["json"]["prompt"] and "No cartoon" in kw["json"]["prompt"]
    assert "not a fake archival photo" in kw["json"]["prompt"]
    parallel_gate.wait()  # fails if FLUX requests are accidentally serialized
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
    {"title":f"Timurid architecture {i}","points":["Architecture: Historic buildings connect urban architecture and culture."],"image_query":"Timurid architecture","image_entity":"Timurid architecture"} for i in range(1,13)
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
        assert len(deck.slides)==14
        assert count[0]==4 and len(calls)==4
        picture_indices = [i for i, sl in enumerate(deck.slides) if any(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sh in sl.shapes)]
        assert picture_indices[0]==1 and picture_indices[-1]==11
        assert all(b-a>=2 for a,b in zip(picture_indices,picture_indices[1:]))
        assert sum(any(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sh in sl.shapes) for sl in deck.slides)==5
        assert sum(any(sh.has_text_frame and "AI illustration" in sh.text for sh in sl.shapes) for sl in deck.slides)==4
        assert not list(Path(".").glob("img_*"))
    finally:os.chdir(cwd)
# Predictable alternating pages, never front-loaded under a cap, named visuals preferred.
def candidates(last):
    return [(i,"","specific object",str(i)) for i in range(1,last)]
assert [t[0]+1 for t in images.spaced_tasks(candidates(9),9,8)] == [2,4,6,8]
long = images.spaced_tasks(candidates(29),29,8)
assert len(long)==8 and long[0][0]==1 and long[-1][0]==27
assert images.spaced_tasks([(1,"","object","a"),(2,"Named monument","monument","b")],3,8)[0][0]==2
assert [t[0] for t in images.spaced_tasks([(2,"","object","a"),(5,"","object","b")],7,8)]==[2,5]
assert not images.spaced_tasks(candidates(9),9,0)
# Test persisted daily cap; no DB schema change needed.
db=sqlite3.connect(":memory:",check_same_thread=False);database.ensure_schema(db)
node=next(x for x in ast.parse((Path(__file__).resolve().parents[1]/"app.py").read_text()).body if isinstance(x,ast.FunctionDef) and x.name=="reserve_generated_image")
ns=dict(time=time,json=json,db_lock=threading.Lock(),_db=db)
exec(compile(ast.Module(body=[node],type_ignores=[]),"app.py","exec"),ns)
assert sum(ns["reserve_generated_image"]() for _ in range(40))==30
print("PASS: exact identity aliases, stock-first image fallback, four generated-image limit, captions, cleanup and persistent daily cap")
