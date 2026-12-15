// Cliente MLS (RFC 9420) de los Grupos del Walkie: el cel es un miembro del grupo y todo lo que se manda va cifrado
// de extremo a extremo con ts-mls. El hub y la nube solo pasan paquetes que no pueden abrir (docs/GRUPOS.md).
//
// Cómo lo vive la persona: crea un grupo, comparte un código, aprueba a quien lo usó y platica (texto y notas de
// voz). Cada quien puede verificar a los demás en persona con su número de seguridad; mientras no, la app lo dice.
//
// Lo delicado (para quien lo revise):
// - Ciphersuite 0x0001 (X25519, AES-128-GCM, SHA-256, Ed25519). Nada de cripto propia para el protocolo.
// - Una llave de firma Ed25519 por dispositivo para todos sus KeyPackages: el número de seguridad (SHA-256 de esa
//   llave) es el mismo en todos los grupos. Credencial básica «cuenta:dispositivo».
// - Servicio de identidad: solo credenciales básicas con ese formato, y una hoja nunca cambia de identidad ni de
//   llave de firma. Que la cuenta de una credencial sea de verdad esa persona no se puede probar sin un servidor de
//   identidad: eso lo cubre la verificación en persona (todo dispositivo nuevo sale «sin verificar»).
// - Política de commits: solo se acepta un Commit de una cuenta admin, y solo con Add, Remove o Update. Las propuestas
//   sueltas se rechazan. Un Commit que no cumple o no se puede aplicar no truena nada: se avisa en el grupo y se sigue.
// - Los admins viven DENTRO del grupo (auditoría del cifrado, 1 dic 2026, M2), no en lo que diga /lista: quien crea es
//   el primer admin; quien entra recibe la lista en su Welcome (extensión del GroupInfo, firmada por quien lo metió);
//   nombrar a otro es un mensaje cifrado {"tipo": "admins"} de un admin. Si el servidor afirma un rol que este cel no
//   tiene en su estado, se ignora y se avisa en la plática. En un «directo» (dos cuentas) las dos son admins.
// - El id del grupo lo da el hub (16 bytes) y es el group_id de MLS: el hub lee los encabezados en claro y lo revisa.
// - El estado se guarda ANTES de mandar algo que gastó llaves (un mensaje o un commit): un reintento o un cierre a
//   medias nunca reutiliza una generación del árbol de secretos. Un commit en vuelo queda «pendiente» y se resuelve
//   al ver la bandeja (llegó el mismo: se aplica; llegó otro de la misma época: se usa el estado de rechazo de ts-mls).
// - Relleno: los mensajes van a múltiplos de 1 KB (campo «relleno» + el relleno de MLS) y las notas a múltiplos de
//   256 KB (voz.js): el servidor ve tamaños por escalones, no el largo exacto.
// - Todo cambio pasa por un candado (Web Locks entre pestañas): nunca dos cambios al estado a la vez.
import {
  getCiphersuiteImpl, generateSignatureKeyPair, generateKeyPackageWithKey, createGroup, joinGroup, createCommit,
  createApplicationMessage, processMessage, processKeyPackage, encode, decode, mlsMessageEncoder, mlsMessageDecoder,
  keyPackageEncoder, keyPackageDecoder, privateKeyPackageEncoder, privateKeyPackageDecoder, clientStateEncoder,
  clientStateDecoder, makeKeyPackageRef, defaultCredentialTypes, defaultProposalTypes, wireformats, protocolVersions,
  nodeTypes, defaultKeyRetentionConfig, defaultLifetimeConfig, defaultKeyPackageEqualityConfig, joinGroupWithExtensions,
  makeCustomExtension,
} from "ts-mls";
import { b64, deB64, b64url, deB64url, utf8, deUtf8, aleatorio, iguales, borrarBytes, sha256 } from "./bytes.js";
import { cifrarNota, descifrarNota } from "./voz.js";
import { ErrorAlmacen } from "./almacen.js";
import { siguienteEscucha, pausaTras, dormir } from "../escucha.js";

export const SUITE = "MLS_128_DHKEMX25519_AES128GCM_SHA256_Ed25519";
const PAQUETES_META = 10;               // cuántos KeyPackages se buscan tener en el hub (tope del hub: 20)
const PAQUETES_MINIMO = 4;              // por debajo de esto se reponen
const PAQUETES_TOPE_HUB = 20;
const PAQUETES_LOCALES_MAX = 40;        // privados guardados en el cel, por si el hub perdió la cuenta
const VIDA_PAQUETE_S = 30 * 86400;      // el hub borra los de más de 30 días; ts-mls acepta hasta 4 meses
const REVISAR_PAQUETES_S = 12 * 3600;
const COMMIT_DUDOSO_S = 120;            // un commit sin respuesta: después de esto, si no llegó, no llegó
const VUELO_MAX_S = 600;                // un mensaje sin confirmar más de 10 min: «no se mandó»
const INTENTOS = 4;                     // reintentos ante un 409 de época
const VUELTAS_MAX = 10;                 // «mas» de la bandeja: hasta 10 páginas seguidas por vuelta
const RELLENO = 1024;                   // los mensajes de aplicación miden múltiplos de esto
const MAX_TEXTO = 4000;
const MAX_FOTO = 5 * 1024 * 1024;        // una foto ya en JPEG (el hub guarda archivos de hasta 6 MB ya rellenos)
const MAX_NOMBRE = 60;
const MAX_MENSAJES = 2000;              // por grupo en el cel (además se borran solos con el tiempo del grupo)
const TTLS = [3600, 86400, 604800];
const TTL_DEFECTO = 604800;
const MAX_ADMINS = 50;                  // el tope de miembros de un grupo
// Extensión propia del GroupInfo (0xF000-0xFFFF es de uso privado en MLS): los admins y el tipo del grupo. Va dentro
// del Welcome, cifrada y firmada por quien armó el Commit: quien entra la lee ahí, no del servidor.
export const EXT_GRUPO = 0xf0a1;
const VUELTAS_ROL = 2;                  // vueltas seguidas con un rol que solo afirma el servidor antes de avisar
const RENOVAR_S = 7 * 86400;            // B7: cada cuánto la app de un admin renueva sola las llaves del grupo
const RENOVAR_REINTENTO_S = 3600;       // si no se pudo, no antes de una hora
const ENVIADOS_MAX = 200;               // B9: huellas de lo último que cifró este cel (para reconocerlo sin creerle al hub)
const TOLERANCIA_HORA_S = 600;          // la hora del remitente y la del servidor «difieren mucho» si pasan de esto

const RE_CUENTA = /^[A-Za-z0-9_-]{1,64}$/;
const RE_DISPOSITIVO = /^[A-Za-z0-9_-]{16,64}$/;
const RE_GRUPO = /^[A-Za-z0-9_-]{22}$/;
const RE_BLOB = /^[A-Za-z0-9_-]{1,128}$/;
const RE_ID = /^[A-Za-z0-9_-]{8,40}$/;
const RE_ACK = /^[A-Za-z0-9_-]{1,64}$/;
const RE_VERIFICAR = /^ONIX-VERIFICAR:1:([A-Za-z0-9_-]{1,64}):([A-Za-z0-9_-]{16,64}):([A-Za-z0-9_-]{43})$/;

// Los textos para la persona: cortos, sin tecnicismos (CLAUDE.md)
export class ErrorGrupos extends Error {
  constructor(mensaje, codigo = "") { super(mensaje); this.codigo = codigo; }
}
const usuario = (m, codigo) => new ErrorGrupos(m, codigo);

const ahora = () => Date.now() / 1000;
const nuevoId = () => b64url(aleatorio(12));

// ------------------------------------------------------------ ts-mls: la suite, la identidad y la configuración
let _suite = null;
const suite = () => (_suite ||= getCiphersuiteImpl(SUITE));

// «cuenta:dispositivo» de una credencial básica, o null si no trae ese formato
export function identidadDe(cred) {
  if (!cred || cred.credentialType !== defaultCredentialTypes.basic || !(cred.identity instanceof Uint8Array)) return null;
  let t;
  try { t = deUtf8(cred.identity); } catch (e) { return null; }
  const i = t.indexOf(":");
  if (i < 0) return null;
  const cuenta = t.slice(0, i), dispositivo = t.slice(i + 1);
  return RE_CUENTA.test(cuenta) && RE_DISPOSITIVO.test(dispositivo) ? { cuenta, dispositivo } : null;
}

// El servicio de identidad que ts-mls consulta por cada hoja nueva o cambiada (al entrar, en Add, Update y commits)
export const servicioIdentidad = {
  batchSize: 64,
  async validateCredentialBatch(lotes) {
    for (const lote of lotes) {
      for (const it of lote) {
        const id = identidadDe(it.credential);
        if (!id) return { kind: "error", error: "credencial con formato inválido" };
        if (!(it.signaturePublicKey instanceof Uint8Array) || it.signaturePublicKey.length !== 32) return { kind: "error", error: "llave de firma rara" };
        if (it.oldCredential) {
          const viejo = identidadDe(it.oldCredential.credential);
          if (!viejo || viejo.cuenta !== id.cuenta || viejo.dispositivo !== id.dispositivo) return { kind: "error", error: "una hoja no puede cambiar de identidad" };
          if (!iguales(it.oldCredential.signaturePublicKey, it.signaturePublicKey)) return { kind: "error", error: "una hoja no puede cambiar de llave de firma" };
        }
      }
    }
    return { kind: "ok" };
  },
};

// Relleno hasta 1 KB: casi todos los textos y las notas de voz se ven del mismo tamaño desde el servidor
// B6 (auditoría del cifrado): se guardan menos llaves viejas que de fábrica (4 épocas y 10 generaciones). El hub ya
// rechaza con 409 lo de una época vieja y la app procesa en orden: basta 1 época atrás y 4 generaciones saltadas.
const CONFIG = {
  keyRetentionConfig: { ...defaultKeyRetentionConfig, retainKeysForEpochs: 1, retainKeysForGenerations: 4 },
  lifetimeConfig: defaultLifetimeConfig,
  keyPackageEqualityConfig: defaultKeyPackageEqualityConfig,
  paddingConfig: { kind: "padUntilLength", padUntilLength: 1024 },
};
export async function contexto() {
  return { cipherSuite: await suite(), authService: servicioIdentidad, clientConfig: CONFIG };
}

export const estadoDe = (bytes) => decode(clientStateDecoder, bytes);
const aBytes = (st) => encode(clientStateEncoder, st);
const mensajeDe = (bytes) => { try { return decode(mlsMessageDecoder, bytes); } catch (e) { return null; } };
const aMensaje = (m) => encode(mlsMessageEncoder, m);

// las hojas del árbol: { hoja, cuenta, dispositivo, pub }
export function hojas(st) {
  const fuera = [];
  st.ratchetTree.forEach((n, i) => {
    if (i % 2 === 0 && n && n.nodeType === nodeTypes.leaf) {
      const id = identidadDe(n.leaf.credential);
      if (id) fuera.push({ hoja: i / 2, ...id, pub: n.leaf.signaturePublicKey });
    }
  });
  return fuera;
}
const cuentasDe = (st) => new Set(hojas(st).map((h) => h.cuenta));
const epocaDe = (m) => (m.wireformat === wireformats.mls_private_message ? m.privateMessage.epoch
  : m.wireformat === wireformats.mls_public_message ? m.publicMessage.content.epoch : null);
const grupoDeMensaje = (m) => (m.wireformat === wireformats.mls_private_message ? m.privateMessage.groupId
  : m.wireformat === wireformats.mls_public_message ? m.publicMessage.content.groupId : null);

// ------------------------------------------------------------ número de seguridad
// SHA-256 de la llave pública de firma, como entero, módulo 10^60, en 12 grupos de 5 dígitos (unos 199 bits)
export async function numeroSeguridad(pub) {
  const h = await sha256(pub);
  let n = 0n;
  for (const x of h) n = (n << 8n) | BigInt(x);
  return (n % 10n ** 60n).toString().padStart(60, "0").match(/.{5}/g);
}
export async function codigoVerificar(cuenta, dispositivo, pub) {
  return `ONIX-VERIFICAR:1:${cuenta}:${dispositivo}:${b64url(await sha256(pub))}`;
}

// ------------------------------------------------------------ contenido de los mensajes (lo que va dentro de MLS)
export function limpiarNombre(t) {
  return String(t || "").replace(/[\u0000-\u001f\u007f]/g, " ").replace(/\s+/g, " ").trim().slice(0, MAX_NOMBRE);
}
function deB64Largo(t, n) {
  try { const b = deB64(t); return b.length === n ? b : null; } catch (e) { return null; }
}
const limpiarCuentas = (l) => (Array.isArray(l) ? [...new Set(l.filter((c) => typeof c === "string" && RE_CUENTA.test(c)))].slice(0, MAX_ADMINS) : []);
// lo que dice el Welcome sobre el grupo (EXT_GRUPO): { admins, tipo }, o null si no la trae (un admin con la app de antes)
export function leerExtGrupo(extensiones) {
  const e = (extensiones || []).find((x) => x && x.extensionType === EXT_GRUPO);
  if (!e) return null;
  try {
    const j = JSON.parse(deUtf8(e.extensionData));
    return { admins: limpiarCuentas(j && j.admins), tipo: j && j.tipo === "directo" ? "directo" : "grupo" };
  } catch (x) { return null; }
}
const extGrupo = (admins, tipo) => makeCustomExtension({ extensionType: EXT_GRUPO,
  extensionData: utf8(JSON.stringify({ admins: [...admins].slice(0, MAX_ADMINS), tipo: tipo === "directo" ? "directo" : "grupo" })) });

