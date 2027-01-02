"""Reproduce broad biography redirects and zero-image work-specific queries."""
import json,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import research,content
topic="Ibn Sino asarlari"
biography="Ibn Sino yoshligida oila aʼzolari bilan birgalikda boshqa shaharga koʻchib oʻtgan va oʻzining boshlangʻich taʼlimini shu yerda davom ettirgan. U yerda turli ustozlardan saboq olish bilan birga oʻsha davrning mashhur olimlari bilan uchrashish imkoniyatiga ham ega boʻlgan. Keyinchalik u turli hududlarga safar qilgan va mahalliy hukmdorlarning saroyida bir necha yil davomida xizmat vazifalarini bajargan."
work1="Ibn Sinoning «Tib qonunlari» asari tibbiy bilimlarni tizimli ravishda bayon etadi hamda kasalliklarni oʻrganish boʻyicha turli tushunchalarni bir joyga jamlaydi. Kitobning alohida qismlarida inson tanasining tuzilishi va salomatlikni saqlashga oid umumiy qoidalar batafsil yoritilgan. Ushbu asar tibbiyot tarixini oʻrganishda muhim manbalardan biri boʻlib turli davrlardagi mutaxassislar tomonidan ham keng qoʻllanilgan."
work2="Ibn Sinoning «Kitob ash-shifo» asari falsafa va tabiiy fanlarni oʻrganish uchun moʻljallangan boʻlib bilimning turli sohalarini tizimli tartibda ifodalaydi. Ushbu kitobda mantiqiy fikrlash va ilmiy tushunchalarning oʻzaro aloqalari alohida boʻlimlar orqali izohlanadi. Asarda muallif oʻz davridagi ilmiy qarashlarni tahlil qilish bilan birga murakkab masalalarni tartibli usulda bayon etishga harakat qilgan."
work1=work1.replace("Tib qonunlari",'<i><a href="./Tib_qonunlari">Tib qonunlari</a></i>')
work2=work2.replace("Kitob ash-shifo",'<i><a href="./Kitob_ash-shifo">Kitob ash-shifo</a></i>')
raw=f'<section><h2>Yoshlik yillari</h2><p>{biography}</p></section><section><h2>Tibbiy asarlari</h2><p>{work1}</p></section><section><h2>Shoh asarlari</h2><p>{work2}</p></section>'.encode()
rights="https://creativecommons.org/licenses/by-sa/4.0/"
page={"ns":0,"pageid":1,"lastrevid":12,"title":"Abu Ali ibn Sino","pageimage":"Avicenna portrait.jpg","langlinks":[{"lang":"en","title":"Avicenna"}]}
calls=[]
def fetch(url,params,deadline,limit):
    calls.append((url,params))
    if "/revision/" in url:return raw
    if params.get("action")=="query" and params.get("titles")=="Tib qonunlari" and params.get("prop")=="pageimages|pageprops":
        return json.dumps({"query":{"pages":[{"ns":0,"title":"Tib qonunlari","pageimage":"Canon of Medicine manuscript.jpg"}]}}).encode()
    if params.get("titles") in (topic,"Ibn Sino"):pages=[page]
    else:pages=[]
    return json.dumps({"query":{"rightsinfo":{"url":rights},"pages":pages}}).encode()
engine=research.Engine(fetch)
deck=engine.generate(topic,3,"uz")
assert deck[0]["title"]==topic and deck[0]["research_image"]=="Avicenna portrait.jpg"
assert "Yoshlik yillari" not in [x["title"] for x in deck]
assert all("asar" in " ".join(x["points"]) for x in deck[1:])
assert {x["research_lookup"][0] for x in deck[1:]}=={"Tib qonunlari","Kitob ash-shifo"}
assert research.linked_photo_names("Tib qonunlari","uz",time.monotonic()+10,fetch)==["Canon of Medicine manuscript.jpg"]
try:engine.generate(topic,14,"uz")
except research.InsufficientResearch as e: assert e.available_count<=3
else:raise AssertionError("padded works with biography or fabricated content")
assert research.facet_match("Tibbiy asarlari",research.topic_facet(topic,"uz")[1])
assert not research.facet_match("Tabiiy fanlardagi faoliyati",research.topic_facet(topic,"uz")[1])
print("PASS: exact works scope, redirect excluded biography, named books, linked keyless photo and cover, no unrelated filler")
