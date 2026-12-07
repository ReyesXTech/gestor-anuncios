// Categories manager: list, create, edit, delete.

import { api } from "../api.js";
import { setState, getState } from "../state.js";
import { escapeHtml } from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";
import { openModal, closeModal, confirmModal } from "../ui/modal.js";


// ============================================================
// Manager modal
// ============================================================
export async function openCategoriesManager(onChanged) {
  await reloadState();
  renderManager(onChanged);
}

async function reloadState() {
  try {
    const categories = await api.listCategories();
    setState({ categories });
    return categories;
  } catch (err) {
    toastError("No se pudieron cargar las categorías: " + err.message);
    return [];
  }
}

function renderManager(onChanged) {
  const categories = getState().categories || [];

  const body = document.createElement("div");
  body.className = "category-manager";

  if (categories.length === 0) {
    body.innerHTML = `
      <div class="sales-empty">
        <div class="empty__title">Sin categorías</div>
        <div class="empty__hint">Crea la primera con "+ Nueva categoría".</div>
      </div>`;
  } else {
    body.innerHTML = categories.map(categoryRowHtml).join("");
  }

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";
  footer.style.justifyContent = "space-between";
  footer.style.width = "100%";

  const newBtn = document.createElement("button");
  newBtn.type = "button";
  newBtn.className = "btn btn--primary";
  newBtn.textContent = "+ Nueva categoría";
  newBtn.addEventListener("click", () => {
    closeModal();
    openCategoryForm({
      category: null,
      onSaved: async () => {
        await reloadState();
        renderManager(onChanged);
        if (onChanged) await onChanged();
      },
    });
  });

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn btn--ghost";
  closeBtn.textContent = "Cerrar";
  closeBtn.addEventListener("click", () => closeModal());

  footer.appendChild(newBtn);
  footer.appendChild(closeBtn);

  openModal({
    title: "Categorías",
    body,
    footer,
    className: "modal--wide",
    onMount: (wrapper) => {
      let draggedEl = null;
      wrapper.querySelectorAll("[data-cat-id]").forEach((row) => {
        const id = Number(row.dataset.catId);
        const category = categories.find((c) => c.id === id);
        if (!category) return;

        row.querySelector('[data-action="edit"]')?.addEventListener("click", (e) => {
          e.stopPropagation();
          closeModal();
          openCategoryForm({
            category,
            onSaved: async () => {
              await reloadState();
              renderManager(onChanged);
              if (onChanged) await onChanged();
            },
          });
        });

        // ── Drag & drop con live preview ──
        row.draggable = true;
        row.style.cursor = "grab";

        row.addEventListener("dragstart", (e) => {
          draggedEl = row;
          row.classList.add("dragging");
          e.dataTransfer.effectAllowed = "move";
          e.dataTransfer.setData("text/plain", String(id));
        });

        row.addEventListener("dragend", () => {
          row.classList.remove("dragging");
          draggedEl = null;
        });

        row.addEventListener("dragover", (e) => {
          e.preventDefault();
          if (!draggedEl || draggedEl === row) return;
          e.dataTransfer.dropEffect = "move";
          const rect = row.getBoundingClientRect();
          const after = (e.clientY - rect.top) > rect.height / 2;
          const container = row.parentElement;
          if (after) {
            if (row.nextSibling !== draggedEl) {
              container.insertBefore(draggedEl, row.nextSibling);
            }
          } else {
            if (draggedEl.nextSibling !== row) {
              container.insertBefore(draggedEl, row);
            }
          }
        });

        row.addEventListener("drop", async (e) => {
          e.preventDefault();
          if (!draggedEl) return;
          const container = row.parentElement;
          const newOrder = Array.from(container.querySelectorAll("[data-cat-id]"))
            .map((r, idx) => ({ id: Number(r.dataset.catId), sort_order: (idx + 1) * 10 }));
          try {
            await api.reorderCategories(newOrder);
            const cats = await api.listCategories();
            setState({ categories: cats });
            toastSuccess("Orden actualizado");
          } catch (err) {
            toastError("No se pudo reordenar: " + err.message);
          }
          draggedEl = null;
        });


        // ─── 🗑️  Eliminar todos los anuncios de esta categoría ───
        row.querySelector('[data-action="wipe"]')?.addEventListener("click", async (e) => {
          e.stopPropagation();
          closeModal();
          const ok = await openBulkDeleteFlow({
            kind: "category",
            entityId: category.id,
            entityName: category.name,
            expectedCount: category.listing_count,
          });
          if (ok) {
            await reloadState();
            renderManager(onChanged);
            if (onChanged) await onChanged();
          } else {
            // Si canceló, volver a abrir el manager
            renderManager(onChanged);
          }
        });

        row.querySelector('[data-action="delete"]')?.addEventListener("click", async (e) => {
          e.stopPropagation();
          closeModal();
          const ok = await confirmModal({
            title: "Eliminar categoría",
            message: `¿Eliminar "${category.name}"? ${
              category.listing_count > 0
                ? `${category.listing_count} anuncio${category.listing_count === 1 ? "" : "s"} quedarán sin categoría.`
                : "No hay anuncios asignados a esta categoría."
            }`,
            confirmText: "Eliminar",
            danger: true,
          });
          if (!ok) {
            renderManager(onChanged);
            return;
          }
          try {
            await api.deleteCategory(category.id);
            toastSuccess("Categoría eliminada");
            await reloadState();
            renderManager(onChanged);
            if (onChanged) await onChanged();
          } catch (err) {
            toastError("No se pudo eliminar: " + err.message);
            renderManager(onChanged);
          }
        });
      });
    },
  });
}

