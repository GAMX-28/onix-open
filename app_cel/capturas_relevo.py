"""El chat al cambiar de compu (1 dic 2026), con el servidor falso (falso.py) y lo demás simulado aquí: la burbuja que
se corta cuando se apaga la Mac (con «Seguir»), los links con su nombre, el trabajo de fondo que termina en la misma
burbuja e Inicio y el chat diciendo lo mismo de quién atiende.
Uso: python falso.py &  y luego  python capturas_relevo.py [carpeta]. Falla (código 1) si algo no salió."""
import asyncio
import json
import sys
import time
from pathlib import Path

from playwright.async_api import async_playwright

PUERTO = 8790
OID, OID2 = "abc123def4567890", "fed987cba6543210"
ESTADO = {"mac": True, "corte": False, "fondo_listo": False, "orden": 0}
RESPUESTA = ("Encontré 3 vuelos a Madrid en premium economy desde 1,280 USD, el más barato con escala en Bogotá. "
             "Los puedes ver en https://www.google.com/travel/flights?q=Flights%20to%20MAD%20from%20MEX%20premium%20economy "
             "o en [Aeroméxico](https://aeromexico.com/es-mx/reserva?origen=MEX&destino=MAD%20premium).")


def latidos():
    ahora = time.time()
    pc = ({"t": ahora - 5, "nombre": "Mac mini de Alex", "equipo": "Alexs-Mac-mini.local", "relevo": True, "pin_cerca": True}
          if ESTADO["mac"] else {"t": ahora - 4000, "pin_cerca": False})
    return {"ahora": ahora, "latidos": {"pc": pc, "nube": {"t": ahora - 8, "pin_cerca": False}}}


def progreso(oid, inicio):
    ahora = time.time()
    if oid == OID:
        if ESTADO["corte"]:
            return {"ok": False, "cortada": True, "error": "Se cortó: la compu que lo estaba haciendo se apagó o ya te atiende otra."}
        return {"ok": True, "id": oid, "estado": "trabajando", "inicio": inicio, "fin": None, "ahora": ahora, "n": 2,
                "eventos": [{"n": 1, "tipo": "paso", "id": "t1", "frase": "Buscando vuelos en Google Flights", "t": inicio + 1},
                            {"n": 2, "tipo": "fin_paso", "id": "t1", "ok": True, "salida": [], "segundos": 6}]}
    ev = [{"n": 1, "tipo": "nota", "texto": "Va, lo estoy buscando en premium economy."},
          {"n": 2, "tipo": "paso", "id": "fondo3", "frase": "En segundo plano: Vuelos a Madrid en premium economy", "t": inicio + 1}]
    if ESTADO["fondo_listo"]:
        ev += [{"n": 3, "tipo": "fin_paso", "id": "fondo3", "ok": True, "salida": [], "segundos": 94},
               {"n": 4, "tipo": "fin", "estado": "listo"}]
        return {"ok": True, "id": oid, "estado": "listo", "inicio": inicio, "fin": inicio + 96, "ahora": ahora, "n": 4,
                "eventos": ev, "pasos": 1, "respuesta": "Va, lo estoy buscando en premium economy.\n\n" + RESPUESTA}
    return {"ok": True, "id": oid, "estado": "trabajando", "inicio": inicio, "fin": None, "ahora": ahora, "n": 2, "eventos": ev}


