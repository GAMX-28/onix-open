// Ayuda para las pruebas de integración de los Grupos: levanta el walkie_hub.py de verdad (Python, 127.0.0.1, puerto
// al azar, carpeta temporal) y arma cels de node con las rutas de api.js contra ese hub. No es una prueba: la usan
// integracion_hub.test.mjs (la historia completa) e integracion_hub_malo.test.mjs (una nube tramposa en medio).
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, readdirSync, statSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import net from "node:net";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { crearCliente } from "./mls.js";
import { crearApi } from "./api.js";
import { abrirAlmacen, memoriaCruda, nuevaLlave } from "./almacen.js";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const HUB_PY = path.resolve(AQUI, "../../../nube/walkie_hub.py");
export const hayPython = (() => { try { return spawnSync("python3", ["--version"]).status === 0; } catch (e) { return false; } })();

// ------------------------------------------------------------ el hub de verdad
const puertoLibre = () => new Promise((ok, mal) => {
  const s = net.createServer();
  s.once("error", mal);
  s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => ok(p)); });
});

export async function levantarHub() {
  const carpeta = mkdtempSync(path.join(tmpdir(), "onix-hub-"));
  const puerto = await puertoLibre();
  const hijo = spawn("python3", [HUB_PY], {
    env: { ...process.env, ONIX_WALKIE_PUERTO: String(puerto), ONIX_WALKIE_DIR: carpeta, PYTHONDONTWRITEBYTECODE: "1" },
    stdio: ["ignore", "pipe", "pipe"],
  });
  const log = [];
  let muerto = false;
  const salio = new Promise((r) => hijo.once("exit", () => { muerto = true; r(); }));
  hijo.stdout.on("data", (d) => log.push(d));
  hijo.stderr.on("data", (d) => log.push(d));
  const base = `http://127.0.0.1:${puerto}`;
  for (let i = 0; ; i++) {
    try { if ((await fetch(base + "/salud")).ok) break; } catch (e) { /* todavía no escucha */ }
    if (muerto || i > 100) throw new Error("el hub no levantó: " + Buffer.concat(log).toString());
    await new Promise((r) => setTimeout(r, 100));
  }
  return {
    base, carpeta, puerto,
    log: () => Buffer.concat(log),
    // corre un pedacito de SQL en walkie.db desde otro proceso (solo para lo que el hub no deja hacer por sus rutas)
    sql(sentencia, ...args) {
      const r = spawnSync("python3", ["-c", "import sqlite3,sys,json\nc=sqlite3.connect(sys.argv[1],timeout=10)\nr=c.execute(sys.argv[2],json.loads(sys.argv[3])).fetchall()\nc.commit()\nprint(json.dumps(r))",
        path.join(carpeta, "walkie.db"), sentencia, JSON.stringify(args)]);
      if (r.status !== 0) throw new Error(r.stderr.toString());
      return JSON.parse(r.stdout.toString());
    },
    async apagar() {
      if (!muerto) hijo.kill("SIGTERM");
      await salio;
    },
    borrar() { rmSync(carpeta, { recursive: true, force: true }); },
  };
}

