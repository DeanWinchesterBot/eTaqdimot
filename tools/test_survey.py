"""Regression: one bonus, persisted progress, safe exports, private routes."""
import csv, io, sqlite3, tempfile, threading, sys, time, ast
from pathlib import Path
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import database,survey
with tempfile.TemporaryDirectory() as tmp:
    path=str(Path(tmp)/"test.db")
    db=sqlite3.connect(path,check_same_thread=False);database.ensure_schema(db)
    lock=threading.Lock();st=survey.Store(lambda:db,lock,{99})
    for uid in (1,2,3,99):db.execute("INSERT INTO users(id,credits) VALUES(?,?)",(uid,1))
    db.commit()
    assert st.campaign(1)["state"]=="draft" and st.campaign() is None
    assert st.answer(1,1,0,"0")=="closed"
    assert st.open(1) and not st.open(1)
    assert st.answer(1,1,0,"99")=="invalid"
    assert st.answer(1,1,1,"0")=="stale"
    assert st.answer(55,1,0,"0")=="denied"
    assert st.answer(1,1,0,"1")=="next"
    assert st.answer(1,1,0,"0")=="stale"
    assert st.answer(1,1,1,"6")=="write"
    assert st.answer(1,1,1,"",write=True)=="invalid"
    assert st.answer(1,1,1,"=SUM(1,2)",write=True)=="next"
    db.close();db=sqlite3.connect(path,check_same_thread=False);database.ensure_schema(db)
    assert st.progress(1,1)==(2,0,0)
    for step in range(2,7):assert st.answer(1,1,step,"0")=="next"
    assert st.answer(1,1,7,"write")=="write"
    results=[]
    threads=[threading.Thread(target=lambda:results.append(st.answer(1,1,7,"=2+2",write=True))) for _ in range(10)]
    for t in threads:t.start()
    for t in threads:t.join()
    assert results.count("done")==1 and results.count("stale")==9
    assert db.execute("SELECT credits FROM users WHERE id=1").fetchone()[0]==2
    for step in range(7):assert st.answer(99,1,step,"0")=="next"
    assert st.answer(99,1,7,"skip")=="done"
    assert db.execute("SELECT credits FROM users WHERE id=99").fetchone()[0]==1
    c,started,done,counts,segments=st.summary(1)
    assert started==1 and done==1 and segments["Universitet talabasi"][0]["Universitet talabasi"]==1
    rows=list(csv.reader(io.StringIO(st.export(1).decode("utf-8-sig"))))
    assert len(rows)==2 and rows[1][-1]=="'=2+2" and len(rows[1])==8
    title,qs=survey.parse_campaign("Test survey\nQuestion | Yes | No\nSuggestions")
    sid=st.create(title,qs);assert not st.open(sid)
    assert st.close(1) and st.open(sid)
    assert st.answer(1,1,0,"1")=="closed"
    db.execute("INSERT INTO banned(uid) VALUES(2)");db.commit()
    assert st.answer(2,sid,0,"0")=="denied"
    db.execute("UPDATE surveys SET expires=? WHERE id=?",(int(time.time())-1,sid));db.commit()
    assert st.campaign() is None and st.answer(3,sid,0,"0")=="closed"
    # Check private entry and callback registration ordering with a fake Telegram bot.
    class Bot:
        def __init__(self):self.handlers=[];self.callbacks=[];self.sent=[]
        def message_handler(self,**kw):
            def wrap(f):self.handlers.append((kw,f));return f
            return wrap
        def callback_query_handler(self,**kw):
            def wrap(f):self.callbacks.append((kw,f));return f
            return wrap
        def send_message(self,*a,**kw):self.sent.append(a)
        def answer_callback_query(self,*a,**kw):pass
    b=Bot();panel=survey.Panel(b,N(),st,{99},lambda u:u==2,lambda *args:None,lambda u:True,"@eTaqdimot",123,"eTaqdimot_bot")
    panel.register()
    filters,entry=b.handlers[0]
    def msg(uid,typ,text,chat=None):return N(text=text,from_user=N(id=uid,username="u"),chat=N(id=uid if chat is None else chat,type=typ))
    assert not filters["func"](msg(1,"private","/start ref_5"))
    assert filters["func"](msg(1,"private","/start survey_1"))
    assert filters["func"](msg(1,"private","/survey"))
    assert panel.uid(msg(1,"private","/survey",chat=5)) is None
    assert panel.uid(msg(1,"group","/survey")) is None
    assert panel.uid(msg(2,"private","/survey")) is None
    entry(msg(1,"group","/survey"));assert not b.sent
    entry(msg(1,"private","/survey"));assert "ochiq emas" in b.sent[-1][1]
    assert "https://t.me/eTaqdimot" in panel.invite(1) and "start=survey_1" in panel.invite(1)
    db.close()
print("PASS: survey draft, expiry, 7-day single active campaign, persistence, choices/free answer, one concurrent bonus, admin exclusion, segment summary, Excel CSV injection protection, private routes and deep links")
