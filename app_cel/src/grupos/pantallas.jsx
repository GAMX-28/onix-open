// Las pantallas de un grupo del Walkie: la plática (texto, notas de voz con su forma y mensajes de sistema) y los
// Miembros (con su número de seguridad). Todo lo que se ve aquí se descifró en este cel.
import { Fragment, useEffect, useRef, useState } from "react";
import { hora, dia } from "../base.js";
import { Pantalla, Fila, Ico, Cara, Hoja, Esqueleto, useAviso } from "../ui.jsx";
import { Onda, bip } from "../walkie.jsx";
import { useGrupos } from "./estado.js";
import { grabar, aWav16k, puedeGrabar, MAX_SEGUNDOS } from "./voz.js";
import { TIEMPOS } from "./mls.js";
import { tituloDe } from "./seccion.jsx";
import { GrupoAvatar, HojaInvitar, HojaPendientes, HojaVerificar, ListaPendientes, Candado, LINEA_CIFRADO, NOMBRE_TIEMPO,
  textoSistema, esAvisoFuerte, segs } from "./hojas.jsx";

const ESTADO_MIO = { mandando: "Mandando", sin_confirmar: "Sin confirmar", fallo: "No se mandó" };
const PRECARGAR = 12;            // las últimas notas se bajan y descifran solas: así tocarlas suena al instante

// Lo que se ve cuando el grupo no está para platicar (esperando, fuera, desincronizado o sin llaves)
function EstadoGrupo({ g, cliente, atras }) {
  const aviso = useAviso();
  const [yendo, setYendo] = useState(false);
  const accion = async (que) => {
    setYendo(true);
    try { if (que === "salir") await cliente.salir(g.id); else await cliente.borrarDeEsteCel(g.id); atras(); }
    catch (e) { aviso(e.message); setYendo(false); }
  };
  const textos = {
    pendiente: ["Esperando que te acepten", "Cuando un admin te acepte, aquí aparece la plática."],
    fuera: ["Ya no estás en este grupo", "Lo que quedó en este cel se borra solo con el tiempo del grupo."],
    roto: ["Este grupo dejó de cuadrar en este cel", g.motivo === "politica"
      ? "Alguien que no es admin intentó cambiar quién está en el grupo y este cel no lo aceptó. Sal y pide que te vuelvan a invitar."
      : "Se perdió una parte de la plática y los mensajes nuevos ya no se pueden abrir. Sal y pide que te vuelvan a invitar."],
    sin_llaves: ["Este cel no tiene las llaves del grupo", "Se borraron los datos de la app. Sal y pide que te vuelvan a invitar."],
  }[g.activo];
  if (!textos) return null;
  return (
    <div className="wk-vacio gr-estado">
      <Cara tam={72} modo={g.activo === "pendiente" ? "piensa" : ""} />
      <h2>{textos[0]}</h2>
      <div>{textos[1]}</div>
      {g.activo === "fuera" && <button className="btn borde peligro-t" disabled={yendo} onClick={() => accion("borrar")}>Borrar de este cel</button>}
      {(g.activo === "roto" || g.activo === "sin_llaves") && <button className="btn borde peligro-t" disabled={yendo} onClick={() => accion("salir")}>Salir del grupo</button>}
    </div>
  );
}

