"""PowerPoint rendering: editable shapes, imported templates and image placement.

The caller supplies the live template registry and existing download/cleanup callbacks.
There is no Telegram client, database connection or AI call in this module.
"""
import os
import math
import random
import re
import threading
import time
import uuid
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from . import design_studio, images as image_quality, resources, security, pptx_compat, research, profiles
from .text import localize_text, _AUTHOR_LABEL

_SECRET_ENVS = ("BOT_TOKEN", "GEMINI_API_KEY", "PEXELS_API_KEY", "PIXABAY_API_KEY",
                "GROQ_API_KEY", "MISTRAL_API_KEY", "OPENROUTER_API_KEY", "BACKUP_PASSWORD")

def safe_err(e, n=200):
    """Xato matnini loglarga yozishdan oldin API kalitlari va bot tokenini yashiradi."""
    return security.redact(e, [(os.environ.get(name) or "").strip() for name in _SECRET_ENVS], n)

EXTRA_ON_TITLE = os.environ.get("EXTRA_ON_TITLE", "1") == "1"
TPL_FONTS = {"Calibri": 1.0, "Georgia": 1.10, "Arial": 1.12, "Cambria": 1.04}

def author_label() -> str:
    return _AUTHOR_LABEL.get(getattr(_ctx, "lang", "uz"), "✍")

FONT = "Calibri"
WHITE = RGBColor(255, 255, 255)


def rgb(t):
    return RGBColor(*t)


def lighter(c, k):
    return tuple(int(v + (255 - v) * k) for v in c)


_ctx = threading.local()

_TPL_DEFAULTS = {
    "card": (255, 255, 255), "header": "bar", "title": "dark", "cardstyle": "white",
    "badge": "oval", "font": "Calibri", "ff": 1.0,
}


def _tpl(n, name, emoji, dark, accent, bg, text, border, **kw):
    t = dict(_TPL_DEFAULTS)
    t.update({"id": n, "name": name, "emoji": emoji, "dark": dark, "accent": accent, "bg": bg,
              "text": text, "border": border})
    t.setdefault("head", dark)
    t.setdefault("hl", dark)
    t.update(kw)
    t["head"] = kw.get("head", dark)
    t["hl"] = kw.get("hl", dark)
    return t




def count_lines(text, pt, width_in, bold=False):
    import unicodedata
    factor = (0.56 if bold else 0.52) * getattr(_ctx, "ff", 1.0)
    per_line = max(1, int(width_in * 72 / (factor * pt)))
    lines, cur = 1, 0
    for word in text.split():
        need = sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in word)
        if cur and cur + need + 1 > per_line:
            lines += 1
            cur = 0
        elif cur:
            cur += 1
        cur += need
        if cur > per_line:
            lines += (cur - 1) // per_line
            cur = (cur - 1) % per_line + 1
    return lines


def fit_pair(head, body, width, height, max_pt, min_pt, head_extra=4):
    for body_pt in range(max_pt, min_pt - 1, -1):
        head_pt = body_pt + head_extra
        h = 0.1
        if head:
            h += count_lines(head, head_pt, width, True) * head_pt * 1.22 / 72
        h += count_lines(body, body_pt, width) * body_pt * 1.22 / 72
        if h <= height:
            return body_pt
    return min_pt


def fit_single(text, width, height, max_pt, min_pt, bold=True):
    for pt in range(max_pt, min_pt - 1, -1):
        if count_lines(text, pt, width, bold) * pt * 1.22 / 72 + 0.08 <= height:
            return pt
    return min_pt


def add_shape(slide, kind, x, y, w, h, fill, line=None):
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(1)
    shp.shadow.inherit = False
    return shp


def add_text(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.MIDDLE, align=PP_ALIGN.LEFT):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    for i, (text, pt, bold, color, space) in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        run = p.add_run()
        run.text = text
        run.font.name = getattr(_ctx, "font", FONT)
        run.font.size = Pt(pt)
        run.font.bold = bold
        run.font.color.rgb = rgb(color)
        p.space_after = Pt(space)
    return tb


def badge(slide, t, x, y, d, text, pt=18):
    if t.get("badge") == "square":
        c = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, d, d, t["accent"])
        c.adjustments[0] = 0.22
    else:
        c = add_shape(slide, MSO_SHAPE.OVAL, x, y, d, d, t["accent"])
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = str(text)
    r.font.name = getattr(_ctx, "font", FONT)
    r.font.size = Pt(pt)
    r.font.bold = True
    r.font.color.rgb = WHITE
    return c


