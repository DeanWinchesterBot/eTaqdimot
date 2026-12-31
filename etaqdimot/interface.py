"""Static, per-user UI localization. No external service; slide language is independent."""
import re
import string

LANGS = ("uz", "ru", "en")
NAMES = {"uz":"🇺🇿 O'zbekcha","ru":"🇷🇺 Русский","en":"🇬🇧 English"}

# System messages and labels only. Fields in braces are preserved verbatim.
# Each row: original Uzbek | Russian | English.
_ROWS = """📚 O‘quv materiallari	📚 Учебные материалы	📚 Study materials
📝 Konspekt	📝 Конспект	📝 Study notes
📄 Referat	📄 Реферат	📄 Report
📚 Mustaqil ish	📚 Самостоятельная работа	📚 Independent study
📖 Glossariy	📖 Глоссарий	📖 Glossary
✅ Test	✅ Тест	✅ Quiz
📑 Tezis	📑 Тезисы	📑 Thesis outline
📚 Qanday o‘quv materiali kerak?	📚 Какой учебный материал нужен?	📚 Which study material do you need?
✍️ Mavzuni yozing (3–200 belgi).	✍️ Введите тему (3–200 символов).	✍️ Enter the topic (3–200 characters).
📄 Word (.docx) · 1 kredit	📄 Word (.docx) · 1 кредит	📄 Word (.docx) · 1 credit
📄 Word (.docx) · bepul (admin)	📄 Word (.docx) · бесплатно (админ)	📄 Word (.docx) · free (admin)
1/3  📝 Matn tayyorlanmoqda...	1/3  📝 Подготовка текста...	1/3  📝 Writing content...
2/3  📄 Word fayli yig'ilmoqda...	2/3  📄 Сборка Word-файла...	2/3  📄 Building Word file...
3/3  📤 Fayl yuborilmoqda...	3/3  📤 Отправка файла...	3/3  📤 Sending file...
✅ O‘quv materiali tayyor!	✅ Учебный материал готов!	✅ Study material ready!
Manbalar va faktlarni topshirishdan oldin tekshiring.	Проверьте источники и факты перед сдачей.	Check sources and facts before submitting.
❌ Material tayyorlanmadi. Kredit qaytarildi.	❌ Не удалось создать материал. Кредит возвращён.	❌ Material generation failed. Credit refunded.
😔 Kreditlaringiz tugadi.	😔 У вас закончились кредиты.	😔 You're out of credits.
📊 Taqdimot yaratish	📊 Создать презентацию	📊 Create presentation
🎨 Shablonlar	🎨 Шаблоны	🎨 Templates
🌐 Til	🌐 Язык	🌐 Language
💳 Balans	💳 Баланс	💳 Balance
👥 Do'st taklif qilish	👥 Пригласить друга	👥 Invite a friend
🎟 Promokod	🎟 Промокод	🎟 Promo code
🎁 Bonuslar	🎁 Бонусы	🎁 Bonuses
📦 ZIP qilish	📦 Создать ZIP	📦 Create ZIP
📢 Yangiliklar	📢 Новости	📢 News
ℹ️ Yordam	ℹ️ Помощь	ℹ️ Help
⚙️ Sozlamalar	⚙️ Настройки	⚙️ Settings
🌐 Interfeys tili	🌐 Язык интерфейса	🌐 Interface language
🌐 Taqdimot tili	🌐 Язык презентации	🌐 Presentation language
↩️ Asosiy menyu	↩️ Главное меню	↩️ Main menu
↩️ Orqaga	↩️ Назад	↩️ Back
🌐 Boshqa til	🌐 Другой язык	🌐 Other language
🌐 Avtomatik (mavzu tili)	🌐 Автоматически (язык темы)	🌐 Automatic (topic language)
✅ Interfeys tili: {0}	✅ Язык интерфейса: {0}	✅ Interface language: {0}
✅ Taqdimot tili: {0}	✅ Язык презентации: {0}	✅ Presentation language: {0}
✅ Taqdimot tili tanlandi: {0}	✅ Язык презентации выбран: {0}	✅ Presentation language selected: {0}
🌐 Taqdimot qaysi tilda tayyorlansin?	🌐 На каком языке подготовить презентацию?	🌐 Which language should the presentation use?
Mavzuni istalgan tilda yozishingiz mumkin.	Тему можно написать на любом языке.	You can write the topic in any language.
🌐 Istalgan til nomini yozing. Masalan: Italian yoki हिन्दी.	🌐 Введите название любого языка, например Italian или हिन्दी.	🌐 Enter any language name, e.g. Italian or हिन्दी.
Til nomini 1–40 harf bilan yozing. Masalan: /til Italian	Введите название языка из 1–40 букв. Например: /til Italian	Enter a language name of 1–40 letters. Example: /til Italian
Til nomini 1–40 harf bilan yozing yoki Asosiy menyuga qayting.	Введите название языка из 1–40 букв или вернитесь в главное меню.	Enter a language name of 1–40 letters or return to the main menu.
Pastdagi tillardan birini tanlang yoki Asosiy menyuga qayting.	Выберите язык ниже или вернитесь в главное меню.	Choose a language below or return to the main menu.
❌ Til nomi noto'g'ri.	❌ Недопустимое название языка.	❌ Invalid language name.
✅ Tanlandi: {0}	✅ Выбрано: {0}	✅ Selected: {0}
✅ Shablon tanlandi: {0}	✅ Шаблон выбран: {0}	✅ Template selected: {0}
🎨 Shablonni o'zgartirish	🎨 Изменить шаблон	🎨 Change template
🎨 Shablon	🎨 Шаблон	🎨 Template
Tasodifiy	Случайный	Random
tasodifiy	случайный	random
Tasodifiy (har safar boshqa)	Случайный (каждый раз новый)	Random (different each time)
🎲 Tasodifiy (har safar boshqa)	🎲 Случайный (каждый раз новый)	🎲 Random (different each time)
✅ 🎲 Tasodifiy (har safar boshqa)	✅ 🎲 Случайный (каждый раз новый)	✅ 🎲 Random (different each time)
🔍 Shablonlarni alohida ko'rish	🔍 Посмотреть шаблоны отдельно	🔍 View templates individually
✅ Tanlangan	✅ Выбран	✅ Selected
✅ Shuni tanlash	✅ Выбрать этот	✅ Select this
📋 Hammasi bir rasmda	📋 Все на одном изображении	📋 All in one image
🎨 Slayd shablonini tanlang. Rasmda har biri: chapda oddiy slayd, o'ngda titul.	🎨 Выберите шаблон. Слева обычный слайд, справа титульный.	🎨 Choose a template. Left: content slide; right: title slide.
Hozirgi tanlov: {0}	Текущий выбор: {0}	Current selection: {0}
Raqamni bosing yoki 🔍 tugmasi bilan birma-bir ko'ring 👇	Нажмите номер или 🔍 для просмотра по одному 👇	Tap a number or 🔍 to preview individually 👇
Tepada: oddiy slayd, pastda: titul slayd.	Сверху обычный слайд, снизу титульный.	Top: content slide; bottom: title slide.
🎨 Shablonlarni ko'rish va tanlash uchun pastdagi «🎨 Shablonlar» tugmasini bosing 👇	🎨 Нажмите «🎨 Шаблоны» внизу для просмотра и выбора 👇	🎨 Tap «🎨 Templates» below to browse and choose 👇
🎨 Shablon tanlash uchun pastdagi «🎨 Shablonlar» tugmasini bosing 👇	🎨 Нажмите «🎨 Шаблоны» внизу 👇	🎨 Tap «🎨 Templates» below 👇
❌ Tanlovni o'qib bo'lmadi. Shablonlar oynasini qayta oching.	❌ Не удалось прочитать выбор. Откройте шаблоны снова.	❌ Could not read the selection. Reopen Templates.
👥 Do'stingizni taklif qiling: har bir qo'shilgan do'st uchun +{0} bepul slayd.	👥 Приглашайте друзей: +{0} бесплатных презентаций за каждого нового друга.	👥 Invite friends: +{0} free presentations for each new friend.
Sizning havolangiz:	Ваша ссылка:	Your link:
📤 Do'stga yuborish	📤 Отправить другу	📤 Share with a friend
Slayd (taqdimot) tayyorlab beradigan bot 👇	Бот для создания презентаций 👇	Presentation maker bot 👇
cheksiz	безлимитно	unlimited
bugun {0}/{1}	сегодня {0}/{1}	today {0}/{1}
{0} ta	{0}	{0}
💳 Balans: {0} slayd	💳 Баланс: {0} презентаций	💳 Balance: {0} presentations
💳 Balans: {0} ta	💳 Баланс: {0}	💳 Balance: {0}
👥 Taklif qilgan do'stlaringiz: {0} ta	👥 Приглашено друзей: {0}	👥 Friends invited: {0}
📦 Fayl yuklash: {0}	📦 Загрузка файлов: {0}	📦 File uploads: {0}
🎨 Shablon: {0}	🎨 Шаблон: {0}	🎨 Template: {0}
🎉 Do'stingiz botga qo'shildi! Sizga +{0} bepul slayd berildi.	🎉 Ваш друг присоединился! Вам начислено +{0} презентаций.	🎉 Your friend joined! You received +{0} free presentations.
Hozir balansingiz: {0} ta.	Ваш баланс: {0}.	Your balance: {0}.
Salom! 👋	Привет! 👋	Hello! 👋
Qaytganingiz bilan! 👋	С возвращением! 👋	Welcome back! 👋
{0} Men mavzu bo'yicha tayyor taqdimot (slayd) yasab beraman.	{0} Я создаю презентации по вашей теме.	{0} I create presentations on your topic.
🎁 Sizga {0} ta bepul slayd berildi.	🎁 Вам начислено {0} бесплатных презентаций.	🎁 You received {0} free presentations.
📌 Boshlash uchun pastdagi «📊 Taqdimot yaratish» tugmasini bosing yoki mavzuni yozing.	📌 Нажмите «📊 Создать презентацию» или напишите тему.	📌 Tap «📊 Create presentation» or enter a topic.
Masalan: Menejment asoslari 12 ta slayd	Например: Основы менеджмента, 12 слайдов	Example: Management basics, 12 slides
✍️ Mavzu va slaydlar sonini yozib yuboring.	✍️ Напишите тему и количество слайдов.	✍️ Enter the topic and number of slides.
Masalan: <i>Menejment asoslari 12 ta slayd</i>	Например: <i>Основы менеджмента, 12 слайдов</i>	Example: <i>Management basics, 12 slides</i>
Keyin xohlasangiz Ism familiya va qo'shimcha ma'lumot kiritasiz, yoki ▶️ Davom etasiz.	Затем можно указать имя и дополнительные сведения или нажать ▶️ Продолжить.	Then add your name and extra details, or tap ▶️ Continue.
📝 <b>Taqdimot tayyor qilishga oz qoldi</b>	📝 <b>Презентация почти готова к созданию</b>	📝 <b>Almost ready to create your presentation</b>
📌 Mavzu: {0}	📌 Тема: {0}	📌 Topic: {0}
📄 Slaydlar: {0} ta	📄 Слайдов: {0}	📄 Slides: {0}
📄 Slaydlar: {0} bet	📄 Слайдов: {0}	📄 Slides: {0}
👤 Ism familiya: {0}	👤 Имя и фамилия: {0}	👤 Full name: {0}
ℹ️ Qo'shimcha ma'lumot: {0}	ℹ️ Дополнительные сведения: {0}	ℹ️ Extra details: {0}
🌐 Til: {0}	🌐 Язык: {0}	🌐 Language: {0}
Ma'lumotlarni kiritishingiz yoki ▶️ <b>Davom etish</b> tugmasini bosib, darhol boshlashingiz mumkin.	Укажите данные или нажмите ▶️ <b>Продолжить</b>, чтобы начать.	Enter details or tap ▶️ <b>Continue</b> to start now.
👤 Ism familiya	👤 Имя и фамилия	👤 Full name
📝 Qo'shimcha ma'lumotlar	📝 Дополнительные сведения	📝 Extra details
🚀 Boshlash	🚀 Начать	🚀 Start
▶️ Davom etish	▶️ Продолжить	▶️ Continue
❌ Bekor qilish	❌ Отмена	❌ Cancel
❌ Bekor qilindi.	❌ Отменено.	❌ Cancelled.
Bekor qilindi	Отменено	Cancelled
✅ So'rov qabul qilindi!	✅ Запрос принят!	✅ Request accepted!
⏳ Tayyorlanmoqda...	⏳ Подготовка...	⏳ Preparing...
⚙️ Tayyorlanmoqda...	⚙️ Подготовка...	⚙️ Preparing...
🔎 Mavzu tahlil qilinmoqda, matn yozilmoqda...	🔎 Анализ темы и подготовка текста...	🔎 Researching topic and writing content...
🖼 Mavzuga mos rasmlar qidirilmoqda...	🖼 Поиск изображений по теме...	🖼 Finding relevant images...
🎨 Slaydlar yig'ilmoqda...	🎨 Сборка слайдов...	🎨 Building slides...
📤 Fayl yuborilmoqda...	📤 Отправка файла...	📤 Sending file...
Eski faylning asl shablonini aniqlab bo'lmadi.	Не удалось определить исходный шаблон старого файла.	The original template of this older file could not be identified.
✅ Tayyor!	✅ Готово!	✅ Ready!
✅ Qayta yaratildi!	✅ Создано заново!	✅ Regenerated!
✅ O'zgartirildi!	✅ Изменено!	✅ Edited!
✏️ So'rov: {0}	✏️ Запрос: {0}	✏️ Request: {0}
💳 Qolgan balans: {0}	💳 Остаток: {0}	💳 Remaining balance: {0}
📚 Ma'lumot manbasi: Vikipediya	📚 Источник: Википедия	📚 Source: Wikipedia
✅ Taqdimot tayyor. Fayl yuborildi.	✅ Презентация готова. Файл отправлен.	✅ Presentation ready. File sent.
✅ Tahrir yakunlandi. Fayl yuborildi.	✅ Редактирование завершено. Файл отправлен.	✅ Editing complete. File sent.
❌ Tahrirlab bo'lmadi. Qayta urinib ko'ring.	❌ Не удалось отредактировать. Попробуйте снова.	❌ Could not edit. Try again.
❌ Tahrirni boshlab bo'lmadi. Qayta urinib ko'ring.	❌ Не удалось начать редактирование. Попробуйте снова.	❌ Could not start editing. Try again.
❌ Qayta yasab bo'lmadi. Birozdan keyin yana urinib ko'ring.	❌ Не удалось создать заново. Попробуйте позже.	❌ Regeneration failed. Try again later.
❌ Slayd tayyorlab bo'lmadi. Balansingiz qaytarildi, birozdan keyin qayta urinib ko'ring.	❌ Не удалось создать презентацию. Кредиты возвращены. Попробуйте позже.	❌ Presentation failed. Credits refunded. Try again later.
❌ Xatolik chiqdi, qayta urinib ko'ring.	❌ Произошла ошибка, попробуйте снова.	❌ An error occurred. Try again.
❌ Xatolik chiqdi, qayta urinib ko'ring. Balansingiz qaytarildi.	❌ Ошибка. Кредиты возвращены, попробуйте снова.	❌ Error. Credits refunded; try again.
⏳ Oldingi so'rovingiz hali tayyorlanmoqda.	⏳ Ваш предыдущий запрос ещё обрабатывается.	⏳ Your previous request is still processing.
⏳ Oldingi so'rovingiz hali tayyorlanmoqda. Tayyor bo'lgach yangisini yuboring.	⏳ Предыдущий запрос ещё обрабатывается. Дождитесь результата.	⏳ Your previous request is still processing. Wait for it to finish.
⏳ Navbat to'la, birozdan keyin qayta urinib ko'ring.	⏳ Очередь заполнена. Попробуйте позже.	⏳ The queue is full. Try again later.
😔 Hozir so'rovlar juda ko'p. Bir necha daqiqadan keyin qayta urinib ko'ring. (Balansingizdan yechilmadi.)	😔 Слишком много запросов. Попробуйте через несколько минут. (Кредиты не списаны.)	😔 Too many requests. Try again in a few minutes. (No credits charged.)
⏳ Navbatdasiz: {0}-o'rin. Taxminan {1}-{2} daqiqa kuting, o'zim yuboraman.	⏳ Вы в очереди: место {0}. Ожидание около {1}–{2} мин. Я отправлю файл.	⏳ Queue position: {0}. Approx. {1}–{2} minutes. I'll send the file.
😔 Bepul slaydlaringiz tugadi.	😔 Бесплатные презентации закончились.	😔 You're out of free presentations.
🔄 Qayta yasash	🔄 Создать заново	🔄 Regenerate
✏️ Tahrirlash	✏️ Редактировать	✏️ Edit
✏️ O'zgartirilmoqda...	✏️ Редактирование...	✏️ Editing...
Bu faylni tahrirlash imkoni tugagan.	Редактирование этого файла уже использовано.	This file's edit allowance has been used.
Bu faylni qayta yasash imkoni tugagan.	Повторное создание этого файла уже использовано.	This file's regeneration allowance has been used.
Har bir asl taqdimotni faqat bir marta qayta yasash mumkin.	Каждую исходную презентацию можно создать заново только один раз.	Each original presentation can be regenerated only once.
Bu taqdimot topilmadi.	Презентация не найдена.	Presentation not found.
Bu taqdimot topilmadi (30 kundan keyin o'chiriladi).	Презентация не найдена (удаляется через 30 дней).	Presentation not found (removed after 30 days).
✏️ Nimani o'zgartirmoqchisiz? Oddiy so'zlar bilan yozing.	✏️ Что хотите изменить? Напишите простыми словами.	✏️ What would you like to change? Describe it in plain language.
Masalan:	Например:	For example:
• 3-slaydni qisqartiring	• Сократите 3-й слайд	• Shorten slide 3
• Xulosani kuchaytiring	• Улучшите выводы	• Strengthen the conclusion
• Hamma matnni soddaroq qiling	• Упростите весь текст	• Simplify all the text
• Oxiriga «Tavsiyalar» slaydini qo'shing	• Добавьте в конце слайд «Рекомендации»	• Add a Recommendations slide at the end
Nimani o'zgartirish kerakligini batafsilroq yozing.	Подробнее опишите, что нужно изменить.	Describe what needs changing in more detail.
🎨 Dizayn	🎨 Дизайн	🎨 Design
📝 Matn	📝 Текст	📝 Text
⏳ Tezlik	⏳ Скорость	⏳ Speed
💳 Narx	💳 Цена	💳 Price
✍️ Boshqa	✍️ Другое	✍️ Other
❌ Yopish	❌ Закрыть	❌ Close
💬 Kechirasiz! Nimani to'g'rilashimiz kerak edi?	💬 Извините! Что нужно исправить?	💬 Sorry! What should we improve?
💬 Shikoyatingizni yozing. Keyingi matn shikoyat sifatida saqlanadi.	💬 Опишите проблему. Следующее сообщение будет сохранено как жалоба.	💬 Describe the issue. Your next message will be saved as feedback.
Taqdimot amallari:	Действия с презентацией:	Presentation actions:
Rahmat 🙏	Спасибо 🙏	Thank you 🙏
Fikringiz allaqachon qabul qilingan.	Ваш отзыв уже принят.	Your feedback has already been received.
Shikoyat yopildi.	Жалоба закрыта.	Feedback closed.
Shikoyatingizni matn shaklida yuboring yoki yoping.	Отправьте жалобу текстом или закройте её.	Send feedback as text or close it.
Avval ochiq shikoyatni yoping.	Сначала закройте открытую жалобу.	Close the open feedback first.
Avval ochiq shikoyatingizni yozing yoki yoping.	Сначала опишите или закройте открытую жалобу.	Complete or close the open feedback first.
Avval shikoyatingizni yozing yoki /cancel orqali yoping.	Сначала напишите жалобу или закройте её через /cancel.	Write your feedback first or close it with /cancel.
Shikoyatingizni 3–{0} belgi orasida yozing yoki /cancel orqali yoping.	Введите жалобу длиной 3–{0} символов или закройте через /cancel.	Enter 3–{0} characters of feedback or close with /cancel.
✅ Shikoyatingiz qabul qilindi. Fikringiz uchun rahmat!	✅ Жалоба принята. Спасибо за отзыв!	✅ Feedback received. Thank you!
Kechirasiz, dizayn kutganingizdek bo'lmabdi 🙏 Buni yaxshilaymiz. Hozircha boshqa shablonni sinab ko'rishingiz mumkin.	Извините, дизайн не оправдал ожиданий 🙏 Мы улучшим его. Можно попробовать другой шаблон.	Sorry the design didn't meet expectations 🙏 We'll improve it. Try a different template for now.
Kechirasiz, matn yetarlicha yaxshi chiqmabdi 🙏 Buni to'g'rilaymiz. Fikringiz uchun rahmat!	Извините, текст оказался недостаточно хорошим 🙏 Мы исправим это. Спасибо!	Sorry the text wasn't good enough 🙏 We'll work on it. Thank you!
Kechirasiz, kutdirib qo'ydik 🙏 Tezlikni yaxshilash ustida ishlaymiz.	Извините за ожидание 🙏 Работаем над скоростью.	Sorry for the wait 🙏 We're working on speed.
Fikringiz uchun rahmat 🙏 Narxni qulaylashtirish ustida ishlaymiz. Do'st taklif qilsangiz, bepul slayd olasiz.	Спасибо за отзыв 🙏 Мы работаем над доступностью. Приглашайте друзей и получайте бесплатные презентации.	Thanks for the feedback 🙏 We're working on affordability. Invite friends for free presentations.
Xatolik chiqdi, qayta urinib ko'ring.	Произошла ошибка, попробуйте снова.	An error occurred. Try again.
🎟 Promokodni yuboring (masalan: BAHOR).	🎟 Отправьте промокод (например BAHOR).	🎟 Send a promo code (e.g. BAHOR).
Bekor qilish: /cancel	Отмена: /cancel	Cancel: /cancel
🎉 Promokod qabul qilindi! Sizga +{0} bepul slayd berildi.	🎉 Промокод принят! Начислено +{0} презентаций.	🎉 Promo code accepted! You received +{0} free presentations.
❌ Juda ko'p noto'g'ri urinish. Bir soatdan keyin qayta urinib ko'ring.	❌ Слишком много неверных попыток. Попробуйте через час.	❌ Too many failed attempts. Try again in an hour.
❌ Bunday promokod topilmadi.	❌ Промокод не найден.	❌ Promo code not found.
❌ Bu promokod tugagan.	❌ Промокод исчерпан.	❌ This promo code has expired.
❌ Siz bu promokodni allaqachon ishlatgansiz.	❌ Вы уже использовали этот промокод.	❌ You've already used this promo code.
📦 Fayllarni ZIP qilish uchun avval fayllarni yuboring (kuniga {0} tagacha, {1} daqiqa saqlanadi). Keyin shu tugmani qayta bosing.	📦 Сначала отправьте файлы (до {0} в день, хранятся {1} мин.), затем снова нажмите кнопку.	📦 Send files first (up to {0} per day, stored for {1} minutes), then tap again.
🗑 Tozalash	🗑 Очистить	🗑 Clear
🗑 Yig'ilgan fayllar tozalandi.	🗑 Собранные файлы очищены.	🗑 Collected files cleared.
ZIP tayyorlanmoqda...	ZIP создаётся...	Creating ZIP...
Tozalandi	Очищено	Cleared
Hali hech qanday fayl yuborilmadi.	Файлы ещё не отправлены.	No files have been sent yet.
Fayllarni yuboring, keyin ZIP qiling.	Отправьте файлы и создайте ZIP.	Send files, then create a ZIP.
❌ Faylni yuborib bo'lmadi, qayta urinib ko'ring.	❌ Не удалось отправить файл, попробуйте снова.	❌ Could not send the file; try again.
📦 {0} ta fayl ZIP qilinmoqda...	📦 Создаётся ZIP из файлов: {0}...	📦 Creating ZIP with {0} files...
✅ {0} ta fayl ZIP qilindi	✅ Файлов в ZIP: {0}	✅ Zipped {0} files
✅ ZIP {0}/{1}: {2} ta fayl (hajm katta bo'lgani uchun qismlarga bo'lindi)	✅ ZIP {0}/{1}: {2} файлов (разделено из-за размера)	✅ ZIP {0}/{1}: {2} files (split due to size)
✅ ZIP tayyor. Fayllar yuborildi.	✅ ZIP готов. Файлы отправлены.	✅ ZIP ready. Files sent.
❌ ZIP qilib bo'lmadi, qayta urinib ko'ring.	❌ Не удалось создать ZIP, попробуйте снова.	❌ Could not create ZIP; try again.
✅ {0} ta fayl qo'shildi. Jami: {1} ta.	✅ Добавлено файлов: {0}. Всего: {1}.	✅ Added {0} files. Total: {1}.
📊 Limit: {0}	📊 Лимит: {0}	📊 Limit: {0}
Yana fayl yuboring yoki pastdagi tugma bilan ZIP qiling.	Отправьте ещё файлы или создайте ZIP кнопкой ниже.	Send more files or create ZIP using the button below.
⏱ Fayllar {0} daqiqadan keyin o'chiriladi.	⏱ Файлы удаляются через {0} мин.	⏱ Files are deleted after {0} minutes.
❌ {0} ta fayl juda katta (bitta fayl {1} MB dan oshmasligi kerak)	❌ Слишком больших файлов: {0} (макс. {1} МБ на файл)	❌ {0} files too large (max {1} MB each)
😔 {0} ta fayl qabul qilinmadi: bugungi limit ({1} ta) tugadi. Ertaga qayta urinib ko'ring.	😔 Не принято файлов: {0}. Дневной лимит ({1}) исчерпан. Попробуйте завтра.	😔 {0} files rejected: daily limit ({1}) reached. Try tomorrow.
📦 {0} ta fayl qabul qilinmadi: yig'ilgan hajm katta bo'ldi. Avval ZIP qilib oling yoki tozalang.	📦 Не принято файлов: {0}. Общий размер слишком велик. Создайте ZIP или очистите файлы.	📦 {0} files rejected: total size too large. ZIP or clear existing files first.
😔 {0} ta fayl qabul qilinmadi: hozir serverda joy yetarli emas. Birozdan keyin qayta urinib ko'ring.	😔 Не принято файлов: {0}. Недостаточно места на сервере. Попробуйте позже.	😔 {0} files rejected: server storage is full. Try later.
❌ {0} ta faylni yuklab bo'lmadi	❌ Не удалось загрузить файлов: {0}	❌ Could not download {0} files
📢 Rasmiy kanal	📢 Официальный канал	📢 Official channel
eTaqdimot yangiliklari va e'lonlari rasmiy kanalimizda.	Новости и объявления eTaqdimot в нашем официальном канале.	eTaqdimot news and announcements are on our official channel.
📢 Hozircha yangilik yo'q.	📢 Пока новостей нет.	📢 No news yet.
📄 Mana shunday dizayndagi taqdimotlar tayyorlayman.	📄 Вот примеры дизайнов презентаций.	📄 Here are examples of presentation designs.
Mavzuni yozing, masalan: «Yaponiya tarixi 10 ta slayd».	Напишите тему, например «История Японии, 10 слайдов».	Enter a topic, e.g. «History of Japan, 10 slides».
Mavzuni yozing, masalan: Menejment asoslari 10 ta slayd	Введите тему, например: Основы менеджмента, 10 слайдов	Enter a topic, e.g. Management basics, 10 slides
Noma'lum buyruq. Yordam: /help	Неизвестная команда. Помощь: /help	Unknown command. Help: /help
Bu oyna eskirgan. Oxirgi taqdimot oynasidan foydalaning.	Это окно устарело. Используйте последнее окно презентации.	This window is outdated. Use the latest presentation panel.
Bu oyna eskirgan. Mavzuni qaytadan yuboring.	Это окно устарело. Отправьте тему снова.	This window is outdated. Send the topic again.
🛠 Bot hozir yangilanmoqda va sinovdan o'tmoqda. Tez orada hammaga ochiladi, biroz kuting!	🛠 Бот обновляется и тестируется. Скоро снова будет доступен!	🛠 The bot is being updated and tested. It will reopen soon!
Bot hozir yangilanmoqda, birozdan keyin urinib ko'ring	Бот обновляется, попробуйте позже	The bot is being updated; try again later
🎁 Sizga +{0} bepul slayd berildi!	🎁 Вам начислено +{0} бесплатных презентаций!	🎁 You received +{0} free presentations!
📢 Yangilik:	📢 Новость:	📢 News:
👤 Ism familiyangizni yozing (masalan: Ali Valiyev).	👤 Напишите имя и фамилию (например, Али Валиев).	👤 Enter your full name (e.g. Ali Valiyev).
U titul slaydda «Tayyorladi: ...» bo'lib chiqadi.	Это имя появится на титульном слайде.	This name will appear on the title slide.
📝 Qo'shimcha ma'lumot yozing (masalan: TATU, 305-guruh, o'qituvchi: Karimov A.).	📝 Укажите дополнительные сведения (например, учебное заведение, группу, преподавателя).	📝 Add extra details (e.g. institution, group, instructor).
U titul slaydda ham ko'rinadi va slayd mazmuniga ko'rsatma bo'ladi.	Они появятся на титульном слайде и помогут сформировать содержание.	These appear on the title slide and guide the content.
Pastdagi tugmalardan birini tanlang yoki /cancel bosing.	Выберите кнопку ниже или нажмите /cancel.	Choose a button below or use /cancel.
📥 PDF formatda olish	📥 Получить PDF	📥 Get PDF
✅ PDF tayyor!	✅ PDF готов!	✅ PDF ready!
PDF tayyorlanmoqda...	Подготовка PDF...	Preparing PDF...
PDF hozir tayyorlanmadi. PowerPoint faylingiz yuborildi.	Не удалось подготовить PDF. Файл PowerPoint отправлен.	PDF could not be prepared. Your PowerPoint file was sent.
PDF konvertori hozir mavjud emas. PowerPoint faylingiz saqlangan.	Конвертер PDF недоступен. Ваш PowerPoint сохранён.	PDF converter unavailable. Your PowerPoint is saved.
PDF tayyorlab bo'lmadi. Birozdan keyin qayta urinib ko'ring.	Не удалось подготовить PDF. Попробуйте позже.	PDF could not be prepared. Try again later.
PDF navbati band. Birozdan keyin qayta urinib ko'ring.	Очередь PDF занята. Попробуйте позже.	PDF queue busy. Try again later.
Bu eski fayl PDF uchun saqlanmagan. Yangi taqdimot yarating.	Этот старый файл недоступен для PDF. Создайте новую презентацию.	This older file is unavailable for PDF. Create a new presentation.
Bu fayl mavjud emas.	Этот файл недоступен.	This file is unavailable.
✅ Fayl formati: {0}	✅ Формат файла: {0}	✅ File format: {0}
Ikkalasi ham	Оба формата	Both
ZIP navbati band. Birozdan keyin qayta urinib ko'ring.	Очередь ZIP занята. Попробуйте позже.	ZIP queue busy. Try again later.
📄 Bugungi 5 ta yangi PDF limiti tugadi. Ertaga qayta urinib ko'ring.	📄 Дневной лимит 5 новых PDF исчерпан. Попробуйте завтра.	📄 Your daily limit of 5 new PDFs is reached. Try tomorrow.
PowerPoint faylingiz yuborildi.	Файл PowerPoint отправлен.	Your PowerPoint file was sent.
"""
EXACT = {}
PATTERNS = []
for row in _ROWS.strip().splitlines():
    key, ru, en = row.split("\t")
    trans = {"ru":ru,"en":en}
    if key == "{0} ta":
        PATTERNS.append((re.compile(r"^(\d+) ta$"),trans))
        continue
    if "{" not in key:
        EXACT[key] = trans
        continue
    # Full match, with at least a literal prefix/suffix; user inputs captured untouched.
    parts=[]
    for literal, field, spec, conversion in string.Formatter().parse(key):
        parts.append(re.escape(literal))
        if field is not None:
            parts.append("(.+?)")
    PATTERNS.append((re.compile("^"+"".join(parts)+"$"),trans))
