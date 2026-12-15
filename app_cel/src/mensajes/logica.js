// Mensajes: la lógica que no pinta nada (la prueba node en mensajes.test.mjs). Arma la lista unificada de amigos y
// grupos, mezcla en un solo hilo lo cifrado con las notas del Walkie, agrupa las burbujas y decide los textos.
// Nada de aquí toca llaves ni la red: recibe lo que ya descifró el cliente de grupos (grupos/mls.js) y lo acomoda.

// «Qué ve tu nube» (5.98): lo que el servidor no puede leer, lo que olvida y lo que sí ve. Los minutos salen de
// nube/walkie_hub.py (RECUERDA_REMITENTE + BARRIDO_S); si cambian allá, cambian aquí.
export const QUE_VE_LA_NUBE = [
  { titulo: "No puede leer", filas: [
    ["Lo que escriben", "Ni los textos, ni las fotos, ni las notas de voz de los chats cifrados. Se cifran en el cel y solo los cels del chat tienen las llaves."],
  ] },
  { titulo: "Olvida", filas: [
    ["Quién mandó cada mensaje", "Lo guarda menos de 15 minutos, solo para no avisarte de tus propios mensajes, y luego lo borra."],
    ["Quién subió cada foto o nota", "No lo guarda: cada archivo cifrado se queda sin dueño."],
    ["Los mensajes cifrados", "Se borran solos con el tiempo del chat (7 días, si nadie lo cambió)."],
  ] },
  { titulo: "Sí ve", filas: [
    ["Quién está en cada chat", "También quiénes son amigos y a qué hora hay movimiento."],
    ["Qué tan grande es cada paquete", "Más o menos: todos se rellenan para que midan parecido."],
    ["Tu dirección IP", "Como cualquier servidor al que te conectas."],
    ["Las notas del Walkie", "No van cifradas de extremo a extremo, para que el Pin las pueda reproducir."],
  ] },
];
export const PIE_QUE_VE = "Lo que sigue: que tampoco sepa quién está en cada chat ni desde dónde te conectas.";
export const LINEA_CIFRADO = "Cifrado de extremo a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus números en persona.";
export const CHIP_WALKIE = "Walkie · Sin cifrado de extremo a extremo";
export const MAX_NOTA_S = 120;            // lo más que aceptan hoy quien recibe (mls.js) y el tope de 6 MB del hub
export const JUNTAS_S = 120;              // dos burbujas del mismo autor a menos de 2 min van pegadas
const MAX_PREVIA = 80;

