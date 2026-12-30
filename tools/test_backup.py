"""Real SQLite snapshot and encryption/decryption checks on disposable data."""
import ast
import hashlib
import os
import sqlite3
import threading
import time
import tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(root))
from etaqdimot import backup as backup_core
tree=ast.parse((root/'app.py').read_text())
nodes={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
with tempfile.TemporaryDirectory() as tmp:
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE users(id INTEGER PRIMARY KEY, credits INTEGER)')
    db.execute('INSERT INTO users VALUES(17,4)')
    ns=dict(backup_core=backup_core,_db=db,db_lock=threading.Lock(),sqlite3=sqlite3,time=time,hashlib=hashlib,os=os,
        MB=1024*1024,BACKUP_PASSWORD='local-test-passphrase',_ENC_MAGIC=b'ETQ1',BACKUP_HOUR=3)
    names=['_backup_guard','make_db_snapshot','backup_due','_enc_key','encrypt_backup_file','decrypt_backup_bytes']
    exec(compile(ast.Module(body=[nodes[n] for n in names],type_ignores=[]),'<backup tests>','exec'),ns)
    path=Path(tmp)/'snapshot.db'; ns['make_db_snapshot'](str(path))
    original=path.read_bytes()
    encrypted=Path(ns['encrypt_backup_file'](str(path))).read_bytes()
    assert encrypted.startswith(b'ETQ1') and encrypted!=original
    assert ns['decrypt_backup_bytes'](encrypted)==original
    restored=Path(tmp)/'restored.db';restored.write_bytes(ns['decrypt_backup_bytes'](encrypted))
    with sqlite3.connect(restored) as copy:
        assert copy.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert copy.execute('SELECT credits FROM users WHERE id=17').fetchone()[0]==4
    for data,pw in [(encrypted[:-1]+bytes([encrypted[-1]^1]),'local-test-passphrase'),(encrypted,'wrong-password')]:
        ns['BACKUP_PASSWORD']=pw
        try: ns['decrypt_backup_bytes'](data)
        except ValueError: pass
        else: raise AssertionError('tampering or wrong password accepted')
    assert ns['backup_due'](3,0,21*3600)
    assert not ns['backup_due'](3,0,10*3600)
    db.close()
print('PASS: consistent SQLite snapshot, encryption/decryption, corruption and wrong-password rejection')
