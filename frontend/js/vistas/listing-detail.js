// Sale form, detail modal and delete confirmation for listings.

import { api } from "../api.js";
import { getState } from "../state.js";
import {
  escapeHtml,
  formatDate,
  formatMoney,
  copyToClipboard,
} from "../utils.js";
import { toastSuccess, toastError, toastInfo } from "../ui/toast.js";
import { openModal, closeModal, confirmModal } from "../ui/modal.js";
import { PM_LABELS } from "./listing-utils.js";
import { openListingForm } from "./listing-form.js";

export function openSaleForm({ listing, onSaved } = {}) {
  // Mode A: listing has commission -> freeze it from the listing.
  // Mode B: listing has NO commission -> the user sells above listing price;
  //         the difference is the profit.
  const now = new Date();
  const defaultDateStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;

  const paymentOptions = (listing.payment_methods || [])
    .map((pm) => `<option value="${pm}">${escapeHtml(PM_LABELS[pm] || pm)}</option>`)
    .join("");

  const hasCommission =
    !!listing.commission_type && listing.commission_value != null;
  const isPercentage = listing.commission_type === "percentage";
  const commissionText = listing.commission_text || "";
  const commissionCurrency = listing.commission_currency || "";
  const basePriceNum = Number(listing.price);

  const priceBlock = hasCommission
    ? `
      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="sf-price-cur">Moneda del precio *</label>
          <select class="select" id="sf-price-cur" ${isPercentage ? "disabled" : ""}>
            ${["CUP", "USD", "MLC", "EUR"].map((c) =>
              `<option value="${c}" ${c === listing.price_currency ? "selected" : ""}>${c}</option>`
            ).join("")}
          </select>
        </div>
        <div class="field">
          <label class="field__label">Comisión (del anuncio)</label>
          <input type="text" class="input" value="${escapeHtml(commissionText)}" disabled />
          <span class="field__hint">Se copia del anuncio y queda fija.</span>
        </div>
        <div class="field">
          <label class="field__label">Moneda de la comisión</label>
          <input type="text" class="input" value="${escapeHtml(commissionCurrency)}" disabled />
        </div>
      </div>
    `
    : `
      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="sf-price-cur">Moneda del precio *</label>
          <select class="select" id="sf-price-cur">
            ${["CUP", "USD", "MLC", "EUR"].map((c) =>
              `<option value="${c}" ${c === listing.price_currency ? "selected" : ""}>${c}</option>`
            ).join("")}
          </select>
        </div>
        <div class="field">
          <label class="field__label">Precio del anuncio</label>
          <input type="text" class="input" value="${escapeHtml(formatMoney(listing.price, listing.price_currency))}" disabled />
          <span class="field__hint">Vende por encima. La diferencia es tu ganancia.</span>
        </div>
        <div class="field">
          <label class="field__label">Ganancia por unidad</label>
          <input type="text" class="input" id="sf-markup" value="—" disabled />
          <span class="field__hint">Se calcula automáticamente.</span>
        </div>
      </div>
    `;

  const body = document.createElement("div");
  body.innerHTML = `
    <form id="sf-form" style="display:flex;flex-direction:column;gap:14px;">
      <div class="detail-block" style="margin-bottom:0;">
        <div class="detail-block__label">Anuncio</div>
        <div class="detail-value">${escapeHtml(listing.title)}</div>
        ${
          listing.provider
            ? `<div class="detail-hint">${escapeHtml(listing.provider.name)}${
                listing.provider.business_name
                  ? ` — ${escapeHtml(listing.provider.business_name)}`
                  : ""
              }</div>`
            : ""
        }
      </div>

      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="sf-date">Fecha de venta *</label>
          <input type="date" class="input" id="sf-date" value="${defaultDateStr}" />
        </div>
        <div class="field">
          <label class="field__label" for="sf-qty">Cantidad *</label>
          <input type="number" class="input" id="sf-qty" min="1" step="1"
                 inputmode="numeric" value="1" />
        </div>
        <div class="field">
          <label class="field__label" for="sf-price">Precio unitario *</label>
          <input type="number" class="input" id="sf-price" min="0.01" step="any"
                 inputmode="decimal" value="${escapeHtml(String(listing.price))}" />
        </div>
      </div>

      ${priceBlock}

      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="sf-payment">Forma de pago</label>
          <select class="select" id="sf-payment">
            <option value="">— sin especificar —</option>
            ${paymentOptions}
          </select>
        </div>
        <div class="field">
          <label class="field__label" for="sf-status">Estado de cobro</label>
          <select class="select" id="sf-status">
            <option value="pending">Pendiente de cobro</option>
            <option value="collected">Cobrado</option>
          </select>
        </div>
      </div>

      <div class="field">
        <label class="field__label" for="sf-notes">Notas</label>
        <textarea class="textarea" id="sf-notes" rows="2"
                  placeholder="Cliente, condiciones, etc. (opcional)"></textarea>
      </div>

      <div class="profit-preview" id="sf-preview">
        <span class="profit-preview__label">Resumen de la venta</span>
        <span class="profit-preview__base" id="sf-preview-commission">—</span>
        <span class="profit-preview__native" id="sf-preview-revenue"></span>
      </div>

      <p class="field__error" id="sf-error" style="display:none;"></p>
    </form>
  `;

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";
  footer.style.flexWrap = "wrap";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn btn--ghost";
  cancelBtn.textContent = "Cancelar";
  cancelBtn.addEventListener("click", () => closeModal());

  const saveBtn = document.createElement("button");
  saveBtn.type = "button";
  saveBtn.className = "btn btn--primary";
  saveBtn.textContent = "Registrar venta";

  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title: "Registrar venta",
    body,
    footer,
    className: "modal--wide",
    onMount: (wrapper) => {
      const form = wrapper.querySelector("#sf-form");
      const fDate = form.querySelector("#sf-date");
      const fQty = form.querySelector("#sf-qty");
      const fPrice = form.querySelector("#sf-price");
      const fPriceCur = form.querySelector("#sf-price-cur");
      const fPayment = form.querySelector("#sf-payment");
      const fStatus = form.querySelector("#sf-status");
      const fNotes = form.querySelector("#sf-notes");
      const previewCommission = form.querySelector("#sf-preview-commission");
      const previewRevenue = form.querySelector("#sf-preview-revenue");
      const errEl = form.querySelector("#sf-error");
      const fMarkup = form.querySelector("#sf-markup");

      const round2 = (n) => Math.round(n * 100) / 100;

      const updatePreview = () => {
        const qty = Number(fQty.value);
        const price = Number(fPrice.value);
        if (
          !Number.isFinite(qty) ||
          !Number.isFinite(price) ||
          qty < 1 ||
          price <= 0
        ) {
          previewCommission.textContent = "—";
          previewRevenue.textContent = "";
          if (fMarkup) fMarkup.value = "—";
          return;
        }

        const revenue = price * qty;

        if (hasCommission) {
          const cv = Number(listing.commission_value);
          const commTotal = isPercentage
            ? (price * cv / 100) * qty
            : cv * qty;
          previewCommission.textContent = `Comisión: ${formatMoney(
            round2(commTotal),
            commissionCurrency
          )}`;
        } else {
          const markupPerUnit = price - basePriceNum;
          if (fMarkup) {
            fMarkup.value =
              markupPerUnit >= 0
                ? formatMoney(round2(markupPerUnit), fPriceCur.value)
                : "—";
          }
          previewCommission.textContent = `Ganancia: ${formatMoney(
            round2(markupPerUnit * qty),
            fPriceCur.value
          )}`;
        }

        previewRevenue.textContent = `Ingreso: ${formatMoney(
          round2(revenue),
          fPriceCur.value
        )}`;
      };

      [fQty, fPrice].forEach((el) =>
        el.addEventListener("input", updatePreview)
      );
      updatePreview();

      setTimeout(() => fQty.focus(), 30);

      saveBtn.addEventListener("click", async () => {
        errEl.style.display = "none";

        const dateStr = fDate.value;
        if (!dateStr) {
          errEl.textContent = "La fecha de venta es obligatoria";
          errEl.style.display = "block";
          return;
        }
        const [y, m, d] = dateStr.split("-").map(Number);
        const dt = new Date(y, m - 1, d, 12, 0, 0);
        const isoDate = dt.toISOString();

        const qty = Number(fQty.value);
        if (!Number.isInteger(qty) || qty < 1) {
          errEl.textContent = "La cantidad debe ser un entero mayor que 0";
          errEl.style.display = "block";
          return;
        }

        const price = Number(fPrice.value);
        if (!Number.isFinite(price) || price <= 0) {
          errEl.textContent = "El precio unitario debe ser mayor que 0";
          errEl.style.display = "block";
          return;
        }
        if (!hasCommission && price < basePriceNum) {
          errEl.textContent =
            "El precio de venta no puede ser menor al del anuncio (no tiene comisión)";
          errEl.style.display = "block";
          return;
        }

        const payload = {
          listing_id: listing.id,
          sale_date: isoDate,
          quantity: qty,
          unit_price: price,
          price_currency: fPriceCur.value,
          payment_method: fPayment.value || null,
          collection_status: fStatus.value,
          notes: fNotes.value.trim() || null,
        };

        saveBtn.disabled = true;
        const orig = saveBtn.innerHTML;
        saveBtn.innerHTML = '<span class="spinner"></span> Registrando…';

        try {
          await api.createSale(payload);
          toastSuccess("Venta registrada");
          closeModal();
          window.dispatchEvent(new CustomEvent("refresh-listings"));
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

export async function openDeleteListingModal(listing, onDeleted) {
  const ok = await confirmModal({
    title: "Eliminar anuncio",
    message: `¿Eliminar "${listing.title}"? Esta acción no se puede deshacer.`,
    confirmText: "Eliminar",
    danger: true,
  });
  if (!ok) return;
  try {
    await api.deleteListing(listing.id);
    toastSuccess("Anuncio eliminado");
    window.dispatchEvent(new CustomEvent("refresh-listings"));
    if (onDeleted) await onDeleted();
  } catch (err) {
    toastError("No se pudo eliminar: " + err.message);
  }
}

export function salesSummaryHtml(l) {
  const count = l.sales_count || 0;
  if (count === 0) {
    return `
      <div class="detail-block">
        <div class="detail-block__label">Ventas</div>
        <div class="detail-hint" style="color:var(--text-dim);">
          Este anuncio todavía no se ha vendido.
        </div>
      </div>
    `;
  }

  const qty = l.sales_quantity_total || 0;
  const pendingCount = l.sales_pending_count || 0;
  const commissions = l.sales_commission || [];
  const pendingCommissions = l.sales_pending_commission || [];

  const commHtml = commissions.length
    ? commissions
        .map(
          (c) =>
            `<span class="badge badge--success">${escapeHtml(c.currency)} ${escapeHtml(
              formatMoney(c.total, c.currency)
            )}</span>`
        )
        .join(" ")
    : "—";

  const pendingHtml = pendingCommissions.length
    ? pendingCommissions
        .map(
          (c) =>
            `<span class="badge badge--warning">${escapeHtml(c.currency)} ${escapeHtml(
              formatMoney(c.total, c.currency)
            )}</span>`
        )
        .join(" ")
    : null;

  return `
    <div class="detail-block">
      <div class="detail-block__label">Ventas</div>
      <div class="detail-grid" style="margin-top:8px;">
        <div class="detail-block">
          <div class="detail-hint">Ventas registradas</div>
          <div class="detail-value" style="font-weight:600;">${count} · ${qty} unidad${qty === 1 ? "" : "es"}</div>
        </div>
        <div class="detail-block">
          <div class="detail-hint">Comisión acumulada</div>
          <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:4px;">${commHtml}</div>
        </div>
        ${pendingHtml ? `
        <div class="detail-block">
          <div class="detail-hint">Pendiente de cobro</div>
          <div style="display:flex;flex-wrap:wrap;gap:4px;margin-top:4px;">${pendingHtml}</div>
        </div>` : ""}
      </div>
      <button type="button" class="btn btn--ghost btn--sm" data-view-sales
              style="margin-top:8px;">
        Ver ventas de este anuncio →
      </button>
    </div>
  `;
}

export async function openListingDetail(listingId, onChanged) {
  const state = getState();
  let listing;
  try {
    listing = await api.getListing(listingId, state.baseCurrency);
  } catch (err) {
    toastError("No se pudo cargar el anuncio: " + err.message);
    return;
  }

  // Fetch full provider to show the voucher and the profile link.
  let providerFull = null;
  if (listing.provider?.id) {
    try {
      providerFull = await api.getProvider(listing.provider.id);
    } catch (err) {
      // ignore, still show what we have
    }
  }

  const images = listing.images || [];
  const totalImages = images.length;
  const fbImages = images.filter((i) => i.send_to_facebook !== false).length;

  const counterHtml = totalImages > 0
    ? `<div class="detail-gallery__counter">
         📷 ${totalImages} imagen${totalImages === 1 ? "" : "es"} ·
         <span style="color:var(--accent-2);">${fbImages} a Facebook</span>
         ${fbImages < totalImages ? ` · <span style="color:var(--text-muted);">${totalImages - fbImages} excluida${totalImages - fbImages === 1 ? "" : "s"}</span>` : ""}
       </div>`
    : "";

  const galleryHtml = totalImages
    ? `
      <div class="detail-gallery" id="detail-gallery">
        <div class="detail-gallery__main">
          <button type="button" class="detail-gallery__nav detail-gallery__nav--prev" data-gallery-prev aria-label="Anterior">‹</button>
          <img src="${escapeHtml(images[0].url)}" alt="" id="detail-main-img" data-img-idx="0" />
          <button type="button" class="detail-gallery__nav detail-gallery__nav--next" data-gallery-next aria-label="Siguiente">›</button>
          <div class="detail-gallery__badge" id="detail-gallery-badge">${
            images[0].send_to_facebook !== false
              ? '<span style="color:var(--accent-2);">✓ Facebook</span>'
              : '<span style="color:var(--warning);">✕ No publicar</span>'
          }</div>
        </div>
        ${counterHtml}
        ${
          totalImages > 1
            ? `<div class="detail-gallery__thumbs" id="detail-thumbs">${images
                .map(
                  (img, i) => `
                <button type="button" class="detail-gallery__thumb ${
                  i === 0 ? "is-active" : ""
                } ${img.send_to_facebook === false ? "detail-gallery__thumb--excluded" : ""}"
                        data-img-idx="${i}"
                        title="${img.send_to_facebook === false ? "No se enviará a Facebook" : "Se enviará a Facebook"}">
                  <img src="${escapeHtml(img.url)}" alt="" />
                  ${img.send_to_facebook === false ? '<span class="detail-gallery__thumb-icon">✕</span>' : ""}
                </button>`
                )
                .join("")}</div>`
            : ""
        }
      </div>`
    : "";

  // When there is NO commission but retail_price is set, the big number
  // is the retail price. Otherwise, price is the reference.
  const hasCommission = !!listing.commission_type && listing.native_profit !== null;
  const showRetailAsMain =
    !hasCommission && listing.retail_price !== null && listing.retail_price !== undefined;

  const mainPrice = showRetailAsMain ? listing.retail_price : listing.price;

  let priceHtml = `<div class="detail-price">${escapeHtml(
    formatMoney(mainPrice, listing.price_currency)
  )}</div>`;

  if (showRetailAsMain) {
    priceHtml += `<div class="detail-price__equiv">Precio del proveedor: ${escapeHtml(
      formatMoney(listing.price, listing.price_currency)
    )}</div>`;
  }

  // Focused equivalent: CUP shows USD; USD/MLC/EUR show CUP.
  if (listing.price_currency === "CUP") {
    if (listing.equivalent_to_usd !== null && listing.equivalent_to_usd !== undefined) {
      priceHtml += `<div class="detail-price__equiv">≈ ${escapeHtml(
        formatMoney(listing.equivalent_to_usd, "USD")
      )}</div>`;
    } else if (listing.missing_rate_for) {
      priceHtml += `<div class="detail-price__equiv detail-price__equiv--warn">Falta tasa de ${escapeHtml(
        listing.missing_rate_for
      )}</div>`;
    }
  } else {
    if (listing.equivalent_to_cup !== null && listing.equivalent_to_cup !== undefined) {
      priceHtml += `<div class="detail-price__equiv">≈ ${escapeHtml(
        formatMoney(listing.equivalent_to_cup, "CUP")
      )}${listing.used_provider_rates ? ' <span class="badge" style="margin-left:6px;font-size:10px;">tasa propia</span>' : ""}</div>`;
    } else if (listing.missing_rate_for) {
      priceHtml += `<div class="detail-price__equiv detail-price__equiv--warn">Falta tasa de ${escapeHtml(
        listing.missing_rate_for
      )}</div>`;
    }
  }

  let commissionHtml = "";
  if (listing.commission_type && listing.native_profit !== null) {
    // Commission mode
    commissionHtml = `
      <div class="detail-commission__label">${escapeHtml(
        listing.commission_text || ""
      )}</div>
      <div class="detail-commission__native">Nativa: ${escapeHtml(
        formatMoney(listing.native_profit, listing.commission_currency)
      )}</div>
    `;
    if (listing.base_profit !== null && listing.base_profit !== undefined) {
      commissionHtml += `<div class="detail-commission__base">💰 ${escapeHtml(
        formatMoney(listing.base_profit, listing.base_currency)
      )}</div>`;
    } else if (listing.missing_rate_for) {
      commissionHtml += `<div class="detail-commission__base detail-commission__base--warn">Falta tasa de ${escapeHtml(
        listing.missing_rate_for
      )}</div>`;
    }
  } else if (
    listing.retail_price !== null &&
    listing.retail_price !== undefined &&
    listing.retail_profit_per_unit !== null &&
    listing.retail_profit_per_unit !== undefined
  ) {
    // No commission, but retail price is set. Show markup per unit.
    const perUnit = listing.retail_profit_per_unit;
    const color = perUnit > 0 ? "detail-commission__base" : "detail-commission__base--warn";
    commissionHtml = `
      <div class="detail-commission__label">Margen por unidad</div>
      <div class="detail-commission__native">Precio al público − precio del proveedor</div>
      <div class="${color}">💵 ${escapeHtml(
        formatMoney(perUnit, listing.price_currency)
      )}</div>
    `;
  } else {
    // No commission and no retail price: prompt to define one.
    commissionHtml = `
      <div style="color:var(--warning);">Sin comisión</div>
      <div class="detail-hint">Añade un "Precio de venta al público" para ver el margen.</div>
    `;
  }

  const pmHtml = listing.payment_methods.length
    ? `<div class="chips">${listing.payment_methods
        .map(
          (pm) =>
            `<span class="chip chip--active">${escapeHtml(
              PM_LABELS[pm] || pm
            )}</span>`
        )
        .join("")}</div>`
    : `<span style="color:var(--text-dim);">—</span>`;

  let messagingHtml = `<span style="color:var(--text-dim);">Sin servicio de mensajería</span>`;
  if (listing.has_messaging) {
    const source =
      listing.messaging_source === "listing"
        ? "específica del anuncio"
        : listing.messaging_source === "provider"
        ? "del proveedor"
        : "";
    messagingHtml = `
      <div class="detail-messaging__status">${
        listing.messaging_included ? "✓ Incluida" : "De pago"
      }</div>
      ${
        listing.effective_messaging
          ? `<pre class="detail-pre">${escapeHtml(
              listing.effective_messaging
            )}</pre>`
          : `<span style="color:var(--text-dim);">Sin lista configurada</span>`
      }
      ${source ? `<div class="detail-hint">(${source})</div>` : ""}
    `;
  }

  let providerHtml = "";
  if (listing.orphan) {
    providerHtml = `<div class="detail-orphan">⚠ Proveedor eliminado</div>`;
  } else if (providerFull) {
    const hours = providerFull.business_hours
      ? `<div class="detail-provider-card__line">🕐 ${escapeHtml(
          providerFull.business_hours
        )}</div>`
      : "";
    const notes = providerFull.notes
      ? `<div class="detail-provider-card__notes">${escapeHtml(
          providerFull.notes
        )}</div>`
      : "";
    providerHtml = `
      <div class="detail-provider-card"
           data-provider-link="${providerFull.id}"
           role="button"
           tabindex="0"
           aria-label="Ver perfil del proveedor">
        <div class="detail-provider-card__head">
          <div>
            <div class="detail-provider-card__name">${escapeHtml(
              providerFull.name
            )}</div>
            ${
              providerFull.business_name
                ? `<div class="detail-provider-card__biz">${escapeHtml(
                    providerFull.business_name
                  )}</div>`
                : ""
            }
          </div>
          <span class="detail-provider-card__cta">Ver perfil →</span>
        </div>
        <div class="detail-provider-card__line">📞 ${escapeHtml(
          providerFull.phone
        )}</div>
        ${hours}
        ${notes}
      </div>
    `;
  } else if (listing.provider) {
    providerHtml = `<div class="detail-value">${escapeHtml(
      listing.provider.name
    )}</div>`;
  }

  const voucherHtml = providerFull?.payment_voucher
    ? `<div class="detail-block">
        <div class="detail-block__label">Vale de pago del proveedor</div>
        <pre class="detail-pre--voucher">${escapeHtml(
          providerFull.payment_voucher
        )}</pre>
      </div>`
    : "";

  // Detailed breakdown when there is NO commission but retail_price is set.
  const pricingBreakdownHtml =
    !hasCommission &&
    listing.retail_price !== null &&
    listing.retail_price !== undefined
      ? `
    <div class="detail-block">
      <div class="detail-block__label">Desglose de precio</div>
      <div class="detail-grid" style="margin-top:8px;">
        <div class="detail-block">
          <div class="detail-hint">Precio del proveedor</div>
          <div class="detail-value">${escapeHtml(
            formatMoney(listing.price, listing.price_currency)
          )}</div>
        </div>
        <div class="detail-block">
          <div class="detail-hint">Precio de venta al público</div>
          <div class="detail-value">${escapeHtml(
            formatMoney(listing.retail_price, listing.price_currency)
          )}</div>
        </div>
        <div class="detail-block">
          <div class="detail-hint">Margen por unidad</div>
          <div class="detail-value" style="color:var(--success);font-weight:600;">${escapeHtml(
            formatMoney(listing.retail_profit_per_unit || 0, listing.price_currency)
          )}</div>
        </div>
      </div>
    </div>
  `
      : "";

  const descriptionHtml = listing.description
    ? `<div class="detail-block">
        <div class="detail-block__label">Descripción</div>
        <p class="detail-description">${escapeHtml(listing.description)}</p>
      </div>`
    : "";

  const body = document.createElement("div");
  body.className = "detail";
  body.innerHTML = `
    ${galleryHtml}

    <div class="detail-hero">
      <div>
        <div class="detail-block__label">Precio</div>
        
        ${priceHtml}
      </div>
      <div>
        <div class="detail-block__label">Comisión / Ganancia</div>
        ${commissionHtml}
      </div>
    </div>

    ${pricingBreakdownHtml}

    ${(listing.commission_rates || []).length ? `
    <div class="detail-block">
      <div class="detail-block__label">Comisión por moneda</div>
      <div class="chips">
        ${listing.commission_rates.map((r) =>
          `<span class="chip">${escapeHtml(r.currency)}: ${escapeHtml(
            r.commission_type === "percentage"
              ? `${r.commission_value} %`
              : formatMoney(r.commission_value, r.currency)
          )}</span>`
        ).join("")}
      </div>
    </div>` : ""}

    ${(listing.variants || []).length ? `
    <div class="detail-block">
      <div class="detail-block__label">Variantes disponibles</div>
      <div style="display:flex;flex-direction:column;gap:6px;margin-top:6px;">
        ${listing.variants.map((v) => `
          <div style="display:flex;justify-content:space-between;gap:8px;padding:6px 10px;background:var(--bg-elev-1);border-radius:var(--radius-sm);">
            <span>${escapeHtml(v.name)}</span>
            <span style="text-align:right;">
              <span style="font-weight:600;">${escapeHtml(formatMoney(v.price, v.currency))}</span>
              ${v.stock != null ? `<span style="color:var(--text-muted);"> · ${v.stock} disp.</span>` : ""}
              ${v.commission_type ? `<br><span style="font-size:11px;color:var(--text-muted);">Comisión: ${v.commission_type === "percentage" ? `${v.commission_value} %` : formatMoney(v.commission_value, v.commission_currency)}</span>` : ""}
            </span>
          </div>
        `).join("")}
      </div>
    </div>` : ""}

    ${salesSummaryHtml(listing)}

    ${descriptionHtml}

    <div class="detail-grid">
      <div class="detail-block">
        <div class="detail-block__label">Números de contacto
          <button type="button" class="btn btn--ghost btn--sm" data-copy-field="telefonos" style="margin-left:6px;padding:2px 6px;" title="Copiar todos">📋</button>
        </div>
        <div class="detail-value">
          ${(() => {
            const all = [listing.contact_phone, ...(listing.extra_phones || [])]
              .filter(Boolean)
              .filter((v, i, a) => a.indexOf(v) === i);
            if (!all.length) return '<span style="color:var(--text-dim);">—</span>';
            return all.map((ph) => {
              const digits = ph.replace(/\D/g, "");
              const title = (listing.title || "").replace(/[\r\n]+/g, " ");
              const msg = encodeURIComponent(`Hola, me interesa: ${title}`);
              return `<div><a href="https://wa.me/${digits}?text=${msg}" target="_blank" rel="noopener" style="color:var(--accent-2);">${escapeHtml(ph)}</a></div>`;
            }).join("");
          })()}
        </div>
      </div>
      <div class="detail-block">
        <div class="detail-block__label">Formas de pago</div>
        <div>${pmHtml}</div>
      </div>
      <div class="detail-block">
        <div class="detail-block__label">Categoría</div>
        <div>${
          listing.category
            ? `<span class="category-badge" style="
                background: ${escapeHtml(listing.category.color || "#90a4ae")}22;
                border-color: ${escapeHtml(listing.category.color || "#90a4ae")}66;
                color: ${escapeHtml(listing.category.color || "#90a4ae")};
              ">
                <span class="category-badge__dot" style="background:${escapeHtml(listing.category.color || "#90a4ae")};"></span>
                ${escapeHtml(listing.category.name)}
              </span>`
            : '<span style="color:var(--text-dim);">—</span>'
        }</div>
      </div>
    </div>

    ${listing.internal_notes ? `
    <div class="detail-block">
      <div class="detail-block__label">Notas internas 🔒</div>
      <p class="detail-description" style="color:var(--warning);">${escapeHtml(listing.internal_notes)}</p>
    </div>` : ""}

    ${(listing.ubicacion || listing.planta || listing.num_cuartos != null) ? `
    <div class="detail-grid">
      ${listing.ubicacion ? `
      <div class="detail-block">
        <div class="detail-block__label">Ubicación
          <button type="button" class="btn btn--ghost btn--sm" data-copy-field="ubicacion" style="margin-left:6px;padding:2px 6px;" title="Copiar">📋</button>
        </div>
        <div class="detail-value">${escapeHtml(listing.ubicacion)}</div>
      </div>` : ""}
      ${listing.planta ? `
      <div class="detail-block">
        <div class="detail-block__label">Planta</div>
        <div class="detail-value">${escapeHtml(listing.planta)}</div>
      </div>` : ""}
      ${listing.num_cuartos != null ? `
      <div class="detail-block">
        <div class="detail-block__label">Cuartos</div>
        <div class="detail-value">${listing.num_cuartos}</div>
      </div>` : ""}
    </div>` : ""}

    <div class="detail-block">
      <div class="detail-block__label">Mensajería</div>
      <div>${messagingHtml}</div>
    </div>

    <div class="detail-block">
      <div class="detail-block__label">Proveedor</div>
      ${providerHtml || '<span style="color:var(--text-dim);">—</span>'}
    </div>

    ${voucherHtml}
  `;

  if (totalImages > 0) {
    const gallery = body.querySelector("#detail-gallery");
    const mainImg = body.querySelector("#detail-main-img");
    const badge = body.querySelector("#detail-gallery-badge");
    const thumbs = body.querySelectorAll(".detail-gallery__thumb");
    let currentIdx = 0;

    const showImage = (idx) => {
      if (idx < 0) idx = totalImages - 1;
      if (idx >= totalImages) idx = 0;
      currentIdx = idx;
      const img = images[idx];
      mainImg.src = img.url;
      mainImg.dataset.imgIdx = String(idx);
      // Badge publicar / no publicar
      if (badge) {
        badge.innerHTML = img.send_to_facebook !== false
          ? '<span style="color:var(--accent-2);">✓ Facebook</span>'
          : '<span style="color:var(--warning);">✕ No publicar</span>';
      }
      // Thumbnails
      thumbs.forEach((t, i) => t.classList.toggle("is-active", i === idx));
      // Scroll del thumb a la vista
      const active = thumbs[idx];
      if (active) active.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" });
    };

    // Click en thumbs
    thumbs.forEach((t, i) => {
      t.addEventListener("click", () => showImage(i));
    });

    // Flechas ‹ ›
    body.querySelector("[data-gallery-prev]")?.addEventListener("click", (e) => {
      e.stopPropagation();
      showImage(currentIdx - 1);
    });
    body.querySelector("[data-gallery-next]")?.addEventListener("click", (e) => {
      e.stopPropagation();
      showImage(currentIdx + 1);
    });

    // Teclado: ← → (solo cuando el modal está abierto)
    const onKey = (e) => {
      if (e.key === "ArrowLeft") { e.preventDefault(); showImage(currentIdx - 1); }
      else if (e.key === "ArrowRight") { e.preventDefault(); showImage(currentIdx + 1); }
    };
    document.addEventListener("keydown", onKey);

    // Swipe con pointer events (mouse drag + touch)
    let pointerDown = false;
    let startX = 0;
    gallery.addEventListener("pointerdown", (e) => {
      if (e.target.closest("[data-gallery-prev], [data-gallery-next]")) return;
      pointerDown = true;
      startX = e.clientX;
    });
    gallery.addEventListener("pointerup", (e) => {
      if (!pointerDown) return;
      pointerDown = false;
      const dx = e.clientX - startX;
      if (Math.abs(dx) < 50) return;  // Ignorar movimientos pequeños
      showImage(currentIdx + (dx < 0 ? 1 : -1));
    });
    gallery.addEventListener("pointercancel", () => { pointerDown = false; });
    gallery.addEventListener("pointerleave", () => { pointerDown = false; });
  }

  const providerLink = body.querySelector("[data-provider-link]");
  if (providerLink) {
    const go = () => {
      const pid = Number(providerLink.dataset.providerLink);
      closeModal();
      window.dispatchEvent(
        new CustomEvent("open-provider-profile", { detail: { id: pid } })
      );
    };
    providerLink.addEventListener("click", go);
    providerLink.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        go();
      }
    });
  }

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";
  footer.style.flexWrap = "wrap";

  const copyAllBtn = document.createElement("button");
  copyAllBtn.type = "button";
  copyAllBtn.className = "btn btn--ghost";
  copyAllBtn.textContent = "📋 Copiar anuncio";
  copyAllBtn.title = "Copia el texto formateado tal como se publica en Facebook";
  copyAllBtn.addEventListener("click", async () => {
    // Modal pequeño para elegir con/sin teléfonos
    const body = document.createElement("div");
    body.style.cssText = "display:flex;flex-direction:column;gap:12px;";
    body.innerHTML = `
      <p style="margin:0;color:var(--text-muted);font-size:14px;">
        ¿Cómo quieres copiar el texto del anuncio?
      </p>
    `;

    const footer = document.createElement("div");
    footer.style.cssText = "display:flex;gap:12px;flex-wrap:wrap;";

    const doCopy = async (includePhones) => {
      try {
        const r = await api.getPublicationText(listing.id, includePhones);
        const ok = await copyToClipboard(r.text);
        if (ok) {
          toastSuccess(includePhones
            ? "Anuncio copiado (con teléfonos)"
            : "Anuncio copiado (sin teléfonos)");
          closeModal();
        } else {
          toastError("No se pudo copiar");
        }
      } catch (err) {
        toastError("No se pudo generar el texto: " + err.message);
      }
    };

    const btnCon = document.createElement("button");
    btnCon.type = "button";
    btnCon.className = "btn btn--primary";
    btnCon.textContent = "📱 Con teléfonos";
    btnCon.addEventListener("click", () => doCopy(true));

    const btnSin = document.createElement("button");
    btnSin.type = "button";
    btnSin.className = "btn btn--ghost";
    btnSin.textContent = "🚫 Sin teléfonos";
    btnSin.addEventListener("click", () => doCopy(false));

    const btnCancel = document.createElement("button");
    btnCancel.type = "button";
    btnCancel.className = "btn btn--ghost";
    btnCancel.textContent = "Cancelar";
    btnCancel.addEventListener("click", () => closeModal());

    footer.appendChild(btnCon);
    footer.appendChild(btnSin);
    footer.appendChild(btnCancel);

    openModal({
      title: "Copiar anuncio",
      body,
      footer,
      className: "modal--narrow",
    });
  });

  const openFolderBtn = document.createElement("button");
  openFolderBtn.type = "button";
  openFolderBtn.className = "btn btn--ghost";
  openFolderBtn.textContent = "📂 Abrir carpeta";
  openFolderBtn.title = "Abre la carpeta de Windows con las imágenes de este anuncio";
  openFolderBtn.addEventListener("click", async () => {
    try {
      await api.openListingFolder(listing.id);
      toastSuccess("Carpeta abierta en el Explorador");
    } catch (err) {
      toastError("No se pudo abrir la carpeta: " + err.message);
    }
  });



  const deleteBtn = document.createElement("button");
  deleteBtn.type = "button";
  deleteBtn.className = "btn btn--danger";
  deleteBtn.textContent = "Eliminar";
  deleteBtn.addEventListener("click", async () => {
    closeModal();
    await openDeleteListingModal(listing, async () => {
      if (onChanged) await onChanged();
    });
  });

  const editBtn = document.createElement("button");
  editBtn.type = "button";
  editBtn.className = "btn btn--ghost";
  editBtn.textContent = "Editar";
  editBtn.addEventListener("click", () => {
    closeModal();
    openListingForm({
      listing,
      onSaved: async () => {
        if (onChanged) await onChanged();
      },
    });
  });

  const saleBtn = document.createElement("button");
  saleBtn.type = "button";
  saleBtn.className = "btn btn--primary";
  saleBtn.textContent = "💰 Marcar venta";
  saleBtn.addEventListener("click", () => {
    closeModal();
    openSaleForm({
      listing,
      onSaved: async () => {
        if (onChanged) await onChanged();
      },
    });
  });

  footer.appendChild(copyAllBtn);
  // Solo mostrar el botón de abrir carpeta si el anuncio tiene imágenes
  if ((listing.images || []).length > 0) {
    footer.appendChild(openFolderBtn);
  }
  footer.appendChild(deleteBtn);
  footer.appendChild(editBtn);
  footer.appendChild(saleBtn);

  const modalTitle = listing.identifier
    ? `[${listing.identifier}] ${listing.title}`
    : listing.title;

  openModal({
    title: modalTitle,
    body,
    footer,
    className: "modal--wide",
  });

  // Botones de copiar campo individual
  body.querySelectorAll("[data-copy-field]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      const field = btn.dataset.copyField;
      let text = "";
      if (field === "ubicacion") text = listing.ubicacion || "";
      else if (field === "telefonos") {
        text = [listing.contact_phone, ...(listing.extra_phones || [])]
          .filter(Boolean)
          .filter((v, i, a) => a.indexOf(v) === i)
          .join(" / ");
      }
      if (!text) { toastInfo("Campo vacío"); return; }
      const ok = await copyToClipboard(text);
      if (ok) toastSuccess("Copiado");
      else toastError("No se pudo copiar");
    });
  });

  // Wire the "view sales" button (rendered inside the body)
  const viewSalesBtn = body.querySelector("[data-view-sales]");
  if (viewSalesBtn) {
    viewSalesBtn.addEventListener("click", () => {
      closeModal();
      window.dispatchEvent(
        new CustomEvent("open-listing-sales", {
          detail: { id: listing.id, title: listing.title },
        })
      );
    });
  }
}
