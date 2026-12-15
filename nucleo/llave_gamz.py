"""La llave de la API de Alex para sus clientes (los que invitó a Ónix).

Todo lo que piensa la Ónix de un cliente (su nube y sus compus) va con la API de Alex, para ver el uso real de cada
quien. Nunca con la cuenta de Claude Code del cliente ni con una API key que él ponga: si inicia sesión en Claude
Code es solo para ver su uso en la isla.

- En la nube del cliente: la llave viene en su secretos.env como ONIX_LLAVE_GAMZ (clientes.py la pone).
- En la compu del cliente: se la pide a su nube con el token de la compu (/api/llave_gamz) y solo vive en memoria,
  nunca en un archivo.
"""
import os

VAR = "ONIX_LLAVE_GAMZ"
version = 0            # sube cada vez que la llave cambia: Jarvis se reconecta con el entorno nuevo


def llave():
    return (os.environ.get(VAR) or "").strip()


def poner(valor):
    """La compu de un cliente recibió la llave de su nube: desde aquí todo Claude (este proceso y sus subprocesos)
    va con ella. Con "" (ya no es cliente o se la quitaron) deja de usarla."""
    global version
    valor = (valor or "").strip()
    antes = os.environ.get(VAR, "")
    if valor and valor.startswith("sk-ant-") and not valor.startswith("sk-ant-oat"):
        os.environ[VAR] = valor
        os.environ["ANTHROPIC_API_KEY"] = valor
    elif not valor and antes:
        if os.environ.get("ANTHROPIC_API_KEY") == antes:
            os.environ.pop("ANTHROPIC_API_KEY", None)
        os.environ.pop(VAR, None)
    if os.environ.get(VAR, "") != antes:
        version += 1


def entorno(env):
    """Aplica la llave de Alex a un entorno de Claude (Agent SDK o el CLI). True si la aplicó: ahí manda la llave,
    sin el token del plan del cliente aunque lo tenga."""
    k = llave()
    if not k:
        return False
    env["ANTHROPIC_API_KEY"] = k
    env["CLAUDE_CODE_OAUTH_TOKEN"] = ""
    return True


def es_cliente():
    """¿Esta Ónix es la de un cliente de GAMZ? En la nube, el usuario onix-<nombre>; en una compu, la que habla con su
    nube solo por token (sin la llave SSH de Alex) o la que ya tiene la llave de GAMZ puesta."""
    if llave():
        return True
    if os.environ.get("ONIX_MULTIUSUARIO") != "1":     # en tu propia Ónix nadie es «cliente»: solo si hosteas a otros
        return False
    if os.environ.get("ONIX_NUBE"):
        try:
            import getpass
            return getpass.getuser().startswith("onix-")
        except Exception:
            return False
    try:
        from nucleo import eventos as EV, rutas
        return (rutas.DATOS / "nube_conexion.json").exists() and not EV.nube_por_ssh()
    except Exception:
        return False
