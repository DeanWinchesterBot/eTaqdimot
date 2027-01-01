"""Original Uzbek lesson material; no copied textbook passages or external calls.

Exact topic aliases only. References are background reading, not verbatim citations.
The catalog is deliberately finite, and never supplies an unrelated generic deck.
"""
HR="https://openstax.org/books/principles-management/pages/11-1-an-introduction-to-human-resource-management"
HR_PROCESS="https://openstax.org/books/introduction-business/pages/8-1-achieving-high-performance-through-human-resources-management"
IS="https://openstax.org/books/foundations-information-systems/pages/1-1-introduction-to-information-systems"
NAV="https://tsuos.uz/alisher-navoiy-hayoti-va-ijodi/"
LYRIC="https://uzbekistan.travel/uz/o/alisher-navoiyning-anolar-xazinasi/"

# Each row is title, three distinct original explanations, summary, optional original diagram, reference.
HR_TECH=[
("Kadrlar boshqaruvini raqamlashtirish",[
"Raqamli texnologiya kadrlar bo‘limiga ishga qabul qilishdan tortib xodimning rivojlanishi va mehnat faoliyati yakunigacha bo‘lgan jarayonlarni tartibli yuritishga yordam beradi.",
"Qog‘oz shaklidagi hujjatlar o‘rniga umumiy axborot tizimi ishlatilganda ma’lumotni izlash, tekshirish va vakolatli xodimlar o‘rtasida uzatish ancha qulaylashadi.",
"Texnologiyaning vazifasi faqat hisob yuritish emas, balki rahbarning asoslangan qaror qabul qilishiga yordam berishdir; yakuniy qaror uchun odam javobgar bo‘lib qoladi."
],"Texnologiya — boshqaruv vositasi",["Xodim","HR tizimi","Qaror"],HR),
("HRIS va yagona ma’lumotlar bazasi",[
"HRIS xodimga tegishli lavozim, bo‘lim, ishga kirgan sana va ta’til holati kabi kadrlar ma’lumotini yagona axborot muhitida boshqarishga xizmat qiladi.",
"Ma’lumotlar bir marta to‘g‘ri kiritilsa, vakolatli foydalanuvchilar undan turli jarayonlarda foydalanishi mumkin, natijada qarama-qarshi nusxalar va takroriy kiritish kamayadi.",
"Masalan, bo‘lim o‘zgarganda kadrlar mutaxassisi yozuvni yangilaydi; tegishli hisobotlar yangi holatni aks ettirishi uchun tizimlar o‘rtasidagi bog‘lanish tekshiriladi."
],"Yagona yozuv — izchil hisob",["Kadrlar yozuvi","Tekshiruv","Hisobot"],IS),
("Xodimlarni qidirish va tanlash",[
"Elektron vakansiya portallari bo‘sh ish joyi haqidagi ma’lumotni nomzodlarga tez yetkazadi va arizalarni alohida xat hamda qog‘oz papkalardan bir tizimga jamlaydi.",
"Nomzodlarni kuzatish tizimi ariza holatini, suhbat muddatini va baholash natijalarini qayd etishi mumkin; mezonlar ish vazifasiga bevosita bog‘langan bo‘lishi kerak.",
"Avtomatik saralash ayrim hujjatlarni oldindan ajratishga yordam beradi, biroq foydali tajribasi mavjud nomzodni adolatsiz chiqarib tashlamaslik uchun inson nazorati zarur."
],"Ochiq mezon va inson nazorati",["Ariza","Suhbat","Tanlov"],HR_PROCESS),
("Raqamli onboarding",[
"Yangi xodim ishga kirganida unga lavozim vazifalari, ichki tartib va foydalanadigan dasturlar haqida bosqichma-bosqich ma’lumot berilishi moslashish jarayonini osonlashtiradi.",
"Elektron topshiriqlar ro‘yxati kim hujjat bilan tanishgani, qaysi ruxsat berilgani va qaysi o‘quv bosqichi qolganini mas’ul mutaxassisga ko‘rsatishi mumkin.",
"Masalan, yangi sotuvchi ish boshlashdan oldin mahsulot materialini ko‘radi, keyin ustoz bilan mashq qiladi va mustaqil vazifaga tayyorligi baholanadi."
],"Yo‘riqnoma → amaliy mashq → baholash",["Yo‘riqnoma","Mashq","Baholash"],HR_PROCESS),
("Xodimlarni o‘qitish tizimlari",[
"Ta’limni boshqarish platformasi o‘quv materiallari, mashqlar va topshiriq natijalarini bir joyda saqlab, turli bo‘limlardagi xodimlarni izchil tayyorlashga yordam beradi.",
"Xodimga faqat lavozimi uchun kerakli mavzularni belgilash vaqtni tejaydi, ammo onlayn material amaldagi ish vazifasini bajarish ko‘nikmasi bilan mustahkamlanishi kerak.",
"O‘quvdan oldingi va keyingi natijalarni solishtirish dastur haqida fikr beradi; test ballining o‘zi ish sifati yaxshilanganini to‘liq isbotlamaydi."
],"O‘rganish natijasi amaliyotda tekshiriladi",["Bilim","Mashq","Ko‘nikma"],HR_PROCESS),
("Ish vaqti va ta’til hisobi",[
"Elektron davomat jadvali xodimning rejalashtirilgan smenasi, amalda ishlagan vaqti va ta’til so‘rovlarini tartibli qayd etish imkonini yaratadi.",
"Hisob tizimi ma’lumotlarni taqqoslab, yetishmayotgan yoki bir-biriga zid yozuvlarni ko‘rsatishi mumkin, lekin xato yozuvni mas’ul xodim bilan tekshirish lozim.",
"Masalan, smena almashganida jadvalga tasdiqlangan o‘zgarish kiritiladi; shunda ish haqi hisobiga noto‘g‘ri vaqt ma’lumoti uzatilishi ehtimoli kamayadi."
],"Aniq jadval — to‘g‘ri hisob",["Jadval","Tasdiqlash","Hisob"],HR_PROCESS),
("Mehnat natijalarini baholash",[
"Raqamli baholash vositalari maqsadlar, vazifalarning bajarilishi va rahbar bilan kelishilgan rivojlanish rejalarini muntazam ravishda qayd etishga yordam beradi.",
"Baholash mezonlari turli lavozimlarning vazifalariga mos bo‘lishi zarur; faqat klaviatura faolligi yoki tizimda o‘tkazilgan vaqtga tayanish ish sifatini noto‘g‘ri tasvirlashi mumkin.",
"Rahbar olingan ma’lumotni suhbat orqali izohlashi, xodimning imkoniyati va sharoitini hisobga olishi hamda kelgusi amaliy maqsadlarni birgalikda belgilashi foydali."
],"Natijani kontekst bilan baholash",["Maqsad","Natija","Fikr"],HR_PROCESS),
("Ish haqi va imtiyozlar",[
"Hisoblash dasturlari ish haqi uchun zarur bo‘lgan tasdiqlangan vaqt, lavozim va to‘lovga oid yozuvlarni birlashtirib, takroriy arifmetik ishlovlarni kamaytirishi mumkin.",
"Oylik to‘lovdan oldin ma’lumotlar to‘liqligi va hisoblash qoidalari tekshirilishi kerak, chunki avtomatik tizimga kiritilgan xato katta guruhga bir vaqtda ta’sir qilishi mumkin.",
"Xodimning o‘z hisobini ko‘rishi va tushunarsiz farqni mas’ul bo‘limga bildira olishi hisob yuritishdagi shaffoflikni hamda ishonchni mustahkamlashga yordam beradi."
],"Avtomatlashtirish + tekshiruv",["Kirish ma’lumoti","Hisoblash","Nazorat"],HR_PROCESS),
("Xodimlar uchun o‘z-o‘ziga xizmat",[
"Shaxsiy kabinet orqali xodim ta’til so‘rovi yuborishi, o‘ziga tegishli hujjat holatini kuzatishi va ruxsat etilgan ma’lumotni mustaqil ravishda yangilashi mumkin.",
"Bunday xizmat oddiy savollar bo‘yicha kadrlar bo‘limiga murojaatlarning bir qismini kamaytiradi, mutaxassislar esa murakkab masalalar va xodimlar rivojlanishiga vaqt ajratadi.",
"Raqamli xizmatdan foydalanishi qiyin bo‘lgan xodimlar uchun tushunarli yo‘riqnoma va odam orqali yordam olish imkoniyati saqlanishi kerak."
],"Xizmat qulayligi va teng imkoniyat",["So‘rov","Holat","Javob"],IS),
("HR analitikasi va rejalashtirish",[
"HR analitikasi xodimlar soni, bo‘sh lavozimlar, ishga qabul qilish vaqti yoki kadrlar almashinuvi kabi o‘lchanadigan ko‘rsatkichlar asosida boshqaruv savollarini o‘rganadi.",
"Ko‘rsatkich yolg‘iz holda muammoning sababini aniqlamaydi; bo‘limlar, davrlar va ish sharoitini hisobga olgan holda boshqa dalillar bilan birga tahlil qilinadi.",
"Masalan, bir bo‘limda ketishlar ko‘payganda rahbar ish yuklamasi va suhbat natijalarini tekshiradi, shundan so‘ng muammoni kamaytirishga yo‘naltirilgan chorani sinab ko‘radi."
],"O‘lchash → tahlil → qaror",["Ma’lumot","Tahlil","Chora"],HR),
("Sun’iy intellektning amaliy roli",[
"Sun’iy intellekt vakansiya tavsifi loyihasini yozish, katta matnlarni tartiblash yoki kadrlar bo‘limidagi takrorlanuvchi savollarga javob tayyorlash kabi yordamchi vazifalarda qo‘llanishi mumkin.",
"Modelning natijalari har doim to‘g‘ri emas, shuning uchun u tayyorlagan tavsiyalar xodim yoki nomzod haqida yakuniy qaror chiqarishdan oldin tekshiriladi.",
"Nomzodlarni baholashda noto‘g‘ri mezonlar va tarafkashlik xavfi mavjud; tashkilot ishga aloqador mezonlarni belgilashi hamda natijani muntazam nazorat qilishi kerak."
],"AI yordam beradi, mas’uliyat insonda",["So‘rov","AI tavsiyasi","Inson nazorati"],HR),
("Maxfiylik va axborot xavfsizligi",[
"Kadrlar tizimida shaxsiy ma’lumotlar saqlangani sababli foydalanuvchiga faqat uning ish vazifasini bajarish uchun zarur yozuvlarga kirish huquqi berilishi muhim.",
"Hisoblar uchun mustahkam autentifikatsiya, muntazam yangilanish va zaxira nusxalari ishlatilsa, ruxsatsiz kirish yoki texnik nosozlikdan keladigan xavf kamayishi mumkin.",
"Masalan, oddiy bo‘lim rahbariga boshqa bo‘limdagi barcha xodimlarning shaxsiy hujjatlari kerak bo‘lmasligi mumkin, shu sababli huquqlar vazifaga qarab ajratiladi."
],"Kerakli ma’lumotga kerakli ruxsat",["Ruxsat","Himoya","Nazorat"],IS),
("Texnologiyani joriy qilish bosqichlari",[
"Korxona yangi tizim sotib olishdan avval kadrlar jarayonidagi aniq muammoni belgilaydi, masalan ta’til so‘rovlarini tekshirishda ortiqcha vaqt sarflanishini o‘rganadi.",
"Yechim kichik guruhda sinab ko‘rilganda ma’lumot ko‘chirishdagi xatolar, xodimlarga kerak bo‘lgan ta’lim va jarayonlarning bir-biriga mosligi oldindan aniqlanishi mumkin.",
"Sinovdan keyin natijalar avvalgi holat bilan solishtiriladi, zarur tuzatishlar kiritiladi va joriy etish bo‘yicha mas’uliyat hamda qo‘llab-quvvatlash tartibi belgilanadi."
],"Muammo → kichik sinov → kengaytirish",["Muammo","Sinov","Joriy etish"],IS),
("Xulosa: texnologiya va inson omili",[
"Raqamli kadrlar boshqaruvi ma’lumotlarni uyg‘unlashtirish, ish jarayonlarini tezlashtirish va xodimlarning rivojlanishini tartibli kuzatish uchun yangi imkoniyatlarni yuzaga keltiradi.",
"Natija dastur soniga emas, to‘g‘ri tanlangan vazifalar, ma’lumot sifati va undan foydalanadigan xodimlarning ko‘nikmalariga bog‘liq; xavfsizlik ham doimiy boshqaruvni talab qiladi.",
"Shu sababli tashkilot texnologiyani xodimlar ehtiyojiga mos joriy etishi, natijalarni o‘lchashi va inson bilan bevosita muloqotni raqamli vositalar bilan muvozanatlashtirishi kerak."
],"Samaradorlik, xavfsizlik va insoniy yondashuv",["Tizim","Xodim","Natija"],HR)]
NAVOIY=[
("Navoiy adabiy merosi",[
"Alisher Navoiy XV asr turkiy adabiyotining yirik vakili bo‘lib, uning ijodi she’riyat, epik doston, adabiy-tanqidiy fikr va axloqiy nasrni qamrab oladi.",
"Shoirning turkiy tildagi asarlari o‘z davrida murakkab badiiy mazmunni ona tilida ifodalash mumkinligini ko‘rsatib, keyingi adabiy avlodlarga katta ta’sir o‘tkazgan.",
"Navoiy merosini o‘rganishda asarlarning janri, obrazlari va g‘oyalari alohida ko‘rib chiqilsa, ularning o‘zaro bog‘lanishi hamda tarixiy ahamiyati tushunarli bo‘ladi."
],"She’riyat, doston va nasr",[],NAV),
("Xamsa: besh dostonli majmua",[
"Navoiy Xamsasi besh mustaqil dostondan tashkil topgan yirik badiiy majmua bo‘lib, har bir doston o‘ziga xos syujet va ma’naviy masalani yoritadi.",
"Majmua tarkibida Hayrat ul-abror, Farhod va Shirin, Layli va Majnun, Sab’ayi sayyor hamda Saddi Iskandariy nomli dostonlar o‘zaro izchil joylashgan.",
"Ushbu dostonlarni birgalikda o‘rganish orqali axloq, muhabbat, insonning kamoloti va adolatli boshqaruv kabi g‘oyalarning turli badiiy shaklda qanday ifodalanganini kuzatish mumkin."
],"Besh doston — yagona adabiy majmua",[],NAV),
("Hayrat ul-abror",[
"Xamsaning birinchi dostoni Hayrat ul-abror axloqiy va falsafiy mulohazalari bilan ajralib turadi, unda insonning xulqi va jamiyat oldidagi mas’uliyati muhim mavzu bo‘ladi.",
"Dostondagi hikoyalar va mulohazalarni birgalikda o‘qish o‘quvchiga mavhum axloqiy tushunchalarning aniq insoniy xatti-harakatlar orqali qanday anglatilishini ko‘rish imkonini beradi.",
"Asarning boshqa dostonlardan farqi shundaki, unda bitta sevgi sarguzashti emas, turli axloqiy masalalar va insoniy fazilatlar asosiy o‘rinda turadi."
],"Axloqiy mulohaza va badiiy misol",[],NAV),
("Farhod va Shirin",[
"Doston Farhod obrazini markazga olib chiqadi va uning Shiringa bo‘lgan muhabbatini mehnat, sabr, sadoqat hamda mashaqqatlarni yengib o‘tish mavzulari bilan bog‘laydi.",
"Farhodning faoliyatida maqsadga erishish uchun bilim va kuchni ishga solish alohida ahamiyat kasb etadi, shu jihat obrazni faqat oshiq sifatida talqin qilishdan kengaytiradi.",
"Asarni o‘rganishda Farhodning tanlovlari va boshqa qahramonlar bilan ziddiyatlarini solishtirish muhabbat, manfaat va insoniy fazilatlar orasidagi munosabatni chuqurroq anglashga yordam beradi."
],"Muhabbat va mehnat birligi",[],NAV),
("Layli va Majnun",[
"Layli va Majnun dostonida mashhur Sharq muhabbat qissasi badiiy qayta talqin qilinadi, qahramonlarning bir-biriga intilishi va jamiyatdagi to‘siqlar asar ziddiyatini shakllantiradi.",
"Majnun obrazi orqali insonning ichki kechinmalari, ayriliq va ruhiy izlanishlari ochiladi, Laylining taqdiri esa muhabbat yo‘lidagi murakkab ijtimoiy sharoitni ko‘rsatadi.",
"Dostonni faqat voqealar ketma-ketligi sifatida emas, obrazlar va ramzlar orqali ifodalangan ma’naviy mazmunni o‘rganish vositasi sifatida ham tahlil qilish mumkin."
],"Muhabbat, ayriliq va ruhiy izlanish",[],NAV),
("Sab’ayi sayyor",[
"Sab’ayi sayyor dostonidagi Bahrom bilan bog‘liq voqealar turli hikoyalar orqali kengayadi va asosiy syujet ichiga boshqa qahramonlarning tajribalarini olib kiradi.",
"Yetti hikoyaga asoslangan kompozitsiya o‘quvchini bir necha xil vaziyat va tanlov bilan tanishtirib, turli insoniy xulq-atvorlarning oqibatlarini solishtirish imkonini yaratadi.",
"Dostonning qurilishini o‘rganishda bosh voqea va unga kiritilgan alohida hikoyalar o‘rtasidagi bog‘liqlikni aniqlash muallifning badiiy mahoratini ko‘rsatishga xizmat qiladi."
],"Asosiy voqea ichidagi hikoyalar",[],NAV),
("Saddi Iskandariy",[
"Xamsaning yakuniy dostoni Saddi Iskandariy Iskandar haqidagi Sharq adabiy an’anasini davom ettirib, hokimiyat va donolik bilan bog‘liq masalalarni badiiy shaklda yoritadi.",
"Asarda hukmdor shaxsi orqali adolat, keng dunyoqarash va boshqaruvdagi mas’uliyat kabi g‘oyalarni tahlil qilish mumkin, voqealarni tarixiy hujjat bilan aynan tenglashtirish to‘g‘ri emas.",
"Dostonni Hayrat ul-abror bilan qiyoslash shaxsiy axloq bilan jamiyat boshqaruvi haqidagi qarashlarning Xamsa doirasida qanday o‘zaro bog‘langanini anglashga yordam beradi."
],"Hokimiyat va ma’naviy mas’uliyat",[],NAV),
("Xazoyin ul-maoniy",[
"Xazoyin ul-maoniy Navoiyning lirik merosini jamlagan yirik to‘plam bo‘lib, unda shoirning turli davrlardagi she’riy izlanishlarini birgalikda o‘rganish imkoniyati mavjud.",
"To‘plamning to‘rt devoni hayot bosqichlari bilan bog‘liq nomlar orqali ajratiladi, bu tuzilish shoir o‘z ijodiy merosini tartibga solganligini ko‘rsatadi.",
"Lirik she’rlarni o‘qishda so‘zlarning bevosita ma’nosi bilan ko‘chma ma’nolari o‘rtasidagi munosabatga e’tibor berish asarlarning estetik va ruhiy mazmunini ochishga yordam beradi."
],"Lirik merosning tartiblangan majmuasi",[],LYRIC),
("Muhokamat ul-lug‘atayn",[
"Muhokamat ul-lug‘atayn turkiy va forsiy tillarning badiiy ifoda imkoniyatlariga bag‘ishlangan asar bo‘lib, Navoiy unda til va ijod masalalarini muhokama qiladi.",
"Asarning ahamiyati shundaki, tilning boyligini amaliy misollar orqali tushuntirishga intilish yozuvchi uchun ona tilida keng badiiy imkoniyatlardan foydalanish zaruratini ta’kidlaydi.",
"Zamonaviy o‘quvchi ushbu risolani mutolaa qilganda tarixiy til sharoitini inobatga olishi va undagi adabiy fikrni bugungi tilshunoslik mezonlari bilan chalkashtirmasligi kerak."
],"Tilning ifoda imkoniyatlari",[],NAV),
("Mahbub ul-qulub",[
"Mahbub ul-qulub Navoiy nasriy merosining muhim asarlaridan biri bo‘lib, unda insonning axloqi, turli kasb va mavqedagi odamlar hamda jamiyat haqidagi mulohazalar uchraydi.",
"Asar hayotiy tajriba asosidagi fikrlarni badiiy nasrda ifodalaydi, shuning uchun uni tahlil qilishda muallif bahosini voqelik haqidagi oddiy ma’lumotdan farqlash muhim.",
"Axloqiy mazmunni anglash uchun o‘quvchi asardagi insoniy fazilat va kamchiliklarga doir mulohazalarni bugungi hayotdan tanish shartli misollar bilan qiyoslashi mumkin."
],"Axloqiy fikr va hayot tajribasi",[],NAV),
("Majolis un-nafois",[
"Majolis un-nafois adabiyot tarixini o‘rganishda muhim tazkira bo‘lib, unda shoirlar va adabiy muhit haqida muallifning kuzatishlari hamda baholari jamlangan.",
"Tazkira janri she’riy asarning o‘zini o‘qish bilan cheklanmay, uning muallifini va ijodkor yashagan muhitni ham tushunishga yordam beradigan ma’lumotlarni beradi.",
"Navoiy bergan tavsiflarni o‘rganishda o‘sha davr adabiy mezonlarini hisobga olish muhim; zamonaviy tadqiqotda ularni boshqa tarixiy dalillar bilan solishtirish mumkin."
],"Adabiy muhit va ijodkorlar",[],NAV),
("Lison ut-tayr",[
"Lison ut-tayr ramziy-falsafiy doston bo‘lib, qushlarning izlanishi orqali insonning ma’naviy yo‘li va haqiqatni anglashga intilishi kabi masalalarni badiiy shaklda ifodalaydi.",
"Dostonning ramziy qurilishi qahramonlarni faqat jonivorlar sifatida emas, insoniy xususiyat va ruhiy holatlarni ifodalovchi obrazlar sifatida ham o‘rganish imkonini beradi.",
"Asarni tahlil qilishda qahramonlarning safari, yo‘ldagi sinovlari va ularning ramziy ma’nosi o‘rtasida bog‘lanish o‘rnatish falsafiy mazmunni tushunishga yordam beradi."
],"Ramziy sayohat va ma’naviy izlanish",[],NAV),
("Mezon ul-avzon",[
"Mezon ul-avzon Navoiy ijodining nazariy yo‘nalishiga mansub asar bo‘lib, she’riy vazn masalalari va aruz tizimini anglash uchun muhim o‘rin tutadi.",
"She’riy vaznni o‘rganish misralarning ritmik qurilishini tushunishga yordam beradi, bunda matnning mazmuni bilan uning tovush va ohang tuzilishi birgalikda ko‘riladi.",
"Risolaning badiiy meros bilan bog‘lanishi muallif nafaqat she’r yaratganini, balki she’riy shakl va uning ishlash tamoyillarini nazariy jihatdan ham o‘rganganini ko‘rsatadi."
],"She’riy shakl va ritm nazariyasi",[],NAV),
("Xulosa: asarlarning ahamiyati",[
"Navoiy merosi turli janr va fikr yo‘nalishlarini qamrab olganligi sababli uning dostonlari, lirik to‘plamlari hamda nazariy va axloqiy asarlarini birgalikda o‘rganish foydalidir.",
"Xamsa badiiy syujetlar orqali axloqiy masalalarni ochsa, lirik va nasriy asarlarda insonning ichki dunyosi, til imkoniyatlari va jamiyat haqidagi fikrlar boshqa shaklda rivojlanadi.",
"Asarlarning tarixiy ahamiyatini tushunish uchun ularning o‘z matnini mutolaa qilish, janr xususiyatlarini farqlash hamda muallif ilgari surgan fikrlarni o‘z davri bilan bog‘lash zarur."
],"Janr, mazmun va tarixiy ahamiyat",[],NAV)]

def lookup(key):
    # Only known exact aliases, including the reported typing error.
    aliases={
        "inson resurslarini boshqarishda texnologiyaning o rni":"hr_technology",
        "inson resurslarini boshqarishda texnologiyanin o rni":"hr_technology",
        "inson resurslarini boshqarishda texnologiyalarning o rni":"hr_technology",
        "inson resurslarini boshqarishda raqamli texnologiyalar":"hr_technology",
        "hrm da raqamli texnologiyalar":"hr_technology",
        "alisher navoiy asarlari":"navoi_works",
        "alisher navoiyning asarlari":"navoi_works",
        "alisher navoiy ijodi":"navoi_works",
        "alisher navoiyning ijodi":"navoi_works",
    }
    return aliases.get(key)

PACKS={"hr_technology":HR_TECH,"navoi_works":NAVOIY}
