// Ónix en tu navegador: recibe órdenes de Ónix (ws://127.0.0.1:8767, solo tu PC) y las hace en tu ventana.
// Usa UNA pestaña: si hay ventana abierta la abre ahí; si no, abre el navegador. Los clics y el tecleo van por el
// depurador del navegador (eventos de verdad, como los tuyos); mientras lo usa sale el aviso "Ónix está depurando".
const ONIX = "ws://127.0.0.1:8767";
const VERSION = "1.13";   // si Ónix trae otra versión en disco, le pide a la extensión que se recargue sola
let ws = null, tabOnix = null;
const adjuntos = new Set(), soltar = {};

function conectar() {
  if (ws && ws.readyState <= 1) return;
  try { ws = new WebSocket(ONIX); } catch (e) { ws = null; return; }
  ws.onopen = () => ws.send(JSON.stringify({ hola: "onix-ext", version: VERSION }));
  ws.onmessage = async (ev) => {
    let m; try { m = JSON.parse(ev.data); } catch { return; }
    if (!m.cmd) return;
    let r;
    try { r = { ok: true, r: await HACER[m.cmd](m) }; }
    catch (e) { r = { ok: false, error: String((e && e.message) || e) }; }
    if (ws && ws.readyState === 1) ws.send(JSON.stringify({ id: m.id, ...r }));
  };
  ws.onclose = () => { ws = null; setTimeout(conectar, 2000); };
  ws.onerror = () => {};
}
chrome.alarms.create("vivo", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(() => { if (!ws || ws.readyState > 1) conectar(); else if (ws.readyState === 1) ws.send('{"ping":1}'); });
chrome.runtime.onStartup.addListener(conectar);
chrome.runtime.onInstalled.addListener(conectar);
conectar();

// ------------------------------------------------------------------ utilidades
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));
async function pestana(m) {
  const id = m.tab || tabOnix;
  if (id) { try { return await chrome.tabs.get(id); } catch {} }
  const [t] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!t) throw new Error("No hay ninguna pestaña abierta");
  tabOnix = t.id; return t;
}
async function esperar(id, ms = 15000) {
  const t0 = Date.now();
  await dormir(250);
  while (Date.now() - t0 < ms) {
    try { const t = await chrome.tabs.get(id); if (t.status === "complete") break; } catch { break; }
    await dormir(200);
  }
  await dormir(500);   // que acabe de pintar lo que carga después
}
async function depurar(id) {
  if (!adjuntos.has(id)) { await chrome.debugger.attach({ tabId: id }, "1.3"); adjuntos.add(id); }
  clearTimeout(soltar[id]);
  soltar[id] = setTimeout(() => chrome.debugger.detach({ tabId: id }).catch(() => {}).finally(() => adjuntos.delete(id)), 20000);
  return (metodo, params) => chrome.debugger.sendCommand({ tabId: id }, metodo, params || {});
}
chrome.debugger.onDetach.addListener((src) => adjuntos.delete(src.tabId));
async function enPagina(id, func, args) {
  const [res] = await chrome.scripting.executeScript({ target: { tabId: id }, func, args: args || [] });
  return res && res.result;
}

