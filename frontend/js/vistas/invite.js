// Accept a workspace invitation from a shared link.

import { api, setAccessToken } from "../api.js";
import { setState } from "../state.js";


export function mount(root, { token, onSuccess } = {}) {
  root.innerHTML = `
    <div class="auth-screen">
      <div class="auth-card">
        <div class="auth-brand">
          <span class="auth-brand__mark">G</span>
          <div>
            <div class="auth-brand__title">Invitación</div>
            <div class="auth-brand__subtitle">Únete a un workspace</div>
          </div>
        </div>

        <p class="auth-hint">
          Introduce tu nombre y una contraseña. Si ya tienes cuenta con el email
          invitado, usa tu contraseña actual.
        </p>

        <form class="auth-form" id="invite-form">
          <div class="field">
            <label class="field__label" for="invite-name">Tu nombre</label>
            <input class="input" id="invite-name" maxlength="200" autocomplete="name" />
          </div>
          <div class="field">
            <label class="field__label" for="invite-password">Contraseña</label>
            <input class="input" id="invite-password" type="password"
                   minlength="8" autocomplete="current-password" required />
          </div>
          <p class="field__error hidden" id="invite-error"></p>
          <button class="btn btn--primary auth-submit" type="submit">Aceptar invitación</button>
        </form>

        <button type="button" class="btn btn--ghost auth-back" id="invite-back">
          Volver al inicio
        </button>
      </div>
    </div>
  `;

  const form = root.querySelector("#invite-form");
  const errorEl = root.querySelector("#invite-error");
  const submit = root.querySelector(".auth-submit");

  root.querySelector("#invite-back")?.addEventListener("click", () => {
    const url = new URL(window.location.href);
    url.searchParams.delete("invite");
    window.location.href = url.toString();
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorEl.classList.add("hidden");
    submit.disabled = true;
    try {
      const data = await api.acceptInvitation({
        token,
        password: root.querySelector("#invite-password").value,
        full_name: root.querySelector("#invite-name").value.trim() || null,
      });
      setAccessToken(data.access_token);
      setState({
        user: data.user,
        tenant: data.tenant,
        workspaces: data.workspaces || [],
        role: data.role,
      });
      if (onSuccess) onSuccess(data);
    } catch (err) {
      errorEl.textContent = err.message || "No se pudo aceptar la invitación";
      errorEl.classList.remove("hidden");
      submit.disabled = false;
    }
  });
}
