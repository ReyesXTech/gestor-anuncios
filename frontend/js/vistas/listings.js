// Listings view: summary, filters, grid, create/edit form, detail, delete.

import { api } from "../api.js";
import { getState } from "../state.js";
import {
  debounce,
  escapeHtml,
  formatDateShort,
  formatMoney,
  formatMoneyShort,
  highlightMatch,
} from "../utils.js";
import { CURRENCIES, PAYMENT_METHODS, PM_LABELS } from "./listing-utils.js";
import { openListingForm } from "./listing-form.js";
import { openListingDetail } from "./listing-detail.js";
import { openCategoriesManager } from "./categories.js";
import { openModal, closeModal } from "../ui/modal.js";
import { toastError, toastSuccess, toastInfo } from "../ui/toast.js";


function getFilters() {
  return getState().listingsFilters;
}

function buildQuery(filters, baseCurrency) {
  const q = {};
  if (filters.q) q.q = filters.q;
  if (filters.price_op && filters.price_val !== "") {
    q.price_op = filters.price_op;
    q.price_val = filters.price_val;
  }
  if (filters.profit_op && filters.profit_val !== "") {
    q.profit_op = filters.profit_op;
    q.profit_val = filters.profit_val;
  }
  if (filters.providerIds?.length) {
    q.providers = filters.providerIds.join(",");
  }
  if (filters.includeOrphans) {
    q.providers = (q.providers ? q.providers + "," : "") + "orphan";
  }
  if (filters.paymentMethods?.length) {
    q.payment_methods = filters.paymentMethods.join(",");
  }
  const categoryTokens = [];
  if (filters.categoryIds?.length) {
    categoryTokens.push(...filters.categoryIds.map(String));
  }
  if (filters.includeUncategorized) {
    categoryTokens.push("uncategorized");
  }
  if (categoryTokens.length) {
    q.categories = categoryTokens.join(",");
  }
  if (filters.currency) q.currency = filters.currency;
  if (filters.ubicacion) q.ubicacion = filters.ubicacion;
  if (filters.plantas?.length) q.plantas = filters.plantas.join(",");
  if (filters.cuartosMin !== "" && filters.cuartosMin !== null && filters.cuartosMin !== undefined)
    q.cuartos_min = filters.cuartosMin;
  if (filters.cuartosMax !== "" && filters.cuartosMax !== null && filters.cuartosMax !== undefined)
    q.cuartos_max = filters.cuartosMax;
  if (filters.isActive === true) q.is_active = "true";
  else if (filters.isActive === false) q.is_active = "false";
  if (filters.order && filters.order !== "default") q.order = filters.order;
  if (baseCurrency) q.base = baseCurrency;
  return q;
}

function summaryHtml(count, providerCount) {
  return `
    <div class="summary-grid" style="grid-template-columns:1fr 1fr;">
      <div class="summary-card">
        <div class="summary-card__label">Cantidad de anuncios</div>
        <div class="summary-card__value">${count}</div>
      </div>
      <div class="summary-card">
        <div class="summary-card__label">Cantidad de proveedores</div>
        <div class="summary-card__value">${providerCount}</div>
      </div>
    </div>
  `;
}

