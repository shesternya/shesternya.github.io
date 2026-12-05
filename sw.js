/* Офлайн-режим: страницы обновляются из сети, а без сети открываются из кэша. */
const CACHE = "shesternya-v25";
const CORE = [
  "./", "index.html", "admin.html", "js/store.js", "js/products.js", "js/caticons.js", "js/extras.js", "js/product.js", "js/pvz.js", "js/track.js", "css/fonts.css", "js/api.js", "js/config.js", "privacy.html", "oferta.html", "contacts.html",
  "manifest.webmanifest", "admin.webmanifest",
  "icons/shop-192.png", "icons/admin-192.png"
];
self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  if (new URL(req.url).pathname.startsWith("/data/pvz/")) return; // пункты выдачи — всегда свежие из сети
  const isPage = req.mode === "navigate" || /\.(html|js|webmanifest)$/.test(new URL(req.url).pathname);
  if (isPage) {
    const net = req.mode === "navigate" ? fetch(req.url, { cache: "no-cache", credentials: "same-origin" }) : fetch(req, { cache: "no-cache" });
    e.respondWith(net.then((res) => { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); return res; })
      .catch(() => caches.match(req).then((r) => r || caches.match("index.html"))));
  } else {
    // в кэш кладём только успешные ответы: иначе «нет картинки» запоминается навсегда
    e.respondWith(caches.match(req).then((r) => r || fetch(req).then((res) => { if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(req, copy)); } return res; })));
  }
});
