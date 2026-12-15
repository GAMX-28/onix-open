"""Ventana de ajustes de Ónix: barra lateral + secciones, estilo oscuro.

Lee y escribe config.json y contactos.json. Los cambios se guardan al momento; los que necesitan
reiniciar lo dicen, y hay un botón para reiniciar Ónix.
"""
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QTextCursor
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPlainTextEdit, QPushButton,
    QScrollArea, QStyleFactory, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
    QAbstractItemView, QGraphicsOpacityEffect,
)

from nucleo import rutas


def _donde():
    from nucleo import llavero as LL
    return LL.donde()


AQUI = rutas.DATOS

QSS = """
* { font-family: 'IBM Plex Sans', 'Segoe UI Variable Text', 'Segoe UI', '.AppleSystemUIFont', 'SF Pro Text', 'Helvetica Neue'; }
QDialog#raiz, #derecha { background: #0F1211; }
#lateral { background: #121615; border-right: 1px solid #252A28; }
#fila, #envoltura { background: transparent; }
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }
#nav { border: 0; text-align: left; padding: 8px 12px; border-radius: 8px; color: #B4B6B1; font-size: 13.5px; }
#nav:hover { color: #E6E7E2; background: #1B201E; }
#nav:checked, #nav:checked:hover { color: #E6E7E2; background: transparent; font-weight: 600; }
#resultado { border: 0; text-align: left; padding: 9px 12px; border-radius: 8px; color: #E6E7E2; font-size: 13.5px;
              background: transparent; }
#resultado:hover { background: #1B201E; }
#salir { border: 0; text-align: left; padding: 8px 12px; border-radius: 8px; color: #DB6D60; font-size: 13px; }
#salir:hover { background: rgba(219,109,96,0.10); }
#titulo { font: 500 26px 'IBM Plex Sans', 'Segoe UI Variable Display', 'Segoe UI', '.AppleSystemUIFont'; color: #E6E7E2; }
#grupo { font: 600 12.5px 'Segoe UI Variable Text', 'Segoe UI', '.AppleSystemUIFont'; color: #999A97; margin-top: 12px; margin-left: 4px; }
#tarjeta { background: #151918; border: 1px solid #2A2F2D; border-radius: 12px; }
#etq { font-size: 14px; color: #E6E7E2; }
#desc { font-size: 12.5px; color: #999A97; }
QLabel { color: #E6E7E2; }
QLabel a { color: #E6E7E2; text-decoration: underline; }
#segbtn { border: 0; padding: 5px 13px; border-radius: 7px; color: #B4B6B1; font-size: 13px; background: transparent; }
#segbtn:hover { color: #E6E7E2; }
#segbtn:checked { background: transparent; color: #E6E7E2; }
#campo { background: #1A1F1D; border: 1px solid #2E3431; border-radius: 8px; padding: 7px 11px;
         color: #E6E7E2; font-size: 13px; selection-background-color: #3A403D; }
#campo:focus { border-color: #8A8D89; }
QPlainTextEdit#pasos { background: #1A1F1D; border: 1px solid #2E3431; border-radius: 8px; padding: 6px 8px;
         color: #E6E7E2; font-size: 13px; selection-background-color: #3A403D; }
QPlainTextEdit#pasos:focus { border-color: #8A8D89; }
#nombreRutina { background: transparent; border: 0; border-bottom: 1px solid transparent; padding: 2px 0;
         color: #E6E7E2; font: 600 15px 'Segoe UI Variable Text', 'Segoe UI', '.AppleSystemUIFont'; }
#nombreRutina:focus, #nombreRutina:hover { border-bottom: 1px solid #8A8D89; }
#sub { font-size: 12px; color: #999A97; }
#quitarRutina { border: 0; color: #999A97; font-size: 12.5px; padding: 4px 6px; background: transparent; }
#quitarRutina:hover { color: #DB6D60; }
#dia { background: #1A1F1D; border: 1px solid #2E3431; border-radius: 15px; color: #B4B6B1; font-size: 12.5px;
       min-width: 30px; max-width: 30px; min-height: 20px; padding: 4px 0; }
#dia:hover { color: #E6E7E2; }
#dia:checked { background: #E6E7E2; border-color: #E6E7E2; color: #0F1211; }
#dia:disabled { color: #4A4F4C; border-color: #252A28; background: #1A1F1D; }
#chip { background: #1A1F1D; border: 1px solid #2E3431; border-radius: 14px; color: #B4B6B1; font-size: 12.5px;
        padding: 5px 12px; }
#chip:hover { color: #E6E7E2; }
#chip:checked { background: #2B302E; border-color: #3A403D; color: #E6E7E2; }
QPushButton::menu-indicator { image: none; width: 0px; }
QMenu { background: #2B302E; border: 1px solid rgba(255,255,255,0.08); border-radius: 8px; color: #E6E7E2; padding: 4px; }
QMenu::item { padding: 7px 16px; border-radius: 4px; font-size: 13px; }
QMenu::item:selected { background: rgba(255,255,255,0.08); }
QComboBox { background: #1A1F1D; border: 1px solid #2E3431; border-radius: 8px; padding: 6px 11px;
            color: #E6E7E2; font-size: 13px; }
QComboBox:focus, QComboBox:on { border-color: #8A8D89; }
QComboBox::drop-down { border: 0; width: 22px; }
QComboBox QAbstractItemView { background: #2B302E; border: 1px solid #3A403D; color: #E6E7E2;
            selection-background-color: #3A403D; outline: 0; padding: 4px; }
#accion { background: #232826; border: 0; border-radius: 8px; padding: 8px 15px; color: #E6E7E2; font-size: 13px; }
#accion:hover { background: #2B302E; }
#mover { background: transparent; border: 1px solid #2E3431; border-radius: 7px; color: #B4B6B1; font-size: 12px;
         padding: 3px 0; min-width: 26px; max-width: 26px; }
#mover:hover { border-color: #4A4F4C; color: #E6E7E2; }
#mover:disabled { color: #3A403D; border-color: #252A28; }
#caratula { background: #131716; border: 1px solid #2A2F2D; border-radius: 10px; }
#caratulaNombre { color: #E6E7E2; font-size: 13px; font-weight: 600; }
#caratulaDesc { color: #999A97; font-size: 12px; }
#barraReinicio { background: #1A1813; border-top: 1px solid #3A3424; }
#barraReinicio QLabel { color: #E6E7E2; font-size: 12.5px; }
#reiniciar { background: transparent; color: #C9CBC6; border: 1px solid #2E3431; border-radius: 8px;
             padding: 7px 12px; text-align: left; font-size: 13px; }
#reiniciar:hover { background: #1B201E; color: #E6E7E2; }
#primario { background: #E6E7E2; color: #0F1211; border: 0; border-radius: 8px; padding: 7px 14px; font-weight: 600; }
#primario:hover { background: #F2F3EE; }
#primario:disabled { background: #2E3431; color: #6F726F; }
#guardar { background: #E6E7E2; border: 0; border-radius: 8px; padding: 8px 18px; color: #0F1211;
           font-weight: 600; font-size: 13px; }
#guardar:hover { background: #F2F3EE; }
QTableWidget { background: #1A1F1D; border: 1px solid #2A2F2D; border-radius: 10px; color: #E6E7E2;
               gridline-color: #252A28; font-size: 13px; }
QTableWidget::item:selected { background: #2B302E; color: #E6E7E2; }
QHeaderView::section { background: #151918; color: #999A97; border: 0; border-bottom: 1px solid #2A2F2D;
               padding: 7px; font-weight: 600; font-size: 12px; }
QScrollArea { border: 0; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2E3431; border-radius: 3px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #4A4F4C; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #2B302E; color: #E6E7E2; border: 1px solid #3A403D; border-radius: 6px; padding: 5px 8px; }
"""


_FUENTES = []


def _cargar_fuentes():
    """IBM Plex Sans, la letra de la app (marca/fuentes, viene con Ónix). Sin ellas usa la del sistema."""
    if _FUENTES:
        return
    from PySide6.QtGui import QFontDatabase
    carpeta = Path(__file__).resolve().parent.parent / "marca" / "fuentes"
    for n in ("Regular", "Medium", "SemiBold"):
        f = carpeta / f"IBMPlexSans-{n}.ttf"
        if f.exists():
            _FUENTES.append(QFontDatabase.addApplicationFont(str(f)))
    _FUENTES.append(-2)                      # ya se intentó (aunque no estuvieran)


def _animacion(dueno, ms, curva, al_cambiar, al_terminar=None):
    """Un número que va de 0 a 1 en ms milisegundos con su curva. Para los detallitos que se mueven (como en el cel)."""
    a = QVariantAnimation(dueno)
    a.setStartValue(0.0)
    a.setEndValue(1.0)
    a.setDuration(ms)
    a.setEasingCurve(curva)
    a.valueChanged.connect(al_cambiar)
    if al_terminar:
        a.finished.connect(al_terminar)
    return a


def _resorte(rebote=0.6):
    c = QEasingCurve(QEasingCurve.OutBack)
    c.setOvershoot(rebote)                   # poquito: se pasa tantito y se acomoda, como los de iOS
    return c


def _mezcla(a, b, t):
    return QColor(int(a.red() + (b.red() - a.red()) * t), int(a.green() + (b.green() - a.green()) * t),
                  int(a.blue() + (b.blue() - a.blue()) * t))


class Toggle(QWidget):
    """El switch como el del iPhone: al apretarlo la bolita se estira, al soltarlo se desliza con un rebotito y el
    fondo pasa de gris a verde poco a poco (antes brincaba de golpe)."""
    cambiado = Signal(bool)
    _GRIS, _VERDE = QColor("#2E3431"), QColor("#97BBAA")   # Obsidiana: apagado y verde salvia

    def __init__(self, activo=False):
        super().__init__()
        self.activo = bool(activo)
        self._pos = 1.0 if self.activo else 0.0        # 0 apagado, 1 prendido (lo que se ve)
        self._estira = 0.0                              # 0 bolita normal, 1 estirada (dedo encima)
        self._desde_pos = self._pos
        self._desde_est = 0.0
        self._a_pos = None
        self._a_est = None
        self.setFixedSize(42, 24)
        self.setCursor(Qt.PointingHandCursor)

    def _ir_pos(self, meta):
        if self._a_pos:
            self._a_pos.stop()
        self._desde_pos = self._pos
        def paso(t):
            self._pos = self._desde_pos + (meta - self._desde_pos) * float(t)
            self.update()
        self._a_pos = _animacion(self, 300, _resorte(0.7), paso)
        self._a_pos.start()

    def _ir_estira(self, meta, ms):
        if self._a_est:
            self._a_est.stop()
        self._desde_est = self._estira
        def paso(t):
            self._estira = self._desde_est + (meta - self._desde_est) * float(t)
            self.update()
        self._a_est = _animacion(self, ms, QEasingCurve(QEasingCurve.OutCubic), paso)
        self._a_est.start()

    def mousePressEvent(self, e):
        self._ir_estira(1.0, 140)

    def mouseReleaseEvent(self, e):
        self._ir_estira(0.0, 220)
        if not self.rect().contains(e.position().toPoint() if hasattr(e, "position") else e.pos()):
            return                                      # te arrepentiste y soltaste afuera: no cambia
        self.activo = not self.activo
        self._ir_pos(1.0 if self.activo else 0.0)
        self.cambiado.emit(self.activo)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        t = max(0.0, min(1.0, self._pos))
        p.setBrush(_mezcla(self._GRIS, self._VERDE, t))   # verde del sistema, como en el cel
        p.drawRoundedRect(QRectF(0, 0, 42, 24), 12, 12)
        ancho = 20 + 6 * self._estira
        x = 2 + self._pos * (42 - 4 - ancho)
        p.setBrush(QColor(0, 0, 0, 50))                   # sombrita del botón
        p.drawRoundedRect(QRectF(x, 3, ancho, 20), 10, 10)
        p.setBrush(QColor("#E6E7E2"))
        p.drawRoundedRect(QRectF(x, 2, ancho, 20), 10, 10)


class Segmento(QWidget):
    """Grupo de botones tipo 'Siempre / Al pasar el mouse / Oculta'. La pastilla de la opción elegida se desliza
    hasta la nueva (como el control segmentado del iPhone) en vez de aparecer de golpe."""
    cambiado = Signal(str)

    def __init__(self, opciones, valor):
        super().__init__()
        self.setObjectName("seg")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 2, 2, 2)
        lay.setSpacing(2)
        self.grupo = QButtonGroup(self)
        self.valores = {}
        self._desde = None                               # dónde estaba la pastilla al empezar a moverse
        self._t = 1.0
        self._a = None
        for texto, clave in opciones:
            b = QPushButton(texto)
            b.setObjectName("segbtn")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(clave == valor)
            self.valores[b] = clave
            self.grupo.addButton(b)
            lay.addWidget(b)
            b.pressed.connect(self._antes_de_cambiar)
            b.clicked.connect(lambda _=False, c=clave: (self._deslizar(), self.cambiado.emit(c)))

    def poner(self, valor):
        """Escoge una opción sin avisar (para regresar si no se confirmó)."""
        self._antes_de_cambiar()
        for b, clave in self.valores.items():
            b.setChecked(clave == valor)
        self._deslizar()
        self.update()

    def _meta(self):
        b = self.grupo.checkedButton()
        return QRectF(b.geometry()) if b is not None else None

    def _ahora(self):
        meta = self._meta()
        if meta is None or self._desde is None or self._t >= 1.0:
            return meta
        t = self._t
        return QRectF(self._desde.x() + (meta.x() - self._desde.x()) * t, meta.y(),
                      self._desde.width() + (meta.width() - self._desde.width()) * t, meta.height())

    def _antes_de_cambiar(self):
        self._desde = self._ahora()

    def _deslizar(self):
        if self._desde is None:
            return
        if self._a:
            self._a.stop()
        def paso(t):
            self._t = float(t)
            self.update()
        self._t = 0.0
        self._a = _animacion(self, 320, _resorte(0.55), paso)
        self._a.start()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#2E3431"))
        p.setBrush(QColor("#1A1F1D"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)
        r = self._ahora()
        if r is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 60))
            p.drawRoundedRect(r.translated(0, 1), 7, 7)
            p.setBrush(QColor("#2B302E"))
            p.drawRoundedRect(r, 7, 7)


