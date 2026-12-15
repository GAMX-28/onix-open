"""Nombres de la app del cel que ya no chocan entre sí, y Tu vida con tu asistente en Ajustes.

Caso real (1 dic 2026): la misma pantalla se llamaba «Actividad y uso» en Inicio y «Análisis completo» en Ajustes, y
Seguridad tenía otra «Actividad»; había dos «Tu PC» distintas; Tu vida decía «Lo que sé de ti» (Ónix no habla en
primera persona en la interfaz); y Tu vida y las Tareas automáticas vivían hasta abajo de Ajustes, en «Esta app».
"""
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "app_cel" / "src"


def _leer(nombre):
    return (SRC / nombre).read_text(encoding="utf-8")


def test_nombres_que_ya_no_chocan():
    """«Actividad», «Análisis completo» y dos «Tu PC» distintas confundían; Tu vida hablaba en primera persona."""
    pant, seg, aj, vida = _leer("pantallas.jsx"), _leer("seguridad.jsx"), _leer("ajustes.jsx"), _leer("vida.jsx")
    assert 't="Análisis completo"' not in pant and 't="Actividad y uso"' in pant
    assert 't="Historial de tu cuenta"' in seg and 't="Actividad"' not in seg
    assert '"Ónix en tu PC"' in aj
    assert "Lo que sé de ti" not in vida
    assert "deTi={<>" in pant and 't="Tareas automáticas"' in pant.split("deTi={<>", 1)[1].split("extras={<>", 1)[0]


def test_los_tres_nombres_que_faltaban():
    """D: «Proyectos y personas» chocaba con Proyectos de video, «Resúmenes del día» con Mi día y el Resumen de hoy, y la
    fila «Grabaciones» de Ajustes se llamaba igual que la pestaña."""
    vida, aj, pulso = _leer("vida.jsx"), _leer("ajustes.jsx"), _leer("pulso.jsx")
    assert 'proyectos: "Personas y pendientes"' in vida and '["proyectos", "Personas y pendientes", IcoV.proyectos]' in vida
    assert '"Proyectos y personas"' not in vida + _leer("buscar.jsx")
    assert 't="Resumen de la mañana y la noche"' in aj and '"Resúmenes del día"' not in aj + pulso
    assert 't="Ajustes de grabaciones"' in aj and 'ir("grabaciones", "Ajustes de grabaciones")' in aj
    assert 't="Grabaciones" s="Separar quién habla' not in aj


def test_la_lupa_encuentra_los_nombres_de_antes():
    import json, shutil, subprocess
    if not shutil.which("node"):
        return
    codigo = """
      import { buscarIndice } from './src/indice.js';
      const c = { cliente: false, conPin: true, tienePc: true, enTuRed: true, mod: () => true };
      const t = (q) => buscarIndice(q, c).map((e) => e.t)[0];
      console.log(JSON.stringify([t('proyectos y personas'), t('resúmenes del día'), t('separar quien habla')]));"""
    r = subprocess.run(["node", "--input-type=module", "-e", codigo], capture_output=True, text=True, timeout=30,
                       cwd=str(SRC.parent))
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout) == ["Personas y pendientes", "Resumen de la mañana y la noche", "Ajustes de grabaciones"]
