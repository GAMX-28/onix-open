"""Lo que Ónix te manda al celular, directo a la app (sin servicios de terceros).

- Avisos: cada mensaje queda en la lista de avisos de la app (Inicio) y te llega como notificación del teléfono
  (Web Push por tu nube). Si trae botones (Permitir, Actualizar, Ver…), salen ahí mismo en la app.
- Permisos: «¿Te parece si…?» sale en Inicio y en el chat con Permitir / Negar.
- Archivos, capturas y audios: van al buzón «Te mandé» de la app (en tu nube, se borran solos a los 7 días).

Tiene la misma forma que usaba el resto de Ónix para mandarte cosas (mandar, mandar_archivo, permiso…), así que
quien te avisa algo no necesita saber cómo llega.
"""
import contextlib
import html
import json
import logging
import re
import secrets
import tempfile
import threading
import time
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "avisos_app.json"
_MAX = 40
_EJECUTABLES = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr", ".com", ".sh", ".command", ".app"}


_DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


def duracion(seg):
    """'45 s', '12 min', '2 h 10 min', '3 días 4 h'."""
    seg = int(max(0, seg))
    if seg < 60:
        return f"{seg} s"
    m, h, d = seg // 60, seg // 3600, seg // 86400
    if d:
        return f"{d} día{'s' if d > 1 else ''}" + (f" {h % 24} h" if h % 24 else "")
    if h:
        return f"{h} h" + (f" {m % 60} min" if m % 60 else "")
    return f"{m} min"


def cuando(epoch):
    """'en 2 h 10 min' si es hoy; 'el jue 9:00' si es otro día."""
    falta = epoch - time.time()
    if falta <= 0:
        return "ya"
    if falta < 12 * 3600:
        return "en " + duracion(falta)
    t = time.localtime(epoch)
    return f"el {_DIAS[t.tm_wday]} {t.tm_hour}:{t.tm_min:02d}"


def limpio(texto):
    """Sin etiquetas de formato, para la app y la notificación."""
    t = re.sub(r"<br\s*/?>", "\n", str(texto or ""))
    t = re.sub(r"<[^>]+>", "", t)
    return html.unescape(t).strip()


def _titulo_y_cuerpo(texto):
    """'<b>Alarma</b> · Son las 7' -> ('Alarma', 'Son las 7'). Sin negritas al inicio: ('Ónix', todo)."""
    m = re.match(r"\s*<b>(.{1,60}?)</b>\s*(?:·|\n|:)?\s*(.*)", str(texto or ""), re.S)
    if m and m.group(2).strip():
        return limpio(m.group(1)), limpio(m.group(2))
    return "Ónix", limpio(texto)


def _a_m4a(ruta, destino):
    """Cualquier audio a AAC .m4a con PyAV. None si no se pudo (se manda el original)."""
    try:
        import av
        with av.open(str(ruta)) as ent, av.open(str(destino), "w", format="ipod") as sal:
            st = sal.add_stream("aac", rate=48000)
            st.bit_rate = 64000
            st.layout = "mono"
            rem = av.AudioResampler(format="fltp", layout="mono", rate=48000)
            for fr in ent.decode(audio=0):
                for f in rem.resample(fr):
                    for paq in st.encode(f):
                        sal.mux(paq)
            for f in rem.resample(None):
                for paq in st.encode(f):
                    sal.mux(paq)
            for paq in st.encode(None):
                sal.mux(paq)
        return destino
    except Exception as e:
        log.debug("Audio a m4a: %s", e)
        return None


def _dato_boton(d):
    """Lo que manda un botón: un link va completo (antes se cortaba a 200 y se rompía), lo demás corto."""
    d = str(d)
    return d[:2000] if re.match(r"https?://", d) else d[:200]


