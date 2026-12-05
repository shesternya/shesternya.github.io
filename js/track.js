/* «Мой заказ»: статус заказа по номеру и телефону, без регистрации.
   Номера заказов с этого устройства помним (без телефона), чтобы не вводить заново. */
(function () {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const rub = (n) => Math.round(+n || 0).toLocaleString("ru-RU");
  const KEY = "shest-orders";
  const mine = () => { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; } };
  const remember = (id) => { try { const l = [id].concat(mine().filter((x) => x !== id)).slice(0, 10); localStorage.setItem(KEY, JSON.stringify(l)); } catch (e) {} };
  let el, box, phoneMem = "";

  const css = `.tk .box{grid-template-columns:minmax(0,1fr);max-width:560px;align-content:start}
.tk form{display:flex;flex-direction:column;gap:14px}
.tk .mine{display:flex;flex-wrap:wrap;gap:6px;margin:-4px 0 4px}.tk .mine button{font:500 13px var(--mono,monospace);border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:8px;padding:6px 9px;cursor:pointer}
.tk .st{display:flex;align-items:baseline;justify-content:space-between;gap:10px;flex-wrap:wrap}.tk .st b{font-family:var(--display);font-size:22px}.tk .st span{color:var(--muted);font-size:13px}
.tk .steps{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;margin:6px 0 2px}.tk .steps i{height:6px;border-radius:3px;background:var(--line)}.tk .steps i.on{background:var(--accent)}
.tk .stl{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;font-size:11px;color:var(--muted);line-height:1.2}.tk .stl span.on{color:var(--ink);font-weight:600}
.tk .note2{background:var(--bg);border-radius:10px;padding:12px 14px;font-size:14px;line-height:1.45}
.tk .bad2{background:#fdecea;color:#8a2a1e}
.tk .lines{display:flex;flex-direction:column;gap:8px;font-size:14px}.tk .lines div{display:flex;justify-content:space-between;gap:12px}.tk .lines b{font-family:var(--mono,monospace);white-space:nowrap;font-weight:500}
.tk .sum{border-top:1px dashed var(--line);padding-top:8px;font-weight:600}
.tk .kv2{font-size:14px;color:var(--muted);line-height:1.5}.tk .kv2 b{color:var(--ink);font-weight:500}
.tk .acts{display:flex;flex-wrap:wrap;gap:8px}.tk .acts button,.tk .acts a{font:inherit;font-size:14px;font-weight:600;border:1px solid var(--line);background:none;color:var(--ink);border-radius:10px;padding:10px 14px;cursor:pointer;text-decoration:none}
@media (max-width:520px){.tk .stl{font-size:10px}.tk input{font-size:16px}}`;

  function build() {
    const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
    el = document.createElement("div");
    el.className = "pd rf tk"; el.hidden = true; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true");
    el.innerHTML = `<div class="bg"></div><div class="box"></div>`;
    document.body.appendChild(el);
    box = el.querySelector(".box");
    el.querySelector(".bg").onclick = close;
    el.addEventListener("click", (e) => {
      if (e.target.closest(".tkx")) close();
      const m = e.target.closest("[data-mo]"); if (m) { el.querySelector("#tkO").value = m.dataset.mo; el.querySelector("#tkP").focus(); }
      if (e.target.closest("#tkAgain")) form();
      if (e.target.closest("#tkRev") && window.openReview) { const id = e.target.closest("#tkRev").dataset.id; close(); window.openReview(id); }
      if (e.target.closest("#tkChat")) { close(); const b = document.getElementById("openChat"); if (b) b.click(); }
    });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !el.hidden) close(); });
  }
  function close() { el.hidden = true; document.body.style.overflow = ""; if (/^#track/.test(location.hash)) history.replaceState(null, "", location.pathname + location.search); }
  const head = `<button class="x tkx" aria-label="Закрыть">×</button><div style="display:flex;flex-direction:column;gap:14px"><h2>Мой заказ</h2>`;

  function form(id, err) {
    const ms = mine();
    box.innerHTML = head + `<p class="note" style="margin:0">Укажите номер заказа и телефон, который вводили при оформлении. Регистрация не нужна.</p>
      ${ms.length ? `<div class="mine">${ms.map((x) => `<button type="button" data-mo="${esc(x)}">${esc(x)}</button>`).join("")}</div>` : ""}
      <form id="tkF" novalidate><label class="f">Номер заказа<input id="tkO" value="${esc(id || ms[0] || "")}" placeholder="например S261205-1A2B" autocomplete="off" autocapitalize="characters" required></label>
      <label class="f">Телефон<input id="tkP" type="tel" value="${esc(phoneMem)}" placeholder="+7 900 000-00-00" autocomplete="tel" required></label>
      ${err ? `<div class="note2 bad2">${esc(err)}</div>` : ""}
      <button class="btn" type="submit" style="padding:13px">Показать заказ</button></form></div>`;
    el.querySelector("#tkF").onsubmit = (e) => { e.preventDefault(); find(el.querySelector("#tkO").value, el.querySelector("#tkP").value); };
    if (matchMedia("(hover:hover)").matches) el.querySelector(id ? "#tkP" : "#tkO").focus();
  }

  async function find(id, phone) {
    id = String(id || "").trim().toUpperCase().replace(/\s+/g, "");
    if (!/^S\d{6}-[A-Z0-9]{4}$/.test(id)) return form(id, "Номер заказа выглядит так: S261205-1A2B");
    if (String(phone || "").replace(/\D/g, "").length < 10) return form(id, "Укажите телефон полностью");
    phoneMem = phone;
    box.innerHTML = head + `<p class="note">Ищем заказ…</p></div>`;
    let r;
    try { r = await LocalDB.api("POST", "/order/track", { order: id, phone }); }
    catch (e) { return form(id, (e && e.message) || "Не удалось получить статус, попробуйте ещё раз"); }
    remember(id);
    show(r);
  }

  function show(r) {
    const d = r.createdAt ? new Date(r.createdAt).toLocaleDateString("ru-RU", { day: "numeric", month: "long" }) : "";
    const steps = r.steps || [];
    const ship = r.shipping == null ? "" : `<div><span>Доставка</span><b>${r.shipping ? rub(r.shipping) + " ₽" : "бесплатно"}</b></div>`;
    box.innerHTML = head + `
      <div class="st"><b>${esc(r.statusText)}</b><span>№ ${esc(r.id)}${d ? " · от " + esc(d) : ""}</span></div>
      ${r.step >= 0 ? `<div><div class="steps">${steps.map((_, i) => `<i class="${i <= r.step ? "on" : ""}"></i>`).join("")}</div>
        <div class="stl">${steps.map((s, i) => `<span class="${i === r.step ? "on" : ""}">${esc(s)}</span>`).join("")}</div></div>` : ""}
      ${r.note ? `<div class="note2">${esc(r.note)}</div>` : ""}
      <div class="lines">${(r.items || []).map((i) => `<div><span>${esc(i.name)}${i.qty > 1 ? " × " + i.qty : ""}</span><b>${rub(i.price * i.qty)} ₽</b></div>`).join("")}
        ${r.discount ? `<div><span>Скидка</span><b>−${rub(r.discount)} ₽</b></div>` : ""}${ship}
        <div class="sum"><span>Итого</span><b>${rub(r.total)} ₽</b></div></div>
      <div class="kv2">${r.pvz ? `Пункт выдачи Ozon: <b>${esc(r.pvz)}</b><br>` : ""}${r.posting ? `Номер отправления: <b>${esc(r.posting)}</b><br>` : ""}${r.days && r.step < 3 && r.step >= 0 ? `Обычно доставка занимает около ${r.days} дн.` : ""}</div>
      <div class="acts">${r.canReview ? `<button type="button" id="tkRev" data-id="${esc(r.id)}">Оставить отзыв</button>` : ""}
        <button type="button" id="tkChat">Вопрос по заказу</button><button type="button" id="tkAgain">Другой заказ</button></div></div>`;
  }

  window.openTrack = function (id, phone) {
    if (!el) build();
    if (!window.LocalDB || !LocalDB.api) return;
    el.hidden = false; document.body.style.overflow = "hidden";
    if (phone) phoneMem = phone;
    if (id && phoneMem) find(id, phoneMem); else form(id);
  };
  window.rememberOrder = remember;
  const fromHash = () => { const m = location.hash.match(/^#track(?:=([A-Za-z0-9-]+))?/); if (m) window.openTrack(m[1]); };
  addEventListener("hashchange", fromHash);
  if (document.readyState === "loading") addEventListener("DOMContentLoaded", fromHash); else setTimeout(fromHash, 0);
})();