// ------------------------------------------------------------------ lo que corre en la página
function LEER(maxEl, lila) {
  if (!window.__onixCursor) {   // cursor lila que se ve moverse
    const c = document.createElement("div"); window.__onixCursor = c;
    c.style.cssText = `position:fixed;z-index:2147483647;left:-40px;top:-40px;width:18px;height:18px;margin:-9px 0 0 -9px;border-radius:50%;
      background:${lila};box-shadow:0 0 0 4px ${lila}55,0 0 14px ${lila};pointer-events:none;transition:left .35s ease,top .35s ease,transform .12s`;
    document.documentElement.appendChild(c);
  }
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 2 && r.height > 2 && s.visibility !== "hidden" && s.display !== "none" && s.opacity !== "0"; };
  const enVista = (e) => { const r = e.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight * 1.6; };
  // un campo sin nombre propio (buscadores hechos a mano) se llama como su etiqueta o como el texto gris que trae
  const etiqueta = (e) => { const l = (e.labels && e.labels[0]) || (e.closest && e.closest("label")); return (l && l.innerText) || ""; };
  const paraEscribir = (e) => e.tagName === "TEXTAREA" || (e.tagName === "INPUT" && !/^(submit|button|reset|image|checkbox|radio)$/i.test(e.type));
  const nombre = (e) => (e.getAttribute("aria-label") || e.innerText || (!paraEscribir(e) && e.value) || e.getAttribute("placeholder") ||
    e.getAttribute("aria-placeholder") || e.getAttribute("title") || e.getAttribute("alt") ||
    (/^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName) && etiqueta(e)) || e.getAttribute("name") || "").trim().replace(/\s+/g, " ").slice(0, 80);
  // Una ventana abierta que tapa la página (elegir cine, ciudad, fecha): mientras esté, solo se puede tocar lo de adentro.
  // Si se listara la página de atrás, lo de la ventana ni alcanzaría a salir y los clics caerían en el fondo oscuro.
  const tapaTodo = (x, y) => {
    for (let a = document.elementFromPoint(x, y); a && a !== document.documentElement; a = a.parentElement) {
      if (a === document.body) return false;
      const r = a.getBoundingClientRect();
      if (getComputedStyle(a).position === "fixed" && r.width * r.height > innerWidth * innerHeight * 0.85) return true;
    }
    return false;
  };
  let modal = null;
  for (const m of document.querySelectorAll("[role=dialog],[role=alertdialog],[aria-modal=true],dialog[open]")) {
    const r = m.getBoundingClientRect();
    if (!vis(m) || r.width < 160 || r.height < 100 || r.bottom < 0 || r.top > innerHeight) continue;
    const dentro = (x, y) => { const h = document.elementFromPoint(x, y); return !!h && m.contains(h); };
    const cubre = (x, y) => dentro(x, y) || tapaTodo(x, y);
    if (m.getAttribute("aria-modal") === "true" || m.matches("dialog:modal") ||
        (cubre(6, innerHeight / 2) && cubre(innerWidth - 6, innerHeight / 2) && cubre(innerWidth / 2, 6))) modal = m;
  }
  const raiz = modal || document;
  document.querySelectorAll("[data-onix]").forEach((e) => e.removeAttribute("data-onix"));
  const sel = "a[href],button,input:not([type=hidden]),select,textarea,[role=button],[role=link],[role=tab],[role=menuitem],[role=option],[role=checkbox],[role=switch],[role=combobox],[role=listbox],[contenteditable=''],[contenteditable=true],summary,label[for],[onclick],[tabindex='0']";
  // Se juntan más candidatos de los que caben y luego se escogen: primero lo que se llena o se aprieta (campos,
  // botones, casillas, opciones), luego los links de lo que se ve, al final los del menú o de más abajo. Así un
  // buscador o un «Comprar boletos» no se queda fuera por 60 links del menú (30 nov 2026).
  const tope = Math.min(maxEl * 3, 240);
  const out = [], refs = []; let n = 0, revisados = 0;
  for (const e of raiz.querySelectorAll(sel)) {
    if (++revisados > 1500) break;
    const t = e.tagName.toLowerCase(), tipo = (e.getAttribute("type") || "").toLowerCase();
    let donde = e;     // dónde se apunta el clic
    if (t === "input" && (tipo === "checkbox" || tipo === "radio") && !vis(e)) {
      // casillas dibujadas a mano: la de verdad va transparente o diminuta encima de un cuadrito pintado
      const r = e.getBoundingClientRect(), s = getComputedStyle(e), et = (e.labels && e.labels[0]) || e.closest("label");
      if (s.display !== "none" && s.visibility !== "hidden" && r.width > 8 && r.height > 8) donde = e;
      else if (et && vis(et)) donde = et;
      else continue;
    } else if (!vis(e)) continue;
    if (!enVista(donde) || donde.hasAttribute("data-onix")) continue;
    let txt = nombre(e);
    if (t === "input" && (tipo === "checkbox" || tipo === "radio")) {   // la casilla se llama como su etiqueta
      const et = (e.labels && e.labels[0]) || e.closest("label") || e.parentElement;
      txt = ((tipo === "checkbox" ? "[casilla" : "[opción") + (e.checked ? ", marcada] " : "] ") +
             ((et && et.innerText) || txt || "")).trim().replace(/\s+/g, " ").slice(0, 90);
    }
    if (!txt && !["input", "textarea", "select"].includes(t)) continue;
    const rol = (e.getAttribute("role") || "").toLowerCase();
    const seLlena = ["input", "textarea", "select"].includes(t) || e.isContentEditable || /^(combobox|listbox|searchbox|textbox)$/.test(rol);
    const seAprieta = t === "button" || t === "summary" || /^(button|tab|menuitem|option|checkbox|switch|radio)$/.test(rol);
    const rv = donde.getBoundingClientRect();
    const enMenu = !!donde.closest("nav,header,footer,[role=navigation],[role=banner],[role=contentinfo]");
    const pri = seLlena || seAprieta ? 0 : (rv.bottom > 0 && rv.top < innerHeight && !enMenu ? 1 : 2);
    if (n >= tope && pri > 0) continue;            // ya hay links de sobra: solo se siguen buscando campos y botones
    if (n >= tope + maxEl) break;
    n++; donde.setAttribute("data-onix", n);
    const campo = [tipo, e.getAttribute("name"), e.id, e.getAttribute("autocomplete"), e.getAttribute("placeholder"), e.getAttribute("aria-label")].filter(Boolean).join(" ");
    const opciones = t === "select" ? [...e.options].slice(0, 12).map((o) => o.text.trim()) : [];
    out.push({ n, t, tipo, txt, campo, opciones, href: t === "a" ? (e.getAttribute("href") || "").slice(0, 90) : "",
      valor: (t === "input" || t === "textarea") && !/^(password|checkbox|radio)$/.test(tipo) ? (e.value || "").slice(0, 40) : "", pri });
    refs.push(donde);
  }
  // sugerencias de autocompletar y menús hechos con div/li: si tienen manita de clic y poco texto, también cuentan
  if (n < tope) {
    let vistos = 0;
    for (const e of raiz.querySelectorAll("li,div,span,p,td")) {
      if (++vistos > 4000 || n >= tope) break;
      if (e.hasAttribute("data-onix") || e.closest("[data-onix]") || e.querySelector("[data-onix]")) continue;
      const et = e.closest("label"); if (et && et.querySelector("[data-onix]")) continue;   // el texto de una casilla ya listada
      if (e.children.length > 3) continue;
      const txt = (e.innerText || "").trim().replace(/\s+/g, " ");
      if (!txt || txt.length > 70) continue;
      // en una ventana, los renglones de una lista (ciudades, sucursales) cuentan aunque no traigan manita
      const renglon = modal && e.tagName === "LI" && e.parentElement.matches("ul,ol");
      if ((!renglon && getComputedStyle(e).cursor !== "pointer") || !vis(e) || !enVista(e)) continue;
      n++; e.setAttribute("data-onix", n);
      out.push({ n, t: "opcion", tipo: "", txt: txt.slice(0, 80), campo: "", opciones: [], href: "", valor: "", pri: renglon ? 0 : 1 });
      refs.push(e);
    }
  }
  // los que caben, en el orden de la página y con números seguidos (1, 2, 3...)
  const elegidos = new Set(out.slice().sort((a, b) => a.pri - b.pri || a.n - b.n).slice(0, maxEl).map((o) => o.n));
  const finales = [];
  out.forEach((o, i) => { if (!elegidos.has(o.n)) refs[i].removeAttribute("data-onix"); });
  out.forEach((o, i) => { if (!elegidos.has(o.n)) return; o.n = finales.length + 1; refs[i].setAttribute("data-onix", o.n); delete o.pri; finales.push(o); });
  // el texto: lo de la ventana abierta, o el contenido principal (sin menú ni pie) si trae algo; sin renglones repetidos
  const principal = !modal && document.querySelector("main,[role=main]");
  const base = modal ? modal.innerText : (principal && (principal.innerText || "").trim().length > 300 ? principal.innerText :
    (document.body ? document.body.innerText : ""));
  const vistosTxt = new Set(), lineas = [];
  for (const l of (base || "").split("\n")) {
    const x = l.trim().replace(/\s+/g, " ");
    if (!x) { if (lineas.length && lineas[lineas.length - 1] !== "") lineas.push(""); continue; }
    const kx = x.toLowerCase();
    // solo renglones largos sin números ni precios: horarios, precios y «Agotado» se repiten y son lo que importa
    if (x.length >= 25 && !/[\d$€]/.test(x) && vistosTxt.has(kx)) continue;
    vistosTxt.add(kx); lineas.push(x);
  }
  const texto = lineas.join("\n");
  const tit = modal && (modal.getAttribute("aria-label") || (modal.querySelector("h1,h2,h3,[role=heading]") || {}).innerText || "ventana");
  return { titulo: document.title, url: location.href, elementos: finales, texto, y: Math.round(scrollY),
    ventana: modal ? String(tit).trim().replace(/\s+/g, " ").slice(0, 60) : "",
    alto: Math.round(document.documentElement.scrollHeight), vista: innerHeight };
}
function APUNTAR(n, lila) {
  const e = document.querySelector(`[data-onix="${n}"]`); if (!e) return null;
  e.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
  const r = e.getBoundingClientRect(), m = document.createElement("div");
  m.style.cssText = `position:fixed;z-index:2147483646;left:${r.left - 4}px;top:${r.top - 4}px;width:${r.width + 8}px;height:${r.height + 8}px;
    border:2px solid ${lila};border-radius:8px;box-shadow:0 0 12px ${lila};pointer-events:none;transition:opacity .4s`;
  document.documentElement.appendChild(m); setTimeout(() => (m.style.opacity = "0"), 900); setTimeout(() => m.remove(), 1400);
  const c = window.__onixCursor; const x = r.left + r.width / 2, y = r.top + Math.min(r.height / 2, 20);
  if (c) { c.style.left = x + "px"; c.style.top = y + "px"; }
  return { x, y, tag: e.tagName.toLowerCase(), tipo: (e.getAttribute("type") || "").toLowerCase() };
}
function POR_TEXTO(buscado, lila) {
  const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/\s+/g, " ").trim();
  const q = norm(buscado); if (!q) return null;
  let mejor = null, area = Infinity;
  for (const e of document.querySelectorAll("a,button,li,div,span,p,td,label,option,[role]")) {
    const t = norm(e.innerText || e.getAttribute("aria-label") || "");
    if (!t.includes(q)) continue;
    const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    const s = getComputedStyle(e); if (s.visibility === "hidden" || s.display === "none") continue;
    let a = r.width * r.height * (s.cursor === "pointer" ? 0.5 : 1) * (t === q ? 0.3 : 1);   // prefiere lo que tiene manita y el texto exacto
    if (r.top >= 0 && r.bottom <= innerHeight) {          // y lo que sí se puede tocar: lo tapado por una ventana abierta va al final
      const h = document.elementFromPoint(r.left + r.width / 2, r.top + Math.min(r.height / 2, 20));
      if (h && h !== e && !e.contains(h) && !h.contains(e)) a *= 1e6;
    }
    if (a < area) { area = a; mejor = e; }
  }
  if (!mejor) return null;
  // "He leído y acepto las políticas": el texto trae links que abren ventanas; la casilla de al lado es la que va
  const esCaja = (x) => x && x.matches && x.matches("input[type=checkbox],input[type=radio],[role=checkbox],[role=radio]");
  if (!esCaja(mejor)) {
    const cont = mejor.closest("label") || (mejor.tagName === "A" ? mejor.parentElement : mejor);
    const caja = [cont, cont && cont.parentElement].map((c) => c && c.querySelector &&
      c.querySelector("input[type=checkbox],input[type=radio],[role=checkbox],[role=radio]")).find(Boolean);
    if (caja && (caja.getBoundingClientRect().width > 0 || caja.labels?.length)) {
      const r = caja.getBoundingClientRect();
      mejor = r.width > 2 && r.height > 2 ? caja : (caja.labels && caja.labels[0]) || mejor;
      if (mejor.tagName === "LABEL" && mejor.querySelector("a")) mejor = caja;   // la etiqueta trae link: mejor la casilla
    }
  }
  document.querySelectorAll('[data-onix="t"]').forEach((e) => e.removeAttribute("data-onix"));
  mejor.setAttribute("data-onix", "t");
  return true;
}
// Espera a que la página deje de cambiar: «quieto» ms sin cambios en el DOM, máximo «tope» ms. Las páginas que se arman
// solas después de cargar (Cinépolis, buscadores de vuelos) se leían a medias y Ónix veía la página vacía.
function QUIETO(quieto, tope) {
  // también sigue esperando mientras se vea «Cargando…» o un spinner: hay páginas que se quedan quietas cargando
  const ocupada = () => {
    for (const e of document.querySelectorAll("[aria-busy=true],[class*=spinner i],[class*=loader i],[class*=skeleton i],[class*=loading i],[class*=cargando i]")) {
      const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      // solo los que se ven en pantalla: un «skeleton» de abajo no detiene la lectura (antes sumaba hasta 3 s)
      const enPantalla = r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth;
      if (enPantalla && r.width > 0 && r.height > 0 && s.display !== "none" && s.visibility !== "hidden" && s.opacity !== "0") return true;
    }
    const txt = ((document.body && document.body.innerText) || "").trim();
    return txt.length < 400 && /(cargando|loading)/i.test(txt);
  };
  return new Promise((listo) => {
    const t0 = Date.now(); let t = null, tt = null, obs = null;
    const acabar = () => { if (obs) obs.disconnect(); clearTimeout(t); clearTimeout(tt); listo(Date.now() - t0); };
    const fin = () => { if (ocupada()) { clearTimeout(t); t = setTimeout(fin, quieto); return; } acabar(); };
    try {
      obs = new MutationObserver(() => { clearTimeout(t); t = setTimeout(fin, quieto); });
      obs.observe(document.documentElement, { childList: true, subtree: true, characterData: true });
    } catch (e) { /* sin DOM todavía */ }
    t = setTimeout(fin, quieto); tt = setTimeout(acabar, tope);
  });
}
// Los botones de la capa que tapa un punto (para decirle a Ónix con qué se cierra o se usa, sin volver a leer todo)
function BOTONES_CAPA(x, y) {
  let capa = null;
  for (let a = document.elementFromPoint(x, y); a && a !== document.body; a = a.parentElement) {
    const s = getComputedStyle(a);
    if (s.position === "fixed" || a.matches("[role=dialog],[role=alertdialog],[aria-modal=true],dialog")) capa = a;
  }
  if (!capa) return [];
  const out = [];
  for (const b of capa.querySelectorAll("button,a,[role=button],input[type=submit],input[type=button]")) {
    const r = b.getBoundingClientRect(); if (r.width < 4 || r.height < 4) continue;
    const t = (b.innerText || b.value || b.getAttribute("aria-label") || b.title || "").trim().replace(/\s+/g, " ").slice(0, 40);
    if (t && !out.includes(t)) out.push(t);
    if (out.length >= 8) break;
  }
  return out;
}
// Busca un texto en TODA la página (no solo en lo que cabe en el vistazo): hasta 5 pedazos alrededor de donde sale y
// baja hasta el primero. Para «¿a qué hora es la función de Wicked?» en una cartelera larga.
function BUSCAR_TEXTO(buscado) {
  const quita = (c) => c.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().charAt(0) || c;
  const q = (buscado || "").split("").map(quita).join("").replace(/\s+/g, " ").trim();
  if (!q) return { total: 0, trozos: [] };
  const crudo = (document.body ? document.body.innerText : "").replace(/[ \t]+/g, " ");
  const plano = crudo.split("").map((c) => (/\s/.test(c) ? " " : quita(c))).join("");   // mismo largo que crudo
  const trozos = []; let total = 0, i = plano.indexOf(q), ultimo = -1e9;
  while (i >= 0) {
    total++;
    if (i - ultimo > 300 && trozos.length < 5) {
      trozos.push(crudo.slice(Math.max(0, i - 200), i + q.length + 250).replace(/\s*\n\s*/g, " · ").trim());
      ultimo = i;
    }
    i = plano.indexOf(q, i + q.length);
  }
  let bajo = false;
  const plana = (t) => (t || "").split("").map(quita).join("").replace(/\s+/g, " ");
  if (total) {                              // baja hasta la primera vez que sale
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let nodo = w.nextNode(); nodo; nodo = w.nextNode()) {
      if (plana(nodo.textContent).includes(q) && nodo.parentElement) {
        nodo.parentElement.scrollIntoView({ block: "center", behavior: "instant" }); bajo = true; break;
      }
    }
    if (!bajo) {                            // el texto viene partido en varios pedazos («<b>Wic</b>ked»): el más chico que lo trae
      let mejor = null, n = 0;
      for (const e of document.body.querySelectorAll("*")) {
        if (++n > 6000) break;
        const t = e.innerText; if (!t || (mejor && t.length >= mejor.innerText.length)) continue;
        if (plana(t).includes(q)) mejor = e;
      }
      if (mejor) { mejor.scrollIntoView({ block: "center", behavior: "instant" }); bajo = true; }
    }
  }
  return { total, trozos, bajo };
}
// Ventanitas encima de la página. Solo cierra las que estorban seguro (cookies, "descarga la app", notificaciones,
// boletines, promociones), prefiriendo rechazar o cerrar, nunca "aceptar". Las demás (elegir ciudad, cine, asientos)
// no las toca: solo avisa que están encima para que Ónix las use.
function DESPEJAR() {
  const norm = (s) => (s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/\s+/g, " ").trim();
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 40 && r.height > 20 && s.visibility !== "hidden" && s.display !== "none" && Number(s.opacity) > 0.05; };
  const capas = new Set();
  document.querySelectorAll("[role=dialog],[role=alertdialog],[aria-modal=true],dialog[open]").forEach((e) => vis(e) && capas.add(e));
  document.querySelectorAll("[id*=cookie i],[class*=cookie i],[id*=consent i],[class*=consent i],[id*=gdpr i],[class*=gdpr i]," +
      "#onetrust-banner-sdk,#CybotCookiebotDialog,#didomi-host,.fc-consent-root,.qc-cmp2-container,#truste-consent-track")
    .forEach((e) => vis(e) && capas.add(e));
  for (const e of document.querySelectorAll("body *")) {          // capas fijas grandes que tapan la página
    const s = getComputedStyle(e);
    if (s.position !== "fixed" || (parseInt(s.zIndex) || 0) < 10 || !vis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.width * r.height > innerWidth * innerHeight * 0.15 || /cookie|consent|gdpr/i.test(e.id + " " + e.className)) capas.add(e);
  }
  // («privacidad» y «tus datos» ya no cuentan: un inicio de sesión con «Aviso de privacidad» se cerraba)
  const esCookie = /cookie|galleta|consent|gdpr|usamos cookies|we use cookies/;
  const molesta = /cookie|galleta|consent|gdpr|usamos cookies|we use cookies|descarga (la|nuestra) app|descargala|baja la app|notificacion|suscri|newsletter|boletin|ofertas exclusivas|cupon|promocion|registrate y obten/;
  // cookies: SOLO rechazar o lo mínimo (la X o «Entendido» ahí equivalen a aceptar); lo demás (app, boletín,
  // notificaciones): «ahora no» o cerrar. Nunca «aceptar».
  const rechazar = ["rechazar todo", "rechazar todas", "rechazar cookies", "rechazar opcionales", "rechazar", "solo necesarias",
    "solo las necesarias", "solo esenciales", "usar solo cookies necesarias", "solo cookies necesarias", "continuar sin aceptar",
    "reject all", "reject", "decline", "necessary only", "only necessary"];
  const ahoraNo = ["ahora no", "no, gracias", "no gracias", "no thanks", "not now", "no permitir", "mas tarde",
    "quizas mas tarde", "maybe later", "omitir", "continuar en el sitio", "continuar en la web", "seguir en la web",
    "cerrar", "close"];
  const conCampos = "input:not([type=hidden]):not([type=checkbox]):not([type=radio]),textarea,select";
  const cerradas = [], encima = [];
  for (const c of capas) {
    if (!c.isConnected || !vis(c)) continue;
    const t = norm(c.innerText).slice(0, 600);
    if (!t && !c.querySelector("button")) continue;
    const idClase = c.id + " " + (typeof c.className === "string" ? c.className : "");
    if (!molesta.test(t) && !/cookie|consent/i.test(idClase)) { if (t) encima.push(t.slice(0, 220)); continue; }
    if (c.querySelector(conCampos)) { encima.push(t.slice(0, 220)); continue; }   // con campos (entrar, datos): nunca se toca
    const cookie = esCookie.test(t) || /cookie|consent|gdpr/i.test(idClase);
    const cand = [...c.querySelectorAll("button,a,[role=button],[aria-label],span,div")].filter((b) => vis(b) || b.getBoundingClientRect().width > 8);
    let elegido = null;
    for (const quiero of (cookie ? rechazar : ahoraNo)) {
      elegido = cand.find((b) => norm(b.innerText || b.getAttribute("aria-label")) === quiero);
      if (elegido) break;
    }
    if (!cookie) elegido = elegido || cand.find((b) => /^(cerrar|close|dismiss)$/.test(norm(b.getAttribute("aria-label")))) ||
      cand.find((b) => ["x", "×", "✕", "✖"].includes((b.innerText || "").trim().toLowerCase()) && b.children.length <= 1);
    if (elegido) { elegido.click(); cerradas.push(t.slice(0, 60)); }
    else encima.push(t.slice(0, 220));
  }
  return { cerradas, encima: [...new Set(encima)].slice(0, 2) };
}
function TAPADO(n, x, y) {   // ¿lo que hay en ese punto es el elemento (o algo dentro de él)?
  const e = document.querySelector(`[data-onix="${n}"]`); if (!e) return "ya no está";
  const h = document.elementFromPoint(x, y);
  if (!h || h === e || e.contains(h) || h.contains(e) || h === window.__onixCursor) return "";
  let capa = false;                                // solo cuenta si lo de encima es una ventanita flotante, no un adorno del botón
  for (let a = h; a && a !== document.body; a = a.parentElement) {
    const s = getComputedStyle(a);
    if (s.position === "fixed" || a.matches("[role=dialog],[aria-modal=true],dialog")) { capa = !a.contains(e); break; }
  }
  if (!capa) return "";
  if (!(h.innerText || "").trim()) return "una ventana abierta o su fondo oscuro; lo que querías tocar quedó atrás";
  return (h.innerText || h.getAttribute("aria-label") || h.tagName).trim().replace(/\s+/g, " ").slice(0, 80) || h.tagName.toLowerCase();
}
// ---- WhatsApp Web (Ónix en la nube): en qué estado está la pestaña de WhatsApp
function WA_ESTADO() {
  const txt = document.body ? document.body.innerText : "";
  if (/(n[uú]mero de tel[eé]fono compartido.*no es v[aá]lido|phone number shared via url is invalid)/i.test(txt)) return { estado: "invalido" };
  if (!document.querySelector("#pane-side") && /(usa whatsapp en tu computadora|log into whatsapp|escanea el c[oó]digo|scan the qr|vincular con el n[uú]mero)/i.test(txt))
    return { estado: "login" };
  const centro = (e) => { const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width }; };
  const ic = document.querySelector('#main footer [data-icon="send"], #main footer [data-icon="wds-ic-send-filled"], #main footer button[aria-label="Enviar"], #main footer button[aria-label="Send"]');
  if (ic) { const b = ic.closest("button") || ic; const c = centro(b); if (c.w > 0) return { estado: "listo", ...c }; }
  const caja = document.querySelector('#main footer [contenteditable="true"]');
  if (caja) return { estado: "chat", caja: centro(caja), vacia: !(caja.innerText || "").trim() };
  if (document.querySelector("#pane-side")) return { estado: "cargado" };
  return { estado: "cargando" };
}
function WA_CHAT(n) {
  const main = document.querySelector("#main"); if (!main) return null;
  const titulo = (main.querySelector("header span[dir='auto']") || {}).innerText || "";
  const out = [];
  main.querySelectorAll("[data-pre-plain-text]").forEach((e) => {
    const pre = e.getAttribute("data-pre-plain-text") || "", t = (e.innerText || "").trim();
    if (t) out.push(pre + t);
  });
  return { titulo, mensajes: out.slice(-n) };
}
function WA_LISTA(n) {
  const p = document.querySelector("#pane-side"); if (!p) return null;
  const filas = [...p.querySelectorAll('[role="listitem"], [role="row"]')];
  return filas.slice(0, n).map((f) => (f.innerText || "").split("\n").map((x) => x.trim()).filter(Boolean).join(" | ")).filter(Boolean);
}
function APRETAR(abajo) { const c = window.__onixCursor; if (c) c.style.transform = abajo ? "scale(.6)" : "scale(1)"; }
function SELECCIONAR_TODO(n) {
  const e = document.querySelector(`[data-onix="${n}"]`); if (!e) return false;
  e.focus(); if (typeof e.select === "function") e.select(); else document.execCommand("selectAll");
  return true;
}
function ELEGIR(n, texto) {
  const e = document.querySelector(`[data-onix="${n}"]`); if (!e || e.tagName !== "SELECT") return false;
  const o = [...e.options].find((x) => x.text.trim().toLowerCase().includes(texto.toLowerCase())); if (!o) return false;
  e.value = o.value; e.dispatchEvent(new Event("input", { bubbles: true })); e.dispatchEvent(new Event("change", { bubbles: true }));
  return o.text.trim();
}
function BAJAR(dy) { scrollBy({ top: dy, behavior: "smooth" }); return Math.round(scrollY + dy); }

