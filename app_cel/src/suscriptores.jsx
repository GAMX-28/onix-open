// Suscriptores (solo en tu Ónix, desde Inicio): quién tiene Ónix, con qué plan y cuánto le queda, quién espera
// invitación y lo que haces con cada quien. Todo lo que cambia algo se pregunta dos veces y pide Face ID (la nube),
// y el portal solo le contesta a tu Ónix (nube/portal_admin.py).
import { useEffect, useRef, useState } from "react";
import { api } from "./base.js";
import { Pantalla, Ico, Hoja, useAviso, Cara, Interruptor } from "./ui.jsx";
import "./suscriptores.css";

const TIEMPOS = [[7, "7 días"], [14, "2 semanas"], [30, "1 mes"], [60, "2 meses"], [90, "3 meses"], [180, "6 meses"],
  [365, "1 año"], [-1, "Sin fecha"]];
const tiempoTxt = (n) => (TIEMPOS.find((x) => x[0] === n) || [0, `${n} días`])[1];

const ESTADO = {
  dueno: "Tú", activa: "Paga", gracia: "Pago pendiente", cancelada: "Canceló", cortesia: "Cortesía", prueba: "Prueba",
  libre: "Beta", limitada: "Sin plan", suspendida: "En pausa",
};
const dinero = (n) => "$" + Number(n || 0).toLocaleString("es-MX", { maximumFractionDigits: 0 });
const fecha = (t) => (t ? new Date(t * 1000).toLocaleDateString("es-MX", { day: "numeric", month: "short", year: "numeric" }) : "");
const hace = (t) => {
  if (!t) return "";
  const s = Date.now() / 1000 - t;
  return s < 3600 ? "hace un rato" : s < 86400 ? `hace ${Math.round(s / 3600)} h` : s < 2 * 86400 ? "ayer"
    : `hace ${Math.round(s / 86400)} días`;
};
const quedan = (p) => (p.dias_quedan != null ? (p.dias_quedan === 1 ? "1 día" : `${p.dias_quedan} días`)
  : p.estado === "cortesia" ? "Sin fecha" : "");
const primerNombre = (x) => ((x.nombre || "").trim().split(" ")[0] || x.correo);
const PERIODOS = [[30, "1 mes"], [60, "2 meses"], [90, "3 meses"], [180, "6 meses"], [365, "1 año"], [0, "Solo apuntarlo"]];
const PCTS = [0, 5, 10, 15, 20, 25, 30, 40, 50];
const periodoTxt = (n) => (PERIODOS.find((x) => x[0] === n) || [0, `${n} días`])[1];
const hoyISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