def split_point(text):
    """"Sarlavha: jumla" ni ajratadi. 09:30 yoki 3:1 kabi raqamlar orasidagi ikki nuqta e'tiborga olinmaydi."""
    limit = min(len(text), 70)
    for i in range(limit):
        if text[i] != ":":
            continue
        if 0 < i < len(text) - 1 and text[i - 1].isdigit() and text[i + 1].isdigit():
            continue
        head, body = text[:i], text[i + 1:]
        if head.strip() and body.strip():
            return head.strip(), body.strip()
        break
    return "", text.strip()


def add_image(slide, t, path, x, y, w, h):
    pic = None
    try:
        from PIL import Image
        with Image.open(path) as im:
            ratio = im.width / im.height
        credit = None
        import json, os
        if os.path.isfile(path+".json"):
            with open(path+".json",encoding="utf-8") as f: credit=json.load(f)
        photo_h = h - .65 if credit else h
        if photo_h <= .2: return False
        pw = min(w,photo_h*ratio); ph = pw/ratio
        pic = slide.shapes.add_picture(path, Inches(x+(w-pw)/2), Inches(y+(photo_h-ph)/2), width=Inches(pw), height=Inches(ph))
        pic.line.color.rgb = rgb(t["border"])
        pic.line.width = Pt(1)
        if credit:
            attribution = ("AI illustration · FLUX" if credit.get("generated") else f"{str(credit.get('title','')).removeprefix('File:')[:65]}\n{credit['artist']} · {credit['license']}")
            add_text(slide,x,y+photo_h,w,.65,[(attribution,9,False,t.get("text",t["dark"]),0)])
            notes = slide.notes_slide.notes_text_frame
            if notes is not None:
                notes.text = f"Image: {credit['title']}\nAuthor: {credit['artist']}\nSource: {credit['source']}\nLicense: {credit['license']} {credit['license_url']}\nResized to fit."
        return True

    except Exception as e:
        print("Rasm joylashda xato:", safe_err(e))
        if pic is not None:   # yarim qo'shilgan rasm slaydda qolib ketmasin
            try:
                pic._element.getparent().remove(pic._element)
            except Exception:
                pass
        return False


def slide_base(prs, t):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide._element.set("showMasterSp","0")
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(t["bg"])
    return slide


def draw_header(slide, t, title, number):
    style = t.get("header", "bar")
    if style in ("bar", "band"):
        add_shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, 13.333, 1.3, t["dark"])
        add_shape(slide, MSO_SHAPE.RECTANGLE, 0, 1.3, 13.333, 0.07 if style == "bar" else 0.16, t["accent"])
        tx, ty, tw, th, color = 0.65, 0.15, 10.9, 1.0, (255, 255, 255)
    elif style == "pill":
        pill = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.5, 0.3, 12.33, 0.95, t["dark"])
        pill.adjustments[0] = 0.5
        tx, ty, tw, th, color = 0.95, 0.3, 10.4, 0.95, (255, 255, 255)
    elif style == "side":
        add_shape(slide, MSO_SHAPE.RECTANGLE, 0, 0, 0.28, 7.5, t["accent"])
        add_shape(slide, MSO_SHAPE.RECTANGLE, 0.28, 1.25, 13.05, 0.03, t["border"])
        tx, ty, tw, th, color = 0.8, 0.15, 10.9, 1.0, t["head"]
    else:
        add_shape(slide, MSO_SHAPE.RECTANGLE, 0.7, 1.12, 1.4, 0.07, t["accent"])
        tx, ty, tw, th, color = 0.65, 0.15, 10.9, 0.95, t["head"]
    pt = fit_single(title, tw, th, 32, 20)
    add_text(slide, tx, ty, tw, th, [(title, pt, True, color, 0)])
    badge(slide, t, 12.0, 0.3 if style != "pill" else 0.42, 0.7, number)


def draw_highlight(slide, t, text):
    box = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, 0.7, 6.4, 11.95, 0.78, t["hl"])
    box.adjustments[0] = 0.2
    add_shape(slide, MSO_SHAPE.RECTANGLE, 0.7, 6.4, 0.12, 0.78, t["accent"])
    pt = fit_single(text, 11.3, 0.74, 18, 12)
    add_text(slide, 1.05, 6.4, 11.4, 0.78, [(text, pt, True, (255, 255, 255), 0)])


