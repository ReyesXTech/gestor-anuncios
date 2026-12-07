// Superadmin: workspace status and limits.

import { api } from "../api.js";
import { escapeHtml } from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";


export async function mount(root) {
  const reload = async () => {
    const tenants = await api.adminListTenants();
    render(root, tenants, reload);
  };
  try {
    await reload();
  } catch (err) {
    root.innerHTML = `<div class="empty"><div class="empty__title">No se pudo cargar el panel admin</div>
      <div class="empty__hint">${escapeHtml(err.message)}</div></div>`;
  }
}

function render(root, tenants, reload) {
  root.innerHTML = `
    <div class="onboarding-view">
      <div class="onboarding-head">
        <div>
          <div class="onboarding-kicker">Plataforma</div>
          <h2 class="onboarding-title">Superadmin</h2>
          <p class="onboarding-subtitle">
            Límites y estado por workspace. Los cambios se auditan.
          </p>
        </div>
        <button type="button" class="btn" id="admin-refresh">Actualizar</button>
      </div>

      <section class="onboarding-card">
        <div class="onboarding-card__head"><h3>Workspaces</h3><span class="badge">${tenants.length}</span></div>
        <div class="onboarding-list">
          ${tenants.map(tenantRowHtml).join("")}
        </div>
      </section>
    </div>
  `;
  root.querySelector("#admin-refresh")?.addEventListener("click", () => reload());

  root.querySelectorAll("[data-save-limits]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.saveLimits;
      const row = btn.closest("[data-tenant-row]");
      try {
        await api.adminUpdateLimits(id, {
          plan_code: row.querySelector("[data-plan]").value.trim() || null,
          max_jobs_day: Number(row.querySelector("[data-jobs-day]").value) || 0,
          max_jobs_month: Number(row.querySelector("[data-jobs-month]").value) || 0,
        });
        toastSuccess("Límites guardados");
        await reload();
      } catch (err) {
        toastError("No se pudo guardar: " + err.message);
      }
    });
  });

  root.querySelectorAll("[data-toggle-status]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.dataset.toggleStatus;
      const next = btn.dataset.nextStatus;
      try {
        await api.adminUpdateStatus(id, next);
        toastSuccess(`Workspace ${next}`);
        await reload();
      } catch (err) {
        toastError("No se pudo cambiar el estado: " + err.message);
      }
    });
  });
}

function tenantRowHtml(t) {
  const suspended = t.status === "suspended" || t.status === "cancelled";
  return `
    <div class="onboarding-row" data-tenant-row="${t.id}" style="align-items:flex-start;">
      <div style="flex:1;min-width:0;">
        <div class="onboarding-row__name">
          ${escapeHtml(t.name)}
          <span class="badge" style="margin-left:6px;">${escapeHtml(t.status)}</span>
        </div>
        <div class="onboarding-row__meta">${escapeHtml(t.slug)} · plan ${escapeHtml(t.plan_code)}</div>
        <div class="onboarding-inline" style="margin-top:8px;">
          <input class="input" data-plan value="${escapeHtml(t.plan_code)}" placeholder="plan" style="max-width:100px;" />
          <input class="input" data-jobs-day type="number" min="0"
                 value="${Number(t.limits_json?.max_jobs_day ?? 100)}" style="max-width:100px;" title="Jobs/día" />
          <input class="input" data-jobs-month type="number" min="0"
                 value="${Number(t.limits_json?.max_jobs_month ?? 2000)}" style="max-width:120px;" title="Jobs/mes" />
          <button type="button" class="btn btn--sm" data-save-limits="${t.id}">Guardar</button>
          <button type="button" class="btn btn--sm ${suspended ? "" : "btn--danger"}"
                  data-toggle-status="${t.id}" data-next-status="${suspended ? "active" : "suspended"}">
            ${suspended ? "Activar" : "Suspender"}
          </button>
        </div>
      </div>
    </div>
  `;
}