class AlCel:
    mi_chat = "app"                 # siempre hay a dónde mandarte (la app); lo demás lo decide la nube

    def __init__(self, cfg, app=None):
        self.cfg = cfg
        self.app = app              # el Cerebro de Ónix (permisos, alarmas, botones)
        self.captura = None         # una orden de la app espera esta respuesta (se le regresa en vez de avisar)
        self.captura_app = False
        self.error_archivo = ""
        self.permisos = {}          # pid -> {"texto", "cabeza", "t"}
        self._recuerdos = {}        # token corto -> rutas (botones «mándamelo»)
        self._candado = threading.Lock()
        self.avisos = self._leer()

    # ------------------------------------------------------------ guardar
    def _leer(self):
        try:
            d = json.loads(ARCHIVO.read_text(encoding="utf-8"))
            return d[-_MAX:] if isinstance(d, list) else []
        except Exception:
            return []

    def _escribir(self):
        try:
            ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
            tmp = ARCHIVO.with_name(ARCHIVO.name + ".tmp")
            guardar = [a for a in self.avisos[-_MAX:] if not a.get("efimero")]
            tmp.write_text(json.dumps(guardar, ensure_ascii=False), encoding="utf-8")
            tmp.replace(ARCHIVO)
        except OSError as e:
            log.debug("Avisos de la app: %s", e)

    def _push(self, titulo, texto, id_, tema=None, abrir="/"):
        def f():
            try:
                from nucleo import celular as CEL
                CEL.push_web(self.cfg, titulo[:80], texto[:300], id_, alarma=False, tema=tema, abrir=abrir)
            except Exception as e:
                log.debug("Aviso al teléfono: %s", e)
        threading.Thread(target=f, daemon=True, name="aviso-cel").start()

    # ------------------------------------------------------------ mensajes
    def mandar(self, texto, chat=None, html=False, botones=None, pedir=None, silencio=False, directo=False,
               efimero=False, abrir=None, largo=4000, push=None, urgente=None):
        """Un aviso a la app. botones = filas de (texto, dato). directo: aunque haya una orden de la app esperando
        respuesta, sale como aviso (un recordatorio que sonó). efimero: no se escribe a disco ni sale en la
        notificación (una contraseña): solo se ve en la app hasta que se borre. abrir: a dónde lleva la notificación
        al tocarla (la de la versión nueva abre Actualización de software); sin decirlo, lleva a este mismo aviso en
        Inicio, abierto completo. largo: hasta cuántas letras se guardan (un plan de Claude Code va entero).
        push: otro texto, más corto, para la notificación (el Pulso: en la app va completo, en la notificación los
        primeros pendientes y «y N más»). urgente: en Horas de silencio (nucleo/silencio.py) lo que puede esperar se
        queda en la app sin notificación; True lo manda siempre. Regresa su id (para editarlo)."""
        if not texto:
            return None
        cap = self.captura
        if cap is not None and not botones and not directo:     # lo pediste desde la app: sale como su respuesta, no como aviso
            cap.append(texto)
            return "respuesta"
        titulo, cuerpo = _titulo_y_cuerpo(texto)
        aid = secrets.token_hex(4)
        item = {"id": aid, "t": time.time(), "titulo": titulo, "texto": cuerpo[:max(4000, int(largo))],
                "botones": [[{"t": str(t)[:60], "d": _dato_boton(d)} for t, d in fila] for fila in (botones or [])]}
        if efimero:
            item["efimero"] = True
        with self._candado:
            self.avisos = (self.avisos + [item])[-_MAX:]
            self._escribir()
        if efimero:
            self._push(titulo, "Ábrelo en la app (se borra en 2 minutos)", "av-" + aid, tema=f"onix-av-{aid}")
        elif not silencio and not self._en_silencio(texto, botones, urgente):
            self._push(titulo, limpio(push) if push else cuerpo, "av-" + aid, tema=f"onix-av-{aid}",
                       abrir=abrir or f"/#aviso-{aid}")
        return aid

    def _en_silencio(self, texto, botones, urgente):
        """Horas de silencio: este aviso puede esperar en la app. Si algo falla al revisarlo, se manda."""
        try:
            from nucleo import silencio as SI
            if SI.espera(self.cfg, texto, botones=botones, urgente=urgente):
                log.info("Horas de silencio: un aviso se quedó en la app sin notificación")
                return True
        except Exception as e:
            log.debug("Horas de silencio: %s", e)
        return False

    def editar(self, mensaje_id, texto, chat=None, html=False, botones=None):
        with self._candado:
            for a in self.avisos:
                if a["id"] == mensaje_id:
                    a["titulo"], a["texto"] = _titulo_y_cuerpo(texto)
                    if botones is not None:
                        a["botones"] = [[{"t": str(t)[:60], "d": _dato_boton(d)} for t, d in fila] for fila in botones]
                    self._escribir()
                    return True
        return False

    def borrar(self, mensaje_id, chat=None):
        with self._candado:
            antes = len(self.avisos)
            self.avisos = [a for a in self.avisos if a["id"] != mensaje_id]
            if len(self.avisos) != antes:
                self._escribir()

    def responder(self, texto, estado_id=None, html=False):
        if estado_id:
            self.borrar(estado_id)
        self.mandar(texto, html=html)

    def accion(self, *a, **k):
        """(El «escribiendo…» de antes: en la app no hace falta.)"""

    @contextlib.contextmanager
    def a_peticion(self):
        yield

    # ------------------------------------------------------------ permisos
    def permiso(self, pid, descripcion, cabeza="¿Te parece?"):
        self.permisos[pid] = {"texto": limpio(descripcion), "cabeza": cabeza, "t": time.time()}
        self._push(cabeza, limpio(descripcion), f"permiso-{pid}", tema=f"onix-perm-{pid}")

    def cerrar_permiso(self, pid, ok=None):
        self.permisos.pop(pid, None)

    # ------------------------------------------------------------ archivos
    def mandar_archivo(self, ruta, texto="", chat=None):
        """Al buzón «Te mandé» de la app. True si llegó (si no, error_archivo dice por qué)."""
        from nucleo import celular as CEL
        self.error_archivo = ""
        aid, error = CEL.subir_buzon(self.cfg, ruta, texto)
        if not aid:
            self.error_archivo = error
            log.warning("Buzón de la app: %s", error)
            return False
        nombre = Path(str(ruta)).name
        self._push("Llegó " + nombre[:60], limpio(texto) or "Ábrelo en Inicio › Tu buzón", "bz-" + aid,
                   tema=f"onix-bz-{aid}", abrir="/#buzon")
        return True

    def mandar_foto(self, datos, texto="", chat=None, botones=None, tipo="image/png"):
        ext = ".jpg" if tipo == "image/jpeg" else ".png"
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / (time.strftime("Pantalla %Y-%m-%d %H.%M.%S") + ext)
            ruta.write_bytes(datos)
            return self.mandar_archivo(ruta, texto)

    def mandar_voz(self, ruta, texto="", chat=None):
        """Un audio con la voz de Ónix. El iPhone no siempre abre .ogg: se pasa a .m4a si se puede."""
        with tempfile.TemporaryDirectory() as d:
            m4a = _a_m4a(ruta, Path(d) / (time.strftime("Ónix %Y-%m-%d %H.%M") + ".m4a"))
            return self.mandar_archivo(m4a or ruta, texto)

    def _recordar(self, rutas):
        tok = secrets.token_hex(3)
        self._recuerdos[tok] = list(rutas)
        for viejo in list(self._recuerdos)[:-60]:
            self._recuerdos.pop(viejo, None)
        return tok

    # ------------------------------------------------------------ lo que ve la app
    def limpiar_permisos(self):
        """Quita las tarjetas «¿Te parece?» que ya nadie espera: las de hace más de 15 min y las que Ónix ya no
        tiene abiertas (se contestaron por otro lado, se acabó el tiempo, se reinició). Antes se quedaba en Inicio
        una tarjeta vieja («Deshacer cambios de un proyecto») que ya no hacía nada al tocarla."""
        ahora = time.time()
        vivos = getattr(self.app, "permiso_evento", None) if self.app is not None else None
        for pid in list(self.permisos):
            v = self.permisos.get(pid) or {}
            if ahora - v.get("t", 0) > 15 * 60 or (isinstance(vivos, dict) and pid not in vivos):
                self.permisos.pop(pid, None)

    def estado(self, desde=0):
        """Para Inicio y el chat de la app: avisos recientes y permisos que esperan."""
        self.limpiar_permisos()
        ahora = time.time()
        avisos = [a for a in self.avisos if a["t"] > desde and ahora - a["t"] < 3 * 86400][-20:]
        return {"avisos": list(reversed(avisos)),
                "permisos": [{"id": p, **v} for p, v in sorted(self.permisos.items())]}

    def quitar_aviso(self, aid):
        self.borrar(aid)
        return "Quitado"

    def boton(self, dato, aviso_id=None):
        """Tocaste un botón de un aviso en la app. Regresa lo que se le dice (corto)."""
        app = self.app
        tipo, _, resto = str(dato or "").partition(":")
        try:
            if tipo == "permiso":
                pid, _, si = resto.partition(":")
                if not pid.isdigit():
                    return "Ese botón ya no sirve"
                ok = si == "1"
                vale = app.responder_permiso(int(pid), ok, canal="cel") if app else False
                self.cerrar_permiso(int(pid))
                r = ("Permitido" if ok else "Negado") if vale is not False else "Ya no está esperando"
            elif tipo == "rec":
                accion, _, rid = resto.partition(":")
                if accion == "p":
                    r = (app.posponer(10, rid) if app else None) or "Pospuesto 10 min"
                elif accion == "ok":
                    if app:
                        app.atender_aviso(rid)
                    r = "Listo"
                elif accion == "c":
                    n = app.agenda.cancelar(id_=rid) if app and app.agenda else 0
                    r = "Quitado" if n else "Ya no estaba"
                else:
                    r = "Ese botón ya no hace nada"
            elif tipo == "cc" and resto.startswith("cambia:"):   # plan de Claude Code: «Cambiar algo»
                pid = resto.partition(":")[2]
                vigente = app.claude_cambios(pid) if app and hasattr(app, "claude_cambios") else False
                r = "Escribe en el chat qué le cambia" if vigente else "Ya no estaba esperando"
            elif tipo == "cc":                     # permiso o pregunta de Claude Code
                si, _, pid = resto.partition(":")
                opcion = int(si[2:]) if si.startswith("op") and si[2:].isdigit() else None
                ok = si == "si" or opcion is not None
                vigente = app.responder_claude(pid, ok, opcion) if app and hasattr(app, "responder_claude") else False
                r = ("Ya no estaba esperando" if not vigente else f"Contestaste {opcion + 1}" if opcion is not None
                     else "Permitido" if ok else "Negado")
            elif tipo == "ext":                    # estudio, precios, GAMZ (los maneja app.boton_extra)
                sub, _, resto2 = resto.partition(":")
                accion, _, arg = resto2.partition(":")
                r = app.boton_extra(sub, accion, arg) if app and hasattr(app, "boton_extra") else "No se puede desde aquí"
            elif tipo == "cel":
                ok = app.probar_alarma_cel() if app and hasattr(app, "probar_alarma_cel") else False
                r = "La alarma de prueba ya salió" if ok else "No se pudo mandar, revisa el internet de la PC"
            elif tipo == "upd":
                r = app.actualizar_ahora("app") if app else "No se puede desde aquí"
            elif tipo in ("arch", "abrir"):
                tok, _, i = resto.partition(":")
                rutas = self._recuerdos.get(tok) or []
                if not (i.isdigit() and int(i) < len(rutas)):
                    return "Ese botón ya caducó, búscalo otra vez"
                ruta = rutas[int(i)]
                if tipo == "arch":
                    r = (app.mandar_archivo_cel(ruta) if app else "No se puede desde aquí") or f"{Path(ruta).name} ya está en tu buzón"
                elif Path(ruta).suffix.lower() in _EJECUTABLES:
                    r = "Programas y scripts no se abren desde el cel"
                else:
                    from nucleo import acciones as A
                    A.abrir(ruta)
                    r = "Abierto en tu PC"
            else:
                return "Ese botón ya no existe"
        except Exception as e:
            log.exception("Botón de la app %s: %s", dato, e)
            return "Algo falló, revisa la bitácora de Ónix"
        if aviso_id:                               # el botón ya se usó: el aviso queda con lo que pasó
            with self._candado:
                for a in self.avisos:
                    if a["id"] == aviso_id:
                        a["botones"], a["hecho"] = [], str(r or "Listo")[:120]
                        self._escribir()
        return str(r or "Listo")
