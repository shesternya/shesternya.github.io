/* Иконки разделов каталога: сплошные силуэты 48×48, цвет берут из currentColor. */
(function(){
  function blade(cx,cy,n,rO,rI){let d="";const s=Math.PI*2/n;for(let i=0;i<n;i++){const a=i*s;
    [[rI,a],[rO,a+s*.15],[rI,a+s*.55]].forEach(([r,t],j)=>{d+=(i||j?"L":"M")+(cx+r*Math.cos(t)).toFixed(1)+" "+(cy+r*Math.sin(t)).toFixed(1)});}return d+"Z"}
  function gear(cx,cy,n,rO,rI){let d="";const s=Math.PI*2/n;for(let i=0;i<n;i++){const a=i*s;
    [[rI,a],[rO,a+s*.12],[rO,a+s*.45],[rI,a+s*.57]].forEach(([r,t],j)=>{d+=(i||j?"L":"M")+(cx+r*Math.cos(t)).toFixed(1)+" "+(cy+r*Math.sin(t)).toFixed(1)});}return d+"Z"}
  const P=(d,extra)=>`<path fill-rule="evenodd" d="${d}"${extra||""}/>`;
  window.CAT_ICONS={
    all:P("M6 6h15v15H6zM27 6h15v15H27zM6 27h15v15H6zM27 27h15v15H27z"),
    // подкатной домкрат
    auto:P("M4 33h30l4 4H8a4 4 0 0 1-4-4z")+'<circle cx="10" cy="40" r="3"/><circle cx="32" cy="40" r="3"/>'+P("M14 33l10-14 4 3-8 11zM22 17h8v3h-8z")+P("M30 31L44 10l2.5 1.6L33 33z")+'<circle cx="45" cy="9" r="2.6"/>',
    // настенный котёл
    boiler:P("M14 4h20a4 4 0 0 1 4 4v30a4 4 0 0 1-4 4H14a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4zM24 9a3 3 0 1 0 0.01 0zM24 18c3.5 4 5.5 6.6 5.5 9.5a5.5 5.5 0 0 1-11 0c0-2.9 2-5.5 5.5-9.5zM24 24.5c-1.3 1.6-2 2.6-2 3.4a2 2 0 0 0 4 0c0-.8-.7-1.8-2-3.4z")+'<rect x="16" y="42" width="4" height="3" rx="1"/><rect x="28" y="42" width="4" height="3" rx="1"/>',
    // бетономешалка
    build:P("M10 21c0-7 6-12 13-12 7.5 0 13 5.5 13 12 0 4.5-3 8.5-7.5 10.3L13.5 31C11.3 28.8 10 25 10 21zM20 6h7v4h-7z")+P("M33 24l5-3 1.5 2.4-5 3zM12 30h22v3H12z")+P("M36 30l7 12-2.4 1.4L33.6 31.4z")+'<circle cx="12" cy="38" r="5"/>'+'<circle cx="12" cy="38" r="2" fill="var(--icon-bg,#fff)"/>',
    // аккумуляторная дрель
    tool:P("M6 9h26a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H22l-2 12h-8l1-12H6a3 3 0 0 1-3-3v-9a3 3 0 0 1 3-3zM35 13h5v5h-5zM40 14.5h6v2h-6z")+'<rect x="9" y="36" width="15" height="8" rx="2"/>',
    // лампа
    lamp:P("M24 4c8 0 14 6 14 13.5 0 5.2-3 8.5-5.5 11.5-1.6 1.9-2.5 3.5-2.5 5.5H18c0-2-.9-3.6-2.5-5.5C13 26 10 22.7 10 17.5 10 10 16 4 24 4z")+'<rect x="17.5" y="36.5" width="13" height="2.6" rx="1.3"/><rect x="17.5" y="40.3" width="13" height="2.6" rx="1.3"/><rect x="20" y="44" width="8" height="2.4" rx="1.2"/>',
    // погружной насос
    water:P("M17 9h12v4h2v24h-2v4H17v-4h-2V13h2zM18 17h10v2H18zM18 22h10v2H18zM18 27h10v2H18z")+P("M21 4h4v5h-4zM6 44h34v2H6z")+P("M9 5h3v31a3 3 0 0 0 3 3v2.6A5.6 5.6 0 0 1 9 36z")+'<rect x="34" y="30" width="8" height="10" rx="2"/><rect x="36" y="26" width="4" height="5" rx="1"/>',
    // пильный диск
    consum:P(blade(24,24,18,21,16.5)+" M24 15a9 9 0 1 0 .01 0z M24 19a5 5 0 1 0 .01 0z"),
    // триммер
    garden:P("M38 5l3 2-24 32-3-2z")+P("M33 6c4-3 8-2 10 1l-3 2c-1.5-2-4-2-6-.5z")+P("M26 15l7 5-2 2.4-7-5z")+P("M9 36a6 4 0 1 1 12 0v3H9zM5 42h20v2.4H5z")+P("M8 44l-3 3M14 44.5v3M20 44l3 3",' stroke="currentColor" stroke-width="1.6" stroke-linecap="round"'),
    // сварка: маска и горелка
    weld:P("M5 12c0-3 2.5-5 5.5-5H25c2 0 3 1 3 3v22c0 6.5-5 11-11.5 11S5 38.5 5 32zM9.5 15v8h15v-8z")+P("M37 8l3-4 1.8 1.2L39 9l-1 2h-2z")+P("M36 11h4v8h-4z")+P("M37 19h2v18a6 6 0 0 1-6 6h-1v-2.4h1a3.6 3.6 0 0 0 3.6-3.6V19z"),
    // генератор
    power:P("M10 12h28a3 3 0 0 1 3 3v19a3 3 0 0 1-3 3H10a3 3 0 0 1-3-3V15a3 3 0 0 1 3-3zM26 15l-7 10h4.5l-2 8 7.5-11h-4.5z")+P("M14 5h20v3H14zM16 8h3v4h-3zM29 8h3v4h-3z")+P("M2 17h5v4H2zM2 25h5v4H2z")+'<circle cx="13" cy="41" r="3.4"/><circle cx="35" cy="41" r="3.4"/>',
    // радиатор
    heat:P("M10 10a2 2 0 0 1 4 0v28a2 2 0 0 1-4 0zM16.5 10a2 2 0 0 1 4 0v28a2 2 0 0 1-4 0zM23 10a2 2 0 0 1 4 0v28a2 2 0 0 1-4 0zM29.5 10a2 2 0 0 1 4 0v28a2 2 0 0 1-4 0zM36 10a2 2 0 0 1 4 0v28a2 2 0 0 1-4 0z")+P("M8 15h34v2.4H8zM8 31h34v2.4H8z")+P("M3 22h7v2.4H6v7H3.6V24.4H3z")+'<circle cx="13" cy="43" r="2.6"/><circle cx="37" cy="43" r="2.6"/>',
    // запчасти: шестерня и ключ
    parts:P(gear(24,24,10,21,16.5)+" M24 14a10 10 0 1 0 .01 0z")+P("M15.5 33.6L28.8 20.3a6.5 6.5 0 0 1 8.4-8.4l-4 4 1 3.9 3.9 1 4-4a6.5 6.5 0 0 1-8.4 8.4L20.4 38.5a3.4 3.4 0 0 1-4.9-4.9z")
  };
  window.catIcon=function(id){return `<svg class="ci" viewBox="0 0 48 48" fill="currentColor" aria-hidden="true">${window.CAT_ICONS[id]||window.CAT_ICONS.all}</svg>`};
})();
