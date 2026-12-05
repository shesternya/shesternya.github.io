/* Страница товара /p/{id}.html: галерея, покупка, «в 1 клик», характеристики, отзывы, рекомендации.
   Работает поверх общего кода витрины (index.html): корзина, чат, отзывы, избранное. */
(function () {
  if (!document.body.classList.contains("pmode")) return;
  const pp = document.getElementById("pp");
  const pid = document.body.dataset.pid || (location.pathname.match(/^\/p\/([\w.-]+)\.html$/) || [])[1];
  const LSget = (k) => { try { return JSON.parse(localStorage.getItem(k) || "[]"); } catch (e) { return []; } };
  const LSset = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const mobile = () => matchMedia("(max-width:760px)").matches;
  const CHEV = '<svg class="chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M6 9l6 6 6-6"/></svg>';
  const ARROWS = (id) => `<div class="arrows" data-for="${id}"><button type="button" data-d="-1" aria-label="Назад"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M19 12H5M11 6l-6 6 6 6"/></svg></button><button type="button" data-d="1" aria-label="Вперёд"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button></div>`;

  function notFound(product) {
    document.title = (product ? "Товар не найден" : "Страница не найдена") + " — ТОРК";
    pp.innerHTML = `<div class="wrap" style="padding-block:60px;text-align:center"><h1>${product ? "Товар не найден или снят с продажи" : "Страница не найдена"}</h1>
      <p class="note">Посмотрите похожие товары в каталоге или напишите нам — поможем подобрать.</p>
      <p style="margin-top:20px"><a class="bigbtn a" style="display:inline-flex;width:auto" href="/#catalog">Перейти в каталог</a></p></div>`;
  }
  if (!pid) { notFound(false); return; }

  track("product", { id: pid });
  LSset("shest-viewed", [pid, ...LSget("shest-viewed").filter((x) => x !== pid)].slice(0, 20));

  let full = null, revs = null, k = 0, loadedFull = false, triedFull = false;
  const base = () => P.find((x) => x.id === pid);
  const item = () => Object.assign({}, full || {}, base() || {}, full ? { desc: full.desc, imgs: full.imgs, specs: full.specs } : {});

  /* ---------- данные ---------- */
  async function loadFull() {
    if (triedFull) return; triedFull = true;
    try { full = await LocalDB.product(pid); } catch (e) { full = null; }
    loadedFull = true; draw();
    if (LocalDB.api) LocalDB.api("GET", "/reviews?sku=" + encodeURIComponent((full || base() || {}).sku || "")).then((r) => { revs = r.docs || []; draw(); }).catch(() => { revs = []; draw(); });
    else { revs = []; }
  }
  window.onCatalog = () => { if (!triedFull) loadFull(); else draw(); };
  setTimeout(() => { if (!triedFull) loadFull(); }, 2500);

  /* ---------- помощники ---------- */
  const catN = (id) => (CATS.find((c) => c.id === id) || {}).name || "";
  const KEY = [/^(Номинальная |Максимальная |Тепловая )?мощность/i, /напряжение/i, /площадь/i, /производительн|расход воздуха/i, /сварочн.*ток|ток/i, /объ[её]м/i, /вес/i, /гарантия/i];
  function keySpecs(specs) {
    const out = [], ks = Object.keys(specs || {});
    KEY.forEach((re) => { const f = ks.find((x) => re.test(x) && !out.includes(x)); if (f) out.push(f); });
    ks.forEach((x) => { if (out.length < 6 && !out.includes(x)) out.push(x); });
    return out.slice(0, 6);
  }
  function shortDesc(t) {
    if (!t) return "";
    if (t.length <= 320) return t;
    const cut = t.slice(0, 320), i = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("! "));
    return (i > 120 ? cut.slice(0, i + 1) : cut.replace(/\s+\S*$/, "") + "…");
  }
  function mini(p) {
    return `<article class="mini"><a class="ph" href="${pUrl(p.id)}" aria-label="${esc(p.name)}">${imgTag(p)}</a>${favBtn(p.id)}
      <div class="tx"><a class="nm" href="${pUrl(p.id)}" style="color:inherit;text-decoration:none">${esc(p.name)}</a>${p.reviews ? `<span class="rate"><span class="stars">★</span> ${String(p.rating).replace(".", ",")}</span>` : ""}<span class="pr">${rub(p.price)} ₽</span></div></article>`;
  }
  function similar(p) {
    const pool = P.filter((x) => x.id !== p.id && (p.sub ? x.sub === p.sub : x.cat === p.cat));
    const sc = (x) => Math.abs(Math.log((x.price || 1) / (p.price || 1))) + (p.kw && x.kw ? Math.abs(x.kw - p.kw) / Math.max(p.kw, x.kw) : 0.3);
    return pool.sort((a, b) => sc(a) - sc(b)).slice(0, 12);
  }
  const WITH = [
    [/сварочн|инвертор|полуавтомат/i, /электрод|маска|краги|перчат|проволок/i],
    [/генератор|электростанц/i, /стабилизатор|масло|удлинит/i],
    [/пушк|тепловентил|обогрев|конвектор|радиатор|завес/i, /стабилизатор|удлинит|термостат/i],
    [/дрель|шуруповерт|шуруповёрт|перфоратор|гайковерт/i, /свер|бур|бит[аы ]|аккумулятор|зарядн/i],
    [/ушм|болгарк|углошлиф/i, /диск|круг/i],
    [/насос|станци/i, /шланг|реле|гидроаккум|фильтр/i],
    [/триммер|косилк|бензопил|пила/i, /леска|масло|цеп|шина/i],
    [/компрессор/i, /пистолет|шланг|краскопульт/i],
    [/стабилизатор/i, /удлинит|сетев/i]];
  function withThis(p) {
    const rule = WITH.find(([a]) => a.test(p.name));
    if (!rule) return [];
    return P.filter((x) => x.id !== p.id && x.sub !== p.sub && rule[1].test(x.name)).slice(0, 12);
  }
  function rail(id, title, list) {
    if (!list.length) return "";
    return `<section class="psec"><div class="band-h"><h2 style="font-family:var(--display);font-weight:700;font-size:clamp(20px,2.4vw,26px);margin:0">${title}</h2>${ARROWS(id)}</div><div class="rail prail" id="${id}">${list.map(mini).join("")}</div></section>`;
  }
  function details(id, title, inner, openDefault) {
    return `<details class="psec" id="${id}" ${openDefault ? "open" : ""}><summary><h2>${title}</h2>${CHEV}</summary><div class="pbody">${inner}</div></details>`;
  }
  function reviewsBlock(p) {
    const list = revs || [];
    const n = list.length, avg = n ? list.reduce((a, r) => a + r.rating, 0) / n : 0;
    const cnt = [5, 4, 3, 2, 1].map((s) => [s, list.filter((r) => r.rating === s).length]);
    const head = n ? `<div class="rsum"><div><div class="big">${avg.toFixed(1).replace(".", ",")}</div><span class="stars">${starsTxt(avg)}</span><div class="note" style="margin:4px 0 0">${n} ${plural(n, ["отзыв", "отзыва", "отзывов"])}</div></div>
      <div class="rbars">${cnt.map(([s, c]) => `<div><span>${s}★</span><i><b style="width:${n ? c / n * 100 : 0}%"></b></i><span>${c}</span></div>`).join("")}</div></div>` : `<p class="note">Отзывов пока нет. Купили этот товар? Расскажите, как он в работе — это поможет другим покупателям.</p>`;
    return head + `<button class="ghostbtn" type="button" data-pp="review" style="margin-bottom:16px">Оставить отзыв</button>` + (n ? `<div class="revlist" style="display:flex;flex-direction:column;gap:12px;max-width:860px">${list.map((r) => revHTML(r, false)).join("")}</div>` : "");
  }

  /* ---------- отрисовка ---------- */
  let drawn = false;
  function draw() {
    const b = base();
    if (!b && !full) { if (loadedFull && P.length) notFound(true); return; }
    const p = item();
    if (!p.name) return;
    const imgs = (p.imgs && p.imgs.length ? p.imgs : (p.img ? [p.img] : []));
    if (k >= imgs.length) k = 0;
    const specs = p.specs || {}, keys = keySpecs(specs), inCart = !!cart[p.sku];
    const first = !drawn;
    const openSt = {};
    pp.querySelectorAll("details.psec").forEach((d) => (openSt[d.id] = d.open));
    const isOpen = (id, def) => (id in openSt ? openSt[id] : def);
    document.title = `${p.name} — купить, цена ${rub(p.price)} ₽ | ТОРК`;
    const buyBtn = (cls) => inCart ? `<button class="bigbtn in ${cls}" type="button" data-pp="cart">✓ В корзине · оформить</button>` : `<button class="bigbtn a ${cls}" type="button" data-pp="add">В корзину</button>`;
    const viewed = LSget("shest-viewed").filter((x) => x !== p.id).map((x) => P.find((y) => y.id === x)).filter(Boolean).slice(0, 12);
    pp.innerHTML = `<div class="wrap">
      <nav class="bc" aria-label="Путь"><a href="/">Главная</a><span class="sep">→</span><a href="/#c=${esc(p.cat)}">${esc(catN(p.cat))}</a>${p.grp ? `<span class="sep">→</span><a href="/#c=${esc(p.cat)}">${esc(p.grp)}</a>` : ""}${p.subName ? `<span class="sep">→</span><a href="/#c=${esc(p.cat)}" data-sub="${esc(p.sub)}">${esc(p.subName)}</a>` : ""}</nav>
      <h1>${esc(p.name)}</h1>
      ${p.reviews ? `<a class="rate" href="#reviews" data-pp="toRev" style="text-decoration:none"><span class="stars">${starsTxt(p.rating)}</span> ${String(p.rating).replace(".", ",")} · ${p.reviews} ${plural(p.reviews, ["отзыв", "отзыва", "отзывов"])}</a>` : ""}
      <div class="pp-top">
        <div class="gal">
          <button class="main" type="button" data-pp="zoom" aria-label="Увеличить фото">${imgs[k] ? `<img src="${esc(imgs[k])}" alt="${esc(p.name)}">` : PH}</button>
          ${imgs.length > 1 ? `<div class="thumbs">${imgs.map((u, i) => `<button type="button" data-th="${i}" aria-pressed="${i === k}" aria-label="Фото ${i + 1}"><img src="${esc(u)}" alt="" loading="lazy"></button>`).join("")}</div>` : ""}
          <div class="track" id="ppTrack">${imgs.map((u, i) => `<button type="button" data-zoom="${i}" aria-label="Фото ${i + 1}"><img src="${esc(u)}" alt="${i ? "" : esc(p.name)}" ${i ? 'loading="lazy"' : ""}></button>`).join("") || `<button type="button">${PH}</button>`}</div>
          ${imgs.length > 1 ? `<div class="dots" id="ppDots">${imgs.map((_, i) => `<i class="${i === 0 ? "on" : ""}"></i>`).join("")}</div>` : ""}
        </div>
        <div class="info">
          <dl class="meta"><dt>Артикул</dt><dd class="num">${esc(p.sku)}</dd>${p.brand ? `<dt>Бренд</dt><dd>${esc(p.brand)}</dd>` : ""}
            ${keys.map((x) => `<dt>${esc(x)}</dt><dd>${esc(specs[x])}</dd>`).join("")}</dl>
          ${Object.keys(specs).length > keys.length ? `<button class="linkbtn" type="button" data-pp="toSpecs">Все характеристики ↓</button>` : ""}
          ${p.desc ? `<p class="short">${esc(shortDesc(p.desc))}</p>${p.desc.length > 320 ? `<button class="linkbtn" type="button" data-pp="toDesc">Полное описание ↓</button>` : ""}` : (loadedFull ? "" : `<p class="note">Загружаем описание…</p>`)}
          <div class="tools">
            <button class="toolbtn" type="button" data-fav="${esc(p.id)}" aria-pressed="${isFav(p.id)}">${ICON_HEART}<span class="t">${isFav(p.id) ? "В избранном" : "В избранное"}</span></button>
            <button class="toolbtn" type="button" data-cmp="${esc(p.id)}" aria-pressed="${isCmp(p.id)}">${ICON_SCALE}<span class="t">${isCmp(p.id) ? "В сравнении" : "Сравнить"}</span></button>
            <button class="toolbtn" type="button" data-pp="share"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/></svg><span>Поделиться</span></button>
          </div>
        </div>
        <aside class="pbuy" aria-label="Покупка">
          <div>${p.oldPrice > p.price ? `<div class="old">${rub(p.oldPrice)} ₽</div>` : ""}<div class="pr">${rub(p.price)} <small>₽</small></div></div>
          ${buyBtn("")}
          <button class="bigbtn b" type="button" data-pp="quick">Купить в 1 клик</button>
          <button class="ask" type="button" data-pp="cheaper">Нашли дешевле? Напишите нам →</button>
          <div class="lines">
            <span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M3 7h11v9H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="18" r="1.8"/><circle cx="17" cy="18" r="1.8"/></svg>Доставка по всей России в пункт выдачи</span>
            <span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/></svg>Гарантия производителя${specs["Гарантия"] ? " — " + esc(specs["Гарантия"]) : ""}</span>
            <span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/></svg><button class="ask" type="button" data-pp="ask" style="font-weight:500">Задать вопрос о товаре</button></span>
          </div>
          <p class="note" style="margin:0;font-size:12px">Цена рекомендована производителем.</p>
        </aside>
      </div>
      ${p.desc ? details("desc", "Описание", `<div class="text">${esc(p.desc)}</div>`, isOpen("desc", !mobile())) : ""}
      ${Object.keys(specs).length ? details("specs", "Характеристики", `<dl class="specs">${Object.entries(specs).map(([a, v]) => `<div><dt>${esc(a)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`, isOpen("specs", !mobile())) : ""}
      ${details("reviews", "Отзывы" + ((revs || []).length ? " · " + revs.length : ""), revs === null ? `<p class="note">Загружаем отзывы…</p>` : reviewsBlock(p), isOpen("reviews", true))}
      ${rail("rSim", "Похожие товары", similar(p))}
      ${rail("rWith", "С этим покупают", withThis(p))}
      ${rail("rSeen", "Вы смотрели", viewed)}
    </div>
    <div class="mbar"><span class="pr">${rub(p.price)} ₽</span>${buyBtn("")}</div>`;
    drawn = true;
    if (window.railArrows) railArrows();
    const tr = document.getElementById("ppTrack"), dots = document.getElementById("ppDots");
    if (tr && dots) tr.addEventListener("scroll", () => { const i = Math.round(tr.scrollLeft / tr.clientWidth); dots.querySelectorAll("i").forEach((d, j) => d.classList.toggle("on", j === i)); }, { passive: true });
    if (first && location.hash === "#reviews") document.getElementById("reviews").scrollIntoView();
  }
  function goSec(id) { const d = document.getElementById(id); if (!d) return; d.open = true; d.scrollIntoView({ behavior: "smooth", block: "start" }); }

  pp.addEventListener("click", async (e) => {
    const th = e.target.closest("[data-th]");
    if (th) { k = +th.dataset.th; draw(); return; }
    const z = e.target.closest("[data-zoom]");
    const p = item(), imgs = p.imgs && p.imgs.length ? p.imgs : (p.img ? [p.img] : []);
    if (z) { if (imgs.length) openLightbox(imgs.map((u) => new URL(u, location.origin).href), +z.dataset.zoom); return; }
    const sb = e.target.closest("[data-sub]");
    if (sb) { e.preventDefault(); location.href = "/#c=" + p.cat; return; }
    const a = e.target.closest("[data-pp]");
    if (!a) return;
    const act = a.dataset.pp;
    if (act === "zoom" && imgs.length) openLightbox(imgs.map((u) => new URL(u, location.origin).href), k);
    if (act === "add") { addToCart(p.sku); draw(); }
    if (act === "cart") { const oc = document.getElementById("openCart"); if (oc) oc.click(); }
    if (act === "quick") quick(p);
    if (act === "cheaper") openChatPanel("cheaper", `Нашёл дешевле: ${p.name} (арт. ${p.sku}). Ссылка на предложение: `);
    if (act === "ask") openChatPanel("product", `Вопрос по товару: ${p.name} (арт. ${p.sku})\n`);
    if (act === "toSpecs") goSec("specs");
    if (act === "toDesc") goSec("desc");
    if (act === "toRev") { e.preventDefault(); goSec("reviews"); }
    if (act === "review") location.hash = "review";
    if (act === "share") {
      const url = location.origin + "/p/" + encodeURIComponent(p.id) + ".html";
      try { if (navigator.share) await navigator.share({ title: p.name, url }); else { await navigator.clipboard.writeText(url); toast("Ссылка скопирована"); } } catch (x) {}
    }
  });

  /* ---------- купить в 1 клик ---------- */
  const qk = document.createElement("div");
  qk.className = "pd rf"; qk.hidden = true; qk.setAttribute("role", "dialog"); qk.setAttribute("aria-modal", "true");
  qk.innerHTML = '<div class="bg"></div><div class="box"></div>';
  document.body.appendChild(qk);
  const qbox = qk.querySelector(".box");
  const qclose = () => { qk.hidden = true; document.body.style.overflow = ""; };
  qk.querySelector(".bg").onclick = qclose;
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !qk.hidden) qclose(); });
  function quick(p, msg, done) {
    qk.hidden = false; document.body.style.overflow = "hidden";
    if (done) { qbox.innerHTML = `<button class="x" data-q="x" aria-label="Закрыть">×</button><div><h2>Заказ принят</h2><div class="ok">Номер заказа <b class="num">${esc(done)}</b>. Мы перезвоним в рабочее время, уточним пункт выдачи и доставку.<br><small>Статус заказа — внизу сайта, «Мой заказ».</small></div></div>`; if (window.rememberOrder) rememberOrder(done); return; }
    if (!LocalDB.api) { qbox.innerHTML = `<button class="x" data-q="x" aria-label="Закрыть">×</button><div><h2>Купить в 1 клик</h2><p>Заказ в 1 клик работает, когда сайт подключён к серверу. Позвоните нам: <a href="tel:+79610522016">+7 961 052-20-16</a>.</p></div>`; return; }
    qbox.innerHTML = `<button class="x" data-q="x" aria-label="Закрыть">×</button><div><h2>Купить в 1 клик</h2>
      <p class="note" style="margin:0 0 14px">${esc(p.name)} — <b class="num">${rub(p.price)} ₽</b>. Оставьте имя и телефон: перезвоним, уточним пункт выдачи и оформим заказ.</p>
      <form id="qkF"><label class="f">Имя<input id="qkN" required autocomplete="name" maxlength="80"></label>
      <label class="f">Телефон<input id="qkP" type="tel" inputmode="tel" required autocomplete="tel" placeholder="+7 900 000-00-00"></label>
      <label class="cb"><input type="checkbox" id="qkC"> <span>Согласен на обработку персональных данных по <a href="/privacy.html" target="_blank">политике</a> и с условиями <a href="/oferta.html" target="_blank">оферты</a></span></label>
      ${msg ? `<div class="err">${esc(msg)}</div>` : ""}<button class="buybtn" type="submit">Жду звонка</button></form></div>`;
    setTimeout(() => { const f = document.getElementById("qkN"); if (f) f.focus(); }, 30);
  }
  qbox.addEventListener("click", (e) => { if (e.target.closest('[data-q="x"]')) qclose(); });
  qbox.addEventListener("submit", async (e) => {
    e.preventDefault(); const p = item();
    const name = document.getElementById("qkN").value.trim(), phone = document.getElementById("qkP").value.trim();
    if (!document.getElementById("qkC").checked) { quick(p, "Отметьте согласие, чтобы отправить заказ"); document.getElementById("qkN").value = name; document.getElementById("qkP").value = phone; return; }
    const btn = e.target.querySelector("button[type=submit]"); btn.disabled = true;
    try {
      const r = await LocalDB.api("POST", "/order", { items: [{ sku: p.sku, qty: 1 }], customer: { name, phone, pvz: "" }, consent: true, quick: true });
      track("checkout"); quick(p, "", r.id);
    } catch (x) { quick(p, x.message || "Не получилось, попробуйте ещё раз"); document.getElementById("qkN").value = name; document.getElementById("qkP").value = phone; }
  });

  if (P.length) loadFull();
})();