// ------------------------------------------------------------ el adaptador: api.js de verdad, sobre HTTP, al hub
// Hace lo que la nube: quita «/app/walkie» de la ruta y le pone la cuenta y la llave. Los errores salen como los de
// base.js (e.status y e.datos). Guarda cada petición y su respuesta: si algo del contrato no cuadra, se ve exacto.
export function adaptador(hub, cuenta, bitacora = [], ganchos = new Map(), trampa = {}) {
  const cab = { "X-Walkie-Cuenta": cuenta.id, "X-Walkie-Llave": cuenta.llave };
  const aHub = (ruta) => hub.base + ruta.replace(/^\/app\/walkie/, "");
  const pedir = async (ruta, cuerpo, tipo) => {
    const accion = ruta.replace(/^\/app\/walkie\/(grupos\/)?/, "").split("?")[0];
    const gancho = ganchos.get(`${cuenta.nombre}:${accion}`);
    if (gancho) { ganchos.delete(`${cuenta.nombre}:${accion}`); await gancho(); }
    const op = { headers: { ...cab } };
    if (trampa.peticion && cuerpo !== undefined && !tipo) cuerpo = await trampa.peticion(accion, cuerpo);
    if (cuerpo !== undefined) {
      op.method = "POST";
      op.headers["Content-Type"] = tipo || "application/json";
      op.body = tipo ? cuerpo : JSON.stringify(cuerpo);
    }
    const r = await fetch(aHub(ruta), op);
    const t = r.headers.get("Content-Type") || "";
    let d = t.includes("json") ? await r.json() : await r.text();
    if (trampa.respuesta && r.ok) d = await trampa.respuesta(accion, d);
    bitacora.push({ quien: cuenta.nombre, metodo: op.method || "GET", ruta: ruta.replace(/^\/app\/walkie/, ""), accion, status: r.status,
      cuerpo: tipo ? `<${cuerpo.length} bytes>` : cuerpo, respuesta: d });
    if (!r.ok) {
      const e = new Error((d && d.error) || `Error ${r.status}`);
      e.status = r.status; e.datos = d;
      throw e;
    }
    return d;
  };
  const bajar = async (ruta) => {
    const r = await fetch(aHub(ruta), { headers: cab });
    bitacora.push({ quien: cuenta.nombre, metodo: "GET", ruta: ruta.replace(/^\/app\/walkie/, ""), accion: "blob", status: r.status });
    if (!r.ok) { const e = new Error(`Error ${r.status}`); e.status = r.status; throw e; }
    return new Uint8Array(await r.arrayBuffer());
  };
  return crearApi(pedir, bajar);
}

export async function registrar(hub, nombre) {
  const r = await fetch(hub.base + "/registrar", { method: "POST", body: JSON.stringify({ nombre }) });
  return { ...(await r.json()), nombre };
}

export async function nuevoCel(hub, cuenta, bitacora, ganchos, trampa) {
  const crudo = memoriaCruda();
  const almacen = await abrirAlmacen({ crudo, llave: await nuevaLlave() });
  const avisos = [];
  const cliente = crearCliente({ api: adaptador(hub, cuenta, bitacora, ganchos, trampa), almacen, candado: null, log: (...a) => avisos.push(a.join(" ")) });
  return { cliente, almacen, crudo, cuenta, avisos };
}

export const textos = async (cel, gid) => (await cel.cliente.mensajes(gid)).filter((m) => m.tipo === "texto").map((m) => m.texto);
export const sistemas = async (cel, gid) => (await cel.cliente.mensajes(gid)).filter((m) => m.tipo === "sistema").map((m) => `${m.que}:${m.cuenta || ""}`);

// todos los archivos de una carpeta, con sus bytes
export function archivos(carpeta) {
  const fuera = [];
  for (const n of readdirSync(carpeta)) {
    const r = path.join(carpeta, n), s = statSync(r);
    if (s.isDirectory()) fuera.push(...archivos(r)); else fuera.push({ ruta: r, bytes: readFileSync(r), modo: s.mode & 0o777 });
  }
  return fuera;
}
// las formas en que un secreto podría quedar guardado: tal cual, UTF-16, base64 (en sus tres corrimientos) y hex
export function formas(nombre, bytes) {
  const b = Buffer.from(bytes), f = [{ nombre, aguja: b }];
  if (b.length >= 6) {
    f.push({ nombre: nombre + " (hex)", aguja: Buffer.from(b.toString("hex")) });
    for (let c = 0; c < 3; c++) {                                        // base64 sin importar dónde empiece
      const t = Buffer.concat([Buffer.alloc(c), b]).toString("base64");
      const medio = t.slice(Math.ceil((c * 4) / 3) + (c ? 1 : 0), t.length - 4);
      if (medio.length >= 8) f.push({ nombre: `${nombre} (base64 +${c})`, aguja: Buffer.from(medio) });
    }
  }
  return f;
}
export const texto16 = (t) => Buffer.from(t, "utf16le");

