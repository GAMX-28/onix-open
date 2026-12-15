"""Lo que Ónix Lite sabe en cada momento: tus sesiones de Claude Code, los permisos que esperan y el uso de tu plan.

Sin ventana: la isla (lite/isla.py) solo pinta lo que sale de aquí, y las pruebas lo usan directo. Las reglas son las
mismas de la isla de Ónix (app.py: hook, revisar_sesiones_claude, quitar_sesion, permiso_claude y uso_al_dia), sin lo
que Lite no tiene: celular, voz, nube ni cerebro. Si cambia una regla allá, hay que cambiarla aquí también.
"""
import logging
import os
import threading
import time
from pathlib import Path

from nucleo import claude_sesiones as CS
from nucleo import uso as U

log = logging.getLogger("onix-lite")

SESION_SIN_ACTIVIDAD = 12 * 60  # «trabajando» sin señales en 12 min: la isla la da por pausada (como en Ónix)
OLVIDA = 3 * 3600               # una sesión sin señales en 3 h sale de la lista
EN_LA_LISTA = 6                 # cuántas sesiones enseña la isla (las más recientes)
ESPERA_PERMISO = 1780           # lo que espera un permiso; el hook de Claude Code se corta a los 1800 s
PASO_PERMISO = 1.0              # cada cuánto se revisa si Claude Code ya soltó el hook (lo contestaste en la terminal)
GRACIA_PERMISO = 1.0            # los avisos del primer segundo no cuentan como «ya lo contestaste»: llegan con el permiso
USO_FRESCO = 600                # si Claude Code dio el uso hace menos de 10 min, no se le pregunta a Anthropic
USO_MINIMO = 180                # nunca más seguido que cada 3 min: Anthropic limita mucho esa consulta
_YA_ACABO = ("completed", "failed", "killed", "cancelled", "canceled", "done")


def que_dejo_corriendo(tareas):
    """Lo que Claude Code dejó en segundo plano al contestar (background_tasks del hook Stop): «un comando»,
    «un subagente», «3 tareas». Vacío si no dejó nada."""
    vivas = [t for t in (tareas or []) if isinstance(t, dict)
             and str(t.get("status") or "running").lower() not in _YA_ACABO]
    if not vivas:
        return ""
    if len(vivas) > 1:
        return f"{len(vivas)} tareas"
    return {"shell": "un comando", "subagent": "un subagente", "teammate": "un compañero",
            "monitor": "un monitor", "workflow": "un flujo"}.get(str(vivas[0].get("type") or ""), "una tarea")


def texto_del_permiso(proyecto, herramienta, entrada):
    """(título, detalle) de la tarjeta de permiso: quién pide qué, y el comando, archivo o plan completo."""
    if herramienta == "ExitPlanMode":
        return f"Claude Code en {proyecto} terminó su plan y quiere empezar", str(entrada.get("plan") or "").strip()
    detalle = entrada.get("command") or entrada.get("file_path") or entrada.get("url") or entrada.get("pattern") or ""
    return f"Claude Code en {proyecto} quiere usar {herramienta}", " ".join(str(detalle).split())


