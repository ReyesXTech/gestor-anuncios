# -*- coding: utf-8 -*-
"""
Publica UN anuncio en UNA tanda (hasta 9 grupos) en la página de Facebook.
No sabe nada de la API ni de listas de anuncios. Solo recibe:
  data = {"id": ..., "text": "...", "images": ["ruta1", ...]}
  excluidos = set de (name, occurrence) ya publicados
Y devuelve:
  {"success": bool, "groups_selected": [(name, occ), ...], "motivo_fin": "max_alcanzado"|"agotado"}
"""

import os
import sys
import json
import time
import asyncio
import random
import traceback

from pydoll.exceptions import ElementNotFound, WaitElementTimeout

from runtime_paths import chrome_profile_dir

# ---------------------------------------------------------------------
# RUTAS Y CONFIG
# ---------------------------------------------------------------------
_HERE        = os.path.dirname(os.path.abspath(__file__))
_PROFILE_DIR = str(chrome_profile_dir())

TARGET_PAGE_NAME = "Servicio de Automatización de Software"


# Mapa: category_id → nombre EXACTO de la Página en Facebook
CATEGORY_PAGES = {
    # Las claves deben coincidir EXACTAMENTE con Category.slug en la BD.
    "casas":                "Venta de Casas - Ventas JR",
    "vehiculos-electricos": "Venta de Motos Electricas - Ventas JR",
    "electrodomesticos":    "Venta de Electrodomésticos - Ventas JR",
    "paneles-inversores":   "Venta de Paneles e Inversores - Ventas JR",
    "alimentos":            "Venta de Alimentos - Ventas JR",
    # ⚠️ CONFIRMAR los nombres exactos de estas páginas en Facebook:
    "combustibles":         "Venta de Combustibles - Ventas JR",
    "estaciones-energia":   "Venta de Estaciones de Energía",
}


def normalizar(s: str) -> str:
    """Minúsculas + sin tildes + sin espacios dobles, para comparar."""
    import unicodedata
    if not s:
        return ""
    nfkd = unicodedata.normalize("NFD", s)
    sin_tildes = "".join(c for c in nfkd if unicodedata.category(c) != "Mn")
    return " ".join(sin_tildes.lower().split())


def get_page_for_category(category_slug) -> str:
    """Devuelve el nombre exacto de la Página para un category_slug."""
    if not category_slug:
        return TARGET_PAGE_NAME
    key = str(category_slug).strip().lower()
    return CATEGORY_PAGES.get(key, TARGET_PAGE_NAME)

MAX_GROUPS_PER_PUBLISH = 9

NON_GROUP_TEXTS = {
    "Promocionar publicación",
    "Compartir en historia",
    "Compartir en grupos",
    "Seleccionar grupos",
    "Destinatarios de la publicación",
    "Opciones de programación",
    "Agregar botón",
    "Ahora no",
    "Guardar",
    "Publicar",
    "Siguiente",
    "Atrás",
    "Volver",
}


# ---------------------------------------------------------------------
# HELPERS BÁSICOS
# ---------------------------------------------------------------------
def log_step(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


async def human_delay(min_s=0.5, max_s=1.5):
    await asyncio.sleep(random.uniform(min_s, max_s))


# ---------------------------------------------------------------------
# Captura de diagnóstico: guarda un PNG de la pantalla actual con
# timestamp + motivo, para auditar cualquier situación imprevista.
# ---------------------------------------------------------------------
_DIAG_DIR = os.path.join(_HERE, "diagnostico")

async def _captura_diagnostico(tab, motivo: str) -> str | None:
    """
    Toma una captura de la pestaña y la guarda en automation/diagnostico/.
    Devuelve la ruta del archivo, o None si falla.
    NO lanza excepción (si falla, solo loguea).
    """
    try:
        os.makedirs(_DIAG_DIR, exist_ok=True)
        ts = time.strftime("%Y%m%d_%H%M%S")
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in motivo)[:60]
        path = os.path.join(_DIAG_DIR, f"{ts}_{safe}.png")

        await tab.take_screenshot(path, quality=85, beyond_viewport=False)

        log_step(f"   📸 Captura guardada: {path}")
        return path
    except Exception as e:
        log_step(f"   ⚠️ No se pudo guardar captura: {type(e).__name__}: {e}")
        return None


def parse_cdp_value(res):
    if res is None:
        return None
    if isinstance(res, (str, int, float, bool)):
        return res
    if isinstance(res, dict):
        if "result" in res and isinstance(res["result"], dict):
            return parse_cdp_value(res["result"])
        if "value" in res:
            return parse_cdp_value(res["value"])
    return res


async def js_exec(tab, js_code, user_gesture=False):
    raw = await tab.execute_script(js_code, user_gesture=user_gesture)
    return parse_cdp_value(raw)


async def js_json(tab, js_code, user_gesture=False):
    raw = await js_exec(tab, js_code, user_gesture=user_gesture)
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except Exception:
            return {"_raw": raw}
    if isinstance(raw, dict):
        return raw
    return {}


async def wait_for_js(tab, js_check, timeout=30, interval=0.3, label=""):
    """Polling activo: comprueba cada `interval` segundos hasta `timeout`."""
    start = time.time()
    intento = 0
    while time.time() - start < timeout:
        intento += 1
        try:
            if await js_exec(tab, js_check):
                return True
        except Exception:
            pass
        if intento % 5 == 1:
            log_step(f"   ⏳ Esperando {label or 'condición'}... ({intento})")
        await asyncio.sleep(interval)
    if label:
        log_step(f"⚠️ Timeout esperando: {label}")
    return False

async def _detectar_layout_composer(tab):
    """
    Detecta el layout activo del composer.
    'modal'    -> editor dentro de div[role="dialog"][aria-modal="true"]
    'fullpage' -> editor con aria-placeholder del composer en la página
    None       -> todavía no está montado
    """
    js = """
    (() => {
        const modal = document.querySelector('div[role="dialog"][aria-modal="true"]');
        if (modal) {
            const ed = modal.querySelector(
                'div[contenteditable="true"][data-lexical-editor="true"]'
            );
            if (ed) return 'modal';
        }
        const eds = document.querySelectorAll(
            'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
        );
        if (eds.length > 0) return 'fullpage';
        const fb = document.querySelectorAll(
            'div[contenteditable="true"][aria-placeholder*="¿Qué estás pensando"]'
        );
        if (fb.length > 0) return 'fullpage';
        return null;
    })()
    """
    r = await js_exec(tab, js)
    return r if r in ("modal", "fullpage") else None


async def _publicacion_fullpage_completada(tab):
    """Full-page: la publicación terminó cuando el editor y el botón Publicar desaparecen."""
    js = """
    (() => {
        const eds = document.querySelectorAll(
            'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
        );
        for (const ed of eds) {
            const r = ed.getBoundingClientRect();
            if (r.width > 0 && r.height > 0) return false;
        }
        const btns = document.querySelectorAll('div[aria-label="Publicar"]');
        for (const b of btns) {
            const r = b.getBoundingClientRect();
            if (r.width > 0 && r.height > 0) return false;
        }
        return true;
    })()
    """
    return bool(await js_exec(tab, js))


async def _current_url_safe(tab):
    try:
        url = getattr(tab, "current_url", None)
        if callable(url):
            url = url()
        if asyncio.iscoroutine(url):
            url = await url
        if url and isinstance(url, str):
            return url
    except Exception:
        pass
    try:
        url = await js_exec(tab, "return window.location.href;")
        if url and isinstance(url, str):
            return url
    except Exception:
        pass
    return "<no disponible>"


# =====================================================================
# PASO 0: ASEGURAR PÁGINA PROFESIONAL
# =====================================================================
async def _abrir_dropdown_perfil(tab):
    js = """
    (() => {
        const candidatos = [
            'div[role="banner"] div[aria-label="Tu perfil"]',
            'div[role="banner"] div[aria-label="Your profile"]',
            'div[role="banner"] div[aria-label="Account"]',
            'div[role="banner"] div[aria-label="Cuenta"]',
            'div[aria-label="Tu perfil"]',
            'div[aria-label="Your profile"]',
            'div[aria-label="Account"]',
            'div[aria-label="Cuenta"]'
        ];
        for (const sel of candidatos) {
            const el = document.querySelector(sel);
            if (el) {
                el.scrollIntoView({behavior: 'instant', block: 'center'});
                el.click();
                return JSON.stringify({ok: true, via: sel});
            }
        }
        const banner = document.querySelector('div[role="banner"]');
        if (banner) {
            const botones = Array.from(banner.querySelectorAll('div[role="button"]'));
            if (botones.length > 0) {
                const ultimo = botones[botones.length - 1];
                ultimo.scrollIntoView({behavior: 'instant', block: 'center'});
                ultimo.click();
                return JSON.stringify({ok: true, via: 'banner:last'});
            }
        }
        return JSON.stringify({ok: false, via: 'none'});
    })()
    """
    return await js_json(tab, js, user_gesture=True)


