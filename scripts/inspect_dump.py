import glob, os, re, sys
from bs4 import BeautifulSoup
for f in glob.glob(os.path.join(sys.argv[1], "*.html")):
    h = open(f, encoding="utf-8").read()
    print("=== ", f, len(h))
    for m in re.finditer(r"наличи|Саратов|Нет в", h):
        print("STOCK:", re.sub(r"\s+", " ", h[max(0, m.start()-250):m.start()+150]))
    print("--- IMGS")
    for u in sorted(set(re.findall(r"/wa-data/public/shop/products/[^\"' )]+", h)))[:30]:
        print(u)
    soup = BeautifulSoup(h, "html.parser")
    print("--- CLASSES with feature/spec/char/param")
    cls = set()
    for el in soup.find_all(class_=True):
        for c in el["class"]:
            if re.search(r"feat|spec|char|param|prop|stock|avail|price|tab", c, re.I):
                cls.add(el.name + "." + c)
    print(sorted(cls))
    i = h.find("Мощность")
    while i >= 0 and i < len(h):
        print("POW:", re.sub(r"\s+", " ", h[max(0, i-400):i+400]))
        i = h.find("Мощность", i + 5000)
        if i > 0 and h.count("Мощность") > 6: break
