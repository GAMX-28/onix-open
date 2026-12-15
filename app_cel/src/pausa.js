// Recordatorio de pausa: la cuenta, sin React (la prueba la corre con node, tests/test_recordatorio_pausa.py).
// Apagado si no lo prendes (Ajustes › Tiempo y enfoque). Avisa cuando llevas N minutos seguidos con la app a la vista
// o N órdenes desde la app en una hora. Es un aviso que se quita con un toque: nunca tapa ni bloquea nada.
//
// estado = { desde, visto, ordenes: [t…], callado }  (todo en milisegundos)
//   desde    cuándo empezó este rato seguido en la app
//   visto    la última vez que la app estaba a la vista
//   ordenes  las órdenes que mandaste desde la app (solo la última hora)
//   callado  hasta cuándo no avisar («Hoy ya no»)
export const HUECO = 5 * 60 * 1000;          // 5 min fuera de la app: el rato seguido empieza de nuevo
export const HORA = 60 * 60 * 1000;

export const nuevo = (ahora) => ({ desde: ahora, visto: ahora, ordenes: [], callado: 0 });

// cada tantos segundos con la app a la vista
export function latido(estado, ahora) {
  const e = estado && estado.desde ? estado : nuevo(ahora);
  const seguido = ahora - e.visto <= HUECO;
  return { ...e, desde: seguido ? e.desde : ahora, visto: ahora, ordenes: (e.ordenes || []).filter((t) => ahora - t < HORA) };
}

export function orden(estado, ahora) {
  const e = latido(estado, ahora);
  return { ...e, ordenes: [...e.ordenes, ahora] };
}

// ¿toca avisar? null, o { motivo: "minutos" | "ordenes", n, texto }
export function toca(estado, ajustes, ahora) {
  if (!ajustes || !ajustes.pausa_activa || !estado || ahora < (estado.callado || 0)) return null;
  const min = Math.floor((ahora - estado.desde) / 60000);
  const tope = Number(ajustes.pausa_minutos) || 30;
  if (min >= tope) return { motivo: "minutos", n: min, texto: `Llevas ${min} minutos seguidos aquí.` };
  const cuantas = (estado.ordenes || []).filter((t) => ahora - t < HORA).length;
  const topeOrd = Number(ajustes.pausa_ordenes) || 0;                 // 0: no cuenta órdenes
  if (topeOrd && cuantas >= topeOrd) return { motivo: "ordenes", n: cuantas, texto: `Van ${cuantas} órdenes en la última hora.` };
  return null;
}

// «Va»: el rato seguido y la cuenta de órdenes empiezan de nuevo (vuelve a avisar después de otros N)
export const descartar = (estado, ahora) => ({ ...nuevo(ahora), callado: estado ? estado.callado || 0 : 0 });
// «Hoy ya no»: callado hasta la medianoche de este cel
export function hoyNo(estado, ahora) {
  const fin = new Date(ahora); fin.setHours(24, 0, 0, 0);
  return { ...nuevo(ahora), callado: fin.getTime() };
}
