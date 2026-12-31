import sqlite3
import threading
import unittest
from types import SimpleNamespace as NS
from etaqdimot import announcements as a
from etaqdimot import database

class Bot:
    def __init__(self):
        self.posts = []
        self.messages = []
        self.permission = True
        self.error = False
    def get_chat(self, target):
        return NS(id=-100123, type="channel", username="eTaqdimot")
    def get_me(self):
        return NS(id=123)
    def get_chat_member(self, cid, uid):
        return NS(status="administrator", can_post_messages=self.permission)
    def send_message(self, target, body, **kwargs):
        self.messages.append((target, body))
        if target == -100123:
            self.posts.append(("text", body))
            if self.error:
                raise TimeoutError()
        return NS(message_id=42)
    def send_photo(self, target, media, caption=""):
        if target == -100123:
            self.posts.append(("photo", media, caption))
        return NS(message_id=43)
    def send_video(self, target, media, caption=""):
        if target == -100123:
            self.posts.append(("video", media, caption))
        return NS(message_id=44)
    def answer_callback_query(self, *args):
        pass

class TestAnnouncements(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        database.ensure_schema(self.db)
        self.store = a.Store(lambda:self.db, threading.Lock())
        self.bot = Bot()
        self.panel = a.Panel(self.bot, NS(), {7,8}, self.store, "@eTaqdimot", lambda *args:None, lambda x:x)
    def tearDown(self):
        self.db.close()
    def create(self, **kw):
        return self.store.create(7, "@eTaqdimot", **({"kind":"text", "body":"Yangilik"} | kw))
    def test_migration_and_release_dedup(self):
        self.db.execute("INSERT INTO users(id,credits) VALUES(7,12)")
        self.db.commit()
        self.assertIsNotNone(self.create(release="v1"))
        database.ensure_schema(self.db)
        self.assertEqual(self.db.execute("SELECT credits FROM users WHERE id=7").fetchone()[0],12)
        self.assertIsNone(self.create(release="v1"))
        self.assertEqual(len(self.store.recent(7)),1)
        self.assertFalse(self.bot.posts)
    def test_approval_once_threaded(self):
        p=self.create()
        threads=[threading.Thread(target=self.panel.publish,args=(7,p)) for _ in range(10)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(self.bot.posts,[("text","Yangilik")])
        self.assertEqual(self.store.get(7,p["id"])["status"],"published")
    def test_edit_stale_and_cancel(self):
        p=self.create()
        q=self.store.revise(7,p["id"],"Yangi")
        self.assertIsNone(self.store.revise(7,p["id"],"Eskirgan",p["rev"]))
        self.panel.publish(7,p)
        self.assertFalse(self.bot.posts)
        self.assertTrue(self.store.transition(7,q["id"],q["rev"],"pending","cancelled"))
        self.panel.publish(7,q)
        self.assertFalse(self.bot.posts)
    def test_foreign_admin_and_user(self):
        p=self.create()
        self.assertIsNone(self.store.get(8,p["id"]))
        for uid, chat_type in [(8,"private"),(9,"private"),(7,"group")]:
            self.panel.callback(NS(id=1,from_user=NS(id=uid),message=NS(chat=NS(type=chat_type,id=uid)),
                                   data=f"cp:yes:{p['id']}:{p['rev']}"))
        self.assertFalse(self.bot.posts)
    def test_photo_video(self):
        for kind in ("photo","video"):
            p=self.create(kind=kind,media="file_id")
            self.panel.publish(7,p)
            self.assertEqual(self.bot.posts[-1],(kind,"file_id","Yangilik"))
    def test_permission(self):
        self.bot.permission=False
        p=self.create()
        self.panel.publish(7,p)
        self.assertFalse(self.bot.posts)
        self.assertEqual(self.store.get(7,p["id"])["status"],"pending")
    def test_uncertain_no_retry(self):
        self.bot.error=True
        p=self.create()
        self.panel.publish(7,p)
        self.panel.publish(7,p)
        self.assertEqual(len(self.bot.posts),1)
        self.assertEqual(self.store.get(7,p["id"])["status"],"unknown")
    def test_recovery(self):
        p=self.create()
        self.store.transition(7,p["id"],p["rev"],"pending","sending")
        self.store.recover()
        self.assertEqual(self.store.get(7,p["id"])["status"],"unknown")
    def test_validation(self):
        self.assertEqual(a.channel_name("@eTaqdimot"),"@eTaqdimot")
        self.assertFalse(a.channel_name("https://t.me/eTaqdimot"))
        with self.assertRaises(ValueError): self.create(body="")
        with self.assertRaises(ValueError): self.create(kind="photo",body="😀"*500,media="file")
        with self.assertRaises(ValueError): self.create(kind="video")
    def test_channel_change(self):
        p=self.create()
        self.panel.channel="@AnotherChannel"
        self.panel.publish(7,p)
        self.assertFalse(self.bot.posts)

if __name__ == "__main__":
    unittest.main()