async def main(salida):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    inicio = time.time()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        c = await b.new_context(viewport={"width": 393, "height": 852}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
                                           "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
        pg = await c.new_page()
        errores = []
        pg.on("pageerror", lambda e: errores.append(str(e)))

        async def r_latidos(route):
            await route.fulfill(json=latidos())

        async def r_datos(route):
            res = await route.fetch()
            d = await res.json()
            d.update(latidos())
            await route.fulfill(json=d)

        async def r_orden(route):
            ESTADO["orden"] += 1
            texto = (json.loads(route.request.post_data or "{}").get("texto") or "")
            if "fondo" in texto:
                cuerpo = f"[[orden:{OID2}]]"            # lo que ya dijo va como nota en la burbuja
            elif ESTADO["orden"] == 1:
                cuerpo = f"[[orden:{OID}]]"
            else:
                cuerpo = RESPUESTA
            await route.fulfill(body=cuerpo, content_type="text/plain; charset=utf-8")

        async def r_progreso(route):
            d = json.loads(route.request.post_data or "{}")
            await route.fulfill(json=progreso(d.get("id"), inicio))

        await pg.route("**/app/latidos", r_latidos)
        await pg.route("**/api/datos*", r_datos)
        await pg.route("**/app/orden", r_orden)
        await pg.route("**/app/orden/progreso", r_progreso)
        await pg.goto(f"http://127.0.0.1:{PUERTO}/")
        await pg.wait_for_timeout(1200)
        inicio_txt = (await pg.locator(".estado-tarjeta").inner_text()).lower()   # va en mayúsculas por CSS
        assert "mac\natendiendo" in inicio_txt, inicio_txt

        # el chat dice lo mismo que Inicio
        await pg.click("nav.tabs button:nth-child(4)")
        await pg.wait_for_timeout(500)
        cab = await pg.locator(".icono-btn.con-texto").first.inner_text()
        assert "Mac mini de Alex" in cab, cab
        await pg.fill("textarea", "Busca vuelos a Madrid en premium economy")
        await pg.click(".cuadro.lleno")
        await pg.wait_for_selector(".trabajo .tr-paso", timeout=8000)
        await pg.wait_for_timeout(600)

        # se apaga la Mac: tu nube contesta que se cortó y el chat ya dice que atiende tu nube
        ESTADO["mac"], ESTADO["corte"] = False, True
        await pg.wait_for_selector(".trabajo.fin .tr-seguir", timeout=8000)
        await pg.wait_for_timeout(800)
        nota = await pg.locator(".tr-corte .tr-nota").inner_text()
        assert "Se cortó cuando cambiaste de tu Mac a tu nube." in nota, nota
        assert "Tu nube" in await pg.locator(".icono-btn.con-texto").first.inner_text()
        await pg.screenshot(path=str(salida / "relevo_cortada.png"))

        # Seguir: se manda otra vez y contesta tu nube, con los links por su nombre
        await pg.locator(".tr-seguir").click()
        await pg.wait_for_selector(".el a.enlace", timeout=8000)
        await pg.wait_for_timeout(400)
        el = await pg.locator(".platica .el").last.inner_text()
        assert "Google Flights" in el and "%20" not in el and "https://" not in el, el
        assert await pg.locator(".el a.enlace").last.get_attribute("target") == "_blank"
        assert await pg.locator(".el .sin-link").count() == 1                  # aeromexico.com no está en la lista
        await pg.screenshot(path=str(salida / "relevo_links.png"))

        # el trabajo de fondo sigue en la misma burbuja y ahí sale el resultado
        await pg.fill("textarea", "Ahora en segundo plano (fondo): lo mismo para el 20 de diciembre")
        await pg.click(".cuadro.lleno")
        await pg.wait_for_selector(".trabajo:not(.fin) .tr-paso.vivo", timeout=8000)
        await pg.wait_for_timeout(500)
        await pg.screenshot(path=str(salida / "relevo_fondo_trabajando.png"))
        ESTADO["fondo_listo"] = True
        await pg.wait_for_selector(".trabajo.fin", timeout=8000)
        await pg.wait_for_timeout(500)
        assert "1,280 USD" in await pg.locator(".tr-respuesta").last.inner_text()
        await pg.screenshot(path=str(salida / "relevo_fondo_listo.png"))

        # Inicio dice lo mismo que el chat
        await pg.evaluate("document.activeElement && document.activeElement.blur()")   # sin teclado, se ve la barra
        await pg.wait_for_timeout(400)
        await pg.click("nav.tabs button:nth-child(1)")
        await pg.wait_for_timeout(900)
        inicio_txt = (await pg.locator(".estado-tarjeta").inner_text()).lower()
        assert "nube\natendiendo" in inicio_txt and "pc\napagada" in inicio_txt, inicio_txt
        await pg.screenshot(path=str(salida / "relevo_inicio.png"))
        await b.close()
        print("errores:", errores)
        return not errores


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "capturas_relevo")) else 1)
