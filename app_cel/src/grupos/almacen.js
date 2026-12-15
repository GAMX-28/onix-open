// Lo guardado de los Grupos del Walkie en el cel: IndexedDB «onix-grupos», cifrado en reposo.
//
// Cómo lo vive la persona: nada, se guarda solo. Si borra los datos del navegador pierde las llaves y el historial
// de los grupos y su cel vuelve a entrar como un dispositivo nuevo (por diseño no hay respaldo en la nube).
//
// Contra qué protege, sin prometer de más (auditoría del cifrado, 1 dic 2026, B1): cada valor va cifrado con
// AES-256-GCM con una llave de WebCrypto NO extraíble que vive en la misma base. Eso protege de que el código de la
// página LEA la llave (solo puede usarla). No protege de quien copie el perfil completo del navegador: hasta donde se
// sabe, Chrome y Android guardan esa llave sin envolver junto a los datos (solo WebKit, en iPhone y Mac, la envuelve
// con una llave del Llavero), así que con la carpeta entera se puede abrir todo. Tampoco protege de un cel
// desbloqueado ni de código que corra dentro de la app. No se probó en un cel de verdad qué guarda cada navegador.
//
// Cada registro lleva su IV de 12 bytes al azar y su nombre como dato asociado (AAD): un registro copiado encima de
// otro no se descifra. Para las pruebas en node se inyecta un almacén crudo en memoria (memoriaCruda) y el cifrado
// es el mismo.
//
// Lo que NO hay (B2): protección contra regresar un registro a una versión anterior. El dato asociado liga el nombre,
// no la versión: quien pueda escribir en la base puede volver a poner un «llaves» o el estado de un grupo de antes.
// Ligar un contador a cada registro no lo arregla: el contador viviría en la misma base y se regresaría junto con
// todo lo demás; haría falta un lugar que el atacante no pueda escribir, y una página web no lo tiene. Ya requiere
// acceso al cel desbloqueado o a sus archivos, que es justo lo que ningún cifrado en reposo cubre aquí.
import { b64, deB64, utf8, deUtf8, aleatorio } from "./bytes.js";

const NOMBRE_BD = "onix-grupos";
const VERSION_BD = 1;
const DATOS = "datos";
const LLAVES = "llaves";
const LLAVE_MAESTRA = "maestra";
const AAD = "onix-grupos/v1/";

// ------------------------------------------------------------ lo crudo: en memoria (pruebas) o IndexedDB (el cel)
export function memoriaCruda() {
  const m = new Map();
  return {
    m,
    async leer(k) { return m.has(k) ? structuredClone(m.get(k)) : undefined; },
    async guardar(pares) { for (const [k, v] of pares) m.set(k, structuredClone(v)); },
    async borrar(ks) { for (const k of ks) m.delete(k); },
    async claves() { return [...m.keys()]; },
  };
}

const pedido = (r) => new Promise((ok, mal) => { r.onsuccess = () => ok(r.result); r.onerror = () => mal(r.error); });
const fin = (tx) => new Promise((ok, mal) => { tx.oncomplete = () => ok(); tx.onerror = () => mal(tx.error); tx.onabort = () => mal(tx.error); });

function abrirBD() {
  return new Promise((ok, mal) => {
    const r = indexedDB.open(NOMBRE_BD, VERSION_BD);
    r.onupgradeneeded = () => {
      const db = r.result;
      if (!db.objectStoreNames.contains(DATOS)) db.createObjectStore(DATOS);
      if (!db.objectStoreNames.contains(LLAVES)) db.createObjectStore(LLAVES);
    };
    r.onsuccess = () => ok(r.result);
    r.onerror = () => mal(r.error);
    r.onblocked = () => mal(new Error("La base de los grupos está abierta en otra pestaña con otra versión"));
  });
}

function idbCruda(db) {
  return {
    async leer(k) { return pedido(db.transaction(DATOS, "readonly").objectStore(DATOS).get(k)); },
    async guardar(pares) {
      const tx = db.transaction(DATOS, "readwrite"), s = tx.objectStore(DATOS);   // todo junto o nada
      for (const [k, v] of pares) s.put(v, k);
      return fin(tx);
    },
    async borrar(ks) {
      const tx = db.transaction(DATOS, "readwrite"), s = tx.objectStore(DATOS);
      for (const k of ks) s.delete(k);
      return fin(tx);
    },
    async claves() { return (await pedido(db.transaction(DATOS, "readonly").objectStore(DATOS).getAllKeys())).map(String); },
  };
}