function filtersPanelHtml(state) {
  const f = state.listingsFilters;
  const providers = state.providers || [];

  const categories = state.categories || [];
  const categoryChips =
    categories
      .map((c) => {
        const active = f.categoryIds.includes(c.id);
        const color = c.color || "#90a4ae";
        return `<label class="chip ${active ? "chip--active" : ""}"
                      data-category-chip="${c.id}"
                      style="${active ? `border-color:${color};color:${color};` : ""}">
          <input type="checkbox" hidden ${active ? "checked" : ""} />
          <span style="width:8px;height:8px;border-radius:50%;background:${color};display:inline-block;"></span>
          ${escapeHtml(c.name)}
        </label>`;
      })
      .join("") +
    `<label class="chip ${f.includeUncategorized ? "chip--active" : ""}" data-uncategorized-chip>
       <input type="checkbox" hidden ${f.includeUncategorized ? "checked" : ""} />
       Sin categoría
     </label>`;

  const providerChips =
    providers
      .map(
        (p) => `
        <label class="chip ${
          f.providerIds.includes(p.id) ? "chip--active" : ""
        }" data-provider-chip="${p.id}">
          <input type="checkbox" hidden ${
            f.providerIds.includes(p.id) ? "checked" : ""
          } />
          ${escapeHtml(p.name)}
        </label>`
      )
      .join("") +
    `<label class="chip ${
      f.includeOrphans ? "chip--active" : ""
    }" data-orphan-chip>
       <input type="checkbox" hidden ${f.includeOrphans ? "checked" : ""} />
       Proveedor eliminado
     </label>`;

  const pmChips = PAYMENT_METHODS.map(
    (pm) => `
      <label class="chip ${
        f.paymentMethods.includes(pm) ? "chip--active" : ""
      }" data-pm-chip="${pm}">
        <input type="checkbox" hidden ${
          f.paymentMethods.includes(pm) ? "checked" : ""
        } />
        ${escapeHtml(PM_LABELS[pm])}
      </label>`
  ).join("");

  const currencyOptions = CURRENCIES.map(
    (c) =>
      `<option value="${c}" ${f.currency === c ? "selected" : ""}>${c}</option>`
  ).join("");

  return `
    <div class="filters-inline">
      <div class="filters-group">
        <span class="filters-group__title">Precio (en ${escapeHtml(
          state.baseCurrency
        )})</span>
        <div class="filters-group__row">
          <select class="select filters-group__op" data-filter="price_op">
            <option value="">—</option>
            <option value="gt" ${f.price_op === "gt" ? "selected" : ""}>&gt;</option>
            <option value="eq" ${f.price_op === "eq" ? "selected" : ""}>=</option>
            <option value="lt" ${f.price_op === "lt" ? "selected" : ""}>&lt;</option>
          </select>
          <input type="number" class="input" data-filter="price_val" placeholder="0"
                 inputmode="decimal" value="${escapeHtml(f.price_val)}" />
        </div>
      </div>

      <div class="filters-group">
        <span class="filters-group__title">Ganancia (en ${escapeHtml(
          state.baseCurrency
        )})</span>
        <div class="filters-group__row">
          <select class="select filters-group__op" data-filter="profit_op">
            <option value="">—</option>
            <option value="gt" ${f.profit_op === "gt" ? "selected" : ""}>&gt;</option>
            <option value="eq" ${f.profit_op === "eq" ? "selected" : ""}>=</option>
            <option value="lt" ${f.profit_op === "lt" ? "selected" : ""}>&lt;</option>
          </select>
          <input type="number" class="input" data-filter="profit_val" placeholder="0"
                 inputmode="decimal" value="${escapeHtml(f.profit_val)}" />
        </div>
      </div>

      <div class="filters-group">
        <span class="filters-group__title">Moneda del precio</span>
        <div class="filters-group__row">
          <select class="select" data-filter="currency">
            <option value="">Todas</option>
            ${currencyOptions}
          </select>
        </div>
      </div>

      <div class="filters-group">
        <span class="filters-group__title">Estado</span>
        <div class="filters-group__row">
          <select class="select" data-filter="isActive">
            <option value="" ${f.isActive === null || f.isActive === undefined ? "selected" : ""}>Todos</option>
            <option value="true" ${f.isActive === true ? "selected" : ""}>Solo activos</option>
            <option value="false" ${f.isActive === false ? "selected" : ""}>Solo inactivos</option>
          </select>
        </div>
      </div>

      <div class="filters-group">
        <span class="filters-group__title">Ubicación</span>
        <div class="filters-group__row">
          <input type="text" class="input" data-filter="ubicacion"
                 placeholder="Vedado, Centro Habana…"
                 value="${escapeHtml(f.ubicacion || "")}" />
        </div>
      </div>

      <div class="filters-group">
        <span class="filters-group__title">Planta</span>
        <div class="chips">
          ${["bajos","altos","biplanta","triplanta","otro"].map((p) => {
            const active = (f.plantas || []).includes(p);
            return `<label class="chip ${active ? "chip--active" : ""}" data-planta-chip="${p}">
              <input type="checkbox" hidden ${active ? "checked" : ""} />
              ${p.charAt(0).toUpperCase() + p.slice(1)}
            </label>`;
          }).join("")}
        </div>
      </div>

      <div class="filters-group">
        <span class="filters-group__title">Cuartos</span>
        <div class="filters-group__row">
          <input type="number" class="input" data-filter="cuartosMin"
                 placeholder="Mín" min="0" step="1"
                 value="${escapeHtml(String(f.cuartosMin ?? ""))}" style="max-width:100px;" />
          <span style="color:var(--text-muted);">—</span>
          <input type="number" class="input" data-filter="cuartosMax"
                 placeholder="Máx" min="0" step="1"
                 value="${escapeHtml(String(f.cuartosMax ?? ""))}" style="max-width:100px;" />
        </div>
      </div>
    </div>

    <div class="filters-group">
      <span class="filters-group__title">Categorías</span>
      <div class="chips">${categoryChips}</div>
    </div>

    <div class="filters-group">
      <span class="filters-group__title">Proveedores</span>
      <div class="chips">${providerChips}</div>
    </div>

    <div class="filters-group">
      <span class="filters-group__title">Formas de pago</span>
      <div class="chips">${pmChips}</div>
    </div>

    <div class="filters-group__row" style="justify-content:flex-end;">
      <button type="button" class="btn btn--ghost btn--sm" data-action="clear-filters">Limpiar filtros</button>
    </div>
  `;
}

function categoryBadgeHtml(l) {
  const cat = l.category;
  if (!cat) return "";
  const color = cat.color || "#90a4ae";
  // Semi-transparent background using the hex color
  return `<span class="category-badge" style="
      background: ${escapeHtml(color)}22;
      border-color: ${escapeHtml(color)}66;
      color: ${escapeHtml(color)};
    ">
    <span class="category-badge__dot" style="background:${escapeHtml(color)};"></span>
    ${escapeHtml(cat.name)}
  </span>`;
}