export function Suscriptores({ atras, de = "Inicio" }) {
  const aviso = useAviso();
  const [d, setD] = useState(null);
  const [error, setError] = useState("");
  const [abierta, setAbierta] = useState(null);
  const [pide, setPide] = useState(null);           // lo que se está confirmando (la hoja de dos pasos)
  const [anadir, setAnadir] = useState(false);
  const [pago, setPago] = useState(null);           // a quién se le apunta un pago
  const [referido, setReferido] = useState(null);   // a quién se le pone su referido
  const cargar = () => api("/app/suscriptores", { accion: "lista" })
    .then((r) => { setD(r); setError(""); })
    .catch((e) => setError(e.message || "No se pudo traer la lista"));
  useEffect(() => { cargar(); }, []);

  const hacer = async (datos) => {
    try {
      const r = await api("/app/suscriptores", { ...datos, seguro: true });
      if (r.gente) setD(r);
      aviso(r.texto || "Listo");
      return true;
    } catch (e) {
      aviso(e.message || "No se pudo");
      cargar();
      return false;
    }
  };

  const r = (d && d.resumen) || {};
  const gente = ((d && d.gente) || []).filter((p) => !p.dueno);
  const esperando = (d && d.esperando) || [];
  const invitados = (d && d.invitados) || [];
  const denegadas = (d && d.denegadas) || [];
  const sub = !d ? (error ? "No se pudo traer la lista" : "Viendo tus suscriptores")
    : esperando.length ? `${esperando.length} ${esperando.length === 1 ? "persona espera" : "personas esperan"} invitación`
    : "Nadie espera invitación";

  return (
    <Pantalla titulo="Suscriptores" sub={sub} recargar={cargar}
      izq={<button className="atras" onClick={atras}><Ico.chevI /><span>{de}</span></button>}
      der={<button className="der-boton" onClick={() => setAnadir(true)}>Añadir</button>}>
      {error && !d && (
        <div className="sus-vacio"><Cara tam={64} /><p>{error}. Si acabas de actualizar, sube también los clientes (SUBIR_A_CLIENTES) y vuelve a intentar.</p>
          <button className="btn borde" onClick={cargar}>Volver a intentar</button></div>
      )}
      {d && (
        <div className="sus-cifras" aria-label="Resumen">
          <div className="sus-cifra"><b className="c-num">{r.con_onix || 0}</b><span>con Ónix</span></div>
          <div className="sus-cifra"><b className="c-num">{r.pagando || 0}</b><span>{r.pagando === 1 ? "paga" : "pagan"}</span></div>
          <div className="sus-cifra"><b className="c-num">{dinero(r.cobrando ? r.ingreso_mes : r.fuera_mes)}</b><span>{r.cobrando ? "al mes" : "este mes"}</span></div>
          {!r.cobrando && (r.fuera_total > 0 || r.comisiones_por_pagar > 0) && <p className="sus-nota">
            {`En total te han pagado ${dinero(r.fuera_total)} por fuera`}{r.comisiones_por_pagar > 0 ? `, y debes ${dinero(r.comisiones_por_pagar)} de comisiones.` : "."}</p>}
          <p className="sus-nota">{!r.cobrando ? "Ónix está en beta: el dinero lo manejas por fuera y aquí solo lo apuntas. Cada pago puede darle tiempo de acceso y la comisión de quien lo recomendó."
            : !r.mercadopago ? "El cobro está prendido pero faltan las llaves de Mercado Pago en tu nube."
            : "Se cobra con Mercado Pago. Lo de al mes es lo que pagan los planes activos, antes de comisiones."}</p>
        </div>
      )}

      {d && (
        <div className="grupo">
          <div className="cab"><span>Esperan invitación</span></div>
          <div className="lista">
            {!esperando.length && <div className="fila sus-nada"><span className="cuerpo"><div className="s">Nadie está esperando. Cuando alguien la pida en onixpin.com, sale aquí.</div></span></div>}
            {esperando.map((s) => (
              <div key={s.correo} className="sus-persona">
                <div className="sus-linea">
                  <span className="cuerpo">
                    <div className="t">{s.nombre || s.correo}</div>
                    <div className="s">{s.nombre ? s.correo : ""}{s.uso ? (s.nombre ? ", " : "") + s.uso.toLowerCase() : ""}</div>
                    {s.nota && <div className="sus-cita">{s.nota}</div>}
                  </span>
                  <span className="valor">{hace(s.t)}</span>
                </div>
                <div className="sus-botones">
                  <button className="btn borde chico" onClick={() => setPide({ tipo: "aceptar", s })}>Aceptar</button>
                  <button className="btn borde chico peligro" onClick={() => setPide({ tipo: "denegar", s })}>Denegar</button>
                </div>
              </div>
            ))}
          </div>
          <div className="pie">Al aceptar le llega un correo para crear su cuenta; al denegar, uno que le dice que por ahora no hay lugar.</div>
        </div>
      )}

      {d && (
        <div className="grupo">
          <div className="cab"><span>Con cuenta</span></div>
          <div className="lista">
            {!gente.length && <div className="fila sus-nada"><span className="cuerpo"><div className="s">Todavía nadie más tiene cuenta.</div></span></div>}
            {gente.map((p) => (
              <Persona key={p.id} p={p} abierta={abierta === p.id} abrir={() => setAbierta(abierta === p.id ? null : p.id)}
                pedir={(tipo) => setPide({ tipo, p })} apuntar={() => setPago(p)} ponerReferido={() => setReferido(p)}
                hacer={hacer} />
            ))}
          </div>
        </div>
      )}

      {d && invitados.length > 0 && (
        <div className="grupo">
          <div className="cab"><span>Invitados sin cuenta todavía</span></div>
          <div className="lista">
            {invitados.map((s) => (
              <div key={s.correo} className="sus-persona">
                <div className="sus-linea">
                  <span className="cuerpo">
                    <div className="t">{s.nombre || s.correo}</div>
                    <div className="s">{[s.nombre ? s.correo : "", s.regalo_dias ? `con ${tiempoTxt(s.regalo_dias).toLowerCase()} de cortesía` : ""].filter(Boolean).join(", ")}</div>
                  </span>
                  <span className="valor">{s.invitado ? hace(s.invitado) : ""}</span>
                </div>
                {s.quitable ? (
                  <div className="sus-botones">
                    <button className="btn borde chico" onClick={() => setPide({ tipo: "reenviar", s })}>Reenviar correo</button>
                    <button className="btn borde chico peligro" onClick={() => setPide({ tipo: "quitar_invitacion", s })}>Quitar invitación</button>
                  </div>
                ) : <div className="sus-info">La invitaste desde el servidor (clientes.py); desde aquí no se puede quitar.</div>}
              </div>
            ))}
          </div>
        </div>
      )}

      {d && denegadas.length > 0 && (
        <div className="grupo">
          <div className="cab"><span>Denegadas</span></div>
          <div className="lista">
            {denegadas.map((s) => (
              <div key={s.correo} className="sus-persona">
                <div className="sus-linea">
                  <span className="cuerpo"><div className="t">{s.nombre || s.correo}</div><div className="s">{s.nombre ? s.correo : ""}</div></span>
                  <span className="valor">{hace(s.denegada)}</span>
                </div>
                <div className="sus-botones">
                  <button className="btn borde chico" onClick={() => setPide({ tipo: "aceptar", s, despues: true })}>Aceptar de todos modos</button>
                </div>
              </div>
            ))}
          </div>
          <div className="pie">Las de los últimos 60 días.</div>
        </div>
      )}

      {d && (d.referidores || []).length > 0 && (
        <div className="grupo">
          <div className="cab"><span>Quién te recomienda</span></div>
          <div className="lista">
            {d.referidores.map((x) => (
              <div key={x.nombre} className="sus-persona">
                <div className="sus-linea">
                  <span className="cuerpo">
                    <div className="t">{x.nombre}</div>
                    <div className="s">{x.referidos === 1 ? "1 persona" : `${x.referidos} personas`}{x.pagado > 0 ? `, ya le pagaste ${dinero(x.pagado)}` : ""}</div>
                  </span>
                  <span className={"valor" + (x.por_pagar > 0 ? " sus-debe" : "")}>{x.por_pagar > 0 ? `Le debes ${dinero(x.por_pagar)}` : "Al día"}</span>
                </div>
              </div>
            ))}
          </div>
          <div className="pie">La comisión de cada pago la marcas como pagada en la persona que recomendó.</div>
        </div>
      )}

      <Confirmar pide={pide} cerrar={() => setPide(null)} hacer={hacer} />
      <ApuntarPago p={pago} cerrar={() => setPago(null)} hacer={hacer} />
      <PonerReferido p={referido} gente={gente} cerrar={() => setReferido(null)} hacer={hacer} />
      <Anadir abierta={anadir} cerrar={() => setAnadir(false)} pedir={(s) => { setAnadir(false); setPide({ tipo: "invitar", s }); }} />
    </Pantalla>
  );
}

