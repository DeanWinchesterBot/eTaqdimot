# eTaqdimot

Telegram bot orqali mavzu bo‘yicha avtomatik PPTX taqdimot yaratadi.

## Talablar

- Python 3.11 yoki yangiroq
- Telegram bot tokeni
- Kamida bitta AI API kaliti (`GEMINI_API_KEY` tavsiya qilinadi)

## O‘rnatish

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python start.py
```

`.env` faylini localish uchun `set -a; source .env; set +a` ishlatish mumkin.

## Hosting

`Procfile` quyidagini ishga tushiradi:

```text
worker: python start.py
```

## Environment

`.env.example` ichidagi barcha muhim o‘zgaruvchilarni to‘ldiring.

## Xavfsizlik

- API kalitlarini repoga commit qilmang.
- Persistend SQLite ma’lumotlari uchun hostingda `/data` volume ulang.
- `ADMIN_IDS` ichiga faqat ishonchli Telegram ID larni vergul bilan yozing.

## Ishga tushirish tekshiruvi

```bash
python -m compileall app.py start.py
```