async def _leer_menu_dropdown(tab, page_name: str):
    """Lee el menú desplegable y decide si ya estamos en la página correcta."""
    import unicodedata
    def _norm(s):
        nfkd = unicodedata.normalize("NFD", s or "")
        return " ".join(
            "".join(c for c in nfkd if unicodedata.category(c) != "Mn").lower().split()
        )

    js = """
    (() => {
        const menu = document.querySelector('div[aria-label="Cambiar de perfil rápidamente"]');
        if (!menu) return JSON.stringify({ok: false, labels: []});
        const botones = menu.querySelectorAll('div[role="button"]');
        const labels = [];
        for (const b of botones) {
            const lbl = (b.getAttribute('aria-label') || '').trim();
            if (lbl) labels.push(lbl);
        }
        return JSON.stringify({ok: true, labels: labels});
    })()
    """
    res = await js_json(tab, js)
    if not res.get("ok"):
        return {"ok": False, "labels": [], "switch_labels": []}

    labels = res.get("labels", [])
    switch_labels = [l for l in labels if _norm(l).startswith("cambiar a ")]

    target = _norm(page_name)
    tiene_pagina = any(target in _norm(l) for l in switch_labels)
    tiene_perfil = any(target not in _norm(l) for l in switch_labels)

    return {
        "ok": True,
        "labels": labels,
        "switch_labels": switch_labels,
        "tiene_pagina": tiene_pagina,
        "tiene_perfil": tiene_perfil,
    }

async def _clic_en_menu(tab, page_name: str) -> str:
    """Clic en 'Cambiar a {page_name}'. Normaliza en Python y clickea por match exacto."""
    import unicodedata
    def _norm(s):
        nfkd = unicodedata.normalize("NFD", s or "")
        return " ".join(
            "".join(c for c in nfkd if unicodedata.category(c) != "Mn").lower().split()
        )

    target = _norm(f"Cambiar a {page_name}")

    js_get = """
    (() => {
        const menu = document.querySelector('div[aria-label="Cambiar de perfil rápidamente"]');
        if (!menu) return JSON.stringify({ok: false, labels: []});
        const botones = menu.querySelectorAll('div[role="button"]');
        const labels = [];
        for (const b of botones) {
            const lbl = (b.getAttribute('aria-label') || '').trim();
            if (lbl) labels.push(lbl);
        }
        return JSON.stringify({ok: true, labels: labels});
    })()
    """
    res = await js_json(tab, js_get)
    if not res.get("ok"):
        return 'NO_DIALOG'

    matched = None
    for lbl in res.get("labels", []):
        if _norm(lbl) == target:
            matched = lbl
            break
    if not matched:
        return 'NOT_FOUND'

    js_click = f"""
    (() => {{
        const target = {json.dumps(matched)};
        const menu = document.querySelector('div[aria-label="Cambiar de perfil rápidamente"]');
        if (!menu) return 'NO_DIALOG';
        const botones = menu.querySelectorAll('div[role="button"]');
        for (const b of botones) {{
            const lbl = (b.getAttribute('aria-label') || '').trim();
            if (lbl === target) {{
                b.scrollIntoView({{behavior: 'instant', block: 'center'}});
                b.click();
                return 'CLICKED';
            }}
        }}
        return 'NOT_FOUND';
    }})()
    """
    return await js_exec(tab, js_click, user_gesture=True)

async def _abrir_ver_todos_perfiles(tab) -> str:
    """Clic en 'Ver todos los perfiles' dentro del dropdown del perfil.

    Returns: 'CLICKED' | 'NOT_FOUND'
    """
    js = """
    (() => {
        const btns = document.querySelectorAll('div[aria-label="Ver todos los perfiles"]');
        for (const btn of btns) {
            const rect = btn.getBoundingClientRect();
            if (rect.width > 0 && rect.height > 0) {
                btn.scrollIntoView({behavior: 'instant', block: 'center'});
                btn.click();
                return 'CLICKED';
            }
        }
        return 'NOT_FOUND';
    })()
    """
    return await js_exec(tab, js, user_gesture=True)


