// HTTP wrapper around the backend API.
// All calls return parsed JSON (or null for 204) and throw on non-2xx.

const BASE = "";
const API_KEY_STORAGE = "gestor_api_key";
const ACCESS_TOKEN_STORAGE = "gestor_access_token";

let authMode = "legacy";
let refreshPromise = null;

export function setAuthMode(mode) {
  authMode = mode || "legacy";
}

export function getAccessToken() {
  try {
    return sessionStorage.getItem(ACCESS_TOKEN_STORAGE) || "";
  } catch (_e) {
    return "";
  }
}

export function setAccessToken(token) {
  try {
    sessionStorage.setItem(ACCESS_TOKEN_STORAGE, token || "");
  } catch (_e) {
    // sessionStorage puede estar bloqueado; se usará solo en memoria.
  }
}

export function clearAccessToken() {
  try {
    sessionStorage.removeItem(ACCESS_TOKEN_STORAGE);
  } catch (_e) {
    // ignore
  }
}

function getApiKey() {
  try {
    return sessionStorage.getItem(API_KEY_STORAGE) || "";
  } catch (_e) {
    return "";
  }
}

function setApiKey(key) {
  try {
    sessionStorage.setItem(API_KEY_STORAGE, key);
  } catch (_e) {
    // sessionStorage puede estar bloqueado; se usará solo en memoria.
  }
}

function withAuth(options, key) {
  const headers = new Headers(options.headers || {});
  const access = getAccessToken();
  if (access) headers.set("Authorization", `Bearer ${access}`);
  if (key) headers.set("X-API-Key", key);
  return {
    ...options,
    headers,
    credentials: options.credentials || "same-origin",
  };
}

function askApiKey() {
  try {
    return window.prompt("API key del servidor (déjala vacía si no usas)") || "";
  } catch (_e) {
    return "";
  }
}

// Varias peticiones del bootstrap pueden recibir 401 a la vez.
// Comparten una sola pregunta y reintentan con la clave guardada.
let apiKeyPromptPromise = null;

async function getKeyAfter401(currentKey) {
  const stored = getApiKey();
  if (stored && stored !== currentKey) return stored;
  if (apiKeyPromptPromise) return apiKeyPromptPromise;

  apiKeyPromptPromise = (async () => {
    const entered = askApiKey();
    if (entered) setApiKey(entered);
    return entered;
  })();
  try {
    return await apiKeyPromptPromise;
  } finally {
    apiKeyPromptPromise = null;
  }
}

