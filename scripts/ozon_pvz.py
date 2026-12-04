"""Справочник пунктов выдачи Ozon для сайта: data/pvz/cities.json и data/pvz/r/<регион>.json.
Берём только пункты, доступные для нашего метода доставки. Запуск раз в неделю (задача «Пункты выдачи Ozon»)."""
import json, os, re, sys, time, hashlib
sys.path.insert(0, os.path.dirname(__file__))
from ozon import Ozon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "pvz")
FED = {"Москва", "Санкт-Петербург", "Севастополь"}
SKIP = re.compile(r"(район|округ|р-н|поселение|муниципальн|территория|г\.о\.|сельсовет|массив)", re.I)


def split_addr(full):
    parts = [p.strip() for p in (full or "").split(",") if p.strip()]
    if parts and parts[0] == "Россия":
        parts = parts[1:]
    if not parts:
        return "", "", ""
    region = parts[0]
    if region in FED:
        return region, region, ", ".join(parts[1:])
    rest = parts[1:]
    i = 0
    while i < len(rest) - 1 and SKIP.search(rest[i]):
        i += 1
    city = rest[i] if rest else region
    return region, city, ", ".join(rest[i + 1:])


def slug(s):
    return hashlib.md5(s.encode()).hexdigest()[:10]


def main():
    o = Ozon()
    o.auth()
    code, j, _ = o.call("/v1/shipment-method/search", {"pagination": {"limit": 50}})
    methods = {m["shipment_method_id"]: m for m in j.get("shipment_methods", []) if m.get("status") == "active"}
    print("Методы доставки:", {k: (v["name"], v.get("is_bulky")) for k, v in methods.items()})
    ids, cursor = {}, None
    while True:
        body = {"pagination": {"limit": 1000}}
        if cursor:
            body["pagination"]["cursor"] = cursor
        code, j, tr = o.call("/v1/delivery-point/list", body)
        if code != 200:
            print("list error", code, j, tr); time.sleep(3); continue
        for p in j.get("delivery_points", []):
            ms = [m for m in p.get("shipment_method_ids", []) if m in methods]
            if ms:
                ids[p["delivery_point_id"]] = ms
        cursor = j.get("next_cursor")
        if not cursor or not j.get("delivery_points"):
            break
    print("Пунктов для наших методов:", len(ids))
    pts, keys = [], list(ids)
    for k in range(0, len(keys), 100):
        for attempt in range(4):
            code, j, tr = o.call("/v1/delivery-point/info", {"delivery_point_ids": keys[k:k + 100]})
            if code == 200:
                break
            time.sleep(2 + attempt * 3)
        for p in j.get("delivery_points", []):
            if not p.get("is_active", True):
                continue
            region, city, street = split_addr(p.get("full_address"))
            c = p.get("coordinates") or {}
            r = p.get("restrictions") or {}
            pts.append({"id": str(p["delivery_point_id"]), "region": region, "city": city, "a": street or p.get("full_address", ""),
                        "t": p.get("type", ""), "lat": round(c.get("latitude", 0), 5), "lon": round(c.get("longitude", 0), 5),
                        "kg": round((r.get("max_weight_g") or 0) / 1000, 1), "b": 1 if p.get("is_bulky") else 0,
                        "m": [str(x) for x in ids[p["delivery_point_id"]]]})
        if k % 5000 == 0:
            print(f"  {k}/{len(keys)}")
    by_region, cities = {}, {}
    for p in pts:
        by_region.setdefault(p["region"], []).append(p)
        key = (p["region"], p["city"])
        c = cities.setdefault(key, [0, 0.0, 0.0])
        c[0] += 1; c[1] += p["lat"]; c[2] += p["lon"]
    os.makedirs(os.path.join(OUT, "r"), exist_ok=True)
    for old in os.listdir(os.path.join(OUT, "r")):
        os.remove(os.path.join(OUT, "r", old))
    for region, lst in by_region.items():
        lst.sort(key=lambda p: (p["city"], p["a"]))
        rows = [[p["id"], p["city"], p["a"], p["t"], p["lat"], p["lon"], p["kg"], p["b"], p["m"]] for p in lst]
        json.dump(rows, open(os.path.join(OUT, "r", slug(region) + ".json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    cl = sorted(([city, region, slug(region), n, round(la / n, 4), round(lo / n, 4)] for (region, city), (n, la, lo) in cities.items()), key=lambda x: -x[3])
    json.dump({"updated": time.strftime("%Y-%m-%d"), "fields": ["city", "region", "file", "count", "lat", "lon"],
               "point_fields": ["id", "city", "address", "type", "lat", "lon", "max_kg", "bulky", "methods"],
               "methods": {str(k): {"name": v["name"], "bulky": bool(v.get("is_bulky"))} for k, v in methods.items()},
               "cities": cl}, open(os.path.join(OUT, "cities.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Готово: пунктов {len(pts)}, городов {len(cl)}, регионов {len(by_region)}")
    print("Саратов:", [c for c in cl if c[0] == "Саратов"])


if __name__ == "__main__":
    main()
