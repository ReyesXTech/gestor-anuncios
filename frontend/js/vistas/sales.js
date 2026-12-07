// Sales view: summary, rankings, filters, list (flat/grouped), weekly, detail, edit, delete.

import { api } from "../api.js";
import {
  escapeHtml,
  formatMoney,
  formatMoneyShort,
  formatDate,
  formatDateShort,
} from "../utils.js";
import { toastError, toastSuccess } from "../ui/toast.js";
import { openModal, closeModal, confirmModal } from "../ui/modal.js";

let _syncModeButtons = null;

const CURRENCIES = ["CUP", "USD", "MLC", "EUR"];
const PM_LABELS = {
  transfer: "Transferencia",
  cup_cash: "CUP efectivo",
  usd_cash: "USD efectivo",
  mlc: "MLC",
};
const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

// ---- module-level state ----
const filters = {
  from_date: "",
  to_date: "",
  listing_id: null,
  collection_status: "",
  payment_method: "",
  currency: "",
  order: "date_desc",
  view: "flat",       // flat | grouped
  mode: "list",       // list | weekly
  weekYear: null,
  weekNum: null,
  rankingsOpen: false,
  _panelOpen: false,
};

// ============================================================
// Date helpers (ISO week)
// ============================================================
function currentISOWeek() {
  const now = new Date();
  const d = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil(((d - yearStart) / 86400000 + 1) / 7);
  return { year: d.getUTCFullYear(), week: weekNo };
}

function shiftWeek(year, week, delta) {
  // Compute a date in the middle of that week, shift, recompute ISO week
  const simple = new Date(Date.UTC(year, 0, 1 + (week - 1) * 7));
  const dow = simple.getUTCDay() || 7;
  const monday = new Date(simple);
  monday.setUTCDate(simple.getUTCDate() - dow + 1 + delta * 7);
  const thu = new Date(monday);
  thu.setUTCDate(monday.getUTCDate() + 3);
  const y = thu.getUTCFullYear();
  const yearStart = new Date(Date.UTC(y, 0, 1));
  const weekNo = Math.ceil(((thu - yearStart) / 86400000 + 1) / 7);
  return { year: y, week: weekNo };
}

function weekRange(year, week) {
  const simple = new Date(Date.UTC(year, 0, 1 + (week - 1) * 7));
  const dow = simple.getUTCDay() || 7;
  const monday = new Date(simple);
  monday.setUTCDate(simple.getUTCDate() - dow + 1);
  const sunday = new Date(monday);
  sunday.setUTCDate(monday.getUTCDate() + 6);
  return { monday, sunday };
}

function fmtRange(year, week) {
  const { monday, sunday } = weekRange(year, week);
  return `${monday.getUTCDate()} ${MONTHS[monday.getUTCMonth()]} – ${sunday.getUTCDate()} ${MONTHS[sunday.getUTCMonth()]}`;
}

function sameWeek(a, b) {
  return a.year === b.year && a.week === b.week;
}

// ============================================================
// Query
// ============================================================
function buildQuery() {
  const q = {};
  if (filters.listing_id) q.listing_id = filters.listing_id;
  if (filters.from_date) q.from_date = filters.from_date + "T00:00:00";
  if (filters.to_date) q.to_date = filters.to_date + "T23:59:59";
  if (filters.collection_status) q.collection_status = filters.collection_status;
  if (filters.payment_method) q.payment_method = filters.payment_method;
  if (filters.currency) q.currency = filters.currency;
  if (filters.order) q.order = filters.order;
  return q;
}

// ============================================================
// Summary cards
// ============================================================
function currencyBadges(list, cls = "badge") {
  if (!list || !list.length) return "";
  return list
    .map(
      (b) =>
        `<span class="${cls}">${escapeHtml(b.currency)} ${escapeHtml(formatMoneyShort(b.total))}</span>`
    )
    .join(" ");
}

function summaryHtml(s) {
  return `
    <div class="sales-summary">
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Ventas registradas</div>
        <div class="sales-summary-card__value">${s.total_count}</div>
        <div class="sales-summary-card__breakdown">
          <span class="badge">${s.total_quantity} unidades</span>
        </div>
      </div>
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Ingresos</div>
        <div class="sales-summary-card__value" style="font-size:var(--font-size-lg);">${currencyBadges(s.revenue_by_currency) || "—"}</div>
      </div>
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Comisiones ganadas</div>
        <div class="sales-summary-card__value" style="font-size:var(--font-size-lg);">${currencyBadges(s.commission_by_currency) || "—"}</div>
      </div>
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Cobro</div>
        <div class="sales-summary-card__breakdown" style="margin-top:4px;">
          ${currencyBadges(s.pending_by_currency, "badge badge--warning") || '<span class="badge">Pendiente: —</span>'}
          ${currencyBadges(s.collected_by_currency, "badge badge--success") || '<span class="badge">Cobrado: —</span>'}
        </div>
      </div>
    </div>
  `;
}

// ============================================================
// Rankings section
// ============================================================
function rankingItemHtml(item, pos, valueHtml) {
  return `
    <div class="ranking-item">
      <div class="ranking-item__pos">${pos}</div>
      <div>
        <div class="ranking-item__title">${escapeHtml(item.title || item.name || "—")}</div>
        <div class="ranking-item__meta">${escapeHtml(item.meta || "")}</div>
      </div>
      <div class="ranking-item__value">${valueHtml}</div>
    </div>
  `;
}

