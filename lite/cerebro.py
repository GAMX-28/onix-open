"""Lo que la isla de Ónix cree que es «el cerebro», en chiquito: solo lo de Claude.

La isla (ui/index.html) le habla a Python con mensajes y espera otros de regreso. En Ónix eso lo atiende Cerebro, en
app.py, con todo lo demás. Aquí lo atiende esta clase con lo único que Lite sabe (lite/estado.py): las sesiones de
Claude Code, los permisos y el uso del plan. Los mensajes son los mismos, así la página no nota la diferencia.

Lo que Lite no tiene (escribirle una orden, recordatorios, notas, el Walkie, abrir ajustes, actualizar) se esconde con
ESCONDER, que se le pone a la página al cargar. ui/index.html no se toca.
"""
import json
import logging
import threading
import time

from PySide6.QtCore import QObject, Signal, Slot

from lite import guardar_ajustes

log = logging.getLogger("onix-lite")

COLORES_GOMITA = ("lila", "orquidea", "chicle", "perla")
LUGARES = ("arriba-izquierda", "arriba-centro", "arriba-derecha", "centro-izquierda", "centro-derecha",
           "abajo-izquierda", "abajo-centro", "abajo-derecha")
EN_LA_ISLA = 4                  # las sesiones que enseña la isla de Ónix
DETALLE_MAXIMO = 120            # lo que cabe del comando en la tarjeta de permiso de la isla (lo mismo que en Ónix)
USO_VIEJO = 480                 # s: a partir de aquí la isla dice de cuándo es el dato

# Lo que no es de Lite, fuera: la respuesta de Ónix, recordatorios, notas, el Walkie, el cuadro de «Escribe una orden»
# y los botones de ajustes y de actualizar. Se queda la gomita, el uso, Claude Code, los permisos y el menú de mover,
# color, fondo y rayas de uso.
ESCONDER = """
(function () {
  if (document.getElementById("onix-lite")) return;
  var estilo = document.createElement("style");
  estilo.id = "onix-lite";
  estilo.textContent = "#secResp, #secPend, #secNotas, #walkie, #btnMenu, #btnActualizar, " +
                       "#panel > .seccion:last-child { display: none !important; }";
  document.head.appendChild(estilo);
  document.body.classList.add("lite");
})();
"""


class Puente(QObject):
    """JS <-> Python, con las mismas señales que el Puente de Ónix (la ventana de la isla se conecta a ellas)."""
    a_js = Signal(str)
    pedir_tamano = Signal(bool, int)
    pedir_caja = Signal(str)
    pedir_frente = Signal()
    pedir_isla_frente = Signal()
    pedir_vidrio = Signal(object)
    pedir_mover = Signal(str)
    de_estado = Signal(str, object)      # lo que avisa Estado desde sus hilos, ya en el hilo de la ventana

    def __init__(self, cerebro):
        super().__init__()
        self.cerebro = cerebro
        self.de_estado.connect(cerebro.llego)

    def enviar(self, **datos):
        self.a_js.emit(json.dumps(datos, ensure_ascii=False))

    @Slot(str)
    def desde_js(self, mensaje):
        try:
            datos = json.loads(mensaje)
        except ValueError:
            return
        if not isinstance(datos, dict):
            return
        tipo = datos.get("tipo")
        c = self.cerebro
        if tipo == "expandir":
            self.pedir_tamano.emit(bool(datos.get("valor")), int(datos.get("alto") or 0))
        elif tipo == "caja":                     # lo que se ve de la isla, medido por la página
            self.pedir_caja.emit(json.dumps(datos))
        elif tipo == "vidrio":
            self.pedir_vidrio.emit(datos.get("f") or [])
        elif tipo == "diag":
            log.info("Isla: zoom %s, escala de pantalla %s, ventana %sx%s", datos.get("z"), datos.get("dpr"),
                     datos.get("iw"), datos.get("ih"))
        elif tipo == "permiso":
            c.contestar_permiso(datos.get("id"), bool(datos.get("ok")))
        elif tipo == "permiso_quitar":           # «Quitar aviso»: la pregunta se queda en la terminal
            c.quitar_permiso(datos.get("id"))
        elif tipo == "permiso_ocultar":          # picaste fuera de la isla: la tarjeta se guarda y sigue esperando
            c.ocultar_permiso(datos.get("id"))
        elif tipo == "refrescar_uso":            # le picaste a la gomita
            c.estado_cc.uso_urgente = bool(datos.get("urgente"))
            c.estado_cc.refrescar_uso.set()
        elif tipo == "sesion_quitar":            # la × de una sesión
            c.estado_cc.quitar_sesion(str(datos.get("id", "")))
        elif tipo == "color":
            c.cambiar_color(str(datos.get("color", "")))
        elif tipo == "fondo":
            c.cambiar_fondo(str(datos.get("fondo", "")))
        elif tipo == "uso_isla":
            c.cambiar_uso_isla(bool(datos.get("prender")))
        elif tipo == "mover":
            c.mover_isla(str(datos.get("pos", "")))
        elif tipo == "listo":
            c.al_arrancar()
        # lo demás (órdenes, hablar, ajustes, notas…) es de Ónix completo: aquí no hace nada


