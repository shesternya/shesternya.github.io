"""Пробные запросы к Ozon Delivery API (без создания заказов)."""
import json, os, sys
sys.path.insert(0, "scripts")
from ozon import Ozon
o = Ozon(); o.auth()
P = lambda t, c, j: print(f"--- {t} HTTP {c}\n{json.dumps(j, ensure_ascii=False)[:2500]}")
c, j, _ = o.call("/v1/shipment-method/search", {"pagination": {"limit": 10}}); sm = j["shipment_methods"][0]["shipment_method_id"]
c, j, _ = o.call("/v1/delivery-point/list", {"pagination": {"limit": 1000}}); ids = [p["delivery_point_id"] for p in j["delivery_points"]]
print("first page ids:", len(ids), "next:", j.get("next_cursor"))
c, j, _ = o.call("/v1/delivery-point/info", {"delivery_point_ids": ids[:3]}); P("info", c, j)
phone = os.environ.get("TEST_PHONE") or "79610522016"
c, j, _ = o.call("/v1/delivery/check-client", {"phone_number": phone}); P("check-client", c, j)
post = {"request_id": 1, "shipment_method_id": sm, "declared_value": {"amount": "4190", "currency_code": "RUB"},
        "dimensions": {"weight_g": 4700, "length_mm": 300, "width_mm": 250, "height_mm": 350}}
c, j, _ = o.call("/v1/order/checkout", {"recipient": {"phone_number": phone}, "postings": [post], "delivery": {"delivery_point": {"delivery_point_id": ids[0]}}}); P("checkout", c, j)
for path, body in [("/v1/posting/info", {}), ("/v1/posting/approve", {}), ("/v1/posting/label", {}), ("/v1/posting/search", {"pagination": {"limit": 5}})]:
    c, j, _ = o.call(path, body); P(path + " (пустой запрос — посмотреть обязательные поля)", c, j)
