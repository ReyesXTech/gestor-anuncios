// Providers view: full CRUD + read-only profile modal.

import { api } from "../api.js";
import { getState, setState } from "../state.js";
import { escapeHtml, copyToClipboard, formatDate } from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";
import { openModal, closeModal, confirmModal } from "../ui/modal.js";
import { openBulkDeleteFlow } from "./categories.js";

function parseLocalPhone(full) {
  if (!full) return "";
  const m = /^\+53(\d{8})$/.exec(full);
  return m ? m[1] : "";
}

// ---------------------------------------------------------------
// Cards
// ---------------------------------------------------------------
function cardHtml(p) {
  const count = p.listing_count || 0;
  const hasVoucher = !!(p.payment_voucher && p.payment_voucher.trim());
  const hasMessaging = !!(p.messaging_list && p.messaging_list.trim());

  const rows = [`<dt>Teléfono</dt><dd>${escapeHtml(p.phone)}</dd>`];
  if (p.business_hours) {
    rows.push(`<dt>Horario</dt><dd>${escapeHtml(p.business_hours)}</dd>`);
  }

  return `
    <article class="provider-card" data-provider-id="${p.id}">
      <div class="provider-card__header">
        <div>
          <h3 class="provider-card__name">${escapeHtml(p.name)}</h3>
          ${p.business_name ? `<div class="provider-card__business">${escapeHtml(p.business_name)}</div>` : ""}
        </div>
        <span class="badge badge--accent">${count} ${count === 1 ? "anuncio" : "anuncios"}</span>
      </div>

      <dl class="provider-card__meta">${rows.join("")}</dl>

      <div class="provider-card__actions">
        <button type="button" class="btn btn--sm" data-action="edit">Editar</button>
        <button type="button" class="btn btn--sm" data-action="voucher">
          Vale${hasVoucher ? "" : " (vacío)"}
        </button>
        <button type="button" class="btn btn--sm" data-action="messaging">
          Mensajería${hasMessaging ? "" : " (vacía)"}
        </button>
        ${count > 0 ? `<button type="button" class="btn btn--sm btn--danger" data-action="wipe" title="Eliminar todos sus anuncios">🗑️ Anuncios</button>` : ""}
        <button type="button" class="btn btn--sm btn--danger" data-action="delete">Eliminar</button>
      </div>
    </article>
  `;
}

function skeletonHtml() {
  return `<div class="providers-grid">${Array.from({ length: 3 })
    .map(
      () => `
      <div class="provider-card">
        <div class="skeleton" style="height:24px;width:60%;"></div>
        <div class="skeleton" style="height:16px;width:40%;"></div>
        <div class="skeleton" style="height:60px;"></div>
      </div>`
    )
    .join("")}</div>`;
}

function emptyHtml() {
  return `
    <div class="empty">
      <div class="empty__title">Sin proveedores</div>
      <div class="empty__hint">Crea uno con "+ Nuevo proveedor".</div>
    </div>`;
}