async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${BASE}/api/auth/refresh`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!res.ok) {
        clearAccessToken();
        return false;
      }
      const data = await res.json().catch(() => null);
      if (!data || !data.access_token) {
        clearAccessToken();
        return false;
      }
      setAccessToken(data.access_token);
      return true;
    } catch (_e) {
      return false;
    }
  })();
  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

function authRequired() {
  clearAccessToken();
  window.dispatchEvent(new CustomEvent("auth-required"));
}

const NO_REFRESH_PATHS = new Set([
  "/api/auth/login",
  "/api/auth/register",
  "/api/auth/refresh",
  "/api/auth/status",
  "/api/auth/logout",
  "/api/auth/accept-invitation",
]);

async function request(path, options = {}) {
  const url = path.startsWith("http") ? path : BASE + path;
  const cleanPath = path.split("?")[0];
  const canRefresh =
    !NO_REFRESH_PATHS.has(cleanPath) && !path.includes("/api/health");

  let res;
  let key = getApiKey();
  try {
    res = await fetch(url, withAuth(options, key));
    if (res.status === 401 && canRefresh) {
      const refreshed = await refreshAccessToken();
      if (refreshed) {
        res = await fetch(url, withAuth(options, key));
      } else if (authMode === "legacy") {
        const newKey = await getKeyAfter401(key);
        if (newKey && newKey !== key) {
          key = newKey;
          res = await fetch(url, withAuth(options, key));
        } else {
          authRequired();
        }
      } else {
        authRequired();
      }
      if (res.status === 401 && canRefresh) {
        authRequired();
      }
    }
  } catch (networkErr) {
    const err = new Error("Sin conexión con el servidor");
    err.cause = networkErr;
    throw err;
  }

  if (res.status === 204) return null;

  const ct = res.headers.get("content-type") || "";
  const isJson = ct.includes("application/json");
  const body = isJson
    ? await res.json().catch(() => null)
    : await res.text().catch(() => null);

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    if (body && typeof body === "object") {
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body.detail)) {
        detail = body.detail
          .map((e) => e.msg || JSON.stringify(e))
          .join("; ");
      } else if (typeof body.error === "string") {
        detail = body.error + (body.detail ? `: ${body.detail}` : "");
      }
    } else if (typeof body === "string" && body.length < 500) {
      detail = body;
    }
    const err = new Error(detail);
    err.status = res.status;
    err.body = body;
    throw err;
  }

  return body;
}

function jsonBody(data) {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
}

function jsonBodyPut(data) {
  return {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
}

function qs(params) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== null && v !== undefined && v !== "") sp.append(k, v);
  }
  const s = sp.toString();
  return s ? "?" + s : "";
}

export const api = {
  // --- system ---
  getHealth: () => request("/api/health"),
  getConfig: () => request("/api/config"),
  getLogs: (lines = 200) => request(`/api/logs?lines=${encodeURIComponent(lines)}`),
  publish: () => request("/api/publish", { method: "POST" }),

  // --- auth ---
  getAuthStatus: () => request("/api/auth/status"),
  login: (body) => request("/api/auth/login", jsonBody(body)),
  register: (body) => request("/api/auth/register", jsonBody(body)),
  logout: () =>
    request("/api/auth/logout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    }),
  getMe: () => request("/api/auth/me"),
  listWorkspaces: () => request("/api/auth/workspaces"),
  selectWorkspace: (tenantId) =>
    request("/api/auth/select-workspace", jsonBodyPut({ tenant_id: tenantId })),

  // --- onboarding / workspace ---
  getOnboardingStatus: () => request("/api/onboarding/status"),
  seedOnboardingCategories: () =>
    request("/api/onboarding/seed-categories", { method: "POST" }),
  completeOnboarding: () =>
    request("/api/onboarding/complete", { method: "POST" }),
  getTenantSettings: () => request("/api/tenant/settings"),
  updateTenantSettings: (body) =>
    request("/api/tenant/settings", jsonBodyPut(body)),

  // --- team ---
  listMembers: () => request("/api/team/members"),
  updateMemberRole: (userId, role) =>
    request(`/api/team/members/${userId}/role`, jsonBodyPut({ role })),
  removeMember: (userId) =>
    request(`/api/team/members/${userId}`, { method: "DELETE" }),
  listInvitations: () => request("/api/team/invitations"),
  createInvitation: (body) =>
    request("/api/team/invitations", jsonBody(body)),
  revokeInvitation: (id) =>
    request(`/api/team/invitations/${id}`, { method: "DELETE" }),
  acceptInvitation: (body) =>
    request("/api/auth/accept-invitation", jsonBody(body)),
  listAudit: (params) => request(`/api/audit${qs(params)}`),

  // --- publish jobs ---
  createJob: (body) => request("/api/jobs", jsonBody(body)),
  listJobs: (params) => request(`/api/jobs${qs(params)}`),
  getJob: (id) => request(`/api/jobs/${id}`),
  cancelJob: (id) => request(`/api/jobs/${id}/cancel`, { method: "POST" }),
  listSchedules: () => request("/api/schedules"),
  createSchedule: (body) => request("/api/schedules", jsonBody(body)),
  deleteSchedule: (id) =>
    request(`/api/schedules/${id}`, { method: "DELETE" }),

  // --- superadmin ---
  adminListTenants: () => request("/api/admin/tenants"),
  adminUpdateLimits: (id, body) =>
    request(`/api/admin/tenants/${id}/limits`, jsonBodyPut(body)),
  adminUpdateStatus: (id, status) =>
    request(`/api/admin/tenants/${id}/status`, jsonBodyPut({ status })),

  // --- exchange rates ---
  getRates: () => request("/api/rates"),
  updateRates: (payload) => request("/api/rates", jsonBodyPut(payload)),

  // --- preferences ---
  getPreferences: () => request("/api/preferences"),
  setBaseCurrency: (currency) =>
    request("/api/preferences/base-currency", jsonBodyPut({ base_currency: currency })),

  // --- providers ---
  listProviders: () => request("/api/providers"),
  getProvider: (id) => request(`/api/providers/${id}`),
  createProvider: (body) => request("/api/providers", jsonBody(body)),
  updateProvider: (id, body) => request(`/api/providers/${id}`, jsonBodyPut(body)),
  updateProviderVoucher: (id, payment_voucher) =>
    request(`/api/providers/${id}/voucher`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ payment_voucher }),
    }),
  updateProviderMessaging: (id, messaging_list) =>
    request(`/api/providers/${id}/messaging`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messaging_list }),
    }),
  deleteProvider: (id, deleteListings = false) =>
    request(
      `/api/providers/${id}?delete_listings=${deleteListings ? "true" : "false"}`,
      { method: "DELETE" }
    ),

  // --- provider vouchers (Fase 2) ---
  listProviderVouchers: (id) => request(`/api/providers/${id}/vouchers`),
  createProviderVoucher: (id, body) =>
    request(`/api/providers/${id}/vouchers`, jsonBody(body)),
  updateProviderVoucher: (id, vid, body) =>
    request(`/api/providers/${id}/vouchers/${vid}`, jsonBodyPut(body)),
  deleteProviderVoucher: (id, vid) =>
    request(`/api/providers/${id}/vouchers/${vid}`, { method: "DELETE" }),

  // --- provider assets por categoría (Fase 2) ---
  listProviderAssets: (id) => request(`/api/providers/${id}/assets`),
  upsertProviderAsset: (id, categoryId, body) =>
    request(`/api/providers/${id}/assets/${categoryId}`, jsonBodyPut(body)),
  deleteProviderAsset: (id, categoryId) =>
    request(`/api/providers/${id}/assets/${categoryId}`, { method: "DELETE" }),

  // --- listings ---
  listListings: (params) => request(`/api/listings${qs(params)}`),
  getListing: (id, base) =>
    request(`/api/listings/${id}${qs({ base })}`),
  createListing: (formData) =>
    request("/api/listings", { method: "POST", body: formData }),
  updateListing: (id, formData) =>
    request(`/api/listings/${id}`, { method: "PUT", body: formData }),
  deleteListing: (id) =>
    request(`/api/listings/${id}`, { method: "DELETE" }),
  openListingFolder: (id) => request(`/api/listings/${id}/open-folder`, { method: "POST" }),
  getPublicationText: (id, includePhones = true) =>
    request(`/api/listings/${id}/publication-text?include_phones=${includePhones ? "true" : "false"}`),

  // --- summary ---
  getSummary: (params) => request(`/api/summary${qs(params)}`),

  // --- categories ---
  listCategories: () => request("/api/categories"),
  getCategory: (id) => request(`/api/categories/${id}`),
  createCategory: (body) => request("/api/categories", jsonBody(body)),
  updateCategory: (id, body) => request(`/api/categories/${id}`, jsonBodyPut(body)),
  deleteCategory: (id) => request(`/api/categories/${id}`, { method: "DELETE" }),
  bulkDeleteListings: (body) => request("/api/listings/bulk-delete", jsonBody(body)),
  reorderCategories: (items) => request("/api/categories/reorder", jsonBody({ items })),

  // --- facebook pages ---
  listFacebookPages: () => request("/api/facebook-pages"),
  createFacebookPage: (body) => request("/api/facebook-pages", jsonBody(body)),
  updateFacebookPage: (id, body) =>
    request(`/api/facebook-pages/${id}`, jsonBodyPut(body)),
  deleteFacebookPage: (id) =>
    request(`/api/facebook-pages/${id}`, { method: "DELETE" }),
  setCategoryFacebookPage: (id, pageId) =>
    request(`/api/categories/${id}/facebook-page`, jsonBodyPut({ page_id: pageId })),

  // --- automation ---
  startAutomationLogin: () =>
    request("/api/automation/login", { method: "POST" }),
  startAutomationPublish: (body) =>
    request("/api/automation/publish", jsonBody(body)),
  getAutomationState: () =>
    request("/api/automation/state"),
  deleteAutomationState: () =>
    request("/api/automation/state", { method: "DELETE" }),
  getAutomationLastLogs: (lines = 1500) =>
    request(`/api/automation/last-logs?lines=${lines}`),
  getAutomationCurrent: (lines = 60) =>
    request(`/api/automation/current?lines=${lines}`),
  getAutomationStatus: (jobId, lines = 60) =>
    request(`/api/automation/status/${jobId}?lines=${lines}`),
  confirmAutomationLogin: (jobId) =>
    request(`/api/automation/${jobId}/login-confirm`, { method: "POST" }),
  stopAutomationJob: (jobId) =>
    request(`/api/automation/${jobId}/stop`, { method: "POST" }),

  // --- sales ---
  listSales: (params) => request(`/api/sales${qs(params)}`),
  getSale: (id, base) => request(`/api/sales/${id}${qs({ base })}`),
  createSale: (body) => request("/api/sales", jsonBody(body)),
  updateSale: (id, body) => request(`/api/sales/${id}`, jsonBodyPut(body)),
  deleteSale: (id) => request(`/api/sales/${id}`, { method: "DELETE" }),
  markSaleCollected: (id) => request(`/api/sales/${id}/collected`, { method: "PATCH" }),
  markSalePending: (id) => request(`/api/sales/${id}/pending`, { method: "PATCH" }),
  getSalesByListing: (listingId, base) =>
    request(`/api/sales/by-listing/${listingId}${qs({ base })}`),
  getSalesByProvider: (providerId, base) =>
    request(`/api/sales/by-provider/${providerId}${qs({ base })}`),
  getSalesSummary: (params) => request(`/api/sales/summary${qs(params)}`),
  getSalesWeekly: (year, week) =>
    request(`/api/sales/weekly${qs({ year, week })}`),
};
