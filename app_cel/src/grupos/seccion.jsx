// La sección «Grupos» dentro del Walkie, junto a los amigos: la lista con sus no leídos, Nuevo grupo y Unirme.
import { useState } from "react";
import { Fila, Esqueleto } from "../ui.jsx";
import { useGrupos } from "./estado.js";
import { GrupoAvatar, HojaNuevoGrupo, HojaUnirse, IcoMas, IcoQr, LINEA_CIFRADO, textoSistema, segs } from "./hojas.jsx";

const MAX_VISTA_PREVIA = 80;     // un texto más largo no se recorta: se dice que mandó un mensaje

export function tituloDe(g) {
  if (g.nombre) return g.nombre;
  if (g.activo === "pendiente") return "Grupo nuevo";
  if (g.activo === "sin_llaves") return "Grupo sin llaves en este cel";
  return "Grupo sin nombre";
}

function resumen(g) {
  if (g.activo === "pendiente") return "Esperando que te acepten";
  if (g.activo === "fuera") return "Ya no estás en este grupo";
  if (g.activo === "roto") return "Dejó de cuadrar en este cel";
  if (g.activo === "sin_llaves") return "Este cel no tiene sus llaves";
  if (g.rol === "admin" && g.pendientes.length) return g.pendientes.length === 1 ? `${g.pendientes[0].nombre || "Alguien"} quiere entrar` : `${g.pendientes.length} personas quieren entrar`;
  const m = g.ultimo;
  if (!m) return g.miembros.length > 1 ? `${g.miembros.length} personas` : "Solo tú por ahora";
  const quien = m.mio ? "Tú" : (g.nombres[m.de] && g.nombres[m.de].nombre) || "Alguien";
  if (m.tipo === "texto") return m.texto.length <= MAX_VISTA_PREVIA && !m.texto.includes("\n") ? `${quien}: ${m.texto}` : `${quien} mandó un mensaje`;
  if (m.tipo === "voz") return `${quien}: nota de voz de ${segs(m.dur)}`;
  return textoSistema(m);
}

export function GruposSeccion({ abrir }) {
  const { cliente, vista, error, codigo } = useGrupos();
  const [nuevo, setNuevo] = useState(false);
  const [unirse, setUnirse] = useState(false);
  const sinHttps = codigo === "https";
  return (
    <div className="grupo gr-seccion">
      <div className="cab">Grupos</div>
      {!vista.listo && !error ? <Esqueleto filas={2} /> : (
        <div className="lista wk-lista">
          {vista.grupos.map((g) => (
            <Fila key={g.id} icono={<GrupoAvatar colores={g.colores} />} t={tituloDe(g)} s={resumen(g)}
              valor={g.noLeidos ? <span className="wk-burbuja" aria-label={`${g.noLeidos} sin leer`}>{g.noLeidos}</span> : null}
              onClick={() => abrir({ que: "grupo", id: g.id, titulo: tituloDe(g) })} />
          ))}
          {!sinHttps && <Fila icono={<span className="gr-ico-accion"><IcoMas /></span>} t="Nuevo grupo" chev={false} onClick={() => setNuevo(true)} />}
          {!sinHttps && <Fila icono={<span className="gr-ico-accion"><IcoQr /></span>} t="Unirme con un código" chev={false} onClick={() => setUnirse(true)} />}
        </div>
      )}
      <div className="pie">
        {sinHttps ? "Los grupos necesitan que la app abra con https, desde su dirección segura." : `Texto y notas de voz. ${LINEA_CIFRADO}.`}
        {error && !sinHttps ? ` ${error}` : ""}
      </div>
      <HojaNuevoGrupo abierta={nuevo} cerrar={() => setNuevo(false)} cliente={cliente}
        listo={(id, nombre) => abrir({ que: "grupo", id, titulo: nombre, invitar: true })} />
      <HojaUnirse abierta={unirse} cerrar={() => setUnirse(false)} cliente={cliente}
        listo={(id) => abrir({ que: "grupo", id, titulo: "Grupo nuevo" })} />
    </div>
  );
}
