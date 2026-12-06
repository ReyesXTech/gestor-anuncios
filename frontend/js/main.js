// Application bootstrap: load config, wire global UI, tab router.

import { api } from "./api.js";
import { getState, setState } from "./state.js";
import { escapeHtml } from "./utils.js";
import { toastError, toastInfo, toastSuccess } from "./ui/toast.js";

import * as listingsView from "./vistas/listings.js?v=20261004b";
import * as providersView from "./vistas/providers.js?v=20261004b";
import * as publicationView from "./vistas/publication.js?v=20261207";
import * as ratesView from "./vistas/rates.js?v=20261004b";
import * as salesView from "./vistas/sales.js?v=20261004b";

const VIEWS = {
  listings: listingsView,
  providers: providersView,
  publication: publicationView,
  sales: salesView,
  rates: ratesView,
};

const viewRoot = document.getElementById("view-root");
const bannerEl = document.getElementById("rates-banner");
const baseCurrencySwitch = document.getElementById("base-currency-switch");

async function bootstrap() {
  try {
    const [config, preferences, ratesResp, providers, categories] = await Promise.all([
      api.getConfig(),
      api.getPreferences(),
      api.getRates(),
      api.listProviders(),
      api.listCategories(),
    ]);

    setState({
      config,
      userPhone: preferences.user_phone,
      baseCurrency: preferences.base_currency,
      ratesRaw: ratesResp.rates,
      rates: Object.fromEntries(
        ratesResp.rates.map((r) => [r.currency, r.cup_per_unit])
      ),
      missingRates: ratesResp.missing,
      providers,
      categories,
    });

    syncBaseCurrencyUI();
    updateBanner();
    await showView("listings");
  } catch (err) {
    console.error("[bootstrap] error", err);
    viewRoot.innerHTML = `
      <div class="empty">
        <div class="empty__title">No se pudo conectar con el servidor</div>
        <div class="empty__hint">${escapeHtml(err.message || String(err))}</div>
      </div>
    `;
  }
}

function syncBaseCurrencyUI() {
  const base = getState().baseCurrency;
  if (!baseCurrencySwitch) return;
  baseCurrencySwitch.querySelectorAll(".segmented__btn").forEach((btn) => {
    btn.classList.toggle("segmented__btn--active", btn.dataset.base === base);
  });
}

function updateBanner() {
  const { missingRates } = getState();
  if (!bannerEl) return;
  if (missingRates.length === 0) {
    bannerEl.classList.add("hidden");
    document.body.classList.remove("has-banner");
    return;
  }
  bannerEl.classList.remove("hidden");
  document.body.classList.add("has-banner");
  const text =
    missingRates.length === 1
      ? `Falta configurar la tasa de ${missingRates[0]}`
      : `Faltan las tasas de ${missingRates.join(", ")}`;
  const t = bannerEl.querySelector(".rates-banner__text");
  if (t) t.textContent = text;
}

async function showView(name) {
  if (!VIEWS[name]) return;
  if (name !== "providers" && getState()._pendingProviderProfile) {
    setState({ _pendingProviderProfile: null });
  }
  setState({ activeView: name });

  document.querySelectorAll("[data-nav]").forEach((btn) => {
    const active = btn.dataset.nav === name;
    if (btn.classList.contains("tab")) btn.classList.toggle("tab--active", active);
    if (btn.classList.contains("bottom-nav__btn")) {
      btn.classList.toggle("bottom-nav__btn--active", active);
    }
  });

  viewRoot.innerHTML = "";
  try {
    await VIEWS[name].mount(viewRoot);
  } catch (err) {
    console.error(`[view ${name}] mount error`, err);
    viewRoot.innerHTML = `
      <div class="empty">
        <div class="empty__title">Error al cargar la vista</div>
        <div class="empty__hint">${escapeHtml(err.message || String(err))}</div>
      </div>
    `;
  }
}

document.querySelectorAll("[data-nav]").forEach((btn) => {
  btn.addEventListener("click", (e) => {
    e.preventDefault();
    showView(btn.dataset.nav);
  });
});

if (baseCurrencySwitch) {
  baseCurrencySwitch.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-base]");
    if (!btn) return;
    const newBase = btn.dataset.base;
    if (newBase === getState().baseCurrency) return;
    try {
      const prefs = await api.setBaseCurrency(newBase);
      setState({ baseCurrency: prefs.base_currency });
      syncBaseCurrencyUI();
      toastSuccess(`Moneda base: ${prefs.base_currency}`);
      await showView(getState().activeView);
    } catch (err) {
      toastError("No se pudo cambiar la moneda base: " + err.message);
    }
  });
}


const fabAdd = document.getElementById("fab-add");
if (fabAdd) {
  fabAdd.addEventListener("click", () => {
    if (getState().activeView !== "listings") {
      showView("listings").then(() => {
        window.dispatchEvent(new CustomEvent("open-listing-form"));
      });
    } else {
      window.dispatchEvent(new CustomEvent("open-listing-form"));
    }
  });
}

