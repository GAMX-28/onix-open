"""Los Pines que pueden entrar a tu nube por el túnel cifrado (WireGuard). Se corre en la nube:

    python3 ~/onix/nube/pin_wg.py lista                 quiénes están y cuándo hablaron por última vez
    python3 ~/onix/nube/pin_wg.py quitar Onix-7F3A      (o su IP del túnel, 10.77.0.X) si lo perdiste o te lo robaron
    python3 ~/onix/nube/pin_wg.py sincronizar           deja WireGuard igual que la lista (Ónix lo hace solo al arrancar)

Un Pin quitado ya no entra: su llave del túnel deja de servir al instante y WireGuard lo olvida. Para volver a ponerlo
hay que conectarlo otra vez desde la app. Nunca imprime llaves privadas ni llaves del túnel (aquí no hay ninguna).
"""
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo import pin_nube as PN  # noqa: E402


def _ultimos_saludos():
    """{llave pública: epoch} de cuándo habló cada Pin (lo dice WireGuard; solo llaves públicas)."""
    try:
        r = subprocess.run(["sudo", "-n", PN.AYUDANTE, "estado"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    salida = {}
    for linea in (r.stdout or "").splitlines():
        partes = linea.split()
        if len(partes) == 2 and partes[1].isdigit():
            salida[partes[0]] = int(partes[1])
    return salida


def _cuando(t):
    if not t:
        return "nunca"
    hace = time.time() - t
    if hace < 180:
        return "ahorita"
    if hace < 3 * 3600:
        return f"hace {int(hace // 60)} min"
    return time.strftime("%d/%m/%Y %H:%M", time.localtime(t))


def main(args):
    t = PN.tunel()
    cmd = args[0] if args else "lista"
    if cmd == "lista":
        if not t.disponible():
            print("Esta nube todavía no tiene el túnel del Pin. Córrelo con:  bash ~/onix/nube/instalar_wireguard.sh")
            return 1
        pines = t.lista()
        if not pines:
            print("No hay ningún Pin dado de alta en el túnel.")
            return 0
        saludos = _ultimos_saludos()
        print(f"{'Pin':<16}{'IP del túnel':<15}{'Habló por última vez':<24}Desde")
        for p in pines:
            alta = time.strftime("%d/%m/%Y", time.localtime(p["alta"])) if p.get("alta") else "?"
            nota = "  (todavía no entra con su código)" if p["pendiente"] else ""
            print(f"{p['id']:<16}{p['ip']:<15}{_cuando(saludos.get(p['pub'])):<24}{alta}{nota}")
        print("\nPara quitar uno:  python3 ~/onix/nube/pin_wg.py quitar <nombre o IP>")
        return 0
    if cmd == "quitar":
        if len(args) < 2:
            print("¿Cuál? Ejemplo:  python3 ~/onix/nube/pin_wg.py quitar Onix-7F3A")
            return 2
        try:
            fuera = t.quitar(args[1])
        except RuntimeError as e:
            print(e)
            return 1
        if not fuera:
            print(f"No encontré ningún Pin «{args[1]}». Revisa la lista:  python3 ~/onix/nube/pin_wg.py lista")
            return 1
        for p in fuera:
            print(f"Listo: {p['id']} ({p['ip']}) ya no puede entrar a tu nube.")
        print("Si te lo robaron, cambia también la llave del Pin en tu PC (CAMBIAR_TOKEN.bat) y la contraseña de tu Wi-Fi.")
        return 0
    if cmd == "sincronizar":
        if not t.disponible():
            print("Esta nube todavía no tiene el túnel del Pin.")
            return 1
        try:
            n = t.sincronizar()
        except RuntimeError as e:
            print(e)
            return 1
        print(f"Listo: {n} Pin(es) en el túnel.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
