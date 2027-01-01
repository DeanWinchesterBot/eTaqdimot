"""Reviewed, original educational notes for exact common topics; no scraped textbook text."""
from . import content

BIO="https://openstax.org/books/biology-ap-courses-2e/pages/8-2-the-light-dependent-reaction-of-photosynthesis"
LOG="https://www.ascm.org/topics/logistics-management/"
CSCMP="https://cscmp.org/CSCMP/cscmp/educate/scm_definitions_and_glossary_of_terms.aspx"

PHOTOSYNTHESIS=[
 ("Fotosintezning mohiyati", [
 "Yashil oʻsimliklar quyosh nuri yordamida suv va karbonat angidriddan organik birikmalar hosil qiladi, shu jarayonda energiya kimyoviy bogʻlanishlarda saqlanadi.",
 "Oʻsimliklar hosil qilgan organik moddalarni yangi toʻqimalar yaratish, rivojlanish va hujayralar faoliyati uchun zarur boʻlgan energiyani olishda ishlatadi.",
 "Kislorodli fotosintez natijasida ajraladigan kislorod atmosferaga oʻtishi mumkin, organik moddalarda saqlangan energiya esa oziq zanjirlari orqali boshqa organizmlarga uzatiladi."],
 "6CO₂ + 6H₂O → C₆H₁₂O₆ + 6O₂",["Nur yutilishi","ATP / NADPH","Uglerod birikishi"],BIO),
 ("Xloroplastning tuzilishi", [
 "Xloroplast oʻsimlik hujayrasidagi fotosintezga ixtisoslashgan organoid boʻlib, uning ichida membranali tilakoidlar va ularni oʻrab turuvchi stroma joylashgan.",
 "Tilakoid membranalarida joylashgan pigmentlar yorugʻlikni yutadi, maxsus oqsil majmualari esa yutilgan energiyani kimyoviy reaksiyalar uchun mavjud shaklga oʻtkazadi.",
 "Stromada joylashgan fermentlar yorugʻlik reaksiyalaridan kelgan energiya va qaytaruvchi moddalardan foydalanib, karbonat angidridni organik molekulalarga biriktirish jarayonini amalga oshiradi."],
 "Tilakoid va stroma turli vazifalarni bajaradi",[],BIO),
 ("Yorugʻlikka bogʻliq reaksiyalar", [
 "Tilakoid membranasidagi fotosistemalarda yorugʻlik taʼsirida elektronlar yuqori energetik holatga oʻtadi, soʻngra elektron tashish zanjiridagi molekulalar orqali harakatlanadi.",
 "Suv molekulalarining parchalanishi ayrim elektronlarning oʻrnini toʻldiradi va kislorod ajralishiga sabab boʻladi, shuning uchun ajralgan kislorodning manbai suv hisoblanadi.",
 "Elektronlarning uzatilishi va protonlar toʻplanishi ATP hosil boʻlishiga xizmat qiladi, NADPH esa keyingi reaksiyalarda kerakli qaytaruvchi elektronlarni yetkazib beradi."],
 "Yorugʻlik energiyasi → ATP va NADPH",["Yorugʻlik","Tilakoid","ATP / NADPH"],BIO),
 ("Kalvin sikli", [
 "Kalvin siklida karbonat angidridning uglerod atomi organik molekulaga biriktiriladi, bu bosqichga maxsus fermentlar va stromadagi boshqa birikmalar yordam beradi.",
 "Yorugʻlik reaksiyalarida hosil boʻlgan ATP hamda NADPH oraliq mahsulotlarni qayta ishlash va kichik organik molekulalarni sintezlash uchun sarflanadi.",
 "Siklda hosil boʻlgan mahsulotlarning bir qismi boshqa organik moddalarni sintezlashga yoʻnaltiriladi, qolgan qismi esa uglerodni qabul qiluvchi molekulani tiklashda qatnashadi."],
 "CO₂ ning organik moddalarga birikishi",[],BIO),
 ("Yorugʻlik, suv va gaz almashinuvi", [
 "Fotosintezning tezligi yorugʻlik yetarliligi, karbonat angidrid mavjudligi va haroratga bogʻliq, biroq bitta omilning ortishi boshqa cheklovlarni avtomatik bartaraf etmaydi.",
 "Bargdagi ogʻizchalar gaz almashinuvini boshqaradi, suv tanqisligi paytida ularning yopilishi suv yoʻqotilishini kamaytiradi, lekin karbonat angidrid kirishini ham cheklaydi.",
 "Fermentlar haroratga sezgir boʻlgani sababli oʻsimlikning fotosintez tezligi uning yashash muhiti va ayni paytdagi fiziologik holatiga qarab farqlanadi."],
 "Bir omil emas, butun sharoit muhim",[],BIO),
 ("Tajriba va kuzatish", [
 "Bir xil turdagi ikkita sogʻlom oʻsimlikni turli yorugʻlik sharoitlarida saqlab, ularning oʻsishidagi farqlarni maʼlum vaqt davomida kuzatish mumkin.",
 "Natijani aynan yorugʻlik bilan bogʻlash uchun suv miqdori, tuproq, idish hajmi va harorat kabi boshqa sharoitlarni imkon qadar bir xil saqlash kerak.",
 "Bunday tajriba fotosintez haqidagi taxminni tekshirishga yordam beradi, ammo oʻsishning oʻzi fotosintez tezligining toʻliq va bevosita oʻlchovi hisoblanmaydi."],
 "Nazorat qilinadigan sharoit — ishonchli kuzatish",[],BIO),
 ("Xulosa", [
 "Fotosintez yorugʻlik energiyasini organik moddalar tarkibida saqlashga imkon beruvchi biologik jarayon boʻlib, oʻsimliklarning oʻsishi va oziq zanjirlari bilan bevosita bogʻliq.",
 "Yorugʻlik reaksiyalari energiya tashuvchi molekulalar hosil qiladi, Kalvin sikli esa mavjud energiya yordamida karbonat angidrid uglerodini organik birikmalarga aylantiradi.",
 "Jarayonni tushunish uchun xloroplast tuzilishi, kimyoviy reaksiyalar va oʻsimlikning tashqi sharoitlarini birgalikda oʻrganish kerak; bunda soddalashtirilgan tenglama umumiy natijani ifodalaydi."],
 "Fotosintez — energiya va uglerod aylanishi",[],BIO)
]

