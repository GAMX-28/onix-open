// El gancho de Mensajes para las pantallas: junta el cliente de grupos (grupos/estado.js) con el estado de tienda.js
// (amigos, cola, marcas) y entrega la lista unificada ya armada.
import { useEffect, useMemo, useSyncExternalStore } from "react";
import { useGrupos } from "../grupos/estado.js";
import { armarChats, totalNoLeidos } from "./logica.js";
import { S, suscribir, arrancar, cargarCola, derivar, usarCliente, vaciarCola, refrescarTipos, cargarAmigos } from "./tienda.js";

export function useMensajes() {
  const gr = useGrupos();
  const v = useSyncExternalStore(suscribir, () => S.v);
  useEffect(() => arrancar(), []);
  useEffect(() => { refrescarTipos(); }, []);
  useEffect(() => { if (gr.cliente) { usarCliente(gr.cliente); cargarCola().then(() => vaciarCola(gr.cliente)); } }, [gr.cliente]);
  useEffect(() => { derivar(gr.cliente, gr.vista); }, [gr.cliente, gr.vista]);
  useEffect(() => {
    const id = setInterval(() => { refrescarTipos(); if (gr.cliente && S.cola.length && S.online) vaciarCola(gr.cliente); }, 20000);
    return () => clearInterval(id);
  }, [gr.cliente]);
  const chats = useMemo(() => armarChats({ amigos: S.amigos || [], grupos: gr.vista.grupos, tipos: S.tipos, local: S.local, cambios: S.cambios, cola: S.cola }),
    [v, gr.vista]);
  const sinHttps = gr.codigo === "https";
  return {
    cliente: gr.cliente, vista: gr.vista, chats, yo: S.yo, amigos: S.amigos || [], cola: S.cola, local: S.local, tipos: S.tipos, intrusos: S.intrusos,
    preparando: S.preparando,
    listo: S.amigos !== null && (gr.vista.listo || !!gr.error), sinHttps, sinConexion: !S.online,
    error: S.error || (sinHttps ? "" : gr.error), noLeidos: totalNoLeidos(chats), recargar: () => Promise.all([cargarAmigos(), refrescarTipos(true)]),
  };
}