class Estado:
    """avisar(tipo, **datos) se llama (desde cualquier hilo) cuando algo cambia: «sesiones», «permisos», «uso» o
    «aviso» (clase listo o alerta, con su texto y su versión corta, sin el nombre del proyecto)."""

    def __init__(self, avisar=None, consultar_uso=False):
        self.avisar = avisar or (lambda tipo, **datos: None)
        self.consultar_uso = consultar_uso
        self.sesiones = {}
        self._candado = threading.RLock()
        self._cerradas = {}                 # las que quitaste con la ×: no vuelven hasta que trabajen otra vez
        self._pendientes = {}               # permisos esperando respuesta, por id
        self._seq = 0
        self._enviadas = 0
        self.refrescar_uso = threading.Event()
        self.uso_urgente = False
        self.uso_fresco = 0
        self._actividad = 0                 # última señal de Claude Code (para saber si vale la pena consultar el uso)
        self.error_uso = None

    # ------------------------------------------------------------------ sesiones
    def lista(self):
        """Las sesiones para pintar, la más reciente primero."""
        with self._candado:
            todas = sorted(({**v, "id": k} for k, v in self.sesiones.items()), key=lambda v: -v.get("t", 0))
        return todas[:EN_LA_LISTA]

    def _mandar_sesiones(self):
        self._enviadas = time.time()
        self.avisar("sesiones", lista=self.lista())

    def hook(self, evento, datos):
        """Un aviso de Claude Code (lite/hook_lite.py o lite/barra_lite.py)."""
        datos = datos if isinstance(datos, dict) else {}
        if evento == "StatusLine":          # la barra de estado de Claude Code trae tu uso al día
            limites = datos.get("rate_limits") or {}
            ventanas = {}
            for clave in ("five_hour", "seven_day"):
                v = limites.get(clave)
                if isinstance(v, dict) and v.get("used_percentage") is not None:
                    ventanas[clave] = (float(v["used_percentage"]), v.get("resets_at"))
            self.uso_al_dia(ventanas)
            return
        if evento not in ("Stop", "Notification", "UserPromptSubmit", "PostToolUse", "SessionEnd"):
            return
        sid = str(datos.get("session_id") or "?")
        self._claude_siguio(sid, evento, datos.get("tool_name"))
        proyecto = Path(datos.get("cwd") or ".").name or "Claude Code"
        ahora = self._actividad = time.time()
        aviso = None
        with self._candado:
            s = self.sesiones.setdefault(sid, {"proyecto": proyecto})
            s["t"] = ahora
            self._cerradas.pop(sid, None)   # si manda avisos, está viva

            def a_trabajar():
                if s.get("estado") != "trabajando":
                    s["desde"] = ahora      # para enseñar cuánto lleva trabajando
                s["estado"] = "trabajando"
                s.pop("fondo", None)

            if evento == "SessionEnd":
                self.sesiones.pop(sid, None)
            elif evento == "UserPromptSubmit":
                a_trabajar()
            elif evento == "PostToolUse":
                if s.get("estado") == "trabajando" and ahora - self._enviadas < 20:
                    return                  # sigue igual: no hace falta repintar en cada herramienta
                a_trabajar()
            elif evento == "Stop":
                self.refrescar_uso.set()
                fondo = que_dejo_corriendo(datos.get("background_tasks"))
                if fondo:
                    # contestó pero dejó algo corriendo y Claude Code la despierta sola: todavía no terminó
                    s["estado"], s["fondo"] = "en segundo plano", fondo
                else:
                    s["estado"] = "terminó"
                    s.pop("fondo", None)
                    aviso = ("listo", f"Claude terminó en {proyecto}", "Claude terminó")
            elif evento == "Notification":
                mensaje = str(datos.get("message") or "")
                espera_que_escribas = (datos.get("notification_type") == "idle_prompt"
                                       or "waiting for your input" in mensaje.lower())
                if espera_que_escribas:
                    self._soltar_permisos(sid)
                if espera_que_escribas and s.get("estado") in ("terminó", "trabajando", "en pausa", None):
                    # trabajando + «esperando» = la paraste con Esc (Claude Code no manda Stop): ya no trabaja
                    s["estado"] = "en pausa" if s.get("estado") == "trabajando" else (s.get("estado") or "terminó")
                else:
                    s["estado"] = "te necesita"
                    # si es por un permiso, su tarjeta ya avisó hace unos segundos: no se avisa dos veces
                    if not any(p["sid"] == sid and p["ok"] is None for p in self._pendientes.values()):
                        aviso = ("alerta", f"{proyecto} te espera", "Una sesión te espera")
            limite = time.time() - OLVIDA
            self.sesiones = {k: v for k, v in self.sesiones.items() if v.get("t", 0) > limite}
        self._mandar_sesiones()
        if aviso:
            self.avisar("aviso", clase=aviso[0], texto=aviso[1], corto=aviso[2])

    def revisar_sesiones(self, mi_pid=None):
        """Lee el historial de Claude Code para saber qué sesiones hay aunque hayan empezado antes de abrir Lite (los
        hooks solo avisan de lo que pasa después). Regresa cuántas encontró."""
        try:
            halladas = CS.escanear()
            vivos = CS.claude_code_abiertos(mi_pid or os.getpid()) if (halladas or self.sesiones) else None
        except Exception as e:
            log.warning("Sesiones de Claude Code: %s", e)
            return 0
        abierto = None if vivos is None else vivos > 0
        cambio = False
        with self._candado:
            for sid, h in halladas.items():
                if sid in self._cerradas and h["t"] <= self._cerradas[sid] + 5:
                    continue                # sigue en el historial, pero ya la quitaste
                if abierto is False and h["estado"] == "trabajando":
                    h["estado"] = "en pausa"            # no hay ningún Claude Code abierto: se cerró a media tarea
                s = self.sesiones.get(sid)
                if s and s.get("t", 0) >= h["t"] - 2:
                    continue                # el hook es igual o más nuevo (sabe si te necesita)
                if s and s.get("estado") == "trabajando" and h["estado"] == "trabajando":
                    h["desde"] = s.get("desde", h["desde"])
                if not s or s.get("estado") != h["estado"]:
                    cambio = True
                self.sesiones[sid] = {**(s or {}), **h}
            if vivos is not None:
                # más sesiones que Claude Code abiertos: quedan las más recientes, una por cada uno abierto
                orden = sorted(self.sesiones.items(), key=lambda kv: kv[1].get("t", 0), reverse=True)
                for sid, _ in orden[vivos:]:
                    self.sesiones.pop(sid, None)
                    self._cerradas[sid] = time.time()
                    cambio = True
            limite = time.time() - OLVIDA
            antes = len(self.sesiones)
            self.sesiones = {k: v for k, v in self.sesiones.items() if v.get("t", 0) > limite}
            cambio = cambio or len(self.sesiones) != antes
            if len(self._cerradas) > 200:
                for k in sorted(self._cerradas, key=self._cerradas.get)[:100]:
                    self._cerradas.pop(k, None)
        if cambio:
            self._mandar_sesiones()
        return len(halladas)

    def quitar_sesion(self, sid):
        """La × de una sesión: se quita de la lista hasta que vuelva a trabajar. Se puede con las que ya terminaron,
        las que están en pausa y las que te esperan; no con la que trabaja de verdad (dio señales hace menos de
        12 min) ni con la que dejó algo corriendo. Regresa si la quitó."""
        with self._candado:
            s = self.sesiones.get(sid)
            if not s or s.get("estado") == "en segundo plano":
                return False
            if s.get("estado") == "trabajando" and time.time() - s.get("t", 0) < SESION_SIN_ACTIVIDAD:
                return False
            self.sesiones.pop(sid, None)
            self._cerradas[sid] = time.time()
        self._soltar_permisos(sid)          # si te estaba esperando, su tarjeta de permiso se va con ella
        self._mandar_sesiones()
        return True

    def quitar_las_que_acabaron(self):
        """Quita de un jalón todas las que se pueden quitar (las que trabajan se quedan). Regresa cuántas quitó."""
        with self._candado:
            ids = list(self.sesiones)
        return sum(1 for sid in ids if self.quitar_sesion(sid))

    # ------------------------------------------------------------------ permisos
    def permisos(self):
        """Las tarjetas de permiso que siguen esperando, la más vieja primero."""
        with self._candado:
            return [{"id": pid, "titulo": p["titulo"], "detalle": p["detalle"], "plan": p["plan"],
                     "proyecto": p["proyecto"]}
                    for pid, p in sorted(self._pendientes.items(), key=lambda kv: kv[1]["t"])
                    if p["ok"] is None and not p["en_terminal"] and not p["quitado"]]

    def pedir_permiso(self, d, sigue=None, espera=ESPERA_PERMISO):
        """Hook PermissionRequest de Claude Code: se queda esperando hasta que contestes en la isla, contestes en la
        terminal (Claude Code corta el hook: «sigue» regresa False) o se acabe el tiempo. Claude Code enseña su
        pregunta en la terminal al mismo tiempo y gana la primera respuesta.
        Regresa (decisión, mensaje, entrada): decisión «allow», «deny» o None (lo contestas en la terminal)."""
        d = d if isinstance(d, dict) else {}
        proyecto = Path(d.get("cwd") or ".").name or "Claude Code"
        herramienta = str(d.get("tool_name") or "?")
        entrada = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
        sid = str(d.get("session_id") or "?")
        self._actividad = time.time()
        with self._candado:
            s = self.sesiones.setdefault(sid, {"proyecto": proyecto})
            s["estado"], s["t"] = "te necesita", time.time()
            self._cerradas.pop(sid, None)
        self._mandar_sesiones()
        if herramienta == "AskUserQuestion":
            # una pregunta con opciones se contesta en la terminal: la isla solo avisa que te espera
            self.avisar("aviso", clase="alerta", texto=f"{proyecto}: Claude te hizo una pregunta",
                        corto="Claude te hizo una pregunta")
            return None, None, None
        es_plan = herramienta == "ExitPlanMode" and isinstance(entrada.get("plan"), str)
        titulo, detalle = texto_del_permiso(proyecto, herramienta, entrada)
        ev = threading.Event()
        with self._candado:
            if es_plan:
                # un plan nuevo de la misma sesión: el aviso del plan anterior ya no vale
                for viejo in self._pendientes.values():
                    if viejo["sid"] == sid and viejo["plan"] and viejo["ok"] is None:
                        viejo["en_terminal"] = True
                        viejo["ev"].set()
            self._seq += 1
            pid = f"{int(time.time()) % 100000}{self._seq}"
            self._pendientes[pid] = {"ev": ev, "ok": None, "sid": sid, "herramienta": herramienta, "t": time.time(),
                                     "en_terminal": False, "quitado": False, "titulo": titulo, "detalle": detalle,
                                     "plan": es_plan, "proyecto": proyecto}
        log.info("Claude Code pide permiso en %s (%s)", proyecto, herramienta)
        self.avisar("permisos", lista=self.permisos())
        self.avisar("aviso", clase="alerta", texto=f"{proyecto}: falta tu permiso", corto="Falta tu permiso")
        fin = time.time() + espera
        try:
            while time.time() < fin:
                if ev.wait(PASO_PERMISO):
                    break
                if sigue is not None and not sigue():       # Claude Code soltó el hook: ya lo contestaste allá
                    self._pendientes[pid]["en_terminal"] = True
                    break
            p = self._pendientes.get(pid, {})
            ok, en_terminal = p.get("ok"), p.get("en_terminal")
        finally:
            with self._candado:
                self._pendientes.pop(pid, None)
            self.avisar("permisos", lista=self.permisos())
        if en_terminal or ok is None:
            return None, None, None
        log.info("Permiso de Claude Code %s en la isla", "dado" if ok else "negado")
        if ok and es_plan:
            # desde Claude Code 2.1.199 un «allow» pelón en un plan se ignora: hay que regresarle el mismo plan
            return "allow", None, dict(entrada)
        return ("allow", "Aprobado en la isla de Ónix Lite", None) if ok else \
               ("deny", "Negado en la isla de Ónix Lite", None)

    def contestar_permiso(self, pid, ok):
        """Permitir o Negar en la isla. Regresa si ese permiso seguía esperando."""
        with self._candado:
            p = self._pendientes.get(pid)
            if not p or p["ok"] is not None or p["en_terminal"]:
                return False
            p["ok"] = bool(ok)
            p["ev"].set()
        return True

    def quitar_permiso(self, pid):
        """«Quitar aviso»: la tarjeta se va de la isla sin contestar; la pregunta se queda en la terminal."""
        with self._candado:
            p = self._pendientes.get(pid)
            if not p:
                return False
            p["quitado"] = True
        self.avisar("permisos", lista=self.permisos())
        return True

    def _claude_siguio(self, sid, evento, herramienta):
        """Llegó otro aviso de esa sesión: si tenía un permiso esperando, ya lo contestaste en la terminal (Claude
        siguió, se paró o le escribiste). El aviso de «necesita permiso» no cuenta: llega a los segundos."""
        if evento not in ("PostToolUse", "Stop", "UserPromptSubmit", "SessionEnd"):
            return
        with self._candado:
            for p in self._pendientes.values():
                if p["sid"] != sid or p["ok"] is not None or time.time() - p["t"] < GRACIA_PERMISO:
                    continue
                if evento == "PostToolUse" and p["herramienta"] != herramienta and time.time() - p["t"] < 10:
                    continue                # otra herramienta que corría junto: la pregunta sigue abierta
                p["en_terminal"] = True
                p["ev"].set()

    def _soltar_permisos(self, sid):
        """Esa sesión ya no espera ningún permiso: los avisos que quedaran de ella se quitan."""
        with self._candado:
            for p in self._pendientes.values():
                if p["sid"] == sid and p["ok"] is None and time.time() - p["t"] > GRACIA_PERMISO:
                    p["en_terminal"] = True
                    p["ev"].set()

    # ------------------------------------------------------------------ uso del plan
    def uso(self):
        """El último uso que se sabe (del disco, con las ventanas que ya se reiniciaron en 0), o {}."""
        return U.leer_cache() or {}

    def uso_al_dia(self, ventanas):
        """{"five_hour": (porcentaje, reinicio), "seven_day": (...)} que Claude Code dio gratis en su barra de estado."""
        if not ventanas:
            return
        datos = U.leer_cache() or {"sesion": None, "semana": None, "error": None}
        bajo = False
        for clave, (pct, reinicia) in ventanas.items():
            k = "sesion" if clave == "five_hour" else "semana"
            previo, nuevo = datos.get(k) or {}, round(max(0.0, min(100.0, float(pct))))
            misma = bool(previo.get("reinicia") and reinicia and abs(float(previo["reinicia"]) - float(reinicia)) < 120)
            if misma and previo.get("usado") is not None and nuevo < previo["usado"]:
                # en la misma ventana el uso casi nunca baja: es otra sesión con un dato viejo o te reiniciaron el
                # límite. Se confirma con Anthropic y gana lo que diga
                bajo = True
                continue
            datos[k] = {"usado": nuevo, "reinicia": float(reinicia) if reinicia else previo.get("reinicia")}
        datos["t"], datos["error"] = time.time(), None
        self.error_uso = None
        if bajo:
            self.uso_urgente = True
            self.refrescar_uso.set()
        else:
            self.uso_fresco = time.time()
        U.guardar_cache(datos)
        self.avisar("uso", datos=datos)

    def pedir_uso_ya(self):
        """Abriste la isla: si el dato ya está viejo, se pregunta de una vez (el bucle cuida el mínimo de 3 min)."""
        if time.time() - self.uso_fresco > 300:
            self.uso_urgente = True
            self.refrescar_uso.set()

    def consultar_uso_una_vez(self):
        """Le pregunta a Anthropic tu uso. Regresa los segundos que hay que esperar antes de volver a preguntar
        (None si no dijo nada). Deja el resultado en el disco y avisa a la isla."""
        uso = U.leer_uso()
        reintentar = uso.pop("reintentar", None)
        if uso.get("sesion") or uso.get("semana"):
            self.uso_fresco, self.error_uso = time.time(), None
            self.avisar("uso", datos=uso)
        else:
            # un 429 u otro error pasajero: se queda lo último bueno y la isla dice de cuándo es
            self.error_uso = None if reintentar else uso.get("error")
            self.avisar("uso", datos={**self.uso(), "error": self.error_uso})
        return reintentar

    def bucle_uso(self, parar):
        """El uso del plan. Casi siempre llega solo por la barra de estado de Claude Code; aquí solo se le pregunta a
        Anthropic cuando no hay dato, cuando Claude Code trabajó y el dato ya tiene más de 10 min, o al abrir la isla."""
        self.avisar("uso", datos=self.uso())
        limitado = 0                        # cuántos «429» seguidos
        ultima = 0
        if parar.wait(15):                  # que no choque con el arranque de Claude Code
            return
        while not parar.is_set():
            espera = 300
            hay_dato = bool(self.uso().get("sesion") or self.uso().get("semana"))
            hace_falta = (self.uso_urgente or not hay_dato
                          or (self._actividad > self.uso_fresco and time.time() - self.uso_fresco > USO_FRESCO))
            if self.consultar_uso and hace_falta and time.time() - ultima >= (60 if self.uso_urgente else USO_MINIMO):
                ultima = time.time()
                try:
                    reintentar = self.consultar_uso_una_vez()
                except Exception as e:
                    log.warning("Uso de Claude: %s", e)
                    reintentar = None
                if reintentar:
                    limitado += 1
                    espera = max(min(reintentar, 900), min(600, 240 * limitado))
                else:
                    limitado = 0
            else:
                self.avisar("uso", datos={**self.uso(), "error": self.error_uso})    # las ventanas que se reiniciaron
            self.refrescar_uso.clear()
            self.uso_urgente = False
            if self.refrescar_uso.wait(espera) and not self.uso_urgente and not parar.is_set():
                parar.wait(20)              # Claude acaba de contestar: su barra de estado llega en segundos

    def bucle_sesiones(self, parar):
        """Al abrir revisa de una vez; luego cada minuto, por si algo se le pasó a los hooks."""
        self.revisar_sesiones()
        self._mandar_sesiones()
        while not parar.wait(60):
            self.revisar_sesiones()
            self._mandar_sesiones()         # aunque nada cambie: los «hace 3 min» de la isla se ponen al día
