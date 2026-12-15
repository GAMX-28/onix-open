// Ayudantes de bytes para los Grupos del Walkie: base64 (estándar y para URL), texto UTF-8 y azar de WebCrypto.
// Sin dependencias: lo usan mls.js, almacen.js y voz.js, en el navegador y en las pruebas con node.

export const utf8 = (s) => new TextEncoder().encode(s);
export const deUtf8 = (b) => new TextDecoder("utf-8", { fatal: true }).decode(b);

export function b64(bytes) {
  let s = "";
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  return btoa(s);
}
export function deB64(texto) {
  if (typeof texto !== "string" || !/^[A-Za-z0-9+/]*={0,2}$/.test(texto)) throw new Error("base64 inválido");
  const s = atob(texto), b = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) b[i] = s.charCodeAt(i);
  return b;
}
export const b64url = (bytes) => b64(bytes).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
export function deB64url(texto) {
  if (typeof texto !== "string" || !/^[A-Za-z0-9_-]*$/.test(texto)) throw new Error("base64url inválido");
  const t = texto.replace(/-/g, "+").replace(/_/g, "/");
  return deB64(t + "=".repeat((4 - (t.length % 4)) % 4));
}

export const aleatorio = (n) => crypto.getRandomValues(new Uint8Array(n));

// comparar dos llaves o dos paquetes sin cortar en el primer byte distinto
export function iguales(a, b) {
  if (!(a instanceof Uint8Array) || !(b instanceof Uint8Array) || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a[i] ^ b[i];
  return d === 0;
}

// borrar de la memoria una llave que ya no se usa (lo que se pueda: JS no promete más)
export function borrarBytes(...listas) {
  for (const x of listas.flat()) if (x instanceof Uint8Array) x.fill(0);
}

export async function sha256(bytes) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
}
