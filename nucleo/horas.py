"""Cuántas horas le metes a cada proyecto, solas y sin Claude.

Cada 20 s Ónix ve qué ventana tienes al frente (solo si estás usando la PC):
- VS Code, Cursor, Windsurf, PyCharm...: el proyecto es la carpeta que tienen abierta.
- Una terminal: el proyecto que sale en su título, o el de la sesión de Claude Code que se movió hace poco.
- Cualquier otra ventana (GitHub, Vercel, un Excel...): si su título trae el nombre de uno de tus proyectos.
- Si le dijiste "estoy trabajando en lo de la chamba", todo cuenta para eso hasta que digas "ya terminé".

No guarda títulos ni lo que ves, solo segundos por proyecto y por día (~/.onix/horas.json). Lo pasa a
Escritorio\\Ónix\\Horas.xlsx (hoja Por día y hoja Por semana) cada rato y cuando le preguntas.
"""
import json
import logging
import re
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

log = logging.getLogger("onix")
ARCHIVO = Path.home() / ".onix" / "horas.json"
CADA = 20
_EDITORES = {"code.exe": "Visual Studio Code", "cursor.exe": "Cursor", "windsurf.exe": "Windsurf",
             "code - insiders.exe": "Visual Studio Code - Insiders", "pycharm64.exe": "PyCharm",
             "idea64.exe": "IntelliJ IDEA", "webstorm64.exe": "WebStorm", "rider64.exe": "Rider",
             "clion64.exe": "CLion", "studio64.exe": "Android Studio", "zed.exe": "Zed",
             "sublime_text.exe": "Sublime Text", "unity.exe": "Unity", "devenv.exe": "Microsoft Visual Studio"}
_TERMINALES = {"windowsterminal.exe", "wt.exe", "cmd.exe", "powershell.exe", "pwsh.exe", "conhost.exe",
               "openconsole.exe", "wezterm-gui.exe", "alacritty.exe", "mintty.exe"}


