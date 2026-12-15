"""El modo privado desde el chat de la app (8 dic 2026), con el servidor falso (falso.py) y los ajustes simulados aquí:
el botón de arriba (Ónix / Privado / Sin filtros), la hoja «Con qué piensa este chat» con «Igual en tus compus», la
línea que sale en el chat al cambiar de modo y lo que se le manda a Ónix (/app/ajustes) en cada caso.
Uso: python falso.py &  y luego  python capturas_modo_chat.py [carpeta]. Falla (código 1) si algo no salió.
Saca cada pantalla en claro y en oscuro, con «reducir movimiento» prendido."""
import asyncio
import json
import sys
from pathlib import Path

from playwright.async_api import async_playwright

PUERTO = 8790


def ajustes_base():
    return {"cerebro_modo": "onix", "sin_filtros_acepto": False, "cerebro_chat_aparte": False,
            "cerebro_modo_chat": "onix", "usuario": "Alex", "asistente": "Ónix"}


async def una_vuelta(p, salida, tema):
    estado = ajustes_base()
    mandado = []
    b = await p.chromium.launch()
    c = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
                            color_scheme=tema, reduced_motion="reduce",
                            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
                                       "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
    pg = await c.new_page()
    errores = []
    pg.on("pageerror", lambda e: errores.append(str(e)))

    async def r_ajustes(route):
        if route.request.method == "POST":
            d = json.loads(route.request.post_data or "{}")
            mandado.append(d)
            estado.update({k: v for k, v in d.items() if k in estado})
            await route.fulfill(json={"ok": True})
        else:
            await route.fulfill(json=estado)

    async def r_orden(route):
        texto = (json.loads(route.request.post_data or "{}").get("texto") or "")
        r = "Es una función que se llama a sí misma hasta llegar al caso base." if "recursiva" in texto else "Listo."
        await route.fulfill(body=r, content_type="text/plain; charset=utf-8")

    await pg.route("**/app/ajustes", r_ajustes)
    await pg.route("**/app/orden", r_orden)
    await pg.goto(f"http://127.0.0.1:{PUERTO}/")
    await pg.wait_for_timeout(1200)
    await pg.click("nav.tabs button:nth-child(4)")
    await pg.wait_for_timeout(700)

    boton = pg.locator(".modo-chat")
    assert "Ónix" in await boton.inner_text(), await boton.inner_text()
    await pg.screenshot(path=str(salida / f"modo_{tema}_1_chat_normal.png"))

    # una plática normal y luego a privado, con «Igual en tus compus» prendido: cambia el modo de todas
    await pg.fill("textarea", "Qué es una función recursiva")
    await pg.click(".cuadro.lleno")
    await pg.wait_for_selector(".platica .el >> text=caso base", timeout=8000)
    await boton.click()
    await pg.wait_for_selector(".hoja-modal", timeout=4000)
    await pg.wait_for_timeout(400)
    hoja = await pg.locator(".hoja-modal").inner_text()
    assert "Con qué piensa este chat" in hoja and "Igual en tus compus" in hoja, hoja
    assert "cambia también en tu PC, tu Mac y el Pin" in hoja, hoja
    await pg.screenshot(path=str(salida / f"modo_{tema}_2_hoja_igual.png"))
    await pg.locator(".hoja-modal .fila >> text=Privado").first.click()
    await pg.wait_for_timeout(900)
    assert {"cerebro_modo": "privado"} in mandado or any(d.get("cerebro_modo") == "privado" for d in mandado), mandado
    assert "Privado" in await boton.inner_text()
    aviso = await pg.locator(".aviso-modo").last.inner_text()
    assert "Desde aquí, privado: esta plática no se guarda." == aviso, aviso
    assert "Privado: no se guarda nada" == await pg.locator("textarea").get_attribute("placeholder")
    await pg.screenshot(path=str(salida / f"modo_{tema}_3_chat_privado.png"))

    # «Igual en tus compus» apagado: solo este chat; tus compus siguen en privado y el chat regresa a Ónix
    await boton.click()
    await pg.wait_for_selector(".hoja-modal", timeout=4000)
    await pg.wait_for_timeout(400)
    await pg.locator(".hoja-modal .interruptor, .hoja-modal [role=switch]").first.click()
    await pg.wait_for_timeout(900)
    ult = {k: v for d in mandado for k, v in d.items()}
    assert ult.get("cerebro_chat_aparte") is True and ult.get("cerebro_modo_chat") == "privado", mandado
    hoja = await pg.locator(".hoja-modal").inner_text()
    assert "Solo cambia este chat. Tus compus siguen en Privado." in hoja, hoja
    await pg.screenshot(path=str(salida / f"modo_{tema}_4_hoja_aparte.png"))
    await pg.locator(".hoja-modal .fila >> text=Ónix").first.click()
    await pg.wait_for_timeout(900)
    ult = {k: v for d in mandado for k, v in d.items()}
    assert ult.get("cerebro_modo_chat") == "onix" and ult.get("cerebro_modo") == "privado", mandado
    assert "Ónix" in await boton.inner_text()
    assert "Desde aquí, Ónix normal" in await pg.locator(".aviso-modo").last.inner_text()
    await pg.screenshot(path=str(salida / f"modo_{tema}_5_chat_aparte_onix.png"))

    # sin filtros pide aceptar los riesgos antes de prenderse
    await boton.click()
    await pg.wait_for_selector(".hoja-modal", timeout=4000)
    await pg.wait_for_timeout(400)
    await pg.locator(".hoja-modal .fila >> text=Sin filtros").first.click()
    await pg.wait_for_timeout(500)
    assert "¿Prendo el modo sin filtros?" in await pg.locator(".hoja-modal").inner_text()
    ult = {k: v for d in mandado for k, v in d.items()}
    assert ult.get("cerebro_modo_chat") == "onix", mandado          # todavía no cambia nada
    await pg.screenshot(path=str(salida / f"modo_{tema}_6_sin_filtros_confirmar.png"))

    await b.close()
    return errores


async def main(salida):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    errores = []
    async with async_playwright() as p:
        for tema in ("light", "dark"):
            errores += await una_vuelta(p, salida, tema)
    if errores:
        print("Errores de la página:", errores)
        sys.exit(1)
    print("Listo:", salida)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "capturas_modo_chat"))
