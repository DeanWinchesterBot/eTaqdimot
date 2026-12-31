"""SQLite schema and backwards-compatible migrations."""
import sqlite3
from . import announcements, survey

def ensure_schema(db):
    """Jadval va ustunlarni yaratadi/to'ldiradi. Eski (zaxiradan tiklangan) bazani ham yangi tuzilishga keltiradi."""
    db.execute(
        "CREATE TABLE IF NOT EXISTS users ("
        "id INTEGER PRIMARY KEY, username TEXT, credits INTEGER NOT NULL DEFAULT 0, "
        "invited_by INTEGER, invited_count INTEGER NOT NULL DEFAULT 0, created_at TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS file_quota ("
        "uid INTEGER NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (uid, day))"
    )
    db.execute("CREATE TABLE IF NOT EXISTS security_daily (day TEXT NOT NULL,event TEXT NOT NULL,n INTEGER NOT NULL,PRIMARY KEY(day,event))")
    db.execute("CREATE TABLE IF NOT EXISTS promo_failures (uid INTEGER PRIMARY KEY,first INTEGER NOT NULL,n INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS pdf_attempts ("
               "id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER NOT NULL, day TEXT NOT NULL, "
               "delivery_id INTEGER NOT NULL, state TEXT NOT NULL)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_pdf_quota ON pdf_attempts(uid, day)")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pdf_pending ON pdf_attempts(delivery_id) WHERE state='pending'")
    # A previous process cannot still own pending reservations after restart.
    db.execute("DELETE FROM pdf_attempts WHERE state='pending'")
    db.execute(
        "CREATE TABLE IF NOT EXISTS slides_log ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, topic TEXT, slides INTEGER, created_at TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS promos ("
        "code TEXT PRIMARY KEY, credits INTEGER NOT NULL, max_uses INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0, created_at TEXT)"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS promo_redeem (code TEXT NOT NULL, uid INTEGER NOT NULL, PRIMARY KEY (code, uid))"
    )
    db.execute("CREATE TABLE IF NOT EXISTS banned (uid INTEGER PRIMARY KEY)")
    db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    try:
        db.execute("ALTER TABLE users ADD COLUMN blocked INTEGER NOT NULL DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE users ADD COLUMN template INTEGER NOT NULL DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    try:
        db.execute("ALTER TABLE users ADD COLUMN blocked_at TEXT")
    except sqlite3.OperationalError:
        pass
    # First-touch acquisition source; legacy rows stay unknown, never backfilled by guess.
    if "signup_source" not in {row[1] for row in db.execute("PRAGMA table_info(users)")}:
        db.execute("ALTER TABLE users ADD COLUMN signup_source TEXT NOT NULL DEFAULT 'unknown'")
    db.execute("CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, rating INTEGER, reason TEXT, created_at TEXT)")
    # Eski baholar saqlanadi; yangi ustunlar mavjud bazaga xavfsiz qo'shiladi.
    fb_columns = {row[1] for row in db.execute("PRAGMA table_info(feedback)")}
    for col, definition in (
        ("delivery_id", "INTEGER"), ("chat_id", "INTEGER"), ("message_id", "INTEGER"),
        ("detail", "TEXT"), ("base_caption", "TEXT"),
        ("state", "TEXT NOT NULL DEFAULT 'done'"), ("state_at", "TEXT"),
    ):
        if col not in fb_columns:
            db.execute(f"ALTER TABLE feedback ADD COLUMN {col} {definition}")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_feedback_message ON feedback(uid, chat_id, message_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_feedback_state ON feedback(uid, state)")
    db.execute("CREATE TABLE IF NOT EXISTS deliveries (id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, chat_id INTEGER, topic TEXT, "
                "count INTEGER, author TEXT, extra TEXT, lang TEXT, slides TEXT, rebuilt INTEGER DEFAULT 0, edits INTEGER DEFAULT 0, created_at TEXT)")
    # Eski tahrirlangan natijalar edits>0 bilan belgilangan edi. Bir martalik
    # migratsiya: keyingi ishga tushishlarda asl faylning ishlatilgan edit limiti
    # uning kelib chiqishini o'zgartirmaydi.
    delivery_columns = {row[1] for row in db.execute("PRAGMA table_info(deliveries)")}
    if "origin" not in delivery_columns:
        db.execute("ALTER TABLE deliveries ADD COLUMN origin TEXT NOT NULL DEFAULT 'original'")
        db.execute("UPDATE deliveries SET origin='legacy_edit' WHERE COALESCE(edits,0)>0")
    if "parent_id" not in delivery_columns:
        db.execute("ALTER TABLE deliveries ADD COLUMN parent_id INTEGER")
    if "template_id" not in delivery_columns:
        db.execute("ALTER TABLE deliveries ADD COLUMN template_id INTEGER")
    if "pptx_file_id" not in delivery_columns:
        db.execute("ALTER TABLE deliveries ADD COLUMN pptx_file_id TEXT")
    if "pdf_file_id" not in delivery_columns:
        db.execute("ALTER TABLE deliveries ADD COLUMN pdf_file_id TEXT")
    db.execute("DELETE FROM deliveries WHERE created_at < datetime('now', '-30 day')")
    db.execute("CREATE INDEX IF NOT EXISTS idx_slides_uid ON slides_log(uid)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_slides_created ON slides_log(created_at)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_users_created ON users(created_at)")
    db.commit()
    db.execute("CREATE TABLE IF NOT EXISTS custom_templates (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)")
    announcements.ensure_schema(db)
    survey.ensure_schema(db)

