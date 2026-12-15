// Tu PC y tu nube como una sola compu: qué carpetas se copian, cómo va, tus proyectos de GitHub y actualizar Ónix.
// Todo lo atiende tu nube (siempre está prendida); a tu PC solo se le pide lo suyo.
import { useEffect, useState } from "react";
import { api, dia } from "./base.js";
import { Pantalla, Fila, Ico, Hoja, Esqueleto, useAviso } from "./ui.jsx";
import { Grupo, Guia, Interruptor } from "./ajustes.jsx";

const ESTADO = { idle: "Igual en las dos", syncing: "Copiando", scanning: "Revisando", "sync-preparing": "Preparando",
  "scan-waiting": "En fila", "sync-waiting": "En fila", error: "Con un problema", "?": "Sin datos" };

function tam(gb) {
  if (gb == null) return "";
  return gb >= 1 ? `${gb.toFixed(1)} GB` : `${Math.max(1, Math.round(gb * 1000))} MB`;
}
function falta(mb) {
  return mb >= 1000 ? `${(mb / 1000).toFixed(1)} GB` : `${Math.max(1, Math.round(mb))} MB`;
}
function lineaRepo(r) {
  const cosas = [];
  if (r.cambios) cosas.push(`${r.cambios} cambio${r.cambios === 1 ? "" : "s"} sin subir`);
  if (r.adelante) cosas.push(`${r.adelante} guardado${r.adelante === 1 ? "" : "s"} sin subir`);
  if (r.atras) cosas.push(`${r.atras} nuevo${r.atras === 1 ? "" : "s"} en GitHub`);
  if (cosas.length) return cosas.join(" · ");
  return r.ultimo ? `Al día · ${r.ultimo}` : "Al día";
}