async def _clic_en_modal_perfiles(tab, page_name: str) -> str:
    """Clic en la página {page_name} dentro del modal 'Seleccionar perfil'.

    El modal tiene h2 con texto 'Seleccionar perfil'.
    Cada botón de página tiene aria-label = "{name}, {N} notificaciones[ (, seleccionado actualmente)]".

    Returns:
        'CLICKED' | 'ALREADY_SELECTED' | 'NOT_FOUND' | 'NO_DIALOG'
    """
    import unicodedata

    def _norm(s):
        nfkd = unicodedata.normalize("NFD", s or "")
        return " ".join(
            "".join(c for c in nfkd if unicodedata.category(c) != "Mn").lower().split()
        )

    js_get = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"]');
        let dialog = null;
        for (const d of dialogs) {
            const h2s = d.querySelectorAll('h2 span');
            for (const h of h2s) {
                if ((h.textContent || '').trim() === 'Seleccionar perfil') {
                    dialog = d;
                    break;
                }
            }
            if (dialog) break;
        }
        if (!dialog) return JSON.stringify({ok: false, labels: []});

        const buttons = dialog.querySelectorAll('div[role="button"]');
        const labels = [];
        for (const b of buttons) {
            const lbl = (b.getAttribute('aria-label') || '').trim();
            if (lbl) labels.push(lbl);
        }
        return JSON.stringify({ok: true, labels: labels});
    })()
    """

    res = await js_json(tab, js_get)
    if not res.get("ok"):
        return 'NO_DIALOG'

    target = _norm(page_name)
    matched = None
    matched_already = False
    for lbl in res.get("labels", []):
        name_part = lbl.split(",")[0].strip()
        if _norm(name_part) == target:
            matched = lbl
            matched_already = "seleccionado actualmente" in lbl
            break

    if not matched:
        log_step(f"   ⚠️ '{page_name}' no aparece en el modal.")
        log_step(f"   📋 Labels del modal ({len(res.get('labels', []))}):")
        for lbl in res.get("labels", [])[:15]:
            log_step(f"      · {lbl}")
        return 'NOT_FOUND'

    if matched_already:
        return 'ALREADY_SELECTED'

    js_click = f"""
    (() => {{
        const target = {json.dumps(matched)};
        const dialogs = document.querySelectorAll('div[role="dialog"]');
        let dialog = null;
        for (const d of dialogs) {{
            const h2s = d.querySelectorAll('h2 span');
            for (const h of h2s) {{
                if ((h.textContent || '').trim() === 'Seleccionar perfil') {{
                    dialog = d;
                    break;
                }}
            }}
            if (dialog) break;
        }}
        if (!dialog) return 'NO_DIALOG';

        const buttons = dialog.querySelectorAll('div[role="button"]');
        for (const b of buttons) {{
            const lbl = (b.getAttribute('aria-label') || '').trim();
            if (lbl === target) {{
                b.scrollIntoView({{behavior: 'instant', block: 'center'}});
                b.click();
                return 'CLICKED';
            }}
        }}
        return 'NOT_FOUND';
    }})()
    """
    return await js_exec(tab, js_click, user_gesture=True)


async def _esperar_composer_con_pagina(tab, page_name: str, timeout=30):
    """Espera a que aparezca el composer de la página correcta.

    - Busca en TODOS los aria-placeholder (durante la transición puede haber
      el del feed personal y el de la página al mismo tiempo).
    - Retorna el placeholder cuando coincida con la página objetivo.
    - Sigue esperando si no coincide (nunca retorna prematuramente).
    """
    import unicodedata
    def _norm(s):
        nfkd = unicodedata.normalize("NFD", s or "")
        return " ".join(
            "".join(c for c in nfkd if unicodedata.category(c) != "Mn").lower().split()
        )

    target = _norm(page_name)

    # Retorna la lista de textos del composer (cerrado Y abierto).
    #   - Cerrado (feed): el texto está en un <span>.
    #   - Abierto (modal): el texto está en aria-placeholder.
    js = """
    (() => {
        const out = [];

        // 1) aria-placeholder (composer ABIERTO en modal)
        const phs = document.querySelectorAll('[aria-placeholder]');
        for (const p of phs) {
            const t = p.getAttribute('aria-placeholder') || '';
            if (t.includes('¿Qué estás pensando')) out.push(t);
        }

        // 2) span del feed (composer CERRADO)
        //    En el feed el composer muestra "¿Qué estás pensando, {nombre}?"
        //    dentro de un <span> con line-clamp.
        const spans = document.querySelectorAll('span');
        for (const s of spans) {
            const t = (s.textContent || '').trim();
            if (t.startsWith('¿Qué estás pensando') && t.length < 200) {
                out.push(t);
                break;  // solo el primero
            }
        }

        return JSON.stringify(out);
    })()
    """

    start = time.time()
    ultimo_log = -5
    while time.time() - start < timeout:
        raw = await js_exec(tab, js)
        try:
            phs = json.loads(raw) if isinstance(raw, str) else (raw or [])
        except Exception:
            phs = []

        for ph in phs:
            if target in _norm(ph):
                return ph  # ← el correcto

        elapsed = int(time.time() - start)
        if elapsed - ultimo_log >= 5:
            log_step(f"   ⏳ Esperando composer de '{page_name}'... ({elapsed}s)")
            ultimo_log = elapsed

        await asyncio.sleep(0.5)

    return None

async def asegurar_pagina_profesional(tab, page_name: str):
    log_step(f"PASO 0: Verificando contexto actual (página '{page_name}')...")

    composer_ph = await _esperar_composer_con_pagina(tab, page_name, timeout=15)
    if composer_ph:
        log_step(f"   ✅ Composer ya tiene la página: '{composer_ph}'")
        return
    log_step("   ⚠️ Composer no montado. Abriendo dropdown...")

    # ¿El menú ya está abierto de un intento anterior?
    js_menu_check = "Boolean(document.querySelector('div[aria-label=\"Cambiar de perfil rápidamente\"]'))"
    already_open = await js_exec(tab, js_menu_check)

    if already_open:
        log_step("   ℹ️ El menú de cambio de perfil ya estaba abierto. Reutilizándolo.")
    else:
        res = await _abrir_dropdown_perfil(tab)
        if not res.get("ok"):
            raise RuntimeError(
                f"No se encontró el icono de cuenta. Resultado: {res}. "
                f"URL: {await _current_url_safe(tab)}"
            )
        log_step(f"   ✅ Dropdown abierto vía: {res.get('via')}")

    # Timeout generoso: con conexión mala puede tardar 20-30s.
    dropdown_ok = await wait_for_js(
        tab,
        js_menu_check,
        timeout=30, interval=0.3, label="menú de cambio de perfil"
    )
    if not dropdown_ok:
        # Segundo intento: puede que el primer clic no haya prendido.
        # Cerramos si quedó abierto parcial y volvemos a intentar una vez.
        log_step("   ⚠️ Menú no apareció en 30s. Reintentando apertura...")
        await js_exec(tab, "document.body.click(); return true;")
        await asyncio.sleep(1.0)
        res = await _abrir_dropdown_perfil(tab)
        if not res.get("ok"):
            raise RuntimeError(
                f"No se pudo abrir el dropdown (2º intento). "
                f"URL: {await _current_url_safe(tab)}"
            )
        dropdown_ok = await wait_for_js(
            tab,
            js_menu_check,
            timeout=30, interval=0.3, label="menú de cambio de perfil (2º intento)"
        )
        if not dropdown_ok:
            raise RuntimeError(
                "El menú 'Cambiar de perfil rápidamente' no apareció tras 60s "
                "totales. Facebook puede estar muy lento."
            )

    await human_delay(0.3, 0.5)

    menu = await _leer_menu_dropdown(tab, page_name)
    if not menu.get("ok"):
        raise RuntimeError("No se pudo leer el menú desplegable.")

    labels = menu.get("labels", [])
    switch_labels = menu.get("switch_labels", [])
    tiene_pagina = menu.get("tiene_pagina", False)
    tiene_perfil = menu.get("tiene_perfil", False)

    log_step(f"   📋 Labels: {labels}")
    log_step(f"   📋 Switch labels: {switch_labels}")

    if tiene_pagina:
        target_label = f"Cambiar a {page_name}"
        log_step(f"   🔄 Detectado perfil personal. Clic en '{target_label}'...")
        # _clic_en_menu ya añade el prefijo "Cambiar a " internamente.
        click_res = await _clic_en_menu(tab, page_name)
        if click_res != "CLICKED":
            raise RuntimeError(
                f"No se pudo clicar '{target_label}'. Resultado: {click_res}. "
                f"Labels: {switch_labels}"
            )
        log_step("   ✅ Clic realizado. Esperando cambio...")

        ph2 = await _esperar_composer_con_pagina(tab, page_name, timeout=30)
        if ph2:
            log_step(f"   ✅ Confirmado: en '{page_name}' ('{ph2}')")
            await human_delay(0.3, 0.5)
            return
        raise RuntimeError(
            f"Tras 30s no se confirmó el cambio a '{page_name}'."
        )

    # La página no está en el dropdown inicial → abrir 'Ver todos los perfiles'
    log_step(f"   🔍 '{page_name}' no está en el dropdown inicial.")
    log_step(f"   📋 Abriendo 'Ver todos los perfiles'...")

    res2 = await _abrir_ver_todos_perfiles(tab)
    if res2 != 'CLICKED':
        raise RuntimeError(
            f"No se pudo abrir 'Ver todos los perfiles' (resultado: {res2}). "
            f"Switch labels: {switch_labels}"
        )
    log_step("   ✅ Clic en 'Ver todos los perfiles'.")

    # Esperar al modal 'Seleccionar perfil'
    ok = await wait_for_js(
        tab,
        """(() => {
            const h2s = document.querySelectorAll('h2 span');
            for (const h of h2s) {
                if ((h.textContent || '').trim() === 'Seleccionar perfil') {
                    const rect = h.getBoundingClientRect();
                    if (rect.width > 0 && rect.height > 0) return true;
                }
            }
            return false;
        })()""",
        timeout=15, interval=0.3, label="modal 'Seleccionar perfil'"
    )
    if not ok:
        raise RuntimeError("El modal 'Seleccionar perfil' no apareció tras 15s.")

    await human_delay(0.3, 0.5)

    log_step(f"   🔄 Buscando '{page_name}' en el modal...")
    click_res2 = await _clic_en_modal_perfiles(tab, page_name)

    if click_res2 == 'ALREADY_SELECTED':
        log_step(f"   ✅ '{page_name}' ya estaba seleccionada. Cerrando modal...")
        await js_exec(tab, "document.body.click(); return true;")
        await human_delay(0.5, 1.0)
        return

    if click_res2 != 'CLICKED':
        raise RuntimeError(
            f"No se pudo clicar '{page_name}' en el modal. "
            f"Resultado: {click_res2}."
        )

    log_step("   ✅ Clic realizado. Esperando cambio...")

    ph2 = await _esperar_composer_con_pagina(tab, page_name, timeout=30)
    if ph2:
        log_step(f"   ✅ Confirmado: en '{page_name}' ('{ph2}')")
        await human_delay(0.3, 0.5)
        return
    raise RuntimeError(
        f"Tras 30s no se confirmó el cambio a '{page_name}'."
    )


# =====================================================================
# PASO 1: ABRIR EL COMPOSER
# =====================================================================
async def abrir_composer(tab):
    log_step("PASO 1: Abriendo composer...")

    # Si el editor ya está montado (full-page), NO clickear:
    # clickear sobre un composer ya abierto lo colapsa y rompe el flujo.
    ya_abierto = await js_exec(tab, """
    (() => {
        const eds = document.querySelectorAll(
            'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
        );
        for (const ed of eds) {
            const r = ed.getBoundingClientRect();
            if (r.width > 0 && r.height > 0) return true;
        }
        const modal = document.querySelector('div[role="dialog"][aria-modal="true"]');
        if (modal) {
            const ed = modal.querySelector('div[contenteditable="true"][data-lexical-editor="true"]');
            if (ed) {
                const r = ed.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) return true;
            }
        }
        return false;
    })()
    """)
    if ya_abierto:
        log_step("   ✅ Editor ya estaba montado. Se omite el click.")
        return

    js = """
    (() => {
        const PREFIX = '¿Qué estás pensando';

        // Prioridad 1: elemento con aria-label del placeholder.
        // En el feed de Facebook el botón real tiene este aria-label,
        // no solo el span interno.
        const byAria = document.querySelectorAll(
            '[role="button"][aria-label^="' + PREFIX + '"]'
        );
        for (const el of byAria) {
            const r = el.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            el.scrollIntoView({behavior: 'instant', block: 'center'});
            el.click();
            return 'CLICKED_ARIA';
        }

        // Prioridad 2: span con el texto -> subir al button más cercano.
        // Evita wrappers gigantes que contienen el texto en lo profundo.
        const spans = document.querySelectorAll('span');
        for (const sp of spans) {
            const t = (sp.textContent || '').trim();
            if (!t.startsWith(PREFIX)) continue;
            if (t.length > 200) continue;   // el span real es corto
            const btn = sp.closest('[role="button"]');
            if (!btn) continue;
            const r = btn.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            btn.scrollIntoView({behavior: 'instant', block: 'center'});
            btn.click();
            return 'CLICKED_SPAN_BUTTON';
        }

        // Prioridad 3: regón "Crear una publicación".
        const region = document.querySelector('[aria-label="Crear una publicación"]');
        if (region) {
            const inner = region.querySelectorAll('div[role="button"]');
            for (const b of inner) {
                const aria = (b.getAttribute('aria-label') || '').toLowerCase();
                if (aria === 'video en vivo' || aria === 'foto/video' || aria === 'reel') continue;
                b.click();
                return 'CLICKED_REGION';
            }
        }
        return 'NOT_FOUND';
    })()
    """
    result = await js_exec(tab, js, user_gesture=True)
    if result not in (
        "CLICKED_ARIA",
        "CLICKED_SPAN_BUTTON",
        "CLICKED_PLACEHOLDER",   # compat hacia atrás
        "CLICKED_REGION",
    ):
        raise RuntimeError(
            f"No se pudo abrir el composer (resultado: {result}). "
            f"URL: {await _current_url_safe(tab)}"
        )
    log_step(f"   ✅ Composer abierto ({result}).")

    # Primer check corto: 5s
    ok = await wait_for_js(
        tab,
        "Boolean(document.querySelector('div[contenteditable=\"true\"][data-lexical-editor=\"true\"]'))",
        timeout=5, interval=0.3, label="editor del composer"
    )

    if not ok:
        # El click no abrió el composer. Plan B: click en coordenadas
        # del span con el placeholder, sin user_gesture en el wrapper.
        log_step("   ⚠️ Editor no apareció. Reintentando click por coordenadas...")
        coord_result = await js_exec(tab, """
        (() => {
            const PREFIX = '¿Qué estás pensando';
            const spans = document.querySelectorAll('span');
            for (const sp of spans) {
                const t = (sp.textContent || '').trim();
                if (!t.startsWith(PREFIX)) continue;
                if (t.length > 200) continue;
                const r = sp.getBoundingClientRect();
                if (r.width <= 0 || r.height <= 0) continue;
                // Devolver coordenadas para click real
                return JSON.stringify({x: r.left + r.width/2, y: r.top + r.height/2});
            }
            return null;
        })()
        """, user_gesture=True)

        import json as _json
        coords = None
        if isinstance(coord_result, str):
            try:
                coords = _json.loads(coord_result)
            except Exception:
                coords = None

        if coords and coords.get("x") and coords.get("y"):
            log_step(f"   🖱️ Click en ({int(coords['x'])},{int(coords['y'])})...")
            try:
                await tab.mouse.click(int(coords["x"]), int(coords["y"]))
            except Exception as e:
                log_step(f"   ⚠️ mouse.click falló: {e}")
            await asyncio.sleep(0.8)

        # Segundo check: 25s (combinado con el anterior = 30s)
        ok = await wait_for_js(
            tab,
            "Boolean(document.querySelector('div[contenteditable=\"true\"][data-lexical-editor=\"true\"]'))",
            timeout=25, interval=0.3, label="editor del composer (2º intento)"
        )

    if not ok:
        raise RuntimeError("El editor del composer no apareció tras 30s.")
    await human_delay(0.3, 0.5)


# =====================================================================
# PASO 2: ESCRIBIR TEXTO
# =====================================================================
async def cerrar_modal_reels(tab):
    """Cierra el modal '¡Listo! Comparte tus fotos...' que Facebook muestra
    tras publicar. Pulsa 'Tal vez más tarde' o la X.

    Returns: 'CLICKED:Later' | 'CLICKED:Cerrar' | None
    """
    js = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"][aria-modal="true"]');
        for (const d of dialogs) {
            const h2s = d.querySelectorAll('h2 span');
            let esReels = false;
            for (const h of h2s) {
                const t = (h.textContent || '').trim();
                if (t.includes('una forma nueva') || t.includes('Comparte tus fotos')) {
                    esReels = true;
                    break;
                }
            }
            if (!esReels) continue;

            // 1) "Tal vez más tarde" por aria-label
            const byAria = d.querySelectorAll('[aria-label="Tal vez más tarde"]');
            for (const b of byAria) {
                const r = b.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    b.scrollIntoView({behavior: 'instant', block: 'center'});
                    b.click();
                    return 'CLICKED:Later';
                }
            }
            // 2) Fallback por texto
            const btns = d.querySelectorAll('div[role="button"]');
            for (const b of btns) {
                if ((b.textContent || '').trim() === 'Tal vez más tarde') {
                    const r = b.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) {
                        b.click();
                        return 'CLICKED:Later:text';
                    }
                }
            }
            // 3) Último recurso: X de cerrar
            const x = d.querySelector('[aria-label="Cerrar"]');
            if (x) {
                const r = x.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    x.click();
                    return 'CLICKED:Cerrar';
                }
            }
        }
        return null;
    })()
    """
    result = await js_exec(tab, js, user_gesture=True)
    if result:
        log_step(f"   🔔 Modal de reels cerrado: {result}")
        await human_delay(0.5, 1.0)
    return result


