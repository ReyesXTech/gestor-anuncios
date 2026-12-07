// Publication view: Facebook pages + category → page mapping.

import { api } from "../api.js";
import { getState, setState } from "../state.js";
import { escapeHtml } from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";
import { openModal, closeModal, confirmModal } from "../ui/modal.js";


export async function mount(root) {
  root.innerHTML = `<div class="empty"><div class="empty__title">Cargando publicación…</div></div>`;
  await reloadAndRender(root);
}

async function reloadAndRender(root) {
  try {
    const [pages, categories] = await Promise.all([
      api.listFacebookPages(),
      api.listCategories(),
    ]);
    setState({ facebookPages: pages, categories });
    render(root);
  } catch (err) {
    root.innerHTML = `
      <div class="empty">
        <div class="empty__title">No se pudo cargar Publicación</div>
        <div class="empty__hint">${escapeHtml(err.message || String(err))}</div>
      </div>`;
  }
}

function render(root) {
  const pages = getState().facebookPages || [];
  const categories = getState().categories || [];
  const defaultPage = pages.find((p) => p.is_default);

  root.innerHTML = `
    <div class="publication-view">
      <div class="publication-intro">
        <div>
          <h2 class="publication-title">Publicación en Facebook</h2>
          <p class="publication-subtitle">
            Configura tus páginas y decide en cuál se publica cada categoría.
            ${defaultPage
              ? `Si una categoría no tiene página, se usa <strong>${escapeHtml(defaultPage.name)}</strong>.`
              : "No hay página predeterminada: los anuncios sin página se omitirán."}
          </p>
        </div>
        <button type="button" class="btn btn--primary" id="pub-add-page">+ Nueva página</button>
      </div>

      <section class="publication-section">
        <div class="publication-section__head">
          <h3>Páginas</h3>
          <span class="badge badge--accent">${pages.length}</span>
        </div>
        <div id="pub-pages">
          ${pages.length ? pages.map(pageRowHtml).join("") : emptyPagesHtml()}
        </div>
      </section>

      <section class="publication-section">
        <div class="publication-section__head">
          <h3>Asignación por categoría</h3>
          <span class="badge">${categories.length}</span>
        </div>
        <p class="field__hint" style="margin:0 0 var(--space-3);">
          Cada anuncio se publica en la página de su categoría. Si no tiene,
          se usa la predeterminada. Si tampoco hay, se omite.
        </p>
        <div id="pub-mapping">
          ${categories.length ? categories.map((c) => mappingRowHtml(c, pages)).join("") : emptyCategoriesHtml()}
        </div>
      </section>
    </div>
  `;

  root.querySelector("#pub-add-page")?.addEventListener("click", () => {
    openPageForm({ page: null, onSaved: () => reloadAndRender(root) });
  });

  root.querySelectorAll("[data-page-action]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = Number(btn.closest("[data-page-id]")?.dataset.pageId);
      const page = pages.find((p) => p.id === id);
      if (!page) return;
      const action = btn.dataset.pageAction;

      if (action === "edit") {
        openPageForm({ page, onSaved: () => reloadAndRender(root) });
        return;
      }

      if (action === "default") {
        try {
          await api.updateFacebookPage(page.id, {
            name: page.name,
            url: page.url,
            is_active: true,
            is_default: true,
            sort_order: page.sort_order,
          });
          toastSuccess(`Predeterminada: ${page.name}`);
          await reloadAndRender(root);
        } catch (err) {
          toastError("No se pudo cambiar la predeterminada: " + err.message);
        }
        return;
      }

      if (action === "delete") {
        const ok = await confirmModal({
          title: "Eliminar página",
          message: `¿Eliminar "${page.name}"? Las categorías que la usen quedarán sin página.`,
          confirmText: "Eliminar",
          danger: true,
        });
        if (!ok) return;
        try {
          await api.deleteFacebookPage(page.id);
          toastSuccess("Página eliminada");
          await reloadAndRender(root);
        } catch (err) {
          toastError("No se pudo eliminar: " + err.message);
        }
      }
    });
  });

  root.querySelectorAll("[data-map-category]").forEach((select) => {
    select.addEventListener("change", async () => {
      const categoryId = Number(select.dataset.mapCategory);
      const value = select.value ? Number(select.value) : null;
      select.disabled = true;
      try {
        await api.setCategoryFacebookPage(categoryId, value);
        toastSuccess("Asignación guardada");
        await reloadAndRender(root);
      } catch (err) {
        toastError("No se pudo asignar: " + err.message);
        select.disabled = false;
      }
    });
  });
}

function pageRowHtml(page) {
  const badges = [
    page.is_default ? `<span class="badge badge--accent">Predeterminada</span>` : "",
    !page.is_active ? `<span class="badge badge--danger">Inactiva</span>` : "",
  ].filter(Boolean).join(" ");

  const meta = [
    page.url ? escapeHtml(page.url) : "Sin URL",
    `${page.category_count} categoría${page.category_count === 1 ? "" : "s"}`,
  ].join(" · ");

  return `
    <div class="pub-page" data-page-id="${page.id}">
      <div class="pub-page__info">
        <div class="pub-page__name">${escapeHtml(page.name)}</div>
        <div class="pub-page__meta">${meta}</div>
        ${badges ? `<div class="pub-page__badges">${badges}</div>` : ""}
      </div>
      <div class="pub-page__actions">
        ${page.is_default ? "" : `<button type="button" class="btn btn--sm" data-page-action="default">★ Hacer predeterminada</button>`}
        <button type="button" class="btn btn--sm" data-page-action="edit">Editar</button>
        <button type="button" class="btn btn--sm btn--danger" data-page-action="delete">Eliminar</button>
      </div>
    </div>
  `;
}