function rankingsInnerHtml(s) {
  const products = s.top_products || [];
  const providers = s.top_providers || [];

  const productsHtml = products.length
    ? products
        .slice(0, 10)
        .map((p, i) =>
          rankingItemHtml(
            {
              title: p.title,
              meta: `${p.quantity} unidades · ${p.commission_by_currency.map((c) => `${c.currency} ${formatMoneyShort(c.total)}`).join(" / ")}`,
            },
            i + 1,
            `${p.quantity}`
          )
        )
        .join("")
    : `<div class="ranking-list__empty">Sin datos todavía.</div>`;

  const providersHtml = providers.length
    ? providers
        .slice(0, 10)
        .map((p, i) =>
          rankingItemHtml(
            {
              title: p.name || "—",
              meta: `${p.quantity} unidades · ${p.count} venta${p.count === 1 ? "" : "s"}`,
            },
            i + 1,
            p.commission_by_currency.length
              ? p.commission_by_currency.map((c) => `${c.currency} ${formatMoneyShort(c.total)}`).join(" / ")
              : "—"
          )
        )
        .join("")
    : `<div class="ranking-list__empty">Sin datos todavía.</div>`;

  return `
    <button type="button" class="sales-rankings__toggle" id="sales-rankings-toggle">
      📊 Ver rankings (top productos y proveedores)
      <span class="sales-rankings__toggle-icon">${filters.rankingsOpen ? "▲" : "▼"}</span>
    </button>
    <div class="sales-rankings__body">
      <div class="ranking-list">
        <div class="ranking-list__title">Top productos por unidades vendidas</div>
        ${productsHtml}
      </div>
      <div class="ranking-list">
        <div class="ranking-list__title">Top proveedores por unidades</div>
        ${providersHtml}
      </div>
    </div>
  `;
}

// ============================================================
// Weekly view
// ============================================================
function weekNavHtml(year, week) {
  const cur = currentISOWeek();
  const prev = shiftWeek(year, week, -1);
  const isCurrent = sameWeek({ year, week }, cur);
  const isPrev = sameWeek({ year, week }, prev);

  return `
    <div class="sales-week-nav">
      <button type="button" class="sales-week-nav__arrow" data-week-nav="-1" aria-label="Semana anterior">‹</button>
      <div class="sales-week-nav__title">
        <div class="sales-week-nav__week">${year} · Semana ${week}</div>
        <div class="sales-week-nav__range">${escapeHtml(fmtRange(year, week))}</div>
      </div>
      <button type="button" class="sales-week-nav__arrow" data-week-nav="1" aria-label="Semana siguiente">›</button>
      <div class="sales-week-nav__quick">
        <button type="button" class="btn ${isCurrent ? "btn--primary" : "btn--ghost"}" data-week-quick="this">Esta semana</button>
        <button type="button" class="btn ${isPrev ? "btn--primary" : "btn--ghost"}" data-week-quick="prev">Semana pasada</button>
        <button type="button" class="btn btn--ghost" data-week-quick="month">Este mes</button>
      </div>
    </div>
  `;
}

function deltaBadge(delta) {
  if (delta === null || delta === undefined) return "";
  const cls =
    delta > 1 ? "sales-week-delta--up" : delta < -1 ? "sales-week-delta--down" : "sales-week-delta--flat";
  const arrow = delta > 1 ? "▲" : delta < -1 ? "▼" : "=";
  return `<span class="sales-week-delta ${cls}">${arrow} ${Math.abs(delta)}% vs semana anterior</span>`;
}

function weeklyCardsHtml(w) {
  const cur = w.current;
  const prev = w.previous;

  return `
    <div class="sales-week-summary">
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Ventas esta semana</div>
        <div class="sales-summary-card__value">${cur.total_count}</div>
        <div class="sales-summary-card__breakdown">
          <span class="badge">${cur.total_quantity} unidades</span>
          <span class="badge">Anterior: ${prev.total_quantity}</span>
        </div>
        ${deltaBadge(w.delta_percent)}
      </div>
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Ingresos</div>
        <div class="sales-summary-card__value" style="font-size:var(--font-size-lg);">${currencyBadges(cur.revenue_by_currency) || "—"}</div>
        ${prev.revenue_by_currency.length ? `<div class="sales-summary-card__breakdown">Semana anterior: ${currencyBadges(prev.revenue_by_currency)}</div>` : ""}
      </div>
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Comisiones</div>
        <div class="sales-summary-card__value" style="font-size:var(--font-size-lg);">${currencyBadges(cur.commission_by_currency) || "—"}</div>
        ${prev.commission_by_currency.length ? `<div class="sales-summary-card__breakdown">Semana anterior: ${currencyBadges(prev.commission_by_currency)}</div>` : ""}
      </div>
      <div class="sales-summary-card">
        <div class="sales-summary-card__label">Cobro</div>
        <div class="sales-summary-card__breakdown" style="margin-top:4px;">
          ${currencyBadges(cur.pending_by_currency, "badge badge--warning") || '<span class="badge">Pendiente: —</span>'}
          ${currencyBadges(cur.collected_by_currency, "badge badge--success") || '<span class="badge">Cobrado: —</span>'}
        </div>
      </div>
    </div>
  `;
}

