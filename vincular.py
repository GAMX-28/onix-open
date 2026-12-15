"""Conecta esta compu con tu Ónix de la nube usando el código que te da la app del cel (Tus compus › Agregar compu).

    python vincular.py                         -> te pregunta la dirección y el código
    python vincular.py ana.onix.tu-dominio.com 482913

Guarda la dirección y el token en nube_conexion.json (junto a Ónix, solo tu usuario lo lee), baja tus ajustes que no
son de una compu (avisos, Pushover, tu nombre, la llave del Pin) a config.json y conecta Ónix con Claude de escritorio
y Claude Code. Ni el token ni las llaves se enseñan en pantalla.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nucleo import nube_segura as NS  # noqa: E402  (por http, solo por Tailscale: la respuesta trae tu token)

AQUI = Path(__file__).resolve().parent


def motivo_http(codigo, cuerpo):
    """Qué decirle a la persona cuando la nube contesta con error. Tu Ónix siempre manda su motivo en JSON; si no viene
    JSON es que algo de en medio (Cloudflare, un antivirus, el wifi del trabajo) frenó la conexión antes de llegar."""
    try:
        d = json.loads(cuerpo or b"")
        if isinstance(d, dict) and d.get("error"):
            return str(d["error"])
    except ValueError:
        pass
    if codigo in (403, 503):
        return (f"La conexión se frenó antes de llegar a tu Ónix (error {codigo}). Suele ser la protección de "
                "Cloudflare o un antivirus. Intenta en un momento o con otra red; si sigue, avísale a soporte.")
    return f"Tu Ónix contestó con error {codigo}. Intenta otra vez en un momento."


def _era_de_casa(ruta_conexion, config):
    """¿Esta compu era de la instalación de casa (la de Alex, su nube en el puerto 8780) antes de volver a vincularla?
    None si sus ajustes ya lo dicen ("nube_ssh"): entonces no se toca."""
    import urllib.parse as _up
    try:
        if "nube_ssh" in json.loads(config.read_text(encoding="utf-8")):
            return None
    except (OSError, ValueError):
        pass
    try:
        return _up.urlparse(str(json.loads(ruta_conexion.read_text(encoding="utf-8")).get("url") or "")).port == 8780
    except (OSError, ValueError, AttributeError):
        return False


def _recordar_de_casa(config):
    """Deja anotado en los ajustes que esta compu es de la instalación de casa. Antes eso se sabía solo por el puerto
    8780 de la dirección de la nube: al volver a vincular la Mac de Alex con Agregar › Mac la dirección quedó
    https://….onixpin.com (sin puerto) y la Mac pasó a contarse como cliente (programar con Sonnet y los límites del
    plan de cliente, 3 dic 2026)."""
    try:
        cfg = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {}
    except ValueError:
        return
    if not isinstance(cfg, dict) or "nube_ssh" in cfg:
        return
    cfg["nube_ssh"] = True
    tmp = config.with_name(config.name + ".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, config)
    try:
        if sys.platform != "win32":
            config.chmod(0o600)                        # trae llaves: solo tu usuario
    except OSError:
        pass


def vincular(direccion, codigo):
    direccion = direccion.strip().rstrip("/")
    if "://" not in direccion:
        direccion = "https://" + direccion
    from nucleo import compus as CO
    yo = CO.mi_compu()
    codigo = "".join(ch for ch in str(codigo or "") if ch.isdigit())
    # con su propio nombre (Onix), no el «Python-urllib» de siempre: Cloudflare le cierra la puerta a ese
    req = urllib.request.Request(direccion + "/vincular", data=json.dumps({"codigo": codigo, "compu_id": yo["id"]}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": NS.UA})
    try:
        with NS.abrir(req, timeout=20) as r:
            d = json.loads(r.read())
    except urllib.error.HTTPError as e:
        return False, motivo_http(e.code, e.read(64 * 1024))
    except (RuntimeError, NS.SalidaInsegura) as e:   # por http sin Tailscale: no se mandó nada
        return False, str(e)
    except Exception as e:
        return False, f"No pude llegar a {direccion} ({e.__class__.__name__}). Revisa la dirección y tu internet."
    if not d.get("ok") or not d.get("token"):
        return False, d.get("error") or "La nube no contestó bien"
    ruta = AQUI / "nube_conexion.json"
    from nucleo import rutas
    de_casa = _era_de_casa(ruta, rutas.CONFIG)         # antes de escribir la conexión nueva
    tmp = ruta.with_name(ruta.name + ".tmp")
    url = d.get("url") or direccion
    # la nube puede contestar su dirección https buena, pero nunca la de OTRO servidor: así una nube falsa no
    # te manda a conectarte con un tercero
    import urllib.parse as _up
    h_url = (_up.urlparse(url).hostname or "").lower()
    if h_url != (_up.urlparse(direccion).hostname or "").lower() and not (
            h_url.endswith(".onixpin.com") or h_url.endswith(".ts.net")):
        url = direccion
    tmp.write_text(json.dumps({"url": url, "token": d["token"]}), encoding="utf-8")
    os.replace(tmp, ruta)
    try:
        if sys.platform == "win32":                    # que solo tu usuario lo pueda leer
            import subprocess
            subprocess.run(["icacls", str(ruta), "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME', '')}:F"],
                           capture_output=True, timeout=20)
        else:
            ruta.chmod(0o600)
    except Exception:
        pass
    tomados = _guardar_ajustes(d)
    if de_casa:                                        # era la instalación de casa: lo sigue siendo con otra dirección
        _recordar_de_casa(rutas.CONFIG)
    try:
        sys.path.insert(0, str(AQUI))
        import instalar_mcp
        instalar_mcp.instalar()
    except Exception:
        pass
    extra = (" Ya trae tus ajustes: " + ", ".join(tomados) + ".") if tomados else ""
    return True, "Listo: esta compu ya está conectada con tu Ónix." + extra


_NOMBRES = {"pushover": "Pushover", "ntfy": "ntfy", "push_web": "avisos de la app", "canvas": "Canvas",
            "bland": "llamadas", "pin": "la llave del Pin", "nube": "tu nube", "usuario": "tu nombre",
            "modulos": "tus módulos", "voz": "la voz", "escuela": "tu escuela"}


def _guardar_ajustes(d):
    """Junta en config.json de esta compu tus ajustes compartidos (los que mandó tu nube). Copia de respaldo antes."""
    from nucleo import compus as CO
    from nucleo import rutas
    ajustes = d.get("ajustes") if isinstance(d.get("ajustes"), dict) else {}
    destino = rutas.CONFIG
    try:
        cfg = json.loads(destino.read_text(encoding="utf-8")) if destino.exists() else {}
    except ValueError:
        cfg = {}
    cambios = CO.aplicar_ajustes(cfg, ajustes)
    if not d.get("primera") and "segunda_compu" not in cfg:
        cfg["segunda_compu"] = True                    # ya hay otra compu: esta empieza de relevo (la app cambia el orden)
        cambios.append("segunda_compu")
    if not cambios:
        return []
    if destino.exists():
        import shutil
        import time
        shutil.copy2(destino, destino.with_name(f"config.json.antes_{time.strftime('%Y%m%d_%H%M%S')}"))
    tmp = destino.with_name(destino.name + ".tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, destino)
    try:
        if sys.platform != "win32":
            destino.chmod(0o600)                       # trae llaves: solo tu usuario
    except OSError:
        pass
    return [_NOMBRES[k] for k in cambios if k in _NOMBRES]


if __name__ == "__main__":
    args = sys.argv[1:]
    direccion = args[0] if args else input("La dirección de tu Ónix (la que abres en el cel): ")
    codigo = args[1] if len(args) > 1 else input("El código que te da la app (Ajustes > Agregar tu PC): ")
    ok, texto = vincular(direccion, codigo)
    print(texto)
    sys.exit(0 if ok else 1)