// El «sobre» de todo mensaje de aplicación, dentro de lo cifrado (auditoría del cifrado, 1 dic 2026, M4):
// - n: el consecutivo de ese cel en ese grupo (1, 2, 3...). Si llega el 7 después del 5, el 6 se perdió o alguien lo
//   soltó: MLS firma cada mensaje, pero no dice que estén todos.
// - t: la hora del remitente. La del servidor (m.t) va en claro y la puede cambiar; antes era la única.
export function leerSobre(bytes) {
  let c;
  try { c = JSON.parse(deUtf8(bytes)); } catch (e) { return {}; }
  if (!c || typeof c !== "object" || Array.isArray(c)) return {};
  return { n: Number.isSafeInteger(c.n) && c.n >= 1 ? c.n : undefined, tr: typeof c.t === "number" && Number.isFinite(c.t) && c.t > 0 ? c.t : undefined };
}
// Las horas de un mensaje que llega. tr: la del remitente (cifrada); tHub: la del servidor; llego: el reloj de este cel.
// - t (para pintar): la del remitente; la del servidor solo de respaldo. Nunca en el futuro de este cel.
// - tb (para el borrado local): si las dos se parecen, la del remitente. Si difieren mucho, alguno de los dos miente
//   o trae mal el reloj: gana la más conservadora, la más tardía (un servidor que atrasa su hora ya no adelanta el
//   borrado, ni un remitente con el reloj atrasado). Y nunca después de cuando llegó: nada vive en este cel más que
//   el tiempo del grupo desde que se recibió.
export function horasDe(tr, tHub, llego) {
  const hayR = Number.isFinite(tr) && tr > 0, hayH = Number.isFinite(tHub) && tHub > 0;
  const t = Math.min(hayR ? tr : hayH ? tHub : llego, llego + 60);
  const tb = hayR && hayH ? (Math.abs(tr - tHub) <= TOLERANCIA_HORA_S ? tr : Math.max(tr, tHub)) : hayR ? tr : hayH ? tHub : llego;
  return { t, tb: Math.min(tb, llego) };
}

// Lo que llega de otro miembro: solo los tipos del contrato, con sus campos revisados. Lo demás se ignora.
export function leerContenido(bytes) {
  let c;
  try { c = JSON.parse(deUtf8(bytes)); } catch (e) { return null; }
  if (!c || typeof c !== "object" || Array.isArray(c)) return null;
  const id = typeof c.id === "string" && RE_ID.test(c.id) ? c.id : null;
  if (c.tipo === "texto" && typeof c.texto === "string" && c.texto.trim()) return { tipo: "texto", texto: c.texto.slice(0, MAX_TEXTO), id };
  if (c.tipo === "nombre" && typeof c.nombre === "string") return { tipo: "nombre", nombre: limpiarNombre(c.nombre), id };
  if (c.tipo === "admins") {
    const admins = limpiarCuentas(c.admins);
    return admins.length ? { tipo: "admins", admins, id } : null;
  }
  if (c.tipo === "voz") {
    if (typeof c.blob !== "string" || !RE_BLOB.test(c.blob)) return null;
    if (typeof c.llave !== "string" || !deB64Largo(c.llave, 32) || typeof c.iv !== "string" || !deB64Largo(c.iv, 12)) return null;
    const dur = Number(c.dur);
    if (!(dur > 0 && dur <= 120)) return null;
    const forma = Array.isArray(c.forma) ? c.forma.slice(0, 128).map((x) => Math.max(0, Math.min(100, Math.round(Number(x) || 0)))) : [];
    return { tipo: "voz", blob: c.blob, llave: c.llave, iv: c.iv, dur: Math.round(dur * 10) / 10, forma, mime: "audio/wav", id };
  }
  // «Borrar para todos» (2 dic 2026): los ids de mensajes propios. Cada cel solo lo aplica a mensajes de esa misma cuenta.
  if (c.tipo === "borrar") {
    const ids = Array.isArray(c.ids) ? [...new Set(c.ids.filter((x) => typeof x === "string" && RE_ID.test(x)))].slice(0, MAX_BORRAR) : [];
    return ids.length ? { tipo: "borrar", ids, id } : null;
  }
  // visto: hasta qué hora (la de cada mensaje, como la trae quien lo leyó) ya se leyó el chat
  if (c.tipo === "visto") {
    const hasta = Number(c.hasta);
    return Number.isFinite(hasta) && hasta > 0 ? { tipo: "visto", hasta, id } : null;
  }
  // foto: JPEG cifrado aparte (igual que una nota), su llave aquí, y una miniatura borrosa para pintar mientras baja
  if (c.tipo === "foto") {
    if (typeof c.blob !== "string" || !RE_BLOB.test(c.blob)) return null;
    if (typeof c.llave !== "string" || !deB64Largo(c.llave, 32) || typeof c.iv !== "string" || !deB64Largo(c.iv, 12)) return null;
    const ancho = Math.round(Number(c.ancho)), alto = Math.round(Number(c.alto));
    if (!(ancho > 0 && ancho <= 8000 && alto > 0 && alto <= 8000)) return null;
    const mini = typeof c.mini === "string" && c.mini.length <= MAX_MINI && /^[A-Za-z0-9+/=]*$/.test(c.mini) ? c.mini : "";
    return { tipo: "foto", blob: c.blob, llave: c.llave, iv: c.iv, ancho, alto, mini, mime: "image/jpeg", id };
  }
  return null;
}
const MAX_BORRAR = 50, MAX_MINI = 6000;
// lo que no es una burbuja de la plática: avisos del grupo, vistos y borrados
const SIN_BURBUJA = new Set(["nombre", "admins", "borrar", "visto"]);
// lo que no suena como mensaje nuevo en el teléfono de nadie (el hub no lo cuenta en sus avisos)
const CALLADO = new Set(["borrar", "visto"]);
// lo que queda de un mensaje borrado: quién y cuándo, nada de su contenido
export function borradoDe(m) {
  return { id: m.id, tipo: "borrado", de: m.de, dispositivo: m.dispositivo, mio: m.mio, t: m.t, tb: m.tb, r: m.r, seq: m.seq, n: m.n, estado: m.estado === "mandando" ? "mandado" : m.estado };
}

// el Welcome de un commit, partido en uno por dispositivo (cada uno con solo su secreto): igual de válido en MLS y
// el hub no puede darle a uno el secreto de otro
async function partirWelcome(welcome, porDispositivo) {
  const impl = await suite(), fuera = [];
  for (const { dispositivo, paquete } of porDispositivo) {
    const ref = await makeKeyPackageRef(paquete, impl.hash);
    const secreto = welcome.welcome.secrets.find((s) => iguales(s.newMember, ref));
    if (!secreto) throw new Error("Welcome sin el secreto de un dispositivo");
    const uno = { ...welcome, welcome: { ...welcome.welcome, secrets: [secreto] } };
    fuera.push({ dispositivo, datos: b64(aMensaje(uno)) });
  }
  return fuera;
}

// Un candado por cliente; en el navegador, además, uno por origen con Web Locks (dos pestañas no procesan la misma
// bandeja a la vez: la segunda vería mensajes cuyas llaves ya se gastaron)
function crearFila(nombre) {
  let cola = Promise.resolve();
  const locks = nombre && typeof navigator !== "undefined" && navigator.locks;
  return (fn) => {
    const correr = () => (locks ? navigator.locks.request(nombre, () => fn()) : fn());
    const p = cola.then(correr, correr);
    cola = p.catch(() => {});
    return p;
  };
}

// lo que va dentro de MLS, con relleno hasta el siguiente múltiplo de 1 KB (quien lo recibe ignora «relleno»)
export function conRelleno(contenido) {
  const largo = utf8(JSON.stringify({ ...contenido, relleno: "" })).length;
  return JSON.stringify({ ...contenido, relleno: " ".repeat(Math.ceil(largo / RELLENO) * RELLENO - largo) });
}

// la huella corta de un paquete cifrado (para reconocer los propios)
const huellaDe = async (bytes) => b64url(await sha256(bytes)).slice(0, 22);

const sistema = (que, extra = {}) => ({ id: "s" + nuevoId(), tipo: "sistema", que, t: ahora(), ...extra });
const vacio = (id) => ({
  id, estado: null, activo: "activo", seq: 0, propios: [], pendiente: null, enVuelo: [], nombre: "", ttl: TTL_DEFECTO,
  nombres: {}, desdeEpoca: 0, leidoT: ahora(), creado: ahora(), motivo: "", atrasado: false, reintento: 0,
  // M2: «admins» (cuentas) y «tipo» ("grupo" o "directo") son del estado de este cel, no de /lista. Sin «admins»
  // (undefined) es un grupo guardado antes de 5.91: la primera vez se toma lo que diga el hub y de ahí ya no.
  tipo: "", rolesDudosos: {}, rolesAvisados: [],
});
const motivoDe = (e) => (e && e.datos && typeof e.datos === "object" ? e.datos.motivo || "" : "");

