// Zoom con dos dedos en el iPhone (3 dic 2026: «al hacer zoom se bugea horrible, parpadea y enseña lo de atrás»).
// Al acercar, el visualViewport se encoge igual que cuando sube el teclado, y teclado.js lo confundía con el teclado:
// cada vez que movías la vista la regresaba arriba (scrollTo) y «subía el teclado» cientos de px (--kb y
// body.con-teclado), así que todo brincaba y se volvía a pintar a cada cuadro. Aquí va la cuenta, sin nada del DOM,
// para probarla con node (zoom.test.mjs).
export const ZOOM_MIN = 1.01;                       // arriba de esto es zoom de la persona, no redondeo del iPhone
export const conZoom = (escala) => Number.isFinite(escala) && escala > ZOOM_MIN;

// Cuánto tapa el teclado. alto: el alto de la app (#root); vv: {height, offsetTop, scale} del visualViewport;
// scrollY: el de la ventana; antes: lo que se había medido. Regresa {kb, regresar}: kb, los px que tapa (0 si son 80 o
// menos: eso no es teclado); regresar, si hay que devolver la página arriba (iOS la recorrió para enseñar una caja).
// Con zoom no se cambia nada: el alto chico y el offsetTop son la persona acercando y moviendo la vista.
export function medirTeclado(alto, vv, scrollY = 0, antes = 0) {
  if (!vv) return { kb: antes, regresar: false };
  if (conZoom(vv.scale)) return { kb: antes, regresar: false };
  const arriba = vv.offsetTop || 0;
  const regresar = alto - vv.height > 80 && (arriba > 0 || scrollY > 0);
  const tapa = Math.max(0, Math.round(alto - vv.height - arriba));
  return { kb: tapa > 80 ? tapa : 0, regresar };
}
