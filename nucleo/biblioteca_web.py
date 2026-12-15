"""La página de Grabaciones: un servidor chiquito en tu PC (http://127.0.0.1:8768) que solo contesta a tu misma
computadora. Las órdenes que cambian algo (renombrar, rehacer notas, mandar al cel, papelera) piden un
encabezado propio de la página, así otra página web abierta en tu navegador no puede mandarlas por ti.
"""
import json
import logging
import mimetypes
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

log = logging.getLogger("onix")
PUERTO = int(__import__("os").environ.get("ONIX_BIBLIOTECA_PUERTO") or 8768)

# Rehacer notas, el mapa o el repaso corre aquí en segundo plano: si en el cel te sales de la app o bloqueas la
# pantalla, sigue igual y al regresar ya está (la app pregunta cada tantos segundos cómo va).
TRABAJOS = {}               # (id, que) -> {"desde": t, "error": "", "fin": t}
_candado_trabajos = threading.Lock()


class _PeticionMala(ValueError):
    """Algo que mandó el cliente no sirve (cuerpo, tamaño, JSON): se contesta con este código, sin traza."""
    def __init__(self, codigo=400, texto="Petición inválida"):
        super().__init__(texto)
        self.codigo, self.texto = codigo, texto


def _objeto(crudo, defecto=b"{}"):
    """El cuerpo JSON de una petición, que tiene que ser un objeto ({...}); si no, _PeticionMala (400)."""
    v = json.loads(crudo or defecto)
    if not isinstance(v, dict):
        raise _PeticionMala(400, "Se esperaba un objeto JSON")
    return v


def _en_fondo(gid, que, hacer):
    import time
    llave = (gid, que)
    with _candado_trabajos:
        t = TRABAJOS.get(llave)
        if t and not t.get("fin"):
            return False                          # ya va: no lo mandes dos veces (ni gastes doble)
        TRABAJOS[llave] = {"desde": time.time(), "error": "", "fin": 0}

    def correr():
        try:
            hacer()
            err = ""
        except Exception as e:
            log.warning("Grabaciones, %s en segundo plano: %s", que, e)
            err = str(e)[:200] if isinstance(e, (RuntimeError, ValueError)) else "Algo falló, intenta otra vez"
        with _candado_trabajos:
            TRABAJOS[llave] = {"desde": TRABAJOS[llave]["desde"], "error": err, "fin": time.time()}
    threading.Thread(target=correr, daemon=True, name=f"rehacer-{que}").start()
    return True


def estado_trabajos(gid):
    """Para la app: qué se está haciendo de esta grabación y si algo terminó mal hace poco."""
    import time
    ahora, vivos, errores = time.time(), [], {}
    with _candado_trabajos:
        for (g, que), t in list(TRABAJOS.items()):
            if t.get("fin") and ahora - t["fin"] > 600:
                TRABAJOS.pop((g, que), None)
                continue
            if g != gid:
                continue
            if not t.get("fin"):
                vivos.append(que)
            elif t.get("error"):
                errores[que] = t["error"]
    return vivos, errores


