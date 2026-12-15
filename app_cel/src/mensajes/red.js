// «Por Tor» en Mensajes (6.00): pregunta a la nube (/app/red) si tu conexión con ella va por Tor al abrir Mensajes,
// cada 60 s mientras está abierto y al volver a la app. Si la pregunta falla, no se enseña nada. No se guarda en el
// dispositivo: vive en la memoria de esta sesión de la app (así el aviso «Vas por Tor» sale una vez por sesión).
import { useEffect, useSyncExternalStore } from "react";
import { api } from "../base.js";
import { siguienteTor, TOR_AVISO } from "./logica.js";

const CADA_MS = 60000;
const RECIENTE_MS = 15000;               // pasar de la lista a un chat no vuelve a preguntar si se acaba de preguntar
let estado = { tor: false, avisado: false };
let usos = 0, reloj = 0, ultimo = 0, yendo = null;
const oyentes = new Set(), avisadores = new Set();   // avisadores: el aviso de cada pantalla abierta
const suscribir = (f) => { oyentes.add(f); return () => oyentes.delete(f); };
const escondida = () => typeof document !== "undefined" && document.visibilityState === "hidden";

export function consultarTor() {
  if (yendo) return yendo;
  ultimo = Date.now();
  yendo = api("/app/red").catch(() => null).then((r) => {
    yendo = null;
    const e = siguienteTor(estado, r);
    if (e.avisar) {
      const quien = [...avisadores].pop();
      if (quien) { try { quien.f(TOR_AVISO); } catch (x) { /* sin aviso: queda la pastilla */ } }
      else e.avisado = false;                                     // nadie lo pudo enseñar: que salga la próxima vez
    }
    const cambio = e.tor !== estado.tor;
    estado = { tor: e.tor, avisado: e.avisado };
    if (cambio) oyentes.forEach((f) => { try { f(); } catch (x) { /* una pantalla que ya no está */ } });
  });
  return yendo;
}

const alVolver = () => { if (!escondida()) consultarTor(); };
const cadaRato = () => { if (!escondida()) consultarTor(); };

function arrancar() {
  usos++;
  if (usos === 1) {
    if (Date.now() - ultimo > RECIENTE_MS) consultarTor();
    reloj = setInterval(cadaRato, CADA_MS);
    if (typeof document !== "undefined") document.addEventListener("visibilitychange", alVolver);
  }
  return () => {
    usos = Math.max(0, usos - 1);
    if (usos === 0) {
      clearInterval(reloj);
      if (typeof document !== "undefined") document.removeEventListener("visibilitychange", alVolver);
    }
  };
}

// true cuando la nube dice que vas por Tor. «aviso»: el de la app (useAviso), para el «Vas por Tor» de la primera vez.
export function usePorTor(aviso) {
  const tor = useSyncExternalStore(suscribir, () => estado.tor, () => false);
  useEffect(() => {
    if (typeof aviso !== "function") return undefined;
    const yo = { f: aviso };
    avisadores.add(yo);
    return () => { avisadores.delete(yo); };
  }, [aviso]);
  useEffect(() => arrancar(), []);
  return tor;
}