async def cerrar_modal_desconocido(tab):
    """Pulsa el botón INFERIOR-IZQUIERDO de cualquier modal desconocido.

    Excluye:
      - El composer (tiene contenteditable)
      - El modal 'Compartir en grupos'
      - El modal 'Configuración de la publicación'

    Estrategia: elegir el botón visible más ABAJO y, entre empates, el más
    a la IZQUIERDA. Ignora la X de la esquina superior derecha.

    Returns: 'CLICKED:<texto>' | None
    """
    js = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"][aria-modal="true"]');
        for (const d of dialogs) {
            const h2s = d.querySelectorAll('h2 span');
            let title = '';
            for (const h of h2s) { title = (h.textContent || '').trim(); break; }

            // Ignorar modales conocidos
            if (d.querySelector('div[contenteditable="true"][data-lexical-editor="true"]')) continue;
            if (title === 'Compartir en grupos') continue;
            if (title === 'Configuración de la publicación') continue;

            const dr = d.getBoundingClientRect();
            const candidates = [];
            const btns = d.querySelectorAll('div[role="button"]');
            for (const b of btns) {
                const r = b.getBoundingClientRect();
                if (r.width < 20 || r.height < 15) continue;
                if (r.width > 400) continue;
                if (r.top < dr.top || r.bottom > dr.bottom + 4) continue;
                if (r.left < dr.left || r.right > dr.right + 4) continue;
                const aria = b.getAttribute('aria-label') || '';
                // Ignorar la X (esquina superior derecha)
                if (aria === 'Cerrar' && r.top < dr.top + 80) continue;
                candidates.push({btn: b, rect: r, aria: aria});
            }
            if (candidates.length === 0) continue;

            // Ordenar: Y descendente (abajo primero), luego X ascendente (izq primero)
            candidates.sort((a, b) => {
                if (Math.abs(a.rect.top - b.rect.top) > 20) return b.rect.top - a.rect.top;
                return a.rect.left - b.rect.left;
            });

            const pick = candidates[0];
            pick.btn.scrollIntoView({behavior: 'instant', block: 'center'});
            pick.btn.click();
            const label = (pick.aria || pick.btn.textContent || '').trim().slice(0, 40);
            return 'CLICKED:' + label;
        }
        return null;
    })()
    """
    result = await js_exec(tab, js, user_gesture=True)
    if result:
        log_step(f"   🔔 Modal desconocido cerrado: {result}")
        await human_delay(0.5, 1.0)
    return result


async def escribir_texto(tab, texto: str):
    """
    Escribe el texto en el editor del composer (modal o full-page).
    Mantiene el fix de contaminación y el rango 85%-120%.
    """
    log_step(f"PASO 2a: Escribiendo texto ({len(texto)} chars)...")

    # 1) Enfocar el editor (modal primero, luego full-page)
    js_focus = """
    (() => {
        let ed = null;
        const modal = document.querySelector('div[role="dialog"][aria-modal="true"]');
        if (modal) {
            ed = modal.querySelector(
                'div[contenteditable="true"][data-lexical-editor="true"]'
            );
        }
        if (!ed) {
            const eds = document.querySelectorAll(
                'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
            );
            if (eds.length > 0) ed = eds[0];
        }
        if (!ed) {
            const eds2 = document.querySelectorAll(
                'div[contenteditable="true"][aria-placeholder*="¿Qué estás pensando"]'
            );
            if (eds2.length > 0) ed = eds2[0];
        }
        if (!ed) return 'NO_EDITOR';
        ed.scrollIntoView({behavior: 'instant', block: 'center'});
        ed.focus();
        return 'FOCUSED';
    })()
    """
    r = await js_exec(tab, js_focus)
    if r != "FOCUSED":
        raise RuntimeError(f"No se pudo enfocar el editor del composer ({r}).")
    await human_delay(0.4, 0.7)

    # Vaciar editor si quedó texto previo (contaminación)
    js_clear = """
    (() => {
        let ed = null;
        const modal = document.querySelector('div[role="dialog"][aria-modal="true"]');
        if (modal) {
            ed = modal.querySelector(
                'div[contenteditable="true"][data-lexical-editor="true"]'
            );
        }
        if (!ed) {
            const eds = document.querySelectorAll(
                'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
            );
            if (eds.length > 0) ed = eds[0];
        }
        if (!ed) return 'NO_EDITOR';
        const txt = (ed.textContent || '').trim();
        if (txt.length === 0) return 'EMPTY';
        ed.focus();
        document.execCommand('selectAll', false, null);
        document.execCommand('delete', false, null);
        return 'CLEARED:' + txt.length;
    })()
    """
    r2 = await js_exec(tab, js_clear)
    if isinstance(r2, str) and r2.startswith("CLEARED:"):
        # execCommand no funciona bien en editores Lexical (Facebook).
        # Lo anterior seleccionó el texto, pero NO lo borró del modelo interno.
        # Enviar Delete/Backspace real por teclado.
        prev_len = r2.split(":")[1]
        log_step(f"   ⚠️ Editor tenía texto previo ({prev_len} chars). Borrando con teclado...")
        try:
            await tab.keyboard.press("Delete")
            await asyncio.sleep(0.15)
            await tab.keyboard.press("Backspace")
            await asyncio.sleep(0.3)
        except Exception:
            pass
        # Verificación: ¿realmente quedó vacío?
        check_clean = await js_exec(tab, """
        (() => {
            let ed = null;
            const modal = document.querySelector('div[role="dialog"][aria-modal="true"]');
            if (modal) {
                ed = modal.querySelector(
                    'div[contenteditable="true"][data-lexical-editor="true"]'
                );
            }
            if (!ed) {
                const eds = document.querySelectorAll(
                    'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
                );
                if (eds.length > 0) ed = eds[0];
            }
            if (!ed) return -1;
            return (ed.textContent || '').trim().length;
        })()
        """)
        try:
            remaining = int(check_clean) if check_clean is not None else -1
        except Exception:
            remaining = -1
        if remaining > 5:
            log_step(f"   ⚠️ Editor aún tiene {remaining} chars. Segundo intento...")
            # Segundo intento con Ctrl+A + Delete
            try:
                await tab.keyboard.press("Control+a")
                await asyncio.sleep(0.15)
                await tab.keyboard.press("Delete")
                await asyncio.sleep(0.3)
            except Exception:
                pass
            log_step(f"   ✓ Editor limpiado (segundo intento).")
        else:
            log_step(f"   ✓ Editor vacío ({remaining} chars).")
    await human_delay(0.2, 0.4)

    # 2) Escribir
    await tab.keyboard.type_text(texto, humanize=False)

    # 3) Polling con rango 85%-120%
    check = """
    (() => {
        let ed = null;
        const modal = document.querySelector('div[role="dialog"][aria-modal="true"]');
        if (modal) {
            ed = modal.querySelector(
                'div[contenteditable="true"][data-lexical-editor="true"]'
            );
        }
        if (!ed) {
            const eds = document.querySelectorAll(
                'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
            );
            if (eds.length > 0) ed = eds[0];
        }
        if (!ed) return 0;
        return (ed.textContent || '').trim().length;
    })()
    """
    min_len = max(1, int(len(texto) * 0.85))
    max_len = int(len(texto) * 1.20)
    start = time.time()
    n = 0
    while time.time() - start < 10:
        val = await js_exec(tab, check)
        try:
            n = int(val) if val is not None else 0
        except Exception:
            n = 0
        if n > max_len:
            raise RuntimeError(
                f"Editor contaminado: {n} chars vs esperado ~{len(texto)}. "
                f"Probable texto de anuncio anterior."
            )
        if n >= min_len:
            break
        await asyncio.sleep(0.1)
    if n == 0:
        raise RuntimeError("El editor del composer quedó vacío tras escribir.")
    log_step(f"   ✅ Texto escrito ({n} chars).")


async def subir_imagenes(tab, rutas_imagenes, timeout=90):
    """
    Sube las imágenes al file input del composer (modal o full-page).
    Mantiene el comportamiento de esperar a que el input se vacíe + 2s buffer.
    """
    rutas = [p for p in rutas_imagenes if os.path.isfile(p)]
    if not rutas:
        log_step("PASO 2b: Sin imágenes para subir.")
        return
    rutas = rutas[:10]

    log_step(f"PASO 2b: Subiendo {len(rutas)} imagen(es)...")

    js_locate = """
    (() => {
        document.querySelectorAll('[data-pydoll-file]').forEach(
            e => e.removeAttribute('data-pydoll-file')
        );
        const total_dom = document.querySelectorAll('input[type="file"]').length;

        // Prioridad 1: input dentro del modal (layout clásico)
        const modal = document.querySelector('div[role="dialog"][aria-modal="true"]');
        if (modal) {
            const inputs = modal.querySelectorAll('input[type="file"][accept*="image"]');
            if (inputs.length > 0) {
                inputs[0].setAttribute('data-pydoll-file', '1');
                return JSON.stringify({
                    ok: true, via: 'modal',
                    count_in_modal: inputs.length,
                    count_total_dom: total_dom
                });
            }
        }

        // Prioridad 2: input en un ancestro del editor (full-page)
        const ed = document.querySelector(
            'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
        );
        if (ed) {
            let node = ed;
            for (let i = 0; i < 14 && node; i++) {
                if (node.querySelectorAll) {
                    const inner = node.querySelectorAll('input[type="file"][accept*="image"]');
                    if (inner.length > 0) {
                        inner[0].setAttribute('data-pydoll-file', '1');
                        return JSON.stringify({
                            ok: true, via: 'fullpage-ancestor',
                            count_in_modal: 0,
                            count_total_dom: total_dom
                        });
                    }
                }
                node = node.parentElement;
            }
        }

        // Prioridad 3: primer input visible en el DOM
        const allInputs = document.querySelectorAll('input[type="file"][accept*="image"]');
        for (const inp of allInputs) {
            const r = inp.getBoundingClientRect();
            if (r.width > 0 || r.height > 0) {
                inp.setAttribute('data-pydoll-file', '1');
                return JSON.stringify({
                    ok: true, via: 'fullpage-first-visible',
                    count_in_modal: 0,
                    count_total_dom: total_dom
                });
            }
        }
        if (allInputs.length > 0) {
            allInputs[0].setAttribute('data-pydoll-file', '1');
            return JSON.stringify({
                ok: true, via: 'fullpage-first-dom',
                count_in_modal: 0,
                count_total_dom: total_dom
            });
        }
        return JSON.stringify({ok: false, reason: 'NO_INPUT'});
    })()
    """
    import json as _json
    raw = await js_exec(tab, js_locate)
    try:
        info = _json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        info = {"ok": False, "reason": "PARSE_ERROR", "raw": str(raw)}

    if not info.get("ok"):
        raise RuntimeError(f"No se encontró input file: {info}")

    log_step(
        f"   Input file vía {info.get('via', '?')}: "
        f"{info.get('count_in_modal', '-')} en modal / "
        f"{info.get('count_total_dom', '-')} en DOM total."
    )

    async with tab.expect_file_chooser(rutas):
        click = await js_exec(tab, """
        (() => {
            const inp = document.querySelector('input[data-pydoll-file="1"]');
            if (!inp) return 'NOT_FOUND';
            inp.click();
            return 'CLICKED';
        })()
        """, user_gesture=True)
        if click != 'CLICKED':
            raise RuntimeError(f"No se pudo clickear el input marcado: {click}")

    # Esperar a que el input se vacíe + 2s buffer (comportamiento previo)
    js_input_done = """
    (() => {
        const inp = document.querySelector('input[data-pydoll-file="1"]');
        if (!inp) return true;
        return !inp.files || inp.files.length === 0;
    })()
    """
    start = time.time()
    cleared = False
    while time.time() - start < 10:
        try:
            if await js_exec(tab, js_input_done):
                cleared = True
                break
        except Exception:
            pass
        await asyncio.sleep(0.2)
    log_step(f"   ✅ Input {'vaciado' if cleared else 'no confirmado'}; buffer 2s.")
    await asyncio.sleep(2.0)


# =====================================================================
# PASO 3: SIGUIENTE
# =====================================================================
async def click_siguiente(tab):
    log_step("PASO 3: Clic en 'Siguiente'...")

    # 1. Esperar a que el botón exista Y esté habilitado (no gris)
    start = time.time()
    is_fullpage = False
    res = None

    while time.time() - start < 15:
        res = await js_exec(tab, """
        (() => {
            const btn = document.querySelector('div[aria-label="Siguiente"]');
            if (!btn) return 'NOT_FOUND';
            const r = btn.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) return 'NOT_VISIBLE';
            if (btn.getAttribute('aria-disabled') === 'true') return 'DISABLED';
            return 'READY';
        })()
        """)

        if res == 'READY':
            break
        if res == 'NOT_FOUND' and time.time() - start > 5:
            # Si lleva 5s sin aparecer, asumimos que es full-page (no hay botón Siguiente)
            is_fullpage = True
            break

        await asyncio.sleep(0.5)

    if is_fullpage or res == 'NOT_FOUND':
        log_step("   ⏭️  Layout full-page: sin 'Siguiente'. Se omite este paso.")
        return

    if res != 'READY':
        raise RuntimeError(f"El botón 'Siguiente' no se habilitó a tiempo (estado: {res}).")

    # 2. Hacer clic en el botón ya habilitado
    js_click = """
    (() => {
        const btn = document.querySelector('div[aria-label="Siguiente"]');
        if (btn) {
            btn.scrollIntoView({behavior: 'instant', block: 'center'});
            btn.click();
            return 'CLICKED';
        }
        return 'NOT_FOUND';
    })()
    """
    if await js_exec(tab, js_click, user_gesture=True) != "CLICKED":
        raise RuntimeError("No se pudo hacer clic en 'Siguiente'.")

    # 3. Esperar a que cargue la siguiente pantalla (Compartir en grupos)
    log_step("   ⏳ Esperando a que la modal de configuración esté lista...")
    start = time.time()
    while time.time() - start < 30:
        check = await js_exec(tab, """
        (() => {
            const buttons = document.querySelectorAll('div[role="button"]');
            for (const b of buttons) {
                const spans = b.querySelectorAll('span');
                for (const s of spans) {
                    if ((s.textContent||'').trim() === 'Compartir en grupos') {
                        const rect = b.getBoundingClientRect();
                        if (rect.width > 0 && rect.height > 0) return true;
                    }
                }
            }
            return false;
        })()
        """)
        if check:
            log_step("   ✅ Botón 'Compartir en grupos' visible.")
            return
        await asyncio.sleep(0.2)

    raise RuntimeError(
        "Tras 30s el botón 'Compartir en grupos' no se hizo visible. "
        "La modal de configuración no cargó correctamente."
    )


async def click_compartir_en_grupos(tab, timeout=15):
    """
    Intenta abrir la modal de grupos. Si el botón no existe o no carga,
    devuelve False para que el flujo continúe directo a Publicar.
    """
    log_step("PASO 4: Clic en 'Compartir en grupos'...")

    js_click = """
    (() => {
        const buttons = document.querySelectorAll('div[role="button"]');
        for (const b of buttons) {
            const spans = b.querySelectorAll('span');
            for (const s of spans) {
                if ((s.textContent||'').trim() === 'Compartir en grupos') {
                    const r = b.getBoundingClientRect();
                    if (r.width <= 0 || r.height <= 0) continue;
                    b.scrollIntoView({behavior: 'instant', block: 'center'});
                    b.click();
                    return 'CLICKED';
                }
            }
        }
        return 'NOT_FOUND';
    })()
    """

    js_modal_ready = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"]');
        for (const d of dialogs) {
            const aria = d.getAttribute('aria-label') || '';
            if (aria === 'Compartir en grupos') return true;
            const h2s = d.querySelectorAll('h2 span');
            for (const h of h2s) {
                if ((h.textContent||'').trim() === 'Compartir en grupos') return true;
            }
        }
        return false;
    })()
    """

    start = time.time()
    intento = 0
    while time.time() - start < timeout:
        intento += 1

        if await js_exec(tab, js_modal_ready):
            log_step(f"   ✅ Modal de grupos abierta (intento {intento}).")
            await human_delay(0.3, 0.5)
            return True

        result = await js_exec(tab, js_click, user_gesture=True)
        if result != "CLICKED" and intento == 1:
            log_step("   ⚠️ Botón no visible aún...")

        wait_until = time.time() + 2
        while time.time() < wait_until:
            if await js_exec(tab, js_modal_ready):
                log_step(f"   ✅ Modal de grupos abierta (intento {intento}).")
                await human_delay(0.3, 0.5)
                return True
            await asyncio.sleep(0.5)

    log_step("   ℹ️ No se abrió la modal de grupos. Omitiendo paso...")
    return False


