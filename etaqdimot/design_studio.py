"""Original, lightweight presentation designs. Geometry is shared by PPTX and both previews.
All measurements in slide inches; no downloaded assets or render service required.
"""
from __future__ import annotations
import math

W, H = 13.333, 7.5
WHITE = (255, 255, 255)

def rgb(h):
    return tuple(bytes.fromhex(h))

def mix(a, b, k):
    return tuple(round(x+(y-x)*k) for x,y in zip(a,b))

# Name, category, icon, dark ink, accent, paper, font, cover composition, body composition.
_STYLES = [
 ("Editorial", "Biznes", "📰", "202B30", "D95039", "F7F3EB", "Georgia", "editorial", "editorial"),
 ("Nordic", "Universal", "❄️", "23353A", "5C8C82", "F4F7F4", "Arial", "nordic", "columns"),
 ("Executive", "Biznes", "💼", "173452", "277C9D", "F0F5F8", "Calibri", "executive", "sidebar"),
 ("Startup Pitch", "Biznes", "🚀", "171D38", "F4B846", "F8F3E9", "Arial", "pitch", "bento"),
 ("Academia", "Ta’lim", "🎓", "442B43", "AA7040", "FBF6ED", "Cambria", "academia", "folio"),
 ("Medical", "Tibbiyot", "🩺", "104E57", "37AAB0", "EAF8F8", "Calibri", "medical", "medical"),
 ("Campus", "Ta’lim", "📚", "244759", "E49C3F", "FCF8EE", "Arial", "campus", "tabs"),
 ("Notebook", "Ta’lim", "📝", "35453B", "BC6E4F", "FFF9E8", "Georgia", "notebook", "notebook"),
 ("Blueprint", "Texnologiya", "📐", "E5EEF7", "66CEE8", "122A49", "Consolas", "blueprint", "blueprint"),
 ("Cyber", "Texnologiya", "💻", "E4F5F5", "38E7BC", "112322", "Arial", "cyber", "terminal"),
 ("Midcentury", "Ijodiy", "🟠", "4A382C", "D56D40", "F6E9CD", "Georgia", "midcentury", "stripe"),
 ("Tokyo", "Madaniyat", "🇯🇵", "262D2B", "C8473D", "F1ECE2", "Arial", "tokyo", "asymmetric"),
 ("Botanical", "Tabiat", "🌿", "2B4434", "7B9B5D", "F3F4E8", "Georgia", "botanical", "organic"),
 ("Vintage Archive", "Tarix", "📜", "533D31", "B18A54", "F4E9D4", "Georgia", "vintage", "archive"),
 ("Metro", "Universal", "🚆", "243B53", "F2B544", "F3F6F9", "Calibri", "metro", "metro"),
 ("Mosaic", "Ijodiy", "🧩", "27304E", "DD7050", "F8F6F4", "Arial", "mosaic", "mosaic"),
 ("Roadmap", "Biznes", "🗺️", "283A52", "D67742", "F9F4E9", "Arial", "roadmap", "timeline"),
 ("Cinema", "Ijodiy", "🎬", "FAF6EC", "E2AC59", "191D27", "Arial", "cinema", "cinema"),
 ("Luxury", "Biznes", "✨", "302C29", "AC8549", "FBF7EF", "Georgia", "luxury", "luxury"),
 ("Aurora", "Ijodiy", "🌌", "292548", "8B76D4", "F3EEFC", "Arial", "aurora", "wave"),
]

def catalog():
    out=[]
    for i,(name,cat,emoji,d,a,b,font,cover,body) in enumerate(_STYLES,73):
        dark, accent, bg = rgb(d),rgb(a),rgb(b)
        night=sum(bg)<300
        card=mix(bg,WHITE,.09) if night else WHITE
        border=mix(bg,dark,.25)
        out.append(dict(id=i,name=name,category=cat,emoji=emoji,dark=dark,accent=accent,bg=bg,
                        text=dark,border=border,card=card,head=dark,hl=card,font=font,
                        ff=1.18 if font=="Consolas" else 1.10, studio=True,cover=cover,body=body,
                        header="minimal",title="light",cardstyle="white",badge="square",
                        custom=False))
    return out

