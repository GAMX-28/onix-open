// Mensajes: el estado que comparten Inicio, la lista y los hilos. Junta tres cosas:
//   - los amigos del Walkie (/app/walkie/amigos), que se ponen al día solos cuando llega algo;
//   - los grupos y los chats de dos que ya descifró el cliente de grupos (grupos/estado.js, sin tocarlo);
//   - lo que «lista» del hub dice de cada grupo (tipo «directo» y con qué amigo es).
// Y lleva la cola de salida: lo que se escribe o se graba sale siempre cifrado; si el chat de dos todavía se está
// preparando o no hay conexión, espera aquí (guardado cifrado en el mismo almacén del dispositivo) y sale solo.
// Lo que va en localStorage son solo marcas (silenciados, lo ya visto): nunca texto de un mensaje.
import { api, leer, guardar } from "../base.js";
import { abrirAlmacen } from "../grupos/almacen.js";
import { conCita, ultimoCambio, directoSano } from "./logica.js";
import { escuchaNueva, siguienteEscucha, pausaTras, dormir } from "../escucha.js";

const R = "/app/walkie/grupos/";
const CLAVE = "onix-mensajes";
const ahora = () => Date.now() / 1000;
const idNuevo = () => "c" + Array.from(crypto.getRandomValues(new Uint8Array(9)), (b) => b.toString(36).padStart(2, "0")).join("").slice(0, 14);

export const S = {
  amigos: null, yo: null, error: "", tipos: {}, hub: {}, cambios: {}, intrusos: {}, cola: [], colaLista: false, preparando: {},
  online: typeof navigator === "undefined" || navigator.onLine !== false,
  local: { silenciados: [], vistoWalkie: {}, vistoCambio: {}, eraVerificado: {}, primerUso: false, instalarVisto: false, borradosWk: [], tipos: {}, ...leer(CLAVE, {}) },
  v: 0,
};
S.tipos = { ...(S.local.tipos || {}) };
const oyentes = new Set();
const emitir = () => { S.v++; oyentes.forEach((f) => { try { f(); } catch (e) { /* una pantalla que ya no está */ } }); };
export const suscribir = (f) => { oyentes.add(f); return () => oyentes.delete(f); };
function guardarLocal(cambio) {
  S.local = { ...S.local, ...cambio };
  guardar(CLAVE, S.local);
  emitir();
}

// ------------------------------------------------------------ amigos del Walkie (se ponen al día solos)
let usos = 0, corriendo = false;
export async function cargarAmigos() {
  try {
    const d = await api("/app/walkie/amigos");
    S.amigos = (d && d.amigos) || []; S.yo = (d && d.yo) || null; S.error = "";
  } catch (e) { S.error = (e && e.message) || "No se pudieron cargar los mensajes nuevos"; if (S.amigos === null && !S.online) S.amigos = []; }
  emitir();
}
export function arrancar() {
  usos++;
  if (!corriendo) {
    corriendo = true;
    (async () => {
      let desde = 0, esc = escuchaNueva();
      await cargarAmigos();
      while (usos > 0) {
        const antes = esc;
        try {
          const b = await api(`/app/walkie/bandeja?desde=${desde}&espera=${antes.espera}`);
          desde = b.ahora;
          if (usos > 0) await cargarAmigos();
          esc = siguienteEscucha(antes, null);
          await dormir(pausaTras(antes, null));
        } catch (e) {
          esc = siguienteEscucha(antes, e);
          await dormir(pausaTras(antes, e));
          if (usos > 0 && !(e && e.status === 429)) await cargarAmigos();
        }
      }
      corriendo = false;
    })();
  }
  return () => { usos = Math.max(0, usos - 1); };
}
if (typeof window !== "undefined") {
  window.addEventListener("online", () => { S.online = true; emitir(); cargarAmigos(); alVolverLaRed(); });
  window.addEventListener("offline", () => { S.online = false; emitir(); });
}