GET_GROUPS_JS = r"""
(() => {
    const NON_GROUP = new Set([
        "Promocionar publicación","Compartir en historia","Compartir en grupos",
        "Seleccionar grupos","Destinatarios de la publicación",
        "Opciones de programación","Agregar botón","Ahora no","Guardar",
        "Publicar","Siguiente","Atrás","Volver"
    ]);

    const dialogs = document.querySelectorAll('div[role="dialog"]');
    let dialog = null;
    for (const d of dialogs) {
        const aria = d.getAttribute('aria-label') || '';
        if (aria === 'Compartir en grupos') { dialog = d; break; }
        const h2s = d.querySelectorAll('h2 span');
        for (const h of h2s) {
            if ((h.textContent||'').trim() === 'Compartir en grupos') { dialog = d; break; }
        }
        if (dialog) break;
    }
    if (!dialog) return JSON.stringify({ok: false, groups: []});

    const groups = [];
    const checkboxes = dialog.querySelectorAll('input[type="checkbox"]:not([role="switch"])');
    const nameCount = {};
    let domIndex = 0;

    for (const cb of checkboxes) {
        const btn = cb.closest('div[role="button"]');
        if (!btn) continue;
        if (btn.getAttribute('role') === 'switch') continue;

        let name = '';
        const spans = btn.querySelectorAll('span');
        for (const s of spans) {
            const t = (s.textContent || '').trim();
            if (t.length < 3) continue;
            if (t.toLowerCase().includes('última visita')) continue;
            if (/^[\s﻿]+$/.test(t)) continue;
            if (NON_GROUP.has(t)) continue;
            name = t;
            break;
        }
        if (!name) { domIndex++; continue; }
        if (NON_GROUP.has(name)) { domIndex++; continue; }

        nameCount[name] = (nameCount[name] || 0) + 1;
        const occurrence = nameCount[name];

        const checked = cb.checked === true || cb.getAttribute('aria-checked') === 'true';
        const disabled = cb.getAttribute('aria-disabled') === 'true' ||
                         cb.disabled ||
                         btn.getAttribute('aria-disabled') === 'true';

        const rect = btn.getBoundingClientRect();
        const in_view = rect.top >= 0 && rect.bottom <= (window.innerHeight || document.documentElement.clientHeight);

        groups.push({
            dom_index: domIndex, name, occurrence,
            checked, disabled, in_view, top: rect.top
        });
        domIndex++;
    }

    let at_bottom = false;
    if (groups.length > 0) {
        const last = groups[groups.length - 1];
        at_bottom = last.in_view;
    }
    return JSON.stringify({ok: true, groups, at_bottom});
})()
"""


