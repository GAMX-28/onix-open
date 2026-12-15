// Saca el audio de un video (mp4/mov del iPhone, Zoom, WhatsApp) en el cel, sin volver a convertirlo: lee el video por
// partes, toma solo los cuadros de audio AAC y les pone su encabezado ADTS. Una clase de 1 h en video (varios GB) queda en
// ~60 MB de .aac. Si el video no trae AAC o no se puede leer, regresa null y la app sube el video tal cual.
import { createFile, MP4BoxBuffer } from "mp4box";

const TASAS = [96000, 88200, 64000, 48000, 44100, 32000, 24000, 22050, 16000, 12000, 11025, 8000, 7350];
const PEDAZO = 4 * 1048576;

function adts(largo, perfil, idx, canales) {
  const l = largo + 7, h = new Uint8Array(7);
  h[0] = 0xff; h[1] = 0xf1;
  h[2] = ((perfil - 1) << 6) | (idx << 2) | ((canales >> 2) & 1);
  h[3] = ((canales & 3) << 6) | ((l >> 11) & 3);
  h[4] = (l >> 3) & 0xff; h[5] = ((l & 7) << 5) | 0x1f; h[6] = 0xfc;
  return h;
}

// leer(desde, hasta) -> Promise<ArrayBuffer>; total: bytes del video; avance(0..1)
export async function audioDeVideo(leer, total, avance = () => {}) {
  const mp4 = createFile(false);                       // sin guardar el video: solo lo que se va pidiendo
  let pista = null, error = null, listo = false;
  const partes = [];
  let bytes = 0, perfil = 2, idx = 4, canales = 2;
  mp4.onError = (e) => { error = e || "error"; };
  mp4.onReady = (info) => {
    // la primera pista AAC (los iPhone nuevos pueden traer además audio espacial en otro formato)
    const a = (info.audioTracks || []).find((t) => /^mp4a\.40/.test(t.codec || ""));
    if (!a) { error = "sin AAC"; return; }
    pista = a;
    perfil = parseInt(a.codec.split(".")[2] || "2", 10) || 2;
    if (perfil === 5 || perfil === 29) perfil = 2;      // HE-AAC: en ADTS va como AAC-LC (se decodifica igual)
    const tasa = (a.audio && a.audio.sample_rate) || 44100;
    idx = TASAS.indexOf(tasa) < 0 ? 4 : TASAS.indexOf(tasa);
    canales = (a.audio && a.audio.channel_count) || 2;
    mp4.setExtractionOptions(a.id, null, { nbSamples: 100 });
    mp4.start();
  };
  mp4.onSamples = (id, _u, muestras) => {
    for (const m of muestras) {
      partes.push(adts(m.data.byteLength, perfil, idx, canales), new Uint8Array(m.data));
      bytes += m.data.byteLength + 7;
    }
    const ultimo = muestras[muestras.length - 1];
    mp4.releaseUsedSamples(id, ultimo.number + 1);
    if (pista && ultimo.number + 1 >= pista.nb_samples) listo = true;
  };
  let pos = 0, vueltas = 0, buscado = false;
  while (!error && !listo && vueltas < 200000) {
    vueltas++;
    if (pista && !buscado) {
      // ya se leyó el índice (en los videos del iPhone suele venir al final): de ahí se brinca al primer cuadro de audio
      buscado = true;
      const s = mp4.seek(0, true);
      if (s && typeof s.offset === "number") pos = s.offset;
    }
    if (pos >= total) break;
    const ab = await leer(pos, Math.min(total, pos + PEDAZO));
    const sig = mp4.appendBuffer(MP4BoxBuffer.fromArrayBuffer(ab, pos));
    if (buscado) avance(Math.min(0.99, (pos + ab.byteLength) / total));   // antes de hallar el índice no se sabe el avance
    pos = (typeof sig === "number" && sig > pos) ? sig : pos + ab.byteLength;
    await new Promise((r) => setTimeout(r, 0));          // que la pantalla respire
  }
  mp4.flush();
  if (error || !pista || !bytes) return null;
  avance(1);
  return { partes, bytes, segundos: pista.duration / (pista.timescale || 1) };
}

export function esVideo(f) {
  return /^video\//.test(f.type || "") || /\.(mp4|mov|m4v|3gp)$/i.test(f.name || "");
}

// File -> Blob de audio (audio/aac) o null si no se pudo
export async function audioDeArchivo(f, avance) {
  try {
    const r = await audioDeVideo((a, b) => f.slice(a, b).arrayBuffer(), f.size, avance);
    return r ? new Blob(r.partes, { type: "audio/aac" }) : null;
  } catch (e) {
    return null;
  }
}
