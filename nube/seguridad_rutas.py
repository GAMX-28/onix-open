"""Las rutas de seguridad de la app de cada Ónix (servidor.py las llama): Tus sesiones, «No fui yo», confirmar que
eres tú (Face ID o contraseña), llaves de acceso a través del portal, Actividad y las acciones que reporta tu compu.
La lógica (sesiones, actividad, portal) vive en seguridad_app.py."""
import json
import time
import urllib.request

import seguridad_app as SA


def _slug(S):
    return S.CFG.get("slug") or ""


def _es_dueno(S):
    return bool(S.CFG.get("entrar_con_clave") or S.CFG.get("dueno_correos"))


def pedir_reauth(h):
    """Respuesta estándar: la app enseña «Confirma que eres tú» (Face ID o contraseña) y vuelve a intentar."""
    h._json({"ok": False, "reauth": True, "error": "Confirma que eres tú (Face ID o tu contraseña)."}, 403)


def reauth_ok(h):
    return SA.reauth_ok(getattr(h, "_sesion", None))


def atender_publico(h, S, ruta, metodo):
    """Sin sesión: entrar con Face ID desde la pantalla de entrada de esta Ónix y el archivo de Apple. True si contestó."""
    if metodo == "GET" and ruta == "/.well-known/apple-app-site-association":
        portal = (S.CFG.get("portal_url") or "").rstrip("/")
        try:
            with urllib.request.urlopen(portal + ruta, timeout=10) as r:
                datos = r.read(4096)
            json.loads(datos)
        except Exception:
            h._json({"error": "no hay"}, 404)
            return True
        h.send_response(200)
        h.send_header("Content-Type", "application/json")
        h.send_header("Content-Length", str(len(datos)))
        h.end_headers()
        h.wfile.write(datos)
        return True
    if metodo != "POST" or ruta not in ("/api/llave/entrar/opciones", "/api/llave/entrar"):
        return False
    largo = h._largo(64000)
    try:
        d = json.loads(h.rfile.read(largo) or b"{}") if largo else {}
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    d["para"] = _slug(S)                       # esta Ónix: la llave de otra cuenta no entra aquí (el portal lo revisa)
    cod, j = SA.al_portal(S.CFG, ruta, {k: d[k] for k in ("t", "credencial", "para") if k in d},
                          origen=h.headers.get("Origin") or "", ip=h._ip())
    h._json(j, cod)
    return True