export function PCyNube({ atras, de = "Ajustes" }) {
  const aviso = useAviso();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [repo, setRepo] = useState(null);          // la hoja de un proyecto
  const [mensaje, setMensaje] = useState("");
  const [onix, setOnix] = useState(null);          // la hoja de actualizar: nube · pc · las_dos
  const [token, setToken] = useState(false);
  const [valor, setValor] = useState("");
  const [yendo, setYendo] = useState("");

  // los proyectos se revisan al abrir y al jalar para recargar; cada 8 s solo cómo va la copia
  const cargar = async (traer, repos = true) => {
    try {
      const r = await api("/app/sincro", { accion: "estado", traer: !!traer, repos });
      setD((x) => (r.repos == null && x ? { ...r, repos: x.repos } : { ...r, repos: r.repos || [] })); setError("");
    } catch (e) { setError(e.message); }
  };
  useEffect(() => { cargar(true); const t = setInterval(() => !document.hidden && cargar(false, false), 8000); return () => clearInterval(t); }, []);

  const hacer = async (cuerpo, llave) => {
    setYendo(llave);
    try {
      const r = await api("/app/sincro", cuerpo);
      aviso(r.texto || (r.ok ? "Listo" : "No se pudo"));
      await cargar(false);
      return r.ok;
    } catch (e) { aviso(e.message); return false; }
    finally { setYendo(""); }
  };

  const s = d && d.sincro;
  const sub = !d ? (error ? "Sin conexión con tu nube" : "…")
    : !s.activo ? "Todavía sin conectar"
    : s.al_dia ? "Iguales"
    : !s.conectado ? (d.pc ? "Conectándose…" : "Tu PC está apagada")
    : (() => { const mb = s.carpetas.filter((c) => c.on).reduce((a, c) => a + (c.falta_mb || 0), 0); return mb ? `Copiando ${falta(mb)}` : "Revisando"; })();

  return (
    <Pantalla titulo="Tu PC y tu nube" sub={sub} recargar={() => cargar(true)}
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}>
      {!d && !error && <Esqueleto filas={6} />}
      {error && !d && <Grupo><Fila chev={false} multi t="No se pudo hablar con tu nube" s={error} onClick={() => cargar(true)} /></Grupo>}

      {s && !s.activo && (
        <Grupo pie="Se hace una sola vez, frente a tu PC. Instala Syncthing en las dos (va directo por Tailscale, nada queda abierto a internet) y deja copiando tus carpetas.">
          <Fila chev={false} multi icono={<Ico.pc />} t="Conéctalas desde tu PC"
            s="En C:\dev\onix, abre CONECTAR_PC_Y_NUBE.bat. Tarda unos minutos." />
        </Grupo>
      )}

      {s && s.activo && <>
        <Grupo titulo="Qué se copia" pie={d.pc ? "Lo que cambias de un lado aparece del otro en segundos. Si quitas una carpeta, tus archivos se quedan donde están."
          : "Con tu PC apagada no se puede cambiar qué se copia."}>
          {s.carpetas.map((c) => (
            <div key={c.id} className="fila">
              <span className="cuerpo"><div className="t">{c.nombre}</div>
                <div className="s multi">{!c.on ? (c.nota || "No se copia")
                  : [c.errores ? `${c.errores} con problema` : (c.falta_mb ? `Faltan ${falta(c.falta_mb)}` : ESTADO[c.estado] || c.estado), tam(c.gb)].filter(Boolean).join(" · ")}</div></span>
              <Interruptor on={c.on} etiqueta={c.nombre} cambiar={(on) => d.pc && !yendo ? hacer({ accion: "carpeta", id: c.id, on }, c.id) : aviso("Prende tu PC para cambiar esto")} />
            </div>
          ))}
        </Grupo>

        {s.conflictos.length > 0 && (
          <Grupo titulo="Cambiados en las dos a la vez" pie="Se quedaron las dos versiones: la otra tiene «sync-conflict» en el nombre. Quédate con la buena y borra la otra.">
            {s.conflictos.slice(0, 8).map((p) => { const partes = p.split(/[\\/]/); return (
              <Fila key={p} chev={false} multi t={partes[partes.length - 1].replace(/\.sync-conflict-[^.]+/, "")} s={partes.slice(-3, -1).join(" › ")} />); })}
          </Grupo>
        )}
        {d.encargos > 0 && (
          <Grupo pie="Se preguntan en la app en cuanto prendas tu PC.">
            <Fila chev={false} t="Encargos para tu PC" valor={String(d.encargos)} />
          </Grupo>
        )}
      </>}

      {d && (
        <Grupo titulo="Ónix" pie="La nube toma el código de C:\dev\onix y se reinicia sola; tu PC solo se reinicia, porque el código ya le llegó. En la app sale un aviso cuando quede.">
          <Fila icono={<Ico.nube />} t="Actualizar en la nube" onClick={() => setOnix("actualizar_nube")} />
          <Fila icono={<Ico.pc />} t="Actualizar en tu PC" valor={d.pc ? "" : "Apagada"} onClick={() => setOnix("actualizar_pc")} />
          <Fila icono={<Ico.reiniciar />} t="Actualizar las dos" onClick={() => setOnix("actualizar_las_dos")} />
        </Grupo>
      )}

      {d && (
        <Grupo titulo="Tus proyectos" pie={d.repos.length ? "Toca uno para subirlo a GitHub o bajar lo nuevo. Nunca sube archivos con claves." : "Aquí salen las carpetas de C:\\dev que tienen Git, en cuanto lleguen a tu nube."}>
          {d.repos.map((r) => (
            <Fila key={r.nombre} icono={<Ico.terminal />} t={r.nombre} s={lineaRepo(r)} multi onClick={() => { setRepo(r); setMensaje(""); }} />
          ))}
          <Fila icono={<Ico.etiqueta />} t="Token de GitHub" valor={<span className={"clave-estado" + (d.github ? " si" : "")}>{d.github ? "Puesto" : "Sin poner"}</span>}
            onClick={() => { setValor(""); setToken(true); }} />
        </Grupo>
      )}

      <Guia>
        <p><b>Como si fueran la misma compu.</b> Escritorio, Documentos, C:\dev (con su Git) y lo de Ónix (recordatorios, lo que le contaste, tu plática) están igual en tu PC y en tu nube. Descargas e Imágenes las prendes arriba si las quieres.</p>
        <p><b>Lo que no se copia.</b> Las claves (.env, llaves, el config de Ónix), node_modules, .venv y lo que se vuelve a generar solo. Cada compu tiene sus propias claves.</p>
        <p><b>Con tu PC apagada.</b> Ónix en la nube sigue teniendo tus archivos: te los encuentra y te los manda. Lo que solo se puede en tu PC (abrir una app, tu pantalla) se queda apuntado y al prenderla te pregunta si lo hace.</p>
        <p><b>Si se borra algo.</b> Se guarda 30 días en la carpeta escondida .stversions de esa carpeta.</p>
        <p><b>Token de GitHub.</b> En github.com › Settings › Developer settings › Fine-grained tokens, crea uno con tus repos y permiso de Contents: Read and write. Se guarda solo en tu nube.</p>
      </Guia>

      <Hoja abierta={!!repo} cerrar={() => !yendo && setRepo(null)} titulo={repo ? repo.nombre : ""}>
        {repo && <div className="pad">
          <div className="pie" style={{ padding: "0 0 12px" }}>{lineaRepo(repo)}{repo.cuando ? ` · último guardado ${dia(repo.cuando).toLowerCase()}` : ""}</div>
          {(repo.cambios > 0 || repo.adelante > 0) && <input className="campo" value={mensaje} onChange={(e) => setMensaje(e.target.value)}
            placeholder="Qué cambiaste (opcional)" autoCapitalize="sentences" />}
          <div className="botones sin-lados">
            <button className="btn" disabled={!!yendo || !(repo.cambios || repo.adelante)} onClick={async () => { if (await hacer({ accion: "subir", repo: repo.nombre, mensaje }, "subir")) setRepo(null); }}>
              {yendo === "subir" ? "Subiendo" : "Subir a GitHub"}</button>
            <button className="btn borde" disabled={!!yendo} onClick={async () => { if (await hacer({ accion: "bajar", repo: repo.nombre }, "bajar")) setRepo(null); }}>
              {yendo === "bajar" ? "Bajando" : "Bajar lo nuevo"}</button>
          </div>
        </div>}
      </Hoja>

      <Hoja abierta={!!onix} cerrar={() => !yendo && setOnix(null)}
        titulo={onix === "actualizar_nube" ? "¿Actualizo Ónix en la nube?" : onix === "actualizar_pc" ? "¿Actualizo Ónix en tu PC?" : "¿Actualizo Ónix en las dos?"}>
        <div className="nota">{onix === "actualizar_pc" ? "Se reinicia en tu PC con el código nuevo. Si estaba haciendo algo, lo deja a la mitad."
          : "Copia el código de C:\\dev\\onix a la nube y la reinicia. Tarda como un minuto; mientras, Ónix puede tardar en contestar."}</div>
        <div className="pad" style={{ display: "grid", gap: 10, paddingBottom: 8 }}>
          <button className="btn" disabled={!!yendo} onClick={async () => { await hacer({ accion: onix }, "onix"); setOnix(null); }}>{yendo === "onix" ? "Actualizando" : "Sí, actualizar"}</button>
          <button className="btn borde" disabled={!!yendo} onClick={() => setOnix(null)}>Cancelar</button>
        </div>
      </Hoja>

      <Hoja abierta={token} cerrar={() => !yendo && setToken(false)} titulo="Token de GitHub">
        <div className="pad">
          <input className="campo" type="password" autoComplete="off" autoCapitalize="off" spellCheck={false} value={valor}
            onChange={(e) => setValor(e.target.value)} placeholder={d && d.github ? "Pega el nuevo para cambiarlo" : "github_pat_…"} />
          <div className="pie" style={{ padding: "8px 0 0" }}>Para subir a GitHub desde tu nube. Se guarda solo ahí y nunca regresa a este dispositivo.</div>
          <div className="botones sin-lados">
            <button className="btn" disabled={!valor.trim() || !!yendo} onClick={async () => { if (await hacer({ accion: "github", token: valor.trim() }, "token")) setToken(false); }}>
              {yendo === "token" ? "Guardando" : "Guardar"}</button>
            {d && d.github && <button className="btn borde peligro-t" disabled={!!yendo} onClick={async () => { if (await hacer({ accion: "github", token: "" }, "token")) setToken(false); }}>Quitarlo</button>}
          </div>
        </div>
      </Hoja>
    </Pantalla>
  );
}
