# -*- coding: utf-8 -*-
"""
Orquestador: publica una lista de anuncios en Facebook en tandas de hasta 9 grupos.

Uso:
    python facebook_orquestador.py                      # sin filtro de categoría
    python facebook_orquestador.py --category=3         # una categoría
    python facebook_orquestador.py --category=3,5       # varias
    python facebook_orquestador.py --max-pages=2        # tope de páginas de la API
"""

import os
import sys
import json
import time
import random
import asyncio
import argparse
import signal
import traceback
from datetime import datetime

from pydoll.browser import Chrome
from pydoll.browser.options import ChromiumOptions

from facebook_api import fetch_all_publishable
from facebook_formateador import formatear_lote
from facebook_publicar_uno import (
    ejecutar_publicacion_facebook,
    log_step,
)
from runtime_paths import chrome_profile_dir, state_file

_HERE = os.path.dirname(os.path.abspath(__file__))
_PROFILE_DIR = str(chrome_profile_dir())
ESTADO_FILE = str(state_file("estado_lote.json"))

FACEBOOK_HOME = "https://www.facebook.com/"
# Espera entre tandas del mismo anuncio.
# Click_publicar ya confirma el cierre del modal (3-5s), así que esta espera
# es solo un pequeño margen para dejar respirar al navegador.
ESPERA_MIN = 1
ESPERA_MAX = 2
ESPERA_ENTRE_ANUNCIOS = 0.5  # segundos entre un anuncio y el siguiente
MAX_INTENTOS_POR_TANDA = 3


# ---------------------------------------------------------------------
# SEÑALES: convertir SIGTERM (botón de stop del backend) en KeyboardInterrupt
# ---------------------------------------------------------------------
def _termination_handler(signum, frame):
    """SIGTERM → KeyboardInterrupt, para que el except lo capture y guarde."""
    print(f"\n[{time.strftime('%H:%M:%S')}] 🛑 Recibida señal {signum}. "
          f"Guardando estado antes de salir...", flush=True)
    raise KeyboardInterrupt()

signal.signal(signal.SIGTERM, _termination_handler)
# SIGINT (Ctrl+C) ya lo maneja Python como KeyboardInterrupt por defecto.