// ------------------------------------------------------------ qué grupo es un chat de dos (lo dice el hub)
let tiposT = 0, tiposYendo = null;
export function refrescarTipos(forzar = false) {
  if (tiposYendo) return tiposYendo;
  if (!forzar && Date.now() - tiposT < 8000) return Promise.resolve();
  tiposT = Date.now();
  tiposYendo = (async () => {
    try {
      const l = await api(R + "lista");
      const tipos = {}, hub = {};
      for (const g of (l && l.grupos) || []) {
        if (!g || typeof g.grupo !== "string") continue;
        hub[g.grupo] = g;
        if (g.tipo === "directo" && typeof g.amigo === "string") tipos[g.grupo] = { tipo: "directo", amigo: g.amigo };
        else tipos[g.grupo] = { tipo: "grupo" };
      }
      // un directo ya cerrado sigue sabiendo de quién era (su historial se queda en el hilo de ese amigo)
      for (const [k, v] of Object.entries(S.tipos)) if (!tipos[k] && v.tipo === "directo") tipos[k] = v;
      S.tipos = tipos; S.hub = hub;
      S.local = { ...S.local, tipos }; guardar(CLAVE, S.local);
      emitir();
    } catch (e) { /* sin red: se queda lo último que se supo */ }
    tiposYendo = null;
  })();
  return tiposYendo;
}

// ------------------------------------------------------------ la cola de salida (cifrada en reposo, en el almacén)
let _al = null;
const almacen = () => (_al ||= abrirAlmacen());
const conCandado = (nombre, fn) => (typeof navigator !== "undefined" && navigator.locks ? navigator.locks.request(nombre, fn) : fn());
export async function cargarCola() {
  if (S.colaLista) return;
  S.colaLista = true;
  try { S.cola = (await (await almacen()).leer("mj:cola", [])) || []; emitir(); } catch (e) { S.cola = []; }
}
const guardarCola = () => conCandado("onix-mensajes-cola", async () => { try { await (await almacen()).guardar("mj:cola", S.cola); } catch (e) { /* sigue en memoria */ } });

// El chat de dos con un amigo, listo para mandar: lo abre en el hub si no existe y mete al amigo con sus llaves.
// { gid, listo }: listo es false mientras se prepara (el amigo aún no publica llaves, o lo abrió él y falta su Welcome).
const abriendo = new Map();
export function asegurarDirecto(cliente, amigo) {
  if (abriendo.has(amigo)) return abriendo.get(amigo);
  const p = (async () => {
    const r = await cliente.directo(amigo, (d) => api(R + "directo", d));
    if (!S.tipos[r.grupo]) { S.tipos = { ...S.tipos, [r.grupo]: { tipo: "directo", amigo } }; S.local = { ...S.local, tipos: S.tipos }; guardar(CLAVE, S.local); emitir(); }
    if (r.estado !== "activo") return { gid: r.grupo, listo: false, estado: r.estado };
    const m = await cliente.miembros(r.grupo);
    if (!directoSano(m.miembros.map((x) => x.cuenta), cliente.dispositivo.cuenta, amigo)) return { gid: r.grupo, listo: false, estado: "intruso" };
    if (m.miembros.some((x) => x.cuenta === amigo)) return { gid: r.grupo, listo: true };
    try { await cliente.aprobar(r.grupo, amigo); return { gid: r.grupo, listo: true }; }
    catch (e) { return { gid: r.grupo, listo: false, estado: "esperando", error: e }; }
  })();
  abriendo.set(amigo, p);
  // por qué no ha quedado (lo dice el chat en vez de «Preparando…» para siempre, 2 dic 2026)
  const anotar = (est) => { if ((S.preparando[amigo] || "") !== est) { S.preparando = { ...S.preparando, [amigo]: est }; emitir(); } };
  p.then((r) => { abriendo.delete(amigo); anotar(r && !r.listo ? r.estado || "esperando" : ""); }, () => abriendo.delete(amigo));
  return p;
}

// Un chat de dos que no quedó (el amigo no ha abierto Mensajes): no se vuelve a pedir en cada vuelta. Antes cada cambio
// de la lista volvía a pedirlo al instante y en un minuto se llenaba el tope del hub: «Vas muy rápido» en todo (2 dic
// 2026). Se espera 15 s, luego 30, 60 y hasta 2 min; se pide de inmediato si el hub dice que ya tiene sus llaves
// (derivar) o si lo pides tú.
const reintentoDirecto = new Map();               // amigo -> { hasta, n }
export const olvidarEspera = (amigo) => reintentoDirecto.delete(amigo);
function esperarDirecto(amigo) {
  const n = ((reintentoDirecto.get(amigo) || {}).n || 0) + 1;
  reintentoDirecto.set(amigo, { hasta: Date.now() + Math.min(120000, 15000 * 2 ** (n - 1)), n });
}