def ink(c):
    return (22,25,31) if (c[0]*.2126+c[1]*.7152+c[2]*.0722)>150 else WHITE

def rect(x,y,w,h,c): return ["rect",x,y,w,h,c]
def oval(x,y,w,h,c): return ["oval",x,y,w,h,c]
def triangle(x,y,w,h,c): return ["triangle",x,y,w,h,c]
def diamond(x,y,w,h,c): return ["diamond",x,y,w,h,c]
def box(x,y,w,h,c): return ["round",x,y,w,h,c]
def text(x,y,w,h,s,c,size=24,bold=False,align="left"):
    return ["text",x,y,w,h,s,c,size,bold,align]
def pnt(x,y,w,h,p,c,head):
    return ["point",x,y,w,h,p,c,head]
def background(t): return [rect(0,0,W,H,t["bg"])]

def cover_plan(t,title,subtitle="",author="",extra=""):
    d,a,b=t["dark"],t["accent"],t["bg"]; c=t["cover"]
    tint=mix(b,a,.17); shade=mix(b,a,.48); z=background(t)
    x,y,w,h,tc=0.85,1.3,8.25,3.4,d
    if c=="editorial":
        z += [rect(0.7,.65,11.95,.055,d),rect(.7,6.68,11.95,.055,d),rect(9.65,1.2,2.95,5.0,a),rect(9.88,1.43,2.49,4.54,b),oval(10.25,2.25,1.76,1.76,a)]
    elif c=="nordic":
        z += [oval(8.8,.8,3.8,3.8,tint),oval(9.7,2.05,2.3,2.3,a),rect(8.55,5.22,3.95,.36,d)]; y=1.75
    elif c=="executive":
        z += [rect(0,0,8.9,H,d),rect(9.15,.7,3.43,1.7,a),rect(9.15,2.65,3.43,3.95,tint),rect(9.46,5.1,2.8,.18,a)]
        tc=WHITE; w=7.4
    elif c=="pitch":
        z += [rect(0,0,W,H,d),oval(8.95,.7,3.7,3.7,a),diamond(9.1,4.68,2.1,2.1,a),box(11.35,4.7,1.2,1.65,mix(d,a,.4))]
        tc=WHITE;w=7.5
    elif c=="academia":
        z += [rect(.45,.45,12.43,6.6,d),rect(.56,.56,12.21,6.38,b),rect(1.0,1.0,11.33,.045,a),rect(1.0,6.45,11.33,.045,a),diamond(6.25,.85,.82,.42,a)]
        x,y,w,h=1.4,1.5,10.5,3.3
    elif c=="medical":
        z += [box(8.9,.65,3.75,6.2,d),rect(10.37,2.2,.76,2.55,a),rect(9.47,3.1,2.56,.76,a),oval(11.55,5.75,.58,.58,WHITE)]
    elif c=="campus":
        z += [rect(0,0,3.2,H,a),rect(.55,.85,2.12,5.75,d),rect(.8,1.18,1.62,4.99,b),rect(1.0,1.5,1.22,.16,a)]
        x,w=3.85,8.6
    elif c=="notebook":
        z += [rect(.48,.45,12.36,6.6,tint),rect(.7,.55,11.94,6.4,b)]
        for k in range(9):
            z += [oval(.45,.85+k*.65,.26,.26,d),rect(1.15,1.3+k*.58,11.1,.013,mix(b,d,.17))]
        x,w=1.3,11
    elif c=="blueprint":
        for i in range(1,13):z.append(rect(i,.45,.012,6.6,tint))
        for i in range(1,7):z.append(rect(.45,i,12.43,.012,tint))
        z += [rect(.55,.55,12.23,.04,a),rect(.55,6.9,12.23,.04,a),diamond(9.55,1.77,2.6,2.6,a),diamond(9.94,2.16,1.82,1.82,b)]
    elif c=="cyber":
        z += [rect(.65,.7,12.0,.07,a),box(8.95,1.15,3.58,5.2,mix(b,d,.14))]
        for i in range(5):z += [rect(9.4,1.7+i*.8,2.5-i*.20,.13,mix(b,a,.72)),oval(12.0,1.65+i*.8,.22,.22,a)]
    elif c=="midcentury":
        z += [rect(8.7,0,4.63,H,tint),oval(8.95,.9,3.4,3.4,a),rect(9.4,4.52,2.5,2.35,d),triangle(10.0,4.14,1.3,1.1,tint)]
    elif c=="tokyo":
        z += [oval(9.2,1.0,3.4,3.4,a),triangle(8.7,2.84,4.6,4.66,d),triangle(10.12,2.84,1.78,1.8,b),rect(.7,6.7,6.9,.05,a)]
    elif c=="botanical":
        z += [rect(8.9,.55,3.78,6.4,tint),rect(10.63,1.05,.05,5.35,d)]
        for i in range(5):
            z += [oval(9.45+(i%2)*1.35,1.2+i*.87,1.13,.67,shade if i%2 else a)]
    elif c=="vintage":
        z += [rect(.6,.6,12.13,6.3,shade),rect(.73,.73,11.87,6.04,b),rect(9.5,1.1,2.7,5.3,tint),rect(9.7,1.3,2.3,4.9,b),diamond(10.3,2.8,1.1,1.1,a)]
    elif c=="metro":
        z += [rect(9.6,.5,.16,6.5,a),rect(8.75,2.75,3.8,.16,d),rect(11.8,.5,.13,6.5,d)]
        for k in [(.0, .95),(2.2,2.75),(0.0,4.55),(2.2,6.3)]:z.append(oval(9.36+k[0],k[1],.65,.65,a))
    elif c=="mosaic":
        z += [rect(8.85,.65,1.83,2.76,a),rect(10.84,.65,1.83,1.35,d),oval(10.84,2.12,1.83,1.83,shade),rect(8.85,3.58,1.83,3.0,tint),diamond(10.85,4.32,1.8,1.8,a)]
    elif c=="roadmap":
        z += [rect(8.7,5.7,3.85,.13,d),rect(9.1,4.45,3.45,.13,a),rect(9.65,3.12,2.9,.13,d),rect(10.28,1.73,2.27,.13,a)]
        for x1,y1 in [(9.1,5.15),(9.65,3.85),(10.28,2.55),(11.0,1.1)]:z.append(oval(x1,y1,.58,.58,a))
    elif c=="cinema":
        z += [rect(.6,.65,12.13,.045,a),rect(.6,6.8,12.13,.045,a),rect(8.85,1.12,3.8,5.15,mix(b,d,.13)),oval(9.6,2.48,2.3,2.3,a),triangle(10.32,3.08,1.05,1.05,b)]
    elif c=="luxury":
        z += [rect(.55,.55,12.23,.035,a),rect(.55,6.9,12.23,.035,a),diamond(6.24,.77,.85,.5,a),diamond(6.24,6.23,.85,.5,a)]
        x,y,w,h=1.55,1.65,10.23,3.15
    elif c=="aurora":
        z += [oval(8.5,.55,4.12,4.12,tint),oval(9.6,1.45,3.1,3.1,shade),oval(10.05,2.75,2.2,2.2,a),box(8.75,5.5,3.7,.7,d)]
    center=c in {"academia","luxury"}
    align="center" if center else "left"
    z += [text(x,y,w,h*.70,title,tc,48,True,align)]
    if subtitle:z += [text(x,y+h*.70,w,h*.32,subtitle,mix(tc,b,.23) if tc!=WHITE else (225,231,235),21,False,align)]
    if author:z += [text(x,5.35,w,.46,author,tc,18,True,align)]
    if extra:z += [text(x,5.84,w,.60,extra,tc,14,False,align)]
    return z

