"""El Walkie en la gomita de tu compu: cuando un amigo te manda una nota de voz, sale en la isla con su nombre;
la oyes ahí mismo, le contestas con el micro de la compu o la dejas para luego. Se puede silenciar (en la isla o en
App › Ajustes › Avisos); silenciado, las notas siguen llegando al Pin y a la app como siempre.

Solo sale en la compu que estás usando (la que tocaste en los últimos 10 minutos): si tienes la PC y la Mac
prendidas, no te suenan las dos.

La isla manda {"tipo": "walkie", "accion": oir|contestar|mandar|cancelar|luego|silenciar}; esto le contesta con
{"tipo": "walkie", "accion": nuevo|sonando|oida|grabando|nivel|enviado|error|fin|silencio}.
"""
import logging
import sys
import threading
import time

log = logging.getLogger("onix")

MAX_SEG = 60            # una nota de voz: hasta un minuto (como en el Pin)
ACTIVA_SEG = 600        # «la compu que estás usando»: la tocaste en los últimos 10 minutos


class WalkiePC:
    def __init__(self, cerebro, sin_usar=None):
        self.c = cerebro
        self.sin_usar = sin_usar        # segundos desde que tocaste la compu (app.segundos_sin_usar_pc)
        self.cola = []                  # notas por oír en la isla (la más vieja primero)
        self.vistas = set()             # ids que ya salieron en la isla (no se repiten)
        self._grabando = None           # {"para", "nombre", "pcm": [], "t0", "parar": Event}
        self.actual = None              # la nota que se ve en la isla (aunque ya la hayas oído: para contestarle)
        self._sonando = None            # proceso/alias de lo que suena
        self._candado = threading.Lock()
        self._arranque = time.time()

    # ------------------------------------------------------------ ajustes
    def silenciado(self):
        return bool((self.c.cfg.get("walkie_pc") or {}).get("silencio"))

    def silenciar(self, si):
        d = dict(self.c.cfg.get("walkie_pc") or {})
        d["silencio"] = bool(si)
        guardar = getattr(self.c, "_guardar_config", None)
        if guardar:
            guardar("walkie_pc", d)
        else:
            self.c.cfg["walkie_pc"] = d
        log.info("Walkie en la compu: %s", "silenciado" if si else "con sonido")
        self._isla("silencio", valor=bool(si))
        if si:
            self.cola = []
            self._isla("fin")

    # ------------------------------------------------------------ llegan notas (desde pin._walkie_al_dia)
    def al_dia(self, pendientes):
        """Las notas sin oír que trae la nube. Las nuevas salen en la isla; las que ya oíste en otro lado se quitan."""
        ids = {p["id"] for p in pendientes}
        antes = [p["id"] for p in self.cola]
        self.cola = [p for p in self.cola if p["id"] in ids]
        if self.cola and antes and self.cola[0]["id"] != antes[0]:
            self._mostrar()                              # la que se veía ya la oíste en el Pin o la app
        elif antes and not self.cola:
            self._isla("fin")
        nuevas = [p for p in pendientes if p["id"] not in self.vistas]
        for p in nuevas:
            self.vistas.add(p["id"])
        # las que ya estaban cuando arrancó Ónix (de hace rato) no saltan todas de golpe: solo las de los últimos 10 min
        nuevas = [p for p in nuevas if (p.get("t") or time.time()) > time.time() - 600]
        if not nuevas or self.silenciado() or not self._la_estas_usando():
            return
        self.cola.extend(nuevas)
        log.info("Walkie: nota de %s en la isla", nuevas[-1]["nombre"])
        self._mostrar(sonido=True)

    def _la_estas_usando(self):
        try:
            return self.sin_usar is None or self.sin_usar() < ACTIVA_SEG
        except Exception:
            return True

    def _mostrar(self, sonido=False):
        if not self.cola:
            self.actual = None
            return self._isla("fin")
        p = self.cola[0]
        self.actual = p
        self._isla("nuevo", nota={"id": p["id"], "nombre": p["nombre"], "color": p.get("color") or "#B8A1FF",
                                  "dur": round(p.get("dur") or 0), "t": p.get("t") or time.time(),
                                  "forma": p.get("forma")},
                   cola=len(self.cola) - 1, sonido=sonido)
        if not p.get("forma"):
            threading.Thread(target=self._forma, args=(p,), daemon=True).start()

    BARRAS = 40

    def _forma(self, p):
        """La forma de verdad de la nota (qué tan fuerte suena en cada pedacito), para dibujarla en la isla."""
        pin = getattr(self.c, "pin", None)
        if not pin:
            return
        try:
            mp3 = pin.walkie_audio(p["id"])
            import io
            import av
            import numpy as np
            tramos = []
            with av.open(io.BytesIO(mp3), "r") as ent:
                for fr in ent.decode(audio=0):
                    x = fr.to_ndarray()
                    tramos.append(x.reshape(-1).astype(np.float32) if x.dtype.kind == "f" else x.reshape(-1).astype(np.float32) / 32768.0)
            x = np.concatenate(tramos) if tramos else np.zeros(1, np.float32)
            n = self.BARRAS
            cortes = np.array_split(x[: len(x) // n * n] if len(x) >= n else np.pad(x, (0, n - len(x))), n)
            rms = np.array([float(np.sqrt(np.mean(c * c))) for c in cortes])
            tope = float(np.percentile(rms, 97)) or 1.0
            forma = [int(round(min(1.0, r / tope) * 100)) for r in rms]
            p["forma"] = forma
            if self.actual and self.actual["id"] == p["id"]:
                self._isla("forma", id=p["id"], forma=forma)
        except Exception as e:
            log.debug("Walkie, forma de la nota: %s", e)

    def _isla(self, accion, **datos):
        try:
            self.c.puente.enviar(tipo="walkie", accion=accion, **datos)
        except Exception as e:
            log.debug("Walkie, isla: %s", e)

    # ------------------------------------------------------------ lo que tocas en la isla
    def _nota(self, nid):
        """La nota de ese id: en la cola, o la que se está viendo (ya oída, pero todavía en la isla)."""
        p = next((x for x in self.cola if x["id"] == nid), None)
        if not p and self.actual and (not nid or self.actual["id"] == nid):
            p = self.actual
        return p or (self.cola[0] if self.cola else None)

    def accion(self, datos):
        a = str(datos.get("accion") or "")
        nid = str(datos.get("id") or "")
        log.info("Walkie en la isla: %s %s", a, nid[:8])
        if a == "silenciar":
            return self.silenciar(bool(datos.get("valor", True)))
        if a == "luego":                                   # se queda en el Pin y en la app, aquí se quita
            self.cola = [p for p in self.cola if p["id"] != nid] if nid else self.cola[1:]
            if self.actual and self.actual["id"] == nid:
                self.actual = None
            return self._mostrar()
        if a == "oir":
            p = self._nota(nid)
            if p:
                threading.Thread(target=self._oir, args=(p,), daemon=True).start()
            return
        if a == "contestar":
            p = self._nota(nid)
            if not p:
                log.info("Walkie en la isla: no sé a quién contestarle (%s)", nid[:8])
                return self._isla("error", texto="Ya no tengo esa nota, ábrela en la app")
            threading.Thread(target=self._grabar, args=(p["de"], p["nombre"]), daemon=True).start()
            return
        if a == "mandar" and self._grabando:
            self._grabando["parar"].set()
            return
        if a == "cancelar":
            if self._grabando:
                self._grabando["cancelar"] = True
                self._grabando["parar"].set()
            self._callar()

    # ------------------------------------------------------------ oír
    def _oir(self, p):
        pin = getattr(self.c, "pin", None)
        if not pin:
            return self._isla("error", texto="El Walkie no está listo")
        try:
            mp3 = pin.walkie_audio(p["id"])
        except Exception as e:
            log.info("Walkie, bajar nota: %s", e)
            return self._isla("error", texto="No pude bajar la nota")
        if not mp3:
            return self._isla("error", texto="Esa nota ya no está")
        ruta = pin.carpeta / f"walkie_{p['id']}.mp3"
        dur = max(1, round(p.get("dur") or 0))
        self._isla("sonando", id=p["id"], dur=dur)
        oido = getattr(self.c, "oido", None)
        if oido:
            oido.silenciado = True                        # que Ónix no tome la nota como si le hablaras
        try:
            self._tocar(ruta)
        except Exception as e:
            log.info("Walkie, oír en la compu: %s", e)
            self._isla("error", texto="No pude ponerla")
        finally:
            if oido:
                oido.silenciado = False
        try:
            pin.walkie_oido(p["id"])                      # en el Pin y la app ya sale como oída
        except Exception as e:
            log.info("Walkie, marcar oída: %s", e)
        self.cola = [x for x in self.cola if x["id"] != p["id"]]
        self.actual = p
        self._isla("oida", id=p["id"], cola=len(self.cola))

    def _tocar(self, ruta):
        if sys.platform == "darwin":
            import subprocess
            proc = subprocess.Popen(["afplay", str(ruta)])
            self._sonando = proc
            try:
                proc.wait(timeout=MAX_SEG + 10)
            finally:
                self._sonando = None
            return
        import ctypes
        winmm = ctypes.windll.winmm
        alias = f"walkie{time.time_ns() % 1000000}"
        buf = ctypes.create_unicode_buffer(256)
        if winmm.mciSendStringW(f'open "{ruta}" type mpegvideo alias {alias}', buf, 255, 0):
            raise RuntimeError("no pude abrir el audio")
        self._sonando = alias
        try:
            winmm.mciSendStringW(f"play {alias}", buf, 255, 0)
            fin = time.time() + MAX_SEG + 10
            while self._sonando == alias and time.time() < fin:
                winmm.mciSendStringW(f"status {alias} mode", buf, 255, 0)
                if buf.value != "playing":
                    break
                time.sleep(0.05)
        finally:
            winmm.mciSendStringW(f"stop {alias}", None, 0, 0)
            winmm.mciSendStringW(f"close {alias}", None, 0, 0)
            self._sonando = None

    def _callar(self):
        s, self._sonando = self._sonando, None
        if s is None:
            return
        try:
            if hasattr(s, "terminate"):
                s.terminate()
        except Exception:
            pass

    # ------------------------------------------------------------ contestar con el micro de la compu
    def _grabar(self, para, nombre):
        with self._candado:
            if self._grabando:
                return
            g = {"para": para, "nombre": nombre, "pcm": [], "t0": time.time(), "parar": threading.Event(),
                 "cancelar": False}
            self._grabando = g
        self._callar()
        oido = getattr(self.c, "oido", None)
        if oido:
            oido.silenciado = True
        try:
            import numpy as np
            import sounddevice as sd
        except ImportError:
            self._grabando = None
            if oido:
                oido.silenciado = False
            return self._isla("error", texto="Falta el micro (sounddevice)")
        nivel = [0.0]

        def entra(datos, frames, tiempo, estado):
            g["pcm"].append(bytes(datos))
            try:
                x = np.frombuffer(datos, dtype=np.int16).astype(np.float32)
                nivel[0] = min(1.0, float(np.sqrt(np.mean(x * x))) / 6000.0)
            except Exception:
                pass
        self._isla("grabando", nombre=nombre, seg=0)
        log.info("Walkie: grabando con el micro de la compu para %s", nombre)
        try:
            with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16", blocksize=1600, callback=entra):
                while not g["parar"].wait(0.12):
                    seg = time.time() - g["t0"]
                    self._isla("nivel", v=round(nivel[0], 3), seg=round(seg, 1))
                    if seg >= MAX_SEG:
                        break
        except Exception as e:
            log.warning("Walkie, micro de la compu: %s", e, exc_info=True)
            self._grabando = None
            if oido:
                oido.silenciado = False
            return self._isla("error", texto="No pude usar el micro")
        finally:
            if oido:
                oido.silenciado = False
        self._grabando = None
        if g["cancelar"]:
            return self._mostrar()
        pcm = b"".join(g["pcm"])
        pin = getattr(self.c, "pin", None)
        try:
            r = pin.walkie_mandar(para, pcm) if pin else {"ok": False, "error": "El Walkie no está listo"}
        except Exception as e:
            r = {"ok": False, "error": str(e)}
        if not r.get("ok"):
            log.warning("Walkie, mandar desde la compu: %s", r.get("error"))
            return self._isla("error", texto=r.get("error") or "No pude mandarla")
        log.info("Walkie: nota de %.1f s mandada a %s desde la compu", len(pcm) / 32000, nombre)
        self._isla("enviado", nombre=nombre)
        threading.Timer(2.5, self._mostrar).start()