function cardHtml(l, query) {
  const imgs = l.images || [];
  const slides = imgs
    .map((img) => `<div class="listing-card__slide"><img loading="lazy" src="${escapeHtml(img.url)}" alt="" /></div>`)
    .join("");
  const dots = imgs.length > 1
    ? `<div class="listing-card__dots">${imgs.map((_, i) => `<span class="listing-card__dot ${i === 0 ? "listing-card__dot--active" : ""}"></span>`).join("")}</div>`
    : "";
  const arrows = imgs.length > 1
    ? `<button type="button" class="listing-card__arrow listing-card__arrow--left" aria-label="Anterior">‹</button>
       <button type="button" class="listing-card__arrow listing-card__arrow--right" aria-label="Siguiente">›</button>`
    : "";

  const titleHtml = query ? highlightMatch(l.title, query) : escapeHtml(l.title);
  const identifierBadge = l.identifier
    ? ` <span class="badge">${escapeHtml(l.identifier)}</span>`
    : "";
  const inactiveBadge = !l.is_active
    ? ` <span class="badge badge--warning">Inactivo</span>`
    : "";
  const orphanBadge = l.orphan ? ` <span class="badge badge--danger">Proveedor eliminado</span>` : "";
  const providerPhone = l.provider?.phone || l.contact_phone;

  const hasCommission = !!l.commission_type && l.native_profit !== null;

  let priceBlock;
  if (hasCommission) {
    // Commission mode: price = what provider wants. Commission = profit.
    const orig = formatMoney(l.price, l.price_currency);
    let html = `<div class="listing-card__price">${escapeHtml(orig)}</div>`;
    if (l.price_currency !== l.base_currency && l.base_price != null) {
      html += `<div class="listing-card__base-equiv">≈ ${escapeHtml(formatMoney(l.base_price, l.base_currency))}</div>`;
    }
    const ct = l.commission_text || "";
    if (l.base_profit != null) {
      const baseTxt = formatMoney(l.base_profit, l.base_currency);
      const nativeTxt = l.commission_currency && l.commission_currency !== l.base_currency
        ? formatMoney(l.native_profit, l.commission_currency)
        : null;
      html += `
        <div class="listing-card__commission">${escapeHtml(ct)}</div>
        <div class="listing-card__profit">💰 ${escapeHtml(baseTxt)}${
          nativeTxt ? ` <span class="listing-card__native">(${escapeHtml(nativeTxt)})</span>` : ""
        }</div>
      `;
    } else {
      html += `
        <div class="listing-card__commission">${escapeHtml(ct)}</div>
        <div class="listing-card__profit listing-card__profit--missing"
             title="Falta la tasa de ${escapeHtml(l.missing_rate_for || "")}">Ganancia: — (falta tasa)</div>
      `;
    }
    priceBlock = html;
  } else {
    // No commission: retail price is the star, markup is the profit.
    const retail = l.retail_price;
    const providerPrice = l.price;
    let html;
    if (retail != null) {
      html = `<div class="listing-card__price">${escapeHtml(formatMoney(retail, l.price_currency))}</div>`;
      const markup = l.retail_profit_per_unit;
      if (markup != null && markup > 0) {
        html += `<div class="listing-card__profit">💵 ${escapeHtml(formatMoney(markup, l.price_currency))} <span class="listing-card__native">por unidad</span></div>`;
      }
      html += `<div class="listing-card__commission">Proveedor: ${escapeHtml(formatMoney(providerPrice, l.price_currency))}</div>`;
    } else {
      html = `<div class="listing-card__price">${escapeHtml(formatMoney(providerPrice, l.price_currency))}</div>`;
      html += `<div class="listing-card__commission" style="color:var(--warning);">Precio al público sin definir</div>`;
    }
    priceBlock = html;
  }

  return `
    <article class="card card--hoverable listing-card ${l.orphan ? "listing-card--orphan" : ""} ${!l.is_active ? "listing-card--inactive" : ""}"
             data-listing-id="${l.id}">
      <div class="listing-card__media">
        <div class="listing-card__carousel" data-carousel>${slides}</div>
        ${arrows}
        ${dots}
        ${(l.images || []).length > 1 ? `<div class="listing-card__img-count">📷 ${l.images.length}</div>` : ""}
      </div>
      <div class="listing-card__body">
        ${categoryBadgeHtml(l)}
        <div class="listing-card__title">${identifierBadge}${inactiveBadge}${titleHtml}${orphanBadge}</div>
        <div class="listing-card__date" style="font-size:11px;color:var(--text-dim);">Creado: ${escapeHtml(formatDateShort(l.created_at))}${l.updated_at && l.updated_at !== l.created_at ? ` · Editado: ${escapeHtml(formatDateShort(l.updated_at))}` : ""}</div>
        ${priceBlock}
        ${salesBadgesHtml(l)}
        <div class="listing-card__footer">
          <span>📞 ${escapeHtml(providerPhone)}</span>
          ${l.provider ? `<span>${escapeHtml(l.provider.name)}</span>` : ""}
        </div>
      </div>
    </article>
  `;
}

function salesBadgesHtml(l) {
  const count = l.sales_count || 0;
  if (count === 0) {
    return `<div class="listing-card__sales"><span class="badge">Sin ventas</span></div>`;
  }

  const qtyTotal = l.sales_quantity_total || 0;
  const pendingCount = l.sales_pending_count || 0;
  const commissions = l.sales_commission || [];

  const commBadges = commissions
    .map(
      (c) =>
        `<span class="badge badge--success">${escapeHtml(c.currency)} ${escapeHtml(
          formatMoneyShort(c.total)
        )}</span>`
    )
    .join(" ");

  const pendingBadge =
    pendingCount > 0
      ? `<span class="badge badge--warning">⚠ ${pendingCount} pendiente${
          pendingCount === 1 ? "" : "s"
        }</span>`
      : "";

  return `
    <div class="listing-card__sales">
      <span class="badge badge--accent">✅ ${count} venta${
    count === 1 ? "" : "s"
  } · ${qtyTotal} u.</span>
      ${commBadges}
      ${pendingBadge}
    </div>
  `;
}