// ------------------------------------------------------------ el cliente
// api: las rutas del hub (api.js o el hub falso de las pruebas). almacen: almacen.js.
export function crearCliente({ api, almacen, candado = "onix-grupos", log = (...a) => console.warn("Grupos:", ...a) } = {}) {
  const fila = crearFila(candado);
  const oyentes = new Set();
  let disp = null;                 // { id, cuenta, firma: {signKey, publicKey}, revisadas, registrado }
  let hub = null;                  // la última lista: { t, grupos: Map(id -> grupo del hub) }
  let vista = { listo: false, grupos: [] };
  let escuchas = 0, corriendo = false;
  let reinicio = false;            // B3: lo guardado ya no se pudo abrir y este cel empezó de cero (se avisa una vez)
  const sinPedir = new Set();      // B8: grupos de los que llegó un Welcome que este cel no pidió (no se entra solo)

  const avisar = () => { for (const f of oyentes) { try { f(vista); } catch (e) { /* una pantalla que ya no está */ } } };
  const leerGrupo = (id) => almacen.leer("grupo:" + id);
  const leerMsjs = async (id) => (await almacen.leer("msjs:" + id)) || [];
  const delHub = (id) => (hub && hub.grupos.get(id)) || null;
  // El nombre lo pone el hub: sirve para mostrar, nunca para decidir quién es alguien (para eso, el número)
  const nombreDe = (g, cuenta) => {
    if (disp && cuenta === disp.cuenta) return "Tú";
    const h = delHub(g.id);
    const m = h && [...(h.miembros || []), ...(h.pendientes || []), ...(h.por_quitar || [])].find((x) => x.cuenta === cuenta);
    return (m && m.nombre) || (g.nombres[cuenta] && g.nombres[cuenta].nombre) || "Alguien";
  };
  // el borrado local usa «tb» (M4: la hora cifrada del remitente, con la del servidor de respaldo; ver horasDe)
  function podar(g, msjs) {
    const corte = ahora() - (TTLS.includes(g.ttl) ? g.ttl : TTL_DEFECTO);
    const quedan = msjs.filter((m) => (m.tb ?? m.t) >= corte);
    return quedan.length > MAX_MENSAJES ? quedan.slice(-MAX_MENSAJES) : quedan;
  }
  const guardar = (g, msjs, extra = {}) => {
    if (msjs) g.v = (g.v || 0) + 1;                                 // la pantalla del chat vuelve a leer solo si cambió
    return almacen.guardarVarios({ ["grupo:" + g.id]: g, ...(msjs ? { ["msjs:" + g.id]: podar(g, msjs) } : {}), ...extra });
  };
  // un aviso de sistema que no se repite si el último ya es el mismo (que un grupo atorado no llene la plática)
  const avisoUnaVez = (msjs, que, extra) => {
    const ult = [...msjs].reverse().find((m) => m.tipo === "sistema");
    if (!ult || ult.que !== que) msjs.push(sistema(que, extra));
  };

  // ---------------------------------------------------------- el dispositivo y sus KeyPackages
  const credencial = () => ({ credentialType: defaultCredentialTypes.basic, identity: utf8(`${disp.cuenta}:${disp.id}`) });

  async function _cargarDispositivo() {
    if (typeof crypto === "undefined" || !crypto.subtle) throw usuario("Los grupos necesitan que la app abra con https.", "https");
    let d = null;
    try { d = await almacen.leer("dispositivo"); } catch (e) {
      // B3 (auditoría del cifrado): solo se empieza de cero si la llave del almacén de verdad ya no abre lo guardado
      // (ErrorAlmacen: se borró una parte de los datos del navegador). Un fallo pasajero al leer (la base ocupada,
      // el cel sin espacio) no borra nada: se avisa y se vuelve a intentar al abrir otra vez.
      if (!(e instanceof ErrorAlmacen)) {
        log("no se pudo leer lo guardado de los grupos (no se borra nada)", e && e.message);
        throw usuario("No se pudo leer lo guardado de los grupos en este cel. Cierra la app y vuelve a abrirla.", "almacen");
      }
      log("lo guardado no se pudo abrir, este cel empieza como dispositivo nuevo", e.message);
      await almacen.borrarTodo();
      reinicio = true;                                                // la pantalla lo avisa (vista.reinicio)
    }
    const yo = await api.yo();
    if (!yo || !RE_CUENTA.test(yo.id || "")) throw usuario("El Walkie no contesta. Intenta en un momento.");
    if (d && d.cuenta !== yo.id) {
      log("la cuenta del Walkie cambió: este cel empieza como dispositivo nuevo");
      await almacen.borrarTodo();
      d = null;
    }
    if (!d) {
      const firma = await generateSignatureKeyPair(await suite());
      d = { id: b64url(aleatorio(16)), cuenta: yo.id, firma, creado: ahora(), revisadas: 0, registrado: false };
      await almacen.guardar("dispositivo", d);
    }
    disp = d;
  }

  async function _nuevoPaquete() {
    const impl = await suite();
    const t = BigInt(Math.floor(ahora()));
    const { publicPackage, privatePackage } = await generateKeyPackageWithKey({
      credential: credencial(), signatureKeyPair: disp.firma, cipherSuite: impl,
      lifetime: { notBefore: t - 3600n, notAfter: t + BigInt(VIDA_PAQUETE_S) },   // una hora atrás por relojes chuecos
    });
    const ref = await makeKeyPackageRef(publicPackage, impl.hash);
    return {
      clave: "kp:" + b64url(ref),
      reg: { pub: encode(keyPackageEncoder, publicPackage), priv: encode(privateKeyPackageEncoder, privatePackage), vence: ahora() + VIDA_PAQUETE_S },
      publicPackage, privatePackage,
    };
  }

  // Repone los KeyPackages del hub (que también registra el dispositivo: sin eso la bandeja da 404). Cada uno sirve
  // una vez. El hub dice cuántos le quedan («total»; con [] solo pregunta). Los privados se guardan ANTES de subir.
  async function _reponerPaquetes({ forzar = false } = {}) {
    const t = ahora();
    if (!forzar && disp.registrado && t - disp.revisadas < REVISAR_PAQUETES_S) return;   // cada 12 h, o al gastar uno
    let locales = 0;
    const vencidos = [];
    for (const k of await almacen.claves("kp:")) {
      const r = await almacen.leer(k);
      if (!r || r.vence < t) vencidos.push(k); else locales++;
    }
    if (vencidos.length) await almacen.borrar(vencidos);
    let total = null;
    if (disp.registrado) {
      try {
        const r = await api.llaves({ dispositivo: disp.id, paquetes: [] });
        if (Number.isInteger(r && r.total)) total = r.total;
      } catch (e) {
        if (e.status === 404) disp.registrado = false;
        else { log("no se pudo preguntar cuántas llaves quedan", e.message); if (!forzar) return; }
      }
    }
    const hay = total ?? 0;
    if (!forzar && disp.registrado && total !== null && hay >= PAQUETES_MINIMO) {
      disp.revisadas = t; await almacen.guardar("dispositivo", disp); return;
    }
    let n = Math.max(forzar ? 3 : 0, PAQUETES_META - hay);
    n = Math.min(n, PAQUETES_TOPE_HUB - hay, PAQUETES_LOCALES_MAX - locales);
    if (n <= 0) { disp.revisadas = t; await almacen.guardar("dispositivo", disp); return; }
    const nuevos = [];
    for (let i = 0; i < n; i++) nuevos.push(await _nuevoPaquete());
    await almacen.guardarVarios(Object.fromEntries(nuevos.map((p) => [p.clave, p.reg])));
    const paquetes = nuevos.map((p) => b64(aMensaje({ wireformat: wireformats.mls_key_package, version: protocolVersions.mls10, keyPackage: p.publicPackage })));
    nuevos.forEach((p) => borrarBytes(p.privatePackage.initPrivateKey, p.privatePackage.hpkePrivateKey));
    try {
      await api.llaves({ dispositivo: disp.id, paquetes });
      disp.registrado = true; disp.revisadas = t;
    } catch (e) {
      log("no se pudieron subir las llaves nuevas", e.message);
      if (forzar || !disp.registrado) throw usuario("No se pudieron preparar tus llaves. Revisa tu conexión.", "conexion");
    } finally {
      await almacen.guardar("dispositivo", disp);
    }
  }

  // ---------------------------------------------------------- llaves vistas (TOFU) y avisos de cambio
  // Todo dispositivo nuevo queda «sin verificar». Si alguien que ya conocíamos aparece con otra llave, sale aviso.
  // Los demás cels de la cuenta propia se tratan igual que los de cualquiera (auditoría del cifrado, M1): solo esta
  // persona sabe cuántos cels tiene, así que un cel de su cuenta que este cel no conoce se le avisa siempre.
  async function _revisarLlaves(g, st, nuevos) {
    const llaves = (await almacen.leer("llaves")) || {};
    let cambio = false;
    for (const h of hojas(st)) {
      if (h.cuenta === disp.cuenta && h.dispositivo === disp.id) continue;
      const propia = h.cuenta === disp.cuenta;
      const pub = b64(h.pub), rec = llaves[h.cuenta];
      if (!rec && !propia) { llaves[h.cuenta] = { [h.dispositivo]: { pub, verificado: false, desde: ahora() } }; cambio = true; continue; }
      const d = rec && rec[h.dispositivo];
      if (d && d.pub === pub) continue;
      // otro cel, datos borrados o alguien haciéndose pasar por esa persona: su verificación empieza de cero
      llaves[h.cuenta] = { ...(rec || {}), [h.dispositivo]: { pub, verificado: false, desde: ahora() } };
      cambio = true;
      nuevos.push(propia ? sistema("cel_propio", { cuenta: h.cuenta, dispositivo: h.dispositivo })
        : sistema("llave", { cuenta: h.cuenta, nombre: nombreDe(g, h.cuenta) }));
    }
    if (cambio) await almacen.guardar("llaves", llaves);
  }
  const _verificada = (llaves, h) => {
    const rec = llaves[h.cuenta] && llaves[h.cuenta][h.dispositivo];
    return !!(rec && rec.verificado && rec.pub === b64(h.pub));
  };
  // por cuenta: ¿todos sus cels están verificados? La cuenta propia entra si tiene otro cel además de este
  function _verificados(st, llaves) {
    const porCuenta = {};
    for (const h of hojas(st)) {
      if (disp && h.cuenta === disp.cuenta && h.dispositivo === disp.id) continue;
      porCuenta[h.cuenta] = (porCuenta[h.cuenta] ?? true) && _verificada(llaves, h);
    }
    return porCuenta;
  }

  // los «entró» y «salió» los saca cada app al procesar un commit (el servidor no los sabe)
  function _cambiosDeGente(g, antes, despues, nuevos) {
    const a = cuentasDe(antes), d = cuentasDe(despues);
    // con cuántos cels entra cada quien: si alguien con un solo cel aparece con dos, uno no es suyo
    for (const c of d) if (!a.has(c)) nuevos.push(sistema("entro", { cuenta: c, nombre: nombreDe(g, c), cels: hojas(despues).filter((h) => h.cuenta === c).length }));
    for (const c of a) if (!d.has(c)) nuevos.push(sistema("salio", { cuenta: c, nombre: nombreDe(g, c) }));
  }

  // ---------------------------------------------------------- quién es admin (según este cel) y la política de commits
  // Los admins según el estado de este cel (M2). En un directo, sus dos cuentas; si un directo llegara a tener más
  // de dos, nadie (y entonces no se acepta ningún cambio).
  function adminsDe(g, st) {
    const enArbol = cuentasDe(st);
    if (g.tipo === "directo") return enArbol.size <= 2 ? enArbol : new Set();
    return new Set((g.admins || []).filter((c) => enArbol.has(c)));
  }
  // Un grupo guardado antes de 5.91 (sin «admins») o que todavía no sabe su tipo: se toma UNA vez lo que dice el hub.
  // De ahí en adelante manda el estado. Regresa true si cambió algo.
  function _ponerPapeles(g) {
    const h = delHub(g.id);
    if (!h || !g.estado) return false;
    let cambio = false;
    if (!g.tipo) { g.tipo = h.tipo === "directo" ? "directo" : "grupo"; cambio = true; }
    if (!Array.isArray(g.admins)) {
      const enArbol = cuentasDe(estadoDe(g.estado));
      g.admins = limpiarCuentas((h.miembros || []).filter((m) => m && m.rol === "admin").map((m) => m.cuenta)).filter((c) => enArbol.has(c));
      cambio = true;
    }
    if (!g.rolesDudosos) { g.rolesDudosos = {}; g.rolesAvisados = []; cambio = true; }
    return cambio;
  }
  // nota.quien: la hoja de quien mandó el Commit aceptado (para avisar si vino de un cel sin verificar)
  function _politica(g, st, nota = {}) {
    const admins = adminsDe(g, st), hs = hojas(st), cuentas = cuentasDe(st);
    return (entrante) => {
      if (entrante.kind !== "commit") return "reject";                  // nadie del grupo manda propuestas sueltas
      const quien = hs.find((y) => y.hoja === entrante.senderLeafIndex);
      if (!quien || !admins.has(quien.cuenta)) return "reject";        // solo un admin cambia el grupo
      const despues = new Set(cuentas);
      for (const p of entrante.proposals) {
        const tipo = p.proposal.proposalType;
        if (tipo !== defaultProposalTypes.add && tipo !== defaultProposalTypes.remove && tipo !== defaultProposalTypes.update) return "reject";
        if (tipo === defaultProposalTypes.add) {
          const id = identidadDe(p.proposal.add && p.proposal.add.keyPackage && p.proposal.add.keyPackage.leafNode.credential);
          if (!id) return "reject";
          despues.add(id.cuenta);
        }
      }
      if (g.tipo === "directo" && despues.size > 2) return "reject";    // un directo nunca pasa de sus dos cuentas
      nota.quien = quien;
      return "accept";
    };
  }

  // ---------------------------------------------------------- unirse con un Welcome
  // Regresa true si el Welcome ya no sirve para nada más (se usó, ya estábamos o no es para este cel): se confirma.
  async function _unirseConWelcome(w) {
    if (!w || !RE_GRUPO.test(w.grupo || "") || typeof w.datos !== "string") return true;
    const previo = await leerGrupo(w.grupo);
    if (previo && previo.estado) return true;                         // ya estamos adentro
    // B8 (auditoría del cifrado): un Welcome solo mete a este cel a un grupo que este cel pidió (quedó «pendiente» al
    // usar un código o al tocar «Entrar con este cel»). La otra puerta es un directo: lo abre un amigo sin código, así
    // que se acepta si el hub lo lista como directo Y el Welcome, firmado por quien lo armó, dice lo mismo y trae solo
    // dos cuentas. Lo demás no se abre ni se confirma: se queda en el hub (7 días) por si la persona decide entrar.
    const pidio = !!(previo && previo.activo === "pendiente");
    const hubDirecto = (delHub(w.grupo) || {}).tipo === "directo";
    if (!pidio && !hubDirecto) {
      if (!sinPedir.has(w.grupo)) log("llegó un Welcome de un grupo que este cel no pidió: no se entra solo");
      sinPedir.add(w.grupo);
      return false;
    }
    let crudo;
    try { crudo = deB64(w.datos); } catch (e) { return true; }
    const m = mensajeDe(crudo);
    if (!m || m.wireformat !== wireformats.mls_welcome) return true;
    const ctx = await contexto();
    for (const s of m.welcome.secrets) {
      const clave = "kp:" + b64url(s.newMember);
      const kp = await almacen.leer(clave);
      if (!kp) continue;
      const paquete = decode(keyPackageDecoder, kp.pub), privado = decode(privateKeyPackageDecoder, kp.priv);
      let st, ext;
      try {
        const r = await joinGroupWithExtensions({ context: ctx, welcome: m.welcome, keyPackage: paquete, privateKeys: privado });
        st = r.state; ext = leerExtGrupo(r.groupInfoExtensions);
      } catch (e) {
        log("un Welcome no se pudo abrir", e.message);
        continue;
      }
      // el hub dice de qué grupo es el Welcome, pero manda lo que trae adentro (firmado por quien lo armó)
      const yo = hojas(st).find((x) => x.hoja === st.privatePath.leafIndex);
      if (b64url(st.groupContext.groupId) !== w.grupo || !yo || yo.cuenta !== disp.cuenta || yo.dispositivo !== disp.id) {
        log("un Welcome traía otro grupo u otra identidad: se ignora");
        continue;
      }
      if (!pidio && !(ext && ext.tipo === "directo" && cuentasDe(st).size === 2)) {
        log("un Welcome decía ser de un chat de dos y no lo era: se ignora");
        sinPedir.add(w.grupo);
        return false;
      }
      sinPedir.delete(w.grupo);
      const g = { ...vacio(w.grupo), ...(previo ? { nombre: previo.nombre, nombres: previo.nombres } : {}), estado: aBytes(st),
        desdeEpoca: Number(st.groupContext.epoch), seq: Number.isSafeInteger(w.seq) ? w.seq : 0, creado: ahora(), leidoT: 0 };
      const h = delHub(w.grupo);
      if (h && TTLS.includes(h.ttl)) g.ttl = h.ttl;
      // M2: quién es admin lo dice el Welcome (lo firmó quien nos metió), no el servidor. Sin esa extensión (un admin
      // con la app de antes) queda sin decidir y _ponerPapeles toma, una sola vez, lo que diga el hub.
      if (ext) {
        const enArbol = cuentasDe(st);
        g.tipo = ext.tipo === "directo" && enArbol.size <= 2 ? "directo" : "grupo";
        g.admins = ext.admins.filter((c) => enArbol.has(c));
      } else { g.tipo = ""; delete g.admins; }
      const nuevos = [sistema("entraste")];
      await _revisarLlaves(g, st, nuevos);
      await guardar(g, nuevos);
      await almacen.borrar(clave);
      borrarBytes(privado.initPrivateKey);
      disp.revisadas = 0;                                             // se gastó un paquete: revisar si hay que reponer
      return true;
    }
    return !previo;                                                   // sin llave para él: nunca va a servir
  }

  // ---------------------------------------------------------- un mensaje de la bandeja
  // Regresa el estado nuevo (o el mismo). Cambia g (pendiente, avisos...) y agrega a msjs.
  async function _uno(g, st, m, msjs, ctx, gastados) {
    let datos;
    try { datos = deB64(m.datos); } catch (e) { return st; }           // algo roto del hub: se salta, no atora el grupo
    // lo que mandó este mismo cel: ya se aplicó al mandarlo (y ts-mls no deja abrir lo propio)
    const i = g.propios.indexOf(m.seq);
    if (i >= 0) { g.propios.splice(i, 1); return st; }
    const v = g.enVuelo.findIndex((x) => x.datos === m.datos);
    if (v >= 0) {
      const local = msjs.find((x) => x.id === g.enVuelo[v].id && x.mio);
      if (local) { local.seq = m.seq; local.estado = "mandado"; }
      g.enVuelo.splice(v, 1);
      return st;
    }
    if (g.pendiente && iguales(datos, deB64(g.pendiente.datos))) {    // nuestro commit sí llegó
      const nuevo = estadoDe(deB64(g.pendiente.nuevo));
      g.pendiente = null;
      return _trasCommit(g, st, nuevo, msjs);
    }
    const msg = mensajeDe(datos);
    if (!msg || (msg.wireformat !== wireformats.mls_private_message && msg.wireformat !== wireformats.mls_public_message)) return st;
    if (!iguales(grupoDeMensaje(msg), st.groupContext.groupId)) return st;
    const epoca = epocaDe(msg), actual = st.groupContext.epoch;
    const esCommit = m.tipo === "handshake";
    if (epoca > actual) {
      // se perdió un Commit (se borró por el tiempo del grupo o no se pudo aplicar): ya no se puede abrir lo nuevo
      if (!g.atrasado) log(`grupo ${g.id}: llegó la época ${epoca} y este cel va en la ${actual}`);
      g.atrasado = true;
      avisoUnaVez(msjs, "atrasado", { t: Number(m.t) || ahora(), seq: m.seq });
      return st;
    }
    if (g.pendiente && esCommit && epoca === actual) {                // ganó el commit de alguien más
      st = estadoDe(deB64(g.pendiente.rechazo));
      g.pendiente = null;
    }
    if (epoca < actual && esCommit) return st;                       // viejo, o de antes de que entráramos
    if (epoca < BigInt(g.desdeEpoca)) return st;
    let r;
    const nota = {};
    try {
      r = await processMessage({ context: ctx, state: st, message: msg, callback: _politica(g, st, nota) });
    } catch (e) {
      // Uno nuestro de otro intento no se puede abrir (MLS no deja abrir lo propio) y no es noticia. Pero eso se sabe
      // por la huella de lo que este cel cifró, no porque el hub diga «es tuyo» (B9: antes se le creía a m.de y con
      // eso el servidor callaba cualquier «no se pudo abrir»).
      if (!esCommit && (g.enviados || []).includes(await huellaDe(datos))) return st;
      log(`grupo ${g.id}: ${esCommit ? "un commit" : "un mensaje"} no se pudo abrir`, e.message);
      avisoUnaVez(msjs, esCommit ? "commit_raro" : "ilegible", { t: Number(m.t) || ahora(), seq: m.seq });
      return st;
    }
    if (r.kind === "applicationMessage") {
      gastados.push(...(r.consumed || []));
      const c = leerContenido(r.message), sobre = leerSobre(r.message);
      const quien = hojas(r.newState).find((x) => x.hoja === r.senderLeafIndex);
      const llego = ahora(), horas = horasDe(sobre.tr, Number(m.t), llego);
      if (quien) _revisarHueco(g, msjs, sobre.n, quien, { t: horas.t, seq: m.seq });
      if (c && quien) _agregarContenido(g, msjs, c, { cuenta: quien.cuenta, dispositivo: quien.dispositivo, ...horas, r: llego, seq: m.seq, st: r.newState });
      return r.newState;
    }
    if (r.actionTaken === "reject") {
      // quién es admin sale del estado de este cel (M2): ya no se espera a ver qué dice la siguiente lista
      log(`grupo ${g.id}: se ignoró un commit que no venía de un admin`);
      avisoUnaVez(msjs, "commit_raro", { t: Number(m.t) || ahora(), seq: m.seq });
      return st;
    }
    gastados.push(...(r.consumed || []));
    // M1: un cambio del grupo que vino de un cel sin verificar de una cuenta con varios cels puede ser de un cel
    // colado en la cuenta de un admin. Se aplica (rechazarlo dejaría a este cel fuera del grupo) y se avisa.
    const q = nota.quien;
    if (q && !(q.cuenta === disp.cuenta && q.dispositivo === disp.id) && hojas(st).filter((x) => x.cuenta === q.cuenta).length > 1
        && !_verificada((await almacen.leer("llaves")) || {}, q)) {
      msjs.push(sistema("cambio_sin_verificar", { cuenta: q.cuenta, nombre: nombreDe(g, q.cuenta), propio: q.cuenta === disp.cuenta, t: Number(m.t) || ahora(), seq: m.seq }));
    }
    return _trasCommit(g, st, r.newState, msjs);
  }

  // M4: cada cel numera sus mensajes dentro de lo cifrado. Un salto quiere decir que alguno no llegó (se perdió, se
  // borró por el tiempo del grupo antes de que este cel lo viera, o el servidor lo soltó). vistos: «cuenta:cel» -> el
  // último consecutivo visto; un cel que acaba de entrar empieza en 0 (_trasCommit) y de quien ya estaba cuando este
  // cel entró no se sabe hasta su primer mensaje.
  function _revisarHueco(g, msjs, n, quien, extra) {
    if (!Number.isSafeInteger(n)) return;
    const k = `${quien.cuenta}:${quien.dispositivo}`;
    g.vistos = g.vistos || {};
    const ult = g.vistos[k];
    if (ult !== undefined && n > ult + 1) {
      log(`grupo ${g.id}: hueco en los mensajes de un cel (${ult} -> ${n})`);
      msjs.push(sistema("hueco", { cuenta: quien.cuenta, nombre: nombreDe(g, quien.cuenta), faltan: n - ult - 1, ...extra }));
    }
    if (ult === undefined || n > ult) g.vistos[k] = n;
  }

  // «X ahora es admin»: solo vale si lo dice quien ya es admin según este cel, y solo para cuentas que están en el grupo
  function _nombrarAdmins(g, st, msjs, cuentas, por, extra = {}) {
    const enArbol = cuentasDe(st);
    if (g.tipo === "directo") return;
    if (!adminsDe(g, st).has(por)) {
      log(`grupo ${g.id}: alguien que no es admin quiso nombrar a un admin`);
      avisoUnaVez(msjs, "admin_falso", { cuenta: por, nombre: nombreDe(g, por), ...extra });
      return;
    }
    for (const c of cuentas) {
      if (!enArbol.has(c) || (g.admins || []).includes(c)) continue;
      g.admins = [...(g.admins || []), c];
      g.rolesAvisados = (g.rolesAvisados || []).filter((x) => x !== c);
      msjs.push(sistema("admin", { cuenta: c, nombre: nombreDe(g, c), por, ...extra }));
    }
  }

  // «Borrar para todos»: solo mensajes de esa misma cuenta (de cualquiera de sus cels). Si todavía no llega el
  // mensaje (llegaron en desorden), se anota para tirarlo cuando llegue.
  function _borrarDe(g, msjs, ids, cuenta) {
    for (const id of ids) {
      const i = msjs.findIndex((x) => x.id === id);
      if (i >= 0) { if (msjs[i].de === cuenta && msjs[i].tipo !== "sistema") msjs[i] = borradoDe(msjs[i]); }
      else g.borrados = [...(g.borrados || []).filter((x) => x.id !== id), { id, de: cuenta }].slice(-500);
    }
  }

  function _agregarContenido(g, msjs, c, { cuenta, dispositivo, t, tb, r, seq, st }) {
    if (c.id && msjs.some((x) => x.id === c.id)) return;                // el mismo mensaje mandado otra vez
    if (c.tipo === "borrar") { _borrarDe(g, msjs, c.ids, cuenta); return; }
    if (c.tipo === "visto") {                                            // de otra cuenta: hasta dónde leyó
      if (cuenta !== disp.cuenta) { g.lecturas = { ...(g.lecturas || {}) }; g.lecturas[cuenta] = Math.max(g.lecturas[cuenta] || 0, c.hasta); }
      return;
    }
    const id = c.id || "m" + seq;
    const yaBorrado = (g.borrados || []).find((x) => x.id === id && x.de === cuenta);
    if (c.tipo === "admins") { _nombrarAdmins(g, st, msjs, c.admins, cuenta, { t, seq }); return; }
    if (c.tipo === "nombre") {
      if (c.nombre && c.nombre !== g.nombre) {
        g.nombre = c.nombre;
        msjs.push(sistema("nombre", { id, cuenta, nombre: nombreDe(g, cuenta), texto: c.nombre, t, seq }));
      }
      return;
    }
    const { id: _x, ...resto } = c;
    const nuevo = { ...resto, id, de: cuenta, dispositivo, mio: cuenta === disp.cuenta && dispositivo === disp.id, t, tb, r, seq, estado: "mandado" };
    msjs.push(yaBorrado ? borradoDe(nuevo) : nuevo);
    if (yaBorrado) g.borrados = g.borrados.filter((x) => x !== yaBorrado);
  }

  function _trasCommit(g, antes, despues, msjs) {
    const nuevos = [];
    _cambiosDeGente(g, antes, despues, nuevos);
    if (Array.isArray(g.admins)) { const quedan = cuentasDe(despues); g.admins = g.admins.filter((c) => quedan.has(c)); }
    // los consecutivos (M4): un cel que entra empieza en 0; de uno que sale ya no se lleva la cuenta
    const ka = new Set(hojas(antes).map((h) => `${h.cuenta}:${h.dispositivo}`)), kd = new Set(hojas(despues).map((h) => `${h.cuenta}:${h.dispositivo}`));
    g.vistos = Object.fromEntries(Object.entries(g.vistos || {}).filter(([k]) => kd.has(k)));
    for (const k of kd) if (!ka.has(k)) g.vistos[k] = 0;
    if (despues.groupActiveState.kind === "removedFromGroup") {
      g.activo = "fuera"; g.motivo = "te_sacaron";
      nuevos.push(sistema("te_sacaron"));
    }
    msjs.push(...nuevos);
    g._revisar = true;
    return despues;
  }

  async function _procesarGrupo(g, mensajes) {
    if (!g.estado || g.activo !== "activo") return false;
    let st = estadoDe(g.estado);
    const ctx = await contexto();
    const msjs = await leerMsjs(g.id);
    const gastados = [];
    let cambio = _ponerPapeles(g);
    for (const m of mensajes) {
      if (m.seq <= g.seq) continue;
      if (g.activo !== "activo") break;
      st = await _uno(g, st, m, msjs, ctx, gastados);
      g.seq = m.seq;
      cambio = true;
    }
    // un commit nuestro que nunca llegó: con la época del hub igual a la nuestra y ya viejo, no llegó
    const h = delHub(g.id);
    if (g.pendiente && h && h.epoca === g.pendiente.epoca && ahora() - g.pendiente.t > COMMIT_DUDOSO_S) {
      st = estadoDe(deB64(g.pendiente.rechazo));
      g.pendiente = null; cambio = true;
    }
    for (const x of g.enVuelo.filter((y) => ahora() - y.t > VUELO_MAX_S)) {
      const local = msjs.find((y) => y.id === x.id && y.mio);
      if (local && local.estado !== "mandado") local.estado = "fallo";
      g.enVuelo = g.enVuelo.filter((y) => y !== x); cambio = true;
    }
    g.propios = g.propios.filter((s) => s > g.seq);
    if (g._revisar) { delete g._revisar; await _revisarLlaves(g, st, msjs); }
    if (g.activo === "fuera") g.estado = null;                       // ya no es miembro: sus llaves se van
    else g.estado = aBytes(st);
    if (cambio || g.activo !== "activo") await guardar(g, msjs);
    borrarBytes(gastados);
    return cambio;
  }

  // ---------------------------------------------------------- la bandeja: un «desde» por grupo, Welcome con su ack
  function _indexarLista(lista) {
    const grupos = new Map();
    for (const x of (lista && lista.grupos) || []) if (x && RE_GRUPO.test(x.grupo || "")) grupos.set(x.grupo, x);
    hub = { t: ahora(), grupos };
  }

  // «G1:12,G2:40»: lo último procesado de cada grupo con llaves; de los que el hub tiene y este cel no, su último seq
  // (para que no lleguen otra vez cada vuelta)
  async function _desde() {
    const partes = new Map();
    for (const k of await almacen.claves("grupo:")) {
      const g = await almacen.leer(k);
      if (g && g.estado && g.activo === "activo") partes.set(g.id, g.seq);
    }
    for (const [id, h] of (hub && hub.grupos) || []) {
      if (!partes.has(id) && Number.isSafeInteger(h.ultimo_seq)) partes.set(id, h.ultimo_seq);
    }
    return [...partes].map(([id, s]) => `${id}:${s}`).join(",");
  }

  // pide la bandeja (con los Welcome ya guardados confirmados); si el hub no conoce el dispositivo, lo registra
  async function _bandeja(espera) {
    const acks = (await almacen.leer("acks")) || [];
    const pedir = async () => api.bandeja({ dispositivo: disp.id, desde: await _desde(), espera, ack: acks.join(",") });
    let b;
    try { b = await pedir(); } catch (e) {
      if (e.status !== 404) throw e;
      await fila(async () => { disp.registrado = false; await _reponerPaquetes({ forzar: true }); });
      b = await pedir();
    }
    return { b, acks };
  }

  async function _procesar(b, acks, { deberes = true, listaT = 0 } = {}) {
    if (acks && acks.length) {                                        // el hub ya los recibió: ya no se mandan
      const quedan = ((await almacen.leer("acks")) || []).filter((x) => !acks.includes(x));
      await almacen.guardar("acks", quedan);
    }
    const nuevosAcks = [];
    if (b && Array.isArray(b.welcomes)) sinPedir.clear();             // el hub los manda todos en cada bandeja
    for (const w of (b && b.welcomes) || []) {
      const listo = await _unirseConWelcome(w);
      if (listo && w && typeof w.id === "string" && RE_ACK.test(w.id)) nuevosAcks.push(w.id);
    }
    if (nuevosAcks.length) await almacen.guardar("acks", [...new Set([...((await almacen.leer("acks")) || []), ...nuevosAcks])].slice(-200));
    const porGrupo = new Map();
    for (const m of (b && b.mensajes) || []) {
      if (!m || !RE_GRUPO.test(m.grupo || "") || !Number.isSafeInteger(m.seq) || typeof m.datos !== "string") continue;
      if (!porGrupo.has(m.grupo)) porGrupo.set(m.grupo, []);
      porGrupo.get(m.grupo).push(m);
    }
    for (const [id, lista] of porGrupo) {
      const g = await leerGrupo(id);
      if (!g) continue;
      if (!delHub(id)) continue;                                      // sin los papeles del hub no se aplica nada
      lista.sort((x, y) => x.seq - y.seq);
      try { await _procesarGrupo(g, lista); } catch (e) { log(`grupo ${id}: no se pudo procesar la bandeja`, e.message); }
    }
    // un commit o un mensaje en vuelo se revisa aunque su grupo no traiga nada nuevo (para soltarlo si nunca llegó)
    for (const k of await almacen.claves("grupo:")) {
      const id = k.slice(6);
      if (porGrupo.has(id) || !delHub(id)) continue;
      const g = await almacen.leer(k);
      if (g && (g.pendiente || g.enVuelo.length)) {
        try { await _procesarGrupo(g, []); } catch (e) { log(`grupo ${id}: no se pudo revisar lo que estaba en vuelo`, e.message); }
      }
    }
    if (deberes && hub) await _deberes(listaT);
  }

  async function _deberes(listaT) {
    for (const k of await almacen.claves("grupo:")) {
      const g = await almacen.leer(k);
      if (!g) continue;
      const h = delHub(g.id);
      let cambio = false;
      if (h) {
        for (const m of [...(h.miembros || []), ...(h.pendientes || []), ...(h.por_quitar || [])]) {
          if (m && RE_CUENTA.test(m.cuenta || "") && m.nombre && (!g.nombres[m.cuenta] || g.nombres[m.cuenta].nombre !== m.nombre)) {
            g.nombres[m.cuenta] = { nombre: String(m.nombre).slice(0, 60), color: m.color || "" }; cambio = true;
          }
        }
        if (TTLS.includes(h.ttl) && h.ttl !== g.ttl) { g.ttl = h.ttl; cambio = true; }
      }
      if (g.activo === "pendiente") {
        if ((!h || h.estado === "salio") && g.creado < listaT) { await almacen.borrar("grupo:" + g.id, "msjs:" + g.id); continue; }   // no lo aceptaron
      } else if (g.activo === "activo" && g.creado < listaT && (!h || h.estado === "salio")) {
        g.activo = "fuera"; g.motivo = "hub"; g.estado = null; cambio = true;   // te quitaron (o el grupo ya no existe)
      }
      const msjs = await leerMsjs(g.id);
      if (h && g.activo === "activo" && g.estado) {
        if (_ponerPapeles(g)) cambio = true;
        if (_rolesDelServidor(g, h, msjs)) cambio = true;
      }
      if (cambio) await guardar(g, msjs);
      // admin: a quien salió por su cuenta (por_quitar) y sigue en el árbol se le manda su Remove solo. A quien el hub
      // simplemente ya no trae NO (auditoría del cifrado, M3: con omitir a alguien de la lista, el servidor hacía que
      // la app del admin lo sacara sin un toque): se avisa una vez y el admin decide en Miembros («Sacar del grupo»).
      if (h && _soyAdmin(g, h) && g.activo === "activo" && g.estado && !g.atrasado) {
        const porQuitar = new Set([...(h.por_quitar || []), ...(h.pendientes || []).filter((p) => p.por_quitar)].map((p) => p.cuenta));
        const enHub = new Set([...(h.miembros || []), ...(h.pendientes || [])].map((m) => m.cuenta));
        const otras = [...cuentasDe(estadoDe(g.estado))].filter((c) => c !== disp.cuenta);
        const faltan = otras.filter((c) => !porQuitar.has(c) && !enHub.has(c));
        if (JSON.stringify(faltan) !== JSON.stringify(g.faltan || [])) {
          const avisados = (g.faltanAvisados || []).filter((c) => otras.includes(c));
          for (const c of faltan) {
            if (avisados.includes(c)) continue;
            avisados.push(c);
            msjs.push(sistema("falta_en_hub", { cuenta: c, nombre: nombreDe(g, c) }));
          }
          g.faltan = faltan; g.faltanAvisados = avisados;
          await guardar(g, msjs);
        }
        if (!g.pendiente) {
          for (const c of otras.filter((x) => porQuitar.has(x))) {
            try { await _quitarCuenta(g.id, c); } catch (e) { log(`no se pudo quitar a quien salió de ${g.id}`, e.message); }
          }
        }
        // B7: cada semana la app de un admin renueva sola las llaves del grupo (un Commit vacío con su ruta nueva),
        // en silencio: nadie ve nada en la plática. Un grupo sin altas ni bajas ya no se queda siempre en la misma época.
        const g2 = await leerGrupo(g.id);
        if (g2 && g2.estado && !g2.pendiente && otras.length && ahora() - (g2.renovado || g2.creado) > RENOVAR_S
            && ahora() - (g2.renovarIntento || 0) > RENOVAR_REINTENTO_S) {
          g2.renovarIntento = ahora();
          await almacen.guardar("grupo:" + g2.id, g2);
          try { await _renovar(g2.id); } catch (e) { log(`no se pudieron renovar las llaves de ${g2.id}`, e.message); }
        }
      }
    }
  }

  // admin de verdad en este cel: lo dice el estado del grupo (M2) Y el hub lo deja mandar Commits
  const _soyAdmin = (g, h) => !!(h && h.rol === "admin" && g.estado && adminsDe(g, estadoDe(g.estado)).has(disp.cuenta));

  // M2: un rol que solo afirma el servidor (este cel no lo tiene en su estado) se ignora y se avisa en la plática,
  // una vez por cuenta. Se espera a verlo dos vueltas seguidas: el mensaje cifrado que nombra a un admin puede venir
  // en la bandeja siguiente a la lista que ya lo trae.
  function _rolesDelServidor(g, h, msjs) {
    const st = estadoDe(g.estado), admins = adminsDe(g, st), enArbol = cuentasDe(st);
    const dudosos = {};
    let cambio = false;
    for (const m of h.miembros || []) {
      if (!m || m.rol !== "admin" || !enArbol.has(m.cuenta) || admins.has(m.cuenta)) continue;
      dudosos[m.cuenta] = Math.min(VUELTAS_ROL, ((g.rolesDudosos || {})[m.cuenta] || 0) + 1);   // con tope: no se reescribe cada vuelta
      if (dudosos[m.cuenta] >= VUELTAS_ROL && !(g.rolesAvisados || []).includes(m.cuenta)) {
        g.rolesAvisados = [...(g.rolesAvisados || []), m.cuenta];
        log(`grupo ${g.id}: el servidor afirma un admin que el grupo no nombró`);
        msjs.push(sistema("rol_servidor", { cuenta: m.cuenta, nombre: nombreDe(g, m.cuenta), propio: m.cuenta === disp.cuenta }));
      }
    }
    if (JSON.stringify(dudosos) !== JSON.stringify(g.rolesDudosos || {})) { g.rolesDudosos = dudosos; cambio = true; }
    return cambio;
  }

  async function _ponerAlDia() {
    for (let i = 0; i < VUELTAS_MAX; i++) {
      const acks = (await almacen.leer("acks")) || [];
      const b = await api.bandeja({ dispositivo: disp.id, desde: await _desde(), espera: 0, ack: acks.join(",") });
      await _procesar(b, acks, { deberes: false });
      if (!b || !b.mas) return;
    }
  }

  // ---------------------------------------------------------- commits propios (Add, Remove, Update) con 409
  // armar(st) -> { propuestas } (o null si ya no hay nada que hacer); enviar({datos, epoca, cr}) -> {seq}
  async function _comprometer(gid, armar, enviar) {
    const ctx = await contexto();
    for (let intento = 0; intento < INTENTOS; intento++) {
      let g = await leerGrupo(gid);
      if (!g || g.activo !== "activo" || !g.estado) throw usuario("Este grupo ya no está activo en este cel.");
      if (g.atrasado) throw usuario("Este cel se quedó atrás del grupo. Sal y pide que te vuelvan a invitar.");
      if (g.pendiente) {
        await _ponerAlDia();
        g = await leerGrupo(gid);
        if (g.pendiente) throw usuario("Todavía se está confirmando un cambio del grupo. Intenta en un momento.");
      }
      const st = estadoDe(g.estado);
      _ponerPapeles(g);
      // sin ser admin en el estado de este cel no se manda ningún Commit: los demás lo ignorarían y el grupo se partiría
      if (!adminsDe(g, st).has(disp.cuenta)) throw usuario("En este cel no eres admin de este grupo.", "no_admin");
      let armado, cr;
      try {
        armado = await armar(st, g);
        if (!armado) return null;
        // quien entre con este Commit lee en su Welcome quiénes son admins y de qué tipo es el grupo (M2)
        cr = await createCommit({ context: ctx, state: st, extraProposals: armado.propuestas, ratchetTreeExtension: true,
          groupInfoExtensions: [extGrupo(adminsDe(g, st), g.tipo)] });
      } catch (e) {
        log(`grupo ${gid}: no se pudo armar el commit`, e.message);  // el detalle técnico al log, no a la pantalla
        throw usuario("No se pudo preparar el cambio del grupo. Intenta otra vez.");
      }
      const datos = aMensaje(cr.commit), epoca = Number(st.groupContext.epoch);
      g.pendiente = { datos: b64(datos), nuevo: b64(aBytes(cr.newState)), rechazo: b64(aBytes(cr.newStateOnReject)), epoca, t: ahora() };
      await guardar(g);                                               // antes de que salga: nunca se reusa una llave
      let r;
      try {
        r = await enviar({ datos, epoca, cr, armado });
      } catch (e) {
        if (e.status && e.status < 500) {                             // el hub no lo guardó: estado de rechazo
          g.estado = deB64(g.pendiente.rechazo); g.pendiente = null;
          await guardar(g);
          borrarBytes(cr.consumedOnReject);
          if (e.status === 409 && motivoDe(e) !== "por_quitar") { await _ponerAlDia(); continue; }
          throw e;
        }
        throw usuario("Se perdió la conexión. El cambio se confirma solo cuando vuelva.", "conexion");
      }
      const msjs = await leerMsjs(gid);
      g.estado = deB64(g.pendiente.nuevo); g.pendiente = null;
      if (Number.isSafeInteger(r && r.seq)) g.propios.push(r.seq);
      _trasCommit(g, st, cr.newState, msjs);
      delete g._revisar;
      await _revisarLlaves(g, cr.newState, msjs);
      if (cr.newState.groupActiveState.kind === "removedFromGroup") g.estado = null;
      await guardar(g, msjs);
      borrarBytes(cr.consumed);
      return { r, armado };
    }
    throw usuario("El grupo está cambiando mucho ahorita. Intenta otra vez.");
  }

  // Si quien sale es el único admin, antes deja nombrado al que sigue (M2): el hub pasa el rol al miembro más antiguo
  // (el primero de /lista) y, sin este mensaje cifrado, los demás cels ignorarían ese rol y el grupo se quedaría sin
  // quien lo cambie. Solo se nombra a alguien que ya está en el grupo.
  async function _dejarSucesor(gid) {
    const g = await leerGrupo(gid), h = delHub(gid);
    if (!g || g.activo !== "activo" || !g.estado || g.atrasado || g.tipo === "directo") return;
    const st = estadoDe(g.estado), admins = adminsDe(g, st), enArbol = cuentasDe(st);
    if (!admins.has(disp.cuenta) || admins.size > 1 || enArbol.size < 2) return;
    const orden = ((h && h.miembros) || []).map((m) => m.cuenta).filter((c) => c !== disp.cuenta && enArbol.has(c));
    const sigue = orden[0] || [...enArbol].find((c) => c !== disp.cuenta);
    try {
      await _mandarContenido(gid, { tipo: "admins", admins: [sigue] });
    } catch (e) {
      log(`grupo ${gid}: no se pudo dejar a otro admin antes de salir`, e.message);
      if (e && e.status && e.status < 500) return;                   // el hub ya no lo deja mandar ahí: que al menos pueda salir
      throw usuario("No se pudo dejar a alguien más de admin antes de salir. Revisa tu conexión e intenta otra vez.", "conexion");
    }
  }

  // Renovar las llaves del grupo: un Commit vacío con la ruta nueva de este cel. Anota cuándo (B7).
  async function _renovar(gid) {
    const r = await _comprometer(gid, async () => ({ propuestas: [] }),
      ({ datos, epoca }) => api.mandar({ grupo: gid, dispositivo: disp.id, tipo: "handshake", epoca, datos: b64(datos) }));
    const g = await leerGrupo(gid);
    if (r && g) { g.renovado = ahora(); await almacen.guardar("grupo:" + gid, g); }
    return r;
  }

  // El Remove de una cuenta. Si el hub ya no la tiene en ese grupo (404 en «quitar»), el mismo Commit va por
  // «mandar»: así el admin puede sacar del árbol a quien el hub ya no trae, cuando él lo decide (M3).
  async function _quitarCuenta(gid, cuenta) {
    const armar = async (st) => {
      const mia = st.privatePath.leafIndex;
      const fuera = hojas(st).filter((h) => h.cuenta === cuenta && h.hoja !== mia);
      if (!fuera.length) return null;
      return { propuestas: fuera.map((h) => ({ proposalType: defaultProposalTypes.remove, remove: { removed: h.hoja } })) };
    };
    try {
      return await _comprometer(gid, armar, ({ datos, epoca }) => api.quitar({ grupo: gid, cuenta, epoca, commit: b64(datos) }));
    } catch (e) {
      if (e.status !== 404) throw e;
      return _comprometer(gid, armar, ({ datos, epoca }) => api.mandar({ grupo: gid, dispositivo: disp.id, tipo: "handshake", epoca, datos: b64(datos) }));
    }
  }

  // Los KeyPackages que el hub aparta para un pendiente, ya revisados: { dispositivo, paquete } por cada cel suyo
  async function _paquetesDe(gid, cuenta) {
    const r = await api.paquetes({ grupo: gid, cuenta });
    const lista = [];
    for (const x of (r && r.paquetes) || []) {
      if (!x || !RE_DISPOSITIVO.test(x.dispositivo || "") || typeof x.paquete !== "string") continue;
      let m;
      try { m = mensajeDe(deB64(x.paquete)); } catch (e) { m = null; }
      if (!m || m.wireformat !== wireformats.mls_key_package || m.keyPackage.cipherSuite !== 1) continue;
      const id = identidadDe(m.keyPackage.leafNode.credential);
      // el paquete tiene que decir que es de esa cuenta y de ese dispositivo (si no, alguien lo cambió)
      if (!id || id.cuenta !== cuenta || id.dispositivo !== x.dispositivo) { log("un KeyPackage no era de quien decía"); continue; }
      // uno vencido (se quedó en el hub más de 30 días) no sirve: ts-mls lo rechazaría al armar el commit
      const vida = m.keyPackage.leafNode.lifetime, t = BigInt(Math.floor(ahora()));
      if (!vida || vida.notAfter < t || vida.notBefore > t + 3600n) { log("un KeyPackage ya venció"); continue; }
      if (lista.some((y) => y.dispositivo === x.dispositivo)) continue;   // nunca dos del mismo cel
      lista.push({ dispositivo: x.dispositivo, paquete: m.keyPackage });
    }
    return lista;
  }

  // ---------------------------------------------------------- mandar un mensaje de aplicación
  async function _mandarContenido(gid, contenido, idFijo, alGuardar) {
    const ctx = await contexto();
    const id = idFijo || nuevoId();
    let n = null, nNuevo = false;                                     // el consecutivo de este mensaje (M4)
    for (let intento = 0; intento < INTENTOS; intento++) {
      let g = await leerGrupo(gid);
      if (!g || g.activo !== "activo" || !g.estado) throw usuario("Este grupo ya no está activo en este cel.");
      if (g.atrasado) throw usuario("Este cel se quedó atrás del grupo. Sal y pide que te vuelvan a invitar.");
      if (g.pendiente) {
        await _ponerAlDia();
        g = await leerGrupo(gid);
        if (g.pendiente) throw usuario("Todavía se está confirmando un cambio del grupo. Intenta en un momento.");
      }
      const st = estadoDe(g.estado);
      // Un mensaje, un consecutivo: el mismo si se vuelve a cifrar por un 409 o si se reintenta uno que quizá sí
      // llegó. Se guarda con el estado antes de mandar.
      if (n === null) {
        const previo = idFijo ? (await leerMsjs(gid)).find((x) => x.id === id && x.mio) : null;
        if (previo && Number.isSafeInteger(previo.n)) n = previo.n;
        else { n = (g.miN || 0) + 1; nNuevo = true; }
      }
      if ((g.miN || 0) < n) g.miN = n;
      let am;
      // la misma hora va cifrada y en la copia de este cel: así el visto de quien lo lee cuadra con este mensaje
      const tEnvio = Math.round(ahora() * 1000) / 1000;
      try {
        am = await createApplicationMessage({ context: ctx, state: st, message: utf8(conRelleno({ ...contenido, id, n, t: tEnvio })) });
      } catch (e) {
        log(`grupo ${gid}: no se pudo cifrar un mensaje`, e.message);
        throw usuario("No se pudo cifrar el mensaje. Intenta otra vez.");
      }
      const datos = b64(aMensaje(am.message)), epoca = Number(st.groupContext.epoch);
      const msjs = (await leerMsjs(gid)).filter((x) => x.id !== id);
      // el nombre del grupo y «ahora es admin» no son burbujas de la plática: se pintan como avisos de sistema
      const local = SIN_BURBUJA.has(contenido.tipo) ? null
        : { ...contenido, id, n, de: disp.cuenta, dispositivo: disp.id, mio: true, t: tEnvio, seq: 0, estado: "mandando" };
      if (local) msjs.push(local);
      if (alGuardar) alGuardar(g, msjs);                              // un borrado se aplica aquí en el mismo guardado
      g.estado = aBytes(am.newState);
      g.enVuelo.push({ datos, id, t: ahora() });
      g.enviados = [...(g.enviados || []), await huellaDe(deB64(datos))].slice(-ENVIADOS_MAX);
      await guardar(g, msjs);                                         // la generación ya se gastó: se guarda antes
      borrarBytes(am.consumed);
      avisar();
      let r;
      try {
        r = await api.mandar({ grupo: gid, dispositivo: disp.id, tipo: "app", epoca, datos, ...(CALLADO.has(contenido.tipo) ? { aviso: false } : {}) });
      } catch (e) {
        g.enVuelo = g.enVuelo.filter((x) => x.datos !== datos);
        if (e.status === 409 && motivoDe(e) === "repetido") {         // B10: el hub ya tenía ese mismo paquete, o sea que sí llegó
          g.enVuelo.push({ datos, id, t: ahora() });                 // se confirma solo al verlo en la bandeja
          await guardar(g, msjs);
          return local;
        }
        if (e.status === 409) { await guardar(g, msjs); await _ponerAlDia(); continue; }   // la época cambió: se cifra otra vez
        if (local) local.estado = e.status && e.status < 500 ? "fallo" : "sin_confirmar";
        // el hub dijo que no lo guardó: ese consecutivo no se usó (si no, a los demás les saldría que falta uno)
        if (e.status && e.status < 500 && nNuevo && g.miN === n) { g.miN = n - 1; if (local) delete local.n; }
        if (!(e.status && e.status < 500)) g.enVuelo.push({ datos, id, t: ahora() });   // puede que sí haya llegado
        await guardar(g, msjs);
        throw e.status && e.status < 500 ? e : usuario("No se pudo mandar. Revisa tu conexión.", "conexion");
      }
      g = await leerGrupo(gid);
      const ms = await leerMsjs(gid);
      g.enVuelo = g.enVuelo.filter((x) => x.datos !== datos);
      if (Number.isSafeInteger(r && r.seq)) {
        if (r.seq > g.seq) g.propios.push(r.seq);
        const x = ms.find((y) => y.id === id && y.mio);
        if (x) { x.seq = r.seq; x.estado = "mandado"; }
      }
      await guardar(g, ms);
      return local;
    }
    throw usuario("El grupo está cambiando mucho ahorita. Intenta otra vez.");
  }

  // ---------------------------------------------------------- la vista para las pantallas
  async function _armarVista() {
    const grupos = [];
    const llaves = (await almacen.leer("llaves")) || {};
    for (const k of await almacen.claves("grupo:")) {
      const g = await almacen.leer(k);
      if (!g) continue;
      const msjs = await leerMsjs(g.id);
      const h = delHub(g.id);
      const ultimo = [...msjs].reverse().find((m) => m.tipo !== "sistema" || ["entro", "salio", "entraste", "te_sacaron"].includes(m.que));
      const st = g.estado ? estadoDe(g.estado) : null;
      const verificados = st ? _verificados(st, llaves) : {};
      // cels de la cuenta propia que este cel no ha verificado (M1): la pantalla lo avisa arriba de la plática
      const misOtrosCels = st && disp ? hojas(st).filter((x) => x.cuenta === disp.cuenta && x.dispositivo !== disp.id && !_verificada(llaves, x)).length : 0;
      grupos.push({
        // rol: admin solo si lo dice el estado de este cel y además el hub lo deja (M2); admins: los del estado
        id: g.id, nombre: g.nombre, activo: g.activo, motivo: g.motivo, atrasado: !!g.atrasado, ttl: g.ttl, tipo: g.tipo || "",
        rol: st && g.activo === "activo" ? (_soyAdmin(g, h) ? "admin" : h && h.rol ? "miembro" : "") : (h && h.rol) || "",
        admins: st ? [...adminsDe(g, st)] : [],
        // M3: cuentas que siguen en el árbol y el hub ya no trae; el admin decide si las saca (no se quitan solas)
        faltanEnHub: (g.faltan || []).map((c) => ({ cuenta: c, nombre: (g.nombres[c] && g.nombres[c].nombre) || "Alguien" })),
        miembros: (h && h.miembros) || [], pendientes: (h && h.pendientes) || [],
        // «r» es cuándo llegó a este cel: la hora que pinta (la del remitente) puede ser de antes de la última leída
        noLeidos: msjs.filter((m) => !m.mio && m.tipo !== "sistema" && m.tipo !== "borrado" && (m.r ?? m.t) > g.leidoT).length,
        ultimo: ultimo || null, t: ultimo ? ultimo.t : g.creado,
        colores: ((h && h.miembros) || Object.values(g.nombres)).filter((x) => !disp || x.cuenta !== disp.cuenta).map((x) => x.color).filter(Boolean).slice(0, 3),
        // los nombres de quien está o estuvo (los mensajes de alguien que ya salió siguen diciendo quién fue)
        nombres: { ...g.nombres, ...Object.fromEntries(((h && h.miembros) || []).map((m) => [m.cuenta, { nombre: m.nombre, color: m.color }])) },
        verificados, sinVerificar: Object.values(verificados).filter((x) => !x).length, misOtrosCels,
        // vistos (2 dic 2026): hasta dónde leyó cada cuenta, y las cuentas que están (para «visto por todos»)
        lecturas: g.lecturas || {}, cuentas: st ? [...cuentasDe(st)].filter((c) => !disp || c !== disp.cuenta) : [], v: g.v || 0, leidoT: g.leidoT,
      });
    }
    // grupos que el hub tiene y este cel no (se borraron los datos del navegador): que se vean para poder salir
    for (const [id, h] of (hub && hub.grupos) || []) {
      if (!grupos.some((x) => x.id === id) && h.estado === "activo") {
        grupos.push({ id, nombre: "", activo: "sin_llaves", motivo: "", atrasado: false, ttl: h.ttl, rol: h.rol, miembros: h.miembros || [], pendientes: [],
          noLeidos: 0, ultimo: null, t: 0, colores: [], nombres: {}, verificados: {}, sinVerificar: 0, misOtrosCels: 0,
          tipo: h.tipo === "directo" ? "directo" : "", admins: [], faltanEnHub: [],
          // B8: el hub le guarda a este cel un Welcome de ese grupo; la persona decide si entra (entrarConEsteCel)
          porEntrar: sinPedir.has(id) });
      }
    }
    grupos.sort((a, b) => b.t - a.t);
    vista = { listo: true, grupos, reinicio };
    avisar();
    return vista;
  }

  const enFila = (fn) => fila(async () => {
    if (!disp) await _cargarDispositivo();
    return fn();
  });
  // después de cada cambio la vista se arma de nuevo (y se espera: quien llamó ve ya lo nuevo)
  const yAvisar = async (p) => {
    try { return await p; } finally {
      try { await _armarVista(); } catch (e) { log("no se pudo armar la lista de grupos", e.message); }
    }
  };

  // ---------------------------------------------------------- lo que usan las pantallas
  const cliente = {
    get vista() { return vista; },
    get dispositivo() { return disp ? { id: disp.id, cuenta: disp.cuenta } : null; },
    suscribir(f) { oyentes.add(f); return () => oyentes.delete(f); },

    // carga el dispositivo y lo registra en el hub con sus KeyPackages (sin eso no hay bandeja)
    iniciar: () => yAvisar(enFila(async () => { await _reponerPaquetes(); })),

    // una vuelta: bandeja (con espera larga, fuera del candado), lista, y luego se procesa todo en orden; si el hub
    // dice que hay más, se sigue sin esperar
    async sincronizar({ espera = 0 } = {}) {
      if (!disp) await enFila(async () => {});
      if (!disp.registrado) await enFila(async () => _reponerPaquetes({ forzar: true }));
      for (let i = 0; i < VUELTAS_MAX; i++) {
        const { b, acks } = await _bandeja(i ? 0 : espera);
        const listaT = ahora();
        const lista = await api.lista();
        await yAvisar(enFila(async () => {
          _indexarLista(lista);
          await _procesar(b, acks, { listaT });
          await _reponerPaquetes();
        }));
        if (!b || !b.mas) return;
      }
    },

    // mientras alguna pantalla escucha, una sola vuelta larga a la vez
    escuchar() {
      escuchas++;
      if (!corriendo) {
        corriendo = true;
        (async () => {
          // la primera vuelta no espera; tras un 429 «demasiadas esperas» las siguientes tampoco (escucha.js)
          let esc = { espera: 0, quedan: 0 }, primera = true;
          while (escuchas > 0) {
            const antes = esc;
            try {
              await cliente.sincronizar({ espera: antes.espera });
              esc = siguienteEscucha(antes, null);
              if (!primera) await dormir(pausaTras(antes, null));
              primera = false;
            } catch (e) {
              if (e && e.codigo === "https") break;
              esc = siguienteEscucha(antes, e);
              await dormir(pausaTras(antes, e));
            }
          }
          corriendo = false;
        })();
      }
      return () => { escuchas = Math.max(0, escuchas - 1); };
    },

    // el hub da el id del grupo (16 bytes) y ese mismo es el group_id de MLS (el hub revisa que coincida)
    crearGrupo: (nombre, ttl = TTL_DEFECTO) => yAvisar(enFila(async () => {
      const ctx = await contexto();
      const r = await api.crear({ dispositivo: disp.id });
      let idBytes = null;
      try { idBytes = RE_GRUPO.test((r && r.grupo) || "") ? deB64url(r.grupo) : null; } catch (e) { idBytes = null; }
      if (!idBytes || idBytes.length !== 16) throw usuario("El Walkie contestó algo raro. Intenta otra vez.");
      const p = await _nuevoPaquete();
      const st = await createGroup({ context: ctx, groupId: idBytes, keyPackage: p.publicPackage, privateKeyPackage: p.privatePackage });
      // quien crea el grupo es su primer admin (M2)
      const g = { ...vacio(r.grupo), estado: aBytes(st), nombre: limpiarNombre(nombre), ttl: TTLS.includes(r.ttl) ? r.ttl : TTL_DEFECTO,
        tipo: "grupo", admins: [disp.cuenta] };
      if (TTLS.includes(ttl) && ttl !== g.ttl) {
        try { await api.ttl({ grupo: r.grupo, segundos: ttl }); g.ttl = ttl; } catch (e) { log("no se pudo poner el tiempo del grupo", e.message); }
      }
      await guardar(g, [sistema("creaste")]);
      borrarBytes(p.privatePackage.initPrivateKey);
      return r.grupo;
    })),

    // Mensajes (docs/MENSAJES.md): el chat de dos con un amigo es un grupo MLS que el hub marca «tipo: directo» (solo
    // entre amigos, único por pareja, nunca más de dos cuentas). «pedir» es la ruta POST /grupos/directo, que da quien
    // llama. Si el hub lo acaba de crear (o se creó y este cel no alcanzó a guardarlo: sigue en la época 0), aquí nace
    // el grupo MLS con el id del hub, igual que en crearGrupo. Meter al amigo es el aprobar de siempre.
    // Regresa { grupo, estado }: "activo" (este cel ya tiene sus llaves), "pendiente" (lo abrió el amigo y falta su
    // Welcome) o "sin_llaves" (el hub dice que estás, pero este cel ya no tiene el estado).
    directo: (amigo, pedir) => yAvisar(enFila(async () => {
      if (!RE_CUENTA.test(amigo || "") || amigo === disp.cuenta || typeof pedir !== "function") throw usuario("Esa persona no se encontró.");
      if (!disp.registrado) await _reponerPaquetes({ forzar: true });
      const r = await pedir({ dispositivo: disp.id, amigo });
      let idBytes = null;
      try { idBytes = r && RE_GRUPO.test(r.grupo || "") ? deB64url(r.grupo) : null; } catch (e) { idBytes = null; }
      if (!idBytes || idBytes.length !== 16 || r.tipo !== "directo" || r.amigo !== amigo) throw usuario("El Walkie contestó algo raro. Intenta otra vez.");
      const previo = await leerGrupo(r.grupo);
      if (previo && previo.estado) return { grupo: r.grupo, estado: "activo" };
      if (r.estado !== "activo") return { grupo: r.grupo, estado: "pendiente" };
      if (r.epoca !== 0) return { grupo: r.grupo, estado: "sin_llaves" };
      const ctx = await contexto();
      const p = await _nuevoPaquete();
      const st = await createGroup({ context: ctx, groupId: idBytes, keyPackage: p.publicPackage, privateKeyPackage: p.privatePackage });
      const g = { ...vacio(r.grupo), estado: aBytes(st), ttl: TTLS.includes(r.ttl) ? r.ttl : TTL_DEFECTO, tipo: "directo", amigo };
      await guardar(g, [sistema("creaste")]);
      borrarBytes(p.privatePackage.initPrivateKey);
      return { grupo: r.grupo, estado: "activo" };
    })),

    invitar: (gid) => enFila(async () => api.invitar({ grupo: gid })),

    unirse: (texto) => yAvisar(enFila(async () => {
      const t = String(texto || "").toUpperCase().replace(/[\s-]/g, "");
      const m = t.match(/GRUPO[:=/]?([2-9A-Z]{8})/) || t.match(/([2-9A-Z]{8})$/) || t.match(/([2-9A-Z]{8})/);
      if (!m) throw usuario("Eso no trae un código de grupo.");
      await _reponerPaquetes({ forzar: true });                      // llaves frescas para que el admin te pueda agregar
      const r = await api.unirse({ codigo: `${m[1].slice(0, 4)}-${m[1].slice(4)}`, dispositivo: disp.id });
      if (!r || !RE_GRUPO.test(r.grupo || "")) throw usuario("El Walkie contestó algo raro. Intenta otra vez.");
      if (!(await leerGrupo(r.grupo))) await guardar({ ...vacio(r.grupo), activo: "pendiente" }, []);
      return r.grupo;
    })),

    // Con cuántos cels entraría esa persona (M1): se le enseña al admin antes de aceptar. Trae los KeyPackages que el
    // hub aparta para ella (si se vuelven a pedir, son los mismos) y cuenta los que sí son suyos y siguen vigentes.
    // { cels: null } si primero hay que quitarla del árbol (salió y volvió a pedir entrar).
    porEntrar: (gid, cuenta) => enFila(async () => {
      if (!RE_CUENTA.test(cuenta || "")) throw usuario("Esa persona no se encontró.");
      try { return { cels: (await _paquetesDe(gid, cuenta)).length }; } catch (e) {
        if (e.status === 409 && motivoDe(e) === "por_quitar") return { cels: null };
        throw e;
      }
    }),

    // { cels }: cuántos cels vio el admin al tocar «Aceptar». Si al armar el Commit ya son otros, no se aprueba.
    aprobar: (gid, cuenta, { cels } = {}) => yAvisar(enFila(async () => {
      if (!RE_CUENTA.test(cuenta || "")) throw usuario("Esa persona no se encontró.");
      await _ponerAlDia();
      const pend = ((delHub(gid) || {}).pendientes || []).find((p) => p.cuenta === cuenta);
      // salió y volvió a pedir entrar antes de que la quitaran: primero su Remove (el hub no deja aprobarla antes)
      if (pend && pend.por_quitar) await _quitarCuenta(gid, cuenta);
      if (pend && !pend.con_llaves) throw usuario("Esa persona todavía no tiene llaves listas. Pídele que abra Grupos en su app y vuelve a intentar.");
      let lista;
      try { lista = await _paquetesDe(gid, cuenta); } catch (e) {
        if (e.status !== 409 || motivoDe(e) !== "por_quitar") throw e;
        await _quitarCuenta(gid, cuenta);
        lista = await _paquetesDe(gid, cuenta);
      }
      if (!lista.length) throw usuario("Esa persona todavía no tiene llaves listas. Pídele que abra Grupos en su app y vuelve a intentar.");
      if (Number.isInteger(cels) && cels !== lista.length) {
        throw usuario(`Cambió con cuántos cels entra esa persona (ahora ${lista.length}). Revisa otra vez antes de aceptar.`, "cels");
      }
      const ctx = await contexto();
      const hecho = await _comprometer(gid,
        async (st) => ({ propuestas: await Promise.all(lista.map((x) => processKeyPackage({ context: ctx, state: st, keyPackage: x.paquete }))) }),
        async ({ datos, epoca, cr }) => api.aprobar({ grupo: gid, cuenta, epoca, commit: b64(datos), welcome: await partirWelcome(cr.welcome, lista) }));
      // quien entra no ve nada de antes (así es MLS): el nombre del grupo se le vuelve a mandar ya en su época
      const g = await leerGrupo(gid);
      if (hecho && g && g.nombre) {
        try { await _mandarContenido(gid, { tipo: "nombre", nombre: g.nombre }); } catch (e) { log("no se pudo mandar el nombre del grupo", e.message); }
      }
      return { cels: lista.length };
    })),

    rechazar: (gid, cuenta) => yAvisar(enFila(async () => api.rechazar({ grupo: gid, cuenta }))),

    quitar: (gid, cuenta) => yAvisar(enFila(async () => { await _ponerAlDia(); return _quitarCuenta(gid, cuenta); })),

    // renovar las llaves propias del grupo (commit vacío con su ruta nueva). Solo un admin puede mandar Commits.
    renovar: (gid) => yAvisar(enFila(async () => {
      const g0 = await leerGrupo(gid);
      if (!g0 || !_soyAdmin(g0, delHub(gid))) throw usuario("Solo un admin puede renovar las llaves del grupo.");
      return _renovar(gid);
    })),

    // Nombrar a otro admin (M2): un mensaje cifrado de un admin que cada cel guarda en su estado. Ojo: para que esa
    // persona pueda mandar cambios, además el hub la tiene que dejar (hoy el hub solo hace admin a quien crea, al
    // que sigue cuando sale el último admin y a los dos de un directo).
    nombrarAdmin: (gid, cuenta) => yAvisar(enFila(async () => {
      await _ponerAlDia();
      const g = await leerGrupo(gid);
      if (!g || g.activo !== "activo" || !g.estado) throw usuario("Este grupo ya no está activo en este cel.");
      const st = estadoDe(g.estado);
      if (!adminsDe(g, st).has(disp.cuenta)) throw usuario("Solo un admin puede nombrar a otro admin.", "no_admin");
      if (!RE_CUENTA.test(cuenta || "") || !cuentasDe(st).has(cuenta)) throw usuario("Esa persona no está en el grupo.");
      if (adminsDe(g, st).has(cuenta)) return false;
      await _mandarContenido(gid, { tipo: "admins", admins: [...adminsDe(g, st), cuenta] });
      const g2 = await leerGrupo(gid), msjs = await leerMsjs(gid);
      _nombrarAdmins(g2, estadoDe(g2.estado), msjs, [cuenta], disp.cuenta);
      await guardar(g2, msjs);
      return true;
    })),

    salir: (gid) => yAvisar(enFila(async () => {
      await _dejarSucesor(gid);
      try { await api.salir({ grupo: gid }); } catch (e) { if (!(e.status === 403 || e.status === 404)) throw e; }
      await almacen.borrar("grupo:" + gid, "msjs:" + gid);
    })),

    // B3: la pantalla ya avisó que este cel empezó de cero
    avisoVisto: () => { reinicio = false; vista = { ...vista, reinicio: false }; },

    // B8: «Entrar con este cel» a un grupo donde ya está la cuenta (entró desde otro cel): deja el grupo pendiente y,
    // en la siguiente vuelta, se abre el Welcome que el hub le guarda a este cel.
    entrarConEsteCel: (gid) => yAvisar(enFila(async () => {
      if (!RE_GRUPO.test(gid || "")) throw usuario("Ese grupo no se encontró.");
      if (!(await leerGrupo(gid))) await guardar({ ...vacio(gid), activo: "pendiente" }, []);
      sinPedir.delete(gid);
    })),

    borrarDeEsteCel: (gid) => yAvisar(enFila(async () => almacen.borrar("grupo:" + gid, "msjs:" + gid))),

    // «Borrar mis llaves de este cel»: el hub da de baja el dispositivo y aquí se borra todo lo de los grupos
    olvidarEsteCel: () => yAvisar(enFila(async () => {
      try { await api.olvidar({ dispositivo: disp.id }); } catch (e) { if (e.status !== 404) throw e; }
      await almacen.borrarTodo();
      borrarBytes(disp.firma.signKey);
      disp = null; hub = null;
    })),

    renombrar: (gid, nombre) => yAvisar(enFila(async () => {
      const limpio = limpiarNombre(nombre);
      if (!limpio) throw usuario("Escribe un nombre.");
      const g = await leerGrupo(gid);
      if (!g || g.activo !== "activo") throw usuario("Este grupo ya no está activo en este cel.");
      const solo = cuentasDe(estadoDe(g.estado)).size <= 1;
      if (!solo) await _mandarContenido(gid, { tipo: "nombre", nombre: limpio });
      const g2 = await leerGrupo(gid), msjs = await leerMsjs(gid);
      if (g2.nombre !== limpio) { g2.nombre = limpio; msjs.push(sistema("nombre", { cuenta: disp.cuenta, nombre: "Tú", texto: limpio })); }
      await guardar(g2, msjs);
    })),

    cambiarTiempo: (gid, segundos) => yAvisar(enFila(async () => {
      if (!TTLS.includes(segundos)) throw usuario("Ese tiempo no se puede.");
      await api.ttl({ grupo: gid, segundos });
      const g = await leerGrupo(gid);
      if (g) { g.ttl = segundos; await guardar(g, await leerMsjs(g.id)); }
    })),

    mandarTexto: (gid, texto) => yAvisar(enFila(async () => {
      const t = String(texto || "").trim();
      if (!t) throw usuario("Escribe algo.");
      if (t.length > MAX_TEXTO) throw usuario("Es muy largo: parte el mensaje en dos.");
      return _mandarContenido(gid, { tipo: "texto", texto: t });
    })),

    // la nota ya en WAV (voz.js): se rellena y se cifra aquí, se sube el blob y su llave va por MLS
    mandarVoz: (gid, { wav, dur, forma }) => yAvisar(enFila(async () => {
      const { cifrado, llave, iv } = await cifrarNota(wav);
      const r = await api.subirBlob(gid, cifrado);
      if (!r || !RE_BLOB.test(r.blob || "")) throw usuario("La nota no se pudo subir. Intenta otra vez.");
      return _mandarContenido(gid, { tipo: "voz", blob: r.blob, llave, iv, dur: Math.round(dur * 10) / 10, forma: (forma || []).slice(0, 64), mime: "audio/wav" });
    })),

    // una foto ya hecha JPEG (sin EXIF: la pantalla la vuelve a dibujar): se rellena y se cifra como una nota
    mandarFoto: (gid, { jpeg, ancho, alto, mini }) => yAvisar(enFila(async () => {
      if (!(jpeg && jpeg.length) || jpeg.length > MAX_FOTO) throw usuario("Esa foto es muy grande.");
      const { cifrado, llave, iv } = await cifrarNota(jpeg);
      const r = await api.subirBlob(gid, cifrado);
      if (!r || !RE_BLOB.test(r.blob || "")) throw usuario("La foto no se pudo subir. Intenta otra vez.");
      return _mandarContenido(gid, { tipo: "foto", blob: r.blob, llave, iv, ancho: Math.round(ancho), alto: Math.round(alto), mini: String(mini || "").slice(0, MAX_MINI), mime: "image/jpeg" });
    })),

    // «Borrar para todos»: solo mensajes propios ya enviados. Aquí se cambian por «Eliminaste este mensaje» en el mismo
    // guardado en que sale el aviso cifrado; los demás cels hacen lo mismo al recibirlo. El archivo de una foto o
    // una nota sigue en el servidor, cifrado, hasta que se borra solo, pero ya nadie tiene su llave.
    borrarParaTodos: (gid, ids) => yAvisar(enFila(async () => {
      const ms = await leerMsjs(gid);
      const mios = ms.filter((m) => ids.includes(m.id) && m.de === disp.cuenta && ["texto", "voz", "foto"].includes(m.tipo) && RE_ID.test(m.id));
      if (!mios.length) throw usuario("Solo puedes borrar para todos tus mensajes ya enviados.");
      const quitar = new Set(mios.map((m) => m.id));
      await _mandarContenido(gid, { tipo: "borrar", ids: [...quitar] }, null, (g, msjs) => {
        for (let i = 0; i < msjs.length; i++) if (quitar.has(msjs[i].id)) msjs[i] = borradoDe(msjs[i]);
      });
    })),

    // «Borrar para mí» y «Borrar chat»: solo en este cel, sin avisarle a nadie
    borrarParaMi: (gid, ids) => yAvisar(enFila(async () => {
      const g = await leerGrupo(gid);
      if (!g) return;
      const quitar = new Set(ids);
      await guardar(g, (await leerMsjs(gid)).filter((m) => !quitar.has(m.id)));
    })),
    vaciarChat: (gid) => yAvisar(enFila(async () => {
      const g = await leerGrupo(gid);
      if (!g) return;
      g.leidoT = ahora();
      await guardar(g, []);
    })),

    // visto: hasta qué hora ya se leyó (la de cada mensaje, como llegó aquí). Sale callado (no suena en nadie) y
    // solo si avanzó; a quien lo apagó en Mensajes, la pantalla ni lo llama.
    mandarVisto: (gid, hasta) => enFila(async () => {
      const g = await leerGrupo(gid);
      if (!g || g.activo !== "activo" || !g.estado || g.atrasado || !(hasta > (g.vistoMandado || 0))) return false;
      if (cuentasDe(estadoDe(g.estado)).size < 2) return false;
      g.vistoMandado = hasta;
      await almacen.guardar("grupo:" + gid, g);
      try { await _mandarContenido(gid, { tipo: "visto", hasta }); } catch (e) { log(`grupo ${gid}: no salió un visto`, e.message); return false; }
      _armarVista().catch(() => {});
      return true;
    }),

    reintentar: (gid, id) => yAvisar(enFila(async () => {
      const m = (await leerMsjs(gid)).find((x) => x.id === id && x.mio);
      if (!m) return null;
      const { id: _i, de: _d, dispositivo: _p, mio: _m, t: _t, seq: _s, estado: _e, n: _n, tb: _b, r: _r, ...contenido } = m;
      return _mandarContenido(gid, contenido, id);
    })),

    // el JPEG de una foto, ya descifrado y sin relleno
    async fotoDe(m) {
      if (!m || m.tipo !== "foto" || !RE_BLOB.test(m.blob || "")) throw usuario("Esa foto no trae imagen.");
      return descifrarNota(await api.bajarBlob(m.blob), m.llave, m.iv);
    },

    // el audio de una nota, ya descifrado y sin relleno (WAV)
    async audioDe(m) {
      if (!m || m.tipo !== "voz" || !RE_BLOB.test(m.blob || "")) throw usuario("Esa nota no trae audio.");
      return descifrarNota(await api.bajarBlob(m.blob), m.llave, m.iv);
    },

    mensajes: (gid) => leerMsjs(gid),
    grupo: (gid) => leerGrupo(gid),
    marcarLeido: (gid) => enFila(async () => {
      const g = await leerGrupo(gid);
      if (g) { g.leidoT = ahora(); await almacen.guardar("grupo:" + gid, g); _armarVista().catch(() => {}); }
    }),

    // los miembros con su número de seguridad y si ya los verificaste
    async miembros(gid) {
      const g = await leerGrupo(gid);
      const h = delHub(gid);
      if (!g || !g.estado) return { miembros: [], pendientes: (h && h.pendientes) || [] };
      const llaves = (await almacen.leer("llaves")) || {};
      const porCuenta = new Map();
      const admins = adminsDe(g, estadoDe(g.estado));                 // del estado de este cel, no de /lista (M2)
      for (const x of hojas(estadoDe(g.estado))) {
        const yo = disp && x.cuenta === disp.cuenta && x.dispositivo === disp.id;
        const rec = llaves[x.cuenta] && llaves[x.cuenta][x.dispositivo];
        const m = h && (h.miembros || []).find((y) => y.cuenta === x.cuenta);
        if (!porCuenta.has(x.cuenta)) {
          porCuenta.set(x.cuenta, { cuenta: x.cuenta, nombre: nombreDe(g, x.cuenta), color: (m && m.color) || (g.nombres[x.cuenta] || {}).color || "",
            rol: admins.has(x.cuenta) ? "admin" : "miembro", yo: disp && x.cuenta === disp.cuenta, dispositivos: [] });
        }
        porCuenta.get(x.cuenta).dispositivos.push({
          dispositivo: x.dispositivo, yo, numero: await numeroSeguridad(x.pub), codigo: await codigoVerificar(x.cuenta, x.dispositivo, x.pub),
          verificado: !!(rec && rec.verificado && rec.pub === b64(x.pub)),
        });
      }
      const miembros = [...porCuenta.values()].sort((a, b) => (b.yo - a.yo) || (a.rol === "admin" ? -1 : b.rol === "admin" ? 1 : 0) || a.nombre.localeCompare(b.nombre, "es"));
      return { miembros, pendientes: (_soyAdmin(g, h) && h.pendientes) || [] };
    },

    async miNumero() {
      if (!disp) await enFila(async () => {});
      return { numero: await numeroSeguridad(disp.firma.publicKey), codigo: await codigoVerificar(disp.cuenta, disp.id, disp.firma.publicKey) };
    },

    // el QR de otra persona escaneado en persona: si su llave es la que tiene tu grupo, queda «Verificado»
    verificarCodigo: (texto) => yAvisar(enFila(async () => {
      const m = RE_VERIFICAR.exec(String(texto || "").trim());
      if (!m) return { ok: false, motivo: "Ese QR no es un número de seguridad de Ónix." };
      const [, cuenta, dispositivo, hash] = m;
      if (cuenta === disp.cuenta && dispositivo === disp.id) return { ok: false, motivo: "Ese es tu propio código: escanea el de la otra persona." };
      let hoja = null, g = null;
      for (const k of await almacen.claves("grupo:")) {
        const x = await almacen.leer(k);
        if (!x || !x.estado) continue;
        const y = hojas(estadoDe(x.estado)).find((z) => z.cuenta === cuenta && z.dispositivo === dispositivo);
        if (y) { hoja = y; g = x; break; }
      }
      if (!hoja) return { ok: false, motivo: "Esa persona no está en tus grupos todavía." };
      const nombre = nombreDe(g, cuenta);
      if (b64url(await sha256(hoja.pub)) !== hash) {
        return { ok: false, cuenta, nombre, motivo: `No coincide: la llave que tiene tu grupo no es la del cel de ${nombre}. No le mandes nada delicado y avísale.` };
      }
      const llaves = (await almacen.leer("llaves")) || {};
      llaves[cuenta] = llaves[cuenta] || {};
      llaves[cuenta][dispositivo] = { ...(llaves[cuenta][dispositivo] || { desde: ahora() }), pub: b64(hoja.pub), verificado: true };
      await almacen.guardar("llaves", llaves);
      // B4: la cuenta solo queda «Verificada» si todos sus cels lo están; «faltan» dice cuántos más hay sin verificar
      const faltan = hojas(estadoDe(g.estado)).filter((z) => z.cuenta === cuenta && z.dispositivo !== dispositivo
        && !(z.cuenta === disp.cuenta && z.dispositivo === disp.id) && !_verificada(llaves, z)).length;
      return { ok: true, cuenta, nombre, faltan, propio: cuenta === disp.cuenta };
    })),

    // después de comparar los 60 números a ojo
    marcarVerificado: (cuenta, dispositivo, si = true) => yAvisar(enFila(async () => {
      for (const k of await almacen.claves("grupo:")) {
        const x = await almacen.leer(k);
        const y = x && x.estado && hojas(estadoDe(x.estado)).find((z) => z.cuenta === cuenta && z.dispositivo === dispositivo);
        if (!y) continue;
        const llaves = (await almacen.leer("llaves")) || {};
        llaves[cuenta] = llaves[cuenta] || {};
        llaves[cuenta][dispositivo] = { ...(llaves[cuenta][dispositivo] || { desde: ahora() }), pub: b64(y.pub), verificado: !!si };
        await almacen.guardar("llaves", llaves);
        return true;
      }
      return false;
    })),
  };
  return cliente;
}

export const TIEMPOS = TTLS;
export { deB64url };
