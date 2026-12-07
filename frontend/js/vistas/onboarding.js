// Self-service onboarding: workspace, pages, categories and first listing.

import { api } from "../api.js";
import { setState } from "../state.js";
import { escapeHtml } from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";


export async function mount(root, { status, onDone, onSkip } = {}) {
  let current = status;

  const reload = async () => {
    const [nextStatus, pages, categories, settings] = await Promise.all([
      api.getOnboardingStatus(),
      api.listFacebookPages(),
      api.listCategories(),
      api.getTenantSettings(),
    ]);
    current = nextStatus;
    setState({ facebookPages: pages, categories, tenantSettings: settings });
    render(pages, categories, settings);
  };

  const progress = () => {
    const core = current.steps.filter((s) =>
      ["workspace", "pages", "categories", "listings"].includes(s.key)
    );
    return `${core.filter((s) => s.done).length}/${core.length}`;
  };

  const render = (pages, categories, settings) => {
    root.innerHTML = `
      <div class="onboarding-view">
        <div class="onboarding-head">
          <div>
            <div class="onboarding-kicker">Primeros pasos</div>
            <h2 class="onboarding-title">Configura tu workspace</h2>
            <p class="onboarding-subtitle">
              Deja listo lo mínimo para publicar. Puedes cambiarlo después.
            </p>
          </div>
          <span class="badge badge--accent">${progress()}</span>
        </div>

        <section class="onboarding-card">
          <div class="onboarding-card__head">
            <h3>1. Datos del workspace</h3>
            ${current.steps.find((s) => s.key === "workspace")?.done ? '<span class="badge">OK</span>' : ""}
          </div>
          <div class="onboarding-grid">
            <div class="field">
              <label class="field__label" for="ob-name">Nombre</label>
              <input class="input" id="ob-name" maxlength="200"
                     value="${escapeHtml(settings.name)}" />
            </div>
            <div class="field">
              <label class="field__label" for="ob-currency">Moneda</label>
              <select class="input" id="ob-currency">
                ${["CUP", "USD", "MLC", "EUR"].map((c) => `
                  <option value="${c}" ${settings.currency === c ? "selected" : ""}>${c}</option>
                `).join("")}
              </select>
            </div>
            <div class="field">
              <label class="field__label" for="ob-timezone">Zona horaria</label>
              <input class="input" id="ob-timezone" maxlength="60"
                     value="${escapeHtml(settings.timezone)}" />
            </div>
          </div>
          <button type="button" class="btn btn--primary" id="ob-save-settings">Guardar datos</button>
        </section>

        <section class="onboarding-card">
          <div class="onboarding-card__head">
            <h3>2. Páginas de Facebook</h3>
            <span class="badge">${pages.length}</span>
          </div>
          <p class="field__hint" style="margin:0 0 var(--space-3);">
            El nombre debe coincidir exactamente con el de Facebook.
          </p>
          <div class="onboarding-list">
            ${pages.length ? pages.map((p) => `
              <div class="onboarding-row">
                <div>
                  <div class="onboarding-row__name">${escapeHtml(p.name)}</div>
                  <div class="onboarding-row__meta">
                    ${p.is_default ? "Predeterminada · " : ""}${p.category_count} categoría(s)
                  </div>
                </div>
                ${p.is_default ? '<span class="badge badge--accent">Predeterminada</span>' : `
                  <button type="button" class="btn btn--sm" data-ob-default="${p.id}">Hacer predeterminada</button>
                `}
              </div>
            `).join("") : `<div class="empty__hint">Añade tu primera página abajo.</div>`}
          </div>
          <div class="onboarding-inline">
            <input class="input" id="ob-page-name" maxlength="200" placeholder="Nombre exacto de la página" />
            <input class="input" id="ob-page-url" maxlength="500" placeholder="URL (opcional)" />
            <button type="button" class="btn btn--primary" id="ob-add-page">Añadir página</button>
          </div>
        </section>

        <section class="onboarding-card">
          <div class="onboarding-card__head">
            <h3>3. Categorías</h3>
            <span class="badge">${categories.length}</span>
          </div>
          <div class="onboarding-list">
            ${categories.length ? categories.slice(0, 8).map((c) => `
              <div class="onboarding-row">
                <div class="onboarding-row__name">${escapeHtml(c.name)}</div>
                <div class="onboarding-row__meta">${escapeHtml(c.slug)}</div>
              </div>
            `).join("") : `<div class="empty__hint">No hay categorías todavía.</div>`}
          </div>
          <div class="onboarding-inline">
            <input class="input" id="ob-cat-name" maxlength="100" placeholder="Nueva categoría" />
            <button type="button" class="btn" id="ob-add-category">Añadir</button>
            <button type="button" class="btn btn--ghost" id="ob-seed-categories">Usar sugeridas</button>
          </div>
        </section>

        <section class="onboarding-card">
          <div class="onboarding-card__head">
            <h3>4. Primer anuncio</h3>
            ${current.counts.listings > 0 ? '<span class="badge">OK</span>' : ""}
          </div>
          <p class="field__hint" style="margin:0 0 var(--space-3);">
            Crea tu primer anuncio con fotos, precio y categoría. Después podrás publicarlo en Facebook.
          </p>
          <div class="onboarding-actions">
            <button type="button" class="btn btn--primary" id="ob-finish">
              ${current.counts.listings > 0 ? "Finalizar" : "Finalizar y crear anuncio"}
            </button>
            <button type="button" class="btn btn--ghost" id="ob-skip">Saltar por ahora</button>
          </div>
        </section>
      </div>
    `;

    bind(pages, categories, settings);
  };

  const bind = (pages, categories) => {
    root.querySelector("#ob-save-settings")?.addEventListener("click", async () => {
      try {
        await api.updateTenantSettings({
          name: root.querySelector("#ob-name").value.trim(),
          currency: root.querySelector("#ob-currency").value,
          timezone: root.querySelector("#ob-timezone").value.trim(),
        });
        toastSuccess("Workspace actualizado");
        await reload();
      } catch (err) {
        toastError("No se pudo guardar: " + err.message);
      }
    });

    root.querySelector("#ob-add-page")?.addEventListener("click", async () => {
      const name = root.querySelector("#ob-page-name").value.trim();
      if (!name) return toastError("El nombre de la página es obligatorio");
      try {
        await api.createFacebookPage({
          name,
          url: root.querySelector("#ob-page-url").value.trim() || null,
          is_default: pages.length === 0,
          is_active: true,
          sort_order: 0,
        });
        toastSuccess("Página añadida");
        await reload();
      } catch (err) {
        toastError("No se pudo añadir: " + err.message);
      }
    });

    root.querySelectorAll("[data-ob-default]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const page = pages.find((p) => String(p.id) === btn.dataset.obDefault);
        if (!page) return;
        try {
          await api.updateFacebookPage(page.id, {
            name: page.name,
            url: page.url,
            is_active: true,
            is_default: true,
            sort_order: page.sort_order,
          });
          toastSuccess("Página predeterminada actualizada");
          await reload();
        } catch (err) {
          toastError("No se pudo actualizar: " + err.message);
        }
      });
    });

    root.querySelector("#ob-add-category")?.addEventListener("click", async () => {
      const name = root.querySelector("#ob-cat-name").value.trim();
      if (!name) return toastError("Escribe un nombre");
      try {
        await api.createCategory({ name, color: null, description: null, sort_order: 0 });
        toastSuccess("Categoría añadida");
        await reload();
      } catch (err) {
        toastError("No se pudo añadir: " + err.message);
      }
    });

    root.querySelector("#ob-seed-categories")?.addEventListener("click", async () => {
      try {
        const res = await api.seedOnboardingCategories();
        toastSuccess(
          res.created.length
            ? `Creadas: ${res.created.join(", ")}`
            : "Las categorías sugeridas ya existían"
        );
        await reload();
      } catch (err) {
        toastError("No se pudieron crear: " + err.message);
      }
    });

    root.querySelector("#ob-finish")?.addEventListener("click", async () => {
      try {
        await api.completeOnboarding();
        if (onDone) onDone({ openListingForm: current.counts.listings === 0 });
      } catch (err) {
        toastError("No se pudo finalizar: " + err.message);
      }
    });

    root.querySelector("#ob-skip")?.addEventListener("click", async () => {
      try {
        await api.completeOnboarding();
      } catch (_err) {
        // Si falla la marca, igualmente se puede entrar.
      }
      if (onSkip) onSkip();
    });
  };

  try {
    await reload();
  } catch (err) {
    root.innerHTML = `<div class="empty"><div class="empty__title">No se pudo cargar el onboarding</div>
      <div class="empty__hint">${escapeHtml(err.message)}</div></div>`;
  }
}