function skeletonCardsHtml() {
  return `
    <div class="grid-cards">
      ${Array.from({ length: 6 })
        .map(
          () => `
        <div class="card" style="overflow:hidden;">
          <div class="skeleton" style="aspect-ratio:4/3;width:100%;"></div>
          <div style="padding:12px;display:flex;flex-direction:column;gap:8px;">
            <div class="skeleton" style="height:18px;width:80%;"></div>
            <div class="skeleton" style="height:24px;width:50%;"></div>
            <div class="skeleton" style="height:14px;width:60%;"></div>
          </div>
        </div>`
        )
        .join("")}
    </div>`;
}

function setupCarousel(mediaEl) {
  const carousel = mediaEl.querySelector("[data-carousel]");
  if (!carousel) return;
  const dots = mediaEl.querySelectorAll(".listing-card__dot");
  if (dots.length < 2) return;

  let raf = null;
  const update = () => {
    raf = null;
    const w = carousel.clientWidth || 1;
    const idx = Math.round(carousel.scrollLeft / w);
    dots.forEach((d, i) =>
      d.classList.toggle("listing-card__dot--active", i === idx)
    );
  };
  carousel.addEventListener(
    "scroll",
    () => {
      if (raf) return;
      raf = requestAnimationFrame(update);
    },
    { passive: true }
  );

  const prev = mediaEl.querySelector(".listing-card__arrow--left");
  const next = mediaEl.querySelector(".listing-card__arrow--right");
  if (prev) {
    prev.addEventListener("click", (e) => {
      e.stopPropagation();
      carousel.scrollBy({ left: -carousel.clientWidth, behavior: "smooth" });
    });
  }
  if (next) {
    next.addEventListener("click", (e) => {
      e.stopPropagation();
      carousel.scrollBy({ left: carousel.clientWidth, behavior: "smooth" });
    });
  }
}

let _currentRoot = null;

function _onOpenListingForm() {
  if (!_currentRoot) return;
  openListingForm({ listing: null, onSaved: () => refresh(_currentRoot) });
}
window.addEventListener("open-listing-form", _onOpenListingForm);

function _onOpenAutomationPublish() {
  if (!_currentRoot) return;
  openAutomationPublishModal(_currentRoot);
}
window.addEventListener("open-automation-publish", _onOpenAutomationPublish);

