"""Разбор отмены отправления: что отвечает Ozon."""
import json, sys
sys.path.insert(0, "scripts")
from ozon import Ozon
o = Ozon(); o.auth()
P = lambda t, c, j: print(f"--- {t} HTTP {c}\n{json.dumps(j, ensure_ascii=False, default=str)[:2500]}")
num, order = "B54007146695-73PB", "YP-971860405294-6Y2B"
for path, body in [("/v1/posting/info", {"posting_numbers": [num]}),
                   ("/v1/posting/cancel", {"posting_number": num}),
                   ("/v1/posting/info", {"posting_numbers": [num]}),
                   ("/v1/order/cancel", {"order_number": order}),
                   ("/v1/posting/search", {"pagination": {"limit": 5}})]:
    c, j, _ = o.call(path, body); P(path + " " + json.dumps(body), c, j)
