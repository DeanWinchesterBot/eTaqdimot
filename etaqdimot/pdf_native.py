"""Low-memory, raster PDF fallback for eTaqdimot's native PPTX shapes.
No office process, network, or new dependency. Unsupported complex objects fail explicitly.
"""
import io
import os
import zipfile
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.enum.dml import MSO_FILL


@lru_cache(maxsize=48)
def font(size, bold=False, family=""):
    family = (family or "").lower()
    faces = (["LiberationSerif", "DejaVuSerif"] if any(x in family for x in ("serif","georgia","cambria","times")) else
             ["LiberationSans", "DejaVuSans"])
    for face in faces:
        for name in (face+("-Bold" if bold else "-Regular")+".ttf", face+("-Bold" if bold else "")+".ttf"):
            for path in (name, "/usr/share/fonts/truetype/liberation2/"+name, "/usr/share/fonts/truetype/dejavu/"+name):
                try: return ImageFont.truetype(path, size)
                except OSError: pass
    try: return ImageFont.load_default(size=size)
    except TypeError: return ImageFont.load_default()


def color(format, default=(0,0,0)):
    try: return tuple(format.rgb)
    except (AttributeError, ValueError, TypeError): return default


def wrap(draw, value, f, width):
    lines=[]
    for paragraph in value.replace("\v","\n").split("\n"):
        line=""
        for word in paragraph.split():
            candidate=(line+" "+word).strip()
            if line and draw.textlength(candidate,font=f)>width:
                lines.append(line);line=""
            if draw.textlength(word,font=f)>width:
                for c in word:
                    if line and draw.textlength(line+c,font=f)>width:
                        lines.append(line);line=""
                    line+=c
            else:
                line=(line+" "+word).strip()
        lines.append(line)
    return lines


