// La figurita que enseña cada ejercicio en «Cómo hacerlo». Dibujo propio: un esqueleto de líneas visto de lado (o de
// frente), que se mueve entre dos posturas. Cada postura dice dónde va la cadera, hacia dónde apunta el torso y dónde
// van manos y pies; codos y rodillas salen solos (cinemática inversa), así los pies no patinan y las manos no se
// despegan de la barra. Sin videos ni GIFs de terceros (reports/Rutinas de ejercicio en apps.md, licencias).
//
// Postura: c = cadera; t = ángulo del torso (0 a la derecha, -90 arriba) o h = hacia dónde va el hombro;
// m/m2 = mano cerca/lejos (absoluta) o mr = relativa al hombro, mc = relativa a la cadera; p/p2 = pie (o pr relativo
// a la cadera); punta = dónde toca la punta del pie; kb/eb = hacia dónde se doblan rodilla y codo.
// La figura ve a la derecha. Piso en y = 108. Con «frente» se dibuja de frente y los brazos y piernas van en espejo.
import { useEffect, useMemo, useState } from "react";

const L = { torso: 30, cabeza: 6.2, cuello: 3, brazo: 15, ante: 14, muslo: 23, pierna: 22, pie: 7 };
const PISO = 108;
const R = Math.PI / 180;

const PARADO = { c: [80, 63], t: -89, p: [84, 108], p2: [80, 108], kb: [1, 0], kb2: [1, 0], eb: [-0.3, 1] };
const ACOSTADO = { h: [40, 101], c: [70, 102], m: [56, 107], m2: [54, 107], kb: [0, -1], kb2: [0, -1] };

