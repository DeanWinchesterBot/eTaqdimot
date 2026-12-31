"""Admin-only channel announcements; durable approval and at-most-once send attempts."""
import re
import uuid
import threading

DEFAULT_CHANNEL = "@eTaqdimot"


def channel_name(value):
    value = (value or "").strip()
    return value if re.fullmatch(r"@[A-Za-z][A-Za-z0-9_]{4,31}", value) else ""


def validate_body(kind, body):
    body = (body or "").strip()
    if kind not in ("text", "photo", "video"):
        raise ValueError("Faqat matn, rasm yoki video.")
    limit = 4000 if kind == "text" else 950
    # Conservative UTF-16 limits, including emoji.
    if len(body.encode("utf-16-le")) // 2 > limit or (kind == "text" and not body):
        raise ValueError(f"Matn uzunligi 1–{limit} belgidan oshmasin." if kind == "text" else f"Izoh {limit} belgidan oshmasin.")
    return body


def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS channel_posts (
        id TEXT PRIMARY KEY, uid INTEGER NOT NULL, channel TEXT NOT NULL,
        kind TEXT NOT NULL, body TEXT NOT NULL, media TEXT NOT NULL DEFAULT '',
        rev INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'pending',
        release TEXT UNIQUE, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, message_id INTEGER
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_channel_posts_uid ON channel_posts(uid, created)")
    db.commit()


class Store:
    def __init__(self, database, lock):
        self.database, self.lock = database, lock

    @staticmethod
    def record(row):
        if not row:
            return None
        return dict(zip(("id", "uid", "channel", "kind", "body", "media", "rev", "status",
                         "release", "created", "updated", "message_id"), row))

    def create(self, uid, channel, kind, body, media="", release=None):
        if not channel_name(channel):
            raise ValueError("Kanal sozlanmagan.")
        body = validate_body(kind, body)
        if kind != "text" and not media:
            raise ValueError("Media fayli topilmadi.")
        pid = uuid.uuid4().hex
        with self.lock:
            db = self.database()
            cur = db.execute("INSERT OR IGNORE INTO channel_posts "
                             "(id,uid,channel,kind,body,media,release) VALUES (?,?,?,?,?,?,?)",
                             (pid, uid, channel, kind, body, media, release))
            db.commit()
        return self.get(uid, pid) if cur.rowcount else None

    def get(self, uid, pid):
        with self.lock:
            return self.record(self.database().execute(
                "SELECT * FROM channel_posts WHERE id=? AND uid=?", (pid, uid)).fetchone())

    def recent(self, uid, limit=10):
        with self.lock:
            return [self.record(r) for r in self.database().execute(
                "SELECT * FROM channel_posts WHERE uid=? ORDER BY created DESC, rowid DESC LIMIT ?", (uid, limit))]

    def revise(self, uid, pid, body, expected_rev=None):
        old = self.get(uid, pid)
        if not old or old["status"] != "pending" or (expected_rev is not None and old["rev"] != expected_rev):
            return None
        body = validate_body(old["kind"], body)
        with self.lock:
            db = self.database()
            cur = db.execute("UPDATE channel_posts SET body=?,rev=rev+1,updated=CURRENT_TIMESTAMP "
                             "WHERE id=? AND uid=? AND status='pending' AND rev=?",
                             (body, pid, uid, old["rev"]))
            db.commit()
        return self.get(uid, pid) if cur.rowcount else None

    def transition(self, uid, pid, rev, before, after, message_id=None):
        with self.lock:
            db = self.database()
            cur = db.execute("UPDATE channel_posts SET status=?, message_id=?,updated=CURRENT_TIMESTAMP "
                             "WHERE id=? AND uid=? AND rev=? AND status=?",
                             (after, message_id, pid, uid, rev, before))
            db.commit()
            return cur.rowcount == 1

    def recover(self):
        # Process interrupted after claim: do not retry a potentially delivered post.
        with self.lock:
            db = self.database()
            db.execute("UPDATE channel_posts SET status='unknown',updated=CURRENT_TIMESTAMP WHERE status='sending'")
            db.commit()


class Panel:
    def __init__(self, bot, tg, admins, store, channel, logger, ai):
        self.bot, self.tg, self.admins, self.store = bot, tg, admins, store
        self.channel, self.logger, self.ai = channel, logger, ai
        self.ai_lock = threading.Lock()

    def authorized(self, message):
        return bool(message and getattr(message.chat, "type", None) == "private"
                    and getattr(getattr(message, "from_user", None), "id", None) in self.admins)

    def keyboard(self, rows):
        kb = self.tg.InlineKeyboardMarkup()
        for row in rows:
            kb.row(*(self.tg.InlineKeyboardButton(label, callback_data=data) for label, data in row))
        return kb

    def show(self, uid):
        self.bot.send_message(uid, f"📢 Kanal e'lonlari — {self.channel or 'sozlanmagan'}\n\n"
                              "Matn yozish: /post matn\nAI yordamida: /postai yangilik tafsilotlari\n"
                              "Rasm/video uchun: faylga reply qilib /post yozing.\n"
                              "Bot ichidagi eski yangilik: /setnews matn\n\n"
                              "Faqat tasdiqlaganingizdan keyin kanalga chiqadi.",
                              reply_markup=self.keyboard([[("📋 E'lonlar tarixi", "cp:history"),
                                                           ("🔌 Kanalni tekshirish", "cp:check")]]))

    def send(self, target, post):
        if post["kind"] == "photo":
            return self.bot.send_photo(target, post["media"], caption=post["body"])
        if post["kind"] == "video":
            return self.bot.send_video(target, post["media"], caption=post["body"])
        return self.bot.send_message(target, post["body"], disable_web_page_preview=True)

    def preview(self, uid, post):
        if not post or post["status"] != "pending":
            self.bot.send_message(uid, "Qoralama mavjud emas yoki yopilgan.")
            return
        self.bot.send_message(uid, f"👁 Oldindan ko'rish — {post['channel']} (kanalga yuborilmagan)")
        self.send(uid, post)
        key = f"{post['id']}:{post['rev']}"
        self.bot.send_message(uid, "E'lonni tasdiqlaysizmi?", reply_markup=self.keyboard([
            [("✅ Kanalga yuborish", f"cp:yes:{key}"), ("✏️ Tahrirlash", f"cp:edit:{key}")],
            [("❌ Bekor qilish", f"cp:no:{key}")]]))

    def check(self):
        if not self.channel:
            raise ValueError("Kanal sozlanmagan.")
        chat = self.bot.get_chat(self.channel)
        if chat.type != "channel" or not getattr(chat, "username", None) or "@" + chat.username.lower() != self.channel.lower():
            raise ValueError("Manzil kanalga mos emas.")
        member = self.bot.get_chat_member(chat.id, self.bot.get_me().id)
        if member.status != "creator" and not (member.status == "administrator" and getattr(member, "can_post_messages", False)):
            raise ValueError("Botda Post Messages huquqi yo'q.")
        return chat.id

    def publish(self, uid, post):
        if post["channel"] != self.channel:
            self.bot.send_message(uid, "Kanal sozlamasi o'zgargan. Yangi qoralama yarating.")
            return
        # Check rights before claiming. Actual destination pinned to numerical channel ID.
        try:
            target = self.check()
        except Exception as e:
            self.logger("Kanal tekshiruvi:", e)
            self.bot.send_message(uid, "❌ Kanalga ulanish yo'q. Botni admin qilib, Post Messages huquqini bering.")
            return
        p, rev = post["id"], post["rev"]
        if not self.store.transition(uid, p, rev, "pending", "sending"):
            self.bot.send_message(uid, "Bu tasdiqlash eskirgan yoki e'lon allaqachon yuborilgan.")
            return
        try:
            result = self.send(target, post)
            mid = result.message_id
            if not self.store.transition(uid, p, rev, "sending", "published", mid):
                raise RuntimeError("E'lon tarixini saqlab bo'lmadi")
        except Exception as e:
            self.logger("Kanalga yuborish:", e)
            self.store.transition(uid, p, rev, "sending", "unknown")
            self.bot.send_message(uid, "⚠️ Yuborish natijasi noaniq. Kanalni tekshiring; avtomatik qayta yuborilmaydi.")
            return
        self.bot.send_message(uid, f"✅ E'lon joylandi: https://t.me/{self.channel[1:]}/{mid}")

    def history(self, uid):
        status = {"pending": "Qoralama", "sending": "Yuborilmoqda", "published": "Joylangan",
                  "cancelled": "Bekor qilingan", "unknown": "Natija noaniq"}
        rows = self.store.recent(uid)
        if not rows:
            self.bot.send_message(uid, "Hali e'lonlar yo'q.")
        for p in rows:
            buttons = [[("👁 Qoralamani ochish", f"cp:view:{p['id']}:{p['rev']}")]] if p["status"] == "pending" else []
            link = f"\nhttps://t.me/{p['channel'][1:]}/{p['message_id']}" if p["message_id"] else ""
            self.bot.send_message(uid, f"{status.get(p['status'], p['status'])} · {p['created']} UTC\n"
                                  f"{p['body'][:200] or p['kind']}{link}",
                                  reply_markup=self.keyboard(buttons) if buttons else None)

    def create_from_message(self, message):
        uid = message.from_user.id
        parts = (message.text or "").split(maxsplit=1)
        body = parts[1].strip() if len(parts) > 1 else ""
        src = getattr(message, "reply_to_message", None)
        kind, media = "text", ""
        if src:
            if getattr(src, "photo", None):
                kind, media = "photo", src.photo[-1].file_id
            elif getattr(src, "video", None):
                kind, media = "video", src.video.file_id
            elif not getattr(src, "text", None):
                self.bot.send_message(uid, "Faqat matn, rasm yoki video xabaridan e'lon yarating.")
                return
            body = body or getattr(src, "caption", None) or getattr(src, "text", None) or ""
        try:
            self.preview(uid, self.store.create(uid, self.channel, kind, body, media))
        except ValueError as e:
            self.bot.send_message(uid, str(e) + "\n/post matn yoki rasm/video xabariga reply qilib /post")

    def ai_draft(self, uid, facts):
        if not facts or len(facts) > 2000:
            self.bot.send_message(uid, "Foydalanish: /postai yangilik tafsilotlari (2000 belgigacha).")
            return
        if not self.ai_lock.acquire(blocking=False):
            self.bot.send_message(uid, "AI qoralama tayyorlamoqda. Biroz kuting.")
            return
        def work():
            try:
                draft = self.ai(facts)
                self.preview(uid, self.store.create(uid, self.channel, "text", draft))
            except Exception as e:
                self.logger("AI e'lon:", e)
                self.bot.send_message(uid, "AI hozir javob bermadi. /post matn orqali qo'lda yarating.")
            finally:
                self.ai_lock.release()
        try:
            threading.Thread(target=work, daemon=True).start()
        except Exception:
            self.ai_lock.release()
            raise

    def callback(self, call):
        msg = getattr(call, "message", None)
        uid = getattr(getattr(call, "from_user", None), "id", None)
        if uid not in self.admins or not msg or getattr(msg.chat, "type", None) != "private" or msg.chat.id != uid:
            self.bot.answer_callback_query(call.id, "Ruxsat yo'q.")
            return
        self.bot.answer_callback_query(call.id)
        parts = call.data.split(":")
        if parts == ["cp", "history"]:
            return self.history(uid)
        if parts == ["cp", "check"]:
            try:
                self.check()
                self.bot.send_message(uid, f"✅ {self.channel}: bot post joylash huquqiga ega.")
            except Exception as e:
                self.logger("Kanal tekshiruvi:", e)
                self.bot.send_message(uid, "❌ Bot kanalga post joylay olmaydi. Admin huquqini tekshiring.")
            return
        if len(parts) != 4 or not parts[3].isdigit():
            return
        _, action, pid, rev = parts
        post = self.store.get(uid, pid)
        if not post or post["rev"] != int(rev) or post["status"] != "pending":
            self.bot.send_message(uid, "Bu tugma eskirgan. /channel orqali tarixni oching.")
            return
        if action == "view":
            self.preview(uid, post)
        elif action == "edit":
            self.bot.send_message(uid, f"✏️ E'lonni tahrirlash: {pid}:{rev}\nYangi matnni shu xabarga javob qilib yozing.",
                                  reply_markup=self.tg.ForceReply(selective=True))
        elif action == "no":
            if self.store.transition(uid, pid, int(rev), "pending", "cancelled"):
                self.bot.send_message(uid, "❌ E'lon bekor qilindi.")
        elif action == "yes":
            self.publish(uid, post)

    def register(self):
        @self.bot.message_handler(commands=["channel"])
        def channel_cmd(msg):
            if self.authorized(msg):
                self.show(msg.from_user.id)

        @self.bot.message_handler(commands=["post"])
        def post_cmd(msg):
            if self.authorized(msg):
                self.create_from_message(msg)

        @self.bot.message_handler(commands=["postai"])
        def ai_cmd(msg):
            if self.authorized(msg):
                parts = (msg.text or "").split(maxsplit=1)
                self.ai_draft(msg.from_user.id, parts[1].strip() if len(parts) > 1 else "")

        def edit_reply_match(msg):
            src = getattr(msg, "reply_to_message", None)
            return bool(self.authorized(msg) and src and
                        getattr(getattr(src, "from_user", None), "is_bot", False) and
                        re.match(r"^✏️ E'lonni tahrirlash: [a-f0-9]{32}:\d+\n", getattr(src, "text", "") or ""))

        @self.bot.message_handler(content_types=["text"], func=edit_reply_match)
        def edit_reply(msg):
            match = re.match(r"^✏️ E'lonni tahrirlash: ([a-f0-9]{32}):(\d+)\n", msg.reply_to_message.text)
            pid, rev = match.groups()
            old = self.store.get(msg.from_user.id, pid)
            if not old or old["rev"] != int(rev):
                self.bot.send_message(msg.chat.id, "Tahrirlash oynasi eskirgan. /channel orqali qayta oching.")
                return
            try:
                self.preview(msg.from_user.id, self.store.revise(msg.from_user.id, pid, msg.text, int(rev)))
            except ValueError as e:
                self.bot.send_message(msg.chat.id, str(e))

        @self.bot.message_handler(commands=["postedit"])
        def edit_cmd(msg):
            if not self.authorized(msg):
                return
            parts = (msg.text or "").split(maxsplit=2)
            if len(parts) < 3:
                self.bot.send_message(msg.chat.id, "/postedit ID yangi matn")
                return
            try:
                self.preview(msg.from_user.id, self.store.revise(msg.from_user.id, parts[1], parts[2]))
            except ValueError as e:
                self.bot.send_message(msg.chat.id, str(e))

        @self.bot.callback_query_handler(func=lambda c: (c.data or "").startswith("cp:"))
        def cb(call):
            self.callback(call)
