"""Small deterministic teaching pack, deliberately scoped to the exact theorem."""
from . import content

def pythagoras(topic,count):
    """Original explanatory material and computed examples, no external model."""
    if not 3<=count<=10:return None
    cards=[
      ("Teoremaning mazmuni",[
        "Toʻgʻri burchakli uchburchakda toʻgʻri burchakni hosil qiluvchi ikki tomon katet, uning qarshisidagi eng uzun tomon esa gipotenuza deyiladi.",
        "Katetlar a va b, gipotenuza c bilan belgilansa, ularning uzunliklari orasidagi bogʻlanish a² + b² = c² tengligi yordamida ifodalanadi.",
        "Tenglikni qoʻllashdan oldin uchburchakning toʻgʻri burchakli ekanini aniqlash zarur, chunki boshqa uchburchaklar uchun aynan shu ko‘rinishdagi formula umumiy holda ishlamaydi."
      ]),
      ("Geometrik isbot",[
        "Har bir katet ustiga kvadrat chizilsa, kichik kvadratlarning yuzlari mos ravishda a² va b² miqdorlarga teng bo‘ladi.",
        "Tomoni a + b boʻlgan kvadratning ichiga toʻrtta bir xil toʻgʻri burchakli uchburchak joylashtirilganda markazda tomoni c boʻlgan kvadrat qoladi.",
        "Katta kvadrat yuzini ikki usul bilan yozamiz: (a + b)² = 4ab/2 + c². Tenglikni soddalashtirish natijasida a² + b² = c² hosil boʻladi."
      ]),
      ("Gipotenuzani hisoblash",[
        "Ikki katet maʼlum boʻlsa, dastlab har birining uzunligini kvadratga oshiramiz va olingan ikkita natijani bir-biriga qoʻshib chiqamiz.",
        "Yigʻindi gipotenuzaning kvadratini beradi, shuning uchun uzunlikni aniqlash uchun musbat kvadrat ildiz olinadi va dastlabki oʻlchov birligi saqlab qolinadi.",
        "Masalan, katetlarning uzunliklari uch va toʻrt birlik boʻlganda, kvadratlar yigʻindisi yigirma beshga teng boʻladi, demak gipotenuzaning uzunligi besh birlikdir."
      ]),
      ("Nomaʼlum katetni topish",[
        "Gipotenuza va bitta katet maʼlum boʻlsa, teoremani oʻzgartirib ikkinchi katetning kvadratini c² − a² ifodasi yordamida hisoblash mumkin.",
        "Kvadrat ildiz olishdan oldin gipotenuza qiymati maʼlum katetdan katta ekanligini tekshirish kerak, aks holda haqiqiy musbat uzunlik hosil boʻlmaydi.",
        "Gipotenuzasi oʻn uch, bitta kateti besh birlik boʻlgan uchburchakda farq 169 − 25 = 144 boʻladi va nomaʼlum katet oʻn ikki birlikdir."
      ]),
      ("Teskari teorema",[
        "Uchta musbat uzunlik uchburchak hosil qilishi va eng katta tomon c boʻlishi shart, shundan keyin Pifagor tengligini tekshiramiz.",
        "Agar kichik tomonlar kvadratlarining yigʻindisi eng katta tomon kvadratiga teng boʻlsa, eng katta tomonga qarama-qarshi burchak toʻqson daraja boʻladi.",
        "Masalan, olti, sakkiz va oʻn birlikli tomonlar uchun 36 + 64 = 100 tengligi bajariladi, shuning uchun hosil boʻlgan uchburchak toʻgʻri burchaklidir."
      ]),
      ("Koordinatalarda masofa",[
        "Tekislikdagi ikki nuqta orasidagi gorizontal farq va vertikal farq toʻgʻri burchakli uchburchakning ikki katetini tasvirlash uchun xizmat qiladi.",
        "Shuning uchun nuqtalar orasidagi masofani hisoblashda koordinatalar farqlarining kvadratlari qoʻshilib, yigʻindidan musbat kvadrat ildiz olinadi va masofa topiladi.",
        "Masalan, (1; 2) va (4; 6) nuqtalarining gorizontal farqi uch, vertikal farqi toʻrt birlik, ularning oʻzaro masofasi esa besh birlik boʻladi."
      ]),
      ("Toʻgʻri toʻrtburchak diagonali",[
        "Toʻgʻri toʻrtburchakning bir diagonalini chizish natijasida uning uzunligi va eni katet boʻlib xizmat qiladigan ikkita toʻgʻri burchakli uchburchak hosil boʻladi.",
        "Diagonal uzunligini aniqlash uchun toʻrtburchakning uzunligi hamda eni kvadratlari yigʻindisidan ildiz olinadi, chunki diagonal hosil boʻlgan uchburchakning gipotenuzasi hisoblanadi.",
        "Uzunligi sakkiz va eni olti metr boʻlgan toʻrtburchakda diagonal kvadrati 64 + 36 = 100 kvadrat metrga teng, diagonal esa oʻn metrdir."
      ]),
      ("Amaliy oʻlchash",[
        "Toʻgʻri burchakli shakllarning nomaʼlum masofalarini topishda ikki oʻlchamni bilish orqali uchinchi oʻlchamni hisoblash imkoniyati mavjud boʻladi.",
        "Hisoblashda barcha kattaliklarni bir xil birlikka oʻtkazish, masalan metrlarni metr bilan qoʻllash hamda toʻgʻri burchak mavjudligini alohida tekshirish muhimdir.",
        "Oʻlchash xatolari yakuniy javobga taʼsir qilishi sababli yaxlitlashni hisobning oxirida bajarish va topilgan uzunlikning mantiqan toʻgʻriligini baholash foydali boʻladi."
      ]),
      ("Xulosa va tekshirish",[
        "Pifagor teoremasi toʻgʻri burchakli uchburchakning tomonlari orasidagi aniq miqdoriy bogʻlanishni berib, nomaʼlum katet yoki gipotenuzani hisoblashga yordam beradi.",
        "Masalani yechishda avval berilgan tomonlarning vazifasini belgilaymiz, keyin kerakli formulani tanlaymiz va barcha kattaliklarni bir xil oʻlchov birligida ifodalaymiz.",
        "Natijani tekshirish uchun gipotenuza har bir katetdan uzun boʻlishi, hisoblangan qiymatlar esa a² + b² = c² tengligini qanoatlantirishi lozim."
      ])
    ]
    selected = [cards[0], *cards[1:-1][:count-3],cards[-1]]
    output=[{"title":topic,"points":["Geometrik izohlar va hisoblash namunalari"],"source":"Research Engine"}]
    diagrams={"Teoremaning mazmuni":{"kind":"abstract","values":[3,4,5]},
              "Gipotenuzani hisoblash":{"kind":"triangle","values":[3,4,5]},
              "Nomaʼlum katetni topish":{"kind":"triangle","values":[5,12,13]},
              "Teskari teorema":{"kind":"triangle","values":[6,8,10]},
              "Koordinatalarda masofa":{"kind":"coordinates","values":[3,4,5]},
              "Toʻgʻri toʻrtburchak diagonali":{"kind":"rectangle","values":[6,8,10]}}
    for title,points in selected:
        output.append({"title":title,"points":points,"highlight":"a² + b² = c²",
            "source_ref":{"origin":"computed","title":"Pifagor teoremasi — original matematik izoh","url":"https://uz.wikipedia.org/wiki/Pifagor_teoremasi"},
            "research_image":"","research_images":[],"research_query":"","research_diagram":diagrams.get(title,[])})
    content.require_detailed(output,count)
    return output