function categoryRowHtml(cat) {
  const color = cat.color || "#90a4ae";
  const count = cat.listing_count || 0;
  const countLabel = count === 0
    ? "Sin anuncios"
    : `${count} anuncio${count === 1 ? "" : "s"}`;

  return `
    <div class="category-row" data-cat-id="${cat.id}">
      <span class="category-row__dot" style="background:${escapeHtml(color)};"></span>
      <div class="category-row__info">
        <div class="category-row__name">${escapeHtml(cat.name)}</div>
        <div class="category-row__slug">${escapeHtml(cat.slug)}</div>
      </div>
      <span class="category-row__count">${escapeHtml(countLabel)}</span>
      <div class="category-row__actions">
        <button type="button" class="btn btn--ghost" data-action="edit" title="Editar">✎</button>
        ${count > 0 ? `<button type="button" class="btn btn--danger" data-action="wipe" title="Eliminar todos los anuncios">🗑️</button>` : ""}
        <button type="button" class="btn btn--danger" data-action="delete" title="Eliminar categoría">✕</button>
      </div>
    </div>
  `;
}


// ============================================================
// Form modal (create / edit)
// ============================================================
function openCategoryForm({ category = null, onSaved } = {}) {
  const isEdit = !!category;

  const initialColor = category?.color || "#1e88e5";

  const body = document.createElement("div");
  body.innerHTML = `
    <form id="cf-form" style="display:flex;flex-direction:column;gap:14px;">
      <div class="field">
        <label class="field__label" for="cf-name">Nombre *</label>
        <input class="input" id="cf-name" maxlength="100"
               value="${escapeHtml(category?.name || "")}" />
      </div>

      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="cf-color">Color</label>
          <div style="display:flex;align-items:center;gap:8px;">
            <input type="color" id="cf-color" class="category-form-color"
                   value="${escapeHtml(initialColor)}" />
            <input type="text" class="input" id="cf-color-text" maxlength="7"
                   placeholder="#rrggbb" value="${escapeHtml(initialColor)}"
                   style="flex:1;font-family:var(--font-mono);" />
          </div>
          <span class="field__hint">Formato hex de 7 caracteres: #RRGGBB</span>
        </div>

        <div class="field">
          <label class="field__label" for="cf-order">Orden</label>
          <input type="number" class="input" id="cf-order" step="1"
                 inputmode="numeric" value="${category?.sort_order ?? 0}" />
          <span class="field__hint">Menor número = primero.</span>
        </div>
      </div>

      <div class="field">
        <label class="field__label" for="cf-desc">Descripción</label>
        <textarea class="textarea" id="cf-desc" rows="2" maxlength="300">${escapeHtml(category?.description || "")}</textarea>
      </div>

      <p class="field__error" id="cf-error" style="display:none;"></p>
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
  saveBtn.textContent = isEdit ? "Guardar cambios" : "Crear categoría";

  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title: isEdit ? "Editar categoría" : "Nueva categoría",
    body,
    footer,
    onMount: (wrapper) => {
      const form = wrapper.querySelector("#cf-form");
      const fName = form.querySelector("#cf-name");
      const fColor = form.querySelector("#cf-color");
      const fColorText = form.querySelector("#cf-color-text");
      const fOrder = form.querySelector("#cf-order");
      const fDesc = form.querySelector("#cf-desc");
      const errEl = form.querySelector("#cf-error");

      // Keep color picker and text input in sync
      fColor.addEventListener("input", () => {
        fColorText.value = fColor.value;
      });
      fColorText.addEventListener("input", () => {
        const v = fColorText.value.trim();
        if (/^#[0-9a-fA-F]{6}$/.test(v)) {
          fColor.value = v;
        }
      });

      setTimeout(() => fName.focus(), 30);

      saveBtn.addEventListener("click", async () => {
        errEl.style.display = "none";

        const name = fName.value.trim();
        if (!name) {
          errEl.textContent = "El nombre es obligatorio";
          errEl.style.display = "block";
          return;
        }

        let color = fColorText.value.trim() || null;
        if (color !== null && !/^#[0-9a-fA-F]{6}$/.test(color)) {
          errEl.textContent = "El color debe ser formato #RRGGBB (7 caracteres)";
          errEl.style.display = "block";
          return;
        }

        const sortOrder = Number(fOrder.value) || 0;
        const description = fDesc.value.trim() || null;

        const payload = {
          name,
          color,
          description,
          sort_order: sortOrder,
        };

        saveBtn.disabled = true;
        const orig = saveBtn.innerHTML;
        saveBtn.innerHTML = '<span class="spinner"></span> Guardando…';

        try {
          if (isEdit) {
            await api.updateCategory(category.id, payload);
            toastSuccess("Categoría actualizada");
          } else {
            await api.createCategory(payload);
            toastSuccess("Categoría creada");
          }
          closeModal();
          if (onSaved) await onSaved();
        } catch (err) {
          saveBtn.disabled = false;
          saveBtn.innerHTML = orig;
          errEl.textContent = err.message || String(err);
          errEl.style.display = "block";
        }
      });
    },
  });
}

// ════════════════════════════════════════════════════════════════
// Bulk delete: eliminar todos los anuncios de una categoría / proveedor
// ════════════════════════════════════════════════════════════════
export async function openBulkDeleteFlow({ kind, entityId, entityName, expectedCount }) {
    // ── 1) Dry-run: pide previsualización al backend ──
    let preview;
    try {
      preview = await api.bulkDeleteListings({
        [kind === "category" ? "category_id" : "provider_id"]: entityId,
        dry_run: true,
      });
    } catch (err) {
      toastError("No se pudo obtener el preview: " + err.message);
      return false;
    }

    if (!preview.affected_count) {
      toastInfo("Esta " + (kind === "category" ? "categoría" : "proveedor") + " no tiene anuncios.");
      return false;
    }

    const confirmed = await openBulkDeleteConfirmModal({
      kind, entityName, preview,
    });
    if (!confirmed) return false;

    // ── 2) Ejecución ──
    return await runBulkDelete(kind, entityId, entityName, preview);
}


function openBulkDeleteConfirmModal({ kind, entityName, preview }) {
    return new Promise((resolve) => {
      const tipo = kind === "category" ? "categoría" : "proveedor";
      const palabraClave = entityName.trim();
      const n = preview.affected_count;

      const body = document.createElement("div");
      body.style.cssText = "display:flex;flex-direction:column;gap:14px;";
      body.innerHTML = `
        <p style="margin:0;color:var(--text);">
          Vas a eliminar <strong>${n} anuncio${n === 1 ? "" : "s"}</strong> de la ${tipo}
          <strong>${escapeHtml(entityName)}</strong>.
        </p>
        <div style="padding:10px 14px;background:var(--bg-elev-1);border-radius:var(--radius);border-left:3px solid var(--danger);font-size:14px;line-height:1.6;">
          <div>🖼️ Se borrarán <strong>${preview.image_count}</strong> imágenes (BD + disco)</div>
          ${preview.variant_count ? `<div>📋 Se borrarán <strong>${preview.variant_count}</strong> variantes</div>` : ""}
          ${preview.commission_rate_count ? `<div>💰 Se borrarán <strong>${preview.commission_rate_count}</strong> comisiones por moneda</div>` : ""}
          <div>🧾 Las <strong>ventas asociadas NO se borran</strong> (quedan sin enlace al anuncio)</div>
        </div>
        <p style="margin:0;color:var(--danger);font-weight:600;">⚠️ Esta acción es irreversible.</p>
        <div class="field">
          <label class="field__label">Escribe <code style="background:var(--bg-elev-1);padding:2px 6px;border-radius:4px;">${escapeHtml(palabraClave)}</code> para confirmar</label>
          <input type="text" class="input" id="bd-confirm-input"
                 placeholder="${escapeHtml(palabraClave)}" autocomplete="off" />
        </div>
      `;

      const footer = document.createElement("div");
      footer.style.cssText = "display:flex;gap:12px;";

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "btn btn--ghost";
      cancelBtn.textContent = "Cancelar";
      cancelBtn.addEventListener("click", () => { closeModal(); resolve(false); });

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "btn btn--danger";
      deleteBtn.textContent = "Eliminar definitivamente";
      deleteBtn.disabled = true;

      footer.appendChild(cancelBtn);
      footer.appendChild(deleteBtn);

      openModal({
        title: `Eliminar anuncios de "${entityName}"`,
        body, footer, className: "modal--narrow",
        onMount: (wrapper) => {
          const input = wrapper.querySelector("#bd-confirm-input");
          input.addEventListener("input", () => {
            deleteBtn.disabled = input.value.trim() !== palabraClave;
          });
          input.addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !deleteBtn.disabled) deleteBtn.click();
          });
          setTimeout(() => input.focus(), 50);

          deleteBtn.addEventListener("click", () => {
            if (input.value.trim() !== palabraClave) return;
            closeModal();
            resolve(true);
          });
        },
        onClose: () => resolve(false),
      });
    });
}


async function runBulkDelete(kind, entityId, entityName, preview) {
    const body = document.createElement("div");
    body.style.cssText = "display:flex;flex-direction:column;gap:14px;";
    body.innerHTML = `
      <div id="bd-status" style="font-weight:600;">Eliminando ${preview.affected_count} anuncios…</div>
      <div class="spinner" style="align-self:center;margin:12px 0;"></div>
      <p style="margin:0;color:var(--text-muted);font-size:13px;">
        No cierres esta ventana.
      </p>
    `;

    openModal({
      title: `Eliminando anuncios de "${entityName}"`,
      body, className: "modal--narrow",
    });

    try {
      const r = await api.bulkDeleteListings({
        [kind === "category" ? "category_id" : "provider_id"]: entityId,
        dry_run: false,
      });
      closeModal();
      toastSuccess(`✓ ${r.deleted} anuncios, ${r.images_deleted} imágenes eliminadas.`);
      return true;
    } catch (err) {
      closeModal();
      toastError("Error durante la eliminación: " + err.message);
      return false;
    }
}
