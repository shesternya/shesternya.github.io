"""
Генерирует отдельную страницу на каждый товар: p/{id}.html (для Яндекса и для ссылок),
а также 404.html, sitemap.xml и robots.txt.

Шаблон — index.html: страница товара — это витрина в «режиме товара» (body.pmode),
поэтому корзина, чат, отзывы и избранное работают так же, как на главной.
Внутри <main id="pp"> кладётся статичная версия карточки (для поисковиков и без JS);
скрипт js/product.js заменяет её живой карточкой с актуальной ценой.

Запуск: SHEST_API=... ADMIN_PASSWORD=... python scripts/build_pages.py
"""
import glob
import html
import json
import os
import re
import sys
from datetime import datetime, timezone

import requests
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.environ.get("SITE_URL", "https://shesternya.github.io").rstrip("/")
ORIGIN = "https://shesternya.github.io"
CATS = {"auto": "Автотовары", "boiler": "Котлы и водонагреватели", "build": "Все для строительства", "tool": "Инструменты",
        "lamp": "Лампы", "water": "Насосное оборудование", "consum": "Расходные материалы", "garden": "Садовая техника",
        "weld": "Сварочное оборудование", "power": "Силовая техника", "heat": "Климатическая техника", "parts": "Оригинальные запчасти"}
e = lambda s: html.escape(str(s or ""), quote=True)
rub = lambda n: f"{round(n):,}".replace(",", " ")


def api_products(api, password=None):
    """Живой список (цена, активность, рейтинг) — из публичного API; характеристики, описание и фото —
    из файлов data/catalog/*.json (их пишет сбор с utake), остальное — по одному товару из API."""
    h = {"Origin": ORIGIN}
    lite, after = {}, None
    while True:   # список приходит частями
        for attempt in range(6):
            try:
                r = requests.get(api + "/products", params={"after": after} if after else None, headers=h, timeout=120)
                if r.status_code < 500:
                    break
            except requests.RequestException as e:   # обрыв связи с облаком — повторяем
                if attempt == 5:
                    raise
                print("повтор:", type(e).__name__)
            time.sleep(5 * (attempt + 1))
        r.raise_for_status()
        j = r.json()
        lite.update({p["id"]: p for p in j["docs"]})
        after = j.get("next")
        if not after:
            break
    files = {}
    for fn in glob.glob(os.path.join(ROOT, "data", "catalog", "*.json")):
        for it in json.load(open(fn, encoding="utf-8")).get("items", []):
            files[it["id"]] = it
    out = []
    for i, lp in lite.items():
        if lp.get("active") is False or not lp.get("name") or not lp.get("price"):
            continue
        q = dict(files.get(i) or {})
        if not q or lp.get("full") and not q.get("specs") and not q.get("desc"):
            try:
                q = requests.get(f"{api}/products/{i}", headers=h, timeout=30).json() or {}
            except Exception:
                q = {}
        q = {k: v for k, v in q.items() if k not in ("cost", "source", "locked")}
        # из API берём всё живое: цену, название, фото, если их меняли в пульте
        for k in ("name", "price", "oldPrice", "img", "brand", "cat", "sub", "subName", "grp", "rating", "reviews", "order", "kw", "volt"):
            if lp.get(k) is not None:
                q[k] = lp[k]
        if lp.get("imgs") and not q.get("imgs"):
            q["imgs"] = lp["imgs"]
        q["id"] = i
        out.append(q)
    return out