async def get_groups_state(tab):
    res = await js_json(tab, GET_GROUPS_JS)
    return res if res.get("ok") else {"ok": False, "groups": [], "at_bottom": True}


async def click_group_by_occurrence(tab, name: str, occurrence: int) -> str:
    js = f"""
    (() => {{
        const target_name = {json.dumps(name)};
        const target_occ  = {json.dumps(occurrence)};
        const NON_GROUP = new Set([
            "Promocionar publicación","Compartir en historia","Compartir en grupos",
            "Seleccionar grupos","Destinatarios de la publicación",
            "Opciones de programación","Agregar botón","Ahora no","Guardar",
            "Publicar","Siguiente","Atrás","Volver"
        ]);

        const dialogs = document.querySelectorAll('div[role="dialog"]');
        let dialog = null;
        for (const d of dialogs) {{
            const aria = d.getAttribute('aria-label') || '';
            if (aria === 'Compartir en grupos') {{ dialog = d; break; }}
            const h2s = d.querySelectorAll('h2 span');
            for (const h of h2s) {{
                if ((h.textContent||'').trim() === 'Compartir en grupos') {{ dialog = d; break; }}
            }}
            if (dialog) break;
        }}
        if (!dialog) return 'NO_DIALOG';

        const checkboxes = dialog.querySelectorAll('input[type="checkbox"]:not([role="switch"])');
        const nameCount = {{}};
        for (const cb of checkboxes) {{
            const btn = cb.closest('div[role="button"]');
            if (!btn) continue;
            if (btn.getAttribute('role') === 'switch') continue;
            let name = '';
            const spans = btn.querySelectorAll('span');
            for (const s of spans) {{
                const t = (s.textContent || '').trim();
                if (t.length < 3) continue;
                if (t.toLowerCase().includes('última visita')) continue;
                if (NON_GROUP.has(t)) continue;
                name = t;
                break;
            }}
            if (!name) continue;
            if (NON_GROUP.has(name)) continue;

            nameCount[name] = (nameCount[name] || 0) + 1;
            if (name !== target_name) continue;
            if (nameCount[name] !== target_occ) continue;

            if (btn.getAttribute('aria-disabled') === 'true' ||
                cb.getAttribute('aria-disabled') === 'true') return 'DISABLED';
            if (cb.checked === true || cb.getAttribute('aria-checked') === 'true') return 'ALREADY_CHECKED';

            btn.scrollIntoView({{behavior: 'instant', block: 'center'}});
            btn.click();
            return 'CLICKED';
        }}
        return 'NOT_FOUND';
    }})()
    """
    return await js_exec(tab, js)


async def scroll_groups(tab, direction: str = "down", amount: int = 600):
    js = f"""
    (() => {{
        const dialogs = document.querySelectorAll('div[role="dialog"]');
        let dialog = null;
        for (const d of dialogs) {{
            const aria = d.getAttribute('aria-label') || '';
            if (aria === 'Compartir en grupos') {{ dialog = d; break; }}
        }}
        if (!dialog) return 'NO_DIALOG';
        const candidates = dialog.querySelectorAll('div');
        let best = null;
        for (const c of candidates) {{
            if (c.scrollHeight > c.clientHeight + 50) {{ best = c; break; }}
        }}
        if (!best) return 'NO_SCROLLER';
        best.scrollBy({{ top: {amount if direction == 'down' else -amount}, behavior: 'instant' }});
        return 'SCROLLED';
    }})()
    """
    return await js_exec(tab, js)


