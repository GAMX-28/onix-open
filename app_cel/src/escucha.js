// Las esperas largas de la app (la bandeja del Walkie y la de los chats cifrados): el Walkie da pocas por cuenta y
// contesta 429 «demasiadas esperas» cuando ya están ocupadas (tus compus, otro cel, otra pestaña). Antes, tras un 429
// la app volvía a pedir CON espera cada 6 a 8 s y le tocaba 429 otra vez: la lista y el chat abierto dejaban de ponerse
// al día en ese dispositivo (día de la Expo, 4 dic 2026). Ahora, tras un 429, las siguientes vueltas preguntan sin
// esperar (eso no ocupa lugar) cada PAUSA_SIN_ESPERA y luego se vuelve a intentar la espera larga.
export const ESPERA_LARGA = 20;            // segundos que aguanta la nube una bandeja
export const VUELTAS_SIN_ESPERA = 10;      // vueltas sin esperar tras un 429 (como un minuto)
export const PAUSA_SIN_ESPERA = 6000;      // ms entre vueltas sin espera
export const escuchaNueva = () => ({ espera: ESPERA_LARGA, quedan: 0 });

// cómo va la siguiente vuelta: «antes» es la escucha de la vuelta que acaba de terminar y «e» su error (o null)
export function siguienteEscucha(antes, e) {
  if (e && e.status === 429) return { espera: 0, quedan: VUELTAS_SIN_ESPERA };
  if (!e && antes && antes.quedan > 1) return { espera: 0, quedan: antes.quedan - 1 };
  return escuchaNueva();
}
// cuánto se aguanta antes de la siguiente vuelta (ms): nada tras una espera larga que salió bien
export function pausaTras(antes, e, trasError = 8000) {
  if (e) return e.status === 429 ? 500 : trasError;
  return antes && !antes.espera ? PAUSA_SIN_ESPERA : 0;
}
export const dormir = (ms) => (ms > 0 ? new Promise((r) => setTimeout(r, ms)) : Promise.resolve());
