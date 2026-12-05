"""
API магазина «Шестерня» — функция Yandex Cloud Functions за API Gateway.

Публичные маршруты (для покупателей):
  GET  /api/health                 проверка работы
  GET  /api/products               краткие карточки товаров (без закупочных цен)
  GET  /api/products/{id}          полная карточка: фото, характеристики, описание
  GET  /api/promo/{CODE}           проверка промокода
  POST /api/order/track            {order, phone} -> статус заказа для покупателя
  POST /api/delivery/quote         {phone, pvz, items, promo} -> стоимость доставки Ozon до пункта выдачи
  POST /api/order                  оформление заказа (цены и доставка пересчитываются на сервере)
  GET  /api/chat/{cid}             сообщения чата покупателя (cid — случайный ключ из браузера)
  POST /api/chat/{cid}             сообщение покупателя в чат
  POST /api/review/check           {order, phone} -> товары заказа, на которые можно оставить отзыв
  POST /api/review                 отзыв (уходит на модерацию)
  GET  /api/reviews[?sku=]         опубликованные отзывы
  POST /api/review/photo           фото к отзыву (пересохраняется без метаданных)
  GET  /api/photo/{id}             фото отзыва
  POST /api/hit                    счётчики посещений (без cookie и IP)

Маршруты пульта (нужен вход по паролю):
  POST   /api/login                {password} -> {token}
  GET    /api/c/{col}              все документы коллекции
  PUT    /api/c/{col}/{id}         записать документ
  PATCH  /api/c/{col}/{id}         дополнить документ
  DELETE /api/c/{col}/{id}         удалить документ
  POST   /api/c/{col}/_batch       записать или удалить много документов разом
  POST   /api/c/chats/{cid}/_reply ответ продавца в чат
  POST   /api/c/orders/{id}/_ozon  {action: create|approve|label|sync|cancel} — отправление Ozon

Данные хранятся в YDB (сервер в России) в одной таблице docs(col, id, data, updated).
Без переменной YDB_ENDPOINT используется память процесса (для локальной проверки).
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import urllib.parse
import urllib.error
import urllib.request
from datetime import datetime, timezone

ADMIN_COLS = {"products", "promos", "orders", "costs", "settings", "meta", "reviews", "chats", "stats", "photos"}
ALLOWED_ORIGINS = {
    o.strip() for o in os.environ.get(
        "ALLOWED_ORIGINS", "https://shesternya.github.io,http://localhost:8765"
    ).split(",") if o.strip()
}
TOKEN_DAYS = 30
SKU_ID = re.compile(r"[^A-Za-z0-9_.-]")


# ---------------------------------------------------------------- хранилище
class MemoryStore:
    def __init__(self):
        self.d = {}

    def list(self, col):
        return [(i, json.loads(v)) for (c, i), v in sorted(self.d.items()) if c == col]

    def page(self, col, after, n):
        return [(i, json.loads(v)) for (c, i), v in sorted(self.d.items()) if c == col and i > after][:n]

    def get(self, col, id_):
        v = self.d.get((col, id_))
        return json.loads(v) if v is not None else None

    def put(self, col, id_, data):
        self.d[(col, id_)] = json.dumps(data, ensure_ascii=False)

    def delete(self, col, id_):
        self.d.pop((col, id_), None)


class YdbStore:
    def __init__(self):
        import ydb
        import ydb.iam
        self.ydb = ydb
        driver = ydb.Driver(
            endpoint=os.environ["YDB_ENDPOINT"],
            database=os.environ["YDB_DATABASE"],
            credentials=ydb.iam.MetadataUrlCredentials(),
        )
        driver.wait(fail_fast=True, timeout=10)
        self.pool = ydb.QuerySessionPool(driver)
        self.pool.execute_with_retries(
            "CREATE TABLE IF NOT EXISTS docs ("
            " col Utf8, id Utf8, data Utf8, updated Int64,"
            " PRIMARY KEY (col, id))"
        )

    def _q(self, sql, params):
        U = self.ydb.PrimitiveType.Utf8
        I = self.ydb.PrimitiveType.Int64
        U64 = self.ydb.PrimitiveType.Uint64
        typed = {k: (v, (U64 if k == "$n" else I) if isinstance(v, int) else U) for k, v in params.items()}
        rows = []
        for rs in self.pool.execute_with_retries(sql, typed):
            rows.extend(rs.rows)
        return rows

    def list(self, col):
        rows = self._q(
            "DECLARE $col AS Utf8; SELECT id, data FROM docs WHERE col = $col ORDER BY id;",
            {"$col": col},
        )
        return [(r["id"], json.loads(r["data"])) for r in rows]

    def page(self, col, after, n):
        rows = self._q(
            "DECLARE $col AS Utf8; DECLARE $after AS Utf8; DECLARE $n AS Uint64;"
            " SELECT id, data FROM docs WHERE col = $col AND id > $after ORDER BY id LIMIT $n;",
            {"$col": col, "$after": after, "$n": n},
        )
        return [(r["id"], json.loads(r["data"])) for r in rows]

    def get(self, col, id_):
        rows = self._q(
            "DECLARE $col AS Utf8; DECLARE $id AS Utf8;"
            " SELECT data FROM docs WHERE col = $col AND id = $id;",
            {"$col": col, "$id": id_},
        )
        return json.loads(rows[0]["data"]) if rows else None

    def put(self, col, id_, data):
        self._q(
            "DECLARE $col AS Utf8; DECLARE $id AS Utf8; DECLARE $data AS Utf8; DECLARE $u AS Int64;"
            " UPSERT INTO docs (col, id, data, updated) VALUES ($col, $id, $data, $u);",
            {"$col": col, "$id": id_, "$data": json.dumps(data, ensure_ascii=False),
             "$u": int(time.time() * 1000)},
        )

    def delete(self, col, id_):
        self._q(
            "DECLARE $col AS Utf8; DECLARE $id AS Utf8;"
            " DELETE FROM docs WHERE col = $col AND id = $id;",
            {"$col": col, "$id": id_},
        )


_store = None


def store():
    global _store
    if _store is None:
        _store = YdbStore() if os.environ.get("YDB_ENDPOINT") else MemoryStore()
    return _store


# ---------------------------------------------------------------- стартовые карточки
def seed_if_empty():
    s = store()
    if s.get("meta", "seeded"):
        return
    if not s.list("products"):
        path = os.path.join(os.path.dirname(__file__), "seed.json")
        if os.path.exists(path):
            for i, p in enumerate(json.load(open(path, encoding="utf-8"))):
                p.setdefault("order", i + 1)
                p.setdefault("active", True)
                s.put("products", p["id"], p)
    s.put("meta", "seeded", {"at": now_iso()})


# ---------------------------------------------------------------- вход в пульт
def _token_key():
    return hashlib.sha256((os.environ.get("ADMIN_PASSWORD_SHA256", "") + "|shesternya-token").encode()).digest()


def make_token():
    exp = int(time.time()) + TOKEN_DAYS * 86400
    sig = hmac.new(_token_key(), str(exp).encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"


def check_token(tok):
    if not tok or "." not in tok or not os.environ.get("ADMIN_PASSWORD_SHA256"):
        return False
    exp, sig = tok.split(".", 1)
    if not exp.isdigit() or int(exp) < time.time():
        return False
    good = hmac.new(_token_key(), exp.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(good, sig)


# ---------------------------------------------------------------- помощники
def now_iso():
    return datetime.now(timezone.utc).isoformat()


def resp(code, body, origin=None):
    h = {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"}
    if origin in ALLOWED_ORIGINS:
        h.update({
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Max-Age": "86400",
            "Vary": "Origin",
        })
    return {"statusCode": code, "headers": h, "body": json.dumps(body, ensure_ascii=False)}


def err(code, msg, origin):
    return resp(code, {"error": msg}, origin)


def public_product(p):
    return {k: v for k, v in p.items() if k not in ("cost",)}


LITE_DROP = ("cost", "specs", "source", "updatedAt", "rrc")


def admin_lite(p):
    out = {k: v for k, v in p.items() if k not in ("specs",)}
    if isinstance(out.get("desc"), str) and len(out["desc"]) > 200:
        out["desc"] = out["desc"][:200]
    out["_lite"] = True
    return out


def lite_product(p):
    """Краткая карточка для общего списка: без характеристик, описание укорочено."""
    out = {k: v for k, v in p.items() if k not in LITE_DROP}
    if isinstance(out.get("desc"), str) and len(out["desc"]) > 160:
        out["desc"] = out["desc"][:157].rsplit(" ", 1)[0] + "…"
    if isinstance(out.get("imgs"), list):
        out["imgs"] = out["imgs"][:1]
    out["full"] = bool(p.get("specs")) or len(p.get("desc") or "") > 160 or len(p.get("imgs") or []) > 1
    return out


def products_for(skus):
    """Карточки нужных товаров по артикулам: читаем по id (артикул с «-» вместо «/»), а не весь каталог."""
    s, out = store(), {}
    skus = {str(x) for x in skus if x}
    for sku in list(skus)[:100]:
        p = s.get("products", re.sub(r"[^A-Za-z0-9_.-]", "-", sku))
        if p and p.get("sku") == sku:
            out[sku] = p
    if skus - set(out):   # нестандартный id — запасной путь через полный список
        full = {p.get("sku"): p for _, p in s.list("products")}
        out.update({k: full[k] for k in skus - set(out) if k in full})
    return out


def promo_valid(p):
    if not p or not p.get("active"):
        return False
    exp = p.get("expires")
    if exp:
        try:
            if datetime.fromisoformat(exp + "T23:59:59+04:00") < datetime.now(timezone.utc):
                return False
        except ValueError:
            pass
    return True


def notify_via_github(text):
    """Telegram недоступен из российских дата-центров, поэтому уведомление передаётся
    в GitHub Actions (задача notify.yml), а оттуда уходит в Telegram. Персональных данных в тексте нет."""
    gh, repo = os.environ.get("GH_NOTIFY_TOKEN"), os.environ.get("GH_REPO", "shesternya/shesternya.github.io")
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{repo}/dispatches",
            data=json.dumps({"event_type": "notify", "client_payload": {"text": text[:3500]}}).encode(),
            headers={"Authorization": "Bearer " + gh, "Accept": "application/vnd.github+json",
                     "User-Agent": "shesternya-api", "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=8) as r:
            r.read()
        return None
    except urllib.error.HTTPError as e:
        msg = f"GitHub ответил {e.code}: {e.read()[:200]!r}"
    except Exception as e:
        msg = f"GitHub: {type(e).__name__}: {e}"
    print("NOTIFY_ERROR", msg)
    return msg


def notify_telegram(text):
    """Отправляет уведомление продавцу. Возвращает None или текст ошибки (для диагностики)."""
    if os.environ.get("GH_NOTIFY_TOKEN"):
        return notify_via_github(text)
    tok, chat = os.environ.get("TG_BOT_TOKEN"), os.environ.get("TG_CHAT_ID")
    if tok and not chat:
        try:
            chat = (store().get("meta", "telegram") or {}).get("chat_id")
        except Exception as e:
            return "нет доступа к базе: " + repr(e)
    if not tok or not chat:
        return "не настроен бот или чат"
    t0 = time.time()
    try:
        data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
        with urllib.request.urlopen(f"https://api.telegram.org/bot{tok}/sendMessage", data=data, timeout=8) as r:
            r.read()
        return None
    except urllib.error.HTTPError as e:
        msg = f"Telegram ответил {e.code}: {e.read()[:200]!r}"
    except Exception as e:
        msg = f"{type(e).__name__}: {e} за {time.time() - t0:.1f} с"
    print("TELEGRAM_ERROR", msg.replace(tok, "***"))
    return msg.replace(tok, "***")


def rub(n):
    return f"{round(n):,}".replace(",", " ") + " ₽"


# ---------------------------------------------------------------- заказ
def create_order(body):
    s = store()
    items_in = body.get("items") or []
    if not isinstance(items_in, list) or not items_in or len(items_in) > 50:
        return 400, {"error": "Корзина пуста"}
    cust = body.get("customer") or {}
    name = str(cust.get("name", "")).strip()[:80]
    phone = re.sub(r"[^\d+]", "", str(cust.get("phone", "")))[:20]
    pvz = str(cust.get("pvz", "")).strip()[:200]
    dlv = body.get("delivery") if isinstance(body.get("delivery"), dict) else {}
    pvz_id = str(dlv.get("pvzId") or "")
    if not name or len(re.sub(r"\D", "", phone)) < 10:
        return 400, {"error": "Укажите имя и телефон"}
    if body.get("consent") is not True:
        return 400, {"error": "Нужно согласие на обработку персональных данных"}

    products = products_for([it.get("sku") for it in (body.get("items") or []) if isinstance(it, dict)])
    costs = dict(s.list("costs"))
    items = []
    for it in items_in:
        p = products.get(str(it.get("sku", "")))
        qty = int(it.get("qty") or 0)
        if not p or p.get("active") is False or qty < 1 or qty > 99:
            return 400, {"error": "Товар недоступен, обновите страницу"}
        c = (costs.get(p["id"]) or {}).get("cost")
        items.append({"sku": p["sku"], "name": p["name"], "qty": qty, "price": p["price"],
                      "cost": c if isinstance(c, (int, float)) and c > 0 else None})
    subtotal = sum(i["price"] * i["qty"] for i in items)
    code = str(body.get("promo") or "").strip().upper()
    percent = 0
    if code:
        pr = s.get("promos", code) if re.fullmatch(r"[A-Z0-9]{3,20}", code) else None
        if not promo_valid(pr):
            return 400, {"error": "Промокод не действует"}
        percent = max(0, min(50, int(pr.get("percent", 0))))
    discount = round(subtotal * percent / 100)

    ship, ozon_info = None, None
    if PVZ_ID.fullmatch(pvz_id) and body.get("quick") is not True:
        lines = order_lines([{"sku": i["sku"], "qty": i["qty"]} for i in items], products)
        q = delivery_quote(norm_phone(phone), pvz_id, lines, subtotal - discount)
        if q.get("code") == "no_account":
            return 400, {"error": q["error"]}
        ozon_info = {"pvzId": pvz_id, "pvzAddr": str(dlv.get("pvzAddr") or pvz)[:200], "bulky": q.get("bulky", False)}
        if q.get("ok"):
            ship = q["price"]
            ozon_info["quote"] = {"cost": q["cost"], "price": q["price"], "days": q.get("days"), "at": now_iso()}

    oid = str(body.get("id") or "")
    if not re.fullmatch(r"S\d{6}-[A-Z0-9]{4}", oid) or s.get("orders", oid):
        oid = "S" + datetime.now(timezone.utc).strftime("%y%m%d") + "-" + secrets.token_hex(2).upper()
    order = {
        "id": oid, "createdAt": now_iso(), "channel": "site", "items": items,
        "subtotal": subtotal, "promo": code or None, "discount": discount,
        "total": subtotal - discount + (ship or 0), "shipping": ship,
        "delivery": (ozon_info or {}).get("quote", {}).get("cost", 0), "status": "new", "returnCost": 0,
        "customer": {"name": name, "phone": phone, "pvz": pvz},
        "quick": body.get("quick") is True,
        "consent": {"at": now_iso(), "doc": "privacy.html"},
    }
    if ozon_info:
        order["ozon"] = ozon_info
    s.put("orders", oid, order)
    head = "🧪 Автопроверка сайта, заказ удалён" if name.startswith("ТЕСТ автопроверка") else ("⚡ Заказ в 1 клик — перезвоните покупателю" if body.get("quick") is True else "🛒 Новый заказ")
    lines = "\n".join(f"• {i['name']} × {i['qty']}" for i in items)
    if ozon_info:
        lines += "\nДоставка Ozon: " + ("уточнить" if ship is None else ("бесплатно" if ship == 0 else rub(ship))) + (" · КГТ" if ozon_info.get("bulky") else "")
    notify_telegram(f"{head} {oid} на {rub(order['total'])}\n{lines}\nОткрыть: https://shesternya.github.io/admin.html#order=" + oid)
    return 200, {"id": oid, "total": order["total"], "shipping": ship}


# ---------------------------------------------------------------- доставка Ozon
OZON_METHOD = os.environ.get("OZON_METHOD", "1020005039241950")       # «Ресанта», сдаём в Саратове
OZON_METHOD_KGT = os.environ.get("OZON_METHOD_KGT", "1020005039242320")  # «КГТ», сдаём в Энгельсе
FREE_FROM = 3000
PVZ_ID = re.compile(r"\d{1,20}")
_oz, _quote_rl = None, {}
_pub_cache = {}


def ozon():
    global _oz
    if _oz is None:
        import ozon as oz
        _oz = oz.Ozon()
        _oz.timeout = 8
    return _oz


def ozon_ready():
    return bool(os.environ.get("OZON_CLIENT_ID") and os.environ.get("OZON_CLIENT_SECRET"))


def norm_phone(x):
    d = re.sub(r"\D", "", str(x or ""))
    if len(d) == 10:
        d = "7" + d
    if len(d) == 11 and d[0] == "8":
        d = "7" + d[1:]
    return d if len(d) == 11 and d[0] == "7" else ""


def _num(x):
    m = re.search(r"\d+(?:[.,]\d+)?", str(x or ""))
    return float(m.group().replace(",", ".")) if m else 0.0


def item_box(p):
    """Вес (г) и стороны коробки (мм, по убыванию) из характеристик; если их нет — умеренные значения по умолчанию."""
    sp = p.get("specs") or {}
    w = _num(sp.get("Вес, кг")) * 1000 or float(p.get("weight_g") or 0) or 2000
    dims = [_num(x) * 10 for x in re.split(r"[×xх*]", str(sp.get("Габариты упаковки") or ""))]
    dims = [d for d in dims if d > 0]
    if len(dims) != 3:
        dims = [300, 200, 150]
    return w * 1.05 + 50, sorted(dims, reverse=True)   # + упаковка


def parcel(lines):
    """lines: [(product, qty)] -> одно отправление: вес, габариты, крупногабарит или нет."""
    weight, L, W, H, kgt = 0, 0, 0, 0, False
    for p, q in lines:
        w, (a, b, c) = item_box(p)
        weight += w * q
        L, W, H = max(L, a), max(W, b), H + c * q
        kgt = kgt or p.get("kgt") is True
    a, b, c = sorted([L, W, H], reverse=True)
    if weight > 25000 or a > 1200 or a + b + c > 2000:
        kgt = True
    return {"weight_g": int(weight), "length_mm": int(a), "width_mm": int(b), "height_mm": int(c)}, kgt


def free_from():
    v = (store().get("settings", "main") or {}).get("freeFrom")
    return FREE_FROM if v is None else max(0, int(v))


def order_lines(items_in, products):
    lines = []
    for it in items_in:
        p = products.get(str(it.get("sku", "")))
        qty = int(it.get("qty") or 0)
        if not p or p.get("active") is False or qty < 1 or qty > 99:
            return None
        lines.append((p, qty))
    return lines


def ozon_posting(lines, goods, kgt, desc=None):
    dims, _ = parcel(lines)
    post = {"request_id": 1, "shipment_method_id": int(OZON_METHOD_KGT if kgt else OZON_METHOD),
            "declared_value": {"amount": str(int(goods)), "currency_code": "RUB"}, "dimensions": dims}
    if desc:
        post["description"] = desc[:500]
    return post


OZON_ERR = {
    "recipient_error": ("no_account", "На этот номер нет аккаунта Ozon. Заказ в пункте выдачи получают по аккаунту Ozon: "
                        "зарегистрируйтесь в приложении Ozon с этим номером или укажите другой номер."),
}


def delivery_quote(phone, pvz, lines, goods):
    """Стоимость доставки до пункта выдачи по данным Ozon и сколько платит покупатель."""
    if not ozon_ready():
        return {"error": "Расчёт доставки временно недоступен", "code": "off"}
    dims, kgt = parcel(lines)
    body = {"recipient": {"phone_number": phone}, "delivery": {"delivery_point": {"delivery_point_id": int(pvz)}},
            "postings": [ozon_posting(lines, goods, kgt)]}
    code, j = 0, {}
    for attempt in range(2):
        try:
            code, j, _ = ozon().call("/v1/order/checkout", body)
        except Exception as e:  # сеть, таймаут
            print("ozon checkout:", type(e).__name__, e)
            code, j = 599, {}
        if code == 200 or code in (400, 404):
            break
        time.sleep(0.6)
    if code >= 500 or code in (0, 401, 403, 429):
        print("ozon checkout http:", code, json.dumps(j, ensure_ascii=False, default=str)[:300])
        return {"error": "Ozon сейчас не ответил, попробуйте ещё раз через минуту", "code": "net"}
    if not isinstance(j, dict):
        j = {}
    res = (j.get("results") or [{}])[0] if code == 200 else {}
    res = res if isinstance(res, dict) else {}
    e = res.get("error") or (j.get("error") if code != 200 else None)
    if e or "posting" not in res:
        e = e if isinstance(e, dict) else {"message": str(e or "")}
        k, msg = OZON_ERR.get(e.get("code", ""), ("ozon", e.get("message") or "Ozon не смог рассчитать доставку в этот пункт"))
        print("ozon checkout err:", code, json.dumps(j, ensure_ascii=False, default=str)[:300])
        return {"error": msg, "code": k, "bulky": kgt}
    ps = res["posting"]
    cost = _num((ps.get("estimated_delivery_cost") or {}).get("amount")) + _num((ps.get("estimated_insurance_cost") or {}).get("amount"))
    ff = free_from()
    free = (not kgt) and ff > 0 and goods >= ff
    price = 0 if free else int(-(-cost // 10) * 10)
    days = ps.get("estimated_delivery_days")
    return {"ok": True, "cost": round(cost), "price": price, "free": free, "bulky": kgt, "days": days,
            "freeFrom": ff, "weightKg": round(dims["weight_g"] / 1000, 1)}


def quote_public(body):
    phone, pvz = norm_phone(body.get("phone")), str(body.get("pvz") or "")
    if not phone:
        return 400, {"error": "Укажите телефон: на него Ozon пришлёт код для получения"}
    if not PVZ_ID.fullmatch(pvz):
        return 400, {"error": "Выберите пункт выдачи"}
    now = time.time()
    hits = [t for t in _quote_rl.get(phone, []) if now - t < 600]
    if len(hits) >= 40:
        return 429, {"error": "Слишком много запросов, попробуйте через несколько минут"}
    _quote_rl[phone] = hits + [now]
    products = products_for([it.get("sku") for it in (body.get("items") or []) if isinstance(it, dict)])
    lines = order_lines(body.get("items") or [], products)
    if not lines:
        return 400, {"error": "Товар недоступен, обновите страницу"}
    goods = sum(p["price"] * q for p, q in lines)
    code = str(body.get("promo") or "").strip().upper()
    if code and re.fullmatch(r"[A-Z0-9]{3,20}", code):
        pr = store().get("promos", code)
        if promo_valid(pr):
            goods -= round(goods * max(0, min(50, int(pr.get("percent", 0)))) / 100)
    q = delivery_quote(phone, pvz, lines, goods)
    return (200 if q.get("ok") else 400), q


# --- действия из пульта: отправить в Ozon, подтвердить, этикетка, статус, отмена
OZON_ST = {"created": "Создано", "awaiting_approve": "Ждёт подтверждения", "awaiting_packaging": "Ждёт сборки",
           "awaiting_registration": "Ждёт регистрации", "ready_for_shipping": "Готово к отгрузке", "sent": "Передано в Ozon", "delivering": "В пути",
           "ready_for_pickup": "В пункте выдачи", "delivered": "Получено", "canceled": "Отменено", "cancelled": "Отменено",
           "arbitration": "Спор", "returning": "Возвращается", "returned": "Вернулось"}


def ozon_error_text(code, j):
    e = j.get("error") if isinstance(j, dict) else None
    if isinstance(e, dict):
        return e.get("message") or e.get("code") or f"HTTP {code}"
    if isinstance(e, str) and e:
        return f"Ozon: {e} (HTTP {code})"
    return (j.get("message") if isinstance(j, dict) else None) or f"Ozon ответил HTTP {code}"


def ozon_action(oid, body):
    s = store()
    o = s.get("orders", oid)
    if not o:
        return 404, {"error": "Заказ не найден"}
    if not ozon_ready():
        return 400, {"error": "Ключи Ozon не подключены к серверу"}
    act = body.get("action")
    oz = dict(o.get("ozon") or {})
    cl = ozon()
    if act == "create":
        if oz.get("postings"):
            return 400, {"error": "Отправление уже создано"}
        pvz = str(body.get("pvz") or oz.get("pvzId") or "")
        phone = norm_phone(body.get("phone") or (o.get("customer") or {}).get("phone"))
        if not PVZ_ID.fullmatch(pvz) or not phone:
            return 400, {"error": "Нужны пункт выдачи и телефон покупателя"}
        products = products_for([i["sku"] for i in o.get("items", [])])
        lines = order_lines([{"sku": i["sku"], "qty": i["qty"]} for i in o.get("items", [])], products)
        if not lines:
            return 400, {"error": "Товара из заказа больше нет в каталоге, создайте отправление в кабинете Ozon"}
        goods = o.get("subtotal", 0) - o.get("discount", 0)
        _, kgt = parcel(lines)
        oz.setdefault("key", secrets.token_hex(16))
        key = oz["key"]
        key = f"{key[:8]}-{key[8:12]}-4{key[13:16]}-a{key[17:20]}-{key[20:32]}"
        desc = "; ".join(f"{p['name']} × {q}" for p, q in lines)
        req = {"recipient": {"phone_number": phone}, "delivery": {"delivery_point": {"delivery_point_id": int(pvz)}},
               "postings": [ozon_posting(lines, goods, kgt, desc)]}
        oz.update({"pvzId": pvz, "bulky": kgt, "method": OZON_METHOD_KGT if kgt else OZON_METHOD})
        s.put("orders", oid, {**o, "ozon": oz})
        code, j, _ = cl.call("/v1/order/create", req, {"Idempotency-Key": key})
        if code != 200 or not j.get("postings") and not j.get("order_number"):
            print("ozon create:", code, json.dumps(j, ensure_ascii=False)[:500])
            return 400, {"error": ozon_error_text(code, j)}
        oz.update({"orderNumber": j.get("order_number"), "createdAt": now_iso(),
                   "postings": [{"number": x.get("posting_number"), "status": x.get("status") or "created"} for x in j.get("postings", [])]})
    elif act in ("approve", "cancel"):
        if not oz.get("postings"):
            return 400, {"error": "Сначала создайте отправление"}
        live = [ps for ps in oz["postings"] if not str(ps.get("status", "")).startswith("cancel")]
        err_txt = None
        for ps in live:
            code, j, _ = cl.call("/v1/posting/" + act, {"posting_number": ps["number"]})
            if code != 200:
                print("ozon", act, code, json.dumps(j, ensure_ascii=False)[:300])
                err_txt = ozon_error_text(code, j)
        if act == "cancel":
            oz["cancelledAt"] = now_iso()
        time.sleep(2.5)   # Ozon меняет статус не сразу
        if err_txt:
            # отправление могло уже смениться (например, отменено раньше) — сверяемся со статусом
            code, j, _ = cl.call("/v1/posting/info", {"posting_numbers": [x["number"] for x in oz["postings"]]})
            sts = {x.get("posting_number"): x.get("status") for x in (j.get("postings", []) if code == 200 else [])}
            ok = all(str(sts.get(x["number"], "")).startswith("cancel") for x in oz["postings"]) if act == "cancel" else False
            if not ok:
                return 400, {"error": err_txt}
    elif act == "label":
        if not oz.get("postings"):
            return 400, {"error": "Сначала создайте отправление"}
        ps = oz["postings"][int(body.get("i") or 0)]
        code, j, _ = cl.call("/v1/posting/label", {"posting_number": ps["number"]})
        if code != 200:
            return 400, {"error": ozon_error_text(code, j)}
        if "_bytes" in j:
            return 200, {"file": base64.b64encode(j["_bytes"]).decode(), "type": j.get("_type") or "application/pdf"}
        for k in ("file", "content", "label", "data"):
            if isinstance(j.get(k), str):
                return 200, {"file": j[k], "type": j.get("content_type") or j.get("file_type") or "application/pdf"}
        if j.get("url") or j.get("file_url"):
            return 200, {"url": j.get("url") or j.get("file_url")}
        print("ozon label shape:", json.dumps(j, ensure_ascii=False)[:500])
        return 400, {"error": "Озон вернул этикетку в неожиданном виде, откройте её в кабинете Ozon"}
    elif act != "sync":
        return 400, {"error": "Неизвестное действие"}
    if oz.get("postings"):
        code, j, _ = cl.call("/v1/posting/info", {"posting_numbers": [x["number"] for x in oz["postings"]]})
        if code == 200:
            info = {x.get("posting_number"): x for x in j.get("postings", [])}
            for ps in oz["postings"]:
                x = info.get(ps["number"]) or {}
                st = x.get("status") or x.get("state")
                if isinstance(st, dict):
                    st = st.get("code") or st.get("name")
                if st:
                    ps["status"] = st
                for k in ("tracking_number", "barcode"):
                    if x.get(k):
                        ps[k] = x[k]
        oz["syncedAt"] = now_iso()
    o = s.get("orders", oid)
    upd = {**o, "ozon": oz}
    sts = {x.get("status") for x in oz.get("postings", [])}
    if sts and sts <= {"delivered"} and o.get("status") == "new":
        upd["status"] = "done"
    s.put("orders", oid, upd)
    return 200, {"ozon": oz}



# ---------------------------------------------------------------- «Мой заказ» для покупателя
_track_rl = {}
STEPS = ["Принят", "Передан в Ozon", "В пути", "В пункте выдачи", "Получен"]
OZ_STEP = {"created": 1, "awaiting_approve": 1, "awaiting_packaging": 1, "awaiting_registration": 1, "ready_for_shipping": 1,
           "sent": 2, "delivering": 2, "ready_for_pickup": 3, "delivered": 4}


def order_track(body):
    oid = str(body.get("order") or "").strip().upper()
    now = time.time()
    hits = [t for t in _track_rl.get(oid, []) if now - t < 600]
    if len(hits) >= 20:
        return 429, {"error": "Слишком много попыток, попробуйте через 10 минут"}
    _track_rl[oid] = hits + [now]
    s = store()
    o = s.get("orders", oid) if re.fullmatch(r"S\d{6}-[A-Z0-9]{4}", oid) else None
    ph = norm_phone(body.get("phone"))
    if not o or not ph or norm_phone((o.get("customer") or {}).get("phone")) != ph:
        time.sleep(0.7)
        return 404, {"error": "Не нашли заказ с таким номером и телефоном. Проверьте номер — он был на экране после оформления."}
    oz = o.get("ozon") or {}
    live = [p for p in oz.get("postings", []) if not str(p.get("status", "")).startswith("cancel")]
    # статус доставки подтягиваем из Ozon, если давно не обновляли
    if live and ozon_ready() and o.get("status") == "new":
        last = oz.get("syncedAt") or ""
        try:
            stale = (datetime.now(timezone.utc) - datetime.fromisoformat(last)).total_seconds() > 900 if last else True
        except ValueError:
            stale = True
        if stale:
            try:
                ozon_action(oid, {"action": "sync"})
                o = s.get("orders", oid)
                oz = o.get("ozon") or {}
                live = [p for p in oz.get("postings", []) if not str(p.get("status", "")).startswith("cancel")]
            except Exception as e:
                print("track sync:", type(e).__name__, e)
    st = o.get("status")
    step, text, note = 0, "Принят", "Менеджер свяжется с вами, чтобы подтвердить заказ, и передаст его в доставку."
    if st in ("cancelled", "canceled"):
        step, text, note = -1, "Отменён", "Заказ отменён. Если это ошибка — напишите нам."
    elif st == "returned":
        step, text, note = -1, "Возврат", "По заказу оформлен возврат."
    elif st == "done":
        step, text, note = 4, "Получен", "Спасибо за покупку! Будем рады вашему отзыву."
    elif live:
        ps = live[0].get("status", "")
        step = OZ_STEP.get(ps, 1)
        text = OZON_ST.get(ps) or STEPS[step]
        note = {1: "Готовим посылку и передаём в Ozon. Уведомления о доставке придут в приложение Ozon.",
                2: "Посылка в пути. Ozon пришлёт уведомление, когда она прибудет в пункт выдачи.",
                3: "Можно забирать! Код для получения — в приложении Ozon. Срок хранения смотрите в приложении.",
                4: "Посылка получена. Спасибо за покупку!"}.get(step, "")
    elif oz.get("postings"):
        note = "Отправление пересоздаётся — менеджер свяжется с вами."
    out = {
        "id": oid, "createdAt": o.get("createdAt"), "status": st, "step": step, "statusText": text, "note": note, "steps": STEPS,
        "items": [{"name": i.get("name"), "qty": i.get("qty"), "price": i.get("price"), "sku": i.get("sku")} for i in o.get("items", [])],
        "subtotal": o.get("subtotal"), "discount": o.get("discount", 0), "shipping": o.get("shipping"), "total": o.get("total"),
        "pvz": oz.get("pvzAddr") or (o.get("customer") or {}).get("pvz"), "days": (oz.get("quote") or {}).get("days"),
        "posting": live[0].get("number") if live else None, "canReview": st == "done",
    }
    return 200, out

# ---------------------------------------------------------------- чат на сайте
CHAT_ID = re.compile(r"[a-f0-9]{32}")
CHAT_TOPICS = {"product": "Вопрос по товару", "choose": "Помощь в выборе", "cheaper": "Нашли дешевле", "order": "Вопрос по заказу"}


def chat_public(d):
    return {"messages": [{"from": m["from"], "text": m["text"], "at": m["at"]} for m in (d or {}).get("messages", [])]}


def chat_post(cid, body):
    s = store()
    text = str(body.get("text") or "").strip()[:1000]
    if not text:
        return 400, {"error": "Пустое сообщение"}
    if body.get("consent") is not True:
        return 400, {"error": "Нужно согласие с политикой обработки данных"}
    d = s.get("chats", cid) or {"id": cid, "createdAt": now_iso(), "messages": []}
    hour_ago = time.time() - 3600
    recent = [m for m in d["messages"] if m["from"] == "client" and m.get("ts", 0) > hour_ago]
    if len(recent) >= 30 or len(d["messages"]) >= 400:
        return 429, {"error": "Слишком много сообщений. Позвоните нам или напишите в Telegram."}
    topic = str(body.get("topic") or "")
    if topic in CHAT_TOPICS and not d.get("topic"):
        d["topic"] = CHAT_TOPICS[topic]
    page = str(body.get("page") or "")[:200]
    if page:
        d["page"] = page
    d["messages"].append({"from": "client", "text": text, "at": now_iso(), "ts": time.time()})
    d["unread"] = True
    d["updated"] = now_iso()
    notify = time.time() - d.get("notifiedTs", 0) > 300 and topic != "smoke"
    if notify:
        d["notifiedTs"] = time.time()
    s.put("chats", cid, d)
    if notify:
        # текст сообщения в Telegram не отправляем: в нём могут быть персональные данные
        notify_telegram("💬 Новое сообщение в чате на сайте" + (f" ({d['topic']})" if d.get("topic") else "") + ".\nОтветить: https://shesternya.github.io/admin.html#chat=" + cid)
    return 200, chat_public(d)


def chat_reply(cid, body):
    s = store()
    d = s.get("chats", cid)
    text = str(body.get("text") or "").strip()[:2000]
    if not d or not text:
        return 404 if not d else 400, {"error": "Чат не найден" if not d else "Пустое сообщение"}
    d["messages"].append({"from": "shop", "text": text, "at": now_iso(), "ts": time.time()})
    d["unread"] = False
    d["updated"] = now_iso()
    s.put("chats", cid, d)
    return 200, {"ok": True}


# ---------------------------------------------------------------- отзывы
def digits(x):
    return re.sub(r"\D", "", str(x or ""))[-10:]


def order_for_review(body):
    oid = str(body.get("order") or "").strip().upper()
    if not re.fullmatch(r"S\d{6}-[A-Z0-9]{4}", oid):
        return None
    o = store().get("orders", oid)
    ph = norm_phone(body.get("phone"))
    if not o or not ph or norm_phone((o.get("customer") or {}).get("phone")) != ph:
        return None
    if o.get("status") in ("cancelled", "canceled"):
        return None
    return o


def review_public(r):
    return {k: r.get(k) for k in ("id", "sku", "productName", "rating", "text", "name", "createdAt", "reply", "photos")}


PHOTO_ID = re.compile(r"[a-f0-9]{24}")


def photo_upload(body):
    """Фото к отзыву: только для покупателя (номер заказа + телефон). Пересохраняем без метаданных (EXIF, геометка)."""
    o = order_for_review(body)
    if not o:
        time.sleep(0.7)
        return 400, {"error": "Не нашли заказ с таким номером и телефоном"}
    raw = str(body.get("data") or "")
    if "," in raw[:80]:
        raw = raw.split(",", 1)[1]
    try:
        blob = base64.b64decode(raw, validate=True)
    except Exception:
        return 400, {"error": "Не удалось прочитать фото"}
    if len(blob) > 2_500_000:
        return 400, {"error": "Фото слишком большое"}
    s = store()
    used = s.get("meta", "photos-" + o["id"]) or {"n": 0}
    if used["n"] >= 15:
        return 400, {"error": "К этому заказу уже загружено много фото"}
    try:
        from PIL import Image, ImageOps
        import io
        im = Image.open(io.BytesIO(blob))
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((1280, 1280))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=82, optimize=True)  # без exif
        data = out.getvalue()
    except Exception:
        return 400, {"error": "Это не похоже на фото (нужен JPG или PNG)"}
    pid = secrets.token_hex(12)
    s.put("photos", pid, {"data": base64.b64encode(data).decode(), "order": o["id"], "createdAt": now_iso()})
    used["n"] += 1
    s.put("meta", "photos-" + o["id"], used)
    return 200, {"id": pid}


def published_reviews():
    rs = [r for _, r in store().list("reviews") if r.get("status") == "published"]
    rs.sort(key=lambda r: r.get("createdAt", ""), reverse=True)
    return rs


def review_post(body):
    o = order_for_review(body)
    if not o:
        time.sleep(0.7)
        return 400, {"error": "Не нашли заказ с таким номером и телефоном"}
    sku = str(body.get("sku") or "")
    item = next((i for i in o.get("items", []) if i.get("sku") == sku), None)
    if not item:
        return 400, {"error": "Этого товара нет в заказе"}
    try:
        rating = int(body.get("rating"))
    except (TypeError, ValueError):
        rating = 0
    text = str(body.get("text") or "").strip()[:2000]
    name = re.sub(r"\s+", " ", str(body.get("name") or "").strip())[:40]
    if not 1 <= rating <= 5 or len(text) < 10 or not name:
        return 400, {"error": "Поставьте оценку, напишите отзыв (от 10 символов) и имя"}
    if body.get("consent") is not True:
        return 400, {"error": "Нужно согласие на публикацию отзыва"}
    photos = []
    for ph in (body.get("photos") or [])[:5]:
        ph = str(ph)
        d = store().get("photos", ph) if PHOTO_ID.fullmatch(ph) else None
        if d and d.get("order") == o["id"]:
            photos.append(ph)
    rid = "R" + hashlib.sha256((o["id"] + "|" + sku).encode()).hexdigest()[:10].upper()
    old = store().get("reviews", rid)
    if old and old.get("status") == "published":
        return 400, {"error": "Вы уже оставили отзыв на этот товар"}
    store().put("reviews", rid, {
        "id": rid, "order": o["id"], "sku": sku, "productName": item.get("name"), "rating": rating,
        "text": text, "name": name, "createdAt": now_iso(), "status": "pending", "reply": "",
        "consent": {"at": now_iso(), "doc": "privacy.html#reviews"}, "photos": photos,
    })
    if not str((o.get("customer") or {}).get("name", "")).startswith("ТЕСТ автопроверка"):
        notify_telegram(f"⭐ Новый отзыв {'★' * rating}{'☆' * (5 - rating)} на «{item.get('name')}». Проверить и опубликовать: https://shesternya.github.io/admin.html#reviews")
    return 200, {"ok": True, "id": rid}


# ---------------------------------------------------------------- своя статистика посещений
# Без cookie и без IP: только суммарные счётчики за день (визиты, просмотры, источники, товары, поиск).
STAT_SRC = {"direct", "yandex", "google", "vk", "telegram", "ozon", "avito", "max", "other"}
STAT_DEV = {"mobile", "desktop", "tablet"}
PID = re.compile(r"[A-Za-z0-9_.-]{1,64}")


def stat_day():
    return datetime.fromtimestamp(time.time() + 4 * 3600, timezone.utc).strftime("%Y-%m-%d")  # Саратов, UTC+4


def bump(d, key, sub=None, n=1, cap=3000):
    if sub is None:
        d[key] = d.get(key, 0) + n
        return
    m = d.setdefault(key, {})
    if sub in m or len(m) < cap:
        m[sub] = m.get(sub, 0) + n


def stat_hit(body):
    evs = body.get("events") if isinstance(body.get("events"), list) else [body]
    s = store()
    day = stat_day()
    d = s.get("stats", day) or {"day": day}
    for ev in evs[:20]:
        if not isinstance(ev, dict):
            continue
        e = ev.get("e")
        if e == "visit":
            bump(d, "visits")
            src = ev.get("src") if ev.get("src") in STAT_SRC else "other"
            bump(d, "src", src)
            utm = str(ev.get("utm") or "").lower()
            if re.fullmatch(r"[a-z0-9_.-]{1,30}", utm):
                bump(d, "utm", utm, cap=200)
            if ev.get("dev") in STAT_DEV:
                bump(d, "dev", ev["dev"])
        elif e == "view":
            bump(d, "views")
        elif e in ("product", "cart") and PID.fullmatch(str(ev.get("id") or "")):
            bump(d, "prod" if e == "product" else "cart", ev["id"])
        elif e == "checkout":
            bump(d, "checkout")
        elif e == "search":
            q = re.sub(r"\s+", " ", str(ev.get("q") or "").strip().lower())[:40]
            if len(q) >= 2 and not re.search(r"\d{5,}|@", q):  # телефоны и почты не сохраняем
                bump(d, "search", q, cap=500)
                if ev.get("zero"):
                    bump(d, "searchZero", q, cap=300)
        elif e == "chat":
            bump(d, "chats")
    d["updated"] = now_iso()
    s.put("stats", day, d)


# ---------------------------------------------------------------- маршрутизация
def handler(event, context=None):
    origin = (event.get("headers") or {}).get("Origin") or (event.get("headers") or {}).get("origin")
    method = event.get("httpMethod", "GET").upper()
    # API Gateway Яндекса кладёт шаблон в "path" (/api/{path+}), а реальный путь — в pathParams и "url"
    pp = (event.get("pathParams") or event.get("params") or {}).get("path")
    if pp:
        path = pp
    else:
        path = (event.get("url") or event.get("path") or "").split("?")[0]
        path = path[path.find("/api/") + 5:] if "/api/" in path else path.strip("/")
    parts = [urllib.parse.unquote(x) for x in path.strip("/").split("/") if x]
    if method == "OPTIONS":
        return resp(204, {}, origin)

    raw = event.get("body") or ""
    if event.get("isBase64Encoded") and raw:
        raw = base64.b64decode(raw).decode("utf-8")
    try:
        body = json.loads(raw) if raw else {}
    except ValueError:
        return err(400, "Неверный формат запроса", origin)

    try:
        if parts == ["health"]:
            return resp(200, {"ok": True, "db": "ydb" if os.environ.get("YDB_ENDPOINT") else "memory"}, origin)

        if parts == ["products"] and method == "GET":
            # товаров тысячи: отдаём частями (after/limit), ответ на каждую часть держим 60 с в памяти
            q = event.get("queryStringParameters") or {}
            after = str(q.get("after") or "")
            n = max(1, min(800, int(q.get("limit") or 500)))
            key = f"{after}|{n}"
            c = _pub_cache.get(key)
            if c and c[0] > time.time() - 60:
                return resp(200, c[1], origin)
            if not after:
                seed_if_empty()
            if _pub_cache.get("_agg", (0,))[0] < time.time() - 60:
                agg = {}
                for r in published_reviews():
                    a_ = agg.setdefault(r.get("sku"), [0, 0])
                    a_[0] += r.get("rating", 0)
                    a_[1] += 1
                _pub_cache["_agg"] = (time.time(), agg)
            agg = _pub_cache["_agg"][1]
            rows = store().page("products", after, n)
            items = [lite_product(p) for _, p in rows if p.get("active") is not False]
            for it in items:
                a_ = agg.get(it.get("sku"))
                if a_:
                    it["rating"], it["reviews"] = round(a_[0] / a_[1], 1), a_[1]
            out = {"docs": items, "next": rows[-1][0] if len(rows) == n else None}
            _pub_cache[key] = (time.time(), out)
            return resp(200, out, origin)

        if len(parts) == 2 and parts[0] == "products" and method == "GET":
            pid = parts[1]
            p = store().get("products", pid) if re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", pid) else None
            if not p or p.get("active") is False:
                return err(404, "Товар не найден", origin)
            return resp(200, public_product(p), origin)

        if len(parts) == 2 and parts[0] == "promo" and method == "GET":
            code = parts[1].upper()
            pr = store().get("promos", code) if re.fullmatch(r"[A-Z0-9]{3,20}", code) else None
            if not promo_valid(pr):
                return err(404, "Промокод не найден или не действует", origin)
            return resp(200, {"code": code, "percent": pr.get("percent"), "active": True,
                              "expires": pr.get("expires")}, origin)

        if parts == ["order", "track"] and method == "POST":
            code, out = order_track(body)
            return resp(code, out, origin)

        if parts == ["delivery", "quote"] and method == "POST":
            code, out = quote_public(body)
            return resp(code, out, origin)

        if parts == ["order"] and method == "POST":
            code, out = create_order(body)
            return resp(code, out, origin)

        if len(parts) == 2 and parts[0] == "chat" and CHAT_ID.fullmatch(parts[1]):
            if method == "GET":
                return resp(200, chat_public(store().get("chats", parts[1])), origin)
            if method == "POST":
                code, out = chat_post(parts[1], body)
                return resp(code, out, origin)

        if parts == ["hit"] and method == "POST":
            if origin in ALLOWED_ORIGINS:
                stat_hit(body)
            return resp(200, {"ok": True}, origin)

        if parts == ["review", "check"] and method == "POST":
            o = order_for_review(body)
            if not o:
                time.sleep(0.7)
                return err(400, "Не нашли заказ с таким номером и телефоном", origin)
            return resp(200, {"items": [{"sku": i.get("sku"), "name": i.get("name")} for i in o.get("items", [])]}, origin)

        if parts == ["review"] and method == "POST":
            code, out = review_post(body)
            return resp(code, out, origin)

        if parts == ["review", "photo"] and method == "POST":
            code, out = photo_upload(body)
            return resp(code, out, origin)

        if len(parts) == 2 and parts[0] == "photo" and method == "GET" and PHOTO_ID.fullmatch(parts[1]):
            d = store().get("photos", parts[1])
            if not d:
                return err(404, "Нет фото", origin)
            return {"statusCode": 200, "isBase64Encoded": True, "body": d["data"],
                    "headers": {"Content-Type": "image/jpeg", "Cache-Control": "public, max-age=31536000, immutable",
                                "Access-Control-Allow-Origin": "*"}}

        if parts == ["reviews"] and method == "GET":
            q = event.get("queryStringParameters") or event.get("params") or {}
            sku = str(q.get("sku") or "")
            rs = published_reviews()
            if sku:
                rs = [r for r in rs if r.get("sku") == sku]
            return resp(200, {"docs": [review_public(r) for r in rs[:50]]}, origin)

        if parts == ["login"] and method == "POST":
            want = os.environ.get("ADMIN_PASSWORD_SHA256", "")
            got = hashlib.sha256(str(body.get("password", "")).encode()).hexdigest()
            if not want or not hmac.compare_digest(want, got):
                time.sleep(1)
                return err(401, "Неверный пароль", origin)
            return resp(200, {"token": make_token(), "days": TOKEN_DAYS}, origin)

        # ---- пульт
        if parts and parts[0] == "c":
            auth = (event.get("headers") or {}).get("Authorization") or (event.get("headers") or {}).get("authorization") or ""
            if not check_token(auth.replace("Bearer ", "").strip()):
                return err(401, "Нужно войти в пульт", origin)
            if len(parts) < 2 or parts[1] not in ADMIN_COLS:
                return err(404, "Нет такого раздела", origin)
            col = parts[1]
            s = store()
            if col == "meta" and len(parts) == 3 and parts[2] == "_tgtest" and method == "POST":
                e = notify_telegram("🔧 Проверка связи сервера магазина с Telegram")
                return resp(200, {"ok": e is None, "error": e}, origin)
            if col == "meta" and len(parts) == 3 and parts[2] == "_nettest" and method == "POST":
                import socket
                out = {}
                for name, host, port in [("telegram", "api.telegram.org", 443), ("github", "api.github.com", 443),
                                         ("max", "platform-api.max.ru", 443), ("vk", "api.vk.com", 443),
                                         ("yandex_smtp", "smtp.yandex.ru", 465), ("ozon_auth", "xapi.ozon.ru", 443),
                                         ("ozon_api", "api-delivery.ozon.ru", 443)]:
                    t0 = time.time()
                    try:
                        socket.create_connection((host, port), timeout=3).close()
                        out[name] = f"ok {time.time() - t0:.2f} с"
                    except Exception as e:
                        out[name] = f"нет: {type(e).__name__}"
                return resp(200, out, origin)
            if col == "orders" and len(parts) == 4 and parts[3] == "_ozon" and method == "POST":
                code, out = ozon_action(parts[2], body)
                return resp(code, out, origin)
            if col == "chats" and len(parts) == 4 and parts[3] == "_reply" and method == "POST" and CHAT_ID.fullmatch(parts[2]):
                code, out = chat_reply(parts[2], body)
                return resp(code, out, origin)
            if col == "photos" and not (len(parts) == 3 and method == "DELETE"):
                return err(405, "Фото можно только удалить", origin)
            if len(parts) == 2 and method == "GET":
                if col == "products":
                    seed_if_empty()
                    # товаров тысячи: отдаём частями по 400 облегчённых карточек (лимит ответа функции 3,5 МБ);
                    # клиент берёт следующую часть по полю next; полная карточка — GET /c/products/{id}
                    q = event.get("queryStringParameters") or {}
                    n = max(1, min(600, int(q.get("limit") or 400)))
                    rows = s.page(col, str(q.get("after") or ""), n)
                    return resp(200, {"docs": [{"id": i, "data": admin_lite(d)} for i, d in rows],
                                      "next": rows[-1][0] if len(rows) == n else None}, origin)
                return resp(200, {"docs": [{"id": i, "data": d} for i, d in s.list(col)]}, origin)
            if len(parts) == 3 and parts[2] == "_batch" and method == "POST":
                ops = body.get("ops") or []
                if len(ops) > 3000:
                    return err(400, "Слишком много записей за раз", origin)
                for op in ops:
                    i = SKU_ID.sub("-", str(op.get("id", "")))[:120]
                    if not i:
                        continue
                    if op.get("delete"):
                        s.delete(col, i)
                    else:
                        s.put(col, i, op.get("data") or {})
                return resp(200, {"ok": True, "n": len(ops)}, origin)
            if len(parts) == 3:
                i = SKU_ID.sub("-", parts[2])[:120]
                if method == "GET":
                    d = s.get(col, i)
                    return resp(200, {"id": i, "data": d}, origin) if d is not None else err(404, "Не найдено", origin)
                if method == "PUT":
                    s.put(col, i, body)
                    return resp(200, {"ok": True}, origin)
                if method == "PATCH":
                    d = s.get(col, i)
                    if d is None:
                        return err(404, "Не найдено", origin)
                    d.update(body)
                    s.put(col, i, d)
                    return resp(200, {"ok": True}, origin)
                if method == "DELETE":
                    s.delete(col, i)
                    return resp(200, {"ok": True}, origin)
        return err(404, "Нет такого адреса", origin)
    except Exception as e:  # не показываем покупателю внутренности
        import traceback
        print("ERROR", repr(e), traceback.format_exc()[-800:])
        return err(500, "Сервер временно недоступен, попробуйте ещё раз", origin)
