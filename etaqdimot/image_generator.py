"""Optional remote FLUX fallback. No local model, no image prompts containing author/user IDs."""
import base64
import json
import os
import re
import time
from . import resources

MODEL = "@cf/black-forest-labs/flux-1-schnell"
def configured():
    return bool(re.fullmatch(r"[a-fA-F0-9]{32}", os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip())
                and os.environ.get("CLOUDFLARE_API_TOKEN", "").strip())

class Generator:
    def __init__(self, requests, reserve, error):
        self.requests, self.reserve, self.error = requests, reserve, error
        self.account = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip()
        self.token = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()

    def __call__(self, item, topic, query, entity, path, deadline):
        if deadline - time.monotonic() < 8 or not self.reserve():
            return None
        # Documentary identity remains in real-photo search. Generated pictures are explicitly illustrative.
        subject = str(query or item.get("title") or topic)[:180]
        prompt = ("Create one tasteful editorial educational illustration, not a slide, for this specific subject: "
                  + subject + ". Context: " + str(topic)[:120] + ". Show a concrete relevant object or concept. "
                  "No text or logos. Avoid invented documentary evidence, identifiable portraits of real people, "
                  "or purportedly accurate historical artifacts or maps. Use a clearly illustrative visual style.")
        try:
            remaining = max(1, min(22, deadline-time.monotonic()-2))
            url = f"https://api.cloudflare.com/client/v4/accounts/{self.account}/ai/run/{MODEL}"
            with self.requests.post(url, headers={"Authorization":f"Bearer {self.token}"},
                                    json={"prompt": prompt, "steps":4}, stream=True,
                                    timeout=(5,remaining), allow_redirects=False) as r:
                if r.status_code != 200:
                    print(f"AI rasm: Cloudflare HTTP {r.status_code}")
                    return None
                raw = b"".join(resources.bounded_chunks(r, 6*1024*1024))
            obj = json.loads(raw)
            if obj.get("success") is False:
                return None
            encoded = (obj.get("result") or {}).get("image")
            if not isinstance(encoded,str):
                return None
            data = resources.compact_photo(base64.b64decode(encoded,validate=True),max_side=850)
            with open(path,"wb") as f:
                f.write(data)
            with open(path+".json","w",encoding="utf-8") as f:
                json.dump({"generated":True,"title":subject,"artist":"FLUX.1 schnell","license":"AI illustration","source":"Cloudflare Workers AI","license_url":""},f)
            return path
        except Exception as e:
            print("AI rasm xatosi:",self.error(e,100))
            return None