function mappingRowHtml(category, pages) {
  const selected = category.facebook_page?.id ?? "";
  const options = [
    `<option value="">Sin página (usar predeterminada)</option>`,
    ...pages.map((p) => `
      <option value="${p.id}" ${p.id === selected ? "selected" : ""}>
        ${escapeHtml(p.name)}${p.is_active ? "" : " (inactiva)"}
      </option>`),
  ].join("");

  return `
    <div class="pub-map-row">
      <div class="pub-map-row__info">
        <div class="pub-map-row__name">${escapeHtml(category.name)}</div>
        <div class="pub-map-row__slug">${escapeHtml(category.slug)}</div>
      </div>
      <select class="input pub-map-row__select" data-map-category="${category.id}">
        ${options}
      </select>
    </div>
  `;
}

function emptyPagesHtml() {
  return `
    <div class="empty" style="padding:var(--space-5) 0;">
      <div class="empty__title">Sin páginas configuradas</div>
      <div class="empty__hint">
        Añade el nombre exacto de tu página de Facebook. Sin páginas no se publicará nada.
      </div>
    </div>`;
}

function emptyCategoriesHtml() {
  return `<div class="empty" style="padding:var(--space-4) 0;">
    <div class="empty__hint">No hay categorías. Créalas desde Anuncios.</div>
  </div>`;
}

function openPageForm({ page = null, onSaved } = {}) {
  const isEdit = !!page;
  const body = document.createElement("div");
  body.innerHTML = `
    <form id="pf-form" style="display:flex;flex-direction:column;gap:14px;">
      <div class="field">
        <label class="field__label" for="pf-name">Nombre exacto en Facebook *</label>
        <input class="input" id="pf-name" maxlength="200"
               placeholder="Ej: Venta de Casas - Ventas JR"
               value="${escapeHtml(page?.name || "")}" />
        <span class="field__hint">Debe coincidir exactamente con el nombre que muestra Facebook.</span>
      </div>

      <div class="field">
        <label class="field__label" for="pf-url">URL (opcional)</label>
        <input class="input" id="pf-url" maxlength="500"
               placeholder="https://facebook.com/tu-pagina"
               value="${escapeHtml(page?.url || "")}" />
      </div>

      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="pf-order">Orden</label>
          <input type="number" class="input" id="pf-order" step="1"
                 value="${page?.sort_order ?? 0}" />
        </div>
        <div class="field" style="justify-content:flex-end;">
          <label class="field__label" style="display:flex;align-items:center;gap:8px;">
            <input type="checkbox" id="pf-active" ${page?.is_active !== false ? "checked" : ""} />
            Activa
          </label>
          <label class="field__label" style="display:flex;align-items:center;gap:8px;">
            <input type="checkbox" id="pf-default" ${page?.is_default ? "checked" : ""} />
            Predeterminada
          </label>
        </div>
      </div>

      <p class="field__error" id="pf-error" style="display:none;"></p>
    </form>
  `;

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn btn--ghost";
  cancelBtn.textContent = "Cancelar";
  cancelBtn.addEventListener("click", () => closeModal());

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "btn btn--primary";
  saveBtn.textContent = isEdit ? "Guardar cambios" : "Crear página";

  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title: isEdit ? "Editar página de Facebook" : "Nueva página de Facebook",
    body,
    footer,
    onMount: (wrapper) => {
      const form = wrapper.querySelector("#pf-form");
      const fName = form.querySelector("#pf-name");
      const fUrl = form.querySelector("#pf-url");
      const fOrder = form.querySelector("#pf-order");
      const fActive = form.querySelector("#pf-active");
      const fDefault = form.querySelector("#pf-default");
      const errEl = form.querySelector("#pf-error");

      setTimeout(() => fName.focus(), 30);

      fDefault.addEventListener("change", () => {
        if (fDefault.checked) fActive.checked = true;
      });

      saveBtn.addEventListener("click", async () => {
        errEl.style.display = "none";
        const name = fName.value.trim();
        if (!name) {
          errEl.textContent = "El nombre es obligatorio";
          errEl.style.display = "block";
          return;
        }
        if (fDefault.checked && !fActive.checked) {
          errEl.textContent = "La página predeterminada debe estar activa";
          errEl.style.display = "block";
          return;
        }

        const payload = {
          name,
          url: fUrl.value.trim() || null,
          sort_order: Number(fOrder.value) || 0,
          is_active: fActive.checked,
          is_default: fDefault.checked,
        };

        saveBtn.disabled = true;
        const original = saveBtn.innerHTML;
        saveBtn.innerHTML = '<span class="spinner"></span> Guardando…';

        try {
          if (isEdit) {
            await api.updateFacebookPage(page.id, payload);
            toastSuccess("Página actualizada");
          } else {
            await api.createFacebookPage(payload);
            toastSuccess("Página creada");
          }
          closeModal();
          if (onSaved) await onSaved();
        } catch (err) {
          saveBtn.disabled = false;
          saveBtn.innerHTML = original;
          errEl.textContent = err.message || String(err);
          errEl.style.display = "block";
        }
      });
    },
  });
}