window.addEventListener("refresh-rates", async () => {
  try {
    const ratesResp = await api.getRates();
    setState({
      ratesRaw: ratesResp.rates,
      rates: Object.fromEntries(
        ratesResp.rates.map((r) => [r.currency, r.cup_per_unit])
      ),
      missingRates: ratesResp.missing,
    });
    updateBanner();
  } catch (err) {
    console.error(err);
  }
});

window.addEventListener("refresh-providers", async () => {
  try {
    const providers = await api.listProviders();
    setState({ providers });
  } catch (err) {
    console.error(err);
  }
});

window.addEventListener("refresh-listings", () => {
  if (getState().activeView === "listings") {
    showView("listings");
  }
});

window.addEventListener("open-provider-profile", async (e) => {
  const id = e.detail?.id;
  if (!id) return;
  if (getState().activeView !== "providers") {
    setState({ _pendingProviderProfile: id });
    await showView("providers");
  } else {
    const card = document.querySelector(
      `.provider-card[data-provider-id="${id}"]`
    );
    if (card) card.click();
  }
});

window.addEventListener("open-provider-listings", async (e) => {
  const { id, name } = e.detail || {};
  if (!id) return;
  const f = getState().listingsFilters;
  f.q = "";
  f.price_op = "";
  f.price_val = "";
  f.profit_op = "";
  f.profit_val = "";
  f.providerIds = [id];
  f.includeOrphans = false;
  f.paymentMethods = [];
  f.currency = "";
  f.order = "default";
  await showView("listings");
  if (name) toastInfo(`Filtrando por: ${name}`);
});

window.addEventListener("open-listing-sales", async (e) => {
  const { id, title } = e.detail || {};
  if (!id) return;
  await showView("sales");
  if (title) toastInfo(`Ventas de: ${title}`);
});

// ══════════════════════════════════════════════════════════════
// Watcher del job de automatización (barra flotante persistente)
// ══════════════════════════════════════════════════════════════
let _automationPoller = null;
let _automationLastJobId = null;

async function _checkAutomationJob() {
  const bar = document.getElementById("automation-running-bar");
  const resumeBar = document.getElementById("automation-resume-bar");
  if (!bar || !resumeBar) return;
  try {
    const r = await api.getAutomationCurrent(1);
    const active = r && r.active;
    const running = !!(active && active.status === "running");

    if (running) {
      _automationLastJobId = active.job_id;
      const txt = bar.querySelector(".automation-running-bar__text");
      if (txt) {
        txt.textContent = active.type === "login"
          ? "Esperando login…"
          : "Publicando en Facebook…";
      }
      bar.classList.remove("hidden");
      resumeBar.classList.add("hidden");
    } else {
      _automationLastJobId = null;
      bar.classList.add("hidden");

      // Sin job vivo: comprobar si hay estado para retomar
      try {
        const st = await api.getAutomationState();
        if (st.exists && st.puede_retomar) {
          const txt = document.getElementById("automation-resume-text");
          if (txt) {
            txt.textContent = `Job incompleto · ${st.completados_count} hechos`;
          }
          resumeBar.classList.remove("hidden");
        } else {
          resumeBar.classList.add("hidden");
        }
      } catch (_e) {
        resumeBar.classList.add("hidden");
      }
    }
  } catch (_e) {
    // silencioso
  }
}

function _startAutomationWatcher() {
  if (_automationPoller) return;
  _checkAutomationJob();
  _automationPoller = setInterval(_checkAutomationJob, 3000);
}

const _stopGlobalBtn = document.getElementById("automation-stop-global");
if (_stopGlobalBtn) {
  _stopGlobalBtn.addEventListener("click", async () => {
    if (!_automationLastJobId) return;
    if (!confirm("¿Detener el job de automatización?")) return;
    try {
      await api.stopAutomationJob(_automationLastJobId);
      toastInfo("Deteniendo…");
    } catch (err) {
      toastError("No se pudo detener: " + err.message);
    }
  });
}

const _resumeGlobalBtn = document.getElementById("automation-resume-btn");
if (_resumeGlobalBtn) {
  _resumeGlobalBtn.addEventListener("click", () => {
    // Abre el modal de publicar con modo "resume" preseleccionado
    window.dispatchEvent(new CustomEvent("open-automation-publish"));
  });
}

const _discardGlobalBtn = document.getElementById("automation-discard-btn");
if (_discardGlobalBtn) {
  _discardGlobalBtn.addEventListener("click", async () => {
    if (!confirm("¿Descartar el estado guardado? Se perderá el progreso.")) return;
    try {
      await api.deleteAutomationState();
      toastSuccess("Estado descartado");
      _checkAutomationJob();
    } catch (err) {
      toastError("No se pudo descartar: " + err.message);
    }
  });
}

_startAutomationWatcher();

bootstrap();