function Persona({ p, abierta, abrir, pedir, apuntar, ponerReferido, hacer }) {
  const estado = ESTADO[p.estado] || p.estado;
  const etiqueta = p.estado === "activa" && p.plan ? `Paga ${p.plan}`
    : p.pago_fuera_vigente && p.estado === "cortesia" ? "Pagó por fuera" : estado;
  const [viendo, setViendo] = useState(false);       // los pagos de antes (de entrada solo los 3 más nuevos)
  const pagos = p.pagos || [];
  const mostrar = viendo ? pagos : pagos.slice(0, 3);
  const comision = async (x, pagada) => {
    await hacer({ accion: pagada ? "comision_pagada" : "comision_pendiente", id: p.id, correo: p.correo, pago: x.id });
  };
  return (
    <div className={"sus-persona cuenta" + (abierta ? " abierta" : "")}>
      <button className="sus-linea" onClick={abrir} aria-expanded={abierta}>
        <span className="cuerpo">
          <div className="t">{p.nombre || p.correo}</div>
          <div className="s">{p.nombre ? p.correo : ""}</div>
          <div className={"sus-estado " + p.estado}>{etiqueta}{p.dias_quedan != null ? `, le quedan ${quedan(p)}`
            : p.estado === "cortesia" ? ", sin fecha de fin" : ""}</div>
        </span>
        <span className="chev"><Ico.chevD /></span>
      </button>
      {abierta && (
        <div className="sus-acciones">
          <div className="sus-info">
            {p.texto}{p.texto && !/[.]$/.test(p.texto) ? "." : ""}
            {p.gasto_usd != null && p.tope_usd ? ` Lleva ${p.gasto_usd.toFixed(2)} de ${p.tope_usd} dólares de Claude este mes.` : ""}
            {p.gasto_usd != null && !p.tope_usd ? ` Lleva ${p.gasto_usd.toFixed(2)} dólares de Claude este mes.` : ""}
            {p.creada ? ` Tiene cuenta desde el ${fecha(p.creada)}.` : ""}
            {!p.con_onix ? " Todavía no crea su Ónix." : ""}
          </div>
          <div className="sus-pagos">
            <div className="sus-pagos-cab">
              <span>{pagos.length ? `Ha pagado ${dinero(p.total_pagado)}` : "Sin pagos apuntados"}</span>
              {p.pagado_fuera_hasta > 0 && <span className="sus-info">{p.pago_fuera_vigente ? `Cubierto hasta el ${fecha(p.pagado_fuera_hasta)}` : `Se le acabó el ${fecha(p.pagado_fuera_hasta)}`}</span>}
            </div>
            {mostrar.map((x) => (
              <div key={x.id} className="sus-pago">
                <div className="sus-pago-linea">
                  <span><b className="c-num">{dinero(x.monto)}</b> el {fecha(x.fecha)}</span>
                  <span className="sus-info">{x.dias ? periodoTxt(x.dias) : "Solo apuntado"}</span>
                </div>
                {x.nota && <div className="sus-info">{x.nota}</div>}
                {x.comision > 0 && (
                  <div className="sus-comision">
                    <span>{`Comisión de ${dinero(x.comision)} para ${x.referido}`}</span>
                    <button className={"sus-marca" + (x.comision_pagada ? " si" : "")} onClick={() => comision(x, !x.comision_pagada)}
                      aria-pressed={!!x.comision_pagada}>{x.comision_pagada ? "Pagada" : "Marcar pagada"}</button>
                  </div>
                )}
              </div>
            ))}
            {pagos.length > 3 && <button className="sus-mas" onClick={() => setViendo(!viendo)}>{viendo ? "Ver solo los últimos" : `Ver los ${pagos.length}`}</button>}
            <div className="sus-info">{p.referido ? `Lo recomendó ${p.referido.nombre}${p.referido.pct ? `, ${p.referido.pct}% de comisión` : ", sin comisión"}.` : "Nadie lo recomendó."}</div>
          </div>
          <div className="sus-botones">
            <button className="btn borde chico" onClick={apuntar}>Apuntar pago</button>
            <button className="btn borde chico" onClick={ponerReferido}>{p.referido ? "Cambiar referido" : "Poner referido"}</button>
          </div>
          <div className="sus-botones">
            {p.estado !== "suspendida" && <button className="btn borde chico" onClick={() => pedir("dar")}>Dar tiempo</button>}
            {p.estado === "cortesia" && <button className="btn borde chico" onClick={() => pedir("quitar_tiempo")}>Quitar cortesía</button>}
            {p.cobro_activo && <button className="btn borde chico peligro" onClick={() => pedir("cancelar_cobro")}>Cancelar cobro</button>}
            {p.estado === "suspendida"
              ? <button className="btn borde chico" onClick={() => pedir("reactivar")}>Regresar acceso</button>
              : <button className="btn borde chico peligro" onClick={() => pedir("suspender")}>Pausar acceso</button>}
          </div>
        </div>
      )}
    </div>
  );
}