# =====================================================================
# PASO 5: SELECCIÓN DE GRUPOS (con exclusión por homónimos ya publicados)
# =====================================================================
async def seleccionar_grupos(tab, excluded: set, max_count=9):
    """
    Selecciona hasta max_count grupos NO presentes en `excluded`.
    excluded = set de tuplas (name, occurrence).
    Devuelve (seleccionados, motivo_fin) donde motivo_fin ∈ {"max_alcanzado","agotado"}.
    """
    log_step(
        f"PASO 5: Seleccionando hasta {max_count} grupos "
        f"(excluyendo {len(excluded)} ya publicados)..."
    )

    seleccionados = []
    ya_seleccionados = set()
    scroll_attempts = 0

    for _ in range(120):
        if len(seleccionados) >= max_count:
            log_step(f"   ✅ Lote completo: {len(seleccionados)} grupos.")
            return seleccionados, "max_alcanzado"

        state = await get_groups_state(tab)
        if not state.get("ok"):
            raise RuntimeError("No se pudo leer la modal de grupos.")
        groups = state.get("groups", [])
        at_bottom = state.get("at_bottom", False)

        candidato = None
        for g in groups:
            if g["checked"] or g["disabled"]:
                continue
            key = (g["name"], g["occurrence"])
            if key in excluded or key in ya_seleccionados:
                continue
            candidato = g
            break

        if candidato is None:
            # Detección instantánea: Facebook ya dice "No se encontraron grupos"
            sin_grupos = await js_exec(tab, """
            (() => {
                const dialogs = document.querySelectorAll('div[role="dialog"]');
                for (const d of dialogs) {
                    const h2s = d.querySelectorAll('h2 span');
                    for (const h of h2s) {
                        const t = (h.textContent||'').trim();
                        if (t === 'No se encontraron grupos') return true;
                    }
                }
                return false;
            })()
            """)
            if sin_grupos:
                log_step("   ℹ️ Facebook: 'No se encontraron grupos'. Fin.")
                return seleccionados, "agotado"

            if at_bottom:
                log_step(
                    f"   ✅ No hay más grupos disponibles. "
                    f"Seleccionados en este lote: {len(seleccionados)}."
                )
                return seleccionados, "agotado"
            await scroll_groups(tab, "down", 600)
            await asyncio.sleep(0.35)
            scroll_attempts += 1
            if scroll_attempts > 25:
                # 25 scrolls (~9s) sin encontrar candidatos nuevos.
                # Causas legítimas:
                #   - La página no tiene grupos accesibles
                #   - El anuncio ya se publicó en todos los disponibles
                #   - Solo queda el checkbox de la Página (ya checked)
                # En todos: no hay más nada que seleccionar.
                log_step(
                    "   ℹ️ Sin candidatos tras 25 scrolls. "
                    "Se considera agotado."
                )
                return seleccionados, "agotado"
            continue

        scroll_attempts = 0
        res = await click_group_by_occurrence(
            tab, candidato["name"], candidato["occurrence"]
        )

        if res == "CLICKED":
            seleccionados.append((candidato["name"], candidato["occurrence"]))
            ya_seleccionados.add((candidato["name"], candidato["occurrence"]))
            log_step(
                f"   ✓ ({len(seleccionados)}/{max_count}) {candidato['name']} "
                f"occ#{candidato['occurrence']}"
            )
            await asyncio.sleep(0.35)
        elif res == "ALREADY_CHECKED":
            ya_seleccionados.add((candidato["name"], candidato["occurrence"]))
            await asyncio.sleep(0.15)
        elif res == "DISABLED":
            log_step(f"   ⚠️ {candidato['name']} deshabilitado.")
            ya_seleccionados.add((candidato["name"], candidato["occurrence"]))
            await asyncio.sleep(0.15)
        else:
            await asyncio.sleep(0.5)

    return seleccionados, "agotado"


# =====================================================================
# PASO 6: OK
# =====================================================================
async def click_ok(tab):
    log_step("PASO 6: Confirmar selección de grupos...")
    
    js = """
    (() => {
        // 1. Buscar por aria-label (OK o Listo)
        const labels = ['OK', 'Listo'];
        for (const label of labels) {
            const btn = document.querySelector(`div[aria-label="${label}"]`);
            if (btn) {
                const r = btn.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    btn.scrollIntoView({behavior: 'instant', block: 'center'});
                    btn.click();
                    return 'CLICKED_ARIA_' + label;
                }
            }
        }
        
        // 2. Buscar por texto exacto en los botones
        const buttons = document.querySelectorAll('div[role="button"]');
        for (const b of buttons) {
            const text = (b.textContent || '').trim();
            if (text === 'OK' || text === 'Listo') {
                const r = b.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    b.scrollIntoView({behavior: 'instant', block: 'center'});
                    b.click();
                    return 'CLICKED_TEXT';
                }
            }
        }
        return 'NOT_FOUND';
    })()
    """
    
    r = await js_exec(tab, js, user_gesture=True)
    if r != 'NOT_FOUND':
        log_step(f"   ✅ Botón pulsado ({r}).")
        await human_delay(0.4, 0.6)
        return True
    else:
        log_step("   ⚠️ No se encontró 'OK' ni 'Listo'. (Se intentará publicar igual).")
        return False


async def _modal_configuracion_visible(tab) -> bool:
    js = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"][aria-label="Configuración de la publicación"]');
        for (const d of dialogs) {
            const rect = d.getBoundingClientRect();
            if (rect.width > 0 && rect.height > 0) return true;
        }
        const h2s = document.querySelectorAll('h2 span');
        for (const h of h2s) {
            if ((h.textContent||'').trim() === 'Configuración de la publicación') {
                const rect = h.getBoundingClientRect();
                if (rect.width > 0 && rect.height > 0) return true;
            }
        }
        return false;
    })()
    """
    return bool(await js_exec(tab, js))


async def cerrar_popups_publicacion(tab):
    """
    Gestiona los pop-ups post-clic de Publicar:
      1. '¿Organizas un evento?' → clic en 'Realizar publicación original'
      2. 'Permite que te contacten' (WhatsApp) → clic en 'Ahora no'
      3. 'Chatea directamente con los clientes' → clic en 'Ahora no'
    """
    js = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"]');
        
        // 1. ¿Organizas un evento?
        for (const d of dialogs) {
            const txt = (d.textContent || '');
            if (txt.includes('¿Organizas un evento?') || txt.includes('Difúndelo entre más personas')) {
                const btn = d.querySelector('div[aria-label="Realizar publicación original"]');
                if (btn) {
                    btn.scrollIntoView({behavior: 'instant', block: 'center'});
                    btn.click();
                    return 'evento:RealizarPublicacionOriginal';
                }
                const btn2 = d.querySelector('div[aria-label="Continuar"]');
                if (btn2) {
                    btn2.scrollIntoView({behavior: 'instant', block: 'center'});
                    btn2.click();
                    return 'evento:Continuar';
                }
            }
        }

        // 2. WhatsApp (Permite que te contacten)
        for (const d of dialogs) {
            const txt = (d.textContent || '');
            if (txt.includes('Permite que te contacten') || txt.includes('Agregar botón de WhatsApp')) {
                let btn = d.querySelector('div[aria-label="Ahora no"]');
                if (!btn) {
                    const all = d.querySelectorAll('div[role="button"]');
                    for (const b of all) {
                        if ((b.textContent || '').trim() === 'Ahora no') { btn = b; break; }
                    }
                }
                if (btn) {
                    btn.scrollIntoView({behavior: 'instant', block: 'center'});
                    btn.click();
                    return 'whatsapp:AhoraNo';
                }
            }
        }

        // 3. Chatea directamente
        for (const d of dialogs) {
            const h2 = d.querySelector('h2');
            if (!h2) continue;
            const t = (h2.textContent || '').trim();
            if (t.includes('Chatea directamente con los clientes')) {
                let btn = d.querySelector('div[aria-label="Ahora no"]');
                if (!btn) {
                    const all = d.querySelectorAll('div[role="button"]');
                    for (const b of all) {
                        if ((b.textContent || '').trim() === 'Ahora no') { btn = b; break; }
                    }
                }
                if (btn) {
                    btn.scrollIntoView({behavior: 'instant', block: 'center'});
                    btn.click();
                    return 'chatea:AhoraNo';
                }
                const cerrar = d.querySelector('div[aria-label="Cerrar"]');
                if (cerrar) {
                    cerrar.click();
                    return 'chatea:Cerrar';
                }
            }
        }

        // 4. Fallback Universal (Cualquier "Ahora no" visible)
        for (const d of dialogs) {
            const all = d.querySelectorAll('div[role="button"]');
            for (const b of all) {
                if ((b.textContent || '').trim() === 'Ahora no') {
                    const r = b.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) {
                        b.scrollIntoView({behavior: 'instant', block: 'center'});
                        b.click();
                        return 'fallback:AhoraNo';
                    }
                }
            }
        }

        return null;
    })()
    """
    result = await js_exec(tab, js, user_gesture=True)
    if result:
        log_step(f"   🔔 Pop-up gestionado: {result}")
        await human_delay(0.8, 1.2)
        return result
    return None


async def click_publicar(tab, layout="modal", timeout=120):
    log_step("PASO 7: Clic en 'Publicar'...")

    # Esperar a que 'Publicar' esté habilitado (full-page empieza disabled)
    log_step("   ⏳ Esperando a que 'Publicar' se habilite...")
    start_wait = time.time()
    while time.time() - start_wait < 20:
        check = await js_exec(tab, """
        (() => {
            const btns = document.querySelectorAll('div[aria-label="Publicar"]');
            for (const b of btns) {
                const r = b.getBoundingClientRect();
                if (r.width <= 0 || r.height <= 0) continue;
                if (b.getAttribute('aria-disabled') === 'true') continue;
                return 'ENABLED';
            }
            return 'DISABLED';
        })()
        """)
        if check == 'ENABLED':
            log_step("   ✅ Botón 'Publicar' habilitado.")
            break
        await asyncio.sleep(0.3)

    js = """
    (() => {
        const btns = document.querySelectorAll('div[aria-label="Publicar"]');
        for (const b of btns) {
            const r = b.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            if (b.getAttribute('aria-disabled') === 'true') continue;
            b.scrollIntoView({behavior: 'instant', block: 'center'});
            b.click();
            return 'CLICKED';
        }
        for (const b of btns) {
            const r = b.getBoundingClientRect();
            if (r.width <= 0 || r.height <= 0) continue;
            b.scrollIntoView({behavior: 'instant', block: 'center'});
            b.click();
            return 'CLICKED_FALLBACK';
        }
        return 'NOT_FOUND';
    })()
    """
    r = await js_exec(tab, js, user_gesture=True)
    if r not in ("CLICKED", "CLICKED_FALLBACK"):
        raise RuntimeError("No se encontró el botón 'Publicar'.")
    log_step(f"   ✅ Click enviado ({r}).")

    log_step("   ⏳ Esperando cierre del composer / gestión de pop-ups...")

    start = time.time()
    popups_gestionados = 0
    ultimo_log = 0

    while time.time() - start < timeout:
        if layout == "modal":
            done = not await _modal_configuracion_visible(tab)
        else:
            done = await _publicacion_fullpage_completada(tab)

        if done:
            log_step(f"   ✅ Composer cerrado ({layout}).")
            await cerrar_popups_publicacion(tab)
            await cerrar_modal_reels(tab)
            await cerrar_modal_desconocido(tab)
            return True

        if popups_gestionados < 5:
            res = await cerrar_popups_publicacion(tab)
            if res:
                popups_gestionados += 1
                continue

        elapsed = int(time.time() - start)
        if elapsed - ultimo_log >= 10:
            log_step(f"   ⏳ {elapsed}s esperando cierre del composer...")
            ultimo_log = elapsed

        await asyncio.sleep(0.5)

    raise TimeoutError(
        f"El composer no se cerró tras Publicar en {timeout}s. "
        f"Pop-ups gestionados: {popups_gestionados}."
    )


