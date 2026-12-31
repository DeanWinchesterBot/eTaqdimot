"""Offline regression: first-touch acquisition attribution and aggregate conversions."""
import ast
import sqlite3
import sys
import threading
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from etaqdimot import database

db = sqlite3.connect(":memory:")
# Simulate an existing production database before this migration.
db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, credits INTEGER NOT NULL DEFAULT 0, invited_by INTEGER, invited_count INTEGER NOT NULL DEFAULT 0, created_at TEXT)")
db.execute("INSERT INTO users(id,username,credits) VALUES(10,'legacy',7)")
database.ensure_schema(db)
database.ensure_schema(db)
assert db.execute("SELECT credits,signup_source FROM users WHERE id=10").fetchone() == (7, "unknown")

tree = ast.parse((root / "app.py").read_text())
functions = {"new_year_signup_bonus", "register_user", "acquisition_summary", "acquisition_text", "get_credits"}
constants = {"NEW_YEAR_START", "NEW_YEAR_END", "SIGNUP_SOURCES", "TRACKED_PAYLOADS"}
nodes = [n for n in tree.body if
         (isinstance(n, ast.FunctionDef) and n.name in functions) or
         (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in constants for t in n.targets))]
ns = dict(datetime=datetime, timezone=timezone, timedelta=timedelta, time=time, ADMIN_IDS={99},
          NOT_ADMIN="id NOT IN (99,0)", FREE_START=1, REFERRAL_BONUS=1, REFERRAL_MAX=100,
          db_lock=threading.Lock(), _db=db)
exec(compile(ast.Module(body=nodes,type_ignores=[]), str(root / "app.py"), "exec"), ns)
original_bonus = ns["new_year_signup_bonus"]
ns["new_year_signup_bonus"] = lambda uid: original_bonus(uid, ns["NEW_YEAR_START"])
register = ns["register_user"]
assert register(1, "instagram", source="src_instagram") == (True,None,3)
assert register(1, "changed", source="src_youtube") == (False,None,0)
assert register(2, "referred", ref=1, source="src_instagram") == (True,1,3)
assert register(3, "channel", source="src_channel") == (True,None,3)
assert register(4, "untagged", source="unexpected") == (True,None,3)
assert register(99, "admin", source="src_instagram") == (True,None,1)
assert register(10, "legacy", source="src_instagram") == (False,None,0)
assert ns["get_credits"](1) == 4 and ns["get_credits"](10) == 7
db.execute("UPDATE users SET blocked=1 WHERE id=3")
db.executemany("INSERT INTO slides_log(uid,topic,slides) VALUES(?,?,?)", [(1,"A",10),(1,"B",8),(99,"C",12)])
db.commit()
assert ns["acquisition_summary"]() == {"referral":(1,0,0),"src_channel":(1,0,1),"src_instagram":(1,1,0),"unknown":(1,0,0),"untagged":(1,0,0)}
assert "Instagram: 1 / 1 / 0" in ns["acquisition_text"]()
assert "src_instagram" == db.execute("SELECT signup_source FROM users WHERE id=1").fetchone()[0]
print("PASS: legacy migration, first signup, referrals, no duplicate attribution, one conversion per user, admin exclusion, blocked count.")
