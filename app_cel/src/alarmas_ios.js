// En la app de iPhone: lo que viene en Ónix (alarmas, timers y recordatorios) se programa como alarmas de verdad del
// iPhone con AlarmKit (el plugin OnixAlarmas de app_ios/recursos/SceneDelegate.swift). Suenan aunque el cel esté en
// silencio, en modo enfoque o bloqueado. Se llama cada vez que Inicio pide /app/inicio: al abrir la app, al volver a
// ella y al poner o quitar algo. En Safari o en un iPhone sin iOS 26 no hace nada (ahí siguen los avisos de la app y Pushover).
let plugin = null;
function elPlugin() {
  if (plugin !== null) return plugin;
  const C = typeof window !== "undefined" ? window.Capacitor : null;
  plugin = false;
  if (C && C.isNativePlatform && C.isNativePlatform())          // igual que la isla: el puente nativo, sin registerPlugin
    plugin = (C.Plugins && C.Plugins.OnixAlarmas) || (C.registerPlugin && C.isPluginAvailable && C.isPluginAvailable("OnixAlarmas") ? C.registerPlugin("OnixAlarmas") : false);
  return plugin;
}

const titulo = (r) => {
  const t = (r.texto || "").trim();
  if (r.tipo === "timer") return t && !/^timer de /i.test(t) ? `Timer: ${t}` : "Se acabó el timer";
  if (r.tipo === "alarma") return t || "Alarma";
  return t ? `Recordatorio: ${t}` : "Recordatorio";
};

let ultima = "";
export function sincronizarAlarmas(v) {
  const P = elPlugin();
  if (!P || !v || !Array.isArray(v.pendientes)) return;
  // la hora del servidor y la del cel no son idénticas: se programa con la diferencia que mandó el servidor
  const desfase = v.ahora ? v.ahora - (v.recibido || Date.now() / 1000) : 0;
  const alarmas = v.pendientes.filter((r) => r && r.id != null && r.cuando)
    .map((r) => ({ id: String(r.id), fecha: Math.round((r.cuando - desfase) * 1000), titulo: titulo(r) }))
    .filter((a) => a.fecha > Date.now() + 2000)
    .sort((a, b) => a.fecha - b.fecha).slice(0, 40);
  const firma = JSON.stringify(alarmas);
  if (firma === ultima) return;                     // nada cambió: no se molesta al sistema
  ultima = firma;
  P.sincronizar({ alarmas }).catch(() => { ultima = ""; });
}

export function estadoAlarmas() {
  const P = elPlugin();
  return P ? P.estado().catch(() => ({ disponible: false })) : Promise.resolve({ disponible: false });
}
export function pedirPermisoAlarmas() {
  const P = elPlugin();
  return P ? P.pedirPermiso().catch(() => ({ permiso: "no" })) : Promise.resolve({ permiso: "no" });
}