def draw_card(slide, t, x, y, w, h, radius):
    st = t.get("cardstyle", "white")
    if st == "tint":
        fill, line = lighter(t["accent"], 0.9), None
    elif st == "outline":
        fill, line = t["card"], t["accent"]
    else:
        fill, line = t["card"], t["border"]
    shp = add_shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill, line)
    shp.adjustments[0] = radius
    return shp


def layout_list(slide, t, points, top, bottom, img):
    n = len(points)
    gap = 0.15
    ch = (bottom - top - gap * (n - 1)) / n
    # rasm joylashmasa, kartalar butun kenglikni egallaydi (bo'sh joy qolmaydi)
    placed = bool(img) and add_image(slide, t, img, 9.35, top, 3.3, bottom - top)
    cw = 8.45 if placed else 11.95
    tw = cw - 1.45
    sizes = []
    for p in points:
        head, body = split_point(p)
        sizes.append(fit_pair(head, body, tw, ch - 0.06, 24, 12))
    pt = min(sizes)
    for i, p in enumerate(points):
        y = top + i * (ch + gap)
        head, body = split_point(p)
        draw_card(slide, t, 0.7, y, cw, ch, 0.12)
        badge(slide, t, 0.95, y + ch / 2 - 0.3, 0.6, i + 1)
        paras = []
        if head:
            paras.append((head, pt + 4, True, t["head"], 2))
        paras.append((body, pt, False, t["text"], 0))
        add_text(slide, 1.75, y + 0.05, tw, ch - 0.1, paras)


def layout_split(slide, t, points, top, bottom, img):
    n = len(points)
    placed = add_image(slide, t, img, 0.7, top, 3.9, bottom - top)
    x0, w = (4.9, 7.75) if placed else (0.7, 11.95)
    ih = (bottom - top) / n
    tw = w - 1.0
    pt = min(fit_pair(*split_point(p), tw, ih - 0.12, 24, 11) for p in points)
    for i, p in enumerate(points):
        y = top + i * ih
        head, body = split_point(p)
        add_text(slide, x0, y, 0.8, ih, [(str(i + 1), 34, True, t["accent"], 0)], align=PP_ALIGN.CENTER)
        paras = []
        if head:
            paras.append((head, pt + 4, True, t["head"], 2))
        paras.append((body, pt, False, t["text"], 0))
        add_text(slide, x0 + 0.9, y + 0.03, tw, ih - 0.06, paras)
        if i < n - 1:
            add_shape(slide, MSO_SHAPE.RECTANGLE, x0, y + ih - 0.01, w, 0.02, t["border"])


def layout_grid(slide, t, points, top, bottom, img=None):
    n = len(points)
    cols = 2 if n > 1 else 1
    rows = math.ceil(n / cols)
    gap = 0.2
    full_w = 11.95
    cw = (full_w - gap * (cols - 1)) / cols
    ch = (bottom - top - gap * (rows - 1)) / rows
    spans = []
    for i in range(n):
        last_alone = (i == n - 1 and n % cols == 1 and cols > 1)
        spans.append(full_w if last_alone else cw)
    pt = min(
        fit_pair(*split_point(p), w - 1.25, ch - 0.25, 20, 11)
        for p, w in zip(points, spans)
    )
    for i, p in enumerate(points):
        r, c = divmod(i, cols)
        x = 0.7 + c * (cw + gap)
        y = top + r * (ch + gap)
        w = spans[i]
        head, body = split_point(p)
        draw_card(slide, t, x, y, w, ch, 0.08)
        add_shape(slide, MSO_SHAPE.RECTANGLE, x + 0.02, y + 0.25, 0.08, ch - 0.5, t["accent"])
        badge(slide, t, x + 0.3, y + 0.2, 0.55, i + 1, 16)
        paras = []
        if head:
            paras.append((head, pt + 4, True, t["head"], 2))
        paras.append((body, pt, False, t["text"], 0))
        add_text(slide, x + 1.0, y + 0.12, w - 1.2, ch - 0.24, paras)


def _studio_point_fit(op):
    _, x, y, w, h, value, color, head_color = op
    head, body = split_point(value)
    return fit_pair(head, body, w - .10, h - .06, 25, 11, 3)


