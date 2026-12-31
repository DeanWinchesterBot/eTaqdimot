"""Offline generation quality, stock photo relevance and font/layout regressions."""
import ast
import math
from pathlib import Path
import sys
import threading
from types import SimpleNamespace as N
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from etaqdimot import content, images

title={"title":"Japanese management","points":["Overview"]}
points=[
    "Kaizen: Workers identify small process problems each day and propose practical improvements, which supervisors evaluate and implement through regular review.",
    "Quality circles: Small groups examine recurring production defects, identify their underlying causes, and test corrections together before introducing them across the factory.",
    "Standardization: Teams document successful procedures to make results consistent, enabling new workers to follow the same process while preserving opportunities for improvement.",
]
good={"title":"Continuous improvement","points":points,"highlight":"Improve processes through practical feedback."}
thin={"title":"Kaizen","points":["Continuous improvement","Better quality","Teamwork"]}
assert content.content_issues([title,good]) == []
assert content.content_issues([title,thin]) == [2]
assert content.content_issues([title,good,good]) == [3]
assert content.preserve_depth([title,good],[title,thin])[1] == good
try:
    content.require_detailed([title,thin],2)
except ValueError:
    pass
else:
    raise AssertionError("thin content accepted")
japanese={"title":"工場改善","points":[
    "作業改善: 現場で働く担当者が毎日の作業を観察して問題を記録し、改善案をチームで検討した上で実際の工程で試験を行い結果を確認する。",
    "品質管理: 製造工程で発生した不良の原因を作業者と管理者が共同で調査し、具体的な対策を実施して再発を防ぐ手順を整備する。",
    "標準化: 改善された作業内容を共通の手順として文書化し、新しい担当者にも説明して安定した品質を維持できる仕組みを構築する。"]}
assert not content.content_issues([title,japanese])
assert images.usable_query("Japanese automobile factory assembly")
assert not images.usable_query("business team office people")
q="Japanese automobile factory assembly"
assert not images.relevance(q,"American automobile factory assembly")
assert not images.relevance(q,"Japanese garden and flowers")
assert images.relevance(q,"Japanese automobile factory assembly line") == 1
assert images.best_candidates(q,[("random office","bad"),("Japanese automobile factory assembly","good")])==["good"]
# Test actual provider adapters without any requests to the internet.
tree=ast.parse((Path(__file__).resolve().parents[1]/"app.py").read_text())
nodes={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
calls=[]
class Response:
    def __init__(self,payload=None,data=b""): self.payload=payload; self.content=data; self.headers={}
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def iter_content(self,n): yield self.content
    def raise_for_status(self): pass
    def json(self): return self.payload
def get(url, **kw):
    calls.append(url)
    if "pixabay.com/api" in url:
        return Response({"hits":[{"tags":"office, people","webformatURL":"bad"}, {"tags":"Japanese automobile factory assembly","webformatURL":"good"}]})
    if "pexels.com/v1" in url:
        return Response({"photos":[{"alt":"American automobile factory assembly","src":{"large":"bad"}}]})
    if url=="good": return Response(data=b"x"*2000)
    raise AssertionError("irrelevant photo downloaded")
ns=dict(_photo_slots=threading.BoundedSemaphore(1),MB=1048576,resources=N(bounded_chunks=lambda r,limit:r.iter_content(limit),compact_photo=lambda raw,**kw:raw),image_quality=images,requests=N(get=get),PIXABAY_API_KEY="fake",PEXELS_API_KEY="fake",safe_err=str, _ctx=threading.local(), math=math)
names=["_fetch_relevant_image","image_from_pixabay","image_from_pexels","count_lines","split_point","fit_pair","content_image_fits","content_grid_fits"]
exec(compile(ast.Module(body=[nodes[n] for n in names],type_ignores=[]),"<quality regression>","exec"),ns)
assert ns["image_from_pixabay"](q)==b"x"*2000
assert ns["image_from_pexels"](q) is None
assert "bad" not in calls
assert ns["count_lines"]("日本語"*50,18,3)>1
assert ns["count_lines"]("X"*300,18,3)>1
assert not ns["content_image_fits"]({"points":["x"*1200]*3})
assert not ns["content_grid_fits"]({"points":["x"*1200]*3})
print("PASS: explanatory depth, non-space languages, repeated content rejection, proofreading preservation, metadata ranking, no weak photo, dense layout guard")
# Test the actual Gemini orchestration: thin response is retried, not delivered.
import json
import os
import random
import re
import time
from etaqdimot.text import clean_slides, language_instruction, require_language
prompts=[]
answers=iter([[title,thin],[title,good]])
def generate(**kwargs):
    prompts.append(kwargs["contents"])
    return N(text=json.dumps(next(answers)))
class FakeClock:
    time=staticmethod(time.time)
    sleep=staticmethod(lambda _:None)
ns.update(content_quality=content, client=N(models=N(generate_content=generate)), fallback_providers=lambda:[],
          time=FakeClock(), research_topic=lambda *_:"", wiki_research=lambda *_:"",
          re=re,json=json,os=os,random=random,language_instruction=language_instruction,require_language=require_language,
          clean_slides=clean_slides, GEMINI_MODEL="mock", AI_PRIMARY="gemini",
          JOB_TIMEOUT_SEC=300,_time_left=lambda _:100,
          types=N(GenerateContentConfig=lambda **kw:kw))
exec(compile(ast.Module(body=[nodes["_generate_slide_data"]],type_ignores=[]),"<mock AI>","exec"),ns)
result=ns["_generate_slide_data"]("Japanese management",2,lang="en")
assert result[1]["points"]==points and len(prompts)==2
assert "ONE specific subtopic" in prompts[0]
print("PASS: actual generation retries thin AI output before delivery")
# If all attempts are complete but short, send the best valid deck rather than fail.
answers=iter([[title,thin],[title,thin]])
prompts.clear()
result=ns["_generate_slide_data"]("Logistika sohasi bilimlari",2,lang="auto")
assert result[1]["points"]==thin["points"] and len(prompts)==2
assert "QUALITY RETRY" in prompts[1]
assert content.require_complete(result,2)==result
for bad in [[title], [title,{"title":"Missing", "points":[]}]]:
    try:
        content.require_complete(bad,2)
    except ValueError:
        pass
    else:
        raise AssertionError("incomplete deck permitted")
# When the second provider and first provider both fail to improve, recover complete deck.
answers=iter([[title,thin],[title,thin]])
ns["fallback_providers"]=lambda:[("mock","https://example.invalid","fake","mock")]
def fallback(*args, **kwargs):
    kwargs["remember"]([title,good])
    return [title,good]
ns["fallback_slides"]=fallback
result=ns["_generate_slide_data"]("Logistika sohasi bilimlari",2,lang="auto")
assert result[1]["points"]==good["points"]
print("PASS: complete short deck recovery, bounded retries, missing-page rejection and secondary-provider quality")
