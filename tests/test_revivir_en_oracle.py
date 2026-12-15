"""nube/REVIVIR_EN_ORACLE.command: vuelve a crear la máquina de la nube con su disco e insiste hasta que haya lugar.

Caso real (6 al 9 dic 2026): se acabó la prueba gratis de Oracle, Oracle quitó la máquina y dejó el disco. Al querer
crearla otra vez, «Out of capacity for shape VM.Standard.A1.Flex» en cada intento. Aquí Oracle es de mentiras: un
«oci» de prueba que contesta lo que cada caso necesita."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

GUION = Path(__file__).resolve().parent.parent / "nube" / "REVIVIR_EN_ORACLE.command"
pytestmark = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("bash"), reason="es un guion de bash de la Mac")

ORACLE = r'''#!/bin/bash
# un Oracle de mentiras: contesta según lo que le pidan y anota cada «launch»
D="$(dirname "$0")"
case "$*" in
  *"availability-domain list"*) echo "AbCd:MX-QUERETARO-1-AD-1" ;;
  *"compute instance list"*) cat "$D/maquina" 2>/dev/null ;;
  *"boot-volume list"*) cat "$D/disco" 2>/dev/null ;;
  *"subnet list"*"length(data)"*) cat "$D/subredes" ;;
  *"subnet list"*) echo "ocid1.subnet.oc1..prueba" ;;
  *"compute instance launch"*)
    echo "$*" >> "$D/pedidos"
    N=$(wc -l < "$D/pedidos" | tr -d ' ')
    if [ -f "$D/error" ]; then cat "$D/error" >&2; exit 1; fi
    if [ "$N" -le "$(cat "$D/llenos")" ]; then
      echo 'ServiceError: {"code": "InternalError", "message": "Out of host capacity.", "status": 500}' >&2; exit 1
    fi
    echo "ocid1.instance.oc1.mx-queretaro-1.nueva" ;;
  *) echo "no se: $*" >&2; exit 2 ;;
esac
'''


@pytest.fixture
def oracle(tmp_path):
    (tmp_path / "oci").write_text(ORACLE, encoding="utf-8")
    (tmp_path / "oci").chmod(0o755)
    (tmp_path / "config").write_text("[DEFAULT]\ntenancy = ocid1.tenancy.oc1..prueba\nregion=mx-queretaro-1\n")
    (tmp_path / "disco").write_text("ocid1.bootvolume.oc1..disco\n")
    (tmp_path / "subredes").write_text("1\n")
    (tmp_path / "llenos").write_text("0\n")
    return tmp_path


def _correr(oracle, **extra):
    env = dict(os.environ, PATH=f"{oracle}{os.pathsep}{os.environ['PATH']}", OCI_CONFIG=str(oracle / "config"),
               CADA="0", SIN_AVISO="1", HOME=str(oracle), **extra)
    env.pop("SUBRED", None) if "SUBRED" not in extra else None
    r = subprocess.run(["bash", str(GUION)], env=env, capture_output=True, text=True, timeout=60)
    pedidos = (oracle / "pedidos").read_text().splitlines() if (oracle / "pedidos").exists() else []
    return r, pedidos


def test_insiste_mientras_oracle_no_tiene_lugar_y_se_detiene_cuando_queda(oracle):
    (oracle / "llenos").write_text("3\n")                     # tres «Out of host capacity» y a la cuarta sale
    r, pedidos = _correr(oracle)
    assert r.returncode == 0, r.stdout + r.stderr
    assert len(pedidos) == 4
    assert r.stdout.count("Oracle no tiene lugar todavía") == 3 and "¡Quedó!" in r.stdout
    assert "bash nube/SUBIR_A_NUBE.command" in r.stdout       # y dice qué sigue


def test_pide_la_maquina_gratis_con_el_disco_de_siempre(oracle):
    r, pedidos = _correr(oracle)
    assert r.returncode == 0 and len(pedidos) == 1
    p = pedidos[0]
    assert "--source-boot-volume-id ocid1.bootvolume.oc1..disco" in p     # arranca con su disco, no con uno nuevo
    assert "--shape VM.Standard.A1.Flex" in p and '{"ocpus": 2, "memoryInGBs": 12}' in p   # lo que cabe en lo gratis
    assert "--compartment-id ocid1.tenancy.oc1..prueba" in p and "--availability-domain AbCd:MX-QUERETARO-1-AD-1" in p
    assert "--subnet-id ocid1.subnet.oc1..prueba" in p and "--assign-public-ip true" in p
    assert "--display-name onix-nube" in p


def test_si_ya_hay_maquina_no_crea_otra(oracle):
    (oracle / "maquina").write_text("RUNNING\n")
    r, pedidos = _correr(oracle)
    assert r.returncode == 0 and pedidos == []
    assert "Ya hay una máquina «onix-nube»" in r.stdout


def test_sin_el_disco_no_pide_nada(oracle):
    (oracle / "disco").write_text("None\n")
    r, pedidos = _correr(oracle)
    assert r.returncode == 1 and pedidos == []
    assert "No encuentro el disco" in r.stdout


def test_otro_error_no_se_reintenta_para_siempre(oracle):
    (oracle / "error").write_text('ServiceError: {"code": "LimitExceeded", "message": "The following service limits '
                                  'were exceeded: standard-a1-core-count.", "status": 400}\n')
    r, pedidos = _correr(oracle)
    assert r.returncode == 1 and len(pedidos) == 1
    assert "aquí me detengo" in r.stdout and "LimitExceeded" in r.stdout


def test_con_varias_subredes_pregunta_cual(oracle):
    (oracle / "subredes").write_text("2\n")
    r, pedidos = _correr(oracle)
    assert r.returncode == 1 and pedidos == [] and "SUBRED=" in r.stdout
    r, pedidos = _correr(oracle, SUBRED="ocid1.subnet.oc1..laotra")
    assert r.returncode == 0 and "--subnet-id ocid1.subnet.oc1..laotra" in pedidos[0]


def test_sin_la_llave_o_sin_la_herramienta_dice_que_falta(oracle):
    (oracle / "config").unlink()
    r, _ = _correr(oracle)
    assert r.returncode == 1 and "tu llave de API de Oracle" in r.stdout


def test_no_trae_llaves_ni_direcciones_de_la_cuenta():
    t = GUION.read_text(encoding="utf-8")
    assert "ocid1." not in t.replace("ocid1.subnet...", "").replace("ocid1.instance", "")   # todo se lee de la cuenta
    assert "BEGIN" not in t and "fingerprint" not in t


def test_los_nombres_van_con_llaves_junto_a_las_comillas():
    """El bash 3.2 de la Mac toma el «»» pegado al nombre como parte de la variable y pintaba «Disco «? encontrado»."""
    import re
    assert not re.search(r"\$[A-Z_]+»", GUION.read_text(encoding="utf-8"))
