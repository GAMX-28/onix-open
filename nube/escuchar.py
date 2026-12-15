"""Dónde escuchan los servidores de la nube de Alex: solo por dentro (127.0.0.1) y por su red privada (la IP de
Tailscale de la nube). Nunca hacia internet: lo público (onixpin.com) entra por el túnel de Cloudflare, que llega por
127.0.0.1, y el Pin por su WireGuard (pin.py abre 10.77.0.1 aparte).

    ONIX_ESCUCHAR=todas     regresa al 0.0.0.0 de antes (si algo deja de llegar, en la unidad de systemd o al correrlo)

Tailscale tarda en arrancar después de reiniciar el servidor: la dirección privada se busca cada 20 s y se abre en
cuanto aparece (y otra vez si cambia), sin tumbar lo que ya escucha en 127.0.0.1.

Sin dependencias: este archivo se copia tal cual junto a servidor.py en /opt/onix-nube.
"""
import ipaddress
import logging
import os
import re
import subprocess
import threading
import time

log = logging.getLogger("onix")
RED_TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
ESPERA = 20


def todas():
    """¿Pidieron escuchar en todas las direcciones (como antes)?"""
    return (os.environ.get("ONIX_ESCUCHAR") or "").strip().lower() in ("todas", "0.0.0.0", "all", "publico")


def _de_tailscale(texto):
    for m in re.finditer(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b", texto or ""):
        try:
            if ipaddress.ip_address(m.group(1)) in RED_TAILSCALE:
                return m.group(1)
        except ValueError:
            continue
    return None


def ip_tailscale():
    """La IPv4 de Tailscale de esta máquina (100.64.0.0/10), o None si todavía no hay."""
    fija = (os.environ.get("ONIX_IP_PRIVADA") or "").strip()     # para pruebas (o una red privada que no es Tailscale)
    if fija:
        return fija
    for cmd in (["ip", "-4", "-o", "addr", "show", "dev", "tailscale0"], ["tailscale", "ip", "-4"]):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        ip = _de_tailscale(r.stdout)
        if ip:
            return ip
    return None


def principal(variable="ONIX_HOST"):
    """La dirección del servidor principal: la de la variable si la pusieron (los clientes: 127.0.0.1), 0.0.0.0 con
    ONIX_ESCUCHAR=todas, y si no 127.0.0.1 (lo privado se agrega aparte con en_red_privada)."""
    puesta = (os.environ.get(variable) or "").strip()
    if puesta:
        return puesta
    return "0.0.0.0" if todas() else "127.0.0.1"


def hace_falta_privada(variable="ONIX_HOST"):
    """Solo cuando nadie fijó la dirección y no se pidió «todas»: ahí falta abrir también la de Tailscale."""
    return not (os.environ.get(variable) or "").strip() and not todas()


def en_red_privada(fabrica, nombre="servidor", buscar=ip_tailscale, espera=ESPERA, una_vez=False):
    """Abre otro servidor (fabrica(ip) -> servidor de http.server) en la IP de Tailscale en cuanto exista, en un hilo
    aparte. Si la IP cambia, abre la nueva. una_vez: para pruebas, regresa después del primer intento."""
    abiertos = {}

    def correr(srv, ip):
        try:
            srv.serve_forever()
        except Exception as e:
            log.warning("%s: se cerró el oído de %s (%s)", nombre, ip, e)
        finally:
            abiertos.pop(ip, None)

    def ciclo():
        avisado = False
        while True:
            ip = None
            try:
                ip = buscar()
            except Exception as e:
                log.debug("%s: ¿IP de Tailscale? %s", nombre, e)
            if ip and ip not in abiertos:
                try:
                    srv = fabrica(ip)
                except OSError as e:
                    if not avisado:
                        log.warning("%s: todavía no puedo escuchar en %s (%s), reintento", nombre, ip, e)
                        avisado = True
                else:
                    abiertos[ip] = srv
                    log.info("%s: escuchando también en %s (Tailscale)", nombre, ip)
                    threading.Thread(target=correr, args=(srv, ip), daemon=True, name=f"{nombre}-{ip}").start()
            elif not ip and not avisado:
                log.info("%s: todavía no hay IP de Tailscale; por ahora solo 127.0.0.1", nombre)
                avisado = True
            if una_vez:
                return
            time.sleep(espera)

    if una_vez:
        ciclo()
        return abiertos
    threading.Thread(target=ciclo, daemon=True, name=f"{nombre}-tailscale").start()
    return abiertos