PATTERNS.sort(key=lambda item:len(item[0].pattern), reverse=True)


def line(text, lang):
    if lang == "uz" or not isinstance(text,str):
        return text
    if text in EXACT:
        return EXACT[text].get(lang,text)
    if text.endswith(" ✅") and text[:-2] in EXACT:
        return EXACT[text[:-2]].get(lang,text[:-2])+" ✅"
    for rx,trans in PATTERNS:
        m=rx.fullmatch(text)
        if m:
            args=m.groups()
            # A few nested counters carry Uzbek quantity markers, not user content.
            return trans.get(lang,text).format(*args)
    return text


def text(value, lang):
    if lang not in ("ru","en") or not isinstance(value,str):
        return value
    return "\n".join(line(v,lang) for v in value.split("\n"))


def canonical(value):
    """Recognize old or localized reply-keyboard labels without touching topics."""
    for original, translated in EXACT.items():
        if original in MENU_LABELS and value in translated.values():
            return original
    return value


MENU_LABELS = frozenset(("📚 O‘quv materiallari","📊 Taqdimot yaratish","🎨 Shablonlar","🌐 Til","💳 Balans",
                         "👥 Do'st taklif qilish","🎟 Promokod","📦 ZIP qilish","📢 Yangiliklar",
                         "ℹ️ Yordam","⚙️ Sozlamalar","↩️ Asosiy menyu","🌐 Boshqa til"))

HELP = {
"ru":"ℹ️ <b>Помощь</b>\n\n📊 Напишите тему и число слайдов (например, «Основы менеджмента, 12 слайдов»). Укажите имя, дополнительные сведения, дизайн и язык, затем нажмите «Продолжить».\n\n📚 Учебные материалы — конспекты, рефераты, тесты и другие документы.\n🎨 Шаблоны — выбор дизайна.\n💳 Баланс — кредиты, приглашения и промокод.\n📦 ZIP — отправьте файлы и объедините их.\n📢 Новости — официальный канал.\n⚙️ Настройки — язык интерфейса и презентаций.\n\nОтмена: /cancel",
"en":"ℹ️ <b>Help</b>\n\n📊 Enter a topic and slide count (e.g. Management basics, 12 slides). Add your name, extra details, design and language, then tap Continue.\n\n📚 Study materials — notes, reports, quizzes and other documents.\n🎨 Templates — choose a design.\n💳 Balance — credits, referrals and promo codes.\n📦 ZIP — upload files and combine them.\n📢 News — official channel.\n⚙️ Settings — interface and presentation language.\n\nCancel: /cancel",
}
