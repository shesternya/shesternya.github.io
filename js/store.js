/*
  Локальная база «Шестерни».
  Сейчас все данные (товары, промокоды, заказы, настройки) хранятся в браузере
  этого устройства (localStorage). Интерфейс повторяет облачные базы
  (doc / collection / onSnapshot), поэтому позже его можно заменить
  на Supabase или Firebase, не переписывая страницы.
*/
(function () {
  const PFX = "shest:";
  const listeners = new Set();
  const clone = (x) => (x === undefined ? undefined : JSON.parse(JSON.stringify(x)));

  function read(col) {
    try { return JSON.parse(localStorage.getItem(PFX + col) || "{}"); } catch (e) { return {}; }
  }
  function write(col, obj) {
    try { localStorage.setItem(PFX + col, JSON.stringify(obj)); }
    catch (e) { const err = new Error("Память браузера заполнена"); err.code = "quota_exceeded"; throw err; }
    notify(col);
  }
  function notify(col) { listeners.forEach((l) => { if (l.col === col) l.fire(); }); }
  window.addEventListener("storage", (e) => {
    if (e.key && e.key.startsWith(PFX)) notify(e.key.slice(PFX.length));
  });

  const meta = { fromCache: false, hasPendingWrites: false };
  const snapDoc = (id, data) => ({ id, exists: data !== undefined, data: () => clone(data), metadata: meta });
  const rid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

  function docRef(col, id) {
    return {
      id, path: col + "/" + id,
      async get() { return snapDoc(id, read(col)[id]); },
      async set(data) { const o = read(col); o[id] = clone(data); write(col, o); },
      async update(data) {
        const o = read(col);
        if (!o[id]) { const e = new Error("Запись не найдена"); e.code = "invalid_argument"; throw e; }
        o[id] = Object.assign({}, o[id], clone(data)); write(col, o);
      },
      async delete() { const o = read(col); delete o[id]; write(col, o); },
      onSnapshot(next) {
        const l = { col, fire: () => next(snapDoc(id, read(col)[id])) };
        listeners.add(l); setTimeout(l.fire, 0);
        return () => listeners.delete(l);
      }
    };
  }

  function query(col, opts) {
    opts = opts || {};
    const run = () => {
      let docs = Object.entries(read(col)).map(([id, d]) => snapDoc(id, d));
      (opts.where || []).forEach(([f, op, v]) => {
        docs = docs.filter((d) => {
          const x = d.data()[f];
          return op === "==" ? x === v : op === "!=" ? x !== v : op === ">" ? x > v : op === ">=" ? x >= v : op === "<" ? x < v : op === "<=" ? x <= v : true;
        });
      });
      if (opts.order) {
        const [f, dir] = opts.order;
        docs.sort((a, b) => { const x = a.data()[f], y = b.data()[f]; return (x > y ? 1 : x < y ? -1 : 0) * (dir === "desc" ? -1 : 1); });
      } else docs.sort((a, b) => (a.id > b.id ? 1 : -1));
      if (opts.limit) docs = docs.slice(0, opts.limit);
      return { docs, size: docs.length, empty: !docs.length, metadata: meta, docChanges: () => [] };
    };
    return {
      where(f, op, v) { return query(col, Object.assign({}, opts, { where: (opts.where || []).concat([[f, op, v]]) })); },
      orderBy(f, dir) { return query(col, Object.assign({}, opts, { order: [f, dir || "asc"] })); },
      limit(n) { return query(col, Object.assign({}, opts, { limit: n })); },
      async get() { return run(); },
      onSnapshot(next) {
        const l = { col, fire: () => next(run()) };
        listeners.add(l); setTimeout(l.fire, 0);
        return () => listeners.delete(l);
      }
    };
  }

  const DB = {
    doc(path) { const [c, id] = path.split("/"); return docRef(c, id); },
    collection(col) {
      return Object.assign(query(col), {
        path: col,
        doc: (id) => docRef(col, id || rid()),
        async add(data) { const r = docRef(col, rid()); await r.set(data); return r; }
      });
    },
    async product(id) { return read("products")[id] || null; },
    /* большие служебные данные (например, прайс поставщика) */
    getRaw(key, def) { try { const v = localStorage.getItem(PFX + key); return v ? JSON.parse(v) : def; } catch (e) { return def; } },
    setRaw(key, val) {
      try { localStorage.setItem(PFX + key, JSON.stringify(val)); return true; }
      catch (e) { const err = new Error("Память браузера заполнена"); err.code = "quota_exceeded"; throw err; }
    },
    usageKB() {
      let n = 0;
      try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k.startsWith(PFX)) n += (localStorage.getItem(k) || "").length; } } catch (e) {}
      return Math.round(n * 2 / 1024);
    }
  };

  /* первый запуск: кладём стартовые карточки товаров */
  try {
    if (!localStorage.getItem(PFX + "seeded") && Array.isArray(window.SEED_PRODUCTS)) {
      const o = read("products");
      window.SEED_PRODUCTS.forEach((p, i) => { if (!o[p.id]) o[p.id] = Object.assign({ order: i + 1, active: true }, p); });
      localStorage.setItem(PFX + "products", JSON.stringify(o));
      localStorage.setItem(PFX + "seeded", "1");
    }
  } catch (e) {}

  window.LocalDB = DB;
})();