// qué dice cada acción en los dos pasos
function textos(pide, dias, avisar) {
  const { tipo, s, p } = pide;
  const x = s || p || {};
  const quien = x.nombre || x.correo;
  const corto = primerNombre(x);
  const regalo = dias ? `, con ${tiempoTxt(dias).toLowerCase()} sin costo` : "";
  const correoTxt = avisar ? " y le llega un correo avisándole" : ", sin mandarle correo";
  switch (tipo) {
    case "aceptar": return { titulo: `¿Aceptar a ${quien}?`, conTiempo: "opcional",
      uno: `Le llega un correo a ${x.correo} para crear su cuenta${regalo}.`,
      dos: `Vas a aceptar a ${quien}${regalo}. El correo sale en cuanto confirmes.`, boton: `Aceptar a ${corto}` };
    case "denegar": return { titulo: `¿Denegar a ${quien}?`, peligro: true,
      uno: `Le llega un correo a ${x.correo} diciéndole que por ahora no hay lugar.`,
      dos: `Vas a denegar a ${quien}. El correo no se puede regresar, aunque después la puedes aceptar.`, boton: `Denegar a ${corto}` };
    case "invitar": return { titulo: `¿Invitar a ${quien}?`, conTiempo: "opcional",
      uno: `Le llega un correo a ${x.correo} para crear su cuenta${regalo}.`,
      dos: `Vas a invitar a ${x.correo}${regalo}. El correo sale en cuanto confirmes.`, boton: `Invitar a ${corto}` };
    case "reenviar": return { titulo: `¿Reenviarle la invitación a ${quien}?`,
      uno: `Le llega otra vez el correo para crear su cuenta a ${x.correo}.`,
      dos: `Vas a mandarle de nuevo la invitación a ${x.correo}.`, boton: "Reenviar correo" };
    case "quitar_invitacion": return { titulo: `¿Quitarle la invitación a ${quien}?`, peligro: true,
      uno: "Ya no va a poder crear su cuenta con ese correo. No se le avisa.",
      dos: `Vas a quitarle la invitación a ${x.correo}.`, boton: "Quitar invitación" };
    case "dar": return { titulo: `¿Cuánto tiempo le das a ${quien}?`, conTiempo: "obligatorio", conAviso: true,
      uno: dias ? `${p.cobro_activo ? "Se le recorre la fecha de su siguiente cobro" : "Tiene Ónix sin costo"} por ${tiempoTxt(dias).toLowerCase()}${correoTxt}.` : "Escoge cuánto tiempo.",
      dos: `Vas a darle ${tiempoTxt(dias).toLowerCase()} a ${quien}${correoTxt}.`, boton: `Dar ${tiempoTxt(dias).toLowerCase()} a ${corto}` };
    case "quitar_tiempo": return { titulo: `¿Quitarle la cortesía a ${quien}?`, peligro: true,
      uno: "Queda como cualquier cuenta sin plan: cuando se empiece a cobrar, tendría que pagar. No se le avisa.",
      dos: `Vas a quitarle la cortesía a ${quien}.`, boton: "Quitar cortesía" };
    case "cancelar_cobro": return { titulo: `¿Cancelar el cobro de ${quien}?`, peligro: true,
      uno: "Mercado Pago deja de cobrarle cada mes. Sigue con su plan hasta lo que ya pagó.",
      dos: `Vas a cancelar la suscripción de ${quien} en Mercado Pago. Para volver, tendría que suscribirse de nuevo.`, boton: "Cancelar su cobro" };
    case "suspender": return { titulo: `¿Pausar el acceso de ${quien}?`, peligro: true, conAviso: true,
      uno: `Su Ónix guarda todo pero deja de pensar${p.cobro_activo ? ", y se cancela su cobro en Mercado Pago" : ""}${correoTxt}.`,
      dos: `Vas a pausar a ${quien}. Lo regresas cuando quieras desde aquí.`, boton: `Pausar a ${corto}` };
    case "reactivar": return { titulo: `¿Regresarle el acceso a ${quien}?`, conAviso: true,
      uno: `Su Ónix vuelve a pensar como siempre${correoTxt}.`,
      dos: `Vas a regresarle el acceso a ${quien}.`, boton: `Regresar a ${corto}` };
    default: return { titulo: "", uno: "", dos: "", boton: "Confirmar" };
  }
}

