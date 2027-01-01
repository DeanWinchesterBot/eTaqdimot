"""Mini App URL validation, signed admin authentication and HTTP API."""
import hashlib
import hmac
import json
import threading
import time
import urllib.parse
from .security import RateLimit

def valid_api_url(value):
    try:
        p = urllib.parse.urlsplit((value or "").strip())
        return bool(p.scheme == "https" and p.hostname and not p.username and not p.password
                    and not p.query and not p.fragment)
    except ValueError:
        return False



def verify_init_data(init: str, bot_token, admin_ids):
    """Telegram Mini App initData imzosini tekshiradi; adminning ID sini qaytaradi (yoki None)."""
    try:
        if not bot_token or not isinstance(init, str) or len(init) > 8192:
            return None
        fields = urllib.parse.parse_qsl(init, keep_blank_values=True, max_num_fields=64)
        data = dict(fields)
        if len(data) != len(fields):
            return None
        got = data.pop("hash")
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(hmac.new(secret, check.encode(), hashlib.sha256).hexdigest(), got):
            return None
        age = time.time() - int(data.get("auth_date", "0"))
        if not -300 <= age <= 86400:
            return None
        uid = int(json.loads(data["user"])["id"])
        return uid if uid > 0 and (admin_ids is None or uid in admin_ids) else None
    except Exception:
        return None



def bonus_launch_token(uid, bot_token, now=None, scope="bonus"):
    """A scoped, expiring capability for keyboard Mini Apps without Telegram initData."""
    if not bot_token or int(uid)<=0: return ""
    expiry=int(time.time() if now is None else now)+86400
    value=f"{int(uid)}.{expiry}"
    mac=hmac.new(bot_token.encode(),(f"settings-{scope}-v1:"+value).encode(),hashlib.sha256).hexdigest()
    return value+"."+mac


def verify_bonus_launch(token, bot_token, now=None, scope="bonus"):
    try:
        if not bot_token or not isinstance(token,str) or len(token)>128: return None
        uid,expiry,signature=token.split(".")
        current=int(time.time() if now is None else now)
        if not 0<int(uid) or not current<=int(expiry)<=current+86400: return None
        expected=hmac.new(bot_token.encode(),(f"settings-{scope}-v1:"+uid+"."+expiry).encode(),hashlib.sha256).hexdigest()
        return int(uid) if hmac.compare_digest(expected,signature) else None
    except (ValueError,TypeError): return None


