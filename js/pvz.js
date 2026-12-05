/* Выбор пункта выдачи Ozon: город → список пунктов (ближайшие — по геопозиции, только по нажатию).
   Данные — статические файлы data/pvz/* (обновляет задача «Пункты выдачи Ozon» раз в неделю). Сторонних карт нет. */
(function () {
  const BASE = "/data/pvz/";
  let CITIES = null, METHODS = {}, REG = {};
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const norm = (s) => String(s || "").toLowerCase().replace(/ё/g, "е").trim();
  const km = (a, b, c, d) => { const r = Math.PI / 180, x = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 12742 * Math.asin(Math.sqrt(x)); };
  const fmtKm = (k) => k < 1 ? Math.round(k * 1000 / 10) * 10 + " м" : (k < 10 ? k.toFixed(1).replace(".", ",") : Math.round(k)) + " км";
  const typeName = (t) => /post|автомат|locker/i.test(t || "") ? "Постамат" : "Пункт выдачи";

  async function loadCities() {
    if (CITIES) return CITIES;
    const r = await fetch(BASE + "cities.json", { cache: "no-cache" });
    if (!r.ok) throw new Error("нет списка");
    const j = await r.json();
    METHODS = j.methods || {};
    CITIES = j.regions
      ? j.cities.map((c) => ({ city: c[0], region: j.regions[c[1]][0], file: j.regions[c[1]][1], n: c[2], lat: c[3], lon: c[4], k: norm(c[0]) }))
      : j.cities.map((c) => ({ city: c[0], region: c[1], file: c[2], n: c[3], lat: c[4], lon: c[5], k: norm(c[0]) }));
    return CITIES;
  }
  async function loadRegion(file) {
    if (!REG[file]) {
      const r = await fetch(BASE + "r/" + file + ".json");
      if (!r.ok) throw new Error("нет пунктов");
      REG[file] = (await r.json()).map((p) => ({ id: p[0], city: p[1], a: p[2], t: p[3], lat: p[4], lon: p[5], kg: p[6], b: p[7], m: p[8] || [], k: norm(p[2]) }));
    }
    return REG[file];
  }

  const CSS = `.pvzpick{position:absolute;inset:0;background:var(--surface,var(--panel));z-index:5;display:flex;flex-direction:column;padding-top:env(safe-area-inset-top,0px)}
.pvzpick header{display:flex;align-items:center;gap:10px;padding:14px 16px;border-bottom:1px solid var(--line)}.pvzpick h3{font-family:var(--display);font-size:17px;margin:0}
.pvzbar{display:flex;gap:8px;padding:12px 16px 6px}.pvzbar input{flex:1;min-width:0;font:inherit;padding:10px 12px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}
.pvzgeo{font:inherit;font-size:13px;border:1px solid var(--line);background:none;color:var(--ink);border-radius:8px;padding:0 10px;cursor:pointer;white-space:nowrap}
.pvzhint{padding:0 16px;font-size:13px;color:var(--muted);min-height:4px}.pvzhint:empty{display:none}
.lnk{all:unset;color:var(--accent);cursor:pointer;text-decoration:underline;text-underline-offset:2px}
.pvzlist{flex:1;overflow:auto;padding:6px 8px 20px;-webkit-overflow-scrolling:touch;overscroll-behavior:contain}
.pvzsub{margin:8px 8px 4px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.pvzrow{all:unset;box-sizing:border-box;display:grid;grid-template-columns:1fr auto;gap:2px 10px;width:100%;padding:10px 8px;border-bottom:1px solid var(--line);cursor:pointer;font-size:14px;line-height:1.3}
.pvzrow:hover,.pvzrow.on{background:var(--bg)}.pvzrow span{grid-column:1;color:var(--muted);font-size:12.5px}.pvzrow i{grid-row:1/3;grid-column:2;align-self:center;font-style:normal;font-family:var(--mono);font-size:12.5px;color:var(--muted)}
.pvzempty{padding:16px 8px;color:var(--muted);font-size:14px}
@media (max-width:520px){.pvzbar input{font-size:16px}}
.pvztabs{display:flex;gap:6px;padding:8px 16px 4px}.pvztabs button{flex:1;font:inherit;font-size:13.5px;padding:8px;border:1px solid var(--line);background:none;color:var(--ink);border-radius:8px;cursor:pointer}.pvztabs button.on{background:var(--ink);color:var(--surface,var(--panel,#fff));border-color:var(--ink)}
.pvzwide{width:min(860px,100vw)!important;max-width:100vw!important;transition:width .2s}
.pvzmap{flex:1;position:relative;margin:6px 0 0;min-height:240px}.pvzmapc{position:absolute;inset:0}
.pvzpin{background:none;border:0}.pvzpin i{display:block;width:22px;height:22px;margin:2px;border-radius:50% 50% 50% 0;transform:rotate(-45deg);background:var(--accent);border:2px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.35)}.pvzpin.on i{background:#1f8a4c}
.pvzpop b{display:block;font-size:14px;margin-bottom:2px}.pvzpop span{display:block;color:#666;font-size:12.5px;margin-bottom:8px}.pvzpop button{font:inherit;font-size:13.5px;font-weight:600;width:100%;padding:8px;border:0;border-radius:8px;background:var(--accent);color:#fff;cursor:pointer}
.marker-cluster{background:rgba(0,0,0,.12);border-radius:50%}.marker-cluster div{background:var(--accent);color:#fff;font:600 12px/30px var(--mono,monospace);width:30px;height:30px;margin:5px;border-radius:50%;text-align:center}
.pvzpick .lnk{all:unset;color:var(--accent);cursor:pointer;text-decoration:underline;text-underline-offset:2px}`;
  function style() { if (document.getElementById("pvzCss")) return; const t = document.createElement("style"); t.id = "pvzCss"; t.textContent = CSS; document.head.appendChild(t); }

  let el, st;
  function build(host) {
    style();
    el = document.createElement("div");
    el.className = "pvzpick"; el.hidden = true;
    el.innerHTML = `<header><button type="button" class="x pvzback" aria-label="Назад">←</button><h3>Пункт выдачи Ozon</h3></header>
      <div class="pvzbar"><input id="pvzQ" type="search" autocomplete="off" enterkeyhint="search"><button type="button" class="pvzgeo" id="pvzGeo">Рядом со мной</button></div>
      <div class="pvzhint" id="pvzHint"></div>
      <div class="pvztabs" id="pvzTabs" hidden><button type="button" data-v="list" class="on">Списком</button><button type="button" data-v="map">На карте</button></div>
      <div class="pvzlist" id="pvzList"></div><div class="pvzmap" id="pvzMap" hidden></div>`;
    host.appendChild(el);
    el.querySelector(".pvzback").onclick = () => { if (st.step === "points") showCities(); else close(); };
    el.querySelector("#pvzQ").oninput = () => paint();
    el.querySelector("#pvzGeo").onclick = geo;
    el.querySelector("#pvzTabs").onclick = (e) => { const b = e.target.closest("[data-v]"); if (b) setView(b.dataset.v); };
    el.querySelector("#pvzMap").addEventListener("click", (e) => {
      const b = e.target.closest("[data-mpt]"); if (!b) return;
      const p = st.points.find((x) => x.id === b.dataset.mpt); if (p) pick(p);
    });
    el.querySelector("#pvzList").onclick = (e) => {
      const c = e.target.closest("[data-city]"); if (c) return openCity(st.cities[+c.dataset.city]);
      const p = e.target.closest("[data-pt]"); if (p) return pick(st.list[+p.dataset.pt]);
      if (e.target.closest("[data-manual]")) return manual();
    };
  }
  const $ = (s) => el.querySelector(s);
  function close() { el.hidden = true; wide(false); }
  const wide = (on) => { const h = el && el.parentElement; if (h) h.classList.toggle("pvzwide", !!on && matchMedia("(min-width:760px)").matches); };
  function hint(t) { $("#pvzHint").innerHTML = t || ""; }

  function showCities() {
    st.step = "cities"; st.city = null;
    $("#pvzTabs").hidden = true; $("#pvzMap").hidden = true; $("#pvzList").hidden = false; wide(false);
    const q = $("#pvzQ"); q.value = ""; q.placeholder = "Ваш город";
    $("#pvzGeo").hidden = !("geolocation" in navigator);
    hint(st.bulky ? "Товар крупногабаритный: показываем только пункты, которые его принимают. Их пока немного — если в вашем городе нет, укажите адрес вручную." : "");
    paint();
  }
  async function openCity(c, here) {
    st.step = "points"; st.city = c; st.here = here || null;
    const q = $("#pvzQ"); q.value = ""; q.placeholder = "Улица или ориентир";
    $("#pvzGeo").hidden = !("geolocation" in navigator) || !!here;
    $("#pvzList").innerHTML = `<p class="pvzempty">Загружаем пункты…</p>`;
    try {
      const all = await loadRegion(c.file);
      st.points = all.filter((p) => p.city === c.city && (!st.bulky || p.m.some((m) => (METHODS[m] || {}).bulky)));
      if (here) st.points.forEach((p) => (p.d = km(here.lat, here.lon, p.lat, p.lon)));
      st.points.sort(here ? (a, b) => a.d - b.d : (a, b) => a.a.localeCompare(b.a, "ru"));
    } catch (e) { st.points = []; }
    hint(`<b>${esc(c.city)}</b> · ${esc(c.region)} <button type="button" class="lnk" id="pvzCh">другой город</button>`);
    $("#pvzCh").onclick = showCities;
    $("#pvzTabs").hidden = !st.points.length;
    st.mapFit = true;
    setView(st.view || "list");
  }
  function paint() {
    const q = norm($("#pvzQ").value), L = $("#pvzList");
    if (st.step === "cities") {
      let cs = st.all || [];
      if (q) { const a = cs.filter((c) => c.k.startsWith(q)), b = cs.filter((c) => !c.k.startsWith(q) && c.k.includes(q)); cs = a.concat(b); }
      st.cities = cs.slice(0, q ? 60 : 14);
      L.innerHTML = (q ? "" : `<p class="pvzsub">Крупные города</p>`) + (st.cities.length ? st.cities.map((c, i) => `<button type="button" class="pvzrow" data-city="${i}"><b>${esc(c.city)}</b><span>${esc(c.region === c.city ? "" : c.region)}</span><i>${c.n} ${plural(c.n)}</i></button>`).join("")
        : `<p class="pvzempty">Не нашли такой город. Проверьте написание или <button type="button" class="lnk" data-manual>укажите адрес вручную</button>.</p>`);
      return;
    }
    const words = q.split(/\s+/).filter(Boolean);
    const ps = words.length ? st.points.filter((p) => words.every((w) => p.k.includes(w))) : st.points;
    if (st.view === "map") return drawMap(ps);
    st.list = ps.slice(0, 150);
    L.innerHTML = st.list.map((p, i) => `<button type="button" class="pvzrow${st.cur === p.id ? " on" : ""}" data-pt="${i}"><b>${esc(p.a || "Адрес уточняется")}</b><span>${typeName(p.t)}${p.kg ? " · до " + String(p.kg).replace(".", ",") + " кг" : ""}</span>${p.d != null && st.here ? `<i>${fmtKm(p.d)}</i>` : ""}</button>`).join("")
      + (ps.length > 150 ? `<p class="pvzempty">Показаны первые 150 — уточните улицу.</p>` : "")
      + (!ps.length ? `<p class="pvzempty">${st.points.length ? "По такому запросу пунктов нет." : "В этом городе нет подходящих пунктов Ozon."} <button type="button" class="lnk" data-manual>Указать адрес вручную</button></p>` : "");
  }
  function setView(v) {
    st.view = v;
    el.querySelectorAll("#pvzTabs [data-v]").forEach((b) => b.classList.toggle("on", b.dataset.v === v));
    $("#pvzList").hidden = v === "map"; $("#pvzMap").hidden = v !== "map";
    wide(v === "map");
    if (v === "map") $("#pvzQ").blur();
    paint();
  }
  let LL = null;
  function loadLeaflet() {
    if (LL) return LL;
    const css = (h) => new Promise((ok) => { const l = document.createElement("link"); l.rel = "stylesheet"; l.href = h; l.onload = ok; l.onerror = ok; document.head.appendChild(l); });
    const js = (h) => new Promise((ok, no) => { const t = document.createElement("script"); t.src = h; t.onload = ok; t.onerror = no; document.head.appendChild(t); });
    LL = Promise.all([css("/vendor/leaflet/leaflet.css"), css("/vendor/leaflet/MarkerCluster.css")])
      .then(() => js("/vendor/leaflet/leaflet.js")).then(() => js("/vendor/leaflet/leaflet.markercluster.js"));
    LL.catch(() => { LL = null; });
    return LL;
  }
  // границы по «ядру» пунктов: редкие точки с ошибочными координатами не должны отдалять карту
  function fit(ps, maxZoom) {
    const pts = ps.filter((p) => p.lat);
    if (!pts.length) return;
    const med = (a) => { const b = a.slice().sort((x, y) => x - y); return b[b.length >> 1]; };
    const mla = med(pts.map((p) => p.lat)), mlo = med(pts.map((p) => p.lon));
    const core = pts.filter((p) => km(mla, mlo, p.lat, p.lon) < 35);
    const use = core.length ? core : pts;
    st.map.fitBounds(window.L.latLngBounds(use.map((p) => [p.lat, p.lon])), { padding: [24, 24], maxZoom });
  }
  async function drawMap(ps) {
    const box = $("#pvzMap");
    try { await loadLeaflet(); } catch (e) { box.innerHTML = `<p class="pvzempty">Карта не загрузилась. Выберите пункт списком.</p>`; return; }
    if (st.view !== "map") return;
    const L = window.L;
    if (!st.map || !box.contains(st.map.getContainer())) {
      box.innerHTML = "";
      const m = document.createElement("div"); m.className = "pvzmapc"; box.appendChild(m);
      st.map = L.map(m, { zoomControl: false, attributionControl: true, tap: true }).setView([st.city.lat, st.city.lon], 12);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>' }).addTo(st.map);
      st.map.attributionControl.setPrefix(false);
      L.control.zoom({ position: "bottomright" }).addTo(st.map);
      st.layer = null; st.me = null;
    }
    setTimeout(() => st.map && st.map.invalidateSize(), 50);
    if (st.layer) st.map.removeLayer(st.layer);
    const icon = (on) => L.divIcon({ className: "pvzpin" + (on ? " on" : ""), html: "<i></i>", iconSize: [26, 26], iconAnchor: [13, 26], popupAnchor: [0, -24] });
    st.layer = L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45, spiderfyOnMaxZoom: true, chunkedLoading: true });
    const ms = ps.filter((p) => p.lat).map((p) => L.marker([p.lat, p.lon], { icon: icon(st.cur === p.id) }).bindPopup(
      `<div class="pvzpop"><b>${esc(p.a || "Адрес уточняется")}</b><span>${typeName(p.t)}${p.kg ? " · до " + String(p.kg).replace(".", ",") + " кг" : ""}${p.d != null && st.here ? " · " + fmtKm(p.d) : ""}</span><button type="button" data-mpt="${esc(p.id)}">Выбрать этот пункт</button></div>`, { closeButton: false, maxWidth: 260, autoPanPadding: [16, 16] }));
    st.layer.addLayers(ms); st.map.addLayer(st.layer);
    if (st.here && !st.me) st.me = L.circleMarker([st.here.lat, st.here.lon], { radius: 7, color: "#fff", weight: 3, fillColor: "#2a7de1", fillOpacity: 1 }).addTo(st.map);
    if (st.mapFit) {
      st.mapFit = false;
      if (st.here) st.map.setView([st.here.lat, st.here.lon], 14);
      else fit(ps, 15);
    } else if (ms.length && ms.length < st.points.length) fit(ps, 16);
    if (!ms.length) hint(`По такому запросу пунктов нет. <button type="button" class="lnk" id="pvzCh2">другой город</button>`), ($("#pvzCh2").onclick = showCities);
  }
  const plural = (n) => (n % 10 === 1 && n % 100 !== 11 ? "пункт" : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20) ? "пункта" : "пунктов");

  function geo() {
    const b = $("#pvzGeo"); b.disabled = true; b.textContent = "Определяем…";
    navigator.geolocation.getCurrentPosition(async (pos) => {
      b.disabled = false; b.textContent = "Рядом со мной";
      const here = { lat: pos.coords.latitude, lon: pos.coords.longitude };
      const c = (st.all || []).map((c) => ({ c, d: km(here.lat, here.lon, c.lat, c.lon) })).sort((a, b) => a.d - b.d)[0];
      if (c) openCity(st.step === "points" && st.city ? st.city : c.c, here);
    }, () => { b.disabled = false; b.textContent = "Рядом со мной"; hint("Не получилось определить место. Выберите город из списка."); }, { timeout: 10000, maximumAge: 600000 });
  }
  function pick(p) {
    const v = { id: p.id, city: st.city.city, region: st.city.region, addr: p.a, type: typeName(p.t) };
    try { localStorage.setItem("shest-pvz", JSON.stringify(v)); } catch (e) {}
    close(); st.onPick(v);
  }
  function manual() {
    const t = prompt("Город, улица и дом пункта выдачи Ozon");
    if (!t || !t.trim()) return;
    close(); st.onPick({ id: null, city: "", addr: t.trim().slice(0, 180), manual: true });
  }

  window.PVZ = {
    saved() { try { const v = JSON.parse(localStorage.getItem("shest-pvz") || "null"); return v && v.id ? v : null; } catch (e) { return null; } },
    async open(host, onPick, opts) {
      if (!el || !host.contains(el)) build(host);
      opts = opts || {};
      if (st && st.map) { try { st.map.remove(); } catch (e) {} }
      st = { step: "cities", onPick, bulky: !!opts.bulky, cur: opts.current && opts.current.id, all: null, view: st ? st.view : "list" };
      el.hidden = false;
      $("#pvzList").innerHTML = `<p class="pvzempty">Загружаем города…</p>`;
      try { st.all = await loadCities(); }
      catch (e) { $("#pvzList").innerHTML = `<p class="pvzempty">Не удалось загрузить список пунктов. <button type="button" class="lnk" data-manual>Указать адрес вручную</button></p>`; return; }
      const cur = opts.current && opts.current.city && st.all.find((c) => c.city === opts.current.city && c.region === opts.current.region);
      if (cur) openCity(cur); else showCities();
      if (matchMedia("(hover:hover)").matches) $("#pvzQ").focus();
    },
  };
})();