// La llave maestra: AES-GCM de 256 bits, no extraíble, guardada como CryptoKey (el navegador la guarda sin dejar
// leer sus bytes). Si dos pestañas la crean al mismo tiempo, gana la primera y la otra usa esa.
async function llaveMaestra(db) {
  const leer = () => pedido(db.transaction(LLAVES, "readonly").objectStore(LLAVES).get(LLAVE_MAESTRA));
  const hay = await leer();
  if (hay) return hay;
  const nueva = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  try {
    const tx = db.transaction(LLAVES, "readwrite");
    tx.objectStore(LLAVES).add(nueva, LLAVE_MAESTRA);
    await fin(tx);
    return nueva;
  } catch (e) {
    const otra = await leer();
    if (otra) return otra;
    throw e;
  }
}

export async function nuevaLlave() {
  return crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

// ------------------------------------------------------------ valores: JSON con bytes y bigint marcados
const aTexto = (v) => JSON.stringify(v, (k, x) => {
  if (x instanceof Uint8Array) return { $b: b64(x) };
  if (typeof x === "bigint") return { $n: x.toString() };
  return x;
});
const deTexto = (t) => JSON.parse(t, (k, x) => {
  if (x && typeof x === "object" && !Array.isArray(x)) {
    const ks = Object.keys(x);
    if (ks.length === 1 && ks[0] === "$b" && typeof x.$b === "string") return deB64(x.$b);
    if (ks.length === 1 && ks[0] === "$n" && typeof x.$n === "string") return BigInt(x.$n);
  }
  return x;
});

export class ErrorAlmacen extends Error {}

// El almacén que usan los grupos: leer, guardar (varios a la vez, todo o nada), borrar y listar claves por prefijo.
export function almacenCifrado(crudo, llave) {
  const cifrar = async (clave, valor) => {
    const iv = aleatorio(12);
    const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: utf8(AAD + clave) }, llave, utf8(aTexto(valor)));
    return { v: 1, iv, ct: new Uint8Array(ct) };
  };
  const descifrar = async (clave, reg) => {
    if (!reg || reg.v !== 1 || !(reg.iv instanceof Uint8Array) || !(reg.ct instanceof Uint8Array)) throw new ErrorAlmacen(`registro raro en ${clave}`);
    let claro;
    try {
      claro = await crypto.subtle.decrypt({ name: "AES-GCM", iv: reg.iv, additionalData: utf8(AAD + clave) }, llave, reg.ct);
    } catch (e) {
      throw new ErrorAlmacen(`no se pudo descifrar ${clave}`);
    }
    return deTexto(deUtf8(new Uint8Array(claro)));
  };
  return {
    async leer(clave, defecto) {
      const reg = await crudo.leer(clave);
      return reg === undefined ? defecto : descifrar(clave, reg);
    },
    async guardar(clave, valor) { return this.guardarVarios({ [clave]: valor }); },
    async guardarVarios(obj) {
      const pares = [];
      for (const [k, v] of Object.entries(obj)) pares.push([k, await cifrar(k, v)]);
      return crudo.guardar(pares);
    },
    async borrar(...claves) { return crudo.borrar(claves.flat()); },
    async claves(prefijo = "") { return (await crudo.claves()).filter((k) => k.startsWith(prefijo)); },
    async borrarTodo() { return crudo.borrar(await crudo.claves()); },
  };
}

// En el cel: la base de verdad. En las pruebas: abrirAlmacen({ crudo: memoriaCruda(), llave }).
export async function abrirAlmacen({ crudo, llave } = {}) {
  if (crudo) return almacenCifrado(crudo, llave || await nuevaLlave());
  if (typeof indexedDB === "undefined") throw new ErrorAlmacen("Este navegador no deja guardar los grupos");
  const db = await abrirBD();
  return almacenCifrado(idbCruda(db), await llaveMaestra(db));
}