// cada una: a y b son las dos posturas; b hereda lo que no cambia. props: lo que se dibuja alrededor.
const ANIM = {
  sentadilla: { a: { ...PARADO, c: [78, 63], t: -88, mr: [24, 3], mr2: [24, 3], eb: [0, 1] }, b: { c: [63, 84], t: -50 } },
  prensa: {
    a: { c: [56, 92], t: -145, p: [93, 66], p2: [91, 68], pd: -125, kb: [-0.3, -1], kb2: [-0.3, -1], m: [62, 95], eb: [0, 1] },
    b: { p: [80, 76], p2: [78, 78] },
    props: [{ k: "linea", de: [22, 80], a: [56, 101] }, { k: "linea", de: [50, 97], a: [50, 108] }, { k: "plataforma", en: "pie", ang: -35 }],
  },
  extension: {
    a: { c: [58, 86], t: -95, p: [84, 107], p2: [82, 107], kb: [0.6, -1], kb2: [0.6, -1], m: [62, 91], eb: [0, 1] },
    b: { p: [103, 83], p2: [101, 84] },
    props: [{ k: "linea", de: [40, 91], a: [82, 91] }, { k: "linea", de: [42, 91], a: [40, 58] }, { k: "cojin", en: "pie" }],
  },
  bulgara: {
    a: { c: [82, 64], t: -86, p: [98, 108], p2: [55, 85], punta2: [47, 88], kb: [1, 0], kb2: [0, 1], mr: [2, 29], mr2: [2, 29], eb: [0, 1] },
    b: { c: [77, 86], t: -80 },
    props: [{ k: "silla", x: 30, y: 89, w: 28 }],
  },
  zancada: {
    a: { ...PARADO, p: [86, 108], p2: [78, 108], punta2: [85, 108], mr: [4, 28], mr2: [4, 28], kb2: [0, 1], eb: [0, 1] },
    b: { c: [70, 84], t: -88, p: [90, 108], p2: [49, 103], punta2: [55, 108] },
  },
  escalon: {
    a: { c: [76, 66], t: -82, p: [96, 90], p2: [70, 108], kb: [1, 0], kb2: [1, 0], mr: [3, 28], mr2: [3, 28], eb: [0, 1] },
    b: { c: [92, 48], t: -88, p2: [90, 84] },
    props: [{ k: "escalon", x: 84, y: 91, w: 42 }],
  },
  bisagra: {
    a: { ...PARADO, c: [78, 63], t: -88, p: [82, 108], mr: [2, 28], mr2: [2, 28], eb: [0, 1] },
    b: { c: [66, 66], t: -14 },
    props: [{ k: "mancuerna", en: "mano" }],
  },
  hip_thrust: {
    a: { h: [42, 80], c: [64, 100], p: [96, 108], p2: [94, 108], mc: [2, -5], mc2: [2, -5], kb: [0, -1], kb2: [0, -1], eb: [0, -1] },
    b: { c: [72, 80] },
    props: [{ k: "banco", x: 22, y: 85, w: 28 }, { k: "disco", en: "mano" }],
  },
  puente: { a: { ...ACOSTADO, p: [96, 108], p2: [94, 108] }, b: { c: [70, 85] } },
  puente_silla: {
    a: { ...ACOSTADO, c: [68, 102], p: [102, 81], p2: [100, 81] }, b: { c: [72, 84] },
    props: [{ k: "silla", x: 94, y: 85, w: 28, der: true }],
  },
  curl_toalla: {
    a: { ...ACOSTADO, c: [72, 90], p: [114, 105], p2: [112, 105], pd: -80 }, b: { c: [74, 86], p: [94, 105], p2: [92, 105] },
    props: [{ k: "toalla", en: "pie" }],
  },
  curl_femoral_maq: {
    a: { h: [44, 90], c: [74, 90], p: [114, 92], p2: [112, 92], pd: 80, kb: [0, 1], kb2: [0, 1], m: [40, 97], eb: [0, 1] },
    b: { p: [96, 70], p2: [94, 71], pd: -20 },
    props: [{ k: "banco", x: 30, y: 97, w: 70 }, { k: "cojin", en: "pie" }],
  },
  pantorrilla: {
    a: { ...PARADO, punta: [91, 108], punta2: [87, 108], mr: [2, 28], mr2: [2, 28], eb: [0, 1] },
    b: { c: [81, 57], p: [85, 102], p2: [81, 102] },
  },
  press_banca: {
    a: { h: [40, 86], c: [70, 86], p: [100, 108], p2: [98, 108], kb: [0, -1], kb2: [0, -1], m: [44, 57], m2: [43, 57], eb: [0, 1] },
    b: { m: [46, 78], m2: [45, 78] },
    props: [{ k: "banco", x: 24, y: 92, w: 70 }, { k: "disco", en: "mano" }],
  },
  lagartija: {
    a: { c: [83, 88], t: -21, p: [40, 104], p2: [40, 104], punta: [44, 108], punta2: [44, 108], m: [112, 108], m2: [110, 108], kb: [0, 1], kb2: [0, 1], eb: [-1, -0.5] },
    b: { c: [86, 100], t: -4.5 },
  },
  aperturas: {
    a: { frente: true, c: [80, 64], pr: [4, 45], mr: [30, 6], eb: [1, 0.3] },
    b: { mr: [-6, 9] },
    props: [{ k: "cable", desde: [150, 26], en: "mano" }, { k: "cable", desde: [10, 26], en: "mano2" }],
  },
  press_arriba: {
    a: { ...PARADO, mr: [4, 2], mr2: [4, 2], eb: [0.4, 1] }, b: { mr: [2, -28], mr2: [2, -28] },
    props: [{ k: "mancuerna", en: "mano" }],
  },
  pike: {
    a: { c: [66, 64], t: 43, p: [48, 106], p2: [48, 106], punta: [52, 108], punta2: [52, 108], m: [100, 108], m2: [98, 108], kb: [0, 1], kb2: [0, 1], eb: [-1, -0.3] },
    b: { c: [72, 66], t: 58 },
  },
  laterales: {
    a: { frente: true, c: [80, 64], pr: [3, 45], mr: [3, 28.9], eb: [1, 0.4] }, b: { mr: [28, -1], eb: [0.2, 1] },
    props: [{ k: "mancuerna", en: "mano" }, { k: "mancuerna", en: "mano2" }],
  },
  ytw: {
    a: { h: [100, 102], c: [70, 104], p: [26, 105], p2: [26, 105], punta: [22, 108], punta2: [22, 108], kb: [0, -1], kb2: [0, -1], m: [127, 92], m2: [126, 93], eb: [1, -1] },
    b: { m: [104, 95], m2: [103, 95], eb: [-1, -1] },
  },
  remo_inclinado: {
    a: { ...PARADO, c: [70, 64], t: -22, p: [82, 108], p2: [78, 108], mr: [0, 28], mr2: [0, 28], eb: [-1, -1] },
    b: { mr: [-10, 12], mr2: [-10, 12] },
    props: [{ k: "mancuerna", en: "mano" }],
  },
  remo_sentado: {
    a: { c: [56, 90], t: -92, p: [98, 100], p2: [96, 100], kb: [0, -1], kb2: [0, -1], mr: [28, 8], mr2: [28, 8], eb: [-1, 0] },
    b: { t: -97, mr: [6, 12], mr2: [6, 12] },
    props: [{ k: "banco", x: 30, y: 93, w: 50 }, { k: "linea", de: [104, 92], a: [104, 108] }, { k: "cable", desde: [140, 70], en: "mano" }],
  },
  remo_invertido: {
    a: { c: [75, 94], t: -16, p: [30, 105], p2: [30, 105], pd: -75, kb: [0, 1], kb2: [0, 1], m: [96, 57], m2: [94, 57], eb: [-0.5, 1] },
    b: { c: [70, 82], t: -28 },
    props: [{ k: "mesa", x: 90, y: 56, w: 60 }],
  },
  remo_puerta: {
    a: { c: [71, 62], t: -112, p: [88, 104], p2: [86, 104], pd: -20, kb: [1, 0], kb2: [1, 0], mr: [27, 10], mr2: [27, 10], eb: [-1, 0.3] },
    b: { c: [80, 60], t: -100, mr: [9, 8], mr2: [9, 8] },
    props: [{ k: "linea", de: [122, 24], a: [122, 108], grueso: true }, { k: "cable", desde: [120, 54], en: "mano" }],
  },
  dominada: {
    a: { c: [80, 73], t: -90, m: [84, 15], m2: [82, 15], pr: [-14, 32], pr2: [-12, 33], kb: [1, 0.3], kb2: [1, 0.3], eb: [0.6, 0.4], sinpiso: true },
    b: { c: [80, 50], eb: [0.6, 1] },
    props: [{ k: "linea", de: [60, 14], a: [106, 14], grueso: true }],
  },
  jalon: {
    a: { c: [66, 88], t: -86, p: [92, 108], p2: [90, 108], kb: [1, -0.2], kb2: [1, -0.2], mr: [4, -27], mr2: [4, -27], eb: [-0.2, 1] },
    b: { mr: [6, 3], mr2: [6, 3] },
    props: [{ k: "banco", x: 48, y: 92, w: 36 }, { k: "cable", desde: [72, 2], en: "mano" }, { k: "barrita", en: "mano" }],
  },
  curl: {
    a: { ...PARADO, mr: [1, 28], mr2: [1, 28], eb: [-0.3, 1] }, b: { mr: [8, 3], mr2: [8, 3] },
    props: [{ k: "mancuerna", en: "mano" }],
  },
  triceps_polea: {
    a: { ...PARADO, t: -84, mr: [10, 10], mr2: [10, 10], eb: [-0.3, 1] }, b: { mr: [5, 28], mr2: [5, 28] },
    props: [{ k: "cable", desde: [98, 0], en: "mano" }],
  },
  triceps_arriba: {
    a: { ...PARADO, mr: [1, -28], mr2: [1, -28], eb: [0.3, -1] }, b: { mr: [-9, -12], mr2: [-9, -12] },
    props: [{ k: "mancuerna", en: "mano" }],
  },
  fondos: {
    a: { c: [62, 82], t: -90, m: [56, 80], m2: [54, 80], p: [101, 105], p2: [99, 105], pd: -70, kb: [0, -1], kb2: [0, -1], eb: [-1, 0] },
    b: { c: [62, 98] },
    props: [{ k: "silla", x: 32, y: 81, w: 28 }],
  },
  plancha: {
    a: { c: [84.5, 97.4], t: -8.4, p: [40, 104], p2: [40, 104], punta: [44, 108], punta2: [44, 108], m: [128, 107], m2: [126, 107], kb: [0, 1], kb2: [0, 1], eb: [0, 1] },
    b: { c: [84.5, 96.6], t: -8.9 }, quieto: true,
  },
  bicho_muerto: {
    a: { ...ACOSTADO, m: [46, 73], m2: [45, 73], p: [92, 80], p2: [91, 81], kb: [-0.3, -1], kb2: [-0.3, -1], eb: [0, -1] },
    b: { m: [15, 98], p: [114, 99] },
  },
  hollow: {
    a: { ...ACOSTADO, c: [70, 103], m: [17, 98], m2: [17, 98], p: [113, 104], p2: [112, 104], eb: [0, -1] },
    b: { h: [42, 95], m: [19, 88], m2: [19, 88], p: [113, 96], p2: [112, 96] }, quieto: true,
  },
  crunch: {
    a: { ...ACOSTADO, p: [94, 108], p2: [92, 108], mr: [-6, -6], mr2: [-6, -6], eb: [0, -1] }, b: { h: [50, 86] },
  },
  // hincado frente a la polea: la cadera no se mueve y el torso se dobla hacia el piso (antes salía el crunch acostado)
  crunch_polea: {
    a: { c: [84, 85], t: -75, p: [62, 107], p2: [60, 107], punta: [55, 108], punta2: [53, 108], kb: [1, 1], kb2: [1, 1],
      mr: [5, -4], mr2: [5, -4], eb: [1, 1] },
    b: { t: 6, mr: [7, -2], mr2: [7, -2] },
    props: [{ k: "linea", de: [142, 8], a: [142, 108], grueso: true }, { k: "cable", desde: [140, 12], en: "mano" }],
  },
  // brazos estirados de arriba hasta los muslos (el jalón dobla los codos; este no)
  pullover: {
    a: { ...PARADO, c: [72, 63], t: -70, p: [80, 108], p2: [77, 108], mr: [17, -20], mr2: [17, -20], eb: [0, 1] },
    b: { mr: [10, 27], mr2: [10, 27], eb: [1, 0.2] },
    props: [{ k: "cable", desde: [124, 0], en: "mano" }, { k: "barrita", en: "mano" }],
  },
  // de lado, con el brazo estirado bajo el hombro y el otro en la cadera; el cuerpo en diagonal
  plancha_lateral: {
    a: { c: [81.7, 89.1], t: -22, p: [40, 106], p2: [42, 104], punta: [36, 108], punta2: [38, 106], kb: [0, 1], kb2: [0, 1],
      m: [111, 107], mc2: [4, -3], eb: [1, 0], eb2: [0, -1] },
    b: { c: [81.7, 88.1], t: -23 }, quieto: true,
  },
  // rodillas en el piso y los pies arriba, atrás
  lagartija_rodillas: {
    a: { c: [78, 92], t: -25, p: [42, 96], p2: [42, 96], punta: [37, 93], punta2: [37, 93], kb: [0, 1], kb2: [0, 1],
      m: [112, 108], m2: [110, 108], eb: [-1, -0.5] },
    b: { c: [80, 99], t: -8 },
  },
  // manos en la orilla de una mesa: el cuerpo inclinado, más fácil
  lagartija_inclinada: {
    a: { c: [76.4, 80.5], t: -36, p: [40, 106], p2: [40, 106], punta: [44, 108], punta2: [44, 108], kb: [0, 1], kb2: [0, 1],
      m: [108, 86], m2: [106, 86], eb: [-1, -0.5] },
    b: { c: [80.8, 88], t: -25 },
    props: [{ k: "mesa", x: 100, y: 86, w: 50 }],
  },
  // pies en la silla: el cuerpo baja hacia la cabeza, más difícil
  lagartija_declinada: {
    a: { c: [82.9, 82], t: -3.8, p: [38, 84], p2: [38, 84], punta: [43, 85], punta2: [43, 85], kb: [0, 1], kb2: [0, 1],
      m: [118, 108], m2: [116, 108], eb: [-1, -0.5] },
    b: { c: [82.5, 92], t: 8.9 },
    props: [{ k: "silla", x: 14, y: 85, w: 30 }],
  },
  // una pierna en el piso y la otra estirada, siguiendo la línea del cuerpo
  puente_una: {
    a: { ...ACOSTADO, p: [96, 108], p2: [114, 96], kb2: [0, -1] },
    b: { c: [70, 85], p2: [109.7, 63.8] },
  },
  // la pierna de atrás sube mientras el torso baja: una línea de la cabeza al talón
  bisagra_una: {
    a: { ...PARADO, c: [78, 63], t: -88, p: [82, 108], p2: [79, 108], mr: [2, 28], mr2: [2, 28], eb: [0, 1], kb2: [1, 0] },
    b: { c: [66, 66], t: -14, p2: [22.3, 76.9], punta2: [21, 83] },
    props: [{ k: "mancuerna", en: "mano" }],
  },
  // sentadilla hasta tocar la silla
  sentadilla_silla: {
    a: { ...PARADO, c: [78, 63], t: -88, mr: [24, 3], mr2: [24, 3], eb: [0, 1] }, b: { c: [63, 84], t: -50 },
    props: [{ k: "silla", x: 40, y: 87, w: 26 }],
  },
};
export const ANIMACIONES = Object.keys(ANIM);