// ============================================================
// Filters panel
// ============================================================
function filtersPanelHtml() {
  const currencyOptions = CURRENCIES.map(
    (c) => `<option value="${c}" ${filters.currency === c ? "selected" : ""}>${c}</option>`
  ).join("");
  const pmOptions = Object.entries(PM_LABELS)
    .map(
      ([k, v]) =>
        `<option value="${k}" ${filters.payment_method === k ? "selected" : ""}>${v}</option>`
    )
    .join("");

  return `
    <div class="sales-filters-grid">
      <div class="field">
        <label class="field__label" for="sf-from">Desde</label>
        <input type="date" class="input" id="sf-from" data-filter="from_date" value="${escapeHtml(filters.from_date)}" />
      </div>
      <div class="field">
        <label class="field__label" for="sf-to">Hasta</label>
        <input type="date" class="input" id="sf-to" data-filter="to_date" value="${escapeHtml(filters.to_date)}" />
      </div>
      <div class="field">
        <label class="field__label" for="sf-status">Estado de cobro</label>
        <select class="select" id="sf-status" data-filter="collection_status">
          <option value="">Todos</option>
          <option value="pending" ${filters.collection_status === "pending" ? "selected" : ""}>Pendientes</option>
          <option value="collected" ${filters.collection_status === "collected" ? "selected" : ""}>Cobrados</option>
        </select>
      </div>
      <div class="field">
        <label class="field__label" for="sf-payment">Forma de pago</label>
        <select class="select" id="sf-payment" data-filter="payment_method">
          <option value="">Todas</option>
          ${pmOptions}
        </select>
      </div>
      <div class="field">
        <label class="field__label" for="sf-currency">Moneda</label>
        <select class="select" id="sf-currency" data-filter="currency">
          <option value="">Todas</option>
          ${currencyOptions}
        </select>
      </div>
    </div>
    <div class="filters-group__row" style="justify-content:flex-end;">
      <button type="button" class="btn btn--ghost btn--sm" data-action="clear-filters">Limpiar filtros</button>
    </div>
  `;
}

// ============================================================
// Row HTML (flat)
// ============================================================
function saleRowHtml(s) {
  const statusCls = s.collection_status === "collected" ? "sale-status--collected" : "sale-status--pending";
  const statusTxt = s.collection_status === "collected" ? "Cobrado" : "Pendiente";
  const provider = s.provider_name_snapshot || "—";
  const dateTxt = formatDateShort(s.sale_date);

  return `
    <div class="sale-row" data-sale-id="${s.id}">
      <div class="sale-row__head">
        <div style="flex:1;min-width:0;">
          <div class="sale-row__title">${escapeHtml(s.listing_title_snapshot)}</div>
          <div class="sale-row__sub">${escapeHtml(provider)} · ${escapeHtml(dateTxt)}</div>
        </div>
      </div>

      <div class="sale-row__meta">
        <div class="sale-row__cell">
          <span class="sale-row__cell-label">Cantidad</span>
          <span class="sale-row__cell-value">${s.quantity}</span>
        </div>
        <div class="sale-row__cell">
          <span class="sale-row__cell-label">Ingreso</span>
          <span class="sale-row__cell-value sale-row__cell-value--money">
            ${escapeHtml(formatMoney(s.revenue_total, s.price_currency))}
          </span>
        </div>
        <div class="sale-row__cell">
          <span class="sale-row__cell-label">Comisión</span>
          <span class="sale-row__cell-value sale-row__cell-value--success">
            ${escapeHtml(formatMoney(s.commission_total, s.commission_currency))}
          </span>
        </div>
        <div class="sale-row__cell">
          <span class="sale-row__cell-label">Estado</span>
          <span class="sale-status ${statusCls}">${statusTxt}</span>
        </div>
      </div>

      <div class="sale-row__actions">
        ${s.collection_status === "pending"
          ? `<button type="button" class="btn btn--ghost" data-action="collect" title="Marcar cobrado">✓</button>`
          : `<button type="button" class="btn btn--ghost" data-action="uncollect" title="Marcar pendiente">↺</button>`}
        <button type="button" class="btn btn--ghost" data-action="edit" title="Editar">✎</button>
        <button type="button" class="btn btn--danger" data-action="delete" title="Eliminar">✕</button>
      </div>
    </div>
  `;
}

// ============================================================
// Group logic
// ============================================================
function groupSales(sales) {
  const groups = new Map();
  for (const s of sales) {
    const key = s.listing_id ?? `snap:${s.listing_title_snapshot}`;
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        listing_id: s.listing_id,
        title: s.listing_title_snapshot,
        provider: s.provider_name_snapshot,
        items: [],
        totalQty: 0,
        commissionByCurrency: {},
        hasPending: false,
      });
    }
    const g = groups.get(key);
    g.items.push(s);
    g.totalQty += s.quantity;
    const cur = s.commission_currency;
    g.commissionByCurrency[cur] = (g.commissionByCurrency[cur] || 0) + Number(s.commission_total || 0);
    if (s.collection_status === "pending") g.hasPending = true;
  }
  return Array.from(groups.values());
}