class Lateral(QFrame):
    """La barra de la izquierda: el fondo de la sección elegida se desliza a la nueva."""

    def __init__(self):
        super().__init__()
        self.botones = None
        self._desde = None
        self._t = 1.0
        self._a = None

    def _meta(self):
        b = self.botones.checkedButton() if self.botones else None
        return QRectF(b.geometry()) if b is not None and b.isVisible() else None

    def _ahora(self):
        meta = self._meta()
        if meta is None or self._desde is None or self._t >= 1.0:
            return meta
        t = self._t
        return QRectF(meta.x(), self._desde.y() + (meta.y() - self._desde.y()) * t, meta.width(), meta.height())

    def antes(self):
        self._desde = self._ahora()

    def deslizar(self):
        if self._desde is None:
            return
        if self._a:
            self._a.stop()
        def paso(t):
            self._t = float(t)
            self.update()
        self._t = 0.0
        self._a = _animacion(self, 300, _resorte(0.5), paso)
        self._a.start()

    def paintEvent(self, e):
        super().paintEvent(e)
        r = self._ahora()
        if r is not None:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#232826"))
            p.drawRoundedRect(r, 8, 8)
            # la rayita de cempasúchil de la sección escogida (como la pestaña activa del cel): lo único con color
            p.setBrush(QColor("#D9A04A"))
            p.drawRoundedRect(QRectF(r.x() + 5, r.center().y() - 7, 2.5, 14), 1.25, 1.25)


_URL = None


def con_links(texto):
    """El texto con sus direcciones (https://... o dominio.com/...) como links que se pueden clickear."""
    import html as _h
    import re
    global _URL
    _URL = _URL or re.compile(r"(\[[^\]]+\]\(https?://[^)\s]+\)|https?://[^\s,;)]+|\b(?:[a-z0-9-]+\.)+(?:co|com|org|io|mx|net|dev|me)/[^\s,;)]*)", re.I)

    def link(m):
        if m.group(0).startswith("["):                         # [texto](url): link con nombre corto
            vista, href = m.group(0)[1:-1].split("](", 1)
            return f'<a href="{_h.escape(href)}" style="color:#E6E7E2;text-decoration:underline">{_h.escape(vista)}</a>'
        url = m.group(0).rstrip(".")
        resto = m.group(0)[len(url):]
        href = url if url.startswith("http") else "https://" + url
        vista = url.split("://", 1)[-1]
        return f'<a href="{_h.escape(href)}" style="color:#E6E7E2;text-decoration:underline">{_h.escape(vista)}</a>{resto}'
    partes, i = [], 0
    for m in _URL.finditer(texto):
        partes.append(_h.escape(texto[i:m.start()]))
        partes.append(link(m))
        i = m.end()
    partes.append(_h.escape(texto[i:]))
    return "".join(partes).replace("\n", "<br>")


def label_con_links(label, texto):
    if _URL is None:
        con_links("")
    if _URL.search(texto or ""):
        label.setTextFormat(Qt.RichText)
        label.setText(con_links(texto))
        label.setOpenExternalLinks(True)
        label.setTextInteractionFlags(Qt.TextBrowserInteraction)
    else:
        label.setText(texto)
    return label


_GUARDADO = "\u2063" * 18            # relleno invisible: con el modo contraseña se ve como puntitos


class CampoSecreto(QLineEdit):
    """Campo de contraseña que, si ya hay algo guardado (en el Administrador de credenciales), enseña los puntitos
    como los demás. Al darle clic se selecciona todo para pegar el nuevo encima."""

    def __init__(self, guardado=False, placeholder=""):
        super().__init__()
        self.setObjectName("campo")
        self.setEchoMode(QLineEdit.Password)
        self.setPlaceholderText(placeholder)
        self.marcar(guardado)

    def marcar(self, guardado=True):
        self.setText(_GUARDADO if guardado else "")

    def nuevo(self):
        """Lo que pegaste, o "" si no cambió."""
        t = self.text().replace("\u2063", "").strip()
        return t

    def focusInEvent(self, e):
        super().focusInEvent(e)
        if self.text() == _GUARDADO and e.reason() == Qt.MouseFocusReason:
            QTimer.singleShot(0, self.selectAll)


def _sin_acentos(x):
    return "".join(c for c in unicodedata.normalize("NFD", str(x or "")) if unicodedata.category(c) != "Mn").lower()


class Fila(QWidget):
    """Una fila: etiqueta a la izquierda, control a la derecha, descripción abajo."""

    def __init__(self, etiqueta, control, descripcion=""):
        super().__init__()
        self.control = control             # el buscador lo usa: un botón se puede apretar desde los resultados
        self.setObjectName("fila")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(7)
        arriba = QHBoxLayout()
        arriba.setSpacing(12)
        e = QLabel(etiqueta)
        e.setObjectName("etq")
        arriba.addWidget(e)
        arriba.addStretch(1)
        ancho = control.sizeHint().width()
        if isinstance(control, Segmento):      # (antes de mostrarse no trae el estilo: se calcula por el texto)
            ancho = sum(8 * len(b.text()) + 30 for b in control.valores)
        if ancho > 300:                        # un control ancho (varias opciones) va abajo de su nombre, no se sale
            lay.addLayout(arriba)
            lay.addWidget(control, 0, Qt.AlignLeft)
        else:
            arriba.addWidget(control, 0, Qt.AlignRight)
            lay.addLayout(arriba)
        if descripcion:
            d = label_con_links(QLabel(), descripcion)
            d.setObjectName("desc")
            d.setWordWrap(True)
            lay.addWidget(d)