class Cerebro:
    def __init__(self, estado, cfg, correr_js=None):
        self.estado_cc = estado
        self.cfg = cfg
        self.correr_js = correr_js or (lambda js: None)    # lo pone onix_lite.py: corre JS en la página de la isla
        self.puente = Puente(self)
        self.vidrio_nativo = False       # los pone la ventana cuando logra el vidrio del sistema
        self.vidrio_tipo = ""
        self._tarjetas = {}              # id de la tarjeta en la isla (entero) -> permiso de Estado
        self._seq = 0
        self._vigilando_claude = False   # con este nombre lo busca la ventana de la isla para saber si ya arrancó
        self.parar = threading.Event()
        estado.avisar = lambda tipo, **datos: self.puente.de_estado.emit(tipo, datos)

    # ------------------------------------------------------------------ lo que pide la ventana de la isla
    def al_arrancar(self):
        """La página ya cargó (o se volvió a cargar): se le dice quién es, cómo se ve y lo que hay ahorita."""
        self.correr_js(ESCONDER)
        # «atajo» no puede ir vacío: la página lo parte para escribirlo bonito y con una cadena vacía truena
        self.puente.enviar(tipo="config", nombre="Ónix", atajo="f13", posicion=self.cfg.get("posicion", "arriba-centro"))
        self.aplicar_apariencia()
        if not self._vigilando_claude:
            self._vigilando_claude = True
            for bucle in (self.estado_cc.bucle_sesiones, self.estado_cc.bucle_uso):
                threading.Thread(target=bucle, args=(self.parar,), name=f"lite-{bucle.__name__}", daemon=True).start()
        else:
            self.llego("sesiones", {"lista": self.estado_cc.lista()})
            self.llego("uso", {"datos": self.estado_cc.uso()})
            for n, p in list(self._tarjetas.items()):
                self.puente.enviar(tipo="permiso", id=n, texto=self._texto(p), cc=True)

    def color_gomita(self):
        c = self.cfg.get("color_isla", "lila")
        return c if c in COLORES_GOMITA else "lila"

    def aplicar_apariencia(self):
        self.puente.enviar(tipo="apariencia", tema=self.cfg.get("tema", "oscuro"),
                           tamano=self.cfg.get("tamano", "mediano"), mostrar="siempre", color=self.color_gomita(),
                           fondo="negro" if self.cfg.get("fondo_isla") == "negro" else "vidrio",
                           uso=bool(self.cfg.get("uso_isla", True)), discreta=False,
                           vidrio=bool(self.vidrio_nativo), vidrio_tipo=self.vidrio_tipo or "")

    def estado(self, valor, texto=None):
        """El ánimo de la gomita (idle, feliz, alerta…) y lo que dice la barra."""
        self.puente.enviar(tipo="estado", valor=valor, texto=texto)

    # ------------------------------------------------------------------ lo que avisa Estado
    def llego(self, tipo, datos):
        if tipo == "sesiones":
            self.puente.enviar(tipo="sesiones", lista=(datos.get("lista") or [])[:EN_LA_ISLA])
        elif tipo == "uso":
            self.puente.enviar(tipo="uso", **self._uso_para_la_isla(datos.get("datos") or {}))
        elif tipo == "permisos":
            self._tarjetas_al_dia(datos.get("lista") or [])
        elif tipo == "aviso":
            alerta = datos.get("clase") == "alerta"
            self.estado("alerta" if alerta else "feliz", datos.get("texto") or "")
            self.puente.enviar(tipo="aviso", clase="alerta" if alerta else "listo")

    def _uso_para_la_isla(self, uso, ahora=None):
        """El uso como lo espera la página, con una nota que sí aplica a Lite cuando no hay dato o ya es viejo (la de
        la página habla de la consulta a Anthropic, que aquí viene apagada)."""
        ahora = ahora or time.time()
        m = {k: uso.get(k) for k in ("sesion", "semana", "modelo", "modelo_nombre", "t")}
        nota = uso.get("error")
        if not nota and not self.estado_cc.consultar_uso:
            if not (m["sesion"] or m["semana"]):
                nota = "Se ve en cuanto Claude Code conteste algo en una sesión nueva"
            elif m["t"] and ahora - float(m["t"]) > USO_VIEJO:
                minutos = int((ahora - float(m["t"])) // 60)
                hace = f"{minutos} min" if minutos < 60 else f"{minutos // 60} h {minutos % 60:02d} min"
                nota = f"Dato de hace {hace}, se pone al día cuando Claude Code conteste"
        m["error"] = nota
        return m

    @staticmethod
    def _texto(p):
        """«Claude Code en onix quiere usar Bash: git status», como la tarjeta de Ónix."""
        corto = "" if p.get("plan") else str(p.get("detalle") or "")[:DETALLE_MAXIMO]
        return p["titulo"] + (f": {corto}" if corto else "")

    def _tarjetas_al_dia(self, lista):
        vivos = {p["id"]: p for p in lista}
        for n, p in list(self._tarjetas.items()):
            if p["id"] not in vivos:
                del self._tarjetas[n]
                self.puente.enviar(tipo="permiso_fin", id=n)
        puestos = {p["id"] for p in self._tarjetas.values()}
        for pid, p in vivos.items():
            if pid not in puestos:
                self._seq += 1
                self._tarjetas[self._seq] = p
                self.puente.enviar(tipo="permiso", id=self._seq, texto=self._texto(p), cc=True)

    # ------------------------------------------------------------------ lo que contesta la isla
    def _permiso(self, n):
        try:
            return self._tarjetas.get(int(n))
        except (TypeError, ValueError):
            return None

    def contestar_permiso(self, n, ok):
        p = self._permiso(n)
        return bool(p) and self.estado_cc.contestar_permiso(p["id"], ok)

    def quitar_permiso(self, n):
        p = self._permiso(n)
        if not p or not self.estado_cc.quitar_permiso(p["id"]):
            self.puente.enviar(tipo="permiso_fin", id=n)       # ya no existe: que no se quede pintado
            return False
        self.estado("idle", f"Claude te espera en {p.get('proyecto') or 'Claude Code'}")
        return True

    def ocultar_permiso(self, n):
        p = self._permiso(n)
        if p:
            self.estado("idle", f"Claude te espera en {p.get('proyecto') or 'Claude Code'}")

    def _guardar(self, clave, valor):
        self.cfg[clave] = valor
        try:
            guardar_ajustes({clave: valor})
        except OSError as e:
            log.warning("No se pudo guardar %s: %s", clave, e)

    def cambiar_color(self, color):
        if color in COLORES_GOMITA:
            self._guardar("color_isla", color)
            self.aplicar_apariencia()

    def cambiar_fondo(self, fondo):
        if fondo in ("vidrio", "negro"):
            self._guardar("fondo_isla", fondo)
            self.aplicar_apariencia()

    def cambiar_uso_isla(self, prender):
        self._guardar("uso_isla", bool(prender))
        self.aplicar_apariencia()
        if prender:
            self.estado_cc.refrescar_uso.set()

    def mover_isla(self, pos):
        if pos in LUGARES:
            self._guardar("posicion", pos)
            self.puente.pedir_mover.emit(pos)

    def cambiar_consulta(self, prender):
        """«Preguntarle el uso a Anthropic», del menú del icono."""
        self._guardar("consultar_uso", bool(prender))
        self.estado_cc.consultar_uso = bool(prender)
        if prender:
            self.estado_cc.uso_urgente = True
            self.estado_cc.refrescar_uso.set()
        self.llego("uso", {"datos": self.estado_cc.uso()})
