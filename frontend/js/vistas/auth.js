// Login, registration and workspace selection gate.

import { api, setAccessToken } from "../api.js";
import { setState } from "../state.js";
import { escapeHtml } from "../utils.js";


export function mount(root, { status, onSuccess } = {}) {
  const needsSetup = !!status?.needs_setup;
  let view = needsSetup ? "register" : "login";
  let pendingLogin = null;

  const render = () => {
    root.innerHTML = `
      <div class="auth-screen">
        <div class="auth-card">
          <div class="auth-brand">
            <span class="auth-brand__mark">G</span>
            <div>
              <div class="auth-brand__title">Gestor de Anuncios</div>
              <div class="auth-brand__subtitle">Publicación en Facebook</div>
            </div>
          </div>

          ${needsSetup && view === "register" ? `
            <div class="auth-notice">
              No hay usuarios todavía. Si quieres entrar al workspace <strong>local</strong>
              con tus datos actuales, ejecuta <code>python backend/create_owner.py</code>.
              También puedes crear un workspace nuevo aquí.
            </div>` : ""}

          <div class="auth-tabs" role="tablist">
            <button type="button" class="auth-tab ${view === "login" ? "auth-tab--active" : ""}"
                    data-auth-tab="login" role="tab">Entrar</button>
            <button type="button" class="auth-tab ${view === "register" ? "auth-tab--active" : ""}"
                    data-auth-tab="register" role="tab">Crear cuenta</button>
          </div>

          <div id="auth-panel"></div>
        </div>
      </div>
    `;

    root.querySelectorAll("[data-auth-tab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        view = btn.dataset.authTab;
        pendingLogin = null;
        render();
      });
    });

    if (pendingLogin) renderWorkspacePicker();
    else if (view === "register") renderRegister();
    else renderLogin();
  };

  const applySession = (data) => {
    setAccessToken(data.access_token);
    setState({
      user: data.user,
      tenant: data.tenant,
      workspaces: data.workspaces || [],
      role: data.role,
    });
    if (onSuccess) onSuccess(data);
  };

  const showError = (el, message) => {
    el.textContent = message || "No se pudo completar la operación";
    el.classList.remove("hidden");
  };

  const renderLogin = () => {
    const panel = root.querySelector("#auth-panel");
    panel.innerHTML = `
      <form class="auth-form" id="auth-login-form">
        <div class="field">
          <label class="field__label" for="auth-email">Email</label>
          <input class="input" id="auth-email" type="email" autocomplete="username" required />
        </div>
        <div class="field">
          <label class="field__label" for="auth-password">Contraseña</label>
          <input class="input" id="auth-password" type="password"
                 autocomplete="current-password" required />
        </div>
        <p class="field__error hidden" id="auth-error"></p>
        <button class="btn btn--primary auth-submit" type="submit">Entrar</button>
      </form>
    `;
    const form = panel.querySelector("#auth-login-form");
    const errorEl = panel.querySelector("#auth-error");
    const submit = panel.querySelector(".auth-submit");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorEl.classList.add("hidden");
      submit.disabled = true;
      const email = panel.querySelector("#auth-email").value.trim();
      const password = panel.querySelector("#auth-password").value;
      try {
        const data = await api.login({ email, password });
        applySession(data);
      } catch (err) {
        const detail = err.body?.detail;
        if (err.status === 409 && detail?.workspaces) {
          pendingLogin = { email, password, workspaces: detail.workspaces };
          render();
          return;
        }
        showError(errorEl, err.message);
      } finally {
        submit.disabled = false;
      }
    });
  };

  const renderRegister = () => {
    const panel = root.querySelector("#auth-panel");
    panel.innerHTML = `
      <form class="auth-form" id="auth-register-form">
        <div class="field">
          <label class="field__label" for="auth-name">Tu nombre</label>
          <input class="input" id="auth-name" maxlength="200" autocomplete="name" />
        </div>
        <div class="field">
          <label class="field__label" for="auth-email">Email</label>
          <input class="input" id="auth-email" type="email" autocomplete="username" required />
        </div>
        <div class="field">
          <label class="field__label" for="auth-password">Contraseña</label>
          <input class="input" id="auth-password" type="password" minlength="8"
                 autocomplete="new-password" required />
          <span class="field__hint">Mínimo 8 caracteres.</span>
        </div>
        <div class="field">
          <label class="field__label" for="auth-tenant">Nombre del workspace</label>
          <input class="input" id="auth-tenant" maxlength="200"
                 placeholder="Ej: Mi negocio" required />
        </div>
        <p class="field__error hidden" id="auth-error"></p>
        <button class="btn btn--primary auth-submit" type="submit">Crear cuenta</button>
      </form>
    `;
    const form = panel.querySelector("#auth-register-form");
    const errorEl = panel.querySelector("#auth-error");
    const submit = panel.querySelector(".auth-submit");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      errorEl.classList.add("hidden");
      submit.disabled = true;
      try {
        const data = await api.register({
          email: panel.querySelector("#auth-email").value.trim(),
          password: panel.querySelector("#auth-password").value,
          full_name: panel.querySelector("#auth-name").value.trim() || null,
          tenant_name: panel.querySelector("#auth-tenant").value.trim(),
        });
        applySession(data);
      } catch (err) {
        showError(errorEl, err.message);
      } finally {
        submit.disabled = false;
      }
    });
  };

  const renderWorkspacePicker = () => {
    const panel = root.querySelector("#auth-panel");
    panel.innerHTML = `
      <p class="auth-hint">Tienes acceso a varios workspaces. Elige uno.</p>
      <div class="auth-workspaces">
        ${pendingLogin.workspaces.map((w) => `
          <button type="button" class="auth-workspace" data-tenant-id="${w.id}">
            <span class="auth-workspace__name">${escapeHtml(w.name)}</span>
            <span class="auth-workspace__slug">${escapeHtml(w.slug)} · ${escapeHtml(w.role)}</span>
          </button>
        `).join("")}
      </div>
      <p class="field__error hidden" id="auth-error"></p>
      <button type="button" class="btn btn--ghost auth-back" id="auth-back">Volver</button>
    `;
    panel.querySelector("#auth-back")?.addEventListener("click", () => {
      pendingLogin = null;
      render();
    });
    panel.querySelectorAll("[data-tenant-id]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        try {
          const data = await api.login({
            email: pendingLogin.email,
            password: pendingLogin.password,
            tenant_id: btn.dataset.tenantId,
          });
          applySession(data);
        } catch (err) {
          showError(panel.querySelector("#auth-error") || panel, err.message);
          btn.disabled = false;
        }
      });
    });
  };

  render();
}