def start_api_server(port, miniapp_url, verify_init_data, dash_data, users_query, detail_query, safe_err,
                     bonus_auth=None, bonus_state=None, bonus_redeem=None, security_event=None, profile_auth=None, profile_state=None, profile_save=None):
    import http.server
    origin = ""
    if miniapp_url:
        p = urllib.parse.urlparse(miniapp_url)
        origin = f"{p.scheme}://{p.netloc}"

    event=security_event or (lambda _:None)
    rate=RateLimit(limit=60,period=60)
    slots=threading.BoundedSemaphore(8)
    class BoundedHTTPServer(http.server.ThreadingHTTPServer):
        request_queue_size=16
        daemon_threads=True
        def get_request(self):
            sock,addr=super().get_request()
            sock.settimeout(8)
            return sock,addr
        def process_request(self,request,client_address):
            if not slots.acquire(blocking=False):
                event("api_busy")
                try:request.settimeout(.2);request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                except OSError:pass
                self.shutdown_request(request);return
            try:super().process_request(request,client_address)
            except Exception:
                slots.release();self.shutdown_request(request);raise
        def handle_error(self,request,client_address):
            event("api_invalid")
        def process_request_thread(self,request,client_address):
            try:super().process_request_thread(request,client_address)
            finally:slots.release()

    class H(http.server.BaseHTTPRequestHandler):
        server_version="eTaqdimot"
        sys_version=""
        def _request_valid(self):
            supplied=self.headers.get("Origin","")
            if len(self.path)>2048 or (supplied and supplied!=origin) or any(len(self.headers.get_all(k,[]))>1 for k in ("X-Init-Data","X-Bonus-Token","Content-Length","Origin")):
                event("api_invalid");self._send(400,{"error":"invalid"});return False
            return True
        def _authorized(self,uid):
            if uid is None:
                event("api_auth");self._send(403,{"error":"auth"});return False
            if not rate.allow(uid):
                event("api_rate");self._send(429,{"error":"rate"});return False
            return True
        def log_message(self, *a):
            pass

        def _send(self, code, obj=None):
            body = json.dumps(obj, ensure_ascii=False).encode() if obj is not None else b""
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", origin or "null")
            self.send_header("Access-Control-Allow-Headers", "X-Init-Data, X-Bonus-Token, Content-Type" if bonus_auth else "X-Init-Data")
            self.send_header("Vary", "Origin")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'")
            self.send_header("X-Frame-Options","DENY")
            self.send_header("Connection","close")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS" if bonus_auth else "GET, OPTIONS")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            if self._request_valid(): self._send(204)

        def do_GET(self):
            if not self._request_valid(): return
            u = urllib.parse.urlparse(self.path)
            if u.path == "/api/ping":
                return self._send(200, {"ok": True})
            if u.path == "/api/profile" and profile_auth:
                uid=profile_auth(self.headers.get("X-Init-Data",""),self.headers.get("X-Bonus-Token",""))
                if not self._authorized(uid): return
                try:
                    state=profile_state(uid)
                    return self._send(200,state) if state is not None else self._send(403,{"error":"auth"})
                except Exception as e:
                    print("Profile API xatosi:",safe_err(e,100))
                    return self._send(500,{"error":"server"})
            if u.path == "/api/bonus" and bonus_auth:
                uid = bonus_auth(self.headers.get("X-Init-Data",""),self.headers.get("X-Bonus-Token",""))
                if not self._authorized(uid): return
                try:
                    state=bonus_state(uid)
                    return self._send(200,state) if state is not None else self._send(403,{"error":"auth"})
                except Exception as e:
                    print("Bonus API xatosi:",safe_err(e,100))
                    return self._send(500,{"error":"server"})
            if not self._authorized(verify_init_data(self.headers.get("X-Init-Data",""))): return
            try:
                pairs=urllib.parse.parse_qsl(u.query, max_num_fields=16)
                qs=dict(pairs)
                if len(qs)!=len(pairs):raise ValueError()
                page=int(qs.get("page",0));size=int(qs.get("size",20));blocked=int(qs.get("blocked",0))
                if not 0<=page<=10000 or not 1<=size<=50 or blocked not in (0,1):raise ValueError()
            except ValueError:
                event("api_invalid");return self._send(400,{"error":"invalid"})
            try:
                if u.path == "/api/dash":
                    return self._send(200, dash_data())
                if u.path == "/api/detail":
                    return self._send(200, detail_query(qs.get("kind", ""), page, size))
                if u.path == "/api/users":
                    return self._send(200, users_query(page, size,
                                                       qs.get("q", "")[:40], blocked))
            except Exception as e:
                print("API xatosi:", safe_err(e, 100))
                return self._send(500, {"error": "xato"})
            self._send(404, {"error": "topilmadi"})

        def do_POST(self):
            if not self._request_valid(): return
            route=urllib.parse.urlparse(self.path).path
            profile=route=="/api/profile" and profile_auth
            if not profile and (route != "/api/bonus/redeem" or not bonus_auth):
                return self._send(404, {"error":"not_found"})
            uid=(profile_auth if profile else bonus_auth)(self.headers.get("X-Init-Data",""),self.headers.get("X-Bonus-Token",""))
            if not self._authorized(uid): return
            try:
                if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/json":
                    event("api_invalid");return self._send(400,{"error":"invalid"})
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=(2048 if profile else 512): return self._send(400,{"error":"invalid"})
                self.connection.settimeout(5)
                body=json.loads(self.rfile.read(length))
                if profile:
                    if not isinstance(body,dict) or set(body)!={"name","organization"}: return self._send(400,{"error":"invalid"})
                    result=profile_save(uid,body)
                    return self._send(200,result) if result is not None else self._send(403,{"error":"auth"})
                code=body.get("code") if isinstance(body,dict) else None
                if not isinstance(code,str) or not 1<=len(code.strip())<=64:
                    return self._send(400,{"error":"invalid"})
                result=bonus_redeem(uid,code)
                return self._send(200,result) if result is not None else self._send(403,{"error":"auth"})
            except (ValueError,UnicodeError,TimeoutError):
                return self._send(400,{"error":"invalid"})
            except Exception as e:
                print("Promo API xatosi:",safe_err(e,100))
                return self._send(500,{"error":"server"})

    srv = BoundedHTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("Mini App API ishga tushdi, port:", srv.server_port)
    return srv

