"""Los tokens de Google y Spotify de cada cliente, cifrados en la base del portal (sobre / «envelope»).

- Llave maestra: secretos/llave_maestra (32 bytes al azar, permisos 600, fuera de la carpeta de datos). Si alguien se
  lleva cuentas.db sin esa llave, los tokens no le sirven.
- Llave por cliente: 32 bytes al azar por cada «dueño» de tokens (el slug de su Ónix, o «cuenta:<id>» para el token
  con el que entró). Se guarda envuelta (cifrada) con la maestra en la tabla llaves_cliente. Al dar de baja a un
  cliente se borra su llave: aunque quedara un respaldo viejo de la base, sus tokens ya no se pueden abrir.
- AES-256-GCM con datos asociados «dueño|red»: un token copiado a otra fila u otro cliente no se descifra.
- Formato guardado: «v1:» + base64(nonce de 12 bytes + cifrado). Lo que no empieza con «v1:» es de antes (texto
  claro) y se cifra solo al arrancar (migrar).
Nunca se escribe un token en el log.
"""
import base64
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PREFIJO = "v1:"


def _maestra(secretos):
    ruta = secretos / "llave_maestra"
    try:
        llave = ruta.read_bytes()
    except FileNotFoundError:
        secretos.mkdir(parents=True, exist_ok=True)
        llave = secrets.token_bytes(32)
        try:
            with os.fdopen(os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(llave)
        except FileExistsError:                       # otro hilo la hizo al mismo tiempo
            llave = ruta.read_bytes()
    if len(llave) != 32:
        raise RuntimeError("La llave maestra no mide 32 bytes")
    return llave


def preparar(c):
    c.execute("CREATE TABLE IF NOT EXISTS llaves_cliente (dueno TEXT PRIMARY KEY, envuelta TEXT NOT NULL)")


def _llave_de(c, secretos, dueno, crear=True):
    m = AESGCM(_maestra(secretos))
    fila = c.execute("SELECT envuelta FROM llaves_cliente WHERE dueno = ?", (dueno,)).fetchone()
    if fila:
        crudo = base64.b64decode(fila[0])
        return m.decrypt(crudo[:12], crudo[12:], ("llave|" + dueno).encode())
    if not crear:
        return None
    llave, n = secrets.token_bytes(32), secrets.token_bytes(12)
    c.execute("INSERT INTO llaves_cliente VALUES (?, ?)",
              (dueno, base64.b64encode(n + m.encrypt(n, llave, ("llave|" + dueno).encode())).decode()))
    return llave


def cifrar(c, secretos, dueno, red, texto):
    if not texto:
        return texto
    if str(texto).startswith(PREFIJO):
        return texto
    llave = _llave_de(c, secretos, dueno)
    n = secrets.token_bytes(12)
    return PREFIJO + base64.b64encode(n + AESGCM(llave).encrypt(n, str(texto).encode(), f"{dueno}|{red}".encode())).decode()


def descifrar(c, secretos, dueno, red, valor):
    """El token en claro (solo en memoria), o None si no se puede (llave borrada, fila movida, basura)."""
    if not valor:
        return valor
    if not str(valor).startswith(PREFIJO):
        return valor                                   # de antes de cifrar (se migra al arrancar)
    try:
        llave = _llave_de(c, secretos, dueno, crear=False)
        if llave is None:
            return None
        crudo = base64.b64decode(str(valor)[len(PREFIJO):])
        return AESGCM(llave).decrypt(crudo[:12], crudo[12:], f"{dueno}|{red}".encode()).decode()
    except Exception:
        return None


def olvidar(c, dueno):
    """Baja del cliente: sin su llave, nada suyo se vuelve a abrir (ni de un respaldo viejo)."""
    c.execute("DELETE FROM llaves_cliente WHERE dueno = ?", (dueno,))