LOGISTICS=[
 ("Logistikaning vazifasi", [
 "Logistika mahsulotni kerakli joyga oʻz vaqtida va kerakli holatda yetkazish uchun transport, ombor va buyurtma jarayonlarini muvofiqlashtiradigan faoliyatdir.",
 "Korxona faqat tashish narxini emas, ortiqcha zaxira, buzilgan mahsulot, yetkazishdagi kechikishlar va mijozga xizmat koʻrsatish xarajatlarini ham hisobga olishi kerak.",
 "Masalan, doʻkon buyurtma olganda ombordagi mavjud mahsulotni aniqlaydi, joʻnatishni rejalashtiradi va mijozga yetib borishini kuzatadi; bu jarayonlar birgalikda ishlaydi."],
 "Mahsulot oqimi va xizmat sifati",["Yetkazuvchi","Ombor","Mijoz"],CSCMP),
 ("Kiruvchi va chiquvchi oqim", [
 "Kiruvchi logistika ishlab chiqarish yoki savdo uchun zarur boʻlgan tovarlarning yetkazib beruvchidan korxona omboriga kelish jarayonini tashkil qilishga qaratiladi.",
 "Chiquvchi logistika tayyor mahsulotni buyurtmaga muvofiq yigʻish, qadoqlash, joʻnatish va qabul qiluvchi mijozga topshirish bilan bogʻliq ishlarni qamrab oladi.",
 "Bu ikkala oqimni muvofiqlashtirish omborda ortiqcha mahsulot yigʻilib qolishini yoki talab qilingan mahsulot yoʻqligi sababli buyurtmalar kechikishini kamaytirishga yordam beradi."],
 "Kiruvchi oqim → korxona → chiquvchi oqim",["Yetkazuvchi","Korxona","Xaridor"],LOG),
 ("Transportni rejalashtirish", [
 "Transport turi mahsulotning hajmi, yetkazish masofasi, saqlash sharoiti va buyurtmachi belgilagan muddatga qarab tanlanadi, bunda umumiy xarajat ham muhim hisoblanadi.",
 "Yoʻnalishni rejalashtirishda bir nechta buyurtmani bitta qatnovga birlashtirish imkoniyatlari, yuk sigʻimi va belgilangan yetkazib berish vaqtlarini hisobga olish foydalidir.",
 "Shartli misolda ikkita doʻkon bir yoʻnalishda joylashgan boʻlsa, ularning yuklarini bitta mos transport vositasiga joylash orqali alohida safarlar sonini kamaytirish mumkin."],
 "Masofa, muddat va xarajat muvozanati",[],LOG),
 ("Ombor va zaxira nazorati", [
 "Omborda mahsulotlar qabul qilinadi, belgilangan joyga joylashtiriladi va buyurtma asosida chiqariladi; aniq hisob yuritilishi mahsulotning amaldagi miqdorini bilishga imkon beradi.",
 "Talabdan kam zaxira buyurtmalarni bajarishni qiyinlashtiradi, ortiqcha zaxira esa mablagʻni band qiladi va saqlash uchun qoʻshimcha xarajatlar keltirib chiqaradi.",
 "Shartli misolda doʻkon kuniga oʻrtacha oʻnta mahsulot sotsa, uch kunlik yetkazish davrida oʻttizta mahsulot sarflanishi mumkin, xavfsizlik zaxirasi esa alohida belgilanadi."],
 "Zaxira talab va yetkazish muddatiga moslanadi",[],LOG),
 ("Buyurtma va axborot oqimi", [
 "Buyurtmaning raqami, mahsulot miqdori, qabul qiluvchi manzili va topshirish holati kabi maʼlumotlar ombor bilan transport jarayonlarini bogʻlashda muhim rol oʻynaydi.",
 "Buyurtma holati muntazam yangilanib tursa, masʼul xodimlar kechikish yoki mahsulot yetishmasligini oldinroq sezib, mijozga tushunarli va aniq axborot berishlari mumkin.",
 "Shartli oddiy jarayonda tizim avval buyurtmani qabul qiladi, keyin zaxirani tekshiradi, mahsulotni joʻnatishga tayyorlaydi va oxirida yetkazilganini tasdiqlaydi."],
 "Axborot mahsulot oqimini boshqaradi",["Buyurtma","Zaxira","Yetkazish"],LOG),
 ("Qaytarish logistikasi", [
 "Mijoz mahsulotni qaytarganida uni qabul qilish, holatini tekshirish va keyingi ishlov berish jarayonini rejalashtirish ham logistika faoliyatining tarkibiy qismi hisoblanadi.",
 "Mahsulotning yaroqlilik holatiga qarab uni qayta sotish, taʼmirlash yoki tegishli qoidalar asosida utilizatsiya qilish kabi turli qarorlar qabul qilinishi mumkin.",
 "Qaytarish sabablarini qayd etish korxonaga qadoqlash, ombor yoki yetkazishdagi takroriy muammolarni aniqlash va kelajakdagi xizmat sifatini yaxshilashga yordam beradi."],
 "Qaytgan mahsulotni boshqarish",[],CSCMP),
 ("Xulosa va amaliy ko'rsatkichlar", [
 "Logistika sifati buyurtmalarning oʻz vaqtida topshirilishi, mavjud zaxira darajasi, mahsulot butunligi va umumiy yetkazish xarajatlari kabi koʻrsatkichlar orqali baholanishi mumkin.",
 "Faqat bitta koʻrsatkichni yaxshilash baʼzan boshqa jarayonlarda qoʻshimcha xarajat yoki kechikishga olib kelishi mumkin, shu sababli qaror umumiy tizim boʻyicha tekshiriladi.",
 "Samarali boshqaruv transport, ombor, buyurtma va axborot oqimlarini birgalikda rejalashtirishni talab qiladi; muammolarni muntazam oʻlchash va tahlil qilish bu ishni osonlashtiradi."],
 "Logistika — bogʻlangan jarayonlar tizimi",[],CSCMP)
]

