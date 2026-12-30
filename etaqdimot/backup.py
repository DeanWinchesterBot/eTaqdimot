"""SQLite snapshots, scheduling and ETQ1 encryption. No Telegram dependency."""
import hashlib
import os
import sqlite3
import time

_ENC_MAGIC = b"ETQ1"

def _backup_guard(max_sec: float = 20.0):
    """SQLite backup band (BUSY) bo'lsa cheksiz kutmasligi uchun: vaqt tugasa xato beradi."""
    t0 = time.time()

    def progress(status, remaining, total):
        if time.time() - t0 > max_sec:
            raise RuntimeError("zaxira nusxa vaqtida tugamadi (baza band)")
    return progress


def make_db_snapshot(path: str, db, lock):
    """Ishlayotgan bazadan izchil nusxa oladi (SQLite backup API; bot to'xtamaydi)."""
    dst = sqlite3.connect(path)
    try:
        with lock:
            db.commit()   # ochiq tranzaksiya qolgan bo'lsa, zaxira olish band (BUSY) bo'lib qolmasin
            db.backup(dst, progress=_backup_guard())
    finally:
        dst.close()


def backup_due(hour_now: int, last_ts: float, now_ts: float, backup_hour: int) -> bool:
    gap = now_ts - last_ts
    return (hour_now == backup_hour and gap > 20 * 3600) or gap > 36 * 3600


def _enc_key(salt: bytes, password: str) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)


def encrypt_backup_file(path: str, password: str) -> str:
    """BACKUP_PASSWORD bo'lsa, faylni AES-256-GCM bilan shifrlaydi (yangi fayl yo'lini qaytaradi).
    Parol bor-u, shifrlab bo'lmasa — xato beradi: zaxira ochiq holda yuborilmaydi."""
    if not password:
        return path
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, nonce = os.urandom(16), os.urandom(12)
    with open(path, "rb") as f:
        data = f.read()
    blob = _ENC_MAGIC + salt + nonce + AESGCM(_enc_key(salt, password)).encrypt(nonce, data, _ENC_MAGIC)
    out = path + ".enc"
    with open(out, "wb") as f:
        f.write(blob)
    return out


def decrypt_backup_bytes(data: bytes, password: str) -> bytes:
    if data[:4] != _ENC_MAGIC:
        return data
    if not password:
        raise ValueError("fayl shifrlangan, lekin BACKUP_PASSWORD sozlanmagan")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, nonce, body = data[4:20], data[20:32], data[32:]
    try:
        return AESGCM(_enc_key(salt, password)).decrypt(nonce, body, _ENC_MAGIC)
    except Exception:
        raise ValueError("parol noto'g'ri yoki fayl buzilgan")
