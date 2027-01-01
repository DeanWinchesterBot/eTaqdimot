"""Optional remote FLUX fallback. No local model, no image prompts containing author/user IDs."""
import base64
import json
import os
import re
import time
import threading
from . import resources

MODEL = "@cf/black-forest-labs/flux-1-schnell"
DAILY_LIMIT = 100
STEPS = 4
# At 1024x1024: 4.8*4 tiles + 9.6*4 steps = 57.6 neurons.
# Keep a conservative shared allocation, not a claim of actual provider usage.
def adaptive_limit(remaining):
    if remaining <= 0: return 0
    if remaining <= 10: return 1
    if remaining <= 30: return 2
    if remaining <= 70: return 4
    return 8

_cooldowns = {}
_cooldown_lock = threading.Lock()

def configured():
    return bool(re.fullmatch(r"[a-fA-F0-9]{32}", os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip())
                and os.environ.get("CLOUDFLARE_API_TOKEN", "").strip())

class Generator:
    def __init__(self, requests, reserve, error, available=None, exhausted=None):
        self.requests, self.reserve, self.error = requests, reserve, error
        self.available, self.exhausted = available, exhausted
        self.account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
        self.token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()

    def _cooling(self):
        with _cooldown_lock:
            return _cooldowns.get(self.account, 0) > time.monotonic()

    def deck_limit(self):
        return 0 if self._cooling() else adaptive_limit(self.available() if self.available else DAILY_LIMIT)

    def _http_failure(self, response):
        status = response.status_code
        if status not in (401, 403, 429, 500, 502, 503, 504): return
        delay = 600 if status in (401, 403) else 60 if status == 429 else 30
        if status == 429:
            try:
                obj = json.loads(b"".join(resources.bounded_chunks(response, 16384)))
                codes = {str(x.get("code")) for x in obj.get("errors", []) if isinstance(x, dict)}
                if "3036" in codes and self.exhausted:
                    self.exhausted()  # actual account quota, stop until next UTC day
            except Exception:
                pass
        with _cooldown_lock:
            _cooldowns[self.account] = time.monotonic() + delay

    def __call__(self, item, topic, query, entity, path, deadline):
        if deadline - time.monotonic() < 8 or self._cooling() or not self.reserve():
            return None
        # Documentary identity remains in real-photo search. Generated pictures are explicitly illustrative.
        subject = str(query or item.get("title") or topic)[:180]
        prompt = ("Create a highly photorealistic editorial image for an educational presentation, not a slide, of this specific subject: "
                  + subject + ". Context: " + str(topic)[:120] + ". Show the concrete subject in a realistic environment, natural light, accurate physical textures, realistic proportions, professional documentary-style photography, sharp detail. "
                  "No text or logos. Avoid invented documentary evidence, identifiable portraits of real people, "
                  "or purportedly accurate historical artifacts or maps. For historical topics use a plausible staged reconstruction or contextual scene, not a fake archival photo. No cartoon, anime, vector art, painting, plastic 3D render or exaggerated illustration.")
        try:
            remaining = max(1, min(16, deadline-time.monotonic()-2))
            url = f"https://api.cloudflare.com/client/v4/accounts/{self.account}/ai/run/{MODEL}"
            with self.requests.post(url, headers={"Authorization":f"Bearer {self.token}"},
                                    json={"prompt": prompt, "steps":STEPS}, stream=True,
                                    timeout=(3,remaining), allow_redirects=False) as r:
                if r.status_code != 200:
                    print(f"AI rasm: Cloudflare HTTP {r.status_code}")
                    self._http_failure(r)
                    return None
                raw = b"".join(resources.bounded_chunks(r, 6*1024*1024))
            if raw.startswith((b"\xff\xd8",b"\x89PNG\r\n\x1a\n",b"RIFF")):
                image_bytes=raw
            else:
                obj = json.loads(raw)
                if obj.get("success") is False:return None
                encoded = (obj.get("result") or {}).get("image")
                if not isinstance(encoded,str):return None
                image_bytes=base64.b64decode(encoded,validate=True)
            data = resources.compact_photo(image_bytes,max_side=850)
            with open(path,"wb") as f:
                f.write(data)
            with open(path+".json","w",encoding="utf-8") as f:
                json.dump({"generated":True,"title":subject,"artist":"FLUX.1 schnell","license":"AI illustration","source":"Cloudflare Workers AI","license_url":""},f)
            return path
        except Exception as e:
            print("AI rasm xatosi:",self.error(e,100))
            return None
