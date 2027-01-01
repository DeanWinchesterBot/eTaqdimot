"""Persistent account operations. Uses the application's shared SQLite connection and lock."""
from datetime import datetime, timezone, timedelta
import time

NEW_YEAR_START = datetime(2026, 12, 31, tzinfo=timezone(timedelta(hours=5))).timestamp()
NEW_YEAR_END = datetime(2027, 1, 3, tzinfo=timezone(timedelta(hours=5))).timestamp()
USER_COLS = "id, username, credits, invited_count, created_at, blocked"


def new_year_bonus(uid, admin_ids, now=None):
    now = time.time() if now is None else now
    return 2 if uid not in admin_ids and NEW_YEAR_START <= now < NEW_YEAR_END else 0


class Store:
    """All operations share the caller's database lock, including registration and credit changes."""

    def __init__(self, database, lock, admin_ids):
        self.database = database
        self.lock = lock
        self.admin_ids = admin_ids

    def register(self, uid, username, ref=None, *, free_start, signup_bonus, referral_bonus, referral_max):
        with self.lock:
            db = self.database()
            with db:
                row = db.execute("SELECT username, blocked FROM users WHERE id=?", (uid,)).fetchone()
                if row:
                    if (row[0] or "") != (username or ""):
                        db.execute("UPDATE users SET username=? WHERE id=?", (username or "", uid))
                    if row[1]:
                        db.execute("UPDATE users SET blocked=0 WHERE id=?", (uid,))
                    return False, None, 0
                inviter, inviter_count = None, 0
                if ref and ref != uid:
                    r = db.execute("SELECT invited_count FROM users WHERE id=?", (ref,)).fetchone()
                    if r:
                        inviter, inviter_count = ref, r[0]
                granted = free_start + signup_bonus(uid)
                db.execute(
                    "INSERT INTO users (id, username, credits, invited_by, created_at) VALUES (?,?,?,?,datetime('now'))",
                    (uid, username or "", granted, inviter),
                )
                # Persist the first-language choice in the same transaction as signup.
                # Existing accounts are not opted into onboarding retroactively.
                if uid not in self.admin_ids:
                    db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                               (f"welcome_pending:{uid}", str(granted)))
                rewarded = None
                if inviter:
                    if referral_max <= 0 or inviter_count < referral_max:
                        db.execute(
                            "UPDATE users SET credits=credits+?, invited_count=invited_count+1 WHERE id=?",
                            (referral_bonus, inviter),
                        )
                        rewarded = inviter
                    else:
                        db.execute("UPDATE users SET invited_count=invited_count+1 WHERE id=?", (inviter,))
                return True, rewarded, granted

    def pending_language(self, uid):
        if uid in self.admin_ids:
            return None
        with self.lock:
            row = self.database().execute("SELECT value FROM settings WHERE key=?", (f"welcome_pending:{uid}",)).fetchone()
            return int(row[0]) if row and str(row[0]).isdigit() else None

    def choose_first_language(self, uid, code):
        """Claim onboarding exactly once, atomically saving both language settings."""
        if uid in self.admin_ids or code not in ("uz", "ru", "en"):
            return None
        with self.lock:
            db = self.database()
            with db:
                row = db.execute("SELECT value FROM settings WHERE key=?", (f"welcome_pending:{uid}",)).fetchone()
                if not row or not str(row[0]).isdigit():
                    return None
                db.executemany("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                               [(f"ui_lang:{uid}", code),(f"lang:{uid}", code)])
                db.execute("DELETE FROM settings WHERE key=?", (f"welcome_pending:{uid}",))
                return int(row[0])

    def get_credits(self, uid):
        with self.lock:
            row = self.database().execute("SELECT credits FROM users WHERE id=?", (uid,)).fetchone()
            return row[0] if row else 0

    def get_template(self, uid):
        with self.lock:
            row = self.database().execute("SELECT template FROM users WHERE id=?", (uid,)).fetchone()
            return row[0] if row and row[0] else 0

    def set_template(self, uid, n):
        with self.lock:
            db = self.database()
            with db:
                db.execute("UPDATE users SET template=? WHERE id=?", (n, uid))

    def get_invited_count(self, uid):
        with self.lock:
            row = self.database().execute("SELECT invited_count FROM users WHERE id=?", (uid,)).fetchone()
            return row[0] if row else 0

    def try_consume(self, uid):
        if uid in self.admin_ids:
            return True
        with self.lock:
            db = self.database()
            with db:
                cur = db.execute("UPDATE users SET credits=credits-1 WHERE id=? AND credits>0", (uid,))
                return cur.rowcount == 1

    def refund(self, uid):
        if uid in self.admin_ids:
            return
        with self.lock:
            db = self.database()
            with db:
                db.execute("UPDATE users SET credits=credits+1 WHERE id=?", (uid,))

    def add_credits(self, uid, n):
        with self.lock:
            db = self.database()
            with db:
                db.execute("UPDATE users SET credits=MAX(0,credits+?) WHERE id=?", (n, uid))
                row = db.execute("SELECT credits FROM users WHERE id=?", (uid,)).fetchone()
                return row[0] if row else 0

    def find_user(self, arg):
        arg = (arg or "").strip()
        with self.lock:
            db = self.database()
            if arg.lstrip("-").isdigit():
                return db.execute(f"SELECT {USER_COLS} FROM users WHERE id=?", (int(arg),)).fetchone()
            name = arg.lstrip("@").lower()
            if not name:
                return None
            return db.execute(f"SELECT {USER_COLS} FROM users WHERE lower(username)=?", (name,)).fetchone()

    def list_user_ids(self):
        excluded = tuple(sorted(self.admin_ids | {0}))
        marks = ",".join("?" for _ in excluded)
        with self.lock:
            return [row[0] for row in self.database().execute(
                f"SELECT id FROM users WHERE blocked=0 AND id NOT IN ({marks})", excluded).fetchall()]

    def mark_blocked(self, uid):
        with self.lock:
            db = self.database()
            with db:
                db.execute("UPDATE users SET blocked=1, blocked_at=COALESCE(blocked_at,datetime('now')) WHERE id=?", (uid,))

    def is_banned(self, uid):
        if uid in self.admin_ids:
            return False
        with self.lock:
            return self.database().execute("SELECT 1 FROM banned WHERE uid=?", (uid,)).fetchone() is not None

    def set_ban(self, uid, flag):
        with self.lock:
            db = self.database()
            with db:
                if flag:
                    db.execute("INSERT OR IGNORE INTO banned(uid) VALUES (?)", (uid,))
                else:
                    db.execute("DELETE FROM banned WHERE uid=?", (uid,))