class ServidorGrabaciones(threading.Thread):
    def __init__(self, cerebro, puerto=PUERTO):
        super().__init__(daemon=True)
        self.c = cerebro
        self.puerto = puerto
        self.url = f"http://127.0.0.1:{puerto}/"

    def run(self):
        from . import biblioteca as BI
        from . import rutas
        cerebro = self.c
        pagina = rutas.recurso("ui/biblioteca.html")
        try:
            BI.sincronizar()
        except Exception as e:
            log.warning("Biblioteca al arrancar: %s", e)

        class Manejador(BaseHTTPRequestHandler):
            def do_POST(self):
                return self._seguro(self._do_POST)

            def do_GET(self):
                return self._seguro(self._do_GET)


            timeout = 60                       # un cliente que manda la petición a cuentagotas (slowloris) se corta solo

            def send_response(self, *a, **k):
                self._respondio = True
                return super().send_response(*a, **k)

            def _largo(self, tope=2_000_000, cortar=False):
                """Content-Length validado: basura o negativo -> 400; más grande que el tope -> 413 (o se corta al tope si
                cortar: se acepta por compatibilidad; antes se leía a medias y el cuerpo llegaba cortado)."""
                crudo = self.headers.get("Content-Length")
                if crudo in (None, ""):
                    return 0
                try:
                    n = int(str(crudo).strip())
                except ValueError:
                    raise _PeticionMala(400, "Content-Length inválido")
                if n < 0:
                    raise _PeticionMala(400, "Content-Length inválido")
                if n > tope:                       # más grande que lo que acepta esa ruta: 413 ya, sin esperar
                    raise _PeticionMala(413, "Demasiado grande")
                return n

            def _seguro(self, fn):
                """Corre el manejador: nada que mande un cliente deja una traza, una conexión colgada o un 500 sin cuerpo."""
                self._respondio = False
                try:
                    return fn()
                except _PeticionMala as e:
                    self._error_limpio(e.codigo, e.texto)
                except (BrokenPipeError, ConnectionResetError, TimeoutError):
                    self.close_connection = True
                except Exception as e:
                    log.warning("Petición %s %s: %s", self.command, str(self.path or "").split("?")[0][:80], e.__class__.__name__,
                                exc_info=True)
                    self._error_limpio(500, "Error interno")

            def _error_limpio(self, codigo, texto):
                self.close_connection = True
                if getattr(self, "_respondio", False):
                    return
                try:
                    datos = json.dumps({"error": texto}, ensure_ascii=False).encode("utf-8")
                    self.send_response(codigo)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(datos)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(datos)
                except OSError:
                    pass

            def log_message(self, *a):
                pass

            def _host_ok(self):
                host = (self.headers.get("Host") or "").split(":")[0]
                os_ = __import__("os")
                llave = os_.environ.get("ONIX_BIBLIOTECA_LLAVE", "")   # varios clientes en un servidor
                if not llave and os_.environ.get("ONIX_NUBE"):
                    # en el servidor viven otras Ónix con su propio usuario: sin llave, cualquiera en 127.0.0.1 leería
                    # tus grabaciones con solo poner «Host: 127.0.0.1». Sin llave configurada, no se atiende a nadie.
                    return False
                if llave and not __import__("hmac").compare_digest((self.headers.get("X-Onix-Llave") or "").encode(),
                                                                    llave.encode()):
                    return False
                return host in ("127.0.0.1", "localhost")

            def _json(self, obj, codigo=200):
                cuerpo = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(cuerpo)

            def _error(self, texto, codigo=400):
                return self._json({"error": texto}, codigo)

            def _bytes(self, datos, tipo, nombre=None):
                self.send_response(200)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(datos)))
                if nombre:
                    self.send_header("Content-Disposition",
                                     f"attachment; filename*=UTF-8''{urllib.parse.quote(nombre)}")
                self.end_headers()
                self.wfile.write(datos)

            def _audio(self, ruta):
                tam = ruta.stat().st_size
                rango = self.headers.get("Range")
                tipo = mimetypes.guess_type(ruta.name)[0] or ("audio/ogg" if ruta.suffix == ".ogg" else "audio/mpeg")
                a, b = 0, tam - 1
                if rango and rango.startswith("bytes="):
                    x, _, y = rango[6:].partition("-")
                    a = int(x) if x else max(0, tam - int(y))
                    b = int(y) if x and y else tam - 1
                    b = min(b, tam - 1)
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {a}-{b}/{tam}")
                else:
                    self.send_response(200)
                self.send_header("Content-Type", tipo)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(b - a + 1))
                self.end_headers()
                with open(ruta, "rb") as f:
                    f.seek(a)
                    falta = b - a + 1
                    while falta > 0:
                        trozo = f.read(min(256 * 1024, falta))
                        if not trozo:
                            break
                        try:
                            self.wfile.write(trozo)
                        except (BrokenPipeError, ConnectionResetError):
                            return
                        falta -= len(trozo)

            # -------------------------------------------------------- lectura
            def _do_GET(self):
                if not self._host_ok():
                    return self._error("Solo desde tu PC", 403)
                u = urllib.parse.urlparse(self.path)
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                partes = [urllib.parse.unquote(x) for x in u.path.strip("/").split("/") if x]
                try:
                    if not partes:
                        return self._bytes(pagina.read_bytes(), "text/html; charset=utf-8")
                    if partes == ["mapa.js"]:
                        return self._bytes(BI._MAPA_JS.encode("utf-8"), "text/javascript; charset=utf-8")
                    if partes[0] != "api":
                        return self._error("No existe", 404)
                    que = partes[1] if len(partes) > 1 else ""
                    if que == "lista":
                        if q.get("sincronizar"):
                            BI.sincronizar()
                        return self._json({"grabaciones": BI.lista(q.get("materia", "")), "materias": BI.materias(),
                                           "grabando": bool(getattr(getattr(cerebro, "grabadora", None), "activa", None))})
                    if que == "grabacion" and len(partes) > 2:
                        d = BI.detalle(partes[2])
                        if d:
                            d["trabajando"], d["trabajo_error"] = estado_trabajos(partes[2])
                        return self._json(d) if d else self._error("No encontré esa grabación", 404)
                    if que == "buscar":
                        return self._json({"resultados": BI.buscar(q.get("q", ""), q.get("g") or None)})
                    if que == "audio" and len(partes) > 2:
                        f, _ = BI._fila(partes[2])
                        ruta = Path(f["carpeta"]) / f["audio"] if f and f.get("audio") else None
                        if not ruta or not ruta.exists():
                            return self._error("Esta grabación no tiene audio", 404)
                        return self._audio(ruta)
                    if que == "exportar" and len(partes) > 3:
                        nombre, datos, tipo = BI.exportar(partes[2], partes[3], q)
                        return self._bytes(datos, tipo, nombre)
                    if que == "foto" and len(partes) > 3:       # una foto del pizarrón de esa grabación
                        f, _ = BI._fila(partes[2])
                        nombre = Path(partes[3]).name
                        ruta = Path(f["carpeta"]) / "Fotos" / nombre if f else None
                        if not ruta or not ruta.is_file() or ruta.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                            return self._error("No encontré esa foto", 404)
                        return self._bytes(ruta.read_bytes(), mimetypes.guess_type(ruta.name)[0] or "image/jpeg")
                    if que == "plantillas":
                        from . import notas as NT
                        return self._json({"plantillas": NT.plantillas(), "caratula_datos": NT.caratula_datos()})
                    if que == "vista_doc" and len(partes) > 2:     # las hojas del documento como se van a ver
                        v = q.get("version")
                        return self._json(BI.vista_doc(partes[2], q.get("formato", "pdf"),
                                                       int(v) if v and v.isdigit() else None, BI.ajustes_doc(q)))
                    if que == "plantilla_foto" and len(partes) > 2:   # la foto de apuntes de una plantilla
                        from . import notas as NT
                        r = NT.ruta_foto(partes[2])
                        if not r:
                            return self._error("No encontré esa foto", 404)
                        return self._bytes(r.read_bytes(), "image/jpeg")
                    return self._error("No existe", 404)
                except RuntimeError as e:
                    return self._error(str(e))
                except Exception as e:
                    log.warning("Grabaciones GET %s: %s", self.path, e)
                    return self._error("Algo falló, revisa el diagnóstico de Ónix", 500)

            # -------------------------------------------------------- cambios
            def _do_POST(self):
                if not self._host_ok() or self.headers.get("X-Onix") != "1":
                    return self._error("Solo desde la página de Grabaciones", 403)
                largo = self._largo(1_000_000, cortar=True)
                try:
                    datos = json.loads(self.rfile.read(largo) or b"{}") if largo else {}
                except ValueError:
                    return self._error("Datos mal formados")
                que = self.path.strip("/").split("/")[-1]
                gid = datos.get("id", "")
                jarvis = getattr(cerebro, "jarvis", None)
                modelo = (getattr(cerebro, "cfg", {}) or {}).get("modelo_resumenes", "haiku")
                try:
                    if que == "editar":
                        if "titulo" in datos:
                            BI.renombrar(gid, datos["titulo"])
                        if "materia" in datos:
                            BI.poner_materia(gid, datos["materia"])
                        return self._json(BI.detalle(gid))
                    if que == "hablante":
                        BI.nombrar_hablante(gid, datos.get("etiqueta", ""), datos.get("nombre", ""))
                        return self._json(BI.detalle(gid))
                    if que == "favorita":
                        BI.favorita(gid, bool(datos.get("si", True)))
                        return self._json({"ok": True})
                    if que == "preguntar":
                        if not jarvis:
                            return self._error("El cerebro de Ónix no está listo")
                        return self._json(BI.responder(jarvis, datos.get("q", ""), datos.get("g") or None, modelo))
                    if que == "rehacer":
                        if not jarvis:
                            return self._error("El cerebro de Ónix no está listo")
                        if not BI._fila(gid)[0]:
                            return self._error("No encontré esa grabación", 404)
                        if datos.get("solo") in ("mapa", "repaso"):     # solo esa parte: más rápido y más barato
                            parte = datos["solo"]
                            _en_fondo(gid, parte, lambda: BI.hacer_parte(jarvis, gid, parte, modelo))
                        else:
                            plantilla = datos.get("plantilla") or "clase"
                            _en_fondo(gid, "notas", lambda: BI.rehacer(jarvis, gid, plantilla, modelo))
                        if datos.get("esperar"):                  # la página de la PC espera la respuesta
                            import time
                            que_es = datos.get("solo") if datos.get("solo") in ("mapa", "repaso") else "notas"
                            for _ in range(420):
                                t = TRABAJOS.get((gid, que_es)) or {}
                                if t.get("fin"):
                                    if t.get("error"):
                                        raise RuntimeError(t["error"])
                                    break
                                time.sleep(1)
                        d = BI.detalle(gid)
                        d["trabajando"], d["trabajo_error"] = estado_trabajos(gid)
                        return self._json(d)
                    if que == "pulir":                         # «Pulir otra vez»: corrige la transcripción a pedido
                        if not jarvis:
                            return self._error("El cerebro de Ónix no está listo")
                        if not BI._fila(gid)[0]:
                            return self._error("No encontré esa grabación", 404)
                        _en_fondo(gid, "pulir", lambda: BI.pulir(jarvis, gid, modelo))
                        d = BI.detalle(gid)
                        d["trabajando"], d["trabajo_error"] = estado_trabajos(gid)
                        return self._json(d)
                    if que == "plantilla":
                        from . import notas as NT
                        clave = datos.get("clave", "")
                        if datos.get("borrar"):
                            NT.borrar_plantilla(clave)
                        else:
                            extra = {k: datos[k] for k in ("grupo", "descripcion", "secciones", "materias", "palabras",
                                                           "estudio", "tono", "largo", "estilo", "color", "titulos",
                                                           "bloques", "aprendido", "fotos", "caratula", "renglones") if k in datos}
                            clave = NT.guardar_plantilla(clave, datos.get("nombre", ""), datos.get("enfoque", ""), **extra)
                        try:
                            NT.limpiar_fotos()
                        except Exception as e:
                            log.debug("fotos de plantillas: %s", e)
                        if isinstance(datos.get("caratula_datos"), dict):   # tu escuela, nombre y matrícula
                            NT.guardar_caratula_datos(datos["caratula_datos"])
                        _a_la_pc_tambien(cerebro, clave, datos)
                        return self._json({"plantillas": NT.plantillas(), "clave": clave, "caratula_datos": NT.caratula_datos()})
                    if que == "plantilla_ia":
                        from . import notas as NT
                        if not jarvis:
                            return self._error("El cerebro de Ónix no está listo")
                        img = datos.get("imagen") or None
                        if img and "," in img[:80]:
                            img = img.split(",", 1)[1]                 # viene como data:image/jpeg;base64,...
                        return self._json({"borrador": NT.crear_con_ia(jarvis, datos.get("pedido", ""),
                                                                        datos.get("ejemplo", ""), img)})
                    if que == "plantilla_foto":                  # una foto de tus apuntes: se guarda y la IA la lee
                        import base64
                        from . import notas as NT
                        if not jarvis:
                            return self._error("El cerebro de Ónix no está listo")
                        img = str(datos.get("imagen") or "")
                        img = img.split(",", 1)[1] if "," in img[:80] else img
                        try:
                            crudo = base64.b64decode(img, validate=True)
                        except ValueError:
                            return self._error("La foto llegó mal, intenta otra vez")
                        fid = NT.guardar_foto(crudo)
                        return self._json({"id": fid, **NT.leer_foto(jarvis, img)})
                    if que == "receta":
                        if not jarvis and datos.get("que") in ("examen", "semana"):
                            return self._error("El cerebro de Ónix no está listo")
                        return self._json(BI.receta(jarvis, datos.get("que", ""), datos.get("materia", ""), modelo))
                    if que == "borrar_audio":
                        return self._json(BI.borrar_audio(gid))
                    if que == "version":
                        return self._json(BI.usar_version(gid, int(datos.get("i", 0))))
                    if que == "carpeta":
                        BI.abrir_carpeta(gid)
                        return self._json({"ok": True})
                    if que == "papelera":
                        BI.mover_a_papelera(gid)
                        return self._json({"ok": True})
                    if que == "celular":
                        return self._json({"texto": al_celular(cerebro, gid, datos.get("que", ""), datos)})
                    return self._error("No existe", 404)
                except (RuntimeError, ValueError) as e:
                    return self._error(str(e))
                except Exception as e:
                    log.exception("Grabaciones POST %s: %s", que, e)
                    return self._error(f"Algo falló ({e.__class__.__name__}: {str(e)[:120]})", 500)

        try:
            ThreadingHTTPServer(("127.0.0.1", self.puerto), Manejador).serve_forever()
        except Exception as e:
            log.error("Grabaciones: no pude abrir el puerto %s: %s", self.puerto, e)


