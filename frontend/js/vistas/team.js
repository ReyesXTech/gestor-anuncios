// Team: members, roles and invitations.

import { api } from "../api.js";
import { getState } from "../state.js";
import { copyToClipboard, escapeHtml, formatDate } from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";
import { confirmModal } from "../ui/modal.js";


export async function mount(root) {
  const role = getState().role;
  const canManage = role === "owner" || role === "admin";

  const reload = async () => {
    const [members, invitations, audit] = await Promise.all([
      api.listMembers(),
      canManage ? api.listInvitations() : Promise.resolve([]),
      canManage ? api.listAudit({ limit: 15 }) : Promise.resolve([]),
    ]);
    render(members, invitations, audit, canManage);
  };

  const render = (members, invitations, audit, canManage) => {
    root.innerHTML = `
      <div class="onboarding-view">
        <div class="onboarding-head">
          <div>
            <div class="onboarding-kicker">Workspace</div>
            <h2 class="onboarding-title">Equipo</h2>
            <p class="onboarding-subtitle">
              Invita a tu equipo y define qué puede hacer cada persona.
            </p>
          </div>
          <span class="badge badge--accent">${members.length} miembro(s)</span>
        </div>

        <section class="onboarding-card">
          <div class="onboarding-card__head"><h3>Miembros</h3></div>
          <div class="onboarding-list">
            ${members.map((m) => memberRowHtml(m, canManage, role)).join("")}
          </div>
        </section>

        ${canManage ? `
        <section class="onboarding-card">
          <div class="onboarding-card__head"><h3>Invitar</h3></div>
          <div class="onboarding-inline">
            <input class="input" id="team-email" type="email" placeholder="email@ejemplo.com" />
            <select class="input" id="team-role">
              <option value="operator">Operador</option>
              <option value="admin">Admin</option>
              <option value="viewer">Solo lectura</option>
            </select>
            <button type="button" class="btn btn--primary" id="team-invite">Crear invitación</button>
          </div>
          <p class="field__hint" style="margin-top:var(--space-2);">
            Se genera un enlace para compartir. El envío automático por email queda para la siguiente fase.
          </p>
          <div id="team-invite-result"></div>
        </section>

        <section class="onboarding-card">
          <div class="onboarding-card__head">
            <h3>Invitaciones pendientes</h3>
            <span class="badge">${invitations.length}</span>
          </div>
          <div class="onboarding-list">
            ${invitations.length ? invitations.map((inv) => `
              <div class="onboarding-row">
                <div>
                  <div class="onboarding-row__name">${escapeHtml(inv.email)}</div>
                  <div class="onboarding-row__meta">
                    ${escapeHtml(inv.role)} · expira ${escapeHtml(formatDate(inv.expires_at))}
                  </div>
                </div>
                <button type="button" class="btn btn--sm btn--danger"
                        data-revoke-invitation="${inv.id}">Revocar</button>
              </div>
            `).join("") : `<div class="empty__hint">No hay invitaciones pendientes.</div>`}
          </div>
        </section>

        <section class="onboarding-card">
          <div class="onboarding-card__head">
            <h3>Actividad reciente</h3>
            <span class="badge">${audit.length}</span>
          </div>
          <div class="onboarding-list">
            ${audit.length ? audit.map((a) => `
              <div class="onboarding-row">
                <div>
                  <div class="onboarding-row__name">${escapeHtml(a.action)}</div>
                  <div class="onboarding-row__meta">
                    ${escapeHtml(a.entity || "")} ${escapeHtml(a.entity_id || "")}
                    ${a.payload_json && a.payload_json.email ? "· " + escapeHtml(a.payload_json.email) : ""}
                  </div>
                </div>
                <span class="onboarding-row__meta">${escapeHtml(formatDate(a.created_at))}</span>
              </div>
            `).join("") : `<div class="empty__hint">Sin actividad todavía.</div>`}
          </div>
        </section>` : ""}
      </div>
    `;

    bind(members, canManage);
  };

  const bind = (members, canManage) => {
    root.querySelectorAll("[data-member-role]").forEach((select) => {
      select.addEventListener("change", async () => {
        const userId = select.dataset.memberRole;
        select.disabled = true;
        try {
          await api.updateMemberRole(userId, select.value);
          toastSuccess("Rol actualizado");
        } catch (err) {
          toastError("No se pudo cambiar el rol: " + err.message);
        } finally {
          await reload();
        }
      });
    });

    root.querySelectorAll("[data-remove-member]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const userId = btn.dataset.removeMember;
        const member = members.find((m) => String(m.user_id) === userId);
        const ok = await confirmModal({
          title: "Eliminar miembro",
          message: `¿Quitar a ${member?.email || "este miembro"} del workspace?`,
          confirmText: "Quitar",
          danger: true,
        });
        if (!ok) return;
        try {
          await api.removeMember(userId);
          toastSuccess("Miembro eliminado");
          await reload();
        } catch (err) {
          toastError("No se pudo eliminar: " + err.message);
        }
      });
    });

    root.querySelector("#team-invite")?.addEventListener("click", async () => {
      const email = root.querySelector("#team-email").value.trim();
      const role = root.querySelector("#team-role").value;
      if (!email) return toastError("Escribe un email");
      try {
        const inv = await api.createInvitation({ email, role });
        const box = root.querySelector("#team-invite-result");
        box.innerHTML = `
          <div class="auth-notice" style="margin-top:var(--space-3);">
            <div>Invitación para <strong>${escapeHtml(inv.email)}</strong> (${escapeHtml(inv.role)}):</div>
            <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap;">
              <input class="input" readonly value="${escapeHtml(inv.invite_url)}" style="flex:1 1 260px;" />
              <button type="button" class="btn btn--sm" id="team-copy-invite">Copiar</button>
            </div>
          </div>`;
        box.querySelector("#team-copy-invite")?.addEventListener("click", async () => {
          const ok = await copyToClipboard(inv.invite_url);
          if (ok) toastSuccess("Enlace copiado");
          else toastError("No se pudo copiar");
        });
        await reload();
      } catch (err) {
        toastError("No se pudo invitar: " + err.message);
      }
    });

    root.querySelectorAll("[data-revoke-invitation]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api.revokeInvitation(btn.dataset.revokeInvitation);
          toastSuccess("Invitación revocada");
          await reload();
        } catch (err) {
          toastError("No se pudo revocar: " + err.message);
        }
      });
    });
  };

  try {
    await reload();
  } catch (err) {
    root.innerHTML = `<div class="empty"><div class="empty__title">No se pudo cargar el equipo</div>
      <div class="empty__hint">${escapeHtml(err.message)}</div></div>`;
  }
}

function memberRowHtml(m, canManage, myRole) {
  const isMe = m.user_id === getState().user?.id;
  const canEdit = canManage;
  return `
    <div class="onboarding-row">
      <div>
        <div class="onboarding-row__name">
          ${escapeHtml(m.full_name || m.email)}
          ${isMe ? '<span class="badge" style="margin-left:6px;">tú</span>' : ""}
        </div>
        <div class="onboarding-row__meta">${escapeHtml(m.email)}</div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        ${canEdit ? `
          <select class="input" data-member-role="${m.user_id}" style="min-width:130px;">
            ${["owner", "admin", "operator", "viewer"].map((r) => `
              <option value="${r}" ${m.role === r ? "selected" : ""}>${r}</option>
            `).join("")}
          </select>
          <button type="button" class="btn btn--sm btn--danger"
                  data-remove-member="${m.user_id}">Quitar</button>
        ` : `<span class="badge">${escapeHtml(m.role)}</span>`}
      </div>
    </div>
  `;
}
