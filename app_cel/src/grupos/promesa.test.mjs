// Los textos y la página no prometen de más (auditoría del cifrado, 1 dic 2026). Son pruebas de texto: leen el fuente.
//   cd app_cel && node --test "src/grupos/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const leer = (...p) => readFileSync(path.resolve(AQUI, ...p), "utf8");

test("A1: la línea fija dice lo que se puede sostener", () => {
  const hojas = leer("hojas.jsx");
  const m = hojas.match(/export const LINEA_CIFRADO = "([^"]+)"/);
  assert.ok(m, "hojas.jsx sigue exportando LINEA_CIFRADO");
  assert.equal(m[1], "Cifrado de extremo a extremo: el servidor solo guarda paquetes cifrados. Verifiquen sus números en persona");
  for (const f of ["hojas.jsx", "seccion.jsx", "pantallas.jsx", "almacen.js", "voz.js", "mls.js"]) {
    const t = leer(f).split("\n").filter((l) => !l.trim().startsWith("//")).join("\n");
    assert.doesNotMatch(t, /ni el servidor puede leer/i, f);
    assert.doesNotMatch(t, /inhackeable|nivel militar|imposible de (hackear|leer)|100 ?% seguro/i, f);
  }
});

test("A1: la app ya no arma pantallas con innerHTML (camino a Trusted Types)", () => {
  for (const f of ["../base.js", "../bloqueo.js", "../../../nube/bloqueo.js"]) {
    const sinComentarios = leer(f).split("\n").filter((l) => !l.trim().startsWith("//")).join("\n");
    assert.doesNotMatch(sinComentarios, /innerHTML|insertAdjacentHTML|document\.write/, f);
  }
  assert.equal(leer("../bloqueo.js"), leer("../../../nube/bloqueo.js"), "bloqueo.js es el mismo en la app y en el portal");
});
