// El cliente de los Grupos para las pantallas: uno solo por app (IndexedDB cifrado + las rutas de la nube) y un
// gancho de React que lo arranca, escucha la bandeja mientras haya una pantalla de grupos abierta y avisa cambios.
import { useEffect, useState } from "react";
import { useAviso } from "../ui.jsx";
import { crearApi } from "./api.js";
import { abrirAlmacen } from "./almacen.js";
import { crearCliente, ErrorGrupos } from "./mls.js";

let _cliente = null, _abriendo = null;

export const hayHttps = () => typeof window !== "undefined" && window.isSecureContext && !!(window.crypto && window.crypto.subtle);

export function obtenerCliente() {
  if (!_abriendo) {
    _abriendo = (async () => {
      if (!hayHttps()) throw new ErrorGrupos("Los grupos necesitan que la app abra con https.", "https");
      const almacen = await abrirAlmacen();
      _cliente = crearCliente({ api: crearApi(), almacen });
      return _cliente;
    })();
    _abriendo.catch(() => { _abriendo = null; });                    // que se pueda volver a intentar
  }
  return _abriendo;
}

// { cliente, vista: { listo, grupos }, error, codigo } y la bandeja escuchándose mientras la pantalla está
// B3 (auditoría del cifrado): si lo guardado ya no se pudo abrir y el cel empezó de cero, se dice (antes se borraba callado)
export const AVISO_REINICIO = "Lo guardado de tus grupos en este cel ya no se pudo abrir y se borró. Para volver a un grupo, pide que te inviten otra vez.";

export function useGrupos() {
  const aviso = useAviso();
  const [cliente, setCliente] = useState(_cliente);
  const [vista, setVista] = useState(_cliente ? _cliente.vista : { listo: false, grupos: [] });
  const [error, setError] = useState(null);
  useEffect(() => {
    let vivo = true, quitar = () => {}, soltar = () => {};
    obtenerCliente().then(async (c) => {
      if (!vivo) return;
      setCliente(c); setVista(c.vista);
      quitar = c.suscribir((v) => {
        if (!vivo) return;
        if (v.reinicio) { c.avisoVisto(); aviso(AVISO_REINICIO); }
        setVista(v); setError((e) => (e && e.codigo === "https" ? e : null));
      });
      try { await c.iniciar(); if (vivo) setError(null); } catch (e) { if (vivo) setError(e); }   // registra el cel en el hub
      if (vivo) soltar = c.escuchar();
    }).catch((e) => vivo && setError(e));
    return () => { vivo = false; quitar(); soltar(); };
  }, []);
  return { cliente, vista, error: error ? error.message : "", codigo: error ? error.codigo || "" : "" };
}