// ---------------------------------------------------------------
// Read-only profile modal
// ---------------------------------------------------------------
function openProviderProfile(provider) {
  const body = document.createElement("div");
  body.className = "profile";

  const count = provider.listing_count || 0;
  const header = `
    <div class="profile-header">
      <div class="profile-header__name">${escapeHtml(provider.name)}</div>
      ${
        provider.business_name
          ? `<div class="profile-header__biz">${escapeHtml(
              provider.business_name
            )}</div>`
          : ""
      }
      <div class="profile-header__badge">
        <span class="badge badge--accent">${count} ${
    count === 1 ? "anuncio" : "anuncios"
  }</span>
      </div>
    </div>
  `;

  const phone = `
    <div class="profile-section">
      <span class="profile-label">Teléfono</span>
      <span class="profile-value">${escapeHtml(provider.phone)}</span>
    </div>
  `;

  const extraPhonesBlock = (provider.extra_phones || []).length
    ? `<div class="profile-section">
        <span class="profile-label">Teléfonos adicionales</span>
        <span class="profile-value">${provider.extra_phones.map(escapeHtml).join(" · ")}</span>
      </div>`
    : "";

  const hours = provider.business_hours
    ? `<div class="profile-section">
        <span class="profile-label">Horario</span>
        <span class="profile-value">${escapeHtml(provider.business_hours)}</span>
      </div>`
    : "";

  const ratesLines = [];
  if (provider.cup_per_usd_override != null) {
    ratesLines.push(`1 USD = ${provider.cup_per_usd_override} CUP`);
  }
  if (provider.cup_per_mlc_override != null) {
    ratesLines.push(`1 MLC = ${provider.cup_per_mlc_override} CUP`);
  }
  if (provider.cup_per_eur_override != null) {
    ratesLines.push(`1 EUR = ${provider.cup_per_eur_override} CUP`);
  }
  const ratesBlock = ratesLines.length
    ? `<div class="profile-section">
        <span class="profile-label">Tasas propias</span>
        <pre class="profile-value--mono">${escapeHtml(ratesLines.join("\n"))}</pre>
        <span class="profile-copy-btn" style="font-size:var(--font-size-xs);color:var(--text-dim);">
          (Este proveedor usa tasas distintas a las generales)
        </span>
      </div>`
    : "";

  const notes = provider.notes
    ? `<div class="profile-section">
        <span class="profile-label">Notas</span>
        <span class="profile-value">${escapeHtml(provider.notes)}</span>
      </div>`
    : "";

  const vouchersBlock = (provider.vouchers || []).length
    ? `<div class="profile-section">
        <span class="profile-label">Vales (${provider.vouchers.length})</span>
        <div style="display:flex;flex-direction:column;gap:10px;">
          ${provider.vouchers.map((v) => `
            <div style="border:1px solid var(--border);border-radius:var(--radius);padding:10px;">
              <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:6px;">
                <strong>${escapeHtml(v.name)}</strong>
                <button type="button" class="btn btn--ghost btn--sm" data-copy-voucher-id="${v.id}">Copiar</button>
              </div>
              <pre class="profile-value--mono">${escapeHtml(v.content)}</pre>
            </div>
          `).join("")}
        </div>
      </div>`
    : "";

  const assetsBlock = provider.is_community
    ? (() => {
        const assets = provider.assets || [];
        const cats = (typeof getState === "function" ? getState().categories : null) || [];
        const catName = (cid) => {
          const c = cats.find((x) => x.id === cid);
          return c ? c.name : `Categoría #${cid}`;
        };
        if (!assets.length) {
          return `<div class="profile-section">
            <span class="profile-label">Proveedor comunidad</span>
            <p class="field__hint">No hay información por categoría cargada aún.</p>
          </div>`;
        }
        return `<div class="profile-section">
          <span class="profile-label">Información por categoría (comunidad)</span>
          <div style="display:flex;flex-direction:column;gap:8px;margin-top:6px;">
            ${assets.map((a) => `
              <details style="border:1px solid var(--border);border-radius:var(--radius);padding:0;overflow:hidden;">
                <summary style="cursor:pointer;padding:10px 14px;font-weight:600;background:var(--bg-elev-1);">
                  ${escapeHtml(catName(a.category_id))}
                </summary>
                <div style="padding:12px;">
                  ${a.messaging_list ? `<div style="margin-bottom:10px;">
                    <div style="font-size:11px;text-transform:uppercase;color:var(--text-muted);font-weight:600;margin-bottom:4px;">Mensajería</div>
                    <pre class="profile-value--mono" style="margin:0;">${escapeHtml(a.messaging_list)}</pre>
                  </div>` : ""}
                  ${a.notes ? `<div style="margin-bottom:10px;">
                    <div style="font-size:11px;text-transform:uppercase;color:var(--text-muted);font-weight:600;margin-bottom:4px;">Notas</div>
                    <pre class="profile-value--mono" style="margin:0;">${escapeHtml(a.notes)}</pre>
                  </div>` : ""}
                  <button type="button" class="btn btn--ghost btn--sm"
                          data-edit-asset-cat="${a.category_id}"
                          data-edit-asset-provider="${provider.id}">✎ Editar</button>
                </div>
              </details>
            `).join("")}
          </div>
        </div>`;
      })()
    : "";

  const messaging = provider.messaging_list
    ? `<div class="profile-section">
        <span class="profile-label">Lista de mensajería</span>
        <pre class="profile-value--mono" data-copy-source="messaging">${escapeHtml(
          provider.messaging_list
        )}</pre>
        <button type="button" class="btn btn--ghost btn--sm profile-copy-btn" data-copy-messaging>Copiar mensajería</button>
      </div>`
    : "";

  const created = provider.created_at
    ? `<div class="profile-section">
        <span class="profile-label">Creado</span>
        <span class="profile-value" style="color:var(--text-muted);font-size:var(--font-size-sm);">${escapeHtml(
          formatDate(provider.created_at)
        )}</span>
      </div>`
    : "";

  body.innerHTML =
    header + phone + extraPhonesBlock + hours + ratesBlock + notes
    + vouchersBlock + assetsBlock + messaging + created;

  const copyVoucherBtn = body.querySelector("[data-copy-voucher]");
  if (copyVoucherBtn) {
    copyVoucherBtn.addEventListener("click", async () => {
      const ok = await copyToClipboard(provider.payment_voucher || "");
      if (ok) toastSuccess("Vale copiado");
      else toastError("No se pudo copiar");
    });
  }
  const copyMsgBtn = body.querySelector("[data-copy-messaging]");
  if (copyMsgBtn) {
    copyMsgBtn.addEventListener("click", async () => {
      const ok = await copyToClipboard(provider.messaging_list || "");
      if (ok) toastSuccess("Mensajería copiada");
      else toastError("No se pudo copiar");
    });
  }

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";
  footer.style.flexWrap = "wrap";

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn btn--ghost";
  closeBtn.textContent = "Cerrar";
  closeBtn.addEventListener("click", () => closeModal());

  const editBtn = document.createElement("button");
  editBtn.type = "button";
  editBtn.className = "btn btn--ghost";
  editBtn.textContent = "Editar";
  editBtn.addEventListener("click", () => {
    closeModal();
    openProviderForm({
      provider,
      onSaved: () => window.dispatchEvent(new CustomEvent("refresh-providers")),
    });
  });

  const listingsBtn = document.createElement("button");
  listingsBtn.type = "button";
  listingsBtn.className = "btn btn--primary";
  listingsBtn.textContent = `Ver anuncios (${count})`;
  if (count === 0) {
    listingsBtn.disabled = true;
    listingsBtn.title = "Este proveedor no tiene anuncios";
  }
  listingsBtn.addEventListener("click", () => {
    closeModal();
    window.dispatchEvent(
      new CustomEvent("open-provider-listings", {
        detail: { id: provider.id, name: provider.name },
      })
    );
  });

  footer.appendChild(closeBtn);
  footer.appendChild(editBtn);
  // Wiring: copiar vouchers y editar assets

  body.querySelectorAll("[data-copy-voucher-id]").forEach((btn) => {

    btn.addEventListener("click", async () => {

      const vid = Number(btn.dataset.copyVoucherId);

      const v = (provider.vouchers || []).find((x) => x.id === vid);

      if (!v) return;

      const ok = await copyToClipboard(v.content);

      if (ok) toastSuccess(`Vale "${v.name}" copiado`);

      else toastError("No se pudo copiar");

    });

  });


  body.querySelectorAll("[data-edit-asset-cat]").forEach((btn) => {

    btn.addEventListener("click", () => {

      const cid = Number(btn.dataset.editAssetCat);

      const pid = Number(btn.dataset.editAssetProvider);

      const asset = (provider.assets || []).find((x) => x.category_id === cid);

      const details = btn.closest("details");

      const categoryName = details

        ? details.querySelector("summary").textContent.trim()

        : `Categoría #${cid}`;

      openAssetEditModal({

        providerId: pid,

        categoryId: cid,

        categoryName,

        current: asset,

        onSaved: () => {

          closeModal();

          window.dispatchEvent(new CustomEvent("open-provider-profile", { detail: { id: pid } }));

        },

      });

    });

  });

footer.appendChild(listingsBtn);

  openModal({
    title: provider.name,
    body,
    footer,
    className: "modal--narrow",
  });
}

