import io,tempfile,time,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
from etaqdimot import research,photo_store,engine_bridge
with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'photos.sqlite3';clock=[1000.]
    store=photo_store.PhotoStore(path,lambda:clock[0])
    buf=io.BytesIO();Image.new("RGB",(400,400),"blue").save(buf,format="JPEG");raw=buf.getvalue()
    credits={"source":"https://commons.wikimedia.org/?curid=123","artist":"Fixture","title":"Test.jpg","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/"}
    assert store.put("test jpg",(raw,credits))
    assert not store.put("rejected",(raw,{**credits,"license":"CC BY-NC 4.0"}))
    store.close();store=photo_store.PhotoStore(path,lambda:clock[0])
    assert store.get("test jpg")[0]==raw
    clock[0]+=photo_store.TTL+1
    assert store.get("test jpg") is None
    store.close()
assert not research.language_ok("Qədim dövrü və mədəniyyət haqqında məlumat verilir.","uz")
assert not research.language_ok("Bu mavzu va ushbu usul orqali maʼlumotlar bilan ishlanadi.","en")
assert engine_bridge.open_private(":memory:",{}) is None
class Local:
    def generate(self,topic,count,lang,seconds):return [topic,count,lang]
assert engine_bridge.generate(None,Local(),"Test",3,"uz",5)==["Test",3,"uz"]
print("PASS persistent attributed photo cache, expiry/rejected license, language isolation, private module opt-in and local fallback")
