#!/usr/bin/env python3
"""Ensayo de la expo: le manda a tu Ónix (el que está corriendo en esta compu) las frases de la demo, una por una,
y mide cuánto tarda en contestar cada una y por dónde se fue (al instante, o a Claude con qué modelo y herramientas).

Usa la misma puerta que la app del cel (/cel/texto en 127.0.0.1, con la llave del Pin que está en tu config.json; la
llave nunca se imprime). Así lo que mides es lo que ve la gente: lo que tarda Ónix de verdad, con tu internet.

    bash ENSAYO_EXPO.command           # solo las que no hacen nada (no suena música, no abre nada, no manda nada)
    bash ENSAYO_EXPO.command --todo    # también las demás, preguntándote antes de cada una
    bash ENSAYO_EXPO.command --veces 2 # cada frase dos veces: la segunda ya sale con la caché caliente

Deja el resultado en pruebas/ensayo_resultados.txt. Las respuestas también te llegan como si las pidieras desde el cel.
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LOG = RAIZ / "onix.log"
SALIDA = Path(__file__).resolve().parent / "ensayo_resultados.txt"

# (frase, qué esperar). Ninguna mueve nada: solo leen.
SEGURAS = [
    ("¿Qué hora es?", "al instante"),
    ("¿Qué tengo que entregar esta semana?", "al instante, de tu Canvas"),
    ("¿Qué tengo pendiente?", "al instante, como Tu Pulso"),
    ("¿Qué clima hace?", "al instante"),
    ("¿Cuántos correos tengo?", "al instante, de tu Gmail"),
    ("¿Qué correos tengo de Apple?", "al instante, búsqueda en tu Gmail"),
    ("¿Cómo va mi uso de Claude?", "al instante, lo de la carátula"),
    ("¿Qué dijeron en la última clase?", "Claude (Haiku), solo lee tus grabaciones"),
]

# (frase, qué hace, segundos de espera). Cada una se pregunta antes con s/n.
CON_PERMISO = [
    ("Pon Blinding Lights", "suena en tu Spotify y el Pin enseña la portada", 60),
    ("Pon un timer de 1 minuto", "suena en un minuto", 30),
    ("Abre KiCad", "abre KiCad", 30),
    ("Mándame una captura de la pantalla al cel", "te manda una captura a tu cel", 60),
    ("Checa la cartelera de Cinépolis Antea", "abre tu Chrome y busca en la página (Sonnet)", 240),
    ("Graba la clase", "empieza a grabar con el micrófono de la compu (luego «para la grabación»)", 30),
    ("Para la grabación", "para la grabación y la manda a resumir", 30),
    ("Prográmame una calculadora de resistencias por colores en Python", "abre VS Code y programa (Opus)", 1500),
    ("Hazme una PCB en KiCad de un parpadeador con un 555", "usa la compu varios minutos: no toques el mouse", 2700),
]


def leer_config():
    try:
        cfg = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"No pude leer config.json ({e}). Corre esto desde la carpeta de Ónix.")
    pin = cfg.get("pin") or {}
    token = str(pin.get("token") or "")
    if not token:
        sys.exit("Tu config.json no trae la llave del Pin (pin.token): conecta el Pin una vez desde la app y vuelve a "
                 "intentar.")
    return int(pin.get("puerto") or 8766), token


def mandar(frase, puerto, token, espera):
    """(segundos, respuesta, error). Nunca regresa ni imprime la llave."""
    req = urllib.request.Request(f"http://127.0.0.1:{puerto}/cel/texto", method="POST",
                                 data=json.dumps({"texto": frase}).encode("utf-8"),
                                 headers={"X-Onix-Token": token, "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=espera) as r:
            return time.time() - t0, r.read().decode("utf-8", "ignore").strip(), None
    except urllib.error.HTTPError as e:
        cuerpo = e.read().decode("utf-8", "ignore")[:120]
        return time.time() - t0, "", f"HTTP {e.code} {cuerpo}".strip()
    except urllib.error.URLError as e:
        return time.time() - t0, "", f"No contestó Ónix en el puerto {puerto} ({e.reason}): ¿está abierto?"
    except TimeoutError:
        return time.time() - t0, "", f"Tardó más de {espera} s"


def tamano_log():
    try:
        return LOG.stat().st_size
    except OSError:
        return 0


def lineas_nuevas(desde):
    try:
        with open(LOG, "rb") as f:
            f.seek(desde)
            return f.read().decode("utf-8", "ignore").splitlines()
    except OSError:
        return []


def camino(lineas):
    """Por dónde se fue la orden, leyendo lo que escribió Ónix en su log mientras la atendía."""
    modelo, herramientas, rapido, lector = "", "", False, 0
    for l in lineas:
        if "Entendido en" in l:
            rapido = True
        m = re.search(r"Cerebro: (\w+)", l)
        if m:
            modelo = m.group(1)
        m = re.search(r"Jarvis respondió en [\d.]+ s \(usó: ([^)]*)\)", l)
        if m:
            herramientas = m.group(1)
        if "Lector seguro" in l:
            lector += 1
    if rapido and not modelo:
        return "al instante (sin Claude)"
    partes = [f"Claude {modelo}" if modelo else "Claude"]
    if herramientas:
        partes.append(herramientas[:60])
    if lector:
        partes.append(f"lector ×{lector}")
    return " · ".join(partes)


def fila(n, frase, segundos, via, respuesta, error):
    corta = " ".join((error or respuesta or "").split())[:90]
    return f"{n:>2}  {segundos:6.1f} s  {frase[:52]:<52}  {via[:48]:<48}  {corta}"


def preguntar(texto):
    try:
        return input(f"{texto} [s/n] ").strip().lower().startswith("s")
    except EOFError:
        return False


def main():
    ap = argparse.ArgumentParser(description="Mide cuánto tarda Ónix con las frases de la demo de la expo.")
    ap.add_argument("--todo", action="store_true", help="también las que hacen algo (preguntando antes de cada una)")
    ap.add_argument("--veces", type=int, default=1, help="cuántas veces cada frase (2 = la segunda con caché caliente)")
    args = ap.parse_args()
    puerto, token = leer_config()
    lista = [(f, nota, 120) for f, nota in SEGURAS]
    if args.todo:
        lista += CON_PERMISO
    encabezado = f"{'#':>2}  {'tiempo':>8}  {'frase':<52}  {'por dónde':<48}  respuesta"
    filas = []
    print(f"Ensayo de la expo · {time.strftime('%d %b %Y %H:%M')} · Ónix en 127.0.0.1:{puerto}\n")
    print(encabezado)
    n = 0
    for frase, nota, espera in lista:
        if (frase, nota, espera) in CON_PERMISO and not preguntar(f"\n«{frase}»: {nota}. ¿La mando?"):
            continue
        for _ in range(max(1, args.veces)):
            n += 1
            antes = tamano_log()
            segundos, respuesta, error = mandar(frase, puerto, token, espera)
            time.sleep(0.4)                       # que Ónix alcance a escribir su log
            via = camino(lineas_nuevas(antes)) if LOG.exists() else "?"
            linea = fila(n, frase, segundos, via, respuesta, error)
            filas.append(linea)
            print(linea, flush=True)
    tiempos = [float(re.search(r"^\s*\d+\s+([\d.]+) s", x).group(1)) for x in filas]
    resumen = (f"\n{len(filas)} órdenes · más rápida {min(tiempos):.1f} s · más lenta {max(tiempos):.1f} s"
               if tiempos else "\nNo se mandó ninguna orden.")
    print(resumen)
    SALIDA.write_text(f"Ensayo de la expo · {time.strftime('%d %b %Y %H:%M')}\n\n{encabezado}\n" + "\n".join(filas)
                      + resumen + "\n", encoding="utf-8")
    print(f"Lo guardé en {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