export function GrupoChat({ id, titulo, invitar: invitarAlAbrir, abrir, atras }) {
  const aviso = useAviso();
  const { cliente, vista, error } = useGrupos();
  const g = vista.grupos.find((x) => x.id === id);
  const [msjs, setMsjs] = useState(null);
  const [texto, setTexto] = useState("");
  const [hojaInvitar, setHojaInvitar] = useState(!!invitarAlAbrir);
  const [hojaPend, setHojaPend] = useState(false);
  const [grabando, setGrabando] = useState(0);              // segundos grabando (0 = no)
  const [mandandoVoz, setMandandoVoz] = useState(false);
  const [sonando, setSonando] = useState("");
  const [avance, setAvance] = useState(0);
  const rec = useRef(null), quiere = useRef(false), reloj = useRef(), audio = useRef(null), urls = useRef(new Map()), fin = useRef();

  useEffect(() => {
    if (!cliente) return undefined;
    let vivo = true;
    cliente.mensajes(id).then((m) => vivo && setMsjs(m));
    return () => { vivo = false; };
  }, [cliente, vista, id]);
  useEffect(() => { if (cliente && g && g.noLeidos) cliente.marcarLeido(id).catch(() => {}); }, [cliente, g && g.noLeidos]);
  useEffect(() => { if (fin.current) fin.current.scrollIntoView({ block: "end" }); }, [msjs && msjs.length, grabando > 0]);
  useEffect(() => () => {
    if (audio.current) audio.current.pause();
    if (rec.current) rec.current.cancelar();
    clearInterval(reloj.current);
    for (const u of urls.current.values()) URL.revokeObjectURL(u);
  }, []);
  // las notas más recientes se bajan y se descifran antes de tocarlas (el iPhone solo deja sonar algo si empieza en
  // el mismo toque, sin esperar a la red)
  useEffect(() => {
    if (!cliente || !msjs) return;
    const notas = msjs.filter((m) => m.tipo === "voz" && !urls.current.has(m.id)).slice(-PRECARGAR);
    (async () => {
      for (const m of notas) {
        try { const wav = await cliente.audioDe(m); urls.current.set(m.id, URL.createObjectURL(new Blob([wav], { type: "audio/wav" }))); }
        catch (e) { /* se borró o no hay red: se intenta al tocarla */ }
      }
    })();
  }, [cliente, msjs]);

  const tocar = async (m) => {
    try {
      if (audio.current) audio.current.pause();
      if (sonando === m.id) { audio.current = null; setSonando(""); return; }
      let url = urls.current.get(m.id);
      if (!url) {
        setSonando(m.id);
        const wav = await cliente.audioDe(m);
        url = URL.createObjectURL(new Blob([wav], { type: "audio/wav" }));
        urls.current.set(m.id, url);
      }
      const a = new Audio(url);
      audio.current = a; setSonando(m.id); setAvance(0);
      a.onended = () => { setSonando((x) => (x === m.id ? "" : x)); setAvance(0); };
      a.ontimeupdate = () => { if (a.duration) setAvance(a.currentTime / a.duration); };
      await a.play();
    } catch (e) {
      setSonando("");
      aviso(e && e.name === "NotAllowedError" ? "Toca otra vez para oírla" : (e && e.message) || "Esa nota no se pudo tocar");
    }
  };

  const mandar = async () => {
    const t = texto.trim();
    if (!t || !cliente) return;
    setTexto("");
    try { await cliente.mandarTexto(id, t); } catch (e) {
      aviso(e.message);
      if (e.codigo !== "conexion" && !e.status) setTexto(t);           // no se llegó a guardar: que no se pierda
    }
  };

  const empezar = async (e) => {
    e.preventDefault();
    if (e.currentTarget.setPointerCapture) { try { e.currentTarget.setPointerCapture(e.pointerId); } catch (x) { /* nada */ } }
    if (!puedeGrabar()) { aviso("Para grabar, la app tiene que abrir con https y tener permiso del micrófono."); return; }
    if (rec.current || mandandoVoz) return;
    quiere.current = true;
    try {
      const r = await grabar();
      if (!quiere.current) { r.cancelar(); aviso("Mantén apretado mientras hablas"); return; }   // soltó antes de que abriera el micro
      rec.current = r; bip(true); setGrabando(0.01);
      reloj.current = setInterval(() => {
        const s = (Date.now() - r.inicio) / 1000;
        setGrabando(s);
        if (s >= MAX_SEGUNDOS) soltar();
      }, 200);
    } catch (err) { quiere.current = false; aviso("No se pudo usar el micrófono. Revisa el permiso en los ajustes del cel."); }
  };
  const soltar = async (cancelar) => {
    quiere.current = false;
    const r = rec.current;
    if (!r) return;
    rec.current = null; clearInterval(reloj.current); setGrabando(0); bip(false);
    if (cancelar === true) { r.cancelar(); return; }
    const { blob, dur } = await r.parar();
    if (dur < 0.6) { aviso("Mantén apretado mientras hablas"); return; }
    setMandandoVoz(true);
    try { await cliente.mandarVoz(id, await aWav16k(blob)); } catch (err) { aviso((err && err.message) || "La nota no se pudo mandar"); }
    setMandandoVoz(false);
  };

  const activo = g && g.activo === "activo";
  const esAdmin = g && g.rol === "admin";
  const nombreDe = (c) => (g && g.nombres[c] && g.nombres[c].nombre) || "Alguien";
  const colorDe = (c) => (g && g.nombres[c] && g.nombres[c].color) || null;
  const meta = (m) => `${hora(m.t)}${m.mio && ESTADO_MIO[m.estado] ? ` · ${ESTADO_MIO[m.estado]}` : ""}`;

  return (
    <Pantalla titulo={g ? tituloDe(g) : titulo} sinTituloGrande clase="gr-chat"
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Walkie</span></button>}
      der={activo && <button className="icono-btn con-texto" onClick={() => abrir({ que: "grupo_miembros", id })}>Miembros</button>}
      fijo={activo ? (
        <div className="componer gr-componer">
          {grabando ? (
            <div className="gr-grabando" role="status" aria-live="polite"><i aria-hidden="true" /><span className="gr-reloj">{segs(grabando)}</span><span>Suelta para mandar</span></div>
          ) : (
            <textarea rows={1} value={texto} maxLength={4000} placeholder={mandandoVoz ? "Mandando la nota de voz" : "Escribe un mensaje"} aria-label="Mensaje para el grupo"
              onChange={(e) => setTexto(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); mandar(); } }} />
          )}
          {texto.trim() && !grabando
            ? <button className="cuadro lleno" onPointerDown={(e) => e.preventDefault()} onClick={mandar} aria-label="Mandar mensaje"><Ico.subir /></button>
            : <button className={"cuadro linea-b gr-mic" + (grabando ? " activo" : "")} disabled={mandandoVoz} onPointerDown={empezar} onPointerUp={() => soltar()}
                onPointerCancel={() => soltar(true)} onContextMenu={(e) => e.preventDefault()} aria-label="Mantén apretado para grabar una nota de voz"><Ico.micro /></button>}
        </div>
      ) : null}>
      <div className="gr-cifrado"><Candado /><span>{LINEA_CIFRADO}</span></div>
      {!g ? (error ? <div className="lista"><Fila chev={false} multi t="Los grupos no abren" s={error} /></div>
        : vista.listo ? <div className="gr-sistema">Este grupo ya no está en este cel.</div> : <Esqueleto filas={3} />)
        : !activo ? <EstadoGrupo g={g} cliente={cliente} atras={atras} />
        : (
          <>
            {g.atrasado && (
              <div className="lista gr-aviso"><Fila t="Este cel se quedó atrás del grupo" s="Ya no puede abrir lo nuevo. Sal y pide que te vuelvan a invitar." multi
                onClick={() => abrir({ que: "grupo_miembros", id })} /></div>
            )}
            {g.sinVerificar > 0 && (
              <div className="lista gr-aviso"><Fila t={g.sinVerificar === 1 ? "1 persona sin verificar" : `${g.sinVerificar} personas sin verificar`}
                s="Los nombres los pone el servidor. Compara sus números en persona." multi onClick={() => abrir({ que: "grupo_miembros", id })} /></div>
            )}
            {esAdmin && g.pendientes.length > 0 && (
              <div className="lista gr-aviso"><Fila icono={<GrupoAvatar colores={g.pendientes.map((p) => p.color)} tam={32} />}
                t={g.pendientes.length === 1 ? `${g.pendientes[0].nombre || "Alguien"} quiere entrar` : `${g.pendientes.length} personas quieren entrar`}
                s="Tócalo para aceptar o rechazar" onClick={() => setHojaPend(true)} /></div>
            )}
            {esAdmin && g.miembros.length <= 1 && !g.pendientes.length && (
              <div className="gr-solo">
                <div>Solo estás tú. Invita a quien quieras con un código: entra cuando lo aceptes.</div>
                <button className="btn borde" onClick={() => setHojaInvitar(true)}>Invitar a alguien</button>
              </div>
            )}
            {!msjs ? <Esqueleto filas={3} /> : msjs.length === 0 ? <div className="gr-sistema">Todavía no hay mensajes.</div> : (
              <div className="gr-platica">
                {msjs.map((m, i) => {
                  const ant = msjs[i - 1];
                  const nuevoDia = !ant || dia(ant.t) !== dia(m.t);
                  const quien = m.tipo !== "sistema" && !m.mio && (!ant || ant.de !== m.de || ant.tipo === "sistema" || nuevoDia);
                  return (
                    <Fragment key={m.id}>
                      {nuevoDia && <div className="wk-dia">{dia(m.t)}</div>}
                      {m.tipo === "sistema" ? (
                        <div className={"gr-sistema" + (esAvisoFuerte(m) ? " llave" : "")}>{textoSistema(m)}</div>
                      ) : (
                        <>
                          {quien && (
                            <div className="gr-quien"><GrupoAvatar colores={[colorDe(m.de)]} tam={16} />{nombreDe(m.de)}
                              {g.verificados[m.de] !== true && <span className="gr-sinver">sin verificar</span>}</div>
                          )}
                          {m.tipo === "texto" ? (
                            <div className={"gr-burbuja" + (m.mio ? " mia" : "")}>
                              <div className="gr-texto">{m.texto}</div>
                              <div className="gr-meta">{meta(m)}</div>
                            </div>
                          ) : (
                            <button className={"wk-nota gr-nota" + (m.mio ? " mia" : "") + (sonando === m.id ? " suena" : "")} onClick={() => tocar(m)}
                              aria-label={`Nota de voz de ${m.mio ? "ti" : nombreDe(m.de)}, ${segs(m.dur)}`}>
                              <span className="wk-play">{sonando === m.id ? <Ico.pausa /> : <Ico.play />}</span>
                              <Onda forma={m.forma} avance={sonando === m.id ? avance : 0} />
                              <span className="wk-dur mono">{segs(m.dur)}</span>
                              <span className="wk-hora">{meta(m)}</span>
                            </button>
                          )}
                          {m.mio && m.estado === "fallo" && (
                            <button className="gr-reintentar" onClick={() => cliente.reintentar(id, m.id).catch((e) => aviso(e.message))}>Volver a mandar</button>
                          )}
                        </>
                      )}
                    </Fragment>
                  );
                })}
              </div>
            )}
          </>
        )}
      <div ref={fin} />
      {g && <HojaInvitar abierta={hojaInvitar} cerrar={() => setHojaInvitar(false)} cliente={cliente} grupo={id} nombre={g.nombre} />}
      {g && <HojaPendientes abierta={hojaPend} cerrar={() => setHojaPend(false)} cliente={cliente} grupo={id} pendientes={g.pendientes} />}
    </Pantalla>
  );
}

