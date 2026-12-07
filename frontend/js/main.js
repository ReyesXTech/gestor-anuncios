// Application bootstrap: load config, wire global UI, tab router.

import {
  api,
  clearAccessToken,
  getAccessToken,
  setAccessToken,
  setAuthMode,
} from "./api.js";
import { getState, setState } from "./state.js";
import { escapeHtml } from "./utils.js";
import { toastError, toastInfo, toastSuccess } from "./ui/toast.js";

import * as adminView from "./vistas/admin.js?v=20261207";
import * as authView from "./vistas/auth.js?v=20261207";
import * as inviteView from "./vistas/invite.js?v=20261207";
import * as jobsView from "./vistas/jobs.js?v=20261207";
import * as listingsView from "./vistas/listings.js?v=20261004b";
import * as onboardingView from "./vistas/onboarding.js?v=20261207";
import * as teamView from "./vistas/team.js?v=20261207";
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
  team: teamView,
  jobs: jobsView,
  admin: adminView,
};

const viewRoot = document.getElementById("view-root");
const bannerEl = document.getElementById("rates-banner");
const baseCurrencySwitch = document.getElementById("base-currency-switch");
const logoutBtn = document.getElementById("logout-btn");
const workspaceSwitch = document.getElementById("workspace-switch");
const teamBtn = document.getElementById("team-btn");
const jobsBtn = document.getElementById("jobs-btn");
const adminBtn = document.getElementById("admin-btn");

let loginScreenShown = false;

async function bootstrap() {
  try {
    const inviteToken = new URLSearchParams(window.location.search).get("invite");
    if (inviteToken) {
      showInvite(inviteToken);
      return;
    }

    const status = await api.getAuthStatus();
    setAuthMode(status.auth_mode);

    let me = null;
    if (status.auth_mode === "required" || getAccessToken()) {
      try {
        // Also covers page reload with no access token but a valid refresh cookie.
        me = await api.getMe();
      } catch (err) {
        if (err.status === 401) {
          clearAccessToken();
          await showLogin(status);
          return;
        }
        throw err;
      }
    }

    if (me) {
      setState({
        user: me.user,
        tenant: me.tenant,
        workspaces: me.workspaces || [],
        role: me.role,
      });
      try {
        const onboarding = await api.getOnboardingStatus();
        if (
          onboarding.needs_onboarding &&
          !sessionStorage.getItem("onboarding_skipped")
        ) {
          showOnboarding(onboarding, me);
          return;
        }
      } catch (err) {
        console.error("[onboarding] status error", err);
      }
    }

    await loadApp(me);
  } catch (err) {
    if (err.status === 401) {
      await showLogin(null);
      return;
    }
    console.error("[bootstrap] error", err);
    viewRoot.innerHTML = `
      <div class="empty">
        <div class="empty__title">No se pudo conectar con el servidor</div>
        <div class="empty__hint">${escapeHtml(err.message || String(err))}</div>
      </div>
    `;
  }
}

async function loadApp(me = null) {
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
    ...(me
      ? {
          user: me.user,
          tenant: me.tenant,
          workspaces: me.workspaces || [],
          role: me.role,
        }
      : {}),
  });

  syncBaseCurrencyUI();
  updateBanner();
  updateSessionUI();
  await showView("listings");
  _startAutomationWatcher();
}

function showInvite(token) {
  document.body.classList.remove("onboarding-mode");
  document.body.classList.add("auth-locked");
  viewRoot.innerHTML = "";
  inviteView.mount(viewRoot, {
    token,
    onSuccess: async () => {
      const url = new URL(window.location.href);
      url.searchParams.delete("invite");
      window.history.replaceState({}, "", url.toString());
      document.body.classList.remove("auth-locked");
      await bootstrap();
    },
  });
}

async function showOnboarding(status, me) {
  document.body.classList.remove("auth-locked");
  document.body.classList.add("onboarding-mode");
  viewRoot.innerHTML = "";
  onboardingView.mount(viewRoot, {
    status,
    onDone: async ({ openListingForm } = {}) => {
      document.body.classList.remove("onboarding-mode");
      await loadApp(me);
      if (openListingForm) {
        window.dispatchEvent(new CustomEvent("open-listing-form"));
      }
    },
    onSkip: async () => {
      sessionStorage.setItem("onboarding_skipped", "1");
      document.body.classList.remove("onboarding-mode");
      await loadApp(me);
    },
  });
}

async function showLogin(status) {
  if (loginScreenShown) return;
  document.body.classList.remove("onboarding-mode");
  document.body.classList.add("auth-locked");
  loginScreenShown = true;
  viewRoot.innerHTML = "";

  let authStatus = status;
  if (!authStatus) {
    try {
      authStatus = await api.getAuthStatus();
      setAuthMode(authStatus.auth_mode);
    } catch (_err) {
      authStatus = { auth_mode: "required", needs_setup: false };
    }
  }

  authView.mount(viewRoot, {
    status: authStatus,
    onSuccess: async () => {
      loginScreenShown = false;
      document.body.classList.remove("auth-locked");
      await bootstrap();
    },
  });
}

function updateSessionUI() {
  const { user, tenant, workspaces } = getState();
  if (logoutBtn) {
    logoutBtn.classList.toggle("hidden", !user);
  }
  if (teamBtn) {
    teamBtn.classList.toggle("hidden", !user);
  }
  if (jobsBtn) {
    jobsBtn.classList.remove("hidden");
  }
  if (adminBtn) {
    adminBtn.classList.toggle("hidden", !user?.is_superadmin);
  }
  if (workspaceSwitch) {
    const list = workspaces || [];
    const canSwitch = !!user && list.length > 1;
    workspaceSwitch.classList.toggle("hidden", !canSwitch);
    workspaceSwitch.innerHTML = list
      .map(
        (w) =>
          `<option value="${w.id}">${escapeHtml(w.name)}</option>`
      )
      .join("");
    if (canSwitch && tenant) workspaceSwitch.value = tenant.id;
  }
}

if (logoutBtn) {
  logoutBtn.addEventListener("click", async () => {
    try {
      await api.logout();
    } catch (_err) {
      // La sesión local se cierra igual.
    }
    clearAccessToken();
    setState({ user: null, tenant: null, workspaces: [], role: null });
    sessionStorage.removeItem("onboarding_skipped");
    loginScreenShown = false;
    await showLogin(null);
  });
}

if (teamBtn) {
  teamBtn.addEventListener("click", () => showView("team"));
}
if (jobsBtn) {
  jobsBtn.addEventListener("click", () => showView("jobs"));
}
if (adminBtn) {
  adminBtn.addEventListener("click", () => showView("admin"));
}

if (workspaceSwitch) {
  workspaceSwitch.addEventListener("change", async () => {
    workspaceSwitch.disabled = true;
    try {
      const data = await api.selectWorkspace(workspaceSwitch.value);
      setAccessToken(data.access_token);
      setState({
        user: data.user,
        tenant: data.tenant,
        workspaces: data.workspaces || [],
        role: data.role,
      });
      await bootstrap();
    } catch (err) {
      toastError("No se pudo cambiar de workspace: " + err.message);
      workspaceSwitch.disabled = false;
    }
  });
}

window.addEventListener("auth-required", async () => {
  if (loginScreenShown) return;
  clearAccessToken();
  await showLogin(null);
});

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
  if (
    document.body.classList.contains("auth-locked") ||
    document.body.classList.contains("onboarding-mode")
  ) return;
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

bootstrap();
