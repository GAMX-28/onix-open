"""El panel de la nube (/opt/onix-nube) solo tiene los archivos que copia «onix-admin panel».
Si servidor.py importa un módulo de nube/ que no está en esa lista, el panel no arranca y la app da Error 502
(pasó con seguridad_app.py y seguridad_rutas.py en la 4.75)."""
import re
from pathlib import Path

NUBE = Path(__file__).resolve().parent.parent / "nube"


def _locales(archivo):
    texto = (NUBE / archivo).read_text(encoding="utf-8")
    nombres = set(re.findall(r"^\s*(?:import|from)\s+([a-z_][a-z0-9_]*)", texto, re.M))
    return {n + ".py" for n in nombres if (NUBE / (n + ".py")).is_file()}


def _necesarios():
    vistos, pendientes = set(), ["servidor.py"]
    while pendientes:
        f = pendientes.pop()
        if f in vistos:
            continue
        vistos.add(f)
        pendientes.extend(_locales(f) - vistos)
    return vistos


def _lista(subcomando):
    admin = (NUBE / "onix-admin").read_text(encoding="utf-8")
    m = re.search(r"^  " + re.escape(subcomando) + r"\)\n\s*copiar_al_panel \S+ (.+)$", admin, re.M)
    assert m, f"no encontré la lista de archivos de onix-admin {subcomando}"
    return set(m.group(1).split())


def test_panel_copia_todo_lo_que_importa_servidor():
    falta = _necesarios() - _lista("panel")
    assert not falta, f"onix-admin panel no copia {sorted(falta)}: el panel no arrancaría (Error 502)"


def test_panel_regresar_copia_lo_mismo():
    assert _lista("panel-regresar") == _lista("panel")


def test_subir_desde_la_pc_pone_onix_admin_nuevo():
    bat = (NUBE / "SUBIR_A_NUBE.bat").read_text(encoding="utf-8")
    assert "/usr/local/sbin/onix-admin" in bat and "dueno@" in bat