let vaciando = false, otraVez = false;
export async function vaciarCola(cliente) {
  if (!cliente || !S.cola.length) return;
  if (vaciando) { otraVez = true; return; }
  vaciando = true;
  try {
    for (const c of [...S.cola]) {
      if (c.estado === "fallo" || !S.cola.includes(c)) continue;
      let gid = c.gid;
      if (c.amigo) {
        const espera = reintentoDirecto.get(c.amigo);
        // ya quedó en este cel (llegó su Welcome): sale ya, sin esperar
        const yaListo = ((cliente.vista && cliente.vista.grupos) || []).some((g) => g.activo === "activo" && (S.tipos[g.id] || {}).amigo === c.amigo);
        if (espera && Date.now() < espera.hasta && !yaListo) continue;   // todavía no toca volver a pedirlo
        let r;
        try { r = await asegurarDirecto(cliente, c.amigo); } catch (e) {
          if (e && e.status && e.status < 500 && e.status !== 429) { c.estado = "fallo"; c.motivo = e.message; }
          else esperarDirecto(c.amigo);
          continue;
        }
        if (!r.listo) { esperarDirecto(c.amigo); continue; }        // se sigue preparando: espera, sin insistir
        reintentoDirecto.delete(c.amigo);
        gid = r.gid;
      }
      const t0 = ahora();
      const texto = c.tipo === "texto" ? conCita(c.texto, c.re) : "";
      try {
        if (c.tipo === "texto") await cliente.mandarTexto(gid, texto);
        else if (c.tipo === "foto") await cliente.mandarFoto(gid, { jpeg: c.jpeg, ancho: c.ancho, alto: c.alto, mini: c.mini });
        else await cliente.mandarVoz(gid, { wav: c.wav, dur: c.dur, forma: c.forma });
        S.cola = S.cola.filter((x) => x !== c);
      } catch (e) {
        // ¿el cliente alcanzó a guardarlo como propio? Entonces ya es suyo (lo reintenta él con el mismo id)
        let ya = false;
        try { ya = (await cliente.mensajes(gid)).some((m) => m.mio && m.t >= t0 - 1 && m.tipo === c.tipo && (c.tipo !== "texto" || m.texto === texto)); } catch (x) { ya = false; }
        if (ya) S.cola = S.cola.filter((x) => x !== c);
        else if (e && e.status && e.status < 500 && e.status !== 429 && e.status !== 409) { c.estado = "fallo"; c.motivo = e.message; }
      }
      emitir();
    }
  } finally {
    vaciando = false;
    await guardarCola(); emitir();
    if (otraVez) { otraVez = false; vaciarCola(cliente); }
  }
}

// Lo que se escribe o graba en Mensajes: a la cola y de ahí sale cifrado. chat: { tipo: "amigo" | "grupo", id }
export function enviar(cliente, chat, cosa) {
  const c = { id: idNuevo(), amigo: chat.tipo === "amigo" ? chat.id : null, gid: chat.tipo === "grupo" ? chat.id : null, t: ahora(), estado: "cola", ...cosa };
  S.cola = [...S.cola, c];
  emitir();
  guardarCola().then(() => vaciarCola(cliente));
  return c.id;
}
export function reintentarCola(cliente, id) {
  const c = S.cola.find((x) => x.id === id);
  if (c) { c.estado = "cola"; c.motivo = ""; if (c.amigo) reintentoDirecto.delete(c.amigo); emitir(); vaciarCola(cliente); }
}
export function quitarDeCola(id) { S.cola = S.cola.filter((x) => x.id !== id); emitir(); guardarCola(); }

// al volver la red: sale la cola y se vuelve a mandar lo que el cliente dejó «sin confirmar» (con el mismo id: quien
// ya lo tenía no lo ve dos veces)
let _cliente = null;
export const usarCliente = (c) => { _cliente = c; };
async function alVolverLaRed() {
  const cliente = _cliente; if (!cliente) return;
  vaciarCola(cliente);
  for (const g of cliente.vista.grupos) {
    if (g.activo !== "activo") continue;
    let ms = [];
    try { ms = await cliente.mensajes(g.id); } catch (e) { continue; }
    for (const m of ms) if (m.mio && m.estado === "sin_confirmar" && ahora() - m.t > 15) { try { await cliente.reintentar(g.id, m.id); } catch (e) { /* sigue en cola */ } }
  }
}

