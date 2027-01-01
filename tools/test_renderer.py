"""Exercise the extracted renderer without Telegram, network or production data."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pptx import Presentation
from etaqdimot import design_studio, pptx_renderer, profiles

slides = [
    {"title": "Yaponiya tarixi", "points": ["Tarixiy bosqichlar"]},
    {"title": "Jomon davri", "points": ["Madaniyat: Sopol idishlar ishlab chiqarilgan."], "highlight": "Tarixiy meros"},
    {"title": "Xulosa", "points": ["Tarixiy taraqqiyot"]},
]
catalog = design_studio.catalog()
local = {"id": 999, "name": "Local template", "kind": "pptx", "font": "Calibri"}
with TemporaryDirectory() as directory:
    folder = Path(directory)
    template_file = folder / "template.pptx"
    prs = Presentation()
    prs.slides.add_slide(prs.slide_layouts[0]).shapes.title.text = "Sample only"
    prs.save(template_file)
    def build_file(items, output, t, author="", extra=""):
        return pptx_renderer.build_pptx_file(items, output, t, author, extra,
                                            ensure_template_file=lambda _: template_file)
    def engine(templates, build=build_file):
        return pptx_renderer.Renderer(templates, {t["id"]:t for t in templates}, catalog,
            build_file=build, download_image=lambda *args: None,
            remove=lambda p:Path(p).unlink(missing_ok=True), use_images=False, max_images=0)
    out = folder / "result.pptx"
    renderer = engine(catalog + [local])
    def check(t):
        meta = {}
        assert renderer.build(slides, str(out), template=t["id"], author="Test Author", extra=profiles.pack("Test University", ""), fixed=True, render_meta=meta) == t["name"]
        assert meta["template_id"] == t["id"]
        deck = Presentation(out)
        assert len(deck.slides) == len(slides)
        texts = "\n".join(sh.text for sl in deck.slides for sh in sl.shapes if sh.has_text_frame)
        assert "Yaponiya tarixi" in texts and "Jomon davri" in texts and "Test Author" in texts
        assert "Sample only" not in texts
        assert "Test University" in "\n".join(sh.text for sh in deck.slides[0].shapes if sh.has_text_frame)
        assert all("Test University" not in sh.text and "Test Author" not in sh.text for sl in list(deck.slides)[1:] for sh in sl.shapes if sh.has_text_frame)
        assert profiles.MARKER not in texts
    for t in catalog + [local]:
        check(t)
    def broken(*args, **kwargs):
        raise OSError("test missing template")
    renderer = engine(catalog + [local], broken)
    try:
        renderer.build(slides, str(out), template=999, fixed=True)
    except OSError:
        pass
    else:
        raise AssertionError("Fixed imported template must not silently change")
    meta = {}
    renderer.build(slides, str(out), template=999, render_meta=meta)
    assert meta["template_id"] in {t["id"] for t in catalog}
    renderer = engine(catalog[1:])
    check(catalog[0])
    try:
        renderer.build(slides, str(out), template=100000, fixed=True)
    except ValueError:
        pass
    else:
        raise AssertionError("Missing fixed template must not silently change")
print("PASS: all 20 studio styles, imported PPTX, fixed IDs and fallback behavior")
