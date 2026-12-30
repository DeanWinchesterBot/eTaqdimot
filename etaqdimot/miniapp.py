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
        return uid if uid in admin_ids else None
    except Exception:
        return None



def start_api_server(port, miniapp_url, verify_init_data, dash_data, users_query, detail_query, safe_err):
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
            self.send_header("Access-Control-Allow-Headers", "X-Init-Data")
            self.send_header("Vary", "Origin")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self._send(204)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path == "/api/ping":
                return self._send(200, {"ok": True})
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

    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("Mini App API ishga tushdi, port:", srv.server_port)
    return srv