export const segs = (d) => { const s = Math.max(0, Math.round(d || 0)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
const dosDig = (n) => String(n).padStart(2, "0");
const mismoDia = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

// la hora de la fila de la lista: hoy «10:42», ayer «Ayer», esta semana «lun», antes «3 dic»
export function horaLista(t, ahora = Date.now() / 1000) {
  if (!t) return "";
  const d = new Date(t * 1000), h = new Date(ahora * 1000);
  if (mismoDia(d, h)) return `${d.getHours() % 12 || 12}:${dosDig(d.getMinutes())} ${d.getHours() < 12 ? "a.m." : "p.m."}`;
  const ayer = new Date(h); ayer.setDate(h.getDate() - 1);
  if (mismoDia(d, ayer)) return "Ayer";
  if (ahora - t < 6 * 86400) return ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"][d.getDay()];
  return `${d.getDate()} ${["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"][d.getMonth()]}`;
}

// ------------------------------------------------------------ responder citando
// La cita viaja dentro del texto cifrado: «⁣<id del mensaje citado>⁣» y luego el texto. (El contrato de
// los mensajes solo deja pasar «texto»; cuando acepte un campo «re», esto se cambia por ese campo.)
const SEP = "⁣";
const RE_CITA = /^⁣([A-Za-z0-9_-]{8,40})⁣/;
export function conCita(texto, re) {
  return re && /^[A-Za-z0-9_-]{8,40}$/.test(re) ? `${SEP}${re}${SEP}${texto}` : texto;
}
export function leerCita(texto) {
  const m = RE_CITA.exec(String(texto || ""));
  return m ? { re: m[1], texto: texto.slice(m[0].length) } : { re: null, texto: String(texto || "") };
}

// ------------------------------------------------------------ vista previa de una fila
export function previaDe(m, { quien = "", grupo = false } = {}) {
  if (!m) return "";
  if (m.walkie) return m.dur ? `Walkie · Nota de voz ${segs(m.dur)}` : "Walkie · Nota de voz";
  if (m.tipo === "sistema") return m.que === "ilegible" ? "Mensaje que no se pudo abrir en este dispositivo" : "";
  if (m.tipo === "borrado") return m.mio ? "Eliminaste este mensaje" : "Se eliminó este mensaje";
  const pre = m.mio ? "Tú: " : grupo && quien ? `${quien}: ` : "";
  if (m.tipo === "voz") return `${pre}Nota de voz ${segs(m.dur)}`;
  if (m.tipo === "foto") return `${pre}Foto`;
  if (m.tipo === "texto") {
    const t = leerCita(m.texto).texto.replace(/\s+/g, " ").trim();
    return pre + (t.length > MAX_PREVIA ? t.slice(0, MAX_PREVIA - 1).trimEnd() + "…" : t);
  }
  return "";
}

// ------------------------------------------------------------ seguridad de un chat de dos
// "verificado" | "sin_verificar" | "cambio" (el número cambió y no se ha visto) y si antes estaba verificado
export function seguridadDe({ verificado, cambioT = 0, vistoT = 0, eraVerificado = false }) {
  if (verificado) return { estado: "verificado", bloquea: false };
  if (cambioT > vistoT) return { estado: "cambio", bloquea: !!eraVerificado };
  return { estado: "sin_verificar", bloquea: false };
}
// el momento del último aviso de «la llave cambió» de esa cuenta en los mensajes de un grupo
export function ultimoCambio(msjs, cuenta) {
  let t = 0;
  for (const m of msjs || []) if (m.tipo === "sistema" && m.que === "llave" && (!cuenta || m.cuenta === cuenta) && m.t > t) t = m.t;
  return t;
}
// Un chat de dos nunca tiene a nadie más: si el árbol trae otra cuenta, la app deja de mandar ahí
export function directoSano(cuentas, yo, amigo) {
  return (cuentas || []).every((c) => c === yo || c === amigo);
}
// Alguien pegó un número de seguridad en el chat (12 grupos de 5 dígitos): compararlo por aquí no sirve
export function traeNumeroSeguridad(texto) {
  return /(?:\d{5}[\s.\-·]*){11}\d{5}/.test(String(texto || ""));
}

// ------------------------------------------------------------ la lista unificada
// amigos: los del Walkie ({id, nombre, color, pendientes, ultimo, cifrado, visto}); grupos: la vista del cliente;
// tipos: {gid: {tipo, amigo}} (lo que dice «lista» del hub); local: {silenciados, vistoWalkie, vistoCambio, eraVerificado}
export function armarChats({ amigos = [], grupos = [], tipos = {}, local = {}, cambios = {}, cola = [], ahora = Date.now() / 1000 }) {
  const sil = new Set(local.silenciados || []);
  const chats = [];
  const usados = new Set();
  // qué es cada grupo: lo dice «lista» del hub; si eso no ha llegado (sin red, o se borró la marca), lo que este cel
  // sabe del grupo (tipo «directo» y con quién está). Antes un chat de dos sin esa marca no se pegaba a su amigo.
  const tipoDe = (g) => tipos[g.id] || (g.tipo === "directo"
    ? { tipo: "directo", amigo: (amigos.find((a) => (g.miembros || []).some((m) => m.cuenta === a.id) || (g.nombres || {})[a.id]) || {}).id || "" } : null);
  for (const a of amigos) {
    const mios = grupos.filter((g) => { const tp = tipoDe(g); return tp && tp.tipo === "directo" && tp.amigo === a.id; });
    mios.forEach((g) => usados.add(g.id));
    const activo = mios.find((g) => g.activo === "activo") || null;
    const conMsj = mios.filter((g) => g.ultimo).sort((x, y) => y.ultimo.t - x.ultimo.t)[0];
    // «Borrar chat»: lo del Walkie de antes de ese momento ya no cuenta (ni en la vista previa ni en el globo)
    const corte = (local.chatBorrado || {})["a:" + a.id] || 0;
    const tCif = conMsj ? conMsj.ultimo.t : 0, tWk = (a.ultimo || 0) > corte ? a.ultimo : 0;
    const enCola = cola.filter((c) => c.amigo === a.id).sort((x, y) => y.t - x.t)[0];
    let ultimo = null;
    if (enCola && enCola.t >= tCif && enCola.t >= tWk) ultimo = { ...enCola, mio: true };
    else if (tWk > tCif) ultimo = { walkie: true, dur: a.ultimo_dur || 0, t: tWk, mio: !!a.ultimo_mio };
    else if (conMsj) ultimo = conMsj.ultimo;
    const wkNuevas = tWk > ((local.vistoWalkie || {})[a.id] || 0) ? a.pendientes || 0 : 0;
    const noLeidos = mios.reduce((n, g) => n + (g.noLeidos || 0), 0) + wkNuevas;
    const clave = "a:" + a.id;
    const seg = activo ? seguridadDe({ verificado: activo.verificados[a.id] === true, cambioT: cambios[a.id] || 0,
      vistoT: (local.vistoCambio || {})[a.id] || 0, eraVerificado: !!(local.eraVerificado || {})[a.id] }) : { estado: null, bloquea: false };
    chats.push({ clave, tipo: "amigo", id: a.id, titulo: a.nombre || "Alguien", colores: [a.color], t: ultimo ? ultimo.t : 0, ultimo,
      previa: previaDe(ultimo), noLeidos, silenciado: sil.has(clave), seguridad: seg.estado, bloquea: seg.bloquea,
      cifrado: !!a.cifrado || mios.length > 0, gid: activo ? activo.id : null, gids: mios.map((g) => g.id), visto: a.visto || 0 });
  }
  for (const g of grupos) {
    if (usados.has(g.id) || (tipoDe(g) || {}).tipo === "directo") continue;   // un directo de alguien que ya no es amigo no sale
    const clave = "g:" + g.id, m = g.ultimo;
    const quien = m && !m.mio ? (g.nombres[m.de] && g.nombres[m.de].nombre) || "Alguien" : "";
    chats.push({ clave, tipo: "grupo", id: g.id, titulo: tituloGrupo(g), colores: g.colores, t: g.t || 0, ultimo: m,
      previa: resumenGrupo(g, quien), noLeidos: g.noLeidos || 0, silenciado: sil.has(clave),
      seguridad: null, bloquea: false, cifrado: true, gid: g.id, gids: [g.id], miembros: g.miembros.length, estado: g.activo,
      pendientes: g.rol === "admin" ? g.pendientes.length : 0 });
  }
  // por última actividad; lo que nunca tuvo nada va al final, por nombre
  chats.sort((x, y) => (y.t - x.t) || x.titulo.localeCompare(y.titulo, "es"));
  return chats;
}

export function tituloGrupo(g) {
  if (g.nombre) return g.nombre;
  if (g.activo === "pendiente") return "Grupo nuevo";
  if (g.activo === "sin_llaves") return "Grupo sin llaves en este dispositivo";
  return "Grupo sin nombre";
}
function resumenGrupo(g, quien) {
  if (g.activo === "pendiente") return "Esperando que te acepten";
  if (g.activo === "fuera") return "Ya no estás en este grupo";
  if (g.activo === "roto") return "Dejó de cuadrar en este dispositivo";
  if (g.activo === "sin_llaves") return "Este dispositivo no tiene sus llaves";
  if (g.rol === "admin" && g.pendientes.length) return g.pendientes.length === 1 ? `${g.pendientes[0].nombre || "Alguien"} quiere entrar` : `${g.pendientes.length} personas quieren entrar`;
  const m = g.ultimo;
  if (!m) return g.miembros.length > 1 ? `${g.miembros.length} personas` : "Solo tú por ahora";
  if (m.tipo === "sistema") return { entro: `${m.nombre || "Alguien"} entró al grupo`, salio: `${m.nombre || "Alguien"} salió del grupo`,
    entraste: "Entraste al grupo", te_sacaron: "Ya no estás en este grupo" }[m.que] || "";
  return previaDe(m, { quien, grupo: true });
}

export const FILTROS = [["todos", "Todos"], ["no_leidos", "No leídos"], ["grupos", "Grupos"]];
const sinAcentos = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
export function filtrarChats(chats, filtro = "todos", busca = "") {
  const q = sinAcentos(busca).trim();
  return chats.filter((c) => (filtro === "no_leidos" ? c.noLeidos > 0 : filtro === "grupos" ? c.tipo === "grupo" : true)
    && (!q || sinAcentos(c.titulo).includes(q) || sinAcentos(c.previa).includes(q)));
}
// el globo de Inicio: lo no leído de los chats que no están silenciados
export const totalNoLeidos = (chats) => chats.reduce((n, c) => n + (c.silenciado ? 0 : c.noLeidos), 0);
export const globo = (n) => (n > 99 ? "99+" : n > 0 ? String(n) : "");

// ------------------------------------------------------------ el hilo: lo cifrado y el Walkie en orden de llegada
// cifrados: mensajes del cliente (de uno o varios directos con ese amigo); walkie: la bandeja del Walkie con él;
// cola: lo que espera salir. Regresa una sola lista por «t», con «walkie: true» en las notas del Walkie.
export function mezclarHilo({ cifrados = [], walkie = [], cola = [], borrados = [], desde = 0 } = {}) {
  const fuera = new Set(borrados);
  const todo = [
    ...cifrados.filter((m) => !fuera.has(m.id)),
    ...walkie.filter((m) => !fuera.has("wk:" + m.id) && m.t > desde).map((m) => ({ id: "wk:" + m.id, wid: m.id, tipo: "voz", walkie: true, mio: !!m.mio, t: m.t, dur: m.dur,
      forma: m.forma || [], oido: !!m.oido, hay_audio: m.hay_audio !== false, estado: "mandado" })),
    ...cola.map((c) => ({ ...c, mio: true, enCola: true, estado: c.estado === "fallo" ? "fallo" : "cola" })),
  ];
  return todo.map((m, i) => [m, i]).sort((x, y) => (x[0].t - y[0].t) || (x[1] - y[1])).map((x) => x[0]);
}

// Lo que se pinta: separadores por día, la línea que explica el Walkie (una vez por hilo, antes de su primera nota),
// la marca de «mensajes nuevos» y cada burbuja con su lugar en el bloque (sola, primera, media, última).
// abiertoT: cuándo se abrió el hilo. La raya de «mensajes nuevos» es de lo que estaba sin leer al abrir, no de lo que llega después.
export function armarLineas(msjs, { leidoT = 0, abiertoT = Infinity, directo = false, diaDe = (t) => new Date(t * 1000).toDateString() } = {}) {
  const lineas = [];
  let ant = null, diaAnt = null, walkieDicho = false, nuevosPuesto = false;
  const visibles = msjs.filter((m) => !(directo && m.tipo === "sistema" && ["creaste", "entraste", "entro", "nombre"].includes(m.que)));
  visibles.forEach((m, i) => {
    const dia = diaDe(m.t);
    if (dia !== diaAnt) { lineas.push({ clase: "dia", id: "d" + dia, t: m.t }); ant = null; diaAnt = dia; }
    if (!nuevosPuesto && leidoT && m.t > leidoT && m.t <= abiertoT && !m.mio && m.tipo !== "sistema") {
      const n = visibles.slice(i).filter((x) => !x.mio && x.tipo !== "sistema" && x.t <= abiertoT).length;
      if (i > 0) { lineas.push({ clase: "nuevos", id: "nuevos", n }); ant = null; }
      nuevosPuesto = true;
    }
    if (m.walkie && !walkieDicho) { lineas.push({ clase: "walkie_explica", id: "wkx" }); walkieDicho = true; ant = null; }
    if (m.tipo === "sistema") { lineas.push({ clase: "sistema", id: m.id, m }); ant = null; return; }
    const sig = visibles[i + 1];
    const pega = (a, b) => !!a && !!b && a.tipo !== "sistema" && b.tipo !== "sistema" && a.mio === b.mio && (a.mio || a.de === b.de)
      && !!a.walkie === !!b.walkie && Math.abs(b.t - a.t) < JUNTAS_S && diaDe(a.t) === diaDe(b.t);
    const conAnt = pega(ant, m);
    const conSig = pega(m, sig) && !(sig.walkie && !walkieDicho) && !(!nuevosPuesto && leidoT && sig.t > leidoT && sig.t <= abiertoT && !sig.mio);
    lineas.push({ clase: "burbuja", id: m.id, m, lugar: conAnt ? (conSig ? "media" : "ultima") : conSig ? "primera" : "sola", cabeza: !conAnt });
    ant = m;
  });
  return lineas;
}

// ------------------------------------------------------------ notificaciones sin contenido
export function textoNotificacion({ nombre = "", voz = false, mostrar = "nombre" } = {}) {
  return { titulo: mostrar === "nombre" && nombre ? nombre : "Ónix", cuerpo: voz ? "Nota de voz nueva" : "Mensaje nuevo" };
}

// ------------------------------------------------------------ la grabadora: del gesto al modo
// dx y dy del dedo desde donde empezó (px): a la izquierda cancela, hacia arriba pone el candado
export const CANCELA_PX = 110, CANDADO_PX = 70;
export function gestoGrabar(dx, dy) {
  if (dx <= -CANCELA_PX) return "cancelar";
  if (dy <= -CANDADO_PX && Math.abs(dx) < CANCELA_PX * 0.6) return "candado";
  return "grabando";
}
export const VELOCIDADES = [1, 1.5, 2];
export const siguienteVelocidad = (v) => VELOCIDADES[(VELOCIDADES.indexOf(v) + 1) % VELOCIDADES.length];

// vistos (2 dic 2026): ¿ya lo leyó? En un chat de dos, la otra cuenta; en un grupo, todas las demás. «g» es la vista
// del grupo de ese mensaje (lecturas: cuenta -> hasta qué hora leyó; cuentas: las demás que están en el grupo).
export function vistoPor(m, g) {
  if (!m || !m.mio || !g || !g.lecturas || m.estado !== "mandado") return [];
  return (g.cuentas || []).filter((c) => (g.lecturas[c] || 0) >= m.t - 0.01);
}
export function visto(m, g) {
  const quienes = vistoPor(m, g);
  return quienes.length > 0 && quienes.length === (g.cuentas || []).length;
}
// hasta qué hora ya leíste lo de los demás en un grupo (lo que se manda como visto)
export function hastaLeido(msjs) {
  let t = 0;
  for (const m of msjs || []) if (!m.mio && m.tipo !== "sistema" && !m.walkie && !m.enCola && m.t > t) t = m.t;
  return t;
}

// «Por Tor» (6.00): la nube contesta {tor: true} en /app/red cuando tu conexión con ella va por Tor (Cloudflare marca
// las salidas de Tor; ver docs/TOR.md). Cualquier otra respuesta, o un error (null), cuenta como «no»: no se enseña
// nada. El aviso breve sale solo la primera vez que se ve Tor en esta sesión de la app.
export const TOR_PASTILLA = "Por Tor";
export const TOR_AVISO = "Vas por Tor";
export const TOR_EXPLICA = "Tu conexión con tu nube va por la red Tor: tu compañía de internet no ve con quién hablas y tu nube no ve tu IP. Los mensajes van cifrados de punta a punta con o sin Tor.";
export const leerTor = (r) => !!(r && typeof r === "object" && r.tor === true);
export function siguienteTor(antes, r) {
  const tor = leerTor(r), avisado = !!(antes && antes.avisado);
  return { tor, avisado: avisado || tor, avisar: tor && !avisado };
}
