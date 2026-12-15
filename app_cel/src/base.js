// Lo que usan todas las pantallas: hablar con el servidor, formatos y guardado local.

// ¿la app se abrió por tu red de Tailscale? (por la IP 100.x o por el nombre de tu nube): ahí se puede abrir su escritorio
export const enTuRed = typeof location !== "undefined" && !/^(localhost|127\.|\[::1\])/.test(location.hostname);
// el escritorio de la nube (para iniciar sesión, un captcha o pagar lo que Ónix dejó listo): mismo nombre, puerto 6080
// (por alex.onixpin.com el puerto 6080 no pasa por Cloudflare: el escritorio va directo por Tailscale, a la IP de tu nube)
const IP_NUBE = "100.64.0.10";
export const urlEscritorioNube = () => {
  const h = location.hostname;
  const directo = /^100\.\d+\.\d+\.\d+$/.test(h) || /\.ts\.net$/.test(h);
  return `http://${directo ? h : IP_NUBE}:6080/vnc.html?autoconnect=1&resize=scale&reconnect=1`;
};
export const abrirEscritorioNube = () => window.open(urlEscritorioNube(), "_blank");

export async function api(ruta, cuerpo, tipo, _otraVez) {
  // X-Onix también en los GET (dic 2026): las rutas de los grupos la exigen contra CSRF y a las demás no les estorba
  const op = { credentials: "same-origin", cache: "no-store", headers: { "X-Onix": "1" } };
  if (cuerpo !== undefined) {
    op.method = "POST";
    op.headers = { "X-Onix": "1", "Content-Type": tipo || "application/json" };
    op.body = tipo ? cuerpo : JSON.stringify(cuerpo);
  }
  // el Recordatorio de pausa cuenta las órdenes que mandas desde la app (reflejo.jsx › AvisoPausa)
  if (ruta === "/app/orden" && !_otraVez && typeof document !== "undefined") document.dispatchEvent(new Event("onix-orden"));
  const r = await fetch(ruta, op);
  // 401 de verdad es «tu sesión se cerró» («entra de nuevo»): la app se recarga y te manda a entrar. Un 401 de otra cosa
  // (una ruta que la nube no conoce y pide token) ya no te saca de donde estabas: solo dice que no se pudo
  if (r.status === 401) {
    let e = {};
    try { e = await r.clone().json(); } catch (x) { /* no era JSON */ }
    if (!e.error || /entra de nuevo|sesi[oó]n/i.test(e.error)) { location.reload(); throw new Error("Tu sesión se cerró"); }
    throw new Error("Esto todavía no está disponible aquí");
  }
  const t = r.headers.get("Content-Type") || "";
  const d = t.includes("json") ? await r.json() : await r.text();
  // algo delicado: el servidor pide confirmar que eres tú (Face ID o contraseña) y se vuelve a intentar una vez
  if (r.status === 403 && d && d.reauth && !_otraVez && typeof window !== "undefined" && window.__onixReauth
      && await window.__onixReauth()) return api(ruta, cuerpo, tipo, true);
  // un dispositivo nuevo sin confirmar (o el tope del plan lleno): la app enseña «Confirma este dispositivo»
  if (r.status === 403 && d && d.verificar_dispositivo && typeof window !== "undefined") {
    window.__onixVerificando = true;
    document.dispatchEvent(new CustomEvent("onix-verificar"));
  }
  // el código va en el error (e.status): los grupos necesitan distinguir un 409 «la época ya cambió» de lo demás
  if (!r.ok) {
    const e = new Error((d && d.error) || (typeof d === "string" && d) || `Error ${r.status}`);
    e.status = r.status; e.datos = d;                                // p. ej. {"motivo": "epoca"} de un 409
    throw e;
  }
  return d;
}

export const mmss = (s) => {
  s = Math.max(0, Math.round(s || 0));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(x).padStart(2, "0")}` : `${m}:${String(x).padStart(2, "0")}`;
};
export const minutos = (s) => {
  const m = Math.round((s || 0) / 60);
  return m < 1 ? `${Math.round(s || 0)} s` : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${m % 60 ? (m % 60) + " min" : ""}`.trim();
};
export const hora = (t) => new Date(t * 1000).toLocaleTimeString("es-MX", { hour: "numeric", minute: "2-digit" });
export function dia(t) {
  const d = new Date(t * 1000), hoy = new Date();
  const a = new Date(hoy.getFullYear(), hoy.getMonth(), hoy.getDate()).getTime();
  const b = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const n = Math.round((a - b) / 86400000);
  if (n === 0) return "Hoy";
  if (n === 1) return "Ayer";
  if (n === -1) return "Mañana";
  if (n < 0 && n > -7) return d.toLocaleDateString("es-MX", { weekday: "long" }).replace(/^./, (c) => c.toUpperCase());
  if (n < 0) return d.toLocaleDateString("es-MX", { weekday: "long", day: "numeric", month: "long",
    year: d.getFullYear() !== hoy.getFullYear() ? "numeric" : undefined }).replace(/^./, (c) => c.toUpperCase());
  if (n < 7) return d.toLocaleDateString("es-MX", { weekday: "long" }).replace(/^./, (c) => c.toUpperCase());
  return d.toLocaleDateString("es-MX", { day: "numeric", month: "long", year: n > 300 ? "numeric" : undefined });
}
export const segundos = (x) => (typeof x === "number" ? x : String(x || "").split(":").reduce((a, b) => a * 60 + (+b || 0), 0));

export const guardar = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* sin almacenamiento */ } };
export const leer = (k, d) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } };

// La hoja de compartir del iPhone (Guardar en Archivos, WhatsApp, Correo, AirDrop...). Safari solo la abre si se
// llama en el mismo toque, sin esperar nada antes: por eso el archivo ya debe estar listo cuando se toca.
// Si el iPhone no la deja abrir, las imágenes salen en grande para guardarlas manteniéndolas presionadas.
export function compartir(archivo) {
  try {
    if (navigator.share && (!navigator.canShare || navigator.canShare({ files: [archivo] }))) {
      return navigator.share({ files: [archivo] }).then(() => true, (e) => (e && e.name === "AbortError" ? true : plan_b(archivo)));
    }
  } catch (e) { /* sin hoja de compartir */ }
  return Promise.resolve(plan_b(archivo));
}
function plan_b(archivo) {
  if (/^image\//.test(archivo.type) && /iPhone|iPad/.test(navigator.userAgent)) {
    const url = URL.createObjectURL(archivo), velo = document.createElement("div");
    velo.className = "ver-imagen";
    // armado con nodos, sin innerHTML (auditoría dic 2026: el paso que sigue en la CSP es require-trusted-types-for)
    const pie = document.createElement("div"), img = document.createElement("img"), listo = document.createElement("button");
    pie.className = "vi-pie"; pie.textContent = "Mantén presionada la imagen para guardarla o compartirla";
    img.alt = ""; img.src = url;
    listo.type = "button"; listo.textContent = "Listo";
    listo.onclick = () => { velo.remove(); URL.revokeObjectURL(url); };
    velo.append(pie, img, listo);
    document.body.appendChild(velo);
    return true;
  }
  const a = document.createElement("a"); a.href = URL.createObjectURL(archivo); a.download = archivo.name;
  document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  return true;
}
