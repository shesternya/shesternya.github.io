"""Клиент Ozon Delivery API (Ozon Доставка для бизнеса).
Токен: POST https://xapi.ozon.ru/oauth/token (client_credentials). Методы: POST https://api-delivery.ozon.ru/...
Сервер Озона иногда отвечает 307 с защитной cookie — повторяем тот же POST с cookie. Повтор идёт по тому же
соединению (keep-alive): в облаке каждое новое соединение может выйти с другого IP, и cookie тогда не принимается."""
import http.client
import json
import os
import time
import urllib.parse

TOKEN_URL = "https://xapi.ozon.ru/oauth/token"
BASE = "https://api-delivery.ozon.ru"
# приложению выдан общий доступ delivery-api.all (отдельные права Озон не подтверждает)
SCOPES = ["delivery-api.all"]


class Ozon:
    def __init__(self, client_id=None, client_secret=None):
        self.cid = client_id or os.environ.get("OZON_CLIENT_ID", "")
        self.secret = client_secret or os.environ.get("OZON_CLIENT_SECRET", "")
        self.token, self.exp = None, 0
        self.timeout = 25
        self.cookies = {}
        self.conns = {}
        self.redirects = []

    def _conn(self, host, fresh=False):
        c = self.conns.get(host)
        if fresh and c:
            c.close()
            c = None
        if c is None:
            c = self.conns[host] = http.client.HTTPSConnection(host, timeout=self.timeout)
        return c

    def _once(self, host, path, data, headers):
        for attempt in range(2):
            c = self._conn(host, fresh=attempt > 0)
            try:
                c.request("POST", path, body=data, headers=headers)
                r = c.getresponse()
                return r, r.read()
            except (http.client.HTTPException, OSError):
                if attempt:
                    raise

    def _post(self, url, payload, headers):
        data = json.dumps(payload).encode()
        self.redirects = []
        for _ in range(8):
            u = urllib.parse.urlsplit(url)
            path = u.path + ("?" + u.query if u.query else "")
            h = {"Content-Type": "application/json", "Accept": "application/json", "Connection": "keep-alive", **headers}
            if self.cookies:
                h["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            r, body = self._once(u.netloc, path, data, h)
            for sc in r.headers.get_all("Set-Cookie") or []:
                kv = sc.split(";", 1)[0]
                if "=" in kv:
                    k, v = kv.split("=", 1)
                    self.cookies[k.strip()] = v.strip()
            trace = r.headers.get("x-o3-trace-id")
            if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                self.redirects.append((r.status, r.headers["Location"][:120]))
                url = urllib.parse.urljoin(url, r.headers["Location"])
                continue
            ct = r.headers.get("Content-Type", "")
            if r.status < 400 and "json" not in ct and body[:1] not in (b"{", b"["):
                return r.status, {"_bytes": body, "_type": ct}, trace
            try:
                return r.status, json.loads(body or b"{}"), trace
            except ValueError:
                return r.status, {"raw": body[:300].decode("utf-8", "replace")}, trace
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
