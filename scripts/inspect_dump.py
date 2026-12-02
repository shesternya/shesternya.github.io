import glob, os, re, sys
from bs4 import BeautifulSoup
for f in glob.glob(os.path.join(sys.argv[1], "*.html")):
    h = open(f, encoding="utf-8").read()
    soup = BeautifulSoup(h, "html.parser")
    og = soup.find("meta", property="og:image"); print("OG:", og and og.get("content"))
    for sel in [".product-features", ".l-product-features", ".js-product-features"]:
        el = soup.select_one(sel)
        if el: print("FEAT", sel, re.sub(r"\s+", " ", str(el))[:2500]); break
    for sel in [".product-gallery", "[class*=gallery]"]:
        for el in soup.select(sel)[:3]:
            print("GAL", el.name, el.get("class"), re.sub(r"\s+", " ", str(el))[:700])
    for el in soup.select("[class*=product-description]")[:2]:
        print("DESC", el.get("class"), re.sub(r"\s+", " ", el.get_text(" ", strip=True))[:300])
    pr = soup.select_one(".product-main__price"); print("PRICE", pr and re.sub(r"\s+", " ", str(pr))[:400])