const suma = (a, b) => [a[0] + b[0], a[1] + b[1]];
const dir = (ang, l) => [Math.cos(ang * R) * l, Math.sin(ang * R) * l];

function ik(raiz, meta, l1, l2, pref) {
  const dx = meta[0] - raiz[0], dy = meta[1] - raiz[1];
  const ang = Math.atan2(dy, dx);
  const d = Math.min(Math.max(Math.hypot(dx, dy), Math.abs(l1 - l2) + 0.5), l1 + l2 - 0.05);
  const phi = Math.acos(Math.max(-1, Math.min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))));
  const fin = [raiz[0] + Math.cos(ang) * d, raiz[1] + Math.sin(ang) * d];
  const medio = [(raiz[0] + fin[0]) / 2, (raiz[1] + fin[1]) / 2];
  const op = [ang + phi, ang - phi].map((a) => [raiz[0] + Math.cos(a) * l1, raiz[1] + Math.sin(a) * l1]);
  const pesa = (j) => (j[0] - medio[0]) * pref[0] + (j[1] - medio[1]) * pref[1];
  return [pesa(op[0]) >= pesa(op[1]) ? op[0] : op[1], fin];
}

const mezcla = (a, b, k) => {
  const out = {};
  for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
    const x = a[key] === undefined ? b[key] : a[key], y = b[key] === undefined ? x : b[key];
    out[key] = Array.isArray(x) ? x.map((v, i) => v + (y[i] - v) * k) : typeof x === "number" ? x + (y - x) * k : x;
  }
  return out;
};