function groupRowHtml(g) {
  const commissionBadges = Object.entries(g.commissionByCurrency)
    .map(
      ([c, v]) =>
        `<span class="badge badge--success">${escapeHtml(c)} ${escapeHtml(formatMoneyShort(v))}</span>`
    )
    .join(" ");
  const pendingBadge = g.hasPending
    ? `<span class="badge badge--warning">Pendiente de cobro</span>`
    : "";

  return `
    <div class="sales-group" data-group-key="${escapeHtml(String(g.key))}">
      <div class="sales-group__header">
        <div style="flex:1;min-width:0;">
          <div class="sales-group__title">${escapeHtml(g.title)}</div>
          <div class="sales-group__meta">
            <span>${escapeHtml(g.provider || "—")}</span>
            <span>·</span>
            <span>${g.items.length} venta${g.items.length === 1 ? "" : "s"}</span>
            <span>·</span>
            <span>${g.totalQty} unidad${g.totalQty === 1 ? "" : "es"}</span>
            ${pendingBadge}
          </div>
        </div>
        <div class="sales-group__totals">
          <div class="sales-group__amount">${commissionBadges || "—"}</div>
          <div class="sales-group__count">Ver detalle →</div>
        </div>
      </div>
    </div>
  `;
}

// ============================================================
// Detail modal
// ============================================================
function openSaleDetail(sale, onChanged) {
  const statusTxt = sale.collection_status === "collected" ? "Cobrado" : "Pendiente";
  const statusCls = sale.collection_status === "collected" ? "sale-status--collected" : "sale-status--pending";
  const paymentTxt = sale.payment_method ? PM_LABELS[sale.payment_method] || sale.payment_method : "—";
  const basePrice = sale.base_unit_price_snapshot;

  const body = document.createElement("div");
  body.className = "detail";
  body.innerHTML = `
    <div class="detail-hero">
      <div>
        <div class="detail-block__label">Ingreso total</div>
        <div class="detail-price">${escapeHtml(formatMoney(sale.revenue_total, sale.price_currency))}</div>
        <div class="detail-price__equiv">${sale.quantity} × ${escapeHtml(formatMoney(sale.unit_price, sale.price_currency))}</div>
      </div>
      <div>
        <div class="detail-block__label">Comisión total</div>
        <div class="detail-commission__base">💰 ${escapeHtml(formatMoney(sale.commission_total, sale.commission_currency))}</div>
        <div class="detail-commission__native">${escapeHtml(
          sale.commission_type === "percentage"
            ? `${sale.commission_value} %`
            : formatMoney(sale.commission_value, sale.commission_currency)
        )}${sale.commission_type === "fixed" ? " por unidad" : ""}</div>
        ${basePrice != null ? `<div class="detail-hint">Margen sobre precio del proveedor: ${escapeHtml(formatMoney(sale.commission_value, sale.commission_currency))} / unidad</div>` : ""}
      </div>
    </div>

    <div class="detail-grid">
      <div class="detail-block">
        <div class="detail-block__label">Estado</div>
        <div><span class="sale-status ${statusCls}">${statusTxt}</span></div>
      </div>
      <div class="detail-block">
        <div class="detail-block__label">Fecha de venta</div>
        <div class="detail-value">${escapeHtml(formatDate(sale.sale_date))}</div>
      </div>
      <div class="detail-block">
        <div class="detail-block__label">Forma de pago</div>
        <div class="detail-value">${escapeHtml(paymentTxt)}</div>
      </div>
      <div class="detail-block">
        <div class="detail-block__label">Semana ISO</div>
        <div class="detail-value">${sale.iso_year} W${String(sale.iso_week).padStart(2, "0")}</div>
      </div>
      ${basePrice != null ? `
      <div class="detail-block">
        <div class="detail-block__label">Precio del proveedor (al vender)</div>
        <div class="detail-value">${escapeHtml(formatMoney(basePrice, sale.price_currency))}</div>
      </div>` : ""}
      <div class="detail-block">
        <div class="detail-block__label">Proveedor</div>
        <div class="detail-value">
          ${escapeHtml(sale.provider_name_snapshot || "—")}
          ${sale.provider_business_name_snapshot ? `<div class="detail-hint">${escapeHtml(sale.provider_business_name_snapshot)}</div>` : ""}
        </div>
      </div>
    </div>

    ${sale.notes ? `
      <div class="detail-block">
        <div class="detail-block__label">Notas</div>
        <p class="detail-description">${escapeHtml(sale.notes)}</p>
      </div>` : ""}

    <div class="detail-block">
      <div class="detail-block__label">Anuncio original</div>
      <div class="detail-value">${escapeHtml(sale.listing_title_snapshot)}</div>
      ${sale.listing_id == null ? `<div class="detail-orphan" style="margin-top:6px;">⚠ El anuncio fue eliminado. Se conserva el histórico.</div>` : ""}
    </div>
  `;

  const footer = document.createElement("div");
  footer.style.display = "flex";
  footer.style.gap = "12px";
  footer.style.flexWrap = "wrap";

  const deleteBtn = document.createElement("button");
  deleteBtn.type = "button";
  deleteBtn.className = "btn btn--danger";
  deleteBtn.textContent = "Eliminar";
  deleteBtn.addEventListener("click", async () => {
    closeModal();
    await deleteSaleConfirm(sale, onChanged);
  });

  const editBtn = document.createElement("button");
  editBtn.type = "button";
  editBtn.className = "btn btn--ghost";
  editBtn.textContent = "Editar";
  editBtn.addEventListener("click", () => {
    closeModal();
    openSaleEditForm(sale, onChanged);
  });

  const toggleBtn = document.createElement("button");
  toggleBtn.type = "button";
  toggleBtn.className = "btn btn--primary";
  toggleBtn.textContent = sale.collection_status === "collected" ? "Marcar pendiente" : "Marcar cobrado";
  toggleBtn.addEventListener("click", async () => {
    try {
      if (sale.collection_status === "collected") {
        await api.markSalePending(sale.id);
        toastSuccess("Venta marcada como pendiente");
      } else {
        await api.markSaleCollected(sale.id);
        toastSuccess("Venta marcada como cobrada");
      }
      closeModal();
      if (onChanged) await onChanged();
    } catch (err) {
      toastError("No se pudo actualizar: " + err.message);
    }
  });

  footer.appendChild(deleteBtn);
  footer.appendChild(editBtn);
  footer.appendChild(toggleBtn);

  openModal({ title: sale.listing_title_snapshot, body, footer, className: "modal--wide" });
}

