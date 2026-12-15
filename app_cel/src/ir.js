// Ir a una parte de una pantalla desde otro lado (el buscador): abrir el timer de Inicio, la hoja del widget en
// Ajustes o buscar una fila suelta de Ajustes. Si esa pantalla todavía no se ha dibujado (la abres por primera vez), lo
// toma al dibujarse; si ya estaba, le llega el aviso. Quien lo atiende regresa true y ya no se repite.
import { useEffect, useRef } from "react";

const PENDIENTE = { d: null };
export function avisarIr(d) { PENDIENTE.d = d; document.dispatchEvent(new CustomEvent("onix-ir", { detail: d })); }
export function useIr(hacer) {
  const ref = useRef(hacer); ref.current = hacer;
  useEffect(() => {
    const tomar = (d) => { if (d && ref.current(d)) PENDIENTE.d = null; };
    tomar(PENDIENTE.d);
    const oye = (e) => tomar(e.detail);
    document.addEventListener("onix-ir", oye);
    return () => document.removeEventListener("onix-ir", oye);
  }, []);
}