def cells(n,x,y,w,h,mode):
    # Different geometry, preserving reading order. No fake charts or semantic labels.
    gap=.18
    def grid(cols):
        rows=math.ceil(n/cols); ch=(h-gap*(rows-1))/rows
        out=[]
        for r in range(rows):
            k=min(cols,n-r*cols); cw=(w-gap*(k-1))/k
            out.extend((x+i*(cw+gap),y+r*(ch+gap),cw,ch) for i in range(k))
        return out
    if mode in {"columns","metro","tabs","medical"} and n<=3:return grid(n)
    if mode in {"bento","mosaic","asymmetric","wave"} and n>=2:
        if n==2:return [(x,y,w*.58-gap/2,h),(x+w*.58+gap/2,y,w*.42-gap/2,h)]
        if n<=4:
            left=w*.47; ch=(h-gap*(n-2))/(n-1)
            return [(x,y,left-gap/2,h)]+[(x+left+gap/2,y+i*(ch+gap),w-left-gap/2,ch) for i in range(n-1)]
    if mode in {"blueprint","archive","medical","mosaic","folio","wave","organic","bento","columns","tabs"} and n<=4:return grid(2 if n>1 else 1)
    if mode=="cinema" and n>=2 and n<=4:
        ch=h*.38; cw=(w-gap*(n-2))/(n-1)
        return [(x,y,w,ch-gap/2)]+[(x+i*(cw+gap),y+ch+gap/2,cw,h-ch-gap/2) for i in range(n-1)]
    return grid(1)

