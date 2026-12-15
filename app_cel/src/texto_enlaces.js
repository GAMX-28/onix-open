// Los links en lo que escribe Ónix, como en un chat normal: «[Ver vuelos](https://…)» sale como «Ver vuelos» y un
// link suelto como el nombre de su sitio («Google Flights», «gob.mx»), nunca el link entero con sus %20 (en el chat
// salían renglones de https://www.google.com/travel/flights?q=Flights%20to%20…, 1 dic 2026).
// Aquí solo se parte el texto; cuál se puede tocar lo decide linkSeguro (enlaces_seguros.js) al pintarlo.

const MD = /\[([^\]\n]{1,200})\]\(((?:https?:\/\/|www\.)[^)\s]+)\)/g;
const SUELTO = /(?:https?:\/\/|www\.)[^\s<>()]+[^\s<>().,;:!?"'»”]/g;

const conEsquema = (u) => (/^www\./i.test(u) ? "https://" + u : u);

export function sitio(u) {
  try { return new URL(conEsquema(u)).hostname.replace(/^www\./i, "").toLowerCase(); } catch (e) { return ""; }
}

// el nombre corto de un link: los sitios de siempre por su nombre; los demás, su dominio
export function nombreLink(u) {
  let x;
  try { x = new URL(conEsquema(u)); } catch (e) { return "link"; }
  const h = x.hostname.replace(/^www\./i, "").toLowerCase(), p = x.pathname;
  if (/(^|\.)google\.com(\.mx)?$/.test(h) && p.startsWith("/travel/flights")) return "Google Flights";
  if (/(^|\.)google\.com(\.mx)?$/.test(h) && p.startsWith("/travel/hotels")) return "Google Hoteles";
  if (/(^|\.)google\.com(\.mx)?$/.test(h) && p.startsWith("/maps") || h === "maps.google.com" || h === "maps.app.goo.gl") return "Google Maps";
  if (h === "youtube.com" || h === "m.youtube.com" || h === "youtu.be") return "YouTube";
  if (h === "wa.me" || h.endsWith("whatsapp.com")) return "WhatsApp";
  if (h === "open.spotify.com" || h === "spotify.com") return "Spotify";
  return h || "link";
}

// «[google.com](https://otro.com)»: un texto que parece link no puede tapar a dónde lleva de verdad
const pareceLink = (t) => /:\/\//.test(t) || /^(www\.)?[\w-]+(\.[\w-]+)+(\/\S*)?$/i.test(t);

// [{tipo: "texto", texto} | {tipo: "link", url, etiqueta, sitio}]
export function partesEnlaces(s) {
  const t = String(s == null ? "" : s), partes = [];
  const marcas = [];
  for (const m of t.matchAll(MD)) marcas.push({ i: m.index, f: m.index + m[0].length, url: conEsquema(m[2]), etiqueta: m[1] });
  const fuera = (i) => marcas.some((m) => i >= m.i && i < m.f);
  for (const m of t.matchAll(SUELTO)) if (!fuera(m.index)) marcas.push({ i: m.index, f: m.index + m[0].length, url: conEsquema(m[0]) });
  marcas.sort((a, b) => a.i - b.i);
  let ir = 0;
  for (const m of marcas) {
    if (m.i < ir) continue;
    if (m.i > ir) partes.push({ tipo: "texto", texto: t.slice(ir, m.i) });
    let et = (m.etiqueta || "").replace(/\*\*|__|`/g, "").trim();
    if (!et || pareceLink(et)) et = nombreLink(m.url);
    partes.push({ tipo: "link", url: m.url, etiqueta: et, sitio: sitio(m.url) });
    ir = m.f;
  }
  if (ir < t.length) partes.push({ tipo: "texto", texto: t.slice(ir) });
  return partes;
}