def atender_app(h, S, ruta, cuerpo):
    """Rutas /app/... de seguridad (ya con sesión y desde la propia app). True si contestó."""
    if not ruta.startswith(("/app/sesiones", "/app/reauth", "/app/llave/", "/app/actividad", "/app/seguridad",
                            "/app/datos/", "/app/cuenta/", "/app/dispositivo")):
        return False
    try:
        d = json.loads(cuerpo or b"{}")
    except ValueError:
        d = {}
    d = d if isinstance(d, dict) else {}
    fila = getattr(h, "_sesion", None) or {}
    sid = fila.get("sid") or ""
    con, cand = S.con, S._candado
    origen = h.headers.get("Origin") or ""
    if ruta == "/app/dispositivo":
        return dispositivo(h, S, fila, d)
    if ruta == "/app/sesiones":
        h._json({"ok": True, "sesiones": SA.listar(con, sid)})
        return True
    if ruta == "/app/sesiones/cerrar":
        objetivo = str(d.get("id") or "")
        n = SA.cerrar_sid(con, cand, objetivo) if objetivo and objetivo != sid else 0
        if n:
            SA.anotar(con, cand, "sesion", "Cerró una sesión desde Tus sesiones")
        h._json({"ok": True, "cerradas": n, "sesiones": SA.listar(con, sid)})
        return True
    if ruta == "/app/sesiones/cerrar_demas":
        n = SA.cerrar_demas(con, cand, sid)
        SA.anotar(con, cand, "sesion", f"Cerró las demás sesiones ({n})")
        h._json({"ok": True, "cerradas": n, "sesiones": SA.listar(con, sid)})
        return True
    if ruta == "/app/sesiones/no_fui_yo":
        # alguien entró y no fuiste tú: se cierra esa y todas las demás, y aquí mismo hay que volver a confirmar
        objetivo = str(d.get("id") or "")
        if objetivo and objetivo != sid:
            SA.cerrar_sid(con, cand, objetivo)
        n = SA.cerrar_demas(con, cand, sid)
        if sid:
            SA.marcar_reauth(con, cand, sid, 0)
        SA.anotar(con, cand, "seguridad", "«No fui yo»: se cerró la sesión desconocida y todas las demás")
        h._json({"ok": True, "cerradas": n, "cambia_clave": True,
                 "texto": "Listo: esa sesión y las demás se cerraron. Cambia tu contraseña y revisa tus llaves de acceso."})
        return True
    if ruta == "/app/seguridad":
        cod, j = SA.al_portal(S.CFG, "/api/llave/lista", {}, firmado=True, espera=8)
        h._json({"ok": True, "reauth": SA.reauth_ok(fila), "dueno": _es_dueno(S),
                 "llaves": (j.get("llaves") or []) if cod == 200 else [], "portal": cod == 200})
        return True
    if ruta == "/app/reauth/opciones":
        cod, j = SA.al_portal(S.CFG, "/api/llave/entrar/opciones", {"para": _slug(S)}, origen=origen, ip=h._ip())
        h._json(j, cod)
        return True
    if ruta == "/app/reauth":
        ahora, quien = time.time(), h._ip()
        if sum(1 for t, q in S._fallos if q == quien and ahora - t < 600) >= 10:
            h._json({"ok": False, "error": "Demasiados intentos, espera unos minutos."}, 429)
            return True
        ok = False
        if isinstance(d.get("credencial"), dict):
            cod, j = SA.al_portal(S.CFG, "/api/llave/verificar", {"t": d.get("t"), "credencial": d["credencial"]},
                                  firmado=True, origen=origen, ip=quien)
            ok = cod == 200 and bool(j.get("ok"))
        elif d.get("clave"):
            clave = str(d["clave"])[:200]
            # con portal, la de tu cuenta (también el dueño): antes le pedía la vieja del panel
            if not S.CFG.get("portal_url"):
                ok = bool(S.CFG.get("clave_panel")) and S._igual(clave.encode(), S.CFG["clave_panel"].encode())
            else:
                cod, j = SA.al_portal(S.CFG, "/api/llave/clave", {"clave": clave}, firmado=True, ip=quien)
                ok = cod == 200 and bool(j.get("ok"))
        if not ok:
            S._fallos.append((ahora, quien))
            time.sleep(1)
            h._json({"ok": False, "reauth": True, "error": "No se pudo confirmar. Inténtalo otra vez."}, 401)
            return True
        if sid:
            SA.marcar_reauth(con, cand, sid)
        h._json({"ok": True})
        return True
    if ruta.startswith("/app/llave/"):
        que = ruta[len("/app/llave/"):]
        rutas = {"opciones": "/api/llave/registro/opciones", "registro": "/api/llave/registro",
                 "lista": "/api/llave/lista", "quitar": "/api/llave/quitar"}
        if que not in rutas:
            h._json({"error": "no existe"}, 404)
            return True
        if que in ("opciones", "quitar") and not SA.reauth_ok(fila):
            pedir_reauth(h)
            return True
        datos = {k: d[k] for k in ("t", "credencial", "nombre", "id") if k in d}
        cod, j = SA.al_portal(S.CFG, rutas[que], datos, firmado=True, origen=origen, ip=h._ip())
        if cod == 200 and que in ("registro", "quitar"):
            SA.anotar(con, cand, "seguridad", "Creó una llave de acceso" if que == "registro" else "Quitó una llave de acceso")
        h._json(j, cod)
        return True
    if ruta == "/app/actividad":
        try:
            limite = int(d.get("limite") or 200)
        except (TypeError, ValueError):
            limite = 200
        lista = SA.actividad(con, limite)
        cod, j = SA.al_portal(S.CFG, "/api/llave/actividad", {}, firmado=True, espera=8)
        if cod == 200:
            vistos = {(round(x["t"]), x["texto"]) for x in lista}
            for x in (j.get("actividad") or [])[:300]:
                if isinstance(x, dict) and (round(x.get("t") or 0), x.get("texto")) not in vistos:
                    lista.append({"t": x.get("t") or 0, "tipo": str(x.get("tipo") or "seguridad")[:20],
                                  "texto": SA.tapar(x.get("texto")), "origen": "portal"})
        lista.sort(key=lambda x: -(x.get("t") or 0))
        h._json({"ok": True, "actividad": lista[:300]})
        return True
    if ruta == "/app/datos/exportar":                  # «Descargar mis datos» (LFPDPPP: acceso)
        if not SA.reauth_ok(fila):
            pedir_reauth(h)
            return True
        datos = exportar(S)
        SA.anotar(con, cand, "datos", "Descargó sus datos")
        h.send_response(200)
        h.send_header("Content-Type", "application/zip")
        h.send_header("Content-Disposition", f'attachment; filename="mis-datos-onix-{time.strftime("%Y%m%d")}.zip"')
        h.send_header("Content-Length", str(len(datos)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(datos)
        return True
    if ruta in ("/app/cuenta/borrar", "/app/cuenta/no_borrar", "/app/cuenta/estado"):
        accion = {"/app/cuenta/borrar": "pedir", "/app/cuenta/no_borrar": "cancelar"}.get(ruta, "estado")
        if accion == "pedir" and not SA.reauth_ok(fila):
            pedir_reauth(h)
            return True
        if accion == "pedir" and S.CFG.get("entrar_con_clave"):
            h._json({"ok": False, "error": "Tu Ónix (la del dueño) no se borra desde la app."}, 403)
            return True
        cod, j = SA.al_portal(S.CFG, "/api/llave/baja", {"accion": accion}, firmado=True)
        if cod == 200 and accion != "estado":
            SA.anotar(con, cand, "datos", "Pidió borrar su cuenta (7 días para arrepentirse)" if accion == "pedir"
                      else "Canceló el borrado de su cuenta")
        h._json(j, cod)
        return True
    h._json({"error": "no existe"}, 404)
    return True


_SECRETO = __import__("re").compile(r"token|clave|secret|llave|pass|refresh|cookie|galleta|vapid|firma", __import__("re").I)


def _sin_secretos(v):
    """Quita llaves que huelen a secreto (tokens, claves) de lo que se exporta: tus datos sí, las llaves no."""
    if isinstance(v, dict):
        return {k: ("[se quitó: es una llave]" if _SECRETO.search(str(k)) else _sin_secretos(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [_sin_secretos(x) for x in v]
    return v


def exportar(S):
    """Un .zip con lo que esta Ónix guarda de ti en la nube (y lo que sabe el portal), en JSON legible."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def poner(nombre, obj):
            z.writestr(nombre, json.dumps(obj, ensure_ascii=False, indent=2, default=str))
        with S.con() as c:
            for tabla, archivo in (("eventos", "eventos.json"), ("compartido", "compartido.json"), ("compus", "compus.json"),
                                   ("latidos", "dispositivos_estado.json")):
                try:
                    filas = [dict(r) for r in c.execute(f"SELECT * FROM {tabla}")]   # sql-seguro: tabla de la tupla fija
                except Exception:
                    filas = []
                for f in filas:
                    for k in ("datos", "valor"):
                        if isinstance(f.get(k), str) and f[k][:1] in "{[":
                            try:
                                f[k] = json.loads(f[k])
                            except ValueError:
                                pass
                poner(archivo, _sin_secretos(filas))
        poner("sesiones.json", SA.listar(S.con))
        poner("actividad.json", SA.actividad(S.con, 500))
        cod, j = SA.al_portal(S.CFG, "/api/llave/mis_datos", {}, firmado=True, espera=15)
        if cod == 200:
            poner("cuenta.json", j.get("datos") or {})
        buzon = getattr(S, "BUZON", None)
        if buzon is not None and buzon.exists():
            for d in buzon.iterdir():
                for f in (d.iterdir() if d.is_dir() else []):
                    if f.is_file() and f.stat().st_size < 50 * 1048576:
                        z.write(f, f"buzon/{d.name}/{f.name}")
        z.writestr("LEEME.txt", "Tus datos de Ónix en la nube (Ley Federal de Protección de Datos Personales en Posesión de "
                   "los Particulares: derecho de acceso).\n\n- cuenta.json: tu cuenta, cómo entras, tus conexiones (sin "
                   "tokens) y la actividad del portal.\n- eventos.json, compartido.json: lo que tu Ónix guarda en la nube.\n"
                   "- compus.json, sesiones.json, actividad.json: tus compus, sesiones y lo que se hizo con tu cuenta.\n"
                   "- buzon/: lo que Ónix te mandó al cel (los últimos 7 días).\n\nLo que vive en tu PC (notas, grabaciones "
                   "en tu disco) se queda en tu PC: está en la carpeta Documentos › Onix.\nLas contraseñas y llaves no se "
                   "exportan.\n")
    return buf.getvalue()


def anotar_de_compu(S, d, compu=""):
    """Lo que hizo el agente en una compu (correo, WhatsApp, llamada, compra, archivo): solo se AGREGA (la compu no
    puede leer, cambiar ni borrar la Actividad)."""
    lista = d.get("acciones") if isinstance(d.get("acciones"), list) else [d]
    n = 0
    for a in lista[:50]:
        if isinstance(a, dict) and a.get("texto"):
            SA.anotar(S.con, S._candado, str(a.get("tipo") or "agente"), a["texto"],
                      origen=("compu:" + compu)[:40] if compu else "compu")
            n += 1
    return n


# ------------------------------------------------------------------ confirmar este dispositivo (y el tope del plan)
def _mandar(h, S, fila):
    """Un código nuevo al correo de la cuenta. (respuesta, código http)."""
    sid = fila.get("sid") or ""
    codigo, por_que = SA.nuevo_codigo(S.con, S._candado, sid)
    if not codigo:
        return {"ok": False, "error": por_que}, 429
    r = S.enviar_codigo_dispositivo(codigo, fila.get("nombre") or "un dispositivo nuevo")
    if not r.get("ok"):
        SA.olvidar_envio(S.con, S._candado, sid)
        return {"ok": False, "error": r.get("error") or "No se pudo mandar el código."}, 502
    return {"ok": True, "correo": r.get("correo") or "", "minutos": SA.COD_MINUTOS}, 200


def _estado(S, sid, extra=None):
    """Cómo va: listo, falta el código o el tope está lleno (con la lista para cerrar uno)."""
    tope, plan = S.limite_dispositivos()
    r = SA.activar(S.con, S._candado, sid, tope)
    if r == "ok":
        SA.anotar(S.con, S._candado, "entrada", "Confirmó un dispositivo nuevo")
        return {"ok": True, "pendiente": False, **(extra or {})}
    if r == "lleno":
        return {"ok": True, "pendiente": True, "codigo_ok": True, "lleno": True, "tope": tope, "plan": plan,
                "dispositivos": SA.dispositivos_activos(S.con, sid), **(extra or {})}
    return {"ok": True, "pendiente": True, "codigo_ok": False, **(extra or {})}


def dispositivo(h, S, fila, d):
    """POST /app/dispositivo {accion}: estado | mandar | verificar {codigo} | cerrar {id}. Lo puede pedir la sesión
    pendiente (es lo único que puede). Una sesión ya confirmada solo recibe {pendiente: false}."""
    sid = fila.get("sid") or ""
    fila = SA.por_sid(S.con, sid) or {}
    if not sid or not fila.get("pendiente"):
        h._json({"ok": True, "pendiente": False})
        return True
    accion = str(d.get("accion") or "estado")
    if accion == "estado":
        r = _estado(S, sid, {"nombre": fila.get("nombre") or ""})
        if r.get("pendiente") and not r.get("codigo_ok") and not fila.get("cod_mandado"):
            envio, _ = _mandar(h, S, fila)                 # la primera vez el código sale solo
            r.update({"mandado": bool(envio.get("ok")), "correo": envio.get("correo") or "",
                      **({"error": envio["error"]} if not envio.get("ok") else {})})
        h._json(r)
        return True
    if accion == "mandar":
        r, cod = _mandar(h, S, fila)
        h._json(r, cod)
        return True
    if accion == "verificar":
        ahora, quien = time.time(), h._ip()
        if sum(1 for t, q in S._fallos if q == quien and ahora - t < 600) >= 10:
            h._json({"ok": False, "error": "Demasiados intentos, espera unos minutos."}, 429)
            return True
        r = SA.revisar_codigo(S.con, S._candado, sid, d.get("codigo"))
        if r != "ok":
            S._fallos.append((ahora, quien))
            time.sleep(0.5)
            h._json({"ok": False, "error": {"mal": "Ese código no es. Revísalo en tu correo.",
                                            "vencido": "Ese código ya venció. Pide otro.",
                                            "intentos": "Demasiados intentos con ese código. Pide otro."}[r]}, 400)
            return True
        h._json(_estado(S, sid))
        return True
    if accion == "cerrar":
        if not fila.get("cod_ok"):
            h._json({"ok": False, "error": "Primero pon el código que llegó a tu correo."}, 403)
            return True
        n = SA.cerrar_dispositivo(S.con, S._candado, d.get("id"), sid)
        if n:
            SA.anotar(S.con, S._candado, "sesion", "Cerró la app en otro dispositivo para entrar en uno nuevo")
        h._json(_estado(S, sid, {"cerradas": n}))
        return True
    h._json({"ok": False, "error": "Esa acción no existe."}, 400)
    return True