# ---------------------------------------------------------------------
# ESTADO
# ---------------------------------------------------------------------
def cargar_estado():
    if not os.path.isfile(ESTADO_FILE):
        return None
    try:
        with open(ESTADO_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def guardar_estado(estado):
    with open(ESTADO_FILE, "w", encoding="utf-8") as f:
        json.dump(estado, f, indent=2, ensure_ascii=False)


def borrar_estado():
    if os.path.isfile(ESTADO_FILE):
        os.remove(ESTADO_FILE)


STATE_VERSION = 3


def nuevo_estado(batch_size):
    return {
        "version": STATE_VERSION,
        "completados": [],
        "ad_actual_id": None,
        "grupos_publicados": [],
        "batch_size": batch_size,
        "ultima_actualizacion": None,
    }


def migrar_v2_a_v3(estado_v2, batch_size):
    """Convierte un estado v2 a v3 preservando los completados."""
    return {
        "version": STATE_VERSION,
        "completados": list(estado_v2.get("completados", [])),
        "ad_actual_id": None,
        "grupos_publicados": [],
        "batch_size": batch_size,
        "ultima_actualizacion": estado_v2.get("ultima_actualizacion"),
    }




# ---------------------------------------------------------------------
# PUBLICAR CON REINTENTOS
# ---------------------------------------------------------------------
async def publicar_con_reintentos(tab, anuncio, excluidos, verificar_pagina=True, page_name=None):
    for intento in range(1, MAX_INTENTOS_POR_TANDA + 1):
        log_step(f"      🔁 Intento {intento}/{MAX_INTENTOS_POR_TANDA}")
        # Respetamos lo que dice el orquestador. Si ya está verificada
        # la página para esta categoría, no la re-verificamos en
        # reintentos: el fallo de una tanda no implica estar en el
        # contexto equivocado.
        verify_this = verificar_pagina
        try:
            resultado = await ejecutar_publicacion_facebook(
                tab, anuncio, excluidos,
                verificar_pagina=verify_this,
                page_name=page_name,
            )
            if resultado.get("success"):
                return resultado
            log_step(f"      ⚠️ success=False: {resultado}")
        except ConnectionRefusedError as e:
            log_step(f"      ❌ Conexión con el navegador PERDIDA: {e}")
            log_step("      🔄 El navegador se cerró o CDP cayó. Abortando reintentos.")
            return None
        except Exception as e:
            log_step(f"      ⚠️ Excepción: {type(e).__name__}: {e}")
            traceback.print_exc()
            # Captura del estado actual para auditoría
            try:
                from facebook_publicar_uno import _captura_diagnostico
                await _captura_diagnostico(
                    tab,
                    f"excepcion_{type(e).__name__}",
                )
            except Exception:
                pass
        if intento < MAX_INTENTOS_POR_TANDA:
            log_step("      ⏳ Esperando 10s antes del siguiente intento...")
            await asyncio.sleep(10)
    return None

# ---------------------------------------------------------------------
# PREPARAR LISTA DE ANUNCIOS
# ---------------------------------------------------------------------
def preparar_anuncios(categories, providers, max_pages, batch_size=0):
    log_step(
        f"📡 Solicitando anuncios publicables "
        f"(categories={categories!r}, providers={providers!r})..."
    )
    try:
        raw = fetch_all_publishable(
            categories=categories, providers=providers, max_pages=max_pages,
            require_page=True,
        )
    except Exception as e:
        log_step(f"❌ Error consultando la API: {type(e).__name__}: {e}")
        return []

    if not raw:
        log_step("ℹ️ La API no devolvió anuncios. Nada que hacer.")
        return []

    log_step(f"📦 Formateando {len(raw)} listings crudos...")
    formateados = formatear_lote(raw)

    # Orden base: por página de Facebook, manteniendo el orden de la API
    formateados.sort(key=lambda a: (a.get("page_name") or "zzz_sin_pagina",))

    # Round-robin: interleave por páginas en bloques de `batch_size`
    if batch_size and batch_size > 0:
        grupos: dict = {}
        for a in formateados:
            page = a.get("page_name") or "zzz_sin_pagina"
            grupos.setdefault(page, []).append(a)

        ordenadas = []
        pages = list(grupos.keys())
        while any(grupos[p] for p in pages):
            for p in pages:
                lote = grupos[p][:batch_size]
                ordenadas.extend(lote)
                grupos[p] = grupos[p][batch_size:]
        formateados = ordenadas
        log_step(f"🔀 Round-robin activado (batch_size={batch_size})")

    # Log del agrupamiento final
    from itertools import groupby
    resumen = []
    for page, grupo in groupby(formateados, key=lambda a: a.get("page_name")):
        resumen.append(f"{page or 'sin_pagina'}={len(list(grupo))}")
    log_step(f"📦 {len(formateados)} anuncios listos. Páginas: {', '.join(resumen)}")
    return formateados


# ---------------------------------------------------------------------
# BUCLE PRINCIPAL
# ---------------------------------------------------------------------
async def orquestar(categories, providers, max_pages, batch_size, mode):
    anuncios = preparar_anuncios(categories, providers, max_pages, batch_size)
    total = len(anuncios)

    if total == 0:
        log_step("✅ Terminado limpiamente: no hay anuncios publicables.")
        return

    # ─── Estado ───
    if mode == "fresh":
        log_step("🆕 Modo fresh: descartando estado anterior.")
        borrar_estado()
        estado = nuevo_estado(batch_size)
    else:
        estado = cargar_estado()
        if estado is not None and estado.get("version") == 2:
            log_step("📦 Migrando estado v2 → v3...")
            estado = migrar_v2_a_v3(estado, batch_size)
        if estado is None:
            log_step("🆕 No había estado previo, creando nuevo.")
            estado = nuevo_estado(batch_size)
        else:
            log_step(f"▶️ Retomando: {len(estado.get('completados', []))} "
                     f"anuncios ya completados.")

    guardar_estado(estado)
    completados = set(estado.get("completados", []))
    ad_actual_id = estado.get("ad_actual_id")
    grupos_publicados_prev = estado.get("grupos_publicados", [])

    # ─── Orden de procesamiento: en-curso primero, luego el resto saltando completados ───
    ads_a_procesar = []
    if ad_actual_id is not None and ad_actual_id not in completados:
        for a in anuncios:
            if a.get("id") == ad_actual_id:
                ads_a_procesar.append(a)
                break
    for a in anuncios:
        aid = a.get("id")
        if aid in completados:
            continue
        if aid == ad_actual_id:
            continue
        ads_a_procesar.append(a)

    log_step(f"📋 Procesando {len(ads_a_procesar)} anuncios "
             f"({len(completados)} ya completados, {total} total).")

    # ─── Navegador ───
    options = ChromiumOptions()
    options.add_argument(f"--user-data-dir={_PROFILE_DIR}")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--start-maximized")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.start_timeout = 60
    options.headless = False

    browser = Chrome(options=options)
    tab = await browser.start()
    log_step("🌐 Navegador abierto.")

    pagina_verificada = False
    pagina_actual = None

    await tab.go_to(FACEBOOK_HOME)
    await asyncio.sleep(1)

    inicio = time.time()
    try:
        for idx, anuncio in enumerate(ads_a_procesar):
            aid = anuncio.get("id")

            # Recuperar grupos previos si es el ad en curso
            if aid == ad_actual_id:
                grupos_publicados = list(grupos_publicados_prev)
                estado["ad_actual_id"] = None
                estado["grupos_publicados"] = []
                guardar_estado(estado)
                log_step(f"🔁 Retomando anuncio en curso (id={aid}), "
                         f"{len(grupos_publicados)} grupos ya publicados.")
            else:
                grupos_publicados = []

            page_name = (anuncio.get("page_name") or "").strip()
            if not page_name:
                log_step(f"   ⏭️  id={aid} omitido: sin página configurada.")
                continue

            if page_name != pagina_actual:
                log_step("")
                log_step("═" * 62)
                log_step(f"🔄 CAMBIO DE PÁGINA: {pagina_actual} → {page_name}")
                log_step("═" * 62)
                pagina_actual = page_name
                pagina_verificada = False

            log_step("")
            log_step("═" * 62)
            log_step(f"📢 ANUNCIO {idx+1}/{len(ads_a_procesar)}   id={aid}")
            log_step(f"   Grupos ya publicados: {len(grupos_publicados)}")
            log_step("═" * 62)

            numero_tanda = 0
            anuncio_fallido = False

            while True:
                numero_tanda += 1
                log_step(f"   🔄 Tanda #{numero_tanda}")

                excluidos = set(
                    (g["name"], g["occurrence"])
                    for g in grupos_publicados
                )
                pedir_verificacion = not pagina_verificada

                resultado = await publicar_con_reintentos(
                    tab, anuncio, excluidos,
                    verificar_pagina=pedir_verificacion,
                    page_name=page_name,
                )

                if pedir_verificacion and resultado:
                    pagina_verificada = True

                if not resultado:
                    log_step(f"   ❌ Tanda #{numero_tanda} falló. Se salta el anuncio.")
                    estado["ad_actual_id"] = aid
                    estado["grupos_publicados"] = list(grupos_publicados)
                    estado["ultima_actualizacion"] = datetime.now().isoformat()
                    guardar_estado(estado)
                    anuncio_fallido = True
                    break

                seleccionados = resultado.get("groups_selected", [])
                motivo_fin = resultado.get("motivo_fin", "max_alcanzado")

                for name, occ in seleccionados:
                    grupos_publicados.append({"name": name, "occurrence": occ})

                if motivo_fin != "agotado":
                    estado["ad_actual_id"] = aid
                    estado["grupos_publicados"] = list(grupos_publicados)
                    estado["ultima_actualizacion"] = datetime.now().isoformat()
                    guardar_estado(estado)

                log_step(f"   ✅ Tanda #{numero_tanda}: {len(seleccionados)} grupos. "
                         f"Acumulado: {len(grupos_publicados)}.")

                if motivo_fin == "agotado":
                    log_step(f"   🎉 Anuncio {idx+1} COMPLETADO en "
                             f"{len(grupos_publicados)} grupos.")
                    completados.add(aid)
                    estado["completados"] = sorted(completados)
                    estado["ad_actual_id"] = None
                    estado["grupos_publicados"] = []
                    estado["ultima_actualizacion"] = datetime.now().isoformat()
                    guardar_estado(estado)
                    log_step(f"   ⏳ Esperando {ESPERA_ENTRE_ANUNCIOS}s...")
                    await asyncio.sleep(ESPERA_ENTRE_ANUNCIOS)
                    break

                espera = random.randint(ESPERA_MIN, ESPERA_MAX)
                log_step(f"   ⏳ Esperando {espera}s antes de la siguiente tanda...")
                await asyncio.sleep(espera)

            if anuncio_fallido:
                pass # Ya no hacemos continue aquí para que evalúe la pausa

            # ─── PAUSA ENTRE RONDAS DE ROUND-ROBIN ───
            if batch_size > 0 and (idx + 1) % batch_size == 0 and (idx + 1) < len(ads_a_procesar):
                log_step("")
                log_step("═" * 62)
                log_step(f"⏳ ROUND-ROBIN: Se completaron {batch_size} anuncios de este lote.")
                log_step(f"   Esperando 5 minutos (300s) antes de la siguiente ronda...")
                log_step("═" * 62)
                await asyncio.sleep(300)

        # ─── Resumen final ───
        log_step("")
        log_step("═" * 62)
        log_step(f"🎉 FIN: {len(completados)}/{total} anuncios completados.")
        duracion = int(time.time() - inicio)
        log_step(f"⏱️  Duración total: {duracion // 60}m {duracion % 60}s")
        log_step("═" * 62)

        todos_ids = [a.get("id") for a in anuncios]
        pendientes_ids = [i for i in todos_ids if i not in completados]

        if pendientes_ids:
            log_step("")
            log_step("─" * 62)
            log_step(f"⚠️  {len(pendientes_ids)} anuncios NO se publicaron. "
                     f"Reintenta con --resume.")
            log_step("─" * 62)
            for a in anuncios:
                if a.get("id") in pendientes_ids:
                    ident = a.get("identifier") or "—"
                    titulo = (a.get("title") or "")[:55]
                    log_step(f"   ✗ id={a['id']:>4}  [{ident:>10}]  {titulo}")
            log_step("─" * 62)
            log_step(f"   Total pendientes: {len(pendientes_ids)}")
            log_step("─" * 62)

    except KeyboardInterrupt:
        log_step("")
        log_step("⚠️  Interrumpido por el usuario. Guardando estado...")
        estado["ultima_actualizacion"] = datetime.now().isoformat()
        guardar_estado(estado)
        log_step(f"💾 Estado guardado. {len(completados)} completados.")
    except Exception as e:
        log_step(f"❌ Error en el orquestador: {type(e).__name__}: {e}")
        traceback.print_exc()
        estado["ultima_actualizacion"] = datetime.now().isoformat()
        guardar_estado(estado)
        log_step("💾 Estado guardado por seguridad.")
    finally:
        log_step("⏳ Cerrando navegador en 3s...")
        await asyncio.sleep(3)
        try:
            await browser.stop()
        except Exception:
            pass
        log_step("🔒 Navegador cerrado.")


# ---------------------------------------------------------------------
# ENTRYPOINT
# ---------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="Orquestador de publicación en Facebook")
    ap.add_argument("--category", dest="categories", default=None,
                    help="Categoría(s) separadas por coma. Ej: 3 o 3,5")
    ap.add_argument("--provider", dest="providers", default=None,
                    help="Proveedor(es) separados por coma. Ej: 2 o 2,5")
    ap.add_argument("--max-pages", dest="max_pages", type=int, default=5,
                    help="Máx páginas a solicitar a la API (default 5)")
    ap.add_argument("--batch-size", dest="batch_size", type=int, default=0,
                    help="Round-robin: cuántos anuncios por categoría antes "
                         "de cambiar. 0 = sin round-robin.")
    ap.add_argument("--resume", action="store_true",
                    help="Retomar desde el estado guardado.")
    ap.add_argument("--fresh", action="store_true",
                    help="Empezar de cero (borra el estado guardado).")
    args = ap.parse_args()

    if args.resume and args.fresh:
        ap.error("--resume y --fresh son mutuamente excluyentes")

    mode = "fresh" if args.fresh else "resume"

    categories = args.categories if args.categories else None
    providers = args.providers if args.providers else None

    asyncio.run(orquestar(
        categories, providers, args.max_pages,
        args.batch_size, mode,
    ))


if __name__ == "__main__":
    main()