class VentanaAjustes(QDialog):
    respuesta_actualizar = Signal(str)          # lo que contestó «Actualizar Ónix» (llega de otro hilo)

    def __init__(self, cfg, cfg_path, icono_pix, al_cambiar=None, reiniciar=None, salir=None, version="1.0",
                 actualizar=None):
        super().__init__()
        self._actualizar = actualizar
        self.cfg = cfg
        self.cfg_path = cfg_path
        self.al_cambiar = al_cambiar or (lambda k, v: None)
        self._reiniciar = reiniciar or (lambda: None)
        self._salir = salir or (lambda: None)
        self.version = version
        self.necesita_reinicio = False
        self.setWindowTitle("Ónix")
        self.setWindowIcon(QIcon(icono_pix))
        self.resize(820, 600)
        self.setMinimumSize(780, 480)
        _cargar_fuentes()
        self.setStyleSheet(QSS)

        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        self.setObjectName("raiz")
        # Fusion + paleta oscura: así el fondo es oscuro en toda la ventana, pase lo que pase con
        # el tema de Windows (con el estilo nativo el lado derecho salía gris claro).
        try:
            self._estilo = QStyleFactory.create("Fusion")  # guardar la referencia: si no, Python la borra
            if self._estilo:                                # y la ventana truena al dibujarse
                self.setStyle(self._estilo)
        except Exception:
            pass
        # fondo oscuro en toda la ventana (si no, el lado derecho sale gris claro del sistema)
        pal = self.palette()
        for rol in (QPalette.Window, QPalette.Base, QPalette.AlternateBase):
            pal.setColor(rol, QColor("#0F1211"))
        for rol in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
            pal.setColor(rol, QColor("#E6E7E2"))
        pal.setColor(QPalette.Button, QColor("#151918"))
        pal.setColor(QPalette.PlaceholderText, QColor("#6F726F"))
        pal.setColor(QPalette.Highlight, QColor("#3A403D"))
        pal.setColor(QPalette.HighlightedText, QColor("#ffffff"))
        pal.setColor(QPalette.ToolTipBase, QColor("#151918"))
        pal.setColor(QPalette.ToolTipText, QColor("#E6E7E2"))
        self.setPalette(pal)

        # ---- barra lateral
        lateral = Lateral()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(190)
        ll = QVBoxLayout(lateral)
        ll.setContentsMargins(12, 18, 12, 14)
        ll.setSpacing(2)
        marca = QHBoxLayout()
        ic = QLabel()
        ic.setPixmap(icono_pix.scaled(26, 26, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        marca.addWidget(ic)
        nom = QLabel("Ónix")
        nom.setStyleSheet("font-size: 16px; font-weight: 600; color: #E6E7E2; margin-left: 4px;")
        marca.addWidget(nom)
        marca.addStretch(1)
        ll.addLayout(marca)
        ll.addSpacing(12)
        self.buscar = QLineEdit()
        self.buscar.setObjectName("campo")
        self.buscar.setPlaceholderText("Buscar en Ajustes")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(self._buscar)
        ll.addWidget(self.buscar)
        ll.addSpacing(10)
        self._lateral = lateral
        self._resultados = None
        self.navs = QButtonGroup(self)
        lateral.botones = self.navs
        for i, (nombre,) in enumerate([("Cuenta",), ("Clases",), ("Compras",), ("Extras",), ("Rutinas",), ("Apariencia",),
                                       ("General",)]):
            b = QPushButton(nombre)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(i == 0)
            b.pressed.connect(lateral.antes)
            b.clicked.connect(lambda _=False, idx=i: (lateral.deslizar(), self.pila.setCurrentIndex(idx)))
            self.navs.addButton(b)
            ll.addWidget(b)
        ll.addStretch(1)
        if self._actualizar:
            self.boton_actualizar = QPushButton("Actualizar Ónix")
            self.boton_actualizar.setObjectName("reiniciar")
            self.boton_actualizar.setCursor(Qt.PointingHandCursor)
            self.boton_actualizar.setToolTip("Baja la versión más nueva de tu nube y se reinicia sola")
            self.boton_actualizar.clicked.connect(self._al_actualizar)
            self.respuesta_actualizar.connect(self._actualizar_dijo)
            ll.addWidget(self.boton_actualizar)
            ll.addSpacing(6)
        rb = QPushButton("Reiniciar Ónix")
        rb.setObjectName("reiniciar")
        rb.setCursor(Qt.PointingHandCursor)
        rb.clicked.connect(self._reiniciar)
        ll.addWidget(rb)
        ll.addSpacing(6)
        qb = QPushButton("Cerrar Ónix")
        qb.setObjectName("salir")
        qb.setCursor(Qt.PointingHandCursor)
        qb.clicked.connect(self._salir)
        ll.addWidget(qb)
        raiz.addWidget(lateral)

        # ---- contenido
        derecha = QWidget()
        derecha.setObjectName("derecha")
        dl = QVBoxLayout(derecha)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(0)
        self.barra_reinicio = QFrame()
        self.barra_reinicio.setObjectName("barraReinicio")
        bl = QHBoxLayout(self.barra_reinicio)
        bl.setContentsMargins(24, 10, 16, 10)
        self.texto_reinicio = QLabel("")
        bl.addWidget(self.texto_reinicio, 1)
        ya = QPushButton("Reiniciar ahora")
        ya.setObjectName("primario")
        ya.setCursor(Qt.PointingHandCursor)
        ya.clicked.connect(self._reiniciar)
        bl.addWidget(ya)
        self.barra_reinicio.hide()
        self.pila = _Pila()
        self.pila.agregar(self._cuenta())
        dl.addWidget(self.pila, 1)
        dl.addWidget(self.barra_reinicio)
        raiz.addWidget(derecha, 1)
        # Las demás secciones se arman de una en una, con un respiro entre cada una: todas juntas tardaban ~0.25 s
        # seguidos en el hilo de la ventana y la gomita daba un tirón. Si abres Ajustes antes, se terminan de golpe.
        self._por_armar = [self._clases, self._compras, self._extras, self._rutinas, self._apariencia, self._general]
        QTimer.singleShot(80, self._armar_resto)

    def _armar_resto(self, todo=False):
        while self._por_armar:
            self.pila.agregar(self._por_armar.pop(0)())
            if not todo:
                if self._por_armar:
                    QTimer.singleShot(80, self._armar_resto)
                return

    # ------------------------------------------------------------ buscar
    def _hoja_resultados(self):
        """La hoja de resultados: se agrega una vez, al final de la pila."""
        if self._resultados is None:
            cont = QWidget()
            lay = QVBoxLayout(cont)
            lay.setContentsMargins(26, 24, 26, 26)
            lay.setSpacing(2)
            env = QScrollArea()
            env.setWidgetResizable(True)
            env.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            env.setWidget(cont)
            self.pila.agregar(env)
            self._resultados = (len(self.pila._hojas) - 1, lay)
        return self._resultados

    def coincidencias(self, texto):
        """[(índice de la sección, sección, ajuste, fila)] de lo que diga todas las palabras de texto."""
        palabras = _sin_acentos(texto).split()
        if not palabras:
            return []
        self._armar_resto(todo=True)
        res = []
        for i, b in enumerate(self.navs.buttons()):
            if i >= len(self.pila._hojas):
                break
            for f in self.pila._hojas[i].findChildren(Fila):
                etq = f.findChild(QLabel, "etq")
                titulo = etq.text().strip() if etq else ""
                if not titulo:
                    continue
                desc = f.findChild(QLabel, "desc")
                junto = _sin_acentos(f"{b.text()} {titulo} {re.sub('<[^>]+>', ' ', desc.text()) if desc else ''}")
                if all(w in junto for w in palabras):
                    res.append((i, b.text(), titulo, f))
        # primero lo que trae la palabra en el nombre del ajuste
        return sorted(res, key=lambda r: not all(w in _sin_acentos(r[2]) for w in palabras))

    def _buscar(self, texto):
        if not texto.strip():
            b = self.navs.checkedButton()
            self.pila.setCurrentIndex(self.navs.buttons().index(b) if b else 0)
            return
        res = self.coincidencias(texto)
        idx, lay = self._hoja_resultados()
        while lay.count():
            w = lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        t = QLabel("Buscar")
        t.setObjectName("titulo")
        lay.addWidget(t)
        lay.addSpacing(10)
        if not res:
            nada = QLabel(f"Nada en Ajustes con «{texto.strip()}». Prueba con otra palabra, como voz, isla o Pin.")
            nada.setObjectName("desc")
            nada.setWordWrap(True)
            lay.addWidget(nada)
        for i, seccion, titulo, fila in res[:40]:
            b = QPushButton()
            b.setObjectName("resultado")
            bl = QVBoxLayout(b)
            bl.setContentsMargins(12, 8, 12, 8)
            bl.setSpacing(2)
            for texto_, nombre_ in ((titulo, "etq"), (seccion, "desc")):
                et = QLabel(texto_)
                et.setObjectName(nombre_)
                et.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                bl.addWidget(et)
            b.setMinimumHeight(bl.sizeHint().height())
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i, fila=fila: self._ir_a(i, fila))
            ctl = getattr(fila, "control", None)
            if isinstance(ctl, QPushButton) and ctl.text().strip():
                # un ajuste que es un botón (borrar, reiniciar, instalar): se aprieta aquí mismo, sin ir a su sección
                caja = QWidget()
                cl = QHBoxLayout(caja)
                cl.setContentsMargins(0, 0, 0, 0)
                cl.setSpacing(10)
                cl.addWidget(b, 1)
                espejo = QPushButton(ctl.text())
                espejo.setObjectName("accion")
                espejo.setCursor(Qt.PointingHandCursor)

                def apretar(_=False, ctl=ctl, espejo=espejo):
                    ctl.click()
                    espejo.setText(ctl.text())
                    QTimer.singleShot(6200, lambda: espejo.setText(ctl.text()))
                    aviso = self._aviso_de(ctl)
                    if aviso is not None:
                        self._estado_busqueda.setText(aviso.text())
                espejo.clicked.connect(apretar)
                cl.addWidget(espejo, 0, Qt.AlignVCenter)
                lay.addWidget(caja)
                continue
            lay.addWidget(b)
        self._estado_busqueda = QLabel("")
        self._estado_busqueda.setObjectName("desc")
        self._estado_busqueda.setWordWrap(True)
        lay.addSpacing(8)
        lay.addWidget(self._estado_busqueda)
        lay.addStretch(1)
        self.pila.setCurrentIndex(idx)

    @staticmethod
    def _aviso_de(ctl):
        """La línea de estado de la tarjeta de ese botón (la que dice «Otro clic para…» o lo que pasó), si tiene."""
        w = ctl.parentWidget()
        while w is not None and w.objectName() != "tarjeta":
            w = w.parentWidget()
        if w is None:
            return None
        return next((x for x in w.findChildren(QLabel) if x.property("estado")), None)

    def _ir_a(self, i, fila):
        """De un resultado a su ajuste: abre la sección, baja hasta la fila y la marca un momento."""
        self.buscar.blockSignals(True)
        self.buscar.clear()
        self.buscar.blockSignals(False)
        self.navs.buttons()[i].setChecked(True)
        self._lateral.deslizar()
        self.pila.setCurrentIndex(i)
        hoja = self.pila._hojas[i]
        fila.setAttribute(Qt.WA_StyledBackground, True)
        fila.setStyleSheet("#fila { background: #1E2421; border-radius: 10px; }")

        def bajar():
            try:
                hoja.ensureWidgetVisible(fila, 0, 90)
            except Exception:
                pass
        QTimer.singleShot(0, bajar)
        QTimer.singleShot(1600, lambda: fila.setStyleSheet(""))

    def keyPressEvent(self, e):
        # Enter en un campo: en una ventana de diálogo, Qt lo toma como «picarle al botón principal», que era el primero
        # de la barra (Cuenta) y te regresaba al inicio. Aquí Enter no hace nada extra; Esc cierra como siempre.
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            e.accept()
            return
        super().keyPressEvent(e)

    def showEvent(self, e):
        self._armar_resto(todo=True)
        super().showEvent(e)
        try:                                            # Windows 11: barra de título oscura y esquinas redondas
            from nucleo import pantalla as PA
            PA.estilo_win11(int(self.winId()), oscuro=True, esquinas=2)
        except Exception:
            pass

    # ------------------------------------------------------------ actualizar
    def _al_actualizar(self):
        import threading
        self.boton_actualizar.setEnabled(False)
        self.boton_actualizar.setText("Buscando")

        def trabajo():
            try:
                r = self._actualizar()
            except Exception as e:
                r = f"No pude actualizar: {e}"
            self.respuesta_actualizar.emit(str(r or ""))
        threading.Thread(target=trabajo, daemon=True).start()

    def _actualizar_dijo(self, texto):
        self.boton_actualizar.setToolTip(texto)
        if texto.startswith("Ya tienes"):
            self.boton_actualizar.setText(f"Ya estás al día ({self.version})")
        elif texto.startswith("Actualizando"):
            self.boton_actualizar.setText("Actualizando, vuelvo en un minuto")
            return
        else:
            self.boton_actualizar.setText("No se pudo, ve el log")
        QTimer.singleShot(6000, lambda: (self.boton_actualizar.setEnabled(True),
                                         self.boton_actualizar.setText("Actualizar Ónix")))

    # ------------------------------------------------------------ helpers
    def _pedir_reinicio(self, texto="Algunos cambios se aplican al reiniciar Ónix."):
        self.necesita_reinicio = True
        self.texto_reinicio.setText(texto)
        self.barra_reinicio.show()

    def set(self, clave, valor, reinicio=False):
        self.cfg[clave] = valor
        try:
            self.cfg_path.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        self.al_cambiar(clave, valor)
        if reinicio:
            self._pedir_reinicio()

    def _seg(self, clave, opciones, reinicio=False, defecto=None):
        s = Segmento(opciones, self.cfg.get(clave, defecto))
        s.cambiado.connect(lambda v: self.set(clave, v, reinicio))
        return s

    def _toggle(self, clave, reinicio=False, defecto=True):
        t = Toggle(bool(self.cfg.get(clave, defecto)))
        t.cambiado.connect(lambda v: self.set(clave, v, reinicio))
        return t

    def _campo(self, clave, ancho=240, oculto=False, sub=None, placeholder="", aviso="Reinicia Ónix para que tome el cambio."):
        valor = self.cfg
        for k in (sub or [clave]):
            valor = valor.get(k, {}) if isinstance(valor, dict) else ""
        c = QLineEdit(str(valor) if not isinstance(valor, dict) else "")
        c.setObjectName("campo")
        c.setFixedWidth(ancho)
        c.setPlaceholderText(placeholder)
        if oculto:
            c.setEchoMode(QLineEdit.Password)

        def guardar():
            if sub:
                d = self.cfg
                for k in sub[:-1]:
                    d = d.setdefault(k, {})
                d[sub[-1]] = c.text().strip()
                self.cfg_path.write_text(json.dumps(self.cfg, ensure_ascii=False, indent=2), encoding="utf-8")
                if aviso:
                    self._pedir_reinicio(aviso)
            else:
                self.set(clave, c.text().strip(), reinicio=True)
        c.editingFinished.connect(guardar)
        return c

    def _tarjeta(self, filas):
        t = QFrame()
        t.setObjectName("tarjeta")
        lay = QVBoxLayout(t)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, f in enumerate(filas):
            if isinstance(f, QLabel):              # un texto suelto (estado, lista): con el mismo aire que las filas
                caja = QWidget()
                cl = QVBoxLayout(caja)
                cl.setContentsMargins(16, 12, 16, 14)
                f.setWordWrap(True)
                cl.addWidget(f)
                f = caja
            lay.addWidget(f)
            if i < len(filas) - 1:
                ln = QFrame()
                ln.setFixedHeight(1)
                ln.setStyleSheet("background:#2A2F2D;")
                lay.addWidget(ln)
        return t

    def _hoja(self, titulo, bloques):
        cont = QWidget()
        lay = QVBoxLayout(cont)
        lay.setContentsMargins(26, 24, 26, 26)
        lay.setSpacing(12)
        t = QLabel(titulo)
        t.setObjectName("titulo")
        lay.addWidget(t)
        self.aviso = getattr(self, "aviso", QLabel(""))
        for b in bloques:
            lay.addWidget(b)
        lay.addStretch(1)
        # nada puede ser más ancho que la ventana: los textos largos se parten en renglones (antes una descripción
        # de carátula sin partir estiraba toda la hoja de Extras y la cortaba por la derecha)
        for et in cont.findChildren(QLabel):
            if len(et.text()) > 34 and et.objectName() not in ("titulo",):
                et.setWordWrap(True)
                et.setMinimumWidth(0)
        env = QScrollArea()
        env.setWidgetResizable(True)
        env.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        env.setWidget(cont)
        return env

    def _grupo(self, texto):
        g = QLabel(texto)
        g.setObjectName("grupo")
        return g

    # ------------------------------------------------------------ Extras
    def _sub(self, clave, sub, valor, reinicio=False):
        d = dict(self.cfg.get(clave) or {})
        d[sub] = valor
        self.set(clave, d, reinicio)

    def _sub_toggle(self, clave, sub, defecto=True, reinicio=False):
        t = Toggle(bool((self.cfg.get(clave) or {}).get(sub, defecto)))
        t.cambiado.connect(lambda v: self._sub(clave, sub, v, reinicio))
        return t

    def _sub_campo(self, clave, sub, defecto="", ancho=160, placeholder=""):
        c = QLineEdit(str((self.cfg.get(clave) or {}).get(sub, defecto)))
        c.setObjectName("campo")
        c.setFixedWidth(ancho)
        c.setPlaceholderText(placeholder)
        c.editingFinished.connect(lambda: self._sub(clave, sub, c.text().strip()))
        return c

    def _pin_combo(self, sub, opciones, defecto):
        c = QComboBox()
        for t, v in opciones:
            c.addItem(t, v)
        actual = (self.cfg.get("pin") or {}).get(sub, defecto)
        c.setCurrentIndex(next((i for i, (_, v) in enumerate(opciones) if v == actual), 0))
        c.currentIndexChanged.connect(lambda i: self._sub("pin", sub, c.itemData(i)))
        c.setFixedWidth(110)
        return c

    def _pin_horas(self):
        caja = QWidget()
        h = QHBoxLayout(caja)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        horas = [(f"{(x % 12) or 12}:00 {'am' if x < 12 else 'pm'}", x) for x in range(24)]
        h.addWidget(self._pin_combo("noche_desde", horas, 23))
        a = QLabel("a")
        a.setObjectName("desc")
        h.addWidget(a)
        h.addWidget(self._pin_combo("noche_hasta", horas, 7))
        return caja

    def _caratulas_pin(self):
        """Todas las carátulas del Pin: prende las que quieras y acomódalas (la corona las pasa en este orden)."""
        from . import dinero as D
        from .pin import DEFECTO_TARJETAS, TARJETAS, orden_y_elegidas
        orden, elegidas = orden_y_elegidas(self.cfg.get("pin") or {})
        estado = {"orden": list(orden), "on": set(elegidas)}
        caja = QWidget()
        v = QVBoxLayout(caja)
        v.setContentsMargins(16, 13, 16, 13)
        v.setSpacing(6)
        explica = QLabel("Giras la corona desde las caritas y pasan en este orden. Prende las que quieras tener y "
                         "acomódalas con las flechas. Timer, Grabación y Música solo salen mientras aplican.")
        explica.setObjectName("desc")
        explica.setWordWrap(True)
        v.addWidget(explica)
        lista = QVBoxLayout()
        lista.setSpacing(6)
        v.addLayout(lista)

        def guardar():
            d = dict(self.cfg.get("pin") or {})
            d["orden"] = list(estado["orden"])
            d["tarjetas"] = [x for x in estado["orden"] if x in estado["on"]]
            self.set("pin", d)

        def mover(cual, paso):
            o = estado["orden"]
            i = o.index(cual)
            j = i + paso
            if 0 <= j < len(o):
                o[i], o[j] = o[j], o[i]
                guardar()
                pintar()

        def prender(cual, si):
            (estado["on"].add if si else estado["on"].discard)(cual)
            guardar()

        def pintar():
            while lista.count():
                w = lista.takeAt(0).widget()
                if w:
                    w.deleteLater()
            for i, cual in enumerate(estado["orden"]):
                nombre, desc = TARJETAS[cual]
                fila = QFrame()
                fila.setObjectName("caratula")
                h = QHBoxLayout(fila)
                h.setContentsMargins(12, 8, 10, 8)
                h.setSpacing(12)
                t = Toggle(cual in estado["on"])
                t.cambiado.connect(lambda si, c=cual: prender(c, si))
                h.addWidget(t)
                textos = QVBoxLayout()
                textos.setSpacing(1)
                n = QLabel(nombre)
                n.setObjectName("caratulaNombre")
                d = QLabel(desc)
                d.setObjectName("caratulaDesc")
                textos.addWidget(n)
                textos.addWidget(d)
                h.addLayout(textos, 1)
                for flecha, paso in (("\u2191", -1), ("\u2193", 1)):
                    b = QPushButton(flecha)
                    b.setObjectName("mover")
                    b.setCursor(Qt.PointingHandCursor)
                    b.setFocusPolicy(Qt.NoFocus)
                    b.setEnabled(0 <= i + paso < len(estado["orden"]))
                    b.clicked.connect(lambda _=False, c=cual, p_=paso: mover(c, p_))
                    h.addWidget(b)
                lista.addWidget(fila)

        def sugerido():
            estado["orden"] = list(TARJETAS)
            estado["on"] = set(DEFECTO_TARJETAS)
            guardar()
            pintar()

        pintar()
        abajo = QHBoxLayout()
        abajo.addStretch(1)
        abajo.addWidget(self._boton("Orden sugerido", sugerido))
        v.addLayout(abajo)

        # monedas: cuáles salen en la carátula
        elegidas_m = list((self.cfg.get("pin") or {}).get("monedas") or ["USD", "EUR"])
        chips = {}
        renglon_m = QWidget()
        rm = QVBoxLayout(renglon_m)
        rm.setContentsMargins(0, 0, 0, 0)
        rm.setSpacing(6)
        codigos = list(D.MONEDAS)
        for grupo in (codigos[:4], codigos[4:]):
            r = QHBoxLayout()
            r.setSpacing(6)
            for m in grupo:
                b = QPushButton(D.MONEDAS[m][0])
                b.setObjectName("chip")
                b.setCheckable(True)
                b.setChecked(m in elegidas_m)
                b.setCursor(Qt.PointingHandCursor)
                chips[m] = b
                b.toggled.connect(lambda *_: self._sub("pin", "monedas", [x for x in codigos if chips[x].isChecked()]))
                r.addWidget(b)
            r.addStretch(1)
            rm.addLayout(r)
        monedas = Fila("Monedas", QLabel(""), "Cuántos pesos vale cada una. Se actualiza cada media hora.")
        monedas.layout().addWidget(renglon_m)
        acciones = Fila("Acciones", self._sub_campo("pin", "acciones", "", ancho=240, placeholder="AAPL, NVDA, WALMEX.MX"),
                        "Los símbolos separados por coma, como en Yahoo Finanzas; las de la Bolsa Mexicana con .MX. "
                        "Precio y cuánto cambió contra el cierre de ayer, cada 5 min.")
        return self._tarjeta([caja, monedas, acciones])

    def _quien_habla(self):
        from . import hablantes as HB
        token = CampoSecreto(bool(HB.leer_token()), "hf_…")
        token.setFixedWidth(240)
        estado = QLabel("")
        estado.setObjectName("desc")
        estado.setWordWrap(True)

        boton = QPushButton("Instalar")
        boton.setObjectName("primario")
        boton.setCursor(Qt.PointingHandCursor)
        boton.setFocusPolicy(Qt.NoFocus)          # al deshabilitarse no le pasa el foco (ni selecciona) al token
        modo = {"v": ""}

        def poner_estado(texto):
            if estado.property("t") != texto:     # no reescribir cada 1.5 s (si no, se pierde el clic en un link)
                estado.setProperty("t", texto)
                label_con_links(estado, texto)

        def pintar():
            ins = HB.instalando
            if ins["activo"]:
                poner_estado(ins["texto"])
                modo["v"] = "ocupado"
                boton.setEnabled(False)
                boton.setText("Instalando")
                return
            listo = HB.instalado()
            if ins["ok"] is not None:
                poner_estado(ins["texto"])
            elif listo and HB.leer_token():
                n = len(HB.voces())
                poner_estado("Listo: las grabaciones nuevas separan quién habla." +
                               (f" Reconoce {n} voz{'es' if n != 1 else ''}." if n else ""))
            elif listo:
                poner_estado("Instalado. Falta tu token de Hugging Face.")
            else:
                poner_estado("No está instalado. Mientras, Ónix marca «Tú» y «Llamada» en llamadas.")
            boton.setEnabled(True)
            if ins.get("cpu"):
                modo["v"], texto = "instalar", "Usar mi NVIDIA"
            elif ins["ok"] and "Reinicia" in ins["texto"]:
                modo["v"], texto = "reiniciar", "Reiniciar Ónix"
            elif listo:
                modo["v"], texto = "revisar", "Revisar"
            else:
                modo["v"], texto = "instalar", "Instalar (unos 2 GB)"
            boton.setText(texto)

        def guardar():
            if not token.nuevo():
                return
            try:
                HB.guardar_token(token.nuevo())
                token.marcar(True)
            except Exception as e:
                estado.setText(str(e))
                return
            if HB.instalado():
                HB.revisar()                       # con el token ya puede bajar el modelo y ver que todo jale
            pintar()
        token.editingFinished.connect(guardar)

        def clic():
            if modo["v"] == "reiniciar":
                self._reiniciar()
                return
            boton.setEnabled(False)
            HB.revisar() if modo["v"] == "revisar" else HB.instalar()
            pintar()
        boton.clicked.connect(clic)
        reloj = QTimer(estado)
        reloj.timeout.connect(pintar)
        reloj.start(1500)
        pintar()
        return self._tarjeta([
            Fila("Separar quién habla", self._sub_toggle("hablantes", "activo"),
                 "Separa a cada persona en clases y juntas (Persona 1, Persona 2…) en tu PC, gratis y sin internet. "
                 "Cuando le pones nombre a alguien en Grabaciones, aprende su voz y la reconoce en las siguientes."),
            Fila("Instalar el separador", boton, "Un clic y baja todo lo que necesita: PyTorch (con tu tarjeta NVIDIA si "
                                                 "la tienes), pyannote y el modelo de voces. Tarda unos minutos; abajo "
                                                 "ves en qué va y al final te pide reiniciar Ónix una vez."),
            Fila("Token de Hugging Face", token,
                 "1) [Crea tu cuenta](https://huggingface.co/join) si no tienes. 2) Acepta una sola vez las "
                 "[condiciones del modelo de voces](https://huggingface.co/pyannote/speaker-diarization-community-1), "
                 "si no, no deja bajarlo. 3) Crea un token de tipo Read en https://huggingface.co/settings/tokens y "
                 "pégalo aquí. Se guarda " + _donde() + "."),
            estado,
        ])

    def _extras(self):
        semana = self._tarjeta([
            Fila("Planear mi semana el domingo", self._sub_toggle("plan_semana", "activo"),
                 "El domingo a las 7 pm te manda a la app bloques para tus entregas de Canvas en tus huecos libres "
                 "del calendario, con un botón para agregar cada uno. También cuando le dices «planéame la semana»."),
            Fila("Horario entre semana", self._sub_campo("plan_semana", "entre_semana", "16:00-22:00", 200,
                                                        "16:00-22:00"), "Cuándo te puede poner a trabajar (puedes poner varios: 7:00-8:00,16:00-22:00)."),
            Fila("Horario fin de semana", self._sub_campo("plan_semana", "fin_de_semana", "10:00-14:00,16:00-20:00",
                                                         200, "10:00-14:00"), ""),
            Fila("Máximo de horas al día", self._sub_campo("plan_semana", "max_horas_dia", "4", 60, "4"), ""),
        ])
        estudio = self._tarjeta([
            Fila("Repaso antes de examen", self._sub_toggle("estudio", "avisar"),
                 "La noche antes de un examen o quiz de Canvas (8 pm) te ofrece preguntas o un audio de repaso con "
                 "tus clases grabadas. Cuando quieras: «hazme preguntas de la clase de X» o «repaso en audio»."),
        ])
        pedidos = self._tarjeta([
            Fila("Rastrear mis pedidos", self._sub_toggle("pedidos", "activo", defecto=False),
                 "Lee los correos de tiendas y paqueterías en tu Gmail (solo lectura) y te avisa cuando un pedido sale, "
                 "llega hoy, se entrega o lleva 3 días sin moverse. Necesita Gmail conectado en Cuenta."),
            Fila("Precios", QLabel(""), "Mándale un link y dile «avísame si baja de 500»; revisa cada 6 horas. "
                                        "Pregúntale «qué precios vigilas»."),
        ])
        gamz = self._tarjeta([
            Fila("Seguimientos de GAMZ", self._sub_toggle("gamz", "seguimiento"),
                 "Entre semana a las 10 am te dice a qué prospectos te toca escribirles, con un botón para que te haga "
                 "el borrador. Cotizaciones: «hazle una cotización a X», quedan en Escritorio\\Ónix\\GAMZ."),
        ])
        conf_pin = self.cfg.get("pin") or {}
        try:
            import socket
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("192.168.1.1", 9))
            ip = s.getsockname()[0]
            s.close()
        except Exception:
            ip = "?"
        token = QLineEdit(conf_pin.get("token", "") or "(se crea al prenderlo y reiniciar)")
        token.setObjectName("campo")
        token.setReadOnly(True)
        token.setFixedWidth(260)
        pin = self._tarjeta([
            Fila("Ónix Pin", self._sub_toggle("pin", "activo", defecto=False, reinicio=True),
                 "Prende el puente para que el Pin te oiga por Wi-Fi, te conteste con la voz de Ónix, enseñe cosas en "
                 "su pantalla y mande sus grabaciones a resumir. Solo en tu red: hay que dejar pasar el puerto en el "
                 "firewall (FIREWALL_PIN.bat del software del Pin)."),
            Fila("Despertador", QLabel(""), "Tus alarmas («despiértame a las 7», «pon un despertador a las 6:30») se "
                                              "guardan en el Pin y suena él solo, aunque la PC esté apagada. Empieza "
                                              "bajito y sube; un toque la pospone 9 minutos y mantener el botón la apaga."),
            Fila("Notificaciones en el Pin", self._sub_toggle("pin", "notificaciones"),
                 "Las de tus apps importantes (las mismas de la isla) salen unos segundos en la pantalla del Pin."),
            Fila("Regresar a las caritas", self._pin_combo("volver", [("5 s", 5), ("8 s", 8), ("15 s", 15), ("30 s", 30),
                                                                      ("1 min", 60)], 8),
                 "Después de cuánto, sin tocar la corona, deja la carátula y regresa a los ojos."),
            Fila("Dormirse", self._pin_combo("dormir", [("30 s", 30), ("1 min", 60), ("2 min", 120), ("5 min", 300),
                                                        ("Nunca", 0)], 60),
                 "Sin usarlo, los ojos se duermen y baja el brillo (ahorra pila). Despierta con la corona o si llega algo."),
            Fila("Hora en las caritas", self._sub_toggle("pin", "esfera_hora", defecto=False),
                 "La hora arriba de los ojos, para no tener que girar a la carátula."),
            Fila("Clima en las caritas", self._sub_toggle("pin", "esfera_clima", defecto=True),
                 "Abajo de los ojos, la temperatura de ahorita y un dibujito: sol, nube, lluvia, o una gota si va "
                 "a llover en las próximas horas."),
            Fila("Modo noche", self._sub_toggle("pin", "noche_activa"),
                 "Caritas dormidas, brillo mínimo y sin notificaciones. Las alarmas sí suenan."),
            Fila("Horario de noche", self._pin_horas(), "A qué hora empieza y a qué hora se quita el modo noche."),
            Fila("Dirección para el firmware", QLabel(f"{ip}:{conf_pin.get('puerto', 8766)}"), "ONIX_HOST y ONIX_PUERTO en config_local.h"),
            Fila("Token", token, "ONIX_TOKEN en config_local.h. No lo compartas."),
        ])
        _ = estudio                                   # se pasó a la hoja Clases
        return self._hoja("Extras", [self._grupo("Semana"), semana,
                                     self._grupo("Pedidos y precios"), pedidos, self._grupo("GAMZ"), gamz,
                                     self._grupo("Ónix Pin"), pin,
                                     self._grupo("Carátulas del Pin"), self._caratulas_pin()])

    # ------------------------------------------------------------ Clases: grabaciones, plantillas, repaso y firma
    def _clases(self):
        plantillas = self._tarjeta([
            Fila("Plantillas de notas", self._boton("Ver y editar", lambda: self.al_cambiar("abrir_grabaciones", None)),
                 "Cómo se hacen las notas de cada grabación: las de tus clases (IoT, Epistemologías, Un viaje a mi "
                 "interior), las de fábrica y las tuyas. Se escoge sola por lo que dices al grabar o por la materia de "
                 "tu calendario. En la app (Grabaciones, arriba a la derecha) también se crean con la IA."),
            Fila("Si nada cuadra, que la escoja la IA", self._toggle("plantilla_con_ia"),
                 "Lee los primeros minutos y escoge la plantilla que le queda (una llamada cortita a Haiku)."),
            Fila("Quitar ruido de fondo", self._toggle("limpiar_ruido"),
                 "Limpia ventilador, aire y zumbidos antes de transcribir. El audio que se guarda no se toca."),
            Fila("Marcar un momento", QLabel("Ctrl + Alt + M"),
                 "Mientras grabas, o di «marca esto» / «esto viene en el examen». Las notas le dan prioridad."),
        ])
        noche = self._tarjeta([
            Fila("Lo que grabé hoy", self._sub_toggle("resumen_noche", "activo"),
                 "Solo si grabaste algo: de cada clase lo principal, lo pendiente y lo que viene mañana, en la app."),
            Fila("Hora", self._sub_campo("resumen_noche", "hora", "21:30", 80, "21:30"), ""),
        ])
        repaso = self._tarjeta([
            Fila("Tarjetas y preguntas", QLabel(""), "Cada clase grabada trae su repaso en Grabaciones de la app. "
                                                     "Dile «hazme preguntas de …» y te llegan a la app."),
            Fila("Repaso antes de examen", self._sub_toggle("estudio", "avisar"),
                 "La noche antes de un examen o quiz de Canvas (8 pm) te ofrece preguntas o un audio de repaso."),
        ])
        return self._hoja("Clases", [self._grupo("Notas de tus grabaciones"), plantillas,
                                     self._grupo("Resumen de la noche"), noche,
                                     self._grupo("Repaso"), repaso,
                                     self._grupo("Quién habla en tus grabaciones"), self._quien_habla(),
                                     self._grupo("Tu firma"), self._seccion_firma()])

    def _seccion_firma(self):
        from PySide6.QtWidgets import QFileDialog
        from . import firmar as FI
        estado = QLabel("")
        estado.setObjectName("desc")

        def pintar():
            estado.setText("Ya está guardada (solo en esta PC y en tu nube)." if FI.hay_firma() else
                           "Todavía no hay firma.")

        def elegir():
            ruta, _ = QFileDialog.getOpenFileName(self, "Foto de tu firma", "", "Imágenes (*.png *.jpg *.jpeg *.webp)")
            if not ruta:
                return
            try:
                FI.guardar_firma(open(ruta, "rb").read())
                pintar()
            except Exception as e:
                estado.setText(f"No pude sacar la firma de esa imagen: {e}")

        def borrar():
            FI.borrar_firma()
            pintar()
        pintar()
        botones = QWidget()
        bl = QHBoxLayout(botones)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(self._boton("Elegir imagen", elegir))
        bl.addWidget(self._boton("Borrar", borrar))
        return self._tarjeta([
            Fila("Tu firma", botones, "Una foto de tu firma en hoja blanca (le quito el fondo), o dibújala en la app "
                                      "(Ajustes › Tu firma). Luego mándale un PDF o Word y dile «fírmalo». Es una imagen "
                                      "de tu firma, no la e.firma del SAT."),
            estado,
        ])

    # ------------------------------------------------------------ Compras
    def _compras(self):
        from . import compras as CO
        conf = self.cfg.get("compras") or {}
        activo = Toggle(bool(conf.get("activo")))

        def cambiar(clave, valor):
            c = dict(self.cfg.get("compras") or {})
            c[clave] = valor
            self.set("compras", c)
            pintar()
        activo.cambiado.connect(lambda v: cambiar("activo", v))

        def campo(clave, ancho=200, placeholder=""):
            c = QLineEdit(str((self.cfg.get("compras") or {}).get(clave, "") or ""))
            c.setObjectName("campo")
            c.setFixedWidth(ancho)
            c.setPlaceholderText(placeholder)
            c.editingFinished.connect(lambda: cambiar(clave, c.text().strip()))
            return c
        estado = QLabel("")
        estado.setObjectName("desc")
        estado.setWordWrap(True)

        def pintar():
            try:
                if not (self.cfg.get("compras") or {}).get("activo"):
                    estado.setText("Apagado. Prende el switch de arriba para que Ónix pueda armarte compras.")
                    return
                estado.setText(CO.estado(self.cfg))
            except Exception as e:
                estado.setText(f"No pude leer la cuenta de compras: {e}")
        pintar()
        tarjeta = self._tarjeta([
            Fila("Dejar que Ónix arme compras", activo, "Cuando le dices «compra...», Ónix escoge todo y llega hasta la "
                                                        "pantalla de pago, te avisa en la app con el total y el link, y "
                                                        "ahí tú pones tu tarjeta y pagas. Ónix nunca le da clic a pagar."),
            Fila("Presupuesto al mes", campo("tope_mes", 120, "$ 1,000"), "Te avisa si una compra se pasa de lo que te queda "
                                                                          "en el mes (vacío = sin tope)."),
            Fila("Máximo por compra", campo("tope_compra", 120, "$ 500"), "Te avisa si una compra pasa de esto."),
            estado,
        ])
        perfil = self.cfg.get("perfil") or {}
        filas = []
        for clave, etq in CO.CAMPOS_PERFIL:
            c = QLineEdit(str(perfil.get(clave, "") or ""))
            c.setObjectName("campo")
            c.setFixedWidth(260)

            def guardar(cl=clave, w=c):
                p = dict(self.cfg.get("perfil") or {})
                p[cl] = w.text().strip()
                self.set("perfil", p)
            c.editingFinished.connect(guardar)
            filas.append(Fila(etq, c))
        datos = self._tarjeta(filas)
        cuentas = QLabel(CO.lista())
        cuentas.setObjectName("desc")
        cuentas.setWordWrap(True)
        contras = self._tarjeta([Fila("Cuentas que Ónix te creó", QLabel(""),
                                      "Las contraseñas se generan solas y se guardan " + _donde() + ", no en "
                                      "archivos. Pídele «pásame la contraseña de X» y te llega a la "
                                      "app (se borra en 2 minutos)."), cuentas])
        return self._hoja("Compras", [self._grupo("Compras y presupuesto"), tarjeta,
                                      self._grupo("Tus datos para registrarte"), datos,
                                      self._grupo("Contraseñas"), contras])

    # ------------------------------------------------------------ Cuenta
    def _cuenta(self):
        self.aviso = QLabel("")
        self.aviso.setObjectName("desc")
        from .uso import hay_sesion
        from . import llave_gamz as LG
        hay = hay_sesion()
        estado = QLabel("Conectada" if hay else "Inicia sesión en Claude Code")
        estado.setStyleSheet(f"color:{'#97BBAA' if hay else '#BEAF91'}; font:600 13px 'IBM Plex Sans', 'Segoe UI';")
        if LG.es_cliente():
            # un cliente de GAMZ: piensa con la llave de GAMZ (su uso lo ve Alex). Su sesión de Claude Code solo sirve
            # para ver las rayas de uso de su propio plan en la isla, y no se le pide ninguna API key
            claude = self._tarjeta([
                Fila("Con qué piensa", QLabel("Incluido con tu Ónix"),
                     "Ónix piensa con la cuenta de GAMZ: no necesitas plan de Claude ni API key."),
                Fila("Tu sesión de Claude Code", estado,
                     "Solo para ver el uso de tu propio plan de Claude en la isla (Apariencia, Uso de Claude). Si no usas "
                     "Claude Code, no hace falta."),
            ])
        else:
            # Alex: piensa con su API key (la misma que usan sus clientes). Su sesión de Claude Code ya no piensa, solo
            # da las rayas de uso de su plan en la isla
            con_api = bool(str(self.cfg.get("api_key") or "").strip()) and not str(self.cfg.get("api_key")).startswith("sk-ant-oat")
            api = self._campo("api_key", oculto=True, placeholder="Empieza con sk-ant-api")
            claude = self._tarjeta([
                Fila("API key", api,
                     "Con esta llave piensa Ónix: el chat, las tareas y los resúmenes. Se cobra por uso en la Console "
                     "(https://console.anthropic.com/settings/keys) y es la misma que usan tus invitados."
                     if con_api else
                     "Ponla aquí (se crea en https://console.anthropic.com/settings/keys) y Ónix piensa con la API. Mientras "
                     "no la pongas, usa tu sesión de Claude Code y gasta de los límites de tu plan."),
                Fila("Sesión de Claude Code", estado,
                     "Solo para ver el uso de tu plan en la isla (Apariencia, Uso de Claude)." if con_api else
                     "Sin API key, Ónix piensa con esta sesión ([instalar Claude Code](https://claude.com/claude-code))."),
            ])
        al_cel = self._tarjeta([
            Fila("Contestarte con audio", self._seg("audio_al_cel", [("Si se lo pides", "pedido"), ("Siempre", "siempre")]),
                 "Cuando le escribes desde la app, además del texto te deja la respuesta con su voz en «Te mandé». "
                 "«Si se lo pides» es cuando le dices «dímelo en audio» o «mándame un audio»."),
        ])
        spotify = self._seccion_spotify()
        contactos = self._tabla_contactos()
        # una PC recién instalada sin conectar: lo primero que ve al abrir Ajustes es cómo conectarla (antes había que
        # saber que estaba hasta abajo de General › Mi nube; al primer cliente se lo tuvieron que decir)
        primero = [self._grupo("Conecta esta PC con tu Ónix"), self._seccion_mi_nube()] if sin_nube() else []
        return self._hoja("Cuenta", primero + [self._grupo("Claude"), claude, self._grupo("La app del cel"), al_cel,
                                     self._grupo("Alarmas en tu celular"), self._seccion_ntfy(),
                                     self._grupo("Gmail y Calendar"), self._seccion_google(),
                                     self._grupo("Tec (Canvas)"), self._seccion_canvas(),
                                     self._grupo("Spotify"), spotify,
                                     self._grupo("Contactos de WhatsApp"), contactos, self.aviso])

    def _seccion_ntfy(self):
        from .celular import configuracion
        c = configuracion(self.cfg)
        tema = QLineEdit(c["tema"])
        tema.setObjectName("campo")
        tema.setReadOnly(True)
        tema.setFixedWidth(240)
        estado = QLabel()

        def pintar():
            p = self.cfg.get("pushover") or {}
            listo = (p if (p.get("usuario") and p.get("token")) else (self.cfg.get("ntfy") or {})).get("listo")
            estado.setText("Conectado" if listo else "Sin probar")
            estado.setStyleSheet(f"color:{'#97BBAA' if listo else '#999A97'}; font:600 13px 'IBM Plex Sans', 'Segoe UI';")

        pintar()
        reloj = QTimer(estado)
        reloj.timeout.connect(lambda: estado.isVisible() and pintar())
        reloj.start(2000)

        def copiar():
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(c["tema"])
            self.aviso.setText("Tema copiado")

        botones = QWidget()
        bl = QHBoxLayout(botones)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        bl.addWidget(estado)
        bl.addWidget(self._boton("Probar alarma", lambda: self.al_cambiar("ntfy_probar", None)))
        usuario = self._campo("usuario", sub=["pushover", "usuario"], oculto=True, placeholder="Tu User Key", aviso=None)
        token = self._campo("token", sub=["pushover", "token"], oculto=True, placeholder="El API Token de tu app", aviso=None)
        cada = Segmento([("10 s", "10"), ("15 s", "15"), ("30 s", "30")],
                        str(int((self.cfg.get("pushover") or {}).get("cada", 10))))

        def guardar_cada(v):
            p = dict(self.cfg.get("pushover") or {})
            p["cada"] = int(v)
            self.set("pushover", p)

        cada.cambiado.connect(guardar_cada)
        return self._tarjeta([
            Fila("iPhone: Pushover, User Key", usuario, "Los avisos de la app son notificaciones normales. En iPhone, [Pushover](https://pushover.net) suena "
                                                        "aunque tengas el cel en silencio y repite hasta que la atiendes "
                                                        "(30 días gratis, luego 5 USD una vez). Tu User Key sale arriba en "
                                                        "la app; en Settings de Pushover prende Critical Alerts."),
            Fila("iPhone: Pushover, API Token", token, "En pushover.net/apps/build crea una app llamada Ónix y pega aquí "
                                                       "su API Token."),
            Fila("Que suene cada", cada, "Cada cuánto vuelve a sonar la alarma en el iPhone hasta que la atiendes."),
            Fila("Android: tu tema de ntfy", tema, "Instala [ntfy](https://ntfy.sh/#subscribe-phone) (gratis), toca + y suscríbete a este tema. En los ajustes "
                                                   "de ntfy prende \u201cSeguir sonando en prioridad máxima\u201d."),
            Fila("Copiar el tema", self._boton("Copiar", copiar), ""),
            Fila("Prueba", botones, "Te llega una alarma de prueba (por Pushover si pegaste tus llaves, si no por ntfy): "
                                    "atiéndela en el celular y queda conectado."),
        ])

    def _seccion_spotify(self):
        from .spotify import Spotify, TABLERO
        sp = Spotify(self.cfg, _abrir)
        cid = self._campo("client_id", sub=["spotify", "client_id"], placeholder="Pega el Client ID", aviso=None)
        uri = QLineEdit(sp.redirect())
        uri.setObjectName("campo")
        uri.setReadOnly(True)
        uri.setFixedWidth(240)
        estado = QLabel()
        tonos = {"verde": "#97BBAA", "gris": "#999A97", "amarillo": "#BEAF91", "rojo": "#DB6D60"}
        espera = {"desde": 0.0, "aviso": None}     # login en curso (hora del clic) y aviso que se queda puesto

        def pintar(texto, tono):
            if estado.text() != texto:
                estado.setText(texto)
                estado.setStyleSheet(f"color:{tonos[tono]}; font:600 13px 'IBM Plex Sans', 'Segoe UI';")

        def revisar():
            """Cada segundo mientras se ve: el login se termina en el navegador, aquí solo se refleja."""
            if espera["desde"]:
                fin = sp.estado_login()
                if fin.get("fin", 0) >= espera["desde"]:
                    espera["desde"] = 0
                    if not fin.get("ok"):
                        espera["aviso"] = ("No se conectó, dale otra vez", "rojo")
                elif time.time() - espera["desde"] < 300:
                    return pintar("Termina en el navegador", "amarillo")
                else:                                   # cerró el navegador sin terminar
                    espera["desde"] = 0
            pintar(*(espera["aviso"] or sp.resumen()))

        def conectar():
            espera["aviso"] = None
            if not sp.client_id():
                espera["aviso"] = ("Pega primero el Client ID", "rojo")
            else:
                espera["desde"] = time.time()
                self.al_cambiar("spotify_conectar", None)
            revisar()

        def desconectar():
            espera.update(desde=0.0, aviso=None)
            self.al_cambiar("spotify_desconectar", None)
            revisar()

        revisar()
        reloj = QTimer(estado)
        reloj.timeout.connect(lambda: estado.isVisible() and revisar())
        reloj.start(1000)

        cont = QWidget()
        cl = QHBoxLayout(cont)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(8)
        cl.addWidget(estado)
        cl.addWidget(self._boton("Conectar", conectar))
        cl.addWidget(self._boton("Quitar", desconectar))
        return self._tarjeta([
            Fila("Client ID", cid, "1) Abre el [panel de Spotify](https://developer.spotify.com/dashboard) y crea una app. 2) En Redirect URI pega la dirección de "
                                   "abajo y marca Web API. 3) En User Management agrega el correo de tu cuenta de "
                                   "Spotify. 4) Copia el Client ID y pégalo aquí."),
            Fila("Redirect URI", uri, "Cópiala tal cual al crear la app en Spotify."),
            Fila("Panel de Spotify", self._boton("Abrir panel", lambda: _abrir(TABLERO)), "developer.spotify.com/dashboard"),
            Fila("Conexión", cont, "Inicias sesión una vez y Ónix ya puede poner tus canciones. Desde 2026 Spotify "
                                   "pide que tu cuenta sea Premium para que estas apps funcionen."),
        ])

    def _tabla_contactos(self):
        datos = _leer_contactos()
        tabla = QTableWidget(0, 2)
        tabla.setHorizontalHeaderLabels(["Nombre", "Número (52 + 10 dígitos)"])
        tabla.verticalHeader().setVisible(False)
        tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tabla.setEditTriggers(QAbstractItemView.AllEditTriggers)
        tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        tabla.setFixedHeight(220)
        cargando = [True]

        def fila(nom="", num=""):
            r = tabla.rowCount()
            tabla.insertRow(r)
            tabla.setItem(r, 0, QTableWidgetItem(nom))
            tabla.setItem(r, 1, QTableWidgetItem(num))
            return r

        def vacia(r):
            return all(not (tabla.item(r, c) and tabla.item(r, c).text().strip()) for c in (0, 1))

        def asegurar_fila_vacia():
            # siempre queda UNA fila vacía al final para escribir el siguiente contacto
            if tabla.rowCount() == 0 or not vacia(tabla.rowCount() - 1):
                fila()

        for nom, num in datos.items():
            fila(nom, str(num))
        asegurar_fila_vacia()
        cargando[0] = False

        def guardar():
            if cargando[0]:
                return
            nuevo = {}
            for r in range(tabla.rowCount()):
                n, v = tabla.item(r, 0), tabla.item(r, 1)
                if n and v and n.text().strip() and v.text().strip():
                    nuevo[n.text().strip()] = "".join(ch for ch in v.text() if ch.isdigit())
            _guardar_contactos(nuevo)
            self.al_cambiar("contactos", nuevo)
            self.aviso.setText(f"Guardado: {len(nuevo)} contacto{'s' if len(nuevo) != 1 else ''}. Ya puedes usarlos.")
            cargando[0] = True
            asegurar_fila_vacia()
            cargando[0] = False

        def agregar():
            asegurar_fila_vacia()
            r = tabla.rowCount() - 1
            tabla.scrollToBottom()
            tabla.setCurrentCell(r, 0)
            tabla.editItem(tabla.item(r, 0))

        def quitar():
            filas = sorted({i.row() for i in tabla.selectedIndexes()}, reverse=True)
            if not filas:
                self.aviso.setText("Selecciona el contacto que quieres quitar.")
                return
            cargando[0] = True
            for r in filas:
                tabla.removeRow(r)
            cargando[0] = False
            guardar()

        tabla.itemChanged.connect(lambda *_: guardar())
        cont = QWidget()
        cont.setObjectName("envoltura")
        lay = QVBoxLayout(cont)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(tabla)
        botones = QHBoxLayout()
        botones.addWidget(self._boton("Agregar contacto", agregar))
        botones.addWidget(self._boton("Quitar seleccionado", quitar))
        botones.addStretch(1)
        lay.addLayout(botones)
        return cont

    # ------------------------------------------------------------ Rutinas y resumen de la mañana
    def _rutinas(self):
        from . import rutinas as RU
        self._lista_rutinas = [dict(r) for r in RU.lista(self.cfg)]
        self._caja_rutinas = QVBoxLayout()
        self._caja_rutinas.setSpacing(12)
        caja = QWidget()
        caja.setObjectName("envoltura")
        caja.setLayout(self._caja_rutinas)
        self._caja_rutinas.setContentsMargins(0, 0, 0, 0)
        self._guardar_rutinas_reloj = QTimer(self)
        self._guardar_rutinas_reloj.setSingleShot(True)
        self._guardar_rutinas_reloj.timeout.connect(self._guardar_rutinas)
        self._pintar_rutinas()
        botones = QHBoxLayout()
        botones.addWidget(self._boton("Agregar rutina", self._agregar_rutina))
        botones.addWidget(self._boton("Volver a las de fábrica", self._rutinas_de_fabrica))
        botones.addStretch(1)
        fila_botones = QWidget()
        fila_botones.setObjectName("envoltura")
        fila_botones.setLayout(botones)
        botones.setContentsMargins(0, 0, 0, 0)
        ayuda = QLabel("Di la frase (\u201c\u00d3nix, vamos a trabajar\u201d) y \u00d3nix hace los pasos en orden. Cada paso se "
                       "escribe como se lo dir\u00edas (\u201cabre Visual Studio Code\u201d, \u201cvolumen al 30\u201d) o lo eliges "
                       "de \u201cAgregar paso\u201d. Si le pones hora y d\u00edas, corre sola.")
        ayuda.setObjectName("desc")
        ayuda.setWordWrap(True)
        return self._hoja("Rutinas", [ayuda, caja, fila_botones, self._grupo("Resumen de la mañana"),
                                      self._seccion_manana()])

    def _pintar_rutinas(self):
        while self._caja_rutinas.count():
            w = self._caja_rutinas.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, r in enumerate(self._lista_rutinas):
            self._caja_rutinas.addWidget(self._tarjeta_rutina(i, r))

    def _tarjeta_rutina(self, i, r):
        t = QFrame()
        t.setObjectName("tarjeta")
        lay = QVBoxLayout(t)
        lay.setContentsMargins(16, 12, 16, 14)
        lay.setSpacing(7)
        cab = QHBoxLayout()
        nombre = QLineEdit(r.get("nombre", ""))
        nombre.setObjectName("nombreRutina")
        nombre.setPlaceholderText("Nombre de la rutina")
        cab.addWidget(nombre, 1)
        probar = QPushButton("Probar")
        probar.setObjectName("quitarRutina")
        probar.setCursor(Qt.PointingHandCursor)
        probar.setToolTip("La corre ahorita")
        probar.clicked.connect(lambda _=False, k=i: self.al_cambiar("rutina_probar", self._lista_rutinas[k].get("nombre", "")))
        cab.addWidget(probar)
        quitar = QPushButton("Quitar")
        quitar.setObjectName("quitarRutina")
        quitar.setCursor(Qt.PointingHandCursor)
        quitar.clicked.connect(lambda _=False, k=i: self._quitar_rutina(k))
        cab.addWidget(quitar)
        lay.addLayout(cab)

        def etiqueta(texto):
            e = QLabel(texto)
            e.setObjectName("sub")
            return e

        frases = QLineEdit(", ".join(r.get("frases", [])))
        frases.setObjectName("campo")
        frases.setPlaceholderText("vamos a trabajar, a chambear")
        pasos = QPlainTextEdit("\n".join(r.get("pasos", [])))
        pasos.setObjectName("pasos")
        pasos.setPlaceholderText("Un paso por línea")
        pasos.setFixedHeight(104)
        decir = QLineEdit(r.get("decir", ""))
        decir.setObjectName("campo")
        decir.setPlaceholderText("Listo, a darle.")
        from . import rutinas as RU
        agregar = QPushButton("Agregar paso  \u25be")
        agregar.setObjectName("accion")
        agregar.setCursor(Qt.PointingHandCursor)
        menu = QMenu(agregar)
        for texto, plantilla in RU.PASOS_SUGERIDOS:
            menu.addAction(texto, lambda p=plantilla: insertar_paso(p))
        agregar.setMenu(menu)

        def insertar_paso(plantilla):
            texto = pasos.toPlainText().rstrip("\n")
            antes = texto + ("\n" if texto else "")
            limpia = plantilla.replace("|", "")
            pasos.setPlainText(antes + limpia)
            cursor = pasos.textCursor()
            cursor.setPosition(len(antes) + max(0, plantilla.find("|")) if "|" in plantilla else len(antes + limpia))
            if "|" in plantilla and plantilla.index("|") < len(plantilla) - 1 and plantilla[plantilla.index("|") + 1].isdigit():
                # "volumen al |30": deja seleccionado el número para que solo escribas el tuyo
                fin = plantilla.index("|") + 1
                while fin < len(plantilla) and plantilla[fin].isdigit():
                    fin += 1
                cursor.setPosition(len(antes) + fin - 1, QTextCursor.KeepAnchor)
            pasos.setTextCursor(cursor)
            pasos.setFocus()

        # correr sola: hora y días
        hora = QComboBox()
        hora.addItem("No", "")
        for h in range(24):
            for m in (0, 15, 30, 45):
                hora.addItem(f"{h % 12 or 12}:{m:02d} {'am' if h < 12 else 'pm'}", f"{h:02d}:{m:02d}")
        hora.setCurrentIndex(max(0, next((k for k in range(hora.count()) if hora.itemData(k) == (r.get("hora") or "")), 0)))
        hora.setFixedWidth(120)
        dias_sel = set(r.get("dias") or [])
        botones_dia = []
        fila_dias = QHBoxLayout()
        fila_dias.setSpacing(4)
        fila_dias.addWidget(etiqueta("Correr sola"))
        fila_dias.addSpacing(6)
        fila_dias.addWidget(hora)
        fila_dias.addSpacing(10)
        for d, letra in enumerate(RU.DIAS_CORTOS):
            b = QPushButton(letra)
            b.setObjectName("dia")
            b.setFixedSize(30, 30)
            b.setCheckable(True)
            b.setChecked(d in dias_sel)
            b.setToolTip(RU.DIAS[d])
            b.setCursor(Qt.PointingHandCursor)
            botones_dia.append(b)
            fila_dias.addWidget(b)
        fila_dias.addStretch(1)

        def pintar_dias():
            activo = bool(hora.currentData())
            for b in botones_dia:
                b.setEnabled(activo)

        lay.addWidget(etiqueta("Frases que la activan (separadas por coma)"))
        lay.addWidget(frases)
        cab_pasos = QHBoxLayout()
        cab_pasos.addWidget(etiqueta("Pasos, uno por línea"))
        cab_pasos.addStretch(1)
        cab_pasos.addWidget(agregar)
        lay.addLayout(cab_pasos)
        lay.addWidget(pasos)
        lay.addWidget(etiqueta("Al terminar dice"))
        lay.addWidget(decir)
        lay.addSpacing(4)
        lay.addLayout(fila_dias)

        def cambio():
            dias = [d for d, b in enumerate(botones_dia) if b.isChecked()]
            if hora.currentData() and not dias:          # le pusiste hora y ningún día: entre semana
                dias = [0, 1, 2, 3, 4]
                for d in dias:
                    botones_dia[d].setChecked(True)
            self._lista_rutinas[i] = {
                "nombre": nombre.text().strip() or f"Rutina {i + 1}",
                "frases": [f.strip() for f in frases.text().split(",") if f.strip()],
                "pasos": [p.strip() for p in pasos.toPlainText().splitlines() if p.strip()],
                "decir": decir.text().strip(),
                "hora": hora.currentData() or "", "dias": dias}
            self._guardar_rutinas_reloj.start(600)

        for w in (nombre, frases, decir):
            w.textEdited.connect(lambda *_: cambio())
        pasos.textChanged.connect(cambio)
        hora.currentIndexChanged.connect(lambda *_: (pintar_dias(), cambio()))
        for b in botones_dia:
            b.toggled.connect(lambda *_: cambio())
        pintar_dias()
        return t

    def _guardar_rutinas(self):
        self.set("rutinas", [dict(r) for r in self._lista_rutinas])
        self.aviso_rutinas = getattr(self, "aviso_rutinas", None)

    def _agregar_rutina(self):
        self._lista_rutinas.append({"nombre": f"Rutina {len(self._lista_rutinas) + 1}", "frases": [], "pasos": [],
                                    "decir": "Listo."})
        self._pintar_rutinas()
        self._guardar_rutinas()

    def _quitar_rutina(self, i):
        if 0 <= i < len(self._lista_rutinas):
            self._lista_rutinas.pop(i)
            self._pintar_rutinas()
            self._guardar_rutinas()

    def _rutinas_de_fabrica(self):
        from . import rutinas as RU
        self._lista_rutinas = [dict(r) for r in RU.DEFECTO]
        self._pintar_rutinas()
        self._guardar_rutinas()

    def _seccion_manana(self):
        from . import clima as CL
        conf = dict(self.cfg.get("resumen_manana") or {"activo": True, "hora": "07:30"})

        def guardar_manana(**cambios):
            conf.update(cambios)
            self.set("resumen_manana", dict(conf))

        activo = Toggle(bool(conf.get("activo", True)))
        activo.cambiado.connect(lambda v: guardar_manana(activo=v))
        hora = QComboBox()
        for h in range(5, 12):
            for m in (0, 15, 30, 45):
                hora.addItem(f"{h}:{m:02d} am", f"{h:02d}:{m:02d}")
        actual = conf.get("hora", "07:30")
        hora.setCurrentIndex(max(0, next((i for i in range(hora.count()) if hora.itemData(i) == actual), 10)))
        hora.currentIndexChanged.connect(lambda i: guardar_manana(hora=hora.itemData(i)))
        hora.setFixedWidth(130)

        ciudad_actual = CL.ciudad_de_cfg(self.cfg)
        ciudad = QLineEdit(ciudad_actual["nombre"])
        ciudad.setObjectName("campo")
        ciudad.setFixedWidth(200)
        ciudad.setPlaceholderText("Querétaro")
        estado = QLabel("")
        estado.setObjectName("desc")
        busqueda = {"hilo": None, "res": None}

        def buscar():
            texto = ciudad.text().strip()
            if not texto or texto == CL.ciudad_de_cfg(self.cfg)["nombre"]:
                return
            import threading
            estado.setText("Buscando")

            def trabajo():
                try:
                    busqueda["res"] = CL.buscar_ciudad(texto) or False
                except Exception:
                    busqueda["res"] = None
            busqueda["res"] = "…"
            threading.Thread(target=trabajo, daemon=True).start()
            reloj.start(200)

        def revisar():
            r = busqueda["res"]
            if r == "…":
                return
            reloj.stop()
            if r:
                self.set("ciudad", r)
                ciudad.setText(r["nombre"])
                estado.setText(f"Listo: {r['nombre']}")
            elif r is False:
                estado.setText("No encontré esa ciudad")
            else:
                estado.setText("Sin internet, no pude buscarla")

        reloj = QTimer(ciudad)
        reloj.timeout.connect(revisar)
        ciudad.editingFinished.connect(buscar)
        caja = QWidget()
        cl = QHBoxLayout(caja)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(10)
        cl.addWidget(estado)
        cl.addWidget(ciudad)
        return self._tarjeta([
            Fila("Mandarlo a la app", activo, "Cada mañana te llega el clima, tus recordatorios del día y cómo vas "
                                                 "de Claude. Si la PC estaba apagada, llega en cuanto la prendas."),
            Fila("Hora", hora, "A qué hora te llega."),
            Fila("Tu ciudad", caja, "Para el clima (\u201c\u00d3nix, \u00bfc\u00f3mo est\u00e1 el clima?\u201d) y el resumen."),
        ])

    # ------------------------------------------------------------ Apariencia
    def _apariencia(self):
        mostrar = self._seg("mostrar", [("Siempre", "siempre"), ("Al pasar el mouse", "hover"), ("Oculto", "oculto")])
        tam = self._seg("tamano", [("Chico", "chico"), ("Mediano", "mediano"), ("Grande", "grande")])
        tema = self._seg("tema", [("Sistema", "sistema"), ("Claro", "claro"), ("Oscuro", "oscuro")])
        color_isla = self._seg("color_isla", [("Lila", "lila"), ("Orquídea", "orquidea"), ("Chicle", "chicle"),
                                              ("Perla", "perla")], defecto="lila")
        notch = self._tarjeta([
            Fila("Mostrar", mostrar, "Siempre deja la barra visible arriba; “al pasar el mouse” la esconde "
                                     "hasta que llevas el cursor al borde de arriba."),
            Fila("Tamaño", tam, "Qué tan grande se ve la isla."),
            Fila("Tema", tema, "Oscuro, claro, o que siga el color de Windows."),
            Fila("Uso de Claude", self._toggle("uso_isla", defecto=False), "Las rayas de cuánto llevas de tu plan de Claude (la "
                 "sesión de 5 horas y la semana): afuera, junto a la gomita, y adentro, al abrir la isla. Vienen apagadas. "
                 "Salen de tu sesión de Claude Code (Cuenta)."),
            Fila("Cambia de color con lo que hace", self._toggle("gomita_colores", defecto=True),
                 "Azul cuando escucha, amarillo cuando te pregunta, verde cuando termina y rojo si algo falla. Apagado, "
                 "la gomita se queda de su color y lo que hace se ve en sus ojos y en el texto."),
            Fila("Color de la gomita", color_isla, "El color de la gomita en reposo. Ninguno se parece a los de sus estados (azul, amarillo, verde, rojo), así siempre notas cuando cambia. También lo cambias desde el panel de la isla."),
        ])
        bloques = [self._grupo("La isla"), notch]
        from . import arriba as AR
        if sys.platform == "win32" and (AR.instalado() or (rutas.RECURSOS / "lanzador" / "OnixArriba.exe").exists()):
            bloques.append(self._encima_de_todo())
        return self._hoja("Apariencia", bloques)

    def _encima_de_todo(self):
        """Un botón que pone la isla sobre todo en Windows (uiAccess): pide permiso de administrador una sola vez."""
        from . import arriba as AR
        boton = QPushButton("Activar")
        boton.setCursor(Qt.PointingHandCursor)
        boton.setFocusPolicy(Qt.NoFocus)
        estado = QLabel("")
        estado.setObjectName("desc")
        estado.setWordWrap(True)
        modo = {"v": ""}

        def pintar():
            c = AR.cambiando
            if c["activo"]:
                modo["v"] = ""
                boton.setEnabled(False)
                boton.setText("Esperando permiso")
                estado.setText(c["texto"])
                return
            boton.setEnabled(True)
            puesto, activo = AR.instalado(), AR.activo()
            if puesto and not activo:
                modo["v"], texto = "reiniciar", "Reiniciar Ónix"
                aviso = "Ya quedó. Falta reiniciar Ónix para que tome el cambio."
            elif puesto and AR.lanzador_desactualizado():
                modo["v"], texto = "instalar", "Poner el nuevo"
                aviso = "Activo. Hay un lanzador nuevo: vuelve a pedir permiso una vez para ponerlo."
            elif puesto:
                modo["v"], texto = "quitar", "Quitar"
                aviso = "Activo: la isla queda sobre todo, incluso lo que otras apps dejan siempre visible."
            else:
                modo["v"], texto = "instalar", "Activar"
                aviso = "Desactivado."
            if c["ok"] is False:
                aviso = c["texto"]
            boton.setText(texto)
            estado.setText(aviso)

        def clic():
            if modo["v"] == "reiniciar":
                self._reiniciar()
                return
            if modo["v"] in ("instalar", "quitar"):
                AR.cambiar_aparte(quitar=modo["v"] == "quitar", al_terminar=self._reiniciar)
            pintar()

        boton.clicked.connect(clic)
        reloj = QTimer(estado)
        reloj.timeout.connect(pintar)
        reloj.start(1000)
        pintar()
        return self._tarjeta([
            Fila("Encima de todo", boton,
                 "Windows solo deja ponerse sobre todo a programas firmados que viven en Program Files. Con un clic "
                 "Ónix pone ahí su lanzador y Windows te pide permiso una sola vez; las actualizaciones ya no lo "
                 "piden. Funciona junto con «Encima» de los ajustes del cel."),
            estado,
        ])

    # ------------------------------------------------------------ General
    def _general(self):
        voces = self._combo_voz()
        vel = self._combo_velocidad()
        modelo = Segmento([("Automático", "auto"), ("Rápido", "rapido"), ("Potente", "potente")],
                          self.cfg.get("cerebro", "auto"))
        modelo.cambiado.connect(lambda v: self.set("cerebro", v))
        tareas = Segmento([("Sonnet", "sonnet"), ("Opus", "opus")],
                          "sonnet" if "sonnet" in str(self.cfg.get("modelo_tareas", "opus")) else "opus")
        tareas.cambiado.connect(lambda v: self.set("modelo_tareas", v))
        corrector = Segmento([("Haiku", "haiku"), ("Sonnet", "sonnet")],
                             "haiku" if "haiku" in str(self.cfg.get("modelo_corregir", "sonnet")) else "sonnet")
        corrector.cambiado.connect(lambda v: self.set("modelo_corregir", v))
        voz = self._tarjeta([
            Fila("Modo", self._modo_cerebro(),
                 "Ónix: el de siempre, con Claude; ve, contesta y hace cosas en tu compu. Privado: otro modelo en Venice "
                 "que, según Venice, no guarda nada; aquí tampoco se guarda la plática. Ve tu pantalla y contesta, pero no "
                 "actúa (nada de clics, correos ni compras). Sin filtros: como privado, con un modelo sin filtros; lo "
                 "prendes aceptando los riesgos."),
            Fila("Qué tanto habla", self._seg("habla", [("Callado", "callado"), ("Breve", "breve"), ("Platicador", "platicador")]),
                 "Callado: no dice nada, todo queda escrito en la isla. Breve: solo te dice lo que le preguntas, en una "
                 "frase (lo demás queda escrito). Platicador: dice todo. También: «Ónix, habla menos / habla más»."),
            Fila("Cómo te habla", self._seg("tono", [("Respetuoso", "respetuoso"), ("Casual", "casual"), ("De compas", "compa")], defecto="casual"),
                 "Respetuoso: de usted y formal. Casual: educado, con un «jefe» de vez en cuando. De compas: bien relajado, "
                 "con sus «qué onda» y alguna grosería ligera. En tareas y mensajes a otros siempre escribe educado."),
            Fila("Voz", voces, "La voz con que te habla (necesita internet)."),
            Fila("Velocidad", vel, "Qué tan rápido habla."),
            Fila("Cerebro", modelo, "Automático: Haiku para órdenes cortas (rápido y gasta poco de tu plan) y Sonnet "
                                    "para lo que hay que pensar. Rápido: siempre Haiku. Potente: siempre Sonnet."),
            Fila("Tareas y trabajos largos", tareas, "Con qué resuelve tus tareas y arma documentos (con tu formato "
                                                     "del Tec). Opus es el mejor y gasta más de tu plan."),
            Fila("Proyectos", self._seg("esfuerzo_proyectos", [("Normal", "medium"), ("Más cuidado", "high")], defecto="medium"),
                 "Los Proyectos (videos, Docs y «dile a Claude en mi repo») van con Sonnet. Normal alcanza para casi todo; "
                 "Más cuidado piensa más y gasta más."),
            Fila("Corrector de ortografía", corrector,
                 "Con qué corrige lo que escribes («corrige mis faltas»): con tus palabras y tu estilo. Sonnet pone "
                 "mejor las comas y los signos; Haiku es más rápido y gasta menos."),
        ])
        from . import huella as H
        registrar = self._boton("Registrar mi voz", lambda: self.al_cambiar("voz_registrar", True))
        conducta = self._tarjeta([
            Fila("Solo mi voz", self._toggle("solo_mi_voz", defecto=False),
                 "Solo te hace caso a ti: si alguien más dice algo que suena a «Ónix», lo ignora. Primero registra "
                 "tu voz." + (" Tu voz ya está registrada." if H.registrada() else "")),
            Fila("Registrar mi voz", registrar, "Te pide 5 frases cortas (en la isla). Hazlo en un lugar callado; "
                                                "si un día no te reconoce, regístrala otra vez."),
            Fila("Interrumpir hablando", self._toggle("interrumpir_hablando", reinicio=True),
                 "Dices su nombre mientras habla y se calla al instante."),
            Fila("Seguir sin repetir el nombre", self._toggle("followup_automatico", reinicio=True),
                 "Después de contestarte deja el micro abierto unos segundos, tipo Meta glasses."),
            Fila("Contar mis horas por proyecto", self._toggle("contar_horas", reinicio=True),
                 "Ve en qué proyecto trabajas (VS Code, terminal, el nombre en la ventana) y lo apunta en "
                 "Escritorio\\Ónix\\Horas.xlsx. Solo guarda tiempos, no lo que ves."),
        ])
        cc = Segmento([("A los 2 min", "2"), ("A los 5 min", "5"), ("Nunca", "nunca")],
                      "nunca" if self.cfg.get("aprobar_claude_desde_cel_min", 2) is None
                      else str(self.cfg.get("aprobar_claude_desde_cel_min", 2)))
        cc.cambiado.connect(lambda v: self.set("aprobar_claude_desde_cel_min", None if v == "nunca" else int(v)))
        claude_cel = self._tarjeta([
            Fila("Permisos de Claude Code al cel", cc, "Si Claude Code te pide permiso y llevas este tiempo sin tocar la "
                                                       "PC, te llega a la app con Permitir y Negar. Si vuelves a la PC, "
                                                       "te pregunta ahí como siempre."),
        ])
        notif = self._seccion_notificaciones()
        inicio = self._tarjeta([
            Fila("Abrir al prender la PC", self._toggle_inicio(),
                 "Ónix se abre solo cada vez que prendes la PC."),
            Fila("Esta es mi otra compu", self._toggle("segunda_compu", reinicio=True, defecto=False),
                 "Préndelo solo si tu Ónix principal vive en otra compu. Esta se queda de respaldo: atiende la app y el "
                 "Pin cuando la principal está apagada, y desde App › Tu PC puedes escoger ver esta pantalla o la otra."),
            Fila("Carpeta de datos", self._boton("Abrir carpeta", lambda: _abrir(AQUI)),
                 "Aquí viven la configuración, el log y los archivos de Ónix."),
            Fila("Reiniciar Ónix", self._boton("Reiniciar", self._reiniciar),
                 "Cierra y vuelve a abrir Ónix para aplicar cambios."),
            Fila("Versión", QLabel(self.version), ""),
        ])
        nube = self._seccion_mi_nube()
        return self._hoja("General", [self._grupo("Voz y cerebro"), voz,
                                      self._grupo("Comportamiento"), conducta,
                                      self._grupo("Memoria"), self._memoria(),
                                      self._grupo("Claude Code"), claude_cel,
                                      self._grupo("Notificaciones de Windows"), notif,
                                      self._grupo("Mi nube"), nube,
                                      self._grupo("Aplicación"), inicio])

    def _modo_cerebro(self):
        """Ónix / Privado / Sin filtros. Sin filtros pide un segundo clic en «Sí, acepto los riesgos»."""
        actual = self.cfg.get("cerebro_modo", "onix")
        seg = Segmento([("Ónix", "onix"), ("Privado", "privado"), ("Sin filtros", "sin_filtros")], actual)
        caja = QWidget()
        cl = QVBoxLayout(caja)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        cl.addWidget(seg)
        acepto = self._boton("Sí, acepto los riesgos", lambda: None)
        acepto.hide()
        cl.addWidget(acepto, 0, Qt.AlignLeft)
        aviso = QLabel("Sin filtros puede contestar cosas ofensivas o equivocadas, y nadie revisa lo que dice. Tú "
                       "respondes por cómo lo usas.")
        aviso.setObjectName("desc")
        aviso.setWordWrap(True)
        aviso.hide()
        cl.addWidget(aviso)
        previo = {"v": actual}

        def cambio(v):
            if v == "sin_filtros" and not self.cfg.get("sin_filtros_acepto"):
                seg.poner(previo["v"])                 # se queda donde estaba hasta que aceptes
                acepto.show()
                aviso.show()
                return
            acepto.hide()
            aviso.hide()
            previo["v"] = v
            self.set("cerebro_modo", v)

        def aceptar():
            self.set("sin_filtros_acepto", time.time())
            acepto.hide()
            aviso.hide()
            seg.poner("sin_filtros")
            previo["v"] = "sin_filtros"
            self.set("cerebro_modo", "sin_filtros")
        acepto.clicked.disconnect()
        acepto.clicked.connect(aceptar)
        seg.cambiado.connect(cambio)
        return caja

    def _memoria(self):
        """Borrar los últimos 10 mensajes o toda su memoria (lo mismo que en la app). Los dos piden un segundo clic."""
        estado = QLabel("Tus grabaciones, notas, contactos, ajustes y archivos no se borran.")
        estado.setObjectName("desc")
        estado.setWordWrap(True)
        estado.setProperty("estado", True)

        def hacer(que):
            try:
                r = self.al_cambiar("_memoria", que)
            except Exception as e:
                r = f"No se pudo: {e}"
            r = str(r or "Listo, ya se borró.")
            estado.setText(r)
            if getattr(self, "_estado_busqueda", None) is not None:
                try:
                    self._estado_busqueda.setText(r)
                except RuntimeError:                 # la hoja de resultados ya se rehízo
                    pass

        def con_confirmar(texto, confirmar, aviso, que):
            """Un botón que borra solo al segundo clic (el primero cambia a «Sí, …» unos segundos)."""
            b = self._boton(texto, lambda: None)
            b.clicked.disconnect()
            armado = {"si": False}

            def volver():
                armado["si"] = False
                b.setText(texto)

            def clic():
                if not armado["si"]:
                    armado["si"] = True
                    b.setText(confirmar)
                    estado.setText(aviso)
                    QTimer.singleShot(6000, volver)
                    return
                volver()
                hacer(que)
            b.clicked.connect(clic)
            return b

        diez = con_confirmar("Borrar", "Sí, borrar los últimos 10", "Otro clic para borrar los últimos 10 mensajes.",
                             "__olvidar_10__")
        todo = con_confirmar("Borrar todo", "Sí, borrar todo",
                             "Otro clic para borrar toda su memoria. No se puede deshacer.", "__borrar_memoria__")
        return self._tarjeta([
            Fila("Borrar los últimos 10 mensajes", diez, "Para que olvide algo que le dijiste por error o si se confundió. "
                                                         "Lo que le pediste recordar se queda."),
            Fila("Borrar toda su memoria", todo, "Lo que le pediste recordar y todas sus pláticas contigo, también en tu "
                                                 "nube y tus otras compus."),
            estado,
        ])

    def _seccion_mi_nube(self):
        """Conectar esta PC con tu Ónix de la nube a mano (dirección y código de la app). Lo normal es que el instalador
        bajado desde la app ya venga conectado; esto es para una PC que ya tenía Ónix."""
        from nucleo import rutas
        ruta = rutas.DATOS / "nube_conexion.json"
        try:
            url = json.loads(ruta.read_text(encoding="utf-8")).get("url") or ""
        except Exception:
            url = ""
        estado = QLabel(("Conectada a " + url.split("://", 1)[-1]) if url else "Sin conectar")
        direccion, codigo = QLineEdit(), QLineEdit()
        direccion.setPlaceholderText("ana.onixpin.com")
        codigo.setPlaceholderText("482 913")
        for c in (direccion, codigo):
            c.setFixedWidth(240)

        def conectar():
            d, k = direccion.text().strip(), "".join(ch for ch in codigo.text() if ch.isdigit())
            if not d or len(k) != 6:
                estado.setText("Falta la dirección o el código (6 números)")
                return
            try:
                import vincular as V
                ok, msg = V.vincular(d, k)
            except Exception as e:
                ok, msg = False, str(e)
            estado.setText(("Conectada. Ónix se reinicia para tomarla." if ok else "No se pudo: " + (msg or "")))
            if ok:
                direccion.clear(); codigo.clear()
                QTimer.singleShot(1500, self._reiniciar)
        return self._tarjeta([
            Fila("Estado", estado, "Tu nube es la que lleva la app del cel, el Pin y tus cuentas. Si esta PC la instalaste "
                                   "desde la app, ya está conectada."),
            Fila("Dirección", direccion, "La que abres en el cel para entrar a tu app, sin https://."),
            Fila("Código", codigo, "En la app: Ajustes › Agregar tu PC › Darme un código. Sirve una vez y dura 15 minutos."),
            Fila("Conectar", self._boton("Conectar con mi nube", conectar), ""),
        ])

    def _seccion_notificaciones(self):
        from .notificaciones import DEFECTO
        conf = dict(self.cfg.get("notificaciones") or {})

        def guardar(**cambios):
            conf.update(cambios)
            self.set("notificaciones", dict(conf))

        activo = Toggle(bool(conf.get("activo", True)))
        activo.cambiado.connect(lambda v: (guardar(activo=v), self._pedir_reinicio()))
        reenviar = Toggle(bool(conf.get("reenviar", False)))
        reenviar.cambiado.connect(lambda v: guardar(reenviar=v))
        elegidas = set(conf.get("apps") or DEFECTO)
        caja = QWidget()
        cv = QVBoxLayout(caja)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(6)
        botones = {}
        apps = ["WhatsApp", "Discord", "Outlook", "Teams", "Instagram", "Messenger", "Slack", "Correo"]
        for fila in (apps[:5], apps[5:]):
            renglon = QHBoxLayout()
            renglon.setContentsMargins(0, 0, 0, 0)
            renglon.setSpacing(6)
            for nombre in fila:
                b = QPushButton(nombre)
                b.setObjectName("chip")
                b.setCheckable(True)
                b.setChecked(nombre in elegidas)
                b.setCursor(Qt.PointingHandCursor)
                botones[nombre] = b
                renglon.addWidget(b)
                b.toggled.connect(lambda *_: guardar(apps=[n for n, x in botones.items() if x.isChecked()]))
            renglon.addStretch(1)
            cv.addLayout(renglon)
        de_estas = Fila("De estas apps", QLabel(""), "")
        de_estas.layout().addWidget(caja)
        return self._tarjeta([
            Fila("Leer mis notificaciones", activo, "Lo que te llega a Windows (WhatsApp, Discord...) aparece en la isla y "
                                                    "le puedes preguntar \u201cqué me llegó\u201d. Solo de las apps de abajo."),
            de_estas,
            Fila("Reenviarlas a la app si no estoy", reenviar, "Si llevas 5 min sin tocar la PC, te las manda al cel."),
        ])

    def _seccion_google(self):
        from . import google as G
        correo = self._campo("correo", sub=["gmail", "correo"], placeholder="tu@gmail.com", aviso=None)
        clave = CampoSecreto(bool(G.leer_contrasena()), "contraseña de app (16 letras)")
        clave.setFixedWidth(240)
        estado = QLabel("")
        estado.setObjectName("desc")

        def guardar_clave():
            texto = clave.nuevo()
            if not texto:
                return
            try:
                G.guardar_contrasena((self.cfg.get("gmail") or {}).get("correo", ""), texto)
                clave.marcar(True)
                estado.setText("Guardada " + _donde())
            except Exception as e:
                estado.setText(f"No pude guardarla: {e}")
        clave.editingFinished.connect(guardar_clave)
        ical = self._campo("ical", sub=["calendario", "ical"], oculto=True, placeholder="https://calendar.google.com/…/basic.ics",
                           aviso=None)
        resultado = {"texto": None}

        def probar():
            import threading
            estado.setText("Probando")

            def trabajo():
                partes = []
                if G.gmail_conectado(self.cfg):
                    partes.append(G.resumen_correo(self.cfg))
                if G.calendario_conectado(self.cfg):
                    partes.append(G.resumen_agenda(self.cfg, "hoy"))
                resultado["texto"] = " · ".join(partes) or "Pon tu correo y contraseña de app, o tu calendario"
            threading.Thread(target=trabajo, daemon=True).start()
            reloj.start(300)

        def revisar():
            if resultado["texto"] is not None:
                reloj.stop()
                estado.setText(resultado["texto"][:220])
                resultado["texto"] = None

        reloj = QTimer(estado)
        reloj.timeout.connect(revisar)
        fila_probar = QWidget()
        fl = QHBoxLayout(fila_probar)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.addWidget(self._boton("Probar", probar))
        return self._tarjeta([
            Fila("Gmail", correo, "Solo lectura, sin crear nada en Google Cloud: Ónix ve cuántos correos sin leer tienes y "
                                  "de quién, sin marcarlos como leídos."),
            Fila("Contraseña de app", clave, "Créala en myaccount.google.com/apppasswords (antes prende la "
                                             "[verificación en dos pasos](https://myaccount.google.com/signinoptions/twosv)). "
                                             "Se guarda " + _donde() + ", no en un archivo."),
            Fila("Calendario (iCal secreto)", ical, "En la [configuración de Google Calendar](https://calendar.google.com/calendar/r/settings) "
                                                    "> tu calendario > Integrar el calendario > Dirección secreta en "
                                                    "formato iCal. Solo lectura."),
            Fila("Probar", fila_probar, ""),
            estado,
        ])

    def _seccion_canvas(self):
        from . import escuela as ES
        feed = self._campo("ical", sub=["canvas", "ical"], oculto=True,
                           placeholder="https://experiencia21.tec.mx/feeds/calendars/user_….ics", aviso=None)
        conf = self.cfg.get("canvas") or {}
        avisar = Toggle(bool(conf.get("avisar", True)))

        def cambiar_aviso(v):
            c = dict(self.cfg.get("canvas") or {})
            c["avisar"] = v
            self.set("canvas", c)
        avisar.cambiado.connect(cambiar_aviso)
        estado = QLabel("")
        estado.setObjectName("desc")
        estado.setWordWrap(True)
        resultado = {"texto": None}

        def probar():
            import threading
            estado.setText("Leyendo tu Canvas")
            ES._cache["cal"] = None

            def trabajo():
                resultado["texto"] = ES.resumen(self.cfg, "semana")
            threading.Thread(target=trabajo, daemon=True).start()
            reloj.start(300)

        def revisar():
            if resultado["texto"] is not None:
                reloj.stop()
                estado.setText(resultado["texto"][:300])
                resultado["texto"] = None

        reloj = QTimer(estado)
        reloj.timeout.connect(revisar)
        fila_probar = QWidget()
        fl = QHBoxLayout(fila_probar)
        fl.setContentsMargins(0, 0, 0, 0)
        fl.addWidget(self._boton("Probar", probar))
        return self._tarjeta([
            Fila("Feed del calendario", feed, "En el [calendario de Canvas](https://experiencia21.tec.mx/calendar) abajo a la "
                                              "derecha «Feed del calendario» > copia el link. Trae tus entregas y se actualiza solo. Ónix lo lee sin usar Claude."),
            Fila("Avisarme un día antes", avisar, "Te avisa en la isla y en la app 24 h antes de cada entrega."),
            Fila("Probar", fila_probar, ""),
            estado,
        ])

    def _combo_voz(self):
        c = QComboBox()
        opciones = [("Dalia (mujer, MX)", "es-MX-DaliaNeural"), ("Jorge (hombre, MX)", "es-MX-JorgeNeural"),
                    ("Álvaro (hombre, España)", "es-ES-AlvaroNeural")]
        for t, v in opciones:
            c.addItem(t, v)
        actual = self.cfg.get("voz", "es-MX-DaliaNeural")
        c.setCurrentIndex(max(0, [v for _, v in opciones].index(actual) if actual in [v for _, v in opciones] else 0))
        c.currentIndexChanged.connect(lambda i: self.set("voz", c.itemData(i), reinicio=True))
        c.setFixedWidth(200)
        return c

    def _combo_velocidad(self):
        c = QComboBox()
        for t, v in [("Lenta", "-10%"), ("Normal", "+0%"), ("Rápida", "+8%"), ("Muy rápida", "+20%")]:
            c.addItem(t, v)
        actual = self.cfg.get("velocidad_voz", "+8%")
        idx = next((i for i in range(c.count()) if c.itemData(i) == actual), 2)
        c.setCurrentIndex(idx)
        c.currentIndexChanged.connect(lambda i: self.set("velocidad_voz", c.itemData(i), reinicio=True))
        c.setFixedWidth(150)
        return c

    def _boton(self, texto, fn):
        b = QPushButton(texto)
        b.setObjectName("accion")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(fn)
        return b

    def _toggle_inicio(self):
        from . import inicio as I
        t = Toggle(I.esta_en_inicio())
        t.cambiado.connect(lambda v: I.poner_en_inicio(v))
        return t


