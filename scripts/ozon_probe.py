"""Пробные запросы к Ozon Delivery API (без создания заказов): какие поля нужны методам."""
import json, os, sys
sys.path.insert(0, "scripts")
from ozon import Ozon
o = Ozon(); o.auth()
P = lambda t, c, j: print(f"--- {t} HTTP {c}\n{json.dumps(j, ensure_ascii=False)[:1500]}")
fake = "12345678-0001-1"
for path, body in [("/v1/posting/search", {"pagination": {"limit": 5}}),
                   ("/v1/posting/info", {"posting_numbers": [fake]}),
                   ("/v1/posting/label", {"posting_number": fake}),
                   ("/v1/posting/labels", {"posting_numbers": [fake]}),
                   ("/v1/posting/approve", {"posting_number": fake}),
                   ("/v1/posting/cancel", {}), ("/v1/posting/cancel", {"posting_number": fake}),
                   ("/v1/order/cancel", {}), ("/v1/order/info", {}), ("/v1/order/list", {}),
                   ("/v1/posting/tracking", {}), ("/v1/posting/history", {}), ("/v1/posting/status", {}),
                   ("/v1/order/create", {})]:
    c, j, _ = o.call(path, body); P(path + " " + json.dumps(body), c, j)
