"""Check 429 backoff, source cache, Groq authentication quarantine and targeted repair."""
import json,sys
from pathlib import Path
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import ai, wiki, content, images
class Clock:
    now=1000
    def time(self): return self.now
    def monotonic(self): return self.now
    def sleep(self,n): self.now+=n
clock=Clock()
gate=wiki.Gate(clock);wiki.gate=gate
class Response:
    def __init__(self,payload=None,status=200):self.payload=payload;self.status_code=status;self.headers={"Retry-After":"720"}
    def raise_for_status(self):
        if self.status_code>=400:raise RuntimeError(f"HTTP {self.status_code}")
    def json(self):return self.payload
calls=[]
def limited(url,**kw):
    calls.append(url);return Response(status=429)
http=N(get=limited)
assert gate.get(http,"https://en.wikipedia.org/w/api.php") is None
assert gate.get(http,"https://commons.wikimedia.org/w/api.php") is None
assert len(calls)==1 and gate.blocked()
clock.now+=720
assert not gate.blocked()
def get(url,**kw):
    calls.append(url)
    assert "uz.wikipedia.org" in url
    if kw["params"].get("list"):return Response({"query":{"search":[{"title":"Amir Temur"}]}})
    return Response({"query":{"pages":{"1":{"extract":"Amir Temur founded an empire. "*300}}}})
env={"RESEARCH":"0","PROOFREAD":"0","USE_WIKI":"1"}
svc=ai.Service(None,None,N(get=get),str,"mock","gemini",300,clock=clock,env=env)
before=len(calls)
assert svc.wiki_research("Amir Temur")
assert len(calls)==before+2
assert svc.wiki_research("Amir Temur") and len(calls)==before+2

# An invalid key is attempted once, then excluded, while Cloudflare uses the same token as FLUX.
title={"title":"Japan","points":["Overview"]}
def detailed(i):
    return [
        f"Background: Chapter {i} describes how regional communities developed distinct institutions and practices in response to economic changes within a specific historical setting.",
        f"Development: During chapter {i}, local leaders established administrative procedures that connected villages, supported trade between regions, and strengthened responsibilities across their institutions.",
        f"Impact: Evidence in chapter {i} helps explain how social traditions and material conditions shaped decisions, later developments, and everyday life for local communities."
    ]
deck=[title]+[{"title":f"Historical period {i}","points":["Short"],"image_query":"Japanese temple architecture"} for i in range(1,10)]
def fail(*a,**kw):
    calls.append("groq");return Response(status=401)
svc=ai.Service(None,None,N(post=fail),str,"mock","gemini",300,clock=clock,env={"GROQ_API_KEY":"bad"})
assert svc.fallback_slides("topic",2) is None
assert not svc.fallback_providers()
assert svc.fallback_slides("topic",2) is None and calls.count("groq")==1
clock.now+=3600
assert svc.fallback_providers()[0][0]=="groq"
gen_calls=[]
def gemini(**kw):
    gen_calls.append(kw["contents"])
    assert kw["config"]["http_options"]["retry_options"]=={"attempts":1}
    assert kw["config"]["http_options"]["timeout"]<=45000
    if "Expand ONLY" in kw["contents"]:
        data=json.loads(kw["contents"].split("Input: ",1)[1])
        return N(text=json.dumps([{"index":row["index"],"points":detailed(row["index"])} for row in data["slides"]]))
    return N(text=json.dumps(deck))
cf_calls=[]
def cf(url,**kw):
    cf_calls.append(url)
    assert "/accounts/"+("a"*32)+"/ai/v1/chat/completions" in url
    assert kw["json"]["model"]=="@cf/google/gemma-4-26b-a4b-it"
    assert kw["headers"]["Authorization"]=="Bearer test"
    prompt=kw["json"]["messages"][0]["content"]
    if "Expand ONLY" in prompt:
        data=json.loads(prompt.split("Input: ",1)[1])
        out=[{"index":row["index"],"points":detailed(row["index"])} for row in data["slides"]]
    else:
        out=[title]+[dict(row,points=detailed(i)) for i,row in enumerate(deck[1:],2)]
    return Response({"choices":[{"message":{"content":json.dumps(out)}}]})
