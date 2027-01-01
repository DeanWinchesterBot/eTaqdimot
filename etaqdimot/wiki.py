"""Process-wide Wikimedia rate-limit gate, shared by research and photo search."""
import threading
import time

class Gate:
    def __init__(self, clock=time):
        self.clock=clock
        self.lock=threading.Lock()
        self.until=0.0

    def blocked(self):
        return self.clock.monotonic()<self.until

    def get(self,http,url,**kw):
        # Serialize API requests so a single 429 prevents the other photo workers
        # from immediately hammering the same limited Wikimedia service.
        with self.lock:
            if self.blocked():
                return None
            response=http.get(url,**kw)
            if getattr(response,"status_code",None)==429:
                try: wait=int(response.headers.get("Retry-After","600"))
                except (ValueError,TypeError): wait=600
                wait=max(600,min(wait,3600))
                self.until=self.clock.monotonic()+wait
                print(f"Wikimedia 429: {wait} soniya tanaffus; boshqa manbalarga o'tildi")
                if hasattr(response,"close"):
                    response.close()
                return None
            return response

gate=Gate()