// ------------------------------------------------------------ lo que se saca de lo ya descifrado (cambios de número)
let derivando = false, derivarOtra = false;
export async function derivar(cliente, vista) {
  if (!cliente || !vista.listo) return;
  if (derivando) { derivarOtra = true; return; }
  derivando = true;
  try {
    if (vista.grupos.some((g) => !S.tipos[g.id])) await refrescarTipos(true);
    const cambios = {}, intrusos = {}, era = { ...S.local.eraVerificado };
    let cambioEra = false;
    for (const g of vista.grupos) {
      // quien ya estuvo verificado en cualquier chat (también en un grupo): si su número cambia, se avisa antes de enviar
      for (const [cuenta, ok] of Object.entries(g.verificados || {})) if (ok === true && !era[cuenta]) { era[cuenta] = true; cambioEra = true; }
      const tp = S.tipos[g.id];
      if (!tp || tp.tipo !== "directo") continue;
      try {
        cambios[tp.amigo] = Math.max(cambios[tp.amigo] || 0, ultimoCambio(await cliente.mensajes(g.id), tp.amigo));
        if (g.activo === "activo") {
          const m = await cliente.miembros(g.id);
          if (!directoSano(m.miembros.map((x) => x.cuenta), cliente.dispositivo && cliente.dispositivo.cuenta, tp.amigo)) intrusos[g.id] = true;
        }
      } catch (e) { /* ese chat se revisa en la siguiente vuelta */ }
    }
    S.cambios = cambios; S.intrusos = intrusos;
    if (cambioEra) { S.local = { ...S.local, eraVerificado: era }; guardar(CLAVE, S.local); }
    emitir();
    // un chat de dos que este dispositivo abrió y cuyo amigo ya publicó llaves: se termina de armar solo
    for (const [gid, h] of Object.entries(S.hub)) {
      if (h.tipo === "directo" && h.estado === "activo" && (h.pendientes || []).some((p) => p.cuenta === h.amigo && p.con_llaves)) {
        reintentoDirecto.delete(h.amigo);                            // ya tiene llaves: no se espera
        try { await asegurarDirecto(cliente, h.amigo); } catch (e) { /* luego */ }
        delete S.hub[gid];
      }
    }
    if (S.cola.length) vaciarCola(cliente);
  } finally {
    derivando = false;
    if (derivarOtra) { derivarOtra = false; derivar(cliente, cliente.vista); }
  }
}

// ------------------------------------------------------------ marcas locales
export const marcas = {
  silenciar(clave, si) { const s = new Set(S.local.silenciados); if (si) s.add(clave); else s.delete(clave); guardarLocal({ silenciados: [...s] }); },
  walkieVisto(amigo) { guardarLocal({ vistoWalkie: { ...S.local.vistoWalkie, [amigo]: ahora() } }); },
  cambioVisto(amigo) { const era = { ...S.local.eraVerificado }; delete era[amigo]; guardarLocal({ vistoCambio: { ...S.local.vistoCambio, [amigo]: ahora() }, eraVerificado: era }); },
  primerUsoVisto() { guardarLocal({ primerUso: true }); },
  instalarVisto() { guardarLocal({ instalarVisto: true }); },
  borrarWalkie(id) { guardarLocal({ borradosWk: [...S.local.borradosWk, id].slice(-500) }); },
  // vistos (2 dic 2026): de fábrica prendidos. Apagados no mandas los tuyos ni ves los de los demás (como WhatsApp)
  vistos(si) { guardarLocal({ vistos: !!si }); },
};
export const vistosPrendidos = () => S.local.vistos !== false;

// «Borrar en este dispositivo»: el mensaje sale de lo guardado aquí (no se le pide nada a nadie más). Usa el mismo
// candado que el cliente de grupos, para no escribir al mismo tiempo que él.
export async function borrarEnEsteDispositivo(cliente, gid, id) {
  await cliente.borrarParaMi(gid, [id]);                             // el cliente guarda y vuelve a armar la lista
}

// «Borrar chat»: todo lo de ese chat, solo en este cel. Lo cifrado se vacía (el chat sigue: si te escriben, vuelve a
// salir), las notas del Walkie se dejan de ver (el hub también las esconde de tu lado) y lo que estaba en cola se va.
export async function borrarChat(cliente, c) {
  for (const gid of c.gids || []) { try { await cliente.vaciarChat(gid); } catch (e) { /* uno sin llaves: no hay nada que vaciar */ } }
  if (c.tipo === "amigo") {
    guardarLocal({ chatBorrado: { ...(S.local.chatBorrado || {}), [c.clave]: ahora() } });
    try { await api("/app/walkie/borrar", { con: c.id }); } catch (e) { /* de este lado ya no se ve */ }
  }
  S.cola = S.cola.filter((x) => !(c.tipo === "amigo" ? x.amigo === c.id : x.gid === c.id));
  emitir(); guardarCola();
}

// (el gancho de React que usa todo esto vive en gancho.js: así este archivo se puede probar con node)
