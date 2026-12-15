"""Abre Ónix Lite: la isla de Ónix con solo el uso de Claude y tus sesiones de Claude Code.

    python lite/onix_lite.py

Antes hay que poner los hooks una vez (lite/instalar_hooks.py, lo hace INSTALAR_LITE). Se cierra desde su icono en
la barra de menús (Mac) o junto al reloj (Windows).
"""
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))            # para «from lite import» y «from nucleo import»

from lite import CARPETA, VERSION, ajustes  # noqa: E402

log = logging.getLogger("onix-lite")


def _bitacora():
    CARPETA.mkdir(parents=True, exist_ok=True)
    salida = RotatingFileHandler(CARPETA / "lite.log", maxBytes=400_000, backupCount=1, encoding="utf-8")
    salida.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    for nombre in ("onix-lite", "onix"):          # «onix» es el registro de los módulos de nucleo/
        registro = logging.getLogger(nombre)
        registro.setLevel(logging.INFO)
        registro.addHandler(salida)


def _antes_de_qt():
    """Lo que la isla ocupa antes de crear la app, igual que en Ónix (app.py, main)."""
    from nucleo import energia_win as EW
    if sys.platform == "darwin":
        # sin un búfer con canal alfa, en la Mac las orillas medio transparentes de la isla salen con líneas negras
        try:
            from PySide6.QtGui import QSurfaceFormat
            from PySide6.QtQuick import QQuickWindow
            QQuickWindow.setDefaultAlphaBuffer(True)
            formato = QSurfaceFormat.defaultFormat()
            formato.setAlphaBufferSize(8)
            QSurfaceFormat.setDefaultFormat(formato)
        except Exception as e:
            log.warning("Isla: no se pudo pedir canal alfa: %s", e)
    if sys.platform in ("darwin", "win32"):       # que el navegador de la isla no la frene por no estar al frente
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = EW.banderas_chromium(os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", ""))


def _como_la_isla_en_mac(isla):
    """Sin icono en el Dock, en todos los escritorios y sin App Nap (macOS le junta los temporizadores a lo que no
    está al frente y la gomita se traba). No se le pide a la Mac que no duerma: eso es de Ónix completo."""
    try:
        from nucleo import mac as MAC
        MAC.sin_icono_en_el_dock()
        MAC.isla_en_todos_los_escritorios(int(isla.winId()))
        MAC.sin_app_nap("La isla de Ónix Lite siempre está a la vista")
    except Exception as e:
        log.info("Mac: la isla queda como ventana normal (%s)", e)


def _bandeja(app, cerebro, cfg):
    """El icono de la barra de menús (o junto al reloj) con lo que no está en el menú de la isla."""
    from PySide6.QtGui import QAction, QIcon
    from PySide6.QtWidgets import QMenu, QSystemTrayIcon
    menu = QMenu()
    limpiar = QAction("Quitar las sesiones que ya acabaron", menu)
    limpiar.triggered.connect(lambda: cerebro.estado_cc.quitar_las_que_acabaron())
    menu.addAction(limpiar)
    consulta = QAction("Preguntarle el uso a Anthropic", menu, checkable=True)
    consulta.setChecked(bool(cfg.get("consultar_uso")))
    consulta.triggered.connect(lambda si: cerebro.cambiar_consulta(bool(si)))
    menu.addAction(consulta)
    menu.addSeparator()
    salir = QAction("Salir de Ónix Lite", menu)
    salir.triggered.connect(app.quit)
    menu.addAction(salir)
    icono = QSystemTrayIcon(QIcon(str(RAIZ / "marca" / "logo-onix-512.png")), app)
    icono.setToolTip(f"Ónix Lite {VERSION}")
    icono.setContextMenu(menu)
    icono.show()
    return icono, menu


def principal():
    _bitacora()
    cfg = ajustes()
    try:
        from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: F401
        from PySide6.QtWidgets import QApplication, QMessageBox
    except ImportError as e:
        print(f"Falta PySide6 con QtWebEngine ({e}). Corre primero el instalador de Ónix Lite (lite/INSTALAR_LITE).")
        return 1
    from nucleo import uso as U
    from lite import cerebro as CE
    from lite import servidor as SV
    from lite import ventana as VE
    from lite.estado import Estado

    if not U.CACHE.parent.is_dir():               # sin Ónix en esta compu, el último uso se guarda con lo de Lite
        U.CACHE = CARPETA / "uso.json"
    estado = Estado(consultar_uso=bool(cfg.get("consultar_uso")))
    try:
        servidor = SV.arrancar(estado, cfg["puerto"])
    except OSError as e:
        if SV.ya_hay_un_lite(cfg["puerto"]):
            log.info("Ónix Lite ya estaba abierto: este se cierra")
            print("Ónix Lite ya estaba abierto.")
            return 0
        log.warning("No se pudo abrir el puerto %s: %s", cfg["puerto"], e)
        app = QApplication(sys.argv[:1])
        QMessageBox.information(None, "Ónix Lite", f"Otro programa ya usa el puerto {cfg['puerto']}. Cambia «puerto» "
                                "en ~/.onix-lite/config.json, corre otra vez el instalador de Ónix Lite y vuelve "
                                "a abrir.")
        return 1
    _antes_de_qt()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Ónix Lite")
    app.setQuitOnLastWindowClosed(False)
    cerebro = CE.Cerebro(estado, cfg)
    Isla = VE.cargar(cfg, log)
    isla = Isla(cerebro)
    cerebro.correr_js = lambda js: isla.vista.page().runJavaScript(js)
    isla.vista.loadFinished.connect(lambda ok: cerebro.correr_js(CE.ESCONDER))
    isla.show()
    if sys.platform == "darwin":
        _como_la_isla_en_mac(isla)
    cerebro.aplicar_apariencia()
    app._bandeja = _bandeja(app, cerebro, cfg)    # se guarda: sin una referencia, Qt quita el icono
    log.info("Ónix Lite %s abierto (puerto %s, isla de %s)", VERSION, cfg["puerto"], VE.origen().name)
    codigo = app.exec()
    cerebro.parar.set()
    estado.refrescar_uso.set()
    servidor.shutdown()
    return codigo


if __name__ == "__main__":
    sys.exit(principal())