// arma los segmentos de una postura: [{d, lejos, w}], la cabeza y dónde quedaron manos y pies (para los props)
function armar(P) {
  const c = P.c;
  if (P.frente) {
    const hombro = suma(c, [0, -L.torso]);
    const cab = suma(hombro, [0, -(L.cuello + L.cabeza)]);
    const seg = [{ d: `M${c[0]} ${c[1]}L${hombro[0]} ${hombro[1] - L.cuello}`, w: 6.5 },
      { d: `M${hombro[0] - 9} ${hombro[1]}L${hombro[0] + 9} ${hombro[1]}`, w: 5 },
      { d: `M${c[0] - 5} ${c[1]}L${c[0] + 5} ${c[1]}`, w: 5 }];
    const pos = {};
    for (const lado of [1, -1]) {
      const s = suma(hombro, [9 * lado, 0]), q = suma(c, [5 * lado, 0]);
      const [codo, mano] = ik(s, suma(s, [P.mr[0] * lado, P.mr[1]]), L.brazo, L.ante, [P.eb[0] * lado, P.eb[1]]);
      const [rod, pie] = ik(q, suma(q, [P.pr[0] * lado, P.pr[1]]), L.muslo, L.pierna, [lado, 0]);
      seg.push({ d: `M${s[0]} ${s[1]}L${codo[0]} ${codo[1]}L${mano[0]} ${mano[1]}`, w: 5 },
        { d: `M${q[0]} ${q[1]}L${rod[0]} ${rod[1]}L${pie[0]} ${pie[1]}L${pie[0] + 5 * lado} ${pie[1]}`, w: 5 });
      pos[lado > 0 ? "mano" : "mano2"] = mano; pos[lado > 0 ? "pie" : "pie2"] = pie;
    }
    return { seg, cab, ...pos };
  }
  let ang = P.t;
  if (P.h) ang = Math.atan2(P.h[1] - c[1], P.h[0] - c[0]) / R;
  const hombro = suma(c, dir(ang, L.torso));
  const cab = suma(hombro, dir(ang, L.cuello + L.cabeza));
  const out = { seg: [], cab };
  const pierna = (n) => {
    const meta = P["p" + n] || (P["pr" + n] && suma(c, P["pr" + n])) || P.p || suma(c, P.pr);
    const [rod, pie] = ik(c, meta, L.muslo, L.pierna, P["kb" + n] || P.kb || [1, 0]);
    const pu = P["punta" + n] || P.punta || suma(pie, dir(P["pd" + n] ?? P.pd ?? 0, L.pie));
    out["pie" + n] = pie;
    return { d: `M${c[0]} ${c[1]}L${rod[0]} ${rod[1]}L${pie[0]} ${pie[1]}L${pu[0]} ${pu[1]}`, w: 5, lejos: n === "2" };
  };
  const brazo = (n) => {
    const meta = P["m" + n] || (P["mr" + n] && suma(hombro, P["mr" + n])) || (P["mc" + n] && suma(c, P["mc" + n]))
      || P.m || (P.mr && suma(hombro, P.mr)) || suma(c, P.mc);
    const [codo, mano] = ik(hombro, meta, L.brazo, L.ante, P["eb" + n] || P.eb || [0, 1]);
    out["mano" + n] = mano;
    return { d: `M${hombro[0]} ${hombro[1]}L${codo[0]} ${codo[1]}L${mano[0]} ${mano[1]}`, w: 5, lejos: n === "2" };
  };
  const neck = suma(hombro, dir(ang, L.cuello));
  out.seg = [pierna("2"), brazo("2"), { d: `M${c[0]} ${c[1]}L${neck[0]} ${neck[1]}`, w: 6.5 }, pierna(""), brazo("")];
  return out;
}