env={"RESEARCH":"0","USE_WIKI":"0","PROOFREAD":"0","CLOUDFLARE_ACCOUNT_ID":"a"*32,"CLOUDFLARE_API_TOKEN":"test"}
svc=ai.Service(N(models=N(generate_content=gemini)),N(GenerateContentConfig=lambda **kw:kw),N(post=cf),str,"mock","gemini",300,clock=clock,env=env)
result=svc.generate_slide_data("Japan",10,lang="en")
assert not content.content_issues(result)
assert len(gen_calls)==2 and not cf_calls
svc.primary="cloudflare"
assert not content.content_issues(svc.generate_slide_data("Japan",10,lang="en")) and len(cf_calls)==1
assert result[1]["title"]==deck[1]["title"] and result[1]["image_query"]==deck[1]["image_query"]
assert images.matches_entity("Gur-i Mir","Gur-i Amir mausoleum")
assert images.matches_entity("Bibi-Khanym Mosque","Bibi Khanum Mosque")
class ReadTimeout(Exception): pass
attempts=[]
def timeout_post(url,**kw):
    attempts.append(url)
    assert kw["timeout"]==(5,28)
    assert kw["json"]["options"]=={"rejectIfBusy":True}
    raise ReadTimeout("Read timed out.")
svc=ai.Service(None,None,N(post=timeout_post),str,"mock","gemini",300,clock=clock,env=env)
assert svc.fallback_slides("topic",10) is None
assert not svc.fallback_providers()
for _ in range(4):
    assert svc.fallback_slides("topic",10) is None
assert len(attempts)==1
clock.now+=600
assert svc.fallback_providers()[0][0]=="cloudflare"
print("PASS: Cloudflare timeout quarantine and recovery")
print("PASS: shared Wikimedia 429, no redundant language requests, cached source, quarantined invalid Groq, Cloudflare repair, detailed content, named variants")

# The exact reported incident: alias search, blank OpenRouter envelope, fallback recovery.
def alias_get(url, **kw):
    if kw["params"].get("list"):
        assert kw["params"]["srsearch"]=="Goʻri Amir"
        return Response({"query":{"search":[{"title":"Amir Temur"},{"title":"Goʻri Amir"}]}})
    assert kw["params"]["titles"]=="Goʻri Amir"
    return Response({"query":{"pages":{"1":{"extract":"Goʻri Amir - Amir Temur maqbarasi. "*200}}}})
svc=ai.Service(None,None,N(get=alias_get),str,"mock","gemini",300,clock=clock,env={"USE_WIKI":"1"})
assert "Goʻri Amir" in svc.wiki_research("Amir Temur maqbarasi")
class Blank(Response):
    def json(self): raise ValueError("Expecting value: line 1 column 1 (char 0)")
route=[]
def provider_post(url,**kw):
    if "openrouter.ai" in url:
        route.append("openrouter")
        assert kw["json"]["stream"] is False
        assert kw["headers"]["Accept"]=="application/json"
        return Blank()
    route.append("cloudflare")
    return cf(url,**kw)
svc=ai.Service(None,None,N(post=provider_post),str,"mock","mix",300,clock=clock,
    env={**env,"OPENROUTER_API_KEY":"test","OPENROUTER_MODEL":"openrouter/free"})
assert [p[0] for p in svc.fallback_providers()][:2]==["openrouter","cloudflare"]
assert not content.content_issues(svc.generate_slide_data("Japan",10,lang="en"))
assert route==["openrouter","cloudflare"]
assert not any(p[0]=="openrouter" for p in svc.fallback_providers())
clock.now+=60
assert svc.fallback_providers()[0][0]=="openrouter"
# API can return HTTP 200 with an embedded quota error; classify it instead of generic JSON failure.
svc.http=N(post=lambda *a,**k:Response({"error":{"code":429,"message":"limit"}}))
assert svc.fallback_slides("topic",10) is None
assert not svc.fallback_providers()
print("PASS: exact monument alias, OpenRouter priority, blank JSON recovery, embedded quota error, cooldown")
# A single transient bad reply on a sole OpenRouter backend is retried, without a loop.
retry_calls=[]
def retry_post(url,**kw):
    retry_calls.append(url)
    if len(retry_calls)==1: return Blank()
    out=[title]+[dict(row,points=detailed(i)) for i,row in enumerate(deck[1:],2)]
    return Response({"choices":[{"message":{"content":json.dumps(out)}}]})
svc=ai.Service(None,None,N(post=retry_post),str,"mock","mix",300,clock=clock,env={
    "OPENROUTER_API_KEY":"test","OPENROUTER_MODEL":"openrouter/free","USE_WIKI":"0","RESEARCH":"0"})
assert len(svc.generate_slide_data("Japan",10,lang="en"))==10 and len(retry_calls)==2
print("PASS: one bounded OpenRouter retry when no alternative provider is configured")

