# -*- coding: utf-8 -*-
"""Login manual de Facebook para el perfil de un tenant (servidor/noVNC).

Uso:
    python login_tenant.py --tenant-id 00000000-0000-0000-0000-000000000001
"""
import argparse
import asyncio
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", required=True)
    args = parser.parse_args()

    data_dir = Path(
        os.environ.get("GESTOR_DATA_DIR", "~/.local/share/gestor-anuncios")
    ).expanduser()
    profile = data_dir / "chrome_profiles" / args.tenant_id
    profile.mkdir(parents=True, exist_ok=True)

    from pydoll.browser import Chrome
    from pydoll.browser.options import ChromiumOptions

    options = ChromiumOptions()
    options.add_argument(f"--user-data-dir={profile}")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--start-maximized")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.headless = False

    async def run():
        browser = Chrome(options=options)
        tab = await browser.start()
        try:
            await tab.go_to("https://www.facebook.com/")
            print("Inicia sesión manualmente en el navegador remoto.")
            print(f"Perfil: {profile}")
            input("Pulsa ENTER cuando termines... ")
        finally:
            try:
                await browser.stop()
            except Exception:
                pass

    asyncio.run(run())


if __name__ == "__main__":
    main()