# =====================================================================
# LIMPIEZA PRE-REINTENTO
# =====================================================================
async def limpiar_estado_composer(tab):
    """
    Cierra CUALQUIER modal abierto del flujo de publicación, en cascada.

    Orden real de Facebook (no hay X en los intermedios):
        1) Compartir en grupos  → botón "Atrás"
        2) Configuración de la publicación → botón "Volver"
        3) Composer (editor)    → X "Cerrar el cuadro de diálogo del editor"
        4) Confirmación "Descartar publicación" → botón "Descartar"
    """
    js_close = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"]');

        // ── 1) "Compartir en grupos" → Atrás ──
        for (const d of dialogs) {
            const aria = d.getAttribute('aria-label') || '';
            const h2s = d.querySelectorAll('h2 span');
            let is_groups = (aria === 'Compartir en grupos');
            if (!is_groups) {
                for (const h of h2s) {
                    if ((h.textContent||'').trim() === 'Compartir en grupos') {
                        is_groups = true; break;
                    }
                }
            }
            if (!is_groups) continue;
            const atras = d.querySelector('div[aria-label="Atrás"]')
                       || d.querySelector('div[aria-label="Volver"]');
            if (atras) {
                const r = atras.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    atras.click();
                    return 'cerrado:Grupos(Atras)';
                }
            }
        }

        // ── 2) "Configuración de la publicación" → Volver ──
        for (const d of dialogs) {
            const aria = d.getAttribute('aria-label') || '';
            const h2s = d.querySelectorAll('h2 span');
            let is_cfg = (aria === 'Configuración de la publicación');
            if (!is_cfg) {
                for (const h of h2s) {
                    if ((h.textContent||'').trim() === 'Configuración de la publicación') {
                        is_cfg = true; break;
                    }
                }
            }
            if (!is_cfg) continue;
            const volver = d.querySelector('div[aria-label="Volver"]');
            if (volver) {
                const r = volver.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) {
                    volver.click();
                    return 'cerrado:Configuracion(Volver)';
                }
            }
        }

        // ── 3) Composer (X) ──
        const cerrar = document.querySelector('div[aria-label="Cerrar el cuadro de diálogo del editor"]');
        if (cerrar) {
            const r = cerrar.getBoundingClientRect();
            if (r.width > 0 && r.height > 0) {
                cerrar.click();
                return 'cerrado:Composer(X)';
            }
        }

        // ── 4) Confirmación "Descartar publicación" ──
        for (const d of dialogs) {
            const txt = (d.textContent || '');
            if (txt.includes('Descartar publicación') || txt.includes('Descartar')) {
                const btns = d.querySelectorAll('div[role="button"]');
                for (const b of btns) {
                    const t = (b.textContent || '').trim();
                    if (t === 'Descartar' || t === 'Descartar publicación') {
                        b.click();
                        return 'cerrado:Descartar';
                    }
                }
            }
        }
        return null;
    })()
    """

    js_still_open = """
    (() => {
        const dialogs = document.querySelectorAll('div[role="dialog"]');
        for (const d of dialogs) {
            const aria = d.getAttribute('aria-label') || '';
            const h2s = d.querySelectorAll('h2 span');
            for (const h of h2s) {
                const t = (h.textContent||'').trim();
                if (t === 'Compartir en grupos') return 'grupos';
                if (t === 'Configuración de la publicación') return 'config';
            }
            if (aria === 'Compartir en grupos') return 'grupos';
            if (aria === 'Configuración de la publicación') return 'config';
        }
        const cerrar = document.querySelector('div[aria-label="Cerrar el cuadro de diálogo del editor"]');
        if (cerrar) {
            const r = cerrar.getBoundingClientRect();
            if (r.width > 0 && r.height > 0) return 'composer';
        }
        return null;
    })()
    """

    for i in range(8):
        r = await js_exec(tab, js_close, user_gesture=True)
        if r:
            log_step(f"   🧹 Limpieza: {r}")
            await asyncio.sleep(0.5)
            continue

        still = await js_exec(tab, js_still_open)
        if not still:
            if i > 0:
                log_step(f"   🧹 Limpieza completa tras {i} iteraciones.")
            # Verificación extra: ¿el editor sigue montado en full-page?
            editor_vivo = await js_exec(tab, """
            (() => {
                const eds = document.querySelectorAll(
                    'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
                );
                for (const ed of eds) {
                    const r = ed.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) return true;
                }
                return false;
            })()
            """)
            if editor_vivo:
                log_step("   🧹 Editor full-page aún visible. Enviando Escape...")
                try:
                    await tab.keyboard.press("Escape")
                    await asyncio.sleep(0.4)
                    await tab.keyboard.press("Escape")
                    await asyncio.sleep(0.8)
                except Exception:
                    pass
                # Volver a comprobar
                editor_vivo2 = await js_exec(tab, """
                (() => {
                    const eds = document.querySelectorAll(
                        'div[contenteditable="true"][data-lexical-editor="true"][aria-placeholder*="¿Qué estás pensando"]'
                    );
                    for (const ed of eds) {
                        const r = ed.getBoundingClientRect();
                        if (r.width > 0 && r.height > 0) return true;
                    }
                    return false;
                })()
                """)
                if editor_vivo2:
                    log_step(
                        "   ⚠️ Editor sigue tras Escape. "
                        "No se navega (evita diálogo 'Leave site')."
                    )
                else:
                    log_step("   ✅ Editor cerrado con Escape.")
            return True
        log_step(f"   🧹 Queda '{still}' abierto, reintentando...")

    log_step("   ⚠️ Limpieza: algo quedó abierto tras 8 intentos.")
    return False

# =====================================================================
# ORQUESTADOR (de una publicación)
# =====================================================================
async def ejecutar_publicacion_facebook(tab, data: dict, excluidos: set = None, verificar_pagina: bool = True, page_name: str = None) -> dict:
    """
    Publica UN anuncio en UNA tanda.
    data: {"id", "text", "images": [rutas_absolutas]}
    excluidos: set de (name, occurrence) ya publicados
    Devuelve: {"success", "groups_selected", "motivo_fin"}
    """
    if excluidos is None:
        excluidos = set()

    # Resolver el nombre de la página (por parámetro o desde la categoría del anuncio)
    if page_name is None:
        page_name = get_page_for_category(data.get("category_slug"))

    await limpiar_estado_composer(tab)

    anuncio_id = data.get("id", "?")
    texto = (data.get("text") or "").strip()
    imagenes = data.get("images") or []
    if not texto:
        raise ValueError(f"El anuncio {anuncio_id} no contiene 'text'.")

    imagenes_abs = [p for p in imagenes if os.path.isfile(p)]

    log_step(f"─── Publicando anuncio id={anuncio_id} en una tanda ───")

    if verificar_pagina:
        await asegurar_pagina_profesional(tab, page_name)
    else:
        log_step("   ⏭️  Omitiendo verificación de página (ya confirmada en esta categoría).")
    await abrir_composer(tab)
    await escribir_texto(tab, texto)
    await subir_imagenes(tab, imagenes_abs)
    await click_siguiente(tab)
    tiene_grupos = await click_compartir_en_grupos(tab)
    
    seleccionados = []
    motivo = "agotado"

    if tiene_grupos:
        seleccionados, motivo = await seleccionar_grupos(tab, excluidos, MAX_GROUPS_PER_PUBLISH)
        await click_ok(tab)
    else:
        log_step("   ⏭️ Se publica directo al feed (no se encontró 'Compartir en grupos').")

    layout = await _detectar_layout_composer(tab) or "modal"
    log_step(f"   🎨 Layout detectado: {layout}")

    try:
        await click_publicar(tab, layout=layout)
    except Exception as e:
        log_step(f"   ⚠️ click_publicar falló: {e}")
        return {"success": False, "groups_selected": [], "motivo_fin": "error_publicar"}

    return {
        "success": True,
        "groups_selected": seleccionados,
        "motivo_fin": motivo,
    }
