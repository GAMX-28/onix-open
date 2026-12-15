"""La burbuja de trabajo del chat con el servidor falso (falso.py): pasos con ruedita, la tarjeta de permiso ahí
mismo y el resumen al final. Uso: ONIX_FALSO_RAPIDO=1 python falso.py &  y luego  python capturas_trabajo.py [carpeta]
Falla (código 1) si algo no salió."""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright

PUERTO = 8790


async def main(salida):
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch()
        c = await b.new_context(viewport={"width": 393, "height": 852}, device_scale_factor=2, is_mobile=True, has_touch=True,
                                color_scheme=sys.argv[2] if len(sys.argv) > 2 else "light",
                                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
                                           "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
        pg = await c.new_page()
        errores = []
        pg.on("pageerror", lambda e: errores.append(str(e)))
        await pg.goto(f"http://127.0.0.1:{PUERTO}/")
        await pg.wait_for_timeout(1000)
        await pg.click("nav.tabs button:nth-child(4)")
        await pg.wait_for_timeout(500)
        await pg.fill("textarea", "En la Mac: revisa onix, deshaz los cambios, corre las pruebas y dime la versión (5 comandos)")
        await pg.click(".cuadro.lleno")
        # pasos con su ruedita, y el permiso en el chat
        await pg.wait_for_selector(".trabajo .tr-rueda", timeout=8000)
        await pg.wait_for_selector(".trabajo .tr-permiso", timeout=15000)
        await pg.wait_for_timeout(400)
        hechos = await pg.locator(".trabajo .tr-paso .tr-ico.ok").count()
        assert hechos >= 2, f"esperaba ≥2 pasos con ✓ antes del permiso, hay {hechos}"
        assert await pg.locator(".trabajo .tr-paso.vivo .tr-rueda").count() == 1, "el paso que corre no tiene su ruedita"
        await pg.locator(".tr-ver").click()               # Ver detalles: las últimas líneas de cada comando
        await pg.wait_for_timeout(200)
        await pg.screenshot(path=str(salida / "chat_trabajo_permiso.png"))
        await pg.locator(".tr-permiso button", has_text="Permitir").click()
        await pg.wait_for_selector(".trabajo.fin .tr-resumen", timeout=20000)
        resumen = await pg.locator(".tr-resumen").inner_text()
        assert "Hecho en" in resumen and "5 pasos" in resumen, resumen
        assert "Deshice los cambios" in await pg.locator(".tr-respuesta").inner_text()
        await pg.locator(".tr-resumen").click()            # se abre: los 5 pasos, el último con ✗
        await pg.wait_for_timeout(200)
        assert await pg.locator(".trabajo.fin .tr-ico.mal").count() == 1
        await pg.screenshot(path=str(salida / "chat_trabajo_hecho.png"))
        # al volver a abrir la app la burbuja sigue ahí, cerrada en su resumen
        await pg.reload()
        await pg.wait_for_timeout(900)
        await pg.click("nav.tabs button:nth-child(4)")
        await pg.wait_for_timeout(500)
        assert "Hecho en" in await pg.locator(".tr-resumen").inner_text()
        await b.close()
        print("errores:", errores)
        return not errores


if __name__ == "__main__":
    sys.exit(0 if asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ".")) else 1)
