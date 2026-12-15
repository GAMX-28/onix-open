// El QR del Walkie: dibujarlo (qrcode-generator), escanearlo con la cámara en vivo (jsqr) o leerlo de una foto.
// Lo usan los amigos del Walkie y los Grupos (invitar y verificar el número de seguridad).
import { useEffect, useRef, useState } from "react";
import qrcode from "qrcode-generator";

export function Qr({ texto, tam = 188, etiqueta = "Código QR de tu Walkie" }) {
  const q = qrcode(0, "M"); q.addData(texto); q.make();
  const n = q.getModuleCount(), c = tam / (n + 2);
  const cuadros = [];
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (q.isDark(y, x)) cuadros.push(`M${(x + 1) * c} ${(y + 1) * c}h${c}v${c}h-${c}z`);
  return (
    <svg className="wk-qr" width={tam} height={tam} viewBox={`0 0 ${tam} ${tam}`} role="img" aria-label={etiqueta}>
      <rect width={tam} height={tam} rx="10" fill="#fff" /><path d={cuadros.join("")} fill="#0B0A0C" shapeRendering="crispEdges" />
    </svg>
  );
}

// escanear el QR del otro con la cámara (solo si la app abre con https: el iPhone no da la cámara por http)
export function Escaner({ listo }) {
  const video = useRef(), lienzo = useRef();
  const [error, setError] = useState("");
  useEffect(() => {
    let flujo, vivo = true, jsQR;
    (async () => {
      try {
        jsQR = (await import("jsqr")).default;
        flujo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
        video.current.srcObject = flujo; await video.current.play();
        const ver = () => {
          if (!vivo) return;
          const v = video.current, l = lienzo.current;
          if (v && v.videoWidth) {
            l.width = v.videoWidth; l.height = v.videoHeight;
            const c = l.getContext("2d", { willReadFrequently: true }); c.drawImage(v, 0, 0);
            const r = jsQR(c.getImageData(0, 0, l.width, l.height).data, l.width, l.height);
            if (r && r.data) { listo(r.data); return; }
          }
          requestAnimationFrame(ver);
        };
        ver();
      } catch (e) { setError("No se pudo abrir la cámara. Pega el código abajo."); }
    })();
    return () => { vivo = false; if (flujo) flujo.getTracks().forEach((t) => t.stop()); };
  }, []);
  return (
    <div className="wk-escaner">
      {error ? <div className="pie">{error}</div> : <><video ref={video} playsInline muted /><canvas ref={lienzo} hidden /></>}
    </div>
  );
}

// sin cámara en vivo (la app por http): se toma una foto del QR con la cámara del iPhone y se lee aquí mismo
export async function leerQRdeFoto(archivo) {
  const jsQR = (await import("jsqr")).default;
  const url = URL.createObjectURL(archivo);
  try {
    const img = await new Promise((ok, mal) => { const i = new Image(); i.onload = () => ok(i); i.onerror = mal; i.src = url; });
    for (const lado of [1000, 1600, 700]) {           // a varios tamaños: un QR chiquito o una foto muy grande
      const k = Math.min(1, lado / Math.max(img.width, img.height));
      const w = Math.round(img.width * k), h = Math.round(img.height * k);
      const l = document.createElement("canvas"); l.width = w; l.height = h;
      const c = l.getContext("2d", { willReadFrequently: true }); c.drawImage(img, 0, 0, w, h);
      const r = jsQR(c.getImageData(0, 0, w, h).data, w, h, { inversionAttempts: "attemptBoth" });
      if (r && r.data) return r.data;
    }
    return null;
  } finally { URL.revokeObjectURL(url); }
}
