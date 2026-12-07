// Form for creating/editing listings.
// Layout reorganizado (Fase 3): activo arriba, imágenes antes del título,
// teléfonos juntos, avanzado colapsado al final.

import { api } from "../api.js";
import { getState } from "../state.js";
import { escapeHtml, formatMoney } from "../utils.js";
import { toastSuccess, toastError } from "../ui/toast.js";
import { openModal, closeModal } from "../ui/modal.js";
import {
  CURRENCIES, PAYMENT_METHODS, PM_LABELS,
  calcNativeProfit, convert,
} from "./listing-utils.js";

export function openListingForm({ listing = null, onSaved } = {}) {
  const isEdit = !!listing;
  const state = getState();
  const providers = state.providers || [];
  const categories = state.categories || [];
  const base = state.baseCurrency;
  const rates = state.rates || {};

  const images = isEdit
    ? (listing.images || []).map((img) => ({
        kind: "existing",
        id: img.id,
        file: null,
        url: img.url,
        send_to_facebook: img.send_to_facebook !== false,
      }))
    : [];

  const initialLocalPhone = (() => {
    const src = listing?.contact_phone || state.userPhone || "";
    const m = /^\+53(\d{8})$/.exec(src);
    return m ? m[1] : "";
  })();

  const initPriceCur = listing?.price_currency || "USD";
  const initPrice = listing?.price ?? "";
  const initRetail = listing?.retail_price ?? "";
  const initCommType = listing?.commission_type || "";
  const initCommValue = listing?.commission_value ?? "";
  const initCommCur = listing?.commission_currency || initPriceCur;
  const initPMs = listing?.payment_methods || [];
  const initHasMsg = listing?.has_messaging ?? false;
  const initMsgIncl = listing?.messaging_included ?? false;
  const initMsgList = listing?.messaging_list || "";

  const initInternalNotes = listing?.internal_notes || "";
  const initIdentifier = listing?.identifier || "";
  const initUbicacion = listing?.ubicacion || "";
  const initPlanta = listing?.planta || "";
  const initNumCuartos = listing?.num_cuartos ?? "";
  const initIsActive = listing?.is_active !== false;
  const initPriceIsFixed = listing?.price_is_fixed === true;
  const initMinQty = listing?.min_order_quantity ?? "";
  const initMinUnit = listing?.min_order_unit || "";
  const initPackSize = listing?.pack_size ?? "";
  const initCommMin = listing?.commission_value_min ?? "";
  const initCommMax = listing?.commission_value_max ?? "";
  const initCommReqMin = listing?.commission_requires_min_qty === true;
  const initExtraPhones = (listing?.extra_phones || []).map((p) => p.replace(/^\+53/, ""));
  const initCommissionRates = (listing?.commission_rates || []).map((r) => ({
    currency: r.currency, commission_type: r.commission_type, commission_value: r.commission_value,
  }));
  const initVariants = (listing?.variants || []).map((v) => ({
    name: v.name, price: v.price, currency: v.currency, stock: v.stock,
    commission_type: v.commission_type || "",
    commission_value: v.commission_value ?? "",
    commission_currency: v.commission_currency || "",
  }));

  const currentProviderId = listing?.provider?.id ?? listing?.provider_id ?? null;
  const currentCategoryId = listing?.category?.id ?? null;

  const providerOptions = providers.map((p) =>
    `<option value="${p.id}" ${currentProviderId === p.id ? "selected" : ""}>${escapeHtml(p.name)}</option>`
  ).join("");

  const categoryOptions = categories.map((c) =>
    `<option value="${c.id}" ${currentCategoryId === c.id ? "selected" : ""}>${escapeHtml(c.name)}</option>`
  ).join("");

  const body = document.createElement("div");
  body.innerHTML = `
    <form id="lf-form" style="display:flex;flex-direction:column;gap:14px;">

      <!-- ═══ Barra de estado ═══ -->
      <div style="display:flex;gap:20px;flex-wrap:wrap;padding:10px 14px;background:var(--bg-elev-1);border:1px solid var(--border);border-radius:var(--radius);align-items:center;">
        <label style="display:flex;gap:8px;align-items:center;font-weight:600;">
          <input type="checkbox" id="lf-is-active" ${initIsActive ? "checked" : ""}>
          Anuncio activo
        </label>
        <label style="display:flex;gap:8px;align-items:center;font-weight:500;color:var(--text-muted);">
          <input type="checkbox" id="lf-price-fixed" ${initPriceIsFixed ? "checked" : ""}>
          Precio fijo (no admite cambios en la venta)
        </label>
      </div>

      <!-- ═══ Imágenes ═══ -->
      <div class="field">
        <label class="field__label">Imágenes (0-${state.config.max_images})</label>
        <input type="file" id="lf-images" multiple accept="image/*" hidden />
        <div class="controls__row">
          <button type="button" class="btn btn--ghost btn--sm" id="lf-images-btn">+ Añadir imágenes</button>
          <span class="field__hint" id="lf-images-count">0 imágenes</span>
          <span class="field__hint">Arrastra para reordenar</span>
        </div>
        <div class="image-grid" id="lf-images-grid"></div>
      </div>

      <!-- ═══ Básico ═══ -->
      <div class="field">
        <label class="field__label" for="lf-title">Título *</label>
        <input class="input" id="lf-title" maxlength="300" value="${escapeHtml(listing?.title || "")}" />
      </div>

      <div class="field">
        <label class="field__label" for="lf-desc">Descripción</label>
        <textarea class="textarea" id="lf-desc" rows="3">${escapeHtml(listing?.description || "")}</textarea>
      </div>

      <div class="field">
        <label class="field__label" for="lf-identifier">Identificador</label>
        <input class="input" id="lf-identifier" maxlength="50"
               placeholder="CASA #245, NH011…"
               value="${escapeHtml(initIdentifier)}" />
        <span class="field__hint">Código interno del proveedor. Opcional.</span>
      </div>

      <!-- ═══ Ubicación y estructura ═══ -->
      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="lf-ubicacion">Ubicación / Zona</label>
          <input class="input" id="lf-ubicacion" maxlength="200"
                 placeholder="Vedado, Centro Habana, Playa…"
                 value="${escapeHtml(initUbicacion)}" />
          <span class="field__hint">Municipio o zona. Se usa para filtrar.</span>
        </div>
        <div class="field">
          <label class="field__label" for="lf-planta">Planta</label>
          <select class="select" id="lf-planta">
            <option value="" ${initPlanta === "" ? "selected" : ""}>— No aplica —</option>
            <option value="bajos" ${initPlanta === "bajos" ? "selected" : ""}>Bajos</option>
            <option value="altos" ${initPlanta === "altos" ? "selected" : ""}>Altos</option>
            <option value="biplanta" ${initPlanta === "biplanta" ? "selected" : ""}>Biplanta</option>
            <option value="triplanta" ${initPlanta === "triplanta" ? "selected" : ""}>Triplanta</option>
            <option value="otro" ${initPlanta === "otro" ? "selected" : ""}>Otro</option>
          </select>
        </div>
        <div class="field">
          <label class="field__label" for="lf-num-cuartos"># Cuartos</label>
          <input type="number" class="input" id="lf-num-cuartos"
                 min="0" step="1" inputmode="numeric" placeholder="—"
                 value="${escapeHtml(String(initNumCuartos))}" />
        </div>
      </div>

      <!-- ═══ Precio + comisión ═══ -->
      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="lf-price">Precio del proveedor *</label>
          <input type="number" class="input" id="lf-price" min="0.01" step="any"
                 inputmode="decimal" value="${escapeHtml(String(initPrice))}" />
        </div>
        <div class="field">
          <label class="field__label" for="lf-currency">Moneda *</label>
          <select class="select" id="lf-currency">
            ${["CUP", "USD", "MLC", "EUR"].map(
              (c) => `<option value="${c}" ${c === initPriceCur ? "selected" : ""}>${c}</option>`
            ).join("")}
          </select>
        </div>
      </div>

      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="lf-commission-type">Tipo de comisión</label>
          <select class="select" id="lf-commission-type">
            <option value="" ${!initCommType ? "selected" : ""}>Sin comisión</option>
            <option value="percentage" ${initCommType === "percentage" ? "selected" : ""}>Porcentaje (%)</option>
            <option value="fixed" ${initCommType === "fixed" ? "selected" : ""}>Monto fijo</option>
          </select>
        </div>
        <div class="field">
          <label class="field__label" for="lf-commission-value">Valor</label>
          <input type="number" class="input" id="lf-commission-value" min="0" step="any"
                 inputmode="decimal" value="${escapeHtml(String(initCommValue))}" />
        </div>
        <div class="field">
          <label class="field__label" for="lf-commission-currency">Moneda de la comisión</label>
          <select class="select" id="lf-commission-currency"></select>
        </div>
      </div>

      <div class="field" id="lf-retail-wrap">
        <label class="field__label" for="lf-retail-price">Precio de venta al público</label>
        <input type="number" class="input" id="lf-retail-price" min="0.01" step="any"
               inputmode="decimal" placeholder="—" value="${escapeHtml(String(initRetail))}" />
        <span class="field__hint">Precio al que le venderás al cliente. Debe ser ≥ precio del proveedor.</span>
      </div>

      <div class="profit-preview" id="lf-profit">
        <span class="profit-preview__label">Ganancia estimada</span>
        <span class="profit-preview__base" id="lf-profit-base">—</span>
        <span class="profit-preview__native" id="lf-profit-native"></span>
      </div>

      <!-- ═══ Contacto ═══ -->
      <div class="field">
        <label class="field__label">Números de contacto</label>
        <span class="field__hint">El cliente verá todos estos números. Puedes poner los que quieras.</span>
        <div class="phone-group">
          <span class="phone-group__prefix">+53</span>
          <input class="phone-group__input" id="lf-phone" inputmode="numeric"
                 maxlength="8" placeholder="principal"
                 value="${escapeHtml(initialLocalPhone)}" />
          <button type="button" class="btn btn--ghost btn--sm" id="lf-add-phone"
                  style="border-radius:0;border-left:1px solid var(--border);"
                  title="Añadir otro número">+</button>
        </div>
        <div id="lf-extra-phones" style="display:flex;flex-direction:column;gap:6px;margin-top:6px;"></div>
      </div>

      <!-- ═══ Proveedor + categoría ═══ -->
      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="lf-provider">Proveedor *</label>
          <select class="select" id="lf-provider">
            <option value="">— Selecciona uno —</option>
            ${providerOptions}
          </select>
        </div>
        <div class="field">
          <label class="field__label" for="lf-category">Categoría</label>
          <select class="select" id="lf-category">
            <option value="">— Sin categoría —</option>
            ${categoryOptions}
          </select>
        </div>
      </div>

      <!-- ═══ Formas de pago ═══ -->
      <div class="filters-group">
        <span class="filters-group__title">Formas de pago</span>
        <div class="chips" id="lf-pm">
          ${PAYMENT_METHODS.map((pm) => `
            <label class="chip ${initPMs.includes(pm) ? "chip--active" : ""}" data-pm="${pm}">
              <input type="checkbox" hidden ${initPMs.includes(pm) ? "checked" : ""}>
              ${escapeHtml(PM_LABELS[pm])}
            </label>`
          ).join("")}
        </div>
      </div>

      <!-- ═══ Mensajería ═══ -->
      <div class="filters-group">
        <label style="display:inline-flex;max-width:max-content;gap:8px;align-items:center;">
          <input type="checkbox" id="lf-has-messaging" ${initHasMsg ? "checked" : ""}> Ofrece servicio de mensajería
        </label>
        <label style="display:inline-flex;max-width:max-content;gap:8px;align-items:center;">
          <input type="checkbox" id="lf-messaging-included" ${initMsgIncl ? "checked" : ""}> Mensajería incluida
        </label>
        <textarea class="textarea textarea--mono" id="lf-messaging-list" rows="3"
                  placeholder="Lugar y precio. Vacío = usa la del proveedor.">${escapeHtml(initMsgList)}</textarea>
      </div>

      <!-- ═══ Notas internas ═══ -->
      <div class="field">
        <label class="field__label" for="lf-internal-notes">Notas internas 🔒</label>
        <textarea class="textarea" id="lf-internal-notes" rows="2"
                  placeholder="Solo visibles para ti, nunca para el cliente.">${escapeHtml(initInternalNotes)}</textarea>
      </div>

      <!-- ═══ Configuración avanzada ═══ -->
      <details class="filters-group" style="border:1px solid var(--border);border-radius:var(--radius);padding:12px;">
        <summary style="cursor:pointer;font-weight:600;color:var(--text);">⚙️ Configuración avanzada</summary>
        <div style="display:flex;flex-direction:column;gap:14px;margin-top:14px;">

          <div class="filters-inline">
            <div class="field">
              <label class="field__label" for="lf-min-qty">Venta mínima</label>
              <input type="number" class="input" id="lf-min-qty" min="1" step="1"
                     inputmode="numeric" placeholder="—"
                     value="${escapeHtml(String(initMinQty))}" />
            </div>
            <div class="field">
              <label class="field__label" for="lf-min-unit">Unidad</label>
              <input class="input" id="lf-min-unit" maxlength="20"
                     placeholder="cajas, contenedor…"
                     value="${escapeHtml(initMinUnit)}" />
            </div>
            <div class="field">
              <label class="field__label" for="lf-pack-size">Pack (unidades)</label>
              <input type="number" class="input" id="lf-pack-size" min="1" step="1"
                     inputmode="numeric" placeholder="—"
                     value="${escapeHtml(String(initPackSize))}" />
            </div>
          </div>

          <div class="filters-inline">
            <div class="field">
              <label class="field__label" for="lf-comm-min">Comisión mín</label>
              <input type="number" class="input" id="lf-comm-min" min="0" step="any"
                     inputmode="decimal" placeholder="—"
                     value="${escapeHtml(String(initCommMin))}" />
            </div>
            <div class="field">
              <label class="field__label" for="lf-comm-max">Comisión máx</label>
              <input type="number" class="input" id="lf-comm-max" min="0" step="any"
                     inputmode="decimal" placeholder="—"
                     value="${escapeHtml(String(initCommMax))}" />
            </div>
            <div class="field" style="justify-content:flex-end;">
              <label style="display:flex;gap:8px;align-items:center;">
                <input type="checkbox" id="lf-comm-req-min" ${initCommReqMin ? "checked" : ""}>
                Comisión solo si se alcanza el mínimo
              </label>
            </div>
          </div>

          <div class="field">
            <label class="field__label">Comisión por moneda (opcional)</label>
            <span class="field__hint">Si defines una comisión por moneda, sustituye la comisión base al vender en esa moneda.</span>
            <div id="lf-comm-rates" style="display:flex;flex-direction:column;gap:6px;margin-top:6px;"></div>
            <button type="button" class="btn btn--ghost btn--sm" id="lf-add-comm-rate" style="align-self:flex-start;">+ Añadir comisión por moneda</button>
          </div>

          <div class="field">
            <label class="field__label">Variantes (opcional)</label>
            <span class="field__hint">Ej: "Con extensor", "Sin techo". Si hay variantes, se elige una al vender.</span>
            <div id="lf-variants" style="display:flex;flex-direction:column;gap:6px;margin-top:6px;"></div>
            <button type="button" class="btn btn--ghost btn--sm" id="lf-add-variant" style="align-self:flex-start;">+ Añadir variante</button>
          </div>

        </div>
      </details>

      <p class="field__error" id="lf-error" style="display:none;"></p>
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
  saveBtn.textContent = isEdit ? "Guardar cambios" : "Crear anuncio";

  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title: isEdit ? "Editar anuncio" : "Nuevo anuncio",
    body,
    footer,
    className: "modal--wide",
    onClose: () => {
      images.forEach((e) => {
        if (e.kind === "new" && e.url) URL.revokeObjectURL(e.url);
      });
    },
    onMount: (wrapper) => {
      // ─── Referencias ───
      const form = wrapper.querySelector("#lf-form");
      const fTitle = form.querySelector("#lf-title");
      const fDesc = form.querySelector("#lf-desc");
      const fPrice = form.querySelector("#lf-price");
      const fRetail = form.querySelector("#lf-retail-price");
      const fRetailWrap = form.querySelector("#lf-retail-wrap");
      const fCurrency = form.querySelector("#lf-currency");
      const fPhone = form.querySelector("#lf-phone");
      const fProvider = form.querySelector("#lf-provider");
      const fCategory = form.querySelector("#lf-category");
      const fCommType = form.querySelector("#lf-commission-type");
      const fCommValue = form.querySelector("#lf-commission-value");
      const fCommCur = form.querySelector("#lf-commission-currency");
      const fPM = form.querySelector("#lf-pm");
      const fHasMsg = form.querySelector("#lf-has-messaging");
      const fMsgIncl = form.querySelector("#lf-messaging-included");
      const fMsgList = form.querySelector("#lf-messaging-list");
      const fImages = form.querySelector("#lf-images");
      const fImagesBtn = form.querySelector("#lf-images-btn");
      const fImagesCount = form.querySelector("#lf-images-count");
      const fImagesGrid = form.querySelector("#lf-images-grid");
      const errEl = form.querySelector("#lf-error");
      const fProfitBase = form.querySelector("#lf-profit-base");
      const fProfitNative = form.querySelector("#lf-profit-native");
      const fInternalNotes = form.querySelector("#lf-internal-notes");
      const fIdentifier = form.querySelector("#lf-identifier");
      const fUbicacion = form.querySelector("#lf-ubicacion");
      const fPlanta = form.querySelector("#lf-planta");
      const fNumCuartos = form.querySelector("#lf-num-cuartos");
      const fIsActive = form.querySelector("#lf-is-active");
      const fPriceFixed = form.querySelector("#lf-price-fixed");
      const fMinQty = form.querySelector("#lf-min-qty");
      const fMinUnit = form.querySelector("#lf-min-unit");
      const fPackSize = form.querySelector("#lf-pack-size");
      const fCommMin = form.querySelector("#lf-comm-min");
      const fCommMax = form.querySelector("#lf-comm-max");
      const fCommReqMin = form.querySelector("#lf-comm-req-min");
      const fExtraPhonesBox = form.querySelector("#lf-extra-phones");
      const fAddPhoneBtn = form.querySelector("#lf-add-phone");

      // ─── Comisión por moneda ───
      const fCommRatesBox = form.querySelector("#lf-comm-rates");
      const fAddCommRateBtn = form.querySelector("#lf-add-comm-rate");
      let commissionRates = [...initCommissionRates];
      const renderCommissionRates = () => {
        fCommRatesBox.innerHTML = "";
        commissionRates.forEach((r, idx) => {
          const row = document.createElement("div");
          row.style.display = "grid";
          row.style.gridTemplateColumns = "80px 1fr 1fr auto";
          row.style.gap = "6px";
          row.style.alignItems = "center";
          row.innerHTML = `
            <select class="select" data-cr-currency="${idx}">
              ${["CUP","USD","MLC","EUR"].map((c) => `<option value="${c}" ${c === r.currency ? "selected" : ""}>${c}</option>`).join("")}
            </select>
            <select class="select" data-cr-type="${idx}">
              <option value="fixed" ${r.commission_type === "fixed" ? "selected" : ""}>Fijo</option>
              <option value="percentage" ${r.commission_type === "percentage" ? "selected" : ""}>%</option>
            </select>
            <input type="number" class="input" data-cr-value="${idx}" min="0" step="any" placeholder="valor" value="${escapeHtml(String(r.commission_value ?? ""))}" />
            <button type="button" class="btn btn--danger btn--sm" data-cr-rm="${idx}">✕</button>
          `;
          row.querySelector(`[data-cr-currency="${idx}"]`).addEventListener("change", (e) => { commissionRates[idx].currency = e.target.value; });
          row.querySelector(`[data-cr-type="${idx}"]`).addEventListener("change", (e) => { commissionRates[idx].commission_type = e.target.value; });
          row.querySelector(`[data-cr-value="${idx}"]`).addEventListener("input", (e) => { commissionRates[idx].commission_value = e.target.value; });
          row.querySelector(`[data-cr-rm="${idx}"]`).addEventListener("click", () => { commissionRates.splice(idx, 1); renderCommissionRates(); });
          fCommRatesBox.appendChild(row);
        });
      };
      renderCommissionRates();
      fAddCommRateBtn.addEventListener("click", () => {
        commissionRates.push({ currency: "USD", commission_type: "fixed", commission_value: "" });
        renderCommissionRates();
      });

      // ─── Variantes ───
      const fVariantsBox = form.querySelector("#lf-variants");
      const fAddVariantBtn = form.querySelector("#lf-add-variant");
      let variants = [...initVariants];
      const renderVariants = () => {
        fVariantsBox.innerHTML = "";
        variants.forEach((v, idx) => {
          const hasComm = !!v.commission_type;
          const wrapper = document.createElement("div");
          wrapper.style.display = "flex";
          wrapper.style.flexDirection = "column";
          wrapper.style.gap = "6px";
          wrapper.style.padding = "8px";
          wrapper.style.border = "1px solid var(--border)";
          wrapper.style.borderRadius = "var(--radius)";

          const row = document.createElement("div");
          row.style.display = "grid";
          row.style.gridTemplateColumns = "2fr 1fr 80px 80px auto auto";
          row.style.gap = "6px";
          row.style.alignItems = "center";
          row.innerHTML = `
            <input type="text" class="input" data-var-name="${idx}" maxlength="120" placeholder="Nombre" value="${escapeHtml(v.name || "")}" />
            <input type="number" class="input" data-var-price="${idx}" min="0" step="any" placeholder="Precio" value="${escapeHtml(String(v.price ?? ""))}" />
            <select class="select" data-var-currency="${idx}">
              ${["CUP","USD","MLC","EUR"].map((c) => `<option value="${c}" ${c === v.currency ? "selected" : ""}>${c}</option>`).join("")}
            </select>
            <input type="number" class="input" data-var-stock="${idx}" min="0" step="1" placeholder="stock" value="${escapeHtml(String(v.stock ?? ""))}" />
            <button type="button" class="btn btn--ghost btn--sm" data-var-comm-toggle="${idx}" title="Comisión propia de esta variante" style="${hasComm ? 'border-color:var(--accent);color:var(--accent-2);' : ''}">💰</button>
            <button type="button" class="btn btn--danger btn--sm" data-var-rm="${idx}">✕</button>
          `;
          row.querySelector(`[data-var-name="${idx}"]`).addEventListener("input", (e) => { variants[idx].name = e.target.value; });
          row.querySelector(`[data-var-price="${idx}"]`).addEventListener("input", (e) => { variants[idx].price = e.target.value; });
          row.querySelector(`[data-var-currency="${idx}"]`).addEventListener("change", (e) => { variants[idx].currency = e.target.value; });
          row.querySelector(`[data-var-stock="${idx}"]`).addEventListener("input", (e) => { variants[idx].stock = e.target.value === "" ? null : Number(e.target.value); });
          row.querySelector(`[data-var-rm="${idx}"]`).addEventListener("click", () => { variants.splice(idx, 1); renderVariants(); });

          // Fila de comisión (visible si hasComm)
          const commRow = document.createElement("div");
          commRow.style.display = hasComm ? "grid" : "none";
          commRow.style.gridTemplateColumns = "1fr 1fr 1fr";
          commRow.style.gap = "6px";
          commRow.style.alignItems = "center";
          commRow.innerHTML = `
            <select class="select" data-var-comm-type="${idx}">
              <option value="fixed" ${v.commission_type === "fixed" ? "selected" : ""}>Fija</option>
              <option value="percentage" ${v.commission_type === "percentage" ? "selected" : ""}>Porcentaje %</option>
            </select>
            <input type="number" class="input" data-var-comm-value="${idx}" min="0" step="any" placeholder="Valor comisión" value="${escapeHtml(String(v.commission_value ?? ""))}" />
            <select class="select" data-var-comm-currency="${idx}">
              ${["CUP","USD","MLC","EUR"].map((c) => `<option value="${c}" ${c === v.commission_currency ? "selected" : ""}>${c}</option>`).join("")}
            </select>
          `;
          commRow.querySelector(`[data-var-comm-type="${idx}"]`).addEventListener("change", (e) => { variants[idx].commission_type = e.target.value; });
          commRow.querySelector(`[data-var-comm-value="${idx}"]`).addEventListener("input", (e) => { variants[idx].commission_value = e.target.value; });
          commRow.querySelector(`[data-var-comm-currency="${idx}"]`).addEventListener("change", (e) => { variants[idx].commission_currency = e.target.value; });

          // Toggle
          row.querySelector(`[data-var-comm-toggle="${idx}"]`).addEventListener("click", () => {
            const isOn = !!variants[idx].commission_type;
            if (isOn) {
              // Apagar
              variants[idx].commission_type = "";
              variants[idx].commission_value = "";
              variants[idx].commission_currency = "";
            } else {
              // Encender con defaults
              variants[idx].commission_type = "fixed";
              variants[idx].commission_value = "";
              variants[idx].commission_currency = variants[idx].currency || "USD";
            }
            renderVariants();
          });

          wrapper.appendChild(row);
          wrapper.appendChild(commRow);
          fVariantsBox.appendChild(wrapper);
        });
      };
      renderVariants();
      fAddVariantBtn.addEventListener("click", () => {
        variants.push({ name: "", price: "", currency: "USD", stock: null });
        renderVariants();
      });

      // ─── Teléfonos adicionales ───
      let extraPhones = [...initExtraPhones];
      const renderExtraPhones = () => {
        fExtraPhonesBox.innerHTML = "";
        extraPhones.forEach((digits, idx) => {
          const row = document.createElement("div");
          row.style.display = "flex";
          row.style.gap = "6px";
          row.style.alignItems = "center";
          row.innerHTML = `
            <div class="phone-group" style="flex:1;">
              <span class="phone-group__prefix">+53</span>
              <input class="phone-group__input" data-phone-idx="${idx}"
                     inputmode="numeric" maxlength="8" value="${escapeHtml(digits)}"
                     placeholder="adicional" />
            </div>
            <button type="button" class="btn btn--danger btn--sm" data-phone-rm="${idx}">✕</button>
          `;
          row.querySelector("[data-phone-idx]").addEventListener("input", (ev) => {
            extraPhones[idx] = ev.target.value.replace(/\D/g, "").slice(0, 8);
          });
          row.querySelector("[data-phone-rm]").addEventListener("click", () => {
            extraPhones.splice(idx, 1);
            renderExtraPhones();
          });
          fExtraPhonesBox.appendChild(row);
        });
      };
      renderExtraPhones();
      fAddPhoneBtn.addEventListener("click", () => {
        extraPhones.push("");
        renderExtraPhones();
      });

      fPhone.addEventListener("input", () => {
        fPhone.value = fPhone.value.replace(/\D/g, "").slice(0, 8);
      });

      let commCurEdited = isEdit;
      const redrawCommCur = () => {
        const pc = fCurrency.value;
        if (fCommType.value === "percentage") {
          fCommCur.innerHTML = `<option value="${pc}">${pc}</option>`;
          fCommCur.value = pc;
        } else {
          fCommCur.innerHTML = CURRENCIES.map(
            (c) => `<option value="${c}" ${c === initCommCur && commCurEdited ? "selected" : ""}>${c}</option>`
          ).join("");
          if (!commCurEdited) fCommCur.value = pc;
        }
      };
      fCommCur.addEventListener("change", () => { commCurEdited = true; });

      const syncRetailVisibility = () => {
        const hasCommission = fCommType.value !== "";
        fRetailWrap.style.display = hasCommission ? "none" : "";
      };

      const syncCommDisabled = () => {
        const t = fCommType.value;
        if (t === "") {
          fCommValue.disabled = true;
          fCommCur.disabled = true;
        } else if (t === "percentage") {
          fCommValue.disabled = false;
          fCommCur.disabled = true;
        } else {
          fCommValue.disabled = false;
          fCommCur.disabled = false;
        }
        redrawCommCur();
        syncRetailVisibility();
        updateProfit();
      };

      fCommType.addEventListener("change", syncCommDisabled);
      fCurrency.addEventListener("change", () => {
        if (!commCurEdited) redrawCommCur();
        updateProfit();
      });

      const syncMsg = () => {
        const on = fHasMsg.checked;
        fMsgIncl.disabled = !on;
        fMsgList.disabled = !on;
        if (!on) {
          fMsgIncl.checked = false;
          fMsgList.value = "";
        }
      };
      fHasMsg.addEventListener("change", syncMsg);

      fPM.querySelectorAll(".chip").forEach((chip) => {
        chip.addEventListener("click", (e) => {
          e.preventDefault();
          const cb = chip.querySelector('input[type="checkbox"]');
          cb.checked = !cb.checked;
          chip.classList.toggle("chip--active", cb.checked);
        });
      });

      // ─── Grid de imágenes con drag ───
      let dragIdx = null;
      let pointerId = null;

      const renderGrid = () => {
        fImagesCount.textContent = `${images.length} imagen${images.length === 1 ? "" : "es"}`;
        fImagesGrid.innerHTML = "";
        images.forEach((entry, idx) => {
          const div = document.createElement("div");
          div.className = "image-preview";
          div.dataset.idx = String(idx);
          const img = document.createElement("img");
          img.src = entry.url;
          img.alt = "";
          img.draggable = false;
          div.appendChild(img);
          if (entry.kind === "new") {
            const badge = document.createElement("span");
            badge.className = "image-preview__badge";
            badge.textContent = "nueva";
            div.appendChild(badge);
          }
          // Toggle "enviar a Facebook"
          const toggle = document.createElement("label");
          toggle.className = "image-preview__fb-toggle";
          toggle.title = entry.send_to_facebook
            ? "Se enviará a Facebook"
            : "NO se enviará a Facebook";
          toggle.style.cssText = `
            position:absolute;top:4px;left:4px;
            background:${entry.send_to_facebook ? 'rgba(30,136,229,0.9)' : 'rgba(96,125,139,0.9)'};
            color:white;border-radius:50%;
            width:26px;height:26px;
            display:flex;align-items:center;justify-content:center;
            font-size:14px;cursor:pointer;z-index:2;
            border:2px solid white;
          `;
          toggle.textContent = entry.send_to_facebook ? "✓" : "✕";
          toggle.addEventListener("click", (e) => {
            e.stopPropagation();
            images[idx].send_to_facebook = !images[idx].send_to_facebook;
            renderGrid();
          });
          div.appendChild(toggle);

          const rm = document.createElement("button");
          rm.type = "button";
          rm.className = "image-preview__remove";
          rm.textContent = "×";
          rm.setAttribute("aria-label", "Eliminar imagen");
          rm.addEventListener("click", (e) => {
            e.stopPropagation();
            const [removed] = images.splice(idx, 1);
            if (removed.kind === "new" && removed.url) URL.revokeObjectURL(removed.url);
            renderGrid();
          });
          div.appendChild(rm);

          div.addEventListener("pointerdown", (e) => {
            if (e.target.closest(".image-preview__remove")) return;
            if (e.target.closest(".image-preview__fb-toggle")) return;
            e.preventDefault();
            dragIdx = idx;
            pointerId = e.pointerId;
            div.classList.add("dragging");
            div.setPointerCapture?.(e.pointerId);
          });
          div.addEventListener("pointermove", (e) => {
            if (dragIdx === null || e.pointerId !== pointerId) return;
            const el = document.elementFromPoint(e.clientX, e.clientY);
            const target = el && el.closest(".image-preview");
            if (!target || !fImagesGrid.contains(target)) return;
            const targetIdx = Number(target.dataset.idx);
            if (targetIdx === dragIdx) return;
            const dragEl = fImagesGrid.children[dragIdx];
            const targetEl = fImagesGrid.children[targetIdx];
            if (dragIdx < targetIdx) {
              fImagesGrid.insertBefore(dragEl, targetEl.nextSibling);
            } else {
              fImagesGrid.insertBefore(dragEl, targetEl);
            }
            [images[dragIdx], images[targetIdx]] = [images[targetIdx], images[dragIdx]];
            Array.from(fImagesGrid.children).forEach((c, i) => { c.dataset.idx = String(i); });
            dragIdx = targetIdx;
          });
          const endDrag = (e) => {
            if (e.pointerId !== pointerId) return;
            const el = fImagesGrid.children[dragIdx];
            if (el) el.classList.remove("dragging");
            dragIdx = null;
            pointerId = null;
          };
          div.addEventListener("pointerup", endDrag);
          div.addEventListener("pointercancel", endDrag);
          fImagesGrid.appendChild(div);
        });
      };

      fImagesBtn.addEventListener("click", () => fImages.click());
      fImages.addEventListener("change", () => {
        const incoming = Array.from(fImages.files || []);
        fImages.value = "";
        const errs = [];
        for (const file of incoming) {
          if (!file.type.startsWith("image/")) {
            errs.push(`${file.name}: no es imagen`);
            continue;
          }
          if (file.size > state.config.max_image_mb * 1024 * 1024) {
            errs.push(`${file.name}: excede ${state.config.max_image_mb} MB`);
            continue;
          }
          images.push({
            kind: "new", id: null, file, url: URL.createObjectURL(file),
          });
        }
        if (images.length > state.config.max_images) {
          errs.push(`máximo ${state.config.max_images} imágenes`);
          while (images.length > state.config.max_images) {
            const removed = images.pop();
            if (removed.kind === "new" && removed.url) URL.revokeObjectURL(removed.url);
          }
        }
        if (errs.length) {
          errEl.textContent = errs.join("; ");
          errEl.style.display = "block";
        } else {
          errEl.style.display = "none";
        }
        renderGrid();
      });

      // ─── Preview de ganancia ───
      const updateProfit = () => {
        const t = fCommType.value;
        const price = fPrice.value.trim();

        if (t === "") {
          const retail = Number(fRetail.value);
          const baseP = Number(price);
          if (!Number.isFinite(retail) || !Number.isFinite(baseP) || retail <= 0 || baseP <= 0) {
            fProfitBase.textContent = "—";
            fProfitBase.classList.remove("profit-preview__base--missing");
            fProfitNative.textContent = "";
            return;
          }
          const profit = retail - baseP;
          if (profit < 0) {
            fProfitBase.textContent = "—";
            fProfitBase.classList.add("profit-preview__base--missing");
            fProfitNative.textContent = "El precio al público es menor al del proveedor";
            return;
          }
          fProfitBase.textContent = formatMoney(profit, fCurrency.value);
          fProfitBase.classList.remove("profit-preview__base--missing");
          fProfitNative.textContent = "Ganancia por unidad";
          return;
        }

        const v = fCommValue.value.trim();
        if (!v || !price) {
          fProfitBase.textContent = "—";
          fProfitBase.classList.remove("profit-preview__base--missing");
          fProfitNative.textContent = "";
          return;
        }
        const native = calcNativeProfit(price, t, v);
        if (native === null) {
          fProfitBase.textContent = "—";
          return;
        }
        const commCur = fCommCur.value;
        const baseVal = convert(native, commCur, base, rates);
        if (baseVal === null) {
          fProfitBase.textContent = "— (falta tasa)";
          fProfitBase.classList.add("profit-preview__base--missing");
          fProfitNative.textContent = `Nativa: ${formatMoney(native, commCur)}`;
          return;
        }
        fProfitBase.textContent = formatMoney(baseVal, base);
        fProfitBase.classList.remove("profit-preview__base--missing");
        if (commCur !== base) {
          fProfitNative.textContent = `Nativa: ${formatMoney(native, commCur)}`;
        } else {
          fProfitNative.textContent = "";
        }
      };

      [fPrice, fCommValue, fRetail].forEach((el) =>
        el.addEventListener("input", updateProfit)
      );
      fCommCur.addEventListener("change", updateProfit);
      fCurrency.addEventListener("change", updateProfit);

      syncCommDisabled();
      syncMsg();
      renderGrid();
      updateProfit();
      setTimeout(() => fTitle.focus(), 30);

      // ─── Guardar ───
      saveBtn.addEventListener("click", async () => {
        try {
          errEl.style.display = "none";

          const title = fTitle.value.trim();
          const description = fDesc.value.trim();
          const price = fPrice.value.trim();
          const phoneDigits = fPhone.value.replace(/\D/g, "");
          const providerId = fProvider.value;

          if (!title) return showErr("El título es obligatorio");
          if (!price || Number(price) <= 0) return showErr("El precio debe ser mayor que 0");
          if (phoneDigits.length !== 8) return showErr("El teléfono principal debe tener 8 dígitos");
          if (!providerId) return showErr("Selecciona un proveedor");
          if (images.length > state.config.max_images) return showErr(`Máximo ${state.config.max_images} imágenes`);

          let retailPrice = null;
          if (fCommType.value === "") {
            const rRaw = fRetail.value.trim();
            if (rRaw !== "") {
              const r = Number(rRaw);
              if (!Number.isFinite(r) || r <= 0) return showErr("El precio de venta al público debe ser mayor que 0");
              if (r < Number(price)) return showErr("El precio al público debe ser ≥ precio del proveedor");
              retailPrice = r;
            }
          }

          const payload = {
            title,
            description: description || null,
            price: Number(price),
            price_currency: fCurrency.value,
            contact_phone: "+53" + phoneDigits,
            provider_id: Number(providerId),
            category_id: fCategory.value ? Number(fCategory.value) : null,
            commission_type: null,
            commission_value: null,
            commission_currency: null,
            retail_price: retailPrice,
            payment_methods: [],
            has_messaging: fHasMsg.checked,
            messaging_included: fMsgIncl.checked,
            messaging_list: fMsgList.value.trim() || null,
            internal_notes: fInternalNotes.value.trim() || null,
            identifier: fIdentifier.value.trim() || null,
            ubicacion: fUbicacion.value.trim() || null,
            planta: fPlanta.value || null,
            num_cuartos: fNumCuartos.value !== "" ? Number(fNumCuartos.value) : null,
            is_active: fIsActive.checked,
            price_is_fixed: fPriceFixed.checked,
            min_order_quantity: fMinQty.value ? Number(fMinQty.value) : null,
            min_order_unit: fMinUnit.value.trim() || null,
            pack_size: fPackSize.value ? Number(fPackSize.value) : null,
            commission_value_min: fCommMin.value ? Number(fCommMin.value) : null,
            commission_value_max: fCommMax.value ? Number(fCommMax.value) : null,
            commission_requires_min_qty: fCommReqMin.checked,
            extra_phones: extraPhones.filter((d) => d.length === 8).map((d) => "+53" + d),
            commission_rates: commissionRates
              .filter((r) => r.commission_value !== "" && !isNaN(Number(r.commission_value)))
              .map((r) => ({
                currency: r.currency,
                commission_type: r.commission_type,
                commission_value: Number(r.commission_value),
              })),
            variants: variants
              .filter((v) => v.name && v.price !== "" && !isNaN(Number(v.price)))
              .map((v, i) => {
                const base = {
                  name: v.name.trim(),
                  price: Number(v.price),
                  currency: v.currency,
                  stock: v.stock === null ? null : Number(v.stock),
                  sort_order: i,
                };
                // Comisión propia (opcional)
                if (v.commission_type && v.commission_value !== "" && !isNaN(Number(v.commission_value))) {
                  base.commission_type = v.commission_type;
                  base.commission_value = Number(v.commission_value);
                  base.commission_currency = v.commission_currency || v.currency;
                }
                return base;
              }),
            images_send_to_facebook: images.reduce((acc, img) => {
              if (img.kind === "existing" && img.id != null) {
                acc[img.id] = img.send_to_facebook !== false;
              }
              return acc;
            }, {}),
          };

          if (fCommType.value) {
            const cv = fCommValue.value.trim();
            if (!cv || Number(cv) < 0) return showErr("El valor de la comisión es inválido");
            payload.commission_type = fCommType.value;
            payload.commission_value = Number(cv);
            payload.commission_currency = fCommCur.value;
          }

          fPM.querySelectorAll(".chip").forEach((chip) => {
            const cb = chip.querySelector('input[type="checkbox"]');
            if (cb.checked) payload.payment_methods.push(chip.dataset.pm);
          });

          saveBtn.disabled = true;
          const orig = saveBtn.innerHTML;
          saveBtn.innerHTML = `<span class="spinner"></span> ${isEdit ? "Guardando…" : "Creando…"}`;

          const fd = new FormData();
          fd.append("data", JSON.stringify(payload));

          if (isEdit) {
            const tokens = [];
            let newCounter = 0;
            for (const entry of images) {
              if (entry.kind === "existing") {
                tokens.push(String(entry.id));
              } else {
                tokens.push(`new:${newCounter}`);
                fd.append("new_images", entry.file);
                newCounter++;
              }
            }
            fd.append("order_tokens", JSON.stringify(tokens));
            await api.updateListing(listing.id, fd);
            toastSuccess("Anuncio actualizado");
          } else {
            for (const entry of images) fd.append("images", entry.file);
            await api.createListing(fd);
            toastSuccess("Anuncio creado");
          }

          images.forEach((e) => {
            if (e.kind === "new" && e.url) URL.revokeObjectURL(e.url);
          });
          closeModal();
          window.dispatchEvent(new CustomEvent("refresh-listings"));
          if (onSaved) await onSaved();
        } catch (err) {
          console.error("[listing-form] ERROR:", err);
          saveBtn.disabled = false;
          const el = wrapper.querySelector("#lf-error");
          if (el) {
            el.textContent = "Error: " + (err.message || String(err));
            el.style.display = "block";
          }
        }
      });

      function showErr(msg) {
        errEl.textContent = msg;
        errEl.style.display = "block";
        try {
          errEl.scrollIntoView({ behavior: "smooth", block: "center" });
        } catch (_) { /* ignore */ }
      }
    },
  });
}
