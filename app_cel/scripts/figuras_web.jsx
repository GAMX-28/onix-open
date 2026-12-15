// Las figuritas de «Cómo hacerlo» (src/figura.jsx) para la página de onixpin.com (En tu cel › Gym). La página no
// carga React: aquí se dibujan los cuadros de cada ejercicio una vez y la página solo los va cambiando.
// Correr (desde app_cel/):
//   npx esbuild scripts/figuras_web.jsx --bundle --platform=node --jsx=automatic --format=cjs --outfile=/tmp/figuras.cjs
//   node /tmp/figuras.cjs ../nube/web/figuras.json
import { writeFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { ANIM, mezcla, Cuerpo } from "../src/figura.jsx";

const LISTA = ["sentadilla", "press_banca", "remo_inclinado", "hip_thrust", "laterales", "lagartija"];
const CUADROS = 18;
const corto = (s) => s.replace(/-?\d+\.\d+/g, (x) => String(Math.round(parseFloat(x) * 10) / 10));

const salida = {};
for (const id of LISTA) {
  const A = ANIM[id];
  const b = { ...A.a, ...A.b };
  const cuadros = [];
  for (let i = 0; i < CUADROS; i++) {
    cuadros.push(corto(renderToStaticMarkup(<Cuerpo P={mezcla(A.a, b, i / (CUADROS - 1))} props={A.props} />)));
  }
  salida[id] = { piso: !A.a.sinpiso, quieto: !!A.quieto,
    fantasma: A.quieto ? "" : corto(renderToStaticMarkup(<Cuerpo P={A.a} fantasma />)), cuadros };
}
writeFileSync(process.argv[2], JSON.stringify(salida));
console.log(`${Object.keys(salida).length} ejercicios, ${CUADROS} cuadros cada uno`);
