"""
Сбор карточек товаров с utake.ru (сайт Ресанты с РРЦ) по артикулам из data/sources/<block>.json.

Для каждого артикула: поиск на utake -> страница товара с тем же «Артикул:» ->
название, цена (РРЦ), наличие, характеристики, описание, фото.
Результат: data/catalog/<block>.json, фото в img/p/, карточки в базе магазина (через API пульта).

Запуск (GitHub Actions): python scripts/utake_sync.py --block heat [--limit 3] [--debug] [--no-push]
"""
import argparse
import io
import json
import os
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup
from PIL import Image

BASE = "https://utake.ru"
UA = "Mozilla/5.0 (compatible; ShesternyaCatalogBot/1.0; +https://shesternya.github.io/contacts.html)"
PAUSE = 1.5          # пауза между запросами, чтобы не нагружать сайт
MAX_PHOTOS = 3
PHOTO_PX = 900
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BRANDS = ["Ресанта", "Вихрь", "Huter", "Eurolux"]

S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "ru-RU,ru;q=0.9"})


def get(url, **kw):
    for attempt in range(3):
        try:
            r = S.get(url, timeout=30, **kw)
            time.sleep(PAUSE)
            if r.status_code == 200:
                return r
            if r.status_code in (403, 429):
                print(f"  ! {r.status_code} на {url}, пауза 30 с")
                time.sleep(30)
        except requests.RequestException as e:
            print(f"  ! ошибка сети: {e}")
            time.sleep(5)
    return None


def sku_re(sku):
    return re.compile(r"Артикул\s*:?\s*" + re.escape(sku) + r"(?![\d/])")


def find_product_url(sku, debug=False):
    r = get(f"{BASE}/search/?query={urllib.parse.quote(sku)}")
    if not r:
        return None, None
    soup = BeautifulSoup(r.text, "html.parser")
    links = []
    for img in soup.select('img[data-src*="/shop/products/"], img[src*="/shop/products/"]'):
        a = img.find_parent("a")
        if a and a.get("href") and a["href"] not in links:
            links.append(a["href"])
    if debug:
        print(f"  кандидатов в поиске: {len(links)}: {links[:5]}")
    pat = sku_re(sku)
    for href in links[:6]:
        url = urllib.parse.urljoin(BASE, href)
        p = get(url)
        if p and pat.search(BeautifulSoup(p.text, "html.parser").get_text(" ")):
            return url, p.text
    return None, None


def num(s):
    s = re.sub(r"[^\d,.]", "", s or "").replace(",", ".")
    try:
        return round(float(s))
    except ValueError:
        return None


def parse_product(url, html, debug=False):
    if debug and os.environ.get("DUMP_DIR"):
        os.makedirs(os.environ["DUMP_DIR"], exist_ok=True)
        open(os.path.join(os.environ["DUMP_DIR"], re.sub(r"\W+", "_", url)[-60:] + ".html"), "w", encoding="utf-8").write(html)
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    h1 = soup.find("h1")
    name = h1.get_text(" ", strip=True) if h1 else ""

    price = None
    m = soup.find(attrs={"itemprop": "price"})
    if m:
        price = num(m.get("content") or m.get_text())
    if not price:
        for s in soup.find_all("script", type="application/ld+json"):
            try:
                j = json.loads(s.string or "")
                offers = (j if isinstance(j, dict) else {}).get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = num(str(offers.get("price", "")))
                if price:
                    break
            except Exception:
                pass
    if not price:
        el = soup.select_one('[class*="price"]')
        if el:
            price = num(el.get_text())

    in_stock = None
    if re.search(r"Нет в наличии|Нет на складе", text):
        in_stock = False
    elif re.search(r"В наличии", text):
        in_stock = True

    specs = {}
    for row in soup.select("table.features tr, .features tr, table.product-features tr, .product-features tr"):
        cells = row.find_all(["td", "th"])
        if len(cells) >= 2:
            k = cells[0].get_text(" ", strip=True).rstrip(":")
            v = cells[-1].get_text(" ", strip=True)
            if k and v and len(k) < 80 and len(v) < 200:
                specs[k] = v
    if not specs:  # запасной вариант: любые таблицы «название — значение»
        for row in soup.select("table tr"):
            cells = row.find_all("td")
            if len(cells) == 2:
                k, v = cells[0].get_text(" ", strip=True).rstrip(":"), cells[1].get_text(" ", strip=True)
                if k and v and len(k) < 60 and len(v) < 150 and not k.isdigit():
                    specs[k] = v
    specs = dict(list(specs.items())[:30])

    desc = ""
    d = soup.find(attrs={"itemprop": "description"}) or soup.select_one("#product-description, .product-description, .description")
    if d:
        desc = re.sub(r"\s+", " ", d.get_text(" ", strip=True))[:700]
    if not desc:
        md = soup.find("meta", attrs={"name": "description"})
        desc = (md.get("content") or "")[:400] if md else ""

    # фото: папка товара в /wa-data/public/shop/products/XX/YY/ID/images/
    photos = []
    og = soup.find("meta", property="og:image")
    folder = None
    if og and og.get("content"):
        mm = re.search(r"/shop/products/(\d+/\d+/\d+)/images/", og["content"])
        folder = mm.group(1) if mm else None
    for tag in soup.find_all(["img", "a"]):
        for attr in ("data-src", "src", "href", "data-zoom-image", "data-large"):
            u = tag.get(attr) or ""
            mm = re.search(r"/wa-data/public/shop/products/(\d+/\d+/\d+)/images/(\d+)/\2\.[^\"' ]+?\.(png|jpe?g|webp)", u)
            if mm and (folder is None or mm.group(1) == folder):
                folder = folder or mm.group(1)
                big = f"{BASE}/wa-data/public/shop/products/{mm.group(1)}/images/{mm.group(2)}/{mm.group(2)}.970.{mm.group(3)}"
                if big not in photos:
                    photos.append(big)
    if not photos and og and og.get("content"):
        photos.append(urllib.parse.urljoin(BASE, og["content"]))

    if debug:
        print(f"  name={name!r} price={price} stock={in_stock} specs={len(specs)} photos={len(photos)} desc={len(desc)}")
        print(f"  specs sample: {list(specs.items())[:6]}")
        if not specs:
            i = text.find("Характеристики")
            print(f"  around 'Характеристики': {text[i:i+600] if i >= 0 else '—'}")
        if not price:
            for el in soup.select('[class*="price"]')[:5]:
                print(f"  price el: {el.name} class={el.get('class')} text={el.get_text(' ', strip=True)[:60]}")
    return {"name": name, "price": price, "inStock": in_stock, "specs": specs, "desc": desc, "photos": photos[:MAX_PHOTOS], "url": url}


