"""Regression: Uzbek detection, actual photo placement, PDF without LibreOffice."""
import ast, io, json, math, os, random, sys, tempfile, threading, uuid, hashlib, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from etaqdimot import design_studio as ds, images, pdf, pdf_native, text, pptx_renderer
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from PIL import Image
assert text.resolve_language("Yaponiya tarixi","auto")=="uz"
assert text.resolve_language("Yaponiya tarixi","ru")=="ru"
assert text.resolve_language("History of Japan","auto")=="en"
assert text.resolve_language("Ўзбекистон тарихи","auto")=="uzc"
try:
    text.require_language([{"title":"Cömon dövrü və ilkin məskunlaşma","points":["Qədim dövrlərdən müasir dövrə qədər Yaponiya sivilizasiyasının əsas mərhələləri."]}],"uz")
    raise AssertionError("wrong language accepted")
except ValueError: pass
assert images.relevance("Japanese Jomon pottery","Japan Jomon pottery museum")>0
assert images.relevance("Japanese Jomon pottery","American pottery museum")==0
cat=ds.catalog();t=next(t for t in cat if t["name"]=="Nordic")
def fake_photo(task,deadline=None,*args):
    idx,_,query,path=task
    Image.new("RGB",(1000,700),(40+idx*20,70,140)).save(path,"JPEG")
    if idx==1:
        Path(path+".json").write_text(json.dumps({"artist":"Test photographer","license":"CC BY 4.0","source":"https://commons.wikimedia.org/?curid=123","license_url":"https://creativecommons.org/licenses/by/4.0/","title":"Test photograph"}))
    return idx,path
engine = pptx_renderer.Renderer(cat, {t["id"]:t}, cat,
    build_file=lambda *a,**kw: (_ for _ in ()).throw(AssertionError("unexpected file template")),
    download_image=fake_photo, remove=lambda p:Path(p).unlink(missing_ok=True),
    use_images=True, max_images=8)
points=["Qadimgi hayot: Yaponiyada ilk aholi ovchilik va baliqchilik bilan shug‘ullangan hamda tabiiy resurslardan foydalanib, turli xil asboblar tayyorlagan.",
        "Hunarmandchilik: Jomon davri aholisi sopol idishlar yasab, turmush sharoitiga mos shakllar va naqshlar yaratgan, bu esa mahalliy madaniyatni rivojlantirgan.",
        "Jamiyat: Odamlar kichik jamoalarda yashagan va birgalikda faoliyat yuritgan, yashash joylari vaqt o‘tishi bilan yanada murakkab tuzilishga ega bo‘lgan."]
slides=[{"title":"Yaponiya tarixi","points":["Qadimgi davrlardan zamonaviy tarixgacha"]},
        {"title":"Jomon davri","points":points,"highlight":"Jomon madaniyati tarixiy rivojlanishga asos bo‘lgan.","image_query":"Japanese Jomon pottery"},
        {"title":"Yayoi davri","points":points,"highlight":"Dehqonchilikning rivojlanishi.","image_query":"Japanese Yayoi village"},
        {"title":"Xulosa","points":points}]
with tempfile.TemporaryDirectory() as tmp:
    old=os.getcwd()
    try:
        os.chdir(tmp)
        out=Path(tmp)/"test.pptx"; dest=Path(tmp)/"test.pdf"
        assert pptx_renderer.studio_photo_fits(t,slides[1],2)
        engine.build(slides,str(out),template=t["id"])
        prs=Presentation(out)
        assert sum(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sl in prs.slides for sh in sl.shapes)==2
        assert "Test photographer" in prs.slides[1].notes_slide.notes_text_frame.text
        # Nordic's content slides should not contain the cover's circular decorations.
        assert not any(sh.shape_type==MSO_SHAPE_TYPE.AUTO_SHAPE and sh.auto_shape_type==MSO_SHAPE.OVAL for sh in prs.slides[2].shapes)
        os.environ["PDF_NATIVE_ONLY"]="1";pdf.convert(out,dest)
        assert dest.read_bytes().startswith(b"%PDF-") and b"/Count 4" in dest.read_bytes()
        if os.environ.get("SAVE_HOTFIX_PREVIEW"):
            import shutil;shutil.copyfile(dest,os.environ["SAVE_HOTFIX_PREVIEW"])
    finally:os.chdir(old)
# Prefer the actual historical entity, rejecting unrelated people and monuments.
assert images.relevance("Abdulla Qodiriy portrait","Abdulla Qadiri 1925","Abdulla Qodiriy")>0
assert images.relevance("Abdulla Qodiriy portrait","An Uzbek writer portrait","Abdulla Qodiriy")==0
assert images.relevance("Abdulla Qodiriy portrait","Abdulla Qodiriy monument","Abdulla Qodiriy")==0
assert images.relevance("Tokyo earthquake ruins","Tokyo tower landscape","Tokyo")==0
assert images.request_for({"image_query":"writer portrait"},"Abdulla Qodiriy",1)==("Abdulla Qodiriy portrait","Abdulla Qodiriy")
# Four spaced real embedded image shapes; stages and selected template metadata.
with tempfile.TemporaryDirectory() as tmp:
    old=os.getcwd()
    try:
        os.chdir(tmp)
        deck_data=[slides[0]]+[{"title":f"Tarixiy bosqich {i}","points":points,"highlight":slides[1]["highlight"],"image_entity":"Japan","image_query":f"Japan historical pottery period {i}"} for i in range(1,9)]+[slides[-1]]
        meta={}; progress=[]
        out=Path(tmp)/"ten.pptx"
        engine.build(deck_data,str(out),template=t["id"],render_meta=meta,progress=lambda *a:progress.append(a))
        assert meta["template_id"]==t["id"]
        assert progress[0][0]=="photos" and progress[-1][0]=="render"
        prs=Presentation(out)
        assert len(prs.slides)==10 and sum(sh.shape_type==MSO_SHAPE_TYPE.PICTURE for sl in prs.slides for sh in sl.shapes)==5
        assert not list(Path(tmp).glob("img_*"))
    finally: os.chdir(old)
print("PASS: cover photo and four spaced embedded images across 10 slides, strict named-entity matching, progress and template metadata, native PDF")
