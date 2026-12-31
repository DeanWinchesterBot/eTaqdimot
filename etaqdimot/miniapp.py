"""Mini App URL validation, signed admin authentication and HTTP API."""
import hashlib
import hmac
import json
import threading
import time
import urllib.parse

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



def bonus_launch_token(uid, bot_token, now=None):
    """A scoped, expiring capability for keyboard Mini Apps without Telegram initData."""
    if not bot_token or int(uid)<=0: return ""
    expiry=int(time.time() if now is None else now)+86400
    value=f"{int(uid)}.{expiry}"
    mac=hmac.new(bot_token.encode(),("settings-bonus-v1:"+value).encode(),hashlib.sha256).hexdigest()
    return value+"."+mac


def verify_bonus_launch(token, bot_token, now=None):
    try:
        if not bot_token or not isinstance(token,str) or len(token)>128: return None
        uid,expiry,signature=token.split(".")
        current=int(time.time() if now is None else now)
        if not 0<int(uid) or not current<=int(expiry)<=current+86400: return None
        expected=hmac.new(bot_token.encode(),("settings-bonus-v1:"+uid+"."+expiry).encode(),hashlib.sha256).hexdigest()
        return int(uid) if hmac.compare_digest(expected,signature) else None
    except (ValueError,TypeError): return None


def start_api_server(port, miniapp_url, verify_init_data, dash_data, users_query, detail_query, safe_err,
                     bonus_auth=None, bonus_state=None, bonus_redeem=None):
    import http.server
    origin = ""
    if miniapp_url:
        p = urllib.parse.urlparse(miniapp_url)
        origin = f"{p.scheme}://{p.netloc}"

    class H(http.server.BaseHTTPRequestHandler):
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
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS" if bonus_auth else "GET, OPTIONS")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self._send(204)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path == "/api/ping":
                return self._send(200, {"ok": True})
            if u.path == "/api/bonus" and bonus_auth:
                uid = bonus_auth(self.headers.get("X-Init-Data",""),self.headers.get("X-Bonus-Token",""))
                if uid is None: return self._send(403,{"error":"auth"})
                try:
                    state=bonus_state(uid)
                    return self._send(200,state) if state is not None else self._send(403,{"error":"auth"})
                except Exception as e:
                    print("Bonus API xatosi:",safe_err(e,100))
                    return self._send(500,{"error":"server"})
            if verify_init_data(self.headers.get("X-Init-Data", "")) is None:
                return self._send(403, {"error": "ruxsat yo'q"})
            qs = dict(urllib.parse.parse_qsl(u.query))
            try:
                if u.path == "/api/dash":
                    return self._send(200, dash_data())
                if u.path == "/api/detail":
                    return self._send(200, detail_query(qs.get("kind", ""), int(qs.get("page", 0)), int(qs.get("size", 20))))
                if u.path == "/api/users":
                    return self._send(200, users_query(int(qs.get("page", 0)), int(qs.get("size", 20)),
                                                       qs.get("q", ""), int(qs.get("blocked", 0))))
            except Exception as e:
                print("API xatosi:", safe_err(e, 100))
                return self._send(500, {"error": "xato"})
            self._send(404, {"error": "topilmadi"})

        def do_POST(self):
            if urllib.parse.urlparse(self.path).path != "/api/bonus/redeem" or not bonus_auth:
                return self._send(404, {"error":"not_found"})
            uid=bonus_auth(self.headers.get("X-Init-Data",""),self.headers.get("X-Bonus-Token",""))
            if uid is None: return self._send(403,{"error":"auth"})
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=512: return self._send(400,{"error":"invalid"})
                self.connection.settimeout(5)
                body=json.loads(self.rfile.read(length))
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

    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("Mini App API ishga tushdi, port:", srv.server_port)
    return srv

