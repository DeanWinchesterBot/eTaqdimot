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
parallel_gate=threading.Barrier(3,timeout=3)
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
        assert count[0]==6 and len(calls)==6
        picture_indices = [i for i, sl in enumerate(deck.slides) if any(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sh in sl.shapes)]
        assert picture_indices[0]==0 and picture_indices[-1]==11
        assert all(b-a>=2 for a,b in zip(picture_indices[1:],picture_indices[2:]))
        assert sum(any(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sh in sl.shapes) for sl in deck.slides)==7
        assert sum(any(sh.has_text_frame and "AI illustration" in sh.text for sh in sl.shapes) for sl in deck.slides)==6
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
ns=dict(time=time,json=json,db_lock=threading.Lock(),_db=db,image_generator=image_generator)
exec(compile(ast.Module(body=[node],type_ignores=[]),"app.py","exec"),ns)
reserve_quota=ns["reserve_generated_image"]
day=time.strftime("%Y-%m-%d",time.gmtime())
db.execute("INSERT INTO settings(key,value) VALUES('image_gen_quota',?)",(json.dumps({"day":day,"count":30}),))
db.commit()
assert reserve_quota(reserve=False)==70  # V31 usage preserved
assert [image_generator.adaptive_limit(n) for n in (100,70,30,10,0)]==[8,4,2,1,0]
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=8) as pool:
    assert sum(pool.map(lambda _: reserve_quota(),range(90)))==70
assert reserve_quota(reserve=False)==0
db.execute("UPDATE settings SET value=? WHERE key='image_gen_quota'",(json.dumps({"day":"2000-01-01","count":100,"blocked":True}),))
db.commit()
assert reserve_quota(reserve=False)==100
assert reserve_quota()
class LimitedResponse(Response):
    status_code=429
    def iter_content(self,n): yield b'{"errors":[{"code":3036}]}'
limited=image_generator.Generator(N(post=lambda *a,**kw:LimitedResponse()),reserve_quota,str,
    available=lambda:reserve_quota(reserve=False), exhausted=lambda:reserve_quota(reserve=False,block=True))
assert limited.deck_limit()==8
assert limited({}, "topic", "topic", "", "unused.jpg", time.monotonic()+20) is None
assert limited.deck_limit()==0 and reserve_quota(reserve=False)==0
assert not reserve_quota()
image_generator._cooldowns.clear()
print("PASS: 100/day UTC quota, migration, concurrent reservations, adaptive caps, provider exhaustion")
print("PASS: exact identity aliases, stock-first image fallback, cover and bounded generated-image fallback, captions, cleanup and persistent daily cap")

# Simulate a real 15-page research deck with only one web image. Every missing
# eligible image is covered by a visibly labeled, distinct AI illustration.
with TemporaryDirectory() as folder:
    cwd=os.getcwd();os.chdir(folder)
    try:
        data=[{"source":"Research Engine","title":"Environmental science","points":["Introduction to environmental science."]}]
        data += [{"title":f"Environmental process {i}","points":["Process: Plants and water interact with their environment."],"research_query":f"environmental process {i}","source_ref":{"origin":"wikipedia","url":"https://en.wikipedia.org/wiki/Environmental_science","title":"Environmental science"}} for i in range(1,15)]
        def web(task,*a):
            i,_,_,filename=task
            if i!=1:return i,None
            Image.new("RGB",(240,180),(30,160,50)).save(filename,"JPEG")
            return i,filename
        def gen(item,topic,query,entity,filename,deadline):
            assert not query.startswith("research-photo:")
            i=int(Path(filename).name.split("_")[1])
            Image.new("RGB",(180,240),(20+i*12,50,100)).save(filename,"JPEG")
            Path(filename+".json").write_text(json.dumps({"generated":True,"title":query,"artist":"FLUX","license":"AI illustration","source":"Cloudflare","license_url":""}))
            return filename
        r=pptx_renderer.Renderer(catalog,{x["id"]:x for x in catalog},catalog,build_file=None,download_image=web,remove=os.remove,use_images=True,max_images=8,generate_image=gen)
        r.build(data,"research.pptx",template=next(t["id"] for t in catalog if t["name"]=="Medical"),lang="en")
        deck=Presentation("research.pptx")
        assert len(deck.slides)==15
        assert any(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sh in deck.slides[0].shapes)
        assert sum(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sl in deck.slides for sh in sl.shapes)==8
        assert "Environmental science" in " ".join(sh.text for sh in deck.slides[0].shapes if sh.has_text_frame)
        assert not list(Path(".").glob("img_*"))
    finally:os.chdir(cwd)
print("PASS: 15 research slides, title image plus 7 spaced content images with web-first AI fallback")