function HojaNombre({ abierta, cerrar, cliente, grupo, actual }) {
  const aviso = useAviso();
  const [nombre, setNombre] = useState(actual || "");
  const [yendo, setYendo] = useState(false);
  useEffect(() => { if (abierta) setNombre(actual || ""); }, [abierta]);
  const guardar = async () => {
    if (!nombre.trim() || yendo) return;
    setYendo(true);
    try { await cliente.renombrar(grupo, nombre); aviso("Nombre guardado"); cerrar(); } catch (e) { aviso(e.message); }
    setYendo(false);
  };
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Nombre del grupo">
      <div className="pad gr-hoja">
        <input className="campo" maxLength={60} value={nombre} placeholder="Nombre del grupo" autoComplete="off"
          onChange={(e) => setNombre(e.target.value)} onKeyDown={(e) => e.key === "Enter" && guardar()} />
        <p className="gr-explica">El nombre también va cifrado: el servidor no lo sabe.</p>
        <div className="botones sin-lados"><button className="btn" disabled={!nombre.trim() || yendo} onClick={guardar}>{yendo ? "Guardando" : "Guardar nombre"}</button></div>
      </div>
    </Hoja>
  );
}

export function GrupoMiembros({ id, atras }) {
  const aviso = useAviso();
  const { cliente, vista } = useGrupos();
  const g = vista.grupos.find((x) => x.id === id);
  const [datos, setDatos] = useState(null);
  const [ver, setVer] = useState(null);                       // a quién se verifica (se queda mientras la hoja baja)
  const [verAbierta, setVerAbierta] = useState(false);
  const [hojaInvitar, setHojaInvitar] = useState(false);
  const [hojaNombre, setHojaNombre] = useState(false);
  const [salir, setSalir] = useState(0);
  const [yendo, setYendo] = useState(false);
  const cargar = async () => {
    if (!cliente) return;
    const d = await cliente.miembros(id);
    setDatos(d);
    setVer((v) => (v ? d.miembros.find((m) => m.cuenta === v.cuenta) || null : v));
  };
  useEffect(() => { cargar().catch((e) => aviso(e.message)); }, [cliente, vista]);
  const esAdmin = g && g.rol === "admin";
  const tiempo = async (s) => { try { await cliente.cambiarTiempo(id, s); } catch (e) { aviso(e.message); } };
  const irse = async () => {
    if (Date.now() - salir > 4000) { setSalir(Date.now()); setTimeout(() => setSalir((x) => (Date.now() - x >= 4000 ? 0 : x)), 4100); return; }
    setYendo(true);
    try { await cliente.salir(id); aviso("Saliste del grupo"); atras(); atras(); } catch (e) { aviso(e.message); setYendo(false); }
  };
  const estadoDe = (m) => {
    const partes = [];
    if (m.rol === "admin") partes.push("Admin");
    if (m.yo) partes.push("Tu número de seguridad");
    else partes.push(m.dispositivos.every((d) => d.verificado) ? "Verificado" : "Sin verificar");
    return partes.join(" · ");
  };
  return (
    <Pantalla titulo="Miembros" sub={g ? tituloDe(g) : ""} izq={<button className="atras" onClick={atras}><Ico.chevI /><span>Grupo</span></button>}>
      {!datos || !g ? <Esqueleto filas={3} /> : (
        <>
          <div className="grupo">
            <div className="lista wk-lista">
              {datos.miembros.map((m) => (
                <Fila key={m.cuenta} icono={<GrupoAvatar colores={[m.color]} />} t={m.yo ? `${m.nombre} (este cel)` : m.nombre} s={estadoDe(m)}
                  valor={!m.yo && m.dispositivos.every((d) => d.verificado) ? <span className="gr-ok" aria-hidden="true"><Ico.check /></span> : null}
                  onClick={() => { setVer(m); setVerAbierta(true); }} />
              ))}
            </div>
            <div className="pie">Toca a alguien para ver su número de seguridad y verificarlo en persona.</div>
          </div>
          {esAdmin && datos.pendientes.length > 0 && (
            <div className="grupo">
              <div className="cab">Quieren entrar</div>
              <ListaPendientes cliente={cliente} grupo={id} pendientes={datos.pendientes} />
            </div>
          )}
          <div className="grupo">
            <div className="lista">
              {esAdmin && g.activo === "activo" && <Fila t="Invitar a alguien" onClick={() => setHojaInvitar(true)} />}
              {esAdmin && g.activo === "activo" && <Fila t="Nombre del grupo" valor={g.nombre || "Sin nombre"} onClick={() => setHojaNombre(true)} />}
              {!esAdmin && <Fila t="Los mensajes se borran solos después de" valor={NOMBRE_TIEMPO[g.ttl] || "7 días"} chev={false} />}
            </div>
            {esAdmin && (
              <div className="pad-h gr-tiempo-admin">
                <div className="etiq">Los mensajes se borran solos después de</div>
                <div className="rejilla tres gr-tiempos">
                  {TIEMPOS.map((s) => <button key={s} aria-pressed={g.ttl === s} onClick={() => tiempo(s)}>{NOMBRE_TIEMPO[s]}</button>)}
                </div>
              </div>
            )}
          </div>
          <div className="grupo">
            <div className="lista">
              <Fila t={yendo ? "Saliendo del grupo" : Date.now() - salir < 4000 ? "Toca otra vez para salir del grupo" : "Salir del grupo"} peligro chev={false} onClick={irse} />
            </div>
            <div className="pie"><Candado /> {LINEA_CIFRADO}. Ni el nombre del grupo ni los mensajes salen de los cels sin cifrar.</div>
          </div>
        </>
      )}
      <HojaVerificar abierta={verAbierta && !!ver} cerrar={() => setVerAbierta(false)} cliente={cliente} grupo={id} miembro={ver} esAdmin={esAdmin && ver && !ver.yo}
        recargar={() => cargar().catch(() => {})} alOlvidar={() => { atras(); atras(); }} />
      {g && <HojaInvitar abierta={hojaInvitar} cerrar={() => setHojaInvitar(false)} cliente={cliente} grupo={id} nombre={g.nombre} />}
      {g && <HojaNombre abierta={hojaNombre} cerrar={() => setHojaNombre(false)} cliente={cliente} grupo={id} actual={g.nombre} />}
    </Pantalla>
  );
}