# V33: free-only selection, retired model migration, paid search opt-in and clock-based header backoff.
svc=ai.Service(None,None,N(),str,"gemini-3.8-flash","gemini",300,clock=clock,env={
    "OPENROUTER_API_KEY":"test","OPENROUTER_MODEL":"paid/model","GROQ_API_KEY":"dummy","GROQ_MODEL":"llama-3.3-70b-versatile",
    "CLOUDFLARE_ACCOUNT_ID":"a"*32,"CLOUDFLARE_API_TOKEN":"test","MISTRAL_API_KEY":"dummy"})
assert [(x[0],x[3]) for x in svc.fallback_providers()][:2]==[("groq","openai/gpt-oss-120b"),("openrouter","openrouter/free")]
assert svc.fallback_providers()[-1][0]=="cloudflare"
never=N(models=N(generate_content=lambda **k: (_ for _ in ()).throw(AssertionError("unexpected paid search"))))
svc.client=never
assert svc.research_topic("Japan")==""
e=RuntimeError("HTTP 429");e.response=N(status_code=429,headers={"Retry-After":"37"})
svc._provider_error("groq",e)
assert not any(x[0]=="groq" for x in svc.fallback_providers())
clock.now+=37
assert svc.fallback_providers()[0][0]=="groq"

# Persistent limits use one account across restarts; cached requests do not spend quota.
import sqlite3, threading
from etaqdimot import provider_limits
db=sqlite3.connect(":memory:",check_same_thread=False)
db.execute("CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT)")
lock=threading.Lock()
budget=provider_limits.Budget(db,lock,clock)
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=8) as pool:
    assert sum(pool.map(lambda _:budget.reserve("openrouter"),range(30)))==18
clock.now+=60
assert sum(budget.reserve("openrouter") for _ in range(30))==18
clock.now+=60
assert sum(budget.reserve("openrouter") for _ in range(30))==14
assert not provider_limits.Budget(db,lock,clock).reserve("openrouter")
clock.now+=86400
assert budget.reserve("openrouter")
assert budget.reserve("cloudflare",3500) and not budget.reserve("cloudflare",1)
assert provider_limits.text_cost("@cf/google/gemma-4-26b-a4b-it","test",8000)>200
store=provider_limits.StockSearch(db,lock,budget,clock)
hits=[]
def fetch():
    hits.append(1)
    return Response({"hits":[{"tags":"Japan", "webformatURL":"https://cdn.pixabay.com/test.jpg","user":"Author","pageURL":"https://pixabay.com/test"}]})
with ThreadPoolExecutor(max_workers=5) as pool:
    rows=list(pool.map(lambda _:store.get("pixabay","Japan",fetch),range(5)))
assert len(hits)==1 and rows[0][0][2]=="Author"
assert provider_limits.StockSearch(db,lock,budget,clock).get("pixabay","Japan",fetch)==rows[0]
clock.now+=86401
assert store.get("pixabay","Japan",fetch) and len(hits)==2
assert not store.get("pexels","a",lambda:Response(status=429))
assert not store.get("pexels","b",lambda: (_ for _ in ()).throw(AssertionError("should cool down")))
clock.now+=720
assert store.get("pexels","b",lambda:Response({"photos":[{"alt":"Japan","src":{"large":"https://images.pexels.com/a.jpg"},"photographer":"B"}]}))
assert db.execute("SELECT COUNT(*) FROM stock_search_cache_v33").fetchone()[0]<=256
assert "Japan" not in db.execute("SELECT key FROM stock_search_cache_v33 LIMIT 1").fetchone()[0]
print("PASS: retired model migration, free-only routing, paid search off, Retry-After, persistent concurrent budgets, 24-hour stock cache and cooldown")

# A valid but empty answer in mix mode gets one bounded retry, without using reasoning as slide content.
retry=[]
def blank_then_answer(url,**kw):
    assert "openrouter.ai" in url
    retry.append(kw["json"])
    if len(retry)==1:return Response({"choices":[{"finish_reason":"length","message":{"content":"","reasoning":"private analysis"}}]})
    assert kw["json"].get("reasoning")=={"enabled":False}
    out=[title]+[dict(row,points=detailed(i)) for i,row in enumerate(deck[1:],2)]
    return Response({"choices":[{"message":{"content":json.dumps(out)}}]})
svc=ai.Service(None,None,N(post=blank_then_answer),str,"mock","mix",300,clock=clock,env={
    "OPENROUTER_API_KEY":"test","CLOUDFLARE_ACCOUNT_ID":"a"*32,"CLOUDFLARE_API_TOKEN":"test","USE_WIKI":"0"})
assert len(svc.generate_slide_data("Japan",10,lang="en"))==10 and len(retry)==2
print("PASS: OpenRouter empty answer retry in mixed-provider mode; no reasoning text used")
