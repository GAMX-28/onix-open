import asyncio, sys
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        c = await b.new_context(viewport={"width": 393, "height": 852}, device_scale_factor=2, color_scheme=sys.argv[1] if len(sys.argv)>1 else "light", is_mobile=True, has_touch=True,
                                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
        pg = await c.new_page()
        errores = []
        pg.on("pageerror", lambda e: errores.append(str(e)))
        pg.on("console", lambda m: m.type == "error" and errores.append(m.text))
        await pg.goto("http://127.0.0.1:8790/")
        await pg.wait_for_timeout(1200)
        await pg.screenshot(path="cap_1_hoy.png")
        await pg.click("nav.tabs button:nth-child(2)"); await pg.wait_for_timeout(900)
        await pg.screenshot(path="cap_2_grabaciones.png")
        await pg.locator("button.fila:visible", has_text="Cálculo integral").first.click(); await pg.wait_for_timeout(1200)
        await pg.screenshot(path="cap_3_detalle.png")
        await pg.locator(".segmentos:visible button").nth(1).click(); await pg.wait_for_timeout(500)
        await pg.screenshot(path="cap_4_transcripcion.png")
        await pg.click("nav.tabs button:nth-child(3)"); await pg.wait_for_timeout(900)
        await pg.screenshot(path="cap_8_pin.png")
        await pg.click("nav.tabs button:nth-child(4)"); await pg.wait_for_timeout(600)
        await pg.screenshot(path="cap_5_onix.png")
        await pg.fill("textarea", "Recuérdame mañana a las 9 lo de Cálculo"); await pg.click(".cuadro.lleno"); await pg.wait_for_timeout(1700)
        await pg.screenshot(path="cap_6_platica.png")
        await pg.click("nav.tabs button:nth-child(5)"); await pg.wait_for_timeout(600)
        await pg.screenshot(path="cap_7_ajustes.png")
        print("errores:", errores)
        await b.close()

asyncio.run(main())
