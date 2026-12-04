/* Избранное, сравнение и просмотр фото на весь экран.
   Списки хранятся только в браузере покупателя (localStorage), на сервер не отправляются. */
(function () {
  const LSget = (k) => { try { return JSON.parse(localStorage.getItem(k) || "[]"); } catch (e) { return []; } };
  const LSset = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const HEART = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path class="hf" d="M12 20s-7-4.4-9-9.2C1.8 7.6 4 4.5 7.2 4.5c2 0 3.5 1.1 4.8 2.8 1.3-1.7 2.8-2.8 4.8-2.8 3.2 0 5.4 3.1 4.2 6.3C19 15.6 12 20 12 20z"/></svg>';
  const SCALE = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v16M5 20h14M4 8h16M7 8l-3 6a3 3 0 0 0 6 0zM17 8l-3 6a3 3 0 0 0 6 0z"/></svg>';
  window.ICON_HEART = HEART; window.ICON_SCALE = SCALE;

  /* ---------- избранное и сравнение ---------- */
  const CMP_MAX = 4;
  window.isFav = (id) => LSget("shest-fav").includes(id);
  window.isCmp = (id) => LSget("shest-cmp").includes(id);
  window.favBtn = (id) => `<button class="favb" type="button" data-fav="${esc(id)}" aria-pressed="${isFav(id)}" aria-label="В избранное">${HEART}</button>`;
  function counts() {
    const f = LSget("shest-fav").length, c = LSget("shest-cmp").length;
    const a = document.getElementById("favCount"), b = document.getElementById("cmpCount");
    if (a) { a.hidden = !f; a.textContent = f; }
    if (b) { b.hidden = !c; b.textContent = c; }
  }
  window.toggleFav = function (id) {
    let l = LSget("shest-fav");
    const on = !l.includes(id);
    l = on ? [id, ...l].slice(0, 100) : l.filter((x) => x !== id);
    LSset("shest-fav", l); counts(); syncButtons();
    toast(on ? "Добавлено в избранное" : "Убрано из избранного");
    return on;
  };
  window.toggleCmp = function (id) {
    let l = LSget("shest-cmp");
    const on = !l.includes(id);
    if (on && l.length >= CMP_MAX) { toast("В сравнении уже " + CMP_MAX + " товара — уберите один"); openCompare(); return false; }
    l = on ? [...l, id] : l.filter((x) => x !== id);
    LSset("shest-cmp", l); counts(); syncButtons();
    toast(on ? "Добавлено в сравнение" : "Убрано из сравнения");
    return on;
  };
  function syncButtons() {
    document.querySelectorAll("[data-fav]").forEach((b) => b.setAttribute("aria-pressed", isFav(b.dataset.fav)));
    document.querySelectorAll("[data-cmp]").forEach((b) => {
      b.setAttribute("aria-pressed", isCmp(b.dataset.cmp));
      const t = b.querySelector(".t"); if (t) t.textContent = isCmp(b.dataset.cmp) ? "В сравнении" : "Сравнить";
    });
    document.querySelectorAll(".toolbtn[data-fav] .t").forEach((t) => { t.textContent = isFav(t.closest("[data-fav]").dataset.fav) ? "В избранном" : "В избранное"; });
  }
  window.syncFavCmp = syncButtons;
  document.addEventListener("click", (e) => {
    const f = e.target.closest("[data-fav]");
    if (f) { e.preventDefault(); e.stopPropagation(); toggleFav(f.dataset.fav); return; }
    const c = e.target.closest("[data-cmp]");
    if (c) { e.preventDefault(); toggleCmp(c.dataset.cmp); }
  }, true);

  /* ---------- окно избранного / сравнения ---------- */
  const sheet = document.createElement("div");
  sheet.className = "pd sheet"; sheet.hidden = true; sheet.setAttribute("role", "dialog"); sheet.setAttribute("aria-modal", "true");
  sheet.innerHTML = '<div class="bg"></div><div class="box"></div>';
  document.body.appendChild(sheet);
  const box = sheet.querySelector(".box");
  function closeSheet() { sheet.hidden = true; document.body.style.overflow = ""; }
  sheet.querySelector(".bg").onclick = closeSheet;
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !sheet.hidden) closeSheet(); });
  const prodBy = (id) => (typeof P !== "undefined" ? P : []).find((p) => p.id === id);
  function miniGrid(ids) {
    return `<div class="grid">${ids.map((id) => { const p = prodBy(id); if (!p) return ""; return `<article class="card"><a class="open photo" href="${pUrl(p.id)}">${imgTag(p)}</a>${favBtn(p.id)}<div class="body"><h3 class="name"><a class="open" href="${pUrl(p.id)}">${esc(p.name)}</a></h3><div class="buy"><span class="price">${rub(p.price)} <small>₽</small></span><button class="add${cart[p.sku] ? " done" : ""}" data-sku="${esc(p.sku)}" aria-label="В корзину">＋</button></div></div></article>`; }).join("")}</div>`;
  }
  function openFav() {
    const ids = LSget("shest-fav").filter(prodBy);
    box.innerHTML = `<button class="x" data-close aria-label="Закрыть">×</button><div><h2>Избранное</h2>
      ${ids.length ? miniGrid(ids) : '<p class="note">Пока пусто. Нажмите на сердечко у товара, чтобы сохранить его здесь. Список хранится только в этом браузере.</p>'}</div>`;
    sheet.hidden = false; document.body.style.overflow = "hidden";
  }
  async function openCompare() {
    const ids = LSget("shest-cmp").filter(prodBy);
    sheet.hidden = false; document.body.style.overflow = "hidden";
    if (!ids.length) {
      box.innerHTML = `<button class="x" data-close aria-label="Закрыть">×</button><div><h2>Сравнение</h2><p class="note">Добавьте товары кнопкой «Сравнить» на странице товара — до ${CMP_MAX} штук. Удобно сравнивать пушки, генераторы и стабилизаторы по характеристикам.</p></div>`;
      return;
    }
    box.innerHTML = `<button class="x" data-close aria-label="Закрыть">×</button><div><h2>Сравнение</h2><p class="note">Загружаем характеристики…</p></div>`;
    const full = await Promise.all(ids.map((id) => LocalDB.product(id).catch(() => null)));
    const items = ids.map((id, i) => Object.assign({}, prodBy(id), full[i] || {}));
    const keys = [];
    items.forEach((p) => Object.keys(p.specs || {}).forEach((k) => { if (!keys.includes(k)) keys.push(k); }));
    let onlyDiff = false;
    const draw = () => {
      const rows = keys.map((k) => { const vals = items.map((p) => (p.specs || {})[k] || "—"); const diff = new Set(vals).size > 1; return { k, vals, diff }; }).filter((r) => !onlyDiff || r.diff);
      box.innerHTML = `<button class="x" data-close aria-label="Закрыть">×</button><div><h2>Сравнение</h2>
        <div class="cmptools">${keys.length ? `<label><input type="checkbox" id="cmpDiff" ${onlyDiff ? "checked" : ""}> только различия</label>` : ""}<span>Отличающиеся строки подсвечены</span></div>
        <div class="cmpwrap"><table class="cmp"><tbody>
        <tr><th></th>${items.map((p) => `<td class="hd"><a href="${pUrl(p.id)}">${p.img ? `<img src="${esc(p.img)}" alt="">` : ""}${esc(p.name)}</a><br><button class="rm" data-cmp="${esc(p.id)}">убрать</button></td>`).join("")}</tr>
        <tr><th>Цена</th>${items.map((p) => `<td><b class="num">${rub(p.price)} ₽</b><br><button class="ghostbtn" type="button" data-addsku="${esc(p.sku)}" style="margin-top:6px;padding:6px 12px">${cart[p.sku] ? "✓ В корзине" : "В корзину"}</button></td>`).join("")}</tr>
        ${rows.map((r) => `<tr class="${r.diff ? "diff" : ""}"><th>${esc(r.k)}</th>${r.vals.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("")}
        </tbody></table></div></div>`;
      const d = document.getElementById("cmpDiff"); if (d) d.onchange = () => { onlyDiff = d.checked; draw(); };
    };
    draw();
  }
  window.openFav = openFav; window.openCompare = openCompare;
  box.addEventListener("click", (e) => {
    if (e.target.closest("[data-close]")) { closeSheet(); return; }
    const a = e.target.closest(".add[data-sku]");
    if (a) { addToCart(a.dataset.sku); a.classList.add("done"); return; }
    const a2 = e.target.closest("[data-addsku]");
    if (a2) { addToCart(a2.dataset.addsku); a2.textContent = "✓ В корзине"; return; }
    if (e.target.closest(".rm")) setTimeout(openCompare, 0);
    if (e.target.closest(".favb")) setTimeout(openFav, 0);
  });
  const of = document.getElementById("openFav"), oc = document.getElementById("openCmp");
  if (of) of.onclick = openFav;
  if (oc) oc.onclick = openCompare;
  counts();
  window.addEventListener("storage", () => { counts(); syncButtons(); });

  /* ---------- фото на весь экран ---------- */
  const lb = document.createElement("div");
  lb.className = "lb"; lb.hidden = true; lb.setAttribute("role", "dialog"); lb.setAttribute("aria-modal", "true");
  lb.innerHTML = '<div class="bar"><span class="cnt"></span><button class="x" aria-label="Закрыть">×</button></div><div class="stage"><img alt=""></div><button class="nav prev" aria-label="Предыдущее">‹</button><button class="nav next" aria-label="Следующее">›</button><div></div>';
  document.body.appendChild(lb);
  let L = [], K = 0;
  const img = lb.querySelector("img");
  function show() { img.src = L[K]; lb.querySelector(".cnt").textContent = L.length > 1 ? (K + 1) + " / " + L.length : ""; lb.querySelectorAll(".nav").forEach((n) => (n.hidden = L.length < 2)); }
  window.openLightbox = function (list, k) { L = list; K = k || 0; show(); lb.hidden = false; document.body.style.overflow = "hidden"; };
  function closeLb() { lb.hidden = true; document.body.style.overflow = ""; }
  const step = (d) => { K = (K + d + L.length) % L.length; show(); };
  lb.querySelector(".x").onclick = closeLb;
  lb.querySelector(".prev").onclick = () => step(-1);
  lb.querySelector(".next").onclick = () => step(1);
  lb.querySelector(".stage").addEventListener("click", (e) => { if (e.target === e.currentTarget) closeLb(); });
  document.addEventListener("keydown", (e) => { if (lb.hidden) return; if (e.key === "Escape") closeLb(); if (e.key === "ArrowLeft") step(-1); if (e.key === "ArrowRight") step(1); });
  let x0 = null;
  lb.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; }, { passive: true });
  lb.addEventListener("touchend", (e) => { if (x0 === null) return; const dx = e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 50) step(dx < 0 ? 1 : -1); x0 = null; });
})();
