// Las rutas de los Grupos del Walkie (docs/GRUPOS.md) vía la nube de cada quien: /app/walkie/grupos/<accion>.
// La nube les pone la cuenta y la llave del Walkie y las pasa al hub. Aquí solo van y vienen paquetes ya cifrados.
import { api } from "../base.js";

const R = "/app/walkie/grupos/";
const enc = encodeURIComponent;

// el blob de una nota (bytes cifrados): fetch directo porque api() lo leería como texto
async function bajarCrudo(ruta) {
  const r = await fetch(ruta, { credentials: "same-origin", cache: "no-store", headers: { "X-Onix": "1" } });
  if (!r.ok) {
    let msj = "";
    try { msj = (await r.json()).error || ""; } catch (e) { /* no era JSON */ }
    const e = new Error(msj || (r.status === 404 ? "Esa nota ya se borró" : `Error ${r.status}`)); e.status = r.status; throw e;
  }
  return new Uint8Array(await r.arrayBuffer());
}

export function crearApi(pedir = api, bajar = bajarCrudo) {
  return {
    yo: async () => (await pedir("/app/walkie/amigos")).yo,
    llaves: (d) => pedir(R + "llaves", d),
    crear: (d) => pedir(R + "crear", d),
    lista: () => pedir(R + "lista"),
    invitar: (d) => pedir(R + "invitar", d),
    unirse: (d) => pedir(R + "unirse", d),
    paquetes: (d) => pedir(R + "paquetes", d),
    aprobar: (d) => pedir(R + "aprobar", d),
    rechazar: (d) => pedir(R + "rechazar", d),
    quitar: (d) => pedir(R + "quitar", d),
    salir: (d) => pedir(R + "salir", d),
    mandar: (d) => pedir(R + "mandar", d),
    ttl: (d) => pedir(R + "ttl", d),
    olvidar: (d) => pedir(R + "olvidar", d),
    // desde: «G1:12,G2:40» (lo último procesado de cada grupo); ack: los Welcome ya guardados, «id,id»
    bandeja: ({ dispositivo, desde = "", espera = 0, ack = "" }) =>
      pedir(`${R}bandeja?dispositivo=${enc(dispositivo)}&desde=${enc(desde)}&espera=${Math.max(0, Math.floor(espera))}${ack ? `&ack=${enc(ack)}` : ""}`),
    subirBlob: (grupo, bytes) => pedir(`${R}blob?grupo=${enc(grupo)}`, bytes, "application/octet-stream"),
    bajarBlob: (id) => bajar(`${R}blob/${enc(id)}`),
  };
}