function Props({ props, f }) {
  return props.map((x, i) => {
    const en = x.en && f[x.en];
    switch (x.k) {
      case "linea": return <line key={i} x1={x.de[0]} y1={x.de[1]} x2={x.a[0]} y2={x.a[1]} className={x.grueso ? "fig-prop gruesa" : "fig-prop"} />;
      case "banco": return <path key={i} className="fig-prop" d={`M${x.x} ${x.y}h${x.w}M${x.x + 5} ${x.y}V${PISO}M${x.x + x.w - 5} ${x.y}V${PISO}`} />;
      case "silla": { const resp = x.der ? x.x + x.w : x.x;
        return <path key={i} className="fig-prop" d={`M${x.x} ${x.y}h${x.w}M${x.x + 3} ${x.y}V${PISO}M${x.x + x.w - 3} ${x.y}V${PISO}M${resp} ${x.y}v-24`} />; }
      case "mesa": return <path key={i} className="fig-prop" d={`M${x.x} ${x.y}h${x.w}M${x.x + x.w - 6} ${x.y}V${PISO}`} />;
      case "escalon": return <rect key={i} className="fig-prop" x={x.x} y={x.y} width={x.w} height={PISO - x.y} rx="2" />;
      case "mancuerna": return en && <path key={i} className="fig-pesa" d={`M${en[0] - 5} ${en[1]}h10`} />;
      case "disco": return en && <circle key={i} className="fig-prop" cx={en[0]} cy={en[1]} r="9" />;
      case "barrita": return en && <path key={i} className="fig-prop gruesa" d={`M${en[0] - 13} ${en[1]}h26`} />;
      case "cable": return en && <line key={i} className="fig-cable" x1={x.desde[0]} y1={x.desde[1]} x2={en[0]} y2={en[1]} />;
      case "cojin": return en && <circle key={i} className="fig-prop" cx={en[0]} cy={en[1]} r="4" />;
      case "toalla": return en && <path key={i} className="fig-prop" d={`M${en[0] - 6} ${PISO - 1}h12`} />;
      case "plataforma": { if (!en) return null; const [dx, dy] = dir(x.ang + 90, 13); const [ox, oy] = dir(x.ang, 4);
        return <line key={i} className="fig-prop gruesa" x1={en[0] + ox - dx} y1={en[1] + oy - dy} x2={en[0] + ox + dx} y2={en[1] + oy + dy} />; }
      default: return null;
    }
  });
}

