"""Las claves de Ónix (tokens, contraseñas de app, enlaces privados) puestas desde la app del cel.

Van en un solo sentido: el cel las MANDA y Ónix las guarda, pero nunca regresan al cel; la app solo sabe si ya hay
una puesta. Se guardan donde mismo que desde la ventana de Ajustes de la PC (config.json, o el Administrador de
credenciales de Windows; en la Mac, el Llavero; en la nube, un archivo que solo tu usuario puede leer).

No están aquí a propósito: el token del Pin, la clave del panel y la del VNC (se quedan como están), y nada de
tarjetas (Ónix nunca guarda tarjetas).
"""
import json
import logging
import os
import re
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger("onix")

#  clave de la app: (dónde en la config, subclave, cómo se ve, validar, pide reiniciar)
CLAVES = {
    "pushover_usuario": ("pushover", "usuario", "User Key de Pushover", r"^[A-Za-z0-9]{20,40}$", False),
    "pushover_token": ("pushover", "token", "API Token de Pushover", r"^[A-Za-z0-9]{20,40}$", False),
    "spotify_client_id": ("spotify", "client_id", "Client ID de Spotify", r"^[A-Za-z0-9]{20,40}$", False),
    "calendario_ical": ("calendario", "ical", "Enlace iCal de tu calendario", r"^(https?|webcal)://\S{10,}$", False),
    "canvas_ical": ("canvas", "ical", "Enlace del calendario de Canvas", r"^(https?|webcal)://\S{10,}$", False),
    "api_key": ("api_key", None, "El token de tu Claude (empieza con sk-ant-)", r"^sk-ant-[A-Za-z0-9_-]{20,}$", True),
    "gmail_correo": ("gmail", "correo", "Tu Gmail", r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", False),
    "gmail_clave": (None, None, "Contraseña de app de Gmail", r"^[a-z]{16}$", False),
    "hf_token": (None, None, "Token de Hugging Face", r"^hf_[A-Za-z0-9]{20,}$", False),
    "bland_clave": ("bland", "clave", "Clave de llamadas (Bland)", r"^\S{20,200}$", False),
    "azure_voz_clave": ("azure_voz", "clave", "Clave de Azure Speech", r"^[A-Za-z0-9]{32,100}$", False),
    "azure_voz_region": ("azure_voz", "region", "Región de Azure Speech", r"^[A-Za-z0-9 ]{4,30}$", False),
}
_EN_LA_NUBE = bool(os.environ.get("ONIX_NUBE")) or sys.platform != "win32"
GMAIL_NUBE = Path.home() / ".onix" / "gmail_clave"            # en Linux no hay Administrador de credenciales
PENDIENTES = Path.home() / ".onix" / "pendientes_pc.json"      # lo que cambiaste con tu PC apagada
_candado = threading.RLock()


def estado(cfg):
    """Para la app: qué claves hay puestas (True/False) y el correo (no es secreto). Nunca los valores."""
    out = {}
    for k, (raiz, sub, *_r) in CLAVES.items():
        try:
            if k == "gmail_clave":
                from . import google as G
                out[k] = bool(G.leer_contrasena())
            elif k == "hf_token":
                from . import hablantes as HB
                out[k] = bool(HB.leer_token())
            elif sub is None:
                out[k] = bool(str(cfg.get(raiz) or "").strip())
            else:
                out[k] = bool(str((cfg.get(raiz) or {}).get(sub) or "").strip())
        except Exception:
            out[k] = False
    out["gmail_correo_valor"] = str((cfg.get("gmail") or {}).get("correo") or "")
    out["azure_voz_region_valor"] = str((cfg.get("azure_voz") or {}).get("region") or "")
    return out


def _borrar_credencial(objetivo, archivo):
    """Quita una contraseña guardada (Administrador de credenciales en Windows, archivo en la nube)."""
    if sys.platform != "win32":
        if sys.platform == "darwin":
            from . import llavero as LL
            LL.borrar(objetivo)
        try:
            archivo.unlink()
        except OSError:
            pass
        return
    try:
        import win32cred
        win32cred.CredDelete(objetivo, win32cred.CRED_TYPE_GENERIC, 0)
    except Exception:
        pass


def poner(cerebro, clave, valor, reauth=False, revisada=False):
    """Guarda una clave. Regresa {"ok", "aviso"}. Nunca escribe el valor en el log.
    reauth: volviste a escribir la clave de tu app (lo revisa el servidor de la nube, nunca la app).
    revisada: ya la revisó quien la manda (tu nube): no se le vuelve a preguntar a Pushover."""
    if clave not in CLAVES:
        return {"ok": False, "error": "Esa clave no se puede poner desde el cel"}
    raiz, sub, nombre, patron, reinicio = CLAVES[clave]
    valor = str(valor or "").strip()
    if clave == "gmail_clave":
        valor = re.sub(r"\s+", "", valor).lower()
    elif clave == "api_key":                   # copiado de PowerShell a veces trae saltos de línea a la mitad
        valor = re.sub(r"\s+", "", valor)
    borrar = valor == ""
    if not borrar and not re.match(patron, valor):
        return {"ok": False, "error": f"Eso no parece {nombre.lower()}, revísalo"}
    cfg = getattr(cerebro, "cfg", None)
    if cfg is None:
        return {"ok": False, "error": "Ónix no está listo"}
    aviso_pushover = ""
    if clave in PUSHOVER and not borrar and not revisada:
        # con las dos llaves puestas, se le pregunta a Pushover si las acepta: pegar mal una (un espacio, la de otra
        # app) era alarma que nunca sonaba sin que nadie te dijera nada.
        otra = PUSHOVER[1 - PUSHOVER.index(clave)]
        par = {clave: valor, otra: str((cfg.get("pushover") or {}).get(CLAVES[otra][1]) or "").strip()}
        if par[otra]:
            from . import celular as CEL
            ok, por_que = CEL.validar_pushover(par["pushover_usuario"], par["pushover_token"])
            if ok is False:
                return {"ok": False, "error": por_que}
            if ok is None:
                aviso_pushover = " (no pude revisarla con Pushover: toca «Probar alarma» para confirmar)"
            if ok:
                aviso_pushover = ". Pushover la aceptó: te mandé un aviso de prueba"
    with _candado:
        if clave == "gmail_clave":
            correo = str((cfg.get("gmail") or {}).get("correo") or "")
            from . import google as G
            if borrar:
                _borrar_credencial(G.CREDENCIAL, GMAIL_NUBE)
            else:
                G.guardar_contrasena(correo, valor)          # en Windows al Administrador de credenciales, en Linux a un archivo
        elif clave == "hf_token":
            from . import hablantes as HB
            if borrar:
                _borrar_credencial(HB.CREDENCIAL, HB.ARCHIVO_TOKEN)
            else:
                HB.guardar_token(valor)
        else:
            if sub is None:
                nuevo = valor
            else:
                nuevo = dict(cfg.get(raiz) or {})
                if borrar:
                    nuevo.pop(sub, None)
                else:
                    nuevo[sub] = valor
            if hasattr(cerebro, "_guardar_config"):
                cerebro._guardar_config(raiz, nuevo)
            else:
                cfg[raiz] = nuevo
            try:
                if hasattr(cerebro, "cambio_ajuste"):
                    cerebro.cambio_ajuste(raiz, nuevo)
            except Exception as e:
                log.debug("cambio_ajuste %s: %s", raiz, e.__class__.__name__)
    log.info("Clave puesta desde el cel: %s%s", nombre, " (borrada)" if borrar else "")
    if clave in ("api_key", "gmail_clave"):
        try:                                         # que te enteres en tu chat de siempre si alguien la cambió
            tg = getattr(cerebro, "cel", None)
            if tg:
                tg.mandar(f"Aviso: se cambió «{nombre}» desde la app de Ónix. Si no fuiste tú, cambia la clave del "
                          "panel y revisa tus ajustes.")
        except Exception:
            pass
    if aviso_pushover.startswith(". Pushover la aceptó"):
        from . import celular as CEL
        threading.Thread(target=CEL.aviso_pushover, args=(cfg, "Ónix", "Listo, Pushover quedó conectado. Para que las "
                         "alarmas suenen aunque tu cel esté en silencio, prende Critical Alerts en la app de Pushover."),
                         daemon=True).start()
    return {"ok": True, "aviso": ("Guardada. Se aplica cuando se reinicie Ónix" if reinicio else "Guardada") + aviso_pushover}


# ------------------------------------------------------------------ Pushover: igual en la PC, la Mac y la nube
PUSHOVER = ("pushover_usuario", "pushover_token")
# Lo que solo hace sonar TU cel: se pone sin preguntarte (antes la PC de un cliente esperaba un «sí» que nadie
# contestaba y sus alarmas nunca llegaban a Pushover). Lo demás (tu Claude, tu Gmail) sí pregunta.
SIN_PREGUNTAR = set(PUSHOVER)
_SUBIDO = Path.home() / ".onix" / "pushover_en_la_nube"


def subir_pushover(cfg, forzar=False):
    """En tu PC o tu Mac: si pegaste las llaves de Pushover en la ventana de Ajustes (no en la app), también van a tu
    nube, para que la alarma suene en Pushover aunque la toque la nube o tu otra compu con esta apagada. Solo se
    manda si cambiaron. True si se mandaron."""
    if os.environ.get("ONIX_NUBE"):
        return False
    import hashlib
    p = cfg.get("pushover") or {}
    usuario, token = str(p.get("usuario") or "").strip(), str(p.get("token") or "").strip()
    if not usuario or not token:
        return False
    huella = hashlib.sha256(f"{usuario}:{token}".encode()).hexdigest()[:20]
    try:
        if not forzar and _SUBIDO.read_text(encoding="utf-8").strip() == huella:
            return False
    except OSError:
        pass
    from . import eventos as EV
    url, tok = EV.destino()
    if not url or not tok:
        return False
    try:
        r = EV._post(url, tok, "/api/clave_pc", {"claves": {"pushover_usuario": usuario, "pushover_token": token}},
                     espera=20)
    except Exception as e:
        log.info("Pushover a la nube: no salió (%s)", e.__class__.__name__)
        return False
    if isinstance(r, dict) and r.get("ok") is False:
        log.info("Pushover a la nube: %s", r.get("error") or "no la aceptó")
        return False
    try:
        _SUBIDO.parent.mkdir(parents=True, exist_ok=True)
        _SUBIDO.write_text(huella, encoding="utf-8")
    except OSError:
        pass
    log.info("Pushover: tus llaves ya están también en tu nube")
    return True


# ------------------------------------------------------------------ con tu PC apagada
def encolar(tipo, datos):
    """En la nube: un cambio (ajuste o clave) que tu PC tiene que recibir cuando prenda. El archivo solo lo puede
    leer tu usuario y se borra en cuanto la PC lo toma."""
    with _candado:
        try:
            cola = json.loads(PENDIENTES.read_text(encoding="utf-8"))
        except Exception:
            cola = []
        cola.append({"tipo": tipo, "datos": datos, "t": time.time()})
        PENDIENTES.parent.mkdir(parents=True, exist_ok=True)
        tmp = PENDIENTES.with_name(PENDIENTES.name + ".tmp")
        tmp.write_text(json.dumps(cola[-200:], ensure_ascii=False), encoding="utf-8")
        try:
            tmp.chmod(0o600)
        except OSError:
            pass
        os.replace(tmp, PENDIENTES)


REINTENTAR = 3600                                  # si no contestaste el permiso, te lo vuelve a preguntar en 1 h
CADUCA = 7 * 86400                                 # y después de una semana sin contestar, se olvida


def aplicar(cerebro, cola, quedan=None):
    """En la PC: aplica en orden lo que cambiaste desde el cel mientras estaba apagada. Lo que pedía permiso y no
    contestaste (no que dijiste que no) se queda en `quedan` para volver a preguntarte."""
    from . import ajustes_cel as AC
    n = 0
    for x in cola or []:
        if quedan is not None and x.get("despues", 0) > time.time():
            quedan.append(x)
            continue
        try:
            if x.get("tipo") == "ajustes":
                AC.guardar(cerebro, x.get("datos") or {})
            elif x.get("tipo") == "clave":
                d = x.get("datos") or {}
                nombre = CLAVES.get(d.get("clave", ""), (0, 0, d.get("clave", "")))[2]
                ok = True if d.get("clave") in SIN_PREGUNTAR else \
                    _confirmar(cerebro, f"Poner «{nombre}» que cambiaste desde la app de Ónix")
                if not ok:
                    _guardar_para_luego(x, ok, quedan)
                    continue
                poner(cerebro, d.get("clave", ""), d.get("valor", ""), reauth=d.get("_reauth") is True, revisada=True)
            elif x.get("tipo") == "actualizar":            # le diste Actualizar en la app
                f = getattr(cerebro, "actualizar_desde_app", None)
                if f:
                    threading.Thread(target=f, daemon=True).start()
            elif x.get("tipo") == "firma":
                ok = _confirmar(cerebro, "Cambiar tu firma por la que pusiste desde el cel con tu PC apagada")
                if not ok:
                    _guardar_para_luego(x, ok, quedan)
                    continue
                import base64
                from . import firmar as FI
                d = x.get("datos") or {}
                if d.get("borrar"):
                    FI.borrar_firma()
                elif d.get("png"):
                    FI.guardar_firma(base64.b64decode(str(d["png"]).split(",", 1)[-1]))
            n += 1
        except Exception as e:
            log.warning("Cambio del cel que esperaba a la PC: %s", e.__class__.__name__)
    if n:
        log.info("Apliqué %d cambio(s) que hiciste desde el cel con la PC apagada", n)
    return n


def _confirmar(cerebro, desc):
    """Claves y firma que vienen de la nube no se aplican solas: te pregunta (isla o app).
    True: dijiste que sí. False: dijiste que no. None: no contestaste."""
    pedir = getattr(cerebro, "pedir_permiso", None)
    if not pedir:
        return None
    try:
        if pedir(desc, "cel"):
            return True
    except Exception:
        return None
    return False if getattr(cerebro, "permiso_contestado", True) else None


def _guardar_para_luego(x, respuesta, quedan):
    if respuesta is False or quedan is None:             # dijiste que no: se descarta
        return
    if time.time() - float(x.get("t") or time.time()) > CADUCA:
        log.info("Un cambio del cel lleva una semana sin que contestes el permiso; ya no lo pregunto")
        return
    quedan.append({**x, "despues": time.time() + REINTENTAR})


LOCAL = Path.home() / ".onix" / "pendientes_de_la_nube.json"


def aplicar_local(cerebro):
    """La PC trae la cola de la nube a LOCAL (nube_grabaciones, por ssh); aquí se aplica y se borra."""
    with _candado:
        if not LOCAL.exists():
            return 0
        try:
            cola = json.loads(LOCAL.read_text(encoding="utf-8"))
        except Exception:
            cola = []
        try:
            LOCAL.unlink()
        except OSError:
            pass
    quedan = []
    n = aplicar(cerebro, cola, quedan)
    if quedan:                                           # lo que no contestaste: de vuelta a la cola (antes que lo nuevo)
        with _candado:
            try:
                nuevos = json.loads(LOCAL.read_text(encoding="utf-8")) if LOCAL.exists() else []
            except Exception:
                nuevos = []
            LOCAL.parent.mkdir(parents=True, exist_ok=True)
            tmp = LOCAL.with_name(LOCAL.name + ".tmp")
            tmp.write_text(json.dumps(quedan + nuevos, ensure_ascii=False), encoding="utf-8")
            try:
                tmp.chmod(0o600)
            except OSError:
                pass
            os.replace(tmp, LOCAL)
    return n


# ------------------------------------------------------------------ PC de cliente: su nube por HTTP (sin SSH)
def exportar(cfg):
    """En la nube: los valores de las claves que pusiste en la app, para pasárselos a TU PC cuando la conectas (solo
    por /api/foto_pc, con el token de tu PC). Nunca van a la app ni al log."""
    out = {}
    for k, (raiz, sub, *_r) in CLAVES.items():
        try:
            if k == "gmail_clave":
                from . import google as G
                v = G.leer_contrasena()
            elif k == "hf_token":
                from . import hablantes as HB
                v = HB.leer_token()
            elif sub is None:
                v = cfg.get(raiz)
            else:
                v = (cfg.get(raiz) or {}).get(sub)
            v = str(v or "").strip()
            if v:
                out[k] = v
        except Exception:
            pass
    return out


FOTO = Path.home() / ".onix" / "foto_de_la_nube.json"
_dicho = ""                                                 # lo último que se avisó en el log (para no repetirlo)     # cuándo se trajo lo de la nube la primera vez
_REINICIO = {k for k, x in CLAVES.items() if x[4]}


def traer_http(cerebro):
    """En una PC de cliente (sin SSH): la primera vez trae todo lo que ya pusiste en la app (ajustes y cuentas) y
    después, cada vuelta, lo que cambies en la app (que la nube guardó porque no le llega a tu PC: con Tailscale
    compartido la nube no puede abrirle a tu PC, la PC es la que pregunta). Regresa cuántos cambios aplicó."""
    from . import eventos as EV
    global _dicho
    if os.environ.get("ONIX_NUBE") or sys.platform != "win32" or EV.nube_por_ssh():
        return 0
    if (getattr(cerebro, "cfg", None) or {}).get("segunda_compu"):   # tu otra compu: los cambios de la app son para
        return 0                                                      # tu PC principal, no se los come esta
    url, token = EV.destino()
    if not url or not token:
        if _dicho != "sin":
            _dicho = "sin"
            log.info("Cuentas de la nube: esta PC no tiene dirección o token de su nube (¿se conectó con el código?)")
        return 0
    n = 0
    if not FOTO.exists():
        foto = EV.pedir("/api/foto_pc", espera=30)
        if not isinstance(foto, dict) or foto.get("error"):
            if _dicho != "fallo":
                _dicho = "fallo"
                log.info("Cuentas de la nube: no me las pudo dar (%s)", (foto or {}).get("error") if isinstance(foto, dict) else "sin respuesta")
        else:
            n += _aplicar_foto(cerebro, foto)
            FOTO.parent.mkdir(parents=True, exist_ok=True)
            FOTO.write_text(json.dumps({"t": time.time(), "url": url}), encoding="utf-8")
    cola = EV.pedir("/api/pendientes_pc", espera=20)
    if isinstance(cola, list) and cola:
        with _candado:
            try:
                antes = json.loads(LOCAL.read_text(encoding="utf-8")) if LOCAL.exists() else []
            except Exception:
                antes = []
            LOCAL.parent.mkdir(parents=True, exist_ok=True)
            tmp = LOCAL.with_name(LOCAL.name + ".tmp")
            tmp.write_text(json.dumps(antes + cola, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, LOCAL)
        log.info("Traje %d cambio(s) de la app desde tu nube", len(cola))
        n += aplicar_local(cerebro)
    return n


# ------------------------------------------------------------------ tu segunda compu (la Mac): lo de la app, de la nube
# La nube siempre tiene lo último que pusiste en la app (se aplica ahí aunque tu PC esté prendida). La Mac le pide esa
# foto cada 5 min y se pone igual: ajustes y claves solos, y de las claves te avisa en la app qué puso.
# Todo lo de la app, menos lo que es de cada máquina. Lo que podría llegarte doble (alarmas, avisos de Canvas, recados,
# resúmenes) lo apartan la PC y la Mac en la nube al momento de mandarlo: sale de la primera que lo toma.
MAC_NO_TRAE = {"notif_win", "walkie_pc_silencio", "pin_nube", "pin_actualizar_solo", "bienvenida_hecha"}
_seg = {"no": {}, "dicho": "", "ult": ""}


def _huella(v):
    import hashlib
    return hashlib.sha256(str(v).encode("utf-8")).hexdigest()[:16]


def traer_segunda(cerebro):
    """En la Mac (segunda compu): trae de tu nube lo que cambiaste en la app. Regresa cuántos cambios aplicó."""
    from . import ajustes_cel as AC
    from . import eventos as EV
    cfg = getattr(cerebro, "cfg", None) or {}
    if os.environ.get("ONIX_NUBE") or not cfg.get("segunda_compu", sys.platform == "darwin"):
        return 0
    foto = EV.pedir("/api/foto_pc", espera=30)
    if not isinstance(foto, dict) or foto.get("error"):
        motivo = (foto or {}).get("error") if isinstance(foto, dict) else "sin respuesta"
        if _seg["dicho"] != str(motivo):
            _seg["dicho"] = str(motivo)
            log.info("Mac: no pude traer lo de la app desde tu nube (%s)", motivo)
        return 0
    _seg["dicho"] = ""
    n = 0
    mias = AC.leer(cerebro)
    t_nube = foto.get("tiempos") if isinstance(foto.get("tiempos"), dict) else None
    t_mios = AC.tiempos()

    def mas_nuevo_en_nube(k):
        if t_nube is None:                            # una nube vieja sin tiempos: como antes
            return True
        try:
            return float(t_nube.get(k) or 0) >= t_mios.get(k, 0)
        except (TypeError, ValueError):
            return False
    cambios = {k: v for k, v in (foto.get("ajustes") or {}).items()
               if k in AC.CLAVES and k not in MAC_NO_TRAE and mias.get(k) != v and mas_nuevo_en_nube(k)}
    # lo que cambiaste en esta Mac (su ventana, la isla o por voz) y es más nuevo que lo de la nube: se le pasa a la
    # nube, así ninguna de las dos se lo regresa a la otra al valor viejo
    if t_nube is not None:
        subir = {k: mias[k] for k in mias if k in AC.CLAVES and k not in MAC_NO_TRAE and k in t_mios
                 and t_mios[k] > float(t_nube.get(k) or 0) and (foto.get("ajustes") or {}).get(k) != mias[k]}
        if subir:
            try:
                url, tok = EV.destino()
                if url and tok:
                    EV._post(url, tok, "/api/ajustes_pc", {"ajustes": subir, "tiempos": {k: t_mios[k] for k in subir}},
                             espera=15)
                    log.info("Mac: le pasé a tu nube %d ajuste(s): %s", len(subir), ", ".join(sorted(subir))[:200])
            except Exception as e:
                log.info("Mac: no pude pasarle a tu nube tus ajustes (%s)", e.__class__.__name__)
    firma = _huella(sorted(cambios.items(), key=lambda x: x[0])) if cambios else ""
    if cambios and firma != _seg["ult"]:             # lo mismo que no pegó la vez pasada no se reintenta cada 5 min
        _seg["ult"] = firma
        try:
            AC.guardar(cerebro, dict(list(cambios.items())[:30]))
            for k in cambios:                         # con la hora de la nube, no la de ahora
                if t_nube is not None and t_nube.get(k):
                    AC.marcar([k], t=float(t_nube[k]))
            n += len(cambios)
            log.info("Mac: traje de la app %d ajuste(s): %s", len(cambios), ", ".join(sorted(cambios))[:200])
        except Exception as e:
            log.warning("Mac, ajustes de la nube: %s", e)
    ahora, tengo = time.time(), exportar(cfg)
    nuevas = {k: v for k, v in (foto.get("claves") or {}).items()
              if k in CLAVES and v and tengo.get(k) != v}
    if nuevas:
        # Sin «¿las pongo?»: vienen de TU nube, con tu llave y por Tailscale; se ponen y te avisa, para que si no
        # fuiste tú te enteres.
        reiniciar, puestas = False, []
        for k, v in nuevas.items():
            try:
                if poner(cerebro, k, v, reauth=True, revisada=True).get("ok") is not False:
                    n += 1
                    puestas.append(CLAVES[k][2])
                    reiniciar = reiniciar or k in _REINICIO
            except Exception as e:
                log.warning("Mac, clave de la nube (%s): %s", CLAVES[k][2], e.__class__.__name__)
        if puestas:
            log.info("Mac: traje de la app %d cuenta(s)", len(puestas))
            tg = getattr(cerebro, "cel", None)
            try:
                if tg and getattr(tg, "mi_chat", None):
                    tg.mandar("Puse en tu Mac lo que pusiste en la app: " + ", ".join(puestas) +
                              ". Si no fuiste tú, cambia la clave del panel.")
            except Exception:
                pass
            if reiniciar and hasattr(cerebro, "reiniciar_app"):
                threading.Timer(8, cerebro.reiniciar_app).start()
    return n


def _aplicar_foto(cerebro, foto):
    """Lo que ya tenías en la app, de una vez y sin preguntar (acabas de conectar tu PC con tu código)."""
    from . import ajustes_cel as AC
    n, reiniciar = 0, False
    ajustes = {k: v for k, v in (foto.get("ajustes") or {}).items() if k in AC.CLAVES}
    llaves = list(ajustes)
    for i in range(0, len(llaves), 30):                    # guardar() acepta hasta 40 de un jalón
        try:
            AC.guardar(cerebro, {k: ajustes[k] for k in llaves[i:i + 30]})
            n += 1
        except Exception as e:
            log.warning("Ajustes de la nube: %s", e)
    for k, v in (foto.get("claves") or {}).items():
        if k not in CLAVES:
            continue
        try:
            r = poner(cerebro, k, v, reauth=True, revisada=True)
            if r.get("ok") is not False:
                n += 1
                reiniciar = reiniciar or k in _REINICIO
        except Exception as e:
            log.warning("Clave de la nube (%s): %s", CLAVES[k][2], e.__class__.__name__)
    log.info("Traje de tu nube lo que ya tenías en la app: %d ajuste(s) y %d cuenta(s)", len(ajustes), len(foto.get("claves") or {}))
    if reiniciar and hasattr(cerebro, "reiniciar_app"):    # tu Claude y tus cuentas se conectan al reiniciar
        def luego():
            time.sleep(8)
            try:
                cerebro.reiniciar_app()
            except Exception as e:
                log.warning("Reiniciar tras traer la nube: %s", e)
        threading.Thread(target=luego, daemon=True).start()
    return n


# ------------------------------------------------------------------ el portal de GAMZ (clientes)
def _portal():
    """Lo del portal que dejó clientes.py en nube/nube.json: (url, slug, secreto) o None si esta Ónix no tiene portal."""
    try:
        from . import rutas
        d = json.loads((rutas.DATOS / "nube" / "nube.json").read_text(encoding="utf-8"))
        if d.get("portal_url") and d.get("slug") and d.get("portal_secreto"):
            return d["portal_url"].rstrip("/"), d["slug"], d["portal_secreto"]
    except Exception:
        pass
    return None


def token_relevo():
    """El token con el que esta Ónix se presenta con el portal (relay:<slug>:<firma>), o ""."""
    import hmac
    p = _portal()
    if not p:
        return ""
    url, slug, secreto = p
    return f"relay:{slug}:" + hmac.new(secreto.encode(), f"tg-token|{slug}".encode(), "sha256").hexdigest()[:32]


# ------------------------------------------------------------------ Google y Spotify de un toque (por el portal)
_cx_tokens = {}            # red -> (access_token o None, vence)
_cx_estado = {"t": 0.0, "v": None}


def _portal_get(ruta, espera=10):
    import urllib.parse
    import urllib.request
    p = _portal()
    if not p:
        return None
    sep = "&" if "?" in ruta else "?"
    with urllib.request.urlopen(p[0] + ruta + sep + "token=" + urllib.parse.quote(token_relevo()), timeout=espera) as r:
        return json.loads(r.read() or b"{}")


def conexion_url(red):
    """El link firmado para el botón «Conectar Google/Spotify» de la app (vale 30 min). None sin portal."""
    import hmac
    import urllib.parse
    p = _portal()
    if not p:
        return None
    url, slug, secreto = p
    t = str(int(time.time()))
    f = hmac.new(secreto.encode(), f"conectar|{red}|{slug}|{t}".encode(), "sha256").hexdigest()[:32]
    return f"{url}/conectar/{red}?" + urllib.parse.urlencode({"slug": slug, "t": t, "f": f})


def conexion_estado(fresco=False):
    """{google: {disponible, conectado, cuenta}, spotify: {...}} o None si esta Ónix no tiene portal."""
    if not _portal():
        return None
    if not fresco and time.time() - _cx_estado["t"] < 15:
        return _cx_estado["v"]
    try:
        v = _portal_get("/api/conexion/estado", 6)
    except Exception as e:
        log.debug("Conexiones (portal): %s", e)
        v = _cx_estado["v"]
    _cx_estado.update(t=time.time(), v=v)
    return v


def conexion_token(red):
    """Token corto de Google o Spotify para leer en nombre del cliente (lo da el portal). None si no conectó."""
    if not _portal():
        return None
    tok, vence = _cx_tokens.get(red, (None, 0))
    if time.time() < vence - 90:
        return tok
    try:
        d = _portal_get("/api/conexion/token?red=" + red, 15) or {}
        tok = d.get("access_token") if d.get("conectado") else None
        vence = float(d.get("vence") or 0) if tok else time.time() + 120      # sin conectar: se vuelve a ver en 2 min
    except Exception as e:
        log.info("Token de %s (portal): %s", red, e)
        return tok if time.time() < vence else None
    _cx_tokens[red] = (tok, vence)
    return tok


def conexion_quitar(red):
    _cx_tokens.pop(red, None)
    _cx_estado.update(t=0.0)
    return _portal_get("/api/conexion/quitar?red=" + red, 15)

