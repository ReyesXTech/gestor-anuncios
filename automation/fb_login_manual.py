# -*- coding: utf-8 -*-
"""
Login manual de Facebook — se ejecuta UNA vez.
Abre Chrome con el perfil persistente; tú inicias sesión a mano;
al pulsar ENTER se guarda el perfil y las cookies para futuras ejecuciones.
"""

import os
import json
import asyncio
import time

from pydoll.browser import Chrome
from pydoll.browser.options import ChromiumOptions

from runtime_paths import chrome_profile_dir, state_file

_HERE        = os.path.dirname(os.path.abspath(__file__))
_PROFILE_DIR = str(chrome_profile_dir())
COOKIES_BACKUP = str(state_file("fb_cookies_backup.json"))


async def main():
    options = ChromiumOptions()
    options.add_argument(f"--user-data-dir={_PROFILE_DIR}")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--start-maximized")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.start_timeout = 60
    options.headless = False

    async with Chrome(options=options) as browser:
        tab = await browser.start()
        await tab.go_to("https://www.facebook.com/")

        print()
        print("=" * 60)
        print("👉 Inicia sesión MANUALMENTE en la ventana del navegador.")
        print("👉 Cuando estés en el feed, pulsa ENTER aquí.")
        print("=" * 60)
        input()

        # Verificación rápida
        try:
            cookies = await tab.get_cookies()
            names = [c.get("name") for c in cookies]
            has_c_user = "c_user" in names
            has_xs = "xs" in names

            print(f"\n📋 Cookies detectadas: {len(cookies)}")
            print(f"   c_user: {'✅' if has_c_user else '❌'}")
            print(f"   xs:     {'✅' if has_xs else '❌'}")

            with open(COOKIES_BACKUP, "w", encoding="utf-8") as f:
                json.dump(cookies, f, indent=2, ensure_ascii=False)
            print(f"💾 Backup guardado en {COOKIES_BACKUP}")

            if not (has_c_user and has_xs):
                print("⚠️  Faltan cookies críticas. ¿Seguro que iniciaste sesión?")
        except Exception as e:
            print(f"⚠️  No se pudieron leer las cookies: {e}")

        print("\n⏳ Esperando 3s para sincronizar el perfil a disco...")
        await asyncio.sleep(3)
        print("🔒 Cerrando. El perfil queda guardado en:")
        print(f"   Ruta: {_PROFILE_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
