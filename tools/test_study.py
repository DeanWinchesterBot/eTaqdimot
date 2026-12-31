"""Offline document, provider, locale and shared queue regression."""
import ast
import io
import json
import sys
import threading
import time
import zipfile
from pathlib import Path
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import study, interface, ai

for kind in study.LABELS:
    if kind=="quiz":
        data={"title":"Learning practice","questions":[{"question":f"Which example illustrates principle number {i}?",
              "options":[f"Choice {i}-{j}" for j in range(4)],"answer":i%4,
              "explanation":f"Example {i} demonstrates the principle through a practical application."} for i in range(10)]}
    else:
        count=12 if kind=="glossary" else 6 if kind in ("notes","report","independent") else 5
        paragraph="A practical explanation describes how learners can connect the concept to observations and compare specific examples with the general principle. This creates opportunities for practice and helps learners explain the reasons behind each decision rather than memorize isolated facts."
        data={"title":"Learning principles & examples","sections":[{"heading":f"Section {i}",
              "paragraphs":[f"Example {i}, part {j}. {paragraph}" for j in range(1 if kind=="glossary" else 3)]} for i in range(count)]}
    clean=study.validate(json.dumps(data),kind,"en")
    payload=study.document(clean,kind,"en")
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        assert z.testzip() is None and len(payload)<25000
        xml=z.read("word/document.xml").decode()
        assert "Learning" in xml
        if kind=="quiz":
            assert "Answers and explanations" in xml and "pageBreakBefore" in xml
        else: assert "&amp;" in xml
    try:
        from docx import Document
    except ImportError:
        pass
    else:
        opened=Document(io.BytesIO(payload))
        assert opened.paragraphs[0].text==data["title"]
        assert len(opened.paragraphs)>10
    for locale in ("ru","en"):
        assert interface.text(study.LABELS[kind],locale)!=study.LABELS[kind]

quiz={"title":"Study quiz","questions":[{"question":f"Which example illustrates principle {i}?","options":["First","Second","Third","Fourth"],"answer":i%4,"explanation":"The correct choice is explained here."} for i in range(10)]}
good=json.dumps(quiz)
calls=[]
def gemini(**kw):
    calls.append("gemini")
    raise RuntimeError("429")
class Response:
    def raise_for_status(self):pass
    def json(self): return {"choices":[{"message":{"content":good}}]}
def post(url,**kw):
    calls.append("fallback")
    return Response()
service=ai.Service(N(models=N(generate_content=gemini)),N(GenerateContentConfig=lambda **kw:kw),N(post=post),
                   lambda e,*args:str(e),"test","gemini",300,env={"GROQ_API_KEY":"fake"})
assert len(study.generate(service,"quiz","example","en",time.time()+300)["questions"])==10
assert calls==["gemini","fallback"]
quiz["questions"][0]["answer"]=4
try: study.validate(json.dumps(quiz),"quiz","en")
except ValueError: pass
else: raise AssertionError("Invalid answer accepted")
assert interface.canonical("📚 Study materials")=="📚 O‘quv materiallari"
assert interface.canonical("📚 Учебные материалы")=="📚 O‘quv materiallari"

# Extract the actual worker and queue functions: no server, Telegram or credentials required.
tree=ast.parse((Path(__file__).resolve().parents[1]/"app.py").read_text())
names={"study_job","start_study_job"}
module=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
credits={9:3}; sent=[]; statuses=[]
def consume(uid):
    if credits[uid]<=0:return False
    credits[uid]-=1
    return True
def refund(uid):credits[uid]+=1
def send(chat,f,**kw):sent.append(f.read())
scope=dict(study=study,io=io,time=time,ai_service=service,JOB_TIMEOUT_SEC=300,
    bot=N(send_message=lambda *a,**k:N(message_id=1),send_document=send),
    jobs_running=0,jobs_waiting=0,active_users=set(),job_lock=threading.Lock(),SLIDE_QUEUE_MAX=2,
    L=lambda uid,s:s,main_menu_keyboard=lambda uid:None,safe_filename=lambda s:s,
    safe_err=lambda e,*args:str(e),try_consume=consume,refund=refund,
    finish_status=lambda *args:statuses.append(args),slide_pool=N(submit=lambda f,*a:f(*a)))
exec(compile(module,"app.py","exec"),scope)
assert scope["start_study_job"](9,9,"quiz","example","en")
assert credits[9]==2 and len(sent)==1
assert scope["jobs_running"]==scope["jobs_waiting"]==0 and not scope["active_users"]
def fail(*args):raise RuntimeError("queue unavailable")
scope["slide_pool"]=N(submit=fail)
assert not scope["start_study_job"](9,9,"quiz","example","en")
assert credits[9]==2 and scope["jobs_waiting"]==0 and not scope["active_users"]
scope["slide_pool"]=N(submit=lambda f,*a:f(*a))
scope["ai_service"]=N(primary="gemini",fallback_providers=lambda:[],client=None,env={},model="offline")
assert scope["start_study_job"](9,9,"quiz","example","en")
assert credits[9]==2 and len(sent)==1 and scope["jobs_running"]==0
scope["active_users"].add(9)
assert not scope["start_study_job"](9,9,"quiz","example","en") and credits[9]==2
print("PASS: six valid Word document types, answer key, localized menu, AI fallback, shared queue and refunds")