def sin_nube():
    """¿Esta compu (Windows o Mac, no la nube) todavía no está conectada con ninguna Ónix de la nube?"""
    import os
    if sys.platform not in ("win32", "darwin") or os.environ.get("ONIX_NUBE"):
        return False
    try:
        from nucleo import eventos as EV
        return not EV.destino()[0]
    except Exception:
        return False


class _Pila(QWidget):
    def __init__(self):
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._hojas = []
        self._i = 0

    def agregar(self, w):
        self._hojas.append(w)
        self._lay.addWidget(w)
        w.setVisible(len(self._hojas) == 1)

    def setCurrentIndex(self, i):
        if i == self._i and self._hojas[i].isVisible():
            return
        self._i = i
        for j, h in enumerate(self._hojas):
            h.setVisible(j == i)
        # (sin fundido: con la sección pesada se veía un cuadro negro un instante antes de aparecer; el cambio
        #  directo, como en Configuración de la Mac, se ve más limpio. El detallito lo pone el fondo que se desliza.)


# ------------------------------------------------------------ contactos / abrir
def _leer_contactos():
    try:
        return json.loads(rutas.dato("contactos.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def _guardar_contactos(d):
    rutas.DATOS.mkdir(parents=True, exist_ok=True)
    rutas.CONTACTOS.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _abrir(ruta):
    import os
    import sys
    if sys.platform == "win32":
        os.startfile(str(ruta))