// ---------------------------------------------------------------
// Edit/create form
// ---------------------------------------------------------------
function openAssetEditModal({ providerId, categoryId, categoryName, current, onSaved }) {
  const body = document.createElement("div");
  body.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:12px;">
      <div style="font-size:12px;color:var(--text-muted);">
        Categoría: <strong>${escapeHtml(categoryName)}</strong>
      </div>
      <div class="field">
        <label class="field__label" for="ae-messaging">Mensajería</label>
        <textarea class="textarea textarea--mono" id="ae-messaging" rows="4"
                  placeholder="Lugares y precios específicos de esta categoría.">${escapeHtml(current?.messaging_list || "")}</textarea>
      </div>
      <div class="field">
        <label class="field__label" for="ae-notes">Notas</label>
        <textarea class="textarea" id="ae-notes" rows="4"
                  placeholder="Protocolos, reglas, instrucciones para esta categoría.">${escapeHtml(current?.notes || "")}</textarea>
      </div>
      <p class="field__error" id="ae-error" style="display:none;"></p>
    </div>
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
  saveBtn.textContent = "Guardar";

  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title: "Editar info de categoría",
    body,
    footer,
    onMount: () => {
      saveBtn.addEventListener("click", async () => {
        const errEl = body.querySelector("#ae-error");
        errEl.style.display = "none";
        const messaging_list = body.querySelector("#ae-messaging").value.trim() || null;
        const notes = body.querySelector("#ae-notes").value.trim() || null;
        try {
          await api.upsertProviderAsset(providerId, categoryId, { messaging_list, notes });
          toastSuccess("Info guardada");
          if (onSaved) await onSaved();
          else closeModal();
        } catch (err) {
          saveBtn.disabled = false;
          errEl.textContent = err.message || String(err);
          errEl.style.display = "block";
        }
      });
    },
  });
}


