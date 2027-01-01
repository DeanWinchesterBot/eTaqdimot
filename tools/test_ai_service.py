"""Provider/service regression without any live network or API calls."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from etaqdimot import ai

class Clock:
    now=1000
    def time(self): return self.now
    def sleep(self,n): self.now+=n
clock=Clock()
types=N(GenerateContentConfig=lambda **kw:kw, Tool=lambda **kw:kw, GoogleSearch=lambda:{})
title={"title":"Japanese management","points":["Overview"],"highlight":""}
body={"title":"Continuous improvement","points":[
    "Kaizen: Workers identify small process problems each day and propose practical improvements, which supervisors evaluate and implement through regular review.",
    "Quality circles: Small groups examine recurring production defects, identify their underlying causes, and test corrections together before introducing them across the factory.",
    "Standardization: Teams document successful procedures to make results consistent, enabling new workers to follow the same process while preserving opportunities for improvement."
], "highlight":"Improve processes through practical feedback."}
deck=[title,body]
events=[]
def exhausted(**kwargs):
    events.append(("gemini", kwargs["model"]))
    raise RuntimeError("429 RESOURCE_EXHAUSTED")
client=N(models=N(generate_content=exhausted))
class Response:
    def __init__(self,text):self.text=text
    def raise_for_status(self):pass
    def json(self):return {"choices":[{"message":{"content":self.text}}]}
def post(url,**kwargs):
    events.append(("post",url,kwargs["json"]["model"]))
    if "groq.com" in url or "openrouter.ai" in url:raise RuntimeError("404 unavailable")
    assert "mistral.ai" in url
    return Response(json.dumps(deck))
env={"RESEARCH":"0","USE_WIKI":"0","PROOFREAD":"0","GROQ_API_KEY":"fake","MISTRAL_API_KEY":"fake","OPENROUTER_API_KEY":"fake"}
service=ai.Service(client,types,N(post=post),lambda e,*_:str(e),"mock-gemini","gemini",300,clock=clock,env=env)
assert [n for n,*_ in service.fallback_providers()]==["groq","openrouter","mistral"]
assert service.generate_slide_data("Japanese management",2,lang="en")[1]["points"]==body["points"]
assert [a[0] for a in events]==["gemini","post","post","post"]
events.clear()
service.primary="groq"
assert service.generate_slide_data("Japanese management",2,lang="en")[1]["points"]==body["points"]
assert [a[0] for a in events]==["post"]  # broken model stays quarantined
events.clear()
service.primary="gemini";env["RESEARCH"]="1";env["GOOGLE_SEARCH"]="1"
assert not service.research_topic("Japan")
assert service._search_off_until==clock.now+600
assert not service.research_topic("Japan") and len(events)==1
clock.now+=600
assert not service.research_topic("Japan") and len(events)==2
# No request when remaining time is below the provider threshold.
events.clear()
assert service.fallback_slides("topic",2,deadline=clock.now+19) is None and not events
# Edit retains the original source on Gemini success.
client.models.generate_content=lambda **kw:N(text=json.dumps(deck))
original=[dict(title,source="Vikipediya"),body]
assert service.edit_slides_ai(original,"Improve the wording","en")[0]["source"]=="Vikipediya"
client.models.generate_content=lambda **kw:N(text="Yangi e'lon")
assert service.announcement_ai("Facts")=="Yangi e'lon"
assert ai.pick_wiki_title("Japanese management",["American management","Japanese management"])=="Japanese management"
assert ai.pick_wiki_title("Japanese management",["American management"]) is None
print("PASS: provider order, Gemini quota, fallback on 404, cooldown, deadline, editing, announcements and Wikipedia matching.")