def al_celular(cerebro, gid, que, datos=None):
    """Manda al buzón de tu app el quiz, el repaso en audio o el Word de una grabación. Lo pediste tú: en la nube sale
    aunque tu PC esté prendida (ahí los avisos solos se callan para no llegar dos veces)."""
    import contextlib
    tg = getattr(cerebro, "cel", None)
    with (getattr(tg, "a_peticion", None) or contextlib.nullcontext)():
        return _al_celular(cerebro, gid, que, datos)


def _al_celular(cerebro, gid, que, datos=None):
    from . import biblioteca as BI
    f, _ = BI._fila(gid)
    if not f:
        raise RuntimeError("No encontré esa grabación")
    tg = getattr(cerebro, "cel", None)
    if not tg:
        raise RuntimeError("Lo del celular todavía no arranca, intenta en un momento")
    if que in ("quiz", "repaso"):
        return cerebro.estudiar("", "audio" if que == "repaso" else "quiz", rutas=[f["carpeta"]])
    if que == "clip":                                     # un pedazo del audio con lo que se dijo
        ruta, texto = BI.clip(gid, (datos or {}).get("de", 0), (datos or {}).get("a", 0))
        try:
            ok = tg.mandar_archivo(ruta, texto)
        finally:
            threading.Timer(120, lambda: Path(ruta).unlink(missing_ok=True)).start()
        if not ok:
            raise RuntimeError("No llegó a tu app. " + (getattr(tg, "error_archivo", "") or "Revisa tu nube"))
        return "Te mandé ese pedazo a Inicio › Te mandé, de ahí lo compartes con quien quieras"
    if que in ("word", "pdf"):                            # con la versión de notas (plantilla) que escogiste
        v = (datos or {}).get("version")
        ruta = BI.documento(gid, que, None if v in (None, "", "actual") else int(v), BI.ajustes_doc((datos or {}).get("ajustes")))
        try:
            ok = tg.mandar_archivo(ruta, f["titulo"])
        finally:
            threading.Timer(120, lambda: Path(ruta).unlink(missing_ok=True)).start()
        if not ok:
            raise RuntimeError("No llegó a tu app. " + (getattr(tg, "error_archivo", "") or "Revisa tu nube"))
        return f"Te mandé el {'Word' if que == 'word' else 'PDF'} a Inicio › Te mandé"
    raise RuntimeError("¿Qué te mando?")


def _a_la_pc_tambien(cerebro, clave, datos):
    """En la nube: la plantilla que hiciste en la app se pasa ya a tu PC si está prendida (si no, se empareja sola
    con las grabaciones). En la PC no hace nada."""
    pin = getattr(cerebro, "pin", None)
    ip = pin._pc_por_tailscale() if pin and hasattr(pin, "_pc_por_tailscale") else None
    if not ip:
        return
    from . import notas as NT
    d = NT._leer_usuario().get(clave) or {}

    def ir():
        try:
            pin._a_la_pc(ip, "POST", "/cel/plantilla", {"clave": clave, "borrar": bool(datos.get("borrar")),
                                                        **({} if datos.get("borrar") else d)})
        except Exception as e:
            log.info("Plantilla a la PC: %s (se empareja después)", e)
    threading.Thread(target=ir, daemon=True).start()
