"""Original beginner-level Python explanations and independently executable examples."""
DOC = "https://docs.python.org/3/tutorial/"
# The original examples below are also executed by the offline regression test.
EXAMPLES = (
    ("narx = 12000\nson = 3\nprint(narx * son)", "36000\n"),
    ("ball = 72\nif ball >= 60:\n    print('Otdi')\nelse:\n    print('Otmadi')", "Otdi\n"),
    ("jami = 0\nfor ball in [70, 80, 90]:\n    jami += ball\nprint(jami)", "240\n"),
    ("def maydon(a, b):\n    return a * b\nprint(maydon(4, 5))", "20\n"),
    ("talaba = {'ism': 'Ali', 'ball': 82}\nprint(talaba['ball'])", "82\n"),
)
ROWS=[
 ("Python nima?",[
 "Python dasturlash tili orqali inson kompyuterga bajarilishi lozim bo‘lgan amallarni yozadi; interpretator dasturdagi buyruqlarni bajarish uchun ishlatiladi.",
 "Tilning o‘qilishi nisbatan sodda sintaksisi kichik hisoblashlardan avtomatlashtirish va maʼlumotlarni qayta ishlashgacha bo‘lgan turli dasturlarni yaratishda yordam beradi.",
 "Dasturlashni o‘rganishda dastlab masalani kichik qadamlarga ajratish, keyin har bir amalni yozish va olingan natijani tekshirish muhimdir."],
 "Masala → buyruqlar → natija",["Masala","Python kodi","Natija"],DOC),
 ("O‘zgaruvchilar va maʼlumot turlari",[
 "O‘zgaruvchi nomi dasturda biror obyektga murojaat qilish uchun ishlatiladi; masalan, narx = 12000 va son = 3 yozuvlari ikkita butun sonni belgilaydi.",
 "Python butun sonlar, kasr sonlar, matn va mantiqiy qiymatlar bilan ishlaydi, bajariladigan amal esa obyektlarning turiga qarab farq qilishi mumkin.",
 "Masalan, print(narx * son) buyrug‘i uchta mahsulotning umumiy narxini hisoblab, ekranga 36000 qiymatini chiqaradi; bu oddiy arifmetik hisoblashdir."],
 "narx × son = 36000",[],DOC+"introduction.html"),
 ("Shart operatorlari",[
 "If operatori berilgan shart bajarilgan yoki bajarilmaganiga qarab dastur qaysi buyruqlar guruhini bajarishini belgilaydi; else muqobil holat uchun ishlatiladi.",
 "Masalan, ball = 72 bo‘lsa va ball >= 60 sharti rost chiqsa, dastur imtihon natijasi muvaffaqiyatli ekanini bildirishi mumkin.",
 "Shartdan keyingi ichkariga surilgan satrlar bitta blokni tashkil etadi; Python sintaksisida bunday chekinish dastur tuzilishini aniqlash uchun ahamiyatlidir."],
 "Shartga qarab natija tanlanadi",["Shart","Tekshirish","Natija"],DOC+"controlflow.html"),
 ("Takrorlash sikllari",[
 "For sikli ro‘yxatdagi elementlarni ketma-ket ko‘rib chiqish imkonini beradi, while esa belgilangan mantiqiy shart rost bo‘lib turgan vaqt davomida ishlaydi.",
 "Masalan, jami = 0 deb boshlanib, for ball in [70, 80, 90] siklining har qadamida jami += ball bajarilsa, yakuniy qiymat 240 bo‘ladi.",
 "Takrorlash yordamida bir xil buyruqni qo‘lda ko‘p marta yozish o‘rniga, maʼlumotlar miqdoriga mos keladigan ixcham algoritm yaratish mumkin."],
 "70 + 80 + 90 = 240",[],DOC+"controlflow.html"),
 ("Funksiyalar",[
 "Funksiya nomlangan buyruqlar to‘plami bo‘lib, bir xil masalani turli qiymatlar bilan qayta ishlash uchun dastur qismlarini tartibli tashkil qilishga yordam beradi.",
 "Masalan, def maydon(a, b): satridan keyingi ichkariga surilgan return a * b buyrug‘i to‘g‘ri to‘rtburchak yuzasini hisoblovchi funksiya yaratadi.",
 "maydon(4, 5) chaqiruvi 20 qiymatini qaytaradi; parametrlar funksiyaga kiruvchi maʼlumotlarni, return esa qaytariladigan natijani belgilashga xizmat qiladi."],
 "maydon(4, 5) → 20",["Parametrlar","Funksiya","Qiymat"],DOC+"controlflow.html"),
 ("Ro‘yxat va lug‘atlar",[
 "Ro‘yxat ketma-ket joylashgan qiymatlarni saqlash va ular ustida takroriy amallar bajarish uchun qulay; har bir elementga uning indeksi orqali murojaat qilish mumkin.",
 "Lug‘at kalitlar va qiymatlar juftligidan tashkil topadi; masalan, talaba = {'ism': 'Ali', 'ball': 82} yozuvi talaba haqidagi ikki maʼlumotni ifodalaydi.",
 "print(talaba['ball']) buyrug‘i 82 qiymatini chiqaradi; mazkur usul maʼlumotlarni faqat tartib raqami emas, tushunarli nom bilan ham topish imkonini beradi."],
 "Kalit → qiymat",[],DOC+"datastructures.html"),
 ("Xatolarni aniqlash",[
 "Sintaksis xatosi buyruqlar til qoidalariga mos kelmaganida paydo bo‘ladi, bajarilishdagi istisno esa sintaktik jihatdan to‘g‘ri dastur ishlayotganda ham yuz berishi mumkin.",
 "Masalan, nolga bo‘lish mumkin bo‘lmagani sababli Python bunday hisoblashda ZeroDivisionError istisnosini bildiradi; mazkur holat dasturda oldindan tekshirilishi mumkin.",
 "Xatoni aniqlashda xabarni o‘qish, muammo kuzatilgan satrni topish, kiruvchi qiymatlarni tekshirish va tuzatilgan dasturni qayta sinash muhim bosqichlardir."],
 "Xato → sabab → sinov",["Xato","Sabab","Tuzatish"],DOC+"errors.html"),
 ("Modullar",[
 "Modul Python buyruqlari yozilgan va boshqa dasturlarda foydalanish mumkin bo‘lgan fayldir; u dasturdagi vazifalarni alohida qismlarga ajratishga yordam beradi.",
 "Standart kutubxonadagi math moduli matematik amallarni bajarish uchun funksiyalarni taqdim etadi; import math yordamida dastur ushbu modulga murojaat qilishi mumkin.",
 "Tayyor moduldan foydalanishda uning hujjatlarini o‘qish, kiruvchi qiymat va qaytariladigan natijalarni tushunish dasturchiga xatolarni kamaytirish imkonini beradi."],
 "Modul — qayta foydalaniladigan kod",[],DOC+"modules.html"),
 ("Xulosa va mashq",[
 "O‘zgaruvchilar, shartlar, sikllar, funksiyalar va maʼlumot tuzilmalari ko‘plab sodda dasturlarning asosini tashkil etadi, ularni kichik mashqlarda birlashtirish mumkin.",
 "Mustaqil mashq sifatida uchta fan bahosi ro‘yxatini yaratib, jami va o‘rtacha bahoni hisoblash, so‘ng o‘rtacha qiymatga qarab xabar chiqarish tavsiya etiladi.",
 "Natijani bir nechta turli kirish qiymatlarida qo‘lda hisoblangan javob bilan solishtirish dastur talabga mos ishlayotganini tekshirishning foydali usulidir."],
 "Masalani yechish va sinash",[],DOC),
]
