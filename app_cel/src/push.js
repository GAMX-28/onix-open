// Avisos del teléfono (Web Push): la app, instalada en la pantalla de inicio, recibe alarmas y avisos como
// notificaciones normales del cel, con botones «Ya» y «10 min más». Sin Pushover ni ntfy.
import { api } from "./base.js";

export const PUSH_POSIBLE = typeof window !== "undefined" && "serviceWorker" in navigator && "PushManager" in window
  && "Notification" in window;

// iPhone: solo funciona con la app agregada a la pantalla de inicio (iOS 16.4+); en Safari suelto no existe PushManager
export function registrarSW() {
  if (!("serviceWorker" in navigator)) return Promise.resolve(null);
  return navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => null);
}

function aBytes(b64) {
  const s = (b64 + "=".repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(s), out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

export async function suscripcionActual() {
  if (!PUSH_POSIBLE) return null;
  const reg = await navigator.serviceWorker.getRegistration("/");
  if (!reg) return null;
  return reg.pushManager.getSubscription();
}

// Pide permiso y suscribe este teléfono. Regresa {ok, error}.
export async function activarAvisos() {
  if (!PUSH_POSIBLE) return { ok: false, error: "Este navegador no puede recibir avisos" };
  const info = await api("/app/push/clave");
  if (!info.activo) return { ok: false, error: "Tu nube no tiene avisos del teléfono todavía" };
  const permiso = await Notification.requestPermission();
  if (permiso !== "granted") return { ok: false, error: "No diste permiso de notificaciones" };
  const reg = (await registrarSW()) || (await navigator.serviceWorker.ready);
  const nueva = () => reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: aBytes(info.clave) });
  const mandar = (s) => api("/app/push/suscribir", { sub: s.toJSON(), nota: navigator.userAgent.slice(0, 80) });
  let sub = await reg.pushManager.getSubscription();
  const vieja = !!sub;
  if (!sub) sub = await nueva();
  let r = await mandar(sub);
  // el cel creía estar suscrito pero la nube ya no lo tenía (Apple o Google la dieron de baja y la nube la borró):
  // esa suscripción ya no sirve, se saca una nueva
  if (r.ok && vieja && r.nuevo) {
    await sub.unsubscribe().catch(() => {});
    sub = await nueva();
    r = await mandar(sub);
  }
  guardar(APAGADOS, "");
  return r.ok ? { ok: true } : { ok: false, error: r.error || "No se pudo suscribir" };
}

// Avisos prendidos de fábrica. Cada vez que abres la app este cel se vuelve a anotar en tu nube, así una
// suscripción que se murió por su cuenta se repone sola. Si todavía no has dado permiso, lo pide con tu primer toque
// (el iPhone solo deja pedirlo después de que tocas algo). Si dijiste que no, o los apagaste en Ajustes, no insiste.
const APAGADOS = "onix_avisos_apagados";
function leer(k) { try { return localStorage.getItem(k) || ""; } catch (e) { return ""; } }
function guardar(k, v) { try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch (e) { /* sin almacenamiento */ } }
const IPHONE = typeof navigator !== "undefined" && /iPhone|iPad|iPod/.test(navigator.userAgent || "");
const INSTALADA = typeof window !== "undefined" && ((window.matchMedia && window.matchMedia("(display-mode: standalone)").matches)
  || navigator.standalone === true);
let revisado = 0, esperandoToque = false;
export function mantenerAvisos() {
  if (!PUSH_POSIBLE || /OnixApp/.test(navigator.userAgent || "") || (IPHONE && !INSTALADA)) return;
  if (leer(APAGADOS) || Notification.permission === "denied") return;
  if (Notification.permission === "granted") {
    if (Date.now() - revisado < 10 * 60 * 1000) return;        // con una vez cada 10 minutos basta
    revisado = Date.now();
    activarAvisos().catch(() => { revisado = 0; });             // sin sesión todavía: se vuelve a intentar al regresar
    return;
  }
  if (esperandoToque) return;
  esperandoToque = true;
  const alTocar = () => {
    document.removeEventListener("click", alTocar, true);
    esperandoToque = false;
    activarAvisos().catch(() => {});
  };
  document.addEventListener("click", alTocar, true);
}

export async function apagarAvisos() {
  guardar(APAGADOS, "1");                                       // los apagaste tú: ya no se prenden solos
  const sub = await suscripcionActual();
  if (sub) {
    await api("/app/push/quitar", { endpoint: sub.endpoint }).catch(() => {});
    await sub.unsubscribe().catch(() => {});
  }
  return { ok: true };
}

export const probarAvisos = () => api("/app/push/probar", {});