def content_plan(t,title,points,number=2,highlight="",image=False,force_rows=False,photo_scale=1.0):
    d,a,b=t["dark"],t["accent"],t["bg"]; mode=t["body"]; card=t["card"]
    tint=mix(b,a,.13); border=t["border"]; z=background(t)
    x,y,w=0.72,1.56,11.89
    h=4.72 if highlight else 5.50
    headcolor=d; align="left"; tx,ty,tw,th=.75,.35,11.1,.93
    if mode=="sidebar":
        z += [rect(0,0,3.4,H,d),rect(.55,.55,.18,1.2,a)]
        tx,ty,tw,th=.53,.9,2.62,4.9; headcolor=ink(d);x,y,w=3.72,.57,8.9;h=5.73 if highlight else 6.35
    elif mode=="editorial":
        z += [rect(.72,.27,11.89,.04,d),rect(.72,1.39,11.89,.04,d)]
    elif mode=="folio":
        z += [rect(.48,.34,12.37,.04,a),rect(.48,7.08,12.37,.04,a)];align="center"
    elif mode=="notebook":
        z += [rect(.4,0,.34,H,tint)]
        for i in range(9):z.append(oval(.47,.6+i*.73,.18,.18,d))
        tx=1.0;x=1.0;w=11.55
    elif mode=="blueprint":
        z += [rect(.34,.3,12.65,.045,a),rect(.34,7.16,12.65,.045,a),rect(.34,.3,.035,6.9,a),rect(12.95,.3,.035,6.9,a)]
    elif mode=="terminal":
        z += [box(.45,.32,12.43,.94,mix(b,d,.13)),oval(.72,.62,.27,.27,a),oval(1.1,.62,.27,.27,mix(b,a,.50))]
        tx=1.57;tw=10.10;ty=.37;th=.82
    elif mode=="metro":
        z += [rect(.75,1.26,11.78,.12,a)]
    elif mode=="stripe":
        z += [rect(0,0,W,.22,a),rect(0,7.23,W,.27,d)]
    elif mode=="archive":
        z += [rect(.45,.33,12.43,.045,a),rect(.45,7.09,12.43,.045,a)]
    elif mode=="cinema":
        z += [rect(.7,1.4,11.94,.025,a),rect(.7,7.08,11.94,.025,a)]
    elif mode=="luxury":
        z += [diamond(.75,.63,.36,.36,a),rect(1.26,1.35,11.2,.04,a)];tx=1.24;tw=11
    elif mode=="timeline":
        z += [rect(.92,1.63,.045,4.65 if highlight else 5.35,a)];x=1.36;w=11.25
    elif mode=="organic":
        z += [oval(11.65,.25,.9,.72,tint),rect(.75,1.35,3.1,.05,a)]
    elif mode=="medical":
        z += [rect(.75,.49,.17,.62,a),rect(.53,.71,.61,.17,a)];tx=1.4;tw=10.65
    elif mode=="mosaic":
        z += [rect(.73,.25,.35,1.02,a),rect(1.16,.25,.17,1.02,tint)];tx=1.58;tw=10.48
    elif mode=="wave":
        z += [oval(11.45,.3,1.15,1.0,tint),oval(12.0,.67,.61,.61,a)]
    elif mode=="asymmetric":
        z += [rect(.75,1.35,2.6,.055,a)]
    elif mode=="bento":
        z += [box(11.68,.4,.86,.74,a)]
    z.append(text(tx,ty,tw,th,title,headcolor,32,True,align))
    z.append(text(.55,6.65,2.30,.45,str(number),headcolor,13,False,"left") if mode=="sidebar" else text(12.05,.38,.48,.45,str(number),headcolor,13,False,"right"))
    if image:
        # Images are reserved a separate column and text stays on a roomy area.
        iw=min(3.15,w*.29)*photo_scale
        z.append(["image",x+w-iw,y,iw,h])
        w-=iw+.20
    points=points or [""]
    layout="rows" if force_rows or image else mode
    for i,(p,(xx,yy,ww,hh)) in enumerate(zip(points,cells(len(points),x,y,w,h,layout))):
        px,py,pw,ph=xx+.14,yy+.10,ww-.28,hh-.20
        pc,head=d,d
        if mode in {"bento","mosaic","wave","asymmetric"} and i==0 and not force_rows:
            z.append(box(xx,yy,ww,hh,d));pc=head=ink(d)
        elif mode=="medical":z += [box(xx,yy,ww,hh,card),rect(xx+.14,yy+.12,.09,hh-.24,a)];px+=.15;pw-=.15
        elif mode=="tabs":
            z += [rect(xx,yy,ww,hh,card),rect(xx,yy,ww,.12,a if i%2==0 else d)];py+=.08;ph-=.08
        elif mode=="blueprint":z += [rect(xx,yy,ww,hh,a),rect(xx+.035,yy+.035,ww-.07,hh-.07,b)]
        elif mode=="terminal":
            z += [rect(xx,yy,ww,hh,mix(b,d,.07)),rect(xx,yy,.08,hh,a)];px+=.15;pw-=.15
        elif mode=="timeline":
            z += [oval(xx-.68,yy+.15,.46,.46,a),rect(xx,yy+hh-.025,ww,.025,border)]
        elif mode=="notebook":
            z += [rect(xx,yy+hh-.04,ww,.025,border),oval(xx+.14,yy+.22,.20,.20,a)];px+=.3;pw-=.3
        elif mode=="metro":
            z += [rect(xx,yy+hh-.05,ww,.04,a),oval(xx+.12,yy+.13,.3,.3,a)];py+=.38;ph-=.38
        elif mode=="stripe":
            z.append(rect(xx,yy,ww,hh,tint if i%2==0 else card))
        elif mode=="archive":
            z += [rect(xx,yy,ww,hh,tint),rect(xx+.065,yy+.065,ww-.13,hh-.13,b)]
        elif mode=="luxury":
            z += [diamond(xx+.08,yy+.15,.22,.22,a),rect(xx+.05,yy+hh-.045,ww-.1,.02,border)];px+=.27;pw-=.27
        elif mode=="cinema":
            z += [rect(xx,yy,ww,hh,mix(b,d,.10)),rect(xx,yy,.065,hh,a)];px+=.1;pw-=.1
        elif mode=="organic":
            z += [box(xx,yy,ww,hh,tint),oval(xx+.1,yy+.1,.32,.32,a)];px+=.32;pw-=.32
        elif mode in {"columns","folio","editorial"}:
            z += [rect(xx,yy,ww,.035,border),rect(xx,yy,.06,.42,a)];px+=.07;pw-=.07
        else:z.append(box(xx,yy,ww,hh,tint))
        z.append(pnt(px,py,pw,ph,p,pc,head))
    if highlight:
        hx=3.72 if mode=="sidebar" else .72; hw=8.90 if mode=="sidebar" else 11.89
        z += [rect(hx,6.48,hw,.72,d),rect(hx,6.48,.10,.72,a),text(hx+.22,6.52,hw-.36,.63,highlight,ink(d),17,True)]
    return z

