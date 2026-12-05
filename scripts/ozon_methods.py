"""Методы доставки и сколько пунктов принимают каждый (быстро, без подробностей пунктов)."""
import json, sys, collections
sys.path.insert(0, "scripts")
from ozon import Ozon
o = Ozon(); o.auth()
c, j, _ = o.call("/v1/shipment-method/search", {"pagination": {"limit": 50}})
for m in j.get("shipment_methods", []):
    print(json.dumps(m, ensure_ascii=False)[:600])
cnt, cur, total = collections.Counter(), None, 0
while True:
    b = {"pagination": {"limit": 1000}}
    if cur: b["pagination"]["cursor"] = cur
    c, j, _ = o.call("/v1/delivery-point/list", b)
    if c != 200: print("err", c, j); break
    for p in j.get("delivery_points", []):
        total += 1
        for m in p.get("shipment_method_ids", []): cnt[m] += 1
    cur = j.get("next_cursor")
    if not cur or not j.get("delivery_points"): break
print("Всего пунктов:", total); print("По методам:", dict(cnt))