function openProviderForm({ provider = null, onSaved } = {}) {
  const isEdit = !!provider;
  const initialLocalPhone = isEdit ? parseLocalPhone(provider.phone) : "";
  const initialUsdOverride = provider?.cup_per_usd_override ?? "";
  const initialMlcOverride = provider?.cup_per_mlc_override ?? "";
  const initialEurOverride = provider?.cup_per_eur_override ?? "";

  const body = document.createElement("div");
  body.innerHTML = `
    <form id="provider-form" style="display:flex;flex-direction:column;gap:12px;">
      <div class="field">
        <label class="field__label" for="pf-name">Nombre del proveedor *</label>
        <input class="input" id="pf-name" maxlength="200"
               value="${escapeHtml(provider?.name || "")}" />
      </div>

      <div class="field">
        <label class="field__label" for="pf-business">Nombre del negocio</label>
        <input class="input" id="pf-business" maxlength="200"
               value="${escapeHtml(provider?.business_name || "")}" />
      </div>

      <div class="field">
        <label class="field__label" for="pf-phone">Teléfono *</label>
        <div class="phone-group">
          <span class="phone-group__prefix">+53</span>
          <input class="phone-group__input" id="pf-phone" inputmode="numeric"
                 maxlength="8" placeholder="8 dígitos"
                 value="${escapeHtml(initialLocalPhone)}" />
        </div>
        <span class="field__hint">8 dígitos, sin el prefijo.</span>
      </div>

      <div class="field">
        <label class="field__label">Teléfonos adicionales</label>
        <div id="pf-extra-phones" style="display:flex;flex-direction:column;gap:6px;"></div>
        <button type="button" class="btn btn--ghost btn--sm" id="pf-add-phone" style="align-self:flex-start;">+ Añadir teléfono</button>
      </div>

      <div class="field">
        <label class="field__label" for="pf-hours">Horario</label>
        <textarea class="textarea" id="pf-hours" rows="2">${escapeHtml(
          provider?.business_hours || ""
        )}</textarea>
      </div>

      <div class="field">
        <label class="field__label" for="pf-notes">Notas</label>
        <textarea class="textarea" id="pf-notes" rows="3">${escapeHtml(
          provider?.notes || ""
        )}</textarea>
      </div>

      <div class="field">
        <label class="field__label">Tasas propias (opcional)</label>
        <span class="field__hint" style="margin-bottom: 6px;">
          Si dejas un campo vacío, se usa la tasa general de la aplicación.
        </span>
        <div class="filters-inline">
          <div class="field">
            <label class="field__label" for="pf-cup-usd">1 USD en CUP</label>
            <input class="input" id="pf-cup-usd" type="number" min="0.000001" step="any"
                   inputmode="decimal" placeholder="—" value="${escapeHtml(String(initialUsdOverride))}" />
          </div>
          <div class="field">
            <label class="field__label" for="pf-cup-mlc">1 MLC en CUP</label>
            <input class="input" id="pf-cup-mlc" type="number" min="0.000001" step="any"
                   inputmode="decimal" placeholder="—" value="${escapeHtml(String(initialMlcOverride))}" />
          </div>
          <div class="field">
            <label class="field__label" for="pf-cup-eur">1 EUR en CUP</label>
            <input class="input" id="pf-cup-eur" type="number" min="0.000001" step="any"
                   inputmode="decimal" placeholder="—" value="${escapeHtml(String(initialEurOverride))}" />
          </div>
        </div>
      </div>
      <div class="field">
        <label style="display:flex;gap:8px;align-items:center;">
          <input type="checkbox" id="pf-is-community" ${provider?.is_community ? "checked" : ""}>
          <span>Es comunidad (vende en múltiples categorías)</span>
        </label>
        <span class="field__hint">Permite vales, notas y mensajería distintos por categoría.</span>
      </div>


      <div class="field">
        <label class="field__label" for="pf-voucher">Vale de pago</label>
        <textarea class="textarea textarea--mono" id="pf-voucher" rows="5"
                  placeholder="Nombre, precio, cantidad, producto...">${escapeHtml(
                    provider?.payment_voucher || ""
                  )}</textarea>
        <span class="field__hint">Formato libre. Se mantiene tal cual. Opcional.</span>
      </div>

      <div class="field">
        <label class="field__label" for="pf-messaging">Lista de mensajería</label>
        <textarea class="textarea textarea--mono" id="pf-messaging" rows="5"
                  placeholder="Lugar y precio por cada lugar...">${escapeHtml(
                    provider?.messaging_list || ""
                  )}</textarea>
        <span class="field__hint">Se usa por defecto en los anuncios. Opcional.</span>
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
  saveBtn.textContent = isEdit ? "Guardar cambios" : "Crear proveedor";

  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title: isEdit ? "Editar proveedor" : "Nuevo proveedor",
    body,
    footer,
    onMount: (wrapper) => {
      const form = wrapper.querySelector("#provider-form");
      const phoneInput = form.querySelector("#pf-phone");
      phoneInput.addEventListener("input", () => {
        phoneInput.value = phoneInput.value.replace(/\D/g, "").slice(0, 8);
      });

      const extraBox = form.querySelector("#pf-extra-phones");
      const addBtn = form.querySelector("#pf-add-phone");
      const extraPhones = (provider?.extra_phones || []).map((p) => p.replace(/^\+53/, ""));
      const renderExtras = () => {
        extraBox.innerHTML = "";
        extraPhones.forEach((digits, idx) => {
          const row = document.createElement("div");
          row.style.display = "flex";
          row.style.gap = "6px";
          row.style.alignItems = "center";
          row.innerHTML = `
            <div class="phone-group" style="flex:1;">
              <span class="phone-group__prefix">+53</span>
              <input class="phone-group__input" data-idx="${idx}" inputmode="numeric" maxlength="8" value="${escapeHtml(digits)}" />
            </div>
            <button type="button" class="btn btn--danger btn--sm" data-rm="${idx}">✕</button>
          `;
          row.querySelector("[data-idx]").addEventListener("input", (ev) => {
            extraPhones[idx] = ev.target.value.replace(/\D/g, "").slice(0, 8);
          });
          row.querySelector("[data-rm]").addEventListener("click", () => {
            extraPhones.splice(idx, 1);
            renderExtras();
          });
          extraBox.appendChild(row);
        });
      };
      renderExtras();
      addBtn.addEventListener("click", () => {
        extraPhones.push("");
        renderExtras();
      });

      setTimeout(() => form.querySelector("#pf-name").focus(), 30);

      saveBtn.addEventListener("click", async () => {
        const errEl = form.querySelector("#pf-error");
        errEl.style.display = "none";

        const name = form.querySelector("#pf-name").value.trim();
        const businessName = form.querySelector("#pf-business").value.trim();
        const digits = phoneInput.value.replace(/\D/g, "");
        const hours = form.querySelector("#pf-hours").value.trim();
        const notes = form.querySelector("#pf-notes").value.trim();
        const voucherRaw = form.querySelector("#pf-voucher").value;
        const messagingRaw = form.querySelector("#pf-messaging").value;
        const usdOverrideRaw = form.querySelector("#pf-cup-usd").value.trim();
        const mlcOverrideRaw = form.querySelector("#pf-cup-mlc").value.trim();
        const eurOverrideRaw = form.querySelector("#pf-cup-eur").value.trim();

        if (!name) {
          errEl.textContent = "El nombre del proveedor es obligatorio";
          errEl.style.display = "block";
          return;
        }
        if (digits.length !== 8) {
          errEl.textContent = "El teléfono debe tener 8 dígitos";
          errEl.style.display = "block";
          return;
        }

        const overrides = {};
        for (const [key, raw, label] of [
          ["cup_per_usd_override", usdOverrideRaw, "USD"],
          ["cup_per_mlc_override", mlcOverrideRaw, "MLC"],
          ["cup_per_eur_override", eurOverrideRaw, "EUR"],
        ]) {
          if (raw === "") {
            overrides[key] = null;
          } else {
            const n = Number(raw);
            if (!Number.isFinite(n) || n <= 0) {
              errEl.textContent = `La tasa de ${label} debe ser mayor que 0`;
              errEl.style.display = "block";
              return;
            }
            overrides[key] = n;
          }
        }

        const payload = {
          name,
          business_name: businessName || null,
          phone: "+53" + digits,
          business_hours: hours || null,
          notes: notes || null,
          payment_voucher: voucherRaw.trim() ? voucherRaw : null,
          messaging_list: messagingRaw.trim() ? messagingRaw : null,
          extra_phones: extraPhones.filter((d) => d.length === 8).map((d) => "+53" + d),
          ...overrides,
        
          is_community: form.querySelector("#pf-is-community")?.checked || false,};

        saveBtn.disabled = true;
        const orig = saveBtn.innerHTML;
        saveBtn.innerHTML = '<span class="spinner"></span> Guardando…';

        try {
          if (isEdit) {
            await api.updateProvider(provider.id, payload);
            toastSuccess("Proveedor actualizado");
          } else {
            await api.createProvider(payload);
            toastSuccess("Proveedor creado");
          }
          window.dispatchEvent(new CustomEvent("refresh-providers"));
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

// ---------------------------------------------------------------
// Quick text modal (voucher / messaging)
// ---------------------------------------------------------------
function openTextModal({ title, value, placeholder, onSave }) {
  const body = document.createElement("div");
  body.style.display = "flex";
  body.style.flexDirection = "column";
  body.style.gap = "12px";

  const ta = document.createElement("textarea");
  ta.className = "textarea textarea--mono";
  ta.rows = 14;
  ta.placeholder = placeholder || "";
  ta.value = value || "";
  ta.style.minHeight = "260px";

  const hint = document.createElement("span");
  hint.className = "field__hint";
  hint.textContent = "Se guarda tal cual, con saltos de línea y espacios.";

  body.appendChild(ta);
  body.appendChild(hint);

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";
  footer.style.flexWrap = "wrap";

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "btn btn--ghost";
  copyBtn.textContent = "Copiar";
  copyBtn.addEventListener("click", async () => {
    const ok = await copyToClipboard(ta.value);
    if (ok) toastSuccess("Copiado al portapapeles");
    else toastError("No se pudo copiar");
  });

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn btn--ghost";
  cancelBtn.textContent = "Cancelar";
  cancelBtn.addEventListener("click", () => closeModal());

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "btn btn--primary";
  saveBtn.textContent = "Guardar";

  footer.appendChild(copyBtn);
  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title,
    body,
    footer,
    className: "modal--wide",
    onMount: () => setTimeout(() => ta.focus(), 30),
  });

  saveBtn.addEventListener("click", async () => {
    saveBtn.disabled = true;
    const orig = saveBtn.innerHTML;
    saveBtn.innerHTML = '<span class="spinner"></span> Guardando…';
    try {
      await onSave(ta.value);
      closeModal();
    } catch (err) {
      saveBtn.disabled = false;
      saveBtn.innerHTML = orig;
      toastError(err.message || "No se pudo guardar");
    }
  });
}

// ---------------------------------------------------------------
// Delete
// ---------------------------------------------------------------
function openDeleteModal(provider, onDeleted) {
  let deleteListings = false;

  const extra = document.createElement("div");
  if ((provider.listing_count || 0) > 0) {
    const label = document.createElement("label");
    label.style.display = "flex";
    label.style.alignItems = "center";
    label.style.gap = "8px";
    label.style.marginTop = "12px";
    label.style.cursor = "pointer";
    label.style.userSelect = "none";
    label.style.fontSize = "var(--font-size-sm)";

    const cb = document.createElement("input");
    cb.type = "checkbox";
    cb.addEventListener("change", () => {
      deleteListings = cb.checked;
    });

    const span = document.createElement("span");
    span.textContent = `Eliminar también sus ${provider.listing_count} anuncio(s)`;
    span.style.color = "var(--danger)";

    label.appendChild(cb);
    label.appendChild(span);
    extra.appendChild(label);
  }

  confirmModal({
    title: "Eliminar proveedor",
    message:
      `¿Eliminar a "${provider.name}"? ` +
      (provider.listing_count > 0
        ? "Los anuncios asociados quedarán huérfanos a menos que marques la casilla."
        : ""),
    confirmText: "Eliminar",
    danger: true,
    extra,
  }).then(async (confirmed) => {
    if (!confirmed) return;
    try {
      await api.deleteProvider(provider.id, deleteListings);
      toastSuccess("Proveedor eliminado");
      window.dispatchEvent(new CustomEvent("refresh-providers"));
      window.dispatchEvent(new CustomEvent("refresh-listings"));
      if (onDeleted) await onDeleted();
    } catch (err) {
      toastError("No se pudo eliminar: " + err.message);
    }
  });
}

// ---------------------------------------------------------------
// Mount
// ---------------------------------------------------------------
export async function mount(root) {
  root.innerHTML = `
    <div class="view-header">
      <div class="view-header__top">
        <h2 class="view-header__title">
          Proveedores
          <span class="badge badge--accent" id="providers-count" style="margin-left:8px;font-size:14px;padding:4px 12px;">…</span>
        </h2>
        <div class="view-header__actions">
          <button class="btn btn--primary" id="providers-new">+ Nuevo proveedor</button>
        </div>
      </div>
    </div>
    <div id="providers-list"></div>
  `;

  root.querySelector("#providers-new").addEventListener("click", () => {
    openProviderForm({ provider: null, onSaved: () => reload(root) });
  });

  await reload(root);

  // Pending profile request (came from a listing detail)
  const pendingId = getState()._pendingProviderProfile;
  if (pendingId) {
    setState({ _pendingProviderProfile: null });
    const card = root.querySelector(
      `.provider-card[data-provider-id="${pendingId}"]`
    );
    if (card) card.click();
  }
}

async function reload(root) {
  const container = root.querySelector("#providers-list");
  if (!container) return;
  container.innerHTML = skeletonHtml();

  let providers;
  try {
    providers = await api.listProviders();
  } catch (err) {
    container.innerHTML = `
      <div class="empty">
        <div class="empty__title">Error al cargar proveedores</div>
        <div class="empty__hint">${escapeHtml(err.message || String(err))}</div>
      </div>`;
    return;
  }

  // Actualizar el badge del título con el total fijo
  const badge = root.querySelector("#providers-count");
  if (badge) badge.textContent = String(providers.length);

  if (providers.length === 0) {
    container.innerHTML = emptyHtml();
    return;
  }

  container.innerHTML = `<div class="providers-grid">${providers
    .map(cardHtml)
    .join("")}</div>`;

  container.querySelectorAll(".provider-card").forEach((card) => {
    const id = Number(card.dataset.providerId);
    const provider = providers.find((p) => p.id === id);
    if (!provider) return;

    // Card click opens the read-only profile (unless an action button was hit)
    card.addEventListener("click", (e) => {
      if (e.target.closest(".provider-card__actions")) return;
      openProviderProfile(provider);
    });

    card
      .querySelector('[data-action="edit"]')
      .addEventListener("click", () =>
        openProviderForm({ provider, onSaved: () => reload(root) })
      );

    card
      .querySelector('[data-action="voucher"]')
      .addEventListener("click", () =>
        openTextModal({
          title: `Vale de pago — ${provider.name}`,
          value: provider.payment_voucher,
          placeholder: "Nombre, precio, cantidad, producto...",
          onSave: async (text) => {
            await api.updateProviderVoucher(provider.id, text || null);
            toastSuccess("Vale guardado");
            await reload(root);
          },
        })
      );

    card
      .querySelector('[data-action="messaging"]')
      .addEventListener("click", () =>
        openTextModal({
          title: `Lista de mensajería — ${provider.name}`,
          value: provider.messaging_list,
          placeholder: "Lugar y precio por cada lugar...",
          onSave: async (text) => {
            await api.updateProviderMessaging(provider.id, text || null);
            toastSuccess("Mensajería guardada");
            await reload(root);
          },
        })
      );

    card
      .querySelector('[data-action="wipe"]')
      ?.addEventListener("click", async (e) => {
        e.stopPropagation();
        const ok = await openBulkDeleteFlow({
          kind: "provider",
          entityId: provider.id,
          entityName: provider.name,
          expectedCount: provider.listing_count,
        });
        if (ok) {
          // Refrescar la lista tras borrar
          window.dispatchEvent(new CustomEvent("refresh-listings"));
          await reload(root);
        }
      });

    card
      .querySelector('[data-action="delete"]')
      .addEventListener("click", () =>
        openDeleteModal(provider, () => reload(root))
      );
  });
}