function Confirmar({ pide, cerrar, hacer }) {
  const [paso, setPaso] = useState(1);
  const [dias, setDias] = useState(0);
  const [avisar, setAvisar] = useState(true);
  const [listo2, setListo2] = useState(false);
  const [va, setVa] = useState(false);
  const reloj = useRef(null);
  useEffect(() => {
    if (pide) { setPaso(1); setDias(pide.tipo === "dar" ? 30 : 0); setAvisar(true); setVa(false); setListo2(false); }
    return () => clearTimeout(reloj.current);
  }, [pide]);
  if (!pide) return <Hoja abierta={false} cerrar={cerrar} titulo="" />;
  const t = textos(pide, dias, avisar);
  const x = pide.s || pide.p || {};
  const siguiente = () => {
    setPaso(2); setListo2(false);
    clearTimeout(reloj.current);
    reloj.current = setTimeout(() => setListo2(true), 900);   // un dedo que se fue dos veces seguidas no confirma
  };
  const confirmar = async () => {
    if (va) return;
    setVa(true);
    const datos = { accion: pide.tipo, correo: x.correo, id: x.id, nombre: x.nombre, avisar };
    if (t.conTiempo) datos.dias = dias || 0;
    const ok = await hacer(datos);
    setVa(false);
    if (ok) cerrar();
  };
  return (
    <Hoja abierta={!!pide} cerrar={cerrar} titulo={paso === 1 ? t.titulo : "Confírmalo otra vez"}>
      <div className="sus-hoja">
        {paso === 1 ? (
          <>
            {t.conTiempo && (
              <div className="sus-tiempos" role="radiogroup" aria-label="Tiempo sin costo">
                {t.conTiempo === "opcional" && <button role="radio" aria-checked={!dias} className={!dias ? "si" : ""} onClick={() => setDias(0)}>Nada extra</button>}
                {TIEMPOS.map(([n, txt]) => (pide.p && pide.p.cobro_activo && n < 0) ? null : (
                  <button key={n} role="radio" aria-checked={dias === n} className={dias === n ? "si" : ""} onClick={() => setDias(n)}>{txt}</button>
                ))}
              </div>
            )}
            {t.conAviso && (
              <div className="sus-aviso">
                <span>Avisarle por correo</span>
                <Interruptor on={avisar} cambiar={setAvisar} etiqueta="Avisarle por correo" />
              </div>
            )}
            <p className="sus-txt">{t.uno}</p>
            <button className={"btn" + (t.peligro ? " peligro" : "")} disabled={t.conTiempo === "obligatorio" && !dias} onClick={siguiente}>Sí, {t.boton.charAt(0).toLowerCase() + t.boton.slice(1)}</button>
            <button className="btn borde" onClick={cerrar}>No, dejarlo así</button>
          </>
        ) : (
          <>
            <p className="sus-txt fuerte">{t.dos}</p>
            <button className="btn borde" onClick={() => setPaso(1)}>Regresar</button>
            <button className={"btn" + (t.peligro ? " peligro" : "")} disabled={!listo2 || va} onClick={confirmar}>
              {va ? "Haciéndolo" : t.boton}</button>
          </>
        )}
      </div>
    </Hoja>
  );
}

