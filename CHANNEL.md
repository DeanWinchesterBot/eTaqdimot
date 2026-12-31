# eTaqdimot — kanal e'lonlari

Asosiy kanal: https://t.me/eTaqdimot (koddagi standart NEWS_CHANNEL).
Boshqa kanal kerak bo'lsa, FadeHost'da NEWS_CHANNEL=@username; bo'sh qiymat kanalni o'chiradi.
Botni kanalga administrator qilib qo'shing va Post Messages huquqini bering.
Yangi token yoki API kaliti shart emas.

Deploydan so'ng botdagi /versiya: 2026-12-31-channel-v1.
Admin chatida /channel yoki 📢 Yangilik orqali kanal huquqini tekshiring.
- /post matn — qoralama.
- Rasm yoki videoga reply qilib /post — izoh bilan qoralama.
- /postai tafsilotlar — mavjud AI provayderlari orqali qoralama; kvota bo'lmasa /post ishlaydi.
- E'lonni oldindan ko'ring, tahrirlang, tasdiqlang yoki bekor qiling.
- Tarixda so'nggi 10 ta e'lon va joylangan post havolalari bor.
- /setnews saqlangan bot ichidagi alohida yangilik; /broadcast avvalgidek.
- Bot ishga tushganda LIVE rejimida va kanal huquqi tasdiqlansa, bir marta kanal ochilishi uchun qoralama eng kichik ADMIN_IDS egasiga yuboriladi. Kelajak relizlari uchun prepare_release_announcement() ichidagi reliz identifikatori va faktlarga asoslangan e'lon matnini yangilang. GitHub commitlarini avtomatik o'qish yo'q.

Hech bir qoralama tasdiqsiz public kanalga yuborilmaydi. SQL'da holat atomik
o'zgaradi: eskirgan tugma va takroriy tasdiq ishlamaydi. Yuborish paytida
aloqa uzilsa natija noaniq deb belgilanadi va avtomatik takrorlanmaydi.
Kanalni qo'lda tekshiring. Eski DB zaxirasidan tiklash post tarixini ham
eski holatga qaytarishi mumkin; restore'dan keyin eski qoralamalarni tekshiring.
Doimiy DB_PATH va backup saqlanishi muhim.

Offline test:
    python -m unittest discover -s tools -p test_announcements.py -v
