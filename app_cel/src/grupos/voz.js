// Notas de voz de los Grupos del Walkie: grabar, pasar a WAV 16 kHz mono, sacar la forma y cifrar el audio.
//
// El audio nunca sale en claro del cel: se cifra con AES-256-GCM (WebCrypto), con una llave nueva y un IV de 12
// bytes al azar por nota, y solo se sube el blob cifrado. La llave y el IV viajan dentro del mensaje MLS (que el
// servidor no puede abrir). Sin dato asociado (AAD): la llave es de un solo uso.
//
// Antes de cifrar, la nota se rellena hasta el siguiente múltiplo de 256 KB, con su largo real (4 bytes, big endian)
// al principio y ceros al final, todo dentro de lo cifrado. El servidor no ve el largo exacto, pero sí el escalón:
// WAV 16 kHz mono pesa 32 KB por segundo, así que ve la duración en escalones de unos 8 s (hasta 8 s, de 8 a 16...).
// Y por la subida del blob sabe que ese mensaje es una nota de voz.
//
// WAV y no el m4a o webm que da cada navegador: el iPhone graba en mp4 y Android en webm, y uno no siempre toca el
// del otro. WAV 16 kHz mono suena en los dos y una nota de un minuto pesa unos 1.9 MB (el tope del hub es 6 MB).
import { b64, deB64, aleatorio, borrarBytes } from "./bytes.js";

export const RITMO = 16000;
export const BARRAS = 64;
export const MAX_SEGUNDOS = 60;            // igual que el walkie de amigos
// Los blobs miden múltiplos de esto. Auditoría del cifrado (1 dic 2026, M7): con 64 KB el escalón era de 2 s, que deja
// ver casi la duración. Con 256 KB son unos 8 s; una nota corta cuesta 256 KB de datos en vez de 64 a 128.
export const BLOQUE_VOZ = 256 * 1024;

// ------------------------------------------------------------ grabar (solo en el navegador)
export function puedeGrabar() {
  return typeof window !== "undefined" && window.isSecureContext && !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)
    && typeof window.MediaRecorder !== "undefined";
}

// Empieza a grabar y regresa { parar, cancelar }: parar() da { blob, dur } con lo grabado.
export async function grabar() {
  const flujo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } });
  const tipo = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm"].find((t) => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(t)) || "";
  const r = new MediaRecorder(flujo, tipo ? { mimeType: tipo } : undefined), partes = [];
  r.ondataavailable = (e) => e.data && e.data.size && partes.push(e.data);
  const inicio = Date.now();
  const soltar = () => flujo.getTracks().forEach((t) => t.stop());
  r.start();
  return {
    inicio,
    parar: () => new Promise((ok) => {
      r.onstop = () => { soltar(); ok({ blob: new Blob(partes, { type: r.mimeType || tipo || "audio/mp4" }), dur: (Date.now() - inicio) / 1000 }); };
      try { r.stop(); } catch (e) { soltar(); ok({ blob: new Blob(partes), dur: 0 }); }
    }),
    cancelar: () => { r.onstop = soltar; try { r.stop(); } catch (e) { soltar(); } },
  };
}

// lo grabado (mp4, webm) -> WAV 16 kHz mono con WebAudio, su duración y su forma
export async function aWav16k(blob) {
  const datos = await blob.arrayBuffer();
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const ctx = new Ctx();
  let buf;
  try {
    buf = await new Promise((ok, mal) => {
      const p = ctx.decodeAudioData(datos, ok, mal);            // Safari viejo solo avisa por callback
      if (p && p.then) p.then(ok, mal);
    });
  } finally {
    try { ctx.close(); } catch (e) { /* ya cerrado */ }
  }
  const Off = window.OfflineAudioContext || window.webkitOfflineAudioContext;
  const largo = Math.max(1, Math.ceil(buf.duration * RITMO));
  const off = new Off(1, largo, RITMO);                       // un canal: el estéreo se mezcla solo
  const fuente = off.createBufferSource();
  fuente.buffer = buf; fuente.connect(off.destination); fuente.start();
  const hecho = await off.startRendering();
  const muestras = hecho.getChannelData(0);
  return { wav: wavDe(muestras, RITMO), dur: muestras.length / RITMO, forma: formaDe(muestras) };
}

// ------------------------------------------------------------ WAV y forma (puras: las prueba node)
export function wavDe(muestras, ritmo = RITMO) {
  const n = muestras.length, b = new Uint8Array(44 + n * 2), v = new DataView(b.buffer);
  const txt = (o, s) => { for (let i = 0; i < s.length; i++) b[o + i] = s.charCodeAt(i); };
  txt(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); txt(8, "WAVE");
  txt(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, ritmo, true); v.setUint32(28, ritmo * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  txt(36, "data"); v.setUint32(40, n * 2, true);
  for (let i = 0; i < n; i++) {
    const s = Math.max(-1, Math.min(1, muestras[i] || 0));
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return b;
}

// 64 niveles de 0 a 100: la energía (RMS) de cada tramo contra el tramo más fuerte, con una curva suave para que
// lo bajito todavía se vea
export function formaDe(muestras, barras = BARRAS) {
  const n = muestras.length, rms = new Array(barras).fill(0);
  if (!n) return rms;
  for (let k = 0; k < barras; k++) {
    const a = Math.floor((k * n) / barras), z = Math.max(a + 1, Math.floor(((k + 1) * n) / barras));
    let s = 0;
    for (let i = a; i < z && i < n; i++) s += muestras[i] * muestras[i];
    rms[k] = Math.sqrt(s / (z - a));
  }
  const tope = Math.max(...rms);
  if (tope < 1e-4) return rms.map(() => 0);
  return rms.map((x) => Math.max(0, Math.min(100, Math.round(100 * Math.pow(x / tope, 0.7)))));
}

// ------------------------------------------------------------ relleno, cifrar y descifrar el blob
export function rellenarNota(bytes) {
  const total = Math.ceil((bytes.length + 4) / BLOQUE_VOZ) * BLOQUE_VOZ;
  const fuera = new Uint8Array(total);
  new DataView(fuera.buffer).setUint32(0, bytes.length);
  fuera.set(bytes, 4);
  return fuera;
}
export function quitarRelleno(b) {
  if (b.length < 4) throw new Error("La nota viene incompleta");
  const n = new DataView(b.buffer, b.byteOffset, b.byteLength).getUint32(0);
  if (n > b.length - 4) throw new Error("La nota viene incompleta");
  return b.slice(4, 4 + n);
}

export async function cifrarNota(bytes) {
  const llave = aleatorio(32), iv = aleatorio(12);
  const k = await crypto.subtle.importKey("raw", llave, { name: "AES-GCM" }, false, ["encrypt"]);
  const cifrado = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, k, rellenarNota(bytes)));
  const fuera = { cifrado, llave: b64(llave), iv: b64(iv) };
  borrarBytes(llave);
  return fuera;
}

export async function descifrarNota(cifrado, llaveB64, ivB64) {
  const llave = deB64(llaveB64), iv = deB64(ivB64);
  if (llave.length !== 32 || iv.length !== 12) throw new Error("La nota trae una llave rara");
  try {
    const k = await crypto.subtle.importKey("raw", llave, { name: "AES-GCM" }, false, ["decrypt"]);
    return quitarRelleno(new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv }, k, cifrado)));
  } catch (e) {
    throw new Error("Esa nota no se pudo abrir");
  } finally {
    borrarBytes(llave);
  }
}
