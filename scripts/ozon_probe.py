"""Пробные запросы к Ozon Delivery API (без создания заказов): какие поля нужны методам."""
import json, os, sys
sys.path.insert(0, "scripts")
from ozon import Ozon
o = Ozon(); o.auth()
P = lambda t, c, j: print(f"--- {t} HTTP {c}\n{json.dumps(j, ensure_ascii=False)[:1500]}")
for body in [{"recipient": {}, "delivery": {}, "postings": [{}]},
             {"recipient": {"phone_number": "79000000000"}, "delivery": {"delivery_point": {}}, "postings": [{"request_id": 1}]},
             {"recipient": {"phone_number": "79000000000"}, "delivery": {"delivery_point": {"delivery_point_id": 5627}},
              "postings": [{"request_id": 1, "shipment_method_id": 1020005039241950, "declared_value": {"amount": "4190", "currency_code": "RUB"},
                            "dimensions": {"weight_g": 4700, "length_mm": 359, "width_mm": 277, "height_mm": 257}}]}]:
    c, j, _ = o.call("/v1/order/create", body); P("create " + json.dumps(body)[:200], c, j)
for ph in ["79000000000", "79272222222"]:
    c, j, _ = o.call("/v1/order/checkout", {"recipient": {"phone_number": ph}, "delivery": {"delivery_point": {"delivery_point_id": 5627}},
        "postings": [{"request_id": 1, "shipment_method_id": 1020005039241950, "declared_value": {"amount": "4190", "currency_code": "RUB"},
                      "dimensions": {"weight_g": 4700, "length_mm": 359, "width_mm": 277, "height_mm": 257}}]}); P("checkout " + ph, c, j)