PREVIEW_TITLE="Taqdimot mavzusi"
PREVIEW_POINTS=["Asosiy g‘oya: Mavzuni tushunarli qilib izohlash.", "Tahlil: Dalil va misollar orqali fikrni ochib berish.", "Natija: Muhim xulosani amaliyot bilan bog‘lash."]

def preview_plan(t,kind):
    if kind=="title":return cover_plan(t,PREVIEW_TITLE,"Mavzuning qisqacha tavsifi","Muallif: Ism familiya")
    return content_plan(t,"Asosiy g‘oyalar",PREVIEW_POINTS,2,"Mavzuga oid muhim xulosa")


def draw_preview(t, kind, width, font_for):
    """Render the same operations as PPTX, rather than misleading generic bars."""
    from PIL import Image, ImageDraw
    k=width/W
    im=Image.new("RGB",(width,round(H*k)),t["bg"])
    dr=ImageDraw.Draw(im)
    def wrap(txt,font,max_w):
        lines=[]; line=""
        for word in str(txt).split():
            test=(line+" "+word).strip()
            if line and dr.textlength(test,font=font)>max_w:lines.append(line);line=word
            else:line=test
        if line:lines.append(line)
        return lines
    def paint(x,y,w,h,txt,color,size,bold=False,align="left"):
        maxw=max(1,w*k-2);maxh=max(1,h*k-2)
        for fs in range(max(5,round(size*k/72)),4,-1):
            f=font_for(fs); lines=wrap(txt,f,maxw); step=fs*1.25
            if len(lines)*step<=maxh:break
        yy=y*k+(h*k-len(lines)*step)/2
        for line in lines:
            xx=x*k+1
            if align=="center":xx=x*k+(w*k-dr.textlength(line,font=f))/2
            if align=="right":xx=(x+w)*k-dr.textlength(line,font=f)
            dr.text((xx,yy),line,font=f,fill=color);yy+=step
    for op in preview_plan(t,kind):
        typ,x,y,w,h,*p=op; coords=(round(x*k),round(y*k),round((x+w)*k),round((y+h)*k))
        if typ=="oval": dr.ellipse(coords,fill=tuple(p[0]))
        elif typ=="triangle":dr.polygon([(coords[0],coords[3]),((coords[0]+coords[2])//2,coords[1]),(coords[2],coords[3])],fill=tuple(p[0]))
        elif typ=="diamond":dr.polygon([((coords[0]+coords[2])//2,coords[1]),(coords[2],(coords[1]+coords[3])//2),((coords[0]+coords[2])//2,coords[3]),(coords[0],(coords[1]+coords[3])//2)],fill=tuple(p[0]))
        elif typ=="round":dr.rounded_rectangle(coords,radius=max(1,round(min(w,h)*k*.07)),fill=tuple(p[0]))
        elif typ=="rect":dr.rectangle(coords,fill=tuple(p[0]))
        elif typ=="text":paint(x,y,w,h,*p)
        elif typ=="point":
            txt,c,head=p
            paint(x,y,w,h,txt,c,18)
    return im

def studio_variant(base_id, palette=0):
    """A curated layout with a matching palette; both preview and PPTX use this."""
    if type(base_id) is not int or type(palette) is not int or palette not in (0,1,2):
        raise ValueError("Noto'g'ri dizayn")
    t=next((x for x in catalog() if x["id"]==base_id),None)
    if t is None:
        raise ValueError("Dizayn topilmadi")
    if palette:
        night=sum(t["bg"])<300
        palettes=(
            ("E8F1F1","67D5CE","182E36") if night else ("244A48","358E85","F1F8F6"),
            ("F5EBDD","F2B46E","30243A") if night else ("493350","B57B45","FBF4EB"),
        )
        d,a,b=map(rgb,palettes[palette-1])
        card=mix(b,WHITE,.09) if night else WHITE
        t.update(dark=d,accent=a,bg=b,text=d,border=mix(b,d,.25),card=card,head=d,hl=card)
    return t