function Cuerpo({ P, props, fantasma }) {
  const f = armar(P);
  return <g className={fantasma ? "fig-fantasma" : undefined}>
    {!fantasma && props && <Props props={props} f={f} />}
    {f.seg.map((s, i) => <path key={i} d={s.d} strokeWidth={s.w} className={s.lejos ? "fig-hueso lejos" : "fig-hueso"} />)}
    <circle cx={f.cab[0]} cy={f.cab[1]} r={L.cabeza} className="fig-cabeza" />
  </g>;
}

const curva = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);

// Ida en 1 s, pausa, regreso en 1.2 s (bajar lento), pausa. «quieto» (plancha): respira despacio.
function avance(ms, quieto) {
  if (quieto) return (1 - Math.cos((ms % 3600) / 3600 * 2 * Math.PI)) / 2;
  const t = ms % 3000;
  if (t < 300) return 0;
  if (t < 1300) return curva((t - 300) / 1000);
  if (t < 1700) return 1;
  return 1 - curva((t - 1700) / 1300);
}

export { ANIM, armar, mezcla, Cuerpo };

export function Figura({ anim, nombre }) {
  const A = ANIM[anim] || ANIM.sentadilla;
  const b = useMemo(() => ({ ...A.a, ...A.b }), [A]);
  const quieta = typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const [k, setK] = useState(quieta ? 1 : 0);
  useEffect(() => {
    if (quieta) return undefined;
    let id, ultimo = 0;
    const t0 = performance.now();
    const paso = (ahora) => {
      if (ahora - ultimo > 32) { ultimo = ahora; setK(avance(ahora - t0, A.quieto)); }   // ~30 cuadros bastan
      id = requestAnimationFrame(paso);
    };
    id = requestAnimationFrame(paso);
    return () => cancelAnimationFrame(id);
  }, [A, quieta]);
  return <svg className="fig" viewBox="0 0 160 116" role="img" aria-label={`Figura haciendo ${nombre}`}>
    {!A.a.sinpiso && <line className="fig-piso" x1="6" y1={PISO + 0.5} x2="154" y2={PISO + 0.5} />}
    {!A.quieto && <Cuerpo P={A.a} fantasma />}
    <Cuerpo P={mezcla(A.a, b, k)} props={A.props} />
  </svg>;
}