function Anadir({ abierta, cerrar, pedir }) {
  const [correo, setCorreo] = useState("");
  const [nombre, setNombre] = useState("");
  useEffect(() => { if (abierta) { setCorreo(""); setNombre(""); } }, [abierta]);
  const bueno = /^[^@\s]{1,64}@[^@\s]{1,190}\.[a-z]{2,24}$/i.test(correo.trim());
  return (
    <Hoja abierta={abierta} cerrar={cerrar} titulo="Añadir a alguien">
      <div className="sus-hoja">
        <p className="sus-txt">Le llega una invitación para crear su cuenta. En el siguiente paso escoges si le das tiempo sin costo.</p>
        <input className="campo" type="email" inputMode="email" autoCapitalize="off" autoCorrect="off" placeholder="Su correo"
          value={correo} maxLength={120} onChange={(e) => setCorreo(e.target.value)} aria-label="Su correo" />
        <input className="campo" placeholder="Su nombre (opcional)" value={nombre} maxLength={60}
          onChange={(e) => setNombre(e.target.value)} aria-label="Su nombre" />
        <button className="btn" disabled={!bueno} onClick={() => pedir({ correo: correo.trim().toLowerCase(), nombre: nombre.trim() })}>Seguir con la invitación</button>
      </div>
    </Hoja>
  );
}