def save_photo(url, path):
    r = get(url)
    if not r and ".970." in url:
        r = get(url.replace(".970.", ".750."))
    if not r:
        return False
    try:
        im = Image.open(io.BytesIO(r.content)).convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.split()[3])
        bg.thumbnail((PHOTO_PX, PHOTO_PX))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        bg.save(path, "WEBP", quality=80, method=6)
        return True
    except Exception as e:
        print(f"  ! фото не сохранилось: {e}")
        return False


def brand_of(name):
    for b in BRANDS:
        if b.lower() in name.lower():
            return b
    return ""


def pid(sku):
    return re.sub(r"[^A-Za-z0-9_.-]", "-", sku)


def push(products, api, password):
    h = {"Origin": "https://shesternya.github.io", "Content-Type": "application/json"}
    r = requests.post(api + "/login", json={"password": password}, headers=h, timeout=30)
    r.raise_for_status()
    h["Authorization"] = "Bearer " + r.json()["token"]
    ops = [{"id": p["id"], "data": p} for p in products]
    for i in range(0, len(ops), 200):
        rr = requests.post(api + "/c/products/_batch", json={"ops": ops[i:i + 200]}, headers=h, timeout=120)
        rr.raise_for_status()
    print(f"✓ В базу магазина записано карточек: {len(ops)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--block", default="heat")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()

    src = json.load(open(os.path.join(ROOT, "data", "sources", a.block + ".json"), encoding="utf-8"))
    items = src["items"][: a.limit or None]
    out, missing = [], []
    for n, it in enumerate(items, 1):
        sku = it["sku"]
        print(f"[{n}/{len(items)}] {sku} {it['name']}")
        url, html = find_product_url(sku, a.debug)
        if not url:
            print("  — на utake не найден")
            missing.append(it)
            continue
        p = parse_product(url, html, a.debug)
        imgs = []
        for k, ph in enumerate(p["photos"], 1):
            rel = f"img/p/{pid(sku)}-{k}.webp"
            if save_photo(ph, os.path.join(ROOT, rel)):
                imgs.append(rel)
        out.append({
            "id": pid(sku), "sku": sku, "name": p["name"] or it["name"], "brand": brand_of(p["name"] or it["name"]),
            "cat": a.block, "sub": it["sub"], "subName": it["subName"],
            "price": p["price"], "rrc": p["price"], "inStock": p["inStock"],
            "sale": it.get("sale", False), "specs": p["specs"], "desc": p["desc"],
            "img": imgs[0] if imgs else "", "imgs": imgs, "source": p["url"],
            "active": bool(p["price"]), "order": n,
            "updatedAt": datetime.now(timezone.utc).isoformat(),
        })
        print(f"  ✓ {p['price']} ₽, фото {len(imgs)}, характеристик {len(p['specs'])}, наличие {p['inStock']}")

    os.makedirs(os.path.join(ROOT, "data", "catalog"), exist_ok=True)
    json.dump({"block": a.block, "title": src.get("title"), "updatedAt": datetime.now(timezone.utc).isoformat(),
               "items": out, "missing": [m["sku"] for m in missing]},
              open(os.path.join(ROOT, "data", "catalog", a.block + ".json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"\nИтого: найдено {len(out)} из {len(items)}, без цены {sum(1 for o in out if not o['price'])}, не найдено {len(missing)}")
    if missing:
        print("Не найдены на utake: " + ", ".join(m["sku"] for m in missing))

    api, pw = os.environ.get("SHEST_API"), os.environ.get("ADMIN_PASSWORD")
    if out and not a.no_push and api and pw:
        push([o for o in out if o["price"]], api, pw)
    if not out:
        sys.exit(1)


if __name__ == "__main__":
    main()
