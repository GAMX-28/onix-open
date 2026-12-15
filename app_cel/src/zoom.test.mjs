// Pruebas del zoom con dos dedos (node --test src/zoom.test.mjs): acercar ya no se confunde con el teclado.
import { test } from "node:test";
import assert from "node:assert/strict";
import { conZoom, medirTeclado, ZOOM_MIN } from "./zoom.js";

const ALTO = 844;            // un iPhone 14 en modo app (100lvh)

test("sin zoom y sin teclado: nada", () => {
  assert.deepEqual(medirTeclado(ALTO, { height: 844, offsetTop: 0, scale: 1 }, 0, 0), { kb: 0, regresar: false });
});

test("el teclado de verdad se sigue midiendo igual", () => {
  assert.deepEqual(medirTeclado(ALTO, { height: 508, offsetTop: 0, scale: 1 }, 0, 0), { kb: 336, regresar: false });
  // iOS recorrió la página para enseñar la caja: se regresa arriba y el teclado es lo que queda abajo
  assert.deepEqual(medirTeclado(ALTO, { height: 508, offsetTop: 40, scale: 1 }, 0, 0), { kb: 296, regresar: true });
  // menos de 80 px no es teclado (la barra de Safari, redondeos)
  assert.deepEqual(medirTeclado(ALTO, { height: 790, offsetTop: 0, scale: 1 }, 0, 0), { kb: 0, regresar: false });
});

test("con zoom no es teclado: no regresa la vista ni mueve nada", () => {
  // a 2x el visualViewport mide la mitad y, al mover la vista, offsetTop cambia: antes eso era «teclado de 422 px» y
  // un scrollTo(0, 0) en cada movimiento (el parpadeo)
  for (const vv of [{ height: 422, offsetTop: 0, scale: 2 }, { height: 422, offsetTop: 300, scale: 2 }, { height: 281, offsetTop: 120, scale: 3 },
    { height: 800, offsetTop: 10, scale: 1.05 }]) {
    assert.deepEqual(medirTeclado(ALTO, vv, 0, 0), { kb: 0, regresar: false });
    assert.deepEqual(medirTeclado(ALTO, vv, 50, 0), { kb: 0, regresar: false });
  }
  // si el teclado ya estaba arriba al acercar, se queda como estaba hasta que sueltes el zoom
  assert.deepEqual(medirTeclado(ALTO, { height: 254, offsetTop: 90, scale: 2 }, 0, 336), { kb: 336, regresar: false });
});

test("conZoom: solo arriba de 1.01 (el iPhone a veces da 1.0000001)", () => {
  assert.equal(ZOOM_MIN, 1.01);
  for (const e of [1, 1.0000001, 1.01, 0.5, NaN, undefined, null]) assert.equal(conZoom(e), false, String(e));
  for (const e of [1.02, 1.5, 2, 5]) assert.equal(conZoom(e), true, String(e));
});

test("sin visualViewport (navegadores viejos) no cambia nada", () => {
  assert.deepEqual(medirTeclado(ALTO, null, 0, 0), { kb: 0, regresar: false });
  assert.deepEqual(medirTeclado(ALTO, undefined, 0, 120), { kb: 120, regresar: false });
});