// Apuntar un pago que te hicieron por fuera: cuánto, cuándo, cuánto tiempo cubre (se le da ese acceso, encadenado a lo
// que ya tenía) y la comisión de quien lo recomendó (se sugiere con su porcentaje).
function ApuntarPago({ p, cerrar, hacer }) {
  const [monto, setMonto] = useState("");
  const [dias, setDias] = useState(30);
  const [dia, setDia] = useState(hoyISO());
  const [nota, setNota] = useState("");
  const [comision, setComision] = useState("");
  const [tocada, setTocada] = useState(false);       // si escribiste la comisión a mano, ya no se recalcula
  const [va, setVa] = useState(false);
  useEffect(() => { if (p) { setMonto(""); setDias(30); setDia(hoyISO()); setNota(""); setComision(""); setTocada(false); setVa(false); } }, [p]);
  const pct = (p && p.referido && p.referido.pct) || 0;
  const n = Number(String(monto).replace(/[$,\s]/g, ""));
  useEffect(() => { if (!tocada) setComision(pct && n > 0 ? String(Math.round(n * pct) / 100) : ""); }, [n, pct, tocada]);
  if (!p) return <Hoja abierta={false} cerrar={cerrar} titulo="" />;
  const c = Number(String(comision).replace(/[$,\s]/g, "")) || 0;
  const bueno = n > 0 && c >= 0 && c <= n;
  const apuntar = async () => {
    if (va || !bueno) return;
    setVa(true);
    const ok = await hacer({ accion: "pago", id: p.id, correo: p.correo, monto: n, dias, fecha: dia, nota: nota.trim(),
      comision: p.referido ? c : 0 });
    setVa(false);
    if (ok) cerrar();
  };
  return (
    <Hoja abierta={!!p} cerrar={cerrar} titulo={`Pago de ${primerNombre(p)}`}>
      <div className="sus-hoja">
        <input className="campo" inputMode="decimal" placeholder="Cuánto pagó, en pesos" value={monto} maxLength={12}
          onChange={(e) => setMonto(e.target.value)} aria-label="Cuánto pagó" />
        <div className="sus-etq">Qué tiempo cubre</div>
        <div className="sus-tiempos" role="radiogroup" aria-label="Qué tiempo cubre">
          {PERIODOS.map(([k, t]) => (
            <button key={k} role="radio" aria-checked={dias === k} className={dias === k ? "si" : ""} onClick={() => setDias(k)}>{t}</button>
          ))}
        </div>
        <div className="sus-etq">Cuándo pagó</div>
        <input className="campo" type="date" value={dia} max={hoyISO()} onChange={(e) => setDia(e.target.value)} aria-label="Cuándo pagó" />
        <input className="campo" placeholder="Nota (opcional): transferencia, efectivo" value={nota} maxLength={120}
          onChange={(e) => setNota(e.target.value)} aria-label="Nota" />
        {p.referido ? <>
          <div className="sus-etq">{`Comisión para ${p.referido.nombre}${pct ? `, ${pct}%` : ""}`}</div>
          <input className="campo" inputMode="decimal" placeholder="Comisión en pesos (0 si no lleva)" value={comision} maxLength={12}
            onChange={(e) => { setTocada(true); setComision(e.target.value); }} aria-label="Comisión" />
        </> : <p className="sus-txt">Nadie lo recomendó, así que no lleva comisión. Si alguien lo recomendó, ponlo antes con Poner referido.</p>}
        <p className="sus-txt">{n > 0 ? `Vas a apuntar ${dinero(n)}${dias ? ` y darle ${periodoTxt(dias).toLowerCase()} de acceso` : ""}${p.referido && c > 0 ? `, con ${dinero(c)} de comisión para ${p.referido.nombre}` : ""}. No le llega correo.` : "No le llega ningún correo: solo es para que lleves la cuenta."}</p>
        <button className="btn" disabled={!bueno || va} onClick={apuntar}>{va ? "Apuntando" : n > 0 ? `Apuntar ${dinero(n)}` : "Apuntar pago"}</button>
      </div>
    </Hoja>
  );
}

