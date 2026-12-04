"""Проверка подключения к Ozon Delivery API: токен, методы доставки, пункты выдачи. Секреты не печатает."""
import json, sys
sys.path.insert(0, "scripts")
from ozon import Ozon
o = Ozon()
if not o.cid or not o.secret:
    print("::error::Нет секретов OZON_CLIENT_ID / OZON_CLIENT_SECRET"); sys.exit(1)
from ozon import SCOPES
ok = []
for sc in SCOPES + ["delivery-api.all", "delivery-api"]:
    try:
        o.auth([sc]); ok.append(sc); print("✓ доступ есть:", sc)
    except Exception as e:
        print("✗ доступа нет:", sc, "—", str(e)[:160])
try:
    t = o.auth([]); print("Без scope токен выдан, scope:", t.get("scope"))
except Exception as e:
    print("Без scope:", str(e)[:200])
if not ok:
    sys.exit(1)
o.auth(ok)
def show(title, path, payload):
    code, j, tr = o.call(path, payload)
    s = json.dumps(j, ensure_ascii=False)
    print(f"--- {title} {path} → HTTP {code} trace={tr}\n{s[:1500]}")
    return code, j
for pg in ({"pagination": {"limit": 20}}, {"pagination": {"limit": 20, "cursor": ""}}, {"pagination": {"limit": 20, "last_id": ""}}):
    c, j = show("методы доставки", "/v1/shipment-method/search", pg)
    if c == 200: break
c, j = show("пункты выдачи (1 стр.)", "/v1/delivery-point/list", {"pagination": {"limit": 5}})