const TECLAS = { Enter: [13, "\r"], Tab: [9, ""], Escape: [27, ""], Backspace: [8, ""], ArrowDown: [40, ""], ArrowUp: [38, ""],
  ArrowLeft: [37, ""], ArrowRight: [39, ""], PageDown: [34, ""], PageUp: [33, ""], Space: [32, " "] };
async function tecla(cdp, k) {
  const [code, text] = TECLAS[k] || TECLAS.Enter; const key = k === "Space" ? " " : (TECLAS[k] ? k : "Enter");
  await cdp("Input.dispatchKeyEvent", { type: "keyDown", key, code: k === "Space" ? "Space" : key, windowsVirtualKeyCode: code, text: text || undefined });
  await cdp("Input.dispatchKeyEvent", { type: "keyUp", key, code: k === "Space" ? "Space" : key, windowsVirtualKeyCode: code });
}

// ------------------------------------------------------------------ órdenes de Ónix
const LILA = "#B7A6FF";
async function clicEn(t, x, y) {
  const cdp = await depurar(t.id);
  await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
  await cdp("Input.dispatchMouseEvent", { type: "mousePressed", x, y, button: "left", clickCount: 1 });
  await cdp("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", clickCount: 1 });
  return cdp;
}
async function combo(cdp, key, code, vk, mods, comandos) {
  await cdp("Input.dispatchKeyEvent", { type: "rawKeyDown", key, code, windowsVirtualKeyCode: vk, modifiers: mods, commands: comandos || [] });
  await cdp("Input.dispatchKeyEvent", { type: "keyUp", key, code, windowsVirtualKeyCode: vk, modifiers: mods });
}
const CAJA = (sel) => { const e = document.querySelector(sel); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + Math.min(r.height / 2, 120) }; };
async function tabWhatsApp(url, alFrente) {
  const ts = await chrome.tabs.query({ url: "https://web.whatsapp.com/*" });
  let t = ts[0];
  if (t) { if (url) t = await chrome.tabs.update(t.id, { url, active: !!alFrente }); else if (alFrente) await chrome.tabs.update(t.id, { active: true }); }
  else {
    const w = await chrome.windows.getLastFocused({ windowTypes: ["normal"] }).catch(() => null);
    t = await chrome.tabs.create({ url: url || "https://web.whatsapp.com/", active: !!alFrente, windowId: w ? w.id : undefined });
  }
  return t;
}
async function waEsperar(id, quiero, ms) {
  const t0 = Date.now(); let e = { estado: "cargando" };
  await dormir(1500);
  while (Date.now() - t0 < ms) {
    try { e = (await enPagina(id, WA_ESTADO)) || e; } catch (x) { /* todavía cargando */ }
    if (e.estado === "login" || e.estado === "invalido" || quiero.includes(e.estado)) return e;
    await dormir(700);
  }
  return e;
}
// Lo que se lee de una página que Ónix vigila en una pestaña de fondo (el seguimiento de un envío): su texto y, de
// cada liga a una compra o a un envío, el texto de la tarjeta donde está (para saber cuál es la que llega hoy).
function FONDO() {
  const limpio = (x) => (x || "").replace(/[ \t\u00a0]+/g, " ").replace(/\n\s*\n+/g, "\n").trim();
  const tarjetas = [], vistos = new Set();
  for (const a of document.querySelectorAll("a[href]")) {
    let h; try { h = new URL(a.getAttribute("href"), location.href); } catch { continue; }
    if (!/^https?:$/.test(h.protocol)) continue;
    if (!/(purchases|compras|shipments|envios|tracking|seguimiento|status|estado)/i.test(h.pathname)) continue;
    const liga = h.origin + h.pathname + h.search;
    if (vistos.has(liga)) continue;
    let c = a, t = "";
    for (let i = 0; i < 8 && c && c !== document.body; i++, c = c.parentElement) {
      t = limpio(c.innerText);
      if (t.length >= 40) break;
    }
    if (!t || t.length > 900) continue;
    vistos.add(liga); tarjetas.push({ h: liga, t: t.slice(0, 500), a: limpio(a.innerText).slice(0, 80) });
    if (tarjetas.length >= 60) break;
  }
  return { url: location.href, titulo: document.title, texto: limpio(document.body ? document.body.innerText : "").slice(0, 24000), tarjetas };
}
const HACER = {
  // Una pestaña que Ónix abre y recarga SIN pasarla al frente ni robarte la ventana: m.tab es la que ya tenía (si
  // sigue viva se recarga; si no, se abre otra). Regresa lo de FONDO más el id de la pestaña.
  async fondo_leer(m) {
    let t = null;
    if (m.tab) { try { t = await chrome.tabs.get(m.tab); } catch { t = null; } }
    if (t && t.active) t = null;                       // la pasaste al frente: es tuya, Ónix abre la suya aparte
    if (t) {
      const misma = (() => { try { return new URL(t.url).origin === new URL(m.url).origin; } catch { return false; } })();
      if (m.ir || !misma) await chrome.tabs.update(t.id, { url: m.url });
      else await chrome.tabs.reload(t.id, { bypassCache: false });
    } else {
      const ventanas = await chrome.windows.getAll({ windowTypes: ["normal"] });
      if (!ventanas.length) throw new Error("No hay ninguna ventana del navegador abierta");
      const w = await chrome.windows.getLastFocused({ windowTypes: ["normal"] }).catch(() => null);
      t = await chrome.tabs.create({ url: m.url, active: false, windowId: w ? w.id : ventanas[0].id });
    }
    await chrome.tabs.update(t.id, { autoDiscardable: false }).catch(() => {});   // que Chrome no la duerma por ahorrar memoria
    await esperar(t.id, 25000);
    await dormir(m.espera || 2500);                    // lo que la página pinta después de cargar
    let r = null;
    for (let i = 0; i < 3 && !r; i++) { r = await enPagina(t.id, FONDO).catch(() => null); if (!r) await dormir(1200); }
    if (!r) throw new Error("No pude leer esa página");
    return { ...r, tab: t.id };
  },
  async fondo_cerrar(m) {
    if (!m.tab) return false;
    try { const t = await chrome.tabs.get(m.tab); if (t.active) return false; await chrome.tabs.remove(m.tab); return true; } catch { return false; }
  },
  async wa_enviar(m) {
    const url = `https://web.whatsapp.com/send?phone=${encodeURIComponent(m.numero)}&text=${encodeURIComponent(m.texto || "")}`;
    const t = await tabWhatsApp(url, true);
    await chrome.windows.update(t.windowId, { focused: true });
    let e = await waEsperar(t.id, ["listo", "chat"], 45000);
    if (e.estado === "login" || e.estado === "invalido") return { estado: e.estado };
    if (e.estado === "chat") {                 // el chat abrió pero sin el texto: se escribe a mano
      const cdp = await clicEn(t, e.caja.x, e.caja.y); await dormir(300);
      if (e.vacia) await cdp("Input.insertText", { text: m.texto || "" });
      await dormir(600);
      e = await waEsperar(t.id, ["listo"], 8000);
    }
    if (e.estado !== "listo") return { estado: "no_cargo" };
    await clicEn(t, e.x, e.y); await dormir(1500);
    const d = await enPagina(t.id, WA_ESTADO).catch(() => ({}));
    return { estado: d && d.estado === "listo" ? "sin_confirmar" : "enviado" };
  },
  async wa_leer(m) {
    const t = await tabWhatsApp(m.numero ? `https://web.whatsapp.com/send?phone=${encodeURIComponent(m.numero)}` : null, false);
    const e = await waEsperar(t.id, m.numero ? ["chat", "listo"] : ["cargado", "chat", "listo"], 45000);
    if (e.estado === "login" || e.estado === "invalido") return { estado: e.estado };
    await dormir(1200);
    if (m.numero) return { estado: "ok", chat: await enPagina(t.id, WA_CHAT, [m.n || 15]) };
    return { estado: "ok", lista: await enPagina(t.id, WA_LISTA, [m.n || 15]) };
  },
  async recargar() { setTimeout(() => chrome.runtime.reload(), 100); return true; },
  async abrir(m) {
    const ventanas = await chrome.windows.getAll({ windowTypes: ["normal"] });
    let t = null;
    if (!ventanas.length) {                                    // sin ventanas: abre una con la página
      const w = await chrome.windows.create({ url: m.url, focused: true }); t = w.tabs[0];
    } else {
      if (tabOnix && !m.nueva) { try { t = await chrome.tabs.update(tabOnix, { url: m.url, active: true }); } catch { t = null; } }
      if (!t) { const w = await chrome.windows.getLastFocused({ windowTypes: ["normal"] }); t = await chrome.tabs.create({ windowId: w.id, url: m.url, active: true }); }
      await chrome.windows.update(t.windowId, { focused: true });
    }
    tabOnix = t.id; await esperar(t.id);
    await enPagina(t.id, QUIETO, [400, 3000]).catch(() => dormir(1200));   // los avisos de cookies salen un poco después
    await enPagina(t.id, DESPEJAR).catch(() => {});
    return { tab: t.id };
  },
  async leer(m) {
    const t = await pestana(m);
    await enPagina(t.id, QUIETO, [350, 2500]).catch(() => {});
    const dz = await enPagina(t.id, DESPEJAR).catch(() => null);
    if (dz && dz.cerradas.length) await dormir(500);
    const d = await enPagina(t.id, LEER, [m.max || 80, LILA]);
    if (d && dz) { d.cerradas = dz.cerradas; d.encima = dz.encima; }
    return d;
  },
  async leer_activa(m) {           // la pestaña que el usuario tiene al frente ("ve esta tarea"): Ónix sigue trabajando en esa
    const [t] = await chrome.tabs.query({ active: true, lastFocusedWindow: true, windowType: "normal" });
    if (!t) throw new Error("No hay ninguna pestaña al frente");
    tabOnix = t.id;
    const d = await enPagina(t.id, LEER, [m.max || 120, LILA]);
    d.archivos = await enPagina(t.id, () => [...document.querySelectorAll("a[href]")].filter((a) => /\.(pdf|docx?|pptx?|xlsx?|zip)(\?|$)|\/files\/\d+/i.test(a.href))
      .slice(0, 15).map((a) => ({ txt: (a.innerText || a.title || "").trim().slice(0, 80), href: a.href })));
    return d;
  },
  async clic(m) {
    const t = await pestana(m); await chrome.windows.update(t.windowId, { focused: true }); await chrome.tabs.update(t.id, { active: true });
    // cada función se inyecta sola en la página: primero se marca el elemento por su texto y luego se apunta
    const marca = m.porTexto ? "t" : m.n;
    if (m.porTexto && !(await enPagina(t.id, POR_TEXTO, [m.texto, LILA]))) throw new Error(`No encontré «${m.texto}» en la página`);
    let p = await enPagina(t.id, APUNTAR, [marca, LILA]);
    if (!p) throw new Error(`Ya no veo el [${m.n}]: la página cambió, vuelve a ver`);
    await dormir(420);
    // la página se pudo mover (anuncios, banners que cargan tarde): vuelve a medir justo antes del clic
    p = await enPagina(t.id, APUNTAR, [marca, LILA]);
    if (!p) throw new Error(`Ya no veo el [${m.n}]: la página cambió, vuelve a ver`);
    let tapa = await enPagina(t.id, TAPADO, [marca, p.x, p.y]);
    if (tapa) {                                   // algo encima: quita lo que estorba y vuelve a medir
      await enPagina(t.id, DESPEJAR).catch(() => {}); await dormir(500);
      p = await enPagina(t.id, APUNTAR, [marca, LILA]);
      tapa = p ? await enPagina(t.id, TAPADO, [marca, p.x, p.y]) : "ya no está";
      if (tapa) {
        const sus = p ? await enPagina(t.id, BOTONES_CAPA, [p.x, p.y]).catch(() => []) : [];
        throw new Error(`No di clic: hay algo encima (${tapa})` + (sus && sus.length ? `; sus botones: «${sus.join("» | «")}»` : "") +
          ". Ciérralo o úsalo primero");
      }
    }
    await dormir(120);
    const cdp = await depurar(t.id);
    await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", x: p.x, y: p.y });
    await enPagina(t.id, APRETAR, [true]);
    await cdp("Input.dispatchMouseEvent", { type: "mousePressed", x: p.x, y: p.y, button: "left", clickCount: 1 });
    await cdp("Input.dispatchMouseEvent", { type: "mouseReleased", x: p.x, y: p.y, button: "left", clickCount: 1 });
    await enPagina(t.id, APRETAR, [false]).catch(() => {});
    await esperar(t.id, 8000);
    // un link que abrió pestaña nueva: Ónix se va a esa
    const [activa] = await chrome.tabs.query({ active: true, windowId: t.windowId });
    if (activa && activa.id !== t.id) { tabOnix = activa.id; await esperar(activa.id, 8000); }
    return p;
  },
  async escribir(m) {
    await HACER.clic(m);
    const t = await pestana(m), cdp = await depurar(t.id);
    await enPagina(t.id, SELECCIONAR_TODO, [m.n]);
    await cdp("Input.insertText", { text: m.texto || "" });
    if (m.enter) { await dormir(150); await tecla(cdp, "Enter"); await esperar(t.id, 8000); }
    else await dormir(900);   // que salgan las sugerencias de autocompletar antes de volver a leer
    return true;
  },
  // ---- Google Docs en vivo
  async docs_nuevo(m) {
    await HACER.abrir({ url: "https://docs.new", nueva: true });
    const t = await pestana(m);
    let editor = null;
    for (let i = 0; i < 60 && !editor; i++) { editor = await enPagina(t.id, CAJA, [".kix-appview-editor"]); if (!editor) await dormir(500); }
    if (!editor) throw new Error("Google Docs no cargó (¿sesión de Google iniciada en este navegador?)");
    await dormir(800);
    const caja = await enPagina(t.id, CAJA, ["input.docs-title-input"]);
    if (caja && m.texto) {
      const cdp = await clicEn(t, caja.x, caja.y); await dormir(300);
      await combo(cdp, "a", "KeyA", 65, 2, ["selectAll"]);
      await cdp("Input.insertText", { text: m.texto }); await dormir(150);
      await tecla(cdp, "Enter"); await dormir(600);
    }
    return { url: (await chrome.tabs.get(t.id)).url };
  },
  async docs_pegar(m) {
    const t = await pestana(m); await chrome.windows.update(t.windowId, { focused: true }); await chrome.tabs.update(t.id, { active: true });
    const ed = await enPagina(t.id, CAJA, [".kix-page-paginated, .kix-page, .kix-appview-editor"]);
    if (!ed) throw new Error("No veo el documento de Google Docs");
    const cdp = await clicEn(t, ed.x, ed.y); await dormir(250);
    await combo(cdp, "End", "End", 35, 2, ["moveToEndOfDocument"]); await dormir(200);           // Ctrl+Fin: al final
    await combo(cdp, "v", "KeyV", 86, 2, ["paste"]);                                                // Ctrl+V con formato
    await dormir(1200);
    return true;
  },
  async docs_pdf(m) {
    // baja el PDF del Google Doc con tu sesión SIN el diálogo de descargas: lo trae como datos y Ónix lo guarda
    const t = await pestana(m);
    const id = ((await chrome.tabs.get(t.id)).url.match(/document\/d\/([\w-]+)/) || [])[1];
    if (!id) throw new Error("La pestaña de Ónix no es un Google Doc");
    const url = `https://docs.google.com/document/d/${id}/export?format=pdf`;
    const aB64 = (buf) => { let s = "", b = new Uint8Array(buf); for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); };
    let datos = null, por_que = "";
    try {   // 1) desde la página del doc (misma sesión, mismo origen)
      const [{ result }] = await chrome.scripting.executeScript({ target: { tabId: t.id }, world: "MAIN", args: [url], func: async (u) => {
        const r = await fetch(u, { credentials: "include" });
        if (!r.ok || !(r.headers.get("content-type") || "").includes("pdf")) return { error: "HTTP " + r.status };
        const b = new Uint8Array(await r.arrayBuffer()); let s = "";
        for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000));
        return { b64: btoa(s) };
      } });
      if (result && result.b64) datos = result.b64; else por_que = (result && result.error) || "sin datos";
    } catch (e) { por_que = String(e); }
    if (!datos) {   // 2) desde la extensión, con tus cookies
      try {
        const r = await fetch(url, { credentials: "include" });
        if (r.ok && (r.headers.get("content-type") || "").includes("pdf")) datos = aB64(await r.arrayBuffer());
        else por_que += " / HTTP " + r.status;
      } catch (e) { por_que += " / " + e; }
    }
    if (!datos) throw new Error("No pude bajar el PDF (" + por_que + ")");
    return { b64: datos, url: `https://docs.google.com/document/d/${id}/edit` };
  },
  async clic_texto(m) { return await HACER.clic({ ...m, porTexto: true }); },
  async buscar_texto(m) { const t = await pestana(m); return await enPagina(t.id, BUSCAR_TEXTO, [m.texto || ""]); },
  async elegir(m) {
    const t = await pestana(m); await enPagina(t.id, APUNTAR, [m.n, LILA]); await dormir(300);
    const r = await enPagina(t.id, ELEGIR, [m.n, m.texto || ""]);
    if (!r) throw new Error(`En la lista [${m.n}] no está «${m.texto}»`);
    await esperar(t.id, 5000); return r;
  },
  async tecla(m) { const t = await pestana(m), cdp = await depurar(t.id); await tecla(cdp, m.tecla || "Enter"); await esperar(t.id, 5000); return true; },
  async bajar(m) { const t = await pestana(m); const y = await enPagina(t.id, BAJAR, [m.dy || 700]); await dormir(650); return y; },
  async atras(m) { const t = await pestana(m); await chrome.tabs.goBack(t.id); await esperar(t.id); return true; },
  async captura(m) {
    const t = await pestana(m); await chrome.windows.update(t.windowId, { focused: true }); await chrome.tabs.update(t.id, { active: true }); await dormir(250);
    return await chrome.tabs.captureVisibleTab(t.windowId, { format: "jpeg", quality: 60 });
  },
  async pestanas() {
    const ts = await chrome.tabs.query({ windowType: "normal" });
    return ts.map((t) => ({ id: t.id, titulo: t.title, url: (t.url || "").slice(0, 120), activa: t.active, onix: t.id === tabOnix }));
  },
  async ir_pestana(m) { const t = await chrome.tabs.update(m.tab, { active: true }); await chrome.windows.update(t.windowId, { focused: true }); tabOnix = t.id; return true; },
  async cerrar_pestana(m) { await chrome.tabs.remove(m.tab); if (tabOnix === m.tab) tabOnix = null; return true; },
};
