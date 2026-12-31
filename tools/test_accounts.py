"""Offline account-store and application adapter regression, no Telegram/AI/network calls."""
import ast
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
import sqlite3
import sys
import threading
root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from etaqdimot import accounts, database

db = sqlite3.connect(":memory:", check_same_thread=False)
database.ensure_schema(db)
db.execute("INSERT INTO users(id,username,credits) VALUES(100,'existing',9)")
db.commit()
store = accounts.Store(lambda: db, threading.Lock(), {99})
start = datetime(2026,12,31,tzinfo=timezone(timedelta(hours=5))).timestamp()
end = datetime(2027,1,3,tzinfo=timezone(timedelta(hours=5))).timestamp()
assert (accounts.NEW_YEAR_START,accounts.NEW_YEAR_END)==(start,end)
assert [accounts.new_year_bonus(1,{99},t) for t in (start-1,start,end-1,end)]==[0,2,2,0]
assert accounts.new_year_bonus(99,{99},start)==0

# Exercise actual app adapters without importing heavyweight SDKs.
tree=ast.parse((root/"app.py").read_text())
names={"register_user","get_credits","get_template","set_template","get_invited_count","try_consume","refund","add_credits","find_user","list_user_ids","mark_blocked","is_banned","set_ban"}
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
ns=dict(account_store=store,FREE_START=1,REFERRAL_MAX=1,REFERRAL_BONUS=1,new_year_signup_bonus=lambda uid:accounts.new_year_bonus(uid,{99},start))
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(root/"app.py"),"exec"),ns)
reg=ns["register_user"]
credits=ns["get_credits"]
assert reg(100,"existing")== (False,None,0) and credits(100)==9
assert reg(1,"Alice")== (True,None,3)
assert reg(2,"Bob",1)== (True,1,3)
assert reg(3,"Carol",1)== (True,None,3) and credits(1)==4
assert ns["get_invited_count"](1)==2
assert reg(4,"Self",4)== (True,None,3)
assert reg(5,"Missing",888)== (True,None,3)
with ThreadPoolExecutor(max_workers=8) as pool:
    results=list(pool.map(lambda _:reg(6,"Race",1),range(16)))
assert sum(r[0] for r in results)==1 and credits(6)==3 and ns["get_invited_count"](1)==3
with ThreadPoolExecutor(max_workers=8) as pool:
    results=list(pool.map(lambda _:ns["try_consume"](6),range(16)))
assert sum(results)==3 and credits(6)==0
ns["refund"](6); assert credits(6)==1
assert ns["add_credits"](6,-50)==0
assert ns["add_credits"](6,5)==5
assert ns["add_credits"](913,5)==0
ns["set_template"](1,12); assert ns["get_template"](1)==12 and ns["get_template"](913)==0
assert ns["find_user"]("@ALICE")[0]==1 and ns["find_user"]("100")[0]==100
ns["mark_blocked"](1); assert 1 not in ns["list_user_ids"]()
assert reg(1,"Alice2")== (False,None,0) and credits(1)==4 and 1 in ns["list_user_ids"]()
ns["set_ban"](1,True); assert ns["is_banned"](1)
ns["set_ban"](1,False); assert not ns["is_banned"](1)
assert reg(99,"Admin")== (True,None,1)
assert 99 not in ns["list_user_ids"]() and ns["try_consume"](99) and credits(99)==1
ns["refund"](99); assert credits(99)==1
ns["set_ban"](99,True); assert not ns["is_banned"](99)
ns["new_year_signup_bonus"]=lambda uid:accounts.new_year_bonus(uid,{99},end)
assert reg(7,"After")== (True,None,1) and credits(2)==3
# Restore reuses the same store and shared connection with no cached balances.
restored=sqlite3.connect(":memory:",check_same_thread=False)
db.backup(restored)
previous=db
db=restored
previous.close()
assert credits(100)==9 and ns["try_consume"](100) and credits(100)==8
db.close()
print("PASS: account adapters, shared database, concurrency, referrals, holiday boundaries, admin, template, blocking and restore.")
