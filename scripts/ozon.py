"""Клиент Ozon Delivery API (Ozon Доставка для бизнеса).
Токен: POST https://xapi.ozon.ru/oauth/token (client_credentials). Методы: POST https://api-delivery.ozon.ru/...
Сервер Озона иногда отвечает 302/307 с cookie (защита) — повторяем тот же POST с cookie."""
import json
import os
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar

TOKEN_URL = "https://xapi.ozon.ru/oauth/token"
BASE = "https://api-delivery.ozon.ru"
SCOPES = ["delivery-api.delivery", "delivery-api.delivery-point", "delivery-api.order", "delivery-api.posting",
          "delivery-api.return", "delivery-api.shipment-method", "delivery-api.dropoff-point", "delivery-api.return-point"]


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

    def _post(self, url, payload, headers):
        data = json.dumps(payload).encode()
        for _ in range(4):
            req = urllib.request.Request(url, data=data, method="POST",
                                         headers={"Content-Type": "application/json", "Accept": "application/json", **headers})
            try:
                with self.op.open(req, timeout=25) as r:
                    body = r.read()
                    return r.status, json.loads(body or b"{}"), r.headers.get("x-o3-trace-id")
            except urllib.error.HTTPError as e:
                if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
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

    def call(self, path, payload=None):
        if not self.token or time.time() > self.exp - 300:
            self.auth()
        code, j, trace = self._post(BASE + path, payload or {}, {"Authorization": "Bearer " + self.token})
        if code == 401:
            self.auth()
            code, j, trace = self._post(BASE + path, payload or {}, {"Authorization": "Bearer " + self.token})
        return code, j, trace


import urllib.parse  # noqa: E402  (нужен для urljoin выше)