def short(t, n=300):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def page(tpl, p, all_products):
    pid = p["id"]
    url = f"{SITE}/p/{pid}.html"
    img = p.get("img") or ""
    img_abs = f"{SITE}/{img}" if img else f"{SITE}/icons/shop-512.png"
    title = f"{p['name']} — купить, цена {rub(p['price'])} ₽ | ТОРК"
    desc = short(p.get("desc") or f"{p['name']}. Официальный дистрибьютор {p.get('brand') or 'Ресанта'}, гарантия производителя, доставка по всей России.", 200)
    ld = {"@context": "https://schema.org", "@type": "Product", "name": p["name"], "sku": p.get("sku"), "image": [f"{SITE}/{u}" for u in (p.get("imgs") or [img]) if u],
          "description": short(p.get("desc"), 500) or p["name"], "url": url,
          "offers": {"@type": "Offer", "price": p["price"], "priceCurrency": "RUB", "url": url, "itemCondition": "https://schema.org/NewCondition"}}
    if p.get("brand"):
        ld["brand"] = {"@type": "Brand", "name": p["brand"]}
    if p.get("reviews"):
        ld["aggregateRating"] = {"@type": "AggregateRating", "ratingValue": p["rating"], "reviewCount": p["reviews"]}
    head = (f'<base href="/">\n<link rel="canonical" href="{e(url)}">\n'
            f'<meta property="og:type" content="product">\n<meta property="og:title" content="{e(p["name"])}">\n'
            f'<meta property="og:description" content="{e(desc)}">\n<meta property="og:image" content="{e(img_abs)}">\n'
            f'<meta property="og:url" content="{e(url)}">\n<meta property="og:site_name" content="ТОРК">\n'
            f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")}</script>')
    specs = p.get("specs") or {}
    sim = [x for x in all_products if x["id"] != pid and (x.get("sub") == p.get("sub") if p.get("sub") else x.get("cat") == p.get("cat"))][:8]
    cat = CATS.get(p.get("cat"), "")
    static = f'''<div class="wrap">
<nav class="bc"><a href="/">Главная</a><span class="sep">→</span><a href="/#c={e(p.get("cat"))}">{e(cat)}</a>{f'<span class="sep">→</span><span>{e(p.get("subName"))}</span>' if p.get("subName") else ""}</nav>
<h1>{e(p["name"])}</h1>
<div class="pp-top"><div class="gal">{f'<img src="{e(img)}" alt="{e(p["name"])}" style="width:100%;max-width:520px;aspect-ratio:1/1;object-fit:contain;background:#fff;border-radius:16px">' if img else ""}</div>
<div class="info"><dl class="meta"><dt>Артикул</dt><dd>{e(p.get("sku"))}</dd>{f"<dt>Бренд</dt><dd>{e(p.get('brand'))}</dd>" if p.get("brand") else ""}</dl></div>
<aside class="buy"><div class="pr">{rub(p["price"])} <small>₽</small></div><p class="note">Цена рекомендована производителем. Доставка по всей России, гарантия производителя.</p></aside></div>
{f'<section class="psec"><h2>Описание</h2><div class="text">{e(p.get("desc"))}</div></section>' if p.get("desc") else ""}
{f'<section class="psec"><h2>Характеристики</h2><dl class="specs">' + "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in specs.items()) + "</dl></section>" if specs else ""}
{f'<section class="psec"><h2>Похожие товары</h2><ul>' + "".join(f'<li><a href="/p/{e(x["id"])}.html">{e(x["name"])}</a> — {rub(x["price"])} ₽</li>' for x in sim) + "</ul></section>" if sim else ""}
</div>'''
    s = tpl
    s = s.replace('<meta charset="utf-8">\n', '<meta charset="utf-8">\n' + head + "\n", 1)  # charset — первой строкой
    s = re.sub(r"<title>.*?</title>", f"<title>{e(title)}</title>", s, count=1)
    s = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{e(desc)}">', s, count=1)
    s = s.replace("<body>", f'<body class="pmode" data-pid="{e(pid)}">', 1)
    s = s.replace("<!--PP-->", static, 1)
    s = hero_h1_off(s)
    return s


def hero_h1_off(s):
    """На странице товара главный заголовок — название товара; заголовок витрины делаем обычным блоком."""
    a = s.find('<section class="hero home">')
    if a < 0:
        return s
    b = s.find("</section>", a)
    part = s[a:b].replace("<h1>", '<div class="h1" role="presentation">', 1).replace("</h1>", "</div>", 1)
    return s[:a] + part + s[b:]


def main():
    tpl = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    assert "<!--PP-->" in tpl and "<body>" in tpl, "в index.html нет меток шаблона"
    api = os.environ.get("SHEST_API") or re.search(r'SHEST_API = "([^"]+)"', open(os.path.join(ROOT, "js/config.js")).read()).group(1)
    products = api_products(api)
    products.sort(key=lambda p: (p.get("order") or 0))
    os.makedirs(os.path.join(ROOT, "p"), exist_ok=True)
    keep = set()
    for p in products:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", p["id"]):
            continue
        fn = os.path.join(ROOT, "p", p["id"] + ".html")
        keep.add(fn)
        new = page(tpl, p, products)
        old = open(fn, encoding="utf-8").read() if os.path.exists(fn) else None
        if old != new:
            open(fn, "w", encoding="utf-8").write(new)
    removed = 0
    for fn in glob.glob(os.path.join(ROOT, "p", "*.html")):
        if fn not in keep:
            os.remove(fn)
            removed += 1
    # 404: та же витрина в режиме товара; js/product.js сам возьмёт id из адреса /p/{id}.html
    nf = tpl.replace('<meta charset="utf-8">\n', '<meta charset="utf-8">\n<base href="/">\n<meta name="robots" content="noindex">\n', 1)
    nf = re.sub(r"<title>.*?</title>", "<title>ТОРК</title>", nf, count=1).replace("<body>", '<body class="pmode">', 1)
    open(os.path.join(ROOT, "404.html"), "w", encoding="utf-8").write(hero_h1_off(nf))
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [f"<url><loc>{SITE}/</loc><changefreq>daily</changefreq><priority>1.0</priority></url>"]
    for p in products:
        lm = (p.get("updatedAt") or today)[:10]
        urls.append(f"<url><loc>{SITE}/p/{e(p['id'])}.html</loc><lastmod>{lm}</lastmod><changefreq>weekly</changefreq></url>")
    for doc in ("oferta.html", "contacts.html", "privacy.html"):
        urls.append(f"<url><loc>{SITE}/{doc}</loc><changefreq>monthly</changefreq><priority>0.2</priority></url>")
    open(os.path.join(ROOT, "sitemap.xml"), "w", encoding="utf-8").write(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n")
    open(os.path.join(ROOT, "robots.txt"), "w", encoding="utf-8").write(
        f"User-agent: *\nDisallow: /admin.html\nDisallow: /data/\nDisallow: /scripts/\n\nSitemap: {SITE}/sitemap.xml\n")
    print(f"Страниц товаров: {len(keep)}, удалено устаревших: {removed}")


if __name__ == "__main__":
    sys.exit(main())