def _render_studio(prs, t, plan, image=None, fallback=None):
    """Render native PowerPoint shapes and text, preserving selectable/editable content."""
    slide = slide_base(prs, t)
    img = next((op for op in plan if op[0] == "image"), None)
    if img and not add_image(slide, t, image, *img[1:5]):
        plan = fallback
    kinds = {"rect": MSO_SHAPE.RECTANGLE, "round": MSO_SHAPE.ROUNDED_RECTANGLE,
             "oval": MSO_SHAPE.OVAL, "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
             "diamond": MSO_SHAPE.DIAMOND}
    for i, op in enumerate(plan):
        kind, x, y, w, h, *v = op
        if i == 0 or kind == "image":
            continue
        if kind in kinds:
            shape = add_shape(slide, kinds[kind], x, y, w, h, v[0])
            if kind == "round":
                shape.adjustments[0] = .09
        elif kind == "text":
            value, color, size, bold, align = v
            pt = fit_single(value, max(.2, w - .10), h - .06, size, 11, bold)
            add_text(slide, x, y, w, h, [(value, pt, bold, color, 0)],
                     align={"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}[align])
        elif kind == "point":
            value, color, head_color = v
            head, body = split_point(value)
            pt = _studio_point_fit(op)
            paras = [(head, pt+3, True, head_color, 2)] if head else []
            paras.append((body, pt, False, color, 0))
            add_text(slide, x, y, w, h, paras)
    return slide


def build_title_slide(prs, t, item, author: str = "", extra: str = "", image=None):
    # Keep the entire photo visible, with editable title/identity in a separate column.
    subtitle = split_point(item["points"][0])[1] if item.get("points") else ""
    name = f"{author_label()}: {author.strip()[:80]}" if author else ""
    organization = re.sub(r"\s+", " ", extra or "").strip()[:150] if EXTRA_ON_TITLE else ""
    def cover_plan(with_photo):
        style=t.get("cover","editorial")
        left=with_photo and style in ("campus","notebook","vintage","metro","mosaic","roadmap")
        x,w=(5.55,7.0) if left else (.75,7.0 if with_photo else 11.6)
        paper=t["bg"];tone=t["dark"];align="center" if not with_photo and style in ("academia","luxury") else "left"
        z=design_studio.background(t)
        if style in ("executive","pitch"):
            z.append(design_studio.rect(x-.25,.42,w+.35,6.65,tone))
            tone=design_studio.ink(tone)
        z.extend([design_studio.rect(x,.55,w,.065,t["accent"]),
                  design_studio.text(x,.90,w,2.35,item["title"],tone,45,True,align),
                  design_studio.text(x,3.35,w,1.10,subtitle,tone,21,False,align)])
        if name:z.append(design_studio.text(x,5.00,w,.65,name,tone,18,True,align))
        if organization:z.append(design_studio.text(x,5.72,w,.88,organization,tone,15,False,align))
        z.append(design_studio.rect(x,6.98,w,.055,t["accent"]))
        if with_photo:z.append(["image",.65 if left else 8.12,.65,4.55,6.28])
        return z
    # Large decorative cover symbols cannot cover text or leak across slides.
    # All built-in designs retain their own color palette and typeface.
    return _render_studio(prs,t,cover_plan(bool(image)),image,fallback=cover_plan(False))

def content_image_fits(item):
    """Keep photos only when the explanatory text still fits at a readable size."""
    points = item.get("points") or [""]
    height = (4.5 if item.get("highlight") else 5.35)
    card_height = (height - .15 * (len(points) - 1)) / len(points) - .1
    return all(fit_pair(*split_point(p), 6.75, card_height, 24, 11) >= 15 for p in points)


def content_grid_fits(item):
    points = item.get("points") or [""]
    rows = math.ceil(len(points) / 2)
    height = (4.5 if item.get("highlight") else 5.35)
    ch = (height - .2 * (rows - 1)) / rows - .25
    return all(fit_pair(*split_point(p), 4.625, ch, 20, 11) >= 15 for p in points)


def studio_photo_plan(t, item, number):
    for scale in (1.0,.82,.68,.55,.46):
        plan = design_studio.content_plan(t,item["title"],item.get("points") or [""],number,item.get("highlight") or "",image=True,photo_scale=scale)
        if min((_studio_point_fit(op) for op in plan if op[0]=="point"),default=0)>=13:
            return plan
    return None


def studio_photo_fits(t, item, number):
    return studio_photo_plan(t,item,number) is not None


def build_content_slide(prs, t, item, number, layout, img=None):
    if t.get("studio"):
        args = (t, item["title"], item.get("points") or [""], number, item.get("highlight") or "")
        plain = design_studio.content_plan(*args)
        if min((_studio_point_fit(op) for op in plain if op[0] == "point"), default=25) < 15:
            plain = design_studio.content_plan(*args, force_rows=True)
        plan = plain
        if img:
            photo_plan = studio_photo_plan(t,item,number)
            if photo_plan:
                plan = photo_plan
        return _render_studio(prs, t, plan, img, fallback=plain)
    slide = slide_base(prs, t)
    draw_header(slide, t, item["title"], number)
    points = item["points"] or [""]
    has_hl = bool(item.get("highlight"))
    top, bottom = 1.7, (6.2 if has_hl else 7.05)
    if img and not content_image_fits(item):
        img = None
    if layout == "split" and img:
        layout_split(slide, t, points, top, bottom, img)
    elif layout == "grid" and content_grid_fits(item):
        layout_grid(slide, t, points, top, bottom)
    else:
        layout_list(slide, t, points, top, bottom, img)
    if has_hl:
        draw_highlight(slide, t, item["highlight"])


def _in(emu) -> float:
    return (emu or 0) / 914400


def _find_ph(slide, kinds):
    for ph in slide.placeholders:
        try:
            if ph.placeholder_format.type in kinds:
                return ph
        except Exception:
            pass
    return None


def _fit_paras(paras, w_in, h_in, ff, max_size=26, min_size=11):
    _ctx.ff = ff
    for size in range(max_size, min_size - 1, -1):
        total = 0.0
        for head, body, bold in paras:
            txt = (head + ": " if head else "") + body
            total += count_lines(txt, size, w_in, bold) * size * 1.2 / 72 + max(4, size // 3) / 72
        if total <= h_in:
            return size
    return min_size


def _write_paras(shape, paras, size):
    tf = shape.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    for i, (head, body, bold) in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        if head:
            r = para.add_run()
            r.text = head + ": "
            r.font.bold = True
            r.font.size = Pt(size)
        r = para.add_run()
        r.text = body
        r.font.size = Pt(size)
        if bold:
            r.font.bold = True
        para.space_after = Pt(max(4, size // 3))


def _set_title(shape, text, max_size, ff):
    _ctx.ff = ff
    shape.text_frame.text = text
    size = fit_single(text, max(1.0, _in(shape.width) * 0.95), max(0.5, _in(shape.height) * 0.95), max_size, 16)
    for para in shape.text_frame.paragraphs:
        for r in para.runs:
            r.font.size = Pt(size)


def _textbox(prs, slide, left_in, top_in, w_in, h_in):
    return slide.shapes.add_textbox(Inches(left_in), Inches(top_in), Inches(w_in), Inches(h_in))


def build_pptx_file(slides_data: list, output_file: str, t: dict, author: str = "", extra: str = "", *, ensure_template_file) -> str:
    """Tayyor PowerPoint shabloni (.pptx/.potx) asosida taqdimot yig'adi: dizayn, ranglar va shriftlar shablonniki."""
    path = ensure_template_file(t)
    prs = Presentation(path)
    ff = TPL_FONTS.get(t.get("font"), 1.0)
    ids = prs.slides._sldIdLst
    for sld in list(ids):   # shablondagi namunaviy slaydlarni olib tashlaymiz
        prs.part.drop_rel(sld.rId)
        ids.remove(sld)
    for ext in prs.part._element.xpath('.//p:ext[@uri="{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"]'):
        ext.getparent().remove(ext)   # bo'limlar (sections) ro'yxati o'chirilgan slaydlarga ishora qilib, faylni "buzib" qo'ymasin
    for el in prs.part._element.xpath(".//p:custShowLst"):
        el.getparent().remove(el)
    layouts = list(prs.slide_layouts)
    tl = layouts[min(t.get("title_layout", 0), len(layouts) - 1)]
    cl = layouts[min(t.get("content_layout", 1), len(layouts) - 1)]
    sw, sh = _in(prs.slide_width), _in(prs.slide_height)
    extra = re.sub(r"\s+", " ", extra or "").strip()[:150] if EXTRA_ON_TITLE else ""

    def drop_empty(slide):
        for ph in list(slide.placeholders):
            if ph.has_text_frame and not ph.text_frame.text.strip():
                ph._element.getparent().remove(ph._element)

    # --- titul slayd
    item = slides_data[0]
    slide = prs.slides.add_slide(tl)
    title_ph = slide.shapes.title
    if title_ph is None:
        title_ph = _textbox(prs, slide, 0.7, sh * 0.25, sw - 1.4, 1.6)
    _set_title(title_ph, item["title"], 54, ff)
    lines = []
    if item["points"]:
        sub = split_point(item["points"][0])[1]
        if sub:
            lines.append(("", sub, False))
    if author:
        lines.append(("", f"{author_label()}: {author}", True))
    if extra:
        lines.append(("", extra, False))
    if lines:
        sub_ph = _find_ph(slide, (PP_PLACEHOLDER.SUBTITLE, PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT))
        if sub_ph is None:
            top = _in(title_ph.top) + _in(title_ph.height) + 0.2
            sub_ph = _textbox(prs, slide, _in(title_ph.left), top, max(2.0, _in(title_ph.width)), max(1.0, sh - top - 0.6))
        size = _fit_paras(lines, max(1.0, _in(sub_ph.width) * 0.9), max(0.5, _in(sub_ph.height) * 0.92), ff, 28, 12)
        _write_paras(sub_ph, lines, size)
    drop_empty(slide)

    # --- mazmun slaydlari
    for item in slides_data[1:]:
        slide = prs.slides.add_slide(cl)
        title_ph = slide.shapes.title
        if title_ph is None:
            title_ph = _textbox(prs, slide, 0.6, 0.4, sw - 1.2, 1.1)
        _set_title(title_ph, item["title"], 40, ff)
        paras = []
        for ptxt in item["points"]:
            head, body = split_point(ptxt)
            paras.append((head, body, False))
        if item.get("highlight"):
            paras.append(("", item["highlight"], True))
        body_ph = _find_ph(slide, (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT))
        if body_ph is None:
            top = _in(title_ph.top) + _in(title_ph.height) + 0.15
            body_ph = _textbox(prs, slide, 0.7, top, sw - 1.4, max(1.5, sh - top - 0.6))
        size = _fit_paras(paras, max(1.0, _in(body_ph.width) * 0.85), max(0.5, _in(body_ph.height) * 0.9), ff)
        _write_paras(body_ph, paras, size)
        drop_empty(slide)
    append_research_notes(prs,slides_data)
    pptx_compat.save(prs,output_file)
    return t["name"]


def append_research_notes(prs, items):
    for slide,item in zip(prs.slides,items):
        source=research.source_notes(item)
        if source:
            notes=slide.notes_slide.notes_text_frame
            if notes is not None:
                notes.text=(notes.text.strip()+"\n\n"+source).strip()


class Renderer:
    def __init__(self, templates, by_id, builtins, *, build_file, download_image, remove,
                 use_images, max_images, pixabay_key="", pexels_key="", error=safe_err, generate_image=None):
        self.templates = templates
        self.by_id = by_id
        self.builtins = builtins
        self.build_file = build_file
        self.download_image = download_image
        self.remove = remove
        self.use_images = use_images
        self.max_images = max_images
        self.pixabay_key = pixabay_key
        self.pexels_key = pexels_key
        self.error = error
        self.generate_image = generate_image

    def build(self, slides_data, output_file, template=0, author="", extra="", lang="uz",
              progress=None, render_meta=None, fixed=False):
        with resources.HEAVY_RENDER:
            return self._build_unlocked(slides_data, output_file, template, author, extra,
                                        lang, progress, render_meta, fixed)

    def _build_unlocked(self, slides_data: list, output_file: str, template: int = 0, author: str = "", extra: str = "", lang: str = "uz", progress=None, render_meta=None, fixed=False) -> str:
        _ctx.lang = lang
        org, extra = profiles.split(extra)
        if slides_data[0].get("source")=="Research Engine":extra=research.cover_metadata(extra)
        extra = profiles.cover(org, extra)
        prs = Presentation()
        prs.slide_width = 12192000  # exact 16:9 at 7.5 inches tall
        prs.slide_height = Inches(7.5)
        t = self.by_id.get(int(template or 0))
        if fixed and not t:
            t = next((x for x in self.builtins if x["id"] == template), None)
            if not t:
                raise ValueError("Asl shablon endi mavjud emas")
        t = t or random.choice(self.templates)
        if t.get("kind") == "pptx":
            try:
                if progress: progress("render")
                name = self.build_file(slides_data, output_file, t, author=author, extra=extra)
                if render_meta is not None: render_meta["template_id"] = t["id"]
                return name
            except Exception as e:   # fayl shabloni ishlamasa, taqdimot baribir tayyor bo'lsin
                if fixed: raise
                print(f"Fayl shabloni ({t['name']}) bilan yig'ib bo'lmadi, ichki shablon ishlatiladi:", self.error(e, 200))
                t = random.choice([x for x in self.templates if x.get("kind") != "pptx"] or self.builtins)
        if render_meta is not None: render_meta["template_id"] = t["id"]
        _ctx.font = t.get("font", FONT)
        _ctx.ff = t.get("ff", 1.0)
        last = len(slides_data) - 1
        research_only = slides_data[0].get("source") == "Research Engine"
        cycle = ["list", "split", "grid"]
        layouts = {}
        for idx in range(1, len(slides_data)):
            layouts[idx] = "grid" if idx == last else cycle[(idx - 1) % 3]
        image_paths, tasks = {}, []
        stamp = uuid.uuid4().hex   # bir vaqtda ishlayotgan so'rovlar rasm fayllarini aralashtirib yubormasligi uchun
        if progress: progress("photos")
        if self.use_images and self.max_images and not (research_only and slides_data[0].get("research_no_images")):
            candidates = []
            topic=(render_meta or {}).get("topic",slides_data[0]["title"])
            title_item=slides_data[0]
            if research_only:
                # Computed lessons use their verified diagrams, not fabricated documentary evidence.
                local_items=[x for x in slides_data[1:] if x.get("research_diagram") or x.get("research_flow")]
                local=local_items[0] if len(local_items)>1 else None
                computed=all(x.get("source_ref",{}).get("origin") in ("computed","original") for x in slides_data[1:])
                if local and computed:
                    title_item=dict(title_item)
                    title_item.update({k:local[k] for k in ("research_diagram","research_flow") if k in local})
                elif not computed:
                    title_item=dict(title_item,research_query=title_item.get("research_query") or topic[:100])
            for idx, item in enumerate(slides_data):
                if idx==0:item=title_item
                if idx==last and not research_only:
                    continue
                if research_only:
                    diagram=item.get("research_diagram",[])
                    flow=item.get("research_flow",[])
                    name=item.get("research_image","")
                    alternatives=item.get("research_images",[])[:2]
                    fallback=item.get("research_query","")
                    if diagram or flow:
                        query,entity=("research-diagram" if diagram else "research-flow"),"local"
                    else:
                        entity_id=item.get("research_entity_id","")
                        if not name and not alternatives and not fallback and not entity_id and not item.get("research_lookup"):
                            if idx==0 and computed:continue
                            if not self.generate_image:continue
                            fallback=(topic+" "+item["title"])[:100]
                        query,entity="research-photo:"+json.dumps({"names":[x for x in [name,*alternatives] if x],"query":fallback,"entity":entity_id,"lookups":item.get("research_lookup",[]),"language":item.get("research_lookup_lang","uz")},ensure_ascii=False),name
                else:
                    query, entity = image_quality.request_for(item, topic, max(1,idx))
                    if idx==0 and not query:query=topic[:120]
                fits = idx==0 or (studio_photo_fits(t, item, idx+1) if t.get("studio") else content_image_fits(item))
                if (research_only or image_quality.usable_query(query, entity) or self.generate_image is not None) and fits:
                    candidates.append((idx, entity, query, f"img_{idx}_{stamp}.jpg"))
            cover=[task for task in candidates if task[0]==0]
            tasks=cover+image_quality.spaced_tasks(candidates,last+1 if research_only else last,max(0,self.max_images-len(cover)))
            for idx, _, _, _ in tasks:
                if idx and layouts[idx] == "grid" and not t.get("studio"):
                    layouts[idx] = "list"
        try:
            print(f"Rasm qidiruv: {len(tasks)} ta mos slayd / {max(0,last if research_only else last-1)} ta; USE_IMAGES={self.use_images}, Pixabay={bool(self.pixabay_key)}, Pexels={bool(self.pexels_key)}")
            if tasks:
                seen_images = set()
                photo_deadline = time.monotonic() + (18 if self.generate_image else 30)
                claimed, claim_lock = set(), threading.Lock()
                # Search the beginning, end and largest gaps first, so a short
                # network deadline cannot concentrate successful photos up front.
                search_order, scheduled = [], set()
                while len(search_order) < len(tasks):
                    pool=tasks
                    if research_only:
                        # Known documentary images and local diagrams before uncertain searches.
                        known=[t for t in tasks if t[1] and t[0] not in scheduled]
                        if known:pool=known
                    task = image_quality.next_unfilled_task(pool, {}, scheduled)
                    search_order.append(task)
                    scheduled.add(task[0])
                def load_photo(task):
                    if research_only and task[2]=="research-flow":
                        from .research_study import render_flow
                        idx,_,_,filename=task
                        return (idx,filename if render_flow([localize_text(x,lang) for x in (title_item if idx==0 else slides_data[idx]).get("research_flow",[])],filename) else None)
                    if research_only and task[2]=="research-diagram":
                        from .research_math import render_triangle
                        idx,_,_,filename=task
                        return (idx,filename if render_triangle((title_item if idx==0 else slides_data[idx]).get("research_diagram"),filename) else None)
                    deadline=min(photo_deadline,time.monotonic()+(12 if research_only else 8))
                    if time.monotonic()>=deadline:return task[0],None
                    try:return self.download_image(task, deadline, claimed, claim_lock)
                    except Exception as e:
                        print("Rasm qidiruv xatosi:",self.error(e,100));return task[0],None
                with ThreadPoolExecutor(max_workers=3) as ex:
                    for done, (idx, path) in enumerate(ex.map(load_photo, search_order),1):
                        if path:
                            with open(path, "rb") as f:
                                digest = hashlib.sha256(f.read()).digest()
                            if digest not in seen_images:
                                seen_images.add(digest)
                                image_paths[idx] = path
                        if progress: progress("photos",f"{done}/{len(tasks)} · 🖼 {len(image_paths)}")
                if self.generate_image:
                    # Separate budget so slow stock searches never starve the generator.
                    deadline = time.monotonic() + 28
                    attempted = set()
                    # Adaptive quota: reserve the cover first, spread the rest.
                    max_attempts = self.generate_image.deck_limit() if hasattr(self.generate_image,"deck_limit") else 8
                    print(f"AI rasm zaxirasi: {max_attempts} urinish/taqdimot")
                    def generate(task):
                        idx, entity, query, filename = task
                        if query in ("research-diagram","research-flow"):return idx,None
                        if query.startswith("research-photo:"):
                            spec=json.loads(query[len("research-photo:"):])
                            query=spec.get("query") or slides_data[idx]["title"]
                        try:return idx,self.generate_image(slides_data[idx],topic,query,entity,filename,deadline)
                        except Exception as e:
                            print("AI rasm xatosi:",self.error(e,100));return idx,None
                    with ThreadPoolExecutor(max_workers=3) as ex:
                        while len(attempted) < max_attempts and time.monotonic() < deadline-8:
                            batch = []
                            while len(batch)<3 and len(attempted)<max_attempts:
                                task = next((t for t in tasks if t[0]==0 and 0 not in image_paths and 0 not in attempted),None) or image_quality.next_unfilled_task(tasks, image_paths, attempted)
                                if task is None: break
                                attempted.add(task[0])
                                batch.append(task)
                            if not batch: break
                            for idx, path in ex.map(generate, batch):
                                if path:
                                    image_paths[idx] = path
                                    print(f"Rasm {idx}: AI illustration (FLUX)")
                                    if progress: progress("photos", f"🖼 {len(image_paths)}/{len(tasks)}")
                print(f"Rasmlar: {len(image_paths)}/{len(tasks)} ta olindi")
            if progress: progress("render")
            for idx, item in enumerate(slides_data):
                if idx == 0:
                    build_title_slide(prs, t, item, author=author, extra=extra, image=image_paths.get(0))
                else:
                    build_content_slide(prs, t, item, idx + 1, layouts[idx], image_paths.get(idx))
            append_research_notes(prs,slides_data)
            pptx_compat.save(prs,output_file)
        finally:
            for task in tasks:   # yuklab olingan yoki yarim yozilgan barcha rasm fayllarini tozalaymiz
                for filename in (task[3],task[3]+".json"):
                    if os.path.exists(filename): self.remove(filename)
        return t["name"]
