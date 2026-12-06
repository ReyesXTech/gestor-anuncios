// Rates view: every rate is "how many CUP is 1 unit of X".
// CUP is the reference currency, fixed to 1 and not editable.
// Values are stored in the DB exactly as typed (no division, no drift).

import { api } from "../api.js";
import { getState, setState } from "../state.js";
import { escapeHtml, formatDate } from "../utils.js";
import { toastError, toastInfo, toastSuccess } from "../ui/toast.js";

const ALL = ["CUP", "USD", "MLC", "EUR"];
const REF = "CUP";

function rateRow(state, currency) {
  return (
    state.ratesRaw.find((r) => r.currency === currency) || {
      currency,
      cup_per_unit: null,
      updated_at: null,
      configured: false,
    }
  );
}

function numOrNull(v) {
  if (v === null || v === undefined || v === "") return null;
  const n = typeof v === "string" ? Number(v) : v;
  return Number.isFinite(n) ? n : null;
}

function formatInputValue(v) {
  const n = numOrNull(v);
  if (n === null) return "";
  // Snap to integer if within 0.5% (safety net against any tiny drift).
  const rounded = Math.round(n);
  if (rounded > 0 && Math.abs(n - rounded) / rounded < 0.005) {
    return String(rounded);
  }
  if (n >= 100) return String(+n.toFixed(2));
  if (n >= 1) return String(+n.toFixed(4));
  return String(+n.toFixed(6));
}

function parseInputValue(v) {
  const s = String(v ?? "").trim();
  if (s === "") return null;
  const n = Number(s);
  return Number.isFinite(n) && n > 0 ? n : NaN;
}

function inverseLabel(currency, value) {
  const n = numOrNull(value);
  if (n === null || n <= 0) return "—";
  return `1 CUP = ${(1 / n).toFixed(6)} ${currency}`;
}

export async function mount(root) {
  const state = getState();

  const rowsHtml = ALL.map((c) => {
    const row = rateRow(state, c);
    const isRef = c === REF;

    const displayValue = isRef ? "1" : formatInputValue(row.cup_per_unit);
    const inputDisabled = isRef;
    const inverseText = isRef
      ? '<span class="rate-inverse">Moneda de referencia</span>'
      : `<span class="rate-inverse" data-inverse-for="${c}">${inverseLabel(
          c,
          row.cup_per_unit
        )}</span>`;
    const unsetBadge =
      !isRef && !row.configured
        ? ' <span class="rates-empty-badge">sin configurar</span>'
        : "";
    const updatedText = row.updated_at
      ? escapeHtml(formatDate(row.updated_at))
      : "—";
    const disabledAttr = inputDisabled ? "disabled" : "";

    return `
      <tr>
        <td><span class="rate-currency">${escapeHtml(c)}</span>${unsetBadge}</td>
        <td>
          <div class="rate-input-wrap">
            <span class="rate-inverse">1 ${escapeHtml(c)} =</span>
            <input
              type="number"
              class="input rate-input"
              data-rate-input="${c}"
              value="${escapeHtml(displayValue)}"
              min="0.000001"
              step="any"
              inputmode="decimal"
              autocomplete="off"
              ${disabledAttr}
              aria-label="Cuántos CUP vale 1 ${escapeHtml(c)}"
            />
            <span class="rate-inverse">CUP</span>
          </div>
        </td>
        <td>${inverseText}</td>
        <td class="rate-inverse">${updatedText}</td>
      </tr>
    `;
  }).join("");

  root.innerHTML = `
    <div class="view-header">
      <div class="view-header__top">
        <h2 class="view-header__title">Tasas de cambio</h2>
      </div>
    </div>
    <div class="rates-card">
      <p class="rates-info">
        <strong>CUP es la moneda de referencia.</strong>
        Escribe cuántos CUP vale 1 unidad de cada moneda. Los valores se
        guardan exactamente como los escribes.
        <br />Deja un campo vacío para no cambiar esa tasa.
      </p>
      <table class="rates-table">
        <thead>
          <tr>
            <th>Moneda</th>
            <th>Equivalencia</th>
            <th>Inversa</th>
            <th>Actualizado</th>
          </tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
      <div class="rates-footer">
        <button type="button" class="btn btn--ghost" id="rates-reload">Recargar</button>
        <button type="button" class="btn btn--primary" id="rates-save">Guardar tasas</button>
      </div>
    </div>
  `;

  // Live inverse update on every keystroke.
  for (const c of ALL) {
    if (c === REF) continue;
    const input = root.querySelector(`[data-rate-input="${c}"]`);
    if (!input) continue;
    input.addEventListener("input", () => {
      const el = root.querySelector(`[data-inverse-for="${c}"]`);
      if (el) {
        const parsed = parseInputValue(input.value);
        el.textContent =
          parsed === null || Number.isNaN(parsed)
            ? "—"
            : inverseLabel(c, parsed);
      }
    });
  }

  const saveBtn = root.querySelector("#rates-save");
  const reloadBtn = root.querySelector("#rates-reload");

  saveBtn.addEventListener("click", async () => {
    const payload = {};

    for (const c of ALL) {
      if (c === REF) continue;
      const input = root.querySelector(`[data-rate-input="${c}"]`);
      const raw = input.value.trim();
      if (raw === "") continue;
      const n = parseInputValue(raw);
      if (n === null || Number.isNaN(n)) {
        toastError(`La tasa de ${c} debe ser mayor que 0`);
        return;
      }
      payload[c] = n;
    }

    if (Object.keys(payload).length === 0) {
      toastInfo("No hay cambios para guardar");
      return;
    }

    saveBtn.disabled = true;
    const originalHtml = saveBtn.innerHTML;
    saveBtn.innerHTML = '<span class="spinner"></span> Guardando…';

    try {
      const resp = await api.updateRates(payload);
      setState({
        ratesRaw: resp.rates,
        rates: Object.fromEntries(
          resp.rates.map((r) => [r.currency, r.cup_per_unit])
        ),
        missingRates: resp.missing,
      });
      window.dispatchEvent(new CustomEvent("refresh-rates"));
      toastSuccess("Tasas guardadas");
      await mount(root);
    } catch (err) {
      toastError("No se pudieron guardar las tasas: " + err.message);
      saveBtn.disabled = false;
      saveBtn.innerHTML = originalHtml;
    }
  });

  reloadBtn.addEventListener("click", async () => {
    reloadBtn.disabled = true;
    try {
      const resp = await api.getRates();
      setState({
        ratesRaw: resp.rates,
        rates: Object.fromEntries(
          resp.rates.map((r) => [r.currency, r.cup_per_unit])
        ),
        missingRates: resp.missing,
      });
      window.dispatchEvent(new CustomEvent("refresh-rates"));
      await mount(root);
    } catch (err) {
      toastError("No se pudieron recargar las tasas: " + err.message);
      reloadBtn.disabled = false;
    }
  });
}