def render_text(im, shape, rect, scale):
    tf=shape.text_frame;x,y,r,b=rect
    l=x+round((tf.margin_left or 0)*scale);right=r-round((tf.margin_right or 0)*scale)
    top=y+round((tf.margin_top or 0)*scale);bottom=b-round((tf.margin_bottom or 0)*scale)
    if right<=l or bottom<=top or not tf.text.strip(): return
    draw=ImageDraw.Draw(im)
    for multiplier in (1,.95,.9,.85,.8,.75,.7,.65,.6,.55,.5):
        layout=[];height=0
        for p in tf.paragraphs:
            if not p.text.strip():continue
            run=p.runs[0] if p.runs else None
            pf=run.font if run else p.font
            size=round((pf.size or p.font.size or 304800)*scale*multiplier)
            f=font(max(7,size),bool(pf.bold or p.font.bold),pf.name or p.font.name or "")
            ink=color(pf.color,(25,35,45))
            lines=wrap(draw,p.text,f,max(1,right-l))
            asc,desc=f.getmetrics() if hasattr(f,"getmetrics") else (size,2)
            step=max(1,round((asc+desc)*1.03))
            space=round((p.space_after or 0)*scale)
            layout.append((p,lines,f,ink,step,space));height+=step*len(lines)+space
        if height<=bottom-top:break
    if height>bottom-top+3:
        raise ValueError("Text does not fit in native PDF")
    yy=top
    if tf.vertical_anchor==MSO_ANCHOR.MIDDLE: yy+=max(0,(bottom-top-height)//2)
    elif tf.vertical_anchor==MSO_ANCHOR.BOTTOM: yy+=max(0,bottom-top-height)
    for p,lines,f,ink,step,space in layout:
        for line in lines:
            length=draw.textlength(line,font=f)
            xx=l if p.alignment not in (PP_ALIGN.CENTER,PP_ALIGN.RIGHT) else (l+right-length)/2 if p.alignment==PP_ALIGN.CENTER else right-length
            draw.text((xx,yy),line,font=f,fill=ink,anchor="lt")
            yy+=step
        yy+=space


def render_slide(slide, width, height, scale):
    bg=(255,255,255)
    if slide.background.fill.type==MSO_FILL.SOLID:bg=color(slide.background.fill.fore_color,bg)
    im=Image.new("RGB",(width,height),bg)
    draw=ImageDraw.Draw(im)
    try:
        for sh in slide.shapes:
            x,y,w,h=[round(v*scale) for v in (sh.left,sh.top,sh.width,sh.height)]
            if w<=0 or h<=0:continue
            if w>width*3 or h>height*3:raise ValueError("Shape too large")
            bounds=(x,y,x+w,y+h)
            if sh.shape_type==MSO_SHAPE_TYPE.PICTURE:
                with Image.open(io.BytesIO(sh.image.blob)) as src:
                    if src.width*src.height>16_000_000:raise ValueError("Picture too large")
                    src.draft("RGB",(width,height))
                    box=(round(src.width*sh.crop_left),round(src.height*sh.crop_top),round(src.width*(1-sh.crop_right)),round(src.height*(1-sh.crop_bottom)))
                    pic=src.crop(box).convert("RGB").resize((w,h),Image.Resampling.LANCZOS)
                    im.paste(pic,(x,y));pic.close()
            elif sh.shape_type in (MSO_SHAPE_TYPE.AUTO_SHAPE,MSO_SHAPE_TYPE.TEXT_BOX,MSO_SHAPE_TYPE.PLACEHOLDER):
                if sh.shape_type==MSO_SHAPE_TYPE.AUTO_SHAPE and sh.fill.type==MSO_FILL.SOLID:
                    fill=color(sh.fill.fore_color,(220,220,220))
                    kind=sh.auto_shape_type
                    if kind==MSO_SHAPE.OVAL:draw.ellipse(bounds,fill=fill)
                    elif kind==MSO_SHAPE.ROUNDED_RECTANGLE:draw.rounded_rectangle(bounds,radius=max(1,round(min(w,h)*.09)),fill=fill)
                    elif kind==MSO_SHAPE.ISOSCELES_TRIANGLE:draw.polygon([(x+w/2,y),(x+w,y+h),(x,y+h)],fill=fill)
                    elif kind==MSO_SHAPE.DIAMOND:draw.polygon([(x+w/2,y),(x+w,y+h/2),(x+w/2,y+h),(x,y+h/2)],fill=fill)
                    elif kind==MSO_SHAPE.RECTANGLE:draw.rectangle(bounds,fill=fill)
                    else:raise ValueError("Unsupported native PDF shape")
                if sh.has_text_frame:render_text(im,sh,bounds,scale)
            else:
                raise ValueError("Complex PowerPoint objects require LibreOffice")
        return im
    except Exception:
        im.close()
        raise


def convert(source,target):
    # Bound the decompressed PPTX package before python-pptx loads it.
    with zipfile.ZipFile(source) as z:
        if sum(i.file_size for i in z.infolist())>70*1024*1024:raise ValueError("PPTX expansion too large")
    prs=Presentation(source);n=len(prs.slides)
    if not 1<=n<=30:raise ValueError("Unsupported slide count")
    width=1440;height=round(width*prs.slide_height/prs.slide_width);scale=width/prs.slide_width
    if not 300<=height<=1800:raise ValueError("Unsupported slide dimensions")
    offsets={}
    # Write each JPEG image directly to a PDF; only one rendered slide lives in RAM.
    try:
        with open(target,"wb") as out:
            out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
            def obj(i,data):
                offsets[i]=out.tell();out.write(f"{i} 0 obj\n".encode()+data+b"\nendobj\n")
            obj(1,b"<< /Type /Catalog /Pages 2 0 R >>")
            refs=" ".join(f"{3+3*i} 0 R" for i in range(n))
            obj(2,f"<< /Type /Pages /Count {n} /Kids [{refs}] >>".encode())
            for i,slide in enumerate(prs.slides):
                pid=3+3*i;image_id=pid+1;content_id=pid+2
                im=render_slide(slide,width,height,scale)
                try:
                    buf=io.BytesIO();im.save(buf,"JPEG",quality=90);jpg=buf.getvalue()
                finally:im.close()
                obj(pid,f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] /Resources << /XObject << /Im {image_id} 0 R >> >> /Contents {content_id} 0 R >>".encode())
                obj(image_id,f"<< /Type /XObject /Subtype /Image /Width {width} /Height {height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpg)} >>\nstream\n".encode()+jpg+b"\nendstream")
                content=f"q {width} 0 0 {height} 0 0 cm /Im Do Q\n".encode()
                obj(content_id,f"<< /Length {len(content)} >>\nstream\n".encode()+content+b"endstream")
            start=out.tell();count=3+3*n
            out.write(f"xref\n0 {count}\n0000000000 65535 f \n".encode())
            for i in range(1,count):out.write(f"{offsets[i]:010d} 00000 n \n".encode())
            out.write(f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    except Exception:
        try:os.remove(target)
        except OSError:pass
        raise
