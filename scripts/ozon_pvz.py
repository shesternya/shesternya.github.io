"""Справочник пунктов выдачи Ozon для сайта: data/pvz/cities.json и data/pvz/r/<регион>.json.
Берём только пункты, доступные для нашего метода доставки. Запуск раз в неделю (задача «Пункты выдачи Ozon»)."""
import gzip, json, os, re, sys, time, hashlib
sys.path.insert(0, os.path.dirname(__file__))
from ozon import Ozon

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "pvz")
FED = {"москва": "Москва", "санкт-петербург": "Санкт-Петербург", "севастополь": "Севастополь"}
REG_WORDS = re.compile(r"\b(область|обл|край|республика|респ|автономный округ|автономная область|ао|аобл)\b\.?", re.I)
REGIONISH = re.compile(r"(область|обл\b|обл\.|край|республика|респ\b|респ\.|автономн|\bао\b|югра|чувашия|якутия|алания|кузбасс)", re.I)
SKIP = re.compile(r"(район|р-н|округ|поселение|муниципальн|территория|г\.о\.|сельсовет|массив|\bмо\b|м\.о\.|снт\b|днп\b|образование)", re.I)
NOT_REGION = re.compile(r"(район|муниципальн|городской округ|сельсовет|поселение|образование|\bг\.|\bгород\b)", re.I)
STREETISH = re.compile(r"(улица|ул\.|проспект|пр-т|переулок|пер\.|шоссе|бульвар|площадь|набережная|проезд|тупик|микрорайон|мкр|квартал|тракт|линия|дом\b|д\.\s*\d)", re.I)
CITY_PREFIX = re.compile(r"^(городской посёлок|городской поселок|город|г\.|г|пгт|посёлок городского типа|поселок городского типа|рабочий посёлок|рабочий поселок|рп|дачный посёлок|дачный поселок|"
                         r"посёлок|поселок|пос\.|п\.|село|с\.|деревня|дер\.|д\.|станица|ст-ца|хутор|х\.|аул|слобода|сл\.|местечко|кишлак|починок|"
                         r"курортный посёлок|курортный поселок|коттеджный посёлок|коттеджный поселок|кп|садовое товарищество|снт|территория)\s+", re.I)


def region_key(r):
    k = re.sub(r"\(.*?\)|/.*?/", " ", r.lower().replace("ё", "е"))
    k = REG_WORDS.sub(" ", k)
    k = re.sub(r"\bг\.?(?=\s|$)", " ", k)
    k = re.sub(r"[^а-яa-z0-9-]+", " ", k).strip()
    return k.split(" ")[0] if k else ""


def clean_city(c):
    c = c.strip().strip('"«»')
    for _ in range(2):
        c = CITY_PREFIX.sub("", c).strip()
    return c[:1].upper() + c[1:] if c else c


KNOWN_REG = set()


def split_addr(full):
    parts = [p.strip() for p in (full or "").split(",") if p.strip()]
    parts = [p for p in parts if p.lower() not in ("россия", "российская федерация", "рф") and not re.fullmatch(r"\d{6}", p)]
    while parts and re.fullmatch(r"\d+", parts[0]):
        parts = parts[1:]
    if not parts:
        return "", "", ""
    f0 = re.sub(r"\s+г\.?$", "", clean_city(parts[0])).lower().replace("ё", "е")
    f = FED.get(f0)
    if f:
        rest = parts[1:]
        if rest and FED.get(clean_city(rest[0]).lower()) == f:
            rest = rest[1:]
        return f, f, ", ".join(rest)
    if (REGIONISH.search(parts[0]) and not NOT_REGION.search(parts[0])) or (len(parts) > 2 and region_key(parts[0]) in KNOWN_REG and not CITY_PREFIX.match(parts[0])):
        region, rest = parts[0], parts[1:]
    else:
        region, rest = "", parts
    i = 0
    while i < len(rest) - 1 and SKIP.search(rest[i]) and not CITY_PREFIX.match(rest[i]):
        i += 1
    if rest and STREETISH.search(rest[i]) and i > 0:
        i -= 1
    city = clean_city(rest[i]) if rest else clean_city(region)
    return region, city, ", ".join(rest[i + 1:])


def slug(s):
    return hashlib.md5(s.encode()).hexdigest()[:10]


def fetch():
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
    raw, keys = [], list(ids)
    for k in range(0, len(keys), 100):
        for attempt in range(4):
            code, j, tr = o.call("/v1/delivery-point/info", {"delivery_point_ids": keys[k:k + 100]})
            if code == 200:
                break
            time.sleep(2 + attempt * 3)
        for p in j.get("delivery_points", []):
            p["_m"] = ids.get(p["delivery_point_id"], [])
            raw.append(p)
        if k % 10000 == 0:
            print(f"  {k}/{len(keys)}")
    return {"methods": {str(k): {"name": v["name"], "bulky": bool(v.get("is_bulky"))} for k, v in methods.items()}, "points": raw}