def _n(t):
    t = unicodedata.normalize("NFD", (t or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def proyecto_de_ventana(titulo, exe, proyectos, sesiones_claude=()):
    """El proyecto de esa ventana o None. proyectos: {nombre normalizado: nombre bonito}."""
    exe = (exe or "").lower()
    titulo = titulo or ""
    if exe in _EDITORES:
        # "● app.py - onix - Visual Studio Code", "main.go - api (Workspace) - Cursor"
        partes = [p.strip() for p in re.split(r"\s+[-—–]\s+", titulo) if p.strip()]
        if len(partes) >= 2:
            carpeta = re.sub(r"\s*\((?:workspace|espacio de trabajo|wsl[^)]*|ssh[^)]*)\)\s*$", "", partes[-2], flags=re.I)
            carpeta = re.sub(r"^\[.*?\]\s*", "", carpeta).strip()
            if carpeta:
                return proyectos.get(_n(carpeta), carpeta)
        if exe == "unity.exe" and partes:
            return proyectos.get(_n(partes[0]), partes[0])
    t = " " + _n(titulo) + " "
    for clave, bonito in sorted(proyectos.items(), key=lambda x: -len(x[0])):
        if len(clave) >= 4 and f" {clave} " in t:
            return bonito
    if exe in _TERMINALES:
        recientes = [s for s in sesiones_claude if time.time() - s.get("t", 0) < 600 or s.get("estado") == "trabajando"]
        if recientes:
            return max(recientes, key=lambda s: s.get("t", 0)).get("proyecto")
    return None


class Horas(threading.Thread):
    def __init__(self, cfg, ventana_activa, sin_usar, sesiones=lambda: []):
        super().__init__(daemon=True)
        self.cfg = cfg
        self.ventana_activa = ventana_activa      # () -> (titulo, exe)
        self.sin_usar = sin_usar                  # () -> segundos sin tocar la PC
        self.sesiones = sesiones                  # () -> [{"proyecto", "estado", "t"}] de Claude Code
        self.candado = threading.Lock()
        self.datos = self._cargar()
        self.ahora_en = None                      # proyecto de la última muestra
        self._guardado = time.time()
        self._exportado = 0.0
        self._cambios = False

    # ------------------------------------------------------------ datos
    def _cargar(self):
        try:
            d = json.loads(ARCHIVO.read_text(encoding="utf-8"))
            d.setdefault("dias", {})
            return d
        except Exception:
            return {"dias": {}, "manual": None}

    def _guardar(self):
        try:
            ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
            with self.candado:
                texto = json.dumps(self.datos, ensure_ascii=False)
            ARCHIVO.write_text(texto, encoding="utf-8")
            self._guardado = time.time()
        except OSError as e:
            log.warning("Horas: %s", e)

    def _proyectos(self):
        if time.time() - getattr(self, "_proy_t", 0) > 300:          # tus carpetas de C:\dev, cada 5 min
            from nucleo import acciones as A
            self._proy = {_n(Path(v).name): Path(v).name for v in A.carpetas_proyectos(self.cfg).values()} | {
                _n(p): p for p in (self.cfg.get("proyectos_extra") or [])}
            self._proy_t = time.time()
        return self._proy

    def sumar(self, proyecto, segundos, dia=None):
        dia = (dia or date.today()).isoformat()
        with self.candado:
            d = self.datos["dias"].setdefault(dia, {})
            d[proyecto] = d.get(proyecto, 0) + segundos
            self._cambios = True

    # ------------------------------------------------------------ manual
    def empezar(self, proyecto):
        proyecto = (proyecto or "").strip()
        if not proyecto:
            return "¿En qué proyecto?"
        bonito = self._proyectos().get(_n(proyecto)) or proyecto[:1].upper() + proyecto[1:]
        with self.candado:
            self.datos["manual"] = {"proyecto": bonito, "desde": time.time()}
        self._guardar()
        return f"Va, cuento tu tiempo para {bonito} hasta que me digas «ya terminé»"

    def terminar(self):
        with self.candado:
            m, self.datos["manual"] = self.datos.get("manual"), None
        self._guardar()
        if not m:
            return "No estaba contando nada a mano; tus horas se cuentan solas por la ventana que usas"
        hoy = self.datos["dias"].get(date.today().isoformat(), {}).get(m["proyecto"], 0)
        return f"Listo, dejé de contar {m['proyecto']}. Hoy le llevas {humano(hoy)}"

    # ------------------------------------------------------------ hilo
    def muestra(self):
        """Una vuelta: a qué proyecto le toca este rato. Regresa el proyecto o None."""
        if self.sin_usar() > float(self.cfg.get("horas_inactivo_min", 3)) * 60:
            return None
        manual = self.datos.get("manual")
        if manual:
            if time.time() - manual.get("desde", 0) > 12 * 3600:    # se te olvidó decir "ya terminé"
                with self.candado:
                    self.datos["manual"] = None
            else:
                return manual["proyecto"]
        titulo, exe = self.ventana_activa()
        if not titulo or (exe or "").lower() in ("onix.exe", "python.exe", "pythonw.exe") and "ónix" in titulo.lower():
            return None
        return proyecto_de_ventana(titulo, exe, self._proyectos(), self.sesiones())

    def run(self):
        log.info("Contando horas por proyecto")
        while True:
            time.sleep(CADA)
            try:
                p = self.muestra()
                self.ahora_en = p
                if p:
                    self.sumar(p, CADA)
                if self._cambios and time.time() - self._guardado > 120:
                    self._guardar()
                if self._cambios and time.time() - self._exportado > 900:
                    self.exportar()
            except Exception as e:
                log.debug("Horas: %s", e)

    # ------------------------------------------------------------ Excel
    def exportar(self):
        """Escritorio\\Ónix\\Horas.xlsx con todo lo que lleva. False si está abierto en Excel."""
        from openpyxl import Workbook
        from openpyxl.styles import Font
        from nucleo import acciones as A
        self._exportado = time.time()
        with self.candado:
            dias = {k: dict(v) for k, v in self.datos["dias"].items()}
            enfoque = list(self.datos.get("enfoque", []))
        wb = Workbook()
        ws = wb.active
        ws.title = "Por día"
        ws.append(["Fecha", "Proyecto", "Horas", "Tiempo"])
        for dia in sorted(dias, reverse=True):
            for proyecto, seg in sorted(dias[dia].items(), key=lambda x: -x[1]):
                if seg < 60:
                    continue
                ws.append([date.fromisoformat(dia), proyecto, round(seg / 3600, 2), humano(seg)])
                ws.cell(ws.max_row, 1).number_format = "dd/mm/yyyy"
        sem = wb.create_sheet("Por semana")
        sem.append(["Semana (lunes)", "Proyecto", "Horas", "Tiempo"])
        semanas = {}
        for dia, proyectos in dias.items():
            d = date.fromisoformat(dia)
            lunes = d - timedelta(days=d.weekday())
            for proyecto, seg in proyectos.items():
                semanas.setdefault(lunes, {}).setdefault(proyecto, 0)
                semanas[lunes][proyecto] += seg
        for lunes in sorted(semanas, reverse=True):
            for proyecto, seg in sorted(semanas[lunes].items(), key=lambda x: -x[1]):
                if seg < 60:
                    continue
                sem.append([lunes, proyecto, round(seg / 3600, 2), humano(seg)])
                sem.cell(sem.max_row, 1).number_format = "dd/mm/yyyy"
        enf = wb.create_sheet("Enfoque")
        enf.append(["Fecha", "Inicio", "Minutos", "Qué", "Cerré distracciones"])
        for s in sorted(enfoque, key=lambda x: -x.get("inicio", 0)):
            ini = datetime.fromtimestamp(s.get("inicio", 0))
            enf.append([ini.date(), ini.strftime("%H:%M"), s.get("minutos", 0), s.get("que", ""), s.get("bloqueos", 0)])
            enf.cell(enf.max_row, 1).number_format = "dd/mm/yyyy"
        for hoja, anchos in ((ws, (12, 28, 8, 14)), (sem, (16, 28, 8, 14)), (enf, (12, 8, 9, 16, 20))):
            for celda in hoja[1]:
                celda.font = Font(bold=True)
            for col, ancho in zip("ABCDE", anchos):
                hoja.column_dimensions[col].width = ancho
            hoja.freeze_panes = "A2"
        try:
            wb.save(A.carpeta_onix() / "Horas.xlsx")
            self._cambios = False
            return True
        except PermissionError:
            return False

    def anotar_enfoque(self, sesion):
        with self.candado:
            self.datos.setdefault("enfoque", []).append(sesion)
            self.datos["enfoque"] = self.datos["enfoque"][-500:]
            self._cambios = True
        self._guardar()

    # ------------------------------------------------------------ preguntas
    def totales(self, periodo="semana"):
        hoy = date.today()
        mes_pasado = (hoy.replace(day=1) - timedelta(days=1)).replace(day=1)
        desde = {"hoy": hoy, "ayer": hoy - timedelta(days=1), "mes": hoy.replace(day=1), "mes_pasado": mes_pasado,
                 "semana_pasada": hoy - timedelta(days=hoy.weekday() + 7)}.get(periodo, hoy - timedelta(days=hoy.weekday()))
        hasta = {"ayer": hoy, "semana_pasada": hoy - timedelta(days=hoy.weekday()),
                 "mes_pasado": hoy.replace(day=1)}.get(periodo, hoy + timedelta(days=1))
        suma = {}
        with self.candado:
            for dia, proyectos in self.datos["dias"].items():
                d = date.fromisoformat(dia)
                if desde <= d < hasta:
                    for p, s in proyectos.items():
                        suma[p] = suma.get(p, 0) + s
        return suma

    def resumen(self, periodo="semana", proyecto=""):
        nombre = {"hoy": "Hoy", "ayer": "Ayer", "mes": "Este mes", "semana_pasada": "La semana pasada",
                  "mes_pasado": "El mes pasado"}.get(periodo, "Esta semana")
        suma = self.totales(periodo)
        try:
            self._guardar()
            self.exportar()
        except Exception as e:
            log.debug("Horas exportar: %s", e)
        if proyecto:
            pn = _n(proyecto)
            hallado = next((p for p in suma if _n(p) == pn), None) or next(
                (p for p in suma if pn and (pn in _n(p) or _n(p) in pn)), None)
            if not hallado:
                return f"{nombre} no tengo horas de {proyecto}"
            verbo = "le metiste" if periodo in ("ayer", "semana_pasada", "mes_pasado") else "le llevas"
            return f"{nombre} {verbo} {humano(suma[hallado])} a {hallado}"
        utiles = [(p, s) for p, s in sorted(suma.items(), key=lambda x: -x[1]) if s >= 60]
        if not utiles:
            return f"{nombre} no tengo horas contadas en tus proyectos"
        total = sum(s for _, s in utiles)
        detalle = ", ".join(f"{p} {humano(s)}" for p, s in utiles[:5])
        verbo = "le metiste" if periodo in ("ayer", "semana_pasada", "mes_pasado") else "llevas"
        return f"{nombre} {verbo} {humano(total)} a tus proyectos: {detalle}"


def humano(seg):
    m = int(round(seg / 60))
    h, m = divmod(m, 60)
    if h and m:
        return f"{h} h {m} min"
    if h:
        return f"{h} h"
    return f"{m} min"