def render_triangle(spec,filename):
    """Actual scale geometry, verified integer Pythagorean relation."""
    if not isinstance(spec,dict):return False
    kind=spec.get("kind")
    values=spec.get("values")
    if kind not in ("triangle","abstract","rectangle","coordinates"):return False
    if not isinstance(values,list) or len(values)!=3 or any(type(v)!=int or not 1<=v<=100 for v in values):return False
    a,b,c=values
    if a*a+b*b!=c*c:return False
    from PIL import Image,ImageDraw,ImageFont
    with Image.new("RGB",(700,480),"#F3F7F9") as im:
        d=ImageDraw.Draw(im)
        try: font=ImageFont.truetype("DejaVuSans.ttf",28)
        except OSError:font=ImageFont.load_default()
        scale=min(460/b,280/a)
        x,y=100,385
        A=(x,y); B=(x+b*scale,y); C=(x,y-a*scale)
        if kind=="rectangle":
            d.rectangle([C,B],fill="#E8F0F5",outline="#174965",width=4)
        elif kind=="coordinates":
            step=scale
            for i in range(0,7):
                xx=x+(i-1)*step
                yy=y-(i-2)*step
                if 30<=xx<=670:d.line([(xx,80),(xx,435)],fill="#CEDBE1",width=1)
                if 80<=yy<=435:d.line([(45,yy),(655,yy)],fill="#CEDBE1",width=1)
        d.polygon([A,B,C],fill="#D9E8F0")
        d.line([A,B,C,A],fill="#174965",width=7,joint="curve")
        d.line([(x+23,y),(x+23,y-23),(x,y-23)],fill="#E78A34",width=4)
        labels=("a","b","c") if kind=="abstract" else tuple(map(str,(a,b,c)))
        d.text((x-48,y-a*scale/2),labels[0],font=font,fill="#174965")
        d.text((x+b*scale/2,y+13),labels[1],font=font,fill="#174965")
        d.text((x+b*scale/2+8,y-a*scale/2-40),labels[2],font=font,fill="#174965")
        if kind=="coordinates":
            # The actual source example uses horizontal delta 3, vertical delta 4.
            # Swap the display orientation to represent coordinates (1,2)→(4,6).
            d.rectangle((0,0,700,480),fill="#F3F7F9")
            step=50; origin=(110,420)
            for i in range(8):
                xx=origin[0]+i*step; yy=origin[1]-i*step
                d.line([(xx,55),(xx,420)],fill="#CCD8DF")
                d.line([(110,yy),(460,yy)],fill="#CCD8DF")
            p=(origin[0]+3*step,origin[1]-6*step)
            # Coordinates shown explicitly: P=(1,2), Q=(4,6).
            P=(origin[0]+step,origin[1]-2*step); Q=(origin[0]+4*step,origin[1]-6*step); R=(Q[0],P[1])
            d.line([P,R,Q,P],fill="#174965",width=5)
            d.text((P[0]-65,P[1]+8),"(1, 2)",font=font,fill="#174965")
            d.text((Q[0]+8,Q[1]-20),"(4, 6)",font=font,fill="#174965")
            d.text((P[0]+55,P[1]+8),"3",font=font,fill="#174965")
            d.text((Q[0]+10,Q[1]+70),"4",font=font,fill="#174965")
        d.text((100,15),"a² + b² = c²" if kind=="abstract" else f"{a}² + {b}² = {c}²",font=font,fill="#174965")
        im.save(filename,"JPEG",quality=90,optimize=True)
    return True