// Quién lo recomendó: otra persona con cuenta o alguien sin cuenta (solo su nombre), y qué porcentaje le toca.
function PonerReferido({ p, gente, cerrar, hacer }) {
  const [quien, setQuien] = useState("");
  const [nombre, setNombre] = useState("");
  const [pct, setPct] = useState(10);
  const [va, setVa] = useState(false);
  useEffect(() => {
    if (!p) return;
    setQuien(p.referido ? (p.referido.por_cuenta || "otro") : "");
    setNombre(p.referido && !p.referido.por_cuenta ? p.referido.nombre : "");
    setPct(p.referido ? p.referido.pct : 10);
    setVa(false);
  }, [p]);
  if (!p) return <Hoja abierta={false} cerrar={cerrar} titulo="" />;
  const otros = gente.filter((g) => g.id !== p.id);
  const bueno = quien && (quien !== "otro" || nombre.trim());
  const guardar = async (quitar) => {
    if (va) return;
    setVa(true);
    const ok = await hacer(quitar ? { accion: "referido", id: p.id, correo: p.correo, por_cuenta: "", por_nombre: "", pct: 0 }
      : { accion: "referido", id: p.id, correo: p.correo, por_cuenta: quien === "otro" ? "" : quien,
        por_nombre: quien === "otro" ? nombre.trim() : "", pct });
    setVa(false);
    if (ok) cerrar();
  };
  return (
    <Hoja abierta={!!p} cerrar={cerrar} titulo={`¿Quién recomendó a ${primerNombre(p)}?`}>
      <div className="sus-hoja">
        <select className="campo" value={quien} onChange={(e) => setQuien(e.target.value)} aria-label="Quién lo recomendó">
          <option value="">Escoge a alguien</option>
          {otros.map((g) => <option key={g.id} value={g.id}>{g.nombre || g.correo}</option>)}
          <option value="otro">Alguien sin cuenta</option>
        </select>
        {quien === "otro" && <input className="campo" placeholder="Su nombre" value={nombre} maxLength={60}
          onChange={(e) => setNombre(e.target.value)} aria-label="Su nombre" />}
        <div className="sus-etq">Su comisión de cada pago</div>
        <div className="sus-tiempos" role="radiogroup" aria-label="Comisión">
          {PCTS.map((k) => (
            <button key={k} role="radio" aria-checked={pct === k} className={pct === k ? "si" : ""} onClick={() => setPct(k)}>{k ? `${k}%` : "Sin comisión"}</button>
          ))}
        </div>
        <p className="sus-txt">Cuando apuntes un pago de {primerNombre(p)}, la comisión ya sale calculada y la puedes cambiar.</p>
        <button className="btn" disabled={!bueno || va} onClick={() => guardar(false)}>{va ? "Guardando" : "Guardar referido"}</button>
        {p.referido && <button className="btn borde peligro-t" disabled={va} onClick={() => guardar(true)}>Quitar referido</button>}
      </div>
    </Hoja>
  );
}