export async function mount(root) {
  _currentRoot = root;
  const state = getState();
  const f = state.listingsFilters;

  if (f._lastBase !== state.baseCurrency) {
    if (f.price_val || f.profit_val) {
      f.price_op = "";
      f.price_val = "";
      f.profit_op = "";
      f.profit_val = "";
      toastInfo(
        `Filtros de precio/ganancia limpiados (base: ${state.baseCurrency})`
      );
    }
    f._lastBase = state.baseCurrency;
  }

  const panelOpen = f._panelOpen || false;

  root.innerHTML = `
    <div class="view-header">
      <div class="view-header__top">
        <h2 class="view-header__title">Anuncios</h2>
        <div class="view-header__actions">
          <button type="button" class="btn btn--ghost" id="listings-categories">Categorías</button>
          <button type="button" class="btn btn--ghost" id="listings-fb-login">🔑 Facebook</button>
          <button type="button" class="btn btn--ghost" id="listings-fb-publish">📤 Publicar</button>
          <button type="button" class="btn btn--ghost" id="listings-fb-logs">📜 Logs</button>
          <button type="button" class="btn btn--ghost" id="listings-export">📥 Exportar JSON</button>
          <button class="btn btn--primary" id="listings-new">+ Agregar anuncio</button>
        </div>
      </div>
    </div>

    <div id="listings-summary">${skeletonCardsHtml()}</div>

    <div class="controls">
      <div class="controls__row">
        <input type="search" class="input controls__search" id="listings-search"
               placeholder="Buscar por título o descripción..." value="${escapeHtml(f.q)}" />
        <button type="button" class="btn btn--ghost" id="listings-toggle-filters">Filtros</button>
        <select class="select" id="listings-order" style="max-width:220px;">
          <option value="default" ${f.order === "default" ? "selected" : ""}>Orden por defecto</option>
          <option value="price_asc" ${f.order === "price_asc" ? "selected" : ""}>Precio: menor a mayor</option>
          <option value="price_desc" ${f.order === "price_desc" ? "selected" : ""}>Precio: mayor a menor</option>
          <option value="profit_asc" ${f.order === "profit_asc" ? "selected" : ""}>Ganancia: menor a mayor</option>
          <option value="profit_desc" ${f.order === "profit_desc" ? "selected" : ""}>Ganancia: mayor a menor</option>
        </select>
      </div>
      <div class="filters-panel ${panelOpen ? "filters-panel--open" : ""}" id="listings-filters">
        ${filtersPanelHtml(state)}
      </div>
    </div>

    <div id="listings-grid">${skeletonCardsHtml()}</div>
  `;

  root.querySelector("#listings-new").addEventListener("click", () => {
    openListingForm({ listing: null, onSaved: () => refresh(root) });
  });

  root.querySelector("#listings-export").addEventListener("click", async () => {
    const btn = root.querySelector("#listings-export");
    const origText = btn.textContent;
    btn.disabled = true;
    btn.textContent = "⏳ Generando...";

    try {
      // Extraer los filtros actuales del estado
      const query = buildQuery(f, state.baseCurrency);
      
      // Construir la URL con los filtros reales (múltiples)
      let url = "/api/listings/export";
      const params = new URLSearchParams();
      if (query.categories) params.append("categories", query.categories);
      if (query.providers) params.append("providers", query.providers);
      
      if (params.toString()) url += "?" + params.toString();

      // Hacer la petición
      const response = await fetch(url);
      if (!response.ok) throw new Error("Error en el servidor");
      
      const data = await response.json();
      
      // Descargar el archivo
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const downloadUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = `anuncios_export_${new Date().toISOString().slice(0,10)}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(downloadUrl);
      
      toastSuccess("Exportación completada");
    } catch (err) {
      toastError("No se pudo exportar: " + err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = origText;
    }
  });

  root.querySelector("#listings-categories").addEventListener("click", () => {
    openCategoriesManager(() => refresh(root));
  });

  root.querySelector("#listings-fb-login").addEventListener("click", () => {
    openAutomationLoginModal();
  });
  root.querySelector("#listings-fb-publish").addEventListener("click", () => {
    openAutomationPublishModal(root);
  });
  root.querySelector("#listings-fb-logs").addEventListener("click", () => {
    openAutomationLogsModal();
  });

  const searchInput = root.querySelector("#listings-search");
  const onSearch = debounce((val) => {
    f.q = val.trim();
    refresh(root);
  }, 300);
  searchInput.addEventListener("input", (e) => onSearch(e.target.value));

  const orderSelect = root.querySelector("#listings-order");
  orderSelect.addEventListener("change", () => {
    f.order = orderSelect.value;
    refresh(root);
  });

  const filtersPanel = root.querySelector("#listings-filters");
  const toggleBtn = root.querySelector("#listings-toggle-filters");
  toggleBtn.addEventListener("click", () => {
    const open = filtersPanel.classList.toggle("filters-panel--open");
    f._panelOpen = open;
  });

  filtersPanel.addEventListener("input", (e) => {
    const t = e.target;
    if (t.matches("[data-filter]")) {
      f[t.dataset.filter] = t.value;
      refresh(root);
    }
  });
  filtersPanel.addEventListener("change", (e) => {
    const t = e.target;
    if (t.matches("select[data-filter]")) {
      const key = t.dataset.filter;
      if (key === "isActive") {
        f.isActive = t.value === "" ? null : t.value === "true";
      } else {
        f[key] = t.value;
      }
      refresh(root);
    }
  });

  filtersPanel.querySelectorAll("[data-category-chip]").forEach((chip) => {
    chip.addEventListener("click", (e) => {
      e.preventDefault();
      const id = Number(chip.dataset.categoryChip);
      const idx = f.categoryIds.indexOf(id);
      if (idx === -1) f.categoryIds.push(id);
      else f.categoryIds.splice(idx, 1);
      chip.classList.toggle("chip--active");
      refresh(root);
    });
  });

  const uncatChip = filtersPanel.querySelector("[data-uncategorized-chip]");
  if (uncatChip) {
    uncatChip.addEventListener("click", (e) => {
      e.preventDefault();
      f.includeUncategorized = !f.includeUncategorized;
      uncatChip.classList.toggle("chip--active");
      refresh(root);
    });
  }

  filtersPanel.querySelectorAll("[data-provider-chip]").forEach((chip) => {
    chip.addEventListener("click", (e) => {
      e.preventDefault();
      const id = Number(chip.dataset.providerChip);
      const idx = f.providerIds.indexOf(id);
      if (idx === -1) f.providerIds.push(id);
      else f.providerIds.splice(idx, 1);
      chip.classList.toggle("chip--active");
      refresh(root);
    });
  });

  const orphanChip = filtersPanel.querySelector("[data-orphan-chip]");
  if (orphanChip) {
    orphanChip.addEventListener("click", (e) => {
      e.preventDefault();
      f.includeOrphans = !f.includeOrphans;
      orphanChip.classList.toggle("chip--active");
      refresh(root);
    });
  }

  filtersPanel.querySelectorAll("[data-pm-chip]").forEach((chip) => {
    chip.addEventListener("click", (e) => {
      e.preventDefault();
      const pm = chip.dataset.pmChip;
      const idx = f.paymentMethods.indexOf(pm);
      if (idx === -1) f.paymentMethods.push(pm);
      else f.paymentMethods.splice(idx, 1);
      chip.classList.toggle("chip--active");
      refresh(root);
    });
  });

  filtersPanel.querySelectorAll("[data-planta-chip]").forEach((chip) => {
    chip.addEventListener("click", (e) => {
      e.preventDefault();
      const planta = chip.dataset.plantaChip;
      if (!f.plantas) f.plantas = [];
      const idx = f.plantas.indexOf(planta);
      if (idx === -1) f.plantas.push(planta);
      else f.plantas.splice(idx, 1);
      chip.classList.toggle("chip--active");
      refresh(root);
    });
  });

  const clearBtn = filtersPanel.querySelector('[data-action="clear-filters"]');
  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      f.q = "";
      f.price_op = "";
      f.price_val = "";
      f.profit_op = "";
      f.profit_val = "";
      f.providerIds = [];
      f.includeOrphans = false;
      f.categoryIds = [];
      f.includeUncategorized = false;
      f.paymentMethods = [];
      f.currency = "";
      f.ubicacion = "";
      f.plantas = [];
      f.cuartosMin = "";
      f.cuartosMax = "";
      f.isActive = null;
      f.order = "default";
      mount(root);
    });
  }

  await refresh(root);
}

async function refresh(root) {
  const state = getState();
  const f = state.listingsFilters;

  const summaryEl = root.querySelector("#listings-summary");
  const gridEl = root.querySelector("#listings-grid");
  if (!summaryEl || !gridEl) return;

  gridEl.innerHTML = skeletonCardsHtml();
  try {
    const query = buildQuery(f, state.baseCurrency);
    const listings = await api.listListings(query);

    // Conteos derivados del resultado filtrado (no del total global):
    //   - Cantidad de anuncios = listings.length
    //   - Cantidad de proveedores = proveedores únicos con al menos 1 anuncio
    const providerIds = new Set();
    for (const l of listings) {
      if (l.provider?.id != null) providerIds.add(l.provider.id);
    }
    summaryEl.innerHTML = summaryHtml(listings.length, providerIds.size);

    if (!listings.length) {
      gridEl.innerHTML = `
        <div class="empty">
          <div class="empty__title">Sin anuncios</div>
          <div class="empty__hint">Crea uno con "+ Agregar anuncio" o ajusta los filtros.</div>
        </div>`;
      return;
    }
    gridEl.innerHTML = `<div class="grid-cards">${listings
      .map((l) => cardHtml(l, f.q))
      .join("")}</div>`;

    gridEl.querySelectorAll(".listing-card").forEach((card) => {
      const media = card.querySelector(".listing-card__media");
      if (media) setupCarousel(media);

      const id = Number(card.dataset.listingId);
      const listing = listings.find((l) => l.id === id);
      card.addEventListener("click", (e) => {
        if (e.target.closest(".listing-card__arrow")) return;
        openListingDetail(id, () => refresh(root));
      });
    });
  } catch (err) {
    gridEl.innerHTML = `
      <div class="empty">
        <div class="empty__title">Error al cargar anuncios</div>
        <div class="empty__hint">${escapeHtml(err.message || String(err))}</div>
      </div>`;
  }
}


// ══════════════════════════════════════════════════════════════
// AUTOMATION — 3 modales
// ══════════════════════════════════════════════════════════════

// ---- Modal 1: Login ----
function openAutomationLoginModal() {
  const body = document.createElement("div");
  body.style.display = "flex";
  body.style.flexDirection = "column";
  body.style.gap = "14px";
  body.innerHTML = `
    <p style="color:var(--text-muted);line-height:1.6;">
      Al pulsar <strong>Iniciar</strong> se abrirá Chrome con tu perfil.
      Inicia sesión en Facebook dentro de esa ventana.
      Cuando estés en el feed, pulsa <strong>Ya terminé</strong> aquí.
    </p>
    <div id="al-status" style="font-family:var(--font-mono);font-size:12px;background:var(--bg-elev-1);border-radius:var(--radius);padding:10px;max-height:200px;overflow-y:auto;white-space:pre-wrap;"></div>
  `;

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";

  const startBtn = document.createElement("button");
  startBtn.type = "button";
  startBtn.className = "btn btn--primary";
  startBtn.textContent = "Iniciar";

  const confirmBtn = document.createElement("button");
  confirmBtn.type = "button";
  confirmBtn.className = "btn btn--primary";
  confirmBtn.textContent = "Ya terminé";
  confirmBtn.disabled = true;
  confirmBtn.style.display = "none";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn btn--ghost";
  cancelBtn.textContent = "Cerrar";
  cancelBtn.addEventListener("click", () => closeModal());

  footer.appendChild(startBtn);
  footer.appendChild(confirmBtn);
  footer.appendChild(cancelBtn);

  let currentJobId = null;
  let pollTimer = null;

  const statusEl = () => body.querySelector("#al-status");

  const startPolling = () => {
    stopPolling();
    pollTimer = setInterval(async () => {
      if (!currentJobId) return;
      try {
        const st = await api.getAutomationStatus(currentJobId, 40);
        statusEl().textContent = (st.logs_tail || []).join("\n") || "(esperando…)";
        statusEl().scrollTop = statusEl().scrollHeight;
        if (st.status !== "running") {
          stopPolling();
          startBtn.style.display = "";
          confirmBtn.style.display = "none";
          confirmBtn.disabled = true;
          if (st.status === "success") {
            toastSuccess("Sesión guardada");
          } else if (st.status === "cancelled") {
            toastInfo("Login cancelado");
          } else {
            toastError("El login falló. Revisa los logs.");
          }
        }
      } catch (e) { /* silencioso */ }
    }, 2000);
  };
  const stopPolling = () => { if (pollTimer) clearInterval(pollTimer); pollTimer = null; };

  startBtn.addEventListener("click", async () => {
    startBtn.disabled = true;
    try {
      const r = await api.startAutomationLogin();
      currentJobId = r.job_id;
      startBtn.style.display = "none";
      confirmBtn.style.display = "";
      confirmBtn.disabled = false;
      toastInfo("Chrome se está abriendo…");
      startPolling();
    } catch (e) {
      startBtn.disabled = false;
      toastError(e.message);
    }
  });

  confirmBtn.addEventListener("click", async () => {
    if (!currentJobId) return;
    try {
      await api.confirmAutomationLogin(currentJobId);
      toastSuccess("ENTER enviado. El script cerrará Chrome en unos segundos.");
      confirmBtn.disabled = true;
    } catch (e) {
      toastError(e.message);
    }
  });

  openModal({
    title: "Conectar con Facebook",
    body, footer, className: "modal--narrow",
    onClose: stopPolling,
  });
}

// ---- Modal 2: Publicar ----
function openAutomationPublishModal(root) {
  const state = getState();
  const categories = state.categories || [];
  const providers = state.providers || [];

  const body = document.createElement("div");
  body.style.display = "flex";
  body.style.flexDirection = "column";
  body.style.gap = "14px";

  const catHtml = categories.map((c) => `
    <label style="display:flex;gap:8px;align-items:center;">
      <input type="checkbox" data-cat="${c.id}">
      <span>${escapeHtml(c.name)}</span>
      <span style="color:var(--text-muted);font-size:12px;">(${c.listing_count || 0})</span>
    </label>`).join("");

  const provHtml = providers.map((p) => `
    <label style="display:flex;gap:8px;align-items:center;">
      <input type="checkbox" data-prov="${p.id}">
      <span>${escapeHtml(p.name)}</span>
      <span style="color:var(--text-muted);font-size:12px;">(${p.listing_count || 0})</span>
    </label>`).join("");

  body.innerHTML = `
    <div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;">
        <input type="checkbox" id="ap-all-cats"> Todas las categorías
      </label>
      <div id="ap-cats" style="display:flex;flex-direction:column;gap:6px;margin-top:8px;padding-left:24px;">
        ${catHtml}
      </div>
    </div>
    <div>
      <label style="display:flex;gap:8px;align-items:center;font-weight:600;">
        <input type="checkbox" id="ap-all-provs"> Todos los proveedores
      </label>
      <div id="ap-provs" style="display:flex;flex-direction:column;gap:6px;margin-top:8px;padding-left:24px;">
        ${provHtml}
      </div>
    </div>
    <div class="filters-inline" style="margin-top:8px;">
      <div class="field">
        <label class="field__label" for="ap-batch">Tamaño de lote (round-robin)</label>
        <input type="number" class="input" id="ap-batch" min="0" max="50"
               step="1" inputmode="numeric" placeholder="0" value="0" />
        <span class="field__hint">N anuncios por categoría antes de cambiar. 0 = sin round-robin.</span>
      </div>
      <div class="field">
        <label class="field__label">Modo</label>
        <select class="select" id="ap-mode">
          <option value="fresh">Empezar de cero</option>
          <option value="resume">Retomar (continuar donde quedó)</option>
        </select>
        <span class="field__hint" id="ap-mode-hint"></span>
      </div>
    </div>
    <p style="color:var(--text-muted);font-size:12px;margin:0;">
      Deja todo desmarcado para publicar TODO.
    </p>
  `;

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";

  const publishBtn = document.createElement("button");
  publishBtn.type = "button";
  publishBtn.className = "btn btn--primary";
  publishBtn.textContent = "Publicar";

  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "btn btn--ghost";
  cancelBtn.textContent = "Cancelar";
  cancelBtn.addEventListener("click", () => closeModal());

  footer.appendChild(cancelBtn);
  footer.appendChild(publishBtn);

  openModal({
    title: "Publicar en Facebook",
    body, footer, className: "modal--wide",
    onMount: async (wrapper) => {
      const allCats = wrapper.querySelector("#ap-all-cats");
      const allProvs = wrapper.querySelector("#ap-all-provs");
      const fBatch = wrapper.querySelector("#ap-batch");
      const fMode = wrapper.querySelector("#ap-mode");
      const modeHint = wrapper.querySelector("#ap-mode-hint");

      // Consultar estado guardado para mostrar info al usuario
      try {
        const st = await api.getAutomationState();
        if (st.exists) {
          modeHint.textContent = `Hay un job incompleto: ${st.completados_count} anuncios completados.`;
          if (st.batch_size) fBatch.value = st.batch_size;
          // Si hay estado y no está vivo, preseleccionar "retomar"
          if (st.puede_retomar) fMode.value = "resume";
        } else {
          modeHint.textContent = "No hay estado previo.";
          fMode.value = "fresh";
        }
        if (st.job_vivo) {
          modeHint.textContent += " (Hay un job corriendo ahora mismo)";
        }
      } catch (_e) {
        modeHint.textContent = "";
      }

      allCats.addEventListener("change", () => {
        wrapper.querySelectorAll("[data-cat]").forEach((cb) => {
          cb.checked = false;
          cb.disabled = allCats.checked;
        });
      });
      allProvs.addEventListener("change", () => {
        wrapper.querySelectorAll("[data-prov]").forEach((cb) => {
          cb.checked = false;
          cb.disabled = allProvs.checked;
        });
      });

      publishBtn.addEventListener("click", async () => {
        const cats = [...wrapper.querySelectorAll("[data-cat]:checked")]
          .map((cb) => Number(cb.dataset.cat));
        const provs = [...wrapper.querySelectorAll("[data-prov]:checked")]
          .map((cb) => Number(cb.dataset.prov));

        try {
          const batchSize = Number(fBatch.value) || 0;
          const mode = fMode.value || "resume";
          const r = await api.startAutomationPublish({
            categories: cats,
            providers: provs,
            order: "created_desc",
            max_pages: 5,
            batch_size: batchSize,
            mode: mode,
          });
          toastSuccess("Publicación iniciada");
          closeModal();
          openAutomationProgressModal(r.job_id);
        } catch (e) {
          toastError(e.message);
        }
      });
    },
  });
}

// ---- Modal 3: Progreso ----
function openAutomationProgressModal(jobId) {
  const body = document.createElement("div");
  body.style.display = "flex";
  body.style.flexDirection = "column";
  body.style.gap = "10px";
  body.innerHTML = `
    <div id="ap-status" style="font-weight:600;">Iniciando…</div>
    <div id="ap-progress" style="color:var(--text-muted);font-size:13px;"></div>
    <pre id="ap-logs" style="
      font-family:var(--font-mono);font-size:11px;
      background:var(--bg-elev-1);border-radius:var(--radius);
      padding:10px;max-height:340px;overflow-y:auto;
      white-space:pre-wrap;margin:0;
    "></pre>
  `;

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";

  const stopBtn = document.createElement("button");
  stopBtn.type = "button";
  stopBtn.className = "btn btn--danger";
  stopBtn.textContent = "Detener";

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn btn--ghost";
  closeBtn.textContent = "Cerrar";
  closeBtn.addEventListener("click", () => closeModal());

  footer.appendChild(stopBtn);
  footer.appendChild(closeBtn);

  let pollTimer = null;
  let lastLen = 0;

  const tick = async () => {
    try {
      const st = await api.getAutomationStatus(jobId, 1000);
      const statusEl = body.querySelector("#ap-status");
      const progEl = body.querySelector("#ap-progress");
      const logEl = body.querySelector("#ap-logs");

      const p = st.progress || {};
      if (p.total_anuncios) {
        progEl.textContent = `Anuncio ${p.anuncio_actual || "?"}/${p.total_anuncios} · Tanda ${p.tanda_actual || 0} · Grupos acumulados: ${p.grupos_acumulados || 0}`;
      }

      const icons = { running: "⏳", success: "✅", failed: "❌", cancelled: "🛑" };
      statusEl.textContent = `${icons[st.status] || ""} ${st.status.toUpperCase()}`;

      // Solo reescribir si el contenido cambió (anti-parpadeo)
      const newText = (st.logs_tail || []).join("\n");
      if (newText.length !== lastLen) {
        const atBottom = logEl.scrollTop + logEl.clientHeight >= logEl.scrollHeight - 20;
        logEl.textContent = newText;
        if (atBottom) logEl.scrollTop = logEl.scrollHeight;
        lastLen = newText.length;
      }

      if (st.status !== "running") {
        clearInterval(pollTimer);
        stopBtn.disabled = true;
        stopBtn.textContent = "Terminado";
      }
    } catch (e) { /* silencioso */ }
  };

  stopBtn.addEventListener("click", async () => {
    if (!confirm("¿Detener la publicación? El avance se guardará.")) return;
    try {
      await api.stopAutomationJob(jobId);
      toastInfo("Deteniendo…");
    } catch (e) {
      toastError(e.message);
    }
  });

  openModal({
    title: "Progreso de publicación",
    body, footer, className: "modal--wide",
    onClose: () => { if (pollTimer) clearInterval(pollTimer); },
  });

  tick();
  pollTimer = setInterval(tick, 2000);
}

// ---- Modal 4: Logs ----
function openAutomationLogsModal() {
  const body = document.createElement("div");
  body.style.display = "flex";
  body.style.flexDirection = "column";
  body.style.gap = "10px";
  body.innerHTML = `
    <pre id="al-logs" style="
      font-family:var(--font-mono);font-size:11px;
      background:var(--bg-elev-1);border-radius:var(--radius);
      padding:10px;max-height:60vh;overflow-y:auto;
      white-space:pre-wrap;margin:0;
    ">(cargando…)</pre>
  `;

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "btn btn--ghost";
  copyBtn.textContent = "Copiar todo";

  const refreshBtn = document.createElement("button");
  refreshBtn.type = "button";
  refreshBtn.className = "btn btn--ghost";
  refreshBtn.textContent = "Actualizar";

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "btn btn--ghost";
  closeBtn.textContent = "Cerrar";
  closeBtn.addEventListener("click", () => closeModal());

  footer.appendChild(copyBtn);
  footer.appendChild(refreshBtn);
  footer.appendChild(closeBtn);

  let pollTimer = null;
  let lastLen = 0;
  let autoRefresh = true;

  const load = async () => {
    try {
      // Leer primero el log del último job (persistente).
      // Si hay un job vivo, esa función ya devuelve su log también
      // porque el archivo actual es el más reciente.
      const { lines } = await api.getAutomationLastLogs(1500);
      const logEl = body.querySelector("#al-logs");
      const newText = (lines || []).join("\n") || "(sin logs)";
      if (newText.length !== lastLen) {
        const atBottom = logEl.scrollTop + logEl.clientHeight >= logEl.scrollHeight - 20;
        logEl.textContent = newText;
        if (atBottom) logEl.scrollTop = logEl.scrollHeight;
        lastLen = newText.length;
      }
    } catch (e) { /* silencioso */ }
  };

  copyBtn.addEventListener("click", async () => {
    const text = body.querySelector("#al-logs").textContent;
    try {
      await navigator.clipboard.writeText(text);
      toastSuccess("Logs copiados");
    } catch {
      toastError("No se pudo copiar");
    }
  });

  refreshBtn.addEventListener("click", () => { lastLen = 0; load(); });

  // Pausar auto-refresh al hacer hover/copy
  const logEl = body.querySelector("#al-logs");
  logEl.addEventListener("mouseenter", () => { autoRefresh = false; });
  logEl.addEventListener("mouseleave", () => { autoRefresh = true; });

  openModal({
    title: "Logs del último job",
    body, footer, className: "modal--wide",
    onMount: () => {
      load();
      pollTimer = setInterval(() => { if (autoRefresh) load(); }, 2000);
    },
    onClose: () => { if (pollTimer) clearInterval(pollTimer); },
  });
}