// ============================================================
// Edit modal
// ============================================================
function openSaleEditForm(sale, onChanged) {
  const isoDateStr = sale.sale_date.slice(0, 10);

  const body = document.createElement("div");
  body.innerHTML = `
    <form id="se-form" style="display:flex;flex-direction:column;gap:14px;">
      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="se-date">Fecha *</label>
          <input type="date" class="input" id="se-date" value="${isoDateStr}" />
        </div>
        <div class="field">
          <label class="field__label" for="se-qty">Cantidad *</label>
          <input type="number" class="input" id="se-qty" min="1" step="1"
                 inputmode="numeric" value="${sale.quantity}" />
        </div>
        <div class="field">
          <label class="field__label" for="se-price">Precio unitario *</label>
          <input type="number" class="input" id="se-price" min="0.01" step="any"
                 inputmode="decimal" value="${sale.unit_price}"
                 ${sale.base_unit_price_snapshot == null ? "disabled" : ""} />
          ${sale.base_unit_price_snapshot == null
            ? `<span class="field__hint">Las ventas con comisión no permiten cambiar el precio.</span>`
            : `<span class="field__hint">Precio mínimo: ${escapeHtml(formatMoney(sale.base_unit_price_snapshot, sale.price_currency))}</span>`}
        </div>
      </div>

      <div class="filters-inline">
        <div class="field">
          <label class="field__label" for="se-status">Estado de cobro</label>
          <select class="select" id="se-status">
            <option value="pending" ${sale.collection_status === "pending" ? "selected" : ""}>Pendiente</option>
            <option value="collected" ${sale.collection_status === "collected" ? "selected" : ""}>Cobrado</option>
          </select>
        </div>
        <div class="field">
          <label class="field__label" for="se-payment">Forma de pago</label>
          <select class="select" id="se-payment">
            <option value="">— sin especificar —</option>
            ${Object.entries(PM_LABELS).map(
              ([k, v]) => `<option value="${k}" ${sale.payment_method === k ? "selected" : ""}>${v}</option>`
            ).join("")}
          </select>
        </div>
      </div>

      <div class="field">
        <label class="field__label" for="se-notes">Notas</label>
        <textarea class="textarea" id="se-notes" rows="2">${escapeHtml(sale.notes || "")}</textarea>
      </div>

      <p class="field__error" id="se-error" style="display:none;"></p>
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
  saveBtn.textContent = "Guardar cambios";

  footer.appendChild(cancelBtn);
  footer.appendChild(saveBtn);

  openModal({
    title: "Editar venta",
    body,
    footer,
    className: "modal--wide",
    onMount: (wrapper) => {
      const form = wrapper.querySelector("#se-form");
      const fDate = form.querySelector("#se-date");
      const fQty = form.querySelector("#se-qty");
      const fPrice = form.querySelector("#se-price");
      const fStatus = form.querySelector("#se-status");
      const fPayment = form.querySelector("#se-payment");
      const fNotes = form.querySelector("#se-notes");
      const errEl = form.querySelector("#se-error");

      saveBtn.addEventListener("click", async () => {
        errEl.style.display = "none";

        const dateStr = fDate.value;
        if (!dateStr) {
          errEl.textContent = "La fecha es obligatoria";
          errEl.style.display = "block";
          return;
        }
        const [y, m, d] = dateStr.split("-").map(Number);
        const isoDate = new Date(y, m - 1, d, 12, 0, 0).toISOString();

        const qty = Number(fQty.value);
        if (!Number.isInteger(qty) || qty < 1) {
          errEl.textContent = "La cantidad debe ser un entero mayor que 0";
          errEl.style.display = "block";
          return;
        }

        const payload = {
          sale_date: isoDate,
          quantity: qty,
          collection_status: fStatus.value,
          payment_method: fPayment.value || null,
          notes: fNotes.value.trim() || null,
        };

        if (!fPrice.disabled) {
          const price = Number(fPrice.value);
          if (!Number.isFinite(price) || price <= 0) {
            errEl.textContent = "El precio unitario debe ser mayor que 0";
            errEl.style.display = "block";
            return;
          }
          payload.unit_price = price;
        }

        saveBtn.disabled = true;
        const orig = saveBtn.innerHTML;
        saveBtn.innerHTML = '<span class="spinner"></span> Guardando…';

        try {
          await api.updateSale(sale.id, payload);
          toastSuccess("Venta actualizada");
          closeModal();
          if (onChanged) await onChanged();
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

// ============================================================
// Delete confirm
// ============================================================
async function deleteSaleConfirm(sale, onChanged) {
  const ok = await confirmModal({
    title: "Eliminar venta",
    message: `¿Eliminar esta venta de "${sale.listing_title_snapshot}" (${sale.quantity} unidad${sale.quantity === 1 ? "" : "es"})?`,
    confirmText: "Eliminar",
    danger: true,
  });
  if (!ok) return;
  try {
    await api.deleteSale(sale.id);
    toastSuccess("Venta eliminada");
    if (onChanged) await onChanged();
  } catch (err) {
    toastError("No se pudo eliminar: " + err.message);
  }
}

// ============================================================
// Wire up a sale row (shared by flat and grouped)
// ============================================================
function wireSaleRow(row, sale, onChange) {
  row.addEventListener("click", (e) => {
    if (e.target.closest("[data-action]")) return;
    openSaleDetail(sale, onChange);
  });
  row.querySelector('[data-action="collect"]')?.addEventListener("click", async (e) => {
    e.stopPropagation();
    try {
      await api.markSaleCollected(sale.id);
      toastSuccess("Venta marcada como cobrada");
      await onChange();
    } catch (err) {
      toastError("No se pudo actualizar: " + err.message);
    }
  });
  row.querySelector('[data-action="uncollect"]')?.addEventListener("click", async (e) => {
    e.stopPropagation();
    try {
      await api.markSalePending(sale.id);
      toastSuccess("Venta marcada como pendiente");
      await onChange();
    } catch (err) {
      toastError("No se pudo actualizar: " + err.message);
    }
  });
  row.querySelector('[data-action="edit"]').addEventListener("click", (e) => {
    e.stopPropagation();
    openSaleEditForm(sale, onChange);
  });
  row.querySelector('[data-action="delete"]').addEventListener("click", async (e) => {
    e.stopPropagation();
    await deleteSaleConfirm(sale, onChange);
  });
}

// ============================================================
// External events
// ============================================================
window.addEventListener("open-listing-sales", (e) => {
  const { id } = e.detail || {};
  if (!id) return;
  filters.listing_id = id;
  filters.mode = "list";
  if (_syncModeButtons) _syncModeButtons();
});


// ============================================================
// Mount
// ============================================================
export async function mount(root) {
  if (filters.weekYear === null) {
    const cur = currentISOWeek();
    filters.weekYear = cur.year;
    filters.weekNum = cur.week;
  }

  root.innerHTML = `
    <div class="view-header">
      <div class="view-header__top">
        <h2 class="view-header__title">Ventas</h2>
        <div class="view-header__actions">
          <button type="button" class="btn btn--ghost btn--sm" id="sales-mode-list">Lista</button>
          <button type="button" class="btn btn--ghost btn--sm" id="sales-mode-weekly">Semanal</button>
        </div>
      </div>
    </div>

    <div id="sales-content"></div>
  `;

  const modeListBtn = root.querySelector("#sales-mode-list");
  const modeWeeklyBtn = root.querySelector("#sales-mode-weekly");
  const syncModeButtons = () => {
    modeListBtn.className = `btn ${filters.mode === "list" ? "btn--primary" : "btn--ghost"} btn--sm`;
    modeWeeklyBtn.className = `btn ${filters.mode === "weekly" ? "btn--primary" : "btn--ghost"} btn--sm`;
  };
  _syncModeButtons = syncModeButtons;
  syncModeButtons();
  modeListBtn.addEventListener("click", () => {
    filters.mode = "list";
    syncModeButtons();
    renderListMode(root);
  });
  modeWeeklyBtn.addEventListener("click", () => {
    filters.mode = "weekly";
    syncModeButtons();
    renderWeeklyMode(root);
  });

  if (filters.mode === "list") {
    renderListMode(root);
  } else {
    renderWeeklyMode(root);
  }
}

// ============================================================
// List mode
// ============================================================
async function renderListMode(root) {
  const content = root.querySelector("#sales-content");

  content.innerHTML = `
    <div id="sales-summary"></div>

    <div class="sales-rankings ${filters.rankingsOpen ? "sales-rankings--open" : ""}" id="sales-rankings">
      <div id="sales-rankings-content"></div>
    </div>

    ${filters.listing_id ? `
      <div class="chips" style="margin-bottom:8px;">
        <span class="chip chip--active">
          Filtrando por anuncio #${filters.listing_id}
          <button type="button" class="btn btn--icon btn--sm" id="sales-clear-listing-filter"
                  style="margin-left:6px;width:22px;height:22px;min-height:22px;padding:0;"
                  aria-label="Quitar filtro por anuncio">✕</button>
        </span>
      </div>` : ""}
    <div class="sales-toolbar">
      <button type="button" class="btn btn--ghost" id="sales-toggle-filters">Filtros</button>
      <div class="sales-toolbar__group">
        <span class="sales-toolbar__label">Ver</span>
        <button type="button" class="btn ${filters.view === "flat" ? "btn--primary" : "btn--ghost"} btn--sm" id="sales-view-flat">Plana</button>
        <button type="button" class="btn ${filters.view === "grouped" ? "btn--primary" : "btn--ghost"} btn--sm" id="sales-view-grouped">Agrupada</button>
      </div>
      <div class="sales-toolbar__group" style="margin-left:auto;">
        <span class="sales-toolbar__label">Orden</span>
        <select class="select" id="sales-order" style="max-width:220px;">
          <option value="date_desc" ${filters.order === "date_desc" ? "selected" : ""}>Fecha: reciente primero</option>
          <option value="date_asc" ${filters.order === "date_asc" ? "selected" : ""}>Fecha: antiguo primero</option>
          <option value="qty_desc" ${filters.order === "qty_desc" ? "selected" : ""}>Cantidad: mayor a menor</option>
          <option value="qty_asc" ${filters.order === "qty_asc" ? "selected" : ""}>Cantidad: menor a mayor</option>
          <option value="commission_desc" ${filters.order === "commission_desc" ? "selected" : ""}>Comisión: mayor a menor</option>
          <option value="commission_asc" ${filters.order === "commission_asc" ? "selected" : ""}>Comisión: menor a mayor</option>
        </select>
      </div>
    </div>

    <div class="sales-filters ${filters._panelOpen ? "sales-filters--open" : ""}" id="sales-filters">
      ${filtersPanelHtml()}
    </div>

    <div id="sales-list"></div>
  `;

  // Chip de filtro por anuncio
  const clearListingBtn = content.querySelector("#sales-clear-listing-filter");
  if (clearListingBtn) {
    clearListingBtn.addEventListener("click", () => {
      filters.listing_id = null;
      renderListMode(root);
    });
  }

  // Wire filter panel
  const panel = content.querySelector("#sales-filters");
  content.querySelector("#sales-toggle-filters").addEventListener("click", () => {
    const open = panel.classList.toggle("sales-filters--open");
    filters._panelOpen = open;
  });
  panel.addEventListener("input", (e) => {
    const t = e.target;
    if (t.matches("[data-filter]")) {
      filters[t.dataset.filter] = t.value;
      refreshList(root);
    }
  });
  panel.addEventListener("change", (e) => {
    const t = e.target;
    if (t.matches("select[data-filter]")) {
      filters[t.dataset.filter] = t.value;
      refreshList(root);
    }
  });
  panel.querySelector('[data-action="clear-filters"]').addEventListener("click", () => {
    filters.from_date = "";
    filters.to_date = "";
    filters.listing_id = null;
    filters.collection_status = "";
    filters.payment_method = "";
    filters.currency = "";
    filters.order = "date_desc";
    renderListMode(root);
  });

  // Wire order
  content.querySelector("#sales-order").addEventListener("change", (e) => {
    filters.order = e.target.value;
    refreshList(root);
  });

  // Wire view toggle
  const flatBtn = content.querySelector("#sales-view-flat");
  const groupedBtn = content.querySelector("#sales-view-grouped");
  const syncView = () => {
    flatBtn.className = `btn ${filters.view === "flat" ? "btn--primary" : "btn--ghost"} btn--sm`;
    groupedBtn.className = `btn ${filters.view === "grouped" ? "btn--primary" : "btn--ghost"} btn--sm`;
  };
  flatBtn.addEventListener("click", () => {
    filters.view = "flat";
    syncView();
    refreshList(root);
  });
  groupedBtn.addEventListener("click", () => {
    filters.view = "grouped";
    syncView();
    refreshList(root);
  });

  await refreshList(root);
}

async function refreshList(root) {
  const content = root.querySelector("#sales-content");
  const summaryEl = content.querySelector("#sales-summary");
  const listEl = content.querySelector("#sales-list");
  if (!summaryEl || !listEl) return;

  // Summary
  summaryEl.innerHTML = `<div class="skeleton" style="height:120px;"></div>`;
  try {
    const summary = await api.getSalesSummary(buildQuery());
    summaryEl.innerHTML = summaryHtml(summary);

    const rankingsWrap = content.querySelector("#sales-rankings");
    const rankingsContent = content.querySelector("#sales-rankings-content");
    if (rankingsWrap && rankingsContent) {
      rankingsContent.innerHTML = rankingsInnerHtml(summary);
      rankingsWrap.classList.toggle("sales-rankings--open", filters.rankingsOpen);
      rankingsContent.querySelector("#sales-rankings-toggle").addEventListener("click", () => {
        filters.rankingsOpen = !filters.rankingsOpen;
        rankingsWrap.classList.toggle("sales-rankings--open", filters.rankingsOpen);
        const icon = rankingsContent.querySelector(".sales-rankings__toggle-icon");
        if (icon) icon.textContent = filters.rankingsOpen ? "▲" : "▼";
      });
    }
  } catch (err) {
    summaryEl.innerHTML = "";
  }

  // List
  listEl.innerHTML = `<div class="skeleton" style="height:80px;"></div>`;

  let sales;
  try {
    sales = await api.listSales(buildQuery());
  } catch (err) {
    listEl.innerHTML = `<div class="sales-empty"><div class="empty__title">Error</div><div class="empty__hint">${escapeHtml(err.message || String(err))}</div></div>`;
    return;
  }

  if (sales.length === 0) {
    listEl.innerHTML = `<div class="sales-empty"><div class="empty__title">Sin ventas registradas</div><div class="empty__hint">Registra ventas desde el detalle de cada anuncio.</div></div>`;
    return;
  }

  const onChange = () => refreshList(root);

  if (filters.view === "flat") {
    listEl.innerHTML = `<div class="sales-list">${sales.map(saleRowHtml).join("")}</div>`;
    listEl.querySelectorAll(".sale-row").forEach((row) => {
      const id = Number(row.dataset.saleId);
      const sale = sales.find((s) => s.id === id);
      if (sale) wireSaleRow(row, sale, onChange);
    });
  } else {
    const groups = groupSales(sales);
    listEl.innerHTML = `<div class="sales-list">${groups.map(groupRowHtml).join("")}</div>`;
    listEl.querySelectorAll(".sales-group").forEach((el) => {
      const key = el.dataset.groupKey;
      const group = groups.find((g) => String(g.key) === key);
      if (!group) return;
      el.querySelector(".sales-group__header").addEventListener("click", () => {
        const groupBody = document.createElement("div");
        groupBody.style.display = "flex";
        groupBody.style.flexDirection = "column";
        groupBody.style.gap = "8px";
        groupBody.style.maxHeight = "60vh";
        groupBody.style.overflowY = "auto";
        groupBody.innerHTML = group.items.map(saleRowHtml).join("");
        groupBody.querySelectorAll(".sale-row").forEach((row) => {
          const id = Number(row.dataset.saleId);
          const sale = group.items.find((s) => s.id === id);
          if (sale) wireSaleRow(row, sale, async () => {
            await refreshList(root);
          });
        });
        openModal({ title: group.title, body: groupBody, className: "modal--wide" });
      });
    });
  }
}

// ============================================================
// Weekly mode
// ============================================================
async function renderWeeklyMode(root) {
  const content = root.querySelector("#sales-content");

  const year = filters.weekYear;
  const week = filters.weekNum;

  content.innerHTML = `
    ${weekNavHtml(year, week)}
    <div id="sales-weekly-summary"><div class="skeleton" style="height:150px;"></div></div>
    <div class="sales-rankings ${filters.rankingsOpen ? "sales-rankings--open" : ""}" id="sales-rankings">
      <div id="sales-rankings-content"></div>
    </div>
  `;

  // Wire week nav
  content.querySelectorAll("[data-week-nav]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const delta = Number(btn.dataset.weekNav);
      const next = shiftWeek(filters.weekYear, filters.weekNum, delta);
      filters.weekYear = next.year;
      filters.weekNum = next.week;
      renderWeeklyMode(root);
    });
  });

  content.querySelectorAll("[data-week-quick]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const which = btn.dataset.weekQuick;
      if (which === "this") {
        const c = currentISOWeek();
        filters.weekYear = c.year;
        filters.weekNum = c.week;
      } else if (which === "prev") {
        const c = currentISOWeek();
        const p = shiftWeek(c.year, c.week, -1);
        filters.weekYear = p.year;
        filters.weekNum = p.week;
      } else if (which === "month") {
        filters.mode = "list";
        if (_syncModeButtons) _syncModeButtons();
        filters.from_date = "";
        filters.to_date = "";
        const today = new Date();
        const first = new Date(today.getFullYear(), today.getMonth(), 1);
        const last = new Date(today.getFullYear(), today.getMonth() + 1, 0);
        filters.from_date = first.toISOString().slice(0, 10);
        filters.to_date = last.toISOString().slice(0, 10);
        renderListMode(root);
        return;
      }
      renderWeeklyMode(root);
    });
  });

  // Fetch weekly data
  const summaryEl = content.querySelector("#sales-weekly-summary");
  const rankingsWrap = content.querySelector("#sales-rankings");
  const rankingsContent = content.querySelector("#sales-rankings-content");

  try {
    const w = await api.getSalesWeekly(year, week);
    summaryEl.innerHTML = weeklyCardsHtml(w);

    if (rankingsWrap && rankingsContent) {
      rankingsContent.innerHTML = rankingsInnerHtml(w.current);
      rankingsWrap.classList.toggle("sales-rankings--open", filters.rankingsOpen);
      rankingsContent.querySelector("#sales-rankings-toggle").addEventListener("click", () => {
        filters.rankingsOpen = !filters.rankingsOpen;
        rankingsWrap.classList.toggle("sales-rankings--open", filters.rankingsOpen);
        const icon = rankingsContent.querySelector(".sales-rankings__toggle-icon");
        if (icon) icon.textContent = filters.rankingsOpen ? "▲" : "▼";
      });
    }
  } catch (err) {
    summaryEl.innerHTML = `<div class="sales-empty"><div class="empty__hint">${escapeHtml(err.message || String(err))}</div></div>`;
  }
}
