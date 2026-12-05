"""Что видят ключи: методы доставки и последние отправления."""
import json, sys
sys.path.insert(0, "scripts")
from ozon import Ozon
o = Ozon(); o.auth()
c, j, _ = o.call("/v1/shipment-method/search", {"pagination": {"limit": 50}})
print("--- методы HTTP", c)
for m in j.get("shipment_methods", []):
    print("   ", m.get("shipment_method_id"), m.get("name"), m.get("status"), "КГТ" if m.get("is_bulky") else "", m.get("full_address"))
c, j, _ = o.call("/v1/posting/search", {"pagination": {"limit": 5}})
print("--- отправления HTTP", c)
for p in j.get("postings", []):
    print("   ", p.get("posting_number"), p.get("status"), p.get("created_at"))