def build(topic,count,key):
    if key=="python":
        from .research_python import ROWS
        rows=ROWS
    elif key in ("fotosintez","logistika"):
        rows=PHOTOSYNTHESIS if key=="fotosintez" else LOGISTICS
    else:
        from .research_catalog import PACKS
        rows=PACKS.get(key,[])
    if not 3<=count<=len(rows)+1:return None
    # Sample the whole subject evenly; keep the introduction and conclusion.
    middle=rows[1:-1]
    slots=count-3
    selected=[rows[0],*[middle[min(len(middle)-1,((2*i+1)*len(middle))//(2*slots))] for i in range(slots)],rows[-1]] if slots else [rows[0],rows[-1]]
    if key in ("python","logistika","fotosintez"):selected=[rows[0],*rows[1:-1][:count-3],rows[-1]]
    out=[{"title":topic,"points":["Asosiy tushunchalar va amaliy izohlar"],"source":"Research Engine"}]
    for title,points,highlight,diagram,url in selected:
        out.append({"title":title,"points":points,"highlight":highlight,
                    "source_ref":{"origin":"original","title":"Original o‘quv izohi","url":url},
                    "research_flow":diagram,"research_image":"","research_query":("Alisher Navoi "+title)[:100] if key=="navoi_works" and title not in ("Xulosa: asarlarning ahamiyati",) else ""})
    if key=="navoi_works":out[0]["research_query"]="Alisher Navoi portrait manuscript"
    content.require_detailed(out,count)
    return out

def render_flow(labels,filename):
    if not isinstance(labels,list) or len(labels)!=3 or any(not isinstance(l,str) or not 1<=len(l)<=24 for l in labels):return False
    from PIL import Image,ImageDraw,ImageFont
    with Image.new("RGB",(900,400),"#F4F7FA") as im:
        d=ImageDraw.Draw(im)
        try:
            for size in range(28,17,-1):
                font=ImageFont.truetype("DejaVuSans.ttf",size)
                if all(d.textlength(label,font=font)<=220 for label in labels):break
        except OSError:font=ImageFont.load_default()
        for i,label in enumerate(labels):
            x=30+i*300
            d.rounded_rectangle((x,140,x+240,260),radius=24,fill="#D9E8F0",outline="#174965",width=4)
            if d.textlength(label,font=font)>220:return False
            d.text((x+120,200),label,font=font,anchor="mm",fill="#174965")
            if i<2:
                d.line((x+242,200,x+295,200),fill="#E78A34",width=6)
                d.polygon([(x+296,200),(x+275,186),(x+275,214)],fill="#E78A34")
        im.save(filename,"JPEG",quality=90,optimize=True)
    return True
