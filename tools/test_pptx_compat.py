"""Verify metadata follows actual slides and notes without changing editable content."""
import sys,tempfile,zipfile
from pathlib import Path
from lxml import etree
from pptx import Presentation
from pptx.util import Inches
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import pptx_compat
from pptx.oxml.ns import qn
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/"test.pptx"
    prs=Presentation()
    prs.slide_width=12192000
    prs.slide_height=Inches(7.5)
    for i in range(3):
        s=prs.slides.add_slide(prs.slide_layouts[0])
        s.shapes.title.text=f"Editable title {i}"
        if i==1: s.notes_slide.notes_text_frame.text="Image credit"
    pptx_compat.save(prs,p)
    with zipfile.ZipFile(p) as z:
        assert z.testzip() is None
        root=etree.fromstring(z.read("ppt/presentation.xml"))
        assert root.find(qn("p:sldSz")).get("type")=="screen16x9"
        assert len(root.find(qn("p:notesMasterIdLst")))==1
        meta=etree.fromstring(z.read("docProps/app.xml"))
        assert meta.findtext("{%s}Slides"%pptx_compat.EP)=="3"
        assert meta.findtext("{%s}Notes"%pptx_compat.EP)=="1"
    loaded=Presentation(p)
    assert len(loaded.slides)==3
    assert loaded.slides[1].notes_slide.notes_text_frame.text=="Image credit"
    assert loaded.slides[2].shapes.title.text=="Editable title 2"
    pptx_compat.save(loaded,p)
    assert len(Presentation(p).slides)==3
print("PASS: mobile compatibility metadata, slide and note count, editable text, archive integrity")
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp)/"empty.pptx"
    prs=Presentation()
    prs.slides.add_slide(prs.slide_layouts[6])
    try:pptx_compat.save(prs,p)
    except ValueError: pass
    else:raise AssertionError("Empty slide passed validation")
print("PASS: reject empty generated slide before delivery")