def build(data):
    import collections
    methods, pts = data["methods"], []
    for p in data["points"]:
        f = [x.strip() for x in (p.get("full_address") or "").split(",") if x.strip() and x.strip().lower() != "россия" and not re.fullmatch(r"\d+", x.strip())]
        if f and REGIONISH.search(f[0]) and not NOT_REGION.search(f[0]):
            KNOWN_REG.add(region_key(f[0]))
    KNOWN_REG.discard("")
    print("Известных регионов:", len(KNOWN_REG))
    for p in data["points"]:
        if not p.get("is_active", True):
            continue
        region, city, street = split_addr(p.get("full_address"))
        if not city:
            continue
        c = p.get("coordinates") or {}
        r = p.get("restrictions") or {}
        pts.append({"id": str(p["delivery_point_id"]), "region": region, "rk": region_key(region) if region else "", "city": city, "a": street or p.get("full_address", ""),
                    "t": p.get("type", ""), "lat": round(c.get("latitude", 0), 5), "lon": round(c.get("longitude", 0), 5),
                    "kg": round((r.get("max_weight_g") or 0) / 1000, 1), "b": 1 if p.get("is_bulky") else 0,
                    "m": [str(x) for x in p.get("_m", [])]})
    # регион без названия — берём по городу, если город однозначен
    by_city = collections.defaultdict(collections.Counter)
    for p in pts:
        if p["rk"]:
            by_city[p["city"].lower()][p["rk"]] += 1
    grid = collections.defaultdict(list)
    for p in pts:
        if p["rk"] and p["lat"]:
            grid[(int(p["lat"] * 4), int(p["lon"] * 4))].append(p)
    def nearest(p):
        gx, gy = int(p["lat"] * 4), int(p["lon"] * 4)
        for r in range(0, 9):
            cand = [q for dx in range(-r, r + 1) for dy in range(-r, r + 1) if max(abs(dx), abs(dy)) == r for q in grid.get((gx + dx, gy + dy), [])]
            if cand:
                return min(cand, key=lambda q: (q["lat"] - p["lat"]) ** 2 + (q["lon"] - p["lon"]) ** 2)["rk"]
        return None
    for p in pts:
        if not p["rk"]:
            c = by_city.get(p["city"].lower())
            p["rk"] = (c.most_common(1)[0][0] if c else None) or (nearest(p) if p["lat"] else None) or "прочие"
    names = collections.defaultdict(collections.Counter)
    for p in pts:
        if p["region"]:
            names[p["rk"]][p["region"]] += 1
    def pretty(rk):
        n = names[rk].most_common(1)[0][0] if names[rk] else rk.title()
        n = re.sub(r"\bОбласть\b", "область", n)
        n = re.sub(r"\bКрай\b", "край", n)
        n = re.sub(r"\bАвтономный Округ\b", "автономный округ", n)
        n = re.sub(r"\bобл\.?$", "область", n)
        return n
    regions = sorted({p["rk"] for p in pts})
    rname = {rk: pretty(rk) for rk in regions}
    by_region, cities = {}, {}
    for p in pts:
        by_region.setdefault(p["rk"], []).append(p)
        key = (p["rk"], p["city"])
        c = cities.setdefault(key, [0, 0.0, 0.0])
        c[0] += 1; c[1] += p["lat"]; c[2] += p["lon"]
    os.makedirs(os.path.join(OUT, "r"), exist_ok=True)
    for old in os.listdir(os.path.join(OUT, "r")):
        os.remove(os.path.join(OUT, "r", old))
    ridx = {rk: i for i, rk in enumerate(regions)}
    for rk, lst in by_region.items():
        lst.sort(key=lambda p: (p["city"], p["a"]))
        rows = [[p["id"], p["city"], p["a"], p["t"], p["lat"], p["lon"], p["kg"], p["b"], p["m"]] for p in lst]
        json.dump(rows, open(os.path.join(OUT, "r", slug(rk) + ".json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    cl = sorted(([city, ridx[rk], n, round(la / n, 3), round(lo / n, 3)] for (rk, city), (n, la, lo) in cities.items()), key=lambda x: -x[2])
    json.dump({"updated": time.strftime("%Y-%m-%d"), "v": 2,
               "regions": [[rname[rk], slug(rk)] for rk in regions],
               "fields": ["city", "region", "count", "lat", "lon"],
               "point_fields": ["id", "city", "address", "type", "lat", "lon", "max_kg", "bulky", "methods"],
               "methods": methods, "cities": cl}, open(os.path.join(OUT, "cities.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"Готово: пунктов {len(pts)}, городов {len(cl)}, регионов {len(regions)}")
    print("Саратов:", [c for c in cl if c[0] in ("Саратов", "Энгельс")])
    print("Регионы:", [(rname[rk], len(by_region[rk])) for rk in regions])
    import random
    random.seed(3)
    print("Примеры городов:", random.sample([c[0] for c in cl], min(80, len(cl))))
    odd = [c[0] for c in cl if re.search(r"(ул\.|улица|совхоз|отделени|\d)", c[0], re.I)]
    print("Странные названия:", len(odd), odd[:40])


def main():
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):   # пересборка из сохранённой выгрузки
        data = json.load(gzip.open(sys.argv[1], "rt", encoding="utf-8"))
    else:
        data = fetch()
        with gzip.open(os.path.join(ROOT, "pvz_raw.json.gz"), "wt", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    build(data)


if __name__ == "__main__":
    main()
