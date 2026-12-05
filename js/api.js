/*
  Облачная база «ТОРК» (Yandex Cloud).
  Повторяет интерфейс js/store.js (doc / collection / onSnapshot / getRaw / setRaw),
  поэтому магазин и пульт работают с ней так же, как с хранилищем в браузере.
  Включается, если в js/config.js задан адрес API (window.SHEST_API).
*/
(function () {
  const API = (window.SHEST_API || "").replace(/\/$/, "");
  if (!API) return;
  window.LocalOnlyDB = window.LocalDB;

  const TOKEN_KEY = "shest:token";
  const clone = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));
  const token = () => { try { return localStorage.getItem(TOKEN_KEY) || ""; } catch (e) { return ""; } };
  const isAdmin = () => !!token();

  async function call(method, path, body) {
    const headers = { "Content-Type": "application/json" };
    if (token()) headers.Authorization = "Bearer " + token();
    let res;
    try {
      res = await fetch(API + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
    } catch (e) {
      const err = new Error("Нет связи с сервером. Проверьте интернет."); err.code = "network"; throw err;
    }
    let data = null;
    try { data = await res.json(); } catch (e) {}
    if (res.status === 401 && path.startsWith("/c/")) {
      try { localStorage.removeItem(TOKEN_KEY); } catch (e) {}
      window.dispatchEvent(new CustomEvent("shest:auth-required"));
    }
    if (!res.ok) {
      const err = new Error((data && data.error) || "Ошибка сервера"); err.code = res.status; err.status = res.status; err.data = data; throw err;
    }
    return data;
  }

  /* --- кэш коллекций и подписки --- */
  const cache = {};          // col -> {id: data}
  const loaded = {};         // col -> Promise
  const listeners = new Set();
  const meta = { fromCache: false, hasPendingWrites: false };
  const snapDoc = (id, data) => ({ id, exists: data !== undefined, data: () => clone(data), metadata: meta });

  function notify(col) { listeners.forEach((l) => { if (l.col === col) l.fire(); }); }

  async function load(col, force) {
    if (!force && loaded[col]) return loaded[col];
    loaded[col] = (async () => {
      let docs;
      if (col === "products" && !isAdmin()) {
        let r = await call("GET", "/products"), all = r.docs;
        for (let guard = 0; r.next && guard < 50; guard++) {   // список приходит частями
          r = await call("GET", "/products?after=" + encodeURIComponent(r.next));
          all = all.concat(r.docs || []);
        }
        docs = all.map((d) => ({ id: d.id, data: d }));
      } else {
        let r = await call("GET", "/c/" + col);
        // большие коллекции (товары) приходят частями
        for (let guard = 0; r && r.next && guard < 50; guard++) {
          const more = await call("GET", "/c/" + col + "?after=" + encodeURIComponent(r.next));
          r = { docs: r.docs.concat(more.docs || []), next: more.next };
        }
        docs = r.docs;
      }
      cache[col] = Object.fromEntries(docs.map((d) => [d.id, d.data]));
      lastLoad[col] = Date.now();
      notify(col);
      return cache[col];
    })();
    try { return await loaded[col]; } catch (e) { delete loaded[col]; throw e; }
  }

  /* обновление: пульт — раз в 30 секунд; витрина покупателя (каталог) — раз в 5 минут */
  const lastLoad = {};
  function refresh(minAgeMs) {
    new Set([...listeners].map((l) => l.col)).forEach((c) => {
      const age = Date.now() - (lastLoad[c] || 0);
      const need = c === "products" && !isAdmin() ? Math.max(minAgeMs, 300000) : minAgeMs;
      if (age >= need) { lastLoad[c] = Date.now(); load(c, true).catch(() => {}); }
    });
  }
  setInterval(() => { if (!document.hidden) refresh(25000); }, 30000);
  window.addEventListener("hashchange", () => refresh(0));
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(0); });

  function docRef(col, id) {
    return {
      id, path: col + "/" + id,
      async get() {
        if (col === "promos" && !isAdmin()) {
          try { const r = await call("GET", "/promo/" + encodeURIComponent(id)); return snapDoc(id, r); }
          catch (e) { if (e.status === 404) return snapDoc(id, undefined); throw e; }
        }
        const c = await load(col); return snapDoc(id, c[id]);
      },
      async set(data) {
        // заказ с витрины всегда идёт через сервер (пересчёт цен и доставки), даже если на устройстве открыт пульт
        if (col === "orders" && (!isAdmin() || (data && data.channel === "site"))) {
          const r = await call("POST", "/order", data);
          this.result = r; return r;
        }
        await call("PUT", "/c/" + col + "/" + encodeURIComponent(id), data);
        (cache[col] = cache[col] || {})[id] = clone(data); notify(col);
      },
      async update(data) {
        await call("PATCH", "/c/" + col + "/" + encodeURIComponent(id), data);
        if (cache[col] && cache[col][id]) cache[col][id] = Object.assign({}, cache[col][id], clone(data));
        notify(col);
      },
      async delete() {
        await call("DELETE", "/c/" + col + "/" + encodeURIComponent(id));
        if (cache[col]) delete cache[col][id]; notify(col);
      },
      onSnapshot(next, onErr) {
        const l = { col, fire: () => next(snapDoc(id, (cache[col] || {})[id])) };
        listeners.add(l);
        load(col).then(l.fire, (e) => onErr && onErr(e));
        return () => listeners.delete(l);
      }
    };
  }

  function query(col, opts) {
    opts = opts || {};
    const run = () => {
      let docs = Object.entries(cache[col] || {}).map(([id, d]) => snapDoc(id, d));
      if (opts.order) {
        const [f, dir] = opts.order;
        docs.sort((a, b) => { const x = a.data()[f], y = b.data()[f]; return (x > y ? 1 : x < y ? -1 : 0) * (dir === "desc" ? -1 : 1); });
      }
      if (opts.limit) docs = docs.slice(0, opts.limit);
      return { docs, size: docs.length, empty: !docs.length, metadata: meta, docChanges: () => [] };
    };
    return {
      orderBy(f, dir) { return query(col, Object.assign({}, opts, { order: [f, dir || "asc"] })); },
      limit(n) { return query(col, Object.assign({}, opts, { limit: n })); },
      where() { return query(col, opts); },
      async get() { await load(col); return run(); },
      onSnapshot(next, onErr) {
        const l = { col, fire: () => next(run()) };
        listeners.add(l);
        load(col).then(l.fire, (e) => onErr && onErr(e));
        return () => listeners.delete(l);
      }
    };
  }

  /* служебные документы пульта (прайс поставщика и т.п.) лежат в коллекции meta */
  const RAW_COLS = ["settings", "costs", "products"];
  const DB = {
    cloud: true,
    api: API,
    isAdmin,
    doc(path) { const [c, id] = path.split("/"); return docRef(c, id); },
    collection(col) {
      return Object.assign(query(col), {
        path: col,
        doc: (id) => docRef(col, id || Date.now().toString(36) + Math.random().toString(36).slice(2, 7)),
        async add(data) { const r = docRef(col, Date.now().toString(36)); await r.set(data); return r; }
      });
    },
    async batch(col, ops) {
      for (let i = 0; i < ops.length; i += 500) await call("POST", "/c/" + col + "/_batch", { ops: ops.slice(i, i + 500) });
      await load(col, true);
    },
    getRaw(key, def) {
      if (RAW_COLS.includes(key)) return clone(cache[key]) || def;
      const m = (cache.meta || {})[key];
      return m === undefined ? def : clone(m.value);
    },
    setRaw(key, val) {
      (cache.meta = cache.meta || {})[key] = { value: clone(val) };
      return call("PUT", "/c/meta/" + encodeURIComponent(key), { value: val });
    },
    /* прямой вызов API: чат, отзывы */
    api(method, path, body) { return call(method, path, body); },
    /* полная карточка товара (фото, характеристики, описание) */
    async product(id) {
      if (isAdmin()) { const c = await load("products"); return clone(c[id]) || null; }
      try { return await call("GET", "/products/" + encodeURIComponent(id)); }
      catch (e) { if (e.status === 404) return null; throw e; }
    },
    preload(cols) { return Promise.all(cols.map((c) => load(c).catch(() => null))); },
    async login(password) {
      const r = await call("POST", "/login", { password });
      localStorage.setItem(TOKEN_KEY, r.token);
      return true;
    },
    logout() { try { localStorage.removeItem(TOKEN_KEY); } catch (e) {} },
    usageKB() { return 0; }
  };

  window.LocalDB = DB;
})();
