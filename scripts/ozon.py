"""Клиент Ozon Delivery API (Ozon Доставка для бизнеса).
Токен: POST https://xapi.ozon.ru/oauth/token (client_credentials). Методы: POST https://api-delivery.ozon.ru/...
Сервер Озона иногда отвечает 302/307 с cookie (защита) — повторяем тот же POST с cookie."""
import json
import os
import urllib.parse
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

TOKEN_URL = "https://xapi.ozon.ru/oauth/token"
BASE = "https://api-delivery.ozon.ru"
# приложению выдан общий доступ delivery-api.all (отдельные права Озон не подтверждает)
SCOPES = ["delivery-api.all"]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class Ozon:
    def __init__(self, client_id=None, client_secret=None):
        self.cid = client_id or os.environ.get("OZON_CLIENT_ID", "")
        self.secret = client_secret or os.environ.get("OZON_CLIENT_SECRET", "")
        self.jar = CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), NoRedirect())
        self.token, self.exp = None, 0
        self.timeout = 25

    def _post(self, url, payload, headers):
        data = json.dumps(payload).encode()
        self.redirects = []
        for _ in range(4):
            req = urllib.request.Request(url, data=data, method="POST",
                                         headers={"Content-Type": "application/json", "Accept": "application/json", **headers})
            try:
                with self.op.open(req, timeout=self.timeout) as r:
                    body = r.read()
                    ct = r.headers.get("Content-Type", "")
                    if "json" not in ct and body[:1] not in (b"{", b"["):
                        return r.status, {"_bytes": body, "_type": ct}, r.headers.get("x-o3-trace-id")
                    return r.status, json.loads(body or b"{}"), r.headers.get("x-o3-trace-id")
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                    self.redirects.append((e.code, e.headers.get("Location", "")[:200], [c[:60] for c in e.headers.get_all("Set-Cookie") or []]))
                    url = urllib.parse.urljoin(url, e.headers["Location"])
                    continue
                body = e.read()
                try:
                    return e.code, json.loads(body or b"{}"), e.headers.get("x-o3-trace-id")
                except ValueError:
                    return e.code, {"raw": body[:300].decode("utf-8", "replace")}, e.headers.get("x-o3-trace-id")
        return 599, {"error": "too many redirects"}, None

    def auth(self, scopes=None):
        code, j, _ = self._post(TOKEN_URL, {"client_id": self.cid, "client_secret": self.secret,
                                            "grant_type": "client_credentials", "scope": scopes or SCOPES}, {})
        if code != 200 or "access_token" not in j:
            raise RuntimeError(f"токен не выдан: HTTP {code} {json.dumps(j, ensure_ascii=False)[:300]}")
        self.token = j["access_token"]
        exp = int(j.get("expires_in") or 3600)
        self.exp = exp if exp > 1_000_000_000 else time.time() + exp
        return j

    def call(self, path, payload=None, headers=None):
        if not self.token or time.time() > self.exp - 300:
            self.auth()
        code, j, trace = self._post(BASE + path, payload or {}, {"Authorization": "Bearer " + self.token, **(headers or {})})
        if code == 401:
            self.auth()
            code, j, trace = self._post(BASE + path, payload or {}, {"Authorization": "Bearer " + self.token, **(headers or {})})
        return code, j, trace

